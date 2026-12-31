import * as THREE from "three";
import { applyGlassOptics, isMarshallEntranceGlass } from "./street-reflections.js";
import {deviceBudget} from "./device-budget.js";
import { GROUND_FINISHES } from "./ground-textures.js";
import { applyFoliageDetail, isPlaneBark, isPlanterFoliage, prepareCrownGeometry } from "./foliage-materials.js";
import { OUTDOOR_ATMOSPHERE, DISTANT_GROUND_GLSL } from "./outdoor-environment.js";
import { prepareWireGrid } from "./wire-grid-materials.js";

// Recreate source-node surface parameters without distributing reference photographs.
// Noise is an approximation of Blender's shader, not a baked Cycles result.
const noiseGLSL = `
float surfaceHash(vec3 p) {
  p = fract(p * 0.1031);
  p += dot(p, p.yzx + 33.33);
  return fract((p.x + p.y) * p.z);
}
float surfaceNoise(vec3 p) {
  vec3 cell = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(surfaceHash(cell), surfaceHash(cell + vec3(1,0,0)), f.x),
                 mix(surfaceHash(cell + vec3(0,1,0)), surfaceHash(cell + vec3(1,1,0)), f.x), f.y),
             mix(mix(surfaceHash(cell + vec3(0,0,1)), surfaceHash(cell + vec3(1,0,1)), f.x),
                 mix(surfaceHash(cell + vec3(0,1,1)), surfaceHash(cell + vec3(1,1,1)), f.x), f.y), f.z);
}
`;

// Integrate the finite joint across each projected pixel axis. A single
// smoothstep widens a millimetre joint into a dark band at grazing angles.
const pavingJointGLSL = `
vec2 pavingFace(vec2 seamDistance, vec2 footprint, float jointWidth) {
  vec2 pixel = max(footprint, vec2(.001));
  vec2 overlap = min(vec2(jointWidth), .5 * (pixel + jointWidth) - seamDistance);
  return 1.0 - clamp(overlap / pixel, 0.0, 1.0);
}
`;

// The exporter records the physical role. Collection names such as GLAZING
// also contain stone, painted joinery and lights, so they are not material roles.
export function isGlazingMaterial(material) {
  const role = material.userData?.webSurfaceRole;
  if (role === "glazing" || role === "opaque") return role === "glazing";
  // Older assets retain a narrow fallback for actual glass names. A GLAZING
  // collection prefix alone must never turn stone or paint into reflective glass.
  return /(?:^|_)glass(?:_|\.|$)/i.test(material.name) ||
    /(?:^|_)glazing(?:\.\d+)?$/i.test(material.name) ||
    /(?:^|_)glazing_(?:clear|optical|neutral|reflective|tinted)(?:_|$)/i.test(material.name) ||
    /^(?:WEB_(?:DETAIL_)?)?MAR168_0[0-3]_0[01]_dielectric$/.test(material.name);
}

// Stable semantic roles apply to both merged campus and individual buildings.
export function outdoorSurfaceKind(name) {
  if (/(?:^|_)CLM_V73_slate(?:\.\d+)?$/i.test(name)) return 'roof-slate';
  if (/(?:^|_)CLM_V73_asphalt(?:\.\d+)?$/i.test(name)) return 'roof-flat';
  if (/asphalt|tarmac/i.test(name)) return 'asphalt';
  if (/Lincoln Inn Fields grass/i.test(name)) return 'grass';
  if (/PARK233_estimated_gravel/i.test(name)) return 'gravel';
  if (/_ClementsLane_(?:setts|stone)$/.test(name)) return 'paving-grid';
  if (/_ClementsLane_granite$/.test(name)) return 'stone';
  if (/_ClementsLane_(?:ash|stain)$/.test(name)) return 'timber';
  // MAR25 terrace slabs already have joints modelled in their geometry.
  if (/Pale campus paving|CKK_V80_paving|COW368_pavement$|SAR369_flags$/i.test(name)) return 'paving-grid';
  if (/(?:^|_)CKK376_Fields_(?:granite|kerb|tactile_paving)(?:\.\d+)?$/i.test(name)) return 'paving-grid';
  if (/(?:^|_)CKK376_Fields_(?:granite_riser|seat_granite)(?:\.\d+)?$/i.test(name)) return 'stone';
  // These paths already have modelled joints. Reuse the stone finish without a second grid.
  if (/(?:^|_)(?:OLD293_HOUGHTON_(?:gray|tactile)_stone|CBG348_paving(?:_lighter|_warmer|_shaded)?)(?:\.\d+)?$/i.test(name)) return 'stone';
  if (/(?:^|_)(?:LincolnSquare324_(?:Yorkstone_paving|street_granite)|SITE321_Remnant_(?:paving_[012]|granite_kerb))(?:\.\d+)?$/i.test(name)) return 'stone';
  if (/(?:^|_)OLD374_Clare_(?:(?:flamed|honed)_granite|granite_(?:lighter|coping)|pale_paving)(?:\.\d+)?$/i.test(name)) return 'stone';
  if (/(?:^|_)(?:WEBSTER314_paving(?:_lighter)?|BUSH326_paving|SITE322_Clement_kerb|KGS324_worn_pale_granite_steps_stone)(?:\.\d+)?$/i.test(name)) return 'stone';
  if (/(?:^|_)(?:CrownHouse346|WestKingsway347|SpaceHouse353_silver|CON_V30_fine_grey|CON208_neutral_gray|SAR298_charcoal)_granite(?:\.\d+)?$/i.test(name)) return 'stone';
  if (/(?:^|_)MAR25_paving(?:\.\d+)?$|SITE_V47_(?:slab|yorkstone|edge)|PORTSMOUTH_estimated_yorkstone|(?:^|_)pale_gray_stone_\d+(?:\.|$)|CBG(?:203_ROOF|205_PODIUM)_paving|LRB_NEXT_PLAZA155_stone|GIV367_(stone|edge|step)|COW368_(kerb|stone)|COW217_COW_V118_stone$|SAR_V119_stone$|SAR369_(kerb|bathstone|honey)$/i.test(name)) return 'stone';
  if (/SITE_V47_wood/i.test(name)) return 'timber';
  if (/(?:^|_)soil$/i.test(name)) return 'soil';
  if (isPlaneBark(name) || /(?:^|_)bark$/i.test(name)) return 'bark';
  if (/foliage/i.test(name)) return 'foliage';
  return null;
}

