"""Fit the woven Final Sale figures to the accepted Houghton Street fanlight.

The six figure outlines and 62 shelf pieces come from the registered Blender
strips. The folded sheets carry metric UVs so close views resolve the mesh and
a distant pixel receives its area coverage. No reference picture is embedded.
"""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector, geometry
from mathutils.kdtree import KDTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from refine_campus_entrances363 import EntranceEdition, Frontage, build, verify as verify_edition
from refine_old_artwork218 import FIGURES
from refine_old_fanlight289 import ARTWORK, PANE

BASE = ROOT / 'result/blender'
PRIOR = BASE / 'v371-verified'
OUTPUT = BASE / 'v372-verified'
PHOTO = 'data/collections/campus-photo-evidence-2026/'
PROFILE = 'OLD_Houghton_Final_Sale_rear_screen'


def strips(obj):
    """Yield the pairs of edges of each connected ribbon in the original mesh."""
    vertices = obj.data.vertices
    indices = []
    for face in obj.data.polygons:
        a, b, c, d = sorted(face.vertices)
        assert (b, c, d) == (a + 1, a + 2, a + 3)
        if not indices or indices[-1] != a:
            if indices:
                yield np.array([[vertices[i].co, vertices[i + 1].co] for i in indices])
            indices = [a]
        indices.append(c)
    yield np.array([[vertices[i].co, vertices[i + 1].co] for i in indices])


def rings(obj):
    for ribbon in strips(obj):
        line = ribbon.mean(axis=1)
        if len(line) >= 4 and np.linalg.norm(line[0] - line[-1]) < .0001:
            yield line[:-1]


def triangulate(outline, spacing):
    """Insert a staggered grid inside a concave silhouette and keep its edges."""
    points = list(map(tuple, outline))
    x, y = outline.T
    for row, z in enumerate(np.arange(y.min() + spacing / 2, y.max(), spacing)):
        edges = (y < z) != (np.roll(y, 1) < z)
        dx, dy = np.roll(outline, 1, axis=0)[edges].T - outline[edges].T
        ends = np.sort(x[edges] + (z - y[edges]) * dx / dy)
        for a, b in ends.reshape(-1, 2):
            columns = np.arange(a + (.4 + (row % 2) * .4) * spacing, b - spacing * .25, spacing)
            points.extend((v, z) for v in columns)
    vertices, _, faces, *_ = geometry.delaunay_2d_cdt(
        [Vector(p) for p in points], [], [list(range(len(outline)))], 1, .00012, False)
    assert len(faces) and all(len(face) == 3 for face in faces)
    return np.array(vertices), faces


def distances(points, path):
    """Distance in metres to the closest point on an open polyline."""
    segments = np.diff(path, axis=0)
    delta = points[:, None, :] - path[:-1]
    along = (delta * segments).sum(axis=2) / np.maximum((segments ** 2).sum(axis=1), 1e-12)
    offset = delta - segments * along.clip(0, 1)[:, :, None]
    return np.sqrt((offset ** 2).sum(axis=2).min(axis=1))


def registered(x, y):
    # Same calibrated crop and entrance plane as the source outline survey.
    return (-85.226671 + (x - 62) * 5.456511 / 504, 3.576047 + (421 - y) * 3.318954 / 359)


def drape(points, outline, figure):
    margin = distances(points, np.vstack((outline, outline[0])))
    if figure is None:
        return 35.56 + .046 * np.sin(np.minimum(margin / .069, 1) * np.pi / 2)
    x, y, rx, ry = figure['head']
    centre = np.array(registered(x, y))
    radii = np.array([rx * .01083, ry * .00925])
    head = np.sqrt(np.maximum(0, 1 - (((points - centre) / radii) ** 2).sum(axis=1)))
    # Round the body at its hem. A narrow raised lip next to a wider trough
    # catches the high light along the diagonals visible in the March photo.
    length = np.minimum(margin / .11, 1)
    volume = .047 * np.sin(length * np.pi / 2)
    folds = np.zeros(len(points))
    for path in figure['folds']:
        distance = distances(points, np.array([registered(*p) for p in path]))
        lip = .023 * np.exp(-distance / .023) - .012 * np.exp(-((distance - .044) / .028) ** 2)
        folds = np.where(abs(lip) > abs(folds), lip, folds)
    dx, dz = ((points - centre) / radii).T
    hair = np.sin(14 * dx + 2 * dz) * np.clip(2 * dz, 0, 1)
    # The silhouettes turn towards the display. Model the brow and cheek
    # relief only on the visible side of each head.
    facing = -1 if x in (425, 482) else 1
    side = dx * facing
    cheek = np.exp(-((side - .32)**2 + (dz + .24)**2) * 9)
    brow = np.exp(-((side - .56)**2 + (dz - .13)**2) * 18)
    nose = np.exp(-((side - .71)**2 + (dz + .09)**2) * 30)
    face = .045 + .01 * hair + .012 * cheek - .013 * brow + .032 * nose
    return figure['depth'] - .032 + volume + face * head + folds


