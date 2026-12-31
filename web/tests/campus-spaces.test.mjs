import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import draco3d from 'draco3dgltf';
import {validateBinaryGltf} from '../tools/publish-model-staging.mjs';

const json = async path => JSON.parse(await readFile(path, 'utf8'));
const catalogue = await json('web/public/models/catalogue.json');
const draco = await draco3d.createDecoderModule();

async function model(url) {
  const bytes = await readFile('web/public' + url);
  const gltf = validateBinaryGltf(bytes, url);
  return {bytes, ...gltf};
}

async function modelFromNavigation() {
  const bytes = await readFile('web/src/campus-low-bandwidth.glb');
  return {bytes, ...validateBinaryGltf(bytes, 'campus-low-bandwidth.glb')};
}

function surfaces(asset, code) {
  const node = asset.nodes.find(n => n.extras?.buildingCode === code);
  assert(node, code);
  return asset.meshes[node.mesh].primitives.map(p => ({...p, material:asset.materials[p.material]}));
}

// Decode just the selected primitive. The campus also contains thousands of unrelated primitives.
function triangles(asset, primitive) {
  const compressed = primitive.extensions.KHR_draco_mesh_compression;
  const view = asset.bufferViews[compressed.bufferView];
  const offset = 28 + asset.bytes.readUInt32LE(12) + (view.byteOffset ?? 0);
  const data = asset.bytes.subarray(offset, offset + view.byteLength);
  const decoder = new draco.Decoder(), mesh = new draco.Mesh();
  const points = new draco.DracoFloat32Array(), face = new draco.DracoInt32Array();
  try {
    assert(decoder.DecodeArrayToMesh(data, data.length, mesh).ok(), primitive.material.name);
    const position = decoder.GetAttributeByUniqueId(mesh, compressed.attributes.POSITION);
    assert(decoder.GetAttributeFloatForAllPoints(mesh, position, points));
    assert.equal(mesh.num_faces() * 3, asset.accessors[primitive.indices].count);
    return Array.from({length:mesh.num_faces()}, (_, i) => {
      decoder.GetFaceFromMesh(mesh, i, face);
      return [0, 1, 2].map(j => [0, 1, 2].map(k => points.GetValue(3 * face.GetValue(j) + k)));
    });
  } finally {
    for (const object of [points, face, mesh, decoder]) draco.destroy(object);
  }
}

// Vertex and face indices differ after welding. Rotate each triangle to a
// common starting vertex without reversing its winding.
function triangleKey(face) {
  const vertices = face.map(point => point.join(','));
  const first = vertices.indexOf([...vertices].sort()[0]);
  return [...vertices.slice(first), ...vertices.slice(0, first)].join('/');
}

function projectedArea([[x,,z], [bx,,bz], [cx,,cz]]) {
  return ((bz - z) * (cx - x) - (bx - x) * (cz - z)) / 2;
}

// Each seat top comprises two triangles sharing a diagonal. Its midpoint identifies
// the chair even when rotated. MAR also has a separate chair at the lectern.
function seatCenters(faces, height, area) {
  const centers = new Map();
  for (const f of faces) {
    if (!f.every(([,y]) => Math.abs(y - height) < .001) || Math.abs(projectedArea(f) * 2 - area) > .001) continue;
    const edges = f.map((a, i) => [a, f[(i + 1) % 3]]);
    const length = ([a,b]) => Math.hypot(a[0] - b[0], a[2] - b[2]);
    const [a,b] = edges.sort((u,v) => length(v) - length(u))[0];
    const center = [0,2].map(i => ((a[i] + b[i]) / 2).toFixed(3)).join(',');
    centers.set(center, (centers.get(center) ?? 0) + 1);
  }
  for (const [center, count] of centers) assert.equal(count, 2, 'Incomplete or overlapping seat at ' + center);
  return centers;
}