// The street model includes real lobby surfaces behind the front glazing.
// Approximate the loss of sky light with distance from each opening. The
// plane coordinates are measured in the campus GLB, the falloff is estimated.
function shadeEntrance(material, name, code) {
  if (material.userData.webEmission || material.transparent) return;
  // The threshold mat and rear wall reuse finishes from two other buildings.
  // Choose the opening in world space from the owner before the material.
  const houghton = code === "OLD" && /_old(?:174|196)_foyer_/.test(name);
  const displayWall = houghton && name.endsWith("_old174_foyer_red");
  let plane, indirect;
  if (code === "CON") {
    if (!/_(con_next_con_v68_wall|con_v68_floor|pan201_r226_cushion|old174_foyer_red)$/.test(name)) return;
    plane = new THREE.Vector4(.166810, .985989, 125.699, 1.95);
  } else if (/_old(?:174_foyer_|196_foyer_|_public212_historical_corridor_)/.test(name)) {
    plane = new THREE.Vector4(.891007, .453990, 33.32, 1.2);
    if (houghton) indirect = displayWall ? new THREE.Vector3(.60, .42, .29)
      : new THREE.Vector3(.30, .205, .111);
  } else if (/_pan201_r226_(carpeta|cabinet|cushion)$/.test(name)) {
    plane = new THREE.Vector4(.985330, -.170660, 58.19, 1.55);
  } else if (code === "KSW" && /_ksw364_(oak|field|bead|reveal|shadow|blind)$/.test(name)) {
    plane = new THREE.Vector4(-.912527, .409016, 94.5366, 1.23);
    indirect = new THREE.Vector3(.48, .392, .282);
  } else if (code === "61A" && /_61a364_(walnut|travertine|upholstery|joints)$/.test(name)) {
    plane = new THREE.Vector4(-.394482, .918904, 134.9156, 2.42);
    indirect = new THREE.Vector3(.425, .37, .289);
  } else if (code === "COL" && /_col364_(soffit|floor|stone|brick|oak|steel)$/.test(name)) {
    plane = new THREE.Vector4(-.640484, .767972, 92.5681, 1.88);
    indirect = new THREE.Vector3(.52, .393, .251);
  } else if (code === "PEL" && /_pel365_(red|seat|oak|lining|mat|limestone)$/.test(name)) {
    plane = new THREE.Vector4(.574295, -.818649, -10.068436, 2.16);
    indirect = new THREE.Vector3(.59, .476, .336);
  } else if (code === "STC" && /_stc365_(lining|recess|mat|limestone|notice)$/.test(name)) {
    plane = new THREE.Vector4(.261313, -.965254, -13.65801, .94);
    indirect = new THREE.Vector3(.49, .419, .324);
  } else if (code === "SAL" && /_sal365_(lining|oak|counter|reveal|mat)$/.test(name)) {
    // Roof glazing keeps the daylight contribution well into the hall.
    plane = new THREE.Vector4(-.412310, -.911044, 63.825354, 5.3);
    indirect = new THREE.Vector3(.68, .615, .51);
  } else if (code === "POR" && /_por366_(oak|lining|bindings|floor|mat)$/.test(name)) {
    // The window runs face Portsmouth Street. The same bindings also appear
    // on the carts, where they receive daylight without the interior falloff.
    plane = new THREE.Vector4(.433149, -.901322, 10.298267, 2.56);
    indirect = new THREE.Vector3(.63, .548, .443);
  } else if (code === "GIV" && /_giv367_(oak|panel|gantry|ceiling|mustard|welt|sage|brass)$/.test(name)) {
    // Use the corner bisector for the light shared by the two window runs.
    plane = new THREE.Vector4(.978374, -.206843, -4.339128, 3.02);
    indirect = new THREE.Vector3(.72, .505, .315);
  } else if (code === "LCH" && /_lch367_(oak|lining|tile|landing|mint|sienna|tread|rail|scarlet|ivory|navy|cove|displays)$/.test(name)) {
    plane = new THREE.Vector4(.439220, -.898380, 10.041461, 2.4);
    indirect = new THREE.Vector3(.72, .645, .533);
  } else if (code === "COW" && /_cow368_(oak|felt|plaster)$/.test(name)) {
    plane = new THREE.Vector4(-.776866, -.629665, 2.522101, 2.1);
    indirect = new THREE.Vector3(.36, .321, .262);
  } else if (code === "LAK" && /_lak368_(oak|felt|plaster|teal)$/.test(name)) {
    plane = new THREE.Vector4(-.769706, -.638399, 2.604144, 2.28);
    indirect = new THREE.Vector3(.27, .297, .281);
  } else if (code === "SAR" && /_sar369_(oak|plaster|felt)$/.test(name)) {
    plane = new THREE.Vector4(-.397754, -.917492, 79.778101, 1.42);
    indirect = new THREE.Vector3(.39, .348, .274);
  } else if (name.endsWith("_ckk291_muted_entrance_reveal")) {
    plane = new THREE.Vector4(.927184, -.374607, -50.59, .56);
  } else return;
  const previous = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + (houghton ? "-houghton-light" : "-entrance-light");
  material.onBeforeCompile = (shader, renderer) => {
    previous.call(material, shader, renderer);
    shader.uniforms.doorPlane = { value: plane };
    // Red wall is five metres behind the Houghton doors. Its interior lights
    // are visible from the street, unlike the same paint in Connaught House.
    shader.uniforms.foyerBounce = { value: displayWall
      ? new THREE.Vector3(.72, .38, .27) : new THREE.Vector3(.105, .074, .052) };
    // Downlights and their warm bounce are confined to the modelled bay.
    // The entrances share the same program, with no added light passes.
    shader.uniforms.entryIrradiance = { value: indirect ?? new THREE.Vector3() };
    shader.fragmentShader = "uniform vec4 doorPlane; uniform vec3 foyerBounce, entryIrradiance;\n" + shader.fragmentShader.replace(
      "#include <opaque_fragment>", `
      vec3 point = cameraPosition - vViewPosition * mat3(viewMatrix);
      float depthInside = max(0., doorPlane.z - dot(point.xz, doorPlane.xy));
      float aperture = doorPlane.w * doorPlane.w;
      float daylight = aperture / (aperture + depthInside * depthInside);
      // Retain a warm contribution from the foyer lights in the deep reveal.
      outgoingLight *= mix(foyerBounce, vec3(.78), daylight);
      float skyLoss = 1. - daylight;
      float litWall = smoothstep(.02, .65, point.y) * (1. - .38 * smoothstep(2.85, 3.65, point.y));
      float roomLight = mix(.08, .45 + .55 * litWall, skyLoss);
      ${houghton ? `
        // Four recessed discs in the exported foyer. Evaluate the nearest
        // light and keep a soft indirect wash between them in the same pass.
        float u = dot(point.xz, vec2(doorPlane.y, -doorPlane.x)) + 83.4;
        float lamp = clamp(4. * floor(u * .25) + 2., -6., 6.);
        vec3 delta = vec3(u - lamp, point.y - 3.415, depthInside - (2.67 - .023 * lamp));
        float falloff = 1. / (1. + .25 * dot(delta, delta));
        float wallWash = .69 + .56 * smoothstep(1.05, 3.5, point.y);
        roomLight = skyLoss * (.18 + 1.47 * falloff) * wallWash;
      ` : ""}
      outgoingLight += diffuseColor.rgb * entryIrradiance * roomLight;
      #include <opaque_fragment>
    `);
  };
}

const preparedMaterials = new WeakSet();
const detailedMaterials = new WeakSet();

