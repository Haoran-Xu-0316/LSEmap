import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {outdoorSurfaceKind} from '../src/surface-materials.js';
import {GROUND_FINISHES} from '../src/ground-textures.js';
import {verifyApprovedImageMaps} from '../tools/approved_image_maps.mjs';
const catalogue=JSON.parse(await readFile('web/public/models/catalogue.json','utf8'));
const read=async path=>{
  const buffer=await readFile(path);
  return {buffer,document:JSON.parse(buffer.subarray(20,20+buffer.readUInt32LE(12)))};
};

const mobile=JSON.parse(await readFile('web/public/models/mobile-campus.json','utf8'));
const overview=['/models/campus.glb',mobile.url];
const exterior=code=>catalogue.buildings.find(building=>building.code===code).detailedExterior.url;

function boundMaterial(document,code,part) {
  const node=document.nodes.find(n=>n.mesh!==undefined && n.name.split('.')[0]===code);
  const material=document.meshes[node.mesh].primitives
    .map(p=>document.materials[p.material]).find(m=>m.name.includes(part));
  assert.ok(material,code+' is missing '+part);
  return material;
}

test('the exact approved Portland stone map is bound to COL in both overviews and its exterior',async()=>{
  const stone=catalogue.generatedTextures.find(record=>record.name==='col-portland-stone195');
  assert.equal(stone.kind,'material-finish');
  for(const path of [...overview,exterior('COL')]) {
    const {buffer,document}=await read('web/public'+path);
    const maps=verifyApprovedImageMaps(buffer,document,catalogue.generatedTextures,path);
    const material=boundMaterial(document,'COL','COL195_FINISH_STREET_D4_cut_stone');
    const texture=material.pbrMetallicRoughness.baseColorTexture.index;
    assert.equal(maps[document.textures[texture].source].sha256,stone.sha256,path);
  }
});

// The bent ribbon can look plausible from the street yet show the opposite
// windows in the overview if the mobile simplifier drops the opaque returns.
test('Clement’s Inn has one shared blind map behind both towers in every model',async()=>{
  const digests=new Set();
  for(const path of [...overview,exterior('PAN'),exterior('FAW')]) {
    const {buffer,document}=await read('web/public'+path);
    const maps=verifyApprovedImageMaps(buffer,document,catalogue.generatedTextures,path);
    for(const code of ['PAN','FAW']) {
      if (!overview.includes(path) && path!==exterior(code)) continue;
      const pane=boundMaterial(document,code,code+'370_ribbon_glass');
      const shade=boundMaterial(document,code,code+'370_lining');
      const panel=boundMaterial(document,code,code+'370_aggregate_concrete');
      assert.equal(pane.alphaMode,'BLEND',path);
      assert.equal(pane.extras.webClosedGlazing,true,path);
      assert.equal(pane.extras.webSurfaceRole,'glazing',path);
      const opacity=pane.pbrMetallicRoughness.baseColorFactor[3];
      assert.ok(opacity>.30 && opacity<.38,path);
      assert.equal(shade.alphaMode??'OPAQUE','OPAQUE',path);
      assert.equal(panel.extras.surfaceDetail.kind,'noise',path);
      const texture=shade.pbrMetallicRoughness.baseColorTexture.index;
      const map=maps[document.textures[texture].source];
      assert.equal(map.kind,'material-finish',path);
      assert.ok(catalogue.generatedTextures.find(m=>m.sha256===map.sha256).bytes<20000,path);
      assert.equal(maps.filter(m=>m.sha256===map.sha256).length,1,path);
      digests.add(map.sha256);
    }
  }
  assert.equal(digests.size,1);
});

