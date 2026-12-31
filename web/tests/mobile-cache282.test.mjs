import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {downloadVerifiedModel} from '../src/model-loading.js';
import {campusByteCache, persistCampusBytes} from '../src/model-byte-cache.js';
const good=new Uint8Array(80);const header=new DataView(good.buffer);
header.setUint32(0,0x46546c67,true);header.setUint32(4,2,true);header.setUint32(8,good.length,true);good.fill(19,20);
const sha=createHash('sha256').update(good).digest('hex');
const options={expectedSha256:sha,expectedBytes:good.length};
const packed=gzipSync(good);
const url='/models/details/campus-mobile-'+sha.slice(0,12)+'.glb.gz';

test('verified mobile bytes reopen without another model transfer',async()=>{
 let transfers=0;
 const result=await downloadVerifiedModel(url,{...options,byteCache:{read:async()=>good.buffer},fetchModel:async()=>{transfers++;return new Response(packed);}});
 assert.deepEqual(new Uint8Array(result),good);assert.equal(transfers,0);
});
function replaceGlobal(t, name, value) {
  const original = Object.getOwnPropertyDescriptor(globalThis, name);
  Object.defineProperty(globalThis, name, {configurable: true, value});
  t.after(() => {
    if (original) Object.defineProperty(globalThis, name, original);
    else delete globalThis[name];
  });
}

function storage(t) {
  const tab = new Map();
  const store = {
    get() { return {result: store.record}; },
    put(record, key) { store.record = record; return {result: key}; },
  };
  const requests = [];
  replaceGlobal(t, 'sessionStorage', {
    getItem: key => tab.get(key), setItem: (key, value) => tab.set(key, value),
  });
  replaceGlobal(t, 'indexedDB', {
    open() {
      const transaction = {objectStore: () => ({
        get: () => transaction.entry = store.get(),
        put: (...args) => transaction.entry = store.put(...args),
      })};
      const request = {
        result: {transaction: () => transaction, close() { request.closed = true; }},
        commit() { transaction.entry.onsuccess(); transaction.oncomplete(); },
      };
      requests.push(request);
      return request;
    },
  });
  t.mock.timers.enable({apis: ['setTimeout']});
  return {store, requests, tab};
}

test('a stalled IndexedDB open yields to the overview transfer and closes a late handle', async t => {
  const {requests} = storage(t);
  const lookup = campusByteCache.read(sha);
  t.mock.timers.tick(300);
  assert.equal(await lookup, null);
  requests[0].onsuccess();
  assert.equal(requests[0].closed, true);
});

test('an open taking 240 ms still allows the next 12 ms record read', async t => {
  const {store, requests} = storage(t);
  store.record = {sha256: sha, buffer: good.buffer};
  const pending = campusByteCache.read(sha);
  t.mock.timers.tick(240);
  requests[0].onsuccess();
  t.mock.timers.tick(12);
  requests[0].commit();
  assert.equal(await pending, good.buffer);
  const stalled = campusByteCache.read(sha);
  requests[1].onsuccess();
  t.mock.timers.tick(450);
  assert.equal(await stalled, null);
  assert.equal(requests[1].closed, true);
});

test('a verified read restores the warm deadline if the writer left before commit', async t => {
  const {store, requests, tab} = storage(t);
  store.record = {sha256:sha, buffer:good.buffer};
  const pending = downloadVerifiedModel(url, {...options, byteCache:campusByteCache,
    fetchModel: () => assert.fail('A verified record should prevent a new transfer')});
  requests[0].onsuccess();
  requests[0].commit();
  assert.equal(await pending, good.buffer);
  assert.equal(tab.get('lsemap-model-bytes'), sha);
  const next = campusByteCache.read(sha);
  t.mock.timers.tick(340);
  requests[1].onsuccess();
  requests[1].commit();
  assert.equal(await next, good.buffer);
});

