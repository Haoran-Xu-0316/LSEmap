/** Private production-viewer before/after captures; closes browser and server. */
import {createServer} from 'vite';
import {chromium} from 'playwright';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {galleryRendererSignature} from './gallery_signature.mjs';

const out='result/blender/cbg284';
const manifest=JSON.parse(await readFile(`${out}/private-export.json`,'utf8'));
const frame=JSON.parse(await readFile(`${out}/native-inspection.json`,'utf8')).frame;
const catalogue=JSON.parse(await readFile('web/public/models/catalogue.json','utf8'));
const oldGallery=JSON.parse(await readFile('web/public/gallery-manifest.json','utf8'));
assert.equal(catalogue.sourceModelSha256,manifest.baselineSha256);
const toWeb=([x,y,z])=>[
  frame.origin_G7_SW_world[0]+x*frame.x_unit_SW[0]+y*frame.y_unit_SE_rear[0],z,
  -(frame.origin_G7_SW_world[1]+x*frame.x_unit_SW[1]+y*frame.y_unit_SE_rear[1])
];
const jobs=[
 {id:'whole',view:oldGallery.images.find(x=>x.name==='cbg-exterior').view},
 {id:'houghton-upper-glass',view:{position:toWeb([8,-52,22]),target:toWeb([13,-15,20]),fov:32}},
 {id:'teaching-end-glass',view:{position:toWeb([-34,-28,16]),target:toWeb([-13,-10,13]),fov:35}},
];
const payload={assets:manifest.outputs,baseline:manifest.baselineSha256};
const html=`<!doctype html><link rel="icon" href="data:,"><style>html,body{margin:0}#canvas{width:1400px;height:1120px}#labels{display:none}</style><div id="canvas"></div><div id="labels"></div><script type="module">
import {CampusViewer} from '/src/viewer.js';
const options=${JSON.stringify(payload)};
const phase=new URLSearchParams(location.search).get('phase');
const catalogue=await(await fetch('/models/catalogue.json')).json();
const building=catalogue.buildings.find(b=>b.code==='CBG');
building.detailedExterior={...building.detailedExterior,url:'/__cbg284-assets/'+phase+'.glb',sha256:options.assets[phase].sha256,bytes:options.assets[phase].bytes};
const viewer=new CampusViewer(document.querySelector('#canvas'),document.querySelector('#labels'),catalogue.buildings,()=>{},()=>{throw Error('WebGL context lost')},()=>{},catalogue.sourceModelSha256);
await viewer.load();await viewer.environmentReady;viewer.toggleLabels(false);viewer.select(building);await viewer.upgradeModel(building,'exterior');await viewer.localContext?.ready;
window.renderCBG=async job=>{
 viewer.camera.fov=job.view.fov;viewer.updateCameraProjection();
 viewer.moveCamera(viewer.camera.position.clone().fromArray(job.view.position),viewer.controls.target.clone().fromArray(job.view.target),false);
 viewer.transition=null;viewer.controls.update();viewer.camera.updateMatrixWorld();viewer.renderer.shadowMap.needsUpdate=true;
 viewer.renderPipeline.resetHistory();viewer.renderPipeline.render({moving:false,stabilize:false});
 const materials={};viewer.scene.traverse(o=>{if(o.isMesh)for(const m of Array.isArray(o.material)?o.material:[o.material])if(/CBG284_teaching_closed_glass|CBG194_neutral_facade_glass\.012/.test(m.name))materials[m.name]={side:m.side,opacity:m.opacity,forceSinglePass:m.forceSinglePass,closed:m.userData.webClosedGlazing??false};});
 return {image:viewer.canvas.toDataURL('image/png').split(',')[1],materials,view:{position:viewer.camera.position.toArray(),target:viewer.controls.target.toArray(),fov:viewer.camera.fov},sceneSamples:2**viewer.renderPipeline.scenePass.sampleLevel,detail:viewer.canvas.dataset.detailReady};
};window.cbgReady=true;
</script>`;
let browser;
const server=await createServer({server:{host:'127.0.0.1',port:0},logLevel:'error',plugins:[{name:'private-cbg284-review',configureServer(server){
 server.middlewares.use('/__cbg284-assets',async(req,res,next)=>{const phase=req.url.split('?')[0].replace(/^\//,'').replace(/\.glb$/,'');if(!['before','after'].includes(phase))return next();res.setHeader('Content-Type','model/gltf-binary');res.end(await readFile(`${out}/${phase}.glb`));});
 server.middlewares.use('/__cbg284-review',(_req,res)=>{res.setHeader('Content-Type','text/html');res.end(html);});
}}]});
try{
 await server.listen();const {port}=server.httpServer.address();
 browser=await chromium.launch({channel:process.env.PLAYWRIGHT_CHANNEL||undefined,args:process.platform==='darwin'?['--use-angle=metal']:['--enable-unsafe-swiftshader']});
 const errors=[],records=[];
 for(const phase of ['before','after']){
  const page=await browser.newPage({viewport:{width:1400,height:1120},reducedMotion:'reduce'});
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:${port}/__cbg284-review?phase=${phase}`);
  await page.waitForFunction(()=>window.cbgReady,null,{timeout:120000});
  for(const job of jobs){
   const capture=await page.evaluate(job=>window.renderCBG(job),job);
   assert.equal(capture.detail,'exterior-CBG');assert.equal(capture.sceneSamples,4);
   const values=Object.entries(capture.materials);
   const target=values.find(([name])=>name.includes(phase==='after'?'CBG284_teaching_closed_glass':'CBG194_neutral_facade_glass.012'));
   assert.ok(target,`missing ${phase} teaching material`);
   assert.ok(Math.abs(target[1].opacity-.4)<1e-7);assert.equal(target[1].side,phase==='after'?0:2);
   const bytes=Buffer.from(capture.image,'base64');assert.ok(bytes.length>10000);
   const path=`${out}/${phase}-${job.id}.png`;await writeFile(path,bytes);
   records.push({phase,id:job.id,path,sha256:createHash('sha256').update(bytes).digest('hex'),...capture,image:undefined});
  }
  await page.close();
 }
 assert.deepEqual(errors,[]);
 for(const job of jobs){const a=records.find(r=>r.phase==='before'&&r.id===job.id),b=records.find(r=>r.phase==='after'&&r.id===job.id);assert.deepEqual(a.view,b.view);assert.notEqual(a.sha256,b.sha256);}
 await writeFile(`${out}/render-manifest.json`,JSON.stringify({baselineSha256:manifest.baselineSha256,componentSha256:manifest.componentSha256,renderer:'production CampusViewer',rendererSha256:await galleryRendererSignature(),sameCameraLightingResolution:true,publicRoofIncluded:true,records,errors,publicAssetsOrMetadataModified:false,browserAndServerClosedOnExit:true},null,2)+'\n');
 console.log('CBG284_FIXED_VIEWS_READY',records.length);
}finally{await browser?.close();await server.close();}
