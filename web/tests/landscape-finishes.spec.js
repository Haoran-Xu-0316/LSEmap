import {test, expect} from '@playwright/test';
import {createServer} from 'vite';
import * as THREE from 'three';
import {prepareCrownGeometry} from '../src/foliage-materials.js';
import {readFile} from 'node:fs/promises';

const bark = 'WEB_SITE373_Plane_bark_warm_grey';

test('Lincoln’s Inn Fields retains every trunk and fork on desktop, mobile and the initial map', async () => {
  const mobile = JSON.parse(await readFile('dist/models/mobile-campus.json', 'utf8'));
  for (const path of ['dist/models/campus.glb', 'dist' + mobile.url, 'web/src/campus-low-bandwidth.glb']) {
    const bytes = await readFile(path);
    const gltf = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)));
    const landscape = gltf.nodes.find(node => node.extras?.buildingCode === 'LANDSCAPE');
    const parts = gltf.meshes[landscape.mesh].primitives;
    const wood = parts.filter(p => gltf.materials[p.material].name === bark);
    expect(wood).toHaveLength(1);
    // Fifty 6-sided flared trunks and 284 tapered 5-sided scaffold branches.
    expect(gltf.accessors[wood[0].indices].count / 3).toBe(50 * 32 + 284 * 26);
    const foliage = parts.filter(p => gltf.materials[p.material].name.includes('LIF_opaque_foliage'));
    expect(foliage).toHaveLength(4);
    for (const p of foliage) {
      const material = gltf.materials[p.material];
      expect(material.alphaMode ?? 'OPAQUE').toBe('OPAQUE');
      expect(gltf.accessors[p.attributes.POSITION].min[2]).toBeLessThan(-265);
    }
  }
});

test('the same crown stays closed and bounded on both the startup and full map', () => {
  const material = new THREE.MeshStandardMaterial({name:'WEB_SITE232_LIF_opaque_foliage_2'});
  const geometry = new THREE.BufferGeometry();
  const positions = [1, 2, -120, 0, 8, -121, 1, 9, -120, 1, 9, -120, 2, 8, -119, 1, 2, -120];
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  const startup = geometry.clone();
  geometry.computeVertexNormals();
  const normals = geometry.attributes.normal.array.slice();
  for (const surface of [startup, geometry]) {
    prepareCrownGeometry({geometry:surface, material});
    const points = surface.attributes.position;
    const values = Array.from(points.array);
    expect(values.slice(0, 3)).toEqual(positions.slice(0, 3));
    expect(values.slice(6, 9)).toEqual(values.slice(9, 12));
    expect(values).not.toEqual(positions);
    expect(values).toHaveLength(positions.length);
    for (let i = 0; i < points.count; i++) {
      const p = new THREE.Vector3().fromBufferAttribute(points, i);
      expect(surface.boundingBox.containsPoint(p)).toBe(true);
      expect(p.distanceTo(surface.boundingSphere.center)).toBeLessThanOrEqual(surface.boundingSphere.radius + 1e-6);
      expect(p.distanceTo(new THREE.Vector3().fromArray(positions, i * 3))).toBeLessThan(.65);
    }
    prepareCrownGeometry({geometry:surface, material});
    expect(Array.from(points.array)).toEqual(values);
  }
  expect(geometry.attributes.normal.array).toEqual(normals);
  expect(startup.attributes.normal.count).toBe(geometry.attributes.normal.count);
  expect(startup.attributes.position.array).toEqual(geometry.attributes.position.array);
});

test('planter shading joins split normals and leaves furniture and mapped plants intact', () => {
  const material = new THREE.MeshStandardMaterial();
  const plant = new THREE.BufferGeometry();
  const points = [0,1,0, 1,1,0, 0,2,0, 0,1,0, 0,1,1, 1,1,0];
  plant.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
  plant.computeVertexNormals();
  const original = plant.attributes.normal.array.slice();

  material.name = 'WEB_DETAIL_MAR349_green_furniture';
  prepareCrownGeometry({geometry:plant, material});
  expect(plant.attributes.normal.array).toEqual(original);
  material.name = 'WEB_DETAIL_MAR349_leaves_deep';
  material.map = new THREE.Texture();
  prepareCrownGeometry({geometry:plant, material});
  expect(plant.attributes.normal.array).toEqual(original);

  material.map = null;
  prepareCrownGeometry({geometry:plant, material});
  const normal = plant.attributes.normal;
  expect(Array.from(plant.attributes.position.array)).toEqual(points);
  expect(normal.getY(0)).toBeCloseTo(Math.SQRT1_2);
  expect(normal.getZ(0)).toBeCloseTo(Math.SQRT1_2);
  expect(normal.getZ(3)).toBe(normal.getZ(0));
  expect(normal.getY(3)).toBe(normal.getY(0));
});

