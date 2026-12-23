import {test,expect} from '@playwright/test';
import {createServer} from 'vite';
import {mkdir,writeFile,readFile} from 'node:fs/promises';

test('production overview, exteriors and representative interiors share the intended glazing environment',async({page})=>{
 test.setTimeout(120000);
 const catalogue=JSON.parse(await readFile('web/public/models/catalogue.json','utf8'));
 const html=`<!doctype html><link rel="icon" href="/favicon.svg"><style>body{margin:0}#canvas{width:960px;height:768px}#labels{display:none}</style><div id="canvas"></div><div id="labels"></div><script type="module">
 import {CampusViewer} from '/src/viewer.js';
 import {isGlazingMaterial} from '/src/surface-materials.js';
 const catalogue=await(await fetch('/models/catalogue.json')).json();
 const viewer=new CampusViewer(document.querySelector('#canvas'),document.querySelector('#labels'),catalogue.buildings,()=>{},()=>{throw Error('Context lost')},()=>{},catalogue.sourceModelSha256);
 await viewer.load();
 await Promise.all(catalogue.buildings.filter(b=>b.detailedExterior).map(b=>viewer.loadExterior(b)));
 const inspect = (group, exterior = false) => {
   let glass = 0, bound = 0, innerScreens = 0, clearPaneMeshes = 0;
   const opaquePaneShadowErrors = [];
   group.traverse(object => {
     if (!object.isMesh) return;
     const materials = Array.isArray(object.material) ? object.material : [object.material];
     for (const material of materials) {
       if (!isGlazingMaterial(material)) continue;
       glass++;
       // Through the exterior doors, the Houghton foyer reflects the shaded lobby.
       // A visit inside the room still uses the interior lighting profile.
       const screen = exterior && ['WEB_OLD174_foyer_glass', 'WEB_DETAIL_OLD174_foyer_glass'].includes(material.name);
       if (screen) innerScreens++;
       if (material.envMap === viewer.environmentTarget.texture && material.envMapIntensity === (screen ? .32 : 1.65)) bound++;
     }
     if (materials.length && materials.every(m => isGlazingMaterial(m) && ((m.transparent && m.opacity < 1) || m.transmission > 0) && !m.alphaTest && !m.alphaToCoverage)) {
       clearPaneMeshes++;
       if (object.castShadow) opaquePaneShadowErrors.push(object.name);
     }
   });
   return {glass, bound, innerScreens, clearPaneMeshes, opaquePaneShadowErrors};
 };
 const artwork=group=>{const out=[];group.traverse(o=>{if(!o.isMesh)return;for(const m of Array.isArray(o.material)?o.material:[o.material])if(m.userData.webEmission)out.push({name:m.name,color:m.emissive.toArray(),strength:m.emissiveIntensity});});return out;};
 const artBefore={overview:artwork(viewer.campus),detail:artwork(viewer.exteriors.get('LRB'))};
 viewer.highlight('LRB');const artSelected={overview:artwork(viewer.campus),detail:artwork(viewer.exteriors.get('LRB'))};
 viewer.highlight(null);const artCleared={overview:artwork(viewer.campus),detail:artwork(viewer.exteriors.get('LRB'))};
 const overview=inspect(viewer.campus, true),exteriors=catalogue.buildings.filter(b=>b.detailedExterior).map(b=>({code:b.code,...inspect(viewer.exteriors.get(b.code), true)})),interiors=[];
 for(const code of ['MAR','OLD','CBG']){const b=catalogue.buildings.find(b=>b.code===code);viewer.select(b);await viewer.showInterior(b);await viewer.upgradeModel(b,'interior');interiors.push({code,base:inspect(viewer.interiors.get(viewer.activeInterior.key)),detailed:inspect(viewer.activeDetail.group),ready:viewer.canvas.dataset.detailReady});}
 const pel=catalogue.buildings.find(building=>building.code==='PEL');
 const entrance='pel-entrance-reception';
 viewer.select(pel);
 await viewer.showInterior(pel,entrance);
 await viewer.upgradeModel(pel,'interior',entrance);
 const doorGlazing=[];
 viewer.activeDetail.group.traverse(object=>{
   if(!object.isMesh) return;
   for(const m of Array.isArray(object.material)?object.material:[object.material]){
     if(!m.name.includes('PEL_ENTRY331_door_glass')) continue;
     doorGlazing.push({closed:m.userData.webClosedGlazing,side:m.side,opacity:m.opacity,
       transparent:m.transparent,depthWrite:m.depthWrite,castShadow:object.castShadow});
   }
 });
 const pelEntry={glazing:doorGlazing,ready:viewer.canvas.dataset.detailReady};
 window.proof={artBefore,artSelected,artCleared,overview,exteriors,interiors,pelEntry,sourceModelSha256:catalogue.sourceModelSha256,version:catalogue.version};
 viewer.dispose();
 </script>`;
 const server=await createServer({server:{host:'127.0.0.1',port:0},logLevel:'error',plugins:[{name:'campus-glazing-check',configureServer(s){s.middlewares.use('/__campus-glazing-check',(_,res)=>{res.setHeader('Content-Type','text/html');res.end(html);});}}]});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 try{
  await server.listen();await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__campus-glazing-check`);
  await page.waitForFunction(()=>window.proof,null,{timeout:100000});const proof=await page.evaluate(()=>window.proof);
  expect(errors).toEqual([]);expect(proof.version).toBe(catalogue.version);expect(proof.sourceModelSha256).toBe(catalogue.sourceModelSha256);
  expect(proof.artSelected).toEqual(proof.artBefore);expect(proof.artCleared).toEqual(proof.artBefore);
  for (const records of Object.values(proof.artBefore)) {
    const blueRain = records.filter(material => material.name.endsWith('Blue_Rain_photo_blue'));
    expect(blueRain.length).toBeGreaterThan(0);
    for (const {color, strength} of blueRain) {
      expect(strength).toBeGreaterThan(0);
      expect(color[0] * strength).toBeCloseTo(.012, 5);
      expect(color[1] * strength).toBeCloseTo(.108, 5);
      expect(color[2] * strength).toBeCloseTo(1.14, 5);
    }
  }
  expect(proof.overview.innerScreens).toBe(1);
  for (const b of proof.exteriors) expect(b.innerScreens, b.code).toBe(b.code === 'OLD' ? 1 : 0);
  expect(proof.overview.glass).toBeGreaterThan(0);expect(proof.overview.bound).toBe(proof.overview.glass);expect(proof.overview.clearPaneMeshes).toBeGreaterThan(0);expect(proof.overview.opaquePaneShadowErrors).toEqual([]);
   expect(proof.exteriors.map(b=>b.code)).toEqual(catalogue.buildings.filter(b=>b.detailedExterior).map(b=>b.code));
  for(const b of proof.exteriors){expect(b.bound,b.code).toBe(b.glass);expect(b.opaquePaneShadowErrors,b.code).toEqual([]);}
  for(const b of proof.interiors){expect(b.ready).toBe('interior-'+b.code);for(const path of ['base','detailed']){expect(b[path].bound,b.code+' '+path).toBe(b[path].glass);expect(b[path].opaquePaneShadowErrors,b.code+' '+path).toEqual([]);}}
  expect(proof.pelEntry.ready).toBe('interior-PEL:pel-entrance-reception');
  expect(proof.pelEntry.glazing.length).toBeGreaterThan(0);
  for(const pane of proof.pelEntry.glazing){
    expect(pane.opacity).toBeCloseTo(.12,6);
    expect(pane).toMatchObject({closed:true,side:0,transparent:true,depthWrite:false,castShadow:false});
  }
  const reportFolder=`result/blender/stage${catalogue.version}`;
  await mkdir(reportFolder,{recursive:true});
  await writeFile(reportFolder+'/production-glass-verification.json',JSON.stringify(proof,null,2)+'\n');
 }finally{await server.close();}
});

test('historical OLD stair registration remains estimated and pre-correction CBG audit stays read only',async()=>{
 const read=async folder=>JSON.parse(await readFile('result/blender/'+folder+'/audit.json','utf8'));
 const old=await read('old_access_next'),cbg=await read('cbg_envelope_next');
 expect(old.registration.externalSteps).toBe(4);expect(old.registration.internalSteps).toBe(4);expect(old.registration.absoluteDimensionsEstimated).toBe(true);
 expect(old.limitations.join(' ')).toContain('not a site survey');
 expect(cbg.ownedObjects).toEqual([]);expect(cbg.archivedObjects).toEqual([]);expect(cbg.changes).toEqual([]);expect(cbg.readOnly).toBe(true);expect(cbg.floorBoundaryFinding).toBeTruthy();
});
