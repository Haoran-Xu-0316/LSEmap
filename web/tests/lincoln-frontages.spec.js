import { test, expect } from '@playwright/test';
import { createHash } from 'node:crypto';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco from 'draco3dgltf';
import { Matrix4, Ray, Vector3 } from 'three';
import { readFile } from 'node:fs/promises';

const load = async path => JSON.parse(await readFile('dist' + path, 'utf8'));
const streetCameras = new Map(JSON.parse(await readFile('web/tools/gallery-views.json', 'utf8'))
  .filter(job => job.view && ['COW', 'LAK', 'SAR'].includes(job.code))
  .map(job => [job.name, job.view.position]));
const frames = {
  // Easting, northing, unit vector along the facade and outward orientation.
  SAR: [-83.49206543, 50.7566452, 0.91749221, 0.39775366, 1],
  COW: [-5.78949213, -3.13747549, 0.62966549, 0.77686632, 1],
  LAK: [2.62400913, 7.24290371, 0.63839853, 0.76970595, 1],
  GIV: [-7.33055544,13.6958785,.20684309,-.97837413,1],
  LCH: [-22.95680618,20.99840736,-.89837968,.43921971,-1],
  POR: [-29.148610, 25.433689, -.90132241, .43314884, -1],
  OCS: [-46.197521, 41.332600, .96160244, -.27444625, -1],
  PEL: [111.9377289, -90.8249512, -.81864852, .57429498, -1],
  STC: [-6.452974, -12.402706, -.96525401, .26131329, -1],
  SAL: [95.1958313, 110.0391693, -.911043823, -.412309557, -1],
  KSW: [-78.582413, -55.812019, .409016, -.912527, -1],
  '61A': [-40.832898, -129.292874, .918904, -.394482, -1],
  COL: [6.938534, -126.322443, .767972, -.640484, -1],
  'CKK': [-89.351227, 86.101181, -.374607, .927184, -1],
  'LRB': [33.906588, 8.892192, .761272, -.648433, -1],
  'CBG': [32.04380944, -48.37492597, -.898600533, .43876856, -1],
  'KGS': [-16.87738228, .61107939, -.641760468, -.766905189, 1],
  '49L': [-55.6672287, 60.4089813, .431357473, .902181029, 1],
  'SAW': [-59.9699707, 9.37261486, -.724542916, -.689229786, 1],
  'CON': [-16.178358, -130.222015, .985989094, .16680996, -1],
  'PAN': [69.5857544, -60.0455246, .170660406, -.985329926, 1],
  'MAR': [-2.996371, 27.184994, -.917098176, .398661431, 1],
  '5LF': [-99.020454, 245.658920, -.940434, -.339976, 1],
  '50L': [-50.666496, 50.342846, .446218, -.894924, -1],
  '51L': [-63.975208, 57.420715, .393418, -.919360, 1],
};

// Intersect decoded triangles in architectural coordinates. Material presence
// alone cannot detect a missing bar, a hidden door or an empty window opening.
function probe(document, code, variant, nodeCode = code, frame = frames[code]) {
  const node = document.getRoot().listNodes().find(node => node.getMesh() &&
    (node.getName() === nodeCode || node.getExtras().buildingCode === nodeCode));
  expect(node, variant + ' ' + code).toBeTruthy();
  const world = new Matrix4().fromArray(node.getWorldMatrix());
  const [x0, y0, ux, uy, sign] = frame;
  const triangles = [];
  const top = code === 'SAR' ? 24 : code === 'LAK' ? 19 : code === '49L' ? 10.9 : code === 'CKK' ? 8.1 : 7;
  const back = ['SAR','COW','LAK','GIV','PEL'].includes(code) ? -10.1 : ['LCH', 'POR', 'OCS', 'SAL', 'STC', 'CON', 'PAN', 'SAW', '49L', 'KGS', 'CBG', 'CKK', 'LRB', 'KSW', '61A', 'COL'].includes(code) ? -6.6 : -.35;
  for (const p of node.getMesh().listPrimitives()) {
    const attribute = p.getAttribute('POSITION');
    const positions = attribute.getArray();
    const indices = p.getIndices().getArray();
    const material = p.getMaterial().getName();
    const points = Array.from({length: attribute.getCount()}, (_,i) => {
      const v = new Vector3().fromArray(positions, i*3).applyMatrix4(world);
      const x = v.x-x0, y = -v.z-y0;
      return new Vector3(ux*x+uy*y, sign*(ux*y-uy*x), v.y);
    });
    for (let i=0; i<indices.length; i+=3) {
      const a=points[indices[i]], b=points[indices[i+1]], c=points[indices[i+2]];
      if (Math.min(a.z,b.z,c.z) > top || Math.max(a.y,b.y,c.y) < back) continue;
      triangles.push({a,b,c,material});
    }
  }
  return (x, z, finish, depth=1, direction="in") => {
    const dz = direction === 'down' ? -1 : direction === 'up' ? 1 : 0;
    const ray = new Ray(new Vector3(x,depth,z), new Vector3(0, dz ? 0 : -1, dz));
    // Check the first surface visible from the actual gallery pose. A normal
    // probe can miss a pole or rainwater pipe crossing an oblique sightline.
    let sightDistance;
    if (!dz && direction !== 'in') {
      const [wx, height, wz] = streetCameras.get(direction);
      const a = wx - x0, b = -wz - y0;
      const eye = new Vector3(ux*a+uy*b, sign*(ux*b-uy*a), height);
      sightDistance = eye.distanceTo(ray.origin);
      ray.direction.subVectors(ray.origin, eye).normalize();
      ray.origin.copy(eye);
    }
    const hit = new Vector3();
    let first = '', distance=code === 'SAR' ? 45 : ['COW','LAK','PEL','GIV'].includes(code) ? 12 : code === 'POR' ? 8 : ['SAW', 'STC', 'CBG', 'KSW', '61A', 'COL'].includes(code) ? 5 : 3;
    for (const {a,b,c,material} of triangles) {
      if (!ray.intersectTriangle(a,b,c,false,hit)) continue;
      const length = hit.distanceTo(ray.origin);
      if (length < distance) { first=material; distance=length; }
    }
    expect(first, [variant,code,x,z].join(' ')).toContain(finish);
    if (sightDistance !== undefined) {
      expect(Math.abs(distance-sightDistance), [variant, direction, x, z].join(' ')).toBeLessThan(.005);
    }
    return distance;
  };
}

