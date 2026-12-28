import * as THREE from 'three';
import {isPlaneBark} from './foliage-materials.js';

const MARGIN = 12;
const GROUND_LEVEL = -.06;
// Tree centres in viewer coordinates. Only an isolated building elevation
// may omit the tree directly in front of its portal.
const PORTAL_TREES = new Map([
  ['KSW', [-83.62, 59.47]],
  ['MAR', [-34.43, -88.72]],
  ['SAR', [-85.20, -54.85]],
]);
// Bounds of the exposed Strand Underpass in the v345 Kingsway survey, in
// viewer coordinates. The four finishes are shared with other street work.
const STRAND_CUT = new THREE.Box3(new THREE.Vector3(-74, -4.6, 110), new THREE.Vector3(-57, .2, 149));
const CUT_FINISH = /(?:^|_)(?:Road asphalt\.002|SITE322_Clement_(?:slab_1|cover|joint))$/;
const identity = new THREE.Matrix4();
const point = new THREE.Vector3();
const CANCELLED = Symbol('Street context request superseded');

// While the campus is in transit, catch the selected building's own shadow
// at pavement level. A depth-only face hides service geometry below grade.
export function createStartupGround(bounds) {
  const span = bounds.getSize(new THREE.Vector3()).length() * 3;
  const plane = new THREE.PlaneGeometry(span, span);
  const ground = new THREE.Mesh(plane, new THREE.ShadowMaterial({
    color: 0x32404a, opacity: .23, depthWrite: false,
  }));
  ground.name = "Entrance ground shadow";
  ground.receiveShadow = true;
  bounds.getCenter(ground.position);
  ground.position.y = GROUND_LEVEL;
  ground.rotation.x = -Math.PI / 2;
  const mask = new THREE.Mesh(plane, new THREE.MeshBasicMaterial({colorWrite: false}));
  mask.position.z = -.005;
  mask.renderOrder = -1;
  ground.add(mask);
  return ground;
}

class BuildJob {
  constructor() {
    this.meshes = new Map();
    this.cancelled = false;
    this.started = this.blockStarted = performance.now();
    this.cpuMs = this.maxBlockMs = this.yields = 0;
  }
  async checkpoint(force = false) {
    if (this.cancelled) throw CANCELLED;
    const duration = performance.now() - this.blockStarted;
    if (!force && duration < 4) return;
    this.cpuMs += duration; this.maxBlockMs = Math.max(this.maxBlockMs, duration); this.yields++;
    await new Promise(resolve => typeof requestAnimationFrame === 'function' && !globalThis.document?.hidden ? requestAnimationFrame(resolve) : setTimeout(resolve, 0));
    if (this.cancelled) throw CANCELLED;
    this.blockStarted = performance.now();
  }
  finish() { const duration = performance.now() - this.blockStarted; this.cpuMs += duration; this.maxBlockMs = Math.max(this.maxBlockMs, duration); }
}

function isVegetation(material) {
  return isPlaneBark(material.name) || /foliage|(?:^|_)bark(?:\.|$)|Oak public interior/i.test(material.name);
}

function isGround(material, box) {
  return box.max.y < .26 && !/planter/i.test(material.name) &&
    /asphalt|tarmac|paving|kerb|slab|yorkstone|grout|grass|gravel|_edge_/i.test(material.name);
}

