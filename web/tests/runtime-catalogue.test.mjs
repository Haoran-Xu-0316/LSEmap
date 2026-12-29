import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {runtimeCatalogue} from '../tools/runtime-catalogue.mjs';
import {campusLandmarks, detailFor, roomSearch} from '../src/content.js';
import {galleryCaptureFor, galleryCards, galleryImagesForRelease, isEntranceView, streetDirectory} from '../src/gallery-images.js';
import {compressedDetailUrl} from '../src/model-loading.js';
import {interiorDaylight} from '../src/interior-lighting.js';

const source = readFileSync(new URL('../public/models/catalogue.json', import.meta.url));
const full = JSON.parse(source);
const projected = runtimeCatalogue(full);
const bytes = Buffer.from(JSON.stringify(projected));
const runtime = JSON.parse(bytes);

test('the browser catalogue preserves identity and leaves publication evidence untouched', () => {
  assert.deepEqual(full, JSON.parse(source));
  // JSON.stringify canonicalises -0 to 0. Apply the same round trip to the full source.
  assert.deepEqual(runtime, runtimeCatalogue(JSON.parse(JSON.stringify(full))));
  assert.equal(runtime.version, full.version);
  assert.equal(runtime.sourceModelSha256, full.sourceModelSha256);
  assert.deepEqual(runtime.buildings.map(b => b.code), full.buildings.map(b => b.code));
  assert.ok(gzipSync(bytes).length < gzipSync(source).length / 2);
});

test('room search accepts room codes, punctuation and the full published directory', () => {
  const find = roomSearch(projected.buildings);
  const expected = full.buildings.flatMap(b => (b.interiorSpaces ?? []).map(room => [b.code, room.id]));
  assert.deepEqual(find().map(room => [room.code, room.id]), expected);
  for (const building of full.buildings) {
    for (const room of building.interiorSpaces ?? []) {
      for (const query of [room.label, room.id]) {
        assert.ok(find(query).some(hit => hit.code === building.code && hit.id === room.id), query);
      }
    }
  }
  for (const [query, expected] of [
    ['ＭＡＲ ２．０４','mar-204'], ['CBG.B1.02','cbg-b102-auditorium'],
    ['Old SSC','old-ssc'], ['学生服务中心','old-ssc'], ['Three Tuns Bar','saw-three-tuns'],
    ['Denning Learning Space','saw-denning'], ['Denning Learning Cafe','saw-denning'],
    ['CON一层学习区','con-methodology'], ['CON一层茶水间','con-tea-point'],
    ['Plaza Cafe','lrb-plaza-cafe-seating'], ['体育馆','mar-sports-hall'],
  ]) assert.deepEqual(find(query).map(room => room.id), [expected]);
  for (const query of ['','--','1','不存在的教室']) assert.deepEqual(find(query), []);
});

test('every building, room and section retains its framing, evidence and verified assets', () => {
  function compareView(actual, expected) {
    for (const key of ['interiorAsset', 'interiorBounds', 'interiorView', 'interiorDaylight',
      'interiorSections', 'interiorSectionScope', 'interiorStudy']) {
      assert.deepEqual(actual[key], expected[key], (expected.id ?? expected.code) + ' ' + key);
    }
    assert.deepEqual(interiorDaylight(actual), interiorDaylight(expected));
    for (const key of ['detailedExterior', 'detailedInterior']) {
      const asset = expected[key];
      if (!asset) continue;
      const {url, bytes, sha256} = asset;
      assert.deepEqual(actual[key], {url, bytes, sha256});
      assert.equal(compressedDetailUrl(actual[key]), compressedDetailUrl(asset));
    }
  }
  for (const [i, building] of full.buildings.entries()) {
    // Check the unencoded records as well, including the exact sign of every coordinate.
    const actual = projected.buildings[i];
    for (const key of ['name', 'address', 'status', 'bounds', 'exteriorFramingCorners', 'exteriorDirection',
      'detailView', 'closeupImage', 'interior', 'defaultInteriorSpace']) {
      assert.deepEqual(actual[key], building[key], building.code + ' ' + key);
    }
    compareView(actual, building);
    assert.deepEqual(actual.interiorSpaces?.map(s => s.id), building.interiorSpaces?.map(s => s.id));
    for (const [index, room] of (building.interiorSpaces ?? []).entries()) {
      const space = actual.interiorSpaces[index];
      for (const key of ['label', 'gallery', 'scope']) assert.equal(space[key], room[key]);
      compareView(space, room);
    }
  }
});

test('every direct building, entrance, public interior and room view has a current card', () => {
  const published = galleryImagesForRelease(runtime.buildings);
  const {images} = JSON.parse(readFileSync(new URL('../public/gallery-manifest.json', import.meta.url)));
  const records = new Map(images.map(record => [record.name, record]));
  for (const building of runtime.buildings) {
    const details = detailFor(building);
    if (!details.images.length) continue;
    const cards = galleryCards(building, details);
    const expected = [details.images[cards.cover][0]];
    if (building.detailView) expected.push(cards.entrance);
    if (building.interior) expected.push(cards.interior);
    if (details.streetView) {
      const {name} = details.streetView;
      assert.equal(galleryCaptureFor(building, records.get(name))?.mode, 'exterior', name);
      expected.push(name);
    }
    for (const space of building.interiorSpaces ?? []) expected.push(space.gallery);
    for (const name of expected) {
      assert.ok(details.images.some(([id]) => id === name), name);
      assert.ok(published.get(name)?.has('card'), name);
    }
  }
});

test('all descriptions, image sets, camera actions and landmark searches agree with the source', () => {
  const {images} = JSON.parse(readFileSync(new URL('../public/gallery-manifest.json', import.meta.url)));
  const byName = new Map(images.map(image => [image.name, image]));
  assert.deepEqual(galleryImagesForRelease(runtime.buildings), galleryImagesForRelease(full.buildings));
  for (const [i, building] of full.buildings.entries()) {
    const actual = runtime.buildings[i];
    assert.deepEqual(detailFor(actual), detailFor(building));
    for (const [name] of detailFor(building).images) {
      const image = byName.get(name);
      assert.ok(image, name);
      assert.equal(galleryCaptureFor(actual, image), image, name);
      assert.equal(isEntranceView(actual, image), isEntranceView(building, image), name);
    }
  }
  const streets = streetDirectory(runtime.buildings, byName);
  const expected = images.filter(image => image.mode === 'campus' && image.name !== 'campus');
  assert.deepEqual(streets.map(street => street.image).sort(), expected.map(record => record.name).sort());
  const previews = galleryImagesForRelease(runtime.buildings);
  for (const {image, host, capture} of streets) {
    assert.ok(previews.get(image)?.has('strip'), image);
    assert.equal(capture, byName.get(image));
    assert.ok(detailFor(runtime.buildings.find(b => b.code === host)).images.some(([id]) => id === image));
  }
  const broken = new Map(byName);
  broken.set('old-clare-market-granite', {...byName.get('old-clare-market-granite'), view:null});
  assert.ok(!streetDirectory(runtime.buildings, broken).some(view => view.image === 'old-clare-market-granite'));
  for (const {host, image} of campusLandmarks) {
    const building = runtime.buildings.find(b => b.code === host);
    assert.equal(galleryCaptureFor(building, byName.get(image))?.mode, 'campus', image);
  }
});
