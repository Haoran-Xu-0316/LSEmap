/** Fail a build before shipping missing content or oversized Cloudflare assets. */
import { readdir, stat, readFile } from "node:fs/promises";
import { resolve, relative, join, sep } from "node:path";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { brotliDecompressSync, gunzipSync } from "node:zlib";
import sharp from "sharp";
import draco3d from "draco3dgltf";
import { decodeDistrict } from "../src/district-data.js";
import { runtimeCatalogue } from "./runtime-catalogue.mjs";
import { galleryImagesForRelease, galleryPreviewPath, previewWidths } from "../src/gallery-images.js";
import { compressedDetailUrl } from "../src/model-loading.js";
import { verifyApprovedImageMaps } from "./approved_image_maps.mjs";
import { verifyNavigation } from "./navigation-transport.mjs";
import { campusFrame, roofPosition } from "../src/camera-framing.js";

const output = resolve("dist");
const files = [];
async function walk(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) await walk(path);
    else files.push(path);
  }
}
await walk(output);
const viewerEntry = files.find(file => /[/\\]assets[/\\]viewer-[\w-]+\.js$/.test(file));
assert(viewerEntry && !/\.\/index-[\w-]+\.js/.test(await readFile(viewerEntry, "utf8")),
  "Standalone viewer must not import the UI entry");
// A Three upgrade must not reintroduce copies or leave a stale Wasm wrapper.
assert(!files.some(file => file.startsWith(join(output, "assets", "draco_"))),
  "Unexpected bundled Draco decoder");
for (const name of ["draco_decoder.wasm", "draco_wasm_wrapper.js"]) {
  const original = new URL(import.meta.resolve("three/addons/libs/draco/gltf/" + name));
  assert((await readFile(join(output, "draco", name))).equals(await readFile(original)),
    "Self-hosted decoder differs from Three.js " + name);
}
const overview = files.find(file => /campus-low-bandwidth-[\w-]+\.glb$/.test(file));
assert(overview, 'Missing low-bandwidth overview');
const rawOverview = await readFile(overview);
const packedFile = files.find(file => /campus-low-bandwidth-delta-[a-f0-9]{16}\.glb\.gz$/.test(file));
const packedOverview = await readFile(packedFile);
assert(packedOverview.length < rawOverview.length * .65, 'Overview transport exceeds transfer budget');
const overviewTransport = await verifyNavigation(rawOverview, packedOverview);
assert.equal(packedFile, join(output, overviewTransport.url));
const brotliOverview = await readFile(packedFile.slice(0, -2) + 'br');
assert(brotliOverview.length < packedOverview.length, 'Brotli must reduce the overview transfer');
assert(brotliDecompressSync(brotliOverview, {maxOutputLength:overviewTransport.bytes})
  .equals(gunzipSync(packedOverview)), 'Overview transports decode to different bytes');
