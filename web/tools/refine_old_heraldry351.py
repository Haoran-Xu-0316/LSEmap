"""Model the Old Building's stone coat of arms on its registered arch."""

from math import exp, hypot, pi, sin
from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import geometry_policy_name, integrate, object_fingerprint, update_scene
from refine_cbg_roof_garden323 import surface
from refine_old_arch_reveal341 import ArchRegistration
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v350-verified/LSE_campus_detailed_v350.blend'
BASE_SHA = 'f0f0f67b0974e2df21501fb3c3be5c233219556ef17ade7fd975f6db03e1aca1'
BASE_PROOF = BASE.parent / 'stage350'
NATIVE = BASE.parent.with_name('v351-verified')
OUTPUT = NATIVE / 'stage351'
DESTINATION = NATIVE / 'LSE_campus_detailed_v351.blend'
COMPONENT = OUTPUT / 'old-heraldry/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT / 'data/collections/old-heraldry351/sources.json'
COLLECTION, PREFIX = 'OLD_EXTERIOR', 'OLD351_'
ARCH = 'OLD341_Houghton_moulded_stone_reveal'
MOTTO = 'OLD185_scroll_motto'
REVEAL = PREFIX + 'retained_arch_reveal'
CREST_ARCHIVE = (
    ARCH, MOTTO, 'OLD_V112_entry_D5_arch69_recess', 'OLD_V112_entry_D5_arms74_field',
    'OLD_V112_entry_D5_arms74_incision', 'OLD313_finish_OLD_V112_entry_D5_arms74_stone',
)
WINDOW_SOURCES = {
    'OLD_V112_entry_Window_sash_frames': 'sash_frames',
    'OLD_V112_entry_D5_V16_glazing_seal': 'glazing_seals',
    'OLD_V112_entry_D5_V17_sill_shadow_rebate': 'sill_rebates',
    'OLD283_Houghton_two_outer_ground_five_row_casements': 'blue_casements',
    'OLD313_finish_OLD_NEXT_ACCESS_opening_Ashlar_course_shadow_lines': 'ashlar_joints',
    **{f'OLD313_finish_OLD_NEXT_ACCESS_opening_V52_Houghton_ashlar_{i}': f'ashlar_{i}' for i in range(7)},
    'OLD313_finish_OLD_V112_entry_D5_V16_reveal_bead': 'reveal_beads',
    'OLD313_finish_OLD_V112_entry_D5_V16_sill_end_return': 'sill_ends',
    'OLD313_finish_OLD_V112_entry_D5_V16_stone_sill_drip': 'sill_drips',
    'OLD313_finish_OLD_V112_entry_D5_V17_lintel_inner_soffit': 'lintel_soffits',
    'OLD313_finish_OLD_V112_entry_D5_V17_sill_bearing': 'sill_bearings',
    'OLD313_finish_OLD_V112_entry_D5_V17_stepped_jamb_0': 'outer_jambs',
    'OLD313_finish_OLD_V112_entry_D5_V17_stepped_jamb_1': 'inner_jambs',
    'OLD313_finish_OLD_V112_entry_Window_stone_lintels': 'stone_lintels',
    'OLD313_finish_OLD_V112_entry_Window_stone_reveals': 'stone_reveals',
    'OLD313_finish_OLD_V112_entry_Window_stone_sills': 'stone_sills',
    'OLD319_Houghton_glazing': 'recessed_glass',
    'OLD319_Houghton_window_recess': 'window_recesses',
}
WINDOW_REPLACEMENTS = {source: PREFIX + 'Houghton_' + role for source, role in WINDOW_SOURCES.items()}
ARCHIVE = CREST_ARCHIVE + tuple(WINDOW_SOURCES)
WINDOW_PROFILE = ((9.604,9.604),(10.165,11.125),(10.400,11.360),
                  (13.400,13.840),(13.565,14.005),(14.396,14.396))
SCOPE = ('Fit the photographed stone coat of arms into the Houghton Street arch and '
         'restore the masonry clearance below the five aligned windows.')
BACKING = ((88,19),(167,20),(238,16),(315,19),(402,18),(384,281),(303,277),
           (244,272),(173,276),(111,284))
SHIELD = ((132,18),(153,24),(173,23),(196,18),(220,12),(246,9),(274,12),(301,18),
          (321,24),(344,23),(365,17),(356,44),(352,76),(350,111),(347,143),(341,170),
          (331,192),(313,210),(291,226),(267,233),(247,235),(223,231),(198,221),
          (178,207),(162,187),(150,162),(143,132),(140,101),(138,65),(135,39))
