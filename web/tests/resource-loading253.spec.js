import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {compressedDetailUrl} from '../src/model-loading.js';

const transferPath = asset => compressedDetailUrl(asset) ?? asset.url;
let catalogue, viewerModule;
test.beforeAll(async()=>{
  catalogue=JSON.parse(await readFile('dist/models/catalogue.json','utf8'));
  const release=JSON.parse(await readFile('dist/release.json','utf8'));
  viewerModule=Object.keys(release.assets).find(path=>/^\/assets\/viewer-.*\.js$/.test(path));
});

async function openViewer(page, automaticExteriors = false) {
  let fail;
  const failed = new Promise((_, reject) => { fail = reject; });
  page.once("pageerror", fail);
  await page.route('**/__resource253',route=>route.fulfill({contentType:'text/html',body:`<!doctype html><link rel="icon" href="data:,"><style>body{margin:0}#stage{width:1000px;height:800px}#labels{display:none}</style><div id="stage"></div><div id="labels"></div><script type="module">
    import {CampusViewer} from '${viewerModule}';
    const catalogue=await(await fetch('/models/catalogue.json')).json();
    const viewer=new CampusViewer(document.querySelector('#stage'),document.querySelector('#labels'),catalogue.buildings,()=>{},()=>{},()=>{},catalogue.sourceModelSha256);
    if (!${automaticExteriors}) viewer.loadCampusExteriors=async()=>{};
    await viewer.load(); await viewer.environmentReady;
    window.viewer=viewer; window.catalogue=catalogue;
    window.building=catalogue.buildings.find(b=>b.code==='MAR');
    if (!${automaticExteriors}) viewer.activeCode='MAR';
    const parse=viewer.loader.parseAsync.bind(viewer.loader);
    window.parses=0; viewer.loader.parseAsync=(...args)=>{window.parses++;return parse(...args);};
    window.fixtureReady=true;
  </script>`}));
  await page.goto('/__resource253');
  try {
    await Promise.race([failed, page.waitForFunction(()=>window.fixtureReady,null,{timeout:60000})]);
  } finally { page.off("pageerror", fail); }
}

async function roomState(page,id) {
  return page.evaluate(id=>({parses:window.parses,detail:viewer.canvas.dataset.detailReady,
    sameScene:viewer.activeDetail?.group===viewer.interiors.get(`MAR:${id}`),
    pending:viewer.interiorLoads.size,cachedDetailCopies:viewer.detailCache.models.size}),id);
}

test('background shaders yield to a drag and preserve live geometry on cancellation', async ({page}) => {
  await openViewer(page);
  const result = await page.evaluate(async () => {
    const {campus, renderer} = viewer;
    const before = new Map();
    campus.traverse(mesh => {
      if (mesh.isMesh && !/globe_cartography/.test(mesh.material.name)) {
        before.set(mesh, [mesh.parent, mesh.geometry.drawRange.count]);
      }
    });
    const family = mesh => mesh.material.customProgramCacheKey?.() ?? mesh.material;
    const families = new Set([...before.keys()].map(family));
    async function run(cancel) {
      const stage = Object.create(viewer);
      stage.loadController = new AbortController();
      let busy = false, pauses = 0, largest = 0, compiled = 0, drawn = 0;
      const pending = new Set(families);
      const materials = new Set([...before.keys()].map(mesh => mesh.material));
      stage.navigationIsBusy = () => busy;
      stage.waitForBackgroundFrame = async () => {
        if (busy) {
          pauses++;
          if (cancel) stage.loadController.abort();
          busy = false;
        }
        return !stage.loadController.signal.aborted;
      };
      // Hold the first shader promise past the idle slot. A gesture can
      // start during the wait even on a driver with synchronous compilation.
      stage.renderer = Object.create(renderer);
      stage.renderer.extensions = {has: key => key === 'KHR_parallel_shader_compile'};
      stage.renderer.compileAsync = async group => {
        if (!compiled) {
          await new Promise(resolve => requestAnimationFrame(resolve));
          busy = true;
        }
        for (const mesh of group.children) {
          if (pending.size && !pending.delete(family(mesh))) throw Error('Repeated shader before all families were queued');
          if (!materials.delete(mesh.material)) throw Error('Unexpected or duplicate material');
        }
        largest = Math.max(largest, group.children.length);
        compiled += group.children.length;
      };
      stage.renderer.render = scene => {
        if (busy || stage.loadController.signal.aborted) throw Error('Upload during input or after cancellation');
        scene.traverse(mesh => {
          if (!mesh.isMesh) return;
          if (mesh.geometry.drawRange.count !== 3) throw Error('Full geometry uploaded as a visible draw');
          drawn++;
        });
      };
      const finished = await stage.warmCampus(campus, () => {});
      for (const [mesh, [parent, count]] of before) {
        if (mesh.parent !== parent || mesh.geometry.drawRange.count !== count) throw Error('Mutated live mesh');
      }
      if (finished && (pending.size || materials.size)) throw Error('Incomplete shader warmup');
      return {finished, drawn, compiled, largest, pauses};
    }
    return {meshes:before.size, families:families.size, cancelled:await run(true), complete:await run(false)};
  });
  expect(result.meshes).toBeGreaterThan(80);
  expect(result.families).toBeGreaterThan(1);
  expect(result.families).toBeLessThan(result.meshes);
  expect(result.cancelled).toMatchObject({finished:false, drawn:0, pauses:1});
  expect(result.complete).toMatchObject({finished:true, drawn:result.meshes, compiled:result.meshes, pauses:1});
  expect(result.complete.largest).toBeLessThanOrEqual(80);
});