// Presentation refinements are deliberately separate from source-model parameters.
// They describe a material finish, not measured ageing or photographic textures.
export function refineMaterialFinish(material, environmentMap = null, streetFront = null) {
  const name = material.name.toLowerCase();
  const outdoorKind = outdoorSurfaceKind(name);
  const matches = (pattern) => pattern.test(name);
  // With a scene-inherited environment, Three.js uses scene intensity instead
  // of material intensity. Bind the shared PMREM explicitly for glazing so its
  // selected finish actually reaches the renderer. No additional capture or
  // texture allocation is needed, and existing authored maps remain intact.
  if (environmentMap && isGlazingMaterial(material) && !material.envMap) {
    material.envMap = environmentMap;
    material.needsUpdate = true;
  }
  if (preparedMaterials.has(material)) return;
  preparedMaterials.add(material);
  if (prepareWireGrid(material)) return;
  if (streetFront) shadeEntrance(material, name, streetFront.code);
  // The two adjoining frontages reuse the same painted timber and stone.
  if ((streetFront?.code === "COW" || streetFront?.code === "LAK") &&
      /_(cow333_(cream_painted_timber|portland_stone)|(cow|lak)368_(frame|stone))$/.test(name)) {
    const painted = name.endsWith("_cream_painted_timber") || name.endsWith("_frame");
    if (painted) material.emissive.setRGB(.158, .155, .14);
    else material.emissive.setRGB(.075, .071, .059);
  }
  if (streetFront?.code === "COW") {
    if (/_cow217_cow_v118_(stone|trim)$/.test(name)) {
      // Warm bounce from the stone steps reaches the underside of the surround.
      material.emissive.setRGB(.077, .059, .035);
    }
    if (/_cow299_door_dark_warm_timber$/.test(name)) {
      material.color.setRGB(.214, .112, .068);
      material.roughness = .44;
      material.emissive.setRGB(.015, .008, .004);
    }
  }
  if (streetFront?.code === "SAR") {
    // Oiled timber and cream limestone frame the original deep-set sash openings.
    if (name.endsWith("_sar_v119_brick")) {
      material.emissive.setRGB(.048, .016, .009);
    }
    if (/_sar_v119_frame$/.test(name)) material.emissive.setRGB(.147, .144, .129);
    if (/_(sar_v119_stone|sar369_bathstone)$/.test(name)) {
      material.color.setRGB(.687, .605, .491);
      material.emissive.setRGB(.063, .054, .042);
    }
    if (name.endsWith("_sar298_warm_stained_timber")) {
      material.color.setRGB(.227, .093, .037);
      material.roughness = .43;
    }
  }
  // Closed CKK sash proxies have no room behind them. Preserve their depth
  // and the real reflection, reducing the luminous substrate under both.
  if (streetFront?.code === "CKK") {
    if (name.endsWith("_ckk_v33_muted_glass")) material.color.setRGB(.051, .067, .064);
    if (name.endsWith("_ckk_v32_dormer_glass")) material.color.setRGB(.036, .049, .052);
    if (name.endsWith("_ckk_v80_glass")) material.color.setRGB(.101, .143, .134);
    if (/ckk_v33_pale_portland_stone(?:\.\d+)?$/.test(name)) material.color.setRGB(.777, .751, .682);
    if (name.endsWith("_ckk_v33_entry_bronze")) {
      material.color.setRGB(.345, .30, .211);
      material.envMap = material.envMap || environmentMap;
    }
  }
  // Retain the graphite on the modern plaza entrance. The historic Portugal
  // Street frames and their less saturated window infills have separate names.
  if (streetFront?.code === "LRB") {
    if (name.endsWith("_lrb_v110_frame")) material.color.setRGB(.43, .427, .38);
    if (name.endsWith("_lrb_v110_glass")) material.color.setRGB(.067, .081, .079);
  }
  if (streetFront?.code === "SAW" && name.endsWith("_saw_next_d2_steel_red")) {
    material.color.setRGB(.263, .044, .033);
    material.roughness = .53;
  }
  // Clare Market has painted blue steel with two distinct satin metal legends.
  // Keep the silver service sign above the darker Old Building lettering.
  if (streetFront?.code === "OLD") {
    if (name.endsWith("_old321_clare_cobalt_steel") || name.endsWith("_old375_clare_blue_enamel"))
      material.color.setRGB(.018, .113, .344);
    if (name.endsWith("_old297_ssc_satin_gunmetal")) material.color.setRGB(.38, .405, .425);
    if (name.endsWith("_old297_ssc_satin_silver")) material.color.setRGB(.73, .75, .76);
  }
  if (streetFront?.code === "MAR") {
    // Warm paving reflects into the pale podium, less into the incised letters.
    if (name.endsWith("_mar314_portland_stone")) material.emissive.setRGB(.078, .064, .048);
    if (name.endsWith("_mar314_stone_recess")) material.emissive.setRGB(.037, .030, .022);
  }
  // RSHP's pale outward blade faces and coloured returns share a satin coating.
  if (streetFront?.code === "CBG") {
    const red = matches(/_cbg(?:194_red_powdercoat|204_teaching_red_shade_inner_face)\.001$/);
    const orange = matches(/_cbg(?:194_orange_powdercoat|204_teaching_orange_shade_accent)\.001$/);
    if (red || orange || matches(/_cbg(?:194_white_powdercoat\.004|204_teaching_neutral_shade_exterior\.001)$/)) {
      if (red) material.color.setRGB(.595, .048, .019);
      if (orange) material.color.setRGB(.78, .235, .028);
      material.metalness = 0;
      material.roughness = .46;
    }
    // Only the sixteen roof panels. The numbered copy also occurs indoors.
    if (name.endsWith("_cbg203_roof_pale_green_screen")) {
      material.color.setRGB(.42, .57, .55);
      material.roughness = .22;
    }
    if (name.endsWith("_cbg362_opal")) {
      // Restore the authored warm downlights without additional point lights.
      material.emissive.setRGB(1, .91, .70);
      material.emissiveIntensity = 1.65;
      material.userData.webEmission = true;
    } else if (name.endsWith("_cbg362_red_soffit")) {
      material.color.multiplyScalar(1.5);
    }
  }
  if (isGlazingMaterial(material)) {
    // Preserve tinted glazing while reducing the exaggerated cyan in older assets.
    const luminance = material.color.r * .2126 + material.color.g * .7152 + material.color.b * .0722;
    material.color.lerp(new THREE.Color(luminance, luminance, luminance), .28);
    // A film or cast glass block scatters the scene. Retain its authored blur
    // and filtered sky instead of projecting a sharp second street through it.
    const diffusing = streetFront && /(?:frosted|opal|manifestation|textured_glass_block)/.test(name);
    if (!diffusing) material.roughness = THREE.MathUtils.clamp(material.roughness, .12, .22);
    // GLB alpha already exposes the room. Attenuate the pale diffuse layer on
    // clearer panes without darkening the underlying geometry or scaling alpha.
    if (streetFront && material.transparent && !material.transmission && !diffusing &&
        luminance > .10 && !/(?:translucent|film)/.test(name)) {
      const excess = luminance - .10;
      const tint = .10 + .06 * excess / (.06 + excess);
      const clear = 1 - THREE.MathUtils.smoothstep(material.opacity, .20, .62);
      const bright = THREE.MathUtils.smoothstep(luminance, .10, .35);
      const diffuse = isMarshallEntranceGlass(material, streetFront) ? .052 : tint * (1 - .5 * clear * bright);
      material.color.multiplyScalar(diffuse / luminance);
    }
    material.metalness = 0;
    // Houghton’s red inner screen faces a lit lobby, behind the clear doors.
    const innerScreen = streetFront?.code === "OLD" && name.endsWith("_old174_foyer_glass");
    const houghtonDoor = streetFront?.code === "OLD" && name.endsWith("_old_entrance192_clear_glass");
    if (houghtonDoor) material.opacity = .18;
    if (innerScreen) material.opacity = .12;
    material.envMapIntensity = innerScreen ? .32 : houghtonDoor ? .84 : 1.65;
    if (material.isMeshPhysicalMaterial) {
      material.ior = 1.5;
      material.specularIntensity = 1;
    }
    // The street is viewed through both the fixed entrance and revolving
    // leaves. Share the head-on tint across the two panes, retaining Fresnel
    // reflections at an angle. Closed shells already render one face.
    if (material.transparent && name.endsWith("_pan166_entry_reflective_clear_glass")) {
      material.opacity = 1 - Math.sqrt(1 - material.opacity);
    }
    // At grazing angles the pane reflects more without a refraction pass.
    if (material.transparent) {
      material.depthWrite = false;
      material.forceSinglePass = true;
    }
    applyGlassOptics(material, innerScreen || diffusing ? null : streetFront);
  } else if (matches(/SITE_V47_iron$/i)) {
    // Bollards, bench supports and tree grates are painted iron: the coating
    // reflects as a dielectric, rather than dark polished bare metal.
    material.metalness = 0;
    material.roughness = 0.72;
  } else if (matches(/SITE_V47_steel$|OLD_NEXT_(?:OLD_NEXT_)?(?:ACCESS_steel|APPROACH_silver)$/i)) {
    // Reuse the shared sky for exposed street steel and photographed OLD silver rails.
    // This separates their soft metallic highlight from painted street furniture.
    material.metalness = 0.9;
    material.roughness = 0.43;
    material.envMapIntensity = 0.7;
    if (environmentMap && !material.envMap) material.envMap = environmentMap;
  } else if (matches(/SITE_V47_wood/i)) {
    material.metalness = 0;
    material.roughness = 0.76;
  } else if (matches(/SITE172_SITE_V47_grout_Houghton/i)) {
    material.metalness = 0;
    material.roughness = .94;
    material.color.setRGB(.125, .133, .128);
  } else if (outdoorKind === "paving-grid" || outdoorKind === "stone" || matches(/SITE_V47_grout/i)) {
    material.metalness = 0;
    material.roughness = 0.9;
    if (outdoorKind === "paving-grid")
      material.color.lerp(new THREE.Color(.31, .32, .305), .65);
  } else if (outdoorKind === 'bark' || matches(/foliage|Lincoln Inn Fields grass|(?:^|_)soil$/i)) {
    material.metalness = 0;
    material.roughness = matches(/foliage/) ? 0.88 : 0.96;
    if (outdoorKind === "grass")
      material.color.lerp(new THREE.Color(.10, .23, .09), .65);
  } else if (outdoorKind === "gravel") {
    material.metalness = 0;
    material.roughness = 1;
  } else if (outdoorKind === "asphalt") {
    material.metalness = 0;
    material.roughness = 0.97;
    // Correct the pale base roads while keeping other asphalt source colours.
    if (matches(/Road asphalt/i))
      material.color.lerp(new THREE.Color(.065, .075, .082), .8);
  } else if (matches(/gold|bronze|brass|copper/)) {
    material.metalness = Math.max(material.metalness, 0.72);
    material.roughness = Math.min(material.roughness, 0.34);
    material.envMapIntensity = 0.9;
  } else if (matches(/(?:^|[_\s])lead(?:[_\s.]|$)/)) {
    // Lead roofs already carry an authored finish. Preserve those coefficients
    // rather than polishing a rough cupola or making a painted cowl metallic.
    material.envMapIntensity = 0.75;
  } else if (matches(/zinc|aluminium|aluminum/)) {
    material.metalness = Math.max(material.metalness, 0.65);
    material.roughness = 0.48;
    material.envMapIntensity = 0.75;
  }
  material.needsUpdate = true;
}

