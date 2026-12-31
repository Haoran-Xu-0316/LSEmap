import {test, expect} from '@playwright/test';

const districtAsset = /\/assets\/district-[a-f0-9]{16}\.bin\.gz$/;
const navigationAsset = /\/assets\/campus-low-bandwidth-[\w-]+\.glb(?:\.gz)?$/;

async function hold(page, pattern) {
  let release;
  const gate = new Promise(resolve => {release = resolve;});
  await page.route(pattern, async route => {
    await gate;
    await route.abort().catch(() => {});
  });
  return release;
}

async function withoutPackagedTransport(page) {
  await page.route(url => url.pathname === '/', async route => {
    const response = await route.fetch();
    const body = (await response.text()).replace(/<script id="campus-transport"[^>]*>[^<]*<\/script>/, '');
    await route.fulfill({response, body});
  });
}

async function expectPackagedTransfer(page, profile, modelPath, descriptorPath) {
  // When both navigation representations fail, the embedded segmented
  // descriptor must still start before the slower directory request.
  await page.route(navigationAsset, route => route.fulfill({status:503, body:'Unavailable'}));
  const requested = new Set();
  page.on('request', request => requested.add(new URL(request.url()).pathname));
  let releaseCatalogue;
  const gate = new Promise(resolve => { releaseCatalogue = resolve; });
  await page.route('**/models/catalogue.json', async route => {
    await gate;
    await route.continue();
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect.poll(() => requested.has(modelPath)).toBe(true);
    expect(requested.has(descriptorPath)).toBe(false);
    releaseCatalogue();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('canvas')).toHaveAttribute('data-resource-profile', profile);
    expect(requested.has(descriptorPath)).toBe(false);
  } finally { releaseCatalogue(); }
}

test('desktop fallback starts verified segments directly from the packaged HTML', async ({page,request}) => {
  const {parts} = await (await request.get('/models/campus-parts.json')).json();
  await expectPackagedTransfer(page, 'desktop', parts[0].compressed.path, '/models/campus-parts.json');
});

for (const broken of [false, true]) {
  test(`heavy building detail ${broken ? 'recovers from corrupt gzip' : 'uses lossless gzip on demand'}`,
    async ({page,request}) => {
      const catalogue = await (await request.get('/models/catalogue.json')).json();
      const asset = catalogue.buildings.find(building => building.code === 'OLD').detailedExterior;
      const gzipPath = asset.url + '.gz';
      const transfers = [];
      await page.route(url => [asset.url, gzipPath].includes(url.pathname), async route => {
        const path = new URL(route.request().url()).pathname;
        transfers.push(path);
        if (broken && path === gzipPath) {
          await route.fulfill({contentType:'application/gzip', body:Buffer.from('invalid gzip bytes')});
        } else await route.continue();
      });
      await page.goto('/');
      await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
      expect(transfers).toEqual([]);
      await page.locator('#building-search').fill('OLD');
      await page.locator('.building-row[data-code="OLD"]').click();
      await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD');
      expect(transfers).toEqual(broken ? [gzipPath, asset.url] : [gzipPath]);
    });
}

test('overview bandwidth goes to the model until the visitor searches', async ({page}) => {
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  let requests = 0;
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/gallery-manifest.json') requests++;
  });
  await page.route(navigationAsset, async route => {
    await gate;
    await route.continue().catch(() => {});
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(page.locator('.building-row[data-code="OLD"]')).toBeVisible();
    expect(requests).toBe(0);
    await page.locator('#building-search').fill('Globe');
    await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /[a-f0-9]{64}/);
    await expect(page.locator('[data-landmark="saw-globe"]')).toBeDisabled();
    release();
    await expect(page.locator('[data-landmark="saw-globe"]')).toBeEnabled();
    expect(requests).toBe(1);
  } finally { release(); }
});

test('a stalled gallery manifest does not block the interactive campus', async ({page}) => {
  const release = await hold(page, '**/gallery-manifest.json');
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true', {timeout:10000});
    await expect(page.locator('#fallback')).toBeHidden();
    await page.locator('#building-search').fill('OLD');
    await page.locator('#building-list button').filter({hasText:'Old Building'}).click();
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD');
  } finally {await page.goto('about:blank'); release();}
});

test('outer London loads after the campus is usable and follows the context switch', async ({page}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const transfers = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (/\.hdr(?:\.delta\.gz)?$/.test(path)) transfers.push(path);
  });
  await page.route(/\/(london-district\.json|district-[a-f0-9]+\.bin\.gz|daylight-[a-f0-9]+\.hdr\.delta\.gz)$/, async route => {
    await gate;
    await route.continue();
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('canvas')).toHaveAttribute('data-sky-backdrop-ready', 'true');
    await expect(page.locator('canvas')).not.toHaveAttribute('data-sky-ready', 'true');
    await expect(page.locator('canvas')).not.toHaveAttribute('data-district-ready', 'true');
    await expect(page.locator('#context-toggle')).toBeEnabled();
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-district-ready', 'true');
    await expect(page.locator('canvas')).toHaveAttribute('data-sky-ready', 'true');
    expect(transfers).toEqual([expect.stringMatching(/\.hdr\.delta\.gz$/)]);
    await page.locator('#context-toggle').click();
    await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.locator('#fallback')).toBeHidden();
    expect(errors).toEqual([]);
  } finally {
    release();
  }
});

