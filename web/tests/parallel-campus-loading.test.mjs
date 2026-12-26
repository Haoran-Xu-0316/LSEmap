import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {downloadCampusModel} from '../src/model-loading.js';
import {parseSegmentedCampus} from '../src/segmented-campus.js';
const hash=b=>createHash('sha256').update(b).digest('hex');
test('verified views decode independently and a new gesture holds the next batch', async () => {
  // A two-view GLB with the second view arriving after navigation resumes.
  const json = JSON.stringify({buffers:[{byteLength:8}], bufferViews:[
    {buffer:0, byteLength:4}, {buffer:0, byteOffset:4, byteLength:4},
  ]});
  const length = Math.ceil(json.length / 4) * 4;
  const raw = Buffer.alloc(28 + length + 8, 32);
  [0x46546c67, 2, raw.length, length, 0x4e4f534a].forEach((n,i) => raw.writeUInt32LE(n, 4*i));
  raw.write(json, 20);
  raw.writeUInt32LE(8, 20 + length);
  raw.writeUInt32LE(0x004e4942, 24 + length);
  raw.writeUInt32LE(10, raw.length - 8);
  raw.writeUInt32LE(20, raw.length - 4);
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
