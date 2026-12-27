import { test, expect } from '@playwright/test';
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { createServer } from 'vite';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { LocalSceneContext } from '../src/scene-context.js';

const output = 'result/web/scene-context263';
const bounds = new THREE.Box3(new THREE.Vector3(-2, 0, -2), new THREE.Vector3(2, 8, 2));

test('local crops interpolate ground attributes, retain whole trees, cancel stale work and own only copied geometry', async () => {
  const source = new THREE.Group();
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1000, 1000), new THREE.MeshStandardMaterial({ name: 'Road asphalt', side: THREE.DoubleSide }));
  ground.rotation.x = -Math.PI / 2; source.add(ground);
  const underground = new THREE.Mesh(new THREE.BoxGeometry(20, 2, 20), new THREE.MeshStandardMaterial({ name: 'underground service' }));
  underground.position.y = -2; source.add(underground);
  const pavilion = new THREE.Mesh(new THREE.BoxGeometry(4, 1, 4), new THREE.MeshStandardMaterial({ name: 'PARK233_estimated_roof_tiles' }));
  pavilion.position.y = 4; source.add(pavilion);
  const trunks = [], crowns = [];
  for (const x of [13.5, 16.5]) {
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(.15, .2, 3, 8), new THREE.MeshStandardMaterial({ name: 'Oak public interior' }));
    trunk.position.set(x, 1.5, 0); source.add(trunk); trunks.push(trunk);
    const crown = new THREE.Mesh(new THREE.SphereGeometry(2, 10, 8), new THREE.MeshStandardMaterial({ name: 'foliage' }));
    crown.position.set(x, 4, 0); source.add(crown); crowns.push(crown);
  }
  source.updateMatrixWorld(true);
  const context = new LocalSceneContext([source]);
  const stale = context.activate('stale', bounds);
  const selected = context.activate('selected', bounds);
  expect(await stale).toBeNull();
  const group = await selected;
  expect(context.activeGroup).toBe(group);
  expect(group.children.some(mesh => mesh.material === underground.material || mesh.material === pavilion.material)).toBe(false);
  const floor = group.children.find(mesh => mesh.material === ground.material);
  const box = floor.geometry.boundingBox;
  expect(box.min.x).toBeGreaterThanOrEqual(-14.00001); expect(box.max.x).toBeLessThanOrEqual(14.00001);
  expect(box.min.z).toBeGreaterThanOrEqual(-14.00001); expect(box.max.z).toBeLessThanOrEqual(14.00001);
  const ray = new THREE.Raycaster(new THREE.Vector3(7, 10, -9), new THREE.Vector3(0, -1, 0));
  const before = ray.intersectObject(ground)[0], after = ray.intersectObject(floor)[0];
  expect(after.point.distanceTo(before.point)).toBeLessThan(1e-5);
  expect(after.uv.distanceTo(before.uv)).toBeLessThan(1e-6);
  const normal = new THREE.Vector3().fromBufferAttribute(floor.geometry.attributes.normal, 0);
  expect(normal.distanceTo(new THREE.Vector3(0, 1, 0))).toBeLessThan(1e-6);
  const localCrown = group.children.find(mesh => mesh.material === crowns[0].material);
  expect(localCrown.geometry.index.count).toBe(crowns[0].geometry.index.count);
  expect(localCrown.geometry.boundingBox.max.x).toBeGreaterThan(14);
  for (const original of [trunks[0],crowns[0]]) {
    const mesh = group.children.find(item => item.material === original.material);
    const {streetAnchor,position} = mesh.geometry.attributes;
    expect(original.geometry.getAttribute('streetAnchor')).toBeUndefined();
    expect(streetAnchor.count).toBe(position.count);
    for (let i = 0; i < streetAnchor.count; i++) {
      expect(streetAnchor.getX(i)).toBeCloseTo(13.5,4);
      expect(streetAnchor.getY(i)).toBeCloseTo(0,4);
    }
  }
  expect(group.children.some(mesh => mesh.material === crowns[1].material)).toBe(false);
  let sourceGeometryDisposed = 0, sourceMaterialDisposed = 0, copiedGeometryDisposed = 0;
  source.traverse(object => { object.geometry?.addEventListener('dispose', () => sourceGeometryDisposed++); object.material?.addEventListener('dispose', () => sourceMaterialDisposed++); });
  floor.geometry.addEventListener('dispose', () => copiedGeometryDisposed++);
  for (const code of ['second', 'third', 'fourth']) await context.activate(code, bounds);
  expect(context.cache.size).toBe(3); expect(context.cache.has('selected')).toBe(false);
  expect(copiedGeometryDisposed).toBe(1);
  const pending = context.activate('cancel-on-dispose', bounds);
  context.dispose(); expect(await pending).toBeNull();
  expect(context.cache.size).toBe(0); expect(context.root.children).toHaveLength(0);
  expect(sourceGeometryDisposed).toBe(0); expect(sourceMaterialDisposed).toBe(0);
  source.traverse(object => { object.geometry?.dispose(); object.material?.dispose(); });
});

