"""Prepare SAW284 by rebuilding only dependencies of the rejected roof.

No Blender, native source, saved SAW276 component or accepted/public asset is
changed. Existing public members/rooms, ST03 coordination and all source names
are inherited from the frozen103-object candidate.
"""
import copy
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from shapely.geometry import LineString, Polygon, shape

import prepare_saw_accessories270 as accessories
import prepare_saw_envelope270 as walls
import prepare_saw_mass270 as mass
import prepare_saw_roofs_complete270 as roofs
import saw_envelope_geometry270 as geometry
from saw_folded_roof284 import FoldedRoof

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'result/blender/saw284'
BASELINE_SHA = 'e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a'
FROZEN_COMPONENT_SHA = '469d0575151502e5ab7a273811deeeced034bfde7cdf06829f3dcc9379d14e8a'
SOURCE_DIR = ROOT/'data/建筑图片/SAW_Saw Swee Hock Student Centre/02_图纸与结构'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registration(plan):
    ar = cv2.imread(str(ROOT/'result/blender/saw-circulation217/ar-3.png'),0)
    cad = cv2.imread(str(SOURCE_DIR/'exteriors_saw_archdaily_032.jpg'),0)
    crop = cv2.resize(ar[620:1115,:320],None,fx=4,fy=4)
    sift = cv2.SIFT_create()
    ka, da = sift.detectAndCompute(crop,None)
    kb, db = sift.detectAndCompute(cad,None)
    good = [a for a,b in cv2.BFMatcher().knnMatch(da,db,k=2) if a.distance < .72*b.distance]
    a = np.float32([ka[m.queryIdx].pt for m in good])
    b = np.float32([kb[m.trainIdx].pt for m in good])
    cv2.setRNGSeed(284)
    matrix, mask = cv2.estimateAffinePartial2D(a,b,method=cv2.RANSAC,ransacReprojThreshold=4.)
    linear = matrix[:,:2]*4
    offset = matrix[:,2]-linear @ [0,620]
    transform = np.column_stack([linear,offset])
    flags = mask[:,0] > 0
    errors = np.linalg.norm(a @ matrix[:,:2].T+matrix[:,2]-b,axis=1)
    assert flags.sum() >= 60 and np.median(errors[flags]) < 2.
    pixels = np.array([[207.,620.],[109.,1104.]])
    cad_pixels = pixels @ transform[:,:2].T+transform[:,2]
    level = geometry.read('result/blender/saw270/construction-scope.json')['levels'][0]
    world = mass.cad_world(mass.helper(),cad_pixels,level,np.asarray(plan['commonTransform']))
    parts = shape(plan['roofCaps']['mainRoom']).intersection(LineString(world))
    pieces = [parts] if parts.geom_type == 'LineString' else list(parts.geoms)
    points = np.vstack([np.asarray(p.coords) for p in pieces])
    axis = (world[0]-world[1])/np.linalg.norm(world[0]-world[1])
    projection = points @ axis
    start, finish = points[np.argmin(projection)],points[np.argmax(projection)]
    return start,finish,{'method':'Ground-plan building-feature similarity; D-D markers manually read in original AR raster. Roof trace is not a3Dsurvey.',
        'AR3ToCad032':transform.tolist(),'matches':len(good),'inliers':int(flags.sum()),
        'medianInlierCadPixels':float(np.median(errors[flags])), 'DDTraceAR3Pixels':pixels.tolist(),
        'DDTraceCad032Pixels':cad_pixels.tolist(),'DDTraceWorldXY':world.tolist(),
        'roofCutExtentsWorldXY':[start.tolist(),finish.tolist()],
        'sameLevelRegistration':'result/blender/saw270/construction-scope.json',
        'uncertainty':'Manual section-marker choice and source registration propagate to roof coordinates; existing0.15mtrace estimate retained.'}


