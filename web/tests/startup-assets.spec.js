import {test, expect} from '@playwright/test';

const path = '/?test=rollout#OLD';
function countLoads(page) {
  let loads = 0;
  page.on('request', request => { if (request.resourceType() === 'document') loads++; });
  return () => loads;
}
const missing = route => route.fulfill({status: 404, body: 'Not found'});

for (const [pattern, count] of [
  [/^\/assets\/index-[\w-]+\.js$/, 2],
  [/^\/assets\/viewer-[\w-]+\.js$/, 2],
  [/^\/assets\/campus-decoder-[\w-]+\.js$/, 2],
]) test('one startup recovery for ' + pattern, async ({page}) => {
  const loads = countLoads(page);
  let failed = 0;
  await page.route(url => pattern.test(url.pathname), route => {
    if (loads() > 1 || new URL(route.request().url()).search) return route.continue();
    failed++;
    return missing(route);
  });
  await page.goto(path, {waitUntil: 'commit'});
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD', {timeout: 45000});
  await expect(page.locator('.masthead')).toHaveCSS('display', 'flex');
  expect(failed).toBeGreaterThan(0);
  expect(loads()).toBe(count);
  expect(page.url().endsWith(path)).toBe(true);
});

test('a stale edge catches up before the single reload and keeps the building URL', async ({page}) => {
  const loads = countLoads(page);
  const html = await (await page.request.get('/')).text();
  const stale = html.replace(/\/assets\/index-[\w-]+\.js/g, '/assets/index-retired.js');
  expect(stale).not.toBe(html);
  let probes = 0;
  await page.route('**/assets/index-retired.js', missing);
  await page.route(url => url.pathname === '/', route => {
    const probe = route.request().resourceType() === 'fetch';
    if (probe) ++probes;
    return route.fulfill({contentType:'text/html', body:probes < 2 ? stale : html});
  });
  await page.goto(path, {waitUntil:'commit'});
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:45000});
  expect(probes).toBe(2);
  expect(loads()).toBe(2);
  expect(page.url().endsWith(path)).toBe(true);
  expect(await page.evaluate(() => sessionStorage.getItem('lsemap-startup-reload'))).toBeNull();
});

test('a published page recovers when its script reaches the edge late', async ({page}) => {
  const loads = countLoads(page);
  let checks = 0;
  const entry = url => /^\/assets\/index-[\w-]+\.js$/.test(url.pathname);
  await page.route(entry, route => {
    if (route.request().method() === 'HEAD') {
      if (++checks === 1) return route.fulfill({status:200,contentType:'text/html',body:''});
    }
    return checks < 2 ? missing(route) : route.continue();
  });
  await page.goto(path, {waitUntil:'commit'});
  await expect(page.locator('#retry')).toBeVisible();
  await expect.poll(() => checks).toBe(1);
  expect(loads()).toBe(2);
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:45000});
  expect(checks).toBe(2);
  expect(loads()).toBe(3);
  expect(page.url().endsWith(path)).toBe(true);
});

test('a retired viewer waits for the current HTML even if its new entry is late', async ({page}) => {
  const loads = countLoads(page);
  const html = await (await page.request.get('/')).text();
  const entry = html.match(/src="(\/assets\/index-[\w-]+\.js)"/)[1];
  const bundle = await (await page.request.get(entry)).text();
  const retired = text => text.replaceAll(entry,'/assets/index-obsolete.js')
    .replaceAll(/viewer-[\w-]+\.js/g,'viewer-obsolete.js');
  let probes = 0, checks = 0;
  await page.route('**/assets/viewer-obsolete.js', missing);
  await page.route('**/assets/index-obsolete.js', route =>
    route.fulfill({contentType:'application/javascript',body:retired(bundle)}));
  await page.route('**/runtime/release.json', route => loads() === 1
    ? route.fulfill({json:{entryScript:'/assets/index-obsolete.js'}}) : route.continue());
  await page.route(url => url.pathname === '/', route => {
    if (route.request().resourceType() === 'fetch') ++probes;
    return route.fulfill({contentType:'text/html',body:probes < 2 ? retired(html) : html});
  });
  await page.route(url => url.pathname === entry, route => {
    if (route.request().method() === 'HEAD' && ++checks === 1) return missing(route);
    return route.continue();
  });
  await page.goto(path,{waitUntil:'commit'});
  await expect.poll(loads).toBe(2);
  await expect(page.locator('#retry')).toBeVisible();
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:45000});
  expect(probes).toBe(3);
  expect(checks).toBe(2);
  expect(loads()).toBe(3);
  expect(page.url().endsWith(path)).toBe(true);
});

