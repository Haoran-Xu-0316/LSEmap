import "./style.css";
import {deviceBudget} from "./device-budget.js";
import {loadStartupMetadata, readStartupTransport} from "./startup-metadata.js";
import {downloadVerifiedModel, startCampusDownload} from "./model-loading.js";
import {combineAbortSignals, throwIfAborted} from "./abort-utils.js";
import compactCampusUrl from "./campus-low-bandwidth.glb?url";
import { startReleaseSync } from "./release-sync.js";
import { detailFor } from "./content.js";
import { galleryCaptureFor, galleryCoverIndex, galleryPreviewPath, isEntranceView } from "./gallery-images.js";

// Browser downlink estimates fluctuate even during a single page load.
// Prefer the actual overview transfer, leaving metered and 3G links alone.
function canRefineCampus(url) {
  const connection = navigator.connection;
  if (connection?.saveData || /2g|3g/.test(connection?.effectiveType)) return false;
  const resource = performance.getEntriesByName(new URL(url, location.href).href, "resource").at(-1);
  const minimumMbps = 2;
  if (resource?.transferSize > 0 && resource.encodedBodySize > 0 && resource.duration > 0) {
    const mbps = resource.encodedBodySize * 8 / (resource.duration * 1000);
    return mbps > minimumMbps;
  }
  // A memory/disk cache hit does not measure bandwidth.
  return !(connection?.downlink > 0 && connection.downlink <= minimumMbps);
}

const $ = (selector) => document.querySelector(selector);
const sidebar = $("#sidebar");
const stage = $("#stage");
const list = $("#building-list");
const detailPanel = $("#detail-panel");
const mapToolbar = $(".map-toolbar");
const northArrow = $("#north svg");
const mobile = matchMedia("(max-width: 700px)");
const packagedRevision = $('meta[name="lse-campus-revision"]')?.content;
const earlyRevision = /^[a-f0-9]{64}$/.test(packagedRevision ?? "") ? packagedRevision : null;
const startupTransport = readStartupTransport(document);
let buildings = [];
let modelRevision = "";
let modelEdition = "";
let galleryRecords = new Map();
let viewer;
let current = null;
let gallery = [];
let galleryIndex = 0;
let loadAttempt = 0;
let startupController;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setSidebar(open) {
  sidebar.classList.toggle("closed", !open);
  $("#index-toggle").setAttribute("aria-expanded", String(open));
  if (!open) sidebar.classList.remove("show-detail");
  stage.classList.toggle("detail-open", open && Boolean(current));
}

function syncMobileDetailLayout() {
  const open = mobile.matches && stage.classList.contains("detail-open");
  const height = open ? Math.ceil(detailPanel.getBoundingClientRect().height) : 0;
  stage.style.setProperty("--detail-sheet-height", `${height}px`);
  const inset = open ? stage.getBoundingClientRect().bottom - mapToolbar.getBoundingClientRect().top : 0;
  viewer?.setMobileDetailInset(Math.max(0, inset));
}

function renderList() {
  const query = $("#building-search").value.trim().toLocaleLowerCase();
  const filtered = buildings.filter(
    (building) =>
      `${building.code} ${building.name} ${building.address}`
        .toLocaleLowerCase()
        .includes(query),
  );
  list.replaceChildren();
  for (const building of filtered) {
    const row = element("button", "building-row");
    row.dataset.code = building.code;
    row.setAttribute(
      "aria-label",
      `${building.code} ${building.name}`,
    );
    row.append(
      element("span", "building-code", building.code),
      element("span", "building-name", building.name),
    );
    const marker = element("span", "row-arrow", "›");
    marker.setAttribute("aria-hidden", "true");
    row.append(marker);
    row.addEventListener("click", () => selectBuilding(building.code));
    list.append(row);
  }
  $("#empty-search").hidden = Boolean(filtered.length);

}

function clearGallery() {
  const dialog = $("#gallery-dialog");
  if (dialog.open) dialog.close();
  gallery = [];
  galleryIndex = 0;
}

function showGallery(images, index) {
  gallery = images;
  galleryIndex = index;
  renderGallery();
  $("#gallery-dialog").showModal();
}

function galleryImageUrl(name, variant) {
  const revision = galleryRecords.get(name)?.sha256 ?? modelRevision;
  const path = variant ? galleryPreviewPath(name, variant) : `/images/${name}.webp`;
  return `${path}?v=${modelEdition}-${revision.slice(0, 12)}`;
}