// The back of each sash is opaque. Only the single street-facing pane blends.
test('Old Building keeps its Houghton glass, sash bars and printed recesses on every device',async()=>{
  const signatures=new Set();
  for (const path of [...overview,exterior('OLD')]) {
    const {buffer,document}=await read('web/public'+path);
    const maps=verifyApprovedImageMaps(buffer,document,catalogue.generatedTextures,path);
    const finish=name=>boundMaterial(document,'OLD','OLD371_'+name);
    const glass=finish('glass');
    assert.equal(glass.alphaMode,'BLEND',path);
    assert.equal(glass.extras.webSurfaceRole,'glazing',path);
    assert.ok(Math.abs(glass.pbrMetallicRoughness.baseColorFactor[3]-.325)<.001,path);
    for (const part of ['steel','lining','portland','ivy','new_leaf']) {
      assert.equal(finish(part).alphaMode??'OPAQUE','OPAQUE',path+' '+part);
    }
    const node=document.nodes.find(n=>n.mesh!==undefined && n.name.split('.')[0]==='OLD');
    assert.ok(node,path);
    const parts=document.meshes[node.mesh].primitives;
    for (const [name,triangles] of [['glass',168],['steel',4098],['portland',780],['lining',944]]) {
      const material=finish(name);
      const count=parts.filter(p=>document.materials[p.material]===material)
        .reduce((sum,p)=>sum+document.accessors[p.indices].count,0);
      assert.equal(count,3*triangles,path+' '+name);
    }
    const index=finish('lining').pbrMetallicRoughness.baseColorTexture.index;
    const map=maps[document.textures[index].source];
    assert.equal(map.kind,'material-finish',path);
    assert.ok(catalogue.generatedTextures.find(t=>t.sha256===map.sha256).bytes<20000,path);
    assert.equal(maps.filter(m=>m.sha256===map.sha256).length,1,path);
    signatures.add(map.sha256);
  }
  assert.equal(signatures.size,1);
});

// OLD's stair material uses the shared colour and relief maps loaded by the
// renderer. These files live outside the GLB and have their own source records.
test('OLD Houghton steps keep both verified shared stone maps across detail levels',async()=>{
  const sources=JSON.parse(await readFile('web/public/environment/sources.json','utf8'));
  const stone=GROUND_FINISHES.find(finish=>finish.kind==='stone');
  assert.notEqual(stone.url,stone.reliefUrl);
  for(const url of [stone.url,stone.reliefUrl]) {
    const record=sources.assets.find(asset=>asset.path===url);
    const bytes=await readFile('web/public'+url);
    assert.equal(bytes.length,record.bytes);
    assert.equal(createHash('sha256').update(bytes).digest('hex'),record.sha256,url);
  }
  for(const path of [...overview,exterior('OLD')]) {
    const {buffer,document}=await read('web/public'+path);
    verifyApprovedImageMaps(buffer,document,catalogue.generatedTextures,path);
    const material=boundMaterial(document,'OLD','OLD293_HOUGHTON_gray_stone');
    assert.equal(outdoorSurfaceKind(material.name),stone.kind,path);
  }
});

test('a modified embedded image cannot pass the release gate',async()=>{
  const {buffer,document}=await read('web/public/models/campus.glb');
  const view=document.bufferViews[document.images[0].bufferView];
  const changed=Buffer.from(buffer);
  changed[28+buffer.readUInt32LE(12)+(view.byteOffset??0)+20]^=1;
  assert.throws(()=>verifyApprovedImageMaps(changed,document,catalogue.generatedTextures),/unapproved/);
});

test('an external image URI cannot bypass the approved image byte checks',async()=>{
  const {buffer,document}=await read('web/public/models/campus.glb');
  document.images[0]={name:document.images[0].name,uri:'https://example.invalid/reference.jpg'};
  assert.throws(()=>verifyApprovedImageMaps(buffer,document,catalogue.generatedTextures),/self-contained/);
});

test('an unlisted image remains forbidden even if its display name is approved',async()=>{
  const {buffer,document}=await read('web/public/models/campus.glb');
  const record=catalogue.generatedTextures.find(record=>record.name===document.images[0].name);
  const excluded=catalogue.generatedTextures.filter(candidate=>candidate!==record);
  assert.throws(()=>verifyApprovedImageMaps(buffer,document,excluded),/unapproved/);
});
