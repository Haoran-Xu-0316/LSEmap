import {throwIfAborted} from "./abort-utils.js";
import {setOutdoorEnvironmentIntensity} from "./interior-lighting.js";
import * as THREE from 'three';
import {HDRLoader} from 'three/addons/loaders/HDRLoader.js';

export const SKY_BACKDROP_URL = '/environment/daylight-sky-2k.webp';
export const SKY_URL = '/environment/daylight-1k.hdr';
const daylightPack = import.meta.env?.PROD ? __PACKED_DAYLIGHT__ : null;
export const OUTDOOR_ATMOSPHERE = Object.freeze({
  horizon: 0xf1f7f7, ground: 0xede9df, zenith: 0x9bc7e7,
});
export const DISTANT_GROUND_GLSL = `
  vec3 distantGround(float elevation, vec3 horizon, vec3 ground) {
    return mix(horizon, ground, smoothstep(0.0, .52, -elevation));
  }
`;
// Orient the photographed daylight toward the campus key light. This is a
// presentation sky; its capture location is not campus survey evidence.
// The source sun is at48 degrees elevation. Match its azimuth to the
// campus key light without tilting the horizon or adding a second sun sprite.
const SKY_ROTATION = new THREE.Euler(0, -0.297803, 0);
export const DAYLIGHT_DIRECTION = new THREE.Vector3(
  0.8, Math.tan(48 * Math.PI / 180) * Math.hypot(0.8, 1), 1,
).normalize();
const MAP_BACKGROUND = new THREE.Color(0xe9edf0);

/** Keep one outdoor world throughout an orbit. Isolated elevations and
 * interiors retain their clear study background. */
export function outdoorSkyVisible(mode, verticalDirection, wasVisible = false, isolatedElevation = false) {
  return !isolatedElevation && mode !== 'interior';
}

// Use the identical azimuth, horizon and panorama for the sky and exterior glass.
export const PROJECT_SKY = /* glsl */ `
  vec2 skyCoordinates(vec3 ray, mat3 rotation) {
    vec3 direction = rotation * ray;
    return vec2(atan(direction.z, direction.x) / 6.28318530718 + .5,
                asin(clamp(direction.y, -1., 1.)) / 3.14159265359 + .5);
  }
`;

// A sharp LDR background and the filtered HDR reflections have separate roles.
// The built-in sky gradient remains available if the optional image fails.
async function loadSkyBackdrop(viewer) {
  let bitmap;
  try {
    const response = await fetch(SKY_BACKDROP_URL, {signal:viewer.loadController.signal});
    if (!response.ok) return null;
    // ImageBitmap ignores Texture.flipY during GPU upload. Orient its pixels here.
    bitmap = await createImageBitmap(await response.blob(), {imageOrientation:'flipY'});
    throwIfAborted(viewer.loadController.signal);
    if (viewer.disposed) { bitmap.close(); return null; }
    const texture = new THREE.Texture(bitmap);
    texture.mapping = THREE.EquirectangularReflectionMapping;
    texture.wrapS = THREE.RepeatWrapping;
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.minFilter = THREE.LinearMipmapLinearFilter;
    texture.magFilter = THREE.LinearFilter;
    texture.needsUpdate = true;
    return texture;
  } catch { bitmap?.close(); return null; }
}

/** Match the outer ground fade in linear display colour. Use the panorama near street level. */
export function createSkySurround(texture = null) {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthTest: false, depthWrite: false, toneMapped: false,
    uniforms: {
      sky: { value: texture },
      photoStrength: { value: texture ? 1 : 0 },
      aerialView: { value: 0 },
      horizon: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.horizon) },
      ground: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.ground) },
      zenith: { value: new THREE.Color(OUTDOOR_ATMOSPHERE.zenith) },
      rotation: { value: new THREE.Matrix3().setFromMatrix4(new THREE.Matrix4().makeRotationFromEuler(SKY_ROTATION)).transpose() },
    },
    vertexShader: `
      varying vec3 direction;
      void main() {
        direction = position;
        vec4 clip = projectionMatrix * mat4(mat3(viewMatrix)) * vec4(position, 1.0);
        gl_Position = clip.xyww;
      }
    `,
    fragmentShader: `
      uniform sampler2D sky;
      uniform mat3 rotation;
      uniform float photoStrength, aerialView;
      uniform vec3 horizon, ground, zenith;
      varying vec3 direction;
      ${DISTANT_GROUND_GLSL}
      ${PROJECT_SKY}
      void main() {
        vec3 ray = normalize(direction);
        vec3 colour = mix(distantGround(ray.y, horizon, ground),
                          zenith, smoothstep(.02, .66, ray.y));
        float weight = photoStrength * smoothstep(.075 + aerialView * .16,
                                                    .24 + aerialView * .29, ray.y);
        vec2 uv = vec2(0.);
        if (weight > 0.) uv = skyCoordinates(ray, rotation);
        // Across the longitude seam, use the short difference around the
        // panorama for mip selection. Keep derivatives outside divergent flow.
        vec2 dx = dFdx(uv), dy = dFdy(uv);
        dx.x -= round(dx.x);
        dy.x -= round(dy.x);
        if (weight > 0.001) {
          colour = mix(colour, textureGrad(sky, uv, dx, dy).rgb, weight);
        }
        gl_FragColor = vec4(colour, 1.0);
        #include <colorspace_fragment>
      }
    `,
  });
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), material);
  mesh.name = 'Outdoor sky surround';
  mesh.frustumCulled = false; mesh.renderOrder = -10000;
  mesh.matrixAutoUpdate = false;
  return mesh;
}

