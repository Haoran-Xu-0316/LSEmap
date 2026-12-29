import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import draco3d from 'draco3dgltf';
import * as THREE from 'three';
import {createGroundTextureState} from '../src/ground-textures.js';
import {outdoorSurfaceKind,refineMaterialFinish,applySurfaceDetail,applyNavigationBoundary} from '../src/surface-materials.js';

function compileFinish(name, {textures = null, detail, front = null} = {}) {
  const material = new THREE.MeshStandardMaterial({name});
  if (detail) material.userData.surfaceDetail = detail;
  refineMaterialFinish(material, null, front);
  applySurfaceDetail(material, textures, front);
  const shader = {uniforms: {}, vertexShader: '#include <project_vertex>',
    fragmentShader: '#include <color_fragment>\n#include <roughnessmap_fragment>\n#include <normal_fragment_maps>\n#include <opaque_fragment>\n#include <colorspace_fragment>'};
  material.onBeforeCompile(shader);
  return {...shader, key: material.customProgramCacheKey()};
}

test('the navigation base and full streets meet the horizon at the same boundary', () => {
  for (const name of ['WEB_Pale campus paving.002', 'WEB_Road asphalt.002', 'WEB_SITE213_SITE_V47_slab_footway_courses']) {
    const material = new THREE.MeshStandardMaterial({name});
    applyNavigationBoundary(material);
    const shader = {uniforms:{}, vertexShader:'#include <project_vertex>', fragmentShader:'#include <colorspace_fragment>'};
    material.onBeforeCompile(shader);
    const full = compileFinish(name);
    const blend = source => source.match(/float mapMargin[^]*?#include <colorspace_fragment>/)?.[0];
    assert.ok(blend(shader.fragmentShader), name);
    assert.equal(blend(shader.fragmentShader), blend(full.fragmentShader), name);
    assert.match(shader.vertexShader, /modelMatrix/);
    assert.doesNotMatch(shader.fragmentShader, /groundReady|surfaceNoise/);
  }
  const roof = new THREE.MeshStandardMaterial({name:'WEB_CLM_V73_asphalt'});
  applyNavigationBoundary(roof);
  assert.equal(roof.onBeforeCompile, THREE.Material.prototype.onBeforeCompile);
});

test('St Clement’s Lane has smaller staggered setts on the same axis as its footways', () => {
  const textures = createGroundTextureState();
  const footway = compileFinish('WEB_ClementsLane_stone', {textures});
  const middle = compileFinish('WEB_ClementsLane_setts', {textures});
  const base = compileFinish('WEB_Pale campus paving', {textures});
  assert.equal(footway.key, base.key);
  assert.equal(middle.key, base.key);
  for (const finish of [footway, middle]) {
    const {x, y} = finish.uniforms.slabProjection.value;
    assert.ok(Math.abs(4.31781 * y + 1.56877 * x) < .00001);
    assert.deepEqual(finish.uniforms.slabOrigin.value.toArray(), [-37.555302, -1.847023]);
  }
  assert.deepEqual(middle.uniforms.slabProjection.value.toArray().slice(2), [.219, .13]);
  assert.deepEqual(footway.uniforms.slabProjection.value.toArray().slice(2), [.614, .40]);
  assert.equal(outdoorSurfaceKind('WEB_ClementsLane_paint'), null);
  assert.equal(outdoorSurfaceKind('WEB_ClementsLane_iron'), null);
});

test('Forecourt paving follows the CKK frontage and reuses the filtered slab program', () => {
  const textures = createGroundTextureState();
  const plaza = compileFinish('WEB_Pale campus paving', {textures});
  for (const prefix of ['WEB_', 'WEB_DETAIL_']) {
    const field = compileFinish(prefix + 'CKK376_Fields_granite', {textures});
    const tactile = compileFinish(prefix + 'CKK376_Fields_tactile_paving', {textures});
    assert.deepEqual(field.uniforms.slabProjection.value.toArray(), [-.374607, .927184, .984, .59]);
    assert.deepEqual(field.uniforms.slabOrigin.value.toArray(), [-89.351227, -86.101181]);
    assert.equal(tactile.uniforms.slabProjection.value.w, .042);
    for (const material of [field, tactile]) {
      assert.equal(material.key, plaza.key);
      assert.equal(material.fragmentShader, plaza.fragmentShader);
      assert.match(material.fragmentShader, /slabFootprint = fwidth/);
    }
    for (const key of ['seat_granite', 'granite_riser']) {
      const seat = compileFinish(prefix + 'CKK376_Fields_' + key, {textures});
      assert.equal(seat.uniforms.groundFinish, textures.stone);
      assert.equal(seat.uniforms.slabProjection, undefined);
    }
    for (const key of ['edge_glass', 'stainless_steel', 'graphite', 'amber'])
      assert.equal(outdoorSurfaceKind(prefix + 'CKK376_Fields_' + key), null);
  }
});

test('Jointed steps and paths retain filtered aggregate on both sides of the detail swap', () => {
  const textures = createGroundTextureState();
  for (const name of ['OLD374_Clare_flamed_granite', 'OLD374_Clare_granite_lighter', 'OLD374_Clare_honed_granite',
    'OLD374_Clare_granite_coping', 'OLD374_Clare_pale_paving', 'OLD293_HOUGHTON_tactile_stone',
    'WEBSTER314_paving_lighter', 'BUSH326_paving', 'LincolnSquare324_street_granite', 'CrownHouse346_granite',
    'WestKingsway347_granite', 'SpaceHouse353_silver_granite', 'SITE322_Clement_kerb', 'KGS324_worn_pale_granite_steps_stone',
    'CON_V30_fine_grey_granite', 'CON208_neutral_gray_granite', 'SAR298_charcoal_granite']) {
    for (const prefix of ['WEB_', 'WEB_DETAIL_']) {
      assert.equal(outdoorSurfaceKind(prefix + name), 'stone', name);
      const {uniforms, fragmentShader} = compileFinish(prefix + name, {textures});
      assert.equal(uniforms.groundFinish, textures.stone);
      assert.equal(uniforms.surfaceFleck.value > .08, name.includes('granite'));
      assert.match(fragmentShader, /grainVisibility.*fwidth/);
      assert.doesNotMatch(fragmentShader, /slabVisibility/);
    }
  }
  for (const name of ['OLD374_Clare_stone_joint', 'OLD375_Clare_brushed_alloy', 'OLD375_Clare_ribbed_plate',
    'SAR298_smoked_pavement_glass', 'SITE_V48_globe_paving_inlay', 'OLD293_HOUGHTON_tactile'])
    assert.equal(outdoorSurfaceKind('WEB_' + name), null, name);
});

test('Old Building keeps its carved stone courses and the same filtered finish in both layers', () => {
  const campus = compileFinish('WEB_OLD313_limestone_1');
  const detail = compileFinish('WEB_DETAIL_OLD313_limestone_1');
  assert.equal(campus.fragmentShader, detail.fragmentShader);
  assert.match(campus.fragmentShader, /stoneClarity.*fwidth/);
  assert.match(campus.fragmentShader, /outgoingLight.*clareCourt/);
  assert.doesNotMatch(campus.fragmentShader, /slabVisibility/);
  for (const name of ['WEB_Pale campus paving', 'WEB_DETAIL_61A364_limestone']) {
    const other = compileFinish(name);
    assert.notEqual(campus.key, other.key);
    assert.doesNotMatch(other.fragmentShader, /stoneClarity|clareCourt/);
  }
});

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
    assert.deepEqual(shader.uniforms.slabProjection?.value.toArray(),
      code === 'LRB' ? [.995853, .090981, .86, .60] : undefined);
    assert.deepEqual(shader.uniforms.slabOrigin?.value.toArray(), code === 'LRB' ? [0, 0] : undefined);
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

test('the navigation model retains the tree trunks and timber supports at their original height', async () => {
  async function timber(path) {
    const bytes = await readFile(path);
    const model = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12)));
    const records = new Map();
    for (const {extras, mesh} of model.nodes) {
      if (!['LANDSCAPE', 'SITE'].includes(extras?.buildingCode)) continue;
      for (const p of model.meshes[mesh].primitives) {
        const {name} = model.materials[p.material];
        if (!/Oak public interior$|PARK233_estimated_timber$|SITE373_Plane_bark_warm_grey$/.test(name)) continue;
        const {min, max} = model.accessors[p.attributes.POSITION];
        records.set(extras.buildingCode + '/' + name, {
          indices:model.accessors[p.indices].count, bounds:[...min, ...max],
        });
      }
    }
    return records;
  }
  const original = await timber('web/public/models/campus.glb');
  assert.equal(original.size, 5);
  assert.equal(original.get('LANDSCAPE/WEB_SITE373_Plane_bark_warm_grey').indices, 8984 * 3);
  const overview = await timber('web/src/campus-low-bandwidth.glb');
  assert.deepEqual([...overview.keys()].sort(), [...original.keys()].sort());
  for (const [name, {indices, bounds}] of original) {
    const packed = overview.get(name);
    assert.equal(packed.indices, indices, name);
    // Compare the coordinates before rounding. A shared rounding boundary
    // can separate two points just 0.07 mm apart into adjacent millimetres.
    bounds.forEach((axis, i) => assert(Math.abs(axis - packed.bounds[i]) < .0005, name + ' axis ' + i));
  }
});

