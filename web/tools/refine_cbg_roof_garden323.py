"""Register the photographed sixth-floor garden in CBG's retained teaching-wing roof."""

from dataclasses import dataclass
from math import atan2, cos, radians, sin, tau
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_cbg_roof203 import frame
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/v322-verified/LSE_campus_detailed_v322.blend"
BASE_SHA = "d5f482c227133c937016ac220df42917f2520bcdab9d3c76341d8a8dd55c365c"
OUT = ROOT / "result/blender/cbg-roof-garden323"
COMPONENT = OUT / "component.blend"
COLLECTION = "CBG_EXTERIOR"
SCENE = "00_CAMPUS_COMPLETE"
PREFIX = "CBG323_roof_"
ARCHIVE = ("CBG204_TEACHING_roof_terrace_glass_guard", "CBG204_TEACHING_roof_terrace_guard_toprail")
SLAB = "CBG203_WING_registered_teaching_floor_plates"
WING = ROOT / "result/blender/cbg-teaching204/audit.json"
MAPPING = ROOT / "result/blender/cbg-georegistration202/rebuild-mapping.json"
EVIDENCE = (
    ("data/collections/cbg-structure223/level6-plan-rshp.jpg",
     "https://oss.gooood.cn/uploads/2021/11/027-LSE-Centre-Building-by-RSHP.jpg",
     "RSHP sixth-floor drawing, three planted beds and the Houghton-facing terrace outline."),
    ("data/collections/exteriors/images/cbg_archdaily_020.jpg",
     "https://images.adsttc.com/media/images/6157/85c7/1248/3401/6477/b805/large_jpg/10190-n26900.jpg?1633125936",
     "Overhead built photography confirms paving, varied planting, slim clear guards and integrated benches."),
    ("data/collections/exteriors/images/cbg_rshp_030.jpg",
     "https://rshp.com/projects/education/lse-centre-building/",
     "Architect's sixth-floor photograph confirms low planting, picnic seating and clear glass edging."),
    ("data/collections/cbg-roof-garden323/lse-roof-terraces-2026-page-33.png",
     "https://info.lse.ac.uk/current-students/estates-division/Assets/Documents/26-0096-Facilities-Guide-2026-27-high-res.PDF#page=33",
     "LSE's 2026/27 guide identifies the landscaped sixth-floor terrace."),
)
TILE_Z = 25.028
SOIL_Z = TILE_Z + .25
UP = Vector((0, 0, 1))
PLAN_BEDS = ((369, 468, 530, 538), (552, 468, 617, 538), (637, 468, 789, 538))
PALETTE = {
    "stone_pale": ((.57, .53, .46), .87),
    "stone_silver": ((.56, .54, .49), .88),
    "stone_warm": ((.52, .48, .42), .89),
    "stone_cool": ((.53, .52, .48), .88),
    "mortar": ((.40, .39, .35), .92),
    "powdercoat": ((.065, .075, .077), .47),
    "soil": ((.072, .063, .046), .93),
    "sage": ((.137, .194, .088), .9),
    "olive": ((.123, .177, .065), .91),
    "grass": ((.219, .288, .066), .89),
    "leaf": ((.065, .119, .038), .96),
    "dry_stems": ((.36, .31, .119), .9),
    "amber": ((.69, .335, .028), .84),
    "violet": ((.247, .178, .358), .84),
    "lavender": ((.305, .251, .398), .85),
    "timber": ((.358, .24, .163), .69),
    "guard_shoe": ((.385, .414, .414), .46),
    "safety_glass": ((.92, .962, .955), .14),
}


@dataclass(frozen=True)
class Terrace:
    front: Vector
    along: Vector
    inward: Vector
    length: float

    @classmethod
    def register(cls):
        corners = read(WING)["registeredWingPolygon"]
        front, near = map(Vector, (corners[6], corners[7]))
        direction = (near - front).normalized()
        return cls(front, direction, Vector((direction.y, -direction.x)), (near-front).length)

    def xy(self, s, t):
        return self.front + self.along * s + self.inward * t

    def station(self, u, v):
        # Register the drawn outer Houghton edge to the corresponding native edge.
        return ((u-270)*self.length/708, (v-425)*self.length/708)

    @property
    def beds(self):
        return [(*self.station(u0, v0), *self.station(u1, v1))
                for u0, v0, u1, v1 in PLAN_BEDS]

    @property
    def limits(self):
        return .46, self.length-.43, .30, 9.45


def world_coordinates():
    return frame(read(MAPPING))


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_campus()


