import * as THREE from "three";
import { deviceBudget } from "./device-budget.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { SSAARenderPass } from "three/addons/postprocessing/SSAARenderPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { TemporalAntialiasingPass } from "./temporal-antialiasing.js";
import { ProgressiveStill } from "./progressive-still.js";
import { FXAAShader } from "three/addons/shaders/FXAAShader.js";

// Keep canvas resolution stable; only scene sampling changes during interaction.
// Four samples refine the final still without drawing the whole campus four times per drag frame.
export function stablePixelRatio(width, height) {
  const area = Math.max(1, width * height);
  return Math.max(1, Math.min(deviceBudget().pixelRatio, Math.sqrt(3_000_000 / area)));
}

function sceneTarget(width, height, samples) {
  return new THREE.WebGLRenderTarget(width, height, {
    type: THREE.HalfFloatType, samples,
    depthTexture: new THREE.DepthTexture(width, height),
  });
}

// Detect sustained pressure on a wide orbit. A single shader compilation,
// paused pointer or camera cut must not change sampling. Hold the choice
// through inertia and nearby gestures so the image never pulses mid-drag.
class OrbitBudget {
  last = -Infinity;
  frames = 0;
  missed = 0;
  limited = false;

  sample(time) {
    if (!Number.isFinite(time)) return false;
    const elapsed = time - this.last;
    this.last = time;
    if (elapsed <= 0 || elapsed > 12000) this.limited = false;
    if (elapsed <= 0 || elapsed > 100) {
      this.frames = this.missed = 0;
    } else if (!this.limited) {
      if (elapsed > 23) this.missed++;
      if (++this.frames === 8) {
        this.limited = this.missed >= 4;
        this.frames = this.missed = 0;
      }
    }
    return this.limited;
  }
}

// The sampling pass clears before WebGLBackground updates its color space.
// Bind the scene buffer before computing that clear, avoiding a second sRGB encode.
class ColorManagedRenderPass extends SSAARenderPass {
  constructor(scene, camera, rasterSamples) {
    super(scene, camera, new THREE.Color(0xe9e8e3), 1);
    this.rasterSamples = rasterSamples;
    // Four fixed subpixel samples cover horizontal and vertical facade edges.
    // The optional overview resolver reuses these samples between moving frames.
    this.sampleLevel = 2;
  }

  bindTarget(renderer, target) {
    renderer.setRenderTarget(target);
    renderer.getClearColor(this.clearColor);
    this.clearAlpha = renderer.getClearAlpha();
    renderer.setClearColor(this.clearColor, this.clearAlpha);
  }

  sampleTarget(width, height) {
    // Thin stone joints and railings need coverage samples while the camera moves.
    // Resolve MSAA in the scene buffer, keeping one scene draw per moving frame.
    // The default framebuffer remains single-sampled for section/clipping stability.
    this._sampleRenderTarget ??= sceneTarget(width, height, this.rasterSamples);
    return this._sampleRenderTarget;
  }

  // Level zero has one centred sample at unit weight. Keep its original
  // projection and MSAA resolve, without adding it to an empty HDR buffer.
  renderMotion(renderer, width, height, sample = this.sampleTarget(width, height)) {
    const { camera } = this;
    const hasView = camera.view?.enabled;
    const autoClear = renderer.autoClear;
    try {
      if (!hasView) camera.setViewOffset(width, height, 0, 0, width, height);
      this.bindTarget(renderer, sample);
      renderer.autoClear = false;
      renderer.clear();
      renderer.render(this.scene, camera);
      return sample;
    } finally {
      renderer.autoClear = autoClear;
      if (!hasView) camera.clearViewOffset();
    }
  }

