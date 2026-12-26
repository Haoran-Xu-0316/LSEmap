import * as THREE from "three";
import { PROJECT_SKY } from "./outdoor-environment.js";

// Project each street in campus metres. Bearing runs from +X towards +Z.
// Each row gives the receiving facade, bearing, outward plane coordinate,
// centre along the street and distance to the approximate opposite elevation.
// Use different projections across the same street to avoid self-reflection.
export const STREET_FRONTS = [
  ["OLD",  27,  33,  68, 12], // Houghton Street towards Centre Building
  ["CBG", 207, -45, -54, 12],
  ["STC", 111,  25, -13, 11], // Clare Market
  ["COW", 103,   8, -11,  6],
  ["CKK",  67, -98,  71, 19], // Sardinia Street
  ["SAR", 247,  79, -55, 19],
  ["SAW", 247,  50, -48, 10],
  ["MAR", 248,  68,   8, 19], // Lincoln's Inn Fields
  ["LRB", 130, -28, -43, 30], // John Watkins Plaza
  ["61A", 158,  93, -60, 33], // Kingsway
  ["COL", 175,   5,-112, 13],
  ["CON", 352, -23, 113, 13],
  ["FAW", 303, -14.6, 126, 13],
  ["PAN", 303, -12.6,  86, 17],
  ["PEL", 350,  96.7, 117, 21],
  ["SAL", 246,  62.1, 160, 37], // Park-facing windows and trees
  // Low or narrow street fronts use half-width, half-height projections.
  ["CLM",  98, 136.1,-138, 34],
  ["GIV",  39, -13.4,  -1, 11],
  ["KGS",  40, -13.2,  10, 12],
  ["KSW", 156,  94.4, -19, 26],
  ["LAK", 220,   2.5,  12, 26],
  ["LCH", 296,  10.2, -30, 11],
  ["5LF",  70,-264.9,  12, 24],
  ["49L", 154,  23.4,  75, 10], // Along Sardinia Street
  ["50L", 153,  22.2,  65, 10],
  ["51L", 337, -36.6, -68, 10],
  ["OCS", 106, -27.0,  52, 26],
  ["PAR", 284, -13.9, -35,  6],
  ["PEA",  67,    .8,  70, 12],
  ["POR", 200,  42.4,   8, 15],
  ["SHF", 198,  42.3,  -2, 13],
];

// Secondary street elevations, measured on the glazing in campus.glb.
// Each gets a compact projection of the first 24 m above the street.
export const SIDE_FRONTS = [
  ["OLD", 297, -37.0,   11, 13], // Clare Market, facing St Clement's
  ["CBG", 300,   3.4,   69, 13], // Library
  ["STC", 285, -14.1,    9,  7], // Cowdray House
  ["COW", 219,   2.4,    1, 11], // George IV and Kings Chambers
  ["MAR", 113, -24.0,   18, 13], // Portsmouth Street, George IV
  ["GIV", 295,  10.3,  -18, 11],
  ["KGS", 110,  11.5,   25,  6],
  ["SAR",  67, -59.5,   53,  5],
  ["SAW", 341, -39.8,  -45, 23],
  ["51L",  68, -58.7,   43,  5],
  ["POR", 296,   9.9,  -40, 11],
  ["SHF", 107,   9.7,   40,  6],
  ["PAR", 196,  43.0,  -21, 11],
  ["LRB", 246,   7.6,   59, 15],
  ["PAN", 172, -46.6,  -81, 11],
  ["CON", 259, -93.4,  -34,  7],
  ["CKK", 157,  94.4,  115, 31],
  ["61A", 113, 134.7, -10.5, 54], // Aldwych, across the wide carriageway
  ["COL",  91, 126.7, -17.0, 31],
  ["FAW", 261, -89.9,  72.8, 18],
  ["LAK", 309,  15.5,   7.5, 16],
  ["PEL", 126,  27.2,-156.0,  7],
  ["SAL",  66, -23.9,-159.9, 15],
  ["49L", 252,  77.0, -28.6, 24], // North sashes towards the park trees
  ["OCS", 154,  23.4,  59.2, 10], // Shopfront towards 51L and SAW
];