// A single close-range PBR program shares the metric UVs of stone panels,
// timber slats and brushed lift doors. No extra texture or lighting pass.
function applyLobbyFinish(material, finish) {
  detailedMaterials.add(material);
  const previous = material.onBeforeCompile;
  const key = previous === THREE.Material.prototype.onBeforeCompile ? "" : material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + "lse-lobby-finish2";
  material.onBeforeCompile = (shader, renderer) => {
    previous.call(material, shader, renderer);
    shader.uniforms.lobbyFinish = { value: ["steel", "walnut", "travertine", "limestone"].indexOf(finish) };
    shader.vertexShader = "varying vec2 vPanel;\n" + shader.vertexShader.replace(
      "#include <uv_vertex>", "#include <uv_vertex>\nvPanel = uv;"
    );
    shader.fragmentShader = `varying vec2 vPanel;
      uniform int lobbyFinish;
      ${noiseGLSL}
    ` + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader.replace("#include <roughnessmap_fragment>", `
      #include <roughnessmap_fragment>
      float clarity = 1.0 - smoothstep(7., 18., length(vViewPosition));
      vec2 footprint = fwidth(vPanel);
      if (clarity > 0.) {
        float tonal = 0.;
        if (lobbyFinish == 0) {
          // Brush across the panel. Fade subpixel striations before they alias.
          float brushed = surfaceNoise(vec3(vPanel * vec2(1.8, 96.), 0.)) - .5;
          tonal = .17 * brushed * (1. - smoothstep(.25, 1., footprint.y * 96.));
          roughnessFactor += tonal * .43;
        } else if (lobbyFinish == 1) {
          float growth = surfaceNoise(vec3(vPanel * vec2(1.45, 64.), .8)) - .5;
          tonal = .46 * growth * (1. - smoothstep(.25, .95, footprint.y * 64.));
        } else {
          float stone = surfaceNoise(vec3(vPanel * vec2(2.6, 3.4), 1.3)) - .5;
          float vein = dot(vPanel, vec2(3.5, 2.6)) + stone * .64;
          float band = abs(fract(vein) - .5);
          float marble = 1. - smoothstep(.0, .058 + 4. * length(footprint), band);
          tonal = .19 * stone - .15 * marble * (1. - smoothstep(.004, .025, length(footprint)));
          if (lobbyFinish == 2) tonal *= .53;
        }
        diffuseColor.rgb *= 1. + clarity * tonal;
      }
    `).replace("#include <lights_fragment_end>", `
      #include <lights_fragment_end>
      if (lobbyFinish == 0 && clarity > 0.) {
        // Broad floor and ceiling reflections in a vertical brushed door.
        vec3 ray = inverseTransformDirection(reflect(-normalize(vViewPosition), normal), viewMatrix);
        float belt = exp(-pow2((ray.y - .09) * 7.5));
        vec3 reflectedRoom = mix(vec3(.21,.133,.075), vec3(.054,.064,.076),
                                 smoothstep(-.45, .22, ray.y));
        reflectedLight.indirectSpecular += clarity * (reflectedRoom + vec3(.18,.21,.24) * belt);
      }
    `);
  };
  material.needsUpdate = true;
}


// Approximate the daylight admitted by the modelled openings. Entrance positions
// use the same metre coordinates as the exported doors in both campus meshes.
function lightEntranceFloor(material, entrance) {
  const previous = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + "-" + entrance;
  material.onBeforeCompile = (shader, renderer) => {
    previous.call(material, shader, renderer);
    const lighting = entrance === "SAW" ? `
      // The Sheffield curtain is folded. Restrict the shadow to the two
      // occupied levels behind this bay, including the mezzanine underside.
      vec2 local = entryPoint.xz - vec2(-59.969971, -9.372615);
      float depth = dot(local, vec2(-.689230, -.724543));
      float along = dot(local, vec2(-.724543, .689230));
      float bay = smoothstep(-14., -8., along) * (1. - smoothstep(-.6, 2., along));
      float floorMask = 1. - smoothstep(.04, .22, min(abs(entryPoint.y), abs(entryPoint.y - 3.45)));
      float shade = smoothstep(-.05, 2.6, depth) * (1. - smoothstep(8., 17., depth));
      outgoingLight *= mix(vec3(1.), vec3(.135, .123, .11), shade * floorMask * bay);
    ` : entrance === "MAR" ? `
      // The floor recedes behind the two sloping door planes. The V apex is
      // 4.36 m behind the main facade. Leave the other entrances unaffected.
      vec2 portal = entryPoint.xz - vec2(-18.77, -61.05);
      float depth = dot(portal, vec2(.374607, .927184));
      float lateral = abs(dot(portal, vec2(.927184, -.374607)));
      float indoor = smoothstep(-.25, 4.8, depth + .79 * min(lateral, 5.5));
      float falloff = (1. - smoothstep(9., 16., lateral)) * (1. - smoothstep(14., 22., depth));
      float groundLevel = 1. - smoothstep(.5, 1., abs(entryPoint.y));
      outgoingLight *= mix(vec3(1.), vec3(.34, .35, .36), indoor * falloff * groundLevel);
    ` : entrance === "LRB" ? `
      vec2 portal = entryPoint.xz - vec2(33.91, -8.89);
      float depth = dot(portal, vec2(.648, -.762));
      float lateral = dot(portal, vec2(.762, .648));
      // The same carpet is used on other levels. Limit fill to the threshold.
      float floorMask = 1. - smoothstep(.07, .18, abs(entryPoint.y - .332));
      float aperture = 1. - smoothstep(2.1, 2.9 + .25 * max(0., depth), abs(lateral));
      float wash = floorMask * aperture * smoothstep(-.24, .08, depth) * (1. - smoothstep(.2, 7., depth));
      // The inner pair shades the foyer. Avoid washing out the carpet seen
      // through both doors while leaving the upper galleries alone.
      float room = (1. - smoothstep(5., 13., abs(lateral))) * (1. - smoothstep(15., 25., depth));
      outgoingLight *= 1. - .73 * floorMask * room * smoothstep(.6, 4.4, depth);
      outgoingLight += diffuseColor.rgb * vec3(1., .96, .89) * (.39 * wash);
    ` : `
      vec2 portal = entryPoint.xz - vec2(30.289, 51.969);
      float depth = dot(portal, vec2(-.438768, .898601));
      float across = abs(dot(portal, vec2(.898601, .438768)));
      // Window light falls off behind the door. Keep a soft shadow under
      // the two drums and a warm fill in the common room.
      float radial = length(vec2(across - 1.09, depth));
      float shade = 1. - smoothstep(.88, 1.42, radial);
      float daylight = 1. - smoothstep(-3.7, 6., depth);
      float floorMask = 1. - smoothstep(.10, .18, entryPoint.y);
      float room = 1. - .48 * smoothstep(-.7, 5.5, depth);
      outgoingLight *= mix(.84, room - .30 * shade, floorMask);
      outgoingLight += diffuseColor.rgb * (vec3(.105, .089, .068) + vec3(.19) * daylight * floorMask);
    `;
    shader.fragmentShader = shader.fragmentShader.replace("#include <opaque_fragment>", `
      vec3 entryPoint = cameraPosition - vViewPosition * mat3(viewMatrix);
      ${lighting}
      #include <opaque_fragment>
    `);
  };
  material.needsUpdate = true;
}