for (const [code, x0, z] of [['KSW', -83.62, 59.47], ['MAR', -34.43, -88.72], ['SAR', -85.20, -54.85]]) {
  test(code + ' elevation clears one tree without changing the public street', async () => {
    const source = new THREE.Group();
    const trunk = new THREE.MeshStandardMaterial({ name: 'bark' });
    const foliage = new THREE.MeshStandardMaterial({ name: 'foliage' });
    for (const x of [x0, x0+7.62]) {
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(.16, .2, 4, 8), trunk);
      const crown = new THREE.Mesh(new THREE.SphereGeometry(2, 8, 6), foliage);
      stem.position.set(x, 2, z);
      crown.position.set(x, 4.6, z);
      source.add(stem, crown);
    }
    source.updateMatrixWorld(true);
    const crop = new LocalSceneContext([source]);
    const area = new THREE.Box3(new THREE.Vector3(x0+2, 0, z-23), new THREE.Vector3(x0+36, 20, z+1));
    const selected = await crop.activate(code, area);
    expect(selected.children).toHaveLength(2);
    for (const mesh of selected.children) expect(mesh.geometry.boundingBox.min.x).toBeGreaterThan(x0+3.62);
    expect((await crop.activate('street', area)).children).toHaveLength(4);
    expect(await crop.activate(code, area)).toBe(selected);
    expect(source.children).toHaveLength(4);
    expect(source.children.every(object => object.visible)).toBe(true);
    crop.dispose();
  });
}

test('paving is pickable before street completion and reuses the final buffers', async () => {
  const road = new THREE.Mesh(new THREE.PlaneGeometry(100, 100), new THREE.MeshStandardMaterial({ name: 'WEB_Road asphalt' }));
  road.rotation.x = -Math.PI / 2;
  road.updateMatrixWorld();
  const context = new LocalSceneContext([road]);
  const ray = new THREE.Raycaster(new THREE.Vector3(2, 5, 1), new THREE.Vector3(0, -1, 0));
  let previews = 0;
  const paving = () => new Promise(resolve => {
    context.onPavingReady = () => { previews++; resolve(context.preview); };
  });
  try {
    const first = paving();
    const loading = context.activate('OLD', bounds);
    expect(context.activate('OLD', bounds)).toBe(loading);
    const preview = await Promise.race([first, loading]);
    expect(context.root.visible).toBe(true);
    expect(context.activeGroup).toBeNull();
    expect(context.cache.size).toBe(0);
    const hit = ray.intersectObject(preview)[0];
    expect(hit.point.y).toBeCloseTo(0, 5);
    const street = await loading;
    expect(context.preview).toBeNull();
    expect(preview.parent).toBeNull();
    expect(ray.intersectObject(street)[0].object).toBe(hit.object);
    expect(hit.object.material).toBe(road.material);
    expect(hit.object.geometry).not.toBe(road.geometry);

    const second = paving();
    const stale = context.activate('MAR', bounds);
    const discarded = await Promise.race([second, stale]);
    let disposed = 0;
    discarded.children[0].geometry.addEventListener('dispose', () => { disposed++; });
    expect(street.visible).toBe(false);
    expect(await context.activate('OLD', bounds)).toBe(street);
    expect(await stale).toBeNull();
    expect(disposed).toBe(1);
    expect(context.preview).toBeNull();
    expect(context.root.children).toHaveLength(1);
    expect(street.visible).toBe(true);
    expect(previews).toBe(2);
  } finally {
    context.dispose();
    road.geometry.dispose();
    road.material.dispose();
  }
});