// The local crop reuses campus materials. Its vertices are already in world
// space. Fade furniture and paving together over the outer six metres.
// Depth, cast shadows and raycasts are unchanged. A zero extent disables it.
export function prepareStreetMargin(material, extent, background) {
  const vegetation = isVegetation(material);
  // Only the local geometry needs tree centres. The campus has no fade.
  if (vegetation) material.defaultAttributeValues = {...material.defaultAttributeValues, streetAnchor:[0,0]};
  // A crown reads as one object. Keep it solid until its trunk nears the edge.
  const falloff = vegetation ? MARGIN / 3 : MARGIN / 2;
  const compile = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.customProgramCacheKey = () => key + (vegetation ? ':street-tree' : ':street-margin');
  material.onBeforeCompile = (shader, renderer) => {
    compile.call(material, shader, renderer);
    shader.uniforms.streetBounds = {value:extent};
    shader.uniforms.streetBackground = {value:background};
    const varying = 'varying vec2 vStreetPosition;\n';
    const anchor = vegetation ? 'attribute vec2 streetAnchor;\n' : '';
    shader.vertexShader = anchor + varying + shader.vertexShader.replace('#include <project_vertex>',
      `vStreetPosition = ${vegetation ? 'streetAnchor' : 'transformed.xz'};\n#include <project_vertex>`);
    shader.fragmentShader = varying + 'uniform vec4 streetBounds; uniform vec3 streetBackground;\n' +
      shader.fragmentShader.replace('#include <colorspace_fragment>', `
        if (streetBounds.z > streetBounds.x) {
          vec2 distanceToEdge = min(vStreetPosition - streetBounds.xy, streetBounds.zw - vStreetPosition);
          vec2 weight = smoothstep(vec2(.15), vec2(${falloff.toFixed(1)}), distanceToEdge);
          gl_FragColor.rgb = mix(streetBackground, gl_FragColor.rgb, weight.x * weight.y);
        }
        #include <colorspace_fragment>
      `);
  };
}

// Public park buildings belong to the full surroundings, not to a street crop.
function isPublicBuilding(material) {
  return /PARK233_estimated_(?:plinth|roof_tiles|timber|fascia|glass|metal_roof)/i.test(material.name);
}

function overlaps(a, b) {
  return a.max.x >= b.min.x && a.min.x <= b.max.x && a.max.z >= b.min.z && a.min.z <= b.max.z;
}

function contains(box, x, z) {
  return x >= box.min.x && x <= box.max.x && z >= box.min.z && z <= box.max.z;
}

async function meshData(object, job) {
  const geometry = object.geometry;
  if (!geometry.boundingBox) geometry.computeBoundingBox();
  const matrix = object.matrixWorld.clone();
  const direct = matrix.equals(identity);
  const position = geometry.attributes.position;
  const world = direct ? position : new THREE.BufferAttribute(new Float32Array(position.count * 3), 3);
  if (!direct) for (let i = 0; i < position.count; i++) {
    point.fromBufferAttribute(position, i).applyMatrix4(matrix);
    world.setXYZ(i, point.x, point.y, point.z);
    if ((i & 1023) === 0) await job.checkpoint();
  }
  const attributes = Object.entries(geometry.attributes).map(([name, attribute]) => ({ name, attribute, size: attribute.itemSize }));
  return { object, geometry, world, attributes, direct, normalMatrix: new THREE.Matrix3().getNormalMatrix(matrix),
    box: geometry.boundingBox.clone().applyMatrix4(matrix), components: null };
}

