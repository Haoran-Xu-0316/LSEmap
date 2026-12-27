import {test, expect} from '@playwright/test';
import {createServer} from 'vite';
import {mkdir, writeFile} from 'node:fs/promises';

let server;
test.beforeAll(async()=>{
  server=await createServer({logLevel:'error',server:{host:'127.0.0.1',port:0}});
  await server.listen();
});
test.afterAll(async()=>{await server.close();});
async function openFixture(page){
  await page.route('**/__navigation252',route=>route.fulfill({contentType:'text/html',body:`<!doctype html>
    <style>body{margin:0}#stage{position:relative;width:800px;height:600px}#labels{position:absolute;inset:0;pointer-events:none}#labels button{position:absolute;left:410px;top:220px;width:90px;height:40px;pointer-events:auto}</style>
    <div id="stage"><div id="canvas"></div><div id="labels"><button>MAR</button></div></div>`}));
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__navigation252`);
  await page.evaluate(async()=>{
    const {CampusViewer}=await import('/src/viewer.js');
    const {THREE}=await import('/tests/interaction239-fixture.js');
    const container=document.querySelector('#canvas');container.style.cssText='width:800px;height:600px';
    const viewer=new CampusViewer(container,document.querySelector('#labels'),[],()=>{},()=>{});
    cancelAnimationFrame(viewer.frame);viewer.transition=null;viewer.ready=true;viewer.pickable=[];
    viewer.camera.position.set(0,10,60);viewer.controls.target.set(0,0,0);viewer.controls.update();viewer.camera.updateMatrixWorld();
    const box=new THREE.Mesh(new THREE.BoxGeometry(5,10,3),new THREE.MeshStandardMaterial());box.position.set(6,7,47);box.updateMatrixWorld();
    const group=new THREE.Group();group.add(box);group.updateMatrixWorld(true);viewer.scene.add(group);viewer.groups.set('MAR',group);
    window.viewer=viewer;window.THREE=THREE;window.labelClicks=0;
    document.querySelector('#labels button').addEventListener('click',()=>window.labelClicks++);
  });
}
async function save(name,result){await mkdir('result/web/navigation252',{recursive:true});await writeFile(`result/web/navigation252/${name}.json`,JSON.stringify(result,null,2)+'\n');}



async function pose(page){return page.evaluate(()=>({position:viewer.camera.position.toArray(),target:viewer.controls.target.toArray(),rotation:viewer.camera.quaternion.toArray(),azimuth:viewer.controls.getAzimuthalAngle()}));}
async function drag(page,button,from,to,shift=false){if(shift)await page.keyboard.down('Shift');await page.mouse.move(...from);await page.mouse.down({button});await page.mouse.move(...to,{steps:10});await page.mouse.up({button});if(shift)await page.keyboard.up('Shift');}

test('normal drag rotates and right or Shift-drag translates the view', async ({page}) => {
  await openFixture(page);
  await page.evaluate(() => { viewer.controls.enableDamping = false; viewer.controls.update(); });
  const before = await pose(page);
  await drag(page, 'left', [250, 330], [330, 370]);
  const rotated = await pose(page);
  expect(Math.abs(rotated.azimuth - before.azimuth)).toBeGreaterThan(.1);
  expect(rotated.target).toEqual(before.target);

  const translations = [];
  for (const [button, shift] of [['right', false], ['left', true]]) {
    const start = await pose(page);
    await drag(page, button, [260, 340], [440, 370], shift);
    const panned = await pose(page);
    for (let i = 0; i < 3; i++)
      expect(panned.position[i] - start.position[i]).toBeCloseTo(panned.target[i] - start.target[i], 6);
    for (let i = 0; i < 4; i++) expect(panned.rotation[i]).toBeCloseTo(start.rotation[i], 6);
    expect(Math.hypot(...panned.position.map((v, i) => v - start.position[i]))).toBeGreaterThan(1);
    translations.push(panned);
  }
  await save('direct-gestures', {before, rotated, translations});
});

test('one-finger movement rotates while two-finger movement pans',async({page})=>{
 await openFixture(page);
 await page.evaluate(()=>{viewer.controls.enableDamping=false;viewer.controls.update();});
 const result=await page.evaluate(()=>{
  viewer.canvas.setPointerCapture=()=>{};viewer.canvas.releasePointerCapture=()=>{};
  const send=(type,id,x,y)=>viewer.canvas.dispatchEvent(new PointerEvent(type,{pointerId:id,pointerType:'touch',isPrimary:id===1,button:0,buttons:type==='pointerup'?0:1,clientX:x,clientY:y,bubbles:true}));
  const before=viewer.camera.quaternion.clone(),target=viewer.controls.target.clone();
  send('pointerdown',1,250,330);send('pointermove',1,290,350);send('pointerup',1,290,350);
  const single={angle:before.angleTo(viewer.camera.quaternion),targetError:viewer.controls.target.distanceTo(target)};
  const rotation=viewer.camera.quaternion.clone(),position=viewer.camera.position.clone();
  send('pointerdown',1,250,330);send('pointerdown',2,350,330);send('pointermove',1,290,340);send('pointermove',2,390,340);send('pointerup',1,290,340);send('pointerup',2,390,340);
  return{single,doubleAngle:rotation.angleTo(viewer.camera.quaternion),doubleDistance:position.distanceTo(viewer.camera.position),remaining:viewer.zoomTouches.size,labelClicks};
 });
 expect(result.single.angle).toBeGreaterThan(.1);expect(result.single.targetError).toBeLessThan(.00001);
 expect(result.doubleAngle).toBeLessThan(.00001);expect(result.doubleDistance).toBeGreaterThan(1);
 expect(result.remaining).toBe(0);expect(result.labelClicks).toBe(0);await save('touch-orbit',result);
});

test('touch pinch still approaches the selected surface without a mode button',async({page})=>{
 await openFixture(page);
 const result=await page.evaluate(()=>{
  viewer.canvas.setPointerCapture=()=>{};viewer.canvas.releasePointerCapture=()=>{};
  const projection=new THREE.Vector3(6,7,48.5).project(viewer.camera),x=Math.round((projection.x+1)*400),y=Math.round((1-projection.y)*300);
  const anchor=viewer.surfaceAt({clientX:x,clientY:y}).point.clone(),before=viewer.camera.position.distanceTo(anchor);
  const send=(type,id,px)=>viewer.canvas.dispatchEvent(new PointerEvent(type,{pointerId:id,pointerType:'touch',isPrimary:id===1,button:0,buttons:type==='pointerup'?0:1,clientX:px,clientY:y,bubbles:true}));
  send('pointerdown',1,x-30);send('pointerdown',2,x+30);send('pointermove',1,x-45);send('pointermove',2,x+45);send('pointerup',1,x-45);send('pointerup',2,x+45);
  return{before,after:viewer.camera.position.distanceTo(anchor),remaining:viewer.zoomTouches.size};
 });
 expect(result.after).toBeLessThan(result.before*.8);expect(result.remaining).toBe(0);await save('touch-pinch',result);
});

test('street-level panning keeps its sideways motion and can look up from the ground', async ({page}) => {
  await openFixture(page);
  const streetPose = () => page.evaluate(() => {
    const look = viewer.camera.getWorldDirection(new THREE.Vector3());
    return {
      x: viewer.camera.position.x, height: viewer.camera.position.y, upward: look.y,
      aimError: look.angleTo(viewer.controls.target.clone().sub(viewer.camera.position)),
    };
  });
  await page.evaluate(() => {
    window.placeAtStreet = () => viewer.moveCamera(
      new THREE.Vector3(0, .25, 8), new THREE.Vector3(0, .25, 0), false,
    );
    placeAtStreet();
    viewer.loadCampusExteriors = async () => {};
    viewer.frame = requestAnimationFrame(viewer.tick);
  });

  await drag(page, 'right', [255, 340], [385, 250]);
  await expect.poll(async () => Math.abs((await streetPose()).x)).toBeGreaterThan(.75);
  const panned = await streetPose();
  expect(panned.height).toBeCloseTo(.25, 6);
  expect(panned.upward).toBeCloseTo(0, 6);

  await page.evaluate(() => placeAtStreet());
  await page.locator('canvas').press('ArrowDown');
  const keyboard = await streetPose();
  expect(keyboard.upward).toBeCloseTo(0, 6);
  expect(keyboard.height).toBeCloseTo(.25, 6);

  await page.evaluate(() => placeAtStreet());
  await drag(page, 'left', [255, 340], [335, 270]);
  await expect.poll(async () => (await streetPose()).upward).toBeGreaterThan(.45);
  const orbited = await streetPose();
  expect(orbited.height).toBeCloseTo(.25, 6);
  expect(orbited.aimError).toBeLessThan(1e-6);
});

test('a selected building can zoom toward a visible neighboring facade', async ({page}) => {
  await openFixture(page);
  const proof = await page.evaluate(() => {
    viewer.activeCode = 'MAR';
    const neighbor = new THREE.Group();
    const facade = new THREE.Mesh(new THREE.BoxGeometry(3, 8, 2), new THREE.MeshStandardMaterial());
    facade.position.set(0, 8, 47);
    neighbor.add(facade);
    viewer.scene.add(neighbor);
    viewer.groups.set('NEIGHBOR', neighbor);

    const cursor = {clientX:400, clientY:300};
    const hit = viewer.surfaceAt(cursor);
    if (!hit) return {found: false};
    const anchor = hit.point.clone();
    const before = viewer.camera.position.distanceTo(anchor);
    viewer.canvas.dispatchEvent(new WheelEvent('wheel', {
      ...cursor, deltaY:-100, bubbles:true, cancelable:true,
    }));
    const drift = viewer.surfaceAt(cursor).point.distanceTo(anchor);
    const after = viewer.camera.position.distanceTo(anchor);

    viewer.contextVisible = false;
    neighbor.visible = false;
    return {found: hit.object === facade, before, after, drift,
      hiddenIgnored: !viewer.surfaceAt(cursor), selection: viewer.activeCode};
  });
  expect(proof.found).toBe(true);
  expect(proof.after).toBeLessThan(proof.before);
  expect(proof.drift).toBeLessThan(.01);
  expect(proof.hiddenIgnored).toBe(true);
  expect(proof.selection).toBe('MAR');
});

test('label drags navigate and stationary taps activate only once',async({page})=>{
 await openFixture(page);const before=await pose(page);
 await drag(page,'left',[455,240],[540,270]);await page.waitForTimeout(350);
 const after=await pose(page);expect(Math.hypot(...after.position.map((n,i)=>n-before.position[i]))).toBeGreaterThan(1);
 expect(await page.evaluate(()=>labelClicks)).toBe(0);
 const menuPrevented=await page.evaluate(()=>!document.querySelector('#labels button').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true})));
 expect(menuPrevented).toBe(true);
 await page.locator('#labels button').click();expect(await page.evaluate(()=>labelClicks)).toBe(1);
 await save('label-drag',{before,after});
});

test('camera changes cancel a pending tap without changing gesture mappings',async({page})=>{
 await openFixture(page);
 const result=await page.evaluate(async()=>{
  let jumped=false;viewer.pickTimer=setTimeout(()=>jumped=true,20);
  viewer.moveCamera(viewer.camera.position.clone(),viewer.controls.target.clone(),false);
  await new Promise(resolve=>setTimeout(resolve,30));
  return{jumped,leftOrbit:viewer.controls.mouseButtons.LEFT===THREE.MOUSE.ROTATE,rightPan:viewer.controls.mouseButtons.RIGHT===THREE.MOUSE.PAN};
 });
 expect(result).toEqual({jumped:false,leftOrbit:true,rightPan:true});
});

test('production toolbar has no navigation modes and stays compact across views and mobile',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/`);
 await expect(page.locator('#loading')).toBeHidden();await expect(page.locator('#pan-toggle,#rotate-toggle')).toHaveCount(0);
 await page.locator('#building-list').getByRole('button',{name:'MAR Marshall Building',exact:true}).click();
 await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR');
 await expect(page.locator('canvas')).toHaveCSS('cursor','grab');await page.locator('#overview').click();
 await page.setViewportSize({width:390,height:844});const bounds=await page.locator('.map-toolbar').boundingBox();
 expect(bounds.x).toBeGreaterThanOrEqual(0);expect(bounds.x+bounds.width).toBeLessThanOrEqual(390);
 const buttons=await page.locator('.map-toolbar button').evaluateAll(elements=>elements.map(b=>{const r=b.getBoundingClientRect();return{left:r.left,right:r.right};}));
 for(let i=1;i<buttons.length;i++)expect(buttons[i].left-buttons[i-1].right).toBeGreaterThanOrEqual(4);
 expect(buttons).toHaveLength(5);expect(errors).toEqual([]);await save('production-ui',{bounds,buttons,errors});await page.screenshot({path:'result/web/navigation252/mobile-toolbar.png'});
});

