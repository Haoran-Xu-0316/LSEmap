import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

const release = JSON.parse(await readFile("dist/release.json", "utf8"));

async function explore(page, name) {
  const disclosure = page.locator("#detail-disclosure");
  if (await disclosure.isVisible() && await disclosure.getAttribute("aria-expanded") === "false") {
    await disclosure.click();
  }
  await page.locator(`.detail-gallery img[data-gallery-name="${name}"]`).click();
  const image = page.locator("#gallery-image");
  const path = `/images/${name}.webp`;
  const hash = release.assets[path].sha256.slice(0, 12);
  await expect(image).toHaveAttribute("src", `${path}?v=${release.version}-${hash}`);
  await image.evaluate(img => img.decode());
  await page.locator("#gallery-explore").click();
  await expect(page.locator("#gallery-dialog")).toBeHidden();
}

for (const phone of [false, true]) {
  test.describe(phone ? "phone" : "desktop", () => {
    test.use({
      viewport: phone ? { width: 390, height: 844 } : { width: 1440, height: 900 },
      hasTouch: phone, isMobile: phone,
    });

    test("CKK entrance, stonework and forecourt reopen their distinct 3D views", async ({ page }) => {
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      await page.goto("/#CKK");
      await expect(page.locator("canvas")).toHaveAttribute("data-detail-ready", "exterior-CKK", { timeout: 60000 });
      const detail = page.locator("#detail-view");
      const exterior = page.locator("#exterior-view");
      await expect(detail).toHaveText("入口细节");
      await detail.click();
      await expect(detail).toHaveAttribute("aria-pressed", "true");
      await expect(page.locator("#context-toggle")).toHaveAttribute("aria-pressed", "true");
      await exterior.click();
      await explore(page, "ckk-entrance");
      await expect(detail).toHaveAttribute("aria-pressed", "true");
      await expect(page.locator("#context-toggle")).toHaveAttribute("aria-pressed", "true");
      await explore(page, "ckk-stone-arch");
      await expect(exterior).toHaveAttribute("aria-pressed", "true");
      await expect(detail).toHaveAttribute("aria-pressed", "false");
      await explore(page, "ckk-forecourt");
      await expect(page.locator("#detail-panel")).toBeHidden();
      await expect(page.locator("#view-mode")).toHaveText("CKK前庭");
      await expect(page.locator("#fallback")).toBeHidden();
      expect(errors).toEqual([]);
    });
  });
}
