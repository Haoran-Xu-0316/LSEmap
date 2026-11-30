import { defineConfig } from "vite";

const startupModules = new Set([
  "abort-utils.js",
  "device-budget.js",
  "model-byte-cache.js",
  "model-loading.js",
  "startup-metadata.js",
]);

export default defineConfig({
  root: "web",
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
