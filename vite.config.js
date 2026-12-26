import { defineConfig } from "vite";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";

// Bind development and production to the same navigation layer. A new
// campus export cannot silently keep the old overview or a stale byte count.
const navigation = readFileSync(new URL("./web/src/campus-low-bandwidth.glb", import.meta.url));
const gltf = JSON.parse(navigation.subarray(20, 20 + navigation.readUInt32LE(12)));

const startupModules = new Set([
  "abort-utils.js",
  "device-budget.js",
  "model-byte-cache.js",
  "model-loading.js",
  "startup-metadata.js",
]);

export default defineConfig({
  root: "web",
  define: {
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
