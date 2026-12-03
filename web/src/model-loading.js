import {combineAbortSignals, throwIfAborted} from "./abort-utils.js";
import {campusByteCache, persistCampusBytes} from "./model-byte-cache.js";
import {fetchStartupJson} from "./startup-metadata.js";

/** A progressing download has no fixed deadline. Decoding has its own budget. */
export function loadModelInStages(download, decode, {
  signal,
  onProgress,
  cancelDownload = () => {},
  beforeDecode,
  discardModel = () => {},
  idleTimeout = 45000,
  decodeTimeout = 90000,
} = {}) {
  return new Promise((resolve, reject) => {
    let timer;
    let settled = false;
    let loaded = 0;
    let phase = "download";
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
    };
    const fail = (error) => {
      if (settled) return;
      settled = true;
      cleanup();
      cancelDownload();
      reject(error);
    };
    const abort = () => {
      try { throwIfAborted(signal); } catch (error) { fail(error); }
    };
    const arm = (milliseconds, message) => {
      clearTimeout(timer);
      if (Number.isFinite(milliseconds))
        timer = setTimeout(() => fail(new Error(message)), milliseconds);
    };
    if (signal?.aborted) { abort(); return; }
    signal?.addEventListener("abort", abort, { once: true });
    arm(idleTimeout, "Model download stalled");
    const progress = (event) => {
      if (settled || phase !== "download") return;
      if (event.loaded > loaded) {
        loaded = event.loaded;
        arm(idleTimeout, "Model download stalled");
      }
      onProgress?.(event);
    };
    Promise.resolve().then(() => settled ? undefined : download(progress)).then(async (bytes) => {
      if (settled) return;
      // Downloading may finish during a gesture. Give navigation priority before
      // GLTF parsing starts; waiting is neither a stalled transfer nor decoding.
      clearTimeout(timer);
      phase = "waiting";
      if (beforeDecode) await beforeDecode();
      if (settled) return;
      phase = "decode";
      arm(decodeTimeout, "Model decoding timed out");
      const model = await decode(bytes);
      if (settled) { discardModel(model); return; }
      settled = true;
      cleanup();
      resolve(model);
    }).catch(fail);
  });
}

const validHash = value => /^[a-f0-9]{64}$/.test(value || '');

/** Package larger, content-addressed detail models as lossless gzip. */
export function compressedDetailUrl(asset) {
  if (!asset || !/^\/models\/details\/[a-z0-9-]+-[a-f0-9]{12}\.glb$/.test(asset.url) ||
      !Number.isSafeInteger(asset.bytes) || asset.bytes < 1024 * 1024 || !validHash(asset.sha256))
    return undefined;
  return asset.url + '.gz';
}

function validMobileTransport(descriptor, source) {
  if (!descriptor || descriptor.sourceModelSha256 !== source ||
      !/^\/models\/details\/campus-mobile-[a-f0-9]{12}\.glb$/.test(descriptor.url) ||
      !validHash(descriptor.sha256) || descriptor.decodedBytes > 96 * 1024 * 1024) return false;
  return !descriptor.transport || (descriptor.transport.encoding === 'gzip' &&
    descriptor.transport.url === descriptor.url + '.gz');
}

/** Start one verified overview transfer before the WebGL module is ready. */
export function startCampusDownload({mobile, sourceModelSha256, signal, onProgress, startupTransport}) {
  const controller = new AbortController();
  const cancellation = combineAbortSignals([signal, controller.signal]);
  const cancel = () => controller.abort();
  let publishSegments;
  const segments = mobile ? null : new Promise(resolve => { publishSegments = resolve; });
  const promise = loadModelInStages(async progress => {
    const signal = cancellation.signal;
    if (!mobile) {
      const url = sourceModelSha256
        ? `/models/campus.glb?v=${encodeURIComponent(sourceModelSha256)}` : '/models/campus.glb';
      const bytes = await downloadCampusModel(url, {
        signal, onProgress:progress, expectedSourceModel:sourceModelSha256, onSegments:publishSegments,
        embeddedManifest:startupTransport?.desktop,
      });
      return {url, bytes};
    }
    const source = sourceModelSha256 ?? (await fetchStartupJson('/models/catalogue.json', {signal})).sourceModelSha256;
    const packaged = startupTransport?.mobile;
    const descriptor = validMobileTransport(packaged, source) ? packaged : await fetchStartupJson(
      `/models/mobile-campus.json?v=${encodeURIComponent(source)}`, {
        signal,
        validate(metadata) {
          if (!validMobileTransport(metadata, source)) throw Error('Invalid mobile overview descriptor');
        },
      });
    const compressed = descriptor.transport && typeof DecompressionStream === 'function';
    const url = compressed ? descriptor.transport.url : descriptor.url;
    const bytes = await downloadVerifiedModel(url, {
      signal, onProgress:progress, priority:'high', expectedSha256:descriptor.sha256,
      expectedBytes:descriptor.bytes, fallbackUrl:compressed ? descriptor.url : undefined,
    });
    return {url, bytes};
  }, result => result, {signal:cancellation.signal, onProgress, cancelDownload:cancel}).finally(cancellation.dispose);
  // A renderer import or catalogue transition may finish after the transfer.
  const finish = () => publishSegments?.(null);
  promise.then(finish, finish);
  return {promise, cancel, segments};
}