const district = await readFile(join(output, 'environment/london-district.json'));
const districtFile = files.find(file => /\/district-[a-f0-9]{16}\.bin\.gz$/.test(file));
const districtPack = await readFile(districtFile);
assert(districtPack.length < district.length * .25, 'District transfer exceeds budget');
const streets = gunzipSync(districtPack, {maxOutputLength:district.length});
const districtId = createHash('sha256').update(streets).digest('hex').slice(0, 16);
assert.equal(districtFile, join(output, `assets/district-${districtId}.bin.gz`));
assert.deepEqual(decodeDistrict(streets), JSON.parse(district), 'District transport changed the survey');
const daylight = await readFile(join(output, 'environment/daylight-1k.hdr'));
const daylightId = createHash('sha256').update(daylight).digest('hex').slice(0, 16);
const daylightPack = await readFile(join(output, `assets/daylight-${daylightId}.hdr.delta.gz`));
assert(daylightPack.length < daylight.length * .65, 'Daylight transfer exceeds budget');
const unpacked = gunzipSync(daylightPack, {maxOutputLength: daylight.length});
for (let i = 1; i < unpacked.length; i++) unpacked[i] += unpacked[i - 1];
assert(unpacked.equals(daylight), 'Daylight transport changed the HDR');
for (const file of files) {
  assert(
    relative(output, file) === 'models/campus.glb' || (await stat(file)).size < 25 * 1024 * 1024,
    `${relative(output, file)} exceeds Cloudflare's per-asset limit`,
  );
  assert(
    !/\.(blend\d?|pdf|py)$/.test(file),
    `Research-only file in output: ${file}`,
  );
}
const transport = JSON.parse(await readFile(join(output, 'models/campus-parts.json'), 'utf8'));
async function verifyBrotli(descriptor, original, gzipBytes) {
  const compressed = await readFile(join(output,descriptor.path));
  assert.equal(descriptor.encoding,'br');
  assert.equal(compressed.length,descriptor.bytes);
  assert.equal(createHash('sha256').update(compressed).digest('hex'),descriptor.sha256);
  assert(compressed.length < gzipBytes && compressed.length < 25 * 1024 * 1024);
  assert(brotliDecompressSync(compressed).equals(original),'Brotli transport changed model bytes');
}
async function verifyCampusTransport(descriptor, original) {
  assert(descriptor.parts.length > 0 && descriptor.parts.length <= 4);
  const chunks = [];
  for (const part of descriptor.parts) {
    const bytes = await readFile(join(output, part.path));
    assert.equal(bytes.length, part.bytes);
    assert.equal(createHash('sha256').update(bytes).digest('hex'), part.sha256);
    assert(bytes.length < 25 * 1024 * 1024);
    const compressed = await readFile(join(output, part.compressed.path));
    assert.equal(part.compressed.encoding, 'gzip');
    assert.equal(compressed.length, part.compressed.bytes);
    assert.equal(createHash('sha256').update(compressed).digest('hex'), part.compressed.sha256);
    assert(compressed.length < 25 * 1024 * 1024);
    assert(gunzipSync(compressed).equals(bytes), 'Compressed campus segment changed model bytes');
    if (part.brotli) await verifyBrotli(part.brotli,bytes,part.compressed.bytes);
    chunks.push(bytes);
  }
  assert.equal(descriptor.transferBytes, descriptor.parts.reduce((sum,part)=>sum+part.compressed.bytes,0));
  assert.equal(descriptor.brotliTransferBytes, descriptor.parts.reduce((sum,part)=>sum+(part.brotli ?? part.compressed).bytes,0));
  assert(descriptor.transferBytes < descriptor.bytes);
  const assembled = Buffer.concat(chunks);
  assert.equal(assembled.length, descriptor.bytes);
  assert.equal(createHash('sha256').update(assembled).digest('hex'), descriptor.sha256);
  assert(assembled.equals(original));
}
await verifyCampusTransport(transport,await readFile(join(output, 'models/campus.glb')));
const mobile = JSON.parse(await readFile(join(output,'models/mobile-campus.json'),'utf8'));
const navigation = JSON.parse(rawOverview.subarray(20, 20 + rawOverview.readUInt32LE(12)));
assert.equal(navigation.scenes[0].extras.sourceCampusSha256, transport.sha256);
assert.equal(navigation.scenes[0].extras.sourceModelSha256, transport.sourceModelSha256);
assert.deepEqual(navigation.nodes.map(n => n.extras.buildingCode).sort(), mobile.buildingCodes);
assert(packedOverview.length < 2 * 1024 * 1024);
assert.equal(mobile.sourceModelSha256,transport.sourceModelSha256);
await verifyCampusTransport(mobile,await readFile(join(output,mobile.url)));
const release = JSON.parse(await readFile(join(output, 'release.json'), 'utf8'));
const html = await readFile(join(output, 'index.html'), 'utf8');
assert.doesNotMatch(html, /<link\b[^>]*\brel="stylesheet"/i, 'An external stylesheet blocks the first frame');
assert.equal(html.match(/<meta name="lse-gallery-renderer" content="([a-f0-9]{64})"/)?.[1], release.rendererSha256,
  'Startup image keys must identify the current renderer');