# Raised hems and overlapping folds visible in the front view. Each sequence is
# a high edge from shoulder or waist to hem, with its maximum width in metres.
PLEATS = [
    [(.19, (131,236), (107,257), ( 91,276)), (-.14, (134,278), (105,311), ( 75,325)),
     (.18, (140,289), (123,321), ( 88,339)), (-.10, (126,341), (110,369), (112,390))],
    [(.13, (201,238), (180,264), (170,293)), (-.09, (202,252), (197,280), (175,302))],
    [(-.11, (233,240), (217,262), (204,284)), (.15, (225,311), (202,331), (190,366))],
    [(-.15, (313,202), (287,225), (264,210)), (.26, (325,191), (304,225), (250,262)),
     (-.11, (309,223), (283,257), (268,317)), (.19, (302,242), (286,288), (272,359)),
     (-.10, (283,268), (264,304), (250,331)), (.13, (306,276), (318,301), (313,316))],
    [(-.15, (386,156), (397,183), (406,196)), (.10, (401,176), (418,184), (432,182)),
     (.26, (437,208), (406,222), (386,254)), (-.16, (438,226), (419,255), (393,274)),
     (.15, (435,235), (425,273), (445,315)), (-.11, (402,238), (395,264), (410,279))],
    [(.18, (492,235), (484,259), (457,275)), (-.14, (492,246), (484,283), (465,301)),
     (-.17, (491,265), (495,291), (514,326)), (.15, (488,296), (469,323), (459,354))],
]


def pleat(guide, size, outline, figure):
    a, b, c = (np.array(registered(*p)) for p in guide)
    t = np.linspace(0, 1, 22)[:, None]
    centre = (1 - t)**2 * a + 2 * t * (1 - t) * b + t**2 * c
    along = (1 - t) * (b - a) + t * (c - b)
    across = np.column_stack((-along[:, 1], along[:, 0]))
    across /= np.linalg.norm(across, axis=1)[:, None]
    taper = np.sin(np.pi * t)**.72
    # The fold turns back sharply at its leading edge and falls gently away.
    section = np.array([-.21, -.085, .0, .14, .51, .79])
    crest = np.array([.01, .048, .057, .043, .022, .005])
    points = centre[:, None, :] + (across * (.055 + taper) * size)[:, None, :] * section[None, :, None]
    points = points.reshape(-1, 2)
    depth = drape(points, outline, figure)
    depth += (.006 + taper * crest).ravel()
    n = len(section)
    faces = []
    for row in range(len(t) - 1):
        for col in range(n - 1):
            i = n * row + col
            for f in [(i, i + n, i + 1), (i + 1, i + n, i + n + 1)]:
                faces.append(f if size > 0 else f[::-1])
    return points, faces, depth


