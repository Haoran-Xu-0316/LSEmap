# Production deployment

Production Worker: `lsemap`
URL: https://lsemap.xhr0316.workers.dev/
GitHub: `Haoran-Xu-0316/LSEmap`, branch `main`

Cloudflare Workers Builds is connected to `Haoran-Xu-0316/LSEmap`, branch `main`.
The configured pipeline uses `npm run build`, followed by `npx wrangler deploy`.
The public `.assetsignore` excludes the oversized complete campus GLB.
The Worker serves its verified segments. Keep all 29 default interior models
required by the build and viewer fallback alongside the named rooms.

Verify the GitHub branch SHA and the `Workers Builds: lsemap` result for that
commit. A queued Cloudflare check suite with no check run is still pending.
Compare the live `/release.json` entry script, renderer digest and model
identities with the build. Fetch the root page to verify the active script,
then check changed assets against the published hashes. If a compressed
segment differs across platforms, verify the decoded bytes and the full
reassembled model against the source. Open the public map on desktop and
mobile before reporting release completion.
Keep the existing Worker name, URL and self-hosted runtime dependencies.

The browser uses `/runtime/models/catalogue.json` and `/runtime/release.json`.
The build checks both against the complete records in `/models/catalogue.json`
and `/release.json`. Check all four at the same origin after a rollout.
The compact release descriptor identifies the entry script and model revisions.
Use the complete record for asset checksums.

If a direct deployment is needed, `npm run deploy` uses an authenticated Wrangler
session. It builds the website, verifies the gallery and model signatures and
uploads checked files from an isolated temporary directory. For an existing
build, `node web/tools/deploy_release.mjs` checks each file against
`dist/release.json` before upload. Both paths remove the temporary directory.

Gallery capture waits for the sky, lighting and ground textures. Run `npm run gallery`
after renderer changes and keep the portrait and wide covers in `web/src` with
the gallery manifest. The build checks their hashes, sizes and projected
roof coordinates. A cold start should fetch one cover and one runtime
catalogue. Delay the overview transfer to check that the cover accepts
building selections. On handoff, the visible roof labels should retain
their identities and stay within one CSS pixel at the same viewport size.
Test portrait, short landscape and desktop layouts. Time the first usable
label, first interactive 3D frame and background refinement separately.

The 2048px sky photograph can appear while reflection lighting is still loading.
The browser reverses the compressed byte differences and checks the HDR hash
before parsing. Keep the original HDR in the release for fallbacks. The build
verifies both representations alongside the four 512px ground textures and
their source and licence records.

Room glazing can opt into a single-sided export with an explicit material opacity.
The exporter checks exclusive room membership, manifold winding and outward-facing
closed panes before applying it. The browser uses the existing glazing path.
A background worker indexes dense static meshes for pointer and zoom raycasts.
The index has separate mobile and desktop limits. Loading, unsupported meshes and
worker errors use the regular exact raycast against the original render buffers.
The existing campus Worker route serves precompressed Brotli for the desktop
segments and mobile overview when the browser accepts it. Gzip and raw
fallbacks produce the same decoded bytes. A single version-checked file-backed
browser cache avoids repeat downloads without accumulating model editions.
The navigation preload runs before the stylesheet can block scripts.
The build stores position and index differences from the original Draco
grid in byte planes. Each coordinate byte references one of the previous
255 values on its axis or selects a signed delta from three literal planes.
The index stream assigns new vertices in order of first use. A shared corner
can refer back up to 12 indices. Longer references use signed differences.
Meshes with large index jumps keep the original delta format. The decoder
also accepts earlier coordinate streams. The existing campus Worker serves this overview on
HTTPS with Brotli or gzip. The local static preview reads the gzip file
directly. The build compares the two decoded payloads and checks restored
attributes at every triangle corner. The original GLB remains available
on failure. On metered or 3G links the packed overview starts without Draco.
Selecting a building or falling back to the original GLB loads it on demand.
The overview requests the gallery manifest after the model transfer.
A building link, search or selection starts it immediately.
Background geometry waits for a free worker
before copying its verified byte range. A stalled or failed refinement leaves
the interactive navigation model in place. Tests for these paths are in
`web/tests/startup-loading282.spec.js`, `web/tests/parallel-campus-page.spec.js`
and `web/tests/parallel-campus-loading.test.mjs`.
The ODbL district file `environment/london-district.json` is verified with
the release and loads at low priority after the campus is ready.

Touch devices load the verified `models/mobile-campus.json` descriptor and its
content-addressed overview. Native export writes to a private staging directory. After fresh native
verification, run `npm run publish:models`; it prepares the mobile overview and
checks file identities and binary structure before promoting the complete set.
An unsuccessful directory promotion restores the prior set. Regenerate the
gallery and build after promotion. Keep the
original detailed exteriors and public interiors for on-demand selection. iOS
acceptance uses WebKit with touch emulation and missing AbortSignal APIs in
`web/tests/ios-webkit266.mjs`. Check the production pack separately in WebKit
because the development server serves the original GLB.

Mobile antialiasing is checked independently by `web/tests/mobile-antialias268.mjs`
against matched-pose spatial references in WebKit. Record actual renderbuffer
samples and allocation, colour calibration, landscape behaviour and the native
fallback; a requested sample count is not proof of the GPU allocation.

Overview clarity is measured by `web/tests/overview-clarity271.mjs` at matched
poses and common display dimensions, using the prior deployed pipeline and a
higher-density spatial reference. Compare changes in pose-matched image residuals
to check motion stability without counting real camera displacement as flicker.
`web/tests/mobile-render-budget271.mjs` checks
actual portrait, landscape and tablet attachments, HDR colour and native fallback.
Keep browser-owned display allocations separate from the offscreen buffer budget.

The release build packages the mobile overview as independently verified
segments in `mobile-campus.json`. Browsers prefer Brotli from the Worker and
retry the affected segment with gzip or raw bytes. Build checks reconstruct the
original GLB byte for byte. Content-addressed files use immutable caching, and
the mobile, catalogue and release descriptors are revalidated.

`web/tests/mobile-transfer282.mjs` compares original and compressed transfers over
the same bounded local connection in WebKit and verifies a cache-only model
reopen. It checks the existing pixel ratio and repeat-transfer count; its timings do not
establish physical-phone performance or domain reachability without a VPN.
