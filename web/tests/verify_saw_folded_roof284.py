"""Independent mesh checks for the source-constrained SAW284 roof study.

Reads authored/evaluated vertices rather than accepting the roof-height helper
as evidence. The source DD pixel controls below are deliberately independent
of construction's serialized station arrays. Native fresh proof remains needed.
"""
import importlib.util
import json
import hashlib
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon,shape

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'result/blender/saw284'
sys.path.insert(0,str(ROOT/'web/tools'))
import saw_envelope_geometry270 as geometry


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def module(path):
    spec = importlib.util.spec_from_file_location('saw284_independent_metrics',ROOT/path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def triangles(obj):
    vertices = geometry.world(obj)
    return np.asarray([vertices[[face[0],face[i],face[i+1]]] for face in obj['polygons'] for i in range(1,len(face)-1)])


def height_at(mesh, xy):
    a,b,c = mesh[:,0,:2],mesh[:,1,:2],mesh[:,2,:2]
    ab,ac,q = b-a,c-a,np.asarray(xy)-a
    det = ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0]
    eligible = np.abs(det) > 1e-10
    u,v = np.zeros(len(mesh)),np.zeros(len(mesh))
    u[eligible] = (q[eligible,0]*ac[eligible,1]-q[eligible,1]*ac[eligible,0])/det[eligible]
    v[eligible] = (ab[eligible,0]*q[eligible,1]-ab[eligible,1]*q[eligible,0])/det[eligible]
    take = eligible&(u >= -1e-7)&(v >= -1e-7)&(u+v <= 1+1e-7)
    if not np.any(take):
        return None
    z = mesh[:,0,2]+u*(mesh[:,1,2]-mesh[:,0,2])+v*(mesh[:,2,2]-mesh[:,0,2])
    return float(np.max(z[take]))


def dd_matches(values):
    if any(z is None for z in values):
        return False
    slopes = np.diff(values)/np.diff([0.,85.,392.,619.])
    return bool(slopes[0] > slopes[1] > 0 > slopes[2] and abs(max(values)-27.275) < .14 and max(values) < 27.6)


