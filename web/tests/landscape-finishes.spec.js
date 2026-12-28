import {test, expect} from '@playwright/test';
import {createServer} from 'vite';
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
      const scene = new THREE.Scene();
      scene.add(new THREE.HemisphereLight(0xffffff, 0x555555, 2));
      const camera = new THREE.PerspectiveCamera(50, 1, .1, 100);
      camera.position.z = 5;
      const geometry = new THREE.SphereGeometry(1, 16, 12);
      const map = new THREE.Texture(), records = [];
      const names = ['WEB_Road asphalt', 'WEB_SITE_V47_slab_0', 'WEB_MAR25_bark',
        'WEB_SITE_NEXT_SITE_NEXT_PORTSMOUTH_soil', 'WEB_London plane foliage',
        'WEB_Context muted stone', bark, 'WEB_SITE232_LIF_opaque_foliage_1'];
      for (const name of names) for (const texture of [null, map]) {
        const material = new THREE.MeshStandardMaterial({color:0x778866, map:texture});
        material.name = name;
        refineMaterialFinish(material);
        const palette = material.color.getHex();
        applySurfaceDetail(material);
        const hook = material.onBeforeCompile;
        applySurfaceDetail(material);
        const shader = {uniforms:{}, vertexShader:'#include <project_vertex>',
          fragmentShader:['color_fragment', 'roughnessmap_fragment', 'normal_fragment_maps']
            .map(part => '#include <' + part + '>').join('\n')};
        material.onBeforeCompile(shader);
        const mesh = new THREE.Mesh(geometry, material);
        scene.add(mesh);
        renderer.render(scene, camera);
        scene.remove(mesh);
        records.push({
          name, mapped:Boolean(texture), unchangedMap:material.map === texture, palette:palette === material.color.getHex(),
          idempotent:hook === material.onBeforeCompile, filtered:shader.fragmentShader.includes('coarseVisibility'),
          plates:shader.fragmentShader.includes('barkFade'), boughs:shader.fragmentShader.includes('boughVisibility'),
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
      if (record.mapped) {
        expect(record.filtered || record.plates || record.boughs).toBe(false);
        expect(record.bump).toBeUndefined();
        continue;
      }
      expect(record.filtered, record.name).toBe(true);
      expect(record.plates).toBe(record.name === bark);
      expect(record.boughs).toBe(record.name.includes('foliage'));
      const expected = record.name.includes('foliage') ? 0 : record.name.includes('bark') ? .0012 :
        /stone|slab/.test(record.name) ? .00035 : .0008;
      expect(record.bump, record.name).toBeCloseTo(expected, 6);
    }
  } finally { await server.close(); }
});