async function decodedModelStream(response, signal) {
  const body = response.body ?? new Blob([await response.arrayBuffer()]).stream();
  const [probe, payload] = body.tee();
  const reader = probe.getReader();
  const signature = new Uint8Array(4);
  let offset = 0;
  try {
    while (offset < signature.length) {
      const {done, value} = await reader.read();
      throwIfAborted(signal);
      if (done) break;
      const prefix = value.subarray(0, signature.length - offset);
      signature.set(prefix, offset);
      offset += prefix.length;
    }
    // Fetch may already have removed an HTTP content encoding. Check the body
    // because a transport may also arrive as gzip inside a gzip HTTP envelope.
    if (offset === signature.length && new DataView(signature.buffer).getUint32(0, true) === 0x46546c67)
      return payload;
    return payload.pipeThrough(new DecompressionStream('gzip'));
  } catch (error) {
    void payload.cancel(error).catch(() => {});
    throw error;
  } finally {
    // A tee branch's cancellation can wait for the payload to finish reading.
    void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

/** Validate complete GLB bytes before decoding and retain one verified mobile overview. */
export async function downloadVerifiedModel(url, {
  signal, onProgress, expectedSha256, expectedBytes, fallbackUrl,
  fetchModel = fetch, priority = "auto",
  byteCache = /^\/models\/details\/campus-mobile-[a-f0-9]{12}\.glb(?:\.gz)?$/.test(url) ? campusByteCache : null,
} = {}) {
  const digest = async bytes => [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))]
    .map(n => n.toString(16).padStart(2, '0')).join('');
  const validHeader = buffer => {
    if (!(buffer instanceof ArrayBuffer) || buffer.byteLength < 20) return false;
    const header = new DataView(buffer);
    return header.getUint32(0,true) === 0x46546c67 && header.getUint32(4,true) === 2 &&
      header.getUint32(8,true) === buffer.byteLength && (!expectedBytes || buffer.byteLength === expectedBytes);
  };
  const knownLength = Number.isSafeInteger(expectedBytes) && expectedBytes > 0 && expectedBytes < 128*1024*1024;
  const cacheHash = /^[a-f0-9]{64}$/i.test(expectedSha256 || '') ? expectedSha256.toLowerCase() : null;
  throwIfAborted(signal);
  if (byteCache && cacheHash) {
    let cached;
    try { cached = await byteCache.read(cacheHash); } catch { /* Storage is optional. */ }
    throwIfAborted(signal);
    if (validHeader(cached) && await digest(cached) === cacheHash) {
      throwIfAborted(signal);
      onProgress?.({loaded:cached.byteLength,total:cached.byteLength,lengthComputable:true});
      return cached;
    }
  }
  const integrityError = () => Object.assign(new Error('Model download failed integrity validation'),{name:'ModelIntegrityError'});
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      throwIfAborted(signal);
      const requestUrl = attempt && fallbackUrl ? fallbackUrl : url;
      const response = await fetchModel(requestUrl, {signal, cache: attempt ? 'reload' : 'default', priority});
      if (!response.ok) {
        const error = new Error(`Model request failed: HTTP${response.status}`);
        error.retryable = response.status === 408 || response.status === 429 || response.status >= 500 || !!fallbackUrl;
        throw error;
      }
      // The catalogue length is the decoded GLB size, even for HTTP gzip.
      let bytes = knownLength ? new Uint8Array(expectedBytes) : null;
      const chunks = bytes ? null : [];
      let loaded = 0;
      const total = expectedBytes || Number(response.headers.get('Content-Length')) || 0;
      const append = value => {
        if (bytes) {
          if (loaded + value.byteLength > bytes.byteLength) throw integrityError();
          bytes.set(value,loaded);
        } else chunks.push(value);
        loaded += value.byteLength;
        onProgress?.({loaded,total,lengthComputable:total>0});
      };
      const body = requestUrl.endsWith('.glb.gz') ? await decodedModelStream(response, signal) : response.body;
      const reader = body?.getReader();
      if (reader) {
        try {
          for (;;) {const {done,value}=await reader.read();if(done)break;throwIfAborted(signal);append(value);}
        } catch (error) {await reader.cancel(error).catch(()=>{});throw error;}
        finally {reader.releaseLock();}
      } else append(new Uint8Array(await response.arrayBuffer()));
      throwIfAborted(signal);
      if (!bytes) {
        bytes = new Uint8Array(loaded);
        let offset = 0;
        for (const chunk of chunks) {bytes.set(chunk,offset);offset+=chunk.byteLength;}
      }
      const etag=response.headers.get('ETag')?.replace(/^W\//,'').replaceAll('"','');
      const expected=expectedSha256 || (/^[a-f0-9]{64}$/i.test(etag||'')?etag:null);
      if (loaded !== bytes.byteLength || !validHeader(bytes.buffer) || (expected && await digest(bytes)!==expected.toLowerCase()))
        throw integrityError();
      throwIfAborted(signal);
      if (byteCache && cacheHash) persistCampusBytes(byteCache,cacheHash,bytes.buffer,signal);
      return bytes.buffer;
    } catch (error) {
      throwIfAborted(signal);
      if (attempt || (!fallbackUrl && !error.retryable &&
          !['TypeError','ModelIntegrityError'].includes(error.name))) throw error;
    }
  }
}

