// Offsets are hints only. No bytes enter the parser until their current
// segment digest has passed, even if both exports use the same mesh order.
export function campusMeshOffsets(json, binaryStart) {
  return json.meshes.map(mesh => {
    let first = Infinity;
    for (const primitive of mesh.primitives) {
      const index = primitive.extensions?.KHR_draco_mesh_compression?.bufferView;
      if (index != null) first = Math.min(first, json.bufferViews[index].byteOffset ?? 0);
    }
    return binaryStart + first;
  });
}

export async function readCampusLayout(segments, waitForCamera) {
  const header = new DataView(await segments.read(0, 20));
  if (header.getUint32(0, true) !== 0x46546c67 || header.getUint32(4, true) !== 2 ||
      header.getUint32(8, true) !== segments.byteLength || header.getUint32(16, true) !== 0x4e4f534a)
    return null;
  const jsonLength = header.getUint32(12, true);
  const binaryStart = 28 + jsonLength;
  if (!jsonLength || jsonLength % 4 || binaryStart > segments.byteLength) return null;
  const prefix = await segments.read(20, jsonLength + 8);
  const binaryHeader = new DataView(prefix, jsonLength);
  const binaryLength = binaryHeader.getUint32(0, true);
  if (binaryHeader.getUint32(4, true) !== 0x004e4942 ||
      binaryStart + binaryLength !== segments.byteLength)
    return null;

  if (waitForCamera && await waitForCamera() === false) return null;
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(prefix, 0, jsonLength)));
  // Keep the normal GLB path for layouts beyond the single embedded buffer
  // emitted by the campus exporter.
  if (json.buffers?.length !== 1 || json.buffers[0].uri !== undefined ||
      !Number.isSafeInteger(json.buffers[0].byteLength) || json.buffers[0].byteLength < 0 ||
      json.buffers[0].byteLength > binaryLength || !Array.isArray(json.bufferViews) ||
      json.bufferViews.some(view => {
        const offset = view.byteOffset ?? 0;
        return view.buffer !== 0 || !Number.isSafeInteger(offset) || offset < 0 ||
          !Number.isSafeInteger(view.byteLength) || view.byteLength < 0 ||
          offset + view.byteLength > json.buffers[0].byteLength;
      }))
    return null;

  return {json, binaryStart};
}

/** Parse the embedded glTF with binary views supplied by verified transport segments. */
export async function parseSegmentedCampus(segments, loader, waitForCamera, signal) {
  const layout = await readCampusLayout(segments, waitForCamera);
  if (!layout) return null;
  const {json, binaryStart} = layout;
  // A verified Draco view takes a slot immediately before its transferable
  // copy. Release it on decode completion. Images never consume a slot.
  const source = loader.dracoLoader;
  const background = waitForCamera && source;
  const draco = new Set();
  const pending = [];
  const active = new Set();
  let available = source?.workerLimit || 1;
  let failure;

  function stop(error) {
    if (failure) return;
    failure = error;
    for (const reject of active) reject(error);
    for (const job of pending) job.reject(error);
    pending.length = 0;
  }
  const abort = () => stop(signal?.reason ?? new DOMException("Viewer closed", "AbortError"));
  async function reserve() {
    if (failure) throw failure;
    if (available) available--;
    else await new Promise((resolve, reject) => pending.push({resolve, reject}));
    if (await waitForCamera() === false) abort();
    if (failure) throw failure;
  }

  if (background) {
    for (const mesh of json.meshes ?? []) for (const primitive of mesh.primitives) {
      const encoded = primitive.extensions?.KHR_draco_mesh_compression;
      if (encoded) draco.add(encoded.bufferView);
    }
    if (signal?.aborted) abort();
    else signal?.addEventListener("abort", abort, {once: true});
    // Foreground loaders keep the original decoder, with no background queue.
    loader.setDRACOLoader({
      preload: () => source.preload(),
      async decodeDracoFile(bytes, resolve, ids, types, color, reject) {
        if (failure) return reject(failure);
        active.add(reject);
        try { await source.decodeDracoFile(bytes, resolve, ids, types, color, stop); }
        catch (error) { stop(error); }
        finally {
          active.delete(reject);
          if (pending.length) pending.shift().resolve();
          else available++;
        }
      },
    });
  }

  loader.register(() => ({
    name:'LSE_segmented_campus',
    async loadBufferView(index) {
      const view = json.bufferViews[index];
      const start = binaryStart + (view.byteOffset ?? 0);
      if (draco.has(index)) return segments.read(start, view.byteLength, reserve);
      const bytes = await segments.read(start, view.byteLength);
      if (waitForCamera && await waitForCamera() === false)
        throw new DOMException("Viewer closed", "AbortError");
      return bytes;
    },
  }));
  try {
    return await loader.parseAsync(json, segments.url.slice(0, segments.url.lastIndexOf('/') + 1));
  } catch (error) {
    stop(error);
    throw error;
  } finally {
    if (background) {
      signal?.removeEventListener("abort", abort);
      loader.setDRACOLoader(source);
    }
  }
}
