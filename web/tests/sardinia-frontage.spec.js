import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
const read=async path=>JSON.parse(await readFile(path,'utf8'));
test.use({reducedMotion:'reduce',deviceScaleFactor:1.5});

test('Sardinia House keeps the authored entry pose, retained interior and published model identities',async()=>{
 const [authoring, catalogue, release, gallery]=await Promise.all([
  read('web/tools/building-metadata.json'), read('dist/models/catalogue.json'),
  read('dist/release.json'), read('dist/gallery-manifest.json')
 ]);
 expect(Number(catalogue.version)).toBe(authoring.sourceVersion);
 expect(catalogue.sourceModelSha256).toBe(release.sourceModelSha256);
 expect(gallery.sourceModelSha256).toBe(release.sourceModelSha256);
 const findHouse=doc=>doc.buildings.find(b=>b.code==='SAR');
 const sar=findHouse(catalogue);
 expect(sar.detailView).toEqual(findHouse(authoring).detailView);
 expect(sar.interiorSpaces.map(space=>space.id)).toContain('sar-entrance-lifts');
 const entry=gallery.images.find(image=>image.name===sar.closeupImage);
 expect(entry.context).toBe(true);
 expect(entry.view.fov).toBe(sar.detailView.fov);
 for(const key of ['position','target']){
  for(const [i,value] of entry.view[key].entries()){
   expect(value).toBeCloseTo(sar.detailView[key][i],10);
  }
 }

 for(const b of catalogue.buildings){
  const assets=[b.detailedExterior,b.detailedInterior,...(b.interiorSpaces??[]).map(space=>space.detailedInterior)];
  for(const asset of assets.filter(Boolean)){
   const {url,bytes,sha256}=asset;
   expect(release.assets[url],b.code).toMatchObject({bytes,sha256});
  }
 }
});

test('Sardinia brick, stone, glazing and metal agree in desktop, mobile and close-up models',async()=>{
 const catalogue=await read('dist/models/catalogue.json');
 const mobile=await read('dist/models/mobile-campus.json');
 const building=catalogue.buildings.find(b=>b.code==='SAR');
 const summaries=[];
 const keys=['SAR_V119_brick','SAR_V119_stone','SAR_V119_metal','SAR_V119_frame','SAR369_sash_glass',
   'SAR369_print','SAR369_bathstone','SAR369_flags','SAR369_kerb','SAR369_iron'];
 for(const url of ['/models/campus.glb',mobile.url,building.detailedExterior.url]){
  const data=await readFile('dist'+url);
  const glb=JSON.parse(data.subarray(20,20+data.readUInt32LE(12)));
  const node=glb.nodes.find(n=>n.mesh!=null&&(n.name==='SAR'||n.extras?.buildingCode==='SAR'));
  const surfaces=new Map();
  for(const primitive of glb.meshes[node.mesh].primitives){
   const mat=glb.materials[primitive.material];
   const name=mat.name.replace(/^WEB_(?:DETAIL_)?/,'');
   const {baseColorFactor,roughnessFactor,metallicFactor}=mat.pbrMetallicRoughness;
   const pos=glb.accessors[primitive.attributes.POSITION];
   if(name==='SAR369_sash_glass'){
    expect(mat.alphaMode).toBe('BLEND');
    expect(baseColorFactor[3]).toBeCloseTo(.244,3);
    expect(glb.accessors[primitive.indices].count).toBe(30*36);
   }
   if(name==='SAR369_print')expect(mat.pbrMetallicRoughness.baseColorTexture).toBeDefined();
   surfaces.set(name,{baseColorFactor,roughnessFactor,metallicFactor,finish:mat.extras?.surfaceDetail,
    indices:glb.accessors[primitive.indices].count,min:pos.min,max:pos.max});
  }
  expect([...surfaces.keys()]).toEqual(expect.arrayContaining(keys));
  summaries.push(keys.map(key=>surfaces.get(key)));
 }
 // Mobile geometry is re-quantized. Test bounds within 0.05 mm and require
 // exact material parity. The decoded stone area is checked in lincoln-frontages.
 for (const [i,desktop] of summaries[0].entries()){
  const mobile=summaries[1][i];
  const {min,max,indices,...surface}=desktop;
  expect(mobile).toMatchObject(surface);
  if(keys[i]!=='SAR_V119_stone')expect(mobile.indices).toBe(indices);
  for(let j=0;j<3;j++){
   expect(mobile.min[j]).toBeCloseTo(min[j],4);
   expect(mobile.max[j]).toBeCloseTo(max[j],4);
  }
 }
 expect(summaries[2]).toEqual(summaries[0]);
});

