/** Package only current runtime assets; archived local model variants stay untouched. */
import { mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import { join } from 'node:path';
import sharp from 'sharp';
import { compressCampusBrotli, compressCampusSegment, campusSegments } from './campus_transport.mjs';
import { detailFor } from '../src/content.js';
import { galleryImagesForRelease, galleryPreviewPath, previewWidths } from '../src/gallery-images.js';
import { compressedDetailUrl } from '../src/model-loading.js';
import { prepareStreetReflections } from './bake-street-reflections.mjs';
import { galleryRendererSignature, galleryModelSignature } from './gallery_signature.mjs';
import { runtimeCatalogue } from './runtime-catalogue.mjs';
import { packNavigation } from './navigation-transport.mjs';
const root = 'dist';
const catalogue = JSON.parse(await readFile(join(root, 'models/catalogue.json'), 'utf8'));
const gallery = JSON.parse(await readFile(join(root, 'gallery-manifest.json'), 'utf8'));
if (gallery.sourceModelSha256 !== catalogue.sourceModelSha256) throw new Error('Gallery/model source mismatch');
const galleryOwners = new Map(gallery.images.map(({ name, code }) => [name, code]));
for (const building of catalogue.buildings) {
  for (const [name] of detailFor(building).images) {
    const owner = galleryOwners.get(name);
    const sharedEntrance = building.code === 'FAW' && owner === 'PAN' && name === 'pan-faw-entrance';
    if (owner !== building.code && owner !== 'CAMPUS' && !sharedEntrance)
      throw new Error(`${building.code} gallery view ${name} belongs to ${owner ?? 'no rendered building'}`);
  }
}
await prepareStreetReflections();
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
const models = new Set(['campus.glb','catalogue.json','mobile-campus.json',mobile.url.replace('/models/','')]);
Object.assign(mobile, await packCampusTransport(mobileBytes,'campus-mobile'));
await writeFile(join(root,'models/mobile-campus.json'),JSON.stringify(mobile,null,2)+'\n');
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
// The WebP decoder's fast resize rounds differently on ARM and x64.
// Use the same Lanczos path for every thumbnail on both build hosts.
sharp.simd(false);
for (const [name, variants] of images) {
  const record = gallery.images.find(image => image.name === name);
  if (!record || record.sourceModelSha256 !== catalogue.sourceModelSha256) throw new Error(`Missing current render: ${name}`);
  const bytes = await readFile(join(root, `images/${name}.webp`));
  if (createHash('sha256').update(bytes).digest('hex') !== record.sha256) throw new Error(`Stale gallery render: ${name}`);
  for (const variant of variants) {
    const path = galleryPreviewPath(name, variant).slice(1);
    const thumbnail = await sharp(bytes)
      .resize({width:previewWidths[variant], withoutEnlargement:true, fastShrinkOnLoad:false})
      .webp({quality:86}).toBuffer();
    await writeFile(join(root, path), thumbnail);
    previews.push(path);
  }
}
// Keep both representations byte-identical while fitting the host asset limit.
async function packCampusTransport(campus, name) {
  const segments = campusSegments(campus, name === 'campus-mobile');
  const parts = await Promise.all(segments.map(async ({bytes, firstMesh}, index) => {
    const stem = `${name}-${index}`;
    const hash = createHash('sha256').update(bytes).digest('hex');
    const raw = `${stem}-${hash.slice(0,12)}.bin`;
    const compressed = compressCampusSegment(bytes);
    const compressedHash = createHash('sha256').update(compressed).digest('hex');
    const gzip = `${stem}-${compressedHash.slice(0,12)}.bin.gz`;
    const [brotli] = await Promise.all([
      compressCampusBrotli(bytes),
      writeFile(join(root,'models',raw),bytes),
      writeFile(join(root,'models',gzip),compressed),
    ]);
    const part = {path:'/models/'+raw, bytes:bytes.length, sha256:hash,
      compressed:{path:'/models/'+gzip, bytes:compressed.length, sha256:compressedHash, encoding:'gzip'}};
    if (firstMesh !== undefined) part.firstMesh = firstMesh;
    if (brotli.length < compressed.length) {
      const sha256 = createHash('sha256').update(brotli).digest('hex');
      const compressedBrotli = `${stem}-${sha256.slice(0,12)}.bin.br`;
      await writeFile(join(root,'models',compressedBrotli),brotli);
      part.brotli = {path:'/models/'+compressedBrotli, bytes:brotli.length, sha256, encoding:'br'};
    }
    return part;
  }));
  // Preserve manifest ordering across build hosts regardless of CPU scheduling.
  for (const part of parts) {
    models.add(part.path.slice('/models/'.length));
    models.add(part.compressed.path.slice('/models/'.length));
    if (part.brotli) models.add(part.brotli.path.slice('/models/'.length));
  }
  return {
    bytes:campus.length, sha256:createHash('sha256').update(campus).digest('hex'),
    sourceModelSha256:catalogue.sourceModelSha256,
    transferBytes:parts.reduce((sum,part)=>sum+part.compressed.bytes,0),
    brotliTransferBytes:parts.reduce((sum,part)=>sum+(part.brotli ?? part.compressed).bytes,0),
    parts,
  };
}
const campus = await readFile(join(root,'models/campus.glb'));
const campusTransport = await packCampusTransport(campus,'campus');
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
  'environment/street-reflections.webp',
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
// Send the map shell in the first response. Keep Vite's current URL in
// data-href so a tab running the previous stylesheet recovery can find it.
const page = await readFile(htmlPath, 'utf8');
const styles = [...page.matchAll(/<link\b[^>]*\brel="stylesheet"[^>]*>/g)];
const stylesheet = styles[0]?.[0].match(/\bhref="(\/assets\/index-[\w-]+\.css)"/)?.[1];
if (styles.length !== 1 || !stylesheet) throw Error('Expected one bundled map stylesheet');
const css = await readFile(join(root, stylesheet), 'utf8');
if (!css.trim() || /<\/style|@import/i.test(css) || /url\((?!\s*['"]?(?:\/|data:))/i.test(css))
  throw Error('Map styles must be safe to embed and independent of the HTML path');
const html = page.replace(styles[0][0], () => `<style data-href="${stylesheet}">${css}</style>`);
const entryScript = html.match(/<script[^>]*src="(\/assets\/[^"]+\.js)"/)?.[1];
if (!entryScript) throw new Error('Missing application entry script');
// Keep the complete model register and asset digests available to tooling.
// Browsers use only the fields required by the viewer and the release check.
await mkdir(join(root, 'runtime/models'), {recursive:true});
for (const [path, payload] of [
  ['runtime/models/catalogue.json', runtimeCatalogue(catalogue)],
  ['runtime/release.json', {entryScript, sourceModelSha256: catalogue.sourceModelSha256, modelAssetsSha256}],
]) {
  await writeFile(join(root, path), JSON.stringify(payload));
  paths.push(path);
}
if (!/^[a-f0-9]{64}$/.test(catalogue.sourceModelSha256) || !html.includes('</head>'))
  throw new Error('Unable to bind the campus revision to the release HTML');
const revisionTag = `<meta name="lse-campus-revision" content="${catalogue.sourceModelSha256}" />`;
const assetTag = `<meta name="lse-model-assets" content="${modelAssetsSha256}" />`;
const galleryTag = `<meta name="lse-gallery-renderer" content="${rendererSha256}" />`;
// Cover, navigation and directory always have first claim on the connection.
const directoryTag = '<link rel="preload" as="fetch" href="/runtime/models/catalogue.json" fetchpriority="high" />';
// Use the picture's own media query and Vite URLs. Only preload the initial
// orientation, so rotating a hidden cover never downloads a second image.
const portrait = html.match(/<source\b[^>]*media="([^"]+)"[^>]*srcset="(\/assets\/campus-portrait-[\w-]+\.webp)"/);
const wide = html.match(/<img\b[^>]*src="(\/assets\/campus-wide-[\w-]+\.webp)"/);
if (!portrait || !wide) throw Error('Missing responsive campus covers');
// Keep the exact import URLs available for a failed dynamic import. WebKit
// can omit them from the error message. A meta tag starts no request.
const modules = [];
let navigationPreload, navigation;
for (const file of await readdir(join(root, 'assets'))) {
  const asset = `assets/${file}`;
  paths.push(asset);
  const startup = /^(viewer|campus-decoder)-[\w-]+\.js$/.exec(file);
  if (startup) modules.push(`<meta name="lse-module-${startup[1]}" content="/${asset}" />`);
  if (/^campus-low-bandwidth-[\w-]+\.glb$/.test(file)) {
    const bytes = await readFile(join(root, asset));
    const {compressed, descriptor} = await packNavigation(bytes);
    navigation = descriptor;
    await writeFile(join(root, navigation.url), compressed);
    const brPath = navigation.url.slice(1, -2) + 'br';
    await writeFile(join(root, brPath), await compressCampusBrotli(gunzipSync(compressed)));
    paths.push(navigation.url.slice(1), brPath);
    // Match the loader's transport choice before the application module runs.
    // Browsers without a gzip stream decoder should only download the raw GLB.
    navigationPreload = `<script>{
      const cover = document.createElement('link');
      cover.rel = 'preload';
      cover.as = 'image';
      cover.fetchPriority = 'high';
      cover.href = matchMedia(${JSON.stringify(portrait[1])}).matches ? '${portrait[2]}' : '${wide[1]}';
      document.head.append(cover);
      const link = document.createElement('link');
      link.rel = 'preload';
      link.as = 'fetch';
      link.fetchPriority = 'high';
      link.id = 'campus-preload';
      link.href = typeof DecompressionStream !== 'function' ? '/${asset}' :
        location.protocol === 'https:' ? '/models/campus.glb?overview=${navigation.sha256.slice(0,16)}' : '${navigation.url}';
      document.head.append(link);
    }</script>`;
  }
}
const startupTransport = JSON.stringify({desktop:campusTransport,mobile,navigation}).replaceAll('<','\\u003c');
const transportTag = `<script id="campus-transport" type="application/json">${startupTransport}</script>`;
if (modules.length !== 2) throw Error('Missing startup module recovery URLs');
// Start the same three dynamic imports during a long network round trip,
// after parsing the critical resources. Only a fast, measured response on a
// multiplexed connection merits overlap. Static previews and metered links
// keep the ordinary Vite import path. Durations here are in milliseconds.
const renderer = paths.filter(path => /^assets\/(viewer|three|campus-decoder)-[\w-]+\.js$/.test(path));
if (renderer.length !== 3) throw Error('Incomplete set of renderer imports');
const earlyRenderer = `<script>
      document.addEventListener('readystatechange', () => {
        const connection = navigator.connection;
        if (connection?.saveData || /[23]g/.test(connection?.effectiveType)) return;
        const nav = performance.getEntriesByType?.('navigation')?.[0];
        if (!nav || !/^h[23]$/.test(nav.nextHopProtocol) || !(nav.transferSize > 0 && nav.encodedBodySize >= 8192)) return;
        const duration = nav.responseEnd - nav.responseStart;
        const latency = nav.responseStart - nav.requestStart;
        if (!(latency >= 120 && duration > 0 && nav.encodedBodySize * 8 / duration >= 10000)) return;
        for (const file of ${JSON.stringify(renderer.map(path => '/' + path))}) {
          const link = document.createElement('link');
          link.rel = 'modulepreload';
          link.crossOrigin = '';
          link.fetchPriority = 'low';
          link.href = file;
          document.head.append(link);
        }
      }, {once:true});
    </script>`;
const startupTags = [revisionTag, assetTag, galleryTag, transportTag, directoryTag, ...modules, earlyRenderer].join('\n    ');
// Begin the matching cover and geometry requests before evaluating the application.
const entryTag = '<script type="module"';
if (!navigationPreload || !html.includes(entryTag)) throw Error('Missing campus startup tags');
await writeFile(htmlPath, html.replace(entryTag, navigationPreload + '\n    ' + entryTag)
  .replace('</head>', startupTags + '\n  </head>'));
const assets = {};
for (const path of paths) {
  const data = await readFile(join(root, path));
  assets[`/${path}`] = { bytes: data.length, sha256: createHash('sha256').update(data).digest('hex') };
}
await writeFile(join(root, 'release.json'), JSON.stringify({ version: catalogue.version, sourceModelSha256: catalogue.sourceModelSha256, modelAssetsSha256, rendererSha256, entryScript, campusTransport, assets }, null, 2)+'\n');
console.log(`Prepared edition ${catalogue.version}: ${models.size} model files, ${images.size} gallery images and ${previews.length} previews.`);
