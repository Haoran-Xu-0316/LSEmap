"""Build and independently review the park frontage and court at 61–62 Lincoln's Inn Fields."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v313-verified/LSE_campus_detailed_v313.blend"
BASE_SHA = "08789f72529ac0aa15c30ec30c7529959e65b9cffe9caf8cfd293243a0c2d8de"
SOURCES = ROOT / "data/collections/webster-frontage314/sources.json"
SITE = ROOT / "result/blender/site_geometry.json"
SITE_SHA = "c6075140529797be9b432f293c44651b0ae812eb02f4aa90206260e0dfd0a79b"
OUT = ROOT / "result/blender/webster-frontage314"
COMPONENT = OUT / "component.blend"
COLLECTION = "01_CITY_CONTEXT_estimated_heights"
OSM = "way/181939043"
PROXY = f"Context_{OSM}_"
ARCHIVES = (PROXY + "wall_0_0", PROXY + "wall_0_1")
ROOF = PROXY + "roof"
RETAINED = tuple(PROXY + f"wall_0_{index}" for index in range(2, 8)) + (ROOF,)
DATUM = "SITE216_Expanded_flat_map_datum"
ASPHALT = "STREET227_Asphalt_clipped_beneath_retained_stone"
PREFIX = "WEBSTER314_"
WALL = "park_elevation_stone"
GLASS = "recessed_glazing"
RAIL = "forecourt_iron_railings"
PAVING = "forecourt_paving"
PARASOLS = "terrace_striped_parasols"
COURT = 12.9
PAVING_APPROACH = 15.35
DOWN = Vector((0, 0, -1))
COLOR = {
    "limestone": ((.57, .535, .453), .83),
    "cornice": ((.605, .563, .474), .74),
    "shadowed_stone": ((.385, .348, .29), .86),
    "glass": ((.23, .32, .35), .32),
    "glass_shade": ((.16, .229, .251), .44),
    "paving": ((.414, .365, .292), .92),
    "paving_lighter": ((.45, .401, .324), .92),
    "walk": ((.365, .354, .322), .89),
    "canvas_teal": ((.148, .348, .316), .9),
    "canvas_cream": ((.73, .697, .575), .9),
    "canvas_clay": ((.52, .289, .167), .92),
    "terracotta": ((.46, .174, .071), .84),
}
REUSED = {
    "white_sashes": "CONTEXT199_wall_white",
    "iron": "SITE171_Houghton_satin_black_paint",
    "timber": "Oak public interior",
    "boundary_brick": "CONTEXT199_wall_brick_brick",
    "hedge": "LANDSCAPE199_foliage_deep",
    "hedge_light": "LANDSCAPE199_foliage_soft",
}


class Frontage:
    def __init__(self):
        record = next(b for b in read(SITE)["buildings"] if b["id"] == OSM)
        assert record["properties"]["addr:housenumber"] == "61-62"
        ring = record["rings"][0]
        self.origin = Vector((*ring[2], 0))
        north = Vector((*ring[0], 0)) - self.origin
        self.width = north.length
        self.axis = north.normalized()
        self.inward = Vector((-self.axis.y, self.axis.x, 0))
        self.joint = self.local(Vector((*ring[1], 0)))

    def world(self, x, y, z):
        return self.origin + self.axis*x + self.inward*y + Vector((0, 0, z))

    def local(self, point):
        delta = Vector(point) - self.origin
        return Vector((delta.dot(self.axis), delta.dot(self.inward), delta.z))

    def facade(self, x, y, z):
        station, offset, _ = self.joint
        shift = (x/station if x <= station else (self.width-x)/(self.width-station)) * offset
        return self.world(x, y+shift, z)

    @property
    def gate(self):
        return self.width/2 - 1.26, self.width/2 + 1.26


class Batch:
    """Combine one construction family into a mesh with explicit material slots."""

    def __init__(self, frame, family, finishes):
        self.frame = frame
        self.family = family
        self.finishes = finishes
        self.vertices, self.faces, self.roles = [], [], []

    def add(self, role, points, faces, facade=False):
        offset = len(self.vertices)
        transform = self.frame.facade if facade else self.frame.world
        self.vertices.extend(transform(*p) for p in points)
        self.faces.extend(tuple(offset+i for i in face) for face in faces)
        self.roles.extend([role] * len(faces))

    def box(self, role, x0, x1, y0, y1, z0, z1, facade=False, has_caps=True):
        points = [(x, y, z) for z in (z0, z1)
                  for x, y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
        faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
        self.add(role, points, faces if has_caps else faces[2:], facade=facade)

    def panel(self, role, contours, front, back):
        paths = [[Vector((x, z, 0)) for x, z in path] for path in contours]
        points = [p for path in contours for p in path]
        n = len(points)
        triangles = tessellate_polygon(paths)
        assert triangles
        vertices = [(x, y, z) for y in (front,back) for x,z in points]
        faces = list(triangles) + [tuple(n+i for i in reversed(face)) for face in triangles]
        start = 0
        for path in contours:
            for i in range(len(path)):
                a,b = start+i,start+(i+1)%len(path)
                faces.append((b,a,a+n,b+n))
            start += len(path)
        self.add(role, vertices, faces, facade=True)

    def surround(self, role, outer, inner, face, reveal):
        points = [(x, y, z) for ring,y in ((outer,face),(inner,face),(inner,reveal))
                  for x,z in ring]
        faces = []
        for i in range(4):
            j = (i+1)%4
            faces.extend([(i,j,j+4,i+4),(i+4,j+4,j+8,i+8)])
        self.add(role, points, faces, facade=True)

    def finish(self):
        name = PREFIX + self.family
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        materials = list(dict.fromkeys(self.roles))
        slots = {role: slot for slot,role in enumerate(materials)}
        for role in materials:
            mesh.materials.append(self.finishes[role])
        uv = mesh.uv_layers.new(name="SurfaceUV")
        for face, role in zip(mesh.polygons, self.roles, strict=True):
            face.material_index = slots[role]
            points = [mesh.vertices[index].co for index in face.vertices]
            axis = (points[1] - points[0]).normalized()
            cross = face.normal.cross(axis)
            for loop,p in zip(face.loop_indices, points, strict=True):
                relative = p - points[0]
                if abs(face.normal.z) > .9:
                    local = self.frame.local(p)
                    uv.uv[loop].vector = local.xy
                else:
                    uv.uv[loop].vector = (relative.dot(axis), relative.dot(cross))
        obj = bpy.data.objects.new(name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        obj["destinationCollection"] = COLLECTION
        obj["sourceBuildingOSM"] = OSM
        return obj


def rectangle(x0, x1, z0, z1):
    return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]


def courtyard_prism(batch, role, x, y, levels, sides=8):
    points = [(x+radius*math.cos(math.tau*i/sides),
               y+radius*math.sin(math.tau*i/sides), z)
              for radius,z in levels for i in range(sides)]
    cap = sides*(len(levels)-1)
    faces = [tuple(reversed(range(sides))), tuple(range(cap,cap+sides))]
    for level in range(len(levels)-1):
        for i in range(sides):
            left = level*sides+i
            right = level*sides+(i+1)%sides
            faces.append((left,right,right+sides,left+sides))
    batch.add(role, points, faces)


def campus():
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def finishes():
    palette = {role: bpy.data.materials[name] for role,name in REUSED.items()}
    for role, (color,roughness) in COLOR.items():
        mat = bpy.data.materials.new(PREFIX + role)
        mat.diffuse_color = (*color,1)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = roughness
        if role.startswith("glass"):
            bsdf.inputs["Metallic"].default_value = .17
        palette[role] = mat
    return palette


def bays(frame):
    rows = ((.12,3.53,1.67),(4.48,7.27,1.52),(8.65,10.7,1.47),(12.08,13.88,1.43))
    for row, (lo,hi,width) in enumerate(rows):
        for column, proportion in enumerate((.161,.333,.5,.667,.835)):
            x = frame.width*proportion
            opening = 1.76 if row == 0 and column == 2 else width
            yield row,column,(x-opening/2,x+opening/2,lo,hi)


def exterior(frame, palette):
    stone = Batch(frame, WALL, palette)
    trim = Batch(frame, "cornices_sills_and_balustrade", palette)
    joinery = Batch(frame, "white_sashes_and_ground_joinery", palette)
    windows = Batch(frame, GLASS, palette)
    openings = list(bays(frame))
    for lo,hi in ((0,3.83),(3.83,7.9),(7.9,11.4),(11.4,15.57)):
        cutouts = [list(reversed(rectangle(*bounds))) for _,_,bounds in openings if lo < bounds[2] < hi]
        assert len(cutouts) == 5
        stone.panel("limestone", [rectangle(0,frame.width,lo,hi), *cutouts], 0, .38)
    for row,column,(x0,x1,z0,z1) in openings:
        width, height = x1-x0, z1-z0
        center, middle = (x0+x1)/2,(z0+z1)/2
        recess = .198 if row else .28
        frame_width = .10 if row else .105
        face = "white_sashes" if row else "timber"
        if row:
            trim.surround("cornice",rectangle(x0-.105,x1+.105,z0-.123,z1+.11),
                          rectangle(x0-.014,x1+.014,z0-.013,z1+.012),-.096,.018)
            trim.box("cornice",x0-.18,x1+.18,-.188,.032,z0-.132,z0-.054,facade=True)
        else:
            trim.box("cornice",x0-.12,x1+.12,-.13,.02,z1+.055,z1+.14,facade=True)
        frame_opening = rectangle(x0+frame_width,x1-frame_width,z0+frame_width,z1-frame_width)
        joinery.surround(face,rectangle(x0,x1,z0,z1),frame_opening,recess,recess+.055)
        if row:
            bar = rectangle(x0+frame_width,x1-frame_width,middle-.052,middle+.052)
            parts = ((z0+frame_width,middle-.052,"glass"),(middle+.052,z1-frame_width,"glass_shade"))
        else:
            bar = rectangle(center-.047,center+.047,z0+frame_width,z1-frame_width)
            parts = ((z0+frame_width,z1-frame_width,"glass_shade" if column==2 else "glass"),)
        joinery.add(face,[(x,recess-.017,z) for x,z in bar],[(0,1,2,3)],facade=True)
        for lower,upper,role in parts:
            points = [(x,recess+.049,z) for x,z in rectangle(x0+frame_width,x1-frame_width,lower,upper)]
            windows.add(role, points, [(0,1,2,3)], facade=True)
    # The deep first cornice and distinct recessed balustrade carry the silhouette.
    for bottom,top,depth,role in (
        (0,.115,.11,"shadowed_stone"),(3.94,4.13,.22,"cornice"),(4.14,4.23,.15,"cornice"),
        (7.89,7.98,.197,"shadowed_stone"),(7.985,8.15,.25,"cornice"),
        (11.37,11.49,.24,"shadowed_stone"),(11.495,11.695,.36,"cornice"),
        (11.70,11.83,.34,"cornice"),(14.55,14.67,.147,"shadowed_stone"),
        (15.36,15.62,.27,"shadowed_stone"),(15.625,15.82,.24,"cornice"),
        (16.78,16.91,.295,"cornice"),(16.915,17.0,.205,"shadowed_stone"),
    ):
        trim.box(role,0,frame.width,-depth,.042,bottom,top,facade=True)
    for center in [0,*[frame.width*i/5 for i in range(1,5)],frame.width]:
        trim.box("limestone",max(0,center-.42),min(frame.width,center+.42),-.156,.265,15.82,16.781,facade=True)
    for span in range(5):
        for station in (.29,.43,.57,.71):
            x = frame.width*((span+station)/5)
            trim.box("limestone",x-.104,x+.104,-.123,.027,15.82,16.781,facade=True,has_caps=False)
    front = stone.finish()
    front["originalObject"] = ARCHIVES[0]
    front["webGeometrySource"] = ARCHIVES[0]
    front["registeredSourceWalls"] = list(ARCHIVES)
    return [front,trim.finish(),joinery.finish(),windows.finish()]


def terrace_paving(frame, palette):
    paving = Batch(frame, PAVING, palette)
    paving.box("paving", .065,frame.width-.065,-COURT,-.04,-.048,.018)
    gate_a,gate_b = frame.gate
    spans = ((.066,gate_a), (gate_a,gate_b), (gate_b,frame.width-.066))
    depth = 1.04
    count = math.ceil((COURT-.04)/depth)
    for row in range(count):
        y0, y1 = max(-COURT, -(row+1)*depth), min(-.04,-row*depth)
        for span, (u,v) in enumerate(spans):
            columns = math.ceil((v-u)/1.19)
            stride = (v-u)/columns
            cuts = [u] + [u+stride*(i+(row%2)*.36) for i in range(1,columns)] + [v]
            for index,(a,b) in enumerate(zip(cuts,cuts[1:])):
                role = "walk" if span == 1 else ("paving_lighter" if (row+index)%4==0 else "paving")
                points = [(a+.009,y0+.009,.036),(b-.009,y0+.009,.036),
                          (b-.009,y1-.009,.036),(a+.009,y1-.009,.036)]
                paving.add(role, points, [(0,1,2,3)])
    paving.box("walk",gate_a,gate_b,-PAVING_APPROACH,-COURT,-.048,.025)
    return paving.finish()


def railing(frame, palette):
    barrier = Batch(frame, RAIL, palette)
    brick = Batch(frame, "lindsey_side_brick_boundary_and_stone_piers", palette)
    gate_a,gate_b = frame.gate
    brick.box("boundary_brick",.075,.32,-COURT,-.09,.036,2.05)
    brick.box("cornice",.067,.34,-COURT,-.085,2.046,2.143)
    for x in (.35,gate_a-.17,gate_b+.17,frame.width-.35):
        brick.box("limestone",x-.13,x+.13,-COURT+.015,-COURT+.28,.036,1.43)
        brick.box("cornice",x-.16,x+.16,-COURT,-COURT+.30,1.42,1.52)
    for a,b in ((.46,gate_a-.23),(gate_b+.23,frame.width-.46)):
        for base in (.235,1.12):
            barrier.box("iron",a,b,-COURT+.107,-COURT+.15,base,base+.055)
        count = math.floor((b-a)/.31)
        for i in range(count+1):
            position=a+.045+(b-a-.09)*i/count
            barrier.box("iron",position-.023,position+.023,-COURT+.098,-COURT+.158,.036,1.39,has_caps=False)
    return [barrier.finish(),brick.finish()]


def parasol(batch, x, y, radius):
    top, eave = 3.17, 2.50
    center = (x,y,top)
    rotation = math.pi/8
    palette = (("canvas_teal",.0,.25),("canvas_cream",.25,.38),("canvas_clay",.38,.53),
               ("canvas_cream",.53,.66),("canvas_teal",.66,1.0))
    corners = [Vector((x+radius*math.cos(rotation+math.tau*i/8),
                       y+radius*math.sin(rotation+math.tau*i/8),eave)) for i in range(8)]
    for p,q in zip(corners,corners[1:]+corners[:1]):
        for role,lower,upper in palette:
            a,b = p.lerp(q,lower),p.lerp(q,upper)
            points = [center,a,b,a-Vector((0,0,.15)),b-Vector((0,0,.15))]
            batch.add(role, points, [(0,1,2),(1,3,4,2)])
    courtyard_prism(batch,"timber",x,y,[(.044,.036),(.039,top-.03)],6)
    courtyard_prism(batch,"iron",x,y,[(.205,.036),(.2,.104)],8)


def court_objects(frame,palette):
    canopy = Batch(frame,PARASOLS,palette)
    planting = Batch(frame,"terrace_potted_planting",palette)
    for x,y,radius in ((2.67,-4.4,1.67),(frame.width-2.7,-4.4,1.68),
                       (frame.width-3.6,-9.38,1.61)):
        parasol(canopy,x,y,radius)
    for x,y,vessel in ((frame.gate[0]-.66,-8.78,"terracotta"),(frame.gate[1]+.65,-8.75,"iron"),
                       (2.1,-10.96,"iron"),(frame.width-2.09,-10.51,"terracotta")):
        courtyard_prism(planting,vessel,x,y,[(.173,.036),(.262,.51)],6)
        courtyard_prism(planting,"hedge" if vessel=="iron" else "hedge_light",
                        x,y,[(.134,.493),(.327,.78),(.105,1.31)],5)
    return [canopy.finish(),planting.finish()]


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def tree(obj):
    local = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return BVHTree.FromPolygons(local,[tuple(p.vertices) for p in obj.data.polygons])


def scene_ground(frame):
    scene = campus()
    graph = bpy.context.evaluated_depsgraph_get()
    samples = []
    for x in (.4,frame.gate[0]+.2,frame.width/2,frame.gate[1]-.2,frame.width-.4):
        for y in (-.23,-2.5,-5,-8,-11,-12.8,-15.22):
            hit,point,normal,_,obj,_ = scene.ray_cast(graph,frame.world(x,y,.018),DOWN,distance=.15)
            assert hit and obj.name == DATUM and normal.z > .99, (x,y,obj.name if hit else None)
            samples.append([round(x,6),y,round(point.z,5)])
    street = [scene.ray_cast(graph,frame.world(x,-22,.2),DOWN,distance=.3) for x in (2,8.3,14.5)]
    assert all(hit and obj.name==ASPHALT and abs(point.z-.024)<.0001 for hit,point,_,_,obj,_ in street)
    return samples


def protected_fingerprints(scene):
    names = list(RETAINED) + [DATUM,ASPHALT]
    names.extend(o.name for o in scene.objects if o.name.startswith("LINDSEY277_"))
    return {name:object_fingerprint(bpy.data.objects[name]) for name in names}


def verify_fit():
    frame = Frontage()
    wall = bpy.data.objects[PREFIX+WALL]
    glass = bpy.data.objects[PREFIX+GLASS]
    wall_tree,glass_tree = tree(wall),tree(glass)
    recess = []
    for row,column,(a,b,z0,z1) in bays(frame):
        x,z=(a+b)/2+.215,(z0+z1)/2+.135
        start = frame.facade(x,-.29,z)
        assert wall_tree.ray_cast(start,frame.inward,.92)[0] is None, (row,column,"occluded aperture")
        glazed,_,_,distance = glass_tree.ray_cast(start,frame.inward,.92)
        assert glazed is not None and distance>.45, (row,column,"missing recessed infill")
        recess.append(round(distance-.29,5))
    for z in (2.,5.37,9.09,13.02):
        assert wall_tree.ray_cast(frame.facade(.61,-.6,z),frame.inward,1.)[0] is not None
    rail_tree = tree(bpy.data.objects[PREFIX+RAIL])
    for x in (frame.gate[0]+.02, frame.width/2,frame.gate[1]-.02):
        assert rail_tree.ray_cast(frame.world(x,-COURT-.25,.82),frame.inward,.52)[0] is None
    floor = bpy.data.objects[PREFIX+PAVING]
    paving_tree = tree(floor)
    court_levels = []
    for x in (.9,frame.width/2,frame.width-.9):
        for y in (-2.24,-6.46,-10.91):
            landing = paving_tree.ray_cast(frame.world(x,y,.4),DOWN,.45)[0]
            assert landing is not None and landing.z >= .01799
            court_levels.append(round(landing.z,4))
    new = [o for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(PREFIX)]
    totals = sum(triangles(obj) for obj in new)
    removed = sum(triangles(bpy.data.objects[name]) for name in ARCHIVES)
    roof_max = max((bpy.data.objects[ROOF].matrix_world @ v.co).z for v in bpy.data.objects[ROOF].data.vertices)
    high = max((o.matrix_world @ v.co).z for o in new for v in o.data.vertices)
    assert roof_max == 17.25 and high <= roof_max
    assert totals < 3400, {o.name:triangles(o) for o in new}
    assert all(
        node.type != 'TEX_IMAGE'
        for obj in new for material in obj.data.materials
        for node in (material.node_tree.nodes if material.use_nodes else ())
    )
    lower = min(frame.local(floor.matrix_world @ v.co).y for v in floor.data.vertices)
    assert abs(lower + PAVING_APPROACH) < .0001
    return {
        "osmFootprint": OSM, "frontageWidthM": round(frame.width,4),
        "streetElevationUpperBays": 15, "lowerGlazedBaysAndEntry": 5,
        "meshAperturesVerified": len(recess),
        "glazingRecessDepthRangeM": [min(recess),max(recess)],
        "forecourtPassageWidthM": round(frame.gate[1]-frame.gate[0],3),
        "forecourtPavingLevelRangeM": [min(court_levels),max(court_levels)],
        "edgeLocalDepthM": round(-lower,3),
        "pavingDoesNotOverlayActiveStreetAsphalt": True,
        "retainedRoofAndSixOtherWalls": list(RETAINED),
        "originalHeightRangeM": [0.,roof_max],
        "replacementElevationHeightRangeM": [0.,round(high,5)],
        "compositeHeightRangeM": [0.,roof_max],
        "newImageTextures": 0, "trianglesAdded": totals,
        "trianglesArchived": removed, "netAdditionalTriangles": totals-removed,
    }


def camera_record(frame):
    position = frame.world(frame.width*.63,-32.8,11.74)
    target = frame.world(frame.width*.50,-1.50,7.77)
    def web(v):
        return [round(v.x,5),round(v.z,5),round(-v.y,5)]
    return {
        "title":"The Webster from Lincoln's Inn Fields",
        "blenderPosition":[round(x,5) for x in position],
        "blenderTarget":[round(x,5) for x in target],
        "position":web(position),"target":web(target),"verticalFovDegrees":40,
    }


def build():
    assert sha(BASE) == BASE_SHA and sha(SITE) == SITE_SHA and not COMPONENT.exists()
    record = read(SOURCES)
    frame = Frontage()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    scene = campus()
    ground = scene_ground(frame)
    protected = protected_fingerprints(scene)
    originals = {}
    for index,name in enumerate(ARCHIVES):
        obj = bpy.data.objects[name]
        assert obj.name in scene.objects and obj.visible_get() and not obj.hide_render
        assert [c.name for c in obj.users_collection] == [COLLECTION]
        assert len(obj.data.vertices) == 4
        footprint = [frame.local(obj.matrix_world @ v.co) for v in obj.data.vertices]
        segment = (frame.joint.x,frame.width) if index==0 else (0,frame.joint.x)
        assert abs(min(v.x for v in footprint)-segment[0])<.0001
        assert abs(max(v.x for v in footprint)-segment[1])<.0001
        assert max(v.z for v in footprint) == 17.0
        originals[name] = {
            "fingerprint":object_fingerprint(obj),"collection":COLLECTION,
            "localBounds":[[round(min(v[k] for v in footprint),5),round(max(v[k] for v in footprint),5)] for k in range(3)],
            "originalMaterialBindings":[m.name for m in obj.data.materials],
            "retention":"original mesh, UVs, and collection membership are retained in archive"
        }
    palette = finishes()
    objects = [*exterior(frame,palette),terrace_paving(frame,palette),
               *railing(frame,palette),*court_objects(frame,palette)]
    fit = verify_fit()
    assert protected_fingerprints(scene)==protected
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    write(OUT/"audit.json",{
        "version":314,"building":"CONTEXT","destinationCollection":COLLECTION,
        "baselineSha256":BASE_SHA,"componentPath":str(COMPONENT.relative_to(ROOT)),
        "componentSha256":sha(COMPONENT),"scope":record["scope"],"limitations":record["limitations"],
        "sources":record["references"],"sourceHashes":{str(SOURCES.relative_to(ROOT)):sha(SOURCES),str(SITE.relative_to(ROOT)):SITE_SHA},
        "camera":camera_record(frame),"fit":fit,"archivedObjects":list(ARCHIVES),"changedObjects":[],
        "archivedSourceRelations":originals,"protectedGeometry":protected,"baselinePavingSupport":ground,
        "addedObjects":[o.name for o in objects],
        "addedFingerprints":{o.name:object_fingerprint(o) for o in objects},
        "replacementMaterialBindings":{o.name:[m.name for m in o.data.materials] for o in objects},
        "newMaterialGraphs":{palette[role].name:material_fingerprint(palette[role]) for role in COLOR},
    })
    print("WEBSTER_314_COMPONENT_READY",fit,flush=True)


def render_comparison(objects, angles):
    old = campus()
    scene = bpy.data.scenes.new("The Webster park frontage comparison")
    frame = Frontage()
    for obj in old.objects:
        if obj.type != 'MESH' or (obj.hide_render and obj.name not in ARCHIVES):
            continue
        points = [frame.local(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box]
        if min(v.x for v in points)<48 and max(v.x for v in points)>-24 and min(v.y for v in points)<15 and max(v.y for v in points)>-59:
            scene.collection.objects.link(obj)
    data = bpy.data.cameras.new("Lincoln's Inn Fields frontage camera")
    camera = bpy.data.objects.new(data.name,data)
    scene.collection.objects.link(camera)
    camera.location = angles["blenderPosition"]
    camera.rotation_euler = (Vector(angles["blenderTarget"])-camera.location).to_track_quat("-Z","Y").to_euler()
    data.sensor_fit = "VERTICAL"
    data.angle_y = math.radians(angles["verticalFovDegrees"])
    scene.camera = camera
    scene.world = bpy.data.worlds.new("Soft clearing over Lincoln's Inn Fields")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.81,.858,.93,1)
    sky.inputs["Strength"].default_value = .78
    data = bpy.data.lights.new("Late morning sun over Lincoln's Inn Fields","SUN")
    data.energy,data.angle = 1.68,.22
    lamp = bpy.data.objects.new(data.name,data)
    lamp.rotation_euler = Vector((-.63,.16,-.90)).to_track_quat("-Z","Y").to_euler()
    scene.collection.objects.link(lamp)
    bpy.context.window.scene = scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples,scene.cycles.use_denoising = 8,True
    scene.render.resolution_x,scene.render.resolution_y = 1056,810
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    views = {}
    for label in ("before","after"):
        for obj in objects:
            obj.hide_render = (label=="before")
        for name in ARCHIVES:
            bpy.data.objects[name].hide_render = (label=="after")
        path = OUT / f"{label}-webster-frontage.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values()))==2
    return views


def review():
    audit = read(OUT/"audit.json")
    assert sha(BASE)==BASE_SHA==audit["baselineSha256"]
    assert sha(COMPONENT)==audit["componentSha256"]
    assert all(sha(ROOT/path)==digest for path,digest in audit["sourceHashes"].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    scene = campus()
    assert scene_ground(Frontage()) == audit["baselinePavingSupport"]
    assert protected_fingerprints(scene)==audit["protectedGeometry"]
    with bpy.data.libraries.load(str(COMPONENT)) as (source,target):
        assert set(source.objects)==set(audit["addedObjects"])
        target.objects=audit["addedObjects"]
    objects = target.objects
    for obj in objects:
        for index,name in enumerate(audit["replacementMaterialBindings"][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit["addedFingerprints"][obj.name]
    assert all(material_fingerprint(bpy.data.materials[name])==digest for name,digest in audit["newMaterialGraphs"].items())
    for name,source in audit["archivedSourceRelations"].items():
        obj = bpy.data.objects[name]
        assert object_fingerprint(obj)==source["fingerprint"]
        obj.hide_render = True
        set_layer_hidden(obj,True)
    assert all(bpy.data.objects[name].hide_get() for name in ARCHIVES)
    fit = verify_fit()
    assert fit==audit["fit"]
    views = render_comparison(objects,audit["camera"])
    write(OUT/"fresh-process-verification.json",{
        "status":"passed-webster-frontage-reopen","freshBlenderProcess":True,
        "baselineSha256":BASE_SHA,"componentSha256":audit["componentSha256"],
        "fit":fit,"views":views,"camera":audit["camera"],
    })
    print("WEBSTER_314_REOPENED",flush=True)


if __name__ == "__main__":
    review() if COMPONENT.exists() else build()
