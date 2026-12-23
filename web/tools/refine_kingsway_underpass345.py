"""Build the visible Strand Underpass exit and west Kingsway footway."""

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v344-verified/LSE_campus_detailed_v344.blend'
BASE_SHA = '8385fabb38dc0e0b51cd428016d41ea1119e1d3711dc2edc38544b675f27a7c6'
BASE_PROOF = BASE.parent / 'stage344'
NATIVE = BASE.parent.with_name('v345-verified')
OUTPUT = NATIVE / 'stage345'
DESTINATION = NATIVE / 'LSE_campus_detailed_v345.blend'
EVIDENCE = ROOT / 'data/collections/kingsway-west345/sources.json'
CPU = '/opt/anaconda3/envs/MachineLearning/bin/python'
ROAD, DATUM = 'SITE344_Kingsway_asphalt_at_registered_kerb', 'SITE216_Expanded_flat_map_datum'
TRUNKS = 'SITE344_Plane_trunks_outside_rebuilt_frontage'
CROWNS = 'SITE344_Plane_crowns_outside_rebuilt_frontage'
WEST, CUTTING = 'SITE345_West_Kingsway_flagstones', 'SITE345_Strand_Underpass_cutting'
RAILS = 'SITE345_Underpass_black_guardrails'
ROAD_FIT, DATUM_FIT = 'SITE345_Kingsway_asphalt_at_cutting', 'SITE345_Map_datum_with_cutting'
STEMS, LEAVES = 'SITE345_West_Kingsway_plane_trunks', 'SITE345_West_Kingsway_plane_crowns'
WEST_N, WEST_S = -42., 46.5
MOUTH, PORTAL, DECK = 17.15, 52.55, .024
DEPTH = 4.56
OLD_STEM_GROUPS = {740, 780, 860, 900, 920}
OLD_CROWN_GROUPS = {4662,4704,4746,4914,4956,4998,5418,5460,5502,5670,5712,5754,5796,5838,5880}


def paving_level(station):
    return .026 + .058 * max(0., min(1., (station-WEST_N)/5., (WEST_S-station)/3.))


def deck_level(station):
    # A shallow transition at the crest joins the existing flat roadway.
    run = max(0., min(PORTAL, station) - MOUTH)
    effective_run = run * run / 8 if run < 4. else run - 2.
    return DECK - DEPTH * effective_run / (PORTAL - MOUTH - 2.)


