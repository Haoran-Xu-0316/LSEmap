import { test, expect } from "@playwright/test";
import { createServer } from "vite";
import * as THREE from "three";
import { applySurfaceDetail, refineMaterialFinish } from "../src/surface-materials.js";
import { createStreetReflections } from "../src/street-reflections.js";

test("only recessed street finishes receive the entrance daylight falloff", () => {
  const { fronts } = createStreetReflections();
  const foyer = "OLD196_FOYER_neutral_limestone_slabs";
  const reveal = "CKK291_muted_entrance_reveal";
  for (const prefix of ["WEB_", "WEB_DETAIL_"]) {
    for (const [name, code, plane] of [
      [foyer, "OLD", 33.32],
      [reveal, "CKK", -50.59],
      ["KSW364_blind", "KSW", 94.5366],
      ["61A364_walnut", "61A", 134.9156],
      ["COL364_brick", "COL", 92.5681],
      ["PEL365_lining", "PEL", -10.068436], ["PEL365_oak", "PEL", -10.068436],
      ["STC365_recess", "STC", -13.65801], ["SAL365_oak", "SAL", 63.825354],
      ["POR366_bindings", "POR", 10.298267], ["POR366_floor", "POR", 10.298267],
      ["POR366_olive", "POR"], ["POR366_display_glass", "POR"], ["POR366_oak", "KSW"],
      ["GIV367_panel", "GIV", -4.339128], ["LCH367_tread", "LCH", 10.041461],
      ["LCH367_displays", "LCH", 10.041461],
      ["GIV367_alehouse_glass", "GIV"], ["GIV367_stone", "GIV"], ["LCH367_door_glass", "LCH"],
      ["LCH367_oak", "GIV"], ["GIV367_iron", "GIV"], ["LCH367_mahogany", "LCH"],
      ["COW368_plaster", "COW", 2.522101], ["LAK368_oak", "LAK", 2.604144],
      ["COW368_glass", "COW"], ["LAK368_print", "LAK"], ["COW368_pavement", "COW"],
      ["COW368_teal", "COW"], ["LAK368_plaster", "COW"],
      ["SAR369_oak", "SAR", 79.778101], ["SAR369_sash_glass", "SAR"],
      ["SAR369_print", "SAR"], ["SAR369_plaster", "COW"],
      ["PEL365_drum_glass", "PEL"], ["PEL365_cladding", "PEL"], ["SAL365_oak"],
      ["STC365_soil", "STC"], ["SAL365_gate_glass", "SAL"],
      ["KSW364_glass", "KSW"], ["KSW364_disc", "KSW"],
      ["COL364_brick", "61A"], ["61A364_walnut"],
      [foyer], [reveal], // Indoor views have their own lighting.
      ["OLD174_foyer_glass", "OLD"],
      ["OLD196_FOYER_warm_disc_diffusers", "OLD"],
      ["OLD313_limestone_ashlar", "OLD"],
      ["CKK291_warm_linear_lighting", "CKK"],
    ]) {
      const material = new THREE.MeshStandardMaterial();
      material.name = prefix + name;
      material.transparent = name.endsWith("glass");
      material.userData.webEmission = /diffusers|lighting/.test(name);
      refineMaterialFinish(material, null, fronts.get(code));
      const shader = { fragmentShader: "#include <opaque_fragment>", uniforms: {} };
      material.onBeforeCompile(shader);
      expect(shader.uniforms.doorPlane?.value.z, material.name).toBe(plane);
      expect(shader.fragmentShader.includes("depthInside")).toBe(plane !== undefined);
      material.dispose();
    }
  }
});

