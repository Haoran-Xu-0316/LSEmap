import * as THREE from "three";

import { throwIfAborted } from "./abort-utils.js";
import { decodeDistrict } from "./district-data.js";
import { fetchEnvironmentPack, warmNavigationShaders, DAYLIGHT_DIRECTION, DISTANT_GROUND_GLSL, OUTDOOR_ATMOSPHERE } from "./outdoor-environment.js";

export const DISTRICT_URL = "/environment/london-district.json";
const districtPack = import.meta.env?.PROD ? __PACKED_DISTRICT__ : null;
const WALLS = [0xc6c3bc, 0xc5ccca, 0xc5b9aa].map(value => new THREE.Color(value));
const ROOFS = [0x9ba4aa, 0xa5aca8, 0xa29e94].map(value => new THREE.Color(value));
const ROAD = new THREE.Color(0xb7b7b0);
const BAY_SPACING = [3.1, 3.6, 2.85];

// Only plain surrounding blocks receive inferred window bays. Keep the
// mixed stone batch distinct so its park bounds apply at both resolutions.
export function contextFrontageRole(name) {
  if (name === 'WEB_Context muted stone' || name === 'Park walls') return 'Park walls';
  if (name === 'WEB_CONTEXT199_wall_silver' || name === 'WEB_CONTEXT199_wall_brown_brick' ||
      name === 'Context walls') return 'Context walls';
  return null;
}

const streetWallGLSL = `
// Estimated stone trim and recessed glazing, all on the existing walls.
// Integrate the thin shelf and shadow separately as their widths shrink.
vec3 streetWall(vec2 footprint, vec2 wall, vec3 districtColour, float height) {
  vec2 aa = max(.65 * footprint, vec2(.004));
  float down = wall.y - 1.0;
  float coping = 1.0 - smoothstep(.063 - aa.y, .063 + aa.y, down);
  float shadow = 1.0 - smoothstep(.108 - aa.y, .108 + aa.y, down) - coping;
  float foot = 1.0 - smoothstep(0.0, 3.0, height);
  vec3 stone = districtColour * (1.0 - .14 * foot + .10 * coping - .19 * shadow);

  vec2 bay = fract(wall) - .5;
  // Cooler office fronts have wider panes than the warm masonry blocks.
  float office = smoothstep(-.012, .014, districtColour.b - districtColour.r);
  float width = mix(.208, .318, office);
  vec2 aperture = smoothstep(-aa, aa, vec2(width, .30) - abs(bay));
  vec2 pane = smoothstep(-aa, aa, vec2(width - .025, .265) - abs(bay - vec2(.008, .013)));
  // Keep variation fixed to the bay as the camera moves. Filter the
  // window rails and stone sill away before they become subpixel lines.
  float fine = 1. - smoothstep(.028, .125, max(footprint.x, footprint.y));
  float shade = fract(dot(floor(wall), vec2(.437, .659)) + districtColour.r * 4.);
  vec3 reflection = mix(stone, vec3(dot(stone, vec3(.32, .50, .18))), .8);
  vec3 glass = reflection * vec3(.34, .45, .56) * (.81 + .42 * shade - .53 * bay.y);
  glass += vec3(.1, .082, .048) * smoothstep(.83, .98, shade);
  vec2 rails = 1. - smoothstep(-aa, aa, abs(bay + vec2(.0, .077)) - vec2(.010, .014));
  glass = mix(glass, stone * .84, fine * max(rails.x, rails.y));
  vec3 inset = mix(stone * .26, glass, pane.x * pane.y);
  float sill = 1. - smoothstep(width + .024 - aa.x, width + .024 + aa.x, abs(bay.x));
  float ledge = 1. - smoothstep(.021 - aa.y, .021 + aa.y, abs(bay.y - .31));
  float under = 1. - smoothstep(.024 - aa.y, .024 + aa.y, abs(bay.y - .355));
  stone *= 1. + fine * sill * (.20 * ledge - .30 * under);
  return mix(stone, inset, aperture.x * aperture.y);
}
`;