function checkMarshall(doc, variant, hall = false) {
  const hit = probe(doc, 'MAR', variant, variant === 'hall-preview' ? 'MAR_INTERIOR' : 'MAR');
  // The solid return is shared with the hall. Aim behind the letters,
  // with a separate probe in the next glazed bay and at the band course.
  for (const x of [-3.6, -2.03, -.41]) {
    for (const z of [1.35, 3.70]) hit(x, z, 'MAR314_precast_panels', .32);
    hit(x, 5.79, 'MAR314_portland_stone', .32);
  }
  for (const x of [.48, 2.0, 4.05]) hit(x, 1.80, 'MAR177_ground_glass_panes', .32);
  if (hall) return;
  for (const [x, height] of [[.12, 1.49], [1.0, 1.81], [1.68, 1.6], [2.03, .14]]) {
    const distance = hit(-1.23-.925*x, .125+height, 'LSE_red_face', 2);
    expect(Math.abs(distance - .955)).toBeLessThan(.018);
  }
  // Sides return to white. Only two connected outlines occupy this street.
  hit(-1.34, 2.88, 'LSE_white_sides', .74, 'down');
  hit(.844, 4.19, 'MAR_D3_metal');
  for (let i = 0; i < 6; i++) hit(.52+1.264*i, .41, 'MAR314_precast_fins');
  hit(1.62, .42, 'MAR_D3_metal', 4.4);
  for (const [x, depth] of [[-3.8, 1.77], [-2, 1.85], [.5, 2.04], [5, 2.05], [15, 2.1], [24, 2.22]]) {
    const distance = hit(x, .35, 'Pale campus paving', depth, 'down');
    expect(Math.abs(distance - .227)).toBeLessThan(.015);
  }
}

const coopersNorth = [-54.2057724, 63.4656067, .951216936, .308522880, 1];

function checkCoopers(doc, variant) {
  const corner = probe(doc, '49L', variant);
  const north = probe(doc, '49L', variant, '49L', coopersNorth);
  // Opaque canopy, recessed door, bowed stone and the through-oculus.
  expect(corner(1.694, 1.44, 'COOPERS_black', 1.7)).toBeCloseTo(2.511, 1);
  expect(corner(1.694, 3.04, 'COOPERS_black', 1.7)).toBeCloseTo(.616, 1);
  expect(corner(1.694, 6.12, '49L312_stone')).toBeCloseTo(.657, 1);
  expect(corner(.246, 6.12, '49L312_stone')).toBeGreaterThan(.81);
  corner(1.694, 9.60, 'GLAZING_corner_glass');
  for (const i of [4,9,15,20]) {
    const angle = Math.PI*i/24;
    corner(1.694+.939*Math.cos(angle), 2.71+.65*Math.sin(angle), '49L312_lamp', 1.7);
  }
  for (const x of [1.665, 5.15]) {
    north(x, .725, '49L312_blue');
    for (const z of [1.50,2.53,5.18,6.22,8.51,9.71]) {
      expect(north(x,z,'GLAZING_street_glass')).toBeCloseTo(z===1.5||z===5.18||z===8.51 ? 1.106 : 1.059, 1);
    }
  }
  // The upper corner has two lights side by side. At the same station
  // below it there is a shutter. Check individual louvres after decimation.
  for (const z of [8.51,9.71]) north(.78,z,'GLAZING_street_glass');
  for (const x of [1.665,5.15]) {
    for (const z of [1.958,5.68,9.105]) north(x,z,'COOPERS_white');
  }
  north(.78,9.105,'COOPERS_white');
  for (const [lo,hi,stations] of [[4.63,6.73,[.78,2.53,4.21,6.01]],[8.02,10.19,[2.53,4.21,6.01]]]) {
    for (const x of stations) {
      north(x, lo+.022, '49L312_dressings');
      north(x, hi-.022, '49L312_dressings');
      for (let i=0;i<22;i++) north(x,lo+.042+(i+.5)*(hi-lo-.084)/22,'COOPERS_shutter');
    }
  }
  if (variant === 'detail') return;
  const street = probe(doc, '49L', variant, 'SITE', coopersNorth);
  for (const [x,d] of [[1.53,1.77],[2.85,2.12],[4.12,2.01],[5.32,.082],[6.713,2.23]]) {
    expect(street(x,.324,'slab_footway_courses',d, 'down')).toBeCloseTo(.30, 2);
  }
  street(2.25,.4,'slab_flush_edge_courses',2.576, 'down');
  street(6.45,1.27,'SITE_V47_iron',1.85);
  street(6.45,4.32,'49L312_plate',1.85);
}

function checkKingsChambers(doc, variant) {
  const hit = probe(doc, 'KGS', variant);
  // Measured along the facade normal. The curved plate returns towards
  // the street on both sides of the recessed timber leaves.
  for (const side of [-1, 1]) {
    const pane = (x,z) => hit(side*x,z,'KGS361_curved_plate_glass');
    expect(pane(.31,1.9)).toBeCloseTo(1.793, 1);
    expect(pane(.31,2.83)).toBeCloseTo(1.789, 1);
    expect(pane(1.21,2.18)).toBeCloseTo(1.532, 1);
    expect(pane(1.52,2.18)).toBeCloseTo(1.184, 1);
    expect(hit(side*.31,.81,'KGS361_painted_oak')).toBeCloseTo(1.745,1);
    expect(hit(side*.051,1.75,'KGS361_gold_leaf')).toBeCloseTo(1.641,1);
    hit(side*.945,2.23,'KGS324_warm_grey_granite_stone');
    hit(side*1.11,.61,'KGS324_polished_red_brown_granite_stone');
  }
  expect(hit(.015,3.2,'KGS361_green_mosaic')).toBeCloseTo(1.908,1);
  expect(hit(.07,4.43,'KGS361_gold_leaf')).toBeCloseTo(1.223,1);
  expect(hit(.02,.14,'KGS324_worn_pale_granite_steps_stone')).toBeCloseTo(.284,1);
  expect(hit(.02,.08,'KGS324_worn_pale_granite_steps_stone')).toBeCloseTo(.055,1);
  const glass = doc.getRoot().listMaterials().find(m => m.getName().includes('KGS361_curved_plate_glass'));
  expect(glass.getAlphaMode()).toBe('BLEND');
  expect(glass.getAlpha()).toBeCloseTo(.285,3);
  expect(glass.getExtras().webClosedGlazing).toBe(true);
}