test('only a committed matching model gets extra open time and it stays bounded', async t => {
  const {store, requests, tab} = storage(t);
  const write = campusByteCache.write(sha, good.buffer, {mobile: true});
  requests[0].onsuccess();
  assert.equal(tab.size, 0);
  requests[0].commit();
  await write;
  assert.equal(store.record.buffer, good.buffer);
  const next = campusByteCache.read(sha);
  t.mock.timers.tick(340);
  requests[1].onsuccess();
  requests[1].commit();
  assert.equal(await next, good.buffer);
  const other = campusByteCache.read('0'.repeat(64));
  t.mock.timers.tick(300);
  assert.equal(await other, null);
  const stalled = campusByteCache.read(sha);
  t.mock.timers.tick(800);
  assert.equal(await stalled, null);
});

test('a cached desktop file has time to finish but cannot stall startup', async t => {
  const {store, requests} = storage(t);
  const write = campusByteCache.write(sha, good.buffer, {mobile: false});
  requests[0].onsuccess();
  requests[0].commit();
  await write;
  const file = store.record.blob;
  assert(file instanceof Blob);
  function lookup() {
    const pending = campusByteCache.read(sha);
    const request = requests.at(-1);
    t.mock.timers.tick(180);
    request.onsuccess();
    request.commit();
    return pending;
  }
  let finish;
  file.arrayBuffer = () => new Promise(resolve => { finish = resolve; });
  const reading = lookup();
  await Promise.resolve();
  t.mock.timers.tick(500);
  finish(good.buffer);
  assert.equal(await reading, good.buffer);

  const stalled = lookup();
  await Promise.resolve();
  t.mock.timers.tick(1500);
  assert.equal(await stalled, null);
  finish(good.buffer);
});

test('mobile cache format follows the overview transport even above 16 MiB', async t => {
  const {store, requests} = storage(t);
  const bytes = new ArrayBuffer(17 * 1024 * 1024);
  const pending = campusByteCache.write(sha, bytes, {mobile: true});
  requests[0].onsuccess();
  requests[0].commit();
  await pending;
  assert.equal(store.record.buffer, bytes);
  assert.equal(store.record.blob, undefined);
});

test('only Blob-specific write errors retry once with the original desktop bytes', async t => {
  const {store, requests, tab} = storage(t);
  for (const [name, message, retry] of [
    ['UnknownError', 'Error preparing Blob/File data to be stored in object store', true],
    ['DataCloneError', 'Value could not be cloned', true],
    ['QuotaExceededError', 'Storage is full', false],
    ['UnknownError', 'Storage unavailable', false],
    ['NotAllowedError', 'Private storage disabled', false],
  ]) {
    tab.clear();
    const writes = [];
    let failed;
    store.put = (record, key) => {
      writes.push(record);
      if (writes.length === 1) {
        failed = {error:new DOMException(message, name)};
        return failed;
      }
      return {result:key};
    };
    const before = requests.length;
    const write = campusByteCache.write(sha, good.buffer);
    requests[before].onsuccess();
    assert.ok(writes[0].blob instanceof Blob);
    failed.onerror();
    await Promise.resolve();
    assert.equal(requests.length - before, retry ? 2 : 1);
    if (retry) {
      requests[before + 1].onsuccess();
      requests[before + 1].commit();
      assert.deepEqual(writes[1], {sha256:sha, buffer:good.buffer});
    }
    await write;
    assert.equal(tab.get('lsemap-model-bytes'), retry ? sha : undefined);
  }
});

test('the first idle window stores verified bytes and skips cancelled writes', async t => {
  const callbacks = [], writes = [];
  replaceGlobal(t, 'requestIdleCallback', (callback, options) => {
    assert(options.timeout > 0 && options.timeout <= 400);
    callbacks.push(callback);
  });
  const cache = {write: (...args) => writes.push(args)};
  const controller = new AbortController();
  persistCampusBytes(cache, sha, good.buffer, controller.signal, {mobile: true});
  assert.equal(writes.length, 0);
  await callbacks.shift()();
  persistCampusBytes(cache, sha, good.buffer, controller.signal);
  controller.abort();
  await callbacks.shift()();
  assert.deepEqual(writes, [[sha, good.buffer, {mobile: true}]]);
});

