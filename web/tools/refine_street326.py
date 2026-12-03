"""Restore the north-facing Bush House portico and its Aldwych footway."""

from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_lincoln_square324 import contains, signed_area
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v325-verified/LSE_campus_detailed_v325.blend'
BASE_SHA = 'e5020d0741abba04ae8570ad29ac2e7816f6fbb67865858268a2a4124c8cab71'
OUT = ROOT / 'result/blender/street326'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/street326/sources.json'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
SCENE = '00_CAMPUS_COMPLETE'
OSM = 'way/25904239'
PREFIX = 'BUSH326_'
WALL_BATCH = 'CONTEXT199_wall_lightgrey'
ROOF = f'Context_{OSM}_roof'
REPLACED_EDGES = (39, 0)
STREET = 'STREET227_Asphalt_clipped_beneath_retained_stone'
FOOTWAYS = ('SITE316_footway_outside_Grange_Court', 'SITE217_mapped_footway_edge',
            'SITE217_mapped_footway_body', STREET)
GRADE = .024
SPRING = 14.58
RADIUS = 7.37
WALL_TOP = 27.2
DOWN = Vector((0, 0, -1))


class Frontage:
    def __init__(self):
        record = next(building for building in read(SITE)['buildings'] if building['id'] == OSM)
        assert record['properties']['addr:housename'] == 'Bush House'
        self.ring = tuple(Vector((*point, 0)) for point in record['rings'][0])
        self.origin = self.ring[0]
        self.tangent = (self.ring[1] - self.origin).normalized()
        self.normal = Vector((-self.tangent.y, self.tangent.x, 0))
        self.left, self.right = (self.local(self.ring[i]).x for i in (39, 1))
        self.center = (self.left + self.right) / 2
        assert 26 < self.right - self.left < 28

    def world(self, x, y, z):
        return self.origin + self.tangent*x + self.normal*y + Vector((0,0,z))

    def local(self, point):
        offset = Vector(point) - self.origin
        return Vector((offset.dot(self.tangent), offset.dot(self.normal), offset.z))


class Batch:
    """Build stone, metal and ground as a small set of material batches."""

    def __init__(self, frame, name, finishes):
        self.frame, self.name, self.finishes = frame, PREFIX + name, finishes
        self.vertices, self.faces, self.roles = [], [], []

    def add(self, role, vertices, faces):
        offset = len(self.vertices)
        self.vertices.extend(self.frame.world(*point) for point in vertices)
        self.faces.extend(tuple(offset+i for i in face) for face in faces)
        self.roles.extend([role]*len(faces))

    def face(self, role, vertices):
        self.add(role, vertices, [tuple(range(len(vertices)))])

    def box(self, role, x0, x1, y0, y1, z0, z1):
        pts = [(x,y,z) for z in (z0,z1)
               for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
        self.add(role, pts, [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),
                             (2,3,7,6),(3,0,4,7)])

    def beam(self, role, p, q, width, depth):
        start,end = Vector(p),Vector(q)
        axis = (end-start).normalized()
        normal = Vector((0,1,0))
        side = axis.cross(normal).normalized()*width/2
        normal *= depth/2
        points = [point + u*side + v*normal for point in (start,end)
                  for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
        self.add(role, points, [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),
                                (2,3,7,6),(3,0,4,7)])

    def lathe(self, role, x, y, profile, segments=16, flute=0, scale_y=1):
        rings = []
        for height,radius in profile:
            ring = []
            for i in range(segments):
                angle = 2*math.pi*i/segments
                r = radius - (flute if i % 3 == 1 else 0)
                ring.append((x+r*math.cos(angle), y+r*math.sin(angle)*scale_y, height))
            rings.extend(ring)
        top = (len(profile)-1)*segments
        faces = [tuple(reversed(range(segments))), tuple(range(top,top+segments))]
        faces += [(a+i,a+(i+1)%segments,b+(i+1)%segments,b+i)
                  for a,b in zip(range(0,top,segments),range(segments,top+1,segments))
                  for i in range(segments)]
        self.add(role,rings,faces)

    def finish(self, owner):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        roles = list(dict.fromkeys(self.roles))
        for role in roles:
            mesh.materials.append(self.finishes[role])
        slots = {role:i for i,role in enumerate(roles)}
        uv = mesh.uv_layers.new(name='MetricTexture')
        for poly,role in zip(mesh.polygons,self.roles,strict=True):
            poly.material_index = slots[role]
            across = Vector((0,0,1)).cross(poly.normal)
            for loop in poly.loop_indices:
                point = mesh.vertices[mesh.loops[loop].vertex_index].co
                uv.data[loop].uv = ((point.dot(across.normalized()), point.z)
                                   if across.length > .25 else point.xy)
        obj = bpy.data.objects.new(self.name,mesh)
        obj['osmReference'] = OSM
        owner.objects.link(obj)
        return obj


