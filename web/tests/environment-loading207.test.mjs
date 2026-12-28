import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {encodeDistrict,decodeDistrict} from '../src/district-data.js';
import * as THREE from 'three';
import {createGroundTextureState,loadGroundTextures,disposeGroundTextures} from '../src/ground-textures.js';
import {outdoorSurfaceKind,applySurfaceDetail} from '../src/surface-materials.js';
import {createDistrictMesh,prepareContextFrontage,fetchDistrict,DISTRICT_URL} from '../src/district-context.js';

const tick=()=>new Promise(resolve=>setImmediate(resolve));
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return{promise,resolve};};
function makeViewer(){
 const viewer={loadController:new AbortController(),disposed:false,groundTextures:createGroundTextureState(),canvas:{dataset:{}},renderer:{capabilities:{getMaxAnisotropy:()=>4}},refreshes:0};
 viewer.renderPipeline={resetHistory(){viewer.refreshes++;}};return viewer;
}

test('road colours render while larger relief requests remain pending',async()=>{
 const saved={fetch:globalThis.fetch,bitmap:globalThis.createImageBitmap},gate=deferred(),requests=[];let closed=0;
 const v=makeViewer();
 globalThis.fetch=async url=>{requests.push(url);if(url.includes('relief'))await gate.promise;return{ok:true,blob:async()=>new Blob()};};
 globalThis.createImageBitmap=async()=>({close(){closed++;}});
 try{
  const pending=loadGroundTextures(v);await tick();
  assert.equal(requests.length,4);assert.equal(v.groundTextures.ready.value,1);assert.equal(v.groundTextures.reliefReady.value,0);assert.equal(v.refreshes,1);assert.equal(v.needsRender,true);
  gate.resolve();assert.equal(await pending,true);assert.equal(v.refreshes,2);assert.equal(v.groundTextures.reliefReady.value,1);
  disposeGroundTextures(v.groundTextures);assert.equal(closed,4);
 }finally{globalThis.fetch=saved.fetch;globalThis.createImageBitmap=saved.bitmap;}
});

test('failed parallel pair waits for and releases a late successful bitmap',async()=>{
 const saved={fetch:globalThis.fetch,bitmap:globalThis.createImageBitmap},gate=deferred();let closed=0,settled=false;
 const v=makeViewer();globalThis.fetch=async url=>({ok:!url.includes('asphalt'),blob:async()=>new Blob()});
 globalThis.createImageBitmap=async()=>{await gate.promise;return{close(){closed++;}};};
 try{
  const pending=loadGroundTextures(v).then(result=>{settled=true;return result;});await tick();assert.equal(settled,false);
  gate.resolve();assert.equal(await pending,false);assert.equal(closed,1);assert.equal(v.groundTextures.ready.value,0);assert.equal(v.refreshes,0);
 }finally{globalThis.fetch=saved.fetch;globalThis.createImageBitmap=saved.bitmap;}
});

test('disposal during relief decoding cannot resurrect disposed ground textures',async()=>{
 const saved={fetch:globalThis.fetch,bitmap:globalThis.createImageBitmap},gate=deferred();let closed=0,decoded=0;
 const v=makeViewer();globalThis.fetch=async()=>({ok:true,blob:async()=>new Blob()});
 globalThis.createImageBitmap=async()=>{if(++decoded>2)await gate.promise;return{close(){closed++;}};};
 try{
  const pending=loadGroundTextures(v);await tick();assert.equal(decoded,4);assert.equal(v.refreshes,1);
  v.disposed=true;v.loadController.abort();disposeGroundTextures(v.groundTextures);gate.resolve();await pending;
  assert.equal(closed,4);assert.equal(v.groundTextures.ready.value,0);assert.equal(v.groundTextures.reliefReady.value,0);assert.equal(v.refreshes,1);
 }finally{globalThis.fetch=saved.fetch;globalThis.createImageBitmap=saved.bitmap;}
});

test('terrace and plaza stone reuse captured finish without inventing tile joints',()=>{
 for(const name of ['WEB_CBG203_ROOF_paving','WEB_CBG205_PODIUM_paving','WEB_LRB_NEXT_LRB_NEXT_PLAZA155_stone']){
  assert.equal(outdoorSurfaceKind(name),'stone');const m=new THREE.MeshStandardMaterial({name});applySurfaceDetail(m,createGroundTextureState());
  assert(m.customProgramCacheKey().includes('captured'));const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <color_fragment>'};m.onBeforeCompile(shader);assert(!shader.fragmentShader.includes('slabVisibility'));
 }
 assert.equal(outdoorSurfaceKind('WEB_OLD196_FOYER_neutral_limestone_slabs'),null);
});

