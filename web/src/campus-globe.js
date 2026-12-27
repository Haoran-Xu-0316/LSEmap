import { Frustum, Matrix4, Mesh, PlaneGeometry, ShaderMaterial, Texture } from "three";

function globeMesh(site) {
  let globe;
  site?.traverse(object => {
    if (object.isMesh && object.material.map && /globe_cartography/.test(object.material.name))
      globe = object;
  });
  return globe;
}

// The shared campus shadow atlas cannot resolve the centimetres between
// the steel sphere and the paving. Bind the contact shade to its footprint.
export function seatGlobe(site) {
  const globe = globeMesh(site);
  if (!globe) return;
  globe.castShadow = true;
  globe.geometry.computeBoundingSphere();
  // Approximate the photographed alignment of the Indian Ocean with the
  // Sheffield Street entrance. Turn the static mesh about its own centre
  // so the texture, the inverted poles and the mounting point stay intact.
  const pivot = globe.geometry.boundingSphere.center;
  const turn = new Matrix4().makeRotationY(-Math.PI / 3);
  turn.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(turn)));
  globe.matrix.multiply(turn);
  globe.updateMatrixWorld(true);
  const bounds = globe.geometry.boundingSphere.clone().applyMatrix4(globe.matrixWorld);
  const {center, radius} = bounds;
  const shade = new Mesh(new PlaneGeometry(radius * 2.5, radius * 2.5), new ShaderMaterial({
    transparent: true, depthWrite: false,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec2 offset;
      void main() {
        offset = uv * 2. - 1.;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <logdepthbuf_pars_fragment>
      varying vec2 offset;
      void main() {
        #include <logdepthbuf_fragment>
        float d = dot(offset, offset);
        float shade = .53 * exp(-14. * d) + .24 * exp(-3.8 * d);
        gl_FragColor = vec4(.018, .023, .029, shade * (1. - smoothstep(.60, 1., d)));
      }`,
  }));
  shade.name = "Globe contact";
  shade.rotation.x = -Math.PI / 2;
  shade.position.set(center.x, center.y - radius + .006, center.z);
  site.worldToLocal(shade.position);
  site.add(shade);
  shade.updateMatrixWorld();
  return {bounds, material: globe.material};
}

// Both layers have the same UVs. Reuse the overview map until the globe
// covers enough screen pixels to justify uploading the 4K texture.
export class CampusGlobe {
  constructor({bounds, material}) {
    this.preview = material.map;
    this.navigation = material;
    this.bounds = bounds;
    this.frustum = new Frustum();
    this.matrix = new Matrix4();
    this.retryAfter = 0;
  }

  attachFull({material}) {
    this.request?.abort();
    this.request = null;
    this.full = material;
    this.original = this.full.map;
    this.full.map = this.external ?? this.preview;
  }

  inView({camera, viewportHeight, mode, groups}) {
    if (mode === "interior" || !groups.get("SITE")?.visible) return false;
    const {radius, center} = this.bounds;
    const diameter = viewportHeight * camera.projectionMatrix.elements[5] * radius /
      camera.position.distanceTo(center);
    if (diameter < 64) return false;
    camera.updateMatrixWorld();
    this.matrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    return this.frustum.setFromProjectionMatrix(this.matrix).intersectsSphere(this.bounds);
  }

  update(viewer) {
    if (this.upgraded || this.request || !this.inView(viewer)) return;
    if (this.original) {
      this.full.map = this.original;
      this.upgraded = true;
      viewer.canvas.dataset.globeReady = "full";
      viewer.renderPipeline.resetHistory();
      return;
    }
    // Data saver may never fetch the full campus. Only fetch the exact
    // embedded image for someone who actually visits the square.
    if (performance.now() < this.retryAfter) return;
    this.request = new AbortController();
    this.loadMap(viewer, this.request.signal).catch(error => {
      if (error.name !== "AbortError") this.retryAfter = performance.now() + 15000;
    }).finally(() => { this.request = null; });
  }

  async loadMap(viewer, signal) {
    const {url, integrity} = __GLOBE_MAP__;
    const response = await fetch(url, {signal, integrity});
    if (!response.ok) throw Error("Unavailable globe map");
    const bitmap = await createImageBitmap(await response.blob(), {
      colorSpaceConversion: "none", premultiplyAlpha: "none",
    });
    if (!await viewer.waitForBackgroundFrame(undefined, signal) || signal.aborted || !this.inView(viewer)) {
      bitmap.close();
      return;
    }
    const map = new Texture(bitmap);
    const {colorSpace, flipY, wrapS, wrapT, minFilter, magFilter} = this.preview;
    Object.assign(map, {colorSpace, flipY, wrapS, wrapT, minFilter, magFilter});
    map.needsUpdate = true;
    this.external = map;
    this.navigation.map = map;
    this.upgraded = true;
    viewer.canvas.dataset.globeReady = "full";
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
  }

  dispose() {
    this.request?.abort();
    this.navigation.map = this.preview;
    if (this.full) this.full.map = this.original;
    this.external?.dispose();
    this.external?.image.close();
  }
}