for (const [id, seats, material, height, area, limit] of [
  ['faw-401', 30, '_mustard_yellow_upholstery', .4925, .46 * .44, 500_000],
  ['clm-502', 120, '_seat', .4775, .415 * .41, 500_000],
  ['old-321', 32, '_dark', .49, .46 * .43, 1_000_000],
  ['mar-107', 20, '_dark', .4775, .46 * .43, 1_000_000],
]) test(id + ' retains its historical student capacity and independent room view', async () => {
  const code = id.slice(0, 3).toUpperCase();
  const room = catalogue.buildings.find(b => b.code === code).interiorSpaces.find(r => r.id === id);
  assert.equal(room.interiorStudy.kind, 'room-sample');
  assert.match(room.scope, /历史.*估计.*不代表2026/);
  assert.equal(Number(room.scope.match(/(\d+)座/)[1]), seats);
  assert.equal(room.gallery, id + '-interior');
  const {position, target, fov} = room.interiorView;
  const {min, max} = room.interiorBounds;
  for (const vector of [position, target]) assert(vector.length === 3 && vector.every(Number.isFinite));
  assert(target.every((v, i) => min[i] <= v && v <= max[i]));
  assert(position.some((v, i) => v < min[i] || v > max[i]));
  assert(fov > 0 && fov < 180);

  const detail = room.detailedInterior;
  assert.equal(room.interiorAsset, detail.url);
  const asset = await model(detail.url);
  assert(asset.bytes.length < limit);
  assert.equal(createHash('sha256').update(asset.bytes).digest('hex'), detail.sha256);
  assert.deepEqual(asset.nodes.map(n => n.extras.buildingCode), [id]);
  const parts = surfaces(asset, id);
  let count = 0;
  for (const part of parts) {
    const uv = asset.accessors[part.attributes.TEXCOORD_0];
    assert.equal(uv.type, 'VEC2');
    assert.equal(uv.count, asset.accessors[part.attributes.POSITION].count);
    count += asset.accessors[part.indices].count / 3;
  }
  assert.equal(count, detail.triangles);
  assert(count > 0 && count < 40_000);
  const chairs = parts.find(p => p.material.name.replace(/\.\d+$/, '').endsWith(material));
  const centers = seatCenters(triangles(asset, chairs), height, area);
  if (id === 'mar-107') assert(centers.delete('2.424,2.496'), 'Missing lecturer chair');
  assert.equal(centers.size, seats);
});

const campus = await model('/models/campus.glb');

test('mobile retains every road and park triangle including openings and winding', async () => {
  const mobile = await model((await json('web/public/models/mobile-campus.json')).url);
  for (const [code, name, area] of [
    ['SITE', 'WEB_Road asphalt.002', 46482.71],
    ['SITE', 'WEB_Road asphalt', 262.08],
    ['LANDSCAPE', 'WEB_SITE209_GIS_green_way_30613392_path_openings_Lincoln Inn Fields grass.001', 26446.03],
  ]) {
    function geometry(asset) {
      const part = surfaces(asset, code).find(p => p.material.name === name);
      // Welding discards degenerate faces. Compare the remaining coordinates
      // independent of indexing, preserving the sign of each projected area.
      const faces = triangles(asset, part).filter(f => projectedArea(f) !== 0);
      const actual = faces.reduce((sum, f) => sum + projectedArea(f), 0);
      assert(Math.abs(actual - area) < .01, name + ' projected area ' + actual);
      const keys = faces.map(triangleKey);
      assert.equal(new Set(keys).size, keys.length, name + ' has duplicate faces');
      return keys.sort();
    }
    assert.deepEqual(geometry(mobile), geometry(campus), name);
  }
});

test('context masonry and opaque tree crowns stay outside the building meshes', () => {
  const finishes = new Set(), brick = new Set(), canopy = new Set();
  let foliageTriangles = 0;
  for (const {extras:{buildingCode:code}} of campus.nodes) {
    for (const p of surfaces(campus, code)) {
      const {name, extras, alphaMode, pbrMetallicRoughness} = p.material;
      if (!/CONTEXT199_|LANDSCAPE199_/.test(name)) continue;
      assert.equal(alphaMode ?? 'OPAQUE', 'OPAQUE');
      assert.equal(pbrMetallicRoughness?.baseColorTexture, undefined);
      if (name.includes('CONTEXT199_')) {
        assert.equal(code, 'CONTEXT');
        finishes.add(name);
        if (name.endsWith('_brick')) {
          assert.equal(extras.surfaceDetail.kind, 'brick');
          assert.notEqual(p.attributes.TEXCOORD_0, undefined);
          brick.add(name);
        }
      } else {
        assert(['CONTEXT', 'LANDSCAPE'].includes(code));
        if (code === 'LANDSCAPE') canopy.add(name);
        foliageTriangles += campus.accessors[p.indices].count / 3;
      }
    }
  }
  assert.equal(finishes.size, 11);
  assert.equal(brick.size, 3);
  assert.equal(canopy.size, 2);
  assert(foliageTriangles > 100_000 && foliageTriangles < 200_000);
});

