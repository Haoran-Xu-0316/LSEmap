"""Reconstruct the photographed lower Clement's Inn lift front and tactile approach."""

from pathlib import Path
import math

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_clements_connection330 import inside, polygon_area
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v330-verified/LSE_campus_detailed_v330.blend'
BASE_SHA = 'cb1cf827e2c804f56fd05359a1707dd44b18141cbd0aa02f232009a571449876'
OUT = ROOT / 'result/blender/clements-grade331'
DATA = ROOT / 'data/collections/clements-grade331'
REFERENCES = DATA / 'sources.json'
COMPONENT = OUT / 'component.blend'
COLLECTION = '00_SITE'
PREFIX = 'SITE331_Clements_Inn_'
APPROACH = PREFIX + 'lower_lift_asphalt'
TACTILE = PREFIX + 'lower_tactile_bars'
PORTAL = PREFIX + 'lower_lift_portal'
OBJECTS = (APPROACH, TACTILE, PORTAL)
DATUM = 'SITE216_Expanded_flat_map_datum'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
CYCLE_SURFACE = 'SITE325_Clements_Inn_asphalt_cycle_edge'
PASSAGE = 'CBG320_east_passage_connected_granite_infill'
SILL = ('CBG203_ROOF_CBG204_OFFICE_retained_CBG203_WING_retained_CBG202_'
        'CBG_NEXT_office_retained_CBG_D5_V17_sill_front_fascia')
GATE = 'SITE330_Clements_Inn_upper_open_iron_gate'
ROAD_SURFACES = (ROAD, 'SITE217_mapped_footway_edge', 'SITE316_footway_outside_Grange_Court',
                 'SITE318_Clements_Inn_asphalt_apron', CYCLE_SURFACE,
                 'SITE329_asphalt_footways_without_verified_crossing_duplicates')
PROTECTED = (*ROAD_SURFACES, DATUM, PASSAGE, SILL, GATE,
             'SITE330_Clements_Inn_upper_crossing_granite', 'SITE330_Clements_Inn_upper_tactile_bars',
             'SITE330_Clements_Inn_passage_glass_side_drain', 'SITE325_Clements_Inn_steel_cycle_stands',
             'PAN_FORECOURT256_stone_planter_seating')

GRADE, EPSILON = .024, .00006
DOWN = Vector((0., 0., -1.))
LIFT_S, LIFT_L = 6.46, 3.07
LIFT_HALF_OPENING, LIFT_DOOR_HEIGHT = .45, 2.01
LIFT_L0, LIFT_L1 = 1.95, 4.17
APPROACH_CORNERS = ((.25, 1.95), (LIFT_S + .018, 1.95),
                    (LIFT_S + .018, 4.17), (4.90, 3.74), (1.30, 3.55), (.25, 3.50))
BAR_BANKS = ((-1.60, -.77), (-.61, .23), (.44, 1.32))
BAR_COUNT, BAR_PITCH, BAR_RAISE, BAR_WIDTH = 13, .043, .0038, .014
BAR_LAST_CENTRE = -.382


class RouteFrame:
    def __init__(self):
        self.bottom = Vector((71.36029815673828, -56.946983337402344))
        self.axis = Vector((-.8080878257751465, .5890619158744812))
        self.left = Vector((-self.axis.y, self.axis.x))

    def world(self, s, l, z):
        xy = self.bottom + s * self.axis + l * self.left
        return Vector((xy.x, xy.y, z))

    def local(self, point):
        delta = point.xy - self.bottom
        return delta.dot(self.axis), delta.dot(self.left), point.z


