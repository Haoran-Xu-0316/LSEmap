import { test, expect } from "@playwright/test";
import { createServer } from "vite";
import { mkdir, writeFile, readFile } from "node:fs/promises";
import * as THREE from "three";
import { createGroundTextureState } from "../src/ground-textures.js";
import { applySurfaceDetail, outdoorSurfaceKind, refineMaterialFinish } from "../src/surface-materials.js";
import { createStreetReflections, disposeStreetReflections, loadStreetReflections, STREET_FRONTS, SIDE_FRONTS, RETURN_FRONTS, STREET_VIEWS, STREET_MAP, STREET_GRID, streetTile } from "../src/street-reflections.js";

async function modelDocument(url) {
  const bytes = await readFile("web/public" + url);
  return JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)));
}

test("desktop, mobile and detail models agree on exterior finishes", async () => {
  const catalogue = JSON.parse(await readFile("web/public/models/catalogue.json"));
  const mobile = JSON.parse(await readFile("web/public/models/mobile-campus.json"));
  const campus = await modelDocument("/models/campus.glb");
  const touch = await modelDocument(mobile.url);
  const state = createStreetReflections();

  function finishes(doc, code) {
    const front = state.fronts.get(code);
    const result = {};
    for (const node of doc.nodes) {
      if (node.mesh == null || node.extras?.buildingCode !== code) continue;
      for (const primitive of doc.meshes[node.mesh].primitives) {
        const {name, extras, pbrMetallicRoughness: pbr, alphaMode} = doc.materials[primitive.material];
        const key = name.replace(/^WEB_(?:DETAIL_)?/, "");
        if (extras?.webSurfaceRole !== "glazing" &&
            !/^(?:CBG194_.*powdercoat|CBG204_teaching_.*shade|MAR314_.*stone|OLD321_Clare_cobalt_steel)/.test(key)) continue;
        const [r, g, b, opacity] = pbr.baseColorFactor;
        const pane = new THREE.MeshStandardMaterial({
          name, color: new THREE.Color(r, g, b), opacity, transparent: alphaMode === "BLEND",
          roughness: pbr.roughnessFactor ?? 1, metalness: pbr.metallicFactor ?? 1,
        });
        pane.userData = {...extras};
        refineMaterialFinish(pane, null, front);
        const shader = {uniforms: {}, fragmentShader: "#include <opaque_fragment>"};
        pane.onBeforeCompile(shader);
        result[key] = {
          color: pane.color.toArray(), glow: pane.emissive.toArray(), opacity: pane.opacity,
          roughness: pane.roughness, street: Boolean(shader.uniforms.streetMap),
        };
        pane.dispose();
      }
    }
    return result;
  }

  const all = {};
  try {
    for (const {code, detailedExterior} of catalogue.buildings) {
      const reference = finishes(campus, code);
      if (state.fronts.has(code)) expect(Object.keys(reference).length, code).toBeGreaterThan(0);
      expect(finishes(touch, code), code).toEqual(reference);
      expect(finishes(await modelDocument(detailedExterior.url), code), code).toEqual(reference);
      Object.assign(all, reference);
    }
    for (const [name, roughness] of [
      ["OLD325_SSC_frosted_glass_film", .46], ["OLD_LANTERN163_opal", .38],
      ["PAR296_soft_glass_manifestation", .82], ["POR300_textured_glass_block", .29],
    ]) {
      expect(all[name].roughness, name).toBeCloseTo(roughness);
      expect(all[name].street, name).toBe(false);
    }
    const doors = all.MAR314_door_clear_glass;
    expect(doors.street).toBe(true);
    expect(doors.opacity).toBeCloseTo(.27);
    expect(Math.max(...doors.color)).toBeLessThan(.06);
    expect(all.MAR314_portland_stone.glow[0]).toBeGreaterThan(all.MAR314_stone_recess.glow[0]);
    const roof = all.CBG203_ROOF_pale_green_screen;
    expect(roof.color[1]).toBeGreaterThan(roof.color[0]);
    expect(all["CBG194_red_powdercoat.001"].color[1]).toBeLessThan(all["CBG194_orange_powdercoat.001"].color[1]);
  } finally {
    disposeStreetReflections(state);
  }
});

