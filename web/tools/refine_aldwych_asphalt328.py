"""Remove the one verified overlap between the Aldwych asphalt layers."""

from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v327-verified/LSE_campus_detailed_v327.blend'
BASE_SHA = '9a7b43fcf77dc351ebbc30f428222c8f0dbd6a7e4333b17b567989474a606c42'
STAGE = BASE.parent / 'stage327'
EVIDENCE = ROOT / 'result/blender/aldwych327/carriageway-band-inspection.json'
OUT = ROOT / 'result/blender/aldwych-asphalt328'
COMPONENT = OUT / 'component.blend'
PYTHON = Path('/opt/anaconda3/envs/MachineLearning/bin/python')
COLLECTION = '03_PUBLIC_REALM'
SOURCE = 'SITE321_asphalt_footways_without_duplicate_Remnant_crossing'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
REPLACEMENT = 'SITE328_asphalt_footways_with_aldwych_overlap_removed'
GRADE = .024
ORIGINAL_PAVING = ('BUSH326_aldwych_paving', 'BUSH327_aldwych_flagstones',
                   'SITE316_footway_outside_Grange_Court', 'SITE217_mapped_footway_edge')


def open_baseline():
    import bpy
    from refine_aldwych327 import campus

    report = read(STAGE / 'independent-verification.json')
    assert report['freshBlenderProcess'] and report['status'] == 'passed-bounded-integration'
    assert sha(BASE) == report['sourceModelSha256'] == BASE_SHA
    assert read(STAGE / 'building-refinement.json')['sourceModelSha256'] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return campus()


def face_records(obj):
    """Capture the native vertices and per-corner UVs without evaluating a rebuild."""
    from mathutils import Matrix

    mesh = obj.data
    assert obj.matrix_world == Matrix.Identity(4) and not obj.modifiers
    records = []
    for face in mesh.polygons:
        points = [list(mesh.vertices[i].co) for i in face.vertices]
        assert len(points) == 3 and face.normal.z > .996, (obj.name, face.index)
        assert all(abs(p[2]-GRADE) < .000001 for p in points), (obj.name, face.index)
        records.append({'face':face.index, 'points':points,
                        'uvs':{layer.name:[list(layer.data[i].uv) for i in face.loop_indices]
                               for layer in mesh.uv_layers},
                        'materialIndex':face.material_index, 'smooth':face.use_smooth})
    return records


def polygon(record):
    from shapely.geometry import Polygon

    shape = Polygon([point[:2] for point in record['points']])
    assert shape.is_valid and shape.area > 1e-10, record['face']
    return shape


def geos(operation, data):
    """Use the existing MachineLearning GEOS build for polygon arithmetic."""
    assert operation in ('plan_cut', 'verify_cut')
    worker = ('import json, sys; import refine_aldwych_asphalt328 as script; '
              f'json.dump(script.{operation}(json.load(sys.stdin)), sys.stdout)')
    process = subprocess.run([str(PYTHON), '-B', '-c', worker], cwd=ROOT/'web/tools',
                             input=json.dumps(data), text=True, capture_output=True, check=False)
    if process.returncode:
        raise RuntimeError(process.stderr.strip())
    return json.loads(process.stdout)


