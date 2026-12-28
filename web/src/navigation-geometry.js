// Four triangles cover most shared edges in the campus meshes.
export const indexWindow = 12;

// Consecutive edges of a facade often share the same plan direction.
// Group similar horizontal runs in a small per-mesh table. A collision
// only changes the residual length, never the recovered grid coordinate.
export const planTableSize = 1024;
export const planSlot = dx => (Math.abs(dx) >>> 4) & (planTableSize - 1);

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
    const window = index.extras?.navigationWindow ?? 0;
    const step = position.extras?.navigationStep;
    const repeats = position.extras?.navigationWindow ?? 0;
    const plan = position.extras?.navigationXZ ?? 0;
    if (plan !== 0 && (plan !== 1 || repeats !== 255))
      throw Error("Unknown navigation plan format");
    if (repeats !== 0 && repeats !== 256 && repeats !== 255) throw Error("Unknown navigation coordinate format");
    if (window !== 0 && (window !== indexWindow || repeats !== 255))
      throw Error("Unknown navigation index format");
    if (!(step > 0) || position.componentType !== 5126 || ![5123, 5125].includes(index.componentType))
      throw Error("Unexpected navigation geometry");
    visit(array(position, Float32Array, 3), position.min, step,
      array(index, index.componentType === 5123 ? Uint16Array : Uint32Array, 1), repeats, window, plan);
  }
}

// A 255-entry window uses one reference byte per coordinate. Marker 255
// consumes a signed difference from three separate byte planes. The earlier
// 256-entry and zero-window formats stored each code in three bytes.
export function restoreNavigationGeometry(buffer) {
  let scratch = new Uint8Array(0);
  const recent = new Int32Array(256);
  const runs = new Int32Array(planTableSize);
  function copy(array) {
    if (scratch.length < array.byteLength) scratch = new Uint8Array(array.byteLength);
    scratch.set(new Uint8Array(buffer, array.byteOffset, array.byteLength));
    return scratch;
  }
  visitNavigationGeometry(buffer, (points, min, step, indices, repeats, window, plan) => {
    const n = points.length / 3;
    const xyz = copy(points);
    const split = repeats === 255;
    for (let axis = 0; axis < 3; ++axis) {
      const predict = plan && axis === 2;
      if (predict) runs.fill(0);
      let q = 0, previousX = 0;
      const base = (split ? 4 : 3) * axis * n;
      let literal = base + n;
      for (let i = 0; i < n; ++i) {
        const j = base + i;
        const value = predict ? xyz[j] ^ xyz[i] : split ? xyz[j] :
          xyz[j] | (xyz[j + n] << 8) | (xyz[j + 2*n] << 16);
        const dx = predict ? points[3*i] - previousX : 0;
        const previous = q;
        if (value < repeats) {
          if (value >= i) throw Error("Invalid navigation coordinate reference");
          q = recent[(i - value - 1) & 255];
        } else {
          const delta = split
            ? xyz[literal] | (xyz[literal + n] << 8) | (xyz[literal + 2*n] << 16)
            : value - repeats;
          ++literal;
          const residual = (delta >>> 1) ^ -(delta & 1);
          q += dx ? (residual + runs[planSlot(dx)]) * Math.sign(dx) : residual;
        }
        recent[i & 255] = q;
        // Preserve integer X until its matching Z, then reproduce Draco's
        // two float32 rounding steps. Grid coordinates fit exactly in float32.
        if (predict) {
          if (dx) runs[planSlot(dx)] = (q - previous) * Math.sign(dx);
          previousX = points[3*i];
          points[3*i] = Math.fround(previousX * step) + min[0];
        }
        points[3*i + axis] = plan && axis === 0 ? q : Math.fround(q * step) + min[axis];
      }
    }
    const faces = copy(indices);
    // Zero introduces the next vertex in first-use order. Short codes
    // copy an earlier corner. Older releases only carry differences.
    let next = 0;
    for (let i = 0; i < indices.length; ++i) {
      let code = 0;
      for (let k = 0; k < indices.BYTES_PER_ELEMENT; ++k)
        code |= faces[k*indices.length + i] << (k * 8);
      if (window) {
        code >>>= 0;
        if (code === 0) {
          if (next >= n) throw Error("Unexpected navigation vertex");
          indices[i] = next++;
          continue;
        }
        if (code <= window) {
          if (code > i) throw Error("Invalid navigation index reference");
          indices[i] = indices[i - code];
          continue;
        }
        code -= window + 1;
      }
      const delta = split ? (code >>> 1) ^ -(code & 1) : code;
      const index = (i ? indices[i - 1] : 0) + delta;
      if (window && (index < 0 || index >= next)) throw Error("Invalid navigation index delta");
      indices[i] = index;
    }
  });
  return buffer;
}
