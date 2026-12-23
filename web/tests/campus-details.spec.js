import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { deviceBudget } from '../src/device-budget.js';

test('every exterior opens on demand, survives interiors and can be revisited after eviction', async ({ page }) => {
  test.setTimeout(180000);
  const catalogue = JSON.parse(await readFile('dist/models/catalogue.json', 'utf8'));
  const codes = catalogue.buildings.filter(b => b.detailedExterior).map(b => b.code);
  const desktop = deviceBudget({ navigator: {} });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  const canvas = page.locator('canvas');
  await expect(canvas).toHaveAttribute('data-ready', 'true', { timeout: 60000 });
  await expect(canvas).toHaveAttribute('data-campus-details', '');
  await page.screenshot({ path: 'result/web/campus-details-overview.png' });
  await expect(page.locator('.map-label[data-code="MAR"]')).toBeVisible();
  await page.locator('.building-row[data-code="MAR"]').click();
  await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-MAR');
  await expect(canvas).toHaveAttribute('data-local-street', 'MAR', { timeout: 60000 });
  await expect(canvas).toHaveAttribute('data-campus-details', 'MAR');
  await page.locator('#interior-view').click();
  await expect(canvas).toHaveAttribute('data-detail-ready', 'interior-MAR', { timeout: 60000 });
  await expect(canvas).not.toHaveAttribute('data-local-street');
  await expect(canvas).toHaveAttribute('data-campus-details', '');
  await page.locator('#overview').click();
  await expect(canvas).toHaveAttribute('data-campus-details', 'MAR');
  await expect(canvas).not.toHaveAttribute('data-detail-ready');
  await expect(canvas).not.toHaveAttribute('data-local-street');

  // The three heaviest facades exceed the decoded-byte budget before the count limit.
  const heavy = ['SAW', 'OLD', 'LRB'];
  const sequence = [...heavy, ...codes.filter(code => !heavy.includes(code))];
  for (const code of sequence) {
    await page.evaluate(code => { location.hash = code; }, code);
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-' + code);
    await page.locator('#overview').click();
    await expect(canvas).not.toHaveAttribute('data-detail-ready');
    const loaded = (await canvas.getAttribute('data-campus-details')).split(',');
    expect(loaded).toContain(code);
    expect(loaded.length).toBeLessThanOrEqual(desktop.exteriorLimit);
    if (code === 'LRB') expect(loaded).not.toContain('SAW');
  }
  expect((await canvas.getAttribute('data-campus-details')).split(',')).not.toContain('SAW');
  await page.locator('.building-row[data-code="SAW"]').click();
  await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-SAW');
  expect(errors).toEqual([]);
});

test('switching buildings aborts an obsolete exterior and permits a fresh request', async ({ page }) => {
  let resume;
  const held = new Promise(resolve => { resume = resolve; });
  const isOld = request => new URL(request.url()).pathname.includes('/details/old-exterior-');
  await page.route('**/models/details/old-exterior-*', async route => {
    await held;
    await route.continue().catch(() => {});
  }, { times: 1 });
  const started = page.waitForRequest(isOld, { timeout: 60000 });
  try {
    await page.goto('/#OLD', { waitUntil: 'domcontentloaded' });
    await started;
    const cancelled = page.waitForEvent('requestfailed', { predicate: isOld });
    await page.evaluate(() => { location.hash = 'MAR'; });
    await cancelled;
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-MAR');
    await page.evaluate(() => { location.hash = 'OLD'; });
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD');
  } finally {
    resume();
  }
});
