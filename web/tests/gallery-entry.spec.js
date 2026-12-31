import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { detailFor } from "../src/content.js";
import { galleryCaptureFor, isEntranceView } from "../src/gallery-images.js";

const { buildings } = JSON.parse(await readFile("dist/models/catalogue.json", "utf8"));
const { images, version } = JSON.parse(await readFile("dist/gallery-manifest.json", "utf8"));
const records = new Map(images.map(image => [image.name, image]));

test("every displayed photo has a matching building, room, floor or campus camera", () => {
  const reached = new Set();
  const rooms = new Set();
  for (const building of buildings) {
    for (const [name] of detailFor(building).images) {
      const item = records.get(name);
      expect(item, name).toBeDefined();
      expect(galleryCaptureFor(building, item), name).toBe(item);
      reached.add(name);
      if (item.spaceId) rooms.add(item.spaceId);
    }
  }
  expect([...records.keys()].filter(name => !reached.has(name))).toEqual(["campus"]);
  expect(rooms).toEqual(new Set(buildings.flatMap(b => b.interiorSpaces?.map(r => r.id) ?? [])));
});

test("unknown or cross-building poses leave the gallery usable as a still", () => {
  const building = buildings.find(item => item.code === "61A");
  const image = records.get("61a-lobby6-interior");
  for (const invalid of [
    { sectionId: "other" }, { spaceId: "old-606" }, { detail: "exterior-61A" },
    { code: "OLD" }, { mode: "campus" }, { mode: "other" },
    { view: null }, { view: { ...image.view, position: image.view.target } },
    { view: { ...image.view, fov: Infinity } },
  ]) expect(galleryCaptureFor(building, { ...image, ...invalid })).toBeNull();
  expect(galleryCaptureFor(building, records.get("mar-hall"))).toBeNull();
  expect(galleryCaptureFor(building, records.get("pan-faw-entrance"))).toBeNull();
  expect(galleryCaptureFor(building, records.get("saw-globe"))?.mode).toBe("campus");
});

test("entrance state follows camera and street context, including both shared towers", () => {
  for (const code of ["CBG", "LRB", "SAL", "PAN", "FAW"]) {
    const b = buildings.find(item => item.code === code);
    const pose = galleryCaptureFor(b, records.get(b.closeupImage));
    expect(isEntranceView(b, pose), code).toBe(true);
    expect(isEntranceView(b, { ...pose, context: !pose.context })).toBe(false);
    expect(isEntranceView(b, { ...pose, view: { ...pose.view, fov: pose.view.fov + 1 } })).toBe(false);
  }
  expect(isEntranceView(buildings.find(b => b.code === "CBG"), records.get("cbg-revolving-doors"))).toBe(false);
});