test('the map and directory get priority over renderer imports', async ({page}) => {
  let release;
  const slowModule = new Promise(resolve => { release = resolve; });
  await page.route(/\/assets\/index-[\w-]+\.js$/, async route => {
    await slowModule;
    await route.continue();
  });
  const paths = [];
  page.on('request', request => {
    if (navigationAsset.test(request.url())) paths.push(request.url());
  });
  try {
    await page.goto('/', {waitUntil:'commit'});
    await expect.poll(() => paths.length).toBe(1);
    await expect(page.locator('.masthead')).toHaveCSS('display', 'flex');
    await expect(page.locator('canvas')).toHaveCount(0);
    await expect(page.locator('link[rel=modulepreload][href^="/assets/viewer-"], link[rel=modulepreload][href^="/assets/three-"], link[rel=preload][as=font]')).toHaveCount(0);
    const preview = page.locator('.loading-preview');
    await preview.evaluate(image => image.decode());
    await expect(page.locator('link[rel=preload][href="/runtime/models/catalogue.json"]')).toHaveCount(1);
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    expect(paths).toHaveLength(1);
  } finally { release(); }
});

test('only a fast multiplexed response can overlap renderer downloads with a delayed entry', async ({page}) => {
  const entry = /\/assets\/index-[\w-]+\.js$/;
  const renderer = /\/assets\/(viewer|three|campus-decoder)-[\w-]+\.js$/;
  const requests = [];
  page.on('request', request => {
    if (renderer.test(request.url())) requests.push(request.url());
  });
  await page.addInitScript(() => {
    const profile = new URLSearchParams(location.search).get('network');
    const native = performance.getEntriesByType.bind(performance);
    performance.getEntriesByType = type => type === 'navigation' ? [{
      nextHopProtocol: profile === 'http1' ? 'http/1.1' : 'h2',
      transferSize: profile === 'cached' ? 0 : 15300, encodedBodySize: 15000,
      requestStart: 10, responseStart: 210, responseEnd: profile === 'slow' ? 245 : 217,
    }] : native(type);
    Object.defineProperty(navigator, 'connection', {value:{
      saveData:profile === 'metered', effectiveType:'4g', downlink:10,
    }});
  });
  for (const profile of ['metered','slow','cached','http1','fast']) {
    const gate = Promise.withResolvers();
    const blocked = async route => {
      await gate.promise;
      await route.continue().catch(() => {});
    };
    await page.route(entry, blocked);
    try {
      await page.goto('/?network='+profile, {waitUntil:'commit'});
      await page.waitForFunction(() => document.readyState === 'interactive');
      const links = page.locator('link[rel=modulepreload][fetchpriority=low]');
      if (profile !== 'fast') {
        await expect(links).toHaveCount(0);
        expect(requests).toHaveLength(0);
        await page.goto('about:blank');
        continue;
      }
      await expect(links).toHaveCount(3);
      await expect.poll(() => requests.length).toBe(3);
      expect(new Set(requests).size).toBe(3);
      gate.resolve();
      await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
      expect(requests).toHaveLength(3);
    } finally {
      gate.resolve();
      await page.unroute(entry, blocked);
    }
  }
});

test('a direct building loads campus and decoder bytes while the renderer is still loading', async ({page}) => {
  let releaseRenderer;
  const holdRenderer = new Promise(resolve => { releaseRenderer = resolve; });
  await page.route(/\/assets\/viewer-[^/]+\.js$/, async route => {
    await holdRenderer;
    await route.continue();
  });
  const transfer = page.waitForRequest(request => navigationAsset.test(request.url()));
  const decoderRequests = new Map([
    ['/draco/draco_wasm_wrapper.js', 0],
    ['/draco/draco_decoder.wasm', 0],
  ]);
  page.on('request', request => {
    const {pathname} = new URL(request.url());
    if (decoderRequests.has(pathname)) decoderRequests.set(pathname, decoderRequests.get(pathname) + 1);
  });
  try {
    await page.goto('/#OLD', {waitUntil:'domcontentloaded'});
    await transfer;
    await expect.poll(() => [...decoderRequests.values()]).toEqual([1, 1]);
    await expect(page.locator('canvas')).toHaveCount(0);
    releaseRenderer();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('#fallback')).toBeHidden();
    expect([...decoderRequests.values()]).toEqual([1, 1]);
  } finally {
    releaseRenderer();
  }
});