function checkCentre(doc, variant) {
  const hit = probe(doc, 'CBG', variant);
  // Start below the diagonals, at the outer edge of the canopy. If the
  // former flat curtain wall returns these rays will hit it before the doors.
  for (const side of [-1, 1]) {
    expect(hit(side*3.30, 1.75, 'CBG362_clear_entry_glass', 0)).toBeCloseTo(3.984, 1);
    expect(hit(side*.83, 3.07, 'CBG362_clear_entry_glass', 0)).toBeCloseTo(3.99, 1);
    expect(hit(side*4.464, .497, 'CBG362_satin_steel', 0)).toBeCloseTo(2.311, 1);
    expect(hit(side*1.09, 1.82, 'CBG362_clear_entry_glass', 0)).toBeCloseTo(3.94, 1);
    expect(hit(side*3.31, 1, 'CBG362_stone_pavers', -2.46, 'down')).toBeCloseTo(.95, 2);
    expect(hit(side*3.31, 1, 'CBG362_ribbed_mat', -4.57, 'down')).toBeCloseTo(.941, 2);
  }
  expect(hit(0, 1.8, 'CBG362_satin_steel', 0)).toBeCloseTo(3.922, 1);
  // From the square the continuous steel lip masks the red lining.
  expect(hit(2.35, 3.903, 'CBG362_satin_steel')).toBeCloseTo(.668, 1);
  expect(hit(1.41, .5, 'CBG362_red_soffit', -1.727, 'up')).toBeCloseTo(3.391, 2);
  const glass = doc.getRoot().listMaterials().find(m => m.getName().includes('CBG362_clear_entry_glass'));
  expect(glass.getAlphaMode()).toBe('BLEND');
  expect(glass.getAlpha()).toBeCloseTo(.205, 3);
  expect(glass.getExtras().webClosedGlazing).toBe(true);
}

function checkLibrary(hit) {
  // A stack of three low steps used to occupy the whole width. Verify the
  // grade on actual decoded faces, including where the old nosings stood.
  for (const x of [-2.36, .12, 2.36]) {
    for (let i = 0; i < 72; i++) {
      // Sample the clear approach up to the 51 mm metal sill.
      const out = 7.27 - i * (7.27 - .24) / 71;
      const height = 1 - hit(x, 1, 'SITE_V47_slab_2_Watkins', out, 'down');
      const expected = Math.min(.332, .053 + (7.30-out)*.279/5.90);
      expect(Math.abs(height-expected), 'Watkins approach at '+out).toBeLessThan(.003);
    }
    expect(hit(x, 1, 'ATRIA_aluminium', .20, 'down')).toBeCloseTo(.656, 2);
  }
  for (const x of [-2.1, -1.1, .13, 1.1, 2.1]) {
    expect(hit(x, 1.61, 'LRB233_entry_dielectric_4')).toBeCloseTo(1, 2);
  }
  for (const x of [-.52,.52]) {
    expect(hit(x, 1.5, 'LRB363_glass', -.05)).toBeCloseTo(2.59, 2);
    expect(hit(x, 1, 'LRB363_ribbed_mat', -1.3, 'down')).toBeCloseTo(.658, 2);
  }
  for (const x of [-.94,0,.94]) {
    expect(hit(x, 1.5, 'graphite_frames', -.05)).toBeCloseTo(2.54, 2);
  }
}

function checkLincolnFields(hit) {
  for (const x of [-3.5,3.5]) {
    expect(hit(x, 6.52, 'CKK316_neutral_vision_glass')).toBeCloseTo(1, 2);
    expect(hit(x, 7.84, 'CKK363_linen', -.04)).toBeCloseTo(.092, 2);
    expect(hit(x, 6.27, 'CKK363_reveal', -.04)).toBeCloseTo(.744, 2);
  }
  expect(hit(.37, 1.67, 'CKK363_reveal', -.04)).toBeCloseTo(1.988, 2);
  expect(hit(.37, 3.739, 'CKK363_light', -.04)).toBeCloseTo(1.89, 2);
}

function checkKingsway(hit) {
  for (const x of [-3.12, 3.12]) {
    for (const z of [1.83, 4.24]) expect(hit(x, z, 'KSW364_glass')).toBeCloseTo(1.199, 2);
  }
  expect(hit(-3.12, 1.83, 'KSW364_blind', -.25)).toBeCloseTo(.179, 2);
  expect(hit(3.12, 1.8, 'KSW364_shadow', -.25)).toBeCloseTo(1.12, 2);
  expect(hit(-.38, 1.87, 'KSW364_field')).toBeCloseTo(1.024, 2);
  // The open leaf leaves an unobstructed view of the inner door.
  expect(hit(.39, 1.67, 'KSW364_reveal')).toBeCloseTo(3.228, 2);
  hit(-.794, 4.13, 'KSW_D3_LSE_red');
  hit(-1.471, 3.557, 'KSW_D3_entrance_blue_light_bracket');
  const stone = 'neutral_portland_stone';
  expect(hit(1.27, .123, stone)).toBeCloseTo(.605, 2);
  for (const [depth, height] of [[.12, .245], [.30, .098]]) {
    expect(hit(.1, 1, stone, depth, 'down')).toBeCloseTo(1-height, 2);
  }
}

function checkAldwych(hit) {
  for (const [height, xs] of [[1.34, [-2, -.65, .65, 2]], [2.68, [-1.7, 0, 1.7]]]) {
    for (const x of xs) expect(hit(x, height, 'ALD302_clear_neutral_glazing')).toBeCloseTo(1.266, 2);
  }
  for (const x of [-.14, .14]) expect(hit(x, 1.33, '61A364_alloy')).toBeCloseTo(1.156, 2);
  expect(hit(-1.2, 1.43, '61A364_walnut', -.31)).toBeCloseTo(1.698, 2);
  expect(hit(1.7, .76, '61A364_travertine', -.31)).toBeCloseTo(1.08, 2);
  expect(hit(.14, 1, '61A364_upholstery', -1, 'down')).toBeCloseTo(.952, 2);
}