test('Clare Market entrance retains matching frames and glazing in the campus and OLD detail', async () => {
  const detail = await model(catalogue.buildings.find(b => b.code === 'OLD').detailedExterior.url);
  for (const [suffix, indices, role] of [
    ['OLD321_Clare_cobalt_steel', 30204, 'opaque'],
    ['OLD292_CLARE_charcoal_metal', 216, 'opaque'],
    ['OLD292_CLARE_door_glass', 24, 'glazing'],
  ]) {
    function portal(asset) {
      const p = surfaces(asset, 'OLD').find(p => p.material.name.endsWith(suffix));
      assert.equal(p.material.extras.webSurfaceRole, role);
      assert.equal(p.material.alphaMode ?? 'OPAQUE', role === 'glazing' ? 'BLEND' : 'OPAQUE');
      assert.equal(asset.accessors[p.indices].count, indices);
      return triangles(asset, p).map(triangleKey).sort();
    }
    assert.deepEqual(portal(campus), portal(detail), suffix);
  }
});

test('Clare Market keeps the same risers, rails, threshold panels, side door and red letter profiles at each scale', async () => {
  const detail = await model(catalogue.buildings.find(b => b.code === 'OLD').detailedExterior.url);
  const mobile = await model((await json('web/public/models/mobile-campus.json')).url);
  const navigation = await modelFromNavigation();

  // Work in metres along the Clare Market frontage, out onto the street and up.
  function local([x, y, z]) {
    const east = x + 6.698913, north = 37.838875 - z;
    return [-.8917354 * east + .4525572 * north, .4525572 * east + .8917354 * north, y];
  }
  function near(value, expected) {
    return Math.abs(value - expected) < .003;
  }
  function checkEntrance(faces) {
    const points = faces.flat().map(local);
    const sign = points.filter(([x, d]) => x > -5.19 && x < -3.19 && d > 4.026 && d < 4.04);
    const span = values => Math.max(...values) - Math.min(...values);
    assert(near(span(sign.map(([x]) => x)), 1.96));
    assert(near(span(sign.map(([, , z]) => z)), 2.45));
    for (let i = 0; i < 5; i++) {
      const d = 3.04 - i * .28, z = .05 + (i + 1) * .151;
      const edge = points.filter(([, depth, height]) => near(depth, d) && near(height, z));
      assert(span(edge.map(([x]) => x)) > 3.7, 'riser ' + (i + 1));

      const centre = -7.443 + i * .515;
      for (const side of [-1, 1]) {
        const ribs = points.filter(([x, d, z]) => near(x, centre + side * .23) &&
          d > 1.276 && d < 1.714 && near(z, .814));
        for (let k = 0; k < 8; k++) {
          const mid = 1.276 + (k + .5) * .438 / 8;
          for (const end of [-.012, .012])
            assert(ribs.some(([, d]) => near(d, mid + end)), 'landing plate ' + (i + 1) + ', rib ' + (k + 1));
        }
      }
    }
    // Corners of the blue side door in the limestone return.
    for (const edge of [.741, 1.712]) {
      for (const level of [.799, 3.303])
        assert(points.some(([x, d, z]) => near(x, -8.003) && near(d, edge) && near(z, level)));
    }
    // Both rails run horizontally beyond the bottom edge of the stairs.
    for (const side of [-7.826, -4.621])
      assert(points.some(([x, d, z]) => Math.abs(x - side) < .03 && d > 3.16 && near(z, .95)));
  }
  function entrance(asset) {
    return surfaces(asset, 'OLD')
      .filter(p => /OLD375_Clare_|OLD374_Clare_(?:.*granite.*|.*enamel|pale_paving|brushed_stainless_steel)$/.test(p.material.name))
      .flatMap(p => triangles(asset, p));
  }
  const geometry = entrance(campus);
  checkEntrance(geometry);
  const signature = faces => createHash('sha256').update(faces.map(triangleKey).sort().join(';')).digest('hex');
  for (const asset of [detail, mobile]) assert.equal(signature(entrance(asset)), signature(geometry));
  // Navigation bakes material colours into a single indexed masonry draw.
  const masonry = surfaces(navigation, 'OLD').find(p => p.material.name === 'Masonry');
  checkEntrance(triangles(navigation, masonry));
});