// The archive records 8 and 5 floors. Bay spacing is illustrative and fades
// at street level. A separate corner per triangle keeps the two elevations
// at a welded corner independent, without introducing another surface.
export function prepareContextFrontage(object, material) {
  const role = contextFrontageRole(material.name);
  if (!role) return;
  const geometry = object.geometry.index ? object.geometry.toNonIndexed() : object.geometry;
  const positions = geometry.getAttribute('position');
  const uv = new THREE.BufferAttribute(new Uint8Array(positions.count * 2), 2);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  for (let i = 0; i < positions.count; i += 3) {
    a.fromBufferAttribute(positions, i);
    b.fromBufferAttribute(positions, i + 1);
    c.fromBufferAttribute(positions, i + 2);
    const base = Math.min(a.y, b.y, c.y);
    const top = Math.max(a.y, b.y, c.y);
    const floors = Math.round((top - base) / 3.4);
    if (Math.abs(base) > .03 || ![5, 8].includes(floors) || Math.abs(top - floors * 3.4) > .03) continue;
    // Park edges in viewer coordinates. Skip the campus, the lower pavilion,
    // parapets, horizontal faces and the unregistered street beyond the park.
    if (role === 'Park walls') {
      const x = (Math.max(a.x,b.x,c.x) + Math.min(a.x,b.x,c.x)) / 2;
      const z = (Math.max(a.z,b.z,c.z) + Math.min(a.z,b.z,c.z)) / 2;
      if (z > -88 || z < -306 || x < -150 || x > 188) continue;
    }
    const dx = Math.max(a.x, b.x, c.x) - Math.min(a.x, b.x, c.x);
    const dz = Math.max(a.z, b.z, c.z) - Math.min(a.z, b.z, c.z);
    const length = Math.hypot(dx, dz);
    if (length < 8) continue;
    const bays = Math.round(length / (floors === 8 ? 3.6 : 2.85));
    const axis = dx > dz ? 'x' : 'z';
    const mid = (Math.max(a[axis], b[axis], c[axis]) + Math.min(a[axis], b[axis], c[axis])) / 2;
    for (const [j, point] of [a, b, c].entries())
      uv.setXY(i + j, point[axis] > mid ? bays : 0, point.y === top ? 1 : floors + 1);
  }
  object.geometry = geometry.setAttribute('contextFacade', uv);
  const previous = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + '-context-facade';
  material.onBeforeCompile = (shader, renderer) => {
    previous.call(material, shader, renderer);
    const varying = 'varying vec3 vContextFacade;\n';
    shader.vertexShader = varying + 'attribute vec2 contextFacade;\n' + shader.vertexShader
      .replace('#include <project_vertex>', 'vContextFacade = vec3(contextFacade, position.y);\n#include <project_vertex>');
    // Seed each bay from the untextured wall. Brick grain must not change
    // which lights are on. Composite the result after the brick finish.
    shader.fragmentShader = varying + streetWallGLSL + '\n' + shader.fragmentShader
      .replace('#include <color_fragment>', '#include <color_fragment>\nvec3 bayColour = diffuseColor.rgb;')
      .replace('#include <alphamap_fragment>', `
        vec2 bayFootprint = fwidth(vContextFacade.xy);
        if (vContextFacade.y > .5) {
          float range = length(vViewPosition);
          float weight = .69 * smoothstep(28., 70., range) * (1. - smoothstep(320., 900., range));
          weight *= 1. - smoothstep(.17, .58, max(bayFootprint.x, bayFootprint.y));
          diffuseColor.rgb = mix(diffuseColor.rgb,
            streetWall(bayFootprint, vContextFacade.xy, bayColour, vContextFacade.z), weight);
        }
        #include <alphamap_fragment>
      `);
  };
}

function unpackRings(rings) {
  return rings.map(ring => {
    const points = [];
    for (let i = 0; i < ring.length; i += 2)
      points.push(new THREE.Vector2(ring[i] * .5, ring[i + 1] * .5));
    return points;
  });
}

