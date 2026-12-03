import bmesh
import bpy
import math
import random
from mathutils import Vector

import pitlib as L


def _grid_island(bm, uv_layer, S, ua, ub, va, vb, du, dv, off):
    nu = max(1, int(math.ceil((ub - ua) / du)))
    nv = max(1, int(math.ceil((vb - va) / dv)))
    vs = []
    for j in range(nv + 1):
        row = []
        for i in range(nu + 1):
            u = ua + (ub - ua) * i / nu
            v = va + (vb - va) * j / nv
            p, n = S(u, v)
            row.append((bm.verts.new(p + n * off), u, v))
        vs.append(row)
    for j in range(nv):
        for i in range(nu):
            q = (vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i])
            f = bm.faces.new([x[0] for x in q])
            for lp, x in zip(f.loops, q):
                lp[uv_layer].uv = (x[1] * .5, x[2] * .5)


def riveted_surface(name, col, S, urange, vrange, plate=(1.0, 1.2), gap=.004, stagger=True, proud=.004,
                    thick=.012, rivet_pitch=.15, rivet_inset=.035, double_h=True, ribs=(), rib_size=(.09, .07, .01),
                    mat=None, backing_mat=None, seed=1, du=.25, dv=.4, rivet_scale=1.0, holes=(), missing=.02,
                    rivets=True):
    rnd = random.Random(seed)
    u0, u1 = urange
    v0, v1 = vrange
    pw, ph = plate

    def in_hole(u, v, pad=0.):
        return any(a - pad < u < b + pad and c - pad < v < d + pad for a, b, c, d in holes)

    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    rpts, rrot, rscl = [], [], []

    def add_rivet(u, v, lift=0.):
        if in_hole(u, v, .02) or rnd.random() < missing:
            return
        p, n = S(u, v)
        rpts.append(p + n * lift)
        rpts_n = n.normalized()
        q = rpts_n.to_track_quat('Z', 'Y')
        e = q.to_euler('XYZ')
        rrot.append((e.x, e.y, e.z + rnd.uniform(0, 6.28)) if abs(rpts_n.z) > .99 else (e.x, e.y, e.z))
        rscl.append(rivet_scale * rnd.uniform(.93, 1.07))

    row = 0
    v = v0
    while v < v1 - 1e-6:
        vb = min(v + ph, v1)
        shift = (pw * .5 if (stagger and row % 2) else 0.)
        u = u0 - shift
        k = 0
        while u < u1 - 1e-6:
            ua, ub = max(u, u0), min(u + pw, u1)
            if ub - ua > .05:
                cu, cv = (ua + ub) / 2, (v + vb) / 2
                if not in_hole(cu, cv) and not any(
                        in_hole(a, b) for a in (ua + .01, ub - .01) for b in (v + .01, vb - .01)):
                    off = proud if (k + row) % 2 else 0.
                    _grid_island(bm, uvl, S, ua + gap / 2, ub - gap / 2, v + gap / 2, vb - gap / 2, du, dv, off)
                    if rivets:
                        lift = off
                        n_u = max(1, int(round((ub - ua) / rivet_pitch)))
                        for i in range(n_u):
                            uu = ua + (i + .5) * (ub - ua) / n_u
                            add_rivet(uu, v + rivet_inset, lift)
                            add_rivet(uu, vb - rivet_inset, lift)
                            if double_h:
                                add_rivet(uu + (ub - ua) / n_u * .5 if i < n_u - 1 else uu, v + rivet_inset * 2.1, lift)
                        n_v = max(1, int(round((vb - v - 2 * rivet_inset) / rivet_pitch)))
                        for j in range(n_v):
                            vv = v + rivet_inset + (j + .5) * (vb - v - 2 * rivet_inset) / n_v
                            add_rivet(ua + rivet_inset, vv, lift)
                            add_rivet(ub - rivet_inset, vv, lift)
                elif not in_hole(cu, cv):
                    for a, b, c, d in holes:
                        parts = [(ua, ub, v, max(v, c)), (ua, ub, min(vb, d), vb),
                                 (ua, max(ua, a), max(v, c), min(vb, d)), (min(ub, b), ub, max(v, c), min(vb, d))]
                        for pa, pb, pc, pd in parts:
                            if pb - pa > .03 and pd - pc > .03:
                                _grid_island(bm, uvl, S, pa + gap / 2, pb - gap / 2, pc + gap / 2, pd - gap / 2, du, dv, 0.)
                                if rivets:
                                    n_u = max(1, int(round((pb - pa) / rivet_pitch)))
                                    for i in range(n_u):
                                        uu = pa + (i + .5) * (pb - pa) / n_u
                                        add_rivet(uu, pc + rivet_inset)
                                        add_rivet(uu, pd - rivet_inset)
                        break
            u += pw
            k += 1
        v = vb
        row += 1

    me = bpy.data.meshes.new(name + "_plates")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    plates = L.mesh_object(name + "_plates", me, col)
    sol = plates.modifiers.new("thick", 'SOLIDIFY')
    sol.thickness, sol.offset = thick, -1.0
    sol.use_even_offset = True
    L.bevel_mod(plates, width=.0025, segments=2, angle=50)
    if mat:
        L.assign(plates, mat)
    out = [plates]

    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    _grid_island(bm, uvl, S, u0, u1, v0, v1, max(du, .5), max(dv, 1.0), -thick - .004)
    if holes:
        for f in list(bm.faces):
            c = f.calc_center_median()
            uvs = [lp[uvl].uv for lp in f.loops]
            cu = sum(x.x for x in uvs) / len(uvs) * 2
            cv = sum(x.y for x in uvs) / len(uvs) * 2
            if in_hole(cu, cv, .2):
                bm.faces.remove(f)
    me = bpy.data.meshes.new(name + "_backing")
    bm.to_mesh(me)
    bm.free()
    back = L.mesh_object(name + "_backing", me, col)
    L.assign(back, backing_mat or L.mat_simple("seam_black", (.008, .008, .008), rough=.9))
    out.append(back)

    if ribs:
        fw, ww, t = rib_size
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        for vr in ribs:
            n_u = max(2, int(math.ceil((u1 - u0) / du)))
            prof = [(-fw / 2, 0), (fw / 2, 0), (fw / 2, ww), (fw / 2 - t, ww), (fw / 2 - t, t), (-fw / 2, t)]
            rings = []
            for i in range(n_u + 1):
                u = u0 + (u1 - u0) * i / n_u
                if in_hole(u, vr, .05):
                    rings.append(None)
                    continue
                p, n = S(u, vr)
                pu, _ = S(u, vr + .01)
                tv = (pu - p).normalized()
                rings.append([bm.verts.new(p + tv * a + n * b) for a, b in prof])
            for i in range(n_u):
                ra, rb = rings[i], rings[i + 1]
                if ra is None or rb is None:
                    continue
                for k in range(len(prof)):
                    k2 = (k + 1) % len(prof)
                    bm.faces.new((ra[k], ra[k2], rb[k2], rb[k]))
            for r in (rings[0], rings[-1]):
                if r:
                    try:
                        bm.faces.new(r)
                    except ValueError:
                        pass
            if rivets:
                n_r = int((u1 - u0) / (rivet_pitch * 1.3))
                for i in range(n_r):
                    uu = u0 + (i + .5) * (u1 - u0) / n_r
                    p, n = S(uu, vr - fw * .2)
                    if not in_hole(uu, vr, .05):
                        add_rivet(uu, vr - fw * .22, t)
        me = bpy.data.meshes.new(name + "_ribs")
        bm.to_mesh(me)
        bm.free()
        rib = L.mesh_object(name + "_ribs", me, col)
        L.bevel_mod(rib, width=.002, segments=1, angle=60)
        if mat:
            L.assign(rib, mat)
        out.append(rib)

    if rpts:
        src = bpy.data.objects.get("rivet_src")
        if src is None:
            src = bpy.data.objects.new("rivet_src", L.rivet_mesh())
            protos = L.collection("PROTOS")
            protos.objects.link(src)
            protos.hide_render = True
            if mat:
                L.assign(src, mat)
        g = L.gn_instancer("inst_rivet", src)
        out.append(L.point_cloud_object(name + "_rivets", col, rpts, rrot, rscl, group=g))
    return out


def plane_surface(origin, udir, vdir):
    o, a, b = Vector(origin), Vector(udir).normalized(), Vector(vdir).normalized()
    n = a.cross(b).normalized()
    return lambda u, v: (o + a * u + b * v, n)


def cylinder_inside(R, z0=0.):
    def S(u, v):
        a = u / R
        d = Vector((math.cos(a), math.sin(a), 0))
        return (d * R + Vector((0, 0, z0 + v)), -d)
    return S


def cylinder_outside(R, z0=0.):
    def S(u, v):
        a = -u / R
        d = Vector((math.cos(a), math.sin(a), 0))
        return (d * R + Vector((0, 0, z0 + v)), d)
    return S