const shell = html.match(/<style data-href="(\/assets\/index-[\w-]+\.css)">([\s\S]+?)<\/style>/);
assert(shell && release.assets[shell[1]], 'Missing bundled map styles');
assert.equal(shell[2], await readFile(join(output, shell[1]), 'utf8'), 'Embedded map styles differ from Vite output');
assert.equal(html.match(/<meta name="lse-campus-revision" content="([a-f0-9]{64})"/)?.[1],
  release.sourceModelSha256, 'Startup HTML refers to a different campus release');
assert.equal(html.match(/<meta name="lse-model-assets" content="([a-f0-9]{64})"/)?.[1], release.modelAssetsSha256,
  'Startup images must identify the current model export');
const inlineTransport = html.match(/<script id="campus-transport" type="application\/json">([^<]*)<\/script>/)?.[1];
assert(inlineTransport, 'Startup HTML is missing the verified transport descriptors');
assert(html.includes(`'/models/campus.glb?overview=${overviewTransport.sha256.slice(0,16)}'`),
  'HTTPS preload refers to a different overview');
assert.deepEqual(JSON.parse(inlineTransport), {desktop:transport,mobile,navigation:overviewTransport},
  'Startup transport differs from the verified release files');
// A CORS preload cannot satisfy WebKit's same-origin catalogue fetch.
const catalogueLinks = html.match(/<link\b[^>]*href="\/runtime\/models\/catalogue\.json"[^>]*>/g) ?? [];
assert.equal(catalogueLinks.length, 1, 'Expected one catalogue preload');
assert.match(catalogueLinks[0], /\brel="preload"/);
assert.match(catalogueLinks[0], /\bas="fetch"/);
assert.doesNotMatch(catalogueLinks[0], /\bcrossorigin\b/i);
assert.equal(transport.sourceModelSha256, release.sourceModelSha256);
assert(!release.assets['/models/campus.glb']);
const {covers, coverLabels} = JSON.parse(await readFile(join(output, 'gallery-manifest.json'), 'utf8'));
const catalogue = JSON.parse(await readFile(join(output, 'models/catalogue.json'), 'utf8'));
const labelledCodes = catalogue.buildings.filter(b => b.bounds && (b.status === 'detailed' || b.code === 'CON'))
  .map(b => b.code).sort();
for (const layout of ['wide', 'portrait']) {
  const path = Object.keys(release.assets).find(name => name.startsWith('/assets/campus-' + layout + '-') && name.endsWith('.webp'));
  assert(path && html.includes(path), 'Missing startup cover: ' + layout);
  assert.equal(release.assets[path].sha256, covers[layout], 'Cover differs from the latest gallery');
  assert(release.assets[path].bytes <= 60000, 'Oversized startup cover: ' + layout);
  const {width, height} = await sharp(join(output, path)).metadata();
  const anchors = coverLabels[layout];
  const frame = campusFrame(catalogue.buildings, width, height);
  assert.deepEqual(Object.keys(anchors).sort(), labelledCodes, 'Incorrect cover buildings: ' + layout);
  for (const [code, [x, y]] of Object.entries(anchors)) {
    assert(Number.isInteger(x) && x > 0 && x < width && Number.isInteger(y) && y > 0 && y < height,
      'Invalid cover coordinates: ' + layout + ' ' + code);
    const building = catalogue.buildings.find(b => b.code === code);
    assert.deepEqual(frame.project(roofPosition(building.bounds)).map(Math.round), [x, y],
      'First-frame projection differs from the rendered cover: ' + layout + ' ' + code);
  }
  assert(layout === 'portrait' ? height >= 2 * width : width >= 2 * height, 'Incorrect cover composition: ' + layout);
}
const declaredFiles = new Set([
  '/release.json', '/.assetsignore', '/models/campus.glb', ...Object.keys(release.assets),
]);
const unlistedFiles = files.map(file => '/' + relative(output, file).split(sep).join('/'))
  .filter(path => !declaredFiles.has(path));