def make_plan():
    plan = copy.deepcopy(geometry.read('result/blender/saw270/complete/mass-plan.json'))
    start, finish, fit = registration(plan)
    axis = (finish-start)/np.linalg.norm(finish-start)
    cross = np.array([-axis[1],axis[0]])
    length = float(np.linalg.norm(finish-start))
    # Outer roof cap line, not soffit: the detailed published DD raster has
    # shallow rise/rise/fall at these four readable pixel control positions.
    source_pixels = np.array([[665.,326.],[750.,311.],[1057.,305.],[1284.,328.]])
    stations = (source_pixels[:,0]-source_pixels[0,0])/np.ptp(source_pixels[:,0])*length
    height = 26.4+(326.-source_pixels[:,1])/24.
    transverse_peak = float(27.9-height.max())
    fold = {'status':'source-constrained-estimated-folded-roof-not-certified-asbuilt',
        'origin':start.tolist(),'axis':axis.tolist(),'crossAxis':cross.tolist(),
        'longitudinalStations':stations.tolist(),'DDTopHeights':height.tolist(),
        'transverseStations':[-14.,0.,8.,14.],
        'transverseHeightOffsets':[-.30,0.,transverse_peak,.30], 'thickness':.15,
        'DDSourcePixels':source_pixels.tolist(), 'DDSourcePixelsPerMetre':24.,
        'DDSourceRoofDatumPixelY':326.,'DDSourceRoofDatumRelativeMetres':26.4,
        'directEvidence':{'DD':'043 and AR sectionDD: first rise, shallow rise, descent toCoffee/T02; no local27.9m annotation.',
            'CC':'042 and AR sectionCC: upper profile changes slope transversely. This does not supply a surveyed ridge plan.',
            'plan':'036 retains the bent two-segment T02 glazing;031 and036 retain separate terraces.',
            'builtPhoto':'Existing roof-photo-grid shows supported PV on several contiguous sloping metal fields; screen/brick walls and glazed head meet roof edges.'},
        'estimatedParameters':{'DDTrace':'Manually read source roof-cap pixels registered through ground D-Dline; each local height is a raster estimate.',
            'transverseFold':'Ridge at cross8m, flanks at-14/14m and all transverse continuations are coordinated approximations, qualitatively constrained byCC/photo, not traced ridge-plan coordinates.',
            'roofThickness':'0.15m retained model estimate; source roof cap/structure has several layers, not a recovered assembly schedule.',
            'maximum':'Global27.9m applies only to estimated off-DD ridge. DDlocal maximum remains27.275m.',
            'platforms':'T01/T02 remain18/21.9m; minute drainage pitches are not recovered.'}}
    plan['mainRoofFold'] = fold
    plan['mainRoofPlane']['status'] = 'Superseded reference only; all284roof/wall/glass/PV construction uses mainRoofFold.'
    field = FoldedRoof(fold)
    roof_domain = shape(plan['roofCaps']['mainRoom'])
    towers = [Polygon(row['xy']) for row in plan['opaqueProjections']]
    for tower in towers:
        roof_domain = roof_domain.difference(tower)
    old_panel = geometry.read('result/blender/saw270/complete/mass-plan.json')['pv']['panels'][0]
    angle = float(np.degrees(np.arctan2(old_panel['xAxis'][1],old_panel['xAxis'][0])))
    panels, capacity = [],0
    for facet in field.facets(roof_domain):
        for polygon in geometry.polygons(facet['polygon']):
            if polygon.area < 2.:
                continue
            study = mass.pv_layout(polygon,facet,angle)
            capacity += study['capacity']
            for panel in study['panels']:
                panel.update(roofFacet=facet['id'],roofGradient=facet['gradient'],roofOffset=facet['offset'])
                panels.append(panel)
    panels = panels[:159]
    plan['pv'] = {'status':'Estimated facet-specific supported layout; no module crosses a fold; not an as-built PV inventory.',
        'selectedCount':len(panels),'capacity':capacity,'modelledArea':1.6*len(panels),'panels':panels,
        'samePhysicalModuleSizeMetres':[1.,1.6],'foldAndEdgeClearanceEstimate':.25}
    plan['roofRegistration284'] = fit
    return plan