test("library entry and upper glazing retain distinct optical properties", async () => {
  const library = await model(catalogue.buildings.find(b => b.code === 'LRB').detailedExterior.url);
  const panes = surfaces(library, 'LRB').filter(p => p.material.name.includes('LRB233_'));
  assert.equal(panes.filter(p => p.material.name.includes('entry_dielectric')).length, 1);
  assert.ok(panes.some(p => p.material.name.includes('limited_transmission')));
  for (const {material} of panes) {
    assert.equal(material.alphaMode, 'BLEND');
    assert.equal(material.extras.webSurfaceRole, 'glazing');
    assert.equal(material.pbrMetallicRoughness.metallicFactor, 0);
    const alpha = material.name.includes('entry_dielectric') ? .30 : .76;
    assert.ok(Math.abs(material.pbrMetallicRoughness.baseColorFactor[3] - alpha) < .00001);
  }
});

test("street signs and window graphics keep their outlines through every model swap", async () => {
  const mobile = await model((await json('web/public/models/mobile-campus.json')).url);
  const navigation = await modelFromNavigation();
  // The library window runs diagonally across the plaza. Work in metres
  // along and out from the facade so the glass behind the film is excluded.
  function watkins([east, height, south]) {
    const x = east - 33.98667048, z = south + 8.98161177;
    return [.76127046*x + .64843446*z, height, -.64843446*x + .76127046*z];
  }
  const studies = [
    {code:'PEA', tag:'_GlobeCourt_', zones:[[-55.9, -55.4, 3.71, 4.12, 22.47, 23.41]]},
    {code:'SITE', tag:'_GlobeCourt_', zones:[
      [-47.84, -47.2, .055, .15, 22.09, 22.64], [-54.8, -54.58, .16, .87, 22.37, 23.66],
    ]},
    {code:'LRB', tag:'_WatkinsLibrary_', local:watkins, zones:[
      [-6.56, -4.83, .73, 1.65, .122, .15], [-4.41, -3.35, .83, 2.19, .134, .195],
    ]},
  ];
  for (const {code, tag, zones, local} of studies) {
    const panels = asset => surfaces(asset, code).filter(p => p.material.name.includes(tag));
    const originals = panels(campus);
    assert.ok(originals.length >= 4, code);
    const points = originals.flatMap(p => triangles(campus, p).flat());
    const variants = [mobile, navigation];
    if (code !== 'SITE') variants.push(await model(catalogue.buildings.find(b => b.code === code).detailedExterior.url));
    // Navigation combines paint and metal in larger vertex colour batches.
    for (const asset of variants) {
      const candidates = asset === navigation ? surfaces(asset, code) : panels(asset);
      const actual = candidates.flatMap(p => triangles(asset, p).flat());
      for (const [left,right,low,high,near,far] of zones) {
        const inside = point => {
          const [x,y,z] = local ? local(point) : point;
          return x >= left && x <= right && y >= low && y <= high && z >= near && z <= far;
        };
        const reference = points.filter(inside);
        assert.ok(reference.length >= 100);
        const available = actual.filter(inside);
        assert.equal(available.length, reference.length, code);
        for (const axis of [0,1,2]) {
          const ordered = list => list.map(point => point[axis]).sort((a,b) => a-b);
          const copy = ordered(available);
          assert.ok(ordered(reference).every((x,i) => Math.abs(x-copy[i]) < .001), code);
        }
      }
    }
  }
});

test("The White Horse and the paired yellow returns stay in place across all three models", async () => {
  const mobile = await model((await json('web/public/models/mobile-campus.json')).url);
  const navigation = await modelFromNavigation();
  const local = ([east, z, south]) => {
    const x = east + 37.555302, y = south + 1.847023;
    return [.939887*x + .341485*y, -.341485*x + .939887*y, z];
  };
  for (const [code, name, anchors] of [
    ['CONTEXT', '_WhiteHorse_', [
      [.13, .632, 4.617], [.38, 1.696, 4.617], // projecting sign
      [1.114, .303, .969], [2.784, .303, .969], // red sash panel
      [.102, .456, 4.093], [4.49, .456, 4.093], // gilt fascia rule
    ]],
    ['SITE', '_ClementsLane_', [
      [-5.185, 2.286, .062], [-5.059, 2.286, .062], // two curved returns
      [14.6, 1.907, .062], [14.6, 2.033, .062],
      [14.6, 3.79, .062], [14.6, 3.664, .062],
    ]],
  ]) {
    const feature = asset => surfaces(asset, code).filter(p => p.material.name.includes(name));
    for (const p of feature(campus)) {
      const name = p.material.name;
      const twin = feature(mobile).find(q => q.material.name === name);
      assert.ok(twin, name);
      // A second Draco encode may round a coordinate by one float32 step
      // at this distance from the origin. Check every corner and winding.
      const copy = triangles(mobile, twin);
      const faces = triangles(campus, p);
      assert.equal(copy.length, faces.length, name);
      const samePoint = (a,b) => a.every((x,i) => Math.abs(x-b[i]) < .000005);
      for (const face of faces) {
        const match = copy.findIndex(f => f.some((origin, i) =>
          samePoint(face[0],origin) && samePoint(face[1],f[(i+1)%3]) && samePoint(face[2],f[(i+2)%3])));
        assert.notEqual(match, -1, name);
        copy.splice(match, 1);
      }
    }
    const low = surfaces(navigation, code);
    const section = low.filter(p => {
      const box = navigation.accessors[p.attributes.POSITION];
      return box.min[0] < -23 && box.max[0] > -46 && box.min[2] < 11 && box.max[2] > -3;
    });
    for (const [asset, parts] of [[campus, feature(campus)], [navigation, section]]) {
      const matches = new Set();
      for (const p of parts) for (const face of triangles(asset, p)) for (const point of face) {
        if (point[0] < -46 || point[0] > -23 || point[2] < -3 || point[2] > 11) continue;
        const v = local(point);
        for (const a of anchors) if (a.every((n,i)=>Math.abs(n-v[i]) < .003)) matches.add(a);
      }
      assert.deepEqual(anchors.filter(p => !matches.has(p)), [], code);
    }
  }
});

