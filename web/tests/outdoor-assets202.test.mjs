import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {SKY_BACKDROP_URL} from '../src/outdoor-environment.js';
import {GROUND_FINISHES} from '../src/ground-textures.js';

test('sharp static sky and metre-scale asphalt stay within the optional asset budget', async () => {
 const manifest = JSON.parse(await readFile('web/public/environment/sources.json','utf8'));
 const sky = manifest.assets.find(item => item.path === SKY_BACKDROP_URL);
 const bytes = await readFile('web/public'+SKY_BACKDROP_URL);
 assert.equal(createHash('sha256').update(bytes).digest('hex'),sky.sha256);
 assert.equal(bytes.length,sky.bytes);assert(bytes.length<100_000);
 assert.deepEqual(sky.dimensions,[2048,1024]);assert.equal(sky.license,'CC0-1.0');
 const asphalt = GROUND_FINISHES.find(item => item.kind === 'asphalt');
 const finish = manifest.assets.find(item => item.path === asphalt.url);
 assert.equal(asphalt.metres,2.1);assert(asphalt.height<=.002);
 assert.equal(finish.repeatMetres,asphalt.metres);
 const relief = manifest.assets.find(item => item.path === asphalt.reliefUrl);
 assert.equal(relief.precisionBits,5);
 assert.equal(relief.repeatMetres,asphalt.metres);
 for (const layer of [finish, relief]) {
   assert.equal(layer.source,'https://polyhaven.com/a/clean_asphalt');
   const file = await readFile('web/public'+layer.path);
   assert.equal(createHash('sha256').update(file).digest('hex'),layer.sha256);
   assert.equal(file.length,layer.bytes);
   assert.deepEqual(layer.dimensions,[512,512]);
 }
});
