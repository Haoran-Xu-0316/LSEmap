import {test,expect} from '@playwright/test';
import {createServer} from 'vite';
import {mkdir, writeFile} from 'node:fs/promises';

test.beforeAll(() => mkdir('result/web/overview-stability', {recursive:true}));

async function pageFor(page,script){
 const server=await createServer({server:{host:'127.0.0.1',port:0},logLevel:'error',plugins:[{name:'overview-stability',configureServer(s){s.middlewares.use('/__stability',(_,res)=>{res.setHeader('Content-Type','text/html');res.end(`<!doctype html><style>body{margin:0}#stage{width:960px;height:768px}#labels{display:none}</style><div id="stage"></div><div id="labels"></div><script type="module">${script}</script>`);});}}]});
 await server.listen();await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__stability`);return server;
}

test('subpixel facade edges vary less with filtered output and preserve flat colors',async({page})=>{
 test.setTimeout(30000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const server=await pageFor(page,`
 import * as THREE from '/@fs/${process.cwd()}/node_modules/three/build/three.module.js';
 import {createRenderPipeline} from '/src/rendering-quality.js';
 const renderer=new THREE.WebGLRenderer({antialias:false});renderer.setPixelRatio(1.5);renderer.setSize(480,320);renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.setClearColor(0xe9e8e3);document.querySelector('#stage').append(renderer.domElement);
 const scene=new THREE.Scene(),camera=new THREE.OrthographicCamera(-6,6,4,-4,.1,20);camera.position.z=10;
 const geometry=new THREE.BoxGeometry(.022,6,.08),material=new THREE.MeshBasicMaterial({color:0x243541});
 const grid=new THREE.InstancedMesh(geometry,material,45),matrix=new THREE.Matrix4(),rotation=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,0,1),.18);
 for(let i=0;i<45;i++){matrix.compose(new THREE.Vector3(-5.5+i*.25,0,0),rotation,new THREE.Vector3(1,1,1));grid.setMatrixAt(i,matrix);}scene.add(grid);
 const pipeline=createRenderPipeline(renderer,scene,camera);pipeline.resize(480,320);
 const gl=renderer.getContext(),read=()=>{const a=new Uint8Array(720*480*4);gl.readPixels(0,0,720,480,gl.RGBA,gl.UNSIGNED_BYTE,a);return a;};
 const raw=[],filtered=[];
 for(const x of [0,.004,.008,.012]){camera.position.x=x;camera.updateMatrixWorld();renderer.setRenderTarget(null);renderer.render(scene,camera);raw.push(read());pipeline.render();filtered.push(read());}
 // RMS measures visible jump amplitude; absolute displacement also includes normal edge motion.
 const delta=frames=>{let sum=0,squares=0;for(let f=1;f<frames.length;f++)for(let i=0;i<frames[f].length;i+=4)for(let c=0;c<3;c++){const difference=frames[f][i+c]-frames[f-1][i+c];sum+=Math.abs(difference);squares+=difference*difference;}const count=frames[0].length*.75*(frames.length-1);return {meanAbsolute:sum/count,rms:Math.sqrt(squares/count)};};
 const rawDelta=delta(raw),filteredDelta=delta(filtered),backgroundRaw=Array.from(raw[0].slice(0,3)),backgroundFiltered=Array.from(filtered[0].slice(0,3));
 let disposed=0;for(const target of [pipeline.composer.renderTarget1,pipeline.composer.renderTarget2])target.addEventListener('dispose',()=>disposed++);pipeline.dispose();geometry.dispose();material.dispose();renderer.dispose();
 window.proof={rawDelta,filteredDelta,ratio:filteredDelta.rms/rawDelta.rms,backgroundRaw,backgroundFiltered,disposed};
 `);
 try{
  await page.waitForFunction(()=>window.proof,null,{timeout:15000});const proof=await page.evaluate(()=>window.proof);
  expect(errors).toEqual([]);
  expect(proof.rawDelta.rms).toBeGreaterThan(.1);expect(proof.ratio).toBeLessThan(.9);expect(proof.backgroundFiltered).toEqual(proof.backgroundRaw);expect(proof.disposed).toBe(2);
  await writeFile('result/web/overview-stability/edge-verification.json',JSON.stringify(proof,null,2)+'\n');
 }finally{await server.close();}
});

test('desktop motion preserves composer pixels while skipping redundant full-screen copies', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const server = await pageFor(page, `
    import * as THREE from '/@fs/${process.cwd()}/node_modules/three/build/three.module.js';
    import { createRenderPipeline } from '/src/rendering-quality.js';
    const renderer = new THREE.WebGLRenderer({ alpha: true, logarithmicDepthBuffer: true });
    renderer.setPixelRatio(1.5);
    renderer.setSize(800, 480);
    renderer.setClearColor(0xe9e8e3, 0.75);
    renderer.toneMapping = THREE.NeutralToneMapping;
    renderer.toneMappingExposure = 0.9;
    const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(38, 800 / 480, 0.02, 6000);
    camera.position.z = 10;
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(3, 3, 1), new THREE.MeshBasicMaterial({ color: 0x243541 }));
    mesh.rotation.z = 0.18;
    scene.add(mesh);
    const reference = createRenderPipeline(renderer, scene, camera);
    const motion = createRenderPipeline(renderer, scene, camera);
    for (const pipeline of [reference, motion]) pipeline.resize(800, 480);
    // Omit the motion hint to run the standard composer at the same sample count.
    reference.scenePass.sampleLevel = 0;
    const gl = renderer.getContext(), { width, height } = renderer.domElement;
    const draw = renderer.render.bind(renderer);
    let scenes, passes;
    renderer.render = (object, view) => {
      if (object === scene) scenes++; else passes++;
      return draw(object, view);
    };
    const capture = (pipeline, options) => {
      scenes = passes = 0;
      pipeline.render(options);
      const pixels = new Uint8Array(width * height * 4);
      gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      return pixels;
    };
    const frames = [];
    for (const [time, stabilize] of [[1000, true], [1016, true], [1300, true], [1316, false]]) {
      camera.position.x += 0.02;
      const expected = capture(reference, { time, stabilize });
      const actual = capture(motion, { time, stabilize, moving: true });
      const weight = stabilize ? motion.temporalPass.uniforms.historyWeight.value : null;
      const foreground = actual[4 * (width * (height / 2) + width / 2)] < actual[0];
      frames.push({ scenes, passes, weight, foreground, equal: actual.every((value, i) => value === expected[i]) });
    }
    window.proof = { width, height, frames, error: gl.getError() };
    reference.dispose(); motion.dispose(); mesh.geometry.dispose(); mesh.material.dispose(); renderer.dispose();
  `);
  try {
    await page.waitForFunction(() => window.proof);
    expect(errors).toEqual([]);
    expect(await page.evaluate(() => window.proof)).toEqual({
      width: 1200, height: 720, error: 0,
      frames: [0, 0.7, 0, null].map(weight => ({
        scenes: 1, passes: weight === null ? 2 : 3, weight, foreground: true, equal: true,
      })),
    });
  } finally { await server.close(); }
});

test('only sustained slow overview drags use smaller targets and the final still is unchanged', async ({page}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const server = await pageFor(page, `
    import * as THREE from '/@fs/${process.cwd()}/node_modules/three/build/three.module.js';
    import { createRenderPipeline } from '/src/rendering-quality.js';
    const renderer = new THREE.WebGLRenderer({logarithmicDepthBuffer:true});
    renderer.setPixelRatio(1.5);
    renderer.setSize(1128, 900);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, 1128 / 900, .02, 6000);
    camera.position.z = 8;
    const box = new THREE.Mesh(new THREE.BoxGeometry(3, 3, 1), new THREE.MeshBasicMaterial({color:0x912812}));
    box.rotation.z = .22;
    scene.add(box);
    const pipeline = createRenderPipeline(renderer, scene, camera);
    const gl = renderer.getContext();
    const {temporalPass: history, antialiasPass: aa} = pipeline;
    pipeline.resize(1128,900);
    function still() {
      for (let i = 0; i < 4; i++)
        pipeline.render({moving:false, progressive:true, restart:i === 0});
      const pixels = new Uint8Array(800 * 400 * 4);
      gl.readPixels(700, 600, 800, 400, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      return pixels;
    }
    const original = still();
    let time = 100;
    function drag(step, orbit = true) {
      time += step;
      pipeline.render({moving:true, orbit, time});
      return history.size.toArray();
    }
    drag(300);
    for (let i = 0; i < 7; i++) drag(17);
    const fast = drag(40);
    for (let i = 0; i < 8; i++) drag(34);
    const cut = history.uniforms.historyWeight.value;
    const reduced = drag(16);
    const depth = history.uniforms.currentDepth.value.image;
    const weight = history.uniforms.historyWeight.value;
    const canvas = [gl.drawingBufferWidth,gl.drawingBufferHeight];
    const recovered = still();
    const equal = recovered.every((value, i) => value === original[i]);
    const close = drag(16,false);
    const resume = drag(13000);
    const filter = aa.uniforms.resolution.value.toArray();
    const error = gl.getError();
    window.proof = {fast,reduced,cut,weight,depth:[depth.width,depth.height],canvas,equal,close,resume,filter,error};
    pipeline.dispose();box.geometry.dispose();box.material.dispose();renderer.dispose();
  `);
  try {
    await page.waitForFunction(() => window.proof);
    expect(errors).toEqual([]);
    const full = [1692,1350];
    expect(await page.evaluate(() => window.proof)).toEqual({
      fast:full, reduced:[1269,1013], cut:0, weight:.7, depth:[1269,1013],
      canvas:full, equal:true, close:full, resume:full, filter:[1/1692,1/1350], error:0,
    });
  } finally { await server.close(); }
});

test('a distant orbit substitutes cached exteriors only during drawing, including a failed frame', async ({page}) => {
  const server = await pageFor(page, `
    import {CampusViewer} from '/src/viewer.js';
    const catalogue = await (await fetch('/models/catalogue.json')).json();
    const viewer = new CampusViewer(document.querySelector('#stage'), document.querySelector('#labels'),
      catalogue.buildings, () => {}, () => {}, () => {}, catalogue.sourceModelSha256);
    const url = '/src/campus-low-bandwidth.glb';
    const bytes = await (await fetch(url)).arrayBuffer();
    await viewer.load(undefined,{startupDownload:{navigationUrl:url, promise:Promise.resolve({url,bytes})}});
    const saw = catalogue.buildings.find(b => b.code === 'SAW');
    viewer.select(saw);
    await viewer.upgradeModel(saw,'exterior');
    viewer.home(false);
    window.viewer = viewer;
  `);
  try {
    await page.waitForFunction(() => window.viewer, null, {timeout:60000});
    const result = await page.evaluate(() => {
      const base = viewer.groups.get('SAW'), detail = viewer.exteriors.get('SAW');
      const visibility = () => [base.visible,detail.visible];
      const observations = [], orbit = [];
      const frame = (fail = false) => {
        viewer.needsRender = true;
        viewer.renderPipeline.render = options => {
          observations.push(visibility());
          orbit.push(options.orbit);
          if (fail) throw Error('interrupted');
        };
        viewer.drawFrame(performance.now());
      };
      try {
        viewer.interacting = true;
        frame();
        const afterDrag = visibility();
        try { frame(true); } catch (error) { if (error.message !== 'interrupted') throw error; }
        const afterError = visibility();
        viewer.interacting = false;
        viewer.lastNavigationAt = -Infinity;
        frame();
        // A pivot across the campus must not swap a building beside the eye.
        viewer.interacting = true;
        const near = viewer.exteriorFrames.get('SAW').bounds.max.clone().addScalar(5);
        const far = near.clone(); far.z -= 220;
        viewer.moveCamera(near,far,false);
        frame();
        return {observations, orbit, afterDrag, afterError, cached:viewer.exteriors.get('SAW') === detail};
      } finally { viewer.dispose(); }
    });
    expect(result).toEqual({observations:[[true,false],[true,false],[false,true],[false,true]],
      orbit:[true,true,false,true], afterDrag:[false,true], afterError:[false,true], cached:true});
  } finally { await server.close(); }
});

test('campus gestures keep a stable raster grid and resize updates the filter',async({page})=>{
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const server=await pageFor(page,`
 import {CampusViewer} from '/src/viewer.js';
 const catalogue=await(await fetch('/models/catalogue.json')).json();
 const viewer=new CampusViewer(document.querySelector('#stage'),document.querySelector('#labels'),catalogue.buildings,()=>{},()=>{throw Error('Context lost')},()=>{},catalogue.sourceModelSha256);await viewer.load();window.viewer=viewer;window.ready=true;
 `);
 try{
  await page.waitForFunction(()=>window.ready,null,{timeout:60000});
  const before=await page.evaluate(()=>({width:viewer.canvas.width,height:viewer.canvas.height,ratio:viewer.renderer.getPixelRatio()}));
  const canvas=page.locator('canvas'),bounds=await canvas.boundingBox();await page.mouse.move(bounds.x+bounds.width*.55,bounds.y+bounds.height*.55);await page.mouse.down();await page.mouse.move(bounds.x+bounds.width*.55+50,bounds.y+bounds.height*.55+15,{steps:8});
  const during=await page.evaluate(()=>({width:viewer.canvas.width,height:viewer.canvas.height,ratio:viewer.renderer.getPixelRatio()}));await page.mouse.up();await page.waitForTimeout(400);
  const after=await page.evaluate(()=>({width:viewer.canvas.width,height:viewer.canvas.height,ratio:viewer.renderer.getPixelRatio()}));expect(during).toEqual(before);expect(after).toEqual(before);
  const resized=await page.evaluate(()=>{viewer.container.style.width='390px';viewer.container.style.height='700px';viewer.resize();return {width:viewer.canvas.width,height:viewer.canvas.height,resolution:viewer.renderPipeline.antialiasPass.uniforms.resolution.value.toArray()};});
  expect(resized.resolution[0]).toBeCloseTo(1/resized.width,8);expect(resized.resolution[1]).toBeCloseTo(1/resized.height,8);
  await page.evaluate(()=>{viewer.container.style.width='960px';viewer.container.style.height='768px';viewer.resize();viewer.home();});await page.waitForTimeout(1100);await canvas.screenshot({path:'result/web/overview-stability/overview.png'});
  await page.evaluate(()=>viewer.dispose());expect(errors).toEqual([]);
  await writeFile('result/web/overview-stability/gesture-verification.json',JSON.stringify({before,during,after,resized,errors},null,2)+'\n');
 }finally{await server.close();}
});
