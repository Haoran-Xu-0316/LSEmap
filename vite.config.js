import { defineConfig } from "vite";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { encodeDistrict } from "./web/src/district-data.js";
import { compressCampusSegment } from "./web/tools/campus_transport.mjs";

// Bind development and production to the same navigation layer. A new
// campus export cannot silently keep the old overview or a stale byte count.
const navigation = readFileSync(new URL("./web/src/campus-low-bandwidth.glb", import.meta.url));
const gltf = JSON.parse(navigation.subarray(20, 20 + navigation.readUInt32LE(12)));

// Radiance scanlines store adjacent channel values. Compress byte differences
// losslessly and retain the original HDR for browsers without gzip streams.
const daylight = readFileSync(new URL("./web/public/environment/daylight-1k.hdr", import.meta.url));
const daylightHash = createHash("sha256").update(daylight).digest("hex");
const daylightFile = `assets/daylight-${daylightHash.slice(0, 16)}.hdr.delta.gz`;

const district = encodeDistrict(JSON.parse(readFileSync(new URL("./web/public/environment/london-district.json", import.meta.url))));
const districtHash = createHash("sha256").update(district).digest("hex");
const districtFile = `assets/district-${districtHash.slice(0, 16)}.bin.gz`;

// Use the approved original for close-ups on metered connections. Keep one
// source of truth instead of checking a second copy into the repository.
const catalogue = JSON.parse(readFileSync(new URL("./web/public/models/catalogue.json", import.meta.url)));
const gallery = JSON.parse(readFileSync(new URL("./web/public/gallery-manifest.json", import.meta.url)));
// Enable the interactive cover only for the two verified captures.
const coversCurrent = gallery.sourceModelSha256 === gltf.scenes[0].extras.sourceModelSha256 &&
  ["portrait", "wide"].every(layout => {
    const bytes = readFileSync(new URL(`./web/src/campus-${layout}.webp`, import.meta.url));
    return createHash("sha256").update(bytes).digest("hex") === gallery.covers?.[layout];
  });
const globe = catalogue.generatedTextures.find(image => image.kind === "cartography");
const globeFile = `assets/globe-${globe.sha256.slice(0, 16)}.png`;
function globeBytes() {
  const glb = readFileSync(new URL("./web/public/models/campus.glb", import.meta.url));
  const end = 20 + glb.readUInt32LE(12);
  const model = JSON.parse(glb.subarray(20, end));
  const image = model.images.find(item => item.name === globe.name && item.mimeType === "image/png");
  const view = model.bufferViews[image.bufferView];
  const start = end + 8 + (view.byteOffset ?? 0);
  const bytes = glb.subarray(start, start + view.byteLength);
  if (bytes.length !== globe.bytes || createHash("sha256").update(bytes).digest("hex") !== globe.sha256)
    throw Error("Globe map differs from the published catalogue");
  return bytes;
}

const startupModules = new Set([
  "abort-utils.js",
  "camera-framing.js",
  "map-labels.js",
  "device-budget.js",
  "model-byte-cache.js",
  "model-loading.js",
  "startup-metadata.js",
]);

export default defineConfig({
  root: "web",
  plugins: [{
    // Three declares URLs for both generic and glTF decoders, even after
    // setDecoderPath(). Use only the two self-hosted glTF files in production.
    name: "campus-draco",
    apply: "build",
    enforce: "pre",
    transform(source, id) {
      if (!id.endsWith("/three/examples/jsm/loaders/DRACOLoader.js")) return;
      const decoderUrl = /new URL\(\s*['"]\.\.\/libs\/draco\/(?:gltf\/)?(draco_[\w.]+)['"],\s*import\.meta\.url\s*\)\.toString\(\)/g;
      return source.replace(decoderUrl, (_, file) =>
        file === "draco_decoder.js" ? "null" : JSON.stringify("/draco/" + file));
    },
  }, {
    name: "campus-environment",
    configureServer(server) {
      server.middlewares.use("/" + globeFile, (_request, response) => {
        response.setHeader("Content-Type", "image/png");
        response.end(globeBytes());
      });
    },
    generateBundle() {
      this.emitFile({type: "asset", fileName: globeFile, source: globeBytes()});
      this.emitFile({type: "asset", fileName: districtFile, source: compressCampusSegment(district)});
      const delta = Buffer.from(daylight);
      for (let i = delta.length - 1; i > 0; --i) delta[i] -= delta[i - 1];
      this.emitFile({type: "asset", fileName: daylightFile, source: compressCampusSegment(delta)});
    },
  }],
  define: {
    __PACKED_DISTRICT__: JSON.stringify({
      url: "/" + districtFile, bytes: district.length, sha256: districtHash,
    }),
    __PACKED_DAYLIGHT__: JSON.stringify({
      url: "/" + daylightFile, bytes: daylight.length, sha256: daylightHash,
    }),
    __GLOBE_MAP__: JSON.stringify({
      url: "/" + globeFile,
      integrity: "sha256-" + Buffer.from(globe.sha256, "hex").toString("base64"),
    }),
    __NAVIGATION_MODEL__: JSON.stringify({
      source: gltf.scenes[0].extras.sourceModelSha256,
      coversCurrent,
      bytes: navigation.length,
      sha256: createHash("sha256").update(navigation).digest("hex"),
    }),
  },
  build: {
    outDir: "../dist",
    emptyOutDir: true,
    rolldownOptions: {
      output: {
        manualChunks(id) {
          // Both the UI and the standalone viewer load optional chunks. Keep
          // their shared loader out of the entry that mounts the directory.
          if (id === "\0vite/preload-helper.js") return "startup";
          if (id.includes("/web/src/") && startupModules.has(id.split("/").at(-1))) return "startup";
          if (id.includes("/node_modules/three/")) return "three";
        },
      },
    },
    chunkSizeWarningLimit: 850,
  },
});
