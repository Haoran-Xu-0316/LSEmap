import { defineConfig } from "vite";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";

// Bind development and production to the same navigation layer. A new
// campus export cannot silently keep the old overview or a stale byte count.
const navigation = readFileSync(new URL("./web/src/campus-low-bandwidth.glb", import.meta.url));
const gltf = JSON.parse(navigation.subarray(20, 20 + navigation.readUInt32LE(12)));

// Use the approved original for close-ups on metered connections. Keep one
// source of truth instead of checking a second copy into the repository.
const catalogue = JSON.parse(readFileSync(new URL("./web/public/models/catalogue.json", import.meta.url)));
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
  "device-budget.js",
  "model-byte-cache.js",
  "model-loading.js",
  "startup-metadata.js",
]);

export default defineConfig({
  root: "web",
  plugins: [{
    name: "campus-globe",
    configureServer(server) {
      server.middlewares.use("/" + globeFile, (_request, response) => {
        response.setHeader("Content-Type", "image/png");
        response.end(globeBytes());
      });
    },
    generateBundle() {
      this.emitFile({type: "asset", fileName: globeFile, source: globeBytes()});
    },
  }],
  define: {
    __GLOBE_MAP__: JSON.stringify({
      url: "/" + globeFile,
      integrity: "sha256-" + Buffer.from(globe.sha256, "hex").toString("base64"),
    }),
    __NAVIGATION_MODEL__: JSON.stringify({
      source: gltf.scenes[0].extras.sourceModelSha256,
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
          if (id.includes("/web/src/") && startupModules.has(id.split("/").at(-1))) return "startup";
          if (id.includes("/node_modules/three/")) return "three";
        },
      },
    },
    chunkSizeWarningLimit: 850,
  },
});
