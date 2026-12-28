import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS} from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import {MeshStandardMaterial, Ray, Vector3} from 'three';
import {refineMaterialFinish} from '../src/surface-materials.js';
import {verifyApprovedImageMaps} from '../tools/approved_image_maps.mjs';
import {validateBinaryGltf} from '../tools/publish-model-staging.mjs';

const catalogue = JSON.parse(await readFile('web/public/models/catalogue.json'));
const building = code => catalogue.buildings.find(b => b.code === code);
const nameOf = material => material.name.replace(/^WEB_(?:DETAIL_)?/, '');
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');

async function model(url) {
  const bytes = await readFile('web/public' + url);
  return {bytes, doc: validateBinaryGltf(bytes, url)};
}

function parts({doc}, code) {
  const nodes = doc.nodes.filter(n => n.extras?.buildingCode === code && n.mesh !== undefined);
  assert.ok(nodes.length, code);
  return nodes.flatMap(node => doc.meshes[node.mesh].primitives)
    .map(p => ({p, material: doc.materials[p.material]}));
}

const campus = await model('/models/campus.glb');
const exterior = code => model(building(code).detailedExterior.url);

test('all exported surfaces have a physical role and every rendered pane is dielectric', () => {
  // Some authored panes carry a nonzero source factor. The viewer clears it for glass.
  const authoredMetalness = new Map([
    ['5LF_NEXT_5LF_NEXT_GLAZING_upper_optics', .08], ['RCS224_glass', .28],
    ['WEBSTER314_glass', .17], ['WEBSTER314_glass_shade', .17], ['BUSH326_glass', .23],
    ['LCH203_material_glass', .08], ['POR_NEXT_POR_NEXT_EXTERIOR148_POR14_glass_finite_glass', .12],
  ]);
  let glazing = 0, opaque = 0;
  for (const {name, extras, pbrMetallicRoughness: pbr} of campus.doc.materials) {
    if (extras?.webSurfaceRole === 'opaque') {
      opaque++;
      continue;
    }
    assert.equal(extras?.webSurfaceRole, 'glazing', name);
    glazing++;
    assert.equal(pbr.metallicFactor, Math.fround(authoredMetalness.get(nameOf({name})) ?? 0), name);
    const pane = new MeshStandardMaterial({name, metalness: pbr.metallicFactor, userData: extras});
    refineMaterialFinish(pane);
    assert.equal(pane.metalness, 0, name);
  }
  assert.ok(glazing > 80 && opaque > 300);
});

test('the campus binds every approved image with UVs and uses the globe map on the globe', () => {
  const {bytes, doc} = campus;
  const maps = verifyApprovedImageMaps(bytes, doc, catalogue.generatedTextures);
  const hashes = records => records.map(r => r.sha256).sort();
  assert.deepEqual(hashes(maps), hashes(catalogue.generatedTextures));
  const used = new Set();
  for (const p of doc.meshes.flatMap(mesh => mesh.primitives)) {
    const material = doc.materials[p.material];
    const texture = material.pbrMetallicRoughness.baseColorTexture;
    if (!texture) continue;
    const map = maps[doc.textures[texture.index].source];
    assert.equal(doc.accessors[p.attributes.TEXCOORD_0]?.type, 'VEC2', material.name);
    assert.equal(map.kind, material.name.includes('globe_cartography') ? 'cartography' : 'material-finish', material.name);
    used.add(map.sha256);
  }
  assert.deepEqual(used, new Set(hashes(maps)));
});

test('OLD retains each procedural Portland finish in overview and selection', async () => {
  // The approved procedural limestone replaced the single packed OLD stone image.
  const finishes = ['ashlar', 'ashlar_warm', 'ashlar_light', 'cut_stone', 'window_reveal',
    'relief', 'arch_0', 'arch_1', 'arch_2', 'arch_3', 'arch_4'];
  for (const asset of [campus, await exterior('OLD')]) {
    const stone = parts(asset, 'OLD').filter(({material}) => nameOf(material).startsWith('OLD313_limestone_'));
    assert.deepEqual(new Set(stone.map(({material}) => nameOf(material))),
      new Set(finishes.map(part => 'OLD313_limestone_' + part)));
    for (const {p, material} of stone) {
      assert.equal(material.extras.webSurfaceRole, 'opaque', material.name);
      assert.equal(material.extras.surfaceDetail.kind, 'noise', material.name);
      assert.equal(asset.doc.accessors[p.attributes.TEXCOORD_0]?.type, 'VEC2', material.name);
    }
  }
});

