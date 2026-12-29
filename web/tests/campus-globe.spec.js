import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {createServer} from 'vite';

test('all three campus models embed the same four-metre globe above the paving',async()=>{
 const mobile=JSON.parse(await readFile('dist/models/mobile-campus.json','utf8'));
 const release=JSON.parse(await readFile('dist/release.json','utf8'));
 const overview=Object.keys(release.assets).find(path=>path.match(/\/campus-low-bandwidth-[\w-]+\.glb$/));
 const bounds=[];
 for (const path of ['/models/campus.glb',mobile.url,overview])
   bounds.push(await globeBounds('dist'+path));
 // Re-encoding the aligned sphere can move a bound by a single float32
 // step. Reject any larger shift in its centre, diameter or ground contact.
 for (const other of bounds.slice(1)) {
   for (const [i,value] of bounds[0].flat().entries()) {
     const step=2 ** (Math.floor(Math.log2(Math.abs(value)))-23);
     expect(Math.abs(value-other.flat()[i])).toBeLessThanOrEqual(step);
   }
 }
});

async function globeBounds(path) {
 const bytes=await readFile(path);
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString());
 const site=doc.nodes.find(node=>node.extras?.buildingCode==='SITE');
 const primitive=doc.meshes[site.mesh].primitives.find(p=>doc.materials[p.material].name.includes('globe_cartography'));
 expect(primitive).toBeTruthy();
 const bounds=doc.accessors[primitive.attributes.POSITION];
 for(let axis=0;axis<3;axis++)expect(bounds.max[axis]-bounds.min[axis]).toBeCloseTo(4,2);
 expect(bounds.min[1]).toBeCloseTo(.05,2);
 expect(primitive.attributes.TEXCOORD_0).toBeDefined();
 const material=doc.materials[primitive.material];
 const texture=doc.textures[material.pbrMetallicRoughness.baseColorTexture.index];
 expect(doc.images[texture.source].bufferView).toBeDefined();
 return [bounds.min,bounds.max];
}

test('the globe stays centred and its contact shadow obeys logarithmic paving depth',async({page})=>{
 const server=await createServer({logLevel:'error',server:{host:'127.0.0.1',port:0}});
 try {
  await server.listen();
  await page.route('**/__globe',route=>route.fulfill({contentType:'text/html',body:'<!doctype html>'}));
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__globe`);
  const result=await page.evaluate(async()=>{
   const {THREE}=await import('/tests/interaction239-fixture.js');
   const {seatGlobe}=await import('/src/campus-globe.js');
   const scene=new THREE.Scene();
   const material=new THREE.MeshBasicMaterial({name:'globe_cartography',map:new THREE.Texture()});
   const globe=new THREE.Mesh(new THREE.SphereGeometry(2,32,16).translate(6,2.05,-4),material);
   globe.matrixAutoUpdate=false;
   scene.add(globe);
   const authored=globe.matrix.clone();
   const {bounds}=seatGlobe(scene);
   globe.visible=false; // Isolate the ground immediately under the sphere.
   const ground=new THREE.Mesh(new THREE.PlaneGeometry(10,10),new THREE.MeshBasicMaterial());
   ground.rotation.x=-Math.PI/2;
   scene.add(ground);
   const renderer=new THREE.WebGLRenderer({logarithmicDepthBuffer:true});
   const target=new THREE.WebGLRenderTarget(64,64);
   const lens=new THREE.PerspectiveCamera(45,1,.02,6000);
   lens.position.set(6,7,-4);
   lens.up.set(0,0,-1);
   lens.lookAt(6,0,-4);
   renderer.setRenderTarget(target);
   function centre(y) {
    ground.position.set(6,y,-4);
    renderer.render(scene,lens);
    const pixel=new Uint8Array(4);
    renderer.readRenderTargetPixels(target,32,32,1,1,pixel);
    return pixel[0];
   }
   const shadow=centre(.0515), occluded=centre(.09);
   target.dispose();
   scene.traverse(object=>{object.geometry?.dispose();object.material?.dispose();});
   material.map.dispose();
   renderer.dispose();
   return {shadow,occluded,unaltered:globe.matrix.equals(authored),centre:bounds.center.toArray()};
  });
  expect(result.unaltered).toBe(true);
  expect(result.shadow).toBeLessThan(120);
  expect(result.occluded).toBeGreaterThan(250);
  [6,2.05,-4].forEach((value,i)=>expect(result.centre[i]).toBeCloseTo(value,4));
 } finally {await server.close();}
});

test('SAW gallery exposes the globe view from the current release',async({page})=>{
 const manifest=JSON.parse(await readFile('dist/gallery-manifest.json','utf8'));
 const globe=manifest.images.find(image=>image.name==='saw-globe');
 expect(globe.mode).toBe('campus');
 expect(globe.view.position[1]).toBeLessThan(2);
 await page.goto('/#SAW');
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-SAW',{timeout:60000});
 const image=page.locator('.detail-gallery img[data-gallery-name="saw-globe"]');
 const release=JSON.parse(await readFile('dist/release.json','utf8'));
 const key=globe.sha256.slice(0,12);
 // A direct building visit can paint the strip before the image index.
 // Accept only the current photo hash or the exact early model signature.
 const early=[release.sourceModelSha256,release.modelAssetsSha256,release.rendererSha256]
   .map(hash=>hash.slice(0,12)).join('-');
 const prefix='/images/previews/saw-globe-strip.webp?v='+manifest.version+'-';
 await expect(image).toHaveAttribute('src',/^\/images\/previews\/saw-globe-strip\.webp\?v=/);
 expect([prefix+key, prefix+early]).toContain(await image.getAttribute('src'));
 await image.click();
 await expect(page.locator('#gallery-image')).toHaveAttribute('src',
   '/images/saw-globe.webp?v='+manifest.version+'-'+key);
});