def plan_cut(record):
    from shapely import constrained_delaunay_triangles, get_parts, orient_polygons
    from shapely.geometry import Point, mapping
    from shapely.ops import unary_union

    source = [polygon(face) for face in record['source']]
    road = unary_union([polygon(face) for face in record['road']])
    footprint = unary_union(source)
    originals = [Point(x,y) for x,y,_ in record['proven']]
    overlaps = [child for child in get_parts(road.intersection(footprint))
                if child.geom_type == 'Polygon' and child.area > 1e-9]
    active = [part for part in overlaps if any(part.covers(point) for point in originals)]
    assert len(active) == 1 and all(active[0].contains(p) for p in originals), 'Different overlap components'
    mask = active[0]

    changes = {}
    for parent, shape in zip(record['source'], source, strict=True):
        if shape.intersection(mask).area <= 1e-9:
            continue
        residue = constrained_delaunay_triangles(shape.difference(mask))
        triangles = [list(orient_polygons(piece).exterior.coords)[:-1]
                     for piece in residue.geoms if piece.area > 1e-11]
        changes[str(parent['face'])] = triangles
    assert len(changes) == 6 and 21 < mask.area < 22

    x0, y0, x1, y1 = mask.bounds
    samples = [['original', point.x, point.y, True, True] for point in originals]

    def sample(label, x, y):
        p = Point(x,y)
        if min(footprint.boundary.distance(p), road.boundary.distance(p), mask.boundary.distance(p)) < .00012:
            return
        can_use_road = road.covers(p)
        can_use_walk = footprint.covers(p)
        if can_use_road or can_use_walk:
            samples.append([label,x,y,can_use_road,can_use_walk and not mask.covers(p)])

    spacing = .37
    for i in range(math.ceil((x1-x0+3)/spacing)):
        for j in range(math.ceil((y1-y0+3)/spacing)):
            x,y = x0-1.47+spacing*i, y0-1.36+spacing*j
            p = Point(x,y)
            if mask.distance(p) < 1.6:
                sample('band' if mask.covers(p) else 'adjacent',x,y)
    for ring in (mask.exterior, *mask.interiors):
        for a,b in zip(ring.coords, list(ring.coords)[1:]):
            dx,dy = b[0]-a[0], b[1]-a[1]
            length = math.hypot(dx,dy)
            for k in range(math.ceil(length/.34)):
                f = (k+.5)/math.ceil(length/.34)
                for signed in (-.018, -.05, .018, .05):
                    sample('transition',a[0]+dx*f-signed*dy/length,a[1]+dy*f+signed*dx/length)

    return {'clipGeometry':mapping(mask), 'area':mask.area, 'changedFaces':changes,
            'unrelatedOverlapArea':sum(part.area for part in overlaps if part is not mask),
            'unrelatedOverlapComponents':len(overlaps)-1, 'pairedSurfaceProbes':samples}


def uv_at(source, point, layer_name):
    a,b,c = source['points']
    dx,dy = point[0]-a[0], point[1]-a[1]
    ux,uy = b[0]-a[0], b[1]-a[1]
    vx,vy = c[0]-a[0], c[1]-a[1]
    determinant = ux*vy-uy*vx
    u,v = (dx*vy-dy*vx)/determinant, (ux*dy-uy*dx)/determinant
    uv = source['uvs'][layer_name]
    return [uv[0][i]+u*(uv[1][i]-uv[0][i])+v*(uv[2][i]-uv[0][i]) for i in range(2)]


def face_signature(face):
    # Preserve face winding and tolerate a change of starting corner on serialization.
    corners = tuple(tuple(point)+tuple(value for name in sorted(face['uvs']) for value in face['uvs'][name][i])
                    for i,point in enumerate(face['points']))
    return face['materialIndex'],face['smooth'],min(corners[i:]+corners[:i] for i in range(len(corners)))


def verify_cut(record):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    mask = shape(record['clipGeometry'])
    source = {row['face']:polygon(row) for row in record['source']}
    removed_source_faces = set(record['changedFaceIndices'])
    road = unary_union([polygon(row) for row in record['road']])
    original = unary_union(list(source.values()))
    originals = {i:row for i,row in enumerate(record['source'])}
    retained = Counter(face_signature(row) for row in originals.values() if row['face'] not in removed_source_faces)
    active = {i:source[i].buffer(.000018) for i in removed_source_faces}
    output = []
    peak_uv_error, fragments = 0, 0
    for row in record['replacement']:
        actual = polygon(row)
        output.append(actual)
        signature = face_signature(row)
        if retained[signature] > 0:
            retained[signature] -= 1
            continue
        parent_ids = [index for index, parent in active.items() if parent.covers(actual)]
        assert len(parent_ids) == 1, (row['face'],parent_ids)
        parent = originals[parent_ids[0]]
        assert row['materialIndex'] == parent['materialIndex'] and row['smooth'] == parent['smooth']
        assert {p[2] for p in row['points']} == {p[2] for p in parent['points']}
        for name,uvs in row['uvs'].items():
            for point,uv in zip(row['points'],uvs,strict=True):
                expected = uv_at(parent,point,name)
                peak_uv_error = max(peak_uv_error,*(abs(a-b) for a,b in zip(uv,expected,strict=True)))
        fragments += 1
    assert not +retained and fragments and peak_uv_error < .00002, (retained,peak_uv_error)
    result = unary_union(output)
    residual = result.intersection(mask).area
    coverage = original.union(road).symmetric_difference(result.union(road)).area
    outside = original.difference(mask).symmetric_difference(result).area
    known_elsewhere = road.intersection(original).difference(mask)
    untouched_overlap = known_elsewhere.symmetric_difference(road.intersection(result).difference(mask)).area
    assert max(residual,coverage,outside,untouched_overlap) < .0005, (residual,coverage,outside,untouched_overlap)
    return {'removedCoplanarAreaSquareMetres':round(original.area-result.area,8),
            'registeredOverlapSquareMetres':round(mask.area,8),
            'maximumUvError':round(peak_uv_error,9),
            'residualFloat32OverlapSquareMetres':round(residual,9),
            'globalAsphaltCoverageChangeSquareMetres':round(coverage,9),
            'otherOverlapChangeSquareMetres':round(untouched_overlap,9),
            'unchangedSourceFaces':len(originals)-len(removed_source_faces),
            'newClippedFaceFragments':fragments}


