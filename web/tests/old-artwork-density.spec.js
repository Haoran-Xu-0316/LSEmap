import {test, expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';

async function json(path) {
  return JSON.parse(await readFile('dist/' + path, 'utf8'));
}

async function fanlight(url) {
  const bytes = await readFile('dist' + url);
  const doc = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)));
  const sheets = {};
  for (const mesh of doc.meshes) for (const primitive of mesh.primitives) {
    const material = doc.materials[primitive.material];
    const name = /OLD372_(folded_mesh|shelf_mesh)(?:\.\d+)?$/.exec(material.name)?.[1];
    if (!name) continue;
    expect(sheets[name]).toBeUndefined();
    expect(material.alphaMode).toBe('BLEND');
    const pattern = material.extras.wireMesh;
    for (const pitch of [pattern.pitchX, pattern.pitchY]) {
      expect(pattern.width).toBeGreaterThan(0);
      expect(pattern.width).toBeLessThan(pitch);
    }
    const points = doc.accessors[primitive.attributes.POSITION];
    const uv = doc.accessors[primitive.attributes.TEXCOORD_0];
    expect(uv.type).toBe('VEC2');
    expect(uv.count).toBe(points.count);
    sheets[name] = {
      pattern, triangles:doc.accessors[primitive.indices].count / 3,
      bounds:[...points.min, ...points.max],
    };
  }
  expect(Object.keys(sheets).sort()).toEqual(['folded_mesh', 'shelf_mesh']);
  return sheets;
}

test('OLD entrance mesh survives desktop, detail and mobile packing', async () => {
  const catalogue = await json('models/catalogue.json');
  const mobile = await json('models/mobile-campus.json');
  const old = catalogue.buildings.find(b => b.code === 'OLD');
  const original = await fanlight('/models/campus.glb');
  // Compare against the approved Blender export as well as the other views.
  expect(original.folded_mesh.triangles).toBe(40827);
  expect(original.shelf_mesh.triangles).toBe(5260);
  for (const url of [old.detailedExterior.url, mobile.url]) {
    const packaged = await fanlight(url);
    for (const [name, sheet] of Object.entries(original)) {
      expect(packaged[name].pattern).toEqual(sheet.pattern);
      expect(packaged[name].triangles).toBe(sheet.triangles);
      sheet.bounds.forEach((value,i) => expect(packaged[name].bounds[i]).toBeCloseTo(value, 3));
    }
  }
});

for (const phone of [false, true]) {
  test.describe(phone ? 'phone' : 'desktop', () => {
    test.use({viewport: phone ? {width:390, height:844} : {width:1440, height:900},
      hasTouch:phone, isMobile:phone});
    test('OLD street and relief renders open from the same release', async ({page}) => {
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', msg => {
        if (/Shader Error|VALIDATE_STATUS false|GL_INVALID/.test(msg.text())) errors.push(msg.text());
      });
      const release = await json('release.json');
      await page.goto('/#OLD');
      await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready', 'exterior-OLD', {timeout:45000});
      await expect(page.locator('#fallback')).toBeHidden();
      await page.locator('#street-view').click();
      await expect(page.locator('#street-view')).toHaveAttribute('aria-pressed', 'true');
      const disclosure = page.locator('#detail-disclosure');
      if (phone && await disclosure.getAttribute('aria-expanded') === 'false') await disclosure.click();
      for (const name of ['old-houghton-entrance', 'old-relief', 'old-clare-doors', 'old-clare-sign']) {
        await page.locator('.detail-gallery img[data-gallery-name="' + name + '"]').click();
        const image = page.locator('#gallery-image');
        await expect(image).toBeVisible();
        const path = '/images/' + name + '.webp';
        const hash = release.assets[path].sha256.slice(0, 12);
        await expect(image).toHaveAttribute('src', path + '?v=' + release.version + '-' + hash);
        await image.evaluate(img => img.decode());
        await page.locator('#gallery-dialog [data-close]').click();
      }
      await page.locator('.detail-gallery img[data-gallery-name="old-clare-approach"]').click();
      await page.locator('#gallery-explore').click();
      await expect(page.locator('#detail-panel')).toBeHidden();
      await expect(page.locator('#view-mode')).toBeVisible();
      await expect(page.locator('#view-mode')).toHaveText('Old Building立体校标');
      await page.locator('#overview').click();
      await expect(page.locator('.map-caption')).toBeHidden();
      await expect(page.locator('.attribution')).toBeVisible();
      expect(errors).toEqual([]);
    });
  });
}