  render(renderer, writeBuffer, readBuffer, deltaTime, maskActive) {
    this.bindTarget(renderer, this.renderToScreen ? null : writeBuffer);
    if (this.stillTexture) {
      this._copyUniforms.tDiffuse.value = this.stillTexture;
      this._copyUniforms.opacity.value = 1;
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      this._fsQuad.render(renderer);
      renderer.setClearColor(this.clearColor, this.clearAlpha);
      return;
    }
    this.sampleTarget(readBuffer.width, readBuffer.height);
    super.render(renderer, writeBuffer, readBuffer, deltaTime, maskActive);
  }
}

// Use opposing depth samples so a flat facade or sloping pavement contributes
// zero. Work in metres to keep the sky and surfaces across a street separate.
// These deterministic offsets avoid temporal noise on fine window frames.
const contactShading = /* glsl */ `
  uniform highp sampler2D surfaceDepth;
  uniform bool historyColor;
  uniform vec2 texel;
  uniform vec2 pixelSlope;
  uniform float logFar;
  uniform vec2 clipPlanes;

  float distanceAt(vec2 uv) {
    float d = texture2D(surfaceDepth, uv).r;
    if (logFar > 0.) return exp2(d * logFar) - 1.;
    return clipPlanes.x * clipPlanes.y / mix(clipPlanes.y, clipPlanes.x, d);
  }

  float horizon(vec2 offset, float z) {
    vec2 stepUV = offset * texel;
    vec2 rise = z - vec2(distanceAt(vUv + stepUV), distanceAt(vUv - stepUV));
    vec2 run = z * offset * pixelSlope;
    float span = dot(run, run);
    vec2 elevation = rise * inversesqrt(rise * rise + span);
    // Ignore discontinuities larger than an architectural recess. Restrict
    // the neighbourhood even further for very close door and stair views.
    float gap = max(abs(rise.x), abs(rise.y));
    float range = min(.95, .14 + 6. * sqrt(span));
    float contact = max(0., elevation.x + elevation.y - .075);
    return contact * (1. - smoothstep(.36 * range, range, gap));
  }

  float visibility() {
    float z = distanceAt(vUv);
    if (z <= .01 || z >= 420.) return 1.;
    float nearRing = horizon(vec2(2., 0.), z) + horizon(vec2(0., 2.), z);
    float middle = horizon(vec2(4., 4.), z) + horizon(vec2(-4., 4.), z);
    float cover = .28 * nearRing + .22 * middle;
    #ifndef COMPACT_CONTACTS
      float outer = horizon(vec2(13., 0.), z) + horizon(vec2(0., 13.), z);
      float inner = horizon(vec2(1., 1.), z) + horizon(vec2(-1., 1.), z);
      cover = .6 * cover + .12 * outer + .08 * inner;
    #endif
    float fade = 1. - smoothstep(130., 420., z);
    return 1. - min(.54, .59 * cover) * fade;
  }
`;

// Fold contact shading into the existing linear-to-display pass. The depth
// texture replaces the ordinary depth attachment, with no second scene draw.
class ArchitecturalOutputPass extends OutputPass {
  constructor(camera, source, compact = false) {
    super();
    this.camera = camera;
    this.source = source;
    Object.assign(this.uniforms, {
      surfaceDepth: { value: null },
      historyColor: { value: false },
      texel: { value: new THREE.Vector2() },
      pixelSlope: { value: new THREE.Vector2() },
      logFar: { value: 0 },
      clipPlanes: { value: new THREE.Vector2() },
    });
    const sample = "gl_FragColor = texture2D( tDiffuse, vUv );";
    const shader = this.material.fragmentShader;
    if (!shader.includes(sample)) throw new Error("Review contact shading after the Three.js output shader update");
    this.material.fragmentShader = shader
      .replace("void main()", (compact ? "#define COMPACT_CONTACTS\n" : "") + contactShading + "\nvoid main()")
      .replace(sample, sample + `
        if (historyColor) gl_FragColor.a = 1.0;
        gl_FragColor.rgb *= visibility();`);
  }

