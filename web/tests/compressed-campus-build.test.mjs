import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gunzipSync} from 'node:zlib';
import {readFile} from 'node:fs/promises';
import {campusSegments, compressCampusSegment, mobileSegmentSize} from '../tools/campus_transport.mjs';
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
  visitNavigationGeometry(bytes, (points, min, step, indices, repeats, window, plan) => {
    assert.equal(plan, 1);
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

test('plan runs reverse direction, learn from references and restart with each mesh', () => {
  // Independent stream: X = 16 32 16 0 16 32 32, Z = 5 9 6 3 9 15 18.
  // Z at vertex 4 is a reference; the next literal uses its six-unit run.
  const scene = JSON.stringify({
    meshes:[0,2].map(i => ({primitives:[{attributes:{POSITION:i}, indices:i+1}]})),
    accessors:[0,2].flatMap(i => [
      {bufferView:i, componentType:5126, count:7, min:[-8,2,-3], extras:{navigationStep:0.5,navigationWindow:255,navigationXZ:1}},
      {bufferView:i+1, componentType:5123, count:3},
    ]),
    bufferViews:[0,84,92,176].map(byteOffset => ({buffer:0,byteOffset})),
  });
  function packed(version) {
    const length = Math.ceil(scene.length / 4) * 4;
    const buffer = new ArrayBuffer(28 + length + 184);
    new DataView(buffer).setUint32(12, length, true);
    new Uint8Array(buffer,20,length).set(new TextEncoder().encode(
      scene.replaceAll('"navigationXZ":1', '"navigationXZ":' + version).padEnd(length)));
    for (const offset of [0,92]) {
      const bytes = new Uint8Array(buffer,28+length+offset,92);
      bytes.set([255,255,1,255,1,3,0, 32,32,31]);
      bytes.set([255],28);
      bytes.set([0,0,254,0,3,252,255, 10,1,1,0,0,6],56);
    }
    return buffer;
  }
  const decoded = restoreNavigationGeometry(packed(1));
  visitNavigationGeometry(decoded, points => {
    assert.deepEqual([...points], [0,2,-.5, 8,2,1.5, 0,2,0, -8,2,-1.5, 0,2,1.5, 8,2,4.5, 8,2,6]);
  });
  assert.throws(() => restoreNavigationGeometry(packed(2)), /plan format/);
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

test('mesh-aligned requests survive a resized first building on desktop and mobile', () => {
  // Synthetic GLB with eleven independent, equally sized Draco ranges.
  const mib = 1024 * 1024;
  const primitive = bufferView => ({extensions:{KHR_draco_mesh_compression:{bufferView}}});
  function pack(mobile, growth, single = false) {
    const width = (mobile ? 2 : 4) * mib;
    const bufferViews = Array.from({length:11}, (_, i) => ({
      buffer:0, byteOffset:i ? width * i + growth : 0, byteLength:i ? width : width + growth,
    }));
    const meshes = single ? [{primitives:bufferViews.map((_, i) => primitive(i))}] :
      bufferViews.map((_, i) => ({primitives:[primitive(i)]}));
    const json = JSON.stringify({meshes, bufferViews});
    const length = Math.ceil(json.length / 4) * 4;
    const base = length + 28;
    const binSize = bufferViews.length * width + growth;
    const bytes = Buffer.alloc(base + binSize);
    bytes.write("glTF");
    bytes.writeUInt32LE(2, 4);
    bytes.writeUInt32LE(bytes.length, 8);
    bytes.writeUInt32LE(length, 12);
    bytes.write("JSON", 16);
    bytes.write(json.padEnd(length), 20);
    bytes.writeUInt32LE(binSize, base - 8);
    bytes.write("BIN", base - 4);
    for (const [i, view] of bufferViews.entries())
      bytes.fill(i + 1, base + view.byteOffset, base + view.byteOffset + view.byteLength);
    const segments = campusSegments(bytes, mobile);
    for (const [i, part] of segments.entries()) {
      if (i > 0 && !single)
        assert.equal(part.bytes.byteOffset - bytes.byteOffset, base + bufferViews[part.firstMesh].byteOffset);
      else assert.equal(part.firstMesh, undefined);
    }
    const parts = segments.map(part => part.bytes);
    assert.equal(parts.length, 3);
    let offset = 0;
    for (const part of parts) {
      assert.ok(part.length <= (mobile ? 9 : 18) * mib);
      assert.ok(part.equals(bytes.subarray(offset, offset + part.length)));
      if (offset && !single) assert.ok(bufferViews.some(v => offset === base + v.byteOffset));
      offset += part.length;
    }
    assert.equal(offset, bytes.length);
    return parts;
  }
  for (const mobile of [false, true]) {
    const before = pack(mobile, 0);
    const after = pack(mobile, 4096);
    assert.ok(after[0].length < after[1].length);
    assert.ok(!before[0].equals(after[0]));
    assert.ok(before[1].equals(after[1]));
    assert.ok(before[2].equals(after[2]));
    pack(mobile, 0, true);
  }
});

test('facade and pavement edits leave contiguous campus ranges reusable on both devices', async () => {
  const models = new URL('../public/models/', import.meta.url);
  const mobile = JSON.parse(await readFile(new URL('mobile-campus.json', models)));
  for (const [path, limitMiB] of [['campus.glb', 18], [mobile.url.slice('/models/'.length), 9]]) {
    const bytes = await readFile(new URL(path, models));
    const gltf = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)));
    const mesh = code => gltf.nodes.find(node => node.extras?.buildingCode === code).mesh;
    const parts = campusSegments(bytes, limitMiB === 9);
    assert.equal(parts.length, 4);
    // A new sign attached to PEA and a new SITE plate still leave a
    // complete building range available in the previous GLB.
    const split = parts[2].firstMesh;
    assert.ok(split > parts[1].firstMesh && split < parts[3].firstMesh);
    assert.ok(mesh('PEA') >= parts[1].firstMesh && mesh('PEA') < parts[3].firstMesh);
    assert.equal(parts[1].firstMesh, mesh('CONTEXT') + 1);
    assert.equal(parts.at(-1).firstMesh, mesh('SITE'));
    let offset = 0;
    for (const part of parts) {
      assert.ok(part.bytes.length <= limitMiB * 1024 * 1024);
      assert.ok(bytes.subarray(offset, offset + part.bytes.length).equals(part.bytes));
      offset += part.bytes.length;
    }
    assert.equal(offset, bytes.length);
    const reusable = parts.slice(1, -1).reduce((sum, part) => sum + part.bytes.length, 0);
    assert.ok(reusable > bytes.length * 0.45);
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
