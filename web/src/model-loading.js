import {combineAbortSignals, throwIfAborted} from "./abort-utils.js";
import {campusByteCache, persistCampusBytes, previousCampusSegments, rememberVerifiedCampus} from "./model-byte-cache.js";
import {fetchStartupJson} from "./startup-metadata.js";

const modelIdleTimeout = 45000;
const preferredTransportIdleTimeout = 12000;

async function digest(bytes) {
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(n => n.toString(16).padStart(2, '0')).join('');
}

function validHeader(buffer, length) {
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength < 20) return false;
  const header = new DataView(buffer);
  return header.getUint32(0,true) === 0x46546c67 && header.getUint32(4,true) === 2 &&
    header.getUint32(8,true) === buffer.byteLength && (!length || buffer.byteLength === length);
}

/** A progressing download has no fixed deadline. Decoding has its own budget. */
export function loadModelInStages(download, decode, {
  signal,
  onProgress,
  cancelDownload = () => {},
  beforeDecode,
  discardModel = () => {},
  idleTimeout = modelIdleTimeout,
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
      // A segmented decoder can yield repeatedly to navigation. Only enforce
      // the stall deadline while the decoder is allowed to make progress.
      const setDecodePaused = paused => {
        if (settled) return;
        if (paused) clearTimeout(timer);
        else arm(decodeTimeout, "Model decoding timed out");
      };
      setDecodePaused(false);
      const model = await decode(bytes, setDecodePaused);
      if (settled) { discardModel(model); return; }
      settled = true;
      cleanup();
      resolve(model);
    }).catch(fail);
  });
}

/** A stalled representation must release its request before a fallback starts. */
function modelTransport(signal, idleTimeout) {
  const controller = new AbortController();
  const cancellation = combineAbortSignals([signal, controller.signal]);
  let timer;
  const received = () => {
    clearTimeout(timer);
    timer = setTimeout(() => controller.abort(new Error('Model transport stalled')), idleTimeout);
  };
  received();
  return {
    signal: cancellation.signal,
    received,
    dispose() {
      clearTimeout(timer);
      cancellation.dispose();
    },
  };
}

const validHash = value => /^[a-f0-9]{64}$/.test(value || '');
const brotliRoute = /^\/models\/campus\.glb\?br=(?:(?:mobile-)?[0-3]|mobile)&v=[a-f0-9]{64}(?:&h=[a-f0-9]{64})?$/;
// A stable segment remains reusable across releases. The caller validates the
// manifest's native revision, every decoded segment and the final GLB.
const brotliSegmentUrl = (selection, hash) => `/models/campus.glb?br=${selection}&h=${hash}`;
// HTTP previews can return the whole desktop GLB for a Worker-only query.
const supportsWorkerBrotli = () => globalThis.location?.protocol !== 'http:';

function requireBrotliResponse(response) {
  // A static-only local preview can treat the query as the full raw GLB.
  // Reject that response at the headers, before consuming the wrong body.
  if (response.headers.get('X-LSE-Model-Transport') === 'brotli' &&
      response.headers.get('Content-Encoding')?.toLowerCase() === 'br') return;
  void response.body?.cancel().catch(() => {});
  throw new Error('HTTP Brotli transport unavailable');
}

/** All current facades, default interiors and rooms benefit from gzip.
 * Skip tiny payloads. The release verifier measures and round-trips each pack. */
export function compressedDetailUrl(asset) {
  if (!asset || !/^\/models\/details\/[a-z0-9-]+-[a-f0-9]{12}\.glb$/.test(asset.url) ||
      !Number.isSafeInteger(asset.bytes) || asset.bytes < 16 * 1024 || !validHash(asset.sha256))
    return undefined;
  return asset.url + '.gz';
}

function validMobileTransport(descriptor, source) {
  if (!descriptor || descriptor.sourceModelSha256 !== source ||
      !/^\/models\/details\/campus-mobile-[a-f0-9]{12}\.glb$/.test(descriptor.url) ||
      !validHash(descriptor.sha256) || descriptor.decodedBytes > 96 * 1024 * 1024) return false;
  if (descriptor.parts !== undefined) return validCampusManifest(descriptor, true);
  const gzip = descriptor.transport;
  const brotli = descriptor.brotli;
  return (!gzip || (gzip.encoding === 'gzip' && gzip.url === descriptor.url + '.gz')) &&
    (!brotli || (brotli.encoding === 'br' && brotli.path === descriptor.url + '.br' &&
      validHash(brotli.sha256) && Number.isSafeInteger(brotli.bytes) && brotli.bytes > 0));
}