test("Old Building entrance preserves mat grain, foyer shade and the two satin legends", () => {
  const { fronts } = createStreetReflections();
  for (const prefix of ["WEB_", "WEB_DETAIL_"]) {
    const finish = (name, code = "OLD", textured = false) => {
      const material = new THREE.MeshStandardMaterial({name:prefix + name});
      if (textured) material.userData.surfaceDetail = {kind:"noise", scale:24, bump:.001};
      const front = fronts.get(code);
      refineMaterialFinish(material, null, front);
      applySurfaceDetail(material, null, front);
      const shader = {uniforms:{}, vertexShader:"", fragmentShader:"#include <opaque_fragment>"};
      material.onBeforeCompile(shader);
      const color = material.color.clone();
      material.dispose();
      return {color, uniforms:shader.uniforms};
    };
    for (const finishName of ["OLD196_FOYER_neutral_limestone_slabs", "OLD196_FOYER_dark_ribbed_entrance_mat"]) {
      const {uniforms} = finish(finishName, "OLD", true);
      expect(uniforms.surfaceScale.value).toBe(24);
      expect(uniforms.doorPlane.value.z).toBe(33.32);
    }
    const red = "OLD174_foyer_red";
    expect(finish(red).uniforms.foyerBounce.value.x).toBeGreaterThan(finish(red, "CON").uniforms.foyerBounce.value.x);
    const blue = finish("OLD321_Clare_cobalt_steel").color;
    const lettering = finish("OLD297_SSC_satin_gunmetal").color;
    expect(blue.b).toBeGreaterThan(blue.g * 2);
    expect(lettering.g).toBeGreaterThan(blue.g * 3);
    expect(finish("OLD297_SSC_satin_silver").color.g).toBeGreaterThan(lettering.g);
  }
});

test("wood, stone and brick finishes retain the entrance lighting after compilation", () => {
  const { fronts } = createStreetReflections();
  const keys = new Set();
  for (const [name, code, kind, recessed = Boolean(code)] of [
    ["61A364_walnut", "61A", 1], ["61A364_travertine", "61A", 2],
    ["KSW364_field", "KSW", 1], ["COL364_oak", "COL", 1], ["COL364_brick", "COL", null],
    ["POR366_floor", "POR", 1], ["POR366_oak", "POR", 1],
    ["GIV367_oak", "GIV", 1], ["LCH367_oak", "LCH", 1],
    // The mahogany street door shares the interior wood shader but faces daylight.
    ["LCH367_mahogany", "LCH", 1, false],
    ["COW368_oak", "COW", 1], ["LAK368_oak", "LAK", 1], ["COW368_brick", "COW", null, false],
    ["SAR369_oak", "SAR", 1],
    ["PEL365_oak", "PEL", 1], ["STC365_limestone", "STC", 3], ["SAL365_oak", "SAL", 1],
    ["ALD354_walnut", undefined, 1],
  ]) {
    const material = new THREE.MeshStandardMaterial();
    material.name = "WEB_DETAIL_" + name;
    const front = fronts.get(code);
    refineMaterialFinish(material, null, front);
    applySurfaceDetail(material, null, front);
    const shader = { uniforms: {}, vertexShader: "#include <project_vertex>", fragmentShader: "#include <opaque_fragment>" };
    material.onBeforeCompile(shader);
    expect(Boolean(shader.uniforms.doorPlane), name).toBe(recessed);
    if (kind === null) {
      expect(shader.uniforms.surfaceBrick.value.x).toBe(.215);
      expect(shader.vertexShader).toContain('vSurfacePosition.y)');
    } else expect(shader.uniforms.lobbyFinish.value).toBe(kind);
    if (recessed) expect(shader.uniforms.entryIrradiance.value.x).toBeGreaterThan(0);
    else expect(shader.uniforms.entryIrradiance, name).toBeUndefined();
    keys.add(material.customProgramCacheKey());
    material.dispose();
  }
  // Both the brick and the timber have distinct street and recessed variants.
  expect(keys.size).toBe(4);
});

test("Portugal Street joinery and stone keep the same daylight in both meshes", () => {
  const { fronts } = createStreetReflections();
  for (const owner of ["COW", "LAK"]) {
    const surface = (prefix, name) => {
      const material = new THREE.MeshStandardMaterial({ name: prefix + name });
      refineMaterialFinish(material, null, fronts.get(owner));
      const result = [material.color.toArray(), material.emissive.toArray(), material.roughness];
      material.dispose();
      return result;
    };
    const timber = surface("WEB_", "COW333_cream_painted_timber");
    const stone = surface("WEB_", "COW333_Portland_stone");
    expect(timber[1][1]).toBeGreaterThan(stone[1][1]);
    for (const id of ["COW333_cream_painted_timber", "COW333_Portland_stone", "COW217_COW_V118_stone", "COW299_door_dark_warm_timber", owner + "368_print"]) {
      const near = surface("WEB_DETAIL_", id);
      expect(near).toEqual(surface("WEB_", id));
      const lifted = (owner === "COW" || id.startsWith("COW333")) && !id.endsWith("_print");
      expect(near[1][0] > 0, id).toBe(lifted);
    }
  }
});