def survey(payload):
    import numpy as np
    import pdfplumber
    from shapely import constrained_delaunay_triangles, get_parts, orient_polygons
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import unary_union
    from refine_kingsway_footway344 import native_xy

    evidence = json.loads(EVIDENCE.read_text())
    native = json.loads((ROOT / evidence['roadTopology']['file']).read_text())
    first, last = map(np.array, payload['streetAxis'])
    tangent = (last-first)/np.linalg.norm(last-first)
    outward = np.array([tangent[1],-tangent[0]])

    def project(points):
        offset = np.array(points)[:,:2] - first
        return np.column_stack((offset@tangent, offset@outward))

    front, back = map(np.array, evidence['pdfFrontageEndpoints'])
    along = (back-front)/np.linalg.norm(back-front)
    across = np.array([-along[1],along[0]])
    scale = np.linalg.norm(last-first)/np.linalg.norm(back-front)
    with pdfplumber.open(ROOT / evidence['sitePlan']['file']) as document:
        curves = document.pages[0].curves
        traces = {}
        for idx in [evidence['kerbLinework'], *evidence['cuttingLinework']]:
            curve = curves[idx]
            assert abs(curve['linewidth']-.72)<.01
            offsets = np.array(curve['pts'])-front
            traces[idx] = np.column_stack((offsets@along, offsets@across))*scale
    west_source = LineString(traces[51])
    # The west kerb is read separately from the deeper cutting and its reservation.
    assert len(traces[51]) == 39 and len(traces[52]) == 42 and len(traces[55]) == 9
    assert west_source.contains(Point(traces[51][2])) or west_source.distance(Point(traces[51][2]))<1e-8

    def transect(shape, s, low=21., high=48.):
        return shape.intersection(LineString(((s,low),(s,high))))

    def tessellate(area):
        return [list(p.exterior.coords)[:-1] for p in get_parts(orient_polygons(constrained_delaunay_triangles(area)))
                if p.area > 2e-8 and p.minimum_clearance > .000025]

    patches = {name:{int(i):Polygon(ring) for i,ring in records} for name,records in payload['faces'].items()}
    road = unary_union([face for face in patches[ROAD].values() if face.is_valid and face.area>2e-8])
    shell_ids = set(evidence['roadTopology']['westShells'])
    west_shell = unary_union([Polygon(project(row['rings'][0])) for row in native['buildings'] if row['id'] in shell_ids])
    assert len(shell_ids) == 3
    samples = [WEST_N, -36., -4., 8.95, 13.641, 20.468, 31.481, 37.85, 39.859, 41.633, 43.963, WEST_S]
    kerb, walls = [], []
    for s in samples:
        original = transect(road,s)
        limit = min(original.bounds[3], 31.5)
        reference = transect(west_source,s).bounds[1]
        assert 23.9 < reference < 28.0
        kerb.append((s, float(limit if s in (WEST_N,WEST_S) else reference)))
        wall = transect(west_shell,s,26,75)
        assert not wall.is_empty
        walls.append((s,float(wall.bounds[1]+.12)))
    assert all(w[1]-e[1]>1.2 for e,w in zip(kerb,walls,strict=True))
    walk = Polygon(kerb+walls[::-1]); assert walk.is_valid and 460<walk.area<720
    kerb_strip = Polygon(kerb+[(s,d+.19) for s,d in reversed(kerb)])
    border = Polygon([(s,d-.48) for s,d in walls]+walls[::-1])
    pits, trees = [], []
    for row in evidence['publicTreeInventory']['rows']:
        s,d=project([native_xy(float(row['lon']),float(row['lat']))])[0]
        assert WEST_N+.8<s<WEST_S-.8
        h=float(row['height_m'].removesuffix(' m'))
        reach,halfWidth=(.69,.54) if h>8 else (.48,.43)
        road_edge = np.interp(s,samples,[d for _,d in kerb])
        facade_edge = np.interp(s,samples,[d for _,d in walls])
        position = float(np.clip(d,road_edge+halfWidth+.28,facade_edge-halfWidth-.49))
        assert abs(position-d)<.5
        pit=box(s-reach,position-halfWidth,s+reach,position+halfWidth)
        assert walk.covers(pit) and not kerb_strip.intersects(pit) and all(not o.intersects(pit) for o in pits)
        pits.append(pit)
        trees.append({'id':row['uniqueid'],'t':float(s),'d':position,'wall':float(facade_edge),
                      'heightM':h,'crownM':float(row['canopy_m'].removesuffix(' m')),'offsetM':float(position-d),
                      'pit':list(pit.bounds)})
    pit_areas=unary_union(pits)
    joint_bed=walk.difference(pit_areas)
    field=joint_bed.difference(kerb_strip).difference(border)
    slabs=[(4,-.004,p) for p in tessellate(joint_bed)]
    slabs.extend((5,0,p) for p in tessellate(kerb_strip))
    slabs.extend((7,0,p) for p in tessellate(border))
    for row in range(22):
        start=23.85+row*.74
        for column in range(94):
            s=WEST_N-1.0+column*.98+(.48 if row%2 else 0)
            cell=box(s+.006,start+.006,s+.974,start+.734)
            slabs.extend(((row*3+column*5)%4,0,p) for p in tessellate(field.intersection(cell)))
    for pit in pits:
        slabs.extend((6,-.021,p) for p in tessellate(pit))

    access=next(row for row in native['roads'] if row['id']==evidence['roadTopology']['way'])
    assert access['properties']['lanes']=='1' and access['properties']['tunnel']=='yes'
    axis=project(access['geometry']['coordinates'])[::-1]
    assert all(np.diff(axis[:,0])>0)
    crossing=next(row for row in native['roads'] if row['id']==evidence['roadTopology']['crossingWay'])
    crossing_t=float(project(crossing['geometry']['coordinates'])[:,0].max())
    assert 1.<MOUTH-crossing_t<2.
    stations=[MOUTH,MOUTH+1.8,MOUTH+4.,24.,30.,36.,42.35,48.,PORTAL]
    route=[]
    for s in stations:
        center=float(np.interp(s,axis[:,0],axis[:,1])); half=1.90+.23*(s-MOUTH)/(PORTAL-MOUTH)
        assert 12.<center-half<center+half<22.
        route.append((s,center,half))
    opening=Polygon([(s,c-h-.19) for s,c,h in route]+[(s,c+h+.19) for s,c,h in reversed(route)])
    assert opening.is_valid and 145<opening.area<175 and not walk.intersects(opening)
    existing_breaks = opening.difference(road)
    assert road.intersection(opening).area > .99 * opening.area, (existing_breaks.area, existing_breaks.bounds)
    masks={ROAD:opening.union(walk),DATUM:opening}
    clipped={}
    for name in (ROAD,DATUM):
        cut=masks[name]
        clipped[name]={i:tessellate(p.difference(cut)) for i,p in patches[name].items()
                       if p.is_valid and p.intersection(cut).area>1e-8}
        assert clipped[name],name
    assert len(clipped[DATUM])==2
    overlapping={name:sum(face.intersection(opening).area for face in faces.values() if face.is_valid)
                  for name,faces in patches.items() if name not in masks}
    assert all(area<1e-6 for area in overlapping.values()),overlapping
    return {'westKerb':kerb,'rearWall':walls,'paving':slabs,'trees':trees,'route':route,'opening':list(opening.exterior.coords),
            'replacements':clipped,'westPavingAreaM2':float(walk.area),'openCuttingAreaM2':float(opening.area),
            'streetAsphaltRetiredM2':float(road.intersection(walk).area),'pedestrianCrossingStationM':crossing_t,
            'oldSeamsWithinCuttingM2':float(existing_breaks.area)}


