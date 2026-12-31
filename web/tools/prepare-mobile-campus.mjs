/** Derive a mobile overview from the accepted campus; full buildings stay separate. */
import {NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS,KHRDracoMeshCompression} from '@gltf-transform/extensions';
import {weldPrimitive,simplifyPrimitive,prune} from '@gltf-transform/functions';
import draco3d from 'draco3dgltf';
import {MeshoptSimplifier} from 'meshoptimizer';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

// Keep the normal and UV seams around reveals, slab returns and glass.
// Match exact batches: CBG has several unrelated white powdercoat meshes.
const facadeMaterials = {
  SAW: ['WEB_D2_brick_palette26_SAW'],
  MAR: ['WEB_MAR_D3_concrete', 'WEB_MAR314_precast_panels'],
  CBG: ['WEB_CBG194_white_powdercoat.002', 'WEB_CBG326_square_end_clear_glass'],
};

export async function prepareMobileCampus({publicRoot='web/public',reviewRoot}={}) {
  const source=join(publicRoot,'models/campus.glb');
  const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
  const sourceBytes=await readFile(source),catalogue=JSON.parse(await readFile(join(publicRoot,'models/catalogue.json')));
  const out=reviewRoot??'result/web/release'+catalogue.version+'/mobile';
  const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'draco3d.decoder':await draco3d.createDecoderModule(),'draco3d.encoder':await draco3d.createEncoderModule()});
  await MeshoptSimplifier.ready;
  // Permit removal of subpixel seams and disconnected ornaments in the distant
  // overview. Full authored primitives remain in each selected building asset.
  const overviewSimplifier={...MeshoptSimplifier,simplify(indices,positions,stride,count,error){
    const result=MeshoptSimplifier.simplify(indices,positions,stride,count,error,['Permissive','Prune']);
    // A batch of disconnected thin features (e.g. PAN's window frames) can
    // disappear entirely under Prune. Keep the welded source in that case.
    return result[0].length ? result : [indices,0];
  }};
  // The Watkins door stiles and sill share two large batches with the rest
  // of the library. Lock only the vestibule, in campus world coordinates.
  const libraryEntrance = {...MeshoptSimplifier, simplify(indices, positions, stride, count, error) {
    const locked = new Uint8Array(positions.length / stride);
    for (let i=0, j=0; i<positions.length; i+=stride, j++) {
      if (positions[i+1] > 3.3) continue;
      const x = positions[i] - 33.906588, z = positions[i+2] + 8.892192;
      const across = .761272*x + .648433*z, inward = .648433*x - .761272*z;
      if (Math.abs(across) < 2.75 && inward > -.3 && inward < 3.05) locked[j] = 1;
    }
    return MeshoptSimplifier.simplifyWithAttributes(
      indices, positions, stride, new Float32Array(0), 0, [], locked, count, error, ['Permissive','Prune']
    );
  }};
  const document=await io.readBinary(sourceBytes);
  function owner(node){for(let p=node;p;p=p.getParentNode()){const code=p.getExtras().buildingCode;if(code)return code;}return 'OTHER';}
  function stats(doc){const grouped={};for(const node of doc.getRoot().listNodes())if(node.getMesh()){
   const code=owner(node),row=grouped[code]??={vertices:0,triangles:0,decodedBytes:0,zeroTriangles:0,min:[Infinity,Infinity,Infinity],max:[-Infinity,-Infinity,-Infinity]};
   for(const p of node.getMesh().listPrimitives()){
    const pos=p.getAttribute('POSITION');row.vertices+=pos.getCount();row.triangles+=(p.getIndices()?.getCount()??pos.getCount())/3;
    for(const a of [...p.listAttributes(),p.getIndices()].filter(Boolean))row.decodedBytes+=a.getArray().byteLength;
    if(['SITE','LANDSCAPE','CONTEXT'].includes(code)){
     const v=pos.getArray(),ind=p.getIndices().getArray();
     for(let i=0;i<ind.length;i+=3){const a=ind[i]*3,b=ind[i+1]*3,c=ind[i+2]*3;
      const ux=v[b]-v[a],uy=v[b+1]-v[a+1],uz=v[b+2]-v[a+2],vx=v[c]-v[a],vy=v[c+1]-v[a+1],vz=v[c+2]-v[a+2];
      if(Math.hypot(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx)/2<1e-14)row.zeroTriangles++;
     }
    }
    const min=pos.getMin([]),max=pos.getMax([]);for(let i=0;i<3;i++){row.min[i]=Math.min(row.min[i],min[i]);row.max[i]=Math.max(row.max[i],max[i]);}
   }
   }return grouped;}
  const before=stats(document);
  const meshes=new Map();for(const node of document.getRoot().listNodes())if(node.getMesh())meshes.set(node.getMesh(),owner(node));
  for(const[mesh,code]of meshes){
   if(['SITE','LANDSCAPE','CONTEXT','OTHER'].includes(code))continue;
   for(const p of mesh.listPrimitives()){
    if(p.getAttribute('POSITION').getCount()<=1200)continue;
    // Pruning at the default tolerance removes entire pickets, sash bars
    // and keystones. Only tighten the error on those material batches.
    const name=p.getMaterial()?.getName()??'';
    const material=name.replace(/\.\d+$/, '');
    let error=.008;
    // Keep the 13 fanlight stones, nameplate and the 55 mm bollard radius
    // consistent with the street-level camera on touch devices.
    if (code === 'CKK' && /^WEB_CKK(?:376_Fields_|377_Portico_|291_name_dark_lettering$)/.test(material)) continue;
    // Pruning a few millimetres erases the letters above the cycle hoops.
    if (code === 'PEA' && material.startsWith('WEB_GlobeCourt_PEA_')) continue;
    if (code === 'LRB' && material.startsWith('WEB_WatkinsLibrary_')) continue;
    // The six window seats share a batch with the precast fins. At the
    // campus tolerance they collapse into the glass behind the seat.
    if(code==='MAR' && material==='WEB_MAR314_precast_fins') error=.001;
    // Sheffield Street has oblique screens, a shallow lobby and four slim
    // canopy legs. The campus tolerance moves the back wall through its trim.
    if(code==='SAW' && ['WEB_SAW_V82_seal','WEB_SAW_V82_jatoba',
       'WEB_SAW_NEXT_D2_steel_red','WEB_SAW292_jatoba_screen_brown'].includes(material))error=.00035;
    // Standard seam-aware simplification still opens a gap in the
    // Clare Market ashlar. Retain the original joints here.
    if (code==='OLD' && name==='WEB_OLD313_limestone_ashlar') continue;
    // A collapsed centre bar or blind makes the old three-light pattern
    // reappear. The new folded profiles already use fewer faces than before.
    if (code==='OLD' && /^WEB_OLD371_(?:steel|lining|glass|portland)$/.test(material)) continue;
    // The landing ribs share an alloy batch with the door trim. Simplifying
    // these or the adjacent granite can leave the panels floating on phones.
    if (code === 'OLD' && /^WEB_OLD(?:375_Clare_|374_Clare_(?:flamed_granite|granite_lighter|honed_granite|granite_coping|pale_paving|stone_joint|brushed_stainless_steel|red_enamel|white_enamel)$)/.test(material)) continue;
    // The six folded sheets share the same metric weave as the full campus.
    // Collapsing a UV seam here cuts through the figure behind the glass.
    if (code==='OLD' && p.getMaterial().getExtras().wireMesh) continue;
    // The five surfaces of a window recess share a single colour atlas.
    // Collapsing the rear into the glass leaves an open edge at a fold.
    if ((code==='PAN' || code==='FAW') &&
        /^WEB_(?:PAN|FAW)370_(?:lining|ribbon_glass)$/.test(material)) continue;
    if(code==='PAN'){
      // The black title and white LSE mark are meshes. Even a small error
      // severs letter strokes, so retain the two original lettering batches.
      if(['WEB_PAN_D3_dark','WEB_MAR_V48_LSE_white_sides'].includes(material))continue;
      // Keep the transoms from disappearing and both drum rails circular.
      if(['WEB_GLASS181_shell_PAN166_entry_reflective_clear_glass',
          'WEB_PAN_V88_dark_door_frame'].includes(material))error=.00035;
    }
    // Preserve the curved door leaves, narrow mullions and flush threshold.
    if(code==='CBG' && material.startsWith('WEB_CBG362_'))error=.00035;
    // Keep small metal strokes on the recessed mosaic. Joining nearby
    // edges here flattens the aperture of the 9 and the inner S curves.
    if(code==='KGS' && material==='WEB_KGS361_gold_leaf')continue;
    if(code==='KGS' && material==='WEB_KGS361_green_mosaic')error=.00035;
    if(code==='5LF' && material==='WEB_5LF_black') error=.00035;
    // At Coopers, pruning the inclined louvres reveals a flat black panel.
    // Preserve the shallow steps between shutter frames, sash bars and glass.
    if(code==='49L' && ['WEB_49L_NEXT_COOPERS_shutter','WEB_49L_NEXT_COOPERS_white',
       'WEB_49L312_dressings'].includes(material))error=.0009;
    // Sardinia's projecting window heads, reveals and sign have narrow, disconnected parts.
    // Preserve only the street face. The infill and party walls still use the overview tolerance.
    if (code==='SAR' && /^(?:WEB_SAR_V119_(?:frame|stone|metal|brick)|WEB_SAR369_bathstone|WEB_SAR298_(?:matte_cast_iron|satin_silver_lettering))$/.test(material)) continue;
    if(code==='51L' && material==='WEB_INFILL_frame') error=.00035;
    if(code==='51L' && ['WEB_INFILL_stone','WEB_INFILL_red'].includes(material)) error=.001;
    weldPrimitive(p);
    const vestibule = code==='LRB' && (material==='WEB_LRB196_FINISH_LRB_NEXT_LRB_V35_graphite_frames'
      || material==='WEB_ATRIA_aluminium');
    const facade = facadeMaterials[code]?.includes(name);
    const simplifier = facade ? MeshoptSimplifier : vestibule ? libraryEntrance : overviewSimplifier;
    simplifyPrimitive(p,{simplifier,ratio:.12,error,lockBorder:false});
   }
  }
  await document.transform(prune({keepExtras:true,keepAttributes:true,keepSolidTextures:true}));
  // Configure Draco directly: its convenience transform would also weld the
  // protected public setting. Keep those original primitives and indices intact.
  // Decode speed 10 forces sequential encoding. Level 7 lets Edgebreaker
  // compress connectivity without changing the quantized vertex attributes.
  document.createExtension(KHRDracoMeshCompression).setRequired(true).setEncoderOptions({
   method:KHRDracoMeshCompression.EncoderMethod.EDGEBREAKER,encodeSpeed:5,decodeSpeed:7,
   quantizationBits:{POSITION:20,NORMAL:10,TEX_COORD:12,COLOR:8,GENERIC:12}});
  const bytes=await io.writeBinary(document),reopened=await io.readBinary(bytes),after=stats(reopened);
  for(const mesh of reopened.getRoot().listMeshes())for(const primitive of mesh.listPrimitives()){
   if(!primitive.getAttribute('POSITION').getCount() || !primitive.getIndices()?.getCount())
    throw Error('Empty mobile primitive: '+primitive.getMaterial()?.getName());
   if(primitive.getMaterial()?.getExtras().surfaceDetail?.kind==='brick'&&!primitive.getAttribute('TEXCOORD_0'))
    throw Error('Procedural masonry lost its authored coordinates');
  }
  const decodedBytes=Object.values(after).reduce((sum,row)=>sum+row.decodedBytes,0);
  const report={sourceCampusSha256:hash(sourceBytes),sourceModelSha256:catalogue.sourceModelSha256,sourceBytes:sourceBytes.length,bytes:bytes.length,decodedBytes,before,after};
  await mkdir(out,{recursive:true});await writeFile(out+'/mobile-asset-review.json',JSON.stringify(report,null,2)+'\n');
  if(bytes.length>=25*1024*1024||decodedBytes>96*1024*1024)throw Error('Mobile asset exceeds the reviewed memory budget: '+decodedBytes);
  if(JSON.stringify(Object.keys(before).sort())!==JSON.stringify(Object.keys(after).sort()))throw Error('A campus group was lost');
  for(const code of ['SITE','LANDSCAPE','CONTEXT']){
   const removed=before[code].triangles-after[code].triangles;
   // Draco drops degenerate faces; no public-setting simplification is run.
   if(removed<0||removed>before[code].zeroTriangles)throw Error('Public setting changed: '+code);
  }
  const sha256=hash(bytes),url='/models/details/campus-mobile-'+sha256.slice(0,12)+'.glb';
  await mkdir(join(publicRoot,'models/details'),{recursive:true});
  await writeFile(join(publicRoot,url.slice(1)),bytes);
  const manifest={version:catalogue.version,url,sha256,bytes:bytes.length,decodedBytes,sourceModelSha256:catalogue.sourceModelSha256,sourceCampusSha256:hash(sourceBytes),buildingCodes:Object.keys(after).sort()};
  await writeFile(join(publicRoot,'models/mobile-campus.json'),JSON.stringify(manifest,null,2)+'\n');
  console.log(JSON.stringify({url,bytes:bytes.length,decodedBytes,sourceDecodedBytes:Object.values(before).reduce((sum,r)=>sum+r.decodedBytes,0)}));
  return {manifest,report};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  await prepareMobileCampus();
}
