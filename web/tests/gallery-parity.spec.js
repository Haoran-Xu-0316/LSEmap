import { test, expect } from '@playwright/test';
import { Spherical, Vector3 } from 'three';
import { readFile } from 'node:fs/promises';
import { captureSettledCanvas } from './gallery-frame-settle.js';
import { galleryRendererSignature, galleryModelSignature } from '../tools/gallery_signature.mjs';

// Match the gallery render buffer: CSS-resolution screenshots resample fine windows twice.
test.use({ reducedMotion: 'reduce', deviceScaleFactor: 1.5 });

test('all gallery views use the current production renderer and source model', async () => {
  const gallery = JSON.parse(await readFile('dist/gallery-manifest.json', 'utf8'));
  const catalogue = JSON.parse(await readFile('dist/models/catalogue.json', 'utf8'));
  const expected = await galleryRendererSignature();
  expect(gallery.renderer).toBe('campus-viewer');
  expect(gallery.modelAssetsSha256).toBe(await galleryModelSignature('dist'));
  expect(gallery.rendererSha256).toBe(expected);
  const views = JSON.parse(await readFile('web/tools/gallery-views.json', 'utf8'));
  expect(gallery.images.map(image => image.name)).toEqual(views.map(view => view.name));
  for (const [index, image] of gallery.images.entries()) {
    const job = views[index];
    const building = catalogue.buildings.find(b => b.code === job.code);
    const entrance = image.mode === 'exterior' && /-(entrance|windows)$/.test(job.name);
    const expectedView = job.view ?? (entrance ? building.detailView : null);
    if (expectedView) {
      expect(image.view.fov, image.name).toBeCloseTo(expectedView.fov, 5);
      // OrbitControls nudges a vertical sightline away from the pole by one microradian.
      const target = new Vector3(...expectedView.target);
      const offset = new Vector3(...expectedView.position).sub(target);
      const orbit = new Spherical().setFromVector3(offset).makeSafe();
      const position = new Vector3().setFromSpherical(orbit).add(target).toArray();
      for (let axis = 0; axis < 3; axis++) {
        expect(image.view.target[axis], image.name).toBeCloseTo(expectedView.target[axis], 5);
        expect(image.view.position[axis], image.name).toBeCloseTo(position[axis], 5);
      }
    }
    expect(Boolean(image.context), image.name).toBe(image.mode === 'exterior' && Boolean(views[index].context));
    expect(image.rendererSha256, image.name).toBe(expected);
    expect(image.modelAssetsSha256, image.name).toBe(gallery.modelAssetsSha256);
    expect(image.sourceModelSha256, image.name).toBe(catalogue.sourceModelSha256);
    expect(image.view.position.every(Number.isFinite), image.name).toBe(true);
    if (image.code !== 'CAMPUS') expect(image.detail, image.name).toContain(image.code);
  }
});

// Multiple gallery cameras can share a room, so identify each comparison by its asset name.
const streetViews = new Set([
  'mar-roof-garden', 'ckk-roof-terrace', 'cbg-level2-terrace',
  'old-houghton-entrance', 'old-houghton-glazing', 'old-side-approach', 'old-approach', 'old-heraldry',
  'old-houghton-bays', 'old-houghton-planters', 'old-houghton-notices',
  'pan-office-windows', 'faw-folded-windows',
  'sar-windows', 'sar-approach', 'sar-lettering', 'sar-sashes', 'sar-arched-window', 'sar-street',
  'cow-entrance-fanlight', 'cow-portugal-arch', 'cow-lane-paving', 'cow-portugal-bowed-window', 'cow-portugal-shopfront',
  'lakatos-portugal-office-front', 'lak-west-door', 'lak-cycle-stands', 'lakatos-plaza-gable', 'lak-windows',
  'ckk-entrance', 'ckk-stone-arch', 'lrb-portugal-street', 'old-ssc-glass-entry', 'old-houghton-signs', 'mar-entrance', 'ksw-entrance', 'pel-entrance', 'stc-entrance', 'stc-lane-piers-and-footway', 'sal-public-entrance', '61a-entrance', '61a-portal', 'col-garrick-entrance', 'col-entrance', 'cbg-square-upper-stair-glazing', 'cbg-square-entrance', 'cbg-revolving-doors', 'lrb-watkins-entrance', 'sal-entrance-exterior', 'cow-short-street', 'cow-entrance', 'kgs-entrance', 'kgs-portugal-portal', 'giv-entrance', 'giv-corner-bar', 'giv-portugal-kerb', 'giv-portsmouth-arches', 'lch-entrance', 'lch-foyer', 'lch-volunteer-windows', 'lch-shop-windows', 'ocs-entrance', 'por-entrance', 'por-bookstall', 'por-shop-threshold', 'por-sheffield-access-entrance', 'por-entrance-stone-step', '51l-entrance', '49l-corner-entrance', '49l-corner-crown', 'saw-sheffield-entrance', 'mar-lse-sign', 'mar-portsmouth-glass', 'old-clare-sign', 'pan-faw-entrance']);
