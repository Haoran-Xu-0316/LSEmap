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
  let indexed = false;
  visitNavigationGeometry(bytes, (points, min, step, indices, repeats, window) => {
    if (window === 12) indexed = true;
    assert.equal(repeats, 255);
    if (changed) return;
    const n = points.length / 3;
    const codes = new Uint8Array(bytes, points.byteOffset, points.byteLength);
    codes[4*n] = 0;
    changed = true;
  });
  assert.ok(changed && indexed);
  assert.throws(() => restoreNavigationGeometry(bytes), /coordinate reference/);
});

test('corner references stay within their own mesh and preserve signed jumps', () => {
  // Written independently of the encoder. The last triangle returns from
  // vertex 3 to 0 with a signed delta, then copies two recent corners.
  for (const Type of [Uint16Array, Uint32Array]) {
    const json = JSON.stringify({
      meshes:[{primitives:[{attributes:{POSITION:0}, indices:1}]}],
      accessors:[
        {bufferView:0, componentType:5126, count:4, min:[0,0,0], extras:{navigationStep:1, navigationWindow:255}},
        {bufferView:1, componentType:Type === Uint16Array ? 5123 : 5125, count:9, extras:{navigationWindow:12}},
      ],
      bufferViews:[{buffer:0}, {buffer:0, byteOffset:48}],
    });
    const length = Math.ceil(json.length / 4) * 4;
    const start = 28 + length;
    const buffer = new ArrayBuffer(start + 48 + 9 * Type.BYTES_PER_ELEMENT);
    new DataView(buffer).setUint32(12, length, true);
    new Uint8Array(buffer, 20, length).set(new TextEncoder().encode(json.padEnd(length)));
    for (let axis = 0; axis < 3; axis++) new Uint8Array(buffer)[start + 16 * axis] = 255;
    const codes = new Uint8Array(buffer, start + 48);
    codes.set([0,0,0,1,3,0,18,4,3]);
    const output = restoreNavigationGeometry(buffer.slice(0));
    assert.deepEqual([...new Type(output, start + 48)], [0,1,2,2,1,3,0,2,3]);
    codes[6] = 0;
    assert.throws(() => restoreNavigationGeometry(buffer.slice(0)), /navigation vertex/);
    codes[6] = 15;
    assert.throws(() => restoreNavigationGeometry(buffer.slice(0)), /index delta/);
    codes[0] = 1;
    assert.throws(() => restoreNavigationGeometry(buffer.slice(0)), /index reference/);
  }
});

test('old and new overview byte planes restore the same positions and reversed index step', () => {
  // Three vertices in the first two axes, all zero in the third. Include a
  // two-step lookup and a negative index delta independently of the encoder.
  for (const [navigationWindow, x, y, z] of [
    [0, [6,0,3], [0,2,1], []],
    [256, [6,0,3, 1,0,1], [0,2,1, 1,1,0], [0,0,0, 1]],
    [255, [255,0,255, 6,3], [255,255,1, 0,2], [255]],
  ]) {
    const scene = JSON.stringify({
      meshes:[{primitives:[{attributes:{POSITION:0}, indices:1}]}],
      accessors:[
        {bufferView:0, componentType:5126, count:3, min:[0,0,0], extras:{navigationStep:1,navigationWindow}},
        {bufferView:1, componentType:5123, count:3},
      ],
      bufferViews:[{buffer:0},{buffer:0,byteOffset:36}],
    });
    const length = Math.ceil(scene.length / 4) * 4;
    const buffer = new ArrayBuffer(28 + length + 44);
    new DataView(buffer).setUint32(12, length, true);
    new Uint8Array(buffer, 20, length).set(new TextEncoder().encode(scene.padEnd(length)));
    const bytes = new Uint8Array(buffer, 28 + length);
    const stride = navigationWindow === 255 ? 12 : 9;
    bytes.set(x); bytes.set(y, stride); bytes.set(z, 2 * stride);
    bytes.set(navigationWindow === 255 ? [0,4,1,0,0,0] : [0,2,255,0,0,255], 36);
    restoreNavigationGeometry(buffer);
    assert.deepEqual([...new Float32Array(buffer, bytes.byteOffset, 9)], [3,0,0, 3,1,0, 1,0,0]);
    assert.deepEqual([...new Uint16Array(buffer, bytes.byteOffset + 36, 3)], [0,2,1]);
  }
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
