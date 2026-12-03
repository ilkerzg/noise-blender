import math
import random

import bmesh
from mathutils import Matrix, Vector, noise


class Builder:
    def __init__(self):
        self.bm = bmesh.new()
        self.blk = self.bm.faces.layers.float.new("blk")
        self.brk = self.bm.faces.layers.float.new("brk")

    def faces_of(self, verts):
        fs = set()
        for v in verts:
            fs.update(v.link_faces)
        return fs

    def box(self, M, sx, sy, sz, rnd=None, jitter=0.0, bevel=0.0, segs=2, blk=None, brk=0.0):
        rnd = rnd or random
        r = bmesh.ops.create_cube(self.bm, size=2.0)
        vs = r["verts"]
        for v in vs:
            p = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
            if jitter:
                p += Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * jitter
            v.co = M @ p
        fs = self.faces_of(vs)
        if bevel > 0:
            es = list({e for v in vs for e in v.link_edges})
            res = bmesh.ops.bevel(self.bm, geom=es + vs, offset=bevel, offset_type="OFFSET", segments=segs,
                                  profile=0.55, affect="EDGES", clamp_overlap=True)
            fs |= set(res["faces"])
            fs = {f for f in fs if f.is_valid}
            vs = list({v for f in fs for v in f.verts})
        b = rnd.random() if blk is None else blk
        for f in fs:
            f[self.blk] = b
            f[self.brk] = brk
        return vs, fs

    def cut(self, verts, co, no, rough=0.0, seed=0):
        geom = list(set(verts) | {e for v in verts for e in v.link_edges} | self.faces_of(verts))
        r = bmesh.ops.bisect_plane(self.bm, geom=geom, plane_co=co, plane_no=no, clear_outer=True)
        cut_edges = [e for e in r["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if not cut_edges:
            return []
        f = bmesh.ops.holes_fill(self.bm, edges=cut_edges, sides=0)
        caps = f["faces"]
        blk = next((ff[self.blk] for ff in self.faces_of([v for e in cut_edges for v in e.verts]) if ff not in caps), 0.5)
        for c in caps:
            c[self.brk] = 1.0
            c[self.blk] = blk
        if rough > 0 and caps:
            res = bmesh.ops.triangulate(self.bm, faces=caps)
            caps = res["faces"]
            sub = bmesh.ops.subdivide_edges(self.bm, edges=list({e for c in caps for e in c.edges}), cuts=3,
                                            use_grid_fill=True)
            nv = Vector(no).normalized()
            for v in {v for e in sub["geom_inner"] if isinstance(e, bmesh.types.BMVert) for v in [e]}:
                v.co += nv * rough * (noise.noise(v.co * 4.0 + Vector((seed, 0, 0))) +
                                      0.5 * noise.noise(v.co * 11.0 + Vector((0, seed, 0))))
            for ff in {ff for e in sub["geom"] if isinstance(e, bmesh.types.BMFace) for ff in [e]}:
                ff[self.brk] = 1.0
                ff[self.blk] = blk
        return caps

    def cyl(self, M, r, h, segs=12, cap=True, blk=0.5):
        res = bmesh.ops.create_cone(self.bm, cap_ends=cap, segments=segs, radius1=r, radius2=r, depth=h, matrix=M)
        for f in self.faces_of(res["verts"]):
            f[self.blk] = blk
        return res["verts"]

    def rivet(self, co, nrm, r=0.012):
        M = Matrix.Translation(co) @ Vector(nrm).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=10, v_segments=6, radius=r, matrix=M @ Matrix.Diagonal((1, 1, 0.62, 1)))
        for f in self.faces_of(res["verts"]):
            f[self.blk] = 0.5
        return res["verts"]

    def prism(self, prof, x0, x1, M=Matrix(), segs=1, blk=0.5):
        rings = []
        for i in range(segs + 1):
            x = x0 + (x1 - x0) * i / segs
            rings.append([self.bm.verts.new(M @ Vector((x, y, z))) for (y, z) in prof])
        n = len(prof)
        fs = []
        for a, b in zip(rings, rings[1:]):
            for j in range(n):
                fs.append(self.bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j])))
        fs.append(self.bm.faces.new(list(reversed(rings[0]))))
        fs.append(self.bm.faces.new(rings[-1]))
        for f in fs:
            f[self.blk] = blk
        return rings, fs

    def finish(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        return self.bm


def ashlar_pier(bd, w, d, h, rnd, course=0.45, joint=0.008, top=None, base=Matrix(), plinth=True, bevel=0.018,
                broken=True):
    nc = int(h / course + 0.999)
    z = 0.0
    if plinth:
        pz = 0.5
        bd.box(base @ Matrix.Translation((0, 0, pz * 0.5)), w + 0.12 - joint, d + 0.12 - joint, pz * 0.5 - joint,
               rnd, 0.006, bevel * 1.3)
        z = pz
    k = 0
    while z < h - 0.05:
        ch = course * rnd.uniform(0.9, 1.1)
        along_x = k % 2 == 0
        L = 2 * (w if along_x else d)
        n = max(2, int(L / rnd.uniform(0.62, 0.9) + 0.5))
        cuts = sorted([rnd.uniform(0.25, 0.75) for _ in range(n - 1)])
        cuts = [0.0] + [(i + 1 + (c - 0.5) * 0.6) / n for i, c in enumerate(cuts)] + [1.0]
        for i in range(n):
            a, b = cuts[i], cuts[i + 1]
            u = (a + b) * 0.5 * L - L * 0.5
            hl = (b - a) * L * 0.5 - joint
            cx, cy = (u, 0.0) if along_x else (0.0, u)
            sx, sy = (hl, d - joint) if along_x else (w - joint, hl)
            zc = z + ch * 0.5
            top_here = top(cx, cy) if top else h
            if zc - ch * 0.5 > top_here:
                continue
            if broken and zc + ch * 0.5 > h - 2.5 * course and rnd.random() < 0.08:
                continue
            off = Vector((rnd.uniform(-0.01, 0.01), rnd.uniform(-0.01, 0.01), 0))
            if broken and rnd.random() < 0.06:
                off += Vector((cx, cy, 0)).normalized() * rnd.uniform(0.02, 0.06)
            rot = Matrix.Rotation(rnd.uniform(-0.012, 0.012), 4, "Z")
            M = base @ Matrix.Translation(Vector((cx, cy, zc)) + off) @ rot
            vs, fs = bd.box(M, sx, sy, ch * 0.5 - joint, rnd, 0.007, bevel * rnd.uniform(0.6, 1.5))
            if zc + ch * 0.5 > top_here:
                tz = top_here
                no = Vector((rnd.uniform(-0.5, 0.5), rnd.uniform(-0.5, 0.5), 1)).normalized()
                bd.cut(vs, base @ Vector((cx, cy, tz)), (base.to_3x3() @ no), rough=0.03, seed=rnd.random() * 50)
            elif rnd.random() < 0.18:
                cx2 = Vector((math.copysign(sx, rnd.uniform(-1, 1)), math.copysign(sy, rnd.uniform(-1, 1)),
                              math.copysign(ch * 0.5, rnd.uniform(-1, 1))))
                no = (cx2.normalized() + Vector((rnd.uniform(-.3, .3), rnd.uniform(-.3, .3), rnd.uniform(-.3, .3)))).normalized()
                co = M @ (cx2 * rnd.uniform(0.7, 0.88))
                bd.cut(vs, co, M.to_3x3() @ no, rough=0.015, seed=rnd.random() * 50)
        z += ch
        k += 1
    core_top = min(h, min(top(x, y) for x in (-w, 0, w) for y in (-d, 0, d)) if top else h) - 0.1
    if core_top > 0.6:
        bd.box(base @ Matrix.Translation((0, 0, (0.5 + core_top) * 0.5)), w - 0.03, d - 0.03,
               (core_top - 0.5) * 0.5, rnd, 0.0, 0.0, blk=0.97)


def jagged_top(h0, amp, slope, seed, freq=1.7):
    def f(x, y):
        return h0 - amp * (noise.noise(Vector((x * freq + seed, y * freq, seed * 0.37))) * 0.5 + 0.5) - slope * x
    return f


def arch_ring(bd, rnd, R=2.6, T=0.9, depth=0.55, n=17, keep=lambda a: True, base=Matrix(), joint=0.008,
              bevel=0.02, break_fn=None):
    da = math.pi / n
    for i in range(n):
        a0, a1 = i * da, (i + 1) * da
        am = (a0 + a1) * 0.5
        if not keep(am):
            continue
        g = joint / R
        pts = []
        for a in (a0 + g, a1 - g):
            for r in (R, R + T * rnd.uniform(0.95, 1.05)):
                for y in (-depth + joint, depth - joint):
                    pts.append(Vector((r * math.cos(a), y, r * math.sin(a))))
        M = base
        vs, fs = bd.box(Matrix(), 0.5, 0.5, 0.5, rnd, 0.0, 0.0)
        for v in vs:
            ia = 0 if v.co.x < 0 else 1
            ir = 0 if v.co.z < 0 else 1
            iy = 0 if v.co.y < 0 else 1
            v.co = M @ (pts[ia * 4 + ir * 2 + iy] + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * 0.005)
        es = list({e for v in vs for e in v.link_edges})
        bmesh.ops.bevel(bd.bm, geom=es + vs, offset=bevel, offset_type="OFFSET", segments=2, profile=0.55,
                        affect="EDGES", clamp_overlap=True)
        if break_fn:
            cb = break_fn(am)
            if cb:
                vs2 = [v for v in bd.bm.verts if (M.inverted() @ v.co - Vector((R * math.cos(am), 0, R * math.sin(am)))).length < T + 0.8]
                bd.cut(vs2, M @ cb[0], M.to_3x3() @ cb[1], rough=0.05, seed=i)


def angle_profile(a=0.075, t=0.009, sy=1, sz=1, y0=0.0, z0=0.0):
    p = [(0, 0), (-a, 0), (-a, -t), (-t, -t), (-t, -a), (0, -a)]
    out = [(y0 + sy * y, z0 + sz * z) for (y, z) in p]
    if sy * sz < 0:
        out.reverse()
    return out


def lattice_girder(bd, rnd, L=6.5, H=0.7, W=0.55, M=Matrix(), torn=True, bar=(0.06, 0.01), rivet_r=0.011):
    ends = []
    for sy in (-1, 1):
        for sz in (-1, 1):
            Lc = L - (rnd.uniform(0.0, 0.7) if torn else 0.0)
            ends.append(Lc)
            prof = angle_profile(sy=-sy, sz=-sz, y0=sy * W / 2, z0=sz * H / 2)
            bd.prism(prof, 0.0, Lc, M, segs=max(2, int(Lc / 0.25)))
    Lmin = min(ends)
    bw, bt = bar
    for sy in (-1, 1):
        y = sy * (W / 2 + bt / 2 + 0.0005)
        x = 0.1
        up = True
        while x + H < Lmin - 0.05:
            p0 = Vector((x, y, -H / 2 + 0.04 if up else H / 2 - 0.04))
            p1 = Vector((x + H * 0.9, y, H / 2 - 0.04 if up else -H / 2 + 0.04))
            mid, dv = (p0 + p1) / 2, (p1 - p0)
            ang = math.atan2(dv.z, dv.x)
            Mb = M @ Matrix.Translation(mid) @ Matrix.Rotation(-ang, 4, "Y")
            bd.box(Mb, dv.length / 2 + 0.03, bt / 2, bw / 2, rnd, 0.0, 0.002, 1)
            for p in (p0, p1):
                bd.rivet(M @ (p + Vector((0, sy * bt / 2, 0))), M.to_3x3() @ Vector((0, sy, 0)), rivet_r)
            x += H * 0.9
            up = not up
    xs = [0.15] + [x for x in [2.5 * i for i in range(1, int(Lmin / 2.5) + 1)] if x < Lmin - 0.3]
    for x in xs:
        for sz in (-1, 1):
            z = sz * (H / 2 + 0.006)
            bd.box(M @ Matrix.Translation((x, 0, z)), 0.12, W / 2 + 0.002, 0.005, rnd, 0.0, 0.002, 1)
            for yy in (-W / 2 + 0.04, W / 2 - 0.04):
                for dx in (-0.06, 0.06):
                    bd.rivet(M @ Vector((x + dx, yy, z + sz * 0.005)), M.to_3x3() @ Vector((0, 0, sz)), rivet_r)
    if torn:
        _bend_end(bd, M, Lmin - 1.3, L + 0.1, rnd)


def _bend_end(bd, M, x0, x1, rnd, amount=0.35):
    Mi = M.inverted()
    ax = rnd.uniform(-amount, amount)
    tw = rnd.uniform(-amount, amount)
    for v in bd.bm.verts:
        p = Mi @ v.co
        if p.x <= x0 or p.x > x1 + 0.5:
            continue
        t = (p.x - x0) / max(x1 - x0, 1e-3)
        ang = ax * t * t
        q = Vector((p.x, p.y, p.z))
        q = Matrix.Rotation(tw * t * t, 3, "X") @ Vector((0, q.y, q.z)) + Vector((q.x, 0, 0))
        dz = (p.x - x0) * math.sin(ang)
        q.z += dz + 0.04 * noise.noise(p * 3.0) * t
        q.y += 0.04 * noise.noise(p * 3.0 + Vector((5, 0, 0))) * t
        v.co = M @ q


def ibeam_profile(H=0.34, B=0.2, tf=0.022, tw=0.014):
    h, b = H / 2, B / 2
    return [(-b, -h), (b, -h), (b, -h + tf), (tw / 2, -h + tf), (tw / 2, h - tf), (b, h - tf), (b, h), (-b, h),
            (-b, h - tf), (-tw / 2, h - tf), (-tw / 2, -h + tf), (-b, -h + tf)]


def ibeam(bd, rnd, L=4.2, H=0.34, B=0.2, M=Matrix(), torn=True, rivet_r=0.012, splice=2.0):
    prof = ibeam_profile(H, B)
    bd.prism(prof, 0.0, L, M, segs=max(2, int(L / 0.08)))
    x = splice * 0.5
    while x < L - 0.4:
        for sy in (-1, 1):
            bd.box(M @ Matrix.Translation((x, sy * (0.007 + 0.006), 0)), 0.16, 0.006, H / 2 - 0.035, rnd, 0.0, 0.002, 1)
            for dx in (-0.1, -0.035, 0.035, 0.1):
                for dz in (-0.08, 0.0, 0.08):
                    bd.rivet(M @ Vector((x + dx, sy * 0.019, dz * H / 0.34)), M.to_3x3() @ Vector((0, sy, 0)), rivet_r)
        x += splice
    x = 0.1
    while x < L - 0.15:
        for sz in (-1, 1):
            for sy in (-1, 1):
                bd.rivet(M @ Vector((x, sy * B * 0.3, sz * H / 2)), M.to_3x3() @ Vector((0, 0, sz)), rivet_r * 0.9)
        x += 0.2
    if torn:
        Mi = M.inverted()
        for v in bd.bm.verts:
            p = Mi @ v.co
            if p.x > L - 0.5:
                t = (p.x - (L - 0.5)) / 0.5
                q = Vector(p)
                if p.z > H * 0.3:
                    q.z += 0.12 * t * t
                    q.y += 0.05 * t * t * math.copysign(1, p.y)
                q.x -= 0.25 * t * (0.5 + 0.5 * noise.noise(Vector((p.y * 9, p.z * 9, 1.3))))
                v.co = M @ q


def rubble_chunk(bd, rnd, size=0.5, M=Matrix(), kind="ashlar"):
    sx, sy, sz = size * rnd.uniform(0.7, 1.3), size * rnd.uniform(0.5, 0.95), size * rnd.uniform(0.35, 0.7)
    if kind == "flag":
        sz *= 0.35
    vs, fs = bd.box(M, sx, sy, sz, rnd, size * 0.03, size * 0.05)
    for _ in range(rnd.randint(2, 4)):
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.2, 1.0))).normalized()
        co = M @ (Vector((d.x * sx, d.y * sy, d.z * sz)) * rnd.uniform(0.55, 0.9))
        vs = [v for v in bd.bm.verts if (v.co - M.translation).length < size * 3]
        bd.cut(vs, co, M.to_3x3() @ d, rough=size * 0.06, seed=rnd.random() * 99)


