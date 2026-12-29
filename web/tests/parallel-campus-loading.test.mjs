import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {getEventListeners} from 'node:events';
import {setImmediate as nextTurn} from 'node:timers/promises';
import {BufferGeometry} from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {DRACOLoader} from 'three/addons/loaders/DRACOLoader.js';
import {downloadCampusModel} from '../src/model-loading.js';
import {parseSegmentedCampus} from '../src/segmented-campus.js';
const hash=b=>createHash('sha256').update(b).digest('hex');

// Four-byte labels stand in for compressed primitives. Three.js still parses
// the document, requests each buffer view and routes the decoder callbacks.
function campusGlb(labels) {
  const byteLength = labels.length * 4;
  const json = JSON.stringify({
    asset: {version:'2.0'}, extensionsUsed:['KHR_draco_mesh_compression'],
    scenes:[{nodes:[0]}], nodes:[{mesh:0}], buffers:[{byteLength}],
    bufferViews:labels.map((_, i) => ({buffer:0, byteOffset:4*i, byteLength:4})),
    accessors:[{componentType:5126, type:'VEC3', count:3, min:[0,0,0], max:[1,1,0]}],
    meshes:[{primitives:labels.map((_, bufferView) => ({
      attributes:{POSITION:0},
      extensions:{KHR_draco_mesh_compression:{bufferView, attributes:{POSITION:0}}},
    }))}],
  });
  const length = Math.ceil(json.length / 4) * 4;
  const raw = Buffer.alloc(28 + length + byteLength, 32);
  [0x46546c67, 2, raw.length, length, 0x4e4f534a].forEach((n,i) => raw.writeUInt32LE(n, 4*i));
  raw.write(json, 20);
  raw.writeUInt32LE(byteLength, 20 + length);
  raw.writeUInt32LE(0x004e4942, 24 + length);
  labels.forEach((label, i) => raw.writeUInt32LE(label, 28 + length + 4*i));
  return raw;
}

test('verified views decode independently and a new gesture holds the next batch', async () => {
  const raw = campusGlb([10,20]);
  const pending = Promise.withResolvers();
  const gesture = Promise.withResolvers();
  const first = Promise.withResolvers();
  const held = Promise.withResolvers();
  const segments = {
    url: '/campus.glb', byteLength: raw.length,
    async read(offset, length) {
      if (offset === raw.length - 4) await pending.promise;
      return Uint8Array.from(raw.subarray(offset, offset + length)).buffer;
    },
  };
  const order = [];
  const loader = {
    register(factory) { this.plugin = factory(); },
    parseAsync(doc) {
      return Promise.all(doc.bufferViews.map(async (_, index) => {
        const value = new DataView(await this.plugin.loadBufferView(index)).getUint32(0, true);
        order.push(value);
        if (!index) first.resolve();
        return value;
      }));
    },
  };
  let moving = false;
  const parsed = parseSegmentedCampus(segments, loader, () => {
    if (moving) { held.resolve(); return gesture.promise; }
  });
  await first.promise;
  moving = true;
  pending.resolve();
  await held.promise;
  assert.deepEqual(order, [10]);
  gesture.resolve(true);
  assert.deepEqual(await parsed, [10,20]);
  let checks = 0;
  await assert.rejects(parseSegmentedCampus(segments, loader, () => ++checks === 1),
    {name:'AbortError'});
});

async function decoderFixture(workerLimit) {
  const raw = campusGlb([10,20,30]);
  const sha256 = hash(raw), bytes = raw.length;
  const path = `/models/campus-0-${sha256.slice(0,12)}.bin`;
  const copied = [], jobs = new Map();
  // Observe only this cache entry. A gate after slice would already have
  // allocated every transferable buffer, even if the worker queue is short.
  const slice = raw.buffer.slice.bind(raw.buffer);
  raw.buffer.slice = (start, end) => {
    if (end - start === 4) copied.push(raw.readUInt32LE(start));
    return slice(start, end);
  };
  let segments;
  await downloadCampusModel('/models/campus.glb', {
    fetchModel: async () => Response.json({bytes, sha256, parts:[{path, bytes, sha256}]}),
    byteCache: {read: async () => raw.buffer},
    onSegments: value => { segments = value; },
  });
  const decoder = new DRACOLoader().setWorkerLimit(workerLimit);
  decoder.preload = () => decoder;
  decoder.decodeGeometry = async buffer => {
    const job = Promise.withResolvers();
    jobs.set(new DataView(buffer).getUint32(0, true), job);
    await job.promise;
    return new BufferGeometry();
  };
  return {segments, loader:new GLTFLoader().setDRACOLoader(decoder), decoder, copied, jobs};
}

