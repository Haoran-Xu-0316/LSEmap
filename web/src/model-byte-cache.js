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

// A successful write in this tab only changes the open deadline. The loader
// still checks the complete GLB and its digest before using any stored bytes.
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
        transaction.oncomplete = () => {
          if (finished) return;
          database.close();
          database = undefined;
          if (mode === 'readonly' && value?.blob instanceof Blob) deadline(BLOB_READ_BUDGET_MS);
          Promise.resolve().then(() => readResult(value)).then(finish, () => finish(null));
        };
        transaction.onerror = transaction.onabort = () => finish(null);
      } catch { finish(null); }
    };
  });
}

export const campusByteCache = {
  read(sha256) {
    return withStore('readonly', openBudget(sha256), store => store.get(SLOT), record => {
      if (record?.sha256 !== sha256) return null;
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
    const record = mobile
      ? {sha256, buffer: bytes}
      : {sha256, blob: new Blob([bytes], {type: 'model/gltf-binary'})};
    const key = await withStore('readwrite', WRITE_BUDGET_MS, store => store.put(record, SLOT));
    if (key === SLOT) {
      try { sessionStorage.setItem(DATABASE, sha256); } catch { /* Optional hint. */ }
    }
  },
};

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
