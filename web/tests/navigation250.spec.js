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
  await page.route('**/__navigation250',route=>route.fulfill({contentType:'text/html',body:`<!doctype html>
    <style>body{margin:0}#stage{position:relative;width:800px;height:600px}#labels{position:absolute;inset:0;pointer-events:none}#labels button{position:absolute;left:410px;top:220px;width:90px;height:40px;pointer-events:auto}</style>
    <div id="stage"><div id="canvas"></div><div id="labels"><button>MAR</button></div></div>`}));
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__navigation250`);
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
async function save(name,result){await mkdir('result/web/navigation250',{recursive:true});await writeFile(`result/web/navigation250/${name}.json`,JSON.stringify(result,null,2)+'\n');}

test('right drag pans and ordinary drag supports a full azimuth orbit',async({page})=>{
  await openFixture(page);
  const before=await page.evaluate(()=>({position:viewer.camera.position.toArray(),target:viewer.controls.target.toArray(),rotation:viewer.camera.quaternion.toArray()}));
  await page.mouse.move(250,330);await page.mouse.down({button:'right'});await page.mouse.move(320,360,{steps:8});await page.mouse.up({button:'right'});
  const pan=await page.evaluate(()=>({position:viewer.camera.position.toArray(),target:viewer.controls.target.toArray(),rotation:viewer.camera.quaternion.toArray()}));
  const delta=pan.position.map((v,i)=>v-before.position[i]);expect(Math.hypot(...delta)).toBeGreaterThan(1);
  for(let i=0;i<3;i++)expect(delta[i]).toBeCloseTo(pan.target[i]-before.target[i],7);
  for(let i=0;i<4;i++)expect(pan.rotation[i]).toBeCloseTo(before.rotation[i],7);
  await page.mouse.move(270,330);await page.mouse.down();await page.mouse.move(580,330,{steps:20});await page.mouse.up();
  const orbit=await page.evaluate(()=>({azimuth:viewer.controls.getAzimuthalAngle(),minimum:viewer.controls.minAzimuthAngle,maximum:viewer.controls.maxAzimuthAngle}));
  expect(Math.abs(orbit.azimuth)).toBeGreaterThan(1);expect(orbit.minimum).toBe(-Infinity);expect(orbit.maximum).toBe(Infinity);
  await save('pan-and-orbit',{before,pan,orbit});
});

test('cursor zoom approaches the actual facade without passing it or drifting on screen',async({page})=>{
  await openFixture(page);
  const result=await page.evaluate(()=>{
    const approximate=new THREE.Vector3(6,7,48.5).project(viewer.camera);
    const x=Math.round((approximate.x+1)*400),y=Math.round((1-approximate.y)*300);
    // Wheel coordinates are integer CSS pixels. Verify the surface under that
    // actual cursor, not a nearby unrounded point that diverges at high zoom.
    const anchor=viewer.surfaceAt({clientX:x,clientY:y}).point.clone();
    const projection=anchor.clone().project(viewer.camera);
    const initial=viewer.camera.position.distanceTo(anchor),samples=[];
    let queries=0;const surface=viewer.surfaceAt.bind(viewer);viewer.surfaceAt=event=>{queries++;return surface(event);};
    for(let i=0;i<55;i++){
      viewer.canvas.dispatchEvent(new WheelEvent('wheel',{clientX:x,clientY:y,deltaY:-100,bubbles:true,cancelable:true}));
      const projected=anchor.clone().project(viewer.camera);
      samples.push({distance:viewer.camera.position.distanceTo(anchor),error:Math.hypot((projected.x-projection.x)*400,(projected.y-projection.y)*300)});
    }
    return{initial,queries,samples,minimum:viewer.controls.minDistance};
  });
  await save('surface-zoom',result);
  expect(result.queries).toBe(1);expect(result.samples.at(-1).distance).toBeLessThan(.5);
  for(let i=0;i<result.samples.length;i++){
    expect(result.samples[i].error).toBeLessThan(.01);
    expect(result.samples[i].distance).toBeGreaterThanOrEqual(result.minimum-.00001);
    expect(result.samples[i].distance).toBeLessThanOrEqual((result.samples[i-1]?.distance??result.initial)+1e-6);
  }
  await save('surface-zoom',result);
});

test('double click approaches a visible facade and a single click still selects it', async ({page}) => {
  await openFixture(page);
  const point = await page.evaluate(() => {
    // The fixture usually inspects raw input without drawing. The approach
    // animation must be able to request new frames after that initial pause.
    viewer.cancelFrame();
    const group = viewer.groups.get('MAR');
    group.userData.buildingCode = 'MAR';
    viewer.pickable = [group];
    window.picks = [];
    viewer.onPick = code => window.picks.push(code);
    const face = new THREE.Vector3(4,7,48.5).project(viewer.camera);
    const x = Math.round((face.x+1)*400), y = Math.round((1-face.y)*300);
    const hit = viewer.surfaceAt({clientX:x, clientY:y});
    return {x, y, distance:hit.distance, anchor:hit.point.toArray()};
  });
  await page.mouse.dblclick(point.x,point.y);
  await expect.poll(() => page.evaluate(() => viewer.transition === null)).toBe(true);
  const result = await page.evaluate(anchor => ({
    distance:viewer.camera.position.distanceTo(new THREE.Vector3(...anchor)),
    drift:viewer.controls.target.distanceTo(new THREE.Vector3(...anchor)),
    orbit:viewer.controls.touches.ONE === THREE.TOUCH.ROTATE,
    picks:window.picks,
  }), point.anchor);
  expect(result.drift).toBeLessThan(.001);
  expect(result.distance).toBeCloseTo(point.distance * .45, 4);
  expect(result.orbit).toBe(true);
  expect(result.picks).toEqual([]);
  // The hit is the new orbit pivot at the centre of the canvas.
  await page.mouse.click(400,300);
  await expect.poll(() => page.evaluate(() => window.picks)).toEqual(['MAR']);
});

test('a label can start a drag while a stationary label tap activates exactly once',async({page})=>{
  await openFixture(page);
  const before=await page.evaluate(()=>viewer.controls.getAzimuthalAngle());
  await page.mouse.move(440,240);await page.mouse.down();await page.mouse.move(550,300,{steps:10});await page.mouse.up();
  const drag=await page.evaluate(()=>({azimuth:viewer.controls.getAzimuthalAngle(),clicks:labelClicks}));
  expect(Math.abs(drag.azimuth-before)).toBeGreaterThan(.1);expect(drag.clicks).toBe(0);
  await page.locator('#labels button').click();
  expect(await page.evaluate(()=>labelClicks)).toBe(1);
  await page.locator('#labels button').focus();await page.keyboard.press('Enter');
  expect(await page.evaluate(()=>labelClicks)).toBe(2);
  await save('label-gestures',{before,drag,stationaryAndKeyboardClicks:2});
});

test('exterior navigation stays above ground and interior navigation keeps its full range',async({page})=>{
  await openFixture(page);
  const result=await page.evaluate(()=>{
    viewer.camera.position.set(0,-8,20);viewer.controls.target.set(0,4,0);viewer.tick(performance.now());cancelAnimationFrame(viewer.frame);
    const exterior={height:viewer.camera.position.y,targetHeight:viewer.controls.target.y,polar:viewer.controls.getPolarAngle()};
    viewer.mode='interior';viewer.camera.position.set(0,-8,20);viewer.tick(performance.now());cancelAnimationFrame(viewer.frame);
    return{exterior,interiorHeight:viewer.camera.position.y};
  });
  expect(result.exterior.height).toBeCloseTo(.25,7);expect(result.exterior.targetHeight).toBe(4);
  expect(result.exterior.polar).toBeGreaterThan(Math.PI/2);expect(result.interiorHeight).toBeLessThan(0);
  await save('ground-clearance',result);
});

test('two-finger pinch starts from the real surface depth and cancels a label tap',async({page})=>{
  await openFixture(page);
  const result=await page.evaluate(()=>{
    // Synthetic touch identifiers do not belong to the OS pointer registry.
    viewer.canvas.setPointerCapture=()=>{};viewer.canvas.releasePointerCapture=()=>{};
    const projection=new THREE.Vector3(6,7,48.5).project(viewer.camera);
    const x=Math.round((projection.x+1)*400),y=Math.round((1-projection.y)*300);
    const anchor=viewer.surfaceAt({clientX:x,clientY:y}).point.clone();
    const before=viewer.camera.position.distanceTo(anchor),initialOrbitRadius=viewer.camera.position.distanceTo(viewer.controls.target);
    let queries=0;const surface=viewer.surfaceAt.bind(viewer);viewer.surfaceAt=event=>{queries++;return surface(event);};
    const pointer=(type,id,px)=>viewer.canvas.dispatchEvent(new PointerEvent(type,{pointerId:id,pointerType:'touch',isPrimary:id===1,button:0,buttons:type==='pointerup'?0:1,clientX:px,clientY:y,bubbles:true}));
    pointer('pointerdown',1,x-30);pointer('pointerdown',2,x+30);
    const fittedRadius=viewer.camera.position.distanceTo(viewer.controls.target);
    pointer('pointermove',1,x-45);pointer('pointermove',2,x+45);
    pointer('pointerup',1,x-45);pointer('pointerup',2,x+45);
    return{before,initialOrbitRadius,fittedRadius,after:viewer.camera.position.distanceTo(anchor),queries,remainingTouches:viewer.zoomTouches.size,labelClicks};
  });
  expect(result.fittedRadius).toBeCloseTo(result.before,5);expect(result.fittedRadius).toBeLessThan(result.initialOrbitRadius*.4);
  expect(result.after).toBeLessThan(result.before*.8);expect(result.queries).toBe(1);expect(result.remainingTouches).toBe(0);expect(result.labelClicks).toBe(0);
  await save('touch-pinch',result);
});

test('surface anchoring skips hidden meshes and clipped front intersections',async({page})=>{
  await openFixture(page);
  const result=await page.evaluate(()=>{
    const root=viewer.groups.get('MAR');const front=root.children[0];
    const hiddenParent=new THREE.Group();hiddenParent.visible=false;
    const hidden=front.clone();hidden.position.z+=5;hiddenParent.add(hidden);root.add(hiddenParent);
    const back=front.clone();back.position.z-=6;root.add(back);root.updateMatrixWorld(true);
    const projected=front.position.clone().project(viewer.camera),event={clientX:(projected.x+1)*400,clientY:(1-projected.y)*300};
    const visibleHit=viewer.surfaceAt(event);
    // Keep the far half-space. Nearer intersections on the front mesh are cut.
    viewer.renderer.clippingPlanes=[new THREE.Plane(new THREE.Vector3(0,0,-1),44)];
    const clippedHit=viewer.surfaceAt(event);
    return{visibleWasFront:visibleHit.object===front,clippedWasBack:clippedHit.object===back};
  });
  expect(result).toEqual({visibleWasFront:true,clippedWasBack:true});await save('surface-visibility',result);
});

test('a pinch ending on a map label preserves the next single-finger orbit', async ({page, browserName}) => {
  test.skip(browserName !== 'chromium', 'Multiple native touch contacts require the DevTools input protocol.');
  await openFixture(page);
  await page.evaluate(() => {
    document.querySelector('#labels button').style.touchAction = 'none';
    const prepare = viewer.prepareSurfaceZoom.bind(viewer);
    window.pinchStarts = 0;
    viewer.prepareSurfaceZoom = event => {
      window.pinchStarts++;
      return prepare(event);
    };
  });
  // Dispatch through the browser so the second finger gets implicit button
  // capture. DOM-synthesised events miss that part of the gesture.
  const session = await page.context().newCDPSession(page);
  const touch = (type, ...positions) => session.send('Input.dispatchTouchEvent', {
    type, touchPoints:positions.map((x, i) => ({x, y:238, id:i + 1})),
  });
  try {
    for (const [index, end] of ['touchEnd', 'touchCancel'].entries()) {
      await touch('touchStart', 350);
      await touch('touchStart', 350, 450);
      await touch('touchMove', 335, 465);
      await touch(end);
      expect(await page.evaluate(() => viewer.zoomTouches.size)).toBe(0);
      const before = await page.evaluate(() => viewer.controls.getAzimuthalAngle());
      await touch('touchStart', 290);
      await touch('touchMove', 260);
      await touch('touchEnd');
      expect(await page.evaluate(() => viewer.controls.getAzimuthalAngle())).not.toBeCloseTo(before, 5);
      expect(await page.evaluate(() => [pinchStarts, labelClicks, viewer.zoomTouches.size])).toEqual([index + 1, 0, 0]);
    }
  } finally {
    await session.detach();
  }
});

test('the background index keeps clipped ray hits and the original draw buffers', async ({page}) => {
  await openFixture(page);
  await page.evaluate(() => {
    const group = viewer.groups.get('MAR');
    const mesh = group.children[0];
    mesh.geometry.dispose();
    mesh.geometry = new THREE.BoxGeometry(5, 10, 3, 81, 80, 1);
    mesh.geometry.clearGroups();
    mesh.material.side = THREE.DoubleSide;
    const {geometry} = mesh;
    const position = geometry.getAttribute('position');
    const index = geometry.index;
    const originalPosition = position.array.slice();
    const originalIndex = index.array.slice();
    const projected = mesh.position.clone().project(viewer.camera);
    const event = {clientX: (projected.x + 1) * 400, clientY: (1 - projected.y) * 300};
    const pick = () => {
      const hit = viewer.surfaceAt(event);
      return {mesh: hit.object === mesh, face: hit.faceIndex, point: hit.point.toArray()};
    };
    const front = pick();
    viewer.renderer.clippingPlanes = [new THREE.Plane(new THREE.Vector3(0, 0, -1), 47)];
    const back = pick();
    window.surfaceCheck = {geometry, position, index, originalPosition, originalIndex, pick, front, back};
  });
  await page.waitForFunction(() => viewer.surfaceRaycasts.indices.has(window.surfaceCheck.geometry));
  const result = await page.evaluate(() => {
    const {geometry, position, index, originalPosition, originalIndex, pick, front, back} = window.surfaceCheck;
    const accelerated = pick();
    const sameBuffers = position === geometry.getAttribute('position') && index === geometry.index &&
      originalPosition.every((value, idx) => value === position.array[idx]) &&
      originalIndex.every((value, idx) => value === index.array[idx]);
    geometry.dispose();
    return {front, back, accelerated, sameBuffers, removed: !viewer.surfaceRaycasts.indices.has(geometry)};
  });
  expect(result.front.mesh && result.back.mesh).toBe(true);
  expect(result.front.point[2]).toBeGreaterThan(47);
  expect(result.back.point[2]).toBeLessThan(47);
  expect(result.accelerated).toEqual(result.back);
  expect(result.sameBuffers && result.removed).toBe(true);
});

test('production uses one gesture vocabulary across overview and selection',async({page})=>{
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/`);
  const canvas=page.locator('canvas');
  await expect(canvas).toHaveAttribute('data-ready','true',{timeout:30000});
  await expect(canvas).toHaveAttribute('aria-label',/拖动旋转/);
  await expect(page.locator('#pan-toggle,#rotate-toggle')).toHaveCount(0);
  await page.locator('#building-list').getByRole('button',{name:'MAR Marshall Building',exact:true}).click();
  await expect(page).toHaveURL(/#MAR$/);
  await expect(canvas).toHaveAttribute('data-detail-ready','exterior-MAR',{timeout:30000});
  await expect(canvas).toHaveAttribute('aria-label',/拖动旋转/);
  await page.locator('#overview').click();
  await expect(page).not.toHaveURL(/#MAR$/);
  await page.setViewportSize({width:390,height:844});
  const bounds=await page.locator('.map-toolbar').boundingBox();
  expect(bounds.x).toBeGreaterThanOrEqual(0);expect(bounds.x+bounds.width).toBeLessThanOrEqual(390);
  const buttons=await page.locator('.map-toolbar button').evaluateAll(elements=>elements.map(button=>{const r=button.getBoundingClientRect();return{left:r.left,right:r.right};}));
  for(let i=1;i<buttons.length;i++)expect(buttons[i].left-buttons[i-1].right).toBeGreaterThanOrEqual(4);
  expect(errors).toEqual([]);await save('production-ui',{mobileToolbar:bounds,buttons,errors});
  await page.screenshot({path:'result/web/navigation250/mobile-controls.png'});
});

test.afterEach(async({page})=>{await page.evaluate(()=>window.viewer?.dispose());});
