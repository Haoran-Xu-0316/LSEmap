/** Refresh long-lived tabs when their application or model edition changes. */
export function startReleaseSync() {
  const script = document.querySelector('script[type="module"][src]');
  if (!script) return;
  const current = new URL(script.src, location.href).pathname;
  // Vite development modules are live-reloaded by Vite itself.
  if (!current.startsWith('/assets/')) return;
  let stopped = false;
  let pending = false;
  let lastCheck = 0;
  async function check() {
    if (stopped || pending || document.visibilityState !== 'visible' || Date.now() - lastCheck < 5000) return;
    pending = true;
    lastCheck = Date.now();
    try {
      const response = await fetch('/runtime/release.json', { cache: 'no-cache', priority: 'low' });
      if (!response.ok) return;
      const release = await response.json();
      const next = release.entryScript;
      const model = document.documentElement.dataset.modelRevision;
      const nextModel = release.sourceModelSha256;
      const modelChanged = model && /^[a-f0-9]{64}$/.test(nextModel || '') && model !== nextModel;
      const assetRevision = document.documentElement.dataset.modelAssetRevision;
      const nextAssets = release.modelAssetsSha256;
      const assetsChanged = assetRevision && /^[a-f0-9]{64}$/.test(nextAssets || '') && assetRevision !== nextAssets;
      if (stopped || typeof next !== 'string' || !/^\/assets\/[\w.-]+\.js$/.test(next) || (next === current && !modelChanged && !assetsChanged)) return;
      const identity = `${next}:${nextModel || ''}:${nextAssets || ''}`;
      // A transient CDN mismatch must not trap the visitor in a reload loop.
      const key = 'lsemap-release-reload';
      const previous = JSON.parse(sessionStorage.getItem(key) || 'null');
      if (previous?.entry === identity && Date.now() - previous.at < 60000) return;
      sessionStorage.setItem(key, JSON.stringify({ entry: identity, at: Date.now() }));
      location.reload(); // Keep the current building hash and URL.
    } catch {
      // Offline and temporarily unavailable manifests leave exploration intact.
    } finally {
      pending = false;
    }
  }
  const timer = setInterval(check, 60000);
  window.addEventListener('focus', check);
  window.addEventListener('pageshow', check);
  document.addEventListener('visibilitychange', check);
  window.addEventListener('pagehide', event => {
    if (event.persisted) return;
    stopped = true;
    clearInterval(timer);
    window.removeEventListener('focus', check);
    window.removeEventListener('pageshow', check);
    document.removeEventListener('visibilitychange', check);
  });
  check();
}