test('district transport restores every mapped wall, window, street and roof', async () => {
  const original = JSON.parse(await readFile(new URL('../public' + DISTRICT_URL, import.meta.url)));
  const encoded = encodeDistrict(original);
  const decoded = decodeDistrict(encoded);
  assert.deepEqual(decoded, original);
  assert.throws(() => decodeDistrict(encoded.subarray(0, -1)));
  const meshes = await Promise.all([original, decoded].map(data => createDistrictMesh(data)));
  try {
    const [a,b] = meshes.map(mesh => mesh.geometry);
    for (const key of ['position','color','facade']) assert.deepEqual(a.attributes[key].array,b.attributes[key].array);
    assert.deepEqual(a.index.array,b.index.array);
    assert.deepEqual(a.boundingBox,b.boundingBox);
    assert.deepEqual(a.boundingSphere,b.boundingSphere);
  } finally {
    for (const mesh of meshes) {
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
  }
});

test('the district handles signed steps, integrity failures and cancellation', async () => {
  const data = {
    bounds:[-180,-50,280,190],
    buildings:[['r4294967300',84,1,[[0,0,-128,127,-255,128,0,0]]], ['r56',80,2,[[0,0,128,-2,1,12]]]],
    roads:[[[0,0,209,0,209,3,0,3]]],
  };
  const encoded = encodeDistrict(data);
  const pack = {url:'/packed', bytes:encoded.length, sha256:createHash('sha256').update(encoded).digest('hex')};
  const calls = [], controller = new AbortController();
  const request = async url => {
    calls.push(url);
    return url === pack.url ? new Response(gzipSync(encoded)) : Response.json(data);
  };
  assert.deepEqual(await fetchDistrict(controller.signal, pack, request), data);
  assert.deepEqual(calls.splice(0), [pack.url]);
  encoded[encoded.length - 1] ^= 1;
  assert.deepEqual(await fetchDistrict(controller.signal, pack, request), data);
  assert.deepEqual(calls.splice(0), [pack.url,DISTRICT_URL]);
  assert.deepEqual(await fetchDistrict(controller.signal, null, request), data);
  assert.deepEqual(calls.splice(0), [DISTRICT_URL]);
  await assert.rejects(fetchDistrict(controller.signal, pack, async url => {
    controller.abort();
    return request(url);
  }), {name:'AbortError'});
  assert.deepEqual(calls, [pack.url]);
});

test('district details stay on the original walls and use mapped floor counts when available', async () => {
  const mesh = await createDistrictMesh({
    bounds:[-5,-5,25,15],
    buildings:[
      ['w3',104,1,[[0,0, 36,0, 36,4, 0,4]]],
      ['w4',104,0,[[0,12, 36,12, 36,16, 0,16]]],
    ],
    roads:[[[0,6, 36,6, 36,10, 0,10]]],
  });
  try {
    const {position, facade} = mesh.geometry.attributes;
    assert.equal(mesh.geometry.groups.length, 0);
    assert.equal(mesh.geometry.index.count / 3, 22);
    assert.equal(position.count, 44);
    assert(facade.array instanceof Uint8Array && !facade.normalized);
    assert.equal(facade.array.byteLength, position.count * 2);
    for (let i = 0; i < mesh.geometry.index.count; i += 3) {
      const face = mesh.geometry.index.array.subarray(i, i + 3);
      const horizontal = face.every(j => position.getY(j) === position.getY(face[0]));
      for (const j of face) {
        if (horizontal) {
          assert.equal(facade.getX(j), 0);
          assert.equal(facade.getY(j), 0);
        } else {
          const floors = position.getZ(j) < 4 ? 8 : 7;
          assert.equal(facade.getY(j), position.getY(j) === 0 ? floors + 1 : 1);
        }
      }
      if (!horizontal) {
        const narrow = face.every(j => position.getX(j) === position.getX(face[0]));
        assert.equal(face.every(j => facade.getX(j) === 0), narrow);
      }
    }
  } finally {
    mesh.geometry.dispose();
    mesh.material.dispose();
  }
});

test('mapped fronts keep the same floor and bay alignment across welded corners and navigation', () => {
  for (const [floors, finish] of [[5, 'brown_brick'], [8, 'silver']]) {
    const height = floors * 3.4;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute([
      0,0,0, 12,0,0, 0,height,0, 12,height,0, 12,0,18, 12,height,18, 13,0,18,
    ], 3));
    geometry.setIndex([0,1,2, 2,1,3, 1,4,3, 3,4,5, 2,3,5, 4,6,5]);
    const material = new THREE.MeshStandardMaterial();
    const object = new THREE.Mesh(geometry, material);
    material.name = 'WEB_CONTEXT199_wall_white';
    prepareContextFrontage(object, material);
    assert.equal(object.geometry, geometry);
    assert.equal(geometry.hasAttribute('contextFacade'), false);
    for (const name of ['Context walls', 'WEB_CONTEXT199_wall_' + finish]) {
      const wall = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({name}));
      prepareContextFrontage(wall, wall.material);
      const uv = wall.geometry.getAttribute('contextFacade');
      const bays = floors === 5 ? 4 : 3;
      const side = floors === 5 ? 6 : 5;
      const base = floors + 1;
      assert.equal(uv.count, geometry.index.count);
      assert.deepEqual(Array.from(uv.array.slice(0, 24)), [
        0,base, bays,base, 0,1, 0,1, bays,base, bays,1,
        0,base, side,base, 0,1, 0,1, side,base, side,1,
      ]);
      assert(uv.array.slice(24).every(value => value === 0), 'roof and narrow returns remain untouched');
      wall.geometry.dispose();
      wall.material.dispose();
    }
    geometry.dispose();
    material.dispose();
  }
});

