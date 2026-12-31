// Opaque summer foliage. Keep the existing leaf groups and their topology.
// Crown offsets are visual estimates, not surveyed dimensions.
const detailedFoliage = new WeakSet();
const shapedCrowns = new WeakSet();
const VERSION = 'lse-foliage-v3';

// The planter export splits an opaque leaf mound into flat faces. Average
// the normals of coincident corners without welding UVs or adding vertices.
function softenPlanter(geometry) {
  const points = geometry.getAttribute('position');
  const normals = geometry.getAttribute('normal');
  if (!normals) return;
  const byPoint = new Map();
  const corners = [];
  for (let i = 0; i < points.count; i++) {
    const key = points.getX(i) + ',' + points.getY(i) + ',' + points.getZ(i);
    if (!byPoint.has(key)) byPoint.set(key, [0, 0, 0]);
    const sum = byPoint.get(key);
    sum[0] += normals.getX(i);
    sum[1] += normals.getY(i);
    sum[2] += normals.getZ(i);
    corners.push(sum);
  }
  for (let i = 0; i < points.count; i++) {
    const [x, y, z] = corners[i];
    const length = Math.hypot(x, y, z);
    if (length > 1e-5) normals.setXYZ(i, x / length, y / length, z / length);
  }
  normals.needsUpdate = true;
}

export function prepareCrownGeometry({geometry, material}) {
  if (Array.isArray(material) || shapedCrowns.has(geometry)) return;
  const planter = isPlanterFoliage(material.name);
  if (!(planter || /_LIF_opaque_foliage_[0-3]$/.test(material.name)) || !isFoliageMaterial(material)) return;
  shapedCrowns.add(geometry);
  if (planter) return softenPlanter(geometry);

  // The four landscape batches also contain low planting. Keep it fixed.
  // Equal positions get identical offsets across seams and in the shadow pass.
  const points = geometry.getAttribute('position');
  for (let i = 0; i < points.count; i++) {
    const x = points.getX(i), y = points.getY(i), z = points.getZ(i);
    if (y <= 2.4) continue;
    const weight = Math.min(1, (y - 2.4) / 4);
    const a = Math.sin(z * 1.67 + .71 * y + x * .35);
    const b = Math.sin(x * 1.44 - .67 * y + z * .49);
    const c = Math.sin(y * 1.78 + x * .34 - z * .61);
    points.setXYZ(i,
      x + weight * (.235 * a + .095 * b),
      y + weight * (.26 * b + .13 * c),
      z + weight * (.24 * c + .085 * a));
  }
  points.needsUpdate = true;
  if (!geometry.getAttribute('normal')) geometry.computeVertexNormals();
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
}

export function isPlaneBark(name) {
  return /(?:^|_)Plane_bark_warm_grey(?:\.\d+)?$/i.test(name);
}

export function isPlanterFoliage(name) {
  return /_(?:MAR349_leaves(?:_deep|_lime|_burgundy)?|CKK350_leaves_(?:laurel|moss|warm)|CBG348_leaf_(?:olive|sage))$/.test(name);
}

export function isFoliageMaterial(material) {
  if (!material || !(material.isMeshStandardMaterial || material.isMeshPhysicalMaterial)) return false;
  const explicit = isPlanterFoliage(material.name) || material.userData?.webSurfaceRole === 'foliage' ||
    /(?:^|[_\s])foliage(?:[_\s.]|$)/i.test(material.name);
  return explicit && !material.transparent && material.opacity === 1 &&
    !(material.transmission > 0) && !material.map;
}

const foliageFunctions = `
varying vec3 vFoliagePosition;
float foliageHash(vec3 p) {
  p = fract(p * .1031);
  p += dot(p, p.yzx + 33.33);
  return fract((p.x + p.y) * p.z);
}
float foliageNoise(vec3 p) {
  vec3 c = floor(p), f = fract(p);
  // Continuous first and second derivatives avoid hard cell-edge highlights.
  f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(mix(mix(foliageHash(c), foliageHash(c + vec3(1,0,0)), f.x),
                 mix(foliageHash(c + vec3(0,1,0)), foliageHash(c + vec3(1,1,0)), f.x), f.y),
             mix(mix(foliageHash(c + vec3(0,0,1)), foliageHash(c + vec3(1,0,1)), f.x),
                 mix(foliageHash(c + vec3(0,1,1)), foliageHash(c + vec3(1,1,1)), f.x), f.y), f.z);
}
float filteredFoliage(vec3 p, float visibility) {
  return mix(.5, foliageNoise(p), visibility);
}
`;