def finishes():
    specifications = {
        'stone':((.58,.554,.499),.83),
        'course':((.54,.516,.462),.87),
        'trim':((.65,.619,.550),.80),
        'reveal':((.45,.412,.350),.90),
        'coffer':((.49,.462,.393),.83),
        'grain':((.45,.421,.372),.9),
        'slate':((.22,.228,.231),.87),
        'iron':((.036,.043,.044),.55),
        'glass':((.124,.183,.193),.35),
        'door':((.129,.105,.075),.58),
        'paving':((.425,.418,.397),.92),
    }
    result = {}
    for role,(colour,roughness) in specifications.items():
        material = bpy.data.materials.new(PREFIX + role)
        material.use_nodes = True
        material.diffuse_color = (*colour, 1)
        shader = material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = (*colour,1)
        shader.inputs['Roughness'].default_value = roughness
        if role == 'glass':
            shader.inputs['Metallic'].default_value = .23
            shader.inputs['Transmission Weight'].default_value = .38
            material.diffuse_color = (*colour,.68)
            material['webOpacity'] = .68
        result[role] = material
    return result


def screen_faces(obj, indices=None, shading=False):
    mesh = obj.data
    uv = mesh.uv_layers.active
    coords = [tuple(round(value,5) for value in obj.matrix_world@v.co)
              for v in mesh.vertices]
    polygons = mesh.polygons if indices is None else [mesh.polygons[i] for i in indices]
    for face in polygons:
        points = tuple(coords[i] for i in face.vertices)
        if shading:
            loops = tuple(tuple(round(value,6) for value in uv.data[i].uv)
                          for i in face.loop_indices) if uv else ()
            yield (points,face.material_index,face.use_smooth,loops)
        else:
            yield tuple(sorted(points))


def retained_context(owner):
    source = bpy.data.objects[WALL_BATCH]
    wanted = Counter(
        face for index in REPLACED_EDGES
        for face in screen_faces(bpy.data.objects[f'Context_{OSM}_wall_0_{index}'])
    )
    selected = [i for i,face in enumerate(screen_faces(source)) if face in wanted]
    assert Counter(screen_faces(source,selected)) == wanted
    removed = set(selected)
    kept = Counter(face for i,face in enumerate(screen_faces(source,shading=True)) if i not in removed)
    mesh = source.data.copy()
    mesh.name = PREFIX + 'retained_outer_context_mesh'
    editor = bmesh.new()
    editor.from_mesh(mesh)
    editor.faces.ensure_lookup_table()
    bmesh.ops.delete(editor, geom=[editor.faces[i] for i in selected], context='FACES')
    editor.to_mesh(mesh)
    editor.free()
    mesh.update()
    replacement = bpy.data.objects.new(PREFIX + 'retained_outer_context',mesh)
    replacement.matrix_world = source.matrix_world.copy()
    owner.objects.link(replacement)
    assert Counter(screen_faces(replacement,shading=True)) == kept
    return replacement, selected


