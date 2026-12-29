import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {brotliCompressSync, brotliDecompressSync, gzipSync} from 'node:zlib';
import {downloadCampusModel, downloadVerifiedModel} from '../src/model-loading.js';
import worker from '../worker.js';
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
function fixture(mobile = false) {
  const bytes = new Uint8Array(120);
  const header = new DataView(bytes.buffer);
  header.setUint32(0,0x46546c67,true);header.setUint32(4,2,true);header.setUint32(8,bytes.length,true);
  for(let index=20;index<bytes.length;index++)bytes[index]=index;
  const parts = [0,40,80].map((begin,index)=>{
    const raw=bytes.slice(begin,begin+40),gzip=gzipSync(raw),sha256=hash(raw),compressedHash=hash(gzip);
    const stem = mobile ? `campus-mobile-${index}` : `campus-${index}`;
    return {path:`/models/${stem}-${sha256.slice(0,12)}.bin`,bytes:raw.length,sha256,
      compressed:{path:`/models/${stem}-${compressedHash.slice(0,12)}.bin.gz`,bytes:gzip.length,sha256:compressedHash,encoding:'gzip'},raw,gzip};
  });
  const manifest={bytes:bytes.length,sha256:hash(bytes),parts:parts.map(({raw,gzip,...part})=>part)};
  return {bytes,parts,manifest};
}
function transport(f, requests, override=()=>undefined) {
  return async (url,{signal}={})=>{
    signal?.throwIfAborted();requests.push(url);
    if(url.includes('parts.json'))return Response.json(f.manifest);
    const part=f.parts.find(part=>part.path===url||part.compressed.path===url);
    return override(url,part) ?? new Response(url.endsWith('.gz')?part.gzip:part.raw);
  };
}
test('rollouts refresh only the stale descriptor and never mix campus revisions', async () => {
  const current = 'a'.repeat(64), prior = 'b'.repeat(64);
  for (const mobile of [false, true]) {
    const f = fixture(mobile);
    const requests = [], reads = [];
    const serve = transport(f, requests);
    const descriptor = mobile ? '/models/mobile-campus.json' : '/models/campus-parts.json';
    const fetchModel = async (url, options) => {
      if (!url.startsWith(descriptor)) return serve(url, options);
      assert.equal(url, descriptor + '?v=' + current);
      reads.push(options.cache);
      const sourceModelSha256 = reads.length === 2 ? current : prior;
      return Response.json({...f.manifest, sourceModelSha256});
    };
    const load = () => downloadCampusModel('/models/campus.glb?v=' + current, {
      fetchModel, mobile, expectedSourceModel:current, byteCache:null,
    });
    assert.deepEqual(new Uint8Array(await load()), f.bytes);
    assert.deepEqual(reads, ['no-cache', 'reload']);
    assert.equal(requests.length, f.parts.length);
    requests.length = 0;
    await assert.rejects(load(), /segment revision differs/);
    assert.equal(reads.length, 4);
    assert.equal(requests.length, 0);
  }
});

test('gzip streams reconstruct every original byte and use no raw segment requests',async()=>{
  const f=fixture(),requests=[],progress=[];
  const actual=await downloadCampusModel('/models/campus.glb',{fetchModel:transport(f,requests),onProgress:e=>progress.push(e.loaded)});
  assert.deepEqual(new Uint8Array(actual),f.bytes);
  assert.equal(requests.filter(url=>url.endsWith('.gz')).length,3);
  assert.equal(requests.filter(url=>url.endsWith('.bin')).length,0);
  assert.equal(progress.at(-1),f.bytes.length);
});
test('clients without stream decompression load the exact raw model',async()=>{
  const f=fixture(),requests=[];
  const actual=await downloadCampusModel('/models/campus.glb',{supportsCompression:false,fetchModel:transport(f,requests)});
  assert.deepEqual(new Uint8Array(actual),f.bytes);
  assert.equal(requests.filter(url=>url.endsWith('.gz')).length,0);
  assert.equal(requests.filter(url=>url.endsWith('.bin')).length,3);
});
test('a corrupt gzip stream retries only its raw segment',async()=>{
  const f=fixture(),requests=[];
  const actual=await downloadCampusModel('/models/campus.glb',{fetchModel:transport(f,requests,
    (url,part)=>url===f.parts[1].compressed.path?new Response(new Uint8Array(10)):undefined)});
  assert.deepEqual(new Uint8Array(actual),f.bytes);
  assert.deepEqual(requests.filter(url=>url.endsWith('.bin')),[f.parts[1].path]);
});
test('corruption in both forms fails integrity validation and cancels siblings',async()=>{
  const f=fixture(),requests=[];let activeSignal;
  const fetchModel=transport(f,requests,(url,part)=>new Response(new Uint8Array(part.bytes)));
  await assert.rejects(downloadCampusModel('/models/campus.glb',{fetchModel:(url,options)=>{
    if(!url.includes('parts.json'))activeSignal=options.signal;
    return fetchModel(url,options);
  }}),/integrity/);
  assert.equal(activeSignal.aborted,true);
});
test('compressed segment paths cannot escape the published model directory',async()=>{
  const f=fixture(),requests=[];f.manifest.parts[0].compressed.path='https://untrusted.invalid/model.gz';
  await assert.rejects(downloadCampusModel('/models/campus.glb',{fetchModel:transport(f,requests)}),/Invalid campus segment index/);
  assert.equal(requests.length,1);
});

