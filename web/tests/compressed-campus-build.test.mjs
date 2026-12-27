import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gunzipSync} from 'node:zlib';
import {readFile} from 'node:fs/promises';
import {compressCampusSegment, mobileSegmentSize} from '../tools/campus_transport.mjs';
import {packNavigation, verifyNavigation} from '../tools/navigation-transport.mjs';
import {restoreNavigationGeometry, visitNavigationGeometry} from '../src/navigation-geometry.js';

test('the packed overview preserves every triangle and cannot reference a previous axis', async () => {
  const source = await readFile(new URL('../src/campus-low-bandwidth.glb', import.meta.url));
  const {compressed, descriptor} = await packNavigation(source);
  assert.deepEqual(await verifyNavigation(source, compressed), descriptor);
  const bytes = new Uint8Array(gunzipSync(compressed)).buffer;
  // A distance of one is invalid at the first coordinate of the second axis.
  let changed = false;
  visitNavigationGeometry(bytes, (points, min, step, indices, repeats) => {
    if (changed || !repeats) return;
    const n = points.length / 3;
    const codes = new Uint8Array(bytes, points.byteOffset, points.byteLength);
    codes[3*n] = codes[4*n] = codes[5*n] = 0;
    changed = true;
  });
  assert.ok(changed);
  assert.throws(() => restoreNavigationGeometry(bytes), /coordinate reference/);
});

test('release gzip keeps exact model bytes and has a reproducible platform-neutral header',()=>{
 const original=Buffer.from(Array.from({length:4096},(_,index)=>index%251));
 const first=compressCampusSegment(original),second=compressCampusSegment(original);
 assert.deepEqual([...first.subarray(0,10)],[31,139,8,0,0,0,0,0,0,255]);
 assert.deepEqual(first,second);assert.deepEqual(gunzipSync(first),original);
 for(const platform of [3,19]){const platformHeader=Buffer.from(first);platformHeader[9]=platform;
  assert.deepEqual(gunzipSync(platformHeader),original);
  platformHeader[9]=255;assert.deepEqual(platformHeader,first);
 }
});

test('mobile packing absorbs short tails and bounds every retry', () => {
  const mib = 1024 * 1024;
  for (const [bytes, expected] of [
    [20, 1], [9*mib, 1], [9*mib+1, 2], [16.5*mib+1, 2],
    [17*mib, 2], [17*mib+1, 3], [25*mib-1, 3],
  ]) {
    const size = mobileSegmentSize(bytes);
    assert.equal(Math.ceil(bytes / size), expected);
    assert(size <= 9*mib);
    const tail = bytes - (expected-1)*size;
    assert(tail > 0 && size - tail < expected);
  }
  for (const invalid of [0, -1, 1.5, NaN]) assert.throws(() => mobileSegmentSize(invalid), RangeError);
});