test('background copies follow worker slots and gestures while a selection bypasses the queue', async () => {
  const {segments, loader, decoder, copied, jobs} = await decoderFixture(2);
  let gesture;
  const parsed = parseSegmentedCampus(segments, loader, () => gesture?.promise);
  await nextTurn();
  assert.deepEqual(copied, [10,20]);
  assert.deepEqual([...jobs.keys()], [10,20]);
  gesture = Promise.withResolvers();
  const selected = new GLTFLoader().setDRACOLoader(decoder).parseAsync(campusGlb([99]).buffer, '/');
  await nextTurn();
  assert.deepEqual([...jobs.keys()], [10,20,99]);
  jobs.get(99).resolve();
  await selected;
  jobs.get(20).resolve();
  await nextTurn();
  assert.deepEqual(copied, [10,20]);
  gesture.resolve(true);
  await nextTurn();
  assert.deepEqual(copied, [10,20,30]);
  jobs.get(30).resolve();
  jobs.get(10).resolve();
  assert.equal((await parsed).scene.children[0].children.length, 3);
  assert.equal(loader.dracoLoader, decoder);
});

for (const cause of ['abort','worker error']) test(`background ${cause} drops queued copies and restores the decoder`, async () => {
  const {segments, loader, decoder, copied, jobs} = await decoderFixture(1);
  const controller = new AbortController();
  const parsed = parseSegmentedCampus(segments, loader, () => true, controller.signal);
  await nextTurn();
  const reason = new Error(cause);
  if (cause === 'abort') controller.abort(reason);
  else jobs.get(10).reject(reason);
  await assert.rejects(parsed, error => error === reason);
  assert.equal(loader.dracoLoader, decoder);
  assert.equal(getEventListeners(controller.signal, 'abort').length, 0);
  jobs.get(10).resolve();
  await nextTurn();
  assert.deepEqual(copied, [10]);
  assert.deepEqual([...jobs.keys()], [10]);
});

test('a cold overview can transfer before its idle gate without attaching a model', async () => {
  const media = globalThis.matchMedia;
  globalThis.matchMedia ??= () => ({matches:false});
  try {
    const {CampusViewer} = await import('../src/viewer.js');
    for (const immediate of [true, false]) {
      const idle = Promise.withResolvers();
      const started = [];
      const viewer = {
        draco:{decoderPending:Promise.resolve()}, loadController:new AbortController(),
        waitForBackgroundFrame:() => idle.promise,
        readCampus:async (value, background) => {
          assert.equal(value, 'transfer');
          assert.equal(background, true);
          throw new Error('offline');
        },
      };
      const result = CampusViewer.prototype.refineCampus.call(viewer, signal => {
        started.push(signal);
        return 'transfer';
      }, immediate);
      const done = assert.rejects(result, /offline/);
      await nextTurn();
      assert.equal(started.length, Number(immediate));
      idle.resolve(true);
      await done;
      assert.deepEqual(started, [viewer.loadController.signal]);
    }
  } finally {
    if (media === undefined) delete globalThis.matchMedia;
  }
});

test('a failed refinement never replays the entire campus during a gesture', async () => {
  const {segments, decoder, copied, jobs} = await decoderFixture(1);
  const media = globalThis.matchMedia;
  globalThis.matchMedia ??= () => ({matches:false});
  try {
    const {CampusViewer} = await import('../src/viewer.js');
    let moving = false, replays = 0;
    const viewer = {
      draco:decoder, loadController:new AbortController(),
      loader:{parseAsync() { replays++; throw Error('Unexpected full replay'); }},
      navigationIsBusy:() => moving, waitForBackgroundFrame:async () => true,
    };
    const transfer = {
      segments:Promise.resolve(segments),
      promise:Promise.resolve({url:segments.url, bytes:campusGlb([10,20,30]).buffer}),
    };
    const result = CampusViewer.prototype.readCampus.call(viewer, transfer, true);
    await nextTurn();
    moving = true;
    jobs.get(10).reject(Error('Worker lost'));
    await assert.rejects(result, /Worker lost/);
    assert.deepEqual(copied, [10]);
    assert.equal(replays, 0);
  } finally {
    if (media === undefined) delete globalThis.matchMedia;
  }
});

