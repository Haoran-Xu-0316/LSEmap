/** Build a small, pickable navigation layer from the same approved campus.
 * Never average wall and roof normals across edges. The viewer derives flat
 * normals from the original face winding and uses linear vertex colours.
 */
import {isPlaneBark} from '../src/foliage-materials.js';
import {Document, NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS, KHRDracoMeshCompression} from '@gltf-transform/extensions';
import {weldPrimitive} from '@gltf-transform/functions';
import {MeshoptSimplifier} from 'meshoptimizer';
import draco3d from 'draco3dgltf';
import sharp from 'sharp';
import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {MeshStandardMaterial} from 'three';
import {refineMaterialFinish, isGlazingMaterial, outdoorSurfaceKind} from '../src/surface-materials.js';
import {contextFrontageRole} from '../src/district-context.js';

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
const globe = 'WEB_SITE_NEXT_SITE_NEXT_globe_cartography_India_green';
const inlay = 'WEB_SITE_V48_globe_paving_inlay';
const courtWire = 'WEB_COURT248_estimated_coated_wire_grid';
const courtPosts = 'WEB_COURT248_estimated_coated_posts';
// Two distinct surfaces meet at the ring. Sheffield Street's Yorkstone
// sits only 3mm above its dark grout, so both curved boundaries must survive.
const pavingDisc = /^WEB_SITE_V47_(?:grout|slab_[0-4])$/;
const pavingCourses = /^WEB_SITE_V47_(?:slab_[0-4]|edge_[12])\.001$/;
const footway = /^WEB_SITE213_SITE_V47_slab_(?:footway|concrete|flush_edge)_courses$/;
const streetGrout = 'WEB_SITE211_SITE_V47_grout_Sheffield_Street';
const streetStones = /^WEB_SITE211_SITE_V47_yorkstone_Sheffield_Street_[0-4]$/;
const sphere = input.getRoot().listNodes().find(node => node.getExtras().buildingCode === 'SITE')
  .getMesh().listPrimitives().find(p => p.getMaterial().getName() === globe).getAttribute('POSITION');
const min = sphere.getMin([]), max = sphere.getMax([]);
const centreX = (min[0] + max[0]) / 2, centreZ = (min[2] + max[2]) / 2;
const landmarks = new Map();
function hash(bytes) { return createHash('sha256').update(bytes).digest('hex'); }
const linearByte = x => Math.round(255 * Math.max(0, Math.min(1, x)));

async function attachGlobePreview(original, material) {
  const image = original.getBaseColorTexture().getImage();
  const approved = catalogue.generatedTextures.find(record =>
    record.kind === 'cartography' && record.sha256 === hash(image) && record.bytes === image.length);
  if (!approved) throw Error('Unverified globe cartography');
  const preview = await sharp(image).resize({width:512})
    .png({palette:true, colours:256, dither:0, compressionLevel:9}).toBuffer();
  material.setBaseColorTexture(output.createTexture(approved.name + '-512')
    .setMimeType('image/png').setImage(preview));
  const sampler = original.getBaseColorTextureInfo();
  material.getBaseColorTextureInfo().setTexCoord(0)
    .setMagFilter(sampler.getMagFilter()).setMinFilter(sampler.getMinFilter());
}

// Keep both the globe's UV seam and the metre coordinates of each fence
// panel. Only copy geometry so the original 4K map stays in the full campus.
function copyLandmark(primitive, material) {
  const copy = accessor => output.createAccessor().setBuffer(buffer)
    .setType(accessor.getType()).setArray(accessor.getArray());
  const result = output.createPrimitive().setMaterial(material).setIndices(copy(primitive.getIndices()));
  for (const key of ['POSITION','NORMAL','TEXCOORD_0'])
    result.setAttribute(key, copy(primitive.getAttribute(key)));
  return result;
}

