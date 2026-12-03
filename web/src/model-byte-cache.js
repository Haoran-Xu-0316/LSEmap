// Keep one verified public campus model. A release change replaces the record;
// unavailable/private/full browser storage always falls back to the network.
const DATABASE = 'lsemap-model-bytes';
const STORE = 'current-model';
const SLOT = 'campus';
const LOOKUP_BUDGET_MS = 250;
const WRITE_BUDGET_MS = 800;

async function withStore(mode, operation, readResult = value => value) {
  if (typeof indexedDB === 'undefined') return null;
  return new Promise(resolve => {
    let finished = false, database;
    const finish = value => {
      if (finished) return;
      finished = true; clearTimeout(timer); database?.close(); resolve(value);
    };
    const timer = setTimeout(() => finish(null),
      mode === 'readonly' ? LOOKUP_BUDGET_MS : WRITE_BUDGET_MS);
    let request;
    try { request = indexedDB.open(DATABASE, 1); }
    catch { finish(null); return; }
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onerror = request.onblocked = () => finish(null);
    request.onsuccess = () => {
      database = request.result;
      if (finished) { database.close(); return; }
      try {
        const transaction = database.transaction(STORE, mode);
        const result = operation(transaction.objectStore(STORE));
        let value = null;
        result.onsuccess = () => { value = result.result ?? true; };
        transaction.oncomplete = () => {
          if (finished) return;
          database.close();
          database = undefined;
          // Keep the lookup deadline active across file-backed reads as well
          // as the IndexedDB transaction. Storage is only a startup shortcut.
          Promise.resolve().then(() => readResult(value)).then(finish, () => finish(null));
        };
        transaction.onerror = transaction.onabort = () => finish(null);
      } catch { finish(null); }
    };
  });
}

export const campusByteCache = {
  read(sha256) {
    return withStore('readonly', store => store.get(SLOT), record => {
      if (record?.sha256 !== sha256) return null;
      if (record.buffer instanceof ArrayBuffer) return record.buffer;
      if (!(record.blob instanceof Blob)) return null;
      // IndexedDB clones only the Blob handle. Read bytes outside the transaction.
      return record.blob.arrayBuffer();
    });
  },
  async write(sha256, bytes) {
    // Small overviews use binary records on WebKit, which can reject Blob writes.
    // Keep large desktop models file-backed to avoid a50MB structured clone.
    const record = bytes.byteLength <= 16*1024*1024
      ? {sha256,buffer:bytes}
      : {sha256,blob:new Blob([bytes], {type:'model/gltf-binary'})};
    await withStore('readwrite', store => store.put(record, SLOT));
  },
};

export function persistCampusBytes(cache, sha256, bytes, signal) {
  // Deferred storage serialization never blocks the download promise.
  const persist = () => {
    if (!signal?.aborted) Promise.resolve(cache.write(sha256, bytes)).catch(() => {});
  };
  setTimeout(() => {
    if (signal?.aborted) return;
    if (typeof requestIdleCallback === 'function') requestIdleCallback(persist, {timeout:1500});
    else persist();
  }, 2500);
}
