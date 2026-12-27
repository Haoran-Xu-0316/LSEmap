// The overview uses separate tightly packed positions and triangle indices.
// Descend only into the release's verified, single-buffer GLB.
export function visitNavigationGeometry(buffer, visit) {
  const length = new DataView(buffer).getUint32(12, true);
  const scene = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, length)));
  function array(accessor, Type, components) {
    const view = scene.bufferViews[accessor.bufferView];
    const start = 28 + length + (view.byteOffset ?? 0) + (accessor.byteOffset ?? 0);
    if (view.buffer !== 0 || view.byteStride && view.byteStride !== Type.BYTES_PER_ELEMENT * components)
      throw Error("Unexpected navigation buffer layout");
    return new Type(buffer, start, components * accessor.count);
  }
  for (const mesh of scene.meshes) for (const primitive of mesh.primitives) {
    const position = scene.accessors[primitive.attributes.POSITION];
    const index = scene.accessors[primitive.indices];
    const step = position.extras?.navigationStep;
    const repeats = position.extras?.navigationWindow ?? 0;
    if (repeats !== 0 && repeats !== 256 && repeats !== 255) throw Error("Unknown navigation coordinate format");
    if (!(step > 0) || position.componentType !== 5126 || ![5123, 5125].includes(index.componentType))
      throw Error("Unexpected navigation geometry");
    visit(array(position, Float32Array, 3), position.min, step,
      array(index, index.componentType === 5123 ? Uint16Array : Uint32Array, 1), repeats);
  }
}

// A 255-entry window uses one reference byte per coordinate. Marker 255
// consumes a signed difference from three separate byte planes. The earlier
// 256-entry and zero-window formats stored each code in three bytes.
export function restoreNavigationGeometry(buffer) {
  let scratch = new Uint8Array(0);
  const recent = new Int32Array(256);
  function copy(array) {
    if (scratch.length < array.byteLength) scratch = new Uint8Array(array.byteLength);
    scratch.set(new Uint8Array(buffer, array.byteOffset, array.byteLength));
    return scratch;
  }
  visitNavigationGeometry(buffer, (points, min, step, indices, repeats) => {
    const n = points.length / 3;
    const xyz = copy(points);
    const split = repeats === 255;
    for (let axis = 0; axis < 3; ++axis) {
      let q = 0;
      const base = (split ? 4 : 3) * axis * n;
      let literal = base + n;
      for (let i = 0; i < n; ++i) {
        const j = base + i;
        const value = split ? xyz[j] : xyz[j] | (xyz[j + n] << 8) | (xyz[j + 2*n] << 16);
        if (value < repeats) {
          if (value >= i) throw Error("Invalid navigation coordinate reference");
          q = recent[(i - value - 1) & 255];
        } else {
          const delta = split
            ? xyz[literal] | (xyz[literal + n] << 8) | (xyz[literal + 2*n] << 16)
            : value - repeats;
          ++literal;
          q += (delta >>> 1) ^ -(delta & 1);
        }
        recent[i & 255] = q;
        // Match Draco's two float32 rounding steps, even at stone joints.
        points[3*i + axis] = Math.fround(q * step) + min[axis];
      }
    }
    const faces = copy(indices);
    for (let i = 0, previous = 0; i < indices.length; ++i) {
      let delta = 0;
      for (let k = 0; k < indices.BYTES_PER_ELEMENT; ++k)
        delta |= faces[k*indices.length + i] << (k * 8);
      if (split) delta = (delta >>> 1) ^ -(delta & 1);
      indices[i] = previous + delta;
      previous = indices[i];
    }
  });
  return buffer;
}