def iron_scrap(bd, rnd, M=Matrix()):
    if rnd.random() < 0.5:
        L = rnd.uniform(0.3, 1.1)
        bd.prism(angle_profile(a=0.06, t=0.008), 0.0, L, M, segs=8)
        for i in range(int(L / 0.12)):
            bd.rivet(M @ Vector((0.06 + i * 0.12, -0.03, 0.0)), M.to_3x3() @ Vector((0, 0, 1)), 0.01)
    else:
        L = rnd.uniform(0.3, 0.9)
        bd.prism([(-0.03, -0.005), (0.03, -0.005), (0.03, 0.005), (-0.03, 0.005)], 0.0, L, M, segs=10)
    Mi = M.inverted()
    k = rnd.uniform(-1.5, 1.5)
    for v in bd.bm.verts:
        p = Mi @ v.co
        if 0 <= p.x <= 1.2:
            p.z += k * 0.25 * p.x * p.x
            v.co = M @ p


def basin(bd, rnd, rin=2.45, rout=2.85, top=0.06, bottom=-0.72, floor=-0.62, crack_a=None, chip=None, n=360):
    prof = [(rin, bottom), (rin, top - 0.02), (rin + 0.02, top), (rout - 0.025, top), (rout, top - 0.025), (rout, bottom)]
    gap = 0.05
    rings = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        if crack_a is not None:
            da = math.atan2(math.sin(a - crack_a), math.cos(a - crack_a))
            if abs(da) < gap / rin:
                continue
        ring = []
        c = chip(a) if chip else 0.0
        for j, (r, z) in enumerate(prof):
            zz = z
            if j in (2, 3, 4) and c > 0:
                zz -= c * (0.3 + 0.7 * (r - rin) / (rout - rin))
            ring.append(bd.bm.verts.new((r * math.cos(a), r * math.sin(a), zz)))
        rings.append((a, ring))
    fs = []
    closed = crack_a is None
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for (a0, r0), (a1, r1) in pairs:
        if (a1 - a0) % (2 * math.pi) > 3 * 2 * math.pi / n:
            continue
        for j in range(len(prof) - 1):
            fs.append(bd.bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j])))
        fs.append(bd.bm.faces.new((r0[-1], r0[0], r1[0], r1[-1])))
    for f in fs:
        f[bd.blk] = 0.5
    if not closed:
        for a, ring in (rings[0], rings[-1]):
            c = bd.bm.faces.new(ring if a == rings[-1][0] else list(reversed(ring)))
            c[bd.brk] = 1.0
    res = bmesh.ops.create_circle(bd.bm, cap_ends=True, segments=96, radius=rin + 0.05,
                                  matrix=Matrix.Translation((0, 0, floor)))
    for f in bd.faces_of(res["verts"]):
        f[bd.blk] = 0.3
