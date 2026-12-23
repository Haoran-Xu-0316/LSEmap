"""Fit the photographed No. 50 door and the two No. 51 window reveals."""

from collections import namedtuple
from math import cos, pi, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
from refine_51l_lincoln_fanlights320 import FRAME, GLASS, Frontage as LincolnFrontage
from refine_cow_exterior255 import components
from refine_fifty_lincoln_frontage315 import ORIGIN, OUTWARD, RIGHT, Frontage, point
from refine_plaza_cafe335 import bind_finish, render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint
from refine_shf_front_glazing317 import object_tree, triangles
from refine_stc_entrance294 import ray_tree

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v338-verified/LSE_campus_detailed_v338.blend'
BASE_SHA = '6b83ad8e7889452b2464b1a29006fa3031013d38071104474bbbfe5e0aa342b9'
BASE_PROOF = BASE.parent / 'stage338'
NATIVE = BASE.parent.with_name('v339-verified')
OUTPUT = NATIVE / 'stage339'
DESTINATION = NATIVE / 'LSE_campus_detailed_v339.blend'

FIFTY, FIFTY_ONE = '50L_EXTERIOR', '51L_EXTERIOR'
FLAT_PANELS, TRIMMED_LEAVES = '50L315_finish_00', '50L315_finish_01'
LEAVES, PANELS = '50L339_door_leaves', '50L339_profiled_door_panels'
PIPE, FIXINGS = '50L339_right_rainwater_pipe', '50L339_rainwater_pipe_fixings'
PIPE_ROUTE = (
    (2.066, .197, 4.039), (2.066, .272, 4.074), (2.066, .287, 4.138),
    (2.066, .231, 4.220), (2.066, .116, 4.321), (2.066, .099, 4.393),
    (2.066, .099, 6.665), (2.066, .084, 6.730), (2.066, .007, 6.768),
)
PIPE_RADIUS = .033
PIPE_CLAMPS = (4.66, 5.69, 6.49)
PROFILE = (
    (-.023, -.158), (-.011, -.131), (.003, -.105),
    (.013, -.105), (.026, -.121), (.044, -.141),
)
REVEALS = '51L339_recessed_window_linings'
WINDOW_BACK = '51L339_window_light_stops'
REVEAL_FRONT, REVEAL_END, BACK_FACE = -.208, -.689, -.704

HANDBOOK = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
PLANNING = 'https://docs.planning.org.uk/20220826/115/RELXRTRPFZ800/0pnwogrxo2kei759.pdf#page=1'
GSOS = 'https://www.lse.ac.uk/global-school-of-sustainability/news/2025/first-recipients-Global-Sustainability-Research-Fund'
SOURCES = {
    '50L': (
        ('data/collections/fifty-lincoln-frontage315/handbook-entry-2026.png', HANDBOOK + '#page=28'),
        ('data/documents/coopers_planning_2022.pdf', PLANNING),
    ),
    '51L': (
        ('data/collections/51l-exterior311/lse-handbook-page-29.pdf', HANDBOOK + '#page=29'),
        ('data/collections/lincolns-frontage-review/51l-gsos-2025.jpg', GSOS),
    ),
}


def local_fifty(location):
    offset = location - ORIGIN
    return offset.dot(RIGHT), offset.dot(OUTWARD), offset.z


def part_bounds(obj, part):
    points = [local_fifty(obj.matrix_world @ obj.data.vertices[index].co) for index in part]
    return tuple((min(axis), max(axis)) for axis in zip(*points))


def panel_bounds():
    source = bpy.data.objects[FLAT_PANELS]
    parts = components(source)
    assert len(parts) == 6 and all(len(part) == 8 for part in parts)
    return sorted((xs, zs) for xs, _, zs in (part_bounds(source, part) for part in parts))


def trim_vertices():
    source = bpy.data.objects[TRIMMED_LEAVES]
    strips = []
    for part in components(source):
        if len(part) != 8:
            continue
        _, depth, height = part_bounds(source, part)
        if abs(depth[0] + .129) < .001 and abs(depth[1] + .095) < .001 and height[1] < 2.62:
            strips.append(part)
    assert len(strips) == 24
    return set.union(*strips)


def remove_flat_panel_trim():
    source = bpy.data.objects[TRIMMED_LEAVES]
    copy = source.copy()
    copy.data = source.data.copy()
    copy.name = copy.data.name = LEAVES
    # This is a geometrically modified copy. Keep its authored exterior owner.
    del copy['originalObject']
    if 'webGeometrySource' in copy:
        del copy['webGeometrySource']
    mesh = bmesh.new()
    mesh.from_mesh(copy.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[index] for index in sorted(trim_vertices())], context='VERTS')
    mesh.to_mesh(copy.data)
    mesh.free()
    copy.data.update()
    bpy.data.collections[FIFTY].objects.link(copy)
    return copy