def build_replacement(source, affected, native):
    import bmesh
    import bpy

    assert not source.data.has_custom_normals
    mesh = source.data.copy()
    mesh.name = REPLACEMENT
    editor = bmesh.new()
    editor.from_mesh(mesh)
    editor.faces.ensure_lookup_table()
    cut_faces = [editor.faces[int(index)] for index in affected]
    bmesh.ops.delete(editor, geom=cut_faces, context='FACES')
    for index, pieces in affected.items():
        original = native[int(index)]
        levels = {p[2] for p in original['points']}
        assert len(levels) == 1
        z = levels.pop()
        vertices = {}
        for triangle in pieces:
            verts = []
            for x,y in triangle:
                if (x,y) not in vertices:
                    vertices[x,y] = editor.verts.new((x,y,z))
                verts.append(vertices[x,y])
            # Very thin fragments can collapse at Blender's world-coordinate precision.
            a,b,c = (vertex.co for vertex in verts)
            if (b-a).cross(c-a).z <= 1e-10:
                assert abs((b-a).cross(c-a).z) < .00000004
                continue
            face = editor.faces.new(verts)
            face.material_index = original['materialIndex']
            face.smooth = original['smooth']
            for name in original['uvs']:
                uv = editor.loops.layers.uv[name]
                for loop in face.loops:
                    loop[uv].uv = uv_at(original, loop.vert.co, name)
    editor.to_mesh(mesh)
    editor.free()
    mesh.update()
    replacement = bpy.data.objects.new(REPLACEMENT, mesh)
    replacement.matrix_world = source.matrix_world.copy()
    replacement['originalObject'] = SOURCE
    replacement['webGeometrySource'] = SOURCE
    bpy.data.collections[COLLECTION].objects.link(replacement)
    return replacement


def fingerprint_protected():
    import bpy
    from integrate_exterior_round194 import object_fingerprint
    from refine_portsmouth_exterior207 import material_fingerprint

    objects = [bpy.data.objects[name] for name in (SOURCE,ROAD,*ORIGINAL_PAVING)]
    return {'objects':{obj.name:object_fingerprint(obj) for obj in objects},
            'materialGraphs':{material.name:material_fingerprint(material)
                              for obj in objects for material in obj.data.materials}}


def activate(installed):
    import bpy
    from integrate_exterior_round194 import set_layer_hidden
    from refine_aldwych327 import campus

    for name,hidden in ((SOURCE,installed),(REPLACEMENT,not installed)):
        obj = bpy.data.objects[name]
        obj.hide_render = hidden
        set_layer_hidden(obj,hidden)
    return campus()


def opposite_samples():
    from refine_aldwych327 import Frontage, footprints, ground_triangles, pavement_outlines, profile_y

    frame = Frontage()
    _, (_, east) = pavement_outlines(frame,footprints(frame),ground_triangles(frame))
    return [list(frame.world(x,profile_y(east,x)+delta,.225))
            for x in (22.35,26.1,31.7,38.15,44.25,50.8,56.2,61.5)
            for delta in (-1.31,-.54,.30,1.10)]


