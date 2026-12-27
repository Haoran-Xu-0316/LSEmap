import {test, expect} from '@playwright/test';
import {gzipSync, gunzipSync} from 'node:zlib';

const segment = /^\/models\/campus-\d+-[a-f0-9]+\.bin\.gz$/;
const overview = /^\/assets\/campus-low-bandwidth-[\w-]+\.glb\.gz$/;

// Control both signals without making the test suite spend seconds on a
// throttled transfer. Unrelated Resource Timing entries remain untouched.
async function networkProfile(page, connection, duration) {
  await page.addInitScript(({connection, duration}) => {
    Object.defineProperty(navigator, 'connection', {value:connection});
    if (duration === undefined) return;
    const original = performance.getEntriesByName.bind(performance);
    performance.getEntriesByName = (url, type) => {
      if (type !== 'resource' || !url.includes('campus-low-bandwidth-')) return original(url, type);
      return [{duration, encodedBodySize:1500000, transferSize:duration ? 1500300 : 0}];
    };
  }, {connection, duration});
}

test('navigate before the full campus arrives, then restore the full still without resetting the orbit', async ({page}) => {
  // A fast transfer should override a stale estimate below 2 Mbps.
  await networkProfile(page, {effectiveType:'4g', downlink:1.75}, 800);
  const requests = [], errors = [];
  page.on('request', r => requests.push(new URL(r.url()).pathname));
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', message => {
    if (message.type() === 'error' && /Shader Error|VALIDATE_STATUS false/.test(message.text()))
      errors.push(message.text());
  });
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
    for (const file of ['draco_decoder.wasm', 'draco_wasm_wrapper.js'])
      expect(requests.filter(path => path === '/draco/' + file)).toHaveLength(1);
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
  await networkProfile(page, {effectiveType:'4g', downlink:10});
  await page.route(url => url.pathname.startsWith('/models/campus-'), route => route.fulfill({status:503,body:'Unavailable'}));
  const failed = page.waitForEvent('console', message => message.text().includes('Keeping the navigation model'));
  await page.goto('/');
  await failed;
  await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','navigation');
  await page.locator('.building-row[data-code="MAR"]').click();
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR');
  await expect(page.locator('#fallback')).toBeHidden();
});

for (const [profile, connection, duration] of [
  ['data saver', {saveData:true}],
  ['3G', {effectiveType:'3g'}],
  ['cache hit with limited downlink', {effectiveType:'4g', downlink:2}, 0],
  ['slow transfer despite a fast estimate', {effectiveType:'4g', downlink:10}, 7500],
]) {
  test(`${profile} reserves bandwidth for the selected building`, async ({page}) => {
    await networkProfile(page, connection, duration);
    const paths = [];
    page.on('request', request => paths.push(new URL(request.url()).pathname));
    await page.goto('/');
    await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','navigation');
    await expect(page.locator('canvas')).toHaveAttribute('data-district-ready','true');
    await expect(page.locator('#zoom-in')).toBeEnabled();
    const decoder = () => paths.filter(path => path.startsWith('/draco/')).sort();
    if (connection.saveData || connection.effectiveType === '3g') expect(decoder()).toEqual([]);
    await page.locator('.building-row[data-code="OLD"]').click();
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD');
    expect(decoder()).toEqual(['/draco/draco_decoder.wasm','/draco/draco_wasm_wrapper.js']);
    expect(paths.filter(path => segment.test(path))).toHaveLength(0);
  });
}

for (const saveData of [true, false]) {
  test(`the globe upgrades in place on ${saveData ? "a metered connection" : "the full campus"}`, async ({page}) => {
    await networkProfile(page, {saveData, effectiveType:"4g", downlink:10}, 800);
    const paths = [];
    const maps = () => paths.filter(path => /^\/assets\/globe-[a-f0-9]{16}\.png$/.test(path));
    page.on("request", request => paths.push(new URL(request.url()).pathname));
    await page.goto("/");
    const canvas = page.locator("#canvas-container canvas");
    const layer = saveData ? "navigation" : "full";
    await expect(canvas).toHaveAttribute("data-campus-quality", layer, {timeout:45000});
    await expect(canvas).toHaveAttribute("data-globe-ready", "preview");
    expect(maps()).toHaveLength(0);
    await page.locator("#building-search").fill("大地球");
    await page.locator('[data-landmark="saw-globe"]').click();
    await expect(canvas).toHaveAttribute("data-globe-ready", "full");
    await expect(canvas).toHaveAttribute("data-campus-quality", layer);
    expect(maps()).toHaveLength(saveData ? 1 : 0);
    const facades = () => paths.filter(p => p.startsWith('/models/details/') && p.includes('-exterior-'));
    if (saveData) {
      expect(paths.filter(path => segment.test(path))).toHaveLength(0);
      expect(facades()).toEqual([]);
    } else {
      await expect.poll(() => facades()[0]).toMatch(/^\/models\/details\/saw-exterior-/);
    }
    await page.locator("#overview").click();
    await expect(canvas).toHaveAttribute("data-ready", "true");
    await expect(page.locator("#fallback")).toBeHidden();
  });
}

