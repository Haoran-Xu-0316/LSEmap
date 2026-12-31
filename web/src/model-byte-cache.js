import {campusMeshOffsets, readCampusLayout} from './segmented-campus.js';

// Keep one verified public campus model. A release change replaces the record;
// unavailable/private/full browser storage always falls back to the network.
const DATABASE = 'lsemap-model-bytes';
const STORE = 'current-model';
const SLOT = 'campus';
const COLD_OPEN_MS = 250;
const WARM_OPEN_MS = 750;
const RECORD_READ_MS = 400;
const BLOB_READ_BUDGET_MS = 1200;
const WRITE_BUDGET_MS = 800;
const BLOB_UNAVAILABLE = Symbol('blob unavailable');

// Some WebKit stores can open, yet reject Blob values on the put request.
// A quota or permission failure must not trigger a second large write.
function storageFailure(error) {
  if (error?.name === 'DataCloneError' ||
      (error?.name === 'UnknownError' && /\bBlob\b/i.test(error.message))) return BLOB_UNAVAILABLE;
  return null;
}

// A refresh can close the writer before its completion callback runs.
// A verified read restores the same hint. This only changes the open deadline.
export function rememberVerifiedCampus(sha256) {
  try { sessionStorage.setItem(DATABASE, sha256); } catch { /* Optional hint. */ }
}

function openBudget(sha256) {
  try {
    if (sessionStorage.getItem(DATABASE) === sha256) return WARM_OPEN_MS;
  } catch { /* Session storage can be disabled independently of IndexedDB. */ }
  return COLD_OPEN_MS;
}

function withStore(mode, openMs, operation, readResult = value => value) {
  return new Promise(resolve => {
    let finished = false, database, timer;
    const finish = value => {
      if (finished) return;
      finished = true; clearTimeout(timer); database?.close(); resolve(value);
    };
    function deadline(ms) {
      clearTimeout(timer);
      timer = setTimeout(() => finish(null), ms);
    }
    let request;
    try { request = indexedDB.open(DATABASE, 1); }
    catch { finish(null); return; }
    deadline(openMs);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onerror = request.onblocked = () => finish(null);
    request.onsuccess = () => {
      database = request.result;
      if (finished) { database.close(); return; }
      try {
        // Do not spend the record read budget waiting for the database to open.
        if (mode === 'readonly') deadline(RECORD_READ_MS);
        const transaction = database.transaction(STORE, mode);
        const result = operation(transaction.objectStore(STORE));
        let value = null;
        result.onsuccess = () => { value = result.result; };
        if (mode === 'readwrite') result.onerror = () => finish(storageFailure(result.error));
        transaction.oncomplete = () => {
          if (finished) return;
          database.close();
          database = undefined;
          if (mode === 'readonly' && value?.blob instanceof Blob) deadline(BLOB_READ_BUDGET_MS);
          Promise.resolve().then(() => readResult(value)).then(finish, () => finish(null));
        };
        transaction.onerror = transaction.onabort = () => finish(null);
      } catch (error) { finish(mode === 'readwrite' ? storageFailure(error) : null); }
    };
  });
}

export const campusByteCache = {
  read(sha256, options) {
    return withStore('readonly', openBudget(sha256), store => store.get(SLOT), record => {
      if (record?.sha256 !== sha256) {
        if (!options?.allowPrevious || !record) return null;
        const previous = options.mobile ? record.buffer : record.blob ?? record.buffer;
        return previous ? {previous} : null;
      }
      if (record.buffer instanceof ArrayBuffer) return record.buffer;
      if (!(record.blob instanceof Blob)) return null;
      // IndexedDB clones only the Blob handle. Read bytes outside the transaction.
      return record.blob.arrayBuffer();
    });
  },
  async write(sha256, bytes, {mobile = false} = {}) {
    if (typeof indexedDB === 'undefined') return;
    // Keep mobile records as binary data even as the campus grows. Some WebKit
    // stores reject Blob writes. Desktop uses a file handle to avoid a large clone.
    const save = record => withStore('readwrite', WRITE_BUDGET_MS, store => store.put(record, SLOT));
    let key = mobile ? BLOB_UNAVAILABLE :
      await save({sha256, blob:new Blob([bytes], {type:'model/gltf-binary'})});
    if (key === BLOB_UNAVAILABLE) key = await save({sha256, buffer:bytes});
    if (key === SLOT) rememberVerifiedCampus(sha256);
  },
};

// A previous release may use entirely different transfer boundaries. Locate
// the matching Draco mesh in the stored GLB itself, even for legacy records.
// Reading these optional ranges never holds up the new header request.
export function previousCampusSegments(previous, parts, signal) {
  const isFile = previous instanceof Blob;
  if (!isFile && !(previous instanceof ArrayBuffer)) return;
  const byteLength = isFile ? previous.size : previous.byteLength;
  const read = (start, size) => {
    signal.throwIfAborted();
    if (size > 4 * 1024 * 1024) throw new Error('Oversized cached model header');
    const bytes = previous.slice(start, start + size);
    return isFile ? bytes.arrayBuffer() : bytes;
  };
  const offsets = readCampusLayout({byteLength, read}).then(layout =>
    layout && campusMeshOffsets(layout.json, layout.binaryStart)).catch(() => null);

  async function range({firstMesh, bytes}, index) {
    const start = (await offsets)?.[firstMesh];
    if (signal.aborted || !Number.isSafeInteger(start) || start < 0 || start >= byteLength) return null;
    const size = Math.min(bytes, byteLength - start);
    // glTF aligns the final BIN block to four bytes. A prior edit can change
    // the number of trailing zeros. The new segment hash checks those too.
    if (size < bytes && (index !== parts.length - 1 || bytes - size > 3)) return null;
    const view = isFile
      ? new Uint8Array(await previous.slice(start, start + size).arrayBuffer())
      : new Uint8Array(previous, start, size);
    if (size === bytes) return view;
    const padded = new Uint8Array(bytes);
    padded.set(view);
    return padded;
  }
  return parts.map((part, index) => {
    if (!index || !Number.isSafeInteger(part.firstMesh)) return null;
    let stop, timer;
    const timeout = new Promise(resolve => {
      stop = () => resolve(null);
      timer = setTimeout(stop, RECORD_READ_MS);
      signal.addEventListener('abort', stop, {once:true});
    });
    return Promise.race([range(part, index), timeout]).catch(() => null).finally(() => {
      clearTimeout(timer);
      signal.removeEventListener('abort', stop);
    });
  });
}

export function persistCampusBytes(cache, sha256, bytes, signal, options) {
  // Use the first idle turn after verification so an immediate refresh can reuse
  // the campus. Decoding never waits for storage to finish.
  const persist = async () => {
    if (signal?.aborted) return;
    try { await cache.write(sha256, bytes, options); } catch { /* Storage is optional. */ }
  };
  if (typeof requestIdleCallback === 'function') requestIdleCallback(persist, {timeout:250});
  else setTimeout(persist, 0);
}
