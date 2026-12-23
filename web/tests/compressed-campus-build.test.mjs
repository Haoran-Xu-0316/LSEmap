import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gunzipSync} from 'node:zlib';
import {compressCampusSegment, mobileSegmentSize} from '../tools/campus_transport.mjs';
test('release gzip keeps exact model bytes and has a reproducible platform-neutral header',()=>{
 const original=Buffer.from(Array.from({length:4096},(_,index)=>index%251));
 const first=compressCampusSegment(original),second=compressCampusSegment(original);
 assert.deepEqual([...first.subarray(0,10)],[31,139,8,0,0,0,0,0,0,255]);
 assert.deepEqual(first,second);assert.deepEqual(gunzipSync(first),original);
 for(const platform of [3,19]){const platformHeader=Buffer.from(first);platformHeader[9]=platform;
  assert.deepEqual(gunzipSync(platformHeader),original);
  platformHeader[9]=255;assert.deepEqual(platformHeader,first);
 }
});

test('mobile packing absorbs short tails and bounds every retry', () => {
  const mib = 1024 * 1024;
  for (const [bytes, expected] of [
    [20, 1], [9*mib, 1], [9*mib+1, 2], [16.5*mib+1, 2],
    [17*mib, 2], [17*mib+1, 3], [25*mib-1, 3],
  ]) {
    const size = mobileSegmentSize(bytes);
    assert.equal(Math.ceil(bytes / size), expected);
    assert(size <= 9*mib);
    const tail = bytes - (expected-1)*size;
    assert(tail > 0 && size - tail < expected);
  }
  for (const invalid of [0, -1, 1.5, NaN]) assert.throws(() => mobileSegmentSize(invalid), RangeError);
});