def add_profiled_panels(geometry):
    for (left, right), (bottom, top) in panel_bounds():
        # Counter-clockwise in the metric XZ elevation plane.
        vertices = [(x, depth, z) for offset, depth in PROFILE
                    for x, z in ((left+offset, bottom+offset), (right-offset, bottom+offset),
                                 (right-offset, top-offset), (left+offset, top-offset))]
        faces = loft(len(PROFILE), 4)
        # XZ has normal -Y in metric coordinates.
        geometry.add('profiled_door_panels', 'door_panel', vertices, faces)


def loft(rings, count):
    end = (rings-1)*count
    faces = [tuple(range(count)), tuple(reversed(range(end, end+count)))]
    for level in range(rings-1):
        for index in range(count):
            current = level * count + index
            following = level * count + (index+1) % count
            faces.append((following, current, current+count, following+count))
    return faces


def pipe_sweep(geometry):
    points = [Vector(point) for point in PIPE_ROUTE]
    rings = []
    for index, center in enumerate(points):
        axis = points[min(index+1, len(points)-1)] - points[max(index-1, 0)]
        axis.normalize()
        width = Vector((1, 0, 0))
        height = axis.cross(width)
        rings.extend(tuple(center + PIPE_RADIUS*(width*cos(angle) + height*sin(angle)))
                     for angle in (i*tau/10 for i in range(10)))
    faces = [tuple(reversed(face)) for face in loft(len(points), 10)]
    geometry.add('right_rainwater_pipe', 'cast_iron', rings, faces)
    facade = Frontage(visible_meshes(FIFTY))
    for height in PIPE_CLAMPS:
        owner, _, depth = facade.trace(2.066, height)
        assert owner is not None and 'glass' not in owner.name.lower(), (height, owner)
        geometry.tube('rainwater_pipe_fixings', 'cast_iron',
                      (2.066, depth-.006, height), (2.066, .099, height), .013)
        geometry.tube('rainwater_pipe_fixings', 'cast_iron',
                      (2.066, .099, height-.016), (2.066, .099, height+.016), .039)


def finish_world(geometry, transform, handedness):
    for vertices, faces in geometry.batches.values():
        vertices[:] = [tuple(transform(*vertex)) for vertex in vertices]
        if handedness < 0:
            faces[:] = [tuple(reversed(face)) for face in faces]
    return geometry.finish()


def visible_meshes(collection):
    return [obj for obj in bpy.data.collections[collection].all_objects
            if obj.type == 'MESH' and not obj.hide_render and obj.data.polygons]


def build_fifty():
    geometry = RoomGeometry(bpy.data.collections[FIFTY], '50L339_')
    bind_finish(geometry, 'door_panel', '50L315_panel_00')
    visible_finish(geometry, 'cast_iron', 'painted_cast_iron', (.035, .032, .029), .53, .19)
    add_profiled_panels(geometry)
    pipe_sweep(geometry)
    leaves = remove_flat_panel_trim()
    created = finish_world(geometry, point, -1)
    for name in (FLAT_PANELS, TRIMMED_LEAVES):
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)
    return [leaves, *created]


def arched_outline(center, spring, radius, bottom, depth):
    outline = [(center-radius, depth, bottom), (center+radius, depth, bottom)]
    outline += [(center+radius*cos(i*pi/16), depth, spring+radius*sin(i*pi/16))
                for i in range(17)]
    return outline


def build_fifty_one():
    facade = LincolnFrontage()
    geometry = RoomGeometry(bpy.data.collections[FIFTY_ONE], '51L339_')
    visible_finish(geometry, 'stone_reveal', 'weathered_inner_stone', (.24, .216, .182), .83)
    visible_finish(geometry, 'interior_shadow', 'deep_warm_window_shadow', (.086, .078, .066), .90)
    for row in facade.windows:
        center, spring, radius = (row[key] for key in ('centerX', 'spring', 'radius'))
        rings = [(radius+.056, .35, REVEAL_FRONT), (radius+.056, .35, REVEAL_END),
                 (radius+.012, .39, REVEAL_END), (radius+.018, .398, REVEAL_FRONT)]
        vertices = [p for r, bottom, depth in rings for p in arched_outline(center, spring, r, bottom, depth)]
        count = len(vertices) // len(rings)
        faces = []
        for level in range(len(rings)):
            next_level = (level+1) % len(rings)
            for vertex in range(count):
                following = (vertex+1) % count
                a, b = level*count+vertex, level*count+following
                c, d = next_level*count+vertex, next_level*count+following
                faces.append((a, b, d, c))
        geometry.add('recessed_window_linings', 'stone_reveal', vertices, faces)
        stop = [p for depth in (BACK_FACE-.045, BACK_FACE)
                for p in arched_outline(center, spring, radius+.035, .372, depth)]
        geometry.add('window_light_stops', 'interior_shadow', stop, loft(2, count))
    return finish_world(geometry, facade.world, 1)