function setGalleryPreview(image, name, variant) {
  image.decoding = "async";
  if (import.meta.env.PROD) {
    image.addEventListener("error", () => { image.src = galleryImageUrl(name); }, { once: true });
    image.src = galleryImageUrl(name, variant);
  } else {
    image.src = galleryImageUrl(name);
  }
}

function galleryCapture() {
  const record = galleryRecords.get(gallery[galleryIndex]?.[0]);
  return viewer?.ready ? galleryCaptureFor(current, record) : null;
}

function syncGalleryAction() {
  $("#gallery-explore").hidden = !galleryCapture();
}

function renderGallery() {
  syncGalleryAction();
  const [name, caption] = gallery[galleryIndex];
  $("#gallery-image").src = galleryImageUrl(name);
  $("#gallery-image").alt = caption;
  $("#gallery-title").textContent = caption;
  $("#gallery-position").textContent =
    `${galleryIndex + 1} / ${gallery.length}`;
  $("#gallery-prev").disabled = gallery.length === 1;
  $("#gallery-next").disabled = gallery.length === 1;
}

function renderDetail(building) {
  const details = detailFor(building);
  detailPanel.replaceChildren();
  detailPanel.dataset.expanded = "false";
  const heading = element("div", "detail-header");
  const back = element("button", "back-button");
  back.setAttribute("aria-label", "返回建筑目录");
  const arrow = element("span", "detail-back-arrow");
  arrow.setAttribute("aria-hidden", "true");
  back.append(arrow, element("span", "detail-back-text", "返回建筑目录"));
  back.addEventListener("click", () => overview(true));
  const identity = element("div", "detail-identity");
  identity.append(
    element("p", "detail-code", building.code),
    element("h2", "", building.name),
  );
  const disclosure = element("button", "detail-disclosure", "详情");
  disclosure.id = "detail-disclosure";
  disclosure.setAttribute("aria-expanded", "false");
  disclosure.setAttribute("aria-controls", details.images.length
    ? "detail-address detail-preview detail-information" : "detail-address detail-information");
  disclosure.addEventListener("click", () => {
    const expanded = detailPanel.dataset.expanded !== "true";
    detailPanel.dataset.expanded = String(expanded);
    disclosure.setAttribute("aria-expanded", String(expanded));
    disclosure.textContent = expanded ? "收起" : "详情";
    detailPanel.scrollTop = 0;
    syncMobileDetailLayout();
  });
  heading.append(back, identity, disclosure);
  const address = element("p", "detail-address", building.address);
  address.id = "detail-address";
  detailPanel.append(heading, address);
  if (details.images.length) {
    // Gallery order can lead with a public interior. The exterior selection
    // still needs its own building preview and matching enlarged image.
    const previewIndex = galleryCoverIndex(building.code, details.images);
    const [previewName, previewLabel] = details.images[previewIndex];
    const photo = element("button", "detail-photo");
    photo.id = "detail-preview";
    photo.setAttribute("aria-label", `放大查看${previewLabel}`);
    const image = element("img");
    image.alt = previewLabel;
    image.width = 500;
    image.height = 360;
    if (mobile.matches) image.loading = "lazy";
    setGalleryPreview(image, previewName, "card");
    photo.append(image, element("span", "", "查看细节 ↗"));
    photo.addEventListener("click", () => showGallery(details.images, previewIndex));
    detailPanel.append(photo);
  }
  const actions = element("div", "detail-actions");
  let openInterior;
  let requestedInterior = null;
  if (building.bounds) {
    const exterior = element("button", "", "建筑外观");
    exterior.id = "exterior-view";
    exterior.setAttribute("aria-pressed", "true");
    function openExterior(capture, closeup = false) {
      requestedInterior = null;
      if (closeup && !capture) viewer.showDetail(building);
      else viewer.select(building, capture);
      setSceneCopy(building);
      if (closeup) {
        $("#scene-subtitle").textContent = "拖动旋转，右键或Shift拖动平移";
        $("#view-mode").textContent = building.detailView.label;
      }
      exterior.setAttribute("aria-pressed", String(!closeup));
      $("#interior-view")?.setAttribute("aria-pressed", "false");
      $("#detail-view")?.setAttribute("aria-pressed", String(closeup));
      $("#context-toggle").disabled = false;
      $("#context-toggle").setAttribute("aria-pressed", String(viewer.contextVisible));
      stage.classList.remove("interior-view");
      if ($("#interior-sections")) $("#interior-sections").hidden = true;
      if ($("#interior-spaces")) $("#interior-spaces").hidden = true;
    }
    exterior.addEventListener("click", () => openExterior(null));
    $("#gallery-explore").onclick = async () => {
      const capture = galleryCapture();
      if (!capture || building !== current) return;
      if (capture.mode === "campus") {
        overview(false, true, capture);
        $("#overview").focus({ preventScroll: true });
        return;
      }
      clearGallery();
      if (mobile.matches && detailPanel.dataset.expanded === "true") disclosure.click();
      if (capture.mode === "interior") {
        await openInterior(capture.spaceId, capture);
        if (building !== current || requestedInterior?.capture !== capture || $("#gallery-dialog").open) return;
      } else {
        openExterior(capture, isEntranceView(building, capture));
      }
      const focus = mobile.matches ? disclosure : actions.querySelector('[aria-pressed="true"]') ?? exterior;
      focus.focus({ preventScroll: true });
    };
    actions.append(exterior);
    if (building.detailView) {
      const closeup = element("button", "", building.detailView.label);
      closeup.id = "detail-view";
      closeup.setAttribute("aria-pressed", "false");
      closeup.addEventListener("click", () => {
        if (mobile.matches && detailPanel.dataset.expanded === "true") disclosure.click();
        openExterior(null, true);
      });
      actions.append(closeup);
    }
    if (building.interior) {
      const interiorLabel = building.interiorStudy ? "室内样本" : "公共内部";
      const interior = element("button", "", interiorLabel);
      interior.id = "interior-view";
      interior.setAttribute("aria-pressed", "false");
      openInterior = async (spaceId = null, capture = null) => {
        const request = { spaceId, capture };
        requestedInterior = request;
        const space = building.interiorSpaces?.find(item => item.id === spaceId);
        const study = space?.interiorStudy || building.interiorStudy;
        const spaceControl = $("#interior-space");
        if (spaceControl) spaceControl.disabled = true;
        interior.disabled = true;
        delete interior.dataset.failed;
        interior.textContent = "正在加载…";
        try {
          const activated = await viewer.showInterior(building, spaceId, capture);
          if (!activated || current?.code !== building.code) return;
          interior.setAttribute("aria-pressed", "true");
          exterior.setAttribute("aria-pressed", "false");
          $("#detail-view")?.setAttribute("aria-pressed", "false");
          $("#scene-kicker").textContent = `${building.code} / ${study ? "ROOM STUDY" : "PUBLIC INTERIOR"}`;
          $("#scene-subtitle").textContent = study
            ? study.label
            : "拖动旋转，右键或Shift拖动平移";
          $("#view-mode").textContent = interiorLabel;
          $("#context-toggle").disabled = true;
          stage.classList.add("interior-view");
          if (spaceControl) {
            $("#interior-spaces").hidden = false;
            spaceControl.value = spaceId || "default";
            const spaceScope = $("#interior-space-scope");
            spaceScope.textContent = space?.scope || building.interiorStudy?.scope || building.interiorSectionScope || "公共空间与楼梯局部研究，未复原全部楼层。";
            spaceScope.hidden = spaceId === null && Boolean(building.interiorSections?.length);
          }
          if ($("#interior-sections")) {
            $("#interior-sections").hidden = spaceId !== null;
            const section = building.interiorSections.find(item => item.id === capture?.sectionId);
            $("#interior-level").value = section?.id ?? "all";
            $("#interior-section-scope").textContent = section?.scope ?? building.interiorSectionScope;
          }
        } catch {
          if (request !== requestedInterior || current !== building) return;
          if (spaceControl) spaceControl.value = viewer.canvas.dataset.interiorSpace || "default";
          interior.textContent = "加载失败，重试";
          interior.dataset.failed = "true";
        } finally {
          if (!requestedInterior || request === requestedInterior) {
            interior.disabled = false;
            if (spaceControl) spaceControl.disabled = false;
            if (!interior.dataset.failed) interior.textContent = interiorLabel;
          }
        }
      };
      interior.addEventListener("click", () => {
        const retry = interior.dataset.failed && requestedInterior;
        if (retry) void openInterior(retry.spaceId, retry.capture);
        else void openInterior(building.defaultInteriorSpace ?? null);
      });
      actions.append(interior);
    }
  }
  if (actions.childElementCount) detailPanel.append(actions);
  const interiorControls = element("div", "detail-interior-controls");
  if (building.interiorSpaces?.length) {
    const panel = element("div", "interior-sections");
    panel.id = "interior-spaces";
    panel.hidden = true;
    const label = element("label", "", "查看空间");
    label.htmlFor = "interior-space";
    const select = element("select", "");
    select.id = "interior-space";
    select.setAttribute("aria-label", label.textContent);
    for (const space of [{id: "default", label: building.interiorStudy?.label || "公共空间"}, ...building.interiorSpaces]) {
      const option = element("option", "", space.label);
      option.value = space.id;
      select.append(option);
    }
    select.addEventListener("change", () => openInterior(select.value === "default" ? null : select.value));
    panel.append(label, select);
    interiorControls.append(panel);
  }
  if (building.interiorSections?.length) {
    const section = element("div", "interior-sections");
    section.id = "interior-sections";
    section.hidden = true;
    const label = element("label", "", "查看楼层");
    label.htmlFor = "interior-level";
    const select = element("select", "");
    select.id = "interior-level";
    select.setAttribute("aria-label", label.textContent);
    for (const level of [{id: "all", label: "全部楼层"}, ...building.interiorSections]) {
      const option = element("option", "", level.label);
      option.value = level.id;
      select.append(option);
    }
    const scope = element("p", "", building.interiorSectionScope || "楼层关系示意，尺寸估算。");
    scope.id = "interior-section-scope";
    select.addEventListener("change", () => {
      if (viewer?.setInteriorSection(building, select.value)) {
        const level = building.interiorSections.find(item => item.id === select.value);
        scope.textContent = level?.scope || building.interiorSectionScope;
      }
    });
    section.append(label, select, scope);
    interiorControls.append(section);
  }
  if (interiorControls.childElementCount) detailPanel.append(interiorControls);
  if (building.detailedExterior && $("#fallback").hidden) {
    const quality = element("div", "detail-quality");
    const status = element("span", "", "正在准备建筑细节…");
    status.id = "detail-quality-status";
    status.setAttribute("role", "status");
    const retry = element("button", "", "重试加载");
    retry.id = "detail-quality-retry";
    retry.hidden = true;
    retry.addEventListener("click", () => viewer?.retryDetails(building));
    quality.append(status, retry);
    quality.hidden = true;
    detailPanel.append(quality);
  }
  const information = element("div", "detail-information");
  information.id = "detail-information";
  information.append(element("p", "detail-description", details.description));
  if (details.images.length > 1) {
    const strip = element("div", "detail-gallery");
    details.images.forEach(([name, caption], index) => {
      const button = element("button");
      button.setAttribute("aria-label", caption);
      const image = element("img");
      image.alt = "";
      image.loading = "lazy";
      image.fetchPriority = "low";
      setGalleryPreview(image, name, "strip");
      button.append(image);
      button.addEventListener("click", () =>
        showGallery(details.images, index),
      );
      strip.append(button);
    });
    information.append(strip);
  }
  const note = element("details", "detail-note");
  note.append(
    element("summary", "", "模型依据与范围"),
    element("p", "", details.note),
  );
  if (building.interiorSpaces?.length) {
    const scope = element("p", "");
    scope.id = "interior-space-scope";
    scope.hidden = true;
    note.append(scope);
  }
  information.append(note);
  detailPanel.append(information);
  detailPanel.scrollTop = 0;
}

