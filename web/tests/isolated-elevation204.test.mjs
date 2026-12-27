import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {LocalSceneContext, prepareStreetMargin} from '../src/scene-context.js';
import {installOutdoorBackdrop, outdoorSkyVisible} from '../src/outdoor-environment.js';

test('isolated frontal elevations retain neutral ground while outdoor street views reveal the sky',()=>{
 assert.equal(outdoorSkyVisible('campus',-.08,true,true),false);
 assert.equal(outdoorSkyVisible('campus',.3,false,true),false);
 assert.equal(outdoorSkyVisible('campus',-.08,false,false),true);
 assert.equal(outdoorSkyVisible('detail',-.08,false,false),true);
 assert.equal(outdoorSkyVisible('interior',.3,true,false),false);
});

test('the street margin follows the active crop without changing the campus or close-up views', async () => {
  const material = new THREE.MeshStandardMaterial({name:'Road asphalt'});
  const street = new THREE.Mesh(new THREE.PlaneGeometry(150,150), material);
  street.rotation.x = -Math.PI / 2;
  street.updateMatrixWorld();
  const localContext = new LocalSceneContext([street]);
  const viewer = {
    scene:new THREE.Scene(), camera:new THREE.PerspectiveCamera(), controls:{target:new THREE.Vector3()},
    localContext, mode:'campus', activeCode:'OLD', contextVisible:false,
  };
  const sky = installOutdoorBackdrop(viewer);
  const bounds = new THREE.Box3(new THREE.Vector3(-3,0,-2), new THREE.Vector3(4,10,2));
  const empty = [0,0,0,0];
  const projection = () => {
    viewer.scene.onBeforeRender();
    return viewer.streetBounds.toArray();
  };
  try {
    const shader = {uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <colorspace_fragment>'};
    const finish = {value:1};
    material.onBeforeCompile = shader => { shader.uniforms.finish = finish; };
    prepareStreetMargin(material,viewer.streetBounds,viewer.scene.background);
    material.onBeforeCompile(shader);
    assert.equal(shader.uniforms.finish,finish);
    assert.equal(shader.uniforms.streetBounds.value,viewer.streetBounds);
    assert.equal(shader.uniforms.streetBackground.value,viewer.scene.background);
    assert.equal(material.depthWrite,true);
    assert.equal(material.transparent,false);
    assert.deepEqual(projection(),empty);
    const extent = [-15,-14,16,14];
    localContext.onPavingReady = () => assert.deepEqual(projection(),extent);
    const old = await localContext.activate('OLD',bounds);
    assert.deepEqual(projection(),extent);
    localContext.onPavingReady = null;
    viewer.mode = 'detail';
    assert.deepEqual(projection(),empty);
    viewer.mode = 'interior';
    assert.deepEqual(projection(),empty);
    viewer.mode = 'campus';
    viewer.contextVisible = true;
    assert.deepEqual(projection(),empty);
    viewer.contextVisible = false;
    viewer.activeCode = 'SAW';
    await localContext.activate('SAW',bounds.clone().translate(new THREE.Vector3(10,0,15)));
    assert.deepEqual(projection(),[-5,1,26,29]);
    viewer.activeCode = 'OLD';
    assert.equal(await localContext.activate('OLD',bounds),old);
    assert.deepEqual(projection(),extent);
    viewer.activeCode = null;
    assert.deepEqual(projection(),empty);
    localContext.hide();
    assert.deepEqual(projection(),empty);
  } finally {
    localContext.dispose();
    sky.geometry.dispose();
    sky.material.dispose();
    street.geometry.dispose();
    material.dispose();
  }
});