def write_source_evidence(plan):
    prior = geometry.read('result/blender/saw276/source-review283.json')
    figures = ('031.jpg','036.jpg','041.jpg','042.jpg','043.jpg','044.jpg')
    records = [row for row in prior['sources'] if row['path'].endswith(figures)]
    for path,kind,support in [
        ('data/collections/saw-circulation217/architectural-review-2014.pdf','published_article','Printed54groundD-Dmarkers and printed56DD/CCsections.'),
        ('data/建筑图片/SAW_Saw Swee Hock Student Centre/02_图纸与结构/exteriors_saw_archdaily_032.jpg','published_design_plan','Ground-plan registration target; no3Droofcontrol.'),
        ('data/collections/saw-roof-2026/lse-roof.jpg','built_photo','Qualitative roof/PV/bent upperglass/terrace relationship; capture date not established.')]:
        records.append({'path':path,'sha256':sha(ROOT/path),'kind':kind,'supports':[support]})
    records[-1]['archivedReferenceUrl'] = 'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/development-projects/saw/breeam'
    records[-1]['urlProvenance'] = 'Existing refine_saw_roof.py/refine_saw_exterior206.py archive references; current webpage not freshly verified.'
    report = {'status':'source-reviewed-estimated-folded-roof-study','candidateAccepted':False,
        'protectedOriginalComponentSha256':FROZEN_COMPONENT_SHA,'sources':records,'sourceReviewedVisually':True,
        'roofControls':plan['mainRoofFold'],'registration':plan['roofRegistration284'],
        'DDInterpretation':'Raster-constrained rise/rise/fall and approximate heights; localDDmaximum27.275m is distinct from global27.9m.',
        'CCInterpretation':'Transverse slope changes are observed. WholeCCcontains projected facade/wall portions;284does not claim an exact whole-CCsection fit.',
        'principalLimitation':'Transverse ridge coordinates/continuations, thickness, PVinventory and minor details are estimates. No certified as-built or current2026survey claim.'}
    (OUT/'source-evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    assert sha(ROOT/'result/blender/saw276/component.blend') == FROZEN_COMPONENT_SHA
    old = geometry.read('result/blender/saw276/construction-payload.json')
    plan = make_plan()
    write_source_evidence(plan)
    (OUT/'mass-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n')
    native = geometry.read('result/blender/saw270/native-visible-meshes.json')
    objects = {row['name']:row for row in native['objects']}
    envelope = geometry.Envelope(plan)
    refs = geometry.reference_paths(plan)
    wall_rows, wall_proof = walls.primary_walls(objects,envelope,refs)
    roof_rows, roof_proof = roofs.prepare(objects,envelope)
    assembly = geometry.read('result/blender/saw270/assembly-matrices.json')
    roof_sources = {name for name in objects if name.startswith('SAW_D5_roof83_') or name in (
        'SAW206_lower_roof_clear_glazing','SAW206_upper_roof_clear_glazing','SAW_roof_edge_coping')}
    excluded = set(walls.PRIMARY)|set(assembly['worldMatrices'])|roof_sources
    hardware, hardware_proof, retired = accessories.prepare(objects,envelope,refs,excluded)
    replacement = {}
    for row in wall_rows+roof_rows+hardware:
        row['name'] = row['name'].replace('SAW270_','SAW276_',1)
        row.update(sourceObject=row['originalObject'],retainedSourceName=row['originalObject'],candidateAccepted=False,
            sourceReference269Sha256=old['sourceReference269Sha256'])
        row.setdefault('worldMatrix',np.eye(4).tolist())
        replacement[row['name']] = row
    old_names = {row['name'] for row in old['objects']}
    assert not set(replacement)-old_names, set(replacement)-old_names
    payload = copy.deepcopy(old)
    changed, reused = [],[]
    for i,row in enumerate(payload['objects']):
        new = replacement.get(row['name'])
        if new is not None:
            if new != row:
                payload['objects'][i] = new
                changed.append(row['name'])
            else:
                reused.append(row['name'])
        else:
            reused.append(row['name'])
    payload.update(baselinePath='result/blender/LSE_campus_detailed_v283.blend',baselineSha256=BASELINE_SHA,
        sourceMassPlanSha256=sha(OUT/'mass-plan.json'),sourceMassPlanPath='result/blender/saw284/mass-plan.json',
        previousComponentSha256=FROZEN_COMPONENT_SHA,edition=284)
    payload['proof'].update(roofProof=roof_proof,wallProof=wall_proof,hardwareProof=hardware_proof,
        roofRework284={'status':'private-candidate-awaiting-native-proof-and-visual-review',
            'changedNames':changed,'reusedNames':reused,'count':len(payload['objects']),
            'preserved103ObjectIdentitySet':True,'publicMembersCopiedExactly':True,
            'foldSourceControls':plan['mainRoofFold'],'registration':plan['roofRegistration284']})
    (OUT/'construction-payload.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n')
    report = {key:value for key,value in payload.items() if key != 'objects'}
    (OUT/'construction-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('SAW284_PAYLOAD',len(payload['objects']),'changed',len(changed),'reused',len(reused),'PV',plan['pv']['selectedCount'],flush=True)


if __name__ == '__main__':
    main()