function checkGarrick(hit) {
  for (const side of [-1, 1]) {
    const x = .64 * side;
    expect(hit(x, 1.1, 'COL364_garrick_glass')).toBeCloseTo(1.373, 2);
    expect(hit(x, 1.1, 'COL364_brick', -.5)).toBeCloseTo(3.18, 2);
    expect(hit(x, 1, 'COL364_floor', -.73, 'down')).toBeCloseTo(.937, 2);
    expect(hit(1.273 * side, 1.45, 'COL364_oak', -2.4, 'down')).toBeCloseTo(.606, 2);
  }
  expect(hit(.2, 3.23, 'COL364_lamp', -.5)).toBeCloseTo(.541, 2);
}

function checkShopMap(doc, code, variant, name, digest) {
  const node = doc.getRoot().listNodes().find(n => n.getMesh() &&
    (n.getName() === code || n.getExtras().buildingCode === code));
  const mapped = node.getMesh().listPrimitives().filter(p => p.getMaterial().getName().endsWith(name));
  expect(mapped.length, variant + ' ' + name).toBeGreaterThan(0);
  for (const primitive of mapped) {
    const image = primitive.getMaterial().getBaseColorTexture().getImage();
    expect(image.length).toBeLessThan(20000);
    expect(createHash('sha256').update(image).digest('hex')).toBe(digest);
    const uv = primitive.getAttribute('TEXCOORD_0');
    expect(uv.getCount()).toBe(primitive.getAttribute('POSITION').getCount());
    const values = uv.getArray();
    expect(Math.max(...values) - Math.min(...values)).toBeGreaterThan(.9);
  }
}

function checkSardinia(doc, variant) {
  const hit = probe(doc,'SAR',variant);
  // The second Draco pass removes zero-area triangles from the original stone.
  // Compare the decoded area and all non-degenerate faces, including the arch reveals.
  const node = doc.getRoot().listNodes().find(n => n.getMesh() &&
    (n.getName()==='SAR' || n.getExtras().buildingCode==='SAR'));
  const stone = node.getMesh().listPrimitives().find(p => p.getMaterial().getName().endsWith('_SAR_V119_stone'));
  const vertices=stone.getAttribute('POSITION').getArray(), indices=stone.getIndices().getArray();
  const a=new Vector3(), b=new Vector3(), c=new Vector3();
  let faces=0, area=0;
  for (let i=0; i<indices.length; i+=3) {
    a.fromArray(vertices,3*indices[i]);
    b.fromArray(vertices,3*indices[i+1]);
    c.fromArray(vertices,3*indices[i+2]);
    const triangle=b.sub(a).cross(c.sub(a)).length()/2;
    if (triangle>1e-12) faces++;
    area+=triangle;
  }
  expect(faces, variant).toBe(2404);
  expect(area, variant).toBeCloseTo(292.48263, 3);
  // A centreline reflection alone misses the upper panes, privacy screen and window head.
  for (let bay=-2; bay<=2; bay++) {
    const x=bay*3.8935;
    for (const z of [5.16,9.35,13.34,16.96,20.36]) {
      expect(hit(x+.174,z,'SAR369_sash_glass')).toBeCloseTo(1.0625,2);
      expect(hit(x+.174,z,'SAR369_print',-.12)).toBeCloseTo(.775,2);
    }
    expect(hit(x+.125,15.551,'SAR369_bathstone')).toBeCloseTo(.639,2);
    if (!bay) continue;
    expect(hit(x+.179,2.061,'SAR369_sash_glass')).toBeCloseTo(1.0625,2);
    expect(hit(x+.179,2.061,'SAR369_print',-.103)).toBeCloseTo(.012,2);
    expect(hit(x+.182,2.07,'SAR369_oak',-.714,'down')).toBeCloseTo(.627,2);
  }
  for (const x of [-8.97,-3.2,.12,5.58,8.97]) {
    expect(hit(x,7.232,'SAR369_print')).toBeCloseTo(Math.abs(x)>8 ? .598 : .607,2);
  }
  for (const x of [-1.416,1.416]) {
    expect(hit(x,1.616,'SAR369_print')).toBeCloseTo(.897,2);
  }
  for (const x of [-8.614,-7.427,-6.24,-5.053]) hit(x,1.19,'SAR369_iron',4.41,'down');
  expect(hit(.38,1.12,'SAR369_print',4.315,'down')).toBeCloseTo(1.068,2);
  expect(hit(.027,1.12,'SAR369_kerb',4.931,'down')).toBeCloseTo(1.074,2);
  expect(hit(.027,1.12,'SAR369_print',2.792,'down')).toBeCloseTo(1.083,2);
  expect(hit(.014,1.12,'SAR369_flags',1.52,'down')).toBeCloseTo(1.122,2);
  hit(-1.416,1.632,'SAR369_print',.103,'sar-windows');
  hit(1.416,1.632,'SAR369_print',.103,'sar-windows');
  hit(.117,-.025,'SAR298_smoked_pavement_glass',.397,'sar-approach');
  hit(-3.71,2.081,'SAR369_sash_glass',-.0625,'sar-arched-window');
  hit(-.113,15.551,'SAR369_bathstone',.361,'sar-sashes');
  hit(5.16,7.21,'SAR369_print',.393,'sar-exterior');
  hit(5.634,7.231,'SAR369_print',.393,'sar-lettering');
  hit(-5.642,.037,'SAR369_print',2.706,'sar-street');
  checkShopMap(doc,'SAR',variant,'SAR369_print',
    '9ce2fdec9b9980966224b5cb3cd67fcad64f8bd2e77bcdf6a37e825619358c60');
}

