import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {HDRLoader} from 'three/addons/loaders/HDRLoader.js';
import {compileCampusShaders,warmNavigationShaders,outdoorSkyVisible,loadOutdoorEnvironment,fetchDaylightBytes,SKY_URL,SKY_BACKDROP_URL} from '../src/outdoor-environment.js';

test('lighting compilation restores scene state before yielding and on failure',async()=>{
 const camera={}, campus={}, oldLight={}, newLight={}, screen={}, pass={};
 const scene={environment:oldLight};
 let active=screen, finish, temporary;
 const renderer={
  extensions:{has:name=>name==='KHR_parallel_shader_compile'},
  getRenderTarget:()=>active, setRenderTarget:value=>{active=value;},
  compileAsync(root,lens,lighting){
   assert.equal(root,campus);
   assert.equal(lens,camera);
   assert.equal(lighting.environment,newLight);
   assert.equal(active,pass);
   return new Promise(resolve=>{finish=resolve;});
  },
 };
 const viewer={renderer,camera,scene};
 const pending=compileCampusShaders(viewer,campus,{target:pass,environment:newLight});
 assert.equal(active,screen);
 assert.equal(scene.environment,oldLight);
 finish();
 await pending;
 renderer.compileAsync=()=>{
  active.addEventListener('dispose',()=>{temporary='disposed';});
  throw Error('driver rejected program');
 };
 assert.throws(()=>compileCampusShaders(viewer,campus,{environment:newLight}),/driver rejected/);
 assert.equal(temporary,'disposed');
 assert.equal(active,screen);
 assert.equal(scene.environment,oldLight);
 renderer.extensions.has=()=>false;
 assert.equal(compileCampusShaders(viewer,campus,{environment:newLight}),undefined);
 assert.equal(active,screen);
});

test('navigation can still draw when background compilation rejects or never reports ready', {timeout:1500}, async()=>{
 const scene={environment:{}}, screen={}, old=scene.environment;
 let active=screen, calls=0;
 const renderer={
  extensions:{has:()=>true},
  getRenderTarget:()=>active, setRenderTarget:value=>{active=value;},
  compileAsync(){
   calls++;
   if (calls===1) return Promise.reject(Error('driver error'));
   return new Promise(()=>{});
  },
 };
 for (const environment of [undefined,{}]) {
  await warmNavigationShaders({renderer,scene}, {}, environment);
  assert.equal(scene.environment,old);
  assert.equal(active,screen);
 }
 assert.equal(calls,2);
});

test('outdoor navigation keeps its sky while rooms and isolated elevations stay neutral',()=>{
 for (const y of [-1,-.65,-.387,-.27,-.22,0,.4,1]) {
  assert.equal(outdoorSkyVisible('campus',y),true);
  assert.equal(outdoorSkyVisible('campus',y,true),true);
  assert.equal(outdoorSkyVisible('campus',y,true,true),false);
  assert.equal(outdoorSkyVisible('interior',y,true),false);
 }
 assert.equal(outdoorSkyVisible('detail',-.10),true);
});

test('fixed CC0 panorama is an intact 1k HDR below the optional delivery budget',async()=>{
 const bytes=await readFile(new URL('../public'+SKY_URL,import.meta.url));
 const manifest=JSON.parse(await readFile('web/public/environment/sources.json','utf8'));
 const record=manifest.assets.find(asset=>asset.path===SKY_URL);
 assert.equal(bytes.length,record.bytes);assert.ok(bytes.length<2_000_000);
 assert.equal(createHash('sha256').update(bytes).digest('hex'),record.sha256);
 const image=new HDRLoader().parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
 assert.equal(image.width,1024);assert.equal(image.height,512);
});