// Both campus layers meet the same horizon before the surrounding blocks arrive.
function blendMapBoundary(shader) {
  shader.uniforms.surfaceHorizon = { value: new THREE.Color(OUTDOOR_ATMOSPHERE.horizon) };
  shader.uniforms.surfaceGround = { value: new THREE.Color(OUTDOOR_ATMOSPHERE.ground) };
  shader.fragmentShader = `uniform vec3 surfaceHorizon, surfaceGround;\n${DISTANT_GROUND_GLSL}\n` + shader.fragmentShader;
  shader.fragmentShader = shader.fragmentShader.replace('#include <colorspace_fragment>', `
    // Blend the outer district after tone mapping and before output
    // encoding, in the same space as the unlit background.
    // Keep the mapped campus, park, thresholds and raised furniture intact.
    if (vSurfacePosition.y < .03) {
      float mapMargin = min(min(vSurfacePosition.x + 375.0, 350.0 - vSurfacePosition.x),
                            min(vSurfacePosition.z + 415.0, 375.0 - vSurfacePosition.z));
      float edgeHaze = 1.0 - smoothstep(12.0, 135.0, mapMargin);
      vec3 viewRay = normalize(vSurfacePosition - cameraPosition);
      vec3 surround = distantGround(viewRay.y, surfaceHorizon, surfaceGround);
      gl_FragColor.rgb = mix(gl_FragColor.rgb, surround, edgeHaze);
    }
    #include <colorspace_fragment>
  `);
}

// Navigation has baked colours and no surface texture pass. Keep only the
// distance blend so orbiting or a delayed district never exposes a square base.
export function applyNavigationBoundary(material) {
  const kind = outdoorSurfaceKind(material.name);
  if (kind !== 'paving-grid' && kind !== 'stone' && kind !== 'asphalt') return;
  material.onBeforeCompile = shader => {
    const varying = 'varying vec3 vSurfacePosition;\n';
    shader.vertexShader = varying + shader.vertexShader.replace('#include <project_vertex>',
      'vSurfacePosition = (modelMatrix * vec4(transformed, 1.0)).xyz;\n#include <project_vertex>');
    shader.fragmentShader = varying + shader.fragmentShader;
    blendMapBoundary(shader);
  };
}

// Apply after the surface finish so a textured floor retains its grain.
export function applySurfaceDetail(material, groundTextures = null, streetFront = null) {
  if (detailedMaterials.has(material)) return;
  if (isPlanterFoliage(material.name)) return applyFoliageDetail(material);
  prepareSurfaceFinish(material, groundTextures, streetFront?.code);
  if (!streetFront || material.transparent || material.userData.webEmission) return;
  const name = material.name;
  const library = streetFront.code === "LRB" && name.endsWith("_ATRIA_blue_carpet");
  const square = streetFront.code === "CBG" && /_CBG362_(hall_floor|stone_pavers|ribbed_mat)$/.test(name);
  const marshall = streetFront.code === "MAR" && /_D2_terrazzo[012](?:\.\d+)?$/.test(name);
  const sheffield = streetFront.code === "SAW" && name.endsWith("_D2_concrete");
  if (library || square || marshall || sheffield) {
    detailedMaterials.add(material);
    lightEntranceFloor(material, streetFront.code);
  }
}

