import { detailFor } from "./content.js";

export const previewWidths = { card: 512, strip: 216 };

export function galleryPreviewPath(name, variant) {
  return `/images/previews/${name}-${variant}.webp`;
}

export function galleryCoverIndex(code, images) {
  const exterior = `${code.toLowerCase()}-exterior`;
  return Math.max(0, images.findIndex(([name]) => name === exterior));
}

/** Every displayed still and the smaller versions the building panel can use. */
export function galleryImagesForRelease(buildings) {
  const images = new Map([["campus", new Set()]]);
  for (const building of buildings) {
    const gallery = detailFor(building).images;
    const cover = galleryCoverIndex(building.code, gallery);
    for (const [index, [name]] of gallery.entries()) {
      if (!images.has(name)) images.set(name, new Set());
      const variants = images.get(name);
      if (index === cover) variants.add("card");
      if (gallery.length > 1) variants.add("strip");
    }
  }
  return images;
}