test('mobile building details keep the map and view actions available', async ({page}) => {
  await page.setViewportSize({width:390,height:664});
  const origin = `http://127.0.0.1:${server.httpServer.address().port}`;
  await page.goto(`${origin}/#MAR`);
  await expect(page.locator('canvas')).toHaveAttribute('data-detail-ready','exterior-MAR');
  const disclosure = page.locator('#detail-disclosure');
  await expect(disclosure).toHaveAttribute('aria-expanded','false');
  await expect(page.locator('.detail-photo')).toBeHidden();
  await expect(page.locator('#interior-view')).toBeVisible();
  const mapSpace = async () => page.evaluate(() => {
    const stage = document.querySelector('#stage').getBoundingClientRect();
    const toolbar = document.querySelector('.map-toolbar').getBoundingClientRect();
    const detail = document.querySelector('#detail-panel').getBoundingClientRect();
    return {ratio:(toolbar.top - stage.top)/stage.height,clearance:detail.top - toolbar.bottom};
  });
  const compact = await mapSpace();
  expect(compact.ratio).toBeGreaterThan(.65);
  expect(compact.clearance).toBeGreaterThanOrEqual(10);
  await disclosure.click();
  await expect(disclosure).toHaveAttribute('aria-expanded','true');
  await expect(page.locator('.detail-photo')).toBeVisible();
  const expanded = await mapSpace();
  expect(expanded.ratio).toBeLessThan(compact.ratio);
  expect(expanded.clearance).toBeGreaterThanOrEqual(10);
  await disclosure.click();
  await expect(page.locator('.detail-photo')).toBeHidden();
  await page.locator('.back-button').click();
  await expect(page.locator('#building-search')).toBeVisible();
});

test('leaving a loading page does not show a failed-model state', async ({page}) => {
  const errors = [];
  page.on('console', message => {
    if (message.text().startsWith('Campus viewer could not load:')) errors.push(message.text());
  });
  // The preload can precede the pagehide handler. Hold the actual overview
  // response until startup has subscribed, then cancel it before any fallback.
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const overview = /\/assets\/campus-low-bandwidth-[\w-]+\.glb(?:\.gz)?$/;
  await page.route(overview, async route => {
    await gate;
    await route.abort().catch(() => {});
  });
  const requested = page.waitForRequest(overview);
  try {
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await requested;
    await expect(page.locator('canvas')).toHaveCount(1);
    await expect(page.locator('#loading')).toBeVisible();
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted:false})));
    release();
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    await expect(page.locator('#fallback')).toBeHidden();
    expect(errors).toEqual([]);
  } finally { release(); }
});

test.afterEach(async({page})=>{await page.evaluate(()=>window.viewer?.dispose());});
