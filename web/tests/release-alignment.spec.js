import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { detailFor } from '../src/content.js';
test('release manifest identifies every model and gallery in the current edition', async () => {
  const release = JSON.parse(await readFile('dist/release.json','utf8'));
  const catalogue = JSON.parse(await readFile('dist/models/catalogue.json','utf8'));
  expect(release.version).toBe(catalogue.version);
  expect(release.sourceModelSha256).toBe(catalogue.sourceModelSha256);
  for (const building of catalogue.buildings) {
    const detail = detailFor(building);
    for (const [name] of detail.images) expect(release.assets[`/images/${name}.webp`]).toBeTruthy();
  }
  for (const [path, asset] of Object.entries(release.assets)) {
    const data = await readFile(`dist${path}`);
    expect(data.length).toBe(asset.bytes);
    expect(createHash('sha256').update(data).digest('hex')).toBe(asset.sha256);
  }
});
test('gallery images use a revisioned URL to bypass the previous release cache', async ({ page }) => {
  const release = JSON.parse(await readFile('dist/release.json', 'utf8'));
  const {version, sourceModelSha256, modelAssetsSha256, rendererSha256} = release;
  const key = [version, ...[sourceModelSha256, modelAssetsSha256, rendererSha256].map(sha => sha.slice(0,12))].join('-');
  const errors=[];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/#MAR');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-MAR', { timeout: 60000 });
  const card = page.locator('.detail-photo img');
  await expect(card).toHaveAttribute('src', '/images/previews/mar-exterior-card.webp?v=' + key);
  await card.evaluate(img => img.decode());
  await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', modelAssetsSha256);
  await page.locator('.detail-photo').click();
  const path = '/images/mar-exterior.webp';
  const hash = release.assets[path].sha256.slice(0,12);
  await expect(page.locator('#gallery-image')).toHaveAttribute('src', `${path}?v=${version}-${hash}`);
  await page.locator('#gallery-image').evaluate(img => img.decode());
  await page.keyboard.press('Escape');
  await page.locator('#detail-view').click();
  await expect(page.locator('#view-mode')).toHaveText('入口细节');
  await page.locator('#interior-view').click();
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'interior-MAR', { timeout: 60000 });
  expect(errors).toEqual([]);
});

for (const field of ['sourceModelSha256', 'modelAssetsSha256', 'rendererSha256']) {
  test('a stale ' + field + ' cannot supply a live camera, then recovers in place', async ({ page }) => {
    const gallery = JSON.parse(await readFile('dist/gallery-manifest.json', 'utf8'));
    const stale = { ...gallery, [field]: 'f'.repeat(64) };
    const requests = [];
    let current = false;
    await page.route(url => url.pathname === '/gallery-manifest.json', route => {
      requests.push(new URL(route.request().url()).searchParams.get('v'));
      return route.fulfill({json: current ? gallery : stale});
    });
    await page.goto('/#CBG');
    const canvas = page.locator('canvas');
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-CBG', {timeout:60000});
    await expect.poll(() => requests).toEqual([null, gallery[field].slice(0,12)]);
    await expect(page.locator('html')).not.toHaveAttribute('data-model-asset-revision');
    await expect(page.locator('#street-view')).toBeDisabled();
    await expect(page.locator('#fallback')).toBeHidden();

    const original = await canvas.elementHandle();
    current = true;
    await page.locator('.detail-photo').click();
    await expect(page.locator('#gallery-explore')).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', gallery.modelAssetsSha256);
    expect(requests).toEqual([null, gallery[field].slice(0,12), null]);
    await page.locator('#gallery-explore').click();
    expect(await original.evaluate(node => node === document.querySelector('canvas'))).toBe(true);
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-CBG');
  });
}