test('corrupt cached bytes fall back to the unchanged verified network payload',async()=>{
 const bad=good.slice();bad[40]^=1;let transfers=0;
 const result=await downloadVerifiedModel(url,{...options,byteCache:{read:async()=>bad.buffer,write:async()=>{}},fetchModel:async()=>{transfers++;return new Response(packed);}});
 assert.deepEqual(new Uint8Array(result),good);assert.equal(transfers,1);
});
test('missing compressed asset retries the original file with identical checksum and priority',async()=>{
 const calls=[],fallbackUrl=url.slice(0,-3);
 const result=await downloadVerifiedModel(url,{...options,fallbackUrl,byteCache:null,priority:'high',fetchModel:async(path,init)=>{
  calls.push({path,priority:init.priority});return path===url?new Response(null,{status:404}):new Response(good);
 }});
 assert.deepEqual(new Uint8Array(result),good);assert.deepEqual(calls,[{path:url,priority:'high'},{path:fallbackUrl,priority:'high'}]);
});

test('an unavailable Brotli endpoint keeps the verified mobile gzip fallback',async()=>{
 const br=`/models/campus.glb?br=mobile&v=${sha}`;
 const calls=[];
 const result=await downloadVerifiedModel(br,{
  ...options,byteCache:null,fallbackUrls:[url,url.slice(0,-3)],
  fetchModel:async path=>{
   calls.push(path);
   return path===br?new Response(null,{status:406}):new Response(packed);
  },
 });
 assert.deepEqual(new Uint8Array(result),good);
 assert.deepEqual(calls,[br,url]);
});
test('an HTTP-decoded gzip model validates without fetching the fallback', async () => {
  const calls = [];
  const body = new ReadableStream({ start(controller) {
    controller.enqueue(good.subarray(0, 2));
    controller.enqueue(good.subarray(2, 3));
    controller.enqueue(good.subarray(3));
    controller.close();
  } });
  const result = await downloadVerifiedModel(url, {
    ...options, byteCache: null, fallbackUrl: url.slice(0, -3),
    fetchModel: async path => {
      calls.push(path);
      return path === url ? new Response(body, {headers: {'Content-Encoding': 'gzip'}}) : new Response(good);
    },
  });
  assert.deepEqual(new Uint8Array(result), good);
  assert.deepEqual(calls, [url]);
});
test('a gzip payload inside an HTTP encoding is still unpacked once', async () => {
  const calls = [];
  const result = await downloadVerifiedModel(url, {
    ...options, byteCache: null, fallbackUrl: url.slice(0, -3),
    fetchModel: async path => {
      calls.push(path);
      return path === url ? new Response(packed, {headers: {'Content-Encoding': 'gzip'}}) : new Response(good);
    },
  });
  assert.deepEqual(new Uint8Array(result), good);
  assert.deepEqual(calls, [url]);
});
test('known-size transfer rejects truncation before decoding',async()=>{
 await assert.rejects(downloadVerifiedModel('/models/example.glb',{...options,byteCache:null,fetchModel:async()=>new Response(good.slice(0,-1))}),{name:'ModelIntegrityError'});
});
test('cancellation during the mobile cache lookup starts no transfer',async()=>{
 const controller=new AbortController();let transfers=0;
 await assert.rejects(downloadVerifiedModel(url,{...options,signal:controller.signal,byteCache:{read:async()=>{controller.abort();return good.buffer;}},fetchModel:async()=>{transfers++;}}),{name:'AbortError'});
 assert.equal(transfers,0);
});
test('a browser without stream decompression can still use the original verified file',async()=>{
 const decompressor=globalThis.DecompressionStream,calls=[];
 try{
  globalThis.DecompressionStream=undefined;
  const result=await downloadVerifiedModel(url,{...options,fallbackUrl:url.slice(0,-3),byteCache:null,fetchModel:async path=>{calls.push(path);return new Response(path===url?packed:good);}});
  assert.deepEqual(new Uint8Array(result),good);assert.deepEqual(calls,[url,url.slice(0,-3)]);
 }finally{globalThis.DecompressionStream=decompressor;}
});