test('HTTP gzip bodies already decoded by fetch are never decompressed twice',async()=>{
  const f=fixture(),requests=[];
  const actual=await downloadCampusModel('/models/campus.glb',{fetchModel:transport(f,requests,
    (url,part)=>url.endsWith('.gz')?new Response(part.raw,{headers:{'Content-Encoding':'gzip'}}):undefined)});
  assert.deepEqual(new Uint8Array(actual),f.bytes);
  assert.equal(requests.filter(url=>url.endsWith('.bin')).length,0);
});

function withBrotli(fixture) {
  fixture.manifest.sourceModelSha256 = 'f'.repeat(64);
  for (const [index,segment] of fixture.parts.entries()) {
    segment.brotli = brotliCompressSync(segment.raw);
    const sha256 = hash(segment.brotli);
    fixture.manifest.parts[index].brotli = {
      path:segment.path.replace(/-[a-f0-9]{12}\.bin$/,`-${sha256.slice(0,12)}.bin.br`),
      encoding:'br', bytes:segment.brotli.length, sha256,
    };
  }
  return fixture;
}

test('the campus Worker serves the verified Brotli bytes for the requested release',async()=>{
  const f = withBrotli(fixture());
  const env = {ASSETS:{fetch:async request=>{
    const path = new URL(request.url).pathname;
    return path.endsWith('parts.json') ? Response.json(f.manifest) : new Response(f.parts[0].brotli);
  }}};
  const url = `https://campus.test/models/campus.glb?br=0&v=${f.manifest.sourceModelSha256}`;
  const pinned = `${url}&h=${f.manifest.parts[0].brotli.sha256}`;
  const response = await worker.fetch(new Request(pinned,{headers:{'Accept-Encoding':'gzip, br'}}),env);
  assert.equal(response.headers.get('Content-Encoding'),'br');
  assert.equal(response.headers.get('X-LSE-Model-Transport'),'brotli');
  assert.deepEqual(new Uint8Array(brotliDecompressSync(Buffer.from(await response.arrayBuffer()))),f.parts[0].raw);
  const declined = await worker.fetch(new Request(url,{headers:{'Accept-Encoding':'gzip, br;q=0'}}),env);
  assert.equal(declined.status,406);
  const stale = await worker.fetch(new Request(url.replace('f'.repeat(64),'e'.repeat(64)),{
    headers:{'Accept-Encoding':'br'},
  }),env);
  assert.equal(stale.status,404);
  const previousEncoding = await worker.fetch(new Request(`${url}&h=${'0'.repeat(64)}`, {
    headers:{'Accept-Encoding':'br'},
  }),env);
  assert.equal(previousEncoding.status,404);
  assert.equal(previousEncoding.headers.get('Cache-Control'),'no-store');
  const legacy = await worker.fetch(new Request(url,{headers:{'Accept-Encoding':'br'}}),env);
  assert.equal(legacy.status,200);
});