test('a previous HTML revision yields to the catalogue before displaying the campus', async ({page, request}) => {
  const catalogue = await (await request.get('/models/catalogue.json')).json();
  const stale = 'f'.repeat(64);
  await page.route('**/', async route => {
    const response = await route.fetch();
    const body = (await response.text()).replaceAll(catalogue.sourceModelSha256, stale);
    await route.fulfill({response, body});
  });
  let releaseCatalogue;
  const gate = new Promise(resolve => { releaseCatalogue = resolve; });
  await page.route('**/models/catalogue.json', async route => {
    await gate;
    await route.continue();
  });
  const manifestRequests = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.pathname === '/models/campus-parts.json') manifestRequests.push(url.searchParams.get('v'));
  });
  const transfer = page.waitForRequest(request => /\/models\/campus-\d+-.*\.bin(?:\.gz)?$/.test(request.url()));
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await transfer;
    expect(manifestRequests).toEqual([]);
    await expect(page.locator('canvas')).toHaveCount(0);
    releaseCatalogue();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('html')).toHaveAttribute('data-model-revision', catalogue.sourceModelSha256);
    expect(manifestRequests).toContain(catalogue.sourceModelSha256);
    await expect(page.locator('#fallback')).toBeHidden();
  } finally {
    releaseCatalogue();
  }
});

test('verified campus segments reach Draco while the last segment is still downloading', async ({page, request}) => {
  await withoutPackagedTransport(page);
  const response = await request.get('/models/campus-parts.json');
  expect(response.ok()).toBe(true);
  const {parts} = await response.json();
  const last = parts.at(-1).compressed.path;
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route(url => url.pathname === last, async route => {
    await gate;
    await route.continue();
  });
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage;
    window.campusDecodeStarted = false;
    Worker.prototype.postMessage = function (message, ...args) {
      if (message?.type === 'decode') window.campusDecodeStarted = true;
      return post.call(this, message, ...args);
    };
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => window.campusDecodeStarted);
    await expect(page.locator('canvas')).not.toHaveAttribute('data-ready', 'true');
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('#fallback')).toBeHidden();
  } finally {
    release();
  }
});

test('a transient catalogue service error recovers without a manual reload', async ({page}) => {
  let requests = 0;
  await page.route('**/models/catalogue.json', route => {
    requests++;
    return requests === 1 ? route.fulfill({status:503,body:'Temporary outage'}) : route.continue();
  });
  await page.goto('/');
  await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true', {timeout:10000});
  expect(requests).toBeGreaterThanOrEqual(2);
  await expect(page.locator('#fallback')).toBeHidden();
});

test('desktop startup recovers from a temporary gateway page at the campus index', async ({page}) => {
  await withoutPackagedTransport(page);
  let indexRequests = 0;
  await page.route(url => url.pathname === '/models/campus-parts.json', route => {
    indexRequests++;
    if (indexRequests === 1) {
      return route.fulfill({
        status: 503,
        contentType: 'text/html',
        body: '<html>Temporary outage</html>',
      });
    }
    return route.continue();
  });
  await page.goto('/');
  await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true', {timeout: 10000});
  expect(indexRequests).toBe(2);
  await expect(page.locator('#fallback')).toBeHidden();
});

test.describe('touch startup', () => {
  test.use({viewport:{width:390, height:844}, hasTouch:true, isMobile:true});

  test('mobile fallback starts the verified mobile bytes directly from the packaged HTML', async ({page, request}) => {
    const {parts} = await (await request.get('/models/mobile-campus.json')).json();
    await expectPackagedTransfer(page, 'mobile', parts[0].compressed.path, '/models/mobile-campus.json');
  });

  test('a damaged mobile gzip retries only its corresponding raw segment', async ({page, request}) => {
    await page.addInitScript(() => Object.defineProperty(navigator, 'connection',
      {value:{effectiveType:'4g', downlink:10}}));
    const {parts,url} = await (await request.get('/models/mobile-campus.json')).json();
    const broken = parts.at(-1);
    const files = new Set([url,...parts.flatMap(part=>[part.compressed.path,part.path])]);
    const transfers = [];
    await page.route(target => files.has(target.pathname), async route => {
      const path = new URL(route.request().url()).pathname;
      transfers.push(path);
      if (path === broken.compressed.path) {
        await route.fulfill({contentType:'application/gzip',body:Buffer.from('invalid gzip bytes')});
      } else await route.continue();
    });
    await page.goto('/');
    await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
    await expect(page.locator('canvas')).toHaveAttribute('data-resource-profile','mobile');
    await expect(page.locator('canvas')).toHaveAttribute('data-campus-quality','full', {timeout:45000});
    expect(transfers.sort()).toEqual([...parts.map(part=>part.compressed.path),broken.path].sort());
    await expect(page.locator('#fallback')).toBeHidden();
  });

  test('mobile startup refreshes a descriptor carrying the previous model revision', async ({page, request}) => {
    await withoutPackagedTransport(page);
    const descriptor = await (await request.get('/models/mobile-campus.json')).json();
    const revisions = [];
    await page.route(url => url.pathname === '/models/mobile-campus.json', async route => {
      revisions.push(new URL(route.request().url()).searchParams.get('v'));
      if (revisions.length === 1) {
        await route.fulfill({json:{...descriptor, sourceModelSha256:'b'.repeat(64)}});
      } else await route.continue();
    });
    await page.goto('/');
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('canvas')).toHaveAttribute('data-resource-profile', 'mobile');
    expect(revisions).toEqual(Array(2).fill(descriptor.sourceModelSha256));
    await expect(page.locator('#fallback')).toBeHidden();
  });
});

