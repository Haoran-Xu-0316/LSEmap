import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {downloadVerifiedModel} from '../src/model-loading.js';
import {campusByteCache} from '../src/model-byte-cache.js';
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
test('a stalled IndexedDB open yields to the overview transfer', async t => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'indexedDB');
  Object.defineProperty(globalThis, 'indexedDB', {
    configurable: true,
    value: {open: () => ({})},
  });
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'indexedDB', original);
    else delete globalThis.indexedDB;
  });
  t.mock.timers.enable({apis: ['setTimeout']});
  const lookup = campusByteCache.read(sha);
  t.mock.timers.tick(300);
  assert.equal(await lookup, null);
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
