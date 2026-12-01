import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { applyInteriorLighting, setOutdoorEnvironmentIntensity } from '../src/interior-lighting.js';

test('a late outdoor HDR preserves indoor light and restores the new daylight on exit', () => {
  const viewer = {
    scene: new THREE.Scene(),
    hemisphere: new THREE.HemisphereLight(0xf4f6ff, 0xa9a498, 0.89),
    sun: new THREE.DirectionalLight(0xfff4e4, 2.55),
    fill: new THREE.DirectionalLight(0xe7edff, 0.62),
    renderer: { shadowMap: {} },
  };
  setOutdoorEnvironmentIntensity(viewer, 0.35);
  assert.equal(viewer.scene.environmentIntensity, 0.35);

  applyInteriorLighting(viewer, true);
  assert.equal(viewer.scene.environmentIntensity, 0.48);
  setOutdoorEnvironmentIntensity(viewer, 0.25);
  assert.equal(viewer.scene.environmentIntensity, 0.48);

  applyInteriorLighting(viewer, false);
  assert.equal(viewer.scene.environmentIntensity, 0.25);
  assert.equal(viewer.hemisphere.intensity, 0.89);
  assert.equal(viewer.sun.intensity, 2.55);
  assert.equal(viewer.fill.intensity, 0.62);
});