test('position hash collisions keep disconnected furniture separate and normalized colours intact', async () => {
  // Integer coordinates at either side of the crop share the low hash bits.
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([
    13, 1, 0, 13, 1, 1, 13, 2, 0, 17, 1, 0, 17, 1, 1, 17, 2, 0,
  ], 3));
  geometry.setAttribute('color', new THREE.Uint8BufferAttribute(new Uint8Array(18).fill(96), 3, true));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ name: 'Furniture' }));
  const context = new LocalSceneContext([mesh]);
  try {
    const group = await context.activate('separate', bounds);
    expect(group.children).toHaveLength(1);
    const local = group.children[0].geometry;
    expect(local.index.count).toBe(3);
    expect(local.boundingBox.max.x).toBe(13);
    expect(local.getAttribute('color').getX(1)).toBeCloseTo(96 / 255, 6);
  } finally {
    context.dispose();
    geometry.dispose();
    mesh.material.dispose();
  }
});

test('long roadside kerbs end at the street edge and retain their top surface', async () => {
  const kerb = new THREE.Mesh(new THREE.BoxGeometry(48, .16, .3),
    new THREE.MeshStandardMaterial({ name: 'WEB_SITE322_Clement_kerb' }));
  kerb.position.set(8, .1, 2);
  kerb.updateMatrixWorld();
  const context = new LocalSceneContext([kerb]);
  try {
    const group = await context.activate('61A', bounds);
    const box = group.children[0].geometry.boundingBox;
    expect(box.min.x).toBeCloseTo(-14, 5);
    expect(box.max.x).toBeCloseTo(14, 5);
    const ray = new THREE.Raycaster(new THREE.Vector3(13.98, 2, 2), new THREE.Vector3(0, -1, 0));
    expect(ray.intersectObject(group)[0].point.y).toBeCloseTo(.18, 5);
    ray.ray.origin.x = 14.02;
    expect(ray.intersectObject(group)).toHaveLength(0);
  } finally {
    context.dispose();
    kerb.geometry.dispose();
    kerb.material.dispose();
  }
});

test('street crops keep the sunken site slab when raised plinths share its material', async () => {
  const slab = new THREE.BoxGeometry(700, .8, 700).translate(100, -.45, 0);
  const plinth = new THREE.BoxGeometry(4, .62, 2).translate(13.5, .31, 0);
  const mesh = new THREE.Mesh(mergeGeometries([slab, plinth]),
    new THREE.MeshStandardMaterial({ name: 'WEB_Pale campus paving.002' }));
  const context = new LocalSceneContext([mesh]);
  try {
    const group = await context.activate('5LF', bounds);
    const groundAt = x => new THREE.Raycaster(new THREE.Vector3(x, 2, 0),
      new THREE.Vector3(0, -1, 0)).intersectObject(group, true)[0]?.point.y;
    for (const x of [-13.99, 0, 10]) expect(groundAt(x)).toBeCloseTo(-.05, 4);
    expect(groundAt(-14.1)).toBeUndefined();
    expect(groundAt(15)).toBeCloseTo(.62, 4);
    expect(group.children).toHaveLength(1);
    expect(group.children[0].material).toBe(mesh.material);
    expect(group.children[0].geometry.boundingBox.min.y).toBeCloseTo(-.05, 4);
  } finally {
    context.dispose();
    slab.dispose(); plinth.dispose(); mesh.geometry.dispose(); mesh.material.dispose();
  }
});

test('indexed furniture stays whole across UV and hard-normal seams without changing its attributes', async () => {
  const source = new THREE.Group();
  // BoxGeometry is indexed, but each face has its own vertices for UVs and normals.
  // The right face lies outside the crop while the complete object's centre is inside.
  const furniture = new THREE.Mesh(new THREE.BoxGeometry(4, 2, 2), new THREE.MeshStandardMaterial({ name: 'Street furniture' }));
  furniture.position.set(13.5, 1, 0); source.add(furniture); source.updateMatrixWorld(true);
  const context = new LocalSceneContext([source]);
  try {
    const group = await context.activate('indexed-seams', bounds);
    const copy = group.children.find(mesh => mesh.material === furniture.material);
    expect(copy.geometry.index.count).toBe(furniture.geometry.index.count);
    const triangleAttributes = geometry => Array.from(geometry.index.array, index => {
      const position = new THREE.Vector3().fromBufferAttribute(geometry.attributes.position, index);
      if (geometry === furniture.geometry) position.applyMatrix4(furniture.matrixWorld);
      return [...position.toArray(), ...Array.from({ length: 3 }, (_, c) => geometry.attributes.normal.getComponent(index, c)),
        ...Array.from({ length: 2 }, (_, c) => geometry.attributes.uv.getComponent(index, c))].map(n => n.toFixed(6)).join(',');
    }).sort();
    expect(triangleAttributes(copy.geometry)).toEqual(triangleAttributes(furniture.geometry));
    expect(copy.geometry.boundingBox.max.x).toBe(15.5);
  } finally { context.dispose(); furniture.geometry.dispose(); furniture.material.dispose(); }
});