// Closed crowns retain every triangle of their original connected component.
// Components also keep furniture faces intact instead of cutting through seats.
async function components(data, job) {
  if (data.components) return data.components;
  const { geometry, world } = data, count = world.count;
  const parent = new Int32Array(count);
  const find = i => { while (parent[i] !== i) { parent[i] = parent[parent[i]]; i = parent[i]; } return i; };
  const join = (a, b) => { const x = find(a), y = find(b); if (x !== y) parent[x] = y; };
  const at = geometry.index ? i => geometry.index.array[i] : i => i;
  const length = geometry.index?.count ?? count;
  // Weld only connectivity across GLTF seams. Store the five-decimal keys as
  // integers and check all three coordinates, even when two hashes collide.
  const table = new Uint32Array(2 ** Math.ceil(Math.log2(Math.max(2, count * 2))));
  const mask = table.length - 1;
  const coordinates = new Int32Array(3 * count);
  const snap = value => value < 0 ? -1 - Math.round(-value * 1e5) : Math.round(value * 1e5);
  for (let i = 0; i < count; i++) {
    if ((i & 1023) === 0) await job.checkpoint();
    const x = snap(world.getX(i)), y = snap(world.getY(i)), z = snap(world.getZ(i));
    let slot = (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791)) & mask;
    while (table[slot]) {
      const offset = (table[slot] - 1) * 3;
      if (coordinates[offset] === x && coordinates[offset + 1] === y && coordinates[offset + 2] === z) break;
      slot = (slot + 1) & mask;
    }
    if (table[slot]) parent[i] = table[slot] - 1;
    else {
      table[slot] = i + 1;
      parent[i] = i;
      coordinates[i * 3] = x; coordinates[i * 3 + 1] = y; coordinates[i * 3 + 2] = z;
    }
  }
  for (let i = 0; i < length; i += 3) {
    join(at(i), at(i + 1)); join(at(i), at(i + 2));
    if (i % 1536 === 0) await job.checkpoint();
  }
  const islands = new Map();
  for (let i = 0; i < length; i += 3) {
    if (i % 1536 === 0) await job.checkpoint();
    const key = find(at(i));
    if (!islands.has(key)) islands.set(key, { indices: [], box: new THREE.Box3() });
    const island = islands.get(key);
    for (let j = 0; j < 3; j++) {
      const index = at(i + j); island.indices.push(index);
      point.fromBufferAttribute(world, index); island.box.expandByPoint(point);
    }
  }
  data.components = [...islands.values()];
  return data.components;
}

function vertex(data, index) {
  const result = [];
  for (const { name, attribute, size } of data.attributes) {
    if (name === 'position') result.push(data.world.getX(index), data.world.getY(index), data.world.getZ(index));
    else if (name === 'normal' && !data.direct) {
      point.fromBufferAttribute(attribute, index).applyMatrix3(data.normalMatrix).normalize(); result.push(point.x, point.y, point.z);
    } else for (let c = 0; c < size; c++) result.push(attribute.getComponent(index, c));
  }
  return result;
}

// Sutherland-Hodgman clips crossing triangles and interpolates every attribute.
// A district-size floor triangle must never pull the entire city into a crop.
function clip(vertices, axis, limit, sign, positionOffset) {
  const output = [];
  for (let i = 0; i < vertices.length; i++) {
    const a = vertices[i], b = vertices[(i + 1) % vertices.length];
    const da = (a[positionOffset + axis] - limit) * sign, db = (b[positionOffset + axis] - limit) * sign;
    if (da >= 0) output.push(a);
    if ((da >= 0) !== (db >= 0)) {
      const t = da / (da - db); output.push(a.map((value, c) => value + (b[c] - value) * t));
    }
  }
  return output;
}

