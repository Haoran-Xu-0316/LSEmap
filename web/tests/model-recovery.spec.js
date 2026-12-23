import {test,expect} from '@playwright/test';

test('failed campus transfer recovers to OLD without a stale error or broken logo',async({page})=>{
 // Production uses verified segments. Lose both representations of one
 // segment and the optional gallery, then recover without losing the hash.
 let outage=true;
 let failedSegments=0;
 let galleryRequests=0;
 await page.route(/\/models\/campus-0-[a-f0-9]+\.bin(\.gz)?$/, async route=>{
  if(!outage)return route.continue();
  failedSegments++;
  await route.abort('failed');
 });
 await page.route('**/gallery-manifest.json',route=>{
  galleryRequests++;
  return outage ? route.abort('failed') : route.continue();
 });
 await page.goto('/#OLD');
 await expect(page.locator('#fallback')).toBeVisible();
 expect(failedSegments).toBe(2);
 outage=false;
 await page.locator('#retry').click();
 await expect(page.locator('canvas')).toHaveAttribute('data-ready','true');
 await expect(page).toHaveURL(/#OLD$/);
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:60000});
 await expect(page.locator('#fallback')).toBeHidden();
 await expect(page.locator('canvas')).toHaveCount(1);
 expect(await page.locator('.brand-mark').evaluate(i=>i.complete&&i.naturalWidth>0)).toBe(true);
 await page.locator('.detail-gallery img[src*="old-houghton-entrance"]').click();
 await expect(page.locator('#gallery-image')).toBeVisible();
 await expect.poll(()=>page.locator('#gallery-image').evaluate(i=>i.complete&&i.naturalWidth>0)).toBe(true);
 await expect(page.locator('#gallery-explore')).toBeVisible();
 expect(galleryRequests).toBe(2);
});

test('OLD exterior and interior remain usable on mobile after loader changes',async({page})=>{
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.setViewportSize({width:390,height:844});await page.goto('/#OLD');
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-OLD',{timeout:60000});
 await expect(page.locator('#fallback')).toBeHidden();
 await page.locator('#interior-view').click();
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','interior-OLD',{timeout:60000});
 await expect(page.locator('#fallback')).toBeHidden();expect(errors).toEqual([]);
});