def geometry_plan():
    import bpy
    from refine_61a_kingsway342 import ORIGIN, END
    from refine_kingsway_footway344 import local

    surfaces={}
    for name in (ROAD,DATUM,'SITE217_mapped_footway_edge','SITE316_footway_outside_Grange_Court'):
        obj=bpy.data.objects[name]
        assert obj.matrix_world.is_identity
        points=[local(v.co) for v in obj.data.vertices]
        rows=[]
        for face in obj.data.polygons:
            if abs(face.normal.z)<.99: continue
            ring=[points[i] for i in face.vertices]
            if min(s for s,_ in ring)<=PORTAL+.1 and max(s for s,_ in ring)>=WEST_N-.1 and min(d for _,d in ring)<46 and max(d for _,d in ring)>6:
                rows.append((face.index,ring))
        surfaces[name]=rows
    text=json.dumps({'streetAxis':[list(ORIGIN)[:2],list(END)[:2]],'faces':surfaces})
    worker='import sys,json;from refine_kingsway_underpass345 import survey;json.dump(survey(json.load(sys.stdin)),sys.stdout)'
    task=subprocess.run([CPU,'-B','-c',worker], input=text, text=True, cwd=ROOT/'web/tools',capture_output=True)
    if task.returncode: raise RuntimeError(task.stderr)
    return json.loads(task.stdout)


