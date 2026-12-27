import {test,expect} from '@playwright/test';
import {createServer} from 'vite';
import {mkdir,writeFile} from 'node:fs/promises';

test('sky keeps its upper hemisphere upright and uses neutral distance below the horizon',async({page})=>{
  const server=await createServer({logLevel:'error',server:{host:'127.0.0.1',port:0}});
  try{
    await server.listen();await page.route('**/__sky249',route=>route.fulfill({contentType:'text/html',body:'<!doctype html><body style="margin:0">'}));
    await page.route('**/environment/daylight-1k.hdr',route=>route.fulfill({status:503}));
    await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__sky249`);
    const proof=await page.evaluate(async()=>{
      const {THREE}=await import('/tests/interaction239-fixture.js');
      const {createSkySurround,loadOutdoorEnvironment}=await import('/src/outdoor-environment.js');
      const {applySurfaceDetail}=await import('/src/surface-materials.js');
      const data=new Uint8Array(8*8*4);
      for(let row=0;row<8;row++)for(let col=0;col<8;col++){const i=(row*8+col)*4;data[i]=row<4?255:0;data[i+2]=row>=4?255:0;data[i+3]=255;}
      const texture=new THREE.DataTexture(data,8,8);texture.needsUpdate=true;
      const scene=new THREE.Scene(),sky=createSkySurround(texture);scene.add(sky);
      const camera=new THREE.PerspectiveCamera(30,1,.1,100),renderer=new THREE.WebGLRenderer();renderer.setSize(128,128);document.body.append(renderer.domElement);
      const pixels=new Uint8Array(4),samples=[];
      for(const elevation of [30,-10,-45]){const angle=elevation*Math.PI/180;camera.lookAt(0,Math.sin(angle),-Math.cos(angle));renderer.render(scene,camera);const gl=renderer.getContext();gl.readPixels(64,64,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixels);samples.push({elevation,rgb:[...pixels].slice(0,3)});}

      // Aim at a clear patch across the actual photo's longitude seam.
      // The one-pixel offset puts it inside a derivative pair, not between pairs.
      const viewer={renderer,canvas:renderer.domElement,skySurround:sky,
        loadController:new AbortController(),renderPipeline:{resetHistory(){}}};
      await loadOutdoorEnvironment(viewer);
      const photo=viewer.skyBackdrop;
      const wrapsLongitude=photo.wrapS===THREE.RepeatWrapping && photo.wrapT===THREE.ClampToEdgeWrapping;
      const angle=THREE.MathUtils.degToRad(40);
      const seam=new THREE.Vector3(-Math.cos(angle),Math.sin(angle),0)
        .applyMatrix3(sky.material.uniforms.rotation.value.clone().transpose());
      const gl=renderer.getContext();
      camera.setViewOffset(128,128,1,1,128,128);
      const seamSamples=[0,Math.PI/2].map(roll=>{
        camera.lookAt(seam);
        camera.rotateZ(roll);
        renderer.render(scene,camera);
        const patch=new Uint8Array(8*8*4);
        gl.readPixels(60,60,8,8,gl.RGBA,gl.UNSIGNED_BYTE,patch);
        const ranges=[0,1,2].map(channel=>{
          const values=patch.filter((_,i)=>i%4===channel);
          return [Math.min(...values),Math.max(...values)];
        });
        return {roll,ranges};
      });
      camera.clearViewOffset();
      sky.material.uniforms.sky.value=texture;
      photo.dispose();
      photo.image.close();
      sky.material.uniforms.photoStrength.value=0;
      const ground=new THREE.Mesh(new THREE.PlaneGeometry(725,790),
        new THREE.MeshStandardMaterial({name:'Pale campus paving',color:0x797970}));
      ground.position.set(-12.5,-.05,-20);
      ground.rotation.x=-Math.PI/2;
      applySurfaceDetail(ground.material);
      scene.add(ground,new THREE.AmbientLight(0xffffff,1.6));
      renderer.toneMapping=THREE.ACESFilmicToneMapping;
      camera.far=1000;
      camera.updateProjectionMatrix();
      camera.position.set(280,80,0);
      camera.lookAt(350,-.05,0);
      renderer.render(scene,camera);
      const edge=[62,66].map(y=>{
        gl.readPixels(64,y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
        return [...pixels].slice(0,3);
      });
      const runnable=renderer.info.programs.every(p=>p.diagnostics?.runnable!==false);
      renderer.dispose();sky.geometry.dispose();sky.material.dispose();texture.dispose();
      ground.geometry.dispose();ground.material.dispose();
      return {samples,edge,runnable,wrapsLongitude,seamSamples};
    });
    expect(proof.runnable).toBe(true);const upper=proof.samples[0].rgb;expect(upper[2]).toBeGreaterThan(250);expect(upper[0]).toBeLessThan(3);
    for(const {rgb} of proof.samples.slice(1)){expect(Math.max(...rgb)-Math.min(...rgb)).toBeLessThan(30);expect(Math.min(...rgb)).toBeGreaterThan(150);}
    expect(Math.max(...proof.edge[0].map((value,i)=>Math.abs(value-proof.edge[1][i])))).toBeLessThanOrEqual(3);
    expect(proof.wrapsLongitude).toBe(true);
    for(const {roll,ranges} of proof.seamSamples){
      expect(ranges[2][0]-ranges[0][1]).toBeGreaterThan(40);
      for(const [low,high] of ranges)expect(high-low,`sky seam at roll ${roll}`).toBeLessThan(15);
    }
    await mkdir('result/web/release296',{recursive:true});await writeFile('result/web/release296/horizon-colour-check.json',JSON.stringify(proof,null,2)+'\n');
  }finally{await server.close();}
});