test('navigation retains park surfaces, mapped footways and the shared street finishes', async () => {
  const draco = await draco3d.createDecoderModule();
  // Interior points where the pale base used to show through the footway.
  // Include both park approaches and two other streets in the same batch.
  const crossings = {
    footway: [[-94.25,-132.45], [97.35,-215.95], [190.5,292.3], [-223.3,-269.7]],
    concrete: [[-54.25,-86.25]],
    flush_edge: [],
  };
  // Compare projected areas, not raw triangle counts. Welding omits several
  // zero-area triangles along the original path openings.
  function area(data, positionId, probes = []) {
    const missing = new Set(probes);
    const decoder = new draco.Decoder(), mesh = new draco.Mesh();
    const points = new draco.DracoFloat32Array(), face = new draco.DracoInt32Array();
    try {
      assert(decoder.DecodeArrayToMesh(data, data.length, mesh).ok());
      const position = decoder.GetAttributeByUniqueId(mesh, positionId);
      assert(decoder.GetAttributeFloatForAllPoints(mesh, position, points));
      let sum = 0;
      for (let i = 0; i < mesh.num_faces(); i++) {
        decoder.GetFaceFromMesh(mesh, i, face);
        const [a, b, c] = [0, 1, 2].map(j => 3 * face.GetValue(j));
        const dx = j => points.GetValue(j) - points.GetValue(a);
        const dz = j => points.GetValue(j + 2) - points.GetValue(a + 2);
        const determinant = dx(b) * dz(c) - dz(b) * dx(c);
        if (!determinant) continue;
        sum += Math.abs(determinant) / 2;
        for (const point of missing) {
          const x = point[0] - points.GetValue(a), z = point[1] - points.GetValue(a + 2);
          const u = (x * dz(c) - z * dx(c)) / determinant;
          const v = (z * dx(b) - x * dz(b)) / determinant;
          if (u >= 0 && v >= 0 && u + v <= 1) missing.delete(point);
        }
      }
      assert.deepEqual([...missing], [], 'Footway opened over the base paving');
      return sum;
    } finally {
      for (const object of [points, face, mesh, decoder]) draco.destroy(object);
    }
  }
  async function surfaces(path) {
    const bytes = await readFile(path), length = bytes.readUInt32LE(12);
    const model = JSON.parse(bytes.toString('utf8', 20, 20 + length));
    const result = new Map();
    for (const node of model.nodes.filter(n => ['SITE', 'LANDSCAPE'].includes(n.extras?.buildingCode))) {
      for (const p of model.meshes[node.mesh].primitives) {
        const {name, pbrMetallicRoughness: pbr} = model.materials[p.material];
        const kind = outdoorSurfaceKind(name);
        const pathType = node.extras.buildingCode === 'SITE' &&
          /SITE213_SITE_V47_slab_(footway|concrete|flush_edge)_courses$/.exec(name)?.[1];
        if (!pathType && !['grass', 'gravel', 'asphalt', 'paving-grid'].includes(kind)) continue;
        const surface = {color: pbr.baseColorFactor, roughness: pbr.roughnessFactor ?? 1, pathType};
        if (pathType || kind === 'grass' || kind === 'gravel') {
          const compressed = p.extensions.KHR_draco_mesh_compression;
          const view = model.bufferViews[compressed.bufferView], start = 28 + length + (view.byteOffset ?? 0);
          surface.area = area(bytes.subarray(start, start + view.byteLength),
            compressed.attributes.POSITION, crossings[pathType]);
        }
        result.set(name, surface);
      }
    }
    return result;
  }
  const source = await surfaces('web/public/models/campus.glb');
  const overview = await surfaces(new URL('../src/campus-low-bandwidth.glb', import.meta.url));
  assert.deepEqual(new Set([...source].map(([name, entry]) => entry.pathType || outdoorSurfaceKind(name))),
    new Set(['asphalt', 'grass', 'gravel', 'paving-grid', ...Object.keys(crossings)]));
  for (const [name, reference] of source) {
    const saved = overview.get(name);
    assert(saved, name);
    if (reference.pathType) {
      assert(Math.abs(saved.area / reference.area - 1) < .05, name);
      continue;
    }
    const expected = new THREE.MeshStandardMaterial({name, roughness:reference.roughness});
    expected.color.fromArray(reference.color);
    refineMaterialFinish(expected);
    assert.deepEqual(saved.color, [...expected.color.toArray(), 1], name);
    assert.equal(saved.roughness, expected.roughness, name);
    if (reference.area) assert(Math.abs(saved.area - reference.area) < .2, name);
  }
});
