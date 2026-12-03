import {test, expect} from '@playwright/test';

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

test('desktop launch starts verified segments directly from the packaged HTML', async ({page,request}) => {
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
  await page.route('**/environment/london-district.json', async route => {
    await gate;
    await route.continue();
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('canvas')).not.toHaveAttribute('data-district-ready', 'true');
    await expect(page.locator('#context-toggle')).toBeEnabled();
    release();
    await expect(page.locator('canvas')).toHaveAttribute('data-district-ready', 'true');
    await page.locator('#context-toggle').click();
    await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.locator('#fallback')).toBeHidden();
    expect(errors).toEqual([]);
  } finally {
    release();
  }
});

test('campus and decoder bytes start while the renderer module is still loading', async ({page}) => {
  let releaseRenderer;
  const holdRenderer = new Promise(resolve => { releaseRenderer = resolve; });
  await page.route(/\/assets\/viewer-[^/]+\.js$/, async route => {
    await holdRenderer;
    await route.continue();
  });
  const transfer = page.waitForRequest(request => /\/models\/campus-\d+-.*\.bin(?:\.gz)?$/.test(request.url()));
  const decoderRequests = new Map([
    ['/draco/draco_wasm_wrapper.js', 0],
    ['/draco/draco_decoder.wasm', 0],
  ]);
  page.on('request', request => {
    const {pathname} = new URL(request.url());
    if (decoderRequests.has(pathname)) decoderRequests.set(pathname, decoderRequests.get(pathname) + 1);
  });
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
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

  test('mobile launch starts the verified mobile bytes directly from the packaged HTML', async ({page, request}) => {
    const {parts} = await (await request.get('/models/mobile-campus.json')).json();
    await expectPackagedTransfer(page, 'mobile', parts[0].compressed.path, '/models/mobile-campus.json');
  });

  test('a damaged mobile gzip retries only its corresponding raw segment', async ({page, request}) => {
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