// Additional elevations where two directions miss an exposed glazed return.
// Positions use the pane centres in campus.glb. Depth approximates the nearest
// opposing wall or tree canopy. Unoccupied pixels retain the sky reflection.
export const RETURN_FRONTS = [
  ["CKK", 338, -50.5,-113.2, 28], // Lincoln’s Inn Fields entrance
  ["CBG", 120,  76.6, -59.4,  6],
  ["CON",  80, 125.3,  43.7, 29],
  ["COW", 307,  15.0,  22.8, 12],
  ["LRB", 307,  81.2,  61.0, 11],
  ["MAR",  68, -23.1, -25.9, 19],
  ["OLD", 117,  88.4, -18.1,  9],
  ["PAN", 350,  65.1,  89.2, 19],
  ["SAW",  46, -48.6,  30.3, 20],
  ["STC", 221,   1.1, -19.7, 14],
  ["51L", 246,  80.1, -41.4,  5], // Nearest tree canopy, beyond it CKK
  ["FAW",  81, 103.9, -68.9, 17.5],
  ["PAR",  97,  20.1,  36.6, 13], // Old Building side
  ["PEL", 170, -82.6,-119.2, 19.6],
  ["POR", 248,  37.9, -21.9, 16], // Portsmouth Street towards the shop
  ["SAL", 156,-135.1,  43.0, 46],
];

export const STREET_VIEWS = [...STREET_FRONTS, ...SIDE_FRONTS, ...RETURN_FRONTS];

export const STREET_GRID = {
  columns: 4, rows: 7.5, compactRow: 4, width: 96, height: 48,
  tileWidth: 320, tileHeight: 160,
};

// Position and size in full tiles. The offline bake and the shader must
// agree on the packing, including seven half-height rows for the smaller facades.
export function streetTile(index) {
  const { columns, rows, compactRow } = STREET_GRID;
  const compact = index >= columns * compactRow;
  const size = compact ? .5 : 1;
  const offset = compact ? index - columns * compactRow : index;
  const across = columns / size;
  const x = (offset % across) * size;
  const y = (compact ? compactRow : 0) + Math.floor(offset / across) * size;
  if (y + size > rows) throw new RangeError("Street reflection atlas is full");
  return { x, y, size };
}

export const STREET_MAP = "/environment/street-reflections.webp";

export function createStreetReflections(skyUniforms) {
  // The surround owns the texture. All street windows share its uniforms, also
  // when the photograph arrives after the first frame or a building selection.
  const skyReady = { value: 0 };
  const streetSky = skyUniforms?.sky ?? { value: null };
  const streetSkyRotation = skyUniforms?.rotation ?? { value: new THREE.Matrix3() };
  const streetMap = { value: null }, streetReady = { value: 0 };
  const fronts = new Map();
  for (const [i, [code, bearing, plane, centre, distance]] of STREET_VIEWS.entries()) {
    const angle = THREE.MathUtils.degToRad(bearing);
    const tile = streetTile(i);
    const projection = { value: new THREE.Vector4(Math.cos(angle), Math.sin(angle), plane, distance) };
    const region = { value: new THREE.Vector4(tile.x, tile.y, centre, tile.size) };
    // Reuse the primary projection on single-front buildings. All orientations
    // use one filtered street sample, including the folded Marshall entrance.
    const primary = fronts.get(code);
    if (primary && primary.sidePlane !== primary.streetPlane) {
      primary.returnPlane = projection;
      primary.returnTile = region;
    } else if (primary) {
      primary.sidePlane = projection;
      primary.sideTile = region;
    } else {
      fronts.set(code, { code, streetMap, streetReady, streetSky, streetSkyRotation, skyReady,
        streetPlane: projection, streetTile: region,
        sidePlane: projection, sideTile: region, returnPlane: projection, returnTile: region });
    }
  }
  return { fronts, streetMap, streetReady, skyReady };
}

