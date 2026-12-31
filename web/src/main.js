import "./style.css";
import {homeDirection, portraitDirection} from "./camera-framing.js";
import {labelCover} from "./map-labels.js";
import {deviceBudget} from "./device-budget.js";
import {loadStartupMetadata, readStartupTransport} from "./startup-metadata.js";
import {cachedCampusTransfer, downloadVerifiedModel, startCampusDownload} from "./model-loading.js";
import {combineAbortSignals, throwIfAborted} from "./abort-utils.js";
import compactCampusUrl from "./campus-low-bandwidth.glb?url";
import {restoreNavigationGeometry} from "./navigation-geometry.js";
import { startReleaseSync } from "./release-sync.js";
import { buildingAliases, campusLandmarks, detailFor, roomSearch } from "./content.js";
import { galleryCaptureFor, galleryCards, galleryPreviewPath, isEntranceView, streetDirectory } from "./gallery-images.js";

function reserveBandwidth() {
  const connection = navigator.connection;
  return connection?.saveData || /2g/.test(connection?.effectiveType);
}

// WebKit need not expose network information. A slow cold directory transfer
// is also evidence that the map should have the connection to itself.
function deferDistrict() {
  if (reserveBandwidth() || navigator.connection?.effectiveType === '3g') return true;
  const url = new URL("/runtime/models/catalogue.json", location.href);
  const timing = performance.getEntriesByName(url.href, "resource").at(-1);
  if (timing?.transferSize > 0 && timing.responseStart > 0 &&
      timing.responseEnd - timing.responseStart > 600) return true;
  const rate = navigator.connection?.downlink;
  return rate > 0 && rate <= 2;
}

function navigationTransport(pack, source) {
  if (typeof DecompressionStream !== "function" || !pack || pack.sourceSha256 !== source ||
      !/^[a-f0-9]{64}$/.test(pack.sha256) || pack.url !== `/assets/campus-low-bandwidth-delta-${pack.sha256.slice(0,16)}.glb.gz` ||
      !Number.isSafeInteger(pack.bytes) || pack.bytes <= 0 || pack.bytes > 16*1024*1024) return null;
  // Reuse the precise preload on HTTPS. A plain static preview keeps the
  // gzip file, and both representations have the same decoded digest.
  const endpoint = `/models/campus.glb?overview=${pack.sha256.slice(0,16)}`;
  const preload = document.getElementById('campus-preload')?.getAttribute('href');
  const url = preload === endpoint ? endpoint : pack.url;
  return {...pack, url, restore:restoreNavigationGeometry};
}

function transferMbps(url) {
  const entries = performance.getEntriesByName(new URL(url, location.href).href, "resource");
  for (let i = entries.length - 1; i >= 0; --i) {
    const {transferSize, encodedBodySize, duration} = entries[i];
    // A preload can be followed by a zero-byte reuse or a 304. Neither
    // measures bandwidth. Include latency in both full transfer timings.
    if (transferSize > 300 && encodedBodySize >= 256 * 1024 && duration > 0)
      return encodedBodySize * 8 / (duration * 1000);
  }
}

function canRefineCampus(url) {
  const connection = navigator.connection;
  const speed = transferMbps(url);
  if (connection?.effectiveType === '3g') {
    // A high RTT can keep Chromium on 3G. Require two substantial downloads
    // already used by the map to clear twice the usual threshold.
    return connection.downlink >= 1 && speed > 4 && transferMbps(__PACKED_DAYLIGHT__.url) > 4;
  }
  if (speed !== undefined) return speed > 2;
  return !(connection?.downlink > 0 && connection.downlink <= 2);
}

const $ = (selector) => document.querySelector(selector);
const sidebar = $("#sidebar");
const stage = $("#stage");
const list = $("#building-list");
const directoryModes = $("#directory-modes");
let directoryMode = "buildings";
let activeStreet;
const detailPanel = $("#detail-panel");
const mapToolbar = $(".map-toolbar");
const northArrow = $("#north svg");
const indexToggle = $("#index-toggle");
const search = $("#building-search");
const coverSource = $("#loading source");
const coverImage = $(".loading-preview");
const coverMedia = coverSource.media;
const homeLayout = matchMedia(coverMedia);
function setHomeBearing() {
  const [x,,z] = homeLayout.matches ? portraitDirection : homeDirection;
  northArrow.style.transform = `rotate(${Math.round(Math.atan2(x, z) * 1800 / Math.PI) / 10}deg)`;
}
const galleryStage = $(".gallery-stage");
const galleryImage = $("#gallery-image");
const galleryPreview = $("#gallery-preview");
const galleryRetry = $("#gallery-retry");
// Short landscape phones use a side panel, leaving the map its full height.
const sheetLayout = matchMedia("(max-width: 700px) and (min-height: 481px), (max-width: 519px)");
const compactLayout = matchMedia("(max-width: 700px), (max-height: 480px)");
function releaseDigest(name) {
  const value = document.querySelector(`meta[name="${name}"]`)?.content;
  return /^[a-f0-9]{64}$/.test(value ?? "") ? value : null;
}
const earlyRevision = releaseDigest("lse-campus-revision");
const earlyAssets = releaseDigest("lse-model-assets");
const earlyRenderer = releaseDigest("lse-gallery-renderer");
const startupTransport = readStartupTransport(document);
const navigation = __NAVIGATION_MODEL__;
const preferred = navigationTransport(startupTransport?.navigation, navigation.sha256);
const supportsDraco = typeof WebAssembly === "object";
let buildings = [];
let findRooms;
let pendingRoom;
let modelRevision = "";
let modelEdition = "";
let galleryRecords = new Map();
let galleryPending = true;
let pendingLandmark;
let retryGallery;
let resumeGallery;
let viewer;
let current = null;
let desktopIndexOpen = true;
let compactIndexOpen = false;
let gallery = [];
let galleryIndex = 0;
let loadAttempt = 0;
let releaseSyncStarted = false;
let startupController;
let removeCoverLabels;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setSidebar(open) {
  if (!current) {
    if (compactLayout.matches) compactIndexOpen = open;
    else desktopIndexOpen = open;
  }
  if (!open || current) search.blur();
  sidebar.classList.toggle("closed", !open);
  sidebar.classList.toggle("show-detail", open && Boolean(current));
  // Apply the street framing on selection, never on each keystroke. The
  // result list can then grow or shrink without re-sizing the WebGL buffer.
  sidebar.classList.toggle("street-results", !current && Boolean(activeStreet) && Boolean(search.value.trim()));
  indexToggle.setAttribute("aria-expanded", String(open && !current));
  stage.classList.toggle("detail-open", open && Boolean(current));
  stage.inert = sheetLayout.matches && open && !current;
}