function validCampusManifest(manifest) {
  const validCompression = part => !part.compressed || (
    part.compressed.encoding === 'gzip' &&
    /^\/models\/campus-\d+-[a-f0-9]{12}\.bin\.gz$/.test(part.compressed.path) &&
    Number.isSafeInteger(part.compressed.bytes) && part.compressed.bytes > 0 &&
    part.compressed.bytes < 25 * 1024 * 1024 && validHash(part.compressed.sha256)
  );
  return manifest && Number.isSafeInteger(manifest.bytes) && manifest.bytes >= 20 &&
    validHash(manifest.sha256) && Array.isArray(manifest.parts) &&
    manifest.parts.length > 0 && manifest.parts.length <= 4 && manifest.parts.every(part =>
      part && /^\/models\/campus-\d+-[a-f0-9]{12}\.bin$/.test(part.path) &&
      Number.isSafeInteger(part.bytes) && part.bytes > 0 && part.bytes < 25 * 1024 * 1024 &&
      validHash(part.sha256) && validCompression(part)) &&
    manifest.parts.reduce((sum,part) => sum+part.bytes,0) === manifest.bytes;
}

/** Download lossless compressed campus segments concurrently into the final GLB. */
export async function downloadCampusModel(url, options = {}) {
  const {signal, onProgress, onSegments, fetchModel = fetch, priority = "high",
    supportsCompression = typeof DecompressionStream === 'function',
    byteCache = campusByteCache, expectedSourceModel, embeddedManifest} = options;
  const query = url.includes('?') ? url.slice(url.indexOf('?')) : '';
  throwIfAborted(signal);
  const embeddedMatches = expectedSourceModel &&
    embeddedManifest?.sourceModelSha256 === expectedSourceModel && validCampusManifest(embeddedManifest);
  const manifest = embeddedMatches ? embeddedManifest : await fetchStartupJson('/models/campus-parts.json' + query, {
    signal,
    allowMissing: true,
    fetchResource: (path, request) => fetchModel(path, {...request, priority}),
  });
  // Development serves the original GLB without the release-only segment index.
  if (manifest === undefined) return downloadVerifiedModel(url, options);
  if (expectedSourceModel && manifest?.sourceModelSha256 !== expectedSourceModel)
    throw Error('Campus segment revision differs');
  if (!validCampusManifest(manifest))
    throw new Error('Invalid campus segment index');

  const digest = async data => [...new Uint8Array(await crypto.subtle.digest('SHA-256', data))]
    .map(value => value.toString(16).padStart(2, '0')).join('');
  const validHeader = buffer => {
    if (!(buffer instanceof ArrayBuffer) || buffer.byteLength !== manifest.bytes) return false;
    const header = new DataView(buffer);
    return header.getUint32(0, true) === 0x46546c67 && header.getUint32(4, true) === 2 &&
      header.getUint32(8, true) === manifest.bytes;
  };
  // The fresh index selects the cache by content hash, never by a mutable URL.
  let cached;
  try { cached = await byteCache?.read(manifest.sha256); } catch { /* Network fallback. */ }
  throwIfAborted(signal);
  if (validHeader(cached) && await digest(cached) === manifest.sha256) {
    throwIfAborted(signal);
    onProgress?.({loaded:manifest.bytes, total:manifest.bytes, lengthComputable:true});
    return cached;
  }
  const bytes = new Uint8Array(manifest.bytes);
  const controller = new AbortController();
  const abort = () => {
    try { throwIfAborted(signal); } catch (error) { controller.abort(error); }
  };
  throwIfAborted(signal);
  signal?.addEventListener('abort',abort,{once:true});
  const received = manifest.parts.map(() => 0);
  let offset = 0;
  const reportProgress = () => onProgress?.({
    loaded:received.reduce((sum,size)=>sum+size,0), total:manifest.bytes, lengthComputable:true,
  });

  async function readSegment(part, index, begin, compressed) {
    throwIfAborted(controller.signal);
    const result = await fetchModel(compressed ? part.compressed.path : part.path,
      {signal:controller.signal, priority});
    if (!result.ok) throw new Error(`Campus segment request failed: HTTP${result.status}`);
    let stream = result.body;
    if (!stream) stream = new Blob([await result.arrayBuffer()]).stream();
    // Some static hosts advertise HTTP gzip. Fetch already decodes that body;
    // decode manually only when the host serves the compressed file as raw bytes.
    const decodedByFetch = /\bgzip\b/i.test(result.headers.get('Content-Encoding') || '');
    if (compressed && !decodedByFetch)
      stream = stream.pipeThrough(new DecompressionStream('gzip'));
    const reader = stream.getReader();
    received[index] = 0;
    try {
      for (;;) {
        const {done,value} = await reader.read();
        if (done) break;
        throwIfAborted(controller.signal);
        if (received[index]+value.byteLength > part.bytes)
          throw new Error('Campus segment length mismatch');
        bytes.set(value,begin+received[index]);
        received[index] += value.byteLength;
        reportProgress();
      }
      if (received[index] !== part.bytes ||
          await digest(bytes.subarray(begin,begin+part.bytes)) !== part.sha256)
        throw new Error('Campus segment integrity mismatch');
    } catch (error) {
      await reader.cancel(error).catch(()=>{});
      throw error;
    } finally { reader.releaseLock(); }
  }

  try {
    const segments = manifest.parts.map((part,index) => {
      const begin = offset;
      offset += part.bytes;
      const done = (async () => {
        if (!supportsCompression || !part.compressed)
          return readSegment(part,index,begin,false);
        try { await readSegment(part,index,begin,true); }
        catch (error) {
          // A failed compressed transport can retry the identical raw segment.
          // Cancellation still stops the complete load, including sibling streams.
          throwIfAborted(controller.signal);
          received[index] = 0;
          await readSegment(part,index,begin,false);
        }
      })();
      return {begin, end:offset, done};
    });
    const allSegments = Promise.all(segments.map(segment => segment.done));
    onSegments?.({
      url, byteLength:bytes.length,
      async read(begin, length) {
        const end = begin + length;
        if (!Number.isSafeInteger(begin) || !Number.isSafeInteger(length) ||
            begin < 0 || length < 0 || end > bytes.length)
          throw new RangeError('Campus buffer view exceeds GLB bounds');
        const relevant = segments.filter(segment => segment.begin < end && segment.end > begin);
        await Promise.all(relevant.map(segment => segment.done));
        throwIfAborted(controller.signal);
        return bytes.buffer.slice(begin, end);
      },
    });
    await allSegments;
    throwIfAborted(signal);
    const header = new DataView(bytes.buffer);
    if (header.getUint32(0,true) !== 0x46546c67 || header.getUint32(4,true) !== 2 ||
        header.getUint32(8,true) !== bytes.length || await digest(bytes) !== manifest.sha256)
      throw new Error('Campus model integrity mismatch');
    if (byteCache) persistCampusBytes(byteCache, manifest.sha256, bytes.buffer, signal);
    return bytes.buffer;
  } catch (error) { controller.abort(error); throw error; }
  finally { signal?.removeEventListener('abort',abort); }
}