// Load a single optional image after the first frame. Keep daylight reflections
// if the device is offline, even when the image decode finishes after disposal.
export async function loadStreetReflections(viewer) {
  const { streetMap, streetReady } = viewer.streetReflections;
  const { signal } = viewer.loadController;
  if (viewer.disposed || signal.aborted) return false;
  let bitmap, texture;
  try {
    // The optional asset keeps a stable public path across renderer updates.
    const response = await fetch(STREET_MAP, { signal, priority: "low", cache: "no-cache" });
    if (!response.ok) throw new Error("Street reflections unavailable");
    bitmap = await createImageBitmap(await response.blob());
    if (viewer.disposed || signal.aborted) return false;
    const { columns, rows, tileWidth, tileHeight } = STREET_GRID;
    if (bitmap.width !== columns * tileWidth || bitmap.height !== rows * tileHeight) return false;
    texture = new THREE.Texture(bitmap);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.flipY = false;
    texture.needsUpdate = true;
    if (viewer.renderer?.initTexture) {
      if (!await viewer.waitForBackgroundFrame()) return false;
      viewer.renderer.initTexture(texture);
    }
    streetMap.value = texture;
    bitmap = null;
    streetReady.value = 1;
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
    return true;
  } catch {
    return false;
  } finally {
    if (bitmap) texture?.dispose();
    bitmap?.close();
    if (!viewer.disposed) viewer.canvas.dataset.streetReflections = streetReady.value ? "ready" : "fallback";
  }
}

export function disposeStreetReflections({ streetMap, streetReady }) {
  const texture = streetMap.value;
  streetReady.value = 0;
  streetMap.value = null;
  texture?.dispose();
  texture?.image.close();
}

// The two wings turn about 44 degrees away from the main Lincoln’s Inn Fields
// elevation. Trace the return across the notch before projecting onto the park.
// Plane normals, apex and extents come from the north door and transom meshes.
const marshallEntrance = /* glsl */ `
  vec2 fromApex = point.xz - vec2(-18.77, -61.05);
  vec2 east = vec2(-.904, -.427);
  vec2 west = vec2(.392, -.920);
  bool eastLeaf = dot(worldNormal.xz, east) > .985;
  vec2 opposite = eastLeaf ? west : east;
  vec2 face = eastLeaf ? east : west;
  if (point.y < 6.15 && length(fromApex) < 7.96 &&
      abs(dot(fromApex, face)) < .30 && dot(worldNormal.xz, face) > .985) {
    // On a second reflection only a fraction of the park remains visible.
    // Rays leaving the opening directly retain the full first reflection.
    float closing = -dot(ray.xz, opposite);
    float distanceToPane = dot(fromApex, opposite) / max(.001, closing);
    vec3 contact = point + distanceToPane * ray;
    float along = length(contact.xz - vec2(-18.77, -61.05));
    if (closing > .001 && distanceToPane > .01 && along < 7.55 &&
        contact.y > .18 && contact.y < (eastLeaf ? 6.13 : 5.52)) {
      point = contact;
      ray = reflect(ray, vec3(opposite.x, 0., opposite.y));
      strength = .38;
    }
    plane = streetPlane;
    tile = streetTile;
    alignment = 1.;
    setback = 4.5;
  }
`;