def pier(stone, glazing, start, end):
    """Frame the photographed single window stack in each ashlar pier."""
    center = (start+end)/2
    left,right = center-.77,center+.77
    courses = [(1.78,3.72),(5.50,7.51),(9.24,11.30),(13.28,15.55),
               (17.25,19.46),(21.40,23.42)]
    z = -.045
    for i,(floor,ceiling) in enumerate(courses):
        stone.box('course' if i % 2 else 'stone',start,end,-.26,0,z,floor)
        stone.box('stone',start,left,-.26,0,floor,ceiling)
        stone.box('stone',right,end,-.26,0,floor,ceiling)
        stone.box('trim',left-.14,right+.14,-.062,.052,floor-.10,floor-.015)
        stone.box('trim',left-.10,right+.10,-.045,.044,ceiling,ceiling+.095)
        glazing.box('glass',left,right,-.269,-.255,floor+.02,ceiling-.02)
        for k in range(4):
            x = left + (right-left)*k/3
            glazing.box('iron',x-.023,x+.023,-.25,-.223,floor+.01,ceiling-.016)
        for k in range(5):
            h = floor + (ceiling-floor)*k/4
            glazing.box('iron',left,right,-.25,-.223,h-.019,h+.019)
        z = ceiling
    stone.box('stone',start,end,-.26,0,z,WALL_TOP)
    stone.box('course',start,end,-.19,.13,.05,.52)
    stone.box('trim',start,end,-.14,.22,.52,.68)


def arc_points(center, z, radius, count):
    return [(center+radius*math.cos(math.pi*i/count),z+radius*math.sin(math.pi*i/count))
            for i in range(count+1)]


def arch(stone, frame):
    c = frame.center
    divisions = 32
    inside = arc_points(c,SPRING,RADIUS,divisions)
    rim = arc_points(c,SPRING,RADIUS+.56,divisions)
    for i,((x0,z0),(x1,z1)) in enumerate(zip(rim,rim[1:])):
        stone.face('stone',[(x0,0,z0),(x1,0,z1),(x1,0,WALL_TOP),(x0,0,WALL_TOP)])
        a,b = inside[i:i+2]
        stone.face('reveal',[(a[0],-.24,a[1]),(b[0],-.24,b[1]),(b[0],.04,b[1]),(a[0],.04,a[1])])
    for low,high,depth,role in ((0,.22,.124,'trim'),(.22,.49,.071,'course'),(.49,.56,.109,'trim')):
        lower = arc_points(c,SPRING,RADIUS+low,divisions)
        upper = arc_points(c,SPRING,RADIUS+high,divisions)
        for i in range(divisions):
            points = (lower[i],lower[i+1],upper[i+1],upper[i])
            stone.face(role,[(x,depth,z) for x,z in points])
    # Narrow outer jambs connect the rounded surround to the square piers.
    for side in (-1,1):
        inner,outer = sorted((c+side*RADIUS,c+side*(RADIUS+.56)))
        stone.box('trim',inner,outer,-.27,.05,-.04,SPRING)
    stone.box('trim',c-.32,c+.32,-.1,.35,SPRING+RADIUS+.11,SPRING+RADIUS+.91)


