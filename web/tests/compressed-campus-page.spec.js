import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

for (const mobile of [false, true]) {
  const profile = mobile ? "mobile" : "desktop";
  const index = mobile ? "mobile-campus" : "campus-parts";
  const { parts } = JSON.parse(await readFile(`dist/models/${index}.json`, "utf8"));
  test.describe(profile, () => {
    test.use({
      hasTouch: mobile, isMobile: mobile,
      viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 1000 },
    });

    for (const compressed of [true, false]) {
      const mode = compressed ? "gzip" : "raw fallback";
      test(`loads the full ${profile} campus once via ${mode}`, async ({page}) => {
        // Compression and fallback both require a link eligible for full detail.
        // Metered links and changes of network are tested in parallel-campus-page.
        await page.addInitScript(useCompression => {
          Object.defineProperty(navigator, "connection", { value: {effectiveType: "4g", downlink: 10} });
          if (!useCompression) Object.defineProperty(window, "DecompressionStream", { value: undefined });
        }, compressed);
        const requests = [], errors = [];
        page.on("request", request => {
          const path = new URL(request.url()).pathname;
          if (/^\/models\/campus-.*\.bin(?:\.gz)?$/.test(path)) requests.push(path);
        });
        page.on("pageerror", error => errors.push(error.message));
        await page.goto("/");
        const canvas = page.locator("canvas");
        await expect(canvas).toHaveAttribute("data-ready", "true");
        await expect(page.locator("#loading")).toBeHidden();
        await expect(canvas).toHaveAttribute("data-resource-profile", profile);
        await expect(canvas).toHaveAttribute("data-campus-quality", "full", {timeout:60000});
        expect(requests.sort()).toEqual(parts.map(part => compressed ? part.compressed.path : part.path).sort());
        await expect(page.locator("#fallback")).toBeHidden();
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        expect(errors).toEqual([]);
      });
    }
  });
}