test("every glazed building has a street projection and each side uses a distinct tile", async () => {
  const doc = await modelDocument("/models/campus.glb");
  const glazed = doc.nodes.filter(n => n.mesh !== undefined && n.extras?.buildingCode &&
    !["CONTEXT", "SITE", "LANDSCAPE"].includes(n.name) &&
    doc.meshes[n.mesh].primitives.some(p=>doc.materials[p.material].extras?.webSurfaceRole==="glazing"));
  expect(glazed.length).toBeGreaterThan(0);
  expect(STREET_FRONTS.map(([code])=>code).sort()).toEqual(glazed.map(n=>n.extras.buildingCode).sort());
  const state = createStreetReflections();
  expect(new Set(SIDE_FRONTS.map(([code]) => code)).size).toBe(25);
  expect(new Set(RETURN_FRONTS.map(([code]) => code)).size).toBe(16);
  expect(STREET_VIEWS).toHaveLength(72);
  for (const [code, bearing] of STREET_FRONTS) {
    const side = SIDE_FRONTS.find(([id]) => id === code);
    const uniforms = state.fronts.get(code);
    const third = RETURN_FRONTS.find(([id]) => id === code);
    if (third) {
      expect(side, code).toBeDefined();
      for (const direction of [bearing, side[1]]) {
        expect(Math.cos((direction - third[1]) * Math.PI / 180), code).toBeLessThan(2 * .94 ** 2 - 1);
      }
      expect(uniforms.returnPlane.value.z).toBe(third[2]);
      expect(uniforms.returnTile.value.z).toBe(third[3]);
    } else {
      expect(uniforms.returnPlane).toBe(uniforms.streetPlane);
      expect(uniforms.returnTile).toBe(uniforms.streetTile);
    }
    if (side) {
      // A normal must not be inside both .94 alignment cones at once.
      expect(Math.cos((bearing - side[1]) * Math.PI / 180), code).toBeLessThan(2 * .94 ** 2 - 1);
      expect(uniforms.sidePlane).not.toBe(uniforms.streetPlane);
      expect(uniforms.sideTile).not.toBe(uniforms.streetTile);
    } else {
      expect(uniforms.sidePlane).toBe(uniforms.streetPlane);
      expect(uniforms.sideTile).toBe(uniforms.streetTile);
    }
  }
  const { columns, rows } = STREET_GRID;
  const occupied = new Set();
  for (const index of STREET_VIEWS.keys()) {
    const {x,y,size}=streetTile(index);
    expect(x+size).toBeLessThanOrEqual(columns);
    expect(y+size).toBeLessThanOrEqual(rows);
    for (let i=2*x; i<2*(x+size); i++) for (let j=2*y; j<2*(y+size); j++) {
      const cell=i+2*columns*j;
      expect(occupied.has(cell)).toBe(false);
      occupied.add(cell);
    }
  }
  expect(occupied.size).toBe(4 * columns * rows);
  expect(() => streetTile(STREET_VIEWS.length)).toThrow(RangeError);
});