BEAVER = ((157,132),(160,127),(168,124),(170,118),(177,118),(184,123),(191,120),(197,124),
          (206,128),(219,127),(235,127),(252,130),(267,135),(279,142),(290,149),(297,155),
          (307,158),(323,158),(338,162),(344,167),(342,175),(333,179),(322,179),(309,176),
          (298,172),(289,165),(288,173),(296,183),(296,190),(288,196),(276,198),(272,203),
          (263,201),(258,198),(247,199),(240,196),(245,190),(257,190),(263,185),(258,178),
          (250,173),(240,170),(228,170),(219,175),(214,181),(207,179),(206,175),(203,187),
          (195,192),(191,190),(190,184),(185,190),(179,184),(180,175),(186,168),(189,157),
          (184,150),(176,148),(169,144),(163,141),(159,137))
PALETTE = {
    'limestone_backing':(.591,.574,.531),
    'limestone_border':(.633,.617,.568),
    'limestone_field':(.553,.536,.493),
    'limestone_etching':(.538,.522,.481),
    'limestone_relief':(.647,.625,.577),
    'limestone_recess':(.460,.444,.404),
    'limestone_scroll':(.613,.592,.546),
    'limestone_motto':(.454,.437,.399),
}


class CarvingFrame:
    def __init__(self):
        registration = ArchRegistration()
        self.origin,self.u,self.n = registration.origin,registration.right,registration.outward
        self.transform = np.column_stack((registration.matrix,np.array([0.,0.,0.,1.])))
        self.inverse = np.linalg.inv(self.transform)
        self.normal = self.world(0,1,0)-self.world(0,0,0)

    def world(self,x,depth,z):
        point = self.origin + self.u*x + self.n*depth + Vector((0,0,z))
        return Vector((np.array((*point,1.)) @ self.transform)[:3])

    def local(self,point):
        original = Vector((np.array((*point,1.)) @ self.inverse)[:3])
        offset = original-self.origin
        return Vector((offset.dot(self.u),offset.dot(self.n),original.z))

    def photo(self,x,y,depth):
        return self.world((x-244)*.00705,depth,10.85-(y-17)*.00665)


def materials(geometry):
    for key,color in PALETTE.items():
        material = bpy.data.materials.new(PREFIX+key)
        material.use_nodes = True
        material.diffuse_color = (*color,1)
        bsdf = material.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Base Color'].default_value = material.diffuse_color
        bsdf.inputs['Roughness'].default_value = .87
        geometry.materials[key] = material


def scaled(loop,centre,scale):
    cx,cy = centre
    return [(cx+(x-cx)*scale,cy+(y-cy)*scale) for x,y in loop]


def face(geometry,frame,family,finish,points):
    coords = [frame.photo(*p) for p in points]
    normal = (coords[1]-coords[0]).cross(coords[-1]-coords[0])
    if normal.dot(frame.normal)<0:
        coords.reverse()
    surface(geometry,family,finish,coords,[tuple(range(len(coords)))])


def solid(geometry,frame,family,finish,loop,front,back):
    # Clockwise in the photograph is the opposite winding to a street face.
    outline = list(loop)
    area = sum(x*ny-nx*y for (x,y),(nx,ny) in zip(outline,outline[1:]+outline[:1]))
    if area>0:
        outline.reverse()
    points = [frame.photo(x,y,depth(x,y)) for depth in (back,front) for x,y in outline]
    count = len(outline)
    faces = [tuple(reversed(range(count))),tuple(range(count,count*2))]
    for i in range(count):
        j = (i+1)%count
        faces.append((i,j,j+count,i+count))
    geometry.add(family,finish,points,faces)


def layer(depth):
    return lambda _x,_y:depth


def back_depth(_x,y):
    return .197 + .050 * min(1,max(0,(y-75)/32))


def shield_border(geometry,frame):
    solid(geometry,frame,'shield_field','limestone_field',SHIELD,layer(.372),layer(.333))
    rings = [(scaled(SHIELD,(247,113),scale),depth) for scale,depth in
             ((1,.374),(.987,.420),(.978,.443),(.936,.438),(.903,.401),(.886,.374))]
    for (outer,d0),(inner,d1) in zip(rings,rings[1:]):
        for i,a in enumerate(outer):
            j=(i+1)%len(outer)
            face(geometry,frame,'undulating_shield_rim','limestone_border',
                 [(*a,d0),(*outer[j],d0),(*inner[j],d1),(*inner[i],d1)])


