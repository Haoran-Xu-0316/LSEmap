import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';
const manifest = JSON.parse(await readFile('dist/release.json','utf8'));
test('an obsolete open tab refreshes once while preserving the selected building', async ({ page }) => {
  let navigations = 0;
  page.on('framenavigated', frame => { if (frame === page.mainFrame()) navigations++; });
  await page.route('**/release.json', route => route.fulfill({json:{...manifest,entryScript:'/assets/index-next-release.js'}}));
  await page.goto('/#KGS');
  await expect.poll(() => navigations).toBe(2);
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-KGS',{timeout:60000});
  await page.waitForTimeout(1500);
  expect(navigations).toBe(2);
  expect(new URL(page.url()).hash).toBe('#KGS');
});
test('the current release stays open without an unnecessary reload', async ({ page }) => {
  let navigations=0;
  page.on('framenavigated',frame=>{if(frame===page.mainFrame())navigations++;});
  await page.goto('/#MAR');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR',{timeout:60000});
  expect(navigations).toBe(1);
});
test('an unavailable release manifest does not block the current model', async ({ page }) => {
  await page.route('**/release.json',route=>route.fulfill({status:503,body:'Temporarily unavailable'}));
  await page.goto('/#POR');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-POR',{timeout:60000});
});

test('a model-only release refreshes even when the application bundle is unchanged', async ({ page }) => {
  let navigations = 0;
  page.on('framenavigated', frame => { if (frame === page.mainFrame()) navigations++; });
  let releases = 0;
  await page.route('**/runtime/release.json', async route => {
    await page.locator('canvas[data-ready="true"]').waitFor();
    await route.fulfill({json:{...manifest,sourceModelSha256:'a'.repeat(64)}});
    releases++;
  });
  await page.goto('/#MAR');
  await expect.poll(() => navigations, {timeout:60000}).toBe(2);
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR',{timeout:60000});
  // The refreshed map can render before its follow-up version check completes.
  await expect.poll(() => releases).toBe(2);
  expect(navigations).toBe(2);
  expect(new URL(page.url()).hash).toBe('#MAR');
});

test('re-exported assets refresh an open tab even when native source and bundle are unchanged', async ({ page }) => {
  const manifest = JSON.parse(await readFile('dist/release.json', 'utf8'));
  let changed = false;
  await page.route('**/release.json', route => route.fulfill({ json: changed
    ? { ...manifest, modelAssetsSha256: 'b'.repeat(64) } : manifest }));
  await page.goto('/#CBG');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-CBG', { timeout: 60000 });
  changed = true;
  await page.waitForTimeout(5100);
  const navigation = page.waitForEvent('framenavigated', frame => frame === page.mainFrame());
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await navigation;
  expect(new URL(page.url()).hash).toBe('#CBG');
});

test('a page restored from history retains its canvas, selection and metadata', async ({page}) => {
  const requests = [];
  page.on('request', request => requests.push(new URL(request.url()).pathname));
  await page.goto('/#OLD');
  const canvas = page.locator('#canvas-container canvas');
  await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-OLD', {timeout: 45000});
  const original = await canvas.elementHandle();
  const bearing = () => page.locator('#north svg').evaluate(svg => svg.style.transform);
  const before = await bearing();
  for (const type of ['pagehide', 'pageshow']) {
    await page.evaluate(type => dispatchEvent(new PageTransitionEvent(type, {persisted:true})), type);
  }
  await expect(canvas).toHaveCount(1);
  expect(await original.evaluate(element => element.isConnected)).toBe(true);
  expect(await bearing()).toBe(before);
  await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-OLD');
  await page.locator('#overview').click();
  await expect(page).not.toHaveURL(/#OLD$/);
  expect(requests.filter(path => path.endsWith('/models/catalogue.json'))).toEqual(['/runtime/models/catalogue.json']);
  expect(requests.filter(path => path.endsWith('/release.json'))).not.toContain('/release.json');
  await expect(page.locator('#fallback')).toBeHidden();
});

test('a missing compact catalogue can use the complete register during a rollout', async ({page}) => {
  await page.route('**/runtime/models/catalogue.json', route => route.fulfill({status:404}));
  const full = page.waitForResponse(url => new URL(url.url()).pathname === '/models/catalogue.json');
  await page.goto('/#MAR');
  expect((await full).ok()).toBe(true);
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-MAR', {timeout:45000});
});
