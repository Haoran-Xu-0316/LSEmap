import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {brotliDecompressSync, gunzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import worker from '../worker.js';
const origin='https://lsemap.example';
const assets={fetch:async request=>{
 try {const bytes=await readFile('dist'+new URL(request.url).pathname);return new Response(bytes);}
 catch{return new Response(null,{status:404});}
}};
test('HTTPS overview negotiates the verified navigation bytes without a manifest round trip', async () => {
  const html = await readFile('dist/index.html', 'utf8');
  const {navigation} = JSON.parse(html.match(/<script id="campus-transport" type="application\/json">([^<]+)/)[1]);
  const url = origin + '/models/campus.glb?overview=' + navigation.sha256.slice(0, 16);
  const get = (encoding, options = {}, binding = assets) => worker.fetch(new Request(url, {
    method:options.method, headers:{'Accept-Encoding':encoding, ...options.headers},
  }), {ASSETS:binding});
  const visited = [];
  const traced = {fetch(request) {
    visited.push(new URL(request.url).pathname);
    return assets.fetch(request);
  }};
  const br = await get('gzip, br', {}, traced);
  expect(visited).toEqual([navigation.url.replace(/\.gz$/, '.br')]);
  expect(br.status).toBe(200);
  expect(br.headers.get('Content-Encoding')).toBe('br');
  expect(br.headers.get('Vary')).toBe('Accept-Encoding');
  const raw = brotliDecompressSync(Buffer.from(await br.arrayBuffer()));
  expect(raw.length).toBe(navigation.bytes);
  expect(createHash('sha256').update(raw).digest('hex')).toBe(navigation.sha256);
  const etag = br.headers.get('ETag');
  expect((await get('br', {headers:{'If-None-Match':etag}})).status).toBe(304);
  const head = await get('br', {method:'HEAD'});
  expect(head.headers.get('ETag')).toBe(etag);
  expect(head.body).toBeNull();
  const withoutBrotli = {fetch:request => request.url.endsWith('.br')
    ? new Response(null, {status:404}) : assets.fetch(request)};
  for (const fallback of [await get('br;q=0, gzip'), await get('br, gzip', {}, withoutBrotli)]) {
    expect(fallback.headers.get('Content-Encoding')).toBe('gzip');
    expect(fallback.headers.get('ETag')).not.toBe(etag);
    expect(gunzipSync(Buffer.from(await fallback.arrayBuffer())).equals(raw)).toBe(true);
  }
  expect((await get('identity')).status).toBe(406);
  expect((await get('br', {}, withoutBrotli)).status).toBe(503);
  expect((await worker.fetch(new Request(url + '/extra'), {ASSETS:traced})).status).toBe(404);
  expect(visited).toHaveLength(1);
});

test('campus transport reconstructs exact GLB and supports cache validation',async()=>{
 const source=await readFile('dist/models/campus.glb');
 const response=await worker.fetch(new Request(origin+'/models/campus.glb'),{ASSETS:assets});
 expect(response.status).toBe(200);expect(response.headers.get('Content-Length')).toBe(String(source.length));
 expect(Buffer.from(await response.arrayBuffer()).equals(source)).toBe(true);
 const cached=await worker.fetch(new Request(origin+'/models/campus.glb',{headers:{'If-None-Match':response.headers.get('ETag')}}),{ASSETS:assets});
 expect(cached.status).toBe(304);
 const head=await worker.fetch(new Request(origin+'/models/campus.glb',{method:'HEAD'}),{ASSETS:assets});
 expect(head.body).toBeNull();expect(head.headers.get('ETag')).toBe(response.headers.get('ETag'));
});
test('missing campus segment returns failure instead of partial geometry',async()=>{
 const partial={fetch:request=>new URL(request.url).pathname.endsWith('.bin')?Promise.resolve(new Response(null,{status:404})):assets.fetch(request)};
 const response=await worker.fetch(new Request(origin+'/models/campus.glb'),{ASSETS:partial});
 expect(response.status).toBe(503);
});