for (const mobile of [false, true]) test.describe(mobile ? "mobile" : "desktop", () => {
  test.use({ hasTouch: mobile });
  test("opposite elevations move with the view and reuse the same draw calls", async ({page}) => {
    test.setTimeout(210000);
    const errors = [], maps = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
    page.on("request", req => { if (new URL(req.url()).pathname === STREET_MAP) maps.push(req.url()); });
    const server = await createServer({
      server: {host:"127.0.0.1",port:0}, logLevel:"error",
      plugins:[{name:"glass-test", configureServer(vite) {
        vite.middlewares.use("/__street-test", (_,res) => {
          res.setHeader("Content-Type","text/html");
          res.end('<link rel="icon" href="/favicon.svg"><div id="map" style="width:512px;height:384px"></div><div id="labels"></div>');
        });
      }}],
    });
    try {
      await server.listen();
      await page.goto("http://127.0.0.1:" + server.httpServer.address().port + "/__street-test");
      const shots = JSON.parse(await readFile("web/tools/gallery-views.json", "utf8"));
      const pose = name => shots.find(job => job.name === name).view;
      const report = await page.evaluate(async ({mobile, north, tower}) => {
        const {CampusViewer} = await import("/src/viewer.js");
        const {STREET_FRONTS, SIDE_FRONTS, RETURN_FRONTS} = await import("/src/street-reflections.js");
        const {buildings,sourceModelSha256} = await (await fetch("/models/catalogue.json")).json();
        const viewer = new CampusViewer(document.querySelector("#map"), document.querySelector("#labels"),
          buildings, () => {}, () => {throw Error("Context lost");}, () => {}, sourceModelSha256);
        if (viewer.budget.mobile !== mobile) throw Error("Incorrect campus profile");
        await viewer.load();
        await viewer.environmentReady;
        const {renderer,streetReflections} = viewer;
        const width = 432, height = 324;
        const camera = viewer.camera.clone(), scene = viewer.scene.clone(false);
        camera.fov = 52;
        camera.aspect = width / height;
        camera.clearViewOffset();
        camera.updateProjectionMatrix();
        scene.add(viewer.sun.clone(), viewer.fill.clone());
        const target = renderer.getRenderTarget();
        renderer.setSize(width, height, false);
        renderer.setRenderTarget(null);
        const gl = renderer.getContext();
        const pixels = () => {
          renderer.render(scene,camera);
          const data = new Uint8Array(gl.drawingBufferWidth*gl.drawingBufferHeight*4);
          gl.readPixels(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight,gl.RGBA,gl.UNSIGNED_BYTE,data);
          return {data, calls:renderer.info.render.calls};
        };
        function compare(group, front, angle, side = false) {
          const [,bearing,plane,centre,distance] = front;
          const a=bearing*Math.PI/180, x=Math.cos(a), z=Math.sin(a);
          const coords=(y,depth,s)=>[x*(plane+depth)-z*(centre+s),y,z*(plane+depth)+x*(centre+s)];
          const eye = Math.min(11,distance*.74);
          // Sightlines face occupied shop windows or tree crowns at these fronts.
          // Aim between the two belt courses on the Aldwych frontage.
          const height = side && front[0] === "61A" ? 10.0 : side && front[0] === "49L" ? 5.5 : { MAR:3.3, SAL:5.5, "5LF":5, CLM:5.5, OCS:2.1,
            PAR:3.7, PEA:3, LAK:3, GIV:3.2, POR:3.1, SHF:4 }[front[0]] ?? 8;
          camera.position.set(...coords(front[0]==="MAR" ? 2.35 : height+.5, eye, angle*eye));
          camera.lookAt(...coords(height, 0, 0));
          const model = group.clone();
          model.visible=true;
          scene.add(model);
          const uniforms = streetReflections.fronts.get(front[0]);
          const testPlane = side === 'return' ? uniforms.returnPlane : uniforms.sidePlane;
          const tile = side === 'return' ? uniforms.returnTile : uniforms.sideTile;
          const savedPlane = testPlane.value, savedTile = tile.value;
          // For a return face, compare with the primary street still enabled.
          // A neighbouring window on the primary face cannot pass this test.
          if (side) {
            testPlane.value = uniforms.streetPlane.value;
            tile.value = uniforms.streetTile.value;
          } else streetReflections.streetReady.value = 0;
          // A load invalidates the viewer's cached shadows. Resolve them first
          // so the two samples differ solely by the reflection uniform.
          renderer.shadowMap.needsUpdate = true;
          renderer.render(scene,camera);
          const off = pixels();
          testPlane.value = savedPlane;
          tile.value = savedTile;
          streetReflections.streetReady.value = 1;
          const on = pixels();
          scene.remove(model);
          let changed = 0, peak = 0;
          for (let i=0;i<off.data.length;i+=4) {
            const delta = Math.max(Math.abs(on.data[i]-off.data[i]),
              Math.abs(on.data[i+1]-off.data[i+1]), Math.abs(on.data[i+2]-off.data[i+2]));
            if (delta>=2) changed++;
            peak=Math.max(peak,delta);
          }
          return {changed,peak,draws:on.calls,extraDraws:on.calls-off.calls};
        }
        // A straight street probe cannot see the V-shaped return. Measure
        // reflections on the real doors either side of the apex in the published
        // view, then on the tower with only the sky reflection switched off.
        function compareOpening(group, view, uniform, split) {
          const model = group.clone();
          model.visible = true;
          scene.add(model);
          camera.position.fromArray(view.position);
          camera.lookAt(...view.target);
          camera.fov = view.fov;
          camera.updateProjectionMatrix();
          renderer.shadowMap.needsUpdate = true;
          uniform.value = 0;
          pixels();
          const off = pixels();
          uniform.value = 1;
          const on = pixels();
          scene.remove(model);
          camera.fov = 52;
          camera.updateProjectionMatrix();
          const counts = [0, 0];
          for (let i = 0; i < on.data.length; i += 4) {
            const x = (i / 4 % gl.drawingBufferWidth) / gl.drawingBufferWidth;
            const y = 1 - Math.floor(i / 4 / gl.drawingBufferWidth) / gl.drawingBufferHeight;
            if (split && (y < .37 || y > .80 || Math.abs(x - split) < .04)) continue;
            const difference = Math.max(...[0, 1, 2].map(c => Math.abs(on.data[i+c] - off.data[i+c])));
            if (difference >= 2) counts[x < split ? 0 : 1]++;
          }
          return { counts, extraDraws: on.calls - off.calls };
        }
        try {
          if (!streetReflections.streetReady.value) throw Error("Street image failed");
          if (!streetReflections.skyReady.value) throw Error("Daylight backdrop failed");
          const rows = [];
          for (const front of STREET_FRONTS) {
            const [code] = front;
            const building = buildings.find(b=>b.code===code);
            const exterior = await viewer.loadExterior(building);
            const overview = viewer.groups.get(code);
            const views = (projection, side) => ({
              overview: compare(overview, projection, .1, side),
              exterior: compare(exterior, projection, .1, side),
              oblique: compare(exterior, projection, -.45, side),
            });
            const secondary = SIDE_FRONTS.find(([id]) => id === code);
            const third = RETURN_FRONTS.find(([id]) => id === code);
            const opening = code === 'MAR' || code === 'CBG'
              ? [overview, exterior].map(group => code === 'MAR'
                ? compareOpening(group, north, streetReflections.streetReady, .754)
                : compareOpening(group, tower, streetReflections.skyReady, 0))
              : undefined;
            rows.push({code, opening, ...views(front, false), side: secondary && views(secondary, 'side'),
              third: third && views(third, 'return')});
          }
          return rows;
        } finally {
          renderer.setRenderTarget(target);
          viewer.dispose();
        }
      }, {mobile, north:pose("mar-entrance"), tower:pose("cbg-square-upper-stair-glazing")});
      await mkdir("result/web",{recursive:true});
      const name = mobile ? "street-reflections-mobile" : "street-reflections";
      await writeFile(`result/web/${name}.json`,JSON.stringify(report,null,2));
      expect(errors).toEqual([]);
      expect(maps).toHaveLength(1);
      expect(report.map(r=>r.code)).toEqual(STREET_FRONTS.map(r=>r[0]));
      expect(report.filter(row => row.side).length).toBe(SIDE_FRONTS.length);
      expect(report.filter(row => row.third).length).toBe(RETURN_FRONTS.length);
      for (const row of report) {
        for (const sample of row.opening ?? []) {
          expect(sample.extraDraws).toBe(0);
          expect(sample.counts[1], row.code + " right pane").toBeGreaterThan(100);
          if (row.code === "MAR") expect(sample.counts[0], "MAR left pane").toBeGreaterThan(100);
        }
        for (const view of [row, row.side, row.third].filter(Boolean)) {
          for (const sample of [view.overview, view.exterior, view.oblique]) {
            expect(sample.extraDraws, row.code).toBe(0);
            expect(sample.changed, row.code).toBeGreaterThan(100);
          }
        }
      }
    } finally { await server.close(); }
  });
});

