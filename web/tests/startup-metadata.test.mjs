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

test('a camera-only release retries stale poses once using its renderer key', async t => {
  const earlyRevision = 'a'.repeat(64), earlyRenderer = 'b'.repeat(64);
  const config = {earlyRevision, earlyRenderer, needCatalogue:false};
  const stale = {sourceModelSha256:earlyRevision, rendererSha256:'c'.repeat(64)};
  const current = {...stale, rendererSha256:earlyRenderer};
  const path = '/gallery-manifest.json';
  const requests = [];
  const responses = [stale, current, stale, stale, current];
  t.mock.method(globalThis, 'fetch', async url => {
    requests.push(url);
    return Response.json(responses.shift());
  });
  assert.deepEqual(await loadStartupMetadata(config).gallery, current);
  const late = loadStartupMetadata(config);
  assert.equal(await late.gallery, null);
  assert.deepEqual(await late.retryGallery(), current);
  assert.equal(late.retryGallery(), null);
  const retry = path + '?v=' + earlyRenderer.slice(0,12);
  assert.deepEqual(requests, [path, retry, path, retry, path]);
});

test('a stale HTML identity yields to the catalogue without accepting old poses', async t => {
  const earlyRevision = 'a'.repeat(64);
  const stale = {sourceModelSha256:earlyRevision, modelAssetsSha256:'b'.repeat(64), rendererSha256:'c'.repeat(64)};
  const current = {sourceModelSha256:'d'.repeat(64), modelAssetsSha256:'e'.repeat(64), rendererSha256:'f'.repeat(64)};
  const requests = [];
  t.mock.method(globalThis, 'fetch', async url => {
    requests.push(url);
    if (url.endsWith('catalogue.json')) return Response.json(current);
    return Response.json(url.includes('?v=') ? current : stale);
  });
  const startup = loadStartupMetadata({
    earlyRevision, earlyAssets:stale.modelAssetsSha256, earlyRenderer:stale.rendererSha256,
  });
  assert.deepEqual(await startup.gallery, current);
  assert.equal(startup.retryGallery(), null);
  assert.deepEqual(requests, [
    '/models/catalogue.json', '/gallery-manifest.json',
    '/gallery-manifest.json?v=' + current.sourceModelSha256.slice(0,12),
  ]);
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