function checkCowdray(doc, variant) {
  const hit = probe(doc,'COW',variant);
  const entry = probe(doc,'COW',variant,'COW',[-5.39033842, -5.01773787, -0.20765863, 0.97820139, 1]);
  const lane = probe(doc,'COW',variant,'COW',[27.80905914, -14.18533325, -0.97619724, 0.21688481, 1]);
  // Walk from the lane to the retained three steps and the second door.
  for (let i=0; i<16; i++) {
    expect(lane(1.2+2.04*i,1.12,'COW368_pavement',.728,'down')).toBeCloseTo(1.081,2);
  }
  expect(entry(0,1.12,'COW368_pavement',1.82,'down')).toBeCloseTo(1.081,2);
  for (const [depth,distance] of [[.56,.55],[.75,.7],[1.05,.85]]) {
    expect(entry(0,1,'COW_V118_stone',depth,'down')).toBeCloseTo(distance,2);
  }
  expect(entry(.18,2.231,'COW368_glass',-.42)).toBeCloseTo(1.496,2);
  entry(-1.12,2.09,'COW368_print',.569,'cow-entrance');
  entry(-1.12,2.09,'COW368_print',.569,'cow-entrance-fanlight');
  expect(entry(-1.12,2.09,'COW368_print')).toBeCloseTo(.431,2);
  expect(entry(-1.12,1.25,'COW368_print')).toBeCloseTo(.457,2);
  expect(entry(.147,2.244,'COW368_glass')).toBeCloseTo(1.063,2);
  expect(entry(.128,3.492,'COW368_fan')).toBeCloseTo(1.075,2);
  // The near bay is now an arch, not a second full-width bow.
  for (const x of [.874,1.324,1.664]) {
    hit(x,2.08,'COW368_glass',-.101,'cow-portugal-arch');
  }
  expect(hit(1.37,2.025,'COW368_glass')).toBeCloseTo(1.101,2);
  expect(hit(1.37,2.025,'COW368_print',-.16)).toBeCloseTo(.127,2);
  expect(hit(1.31,3.89,'COW368_brick')).toBeCloseTo(.967,2);
  expect(hit(1.1,.751,'COW368_stone')).toBeCloseTo(.764,2);
  expect(hit(6.28,1.238,'COW333_neutral_closed_glazing')).toBeCloseTo(.6077,2);
  expect(hit(6.28,1.238,'COW368_print',-.06)).toBeCloseTo(.127,2);
  for (let i=0; i<17; i++) {
    expect(hit(.5+.75*i,1.12,'COW368_pavement',.827,'down')).toBeCloseTo(1.081,2);
  }
  // Test kerbs and both painted lines on all three interconnected runs.
  for (const [face,x,edge] of [[lane,23,1.174],[entry,0,2.53],[hit,6.87,2.05]]) {
    expect(face(x,1,'COW368_kerb',edge-.067,'down')).toBeCloseTo(.957,2);
    for (const offset of [.091,.206]) {
      expect(face(x,1,'COW368_paint',edge+offset,'down')).toBeCloseTo(.969,2);
    }
  }
  expect(hit(10.946,1.2,'COW368_iron',1.671,'down')).toBeCloseTo(.338,2);
  expect(hit(.33,2.52,'COW368_print',2.3)).toBeCloseTo(.49,2);
  checkShopMap(doc,'COW',variant,'COW368_print',
    '75a81deab4ee276af2e27c04622348c23df82a8b408f6e1594c6a04cad12984f');
}

function checkLakatos(doc, variant) {
  const hit = probe(doc,'LAK',variant);
  const plaza = probe(doc,'LAK',variant,'LAK',[7.97614431, 13.69587994, 0.78075987, -0.6248312, 1]);
  expect(hit(4.12,.793,'LAK368_teal',-.045)).toBeCloseTo(.048,2);
  for (const x of [2.815,5.56]) {
    expect(hit(x,2.106,'LAK368_print',-.07)).toBeCloseTo(.177,2);
  }
  expect(hit(4.41,4.25,'LAK368_stone')).toBeCloseTo(.79,2);
  // Check both edges of the plate, not just one visible sliver beside the pipe.
  for (const x of [.078,.18,.284]) {
    hit(x,1.723,'LAK368_print',.278,'lak-west-door');
    hit(x,1.723,'LAK368_print',.278,'lakatos-portugal-office-front');
    expect(hit(x,1.723,'LAK368_print')).toBeCloseTo(.722,2);
  }
  expect(hit(.183,1.19,'LAK368_night')).toBeCloseTo(.735,2);
  hit(.4,1.723,'LAK13_metal');
  expect(hit(4.21,2,'LAK368_oak',-1.692,'down')).toBeCloseTo(1.153,2);
  for (const x of [1.295,6.851]) {
    expect(hit(x,1.64,'LAK368_plaster',-.62)).toBeCloseTo(1.505,2);
  }
  for (const x of [3.185,5.258]) {
    expect(hit(x,1.2,'LAK368_iron',1.832,'down')).toBeCloseTo(.331,2);
  }
  expect(hit(7.881,2.642,'LAK368_print',2.73)).toBeCloseTo(.481,2);
  expect(plaza(10.002,16.91,'LAK368_shield',.843)).toBeCloseTo(.34,2);
  expect(plaza(9.989,17.343,'LAK368_metal',.843)).toBeCloseTo(.312,2);
  // The vertical iron strip crosses the lamp at its centreline.
  expect(plaza(3.842,3.855,'LAK368_iron',2.22)).toBeCloseTo(.35,2);
  plaza(3.918,3.855,'LAK368_light',2.22);
  checkShopMap(doc,'LAK',variant,'LAK368_print',
    '5fb720a174c7b733d6fc2367840153d658ba1db9c787f04c7dfbaa7028a01f9c');
}

function checkGeorge(doc, variant) {
  const corner = probe(doc,'GIV',variant);
  const portugal = probe(doc,'GIV',variant,'GIV',[-7.0459433,12.3496542,-.63218874,-.77481443,1]);
  const portsmouth = probe(doc,'GIV',variant,'GIV',[-15.3895121,18.7113018,.90433932,-.42681424,1]);
  // The eight panes stay in their original rebates. No black backing may
  // block the line from the corner window to the bar beyond the tables.
  for (const [face, length, count] of [[portsmouth,8.596712,3],[portugal,8.982404,4]]) {
    for (let i=0; i<count; i++) {
      const x = .075+(i+.5)*(length-.15)/count+.31;
      expect(face(x,1.61,'GIV367_alehouse_glass')).toBeCloseTo(1.103,2);
    }
  }
  expect(corner(.38,1.61,'GIV367_alehouse_glass')).toBeCloseTo(1.103,2);
  expect(corner(.38,1.61,'GIV367_gantry',-.2)).toBeCloseTo(6.986,2);
  expect(corner(.38,.974,'GIV367_mustard',-.12)).toBeCloseTo(.025,2);
  expect(corner(.39,2,'GIV367_panel',-3.42,'down')).toBeCloseTo(.834,2);
  expect(corner(-.38,1.63,'GIV367_oak',-1.83,'down')).toBeCloseTo(1.553,2);
  expect(corner(.18,2.705,'GIV367_opal',-.26)).toBeCloseTo(.5025,2);
  for (const x of [3.39,7.809]) {
    expect(portugal(x,1,'GIV367_step',.206,'down')).toBeCloseTo(.922,2);
  }
  for (const depth of [.33,.86]) {
    for (let i=0; i<11; i++) {
      expect(portugal(.4+i*.816,1.2,'GIV367_stone',depth,'down')).toBeCloseTo(1.139,2);
    }
  }
  for (let i=0; i<3; i++) {
    expect(portugal(-.864+i*.946,1.13,'GIV367_iron',1.094,'down')).toBeCloseTo(.15,2);
  }
  for (const y of [1.798,1.906]) {
    expect(portugal(5.8,1,'GIV367_line',y,'down')).toBeCloseTo(.971,2);
  }
  // Both splayed walls must clear the nearest point of the table tops.
  expect(portsmouth(6.295,1.16,'GIV367_oak',-.752,'down')).toBeCloseTo(.332,2);
  expect(portugal(2.264,1.16,'GIV367_oak',-.755,'down')).toBeCloseTo(.332,2);
  checkShopMap(doc,'GIV',variant,'GIV367_gantry',
    '936bf2085fefc58bded5fbeeebd44499d5a56982cafd6a3a755759d748ce4f3c');
}