def carve(source, name, replacements):
    import bmesh
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform
    from refine_61a_kingsway342 import world
    from refine_kingsway_footway344 import copy_mesh

    obj=copy_mesh(source,name,'00_SITE')
    mesh=bmesh.new(); mesh.from_mesh(source.data); mesh.faces.ensure_lookup_table()
    uv=mesh.loops.layers.uv['MetricUV']
    removed=[mesh.faces[int(i)] for i in replacements]
    for old,polygons in zip(removed,replacements.values(),strict=True):
        reference=[loop.vert.co.copy() for loop in old.loops]
        uv_ref=[Vector((*loop[uv].uv,0)) for loop in old.loops]
        level=reference[0].z; upward=old.normal.z>.99
        for ring in polygons:
            points=[]
            for s,d in (reversed(ring) if upward else ring):
                coord=world(s,d,level)
                nearest=min(reference,key=lambda co:(co-coord).length_squared)
                tolerance = .00012 if source.name == DATUM else .000006
                points.append(nearest if (nearest-coord).length < tolerance else coord)
            face=mesh.faces.new([mesh.verts.new(co) for co in points]); face.normal_update()
            assert face.normal.z*old.normal.z>.99 and face.calc_area()>1e-8, (name,old.index,ring)
            face.material_index=old.material_index
            for loop in face.loops:
                loop[uv].uv=barycentric_transform(loop.vert.co,*reference[:3],*uv_ref[:3]).xy
    bmesh.ops.delete(mesh,geom=removed,context='FACES')
    mesh.to_mesh(obj.data); mesh.free(); obj.data.update()
    return obj


def west_paving(plan):
    from refine_61a_kingsway342 import world
    from refine_kingsway_footway344 import PAVING_MATERIALS,make_mesh

    faces=[(slot,[world(s,d,paving_level(s)+dz) for s,d in reversed(ring)],[(0,1,2)]) for slot,dz,ring in plan['paving']]
    for a,b in zip(plan['westKerb'],plan['westKerb'][1:]):
        faces.append((5,[world(*b,DECK),world(*a,DECK),world(*a,paving_level(a[0])),world(*b,paving_level(b[0]))],[(0,1,2,3)]))
    for tree in plan['trees']:
        a,b,c,d=tree['pit']; ring=[(a,b),(a,d),(c,d),(c,b)]
        for p,q in zip(ring,ring[1:]+ring[:1],strict=True):
            faces.append((7,[world(*p,paving_level(p[0])-.021),world(*q,paving_level(q[0])-.021),
                             world(*q,paving_level(q[0])),world(*p,paving_level(p[0]))],[(0,1,2,3)]))
    return make_mesh(WEST,PAVING_MATERIALS,faces,'00_SITE')