async function contextServer() {
  await mkdir(output, { recursive: true });
  const server = await createServer({
    server: { host: '127.0.0.1', port: 0 }, logLevel: 'error',
    plugins: [{ name: 'scene-context263', enforce: 'pre',
      async load(id) { if (id.endsWith('/src/viewer.js?baseline263')) return readFile(`${output}/before-viewer.js`, 'utf8'); },
      configureServer(server) { server.middlewares.use('/__context263', (request, response) => {
        const suffix = request.url.includes('baseline') ? '?baseline263' : '';
        response.setHeader('Content-Type', 'text/html'); response.end(`<!doctype html><link rel="icon" href="data:,"><style>body{margin:0}#stage{width:1000px;height:800px}#labels{display:none}</style><div id="stage"></div><div id="labels"></div><script type="module">
          import * as THREE from '/@fs/${process.cwd()}/node_modules/three/build/three.module.js';
          import {CampusViewer} from '/src/viewer.js${suffix}';
          const c=await(await fetch('/models/catalogue.json')).json();
          const v=new CampusViewer(document.querySelector('#stage'),document.querySelector('#labels'),c.buildings,()=>{},()=>{throw Error('Context lost')},()=>{},c.sourceModelSha256);
          window.viewer=v;window.THREE=THREE;window.catalogue=c;v.loadCampusExteriors=async()=>{};await v.load();await v.environmentReady;
          if (!location.search.includes('cutting')) await v.loadExterior(c.buildings.find(b=>b.code==='SAW'));
          cancelAnimationFrame(v.frame);v.controls.enableDamping=false;window.ready=true;
        </script>`);
      }); },
    }],
  });
  await server.listen();
  return server;
}

test('a street cutting does not expose other buried asphalt, services or the campus base', async () => {
  const panel = (x, y) => new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2).translate(x, y, 128);
  const panels = [panel(-66, -2), panel(-55, -2), panel(-68, -6)];
  const road = new THREE.Mesh(mergeGeometries(panels), new THREE.MeshBasicMaterial({ name: 'WEB_Road asphalt.002' }));
  const base = new THREE.Mesh(panel(-66, -.85), new THREE.MeshBasicMaterial({ name: 'WEB_Pale campus paving.002' }));
  const service = new THREE.Mesh(panel(-66, -1), new THREE.MeshBasicMaterial({ name: 'service' }));
  const context = new LocalSceneContext([road, base, service]);
  try {
    const crop = bounds.clone().translate(new THREE.Vector3(-66, 0, 128));
    const local = await context.activate('61A', crop);
    expect(local.children).toHaveLength(1);
    expect(local.children[0].material).toBe(road.material);
    expect(local.children[0].geometry.index.count).toBe(6);
    expect(local.children[0].geometry.boundingBox.min.y).toBe(-2);
  } finally {
    context.dispose();
    for (const geometry of panels) geometry.dispose();
    for (const mesh of [road, base, service]) { mesh.geometry.dispose(); mesh.material.dispose(); }
  }
});