test("public glass keeps authored transparency and interiors have no street sampler", () => {
  const state = createStreetReflections();
  for (const [name, code, role] of [
    ["Facade_glass", "OLD", "glazing"], ["Room_glass", null, "glazing"],
    ["GLAZING_stone", "CBG", "opaque"],
  ]) {
    const material = new THREE.MeshStandardMaterial({name, transparent: true, opacity: .16});
    material.userData.webSurfaceRole = role;
    const front = state.fronts.get(code);
    refineMaterialFinish(material, null, front);
    const shader = {uniforms: {}, fragmentShader: "#include <opaque_fragment>"};
    material.onBeforeCompile(shader);
    expect(material.opacity).toBeCloseTo(.16);
    if (role === "glazing") {
      expect(shader.fragmentShader).toContain("glazingGrazing");
      expect(material.depthWrite).toBe(false);
      expect(material.forceSinglePass).toBe(true);
    }
    if (name === "Facade_glass") {
      expect(shader.uniforms.streetMap).toBe(state.streetMap);
      expect(shader.uniforms.streetPlane).toBe(front.streetPlane);
    } else {
      expect(shader.uniforms.streetMap).toBeUndefined();
    }
  }
});

test("the optional map never delays entry or leaks a late bitmap on exit", async () => {
  const oldFetch = globalThis.fetch, oldCreate = globalThis.createImageBitmap;
  let closed = 0, resets = 0;
  const viewer = {
    streetReflections: createStreetReflections(), loadController: new AbortController(),
    canvas: {dataset:{}}, renderPipeline: {resetHistory() { resets++; }},
  };
  try {
    globalThis.fetch = async () => ({ok: false});
    expect(await loadStreetReflections(viewer)).toBe(false);
    expect(viewer.canvas.dataset.streetReflections).toBe("fallback");
    expect(viewer.streetReflections.streetMap.value).toBeNull();
    globalThis.fetch = async () => ({ok: true, blob: async () => new Blob()});
    // An older layout must be released without ever being bound to a window.
    const stale = {width:1280, height:1120, closed:false, close() { this.closed=true; }};
    globalThis.createImageBitmap = async () => stale;
    expect(await loadStreetReflections(viewer)).toBe(false);
    expect(stale.closed).toBe(true);
    expect(viewer.streetReflections.streetMap.value).toBeNull();
    expect(viewer.streetReflections.streetReady.value).toBe(0);
    expect(resets).toBe(0);
    const bitmap = () => ({
      width:STREET_GRID.columns*STREET_GRID.tileWidth,
      height:STREET_GRID.rows*STREET_GRID.tileHeight,
      close() { closed++; }
    });
    globalThis.createImageBitmap = async () => bitmap();
    expect(await loadStreetReflections(viewer)).toBe(true);
    expect(resets).toBe(1);
    disposeStreetReflections(viewer.streetReflections);
    expect(closed).toBe(1);
    globalThis.createImageBitmap = async () => {
      viewer.disposed = true;
      viewer.loadController.abort();
      return bitmap();
    };
    expect(await loadStreetReflections(viewer)).toBe(false);
    expect(closed).toBe(2);
    expect(resets).toBe(1);
    expect(viewer.streetReflections.streetMap.value).toBeNull();
    expect(viewer.streetReflections.streetReady.value).toBe(0);
  } finally {
    globalThis.fetch = oldFetch;
    if (oldCreate) globalThis.createImageBitmap = oldCreate;
    else delete globalThis.createImageBitmap;
  }
});

