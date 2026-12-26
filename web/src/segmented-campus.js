/** Parse the embedded glTF with binary views supplied by verified transport segments. */
export async function parseSegmentedCampus(segments, loader, waitForCamera) {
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

  loader.register(() => ({
    name:'LSE_segmented_campus',
    async loadBufferView(index) {
      const view = json.bufferViews[index];
      const bytes = await segments.read(binaryStart + (view.byteOffset ?? 0), view.byteLength);
      if (waitForCamera && await waitForCamera() === false)
        throw new DOMException("Viewer closed", "AbortError");
      return bytes;
    },
  }));
  return loader.parseAsync(json, segments.url.slice(0, segments.url.lastIndexOf('/') + 1));
}