async function cropGround(data, bounds, job, kept, clipped, { indices = data.geometry.index?.array, cutting = false } = {}) {
  const { world } = data;
  const at = indices ? i => indices[i] : i => i;
  const length = indices?.length ?? world.count;
  const positionOffset = data.attributes.slice(0, data.attributes.findIndex(a => a.name === 'position')).reduce((sum, a) => sum + a.size, 0);
  const { min, max } = bounds;
  const sides = [[0, min.x, 1], [0, max.x, -1], [2, min.z, 1], [2, max.z, -1]];
  const planes = [...sides, [1, GROUND_LEVEL, 1]];
  // Most paving triangles are fully inside or outside. Allocate vertices only
  // at the boundary, where the original UVs and normals need interpolation.
  for (let i = 0; i < length; i += 3) {
    if (i % 768 === 0) await job.checkpoint();
    const a = at(i), b = at(i + 1), c = at(i + 2);
    const ax = world.getX(a), bx = world.getX(b), cx = world.getX(c);
    if (Math.max(ax, bx, cx) < min.x || Math.min(ax, bx, cx) > max.x) continue;
    const az = world.getZ(a), bz = world.getZ(b), cz = world.getZ(c);
    if (Math.max(az, bz, cz) < min.z || Math.min(az, bz, cz) > max.z) continue;
    const ay = world.getY(a), by = world.getY(b), cy = world.getY(c);
    const lowest = Math.min(ay, by, cy);
    // Keep the ramp, its two paint strips and the facing panels together.
    // Shared materials must not bring the map base or buried services back.
    const inCut = cutting && lowest < GROUND_LEVEL && lowest >= STRAND_CUT.min.y &&
      Math.max(ay, by, cy) <= STRAND_CUT.max.y &&
      contains(STRAND_CUT, ax, az) && contains(STRAND_CUT, bx, bz) && contains(STRAND_CUT, cx, cz);
    if (!inCut && Math.max(ay, by, cy) < GROUND_LEVEL) continue;
    if ((inCut || lowest >= GROUND_LEVEL) &&
        contains(bounds, ax, az) && contains(bounds, bx, bz) && contains(bounds, cx, cz)) {
      kept.push(a, b, c);
      continue;
    }
    let polygon = [vertex(data, a), vertex(data, b), vertex(data, c)];
    for (const [axis, limit, sign] of inCut ? sides : planes) {
      polygon = clip(polygon, axis, limit, sign, positionOffset);
      if (polygon.length < 3) break;
    }
    for (let j = 1; j + 1 < polygon.length; j++) clipped.push(polygon[0], polygon[j], polygon[j + 1]);
  }
}

async function copyGeometry(data, kept, clipped, job) {
  if (!kept.length && !clipped.length) return null;
  // Remap only the selected vertices. Keep exact, independent buffers so
  // evicting a street cannot dispose buffers owned by the campus.
  const remap = new Uint32Array(data.world.count);
  const vertices = new Uint32Array(Math.min(kept.length, data.world.count));
  let count = 0;
  for (let i = 0; i < kept.length; i++) {
    if ((i & 4095) === 0) await job.checkpoint();
    const index = kept[i];
    if (!remap[index]) { vertices[count++] = index; remap[index] = count; }
    kept[i] = remap[index] - 1;
  }
  const total = count + clipped.length;
  const indices = total > 65535 ? new Uint32Array(kept.length + clipped.length) : new Uint16Array(kept.length + clipped.length);
  indices.set(kept);
  for (let i = 0; i < clipped.length; i++) indices[kept.length + i] = count + i;
  const geometry = new THREE.BufferGeometry();
  let offset = 0;
  for (const { name, attribute, size } of data.attributes) {
    const values = new Float32Array(total * size);
    const source = name === 'position' ? data.world : attribute;
    const flat = !source.isInterleavedBufferAttribute && !source.normalized && source.array instanceof Float32Array;
    const transformNormal = name === 'normal' && !data.direct;
    let cursor = 0;
    for (let i = 0; i < count; i++) {
      if ((i & 2047) === 0) await job.checkpoint();
      const index = vertices[i];
      if (transformNormal) {
        point.fromBufferAttribute(source, index).applyMatrix3(data.normalMatrix).normalize();
        values[cursor++] = point.x; values[cursor++] = point.y; values[cursor++] = point.z;
      } else if (flat) {
        for (let c = 0; c < size; c++) values[cursor++] = source.array[index * size + c];
      } else {
        for (let c = 0; c < size; c++) values[cursor++] = source.getComponent(index, c);
      }
    }
    for (let i = 0; i < clipped.length; i++) {
      if ((i & 2047) === 0) await job.checkpoint();
      for (let c = 0; c < size; c++) values[cursor++] = clipped[i][offset + c];
    }
    geometry.setAttribute(name, new THREE.BufferAttribute(values, size));
    offset += size;
  }
  geometry.setIndex(new THREE.BufferAttribute(indices, 1));
  geometry.computeBoundingBox();
  geometry.boundingSphere = geometry.boundingBox.getBoundingSphere(new THREE.Sphere());
  return geometry;
}

