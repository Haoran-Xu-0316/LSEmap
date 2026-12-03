/** Package only current runtime assets; archived local model variants stay untouched. */
import { mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import sharp from 'sharp';
import { compressCampusBrotli, compressCampusSegment } from './campus_transport.mjs';
import { galleryImagesForRelease, galleryPreviewPath, previewWidths } from '../src/gallery-images.js';
import { compressedDetailUrl } from '../src/model-loading.js';
import { galleryRendererSignature, galleryModelSignature } from './gallery_signature.mjs';
const root = 'dist';
const catalogue = JSON.parse(await readFile(join(root, 'models/catalogue.json'), 'utf8'));
const gallery = JSON.parse(await readFile(join(root, 'gallery-manifest.json'), 'utf8'));
if (gallery.sourceModelSha256 !== catalogue.sourceModelSha256) throw new Error('Gallery/model source mismatch');
const rendererSha256 = await galleryRendererSignature();
const modelAssetsSha256 = await galleryModelSignature(root);
if (gallery.modelAssetsSha256 !== modelAssetsSha256) throw new Error("Gallery models are stale. Run npm run gallery.");
if (gallery.renderer !== 'campus-viewer' || gallery.rendererSha256 !== rendererSha256)
  throw new Error('Gallery renderer is stale. Run npm run gallery before building.');
if (gallery.images.some(image => image.rendererSha256 !== rendererSha256 || image.renderer !== 'campus-viewer' || image.modelAssetsSha256 !== modelAssetsSha256 || image.sceneSamples !== 4))
  throw new Error('Mixed gallery renderers, versions or unsettled sampling');
const mobile = JSON.parse(await readFile(join(root,'models/mobile-campus.json'),'utf8'));
if(mobile.sourceModelSha256!==catalogue.sourceModelSha256||mobile.decodedBytes>96*1024*1024)
  throw Error('Mobile overview is stale or exceeds its budget');
const mobileBytes=await readFile(join(root,mobile.url));
if(mobileBytes.length!==mobile.bytes||createHash('sha256').update(mobileBytes).digest('hex')!==mobile.sha256)
  throw Error('Mobile overview integrity mismatch');
// Preserve every original GLB byte while reducing the mobile transfer.
const mobileCompressed = compressCampusSegment(mobileBytes);
mobile.transport = {url:mobile.url+'.gz',encoding:'gzip',bytes:mobileCompressed.length,
  sha256:createHash('sha256').update(mobileCompressed).digest('hex')};
await writeFile(join(root,mobile.transport.url),mobileCompressed);
const mobileBrotli = compressCampusBrotli(mobileBytes);
if (mobileBrotli.length < mobileCompressed.length) {
  mobile.brotli = {path:mobile.url+'.br',encoding:'br',bytes:mobileBrotli.length,
    sha256:createHash('sha256').update(mobileBrotli).digest('hex')};
  await writeFile(join(root,mobile.brotli.path),mobileBrotli);
}
await writeFile(join(root,'models/mobile-campus.json'),JSON.stringify(mobile,null,2)+'\n');
const models = new Set(['campus.glb', 'catalogue.json','mobile-campus.json',mobile.url.replace('/models/',''),mobile.transport.url.replace('/models/','')]);
if (mobile.brotli) models.add(mobile.brotli.path.replace('/models/',''));
const detailTransports = new Map();
for (const building of catalogue.buildings) {
  for (const detail of [building.detailedExterior, building.detailedInterior, ...(building.interiorSpaces || []).map(space => space.detailedInterior)].filter(Boolean)) {
    models.add(detail.url.replace('/models/', ''));
    const compressed = compressedDetailUrl(detail);
    if (compressed) detailTransports.set(compressed, detail.url);
  }
  if (building.interior) models.add(`${building.code.toLowerCase()}-interior.glb`);
}
for (const [compressed, original] of detailTransports) {
  const bytes = await readFile(join(root, original));
  await writeFile(join(root, compressed), compressCampusSegment(bytes));
  models.add(compressed.replace('/models/', ''));
}
for (const entry of await readdir(join(root, 'models/details'))) {
  if (!models.has(`details/${entry}`)) await rm(join(root, 'models/details', entry));
}
const images = galleryImagesForRelease(catalogue.buildings);
const previews = [];
await mkdir(join(root, 'images/previews'), {recursive:true});
// Use the same Lanczos implementation on the local and Cloudflare build hosts.
sharp.simd(false);
for (const [name, variants] of images) {
  const record = gallery.images.find(image => image.name === name);
  if (!record || record.sourceModelSha256 !== catalogue.sourceModelSha256) throw new Error(`Missing current render: ${name}`);
  const bytes = await readFile(join(root, `images/${name}.webp`));
  if (createHash('sha256').update(bytes).digest('hex') !== record.sha256) throw new Error(`Stale gallery render: ${name}`);
  for (const variant of variants) {
    const path = galleryPreviewPath(name, variant).slice(1);
    const thumbnail = await sharp(bytes).resize({width:previewWidths[variant], withoutEnlargement:true})
      .webp({quality:86}).toBuffer();
    await writeFile(join(root, path), thumbnail);
    previews.push(path);
  }
}
// Preserve the GLB byte-for-byte while fitting the static asset size limit.
const campus = await readFile(join(root, 'models/campus.glb'));
const campusHash = createHash('sha256').update(campus).digest('hex');
const parts = [];
for (let offset = 0; offset < campus.length; offset += 16 * 1024 * 1024) {
  const bytes = campus.subarray(offset, offset + 16 * 1024 * 1024);
  const hash = createHash('sha256').update(bytes).digest('hex');
  const path = `models/campus-${parts.length}-${hash.slice(0,12)}.bin`;
  await writeFile(join(root, path), bytes);
  // Gzip is lossless on the already-compressed GLB and stream-decodable in browsers.
  // Retain the raw segment for clients without DecompressionStream support.
  const compressed = compressCampusSegment(bytes);
  const compressedHash = createHash('sha256').update(compressed).digest('hex');
  const compressedPath = `models/campus-${parts.length}-${compressedHash.slice(0,12)}.bin.gz`;
  await writeFile(join(root, compressedPath), compressed);
  const part = {path:'/'+path, bytes:bytes.length, sha256:hash,
    compressed:{path:'/'+compressedPath, bytes:compressed.length, sha256:compressedHash, encoding:'gzip'}};
  const brotli = compressCampusBrotli(bytes);
  if (brotli.length < compressed.length) {
    const sha256 = createHash('sha256').update(brotli).digest('hex');
    const brotliPath = `models/campus-${parts.length}-${sha256.slice(0,12)}.bin.br`;
    await writeFile(join(root,brotliPath),brotli);
    part.brotli = {path:'/'+brotliPath,bytes:brotli.length,sha256,encoding:'br'};
    models.add(brotliPath.replace('models/',''));
  }
  parts.push(part);
  models.add(path.replace('models/',''));
  models.add(compressedPath.replace('models/',''));
}
const campusTransport = {bytes:campus.length, sha256:campusHash, sourceModelSha256:catalogue.sourceModelSha256,
  transferBytes:parts.reduce((sum,part)=>sum+part.compressed.bytes,0),
  brotliTransferBytes:parts.reduce((sum,part)=>sum+(part.brotli ?? part.compressed).bytes,0),parts};
await writeFile(join(root, 'models/campus-parts.json'), JSON.stringify(campusTransport)+'\n');
models.delete('campus.glb');models.add('campus-parts.json');
const paths = [
  ...[...models].map(name => `models/${name}`),
  ...[...images.keys()].map(name => `images/${name}.webp`),
  ...previews,
];
// These public files are loaded at runtime rather than imported by Vite.
// Keep them in the same verified upload set as the model and application.
paths.push('gallery-manifest.json', 'index.html', 'favicon.svg', 'logo-lse.svg',
  'draco/draco_wasm_wrapper.js', 'draco/draco_decoder.wasm',
  'draco/LICENSE.txt', 'draco/THREE-LICENSE.txt', 'draco/README.md',
  '_headers', 'credits.txt', 'font-licenses/Roboto-OFL.txt',
  'environment/daylight-1k.hdr', 'environment/daylight-sky-2k.webp', 'environment/sources.json',
  'environment/asphalt-finish-512.webp', 'environment/stone-finish-512.webp',
  'environment/asphalt-relief-512.webp', 'environment/stone-relief-512.webp',
  'environment/london-district.json');
// Vite copies the authoring HDR alongside the runtime environment. Keep only
// the environment files the viewer and its release manifest actually use.
const runtimePaths = new Set(paths);
for (const entry of await readdir(join(root, 'environment'), { withFileTypes: true })) {
  const path = `environment/${entry.name}`;
  if (entry.isFile() && !runtimePaths.has(path)) await rm(join(root, path));
}
const htmlPath = join(root, 'index.html');
const html = await readFile(htmlPath, 'utf8');
const entryScript = html.match(/<script[^>]*src="(\/assets\/[^"]+\.js)"/)?.[1];
if (!entryScript) throw new Error('Missing application entry script');
if (!/^[a-f0-9]{64}$/.test(catalogue.sourceModelSha256) || !html.includes('</head>'))
  throw new Error('Unable to bind the campus revision to the release HTML');
const revisionTag = `<meta name="lse-campus-revision" content="${catalogue.sourceModelSha256}" />`;
const startupTransport = JSON.stringify({desktop:campusTransport,mobile}).replaceAll('<','\\u003c');
const transportTag = `<script id="campus-transport" type="application/json">${startupTransport}</script>`;
await writeFile(htmlPath, html.replace('</head>', `  ${revisionTag}\n  ${transportTag}\n  </head>`));
for (const file of await readdir(join(root, 'assets'))) paths.push(`assets/${file}`);
const assets = {};
for (const path of paths) {
  const data = await readFile(join(root, path));
  assets[`/${path}`] = { bytes: data.length, sha256: createHash('sha256').update(data).digest('hex') };
}
await writeFile(join(root, 'release.json'), JSON.stringify({ version: catalogue.version, sourceModelSha256: catalogue.sourceModelSha256, modelAssetsSha256, rendererSha256, entryScript, campusTransport, assets }, null, 2)+'\n');
console.log(`Prepared edition ${catalogue.version}: ${models.size} model files, ${images.size} gallery images and ${previews.length} previews.`);