test.describe('phone landmark navigation', () => {
  test.use({viewport:{width:390, height:844}, isMobile:true, hasTouch:true, deviceScaleFactor:3});
  for (const saveData of [true, false]) {
    test(`the globe sharpens without another touch on the ${saveData ? 'navigation' : 'full'} layer`, async ({page}) => {
      await networkProfile(page, {saveData, effectiveType:'4g', downlink:10}, 800);
      const maps = [];
      page.on('request', request => {
        if (/^\/assets\/globe-[a-f0-9]{16}\.png$/.test(new URL(request.url()).pathname))
          maps.push(request.url());
      });
      await page.goto('/');
      const canvas = page.locator('#canvas-container canvas');
      const layer = saveData ? 'navigation' : 'full';
      await expect(canvas).toHaveAttribute('data-campus-quality', layer, {timeout:45000});
      await expect(canvas).toHaveAttribute('data-district-ready', 'true');
      const search = page.locator('#building-search');
      const directory = page.locator('#index-toggle');
      await directory.tap();
      await search.fill('林肯公园');
      await page.setViewportSize({width:844, height:390});
      await page.setViewportSize({width:390, height:844});
      await page.locator('[data-landmark="LIF-park-public"]').tap();
      await expect(page.locator('#sidebar')).toBeHidden();
      await expect(canvas).toHaveAttribute('data-globe-ready', 'preview');
      expect(maps).toHaveLength(0);
      await directory.tap();
      await search.fill('大地球');
      await page.locator('[data-landmark="saw-globe"]').tap();
      // No follow-up drag or resize should be needed to trigger the sharp map.
      await expect(canvas).toHaveAttribute('data-globe-ready', 'full');
      await expect(canvas).toHaveAttribute('data-campus-quality', layer);
      expect(maps).toHaveLength(saveData ? 1 : 0);
    });
  }
});

for (const route of ['/', '/#OLD']) {
  test('the packed overview stays interactive without WebAssembly at ' + route, async ({page}) => {
    const paths = [], errors = [];
    await page.addInitScript(() => Object.defineProperty(window, 'WebAssembly', {value:undefined}));
    page.on('request', request => paths.push(new URL(request.url()).pathname));
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(route);
    const canvas = page.locator('#canvas-container canvas');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    await expect(canvas).toHaveAttribute('data-campus-quality', 'navigation');
    await expect(page.locator('#fallback')).toBeHidden();
    if (route.includes('OLD')) await expect(page.locator('.detail-code')).toHaveText('OLD');
    await page.locator('#zoom-in').click();
    await expect(canvas).toHaveAttribute('data-district-ready','true');
    expect(paths.filter(path => overview.test(path))).toHaveLength(1);
    expect(paths.filter(path => segment.test(path) || path.startsWith('/draco/'))).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test('a damaged overview on a metered link uses the original GLB and loads its decoder once', async ({page}) => {
  await networkProfile(page, {saveData:true});
  const paths = [];
  page.on('request', request => paths.push(new URL(request.url()).pathname));
  await page.route(url => overview.test(url.pathname), async route => {
    const response = await route.fetch();
    const body = await response.body();
    const filtered = body.readUInt16LE(0) === 0x8b1f ? gunzipSync(body) : body;
    expect(filtered.toString('ascii',0,4)).toBe('glTF');
    filtered[filtered.length - 1] ^= 1;
    await route.fulfill({contentType:'application/gzip', body:gzipSync(filtered)});
  });
  await page.goto('/');
  const canvas = page.locator('#canvas-container canvas');
  await expect(canvas).toHaveAttribute('data-campus-quality','navigation');
  await expect(page.locator('#zoom-in')).toBeEnabled();
  expect(paths.filter(path => path.includes('campus-low-bandwidth-'))).toEqual([
    expect.stringMatching(overview),
    expect.stringMatching(/^\/assets\/campus-low-bandwidth-[\w-]+\.glb$/),
  ]);
  expect(paths.filter(path => path.startsWith('/draco/')).sort()).toEqual([
    '/draco/draco_decoder.wasm','/draco/draco_wasm_wrapper.js',
  ]);
  expect(paths.filter(path => segment.test(path))).toHaveLength(0);
});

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
