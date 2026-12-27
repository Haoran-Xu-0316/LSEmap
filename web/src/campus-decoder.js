import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";

export function createCampusDecoder(workerLimit, {preload = true} = {}) {
  const decoder = new DRACOLoader()
    .setDecoderPath({
      js: "/draco/draco_wasm_wrapper.js",
      wasm: "/draco/draco_decoder.wasm",
    })
    .setWorkerLimit(workerLimit);
  if (!preload) return decoder;
  decoder.preload();
  // A later GLTF decode still observes a failed decoder load.
  void decoder.decoderPending.catch(() => {});
  return decoder;
}

export function disposeCampusDecoder(decoder) {
  if (!decoder.decoderPending || decoder.workerSourceURL) {
    decoder.dispose();
    return;
  }
  // Preloading can create the worker URL after the viewer has been abandoned.
  void decoder.decoderPending.then(() => decoder.dispose(), () => {});
}
