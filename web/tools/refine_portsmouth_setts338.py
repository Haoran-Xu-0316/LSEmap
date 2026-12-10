"""Restore the photographed red clay setts at the Portsmouth Street door."""

from math import isclose
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import refine_portsmouth_entrance338 as entry
from build_portsmouth_circulation338 import BASE, BASE_SHA, ROOT, source_hashes
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_plaza_cafe335 import render_views
from refine_portsmouth_exterior207 import material_fingerprint
from refine_portsmouth_facade300 import AXIS, OUTWARD, START, UP, world
from refine_sheffield_realm315 import Surface, spatial_area, split
from refine_sheffield_setts297 import CLAY
from refine_stc_entrance294 import ray_tree

COLLECTION = '00_SITE'
OUT = BASE.parent.parent/'portsmouth-setts338'
COMPONENT = OUT/'component.blend'
PROOF_STATUS = 'passed-portsmouth-setts-reopen'
STONE = 'SITE338_Sheffield_Street_retained_stone'
SETTS = 'SITE338_Portsmouth_doorway_red_setts'
LEFT, RIGHT, BACK, FRONT = .208, 1.200, .188, .814
AREA = (RIGHT-LEFT)*(FRONT-BACK)
Z = entry.STREET_Z
EPSILON = 1e-9


class MetricXY:
    @staticmethod
    def local(point):
        return point


class FacadeCoordinates:
    @staticmethod
    def local(point):
        relative = Vector(point)-START
        return (relative.dot(AXIS), relative.dot(OUTWARD), point[2])


def split_outline(face):
    outside = []
    for dimension,limit,direction in ((0,LEFT,1),(0,RIGHT,-1),(1,BACK,1),(1,FRONT,-1)):
        face,remainder = split(face,dimension,limit,direction)
        if spatial_area(face) <= EPSILON:
            return None,()
        if spatial_area(remainder) > EPSILON:
            outside.append(remainder)
    return face,outside


def rebuild():
    source = bpy.data.objects[entry.PAVING]
    assert source.matrix_world==Matrix.Identity(4) and not source.modifiers
    assert [layer.name for layer in source.data.uv_layers]==['MetricUV']
    stone = Surface(STONE,[material.name for material in source.data.materials])
    for polygon in source.data.polygons:
        points = [tuple(source.data.vertices[index].co) for index in polygon.vertices]
        local = [FacadeCoordinates.local(point) for point in points]
        region,remainder = split_outline(local)
        if region is None:
            stone.face(points,polygon.material_index)
            continue
        assert all(abs(point[2]-Z)<.00001 for point in region)
        for fragment in remainder:
            for index in range(1,len(fragment)-1):
                tri = (fragment[0],fragment[index],fragment[index+1])
                if spatial_area(tri)>EPSILON:
                    stone.face([world(*point) for point in tri],polygon.material_index)
    kept = stone.finish(MetricXY)
    kept.data.normals_split_custom_set_from_vertices([(0,0,1)]*len(kept.data.vertices))
    kept['originalObject'],kept['webGeometrySource']=source.name,source.name
    clay = Surface(SETTS,(CLAY,))
    clay.face([world(x,d,Z) for x,d in ((LEFT,BACK),(RIGHT,BACK),(RIGHT,FRONT),(LEFT,FRONT))],0)
    placed = clay.finish(FacadeCoordinates)
    source.hide_render=True
    set_layer_hidden(source,True)
    update_scene()
    return kept,placed


def verify_fit():
    source,kept,placed = (bpy.data.objects[n] for n in (entry.PAVING,STONE,SETTS))
    area_before = sum(p.area for p in source.data.polygons)
    area_after = sum(p.area for p in kept.data.polygons)
    captured = sum(p.area for p in placed.data.polygons)
    assert isclose(captured,AREA,abs_tol=.00001)
    assert isclose(area_before-area_after,AREA,abs_tol=.015), (area_before-area_after,AREA)
    old,stone,clay = (ray_tree(model) for model in (source,kept,placed))
    for x in (.24,.41,.71,.94,1.16):
        for d in (.209,.39,.61,.779):
            origin = world(x,d,Z+.31)
            point,normal,_,_ = clay.ray_cast(origin,-UP,.50)
            assert point and normal.z>.999 and isclose(point.z,Z,abs_tol=.00001)
            assert stone.ray_cast(origin,-UP,.50)[0] is None
    for x,d in ((.175,.40),(1.245,.55),(.68,.142),(.68,.84)):
        origin = world(x,d,Z+.31)
        prior = old.ray_cast(origin,-UP,.50)[0]
        stable = stone.ray_cast(origin,-UP,.50)[0]
        assert (prior is None)==(stable is None)
        assert prior is None or (prior-stable).length<.00001
        assert clay.ray_cast(origin,-UP,.50)[0] is None
    return {'settsAreaM2':round(captured,4),'flushMetres':Z,'replacementProbes':20,'existingSurfaceProbes':4}


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    source,hashes=source_hashes(('street-entrance.jpg','street-door.jpg'))
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    objects=rebuild()
    fit=verify_fit()
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    script=Path(__file__)
    hashes[script.relative_to(ROOT).as_posix()]=sha(script)
    write(OUT/'audit.json',{
        'version':338,'building':'SITE','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
        'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in objects],'archivedObjects':[entry.PAVING],'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
        'newMaterialGraphs':{},
        'reusedMaterialGraphs':{m.name:material_fingerprint(m) for obj in objects for m in obj.data.materials},
        'sourceHashes':hashes,'sources':[{'url':source['guide']}],
        'scope':'Photo-proportioned red clay paving alongside the surveyed stone step.',
        'fit':fit,'gallerySuggestions':entry.gallery(),
    })
    print(fit,flush=True)


def install_review_component(claim):
    path=ROOT/claim['componentPath']
    assert sha(path)==claim['componentSha256']
    with bpy.data.libraries.load(str(path)) as (_,incoming):
        incoming.objects=claim['addedObjects']
    for obj in incoming.objects:
        for i,name in enumerate(claim['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i]=bpy.data.materials[name]
        bpy.data.collections[claim['destinationCollection']].objects.link(obj)
    for name in claim['archivedObjects']:
        old=bpy.data.objects[name]
        old.hide_render=True
        set_layer_hidden(old,True)
    update_scene()
    assert all(object_fingerprint(obj)==claim['addedFingerprints'][obj.name] for obj in incoming.objects)


def review():
    claim = read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    install_review_component(claim)
    install_review_component(read(entry.OUT/'audit.json'))
    assert verify_fit()==claim['fit']
    views=render_views(bpy.context.scene,claim['gallerySuggestions'],OUT)
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':claim['componentSha256'],'fit':claim['fit'],'views':views,
    })


if __name__=='__main__':
    build()