def verify_fifty():
    panels = bpy.data.objects[PANELS]
    trees = {name: ray_tree(bpy.data.objects[name]) for name in (PANELS, LEAVES, PIPE, FIXINGS)}
    assert len(components(panels)) == 6
    cuts = []
    for (left, right), (bottom, top) in panel_bounds():
        z = (bottom+top)/2
        inside = trees[PANELS].ray_cast(point((left+right)/2, .3, z), -OUTWARD, .6)[0]
        rim = trees[PANELS].ray_cast(point(left+.009, .3, z), -OUTWARD, .6)[0]
        leaf = trees[LEAVES].ray_cast(point((left+right)/2, .3, z), -OUTWARD, .6)[0]
        assert leaf and inside and rim
        rise = local_fifty(rim)[1] - local_fifty(inside)[1]
        assert abs(rise-.036) < .0001 and local_fifty(leaf)[1] < local_fifty(inside)[1]
        cuts.append(round(rise, 5))
    facade = Frontage([obj for obj in visible_meshes(FIFTY) if obj.name not in trees])
    for z in PIPE_CLAMPS:
        pipe = trees[PIPE].ray_cast(point(2.066, .6, z), -OUTWARD, .8)[0]
        attachment = trees[FIXINGS].ray_cast(point(2.066, -.020, z), OUTWARD, .18)[0]
        owner, _, wall = facade.trace(2.066, z)
        assert pipe and owner and attachment and 'glass' not in owner.name.lower()
        assert local_fifty(attachment)[1] < wall < local_fifty(pipe)[1]
    assert all(bpy.data.objects[name].hide_render for name in (FLAT_PANELS, TRIMMED_LEAVES))
    active = [bpy.data.objects[name] for name in trees]
    net = sum(map(triangles, active)) - sum(triangles(bpy.data.objects[n]) for n in (FLAT_PANELS, TRIMMED_LEAVES))
    assert 0 < net < 650, net
    return {'profiledPanels': len(cuts), 'mouldingReliefMetres': cuts[0],
            'supportedPipeClamps': len(PIPE_CLAMPS), 'netTriangles': net, 'imageTextures': 0}


def verify_fifty_one():
    facade = LincolnFrontage()
    tree, owners = object_tree(visible_meshes(FIFTY_ONE))
    assert not bpy.data.objects[GLASS].hide_render and not bpy.data.objects[FRAME].hide_render
    rays, depth = 0, []
    for row in facade.windows:
        center, spring, radius = (row[key] for key in ('centerX', 'spring', 'radius'))
        probes = ((-.62, .82), (.62, .82), (0, .91), (-.72, 2.19),
                  (.72, 2.19), (-.12, spring+.7*radius), (.12, spring+.7*radius), (0, spring+.85*radius))
        for offset, z in probes:
            x = center+offset*radius
            glass, _, face, _ = tree.ray_cast(facade.world(x, .6, z), -facade.outward, .85)
            backing, _, after, _ = tree.ray_cast(facade.world(x, -.201, z), -facade.outward, .79)
            assert glass and backing and owners[face] == GLASS and owners[after] == WINDOW_BACK, (x,z)
            separation = facade.local(glass).y - facade.local(backing).y
            assert .54 < separation < .56, separation
            depth.append(round(separation, 4))
            rays += 1
    # The adjacent timber bay and both original fanlight grids remain usable.
    assert len(components(bpy.data.objects[REVEALS])) == len(facade.windows)
    added = sum(triangles(bpy.data.objects[name]) for name in (REVEALS, WINDOW_BACK))
    assert added < 500, added
    return {'retainedGlassFirstProbes': rays, 'reveals': len(facade.windows),
            'shadowBehindGlassMetres': depth[0], 'netTriangles': added, 'imageTextures': 0}


def gallery_view(code, name, label, eye, target, fov):
    def web(location):
        return [round(location.x, 6), round(location.z, 6), round(-location.y, 6)]

    return {'code':code, 'name':name, 'label':label, 'context':True,
            'view':{'position':web(eye),'target':web(target),'fov':fov}}


def fifty_views():
    return [
        gallery_view('50L','50l-entrance','50号木门、石门套与踏步',
                     point(.42,4.16,2.52),point(.03,.03,2.14),50),
        gallery_view('50L','50l-frontage','50号三联窗与铸铁落水管',
                     point(1.38,6.20,4.79),point(.2,.0,4.52),49),
    ]


