import {test, expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';

const catalogue = JSON.parse(await readFile('dist/runtime/models/catalogue.json', 'utf8'));
const release = JSON.parse(await readFile('dist/runtime/release.json', 'utf8'));

test('a new catalogue invalidates both fixed-name models while hashed rooms keep their identity', async ({page}) => {
  const requests = [];
  let revision;
  // Simulate two catalogue changes arriving before the matching HTML. Without
  // a segment index the viewer must request the versioned single-file GLB.
  await page.route('**/runtime/models/catalogue.json', route =>
    route.fulfill({json:{...catalogue, sourceModelSha256:revision}}));
  await page.route('**/runtime/release.json', route =>
    route.fulfill({json:{...release, sourceModelSha256:revision}}));
  await page.route('**/models/campus-parts.json*', route => route.fulfill({status:404}));
  await page.route('**/models/*.glb*', route => {
    const url = new URL(route.request().url());
    requests.push(url.pathname + url.search);
    return url.searchParams.get('v') === revision ? route.continue() : route.abort();
  });
  const details = [];
  page.on('request', request => {
    const {pathname, search} = new URL(request.url());
    if (pathname.startsWith('/models/details/')) details.push(pathname + search);
  });
  const canvas = page.locator('#canvas-container canvas');
  for (const [index,code] of ['5LF','MAR'].entries()) {
    revision = String(index + 1).repeat(64);
    await page.goto('/?rollout=' + index + '#' + code);
    await expect(canvas).toHaveAttribute('data-ready','true',{timeout:45000});
    await expect(canvas).toHaveAttribute('data-detail-ready','exterior-' + code,{timeout:45000});
    expect(requests).toContain('/models/campus.glb?v=' + revision);
    if (code === 'MAR') {
      await page.locator('#interior-view').click();
      await expect(canvas).toHaveAttribute('data-detail-ready','interior-MAR',{timeout:45000});
      expect(requests).toContain('/models/mar-interior.glb?v=' + revision);
    }
  }
  const hall = catalogue.buildings.find(b => b.code === 'MAR').detailedInterior;
  expect(details.map(url => url.replace(/\.gz$/, ''))).toContain(hall.url);
  expect(details.every(url => !url.includes('?'))).toBe(true);
});
