import math

import bpy
import numpy as np

UP = np.array([0.0, 0.0, 1.0])


class Builder:

    def __init__(self):
        self.V, self.UV, self.BL, self.F, self.FM = [], [], [], [], []
        self.n = 0

    def add(self, V, UV, faces, mat, bl):
        V = np.asarray(V, dtype=np.float64)
        self.V.append(V)
        self.UV.append(np.asarray(UV, dtype=np.float64))
        self.BL.append(np.full(len(V), bl))
        for f in faces:
            self.F.append([self.n + i for i in f])
            self.FM.append(mat)
        self.n += len(V)

    def mesh(self, name, mats):
        V = np.concatenate(self.V)
        UVv = np.concatenate(self.UV)
        BL = np.concatenate(self.BL)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.astype(np.float32).ravel())
        sizes = np.array([len(f) for f in self.F])
        idx = np.concatenate([np.asarray(f) for f in self.F])
        me.loops.add(len(idx))
        me.loops.foreach_set("vertex_index", idx.astype(np.int32))
        me.polygons.add(len(self.F))
        me.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32))
        me.update(calc_edges=True)
        uvl = me.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", UVv[idx].astype(np.float32).ravel())
        a = me.attributes.new("bl", "FLOAT", "POINT")
        a.data.foreach_set("value", BL.astype(np.float32))
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(self.FM, dtype=np.int32))
        me.polygons.foreach_set("use_smooth", np.ones(len(self.F), dtype=bool))
        me.validate(clean_customdata=False)
        return me


def _frame(d):
    d = d / np.linalg.norm(d)
    a = np.array([1.0, 0, 0]) if abs(d[0]) < .9 else np.array([0, 1.0, 0])
    s = np.cross(d, a); s /= np.linalg.norm(s)
    return s, np.cross(d, s)


def centerline(base, h, lean_dir, lean0, bend, n, droop=0.0):
    t = np.linspace(0, 1, n + 1)
    ang = lean0 + bend * t ** 1.6 + droop * t ** 3
    ds = h / n
    P = [np.asarray(base, dtype=np.float64)]
    for i in range(n):
        a = .5 * (ang[i] + ang[i + 1])
        P.append(P[-1] + ds * np.array([lean_dir[0] * math.sin(a), lean_dir[1] * math.sin(a), math.cos(a)]))
    return np.array(P), t


def blade(B, rng, base, h, w, lean_dir, lean0, bend, mat, bl, n=8, twist=0.0, fold=.25):
    P, t = centerline(base, h, lean_dir, lean0, bend, n)
    side0 = np.array([-lean_dir[1], lean_dir[0], 0.0])
    V, UV = [], []
    for i in range(n):
        tan = P[i + 1] - P[i]
        tan /= np.linalg.norm(tan)
        tw = twist * t[i]
        nrm = np.cross(side0, tan); nrm /= np.linalg.norm(nrm)
        side = math.cos(tw) * side0 + math.sin(tw) * nrm
        ww = w * (1 - t[i] ** 2.2) ** .6 * (.75 + .25 * math.sin(math.pi * min(t[i] * 1.4, 1)))
        V += [P[i] - side * ww * .5, P[i] + nrm * ww * fold * .3, P[i] + side * ww * .5]
        UV += [(0, t[i]), (.5, t[i]), (1, t[i])]
    V.append(P[n]); UV.append((.5, 1.0))
    faces = []
    for i in range(n - 1):
        a = 3 * i
        faces += [(a, a + 3, a + 4, a + 1), (a + 1, a + 4, a + 5, a + 2)]
    a = 3 * (n - 1)
    faces += [(a, 3 * n, a + 1), (a + 1, 3 * n, a + 2)]
    B.add(V, UV, faces, mat, bl)
    return P


def tube(B, P, radius, mat, bl, k=4, taper=0.0, v0=0.0, v1=1.0, cap=False):
    n = len(P)
    V, UV = [], []
    for i in range(n):
        tan = P[min(i + 1, n - 1)] - P[max(i - 1, 0)]
        s, u = _frame(tan)
        r = radius * (1 - taper * i / max(n - 1, 1))
        for j in range(k):
            a = 2 * math.pi * j / k
            V.append(P[i] + r * (math.cos(a) * s + math.sin(a) * u))
            UV.append((j / k, v0 + (v1 - v0) * i / max(n - 1, 1)))
    faces = [(i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j)
             for i in range(n - 1) for j in range(k)]
    if cap:
        V.append(P[-1]); UV.append((.5, v1))
        c = len(V) - 1
        faces += [((n - 1) * k + j, (n - 1) * k + (j + 1) % k, c) for j in range(k)]
    B.add(V, UV, faces, mat, bl)


