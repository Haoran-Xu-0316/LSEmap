import {combineAbortSignals, throwIfAborted} from './abort-utils.js';

/** Read the optional, inert descriptors included in the production HTML. */
export function readStartupTransport(document) {
  const text = document.getElementById('campus-transport')?.textContent;
  if (!text) return null;
  try { return JSON.parse(text); }
  catch { return null; }
}

/** Bound headers and JSON-body loading without requiring newer iOS abort APIs. */
export async function fetchStartupJson(url, {
  signal, timeout = 8000, attempts = 2, fetchResource = fetch, allowMissing = false, validate, priority = 'auto', preloaded = false,
} = {}) {
  for (let attempt = 0; attempt < attempts; attempt++) {
    throwIfAborted(signal);
    const deadline = new AbortController();
    const cancellation = combineAbortSignals([signal, deadline.signal]);
    const timer = setTimeout(() => deadline.abort(new Error('Startup request timed out')), timeout);
    try {
      // The same-origin catalogue preload uses no-cors with credentials.
      // WebKit refetches it if the consumer overrides cache policy. The
      // server already revalidates /runtime/* on every new page load.
      const request = {signal: cancellation.signal, priority};
      if (attempt) request.cache = 'reload';
      else if (preloaded) Object.assign(request, {mode: 'no-cors', credentials: 'include'});
      else request.cache = 'no-cache';
      const response = await fetchResource(url, request);
      throwIfAborted(cancellation.signal);
      if (allowMissing && (response.status === 404 ||
          (response.ok && response.headers.get('Content-Type')?.includes('text/html')))) {
        return undefined;
      }
      if (!response.ok) {
        const error = new Error(`Startup request failed: HTTP${response.status}`);
        error.retryable = response.status === 408 || response.status === 429 || response.status >= 500;
        throw error;
      }
      const result = await response.json();
      throwIfAborted(cancellation.signal);
      validate?.(result, attempt);
      return result;
    } catch (error) {
      throwIfAborted(signal);
      if (attempt + 1 === attempts || error.retryable === false) throw error;
    } finally {
      clearTimeout(timer);
      cancellation.dispose();
    }
  }
}

async function loadCatalogue(signal, earlyRevision) {
  const options = {signal, priority:'high'};
  if (import.meta.env?.PROD) {
    // WebKit may carry a previous page's preload across navigation. On a
    // mismatch, bypass that preload once before choosing the model. A fresh
    // catalogue still takes priority if the HTML itself is an older release.
    const data = await fetchStartupJson('/runtime/models/catalogue.json', {
      ...options, allowMissing:true, preloaded:true,
      validate(record, attempt) {
        if (attempt === 0 && earlyRevision && record?.sourceModelSha256 !== earlyRevision)
          throw Error('Revalidate the preloaded campus catalogue');
      },
    });
    if (data) return data;
  }
  return fetchStartupJson('/models/catalogue.json', options);
}

/** On retry, keep verified metadata but restart any unfinished gallery request. */
export function loadStartupMetadata({
  signal, needCatalogue = true, needGallery = true, galleryAfter, earlyRevision, earlyAssets, earlyRenderer, currentRevision,
} = {}) {
  const catalogue = needCatalogue ? loadCatalogue(signal, earlyRevision) : null;
  // A direct link can reach a new catalogue and an old gallery at different
  // edges. Only bind poses to the active model. Keep the catalogue and map
  // independent of this optional request, including during a rollout.
  const requestGallery = async () => {
    const options = {signal, timeout:12000, attempts:1, priority:'low'};
    const path = '/gallery-manifest.json';
    const data = await fetchStartupJson(path, options);
    const revision = (await catalogue)?.sourceModelSha256 || currentRevision || earlyRevision;
    const expected = {sourceModelSha256: revision};
    if (revision === earlyRevision) {
      expected.modelAssetsSha256 = earlyAssets;
      expected.rendererSha256 = earlyRenderer;
    }
    const mismatch = entry => Object.entries(expected)
      .find(([field, value]) => value && entry?.[field] !== value);
    const stale = mismatch(data);
    if (!stale) return data;

    // Key the single recovery request by the field that changed.
    const [, key] = stale;
    const fresh = await fetchStartupJson(path + '?v=' + key.slice(0, 12), options);
    if (mismatch(fresh)) throw Error('Gallery has not reached this edge');
    return fresh;
  };
  // One optional retry per startup, consumed only by a landmark or gallery action.
  let retryable = false;
  const initial = () => galleryAfter ? galleryAfter.then(requestGallery) : requestGallery();
  const gallery = needGallery ? initial().catch(error => {
    retryable = error?.retryable !== false && !(error instanceof SyntaxError);
    return null;
  }) : null;
  function retryGallery() {
    if (!retryable || signal?.aborted) return null;
    retryable = false;
    return requestGallery().catch(() => null);
  }
  return {catalogue, gallery, retryGallery};
}
