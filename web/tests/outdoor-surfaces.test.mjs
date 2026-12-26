import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {createGroundTextureState} from '../src/ground-textures.js';
import {outdoorSurfaceKind,refineMaterialFinish,applySurfaceDetail} from '../src/surface-materials.js';

function compileFinish(name, {textures = null, detail, front = null} = {}) {
  const material = new THREE.MeshStandardMaterial({name});
  if (detail) material.userData.surfaceDetail = detail;
  refineMaterialFinish(material, null, front);
  applySurfaceDetail(material, textures, front);
  const shader = {uniforms: {}, vertexShader: '#include <project_vertex>',
    fragmentShader: '#include <color_fragment>\n#include <roughnessmap_fragment>\n#include <normal_fragment_maps>'};
  material.onBeforeCompile(shader);
  return {...shader, key: material.customProgramCacheKey()};
}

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
    const shader = compileFinish(name);
    assert.equal(shader.fragmentShader.includes('slabVisibility'),projectSeams,name);
    assert.equal(shader.fragmentShader.includes('abs(pavingNormal.y)'),projectSeams,name);
    assert(shader.fragmentShader.includes('fwidth(surfacePoint)'));
    assert(shader.fragmentShader.includes('roughnessFactor'));
  }
});
test('Watkins ramp courses meet the plaza without double seams on the original slabs',()=>{
  const keys=[];
  for (const code of ['LRB','SITE']) {
    const shader = compileFinish('WEB_SITE172_SITE_V47_slab_2_Watkins.001', {front:{code}});
    assert.equal(shader.fragmentShader.includes('vec2(.86, .60)'),code==='LRB');
    assert.equal(shader.fragmentShader.includes('slabVisibility'),code==='LRB');
    keys.push(shader.key);
  }
  assert.notEqual(keys[0],keys[1]);
});
test('projected paving keeps finite joints and one aligned sample per map across staggered rows', () => {
  const textures = createGroundTextureState();
  const footway = 'WEB_SITE213_SITE_V47_slab_footway_courses';
  const courses = {kind:'brick', scale:1, brickWidth:.9, rowHeight:.6, mortarSize:.003};
  for (const [name, detail, tone] of [
    [footway, courses, 'variation'],
    ['WEB_SITE213_SITE_V47_slab_flush_edge_courses', undefined, 'courseTone'],
    ['WEB_COW368_pavement', undefined, 'slabTone'],
  ]) {
    const {fragmentShader: source, uniforms} = compileFinish(name, {textures, detail});
    assert.equal(uniforms.groundFinish, textures.stone);
    assert.equal(uniforms.groundRelief, textures.stoneRelief);
    assert.match(source, /min\(vec2\(jointWidth\),/);
    assert.match(source, new RegExp('groundPoint \\+= .*' + tone));
    const continuous = source.slice(0, source.indexOf('groundPoint +='));
    assert(continuous.includes('dFdx(groundPoint)') && continuous.includes('dFdy(groundPoint)'));
    assert.deepEqual(source.match(/texture\w+\(ground\w+,[^)]+\)/g), [
      'textureGrad(groundFinish, groundPoint, groundDx, groundDy)',
      'textureGrad(groundRelief, groundPoint, groundDx, groundDy)',
    ]);
    assert.match(source, /groundReliefReady > \.5 && groundDetailVisibility > 0\.0/);
  }
  const wall = compileFinish('WEB_DETAIL_COL364_brick');
  assert(!wall.fragmentShader.includes('pavingFace'));
  assert.notEqual(compileFinish(footway, {detail:courses}).key, compileFinish('WEB_brick', {detail:courses}).key);
});

test('modelled Houghton stones vary the photograph by slab finish without adding a grid', () => {
  const textures = createGroundTextureState();
  const offsets = new Set();
  for (let i = 0; i < 5; i++) {
    const name = `SITE172_SITE_V47_slab_${i}_Houghton.001`;
    const {fragmentShader, uniforms} = compileFinish('WEB_' + name, {textures});
    const detail = compileFinish('WEB_DETAIL_' + name, {textures});
    assert(!fragmentShader.includes('pavingFace'));
    assert.equal(uniforms.groundMetres.value, 2);
    assert.deepEqual(uniforms.groundOffset.value, detail.uniforms.groundOffset.value);
    offsets.add(uniforms.groundOffset.value.toArray().map(v => v % 1).join(','));
  }
  assert.equal(offsets.size, 5);
  assert(!compileFinish('WEB_Road asphalt', {textures}).uniforms.groundOffset);
});
test('street asphalt is matte and distinct from stone without modifying existing dark asphalt',()=>{
  const road=new THREE.MeshStandardMaterial({name:'WEB_Road asphalt',color:new THREE.Color(.2,.215,.225)});
  const clm=new THREE.MeshStandardMaterial({name:'WEB_CLM_V73_asphalt',color:new THREE.Color(.039,.042,.041)});
  const color=clm.color.clone();refineMaterialFinish(road);refineMaterialFinish(clm);
  assert(road.color.r<.1);assert.equal(road.roughness,.97);assert(clm.color.equals(color));
});
