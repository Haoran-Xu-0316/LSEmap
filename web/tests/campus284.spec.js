import { test, expect, devices } from "@playwright/test";
import { readFile } from "node:fs/promises";

const readJson = async path => JSON.parse(await readFile(path, "utf8"));

test("new campus files preserve the earlier room and unrelated facade assets", async () => {
  const before = await readJson("result/web/release284/catalogue-before.json");
  const after = await readJson("dist/models/catalogue.json");
  expect(after.version).toBe("284");
  expect(after.buildings.map(b => b.code)).toEqual(before.buildings.map(b => b.code));
  expect(after.generatedTextures).toEqual(before.generatedTextures);
  const changedExteriors = new Set(["SAW", "CBG", "LRB"]);
  for (const previous of before.buildings) {
    const current = after.buildings.find(b => b.code === previous.code);
    if (changedExteriors.has(current.code)) {
      expect(current.detailedExterior.sha256).not.toBe(previous.detailedExterior.sha256);
    } else {
      expect(current.detailedExterior, current.code).toEqual(previous.detailedExterior);
    }
    if (!["SAW", "LRB"].includes(current.code)) {
      expect(current.detailedInterior, current.code).toEqual(previous.detailedInterior);
    }
    expect(current.interiorSpaces, current.code).toEqual(previous.interiorSpaces);
  }
  expect(after.buildings.flatMap(b => b.interiorSpaces ?? [])).toHaveLength(35);
});

for (const mobile of [false, true]) {
  test(`reviewed facade and public structure load on ${mobile ? "mobile" : "desktop"}`, async ({ browser }) => {
    const release = await readJson("dist/release.json");
    const viewerModule = Object.keys(release.assets).find(path => /^\/assets\/viewer-.*\.js$/.test(path));
    const probes = await readJson("result/blender/stage284/production-probes.json");
    const context = await browser.newContext(mobile ? {
      ...devices["iPhone 13"], userAgent: `${devices["iPhone 13"].userAgent} EdgiOS/131.0`,
    } : { viewport: { width: 1200, height: 900 } });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    try {
      await page.route("**/__campus284", route => route.fulfill({ contentType: "text/html", body: `<!doctype html>
        <link rel="icon" href="data:,"><style>body{margin:0}#map{width:100vw;height:100vh}</style>
        <div id="map"></div><div id="labels"></div><script type="module">
          import { CampusViewer } from '${viewerModule}';
          window.catalogue = await (await fetch('/models/catalogue.json')).json();
          window.viewer = new CampusViewer(document.querySelector('#map'), document.querySelector('#labels'),
            catalogue.buildings, () => {}, () => { throw Error('WebGL context lost'); }, () => {}, catalogue.sourceModelSha256);
          viewer.loadCampusExteriors = async () => {};
          await viewer.load(); await viewer.environmentReady; window.ready = true;
        </script>` }));
      await page.goto("http://127.0.0.1:4174/__campus284");
      await page.waitForFunction(() => window.ready === true, null, { timeout: 90000 });
      expect(await page.evaluate(() => viewer.budget.mobile)).toBe(mobile);
      for (const code of ["CBG", "SAW", "LRB"]) {
        const result = await page.evaluate(async ({ code, probes }) => {
          const building = catalogue.buildings.find(b => b.code === code);
          const overview = viewer.groups.get(code);
          const materials = group => {
            const found = [];
            group.traverse(object => {
              if (object.isMesh) found.push(...[object.material].flat());
            });
            return found;
          };
          const glass = group => materials(group).find(m => m.name.includes("CBG284_teaching_closed_glass"));
          const pane = code === "CBG" ? glass(overview) : null;
          const surfaceHits = (group, prefix) => {
            viewer.scene.updateMatrixWorld(true);
            const vector = point => viewer.controls.target.clone().set(point[0], point[2], -point[1]);
            const hits = [];
            for (const probe of probes) {
              viewer.raycaster.set(vector(probe.origin), vector(probe.direction));
              viewer.raycaster.far = probe.distance + 0.015;
              const rendered = viewer.raycaster.intersectObject(group, true).some(hit => {
                const material = Array.isArray(hit.object.material) ? hit.object.material[hit.face.materialIndex] : hit.object.material;
                return probe.materials.some(name => material.name === prefix + name) && Math.abs(hit.distance - probe.distance) < 0.006;
              });
              if (rendered) hits.push(probe.object);
            }
            viewer.raycaster.far = Infinity;
            return [...new Set(hits)];
          };
          const overviewHits = surfaceHits(overview, "WEB_");
          viewer.select(building);
          await viewer.upgradeModel(building, "exterior");
          const detail = viewer.exteriors.get(code);
          if (!detail || !detail.visible) throw Error(`Missing visible exterior for ${code}`);
          const detailPane = code === "CBG" ? glass(detail) : null;
          const glaze = material => material ? { side: material.side, opacity: material.opacity, closed: material.userData.webClosedGlazing } : null;
          const groups = [];
          const detailHits = surfaceHits(detail, "WEB_DETAIL_");
          if (code === "SAW") {
            await viewer.showInterior(building);
            await viewer.upgradeModel(building, "interior");
            viewer.activeDetail.group.traverse(object => {
              if (object.userData.interiorDisplayGroup) groups.push(object.userData.interiorDisplayGroup);
            });
          }
          return { pane: glaze(pane), detailPane: glaze(detailPane), overviewHits, detailHits, groups, lost: viewer.renderer.getContext().isContextLost() };
        }, { code, probes: probes.filter(p => p.code === code && (code === "LRB" || /roof83_(?:metal_fields|pv_modules)/.test(p.object))) });
        expect(result.lost).toBe(false);
        if (code === "CBG") {
          for (const pane of [result.pane, result.detailPane]) {
            expect(pane).toMatchObject({ side: 0, closed: true });
            expect(pane.opacity).toBeCloseTo(0.4);
          }
        } else {
          expect(result.detailHits).toHaveLength(code === "SAW" ? 2 : 3);
          expect(result.overviewHits.sort()).toEqual(result.detailHits.sort());
        }
        if (code === "SAW") {
          expect(result.groups).toEqual(expect.arrayContaining(["floors", "lower-stairs", "stair-3-4", "stair-4-5", "stair-5-6"]));
        }
      }
      expect(errors).toEqual([]);
    } finally {
      await page.evaluate(() => window.viewer?.dispose()).catch(() => {});
      await context.close();
    }
  });
}
