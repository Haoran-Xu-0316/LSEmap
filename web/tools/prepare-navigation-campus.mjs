/** Build a small, pickable navigation layer from the same approved campus.
 * Never average wall and roof normals across edges. The viewer derives flat
 * normals from the original face winding and uses linear vertex colours.
 */
import {Document, NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS, KHRDracoMeshCompression} from '@gltf-transform/extensions';
import {weldPrimitive} from '@gltf-transform/functions';
import {MeshoptSimplifier} from 'meshoptimizer';
import draco3d from 'draco3dgltf';
import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {MeshStandardMaterial} from 'three';
import {refineMaterialFinish, isGlazingMaterial} from '../src/surface-materials.js';

const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder': await draco3d.createDecoderModule(),
  'draco3d.encoder': await draco3d.createEncoderModule(),
});
await MeshoptSimplifier.ready;
const source = await readFile('web/public/models/campus.glb');
const catalogue = JSON.parse(await readFile('web/public/models/catalogue.json'));
const input = await io.readBinary(source);
const output = new Document();
const buffer = output.createBuffer();
const scene = output.createScene().setExtras({sourceModelSha256:catalogue.sourceModelSha256,
  sourceCampusSha256:hash(source)});
const materials = new Map();
const tolerance = {LANDSCAPE:.82, CONTEXT:.46, SITE:.18, CBG:.075};
function hash(bytes) { return createHash('sha256').update(bytes).digest('hex'); }
const linearByte = x => Math.round(255 * Math.max(0, Math.min(1, x)));

function surface(primitive, code) {
  const original = primitive.getMaterial();
  const name = original.getName();
  // Street cropping relies on the original material names for trees and paving.
  if (code === 'SITE' || code === 'LANDSCAPE') {
    if (!materials.has(name)) materials.set(name, output.createMaterial(name)
      .setBaseColorFactor([...original.getBaseColorFactor().slice(0,3), 1])
      .setDoubleSided(true).setMetallicFactor(0).setRoughnessFactor(original.getRoughnessFactor()));
    return {role:name};
  }
  const material = new MeshStandardMaterial();
  material.name = name;
  material.userData = original.getExtras();
  material.color.fromArray(original.getBaseColorFactor());
  material.roughness = original.getRoughnessFactor();
  material.metalness = original.getMetallicFactor();
  material.transparent = original.getAlphaMode() === 'BLEND';
  material.opacity = original.getBaseColorFactor()[3];
  refineMaterialFinish(material, null, {code});
  const glass = isGlazingMaterial(material);
  if (glass && material.transparent) material.color.lerp({r:.09,g:.13,b:.17}, .52);
  const emission = material.emissive.toArray();
  const rgb = material.color.toArray().map((v,i) => linearByte(v + emission[i] * .68));
  return {rgb, role:glass ? 'Windows' : 'Masonry'};
}

function append(batch, p, rgb, code) {
  for (const key of p.listSemantics()) if (key !== 'POSITION') p.setAttribute(key, null);
  weldPrimitive(p);
  const points = p.getAttribute('POSITION').getArray();
  let faces = new Uint32Array(p.getIndices().getArray());
  const scale = MeshoptSimplifier.getScale(points, 3);
  // Bound simplification in world metres. Keep the tighter spacing of CBG's fins.
  if (faces.length > 72 && scale > 0) {
    const metres = tolerance[code] ?? .20;
    const [simple] = MeshoptSimplifier.simplify(faces, points, 3, 0,
      Math.min(metres / scale, .1), ['Permissive','Prune']);
    faces = simple;
  }
  const vertices = new Uint32Array(points.length / 3);
  for (const index of faces) {
    if (!vertices[index]) {
      const i = index * 3;
      batch.xyz.push(points[i], points[i+1], points[i+2]);
      if (rgb) batch.colors.push(...rgb);
      vertices[index] = batch.xyz.length / 3;
    }
    batch.indices.push(vertices[index] - 1);
  }
}

for (const node of input.getRoot().listNodes()) {
  const code = node.getExtras().buildingCode;
  if (!code || !node.getMesh() || node.getParentNode()) throw Error('Unexpected campus layout');
  const mesh = output.createMesh(code);
  const batches = new Map();
  for (const p of node.getMesh().listPrimitives()) {
    const {role, rgb} = surface(p,code);
    if (!batches.has(role)) batches.set(role, {xyz:[], colors:[], indices:[]});
    append(batches.get(role), p, rgb, code);
  }
  for (const [role, b] of batches) {
    if (!b.indices.length) continue;
    if (!materials.has(role)) materials.set(role, output.createMaterial(role)
      .setDoubleSided(true).setMetallicFactor(0).setRoughnessFactor(role === 'Windows' ? .32 : .85));
    const indices = b.xyz.length/3 < 65535 ? new Uint16Array(b.indices) : new Uint32Array(b.indices);
    const primitive = output.createPrimitive().setMaterial(materials.get(role))
      .setAttribute('POSITION', output.createAccessor().setBuffer(buffer).setType('VEC3').setArray(new Float32Array(b.xyz)))
      .setIndices(output.createAccessor().setBuffer(buffer).setType('SCALAR').setArray(indices));
    if (b.colors.length) primitive.setAttribute('COLOR_0', output.createAccessor().setBuffer(buffer)
      .setType('VEC3').setNormalized(true).setArray(new Uint8Array(b.colors)));
    mesh.addPrimitive(primitive);
  }
  if (!mesh.listPrimitives().length) throw Error('Missing group: ' + code);
  scene.addChild(output.createNode(code).setMesh(mesh).setExtras({buildingCode:code}).setMatrix(node.getMatrix()));
}
output.createExtension(KHRDracoMeshCompression).setRequired(true).setEncoderOptions({
  method:KHRDracoMeshCompression.EncoderMethod.EDGEBREAKER, encodeSpeed:4, decodeSpeed:7,
  quantizationBits:{POSITION:17, COLOR:8},
});
const bytes = await io.writeBinary(output);
const root = (await io.readBinary(bytes)).getRoot();
const primitives = root.listMeshes().flatMap(mesh => mesh.listPrimitives());
const triangles = primitives.reduce((sum, p) => sum + p.getIndices().getCount()/3, 0);
const codes = new Set(root.listNodes().map(node => node.getExtras().buildingCode));
if (catalogue.buildings.some(b => b.bounds && !codes.has(b.code))) throw Error('Lost a campus building');
if (bytes.length > 2500000 || primitives.length > 300 || triangles > 500000)
  throw Error('Navigation layer exceeded the interactive budget');
console.log({triangles, draws:primitives.length, bytes:bytes.length, sha256:hash(bytes)});
await writeFile('web/src/campus-low-bandwidth.glb', bytes);
