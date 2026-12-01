import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { applyInteriorLighting, interiorDaylight, setOutdoorEnvironmentIntensity } from '../src/interior-lighting.js';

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

test('window lighting tightens contact shadows while room switches restore their previous bias', () => {
  const viewer = {
    scene: new THREE.Scene(),
    hemisphere: new THREE.HemisphereLight(0xf4f6ff, 0xa9a498, 0.89),
    sun: new THREE.DirectionalLight(0xfff4e4, 2.55),
    fill: new THREE.DirectionalLight(0xe7edff, 0.62),
    renderer: { shadowMap: {} },
  };
  Object.assign(viewer.sun.shadow, {bias:-0.0005, normalBias:0.04});
  const direction = interiorDaylight({interiorDaylight:[-1,0.33,0.07]});
  assert(direction && Math.abs(direction.length() - 1) < 1e-6);
  assert.equal(interiorDaylight({interiorDaylight:[0,1,0]}), null);
  const mapSize = viewer.sun.shadow.mapSize.clone();
  applyInteriorLighting(viewer, true, undefined, direction);
  assert.equal(viewer.sun.shadow.normalBias, 0.012);
  assert(viewer.sun.shadow.mapSize.equals(mapSize));
  assert(viewer.fill.intensity < 1.7);

  applyInteriorLighting(viewer, true);
  assert.equal(viewer.sun.shadow.normalBias, 0.04);
  assert.equal(viewer.fill.intensity, 1.7);
  applyInteriorLighting(viewer, true, undefined, direction);
  applyInteriorLighting(viewer, false);
  assert.equal(viewer.sun.shadow.bias, -0.0005);
  assert.equal(viewer.sun.shadow.normalBias, 0.04);
  assert.equal(viewer.fill.intensity, 0.62);
});