def ellipsoid(B, c, axis, r_len, r_w, mat, bl, nu=6, nv=4):
    s, u = _frame(np.asarray(axis, dtype=np.float64))
    d = np.asarray(axis, dtype=np.float64) / np.linalg.norm(axis)
    V, UV = [], []
    for i in range(1, nv):
        th = math.pi * i / nv
        for j in range(nu):
            ph = 2 * math.pi * j / nu
            V.append(c + d * r_len * math.cos(th) + r_w * math.sin(th) * (math.cos(ph) * s + math.sin(ph) * u))
            UV.append((j / nu, i / nv))
    V += [c + d * r_len, c - d * r_len]
    UV += [(.5, 0), (.5, 1)]
    top, bot = len(V) - 2, len(V) - 1
    faces = []
    for i in range(nv - 2):
        for j in range(nu):
            a, b = i * nu + j, i * nu + (j + 1) % nu
            faces.append((a, b, b + nu, a + nu))
    faces += [(top, (j + 1) % nu, j) for j in range(nu)]
    o = (nv - 2) * nu
    faces += [(o + j, o + (j + 1) % nu, bot) for j in range(nu)]
    B.add(V, UV, faces, mat, bl)


def petal(B, base, d, side, L, W, mat, bl, cup=.2, n=4):
    nrm = np.cross(d, side)
    V, UV, faces = [], [], []
    for i in range(n + 1):
        t = i / n
        w = W * math.sin(math.pi * min(.15 + t * .85, 1.0)) ** .5 * (1 if t < 1 else .3)
        c = base + d * L * t + nrm * cup * L * t * t
        V += [c - side * w * .5, c + nrm * cup * W * .3, c + side * w * .5]
        UV += [(0, t), (.5, t), (1, t)]
    for i in range(n):
        a = 3 * i
        faces += [(a, a + 3, a + 4, a + 1), (a + 1, a + 4, a + 5, a + 2)]
    B.add(V, UV, faces, mat, bl)


def _lean(rng, r0):
    a = rng.uniform(0, 2 * math.pi)
    return np.array([math.cos(a), math.sin(a)]), a


def grass_clump(name, seed, mats, kind="meadow"):
    rng = np.random.default_rng(seed)
    B = Builder()
    spec = {"fescue": (70, .03, (.16, .38), (.0018, .003), (.05, .45), (.1, .9)),
            "meadow": (46, .045, (.28, .68), (.004, .0075), (.08, .5), (.2, 1.3)),
            "dry": (40, .05, (.22, .6), (.003, .006), (.15, .7), (.4, 1.8)),
            "dune": (34, .05, (.35, .8), (.003, .0045), (.05, .35), (.1, .7))}[kind]
    nb, r0, hr, wr, lr, br = spec
    MB = {"fescue": 0, "meadow": 0, "dry": 1, "dune": 1}[kind]
    for i in range(nb):
        d, a = _lean(rng, r0)
        rr = abs(rng.normal(0, r0 * .5))
        base = np.array([math.cos(a) * rr, math.sin(a) * rr, -.01])
        h = rng.uniform(*hr) * (1 - .4 * rr / r0) ** .5
        w = rng.uniform(*wr)
        lean0 = rng.uniform(*lr) + rr / r0 * .2
        bend = rng.uniform(*br) * (h / hr[1])
        m = MB
        if kind in ("meadow", "fescue") and rng.random() < .18:
            m = 1
        bl = rng.random()
        if kind == "dry" and rng.random() < .3:
            h *= .55; bend *= 2.2
        blade(B, rng, base, h, w, d, lean0, bend, m, bl, n=8 if h > .3 else 6, twist=rng.uniform(-1.2, 1.2),
              fold=.25 if kind != "dune" else .8)
    return B.mesh(name, [mats["blade"], mats["dry"]])


