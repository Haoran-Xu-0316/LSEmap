/** Generate every gallery still with the production CampusViewer and GLB assets.
 * A private Vite page supplies a plain canvas; it is never included in the build.
 * Browser, GPU context and server are closed even when a view fails.
 */
import { createServer } from 'vite';
import { chromium } from 'playwright';
import { readFile, writeFile, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { prepareStreetReflections } from './bake-street-reflections.mjs';
import { galleryRendererSignature, galleryModelSignature } from './gallery_signature.mjs';

const catalogue = JSON.parse(await readFile('web/public/models/catalogue.json', 'utf8'));
const jobs = JSON.parse(await readFile('web/tools/gallery-views.json', 'utf8'));
await prepareStreetReflections({ rebuild: true });
const rendererSha256 = await galleryRendererSignature();
const modelAssetsSha256 = await galleryModelSignature();
const html = `<!doctype html><link rel="icon" href="data:,"><style>html,body{margin:0}#canvas{width:1400px;height:1120px}#labels{display:none}</style>
<div id="canvas"></div><div id="labels"></div><script type="module">
import {CampusViewer} from '/src/viewer.js';
import {isOverviewBuilding} from '/src/map-labels.js';
const catalogue=await (await fetch('/models/catalogue.json')).json();
const viewer=new CampusViewer(document.querySelector('#canvas'),document.querySelector('#labels'),catalogue.buildings,()=>{},()=>{throw Error('WebGL context lost')},()=>{},catalogue.sourceModelSha256);
await viewer.load();
await viewer.environmentReady;
if (viewer.canvas.dataset.streetReflections !== 'ready') throw new Error('Street reflection capture unavailable');
await Promise.all(catalogue.buildings.filter(b=>b.detailedExterior).map(b=>viewer.loadExterior(b)));
viewer.toggleLabels(false);
window.renderGalleryView=async(job)=>{
 const building=catalogue.buildings.find(b=>b.code===job.code);
 const interior=Boolean(job.spaceId)||job.name.endsWith('-interior')||['mar-hall','mar-stair'].includes(job.name);
 if(job.code==='CAMPUS'){
  if(job.cover){
   const stage=document.querySelector('#canvas');
   stage.style.width=job.cover.width+'px';
   stage.style.height=job.cover.height+'px';
   viewer.resize();
  }
  viewer.home(false);
 }
 else {
  // A framed exterior must use the live camera mode as well as its pose.
  // Merely moving the default isolated camera would suppress the sky.
  viewer.select(building, !interior && job.view ? job : null);
  await viewer.upgradeModel(building,'exterior');
  if(interior){
   await viewer.showInterior(building,job.spaceId??null);
   await viewer.upgradeModel(building,'interior',job.spaceId??null);
  }else if(!job.view && /-(entrance|windows)$/.test(job.name) && building.detailView) {
   // A dedicated gallery lens takes precedence over the building's default entrance.
   viewer.showDetail(building); await viewer.upgradeModel(building,'exterior');
  }
  if(job.sectionId && !viewer.setInteriorSection(building,job.sectionId)) throw Error('Interior section unavailable: '+job.name);
  if(!interior && job.context) viewer.toggleContext(true);
  const expected=(interior?'interior-':'exterior-')+job.code+(job.spaceId?':'+job.spaceId:'');
  if(viewer.canvas.dataset.detailReady!==expected) throw Error('Detail unavailable: '+job.name);
 }
 // Street surroundings are prepared cooperatively after the building appears.
 await viewer.localContext?.ready;
 if(job.view){
  viewer.camera.fov=job.view.fov;viewer.updateCameraProjection();
  viewer.moveCamera(viewer.camera.position.clone().fromArray(job.view.position),viewer.controls.target.clone().fromArray(job.view.target),false);
 }
 viewer.transition=null;
 viewer.controls.update();
 viewer.camera.updateMatrixWorld();
 viewer.renderer.shadowMap.needsUpdate=true;
 // Capture the same color-managed and antialiased output as the live map.
 viewer.renderPipeline.resetHistory();
 // A still can afford the same four samples even at phone dimensions.
 viewer.renderPipeline.scenePass.sampleLevel=2;
 viewer.renderPipeline.render({stabilize:false});
 const sceneSamples=2**viewer.renderPipeline.scenePass.sampleLevel;
 if(sceneSamples!==4) throw Error('Gallery capture requires the settled four-sample view');
 const view={position:viewer.camera.position.toArray(),target:viewer.controls.target.toArray(),fov:viewer.camera.fov};
 // Bake roof anchors with the exact cover lens. These are pixel coordinates
 // in the source image for verifying the responsive camera projection.
 const anchors = {};
 if(job.cover){
  // The device budget can render more than one pixel per layout unit.
  // Match the encoded WebP even when the pixel ratio changes between runs.
  const {width,height}=viewer.canvas;
  for(const building of catalogue.buildings.filter(isOverviewBuilding)){
   const label=viewer.labels.find(item=>item.code===building.code);
   const point=label.position.clone().project(viewer.camera);
   anchors[building.code]=[Math.round((point.x+1)*width/2),
    Math.round((1-point.y)*height/2)];
  }
 }
 return {anchors,image:viewer.canvas.toDataURL('image/webp',job.cover ? .78 : .95).split(',')[1],view,
  mode:interior?'interior':job.code==='CAMPUS'?'campus':'exterior',
  detail:viewer.canvas.dataset.detailReady??null,sceneSamples};
};
window.galleryReady=true;
</script>`;
const server = await createServer({
  // Capture is a one-shot job. Do not watch the output images for changes.
  server: { host: '127.0.0.1', port: 0, watch: null, hmr: false }, logLevel: 'error',
  plugins: [{ name: 'gallery-capture-page', configureServer(server) {
    server.middlewares.use('/__gallery-render', (_request, response) => {
      response.setHeader('Content-Type', 'text/html'); response.end(html);
    });
  } }],
});
let browser, output;
try {
  await server.listen();
  const { port } = server.httpServer.address();
  browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || undefined, args: process.platform === 'darwin' ? ['--use-angle=metal'] : ['--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: 1400, height: 1120 }, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', error => { errors.push(error.message); console.error(error.message); });
  page.on('console', message => { if (message.type() === 'error') errors.push(`${message.text()} (${message.location().url})`); });
  await page.goto(`http://127.0.0.1:${port}/__gallery-render`);
  await page.waitForFunction(() => window.galleryReady, null, { timeout: 120000 });
  const records = [];
  // Capture into a unique scratch directory. A failed run must not leave a
  // second gallery alongside the published images.
  output = await mkdtemp(join(tmpdir(), 'lsemap-gallery-'));
  for (const job of jobs) {
    const capture = await page.evaluate(job => window.renderGalleryView(job), job);
    if (errors.length) throw Error(errors.join('\n'));
    const bytes = Buffer.from(capture.image, 'base64');
    if (bytes.length < 1000) throw Error(`Empty canvas: ${job.name}`);
    await writeFile(`${output}/${job.name}.webp`, bytes);
    records.push({ name: job.name, code: job.code, sourceModelSha256: catalogue.sourceModelSha256,
      renderer: 'campus-viewer', rendererSha256, modelAssetsSha256, bytes: bytes.length,
      sha256: createHash('sha256').update(bytes).digest('hex'),
      sceneSamples: capture.sceneSamples, view: capture.view, mode: capture.mode,
      ...(job.context && capture.mode === 'exterior' ? {context:true} : {}), spaceId: job.spaceId ?? null, sectionId: job.sectionId ?? null, detail: capture.detail });
    console.log(`WEB_GALLERY ${records.length}/${jobs.length} ${job.name}`);
  }
  // Compose for the actual home camera. A cropped 5:4 gallery shot hides
  // half the campus on a narrow phone and jumps as soon as WebGL takes over.
  const covers = {}, coverLabels = {};
  for (const [layout, width, height] of [['portrait', 384, 800], ['wide', 880, 400]]) {
    const capture = await page.evaluate(cover => window.renderGalleryView({name:'campus',code:'CAMPUS',cover}), {width,height});
    if (errors.length) throw Error(errors.join('\n'));
    const bytes = Buffer.from(capture.image, 'base64');
    if (bytes.length < 1000 || bytes.length > 60000) throw Error('Invalid startup cover: ' + layout);
    await writeFile(join(output, 'campus-' + layout + '.webp'), bytes);
    coverLabels[layout] = capture.anchors;
    covers[layout] = createHash('sha256').update(bytes).digest('hex');
  }
  // Publish only after every view has rendered successfully.
  for (const layout of Object.keys(covers)) {
    const file = 'campus-' + layout + '.webp';
    await writeFile(join('web/src', file), await readFile(join(output, file)));
  }
  for (const record of records) await writeFile(`web/public/images/${record.name}.webp`, await readFile(`${output}/${record.name}.webp`));
  await writeFile('web/public/gallery-manifest.json', JSON.stringify({ version: catalogue.version,
    sourceModelSha256: catalogue.sourceModelSha256, renderer: 'campus-viewer', rendererSha256, modelAssetsSha256, covers, coverLabels, images: records }, null, 2)+'\n');
} finally {
  try {
    await Promise.all([browser?.close(), server.close()]);
  } finally {
    if (output) await rm(output, { recursive: true, force: true });
  }
}
