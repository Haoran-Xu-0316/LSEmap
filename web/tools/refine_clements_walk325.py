"""Reconnect the photographed lower Clement's Inn cycle-parking edge."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_clements_steps319 import StairFrame, ROUTE
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_clements_asphalt_apron318 import contains, signed_area
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v324-verified/LSE_campus_detailed_v324.blend'
BASE_SHA = '3df23603b9a51c79b1468cba651ddcd6af17d9fa70274b4b64146f3f872eb074'
OUT = ROOT / 'result/blender/clements-walk325'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/clements-walk325/sources.json'
SCENE = '00_CAMPUS_COMPLETE'
COLLECTION = '00_SITE'
PREFIX = 'SITE325_Clements_Inn_'
INFILL = PREFIX + 'asphalt_cycle_edge'
RACKS = PREFIX + 'steel_cycle_stands'
LIGHTS = PREFIX + 'pavement_lights'
DRAIN = PREFIX + 'round_drain'
DATUM = 'SITE216_Expanded_flat_map_datum'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
PROTECTED = (ROAD, 'SITE318_Clements_Inn_asphalt_apron', 'SITE316_footway_outside_Grange_Court',
             'PAN_FORECOURT256_stone_planter_seating', 'CBG320_east_passage_connected_granite_infill')
GRADE = .024
DOWN = Vector((0., 0., -1.))

# From the registered first stair nosing, negative stations run along the lower
# approach. The photograph locates the stands relative to the planters and stairs.
# This plan fits those features to the v324 corridor, retaining its grade.
OUTLINE = ((-14.1, -1.35), (-1.25, -1.35), (-.46, -2.56), (-2.0, -2.78),
           (-11.9, -2.89), (-13.55, -2.85), (-14.1, -2.38))
BANKS = (((-12.65, -11.77, -10.89), -2.32), ((-8.74, -7.86, -6.98, -6.10), -2.30),
         ((-2.30, -1.54, -.78), 3.02))
PANELS = ((-11.65, 1.61, 1.72, .66), (-8.92, 1.60, 1.46, .66))
DRAIN_AT = (-11.48, -.79)
RACK_HALF_WIDTH, RACK_TUBE_RADIUS = .35, .022


def campus():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene, bpy.context.evaluated_depsgraph_get()


def finish(name, srgb, roughness, metallic=0.):
    material = bpy.data.materials.new(PREFIX + name)
    material.use_nodes = True
    rgba = tuple(((v+.055)/1.055)**2.4 if v > .04045 else v/12.92 for v in srgb) + (1.,)
    material.diffuse_color = rgba
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return material


class Mesh:
    def __init__(self, frame):
        self.frame = frame
        self.vertices, self.faces, self.slots, self.smooth = [], [], [], []

    def points(self, points):
        start = len(self.vertices)
        self.vertices.extend(self.frame.world(*point) for point in points)
        return list(range(start, len(self.vertices)))

    def polygon(self, indices, slot=0, smooth=False):
        self.faces.append(indices)
        self.slots.append(slot)
        self.smooth.append(smooth)

    def surface(self, points, slot=0):
        self.polygon(self.points(points), slot)

    def rectangle(self, s0, s1, l0, l1, z, slot=0):
        self.surface(((s0, l0, z), (s1, l0, z), (s1, l1, z), (s0, l1, z)), slot)

    def object(self, name, materials):
        data = bpy.data.meshes.new(name)
        data.from_pydata(self.vertices, (), self.faces)
        data.update()
        for material in materials:
            data.materials.append(material)
        for face, slot, smooth in zip(data.polygons, self.slots, self.smooth, strict=True):
            face.material_index = slot
            face.use_smooth = smooth
        uv = data.uv_layers.new(name='MetricUV')
        for loop in data.loops:
            uv.data[loop.index].uv = data.vertices[loop.vertex_index].co.xy
        obj = bpy.data.objects.new(name, data)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def existing_surfaces(frame):
    """Return grade-coincident site triangles inside the intended strip bounds."""
    for obj in sorted(bpy.data.collections[COLLECTION].all_objects, key=lambda item: item.name):
        if obj.type != 'MESH' or obj.hide_render or obj.hide_get() or obj.name in (DATUM, INFILL):
            continue
        limits = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        if max(p.z for p in limits) < GRADE-.0002 or min(p.z for p in limits) > GRADE+.0002:
            continue
        local = [p.xy-frame.bottom for p in limits]
        if all(p.dot(frame.axis) > -.45 for p in local) or all(p.dot(frame.axis) < -14.1 for p in local):
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        world = [obj.matrix_world @ v.co for v in mesh.vertices]
        for triangle in mesh.loop_triangles:
            points = [world[i] for i in triangle.vertices]
            if any(abs(p.z-GRADE) > .0002 for p in points):
                continue
            local = [p.xy-frame.bottom for p in points]
            projected = [Vector((p.dot(frame.axis), p.dot(frame.left))) for p in local]
            along, across = zip(*projected)
            if (max(along) >= -14.1 and min(along) <= -.45 and max(across) >= -2.9
                    and min(across) <= -1.34 and abs(signed_area(projected)) > 1e-8):
                yield projected


def open_edge(frame):
    outline = list(map(Vector, OUTLINE))
    occupied = list(existing_surfaces(frame))
    points, faces = [], []
    for polygon in (outline, *occupied):
        polygon = polygon if signed_area(polygon) > 0 else polygon[::-1]
        faces.append(tuple(range(len(points), len(points)+len(polygon))))
        points.extend(polygon)
    corners, _, cells, *_ = delaunay_2d_cdt(points, [], faces, 0, .00001)
    triangles = []
    for face in cells:
        tri = tuple(corners[i] for i in face)
        center = sum(tri, Vector((0., 0.)))/3
        if (abs(signed_area(tri)) > 1e-7 and contains(center, outline)
                and not any(contains(center, p) for p in occupied)):
            triangles.append(tri if signed_area(tri) > 0 else tri[::-1])
    assert triangles, 'The verified asphalt edge already covers the surveyed strip'
    return triangles


def asphalt_edge(frame, triangles):
    mesh = Mesh(frame)
    used = {}
    for triangle in triangles:
        indices = []
        for s, l in triangle:
            key = (s, l, GRADE)
            if key not in used:
                used[key], = mesh.points((key,))
            indices.append(used[key])
        mesh.polygon(indices)
    return mesh.object(INFILL, bpy.data.objects[ROAD].data.materials)


def cycle_stands(frame):
    mesh = Mesh(frame)
    corner, shoulder = .125, .65
    for stations, offset in BANKS:
        for station in stations:
            profile = [(offset-RACK_HALF_WIDTH, GRADE-.006)]
            for side, start in ((-1, math.pi), (1, math.pi/2)):
                center = offset + side*(RACK_HALF_WIDTH-corner)
                for i in range(5):
                    angle = start-math.pi*i/8
                    profile.append((center+corner*math.cos(angle), GRADE+shoulder+corner*math.sin(angle)))
            profile.append((offset+RACK_HALF_WIDTH, GRADE-.006))
            rings = []
            for i, (l, z) in enumerate(profile):
                tangent = Vector(profile[min(i+1,len(profile)-1)]) - Vector(profile[max(i-1,0)])
                dz, dl = tangent.normalized().yx
                rings.append(mesh.points((station+RACK_TUBE_RADIUS*math.cos(a), l+RACK_TUBE_RADIUS*dz*math.sin(a),
                                          z-RACK_TUBE_RADIUS*dl*math.sin(a))
                                         for a in (2*math.pi*j/8 for j in range(8))))
            for first, second in zip(rings, rings[1:]):
                for j in range(8):
                    k = (j+1)%8
                    mesh.polygon((first[j], first[k], second[k], second[j]), smooth=True)
            mesh.polygon(rings[0][::-1])
            mesh.polygon(rings[-1])
    steel = finish('cycle_stand_satin_steel', (.57, .58, .57), .32, .64)
    return mesh.object(RACKS, (steel,))


def pavement_lights(frame):
    mesh = Mesh(frame)
    for panel, (s, l, length, width) in enumerate(PANELS):
        mesh.rectangle(s-length/2, s+length/2, l-width/2, l+width/2, GRADE+.0038)
        # The weathered square lights sit within two low-profile surrounds.
        a_pitch, b_pitch = length/9, width/4.6
        for row in range(8):
            a = s+(row-3.5)*a_pitch
            for column in range(4):
                b = l+(column-1.5)*b_pitch
                mesh.rectangle(a-.065, a+.065, b-.052, b+.052, GRADE+.0064,
                               1+(row+2*column+panel)%3)
    finishes = (finish('pavement_light_surround', (.60,.568,.51), .84),
                finish('pavement_light_frosted_block', (.370,.411,.399), .42),
                finish('pavement_light_dark_block', (.343,.386,.376), .44),
                finish('pavement_light_pale_block', (.414,.443,.420), .46))
    return mesh.object(LIGHTS, finishes)


def drain(frame):
    mesh = Mesh(frame)
    s, l = DRAIN_AT
    count = 20
    angles = [i*math.tau/count for i in range(count)]
    def ring(radius, z):
        return mesh.points((s+radius*math.cos(a), l+radius*math.sin(a), z) for a in angles)
    outer, inner = ring(.143, GRADE+.007), ring(.120, GRADE+.007)
    for i in range(count):
        j = (i+1)%count
        mesh.polygon((outer[i], outer[j], inner[j], inner[i]))
    mesh.polygon(ring(.121, GRADE+.004), 1)
    for i in range(-4,5):
        shift = i*.025
        half = math.sqrt(.120**2-(abs(shift)+.004)**2)
        mesh.rectangle(s-half, s+half, l+shift-.004, l+shift+.004, GRADE+.007)
    metal = finish('drain_cast_metal', (.294,.296,.278), .72, .42)
    shadow = finish('drain_slot_dark', (.09,.093,.087), .95)
    return mesh.object(DRAIN, (metal, shadow))


def ground(scene, graph, frame, station, offset, start=.135):
    hit, p, normal, _, obj, _ = scene.ray_cast(graph, frame.world(station, offset, start), DOWN, distance=start+.2)
    assert hit and normal.z > .99, (station, offset, start, obj.name if hit else None)
    return obj.name, p.z


def patch_probes(frame, triangles, installed):
    scene, graph = campus()
    expected = (INFILL, GRADE) if installed else (DATUM, -.05)
    probes = 0
    for a, b, c in triangles:
        weights = ((1/3,1/3,1/3),) if abs(signed_area((a,b,c))) < .00012 else (
            (1/3,1/3,1/3), (.60,.20,.20), (.20,.60,.20), (.20,.20,.60))
        for u,v,w in weights:
            station, offset = u*a + v*b + w*c
            owner, z = ground(scene, graph, frame, station, offset, .027)
            assert owner == expected[0] and abs(z-expected[1]) < .00005, (station, offset, owner, z)
            probes += 1
    return probes


def amenities_probes(frame):
    scene, graph = campus()
    supports = 0
    for stations, offset in BANKS:
        for station in stations:
            for side in (-1,1):
                for ds in (-.015, .015):
                    probe_offset = offset+side*(RACK_HALF_WIDTH+.03)
                    start = frame.world(station+ds, probe_offset, GRADE+.018)
                    hit = scene.ray_cast(graph, start, -side*frame.left.to_3d(), distance=.06)
                    assert hit[0] and hit[4].name==RACKS, (station,offset,hit[4])
                    owner, z = ground(scene, graph, frame, station+ds, probe_offset, .027)
                    assert owner in (INFILL, ROAD, PROTECTED[1]) and abs(z-GRADE) < .00005, (station,offset,owner,z)
                    supports += 1
    for station, offset, length, width in PANELS:
        for u in (-.47, 0., .47):
            for v in (-.47, 0., .47):
                point = (station+u*length, offset+v*width)
                owner,z = ground(scene, graph, frame, *point)
                assert owner == LIGHTS and GRADE+.0037 < z < GRADE+.0065, (point,owner,z)
                owner,z = ground(scene, graph, frame, *point, .026)
                assert owner == ROAD and abs(z-GRADE)<.00005, (point,owner,z)
                supports += 1
    owner,z = ground(scene, graph, frame, *DRAIN_AT)
    assert owner == DRAIN and abs(z-(GRADE+.007))<.00005, (owner,z)
    supports += 1

    clear = 0
    for i in range(57):
        station = -14.0 + i*.246
        for offset in (-1.56,-1.25,-.93,-.60,-.30,-.06):
            # Cover the 1.50 m central strip from above head height to the floor.
            owner,z = ground(scene, graph, frame, station, offset, start=2.1)
            assert owner in (ROAD, INFILL, DRAIN) and GRADE-.00005 <= z <= GRADE+.0071, (station,offset,owner,z)
            clear += 1
    return {'fixtureAndSurfaceSupportProbes':supports,'centralApproachProbes':clear,
            'testedApproachWidthM':1.5, 'cycleStands':sum(len(s) for s,_ in BANKS), 'pavementLights':len(PANELS),
            'fitCoordinates':{'banks':[[list(stations), offset] for stations, offset in BANKS],
                              'pavementLights':list(map(list,PANELS)), 'drain':list(DRAIN_AT)}}


def verify_fit():
    """Recheck the installed component in whichever complete campus is open."""
    audit = read(OUT/'audit.json')
    campus()
    frame = StairFrame()
    triangles = open_edge(frame)
    fit = amenities_probes(frame)
    patch = bpy.data.objects[INFILL]
    vertices = [patch.matrix_world @ vertex.co for vertex in patch.data.vertices]
    stations = [(v.xy-frame.bottom).dot(frame.axis) for v in vertices]
    assert all(abs(v.z-GRADE)<.00005 for v in vertices)
    assert all(face.normal.z>.999 for face in patch.data.polygons)
    objects = [bpy.data.objects[name] for name in audit['addedObjects']]
    materials = {m for obj in objects for m in obj.data.materials if m.name in audit['newMaterialGraphs']}
    images = {node.image for material in materials for node in material.node_tree.nodes
              if node.type=='TEX_IMAGE' and node.image}
    fit.update({'pavingAreaM2':round(sum(face.area for face in patch.data.polygons),5),
                'joinLengthM':round(max(stations)-min(stations),2), 'asphaltGradeM':round(vertices[0].z,3),
                'oldBareDatumProbes':audit['fit']['oldBareDatumProbes'],
                'newAsphaltProbes':patch_probes(frame,triangles,True),
                'addedTriangles':sum(len(face.vertices)-2 for obj in objects for face in obj.data.polygons),
                'newImageTextures':len(images)})
    return fit


def view(frame):
    position = frame.world(-16.8, -.43, 2.52)
    target = frame.world(-5.65, .20, .52)
    web = lambda p: [p.x,p.z,-p.y]
    return {'blenderPosition':list(position), 'blenderTarget':list(target),
            'position':web(position), 'target':web(target), 'fov':53}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    sources = read(REFERENCES)
    source_hashes = {row['path']:row['sha256'] for row in sources if 'path' in row}
    source_hashes[str(REFERENCES.relative_to(ROOT))] = sha(REFERENCES)
    assert all(sha(ROOT/path)==digest for path,digest in source_hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()
    frame = StairFrame()
    triangles = open_edge(frame)
    before = patch_probes(frame, triangles, False)
    protected = {name:object_fingerprint(bpy.data.objects[name]) for name in PROTECTED}
    patch = asphalt_edge(frame, triangles)
    objects = [patch, cycle_stands(frame), pavement_lights(frame), drain(frame)]
    count = patch_probes(frame, triangles, True)
    assert count == before
    fit = amenities_probes(frame)
    triangle_count = sum(len(p.vertices)-2 for obj in objects for p in obj.data.polygons)
    assert triangle_count < 2450
    square_metres = sum(face.area for face in patch.data.polygons)
    assert 6 < square_metres < 22
    fit.update({'pavingAreaM2':round(square_metres,5),'joinLengthM':13.64,'asphaltGradeM':GRADE,
                'oldBareDatumProbes':before,'newAsphaltProbes':count,
                'addedTriangles':triangle_count,'newImageTextures':0})
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    camera = view(frame)
    materials = {m.name:material_fingerprint(m) for obj in objects for m in obj.data.materials}
    asphalt = patch.data.materials[0].name
    write(OUT/'audit.json',{'version':325,'building':'SITE','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in objects], 'archivedObjects':[], 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'protectedFingerprints':protected, 'newMaterialGraphs':{name:digest for name,digest in materials.items() if name!=asphalt},
        'reusedMaterialGraphs':{asphalt:materials[asphalt]},
        'replacementMaterialBindings':{obj.name:[m.name for m in obj.data.materials] for obj in objects},
        'sourceHashes':source_hashes,'sources':sources,'fit':fit,'camera':camera,
        'scope':'Lower Clement’s Inn asphalt edge, photographed cycle-stand banks, flush pavement lights and round drain.',
        'limitations':['Fixture dimensions, bank spacing, paving extent and finishes are photo-fit estimates.',
                       'The 15 steps and through lift require coordinated real levels at the two existing landings.'],
        'gallerySuggestions':[{'code':'CAMPUS','name':'clements-inn-lower-walk','label':'Clement’s Inn低位步道与单车架',
                               'view':{key:camera[key] for key in ('position','target','fov')}}]})
    print('CLEMENTS_WALK325_BUILT',fit,flush=True)


def render_comparison(objects, camera):
    source, _ = campus()
    scene = bpy.data.scenes.new('Clement’s Inn lower walk review')
    target = Vector(camera['blenderTarget'])
    for obj in source.objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        corners = [obj.matrix_world@Vector(p) for p in obj.bound_box]
        if all(min(p[i] for p in corners)<target[i]+25 and max(p[i] for p in corners)>target[i]-25 for i in (0,1)):
            scene.collection.objects.link(obj)
    scene.world = source.world
    cam = bpy.data.objects.new('Lower walk camera', bpy.data.cameras.new('Lower walk lens'))
    cam.location = camera['blenderPosition']
    cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.sensor_fit = 'VERTICAL'
    cam.data.angle_y = math.radians(camera['fov'])
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = 'BOTH'
    scene.render.resolution_x, scene.render.resolution_y = 1000, 750
    scene.render.resolution_percentage = 100
    views = {}
    bpy.context.window.scene = scene
    for label, hidden in (('before',True),('after',False)):
        for obj in objects:
            obj.hide_render = hidden
        path = OUT/f'{label}-lower-walk.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values()))==2
    return views


def review():
    audit = read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA==audit['baselineSha256'] and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()
    frame = StairFrame()
    triangles = open_edge(frame)
    assert patch_probes(frame, triangles, False)==audit['fit']['oldBareDatumProbes']
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects)==set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        if obj.name==INFILL:
            name, = audit['replacementMaterialBindings'][INFILL]
            obj.data.materials[0] = bpy.data.materials[name]
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    for name,digest in audit['protectedFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name])==digest
    fit = verify_fit()
    assert fit==audit['fit'], (fit,audit['fit'])
    views = render_comparison(loaded.objects, audit['camera'])
    write(OUT/'fresh-process-verification.json',{'status':'passed-clements-walk-reopen','freshBlenderProcess':True,
          'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views})
    print('CLEMENTS_WALK325_REOPENED',fit,flush=True)


if __name__ == '__main__':
    build()