def seed_stem(name, seed, mats, kind):
    rng = np.random.default_rng(seed)
    B = Builder()
    d, _ = _lean(rng, 0)
    h = {"timothy": rng.uniform(.55, .85), "bent": rng.uniform(.45, .7), "quaking": rng.uniform(.35, .55)}[kind]
    P, t = centerline((0, 0, -.01), h, d, rng.uniform(.03, .15), rng.uniform(.05, .3), 12)
    bl = rng.random()
    tube(B, P, .0011, 2, bl, k=4, taper=.4)
    for _ in range(3):
        dd, _a = _lean(rng, 0)
        blade(B, rng, (0, 0, -.01), rng.uniform(.15, .3), rng.uniform(.004, .006), dd, rng.uniform(.3, .6),
              rng.uniform(.5, 1.2), 0, rng.random(), n=6, twist=rng.uniform(-1, 1))
    top = P[-1]
    ax = P[-1] - P[-2]; ax /= np.linalg.norm(ax)
    s, u = _frame(ax)
    if kind == "timothy":
        L = rng.uniform(.05, .09)
        nsp = 150
        for i in range(nsp):
            tt = i / nsp
            a = i * 2.39996
            c = top - ax * L * (1 - tt) + .0028 * (math.cos(a) * s + math.sin(a) * u)
            out = .35 * ax + .65 * (math.cos(a) * s + math.sin(a) * u)
            ellipsoid(B, c, out, .0018, .0009, 3, bl, nu=4, nv=3)
    elif kind == "bent":
        for k in range(5):
            node = P[-1 - k * 1] if k < len(P) else P[-1]
            for j in range(rng.integers(3, 6)):
                a = rng.uniform(0, 2 * math.pi)
                bd = .55 * ax + .8 * (math.cos(a) * s + math.sin(a) * u)
                bd /= np.linalg.norm(bd)
                Lb = rng.uniform(.02, .06) * (1 - k * .12)
                pts = np.array([node + bd * Lb * q for q in np.linspace(0, 1, 4)])
                tube(B, pts, .00035, 2, bl, k=3)
                for q in np.linspace(.4, 1, rng.integers(3, 6)):
                    ellipsoid(B, node + bd * Lb * q, bd + .3 * ax, .0016, .0006, 3, bl, nu=4, nv=3)
    else:
        for j in range(rng.integers(5, 10)):
            a = rng.uniform(0, 2 * math.pi)
            node = top - ax * rng.uniform(0, .04)
            hd = .4 * (math.cos(a) * s + math.sin(a) * u) - .7 * UP
            Lp = rng.uniform(.012, .03)
            pts = np.array([node + (.5 * (math.cos(a) * s + math.sin(a) * u) + .5 * UP * (1 - q * 2)) * Lp * q
                            for q in np.linspace(0, 1, 4)])
            tube(B, pts, .0003, 2, bl, k=3)
            ellipsoid(B, pts[-1] + hd * .004, hd, .0055, .0042, 3, bl, nu=7, nv=5)
    return B.mesh(name, [mats["blade"], mats["dry"], mats["stem"], mats["seed"]])