  render(renderer, writeBuffer, readBuffer, ...args) {
    const { camera, uniforms } = this;
    const { width, height, depthTexture } = this.source();
    const projection = camera.projectionMatrix.elements;
    uniforms.surfaceDepth.value = depthTexture;
    uniforms.texel.value.set(1 / width, 1 / height);
    uniforms.pixelSlope.value.set(2 / (width * projection[0]), 2 / (height * projection[5]));
    uniforms.logFar.value = renderer.capabilities.logarithmicDepthBuffer ? Math.log2(camera.far + 1) : 0;
    uniforms.clipPlanes.value.set(camera.near, camera.far);
    super.render(renderer, writeBuffer, readBuffer, ...args);
  }
}

// Retain the edge search while reducing the full-strength subpixel blur that
// hides closely spaced facade grids after the scene has already been sampled.
function createAntialiasPass() {
  const subpixelDefault = "float _SubpixelBlending = 1.0;";
  if (!FXAAShader.fragmentShader.includes(subpixelDefault))
    throw new Error("Review FXAA tuning after the Three.js shader changes");
  return new ShaderPass({
    ...FXAAShader,
    fragmentShader: FXAAShader.fragmentShader.replace(
      subpixelDefault, "float _SubpixelBlending = 0.5;"),
  });
}

// A bounded mobile path keeps one HDR scene buffer and one display-colour
// buffer. It has no temporal history or progressive accumulation targets.
function createMobilePipeline(renderer, scene, camera) {
  const scenePass = {sampleLevel: 0};
  const temporalPass = {enabled: false, history: null};
  const floatingPoint = renderer.extensions.has("EXT_color_buffer_float") ||
    renderer.extensions.has("EXT_color_buffer_half_float");
  if (!floatingPoint) return {
    scenePass, temporalPass, antialiasMode: "native", bufferBytes: 0,
    get needsSettle() { return false; }, resetHistory() {}, resize() {},
    render() { renderer.render(scene, camera); }, dispose() {},
  };
  // Use a format-supported count, avoiding drivers that round a request of two
  // up to four samples and silently exceed the mobile attachment budget.
  const gl = renderer.getContext();
  const colourSamples = gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA16F, gl.SAMPLES);
  const depthSamples = gl.getInternalformatParameter(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, gl.SAMPLES);
  const rasterSamples = colourSamples.includes(2) && depthSamples.includes(2) &&
    renderer.capabilities.maxSamples >= 2 ? 2 : 0;
  scenePass.rasterSamples = rasterSamples;
  const sceneTarget = new THREE.WebGLRenderTarget(1, 1, {
    type: THREE.HalfFloatType, depthTexture: new THREE.DepthTexture(1, 1), samples: rasterSamples,
  });
  const displayTarget = new THREE.WebGLRenderTarget(1, 1, {
    type: THREE.UnsignedByteType, depthBuffer: false,
  });
  const outputPass = camera.isPerspectiveCamera
    ? new ArchitecturalOutputPass(camera, () => sceneTarget, true) : new OutputPass();
  const antialiasPass = createAntialiasPass();
  antialiasPass.renderToScreen = true;
  const size = new THREE.Vector2();
  return {
    scenePass, temporalPass, antialiasPass, antialiasMode: "mobile-fxaa",
    get bufferBytes() { return sceneTarget.width * sceneTarget.height * (12 * (1 + rasterSamples) + 4); },
    get needsSettle() { return false; }, resetHistory() {},
    resize() {
      renderer.getDrawingBufferSize(size);
      // Bound attachment memory on tablets as well as phones. Keep the canvas
      // stable while fitting only the offscreen buffers to this fixed budget.
      const bytesPerPixel = 12 * (1 + rasterSamples) + 4;
      const scale = Math.min(1, Math.sqrt(24 * 1024 * 1024 / (size.x * size.y * bytesPerPixel)));
      const width = Math.max(1, Math.floor(size.x * scale));
      const height = Math.max(1, Math.floor(size.y * scale));
      sceneTarget.setSize(width, height);
      displayTarget.setSize(width, height);
      antialiasPass.uniforms.resolution.value.set(1 / width, 1 / height);
    },
    render() {
      const previousTarget = renderer.getRenderTarget();
      const autoClear = renderer.autoClear;
      try {
        renderer.autoClear = true;
        renderer.setRenderTarget(sceneTarget);
        renderer.render(scene, camera);
        outputPass.render(renderer, displayTarget, sceneTarget);
        antialiasPass.renderToScreen = previousTarget === null;
        antialiasPass.render(renderer, previousTarget, displayTarget);
      } finally {
        renderer.autoClear = autoClear;
        renderer.setRenderTarget(previousTarget);
      }
    },
    dispose() {
      sceneTarget.dispose(); displayTarget.dispose();
      outputPass.dispose(); antialiasPass.dispose();
    },
  };
}