def clip(poly,axis,limit,direction):
    pieces=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        da,db = direction*(a[axis]-limit),direction*(b[axis]-limit)
        if da>=0:
            pieces.append(a)
        if (da<0<db) or (db<0<da):
            fraction=da/(da-db)
            pieces.append(tuple(x+(y-x)*fraction for x,y in zip(a,b)))
    return pieces


def etch_field(geometry,frame):
    outline=scaled(SHIELD,(247,113),.883)
    # Each raised square has its own footprint. The stone field is visible
    # inside the shallow etched lines where the squares leave a narrow gap.
    for x in range(146,350,7):
        for y in range(103,236,7):
            cell=outline
            for axis,boundary,direction in ((0,x+.39,1),(0,x+6.61,-1),(1,y+.39,1),(1,y+6.61,-1)):
                if cell:
                    cell=clip(cell,axis,boundary,direction)
            if len(cell)>=3:
                face(geometry,frame,'raised_faces_between_engraving','limestone_etching',
                     [(px,py,.3741) for px,py in cell])


def books(geometry,frame):
    for centre in (193,301):
        cover=[(centre+dx,y) for dx,y in ((-25,36),(-15,32),(7,34),(24,32),(25,79),
                                         (19,86),(-9,89),(-24,85))]
        solid(geometry,frame,'closed_books','limestone_relief',cover,layer(.426),layer(.368))
        edge=scaled(cover,(centre,61),.784)
        for i,a in enumerate(cover):
            j=(i+1)%len(cover)
            face(geometry,frame,'book_cover_tooling','limestone_border',
                 [(*a,.427),(*cover[j],.427),(*edge[j],.428),(*edge[i],.428)])
        diamond=[(centre+x,y) for x,y in ((-10,59),(0,48),(11,59),(0,70))]
        solid(geometry,frame,'book_cover_lozenges','limestone_border',diamond,layer(.438),layer(.424))
        for y in (47,72):
            clasp=[(centre+dx,y+dy) for dx,dy in ((17,-2),(28,-2),(28,3),(17,3))]
            solid(geometry,frame,'stone_book_clasps','limestone_border',clasp,layer(.438),layer(.416))


def edge_distance(point,outline):
    distances=[]
    for a,b in zip(outline,outline[1:]+outline[:1]):
        segment=b-a
        t=max(0,min(1,(point-a).dot(segment)/segment.length_squared))
        distances.append((point-(a+t*segment)).length)
    return min(distances)


def beaver(geometry,frame):
    contour=[Vector(p) for p in BEAVER]
    samples=contour+[Vector((x,y)) for x in range(160,344,5) for y in range(121,202,5)]
    indices=list(range(len(contour)))
    edges=list(zip(indices,indices[1:]+indices[:1]))
    vertices,_,triangles,_,_,owners=delaunay_2d_cdt(samples,edges,[indices],1,.00001)
    faces=[tuple(face) for face,owner in zip(triangles,owners,strict=True) if 0 in owner]
    assert 400<len(faces)<1400,len(faces)
    def depth(point):
        x,y = point
        fullness = (.050*exp(-((x-234)/45)**2-((y-149)/24)**2)
                    +.038*exp(-((x-174)/17)**2-((y-134)/14)**2)
                    +.023*exp(-((x-271)/18)**2-((y-176)/19)**2))
        edge = min(1,edge_distance(point,contour)/8)
        return .386 + edge**.55*(.024+fullness) + .001*sin(x*.38+y*.24)*edge
    points=[frame.photo(point.x,point.y,depth(point)) for point in vertices]
    faces=[tuple(reversed(f)) if (points[f[1]]-points[f[0]]).cross(points[f[-1]]-points[f[0]]).dot(frame.normal)<0 else f
           for f in faces]
    surface(geometry,'sculpted_beaver','limestone_relief',points,faces)
    flank=[(x,y,depth(Vector((x,y)))+.001) for x,y in ((169,131),(173,128),(176,132),(173,134))]
    face(geometry,frame,'beaver_eye','limestone_recess',flank)
    # Close the cut edge of the relief into the engraved field.
    for a,b in edges:
        ax,ay=contour[a]
        bx,by=contour[b]
        face(geometry,frame,'beaver_edge_returns','limestone_relief',
             [(ax,ay,.371),(bx,by,.371),(bx,by,.386),(ax,ay,.386)])


def ribbon_y(x):
    return 247 - 24*((x-245)/152)**2 + 1.3*sin((x-245)/30)


