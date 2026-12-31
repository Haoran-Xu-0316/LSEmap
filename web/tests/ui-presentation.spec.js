import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';

const {buildings} = JSON.parse(await readFile('web/tools/building-metadata.json', 'utf8'));
test('street views clear distant roof tags and restore them in the overview', async ({page}) => {
  await page.setViewportSize({width: 1360, height: 760});
  await page.goto('/');
  const search = page.getByRole('searchbox');
  const visibleLabels = page.locator('.map-label:visible');
  await expect(visibleLabels.first()).toBeVisible({timeout: 45000});
  for (const [query, title] of [['白马酒吧', 'Ye Old White Horse'], ['圣克莱门特巷', 'St Clement’s Lane']]) {
    await search.fill(query);
    await expect(page.locator('[data-landmark][data-exact]')).toBeEnabled();
    await search.press('Enter');
    await expect(page.locator('#view-mode')).toHaveText(title);
    await expect(page.locator('.building-row').first()).toHaveAttribute('aria-current', 'location');
    await expect(page.locator('#labels-toggle')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'true');
    await expect(visibleLabels).toHaveCount(0);
    await page.locator('#overview').click();
    await expect(page.locator('#view-mode')).toHaveText('校园全景');
    await expect(visibleLabels.first()).toBeVisible();
  }
});