test('landscape finishes compile with filtered detail and retain source maps', async ({page}) => {
  const server = await createServer({server:{host:'127.0.0.1', port:0}, logLevel:'error'});
  try {
    await server.listen();
    await page.goto('http://127.0.0.1:' + server.httpServer.address().port);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    const result = await page.evaluate(async bark => {
      const THREE = await import('/@id/three');
      const {applySurfaceDetail, refineMaterialFinish} = await import('/src/surface-materials.js');
      const renderer = new THREE.WebGLRenderer();
      renderer.setSize(128, 128);
      renderer.shadowMap.enabled = true;
      const scene = new THREE.Scene();
      scene.add(new THREE.HemisphereLight(0xffffff, 0x555555, 2));
      const sun = new THREE.DirectionalLight(0xffffff, 2);
      sun.castShadow = true;
      sun.shadow.mapSize.set(32, 32);
      scene.add(sun);
      const camera = new THREE.PerspectiveCamera(50, 1, .1, 100);
      camera.position.z = 5;
      const geometry = new THREE.SphereGeometry(1, 16, 12);
      const map = new THREE.Texture(), records = [];
      const names = ['WEB_Road asphalt', 'WEB_SITE_V47_slab_0', 'WEB_MAR25_bark',
        'WEB_SITE_NEXT_SITE_NEXT_PORTSMOUTH_soil', 'WEB_London plane foliage',
        'WEB_DETAIL_MAR349_leaves_lime', 'WEB_CKK350_leaves_laurel', 'WEB_DETAIL_CBG348_leaf_olive',
        'WEB_Context muted stone', 'WEB_Lincoln Inn Fields grass.001', bark, 'WEB_SITE232_LIF_opaque_foliage_1'];
      for (const name of names) for (const texture of [null, map]) {
        const material = new THREE.MeshStandardMaterial({color:0x778866, map:texture});
        material.name = name;
        refineMaterialFinish(material);
        const palette = material.color.getHex();
        applySurfaceDetail(material);
        const hook = material.onBeforeCompile;
        applySurfaceDetail(material);
        const shader = {uniforms:{}, vertexShader:'#include <project_vertex>',
          fragmentShader:['color_fragment', 'roughnessmap_fragment', 'normal_fragment_maps', 'lights_fragment_end']
            .map(part => '#include <' + part + '>').join('\n')};
        material.onBeforeCompile(shader);
        const mesh = new THREE.Mesh(geometry, material);
        mesh.receiveShadow = true;
        scene.add(mesh);
        renderer.render(scene, camera);
        scene.remove(mesh);
        records.push({
          name, mapped:Boolean(texture), unchangedMap:material.map === texture, palette:palette === material.color.getHex(),
          idempotent:hook === material.onBeforeCompile, filtered:shader.fragmentShader.includes('coarseVisibility'),
          plates:shader.fragmentShader.includes('barkFade'), boughs:shader.fragmentShader.includes('boughVisibility'),
          planted:shader.fragmentShader.includes('vFoliagePosition') && shader.vertexShader.includes('vFoliagePosition *='),
          dapple:shader.fragmentShader.includes('shade * fleck'),
          bump:shader.uniforms.surfaceBump?.value,
        });
        material.dispose();
      }
      const calls = renderer.info.render.calls;
      geometry.dispose();
      map.dispose();
      renderer.dispose();
      return {records, calls};
    }, bark);
    expect(errors).toEqual([]);
    expect(result.calls).toBe(1);
    for (const record of result.records) {
      expect(record.unchangedMap && record.palette && record.idempotent, record.name).toBe(true);
      // A source texture is authoritative. Untextured stone still receives
      // a filtered stone grain, and both tree palettes share the foliage pass.
      expect(record.dapple).toBe(!record.mapped && record.name.includes('Fields grass'));
      if (record.mapped) {
        expect(record.filtered || record.plates || record.boughs).toBe(false);
        expect(record.bump).toBeUndefined();
        continue;
      }
      if (/MAR349_|CKK350_|CBG348_/.test(record.name)) {
        expect(record.planted && record.boughs && !record.filtered).toBe(true);
        continue;
      }
      expect(record.filtered, record.name).toBe(true);
      expect(record.plates).toBe(record.name === bark);
      expect(record.boughs).toBe(record.name.includes('foliage'));
      const expected = /foliage|Fields grass/.test(record.name) ? 0 : record.name.includes('bark') ? .0012 :
        /stone|slab/.test(record.name) ? .00035 : .0008;
      expect(record.bump, record.name).toBeCloseTo(expected, 6);
    }
  } finally { await server.close(); }
});