def cut_structure(plan):
    from refine_61a_kingsway342 import world
    from refine_kingsway_footway344 import make_mesh

    def plane(slot, ring):
        return (slot,[world(s,d,z) for s,d,z in reversed(ring)],[(0,1,2,3)])

    def rail(s0,s1,d0,d1,low,high,half=.022):
        ring=[(s0,d0-half),(s0,d0+half),(s1,d1+half),(s1,d1-half)]
        pts=[world(t,d,z) for z in (low,high) for t,d in ring]
        return (0,pts,[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])

    walls, rails = [], []
    roof = DECK+.155
    route=plan['route']
    sections=[]
    for a,b in zip(route,route[1:]):
        count=max(1,round((b[0]-a[0])/1.55))
        sections.extend(tuple(x+(y-x)*i/count for x,y in zip(a,b,strict=True)) for i in range(count))
    sections.append(route[-1])
    for k,(a,b) in enumerate(zip(sections,sections[1:])):
        t,c,h=a; q,d,j=b; za,zb=deck_level(t),deck_level(q)
        for lo,hi,slot in ((-1.,-.89,0),(-.89,-.85,3),(-.85,.85,0),(.85,.89,3),(.89,1.,0)):
            walls.append(plane(slot,((t,c+lo*h,za),(q,d+lo*j,zb),(q,d+hi*j,zb),(t,c+hi*h,za))))
        for side in (-1,1):
            x,y=c+side*h,d+side*j; xx,yy=x+side*.19,y+side*.19
            top=plane(2,((t,min(x,xx),roof),(q,min(y,yy),roof),(q,max(y,yy),roof),(t,max(x,xx),roof)))
            walls.append(top)
            # Vertical panels face the traffic channel. The narrow outside band meets the road surface.
            for lo,hi,material in ((0,.52,1),(.52,1,1 if k%4 else 4)):
                points=[world(t,x,za+(roof-za)*lo),world(q,y,zb+(roof-zb)*lo),
                        world(q,y,zb+(roof-zb)*hi),world(t,x,za+(roof-za)*hi)]
                walls.append((material,points,[(0,1,2,3) if side<0 else (3,2,1,0)]))
            walls.append((2,[world(t,xx,DECK),world(q,yy,DECK),world(q,yy,roof),world(t,xx,roof)],
                          [(0,1,2,3) if side>0 else (3,2,1,0)]))
            if t>=MOUTH+1.7:
                x+=side*.08; y+=side*.08
                rails.extend((rail(t,q,x,y,roof+.848,roof+.913,.038),rail(t,q,x,y,roof+.08,roof+.119,.022)))
                n=max(1,round((q-t)/.38))
                for i in range(n):
                    fraction=(i+.5)/n; s=t+(q-t)*fraction; p=x+(y-x)*fraction
                    rails.append(rail(s-.018,s+.018,p,p,roof,roof+.898,.018))
    t,c,h=route[-1]; floor=deck_level(t); tail=t+2.6
    # Short return behind the portal keeps the documented opening visible without exposing an invented underground route.
    walls.append(plane(0,((t,c-h,floor),(tail,c-h,floor),(tail,c+h,floor),(t,c+h,floor))))
    walls.append((4,[world(tail,c-h,floor),world(tail,c+h,floor),world(tail,c+h,-.79),world(tail,c-h,-.79)],[(0,1,2,3)]))
    for side in (-1,1):
        d=c+side*h
        walls.append((1,[world(t,d,floor),world(tail,d,floor),world(tail,d,-.79),world(t,d,-.79)],[(0,1,2,3) if side<0 else (3,2,1,0)]))
    walls.append((1,[world(t,c-h,-.79),world(t,c+h,-.79),world(t,c+h,DECK),world(t,c-h,DECK)],[(3,2,1,0)]))
    return (make_mesh(CUTTING,('Road asphalt.002','SITE322_Clement_cover','SITE322_Clement_kerb',
                               'SITE322_Clement_slab_1','SITE322_Clement_joint'),walls,'00_SITE'),
            make_mesh(RAILS,('SITE322_Clement_navy',),rails,'00_SITE'))


def west_trees(plan):
    import bmesh
    import bpy
    from refine_61a_kingsway342 import world
    from refine_cow_exterior255 import components
    from refine_kingsway_footway344 import CANOPY_MATERIALS, add_trees, copy_mesh, height, local, make_mesh

    retained=[]
    for name, indices in ((TRUNKS,OLD_STEM_GROUPS),(CROWNS,OLD_CROWN_GROUPS)):
        original=bpy.data.objects[name]
        selected=[group for group in components(original) if min(group) in indices]
        assert len(selected)==len(indices)
        vertices=set.union(*(set(group) for group in selected))
        copy=copy_mesh(original,name.replace('SITE344','SITE345').replace('rebuilt_frontage','Kingsway'), '03_PUBLIC_REALM')
        mesh=bmesh.new(); mesh.from_mesh(original.data)
        bmesh.ops.delete(mesh,geom=[v for v in mesh.verts if v.index in vertices],context='VERTS')
        mesh.to_mesh(copy.data); mesh.free(); copy.data.update(); retained.append(copy)
    packets=([],[])
    for row in plan['trees']:
        t,d,wall=row['t'],row['d'],row['wall']
        template=row|{'t':10.,'d':wall-d}
        offset=paving_level(t)-.03-(height(10.,wall-d)-.027)
        for batch, obj in zip(packets,add_trees({'trees':[template]}),strict=True):
            points=[]
            for vert in obj.data.vertices:
                s,p=local(vert.co)
                points.append(world(t+s-10.,min(wall-.24,wall-p),vert.co.z+offset))
            faces=[tuple(reversed(face.vertices[:])) for face in obj.data.polygons]
            batch.append(([face.material_index for face in obj.data.polygons],points,faces))
            mesh=obj.data; bpy.data.objects.remove(obj,do_unlink=True); bpy.data.meshes.remove(mesh)
    stem=make_mesh(STEMS,('SITE322_Clement_aggregate',),packets[0],'03_PUBLIC_REALM')
    canopy=make_mesh(LEAVES,CANOPY_MATERIALS,packets[1],'03_PUBLIC_REALM')
    for face in canopy.data.polygons: face.use_smooth=True
    return retained+[stem,canopy]


