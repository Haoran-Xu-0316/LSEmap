import test from 'node:test';
import assert from 'node:assert/strict';
import {fetchStartupJson, loadStartupMetadata} from '../src/startup-metadata.js';

test('reuse a same-origin preload once but bypass it on retry', async () => {
  const requests = [];
  const result = await fetchStartupJson('/runtime/models/catalogue.json', {
    preloaded: true,
    priority: 'high',
    fetchResource: async (_, {signal, ...options}) => {
      assert.equal(signal.aborted, false);
      requests.push(options);
      if (requests.length === 1) return new Response(null, {status: 503});
      return Response.json({buildings: []});
    },
  });
  assert.deepEqual(requests, [
    {mode: 'no-cors', credentials: 'include', priority: 'high'},
    {cache: 'reload', priority: 'high'},
  ]);
  assert.deepEqual(result, {buildings: []});
});

test('the catalogue is usable before a slow gallery response', async t => {
  t.mock.timers.enable({apis: ['setTimeout']});
  const wait = Promise.withResolvers();
  const fetches = t.mock.method(globalThis, 'fetch', async url =>
    url.endsWith('catalogue.json') ? Response.json({buildings: []}) : wait.promise);
  const {catalogue, gallery, retryGallery} = loadStartupMetadata();
  assert.deepEqual(await catalogue, {buildings: []});
  t.mock.timers.tick(5000);
  assert.equal(retryGallery(), null);
  wait.resolve(Response.json({images: []}));
  assert.deepEqual(await gallery, {images: []});
  assert.equal(retryGallery(), null);
  assert.equal(fetches.mock.callCount(), 2);
});

test('a timed out gallery permits exactly one later request, even on repeated input', async t => {
  t.mock.timers.enable({apis: ['setTimeout']});
  const fetches = t.mock.method(globalThis, 'fetch', async (_, {signal}) => {
    if (fetches.mock.callCount()) return Response.json({images: []});
    return new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)));
  });
  const {gallery, retryGallery} = loadStartupMetadata({needCatalogue: false});
  t.mock.timers.tick(12000);
  assert.equal(await gallery, null);
  assert.equal(fetches.mock.callCount(), 1);
  const recovery = retryGallery();
  assert.equal(retryGallery(), null);
  assert.deepEqual(await recovery, {images: []});
  assert.equal(retryGallery(), null);
  assert.equal(fetches.mock.callCount(), 2);
});

test('only transient failures can retry, and never after page cancellation', async t => {
  for (const [failure, requests] of [
    [() => { throw new TypeError('offline'); }, 2],
    [() => new Response(null, {status: 503}), 2],
    [() => new Response(null, {status: 404}), 1],
    [() => new Response('{'), 1],
  ]) {
    const fetches = t.mock.method(globalThis, 'fetch', failure);
    const {gallery, retryGallery} = loadStartupMetadata({needCatalogue: false});
    assert.equal(await gallery, null);
    assert.equal(await retryGallery(), null);
    assert.equal(retryGallery(), null);
    assert.equal(fetches.mock.callCount(), requests);
    fetches.mock.restore();
  }
  const page = new AbortController();
  const fetches = t.mock.method(globalThis, 'fetch', () => new Response(null, {status: 503}));
  const {gallery, retryGallery} = loadStartupMetadata({needCatalogue: false, signal: page.signal});
  await gallery;
  page.abort();
  assert.equal(retryGallery(), null);
  assert.equal(fetches.mock.callCount(), 1);
});