def portico(stone, glazing, frame):
    center = frame.center
    # The semicircular rear enclosure and shell have depth behind the street wall.
    sections = 32
    theta = [math.pi*i/sections for i in range(sections+1)]
    roof_levels = 10
    def shell(angle,latitude):
        r = RADIUS*math.cos(latitude)
        return (center+r*math.cos(angle), -.28-.86*r*math.sin(angle),
                SPRING+RADIUS*math.sin(latitude))
    for j in range(roof_levels):
        bottom,top = (math.pi*i/(2*roof_levels) for i in (j,j+1))
        for a,b in zip(theta,theta[1:]):
            polygon = [shell(a,bottom),shell(b,bottom),shell(b,top),shell(a,top)]
            if j == roof_levels-1:
                polygon.pop()
            stone.face('coffer',polygon)
    # Shallow octagonal reliefs evoke the photographed rosette coffers.
    for row,latitude in enumerate((.17,.39,.62,.85,1.08,1.28)):
        for bay in range(5):
            angle = math.pi*(bay+.62+(row % 2)*.22)/5.35
            rings = []
            for size in (1,.72):
                points = []
                for i in range(8):
                    phase = math.pi*i/4
                    tilt = latitude + .048*size*math.cos(phase)
                    turn = angle + .050*size*math.sin(phase)/max(.49,math.cos(latitude))
                    x,y,z = shell(turn,tilt)
                    points.append((center+.991*(x-center),-.28+.991*(y+.28),
                                   SPRING+.991*(z-SPRING)))
                rings.append(points)
            for i in range(8):
                j = (i+1)%8
                stone.face('reveal',[rings[0][i],rings[0][j],rings[1][j],rings[1][i]])

    belts = [(.46,3.28,'stone'), (3.28,6.05,'glass'), (6.05,6.51,'iron'),
             (6.51,9.12,'glass'), (9.12,9.52,'iron'), (9.52,12.11,'glass'),
             (12.11,SPRING,'reveal')]
    profile = [shell(a,0) for a in theta]
    for i,(a,b) in enumerate(zip(profile,profile[1:])):
        for z0,z1,role in belts:
            target = glazing if role in ('glass','iron') else stone
            if sections//2-4 <= i < sections//2+4 and role == 'stone':
                target, role = glazing,'door'
            target.face(role,[(a[0],a[1],z0),(b[0],b[1],z0),(b[0],b[1],z1),(a[0],a[1],z1)])
            if role in ('glass','door'):
                glazing.box('iron',a[0]-.025,a[0]+.025,a[1]-.025,a[1]+.055,z0,z1)
    for x in (center-3.75,center+3.75):
        stone.box('trim',x-1.18,x+1.18,-1.21,1.15,.40,.67)
        stone.lathe('trim',x,-.03,[(.67,1.035),(.82,1.06),(.94,1.0),(1.18,.922)])
        stone.lathe('stone',x,-.03,[(1.18,.91),(3.1,.89),(7.4,.84),(11.70,.755),
                                   (12.31,.732),(12.49,.766)],segments=72,flute=.041)
        stone.lathe('trim',x,-.03,[(12.42,.74),(12.69,.83),(13.30,1.04),(13.50,1.11)])
        stone.box('trim',x-1.10,x+1.10,-1.18,1.12,13.48,13.74)
        for j in range(12):
            a=math.pi*j/6
            stone.lathe('course',x+.84*math.cos(a),-.03+.84*math.sin(a),
                        [(12.75,.13),(12.94,.19),(13.16,.16),(13.33,.071)],segments=6)
    stone.box('trim',center-RADIUS-.10,center+RADIUS+.10,-1.7,1.15,13.74,14.61)
    stone.box('course',center-RADIUS-.22,center+RADIUS+.22,-.56,1.26,14.61,14.76)
    # Two simplified pale figures and the centre plinth remain readable from the street.
    stone.box('course',center-1.12,center+1.12,-.80,.34,14.76,15.99)
    for side in (-1,1):
        x = center+side*2.00
        stone.box('trim',x-.76,x+.76,-.78,.43,14.76,15.04)
        stone.lathe('trim',x,-.14,[(15.04,.47),(15.52,.43),(16.48,.35),(17.02,.40),
                                 (17.57,.56),(17.98,.46),(18.09,.23)],segments=9,scale_y=.55)
        stone.lathe('trim',x+side*.075,-.12,[(18.04,.14),(18.25,.24),(18.55,.25),
                                             (18.74,.11)],segments=9,scale_y=.78)
        stone.beam('trim',(x-side*.37,-.11,17.70),(x-side*1.01,-.02,18.34),.30,.26)
        stone.beam('trim',(x+side*.43,-.11,17.67),(x+side*.55,-.12,16.64),.30,.26)
    # Three treads connect the street-level pavement to the entry sill.
    for i in range(3):
        stone.box('course',center-RADIUS-.17,center+RADIUS+.17,-4.89,.95-.30*i,
                  GRADE+i*.146,GRADE+(i+1)*.146)
    for x0,x1 in ((center-RADIUS,center-4.98),(center+4.98,center+RADIUS)):
        for i in range(13):
            x = x0+(x1-x0)*i/12
            glazing.box('iron',x-.023,x+.023,.15,.192,.47,2.08)
        for z in (.63,1.76,2.06):
            glazing.box('iron',x0,x1,.146,.20,z-.028,z+.028)