/** Start one verified overview transfer before the WebGL module is ready. */
export function startCampusDownload({mobile, sourceModelSha256, signal, onProgress, startupTransport, priority = "high"}) {
  const controller = new AbortController();
  const cancellation = combineAbortSignals([signal, controller.signal]);
  const cancel = () => controller.abort();
  let publishSegments;
  const segments = new Promise(resolve => { publishSegments = resolve; });
  const promise = loadModelInStages(async progress => {
    const signal = cancellation.signal;
    if (!mobile) {
      const url = sourceModelSha256
        ? `/models/campus.glb?v=${encodeURIComponent(sourceModelSha256)}` : '/models/campus.glb';
      const bytes = await downloadCampusModel(url, {
        signal, priority, onProgress:progress, expectedSourceModel:sourceModelSha256, onSegments:publishSegments,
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
    if (descriptor.parts) {
      const bytes = await downloadCampusModel(descriptor.url, {
        signal, priority, onProgress:progress, onSegments:publishSegments, mobile:true,
        expectedSourceModel:source, embeddedManifest:descriptor,
      });
      return {url:descriptor.url, bytes};
    }
    const transports = [
      supportsWorkerBrotli() && descriptor.brotli && `/models/campus.glb?br=mobile&v=${source}&h=${descriptor.brotli.sha256}`,
      descriptor.transport && typeof DecompressionStream === 'function' && descriptor.transport.url,
      descriptor.url,
    ].filter(Boolean);
    const [url,...fallbackUrls] = transports;
    const bytes = await downloadVerifiedModel(url, {
      signal, onProgress:progress, priority, expectedSha256:descriptor.sha256,
      expectedBytes:descriptor.bytes, fallbackUrls, mobile:true, byteCache:campusByteCache,
    });
    return {url, bytes};
  }, result => result, {signal:cancellation.signal, onProgress, idleTimeout:Infinity, cancelDownload:cancel}).finally(cancellation.dispose);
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
  signal, onProgress, expectedSha256, expectedBytes, fallbackUrl, fallbackUrls = fallbackUrl ? [fallbackUrl] : [],
  preferred,
  fetchModel = fetch, priority = "auto",
  fallbackIdleTimeout = preferredTransportIdleTimeout,
  mobile = /^\/models\/details\/campus-mobile-[a-f0-9]{12}\.glb(?:\.gz)?$/.test(url),
  byteCache = mobile ? campusByteCache : null,
} = {}) {
  const cacheHash = /^[a-f0-9]{64}$/i.test(expectedSha256 || '') ? expectedSha256.toLowerCase() : null;
  throwIfAborted(signal);
  if (byteCache && cacheHash) {
    let cached;
    try { cached = await byteCache.read(cacheHash); } catch { /* Storage is optional. */ }
    throwIfAborted(signal);
    if (validHeader(cached, expectedBytes) && await digest(cached) === cacheHash) {
      throwIfAborted(signal);
      if (byteCache === campusByteCache) rememberVerifiedCampus(cacheHash);
      onProgress?.({loaded:cached.byteLength,total:cached.byteLength,lengthComputable:true});
      return cached;
    }
  }
  const integrityError = () => Object.assign(new Error('Model download failed integrity validation'),{name:'ModelIntegrityError'});
  // A preferred representation has its own byte count and digest. Always
  // keep the independent original available if transfer or unpacking fails.
  const attempts = preferred ? [preferred.url, url, ...fallbackUrls] : [url,...(fallbackUrls.length ? fallbackUrls : [url])];
  for (const [attempt,requestUrl] of attempts.entries()) {
    const pack = attempt === 0 ? preferred : null;
    const length = pack?.bytes ?? expectedBytes;
    // A direct GLB also has one retry with a fresh request. A silent socket
    // should not cost the full final-attempt timeout before that retry.
    const canSwitch = attempt + 1 < attempts.length;
    const transfer = modelTransport(signal, canSwitch ? fallbackIdleTimeout : modelIdleTimeout);
    const requestSignal = transfer.signal;
    try {
      throwIfAborted(requestSignal);
      const response = await fetchModel(requestUrl, {signal:requestSignal, cache: attempt ? 'reload' : 'default', priority});
      throwIfAborted(requestSignal);
      if (!response.ok) {
        const error = new Error(`Model request failed: HTTP${response.status}`);
        error.retryable = response.status === 408 || response.status === 429 || response.status >= 500 || fallbackUrls.length > 0;
        throw error;
      }
      if (brotliRoute.test(requestUrl)) requireBrotliResponse(response);
      // The catalogue length is the decoded GLB size, even for HTTP gzip.
      const knownLength = Number.isSafeInteger(length) && length > 0 && length < 128*1024*1024;
      let bytes = knownLength ? new Uint8Array(length) : null;
      const chunks = bytes ? null : [];
      let loaded = 0;
      const total = length || Number(response.headers.get('Content-Length')) || 0;
      const append = value => {
        throwIfAborted(requestSignal);
        if (bytes) {
          if (loaded + value.byteLength > bytes.byteLength) throw integrityError();
          bytes.set(value,loaded);
        } else chunks.push(value);
        loaded += value.byteLength;
        if (value.byteLength) transfer.received();
        onProgress?.({loaded,total,lengthComputable:total>0});
      };
      const body = requestUrl.endsWith('.glb.gz') ? await decodedModelStream(response, requestSignal) : response.body;
      const reader = body?.getReader();
      if (reader) {
        try {
          for (;;) {
            const {done,value} = await reader.read();
            if (done) break;
            append(value);
          }
        } catch (error) {await reader.cancel(error).catch(()=>{});throw error;}
        finally {reader.releaseLock();}
      } else append(new Uint8Array(await response.arrayBuffer()));
      throwIfAborted(requestSignal);
      if (!bytes) {
        bytes = new Uint8Array(loaded);
        let offset = 0;
        for (const chunk of chunks) {bytes.set(chunk,offset);offset+=chunk.byteLength;}
      }
      const etag=response.headers.get('ETag')?.replace(/^W\//,'').replaceAll('"','');
      const expected=pack?.sha256 || expectedSha256 || (/^[a-f0-9]{64}$/i.test(etag||'')?etag:null);
      if (loaded !== bytes.byteLength || !validHeader(bytes.buffer, length) || (expected && await digest(bytes)!==expected.toLowerCase()))
        throw integrityError();
      throwIfAborted(requestSignal);
      if (pack) return pack.restore(bytes.buffer);
      if (byteCache && cacheHash) persistCampusBytes(byteCache, cacheHash, bytes.buffer, signal, {mobile});
      return bytes.buffer;
    } catch (error) {
      throwIfAborted(signal);
      // External cancellation has already propagated above. A cancelled
      // per-request signal here is an idle timeout, including WebKit AbortError.
      const retryable = requestSignal.aborted || error.retryable ||
        error.name === 'TypeError' || error.name === 'ModelIntegrityError';
      if (!canSwitch || (!pack && !fallbackUrls.length && !retryable)) throw error;
    } finally {
      transfer.dispose();
    }
  }
}

function validCampusManifest(manifest, mobile) {
  const segmentPath = mobile ? /^\/models\/campus-mobile-\d+-[a-f0-9]{12}\.bin$/ :
    /^\/models\/campus-\d+-[a-f0-9]{12}\.bin$/;
  const validCompression = (transport,encoding,suffix) => !transport || (
    transport.encoding === encoding && typeof transport.path === 'string' &&
    transport.path.endsWith(suffix) && segmentPath.test(transport.path.slice(0,-suffix.length)) &&
    Number.isSafeInteger(transport.bytes) && transport.bytes > 0 &&
    transport.bytes < 25 * 1024 * 1024 && validHash(transport.sha256)
  );
  return manifest && Number.isSafeInteger(manifest.bytes) && manifest.bytes >= 20 &&
    validHash(manifest.sha256) && Array.isArray(manifest.parts) &&
    manifest.parts.length > 0 && manifest.parts.length <= 4 && manifest.parts.every(part =>
      part && segmentPath.test(part.path) &&
      Number.isSafeInteger(part.bytes) && part.bytes > 0 && part.bytes < 25 * 1024 * 1024 &&
      validHash(part.sha256) &&
      validCompression(part.compressed,'gzip','.gz') &&
      validCompression(part.brotli,'br','.br')) &&
    manifest.parts.reduce((sum,part) => sum+part.bytes,0) === manifest.bytes;
}

// GLTFLoader's binary parser otherwise copies the entire BIN chunk before
// slicing the individual buffer views. Share the verified GLB on cache hits
// too. Each decoder still receives its own transferable range, never the cache.
function campusViews(url, buffer, signal, segments) {
  return {
    url, byteLength:buffer.byteLength,
    async read(begin, length, beforeCopy) {
      const end = begin + length;
      if (!Number.isSafeInteger(begin) || !Number.isSafeInteger(length) ||
          begin < 0 || length < 0 || end > buffer.byteLength)
        throw new RangeError('Campus buffer view exceeds GLB bounds');
      if (segments) {
        const relevant = segments.filter(part => part.begin < end && part.end > begin);
        await Promise.all(relevant.map(part => part.done));
      }
      if (beforeCopy) await beforeCopy();
      throwIfAborted(signal);
      return buffer.slice(begin, end);
    },
  };
}

async function readCampusRecord(manifest, byteCache, signal, mobile, allowPrevious) {
  throwIfAborted(signal);
  let record;
  try { record = await byteCache?.read(manifest.sha256, {mobile, allowPrevious}); }
  catch { /* Unavailable storage is a cache miss. */ }
  throwIfAborted(signal);
  if (allowPrevious && record?.previous) return {previous:record.previous};
  if (!validHeader(record, manifest.bytes) || await digest(record) !== manifest.sha256) return {};
  throwIfAborted(signal);
  if (byteCache === campusByteCache) rememberVerifiedCampus(manifest.sha256);
  return {bytes:record};
}

// A constrained connection can still use a full scene already on disk.
// A miss must never fetch a descriptor, a replacement part or the raw GLB.
export async function cachedCampusTransfer({mobile, sourceModelSha256, startupTransport, signal, byteCache = campusByteCache}) {
  const manifest = mobile ? startupTransport?.mobile : startupTransport?.desktop;
  if (!sourceModelSha256 || manifest?.sourceModelSha256 !== sourceModelSha256 || !manifest.parts) return null;
  if (mobile ? !validMobileTransport(manifest, sourceModelSha256) : !validCampusManifest(manifest, false)) return null;
  const {bytes} = await readCampusRecord(manifest, byteCache, signal, mobile, false);
  if (!bytes) return null;
  const url = mobile ? manifest.url : '/models/campus.glb?v=' + encodeURIComponent(sourceModelSha256);
  return {
    promise:Promise.resolve({url, bytes}),
    segments:Promise.resolve(campusViews(url, bytes, signal)),
  };
}

/** Download lossless compressed campus segments concurrently into the final GLB. */
export async function downloadCampusModel(url, options = {}) {
  const {signal, onProgress, onSegments, fetchModel = fetch, priority = "high", mobile = false,
    supportsCompression = typeof DecompressionStream === 'function',
    supportsBrotli = supportsWorkerBrotli(),
    byteCache = campusByteCache, expectedSourceModel, embeddedManifest,
    fallbackIdleTimeout = preferredTransportIdleTimeout} = options;
  const query = url.includes('?') ? url.slice(url.indexOf('?')) : '';
  throwIfAborted(signal);
  const embeddedMatches = expectedSourceModel &&
    embeddedManifest?.sourceModelSha256 === expectedSourceModel && validCampusManifest(embeddedManifest,mobile);
  const descriptorPath = mobile ? '/models/mobile-campus.json' : '/models/campus-parts.json';
  const manifest = embeddedMatches ? embeddedManifest : await fetchStartupJson(descriptorPath + query, {
    signal,
    allowMissing: true,
    fetchResource: (path, request) => fetchModel(path, {...request, priority}),
    // During a rollout a fallback descriptor can briefly lag behind HTML.
    // Retry just the small index before scheduling any binary transfers.
    validate(index) {
      if (expectedSourceModel && index?.sourceModelSha256 !== expectedSourceModel)
        throw Error('Campus segment revision differs');
    },
  });
  // Development serves the original GLB without the release-only segment index.
  if (manifest === undefined) return downloadVerifiedModel(url, options);
  if (!validCampusManifest(manifest,mobile))
    throw new Error('Invalid campus segment index');

  // The fresh index selects the cache by content hash, never by a mutable URL.
  const allowPrevious = manifest.parts.some(part => Number.isSafeInteger(part.firstMesh));
  let cached = await readCampusRecord(manifest, byteCache, signal, mobile, allowPrevious);
  if (cached.bytes) {
    onProgress?.({loaded:manifest.bytes, total:manifest.bytes, lengthComputable:true});
    onSegments?.(campusViews(url, cached.bytes, signal));
    return cached.bytes;
  }
  const controller = new AbortController();
  const previous = allowPrevious && cached?.previous
    ? previousCampusSegments(cached.previous, manifest.parts, controller.signal) : null;
  cached = null;
  const bytes = new Uint8Array(manifest.bytes);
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

  async function readSegment(part, index, begin, transport) {
    const idleTimeout = transport === part ? modelIdleTimeout : fallbackIdleTimeout;
    const attempt = modelTransport(controller.signal, idleTimeout);
    const requestSignal = attempt.signal;
    received[index] = 0;
    let reader;
    try {
      throwIfAborted(requestSignal);
      const result = await fetchModel(transport.path, {signal:requestSignal, priority});
      throwIfAborted(requestSignal);
      if (!result.ok) throw new Error(`Campus segment request failed: HTTP${result.status}`);
      if (transport.encoding === 'br') requireBrotliResponse(result);
      let stream = result.body;
      if (!stream) stream = new Blob([await result.arrayBuffer()]).stream();
      // Decode manually only when HTTP has left the gzip envelope in place.
      const decodedByFetch = /\bgzip\b/i.test(result.headers.get('Content-Encoding') || '');
      if (transport.encoding === 'gzip' && !decodedByFetch)
        stream = stream.pipeThrough(new DecompressionStream('gzip'));
      reader = stream.getReader();
      for (;;) {
        const {done,value} = await reader.read();
        if (done) break;
        throwIfAborted(requestSignal);
        if (received[index]+value.byteLength > part.bytes)
          throw new Error('Campus segment length mismatch');
        bytes.set(value,begin+received[index]);
        received[index] += value.byteLength;
        if (value.byteLength) attempt.received();
        reportProgress();
      }
      throwIfAborted(requestSignal);
      if (received[index] !== part.bytes ||
          await digest(bytes.subarray(begin,begin+part.bytes)) !== part.sha256)
        throw new Error('Campus segment integrity mismatch');
      throwIfAborted(requestSignal);
    } catch (error) {
      if (reader) void reader.cancel(error).catch(()=>{});
      throw error;
    } finally {
      reader?.releaseLock();
      attempt.dispose();
    }
  }

  try {
    const segments = manifest.parts.map((part,index) => {
      const begin = offset;
      offset += part.bytes;
      const done = (async () => {
        if (previous?.[index]) {
          const range = await previous[index];
          previous[index] = null;
          throwIfAborted(controller.signal);
          if (range && range.byteLength === part.bytes && await digest(range) === part.sha256) {
            throwIfAborted(controller.signal);
            bytes.set(range, begin);
            received[index] = part.bytes;
            reportProgress();
            return;
          }
        }
        const variants = [
          supportsBrotli && part.brotli && validHash(manifest.sourceModelSha256) &&
            {path:brotliSegmentUrl(mobile ? `mobile-${index}` : index,part.brotli.sha256),encoding:'br'},
          supportsCompression && part.compressed,
        ].filter(Boolean);
        for (const transport of variants) {
          try { return await readSegment(part,index,begin,transport); }
          catch (error) {
            // Every fallback serves the same decoded and unmodified segment.
            throwIfAborted(controller.signal);
            received[index] = 0;
          }
        }
        return readSegment(part,index,begin,part);
      })();
      return {begin, end:offset, done};
    });
    const allSegments = Promise.all(segments.map(segment => segment.done));
    onSegments?.(campusViews(url, bytes.buffer, controller.signal, segments));
    await allSegments;
    throwIfAborted(signal);
    const header = new DataView(bytes.buffer);
    if (header.getUint32(0,true) !== 0x46546c67 || header.getUint32(4,true) !== 2 ||
        header.getUint32(8,true) !== bytes.length || await digest(bytes) !== manifest.sha256)
      throw new Error('Campus model integrity mismatch');
    if (byteCache) persistCampusBytes(byteCache, manifest.sha256, bytes.buffer, signal, {mobile});
    return bytes.buffer;
  } catch (error) { controller.abort(error); throw error; }
  finally { signal?.removeEventListener('abort',abort); }
}
