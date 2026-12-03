import math
import random

import bmesh
import bpy
from mathutils import Vector, Matrix, noise

import pitlib as L


def _shell(bm, r, thick, cut, squash=1.0):
    res = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=r)
    for v in res['verts']:
        v.co.z *= squash
        if v.co.z > 0:
            v.co.z *= 1.15
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, cut * r),
                           plane_no=(0, 0, -1), clear_inner=True)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick)


def _slab(bm, sx, sy, sz):
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)


def _limb(bm, ln, r0, r1):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=r0, radius2=r1, depth=ln)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > ln * .5],
                              cuts=6)
    for v in bm.verts:
        t = (v.co.z / ln) + .5
        s = 1 + .18 * math.sin(math.pi * t) ** 2
        v.co.x *= s
        v.co.y *= s


def _vessel(bm, r, h, thick):
    prof = [(r * .55, 0), (r * .9, h * .15), (r, h * .45), (r * .75, h * .8), (r * .45, h * .92), (r * .5, h)]
    seg = 28
    rings = []
    for (pr, pz) in prof:
        rings.append([bm.verts.new((pr * math.cos(2 * math.pi * i / seg), pr * math.sin(2 * math.pi * i / seg), pz))
                      for i in range(seg)])
    for j in range(len(rings) - 1):
        for i in range(seg):
            bm.faces.new((rings[j][i], rings[j][(i + 1) % seg], rings[j + 1][(i + 1) % seg], rings[j + 1][i]))
    bm.faces.new(list(reversed(rings[0])))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick)


def _plate(bm, r, thick):
    res = bmesh.ops.create_circle(bm, cap_ends=True, segments=40, radius=r)
    f = [f for f in bm.faces][0]
    ins = bmesh.ops.inset_region(bm, faces=[f], thickness=r * .25, depth=-r * .06)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=thick)


def _fracture(bm, rnd, cuts):
    for _ in range(cuts):
        if len(bm.verts) < 8:
            break
        co = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        co += Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * .15 * _size(bm)
        no = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no,
                                     clear_outer=True)
        edges = [e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            try:
                fill = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
                caps = fill['faces']
            except Exception:
                caps = []
            if caps:
                tri = bmesh.ops.triangulate(bm, faces=caps)
                caps = tri['faces']
                pk = bmesh.ops.poke(bm, faces=caps)
                sz = _size(bm)
                for v in pk['verts']:
                    n = noise.noise(v.co * 40.0 / max(sz, .05))
                    v.co += no * (.012 * sz + .006 * sz * n)


def _size(bm):
    xs = [v.co for v in bm.verts]
    if not xs:
        return .1
    mn = Vector((min(v.x for v in xs), min(v.y for v in xs), min(v.z for v in xs)))
    mx = Vector((max(v.x for v in xs), max(v.y for v in xs), max(v.z for v in xs)))
    return (mx - mn).length


def make_fragments(col, n=48, seed=7, mats=None):
    rnd = random.Random(seed)
    mats = mats or [L.mat_porcelain("frag_porcelain", base=.80, crack_density=1.2, chip=1.0, dirt=1.0, scale=.6),
                    L.mat_porcelain("frag_porcelain_dirty", base=.62, crack_density=1.5, chip=1.3, dirt=1.6, scale=.6)]
    out = []
    kinds = ["shell", "shell", "slab", "limb", "limb", "vessel", "plate", "slab"]
    for i in range(n):
        kind = kinds[i % len(kinds)]
        bm = bmesh.new()
        if kind == "shell":
            r = rnd.uniform(.08, .2)
            _shell(bm, r, thick=rnd.uniform(.008, .016), cut=rnd.uniform(-.5, .3), squash=rnd.uniform(.8, 1.1))
            cuts = rnd.randint(1, 2)
        elif kind == "slab":
            _slab(bm, rnd.uniform(.12, .4), rnd.uniform(.08, .3), rnd.uniform(.02, .06))
            cuts = rnd.randint(1, 3)
        elif kind == "limb":
            ln = rnd.uniform(.18, .45)
            _limb(bm, ln, rnd.uniform(.025, .05), rnd.uniform(.015, .035))
            cuts = rnd.randint(0, 1)
        elif kind == "vessel":
            _vessel(bm, rnd.uniform(.06, .14), rnd.uniform(.15, .35), rnd.uniform(.006, .012))
            cuts = rnd.randint(1, 2)
        else:
            _plate(bm, rnd.uniform(.08, .18), rnd.uniform(.006, .01))
            cuts = rnd.randint(1, 2)
        _fracture(bm, rnd, cuts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        c = sum((v.co for v in bm.verts), Vector()) / max(len(bm.verts), 1)
        for v in bm.verts:
            v.co -= c
        me = bpy.data.meshes.new("frag_%02d" % i)
        bm.to_mesh(me)
        bm.free()
        if len(me.vertices) < 4:
            bpy.data.meshes.remove(me)
            continue
        me.shade_smooth()
        try:
            me.set_sharp_from_angle(angle=math.radians(38))
        except AttributeError:
            pass
        ob = L.mesh_object("frag_%02d" % i, me, col)
        ob.data.materials.append(mats[0] if rnd.random() < .75 else mats[1])
        L.bevel_mod(ob, .0012, 1, 50)
        ob["kind"] = kind
        out.append(ob)
    return out