def cornice(stone, frame):
    left,right,center = frame.left,frame.right,frame.center
    # The shadow lines along the entablature and raking roof are geometric.
    for z0,z1,y in ((25.27,25.43,.13),(25.48,25.64,.25),(26.16,26.34,.18),
                    (26.40,26.63,.40),(26.68,26.86,.49),(26.87,27.03,.54)):
        stone.box('trim',left-.17,right+.17,-.30,y,z0,z1)
    for i in range(47):
        x = left+(right-left)*(i+.5)/47
        stone.box('trim',x-.105,x+.105,-.08,.30,25.82,26.13)
    base,peak = 27.03,30.48
    for depth,y,top_offset,extent in ((1.35,.26,0,0),(3.72,-2.72,.89,.5)):
        x0,x1 = left+extent,right-extent
        vertices = [(x0,y,base),(center,y,peak+top_offset),(x1,y,base),
                    (x0,y-depth,base),(center,y-depth,peak+top_offset),(x1,y-depth,base)]
        stone.add('stone',vertices,[(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2)])
        for a,b in ((x0,center),(center,x1)):
            p = (a,y+.075,peak+top_offset if a == center else base)
            q = (b,y+.075,peak+top_offset if b == center else base)
            stone.beam('trim',p,q,.23,.21)
            stone.beam('trim',(p[0],p[1]+.038,p[2]+.17),(q[0],q[1]+.038,q[2]+.17),.078,.22)
    stone.box('slate',left+.26,right-.26,-8.60,-4.10,27.45,27.58)
    for x in (left+.2,right-.2):
        stone.box('trim',x-.18,x+.18,-8.70,-1.17,27.41,27.97)


def flank_screens(stone, glazing, frame):
    # Colonnade screens stand out from the two retained flanking volumes.
    for edge0,edge1,plane in ((-21.31,frame.left-.11,-3.54),(frame.right+.12,21.10,-2.44)):
        depth = plane+1.48
        stone.box('course',edge0,edge1,depth-1.4,depth+.45,GRADE,.37)
        for i in range(4):
            x = edge0 + (edge1-edge0)*i/3
            stone.box('trim',x-.27,x+.27,depth-.32,depth+.28,.37,.56)
            stone.lathe('trim',x,depth,[(.56,.201),(.67,.235),(.83,.204),
                                       (4.64,.186),(4.93,.232),(5.04,.242)],segments=12)
            stone.box('trim',x-.277,x+.277,depth-.30,depth+.27,5.03,5.19)
        stone.box('stone',edge0-.30,edge1+.30,plane,depth+.43,5.18,5.91)
        stone.box('trim',edge0-.39,edge1+.40,plane,depth+.57,5.90,6.08)
        for i in range(18):
            x = edge0 + (edge1-edge0)*i/17
            stone.lathe('trim',x,depth+.23,[(6.08,.079),(6.24,.093),(6.40,.057),
                                           (6.69,.074)],segments=6)
        stone.box('trim',edge0-.20,edge1+.18,depth+.08,depth+.37,6.68,6.80)
        for i in range(29):
            x = edge0 + (edge1-edge0)*i/28
            glazing.box('iron',x-.016,x+.016,depth-.51,depth-.47,.40,2.96)
        glazing.box('iron',edge0,edge1,depth-.54,depth-.45,2.94,3.03)


def pavement_triangles(frame, name):
    obj = bpy.data.objects[name]
    vertices = [frame.local(obj.matrix_world@v.co) for v in obj.data.vertices]
    obj.data.calc_loop_triangles()
    for face in obj.data.loop_triangles:
        p = [vertices[i] for i in face.vertices]
        if (min(v.x for v in p) > frame.right or max(v.x for v in p) < frame.left
                or min(v.y for v in p) > 10 or max(v.y for v in p) < 0
                or min(v.z for v in p) < GRADE-.006 or max(v.z for v in p) > GRADE+.014):
            continue
        points = [v.xy for v in p]
        area = signed_area(points)
        if abs(area) > 1e-7:
            yield points if area > 0 else points[::-1]


def curb_edge(frame, carriageway):
    start,end = frame.left+.018,frame.right-.018
    stations = {start,end} | {p.x for triangle in carriageway for p in triangle if start < p.x < end}
    boundary = []
    for station in sorted(stations):
        intervals = []
        for triangle in carriageway:
            crossings = []
            for a,b in zip(triangle,triangle[1:]+triangle[:1]):
                if min(a.x,b.x)-1e-5 <= station <= max(a.x,b.x)+1e-5:
                    if abs(a.x-b.x) < 1e-6:
                        crossings.extend((a.y,b.y))
                    else:
                        crossings.append(a.y+(b.y-a.y)*(station-a.x)/(b.x-a.x))
            if len(crossings) >= 2:
                intervals.append((min(crossings),max(crossings)))
        connected = []
        for near,far in sorted(intervals):
            if connected and near < connected[-1][1]+.0005:
                connected[-1][1] = max(far,connected[-1][1])
            else:
                connected.append([near,far])
        # Isolated asphalt fragments can sit on the pavement side of the curb.
        edge = [near for near,far in connected if 4.0 < near < 9.0 <= far]
        assert len(edge) == 1,(station,connected)
        boundary.append(Vector((station,edge[0])))
    return boundary