function checkChambers(hit, doc, variant) {
  // Locate all three entrance bays relative to the original door saddle.
  expect(hit(-.314,1.69,'LCH367_door_glass',.39)).toBeCloseTo(.411,2);
  expect(hit(.40,1.16,'LCH367_brass',.39)).toBeCloseTo(.319,2);
  for (const x of [-.51,.51]) {
    expect(hit(x,1.58,'LCH367_mahogany',.5)).toBeCloseTo(.469,2);
  }
  for (let i=0; i<9; i++) {
    expect(hit(-.58,2.087,'LCH367_tread',-1.324-i*.26,'down')).toBeCloseTo(1.972-(i+1)*.173,2);
  }
  for (const x of [-5.051,3.035]) {
    expect(hit(x,1.638,'LCH367_shop_glass',2)).toBeCloseTo(.735,2);
  }
  expect(hit(3.035,1.54,'LCH367_scarlet',1.19)).toBeCloseTo(.247,2);
  expect(hit(-3.452,2,'LCH367_rail',-1.382,'down')).toBeCloseTo(.518,2);
  expect(hit(-3.88,2,'LCH367_ivory',-1.382,'down')).toBeCloseTo(1.034,2);
  for (const x of [-6.42,-5.44,-4.02]) {
    expect(hit(x,.94,'LCH367_sienna',.586,'down')).toBeCloseTo(.135,2);
  }
  expect(hit(-5.69,1.76,'LCH367_displays',-2.06)).toBeCloseTo(1.916,2);
  expect(hit(3.79,1.76,'LCH367_displays',-2.0)).toBeCloseTo(1.429,2);
  checkShopMap(doc,'LCH',variant,'LCH367_displays',
    'f0a1886e0571d049ed33e92d3b70ebbdd1f579e8fad7fbfdf32229e795fb7af8');
  const entrance = hit(-1.391,.985,'LCH367_oak',.365,'down');
  const mosaic = hit(-1.391,.985,'LCH12_tile_green',.976,'down');
  expect(entrance).toBeCloseTo(.904,2);
  expect(mosaic).toBeCloseTo(.910,2);
}

function checkPortsmouth(doc, variant) {
  const main = probe(doc, 'POR', variant);
  const corner = probe(doc, 'POR', variant, 'POR', [-33.501103,27.525368,-.92869267,-.37085027,-1]);
  const side = probe(doc, 'POR', variant, 'POR', [-35.562822,26.702072,-.33876113,-.94087241,-1]);
  // Check the left display, the rack behind it, and the open corner sightline.
  expect(main(.8,1.47,'POR366_display_glass')).toBeCloseTo(1.1375,2);
  expect(main(.8,1.47,'POR366_bindings',-.4)).toBeCloseTo(4.218,2);
  expect(corner(1.11,1.63,'POR366_bindings')).toBeGreaterThan(6);
  expect(corner(1.11,1,'POR366_mat',-.82,'down')).toBeCloseTo(.921,2);
  for(const x of [.71,3.9]) {
    expect(main(x,.32,'POR366_bindings')).toBeCloseTo(.189,2);
    for(const dx of [-.359,.359]) {
      expect(main(x+dx,0,'POR366_track',.65,'up')).toBeCloseTo(.05,2);
    }
  }
  expect(side(2.87,1.5,'POR366_olive')).toBeCloseTo(1.07,2);
  expect(side(2.87,.74,'POR338_stone',.091,'down')).toBeCloseTo(.566,2);
  checkShopMap(doc,'POR',variant,'POR366_bindings',
    '0f6c8a43554f6ae371b1db8ae36080956925204239ed3054acdcb0fe5fb19b8a');
}

function checkCuriosity(doc, variant) {
  const hit = probe(doc, 'OCS', variant);
  for(const x of [1.86,2.47,3.3,4.19]) {
    for(const z of [1.16,1.81]) {
      expect(hit(x,z,'OCS366_exhibition_glass')).toBeCloseTo(.9725,2);
      expect(hit(x,z,'OCS366_interpretation',-.012)).toBeCloseTo(.0535,2);
    }
  }
  expect(hit(6.21,1.81,'OCS366_recess',-.012)).toBeCloseTo(.753,2);
  for(const x of [.78,5.17]) {
    expect(hit(x,1,'OCS_D3_stone_threshold',.142,'down')).toBeCloseTo(.782,2);
    expect(hit(x,.1,'OCS366_foot',.142,'down')).toBeCloseTo(.06,2);
  }
  // Sample the centre of a crossbar and the exposed channel between bars.
  const bar = hit(3.295,1,'OCS366_bar',1.3265,'down');
  const bed = hit(3.295,1,'OCS366_iron',1.3425,'down');
  expect(bar).toBeCloseTo(.938,2);
  expect(bed).toBeCloseTo(.942,2);
  expect(bed - bar).toBeCloseTo(.004,3);
  expect(hit(6.73,1,'OCS366_flag',.47,'down')).toBeCloseTo(.938,2);
  checkShopMap(doc,'OCS',variant,'OCS366_interpretation',
    '5590d146bbf0aeedbc398fce444601875e94b8fdaa417c8cd286df5fafe5ab86');
}

