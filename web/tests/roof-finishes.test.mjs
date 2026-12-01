import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import { createGroundTextureState } from '../src/ground-textures.js';
import { applySurfaceDetail, outdoorSurfaceKind, refineMaterialFinish } from '../src/surface-materials.js';

test('Clement House slate and flat roof preserve their source finish without a road texture', () => {
  const textures = createGroundTextureState();
  for (const prefix of ['WEB_', 'WEB_DETAIL_']) {
    for (const [name, kind, roughness] of [
      ['CLM_V73_asphalt', 'roof-flat', 0.97],
      ['CLM_NEXT_CLM_NEXT_CLM_V73_slate', 'roof-slate', 0.87],
    ]) {
      const material = new THREE.MeshStandardMaterial({ name: prefix + name, color: 0x424546, roughness });
      assert.equal(outdoorSurfaceKind(material.name), kind);
      refineMaterialFinish(material);
      applySurfaceDetail(material, textures);
      const shader = {
        uniforms: {}, vertexShader: '#include <project_vertex>', fragmentShader: '#include <color_fragment>',
      };
      material.onBeforeCompile(shader);
      assert.equal(material.color.getHex(), 0x424546);
      assert.equal(material.roughness, roughness);
      assert(material.customProgramCacheKey().endsWith(kind));
      assert.equal(shader.uniforms.groundFinish, undefined);
      assert.equal(shader.fragmentShader.includes('fwidth(slateCourse)'), kind === 'roof-slate');
    }
  }
  assert.equal(outdoorSurfaceKind('WEB_Road asphalt.002'), 'asphalt');
});