function surface(primitive, code) {
  const original = primitive.getMaterial();
  const name = original.getName();
  const publicSpace = code === 'SITE' || code === 'LANDSCAPE';
  if (publicSpace && materials.has(name)) return {role:name};
  const material = new MeshStandardMaterial();
  material.name = name;
  material.userData = original.getExtras();
  material.color.fromArray(original.getBaseColorFactor());
  material.roughness = original.getRoughnessFactor();
  material.metalness = original.getMetallicFactor();
  material.transparent = original.getAlphaMode() === 'BLEND';
  material.opacity = original.getBaseColorFactor()[3];
  if (publicSpace) {
    // The navigation layer skips the detailed shaders. Bake their shared
    // base palette so roads and lawns do not change colour during a drag.
    if (['asphalt','paving-grid','grass','gravel'].includes(outdoorSurfaceKind(name)))
      refineMaterialFinish(material);
    materials.set(name, output.createMaterial(name)
      .setBaseColorFactor([...material.color.toArray(), 1])
      .setDoubleSided(true).setMetallicFactor(0).setRoughnessFactor(material.roughness));
    return {role:name};
  }
  refineMaterialFinish(material, null, {code});
  const glass = isGlazingMaterial(material);
  if (glass && material.transparent) material.color.lerp({r:.09,g:.13,b:.17}, .52);
  const emission = material.emissive.toArray();
  const rgb = material.color.toArray().map((v,i) => linearByte(v + emission[i] * .68));
  const frontage = code === 'CONTEXT' && contextFrontageRole(name);
  if (frontage) return {rgb, role:frontage};
  return {rgb, role:glass ? 'Windows' : 'Masonry'};
}

// Grout separates the paving into independent stones. Keep complete stones
// touching the 10m approach so no cut runs through a slab or its curved edge.
function retainGlobePaving(points, original, simplified) {
  const keep = new Uint8Array(points.length / 3);
  for (let i = 0; i < keep.length; i++) {
    const dx = points[3*i] - centreX, dz = points[3*i+2] - centreZ;
    keep[i] = dx*dx + dz*dz <= 10*10;
  }
  for (let changed = true; changed;) {
    changed = false;
    for (let i = 0; i < original.length; i += 3) {
      const a = original[i], b = original[i+1], c = original[i+2];
      if (keep[a] === keep[b] && keep[b] === keep[c]) continue;
      keep[a] = keep[b] = keep[c] = 1;
      changed = true;
    }
  }
  return [...simplified.filter(i => !keep[i]), ...original.filter(i => keep[i])];
}

