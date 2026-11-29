"""Rebuild the OLD entrance mat as the photographed dark panels and metal grilles."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_ckk_entrance291 import tree
from refine_old_houghton_stone293 import BASE_SHA, NATIVE, SURVEY, open_source
from review_old_houghton286 import review_scene

OUT = NATIVE / "old-foyer-mat293"
OWNER = "OLD_MAIN_FOYER174"
SOURCE = "OLD196_FOYER_entrance_mat"
FLOOR = "OLD196_FOYER_lower_limestone_floor"
NAME = "OLD293_FOYER_mat_panels_and_recessed_grilles"
PHOTO = "data/collections/old-houghton-approach-2026/foyer-mat-and-steps-survey.jpg"
FRAME_NAMES = ("OLD174_foyer_dark", "OLD174_foyer_steel")
PANEL_RANGES = ((.00, .28), (.40, .65), (.77, 1.00))
GRILLE_RANGES = ((.28, .40), (.65, .77))
RAILS = 15
UP = Vector((0, 0, 1))


def extent(obj):
    return tuple((min(v.co[i] for v in obj.data.vertices),
                  max(v.co[i] for v in obj.data.vertices)) for i in range(3))


def make_mat():
    old = bpy.data.objects[SOURCE]
    assert old.type == 'MESH' and len(old.data.polygons) == 6 and old.parent is None
    assert {c.name for c in old.users_collection} == {OWNER}, old.name
    (left, right), (near, far), (bottom, top) = extent(old)
    assert 4.0 < right-left < 4.5 and 2.0 < far-near < 2.3 and .005 < top-bottom < .008
    points, faces, slots = [], [], []

    def box(x0, x1, y0, y1, z0, z1, slot):
        start = len(points)
        points.extend((x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1))
        faces.extend(tuple(start+i for i in face) for face in (
            (0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)))
        slots.extend([slot] * 6)

    def depth(fraction):
        return near + (far-near)*fraction

    tray = top-.0037
    box(left, right, near, far, bottom, tray, 1)
    for start, end in PANEL_RANGES:
        box(left+.014, right-.014, depth(start), depth(end), tray, top, 0)
    for x0,x1 in ((left,left+.014),(right-.014,right)):
        box(x0,x1,near,far,tray,top,2)
    for start, end in GRILLE_RANGES:
        width=(depth(end)-depth(start))/RAILS
        for i in range(RAILS):
            line=depth(start)+width*(i+.5)
            box(left+.014, right-.014, line-.0033, line+.0033, tray, top, 2)
    mesh = bpy.data.meshes.new(NAME)
    mesh.from_pydata(points, [], faces)
    for mat in (old.data.materials[0], *(bpy.data.materials[n] for n in FRAME_NAMES)):
        mesh.materials.append(mat)
    uv = mesh.uv_layers.new(name="MatMetres")
    for face, slot in zip(mesh.polygons, slots):
        face.material_index = slot
        for i in face.loop_indices:
            p = mesh.vertices[mesh.loops[i].vertex_index].co
            uv.data[i].uv = (p.x,p.y)
    mesh.update()
    obj = bpy.data.objects.new(NAME, mesh)
    obj.matrix_world = old.matrix_world.copy()
    obj["originalObject"] = SOURCE
    obj["destinationCollection"] = OWNER
    obj["webGeometrySource"] = old.get("webGeometrySource", SOURCE)
    bpy.data.collections[OWNER].objects.link(obj)
    return obj


def verify_fit():
    old, new, floor = (bpy.data.objects[n] for n in (SOURCE, NAME, FLOOR))
    assert new.matrix_world == old.matrix_world and extent(old) == extent(new)
    (left, right), (near, far), (bottom, top) = extent(old)
    position = old.matrix_world @ Vector((0,0,0))
    direction = (old.matrix_world @ Vector((0,0,1)) - position).normalized()
    assert direction.dot(UP) > .9999
    tray = tree(new)
    support = tree(floor)
    panels, slats, gaps = 0, 0, 0
    for dx in (.15,.5,.85):
        x = left+(right-left)*dx
        for start,end in PANEL_RANGES:
            y = near + (far-near)*(start+end)/2
            p = old.matrix_world @ Vector((x,y,top+.05))
            hit, _, i, dist = tray.ray_cast(p,-UP,.1)
            assert hit is not None and abs(dist-.05) < .00002 and new.data.polygons[i].material_index == 0
            below, _, _, clearance=support.ray_cast(p, -UP, .12)
            assert below is not None and abs(clearance-(top+.05-bottom)) < .002
            panels+=1
        for start,end in GRILLE_RANGES:
            pitch=(far-near)*(end-start)/RAILS
            for step in (1, 7, 13):
                line=near+(far-near)*start+pitch*(step+.5)
                p=old.matrix_world @ Vector((x,line,top+.05))
                hit, _, i, _=tray.ray_cast(p,-UP,.1)
                assert hit is not None and new.data.polygons[i].material_index == 2
                slats+=1
                p=old.matrix_world @ Vector((x,line+pitch/2,top+.05))
                hit, _, i, dist=tray.ray_cast(p,-UP,.1)
                assert hit is not None and abs(dist-.0537)<.000025 and new.data.polygons[i].material_index == 1
                gaps+=1
    return {"darkPanels":3,"grilleBands":2,"steelRails":2*RAILS,"panelAndFloorSamples":panels,
            "railHitSamples":slats,"recessedGapSamples":gaps,"originalMatOutlineAndTopHeightPreserved":True}


def build():
    open_source()
    OUT.mkdir(parents=True,exist_ok=True)
    component=OUT / "component.blend"
    assert not component.exists()
    obj=make_mat()
    bpy.context.view_layer.update()
    fit=verify_fit()
    bpy.data.libraries.write(str(component), {obj}, fake_user=True,compress=True)
    write(OUT / "audit.json", {"version":293,"building":"OLD","destinationCollection":OWNER,
        "baselineSha256":BASE_SHA,"componentPath":str(component.relative_to(ROOT)),"componentSha256":sha(component),
        "sourcePage":SURVEY,"sourceHashes":{PHOTO:sha(ROOT/PHOTO)},"photoCaptureDate":None,"changedObjects":[],
        "addedObjects":[NAME],"archivedObjects":[SOURCE],"addedFingerprints":{NAME:object_fingerprint(obj)},
        "replacementMaterialBindings":{NAME:[m.name for m in obj.data.materials]},"webGeometrySources":{NAME:obj["webGeometrySource"]},
        "scope":"Three dark mat sections and two recessed steel grilles within the retained foyer mat footprint. Rail spacing and finishes are visual estimates; room registration, stairs, floor and lighting retained.","fit":fit})
    print("OLD293_FOYER_MAT_SAVED",fit,flush=True)


def review():
    open_source()
    audit=read(OUT/"audit.json")
    path=ROOT/audit["componentPath"]
    assert sha(path)==audit["componentSha256"]
    old=bpy.data.objects[SOURCE]
    collection=bpy.data.collections[OWNER]
    scene=review_scene(collection,{"frame":{"right":[1,0,0],"outward":[0,-1,0]}})
    (_, _),(near,far),_=extent(old)
    center=(near+far)/2
    focus=old.matrix_world @ Vector((0,center+.52,1.15))
    scene.camera.location=old.matrix_world @ Vector((-3.65,center-5.35,4.83))
    scene.camera.rotation_euler=(focus-scene.camera.location).to_track_quat('-Z','Y').to_euler()
    scene.camera.data.ortho_scale=7.8
    scene.render.resolution_x,scene.render.resolution_y=960,720

    def capture(label):
        target=OUT/f"{label}-foyer-mat.png"
        scene.render.filepath=str(target)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        return str(target.relative_to(ROOT)),sha(target)

    before=capture("before")
    with bpy.data.libraries.load(str(path),link=False) as (available,selected):
        assert NAME in available.objects
        selected.objects=[NAME]
    obj=selected.objects[0]
    for i,name in enumerate(audit["replacementMaterialBindings"][NAME]):
        obj.data.materials[i]=bpy.data.materials[name]
    collection.objects.link(obj)
    old.hide_render=True
    old.hide_set(True)
    bpy.context.view_layer.update()
    assert object_fingerprint(obj)==audit["addedFingerprints"][NAME] and verify_fit()==audit["fit"]
    after=capture("after")
    write(OUT/"fresh-process-verification.json",{"status":"passed-old-foyer-grilles","freshBlenderProcess":True,
        "baselineSha256":BASE_SHA,"componentSha256":sha(path),"fit":audit["fit"],"views":dict((before,after))})


if __name__=="__main__":
    build()
