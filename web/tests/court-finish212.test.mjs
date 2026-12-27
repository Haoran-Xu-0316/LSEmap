import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {NodeIO} from '@gltf-transform/core';
import {KHRDracoMeshCompression} from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import * as THREE from 'three';
import {outdoorSurfaceKind,refineMaterialFinish,applySurfaceDetail} from '../src/surface-materials.js';
import {installOutdoorBackdrop} from '../src/outdoor-environment.js';
import {createGroundTextureState} from '../src/ground-textures.js';

test('mapped hardcourt reuses the asphalt finish without darkening its authored grey',()=>{
 const name='WEB_COURTS212_estimated_neutral_grey_tarmac',color=new THREE.Color(.19,.21,.20);
 const material=new THREE.MeshStandardMaterial({name,color});const state=createGroundTextureState();
 assert.equal(outdoorSurfaceKind(name),'asphalt');refineMaterialFinish(material);assert(material.color.equals(color));assert.equal(material.roughness,.97);
 applySurfaceDetail(material,state);const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <color_fragment>\n#include <roughnessmap_fragment>\n#include <normal_fragment_maps>'};material.onBeforeCompile(shader);
 assert.equal(shader.uniforms.groundFinish,state.asphalt);assert.equal(material.map,null);
 assert.equal(outdoorSurfaceKind('WEB_COURTS212_white_tennis_paint'),null);assert.equal(outdoorSurfaceKind('WEB_COURTS212_estimated_green_net_posts'),null);
});

test('navigation preserves the court opening and renders the fence as filtered wire', async () => {
  const io = new NodeIO().registerExtensions([KHRDracoMeshCompression])
    .registerDependencies({'draco3d.decoder':await draco3d.createDecoderModule()});
  const bytes = await readFile(new URL('../src/campus-low-bandwidth.glb', import.meta.url));
  const root = (await io.readBinary(bytes)).getRoot();
  const park = root.listNodes().find(n => n.getExtras().buildingCode === 'LANDSCAPE');
  const group = new THREE.Group();
  group.userData = park.getExtras();
  for (const p of park.getMesh().listPrimitives()) {
    const source = p.getMaterial(), name = source.getName();
    if (!name.includes('COURT248_estimated_coated_')) continue;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(p.getAttribute('POSITION').getArray(),3));
    geometry.setIndex(new THREE.BufferAttribute(p.getIndices().getArray(),1));
    if (source.getExtras().wireMesh) {
      assert.equal(source.getAlphaMode(), 'BLEND');
      geometry.setAttribute('uv', new THREE.BufferAttribute(p.getAttribute('TEXCOORD_0').getArray(),2));
    }
    group.add(new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({name, userData:source.getExtras()})));
  }
  const matchMedia = globalThis.matchMedia;
  const viewer = {
    scene:new THREE.Scene(), streetReflections:{fronts:new Map()},
    environmentTarget:{texture:null}, groundTextures:createGroundTextureState(),
  };
  const sky = installOutdoorBackdrop(viewer);
  try {
    globalThis.matchMedia ??= () => ({matches:false});
    const {CampusViewer} = await import('../src/viewer.js');
    CampusViewer.prototype.prepareCampus.call(viewer, group, true);
    const wire = group.children.find(m => m.material.userData.wireMesh);
    const posts = group.children.find(m => m.material.name.endsWith('_posts'));
    assert.equal(posts.geometry.index.count / 3, 60 * 12);
    assert.equal(wire.geometry.index.count / 3, 10);
    assert.equal(wire.geometry.attributes.uv.count, 20);
    assert.deepEqual(wire.material.userData.wireMesh, {pitchX:.075,pitchY:.15,width:.0025});
    assert(wire.material.transparent && wire.material.forceSinglePass);
    assert(!wire.material.depthWrite && !wire.castShadow);
    assert.match(wire.material.customProgramCacheKey(), /filtered-wire-grid/);
    const inward = new THREE.Vector3(15.86,0,-23.3).normalize();
    const across = new THREE.Vector3(-inward.z,0,inward.x);
    const ray = new THREE.Raycaster(new THREE.Vector3(), inward, 0, 6);
    // Cross the original corner gap from outside, also checking both shoulders.
    for (const y of [.25,.8,1.5,2.2,2.9]) for (const offset of [-2.5,-.3,0,.3,2.5]) {
      ray.ray.origin.set(-28.856,y,-108.702).addScaledVector(inward,-2).addScaledVector(across,offset);
      assert.equal(ray.intersectObject(group).length === 0, Math.abs(offset) <= .3, `${y}/${offset}`);
    }
  } finally {
    if (matchMedia === undefined) delete globalThis.matchMedia;
    sky.geometry.dispose();
    sky.material.dispose();
    for (const mesh of group.children) {
      mesh.geometry.dispose();
      for (const material of [mesh.material].flat()) material.dispose();
    }
  }
});