def ribbon_depth(x,_y):
    return .440 + .021*sin(pi*max(0,min(1,(x-93)/306)))


def scroll(geometry,frame):
    xs=[93+306*i/30 for i in range(31)]
    # Separate strips follow the varying depth of the scroll across its width.
    for a,b in zip(xs,xs[1:]):
        upper=[(a,ribbon_y(a)-13),(b,ribbon_y(b)-13)]
        lower=[(a,ribbon_y(a)+13),(b,ribbon_y(b)+13)]
        face(geometry,frame,'curved_motto_ribbon','limestone_scroll',
             [(x,y,ribbon_depth(x,y)) for x,y in (upper[0],upper[1],lower[1],lower[0])])
        for section in (upper,lower):
            face(geometry,frame,'motto_ribbon_turned_edges','limestone_border',
                 [(x,y,d) for (x,y),d in zip(section+list(reversed(section)),
                                            [ribbon_depth(*p) for p in section]+[.333,.333])])
    for side in (-1,1):
        end=[(244+side*(x-244),y) for x,y in
             ((96,237),(88,230),(90,208),(83,201),(78,188),(80,178),(88,172),
              (100,170),(111,177),(111,186),(102,192),(97,188),(100,179),(107,179),
              (114,190),(110,202),(102,207),(113,214),(108,234))]
        solid(geometry,frame,'upturned_scroll_ends','limestone_scroll',end,
              lambda _x,y:.405+.028*sin((y-172)/65*pi),layer(.333))


