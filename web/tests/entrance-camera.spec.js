import { test, expect } from '@playwright/test';
import * as THREE from 'three';
import { readFile } from 'node:fs/promises';
const catalogue = JSON.parse(await readFile('web/public/models/catalogue.json', 'utf8'));

// The viewer captures the MediaQueryList on import. Keep the two screen
// profiles independent, even when the worker has already framed a desktop.
async function cameraViewer(mobile) {
  const previous = globalThis.matchMedia;
  globalThis.matchMedia = () => ({ matches: mobile });
  try {
    const url = new URL('../src/viewer.js', import.meta.url);
    url.searchParams.set('camera', mobile ? 'phone' : 'desktop');
    return (await import(url.href)).CampusViewer;
  } finally {
    if (previous) globalThis.matchMedia = previous;
    else delete globalThis.matchMedia;
  }
}

test('entrances keep the photographed sightline above the mobile sheet and restore full projection', async () => {
  const CampusViewer = await cameraViewer(true);
  const entrances = catalogue.buildings.filter(b => b.detailView);
  expect(entrances.map(b => b.code)).toEqual(expect.arrayContaining(['COW', 'LAK', 'SAR', 'GIV', 'LCH', 'OCS', 'POR', 'CON', 'SAW', '49L', 'CBG', 'LRB', 'SAL', 'PAN', 'FAW']));
  const streets = new Set(['49L', '50L', 'COW', 'LAK', 'SAR', 'KGS', 'GIV', 'LCH', 'OCS', 'POR', 'SHF', 'STC', 'PEL', 'CBG', 'LRB', 'SAL']);
  const tower = code => entrances.find(building => building.code === code);
  expect(tower('PAN').detailView).toEqual(tower('FAW').detailView);
  const gallery = JSON.parse(await readFile('web/tools/gallery-views.json', 'utf8'));
  for (const building of entrances) {
    const view = building.detailView;
    const camera = new THREE.PerspectiveCamera(38, 390 / 789, .1, 3000);
    const viewer = Object.assign(Object.create(CampusViewer.prototype), {
      ready: true, camera, viewportWidth: 390, viewportHeight: 789, mobileDetailInset: 789 * .44,
      controls: {}, exteriorFrames: new Map(), nearbyExteriors: new Set(),
      exteriors: new Map(), exteriorLoads: new Map(), buildings: [],
      showCampus() { this.galleryFov = null; },
      highlight(code) { this.activeCode = code; },
      cancelExteriorLoads() {}, trimExteriors() {}, toggleContext(value) { this.contextVisible = value; }, resize() {}, upgradeModel() {},
      moveCamera(position, target) {
        camera.position.copy(position);
        camera.lookAt(target);
        camera.updateMatrixWorld();
        this.target = target.clone();
      },
    });
    viewer.showDetail(building);
    expect(viewer.mode).toBe('detail');
    expect(viewer.contextVisible, building.code).toBe(streets.has(building.code));
    for (const job of gallery.filter(item => item.code === building.code)) {
      const implicit = !job.view && /-(entrance|windows)$/.test(job.name);
      const matching = JSON.stringify(job.view?.position) === JSON.stringify(view.position);
      if (implicit || matching) expect(Boolean(job.context), job.name).toBe(viewer.contextVisible);
    }
    expect(camera.position.y, building.code).toBeGreaterThan(.5);
    expect(camera.position.toArray(), building.code).toEqual(view.position);
    expect(viewer.target.toArray(), building.code).toEqual(view.target);
    expect(camera.fov, building.code).toBeGreaterThan(view.fov);
    const projected = viewer.target.clone().project(camera);
    expect(projected.x, building.code).toBeCloseTo(0, 5);
    expect(projected.y, building.code).toBeCloseTo(.44, 5);
    viewer.highlight(null);
    viewer.updateCameraProjection();
    expect(viewer.target.clone().project(camera).y, building.code).toBeCloseTo(0, 5);
    viewer.setMobileDetailInset(0);
    viewer.viewportWidth = 1440;
    camera.aspect = 1440 / 789;
    viewer.showDetail(building);
    expect(camera.view.enabled, building.code).toBe(false);
    expect(camera.fov, building.code).toBeCloseTo(view.fov, 5);
    expect(camera.position.toArray(), building.code).toEqual(view.position);
  }
});

