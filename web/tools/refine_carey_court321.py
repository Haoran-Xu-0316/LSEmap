"""Restore the recessed east range behind Carey Street’s listed kiosks."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

from build_carey_kiosks320 import camera, registration
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_clements_asphalt_apron318 import contains, signed_area
from refine_context_palette199 import create_finish
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v320-verified/LSE_campus_detailed_v320.blend'
BASE_SHA = 'bdd18da035854fd630aff0f08b1e963f93b2bf86fa3163ebc1223f6eb425c824'
OUT = ROOT / 'result/blender/carey-court321'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
SCENE = '00_CAMPUS_COMPLETE'
SHELL = 'Context_relation/2335557_wall_0_'
PREFIX = 'RCJ321_Carey_'
SEGMENTS = (19, 20, 21, 22, 23)
UP = Vector((0, 0, 1))
HEIGHT = 17.0
STONE_BANDS = ((0., .61), (2.41, 2.76), (3.67, 4.25), (5.33, 5.71),
               (6.77, 7.38), (8.77, 9.15), (10.09, 10.68), (12.43, 12.80),
               (13.61, 14.27), (16.18, 16.76))


class Wall:
    def __init__(self, index, first, last):
        self.index = index
        self.origin = Vector((*first, 0.))
        side = Vector((*last, 0.)) - self.origin
        self.length = side.length
        self.axis = side.normalized()
        self.out = UP.cross(self.axis)

    @property
    def name(self):
        return SHELL + str(self.index)

    def point(self, u, z, depth=0.):
        return self.origin + u*self.axis + z*UP + depth*self.out

    def openings(self):
        # This is the four-bay projecting range documented in the list entry.
        # Its narrower returns remain masonry where the images show blind piers.
        if self.index != 21:
            return []
        rows = ((.67, 2.61, 1.28, True), (4.21, 6.35, 1.36, False),
                (7.47, 9.88, 1.31, False), (11.12, 13.73, 1.44, True))
        return [Opening(self.length*(bay+.5)/4, *row) for row in rows for bay in range(4)]


class Opening:
    def __init__(self, center, low, high, width, arched):
        self.center, self.low, self.high, self.width, self.arched = center, low, high, width, arched

    def outline(self, inset=0.):
        half = self.width/2-inset
        base, apex = self.low+inset, self.high-inset
        edge = [(self.center-half,base),(self.center+half,base)]
        if not self.arched:
            return [Vector(p) for p in (*edge,(self.center+half,apex),(self.center-half,apex))]
        rise = min(.7, half*1.06)
        for x in (1., .78, .54, .28, 0., -.28, -.54, -.78, -1.):
            z = apex-rise*(1-math.sqrt(1-abs(x)))
            edge.append((self.center+x*half,z))
        return [Vector(p) for p in edge]


def registered_walls():
    record = next(item for item in read(SITE)['buildings'] if item['id']=='relation/2335557')
    assert record['properties']['name']=='Royal Courts of Justice'
    ring = record['rings'][0]
    walls = [Wall(index,ring[index],ring[index+1]) for index in SEGMENTS]
    for wall in walls:
        obj = bpy.data.objects[wall.name]
        face, = obj.data.polygons
        world = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        assert all(min((p-q).length for q in world)<.0001
                   for u in (0.,wall.length) for z in (0.,HEIGHT) for p in (wall.point(u,z),)), wall.name
        old_normal = obj.matrix_world.to_3x3() @ face.normal
        assert old_normal.dot(wall.out)<-.999, wall.name
    return walls


class Elevation:
    def __init__(self):
        self.by_material = {name:[] for name in ('brick','stone','glass','recess')}

    def face(self, wall, name, points, depth=0.):
        depths = [depth]*len(points) if isinstance(depth,(int,float)) else depth
        world = [wall.point(u,z,d) for (u,z),d in zip(points,depths,strict=True)]
        self.by_material[name].append((world,points))

    def shell(self, wall, openings):
        points, constraints = [], []
        edges = tuple(sorted({0.,HEIGHT,*(z for pair in STONE_BANDS for z in pair)}))
        for low,high in zip(edges,edges[1:]):
            constraints.append(tuple(range(len(points),len(points)+4)))
            points.extend([Vector(p) for p in ((0.,low),(wall.length,low),(wall.length,high),(0.,high))])
        holes = [opening.outline() for opening in openings]
        for outline in holes:
            constraints.append(tuple(range(len(points),len(points)+len(outline))))
            points.extend(outline)
        coords, _, faces, *_ = delaunay_2d_cdt(points,[],constraints,0,.00001)
        for face in faces:
            polygon = [coords[i] for i in face]
            center = sum(polygon, Vector((0.,0.)))/len(polygon)
            if any(contains(center,hole) for hole in holes) or abs(signed_area(polygon))<.000001:
                continue
            material = 'stone' if any(lo < center.y < hi for lo,hi in STONE_BANDS) else 'brick'
            if signed_area(polygon)>0:
                polygon.reverse()
            self.face(wall,material,polygon)

    def window(self, wall, opening):
        outer, trim, inner = (opening.outline(inset) for inset in (0., .095, .142))
        for front,back,d0,d1 in ((outer,trim,0.,-.085),(trim,inner,-.085,-.265)):
            for i in range(len(front)):
                j=(i+1)%len(front)
                self.face(wall,'stone',(front[i],back[i],back[j],front[j]),(d0,d1,d1,d0))
        self.face(wall,'glass',list(reversed(inner)),-.270)
        self.face(wall,'recess',list(reversed(inner)),-.48)
        x = opening.center
        z0,z1 = opening.low+.13, opening.high-(.25 if opening.arched else .13)
        self.face(wall,'stone',((x-.042,z0),(x-.042,z1),(x+.042,z1),(x+.042,z0)),-.236)
        t = z0 + (z1-z0)*.50
        x0,x1 = x-opening.width/2+.12, x+opening.width/2-.12
        self.face(wall,'stone',((x0,t-.040),(x0,t+.040),(x1,t+.040),(x1,t-.040)),-.235)
        # The moulded stone sill turns upwards into the opening.
        z = opening.low
        left,right = x-opening.width/2-.073, x+opening.width/2+.073
        self.face(wall,'stone',((left,z-.11),(left,z+.02),(right,z+.02),(right,z-.11)),.115)
        self.face(wall,'stone',((left,z+.02),(left,z+.005),(right,z+.005),(right,z+.02)),(.115,-.05,-.05,.115))

    def build(self, materials):
        objects = []
        collection = bpy.data.collections[COLLECTION]
        for name,faces in self.by_material.items():
            points, indices = [], []
            for world,_ in faces:
                indices.append(tuple(range(len(points),len(points)+len(world))))
                points.extend(world)
            mesh = bpy.data.meshes.new(PREFIX+name)
            mesh.from_pydata(points,[],indices)
            mesh.update()
            mesh.materials.append(materials[name])
            uv = mesh.uv_layers.new(name='MeasuredFacadeUV')
            for polygon,(_,coords) in zip(mesh.polygons,faces,strict=True):
                for index,coord in zip(polygon.loop_indices,coords,strict=True):
                    uv.data[index].uv = coord
            obj = bpy.data.objects.new(PREFIX+name,mesh)
            obj['registeredFootprint'] = 'OSM relation/2335557'
            collection.objects.link(obj)
            objects.append(obj)
        return objects


def make_materials():
    brick = create_finish({'key':'Carey_warm_brick','colour':(.305,.111,.070),'brick':True,'role':'wall'})
    brick.name = PREFIX+'red_brick'
    stone = create_finish({'key':'Carey_Portland_stone','colour':(.648,.589,.493),'brick':False,'role':'wall'})
    stone.name = PREFIX+'Portland_stone'
    glass = bpy.data.materials.new(PREFIX+'glazing')
    glass.use_nodes = True
    glass.diffuse_color = (.23,.28,.3,.41)
    bsdf = glass.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (.23,.28,.30,1.)
    bsdf.inputs['Roughness'].default_value = .28
    bsdf.inputs['Transmission Weight'].default_value = .55
    bsdf.inputs['Alpha'].default_value = .41
    glass.surface_render_method = 'DITHERED'
    glass['webClosedGlazing'],glass['webOpacity'] = True,.41
    recess = create_finish({'key':'Carey_shade','colour':(.046,.056,.064),'brick':False,'role':'wall'})
    recess.name = PREFIX+'window_recess'
    return {'brick':brick,'stone':stone,'glass':glass,'recess':recess}


def set_improved(objects, improved):
    for name in (SHELL+str(index) for index in SEGMENTS):
        original = bpy.data.objects[name]
        original.hide_render = improved
        set_layer_hidden(original,improved)
    for obj in objects:
        obj.hide_render = not improved
        set_layer_hidden(obj,not improved)
    update_scene()


def verify_fit():
    update_scene()
    scene = bpy.data.scenes[SCENE]
    graph = bpy.context.evaluated_depsgraph_get()
    walls = registered_walls()
    objects = {key:bpy.data.objects[PREFIX+key] for key in ('brick','stone','glass','recess')}
    checks = {'wallRegistrationProbes':0,'glazingDepthProbes':0,'stoneMullionProbes':0}
    for wall in walls:
        assert bpy.data.objects[wall.name].hide_render
        for z,key in ((.30,'stone'), (3.10,'brick'), (16.41,'stone'), (16.88,'brick')):
            hit,pt,norm,_,obj,_ = scene.ray_cast(graph,wall.point(.18,z,.75),-wall.out,distance=1.15)
            assert hit and obj==objects[key] and norm.dot(wall.out)>.99, (wall.index,z,obj)
            assert abs((pt-wall.point(.18,z)).dot(wall.out))<.0001
            checks['wallRegistrationProbes']+=1
        for opening in wall.openings():
            z = opening.low+(opening.high-opening.low)*.31
            for offset in (-.24,.24,0.):
                start = wall.point(opening.center+offset,z,.6)
                hit,pt,normal,_,owner,_ = scene.ray_cast(graph,start,-wall.out,distance=1.2)
                material = 'stone' if offset == 0. else 'glass'
                expect = .836 if offset == 0. else .870
                assert hit and owner==objects[material] and normal.dot(wall.out)>.99, (opening.center,z,offset,owner)
                assert abs((start-pt).length-expect)<.0001
                checks['stoneMullionProbes' if offset==0. else 'glazingDepthProbes']+=1
    triangles = 0
    for obj in objects.values():
        obj.data.calc_loop_triangles()
        triangles+=len(obj.data.loop_triangles)
    assert triangles<3600 and len(objects['glass'].data.polygons)==16
    return checks | {'triangles':triangles,'renderedWindows':16,'remappedWallSegments':len(walls),
                     'windowRevealMetres':.270,'photoMatchedRangeMetres':round(sum(w.length for w in walls),3), 'addedImages':0}


def build():
    walls = registered_walls()
    elevation = Elevation()
    for wall in walls:
        windows = wall.openings()
        elevation.shell(wall,windows)
        for opening in windows:
            elevation.window(wall,opening)
    objects = elevation.build(make_materials())
    set_improved(objects,True)
    metrics = verify_fit()
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    sources = [
        {'url':'https://historicengland.org.uk/listing/the-list/list-entry/1264258',
         'observed':'The listed east wing’s Carey Street return has Portland stone and flush brick bands, with a four-bay projecting range.'},
        {'url':'https://commons.wikimedia.org/wiki/File:1209639_II_K2_TELEPHONE_KIOSK,_THE_EASTERNMOST_OF_GROUP_OF_FOUR_KIOSKS_TO_NORTH_OF_ROYAL_COURTS_OF_JUSTICE_London_20250615_0001.jpg',
         'observed':'Tilman2007, June 2025. The same kiosk foreground registers striped walling, inset light stone and two-light windows.'},
        {'url':'https://commons.wikimedia.org/wiki/File:1357245_II_K6_TELEPHONE_KIOSK_ADJACENT_TO_EASTERNMOST_OF_GROUP_OF_FOUR_KIOSKS_TO_NORTH_OF_ROYAL_COURTS_OF_JUSTICE_London_20250615_0001.jpg',
         'observed':'Tilman2007, June 2025. A second sightline confirms the stone bands and glazing.'},
    ]
    refs = (SITE, OUT/'carey-court-2025.jpg',ROOT/'result/blender/carey-kiosks320/carey-2025.jpg')
    write(OUT/'audit.json',{'version':321,'building':'CONTEXT','baselineSha256':BASE_SHA,
          'destinationCollection':COLLECTION,'componentPath':str(COMPONENT.relative_to(ROOT)),
          'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in objects],
          'archivedObjects':[wall.name for wall in walls],'changedObjects':[],
          'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
          'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials},
          'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in refs}, 'sources':sources,'fit':metrics,
          'scope':'Polychrome masonry and recessed glazing in the recessed Royal Courts of Justice range behind Carey Street.',
          'limitations':['Course elevations, window widths and reveal depths are estimates registered to the existing footprint. The source roof, ground levels and other wings remain baseline geometry.'],
          'gallerySuggestions':[]})
    print('CAREY_COURT321_BUILT',metrics,flush=True)


def review():
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (source,loaded):
        assert set(source.objects)==set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    set_improved(loaded.objects,True)
    assert verify_fit()==audit['fit']
    scene = bpy.data.scenes[SCENE]
    position,target = camera()
    _,axis,north = registration()
    position += north*3.2+UP*1.25
    target += -north*5.0+UP*2.6
    camera_data = bpy.data.cameras.new('Carey Court review')
    scene.camera = bpy.data.objects.new(camera_data.name,camera_data)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = position
    scene.camera.rotation_euler = (target-position).to_track_quat('-Z','Y').to_euler()
    camera_data.lens = 34
    scene.render.engine = 'CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising = 10,True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 1050,740,100
    views = {}
    for label,state in (('before',False),('after',True)):
        set_improved(loaded.objects,state)
        p = OUT/f'{label}-carey-court.png'
        scene.render.filepath = str(p)
        bpy.ops.render.render(write_still=True)
        views[str(p.relative_to(ROOT))] = sha(p)
    write(OUT/'fresh-process-verification.json',{'status':'passed-carey-court-reopen','freshBlenderProcess':True,
          'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views})
    print('CAREY_COURT321_REOPENED',flush=True)


if __name__=='__main__':
    assert sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    review() if COMPONENT.exists() and '--build' not in sys.argv else build()
