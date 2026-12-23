import { Mesh } from 'three';

const MIN_TRIANGLES = 24_000;
const MAX_WAITING = 3;

function sourceFor(object) {
  const {geometry} = object;
  if (!object.isMesh || object.isInstancedMesh || object.isBatchedMesh ||
      object.isSkinnedMesh || object.raycast !== Mesh.prototype.raycast ||
      !object.material || Array.isArray(object.material) || geometry.groups.length ||
      geometry.morphAttributes.position?.length ||
      geometry.drawRange.start !== 0 || geometry.drawRange.count !== Infinity) return null;
  const position = geometry.getAttribute('position');
  const index = geometry.index;
  if (!index || !position || position.itemSize !== 3 || position.isInterleavedBufferAttribute ||
      index.count % 3 !== 0 || index.count / 3 < MIN_TRIANGLES) return null;
  return {geometry, position, index, positionVersion: position.version, indexVersion: index.version,
    triangles: index.count / 3};
}

function stillCurrent(source) {
  const {geometry, position, index} = source;
  return !source.disposed && geometry.getAttribute('position') === position && geometry.index === index &&
    position.version === source.positionVersion && index.version === source.indexVersion;
}

/** Prepare a bounded triangle index in a worker. A pending or unsupported
 * geometry uses the regular Three.js raycast. The rendered buffers stay put. */
export class SurfaceRaycasts {
  constructor(mobile) {
    this.limit = mobile ? 360_000 : 960_000;
    this.indices = new Map();
    this.waiting = new Map();
    this.indexedTriangles = 0;
    this.disabled = typeof Worker !== 'function';
  }

  prepare(group) {
    if (this.disabled || !group) return;
    const sources = [];
    group.traverseVisible(object => {
      const source = sourceFor(object);
      if (source && source.triangles <= this.limit) sources.push(source);
    });
    sources.sort((a, b) => b.triangles - a.triangles);
    for (const source of sources.slice(0, 2)) this.enqueue(source);
  }

  cast(object, raycaster, hits) {
    if (this.disabled || raycaster.firstHitOnly) return false;
    const source = sourceFor(object);
    if (!source || source.triangles > this.limit) return false;
    const {geometry} = source;
    const indexed = this.indices.get(geometry);
    if (!indexed || !stillCurrent(indexed)) {
      if (indexed) this.forget(indexed);
      this.enqueue(source);
      return false;
    }
    this.indices.delete(geometry);
    this.indices.set(geometry, indexed);
    if (object.layers.test(raycaster.layers)) indexed.tree.raycastObject3D(object, raycaster, hits);
    hits.sort((a, b) => a.distance - b.distance || a.faceIndex - b.faceIndex);
    return true;
  }

  enqueue(source) {
    const {geometry} = source;
    if (this.indices.has(geometry) || this.building?.geometry === geometry || this.waiting.has(geometry)) return;
    if (this.waiting.size === MAX_WAITING) this.forget(this.waiting.values().next().value);
    source.release = () => this.forget(source);
    geometry.addEventListener('dispose', source.release);
    this.waiting.set(geometry, source);
    this.schedule();
  }

  schedule() {
    if (this.disabled || this.building || this.cancelScheduled || !this.waiting.size) return;
    const idle = typeof requestIdleCallback === 'function' && typeof cancelIdleCallback === 'function';
    const run = () => {
      this.cancelScheduled = undefined;
      if (this.disabled || !this.waiting.size) return;
      const source = this.waiting.values().next().value;
      this.waiting.delete(source.geometry);
      if (stillCurrent(source)) void this.build(source);
      else {
        this.forget(source);
        this.schedule();
      }
    };
    const id = idle ? requestIdleCallback(run) : setTimeout(run, 0);
    // Calling a native cancel function as a method of this instance throws in browsers.
    this.cancelScheduled = idle ? () => cancelIdleCallback(id) : () => clearTimeout(id);
  }

  async build(source) {
    this.building = source;
    try {
      this.worker ??= new Worker(new URL('./surface-index-worker.js', import.meta.url), {type: 'module'});
      const {position, index, geometry} = source;
      const positions = position.array.slice();
      const indices = index.array.slice();
      const result = new Promise((resolve, reject) => {
        const deadline = setTimeout(() => this.cancelBuild(), 6000);
        const finish = callback => value => {
          clearTimeout(deadline);
          this.cancelBuild = undefined;
          callback(value);
        };
        const accept = finish(resolve);
        const fail = finish(reject);
        this.cancelBuild = () => fail(Error('Surface index build stopped'));
        this.worker.onmessage = event => event.data.error ? fail(Error(event.data.error)) : accept(event.data);
        this.worker.onerror = event => fail(Error(event.message));
        try {
          this.worker.postMessage({positions, indices, normalized: position.normalized}, [positions.buffer, indices.buffer]);
        } catch (error) {
          fail(error);
        }
      });
      const [{MeshBVH}, arrays] = await Promise.all([import('three-mesh-bvh'), result]);
      if (this.disabled || !stillCurrent(source)) return;
      source.tree = MeshBVH.deserialize(arrays, geometry, {setIndex: false});
      while (this.indexedTriangles + source.triangles > this.limit) this.forget(this.indices.values().next().value);
      this.indices.set(geometry, source);
      this.indexedTriangles += source.triangles;
    } catch {
      this.dispose();
    } finally {
      if (!source.tree) this.forget(source);
      this.building = null;
      this.schedule();
    }
  }

  forget(source) {
    const {geometry} = source;
    source.disposed = true;
    geometry.removeEventListener('dispose', source.release);
    if (this.waiting.get(geometry) === source) this.waiting.delete(geometry);
    if (this.indices.get(geometry) === source) {
      this.indexedTriangles -= source.triangles;
      this.indices.delete(geometry);
    }
  }

  dispose() {
    this.disabled = true;
    this.cancelScheduled?.();
    this.cancelScheduled = undefined;
    this.cancelBuild?.();
    this.worker?.terminate();
    for (const source of [...this.waiting.values(), ...this.indices.values()]) this.forget(source);
  }
}