def footway(frame, paving):
    available = [tri for name in FOOTWAYS for tri in pavement_triangles(frame,name)]
    carriageway = list(pavement_triangles(frame,STREET))
    street_edge = curb_edge(frame,carriageway)
    outline = [Vector((street_edge[0].x,.005)),Vector((street_edge[-1].x,.005)),
               *reversed(street_edge)]
    vertices,polygons = [],[]
    for polygon in [outline,*available]:
        polygons.append(tuple(range(len(vertices),len(vertices)+len(polygon))))
        vertices.extend(polygon)
    coords,_,triangles,*_ = delaunay_2d_cdt(vertices,[],polygons,0,.00003)
    area = 0
    for face in triangles:
        points = [coords[i] for i in face]
        mid = sum(points,Vector((0,0)))/len(points)
        size = signed_area(points)
        if abs(size) > .000001 and contains(mid,outline) and not any(contains(mid,p) for p in available):
            if size < 0:
                points.reverse()
            area += abs(size)
            paving.face('paving',[(x,y,GRADE) for x,y in points])
    # A handful of coping/granite kerbstones mark the edge without covering the carriageway.
    for a,b in zip(street_edge,street_edge[1:]):
        if (b-a).length < .002:
            continue
        paving.face('grain',[(a.x,a.y-.126,GRADE+.003),(b.x,b.y-.126,GRADE+.003),
                              (b.x,b.y,GRADE+.003),(a.x,a.y,GRADE+.003)])
    return area


def campus():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene,bpy.context.evaluated_depsgraph_get()


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return campus()


def activate(objects, restored):
    old = bpy.data.objects[WALL_BATCH]
    old.hide_render = restored
    set_layer_hidden(old,restored)
    for obj in objects:
        obj.hide_render = not restored
        set_layer_hidden(obj,not restored)
    campus()


def check_retained_context():
    source = bpy.data.objects[WALL_BATCH]
    replacement = bpy.data.objects[PREFIX+'retained_outer_context']
    wanted = Counter(face for index in REPLACED_EDGES
                     for face in screen_faces(bpy.data.objects[f'Context_{OSM}_wall_0_{index}']))
    expected = Counter(record for outline,record in zip(screen_faces(source),
                          screen_faces(source,shading=True),strict=True) if outline not in wanted)
    assert Counter(screen_faces(replacement,shading=True)) == expected
    return sum(expected.values()),sum(wanted.values())


def pavement_profile(frame):
    border = curb_edge(frame,list(pavement_triangles(frame,STREET)))
    for i in range(15):
        x = frame.left+.30 + (frame.right-frame.left-.60)*i/14
        a,b = next((a,b) for a,b in zip(border,border[1:]) if a.x <= x <= b.x)
        y = a.y+(b.y-a.y)*(x-a.x)/(b.x-a.x)
        yield x,y