// Intersect the reflected view ray with the opposing elevation in campus
// coordinates. A plane is a local approximation, so fade back to the sky
// at corners, near the tile edge, above the skyline and in the distance.
const streetGLSL = /* glsl */ `
  ${PROJECT_SKY}
  uniform sampler2D streetSky;
  uniform mat3 streetSkyRotation;
  uniform float skyReady;
  uniform sampler2D streetMap;
  uniform float streetReady;
  uniform vec4 streetPlane;
  uniform vec4 streetTile;
  uniform vec4 sidePlane;
  uniform vec4 sideTile;
  uniform vec4 returnPlane;
  uniform vec4 returnTile;

  vec3 reflectStreet(vec3 light, vec3 eye, vec3 normal, float facing, float alpha, vec3 sky) {
    if (streetReady < .5) return light;
    vec3 toEye = eye * mat3(viewMatrix);
    vec3 point = cameraPosition - toEye;
    vec3 worldNormal = normal * mat3(viewMatrix);
    vec3 ray = reflect(-normalize(toEye), worldNormal);
    // The outward pane normal selects its street independently of the camera.
    // Select the best aligned plane before sampling the shared atlas.
    bool side = dot(worldNormal.xz, sidePlane.xy) > dot(worldNormal.xz, streetPlane.xy);
    vec4 plane = side ? sidePlane : streetPlane;
    vec4 tile = side ? sideTile : streetTile;
    if (dot(worldNormal.xz, returnPlane.xy) > dot(worldNormal.xz, plane.xy)) {
      plane = returnPlane;
      tile = returnTile;
    }
    float strength = 1.;
    float setback = 0.;
    float alignment = smoothstep(.94, .99, dot(worldNormal.xz, plane.xy));
    #ifdef MARSHALL_ENTRANCE
      ${marshallEntrance}
    #endif
    vec2 axis = plane.xy;
    float ahead = dot(ray.xz, axis);
    float offset = dot(point.xz, axis) - plane.z;
    float reach = (plane.w - offset) / max(ahead, .12);
    vec3 hit = point + reach * ray;
    vec2 metres = vec2(dot(hit.xz, vec2(-axis.y, axis.x)) - tile.z, hit.y);
    vec2 span = tile.w * vec2(${STREET_GRID.width.toFixed(1)}, ${STREET_GRID.height.toFixed(1)});
    vec2 uv = vec2(.5, 1.) + metres * vec2(1., -1.) / span;
    vec2 atlas = (tile.xy + uv * tile.w) / vec2(${STREET_GRID.columns.toFixed(1)}, ${STREET_GRID.rows.toFixed(1)});
    vec2 dx = dFdx(atlas), dy = dFdy(atlas);
    // Work in texels so a mip footprint cannot reach another projection,
    // including at an oblique angle on the smaller street-front tiles.
    vec2 pixels = vec2(${STREET_GRID.tileWidth.toFixed(1)}, ${STREET_GRID.tileHeight.toFixed(1)});
    vec2 dimensions = pixels * vec2(${STREET_GRID.columns.toFixed(1)}, ${STREET_GRID.rows.toFixed(1)});
    float footprint = max(length(dx * dimensions), length(dy * dimensions));
    vec2 edge = min(uv, 1. - uv) * pixels * tile.w;
    float distanceFade = 1. - smoothstep(45., 115., length(toEye));
    float weight = smoothstep(.17, .48, ahead) * alignment
      * (1. - smoothstep(1.8, 4., abs(offset) - setback))
      * smoothstep(1., 6., min(edge.x, edge.y) - footprint)
      * (1. - smoothstep(4., 10., footprint))
      * distanceFade;
    float coverage = 0.;
    float edgeAngle = 1. - facing;
    float reflection = .20 + .23 * edgeAngle * edgeAngle;
    if (weight > 0.) {
      vec4 street = textureGrad(streetMap, atlas, dx, dy);
      // The atlas takes the place of reflected sky where another facade
      // intercepts the ray. A grazing pane returns more of that facade.
      // Retain direct highlights, transmission and the original pane alpha.
      coverage = weight * street.a;
      reflection *= strength;
      if (alpha < 1.) {
        // Compensate once for the later blend over the interior.
        light += coverage * (street.rgb * min(.85, reflection / max(.18, alpha)) - sky);
      } else {
        // Closed window proxies have no room behind them. Attenuate the
        // substrate instead of reflecting the sky through the opposite wall.
        vec3 substrate = max(light - sky, vec3(0.)) * .64;
        light = mix(light, substrate + street.rgb * (reflection + .08), coverage);
      }
    }
    // PMREM preserves the solar highlight but blurs the cloud shapes. Return
    // the missing high-frequency daylight only on unobstructed, upward rays.
    // Explicitly filtered mips keep the panorama seam and distant panes stable.
    float openSky = (1. - coverage) * distanceFade * strength * smoothstep(.08, .32, ray.y);
    if (skyReady > .5 && openSky > .001) {
      vec2 direction = skyCoordinates(ray, streetSkyRotation);
      float lod = 1.55 + 2.5 * smoothstep(12., 86., length(toEye));
      vec3 daylight = textureLod(streetSky, direction, lod).rgb;
      float returnLight = min(.95, (.21 + .13 * edgeAngle) / max(.22, alpha));
      light += openSky * (daylight * returnLight - .5 * sky);
    }
    return light;
  }
`;

