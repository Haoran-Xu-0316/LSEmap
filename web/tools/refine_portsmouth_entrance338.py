"""Fit the surveyed 1 Portsmouth Street side door to its existing approach."""

from math import isclose
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_portsmouth_circulation338 import BASE, BASE_SHA, ROOT, source_hashes
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_cowdray_shopfront333 import block
from refine_plaza_cafe335 import bind_finish, render_views, visible_finish
from refine_portsmouth_exterior207 import material_fingerprint
from refine_portsmouth_facade300 import AXIS, DOOR_HEAD, OUTWARD, UP, world
from refine_stc_entrance294 import ray_tree

COLLECTION, PREFIX = 'POR_EXTERIOR', 'POR338_'
PROOF_STATUS = 'passed-portsmouth-entrance-reopen'
OUT = BASE.parent.parent/'portsmouth-entrance338'
COMPONENT = OUT/'component.blend'
ARCHIVED = ('POR300_sheffield_side_door','POR300_sheffield_door_hardware','POR300_sheffield_side_threshold')
PAVING = 'SITE211_Sheffield_Street_stone_courses'
GLAZING = 'POR300_sheffield_display_glass'
STREET_Z, RISE = .024, .15
SILL_Z = STREET_Z+RISE
OPENING_LEFT, OPENING_RIGHT = .355, 1.115
DOOR_DEPTH = -.070


def palette(g):
    bind_finish(g,'cream','POR_V51_frame')
    bind_finish(g,'olive','POR300_olive_painted_timber')
    bind_finish(g,'metal','POR300_satin_door_metal')
    for name,color,roughness in (
        ('stone',(.493,.438,.354),.82),
        ('plaque',(.039,.047,.056),.66),
        ('white',(.865,.848,.789),.71),
        ('red',(.510,.012,.023),.65),
        ('reader',(.072,.077,.077),.59),
    ):
        visible_finish(g,name,name,color,roughness)
    stone = g.materials['stone']
    nodes, links = stone.node_tree.nodes, stone.node_tree.links
    texcoord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 107
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value, bump.inputs['Distance'].default_value = .27, .004
    links.new(texcoord.outputs['Object'],noise.inputs['Vector'])
    links.new(noise.outputs['Fac'],bump.inputs['Height'])
    links.new(bump.outputs['Normal'],nodes['Principled BSDF'].inputs['Normal'])


def stone_step(g):
    profile = ((-.158,.011),(.190,.011),(.190,SILL_Z-.031),(.162,SILL_Z),(-.158,SILL_Z))
    vertices = [(u,d,z) for u in (.252,1.205) for d,z in profile]
    count = len(profile)
    g.add('worn_limestone_step','stone',vertices,
          [tuple(reversed(range(count))),tuple(range(count,count*2))]
          + [(i,(i+1)%count,(i+1)%count+count,i+count) for i in range(count)])


def entry_parts(g):
    for a,b in ((.265,OPENING_LEFT),(OPENING_RIGHT,1.205)):
        block(g,'painted_reveal_closers','cream',a,b,-.169,.075,SILL_Z,DOOR_HEAD-.045)
    block(g,'olive_timber_door','olive',OPENING_LEFT+.003,OPENING_RIGHT-.003,
          -.158,DOOR_DEPTH,SILL_Z+.004,DOOR_HEAD-.046)
    stone_step(g)
    handle_x = OPENING_LEFT+.082
    g.tube('brushed_pull_and_anchors','metal',(handle_x,-.028,1.009),(handle_x,-.028,1.407),.011)
    for height in (1.031,1.378):
        g.tube('brushed_pull_and_anchors','metal',(handle_x,DOOR_DEPTH,height),
               (handle_x,-.027,height),.011)
    block(g,'letter_slot_plate','metal',.616,.866,-.071,-.062,.960,1.035)
    block(g,'letter_slot_opening','reader',.640,.842,-.062,-.059,.991,1.014)
    block(g,'card_reader','reader',.298,.333,.072,.093,STREET_Z+1.266,STREET_Z+1.334)
    block(g,'entry_address_plaque','plaque',.024,.231,-.017,.089,1.518,1.752)
    block(g,'entry_plaque_lse_square','red',.160,.210,.089,.091,1.684,1.734)


def plaque_label(g, role, text, u, z, size):
    name = PREFIX + role
    letter = bpy.data.curves.new(name,'FONT')
    letter.body, letter.align_x, letter.size, letter.resolution_u = text,'CENTER',size,2
    letter.materials.append(g.materials['white'])
    obj = bpy.data.objects.new(name,letter)
    g.collection.objects.link(obj)
    obj.location = world(u,.093,z)
    obj.rotation_euler = Matrix((-AXIS,UP,OUTWARD)).transposed().to_euler()
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj.select_set(False)
    return obj


