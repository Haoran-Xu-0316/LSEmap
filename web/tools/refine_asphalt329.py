"""Deduplicate registered, same-grade asphalt crossings on the accepted v328 model."""

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
import refine_aldwych_asphalt328 as previous


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v328-verified/LSE_campus_detailed_v328.blend'
BASE_SHA = '29aa360e96595ddaa1310287009c57300c6bc9b787326791480f45f54a1f85aa'
STAGE = BASE.parent / 'stage328' / 'independent-verification.json'
OUT = ROOT / 'result/blender/asphalt329'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
STRATEGY = ROOT / 'data/collections/streets/raw/public_realm_strategy_2022.pdf'
LEGACY_CONTACT = ROOT / 'result/blender/street-ground234/dedup-plan.json'
PRIOR_AUDIT = previous.OUT / 'audit.json'
GRADE = previous.GRADE
SOURCE = previous.REPLACEMENT
ROAD = previous.ROAD
COLLECTION = previous.COLLECTION
REPLACEMENT = 'SITE329_asphalt_footways_without_verified_crossing_duplicates'
VEHICLE_HIGHWAYS = {'primary','secondary','tertiary','residential','unclassified','service',
                    'living_street','primary_link','secondary_link','tertiary_link'}
MESH_AXIS_PRECISION = .00003
AREA_PRECISION = .0001


def open_baseline():
    import bpy
    from refine_aldwych327 import campus

    proof = read(STAGE)
    assert proof['freshBlenderProcess'] and proof['status'] == 'passed-bounded-integration'
    assert sha(BASE) == proof['sourceModelSha256'] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return campus()