// A facade can be navigated while its streets are still in transit. Keep
// campus-only actions disabled until the full scene is available.
function syncStartupControls() {
  const failed = !$("#fallback").hidden;
  const ready = !failed && Boolean(viewer?.ready);
  const canNavigate = !failed && Boolean(viewer?.canNavigate);
  $("#loading").hidden = failed || canNavigate;
  for (const id of ["zoom-in", "zoom-out", "north"]) $(`#${id}`).disabled = !canNavigate;
  for (const id of ["labels-toggle", "context-toggle"]) $(`#${id}`).disabled = !ready;
  for (const action of detailPanel.querySelectorAll(".detail-actions button")) action.disabled = !ready;
}

function updateDetailQuality({ code, kind, state }) {
  if (current?.code !== code) return;
  if (!viewer?.ready) syncStartupControls();
  const status = $("#detail-quality-status");
  if (!status) return;
  const subject = kind === "interior" ? "内部细节" : "外观细节";
  status.parentElement.hidden = state !== "error";
  status.textContent = state === "ready" ? `${subject}已加载`
    : state === "error" ? "细节加载失败，当前显示基础模型"
    : `正在加载${subject}，可继续浏览…`;
  $("#detail-quality-retry").hidden = state !== "error";
}

function setSceneCopy(building) {
  $("#scene-kicker").textContent = building
    ? `${building.code} / ARCHITECTURE`
    : "LSE CAMPUS";
  $(".scene-heading").hidden = !building;
  $("#scene-title").textContent = building?.name ?? "";
  $("#scene-subtitle").textContent = building
    ? building.bounds
      ? "单栋视图，底部可切换周边环境"
      : "尚未建立独立轮廓，保留校园总览"
    : "拖动旋转，滚动缩放，右键平移";
  $("#view-mode").textContent = building
    ? building.bounds
      ? "建筑外观"
      : "轮廓待确认"
    : "校园全景";
}

