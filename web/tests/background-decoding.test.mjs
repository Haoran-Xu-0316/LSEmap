import {test} from 'node:test';
import assert from 'node:assert/strict';
import {SurfaceRaycasts} from '../src/surface-raycasts.js';
import {loadModelInStages} from '../src/model-loading.js';

const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };
const deferred = () => {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return {promise, resolve};
};

test('download completes during navigation but decoding waits for permission', async () => {
  const gate = deferred(), bytes = new ArrayBuffer(20);
  let downloaded = false, decoded = false;
  const loaded = loadModelInStages(() => { downloaded = true; return bytes; }, buffer => {
    assert.equal(buffer, bytes); decoded = true; return {scene:'ready'};
  }, {beforeDecode:() => gate.promise});
  await flush();
  assert.equal(downloaded, true); assert.equal(decoded, false);
  gate.resolve(); assert.deepEqual(await loaded, {scene:'ready'});
});

test('waiting for navigation does not consume the download or decode timeout', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const gate = deferred(), finishDecode = deferred();
  let decodeStarted = false;
  const loaded = loadModelInStages(() => new ArrayBuffer(20), () => {
    decodeStarted = true; return finishDecode.promise;
  }, {beforeDecode:() => gate.promise, idleTimeout:45, decodeTimeout:90});
  await flush(); t.mock.timers.tick(1000); await flush();
  assert.equal(decodeStarted, false);
  gate.resolve(); await flush(); assert.equal(decodeStarted, true);
  t.mock.timers.tick(89); await flush();
  finishDecode.resolve({scene:'ready'}); assert.deepEqual(await loaded, {scene:'ready'});
});

test('a viewer disposed while waiting never starts decoding', async () => {
  const gate = deferred(), controller = new AbortController();
  let decodeCount = 0;
  const loaded = loadModelInStages(() => new ArrayBuffer(20), () => { decodeCount++; },
    {signal:controller.signal, beforeDecode:() => gate.promise});
  const rejected = assert.rejects(loaded, {name:'AbortError'});
  await flush(); controller.abort(); await rejected;
  gate.resolve(); await flush(); assert.equal(decodeCount, 0);
});

test('a mid-decode navigation pause defers the deadline and a real stall still expires', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const finish = deferred();
  let pause, cancelled = 0;
  const loaded = loadModelInStages(() => new ArrayBuffer(20), (_, setPaused) => {
    pause = setPaused;
    return finish.promise;
  }, {decodeTimeout:90, cancelDownload:() => { cancelled++; }});
  await flush();
  t.mock.timers.tick(70);
  pause(true);
  t.mock.timers.tick(1000);
  assert.equal(cancelled, 0);
  const rejection = assert.rejects(loaded, /decoding timed out/);
  pause(false);
  t.mock.timers.tick(90);
  await rejection;
  assert.equal(cancelled, 1);
  finish.resolve();
});

test('a failed scheduling gate rejects the load and cancels its transfer', async () => {
  let cancelled = 0, decoded = false;
  await assert.rejects(loadModelInStages(() => new ArrayBuffer(20), () => { decoded = true; }, {
    beforeDecode:() => { throw new Error('Scheduler stopped'); }, cancelDownload:() => { cancelled++; },
  }), /Scheduler stopped/);
  assert.equal(decoded, false); assert.equal(cancelled, 1);
});

for (const idle of [true, false]) {
  test('disposing a queued surface index cancels its ' + (idle ? 'idle callback' : 'timer') + ' once', t => {
    const index = new SurfaceRaycasts(false);
    index.disabled = false;
    const schedule = idle ? 'requestIdleCallback' : 'setTimeout';
    const cancel = idle ? 'cancelIdleCallback' : 'clearTimeout';
    const previous = new Map();
    function mock(key, value) {
      previous.set(key, Object.getOwnPropertyDescriptor(globalThis, key));
      Object.defineProperty(globalThis, key, {value, configurable: true});
    }
    t.after(() => {
      for (const [key, descriptor] of previous) {
        if (descriptor) Object.defineProperty(globalThis, key, descriptor);
        else delete globalThis[key];
      }
    });
    if (!idle) mock('requestIdleCallback', undefined);
    const removed = [];
    mock(schedule, () => 0);
    mock(cancel, function (id) {
      assert.notEqual(this, index, 'browser cancellation methods require the window receiver');
      removed.push(id);
    });
    const geometry = {addEventListener() {}, removeEventListener() {}};
    index.enqueue({geometry});
    index.dispose();
    index.dispose();
    assert.deepEqual(removed, [0]);
    assert.equal(index.waiting.size, 0);
  });
}
