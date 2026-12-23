import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { outdoorSurfaceKind } from '../src/surface-materials.js';

const json = async path => JSON.parse(await readFile('dist' + path, 'utf8'));

// Test materials actually bound to mesh primitives, including the fallback model.
async function boundMaterials(url, nodeName) {
  const glb = await readFile('dist' + url);
  const model = JSON.parse(glb.toString('utf8', 20, 20 + glb.readUInt32LE(12)));
  const nodes = model.nodes.filter(n => n.mesh != null && (!nodeName || n.name === nodeName));
  const faces = nodes.flatMap(n => model.meshes[n.mesh].primitives);
  return faces.map(p => model.materials[p.material]);
}

test('61A retains the registered street frontage and glazed lift lobbies across detail levels', async () => {
  const { buildings } = await json('/models/catalogue.json');
  const building = buildings.find(b => b.code === '61A');
  const variants = [
    ['/models/campus.glb', '61A'],
    [building.detailedExterior.url],
    ['/models/61a-interior.glb'],
    [building.detailedInterior.url],
  ];
  for (const [url, node] of variants) {
    const materials = await boundMaterials(url, node);
    for (const suffix of ['61A_NEXT_V17_61A_finish', 'ALD302_clear_neutral_glazing',
      'ALD222_physically_backed_two_floor_glass', 'ALD354_steel', 'ALD354_walnut']) {
      expect(materials.some(m => m.name.endsWith(suffix)), url + ' ' + suffix).toBe(true);
    }
    // The door used to disappear when the exterior batch was replaced.
    // Other windows have the same historic suffix, so test the door itself.
    const door = materials.find(m => m.name.endsWith('61A364_ALD302_clear_neutral_glazing'));
    expect(door, url).toMatchObject({
      alphaMode: 'BLEND', extras: { webSurfaceRole: 'glazing', webClosedGlazing: true },
    });
    expect(door.pbrMetallicRoughness.baseColorFactor[3]).toBeCloseTo(.23);
    for (const finish of ['61A364_alloy', '61A364_walnut', '61A364_travertine']) {
      expect(materials.some(m => m.name.endsWith(finish)), url + ' ' + finish).toBe(true);
    }
    const pane = materials.find(m => m.name.endsWith('ALD354_glazing'));
    expect(pane, url).toMatchObject({
      alphaMode: 'BLEND', extras: { webSurfaceRole: 'glazing', webClosedGlazing: true },
    });
    expect(pane.pbrMetallicRoughness.baseColorFactor[3]).toBeCloseTo(0.25);
  }
});

test('desktop and mobile retain double-sided CKK glass and the existing kerb joints', async () => {
  const { buildings } = await json('/models/catalogue.json');
  const mobile = await json('/models/mobile-campus.json');
  const exterior = buildings.find(b => b.code === 'CKK').detailedExterior.url;
  const paving = ['LincolnSquare324_Yorkstone_paving', 'SITE321_Remnant_granite_kerb',
    ...[0, 1, 2].map(i => 'SITE321_Remnant_paving_' + i)];
  for (const url of [exterior, '/models/campus.glb', mobile.url]) {
    const materials = await boundMaterials(url);
    const pane = materials.find(m => m.name.endsWith('GLASS181_sheet_CKK_GLASS164_legacy_dielectric'));
    expect(pane, url).toMatchObject({ doubleSided: true, extras: { webSurfaceRole: 'glazing' } });
    expect(pane.extras.webClosedGlazing).toBeUndefined();
    expect(pane.pbrMetallicRoughness.baseColorFactor[3]).toBe(1);
    if (url === exterior) continue;
    for (const name of paving) {
      const stone = materials.find(m => m.name.endsWith(name));
      expect(stone, url + ' ' + name).toBeDefined();
      expect(outdoorSurfaceKind(stone.name)).toBe('stone');
    }
    expect(outdoorSurfaceKind('WEB_LincolnSquare324_planter_red')).toBeNull();
    expect(outdoorSurfaceKind('WEB_LincolnSquare324_hedge_foliage')).toBe('foliage');
    expect(outdoorSurfaceKind('WEB_Lincoln Inn Fields grass')).toBe('grass');
  }
});

test('61A switches between the atrium, both lift lobbies and the independent reception', async ({ page }) => {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto('/#61A');
  const canvas = page.locator('canvas');
  const ready = name => expect(canvas).toHaveAttribute('data-detail-ready', name, { timeout: 60000 });
  await ready('exterior-61A');
  await page.locator('#interior-view').click();
  await ready('interior-61A');
  for (const id of ['lobby-4', '4', 'lobby-6', '6', 'all']) {
    await page.locator('#interior-level').selectOption(id);
    await expect(canvas).toHaveAttribute('data-interior-section', id);
    await ready('interior-61A');
  }
  await page.locator('#interior-space').selectOption('61a-reception');
  await ready('interior-61A:61a-reception');
  await page.locator('#overview').click();
  await expect(canvas).not.toHaveAttribute('data-interior-section');
  await page.locator('.building-row[data-code="61A"]').click();
  await ready('exterior-61A');
  expect(errors).toEqual([]);
});