test('Sardinia exterior, portal close-up, galleries and retained interior work on desktop and phone',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 for(const width of [1440,390]){
  await page.setViewportSize({width,height:1000});await page.goto('/#SAR');
  const canvas=page.locator('#canvas-container canvas').first();
  await expect(canvas).toHaveAttribute('data-detail-ready','exterior-SAR',{timeout:60000});
  await expect(page.locator('#fallback')).toBeHidden();
  await page.locator('#detail-view').click();await expect(page.locator('#detail-view')).toHaveAttribute('aria-pressed','true');
  await expect(canvas).toHaveAttribute('data-detail-ready','exterior-SAR');
  const disclosure=page.locator('#detail-disclosure');
  if(await disclosure.isVisible() && await disclosure.getAttribute('aria-expanded')!=='true')await disclosure.click();
  for(const name of ['sar-exterior','sar-windows','sar-lettering','sar-sashes','sar-arched-window','sar-street']){
   const thumb=page.locator('.detail-gallery button').filter({has:page.locator('img[src*="/'+name+'-strip.webp"]')});
   await thumb.click();
   await expect.poll(()=>page.locator('#gallery-image').evaluate(i=>i.complete&&i.naturalWidth>0)).toBeTruthy();
   await page.locator('#gallery-dialog [data-close]').click();
  }
  await page.locator('#interior-view').click();
  await expect(canvas).toHaveAttribute('data-detail-ready','interior-SAR',{timeout:60000});
  await page.locator('#interior-space').selectOption('sar-entrance-lifts');
  await expect(canvas).toHaveAttribute('data-detail-ready','interior-SAR:sar-entrance-lifts',{timeout:60000});
 }
 expect(errors).toEqual([]);
});

test('Sardinia entrance gallery matches the settled live close-up',async({page})=>{
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.goto('/#SAR');const canvas=page.locator('#canvas-container canvas').first();
 await expect(canvas).toHaveAttribute('data-detail-ready','exterior-SAR',{timeout:60000});
 const box=await canvas.boundingBox();const viewport=page.viewportSize();
 await page.setViewportSize({width:Math.round(viewport.width+1400-box.width),height:Math.round(viewport.height+1120-box.height)});
 await page.reload();await expect(canvas).toHaveAttribute('data-detail-ready','exterior-SAR',{timeout:60000});
 await page.locator('#detail-view').click();await page.waitForLoadState('networkidle');
 await expect(page.locator('#detail-view')).toHaveAttribute('aria-pressed','true');
 await page.addStyleTag({content:'#stage > :not(#canvas-container){visibility:hidden!important}'});
 await expect(canvas).toHaveAttribute('data-street-reflections','ready',{timeout:60000});
 await page.waitForTimeout(1000);
 const live=await canvas.screenshot();const image=await readFile('dist/images/sar-windows.webp');
 const error=await page.evaluate(async({live,image})=>{
  const decode=src=>new Promise(resolve=>{const i=new Image();i.onload=()=>resolve(i);i.src=src;});
  const [a,b]=await Promise.all([decode(live),decode(image)]);
  const ctx=document.createElement('canvas').getContext('2d');ctx.canvas.width=1400;ctx.canvas.height=1120;
  ctx.drawImage(a,0,0,1400,1120);const x=ctx.getImageData(0,0,1400,1120).data;
  ctx.clearRect(0,0,1400,1120);ctx.drawImage(b,0,0,1400,1120);const y=ctx.getImageData(0,0,1400,1120).data;
  let sum=0,count=0;
  for(let i=0;i<y.length;i+=4){
   if(Math.abs(y[i]-y[0])+Math.abs(y[i+1]-y[1])+Math.abs(y[i+2]-y[2])<30)continue;
   for(let j=0;j<3;j++){sum+=Math.abs(x[i+j]-y[i+j]);count++;}
  }
  return {average:sum/(255*count),samples:count};
 },{live:`data:image/png;base64,${live.toString('base64')}`,image:`data:image/webp;base64,${image.toString('base64')}`});
 expect(error.samples).toBeGreaterThan(10000);expect(error.average).toBeLessThan(.035);
});