function fixture(){
 const bytes=new Uint8Array(60);const view=new DataView(bytes.buffer);view.setUint32(0,0x46546c67,true);view.setUint32(4,2,true);view.setUint32(8,60,true);
 for(let i=20;i<60;i++)bytes[i]=i;
 const parts=[0,20,40].map((offset,i)=>{const data=bytes.slice(offset,offset+20),sha256=hash(data);return {path:`/models/campus-${i}-${sha256.slice(0,12)}.bin`,bytes:20,sha256,data};});
 return {bytes,parts,manifest:{bytes:60,sha256:hash(bytes),parts:parts.map(({data,...part})=>part)}};
}
test('all segments start before any finishes; reordered responses reconstruct exact source',async()=>{
 const f=fixture(),started=[],done=new Map(),progress=[];
 const promise=downloadCampusModel('/models/campus.glb?v=current',{onProgress:e=>progress.push(e.loaded),fetchModel:async url=>{
  if(url.startsWith('/models/campus-parts.json')){assert.equal(url,'/models/campus-parts.json?v=current');return Response.json(f.manifest);}
  started.push(url);return new Promise(resolve=>done.set(url,resolve));
 }});
 while(started.length<3)await new Promise(resolve=>setTimeout(resolve,0));
 assert.equal(done.size,3);
 for(const part of [...f.parts].reverse())done.get(part.path)(new Response(part.data));
 assert.deepEqual(new Uint8Array(await promise),f.bytes);assert.equal(progress.at(-1),60);assert.deepEqual(progress,[20,40,60]);
});

test('a verified range can be decoded early, and a range across a corrupt segment is rejected', async () => {
  const {bytes, parts, manifest} = fixture();
  const replies = new Map();
  let publish;
  const available = new Promise(resolve => { publish = resolve; });
  const model = downloadCampusModel('/models/campus.glb', {
    byteCache: null,
    onSegments: publish,
    fetchModel(url, {signal}) {
      if (url.includes('parts.json')) return Response.json(manifest);
      return new Promise((resolve, reject) => {
        replies.set(url, resolve);
        signal.addEventListener('abort', () => reject(signal.reason), {once:true});
      });
    },
  });
  const failure = assert.rejects(model, /segment integrity/);
  const segments = await available;
  await assert.rejects(segments.read(55, 6), RangeError);
  const first = segments.read(8, 8);
  const crossing = assert.rejects(segments.read(18, 4), /segment integrity/);
  replies.get(parts[0].path)(new Response(parts[0].data));
  assert.deepEqual(new Uint8Array(await first), bytes.slice(8, 16));
  replies.get(parts[1].path)(new Response(new Uint8Array(parts[1].bytes)));
  await Promise.all([failure, crossing]);
});
test('corrupt segment is rejected and sibling fetches are cancelled',async()=>{
 const f=fixture();let signal;
 await assert.rejects(downloadCampusModel('/models/campus.glb',{fetchModel:async(url,options)=>{
  if(url.includes('parts.json'))return Response.json(f.manifest);signal=options.signal;
  const part=f.parts.find(p=>p.path===url);return new Response(new Uint8Array(part.bytes));
 }}),/integrity/);assert.equal(signal.aborted,true);
});
test('development without a segment index retains GLB validation and progress',async()=>{
 const f=fixture();let count=0;
 const data=await downloadCampusModel('/models/campus.glb',{fetchModel:async url=>{count++;return url.includes('parts.json')?new Response(null,{status:404}):new Response(f.bytes);}});
 assert.deepEqual(new Uint8Array(data),f.bytes);assert.equal(count,2);
});

test('a temporary HTML gateway error retries the campus index before downloading segments', async () => {
  const {bytes, parts, manifest} = fixture();
  const indexRequests = [];
  const model = await downloadCampusModel('/models/campus.glb?v=current', {
    byteCache: null,
    async fetchModel(url, options) {
      if (url === '/models/campus-parts.json?v=current') {
        indexRequests.push({cache: options.cache, priority: options.priority});
        if (indexRequests.length === 1) {
          return new Response('<html>Temporary outage</html>', {
            status: 503,
            headers: {'Content-Type': 'text/html'},
          });
        }
        return Response.json(manifest);
      }
      const segment = parts.find(part => part.path === url);
      assert(segment, 'The download must use the recovered index');
      return new Response(segment.data);
    },
  });
  assert.deepEqual(indexRequests, [
    {cache: 'no-cache', priority: 'high'},
    {cache: 'reload', priority: 'high'},
  ]);
  assert.deepEqual(new Uint8Array(model), bytes);
});

test('an already cancelled campus request does not download segments',async()=>{
 const c=new AbortController();c.abort();let segments=0;
 await assert.rejects(downloadCampusModel('/models/campus.glb',{signal:c.signal,fetchModel:async url=>{if(url.includes('parts.json'))return Response.json(fixture().manifest);segments++;}}),{name:'AbortError'});assert.equal(segments,0);
});