export async function createDistrictMesh(data, waitForIdle = async () => true) {
  const pointCount = rings => rings.reduce((count, ring) => count + ring.length / 2, 0);
  const capacity = data.buildings.reduce((count, building) => count + 5 * pointCount(building[3]), 0) +
    data.roads.reduce((count, rings) => count + pointCount(rings), 0);
  const positions = new Float32Array(capacity * 3);
  const colours = new Uint8Array(capacity * 3);
  // Two byte coordinates per vertex. Roof and road faces retain the zero
  // sentinel. Wall rows count down from one at the eaves on every side.
  const facades = new Uint8Array(capacity * 2);
  const indices = [];
  let vertices = 0, highest = 0;
  const vertex = (point, height, colour, shade = 1, bay = 0, row = 0) => {
    const offset = vertices * 3;
    positions[offset] = point.x;
    positions[offset + 1] = height;
    positions[offset + 2] = point.y;
    colours[offset] = Math.round(colour.r * shade * 255);
    colours[offset + 1] = Math.round(colour.g * shade * 255);
    colours[offset + 2] = Math.round(colour.b * shade * 255);
    facades[vertices * 2] = bay;
    facades[vertices * 2 + 1] = row;
    return vertices++;
  };
  const top = (rings, height, colour) => {
    const faces = THREE.ShapeUtils.triangulateShape(rings[0], rings.slice(1));
    const points = rings.flat();
    const start = vertices;
    for (const point of points) vertex(point, height, colour);
    for (const [a, b, c] of faces) {
      const first = points[a], second = points[b], third = points[c];
      const area = (second.x - first.x) * (third.y - first.y) -
        (second.y - first.y) * (third.x - first.x);
      if (area > 0) indices.push(start + a, start + c, start + b);
      else if (area < 0) indices.push(start + a, start + b, start + c);
    }
  };

  let frameStart = performance.now();
  for (const [id, quarters, basis, footprint] of data.buildings) {
    if (performance.now() - frameStart >= 6) {
      if (!await waitForIdle()) return null;
      frameStart = performance.now();
    }
    const height = quarters * .25, rings = unpackRings(footprint);
    highest = Math.max(highest, height);
    const palette = Number(id.slice(1)) % WALLS.length;
    // The district packer uses 3.25 m per mapped storey. Other heights
    // receive an estimated rhythm, never a change to the actual roof line.
    const floors = Math.max(1, Math.round(height / (basis === 1 ? 3.25 : 3.5)));
    top(rings, height, ROOFS[palette]);
    rings.forEach((ring, index) => {
      if (THREE.ShapeUtils.isClockWise(ring) !== (index > 0)) ring.reverse();
      for (let side = 0; side < ring.length; side++) {
        const a = ring[side], b = ring[(side + 1) % ring.length];
        const dx = b.x - a.x, dz = b.y - a.y;
        const length = Math.hypot(dx, dz);
        if (length === 0) continue;
        const sun = (dz * DAYLIGHT_DIRECTION.x - dx * DAYLIGHT_DIRECTION.z) / length;
        const shade = .86 + .14 * Math.max(0, sun);
        // Fit complete bays to each edge. Narrow returns remain solid.
        const bays = length < 2.5 ? 0 : Math.min(255, Math.round(length / BAY_SPACING[palette]));
        const first = vertex(a, 0, WALLS[palette], shade, 0, floors + 1);
        vertex(a, height, WALLS[palette], shade, 0, 1);
        vertex(b, 0, WALLS[palette], shade, bays, floors + 1);
        vertex(b, height, WALLS[palette], shade, bays, 1);
        indices.push(first, first + 1, first + 2, first + 2, first + 1, first + 3);
      }
    });
  }
  for (const rings of data.roads) {
    if (performance.now() - frameStart >= 6) {
      if (!await waitForIdle()) return null;
      frameStart = performance.now();
    }
    top(unpackRings(rings), .015, ROAD);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions.subarray(0, vertices * 3), 3));
  geometry.setAttribute("color", new THREE.BufferAttribute(colours.subarray(0, vertices * 3), 3, true));
  geometry.setAttribute("facade", new THREE.BufferAttribute(facades.subarray(0, vertices * 2), 2));
  geometry.setIndex(indices);
  const [west, north, east, south] = data.bounds;
  geometry.boundingBox = new THREE.Box3(new THREE.Vector3(west, 0, north),
    new THREE.Vector3(east, highest, south));
  geometry.boundingSphere = geometry.boundingBox.getBoundingSphere(new THREE.Sphere());
  const material = new THREE.ShaderMaterial({
    vertexColors: true,
    uniforms: {
      edge: { value: new THREE.Vector4(...data.bounds) },
      reveal: { value: 1 },
      horizon: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.horizon) },
      ground: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.ground) },
      zenith: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.zenith) },
    },
    vertexShader: `
      attribute vec2 facade;
      varying vec2 wall;
      varying vec3 districtPosition, districtColour;
      #include <common>
      #include <logdepthbuf_pars_vertex>
      void main() {
        districtPosition = position;
        districtColour = color;
        wall = facade;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: `
      varying vec2 wall;
      varying vec3 districtPosition, districtColour;
      uniform vec4 edge;
      uniform float reveal;
      uniform vec3 horizon, ground, zenith;
      #include <logdepthbuf_pars_fragment>
      ${DISTANT_GROUND_GLSL}
      ${streetWallGLSL}
      void main() {
        #include <logdepthbuf_fragment>
        vec3 look = districtPosition - cameraPosition;
        vec3 ray = normalize(look);
        vec3 surroundings = mix(distantGround(ray.y, horizon, ground),
                                zenith, smoothstep(.02, .66, ray.y));
        vec2 border = min(districtPosition.xz - edge.xy, edge.zw - districtPosition.xz);
        float horizonFade = smoothstep(0.0, 192.0, min(border.x, border.y));
        float range = length(look);
        float distanceFade = mix(.84, .39, smoothstep(120.0, 1560.0, range));
        vec3 colour = districtColour;
        // Measure continuous coordinates before folding them into rows.
        vec2 footprint = fwidth(wall);
        if (wall.y > .5 && range < 220.0) {
          float visibility = (1.0 - smoothstep(85.0, 220.0, range)) *
                             (1.0 - smoothstep(.085, .26, max(footprint.x, footprint.y)));
          colour = mix(colour, streetWall(footprint, wall, districtColour, districtPosition.y), visibility * horizonFade);
        }
        gl_FragColor = vec4(mix(surroundings, colour, horizonFade * distanceFade * reveal), 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = "Outer London streets and buildings";
  return mesh;
}

export async function fetchDistrict(signal, pack = districtPack, request = fetch) {
  const bytes = await fetchEnvironmentPack(pack, signal, request);
  throwIfAborted(signal);
  if (bytes) return decodeDistrict(bytes);
  const response = await request(DISTRICT_URL, {signal, priority:"low"});
  if (!response.ok) throw new Error("London district asset unavailable");
  return response.json();
}

export async function loadDistrictContext(viewer) {
  const signal = viewer.loadController.signal;
  try {
    const data = await fetchDistrict(signal);
    if (!await viewer.waitForBackgroundFrame()) return;
    const district = await createDistrictMesh(data, () => viewer.waitForBackgroundFrame());
    if (!district) return;
    // Compile the skyline before attaching it. Otherwise the first visible
    // frame synchronously waits for the driver to link its facade shader.
    if (!signal.aborted) await warmNavigationShaders(viewer, district);
    if (signal.aborted || !await viewer.waitForBackgroundFrame()) {
      district.geometry.dispose();
      district.material.dispose();
      return;
    }
    district.visible = viewer.ready && viewer.contextVisible && viewer.mode !== "interior";
    viewer.districtContext = district;
    viewer.scene.add(district);
    viewer.canvas.dataset.districtReady = "true";
    // The campus will show an early district in its first frame. If the data
    // arrived late, blend from the existing haze without transparent faces.
    if (!district.visible) return;
    if (viewer.canvas.dataset.campusQuality === "navigation" && !viewer.activeCode &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      viewer.districtArrival = performance.now();
    }
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
  } catch {
    if (!viewer.disposed) viewer.canvas.dataset.districtReady = "fallback";
  }
}