test("Houghton steps and Centre Building terrace keep their own slab joints and tones", () => {
  const ground = createGroundTextureState();
  for (const suffix of ["OLD293_HOUGHTON_gray_stone", "CBG348_paving",
      "CBG348_paving_lighter", "CBG348_paving_warmer", "CBG348_paving_shaded"]) {
    for (const prefix of ["WEB_", "WEB_DETAIL_"]) {
      const name = prefix + suffix;
      const m = new THREE.MeshStandardMaterial({name, color: 0xb8aa98});
      const color = m.color.clone();
      expect(outdoorSurfaceKind(name)).toBe("stone");
      refineMaterialFinish(m);
      applySurfaceDetail(m, ground);
      const shader = {uniforms:{},vertexShader:"",fragmentShader:"#include <color_fragment>"};
      m.onBeforeCompile(shader);
      expect(m.color.toArray()).toEqual(color.toArray());
      expect(shader.uniforms.groundFinish).toBe(ground.stone);
      expect(shader.fragmentShader).toContain("groundFace");
      expect(shader.fragmentShader).not.toContain("slabVisibility");
    }
  }
  expect(outdoorSurfaceKind("WEB_OLD293_HOUGHTON_tactile")).toBeNull();
  expect(outdoorSurfaceKind("WEB_CBG348_paving_joint")).toBeNull();
});