def letter_scroll(geometry,frame):
    old=bpy.data.objects[MOTTO]
    curve=bpy.data.curves.new(PREFIX+'temporary_type','FONT')
    curve.font=old.data.font
    curve.body=old.data.body
    curve.align_x='CENTER'
    curve.size=1
    curve.resolution_u=4
    curve.fill_mode='FRONT'
    draft=bpy.data.objects.new(curve.name,curve)
    bpy.context.scene.collection.objects.link(draft)
    bpy.context.view_layer.update()
    mesh=bpy.data.meshes.new_from_object(draft.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    coords=[vertex.co.copy() for vertex in mesh.vertices]
    lo_x,hi_x=min(p.x for p in coords),max(p.x for p in coords)
    lo_y,hi_y=min(p.y for p in coords),max(p.y for p in coords)
    for vertex,p in zip(mesh.vertices,coords,strict=True):
        x=104+(p.x-lo_x)*285/(hi_x-lo_x)
        y=ribbon_y(x)+8-(p.y-lo_y)*16/(hi_y-lo_y)
        vertex.co=frame.photo(x,y,ribbon_depth(x,y)+.003+p.z*.23)
    bpy.data.objects.remove(draft,do_unlink=True)
    bpy.data.curves.remove(curve)
    mesh.name=PREFIX+'motto_letters'
    mesh.materials.append(geometry.materials['limestone_motto'])
    mesh.update()
    result=bpy.data.objects.new(mesh.name,mesh)
    geometry.collection.objects.link(result)
    return result


def crest_face(points):
    return all(p.y>.63 and abs(p.x)<1.5 and 8.9<p.z<11 for p in points)


def retained_faces(obj,frame,ignore_crest):
    mesh=obj.data
    points=[frame.local(obj.matrix_world@v.co) for v in mesh.vertices]
    return sorted((face.material_index,face.use_smooth,
                   tuple((tuple(round(v,6) for v in mesh.vertices[mesh.loops[i].vertex_index].co),
                          tuple(tuple(round(v,6) for v in layer.data[i].uv) for layer in mesh.uv_layers))
                         for i in face.loop_indices))
                  for face in mesh.polygons if not ignore_crest or not crest_face([points[i] for i in face.vertices]))


def separate_old_crest(geometry,frame):
    original=bpy.data.objects[ARCH]
    obj=original.copy()
    obj.data=original.data.copy()
    obj.name=obj.data.name=REVEAL
    obj['originalObject']=ARCH
    obj['webGeometrySource']=geometry_policy_name(original)
    geometry.collection.objects.link(obj)
    geometry.collection.update_tag()
    bpy.context.view_layer.update()
    mesh=bmesh.new()
    mesh.from_mesh(obj.data)
    removed=[face for face in mesh.faces if crest_face([frame.local(obj.matrix_world@v.co) for v in face.verts])]
    assert len(removed)==44
    orphan_candidates={v for face in removed for v in face.verts}
    bmesh.ops.delete(mesh,geom=removed,context='FACES_ONLY')
    bmesh.ops.delete(mesh,geom=[v for v in orphan_candidates if not v.link_faces],context='VERTS')
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.data.update()
    return obj


def window_row_point(frame, point):
    x, depth, z = frame.local(point)
    if abs(x) >= 8.90 or not -.95 < depth < .67 or not WINDOW_PROFILE[0][0] < z < WINDOW_PROFILE[-1][0]:
        return None
    # The sill profiles retain their height. The stone courses blend into the
    # untouched courses below the windows and beneath the next row's vents.
    raised = float(np.interp(z, [p[0] for p in WINDOW_PROFILE], [p[1] for p in WINDOW_PROFILE]))
    return frame.world(x, depth, raised)


def lift_window_row(geometry,frame):
    replacements = []
    for original_name, name in WINDOW_REPLACEMENTS.items():
        original = bpy.data.objects[original_name]
        replacement = original.copy()
        replacement.data = original.data.copy()
        replacement.name = replacement.data.name = name
        replacement['originalObject'] = original_name
        replacement['webGeometrySource'] = geometry_policy_name(original)
        transform = original.matrix_world.copy()
        inverse = transform.inverted()
        count = 0
        for vertex in replacement.data.vertices:
            point = window_row_point(frame, transform @ vertex.co)
            if point is not None:
                vertex.co = inverse @ point
                count += 1
        assert count, original_name
        replacement.data.update()
        geometry.collection.objects.link(replacement)
        replacements.append(replacement)
    return replacements


def tree(objects,frame):
    vertices,faces=[],[]
    for obj in objects:
        start=len(vertices)
        vertices.extend(frame.local(obj.matrix_world@v.co) for v in obj.data.vertices)
        faces.extend(tuple(start+i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices,faces)


def verify_fit():
    frame=CarvingFrame()
    collection=bpy.data.collections[COLLECTION]
    originals=bpy.data.objects[ARCH]
    assert retained_faces(originals,frame,True)==retained_faces(bpy.data.objects[REVEAL],frame,False)
    retained={REVEAL,*WINDOW_REPLACEMENTS.values()}
    new=[obj for obj in collection.objects if obj.name.startswith(PREFIX) and obj.name not in retained]
    base=tree((bpy.data.objects[PREFIX+'backing_block'],),frame)
    host=tree((obj for obj in collection.all_objects if obj.type=='MESH' and not obj.hide_render
               and (not obj.name.startswith(PREFIX) or obj.name in retained)),frame)
    contact=[]
    for z,xs in ((9.23,(-.9,-.64,-.33,.33,.64,.9)),(9.73,(-.91,-.61,-.32,.32,.61,.91)),
                 (10.08,(-.94,-.65,-.36,.36,.65,.94)),(10.66,(-1.02,-.96,.96,1.02))):
        for x in xs:
            start=Vector((x,-.02,z))
            rear=base.ray_cast(start,Vector((0,1,0)),1)[0]
            stone=host.ray_cast(Vector((x,.62,z)),Vector((0,-1,0)),1.0)[0]
            assert rear is not None and stone is not None and .196<stone.y<.28,(z,x,rear,stone)
            assert .003<stone.y-rear.y<.075,(z,x,rear,stone)
            contact.append(stone.y-rear.y)
    sill = bpy.data.objects[WINDOW_REPLACEMENTS['OLD313_finish_OLD_V112_entry_Window_stone_sills']]
    centre_sill = [p.z for v in sill.data.vertices if abs((p := frame.local(sill.matrix_world @ v.co)).x)<1.4
                   and 10<p.z<12]
    top = max(frame.local(obj.matrix_world @ v.co).z for obj in new for v in obj.data.vertices)
    clearance = min(centre_sill) - top
    assert len(centre_sill)==8 and .18<clearance<.35, clearance
    sightlines = 0
    for x,y,depth in ((178,54,.427),(296,66,.427),(249,14,.415),(180,135,.398),(240,244,.46)):
        end = frame.local(frame.photo(x,y,depth))
        for dx,dz in ((0,0),(-.42,-.35),(.42,-.35)):
            direction = Vector((dx,.7,dz))
            assert host.ray_cast(end+direction,-direction.normalized(),direction.length-.01)[0] is None, (x,y,dx)
            sightlines += 1
    moved_vertices = 0
    for original_name, name in WINDOW_REPLACEMENTS.items():
        original, replacement = bpy.data.objects[original_name], bpy.data.objects[name]
        assert original.hide_render and not replacement.hide_render
        assert list(original.data.materials.keys()) == list(replacement.data.materials.keys())
        for a,b in zip(original.data.vertices,replacement.data.vertices,strict=True):
            target = window_row_point(frame,original.matrix_world @ a.co)
            if target is None:
                assert a.co == b.co
            else:
                assert (replacement.matrix_world @ b.co - target).length < .00005
                moved_vertices += 1
    max_depth=max(frame.local(obj.matrix_world@v.co).y for obj in new for v in obj.data.vertices)
    old_depth=max(frame.local(bpy.data.objects[name].matrix_world@v.co).y for name in CREST_ARCHIVE
                  if bpy.data.objects[name].type=='MESH' for v in bpy.data.objects[name].data.vertices)
    triangles=sum(face.loop_total-2 for obj in new for face in obj.data.polygons)
    old_carved=sum(face.loop_total-2 for name in CREST_ARCHIVE[2:] for face in bpy.data.objects[name].data.polygons)
    assert max_depth<.52 and old_depth-max_depth>.36 and triangles<old_carved*.32,(
        max_depth,old_depth,triangles,old_carved,
        {obj.name:sum(p.loop_total-2 for p in obj.data.polygons) for obj in new})
    return {'retainedArchFaces':len(bpy.data.objects[REVEAL].data.polygons),'backingContactProbes':len(contact),
            'minimumBackingContactOverlapModelSpace':round(min(contact),4),
            'oldMaximumFaceDepthSourceMetres':round(old_depth,4),'newMaximumFaceDepthSourceMetres':round(max_depth,4),
            'crestSightlines':sightlines,'windowRowRepositionedVertices':moved_vertices,
            'crestToSillClearanceModelSpace':round(clearance,4),
            'newCrestTriangles':triangles,'oldCrestTrianglesExcludingMottoAndArch':old_carved}


def source_hashes():
    paths=[EVIDENCE,ROOT/'result/blender/stage52/old-houghton-audit.json',
           *(ROOT/ref['file'] for ref in read(EVIDENCE)['references'] if 'file' in ref)]
    return {path.relative_to(ROOT).as_posix():sha(path) for path in paths}


def baseline():
    proof=read(BASE_PROOF/'independent-verification.json')
    previous=read(BASE_PROOF/'building-refinement.json')
    assert sha(BASE)==BASE_SHA==proof['sourceModelSha256']==previous['sourceModelSha256']
    assert proof['roomMembershipsProtected']==65
    return previous


def build():
    previous=baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    frame=CarvingFrame()
    before=set(bpy.data.materials.keys())
    geometry=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    materials(geometry)
    solid(geometry,frame,'backing_block','limestone_backing',BACKING,layer(.341),back_depth)
    shield_border(geometry,frame)
    etch_field(geometry,frame)
    books(geometry,frame)
    beaver(geometry,frame)
    scroll(geometry,frame)
    lettering=letter_scroll(geometry,frame)
    reveal=separate_old_crest(geometry,frame)
    adjusted=[reveal,*lift_window_row(geometry,frame)]
    objects=geometry.finish()+[lettering,*adjusted]
    for face in bpy.data.objects[PREFIX+'sculpted_beaver'].data.polygons:
        face.use_smooth=True
    for name in ARCHIVE:
        bpy.data.objects[name].hide_render=True
    fit=verify_fit()
    COMPONENT.parent.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    write(AUDIT,{'version':351,'building':'OLD','destinationCollection':COLLECTION,'scope':SCOPE,
                 'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
                 'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in objects],
                 'archivedObjects':list(ARCHIVE),'changedObjects':[],'fit':fit,
                 'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in adjusted},
                 'webGeometrySources':{obj.name:obj['webGeometrySource'] for obj in adjusted},
                 'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
                 'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name])
                                      for name in sorted(set(bpy.data.materials.keys())-before)},
                 'sourceHashes':source_hashes(),'limitations':read(EVIDENCE)['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,version=351,
              reports=[('OLD',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],scope=SCOPE)
    path=OUTPUT/'building-refinement.json'
    record=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key]=previous[key]
    write(path,record)


def verify_campus():
    previous,audit=baseline(),read(AUDIT)
    assert sha(COMPONENT)==audit['componentSha256'] and source_hashes()==audit['sourceHashes']
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,
                             [('OLD',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'OLD':audit},protected_independent_rooms=previous['retainedIndependentRooms'])


if __name__=='__main__':
    build()
