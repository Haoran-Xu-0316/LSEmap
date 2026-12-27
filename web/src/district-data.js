// Keep the OSM attribution, IDs, heights, and topology in a single JSON line.
// Separate ring origins from steps so gzip sees the repeated short edges.
// Coordinates stay in the source's integer half-metres throughout.
const escape = -128;

export function encodeDistrict({buildings, roads, ...metadata}) {
  const origins = [], steps = [];
  const sizes = rings => rings.map(points => {
    origins.push(points[0], points[0] >> 8, points[1], points[1] >> 8);
    for (let i = 2; i < points.length; i++) {
      const delta = points[i] - points[i - 2];
      if (delta > escape && delta <= 127) steps.push(delta);
      else steps.push(escape, delta, delta >> 8);
    }
    return points.length / 2;
  });
  const last = {w:0, r:0};
  const records = buildings.map(([id, height, basis, rings]) => {
    const kind = id[0], value = Number(id.slice(1));
    const ref = kind + (value - last[kind]);
    last[kind] = value;
    return [ref, height, basis, sizes(rings)];
  });
  const paths = roads.map(sizes);
  const header = new TextEncoder().encode(JSON.stringify({
    ...metadata, buildings:records, roads:paths, originBytes:origins.length,
  }) + '\n');
  const data = new Uint8Array(header.length + origins.length + steps.length);
  data.set(header);
  data.set(origins, header.length);
  data.set(steps, header.length + origins.length);
  return data;
}

export function decodeDistrict(data) {
  const split = data.indexOf(10);
  if (split < 0) throw Error('Missing district header');
  const {originBytes, buildings, roads, ...metadata} = JSON.parse(new TextDecoder().decode(data.subarray(0, split)));
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  let origin = split + 1, step = origin + originBytes;
  const rings = sizes => sizes.map(size => {
    const points = [view.getInt16(origin, true), view.getInt16(origin + 2, true)];
    origin += 4;
    for (let i = 2; i < size * 2; i++) {
      let delta = view.getInt8(step++);
      if (delta === escape) {
        delta = view.getInt16(step, true);
        step += 2;
      }
      points.push(points[i - 2] + delta);
    }
    return points;
  });
  const last = {w:0, r:0};
  const records = buildings.map(([ref, height, basis, sizes]) => {
    const kind = ref[0];
    last[kind] += Number(ref.slice(1));
    return [kind + last[kind], height, basis, rings(sizes)];
  });
  const paths = roads.map(rings);
  if (origin !== split + 1 + originBytes || step !== data.byteLength) throw Error('Invalid district extent');
  return {...metadata, buildings:records, roads:paths};
}
