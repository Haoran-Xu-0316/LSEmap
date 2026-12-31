import { createStreetReflections, loadStreetReflections, disposeStreetReflections } from "./street-reflections.js";
import { prepareCrownGeometry, applyFoliageDetail, isFoliageMaterial, isPlaneBark } from "./foliage-materials.js";
import * as THREE from "three";
import {deviceBudget} from "./device-budget.js";
import {combineAbortSignals, throwIfAborted} from "./abort-utils.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { useTimeBasedDamping, stopControlInertia } from "./control-timing.js";
import { createBuildingPicker } from "./building-picking.js";
import { SurfaceRaycasts } from "./surface-raycasts.js";
import { LocalSceneContext, createStartupGround, installStreetCulling, prepareStreetMargin } from "./scene-context.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createCampusDecoder, disposeCampusDecoder, preloadCampusDecoder } from "./campus-decoder.js";

import { isOverviewBuilding, mapLabel, labelLayout } from "./map-labels.js";
import { cameraFrame, campusBounds, campusFrame, homeDirection, homeFov, maxCameraDistance, roofPosition } from "./camera-framing.js";
import { createRenderPipeline, stablePixelRatio } from "./rendering-quality.js";
import { applyInteriorLighting, disposeInteriorLighting, interiorDaylight } from "./interior-lighting.js";

import { compileCampusShaders, warmNavigationShaders, loadOutdoorEnvironment, installOutdoorBackdrop, DAYLIGHT_DIRECTION } from "./outdoor-environment.js";
import {loadDistrictContext, prepareContextFrontage} from "./district-context.js";
import { createGroundTextureState, loadGroundTextures, disposeGroundTextures } from "./ground-textures.js";
import { ModelCache, recentModel, trimModels } from "./model-cache.js";
import { compressedDetailUrl, loadModelInStages, downloadVerifiedModel, downloadCampusModel, startCampusDownload } from "./model-loading.js";
import {parseSegmentedCampus} from "./segmented-campus.js";
import {CampusGlobe, seatGlobe} from "./campus-globe.js";
import { prepareDetailedModel, prepareStaticModel, disposeModel, applySurfaceDetail, applyNavigationBoundary, refineMaterialFinish, prepareMeshShadows, prepareGlazingSides, isGlazingMaterial } from "./surface-materials.js";

const HOME_DIRECTION = new THREE.Vector3(...homeDirection);
const COMPANION_CODES = {PAN: "FAW", FAW: "PAN"};
const PUBLIC_INTERIOR_CONTEXT = {
  SAL: new Set(["SITE", "LANDSCAPE", "CKK", "MAR", "LAK", "LRB"]),
  MAR: new Set(["SITE", "LANDSCAPE", "LCH", "POR", "KGS", "COW", "GIV"]),
};
const NEARBY_EXTERIOR_LIMIT = 4;
const EXTERIOR_DETAIL_SCALE_METRES = 0.06;
const OVERVIEW_DISTANCE_METRES = 130;
const STREET_CAMERA_CLEARANCE_METRES = 0.25;
const disposeDetailedModel = group => disposeModel(group, true);

// The two towers share a forecourt. Keep individual bounds for picking and
// streaming, but fit the camera, shadows and clipped paving to both shells.
function exteriorFrames(buildings) {
  const frames = new Map();
  for (const building of buildings) {
    if (!building.bounds || frames.has(building.code)) continue;
    const { code, exteriorFramingCorners } = building;
    const frame = { key: code, bounds: boxFromData(building.bounds), corners: exteriorFramingCorners };
    const companion = buildings.find(item => item.code === COMPANION_CODES[code]);
    if (companion?.bounds) {
      frame.key = [code, companion.code].sort().join("+");
      frame.bounds.union(boxFromData(companion.bounds));
      frame.corners = exteriorFramingCorners && companion.exteriorFramingCorners
        ? [...exteriorFramingCorners, ...companion.exteriorFramingCorners] : null;
      frames.set(companion.code, frame);
    }
    frames.set(code, frame);
  }
  return frames;
}

// Static outdoor radiance for glazing: a pale sky, a neutral horizon and stone
// ground. Generate once; no downloaded panorama or per-frame reflection capture.
function createDaylightTexture() {
  const width = 384, height = 192;
  const pixels = new Float32Array(width * height * 4);
  const sky = [0.42, 0.53, 0.62], horizon = [0.8, 0.82, 0.84], ground = [0.22, 0.20, 0.18];
  const sunColor = [1, 0.96, 0.90];
  for (let row = 0; row < height; row++) {
    const latitude = (row / (height - 1) - 0.5) * Math.PI;
    const up = Math.sin(latitude), horizontal = Math.cos(latitude);
    const blend = Math.pow(Math.abs(up), 0.45);
    const pole = up >= 0 ? sky : ground;
    for (let column = 0; column < width; column++) {
      const longitude = (column / width - 0.5) * Math.PI * 2;
      const facingSun = horizontal * Math.cos(longitude) * DAYLIGHT_DIRECTION.x +
        up * DAYLIGHT_DIRECTION.y + horizontal * Math.sin(longitude) * DAYLIGHT_DIRECTION.z;
      const sun = up > 0 ? 8 * Math.exp((facingSun - 1) * 700) : 0;
      const offset = (row * width + column) * 4;
      for (let channel = 0; channel < 3; channel++)
        pixels[offset + channel] = THREE.MathUtils.lerp(horizon[channel], pole[channel], blend) + sun * sunColor[channel];
      pixels[offset + 3] = 1;
    }
  }
  const texture = new THREE.DataTexture(pixels, width, height, THREE.RGBAFormat, THREE.FloatType);
  texture.mapping = THREE.EquirectangularReflectionMapping;
  texture.colorSpace = THREE.LinearSRGBColorSpace;
  texture.needsUpdate = true;
  return texture;
}

const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
// Match the CSS bottom-sheet breakpoint, not the canvas narrowed by a desktop sidebar.
const mobileLayout = matchMedia("(max-width: 700px) and (min-height: 481px), (max-width: 519px)");
const boxFromData = ({ min, max }) =>
  new THREE.Box3(new THREE.Vector3(...min), new THREE.Vector3(...max));

