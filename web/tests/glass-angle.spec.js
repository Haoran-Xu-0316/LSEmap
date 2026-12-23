import {test,expect} from '@playwright/test';
import {createServer} from 'vite';
import * as THREE from 'three';
import {prepareGlazingSides, refineMaterialFinish} from '../src/surface-materials.js';

test('transparent glazing retains recorded alpha and avoids a second face pass',()=>{
 const pane=new THREE.MeshStandardMaterial({color:0x728a8b,opacity:.3,transparent:true,side:THREE.DoubleSide});
 pane.name='Facade_glass';refineMaterialFinish(pane);
 expect(pane.opacity).toBe(.3);expect(pane.depthWrite).toBe(false);expect(pane.forceSinglePass).toBe(true);
 const hook=pane.onBeforeCompile,key=pane.customProgramCacheKey();refineMaterialFinish(pane);
 expect(pane.onBeforeCompile).toBe(hook);expect(pane.customProgramCacheKey()).toBe(key);
 const opaque=new THREE.MeshStandardMaterial({opacity:1});opaque.name='opaque_glazing';
 const originalHook=opaque.onBeforeCompile;refineMaterialFinish(opaque);
 expect(opaque.transparent).toBe(false);expect(opaque.onBeforeCompile).toBe(originalHook);
});

test('Pankhurst fixed glass and revolving leaves preserve the combined entrance tint', () => {
  for (const kind of ['', 'DETAIL_']) {
    const panes = ['', 'GLASS181_shell_'].map(shell => {
      const name = `WEB_${kind}${shell}PAN166_entry_reflective_clear_glass`;
      const pane = new THREE.MeshStandardMaterial({ name, transparent: true, opacity: .32 });
      pane.userData.webSurfaceRole = 'glazing';
      pane.userData.webClosedGlazing = Boolean(shell);
      prepareGlazingSides(pane);
      refineMaterialFinish(pane);
      const opacity = pane.opacity;
      refineMaterialFinish(pane);
      expect(pane.opacity).toBe(opacity);
      expect(pane.side).toBe(shell ? THREE.FrontSide : THREE.DoubleSide);
      expect(pane.forceSinglePass).toBe(true);
      return pane;
    });
    const transmission = panes.reduce((light, pane) => light * (1 - pane.opacity), 1);
    expect(1 - transmission).toBeCloseTo(.32, 6);
    panes.forEach(pane => pane.dispose());
  }
});

test('Pankhurst foyer shading stays out of teaching rooms and lit fixtures', () => {
  for (const [front, lit, shaded] of [[null, false, false], [{}, true, false], [{}, false, true]]) {
    const wall = new THREE.MeshStandardMaterial({ name: 'WEB_DETAIL_PAN201_R226_cabinet' });
    wall.userData.webEmission = lit;
    refineMaterialFinish(wall, null, front);
    const shader = { uniforms: {}, fragmentShader: '#include <opaque_fragment>' };
    wall.onBeforeCompile(shader);
    expect(Boolean(shader.uniforms.doorPlane)).toBe(shaded);
    if (shaded) {
      // The glass is at local depth -0.125m. The reception is 4.2m behind it.
      const { x, y, z } = shader.uniforms.doorPlane.value;
      const depth = d => z - (x * (69.5857544 + .98533 * d) + y * (60.0455246 - .17066 * d));
      expect(depth(-.125)).toBeCloseTo(0, 2);
      expect(depth(-4.32)).toBeCloseTo(4.195, 2);
    }
    wall.dispose();
  }
});

test('Connaught lobby shares finishes but uses its own daylight opening', () => {
  for (const prefix of ['WEB_', 'WEB_DETAIL_']) {
    for (const finish of ['CON_NEXT_CON_V68_wall', 'CON_V68_floor', 'PAN201_R226_cushion', 'OLD174_foyer_red']) {
      const surface = new THREE.MeshStandardMaterial({ name: prefix + finish });
      refineMaterialFinish(surface, null, { code: 'CON' });
      const shader = { uniforms: {}, fragmentShader: '#include <opaque_fragment>' };
      surface.onBeforeCompile(shader);
      const { x, y, z } = shader.uniforms.doorPlane.value;
      const depth = d => z - (x * (-16.178358 + .16681 * d) + y * (130.222015 + .985989 * d));
      expect(depth(0)).toBeCloseTo(0, 2);
      expect(depth(-5.204)).toBeCloseTo(5.204, 2);
      surface.dispose();
    }
  }
});

test('production glass shader stays clear face-on and reflects more at grazing angles',async({page})=>{
 const html=`<link rel="icon" type="image/svg+xml" href="/favicon.svg"><script type="module">
 import * as THREE from '/@fs/${process.cwd()}/node_modules/three/build/three.module.js';
 import {refineMaterialFinish} from '/src/surface-materials.js';
 const renderer=new THREE.WebGLRenderer({alpha:true});renderer.setSize(128,128);renderer.setClearColor(0,0);
 const scene=new THREE.Scene();scene.add(new THREE.AmbientLight(0xffffff,1));
 const camera=new THREE.PerspectiveCamera(35,1,.1,10);camera.position.z=3;
 const material=new THREE.MeshStandardMaterial({color:0x728a8b,opacity:.3,transparent:true,side:THREE.DoubleSide});material.name='probe_glass';
 const pane=new THREE.Mesh(new THREE.PlaneGeometry(2,2),material);scene.add(pane);
 const target=new THREE.WebGLRenderTarget(128,128);renderer.setRenderTarget(target);
 const sample=angle=>{pane.rotation.y=angle;renderer.render(scene,camera);const pixel=new Uint8Array(4);renderer.readRenderTargetPixels(target,64,64,1,1,pixel);return {alpha:pixel[3]/255,calls:renderer.info.render.calls};};
 const before=sample(0);refineMaterialFinish(material);const facing=sample(0),grazing=sample(THREE.MathUtils.degToRad(80));
 window.proof={before,facing,grazing,programsReady:renderer.info.programs.every(p=>p.diagnostics?.runnable!==false)};
 pane.geometry.dispose();material.dispose();target.dispose();renderer.dispose();
 </script>`;
 const server=await createServer({server:{host:'127.0.0.1',port:0},logLevel:'error',plugins:[{name:'private-glass-check',configureServer(s){s.middlewares.use('/__glass-check',(_,res)=>{res.setHeader('Content-Type','text/html');res.end(html);});}}]});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 try{
  await server.listen();await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__glass-check`);
  await page.waitForFunction(()=>window.proof,null,{timeout:20000});const proof=await page.evaluate(()=>window.proof);
  expect(errors).toEqual([]);expect(proof.programsReady).toBe(true);
  expect(proof.facing.alpha).toBeCloseTo(.3,1);expect(proof.grazing.alpha).toBeGreaterThan(proof.facing.alpha+.2);
  expect(proof.before.calls).toBe(2);expect(proof.facing.calls).toBe(1);
 }finally{await server.close();}
});
