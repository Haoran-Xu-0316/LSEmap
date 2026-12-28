import {test,expect} from '@playwright/test';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
const catalogue=JSON.parse(await readFile('dist/models/catalogue.json'));
const releaseIdentity=JSON.parse(await readFile('dist/release.json'));
const folder='result/web/release'+catalogue.version+'/image-loading';

const campusImage=request=>new URL(request.url()).pathname==='/images/campus.webp';
const campusSegment=url=>/^\/(?:assets\/campus-low-bandwidth-[\w-]+\.glb|models\/campus-\d+-[a-f0-9]{12}\.bin)(?:\.gz)?$/.test(url.pathname);
async function record(name,data){await mkdir(folder,{recursive:true});await writeFile(`${folder}/${name}.json`,JSON.stringify(data,null,2)+'\n');}

for(const [layout,width,height] of [['portrait',390,844],['wide',1440,900]]) {
 test('only the '+layout+' campus cover loads before the model',async({page})=>{
  await page.setViewportSize({width,height});
  const images=[];
  page.on('request',request=>{
   const path=new URL(request.url()).pathname;
   if(/^\/assets\/campus-.*\.webp$/.test(path)||campusImage(request))images.push(path);
  });
  let release;
  const gate=new Promise(resolve=>{release=resolve;});
  await page.route(campusSegment,async route=>{await gate;await route.continue().catch(()=>{});});
  try{
   await page.goto('/',{waitUntil:'domcontentloaded'});
   const preview=page.locator('.loading-preview');
   await expect(preview).toBeVisible();
   const cover=await preview.evaluate(async img=>{
    await img.decode();
    return {path:new URL(img.currentSrc).pathname,ratio:img.naturalWidth/img.naturalHeight};
   });
   expect(cover.path).toContain('/assets/campus-'+layout+'-');
   expect(images).toEqual([cover.path]);
   expect(layout==='portrait'?1/cover.ratio:cover.ratio).toBeGreaterThan(2);
   release();
   await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
   await expect(preview).toBeHidden();
   await page.setViewportSize({width:height,height:width});
   const afterRotation=await preview.evaluate(async img=>{
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    await img.decode();
    return new URL(img.currentSrc).pathname;
   });
   expect(afterRotation).toBe(cover.path);
   expect(images).toEqual([cover.path]);
  }finally{release();}
 });
}

test('hidden fallback and gallery images do not compete with the initial model transfer',async({page})=>{
 const images=[];page.on('request',request=>{if(campusImage(request))images.push(request.url());});
 let release;const gate=new Promise(resolve=>{release=resolve;});
 await page.route(campusSegment,async route=>{await gate;await route.abort().catch(()=>{});});
 try{
  await page.goto('/',{waitUntil:'domcontentloaded'});
  await expect(page.locator('html')).toHaveAttribute('data-model-revision',/[a-f0-9]{64}/);
  await expect(page.locator('#loading')).toBeVisible();
  await page.waitForTimeout(350);
  await record('initial-requests',{images});
  expect(images).toEqual([]);
  expect(await page.locator('#gallery-image').getAttribute('src')).toBeNull();
 }finally{await page.goto('about:blank');release();}
});

test('model failure loads one current fallback image and the building gallery remains usable',async({page})=>{
 const images=[];page.on('request',request=>{if(campusImage(request))images.push(request.url());});
 await page.route(campusSegment,route=>route.fulfill({status:503,body:'Unavailable'}));
 await page.goto('/#OLD');await expect(page.locator('#fallback')).toBeVisible();
 await expect.poll(()=>page.locator('#fallback img').evaluate(img=>img.complete&&img.naturalWidth>0)).toBe(true);
 expect(images).toHaveLength(1);
 expect(new URL(images[0]).searchParams.get('v')).toBe(catalogue.version+'-'+releaseIdentity.assets['/images/campus.webp'].sha256.slice(0,12));
 await page.locator('.detail-photo').click();await expect(page.locator('#gallery-dialog')).toBeVisible();
 await expect.poll(()=>page.locator('#gallery-image').evaluate(img=>img.complete&&img.naturalWidth>0)).toBe(true);
 expect(await page.locator('#gallery-image').getAttribute('src')).toMatch(/old-exterior\.webp\?v=/);
 await record('fallback-and-gallery',{images,gallery:await page.locator('#gallery-image').getAttribute('src')});
});

test('a late manifest keeps the gallery URL and a slow or failed view keeps its own preview',async({page})=>{
 const requests=[];
 let releaseManifest,failRoof;
 const manifest=new Promise(resolve=>{releaseManifest=resolve;});
 const firstRoof=new Promise(resolve=>{failRoof=resolve;});
 let roofRequests=0;
 await page.route('**/gallery-manifest.json',async route=>{
  await manifest;
  await route.continue().catch(()=>{});
 });
 await page.route(url=>url.pathname==='/images/old-roof.webp',async route=>{
  if(++roofRequests>1)return route.continue();
  await firstRoof;
  await route.fulfill({status:503,body:'Unavailable'}).catch(()=>{});
 });
 page.on('request',request=>{
  if(new URL(request.url()).pathname==='/images/old-exterior.webp')requests.push(request.url());
 });
 try{
  await page.goto('/#OLD',{waitUntil:'domcontentloaded'});
  const photo=page.locator('.detail-photo');
  const full=page.locator('#gallery-image');
  const preview=page.locator('#gallery-preview');
  const retry=page.locator('#gallery-retry');
  const roof=page.locator('.detail-gallery img[data-gallery-name="old-roof"]');
  await roof.scrollIntoViewIfNeeded();
  await roof.evaluate(img=>img.decode());
  await photo.click();
  await expect(full).toBeVisible();
  const initial=await full.getAttribute('src');
  const renderer=await page.locator('meta[name="lse-gallery-renderer"]').getAttribute('content');
  expect(initial.endsWith('-'+renderer.slice(0,12))).toBe(true);
  await page.keyboard.press('Escape');
  releaseManifest();
  await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision',/[a-f0-9]{64}/);
  await photo.click();
  await expect(full).toHaveAttribute('src',initial);
  await expect(full).toBeVisible();
  expect(requests).toHaveLength(1);
  await page.locator('#gallery-next').click();
  await expect(preview).toBeVisible();
  await expect(full).toBeHidden();
  expect(await preview.evaluate(async img=>{await img.decode();return img.currentSrc;}))
   .toBe(await roof.evaluate(img=>img.currentSrc));
  failRoof();
  await expect(retry).toBeVisible();
  await expect(preview).toBeVisible();
  await retry.click();
  await expect(full).toBeVisible();
  await expect(full).toHaveAttribute('src',/old-roof\.webp\?v=/);
  await expect(preview).toBeHidden();
  await expect(retry).toBeHidden();
  expect(roofRequests).toBe(2);
 }finally{releaseManifest();failRoof();}
});

test('an unavailable catalogue still has a usable unversioned fallback image',async({page})=>{
 await page.route('**/models/catalogue.json',route=>route.fulfill({status:503,body:'Unavailable'}));
 await page.goto('/');await expect(page.locator('#fallback')).toBeVisible();
 await expect.poll(()=>page.locator('#fallback img').evaluate(img=>img.complete&&img.naturalWidth>0)).toBe(true);
 expect(await page.locator('#fallback img').getAttribute('src')).toBe('/images/campus.webp');
 await record('catalogue-fallback',{src:await page.locator('#fallback img').getAttribute('src')});
});
