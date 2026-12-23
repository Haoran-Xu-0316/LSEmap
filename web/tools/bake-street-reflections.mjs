// Bake filtered opposite elevations from the verified campus, without any
// photographic material or a runtime screen capture. Indexing is shared with GLSL.
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import draco from "draco3dgltf";
import sharp from "sharp";
import { DAYLIGHT_DIRECTION } from "../src/outdoor-environment.js";
import { STREET_VIEWS, STREET_GRID, STREET_MAP, streetTile } from "../src/street-reflections.js";
import { readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";

const mapPath = "web/public" + STREET_MAP;
const recordPath = "web/public/environment/sources.json";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

const { columns, rows, tileWidth, tileHeight } = STREET_GRID;
const pixelsPerMetre = 8;

// Light the visible street once, before filtering down to the shared atlas.
// A depth discontinuity shades the recessed side of a reveal. It must not
// tilt the normal of the nearer wall or cast a long shadow across the street.
function shadeElevation(rgba, depth, width, height, dx, dz) {
  const sun = DAYLIGHT_DIRECTION;
  const along = -dz * sun.x + dx * sun.z;
  const across = -dx * sun.x - dz * sun.z;
  const step = 1 / pixelsPerMetre;
  const slope = d => Math.abs(d) < 2 * step ? d / step : 0;
  const obstruction = d => Math.min(1, Math.max(0, (d - .035) / .24));
  for (let y = 0; y < height; y++) {
    const ground = .78 + .22 * Math.min(1, (height - y) * step / 5);
    for (let x = 0; x < width; x++) {
      const i = y * width + x;
      if (!rgba[i*4+3]) continue;
      const z = depth[i];
      const left = x ? z - depth[i-1] : 0;
      const right = x+1 < width ? z - depth[i+1] : 0;
      const top = y ? z - depth[i-width] : 0;
      const bottom = y+1 < height ? z - depth[i+width] : 0;
      const nx = (slope(left) - slope(right)) * .5;
      const ny = (slope(bottom) - slope(top)) * .5;
      const facing = (across + nx * along + ny * sun.y) / Math.sqrt(1 + nx*nx + ny*ny);
      const shade = obstruction(left) + obstruction(right) + obstruction(top) + obstruction(bottom);
      const light = ground * (.68 + .82 * Math.max(0, facing)) / (1 + .31 * shade);
      const gain = Math.pow(light, 1/2.2);
      for (let c = 0; c < 3; c++) rgba[4*i+c] = Math.min(255, Math.round(rgba[4*i+c] * gain));
    }
  }
}

// The mesh positions in the campus GLB are already in metres. A depth buffer
// chooses the closest surface at each texel, including window reveals and trees.
function elevation(campus, [code, bearing, plane, centre, distance], size) {
  const width = STREET_GRID.width * size, height = STREET_GRID.height * size;
  const W = width * pixelsPerMetre, H = height * pixelsPerMetre;
  const theta = bearing * Math.PI / 180;
  const dx = Math.cos(theta), dz = Math.sin(theta);
  const depth = new Float32Array(W * H).fill(distance + 26);
  const rgba = Buffer.alloc(W * H * 4);
  const near = Math.min(3.5, distance * .42);
  const far = distance + 26;
  for (const node of campus.getRoot().listNodes()) {
    if (!node.getMesh() || node.getName() === code || node.getName() === "SITE") continue;
    const matrix = node.getWorldMatrix();
    for (const primitive of node.getMesh().listPrimitives()) {
      const material = primitive.getMaterial();
      const glass = material.getExtras().webSurfaceRole === "glazing";
      const color = material.getBaseColorFactor();
      const toByte = x => Math.round(255 * Math.min(1, Math.pow(Math.max(0, x), 1/2.2)));
      // Keep brick and planting legible without colouring the entire pane.
      // The shared daylight component is baked once, in linear light.
      const luminance = .2126 * color[0] + .7152 * color[1] + .0722 * color[2];
      const [red, green, blue] = color.map(x =>
        toByte(glass ? .06 + .22*x : .8*(.7*x + .3*luminance)));
      const position = primitive.getAttribute("POSITION");
      const index = primitive.getIndices().getArray();
      const min = position.getMin([]), max = position.getMax([]);
      if (matrix.some((v, i) => Math.abs(v - (i % 5 === 0 ? 1 : 0)) > 1e-6))
        throw new Error("Expected campus-space geometry at " + node.getName());
      const halfX = (max[0] - min[0])/2, halfZ = (max[2] - min[2])/2;
      const midX = min[0] + halfX, midZ = min[2] + halfZ;
      const range = dx*midX + dz*midZ - plane, radius = Math.abs(dx)*halfX + Math.abs(dz)*halfZ;
      if (range + radius < near || range - radius > far || max[1] < 0 || min[1] > height ||
          Math.abs(-dz*midX + dx*midZ - centre) > width/2 + Math.abs(dz)*halfX + Math.abs(dx)*halfZ) continue;
      const point = [];
      const screen = new Float32Array(position.getCount() * 3);
      for (let i = 0; i < position.getCount(); i++) {
        const [x, y, z] = position.getElement(i, point);
        screen[3*i] = (width/2 - centre - dz*x + dx*z) * pixelsPerMetre - .5;
        screen[3*i+1] = (height - y) * pixelsPerMetre - .5;
        screen[3*i+2] = dx*x + dz*z - plane;
      }
      for (let j = 0; j < index.length; j += 3) {
        const a = index[j]*3, b = index[j+1]*3, c = index[j+2]*3;
        const x0 = screen[a], x1 = screen[b], x2 = screen[c];
        const y0 = screen[a+1], y1 = screen[b+1], y2 = screen[c+1];
        const lx = Math.max(0, Math.ceil(Math.min(x0,x1,x2))), rx = Math.min(W-1, Math.floor(Math.max(x0,x1,x2)));
        const ty = Math.max(0, Math.ceil(Math.min(y0,y1,y2))), by = Math.min(H-1, Math.floor(Math.max(y0,y1,y2)));
        if (lx > rx || ty > by) continue;
        const area = (x1-x0)*(y2-y0)-(x2-x0)*(y1-y0);
        if (Math.abs(area) < 1e-5) continue;
        for (let y = ty; y <= by; y++) for (let x = lx; x <= rx; x++) {
          const u = ((x-x0)*(y2-y0)-(x2-x0)*(y-y0))/area;
          const v = ((x1-x0)*(y-y0)-(x-x0)*(y1-y0))/area;
          if (u < 0 || v < 0 || u+v > 1.000001) continue;
          const d = screen[a+2] * (1-u-v) + screen[b+2]*u + screen[c+2]*v;
          const pixel = x + W*y;
          if (d < near || d > depth[pixel]) continue;
          depth[pixel] = d;
          rgba[4*pixel] = red;
          rgba[4*pixel+1] = green;
          rgba[4*pixel+2] = blue;
          rgba[4*pixel+3] = Math.round(255*Math.min(1, (far-d)/14));
        }
      }
    }
  }
  shadeElevation(rgba, depth, W, H, dx, dz);
  const coverage = depth.reduce((n,z) => n + (z < far),0)/depth.length;
  if (coverage < .012) throw new Error("Empty projection for " + code);
  console.log(code, (coverage*100).toFixed(1) + "%");
  return { rgba, width: W, height: H };
}

// Images and metadata are regenerated only when the registered facade layout,
// source mesh or generator changes. A regular build checks without modifying them.
export async function prepareStreetReflections({ rebuild = false } = {}) {
  const sources = JSON.parse(await readFile(recordPath, "utf8"));
  const record = sources.streetReflections;
  const input = await readFile("web/public/models/campus.glb");
  const inputSha256 = sha(input);
  const layoutSha256 = sha(JSON.stringify([STREET_VIEWS, STREET_GRID, DAYLIGHT_DIRECTION.toArray()]));
  const generatorSha256 = sha(await readFile(new URL(import.meta.url)));
  if (record?.inputSha256 === inputSha256 && record.layoutSha256 === layoutSha256
      && record.generatorSha256 === generatorSha256 && record.path === STREET_MAP) {
    const current = await readFile(mapPath).catch(error => {
      if (error.code !== "ENOENT") throw error;
    });
    if (current?.length === record.bytes && sha(current) === record.sha256) return;
  }
  if (!rebuild) throw new Error("Stale street reflections. Regenerate the model gallery.");
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
    "draco3d.decoder": await draco.createDecoderModule(),
  });
  const campus = await io.readBinary(input);
  const tiles = [];
  for (const [i, front] of STREET_VIEWS.entries()) {
    const { x, y, size } = streetTile(i);
    const { rgba, width, height } = elevation(campus, front, size);
    const input = await sharp(rgba, {raw: {width, height, channels: 4}})
      .resize(tileWidth * size, tileHeight * size).blur(.65).png().toBuffer();
    tiles.push({input, left: x * tileWidth, top: y * tileHeight});
  }
  const bytes = await sharp({create:{width: columns*tileWidth, height: rows*tileHeight, channels:4, background:"#00000000"}})
    .composite(tiles).webp({quality:76, alphaQuality:60}).toBuffer();
  sources.streetReflections = {
    path: STREET_MAP, source: "/models/campus.glb", inputSha256, layoutSha256, generatorSha256,
    dimensions: [columns * tileWidth, rows * tileHeight], bytes: bytes.length, sha256: sha(bytes),
    views: STREET_VIEWS.length, buildings: new Set(STREET_VIEWS.map(([code]) => code)).size,
    scope: "Campus elevations with model-based sun direction and estimated recess shading and street depths."
  };
  await writeFile(mapPath, bytes);
  await writeFile(recordPath, JSON.stringify(sources, null, 2) + "\n");
}