class Mesh:
    def __init__(self, frame):
        self.frame = frame
        self.points = []
        self.faces = []
        self.slots = []

    def face(self, points, slot=0):
        indices = tuple(range(len(self.points), len(self.points) + len(points)))
        self.points.extend(points)
        self.faces.append(indices)
        self.slots.append(slot)

    def horizontal(self, s0, s1, l0, l1, z, slot=0):
        self.face(((s0, l0, z), (s1, l0, z), (s1, l1, z), (s0, l1, z)), slot)

    def elevation(self, s, l0, l1, z0, z1, slot):
        self.face(((s, l0, z0), (s, l0, z1), (s, l1, z1), (s, l1, z0)), slot)

    def box(self, s0, s1, l0, l1, z0, z1, slot):
        p = ((s0,l0,z0), (s1,l0,z0), (s1,l1,z0), (s0,l1,z0),
             (s0,l0,z1), (s1,l0,z1), (s1,l1,z1), (s0,l1,z1))
        for indices in ((0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)):
            self.face(tuple(p[i] for i in indices), slot)

    def object(self, name, materials):
        data = bpy.data.meshes.new(name)
        data.from_pydata([self.frame.world(*p) for p in self.points], (), self.faces)
        for material in materials:
            data.materials.append(material)
        data.update()
        uv = data.uv_layers.new(name='MetricUV')
        for face, slot in zip(data.polygons, self.slots, strict=True):
            face.material_index = slot
            for index in face.loop_indices:
                vertex = data.loops[index].vertex_index
                s, l, z = self.points[vertex]
                if abs(face.normal.z) > .75:
                    uv.data[index].uv = data.vertices[vertex].co.xy
                elif abs(face.normal.dot(self.frame.axis.to_3d())) > .75:
                    uv.data[index].uv = l, z
                else:
                    uv.data[index].uv = s, z
        obj = bpy.data.objects.new(name, data)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def campus():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene, bpy.context.evaluated_depsgraph_get()


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()


def finish(name, rgb, roughness, metallic=0.):
    material = bpy.data.materials.new(PREFIX + name)
    material.use_nodes = True
    rgba = tuple(((c+.055)/1.055)**2.4 if c > .04045 else c/12.92 for c in rgb) + (1.,)
    material.diffuse_color = rgba
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Metallic'].default_value = metallic
    return material