function selectBuilding(code, updateHash = true) {
  if (!code) {
    overview(false, updateHash);
    return;
  }
  const building = buildings.find((item) => item.code === code);
  if (!building) return;
  if (current?.code !== code) clearGallery();
  current = building;
  $("#index-panel").hidden = true;
  detailPanel.hidden = false;
  setSidebar(true);
  sidebar.classList.add("show-detail");
  stage.classList.add("detail-open");
  stage.classList.remove("interior-view");
  $("#context-toggle").setAttribute("aria-pressed", "false");
  renderDetail(building);
  syncMobileDetailLayout();
  setSceneCopy(building);
  viewer?.select(building);
  if (!building.bounds) {
    viewer?.home();
    $("#context-toggle").setAttribute("aria-pressed", "true");
  }
  syncStartupControls();
  document.title = `${building.code} ${building.name} — LSEmap`;
  if (updateHash) history.pushState(null, "", `#${building.code}`);
}

function overview(keepIndex = false, updateHash = true, capture = null) {
  clearGallery();
  current = null;
  $("#index-panel").hidden = false;
  detailPanel.hidden = true;
  sidebar.classList.remove("show-detail");
  stage.classList.remove("detail-open", "interior-view");
  setSidebar(!mobile.matches || keepIndex);
  syncMobileDetailLayout();
  $("#context-toggle").setAttribute("aria-pressed", "true");
  setSceneCopy(null);
  viewer?.home(!capture, capture);
  syncStartupControls();
  document.title = "LSEmap — LSE校园地图";
  if (updateHash)
    history.pushState(null, "", location.pathname + location.search);
}

