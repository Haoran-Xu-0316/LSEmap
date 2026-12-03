"""Place the four listed Carey Street kiosks on the retained mapped road edge."""

import math
import sys
from pathlib import Path
from xml.etree import ElementTree

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, update_scene
from refine_park_boundary211 import FenceBatch
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v319-verified/LSE_campus_detailed_v319.blend'
BASE_SHA = '338e37d70d6221e48259324d8b65e29feb11ac9d60d3e170f2879d715ac1052b'
OUT = ROOT / 'result/blender/carey-kiosks320'
COMPONENT = OUT / 'component.blend'
OSM = ROOT / 'data/collections/streets/raw/osm_map.osm'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '00_SITE'
PREFIX = 'CAREY320_'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
KIOSKS = (('4017328636', '1066345', 'K2'), ('4017328637', '1209643', 'K6'),
          ('4017328638', '1357245', 'K6'), ('4017328639', '1209639', 'K2'))
SECTIONS = {'K2': (1.07, 2.73, 6, (.333, .667)), 'K6': (.91, 2.44, 8, (.16, .84))}
GROUND, BACK = .024, -1.18
GALLERY_FOV = 52
UP = Vector((0, 0, 1))


def ecef(lon, lat):
    lon, lat = map(math.radians, (lon, lat))
    radius = 6378137 / math.sqrt(1 - 6.69437999014e-3 * math.sin(lat) ** 2)
    return (radius * math.cos(lat) * math.cos(lon), radius * math.cos(lat) * math.sin(lon),
            radius * (1 - 6.69437999014e-3) * math.sin(lat))


def registration():
    origin = read(SITE)['origin_lon_lat']
    lon, lat = map(math.radians, origin)
    basis = ecef(*origin)
    features = {node.get('id'): node for node in ElementTree.parse(OSM).findall('node')}
    centers = []
    for node_id, _, style in KIOSKS:
        node = features[node_id]
        tags = {tag.get('k'): tag.get('v') for tag in node.findall('tag')}
        assert tags['man_made'] == 'telephone_box' and tags['booth'] == style
        dx, dy, dz = (a - b for a, b in zip(ecef(float(node.get('lon')), float(node.get('lat'))), basis))
        centers.append(Vector((-math.sin(lon)*dx + math.cos(lon)*dy,
                               -math.sin(lat)*math.cos(lon)*dx - math.sin(lat)*math.sin(lon)*dy + math.cos(lat)*dz,
                               0)))
    axis = (centers[-1] - centers[0]).normalized()
    return centers, axis, UP.cross(axis)


def material(name, color, roughness, metallic=0, opacity=1):
    hex_value = tuple(int(color[i:i+2], 16) / 255 for i in (0, 2, 4))
    linear = tuple(c / 12.92 if c < .04045 else ((c+.055)/1.055) ** 2.4 for c in hex_value)
    mat = bpy.data.materials.new(PREFIX + name)
    mat.use_nodes = True
    mat.diffuse_color = (*linear, opacity)
    node = mat.node_tree.nodes.get('Principled BSDF')
    for key, value in {'Base Color': (*linear, 1), 'Roughness': roughness,
                       'Metallic': metallic, 'Alpha': opacity}.items():
        node.inputs[key].default_value = value
    if opacity < 1:
        node.inputs['Transmission Weight'].default_value = .55
        mat.surface_render_method = 'DITHERED'
        mat['webClosedGlazing'] = True
        mat['webSurfaceRole'] = 'glazing'
        mat['webOpacity'] = opacity
    return mat


class MeshBatch(FenceBatch):
    def face(self, points):
        start = len(self.vertices)
        self.vertices.extend(points)
        self.faces.append(tuple(range(start, len(self.vertices))))

    def make(self, mat):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(mat)
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def road_hit(road, point):
    inverse = road.matrix_world.inverted()
    hit, *_ = road.ray_cast(inverse @ (point + UP * .25), inverse.to_3x3() @ -UP)
    return hit