def main():
    payload = json.loads((OUT/'construction-payload.json').read_text())
    old = json.loads((ROOT/'result/blender/saw276/construction-payload.json').read_text())
    plan = json.loads((OUT/'mass-plan.json').read_text())
    fresh_path = OUT/'fresh-capture.json'
    fresh = json.loads(fresh_path.read_text()) if fresh_path.exists() else None
    rows = payload['objects'] if fresh is None else fresh['objects']
    objects = {row['name']:row for row in rows}
    by_source = lambda source: next(row for row in rows if row.get('originalObject') == source)
    roof = by_source('SAW_D5_roof83_metal_fields')
    mesh = triangles(roof)
    check, findings = [],[]
    def require(name,condition,detail=None):
        check.append({'name':name,'passed':bool(condition),'detail':detail})
        if not condition:
            findings.append(name)
    require('103replacement-identities-retained',{row['name'] for row in payload['objects']} == {row['name'] for row in old['objects']})
    public_names = {row['name'] for row in old['objects'] if 'publicInteriorDisplayGroupPolicy' in row}
    new_rows = {row['name']:row for row in payload['objects']}
    require('all-public-member-records-copied-exactly',all(new_rows[row['name']] == row for row in old['objects'] if row['name'] in public_names))
    require('original195-preservation-policy-not-relaxed',payload['archivedObjects'] == old['archivedObjects'] and payload['sourceToReplacementObjects'] == old['sourceToReplacementObjects'])
    if fresh is None:
        topology = geometry.edge_proof(roof)
        require('roof-is-one-closed-manifold-solid',topology['boundaryEdges'] == 0 and topology['nonManifoldEdges'] == 0,topology)
    extents = np.asarray(plan['roofRegistration284']['roofCutExtentsWorldXY'])
    start,end = extents
    axis = (end-start)/np.linalg.norm(end-start)
    # Pixel x positions are read from source043 roof cap. Inset endpoints by
    #2cm avoids numerical ambiguity where a source wall/roof exactly meets.
    fractions = np.array([0.,85.,392.,619.])/619.
    queries = start+fractions[:,None]*(end-start)
    queries[0] += axis*.02
    queries[-1] -= axis*.02
    dd = [height_at(mesh,q) for q in queries]
    require('actual-DD-roof-rises-rises-then-falls',dd_matches(dd),dd)
    require('single-plane-negative-control-rejected',not dd_matches([26.4,26.6,27.2,27.9]))
    require('DD-local-apex27_9-negative-control-rejected',not dd_matches([26.4,27.,27.9,26.4]))
    maximum = float(mesh[:,:,2].max())
    require('off-DD-global-apex-matches-labelled27_9',abs(maximum-27.9) < .015,maximum)
    source_height = [26.4,27.025,27.275,26.316666666666666]
    require('actual-DD-height-estimates-match-source-raster',all(a is not None and abs(a-b) < .14 for a,b in zip(dd,source_height)))
    verify = module('web/tests/verify_saw_component276.py')
    sheets = by_source('SAW_D5_roof83_pv_modules')
    panel_points = geometry.world(sheets)
    panels = [panel_points[ids] for ids in geometry.components(sheets)]
    require('PV-physical1x1_6m-units',bool(panels) and all(verify.panel_metric(p)['valid'] for p in panels),len(panels))
    main = shape(plan['roofCaps']['mainRoom'])
    for tower in plan['opaqueProjections']:
        main = main.difference(Polygon(tower['xy']))
    require('PV-sheets-within-supported-roof',all(main.buffer(-.19).covers(Polygon(p[:,:2]).convex_hull) for p in panels))
    feet = next(row for row in rows if row['name'] == 'SAW276_Source_supported_PV_feet')
    vertices = geometry.world(feet)
    errors = []
    for ids in geometry.components(feet):
        p = vertices[ids]
        delta = [abs(point[2]-z) for point in p if (z := height_at(mesh,point[:2])) is not None]
        errors.append(min(delta,default=1000.))
    require('all-PV-feet-touch-actual-roof',bool(errors) and max(errors) < .0005,{'feet':len(errors),'maximumNearestCornerError':max(errors,default=None)})
    glass = by_source('SAW206_upper_roof_clear_glazing')
    glass_vertices = geometry.world(glass)
    glass_errors = []
    if fresh is None:
        for face in glass['polygons']:
            p = glass_vertices[face]
            for point in sorted(p,key=lambda v:v[2])[-2:]:
                z = height_at(mesh,point[:2])
                if z is not None:
                    glass_errors.append(abs(z-.15-.08-point[2]))
        require('upper-glass-head-follows-actual-folded-soffit',bool(glass_errors) and max(glass_errors) < .0005,max(glass_errors,default=None))
    else:
        audit = json.loads((OUT/'audit.json').read_text())
        require('fresh-capture-hash-matches-built-component',fresh['componentSha256'] == audit['componentSha256'] == sha(OUT/'component.blend'))
    report = {'status':'roof-mesh-checks-passed' if not findings else 'roof-mesh-checks-failed',
        'candidateAccepted':False,'evaluated':fresh is not None,'componentSha256':fresh['componentSha256'] if fresh else None,
        'sourceMassPlanSha256':sha(OUT/'mass-plan.json'),'constructionPayloadSha256':sha(OUT/'construction-payload.json'),
        'sourceEvidence':'result/blender/saw284/source-evidence.json','checks':check,'failures':findings,
        'scope':'Mesh construction/native modifier geometry as indicated; approximate transverse ridges are not independently surveyed.',
        'remaining':'Fresh Blender capture, full prior physical checks and image review are required before integration.' if fresh is None else 'Full prior physical checks and image review remain separate gates.'}
    (OUT/('roof-evaluated-proof.json' if fresh else 'roof-construction-proof.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('SAW284_ROOF_PROOF','evaluated',fresh is not None,'checks',len(check),'failures',findings,flush=True)
    assert not findings, findings


if __name__ == '__main__':
    main()
