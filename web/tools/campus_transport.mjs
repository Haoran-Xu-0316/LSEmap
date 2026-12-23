import {brotliCompress, constants, gzipSync} from 'node:zlib';
import {promisify} from 'node:util';

const compressBrotli = promisify(brotliCompress);

/** Balance an 8 MiB target across requests, absorbing at most 1 MiB of tail.
 * A small mesh addition near the split boundary should not cost a new request.
 * The largest segment is 9 MiB, well below the 25 MiB asset limit.
 */
export function mobileSegmentSize(bytes) {
  if (!Number.isSafeInteger(bytes) || bytes <= 0) throw new RangeError('Invalid mobile asset length');
  const mib = 1024 * 1024;
  const count = Math.max(1, Math.ceil((bytes - mib) / (8 * mib)));
  return Math.ceil(bytes / count);
}

/** Lossless gzip with a platform-neutral header for reproducible release hashes. */
export function compressCampusSegment(bytes) {
  const compressed = gzipSync(bytes, {level:6});
  // Gzip's OS byte does not affect decoding or the payload checksum. Node emits
  // 19 on macOS and 3 on Linux. The portable value 255 means unspecified.
  compressed[9] = 255;
  return compressed;
}

export function compressCampusBrotli(bytes) {
  return compressBrotli(bytes, {params: {[constants.BROTLI_PARAM_QUALITY]: 11}});
}