function checkPethick(hit) {
  // Sight line through the open side door to the lift. A legacy opaque
  // backing used to end this ray less than 15 cm behind the threshold.
  expect(hit(.35, 1.44, 'PEL365_alloy')).toBeCloseTo(10.855, 2);
  expect(hit(.4, 1.44, 'PEL365_trim')).toBeCloseTo(10.85, 2);
  expect(hit(2.4, .48, 'PEL365_oak', -.5)).toBeCloseTo(2.964, 1);
  expect(hit(1.84, 1.55, 'PEL365_door_glass')).toBeCloseTo(.893, 2);
  // Probe the leading stile, then look just past the angled blade at the hub.
  expect(hit(-1.09, 1.57, 'PEL365_trim')).toBeCloseTo(.325, 2);
  expect(hit(-1.077, 1.57, 'PEL365_alloy')).toBeCloseTo(1.045, 2);
  hit(-1.75, 1.69, 'PEL365_drum_glass');
  for (const x of [-3.14, 3.14]) expect(hit(x, 1.5, 'PEL365_cladding')).toBeCloseTo(.974, 2);
  for (const x of [-1.07, .4, 1.46]) {
    expect(hit(x, 1, 'PEL365_limestone', 2.33, 'down')).toBeCloseTo(.937, 2);
  }
}

function checkClements(hit) {
  expect(hit(.36, 1.68, 'STC294_neutral_clear_glass')).toBeCloseTo(1.447, 2);
  expect(hit(.36, .87, 'STC294_smoked_lower_glass')).toBeCloseTo(1.447, 2);
  expect(hit(.64, 1.62, 'STC365_notice', -.65)).toBeCloseTo(3.969, 2);
  expect(hit(.52, 1, 'STC365_mat', -1, 'down')).toBeCloseTo(.861, 2);
  expect(hit(-1.21, .33, 'STC365_trim')).toBeCloseTo(1.013, 2);
}

function checkLewis(hit) {
  expect(hit(.72, 1.43, 'SAL293_low_iron_door_glass', 4)).toBeCloseTo(1.175, 2);
  expect(hit(-.84, .53, 'SAL365_gate_glass')).toBeCloseTo(.595, 2);
  expect(hit(1.57, 1.86, 'SAL365_counter', -1.22, 'down')).toBeCloseTo(.75, 2);
  expect(hit(-.67, 1, 'SAL365_limestone', 4.4, 'down')).toBeCloseTo(.934, 2);
  expect(hit(2.552, 1.38, 'SAL365_brick', 7)).toBeCloseTo(.82, 2);
}

function checkFrontage(doc, code, variant) {
  if (code === 'SAR') return checkSardinia(doc, variant);
  if (code === 'COW') return checkCowdray(doc, variant);
  if (code === 'LAK') return checkLakatos(doc, variant);
  if (code === 'GIV') return checkGeorge(doc, variant);
  if (code === 'POR') return checkPortsmouth(doc, variant);
  if (code === 'OCS') return checkCuriosity(doc, variant);
  if (code === 'CBG') return checkCentre(doc, variant);
  if (code === 'KGS') return checkKingsChambers(doc, variant);
  if (code === '49L') return checkCoopers(doc, variant);
  if (code === 'MAR') return checkMarshall(doc, variant);
  const hit = probe(doc, code, variant);
  if (code === 'LCH') return checkChambers(hit, doc, variant);
  if (code === 'PEL') return checkPethick(hit);
  if (code === 'STC') return checkClements(hit);
  if (code === 'SAL') return checkLewis(hit);
  if (code === 'KSW') return checkKingsway(hit);
  if (code === '61A') return checkAldwych(hit);
  if (code === 'COL') return checkGarrick(hit);
  if (code === 'LRB') return checkLibrary(hit);
  if (code === 'CKK') return checkLincolnFields(hit);
  if (code === 'SAW') {
    expect(hit(-6.6, .84, 'SAW_V82_jatoba', -.4)).toBeCloseTo(1.01, 2);
    expect(hit(-2.48, 4.46, 'ATRIA_aluminium', -.4)).toBeCloseTo(.271, 2);
    expect(hit(-7.42, 2.9, 'SAW363_linear', -1.90, 'up')).toBeCloseTo(.469, 2);
    // Look through the opening at the former central mullion. A leftover
    // pane, seal or timber strip catches these rays before the inner wall.
    for (const x of [-5.03, -4.92, -4.78, -4.66]) {
      for (const z of [.41, 1.48, 2.47]) {
        expect(hit(x, z, 'SAW_V82_seal', .85)).toBeCloseTo(4.12, 1);
      }
    }
    for (const [x,z,depth] of [[-4.22,1.75,1.139], [-4.65,3.1,1.148], [-5.28,1.75,.701]]) {
      expect(hit(x,z,'SAW292_Sheffield_entrance_glazing_clear')).toBeCloseTo(depth,1);
    }
    expect(hit(-4.81,.6,'CON208_neutral_gray_granite',.24, 'down')).toBeCloseTo(.527,1);
    expect(hit(-4.81,.7,'PAN201_R226_cushion',-1.6, 'down')).toBeCloseTo(.628,1);
    hit(-4.64,2.78,'SAW_V82_jatoba');
    // The arms fan out toward four different rafters.
    for (const x of [-8.26, -7.62, -3.14, -2.43]) hit(x,1.37,'SAW_NEXT_D2_steel_red',2.4);
  } else if (code === 'CON') {
    // The centre stays open through the wood leaves to the inner glazing.
    for (const sign of [-1, 1]) {
      expect(hit(sign * .95, 1.52, 'GIV304_RETREAT_bar_wood')).toBeCloseTo(.177, 1);
      expect(hit(sign * .55, 1.75, 'CON_EXTERIOR180_inner_door_glass', -.3)).toBeCloseTo(2.457, 1);
      hit(sign * .36, 3.41, 'CON_EXTERIOR180_fanlight_glass');
      hit(sign * 1.25, 2.4, 'CON208_neutral_gray_granite');
    }
    hit(0, 3.375, 'HIST19_gold');
    hit(-1.24, 1.62, 'PAN201_R226_darkframe');
    expect(hit(.3, 1.8, 'PAN201_R226_cushion', -1.37, 'down')).toBeCloseTo(1.674, 1);
    expect(hit(-.43, 1.2, 'OLD174_foyer_red', -2.99)).toBeCloseTo(2.214, 1);
  } else if (code === 'PAN') {
    // Check both drum heads and the physical transoms. The room visible
    // through the doors must be the lobby, not the far side of the tower.
    for (const x of [5.15, 8.30]) {
      expect(hit(x, 3.53, 'PAN166_entry_reflective_clear_glass')).toBeCloseTo(1.136, 1);
      expect(hit(x, 3.27, 'PAN_V88_dark_door_frame')).toBeCloseTo(.58, 1);
      expect(hit(x, .14, 'PAN_V88_dark_door_frame')).toBeCloseTo(.58, 1);
    }
    expect(hit(1.97, 1.81, 'PAN166_entry_reflective_clear_glass')).toBeCloseTo(1.125, 1);
    expect(hit(2.45, .81, 'PAN_D3_red', -3.02)).toBeCloseTo(1.30, 1);
    expect(hit(2.45, 1.127, 'MAR_V48_LSE_white_sides', -3.02)).toBeCloseTo(1.228, 1);
    expect(hit(5.6, 1.7, 'PAN201_R226_carpetA', -3.06, 'down')).toBeCloseTo(1.607, 1);
    hit(10.61, 4.32, 'PAN_D3_red');
    // Sample lettering from both ends of the name and all three logo strokes.
    for (const x of [4.68, 4.80, 10.00, 10.37]) hit(x, 4.16, 'PAN_D3_dark');
    for (const x of [10.707, 10.758, 10.906]) hit(x, 4.19, 'MAR_V48_LSE_white_sides');
  } else if (code === '5LF') {
    for (const x of [2.151,3.896]) hit(x,1.88,'5LF_black');
    for (const x of [1.546,3.367,5.188]) hit(x,4.50,'5LF_black');
    hit(5.80,1.36,'5LF_black',2.48);
    hit(2,.18,'5LF_white',2.48);
    for (let i=0; i<5; i++) {
      const distance=hit(5.72,1.18,'5LF_slate',1.63-.28*i, 'down');
      expect(1.18-distance).toBeCloseTo(.16+.17*i,2);
    }
  } else if (code === '50L') {
    for (const x of [-.31,.33]) {
      hit(x,.293,'V72_panel');
      hit(x,.324,'V72_iron');
      hit(x,.525,'315_panel');
    }
    hit(.29,.74,'V72_step',.14, 'down');
  } else {
    for (const centre of [1.33465,4.00396]) {
      for (const dx of [-.516,0,.516]) {
        for (const z of [4.54,5.04,5.56,6.05]) hit(centre+dx,z,'INFILL_glass');
      }
      for (const dx of [-.258,.258]) hit(centre+dx,5.02,'INFILL_frame');
      for (const z of [4.7933,5.8067]) hit(centre,z,'INFILL_frame');
      hit(centre,6.59,'INFILL_stone');
      expect(hit(centre+.389,6.51,'INFILL_red')).toBeLessThan(.96);
    }
  }
}