/** Rendering and camera state are separate from the accessible HTML interface. */
export class CampusViewer {
  constructor(container, labels, buildings, onPick, onContextLost, onDetailState = () => {}, modelRevision = "", onBearingChange = null, decoder = null) {
    this.budget = deviceBudget();
    this.container = container;
    this.labelLayer = labels;
    this.buildings = buildings;
    this.detailAssets = new Map();
    for (const building of buildings) {
      for (const record of [building, ...(building.interiorSpaces ?? [])]) {
        for (const asset of [record.detailedExterior, record.detailedInterior]) {
          if (asset?.url) this.detailAssets.set(asset.url, asset);
        }
      }
    }
    this.modelRevision = modelRevision;
    this.onPick = onPick;
    this.onDetailState = onDetailState;
    this.onBearingChange = onBearingChange;
    this.lastBearing = null;
    this.detailRequest = 0;
    this.activeDetail = null;
    this.disposed = false;
    this.loadController = new AbortController();
    this.groundTextures = createGroundTextureState();
    this.groups = new Map();
    this.interiors = new Map();
    this.interiorSources = new WeakMap();
    this.interiorLoads = new Map();
    this.activeInterior = null;
    this.exteriors = new Map();
    this.orbitExteriors = [];
    this.exteriorLoads = new Map();
    this.nearbyExteriors = new Set();
    this.preloadedExteriors = new Set();
    this.exteriorFrames = exteriorFrames(buildings);
    this.exteriorBounds = buildings.filter(building => building.bounds && building.detailedExterior)
      .map(building => ({ building, bounds: boxFromData(building.bounds) }));
    this.exteriorViewChanged = true;
    this.loadingNearbyExteriors = false;
    this.labels = [];
    this.activeCode = null;
    this.mobileDetailInset = 0;
    this.mode = "campus";
    this.labelsVisible = true;
    this.contextVisible = true;
    this.ready = false;
    this.frame = null;
    this.tick = this.tick.bind(this);
    this.viewRequest = 0;
    this.renderPending = true;
    this.renderer = new THREE.WebGLRenderer({
      // Keep Metal clipping stable; the output pipeline smooths edges without MSAA.
      antialias: this.budget.mobile,
      logarithmicDepthBuffer: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(stablePixelRatio(container.clientWidth, container.clientHeight));
    this.renderer.setClearColor(0xe9e8e3);
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = 0.9;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.canvas = this.renderer.domElement;
    // Keep the layout responsive while a rotation is waiting for ResizeObserver.
    this.canvas.style.width = this.canvas.style.height = "100%";
    this.canvas.dataset.resourceProfile = this.budget.mobile ? "mobile" : "desktop";
    this.canvas.tabIndex = 0;
    this.canvas.setAttribute(
      "aria-label",
      "校园3D模型。拖动旋转，右键或Shift拖动平移，滚轮指向缩放。手机单指旋转，双指拖动平移、捏合缩放。方向键平移，加减键缩放，Home返回总览。",
    );
    this.container.append(this.canvas);
    this.scene = new THREE.Scene();
    // This root stays at identity; lights and model parents still update normally.
    this.scene.matrixAutoUpdate = false;
    this.camera = new THREE.PerspectiveCamera(homeFov, 1, 0.02, 6000);
    this.camera.position.set(-280, 330, 370);
    this.renderPipeline = createRenderPipeline(this.renderer, this.scene, this.camera,
      () => this.mode === "campus" && !this.activeCode &&
        this.camera.position.distanceTo(this.controls?.target ?? this.camera.position) > 130);
    // Capture first: use the actual surface distance before OrbitControls dollies.
    this.canvas.addEventListener('wheel', event => this.handleWheel(event),
      { capture: true, passive: false, signal: this.loadController.signal });
    this.zoomTouches = new Map();
    this.canvas.addEventListener('pointerdown', event => {
      if (event.pointerType !== 'touch') return;
      this.zoomTouches.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (this.zoomTouches.size === 2) {
        const [a, b] = this.zoomTouches.values();
        this.prepareSurfaceZoom({ clientX: (a.x + b.x) / 2, clientY: (a.y + b.y) / 2 });
      }
    }, { capture: true, signal: this.loadController.signal });
    this.canvas.addEventListener('pointermove', event => {
      if (this.zoomTouches.has(event.pointerId))
        this.zoomTouches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }, { capture: true, signal: this.loadController.signal });
    for (const type of ['pointerup', 'pointercancel'])
      this.canvas.addEventListener(type, event => this.zoomTouches.delete(event.pointerId),
        { capture: true, signal: this.loadController.signal });
    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controlPosition = new THREE.Vector3();
    this.controlTarget = new THREE.Vector3();
    this.controlRotation = new THREE.Quaternion();
    this.inertiaMoving = false;
    this.controls.enableDamping = true;
    // Follow the pointer closely, and settle before subpixel drift can keep
    // the navigation layer on screen for another second after release.
    this.controls.dampingFactor = reducedMotion.matches ? 1 : 0.18;
    this.resetDampingClock = useTimeBasedDamping(this.controls);
    const updateControls = this.controls.update;
    this.controls.update = (deltaTime) => {
      const outside = this.mode !== "interior";
      if (outside) this.camera.position.y = Math.max(STREET_CAMERA_CLEARANCE_METRES, this.camera.position.y);
      const changed = updateControls(deltaTime);
      const lift = STREET_CAMERA_CLEARANCE_METRES - this.camera.position.y;
      if (outside && lift > 1e-8) {
        // Translate the whole pose so the ground stops descent without
        // steering the view or discarding sideways and angular momentum.
        this.camera.position.y = STREET_CAMERA_CLEARANCE_METRES;
        this.controls.target.y += lift;
        this.camera.updateMatrixWorld();
      }
      return changed;
    };
    this.controls.minDistance = 0.25;
    this.controls.maxDistance = maxCameraDistance;
    this.controls.zoomToCursor = true;
    this.controls.zoomSpeed = 1.25;
    // Labels sit above the canvas, so their wheel events cannot reach controls.
    // Preserve the pointer coordinates and pinch modifiers across that overlay.
    this.labelLayer.addEventListener('wheel', event => {
      event.preventDefault();
      this.canvas.dispatchEvent(new WheelEvent('wheel', {
        bubbles: true, cancelable: true,
        clientX: event.clientX, clientY: event.clientY,
        deltaX: event.deltaX, deltaY: event.deltaY, deltaZ: event.deltaZ,
        deltaMode: event.deltaMode, ctrlKey: event.ctrlKey,
        shiftKey: event.shiftKey, metaKey: event.metaKey,
      }));
    }, { passive: false, signal: this.loadController.signal });
    this.controls.maxPolarAngle = Math.PI;
    this.controls.screenSpacePanning = true;
    this.controls.target.set(10, 0, -10);
    this.skySurround = installOutdoorBackdrop(this);
    this.streetReflections = createStreetReflections(this.skySurround.material.uniforms);
    this.restoreStreetMeshes = installStreetCulling(this);
    this.controls.addEventListener("change", () => {
      // Inertia and keyboard/tween motion also reserve the navigation frame.
      this.lastNavigationAt = performance.now();
      this.exteriorViewChanged = true;
      this.needsRender = true;
    });
    this.interacting = false;
    this.lastNavigationAt = 0;
    this.controls.addEventListener("start", () => {
      if (this.frame === null) this.resetDampingClock();
      this.transition = null;
      this.homePose = null;
      this.interacting = true;
      this.lastNavigationAt = performance.now();
      this.needsRender = true;
    });
    this.controls.addEventListener("end", () => {
      this.interacting = false;
      this.lastNavigationAt = performance.now();
      this.needsRender = true;
    });
    this.hemisphere = new THREE.HemisphereLight(0xf4f6ff, 0xa9a498, 0.89);
    this.scene.add(this.hemisphere);
    const sun = new THREE.DirectionalLight(0xfff4e4, 2.55);
    sun.position.copy(DAYLIGHT_DIRECTION).multiplyScalar(290);
    sun.castShadow = true;
    sun.shadow.mapSize.set(this.budget.shadowSize, this.budget.shadowSize);
    Object.assign(sun.shadow.camera, {
      left: -310,
      right: 310,
      top: 310,
      bottom: -310,
      near: 1,
      far: 650,
    });
    sun.shadow.normalBias = 0.04;
    sun.shadow.bias = -0.0005;
    this.sun = sun;
    this.scene.add(sun.target);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.scene.add(sun);
    const fill = new THREE.DirectionalLight(0xe7edff, 0.62);
    fill.position.set(100, 70, -130);
    this.fill = fill;
    this.scene.add(fill);
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const environment = createDaylightTexture();
    this.environmentTarget = pmrem.fromEquirectangular(environment);
    this.scene.environment = this.environmentTarget.texture;
    this.scene.environmentIntensity = 0.35;
    environment.dispose();
    pmrem.dispose();
    this.draco = decoder ?? createCampusDecoder(this.budget.decoderWorkers);
    this.loader = new GLTFLoader().setDRACOLoader(this.draco);
    this.detailCache = new ModelCache(
      async (url, signal) => (await this.loadAsset(url, undefined, undefined, {signal})).scene,
      (group) => { prepareDetailedModel(group, this.environmentTarget.texture, this.groundTextures); this.applyEnvironmentRotation(group); this.scene.add(group); },
      disposeDetailedModel,
      this.budget.mobile ? 1 : (matchMedia("(max-width: 720px)").matches ? 2 : 3),
    );
    this.raycaster = new THREE.Raycaster();
    this.surfaceRaycasts = new SurfaceRaycasts(this.budget.mobile);
    this.pickBuilding = createBuildingPicker(this.surfaceRaycasts);
    this.pickSurface = this.pickBuilding;
    this.pointer = new THREE.Vector2();
    // Pointer capture lets a drag starting on a label continue on the model.
    // A stationary tap still activates that label; keyboard clicks stay native.
    this.labelLayer.addEventListener('contextmenu', event => event.preventDefault(),
      { signal: this.loadController.signal });
    this.labelLayer.addEventListener('pointerdown', event => {
      if (!this.ready) return;
      const button = event.target.closest('button');
      if (!button) return;
      // OrbitControls captures the first finger. Move the browser's implicit
      // capture for the other fingers off the label too, so their release or
      // cancellation reaches the same canvas as the forwarded press.
      if (event.isTrusted && event.pointerType === 'touch' && !event.isPrimary)
        this.canvas.setPointerCapture(event.pointerId);
      this.labelPointer = event.isPrimary ? { id: event.pointerId, button } : null;
      this.canvas.dispatchEvent(new PointerEvent('pointerdown', {
        pointerId: event.pointerId, pointerType: event.pointerType,
        isPrimary: event.isPrimary, button: event.button, buttons: event.buttons,
        clientX: event.clientX, clientY: event.clientY,
        shiftKey: event.shiftKey, ctrlKey: event.ctrlKey, metaKey: event.metaKey,
        bubbles: true, cancelable: true,
      }));
    }, { signal: this.loadController.signal });
    this.canvas.addEventListener("pointerdown", (event) => {
      if (event.isTrusted) this.labelPointer = null;
      clearTimeout(this.pickTimer);
      this.surfaceZoom = null;
      if (!event.isPrimary) {
        this.pointerStart = null;
        return;
      }
      this.pointerStart = {
        moved: false,
        x: event.clientX,
        y: event.clientY,
        time: performance.now(),
        id: event.pointerId,
      };
    });
    this.canvas.addEventListener("pointermove", (event) => this.trackPointer(event));
    this.canvas.addEventListener("pointercancel", () => { this.pointerStart = null; this.labelPointer = null; });
    this.canvas.addEventListener("pointerup", (event) => this.pick(event));
    this.canvas.addEventListener("dblclick", (event) => this.focusSurface(event));
    this.canvas.addEventListener("keydown", (event) => this.onKey(event));
    this.canvas.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      this.ready = false;
      onContextLost();
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) this.cancelFrame();
      else this.needsRender = true;
    }, { signal: this.loadController.signal });
    if (this.budget.mobile) {
      // A suspended frame must not carry the previous viewport's drag into
      // the next orientation. Keep live gestures and camera flights intact.
      matchMedia("(orientation: portrait)").addEventListener("change", () => {
        if (!this.inertiaMoving || this.interacting || this.transition) return;
        stopControlInertia(this.controls);
        this.inertiaMoving = false;
        this.needsRender = true;
      }, {signal:this.loadController.signal});
    }
    // WebKit can deliver an intermediate viewport while CSS switches between
    // the side panel and bottom sheet. Resize once before the next draw.
    this.resizeObserver = new ResizeObserver(() => {
      this.resizePending = true;
      this.requestFrame();
    });
    this.resizeObserver.observe(container);
    this.configureNavigation();
    this.resize();
    this.requestFrame();
  }

  get needsRender() {
    return this.renderPending;
  }

  set needsRender(pending) {
    this.renderPending = pending;
    if (pending) this.requestFrame();
  }

  requestFrame() {
    if (this.frame === null && !this.disposed && !document.hidden)
      this.frame = requestAnimationFrame(this.tick);
  }

  cancelFrame() {
    if (this.frame !== null) cancelAnimationFrame(this.frame);
    this.frame = null;
  }

  applyEnvironmentRotation(group) {
    group.traverse(object => {
      for (const material of Array.isArray(object.material) ? object.material : [object.material])
        if (material?.envMap) material.envMapRotation?.copy(this.scene.environmentRotation);
    });
  }

  async loadAsset(url, onProgress, beforeDecode, {priority = "high", signal: requestSignal} = {}) {
    const cancellation = combineAbortSignals([this.loadController.signal, requestSignal]);
    const signal = cancellation.signal;
    // Fixed model names must follow the freshly loaded catalogue across releases.
    // Detailed models already carry their content hash in the filename.
    if (this.modelRevision && url.startsWith("/models/") && !url.startsWith("/models/details/")) {
      url += `?v=${encodeURIComponent(this.modelRevision)}`;
    }
    if (!signal.aborted) preloadCampusDecoder(this.draco);
    const transferController = new AbortController();
    const asset = this.detailAssets.get(url);
    const compressed = import.meta.env.PROD && typeof DecompressionStream === "function"
      ? compressedDetailUrl(asset) : undefined;
    const download = url.startsWith("/models/campus.glb") ? downloadCampusModel : downloadVerifiedModel;
    return loadModelInStages(
      progress => download(compressed ?? url, {
        signal: transferController.signal, onProgress: progress, priority,
        expectedSha256: asset?.sha256, expectedBytes: asset?.bytes,
        fallbackUrl: compressed ? url : undefined,
      }),
      bytes => this.loader.parseAsync(bytes, THREE.LoaderUtils.extractUrlBase(url)),
      {
        signal,
        onProgress,
        beforeDecode,
        idleTimeout: Infinity,
        cancelDownload: () => transferController.abort(),
        discardModel: model => disposeDetailedModel(model.scene),
      },
    ).finally(cancellation.dispose);
  }

  async readCampus(transfer, background = false) {
    const signal = this.loadController.signal;
    let navigation = false;
    // Each segment releases hundreds of views together. Share one idle gate
    // across the batch instead of polling once per Draco primitive.
    let idle, setDecodePaused;
    const waitForCamera = () => {
      if (signal.aborted) return false;
      if (!this.navigationIsBusy()) return;
      if (idle) return idle;
      setDecodePaused?.(true);
      idle = this.waitForBackgroundFrame().finally(() => {
        idle = null;
        setDecodePaused?.(false);
      });
      return idle;
    };
    let parseError;
    const parsed = transfer.segments?.then(segments => segments && parseSegmentedCampus(
      segments, new GLTFLoader().setDRACOLoader(this.draco), background ? waitForCamera : null, signal,
    )).catch(error => { parseError = error; return null; });
    let decodeOwnsModel = false, gltf;
    try {
      gltf = await loadModelInStages(
        () => transfer.promise,
        async ({url, bytes}, pause) => {
          navigation = Boolean(url && url === transfer.navigationUrl);
          decodeOwnsModel = true;
          setDecodePaused = pause;
          if (idle) pause(true);
          const model = await parsed;
          if (!model) throwIfAborted(signal);
          // A missing segment layout can use the standard loader. An actual
          // background decoder failure must not resubmit the whole scene
          // outside the camera gate while the navigation layer is working.
          if (background && parseError) throw parseError;
          return model ?? this.loader.parseAsync(bytes, THREE.LoaderUtils.extractUrlBase(url));
        },
        {signal, idleTimeout:Infinity, cancelDownload:transfer.cancel,
          beforeDecode:background ? () => this.waitForBackgroundFrame() : undefined,
          discardModel:model => disposeDetailedModel(model.scene)},
      );
    } catch (error) {
      // The parser can finish while the full model's hash is still being
      // checked. Never attach that result after an aborted or failed transfer.
      if (!decodeOwnsModel) void parsed?.then(model => { if (model) disposeDetailedModel(model.scene); });
      throw error;
    }
    return {campus: gltf.scene, navigation};
  }

  async prepareCampus(campus, navigation, {background = false} = {}) {
    const groups = new Map();
    const meshes = [];
    campus.traverse((object) => {
      const code = object.userData.buildingCode;
      if (code) groups.set(code, object);
      if (object.isMesh) meshes.push(object);
    });
    const contextMeshes = new Set();
    groups.get("CONTEXT")?.traverse((object) => {
      if (object.isMesh) contextMeshes.add(object);
    });

    // A downloaded campus can contain thousands of independent materials.
    // Yield between groups of meshes while the navigation layer is live.
    let started = performance.now();
    for (let index = 0; index < meshes.length; index++) {
      if (background && index && index % 24 === 0 && performance.now() - started >= 6) {
        if (!await this.waitForBackgroundFrame()) throw new DOMException("Viewer disposed", "AbortError");
        started = performance.now();
      }
      const object = meshes[index];
      prepareCrownGeometry(object);
      prepareMeshShadows(object);
      const materials = Array.isArray(object.material)
        ? object.material
        : [object.material];
      let owner = object;
      while (owner && !owner.userData.buildingCode) owner = owner.parent;
      const buildingFront = this.streetReflections.fronts.get(owner?.userData.buildingCode);
      object.material = materials.map((material) => {
        const copy = material.clone();
        prepareGlazingSides(copy);
        // Use baked colours at startup. The wire fence needs the full
        // coverage shader or it obscures the entire court.
        if (navigation && !copy.userData.wireMesh) {
          if (owner?.userData.buildingCode === "SITE") applyNavigationBoundary(copy);
          if (contextMeshes.has(object)) prepareContextFrontage(object, copy);
          // Rebuild smooth crown normals once on the small welded mesh.
          const planeBark = isPlaneBark(copy.name);
          if (planeBark || isFoliageMaterial(copy)) {
            if (!object.geometry.getAttribute("normal")) object.geometry.computeVertexNormals();
            copy.flatShading = false;
            if (planeBark) applySurfaceDetail(copy);
            else applyFoliageDetail(copy);
          }
          return copy;
        }
        // The pub's shopfront continues the Sheffield Street side elevation
        // on St Clement's Lane. The same atlas tile faces Parish Hall.
        const pub = contextMeshes.has(object) && copy.name.startsWith("WEB_WhiteHorse_");
        const front = pub ? this.streetReflections.fronts.get("SHF") : buildingFront;
        refineMaterialFinish(copy, this.environmentTarget.texture, front);
        if (contextMeshes.has(object) && !pub && !isGlazingMaterial(copy)) {
          // Calm opaque surroundings without overwriting the same glass
          // reflection finish used by selected campus buildings.
          // Retain authored wall/roof colour roles before shader uniforms exist.
          const luminance = copy.color.r * .2126 + copy.color.g * .7152 + copy.color.b * .0722;
          copy.color.lerp(new THREE.Color(luminance, luminance, luminance), .14);
          const roof = /lead|slate/i.test(copy.name);
          copy.roughness = roof ? .82 : .94;
          copy.metalness = roof ? .2 : 0;
        }
        applySurfaceDetail(copy, this.groundTextures, front);
        if (contextMeshes.has(object)) prepareContextFrontage(object, copy);
        return copy;
      });
      if (owner?.userData.buildingCode === "SITE" || owner?.userData.buildingCode === "LANDSCAPE") {
        for (const surface of object.material) prepareStreetMargin(surface, this.streetBounds, this.scene.background);
      }
      if (object.material.length === 1) object.material = object.material[0];
    }
    groups.get("SITE")?.traverse((object) => {
      if (object.isMesh) object.castShadow = false;
    });
    for (const object of contextMeshes) object.castShadow = false;
    prepareStaticModel(campus);
    campus.updateMatrixWorld(true);
    return groups;
  }

  attachCampus(campus, groups, navigation = false) {
    this.localContext?.dispose();
    this.campus = campus;
    this.groups = groups;
    this.scene.add(campus);
    const landmark = seatGlobe(groups.get("SITE"));
    if (landmark) {
      if (navigation) this.globe = new CampusGlobe(landmark);
      else this.globe?.attachFull(landmark);
      this.canvas.dataset.globeReady = this.globe && !this.globe.upgraded ? "preview" : "full";
    }
    const codes = new Set(this.buildings.map(b => b.code));
    this.localContext = new LocalSceneContext([this.groups.get("SITE"), this.groups.get("LANDSCAPE")]);
    this.localContext.onPavingReady = () => {
      this.clearStartupGround();
      this.needsRender = true;
    };
    this.scene.add(this.localContext.root);
    this.pickable = [...this.groups]
      .filter(([code]) => codes.has(code))
      .map(([, object]) => object);
  }

  // compileAsync only prepares shader programs. The first actual draw still
  // allocates every vertex/index buffer and uploads the textures. Run that
  // work in small idle batches, without rendering the full campus over the map.
  async warmCampus(campus, syncDaylight) {
    const {renderer, camera} = this;
    // Queue a representative from each shader family first, then keep
    // related uploads together. Only the offscreen queue changes order.
    // Every mesh still compiles with its own geometry and materials.
    const families = new Map();
    campus.traverse(mesh => {
      if (!mesh.isMesh || /globe_cartography/.test(mesh.material.name)) return;
      const key = mesh.material.customProgramCacheKey?.() ?? mesh.material;
      if (!families.has(key)) families.set(key, []);
      families.get(key).push(mesh);
    });
    const meshes = Array.from(families.values(), family => family.pop());
    for (const family of families.values()) meshes.push(...family);
    const stage = new THREE.Scene();
    const sun = this.sun.clone();
    stage.add(sun, this.fill.clone(), this.hemisphere.clone());
    const target = new THREE.WebGLRenderTarget(1, 1, {depthBuffer:false});
    try {
      // Compilation queues GPU work asynchronously, but Three still walks
      // every material on the main thread. Compile the next upload batch
      // against the live lights, without adding a second set of stage lights.
      const uploads = new THREE.Group();
      stage.add(uploads);
      const baseBytes = (this.budget.mobile ? 3 : 6) * 1024 * 1024;
      let limit = baseBytes;
      // The first few batches tend to contain many distinct shader variants.
      let batchSize = 16;
      // Reuse an idle slot only while the browser reports enough headroom.
      // Timers and timed-out callbacks keep the single-batch fallback.
      let deadline, slotStart;
      const signal = this.loadController.signal;
      // On an idle canvas the browser may not present another frame. Submit
      // only outstanding programs and let disposal release the temporary target.
      function waitForPrograms(ready) {
        if (!ready) return;
        const submit = setTimeout(() => {
          if (!signal.aborted) renderer.getContext().flush();
        }, 32);
        let cancel;
        const cancelled = new Promise(resolve => {
          cancel = resolve;
          if (signal.aborted) resolve();
          else signal.addEventListener("abort", cancel, {once:true});
        });
        return Promise.race([ready, cancelled]).finally(() => {
          clearTimeout(submit);
          signal.removeEventListener("abort", cancel);
        });
      }
      const idleSlot = () => this.waitForBackgroundFrame(undefined, signal, slot => {
        deadline = slot;
        slotStart = performance.now();
      });
      if (!await idleSlot()) return false;
      syncDaylight();
      for (let index = 0; index < meshes.length;) {
        const started = performance.now();
        let bytes = 0;
        while (index < meshes.length && uploads.children.length < batchSize && bytes < limit) {
          const {geometry, material} = meshes[index++];
          for (const attr of Object.values(geometry.attributes)) bytes += attr.array.byteLength;
          bytes += geometry.index?.array.byteLength ?? 0;
          // Share immutable attributes and materials; the original object and
          // its picking/scene hierarchy never move into the temporary scene.
          const proxy = new THREE.Mesh(geometry, material);
          proxy.frustumCulled = false;
          proxy.receiveShadow = true;
          uploads.add(proxy);
        }
        const ready = compileCampusShaders(this, uploads, {target});
        const setupMs = performance.now() - started;
        const reuseSlot = deadline && performance.now() - slotStart < 3 && deadline.timeRemaining() > 7;
        const [, canUpload] = await Promise.all([waitForPrograms(ready), reuseSlot || idleSlot()]);
        if (!canUpload || this.disposed || signal.aborted) return false;
        if (this.navigationIsBusy() && !await idleSlot()) return false;
        // A gesture or daylight update may have interrupted GPU compilation.
        syncDaylight();
        const drawStart = performance.now();
        const previous = renderer.getRenderTarget();
        const pendingShadow = renderer.shadowMap.needsUpdate;
        stage.environment = this.scene.environment;
        sun.shadow.map = this.sun.shadow.map;
        const ranges = new Map();
        try {
          // A single triangle binds the full VAO. Keep the visible shadow map.
          for (const {geometry} of uploads.children) {
            if (ranges.has(geometry)) continue;
            ranges.set(geometry, geometry.drawRange.count);
            geometry.drawRange.count = 3;
          }
          renderer.shadowMap.needsUpdate = false;
          renderer.setRenderTarget(target);
          renderer.render(stage, camera);
        } finally {
          renderer.setRenderTarget(previous);
          renderer.shadowMap.needsUpdate = pendingShadow;
          for (const [geometry, count] of ranges) geometry.drawRange.count = count;
          uploads.clear();
        }
        const cost = performance.now() - drawStart + setupMs;
        // Grow only when the previous upload left most of a frame free.
        if (cost > 7) {
          batchSize = Math.max(8, batchSize >> 1);
          limit = Math.max(baseBytes / 2, limit / 2);
        } else if (cost < 4) {
          batchSize = Math.min(80, batchSize + 12);
          limit = Math.min(2 * baseBytes, limit + baseBytes / 4);
        }
      }
      return true;
    } finally { target.dispose(); }
  }

  // The two models share the same world coordinates. Keep the original camera,
  // selection, control target and DOM labels while replacing the pick surfaces.
  async refineCampus(download, startTransfer = false) {
    // A foreground overview on a fast connection can fetch low-priority
    // ranges during first paint. readCampus still gates every decode on
    // camera input. Explicit selections and constrained links go first.
    if (!startTransfer && !await this.waitForBackgroundFrame()) return;
    preloadCampusDecoder(this.draco);
    const {campus} = await this.readCampus(download(this.loadController.signal), true);
    try {
      if (!await this.waitForBackgroundFrame()) return;
      let environment = this.environmentTarget.texture;
      const syncDaylight = () => {
        // Daylight can arrive during either material preparation or GPU uploads.
        const current = this.environmentTarget.texture;
        if (environment === current) return;
        campus.traverse(object => {
          if (object.material?.envMap === environment) object.material.envMap = current;
        });
        environment = current;
      };
      const groups = await this.prepareCampus(campus, false, {background:true});
      if (groups.size !== this.groups.size || [...this.groups.keys()].some(code => !groups.has(code)))
        throw Error("Campus groups differ from the navigation layer");
      if (!await this.warmCampus(campus, syncDaylight) || !await this.waitForBackgroundFrame()) return;
      syncDaylight();
      // The retained orbit layer is only ever shown without a selection.
      if (this.activeCode) this.tintBuildings(null);
      this.navigationCampus = this.campus;
      this.navigationGroups = this.groups;
      this.navigationCampus.visible = false;
      this.attachCampus(campus, groups);
      this.applyEnvironmentRotation(campus);
      this.highlight(this.activeCode);
      this.toggleContext(this.contextVisible);
      this.renderPipeline.resetHistory();
      this.canvas.dataset.campusQuality = "full";
      if (!this.budget.mobile) this.surfaceRaycasts.prepare(campus);
    } finally {
      if (this.campus !== campus) disposeDetailedModel(campus);
    }
  }

  async load(onProgress, {sourceModelSha256 = this.modelRevision || undefined, startupDownload, deferDistrict = false} = {}) {
    const transfer = startupDownload ?? startCampusDownload({
      mobile:this.budget.mobile, sourceModelSha256, onProgress, signal:this.loadController.signal,
    });
    // Prepare distant streets early only with spare bandwidth. A constrained
    // connection receives the identical district once the map is usable.
    const district = transfer.navigationUrl && !this.activeCode && !deferDistrict
      ? loadDistrictContext(this) : null;
    const {campus, navigation} = await this.readCampus(transfer);
    const groups = await this.prepareCampus(campus, navigation);
    if (navigation) {
      await warmNavigationShaders(this, campus);
      if (this.loadController.signal.aborted) {
        disposeDetailedModel(campus);
        throwIfAborted(this.loadController.signal);
      }
    }
    this.attachCampus(campus, groups, navigation);
    this.canvas.dataset.campusQuality = navigation ? "navigation" : "full";
    // Present one real frame immediately before the four still samples.
    if (navigation) this.lastNavigationAt = performance.now();
    this.campusBounds = boxFromData(campusBounds(this.buildings));
    for (const building of this.buildings) {
      if (isOverviewBuilding(building)) this.addLabel(building);
    }
    this.ready = true;
    this.renderer.shadowMap.needsUpdate = true;
    if (this.activeCode) {
      // A directly opened facade may already be on screen. Attach streets and
      // labels to its current pose without interrupting a drag or refitting it.
      this.highlight(this.activeCode);
      this.toggleContext(this.contextVisible);
      this.loadCompanion(this.activeCode);
    } else {
      this.home(false);
    }
    this.needsRender = true;
    this.canvas.dataset.ready = "true";
    if (!navigation && !this.budget.mobile) void this.waitForBackgroundFrame().then(ready => {
      if (ready) this.surfaceRaycasts.prepare(this.campus);
    });
    this.environmentReady = Promise.all([loadOutdoorEnvironment(this), loadGroundTextures(this),
      district ?? loadDistrictContext(this), loadStreetReflections(this)]);
    // Explicit selections stay available on metered connections. Let the
    // transfer enable background detail when the measured link recovers.
    this.prefetchNearbyExteriors = !navigation && !this.budget.mobile;
    if (navigation) transfer.whenRefinable?.(this.loadController.signal, (refine, {cacheOnly = false} = {}) => {
      this.prefetchNearbyExteriors = !cacheOnly && !this.budget.mobile;
      const startTransfer = !deferDistrict && !this.activeCode && !document.hidden && !this.interacting;
      this.refinement = this.refineCampus(refine, startTransfer).catch(error => {
        if (!this.disposed && error.name !== "AbortError")
          console.warn("Keeping the navigation model while detail is unavailable", error);
      });
    }, this.environmentReady);
  }

  // Explicit desktop preloads belong to the caller (e.g. the full gallery renderer).
  // Interactive browsing uses the same requests with a bounded working set.
  loadExterior(building, background = false) {
    if (!background && !this.budget.mobile) this.preloadedExteriors.add(building.code);
    return this.requestExterior(building, background);
  }

  trimExteriors() {
    const retained = new Set([
      this.activeCode, COMPANION_CODES[this.activeCode],
      ...this.preloadedExteriors, ...this.nearbyExteriors,
    ]);
    return trimModels(this.exteriors, retained, disposeDetailedModel,
      this.budget.exteriorLimit, this.budget.exteriorBytes);
  }

  cancelExteriorLoads(selected) {
    for (const [code, request] of this.exteriorLoads) {
      if (!this.disposed && (code === selected || code === COMPANION_CODES[selected] ||
          this.preloadedExteriors.has(code))) continue;
      this.exteriorLoads.delete(code);
      request.controller.abort(new DOMException("Exterior changed", "AbortError"));
    }
  }

  async requestExterior(building, background = false) {
    const {code} = building;
    const cached = recentModel(this.exteriors, code);
    if (cached) return cached;
    if (this.exteriorLoads.has(code)) return this.exteriorLoads.get(code).promise;
    const request = {controller: new AbortController(), promise: null};
    const {signal} = request.controller;
    const wait = () => this.waitForBackgroundFrame(
      () => this.activeCode === code && this.mode !== "interior", signal,
    );
    request.promise = (async () => {
      const { scene: group } = await this.loadAsset(
        building.detailedExterior.url, undefined,
        background ? wait : undefined,
        {priority: background ? "low" : "high", signal},
      );
      if (background) await wait();
      if (this.disposed || signal.aborted) {
        disposeDetailedModel(group);
        throw new DOMException("Exterior changed", "AbortError");
      }
      prepareDetailedModel(group, this.environmentTarget.texture, this.groundTextures, this.streetReflections.fronts.get(code));
      this.applyEnvironmentRotation(group);
      group.userData.buildingCode = code;
      this.scene.add(group);
      this.exteriors.set(code, group);
      this.trimExteriors();
      // The first selection may precede the campus. load() reconciles all
      // prepared groups with the current selection when the base arrives.
      if (this.ready) this.toggleContext(this.contextVisible);
      return group;
    })();
    this.exteriorLoads.set(code, request);
    try { return await request.promise; }
    finally {
      if (this.exteriorLoads.get(code) === request) this.exteriorLoads.delete(code);
    }
  }

  navigationIsBusy() {
    return document.hidden || this.mode === "interior" || this.interacting || Boolean(this.transition) ||
      performance.now() - this.lastNavigationAt < 200;
  }

  // Download/decode off the navigation path; attach only after inertia settles.
  // An explicitly selected building keeps priority over background decoration.
  waitForBackgroundFrame(isPriority = () => false, signal = this.loadController.signal, onIdle) {
    return new Promise((resolve) => {
      let timer = null, idle = null;
      const finish = (ready) => {
        clearTimeout(timer);
        if (idle !== null) cancelIdleCallback(idle);
        signal.removeEventListener("abort", aborted);
        resolve(ready);
      };
      const aborted = () => finish(false);
      const busy = () => !isPriority() && this.navigationIsBusy();
      const completeIfCurrent = deadline => {
        idle = null;
        if (signal.aborted || this.disposed) return finish(false);
        // A wheel start/end can occur between the idle request and its callback.
        if (busy()) return check();
        onIdle?.(deadline);
        finish(true);
      };
      const check = () => {
        if (signal.aborted || this.disposed) return finish(false);
        if (busy()) {
          timer = setTimeout(check, 50);
          return;
        }
        if (isPriority()) return finish(true);
        if (typeof requestIdleCallback === "function") {
          idle = requestIdleCallback(completeIfCurrent, { timeout: 100 });
        } else timer = setTimeout(completeIfCurrent, 0);
      };
      signal.addEventListener("abort", aborted, { once: true });
      check();
    });
  }

  get exteriorDetailDistance() {
    const focalLength = this.viewportHeight / (2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)));
    return focalLength * EXTERIOR_DETAIL_SCALE_METRES;
  }

  async loadCampusExteriors() {
    if (!this.needsNearbyExteriors) return;
    this.exteriorViewChanged = false;
    this.loadingNearbyExteriors = true;
    try {
      this.camera.updateMatrixWorld();
      const projection = new THREE.Matrix4().multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse);
      const frustum = new THREE.Frustum().setFromProjectionMatrix(projection);
      // Near views can resolve fine trim. Distant buildings already use the
      // detailed facade and materials carried by the campus asset.
      const detailDistance = this.exteriorDetailDistance;
      // A cached overview on a slow link and a phone both limit close-ups
      // to the requested landmark. Never enqueue its neighbours in that case.
      const candidates = this.prefetchNearbyExteriors
        ? this.exteriorBounds
        : this.exteriorBounds.filter(({building}) => building.code === this.landmarkHost);
      const nearby = candidates.map(({building, bounds}) => ({
        building, bounds, distance: bounds.distanceToPoint(this.camera.position),
      })).filter(({bounds, distance}) => distance <= detailDistance && frustum.intersectsBox(bounds))
        .sort((a, b) => Number(b.building.code === this.landmarkHost) -
          Number(a.building.code === this.landmarkHost) || a.distance - b.distance)
        .slice(0, NEARBY_EXTERIOR_LIMIT);
      this.nearbyExteriors = new Set(nearby.map(({building}) => building.code));
      if (this.trimExteriors()) this.toggleContext(this.contextVisible);
      for (const {building} of nearby) {
        if (recentModel(this.exteriors, building.code)) continue;
        if (!await this.waitForBackgroundFrame() || this.exteriorViewChanged || this.activeCode) return;
        try { await this.requestExterior(building, true); }
        catch (error) {
          if (error.name === "AbortError") return;
          if (!this.disposed) console.warn(`Exterior unavailable: ${building.code}`, error);
        }
      }
    } finally {
      this.loadingNearbyExteriors = false;
      if (this.needsNearbyExteriors) this.requestFrame();
    }
  }

  get needsNearbyExteriors() {
    // Wait for the two-model swap to finish before loading an on-demand facade.
    const landmarkReady = this.landmarkHost && this.canvas.dataset.campusQuality === "full";
    return this.ready && this.exteriorViewChanged && !this.loadingNearbyExteriors &&
      (this.prefetchNearbyExteriors || Boolean(landmarkReady)) && !this.activeCode && this.mode === "campus";
  }

  // A previously visited facade is a separate scene root. At a distance it
  // would otherwise draw over the orbit layer even when the campus is hidden.
  // Keep nearby buildings at full detail if the orbit pivot is across a street.
  useDistantFacades(groups) {
    if (!this.exteriors.size) return;
    const near = Math.max(OVERVIEW_DISTANCE_METRES, this.exteriorDetailDistance);
    for (const [code, detail] of this.exteriors) {
      if (!detail.visible) continue;
      const base = groups.get(code);
      const bounds = this.exteriorFrames.get(code)?.bounds;
      if (!base || base.visible || !bounds || bounds.distanceToPoint(this.camera.position) <= near) continue;
      this.orbitExteriors.push(detail, base);
      detail.visible = false;
      base.visible = true;
    }
  }

  addLabel(building) {
    const button = mapLabel(this.labelLayer, building, this.onPick);
    const position = new THREE.Vector3(...roofPosition(building.bounds));
    this.labels.push({ code: building.code, button, position });
  }

  resize() {
    this.resizePending = false;
    const width = this.container.clientWidth;
    const height = this.container.clientHeight;
    if (!width || !height) return;
    // Read layout only when the container changed or a view explicitly refits.
    const ratio = stablePixelRatio(width, height);
    if (width === this.viewportWidth && height === this.viewportHeight && ratio === this.renderer.getPixelRatio()) return;
    this.viewportWidth = width;
    this.viewportHeight = height;
    // Commit the new grid and pixel density together, without an intermediate
    // allocation at the previous orientation or an inline fixed CSS size.
    this.renderer.setDrawingBufferSize(width, height, ratio);
    this.renderPipeline.resize(width, height);
    this.camera.aspect = width / height;
    this.updateCameraProjection();
    // Refitting an untouched overview after rotation keeps the campus in
    // frame. Respect an orbit, zoom, street camera or navigation in flight.
    const home = this.homePose;
    if (home && !this.activeCode && !this.transition && !this.interacting &&
        this.camera.position.distanceToSquared(home.position) < 1e-6 &&
        this.controls.target.distanceToSquared(home.target) < 1e-6) this.frameCampus(false);
    this.exteriorViewChanged = true;
    this.needsRender = true;
  }

  setMobileDetailInset(inset) {
    if (Math.abs(this.mobileDetailInset - inset) < 1) return;
    this.mobileDetailInset = inset;
    this.updateCameraProjection();
    this.needsRender = true;
  }

  mobileDetailFraction() {
    if (!mobileLayout.matches || !this.activeCode || !this.viewportHeight) return 1;
    return Math.max(0.25, 1 - this.mobileDetailInset / this.viewportHeight);
  }

  updateCameraProjection() {
    const width = this.viewportWidth;
    const height = this.viewportHeight;
    const fraction = this.mobileDetailFraction();
    if (this.galleryFov && width > 0 && height > 0) {
      // Keep the sightline clear of nearby trees. Adapt the 5:4 capture to
      // the visible canvas by opening the lens instead of backing into a wall.
      const scale = Math.max(1 / fraction, 1.25 * height / width);
      const tangent = Math.tan(THREE.MathUtils.degToRad(this.galleryFov / 2));
      this.camera.fov = Math.min(110, 2 * THREE.MathUtils.radToDeg(Math.atan(tangent * scale)));
    }
    if (width > 0 && height > 0 && fraction < 1) {
      // Shift the framing above the sheet while keeping the orbit pivot fixed.
      this.camera.setViewOffset(width, height, 0, height * (1 - fraction) / 2, width, height);
    } else {
      this.camera.clearViewOffset();
    }
  }

  fit(bounds, animate = true, direction = HOME_DIRECTION, framingCorners = null) {
    const box = bounds instanceof THREE.Box3
      ? {min: bounds.min.toArray(), max: bounds.max.toArray()} : bounds;
    const frame = cameraFrame(box, this.viewportWidth, this.viewportHeight, {
      direction: direction.toArray(), fov: this.camera.fov, corners: framingCorners,
      subject: Boolean(this.activeCode) || this.mode === "interior",
      fraction: this.mobileDetailFraction(),
    });
    this.moveCamera(new THREE.Vector3(...frame.position), new THREE.Vector3(...frame.target), animate);
  }

  frameCampus(animate) {
    const frame = campusFrame(this.buildings, this.viewportWidth, this.viewportHeight, this.homeLayout?.matches);
    const position = new THREE.Vector3(...frame.position);
    const target = new THREE.Vector3(...frame.target);
    this.moveCamera(position, target, animate);
    this.homePose = {position, target};
  }

  moveCamera(position, target, animate = true) {
    this.homePose = null;
    clearTimeout(this.pickTimer);
    this.surfaceZoom = null;
    if (!animate || reducedMotion.matches) {
      // Consume the previous drag's residual motion before installing a new scene pose.
      const nextPosition = position.clone();
      const nextTarget = target.clone();
      const damping = this.controls.enableDamping;
      this.controls.enableDamping = false;
      this.controls.update();
      this.camera.position.copy(nextPosition);
      this.controls.target.copy(nextTarget);
      this.transition = null;
      this.controls.update();
      this.controls.enableDamping = damping;
      this.needsRender = true;
      return;
    }
    stopControlInertia(this.controls);
    this.inertiaMoving = false;
    this.transition = {
      start: performance.now(),
      duration: 620,
      fromPosition: this.camera.position.clone(),
      fromTarget: this.controls.target.clone(),
      position,
      target,
    };
    this.needsRender = true;
  }

  applyGalleryCamera({ position, target, fov }) {
    // Different rooms and streets can lie behind walls. Cut directly to the
    // recorded sightline and let the lens adapt to the current visible area.
    this.galleryFov = fov;
    this.controls.minDistance = 0.15;
    this.updateCameraProjection();
    this.moveCamera(new THREE.Vector3(...position), new THREE.Vector3(...target), false);
  }

  home(animate = true, capture = null) {
    if (this.disposed) return;
    this.landmarkHost = capture?.landmarkHost;
    this.nearbyExteriors.clear();
    this.showCampus();
    this.highlight(null);
    this.cancelExteriorLoads(this.landmarkHost ?? null);
    if (!this.ready) {
      this.contextVisible = true;
      for (const group of this.exteriors.values()) group.visible = false;
      this.transition = null;
      return;
    }
    this.toggleContext(true);
    this.mode = "campus";
    if (capture) {
      this.resize();
      this.applyGalleryCamera(capture.view);
    } else {
      this.frameCampus(animate);
    }
    this.exteriorViewChanged = true;
    this.fitSunShadow(this.campusBounds);
  }

  setInteriorLighting(interior, record) {
    const daylight = interior ? interiorDaylight(record) : null;
    applyInteriorLighting(this, interior, record?.interiorBounds, daylight);
    return daylight;
  }

  clearStartupGround() {
    if (!this.startupGround) return;
    disposeModel(this.startupGround);
    this.startupGround = null;
    this.renderPipeline.resetHistory();
  }

  showCampus() {
    this.clearStartupGround();
    this.cancelInteriorLoads();
    this.clearInteriorSection();
    this.viewRequest += 1;
    this.detailRequest += 1;
    this.detailCache.activate(null);
    this.detailCache.hideAll();
    this.activeDetail = null;
    this.activeInterior = null;
    delete this.canvas.dataset.interiorSpace;
    delete this.canvas.dataset.detailReady;
    if (this.campus) this.campus.visible = true;
    this.controls.maxPolarAngle = Math.PI;
    this.controls.minDistance = 0.25;
    this.galleryFov = null;
    this.camera.fov = homeFov;
    this.mode = "campus";
    this.setInteriorLighting(false);
    this.updateCameraProjection();
    this.renderer.shadowMap.needsUpdate = true;
    for (const group of this.interiors.values()) group.visible = false;
    this.needsRender = true;
  }

  select(building, capture = null) {
    // A self-contained exterior needs only the catalogue and the shared
    // decoder. Use the same request, cache and cancellation path during boot.
    if (this.disposed || (!this.ready && (capture || !building.detailedExterior))) return;
    this.showCampus();
    this.highlight(building.code);
    this.cancelExteriorLoads(building.code);
    this.nearbyExteriors.clear();
    this.trimExteriors();
    this.toggleContext(capture?.context === true);
    // Sidebar changes can precede ResizeObserver; fit using the current canvas size.
    this.resize();
    const frame = this.exteriorFrames.get(building.code);
    if (capture) {
      this.mode = "detail";
      this.applyGalleryCamera(capture.view);
    } else if (frame)
      this.fit(
        frame.bounds,
        this.ready,
        building.exteriorDirection
          ? new THREE.Vector3(...building.exteriorDirection)
          : HOME_DIRECTION,
        frame.corners,
      );
    if (frame) this.fitSunShadow(frame.bounds);
    this.upgradeModel(building, "exterior");
    if (this.ready) this.loadCompanion(building.code);
  }

  loadCompanion(code) {
    // Keep the neighbour's base mesh until its low-priority detail is ready.
    // Never delay the selected building or a subsequent navigation.
    const other = COMPANION_CODES[code];
    if (other && !this.exteriors.has(other) && !this.exteriorLoads.has(other)) {
      const companion = this.buildings.find(item => item.code === other);
      if (companion?.detailedExterior) this.requestExterior(companion, true).catch(error => {
        if (!this.disposed && error.name !== "AbortError") console.warn("Exterior unavailable: " + other, error);
      });
    }
  }

  interiorSpace(building, spaceId = null) {
    if (spaceId === null) return building;
    return building.interiorSpaces?.find((space) => space.id === spaceId) ?? null;
  }

  async upgradeModel(building, kind, spaceId = null) {
    const interior = kind === "interior" ? this.interiorSpace(building, spaceId) : null;
    const asset = kind === "interior" ? interior?.detailedInterior : building.detailedExterior;
    if (!asset || (!this.ready && (kind !== "exterior" || this.activeCode !== building.code))) return;
    const interiorKey = `${building.code}:${spaceId ?? "default"}`;
    const detailKey = `${kind}-${building.code}${spaceId === null ? "" : `:${spaceId}`}`;
    const isCurrent = () => !this.disposed && request === this.detailRequest &&
      this.activeCode === building.code &&
      (kind !== "interior" || (this.mode === "interior" && this.activeInterior?.key === interiorKey));
    const request = ++this.detailRequest;
    this.onDetailState({ code: building.code, kind, spaceId, state: "loading" });
    try {
      // Ordinary floors and named rooms can both arrive at full detail.
      // A fallback may share the same room key but still need an upgrade.
      const room = interior && this.interiors.get(interiorKey);
      const sharedInterior = this.interiorSources.get(room) === asset.url ? room : null;
      const group = kind === "exterior"
        ? await this.requestExterior(building)
        : sharedInterior ?? await this.detailCache.request(detailKey, asset.url);
      if (!isCurrent()) return;
      this.detailCache.hideAll();
      this.activeDetail = { code: building.code, kind, spaceId, group };
      const base = kind === "exterior" ? this.groups.get(building.code) : this.interiors.get(interiorKey);
      if (base) base.visible = false;
      group.visible = true;
      this.surfaceRaycasts.prepare(group);
      if (!this.ready && kind === "exterior") {
        const frame = this.exteriorFrames.get(building.code);
        if (frame && !this.startupGround) {
          this.startupGround = createStartupGround(frame.bounds);
          this.scene.add(this.startupGround);
        }
      }
      if (kind === "interior") {
        const section = interior?.interiorSections?.find(item => item.id === this.canvas.dataset.interiorSection);
        this.applyInteriorDisplayGroups(section?.displayGroups);
      }
      this.canvas.dataset.detailReady = detailKey;
      this.renderer.shadowMap.needsUpdate = true;
      this.needsRender = true;
      this.onDetailState({ code: building.code, kind, spaceId, state: "ready" });
    } catch (error) {
      if (!isCurrent() || error.name === "AbortError") return;
      this.onDetailState({ code: building.code, kind, spaceId, state: "error" });
    }
  }

  retryDetails(building) {
    if (this.activeInterior?.code === building.code) {
      // Only the detail layer failed. Keep the selected floor and camera.
      return this.upgradeModel(building, "interior", this.activeInterior.spaceId);
    }
    return this.upgradeModel(building, "exterior");
  }

  tintBuildings(code) {
    for (const [name, group] of this.groups) {
      if (["SITE", "CONTEXT", "LANDSCAPE"].includes(name)) continue;
      group.traverse((object) => {
        if (!object.isMesh) return;
        const materials = Array.isArray(object.material)
          ? object.material
          : [object.material];
        for (const material of materials) {
          // Authored light artwork keeps its emission across selection changes.
          if (material.userData.webEmission) continue;
          material.emissive?.set(name === code ? 0x521011 : 0x000000);
          material.emissiveIntensity = name === code ? 0.2 : 0;
        }
      });
    }
  }

  highlight(code) {
    this.activeCode = code;
    if (mobileLayout.matches) this.updateCameraProjection();
    this.tintBuildings(code);
    if (this.ready && code && !this.labels.some((label) => label.code === code)) {
      const building = this.buildings.find((b) => b.code === code);
      if (building?.bounds) this.addLabel(building);
    }
    for (const label of this.labels)
      label.button.classList.toggle("is-selected", label.code === code);
    this.needsRender = true;
  }

  showDetail(building) {
    if (!this.ready || !building.detailView) return;
    // Keep the lens at the surveyed sightline on portrait screens too.
    // Backing away to clear the bottom sheet can put it inside a tree.
    this.select(building, { view: building.detailView, context: building.detailView.context === true });
  }

  cancelInteriorLoads(exceptKey = null) {
    for (const [key, request] of this.interiorLoads) {
      if (key === exceptKey) continue;
      request.controller.abort(new DOMException("Interior changed", "AbortError"));
      this.interiorLoads.delete(key);
    }
  }

  async loadInterior(building, spaceId, interior) {
    const key = `${building.code}:${spaceId ?? "default"}`;
    const cached = recentModel(this.interiors, key);
    if (cached) return cached;
    if (this.interiorLoads.has(key)) return this.interiorLoads.get(key).promise;
    const asset = interior.interiorAsset;
    const url = typeof asset === "string" ? asset : asset?.url;
    const fallback = spaceId === null ? `/models/${building.code.toLowerCase()}-interior.glb` : null;
    let source = url ?? interior.detailedInterior?.url ?? fallback;
    if (!source) throw new Error(`Missing interior asset: ${key}`);
    const request = {controller: new AbortController(), promise: null};
    request.promise = (async () => {
      const {signal} = request.controller;
      const load = path => this.loadAsset(path, undefined, undefined, {signal});
      let gltf;
      try {
        gltf = await load(source);
      } catch (error) {
        // A cancelled request must never start a second download. Named
        // rooms have no matching fallback in the building's default space.
        if (signal.aborted || this.disposed || error.name === "AbortError" ||
            url || !fallback || source === fallback) throw error;
        source = fallback;
        gltf = await load(source);
      }
      if (this.disposed || signal.aborted) {
        disposeDetailedModel(gltf.scene);
        throw new DOMException("Interior changed", "AbortError");
      }
      prepareDetailedModel(gltf.scene, this.environmentTarget.texture, this.groundTextures);
      this.applyEnvironmentRotation(gltf.scene);
      this.scene.add(gltf.scene);
      this.interiorSources.set(gltf.scene, source);
      this.interiors.set(key, gltf.scene);
      trimModels(this.interiors, new Set([key, this.activeInterior?.key]),
        disposeDetailedModel, this.budget.interiorLimit);
      return gltf.scene;
    })();
    this.interiorLoads.set(key, request);
    try { return await request.promise; }
    finally {
      if (this.interiorLoads.get(key) === request) this.interiorLoads.delete(key);
    }
  }

  async showInterior(building, spaceId = null, capture = null) {
    const interior = this.interiorSpace(building, spaceId);
    if (!this.ready || !interior || this.activeCode !== building.code) return false;
    this.detailRequest += 1;
    const code = building.code;
    const key = `${code}:${spaceId ?? "default"}`;
    this.detailCache.activate(`interior-${code}${spaceId === null ? "" : `:${spaceId}`}`);
    this.cancelInteriorLoads(key);
    const request = ++this.viewRequest;
    this.activeInterior = { code, spaceId, key, authoredView: Boolean(interior.interiorView) };
    delete this.canvas.dataset.detailReady;
    delete this.canvas.dataset.interiorSpace;
    try {
      await this.loadInterior(building, spaceId, interior);
    } catch (error) {
      if (this.disposed || request !== this.viewRequest || this.activeCode !== code) return false;
      throw error;
    }
    // Check both selection and request generation: even A -> B -> A can finish out of order.
    if (this.disposed || this.activeCode !== code || request !== this.viewRequest ||
        this.activeInterior?.key !== key) return false;
    this.detailCache.hideAll();
    this.activeDetail = null;
    this.canvas.dataset.interiorSpace = spaceId ?? "default";
    this.cancelExteriorLoads(null);
    for (const [name, group] of this.interiors) group.visible = name === key;
    this.clearInteriorSection();
    this.galleryFov = null;
    this.mode = "interior";
    const daylight = this.setInteriorLighting(true, interior);
    this.fitSunShadow(boxFromData(interior.interiorBounds), daylight);
    this.toggleContext(this.contextVisible);
    this.updateCameraProjection();
    this.controls.maxPolarAngle = Math.PI;
    this.controls.minDistance = 0.15;
    this.renderer.shadowMap.needsUpdate = true;
    if (interior.interiorView) {
      const view = interior.interiorView;
      this.camera.fov = view.fov;
      if (view.minimumHorizontalFov > 0 && this.camera.aspect > 0) {
        const horizontal = THREE.MathUtils.degToRad(view.minimumHorizontalFov);
        const vertical = 2 * Math.atan(Math.tan(horizontal / 2) / this.camera.aspect);
        this.camera.fov = Math.max(view.fov, THREE.MathUtils.radToDeg(vertical));
      }
      this.updateCameraProjection();
      // Both models occupy different spaces. Enter at the usable interior pose
      // directly instead of flying through the hidden campus or fitting its shell.
      this.moveCamera(
        new THREE.Vector3(...view.position),
        new THREE.Vector3(...view.target),
        false,
      );
    } else {
      this.fit(
        interior.interiorBounds,
        false,
        new THREE.Vector3(-0.7, 0.55, 1).normalize(),
      );
    }
    // Retain the resolved entry framing as well as authored views. Buildings
    // without a fixed camera still need a reliable return from a level closeup.
    this.activeInterior.defaultView = {
      position: (this.transition?.position ?? this.camera.position).toArray(),
      target: (this.transition?.target ?? this.controls.target).toArray(),
      fov: this.camera.fov,
    };
    // Save the normal entry above so “all floors” still restores the full room.
    // Installing the section first keeps its clipping and display groups through
    // the asynchronous switch from preview geometry to the detailed model.
    if (capture) {
      if (capture.sectionId) this.setInteriorSection(building, capture.sectionId);
      this.applyGalleryCamera(capture.view);
    }
    this.needsRender = true;
    // If both transports for the detailed floor failed, leave the working
    // preview in place. Retry only on demand, without resetting the camera.
    if (!interior.interiorAsset && interior.detailedInterior &&
        this.interiorSources.get(this.interiors.get(key)) !== interior.detailedInterior.url &&
        !this.detailCache.models.has(`interior-${code}`)) {
      this.onDetailState({code, kind:"interior", spaceId, state:"error"});
    } else {
      void this.upgradeModel(building, "interior", spaceId);
    }
    return true;
  }

  applyInteriorDisplayGroups(allowedGroups = null) {
    const allowed = allowedGroups ? new Set(allowedGroups) : null;
    const roots = new Set(this.interiors.values());
    if (this.activeDetail?.kind === "interior") roots.add(this.activeDetail.group);
    for (const root of roots) root.traverse(object => {
      const group = object.userData.interiorDisplayGroup;
      if (group) object.visible = !allowed || allowed.has(group);
    });
  }

  clearInteriorSection() {
    this.applyInteriorDisplayGroups();
    this.renderer.clippingPlanes = [];
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.needsUpdate = true;
    delete this.canvas.dataset.interiorSection;
    this.needsRender = true;
  }

  setInteriorSection(building, id) {
    if (this.mode !== "interior" || this.activeCode !== building.code) return false;
    const interior = this.interiorSpace(building, this.activeInterior?.spaceId ?? null);
    const section = interior?.interiorSections?.find(item => item.id === id);
    if (id !== "all" && !section) return false;
    const bounds = boxFromData(interior.interiorBounds);
    if (section) {
      if (!Number.isFinite(section.minHeight) || !Number.isFinite(section.maxHeight)
          || section.maxHeight <= section.minHeight) return false;
      bounds.min.y = Math.max(bounds.min.y, section.minHeight);
      bounds.max.y = Math.min(bounds.max.y, section.maxHeight);
      if (bounds.max.y <= bounds.min.y) return false;
    }
    // Validate the new slice before changing the current visible slice.
    this.galleryFov = null;
    this.clearInteriorSection();
    if (section) {
      this.renderer.clippingPlanes = [
        new THREE.Plane(new THREE.Vector3(0, 1, 0), -section.minHeight),
        new THREE.Plane(new THREE.Vector3(0, -1, 0), section.maxHeight),
      ];
      // Hidden upper floors must not cast shadows onto the selected floor.
      this.renderer.shadowMap.enabled = false;
    }
    // A room beside an atrium can face away from the main street windows.
    // Switching back to a plan restores the building's normal daylight.
    if (interior.interiorSections?.some(level => interiorDaylight(level))) {
      const daylight = this.setInteriorLighting(true, interiorDaylight(section) ? section : interior);
      this.fitSunShadow(bounds, daylight);
    }
    this.applyInteriorDisplayGroups(section?.displayGroups);
    this.canvas.dataset.interiorSection = id;
    // A section cuts every visible mesh. Keep exterior trees and paving
    // out of the cut, then restore them when returning to the whole hall.
    if (this.activeCode === "SAL" && this.activeInterior?.spaceId === null) {
      this.toggleContext(this.contextVisible);
    }
    const view = section?.view ?? (id === "all"
      ? interior.interiorView ?? this.activeInterior.defaultView : null);
    // A section preset is an authored interior view even when the building's
    // default entry was fitted automatically. Clear that state again for floor fits.
    this.activeInterior.authoredView = Boolean(section?.view || (id === "all" && interior.interiorView));
    if (view) {
      this.camera.fov = view.fov;
      this.updateCameraProjection();
      const target = new THREE.Vector3(...view.target);
      const position = new THREE.Vector3(...view.position);
      // Preserve the reference composition when a sidebar or phone narrows the
      // canvas. The gallery's reference aspect keeps its original camera pose.
      if (Number.isFinite(view.referenceAspect) && view.referenceAspect > 0) {
        const scale = Math.max(1, view.referenceAspect / this.camera.aspect);
        position.sub(target).multiplyScalar(scale).add(target);
      }
      this.moveCamera(position, target);
    } else {
      this.updateCameraProjection();
      const direction = this.camera.position.clone().sub(this.controls.target).normalize();
      if (direction.y < 0.25) direction.y = 0.65;
      this.fit(bounds, true, direction.normalize());
    }
    this.needsRender = true;
    return true;
  }

  toggleContext(visible) {
    if (visible || this.mode === "interior") this.clearStartupGround();
    this.contextVisible = visible;
    const interior = this.mode === "interior";
    if (this.districtContext) this.districtContext.visible = visible && !interior;
    // Through the glazed public entrances reuse only the campus already in
    // memory. The room studies use independent, local coordinates.
    const cut = interior && this.activeCode === "SAL" && this.renderer.clippingPlanes.length > 0;
    const street = interior && !cut && this.activeInterior?.spaceId === null
      ? PUBLIC_INTERIOR_CONTEXT[this.activeCode] : undefined;
    if (this.campus) this.campus.visible = !interior || Boolean(street);
    const companion = COMPANION_CODES[this.activeCode] ?? null;
    for (const [name, group] of this.groups) {
      if (interior) {
        group.visible = street?.has(name) ?? false;
        continue;
      }
      if (name === "SITE") {
        group.visible = visible || !this.activeCode;
        continue;
      }
      if (name === "CONTEXT" || name === "LANDSCAPE") group.visible = visible;
      else
        group.visible =
          !this.activeCode ||
          visible ||
          name === this.activeCode ||
          name === companion;
    }
    const visibleExteriors = [];
    for (const [code, group] of this.exteriors) {
      group.visible = !interior &&
        (!this.activeCode || visible || code === this.activeCode || code === companion);
      if (group.visible) {
        const base = this.groups.get(code);
        if (base) base.visible = false;
        visibleExteriors.push(code);
      }
    }
    this.canvas.dataset.campusDetails = visibleExteriors.sort().join(",");
    // Exterior geometry can be ready several frames before its clipped street.
    // Invalidate the previous street on every selection and context change.
    delete this.canvas.dataset.localStreet;
    const selected = this.activeCode;
    const frame = this.exteriorFrames.get(selected);
    if (!interior && !visible && frame)
      this.localContext?.activate(frame.key, frame.bounds).then(group => {
        if (!group || this.disposed || this.localContext.activeGroup !== group ||
            this.activeCode !== selected || this.contextVisible || this.mode === "interior") return;
        this.clearStartupGround();
        this.canvas.dataset.localStreet = selected;
        this.renderer.shadowMap.needsUpdate = true;
        this.renderPipeline.resetHistory();
        this.needsRender = true;
      }).catch(error => { if (!this.disposed) console.error("Nearby street unavailable", error); });
    else this.localContext?.hide();
    this.renderer.shadowMap.needsUpdate = true;
    this.needsRender = true;
  }

  toggleLabels(visible) {
    this.labelsVisible = visible;
    this.needsRender = true;
  }

  // Spend the shadow-map resolution on the space currently being inspected.
  fitSunShadow(bounds, daylight = null) {
    const centre = bounds.getCenter(new THREE.Vector3());
    const radius = Math.max(daylight ? 2 : 12, bounds.getSize(new THREE.Vector3()).length() * 0.65);
    this.sun.target.position.copy(centre);
    this.sun.position.copy(centre).addScaledVector(
      daylight ?? DAYLIGHT_DIRECTION, radius * 3,
    );
    Object.assign(this.sun.shadow.camera, {
      left: -radius, right: radius, top: radius, bottom: -radius,
      near: daylight ? radius * 2 : 0.1, far: radius * (daylight ? 4 : 6),
    });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.sun.target.updateMatrixWorld();
    this.renderer.shadowMap.needsUpdate = true;
  }

  zoom(factor) {
    // Toolbar and keyboard zoom follow the surface in the middle of the view,
    // rather than an orbit centre left behind on the far side of the campus.
    if (this.transition?.kind !== "zoom") {
      const rect = this.canvas.getBoundingClientRect();
      this.prepareSurfaceZoom({ clientX: rect.left + rect.width / 2,
        clientY: rect.top + rect.height / 2 });
    }
    const pending = this.transition?.kind === "zoom" ? this.transition : null;
    const target = (pending?.target ?? this.controls.target).clone();
    const offset = (pending?.position ?? this.camera.position)
      .clone().sub(target).multiplyScalar(factor);
    offset.setLength(
      THREE.MathUtils.clamp(
        offset.length(),
        this.controls.minDistance,
        this.controls.maxDistance,
      ),
    );
    this.moveCamera(
      target.clone().add(offset), target,
    );
    if (this.transition) {
      this.transition.kind = "zoom";
      this.transition.duration = 180;
    }
  }

  north() {
    this.moveCamera(
      this.controls.target
        .clone()
        .add(
          new THREE.Vector3(
            0,
            this.camera.position.distanceTo(this.controls.target),
            0.1,
          ),
        ),
      this.controls.target.clone(),
    );
  }

  trackPointer(event) {
    const start = this.pointerStart;
    // Remember the whole gesture, including drags that return to their origin.
    if (start?.id === event.pointerId &&
        Math.hypot(event.clientX - start.x, event.clientY - start.y) > 6) {
      start.moved = true;
    }
  }

  configureNavigation() {
    // The primary drag turns the model in every view. Shift or a second
    // finger makes translation available without a mode switch.
    this.controls.mouseButtons.LEFT = THREE.MOUSE.ROTATE;
    this.controls.mouseButtons.RIGHT = THREE.MOUSE.PAN;
    this.controls.touches.ONE = THREE.TOUCH.ROTATE;
    this.controls.touches.TWO = THREE.TOUCH.DOLLY_PAN;
    this.canvas.style.cursor = 'grab';
  }

  surfaceAt(event) {
    const root = this.activeDetail?.group ??
      (this.activeInterior ? this.interiors.get(this.activeInterior.key) :
        this.exteriors.get(this.activeCode) ?? this.groups.get(this.activeCode));
    const campusVisible = this.mode !== "interior" && (!this.activeCode || this.contextVisible);
    // The selected building stays open while visible neighbors can serve as
    // zoom and focus anchors in the surrounding streets.
    const roots = campusVisible ? [...this.groups.values(), ...this.exteriors.values()] : [];
    if (root && !roots.includes(root)) roots.push(root);
    if (!campusVisible && this.mode !== "interior" && this.localContext?.root.visible) {
      roots.push(this.localContext.activeGroup ?? this.localContext.preview);
    }
    const rect = this.canvas.getBoundingClientRect();
    this.pointer.set((event.clientX - rect.left) / rect.width * 2 - 1,
      -(event.clientY - rect.top) / rect.height * 2 + 1);
    this.camera.updateMatrixWorld();
    this.raycaster.setFromCamera(this.pointer, this.camera);
    return this.pickSurface(this.raycaster, roots.filter(group => group?.visible), hit =>
      this.renderer.clippingPlanes.every(plane => plane.distanceToPoint(hit.point) >= 0));
  }

  get canNavigate() {
    return !this.disposed && (this.ready || Boolean(this.activeDetail));
  }

  handleWheel(event) {
    if (!this.canNavigate || !this.controls.enabled) return;
    const now = performance.now();
    const continuing = this.wheelGesture && now - this.wheelGesture.time < 180;
    // Trackpads send two axes. OrbitControls consumes only deltaY, losing
    // sideways movement entirely. Keep one interpretation for each gesture so
    // a diagonal tail cannot suddenly turn a pan into a zoom. Pinch stays zoom.
    const pan = !event.ctrlKey && (event.shiftKey ||
      (continuing ? this.wheelGesture.pan : Math.abs(event.deltaX) > Math.abs(event.deltaY)));
    this.wheelGesture = { time: now, pan };
    if (!pan) {
      this.prepareSurfaceZoom(event);
      return;
    }
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!this.controls.enablePan) return;
    this.transition = null;
    this.surfaceZoom = null;
    clearTimeout(this.pickTimer);
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? this.canvas.clientHeight : 1;
    const x = event.shiftKey && !event.deltaX ? event.deltaY : event.deltaX;
    const y = event.shiftKey && !event.deltaX ? 0 : event.deltaY;
    if (this.frame === null) this.resetDampingClock();
    this.controls.pan(-x * unit, -y * unit);
    this.lastNavigationAt = now;
    this.exteriorViewChanged = true;
    this.needsRender = true;
  }

  prepareSurfaceZoom(event) {
    if (!this.canNavigate || !this.controls.enabled || !this.controls.enableZoom) return;
    const now = performance.now();
    const previous = this.surfaceZoom;
    const fresh = !previous || now - previous.time > 180 ||
      Math.hypot(event.clientX - previous.x, event.clientY - previous.y) > 6;
    if (fresh) {
      this.transition = null;
      stopControlInertia(this.controls);
      const hit = this.surfaceAt(event);
      this.surfaceZoom = { time: now, x: event.clientX, y: event.clientY,
        point: hit?.point.clone() ?? null };
    } else previous.time = now;
    const point = this.surfaceZoom.point;
    if (!point) return;
    // Keep the viewing direction and screen anchor; replace only the stale
    // campus-centre distance. A wheel burst reuses one exact surface query.
    const distance = Math.max(this.controls.minDistance, this.camera.position.distanceTo(point));
    const forward = this.camera.getWorldDirection(new THREE.Vector3());
    this.controls.target.copy(this.camera.position).addScaledVector(forward, distance);
  }

  focusSurface(event) {
    clearTimeout(this.pickTimer);
    if (!this.canNavigate || event.button !== 0) return;
    const hit = this.surfaceAt(event);
    if (!hit || hit.distance <= this.controls.minDistance) return;
    this.transition = null;
    if (!this.activeCode) {
      const position = this.camera.position.clone().lerp(hit.point, .55);
      this.moveCamera(position, hit.point.clone());
      return;
    }
    // Keep the observer in place; subsequent rotation orbits the chosen detail.
    this.controls.target.copy(hit.point);
    this.controls.update();
    this.needsRender = true;
  }

  pick(event) {
    if (
      !this.ready ||
      this.mode !== "campus" ||
      event.button !== 0 ||
      !this.pointerStart
    )
      return;
    const start = this.pointerStart;
    this.pointerStart = null;
    if (
      start.moved ||
      event.detail > 1 ||
      start.id !== event.pointerId ||
      Math.hypot(event.clientX - start.x, event.clientY - start.y) > 6 ||
      performance.now() - start.time > 600
    )
      return;
    const label = this.labelPointer;
    this.labelPointer = null;
    if (label?.id === event.pointerId) {
      label.button.click();
      return;
    }
    const rect = this.canvas.getBoundingClientRect();
    this.pointer.set(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const visibleBuildings = this.pickable.filter((group) => group.visible);
    visibleBuildings.push(...[...this.exteriors.values()].filter((group) => group.visible));
    const hit = this.pickBuilding(this.raycaster, visibleBuildings);
    if (!hit) return;
    let object = hit.object;
    while (object && !object.userData.buildingCode) object = object.parent;
    if (object && object.userData.buildingCode !== this.activeCode) {
      const code = object.userData.buildingCode;
      clearTimeout(this.pickTimer);
      // Leave the double-click gesture available for approaching this surface.
      this.pickTimer = setTimeout(() => {
        if (!this.disposed && this.mode === 'campus') this.onPick(code);
      }, 300);
    }
  }

  onKey(event) {
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      this.zoom(0.8);
    } else if (event.key === "-") {
      event.preventDefault();
      this.zoom(1.25);
    } else if (event.key === "Home") {
      event.preventDefault();
      this.onPick(null);
    } else if (
      ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(event.key)
    ) {
      event.preventDefault();
      this.transition = null;
      const scale =
        this.camera.position.distanceTo(this.controls.target) * 0.04;
      const delta = new THREE.Vector3();
      const horizontal = new THREE.Vector3().setFromMatrixColumn(
        this.camera.matrixWorld,
        0,
      );
      const vertical = new THREE.Vector3().setFromMatrixColumn(
        this.camera.matrixWorld,
        1,
      );
      if (event.key === "ArrowLeft") delta.addScaledVector(horizontal, -scale);
      if (event.key === "ArrowRight") delta.addScaledVector(horizontal, scale);
      if (event.key === "ArrowUp") delta.addScaledVector(vertical, scale);
      if (event.key === "ArrowDown") delta.addScaledVector(vertical, -scale);
      if (this.mode !== "interior") {
        delta.y = Math.max(delta.y, STREET_CAMERA_CLEARANCE_METRES - this.camera.position.y);
      }
      this.camera.position.add(delta);
      this.controls.target.add(delta);
      this.needsRender = true;
    }
  }

  updateLabels() {
    const width = this.viewportWidth;
    const height = this.viewportHeight;
    const place = labelLayout(width, height, {
      expanded: mobileLayout.matches ? null : this.activeCode,
      sheetTop: mobileLayout.matches && this.activeCode ? height * this.mobileDetailFraction() : null,
    });
    const projected = new THREE.Vector3();
    // Below the roofline, remote tags otherwise sit over the shopfront in
    // front of the camera. Limit them to the current focus distance plus
    // one short street frontage. No depth readback or per-tag raycast.
    const eye = this.camera.position;
    const nearRoofs = (eye.distanceTo(this.controls.target) + 22) ** 2;
    const ordered = !this.activeCode ? this.labels : [...this.labels].sort(
      (a, b) => Number(b.code === this.activeCode) - Number(a.code === this.activeCode),
    );
    for (const label of ordered) {
      projected.copy(label.position).project(this.camera);
      const inFocus = label.code === this.activeCode || eye.y >= label.position.y ||
        label.position.distanceToSquared(eye) <= nearRoofs;
      const visible = this.labelsVisible && this.mode === "campus" && inFocus &&
        projected.z > -1 && projected.z < 1 &&
        (this.groups.get(label.code)?.visible || this.exteriors.get(label.code)?.visible ||
          this.activeDetail?.code === label.code);
      place(label, (projected.x + 1) * width / 2, (1 - projected.y) * height / 2, visible);
    }
  }

  tick(time) {
    const frame = this.frame;
    let continueRendering = false;
    try {
      if (!this.disposed && !document.hidden) continueRendering = this.drawFrame(time);
    } finally {
      if (this.frame === frame) this.frame = null;
    }
    if (continueRendering) this.requestFrame();
  }

  drawFrame(time) {
    if (this.resizePending) this.resize();
    if (this.transition) {
      const state = this.transition;
      const progress = Math.min(1, (time - state.start) / state.duration);
      const ease = 1 - Math.pow(1 - progress, 4);
      this.camera.position.lerpVectors(
        state.fromPosition,
        state.position,
        ease,
      );
      this.controls.target.lerpVectors(state.fromTarget, state.target, ease);
      this.needsRender = true;
      if (progress === 1) this.transition = null;
    }
    this.controlPosition.copy(this.camera.position);
    this.controlTarget.copy(this.controls.target);
    this.controlRotation.copy(this.camera.quaternion);
    this.controls.update();
    const distance = Math.max(0.15, this.camera.position.distanceTo(this.controls.target));
    const angularMovement = this.controlRotation.angleTo(this.camera.quaternion);
    const linearMovement = this.controlPosition.distanceTo(this.camera.position) +
      this.controlTarget.distanceTo(this.controls.target);
    const pixelsPerRadian = this.viewportHeight /
      (2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)));
    const pixelMovement = (angularMovement + linearMovement / distance) * pixelsPerRadian;
    // OrbitControls' change epsilon can briefly report stillness before its
    // residual input is exhausted. Resolve the subpixel tail once, without a jump.
    if (pixelMovement > 0.05) {
      this.inertiaMoving = true;
      this.needsRender = true;
      this.lastNavigationAt = performance.now();
    } else if (this.inertiaMoving && !this.interacting && !this.transition) {
      stopControlInertia(this.controls);
      this.inertiaMoving = false;
      this.needsRender = true;
    }
    const cameraMoving = this.interacting || this.inertiaMoving || Boolean(this.transition);
    const moving = cameraMoving || performance.now() - this.lastNavigationAt < 200;
    if (!moving && this.needsNearbyExteriors) {
      void this.loadCampusExteriors();
    }
    // At street scale keep the real facade, even in motion. A wide orbit can
    // use the resident navigation layer without changing the raycast scene.
    const wideOrbit = moving && distance > OVERVIEW_DISTANCE_METRES &&
      this.mode === "campus" && !this.activeCode;
    const useNavigation = wideOrbit && Boolean(this.navigationCampus);
    const switchLayer = this.navigationCampus && this.navigationCampus.visible !== useNavigation;
    const finalStill = (this.renderPipeline.needsSettle && !moving) || switchLayer;
    const changed = this.needsRender;
    const revealing = this.districtArrival != null;
    if (revealing) {
      const district = this.districtContext;
      const amount = district.visible && !cameraMoving
        ? THREE.MathUtils.smoothstep(time - this.districtArrival, 0, 240) : 1;
      district.material.uniforms.reveal.value = amount;
      if (amount === 1) this.districtArrival = null;
    }
    if (changed || finalStill || revealing) {
      this.needsRender = false;
      // A phone can finish a camera cut in this one frame. The 200 ms
      // navigation grace period does not guarantee another render.
      if (!cameraMoving) this.globe?.update(this);
      if (switchLayer) {
        this.navigationCampus.visible = useNavigation;
        this.renderPipeline.resetHistory();
      }
      const showCampus = this.campus?.visible;
      if (useNavigation) {
        this.campus.visible = false;
        for (const [code, group] of this.navigationGroups)
          group.visible = this.groups.get(code).visible;
      }
      try {
        // On metered links the navigation groups are the campus itself.
        if (wideOrbit) this.useDistantFacades(useNavigation ? this.navigationGroups : this.groups);
        if (useNavigation || this.orbitExteriors.length) {
          if (this.renderer.shadowMap.needsUpdate) this.navigationShadows = true;
        } else if (this.navigationShadows) {
          this.renderer.shadowMap.needsUpdate = true;
          this.navigationShadows = false;
        }
        this.renderPipeline.render({
          moving: moving || this.districtArrival != null, time, progressive: true, restart: changed || revealing,
          orbit: wideOrbit && !this.transition,
        });
      } finally {
        // Picking, label placement and the next still see the original roots.
        for (let i = 0; i < this.orbitExteriors.length; i += 2) {
          this.orbitExteriors[i].visible = true;
          this.orbitExteriors[i + 1].visible = false;
        }
        this.orbitExteriors.length = 0;
        if (useNavigation) this.campus.visible = showCampus;
        // A WebGL failure can bypass the scene's normal after-render hook.
        this.restoreStreetMeshes();
      }
      // Refining the same still changes samples, not HTML label positions.
      if (changed) this.updateLabels();
      if (this.onBearingChange) {
        const bearing = Math.round(this.controls.getAzimuthalAngle() * 1800 / Math.PI) / 10;
        if (bearing !== this.lastBearing) {
          this.lastBearing = bearing;
          this.onBearingChange(bearing);
        }
      }
    }
    return this.needsRender || this.districtArrival != null || Boolean(this.transition) || this.inertiaMoving ||
      (!this.interacting && (useNavigation || this.renderPipeline.needsSettle || this.needsNearbyExteriors));
  }

  dispose() {
    clearTimeout(this.pickTimer);
    disposeInteriorLighting(this);
    this.disposed = true;
    this.cancelExteriorLoads(null);
    this.cancelInteriorLoads();
    this.loadController.abort();
    this.clearStartupGround();
    this.detailRequest += 1;
    this.detailCache.dispose();
    this.localContext?.dispose();
    this.globe?.dispose();
    if (this.campus) disposeDetailedModel(this.campus);
    if (this.navigationCampus) disposeDetailedModel(this.navigationCampus);
    for (const group of this.exteriors.values()) disposeDetailedModel(group);
    this.exteriors.clear();
    for (const group of this.interiors.values()) disposeDetailedModel(group);
    this.interiors.clear();
    this.cancelFrame();
    this.resizeObserver.disconnect();
    this.controls.dispose();
    this.surfaceRaycasts.dispose();
    disposeCampusDecoder(this.draco);
    this.renderPipeline.dispose();
    this.environmentTarget.dispose();
    this.skyTexture?.dispose();
    this.skyBackdrop?.dispose();
    this.skyBackdrop?.image.close();
    disposeStreetReflections(this.streetReflections);
    disposeGroundTextures(this.groundTextures);
    this.scene.traverse((object) => {
      object.geometry?.dispose();
      if (object.material) {
        const materials = Array.isArray(object.material)
          ? object.material
          : [object.material];
        materials.forEach((material) => material.dispose());
      }
    });
    this.renderer.dispose();
    this.canvas.remove();
    this.labelLayer.replaceChildren();
  }
}