def sidewalk(batches, center, axis, north, length):
    road = bpy.data.objects[ROAD]

    def p(x, y, z=GROUND):
        return center + x*axis + y*north + z*UP

    def curb(x):
        low, high = 3., 10.
        assert not road_hit(road, p(x, low)) and road_hit(road, p(x, high)), x
        for _ in range(15):
            middle = (low+high)/2
            if road_hit(road, p(x, middle)):
                high = middle
            else:
                low = middle
        return low - .008

    start, stop = -1.6, length+1.55
    for row in range(10):
        boundaries = [start] + [start+(i+.5*(row%2))*.86 for i in range(1, 12)
                                if start+(i+.5*(row%2))*.86 < stop-.18] + [stop]
        for col, (a, b) in enumerate(zip(boundaries, boundaries[1:])):
            low_a, low_b = (BACK+(curb(x)-BACK)*row/10 for x in (a,b))
            high_a, high_b = (BACK+(curb(x)-BACK)*(row+1)/10 for x in (a,b))
            batches['joint'].face((p(a,low_a,GROUND-.007), p(b,low_b,GROUND-.007),
                                    p(b,high_b,GROUND-.007), p(a,high_a,GROUND-.007)))
            panel = ('slab', 'slab_light', 'slab_dark')[(row*7+col*11)%3]
            batches[panel].face((p(a+.006,low_a+.006), p(b-.006,low_b+.006),
                                 p(b-.006,high_b-.006), p(a+.006,high_a-.006)))
    stone, iron = batches['plinth'], batches['railings']
    count = 53
    span = stop-start
    stone.box(p((start+stop)/2,BACK,.158), (span,.34,.268), axis)
    stone.box(p((start+stop)/2,BACK,.302), (span+.04,.39,.052), axis)
    for level in (.37, 1.65):
        iron.box(p((start+stop)/2,BACK,level), (span,.041,.038), axis)
    for i in range(count):
        x = start+span*i/(count-1)
        width = .046 if i%13==0 else .021
        iron.box(p(x,BACK,1.027), (width,width,1.394), axis)
        stop_z = 1.91 if i%13==0 else 1.81
        spear = [p(x+dx,BACK+dy,1.724) for dx,dy in ((-.036,-.012),(.036,-.012),(.036,.012),(-.036,.012))]
        tip = p(x,BACK,stop_z)
        for a, b in zip(spear,spear[1:]+spear[:1]):
            iron.face((a,b,tip))


def telephone_lettering():
    curve = bpy.data.curves.new('Telephone lettering template', 'FONT')
    curve.body, curve.align_x, curve.align_y = 'TELEPHONE', 'CENTER', 'CENTER'
    curve.size, curve.resolution_u = .104, 3
    obj = bpy.data.objects.new(curve.name, curve)
    bpy.data.collections[COLLECTION].objects.link(obj)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    paths = [[mesh.vertices[index].co.xy.copy() for index in face.vertices] for face in mesh.polygons]
    bpy.data.meshes.remove(mesh)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)
    return paths