test('clear exterior glass transmits the original backdrop without bleaching the view', () => {
  const state = createStreetReflections();
  function sample(code, name, shade, opacity, options = {}) {
    const pane = new THREE.MeshStandardMaterial({
      name, color: new THREE.Color(...shade), transparent: true, opacity, ...options,
    });
    pane.userData.webSurfaceRole = 'glazing';
    const front = state.fronts.get(code);
    refineMaterialFinish(pane, null, front);
    const first = pane.color.clone();
    refineMaterialFinish(pane, null, front);
    expect(pane.color.equals(first)).toBe(true);
    expect(pane.opacity).toBe(opacity);
    const result = pane.color.toArray();
    pane.dispose();
    return result;
  }
  const bright = [.78, .83, .84];
  const brightDetail = sample('SAW', 'WEB_DETAIL_SAW206_north_fold_clear_glazing_dielectric', bright, .55);
  expect(brightDetail).toEqual(sample('SAW', 'WEB_SAW206_north_fold_clear_glazing_dielectric', bright, .55));
  expect(brightDetail[0]).toBeLessThan(brightDetail[1]);
  expect(brightDetail[1]).toBeLessThan(brightDetail[2]);
  expect(Math.max(...brightDetail)).toBeLessThan(.17);
  const neutral = [.72, .72, .72];
  const dark = [.06, .06, .06];
  for (const [code, name, shade, options] of [
    [null, 'room_glass', neutral, {}], ['OLD', 'OLD325_SSC_frosted_glass_film', neutral, {}],
    ['SAW', 'opaque_glass', neutral, {transparent:false}], ['SAW', 'dark_glass', dark, {}],
    ['PAR', 'soft_glass_manifestation', neutral, {}], ['OLD', 'OLD_LANTERN163_opal', neutral, {}],
  ]) {
    const color = sample(code, name, shade, .55, options);
    color.forEach((v,i) => expect(v, name).toBeCloseTo(shade[i], 6));
  }
  disposeStreetReflections(state);
});