test('61A retains the Strand Underpass road, paint and walls from first paving on desktop and touch', async ({ browser }) => {
  test.setTimeout(180000);
  const server = await contextServer();
  try {
    for (const hasTouch of [false, true]) {
      const page = await browser.newPage({ hasTouch, viewport: { width: 1000, height: 800 } });
      try {
        await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__context263?cutting`);
        await page.waitForFunction(() => window.ready, null, { timeout: 90000 });
        const report = await page.evaluate(async () => {
          const v = viewer, context = v.localContext, building = catalogue.buildings.find(b => b.code === '61A');
          // Endpoints on the two kerbs at seven cross sections down the surveyed cutting.
          const sections = [
            [-71.9175, 116.861, -68.338, 115.4135], [-70.641, 121.077, -67.0085, 119.608],
            [-69.331, 125.401, -65.6445, 123.91], [-68.021, 129.7255, -64.2805, 128.213],
            [-66.648, 134.26, -62.8505, 132.724], [-65.322, 138.5785, -61.47, 137.0205],
            [-64.0415, 142.6875, -60.1375, 141.1085],
          ];
          const rays = [];
          for (const [x1, z1, x2, z2] of sections) {
            const a = new THREE.Vector3(x1, 1, z1), b = new THREE.Vector3(x2, 1, z2);
            for (const fraction of [.065, .5, .935]) {
              rays.push(new THREE.Raycaster(a.clone().lerp(b, fraction), new THREE.Vector3(0, -1, 0), 0, 6));
            }
            const centre = a.clone().lerp(b, .5).setY(-.15);
            for (const side of [a, b]) {
              rays.push(new THREE.Raycaster(centre, side.clone().sub(centre).setY(0).normalize(), 0, 3));
            }
          }
          const sample = group => rays.map(ray => {
            const hit = ray.intersectObject(group, true)[0];
            return hit && { material: hit.object.material.name, distance: hit.distance };
          });
          const campus = sample(v.groups.get('SITE'));
          const onPaving = context.onPavingReady;
          let preview;
          context.onPavingReady = () => { preview = sample(context.preview); onPaving(); };
          v.select(building);
          await Promise.all([context.ready, v.upgradeModel(building, 'exterior')]);
          context.onPavingReady = onPaving;
          return { mobile: v.budget.mobile, campus, preview, street: sample(context.activeGroup) };
        });
        await writeFile(`${output}/strand-${hasTouch ? 'mobile' : 'desktop'}.json`, JSON.stringify(report));
        expect(report.mobile).toBe(hasTouch);
        const finishes = [/Clement_slab_1/, /Road asphalt/, /Clement_slab_1/, /Clement_(cover|joint)/, /Clement_(cover|joint)/];
        for (const [index, original] of report.campus.entries()) {
          expect(original?.material, 'campus ray ' + index).toMatch(finishes[index % finishes.length]);
          for (const sample of [report.preview[index], report.street[index]]) {
            expect(sample?.material, '61A ray ' + index).toBe(original.material);
            expect(sample.distance).toBeCloseTo(original.distance, 5);
          }
        }
      } finally {
        await page.evaluate(() => window.viewer?.dispose()).catch(() => {});
        await page.close();
      }
    }
  } finally { await server.close(); }
});

async function captureSawStreet(browser, modes) {
  const server = await contextServer();
  const records = {}, errors = [];
  try {
    for (const mode of modes) {
      const page = await browser.newPage({ viewport: { width: 1000, height: 800 } });
      page.on('pageerror', error => errors.push(error.message));
      page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
      try {
        await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__context263?${mode}`);
        await page.waitForFunction(() => window.ready, null, { timeout: 90000 });
        records[mode] = await page.evaluate(async () => {
          const v = viewer, b = catalogue.buildings.find(b => b.code === 'SAW');
          const cameraBefore = v.camera.position.clone();
          const started = performance.now(); v.select(b); const synchronousSelectMs = performance.now() - started;
          const requested = {
            position: (v.transition?.position ?? v.camera.position).toArray().map(n => Number(n.toFixed(8))),
            target: (v.transition?.target ?? v.controls.target).toArray().map(n => Number(n.toFixed(8))),
            fov: v.camera.fov,
          };
          v.frame = requestAnimationFrame(v.tick);
          await new Promise(requestAnimationFrame);
          const cameraRespondedBeforeContext = !v.camera.position.equals(cameraBefore) && !v.localContext?.activeGroup;
          await v.localContext?.ready;
          await v.upgradeModel(b, 'exterior'); cancelAnimationFrame(v.frame);
          if (v.transition) v.moveCamera(v.transition.position, v.transition.target, false);
          v.controls.update(); v.camera.updateMatrixWorld();
          for (let i = 0; i < 4; i++) v.renderPipeline.render({ moving: false, progressive: true, restart: i === 0 });
          const local = v.localContext?.activeGroup;
          const effective = object => { for (let p = object; p; p = p.parent) if (!p.visible) return false; return true; };
          const count = roots => { let meshes = 0, triangles = 0; for (const root of roots.filter(Boolean)) root.traverse(object => { if (object.isMesh && effective(object)) { meshes++; triangles += (object.geometry.index?.count ?? object.geometry.attributes.position.count) / 3; } }); return { meshes, triangles }; };
          const isolated = { local: local?.userData.streetContext ?? null, originals: ['SITE', 'LANDSCAPE', 'CONTEXT'].map(code => ({ code, visible: v.groups.get(code).visible })), public: count([local]), otherBuildings: [...v.groups].filter(([code, group]) => !['SAW', 'SITE', 'LANDSCAPE', 'CONTEXT'].includes(code) && group.visible).map(([code]) => code) };
          const ray = new THREE.Raycaster(new THREE.Vector3(-45.12255, 30, -9.88738), new THREE.Vector3(0, -1, 0));
          const originalTree = ray.intersectObject(v.groups.get('LANDSCAPE'), true)[0];
          const localTree = local ? ray.intersectObject(local, true)[0] : null;
          let surfaceZoom = null;
          if (local) for (const [x, z] of [[-39, -7], [-40, 0], [-42, 6], [-43, 14]]) {
            ray.set(new THREE.Vector3(x, 1, z), new THREE.Vector3(0, -1, 0));
            const ground = ray.intersectObject(local, true).find(hit => /yorkstone|paving|asphalt|slab/.test(hit.object.material.name));
            if (!ground) continue;
            const screen = ground.point.clone().project(v.camera), rect = v.canvas.getBoundingClientRect();
            const hit = v.surfaceAt({ clientX: rect.left + (screen.x + 1) * rect.width / 2, clientY: rect.top + (1 - screen.y) * rect.height / 2 });
            if (hit && /yorkstone|paving|asphalt|slab/.test(hit.object.material.name)) { surfaceZoom = { material: hit.object.material.name, difference: hit.point.distanceTo(ground.point) }; break; }
          }
          return { requested, camera: { position: v.camera.position.toArray().map(n => Number(n.toFixed(8))), target: v.controls.target.toArray().map(n => Number(n.toFixed(8))), fov: v.camera.fov }, synchronousSelectMs, cameraRespondedBeforeContext, isolated, tree: { originalY: originalTree.point.y, localY: localTree?.point.y ?? null }, surfaceZoom, code: b.code, sourceModelSha256: catalogue.sourceModelSha256 };
        });
        await page.locator('canvas').screenshot({ path: `${output}/${mode}-saw.png` });
        await page.evaluate(() => { const v=viewer;v.camera.fov=48;v.updateCameraProjection();v.moveCamera(new THREE.Vector3(-39,3,3),new THREE.Vector3(-49,1.8,-10),false);v.camera.updateMatrixWorld();for(let i=0;i<4;i++)v.renderPipeline.render({moving:false,progressive:true,restart:i===0}); });
        await page.locator('canvas').screenshot({ path: `${output}/${mode}-street.png` });
        if (mode === 'candidate') records[mode].lifecycle = await page.evaluate(async () => {
          const v = viewer, b = catalogue.buildings.find(b => b.code === 'SAW'), cached = v.localContext.activeGroup;
          const selectedBounds = new THREE.Box3(new THREE.Vector3(...b.bounds.min), new THREE.Vector3(...b.bounds.max));
          const context = v.localContext;
          const onPaving = context.onPavingReady;
          const paved = new Promise(resolve => { context.onPavingReady = resolve; });
          const pending = context.activate('discarded', selectedBounds);
          await Promise.race([paved, pending]);
          context.onPavingReady = onPaving;
          const partial = context.preview;
          let disposedCopies = 0, disposedMaterials = 0;
          const partialMeshes = partial?.children.length ?? 0;
          partial?.traverse(object => { object.geometry?.addEventListener('dispose', () => disposedCopies++); object.material?.addEventListener('dispose', () => disposedMaterials++); });
          v.toggleContext(true); const cancelled = await pending;
          const cancellation = { returnedNull: cancelled === null, partialMeshes, disposedCopies, disposedMaterials, cached: v.localContext.cache.has('discarded') };
          const full = { localVisible: v.localContext.root.visible, siteVisible: v.groups.get('SITE').visible, landscapeVisible: v.groups.get('LANDSCAPE').visible, contextVisible: v.groups.get('CONTEXT').visible };
          v.toggleContext(false); await v.localContext.ready; const reused = v.localContext.activeGroup === cached;
          await v.showInterior(b); await v.upgradeModel(b, 'interior');
          const interior = { localVisible: v.localContext.root.visible, campusVisible: v.campus.visible, mode: v.mode };
          v.select(b); await v.localContext.ready; await v.upgradeModel(b, 'exterior');
          const returned = v.localContext.activeGroup === cached;
          v.home(false); const overview = { localVisible: v.localContext.root.visible, siteVisible: v.groups.get('SITE').visible, landscapeVisible: v.groups.get('LANDSCAPE').visible };
          v.dispose(); return { cancellation, full, reused, interior, returned, overview, cacheDisposed: v.localContext.cache.size === 0 && v.localContext.root.children.length === 0 };
        });
      } finally { await page.evaluate(() => window.viewer?.disposed || window.viewer?.dispose()).catch(() => {}); await page.close(); }
    }
    await writeFile(`${output}/verification.json`, JSON.stringify({ records, errors }, null, 2) + '\n');
    expect(errors).toEqual([]);
    return records;
  } finally { await server.close(); }
}