test('an unavailable catalogue leaves a bounded recoverable state', async ({page}) => {
  const release = await hold(page, '**/models/catalogue.json');
  try {
    await page.clock.install();
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await page.clock.runFor(8500);
    await page.waitForTimeout(50);
    await page.clock.runFor(8500);
    await expect(page.locator('#fallback')).toBeVisible();
    await expect(page.locator('#retry')).toBeEnabled();
  } finally {await page.goto('about:blank'); release();}
});

test('download feedback follows received bytes without moving the loading pill', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.addInitScript(() => {
    const original = window.fetch;
    window.fetch = async (input, options) => {
      const response = await original(input, options);
      if (!String(input).endsWith('.glb.gz') || !String(input).includes('campus-low-bandwidth-')) return response;
      // Vite may decode the gzip envelope through HTTP before fetch resolves.
      const decoded = response.headers.get('Content-Encoding') === 'gzip'
        ? response : new Response(response.body.pipeThrough(new DecompressionStream('gzip')));
      const data = new Uint8Array(await decoded.arrayBuffer());
      let start = 0;
      return new Response(new ReadableStream({
        start(controller) {
          window.sendOverview = fraction => {
            const end = Math.ceil(fraction * data.length);
            controller.enqueue(data.subarray(start, end));
            start = end;
            if (end === data.length) controller.close();
          };
        },
      }));
    };
  });
  await page.goto('/', {waitUntil:'domcontentloaded'});
  const progress = page.getByRole('progressbar', {name:'加载3D地图'});
  await page.waitForFunction(() => typeof window.sendOverview === 'function');
  await expect(progress).not.toHaveAttribute('aria-valuenow', /.+/);
  await page.evaluate(() => document.fonts.ready);
  const initial = await progress.boundingBox();
  for (const percent of [7,52,99]) {
    await page.evaluate(value => window.sendOverview(value / 100), percent);
    await expect(progress).toHaveAttribute('aria-valuenow', String(percent));
    await expect(progress).toContainText(percent + '%');
    await expect(page.locator('#loading-arc')).toHaveAttribute('stroke-dashoffset', String(100 - percent));
    expect(await progress.boundingBox()).toEqual(initial);
  }
  await page.evaluate(() => window.sendOverview(1));
  await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
  await expect(progress).toBeHidden();
});

async function delayRequest(page, pattern = navigationAsset) {
  let proceed;
  const waiting = new Promise(resolve => { proceed = resolve; });
  await page.route(pattern, async route => {
    await waiting;
    await route.continue();
  });
  return proceed;
}

