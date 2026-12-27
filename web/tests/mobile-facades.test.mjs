import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {NodeIO} from '@gltf-transform/core';
import {KHRDracoMeshCompression} from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import {BufferAttribute, BufferGeometry, DoubleSide, Mesh, MeshBasicMaterial, Raycaster, Vector3} from 'three';

// Decode just the wall. The navigation layer combines all opaque SAW surfaces.
async function wall({json, resources}, code, material) {
  const {mesh} = json.nodes.find(n => n.extras?.buildingCode === code);
  const source = json.meshes[mesh].primitives.find(p => json.materials[p.material].name === material);
  assert(source, code+' missing '+material);
  const p = structuredClone(source);
  const draco = p.extensions.KHR_draco_mesh_compression;
  const accessors = [json.accessors[p.indices]];
  p.indices = 0;
  for (const key in p.attributes) p.attributes[key] = accessors.push(json.accessors[p.attributes[key]]) - 1;
  const bufferViews = [json.bufferViews[draco.bufferView]];
  draco.bufferView = 0;
  delete p.material;
  const doc = await io.readJSON({resources, json:{
    asset:json.asset, buffers:json.buffers, bufferViews, accessors,
    extensionsUsed:['KHR_draco_mesh_compression'], meshes:[{primitives:[p]}],
  }});
  const [surface] = doc.getRoot().listMeshes()[0].listPrimitives();
  const geometry = new BufferGeometry();
  geometry.setIndex(new BufferAttribute(surface.getIndices().getArray(), 1));
  for (const key of ['POSITION','NORMAL']) {
    const attribute = surface.getAttribute(key);
    if (attribute) geometry.setAttribute(key.toLowerCase(), new BufferAttribute(attribute.getArray(), 3));
  }
  return new Mesh(geometry, new MeshBasicMaterial({side:DoubleSide}));
}

// Gallery camera positions and reference hits on the desktop campus, in metres.
const globe = [-43,5.3,28];
const folds = [
  [-58.2613,17.5303,4.4949], [-62.5568,15.9273,10.7611], [-58.711,15.0408,7.367],
  [-59.4351,13.5612,10.2932], [-60.8007,12.1019,8.5429], [-60.8111,9.1473,11.2489],
  [-61.0744,3.8018,12.1239], [-59.4079,1.1383,12.7993],
];
const limestone = [-23.465288,4.5,-77.877609];
const square = [38.830795,6.03,35.441383];
const io = new NodeIO().registerExtensions([KHRDracoMeshCompression])
  .registerDependencies({'draco3d.decoder':await draco3d.createDecoderModule()});
const {url} = JSON.parse(await readFile('web/public/models/mobile-campus.json'));
const mobile = await io.readAsJSON('web/public'+url);
const navigation = await io.readAsJSON('web/src/campus-low-bandwidth.glb');

for (const [model, code, material, camera, targets] of [
  [navigation, 'SAW', 'Masonry', globe, folds],
  [mobile, 'SAW', 'WEB_D2_brick_palette26_SAW', globe, folds],
  [mobile, 'OLD', 'WEB_OLD313_limestone_ashlar', [4.53,2.96,88.7], [
    [-1.40228,6.36499,82.52921], [1.20572,4.97866,77.43091],
  ]],
  [mobile, 'OLD', 'WEB_OLD313_limestone_ashlar', [5.040816,7.8,19.125811], [
    [-18.00154,8.02319,35.69195], [-17.83132,12.93058,35.77929], [-17.57078,13.88591,35.91301],
  ]],
  [mobile, 'MAR', 'WEB_MAR_D3_concrete', limestone, [
    [-15.83132,12.21734,-68.00731], [-17.05055,12.45502,-66.57776],
  ]],
  [mobile, 'MAR', 'WEB_MAR314_precast_panels', limestone, [
    [-23.00061,12.63502,-64.30683], [-18.84368,14.46659,-61.23324],
  ]],
  [mobile, 'CBG', 'WEB_CBG194_white_powdercoat.002', square, [
    [27.44943,2.85743,45.55289], [27.45046,13.01164,45.55339],
  ]],
  [mobile, 'CBG', 'WEB_CBG326_square_end_clear_glass', square, [
    [31.97717,6.56611,48.32292], [30.92008,8.91914,47.80676], [33.90518,5.07856,49.26435],
  ]],
]) test(code+' preserves '+material+' from '+camera, async () => {
  const surface = await wall(model, code, material);
  const eye = new Vector3(...camera);
  for (const xyz of targets) {
    const target = new Vector3(...xyz);
    const [hit] = new Raycaster(eye, target.clone().sub(eye).normalize()).intersectObject(surface);
    assert(hit && hit.point.distanceTo(target) < .05, 'Surface shifted at '+xyz);
    if (model === mobile)
      assert(Math.abs(hit.normal.normalize().dot(hit.face.normal)) > .95, 'Smoothed across a fold at '+xyz);
  }
});