/** Provide the outdoor background on the first scene frame, even if optional images fail. */
export function installOutdoorBackdrop(viewer) {
  const sky = createSkySurround();
  const campusCentre = new THREE.Vector3();
  viewer.scene.add(sky);
  viewer.scene.background = MAP_BACKGROUND;
  viewer.streetBounds = new THREE.Vector4(0, 0, 0, 0);
  viewer.scene.onBeforeRender = () => {
    const isolated = Boolean(viewer.activeCode) && viewer.mode === 'campus' && !viewer.contextVisible;
    const region = isolated && viewer.localContext?.root.visible && viewer.localContext.region;
    if (region) viewer.streetBounds.set(region.min.x, region.min.z, region.max.x, region.max.z);
    else viewer.streetBounds.set(0, 0, 0, 0);
    sky.visible = outdoorSkyVisible(viewer.mode, 0, false, isolated);
    if (!sky.visible) return;
    const centre = viewer.campusBounds?.getCenter(campusCentre) ?? viewer.controls.target;
    const distance = viewer.camera.position.distanceTo(centre);
    const aerialView = THREE.MathUtils.smoothstep(distance, 165, 405);
    sky.material.uniforms.aerialView.value = aerialView;
    sky.material.uniforms.photoStrength.value = viewer.skyBackdrop
      ? THREE.MathUtils.lerp(.84, .20, aerialView) : 0;
  };
  return sky;
}

// An optional pack can fail independently of the source asset. A cancelled
// request, however, must never trigger a second download.
export async function fetchEnvironmentPack(pack, signal, request = fetch, restore) {
  throwIfAborted(signal);
  if (!pack || typeof DecompressionStream !== 'function' || !globalThis.crypto?.subtle) return null;
  try {
    const response = await request(pack.url, {signal, priority:'low'});
    if (!response.ok) return null;
    const body = response.headers.get('Content-Encoding') === 'gzip'
      ? response : new Response(response.body.pipeThrough(new DecompressionStream('gzip')));
    const data = new Uint8Array(await body.arrayBuffer());
    throwIfAborted(signal);
    if (data.length !== pack.bytes) return null;
    restore?.(data);
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
    throwIfAborted(signal);
    return Array.from(digest, n => n.toString(16).padStart(2, '0')).join('') === pack.sha256 ? data : null;
  } catch {
    throwIfAborted(signal);
    return null;
  }
}

export async function fetchDaylightBytes(signal, pack = daylightPack, request = fetch) {
  const bytes = await fetchEnvironmentPack(pack, signal, request, data => {
    for (let i = 1; i < data.length; i++) data[i] += data[i - 1];
  });
  throwIfAborted(signal);
  if (bytes) return bytes.buffer;
  const response = await request(SKY_URL, {signal, priority:'low'});
  if (!response.ok) throw Error('Daylight unavailable');
  return response.arrayBuffer();
}

async function installSkyPhoto(viewer) {
  const backdrop = await loadSkyBackdrop(viewer);
  let committed = false;
  try {
    if (!backdrop || viewer.disposed) return;
    if (viewer.waitForBackgroundFrame && !await viewer.waitForBackgroundFrame()) return;
    throwIfAborted(viewer.loadController.signal);
    if (viewer.disposed) return;
    viewer.renderer.initTexture?.(backdrop);
    const previous = viewer.skyBackdrop;
    viewer.skySurround.material.uniforms.sky.value = backdrop;
    if (viewer.streetReflections) viewer.streetReflections.skyReady.value = 1;
    viewer.skyBackdrop = backdrop;
    committed = true;
    previous?.dispose();
    previous?.image.close();
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
  } catch {
    // Keep the existing panorama or procedural sky if upload failed.
  } finally {
    if (!committed && backdrop) {
      backdrop.dispose();
      backdrop.image.close();
    }
    if (!viewer.disposed) viewer.canvas.dataset.skyBackdropReady = viewer.skyBackdrop ? 'true' : 'fallback';
  }
}

