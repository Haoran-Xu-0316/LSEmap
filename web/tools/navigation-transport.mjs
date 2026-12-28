/** Build the small-screen and desktop startup transport from one approved GLB. */
import {NodeIO, VertexLayout} from '@gltf-transform/core';
import {KHRDracoMeshCompression} from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import {createHash} from 'node:crypto';
import {gzipSync, gunzipSync} from 'node:zlib';
import assert from 'node:assert/strict';
import {indexWindow, planSlot, planTableSize, visitNavigationGeometry, restoreNavigationGeometry} from '../src/navigation-geometry.js';

const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const draco = await draco3d.createDecoderModule();
const io = new NodeIO().registerExtensions([KHRDracoMeshCompression])
  .registerDependencies({'draco3d.decoder': draco}).setVertexLayout(VertexLayout.SEPARATE);

// Read the original grid from Draco rather than quantizing the model again.
function positionGrid(bytes, extension) {
  const decoder = new draco.Decoder();
  const mesh = new draco.Mesh();
  const grid = new draco.AttributeQuantizationTransform();
  try {
    decoder.SkipAttributeTransform(draco.POSITION);
    if (!decoder.DecodeArrayToMesh(bytes, bytes.length, mesh).ok() ||
        !grid.InitFromAttribute(decoder.GetAttributeByUniqueId(mesh, extension.attributes.POSITION)) ||
        grid.quantization_bits() > 23) throw Error('Unsupported navigation grid');
    const bits = grid.quantization_bits();
    return {
      navigationStep: Math.fround(grid.range() / (2 ** bits - 1)),
      // A single byte stores a recent coordinate reference or a literal marker.
      navigationWindow: 255,
      // Subtracting two signed runs needs an extra bit in the 24-bit literal.
      ...(bits <= 22 ? {navigationXZ: 1} : {}),
    };
  } finally {
    for (const object of [grid, mesh, decoder]) draco.destroy(object);
  }
}

// Change vertex storage order only. Preserve triangle order, winding, UV seams
// and duplicate vertices with different attributes.
function orderByFirstUse(primitive) {
  const count = primitive.getAttribute('POSITION').getCount();
  const indices = primitive.getIndices().getArray();
  const order = new Int32Array(count).fill(-1);
  let next = 0;
  for (const index of indices) if (order[index] === -1) order[index] = next++;
  for (let i = 0; i < count; ++i) if (order[i] === -1) order[i] = next++;
  for (const attribute of primitive.listAttributes()) {
    const values = attribute.getArray();
    const original = values.slice();
    const width = attribute.getElementSize();
    for (let i = 0; i < count; ++i) for (let k = 0; k < width; ++k)
      values[order[i]*width + k] = original[i*width + k];
  }
  for (let i = 0; i < indices.length; ++i) indices[i] = order[indices[i]];

  // Keep the delta-only format if a long edge needs all available bits.
  const limit = (2 ** (8 * indices.BYTES_PER_ELEMENT) - indexWindow - 2) / 2;
  for (let i = 1; i < indices.length; ++i)
    if (Math.abs(indices[i] - indices[i-1]) > limit) return;
  const accessor = primitive.getIndices();
  accessor.setExtras({...accessor.getExtras(), navigationWindow:indexWindow});
}

function encodeGeometry(points, min, step, indices, repeats, window, plan) {
  const n = points.length / 3;
  const xyz = new Uint8Array(points.byteLength);
  const runs = plan && new Int32Array(planTableSize);
  for (let axis = 0; axis < 3; ++axis) {
    const lastIndex = new Map();
    const base = 4 * axis * n;
    const predict = plan && axis === 2;
    let literals = 0, previous = 0, previousX = 0;
    for (let i = 0; i < n; ++i) {
      const q = Math.round((points[i*3 + axis] - min[axis]) / step);
      let delta = q - previous;
      if (predict) {
        const x = Math.round((points[3*i] - min[0]) / step);
        const dx = x - previousX;
        previousX = x;
        if (dx) {
          const slot = planSlot(dx);
          const run = delta * Math.sign(dx);
          delta = run - runs[slot];
          runs[slot] = run;
        }
      }
      const last = lastIndex.get(q);
      if (last !== undefined && i - last <= repeats) {
        xyz[base + i] = i - last - 1;
      } else {
        xyz[base + i] = repeats;
        const value = (delta << 1) ^ (delta >> 31);
        for (let k = 0; k < 3; ++k)
          xyz[base + (k + 1)*n + literals] = value >>> (8*k);
        ++literals;
      }
      // X and Z often refer to the same earlier vertex.
      if (predict) xyz[base + i] ^= xyz[i];
      lastIndex.set(q, i);
      previous = q;
    }
  }
  new Uint8Array(points.buffer, points.byteOffset, points.byteLength).set(xyz);
  const faces = new Uint8Array(indices.byteLength);
  // Sign-extend the wrapped difference before zigzag encoding. This also
  // handles jumps across the midpoint of the unsigned index range.
  const shift = 32 - 8 * indices.BYTES_PER_ELEMENT;
  let next = 0;
  for (let i = 0; i < indices.length; ++i) {
    const delta = ((indices[i] - (i ? indices[i-1] : 0)) << shift) >> shift;
    let value = (delta << 1) ^ (delta >> 31);
    if (window) {
      if (indices[i] === next) {
        value = 0;
        ++next;
      } else {
        value += window + 1;
        for (let gap = 1; gap <= window && gap <= i; ++gap) {
          if (indices[i - gap] !== indices[i]) continue;
          value = gap;
          break;
        }
      }
    }
    for (let k = 0; k < indices.BYTES_PER_ELEMENT; ++k)
      faces[k*indices.length + i] = value >>> (8*k);
  }
  new Uint8Array(indices.buffer, indices.byteOffset, indices.byteLength).set(faces);
}