export function applyFoliageDetail(material) {
  if (!isFoliageMaterial(material) || detailedFoliage.has(material)) return false;
  detailedFoliage.add(material);
  const previousCompile = material.onBeforeCompile;
  const previousKey = material.customProgramCacheKey();
  const planter = isPlanterFoliage(material.name);
  const key = planter ? VERSION + '-planter' : VERSION;
  material.customProgramCacheKey = () => `${previousKey}|${key}`;
  material.onBeforeCompile = function (shader, renderer) {
    previousCompile.call(this, shader, renderer);
    shader.vertexShader = 'varying vec3 vFoliagePosition;\n' + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace('#include <project_vertex>', `
      vFoliagePosition = (modelMatrix * vec4(transformed, 1.0)).xyz;
      ${planter ? 'vFoliagePosition *= 9.0;' : ''}
      #include <project_vertex>
    `);
    shader.fragmentShader = foliageFunctions + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader.replace('#include <roughnessmap_fragment>', `
      // Metre-scaled volume coordinates remain fixed during camera movement.
      // Each octave fades before a pixel spans a substantial fraction of its cell.
      vec3 foliageClusterPoint = vFoliagePosition * vec3(3.7, 4.8, 3.7);
      vec3 foliageLeafPoint = vFoliagePosition * vec3(11.0, 15.0, 11.0) + vec3(17.1, 3.7, 9.2);
      float foliageClusterVisibility = 1.0 - smoothstep(.18, .70, length(fwidth(foliageClusterPoint)));
      float foliageLeafVisibility = 1.0 - smoothstep(.14, .60, length(fwidth(foliageLeafPoint)));
      float foliageCluster = filteredFoliage(foliageClusterPoint, foliageClusterVisibility);
      float foliageLeaf = filteredFoliage(foliageLeafPoint, foliageLeafVisibility);
      // Broad bough shadows remain readable between the canopy and the path.
      // Filter smaller leaf groups independently instead of punching holes.
      vec3 boughPoint = vFoliagePosition * vec3(1.22, 1.78, 1.22);
      float boughVisibility = 1.0 - smoothstep(.22, .86, length(fwidth(boughPoint)));
      float bough = filteredFoliage(boughPoint, boughVisibility);
      float pocket = smoothstep(.24, .76, bough * .64 + foliageCluster * .36);
      float leafPatch = smoothstep(.28, .72, foliageCluster * .74 + foliageLeaf * .26);
      float litTip = smoothstep(.54, .79, foliageLeaf * .58 + foliageCluster * .42);
      ${planter ? `
      // The same planted beds sit at pavement and roof level.
      float scatter = .59 + .39 * pocket + .32 * leafPatch + .22 * (foliageLeaf - .5);
      diffuseColor.rgb *= vec3(.77,.85,.94) * scatter + vec3(.33,.29,.18) * litTip;
      ` : `
      // Cooler undersides and warmer tips share the same filtered volumes.
      float exposure = smoothstep(3.2, 15.0, vFoliagePosition.y + 4.0 * (bough - .5));
      vec3 leafLight = mix(vec3(.82,.96,1.06), vec3(1.26,1.18,.91), exposure);
      float foliageTone = .51 + .58 * pocket + .44 * leafPatch + .48 * (foliageLeaf - .5);
      diffuseColor.rgb *= leafLight * foliageTone + vec3(.96,.84,.40) * litTip;
      `}
      float foliageHeight = (bough - .5) * .18 + (leafPatch - .5) * .046 + (foliageLeaf - .5) * .018;
      ${planter ? 'foliageHeight /= 4.5;' : ''}
      #include <roughnessmap_fragment>
    `);
    shader.fragmentShader = shader.fragmentShader.replace('#include <lights_fragment_begin>', `
      // Surface-gradient relief changes lighting only. Clamp its slope so a
      // grazing crown does not acquire sharp, unstable specular pinpoints.
      vec3 foliageDx = dFdx(-vViewPosition), foliageDy = dFdy(-vViewPosition);
      vec3 foliageR1 = cross(foliageDy, normal), foliageR2 = cross(normal, foliageDx);
      float foliageDet = dot(foliageDx, foliageR1);
      vec3 foliageGradient = (dFdx(foliageHeight) * foliageR1 + dFdy(foliageHeight) * foliageR2) /
        max(abs(foliageDet), 1e-9);
      foliageGradient *= min(1.0, .53 / max(length(foliageGradient), 1e-5));
      normal = normalize(normal - sign(foliageDet) * foliageGradient);
      #include <lights_fragment_begin>
    `);
  };
  material.needsUpdate = true;
  return true;
}