test('a segment pin follows identical bytes across releases and rejects stale or absent pins', async () => {
  for (const mobile of [false, true]) {
    const f = withBrotli(fixture(mobile));
    const part = f.manifest.parts[1].brotli;
    const env = {ASSETS:{fetch:async request => {
      const {pathname} = new URL(request.url);
      if (pathname === part.path) return new Response(f.parts[1].brotli);
      assert.equal(pathname, mobile ? '/models/mobile-campus.json' : '/models/campus-parts.json');
      return Response.json(f.manifest);
    }}};
    const url = 'https://campus.test/models/campus.glb?br=' + (mobile ? 'mobile-1' : '1');
    const pin = '&h=' + part.sha256;
    const get = (query, headers) => worker.fetch(new Request(url + query, {
      headers:{'Accept-Encoding':'br', ...headers},
    }), env);
    const response = await get(pin);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('ETag'), '"' + part.sha256 + '"');
    assert.match(response.headers.get('Cache-Control'), /immutable/);
    assert.ok(Buffer.from(await response.arrayBuffer()).equals(f.parts[1].brotli));
    const oldRevision = f.manifest.sourceModelSha256;
    f.manifest.sourceModelSha256 = 'b'.repeat(64);
    assert.equal((await get(pin, {'If-None-Match':response.headers.get('ETag')})).status, 304);
    for (const query of ['', '&h=', '&h=broken', pin + '&v=', pin + '&v=' + oldRevision, '&h=' + 'e'.repeat(64)]) {
      const denied = await get(query);
      assert.equal(denied.status, 404);
      assert.equal(denied.headers.get('Cache-Control'), 'no-store');
    }
  }
});

test('HTTP-decoded Brotli uses gzip only for the segment a static preview cannot serve',async()=>{
  const f = withBrotli(fixture());
  const requests = [];
  const mock = transport(f,requests,(url)=>{
    if (!url.includes('?br=')) return;
    const index = Number(new URL(url,'https://campus.test').searchParams.get('br'));
    if (index===1) return new Response(f.bytes);
    return new Response(f.parts[index].raw,{headers:{'Content-Encoding':'br','X-LSE-Model-Transport':'brotli'}});
  });
  const actual = await downloadCampusModel('/models/campus.glb',{fetchModel:mock});
  assert.deepEqual(new Uint8Array(actual),f.bytes);
  assert.equal(requests.filter(url=>url.includes('?br=')).length,3);
  for (const url of requests.filter(path=>path.includes('?br='))) {
    const query = new URL(url,'https://campus.test').searchParams;
    assert.equal(query.has('v'), false);
    assert.equal(query.get('h'),f.manifest.parts[Number(query.get('br'))].brotli.sha256);
  }
  assert.deepEqual(requests.filter(url=>url.endsWith('.gz')),[f.parts[1].compressed.path]);
  assert.equal(requests.filter(url=>url.endsWith('.bin')).length,0);
});

test('static HTTP previews use gzip without probing the Worker route',async()=>{
  const f = withBrotli(fixture(true));
  const requests = [];
  const received = await downloadCampusModel('/models/details/campus-mobile-current.glb', {
    fetchModel:transport(f,requests), mobile:true, supportsBrotli:false, byteCache:null,
    embeddedManifest:f.manifest, expectedSourceModel:f.manifest.sourceModelSha256,
  });
  assert.deepEqual(new Uint8Array(received),f.bytes);
  assert.equal(requests.filter(path=>path.includes('?br=')).length,0);
  assert.equal(requests.filter(path=>path.endsWith('.bin.gz')).length,f.parts.length);
});

test('a mobile Brotli request without headers switches to the verified gzip asset', async () => {
  const f = withBrotli(fixture());
  const brotli = `/models/campus.glb?br=mobile&v=${f.manifest.sourceModelSha256}`;
  const gzip = `/models/details/campus-mobile-${f.manifest.sha256.slice(0,12)}.glb.gz`;
  const requests = [];
  let stalledSignal;
  const received = await downloadVerifiedModel(brotli, {
    signal: AbortSignal.timeout(500),
    fallbackIdleTimeout: 20,
    fallbackUrls: [gzip],
    expectedBytes: f.bytes.length,
    expectedSha256: f.manifest.sha256,
    byteCache: null,
    fetchModel(url, {signal}) {
      requests.push(url);
      if (url === gzip) return new Response(gzipSync(f.bytes));
      stalledSignal = signal;
      return new Promise((_resolve, reject) => signal.addEventListener('abort',
        () => reject(signal.reason), {once:true}));
    },
  });
  assert.deepEqual(new Uint8Array(received), f.bytes);
  assert.deepEqual(requests, [brotli,gzip]);
  assert.equal(stalledSignal.aborted, true);
});

