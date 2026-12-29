import {brotliCompress, constants, gzipSync} from 'node:zlib';
import {promisify} from 'node:util';
import {campusMeshOffsets} from '../src/segmented-campus.js';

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

/**
 * Cut at mesh boundaries so editing one entrance doesn't move every later
 * segment. Give the first request less data to let Draco start sooner.
 * Only the transport changes. Concatenation must reproduce the source GLB.
 */
export function campusSegments(bytes, mobile = false) {
  const mib = 1024 * 1024;
  const limit = (mobile ? 9 : 18) * mib;
  const target = mobile ? mobileSegmentSize(bytes.length) : 16 * mib;
  const count = Math.ceil(bytes.length / target);
  if (count === 1) return [{bytes}];
  if (count < 1 || count > 4) throw new RangeError('Campus exceeds the segment budget');

  const jsonEnd = 20 + bytes.readUInt32LE(12);
  const cuts = campusMeshOffsets(JSON.parse(bytes.subarray(20, jsonEnd)), jsonEnd + 8);
  const slice = (start, end) => {
    const firstMesh = cuts.indexOf(start);
    return {bytes: bytes.subarray(start, end), ...(firstMesh < 0 ? {} : {firstMesh})};
  };

  const parts = [];
  let start = 0;
  for (let left = count; left > 1; left--) {
    const even = Math.ceil((bytes.length - start) / left);
    const goal = start + (left === count ? Math.ceil(even * 0.8) : even);
    const min = Math.max(start + Math.ceil(even * 0.65), bytes.length - (left - 1) * limit);
    const max = start + Math.min(limit, Math.floor(even * 1.15));
    const candidates = cuts.filter(end => end >= min && end <= max);
    // Large single meshes may span the budget. The loader can join their
    // verified ranges, so fall back to an even cut without adding a request.
    const end = candidates.sort((a, b) => Math.abs(a - goal) - Math.abs(b - goal))[0] ?? start + even;
    parts.push(slice(start, end));
    start = end;
  }
  parts.push(slice(start));
  return parts;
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