// Check the live camera and street independently of the archived viewer.
test('SAW retains nearby public street context while camera response, overview, room views and surface zoom stay coherent', async ({ browser }) => {
  test.setTimeout(150000);
  const { candidate: p } = await captureSawStreet(browser, ['candidate']);
  expect(p.sourceModelSha256).toBe(JSON.parse(await readFile('dist/models/catalogue.json', 'utf8')).sourceModelSha256);
  // The street must not move the selected camera while its meshes arrive.
  expect(p.camera).toEqual(p.requested);
  expect(p.tree.localY).toBeCloseTo(p.tree.originalY, 5);
  expect(p.isolated.otherBuildings).toEqual([]);
  expect(p.isolated.originals.every(row => !row.visible)).toBe(true);
  expect(p.isolated.public.triangles).toBeLessThan(100000);
  expect(p.synchronousSelectMs).toBeLessThan(20);
  expect(p.cameraRespondedBeforeContext).toBe(true);
  expect(p.isolated.local.maxBlockMs).toBeLessThan(20);
  expect(p.isolated.local.yields).toBeGreaterThan(1);
  expect(p.surfaceZoom?.difference).toBeLessThan(.001);
  expect(p.lifecycle.cancellation.returnedNull).toBe(true);
  expect(p.lifecycle.cancellation.partialMeshes).toBeGreaterThan(0);
  expect(p.lifecycle.cancellation.disposedCopies).toBe(p.lifecycle.cancellation.partialMeshes);
  expect(p.lifecycle.cancellation.disposedMaterials).toBe(0);
  expect(p.lifecycle.cancellation.cached).toBe(false);
  expect(p.lifecycle.full).toEqual({ localVisible: false, siteVisible: true, landscapeVisible: true, contextVisible: true });
  expect(p.lifecycle.interior).toEqual({ localVisible: false, campusVisible: false, mode: 'interior' });
  expect(p.lifecycle.overview).toEqual({ localVisible: false, siteVisible: true, landscapeVisible: true });
  expect(p.lifecycle.reused && p.lifecycle.returned && p.lifecycle.cacheDisposed).toBe(true);
});

test('historical SAW street framing and tree visibility against the earlier viewer', async ({ browser }) => {
  test.setTimeout(150000);
  // Fail early when the pre-263 viewer is unavailable instead of waiting for a server timeout.
  await readFile(`${output}/before-viewer.js`);
  const records = await captureSawStreet(browser, ['baseline', 'candidate']);
  const p = records.candidate;
  expect(p.sourceModelSha256).toBe(records.baseline.sourceModelSha256);
  const former = records.baseline.camera;
  expect(p.camera.target).toEqual(former.target);
  expect(p.camera.fov).toBe(former.fov);
  const offset = c => new THREE.Vector3(...c.position).sub(new THREE.Vector3(...c.target));
  expect(offset(p.camera).angleTo(offset(former))).toBeLessThan(1e-6);
  expect(offset(p.camera).length()).toBeLessThan(offset(former).length());
  expect(records.baseline.tree.localY).toBeNull();
});