test("Sardinia painted sashes, stone and lettering agree across zoom levels", () => {
  const { fronts } = createStreetReflections();
  const apply = name => {
    const material = new THREE.MeshStandardMaterial({ name });
    refineMaterialFinish(material, null, fronts.get("SAR"));
    const finish = [material.color.toArray(), material.emissive.toArray(), material.roughness];
    material.dispose();
    return finish;
  };
  for (const id of ["SAR_V119_brick", "SAR_V119_frame", "SAR_V119_stone", "SAR369_bathstone",
    "SAR298_warm_stained_timber", "SAR369_print"]) {
    expect(apply("WEB_DETAIL_" + id)).toEqual(apply("WEB_" + id));
  }
  expect(apply("WEB_SAR_V119_stone")).toEqual(apply("WEB_SAR369_bathstone"));
  expect(apply("WEB_SAR_V119_frame")[1][1]).toBeGreaterThan(.1);
  expect(apply("WEB_SAR369_print")[1]).toEqual([0,0,0]);
});

test("the older windows keep opaque backs and independent street finishes", () => {
  const { fronts } = createStreetReflections();
  for (const prefix of ["WEB_", "WEB_DETAIL_"]) {
    const sample = (code, name, colour, glass) => {
      const m = new THREE.MeshStandardMaterial();
      m.name = prefix + name;
      m.userData.webSurfaceRole = glass ? "glazing" : "opaque";
      m.color.setRGB(...colour);
      refineMaterialFinish(m, null, fronts.get(code));
      expect(m.transparent).toBe(false);
      expect(m.opacity).toBe(1);
      return m.color.toArray();
    };
    const ckk = "CKK219_glass_GLASS181_shell_CKK_NEXT_CKK_NEXT_CKK_V33_muted_glass";
    const sash = [.311, .321, .327];
    expect(Math.max(...sample("CKK", ckk, sash, true))).toBeLessThan(.09);
    expect(Math.min(...sample("LRB", ckk, sash, true))).toBeGreaterThan(.3);
    const frame = [.065,.078,.078];
    expect(Math.min(...sample("LRB", "LRB196_FINISH_LRB_V110_frame", frame))).toBeGreaterThan(.3);
    expect(sample("LRB", "LRB196_FINISH_LRB_V117_carey_frame", frame)).toEqual(frame);
    expect(sample("LRB", "LRB196_FINISH_LRB_NEXT_LRB_V35_graphite_frames", frame)).toEqual(frame);
  }
});

test("doorway lighting retains carpet texture and stays with its exterior", () => {
  const { fronts } = createStreetReflections();
  for (const prefix of ["WEB_", "WEB_DETAIL_"]) {
    for (const [code, name, active] of [
      ["LRB", "ATRIA_blue_carpet", true],
      ["SAW", "D2_concrete", true],
      ["LRB", "D2_concrete", false],
      [null, "D2_concrete", false],
      ["CBG", "CBG362_stone_pavers", true],
      ["CBG", "CBG362_hall_floor", true],
      ["CBG", "CBG362_ribbed_mat", true],
      ["CBG", "ATRIA_blue_carpet", false],
      ["LRB", "CBG362_hall_floor", false],
      [null, "ATRIA_blue_carpet", false],
      [null, "CBG362_stone_pavers", false],
    ]) {
      const material = new THREE.MeshStandardMaterial();
      material.name = prefix + name;
      material.userData.surfaceDetail = {kind: "noise", scale: 55, bump: .001};
      const front = fronts.get(code);
      for (let i = 0; i < 2; i++) {
        refineMaterialFinish(material, null, front);
        applySurfaceDetail(material, null, front);
      }
      const shader = { ...THREE.ShaderLib.standard, uniforms: {} };
      material.onBeforeCompile(shader);
      expect(shader.uniforms.surfaceScale.value).toBe(55);
      expect(shader.fragmentShader.split("vec3 entryPoint =").length).toBe(active ? 2 : 1);
      expect(shader.fragmentShader.includes("float floorMask")).toBe(active);
      material.dispose();
    }
    const fitting = new THREE.MeshStandardMaterial();
    fitting.name = prefix + "CBG362_opal";
    refineMaterialFinish(fitting, null, fronts.get("CBG"));
    expect(fitting.userData.webEmission).toBe(true);
    expect(fitting.emissive.r).toBeGreaterThan(fitting.emissive.b);
    fitting.dispose();
  }
});