for (const profile of ['desktop', 'mobile']) {
  test.describe(profile + ' direct exterior', () => {
    if (profile === 'mobile') test.use({viewport: {width: 390, height: 844}, hasTouch: true, isMobile: true});
    test('a cover label can open a facade while the campus is still downloading', async ({page}) => {
      const release = await delayRequest(page);
      const facade = /\/models\/details\/mar-exterior-[a-f0-9]+\.glb(?:\.gz)?$/;
      const releaseFacade = await delayRequest(page, facade);
      const decoders = [];
      page.on('request', request => {
        const path = new URL(request.url()).pathname;
        if (path.startsWith('/draco/')) decoders.push(path);
      });
      try {
        await page.goto('/', {waitUntil:'domcontentloaded'});
        const label = page.locator('#labels [data-code="MAR"]');
        await expect(label).toBeVisible();
        await expect(page.locator('#loading')).toBeVisible();
        await expect(page.locator('#zoom-in')).toBeDisabled();
        await expect(page.locator('canvas')).toBeAttached();
        expect(decoders).toEqual([]);
        const transfer = page.waitForRequest(facade);
        if (profile === 'mobile') await label.tap();
        else await label.click();
        await transfer;
        await expect.poll(() => decoders.slice().sort()).toEqual([
          '/draco/draco_decoder.wasm', '/draco/draco_wasm_wrapper.js',
        ]);
        releaseFacade();
        await expect(page).toHaveURL(/#MAR$/);
        const canvas = page.locator('canvas');
        await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-MAR');
        await expect(canvas).not.toHaveAttribute('data-ready','true');
        await expect(page.locator('#loading')).toBeHidden();
        await expect(page.locator('#gallery-dialog')).toBeHidden();
        release();
        await expect(canvas).toHaveAttribute('data-ready','true');
        await expect(canvas).toHaveAttribute('data-campus-details','MAR');
        await expect(label).toHaveCount(1);
        await expect(page).toHaveURL(/#MAR$/);
        expect(decoders).toHaveLength(2);
      } finally { releaseFacade(); release(); }
    });

    test('the real facade works before the street and keeps the camera on arrival', async ({page}) => {
      const release = await delayRequest(page);
      const errors = [], requests = [];
      page.on('pageerror', error => errors.push(error.message));
      page.on('request', request => {
        const {pathname} = new URL(request.url());
        if (pathname.startsWith('/models/details/') && pathname.includes('-exterior-')) requests.push(pathname);
      });
      try {
        await page.goto('/#SAR', {waitUntil: 'domcontentloaded'});
        const canvas = page.locator('#canvas-container canvas');
        await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-SAR');
        await expect(canvas).toHaveAttribute('data-resource-profile', profile);
        await expect(canvas).not.toHaveAttribute('data-ready', 'true');
        await expect(page.locator('#loading')).toBeHidden();
        await expect(page.locator('#context-toggle')).toBeDisabled();
        await expect(page.locator('#zoom-in')).toBeEnabled();
        await expect(page.locator('#interior-view')).toBeDisabled();
        const bearing = () => page.locator('#north svg').evaluate(svg =>
          Number(svg.style.transform.match(/rotate\(([-.\d]+)deg\)/)?.[1]));
        const start = await bearing();
        const box = await canvas.boundingBox();
        await page.mouse.move(box.x + box.width * .42, box.y + box.height * .31);
        await page.mouse.down();
        await page.mouse.move(box.x + box.width * .56, box.y + box.height * .31, {steps: 10});
        await page.mouse.up();
        await expect.poll(async () => Math.abs((await bearing()) - start)).toBeGreaterThan(8);
        const distance = (a,b) => Math.abs((a - b + 540) % 360 - 180);
        await expect.poll(async () => {
          const before = await bearing();
          await page.waitForTimeout(140);
          return distance(before, await bearing());
        }).toBeLessThan(.2);
        const rotated = await bearing();
        if (profile === 'mobile') await page.locator('#detail-disclosure').click();
        const preview = await page.locator('#detail-preview').elementHandle();
        release();
        await expect(canvas).toHaveAttribute('data-local-street', 'SAR');
        await expect(canvas).toHaveAttribute('data-ready', 'true');
        await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-SAR');
        expect(distance(rotated, await bearing())).toBeLessThan(1);
        expect(await preview.evaluate(node => node.isConnected)).toBe(true);
        if (profile === 'mobile') await expect(page.locator('#detail-disclosure')).toHaveAttribute('aria-expanded', 'true');
        await expect(page.locator('#interior-view')).toBeEnabled();
        await expect(page.locator('#context-toggle')).toBeEnabled();
        expect(requests).toHaveLength(1);
        expect(requests[0]).toMatch(/\/sar-exterior-[a-f0-9]+\.glb(\.gz)?$/);
        expect(errors).toEqual([]);
      } finally { release(); }
    });
  });
}

for (const [width, height, touch] of [[390, 844, true], [667, 375, true], [1440, 900, false]]) {
  test.describe(`overview at ${width}x${height}`, () => {
    test.use({viewport:{width, height}, hasTouch:touch, isMobile:touch});

    test('the first 3D frame keeps the visible preview labels in place', async ({page}) => {
      const release = await delayRequest(page);
      const releaseFont = await delayRequest(page, /\/Roboto-latin-variable-[\w-]+\.woff2$/);
      try {
        await page.goto('/', {waitUntil:'domcontentloaded'});
        await expect(page.locator('#labels button:visible').first()).toBeVisible();
        await expect(page.locator('.loading-status')).toBeVisible();
        const canvas = page.locator('#canvas-container canvas');
        const heading = () => page.locator('#north svg').evaluate(svg => svg.style.transform);
        const initialBearing = await heading();
        expect(initialBearing).toBe(width <= height ? "rotate(16.7deg)" : "rotate(-35deg)");
        const preview = await canvas.evaluate(canvas => {
          const status = document.querySelector('.loading-status').getBoundingClientRect();
          const labels = () => [...document.querySelectorAll('#labels button[data-code]')].flatMap(button => {
            const box = button.getBoundingClientRect();
            if (!box.width || !box.height || getComputedStyle(button).visibility !== 'visible') return [];
            const overStatus = box.left < status.right && box.right > status.left &&
              box.top < status.bottom && box.bottom > status.top;
            return [{name:button.innerText, x:box.x, y:box.y, width:box.width, overStatus}];
          }).sort((a, b) => a.name.localeCompare(b.name));

          // The viewer queues its first render before marking the canvas ready.
          window.firstFrameLabels = new Promise(resolve => {
            const observer = new MutationObserver(() => {
              if (canvas.dataset.ready !== 'true') return;
              observer.disconnect();
              requestAnimationFrame(() => resolve(labels()));
            });
            observer.observe(canvas, {attributes:true, attributeFilter:['data-ready']});
          });
          return labels();
        });
        // Exercise a cold start with visible fallback text before the font arrives.
        expect(await page.evaluate(() => document.fonts.check('700 11px Roboto', 'MAR'))).toBe(false);
        releaseFont();
        const loaded = await page.evaluate(async () =>
          (await document.fonts.load('700 11px Roboto', 'MAR')).length);
        expect(loaded).toBeGreaterThan(0);
        release();
        await expect(canvas).toHaveAttribute('data-ready', 'true');
        const firstFrame = await page.evaluate(() => window.firstFrameLabels);
        expect(await heading()).toBe(initialBearing);
        // A label previously covered by the loading status may now appear.
        const names = preview.map(label => label.name);
        const visible = firstFrame.filter(label => !label.overStatus || names.includes(label.name));
        if (width === 390) {
          expect(names).toContain("MAR");
          expect(names).toContain("OLD");
          expect(names.length).toBeGreaterThanOrEqual(9);
        }
        expect(names.length).toBeGreaterThan(1);
        expect(visible.map(label => label.name)).toEqual(names);
        for (const [i, label] of visible.entries()) {
          const shift = Math.hypot(label.x - preview[i].x, label.y - preview[i].y);
          expect(shift, label.name).toBeLessThanOrEqual(1);
          expect(label.width, label.name).toBe(preview[i].width);
        }
      } finally { releaseFont(); release(); }
    });
  });
}

test.describe('phone overview', () => {
  test.use({viewport:{width:390, height:844}, hasTouch:true, isMobile:true});

  test('rotating a phone reframes only an untouched overview', async ({page}) => {
    const bearing = () => page.locator('#north svg').evaluate(svg => svg.style.transform);
    await page.goto('/', {waitUntil:'domcontentloaded'});
    const canvas = page.locator('#canvas-container canvas');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    await expect.poll(bearing).toBe('rotate(16.7deg)');
    await page.setViewportSize({width:844,height:390});
    await expect.poll(bearing).toBe('rotate(-35deg)');
    const box = await canvas.boundingBox();
    const x = box.x + box.width * .5, y = box.y + box.height * .3;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+90,y,{steps:12});
    await page.mouse.up();
    await expect.poll(bearing).not.toBe('rotate(-35deg)');
    await expect.poll(async () => {
      const before = await bearing();
      await page.waitForTimeout(150);
      return before === await bearing();
    }).toBe(true);
    const manual = await bearing();
    await page.setViewportSize({width:390,height:844});
    await expect.poll(async () => (await canvas.boundingBox()).height).toBeGreaterThan(550);
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    expect(await bearing()).toBe(manual);
  });

  test('a phone turn during a paused animation frame keeps the last manual bearing', async ({page}) => {
    // Simulate missing frames between the last drag and an orientation change.
    // Let resize events and media queries run on the native browser clock.
    await page.addInitScript(() => {
      const frame = requestAnimationFrame.bind(window);
      let paused = false;
      window.requestAnimationFrame = callback => frame(function run(time) {
        if (paused) frame(run);
        else callback(time);
      });
      window.pauseAfterPaint = () => new Promise(resolve => frame(() => { paused = true; resolve(); }));
      window.resumePaint = () => { paused = false; };
    });
    await page.setViewportSize({width:844, height:390});
    await page.goto('/');
    const canvas = page.locator('#canvas-container canvas');
    await expect(canvas).toHaveAttribute('data-ready','true');
    const bearing = () => page.locator('#north svg').evaluate(svg => svg.style.transform);
    const before = await bearing();
    const box = await canvas.boundingBox();
    const x = box.x + box.width * .5, y = box.y + box.height * .3;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+100,y,{steps:4});
    await page.mouse.up();
    await page.evaluate(() => window.pauseAfterPaint());
    const manual = await bearing();
    expect(manual).not.toBe(before);
    await page.setViewportSize({width:390, height:844});
    await expect.poll(async () => (await canvas.boundingBox()).height).toBeGreaterThan(550);
    await page.evaluate(() => window.resumePaint());
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    expect(await bearing()).toBe(manual);
  });

  test('a partially downloaded cover never shows floating labels', async ({page}) => {
    const resumeMap = await delayRequest(page);
    const resumeCover = await delayRequest(page, /\/assets\/campus-portrait-[\w-]+\.webp$/);
    // Browsers may learn a WebP's dimensions after reading just its header.
    await page.addInitScript(() => {
      for (const [key, value] of Object.entries({naturalWidth:384, naturalHeight:800})) {
        const get = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, key).get;
        Object.defineProperty(HTMLImageElement.prototype, key, {get() {
          return this.classList.contains('loading-preview') && !this.complete ? value : get.call(this);
        }});
      }
    });
    try {
      await page.goto('/', {waitUntil:'domcontentloaded'});
      await expect(page.locator('html')).toHaveAttribute('data-model-revision', /[a-f0-9]{64}/);
      await expect(page.locator('.loading-preview')).toHaveJSProperty('complete', false);
      await expect(page.locator('#labels button:visible')).toHaveCount(0);
      resumeCover();
      await expect(page.locator('#labels [data-code="MAR"]')).toBeVisible();
      await expect(page.locator('.loading-preview')).toHaveJSProperty('complete', true);
    } finally { resumeCover(); resumeMap(); }
  });

  test('a constrained phone gives the interactive map priority over the outer blocks', async ({page}) => {
    await page.addInitScript(() => Object.defineProperty(navigator, 'connection', {
      value:{effectiveType:'4g', downlink:1.6},
    }));
    const release = await delayRequest(page);
    const requests = [];
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (districtAsset.test(path) || path === '/environment/london-district.json') requests.push(path);
    });
    try {
      await page.goto('/', {waitUntil:'domcontentloaded'});
      const canvas = page.locator('canvas');
      await expect(canvas).toBeAttached();
      await expect(page.locator('#labels [data-code="MAR"]')).toBeVisible();
      expect(requests).toEqual([]);
      release();
      await expect(canvas).toHaveAttribute('data-ready', 'true');
      await expect(canvas).toHaveAttribute('data-district-ready', 'true');
      expect(requests).toEqual([expect.stringMatching(districtAsset)]);
    } finally { release(); }
  });

  test('the first view can include the district without downloading detail decoders', async ({page}) => {
    const release = await delayRequest(page);
    const paths = [];
    page.on('request', request => paths.push(new URL(request.url()).pathname));
    await page.addInitScript(() => {
      Object.defineProperty(navigator, 'connection', {value:{effectiveType:'4g', downlink:10}});
      const fetchResource = window.fetch;
      window.fetch = function(input, options) {
        if (input === '/gallery-manifest.json')
          window.galleryAfterFrame = Boolean(document.querySelector('canvas[data-ready="true"]'));
        return fetchResource.call(this, input, options);
      };
    });
    try {
      await page.goto('/', {waitUntil:'domcontentloaded'});
      const canvas = page.locator('canvas');
      await expect(canvas).toHaveAttribute('data-district-ready', 'true');
      await expect(canvas).not.toHaveAttribute('data-ready', 'true');
      await expect(page.locator('#labels [data-code="MAR"]')).toBeVisible();
      expect(paths.filter(path => path.startsWith('/draco/') || path === '/gallery-manifest.json')).toEqual([]);
      release();
      await expect(canvas).toHaveAttribute('data-ready', 'true');
      await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /[a-f0-9]{64}/);
      expect(await page.evaluate(() => window.galleryAfterFrame)).toBe(true);
      expect(paths.filter(path => districtAsset.test(path))).toHaveLength(1);
      expect(paths).not.toContain('/environment/london-district.json');
      expect(paths.filter(path => path === '/gallery-manifest.json')).toHaveLength(1);
      await page.locator('#labels [data-code="MAR"]').tap();
      await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-MAR');
      expect(paths.filter(path => path.startsWith('/draco/')).sort()).toEqual([
        '/draco/draco_decoder.wasm', '/draco/draco_wasm_wrapper.js',
      ]);
    } finally { release(); }
  });

  test('a damaged district pack falls back to the original streets once', async ({page}) => {
    const paths = [];
    page.on('request', request => paths.push(new URL(request.url()).pathname));
    await page.route(districtAsset, route => route.fulfill({body:'truncated'}));
    await page.goto('/', {waitUntil:'domcontentloaded'});
    const canvas = page.locator('canvas');
    await expect(canvas).toHaveAttribute('data-district-ready', 'true');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    expect(paths.filter(path => districtAsset.test(path))).toHaveLength(1);
    expect(paths.filter(path => path === '/environment/london-district.json')).toHaveLength(1);
    await expect(page.locator('#fallback')).toBeHidden();
  });

  test('an unavailable district still leaves the campus and its controls usable', async ({page}) => {
    await page.route(districtAsset, route => route.abort());
    await page.route('**/london-district.json', route => route.abort());
    await page.goto('/', {waitUntil:'domcontentloaded'});
    const canvas = page.locator('canvas');
    await expect(canvas).toHaveAttribute('data-district-ready', 'fallback');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    await page.locator('#context-toggle').tap();
    await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.locator('#fallback')).toBeHidden();
  });
});