assert(!unlistedFiles.length, `Files outside the release manifest: ${unlistedFiles.sort().slice(0, 8).join(', ')}`);
for (const asset of Object.values(release.assets)) assert(asset.bytes < 25 * 1024 * 1024);
for (const [path, data] of [
  ["runtime/models/catalogue.json", runtimeCatalogue(catalogue)],
  ["runtime/release.json", {entryScript: release.entryScript,
    sourceModelSha256: release.sourceModelSha256, modelAssetsSha256: release.modelAssetsSha256}],
]) {
  const bytes = await readFile(join(output, path));
  assert.equal(bytes.toString("utf8"), JSON.stringify(data), path);
  assert.deepEqual(release.assets["/" + path],
    {bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex")}, path);
}
const authoring = JSON.parse(await readFile("web/tools/building-metadata.json", "utf8"));
const authoredBuildings = new Map(authoring.buildings.map(building => [building.code, building]));
assert.equal(authoredBuildings.size, authoring.buildings.length, 'Duplicate authored building identity');
const requiredCodes = new Set(authoring.requiredBuildingCodes);
assert(requiredCodes.size > 0 && requiredCodes.size === authoring.requiredBuildingCodes.length,
  'Invalid required campus register');
for (const code of requiredCodes) assert(authoredBuildings.has(code), `Missing campus record: ${code}`);
assert.deepEqual(catalogue.buildings.map(building => building.code), [...authoredBuildings.keys()],
  'Exported building identities differ from authoring');
assert.equal(catalogue.version, String(authoring.sourceVersion));
for (const building of catalogue.buildings) {
  if (["COL", "CON"].includes(building.code)) {
    const direction = building.exteriorDirection;
    assert(direction && Math.hypot(...direction) > 0.99);
    assert(Math.hypot(direction[0], direction[2]) > 0.25,
      `${building.code} must open toward its street facade`);
  }
  if (building.interior)
    await stat(
      join(output, `models/${building.code.toLowerCase()}-interior.glb`),
    );
  if (building.bounds)
    assert(
      [...building.bounds.min, ...building.bounds.max].every(Number.isFinite),
    );
}
const galleryImages = galleryImagesForRelease(catalogue.buildings);
for (const [name, variants] of galleryImages) {
  const original = `/images/${name}.webp`;
  const source = await sharp(join(output, original)).metadata();
  for (const variant of variants) {
    const path = galleryPreviewPath(name, variant);
    const bytes = await readFile(join(output, path));
    const preview = await sharp(bytes).metadata();
    assert.equal(preview.format, "webp", path);
    assert.equal(preview.width, Math.min(source.width, previewWidths[variant]), path);
    assert(Math.abs(preview.height - preview.width * source.height / source.width) <= 1, path);
    assert(bytes.length < release.assets[original].bytes, `Preview is larger than its original: ${path}`);
    assert.deepEqual(release.assets[path], {
      bytes: bytes.length, sha256: createHash('sha256').update(bytes).digest('hex'),
    }, path);
  }
}
const detailAssets = catalogue.buildings.flatMap((building) =>
  [building.detailedExterior, building.detailedInterior, ...(building.interiorSpaces || []).map(space => space.detailedInterior)].filter(Boolean));
// Room studies can be promoted to separately selectable spaces when a real
// public assembly becomes available. Validate each authored identity instead
// of fixing the number of default room samples to a historical release.
assert.equal(new Set(authoring.spaces.map(space => space.id)).size, authoring.spaces.length,
  'Duplicate authored space identity');
for (const space of authoring.spaces) assert(authoredBuildings.has(space.code), `Unregistered room owner: ${space.code}`);
for (const building of catalogue.buildings) {
  const authored = authoredBuildings.get(building.code);
  assert.equal(building.status, authored.status, `${building.code} status drifted from authoring`);
  assert.equal(Boolean(building.detailedExterior), Boolean(authored.exportExterior),
    `${building.code} exterior export drifted from its authoring record`);
  assert.equal(Boolean(building.interior), Boolean(authored.interior),
    `${building.code} interior availability drifted from its authoring record`);
  assert.equal(Boolean(building.detailedInterior), Boolean(authored.interior),
    `${building.code} interior export drifted from its authoring record`);
  assert.deepEqual(building.interiorStudy ?? null, authored.interiorStudy ?? null,
    `${building.code} default interior identity drifted from its authoring record`);
  assert.deepEqual(building.interiorDaylight, authored.interiorDaylight, `${building.code} daylight direction drifted`);
  const expectedSpaces = authoring.spaces.filter(space => space.code === building.code);
  const exportedSpaces = building.interiorSpaces || [];
  assert.deepEqual(exportedSpaces.map(space => space.id), expectedSpaces.map(space => space.id),
    `${building.code} named room identities differ from authoring`);
  for (const [index, space] of exportedSpaces.entries()) {
    const source = expectedSpaces[index];
    for (const field of ['label', 'scope', 'interiorStudy', 'interiorView', 'gallery', 'interiorDaylight'])
      assert.deepEqual(space[field], source[field], `${building.code}:${space.id} ${field} drifted from authoring`);
    assert(space.detailedInterior, `${building.code}:${space.id} room export missing`);
  }
  const levels = building.interiorSections || [];
  assert.deepEqual(levels, authored.interiorSections || [], `${building.code} public level views drifted from authoring`);
  assert.equal(new Set(levels.map(level => level.id)).size, levels.length,
    `${building.code} has duplicate public level identities`);
  for (const level of levels) {
    assert(Number.isFinite(level.minHeight) && Number.isFinite(level.maxHeight)
      && level.maxHeight > level.minHeight, `${building.code}:${level.id} has invalid clipping heights`);
    if (!level.view) continue;
    const {position, target, fov} = level.view;
    assert([position, target].every(point => Array.isArray(point) && point.length === 3
      && point.every(Number.isFinite)), `${building.code}:${level.id} has an invalid camera`);
    assert(Number.isFinite(fov) && fov > 0 && fov < 180
      && Math.hypot(...position.map((value, index) => value - target[index])) > 0.01,
      `${building.code}:${level.id} has a degenerate public viewpoint`);
  }
}
for (const asset of detailAssets) {
  const buffer = await readFile(join(output, asset.url));
  assert.equal(buffer.length, asset.bytes);
  assert.equal(createHash("sha256").update(buffer).digest("hex"), asset.sha256);
  assert(asset.triangles > 0);
  const gzipUrl = compressedDetailUrl(asset);
  if (gzipUrl) {
    const compressed = await readFile(join(output, gzipUrl));
    assert(release.assets[gzipUrl], `Missing compressed detail in release manifest: ${gzipUrl}`);
    assert(compressed.length < buffer.length, `Detail transport is not smaller: ${gzipUrl}`);
    assert(gunzipSync(compressed).equals(buffer), `Detail transport changed asset bytes: ${gzipUrl}`);
  }
}

assert.equal(mobile.sourceModelSha256,catalogue.sourceModelSha256);
assert.equal(mobile.sourceCampusSha256,transport.sha256);
assert(mobile.decodedBytes<=96*1024*1024);
const mobileBytes=await readFile(join(output,mobile.url));
assert.equal(mobileBytes.length,mobile.bytes);
assert.equal(createHash('sha256').update(mobileBytes).digest('hex'),mobile.sha256);

function embeddedView(bytes, model, index) {
  const view = model.bufferViews[index];
  assert(view?.buffer === 0 && view.byteLength > 0 && !model.buffers[0].uri, 'Missing embedded globe data');
  const start = 28 + bytes.readUInt32LE(12) + (view.byteOffset ?? 0);
  const data = bytes.subarray(start, start + view.byteLength);
  assert.equal(data.length, view.byteLength, 'Truncated globe data');
  return data;
}

// Decode just the two landmark primitives. Draco may reorder vertices, but
// each normal and its UV must survive together, including both seam vertices.
function landmarkGeometry(draco, model, bytes, primitive) {
  const compressed = primitive.extensions.KHR_draco_mesh_compression;
  const data = embeddedView(bytes, model, compressed.bufferView);
  const decoder = new draco.Decoder(), mesh = new draco.Mesh(), values = new draco.DracoFloat32Array();
  try {
    assert(decoder.DecodeArrayToMesh(data, data.length, mesh).ok(), 'Invalid globe geometry');
    const count = mesh.num_points(), faces = mesh.num_faces();
    assert(count > 0 && faces > 0);
    assert.equal(model.accessors[primitive.indices].count, 3 * faces);
    const pairs = Array.from({length:count}, () => []);
    for (const [key, size, type] of [['POSITION',3,draco.POSITION], ['NORMAL',3,draco.NORMAL], ['TEXCOORD_0',2,draco.TEX_COORD]]) {
      const accessor = model.accessors[primitive.attributes[key]];
      assert.equal(accessor?.type, 'VEC' + size, key);
      assert.equal(accessor.count, count, key);
      const id = compressed.attributes[key];
      assert(Number.isInteger(id), 'Missing Draco attribute: ' + key);
      const attribute = decoder.GetAttributeByUniqueId(mesh, id);
      assert(attribute.ptr && attribute.attribute_type() === type && attribute.num_components() === size, key);
      if (key === 'POSITION') continue;
      assert(decoder.GetAttributeFloatForAllPoints(mesh, attribute, values), key);
      for (let i = 0; i < count; i++)
        for (let c = 0; c < size; c++) pairs[i].push(values.GetValue(i * size + c));
    }
    const coordinates = pairs.map(pair => pair.join(',')).sort().join('\n');
    return {count, faces, mapping:createHash('sha256').update(coordinates).digest('hex')};
  } finally {
    draco.destroy(values); draco.destroy(mesh); draco.destroy(decoder);
  }
}

function textureBindings(object, path) {
  return Object.entries(object).flatMap(([key, value]) => {
    if (!value || typeof value !== 'object') return [];
    const field = path + '.' + key;
    return key.endsWith('Texture') ? [field] : textureBindings(value, field);
  });
}

async function verifyGlobeAssets(campus, campusBytes) {
  const approved = catalogue.generatedTextures.find(record => record.kind === 'cartography');
  assert(approved, 'Missing approved campus cartography');
  const draco = await draco3d.createDecoderModule();
  function landmark(model, pattern) {
    const site = model.nodes.find(node => node.extras?.buildingCode === 'SITE');
    const parts = model.meshes[site.mesh].primitives.filter(p => pattern.test(model.materials[p.material].name));
    assert.equal(parts.length, 1, 'Expected one SITE primitive for ' + pattern);
    return parts[0];
  }
  const globe = /_globe_cartography_/;
  for (const pattern of [globe, /_globe_paving_inlay$/]) {
    const source = landmark(campus, pattern), preview = landmark(navigation, pattern);
    const name = campus.materials[source.material].name;
    assert.equal(navigation.materials[preview.material].name, name);
    assert.deepEqual(Object.keys(preview.attributes).sort(), Object.keys(source.attributes).sort(), name);
    assert.deepEqual(landmarkGeometry(draco, navigation, rawOverview, preview),
      landmarkGeometry(draco, campus, campusBytes, source), 'Navigation geometry drifted: ' + name);
  }

  const material = landmark(navigation, globe).material;
  const base = navigation.materials[material].pbrMetallicRoughness;
  assert.deepEqual(base.baseColorFactor ?? [1,1,1,1], [1,1,1,1], 'Tinted navigation globe');
  assert.equal(navigation.meshes.flatMap(mesh => mesh.primitives).filter(p => p.material === material).length, 1);
  assert.deepEqual(textureBindings(navigation.materials, 'materials'),
    [`materials.${material}.pbrMetallicRoughness.baseColorTexture`], 'Unexpected navigation texture binding');
  assert.equal(base.baseColorTexture.index, 0);
  assert.equal(base.baseColorTexture.texCoord ?? 0, 0);
  assert(!base.baseColorTexture.extensions, 'Unexpected globe texture transform');
  assert.equal(navigation.textures.length, 1);
  assert.equal(navigation.textures[0].source, 0);
  assert.equal(navigation.images.length, 1);
  const preview = navigation.images[0];
  assert(preview.uri === undefined && preview.mimeType === 'image/png' && preview.name === approved.name + '-512',
    'Unexpected navigation globe image');
  const thumbnail = embeddedView(rawOverview, navigation, preview.bufferView);
  const {format, width, height} = await sharp(thumbnail).metadata();
  assert.deepEqual([format, width, height], ['png', 512, 256], 'Invalid navigation globe preview');

  const source = campus.materials[landmark(campus, globe).material].pbrMetallicRoughness.baseColorTexture;
  const image = campus.images[campus.textures[source.index].source];
  assert.equal(image.name, approved.name);
  const original = embeddedView(campusBytes, campus, image.bufferView);
  const path = '/assets/globe-' + approved.sha256.slice(0, 16) + '.png';
  const published = await readFile(join(output, path));
  assert(published.equals(original), 'Published globe differs from the campus map');
  assert.equal(published.length, approved.bytes);
  assert.equal(createHash('sha256').update(published).digest('hex'), approved.sha256);
  assert.deepEqual(release.assets[path], {bytes:approved.bytes, sha256:approved.sha256}, path);
  const expected = await sharp(original).resize({width:512})
    .png({palette:true, colours:256, dither:0, compressionLevel:9}).toBuffer();
  assert(thumbnail.equals(expected), 'Navigation preview differs from the approved globe map');
}

for (const filename of [
  mobile.url.replace('/models/',''),
  ...detailAssets.map((asset) => asset.url.replace("/models/", "")),
  "campus.glb",
  ...catalogue.buildings
    .filter((b) => b.interior)
    .map((b) => `${b.code.toLowerCase()}-interior.glb`),
]) {
  const buffer = await readFile(join(output, "models", filename));
  assert.equal(buffer.toString("ascii", 0, 4), "glTF");
  const jsonLength = buffer.readUInt32LE(12);
  const document = JSON.parse(buffer.toString("utf8", 20, 20 + jsonLength));
  assert.equal(
    document.scenes.length,
    1,
    `${filename} unexpectedly contains research scenes`,
  );
  assert(document.extensionsUsed.includes("KHR_draco_mesh_compression"));
  // Explicit native-map hashes apply to overview and selected models alike.
  // Reference photographs remain forbidden unless separately authored/approved.
  verifyApprovedImageMaps(buffer, document, catalogue.generatedTextures, filename);
  if (filename === 'campus.glb') await verifyGlobeAssets(document, buffer);
  if (filename.startsWith("details/")) {
    for (const mesh of document.meshes) {
      for (const primitive of mesh.primitives) {
        const surface = document.materials[primitive.material]?.extras?.surfaceDetail;
        if (surface?.kind !== "brick") continue;
        assert("TEXCOORD_0" in primitive.attributes, `${filename} has no brick coordinates`);
        assert(!("TEXCOORD_1" in primitive.attributes), `${filename} has mismatched facade UV layers`);
      }
    }
  }
  if (filename === "campus.glb" || filename === mobile.url.replace("/models/", "")) {
    const codes = document.nodes.map(node => node.extras?.buildingCode).filter(Boolean);
    assert.equal(new Set(codes).size, codes.length, `Duplicate building model: ${filename}`);
    for (const building of catalogue.buildings.filter((b) => b.bounds))
      assert(codes.includes(building.code), `Missing model: ${building.code}`);
  }
}
console.log(
  `Checked ${files.length} deployable files, ${catalogue.buildings.length} building records and every model/gallery reference.`,
);