test('a selected street keeps a compact result and a stable full-width canvas', async ({page}) => {
  await page.setViewportSize({width: 1360, height: 760});
  await page.goto('/');
  const search = page.getByRole('searchbox');
  const sidebar = page.locator('#sidebar');
  const canvas = page.locator('canvas').first();
  const result = page.locator('[data-landmark="ckk-forecourt"]');
  await search.fill('CKK forecourt');
  await expect(result).toBeEnabled({timeout: 45000});
  await search.press('Enter');
  await expect(result).toHaveAttribute('aria-current', 'location');
  await expect(page.locator('#view-mode')).toHaveText('CKK前庭');
  await expect(canvas).toBeFocused();
  const visibleWidth = () => canvas.evaluate(el => el.getBoundingClientRect().width);
  await expect.poll(visibleWidth).toBe(1360);
  const panel = await sidebar.boundingBox();
  expect(panel.height).toBeLessThan(200);
  expect(panel.height).toBeGreaterThan(100);
  expect(await page.evaluate(({x, y}) => document.elementFromPoint(x + 80, y + 300)?.closest('.stage') != null, panel)).toBe(true);
  await page.locator('#clear-search').click();
  await expect(page.locator('.building-row')).toHaveCount(buildings.length);
  const list = page.locator('#building-list');
  expect(await list.evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true);
  await search.fill('OLD');
  await expect(page.locator('.building-row[data-code="OLD"]')).toBeVisible();
  expect(await visibleWidth()).toBe(1360);
  await search.press('Enter');
  await expect(page).toHaveURL(/#OLD$/);
  await expect(page.locator('#detail-panel')).toBeVisible();
  await expect.poll(visibleWidth).toBeLessThan(1360);
});

for(const width of [1440,724,390])test(`clean glass interface at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:900});
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.goto('/');
 if(width<=700)await page.locator('#index-toggle').click();
 await expect(page.locator('.building-row')).toHaveCount(buildings.length);
 await expect(page.locator('#detail-filter,.model-state,.interior-hint')).toHaveCount(0);
 const search=page.getByRole('searchbox',{name:'搜索楼名、代码或地址'});
 for(const term of ['Marshall Building','MAR','44 Lincoln’s Inn Fields']){
  await search.fill(term);
  const match=page.locator('.building-row').filter({hasText:'Marshall Building'});
  await expect(match).toHaveCount(1);
  await expect(page.locator('.building-row')).not.toHaveCount(buildings.length);
 }
 await search.fill('CBG');
 await expect(page.locator('.building-row')).toHaveCount(1);
 await page.locator('.building-row').click();
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-CBG',{timeout:60000});
 await expect(page.locator('.detail-quality')).toBeHidden();
 await expect(page.locator('#exterior-view')).toBeVisible();
 await expect(page.locator('#interior-view')).toBeVisible();
 const fonts=await page.evaluate(async()=>{
   await document.fonts.ready;
   return performance.getEntriesByType('resource')
     .filter(entry=>entry.name.includes('/Roboto-')).map(entry=>new URL(entry.name).pathname);
 });
 expect(fonts).toEqual([expect.stringMatching(/\/Roboto-latin-variable(?:-[\w-]+)?\.woff2$/)]);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:`result/web/ui-polish/glass-${width}.png`});
 expect(errors).toEqual([]);
});

test("camera motion keeps the controls legible and restores the glass after inertia", async ({page}) => {
  await page.goto('/');
  await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
  const controls = page.locator('.brand, .masthead nav, .map-toolbar, .north');
  const filters = () => controls.evaluateAll(nodes => nodes.map(node => getComputedStyle(node).backdropFilter));
  await expect.poll(filters).toEqual(Array(4).fill(expect.stringContaining('blur(')));
  const glass = await filters();
  const canvas = page.locator('canvas');
  const box = await canvas.boundingBox();
  const sizes = () => canvas.evaluate(node => [node.width, node.height]);
  const original = await sizes();
  const movingParts = page.locator('.map-label:not([hidden]), .north svg');
  const layerHints = () => movingParts.evaluateAll(nodes => nodes.map(node => getComputedStyle(node).willChange));
  const start = box.x + box.width * .38;
  await page.mouse.move(start, box.height * .67);
  await page.mouse.down();
  await expect.poll(filters).toEqual(glass);
  const during = await page.evaluate(async () => {
    const canvas = document.querySelector('canvas');
    const rect = canvas.getBoundingClientRect();
    for (let frame = 1; frame <= 10; frame++) {
      await new Promise(requestAnimationFrame);
      canvas.dispatchEvent(new PointerEvent('pointermove', {
        pointerId:1, pointerType:'mouse', isPrimary:true, bubbles:true, buttons:1, button:-1,
        clientX:rect.x + rect.width * .38 + frame * 9, clientY:rect.height * .67,
      }));
    }
    const styles = (selector, property) =>
      Array.from(document.querySelectorAll(selector), node => getComputedStyle(node)[property]);
    return {
      glass: styles('.brand, .masthead nav, .map-toolbar, .north', 'backdropFilter'),
      compass: styles('.north svg', 'willChange'),
      labels: styles('.map-label:not([hidden])', 'willChange'),
    };
  });
  await page.mouse.up();
  expect(during.glass).toEqual(Array(4).fill('none'));
  expect(during.compass).toEqual(['transform']);
  expect(during.labels.length).toBeGreaterThan(0);
  expect(new Set(during.labels)).toEqual(new Set(['transform']));
  await expect.poll(filters).toEqual(glass);
  expect(new Set(await layerHints())).toEqual(new Set(['auto']));
  expect(await sizes()).toEqual(original);
});

test("directory focus and pointer highlight matching labels without selecting a building", async ({page}) => {
  await page.goto('/');
  await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
  const marker = page.locator('.map-label[data-code="MAR"]');
  const row = page.locator('.building-row[data-code="MAR"]');
  const search = page.getByRole('searchbox');
  const clear = page.getByRole('button', {name:'清空搜索'});
  await expect(marker).toBeVisible();
  await expect(clear).toBeHidden();
  await search.fill('MAR');
  await search.press('ArrowDown');
  await expect(row).toBeFocused();
  await expect(marker).toHaveClass(/is-linked/);
  await row.press('ArrowUp');
  await expect(search).toBeFocused();
  await expect(marker).not.toHaveClass(/is-linked/);
  await marker.hover();
  await expect(row).toHaveClass(/is-linked/);
  await clear.click();
  await expect(search).toHaveValue('');
  await expect(search).toBeFocused();
  await expect(clear).toBeHidden();
  await expect(page.locator('.building-row')).toHaveCount(buildings.length);
  await search.fill('OLD');
  await search.press('Escape');
  await expect(search).toHaveValue('');
  await expect(page.locator('.is-linked')).toHaveCount(0);
  expect(new URL(page.url()).hash).toBe('');
});

async function checkNavigationKeys(page) {
  await page.locator('#index-toggle').press('Tab');
  await expect(page.locator('#help-open')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#help-dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#help-open')).toBeFocused();
  await page.locator('#zoom-out').press('Tab');
  await expect(page.locator('#labels-toggle')).toBeFocused();
  await page.keyboard.press('Space');
  await expect(page.locator('#labels-toggle')).toHaveAttribute('aria-pressed', 'false');
}

test('the interface font covers campus names and loads extended characters on demand', async ({page}) => {
  await page.goto('/', {waitUntil:'domcontentloaded'});
  const resources = await page.evaluate(async () => {
    const requested = () => performance.getEntriesByType('resource')
      .filter(entry => entry.name.includes('/Roboto-')).map(entry => new URL(entry.name).pathname);
    const labels = 'Plaza Café 49L 12m² × – — ‘Lincoln’s Inn’ … ‹ › −';
    for (const weight of [400, 500, 600, 700]) await document.fonts.load(weight + ' 14px Roboto', labels);
    const before = requested();
    await document.fonts.load('600 14px Roboto', 'Łódź Αθήνα');
    return {before, after:requested()};
  });
  expect(resources.before).toEqual([expect.stringMatching(/\/Roboto-latin-variable(?:-[\w-]+)?\.woff2$/)]);
  expect(resources.after).toEqual([...resources.before, expect.stringMatching(/\/Roboto-variable(?:-[\w-]+)?\.woff2$/)]);
});

for (const phone of [false, true]) {
  test.describe(phone ? 'portrait directory' : 'desktop directory', () => {
    if (phone) test.use({viewport:{width:320, height:640}, hasTouch:true, isMobile:true});
    test('Enter waits for a verified landmark and discards a replaced search', async ({page}) => {
      const gate = Promise.withResolvers();
      await page.route('**/gallery-manifest.json*', async route => {
        await gate.promise;
        await route.continue();
      });
      const search = page.getByRole('searchbox');
      const exact = page.locator('[data-landmark][data-exact]');
      try {
        await page.goto('/');
        await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
        if (phone) await page.locator('#index-toggle').tap();
        await search.fill('大地球');
        await search.press('Enter');
        await expect(exact).toHaveAttribute('aria-busy', 'true');
        await expect(exact).toBeDisabled();
        await search.press('Escape');
        await expect(page.locator('[data-landmark][aria-busy]')).toHaveCount(0);
        await search.fill('图书馆入口');
        await expect(exact).toHaveAttribute('data-landmark', 'lrb-watkins-front');
        await search.press('Enter');
        await expect(exact).toHaveAttribute('aria-busy', 'true');
        await expect(page.locator('#view-mode')).toHaveText('校园全景');
      } finally { gate.resolve(); }
      await expect(page.locator('#view-mode')).toHaveText('图书馆正门');
      await expect(page.locator('[data-landmark][aria-busy]')).toHaveCount(0);
      await expect(page.locator('canvas')).toBeFocused();
      if (phone) await expect(page.locator('#sidebar')).toBeHidden();
    });

    test('street search keeps nearby paths, defers previews and survives a missing thumbnail', async ({page}) => {
      const images = [];
      page.on('request', request => {
        const path = new URL(request.url()).pathname;
        if (path.startsWith('/images/')) images.push(path);
      });
      await page.route('**/previews/lincoln-northwest-gate-strip.webp*', route => route.abort());
      await page.goto('/');
      await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
      await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /[a-f0-9]{64}/);
      if (phone) await page.locator('#index-toggle').tap();
      const search = page.locator('#building-search');
      await search.evaluate(input => {
        for (const value of ['MAR', '大地球', 'OLD', 'LIF']) {
          input.value = value;
          input.dispatchEvent(new Event('input', {bubbles:true}));
        }
      });
      const first = page.locator('[data-landmark][data-exact]');
      await expect(first).toHaveAttribute('data-landmark', 'LIF-park-public');
      await expect.poll(() => first.locator('img').evaluate(img => img.naturalWidth)).toBeGreaterThan(0);
      const gate = page.locator('[data-landmark="lincoln-northwest-gate"]');
      await expect(gate.locator('.building-code')).toHaveText('MAR');
      expect(images.every(path => path.endsWith('-strip.webp'))).toBe(true);
      expect(images.some(path => /saw-globe|mar-exterior|old-exterior/.test(path))).toBe(false);
      await search.press('ArrowDown');
      await expect(first).toBeFocused();
      await first.press('ArrowDown');
      await expect(gate).toBeFocused();
      await gate.press('Enter');
      await expect(page.locator('#view-mode')).toHaveText('林肯公园西北入口');
      await expect(page.locator('canvas')).toBeFocused();
      if (phone) await page.locator('#index-toggle').tap();
      for (const [code, name] of [['CBG','cbg-exterior'], ['35L','35l-retained-exterior'], ['PAN','pan-faw-exterior']]) {
        await search.fill(code);
        const row = page.locator('.building-row[data-code="' + code + '"]');
        const cover = row.locator('.building-preview');
        await expect(cover).toHaveAttribute('data-gallery-name', name);
        await expect.poll(() => cover.evaluate(img => img.naturalWidth)).toBeGreaterThan(0);
        expect(await row.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
      }
      await search.press('Enter');
      await expect(page).toHaveURL(/#PAN$/);
    });
    test('browse the published streets and rooms without entering a search', async ({page}) => {
      const requests = [];
      page.on('request', request => {
        const path = new URL(request.url()).pathname;
        if (path.startsWith('/images/')) requests.push(path);
      });
      const activate = button => phone ? button.tap() : button.click();
      await page.goto('/');
      const canvas = page.locator('canvas');
      await expect(canvas).toHaveAttribute('data-ready', 'true');
      await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /[a-f0-9]{64}/);
      const toggle = page.locator('#index-toggle');
      const streets = page.locator('[data-directory="streets"]');
      if (phone) await activate(toggle);
      await expect(page.locator('.building-row')).toHaveCount(buildings.length);
      expect(requests).toEqual([]);
      await activate(streets);
      await expect(streets).toHaveAttribute('aria-pressed','true');
      const rows = page.locator('.building-row[data-landmark]');
      const globe = rows.locator('.street-preview').first();
      await expect(globe).toHaveJSProperty('complete', true);
      await expect.poll(() => globe.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);
      expect(requests.length).toBeLessThan(await rows.count());
      expect(requests.every(path => path.endsWith('-strip.webp'))).toBe(true);
      expect(await rows.last().locator('img').getAttribute('src')).toBeNull();
      await activate(page.locator('[data-landmark="old-clare-market-granite"]'));
      await expect(page.locator('#view-mode')).toHaveText('Clare Market花岗岩铺装');
      await expect(page.locator('#detail-panel')).toBeHidden();
      if (phone) await activate(toggle);
      await expect(page.locator('.building-row[aria-current="location"]')).toHaveAttribute('data-landmark', 'old-clare-market-granite');
      await activate(page.locator('[data-directory="rooms"]'));
      const rooms = page.locator('.building-row[data-space]');
      expect(await rooms.count()).toBeGreaterThan(60);
      const search = page.getByRole('searchbox');
      await search.fill('CBG');
      await expect(page.locator('.building-row')).toHaveCount(1);
      await expect(page.locator('.building-row')).toHaveAttribute('data-code', 'CBG');
      await search.fill('');
      await expect(page.locator('[data-directory="rooms"]')).toHaveAttribute('aria-pressed','true');
      await activate(page.locator('[data-space="old-ssc"]'));
      await expect(canvas).toHaveAttribute('data-interior-space','old-ssc');
      await expect(canvas).toHaveAttribute('data-detail-ready', 'interior-OLD:old-ssc');
      await activate(page.locator('.back-button'));
      await activate(page.locator('[data-directory="buildings"]'));
      await expect(page.locator('.building-row')).toHaveCount(buildings.length);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    });
  });
}

test('room search follows the selected view in the card and enlarged gallery', async ({page}) => {
  await page.goto('/');
  await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
  const search = page.getByRole('searchbox');
  await search.fill('OLD SSC');
  await search.press('Enter');
  const canvas = page.locator('canvas');
  const card = page.locator('#detail-preview');
  const photo = card.locator('img');
  await expect(canvas).toHaveAttribute('data-interior-space','old-ssc');
  await expect(photo).toHaveAttribute('data-gallery-name','old-ssc-interior');
  await photo.evaluate(image => image.decode());
  await expect(photo).toHaveAttribute('src', /\/previews\/old-ssc-interior-card\.webp/);
  await card.click();
  await expect(page.locator('#gallery-image')).toHaveAttribute('src',/old-ssc-interior\.webp/);
  await page.keyboard.press('Escape');
  await expect(card).toBeFocused();
  await page.locator('#interior-space').selectOption('old-foyer');
  await expect(canvas).toHaveAttribute('data-interior-space','old-foyer');
  await expect(photo).toHaveAttribute('data-gallery-name','old-foyer-interior');
  await page.locator('#exterior-view').click();
  await expect(photo).toHaveAttribute('data-gallery-name','old-exterior');
  await expect(page.locator('#interior-spaces')).toBeHidden();
});

test('street shortcuts use the selected facade and never fall back to a missing card', async ({page}) => {
  const failed = [];
  page.on('response', response => {
    if (response.url().includes('/images/') && response.status() >= 400) failed.push(response.url());
  });
  for (const [code, streetImage, entrance] of [
    ['OLD', 'old-houghton-entrance', 'old-clare-market'],
    ['MAR', 'mar-lse-sign', 'mar-entrance'],
    ['CBG', 'cbg-square-upper-glazing-shades', 'cbg-square-entrance'],
  ]) {
    await page.goto('/#' + code);
    const street = page.locator('#street-view');
    const card = page.locator('#detail-preview img');
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-' + code, {timeout:45000});
    await street.click();
    await expect(street).toHaveAttribute('aria-pressed','true');
    await expect(card).toHaveAttribute('data-gallery-name',streetImage);
    await card.evaluate(img => img.decode());
    expect(await card.getAttribute('src')).toContain('/previews/' + streetImage + '-card.webp');
    await page.locator('#detail-view').click();
    await expect(card).toHaveAttribute('data-gallery-name',entrance);
    await card.evaluate(img => img.decode());
    await expect(street).toHaveAttribute('aria-pressed','false');
    await expect(page.locator('.detail-actions [aria-pressed="true"]')).toHaveCount(1);
  }
  expect(failed).toEqual([]);
});

test('reduced transparency keeps desktop navigation solid and keyboard accessible', async ({page, browserName}) => {
  test.skip(browserName !== 'chromium', 'Transparency emulation requires Chromium CDP');
  const session = await page.context().newCDPSession(page);
  await session.send('Emulation.setEmulatedMedia', {
    features: [{name: 'prefers-reduced-transparency', value: 'reduce'}],
  });
  await page.goto('/');
  expect(await page.evaluate(() => matchMedia('(prefers-reduced-transparency: reduce)').matches)).toBe(true);
  for (const selector of ['.masthead nav', '.map-toolbar']) {
    await expect(page.locator(selector)).toHaveCSS('backdrop-filter', 'none');
    await expect(page.locator(selector)).toHaveCSS('background-color', /^rgb\(/);
  }
  await expect(page.locator('#labels-toggle')).toBeEnabled();
  await checkNavigationKeys(page);
});

test.describe('phone navigation', () => {
  test.use({viewport: {width: 390, height: 664}, hasTouch: true, isMobile: true});

  test('narrow street controls keep both Old Building entrances available', async ({page}) => {
    await page.setViewportSize({width: 320, height: 640});
    await page.goto('/#OLD');
    await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD', {timeout:45000});
    const actions = page.locator('.detail-actions button');
    await expect(actions).toHaveCount(4);
    const rects = await actions.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().toJSON()));
    for (const [index, rect] of rects.entries()) {
      expect(rect.height).toBeGreaterThanOrEqual(44);
      expect(rect.right).toBeLessThanOrEqual(320);
      if (index) expect(rect.left - rects[index-1].right).toBeGreaterThanOrEqual(4);
    }
    await page.locator('#street-view').tap();
    await expect(page.locator('#street-view')).toHaveAttribute('aria-pressed','true');
    await page.locator('#detail-view').tap();
    await expect(page.locator('#street-view')).toHaveAttribute('aria-pressed','false');
    await expect(page.locator('#detail-preview img')).toHaveAttribute('data-gallery-name','old-clare-market');
  });

  test('a room selected during startup opens directly and supersedes a previous choice', async ({page}) => {
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    const requests = [];
    page.on('request', request => requests.push(new URL(request.url()).pathname));
    await page.route(/\/assets\/campus-low-bandwidth-[\w-]+\.glb(?:\.gz)?$/, async route => {
      await gate;
      await route.continue();
    });
    const search = page.getByRole('searchbox');
    const canvas = page.locator('canvas');
    try {
      await page.goto('/', {waitUntil:'domcontentloaded'});
      await page.locator('#index-toggle').tap();
      await search.fill('学生服务中心');
      await page.locator('[data-space="old-ssc"]').tap();
      await expect(page).toHaveURL(/#OLD$/);
      await page.locator('.back-button').tap();
      await search.fill('MAR 2.04');
      await search.press('Enter');
      await expect(page).toHaveURL(/#MAR$/);
      await expect(canvas).not.toHaveAttribute('data-ready','true');
    } finally {
      release();
    }
    await expect(canvas).toHaveAttribute('data-detail-ready','interior-MAR:mar-204',{timeout:45000});
    await expect(page.locator('#interior-space')).toHaveValue('mar-204');
    await expect(page.locator('#interior-view')).toHaveAttribute('aria-pressed','true');
    expect(requests.filter(path => /\/(mar-exterior|old-exterior|old-ssc-interior)-/.test(path) && path.includes('.glb'))).toEqual([]);
    await page.locator('#exterior-view').tap();
    await expect(canvas).toHaveAttribute('data-detail-ready','exterior-MAR',{timeout:45000});
  });

  test('venue results retain building matches and retry the requested room after a failed download', async ({page}) => {
    await page.goto('/');
    const canvas = page.locator('canvas');
    await expect(canvas).toHaveAttribute('data-ready', 'true');
    await page.locator('#index-toggle').tap();
    const search = page.getByRole('searchbox');
    await search.fill('酒吧');
    const pub = page.locator('[data-landmark="white-horse"]');
    await expect(pub).toBeEnabled();
    await expect(page.locator('.building-row[data-code="GIV"]')).toBeVisible();
    await expect(page.locator('[data-space="saw-three-tuns"]')).toBeVisible();
    await expect(pub).toBeVisible();
    const room = /\/models\/details\/saw-three-tuns-interior-[\w-]+\.glb(?:\.gz)?$/;
    await page.route(room, route => route.abort());
    await search.fill('Three Tuns');
    await page.locator('[data-space="saw-three-tuns"]').tap();
    const interior = page.locator('#interior-view');
    await expect(interior).toHaveAttribute('data-failed','true');
    const preview = page.locator('#detail-preview img');
    await expect(preview).toHaveAttribute('data-gallery-name','saw-exterior');
    await page.unroute(room);
    await interior.tap();
    await expect(canvas).toHaveAttribute('data-detail-ready','interior-SAW:saw-three-tuns',{timeout:45000});
    await expect(page.locator('#interior-space')).toHaveValue('saw-three-tuns');
    await expect(preview).toHaveAttribute('data-gallery-name','saw-three-tuns-interior');
    await page.locator('#overview').tap();
    await expect(page).not.toHaveURL(/#/);
  });

  test('phone navigation controls stay separate and reachable at 320 and 390px', async ({page}) => {
    await page.goto('/');
    await expect(page.locator('#labels-toggle')).toBeEnabled();
    const controls = page.locator('.masthead .brand, .masthead nav button, #north, .map-toolbar button');
    for (const [width, height] of [[390, 664], [320, 568]]) {
      await page.setViewportSize({width, height});
      await expect.poll(() => controls.evaluateAll(nodes => {
        const boxes = nodes.map(node => node.getBoundingClientRect());
        return nodes.filter((node, i) => {
          const r = boxes[i];
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return !node.contains(hit) || r.left < 0 || r.top < 0 || r.right > innerWidth || r.bottom > innerHeight ||
            boxes.some((b, j) => j !== i && b.left < r.right && b.right > r.left && b.top < r.bottom && b.bottom > r.top);
        }).map(node => node.id || node.className);
      })).toEqual([]);
    }
    await checkNavigationKeys(page);
  });

  test('clearing the search keeps the phone directory open and restores the full list', async ({page}) => {
    await page.goto('/');
    await page.locator('#index-toggle').tap();
    const search = page.getByRole('searchbox');
    const clear = page.getByRole('button', {name:'清空搜索'});
    await search.fill('OLD');
    await expect(page.locator('.building-row[data-code="OLD"]')).toBeVisible();
    const rect = await clear.boundingBox();
    expect(Math.min(rect.width, rect.height)).toBeGreaterThanOrEqual(44);
    await clear.tap();
    await expect(search).toBeFocused();
    await expect(search).toHaveValue('');
    await expect(clear).toBeHidden();
    await expect(page.locator('.building-row')).toHaveCount(buildings.length);
  });

  test('a landmark search can recover once from a transient gallery failure', async ({page}) => {
    let requests = 0;
    await page.route('**/gallery-manifest.json*', route => ++requests === 1
      ? route.fulfill({status:503, body:'Temporarily unavailable'})
      : route.continue());
    await page.goto('/');
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await page.locator('#index-toggle').tap();
    const search = page.locator('#building-search');
    await search.fill('OLD');
    await expect(page.locator('[data-code="OLD"].building-row')).toBeVisible();
    expect(requests).toBe(1);
    for (const term of ['Globe', '地球', '大地球']) await search.fill(term);
    const globe = page.locator('[data-landmark="saw-globe"]');
    await expect(globe).toBeEnabled();
    await globe.tap();
    await expect(page.locator('#view-mode')).toHaveText('大地球');
    expect(requests).toBe(2);
  });

  test('landmarks use validated campus cameras without replacing address matches', async ({page}) => {
    let release, manifest;
    const pending = new Promise(resolve => { release = resolve; });
    await page.route('**/gallery-manifest.json*', async route => {
      const response = await route.fetch();
      manifest = await response.json();
      await pending;
      await route.fulfill({response});
    });
    const search = page.locator('#building-search');
    const toggle = page.locator('#index-toggle');
    const match = page.locator('[data-landmark][data-exact]');
    try {
      await page.goto('/', {waitUntil: 'domcontentloaded'});
      await toggle.tap();
      await expect(page.locator('.building-row')).toHaveCount(buildings.length);
      await expect(match).toHaveCount(0);
      await search.fill('Globe');
      await expect(match).toBeDisabled();
    } finally { release(); }
    await expect(match).toBeEnabled();
    for (const [query, image] of [
      ['地球铭牌', 'saw-artwork-tablet'], ['Globe plaque', 'saw-artwork-tablet'],
      ['谢菲尔德街路牌', 'pea-sheffield-plate'], ['Sheffield Street sign', 'pea-sheffield-plate'],
      ['世界颠倒', 'saw-globe'], ['大地球', 'saw-globe'], ['林肯公园', 'LIF-park-public'],
      ["Lincoln's Inn Fields", 'LIF-park-public'], ['Houghton Street', 'houghton-aldwych-gateway'],
      ['林肯公园入口', 'lincoln-northwest-gate'], ['球场入口', 'LIF-court-entry'],
      ['前庭', 'ckk-forecourt'], ['CKK forecourt', 'ckk-forecourt'],
      ['白马酒吧', 'white-horse'], ['Ye Olde White Horse', 'white-horse'],
      ['圣克莱门特巷', 'clements-lane'], ["St Clement's Lane", 'clements-lane'],
      ['校标', 'old-clare-approach'], ['LSE letters', 'old-clare-approach'],
      ['坡道', 'old-clare-ramp'], ['Clare Market ramp', 'old-clare-ramp'],
      ['葡萄牙街', 'portugal-serle-roadway'], ['谢菲尔德街', 'sheffield-street'],
      ['Portsmouth Street', 'portsmouth-street'],
      ['图书馆入口', 'lrb-watkins-front'], ['Library entrance', 'lrb-watkins-front'],
      ['图书馆展厅', 'lrb-gallery-window'], ['Library Gallery', 'lrb-gallery-window'],
      ['John Watkins Plaza', 'watkins-plaza'], ['LSE Square', 'lse-square-paving'],
    ]) {
      if (!(await search.isVisible())) await toggle.tap();
      await search.fill(query);
      await expect(match).toHaveAttribute('data-landmark', image);
      await expect(page.locator('.building-row').first()).toHaveAttribute('data-landmark', image);
      if (image === 'LIF-park-public') {
        for (const id of ['LIF-bandstand','LIF-courts','LIF-court-entry','lincoln-northwest-gate',
            'lincoln-southwest-crossing','lincoln-western-hedge','LIF-tree-contour'])
          await expect(page.locator('[data-landmark="' + id + '"]')).toBeEnabled();
      }
      if (query === 'Houghton Street') await expect(page.locator('[data-code="OLD"].building-row')).toHaveCount(1);
      if (query === 'Portsmouth Street') await expect(page.locator('.building-row[data-code]')).toHaveCount(3);
      if (query === '大地球') await match.tap();
      else await search.press('Enter');
      await expect(page.locator('#sidebar')).toBeHidden();
      await expect(page.locator('canvas')).toBeFocused();
      await expect(page).not.toHaveURL(/#/);
      const camera = manifest.images.find(record => record.name === image);
      expect(camera).toMatchObject({mode:'campus', code:'CAMPUS', detail:null});
      const {position, target} = camera.view;
      const bearing = Math.atan2(position[0] - target[0], position[2] - target[2]) * 180 / Math.PI;
      await expect.poll(() => page.locator('#north svg').evaluate(svg =>
        parseFloat(svg.style.transform.slice(7)))).toBeCloseTo(bearing, 0);
    }
    await toggle.tap();
    await search.fill('图书馆');
    await expect(page.locator('.building-row')).toHaveAttribute('data-code', 'LRB');
    for (const [alias, code] of [['志愿者中心', 'LCH'], ['lse  SHOP', 'LCH'], ['老古玩店', 'OCS'], ['乔治四世', 'GIV']]) {
      await search.fill(alias);
      await expect(page.locator('.building-row[data-exact]')).toHaveAttribute('data-code', code);
    }
    await search.fill('');
    await expect(page.locator('.building-row')).toHaveCount(buildings.length);
    await expect(match).toHaveCount(0);
  });

  test('malformed fragments keep the map usable and lowercase codes survive history navigation', async ({page}) => {
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('/#%');
    await expect(page.locator('canvas')).toHaveAttribute('data-ready', 'true');
    await expect(page.locator('#fallback')).toBeHidden();
    await page.evaluate(() => { location.hash = 'old'; });
    await expect(page.locator('.detail-code')).toHaveText('OLD');
    await page.goBack();
    await expect(page.locator('#detail-panel')).toBeHidden();
    await expect(page.locator('#view-mode')).toHaveText('校园全景');
    await page.goForward();
    await expect(page.locator('#detail-panel')).toBeVisible();
    await expect(page.locator('.detail-code')).toHaveText('OLD');
    expect(errors).toEqual([]);
  });

  test('a malformed street camera never opens and #OLD remains accessible', async ({page}) => {
    await page.route('**/gallery-manifest.json*', async route => {
      const response = await route.fetch();
      const manifest = await response.json();
      const globe = manifest.images.find(record => record.name === 'saw-globe');
      globe.view.position = globe.view.target;
      await route.fulfill({response, json: manifest});
    });
    await page.goto('/#OLD');
    await expect(page.locator('.detail-code')).toHaveText('OLD');
    await expect(page.locator('html')).toHaveAttribute('data-model-asset-revision', /.+/);
    await page.locator('.back-button').tap();
    const search = page.locator('#building-search');
    await search.fill('Globe');
    await expect(page.locator('[data-landmark="saw-globe"]')).toHaveCount(0);
    await expect(page.locator('[data-landmark]')).toHaveAttribute('data-landmark','saw-artwork-tablet');
    await search.fill('世界颠倒');
    await expect(page.locator('[data-landmark]')).toHaveCount(0);
    await expect(page.locator('#empty-search')).toBeVisible();
  });

  test('a delayed campus failure and retry preserve the open building sheet', async ({page}) => {
    const campus = /\/(?:assets\/campus-low-bandwidth-[\w-]+\.glb|models\/[^/]+\.bin)(?:\.gz)?$/;
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route(campus, async route => {
      await gate;
      await route.abort('failed');
    });
    await page.goto('/#OLD', {waitUntil: 'domcontentloaded'});
    const disclosure = page.locator('#detail-disclosure');
    await disclosure.tap();
    const photo = await page.locator('#detail-preview').elementHandle();
    release();
    await expect(page.locator('#fallback')).toBeVisible();
    await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator('#exterior-view')).toBeDisabled();
    await page.unroute(campus);
    await page.locator('#retry').tap();
    await expect(page.locator('#exterior-view')).toBeEnabled();
    await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
    expect(await photo.evaluate(node => node.isConnected)).toBe(true);
    await expect(page).toHaveURL(/#OLD$/);
  });

  test('browse without opening the keyboard, then switch views and rotate', async ({page}) => {
    await page.goto('/');
    const search = page.locator('#building-search');
    const toggle = page.locator('#index-toggle');
    await toggle.tap();
    await expect(search).not.toBeFocused();
    await expect(search).toHaveCSS('font-size', '16px');
    await page.touchscreen.tap(370, 330);
    await expect(page.locator('#sidebar')).toBeHidden();
    await expect(page).not.toHaveURL(/#/);
    await toggle.tap();
    const list = page.locator('#building-list');
    await expect(page.locator('.building-row')).toHaveCount(buildings.length);
    await list.evaluate(node => {node.scrollTop = 500;});
    await search.fill('a');
    await expect(list).toHaveJSProperty('scrollTop', 0);
    await search.fill('MAR');
    for (const [width,height] of [[844,390],[390,664]]) {
      await page.setViewportSize({width,height});
      await expect(page.locator('#stage')).toHaveJSProperty('inert', width < height);
      await expect(search).toBeFocused();
      await expect(search).toHaveValue('MAR');
    }
    await search.press('Enter');
    await expect(page).toHaveURL(/#MAR$/);
    await expect(page.locator('#stage')).not.toHaveAttribute('inert', '');
    const disclosure = page.locator('#detail-disclosure');
    await disclosure.tap();
    await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
    await page.locator('#interior-view').tap();
    await expect(disclosure).toHaveAttribute('aria-expanded', 'false');
    await expect(page.locator('#interior-space')).toBeVisible();
    for (const [width, height] of [[320,568], [568,320], [844,390]]) {
      await page.setViewportSize({width, height});
      const toolbar = await page.locator('.map-toolbar').boundingBox();
      const panel = await page.locator('#sidebar').boundingBox();
      const canvas = await page.locator('canvas').boundingBox();
      expect(toolbar.x).toBeGreaterThanOrEqual(0);
      expect(toolbar.x + toolbar.width).toBeLessThanOrEqual(width);
      if (width < height) expect(toolbar.y + toolbar.height).toBeLessThanOrEqual(panel.y - 10);
      else {
        expect(canvas.x).toBeGreaterThanOrEqual(panel.x + panel.width);
        expect(canvas.y + canvas.height).toBeLessThanOrEqual(toolbar.y);
        expect(canvas.height).toBeGreaterThan(height / 2);
      }
      await expect(page.locator('#interior-view')).toHaveAttribute('aria-pressed', 'true');
    }
    await page.locator('#overview').tap();
    await expect(page.locator('#sidebar')).toBeHidden();
    await page.locator('#overview').tap();
    await page.goBack();
    await expect(page).toHaveURL(/#MAR$/);
  });

  test('room controls and the phone toolbar move together on the first frame', async ({page}) => {
    await page.goto('/#MAR');
    await expect(page.locator('#interior-view')).toBeEnabled();
    const spaces = page.locator('#interior-spaces');
    for (const button of ['#interior-view', '#exterior-view']) {
      // A later ResizeObserver pass can mask a stale inset. Read both edges
      // together when the room selector actually changes visibility.
      const gap = await spaces.evaluate((panel, selector) => new Promise(resolve => {
        const observer = new MutationObserver(() => {
          observer.disconnect();
          const top = document.querySelector('#sidebar').getBoundingClientRect().top;
          const bottom = document.querySelector('.map-toolbar').getBoundingClientRect().bottom;
          resolve(top - bottom);
        });
        observer.observe(panel, {attributes:true, attributeFilter:['hidden']});
        document.querySelector(selector).click();
      }), button);
      expect(gap).toBeCloseTo(12, 0);
    }
  });

  test('swiping the sheet handle changes only the disclosure', async ({page, browserName}) => {
    test.skip(browserName !== 'chromium', 'Native touch sequences use Chromium DevTools.');
    await page.goto('/#MAR');
    const touch = await page.context().newCDPSession(page);
    const heading = page.locator('.detail-header');
    const swipe = async (dx, dy) => {
      const box = await heading.boundingBox();
      const x = box.x + box.width / 2, y = box.y + 5;
      await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y}]});
      await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x:x+dx, y:y+dy}]});
      await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    };
    await expect(heading).toBeVisible();
    await swipe(0, -52);
    await expect(page.locator('#detail-disclosure')).toHaveAttribute('aria-expanded', 'true');
    await swipe(60, 26);
    await expect(page.locator('#detail-disclosure')).toHaveAttribute('aria-expanded', 'true');
    await swipe(0, 52);
    await expect(page.locator('#detail-disclosure')).toHaveAttribute('aria-expanded', 'false');
    await expect(page).toHaveURL(/#MAR$/);
  });
});