test('a late viewer from the same release can recover without replacing the building URL', async ({page}) => {
  const loads = countLoads(page);
  let checks = 0;
  await page.route(url => /^\/assets\/viewer-[\w-]+\.js$/.test(url.pathname), route => {
    if (route.request().method() === 'HEAD') checks++;
    return checks ? route.continue() : missing(route);
  });
  await page.goto(path,{waitUntil:'commit'});
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:45000});
  expect(checks).toBe(1);
  expect(loads()).toBe(3);
  expect(page.url().endsWith(path)).toBe(true);
});

test('an unavailable CSS path cannot delay the map shell or force a reload', async ({page}) => {
  const loads = countLoads(page);
  const styles = [];
  await page.route(/\.css(\?|$)/, route => {
    styles.push(route.request().url());
    return missing(route);
  });
  await page.goto(path, {waitUntil: 'commit'});
  await expect(page.locator('.masthead')).toHaveCSS('display', 'flex');
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD', {timeout:45000});
  expect(styles).toEqual([]);
  expect(loads()).toBe(1);
  expect(page.url().endsWith(path)).toBe(true);
});

test('a tab with the previous stylesheet recovery can still find the current CSS', async ({request}) => {
  const html = await (await request.get('/')).text();
  const href = html.match(/href="(\/assets\/index-[\w-]+\.css)"/)?.[1];
  expect(href).toBeTruthy();
  const response = await request.get(href + '?retry=2');
  expect(response.ok()).toBe(true);
  expect(response.headers()['content-type']).toContain('text/css');
  const styles = await response.text();
  expect(styles).toContain('.masthead');
  expect(html).toContain('<style data-href="' + href + '">' + styles + '</style>');
});

test('a successful header and a failing script cannot cause a reload loop', async ({page}) => {
  const loads = countLoads(page);
  let checks = 0;
  await page.route(url => /^\/assets\/index-[\w-]+\.js$/.test(url.pathname), route => {
    if (route.request().method() !== 'HEAD') return missing(route);
    ++checks;
    return route.fulfill({status:200,contentType:'application/javascript',body:''});
  });
  await page.goto(path, {waitUntil:'commit'});
  await expect.poll(loads,{timeout:12000}).toBe(3);
  await expect(page.locator('#retry')).toBeVisible();
  await page.waitForTimeout(2200);
  expect(loads()).toBe(3);
  expect(checks).toBe(1);
});

for (const denied of [false, true]) test('no loop with persistent asset failure, storage denied ' + denied, async ({page}) => {
  if (denied) await page.addInitScript(() => Object.defineProperty(window, 'sessionStorage', {
    get() { throw new DOMException('Storage disabled', 'SecurityError'); },
  }));
  const loads = countLoads(page);
  await page.route(url => /^\/assets\/(?:index|viewer)-[\w-]+\.js$/.test(url.pathname), missing);
  await page.goto(path);
  await expect.poll(loads).toBe(denied ? 1 : 2);
  await expect(page.locator('#retry')).toBeVisible();
  await expect(page.locator('#loading')).toBeHidden();
  await page.waitForTimeout(1100);
  expect(loads()).toBe(denied ? 1 : 2);
  await page.unrouteAll();
  await page.locator('#retry').click();
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD', {timeout:45000});
  expect(page.url().endsWith(path)).toBe(true);
});

test('runtime failures keep manual retry and a ready map ignores late chunk errors', async ({page}) => {
  const loads = countLoads(page);
  let outage = true;
  await page.route(url => url.pathname.endsWith('/models/catalogue.json'), route =>
    outage ? route.fulfill({status: 503}) : route.continue());
  await page.route('**/*.webp', missing);
  await page.goto(path);
  await expect(page.locator('#fallback')).toBeVisible();
  await page.waitForTimeout(1200);
  expect(loads()).toBe(1);
  outage = false;
  await page.locator('#retry').click();
  await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true', {timeout: 45000});
  await expect(page.locator('meta[name="lse-module-viewer"]')).toHaveAttribute('content', /^\/assets\/viewer-[\w-]+\.js$/);
  await page.evaluate(() => dispatchEvent(new CustomEvent("lse:moduleError", {detail:"viewer"})));
  await page.waitForTimeout(1200);
  expect(loads()).toBe(1);
});