def visible_surface(scene, graph, point):
    from mathutils import Vector
    from refine_aldwych327 import DOWN

    ok, pos, _, _, obj, _ = scene.ray_cast(graph,Vector(point),DOWN,distance=.33)
    assert ok, point
    return SOURCE if obj.name == REPLACEMENT else obj.name, round(pos.z,7)


def verify_fit(audit=None, inputs=None):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from refine_aldwych327 import DOWN, campus

    if audit is None:
        audit = read(OUT/'audit.json')
    scene, graph = campus()
    assert bpy.data.objects[SOURCE].hide_render and bpy.data.objects[SOURCE].hide_get()
    assert not bpy.data.objects[ROAD].hide_render and not bpy.data.objects[REPLACEMENT].hide_render
    assert fingerprint_protected() == audit['protected']
    road, asphalt = (BVHTree.FromObject(bpy.data.objects[name], graph) for name in (ROAD,REPLACEMENT))
    counts = Counter()
    errors = []
    for label,x,y,road_expected,walk_expected in audit['pairedSurfaceProbes']:
        p = Vector((x,y,.225))
        a,b = (tree.ray_cast(p,DOWN,.33)[0] for tree in (road,asphalt))
        if label == 'original':
            assert (a is not None and b is None), (x,y,a,b)
            assert visible_surface(scene,graph,p) == (ROAD,GRADE), (x,y)
        else:
            assert (a is not None,b is not None) == (road_expected,walk_expected), (label,x,y,a,b)
        errors += [abs(v.z-GRADE) for v in (a,b) if v is not None]
        assert a is not None or b is not None
        counts[label] += 1
    for point,owner,z in audit['oppositeProbes']:
        assert visible_surface(scene,graph,point) == (owner,z), (point,owner,z)
    assert max(errors) < .000001
    assert counts['original'] == 7 and counts['band'] > 100 and counts['transition'] > 100
    rays = {'overlapWitnessesRetested':counts['original'], 'interiorGradeProbes':counts['band'],
            'transitionGradeProbes':counts['transition'], 'nearbyGradeProbes':counts['adjacent'],
            'oppositeRoadAndFootwayProbes':len(audit['oppositeProbes']),
            'maximumVerticalDatumErrorMetres':round(max(errors),8), 'newImageTextures':0}
    return rays | exact_geometry(inputs or capture_inputs(),audit,bpy.data.objects[REPLACEMENT])


def capture_inputs():
    import bpy

    return {'source':face_records(bpy.data.objects[SOURCE]), 'road':face_records(bpy.data.objects[ROAD]),
            'proven':[sample['modelPointMetres'] for sample in read(EVIDENCE)['samples']]}


def exact_geometry(inputs, audit, replacement):
    return geos('verify_cut', inputs | {'clipGeometry':audit['clipGeometry'],
                                       'changedFaceIndices':audit['changedFaceIndices'],
                                       'replacement':face_records(replacement)})


def build():
    import bpy
    from integrate_exterior_round194 import object_fingerprint

    OUT.mkdir(parents=True,exist_ok=True)
    scene,graph = open_baseline()
    images = set(bpy.data.images.keys())
    source = bpy.data.objects[SOURCE]
    assert not source.hide_render and set(c.name for c in source.users_collection) == {COLLECTION}
    assert not bpy.data.objects[ROAD].hide_render
    inputs = capture_inputs()
    plan = geos('plan_cut', inputs)
    protected = fingerprint_protected()
    controls = [[point,*visible_surface(scene,graph,point)] for point in opposite_samples()]
    replacement = build_replacement(source,plan['changedFaces'],inputs['source'])
    audit = {'version':328, 'building':'SITE', 'destinationCollection':COLLECTION,
             'baselineSha256':BASE_SHA, 'componentPath':str(COMPONENT.relative_to(ROOT)),
             'addedObjects':[REPLACEMENT], 'archivedObjects':[SOURCE], 'changedObjects':[],
             'replacementMaterialBindings':{REPLACEMENT:[material.name for material in replacement.data.materials]},
             'webGeometrySources':{REPLACEMENT:SOURCE}, 'newMaterialGraphs':{}, 'protected':protected,
             'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in
                             (EVIDENCE,STAGE/'independent-verification.json')},
             'clipGeometry':plan['clipGeometry'], 'changedFaceIndices':[int(i) for i in plan['changedFaces']],
             'unrelatedOverlapComponents':plan['unrelatedOverlapComponents'],
             'unrelatedOverlapAreaSquareMetres':round(plan['unrelatedOverlapArea'],8),
             'pairedSurfaceProbes':plan['pairedSurfaceProbes'], 'oppositeProbes':controls,
             'scope':'Remove the one connected coplanar Aldwych asphalt footprint located by all seven native witnesses.'}
    activate(True)
    audit['fit'] = verify_fit(audit,inputs)
    assert images == set(bpy.data.images.keys())
    audit['addedFingerprints'] = {REPLACEMENT:object_fingerprint(replacement)}
    bpy.data.libraries.write(str(COMPONENT),{replacement},fake_user=True,compress=True)
    audit['componentSha256'] = sha(COMPONENT)
    write(OUT/'audit.json',audit)
    print('ALDWYCH328_BUILT',audit['fit'],flush=True)


