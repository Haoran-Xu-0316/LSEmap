import * as THREE from "three";

import { DAYLIGHT_DIRECTION, DISTANT_GROUND_GLSL, OUTDOOR_ATMOSPHERE } from "./outdoor-environment.js";

export const DISTRICT_URL = "/environment/london-district.json";
const WALLS = [0xc6c3bc, 0xc5ccca, 0xc5b9aa].map(value => new THREE.Color(value));
const ROOFS = [0x9ba4aa, 0xa5aca8, 0xa29e94].map(value => new THREE.Color(value));
const ROAD = new THREE.Color(0xb7b7b0);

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
  const indices = [];
  let vertices = 0, highest = 0;
  const vertex = (point, height, colour, shade = 1) => {
    const offset = vertices * 3;
    positions[offset] = point.x;
    positions[offset + 1] = height;
    positions[offset + 2] = point.y;
    colours[offset] = Math.round(colour.r * shade * 255);
    colours[offset + 1] = Math.round(colour.g * shade * 255);
    colours[offset + 2] = Math.round(colour.b * shade * 255);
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
  for (const [id, quarters, , footprint] of data.buildings) {
    if (performance.now() - frameStart >= 6) {
      if (!await waitForIdle()) return null;
      frameStart = performance.now();
    }
    const height = quarters * .25, rings = unpackRings(footprint);
    highest = Math.max(highest, height);
    const palette = Number(id.slice(1)) % WALLS.length;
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
        const first = vertex(a, 0, WALLS[palette], shade);
        vertex(a, height, WALLS[palette], shade);
        vertex(b, 0, WALLS[palette], shade);
        vertex(b, height, WALLS[palette], shade);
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
  geometry.setIndex(indices);
  const [west, north, east, south] = data.bounds;
  geometry.boundingBox = new THREE.Box3(new THREE.Vector3(west, 0, north),
    new THREE.Vector3(east, highest, south));
  geometry.boundingSphere = geometry.boundingBox.getBoundingSphere(new THREE.Sphere());
  const material = new THREE.ShaderMaterial({
    vertexColors: true,
    uniforms: {
      edge: { value: new THREE.Vector4(...data.bounds) },
      horizon: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.horizon) },
      ground: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.ground) },
      zenith: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.zenith) },
    },
    vertexShader: `
      varying vec3 districtPosition, districtColour;
      #include <common>
      #include <logdepthbuf_pars_vertex>
      void main() {
        districtPosition = position;
        districtColour = color;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: `
      varying vec3 districtPosition, districtColour;
      uniform vec4 edge;
      uniform vec3 horizon, ground, zenith;
      #include <logdepthbuf_pars_fragment>
      ${DISTANT_GROUND_GLSL}
      void main() {
        #include <logdepthbuf_fragment>
        vec3 look = districtPosition - cameraPosition;
        vec3 ray = normalize(look);
        vec3 surroundings = mix(distantGround(ray.y, horizon, ground),
                                zenith, smoothstep(.02, .66, ray.y));
        vec2 border = min(districtPosition.xz - edge.xy, edge.zw - districtPosition.xz);
        float horizonFade = smoothstep(0.0, 192.0, min(border.x, border.y));
        float distanceFade = mix(.84, .39, smoothstep(120.0, 1560.0, length(look)));
        gl_FragColor = vec4(mix(surroundings, districtColour, horizonFade * distanceFade), 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.name = "Outer London streets and buildings";
  return mesh;
}

export async function loadDistrictContext(viewer) {
  const signal = viewer.loadController.signal;
  try {
    const response = await fetch(DISTRICT_URL, { signal, priority: "low" });
    if (!response.ok) throw new Error("London district asset unavailable");
    const data = await response.json();
    if (!await viewer.waitForBackgroundFrame()) return;
    const district = await createDistrictMesh(data, () => viewer.waitForBackgroundFrame());
    if (!district) return;
    if (signal.aborted) {
      district.geometry.dispose();
      district.material.dispose();
      return;
    }
    district.visible = viewer.contextVisible && viewer.mode !== "interior";
    viewer.districtContext = district;
    viewer.scene.add(district);
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
    viewer.canvas.dataset.districtReady = "true";
  } catch {
    if (!viewer.disposed) viewer.canvas.dataset.districtReady = "fallback";
  }
}