def kiosk(batches, center, east, north, style):
    width, top, rows, divisions = SECTIONS[style]
    spring, sill = top-.165, .22 if style=='K6' else .285
    head = spring-.32
    red, foot = batches['paint'], batches['foot']
    center = center + GROUND * UP
    foot.box(center + .034*UP, (width+.04,width+.04,.068), east)
    red.box(center + (sill+.066)/2*UP, (width,width,sill-.066), east)
    red.box(center + (head+spring)/2*UP, (width,width,spring-head), east)
    for x in (-1, 1):
        for y in (-1, 1):
            red.box(center + (width/2-.045)*(x*east+y*north) + (head+sill)/2*UP,
                    (.09,.09,head-sill), east)

    def roof(u, v):
        return center + width/2*(u*east+v*north) + (spring+(top-spring)*(1-u*u*v*v))*UP

    points = [-1+i/4 for i in range(9)]
    start = len(red.vertices)
    red.vertices.extend(roof(u,v) for v in points for u in points)
    for row in range(8):
        for column in range(8):
            first = start+9*row+column
            batches['roof_faces'].append(len(red.faces))
            red.faces.append((first,first+1,first+10,first+9))

    for index, (out, right) in enumerate(((north,east),(east,-north),(-north,-east),(-east,north))):
        def front(x,z,depth=0):
            return center + x*right + (width/2+depth)*out + z*UP

        ring = [front(u*width/2, spring+(top-spring)*(1-u*u)) for u in points]
        red.face((*ring[1:-1],front(width/2,spring),front(-width/2,spring)))
        red.box(front(0,head-.02,-.004), (width-.146,.034,.065), right)
        sign = 'sign_' + style
        batches[sign].box(front(0,spring-.13,.006), (width*.75,.016,.12), right)
        if style=='K2':
            for path in batches['letter_paths']:
                batches['letters'].face([front(-p.x,spring-.13+p.y,.016) for p in path])
        # A compact gilt crown shape is enough at street scale.
        for x,z,w,h in ((0,.025,.10,.019),(0,.052,.074,.013),(-.034,.061,.017,.047),
                        (.034,.061,.017,.047),(0,.071,.017,.065)):
            batches['crown'].box(front(x,spring+z,.007), (w,.017,h), right)
        if index == 2:
            red.box(front(0,(sill+head)/2,-.047), (width-.16,.064,head-sill), right)
            continue
        half = width/2-.085
        z0,z1 = sill+.034,head-.048
        glass = batches['glass']
        glass.face((front(-half,z0,-.035),front(-half,z1,-.035),
                    front(half,z1,-.035),front(half,z0,-.035)))
        for x in (-half, half, *(half*(2*v-1) for v in divisions)):
            red.box(front(x,(z0+z1)/2,-.025), (.027,.027,z1-z0), right)
        for row in range(rows+1):
            red.box(front(0,z0+(z1-z0)*row/rows,-.021), (2*half,.03,.026), right)
        if index==0:
            batches['handle'].box(front(-half-.02,.99,.015), (.031,.024,.112), right)


def verify_fit():
    update_scene()
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    graph = bpy.context.evaluated_depsgraph_get()
    centers, east, north = registration()
    paint, glass = (bpy.data.objects[PREFIX + name] for name in ('paint', 'glass'))
    assert len(glass.data.polygons) == 12 and glass.data.materials[0]['webClosedGlazing']
    checks = []
    for center, (node, entry, style) in zip(centers, KIOSKS):
        width, height, rows, divisions = SECTIONS[style]
        hit, point, _, _, owner, _ = scene.ray_cast(graph, center+UP*3.5, -UP, distance=4.)
        assert hit and owner==paint and abs(point.z-GROUND-height)<.0001, (node, owner, point.z)
        for outward in (north,east,-east):
            hit, _, _, _, owner, _ = scene.ray_cast(graph, center+1.4*UP+outward*.72, -outward, distance=.42)
            assert hit and owner==glass, (node, tuple(outward), owner)
        hit, floor, _, _, obj, _ = scene.ray_cast(graph, center+north*.9+UP*.16, -UP, distance=.4)
        assert hit and obj.name.startswith((PREFIX + 'slab', PREFIX + 'joint')), (node, obj)
        assert GROUND-.008 < floor.z < GROUND+.001, (node, floor.z)
        checks.append({'osmNode':node, 'listing':entry, 'type':style, 'centerMetres':[round(c,4) for c in center],
                       'widthMetres':width, 'heightMetres':height, 'paneRows':rows, 'paneColumns':len(divisions)+1})
    return {'kiosks':checks, 'glazingProbes':12, 'roofChecks':4, 'footwayChecks':4}


def camera():
    centers, east, north = registration()
    target = (centers[0]+centers[-1])/2 + 1.1*UP
    position = target - 2.85*east + 8.0*north + 1.8*UP
    return position, target


