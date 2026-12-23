import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {outdoorSurfaceKind,refineMaterialFinish,applySurfaceDetail} from '../src/surface-materials.js';

test('all road and paving families receive their intended shared surface treatment',()=>{
  for(const [name,kind] of [['WEB_Road asphalt','asphalt'],['WEB_CLM_V73_asphalt','roof-flat'],
    ['WEB_Pale campus paving','paving-grid'],['WEB_CKK_V80_paving','paving-grid'],
    ['WEB_MAR25_paving','stone'],['WEB_DETAIL_MAR25_paving','stone'],
    ['WEB_SITE172_SITE_V47_slab_2_Houghton','stone'],['WEB_SITE172_SITE_V47_slab_2_Watkins','stone'],
    ['WEB_Lincoln Inn Fields grass','grass']]) assert.equal(outdoorSurfaceKind(name),kind,name);
  assert.equal(outdoorSurfaceKind('WEB_CBG_D_warm_grey_frame'),null);
});
test('plain stone gains filtered seams while authored physical pavers retain their geometry pattern',()=>{
  const cases = [
    ['WEB_Pale campus paving', true],
    ['WEB_CKK_V80_paving', true],
    ['WEB_MAR25_paving', false],
    ['WEB_DETAIL_MAR25_paving', false],
    ['WEB_SITE172_SITE_V47_slab_2_Houghton', false],
  ];
  for(const [name, projectSeams] of cases) {
    const material=new THREE.MeshStandardMaterial({name});refineMaterialFinish(material);applySurfaceDetail(material);
    const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <color_fragment>\n#include <roughnessmap_fragment>\n#include <normal_fragment_maps>'};
    material.onBeforeCompile(shader);
    assert.equal(shader.fragmentShader.includes('slabVisibility'),projectSeams,name);
    assert.equal(shader.fragmentShader.includes('abs(pavingNormal.y)'),projectSeams,name);
    assert(shader.fragmentShader.includes('fwidth(surfacePoint)'));
    assert(shader.fragmentShader.includes('roughnessFactor'));
  }
});
test('Watkins ramp courses meet the plaza without double seams on the original slabs',()=>{
  const keys=[];
  for (const code of ['LRB','SITE']) {
    const material=new THREE.MeshStandardMaterial({name:'WEB_SITE172_SITE_V47_slab_2_Watkins.001'});
    const front={code};
    refineMaterialFinish(material,null,front);
    applySurfaceDetail(material,null,front);
    const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <color_fragment>'};
    material.onBeforeCompile(shader);
    assert.equal(shader.fragmentShader.includes('vec2(.86, .60)'),code==='LRB');
    assert.equal(shader.fragmentShader.includes('slabVisibility'),code==='LRB');
    keys.push(material.customProgramCacheKey());
  }
  assert.notEqual(keys[0],keys[1]);
});
test('street asphalt is matte and distinct from stone without modifying existing dark asphalt',()=>{
  const road=new THREE.MeshStandardMaterial({name:'WEB_Road asphalt',color:new THREE.Color(.2,.215,.225)});
  const clm=new THREE.MeshStandardMaterial({name:'WEB_CLM_V73_asphalt',color:new THREE.Color(.039,.042,.041)});
  const color=clm.color.clone();refineMaterialFinish(road);refineMaterialFinish(clm);
  assert(road.color.r<.1);assert.equal(road.roughness,.97);assert(clm.color.equals(color));
});