test('a touch starting on the portrait image selects its building exactly once after 3D takes over', async ({browser,browserName,baseURL}) => {
  test.skip(browserName !== 'chromium', 'Separate touch start and end require the Chromium input protocol');
  const context = await browser.newContext({baseURL,viewport:{width:384,height:800}, hasTouch:true, isMobile:true});
  const page = await context.newPage();
  const release = await delayRequest(page);
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    const label = page.locator('#labels [data-code="MAR"]');
    await expect(label).toBeVisible();
    const {x,y,width,height} = await label.boundingBox();
    await page.evaluate(() => {
      window.selections = 0;
      document.querySelector('#labels').addEventListener('click', () => {window.selections++;});
    });
    const touch = await context.newCDPSession(page);
    await touch.send('Input.dispatchTouchEvent', {type:'touchStart',touchPoints:[{x:x+width/2,y:y+height/2}]});
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
    await touch.send('Input.dispatchTouchEvent', {type:'touchEnd',touchPoints:[]});
    await expect(page).toHaveURL(/#MAR$/);
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR');
    expect(await page.evaluate(() => window.selections)).toBe(1);
  } finally { release(); await context.close(); }
});

test('the first 3D frame keeps focus on the same building after rotating the preview', async ({page}) => {
  const release = await delayRequest(page);
  try {
    await page.setViewportSize({width:390,height:844});
    await page.goto('/', {waitUntil:'domcontentloaded'});
    const label = page.locator('#labels [data-code="MAR"]');
    await expect(label).toBeVisible();
    const narrow = await label.boundingBox();
    await page.setViewportSize({width:1440,height:900});
    await expect.poll(() => label.evaluate(button => button.getBoundingClientRect().x)).toBeGreaterThan(narrow.x + 250);
    await label.focus();
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
    await expect(label).toHaveCount(1);
    await expect(label).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/#MAR$/);
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-MAR');
  } finally { release(); }
});