function showFailure(message) {
  // Fetch the fallback only when needed; metadata failure can still show it.
  $("#fallback img").src = galleryRecords.has("campus")
    ? galleryImageUrl("campus") : "/images/campus.webp";
  $("#fallback").hidden = false;
  $("#fallback-message").textContent = message;
  if (current) renderDetail(current);
  syncStartupControls();
  syncGalleryAction();
}

async function start() {
  const attempt = ++loadAttempt;
  startupController?.abort();
  startupController = new AbortController();
  const startupSignal = startupController.signal;
  const {mobile, decoderWorkers} = deviceBudget();
  const retrying = !$("#fallback").hidden;
  $("#loading-copy").textContent = "加载3D地图…";
  $("#fallback").hidden = true;
  viewer?.dispose();
  viewer = null;
  if (current && retrying) renderDetail(current);
  syncStartupControls();
  syncGalleryAction();
  let candidate, startupDownload;
  const onProgress = event => {
    if (attempt !== loadAttempt) return;
    const text = event.total
      ? event.loaded >= event.total
        ? "准备显示…"
        : `加载3D地图 ${Math.round(event.loaded / event.total * 100)}%`
      : "加载3D地图…";
    const copy = $("#loading-copy");
    if (copy.textContent !== text) copy.textContent = text;
  };
  const beginDownload = revision => {
    const options = {mobile, sourceModelSha256:revision, signal:startupSignal, onProgress, startupTransport};
    const navigation = __NAVIGATION_MODEL__;
    if (revision !== navigation.source || (import.meta.env.PROD && startupTransport?.desktop?.sourceModelSha256 !== revision))
      return startCampusDownload(options);
    const controller = new AbortController();
    const {signal, dispose} = combineAbortSignals([startupSignal, controller.signal]);
    const packed = import.meta.env.PROD && typeof DecompressionStream === "function";
    const transportUrl = packed ? compactCampusUrl + ".gz" : compactCampusUrl;
    const refine = signal => startCampusDownload({...options, signal, onProgress:undefined});
    const promise = downloadVerifiedModel(transportUrl, {
      // The HTTP cache owns this immutable asset. Reserve the one IndexedDB
      // slot for the much larger stationary scene across repeat visits.
      signal, onProgress, priority:"high", byteCache:null, fallbackIdleTimeout:5000,
      fallbackUrl:packed ? compactCampusUrl : undefined,
      expectedBytes:navigation.bytes, expectedSha256:navigation.sha256,
    }).then(bytes => ({url:compactCampusUrl, bytes})).catch(() => {
      throwIfAborted(signal);
      return startCampusDownload({...options, signal}).promise;
    }).finally(dispose);
    promise.catch(() => {});
    return {
      promise, cancel:() => controller.abort(), navigationUrl:compactCampusUrl,
      // Read timing only after navigation bytes are available and decoded.
      get refine() { return canRefineCampus(transportUrl) ? refine : null; },
    };
  };
  const decoderReady = import("./campus-decoder.js").then(({createCampusDecoder, disposeCampusDecoder}) => {
    if (startupSignal.aborted) return null;
    const loader = createCampusDecoder(decoderWorkers);
    return {loader, dispose: () => disposeCampusDecoder(loader)};
  });
  void decoderReady.catch(() => {});
  try {
    const viewerModule = import("./viewer.js");
    // Observe an early module failure while the metadata requests are pending.
    viewerModule.catch(() => {});
    if (!buildings.length && earlyRevision) startupDownload = beginDownload(earlyRevision);
    const {catalogue, gallery} = loadStartupMetadata({
      signal: startupSignal,
      needCatalogue: !buildings.length,
      needGallery: !galleryRecords.size,
    });
    if (catalogue) {
      const data = await catalogue;
      if (attempt !== loadAttempt) return;
      modelRevision = data.sourceModelSha256;
      modelEdition = data.version;
      if (startupDownload && earlyRevision !== modelRevision) {
        // The HTML and catalogue can briefly come from different releases.
        startupDownload.cancel();
        startupDownload = beginDownload(modelRevision);
      }
      startupDownload ??= beginDownload(modelRevision);
      document.documentElement.dataset.modelRevision = modelRevision;
      buildings = [...data.buildings].sort(
        (a, b) =>
          Number(b.status === "detailed") - Number(a.status === "detailed") ||
          a.code.localeCompare(b.code),
      );
      const exteriorCount = buildings.filter(building => building.detailedExterior).length;
      const interiorCount = buildings.filter(building => building.interior).length;
      $("#coverage-summary").textContent = `收录${buildings.length}个楼宇条目，${exteriorCount}栋提供外观模型，${interiorCount}栋提供局部内部。35L保留示意施工围挡，61A模型边界仍待校准；均非整栋内外完整复原。`;
      renderList();
      const code = decodeURIComponent(location.hash.slice(1));
      if (code) selectBuilding(code, false);
    }
    void gallery?.then(manifest => {
      if (attempt !== loadAttempt || manifest?.sourceModelSha256 !== modelRevision ||
          manifest?.version !== modelEdition) return;
      galleryRecords = new Map((manifest.images ?? []).filter(image =>
        image.sourceModelSha256 === modelRevision && image.modelAssetsSha256 === manifest.modelAssetsSha256 &&
        image.rendererSha256 === manifest.rendererSha256).map(image => [image.name, image]));
      syncGalleryAction();
      if (manifest.modelAssetsSha256)
        document.documentElement.dataset.modelAssetRevision = manifest.modelAssetsSha256;
    });
    startupDownload ??= beginDownload(modelRevision);
    const [{CampusViewer}, decoder] = await Promise.all([viewerModule, decoderReady]);
    if (attempt !== loadAttempt) return;
    candidate = new CampusViewer(
      $("#canvas-container"),
      $("#labels"),
      buildings,
      selectBuilding,
      () => {
        if (attempt === loadAttempt)
          showFailure("浏览器暂停了3D显示。可以重新加载，或继续查看建筑细节图。");
      },
      updateDetailQuality,
      modelRevision,
      (bearing) => { northArrow.style.transform = `rotate(${bearing}deg)`; },
      decoder?.loader,
    );
    viewer = candidate;
    if (current?.bounds) {
      syncMobileDetailLayout();
      candidate.select(current);
    }
    await candidate.load(onProgress, {sourceModelSha256:modelRevision, startupDownload});
    if (attempt !== loadAttempt) return;
    // Keep the open sheet, keyboard focus and already loaded previews intact.
    syncStartupControls();
    viewer.toggleLabels($("#labels-toggle").getAttribute("aria-pressed") === "true");
    if (!current) viewer.toggleContext($("#context-toggle").getAttribute("aria-pressed") === "true");
    syncGalleryAction();
  } catch (error) {
    // An abandoned attempt must never overwrite a successful retry.
    if (attempt !== loadAttempt || startupSignal.aborted || candidate?.disposed) return;
    startupDownload?.cancel();
    candidate?.dispose();
    viewer = null;
    console.error("Campus viewer could not load:", error);
    showFailure(
      buildings.length
        ? "模型未能加载。请重试，或从建筑目录查看细节图。"
        : "建筑目录未能加载，请检查网络后重试。",
    );
  } finally {
    if (!candidate) void decoderReady.then(decoder => decoder?.dispose(), () => {});
  }
}