def build_geometry():
    g = RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    palette(g)
    entry_parts(g)
    for vertices, _ in g.batches.values():
        vertices[:] = [tuple(world(*vertex)) for vertex in vertices]
    labels = []
    for values in (('plaque_lse','LSE',.185,1.700,.020),
                   ('plaque_first_line','1 Portsmouth',.127,1.640,.023),
                   ('plaque_second_line','Street',.162,1.606,.023)):
        labels.append(plaque_label(g,*values))
    objects = [*g.finish(),*labels]
    for obj in objects:
        obj['buildingCode'] = 'POR'
    for name in ARCHIVED:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj,True)
    update_scene()
    return objects


def verify_fit():
    def tree(role):
        return ray_tree(bpy.data.objects[PREFIX+role])
    centre = (OPENING_LEFT+OPENING_RIGHT)/2
    frame = tree('painted_reveal_closers')
    origin = world(centre,DOOR_DEPTH,1.244)
    width = sum(frame.ray_cast(origin,direction,.6)[3] for direction in (AXIS,-AXIS))
    assert isclose(width,.76,abs_tol=.00002)
    paving, step = ray_tree(bpy.data.objects[PAVING]), tree('worn_limestone_step')
    for x in (.405,.62,.91,1.061):
        street,road_normal,_,_ = paving.ray_cast(world(x,.234,.28),-UP,.37)
        sill,step_normal,_,_ = step.ray_cast(world(x,.09,.29),-UP,.28)
        assert street and sill and min(road_normal.z,step_normal.z)>.99
        assert isclose(sill.z-street.z,RISE,abs_tol=.00003)
        assert step.ray_cast(world(x,.202,.28),-UP,.37)[0] is None
    leaf = tree('olive_timber_door')
    assert leaf.ray_cast(world(centre,.30,SILL_Z+.002),-OUTWARD,.5)[0] is None
    assert leaf.ray_cast(world(centre,.30,SILL_Z+.022),-OUTWARD,.5)[0] is not None
    reader = tree('card_reader')
    assert reader.ray_cast(world(.315,.30,STREET_Z+1.30),-OUTWARD,.5)[0] is not None
    assert not bpy.data.objects[GLAZING].hide_render
    objects = [o for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(PREFIX)]
    triangles = 0
    for obj in objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        assert all(n.type!='TEX_IMAGE' for m in obj.data.materials for n in m.node_tree.nodes)
    assert triangles < 1000, triangles
    return {'openingMetres':round(width,5),'stepRiseMetres':RISE,'cardReaderMetres':1.30,
            'stepToPavingProbes':4,'triangles':triangles,'imageTextures':0}


def gallery():
    def web(local):
        p = world(*local)
        return [p.x,p.z,-p.y]
    views = (
        ('por-sheffield-access-entrance','Sheffield Street门牌、踏步与木门',
         (1.06,3.79,1.76),(.758,.045,1.236),44),
        ('por-entrance-stone-step','Portsmouth Street 1号门槛与街面',
         (2.13,3.44,1.84),(.83,.24,.64),46),
    )
    return [{'code':'POR','name':name,'label':label,'context':True,
             'view':{'position':web(position),'target':web(target),'fov':fov}}
            for name,label,position,target,fov in views]


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    source, hashes = source_hashes(('street-door.jpg','street-entrance.jpg'))
    measures = source['measurements']
    assert isclose(OPENING_RIGHT-OPENING_LEFT,measures['streetDoorOpeningMetres'])
    assert RISE==measures['streetStepMetres']
    assert measures['streetCardReaderMetres']==1.30
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    baseline_materials = set(bpy.data.materials.keys())
    objects = build_geometry()
    fit = verify_fit()
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    mats = {m.name:material_fingerprint(m) for obj in objects for m in obj.data.materials}
    script = Path(__file__)
    hashes[script.relative_to(ROOT).as_posix()] = sha(script)
    write(OUT/'audit.json',{
        'version':338,'building':'POR','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in objects],'archivedObjects':list(ARCHIVED),'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{name:state for name,state in mats.items() if name not in baseline_materials},
        'reusedMaterialGraphs':{name:state for name,state in mats.items() if name in baseline_materials},
        'sourceHashes':hashes,'sources':[{'url':source['guide']}],'fit':fit,'gallerySuggestions':gallery(),
        'scope':'Surveyed 0.76 m side-door opening, 0.15 m stone step and 1.30 m card reader at 1 Portsmouth Street.',
    })
    print(fit,flush=True)


def review():
    claim=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and sha(COMPONENT)==claim['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    with bpy.data.libraries.load(str(COMPONENT)) as (_,incoming):
        incoming.objects=claim['addedObjects']
    for obj in incoming.objects:
        for index,name in enumerate(claim['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index]=bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
    for name in ARCHIVED:
        obj=bpy.data.objects[name]
        obj.hide_render=True
        set_layer_hidden(obj,True)
    update_scene()
    for obj in incoming.objects:
        assert object_fingerprint(obj)==claim['addedFingerprints'][obj.name], obj.name
    assert verify_fit()==claim['fit']
    views=render_views(bpy.context.scene,claim['gallerySuggestions'],OUT)
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':claim['componentSha256'],'fit':claim['fit'],'views':views,
    })


if __name__=='__main__':
    build()
