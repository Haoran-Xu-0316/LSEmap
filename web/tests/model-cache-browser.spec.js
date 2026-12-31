import {test, expect} from '@playwright/test';
import {mkdir, writeFile, readFile} from 'node:fs/promises';

const output = 'result/web/loading-cache-acceptance';

async function storedModel(page) {
  return page.evaluate(() => new Promise(resolve => {
    const request = indexedDB.open('lsemap-model-bytes', 1);
    request.onerror = () => resolve(null);
    request.onsuccess = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains('current-model')) {
        db.close();
        return resolve(null);
      }
      const tx = db.transaction('current-model', 'readonly');
      const entry = tx.objectStore('current-model').get('campus');
      tx.onabort = () => { db.close(); resolve(null); };
      tx.oncomplete = () => {
        db.close();
        const record = entry.result;
        resolve({
          sha256: record?.sha256,
          bytes: record?.buffer?.byteLength ?? record?.blob?.size,
          storage: record?.buffer ? 'buffer' : 'blob',
        });
      };
    };
  }));
}

for (const mobile of [false, true]) {
  const profile = mobile ? 'mobile' : 'desktop';
  test.describe(profile + ' verified overview', () => {
    test.use({hasTouch: mobile, viewport: mobile ? {width: 390, height: 844} : {width: 1440, height: 1000}});
    test('reuses bytes on immediate refresh and a slow database open', async ({page}) => {
      test.setTimeout(150000);
      const descriptor = mobile
        ? JSON.parse(await readFile('dist/models/mobile-campus.json', 'utf8'))
        : JSON.parse(await readFile('dist/release.json', 'utf8')).campusTransport;
      const errors = [], requests = [];
      page.on('pageerror', error => errors.push(error.message));
      page.on('request', request => {
        const path = new URL(request.url()).pathname;
        if (/^\/models\/(?:campus(?:\.glb|-(?:mobile-)?\d+-.*\.bin)|details\/campus-mobile-)/.test(path))
          requests.push(path);
      });
      // The binary parser must not allocate another full BIN chunk on a
      // warm load. Count only copies made directly from the verified GLB.
      await page.addInitScript(bytes => {
        // Exercise a full transfer independently of Chromium's current network estimate.
        const limited = sessionStorage.getItem('testLimitedLink');
        const profile = limited ? {effectiveType:'3g', downlink:0.7} : {effectiveType:'4g', downlink:10};
        Object.defineProperty(navigator, 'connection', {value:profile});
        window.modelSlices = {count:0, largest:0};
        const slice = ArrayBuffer.prototype.slice;
        ArrayBuffer.prototype.slice = function (...args) {
          const result = slice.apply(this, args);
          if (this.byteLength === bytes) {
            window.modelSlices.count++;
            window.modelSlices.largest = Math.max(window.modelSlices.largest, result.byteLength);
          }
          return result;
        };
      }, descriptor.bytes);
      const canvas = page.locator('canvas');
      const open = async refresh => {
        requests.length = 0;
        const start = Date.now();
        if (refresh) await page.reload();
        else await page.goto('/');
        await expect(canvas).toHaveAttribute('data-ready', 'true', {timeout: 70000});
        await expect(canvas).toHaveAttribute('data-resource-profile', profile);
        await expect(canvas).toHaveAttribute('data-campus-quality', 'full', {timeout: 70000});
        await expect(page.locator('#fallback')).toBeHidden();
        return Date.now() - start;
      };
      const coldMs = await open(false);
      const coldCampusSegments = requests.length;
      expect(coldCampusSegments).toBe(descriptor.parts.length);

      // Reload as soon as the complete campus appears, without waiting for IndexedDB.
      // A tab that missed the writer's completion event can still read the record.
      await page.evaluate(() => sessionStorage.removeItem('lsemap-model-bytes'));
      const warmMs = await open(true);
      expect(await page.evaluate(() => sessionStorage.getItem('lsemap-model-bytes'))).toBe(descriptor.sha256);
      const slices = await page.evaluate(() => window.modelSlices);
      expect(slices.count).toBeGreaterThan(3);
      expect(slices.largest).toBeLessThan(descriptor.bytes / 2);
      expect(requests).toEqual([]);
      await expect.poll(() => storedModel(page), {timeout: 10000}).toEqual({
        sha256: descriptor.sha256, bytes: descriptor.bytes, storage: mobile ? 'buffer' : 'blob',
      });

      // Deliver the native database connection late but preserve its real transaction.
      await page.addInitScript(() => {
        const open = indexedDB.open;
        indexedDB.open = function (...args) {
          const request = open.apply(this, args);
          if (args[0] === 'lsemap-model-bytes') {
            Object.defineProperty(request, 'onsuccess', {set(callback) {
              request.addEventListener('success', event => setTimeout(() => {
                window.delayedCacheOpen = true;
                callback.call(request, event);
              }, 340));
            }});
          }
          return request;
        };
      });
      const delayedMs = await open(true);
      expect(await page.evaluate(() => window.delayedCacheOpen)).toBe(true);
      expect(requests).toEqual([]);
      await expect(canvas).toHaveAttribute('data-sky-ready', 'true');
      // A slow estimate still permits the local full model. Keep the delayed
      // database open in place to test the same bounded warm read.
      await page.evaluate(() => sessionStorage.setItem('testLimitedLink','1'));
      const facades = [];
      page.on('request', request => {
        const match = new URL(request.url()).pathname.match(/^\/models\/details\/([a-z0-9]+)-exterior-/);
        if (match) facades.push(match[1]);
      });
      const limitedMs = await open(true);
      expect(await page.evaluate(() => window.delayedCacheOpen)).toBe(true);
      expect(facades).toEqual([]);

      // A slow link defers automatic neighbours, not the selected landmark.
      if (mobile) await page.locator('#index-toggle').tap();
      await page.locator('#building-search').fill('图书馆入口');
      await page.locator('[data-landmark="lrb-watkins-front"][data-exact]').click();
      await expect(canvas).toHaveAttribute('data-campus-details', 'LRB', {timeout: 45000});
      expect(facades).toEqual(['lrb']);
      expect(requests).toEqual([]);
      expect(errors).toEqual([]);
      await mkdir(output, {recursive: true});
      const file = mobile ? 'mobile-measurement.json' : 'measurement.json';
      const measurement = {coldMs, warmMs, delayedMs, limitedMs, facades, slices, coldCampusSegments, warmCampusSegments: requests.length, errors};
      await writeFile(output + '/' + file, JSON.stringify(measurement, null, 2) + '\n');
      await page.screenshot({path: output + '/' + profile + '.png'});
    });
  });
}

test('mobile remains usable when optional sky and persistent storage are unavailable',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.setViewportSize({width:390,height:844});
 await page.addInitScript(()=>{Object.defineProperty(window,'indexedDB',{value:undefined});});
 await page.route(/\/daylight[^/]*\.hdr(?:\.delta\.gz)?(?:\?.*)?$/,route=>route.abort());
 await page.goto('/#MAR');
 await expect(page.locator('canvas')).toHaveAttribute('data-ready','true',{timeout:70000});
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR',{timeout:70000});
 await expect(page.locator('canvas')).toHaveAttribute('data-sky-ready','fallback');
 await expect(page.locator('#fallback')).toBeHidden();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(errors).toEqual([]);await page.screenshot({path:'result/web/loading-cache-acceptance/mobile-fallback.png'});
});