class Fanlight(Frontage):
    code = 'OLD'
    center = (0, 0)
    axis = (.474491328, .88026011)
    handedness = -1
    archive = ARTWORK[:3]
    evidence = {
        PHOTO + 'old-final-sale-2026-03-05.jpg':
            'https://commons.wikimedia.org/wiki/File:Final_Sale,_Old_Building,_LSE_2026-03-05.jpg',
        PHOTO + 'old-houghton-2026-09-21-2848860537-preview.jpg':
            'https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-female-2848860537',
    }
    references = ['https://www.lse.ac.uk/Events/arts-and-music/art-on-campus/art-on-campus']
    limits = ('The March close-up shows the mesh and seams. The September view checks the assembly '
              'at street scale. Pitch, thickness, folds and recess depths are visual estimates. '
              'The six registered silhouettes describe only the visible front of the artwork.')

    def weave(self, key, tint, pitch, width):
        self.finish_material(key, tint, .81)
        mat = self.materials[key]
        mat['webWireGrid'] = True
        mat['webWirePitch'] = pitch
        mat['webWireWidth'] = width
        mat.surface_render_method = 'DITHERED'
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        xy = nodes.new('ShaderNodeSeparateXYZ')
        links.new(nodes.new('ShaderNodeTexCoord').outputs['UV'], xy.inputs[0])
        union = nodes.new('ShaderNodeMath')
        union.operation = 'MAXIMUM'
        for i, step in enumerate(pitch):
            repeat = nodes.new('ShaderNodeMath')
            repeat.operation = 'PINGPONG'
            repeat.inputs[1].default_value = step / 2
            links.new(xy.outputs[i], repeat.inputs[0])
            strand = nodes.new('ShaderNodeMath')
            strand.operation = 'LESS_THAN'
            strand.inputs[1].default_value = width / 2
            links.new(repeat.outputs[0], strand.inputs[0])
            links.new(strand.outputs[0], union.inputs[i])
        links.new(union.outputs[0], nodes['Principled BSDF'].inputs['Alpha'])
        return mat

    def sheet(self, key, profiles, finish, figures=False):
        vertices, faces, weave = [], [], []

        def panel(points, tris, front):
            surface = np.outer(points[:, 0], self.u) + np.outer(front, self.v)
            surface[:, 2] = points[:, 1]
            faces.extend((np.array(tris) + len(vertices)).tolist())
            vertices.extend(surface.tolist())
            # Carry one continuous metric weave across the folds, including
            # diagonal hems. Per-triangle UV origins make the fibres jump.
            uv = points - [-85.23, 3.576]
            uv += np.outer(front - front.min(), [.13, .19])
            weave.extend(uv)

        for index, contour in enumerate(profiles):
            outline = np.column_stack((contour @ self.u, contour[:, 2]))
            points, tris = triangulate(outline, .016 if figures else .027)
            figure = FIGURES[index] if figures else None
            panel(points, tris, drape(points, outline, figure))
            if figures:
                for width, *guide in PLEATS[index]:
                    panel(*pleat(guide, width, outline, figure))
        mesh = bpy.data.meshes.new(self.prefix + key)
        mesh.from_pydata(vertices, [], faces)
        mesh.materials.append(finish)
        mesh.update()
        assert not mesh.validate()
        mesh.polygons.foreach_set('use_smooth', np.ones(len(mesh.polygons), dtype=bool))
        layer = mesh.uv_layers.new(name='SurfaceUV')
        loops = np.array(faces).reshape(-1)
        layer.data.foreach_set('uv', np.asarray(weave, dtype=np.float32)[loops].ravel())
        obj = bpy.data.objects.new(mesh.name, mesh)
        self.collection.objects.link(obj)
        return obj

    def build(self):
        # Shelf strips supply both endpoints and the faces of the uprights.
        # Set the uprights forward so end grain and shelves never coincide.
        self.finish_material('shelves', (.42, .413, .385), .76)
        for beam in strips(bpy.data.objects[self.archive[2]]):
            corners = beam.reshape(-1, 3)
            x, z = corners @ self.u, corners[:, 2]
            upright = np.ptp(x) < np.ptp(z)
            face = 35.555 if upright else 35.538
            self.panel('shelves', min(x), max(x), 35.49, face, min(z), max(z))
        objects = self.finish()
        figures = list(rings(bpy.data.objects[self.archive[0]]))
        products = list(rings(bpy.data.objects[self.archive[1]]))
        assert len(figures) == len(FIGURES) * 2 and len(products) == 62
        fabric = self.weave('folded_mesh', (.495, .484, .458), [.0081, .0066], .0038)
        stock = self.weave('shelf_mesh', (.422, .414, .392), [.0072, .006], .0033)
        objects.append(self.sheet('folded_mesh', figures[::2], fabric, True))
        objects.append(self.sheet('shelf_mesh', products, stock))
        return objects

    def verify_fit(self):
        def span(obj):
            return [p.co.dot(self.v) for p in obj.data.vertices]

        def depth(name):
            obj = bpy.data.objects[name]
            return [(obj.matrix_world @ p.co).dot(self.v) for p in obj.data.vertices]

        screen = max(depth(PROFILE))
        glass = min(depth(PANE))
        baskets = min(depth(ARTWORK[-1]))
        assert screen < min(span(bpy.data.objects[self.prefix + 'shelves']))
        counts, reductions = {}, {}
        for key, count, old in [('folded_mesh', 6, self.archive[0]), ('shelf_mesh', 62, self.archive[1])]:
            obj = bpy.data.objects[self.prefix + key]
            mesh = obj.data
            assert not obj.hide_render and len(mesh.uv_layers) == 1
            assert all(p.normal.dot(self.v) > 0 for p in mesh.polygons)
            assert screen < min(span(obj)) < max(span(obj)) < baskets < glass
            assert mesh.materials[0]['webWireGrid']
            # Each source boundary must still fit its new sheet in elevation.
            originals = list(rings(bpy.data.objects[old]))[::2 if key == 'folded_mesh' else 1]
            assert len(originals) == count
            tree = KDTree(len(mesh.vertices))
            for p in mesh.vertices:
                tree.insert((p.co.dot(self.u), p.co.z, 0), p.index)
            tree.balance()
            error = max(tree.find((p @ self.u, p[2], 0))[2] for edge in originals for p in edge)
            assert error < .0003, error
            counts[key] = dict(silhouettes=count, triangles=len(mesh.loop_triangles), maxOutlineError=error,
                               minimumDepth=min(span(obj)), maximumDepth=max(span(obj)))
            reductions[obj.name] = old
        return dict(sheets=counts, screen=screen, baskets=baskets, glass=glass, lighterReplacements=reductions)


EDITION = EntranceEdition(
    372, PRIOR / 'LSE_campus_detailed_v371.blend',
    '015ae13b69bb4f64ca59e09fe16c3cee8e775fad21c08452c154959088b1eb26',
    PRIOR / 'stage371', OUTPUT / 'LSE_campus_detailed_v372.blend', OUTPUT / 'stage372',
    'Old Building Houghton Street entrance, folded mesh and shelf returns of Final Sale',
    (Fanlight,),
)


def verify():
    verify_edition(EDITION)


if __name__ == '__main__':
    build(EDITION)