def fifty_one_views():
    facade = LincolnFrontage()
    return [
        gallery_view('51L','51l-lincoln-fanlights','51号临公园立面拱窗',
                     facade.world(6.3,7.25,2.55),facade.world(5.65,.0,2.08),42),
        gallery_view('51L','51l-arched-reveal','51号拱窗玻璃与窗洞进深',
                     facade.world(4.27,4.30,2.25),facade.world(5.55,.0,1.95),47),
    ]


Component = namedtuple('Component','code collection build verify_fit archived gallery')
COMPONENTS = (
    Component('50L', FIFTY, build_fifty, verify_fifty, (FLAT_PANELS, TRIMMED_LEAVES), fifty_views),
    Component('51L', FIFTY_ONE, build_fifty_one, verify_fifty_one, (), fifty_one_views),
)


def build_components():
    assert sha(BASE) == BASE_SHA and not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    baseline_materials = set(bpy.data.materials.keys())
    for item in COMPONENTS:
        directory = OUTPUT / item.code.lower()
        directory.mkdir(parents=True, exist_ok=True)
        component = directory / 'component.blend'
        assert not component.exists(), component
        objects = item.build()
        for obj in objects:
            obj['buildingCode'] = item.code
            obj['destinationCollection'] = item.collection
        update_scene()
        fit = item.verify_fit()
        bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
        materials = {mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials}
        refs = [{ 'path':path, 'url':url, 'sha256':sha(ROOT/path)} for path,url in SOURCES[item.code]]
        script = Path(__file__).resolve()
        write(directory/'audit.json',{
            'version':339, 'building':item.code, 'destinationCollection':item.collection,
            'baselineSha256':BASE_SHA, 'componentPath':component.relative_to(ROOT).as_posix(),
            'componentSha256':sha(component), 'addedObjects':[obj.name for obj in objects],
            'archivedObjects':list(item.archived), 'changedObjects':[],
            'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
            'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
            'newMaterialGraphs':{name:state for name,state in materials.items() if name not in baseline_materials},
            'reusedMaterialGraphs':{name:state for name,state in materials.items() if name in baseline_materials},
            'sourceHashes':{ref['path']:ref['sha256'] for ref in refs} | {script.relative_to(ROOT).as_posix():sha(script)},
            'sources':refs, 'fit':fit, 'gallerySuggestions':item.gallery(),
        })
        print(item.code, fit, flush=True)


def audit_components():
    records, audits = [], {}
    for item in COMPONENTS:
        path = OUTPUT / item.code.lower() / 'audit.json'
        record = read(path)
        assert record['building']==item.code and record['destinationCollection']==item.collection
        assert record['baselineSha256']==BASE_SHA and not record['changedObjects']
        for relative,digest in record['sourceHashes'].items():
            assert sha(ROOT/relative)==digest, relative
        assert sha(ROOT/record['componentPath'])==record['componentSha256']
        records.append((item.code,path.relative_to(ROOT).as_posix(),item.collection))
        audits[item.code] = record
    return records, audits


def previous_rooms():
    previous, reopened = (read(BASE_PROOF/name) for name in ('building-refinement.json','independent-verification.json'))
    assert previous['sourceModelSha256']==reopened['sourceModelSha256']==BASE_SHA
    rooms = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert {room['collection'] for room in rooms} == reopened['retainedIndependentRooms'].keys() | reopened['newIndependentRooms'].keys()
    return previous, rooms


def integrate_campus():
    reports, _ = audit_components()
    source, rooms = previous_rooms()
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,reports=reports,baseline_proof=BASE_PROOF,version=339,
              scope='No. 50 six recessed timber panels and supported right rainwater pipe. Two shaded No. 51 street window reveals with unchanged glass.')
    path = OUTPUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene'):
        record[key] = source[key]
    record['retainedIndependentRooms'] = rooms
    write(path, record)


def verify_campus():
    _, audits = audit_components()
    _, rooms = previous_rooms()
    verification = [(item.code,item,None) for item in COMPONENTS]
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,verification,audits,protected_independent_rooms=rooms)
    proof = read(OUTPUT/'independent-verification.json')
    assert (proof['roomMembershipsProtected'],proof['roomMembershipsAdded'])==(65,0)
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']
    views = [view for item in COMPONENTS for view in item.gallery()]
    # Render the verified model without saving the temporary studio light and camera.
    snapshots = render_views(bpy.context.scene, views, OUTPUT)
    write(OUTPUT/'native-renders.json', {'sourceModelSha256':sha(DESTINATION), 'views':snapshots})


if __name__ == '__main__':
    build_components()
