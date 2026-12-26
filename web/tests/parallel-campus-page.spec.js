import {test, expect} from '@playwright/test';

const segment = /^\/models\/campus-\d+-[a-f0-9]+\.bin\.gz$/;
const overview = /^\/assets\/campus-low-bandwidth-[\w-]+\.glb\.gz$/;

test('navigate before the full campus arrives, then restore the full still without resetting the orbit', async ({page}) => {
  const requests = [], errors = [];
  page.on('request', r => requests.push(new URL(r.url()).pathname));
  page.on('pageerror', e => errors.push(e.message));
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route(url => segment.test(url.pathname), async route => {
    await gate;
    await route.continue();
  });
  const canvas = page.locator('#canvas-container canvas');
  const bearing = () => page.locator('#north svg').evaluate(svg => svg.style.transform);
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(canvas).toHaveAttribute('data-campus-quality','navigation');
    await expect(page.locator('#zoom-in')).toBeEnabled();
    await expect(page.locator('#loading')).toBeHidden();
    await expect.poll(() => requests.filter(p => segment.test(p)).length).toBe(3);
    expect(requests.filter(p => overview.test(p))).toHaveLength(1);
    expect(requests.includes('/models/campus.glb')).toBe(false);
    expect(requests.includes('/draco/draco_decoder.wasm')).toBe(true);
    const box = await canvas.boundingBox();
    const initial = await bearing();
    await page.mouse.move(box.x + box.width * .38, box.y + box.height * .6);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * .65, box.y + box.height * .6, {steps:12});
    await page.mouse.up();
    await expect.poll(bearing).not.toBe(initial);
    await page.locator('#zoom-in').click();
    await expect(canvas).toHaveAttribute('data-campus-quality','navigation');
    await page.waitForFunction(() => {
      const angle = document.querySelector('#north svg').style.transform;
      if (angle !== window.lastAngle) {
        window.lastAngle = angle;
        window.lastRotation = performance.now();
      }
      return performance.now() - window.lastRotation > 500;
    });
    const rotated = await bearing();
    release();
    await expect(canvas).toHaveAttribute('data-campus-quality','full',{timeout:45000});
    await expect.poll(bearing).toBe(rotated);
    await expect(page.locator('#fallback')).toBeHidden();
    expect(errors).toEqual([]);
  } finally { release(); }
});

test('a failed refinement keeps the interactive overview and detailed selection', async ({page}) => {
  await page.route(url => url.pathname.startsWith('/models/campus-'), route => route.fulfill({status:503,body:'Unavailable'}));
  const failed = page.waitForEvent('console', message => message.text().includes('Keeping the navigation model'));
  await page.goto('/');
  await failed;
  await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','navigation');
  await page.locator('.building-row[data-code="MAR"]').click();
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR');
  await expect(page.locator('#fallback')).toBeHidden();
});

for (const [profile, connection] of [
  ['data saver', {saveData:true}],
  ['3G', {effectiveType:'3g'}],
  ['limited downlink', {effectiveType:'4g', downlink:2}],
]) {
  test(`${profile} reserves bandwidth for the selected building`, async ({page}) => {
    await page.addInitScript(value => Object.defineProperty(navigator, 'connection', {value}), connection);
    const paths = [];
    page.on('request', request => paths.push(new URL(request.url()).pathname));
    await page.goto('/');
    await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','navigation');
    await expect(page.locator('canvas')).toHaveAttribute('data-district-ready','true');
    await expect(page.locator('#zoom-in')).toBeEnabled();
    await page.locator('.building-row[data-code="OLD"]').click();
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD');
    expect(paths.filter(path => segment.test(path))).toHaveLength(0);
  });
}

test('browsers without stream decompression preload only the raw overview', async ({page}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'DecompressionStream', {value:undefined});
    Object.defineProperty(navigator, 'connection', {value:{saveData:true}});
  });
  const paths = [];
  page.on('request', request => paths.push(new URL(request.url()).pathname));
  await page.goto('/');
  await expect(page.locator('#zoom-in')).toBeEnabled();
  await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','navigation');
  expect(paths.filter(path => path.includes('campus-low-bandwidth-'))).toEqual([
    expect.stringMatching(/^\/assets\/campus-low-bandwidth-[\w-]+\.glb$/),
  ]);
});