test("The CKK forecourt and portico stay registered from navigation to detail", async () => {
  const ckk = catalogue.buildings.find(b => b.code === 'CKK');
  const mobile = await model((await json('web/public/models/mobile-campus.json')).url);
  const detail = await model(ckk.detailedExterior.url);
  const navigation = await modelFromNavigation();
  function front(asset) {
    return surfaces(asset, 'CKK')
      .filter(p => /CKK(?:376_Fields_|377_Portico_|291_name_dark_lettering)/.test(p.material.name))
      .flatMap(p => triangles(asset, p));
  }
  const faces = front(campus);
  const signature = input => createHash('sha256').update(input.map(triangleKey).sort().join(';')).digest('hex');
  for (const asset of [mobile, detail]) assert.equal(signature(front(asset)), signature(faces));
  function local([x, h, z]) {
    x += 89.351227;
    z += 86.101181;
    return [-.374607*x - .927184*z, .927184*x - .374607*z, h];
  }
  const low = surfaces(navigation, 'CKK').flatMap(p => triangles(navigation, p));
  for (const mesh of [faces, low]) {
    const points = mesh.flat().map(local);
    const has = (x, d, z) => points.some(([a, b, c]) =>
      Math.abs(a-x) < .003 && Math.abs(b-d) < .003 && Math.abs(c-z) < .003);
    for (const side of [-1, 1]) {
      assert(has(side*3.94, 1.38, .572), 'approach at sill');
      assert(has(side*3.94, 12, .032), 'uninterrupted central approach');
      for (let i = 0; i < 3; i++)
        assert(has(side*3.94, 8.78 + i*.355, .572 - i*.18), 'step ' + (i+1));
      for (const x of [.905, 2.715])
        assert(has(side*x + .055, 11.79, .032 + .21*.54/10.62 + .828), 'reflective bollard band');
      assert(has(side*1.6 + .352, 1.111, .924), 'column base');
    }
    const name = points.filter(([, d, h]) => d > 1.052 && d < 1.071 && h > 4.59 && h < 4.81);
    const edges = name.map(p => p[0]);
    assert(Math.abs(Math.max(...edges) - Math.min(...edges) - 2.67) < .003, 'frieze lettering');
  }
});

test('CBG design evidence keeps the inherited six bays distinct from the seven bays in the plans and photographs', async () => {
  const {cbgGridReview200:plan, cbgBuiltGridReview201:survey} = await json('web/tools/building-metadata.json');
  assert.equal(plan.designGridSpansMetres.length, 7);
  assert(plan.designGridSpansMetres.every(x => x > 5.8 && x < 6.3));
  assert.deepEqual([survey.majorAxisCount, survey.majorBayCount], [8, 7]);
  assert.deepEqual([survey.nativeAxes, survey.nativeBays], [7, 6]);
  assert(survey.nativeGridPitchMetres > 8.1 && survey.nativeGridPitchMetres < 8.2);
  assert.equal(plan.inheritedModelSpanMetres, survey.nativeGridPitchMetres);
  assert.deepEqual(survey.engineerGridMetres, [6, 9]);
  assert.equal(survey.roofCandidateMerged, false);
});
