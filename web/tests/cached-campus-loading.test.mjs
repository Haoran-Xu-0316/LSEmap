import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {cachedCampusTransfer, downloadCampusModel} from '../src/model-loading.js';

const hash = data => createHash('sha256').update(new Uint8Array(data)).digest('hex');
function fixture() {
  const buffer = new ArrayBuffer(96), bytes = new Uint8Array(buffer);
  const header = new DataView(buffer);
  header.setUint32(0, 0x46546c67, true); header.setUint32(4, 2, true); header.setUint32(8, 96, true);
  for (let i = 20; i < bytes.length; i++) bytes[i] = i;
  const sha256 = hash(buffer);
  const parts = [0, 32, 64].map((offset, i) => {
    const data = bytes.slice(offset, offset + 32), digest = hash(data.buffer);
    return {path:`/models/campus-${i}-${digest.slice(0,12)}.bin`, bytes:32, sha256:digest, data};
  });
  const manifest = {bytes:96, sha256, parts:parts.map(({data,...part}) => part)};
  return {buffer, sha256, parts, manifest};
}
async function load(f, cached) {
  const requests = [];
  const output = await downloadCampusModel('/models/campus.glb', {
    supportsCompression:false,
    byteCache:{read:async key => {assert.equal(key, f.sha256); return cached;}, write:async()=>{}},
    fetchModel:async url => {
      requests.push(url);
      return url.includes('parts.json') ? Response.json(f.manifest) : new Response(f.parts.find(p=>p.path===url).data);
    },
  });
  return {output, requests};
}

test('cache-only refinement exposes verified ranges and rejects stale, malformed or unreadable records', async()=>{
  const {buffer,manifest} = fixture();
  const sourceModelSha256 = hash(new Uint8Array([1,2,3]));
  const startupTransport = {desktop:{...manifest, sourceModelSha256}};
  const controller = new AbortController();
  const lookup = read => cachedCampusTransfer({
    startupTransport, sourceModelSha256, signal:controller.signal, byteCache:{read},
  });
  const transfer = await lookup(async (key, options) => {
    assert.equal(key, manifest.sha256);
    assert.equal(options.allowPrevious, false);
    return buffer;
  });
  assert.equal((await transfer.promise).bytes, buffer);
  const views = await transfer.segments;
  assert.deepEqual(await views.read(12,20), buffer.slice(12,32));
  const corrupt = buffer.slice(0);
  new Uint8Array(corrupt)[30] ^= 1;
  for (const record of [null, {previous:buffer}, corrupt, buffer.slice(0,64)])
    assert.equal(await lookup(async () => record), null);
  assert.equal(await lookup(async () => { throw Error('blocked'); }), null);
  controller.abort();
  await assert.rejects(views.read(0,16), {name:'AbortError'});
  await assert.rejects(lookup(async () => buffer), {name:'AbortError'});
  let reads = 0;
  const wrong = await cachedCampusTransfer({
    startupTransport, sourceModelSha256:manifest.sha256, byteCache:{read(){ reads++; }},
  });
  assert.equal(wrong, null);
  assert.equal(reads, 0);
});

test('verified cached bytes need only the fresh release index, with no segment downloads', async()=>{
  const f=fixture(), {output,requests}=await load(f,f.buffer);
  assert.equal(output,f.buffer); assert.equal(requests.length,1);
});
test('corrupt cached bytes are rejected before model decoding and replaced from the network',async()=>{
  const f=fixture(), corrupt=f.buffer.slice(0); new Uint8Array(corrupt)[28]^=8;
  const {output,requests}=await load(f,corrupt);
  assert.deepEqual(new Uint8Array(output),new Uint8Array(f.buffer)); assert.equal(requests.length,4);
});
test('a cached different release length cannot replace the selected model',async()=>{
  const f=fixture(), {output,requests}=await load(f,new ArrayBuffer(32));
  assert.deepEqual(new Uint8Array(output),new Uint8Array(f.buffer));assert.equal(requests.length,4);
});
test('denied browser storage retains the normal verified network path',async()=>{
  const f=fixture();let segments=0;
  const bytes=await downloadCampusModel('/models/campus.glb', {
    supportsCompression:false, byteCache:{read:async()=>{throw Error('Quota');},write:async()=>{throw Error('Quota');}},
    fetchModel:async url=>url.includes('parts.json') ? Response.json(f.manifest) : (segments++,new Response(f.parts.find(p=>p.path===url).data)),
  });
  assert.equal(segments,3);assert.deepEqual(new Uint8Array(bytes),new Uint8Array(f.buffer));
});
test('cancellation during cache lookup cannot return a stale success',async()=>{
  const f=fixture(), controller=new AbortController();
  await assert.rejects(downloadCampusModel('/models/campus.glb', {
    signal:controller.signal, byteCache:{read:async()=>{controller.abort();return f.buffer;}},
    fetchModel:async()=>Response.json(f.manifest),
  }),{name:'AbortError'});
});