def verify_fit():
    import bpy
    from mathutils import Vector
    from refine_61a_kingsway342 import world
    from refine_stc_entrance294 import ray_tree
    from integrate_exterior_round194 import update_scene

    plan=geometry_plan()
    scene=update_scene()
    if scene is None: scene=bpy.data.scenes['00_CAMPUS_COMPLETE']
    graph=bpy.context.evaluated_depsgraph_get()
    down=Vector((0,0,-1))
    def strike(s,d):
        hit, point, normal, _, obj, _=scene.ray_cast(graph,world(s,d,.35),down,distance=6.)
        assert hit and normal.z>.88,(s,d,point,obj.name if hit else None)
        return obj.name,point.z
    crest=plan['pedestrianCrossingStationM']-.3
    owner, elevation = strike(crest,15.4)
    assert owner==ROAD_FIT and abs(elevation-DECK)<1e-5
    ramp_count=0
    for a,b in zip(plan['route'],plan['route'][1:]):
        for fraction in (.18,.5,.82):
            s,c,h=(x+(y-x)*fraction for x,y in zip(a,b,strict=True))
            for shift in (-.64,0,.64):
                name,z=strike(s,c+h*shift)
                assert name==CUTTING and abs(z-deck_level(s))<.052,(s,c+h*shift,name,z,deck_level(s))
                ramp_count+=1
            for shift in (-1,1):
                name,z=strike(s,c+(h+.60)*shift)
                assert name==ROAD_FIT and abs(z-DECK)<1e-5,(s,shift,name,z)
    path_count=0
    for a,b in zip(plan['westKerb'],plan['westKerb'][1:]):
        for f in (.22,.54,.83):
            s,d=(x+(y-x)*f for x,y in zip(a,b,strict=True))
            for dist in (.30,.82,1.21):
                name,z=strike(s,d+dist)
                assert name==WEST and paving_level(s)-.03<=z<=paving_level(s)+.013,(s,d+dist,name,z)
                path_count+=1
    tree_floor=ray_tree(bpy.data.objects[WEST]); tree_trunks=ray_tree(bpy.data.objects[STEMS])
    for entry in plan['trees']:
        s,d=entry['t'],entry['d']; source=world(s,d,.32)
        soil,_,_,_=tree_floor.ray_cast(source,down,.4)
        stem,_,_,_=tree_trunks.ray_cast(source-Vector((0,0,.50)),-down,.5)
        assert soil and stem and .003<soil.z-stem.z<.020,(entry,soil,stem)
    return {k:plan[k] for k in ('westPavingAreaM2','openCuttingAreaM2','streetAsphaltRetiredM2','pedestrianCrossingStationM','trees')} | {
            'rampDeckProbes':ramp_count,'westPathProbes':path_count,'visibleRampLengthM':PORTAL-MOUTH,
            'portalDeckDepthM':DEPTH,'reusedMaterialMaps':True}


