"""Source-constrained folded SAW roof, with explicit approximate controls.

DD sets the longitudinal rise/rise/fall. A bounded transverse ridge is an
estimated continuation supported qualitatively by CC and built roof imagery.
The labelled global apex is never assigned to the visible DD local maximum.
"""
from collections import Counter
from itertools import pairwise

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box, shape


class FoldedRoof:
    def __init__(self, record):
        self.record = record
        self.origin = np.asarray(record['origin'])
        self.axis = np.asarray(record['axis'])
        self.cross = np.asarray(record['crossAxis'])
        self.s = np.asarray(record['longitudinalStations'])
        self.z = np.asarray(record['DDTopHeights'])
        self.t = np.asarray(record['transverseStations'])
        self.dz = np.asarray(record['transverseHeightOffsets'])
        self.thickness = record['thickness']

    def height(self, x, y):
        q = np.array([x, y])-self.origin
        return float(np.interp(q @ self.axis, self.s, self.z)+np.interp(q @ self.cross, self.t, self.dz))

    def local(self, points):
        points = np.asarray(points)-self.origin
        return np.column_stack([points @ self.axis, points @ self.cross])

    def world(self, points):
        points = np.asarray(points)
        return self.origin+points[:, :1]*self.axis+points[:, 1:]*self.cross

    def regions(self, bounds=None):
        """Finite calculation boxes partition the entire supported roof field."""
        bounds = bounds or (-1000., -1000., 1000., 1000.)
        sa, ta, sb, tb = bounds
        ss = sorted({sa, sb, *[float(v) for v in self.s if sa < v < sb]})
        ts = sorted({ta, tb, *[float(v) for v in self.t if ta < v < tb]})
        for i, (a, b) in enumerate(pairwise(ss)):
            for j, (c, d) in enumerate(pairwise(ts)):
                ds = (np.interp(b, self.s, self.z)-np.interp(a, self.s, self.z))/(b-a)
                dt = (np.interp(d, self.t, self.dz)-np.interp(c, self.t, self.dz))/(d-c)
                gradient = ds*self.axis+dt*self.cross
                offset = float(np.interp(a, self.s, self.z)+np.interp(c, self.t, self.dz)-ds*a-dt*c-gradient @ self.origin)
                yield {'id': f'S{i}T{j}', 'limits': [a, c, b, d], 'gradient': gradient.tolist(), 'offset': offset,
                    'polygon': Polygon(self.world([[a,c],[b,c],[b,d],[a,d]]))}

    def facets(self, polygon):
        st = self.local(np.asarray(polygon.envelope.exterior.coords))
        bounds = (*st.min(axis=0)-1., *st.max(axis=0)+1.)
        result = []
        for row in self.regions(bounds):
            area = polygon.intersection(row['polygon'])
            if not area.is_empty and area.area > 1e-8:
                result.append({**row, 'polygon': area})
        return result

    def extra_stations(self, envelope, family):
        """Insert all real fold crossings in source wall/glass parameters."""
        source = envelope.profiles['sixth-occupied']['families'][family]
        ts, xy = np.asarray(source['t']), np.asarray(source['xy'])
        extra = set()
        for i, (a, b) in enumerate(pairwise(xy)):
            for axis, breaks in [(self.axis, self.s), (self.cross, self.t)]:
                qa, qb = (a-self.origin) @ axis, (b-self.origin) @ axis
                if abs(qb-qa) < 1e-10:
                    continue
                for level in breaks:
                    fraction = (level-qa)/(qb-qa)
                    if 1e-8 < fraction < 1-1e-8:
                        extra.add(float(ts[i]+fraction*(ts[i+1]-ts[i])))
        return extra

    def mesh(self, name, polygon, material, geometry):
        """One closed roof solid: shared fold nodes, no internal vertical caps."""
        vertices, faces, mapping = [], [], {}
        def vertex(point):
            key = tuple(np.round(point, 8))
            if key not in mapping:
                mapping[key] = len(vertices)
                vertices.append(list(key))
            return mapping[key]
        top_faces = []
        for facet in self.facets(polygon):
            g, offset = np.asarray(facet['gradient']), facet['offset']
            for part in geometry.polygons(facet['polygon']):
                for triangle in shapely.constrained_delaunay_triangles(part).geoms:
                    if triangle.area < 1e-10:
                        continue
                    xy = np.asarray(triangle.exterior.coords[:-1])
                    if np.cross(xy[1]-xy[0], xy[2]-xy[0]) < 0:
                        xy = xy[::-1]
                    ids = [vertex([*p, float(g @ p+offset)]) for p in xy]
                    top_faces.append(ids)
        # Conform a triangle's collinear edge nodes before making the soffit.
        points = np.asarray(vertices)
        conformed = []
        for triangle in top_faces:
            ring = []
            for ia, ib in zip(triangle, triangle[1:]+triangle[:1]):
                a, b = points[ia], points[ib]
                edge = b-a; length2 = edge @ edge
                f = (points-a) @ edge/length2
                error = np.linalg.norm(points-(a+f[:,None]*edge),axis=1)
                ids = np.where((f > 1e-8)&(f < 1-1e-8)&(error < 1e-7))[0]
                ring.extend([ia, *sorted(ids,key=lambda k:f[k])])
            if len(ring) == 3:
                conformed.append(ring)
            else:
                centre = vertex(np.mean(points[triangle],axis=0))
                conformed.extend([centre,a,b] for a,b in zip(ring,ring[1:]+ring[:1]))
        top_count = len(vertices)
        vertices += [[x,y,z-self.thickness] for x,y,z in vertices.copy()]
        faces += conformed
        faces += [[v+top_count for v in face[::-1]] for face in conformed]
        edges = Counter(tuple(sorted((a,b))) for face in conformed for a,b in zip(face,face[1:]+face[:1]))
        for face in conformed:
            for a,b in zip(face,face[1:]+face[:1]):
                if edges[tuple(sorted((a,b)))] == 1:
                    faces.append([b,a,a+top_count,b+top_count])
        return geometry.clean_mesh({'name':name,'vertices':vertices,'polygons':faces,'materials':[material],'materialIndices':[0]*len(faces)})

    def clip_hardware(self, vertices, faces, geometry):
        """Clip convex source hardware against each exact roof facet prism."""
        if not vertices:
            return []
        st = self.local(np.asarray(vertices)[:,:2])
        lo, hi = st.min(axis=0), st.max(axis=0)
        out = []
        bounds = (*lo-1e-6,*hi+1e-6)
        for row in self.regions(bounds):
            a,c,b,d = row['limits']
            piece = (vertices, faces)
            for axis, level, above in [(self.axis,a,True),(self.axis,b,False),(self.cross,c,True),(self.cross,d,False)]:
                if not piece[0]:
                    break
                piece = geometry.clip_convex_mesh(*piece,[*axis,0],float(level+axis @ self.origin),above)
            if not piece[0]:
                continue
            gradient = row['gradient']
            piece = geometry.clip_convex_mesh(*piece,[-gradient[0],-gradient[1],1],row['offset']-self.thickness,False)
            if piece[1]:
                out.append(piece)
        return out