def geos(function, value):
    assert function in {'plan','verify_cut'}
    command = ('import json,sys; import refine_asphalt329 as script; '
               f'json.dump(script.{function}(json.load(sys.stdin)),sys.stdout)')
    result = subprocess.run([str(previous.PYTHON),'-B','-c',command], cwd=ROOT/'web/tools',
                            input=json.dumps(value), text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def mapped_asphalt_sources(site):
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union

    carriageways, footways = [], []
    for record in site['roads']:
        if record['geometry']['type'] != 'LineString':
            continue
        points = record['geometry']['coordinates']
        tags = record['properties']
        highway = tags.get('highway')
        if (highway in VEHICLE_HIGHWAYS and tags.get('tunnel','no') == 'no'
                and str(tags.get('layer','0')) == '0'):
            carriageways.append((record,LineString(points)))
        if highway != 'footway' or tags.get('surface') != 'asphalt' or tags.get('name'):
            continue
        # Redeclare the accepted v209 source strip only for provenance matching.
        # The clip itself is computed from the two native meshes.
        strips = []
        for a,b in zip(points,points[1:]):
            length = math.dist(a,b)
            if length <= .1:
                continue
            dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
            strips.append(Polygon(((a[0]-.025*dx-.8*dy,a[1]-.025*dy+.8*dx),
                                   (b[0]+.025*dx-.8*dy,b[1]+.025*dy+.8*dx),
                                   (b[0]+.025*dx+.8*dy,b[1]+.025*dy-.8*dx),
                                   (a[0]-.025*dx+.8*dy,a[1]-.025*dy-.8*dx))))
        if strips:
            footways.append((record,unary_union(strips)))
    return carriageways,footways


def classify(region, carriageways, footways, legacy):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    centre = region.representative_point()
    candidates = sorted(carriageways,key=lambda item:item[1].distance(centre))
    road, alignment = candidates[0]
    road_tags = road['properties']
    street = road_tags.get('name')
    if not street:
        nearby = min((row for row in candidates if row[0]['properties'].get('name')),
                     key=lambda item:item[1].distance(centre))[0]
        street = nearby['properties']['name'] + ' side access'
    tracks = [(item,shape) for item,shape in footways if shape.intersection(region).area > 1e-6]
    crossings = unary_union([shape for item,shape in tracks if item['properties'].get('footway') == 'crossing'])
    other_roles = unary_union([shape for item,shape in tracks if item['properties'].get('footway') != 'crossing'])
    uncovered = region.difference(crossings.union(other_roles)).area
    selected = Polygon()
    reason = ''
    if legacy.covers(region) and region.area < .04:
        disposition = 'retained-contact-band'
        reason = 'The v234 boundary plan deliberately retains the 1 mm contact band for production coordinate quantization.'
    elif road_tags.get('surface') != 'asphalt':
        disposition = 'retained-unconfirmed-service-surface'
        reason = 'The directly registered service way has no surface tag or independent surface evidence for this driveway.'
    elif crossings.is_empty or uncovered > max(.001,region.area*.00012):
        disposition = 'retained-insufficient-crossing-registration'
        reason = 'The native overlap extends beyond the registered crossing evidence.'
    else:
        selected = region.difference(other_roles)
        if region.area-selected.area > AREA_PRECISION:
            disposition = 'crossing-only'
            reason = 'Mapped sidewalk, traffic refuge or unclassified pedestrian connector portions retain their native ownership.'
        else:
            disposition = 'crossing'
            selected = region
    return selected, {
        'street':street, 'roadWay':road['id'], 'roadSurface':road_tags.get('surface'),
        'roadwayCentrelineDistanceMetres':round(alignment.distance(centre),4),
        'footwayEvidence':[{'way':item['id'],'role':item['properties'].get('footway','unclassified connector'),
                            'crossing':item['properties'].get('crossing'),
                            'markings':item['properties'].get('crossing:markings'),
                            'registeredSquareMetres':round(region.intersection(shape).area,8)} for item,shape in tracks],
        'witnessXY':[round(centre.x,5),round(centre.y,5)], 'sourceOverlapSquareMetres':round(region.area,8),
        'cutSquareMetres':round(selected.area,8), 'retainedSquareMetres':round(region.area-selected.area,8),
        'disposition':disposition, 'reason':reason,
    }


def sample_surfaces(source, road, regions, cut, source_rows, road_rows):
    from shapely.geometry import Point
    from shapely.prepared import prep
    from shapely.strtree import STRtree

    old_source = [previous.polygon(face) for face in source_rows]
    old_road = [previous.polygon(face) for face in road_rows]
    foot_tree, road_tree = STRtree(old_source),STRtree(old_road)
    covered_foot,covered_road,covered_cut = prep(source),prep(road),prep(cut)
    foot_boundary,road_boundary,cut_boundary = source.boundary,road.boundary,cut.boundary
    result = []
    uv_errors = []

    def add(kind, point):
        if min(edge.distance(point) for edge in (foot_boundary,road_boundary,cut_boundary)) < .00011:
            return
        r,f,c = covered_road.covers(point),covered_foot.covers(point),covered_cut.covers(point)
        if not r and not f:
            return
        result.append([kind,point.x,point.y,r,f and not c])
        if c:
            foot_ids = foot_tree.query(point,predicate='within')
            road_ids = road_tree.query(point,predicate='within')
            assert r and f and len(foot_ids) and len(road_ids)
            road_uv = previous.uv_at(road_rows[int(road_ids[0])],point.coords[0],'MetricUV')
            foot_uv = previous.uv_at(source_rows[int(foot_ids[0])],point.coords[0],'MetricUV')
            uv_errors.extend(abs(a-b) for a,b in zip(road_uv,foot_uv,strict=True))

    for region, selected in regions:
        centre = region.representative_point()
        add('witness',centre)
        if not selected.is_empty:
            add('trimmed-region',selected.representative_point())
        retained = region.difference(selected)
        if retained.area > AREA_PRECISION:
            add('preserved-region',retained.representative_point())
        bounds = region.bounds
        for i in range(math.ceil((bounds[2]-bounds[0]+1.18)/.41)):
            for j in range(math.ceil((bounds[3]-bounds[1]+1.18)/.41)):
                point = Point(bounds[0]-.57+.41*i,bounds[1]-.58+.41*j)
                if region.distance(point) < .58:
                    add('interior' if region.covers(point) else 'neighbor',point)
        if selected.is_empty:
            continue
        from shapely import get_parts
        for part in get_parts(selected):
            if part.geom_type != 'Polygon' or part.area <= AREA_PRECISION:
                continue
            for ring in (part.exterior,*part.interiors):
                for a,b in zip(ring.coords,list(ring.coords)[1:]):
                    dx,dy = b[0]-a[0],b[1]-a[1]
                    span = math.hypot(dx,dy)
                    stations = math.ceil(span/.57)
                    for index in range(stations):
                        f = (index+.5)/stations
                        for offset in (-.037,.037):
                            add('transition',Point(a[0]+dx*f-offset*dy/span,a[1]+dy*f+offset*dx/span))
    maximum = max(uv_errors)
    assert maximum < .00006, maximum
    return result,round(maximum,9)


def plan(data):
    from shapely import constrained_delaunay_triangles, get_parts, orient_polygons
    from shapely.geometry import mapping, shape
    from shapely.ops import unary_union

    source_polygons = [previous.polygon(face) for face in data['source']]
    source = unary_union(source_polygons)
    road = unary_union([previous.polygon(face) for face in data['road']])
    all_overlap = source.intersection(road)
    actual = sorted([area for area in get_parts(all_overlap) if area.geom_type == 'Polygon' and area.area > AREA_PRECISION],
                    key=lambda area:-area.area)
    assert len(actual) == 35 and abs(sum(z.area for z in actual)-344.55040846) < .0000001
    carriageways,footways = mapped_asphalt_sources(read(SITE))
    legacy = shape(read(LEGACY_CONTACT)['scopeGeometry']).buffer(MESH_AXIS_PRECISION)
    classified = [classify(region,carriageways,footways,legacy) for region in actual]
    selected = unary_union([cut for cut,_ in classified if not cut.is_empty])
    assert 310 < selected.area < 344.55040846
    changes = {}
    for row,area in zip(data['source'],source_polygons,strict=True):
        if area.intersection(selected).area <= 1e-10:
            continue
        residue = constrained_delaunay_triangles(area.difference(selected))
        changes[str(row['face'])] = [list(orient_polygons(piece).exterior.coords)[:-1]
                                     for piece in residue.geoms if piece.area > 1e-11]
    probes,uv_difference = sample_surfaces(source,road,list(zip(actual,[cut for cut,_ in classified],strict=True)),
                                            selected,data['source'],data['road'])
    scope = [{'region':i,'overlap':mapping(region),'cut':mapping(cut),**row}
             for i,(region,(cut,row)) in enumerate(zip(actual,classified,strict=True),1)]
    return {'clipGeometry':mapping(selected), 'regions':scope, 'changes':changes, 'probes':probes,
            'materialUvDifferenceMetres':uv_difference,
            'retainedPreviousRoundoffOverlapSquareMetres':round(all_overlap.area-sum(z.area for z in actual),9)}


def native_inputs():
    import bpy

    return {role:previous.face_records(bpy.data.objects[name]) for role,name in (('source',SOURCE),('road',ROAD))}


def verify_cut(data):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    mask = shape(data['clipGeometry'])
    source = {row['face']:row for row in data['source']}
    shapes = {index:previous.polygon(row) for index,row in source.items()}
    edited = set(data['changedFaceIndices'])
    retained = Counter(previous.face_signature(row) for i,row in source.items() if i not in edited)
    envelopes = {i:shapes[i].buffer(MESH_AXIS_PRECISION) for i in edited}
    peak_uv, fragments, shared_edges = 0,0,0
    output = []
    for row in data['replacement']:
        footprint = previous.polygon(row)
        output.append(footprint)
        signature = previous.face_signature(row)
        if retained[signature] > 0:
            retained[signature] -= 1
            continue
        parents = [index for index,area in envelopes.items() if area.covers(footprint)]
        assert parents, row['face']
        # A sub-pixel remnant may touch two UV charts. Prefer the face with
        # the largest exact intersection and check all plausible chart values.
        parents.sort(key=lambda i:-shapes[i].intersection(footprint).area)
        for index in parents:
            parent = source[index]
            assert row['materialIndex'] == parent['materialIndex'] and row['smooth'] == parent['smooth']
            assert {p[2] for p in row['points']} == {p[2] for p in parent['points']}
            for name,uvs in row['uvs'].items():
                for point,uv in zip(row['points'],uvs,strict=True):
                    expected = previous.uv_at(parent,point,name)
                    peak_uv = max(peak_uv,*(abs(a-b) for a,b in zip(uv,expected,strict=True)))
        shared_edges += len(parents)>1
        fragments += 1
    assert not +retained and fragments and peak_uv < .000045, (retained,peak_uv)

    original = unary_union(list(shapes.values()))
    road = unary_union([previous.polygon(row) for row in data['road']])
    result = unary_union(output)
    ideal = original.difference(mask)
    expected_edge = ideal.boundary.buffer(MESH_AXIS_PRECISION)
    coverage = original.union(road).symmetric_difference(result.union(road))
    residual = result.intersection(mask)
    unchanged_overlap = road.intersection(original).difference(mask)
    unselected_change = unchanged_overlap.symmetric_difference(road.intersection(result).difference(mask))
    # Measure cumulative float32 error and prove its location at the expected seams.
    difference = ideal.symmetric_difference(result)
    assert difference.difference(expected_edge).area < 1e-10, difference.area
    assert max(coverage.area,residual.area,unselected_change.area) < .003, (coverage.area,residual.area,unselected_change.area)
    return {
        'removedCoplanarAreaSquareMetres':round(original.area-result.area,8),
        'registeredOverlapSquareMetres':round(mask.area,8),
        'residualFloat32OverlapSquareMetres':round(residual.area,9),
        'globalAsphaltCoverageChangeSquareMetres':round(coverage.area,9),
        'unselectedOverlapChangeSquareMetres':round(unselected_change.area,9),
        'maximumUvError':round(peak_uv,9),
        'unchangedSourceFaces':len(source)-len(edited), 'newClippedFaceFragments':fragments,
        'sharedEdgeFragmentsVerified':shared_edges,
    }


def protected():
    import bpy
    from integrate_exterior_round194 import object_fingerprint
    from refine_portsmouth_exterior207 import material_fingerprint

    names = (SOURCE,ROAD,*previous.ORIGINAL_PAVING,'SITE321_Remnant_Street_graded_stone_landings',
             'SITE321_Remnant_Street_muted_tactile_slabs','SITE321_Remnant_Street_crossing_studs')
    objects = {name:object_fingerprint(bpy.data.objects[name]) for name in names}
    materials = {material.name:material_fingerprint(material) for name in names
                 for material in bpy.data.objects[name].data.materials}
    source,road = (tuple(materials[mat.name] for mat in bpy.data.objects[name].data.materials)
                   for name in (SOURCE,ROAD))
    assert source == road and len(source) == 1
    return {'geometry':objects,'materials':materials}


def activate(installed):
    import bpy
    from integrate_exterior_round194 import set_layer_hidden
    from refine_aldwych327 import campus

    for name,hidden in ((SOURCE,installed),(REPLACEMENT,not installed)):
        obj = bpy.data.objects[name]
        obj.hide_render = hidden
        set_layer_hidden(obj,hidden)
    return campus()


def verify_fit(audit=None, inputs=None):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from refine_aldwych327 import DOWN,campus

    audit = audit or read(OUT/'audit.json')
    _,graph = campus()
    assert bpy.data.objects[SOURCE].hide_render and bpy.data.objects[SOURCE].hide_get()
    assert not bpy.data.objects[ROAD].hide_render and not bpy.data.objects[REPLACEMENT].hide_render
    assert protected() == audit['protected']
    road,walk = (BVHTree.FromObject(bpy.data.objects[name],graph) for name in (ROAD,REPLACEMENT))
    counts,peak = Counter(),0
    for name,x,y,has_road,has_walk in audit['probes']:
        p = Vector((x,y,.225))
        points = [tree.ray_cast(p,DOWN,.33)[0] for tree in (road,walk)]
        assert tuple(v is not None for v in points) == (has_road,has_walk), (name,x,y,points,has_road,has_walk)
        assert has_road or has_walk
        peak = max(peak,*(abs(v.z-GRADE) for v in points if v is not None))
        counts[name] += 1
    assert peak < .000001 and counts['trimmed-region'] >= 25 and counts['preserved-region'] >= 8 and counts['transition'] > 450
    facts = geos('verify_cut',(inputs or native_inputs()) |
                {'clipGeometry':audit['clipGeometry'], 'changedFaceIndices':audit['changedFaceIndices'],
                 'replacement':previous.face_records(bpy.data.objects[REPLACEMENT])})
    return facts | {'nativeGradeProbes':dict(counts),'maximumGradeDeviationMetres':round(peak,8),
                    'unchangedAldwychFootwayGradeMetres':GRADE,
                    'differentLayerMetricUvErrorMetres':audit['materialUvDifferenceMetres'],
                    'newImageTextures':0}


def build():
    import bpy
    from integrate_exterior_round194 import object_fingerprint

    OUT.mkdir(parents=True,exist_ok=True)
    open_baseline()
    images = set(bpy.data.images.keys())
    original = bpy.data.objects[SOURCE]
    assert not original.hide_render and not original.hide_get() and original.users_collection[0].name == COLLECTION
    inputs = native_inputs()
    originals = protected()
    split = geos('plan',inputs)
    changes = split.pop('changes')
    # Reuse the accepted v328 remeshing and UV interpolation before registering this replacement.
    replacement = previous.build_replacement(original,changes,inputs['source'])
    replacement.name = replacement.data.name = REPLACEMENT
    replacement['originalObject'] = SOURCE
    replacement['webGeometrySource'] = original.get('webGeometrySource',previous.SOURCE)
    source_files = (STAGE,SITE,STRATEGY,LEGACY_CONTACT,PRIOR_AUDIT)
    street_totals = defaultdict(lambda:{'regions':0,'cutSquareMetres':0.0,'retainedSquareMetres':0.0})
    for region in split['regions']:
        record = street_totals[region['street']]
        record['regions'] += 1
        record['cutSquareMetres'] += region['cutSquareMetres']
        record['retainedSquareMetres'] += region['retainedSquareMetres']
    audit = {
        'version':329, 'building':'SITE', 'destinationCollection':COLLECTION, 'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),
        'addedObjects':[REPLACEMENT], 'archivedObjects':[SOURCE], 'changedObjects':[],
        'replacementMaterialBindings':{REPLACEMENT:[m.name for m in replacement.data.materials]},
        'webGeometrySources':{REPLACEMENT:replacement['webGeometrySource']}, 'newMaterialGraphs':{},
        'protected':originals, 'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in source_files},
        'changedFaceIndices':[int(i) for i in changes], 'streetTotals':street_totals,
        'gallerySuggestions':[{'code':'CAMPUS','name':'portugal-serle-asphalt-crossing',
                               'label':'Portugal Street东端过街接边',
                               'view':{'position':[170,14,-87],'target':[162.8,1.2,-91.2],'fov':51}}],
        'classificationNotes':[
            'The registers use the native mesh footprint. OSM crossing, sidewalk and traffic-island tags identify surface roles independently of the mesh name.',
            'LSE’s survey photographs at the eastern Portugal Street gateway show dark asphalt and adjacent light paving and kerbs. The tagged crossing at Serle Street and its roadway are asphalt; the footways at the corner are not part of that cut.',
            'The flat v328 relative datum is inherited. Survey photographs support pavement and road roles and do not measure drainage. Existing grade, adjacent sidewalks, refuge geometry, drainage and marking objects are preserved.',
        ],
        'scope':'Remove independently supported duplicate asphalt on registered through-road crossings. Keep conflicting pedestrian roles, unconfirmed service surfaces, and the v234 contact bands.',
        **split,
    }
    activate(True)
    audit['fit'] = verify_fit(audit,inputs)
    audit['addedFingerprints'] = {REPLACEMENT:object_fingerprint(replacement)}
    assert images == set(bpy.data.images.keys())
    bpy.data.libraries.write(str(COMPONENT),{replacement},fake_user=True,compress=True)
    audit['componentSha256'] = sha(COMPONENT)
    write(OUT/'audit.json',audit)
    print('ASPHALT329_BUILT',audit['fit'],flush=True)


def render_views():
    import bpy
    from mathutils import Vector
    from refine_aldwych327 import campus

    source,_ = campus()
    review = bpy.data.scenes.new('Campus asphalt crossing comparison')
    crops = (
        ('portugal-serle', (161.2,86.4,43), (163.63,90.40,.024), 24.0),
        ('kingsway-great-queen', (-207,178,47), (-201.7,192.2,.024), 41.5),
    )
    for obj in source.objects:
        if obj.type != 'MESH' or (obj.hide_render and obj.name != SOURCE):
            continue
        bounds = [obj.matrix_world@Vector(point) for point in obj.bound_box]
        if not any(max(p.x for p in bounds) > aim[0]-55 and min(p.x for p in bounds) < aim[0]+55
                   and max(p.y for p in bounds) > aim[1]-55 and min(p.y for p in bounds) < aim[1]+55
                   for _,_,aim,_ in crops):
            continue
        review.collection.objects.link(obj)
    camera = bpy.data.objects.new('Asphalt crossing camera',bpy.data.cameras.new('Asphalt crossing camera'))
    review.collection.objects.link(camera)
    review.camera = camera
    camera.data.type = 'ORTHO'
    world = bpy.data.worlds.new('Asphalt crossing daylight')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.65,.74,.91,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .59
    review.world = world
    light = bpy.data.lights.new('Asphalt crossing sun','SUN')
    light.energy,light.angle = 2.25,.11
    sun = bpy.data.objects.new('Asphalt crossing sun',light)
    review.collection.objects.link(sun)
    sun.rotation_euler = Vector((.41,-.57,-.91)).to_track_quat('-Z','Y').to_euler()
    review.render.engine = 'CYCLES'
    review.cycles.samples,review.cycles.use_denoising = 12,True
    review.render.threads_mode,review.render.threads = 'FIXED',2
    review.render.resolution_x,review.render.resolution_y,review.render.resolution_percentage = 1000,740,100
    review.render.image_settings.file_format = 'PNG'
    views = {}
    for name,eye,aim,scale in crops:
        camera.location = eye
        camera.rotation_euler = (Vector(aim)-Vector(eye)).to_track_quat('-Z','Y').to_euler()
        camera.data.ortho_scale = scale
        for installed,label in ((False,'before'),(True,'after')):
            activate(installed)
            bpy.context.window.scene = review
            path = OUT / f'{name}-{label}.png'
            review.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=review.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 4
    return views


def review():
    import bpy
    from integrate_exterior_round194 import object_fingerprint

    open_baseline()
    audit = read(OUT/'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT/path) == digest for path,digest in audit['sourceHashes'].items())
    inputs = native_inputs()
    images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (source,target):
        assert source.objects == [REPLACEMENT]
        target.objects = list(source.objects)
    obj = target.objects[0]
    bpy.data.collections[COLLECTION].objects.link(obj)
    for i,name in enumerate(audit['replacementMaterialBindings'][REPLACEMENT]):
        obj.data.materials[i] = bpy.data.materials[name]
    activate(True)
    assert object_fingerprint(obj) == audit['addedFingerprints'][REPLACEMENT]
    assert verify_fit(audit,inputs) == audit['fit'] and set(bpy.data.images.keys()) == images
    views = render_views()
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-asphalt-crossings-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA, 'componentSha256':audit['componentSha256'], 'fit':audit['fit'], 'views':views,
    })
    print('ASPHALT329_REOPENED',audit['fit'],flush=True)


if __name__ == '__main__':
    build()