def build():
    centers,east,north = registration()
    specs = {'paint':('b91526',.29,.12), 'foot':('2c2c2b',.73), 'glass':('a2a9a4',.24,0,.28),
             'handle':('797a72',.45,.45), 'crown':('bb9356',.52,.35), 'sign_K2':('ece3cb',.43),
             'sign_K6':('a4acac',.48), 'plinth':('7c776b',.86), 'railings':('30393e',.55,.24),
             'joint':('888a84',.9), 'slab':('aaa8a1',.85), 'slab_light':('b0afa7',.86),
             'slab_dark':('a3a29b',.86), 'letters':('343b36',.58)}
    batches = {name:MeshBatch(PREFIX+name) for name in specs}
    batches['roof_faces'] = []
    batches['letter_paths'] = telephone_lettering()
    sidewalk(batches, centers[0], east, north, (centers[-1]-centers[0]).length)
    for center, (_,_,style) in zip(centers,KIOSKS):
        kiosk(batches,center,east,north,style)
    objects = [batches[name].make(material(name,*args)) for name,args in specs.items()]
    paint = bpy.data.objects[PREFIX+'paint']
    for index in batches['roof_faces']:
        paint.data.polygons[index].use_smooth = True
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    position,target = camera()
    view = {'position':[position.x,position.z,-position.y], 'target':[target.x,target.z,-target.y], 'fov':GALLERY_FOV}
    records = [OSM,SITE,OUT/'carey-2025.jpg',OUT/'carey-side.jpg']
    sources = [{'url':f'https://historicengland.org.uk/listing/the-list/list-entry/{entry}', 'observed':style}
               for _,entry,style in KIOSKS]
    sources.extend([
        {'url':'https://historicengland.org.uk/listing/missing-pieces/telephone-boxes/',
         'observed':'Historic England’s September 2026 article shows both Carey Street types.'},
        {'url':'https://commons.wikimedia.org/wiki/File:1357245_II_K6_TELEPHONE_KIOSK_ADJACENT_TO_EASTERNMOST_OF_GROUP_OF_FOUR_KIOSKS_TO_NORTH_OF_ROYAL_COURTS_OF_JUSTICE_London_20250615_0001.jpg',
         'observed':'Tilman2007, 15 June 2025, red glazed kiosks and flagstone footway.'},
        {'url':'https://commons.wikimedia.org/wiki/File:K2_and_K6_Telephone_Boxes_on_Carey_Street,_Holborn.jpg',
         'observed':'Doyle of London, ordered K2/K6 pairings, K2 pane proportions and paving.'},
    ])
    write(OUT/'audit.json', {'version':320, 'building':'SITE', 'baselineSha256':BASE_SHA,
          'destinationCollection':COLLECTION, 'componentPath':str(COMPONENT.relative_to(ROOT)),
          'componentSha256':sha(COMPONENT), 'addedObjects':[o.name for o in objects], 'archivedObjects':[],
          'changedObjects':[], 'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},
          'newMaterialGraphs':{m.name:material_fingerprint(m) for o in objects for m in o.data.materials},
          'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in records}, 'sources':sources, 'fit':fit,
          'scope':'Four listed K2 and K6 telephone kiosks, flagstone footway and adjacent railings on Carey Street.',
          'limitations':['Kiosk sections, paint, rails and assigned paving edge outside the mapped carriageway are photo estimates.'],
          'gallerySuggestions':[{'code':'CAMPUS','name':'carey-telephone-kiosks','label':'Carey Street红色电话亭与石板人行道','view':view}]})
    print('CAREY320_BUILT',fit,flush=True)


def review():
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert audit['addedFingerprints'][obj.name]==object_fingerprint(obj)
    assert verify_fit()==audit['fit']
    scene = bpy.context.scene
    position,target = camera()
    scene.camera = bpy.data.objects.new('Carey camera', bpy.data.cameras.new('Carey camera'))
    scene.collection.objects.link(scene.camera)
    scene.camera.location = position
    scene.camera.rotation_euler = (target-position).to_track_quat('-Z','Y').to_euler()
    scene.camera.data.lens = 30
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 10, True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 960,650,100
    views = {}
    for state in ('before','after'):
        for obj in loaded.objects:
            obj.hide_render = state=='before'
        preview = OUT/f'{state}-carey-kiosks.png'
        scene.render.filepath = str(preview)
        bpy.ops.render.render(write_still=True)
        views[str(preview.relative_to(ROOT))] = sha(preview)
    audit['gallerySuggestions'][0]['view'] = {
        'position':[position.x,position.z,-position.y], 'target':[target.x,target.z,-target.y], 'fov':GALLERY_FOV,
    }
    write(OUT/'audit.json',audit)
    write(OUT/'fresh-process-verification.json',{'status':'passed-carey-kiosks-reopen', 'freshBlenderProcess':True,
          'baselineSha256':BASE_SHA,'componentSha256':sha(COMPONENT),'fit':audit['fit'],'views':views})
    print('CAREY320_REOPENED',flush=True)


if __name__ == '__main__':
    assert sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    review() if COMPONENT.exists() and '--build' not in sys.argv else build()
