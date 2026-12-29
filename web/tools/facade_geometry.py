"""Shared metric facade primitives for the local Blender study builders."""
import math
import bmesh
import bpy
from mathutils import Matrix, Vector

materials = {}


def exterior_finish(role, linear, roughness, metallic=0, *, prefix):
    mat = bpy.data.materials.new(prefix + role)
    mat.use_nodes = True
    mat.diffuse_color = (*linear, 1)
    inputs = mat.node_tree.nodes['Principled BSDF'].inputs
    inputs['Base Color'].default_value = mat.diffuse_color
    inputs['Roughness'].default_value = roughness
    inputs['Metallic'].default_value = metallic
    return mat


def raised_letters(g, role, line, x, d, z, width, height):
    # Bake Blender's built-in outlines as small raised metal faces.
    curve = bpy.data.curves.new('Sign lettering', 'FONT')
    curve.body = line
    curve.space_character = 1.12
    curve.resolution_u = 3
    curve.extrude = .027
    obj = bpy.data.objects.new('Typesetting', curve)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    outlines = obj.to_mesh()
    try:
        # Join the cap and side rings before the solid is audited.
        joined = bmesh.new()
        joined.from_mesh(outlines)
        bmesh.ops.remove_doubles(joined, verts=list(joined.verts), dist=1e-5)
        joined.to_mesh(outlines)
        joined.free()
        pts = [v.co for v in outlines.vertices]
        a, b = [min(p[i] for p in pts) for i in (0, 1)]
        w, h = max(p.x for p in pts)-a, max(p.y for p in pts)-b
        g.solid(role, [(x+width*((p.x-a)/w-.5), d+p.z*height, z+height*((p.y-b)/h-.5)) for p in pts],
                [tuple(f.vertices) for f in outlines.polygons])
    finally:
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)


class ExteriorMesh:
    """Each feature has one indexed mesh with closed solids and named finishes."""
    def __init__(self, project, prefix):
        self.project = project
        self.prefix = prefix
        self.vertices, self.faces, self.roles, self.smooth = [], [], [], []

    def solid(self, material, verts, faces, rounded=False):
        offset = len(self.vertices)
        self.vertices.extend(self.project(point) for point in verts)
        for face in faces:
            self.faces.append(tuple(offset + i for i in face))
            self.roles.append(material)
            self.smooth.append(rounded and len(face) <= 4)

    def loft(self, role, rings, rounded=False):
        size = len(rings[0])
        count = size * (len(rings) - 1)
        faces = [tuple(reversed(range(size))), tuple(range(count, count + size))]
        for start in range(0, count, size):
            for i in range(size):
                a, b = start + i, start + (i + 1) % size
                faces.append((a, b, b + size, a + size))
        self.solid(role, [v for row in rings for v in row], faces, rounded)

    def block(self, role, x0, x1, d0, d1, z0, z1, high_end=None):
        self.loft(role, [[(x, d0, z0), (x, d1, z0), (x, d1, z), (x, d0, z)]
                         for x, z in [(x0, z1), (x1, z1 if high_end is None else high_end)]])

    def pipe(self, role, path, radius, sides=6):
        points = list(map(Vector, path))
        rings = []
        for i, point in enumerate(points):
            axis = (points[min(len(points) - 1, i + 1)] - points[max(i - 1, 0)]).normalized()
            if i == 0:
                u = axis.cross(Vector((0, 0, 1)) if abs(axis.z) < .96 else Vector((1, 0, 0))).normalized()
            else:
                u = (u - axis * u.dot(axis)).normalized()
            v = axis.cross(u)
            rings.append([point + radius * (u * math.cos(math.tau * j / sides) + v * math.sin(math.tau * j / sides))
                          for j in range(sides)])
        self.loft(role, rings, rounded=True)

    def link(self, name, collection, *, prefix=None):
        prefix = prefix or self.prefix
        mesh = bpy.data.meshes.new(prefix + name)
        mesh.from_pydata(self.vertices, [], self.faces)
        slots = list(dict.fromkeys(self.roles))
        for mat in slots:
            mesh.materials.append(mat)
        for f, material, rounded in zip(mesh.polygons, self.roles, self.smooth, strict=True):
            f.material_index = slots.index(material)
            f.use_smooth = rounded
        normals = bmesh.new()
        normals.from_mesh(mesh)
        assert all(edge.is_manifold for edge in normals.edges)
        bmesh.ops.recalc_face_normals(normals, faces=list(normals.faces))
        normals.to_mesh(mesh)
        normals.free()
        assert not mesh.validate()
        obj = bpy.data.objects.new(prefix + name, mesh)
        collection.objects.link(obj)
        return obj