/** Nearby public ground, planting and furniture share their accepted materials.
 * Only runtime geometry copies are owned here; buildings and materials stay owned
 * by CampusViewer. No city scan or geometry creation runs during pointer motion. */
export class LocalSceneContext {
  constructor(roots, capacity = 3) {
    this.root = new THREE.Group(); this.root.name = 'Nearby public street'; this.root.visible = false;
    this.preview = null;
    this.capacity = capacity; this.cache = new Map(); this.data = new WeakMap(); this.sources = []; this.anchors = null; this.activeGroup = null;
    for (const root of roots.filter(Boolean)) root.traverse(object => { if (object.isMesh) this.sources.push(object); });
    // The campus slab and asphalt are the continuous surfaces beneath the
    // individual pavers. They can be clipped before tree ownership is known.
    this.paving = new Set();
    this.cutting = new Set();
    for (const mesh of this.sources) {
      const material = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
      if (/Pale campus paving|Road asphalt/i.test(material.name)) this.paving.add(mesh);
      if (CUT_FINISH.test(material.name)) this.cutting.add(mesh);
    }
  }

  async source(object, job) {
    if (!this.data.has(object)) this.data.set(object, await meshData(object, job));
    return this.data.get(object);
  }

  async treeAnchors(job) {
    if (this.anchors) return this.anchors;
    const anchors = [];
    for (const object of this.sources) {
      await job.checkpoint();
      const material = Array.isArray(object.material) ? object.material[0] : object.material;
      if (!isVegetation(material) || /foliage/i.test(material.name)) continue;
      for (const island of await components(await this.source(object, job), job)) {
        if (island.box.min.y > .8 || island.box.max.y - island.box.min.y < 1) continue;
        const centre = island.box.getCenter(new THREE.Vector3());
        if (!anchors.some(p => Math.hypot(p.x - centre.x, p.z - centre.z) < .8)) anchors.push(centre);
      }
    }
    this.anchors = anchors;
    return anchors;
  }

  async crop(object, region, anchors, job, foregroundTree = null) {
    await job.checkpoint();
    const material = Array.isArray(object.material) ? object.material[0] : object.material;
    if (isPublicBuilding(material)) return;
    const data = await this.source(object, job);
    const cutting = this.cutting.has(object) && overlaps(region, STRAND_CUT) && data.box.intersectsBox(STRAND_CUT);
    if (!overlaps(data.box, region) || (!cutting && data.box.max.y < GROUND_LEVEL)) return;
    const kept = [], clipped = [];
    const trees = isVegetation(material) ? [] : null;
    let visited = 0;
    if (isGround(material, data.box) || (cutting && data.box.max.y <= STRAND_CUT.max.y)) {
      await cropGround(data, region, job, kept, clipped, { cutting });
    } else for (const island of await components(data, job)) {
      if ((visited++ & 255) === 0) await job.checkpoint();
      // A single material batch can include the sunken campus slab and
      // raised plinths. Clip just the paving, preserving whole objects.
      if (isGround(material, island.box)) {
        if (island.box.max.y >= GROUND_LEVEL && overlaps(island.box, region)) {
          await cropGround(data, region, job, kept, clipped, { indices: island.indices, cutting });
        }
        continue;
      }
      // Tree ownership is fixed in world space, independent of the active building.
      if (!island.owner) {
        const centre = island.box.getCenter(new THREE.Vector3());
        island.owner = centre;
        if (trees) {
          let nearest = 36;
          for (const anchor of anchors) {
            const dx = anchor.x - centre.x, dz = anchor.z - centre.z;
            const squared = dx * dx + dz * dz;
            if (squared < nearest) { island.owner = anchor; nearest = squared; }
          }
        }
      }
      const owner = island.owner;
      if (owner === foregroundTree) continue;
      if (island.box.min.y >= GROUND_LEVEL && contains(region, owner.x, owner.z)) {
        if (trees) trees.push({start:kept.length, owner});
        let copied = 0;
        for (const index of island.indices) { kept.push(index); if ((copied++ & 1023) === 0) await job.checkpoint(); }
      }
    }
    const geometry = await copyGeometry(data, kept, clipped, job);
    if (!geometry) return;
    if (trees?.length) {
      // A trunk and its entire canopy must soften together, including any
      // branches reaching beyond the crop. Each island has disjoint vertices.
      const centres = new THREE.BufferAttribute(new Float32Array(geometry.attributes.position.count * 2), 2);
      const indices = geometry.index.array;
      for (let i = 0; i < trees.length; i++) {
        const {start, owner} = trees[i];
        const end = trees[i + 1]?.start ?? kept.length;
        for (let j = start; j < end; j++) {
          if ((j & 4095) === 0) await job.checkpoint();
          centres.setXY(indices[j], owner.x, owner.z);
        }
      }
      geometry.setAttribute('streetAnchor', centres);
    }
    const mesh = new THREE.Mesh(geometry, object.material);
    mesh.name = object.name; mesh.castShadow = object.castShadow; mesh.receiveShadow = object.receiveShadow;
    mesh.matrixAutoUpdate = false;
    job.meshes.set(object, mesh);
  }

