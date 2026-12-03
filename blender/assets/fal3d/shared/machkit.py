import math

import bmesh
import bpy
from mathutils import Matrix, Vector

TAU = 2 * math.pi


def frame_axis(axis: str, loc=(0, 0, 0)) -> Matrix:
    v = {"X": (1, 0, 0), "-X": (-1, 0, 0), "Y": (0, 1, 0), "-Y": (0, -1, 0), "Z": (0, 0, 1), "-Z": (0, 0, -1)}[axis]
    q = Vector((0, 0, 1)).rotation_difference(Vector(v))
    return Matrix.Translation(loc) @ q.to_matrix().to_4x4()


def look_along(a: Vector, b: Vector) -> Matrix:
    d = (Vector(b) - Vector(a))
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    return Matrix.Translation(a) @ q.to_matrix().to_4x4()


class Part:

    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.mats = []

    def _mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _tag(self, faces, mat):
        mi = self._mi(mat)
        for f in faces:
            f.material_index = mi

    def lathe(self, profile, mat, segs=96, M=Matrix(), closed=True, a0=0.0, a1=TAU, smooth=True):
        bm = self.bm
        full = abs(a1 - a0 - TAU) < 1e-6
        n = segs if full else segs + 1
        rings = []
        for r, z in profile:
            if r <= 1e-9:
                rings.append([bm.verts.new(M @ Vector((0, 0, z)))])
            else:
                rings.append([bm.verts.new(M @ Vector((r * math.cos(a0 + (a1 - a0) * i / segs),
                                                       r * math.sin(a0 + (a1 - a0) * i / segs), z)))
                              for i in range(n)])
        faces = []
        pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
        for A, B in pairs:
            m = segs if full else segs
            for i in range(m):
                j = (i + 1) % n if full else i + 1
                if len(A) == 1 and len(B) == 1:
                    continue
                if len(A) == 1:
                    vs = [A[0], B[i], B[j]]
                elif len(B) == 1:
                    vs = [A[i], A[j], B[0]]
                else:
                    vs = [A[i], A[j], B[j], B[i]]
                try:
                    faces.append(bm.faces.new(vs))
                except ValueError:
                    pass
        if not full and closed:
            for k in (0, n - 1):
                vs = [ring[0] if len(ring) == 1 else ring[k] for ring in rings]
                vs = list(dict.fromkeys(vs))
                if len(vs) >= 3:
                    try:
                        faces.append(bm.faces.new(vs))
                    except ValueError:
                        pass
        self._tag(faces, mat)
        for f in faces:
            f.smooth = smooth
        return faces

    def cyl(self, r, z0, z1, mat, segs=64, M=Matrix()):
        return self.lathe([(0, z0), (r, z0), (r, z1), (0, z1)], mat, segs, M)

    def tube(self, r_out, r_in, z0, z1, mat, segs=96, M=Matrix()):
        return self.lathe([(r_in, z0), (r_out, z0), (r_out, z1), (r_in, z1)], mat, segs, M)

    def torus(self, R, r, mat, segs=96, rsegs=16, M=Matrix(), a0=0.0, a1=TAU):
        prof = [(R + r * math.cos(TAU * k / rsegs), r * math.sin(TAU * k / rsegs)) for k in range(rsegs)]
        return self.lathe(prof, mat, segs, M, closed=True, a0=a0, a1=a1)

    def box(self, size, mat, M=Matrix()):
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M @ Matrix.Diagonal((*size, 1)))
        faces = list({f for v in r["verts"] for f in v.link_faces})
        self._tag(faces, mat)
        for f in faces:
            f.smooth = True
        return faces

    def sphere(self, r, mat, M=Matrix(), u=24, v=12):
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=u, v_segments=v, radius=r, matrix=M)
        faces = list({f for vv in res["verts"] for f in vv.link_faces})
        self._tag(faces, mat)
        for f in faces:
            f.smooth = True
        return faces

    def extrude2d(self, outline, z0, z1, mat, M=Matrix(), holes=()):
        bm = self.bm
        loops = [outline] + list(holes)
        bot, top, faces = [], [], []
        for lp in loops:
            b = [bm.verts.new(M @ Vector((x, y, z0))) for x, y in lp]
            t = [bm.verts.new(M @ Vector((x, y, z1))) for x, y in lp]
            n = len(lp)
            for i in range(n):
                j = (i + 1) % n
                faces.append(bm.faces.new([b[i], b[j], t[j], t[i]]))
            bot.append(b)
            top.append(t)
        if holes:
            if len(holes) != 1 or len(holes[0]) != len(outline):
                raise ValueError("extrude2d: one hole with as many points as the outline")
            n = len(outline)
            for ring in (bot, top):
                o, h = ring
                for i in range(n):
                    j = (i + 1) % n
                    faces.append(bm.faces.new([o[i], o[j], h[j], h[i]]))
        else:
            faces.append(bm.faces.new(bot[0]))
            faces.append(bm.faces.new(top[0]))
            caps = faces[-2:]
            res = bmesh.ops.triangulate(bm, faces=caps, quad_method="BEAUTY", ngon_method="BEAUTY")
            faces = faces[:-2] + list(res["faces"])
        self._tag(faces, mat)
        for f in faces:
            f.smooth = True
        return faces

    def sweep(self, pts, r, mat, rsegs=12, caps=True):
        bm = self.bm
        rings = []
        prev_n = None
        for k, p in enumerate(pts):
            p = Vector(p)
            t = (Vector(pts[min(k + 1, len(pts) - 1)]) - Vector(pts[max(k - 1, 0)])).normalized()
            if prev_n is None:
                a = Vector((0, 0, 1)) if abs(t.z) < .9 else Vector((1, 0, 0))
                n = t.cross(a).normalized()
            else:
                n = (prev_n - t * prev_n.dot(t)).normalized()
            prev_n = n
            b = t.cross(n)
            rings.append([bm.verts.new(p + r * (math.cos(TAU * i / rsegs) * n + math.sin(TAU * i / rsegs) * b))
                          for i in range(rsegs)])
        faces = []
        for A, B in zip(rings, rings[1:]):
            for i in range(rsegs):
                j = (i + 1) % rsegs
                faces.append(bm.faces.new([A[i], A[j], B[j], B[i]]))
        if caps:
            faces.append(bm.faces.new(list(reversed(rings[0]))))
            faces.append(bm.faces.new(rings[-1]))
        self._tag(faces, mat)
        for f in faces:
            f.smooth = True
        return faces

    def rivet(self, p, n, r, mat, segs=12):
        M = look_along(Vector(p) - Vector(n) * .001, Vector(p) + Vector(n))
        prof = [(0, r * .62)] + [(r * math.sin(a), r * .62 * math.cos(a)) for a in
                                 [k * (math.pi / 2) / 4 for k in range(1, 5)]] + [(0, 0)]
        return self.lathe(prof, mat, segs, M)

    def hexbolt(self, p, n, s, mat, washer=True):
        M = look_along(Vector(p), Vector(p) + Vector(n))
        if washer:
            self.lathe([(s * .35, 0), (s * .95, 0), (s * .95, s * .12), (s * .35, s * .12)], mat, 24, M)
        h = [(s / math.sqrt(3) * math.cos(TAU * k / 6 + math.pi / 6), s / math.sqrt(3) * math.sin(TAU * k / 6 + math.pi / 6))
             for k in range(6)]
        self.extrude2d(h, s * .1, s * .62, mat, M)
        self.cyl(s * .28, s * .6, s * .95, mat, 16, M)

    def obj(self, collection=None, bevel=.004, bevel_segs=3, angle=35.0, merge=0.0):
        me = bpy.data.meshes.new(self.name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        if merge:
            bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=merge)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        me.set_sharp_from_angle(angle=math.radians(angle))
        ob = bpy.data.objects.new(self.name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        if bevel:
            md = ob.modifiers.new("bevel", "BEVEL")
            md.width = bevel
            md.segments = bevel_segs
            md.limit_method = "ANGLE"
            md.angle_limit = math.radians(angle)
            md.harden_normals = True
            md.use_clamp_overlap = True
        return ob


def ring_points(R, n, z=0.0, a0=0.0, M=Matrix()):
    out = []
    for k in range(n):
        a = a0 + TAU * k / n
        p = M @ Vector((R * math.cos(a), R * math.sin(a), z))
        nn = (M.to_3x3() @ Vector((math.cos(a), math.sin(a), 0))).normalized()
        out.append((p, nn, a))
    return out


def sprocket_outline(r_root, r_tip, teeth, samples=None):
    samples = samples or teeth * 16
    pts = []
    for k in range(samples):
        a = TAU * k / samples
        c = math.cos(a * teeth)
        t = min(max((c + .2) / .8, 0.0), 1.0)
        t = t * t * (3 - 2 * t)
        r = r_root + (r_tip - r_root) * t
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def circle2d(r, n, cx=0.0, cy=0.0, a0=0.0):
    return [(cx + r * math.cos(a0 + TAU * k / n), cy + r * math.sin(a0 + TAU * k / n)) for k in range(n)]


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def rubber(name="rubber_hose"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.025, .025, .024, 1)
    b.inputs["Roughness"].default_value = .62
    return m


def paper(name="gauge_face"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.78, .76, .70, 1)
    b.inputs["Roughness"].default_value = .7
    return m