// The environment atlas height is part of Three's shader key. Start the
// corresponding programs with linear output, then restore both live bindings
// synchronously so that every frame during compilation keeps the old light.
export function compileCampusShaders(viewer, campus, {target, environment} = {}) {
  const {renderer, camera, scene} = viewer;
  if (!renderer.extensions.has('KHR_parallel_shader_compile')) return;
  const previousTarget = renderer.getRenderTarget();
  const previousEnvironment = scene.environment;
  const pass = target ?? new THREE.WebGLRenderTarget(1, 1, {depthBuffer:false});
  try {
    renderer.setRenderTarget(pass);
    scene.environment = environment ?? previousEnvironment;
    return renderer.compileAsync(campus, camera, scene);
  } finally {
    scene.environment = previousEnvironment;
    renderer.setRenderTarget(previousTarget);
    if (!target) pass.dispose();
  }
}

// Bound the wait for the first frame and daylight swap. A late driver
// completion can fall back to the usual draw without stalling startup.
export async function warmNavigationShaders(viewer, campus, environment) {
  let timeout;
  try {
    const ready = compileCampusShaders(viewer, campus, {environment});
    if (ready) await Promise.race([
      ready,
      new Promise(resolve => { timeout = setTimeout(resolve, 90); }),
    ]);
  } catch {
    // Rendering can still compile the required programs synchronously.
  } finally {
    clearTimeout(timeout);
  }
}

async function installDaylight(viewer) {
  let texture, target, committed = false;
  try {
    const bytes = await fetchDaylightBytes(viewer.loadController.signal);
    throwIfAborted(viewer.loadController.signal);
    if (viewer.disposed) return false;
    if (viewer.waitForBackgroundFrame && !await viewer.waitForBackgroundFrame()) return false;
    const data = new HDRLoader().parse(bytes);
    texture = new THREE.DataTexture(data.data, data.width, data.height,
      THREE.RGBAFormat, data.type);
    texture.mapping = THREE.EquirectangularReflectionMapping;
    texture.colorSpace = THREE.LinearSRGBColorSpace;
    texture.flipY = true;
    texture.minFilter = texture.magFilter = THREE.LinearFilter;
    texture.needsUpdate = true;
    const generator = new THREE.PMREMGenerator(viewer.renderer);
    try { target = generator.fromEquirectangular(texture); }
    finally { generator.dispose(); }
    if (viewer.canvas.dataset.campusQuality === 'navigation' && viewer.campus) {
      if (!await viewer.waitForBackgroundFrame()) return false;
      await warmNavigationShaders(viewer, viewer.campus, target.texture);
      if (!await viewer.waitForBackgroundFrame()) return false;
    }
    throwIfAborted(viewer.loadController.signal);
    if (viewer.disposed) return false;
    const previous = viewer.environmentTarget;
    const previousSky = viewer.skyTexture;
    viewer.environmentTarget = target;
    viewer.skyTexture = texture;
    viewer.scene.environment = target.texture;
    viewer.scene.environmentRotation.copy(SKY_ROTATION);
    setOutdoorEnvironmentIntensity(viewer, 0.25);
    viewer.scene.traverse(object => {
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) {
        if (material?.envMap === previous?.texture) {
          material.envMap = target.texture;
          material.envMapRotation?.copy(SKY_ROTATION);
          material.needsUpdate = true;
        }
      }
    });
    previous?.dispose();
    previousSky?.dispose();
    committed = true;
    viewer.renderPipeline.resetHistory();
    viewer.needsRender = true;
    viewer.canvas.dataset.skyReady = 'true';
    return true;
  } catch (error) {
    // Offline/aborted optional lighting retains the startup environment.
    if (!viewer.disposed) viewer.canvas.dataset.skyReady = 'fallback';
    return false;
  } finally {
    if (!committed) {
      target?.dispose();
      texture?.dispose();
    }
  }
}

/** Show the photograph as soon as it arrives, even if lighting is still loading. */
export async function loadOutdoorEnvironment(viewer) {
  if (viewer.disposed) return false;
  const [, lit] = await Promise.all([installSkyPhoto(viewer), installDaylight(viewer)]);
  return lit;
}