def verify_fit():
    frame = Frontage()
    scene,graph = campus()
    preserved,replaced = check_retained_context()
    assert bpy.data.objects[WALL_BATCH].hide_render
    def hit(point,direction,distance):
        okay,position,_,_,obj,_ = scene.ray_cast(graph,point,direction,distance=distance)
        return (obj.name,frame.local(position)) if okay else (None,None)
    line = -frame.normal
    open_door, back = hit(frame.world(frame.center,9,2),line,20)
    assert open_door == PREFIX + 'window_metal', (open_door,back)
    assert back.y < -4.4, back
    dome_count = 0
    for latitude in (.72,.84,.98,1.11,1.24):
        radius = RADIUS*math.cos(latitude)
        h = SPRING+RADIUS*math.sin(latitude)
        for offset in (-.50,0,.50):
            name,position = hit(frame.world(frame.center+offset*radius,.8,h),line,10)
            expected = -.28-.86*radius*math.sqrt(1-offset*offset)
            assert name == PREFIX+'portland_ashlar' and abs(position.y-expected) < .15,(name,position,expected)
            dome_count+=1
    for side in (-1,1):
        name,position = hit(frame.world(frame.center+side*3.75,9,7),line,14)
        assert name == PREFIX + 'portland_ashlar' and 0 < position.y < 1.3,(name,position)
        x = (frame.center+side*(RADIUS+.56)+(frame.right if side > 0 else frame.left))/2
        for height in (2.82,6.56,10.30,14.4,18.35,22.4):
            name,position = hit(frame.world(x,8,height),line,12)
            assert name == PREFIX+'window_metal' and -.28 < position.y < -.19,(name,position)
    count = 0
    for x,y in pavement_profile(frame):
        for fraction in (.061,.20,.38,.57,.75,.94):
            name,position = hit(frame.world(x,y*fraction,.62),DOWN,.76)
            assert name != 'SITE216_Expanded_flat_map_datum' and name is not None,(x,y,fraction,name)
            assert position.z >= GRADE-.006, (name,position)
            count+=1
        name,position = hit(frame.world(x,y+.38,1),DOWN,1.1)
        assert name == STREET,(x,y,name,position)
    paving = bpy.data.objects[PREFIX+'aldwych_paving']
    area = sum(poly.area for poly in paving.data.polygons if paving.data.materials[poly.material_index].name
               == PREFIX+'paving')
    context = bpy.data.collections[COLLECTION]
    models = [obj for obj in context.objects if obj.name.startswith(PREFIX)]
    count_triangles = 0
    for obj in models:
        obj.data.calc_loop_triangles()
        count_triangles += len(obj.data.loop_triangles)
        for material in obj.data.materials:
            if material.use_nodes:
                assert not any(node.type == 'TEX_IMAGE' and node.image for node in material.node_tree.nodes)
    replacement = bpy.data.objects[PREFIX+'retained_outer_context']
    retained_triangles = len(replacement.data.loop_triangles)
    new_triangles = count_triangles - retained_triangles
    assert 1100 < new_triangles < 14500,new_triangles
    return {
        'registeredOsmFacadeWidthMetres':round(frame.right-frame.left,4),
        'facadePolygonsRetired':replaced,
        'unrelatedBatchFacesExactlyRetained':preserved,
        'porticoOpeningRecessMetres':round(-back.y,4),
        'cofferedSemidomeProbes':dome_count,
        'pierGlazingRevealsVerified':12,
        'columnSupportRays':2,
        'footwayJoinedSurfaceProbes':count,
        'roadSurfaceProbes':15,
        'newFootwayAreaSquareMetres':round(area,4),
        'newTriangles':new_triangles,
        'retainedContextTriangles':retained_triangles,
        'newImageTextures':0,
    }


def camera_spec(frame):
    eye = frame.world(frame.center-14.5,43,10.2)
    target = frame.world(frame.center,-.25,13.4)
    web = lambda point: [round(point.x,5),round(point.z,5),round(-point.y,5)]
    return eye,target,{'position':web(eye),'target':web(target),'fov':46}


def build():
    open_base()
    owner = bpy.data.collections[COLLECTION]
    frame = Frontage()
    source_mesh, excluded = retained_context(owner)
    materials = finishes()
    stone = Batch(frame,'portland_ashlar',materials)
    glazing = Batch(frame,'window_metal',materials)
    paving = Batch(frame,'aldwych_paving',materials)
    pier(stone,glazing,frame.left,frame.center-RADIUS-.56)
    pier(stone,glazing,frame.center+RADIUS+.56,frame.right)
    arch(stone,frame)
    portico(stone,glazing,frame)
    cornice(stone,frame)
    flank_screens(stone,glazing,frame)
    area = footway(frame,paving)
    objects = [source_mesh,stone.finish(owner),glazing.finish(owner),paving.finish(owner)]
    activate(objects,True)
    fit = verify_fit()
    assert abs(fit['newFootwayAreaSquareMetres']-area) < .001
    assert fit['facadePolygonsRetired'] == len(excluded)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    references = read(REFERENCES)
    sources = {row['path']:sha(ROOT/row['path']) for row in references if row.get('path')}
    sources[str(REFERENCES.relative_to(ROOT))] = sha(REFERENCES)
    _,_,view = camera_spec(frame)
    write(OUT/'audit.json',{
        'version':326,'building':'CONTEXT','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':str(COMPONENT.relative_to(ROOT)),
        'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in objects],
        'archivedObjects':[WALL_BATCH],'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:[m.name for m in obj.data.materials] for obj in objects},
        'newMaterialGraphs':{m.name:material_fingerprint(m) for m in materials.values()},
        'sourceHashes':sources,'sources':references,'fit':fit,
        'scope':'Bush House north portico, its two colonnade screens, and the adjacent Aldwych footway connection.',
        'limitations':[
            'The mapped front width is registration. Height, niche depth, sculpture silhouettes and stone finishes are estimated from images.',
            'The adjoining wing volumes, north carriageway levels and other exterior elevations retain the source treatment.',
            'Old Clement’s Inn levels in the 2014 archaeological survey predate the redevelopment and cannot establish the two post-construction landings.',
        ],
        'gallerySuggestions':[{'code':'CAMPUS','name':'bush-house-aldwych-frontage',
                               'label':'Bush House中央门廊与Aldwych人行道','view':view}],
    })
    print('BUSH_HOUSE326_BUILT',fit,flush=True)