// Exercise the strip, the full-size image and floor selection on the
// published edition. A slow catalogue can give the first image a model key.
for (const width of [1440, 390]) {
  test(`library doors, street views and public stair landings open at ${width}px`, async ({page}) => {
    test.setTimeout(155000);
    await page.emulateMedia({reducedMotion:"reduce"});
    await page.setViewportSize({width, height: width === 390 ? 844 : 1000});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const canvas = page.locator("canvas");
    const open = async name => {
      const record = records.get(name);
      const disclosure = page.locator('#detail-disclosure[aria-expanded="false"]');
      if (width === 390 && await disclosure.isVisible()) await disclosure.click();
      const strip = page.locator(`.detail-gallery img[data-gallery-name="${name}"]`);
      await strip.click();
      const image = page.locator("#gallery-image");
      await expect(image).toBeVisible();
      const url = new URL(await image.getAttribute("src"), page.url());
      expect(url.pathname).toBe(`/images/${name}.webp`);
      const early = [record.sourceModelSha256, record.modelAssetsSha256, record.rendererSha256]
        .map(value => value.slice(0,12)).join("-");
      expect([record.sha256.slice(0,12), early, record.sourceModelSha256.slice(0,12)]
        .map(key => `${version}-${key}`)).toContain(url.searchParams.get("v"));
      await expect(page.locator("#gallery-explore")).toBeVisible();
      await page.locator("#gallery-dialog [data-close]").click();
    };
    for (const [code, views] of [
      ["LRB", ["lrb-watkins-front", "lrb-gallery-window", "lrb-watkins-entrance"]],
      ["OLD", ["old-entablature"]],
      ["MAR", ["LIF-park-public", "LIF-bandstand"]],
      ["SAW", []],
    ]) {
      await page.goto("/#" + code);
      await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-" + code, {timeout:60000});
      for (const name of views) await open(name);
    }
    await page.locator("#interior-view").click();
    await expect(canvas).toHaveAttribute("data-detail-ready", "interior-SAW", {timeout:60000});
    const landings = images.filter(record => record.code === "SAW" && record.sectionId);
    expect(landings.map(image => image.sectionId).sort())
      .toEqual(["6", "stair-1-2", "stair-2-3", "stair-3-4", "stair-4-5", "stair-5-6"]);
    for (const record of landings) {
      await page.locator("#interior-level").selectOption(record.sectionId);
      await expect(canvas).toHaveAttribute("data-interior-section", record.sectionId);
      await open(record.name);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(errors).toEqual([]);
  });
}

async function enter(page, name) {
  const card = page.locator(".detail-gallery button").filter({ has: page.locator(`img[src*="/${name}-strip.webp"]`) });
  await card.click();
  await page.locator("#gallery-explore").click();
  await expect(page.locator("#gallery-dialog")).toBeHidden();
}

test("gallery floor selection survives the detail upgrade, then returns to all floors", async ({ page }) => {
  await page.goto("/#61A");
  const canvas = page.locator("canvas");
  await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-61A", { timeout: 60000 });
  await enter(page, "61a-lobby4-interior");
  const level = page.locator("#interior-level");
  await expect(canvas).toHaveAttribute("data-detail-ready", "interior-61A");
  await expect(canvas).toHaveAttribute("data-interior-section", "lobby-4");
  await expect(level).toHaveValue("lobby-4");
  await level.selectOption("lobby-6");
  await expect(canvas).toHaveAttribute("data-interior-section", "lobby-6");
  await level.selectOption("all");
  await expect(canvas).toHaveAttribute("data-interior-section", "all");
  await page.locator("#exterior-view").click();
  await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-61A");
  await expect(level).toBeHidden();
});

test("enter the requested room directly and cancel it when the exterior is selected", async ({ page }) => {
  const requests = [];
  page.on("request", req => requests.push(new URL(req.url()).pathname));
  await page.goto("/#OLD");
  const canvas = page.locator("canvas");
  await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-OLD", { timeout: 60000 });
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route("**/models/details/old-606-interior-*", async route => {
    await gate;
    await route.continue().catch(() => {});
  });
  try {
    await enter(page, "old-606-teaching-wall-interior");
    await expect.poll(() => requests.some(path => path.includes("old-606-interior-"))).toBe(true);
    await page.locator("#exterior-view").click();
    await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-OLD");
  } finally {
    release();
  }
  await enter(page, "old-126-seating-interior");
  await expect(canvas).toHaveAttribute("data-detail-ready", "interior-OLD:old-126");
  await expect(page.locator("#interior-space")).toHaveValue("old-126");
  expect(requests.filter(path => /^\/models\/(?:details\/)?old-interior(?:-[a-f\d]+)?\.glb(?:\.gz)?$/.test(path))).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`entrance controls and gallery agree at ${width}px`, async ({ page }) => {
    test.setTimeout(180000);
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    const closeup = page.locator("#detail-view");
    const exterior = page.locator("#exterior-view");
    const context = page.locator("#context-toggle");
    for (const code of ["CBG", "LRB", "SAL", "PAN", "FAW"]) {
      const building = buildings.find(item => item.code === code);
      const street = String(Boolean(building.detailView.context));
      await page.goto("/#" + code);
      const canvas = page.locator("canvas");
      await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-" + code, { timeout: 60000 });
      await expect(closeup).toHaveText(building.detailView.label);
      await closeup.click();
      await expect(context).toHaveAttribute("aria-pressed", street);
      await exterior.click();
      await expect(closeup).toHaveAttribute("aria-pressed", "false");
      if (width === 390) await page.locator("#detail-disclosure").click();
      await enter(page, building.closeupImage);
      await expect(closeup).toHaveAttribute("aria-pressed", "true");
      await expect(exterior).toHaveAttribute("aria-pressed", "false");
      await expect(context).toHaveAttribute("aria-pressed", street);
      await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-" + code);
      if (width !== 390) await expect(closeup).toBeFocused();
      if (code === "CBG") {
        if (width === 390) await page.locator("#detail-disclosure").click();
        await enter(page, "cbg-revolving-doors");
        await expect(exterior).toHaveAttribute("aria-pressed", "true");
        await expect(closeup).toHaveAttribute("aria-pressed", "false");
      }
    }
  });

  test(`49L street context is reversible from the entrance and gallery at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    await page.goto("/#49L");
    const canvas = page.locator("canvas");
    const context = page.locator("#context-toggle");
    await expect(canvas).toHaveAttribute("data-detail-ready", "exterior-49L", { timeout: 60000 });
    await page.locator("#detail-view").click();
    await expect(context).toBeEnabled();
    await expect(context).toHaveAttribute("aria-pressed", "true");
    await context.click();
    await expect(context).toHaveAttribute("aria-pressed", "false");
    await expect(canvas).toHaveAttribute("data-local-street", "49L", { timeout: 60000 });
    await context.click();
    await expect(canvas).not.toHaveAttribute("data-local-street", /.+/);
    await expect(page.locator("#detail-view")).toHaveAttribute("aria-pressed", "true");
    await page.locator("#exterior-view").click();
    await expect(context).toHaveAttribute("aria-pressed", "false");
    if (width === 390) await page.locator("#detail-disclosure").click();
    await enter(page, "49l-corner-entrance");
    await expect(context).toHaveAttribute("aria-pressed", "true");
    await expect(context).toBeEnabled();
    await expect(canvas).not.toHaveAttribute("data-local-street", /.+/);
  });
}