test('verified cache hits expose independent decoder views without a second full GLB', async () => {
  const {buffer, manifest} = fixture();
  const controller = new AbortController();
  let views;
  const returned = await downloadCampusModel('/models/campus.glb', {
    signal:controller.signal, fetchModel:async () => Response.json(manifest),
    byteCache:{read:async () => buffer}, onSegments:reader => { views = reader; },
  });
  assert.equal(returned, buffer);
  assert.equal(views.byteLength, buffer.byteLength);
  const bytes = await views.read(30, 6);
  assert.deepEqual(bytes, buffer.slice(30, 36));
  structuredClone(bytes, {transfer:[bytes]});
  assert.equal(bytes.byteLength, 0);
  assert.equal(hash(buffer), manifest.sha256);
  await assert.rejects(views.read(90, 7), RangeError);
  await assert.rejects(views.read(-1, 1), RangeError);
  controller.abort();
  await assert.rejects(views.read(0, 20), {name:'AbortError'});
});

// Deliberately vary both JSON and BIN offsets. The previous client only
// saved the complete GLB, with no range table or compressed data.
function campusFile(firstLength, mobile) {
  const lengths = [firstLength, 16, 16];
  const size = firstLength + 32;
  const binaryLength = Math.ceil(size / 4) * 4;
  const json = JSON.stringify({
    asset:{version:'2.0', generator:'export '.repeat(firstLength - 15)},
    buffers:[{byteLength:size}],
    bufferViews:lengths.map((byteLength, index) => ({
      buffer:0, byteOffset:index ? firstLength + (index - 1) * 16 : 0, byteLength,
    })),
    meshes:lengths.map((_, bufferView) => ({
      primitives:[{extensions:{KHR_draco_mesh_compression:{bufferView}}}],
    })),
  });
  const jsonLength = Math.ceil(json.length / 4) * 4;
  const start = jsonLength + 28;
  const data = Buffer.alloc(start + binaryLength);
  data.write('glTF');
  data.writeUInt32LE(2, 4);
  data.writeUInt32LE(data.length, 8);
  data.writeUInt32LE(jsonLength, 12);
  data.write('JSON', 16);
  data.write(json.padEnd(jsonLength), 20);
  data.writeUInt32LE(binaryLength, start - 8);
  data.write('BIN', start - 4);
  data.fill(1, start, start + firstLength);
  data.fill(2, start + firstLength, start + firstLength + 16);
  data.fill(3, start + firstLength + 16, start + size);
  const edges = [0, start + firstLength, start + firstLength + 16, data.length];
  const parts = lengths.map((_, i) => {
    const chunk = data.subarray(edges[i], edges[i + 1]);
    const sha256 = hash(chunk);
    return {sha256, bytes:chunk.length, data:chunk, ...(i ? {firstMesh:i} : {}),
      path:`/models/campus-${mobile ? 'mobile-' : ''}${i}-${sha256.slice(0,12)}.bin`};
  });
  const manifest = {bytes:data.length, sha256:hash(data), sourceModelSha256:'b'.repeat(64),
    parts:parts.map(({data,...descriptor}) => descriptor)};
  return {data, parts, manifest};
}

async function upgrade(mobile, previous, options = {}) {
  const {parts, data, manifest} = campusFile(17, mobile);
  const requests = [];
  const result = await downloadCampusModel('/models/campus.glb', {
    mobile, expectedSourceModel:manifest.sourceModelSha256, embeddedManifest:manifest,
    byteCache:{read:async (_, mode) => {
      assert.deepEqual(mode, {mobile, allowPrevious:true});
      return {previous};
    }},
    fetchModel:async path => {
      const id = parts.findIndex(p => p.path === path);
      requests.push(id);
      return new Response(parts[id].data);
    },
    ...options,
  });
  assert.ok(Buffer.from(result).equals(data));
  return requests.sort();
}

for (const mobile of [false, true]) {
  test(`a ${mobile ? 'mobile buffer' : 'desktop blob'} upgrades verified ranges across header and padding changes`, async () => {
    const previous = campusFile(16, mobile);
    const store = () => mobile ? previous.data.buffer : new Blob([previous.data]);
    assert.deepEqual(await upgrade(mobile, store()), [0]);
    // A corrupt middle range must never be accepted alongside a valid tail.
    previous.parts[1].data[3] ^= 1;
    assert.deepEqual(await upgrade(mobile, store()), [0, 1]);
    previous.data.writeUInt32LE(0xfffffff0, 12);
    assert.deepEqual(await upgrade(mobile, store()), [0, 1, 2]);
  });
}

test('a stalled legacy file cannot block the new header or keep a cancelled request alive', async () => {
  const file = new Blob([campusFile(16, false).data]);
  file.slice = () => ({arrayBuffer:() => new Promise(() => {})});
  const controller = new AbortController();
  let started;
  const ready = new Promise(resolve => { started = resolve; });
  const transfer = upgrade(false, file, {
    signal:controller.signal, onSegments:views => started(views),
  });
  const segments = await ready;
  const header = await segments.read(0, 4);
  assert.equal(new TextDecoder().decode(header), 'glTF');
  controller.abort();
  await assert.rejects(transfer, {name:'AbortError'});
  assert.deepEqual(await upgrade(false, file), [0, 1, 2]);
});