test('Kingsway, Aldwych, Lincoln’s Inn Fields, Clement’s Inn, Sheffield Street, Portugal Street, Sardinia Street and Portsmouth Street details survive desktop, mobile and individual GLB compression', async () => {
  test.setTimeout(90000);
  const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({'draco3d.decoder':await draco.createDecoderModule()});
  const catalogue = await load('/models/catalogue.json');
  const mobile = await load('/models/mobile-campus.json');
  for (const url of ['/models/campus.glb',mobile.url]) {
    const doc=await io.read('dist'+url);
    // PAN used to retain a named but empty frame batch after pruning.
    const meshes=doc.getRoot().listMeshes();
    const empty=meshes.flatMap(mesh=>mesh.listPrimitives().filter(p=>
      !p.getAttribute('POSITION')?.getCount() || !p.getIndices()?.getCount()
    ).map(p=>[mesh.getName(),p.getMaterial()?.getName()]));
    expect(empty,url).toEqual([]);
    for (const code of Object.keys(frames)) checkFrontage(doc,code,url);
  }
  for (const code of Object.keys(frames)) {
    const {detailedExterior, detailedInterior} = catalogue.buildings.find(b=>b.code===code);
    checkFrontage(await io.read('dist'+detailedExterior.url),code,'detail');
    if (code === 'SAL') {
      const preview = await io.read('dist/models/sal-interior.glb');
      checkLewis(probe(preview, code, 'pavilion-preview', 'SAL_INTERIOR'));
      checkLewis(probe(await io.read('dist'+detailedInterior.url), code, 'pavilion'));
    }
    if (code === 'MAR') {
      checkMarshall(await io.read('dist/models/mar-interior.glb'), 'hall-preview', true);
      checkMarshall(await io.read('dist'+detailedInterior.url), 'hall', true);
    }
  }
});

test('new street views open from the building panel and retain the 5LF bedroom', async ({ page }) => {
  test.setTimeout(110000);
  const errors = [];
  page.on('pageerror',e => errors.push(e.message));
  await page.goto('/#5LF');
  const canvas = page.locator('canvas').first();
  const ready = key => expect(canvas).toHaveAttribute('data-detail-ready',key,{timeout:60000});
  for (const [code, image] of [['5LF','5lf-entrance'],['50L','50l-threshold'],['51L','51l-sardinia-sashes'],['SAW','saw-sheffield-entrance'],['49L','49l-corner-entrance']]) {
    if (code!=='5LF') await page.locator('.building-row[data-code="'+code+'"]').click();
    await ready('exterior-'+code);
    if (code==='5LF') {
      await page.getByRole('button',{name:'临街入口',exact:true}).click();
      await expect(page.locator('#view-mode')).toHaveText('临街入口');
    }
    await page.locator('#detail-preview').click();
    await page.locator('#gallery-next').click();
    const photo=page.locator('#gallery-image');
    await expect(photo).toHaveAttribute('src',new RegExp('/'+image+'[.]webp'));
    expect(await photo.evaluate(async img=>{await img.decode();return img.naturalWidth;})).toBeGreaterThan(1200);
    await page.locator('#gallery-dialog [data-close]').click();
    if (code==='5LF') {
      await page.locator('#interior-view').click();
      await ready('interior-5LF');
    }
    await page.locator('#overview').click();
    await expect(canvas).not.toHaveAttribute('data-detail-ready',/.+/);
  }
  expect(errors).toEqual([]);
});
