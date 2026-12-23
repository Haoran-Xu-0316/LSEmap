import { test, expect } from '@playwright/test';

for (const code of ['STC']) {
  for (const width of [1440, 390]) {
    test(`${code} recessed facade and entrance stay usable at ${width}px`, async ({ page }) => {
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await page.goto(`/#${code}`);
      await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', `exterior-${code}`, { timeout: 60000 });
      if (!await page.locator('#detail-view').isVisible()) await page.locator('#detail-disclosure').click();
      await page.locator('#detail-view').click();
      await expect(page.locator('#view-mode')).toHaveText('入口细节');
      await expect(page.locator('#context-toggle')).toBeEnabled();
      await expect(page.locator('#context-toggle')).toHaveAttribute('aria-pressed', 'true');
      await expect(page.locator('.map-label:visible')).toHaveCount(0);
      const entranceImage = page.locator('.detail-gallery button').filter({
        has: page.locator('img[src*="stc-entrance-strip.webp"]'),
      });
      if (!await entranceImage.isVisible()) await page.locator('#detail-disclosure').click();
      await entranceImage.click();
      await expect(page.locator('#gallery-image')).toHaveAttribute('src', /^\/images\/stc-entrance\.webp\?v=[0-9]+-[a-f0-9]{12}$/);
      await expect.poll(() => page.locator('#gallery-image').evaluate(image => image.complete && image.naturalWidth >= 1000)).toBe(true);
      await page.keyboard.press('Escape');
      await page.locator('#exterior-view').click();
      await expect(page.locator('#view-mode')).toHaveText('建筑外观');
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      expect(errors).toEqual([]);
    });
  }
}