test('idle uploads reuse spare time, flush only stalled shaders and release cancelled work', async ({ page }) => {
  await openViewer(page);
  const result = await page.evaluate(async () => {
    let mesh;
    viewer.campus.traverse(node => {
      if (!mesh && node.isMesh && !/globe_cartography/.test(node.material.name)) mesh = node;
    });
    const source = {traverse: visit => visit(mesh)};
    async function run(mode) {
      const stage = Object.create(viewer);
      stage.loadController = new AbortController();
      const renderer = stage.renderer = Object.create(viewer.renderer);
      renderer.extensions = {has: name => name === 'KHR_parallel_shader_compile'};
      let flushes = 0, frames = 0, draws = 0, release;
      stage.navigationIsBusy = () => false;
      stage.waitForBackgroundFrame = async (_, signal, onIdle) => {
        frames++;
        if (mode !== 'timer') onIdle({timeRemaining: () => mode === 'limited' || mode === 'ready' ? 1 : 20});
        if (mode === 'ready' && frames === 2) await new Promise(resolve => setTimeout(resolve, 60));
        return !signal.aborted;
      };
      renderer.compileAsync = () => {
        if (mode === 'cancel' || mode === 'stalled') {
          if (mode === 'cancel') queueMicrotask(() => stage.loadController.abort());
          return new Promise(resolve => { release = resolve; });
        }
        return Promise.resolve();
      };
      renderer.getContext = () => ({flush() { flushes++; release?.(); }});
      renderer.render = () => { draws++; };
      const completed = await stage.warmCampus(source, () => {});
      release?.();
      return {completed, flushes, frames, draws};
    }
    return {idle:await run('idle'), limited:await run('limited'), timer:await run('timer'),
      stalled:await run('stalled'), cancelled:await run('cancel'), ready:await run('ready')};
  });
  expect(result.idle).toEqual({completed:true, flushes:0, frames:1, draws:1});
  for (const pass of [result.limited, result.timer, result.ready])
    expect(pass).toEqual({completed:true, flushes:0, frames:2, draws:1});
  expect(result.cancelled).toMatchObject({completed:false, flushes:0, draws:0});
  expect(result.stalled).toMatchObject({completed:true, flushes:1, draws:1});
});

test('a room entry and repeated selection share one transfer, decode and scene',async({page})=>{
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  const room=catalogue.buildings.find(b=>b.code==='MAR').interiorSpaces.find(s=>s.id==='mar-104');
  let requests=0;page.on('request',request=>{if(new URL(request.url()).pathname===transferPath(room.detailedInterior))requests++;});
  await openViewer(page);
  await page.evaluate(()=>Promise.all([viewer.showInterior(building,'mar-104'),viewer.showInterior(building,'mar-104')]));
  await expect.poll(()=>roomState(page,'mar-104')).toMatchObject({parses:1,detail:'interior-MAR:mar-104',sameScene:true,pending:0,cachedDetailCopies:0});
  await page.evaluate(()=>viewer.showInterior(building,'mar-104'));
  const state=await roomState(page,'mar-104');
  expect(requests).toBe(1);expect(state.parses).toBe(1);expect(state.sameScene).toBe(true);expect(errors).toEqual([]);
});