def update_campus():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def configure_materials(geometry):
    for key, (colour, roughness) in PALETTE.items():
        material = geometry.materials.get(key) or bpy.data.materials.new(PREFIX + key)
        material.use_nodes = True
        material.diffuse_color = (*colour, 1)
        shader = material.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if key == "safety_glass":
            shader.inputs["Transmission Weight"].default_value = .96
            shader.inputs["IOR"].default_value = 1.5
            material["webOpacity"], material["webClosedGlazing"] = .19, True
        geometry.materials[key] = material


def surface(geometry, family, material, vertices, faces):
    points, polygons = geometry.batches.setdefault((family, material), ([], []))
    index = len(points)
    points.extend(vertices)
    polygons.extend(tuple(index + i for i in face) for face in faces)


def pave(geometry, terrace):
    s0, s1, t0, t1 = terrace.limits
    geometry.box("paving_bedding", "mortar", ((s0+s1)/2, (t0+t1)/2, 25.005),
                 (s1-s0, t1-t0, .020))
    colours = ("stone_pale", "stone_silver", "stone_warm", "stone_cool")
    tile = .81
    for row in range(15):
        y0 = t0 + (t1-t0)*row/15
        y1 = t0 + (t1-t0)*(row+1)/15
        x = s0 - (tile/2 if row % 2 else 0)
        column = 0
        while x < s1:
            left, right = max(x, s0), min(x+tile, s1)
            if right-left > .035:
                variation = (row*11+column*7+column//6) % 10
                colour = colours[variation % 4] if variation < 4 else colours[0]
                x0,x1,y_min,y_max = left+.003,right-.003,y0+.003,y1-.003
                surface(geometry,"paving_tops",colour,
                        [(x0,y_min,TILE_Z),(x1,y_min,TILE_Z),(x1,y_max,TILE_Z),(x0,y_max,TILE_Z)],
                        [(0,1,2,3)])
            x, column = x+tile, column+1


def mound(geometry, material, centre, a, b, height, seed):
    # Leaf masses intersect one another within each bed and have a low, rounded crown.
    sides = len(seed)
    points = []
    for radius, level in ((.63,-.12),(1.,.27),(.59,.77)):
        for index in range(sides):
            angle = tau*index/sides
            flutter = seed[index]
            points.append((centre[0]+a*(cos(angle)*radius*flutter+.31*level),
                           centre[1]+b*(sin(angle)*radius*flutter-.22*level),
                           centre[2]+height*(level+(flutter-.95)*.56)))
    points.append((centre[0]+a*.33, centre[1]-b*.27, centre[2]+height))
    faces = [tuple(reversed(range(sides)))]
    for ring in range(2):
        for i in range(sides):
            j = (i+1) % sides
            base,top = ring*sides,(ring+1)*sides
            faces.append((base+i,base+j,top+j,top+i))
    faces.extend((2*sides+i,2*sides+(i+1)%sides,3*sides) for i in range(sides))
    geometry.add("mixed_perennial_mounds",material,points,faces)


def grasses(geometry, rng, x, y, height):
    for blade in range(6):
        angle = rng.uniform(0,tau)
        direction = Vector((cos(angle),sin(angle)))
        edge = Vector((-direction.y,direction.x))
        width,lean = rng.uniform(.025,.059),rng.uniform(.18,.32)
        tip = height*rng.uniform(.91,1.34)
        centre = Vector((x,y)) + direction*rng.uniform(.02,.18)
        vertices = [(*(centre-edge*width/2),SOIL_Z),
                    (*(centre+edge*width/2),SOIL_Z),
                    (*(centre+direction*lean*.34+edge*width*.37),SOIL_Z+tip*.53),
                    (*(centre+direction*lean*.34-edge*width*.37),SOIL_Z+tip*.53),
                    (*(centre+direction*lean),SOIL_Z+tip)]
        surface(geometry,"arching_ornamental_grass","dry_stems" if blade%3==0 else "grass",
                vertices,[(0,1,2,3),(3,2,4)])


def blossom_spray(geometry, rng, material, x, y, z):
    for head in range(5):
        angle = rng.uniform(0,tau)
        reach = rng.uniform(.08,.32)
        radius = rng.uniform(.032,.064) if material == "amber" else rng.uniform(.027,.052)
        cx,cy = x+cos(angle)*reach,y+sin(angle)*reach
        elevation = z-reach*.44+rng.uniform(-.03,.03)
        vertices = [(cx,cy,elevation+.022)]
        for offset in range(5):
            theta = angle+tau*offset/5
            vertices.append((cx+radius*cos(theta),cy+radius*sin(theta),elevation+rng.uniform(-.015,.015)))
        surface(geometry,"perennial_blossoms",material,vertices,
                [(0,index+1,(index+1)%5+1) for index in range(5)])


def slats(geometry, family, x, y, z, length, count):
    for index in range(count):
        geometry.box(family, "timber", (x, y+(index-(count-1)/2)*.142, z),
                     (length, .126, .05))


def plant(geometry, terrace):
    rng = Random(32306)
    foliage = ("sage", "olive", "grass", "leaf", "dry_stems")
    blooms = ("amber", "amber", "violet", "lavender")
    for s0, t0, s1, t1 in terrace.beds:
        width, length = t1-t0, s1-s0
        x, y = (s0+s1)/2, (t0+t1)/2
        for sx in (s0+.048, s1-.048):
            geometry.box("planter_edges", "powdercoat", (sx, y, TILE_Z+.166), (.094, width, .332))
        for ty in (t0+.048, t1-.048):
            geometry.box("planter_edges", "powdercoat", (x, ty, TILE_Z+.166), (length-.192, .094, .332))
        geometry.box("planter_soil", "soil", (x, y, SOIL_Z-.043), (length-.20, width-.20, .086))
        columns = max(2, round(length/.97))
        for column in range(columns):
            for row in range(5):
                xx = s0+(column+.53)*length/columns+rng.uniform(-.36,.36)
                yy = t0+(row+.53)*width/5+rng.uniform(-.30,.30)
                a,b = rng.uniform(.44,.69),rng.uniform(.43,.64)
                xx = min(max(xx,s0+a+.15),s1-a-.20)
                yy = min(max(yy,t0+b+.15),t1-b-.19)
                h = rng.uniform(.22,.53)
                seed = [rng.uniform(.83,1.07) for _ in range(6)]
                leaf = foliage[(column//2+row//2+rng.randrange(3))%len(foliage)]
                mound(geometry,leaf,(xx,yy,SOIL_Z),a,b,h,seed)
                if (column+2*row)%4 == 0:
                    grasses(geometry,rng,xx,yy,h*1.44)
                elif (column+row)%3:
                    bloom = blooms[(column//2+row//2)%4]
                    blossom_spray(geometry,rng,bloom,xx+.15,yy-.08,SOIL_Z+h+.026)
        # The built beds carry short inset seats at their ends. Set each
        # fitted seat just outside its nearest planter edge.
        seat_x = s1+.28
        seat_y = t1-.9
        slats(geometry, "planter_bench_slats", seat_x, seat_y, TILE_Z+.425, .50, 10)
        for side in (-.53, .53):
            geometry.box("bench_supports", "powdercoat", (seat_x, seat_y+side, TILE_Z+.195),
                         (.45, .085, .39))

    # The same photograph verifies a slatted picnic table on the wider route.
    x, y = terrace.station(331, 506)
    slats(geometry, "picnic_slats", x, y, TILE_Z+.75, 1.82, 6)
    for side in (-.66, .66):
        slats(geometry, "picnic_slats", x, y+side, TILE_Z+.44, 1.82, 2)
        for end in (-.70, .70):
            geometry.box("bench_supports", "powdercoat", (x+end, y+side/2, TILE_Z+.35),
                         (.08, .69, .70))


def guard_spans(terrace):
    # The approximately 10m far end is visible against the raised end core.
    return [((.32,.17),(terrace.length-.32,.17)),
            ((terrace.length-.16,.27),(terrace.length-.16,9.48)),
            ((.17,.27),(.17,9.46))]


def clear_guards(geometry, terrace):
    for start, stop in guard_spans(terrace):
        a, b = Vector(start), Vector(stop)
        length = (b-a).length
        angle = atan2(b.y-a.y,b.x-a.x)
        count = max(1, round(length/1.65))
        panel = length/count
        for index in range(count):
            centre = a.lerp(b,(index+.5)/count)
            geometry.box("clear_guard_panels", "safety_glass", (*centre,TILE_Z+.617),
                         (panel-.014,.023,1.08),angle)
        geometry.box("guard_sill_shoes", "guard_shoe", (*a.lerp(b,.5),TILE_Z+.055),
                     (length,.102,.11),angle)


def build_geometry(terrace):
    geometry = RoomGeometry(bpy.data.collections[COLLECTION], PREFIX)
    configure_materials(geometry)
    pave(geometry, terrace)
    plant(geometry, terrace)
    clear_guards(geometry, terrace)
    objects = geometry.finish()
    _, world = world_coordinates()
    for obj in objects:
        for vertex in obj.data.vertices:
            x,y,z = vertex.co
            vertex.co = world((*terrace.xy(x,y),z))
        # The coordinates of the terrace follow the entrance-to-tower direction
        # in the plan; its inward axis reflects the mesh's local winding.
        obj.data.flip_normals()
        obj.data.update()
        obj["destinationCollection"] = COLLECTION
        obj["architecturalScope"] = "Sixth-floor Houghton roof garden"
    for obj in (asset for asset in objects if asset.name.startswith(PREFIX+"mixed_perennial_mounds")):
        for face in obj.data.polygons:
            face.use_smooth = True
    return objects


def mesh_bvh(objects):
    vertices, faces = [], []
    for obj in objects:
        start = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(start + index for index in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def verify_fit():
    update_campus()
    terrace = Terrace.register()
    _, world = world_coordinates()
    local = lambda s,t,z: world((*terrace.xy(s,t),z))
    objects = sorted((obj for obj in bpy.data.collections[COLLECTION].objects
                      if obj.name.startswith(PREFIX)),key=lambda obj: obj.name)
    assert objects and all(not obj.hide_render for obj in objects)
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    slab_tree = mesh_bvh([bpy.data.objects[SLAB]])
    finish = mesh_bvh([obj for obj in objects if obj.name.startswith(PREFIX+"paving_")])
    route = mesh_bvh([obj for obj in objects if not obj.name.startswith(PREFIX+"paving_")])
    support_hits = 0
    for obj in objects:
        if obj.name.startswith(PREFIX+"paving_tops"):
            for poly in obj.data.polygons:
                assert poly.normal.z > .99
                sample = poly.center
                hit = slab_tree.ray_cast(sample+UP*.04,-UP,.14)[0]
                assert hit is not None and abs(hit.z-24.995)<.004
                support_hits += 1
    probes = 0
    for t in (1.03, 1.46, 8.46, 8.89):
        for s in range(2, 48):
            assert finish.ray_cast(local(s+.2,t,TILE_Z+.1),-UP,.17)[0] is not None
            assert route.ray_cast(local(s+.2,t,TILE_Z+1.1),-UP,1.07)[0] is None
            probes += 1
    panels = bpy.data.objects[PREFIX+"clear_guard_panels"]
    material = panels.data.materials[0]
    shader = material.node_tree.nodes["Principled BSDF"]
    assert material["webClosedGlazing"] and material["webOpacity"] == .19
    assert shader.inputs["Metallic"].default_value == 0 and shader.inputs["Transmission Weight"].default_value > .95
    glass = mesh_bvh([panels])
    glass_hits = 0
    for start, stop in guard_spans(terrace):
        a,b = map(Vector,(start,stop))
        count = round((b-a).length/1.65)
        axis = (b-a).normalized()
        inward = Vector((-axis.y,axis.x))
        for index in range(count):
            point = a.lerp(b,(index+.5)/count)
            begin, end = [local(*(point+offset*inward),TILE_Z+.61) for offset in (-.16,.16)]
            assert glass.ray_cast(begin,(end-begin).normalized(),.33)[0] is not None
            glass_hits += 1
    for obj in objects:
        obj.data.calc_loop_triangles()
    triangles = sum(len(obj.data.loop_triangles) for obj in objects)
    assert triangles < 12200, triangles
    assert support_hits > 880 and glass_hits >= 40
    return {"pavingSupportProbes": support_hits,"clearRouteProbes": probes,"glassPanelProbes": glass_hits,
            "mainPlantingBeds":len(terrace.beds),"triangles":triangles,
            "pavedDeckMetres":round(terrace.limits[1]-terrace.limits[0],3),
            "slabElevation":24.995,"pavingElevation":TILE_Z,"newImageTextures":0}


def views():
    terrace = Terrace.register()
    _, world = world_coordinates()
    def pose(s,t,z):
        return world((*terrace.xy(s,t),z))
    return {
        "roof-garden": (pose(22,-37,54),pose(24,3.8,27.0),44),
        "terrace-detail": (pose(8,8.6,28.4),pose(20.8,4.6,25.7),53),
    }


def web_view():
    eye, target, fov = views()["roof-garden"]
    convert = lambda value: [round(value.x,4),round(value.z,4),round(-value.y,4)]
    return {"code":"CBG","name":"cbg-level6-roof-garden","label":"Centre Building六层屋顶花园",
            "view":{"position":convert(eye),"target":convert(target),"fov":fov}}


def render_comparison(component):
    scene = bpy.data.scenes.new("CBG323 rooftop proof")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    scene.world = bpy.data.worlds.new("CBG323 daylight")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.72,.80,.91,1)
    sky.inputs["Strength"].default_value = .72
    sun_data = bpy.data.lights.new("CBG323 daylight sun","SUN")
    sun_data.energy, sun_data.angle = 1.7,.16
    sun = bpy.data.objects.new(sun_data.name,sun_data)
    sun.rotation_euler = Vector((.25,.53,-1)).to_track_quat("-Z","Y").to_euler()
    scene.collection.objects.link(sun)
    camera_data = bpy.data.cameras.new("CBG323 review camera")
    camera_data.sensor_fit = "VERTICAL"
    camera = bpy.data.objects.new(camera_data.name,camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    bpy.context.window.scene = scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 8,True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1120,754,100
    scene.render.image_settings.file_format = "PNG"
    hashes = {}
    for view,(eye,target,fov) in views().items():
        camera.location = eye
        camera.rotation_euler = (target-eye).to_track_quat("-Z","Y").to_euler()
        camera_data.angle_y = radians(fov)
        for phase in ("before","after"):
            for obj in component:
                obj.hide_render = phase == "before"
            for name in ARCHIVE:
                bpy.data.objects[name].hide_render = phase == "after"
            path = OUT / f"{phase}-{view}.png"
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            hashes[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(hashes.values())) == 4
    return hashes


def build():
    open_baseline()
    OUT.mkdir(parents=True,exist_ok=True)
    before = {obj.name:object_fingerprint(obj) for obj in bpy.data.collections[COLLECTION].all_objects}
    old_materials = set(bpy.data.materials.keys())
    objects = build_geometry(Terrace.register())
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name],True)
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name,digest in before.items())
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    materials = {material.name for obj in objects for material in obj.data.materials}
    assert materials.isdisjoint(old_materials)
    refs = [{"path":path,"url":url,"scope":scope} for path,url,scope in EVIDENCE]
    inputs = [ROOT / entry["path"] for entry in refs]+[WING,MAPPING]
    write(OUT/"audit.json",{
        "version":323,"building":"CBG","destinationCollection":COLLECTION,
        "baselineSha256":BASE_SHA,"componentPath":str(COMPONENT.relative_to(ROOT)),"componentSha256":sha(COMPONENT),
        "addedObjects":[obj.name for obj in objects],"archivedObjects":list(ARCHIVE),"changedObjects":[],
        "protectedObjectFingerprints":before,
        "addedFingerprints":{obj.name:object_fingerprint(obj) for obj in objects},
        "replacementMaterialBindings":{},
        "newMaterialGraphs":{name:material_fingerprint(bpy.data.materials[name]) for name in sorted(materials)},
        "sourceHashes":{str(path.relative_to(ROOT)):sha(path) for path in inputs},
        "sources":refs,"fit":fit,"gallerySuggestions":[web_view()],
        "scope":"Model the three main sixth-floor garden beds, pale stone deck, photographed seating and panelled clear guards.",
        "limitations":["The architecture and planting photos were published in the built project gallery. The handbook confirms current use; planting and furniture may vary seasonally.",
                       "Bed dimensions fit the architect drawing to the existing native perimeter. Glass joints, plant group sizes and seat placement use photographic estimates."],
    })
    print("CBG323_ROOF_GARDEN",fit,flush=True)


def review():
    audit = read(OUT/"audit.json")
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT/path)==checksum for path,checksum in audit["sourceHashes"].items())
    open_baseline()
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects) == set(audit["addedObjects"])
        loaded.objects = audit["addedObjects"]
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit["addedFingerprints"][obj.name]
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render = True
        set_layer_hidden(bpy.data.objects[name],True)
    assert all(object_fingerprint(bpy.data.objects[name])==digest
               for name,digest in audit["protectedObjectFingerprints"].items())
    assert all(material_fingerprint(bpy.data.materials[name])==digest for name,digest in audit["newMaterialGraphs"].items())
    assert verify_fit()==audit["fit"]
    write(OUT/"fresh-process-verification.json",{
        "status":"passed-cbg-roof-garden-reopen","freshBlenderProcess":True,
        "baselineSha256":BASE_SHA,"componentSha256":sha(COMPONENT),"fit":audit["fit"],
        "views":render_comparison(loaded.objects),
    })
    print("CBG323_ROOF_GARDEN_REOPENED",flush=True)


if __name__ == "__main__":
    build()