for (const mobile of [false, true]) test.describe(mobile ? "touch" : "desktop", () => {
  test.use({ hasTouch: mobile });
  test("a projecting sill shades the wall without darkening a flat wall or distant background", async ({ page }) => {
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
    const server = await createServer({
      server: { host: "127.0.0.1", port: 0 }, logLevel: "error",
      plugins: [{ name: "contact-shading", configureServer(vite) {
        vite.middlewares.use("/__sill", (_, response) => {
          response.setHeader("Content-Type", "text/html");
          response.end('<!doctype html><link rel="icon" href="data:,">');
        });
      } }],
    });
    try {
      await server.listen();
      await page.goto("http://127.0.0.1:" + server.httpServer.address().port + "/__sill");
      const moduleUrl = `/@fs/${process.cwd()}/node_modules/three/build/three.module.js`;
      const results = await page.evaluate(async url => {
        const { createRenderPipeline } = await import("/src/rendering-quality.js");
        const T = await import(url);
        const metrics = [];
        const geometry = new T.PlaneGeometry(18, 18);
        const material = new T.MeshBasicMaterial({color: 0xc0c0c0});
        for (const log of [false, true]) {
          const renderer = new T.WebGLRenderer({ logarithmicDepthBuffer: log });
          const scene = new T.Scene(), camera = new T.PerspectiveCamera(45, 2, .02, 6000);
          const wall = new T.Mesh(geometry, material), sill = new T.Mesh(geometry, material);
          // Their projected boundary is fixed at the centre of the frame.
          wall.position.z = -3;
          sill.position.x = 9;
          scene.add(wall, sill);
          const pipeline = createRenderPipeline(renderer, scene, camera, () => false);
          const gl = renderer.getContext();
          for (const width of [768, 512]) {
            const height = width / 2;
            renderer.setSize(width, height);
            pipeline.resize(width, height);
            const sample = (depth, moving) => {
              sill.position.z = -3 + depth;
              pipeline.render({ moving, stabilize: false });
              const pixels = new Uint8Array(4 * 64);
              gl.readPixels(width / 2 - 32, height / 2, 64, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
              return Array.from(pixels.filter((_, i) => i % 4 === 0));
            };
            const flat = sample(0, false);
            const detail = sample(.06, false);
            const motion = sample(.06, true);
            const separated = sample(2, false);
            sill.visible = false;
            wall.rotation.y = .42;
            const slope = sample(0, false);
            wall.rotation.y = 0;
            sill.visible = true;
            metrics.push({
              log, width, mobile: Boolean(pipeline.antialiasMode),
              flatError: Math.max(...[...flat, ...slope, ...separated].map(x => Math.abs(x - 192))),
              contact: flat[31] - Math.min(...detail.slice(26, 32)),
              motion: flat[31] - Math.min(...motion.slice(26, 32)),
              far: Math.abs(flat[0] - detail[0]), front: Math.abs(flat[44] - detail[44]),
            });
          }
          pipeline.dispose();
          renderer.dispose();
          renderer.forceContextLoss();
        }
        geometry.dispose();
        material.dispose();
        return metrics;
      }, moduleUrl);
      expect(errors).toEqual([]);
      for (const row of results) {
        expect(row.mobile).toBe(mobile);
        expect(row.contact).toBeGreaterThan(5);
        expect(row.motion).toBeGreaterThan(5);
        expect(Math.abs(row.contact - row.motion)).toBeLessThanOrEqual(2);
        expect(Math.max(row.far, row.front, row.flatError)).toBeLessThanOrEqual(2);
      }
    } finally { await server.close(); }
  });
});