test('failed optional sky keeps the startup environment and disposed viewers never start a request',async()=>{
 const previousFetch=globalThis.fetch;let requests=0;
 globalThis.fetch=async()=>{requests++;throw Error('Offline');};
 try{
  const sentinel={texture:{startup:true}},scene={environment:sentinel.texture};
  const viewer={disposed:false,environmentTarget:sentinel,scene,loadController:new AbortController(),canvas:{dataset:{}}};
  assert.equal(await loadOutdoorEnvironment(viewer),false);
  assert.equal(viewer.canvas.dataset.skyReady,'fallback');assert.equal(scene.environment,sentinel.texture);assert.equal(requests,2);
  viewer.disposed=true;assert.equal(await loadOutdoorEnvironment(viewer),false);assert.equal(requests,2);
 }finally{globalThis.fetch=previousFetch;}
});

test('an abort during response decoding cannot replace the startup environment',async()=>{
 const previousFetch=globalThis.fetch,controller=new AbortController();
 const sentinel={texture:{startup:true}},scene={environment:sentinel.texture};
 globalThis.fetch=async(_url,options)=>{
  assert.equal(options.signal,controller.signal);
  return {ok:true,arrayBuffer:async()=>{controller.abort();return new ArrayBuffer(0);}};
 };
 try{
  const viewer={disposed:false,environmentTarget:sentinel,scene,loadController:controller,canvas:{dataset:{}}};
  assert.equal(await loadOutdoorEnvironment(viewer),false);
  assert.equal(scene.environment,sentinel.texture);assert.equal(viewer.environmentTarget,sentinel);assert.equal(viewer.skyTexture,undefined);
 }finally{globalThis.fetch=previousFetch;}
});

test('daylight transfer restores the exact HDR and retries only damaged packs',async()=>{
 const original=Buffer.from([35,63,82,65,68,73,65,78,67,69,0,255,0,1]);
 const pack={url:'/packed',bytes:original.length,sha256:createHash('sha256').update(original).digest('hex')};
 const delta=original.map((n,i)=>n-(original[i-1]??0));
 for(const kind of ['gzip','decoded','corrupt','missing','raw']){
  const calls=[];
  const bytes=await fetchDaylightBytes(new AbortController().signal,kind==='raw'?null:pack,async url=>{
   calls.push(url);
   if(url===SKY_URL)return new Response(original);
   if(kind==='missing')return new Response(null,{status:404});
   if(kind==='decoded')return new Response(delta,{headers:{'Content-Encoding':'gzip'}});
   return new Response(gzipSync(kind==='corrupt'?original:delta));
  });
  assert.deepEqual(Buffer.from(bytes),original);
  assert.deepEqual(calls,kind==='raw'?[SKY_URL]:['missing','corrupt'].includes(kind)?[pack.url,SKY_URL]:[pack.url]);
 }
 const controller=new AbortController();
 const calls=[];
 await assert.rejects(fetchDaylightBytes(controller.signal,pack,async url=>{
  calls.push(url);controller.abort();return new Response(gzipSync(delta));
 }),{name:'AbortError'});
 assert.deepEqual(calls,[pack.url]);
});

test('the sky photo can be displayed before the HDR arrives and survives a lighting failure',async t=>{
 let release;
 const pending=new Promise(resolve=>{release=resolve;});
 t.mock.method(globalThis,'fetch',async url=>url===SKY_BACKDROP_URL?new Response('sky'):pending);
 const oldBitmap=globalThis.createImageBitmap;
 globalThis.createImageBitmap=async()=>({close(){}});
 t.after(()=>{if(oldBitmap)globalThis.createImageBitmap=oldBitmap;else delete globalThis.createImageBitmap;});
 const viewer={loadController:new AbortController(),canvas:{dataset:{}},renderer:{},
  skySurround:{material:{uniforms:{sky:{value:null}}}},streetReflections:{skyReady:{value:0}},
  renderPipeline:{resetHistory(){}}};
 const ready=loadOutdoorEnvironment(viewer);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(viewer.canvas.dataset.skyBackdropReady,'true');
 assert.equal(viewer.canvas.dataset.skyReady,undefined);
 assert.equal(viewer.streetReflections.skyReady.value,1);
 release(new Response(null,{status:503}));
 assert.equal(await ready,false);
 assert.equal(viewer.canvas.dataset.skyReady,'fallback');
 assert.equal(viewer.skySurround.material.uniforms.sky.value,viewer.skyBackdrop);
 viewer.skyBackdrop.dispose();
});