test('navigation during startup cancels the obsolete detail and retains the final selection', async ({page}) => {
  const release = await delayRequest(page);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  let releaseOld;
  const pending = new Promise(resolve => { releaseOld = resolve; });
  const wasRequested = page.waitForRequest(/\/models\/details\/old-exterior-/);
  await page.route(/\/models\/details\/old-exterior-/, async route => {
    await pending;
    await route.continue();
  });
  try {
    await page.goto('/#OLD', {waitUntil: 'domcontentloaded'});
    await wasRequested;
    await page.locator('#overview').click();
    await expect(page.locator('#loading')).toBeVisible();
    await page.locator('.building-row[data-code="MAR"]').click();
    const canvas = page.locator('#canvas-container canvas');
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-MAR');
    await expect(canvas).not.toHaveAttribute('data-ready', 'true');
    releaseOld();
    await page.locator('#overview').click();
    await expect(canvas).not.toHaveAttribute('data-detail-ready', /exterior-/);
    await expect(page.locator('#loading')).toBeVisible();
    await page.locator('.building-row[data-code="MAR"]').click();
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-MAR');
    release();
    await expect(canvas).toHaveAttribute('data-local-street', 'MAR');
    await expect(canvas).toHaveAttribute('data-campus-details', 'MAR');
    await expect(page).toHaveURL(/#MAR$/);
    await expect(page.locator('#fallback')).toBeHidden();
    expect(errors).toEqual([]);
  } finally { releaseOld(); release(); }
});

test('a failed early detail leaves a usable base building and a genuine retry', async ({page}) => {
  const release = await delayRequest(page);
  let broken = true;
  await page.route(/\/models\/details\/sar-exterior-/, route => broken ? route.abort() : route.continue());
  try {
    await page.goto('/#SAR', {waitUntil: 'domcontentloaded'});
    const retry = page.locator('#detail-quality-retry');
    await expect(retry).toBeVisible();
    release();
    const canvas = page.locator('#canvas-container canvas');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    await expect(canvas).toHaveAttribute('data-local-street', 'SAR');
    await expect(canvas).not.toHaveAttribute('data-detail-ready', 'exterior-SAR');
    await expect(page.locator('#fallback')).toBeHidden();
    await expect(page.locator('#loading')).toBeHidden();
    broken = false;
    await retry.click();
    await expect(canvas).toHaveAttribute('data-detail-ready', 'exterior-SAR');
    await expect(retry).toBeHidden();
  } finally { release(); }
});