def render_crops():
    import bpy
    from mathutils import Vector
    from refine_aldwych327 import Frontage, campus

    source,_ = campus()
    frame = Frontage()
    view = bpy.data.scenes.new('Aldwych asphalt comparison')
    for obj in source.objects:
        if obj.type != 'MESH' or (obj.hide_render and obj.name != SOURCE):
            continue
        bounds = [frame.local(obj.matrix_world@Vector(vertex)) for vertex in obj.bound_box]
        if (max(p.x for p in bounds) < -50 or min(p.x for p in bounds) > 12
                or max(p.y for p in bounds) < -12 or min(p.y for p in bounds) > 38):
            continue
        view.collection.objects.link(obj)
    camera = bpy.data.objects.new('Aldwych asphalt camera',bpy.data.cameras.new('Aldwych asphalt camera'))
    view.collection.objects.link(camera)
    view.camera = camera
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 24.4
    eye, aim = frame.world(-12.7,23,22),frame.world(-21.1,11.2,.02)
    camera.location = eye
    camera.rotation_euler = (aim-eye).to_track_quat('-Z','Y').to_euler()
    world = bpy.data.worlds.new('Aldwych asphalt daylight')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.65,.74,.91,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .59
    view.world = world
    light = bpy.data.lights.new('Aldwych asphalt sun','SUN')
    light.energy, light.angle = 2.25, .11
    sun = bpy.data.objects.new('Aldwych asphalt sun',light)
    view.collection.objects.link(sun)
    sun.rotation_euler = Vector((.41,-.57,-.91)).to_track_quat('-Z','Y').to_euler()
    view.render.engine = 'CYCLES'
    view.cycles.samples, view.cycles.use_denoising = 14, True
    view.render.threads_mode, view.render.threads = 'FIXED',2
    view.render.resolution_x,view.render.resolution_y,view.render.resolution_percentage = 1100,790,100
    view.render.image_settings.file_format = 'PNG'
    result = {}
    for installed,name in ((False,'before-carriageway.png'),(True,'after-carriageway.png')):
        activate(installed)
        bpy.context.window.scene = view
        path = OUT/name
        view.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=view.name)
        result[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(result.values())) == 2
    return result


def review():
    import bpy
    from integrate_exterior_round194 import object_fingerprint

    open_baseline()
    audit = read(OUT/'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT/path) == digest for path,digest in audit['sourceHashes'].items())
    inputs = capture_inputs()
    images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (source,target):
        assert source.objects == [REPLACEMENT]
        target.objects = list(source.objects)
    replacement = target.objects[0]
    bpy.data.collections[COLLECTION].objects.link(replacement)
    for index,name in enumerate(audit['replacementMaterialBindings'][REPLACEMENT]):
        replacement.data.materials[index] = bpy.data.materials[name]
    activate(True)
    assert object_fingerprint(replacement) == audit['addedFingerprints'][REPLACEMENT]
    assert verify_fit(audit,inputs) == audit['fit']
    assert set(bpy.data.images.keys()) == images
    views = render_crops()
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-aldwych-asphalt-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'], 'fit':audit['fit'],'views':views})
    print('ALDWYCH328_REOPENED',audit['fit'],flush=True)


if __name__ == '__main__':
    build()