def render_views(objects, frame):
    source,_ = campus()
    review = bpy.data.scenes.new('Bush House north frontage review')
    bounds = (-115,43,-250,-95)
    for obj in source.objects:
        if obj.type != 'MESH' or (obj.hide_render and obj.name != WALL_BATCH):
            continue
        points = [obj.matrix_world@Vector(corner) for corner in obj.bound_box]
        if (max(p.x for p in points) < bounds[0] or min(p.x for p in points) > bounds[1]
                or max(p.y for p in points) < bounds[2] or min(p.y for p in points) > bounds[3]):
            continue
        review.collection.objects.link(obj)
    for obj in objects:
        if obj.name not in review.objects:
            review.collection.objects.link(obj)
    eye,target,_ = camera_spec(frame)
    camera_data = bpy.data.cameras.new('Aldwych review camera')
    camera_data.lens = 30
    camera = bpy.data.objects.new('Aldwych review camera',camera_data)
    review.collection.objects.link(camera)
    camera.location = eye
    camera.rotation_euler = (target-eye).to_track_quat('-Z','Y').to_euler()
    review.camera = camera
    world = bpy.data.worlds.new('Aldwych review daylight')
    world.use_nodes = True
    world.node_tree.nodes.get('Background').inputs['Color'].default_value = (.64,.71,.83,1)
    world.node_tree.nodes.get('Background').inputs['Strength'].default_value = .67
    review.world = world
    light = bpy.data.lights.new('Aldwych review sun','SUN')
    light.energy,light.angle = 2.10,.105
    sun = bpy.data.objects.new('Aldwych review sun',light)
    review.collection.objects.link(sun)
    sun.rotation_euler = Vector((.35,-.59,-1)).to_track_quat('-Z','Y').to_euler()
    review.render.engine = 'CYCLES'
    review.cycles.samples,review.cycles.use_denoising = 8,True
    review.render.resolution_x,review.render.resolution_y,review.render.resolution_percentage = 1160,790,100
    review.render.image_settings.file_format = 'PNG'
    found = {}
    for active,name in ((False,'before-aldwych.png'),(True,'after-aldwych.png')):
        activate(objects,active)
        bpy.context.window.scene = review
        path = OUT/name
        review.render.filepath = str(path)
        bpy.ops.render.render(write_still=True,scene=review.name)
        found[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(found.values())) == 2
    return found


def review():
    scene,_ = open_base()
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT) == audit['componentSha256']
    assert all(sha(ROOT/name) == value for name,value in audit['sourceHashes'].items())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (source,target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = list(source.objects)
    owner = bpy.data.collections[COLLECTION]
    for obj in target.objects:
        owner.objects.link(obj)
        for i,material in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i] = bpy.data.materials[material]
        bpy.context.view_layer.update()
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name],obj.name
    activate(target.objects,True)
    fit = verify_fit()
    assert fit == audit['fit']
    views = render_views(target.objects,Frontage())
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-bush-house-north-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':fit,'views':views,
    })
    print('BUSH_HOUSE326_REOPENED',fit,flush=True)


if __name__ == '__main__':
    build()