def flower(name, seed, mats, kind):
    rng = np.random.default_rng(seed)
    B = Builder()
    d, _ = _lean(rng, 0)
    bl = rng.random()
    h = {"daisy": (.3, .5), "yarrow": (.35, .55), "clover": (.12, .22), "harebell": (.25, .4), "clock": (.2, .35)}[kind]
    h = rng.uniform(*h)
    droop = .9 if kind == "harebell" else 0
    P, _t = centerline((0, 0, -.01), h, d, rng.uniform(.02, .12), rng.uniform(.05, .25), 12, droop=droop)
    tube(B, P, .0012 if kind != "harebell" else .0006, 2, bl, k=4, taper=.3)
    top = P[-1]
    ax = P[-1] - P[-2]; ax /= np.linalg.norm(ax)
    s, u = _frame(ax)
    nleaf = {"daisy": 4, "yarrow": 3, "clover": 3, "harebell": 2, "clock": 5}[kind]
    for _ in range(nleaf):
        dd, _a = _lean(rng, 0)
        L = rng.uniform(.04, .1) if kind in ("clover", "harebell") else rng.uniform(.07, .16)
        if kind == "clover":
            stalk = np.array([[0, 0, -.01], [dd[0] * .02, dd[1] * .02, L * .7], [dd[0] * .03, dd[1] * .03, L]])
            tube(B, stalk, .0007, 2, bl, k=3)
            for k in range(3):
                a = k * 2 * math.pi / 3 + rng.uniform(-.2, .2)
                ld = np.array([math.cos(a), math.sin(a), .15]); ld /= np.linalg.norm(ld)
                petal(B, stalk[-1], ld, np.cross(UP, ld) / max(np.linalg.norm(np.cross(UP, ld)), 1e-6), .014, .011,
                      0, bl, cup=.1)
        else:
            blade(B, rng, (0, 0, -.01), L, rng.uniform(.008, .016), dd, rng.uniform(.6, 1.1), rng.uniform(.3, .9),
                  0, rng.random(), n=6, twist=rng.uniform(-.5, .5), fold=.1)
    if kind == "daisy":
        disc_r = rng.uniform(.006, .009)
        ellipsoid(B, top, ax, disc_r * .45, disc_r, 5, bl, nu=12, nv=5)
        n = rng.integers(18, 26)
        for k in range(n):
            a = 2 * math.pi * k / n + rng.uniform(-.05, .05)
            rd = math.cos(a) * s + math.sin(a) * u
            pd = rd + ax * rng.uniform(-.15, .2); pd /= np.linalg.norm(pd)
            petal(B, top + rd * disc_r * .85, pd, np.cross(ax, rd), rng.uniform(.011, .017), rng.uniform(.0028, .0038),
                  4, bl, cup=-.08)
    elif kind == "yarrow":
        n = rng.integers(28, 46)
        for k in range(n):
            r = .028 * math.sqrt(rng.random())
            a = rng.uniform(0, 2 * math.pi)
            f = top + ax * rng.uniform(.0, .006) + r * (math.cos(a) * s + math.sin(a) * u)
            tube(B, np.array([top - ax * .012, f]), .00035, 2, bl, k=3)
            for p in range(5):
                b = 2 * math.pi * p / 5 + a
                rd = math.cos(b) * s + math.sin(b) * u
                petal(B, f, rd, np.cross(ax, rd), .0022, .0022, 4, bl, cup=.0, n=2)
    elif kind == "clover":
        for k in range(70):
            z = 1 - 2 * (k + .5) / 70
            if z < -.5:
                continue
            a = k * 2.39996
            rd = math.sqrt(1 - z * z) * (math.cos(a) * s + math.sin(a) * u) + z * ax
            ellipsoid(B, top + rd * .008, rd, .0045, .0011, 6, bl, nu=4, nv=3)
    elif kind == "harebell":
        hd = -UP * .8 + .3 * ax; hd /= np.linalg.norm(hd)
        s2, u2 = _frame(hd)
        ring = 10
        V, UV, faces = [], [], []
        prof = [(0, .0015), (.004, .004), (.011, .0065), (.016, .0085), (.018, .0095)]
        for i, (al, r) in enumerate(prof):
            for j in range(ring):
                a = 2 * math.pi * j / ring
                flare = 1 + (.25 if i == len(prof) - 1 and j % 2 == 0 else 0)
                V.append(top + hd * al + r * flare * (math.cos(a) * s2 + math.sin(a) * u2))
                UV.append((j / ring, i / (len(prof) - 1)))
        for i in range(len(prof) - 1):
            for j in range(ring):
                faces.append((i * ring + j, i * ring + (j + 1) % ring, (i + 1) * ring + (j + 1) % ring,
                              (i + 1) * ring + j))
        B.add(V, UV, faces, 7, bl)
    else:
        n = 110
        for k in range(n):
            z = 1 - 2 * (k + .5) / n
            if z < -.75:
                continue
            a = k * 2.39996
            rd = math.sqrt(1 - z * z) * (math.cos(a) * s + math.sin(a) * u) + z * ax
            ellipsoid(B, top + rd * .003, rd, .0016, .0004, 8, bl, nu=4, nv=3)
            beak = np.array([top + rd * .005, top + rd * .019])
            tube(B, beak, .00012, 9, bl, k=3)
            tip = beak[-1]
            s3, u3 = _frame(rd)
            for p in range(9):
                b = 2 * math.pi * p / 9 + a
                hd = .45 * rd + (math.cos(b) * s3 + math.sin(b) * u3)
                hd /= np.linalg.norm(hd)
                tube(B, np.array([tip, tip + hd * .006]), .00006, 9, bl, k=3)
    return B.mesh(name, [mats["blade"], mats["dry"], mats["stem"], mats["seed"], mats["petal"], mats["disc"],
                         mats["clover"], mats["bell"], mats["achene"], mats["pappus"]])


def build_plants(mats, collection_grass, collection_stems, collection_flowers, seed=7):
    out = []

    def put(me, col):
        ob = bpy.data.objects.new(me.name, me)
        col.objects.link(ob)
        out.append(ob)

    s = seed
    for kind, n in (("fescue", 5), ("meadow", 7), ("dry", 4)):
        for i in range(n):
            s += 1
            put(grass_clump(f"NG_{kind}_{i}", s, mats, kind), collection_grass)
    for kind, n in (("timothy", 4), ("bent", 4), ("quaking", 3)):
        for i in range(n):
            s += 1
            put(seed_stem(f"NS_{kind}_{i}", s, mats, kind), collection_stems)
    for kind, n in (("daisy", 4), ("yarrow", 3), ("clover", 3), ("harebell", 3), ("clock", 3)):
        for i in range(n):
            s += 1
            put(flower(f"NF_{kind}_{i}", s, mats, kind), collection_flowers)
    return out


def dune_clumps(mats, collection, seed=900):
    out = []
    for i in range(4):
        me = grass_clump(f"NG_dune_{i}", seed + i, mats, "dune")
        ob = bpy.data.objects.new(me.name, me)
        collection.objects.link(ob)
        out.append(ob)
    return out