  async build(code, region, job) {
    const paving = overlaps(region, STRAND_CUT) ? new Set([...this.paving, ...this.cutting]) : this.paving;
    for (const object of paving) await this.crop(object, region, [], job);
    if (job.cancelled) throw CANCELLED;
    if (job.meshes.size) {
      // Draw the real paving while the rest of the street is prepared. These
      // same meshes move into the finished group, with no duplicate buffers.
      this.preview = new THREE.Group();
      for (const mesh of job.meshes.values()) this.preview.add(mesh);
      for (const entry of this.cache.values()) entry.visible = false;
      this.root.add(this.preview);
      this.root.visible = true;
      this.onPavingReady?.();
    }
    await job.checkpoint(true);
    const anchors = await this.treeAnchors(job);
    const centre = PORTAL_TREES.get(code);
    const foregroundTree = centre
      ? anchors.find(p => Math.hypot(p.x - centre[0], p.z - centre[1]) < .4)
      : null;
    for (const object of this.sources) {
      if (!paving.has(object)) await this.crop(object, region, anchors, job, foregroundTree);
    }
    if (job.cancelled) throw CANCELLED;
    const group = new THREE.Group();
    group.name = `Nearby street ${code}`;
    for (const object of this.sources) {
      const mesh = job.meshes.get(object);
      if (mesh) group.add(mesh);
    }
    group.matrixAutoUpdate = false;
    job.finish();
    group.userData.streetContext = { code, margin: MARGIN, buildMs: performance.now() - job.started, cpuMs: job.cpuMs, maxBlockMs: job.maxBlockMs, yields: job.yields,
      meshes: group.children.length, triangles: group.children.reduce((sum, mesh) => sum + mesh.geometry.index.count / 3, 0),
      bounds: { min: region.min.toArray(), max: region.max.toArray() } };
    return group;
  }

  clearPreview() {
    this.preview?.removeFromParent();
    this.preview = null;
  }

  show(code, group) {
    this.clearPreview();
    this.cache.delete(code); this.cache.set(code, group);
    if (group.parent !== this.root) this.root.add(group);
    for (const entry of this.cache.values()) entry.visible = entry === group;
    while (this.cache.size > this.capacity) {
      const [oldCode, oldGroup] = this.cache.entries().next().value;
      oldGroup.traverse(object => object.geometry?.dispose()); oldGroup.removeFromParent(); this.cache.delete(oldCode);
    }
    this.activeGroup = group; this.root.visible = true;
  }

