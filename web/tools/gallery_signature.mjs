/** Tie displayed stills to the same renderer and view presets as the live map. */
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';

export async function galleryRendererSignature() {
  const hash = createHash('sha256');
  for (const path of [
    'web/public/environment/asphalt-relief-512.webp', 'web/public/environment/stone-relief-512.webp',
    'web/src/street-reflections.js', 'web/public/environment/street-reflections.webp',
    'web/src/ground-textures.js', 'web/public/environment/asphalt-finish-512.webp', 'web/public/environment/stone-finish-512.webp', 'web/public/environment/sources.json',
    'web/src/viewer.js', 'web/src/camera-framing.js', 'web/src/map-labels.js', 'web/src/device-budget.js', 'web/src/abort-utils.js', 'web/src/scene-context.js', 'web/src/building-picking.js', 'web/src/control-timing.js', 'web/src/outdoor-environment.js', 'web/src/surface-materials.js', 'web/src/model-cache.js',
    'web/src/interior-lighting.js', 'web/src/wire-grid-materials.js', 'web/src/foliage-materials.js',
    'web/public/environment/daylight-1k.hdr', 'web/public/environment/daylight-sky-2k.webp',
    'web/public/environment/london-district.json', 'web/src/district-data.js', 'web/src/district-context.js',
    'web/src/surface-raycasts.js', 'web/src/surface-index-worker.js', 'web/src/campus-globe.js',
    'web/src/model-loading.js', 'web/src/campus-decoder.js', 'web/src/segmented-campus.js', 'web/src/model-byte-cache.js', 'web/src/rendering-quality.js', 'web/src/temporal-antialiasing.js', 'web/src/progressive-still.js',
    'web/tools/gallery-views.json', 'web/tools/render_web_gallery.mjs',
    'web/tools/gallery_signature.mjs', 'package-lock.json',
  ]) hash.update(path).update(await readFile(path));
  return hash.digest('hex');
}

export async function galleryModelSignature(root = 'web/public') {
  const hash = createHash('sha256');
  // The catalogue covers every detailed/interior asset digest; include the base
  // campus too, so re-exporting an unchanged .blend cannot reuse stale images.
  for (const path of ['models/catalogue.json', 'models/campus.glb'])
    hash.update(path).update(await readFile(`${root}/${path}`));
  return hash.digest('hex');
}