class Geometry:
    """One mesh per material/component family, with metric face coordinates."""
    def __init__(self, code, name, material):
        self.name = code + '_D5_' + name
        self.collection = bpy.data.collections[code + '_EXTERIOR']
        self.material = materials[material]
        self.vertices, self.faces, self.uvs = [], [], []
        self.parts = 0

    def add(self, vertices, faces):
        start = len(self.vertices)
        self.vertices.extend(vertices)
        for face in faces:
            self.faces.append(tuple(start + i for i in face))
            points = [Vector(vertices[i]) for i in face]
            origin = points[0]
            u = (points[1] - origin).normalized()
            normal = (points[1] - origin).cross(points[-1] - origin).normalized()
            v = normal.cross(u)
            self.uvs.append([((p-origin).dot(u), (p-origin).dot(v)) for p in points])
        self.parts += 1

    def box(self, location, dimensions, angle=0):
        c, s = math.cos(angle), math.sin(angle)
        vertices = []
        for x, y, z in [(-1,-1,-1),(-1,-1,1),(-1,1,-1),(-1,1,1),(1,-1,-1),(1,-1,1),(1,1,-1),(1,1,1)]:
            x, y = x * dimensions[0] / 2, y * dimensions[1] / 2
            vertices.append((location[0]+c*x-s*y, location[1]+s*x+c*y, location[2]+z*dimensions[2]/2))
        self.add(vertices, [(0,4,6,2),(1,3,7,5),(0,1,5,4),(2,6,7,3),(0,2,3,1),(4,5,7,6)])

    def finish(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        layer = mesh.uv_layers.new(name='SurfaceUV')
        for poly, coords in zip(mesh.polygons, self.uvs):
            for index, uv in zip(poly.loop_indices, coords):
                layer.data[index].uv = uv
        mesh.materials.append(self.material)
        obj = bpy.data.objects.new(self.name, mesh)
        self.collection.objects.link(obj)
        obj['component_count'] = self.parts
        obj['scope'] = 'Photographed street character; dimensions and unseen elevations estimated'
        if not any(k in self.name for k in ['glass', 'roof', 'brick']):
            bevel = obj.modifiers.new('Small construction edges', 'BEVEL')
            bevel.width = .012
            bevel.segments = 2
        return obj

class Facade:
    def __init__(self, profile, wall, groups):
        self.profile, self.wall, self.groups = profile, wall, groups
        self.length = wall['length']
        self.u = Vector(((wall['q'][0]-wall['p'][0])/self.length, (wall['q'][1]-wall['p'][1])/self.length))
        self.n = Vector(wall['outward'])
        self.angle = math.atan2(self.u.y, self.u.x)

    def point(self, x, z, depth=0):
        p = self.wall['p']
        return (p[0]+self.u.x*x+self.n.x*depth, p[1]+self.u.y*x+self.n.y*depth, z)

    def group(self, name, material):
        key = name + '_' + material
        if key not in self.groups:
            self.groups[key] = Geometry(self.profile['code'], key, material)
        return self.groups[key]

    def box(self, name, material, x, z, width, height, depth=.25, offset=-.12):
        if width > .001 and height > .001:
            self.group(name, material).box(self.point(x,z,offset), (width,depth,height), self.angle)

    def arch(self, name, material, x, spring, radius, thickness, depth=.3):
        group = self.group(name, material)
        for i in range(24):
            a, b = i*math.pi/24, (i+1)*math.pi/24
            vertices = [self.point(x+r*math.cos(t), spring+r*math.sin(t), d)
                        for d in [-.04,depth] for r,t in [(radius,a),(radius,b),(radius+thickness,b),(radius+thickness,a)]]
            group.add(vertices, [(0,1,2,3),(4,7,6,5),(0,4,5,1),(3,2,6,7),(1,5,6,2),(0,3,7,4)])

    def label(self, body, x, z, size, material='frame', depth=.26):
        curve = bpy.data.curves.new(self.profile['code']+'_D5_sign', 'FONT')
        curve.body, curve.align_x, curve.size, curve.extrude = body, 'CENTER', size, .001
        curve.materials.append(materials[material])
        obj = bpy.data.objects.new(curve.name, curve)
        bpy.data.collections[self.profile['code']+'_EXTERIOR'].objects.link(obj)
        obj.location = self.point(x,z,depth)
        # Text's local right direction must point right when viewed from the street.
        right = Vector((-self.n.y,self.n.x,0))
        obj.rotation_euler = Matrix((right,Vector((0,0,1)),Vector((*self.n,0)))).transposed().to_euler()