test('selecting a building preserves its structural and public finishes from the overview', async () => {
  for (const code of ['CBG', 'MAR', 'CKK', 'SAW', 'LRB', 'KSW']) {
    const overview = new Set(parts(campus, code).map(({material}) => nameOf(material)));
    const detail = await exterior(code);
    for (const material of detail.doc.materials) {
      const name = nameOf(material);
      if (/^V1[67]_/.test(name)) continue; // Sub-centimetre detail meshes.
      assert.ok(overview.has(name), code + ' ' + name);
    }
    if (code === 'KSW') {
      for (const asset of [campus, detail]) {
        assert.ok(parts(asset, code).some(({material}) => nameOf(material).startsWith('KSW_NEXT_EXTERIOR195_white_sash_paint_')));
      }
    }
  }
});

test('authored rooms and cameras resolve to the correct published interiors', async () => {
  const source = JSON.parse(await readFile('web/tools/building-metadata.json'));
  assert.deepEqual(catalogue.buildings.map(b => b.code), source.buildings.map(b => b.code));
  for (const original of source.buildings) {
    const current = building(original.code);
    for (const key of ['interior', 'interiorStudy', 'interiorView', 'interiorCollection'])
      assert.deepEqual(current[key], original[key], original.code + ' ' + key);
    const rooms = current.interiorSpaces ?? [];
    const records = source.spaces.filter(space => space.code === original.code);
    const identity = ({id, label, scope, interiorStudy, interiorView}) => ({id, label, scope, interiorStudy, interiorView});
    assert.deepEqual(rooms.map(identity), records.map(identity), original.code);
    for (const entry of [...(original.interior ? [current] : []), ...rooms]) {
      const {url, sha256: expected, triangles} = entry.detailedInterior;
      if (entry.id) assert.equal(entry.interiorAsset, url, entry.id);
      const asset = await model(url);
      assert.equal(sha256(asset.bytes), expected, url);
      const geometry = parts(asset, entry.id ?? entry.code);
      assert.equal(geometry.reduce((n, {p}) => n + asset.doc.accessors[p.indices].count, 0), 3 * triangles, url);
    }
  }
});

test('Houghton light stays on the entrance side of the Old Building', () => {
  const surface = (code, finish, opacity = 1) => {
    const material = new MeshStandardMaterial({opacity, transparent:opacity < 1});
    material.name = 'WEB_DETAIL_' + finish;
    refineMaterialFinish(material, null, code && {code});
    const program = {uniforms:{}, fragmentShader:'#include <opaque_fragment>'};
    material.onBeforeCompile(program);
    return {material, program, key:material.customProgramCacheKey()};
  };

  const foyer = surface('OLD', 'OLD174_foyer_red');
  const other = surface('CON', 'OLD174_foyer_red');
  const room = surface(null, 'OLD174_foyer_red');
  assert.notEqual(foyer.key, other.key);
  assert.match(foyer.program.fragmentShader, /wallWash/);
  assert.doesNotMatch(other.program.fragmentShader, /wallWash/);
  assert.equal(other.program.uniforms.entryIrradiance.value.length(), 0);
  assert.equal(room.program.uniforms.entryIrradiance, undefined);
  const light = foyer.program.uniforms.entryIrradiance.value;
  assert.ok(light.x > light.y && light.y > light.z && light.z > 0);

  const glass = surface('OLD', 'OLD_ENTRANCE192_clear_glass', .28).material;
  assert.ok(glass.opacity > .1 && glass.opacity < .28);
  assert.equal(glass.depthWrite, false);
  assert.equal(surface(null, 'OLD_ENTRANCE192_clear_glass', .28).material.opacity, .28);
});