def road_polygons(frame):
    """Collect the portions of existing walkable faces inside the lift lane."""
    low = (.25, 1.95)
    high = (LIFT_S + .018, 4.17)
    for name in ROAD_SURFACES:
        obj = bpy.data.objects[name]
        obj.data.calc_loop_triangles()
        vertices = [frame.local(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
        for triangle in obj.data.loop_triangles:
            points = [vertices[index] for index in triangle.vertices]
            if any(abs(point[2] - GRADE) > EPSILON for point in points):
                continue
            if any(max(p[d] for p in points) < low[d] or min(p[d] for p in points) > high[d] for d in (0,1)):
                continue
            polygon = [Vector(point[:2]) for point in points]
            for dim, border, sign in ((0,low[0],1), (0,high[0],-1), (1,low[1],1), (1,high[1],-1)):
                clipped = []
                for a, b in zip(polygon, polygon[1:] + polygon[:1]):
                    fa, fb = (a[dim]-border)*sign, (b[dim]-border)*sign
                    if (fa >= 0) != (fb >= 0):
                        clipped.append(a.lerp(b, fa/(fa-fb)))
                    if fb >= 0:
                        clipped.append(b)
                polygon = clipped
            area = polygon_area(polygon)
            if abs(area) > 1e-8:
                yield polygon if area > 0 else polygon[::-1]


def approach_infill(frame):
    outline = list(map(Vector, APPROACH_CORNERS))
    occupied = list(road_polygons(frame))
    vertices, polygons = [], []
    for ring in (outline, *occupied):
        polygons.append(tuple(range(len(vertices), len(vertices) + len(ring))))
        vertices.extend(ring)
    vertices, _, cells, *_ = delaunay_2d_cdt(vertices, [], polygons, 0, .000005)
    infill = []
    for face in cells:
        ring = [vertices[i] for i in face]
        centre = sum(ring, Vector((0.,0.))) / len(ring)
        area = polygon_area(ring)
        if abs(area) > .000012 and inside(centre, outline) and not any(inside(centre, old) for old in occupied):
            infill.append(ring if area > 0 else ring[::-1])
    assert infill
    return infill


def tactile_strips(frame):
    bars = Mesh(frame)
    for l0, l1 in BAR_BANKS:
        for index in range(BAR_COUNT):
            s = BAR_LAST_CENTRE - BAR_PITCH * index
            bar_left, bar_right = s - BAR_WIDTH/2, s + BAR_WIDTH/2
            toe, crown = GRADE + .0006, GRADE + BAR_RAISE
            a, b = bar_left + .002, bar_right - .002
            c, d = l0 + .002, l1 - .002
            bars.horizontal(a, b, c, d, crown)
            bars.face(((bar_left,l0,toe), (a,c,crown), (a,d,crown), (bar_left,l1,toe)), 1)
            bars.face(((bar_right,l0,toe), (bar_right,l1,toe), (b,d,crown), (b,c,crown)), 1)
            bars.face(((bar_left,l0,toe), (bar_right,l0,toe), (b,c,crown), (a,c,crown)), 1)
            bars.face(((bar_left,l1,toe), (a,d,crown), (b,d,crown), (bar_right,l1,toe)), 1)
    return bars.object(TACTILE, [finish('brushed_tactile_crowns', (.77,.79,.79), .46, .56),
                                 finish('tactile_chamfers', (.49,.52,.53), .43, .62)])


def lower_portal(frame):
    panel = Mesh(frame)
    z, s = GRADE, LIFT_S
    l0, l1 = LIFT_L - LIFT_HALF_OPENING, LIFT_L + LIFT_HALF_OPENING
    jamb = .083
    head = z + LIFT_DOOR_HEIGHT
    top = z + 3.08
    materials = [
        finish('satin_surround', (.57,.59,.60), .46, .51),
        finish('left_door_leaf', (.52,.55,.56), .35, .67),
        finish('right_door_leaf', (.55,.57,.58), .36, .65),
        finish('recess_shadow', (.21,.25,.25), .60, .34),
        finish('brushed_trim', (.67,.69,.70), .37, .69),
        finish('call_station_metal', (.32,.36,.38), .38, .68),
        finish('display_blue', (.22,.36,.62), .30),
        finish('warning_yellow', (.76,.61,.20), .60),
        finish('warning_red', (.57,.18,.19), .55),
    ]
    # Horizontal suite starts at the lower level, with opposing seams above the door.
    for start, end in ((LIFT_L0, l0-jamb-.006), (l1+jamb+.006, LIFT_L1)):
        for low, high in ((z, z+1.02), (z+1.027, head+.102)):
            panel.elevation(s, start, end, low, high, 0)
    for start, end in ((LIFT_L0, (LIFT_L0+LIFT_L1)/2-.003),
                       ((LIFT_L0+LIFT_L1)/2+.003, LIFT_L1)):
        panel.elevation(s, start, end, head+.108, top, 0)
    panel.box(s-.045, s+.022, l0-jamb, l0, z, head+.102, 4)
    panel.box(s-.045, s+.022, l1, l1+jamb, z, head+.102, 4)
    panel.box(s-.045, s+.022, l0, l1, head, head+.102, 4)
    panel.box(s+.025, s+.043, l0, l1, z+.002, head, 3)
    panel.elevation(s+.015, l0+.008, LIFT_L-.004, z+.008, head-.010, 1)
    panel.elevation(s+.015, LIFT_L+.004, l1-.008, z+.008, head-.010, 2)
    panel.box(s-.124, s+.021, l0, l1, z-.004, z+.002, 4)

    for centre, height in ((l1+.27, .95), (l0-.23, .90)):
        panel.box(s-.022, s-.002, centre-.042, centre+.042, z+height-.068, z+height+.068, 5)
        panel.box(s-.029, s-.022, centre-.017, centre+.017, z+height-.017, z+height+.017, 4)
    panel.box(s-.023, s-.002, l1+.322, l1+.426, z+.887, z+1.01, 5)
    panel.box(s-.026, s-.005, LIFT_L-.116, LIFT_L+.116, head+.228, head+.344, 5)
    panel.elevation(s-.028, LIFT_L-.042, LIFT_L+.042, head+.263, head+.307, 6)
    panel.elevation(s-.003, l1+.19, l1+.306, z+1.137, z+1.248, 7)
    panel.elevation(s-.003, l1+.19, l1+.306, z+1.101, z+1.137, 8)
    return panel.object(PORTAL, materials)


def floor_at(scene, deps, frame, s, l):
    hit, point, normal, _, obj, _ = scene.ray_cast(deps, frame.world(s,l,.128), DOWN, distance=.19)
    assert hit and normal.z > .97, (s,l,obj.name if hit else None)
    return obj.name, point.z


def walk_probes():
    return [(round(.48+.075*step, 4), round(2.64+.105*column, 4))
            for step in range(79) for column in range(9)]


def baseline_height_checks(frame, scene, deps):
    bottom = floor_at(scene,deps,frame,-1.08,0.)
    top = floor_at(scene,deps,frame,8.12,0.)
    sill = floor_at(scene,deps,frame,10.15,1.20)
    assert abs(bottom[1]-GRADE) < EPSILON and abs(top[1]-GRADE) < EPSILON, (bottom, top)
    assert sill[0] == SILL and abs(sill[1]-.035) < EPSILON, sill
    return {'lowerWalkModelZ': round(bottom[1], 5), 'upperWalkModelZ': round(top[1],5),
            'cbgSillModelZ': round(sill[1],5)}


def verify_fit():
    frame = RouteFrame()
    scene, deps = campus()
    grade_controls = baseline_height_checks(frame,scene,deps)
    new_probes = 0
    clearance_probes = 0
    for s, l in walk_probes():
        name, z = floor_at(scene,deps,frame,s,l)
        assert name != DATUM and abs(z-GRADE) < EPSILON, (s,l,name,z)
        new_probes += name == APPROACH
        if s < LIFT_S-.15:
            hit, _, _, _, obj, _ = scene.ray_cast(deps,frame.world(s,l,GRADE+.031),
                                                  Vector((0,0,1)),distance=1.65)
            assert not hit, (s,l,obj.name)
            clearance_probes += 1
    assert new_probes > 80

    # Check all rib crowns and the asphalt immediately between the ribs.
    crown_count = 0
    for low, high in BAR_BANKS:
        for ri in range(BAR_COUNT):
            s, l = BAR_LAST_CENTRE - BAR_PITCH * ri, (low+high)/2
            name, z = floor_at(scene,deps,frame,s,l)
            assert name == TACTILE and abs(z-(GRADE+BAR_RAISE)) < EPSILON, (name,z,s,l)
            name, z = floor_at(scene,deps,frame,s-.017,l)
            assert name not in (DATUM, TACTILE) and abs(z-GRADE) < EPSILON, (name,z,s,l)
            crown_count += 1

    lift = bpy.data.objects[PORTAL]
    aperture = []
    for sign in (-1,1):
        hit, point, *_ = lift.ray_cast(frame.world(LIFT_S-.021,LIFT_L,GRADE+.66),
                                      frame.left.to_3d()*sign, distance=.7)
        assert hit
        aperture.append(frame.local(point)[1])
    width = aperture[1] - aperture[0]
    assert abs(width - .90) < .0001, aperture
    name, threshold = floor_at(scene,deps,frame,LIFT_S-.06,LIFT_L)
    assert name == PORTAL and abs(threshold-(GRADE+.002)) < EPSILON, (name,threshold)

    triangles = 0
    for name in OBJECTS:
        mesh = bpy.data.objects[name].data
        assert len(mesh.uv_layers) == 1 and mesh.uv_layers[0].name == 'MetricUV'
        assert all(math.isfinite(v) for u in mesh.uv_layers[0].data for v in u.uv)
        assert all(face.area > .0000005 for face in mesh.polygons)
        triangles += sum(len(face.vertices)-2 for face in mesh.polygons)
    assert triangles < 1000
    return {**grade_controls, 'liftWalkProbes': len(walk_probes()), 'infillProbes':new_probes,
            'unobstructedLowerLiftProbes': clearance_probes, 'ribBanks':3, 'ribCrownProbes':crown_count,
            'liftDoorClearMetres': round(width, 5), 'addedThresholdMetres':round(threshold-GRADE,5),
            'addedTriangles':triangles, 'newImageTextures':0}


def camera_specs(frame):
    specs = {}
    for name, eye, aim, fov in (
        ('lower-approach', (-5.75,.26,2.48), (2.30,1.85,.98), 52.),
        ('lower-lift', (1.65,2.94,1.59), (LIFT_S,3.06,1.36), 39.),
    ):
        origin, target = frame.world(*eye), frame.world(*aim)
        specs[name] = {'blenderPosition':list(origin),'blenderTarget':list(target),
                       'position':[origin.x,origin.z,-origin.y],
                       'target':[target.x,target.z,-target.y], 'fov': fov}
    return specs


def source_hashes():
    return {str(path.relative_to(ROOT)): sha(path)
            for path in (REFERENCES, DATA/'vertical-survey.json', DATA/'ea-dtm-2025.tif')}


def build():
    open_base()
    frame = RouteFrame()
    scene, deps = campus()
    baseline = baseline_height_checks(frame,scene,deps)
    baseline['bareDatumLiftWalkProbes'] = sum(floor_at(scene,deps,frame,s,l)[0] == DATUM
                                             for s,l in walk_probes())
    assert baseline['bareDatumLiftWalkProbes'] > 80
    fingerprints = {name:object_fingerprint(bpy.data.objects[name]) for name in PROTECTED}
    asphalt = bpy.data.objects[CYCLE_SURFACE].data.materials[0]
    approach = Mesh(frame)
    for ring in approach_infill(frame):
        approach.face(tuple((s,l,GRADE) for s,l in ring))
    objects = (approach.object(APPROACH, [asphalt]), tactile_strips(frame), lower_portal(frame))
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name,digest in fingerprints.items())
    specs = camera_specs(frame)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    graphs = {m.name:material_fingerprint(m) for obj in objects for m in obj.data.materials}
    write(OUT/'audit.json', {
        'version':331, 'building':'SITE', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA, 'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'addedObjects':list(OBJECTS), 'archivedObjects':[], 'changedObjects':[],
        'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},
        'protectedFingerprints':fingerprints, 'replacementMaterialBindings':{
            o.name:[m.name for m in o.data.materials] for o in objects},
        'newMaterialGraphs':{name:digest for name,digest in graphs.items() if name.startswith(PREFIX)},
        'reusedMaterialGraphs':{asphalt.name:graphs[asphalt.name]},
        'sourceHashes':source_hashes(), 'sources':read(REFERENCES)['references'],
        'baselineQualification':baseline, 'fit':fit,
        'scope':'Lower Clement’s Inn tactile paving, lower lift approach and closed external entrance, within the verified lower model datum.',
        'limitations':[
            'A 1 m Environment Agency composite shows a robust lower-to-upper elevation difference. It cannot resolve individual risers, the lift thresholds or the roofed Grange Court to CBG connection.',
            'Both exterior pavement datums in v330 are +0.024 m and the CBG sill is +0.035 m. The 15 risers, top lift portal and vertical connection are pending coordinated finished levels.',
            'The photo-confirmed 0.90 m door opening is measured in the reconstruction. Cladding proportions, the position within the shaft outline, and tactile spacing are plan and photo estimates.',
        ],
        'cameras':specs, 'camera':specs['lower-approach'],
        'gallerySuggestions':[{'code':'CAMPUS','name':'clements-inn-lower-approach',
                              'label':'Clement’s Inn下端直梯与触感铺面',
                              'view':{k:specs['lower-approach'][k] for k in ('position','target','fov')}}],
    })
    print('CLEMENTS331_BUILD', fit, baseline, flush=True)


def render_comparisons(objects, cameras):
    source, _ = campus()
    scene = bpy.data.scenes.new('Lower Clement’s Inn comparison')
    for obj in source.objects:
        if obj.type != 'MESH' or obj.hide_render or obj.hide_get():
            continue
        corners = [obj.matrix_world @ Vector(point) for point in obj.bound_box]
        if any(all(min(p[i] for p in corners)<spec['blenderTarget'][i]+16 and
                   max(p[i] for p in corners)>spec['blenderTarget'][i]-16 for i in (0,1)) for spec in cameras.values()):
            scene.collection.objects.link(obj)
    lens = bpy.data.cameras.new('Clement’s Inn lower exterior lens')
    camera = bpy.data.objects.new('Clement’s Inn lower exterior view',lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    lens.sensor_fit = 'VERTICAL'
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = 'BOTH'
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 1040,780,100
    scene.render.image_settings.file_format = 'PNG'
    bpy.context.window.scene = scene
    views = {}
    for name, spec in cameras.items():
        camera.location = spec['blenderPosition']
        camera.rotation_euler = (Vector(spec['blenderTarget'])-camera.location).to_track_quat('-Z','Y').to_euler()
        lens.angle_y = math.radians(spec['fov'])
        for state in ('before', 'after'):
            for obj in objects:
                obj.hide_render = (state == 'before')
            path = OUT/f'{state}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 4
    return views


def review():
    audit = read(OUT/'audit.json')
    assert audit['componentSha256'] == sha(COMPONENT)
    assert audit['baselineSha256'] == BASE_SHA and audit['sourceHashes'] == source_hashes()
    open_base()
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == set(OBJECTS)
        loaded.objects = list(OBJECTS)
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            if name in audit['reusedMaterialGraphs']:
                obj.data.materials[index] = bpy.data.materials[name]
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name], obj.name
    assert all(object_fingerprint(bpy.data.objects[name]) == digest
               for name,digest in audit['protectedFingerprints'].items())
    graphs = audit['newMaterialGraphs'] | audit['reusedMaterialGraphs']
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name,digest in graphs.items())
    fit = verify_fit()
    assert fit == audit['fit']
    views = render_comparisons(loaded.objects, audit['cameras'])
    write(OUT/'fresh-process-verification.json', {
        'status':'passed-clements-lower-approach-reopen','freshBlenderProcess':True,
        'componentSha256':sha(COMPONENT), 'baselineSha256':BASE_SHA, 'sourceHashes':audit['sourceHashes'],
        'baselineQualification':audit['baselineQualification'], 'fit':fit, 'views':views,
    })
    print('CLEMENTS331_REOPEN', fit, flush=True)