const comparisonViews = JSON.parse(await readFile('web/tools/gallery-views.json', 'utf8')).filter(view => view.name.endsWith('-exterior') || view.spaceId || streetViews.has(view.name));
// A single classroom can have multiple angles. The room picker only opens the
// default pose, so use the photo itself for each explicitly framed angle.
for (const entry of comparisonViews) {
  if (entry.spaceId && entry.view) entry.detail = `interior-${entry.code}:${entry.spaceId}`;
  if (!entry.spaceId && entry.view) streetViews.add(entry.name);
}
const galleryEntries = [
  { code: 'FAW', name: 'pan-faw-entrance' },
  { code: 'MAR', name: 'mar-hall', detail: 'interior-MAR' },
  { code: 'SAL', name: 'sal-connected-entry-interior', detail: 'interior-SAL' },
  { code: '61A', name: '61a-interior', detail: 'interior-61A' },
  { code: '61A', name: '61a-lobby6-interior', detail: 'interior-61A', section: 'lobby-6' },
  { code: 'SAW', name: 'saw-globe', detail: 'campus' },
  ...['LIF-tree-contour', 'LIF-park-public', 'LIF-bandstand'].map(name => ({code:'MAR', name, detail:'campus'})),
];
for (const { code, name, spaceId, context, detail, section } of [...comparisonViews, ...galleryEntries]) test(`${code}${spaceId ? ' '+spaceId : ''} enlarged image matches the live building canvas (${name})`, async ({ page }) => {
  await page.goto(`/#${code}`);
  const canvas = page.locator('canvas');
  await expect(canvas).toHaveAttribute('data-detail-ready', `exterior-${code}`, { timeout: 60000 });
  await page.evaluate(() => document.fonts.ready);
  const bounds = await canvas.boundingBox();
  const viewport = page.viewportSize();
  await page.setViewportSize({ width: Math.round(viewport.width + 1400 - bounds.width), height: Math.round(viewport.height + 1120 - bounds.height) });
  await page.reload();
  await expect(canvas).toHaveAttribute('data-detail-ready', `exterior-${code}`, { timeout: 60000 });
  // Sidebar width can change at the enlarged breakpoint. Settle the actual
  // canvas dimensions before refitting, rather than comparing different framing.
  for(let attempt=0;attempt<3;attempt++){
    const current=await canvas.boundingBox();
    if(Math.abs(current.width-1400)<1&&Math.abs(current.height-1120)<1)break;
    const viewport=page.viewportSize();
    await page.setViewportSize({width:Math.round(viewport.width+1400-current.width),height:Math.round(viewport.height+1120-current.height)});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  }
  const settled=await canvas.boundingBox();
  expect(Math.abs(settled.width-1400)).toBeLessThan(1);
  expect(Math.abs(settled.height-1120)).toBeLessThan(1);
  await page.locator('#exterior-view').click();
  if (detail || streetViews.has(name)) {
    const card = page.locator('.detail-gallery button').filter({ has: page.locator(`img[src*="/${name}-strip.webp"]`) });
    await card.click();
    await page.locator('#gallery-explore').click();
    await expect(page.locator('#gallery-dialog')).toBeHidden();
    if (detail === 'campus') {
      await expect(canvas).not.toHaveAttribute('data-detail-ready', /.+/);
      await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'true');
      await expect(page).toHaveURL(/\/$/);
    } else {
      await expect(canvas).toHaveAttribute('data-detail-ready', detail ?? `exterior-${code}`, { timeout: 60000 });
      if (!detail) await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', String(Boolean(context)));
      if (section) await expect(page.locator('#interior-level')).toHaveValue(section);
    }
    await expect(canvas).toHaveAttribute('data-street-reflections', 'ready', { timeout: 60000 });
  }
  // Match the gallery generator's localContext.ready check. Two identical frames
  // can otherwise show only the building while its pavement is still being built.
  if (!detail && !spaceId && !(streetViews.has(name) && context)) {
    await expect(canvas).toHaveAttribute('data-local-street', code, { timeout: 60000 });
  }
  if(spaceId && !detail){
    await page.locator('#interior-view').click();
    await page.locator('#interior-space').selectOption(spaceId);
    await expect(canvas).toHaveAttribute('data-detail-ready',`interior-${code}:${spaceId}`,{timeout:60000});
    // Asset readiness can precede the 900 ms camera transition.
    await page.waitForTimeout(1000);
  }
  await page.addStyleTag({ content: '.masthead, #stage > :not(#canvas-container){visibility:hidden!important}' });
  // Background exterior decoding can still replace a transient frame after selection.
  // Compare the settled scene, matching the gallery generator which awaits all assets.
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(250);
  const capturedBounds = await canvas.boundingBox();
  expect(Math.abs(capturedBounds.width-1400)).toBeLessThan(1);
  expect(Math.abs(capturedBounds.height-1120)).toBeLessThan(1);
  const live = await captureSettledCanvas(page, canvas);
  const image = await readFile(`dist/images/${name}.webp`);
  const error = await page.evaluate(async ({ live, image }) => {
    const decode = src => new Promise(resolve => { const img = new Image(); img.onload = () => resolve(img); img.src = src; });
    const [a, b] = await Promise.all([decode(live), decode(image)]);
    const context = document.createElement('canvas').getContext('2d');
    context.canvas.width = 1400; context.canvas.height = 1120;
    context.drawImage(a, 0, 0, 1400, 1120); const x = context.getImageData(0, 0, 1400, 1120).data;
    context.clearRect(0, 0, 1400, 1120); context.drawImage(b, 0, 0, 1400, 1120); const y = context.getImageData(0, 0, 1400, 1120).data;
    let sum = 0, count = 0;
    for (let i = 0; i < y.length; i += 4) {
      // Compare architecture and shadows; blank background cannot hide a mismatch.
      if (Math.abs(y[i]-y[0])+Math.abs(y[i+1]-y[1])+Math.abs(y[i+2]-y[2]) < 30) continue;
      for (let j = 0; j < 3; j++) { sum += Math.abs(x[i+j]-y[i+j]); count++; }
    }
    return { average: sum / (255 * count), samples: count };
  }, { live: `data:image/png;base64,${live.toString('base64')}`, image: `data:image/webp;base64,${image.toString('base64')}` });
  expect(error.samples).toBeGreaterThan(10000);
  expect(error.average).toBeLessThan(0.035);
});

test('MAR enlarged gallery rejects invalid poses and opens valid entrance and hall cameras', async ({ page }) => {
  await page.route('**/gallery-manifest.json*', async route => {
    const response = await route.fetch();
    const manifest = await response.json();
    const sign = manifest.images.find(image => image.name === 'mar-lse-sign');
    sign.view.position = sign.view.target;
    await route.fulfill({ response, json: manifest });
  });
  await page.goto('/#MAR');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-MAR', { timeout: 60000 });
  await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /[a-f0-9]{64}/);
  const explore = page.locator('#gallery-explore');
  for (const [name, enabled] of [['mar-portsmouth-glass', true], ['mar-lse-sign', false], ['mar-hall', true]]) {
    await page.locator('.detail-gallery button').filter({ has: page.locator(`img[src*="/${name}-strip.webp"]`) }).click();
    await expect(page.locator('#gallery-dialog')).toBeVisible();
    await expect(explore).toBeVisible({ visible: enabled });
    await page.locator('#gallery-dialog [data-close]').click();
  }
});