test('only background stone blocks around the park receive inferred elevations', () => {
  for (const name of ['WEB_Context muted stone', 'Park walls']) {
    const geometry = new THREE.BufferGeometry();
    const faces = [];
    for (const [x, z, height] of [[-120,-210,17], [-120,-55,17], [15,-150,5], [210,-180,17]]) {
      faces.push(x,0,z, x+12,0,z, x,height,z);
    }
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(faces,3));
    const wall = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({name}));
    prepareContextFrontage(wall, wall.material);
    const uvs = wall.geometry.attributes.contextFacade.array;
    assert.deepEqual([...uvs.slice(0,6)], [0,6, 4,6, 0,1]);
    assert(uvs.slice(6).every(v => v === 0));
    wall.geometry.dispose();
    wall.material.dispose();
  }
});

test('brick grain cannot seed the window lights or overpaint the bays', () => {
  const material = new THREE.MeshStandardMaterial({name:'WEB_CONTEXT199_wall_brown_brick'});
  material.userData.surfaceDetail = {kind:'brick', scale:1};
  const wall = new THREE.Mesh(new THREE.BoxGeometry(12, 17, 10).translate(0, 8.5, 0), material);
  const source = wall.geometry;
  applySurfaceDetail(material);
  prepareContextFrontage(wall, material);
  const shader = {...THREE.ShaderLib.standard, uniforms:{}};
  material.onBeforeCompile(shader);
  const fragment = shader.fragmentShader;
  const base = fragment.indexOf('vec3 bayColour = diffuseColor.rgb');
  const finish = fragment.indexOf('diffuseColor.rgb = surfaceColor');
  const glazing = fragment.indexOf('streetWall(bayFootprint');
  assert(base > 0 && base < finish && finish < glazing);
  source.dispose();
  wall.geometry.dispose();
  material.dispose();
});

test('source HDR sun agrees with the shared presentation light while retaining an upright horizon',async()=>{
 const {readFile}=await import('node:fs/promises');const {HDRLoader}=await import('three/addons/loaders/HDRLoader.js');
 const {SKY_URL,DAYLIGHT_DIRECTION}=await import('../src/outdoor-environment.js');
 const bytes=await readFile('web/public'+SKY_URL),image=new HDRLoader().parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
 let maximum=0,hotspot=0;
 for(let i=0;i<image.width*image.height;i++){const luminance=THREE.DataUtils.fromHalfFloat(image.data[i*4]);if(luminance>maximum){maximum=luminance;hotspot=i;}}
 const longitude=((hotspot%image.width+.5)/image.width-.5)*Math.PI*2;
 const latitude=Math.PI/2-(Math.floor(hotspot/image.width)+.5)/image.height*Math.PI;
 const direction=new THREE.Vector3(Math.cos(latitude)*Math.cos(longitude),Math.sin(latitude),Math.cos(latitude)*Math.sin(longitude));
 direction.applyEuler(new THREE.Euler(0,-.297803,0));
 assert(direction.dot(DAYLIGHT_DIRECTION)>.99999);
 assert(Math.abs(THREE.MathUtils.radToDeg(Math.asin(DAYLIGHT_DIRECTION.y))-48)<.001);
});