test('OLD foyer has metric slab and mat finishes, luminous diffusers and a supported entrance mat', async () => {
  const room = building('OLD').interiorSpaces.find(r => r.id === 'old-foyer');
  const {bytes} = await model(room.detailedInterior.url);
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({'draco3d.decoder': await draco3d.createDecoderModule()});
  const doc = await io.readBinary(bytes);
  const surfaces = doc.getRoot().listMeshes().flatMap(mesh => mesh.listPrimitives());
  const finish = part => surfaces.filter(p => p.getMaterial().getName() === 'WEB_DETAIL_OLD196_FOYER_' + part);
  function panels(name) {
    const found = finish(name);
    assert.ok(found.length, name);
    for (const p of found) {
      assert.equal(p.getMaterial().getExtras().surfaceDetail.kind, 'brick', name);
      assert.equal(p.getAttribute('TEXCOORD_0').getCount(), p.getAttribute('POSITION').getCount(), name);
    }
    return found[0];
  }
  const floor = panels('neutral_limestone_slabs');
  const mat = panels('dark_ribbed_entrance_mat');
  assert.ok(finish('warm_disc_diffusers').some(p => p.getMaterial().getEmissiveFactor().some(v => v > 0)));

  // The mat is rotated. Its X and Z extrema locate the four corners of the panel assembly.
  const vertex = (p, i) => new Vector3().fromArray(p.getAttribute('POSITION').getArray(), 3 * i);
  const corners = Array.from({length: mat.getAttribute('POSITION').getCount()}, (_, i) => vertex(mat, i));
  const left = corners.reduce((a, b) => a.x < b.x ? a : b);
  const near = corners.reduce((a, b) => a.z < b.z ? a : b);
  const far = corners.reduce((a, b) => a.z > b.z ? a : b);
  const indices = floor.getIndices().getArray();
  for (const u of [0, .5, 1]) for (const v of [0, .5, 1]) {
    const point = left.clone().lerp(near, u).addScaledVector(far.clone().sub(left), v);
    const ray = new Ray(point, new Vector3(0, -1, 0));
    let supported = false;
    for (let i = 0; i < indices.length; i += 3) {
      const hit = ray.intersectTriangle(vertex(floor, indices[i]), vertex(floor, indices[i + 1]),
        vertex(floor, indices[i + 2]), false, new Vector3());
      if (hit && point.distanceTo(hit) < .01) supported = true;
    }
    assert.ok(supported, 'Unsupported mat at ' + [u, v]);
  }
});

test('LRB public interiors retain the same geometry and share the exterior roof panels', async () => {
  const basic = await model('/models/lrb-interior.glb');
  const detail = await model(building('LRB').detailedInterior.url);
  const outside = await exterior('LRB');
  function geometry(asset, code) {
    return parts(asset, code).map(({p, material}) => {
      const {min, max} = asset.doc.accessors[p.attributes.POSITION];
      return {name: nameOf(material), min, max, indices: asset.doc.accessors[p.indices].count};
    }).sort((a, b) => a.name.localeCompare(b.name));
  }
  assert.deepEqual(geometry(basic, 'LRB_INTERIOR'), geometry(detail, 'LRB'));
  function compressed(asset, p) {
    const view = asset.doc.bufferViews[p.extensions.KHR_draco_mesh_compression.bufferView];
    const offset = 28 + asset.bytes.readUInt32LE(12) + (view.byteOffset ?? 0);
    return sha256(asset.bytes.subarray(offset, offset + view.byteLength));
  }
  const roof = parts(detail, 'LRB').filter(({material}) => nameOf(material).startsWith('LRB196_FINISH_'));
  assert.equal(roof.length, 6);
  for (const {material, p} of roof) {
    const name = nameOf(material);
    for (const [asset, code] of [[basic, 'LRB_INTERIOR'], [outside, 'LRB'], [campus, 'LRB']]) {
      const other = parts(asset, code).find(part => nameOf(part.material) === name);
      assert.deepEqual({...other.material, name}, {...material, name}, name);
      // The graphite frames are batched with additional exterior windows.
      if (asset === outside && !name.endsWith('_graphite_frames'))
        assert.equal(compressed(outside, other.p), compressed(detail, p), name);
    }
  }
});