function prepareSurfaceFinish(material, groundTextures, buildingCode) {
  const kind = outdoorSurfaceKind(material.name);
  const asphalt = kind === 'asphalt', bark = kind === 'bark';
  const planeBark = bark && isPlaneBark(material.name);
  const outdoor = Boolean(kind), timber = kind === 'timber';
  const slateRoof = kind === 'roof-slate', roof = slateRoof || kind === 'roof-flat';
  // The plaza already has physical joints. Only the continuous grade in
  // the library mesh needs the adjoining paving courses projected onto it.
  const watkinsApproach = buildingCode === 'LRB' && /_SITE_V47_slab_2_Watkins(?:\.\d+)?$/i.test(material.name);
  const pavingGrid = kind === 'paving-grid' || watkinsApproach;
  const edgeCourse = /SITE213_SITE_V47_slab_flush_edge_courses/i.test(material.name);
  const houghtonPaving = /SITE(?:172_SITE_V47_slab_\d+_Houghton|173_SITE_V47_slab_Houghton_paving_continuation)/i.test(material.name);
  const oldLimestone = /^WEB_(?:DETAIL_)?OLD313_limestone_/.test(material.name);
  const paving = pavingGrid || kind === 'stone' || asphalt;
  const granite = paving && /granite/i.test(material.name);
  const grass = kind === 'grass', gravel = kind === 'gravel';
  let detail = material.userData.surfaceDetail;
  // An approved authored map already supplies the visible finish. Do not
  // overwrite its sampled colour with the procedural approximation below.
  if (material.map) return;
  // Only detailed meshes carry the panel UVs. Reuse the interior shader
  // with the exterior light falloff when looking in from the street.
  const lobby = /^WEB_DETAIL_(?:ALD354|61A364)_(steel|walnut|travertine|limestone)$/.exec(material.name);
  if (lobby) return applyLobbyFinish(material, lobby[1]);
  if (/^WEB_DETAIL_(KSW364_(oak|field|bead)|COL364_oak|POR366_(oak|floor)|GIV367_(oak|panel)|LCH367_(oak|mahogany)|(?:COW|LAK)368_oak|SAR369_oak)$/.test(material.name)) {
    return applyLobbyFinish(material, "walnut");
  }
  const trim = /^WEB_DETAIL_(?:PEL|STC|SAL)365_(alloy|oak|limestone)$/.exec(material.name);
  if (trim) return applyLobbyFinish(material, { alloy: "steel", oak: "walnut", limestone: "limestone" }[trim[1]]);
  const cornerBrick = /^WEB_DETAIL_(?:COL364|SAL365|COW368)_brick$/.test(material.name);
  if (cornerBrick) {
    detail = {
      kind: "brick", scale: 1, brickWidth: .215, rowHeight: .075, mortarSize: .007, bump: .0012,
      colorA: material.color.clone().multiplyScalar(.84).toArray(),
      colorB: material.color.clone().multiplyScalar(1.16).toArray(), mortarColor: [.239, .18, .134],
    };
  }
  if (!detail && roof) {
    detail = {
      kind: "noise", scale: slateRoof ? 7 : 12, bump: 0.00024,
      colorA: material.color.clone().multiplyScalar(.87).toArray(),
      colorB: material.color.clone().multiplyScalar(1.13).toArray(),
    };
  }
  if (!detail && outdoor) {
    // Preserve mapped geometry and palette; resolve aggregate and foliage tones
    // in the shared renderer rather than adding subpixel blades or leaf meshes.
    detail = {
      kind: "noise", scale: /foliage|grass/i.test(material.name) ? 1.8 : bark ? 5 : gravel ? 32 : asphalt ? 28 : granite ? 22 : 9,
      bump: /foliage|grass/.test(material.name) ? 0 : bark ? 0.0012 : gravel ? .001 : granite ? .00048 : /asphalt|soil/.test(material.name) ? 0.0008 : 0.00035,
      colorA: material.color.clone().multiplyScalar(0.82).toArray(),
      colorB: material.color.clone().multiplyScalar(1.10).toArray(),
    };
  }
  // Marshall: fine-grained Portland stone at the base and smoother, matching
  // precast panels above. Filter both finishes in world space before minifying.
  if (!detail && /_MAR314_(?:portland_stone|precast_panels|precast_fins)$/.test(material.name)) {
    const stone = material.name.endsWith("_portland_stone");
    const variation = stone ? .24 : .10;
    detail = {
      kind: "noise", scale: stone ? 88 : 53, bump: stone ? .00043 : .00016,
      colorA: material.color.clone().multiplyScalar(1 - variation).toArray(),
      colorB: material.color.clone().multiplyScalar(1 + variation).toArray(),
    };
  }
  if (!detail && /stone|concrete|limestone|sandstone|render|stucco/i.test(material.name)) {
    detail = {
      kind: "noise", scale: 3, bump: 0.00035,
      colorA: material.color.clone().multiplyScalar(0.96).toArray(),
      colorB: material.color.clone().multiplyScalar(1.025).toArray(),
    };
  }
  if (!detail || !["noise", "brick"].includes(detail.kind)) return;
  detailedMaterials.add(material);
  const brick = detail.kind === "brick";
  // Keep the authored slab-to-slab variation, while giving the photographed
  // Houghton grey setts a calmer daylight finish. This is a display palette,
  // not a measured stone reflectance or a change to source material metadata.
  const color = (value) => {
    const result = value ? new THREE.Color(...value) : material.color.clone();
    return houghtonPaving ? result.lerp(new THREE.Color(.29, .30, .285), .70) : result;
  };
  const uniforms = {
    surfaceScale: { value: detail.scale },
    surfaceMobileFilter: { value: deviceBudget().mobile ? 1 : 0 },
    // The photographed ground map only covers upwards-facing slabs. Resolve
    // the same mineral flecks on risers and copings with the filtered 3D grain.
    surfaceFleck: { value: granite ? (/flamed|granite_lighter/i.test(material.name) ? .34 : .22) : .08 },
    surfaceBump: { value: Math.min(0.006, Math.max(brick ? 0.0008 : 0, detail.bump || 0)) },
    surfaceColorA: { value: color(detail.colorA) },
    surfaceColorB: { value: color(detail.colorB) },
    surfaceMortar: { value: houghtonPaving ? new THREE.Color(.125, .133, .128) : color(detail.mortarColor) },
    surfaceBrick: { value: new THREE.Vector3(detail.brickWidth || .225, detail.rowHeight || .078, detail.mortarSize || .007) },
  };
  if (pavingGrid) {
    // Rotate the street into its local coordinates on the ground plane.
    // Keep the different courses on one shader, including the fine setts.
    let projection = [.52992, .84805, .60, .40];
    const origin = new THREE.Vector2();
    if (material.name.includes('_ClementsLane_')) {
      const setts = material.name.endsWith('_setts');
      projection = [.939887, -.341485, setts ? .219 : .614, setts ? .13 : .40];
      origin.set(-37.555302, -1.847023);
    } else if (material.name.includes('_CKK376_Fields_')) {
      const tactile = material.name.endsWith('_tactile_paving');
      projection = [-.374607, .927184, tactile ? .74 : .984, tactile ? .042 : .59];
      origin.set(-89.351227, -86.101181);
    } else if (watkinsApproach) {
      projection = [.995853, .090981, .86, .60];
    }
    uniforms.slabProjection = {value: new THREE.Vector4(...projection)};
    uniforms.slabOrigin = {value: origin};
  }
  const groundAsset = groundTextures && paving ? GROUND_FINISHES.find(asset => asset.kind === (asphalt ? 'asphalt' : 'stone')) : null;
  const projectedPavers = paving && (brick || edgeCourse || pavingGrid);
  const sampleGround = name => projectedPavers
    ? `textureGrad(${name}, groundPoint, groundDx, groundDy)`
    : `texture2D(${name}, groundPoint)`;
  if (groundAsset) {
    uniforms.groundFinish = groundTextures[groundAsset.kind];
    uniforms.groundRelief = groundTextures[groundAsset.kind+"Relief"];
    uniforms.groundReliefReady = groundTextures.reliefReady;
    uniforms.groundHeight = {value:groundAsset.height};
    uniforms.groundReady = groundTextures.ready;
    uniforms.groundMetres = {value:groundAsset.metres};
    uniforms.groundMean = {value:groundAsset.mean};
    // Physical slabs already have joints. Offset each existing stone variant
    // consistently in both the campus and detailed model, without rescaling.
    if (!asphalt && !projectedPavers) {
      const variant = Number(/(?:SITE_V47_slab_|SITE321_Remnant_paving_)(\d+)/.exec(material.name)?.[1] ?? 0);
      uniforms.groundOffset = { value: new THREE.Vector2(.754878, .56984).multiplyScalar(variant) };
    }
    // Measured channel mean keeps wear variation centred on the authored dry finish.
    uniforms.groundRoughnessMean = {value:groundAsset.roughnessMean ?? .5};
  }
  // Keep the entrance light falloff when a stone or mat finish also supplies
  // a shader. Otherwise the textured foyer is lit as an outdoor pavement.
  const previous = material.onBeforeCompile;
  const previousKey = previous === THREE.Material.prototype.onBeforeCompile ? "" : material.customProgramCacheKey();
  material.customProgramCacheKey = () => previousKey + `lse-surface-finish21-${groundAsset ? "captured" : "procedural"}-${oldLimestone ? "old-limestone" : roof ? kind : edgeCourse ? "edge-course" : pavingGrid ? "grid" : grass ? "grass2" : asphalt ? "asphalt" : cornerBrick ? "corner-brick" : brick ? (paving ? "footway" : "brick") : timber ? "timber" : planeBark ? "plane-bark" : bark ? "bark" : paving ? "paving" : outdoor ? "outdoor" : "noise"}`;
  material.onBeforeCompile = (shader, renderer) => {
    previous.call(material, shader, renderer);
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = `varying vec3 vSurfacePosition;\nvarying vec2 vSurfaceUv;\n` + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace("#include <project_vertex>", `
      vSurfacePosition = (modelMatrix * vec4(transformed, 1.0)).xyz;
      // The café panels start on different edges. Project the two local
      // wall directions together so brick courses stay level round the corner.
      vSurfaceUv = ${cornerBrick ? 'vec2(dot(vSurfacePosition.xz, vec2(1.408456, -.127488)), vSurfacePosition.y)' : 'uv'};
      #include <project_vertex>
    `);
    shader.fragmentShader = `
      varying vec3 vSurfacePosition;
      varying vec2 vSurfaceUv;
      uniform float surfaceScale, surfaceBump, surfaceMobileFilter, surfaceFleck;
      uniform vec3 surfaceColorA, surfaceColorB, surfaceMortar, surfaceBrick;
      ${pavingGrid ? 'uniform vec4 slabProjection; uniform vec2 slabOrigin;' : ''}
      ${groundAsset ? 'uniform sampler2D groundFinish, groundRelief; uniform float groundReady, groundReliefReady, groundMetres, groundMean, groundHeight, groundRoughnessMean;' : ''}
      ${uniforms.groundOffset ? 'uniform vec2 groundOffset;' : ''}
      ${projectedPavers ? pavingJointGLSL : ''}
      ${noiseGLSL}
    ` + shader.fragmentShader;
    const pattern = brick ? `
      vec2 brickPoint = vSurfaceUv * surfaceScale;
      // Measure the unshifted coordinates: staggered row offsets are discontinuous.
      vec2 footprint = fwidth(brickPoint);
      float tileVisibility = 1.0 - smoothstep(mix(.45, .18, surfaceMobileFilter), mix(1.25, .65, surfaceMobileFilter),
        max(footprint.x / surfaceBrick.x, footprint.y / surfaceBrick.y));
      float row = floor(brickPoint.y / surfaceBrick.y);
      brickPoint.x += mod(row, 2.0) * surfaceBrick.x * 0.5;
      vec2 inBrick = mod(brickPoint, surfaceBrick.xy);
      vec2 seamDistance = min(inBrick, surfaceBrick.xy - inBrick);
      ${paving ? `
      vec2 seamFace = pavingFace(seamDistance, footprint, surfaceBrick.z * .9);
      float face = seamFace.x * seamFace.y;
      ` : `
      float edgeWidth = max(footprint.x, footprint.y);
      float face = smoothstep(surfaceBrick.z * .45 - edgeWidth,
                              surfaceBrick.z * .45 + edgeWidth,
                              min(seamDistance.x, seamDistance.y));
      `}
      float variation = surfaceHash(vec3(floor(brickPoint / surfaceBrick.xy), 1.0));
      vec3 resolvedColor = mix(surfaceMortar, mix(surfaceColorA, surfaceColorB, variation), face);
      // Subpixel tiles converge to their area-weighted colour instead of aliasing.
      float averageFace = (1.0 - surfaceBrick.z * .9 / surfaceBrick.x) *
                          (1.0 - surfaceBrick.z * .9 / surfaceBrick.y);
      vec3 averageColor = mix(surfaceMortar, mix(surfaceColorA, surfaceColorB, .5), averageFace);
      vec3 surfaceColor = mix(averageColor, resolvedColor, tileVisibility);
      float surfaceHeight = face * surfaceBump * tileVisibility;
    ` : `
      vec3 surfacePoint = vec3(vSurfacePosition.x, -vSurfacePosition.z, vSurfacePosition.y) * surfaceScale;
      ${timber ? "surfacePoint *= vec3(0.12, 2.5, 1.0);" : bark ? "surfacePoint *= vec3(2.4, 2.4, 0.16);" : ""}
      float noiseVisibility = 1.0 - smoothstep(mix(.35, .2, surfaceMobileFilter), mix(1.4, .75, surfaceMobileFilter), length(fwidth(surfacePoint)));
      // Filter coarse variation independently, keeping broad landscape tones
      // readable while aggregate and wood grain disappear into distant pixels.
      float coarseVisibility = 1.0 - smoothstep(0.35, 1.4, length(fwidth(surfacePoint * .16)));
      float coarseGrain = coarseVisibility > .001 ? mix(.5, surfaceNoise(surfacePoint * .16), coarseVisibility) : .5;
      float resolvedGrain = noiseVisibility > .001 ? mix(.5, surfaceNoise(surfacePoint), noiseVisibility) : .5;
      float grain = ${outdoor && !roof ? "resolvedGrain * .55 + coarseGrain * .45" : "resolvedGrain"};
      // Keep the source palette midpoint without oversized concrete blotches.
      vec3 surfaceColor = mix(surfaceColorA, surfaceColorB, 0.5 + (grain - 0.5) * ${paving ? "0.45" : outdoor ? "1.2" : "0.32"});
      float surfaceHeight = resolvedGrain * surfaceBump * noiseVisibility;
      ${planeBark ? `
      // Grey-brown plates shed in patches to expose pale sapwood tones.
      // Both layers stay in world space across joints and fade at a distance.
      vec3 barkPoint = vSurfacePosition * vec3(4.3, 3.2, 4.3);
      float barkFade = 1. - smoothstep(.17, .77, length(fwidth(barkPoint)));
      float barkEdge = max(.035, length(fwidth(barkPoint)) * .27);
      if (barkFade > .001) {
        float plate = surfaceNoise(barkPoint) + .28 * (resolvedGrain - .5);
        float lightPatch = smoothstep(.56 - barkEdge, .56 + barkEdge, plate);
        float darkPatch = 1. - smoothstep(.39 - barkEdge, .39 + barkEdge, plate);
        vec3 pattern = mix(vec3(.95, .99, .98), vec3(1.54, 1.53, 1.39), lightPatch);
        surfaceColor *= mix(vec3(1.), pattern * (1. - .32 * darkPatch), barkFade);
        surfaceHeight -= lightPatch * barkFade * .0018;
      }
      surfaceColor *= mix(.7, 1., smoothstep(.04, .78, vSurfacePosition.y));
      ` : ""}
      ${oldLimestone ? `
      // OLD has modelled ashlar joints and arch voussoirs. Use the actual
      // courses, adding just the mottling and runoff visible on the stone.
      float stoneClarity = 1. - smoothstep(.06, .34, length(fwidth(vSurfacePosition)));
      if (stoneClarity > 0.) {
        float runoff = surfaceNoise(surfacePoint * vec3(.21, .21, .018));
        float mineral = .13 * (coarseGrain - .5) + .08 * (resolvedGrain - .5);
        float weather = .095 * smoothstep(.46, .89, runoff) * coarseVisibility;
        float foot = 1. - smoothstep(.2, 1.48, vSurfacePosition.y);
        vec3 tint = vec3(.995, .981, .954) + mineral - weather - .095 * foot;
        surfaceColor *= mix(vec3(1.), tint, stoneClarity);
      }
      ` : slateRoof ? `
      // Use elevation for continuous courses across the curved mansard.
      // The course height is a photographic estimate. Fade before it aliases.
      float slateCourse = vSurfacePosition.y / .16;
      float slateFootprint = fwidth(slateCourse);
      float slateVisibility = 1.0 - smoothstep(mix(.26, .17, surfaceMobileFilter), mix(.75, .52, surfaceMobileFilter), slateFootprint);
      if (slateVisibility > .001) {
        float slateDistance = abs(fract(slateCourse + .5) - .5);
        float slateFeather = slateFootprint * .5;
        float slateJoint = 1.0 - smoothstep(.018 - slateFeather, .043 + slateFeather, slateDistance);
        surfaceColor *= 1.0 - slateJoint * slateVisibility * .12;
      }
      ` : ""}
      ${edgeCourse ? `
      // The existing flush bands carry route-aligned metric UVs. Resolve
      // short stone lengths without adding coplanar meshes or raised kerbs.
      float coursePoint = vSurfaceUv.x;
      float courseFootprint = fwidth(coursePoint);
      float courseVisibility = 1.0 - smoothstep(.18, .60, courseFootprint);
      float courseDistance = min(mod(coursePoint, .60), .60 - mod(coursePoint, .60));
      float courseFace = pavingFace(vec2(courseDistance), vec2(courseFootprint), .004).x;
      float courseTone = surfaceHash(vec3(floor(coursePoint / .60), 13.0, 2.0));
      surfaceColor *= mix(1.0, mix(.72, .98 + courseTone * .04, courseFace), courseVisibility);
      surfaceHeight += courseFace * .0006 * courseVisibility;
      ` : pavingGrid ? `
      // Some continuous paving also supplies the material for vertical edges.
      // Project the seams onto walking surfaces and leave the stone sides clear.
      vec2 slabPoint = mat2(slabProjection.xy, -slabProjection.y, slabProjection.x) * (vSurfacePosition.xz - slabOrigin);
      vec2 slabSize = slabProjection.zw;
      vec2 slabFootprint = fwidth(slabPoint);
      vec3 pavingNormal = normalize(cross(dFdx(vSurfacePosition), dFdy(vSurfacePosition)));
      float slabVisibility = smoothstep(.65, .95, abs(pavingNormal.y)) * (1.0 - smoothstep(.32, .85,
        max(slabFootprint.x / slabSize.x, slabFootprint.y / slabSize.y)));
      slabPoint.x += mod(floor(slabPoint.y / slabSize.y), 2.0) * slabSize.x * .5;
      vec2 inSlab = mod(slabPoint, slabSize);
      vec2 seamDistance = min(inSlab, slabSize - inSlab);
      vec2 seamFace = pavingFace(seamDistance, slabFootprint, .006);
      float slabFace = seamFace.x * seamFace.y;
      float slabTone = surfaceHash(vec3(floor(slabPoint / slabSize), 3.0));
      surfaceColor *= mix(1.0, mix(.74, .98 + slabTone * .04, slabFace), slabVisibility);
      surfaceHeight += slabFace * .0008 * slabVisibility;
      ` : grass ? `
      // Broad summer turf tones with faint maintenance bands.
      float turf = surfaceNoise(vec3(vSurfacePosition.x * .045, 9.0, vSurfacePosition.z * .045));
      float mowPoint = (vSurfacePosition.x * .8 + vSurfacePosition.z * .6) / 3.5;
      float mowVisibility = 1.0 - smoothstep(.25, .8, fwidth(mowPoint));
      float mow = sin(mowPoint * 3.14159265) * .025 * mowVisibility;
      surfaceColor *= vec3(1.10, 1.02, .9) * (.885 + turf * .23 + mow);
      ` : asphalt ? `
      surfaceColor *= .97 + coarseGrain * .06;
      ` : ""}

    `;
    if (oldLimestone) {
      // Pale paving and the opposite facade return daylight to Clare Market.
      // Keep this local to that frontage, away from the sunlit Houghton arch.
      shader.fragmentShader = shader.fragmentShader.replace("#include <opaque_fragment>", `
        float clareCourt = (1. - smoothstep(42., 52., vSurfacePosition.z))
          * (1. - smoothstep(10., 24., vSurfacePosition.y));
        outgoingLight += vec3(.174, .155, .125) * diffuseColor.rgb * clareCourt;
        #include <opaque_fragment>
      `);
    }
    if (pavingGrid || kind === 'stone' || asphalt) blendMapBoundary(shader);
    shader.fragmentShader = shader.fragmentShader.replace("#include <color_fragment>", `
      #include <color_fragment>
      ${pattern}
      // Fade fine grain before it becomes a subpixel pattern at campus scale.
      vec3 finePoint = vSurfacePosition * 85.0;
      float grainVisibility = 1.0 - smoothstep(mix(.35, .2, surfaceMobileFilter), mix(1.4, .75, surfaceMobileFilter), length(fwidth(finePoint)));
      float fineGrain = grainVisibility > .001 ? (surfaceNoise(finePoint) - 0.5) * grainVisibility : 0.0;
      ${groundAsset ? `
      float capturedRoughness = .5;
      float capturedFace = 0.0;
      if (groundReady > .5) {
        // World metres retain the same scale on base campus and detailed meshes.
        // Keep the photographed stone subtle enough to reveal individual slabs.
        // The existing palette, joints and shallow relief remain independent.
        vec2 groundPoint = vSurfacePosition.xz / groundMetres;
        ${projectedPavers ? `
        // Offset only within the existing courses. Keep the continuous
        // gradients so moving over a joint never selects a coarser mip.
        vec2 groundDx = dFdx(groundPoint), groundDy = dFdy(groundPoint);
        groundPoint += vec2(1.0, 3.71) * ${brick ? 'variation' : edgeCourse ? 'courseTone' : 'slabTone'};
        ` : asphalt ? '' : 'groundPoint += groundOffset;'}
        vec3 groundSample = ${sampleGround('groundFinish')}.rgb;
        float groundTone = dot(groundSample, vec3(.2126, .7152, .0722)) / groundMean;
        // The same mip-filtered photo supplies centimetre-scale wear. Fade its
        // added contrast as a pixel grows beyond the visible surface features.
        float groundDetailVisibility = 1.0 - smoothstep(.03, .16, length(fwidth(vSurfacePosition.xz)));
        vec3 groundNormal = ${pavingGrid && !brick ? 'pavingNormal' : 'normalize(cross(dFdx(vSurfacePosition), dFdy(vSurfacePosition)))'};
        float groundFace = smoothstep(.65, .95, abs(groundNormal.y));
        surfaceColor *= mix(1.0, clamp(groundTone, .72, 1.26), groundFace * ${groundAsset.kind === 'stone' ? 'mix(.10, .15, groundDetailVisibility)' : '.30'});
        if (groundReliefReady > .5${projectedPavers ? ' && groundDetailVisibility > 0.0' : ''}) {
          // One filtered sample supplies both wear and shallow relief. World
          // coordinates align it exactly with the captured colour map.
          vec2 reliefData = ${sampleGround('groundRelief')}.rg;
          float reliefVisibility = 1.0 - smoothstep(.5, 2.0, length(${projectedPavers ? 'abs(groundDx) + abs(groundDy)' : 'fwidth(groundPoint)'}) * ${groundAsset.kind === 'stone' ? '32.0' : '512.0'});
          ${projectedPavers ? `reliefVisibility *= ${brick ? 'face' : edgeCourse ? 'courseFace' : 'slabFace'};` : ''}
          surfaceHeight += (reliefData.r - .5) * groundHeight * reliefVisibility * groundFace;
          capturedRoughness = .5 + (reliefData.g - groundRoughnessMean);
          capturedFace = groundFace${groundAsset.kind === 'stone' ? ' * groundDetailVisibility' : ''};
        }
      }
      ` : ''}
      diffuseColor.rgb = surfaceColor * (1.0 + fineGrain * surfaceFleck);
      surfaceHeight += fineGrain * 0.00018;
    `);
    shader.fragmentShader = shader.fragmentShader.replace("#include <roughnessmap_fragment>", `
      #include <roughnessmap_fragment>
      ${groundAsset ? `roughnessFactor = clamp(roughnessFactor + (capturedRoughness - .5) * ${groundAsset.kind === 'stone' ? '.65' : '.18'} * capturedFace, .72, 1.0);` : ""}
      // Reuse the resolved grain. No additional noise evaluations are needed
      // for the worn satin wood and dry stone microfacet variation.
      roughnessFactor = clamp(roughnessFactor + fineGrain * ${timber ? "0.22" : paving ? "0.18" : "0.12"}
        ${!brick && (timber || paving) ? "+ (grain - 0.5) * 0.08" : ""}, 0.04, 1.0);
    `);
    if (grass) {
      // Estimate transmitted leaf light only within lawn shadows. Reuse the
      // filtered turf sample and the sun already resolved by the shadow pass.
      shader.fragmentShader = shader.fragmentShader.replace("#include <lights_fragment_end>", `
        #include <lights_fragment_end>
        #if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0
          float direct = reflectedLight.directDiffuse.g / max(diffuseColor.g, .0001);
          float shade = 1.0 - smoothstep(.14, .46, direct);
          float fleck = smoothstep(.58, .86, resolvedGrain + .24 * fineGrain);
          reflectedLight.directDiffuse += diffuseColor.rgb * vec3(1.04, 1., .74) * shade * fleck * .30;
        #endif
      `);
    }
    shader.fragmentShader = shader.fragmentShader.replace("#include <normal_fragment_maps>", `
      #include <normal_fragment_maps>
      vec3 surfaceDx = dFdx(-vViewPosition), surfaceDy = dFdy(-vViewPosition);
      vec3 surfaceR1 = cross(surfaceDy, normal), surfaceR2 = cross(normal, surfaceDx);
      float surfaceDet = dot(surfaceDx, surfaceR1);
      if (abs(surfaceDet) > 0.00000001) {
        normal = normalize(abs(surfaceDet) * normal - sign(surfaceDet) *
          (dFdx(surfaceHeight) * surfaceR1 + dFdy(surfaceHeight) * surfaceR2));
      }
    `);
  };
  material.needsUpdate = true;
  // Preserve the existing surface hook and use the same finish at every scale.
  if (kind === "foliage") applyFoliageDetail(material);
}

