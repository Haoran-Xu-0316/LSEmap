import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";

export function createCampusDecoder(workerLimit, {preload = true} = {}) {
  const decoder = new DRACOLoader()
    .setDecoderPath({
      js: "/draco/draco_wasm_wrapper.js",
      wasm: "/draco/draco_decoder.wasm",
    })
    .setWorkerLimit(workerLimit);
  if (preload) preloadCampusDecoder(decoder);
  return decoder;
}

// A packed overview needs no Draco. Overlap the libraries with the first
// detailed model, whether it is a facade, a room or the full campus.
export function preloadCampusDecoder(decoder) {
  if (decoder.decoderPending || typeof WebAssembly !== "object") return;
  decoder.preload();
  // A later GLTF decode still observes a failed decoder load.
  void decoder.decoderPending.catch(() => {});
}

export function disposeCampusDecoder(decoder) {
  if (!decoder.decoderPending || decoder.workerSourceURL) {
    decoder.dispose();
    return;
  }
  // Preloading can create the worker URL after the viewer has been abandoned.
  void decoder.decoderPending.then(() => decoder.dispose(), () => {});
}
