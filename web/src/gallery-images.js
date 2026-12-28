import { campusLandmarks, detailFor } from "./content.js";

export const previewWidths = { card: 512, strip: 216 };

export function galleryPreviewPath(name, variant) {
  return `/images/previews/${name}-${variant}.webp`;
}

export function galleryCoverIndex(code, images) {
  const exterior = `${code.toLowerCase()}-exterior`;
  return Math.max(0, images.findIndex(([name]) => name === exterior));
}

// A still can be viewed even if its 3D target is unavailable or invalid.
export function galleryCaptureFor(building, record) {
  if (!building?.bounds || !record) return null;
  const { position, target, fov } = record.view ?? {};
  const point = value => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
  if (!point(position) || !point(target) || position.every((v, i) => v === target[i]) ||
      !Number.isFinite(fov) || fov <= 0 || fov >= 120) return null;

  const { mode, code, spaceId, sectionId, detail } = record;
  if (mode === "campus") {
    return code === "CAMPUS" && detail === null && spaceId == null && sectionId == null ? record : null;
  }
  // The two towers share one doorway. Its single photo is filed under PAN.
  const sharedEntrance = mode === "exterior" && record.name === "pan-faw-entrance" &&
    code === "PAN" && building.code === "FAW";
  if (code !== building.code && !sharedEntrance) return null;
  if (mode === "exterior") {
    return detail === "exterior-" + code && spaceId == null && sectionId == null ? record : null;
  }
  if (mode !== "interior" || !building.interior) return null;
  const room = spaceId == null ? building : building.interiorSpaces?.find(item => item.id === spaceId);
  if (!room?.interiorBounds || detail !== "interior-" + code + (spaceId == null ? "" : ":" + spaceId)) return null;
  if (sectionId != null) {
    const section = room.interiorSections?.find(item => item.id === sectionId);
    if (!section || spaceId != null || !Number.isFinite(section.minHeight) ||
        !Number.isFinite(section.maxHeight) || section.minHeight >= section.maxHeight) return null;
  }
  return record;
}

// Start with the named landmarks, then include the street cameras in each
// building's gallery. The public overview itself is already on the toolbar.
export function streetDirectory(buildings, records) {
  const views = new Map();
  function add(building, image, name, aliases = []) {
    if (views.has(image)) return;
    const capture = galleryCaptureFor(building, records.get(image));
    if (capture?.mode !== "campus") return;
    views.set(image, {name, aliases, image, host:building.code, capture});
  }
  for (const {image, host, name, aliases} of campusLandmarks)
    add(buildings.find(building => building.code === host), image, name, aliases);
  for (const building of buildings)
    for (const [image, name] of detailFor(building).images) add(building, image, name);
  return [...views.values()];
}

// Camera coordinates round-trip through the renderer. Compare the actual
// framing so that a second view of the same doorway keeps its own pose.
export function isEntranceView(building, capture) {
  const entrance = building?.detailView;
  const view = capture?.view;
  if (!entrance || !view || capture.mode !== "exterior" ||
      Boolean(capture.context) !== Boolean(entrance.context)) return false;
  const near = (a, b) => Math.abs(a - b) < 0.0001;
  return near(view.fov, entrance.fov) &&
    entrance.position.every((v, i) => near(v, view.position?.[i])) &&
    entrance.target.every((v, i) => near(v, view.target?.[i]));
}

// Only direct view changes need a card. A camera opened from the gallery
// can reuse the full image the visitor just viewed.
export function galleryCards(building, details) {
  const code = building.code.toLowerCase();
  const cover = galleryCoverIndex(building.code, details.images);
  const entrance = building.closeupImage ?? details.entranceImage ?? `${code}-entrance`;
  const interior = details.primaryInteriorImage ?? `${code}-interior`;
  const names = new Set([details.images[cover]?.[0]]);
  if (building.detailView) names.add(entrance);
  if (details.streetView) names.add(details.streetView.name);
  if (building.interior) names.add(interior);
  for (const room of building.interiorSpaces ?? []) names.add(room.gallery);
  return {cover, entrance, interior, names};
}

/** Every displayed still and the smaller versions the building panel can use. */
export function galleryImagesForRelease(buildings) {
  const images = new Map([["campus", new Set()]]);
  for (const building of buildings) {
    const details = detailFor(building);
    const {names} = galleryCards(building, details);
    for (const [name] of details.images) {
      if (!images.has(name)) images.set(name, new Set());
      const variants = images.get(name);
      if (names.has(name)) variants.add("card");
      if (details.images.length > 1) variants.add("strip");
    }
  }
  return images;
}