export function createRenderPipeline(renderer, scene, camera, allowTemporal = () => true) {
  if (deviceBudget().mobile) return createMobilePipeline(renderer, scene, camera);
  const composer = new EffectComposer(renderer);
  // Geometry and contact shading use the scene target's resolved depth.
  // The two post-processing buffers only ever hold full-screen colour.
  composer.renderTarget1.depthBuffer = false;
  composer.renderTarget2.depthBuffer = false;
  const desktopRasterSamples = Math.min(2, renderer.capabilities.maxSamples);
  const scenePass = new ColorManagedRenderPass(scene, camera, desktopRasterSamples);
  const temporalPass = new TemporalAntialiasingPass(scenePass, camera);
  let orbitBudget = new OrbitBudget();
  let orbitSample, orbitDisplay, motionSource;
  let wideViewport = false;
  let needsSettle = false;
  const outputPass = camera.isPerspectiveCamera
    ? new ArchitecturalOutputPass(camera, () => motionSource ?? scenePass._sampleRenderTarget) : new OutputPass();
  const antialiasPass = createAntialiasPass();
  // FXAA measures contrast in sRGB, after the existing exposure and tone mapping.
  const passes = [scenePass, temporalPass, outputPass, antialiasPass];
  for (const pass of passes) composer.addPass(pass);
  const bufferSize = new THREE.Vector2();
  const still = new ProgressiveStill(scene, camera);

  function releaseOrbitTargets() {
    orbitSample?.dispose();
    orbitDisplay?.dispose();
    orbitSample = orbitDisplay = undefined;
  }

  function renderMotion(orbit, time) {
    // A caller changing the pass chain or rendering offscreen still gets
    // EffectComposer's normal buffer swaps and destination handling.
    if (!composer.renderToScreen || composer.passes.length !== passes.length ||
        passes.some((pass, i) => composer.passes[i] !== pass || (!pass.enabled && pass !== temporalPass))) {
      return composer.render();
    }
    const previousTarget = renderer.getRenderTarget();
    try {
      const { width, height } = composer.readBuffer;
      const ratio = renderer.getPixelRatio();
      const adapt = orbit && temporalPass.enabled && ratio >= 1.2 &&
        width * height >= 1_600_000 && orbitBudget.sample(time);
      if (adapt && !orbitSample) {
        // Keep native CSS coverage, the camera projection and both AA passes.
        // Reuse the two targets across gestures, never resize the canvas.
        const scale = Math.max(.75, 1 / ratio);
        const w = Math.ceil(width * scale), h = Math.ceil(height * scale);
        orbitSample = sceneTarget(w, h, scenePass.rasterSamples);
        orbitDisplay = new THREE.WebGLRenderTarget(w, h, {
          type: THREE.HalfFloatType, depthBuffer: false,
        });
      }
      const display = adapt ? orbitDisplay : composer.writeBuffer;
      const sceneColor = scenePass.renderMotion(renderer, width, height, adapt ? orbitSample : undefined);
      motionSource = sceneColor;
      const linear = temporalPass.enabled ? temporalPass.resolve(renderer, sceneColor) : sceneColor;
      // Temporal history packs depth in alpha. Restore display alpha while
      // applying contacts and tone mapping, leaving the history intact.
      outputPass.uniforms.historyColor.value = temporalPass.enabled;
      outputPass.renderToScreen = false;
      outputPass.render(renderer, display, linear);
      antialiasPass.uniforms.resolution.value.set(1 / display.width, 1 / display.height);
      antialiasPass.renderToScreen = true;
      antialiasPass.render(renderer, null, display);
    } finally {
      motionSource = undefined;
      antialiasPass.uniforms.resolution.value.set(1 / bufferSize.x, 1 / bufferSize.y);
      outputPass.uniforms.historyColor.value = false;
      renderer.setRenderTarget(previousTarget);
    }
  }

  return {
    composer,
    antialiasPass,
    scenePass,
    temporalPass,
    get needsSettle() { return needsSettle; },
    resetHistory() { temporalPass.reset(); still.reset(); },
    resize(width, height) {
      releaseOrbitTargets();
      orbitBudget = new OrbitBudget();
      // Keep narrow views on their existing light sampling budget.
      wideViewport = width > 640;
      scenePass.rasterSamples = wideViewport ? desktopRasterSamples : 0;
      if (scenePass._sampleRenderTarget && scenePass._sampleRenderTarget.samples !== scenePass.rasterSamples) {
        scenePass._sampleRenderTarget.dispose();
        scenePass._sampleRenderTarget.samples = scenePass.rasterSamples;
      }
      scenePass.sampleLevel = wideViewport ? 2 : 0;
      needsSettle = false;
      composer.setPixelRatio(renderer.getPixelRatio());
      composer.setSize(width, height);
      renderer.getDrawingBufferSize(bufferSize);
      if (still.accumulation) still.setSize(composer.readBuffer.width, composer.readBuffer.height);
      antialiasPass.uniforms.resolution.value.set(1 / bufferSize.x, 1 / bufferSize.y);
    },
    render({ stabilize = true, moving, time, progressive = false, restart = false, orbit = false } = {}) {
      scenePass.stillTexture = null;
      if (progressive && moving === false && wideViewport) {
        const { width, height } = composer.readBuffer;
        if (!still.accumulation) still.setSize(width, height);
        if (restart) still.reset();
        const sample = scenePass.sampleTarget(width, height);
        needsSettle = !still.accumulate(renderer, sample);
        if (needsSettle) return;
        scenePass.sampleLevel = 2;
        scenePass.stillTexture = still.accumulation.texture;
        // The finished image already contains all four samples; no moving history.
        temporalPass.enabled = false;
        temporalPass.reset();
        try { composer.render(); }
        finally { scenePass.stillTexture = null; }
        return;
      }
      still.reset();
      if (moving !== undefined) scenePass.sampleLevel = moving ? 0 : (wideViewport ? 2 : 0);
      temporalPass.enabled = stabilize && wideViewport && camera.isPerspectiveCamera && allowTemporal();
      temporalPass.motion = moving;
      temporalPass.frameTime = time;
      if (!temporalPass.enabled || renderer.shadowMap.needsUpdate) temporalPass.reset();
      if (moving === true && wideViewport && camera.isPerspectiveCamera) renderMotion(orbit, time);
      else composer.render();
      // Always refine the final still, including close-up views without temporal AA.
      // Damping remains on the light budget; the final four-sample frame then stops.
      needsSettle = moving === true || (temporalPass.enabled && temporalPass.moving);
    },
    dispose() {
      releaseOrbitTargets();
      scenePass.dispose();
      temporalPass.dispose();
      outputPass.dispose();
      antialiasPass.dispose();
      composer.dispose();
      still.dispose();
    },
  };
}