  activate(code, bounds) {
    if (!code || !bounds) { this.hide(); return Promise.resolve(null); }
    if (this.pending?.code === code) return this.pending.promise;
    this.hide();
    const region = bounds.clone();
    region.min.x -= MARGIN; region.max.x += MARGIN; region.min.z -= MARGIN; region.max.z += MARGIN;
    this.region = region;
    const cached = this.cache.get(code);
    if (cached) { this.show(code, cached); return Promise.resolve(cached); }
    const job = new BuildJob(), pending = { code, job, promise: null };
    this.pending = pending;
    pending.promise = (async () => {
      try {
        const group = await this.build(code, region, job);
        if (job.cancelled || this.pending !== pending) throw CANCELLED;
        this.show(code, group); this.pending = null;
        return group;
      } catch (error) {
        if (this.pending === pending) this.hide();
        for (const mesh of job.meshes.values()) mesh.geometry.dispose();
        if (error !== CANCELLED) throw error;
        return null;
      }
    })();
    return pending.promise;
  }

  hide() {
    this.clearPreview();
    if (this.pending) this.pending.job.cancelled = true;
    this.pending = null; this.root.visible = false; this.activeGroup = null;
  }

  get ready() { return this.pending?.promise ?? Promise.resolve(this.activeGroup); }

  dispose() {
    this.hide();
    for (const group of this.cache.values()) group.traverse(object => object.geometry?.dispose());
    this.cache.clear(); this.root.clear(); this.root.removeFromParent(); this.data = new WeakMap(); this.activeGroup = null; this.sources = []; this.paving.clear(); this.anchors = null;
  }
}

// Large street meshes often span a whole block. A sphere can include several
// adjacent streets, even when none of that mesh falls inside a narrow lens.
// Evaluate the actual camera (including subpixel jitter) after world updates.
export function installStreetCulling(viewer) {
  const { scene } = viewer;
  const before = scene.onBeforeRender;
  const after = scene.onAfterRender;
  const screen = new THREE.Frustum();
  const projection = new THREE.Matrix4();
  const bounds = new WeakMap();
  const skipped = [];
  let shadows;

  function check(mesh) {
    if (!mesh.isMesh || !mesh.frustumCulled || mesh.children.length ||
        mesh.isInstancedMesh || mesh.isSkinnedMesh || mesh.morphTargetInfluences ||
        !mesh.geometry.boundingBox) return;
    let entry = bounds.get(mesh);
    if (!entry || entry.geometry !== mesh.geometry || !entry.matrix.equals(mesh.matrixWorld)) {
      entry = {
        matrix: mesh.matrixWorld.clone(), geometry: mesh.geometry,
        box: mesh.geometry.boundingBox.clone().applyMatrix4(mesh.matrixWorld).expandByScalar(.06),
      };
      bounds.set(mesh, entry);
    }
    if (screen.intersectsBox(entry.box) ||
        (shadows && mesh.castShadow && shadows.intersectsBox(entry.box))) return;
    mesh.visible = false;
    skipped.push(mesh);
  }

  function restore() {
    for (const mesh of skipped) mesh.visible = true;
    skipped.length = 0;
  }
  scene.onBeforeRender = function (renderer, scene, camera) {
    before.call(this, renderer, scene, camera);
    if (!viewer.contextVisible || !viewer.activeCode || viewer.mode !== 'detail') return;
    screen.setFromProjectionMatrix(projection.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    shadows = null;
    const map = renderer.shadowMap;
    if (map.enabled && (map.needsUpdate || map.autoUpdate)) {
      viewer.sun.shadow.updateMatrices(viewer.sun);
      shadows = viewer.sun.shadow.getFrustum();
    }
    viewer.campus.traverseVisible(check);
    for (const group of viewer.exteriors.values()) group.traverseVisible(check);
  };
  scene.onAfterRender = function (renderer, scene, camera) {
    restore();
    after.call(this, renderer, scene, camera);
  };
  return restore;
}