def sources():
    from integrate_campus284 import read,sha

    record=read(EVIDENCE)
    paths={Path(__file__),EVIDENCE,ROOT/'web/tools/refine_kingsway_footway344.py'}
    for file in [record['sitePlan'],record['roadTopology'],*record['references']]:
        path=ROOT/file['file']; assert sha(path)==file['sha256'],path
        paths.add(path)
    return {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(paths)}


def baseline():
    from integrate_campus284 import read,sha

    proof=read(BASE_PROOF/'building-refinement.json'); independent=read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE)==proof['sourceModelSha256']==independent['sourceModelSha256']==BASE_SHA
    rooms=proof['retainedIndependentRooms']+proof['independentRooms']; assert len(rooms)==33 and independent['roomMembershipsProtected']==65
    return proof,rooms


def build():
    import bpy
    from integrate_campus284 import read,sha,write
    from integrate_exterior_round194 import integrate,object_fingerprint,set_layer_hidden,update_scene
    from refine_portsmouth_exterior207 import material_fingerprint

    prev,rooms=baseline(); assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False); update_scene()
    plan=geometry_plan()
    site=[carve(bpy.data.objects[a],b,plan['replacements'][a]) for a,b in ((ROAD,ROAD_FIT),(DATUM,DATUM_FIT))]
    site.extend([west_paving(plan),*cut_structure(plan)])
    landscape=west_trees(plan)
    for name in (ROAD,DATUM,TRUNKS,CROWNS):
        original=bpy.data.objects[name];original.hide_render=True;set_layer_hidden(original,True)
    update_scene(); fit=verify_fit()
    print('KINGSWAY345', {k:v for k,v in fit.items() if k!='trees'},flush=True)
    source_hashes=sources()
    reports=[]
    scope='Restore the open Strand Underpass exit cutting and west Kingsway footway, registered to the surrounding traffic and pedestrian surfaces.'
    for code,owner,folder,archived,objects in (('SITE','00_SITE','cutting',[ROAD,DATUM],site),
                                                ('LANDSCAPE','03_PUBLIC_REALM','west-trees',[TRUNKS,CROWNS],landscape)):
        component=OUTPUT/folder/'component.blend';component.parent.mkdir(parents=True,exist_ok=True)
        bpy.data.libraries.write(str(component),set(objects),compress=True,fake_user=True)
        audit=component.with_name('audit.json');bindings={obj.name:list(obj.data.materials.keys()) for obj in objects}
        write(audit,{'version':345,'building':code,'destinationCollection':owner,'baselineSha256':BASE_SHA,
                     'componentPath':component.relative_to(ROOT).as_posix(),'componentSha256':sha(component),
                     'archivedObjects':archived,'changedObjects':[],'addedObjects':list(bindings),
                     'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
                     'replacementMaterialBindings':bindings,'reusedMaterialGraphs':{
                         name:material_fingerprint(bpy.data.materials[name]) for name in sorted({n for names in bindings.values() for n in names})},
                     'sourceHashes':source_hashes,'scope':scope,'fit':fit,'limitations':read(EVIDENCE)['limitations']})
        reports.append((code,audit.relative_to(ROOT).as_posix(),owner))
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,version=345,reports=reports,scope=scope)
    record=read(OUTPUT/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene'): record[key]=prev[key]
    record['retainedIndependentRooms']=rooms
    write(OUTPUT/'building-refinement.json',record)


def verify_campus():
    from types import SimpleNamespace
    from integrate_campus284 import read,sha
    from integrate_campus299 import verify_model_integration

    _,rooms=baseline()
    audits={code:read(OUTPUT/folder/'audit.json') for code,folder in (('SITE','cutting'),('LANDSCAPE','west-trees'))}
    for audit in audits.values():
        assert audit['sourceHashes']==sources() and sha(ROOT/audit['componentPath'])==audit['componentSha256']
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,[('SITE',SimpleNamespace(verify_fit=verify_fit),None)],audits,
                             protected_independent_rooms=rooms)


if __name__ == '__main__':
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    build()
