"""Restore the Houghton gateway surface and the documented cycle station."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v312-verified/LSE_campus_detailed_v312.blend"
BASE_SHA = "a89bb90b6c7431212a2f0a72e015f4f4fa3d7d5c77fedf91c55f7e80cd5ead13"
OUT = ROOT / "result/blender/houghton-gateway313"
SOURCES = ROOT / "data/collections/houghton-gateway313/sources.json"
PLAN = OUT / "geometry-plan.json"
COMPONENT = OUT / "component.blend"
COLLECTION = "00_SITE"
PAVING = "SITE313_Houghton_Aldwych_granite_approaches"
DOCKS = "SITE313_Houghton_TfL_docking_posts"
TERMINAL = "SITE313_Houghton_TfL_station_terminal"
CYCLES = "SITE313_Houghton_TfL_three_display_cycles"
NEW_OBJECTS = (PAVING, DOCKS, TERMINAL, CYCLES)
DATUM = "SITE216_Expanded_flat_map_datum"
SUPPORT = "SITE243_Houghton_paving_support"
HOUGHTON = "SITE243_Houghton_paving_nonoverlapping_edges"
WALKWAYS = ("SITE217_mapped_footway_body", "SITE217_mapped_footway_edge")
ASPHALT = "STREET227_Asphalt_clipped_beneath_retained_stone"
GUARDED = (HOUGHTON, SUPPORT, *WALKWAYS, ASPHALT,
           "CON_D5_vestibule68_floor", "CON_D5_vestibule68_tactile",
           "CON208_neutral_gray_entrance_granite", "COL195_FINISH_COL_D4_portal_piers",
           "03_PUBLIC_REALM_Plane_tree_trunk")
GRANITE = "SITE213_SITE_V47_slab_footway_courses"
BLACK = "SITE171_Houghton_satin_black_paint"
NAVY = "SITE313_station_ink_blue"
STEEL = "SITE313_station_satin_steel"
PAPER = "SITE313_station_pale_enamel"
RED = "SITE313_station_carmine"
SCREEN = "SITE313_station_screen_green"
DOWN = Vector((0, 0, -1))
DOCK_H = .792
TERMINAL_H = 2.4
CAMERA = {
    "title": "Houghton Street from Aldwych",
    "blenderPosition": [4.8, -146.3, 5.4],
    "blenderTarget": [-.65, -122.4, 1.5],
    "position": [4.8, 5.4, 146.3],
    "target": [-.65, 1.5, 122.4],
    "verticalFovDegrees": 48,
}


def campus():
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def probe(scene, graph, xy, height=.22):
    hit, point, normal, _, obj, _ = scene.ray_cast(graph, Vector((*xy, height)), DOWN, distance=height+.16)
    assert hit and normal.z > .90, (xy, obj.name if obj else None)
    return obj.name, round(point.z, 6)


class MeshBatch:
    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.faces = []
        self.materials = []
        self.indices = []
        self.slots = {}

    def add(self, points, faces, material):
        start = len(self.vertices)
        self.vertices.extend(points)
        self.faces.extend([tuple(start+i for i in face) for face in faces])
        slot = self.slots.get(material)
        if slot is None:
            slot = len(self.materials)
            self.materials.append(material)
            self.slots[material] = slot
        self.indices.extend((slot,) * len(faces))

    def finish(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for name in self.materials:
            mesh.materials.append(bpy.data.materials[name])
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face, slot in zip(mesh.polygons, self.indices, strict=True):
            face.material_index = slot
            for index in face.loop_indices:
                uv.data[index].uv = mesh.vertices[mesh.loops[index].vertex_index].co.xy
        mesh.update()
        result = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[COLLECTION].objects.link(result)
        result["destinationCollection"] = COLLECTION
        return result


class StationFrame:
    def __init__(self, plan):
        data = plan["bicycleStation"]
        self.centre = Vector(data["stationCentreXY"])
        self.axis = Vector(data["rowDirectionXY"])
        self.east = Vector((self.axis.y, -self.axis.x))
        self.centre += self.east * data["crossRegistrationOffsetM"]
        self.stations = [(i-(data["dockCount"]-1)/2)*data["pitchM"] for i in range(data["dockCount"])]
        self.terminal = self.stations[0] - data["southTerminalOffsetM"]

    def point(self, station, offset, z):
        xy = self.centre + self.axis*station + self.east*offset
        return Vector((*xy, z))

    def xy(self, station, offset):
        return self.point(station, offset, 0).xy

    def box(self, mesh, material, station, width, west, east, bottom, top, upper_width=None, upper_west=None):
        ring = [(station-width/2, west), (station-width/2, east),
                (station+width/2, east), (station+width/2, west)]
        head = ring if upper_width is None else [
            (station-upper_width/2, upper_west), (station-upper_width/2, east),
            (station+upper_width/2, east), (station+upper_width/2, upper_west),
        ]
        points = [self.point(s,o,bottom) for s,o in ring] + [self.point(s,o,top) for s,o in head]
        faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
        mesh.add(points, faces, material)


def pbr(name, color, roughness, metallic=0.0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return material


def station_materials():
    return [
        pbr(NAVY, (.018,.042,.078), .48),
        pbr(STEEL, (.42,.45,.48), .40, .48),
        pbr(PAPER, (.78,.79,.75), .62),
        pbr(RED, (.58,.022,.034), .41),
        pbr(SCREEN, (.09,.22,.17), .49),
    ]


def paving_object(plan):
    batch = MeshBatch(PAVING)
    for part in plan["parts"]:
        for triangle in part["triangles"]:
            pts = list(map(Vector, triangle))
            if (pts[1]-pts[0]).cross(pts[2]-pts[0]).z < 0:
                pts.reverse()
            batch.add(pts, [(0,1,2)], GRANITE)
    result = batch.finish()
    # The retained footway material has a metric procedural brick pattern.
    # Rotate the UVs along the Aldwych street edge with a common origin.
    direction = Vector((.9958,.0918))
    normal = Vector((-.0918,.9958))
    uv = result.data.uv_layers.active.data
    for i, loop in enumerate(result.data.loops):
        coord = result.data.vertices[loop.vertex_index].co.xy
        uv[i].uv = (coord.dot(direction), coord.dot(normal))
    result["sourceSurface"] = "Visible west and east aprons on the north side of Aldwych"
    return result


def footing(scene, graph, frame, station, width, depth):
    xy = [frame.xy(station,0)]
    xy.extend(frame.xy(station+u*width/2,v*depth/2) for u,v in ((-1,-1),(-1,1),(1,-1),(1,1)))
    hits = [probe(scene,graph,p) for p in xy]
    assert all(name == HOUGHTON and .039 <= h <= .051 for name,h in hits), (station, hits)
    return min(z for _,z in hits) - .001


def docking_posts(frame, elevations):
    mesh = MeshBatch(DOCKS)
    for station, z in zip(frame.stations, elevations, strict=True):
        frame.box(mesh, STEEL, station, .30, -.166, .158, z, z+.271, .276, -.141)
        frame.box(mesh, NAVY, station, .276, -.141, .156, z+.27, z+DOCK_H, .225, -.085)
        frame.box(mesh, BLACK, station, .119, .155, .169, z+.567, z+.744)
        frame.box(mesh, STEEL, station, .055, .166, .176, z+.586, z+.638)
    result = mesh.finish()
    result["modelledDockingPoints"] = len(frame.stations)
    result["standardPostHeightM"] = DOCK_H
    return result


def station_terminal(frame, z):
    mesh = MeshBatch(TERMINAL)
    station = frame.terminal
    frame.box(mesh, STEEL, station, .365, -.26,.26,z,z+.156)
    frame.box(mesh, NAVY, station, .350, -.25,.25,z+.15,z+TERMINAL_H)
    frame.box(mesh, PAPER, station-.178,.008, -.219,.219,z+1.918,z+2.345)
    frame.box(mesh, RED, station-.182,.006, -.219,.219,z+1.821,z+1.920)
    frame.box(mesh, SCREEN, station-.180,.009, -.178,.178,z+.92,z+1.518)
    frame.box(mesh, BLACK, station-.183,.008, -.185,.185,z+.468,z+.825)
    center = z+2.144
    front = station-.187
    vertices=[]
    for angle in range(20):
        t = math.tau*angle/20
        for radius in (.068,.102):
            vertices.append(frame.point(front,radius*math.cos(t),center+radius*math.sin(t)))
    faces = [(2*i,2*i+1,2*((i+1)%20)+1,2*((i+1)%20)) for i in range(20)]
    mesh.add(vertices,faces,RED)
    frame.box(mesh, RED, front-.002,.005,-.123,.123,center-.025,center+.025)
    for x0,x1,z0,color in ((-.153,.08,1.328,PAPER),(-.08,.150,1.199,PAPER),(-.14,-.03,1.06,STEEL)):
        frame.box(mesh, color, station-.187,.008,x0,x1,z+z0,z+z0+.021)
    result = mesh.finish()
    result["standardTerminalHeightM"] = TERMINAL_H
    return result


def tube(mesh, material, start, end, radius, sides=5):
    tangent = (end-start).normalized()
    normal = tangent.cross(Vector((0,0,1)))
    if normal.length < .1:
        normal = tangent.cross(Vector((1,0,0)))
    normal.normalize()
    perpendicular = tangent.cross(normal)
    vertices = []
    for centre in (start,end):
        vertices.extend(centre+radius*(normal*math.cos(math.tau*i/sides)+perpendicular*math.sin(math.tau*i/sides))
                        for i in range(sides))
    faces=[tuple(reversed(range(sides))),tuple(range(sides,2*sides))]
    faces.extend((i,(i+1)%sides,(i+1)%sides+sides,i+sides) for i in range(sides))
    mesh.add(vertices,faces,material)


def cycle_wheel(mesh, frame, station, offset, z):
    radius = .302
    vertices = []
    for i in range(12):
        angle = math.tau*i/12
        for shift,r in ((-.015,radius),(.015,radius),(.015,radius-.025),(-.015,radius-.025)):
            vertices.append(frame.point(station+shift,offset+math.cos(angle)*r,z+radius+math.sin(angle)*r))
    faces=[]
    for i in range(12):
        j=(i+1)%12
        faces.extend((4*i+k,4*j+k,4*j+(k+1)%4,4*i+(k+1)%4) for k in range(4))
    mesh.add(vertices,faces,BLACK)
    for angle in (0,math.pi/2):
        first = frame.point(station,offset-.275*math.cos(angle),z+radius-.275*math.sin(angle))
        last = frame.point(station,offset+.275*math.cos(angle),z+radius+.275*math.sin(angle))
        tube(mesh,STEEL,first,last,.0045,4)


def cycles(frame, elevations):
    mesh = MeshBatch(CYCLES)
    for i in (2,7,11):
        station, z = frame.stations[i], elevations[i]+.004
        for wheel in (.44,1.52):
            cycle_wheel(mesh,frame,station,wheel,z)
        for (a,h),(b,j),material,radius in (
            ((.445,.303),(.568,.745),STEEL,.024), ((.568,.745),(.517,.95),STEEL,.023),
            ((.615,.674),(1.025,.286),RED,.040), ((1.025,.286),(1.160,.680),RED,.031),
            ((1.160,.680),(.615,.674),RED,.036), ((1.025,.286),(1.52,.303),RED,.023),
            ((1.52,.303),(1.160,.680),RED,.021), ((1.160,.675),(1.207,.833),STEEL,.019),
        ):
            tube(mesh, material, frame.point(station,a,z+h),frame.point(station,b,z+j),radius)
        tube(mesh,BLACK,frame.point(station-.24,.49,z+.945),frame.point(station+.24,.49,z+.945),.023)
        frame.box(mesh, BLACK, station,.144,1.115,1.317,z+.826,z+.864)
        frame.box(mesh, RED, station,.076,1.28,1.594,z+.490,z+.564)
    result=mesh.finish()
    result["sampleParkedCycles"]=3
    return result


def walk_probes(scene, graph, plan):
    surface=[probe(scene,graph,xy) for xy in plan["surfaceProbes"]]
    retained=[probe(scene,graph,p["xy"]) for p in plan["routeProbes"]]
    return surface,retained


def verify_fit():
    plan=read(PLAN)
    scene=campus()
    graph=bpy.context.evaluated_depsgraph_get()
    surface,retained=walk_probes(scene,graph,plan)
    assert all(name==PAVING and .02399<=height<=.05001 for name,height in surface)
    assert ASPHALT in {name for name,_ in retained}
    seam=[]
    for row in plan["seamProbes"]:
        old,z0=probe(scene,graph,row["old"])
        new,z1=probe(scene,graph,row["new"])
        owners = WALKWAYS if row["owner"]=="walkway" else (HOUGHTON,)
        assert old in owners and new==PAVING, row
        seam.append(abs(z1-z0))
    assert max(seam)<.015, max(seam)
    frame = StationFrame(plan)
    clear=[]
    for station in frame.stations:
        for offset in (2.16,2.76,3.36,3.96):
            clear.append(probe(scene,graph,frame.xy(station,offset),height=1.15))
    assert all(name==HOUGHTON and .039<=height<=.051 for name,height in clear)
    surface_obj = bpy.data.objects[HOUGHTON]
    vertices = [surface_obj.matrix_world @ vertex.co for vertex in surface_obj.data.vertices]
    ground = BVHTree.FromPolygons(vertices, [polygon.vertices[:] for polygon in surface_obj.data.polygons])
    support_count = 0
    for station, width, depth in [(value,.30,.324) for value in frame.stations] + [(frame.terminal,.365,.52)]:
        for lateral, transverse in ((0,0),(-1,-1),(-1,1),(1,-1),(1,1)):
            xy = frame.xy(station + lateral*width/2, transverse*depth/2)
            contact, normal, _, _ = ground.ray_cast(Vector((*xy, .22)), DOWN, .27)
            assert contact is not None and normal.z > .99 and .039 <= contact.z <= .051
            support_count += 1
    # Test each visible post separately from the ground immediately beneath it.
    for station in frame.stations:
        assert probe(scene,graph,frame.xy(station,0),height=1.0)[0]==DOCKS
    assert probe(scene,graph,frame.xy(frame.terminal,0),height=2.65)[0]==TERMINAL
    objects = [bpy.data.objects[name] for name in NEW_OBJECTS]
    assert all(o.name in bpy.data.collections[COLLECTION].objects for o in objects)
    assert all(f.normal.z>.99 for f in objects[0].data.polygons)
    counts={}
    for o in objects:
        o.data.calc_loop_triangles()
        counts[o.name]=len(o.data.loop_triangles)
    assert sum(counts.values())<2800
    return {"areaM2":plan["restoredAreaM2"],"retainedPavingOverlapM2":plan["retainedPavementOverlapM2"],
            "retainedAsphaltOverlapM2":plan["retainedAsphaltOverlapM2"],"edgeSeparationM":plan["minimumSeparationM"],
            "surfaceProbes":len(surface),"edgePairs":len(seam),"maxEdgeHeightDeltaM":round(max(seam),6),
            "retainedRouteProbes":len(retained),"clearRouteProbes":len(clear),"clearRouteWidthM":1.8,
            "stationGroundContacts":support_count,
            "stationLateralRegistrationM":plan["bicycleStation"]["crossRegistrationOffsetM"],
            "dockingPoints":len(frame.stations),"cycleExamples":3,"terminalHeightM":TERMINAL_H,
            "triangles":sum(counts.values()),"trianglesByObject":counts}


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    record=read(SOURCES)
    hashes={item["path"]:item["sha256"] for item in record["references"] if "path" in item}
    hashes.update({str(path.relative_to(ROOT)):sha(path) for path in (SOURCES,PLAN)})
    assert all(sha(ROOT/path)==digest for path,digest in hashes.items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    scene=campus()
    graph=bpy.context.evaluated_depsgraph_get()
    plan=read(PLAN)
    frame=StationFrame(plan)
    prior,retained=walk_probes(scene,graph,plan)
    assert {name for name,_ in prior}<={DATUM,SUPPORT}, {name for name,_ in prior}
    protected={name:object_fingerprint(bpy.data.objects[name]) for name in GUARDED}
    posts=[footing(scene,graph,frame,s,.30,.324) for s in frame.stations]
    base=footing(scene,graph,frame,frame.terminal,.365,.52)
    authored=station_materials()
    objects=[paving_object(plan),docking_posts(frame,posts),station_terminal(frame,base),cycles(frame,posts)]
    fit=verify_fit()
    assert walk_probes(scene,bpy.context.evaluated_depsgraph_get(),plan)[1]==retained
    assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in protected.items())
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    write(OUT/"audit.json",{
        "version":313,"building":"SITE","destinationCollection":COLLECTION,"baselineSha256":BASE_SHA,
        "componentPath":str(COMPONENT.relative_to(ROOT)),"componentSha256":sha(COMPONENT),
        "fit":fit,"scope":record["scope"],"limitations":record["limitations"],"sources":record["references"],
        "sourceHashes":hashes,"camera":CAMERA,"priorDefects":sorted(set(prior)),
        "protectedGeometry":protected,"footings":posts,"terminalFooting":base,
        "archivedObjects":[],"changedObjects":[],"addedObjects":[o.name for o in objects],
        "addedFingerprints":{o.name:object_fingerprint(o) for o in objects},
        "replacementMaterialBindings":{o.name:[m.name for m in o.data.materials] for o in objects},
        "newMaterialGraphs":{m.name:material_fingerprint(m) for m in authored},
    })
    print("HOUGHTON_GATEWAY_313_SAVED",fit,flush=True)


def render_comparison(objects):
    old=campus()
    scene=bpy.data.scenes.new("Houghton southern gateway comparison")
    for obj in old.objects:
        if obj.type!="MESH" or obj.hide_render:
            continue
        corners=[obj.matrix_world@Vector(p) for p in obj.bound_box]
        if (min(p.x for p in corners)<44 and max(p.x for p in corners)>-42
            and min(p.y for p in corners)<-73 and max(p.y for p in corners)>-170):
            scene.collection.objects.link(obj)
    data=bpy.data.cameras.new("Houghton Aldwych camera")
    camera=bpy.data.objects.new(data.name,data)
    scene.collection.objects.link(camera)
    camera.location=CAMERA["blenderPosition"]
    camera.rotation_euler=(Vector(CAMERA["blenderTarget"])-camera.location).to_track_quat("-Z","Y").to_euler()
    data.sensor_fit="VERTICAL"
    data.angle_y=math.radians(CAMERA["verticalFovDegrees"])
    scene.camera=camera
    scene.world=bpy.data.worlds.new("Houghton afternoon")
    scene.world.use_nodes=True
    sky=scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value=(.79,.82,.89,1)
    sky.inputs["Strength"].default_value=.72
    lamp=bpy.data.lights.new("Aldwych sun","SUN")
    lamp.energy,lamp.angle=1.8,.17
    sun=bpy.data.objects.new(lamp.name,lamp)
    sun.rotation_euler=Vector((.35,.43,-1)).to_track_quat("-Z","Y").to_euler()
    scene.collection.objects.link(sun)
    bpy.context.window.scene=scene
    scene.render.engine="CYCLES"
    scene.cycles.samples,scene.cycles.use_denoising=8,True
    scene.render.resolution_x,scene.render.resolution_y=1120,840
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    views={}
    for name,hide in (("before",True),("after",False)):
        for obj in objects:
            obj.hide_render=hide
        path=OUT/f"{name}-houghton-gateway.png"
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))]=sha(path)
    assert len(set(views.values()))==2
    return views


def review():
    audit=read(OUT/"audit.json")
    assert sha(BASE)==BASE_SHA==audit["baselineSha256"]
    assert sha(COMPONENT)==audit["componentSha256"]
    assert all(sha(ROOT/path)==digest for path,digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    scene=campus()
    plan=read(PLAN)
    prior,retained=walk_probes(scene,bpy.context.evaluated_depsgraph_get(),plan)
    assert sorted([list(value) for value in set(prior)])==audit["priorDefects"]
    with bpy.data.libraries.load(str(COMPONENT)) as (source,target):
        assert set(source.objects)==set(audit["addedObjects"])
        target.objects=audit["addedObjects"]
    for obj in target.objects:
        for i,name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[i]=bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit["addedFingerprints"][obj.name]
    assert all(material_fingerprint(bpy.data.materials[name])==digest
               for name,digest in audit["newMaterialGraphs"].items())
    assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in audit["protectedGeometry"].items())
    fit=verify_fit()
    assert fit==audit["fit"]
    assert walk_probes(scene,bpy.context.evaluated_depsgraph_get(),plan)[1]==retained
    views=render_comparison(target.objects)
    write(OUT/"fresh-process-verification.json",{
        "status":"passed-houghton-gateway-reopen","freshBlenderProcess":True,
        "baselineSha256":BASE_SHA,"componentSha256":audit["componentSha256"],
        "fit":fit,"views":views,"camera":CAMERA,
    })
    print("HOUGHTON_GATEWAY_313_REOPENED",flush=True)


if __name__=="__main__":
    build()