test('a street lens skips only off-screen leaves and restores visibility for picking', async () => {
  const { installStreetCulling } = await import('../src/scene-context.js');
  const scene = new THREE.Scene(), campus = new THREE.Group();
  const camera = new THREE.PerspectiveCamera(38, 1, .1, 200);
  const sun = new THREE.DirectionalLight();
  const geometry = new THREE.BoxGeometry(1, 2, 1);
  geometry.computeBoundingBox();
  const add = x => {
    const mesh = new THREE.Mesh(geometry);
    mesh.position.set(x, 0, -6);
    campus.add(mesh);
    return mesh;
  };
  const centre = add(0), outside = add(24), hidden = add(-25), caster = add(4);
  hidden.visible = false;
  caster.castShadow = true;
  sun.position.set(4, 12, -6);
  sun.target.position.copy(caster.position);
  scene.add(campus, sun, sun.target);
  const viewer = { scene, campus, mode: 'detail', contextVisible: true, activeCode: '49L', sun, exteriors: new Map() };
  const render = { shadowMap: { enabled: true, needsUpdate: true } };
  const restore = installStreetCulling(viewer);
  scene.updateMatrixWorld();
  scene.onBeforeRender(render, scene, camera);
  expect([centre, outside, hidden, caster].map(mesh => mesh.visible)).toEqual([true, false, false, true]);
  scene.onAfterRender(render, scene, camera);
  expect([outside.visible, hidden.visible]).toEqual([true, false]);

  outside.position.x = 1;
  scene.updateMatrixWorld();
  render.shadowMap.needsUpdate = false;
  scene.onBeforeRender(render, scene, camera);
  expect([outside.visible, caster.visible]).toEqual([true, false]);
  restore();
  expect(caster.visible).toBe(true);
  viewer.mode = 'interior';
  scene.onBeforeRender(render, scene, camera);
  expect(caster.visible).toBe(true);
  scene.onAfterRender(render, scene, camera);
});

test('SAL shows the existing campus through the hall, but excludes it from plans and standalone rooms', async () => {
  const CampusViewer = await cameraViewer(false);
  const sal = catalogue.buildings.find(b => b.code === 'SAL');
  const viewer = Object.assign(Object.create(CampusViewer.prototype), {
    mode: 'interior', activeCode: 'SAL', activeInterior: { spaceId: null },
    renderer: { clippingPlanes: [], shadowMap: {} }, campus: new THREE.Group(),
    canvas: { dataset: {} }, camera: new THREE.PerspectiveCamera(), controls: { target: new THREE.Vector3() },
    groups: new Map(['SITE','LANDSCAPE','SAL','MAR','CON'].map(k => [k, new THREE.Group()])),
    exteriors: new Map([['SAL', new THREE.Group()]]), exteriorFrames: new Map(),
    updateCameraProjection() {}, moveCamera() {}, fit() {}, applyInteriorDisplayGroups() {},
    setInteriorLighting() {}, fitSunShadow() {},
  });
  viewer.toggleContext(false);
  const visible = () => [...viewer.groups].filter(([, g]) => g.visible).map(([k]) => k);
  expect(visible()).toEqual(['SITE', 'LANDSCAPE', 'MAR']);
  expect(viewer.exteriors.get('SAL').visible).toBe(false);
  for (const level of ['LG', 'G']) {
    expect(viewer.setInteriorSection(sal, level)).toBe(true);
    expect(viewer.campus.visible).toBe(false);
    expect(visible()).toEqual([]);
  }
  expect(viewer.setInteriorSection(sal, 'all')).toBe(true);
  expect(viewer.campus.visible).toBe(true);
  expect(visible()).toEqual(['SITE', 'LANDSCAPE', 'MAR']);
  viewer.activeInterior.spaceId = sal.interiorSpaces[0].id;
  viewer.toggleContext(true);
  expect(viewer.campus.visible).toBe(false);
  expect(visible()).toEqual([]);
});