test('default floor opens directly at full quality with one request and one scene',async({page})=>{
  const primary = catalogue.buildings.find(b=>b.code==='MAR').detailedInterior;
  const requests = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.endsWith('/mar-interior.glb') || path.startsWith(primary.url)) requests.push(path);
  });
  await openViewer(page);
  await page.evaluate(()=>Promise.all([viewer.showInterior(building),viewer.showInterior(building)]));
  await expect.poll(()=>roomState(page,'default')).toMatchObject({
    parses:1,detail:'interior-MAR',sameScene:true,pending:0,cachedDetailCopies:0,
  });
  await page.evaluate(()=>viewer.showInterior(building));
  expect(await roomState(page,'default')).toMatchObject({parses:1,sameScene:true});
  expect(requests).toEqual([primary.url+'.gz']);
});

for(const kind of ['initial-room','default-floor']) {
  test(`switching rooms aborts an obsolete ${kind} request`,async({page})=>{
    const building=catalogue.buildings.find(b=>b.code==='MAR');
    const heldUrl=kind==='initial-room'
      ? transferPath(building.interiorSpaces.find(room=>room.id==='mar-104').detailedInterior)
      : transferPath(building.detailedInterior);
    let release; const gate=new Promise(resolve=>{release=resolve;});
    await page.route(`**${heldUrl}`,async route=>{await gate;await route.continue().catch(()=>{});});
    try {
      await openViewer(page);
      const started=page.waitForRequest(request=>new URL(request.url()).pathname===heldUrl);
      await page.evaluate(kind=>{
        window.oldResult=null;
        window.oldRequest=viewer.showInterior(building,kind==='initial-room'?'mar-104':null).then(value=>{window.oldResult=value;});
      },kind);
      await started;
      const aborted=page.waitForEvent('requestfailed',{predicate:request=>new URL(request.url()).pathname===heldUrl});
      await page.evaluate(()=>viewer.showInterior(building,'mar-108'));
      const request=await aborted;
      await expect.poll(()=>roomState(page,'mar-108')).toMatchObject({detail:'interior-MAR:mar-108',sameScene:true,pending:0});
      const state=await roomState(page,'mar-108');
      expect(request.failure()?.errorText).toContain('ABORTED');
      expect(await page.evaluate(()=>viewer.detailCache.pending.size)).toBe(0);
      expect(await page.evaluate(()=>window.oldResult)).toBe(false);
      const key = kind==='initial-room' ? 'MAR:mar-104' : 'MAR:default';
      expect(await page.evaluate(id=>viewer.interiors.has(id),key)).toBe(false);
      expect(state.parses).toBe(1);
    } finally {release();}
  });
}

test('desktop loads exterior detail on approach after camera motion has settled',async({page})=>{
  const assets = new Map(catalogue.buildings.filter(b => b.detailedExterior)
    .map(b => [transferPath(b.detailedExterior), b]));
  const downloads = [];
  page.on('request', request => {
    const building = assets.get(new URL(request.url()).pathname);
    if (building) downloads.push(building);
  });
  await openViewer(page, true);
  expect(await page.evaluate(() => viewer.budget.mobile)).toBe(false);
  await expect.poll(() => page.evaluate(() => viewer.exteriorViewChanged === false && !viewer.loadingNearbyExteriors)).toBe(true);
  expect(downloads).toHaveLength(0);

  await page.evaluate(() => {
    const building = catalogue.buildings.find(b => b.code === 'SAL');
    const center = viewer.controls.target.clone().fromArray(building.bounds.min)
      .lerp(viewer.camera.position.clone().fromArray(building.bounds.max), 0.5);
    const direction = viewer.camera.position.clone().fromArray(building.exteriorDirection).normalize();
    viewer.mode = 'interior';
    viewer.moveCamera(center.clone().addScaledVector(direction, 25), center, false);
  });
  await page.waitForTimeout(300);
  expect(downloads).toHaveLength(0);
  await page.evaluate(() => {
    // The viewer sleeps at rest. Returning to the campus schedules a frame.
    viewer.mode = 'campus';
    viewer.requestFrame();
  });
  await expect.poll(() => page.evaluate(() => viewer.exteriors.get('SAL')?.visible)).toBe(true);
  await expect.poll(() => page.evaluate(() => viewer.loadingNearbyExteriors)).toBe(false);
  expect(downloads.length).toBeLessThanOrEqual(4);
  expect(downloads.some(b => b.code === 'SAL')).toBe(true);
});

test.afterEach(async({page})=>{await page.evaluate(()=>window.viewer?.dispose()).catch(()=>{});});