// PCF depth shadows treat alpha-blended panes as opaque occluders. Keep their
// reflections and received shadows, but let daylight reach the room behind.
// This is an unattenuated daylight approximation, not coloured glass caustics.
// Opaque, masked and mixed frame/pane meshes keep their structural shadows.
export function prepareMeshShadows(object) {
  const materials = Array.isArray(object.material) ? object.material : [object.material];
  const clearGlazing = materials.length > 0 && materials.every((material) =>
    material && isGlazingMaterial(material) &&
    ((material.transparent && material.opacity < 1) || material.transmission > 0) &&
    material.alphaTest === 0 && !material.alphaToCoverage
  );
  object.castShadow = !clearGlazing && !materials.some(material => material?.userData?.wireMesh);
  object.receiveShadow = true;
}

// A certified closed shell contributes only its near outward surface. Flat
// panes need both viewing directions, but never a second transparency draw.
export function prepareGlazingSides(material) {
  const side = material.userData.webClosedGlazing === true ? THREE.FrontSide : THREE.DoubleSide;
  if (material.side !== side) { material.side = side; material.needsUpdate = true; }
  if (material.transparent && (isGlazingMaterial(material) || /optics/i.test(material.name))) material.forceSinglePass = true;
}

/** Architecture has fixed local transforms; visibility, materials and parent
 * transforms remain live. Keep world-matrix propagation enabled for reparenting. */