function append(batch, p, rgb, code) {
  for (const key of p.listSemantics()) if (key !== 'POSITION') p.setAttribute(key, null);
  weldPrimitive(p);
  const points = p.getAttribute('POSITION').getArray();
  let faces = new Uint32Array(p.getIndices().getArray());
  const scale = MeshoptSimplifier.getScale(points, 3);
  // Bound simplification in world metres. Keep the tighter spacing of CBG's fins.
  const name = p.getMaterial().getName();
  // The sparse lawn and gravel polygons already encode path openings.
  // Collapsing their edges exposes the pale ground beneath the park.
  // The original street and park trunks are slender. The landscape
  // tolerance can remove a whole trunk or a pavilion support at once.
  const timber = (code === 'LANDSCAPE' || code === 'SITE') &&
    (/Oak public interior$/.test(name) || name === 'WEB_PARK233_estimated_timber' || isPlaneBark(name));
  // Retain the sign, risers and metal strips through the first model swap.
  // The simplifier's 75 mm tolerance would erase the 24 mm landing ribs.
  const clare = code === 'OLD' && /^WEB_OLD37[45]_Clare_/.test(name);
  const entrance = clare && /OLD375_Clare_|enamel|granite|stone_joint|pale_paving|stainless_steel/.test(name);
  const fields = code === 'CKK' && /^WEB_CKK(?:376_Fields_|377_Portico_|291_name_dark_lettering$)/.test(name);
  // The yellow returns and hanging sign are thinner than the street
  // tolerance. Preserve their outlines, with the same vertex-colour batches.
  const lane = (code === 'CONTEXT' && name.includes('_WhiteHorse_')) ||
    (code === 'SITE' && name.includes('_ClementsLane_'));
  const streetSigns = (code === 'SITE' || code === 'PEA') && name.includes('_GlobeCourt_') ||
    code === 'LRB' && name.includes('_WatkinsLibrary_');
  const preserve = entrance || fields || lane || streetSigns || timber || code === 'CONTEXT' && contextFrontageRole(name) ||
    code === 'SITE' && (pavingDisc.test(name) || name === streetGrout) ||
    code === 'LANDSCAPE' && (name === courtPosts || ['grass','gravel'].includes(outdoorSurfaceKind(name)));
  if (faces.length > 72 && scale > 0 && !preserve) {
    // Body and border are separate batches. Keep both within half the
    // 14 cm flush border width so the paths survive a wide moving view.
    let metres = clare ? .075 : (tolerance[code] ?? .20);
    // The folded figures above the Old Building doors are only a few
    // decimetres wide. Preserve each outline in the first interactive view.
    if (code === 'OLD' && p.getMaterial().getExtras().wireMesh) metres = .04;
    // Keep the shallow returns around SAW's windows behind the Globe.
    if (code === 'SAW' && name === 'WEB_D2_brick_palette26_SAW') metres = .02;
    if (code === 'SITE' && footway.test(name)) metres = .07;
    if (code === 'LANDSCAPE' && /foliage/i.test(name)) metres = .52;
    const [simple] = MeshoptSimplifier.simplify(faces, points, 3, 0,
      Math.min(metres / scale, .1), ['Permissive','Prune']);
    faces = code === 'SITE' && (pavingCourses.test(name) || streetStones.test(name))
      ? retainGlobePaving(points, faces, simple) : simple;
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
    if ((code === 'SITE' && (role === globe || role === inlay)) ||
        (code === 'LANDSCAPE' && role === courtWire)) {
      if (landmarks.has(role)) throw Error('Duplicate landmark: ' + role);
      landmarks.set(role, p);
      const material = materials.get(role);
      if (role === globe) await attachGlobePreview(p.getMaterial(), material);
      if (role === courtWire) {
        const original = p.getMaterial();
        if (!original.getExtras().wireMesh) throw Error('Missing court wire dimensions');
        material.setExtras(original.getExtras()).setAlphaMode(original.getAlphaMode())
          .setBaseColorFactor(original.getBaseColorFactor());
      }
      batches.set(role, {landmark:copyLandmark(p, material)});
      continue;
    }
    if (!batches.has(role)) batches.set(role, {xyz:[], colors:[], indices:[]});
    append(batches.get(role), p, rgb, code);
  }
  for (const [role, b] of batches) {
    if (b.landmark) { mesh.addPrimitive(b.landmark); continue; }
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
  quantizationBits:{POSITION:17, COLOR:8, NORMAL:10, TEX_COORD:12},
});
const bytes = await io.writeBinary(output);
const root = (await io.readBinary(bytes)).getRoot();
const primitives = root.listMeshes().flatMap(mesh => mesh.listPrimitives());
for (const role of [globe, inlay, courtWire]) {
  const original = landmarks.get(role);
  const saved = primitives.find(p => p.getMaterial().getName() === role);
  if (!original || !saved || saved.getIndices().getCount() !== original.getIndices().getCount() ||
      ['POSITION','NORMAL','TEXCOORD_0'].some(key =>
        saved.getAttribute(key)?.getCount() !== original.getAttribute(key).getCount()))
    throw Error('Lost landmark geometry: ' + role);
}
if (root.listTextures().length !== 1 ||
    root.listMaterials().find(m => m.getName() === globe).getBaseColorTexture() !== root.listTextures()[0])
  throw Error('Unexpected navigation textures');
const triangles = primitives.reduce((sum, p) => sum + p.getIndices().getCount()/3, 0);
const codes = new Set(root.listNodes().map(node => node.getExtras().buildingCode));
if (catalogue.buildings.some(b => b.bounds && !codes.has(b.code))) throw Error('Lost a campus building');
if (bytes.length > 2500000 || primitives.length > 300 || triangles > 500000)
  throw Error('Navigation layer exceeded the interactive budget');
console.log({triangles, draws:primitives.length, bytes:bytes.length, sha256:hash(bytes)});
await writeFile('web/src/campus-low-bandwidth.glb', bytes);