export async function packNavigation(source) {
  const {json, resources} = await io.binaryToJSON(source);
  const document = await io.readBinary(source);
  const binary = Object.values(resources)[0];
  for (const [i, mesh] of document.getRoot().listMeshes().entries()) {
    for (const [j, primitive] of mesh.listPrimitives().entries()) {
      const extension = json.meshes[i].primitives[j].extensions.KHR_draco_mesh_compression;
      const view = json.bufferViews[extension.bufferView];
      const start = view.byteOffset ?? 0;
      const grid = positionGrid(binary.subarray(start, start + view.byteLength), extension);
      const position = primitive.getAttribute('POSITION');
      position.setExtras({...position.getExtras(), ...grid});
      orderByFirstUse(primitive);
    }
  }
  for (const extension of document.getRoot().listExtensionsUsed()) extension.dispose();
  const raw = await io.writeBinary(document);
  const filtered = new Uint8Array(raw).buffer;
  visitNavigationGeometry(filtered, encodeGeometry);
  const digest = sha256(new Uint8Array(filtered));
  const compressed = gzipSync(new Uint8Array(filtered), {level:9});
  compressed[9] = 255;
  // Never publish a pack that loses even one bit after vertex reordering.
  if (!Buffer.from(restoreNavigationGeometry(filtered)).equals(raw))
    throw Error('Navigation transfer changed the decoded geometry');
  return {compressed, descriptor:{
    url:'/assets/campus-low-bandwidth-delta-' + digest.slice(0, 16) + '.glb.gz',
    bytes:raw.byteLength, sha256:digest, sourceSha256:sha256(source),
  }};
}

// Read the actual deployment files independently. Comparing vertices by
// triangle corner catches changes to winding, seams, colours and normals.
export async function verifyNavigation(source, compressed) {
  const bytes = gunzipSync(compressed, {maxOutputLength:16*1024*1024});
  const digest = sha256(bytes);
  const restored = new Uint8Array(restoreNavigationGeometry(new Uint8Array(bytes).buffer));
  const original = await io.readBinary(source);
  const expanded = await io.readBinary(restored);
  const {json:a} = await io.binaryToJSON(source);
  const {json:b} = await io.binaryToJSON(restored);
  for (const key of ['scenes','nodes','materials','textures','samplers'])
    assert.deepEqual(b[key], a[key], 'Navigation changed ' + key);
  const primitives = document => document.getRoot().listMeshes().flatMap(m => m.listPrimitives());
  const textures = document => document.getRoot().listTextures().map(t => sha256(t.getImage()));
  assert.deepEqual(textures(expanded), textures(original));
  const before = primitives(original), after = primitives(expanded);
  assert.equal(after.length, before.length);
  for (const [i, primitive] of before.entries()) {
    const result = after[i];
    assert.equal(result.getMaterial().getName(), primitive.getMaterial().getName());
    assert.deepEqual(result.listSemantics(), primitive.listSemantics());
    const left = primitive.getIndices().getArray(), right = result.getIndices().getArray();
    assert.equal(right.length, left.length);
    for (const semantic of primitive.listSemantics()) {
      const input = primitive.getAttribute(semantic), output = result.getAttribute(semantic);
      assert.equal(output.getNormalized(), input.getNormalized());
      assert.equal(output.getType(), input.getType());
      assert.equal(output.getComponentType(), input.getComponentType());
      const src = input.getArray(), dst = output.getArray(), width = input.getElementSize();
      for (let j = 0; j < left.length; j++) for (let k = 0; k < width; k++)
        if (src[left[j]*width+k] !== dst[right[j]*width+k])
          throw Error(`Navigation changed ${semantic} on primitive ${i}, corner ${j}`);
    }
  }
  return {url:'/assets/campus-low-bandwidth-delta-' + digest.slice(0,16) + '.glb.gz',
    bytes:bytes.length, sha256:digest, sourceSha256:sha256(source)};
}