for (const mobile of [false, true]) {
  const profile = mobile ? 'mobile' : 'desktop';
  test(`a stalled ${profile} segment retries alone and verified siblings stay readable`, async t => {
    t.mock.timers.enable({apis:['setTimeout']});
    const f = withBrotli(fixture(mobile));
    const raw = mobile ? `/models/details/campus-mobile-${f.manifest.sha256.slice(0,12)}.glb` : '/models/campus.glb';
    const requests = [];
    let publish, stalledSignal;
    const ready = new Promise(resolve => { publish = resolve; });
    const transfer = downloadCampusModel(raw, {
      mobile, expectedSourceModel:f.manifest.sourceModelSha256, embeddedManifest:mobile ? f.manifest : undefined,
      signal:AbortSignal.timeout(500), fallbackIdleTimeout:20, byteCache:null, onSegments:publish,
      fetchModel(url, {signal}) {
        requests.push(url);
        if (!mobile && url.includes('parts.json')) return Response.json(f.manifest);
        const selection = new URL(url,'https://campus.test').searchParams.get('br');
        if (!selection) {
          assert.equal(url,f.parts[1].compressed.path);
          assert(stalledSignal.aborted);
          return new Response(f.parts[1].gzip);
        }
        const index = Number(selection.at(-1));
        assert.equal(selection, mobile ? 'mobile-' + index : String(index));
        const {raw:bytes} = f.parts[index];
        const headers = {'Content-Encoding':'br','X-LSE-Model-Transport':'brotli'};
        if (index !== 1) return new Response(bytes,{headers});
        stalledSignal = signal;
        return new Response(new ReadableStream({start(controller) {
          controller.enqueue(bytes.subarray(0,12));
          signal.addEventListener('abort', () => controller.error(signal.reason), {once:true});
        }}),{headers});
      },
    });
    // Verify both independent reads before advancing the idle timer. A busy
    // test runner must not make an unrelated checksum look like a lost socket.
    const published = await Promise.race([ready,transfer]);
    assert.equal(published.byteLength,f.bytes.length);
    for (const index of [0,2]) {
      const data = await published.read(index * 40,40);
      assert.deepEqual(new Uint8Array(data),f.parts[index].raw);
    }
    t.mock.timers.tick(19);
    assert.equal(stalledSignal.aborted, false);
    t.mock.timers.tick(1);
    assert.equal(stalledSignal.aborted, true);
    assert.deepEqual(new Uint8Array(await transfer), f.bytes);
    assert.deepEqual(requests.filter(path=>path.endsWith('.gz')),[f.parts[1].compressed.path]);
    assert.equal(requests.filter(path=>path.includes('?br=')).length,3);
  });
}

test('the mobile Worker selects the requested asset from the mobile descriptor', async () => {
  const f = withBrotli(fixture(true));
  const part = f.manifest.parts[1];
  const paths = [];
  const environment = {ASSETS:{async fetch(request) {
    const path = new URL(request.url).pathname;
    paths.push(path);
    return path === '/models/mobile-campus.json' ? Response.json(f.manifest) : new Response(f.parts[1].brotli);
  }}};
  const url = `https://campus.test/models/campus.glb?br=mobile-1&v=${f.manifest.sourceModelSha256}`;
  const response = await worker.fetch(new Request(url,{headers:{'Accept-Encoding':'br'}}),environment);
  assert.deepEqual(paths,['/models/mobile-campus.json',part.brotli.path]);
  assert.equal(response.headers.get('Content-Encoding'),'br');
  assert.deepEqual(new Uint8Array(brotliDecompressSync(Buffer.from(await response.arrayBuffer()))),f.parts[1].raw);
});

test('a preferred transfer can exceed its idle limit while bytes keep arriving', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const f = withBrotli(fixture());
  const brotli = `/models/campus.glb?br=mobile&v=${f.manifest.sourceModelSha256}`;
  const requests = [];
  let writer, resolveProgress;
  const received = downloadVerifiedModel(brotli, {
    fallbackIdleTimeout: 20,
    fallbackUrls: ['/models/details/fallback.glb'],
    expectedSha256: f.manifest.sha256,
    expectedBytes: f.bytes.length,
    onProgress: () => resolveProgress(),
    byteCache: null,
    fetchModel(url) {
      requests.push(url);
      const body = new ReadableStream({start(controller) { writer = controller; }});
      return new Response(body, {headers:{'Content-Encoding':'br','X-LSE-Model-Transport':'brotli'}});
    },
  });
  for (let offset = 0; offset < f.bytes.length; offset += 30) {
    const progress = new Promise(resolve => { resolveProgress = resolve; });
    t.mock.timers.tick(15);
    writer.enqueue(f.bytes.subarray(offset,offset+30));
    await progress;
  }
  writer.close();
  assert.deepEqual(new Uint8Array(await received), f.bytes);
  assert.deepEqual(requests,[brotli]);
});
