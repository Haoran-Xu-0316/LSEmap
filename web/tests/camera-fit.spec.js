import { test, expect } from '@playwright/test';
import * as THREE from 'three';
import { readFile } from 'node:fs/promises';

const { buildings } = JSON.parse(await readFile('web/public/models/catalogue.json', 'utf8'));

// The viewer captures these queries at import time. Reset the shared object
// after portrait checks so the next desktop test sees a desktop viewport.
const media = {matches:false};
test.afterEach(() => { media.matches = false; });

// Measure the actual projected corners, including the space occupied by the mobile panel.
test('street, vertical and authored building views fit the visible canvas', async () => {
  globalThis.matchMedia = () => media;
  const { CampusViewer } = await import('../src/viewer.js');
  const sample = { code: 'COL', bounds: { min: [2.9, 0, 98.3], max: [23.4, 29, 128.2] } };
  const cases = [
    { ...sample, exteriorDirection: [0, 1, 0] },
    { ...sample, exteriorDirection: [-0.6, 0.55, 0.7] },
    ...buildings.filter(b => b.bounds),
  ];
  for (const [width, height, inset] of [[1200, 1000, 0], [390, 789, 339]]) {
    media.matches = inset > 0;
    const camera = new THREE.PerspectiveCamera(38, width / height, .1, 3000);
    const viewer = Object.assign(Object.create(CampusViewer.prototype), {
      camera, viewportWidth: width, viewportHeight: height, mobileDetailInset: inset,
      moveCamera(position, target) {
        camera.position.copy(position);
        camera.lookAt(target);
        camera.updateMatrixWorld();
      },
    });
    for (const {code, bounds, exteriorDirection, exteriorFramingCorners} of cases) {
      viewer.activeCode = code;
      viewer.updateCameraProjection();
      const direction = exteriorDirection && new THREE.Vector3(...exteriorDirection);
      viewer.fit(bounds, false, direction || undefined, exteriorFramingCorners);
      const corners = exteriorFramingCorners ?? [bounds.min[0], bounds.max[0]].flatMap(x =>
        [bounds.min[1], bounds.max[1]].flatMap(y => [bounds.min[2], bounds.max[2]].map(z => [x,y,z])));
      for (const point of corners) {
        const projected = new THREE.Vector3(...point).project(camera);
        const fraction = 1 - inset / height;
        expect(Math.abs(projected.x), code).toBeLessThan(.9);
        expect(Math.abs(projected.y - (1 - fraction)), code).toBeLessThan(.9 * fraction);
        expect(Math.abs(projected.z), code).toBeLessThan(1);
      }
    }
    viewer.mode = 'interior';
    viewer.fit({ min: [-.9, 0, -.9], max: [.9, 2.4, .9] }, false, new THREE.Vector3(0, 0, 1));
    expect(camera.position.z).toBeLessThan(12);
    expect(camera.position.z).toBeGreaterThan(.9);
  }
});