function syncMobileDetailLayout() {
  const open = sheetLayout.matches && stage.classList.contains("detail-open");
  const height = open ? Math.ceil(detailPanel.getBoundingClientRect().height) : 0;
  if (stage.style.getPropertyValue("--detail-sheet-height") !== `${height}px`)
    stage.style.setProperty("--detail-sheet-height", `${height}px`);
  const inset = open ? stage.getBoundingClientRect().bottom - mapToolbar.getBoundingClientRect().top : 0;
  viewer?.setMobileDetailInset(Math.max(0, inset));
}

function searchKey(text) {
  return text.normalize("NFKC").trim().toLowerCase().replace(/[’‘']/g, "").replace(/\s+/g, " ");
}

function indexStreets(views) {
  return views.map(view => ({...view, terms: [view.name, ...view.aliases].map(searchKey)}));
}
let landmarkIndex = indexStreets(campusLandmarks);

function matchingLandmarks(query) {
  const exact = landmarkIndex.find(({terms}) => terms.includes(query));
  // Keep the exact camera first, but include entrances and paths named for
  // the same place in either language. Avoid expanding short abbreviations.
  const keys = exact ? exact.terms.filter(term => term === query || term.length >= 4) : [query];
  return landmarkIndex.filter(({terms}) => terms.some(term => keys.some(key => term.includes(key))));
}

function buildingCodeFromHash(hash) {
  let code;
  try {
    code = decodeURIComponent(hash.slice(1)).trim().toUpperCase();
  } catch {
    return null;
  }
  return buildings.some(building => building.code === code) ? code : null;
}

function directoryRow(code, name, onClick) {
  const row = element("button", "building-row");
  row.setAttribute("aria-label", `${code} ${name}`);
  const marker = element("span", "row-arrow", "›");
  marker.setAttribute("aria-hidden", "true");
  row.append(
    element("span", "building-code", code),
    element("span", "building-name", name),
    marker,
  );
  row.addEventListener("click", onClick);
  return row;
}

// Only request a directory thumbnail while its row is near the viewport.
// It is decoration for a working text button, never a reason to fetch the full still.
const directoryPreviews = new IntersectionObserver(entries => {
  for (const {target, isIntersecting} of entries) {
    if (!isIntersecting || !list.contains(target)) continue;
    directoryPreviews.unobserve(target);
    const image = target.dataset.galleryName;
    target.src = galleryImageUrl(image, import.meta.env.PROD ? "strip" : null);
  }
}, {root:list, rootMargin:"60px 0px"});

function directoryPreview(image, className, fallback) {
  const preview = element("img", className);
  preview.dataset.galleryName = image;
  preview.alt = "";
  preview.decoding = "async";
  preview.fetchPriority = "low";
  preview.addEventListener("error", () => fallback ? preview.replaceWith(fallback) : preview.remove(), {once:true});
  return preview;
}

let previewTimer;
function scheduleDirectoryPreviews() {
  clearTimeout(previewTimer);
  if (!viewer?.ready || !list.querySelector("img:not([src])")) return;
  const observe = () => {
    for (const image of list.querySelectorAll("img:not([src])")) directoryPreviews.observe(image);
  };
  // Filtering stays synchronous. While a user types, short-lived result
  // rows must not queue downloads that compete with the next camera.
  if (search.value) previewTimer = setTimeout(observe, 210);
  else observe();
}

function addStreet({name, image, host, terms, capture}, query) {
  const row = directoryRow("地标", name, () => {
    if (!capture || !viewer?.ready || !$("#fallback").hidden) return;
    search.blur();
    overview(false, true, {...capture, landmarkHost: host});
    viewer.canvas.focus({preventScroll: true});
  });
  row.dataset.landmark = image;
  row.disabled = !capture || !viewer?.ready || !$("#fallback").hidden;
  if (activeStreet === image) row.setAttribute("aria-current", "location");
  if (capture) {
    const marker = row.querySelector(".building-code");
    marker.textContent = host;
    marker.replaceWith(directoryPreview(image, "street-preview", marker));
  }
  if (query && terms.includes(query)) {
    row.dataset.exact = "";
    list.prepend(row);
  } else list.append(row);
}

// Enter can precede the first 3D frame or the gallery's camera data.
function cancelLandmark() {
  if (!pendingLandmark) return;
  list.querySelector('[data-landmark][aria-busy]')?.removeAttribute("aria-busy");
  pendingLandmark = undefined;
}

function resolveLandmark() {
  if (!pendingLandmark) return;
  const row = list.querySelector(`[data-landmark="${CSS.escape(pendingLandmark)}"]`);
  if (!row || document.activeElement !== search || current || !$("#fallback").hidden)
    return cancelLandmark();
  if (row.disabled) {
    row.setAttribute("aria-busy", "true");
    return;
  }
  cancelLandmark();
  row.click();
}

function renderList() {
  const query = searchKey(search.value);
  const section = query ? "search" : directoryMode;
  directoryModes.hidden = Boolean(query);
  directoryPreviews.disconnect();
  list.replaceChildren();
  if (section === "buildings" || query) {
    for (const {code, name, address} of buildings) {
      const aliases = (buildingAliases[code] ?? []).map(searchKey);
      if (query && !searchKey(`${code} ${name} ${address}`).includes(query) &&
          !aliases.some(alias => alias.includes(query))) continue;
      const row = directoryRow(code, name, () => selectBuilding(code));
      row.dataset.code = code;
      if (query && (code.toLowerCase() === query || aliases.includes(query))) row.dataset.exact = "";
      list.append(row);
    }
  }
  // Search all categories together. An exact street name retains its address matches.
  if (section === "streets" || (query.length >= 2 && !list.querySelector("[data-exact]"))) {
    const matches = query ? matchingLandmarks(query) : landmarkIndex;
    if (matches.length && !galleryRecords.size && !galleryPending) retryGallery?.();
    if (galleryPending || galleryRecords.size)
      for (const view of matches) addStreet(view, query);
  }
  // A partial landmark match (for example 白马酒吧 for 酒吧) must not
  // suppress room results such as Three Tuns when the gallery arrives.
  if (findRooms && (section === "rooms" ||
      query.length >= 2 && !list.querySelector("[data-exact]"))) {
    const listed = new Set(Array.from(list.children, row => row.dataset.code));
    for (const {code, id, label} of findRooms(query || undefined)) {
      if (listed.has(code)) continue;
      const name = label.startsWith(code + ".") ? label.slice(code.length + 1) : label;
      const row = directoryRow(code, name, () => selectBuilding(code, true, id));
      row.dataset.code = code;
      row.dataset.space = id;
      list.append(row);
    }
  }
  // A single building can show its real exterior without downloading
  // thirty-two facade images on the unfiltered directory.
  const single = list.childElementCount === 1 && list.firstElementChild;
  if (query && single && single.dataset.code && !single.dataset.space && galleryRecords.size) {
    const code = single.dataset.code;
    const exterior = galleryRecords.get(code.toLowerCase() + "-exterior") ??
      [...galleryRecords.values()].find(view => view.code === code && view.mode === "exterior");
    if (exterior?.code === code && exterior.mode === "exterior")
      single.prepend(directoryPreview(exterior.name, "building-preview"));
  }
  scheduleDirectoryPreviews();
  const empty = $("#empty-search");
  empty.hidden = Boolean(list.childElementCount) || !buildings.length;
  empty.textContent = section === "streets" ? "街景暂时无法加载" : "未找到匹配结果。";
  resolveLandmark();
}

directoryModes.addEventListener("click", event => {
  const button = event.target.closest("[data-directory]");
  if (!button || button.dataset.directory === directoryMode) return;
  directoryMode = button.dataset.directory;
  if (directoryMode === "streets") resumeGallery?.();
  for (const tab of directoryModes.querySelectorAll("button"))
    tab.setAttribute("aria-pressed", String(tab === button));
  list.scrollTop = 0;
  renderList();
});

function clearGallery() {
  const dialog = $("#gallery-dialog");
  if (dialog.open) dialog.close();
  gallery = [];
  galleryIndex = 0;
}

function showGallery(images, index) {
  retryGallery?.();
  gallery = images;
  galleryIndex = index;
  renderGallery();
  $("#gallery-dialog").showModal();
}

// An image opened before the manifest arrives must keep its cache key for
// this page. Other sizes and later visits still use their published digests.
const earlyImageUrls = new Map();
function galleryImageUrl(name, variant) {
  const path = variant ? galleryPreviewPath(name, variant) : `/images/${name}.webp`;
  if (earlyImageUrls.has(path)) return earlyImageUrls.get(path);
  const digest = galleryRecords.get(name)?.sha256;
  // Previews can appear before the gallery index. A new export or lighting
  // pass must invalidate them even when the native Blender file is unchanged.
  const revisions = earlyRevision === modelRevision
    ? [modelRevision, earlyAssets, earlyRenderer] : [modelRevision];
  const key = digest?.slice(0, 12) ?? revisions.filter(Boolean).map(value => value.slice(0, 12)).join("-");
  const url = `${path}?v=${modelEdition}-${key}`;
  if (!digest) earlyImageUrls.set(path, url);
  return url;
}

function setGalleryPreview(image, name, variant) {
  image.dataset.galleryName = name;
  image.decoding = "async";
  if (import.meta.env.PROD && variant) {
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

function streetCapture(button) {
  const capture = galleryCaptureFor(current, galleryRecords.get(button.dataset.capture));
  return capture?.mode === "exterior" ? capture : null;
}

function syncGalleryAction() {
  $("#gallery-explore").hidden = !galleryCapture();
  const street = $("#street-view");
  if (street) street.disabled = !viewer?.ready || !streetCapture(street);
}

function loadGalleryImage(name) {
  const url = galleryImageUrl(name);
  if (galleryImage.getAttribute("src") === url && galleryRetry.hidden) return;
  galleryStage.setAttribute("aria-busy", "true");
  galleryRetry.hidden = true;
  galleryImage.hidden = true;
  galleryPreview.hidden = true;
  // Reuse the decoded card or strip and never leave the previous view
  // visible underneath the new caption.
  for (const preview of detailPanel.querySelectorAll("img[data-gallery-name]")) {
    if (preview.dataset.galleryName !== name || !preview.complete || !preview.naturalWidth) continue;
    galleryPreview.src = preview.currentSrc;
    galleryPreview.hidden = false;
    break;
  }
  galleryImage.src = url;
}

function settleGalleryImage() {
  if (!galleryImage.complete) return;
  const loaded = galleryImage.naturalWidth > 0;
  galleryStage.setAttribute("aria-busy", "false");
  galleryRetry.hidden = loaded;
  galleryImage.hidden = !loaded;
  if (loaded) {
    galleryPreview.hidden = true;
    galleryPreview.removeAttribute("src");
  }
}
galleryImage.addEventListener("load", settleGalleryImage);
galleryImage.addEventListener("error", settleGalleryImage);
galleryRetry.addEventListener("click", () => loadGalleryImage(gallery[galleryIndex][0]));

function renderGallery() {
  syncGalleryAction();
  const [name, caption] = gallery[galleryIndex];
  galleryImage.alt = caption;
  loadGalleryImage(name);
  $("#gallery-title").textContent = caption;
  $("#gallery-position").textContent =
    `${galleryIndex + 1} / ${gallery.length}`;
  $("#gallery-prev").disabled = gallery.length === 1;
  $("#gallery-next").disabled = gallery.length === 1;
}

// Keep the button and keyboard focus when moving between rooms. Each new
// image owns its fallback so an earlier load cannot replace the current one.
function detailPreview(images, {cover, names}) {
  if (!images.length) return () => {};
  const photo = element("button", "detail-photo");
  photo.id = "detail-preview";
  const action = element("span", "", "查看细节 ↗");
  let index = -1;
  photo.addEventListener("click", () => showGallery(images, index));
  detailPanel.append(photo);
  return name => {
    const match = name ? images.findIndex(([id]) => id === name) : -1;
    const next = match < 0 ? cover : match;
    if (next === index) return;
    index = next;
    const [id, label] = images[index];
    photo.setAttribute("aria-label", `放大查看${label}`);
    const image = element("img");
    image.alt = label;
    image.width = 500;
    image.height = 360;
    if (compactLayout.matches) image.loading = "lazy";
    setGalleryPreview(image, id, names.has(id) ? "card" : null);
    photo.replaceChildren(image, action);
  };
}

function renderDetail(building, roomId = null) {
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
  const setExpanded = (expanded) => {
    if (!sheetLayout.matches || detailPanel.dataset.expanded === String(expanded)) return;
    detailPanel.dataset.expanded = String(expanded);
    disclosure.setAttribute("aria-expanded", String(expanded));
    disclosure.textContent = expanded ? "收起" : "详情";
    detailPanel.scrollTop = 0;
    syncMobileDetailLayout();
  };
  disclosure.addEventListener("click", () => setExpanded(detailPanel.dataset.expanded !== "true"));
  // Keep swipes local to the heading. Map gestures, content scrolling and the
  // horizontal gallery retain their own touch handling.
  let swipe;
  heading.addEventListener("pointerdown", event => {
    if (!sheetLayout.matches || event.pointerType !== "touch") return;
    swipe = event.isPrimary && !event.target.closest("button") ? event : null;
    if (swipe) heading.setPointerCapture(event.pointerId);
  });
  heading.addEventListener("pointerup", event => {
    if (swipe?.pointerId !== event.pointerId) return;
    const dy = event.clientY - swipe.clientY;
    if (Math.abs(dy) > Math.max(24, Math.abs(event.clientX - swipe.clientX))) setExpanded(dy < 0);
    swipe = null;
  });
  heading.addEventListener("lostpointercapture", () => { swipe = null; });
  heading.append(back, identity, disclosure);
  const address = element("p", "detail-address", building.address);
  address.id = "detail-address";
  detailPanel.append(heading, address);
  const cards = galleryCards(building, details);
  const preview = detailPreview(details.images, cards);
  preview(building.interiorSpaces?.find(room => room.id === roomId)?.gallery);
  const actions = element("div", "detail-actions");
  let openInterior;
  let requestedInterior = null;
  if (building.bounds) {
    const exterior = element("button", "", "建筑外观");
    exterior.id = "exterior-view";
    exterior.setAttribute("aria-pressed", "true");
    function openExterior(capture, closeup = false) {
      // Fit the facade to the space actually available after room controls
      // close. ResizeObserver runs too late for this camera change.
      if (stage.classList.contains("interior-view")) {
        stage.classList.remove("interior-view");
        if ($("#interior-sections")) $("#interior-sections").hidden = true;
        if ($("#interior-spaces")) $("#interior-spaces").hidden = true;
        if (detailPanel.dataset.expanded === "false") syncMobileDetailLayout();
      }
      setExpanded(false);
      requestedInterior = null;
      preview(capture?.name ?? (closeup ? cards.entrance : null));
      if (closeup && !capture) viewer.showDetail(building);
      else viewer.select(building, capture);
      setSceneCopy(building);
      const street = Boolean(capture && capture.name === details.streetView?.name);
      if (closeup || street) {
        $("#scene-subtitle").textContent = "拖动旋转，右键或Shift拖动平移";
        $("#view-mode").textContent = street ? details.streetView.label : building.detailView.label;
      }
      exterior.setAttribute("aria-pressed", String(!closeup && !street));
      $("#street-view")?.setAttribute("aria-pressed", String(street));
      $("#interior-view")?.setAttribute("aria-pressed", "false");
      $("#detail-view")?.setAttribute("aria-pressed", String(closeup));
      $("#context-toggle").disabled = false;
      $("#context-toggle").setAttribute("aria-pressed", String(viewer.contextVisible));
    }
    exterior.addEventListener("click", () => openExterior(null));
    $("#gallery-explore").onclick = async () => {
      const capture = galleryCapture();
      if (!capture || building !== current) return;
      if (capture.mode === "campus") {
        overview(false, true, {...capture, landmarkHost: building.code});
        $("#overview").focus({ preventScroll: true });
        return;
      }
      clearGallery();
      if (capture.mode === "interior") {
        await openInterior(capture.spaceId, capture);
        if (building !== current || requestedInterior?.capture !== capture || $("#gallery-dialog").open) return;
      } else {
        openExterior(capture, isEntranceView(building, capture));
      }
      const focus = sheetLayout.matches ? disclosure : actions.querySelector('[aria-pressed="true"]') ?? exterior;
      focus.focus({ preventScroll: true });
    };
    actions.append(exterior);
    if (details.streetView) {
      const street = element("button", "", details.streetView.label);
      street.id = "street-view";
      street.dataset.capture = details.streetView.name;
      street.setAttribute("aria-pressed", "false");
      street.addEventListener("click", () => {
        const capture = streetCapture(street);
        if (!capture) return;
        const portrait = details.streetView.portrait;
        const narrow = viewer.canvas.clientWidth < viewer.canvas.clientHeight;
        openExterior(portrait && narrow ? {...capture, view: portrait} : capture);
      });
      actions.append(street);
    }
    if (building.detailView) {
      const closeup = element("button", "", building.detailView.label);
      closeup.id = "detail-view";
      closeup.setAttribute("aria-pressed", "false");
      closeup.addEventListener("click", () => openExterior(null, true));
      actions.append(closeup);
    }
    if (building.interior) {
      const interiorLabel = building.interiorStudy ? "室内样本" : "公共内部";
      const interior = element("button", "", interiorLabel);
      interior.id = "interior-view";
      interior.setAttribute("aria-pressed", "false");
      let visibleSpace = "default";
      openInterior = async (spaceId = null, capture = null) => {
        setExpanded(false);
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
          visibleSpace = spaceId ?? "default";
          preview(capture?.name ?? space?.gallery ?? cards.interior);
          interior.setAttribute("aria-pressed", "true");
          exterior.setAttribute("aria-pressed", "false");
          $("#detail-view")?.setAttribute("aria-pressed", "false");
          $("#street-view")?.setAttribute("aria-pressed", "false");
          $("#scene-kicker").textContent = `${building.code} / ${study ? "ROOM STUDY" : "PUBLIC INTERIOR"}`;
          $("#scene-subtitle").textContent = study
            ? study.label
            : "拖动旋转，右键或Shift拖动平移";
          $("#view-mode").textContent = interiorLabel;
          $("#context-toggle").disabled = true;
          stage.classList.add("interior-view");
          if (spaceControl) {
            $("#interior-spaces").hidden = false;
            spaceControl.value = visibleSpace;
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
          if (roomId && !stage.classList.contains("interior-view")) {
            preview();
            viewer.select(building);
          }
          if (spaceControl) spaceControl.value = visibleSpace;
          interior.textContent = "加载失败，重试";
          interior.dataset.failed = "true";
        } finally {
          if (!requestedInterior || request === requestedInterior) {
            interior.disabled = false;
            if (spaceControl) spaceControl.disabled = false;
            if (!interior.dataset.failed) interior.textContent = interiorLabel;
            if (current === building) syncMobileDetailLayout();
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
  if (building.detailedExterior) {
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
  pendingRoom = roomId && openInterior ? {id: roomId, open: openInterior} : null;
}

// A facade can be navigated while its streets are still in transit. Keep
// campus-only actions disabled until the full scene is available.
function syncStartupControls() {
  const failed = !$("#fallback").hidden;
  const ready = !failed && Boolean(viewer?.ready);
  const canNavigate = !failed && Boolean(viewer?.canNavigate);
  const loading = $("#loading");
  const hideCover = failed || canNavigate;
  // A fresh catalogue may arrive before the rest of its release. Do not
  // assign its buildings to an older image, even for the loading frame.
  const canPickCover = !hideCover && !current && buildings.length &&
    modelRevision === navigation.source && navigation.coversCurrent;
  if (removeCoverLabels && !canPickCover) {
    removeCoverLabels(ready);
    removeCoverLabels = null;
  }
  if (loading.hidden !== hideCover) {
    // A hidden picture still reacts to rotation. Pin its current choice
    // until a retry actually needs a responsive cover again.
    coverSource.media = hideCover ? (matchMedia(coverMedia).matches ? "all" : "not all") : coverMedia;
    loading.hidden = hideCover;
  }
  // Image headers expose dimensions before the street map can be painted.
  if (canPickCover && !removeCoverLabels && coverImage.complete && coverImage.naturalWidth) {
    removeCoverLabels = labelCover($("#labels"), coverImage, buildings, selectBuilding);
  }
  for (const id of ["zoom-in", "zoom-out", "north"]) $(`#${id}`).disabled = !canNavigate;
  for (const id of ["labels-toggle", "context-toggle"]) $(`#${id}`).disabled = !ready;
  for (const action of detailPanel.querySelectorAll(".detail-actions button"))
    action.disabled = !ready || (action.id === "street-view" && !streetCapture(action));
  for (const row of list.querySelectorAll("[data-landmark]"))
    row.disabled = !ready || !galleryRecords.has(row.dataset.landmark);
  resolveLandmark();

  // A directory selection can precede the first frame. Only the latest
  // sheet can open a room, and it needs no exterior download or camera flight.
  if (ready && pendingRoom) {
    const {id, open} = pendingRoom;
    pendingRoom = null;
    viewer.highlight(current.code);
    void open(id);
  }
}

function updateDetailQuality({ code, kind, state }) {
  if (current?.code !== code || !$("#fallback").hidden) return;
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

function setSceneCopy(building, street = null) {
  $(".map-caption").hidden = !(building || street);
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
    : street?.name ?? "校园全景";
}

function selectBuilding(code, updateHash = true, roomId = null) {
  if (!code) {
    overview(false, updateHash);
    return;
  }
  const building = buildings.find((item) => item.code === code);
  if (!building) return;
  resumeGallery?.();
  if (current?.code !== code) clearGallery();
  current = building;
  $("#index-panel").hidden = true;
  detailPanel.hidden = false;
  setSidebar(true);
  stage.classList.remove("interior-view");
  $("#context-toggle").setAttribute("aria-pressed", "false");
  renderDetail(building, roomId);
  syncMobileDetailLayout();
  setSceneCopy(building);
  if (!pendingRoom) viewer?.select(building);
  if (!building.bounds) {
    viewer?.home();
    $("#context-toggle").setAttribute("aria-pressed", "true");
  }
  syncStartupControls();
  document.title = `${building.code} ${building.name} — LSEmap`;
  if (updateHash && location.hash !== `#${building.code}`) history.pushState(null, "", `#${building.code}`);
}

function overview(keepIndex = false, updateHash = true, capture = null) {
  clearGallery();
  const street = capture && landmarkIndex.find(item => item.image === capture.name);
  activeStreet = street?.image ?? null;
  list.querySelector("[aria-current]")?.removeAttribute("aria-current");
  if (activeStreet) {
    list.querySelector(`[data-landmark="${CSS.escape(activeStreet)}"]`)?.setAttribute("aria-current", "location");
  }
  current = null;
  pendingRoom = null;
  $("#index-panel").hidden = false;
  detailPanel.hidden = true;
  stage.classList.remove("interior-view");
  setSidebar(keepIndex || (!compactLayout.matches && desktopIndexOpen));
  syncMobileDetailLayout();
  $("#context-toggle").setAttribute("aria-pressed", "true");
  setSceneCopy(null, street);
  viewer?.home(!capture, capture);
  syncStartupControls();
  document.title = "LSEmap — LSE校园地图";
  if (updateHash && location.hash)
    history.pushState(null, "", location.pathname + location.search);
}

function showFailure(message) {
  // Fetch the fallback only when needed; metadata failure can still show it.
  $("#fallback img").src = galleryRecords.has("campus")
    ? galleryImageUrl("campus") : "/images/campus.webp";
  $("#fallback").hidden = false;
  $("#fallback-message").textContent = message;
  // Only a lost WebGL context can leave an active interior to reset.
  // A failed startup transfer should leave the reader's sheet intact.
  if (current && viewer) renderDetail(current, pendingRoom?.id);
  detailPanel.querySelector(".detail-quality")?.setAttribute("hidden", "");
  syncStartupControls();
  syncGalleryAction();
}

// Search and selection need the gallery immediately, including selections
// made with pushState. An untouched overview can present its first frame first.
function galleryOpportunity(signal) {
  if (location.hash || current || search.value || directoryMode === "streets" || galleryRecords.size) return;
  return new Promise(resolve => {
    function resume() {
      signal.removeEventListener("abort", resume);
      if (resumeGallery === resume) resumeGallery = undefined;
      resolve();
    }
    resumeGallery = resume;
    signal.addEventListener("abort", resume, {once:true});
  });
}

// Backdrop blur forces the browser to composite the WebGL canvas again on
// every frame. Keep the glass rim and tint during continuous camera changes.
// A tap or an isolated camera cut leaves the material alone.
function trackCameraMotion({controls, canvas}, signal) {
  const quietTime = 180;
  let previous = -Infinity;
  let timer;
  function restore() {
    clearTimeout(timer);
    timer = undefined;
    previous = -Infinity;
    document.body.classList.remove("camera-moving");
  }
  function settle() {
    const remaining = previous + quietTime - performance.now();
    if (remaining > 0) timer = setTimeout(settle, remaining);
    else restore();
  }
  function changed() {
    if (document.hidden) return;
    const now = performance.now();
    if (timer === undefined && now - previous < quietTime) {
      document.body.classList.add("camera-moving");
      timer = setTimeout(settle, quietTime);
    }
    previous = now;
  }
  function disconnect() {
    controls.removeEventListener("change", changed);
    restore();
  }
  controls.addEventListener("change", changed);
  document.addEventListener("visibilitychange", restore, {signal});
  canvas.addEventListener("webglcontextlost", disconnect, {signal, once:true});
  signal.addEventListener("abort", disconnect, {once:true});
}

async function start() {
  const attempt = ++loadAttempt;
  startupController?.abort();
  startupController = new AbortController();
  const startupSignal = startupController.signal;
  const {mobile, decoderWorkers} = deviceBudget();
  galleryPending = !galleryRecords.size;
  retryGallery = null;
  setHomeBearing();
  const status = $(".loading-status");
  const arc = $("#loading-arc");
  const copy = $("#loading-copy");
  let lastPercent;
  const onProgress = ({loaded, total}) => {
    if (attempt !== loadAttempt) return;
    const percent = total > 0 ? Math.min(100, Math.floor(loaded / total * 100)) : null;
    // A decoder can emit many small chunks in one frame. Update only on a
    // visible step and leave unknown-length transfers indeterminate.
    if (percent === lastPercent) return;
    lastPercent = percent;
    if (percent === null) {
      status.removeAttribute("aria-valuenow");
      arc.setAttribute("stroke-dashoffset", "75");
      copy.textContent = "加载3D地图…";
    } else {
      status.setAttribute("aria-valuenow", percent);
      arc.setAttribute("stroke-dashoffset", 100 - percent);
      copy.textContent = percent === 100 ? "准备显示…" : `加载3D地图 ${percent}%`;
    }
  };
  onProgress({});
  $("#fallback").hidden = true;
  viewer?.dispose();
  viewer = null;
  syncStartupControls();
  syncGalleryAction();
  let candidate, startupDownload;
  const beginDownload = revision => {
    const options = {mobile, sourceModelSha256:revision, signal:startupSignal, onProgress, startupTransport};
    if (revision !== navigation.source || (import.meta.env.PROD && startupTransport?.desktop?.sourceModelSha256 !== revision))
      return startCampusDownload(options);
    const controller = new AbortController();
    const {signal, dispose} = combineAbortSignals([startupSignal, controller.signal]);
    let transportUrl = preferred?.url ?? compactCampusUrl;
    const refine = signal => startCampusDownload({...options, signal, onProgress:undefined, priority:"low"});
    const promise = downloadVerifiedModel(compactCampusUrl, {
      // This local, hashed asset uses a preload without crossorigin. WebKit
      // matches its mode and Chromium also matches the credentials flag.
      fetchModel: (url, options) => fetch(url, {...options, mode:"no-cors", credentials:"include"}),
      // The HTTP cache owns this immutable asset. Reserve the one IndexedDB
      // slot for the much larger stationary scene across repeat visits.
      signal, onProgress, priority:"high", byteCache:null, fallbackIdleTimeout:5000,
      preferred,
      expectedBytes:navigation.bytes, expectedSha256:navigation.sha256,
    }).then(bytes => {
      if (bytes.byteLength === navigation.bytes) transportUrl = compactCampusUrl;
      return {url:compactCampusUrl, bytes};
    }).catch(() => {
      throwIfAborted(signal);
      return startCampusDownload({...options, signal}).promise;
    }).finally(dispose);
    promise.catch(() => {});
    return {
      promise, cancel:() => controller.abort(), navigationUrl:compactCampusUrl,
      whenRefinable(signal, begin, environmentReady) {
        if (!supportsDraco || signal.aborted) return;
        const connection = navigator.connection;
        // Recheck the budget after the lighting arrives or the link changes.
        // One read owns the decision while IndexedDB is opening.
        let phase = "initial";
        const check = async () => {
          if (signal.aborted || reserveBandwidth() || phase === "reading" || phase === "started") return;
          let cached;
          if (phase === "initial" && !canRefineCampus(transportUrl)) {
            phase = "reading";
            cached = await cachedCampusTransfer({...options, signal}).catch(() => null);
            phase = "waiting";
            if (signal.aborted || reserveBandwidth()) return;
          }
          const cacheOnly = !canRefineCampus(transportUrl);
          if (cacheOnly && !cached) return;
          phase = "started";
          connection?.removeEventListener?.("change", check);
          begin(cached ? () => cached : refine, {cacheOnly});
        };
        connection?.addEventListener?.("change", check, {signal});
        environmentReady.then(check, check);
        check();
      },
    };
  };
  // Only import failures poison the browser's module cache. Keep network
  // and WebGL errors on the in-page retry path.
  const startupModule = (name, promise) => {
    promise.catch(() => {
      if (!startupSignal.aborted) window.dispatchEvent(new CustomEvent("lse:moduleError", {detail:name}));
    });
    return promise;
  };
  const decoderReady = startupModule("campus-decoder", import("./campus-decoder.js")).then(({createCampusDecoder, disposeCampusDecoder}) => {
    if (startupSignal.aborted) return null;
    // Keep overview bandwidth available even on desktops with no network
    // estimate. A direct building link or a raw GLB still needs Draco early.
    const lazy = !supportsDraco || preferred && !location.hash && !current;
    const loader = createCampusDecoder(decoderWorkers, {preload:!lazy});
    return {loader, dispose: () => disposeCampusDecoder(loader)};
  });
  void decoderReady.catch(() => {});
  try {
    const viewerModule = startupModule("viewer", import("./viewer.js"));
    if (!buildings.length && earlyRevision) startupDownload = beginDownload(earlyRevision);
    const {catalogue, gallery, retryGallery: retry} = loadStartupMetadata({
      signal: startupSignal,
      needCatalogue: !buildings.length,
      needGallery: !galleryRecords.size,
      galleryAfter: galleryOpportunity(startupSignal),
      earlyRevision, earlyAssets, earlyRenderer, currentRevision: modelRevision,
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
      findRooms = roomSearch(buildings);
      const exteriorCount = buildings.filter(building => building.detailedExterior).length;
      const interiorCount = buildings.filter(building => building.interior).length;
      $("#coverage-summary").textContent = `收录${buildings.length}个楼宇条目，${exteriorCount}栋提供外观模型，${interiorCount}栋提供局部内部。35L保留示意施工围挡，61A模型边界仍待校准；均非整栋内外完整复原。`;
      renderList();
      const code = buildingCodeFromHash(location.hash);
      if (code) selectBuilding(code, false);
      else syncStartupControls();
    }
    function acceptGallery(manifest) {
      if (attempt !== loadAttempt || startupSignal.aborted) return;
      galleryPending = false;
      const digest = /^[a-f0-9]{64}$/;
      if (manifest?.sourceModelSha256 === modelRevision && manifest.version === modelEdition &&
          digest.test(manifest.rendererSha256) && digest.test(manifest.modelAssetsSha256) && Array.isArray(manifest.images)) {
        galleryRecords = new Map(manifest.images.filter(image =>
          image?.sourceModelSha256 === modelRevision && image.modelAssetsSha256 === manifest.modelAssetsSha256 &&
          typeof image.name === "string" && digest.test(image.sha256) &&
          image.rendererSha256 === manifest.rendererSha256).map(image => [image.name, image]));
        document.documentElement.dataset.modelAssetRevision = manifest.modelAssetsSha256;
        landmarkIndex = indexStreets(streetDirectory(buildings, galleryRecords));
      }
      if (directoryMode === "streets" || search.value) renderList();
      if (!manifest && $("#gallery-dialog").open) retryGallery?.();
      syncGalleryAction();
    }
    retryGallery = () => {
      if (galleryPending) return;
      const request = retry();
      if (!request) return;
      galleryPending = true;
      void request.then(acceptGallery);
    };
    void gallery?.then(acceptGallery);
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
      (bearing) => {
        if (candidate?.canNavigate) northArrow.style.transform = `rotate(${bearing}deg)`;
      },
      decoder?.loader,
    );
    candidate.homeLayout = homeLayout;
    viewer = candidate;
    if (current?.bounds) {
      syncMobileDetailLayout();
      if (!pendingRoom) candidate.select(current);
    }
    await candidate.load(onProgress, {sourceModelSha256:modelRevision, startupDownload, deferDistrict:deferDistrict()});
    if (attempt !== loadAttempt) return;
    // Allow a later deployment to recover once in this same tab.
    try { sessionStorage.removeItem("lsemap-startup-reload"); } catch { /* Private browsing. */ }
    // Until the first interactive frame, only the HTML bootstrap may reload
    // a failed module. A second release check here would race its retry.
    if (!releaseSyncStarted) {
      startReleaseSync();
      releaseSyncStarted = true;
    }
    trackCameraMotion(candidate, startupSignal);
    scheduleDirectoryPreviews();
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
    if (attempt === loadAttempt && resumeGallery) {
      const resume = resumeGallery;
      if (candidate?.ready) requestAnimationFrame(() => requestAnimationFrame(resume));
      else resume();
    }
  }
}

// Link the existing controls without moving the camera, scrolling the list
// or revealing a label that was hidden to avoid a collision.
function linkBuildings(source, destination) {
  let highlighted;
  function point(event) {
    if (event.pointerType === "touch") return;
    const row = event.target.closest("button[data-code]");
    if (!row || row.contains(event.relatedTarget)) return;
    highlighted?.classList.remove("is-linked");
    highlighted = destination.querySelector(`button[data-code="${CSS.escape(row.dataset.code)}"]`);
    highlighted?.classList.add("is-linked");
  }
  function clear(event) {
    if (event.target.closest("button[data-code]")?.contains(event.relatedTarget)) return;
    highlighted?.classList.remove("is-linked");
    highlighted = null;
  }
  source.addEventListener("pointerover", point);
  source.addEventListener("pointerout", clear);
  source.addEventListener("focusin", point);
  source.addEventListener("focusout", clear);
}
linkBuildings(list, $("#labels"));
linkBuildings($("#labels"), list);

function updateSearch() {
  cancelLandmark();
  resumeGallery?.();
  list.scrollTop = 0;
  renderList();
}
function clearSearch() {
  search.value = "";
  updateSearch();
  search.focus({preventScroll: true});
}
$("#clear-search").addEventListener("click", clearSearch);
search.addEventListener("input", updateSearch);
search.addEventListener("blur", cancelLandmark);
search.addEventListener("compositionstart", cancelLandmark);
search.addEventListener("keydown", event => {
  if (event.isComposing) return;
  if (event.key === "ArrowDown") {
    const first = list.querySelector("button:enabled");
    if (first) {
      event.preventDefault();
      first.focus();
    }
    return;
  }
  if (event.key !== "Enter") return;
  const row = list.childElementCount === 1 ? list.firstElementChild : list.querySelector("[data-exact]");
  if (row?.disabled && row.dataset.landmark && row.hasAttribute("data-exact")) {
    event.preventDefault();
    pendingLandmark = row.dataset.landmark;
    resolveLandmark();
  } else if (row && !row.disabled) {
    event.preventDefault();
    row.click();
    if (row.dataset.code) detailPanel.querySelector(".back-button").focus({preventScroll: true});
  }
});
list.addEventListener("keydown", event => {
  if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
  const rows = [search, ...list.querySelectorAll("button:enabled")];
  const index = rows.indexOf(event.target);
  if (index < 1) return;
  event.preventDefault();
  rows[index + (event.key === "ArrowUp" ? -1 : 1)]?.focus();
});
indexToggle.addEventListener("click", event => {
  if (current) overview(true);
  else setSidebar(sidebar.classList.contains("closed"));
  // Touch users can browse the list without bringing up the software keyboard.
  if (!sidebar.classList.contains("closed") && (event.detail === 0 || matchMedia("(pointer: fine)").matches))
    search.focus({preventScroll: true});
});
$(".workspace").addEventListener("click", event => {
  // The inert map retargets an outside tap to the workspace.
  if (stage.inert && event.target === event.currentTarget) setSidebar(false);
});
document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (event.isComposing || event.defaultPrevented) return;
  if (event.target === search && search.value) {
    event.preventDefault();
    clearSearch();
    return;
  }
  if (sheetLayout.matches && detailPanel.dataset.expanded === "true" && current) {
    $("#detail-disclosure").click();
    $("#detail-disclosure").focus({preventScroll: true});
  } else if (stage.inert) {
    setSidebar(false);
    indexToggle.focus({preventScroll: true});
  }
});
$(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  if (current) overview(true);
  else setSidebar(true);
  search.focus({preventScroll: true});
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
  selectBuilding(buildingCodeFromHash(location.hash), false);
});
function syncSidebarLayout() {
  // CSS and ResizeObserver adapt layout without rebuilding the selected view.
  setSidebar(Boolean(current) || (compactLayout.matches ? compactIndexOpen : desktopIndexOpen));
  syncMobileDetailLayout();
}
sheetLayout.addEventListener("change", syncSidebarLayout);
compactLayout.addEventListener("change", syncSidebarLayout);
const detailLayout = new ResizeObserver(syncMobileDetailLayout);
detailLayout.observe(detailPanel);
detailLayout.observe(mapToolbar);
window.addEventListener("pagehide", event => {
  // Safari may freeze the whole page and resume it without restarting JS.
  if (event.persisted) return;
  startupController?.abort();
  removeCoverLabels?.(false);
  viewer?.dispose();
});
window.addEventListener("pageshow", event => {
  if (event.persisted && viewer?.ready) {
    viewer.resize();
    viewer.needsRender = true;
  }
});
homeLayout.addEventListener("change", () => {
  if (!viewer?.canNavigate) setHomeBearing();
});
coverImage.addEventListener("load", () => {
  if (!$("#loading").hidden) syncStartupControls();
});
setSidebar(!compactLayout.matches);
start();