$("#building-search").addEventListener("input", renderList);
$("#index-toggle").addEventListener("click", () => {
  if (current) {
    overview(true);
    return;
  }
  setSidebar(sidebar.classList.contains("closed"));
  if (!sidebar.classList.contains("closed")) $("#building-search").focus();
});
$(".skip-link").addEventListener("click", () => {
  overview(true);
  $("#building-search").focus();
});
$(".brand").addEventListener("click", (event) => {
  event.preventDefault();
  overview();
});
$("#overview").addEventListener("click", () => overview());
$("#zoom-in").addEventListener("click", () => viewer?.zoom(0.78));
$("#zoom-out").addEventListener("click", () => viewer?.zoom(1.28));
$("#north").addEventListener("click", () => viewer?.north());
for (const [id, callback] of [
  ["labels-toggle", (value) => viewer?.toggleLabels(value)],
  ["context-toggle", (value) => viewer?.toggleContext(value)],
]) {
  $(`#${id}`).addEventListener("click", () => {
    const value = $(`#${id}`).getAttribute("aria-pressed") !== "true";
    $(`#${id}`).setAttribute("aria-pressed", String(value));
    callback(value);
  });
}
$("#retry").addEventListener("click", start);
$("#help-open").addEventListener("click", () => $("#help-dialog").showModal());
$("#about-open").addEventListener("click", () =>
  $("#about-dialog").showModal(),
);
for (const dialog of document.querySelectorAll("dialog")) {
  dialog
    .querySelector("[data-close]")
    .addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      const rect = dialog.getBoundingClientRect();
      if (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      )
        dialog.close();
    }
  });
}
$("#gallery-prev").addEventListener("click", () => {
  galleryIndex = (galleryIndex - 1 + gallery.length) % gallery.length;
  renderGallery();
});
$("#gallery-next").addEventListener("click", () => {
  galleryIndex = (galleryIndex + 1) % gallery.length;
  renderGallery();
});
$("#gallery-dialog").addEventListener("keydown", (event) => {
  if (event.key === "ArrowLeft") $("#gallery-prev").click();
  if (event.key === "ArrowRight") $("#gallery-next").click();
});
window.addEventListener("popstate", () => {
  const code = decodeURIComponent(location.hash.slice(1));
  if (code) selectBuilding(code, false);
  else overview(false, false);
});
mobile.addEventListener("change", () => {
  // CSS and ResizeObserver adapt layout without rebuilding the selected view.
  if (!current) setSidebar(!mobile.matches);
  syncMobileDetailLayout();
});
const detailLayout = new ResizeObserver(syncMobileDetailLayout);
detailLayout.observe(detailPanel);
detailLayout.observe(mapToolbar);
window.addEventListener("pagehide", () => {
  startupController?.abort();
  viewer?.dispose();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) {
    viewer = null;
    startReleaseSync();
    start();
  }
});
setSidebar(!mobile.matches);
start();

startReleaseSync();
