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
  signal, timeout = 8000, attempts = 2, fetchResource = fetch, allowMissing = false, validate,
} = {}) {
  for (let attempt = 0; attempt < attempts; attempt++) {
    throwIfAborted(signal);
    const deadline = new AbortController();
    const cancellation = combineAbortSignals([signal, deadline.signal]);
    const timer = setTimeout(() => deadline.abort(new Error('Startup request timed out')), timeout);
    try {
      const response = await fetchResource(url, {
        signal: cancellation.signal, cache: attempt ? 'reload' : 'no-cache',
      });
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
      validate?.(result);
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

/** On retry, keep verified metadata but restart any unfinished gallery request. */
export function loadStartupMetadata({signal, needCatalogue = true, needGallery = true} = {}) {
  const catalogue = needCatalogue ? fetchStartupJson('/models/catalogue.json', {signal}) : null;
  const requestGallery = () => fetchStartupJson('/gallery-manifest.json', {
    signal, timeout: 12000, attempts: 1,
  });
  // One optional retry per startup, consumed only by a landmark or gallery action.
  let retryable = false;
  const gallery = needGallery ? requestGallery().catch(error => {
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