export function prepareStaticModel(group) {
  group.traverse((object) => {
    if (object.matrixAutoUpdate) object.updateMatrix();
    object.matrixAutoUpdate = false;
  });
}

export function prepareDetailedModel(group, environmentMap = null, groundTextures = null, streetFront = null) {
  group.visible = false;
  group.traverse((object) => {
    if (!object.isMesh) return;
    prepareCrownGeometry(object);
    prepareMeshShadows(object);
    for (const material of Array.isArray(object.material) ? object.material : [object.material]) {
      prepareGlazingSides(material);
      refineMaterialFinish(material, environmentMap, streetFront);
      applySurfaceDetail(material, groundTextures, streetFront);
    }
  });
  prepareStaticModel(group);
}

export function disposeModel(group, releaseOwnedMaps = false) {
  group.removeFromParent();
  const geometries = new Set(), materials = new Set();
  group.traverse((object) => {
    if (object.geometry) geometries.add(object.geometry);
    if (object.material)
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) materials.add(material);
  });
  if (releaseOwnedMaps) {
    const textures = new Set(), images = new Set();
    for (const material of materials) for (const [key, value] of Object.entries(material)) {
      // The viewer owns the shared environment and shader-uniform ground maps.
      // GLTF surface maps belong to this model and leave with its cache entry.
      if (key !== "envMap" && value?.isTexture) textures.add(value);
    }
    for (const texture of textures) { texture.dispose(); if (texture.image) images.add(texture.image); }
    for (const bitmap of images) bitmap.close?.();
  }
  for (const geometry of geometries) geometry.dispose();
  for (const material of materials) material.dispose();
}