export function isMarshallEntranceGlass(material, front) {
  return front?.code === "MAR" &&
    /_(?:MAR177_ground_glass_panes_dielectric|MAR314_(?:door|upper|fixed)_clear_glass)$/.test(material.name);
}

// Keep per-pane colour, opacity and direct solar highlights. Alpha compositing
// attenuates the indirect specular term on clear glass, especially head-on.
export function applyGlassOptics(material, front) {
  const clear = material.transparent;
  if (!front && !clear) return;
  const dots = clear && front?.code === "PEL" && /_PEL365_(?:drum|door)_glass$/.test(material.name);
  const folded = isMarshallEntranceGlass(material, front);
  const previousCompile = material.onBeforeCompile;
  const previousKey = material.customProgramCacheKey();
  material.customProgramCacheKey = () => previousKey + "-glass8-" + (folded ? "folded" : front ? "street" : "sky") + (clear ? "-clear" : "") + (dots ? "-dots" : "");
  material.onBeforeCompile = (shader, renderer) => {
    previousCompile.call(material, shader, renderer);
    if (front) {
      Object.assign(shader.uniforms, front);
      const variant = folded ? "#define MARSHALL_ENTRANCE\n" : "";
      shader.fragmentShader = variant + streetGLSL + shader.fragmentShader;
    }
    shader.fragmentShader = shader.fragmentShader.replace("#include <opaque_fragment>", `
      float glazingFacing = clamp(abs(dot(normal, normalize(vViewPosition))), 0., 1.);
      ${clear ? `
        float glazingGrazing = pow(1. - glazingFacing, 5.);
        float recover = .55 * (1. - smoothstep(.12, .55, diffuseColor.a)) * (1. - glazingGrazing);
        outgoingLight += reflectedLight.indirectSpecular * recover;
        diffuseColor.a += (1. - diffuseColor.a) * glazingGrazing;
      ` : ""}
      ${front ? `
        outgoingLight = reflectedLight.directSpecular + reflectStreet(
          outgoingLight - reflectedLight.directSpecular, vViewPosition, normal, glazingFacing, diffuseColor.a,
          ${clear ? "reflectedLight.indirectSpecular * (1. + recover)" : "reflectedLight.indirectSpecular"});
      ` : ""}
      ${dots ? `
        // The reception model has a band of safety dots 1.30 m above the
        // sill. Project along the pane tangent and filter before subdivision
        // falls below a pixel, including the facets of the revolving drum.
        vec3 entryPos = cameraPosition - vViewPosition * mat3(viewMatrix);
        vec3 entryNormal = normal * mat3(viewMatrix);
        vec2 along = vec2(-entryNormal.z,entryNormal.x);
        vec2 local = entryPos.xz - vec2(111.937729,90.824951);
        float u = dot(local, along);
        vec2 pixel = fwidth(vec2(u,entryPos.y));
        float aa = max(.0003, .5 * length(pixel));
        vec2 offset = vec2(fract(u * 10. + .5)*.1-.05,entryPos.y-1.41);
        float ink = (1.-smoothstep(.007-aa,.007+aa,length(offset))) *
          (1.-smoothstep(.006,.018,aa)) * (1.-abs(entryNormal.y));
        outgoingLight = mix(outgoingLight,vec3(.77,.78,.75),ink);
        diffuseColor.a = mix(diffuseColor.a,1.,ink);
      ` : ""}
      #include <opaque_fragment>
    `);
  };
}
