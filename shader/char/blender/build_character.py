import bpy, bmesh, sys, os, math, time, gzip, heapq, json
import numpy as np
from mathutils import Vector, Matrix, kdtree, bvhtree

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default
SCRATCH = arg("--scratch", "/tmp/cb")
MPFB_USER = os.path.expanduser("~/Library/Application Support/Blender/5.2/extensions/.user/user_default/mpfb/data")
STAGE = arg("--stage", "all")
NAME = arg("--name", "noise-man")
FACE = [(f"eyes/{s}-eye-eyefold-concave", .35) for s in "lr"] + [(f"eyes/{s}-eye-bag-decr", .35) for s in "lr"] + \
       [(f"cheek/{s}-cheek-bones-incr", .35) for s in "lr"] + \
       [("eyebrows/eyebrows-trans-up", .25), ("eyebrows/eyebrows-angle-down", .2),
        ("mouth/mouth-lowerlip-volume-incr", .45), ("mouth/mouth-upperlip-volume-incr", .15), ("mouth/mouth-angles-up", .2),
        ("nose/nose-hump-decr", .45), ("nose/nose-point-width-decr", .2)]
HEIGHT = 1.78
T0 = time.time()
def log(*a): print(f"[char {time.time() - T0:6.1f}s]", *a, flush=True)

def mpfb():
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    from bl_ext.user_default.mpfb.entities.clothes.mhclo import Mhclo
    return HumanService, TargetService, LocationService, Mhclo

def co_array(mesh_or_keydata, n=None):
    n = n if n is not None else len(mesh_or_keydata)
    a = np.empty(n * 3, np.float32); mesh_or_keydata.foreach_get("co", a); return a.reshape(n, 3)

def smooth01(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

BODY_PARTS = [("Eyes", "eyes/high-poly/high-poly.mhclo", "eyes"), ("Eyebrows", "eyebrows/eyebrow001/eyebrow001.mhclo", "brows"),
              ("Eyelashes", "eyelashes/eyelashes01/eyelashes01.mhclo", "lashes"), ("Teeth", "teeth/teeth_base/teeth_base.mhclo", "teeth"),
              ("Tongue", "tongue/tongue01/tongue01.mhclo", "tongue"), ("Clothes", "clothes/male_casualsuit01/male_casualsuit01.mhclo", "suit")]

def macro_for(height):
    HumanService, TargetService, _, _ = mpfb()
    m = TargetService.get_default_macro_info_dict()
    m.update(gender=1.0, age=0.525, muscle=0.6, weight=0.42, height=height, proportions=0.62)
    m["race"] = {"caucasian": 0.82, "asian": 0.08, "african": 0.10}
    return m

def build_base():
    HumanService, TargetService, LocationService, Mhclo = mpfb()
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    lo, hi = 0.2, 0.9
    for _ in range(7):
        mid = (lo + hi) / 2
        bm = HumanService.create_human(macro_detail_dict=macro_for(mid), feet_on_ground=True, scale=0.1)
        g = bm.vertex_groups["body"].index
        probe = bm.shape_key_add(name="probe", from_mix=True)
        zz = np.array([probe.data[v.index].co.z for v in bm.data.vertices if any(e.group == g for e in v.groups)])
        h = zz.max() - zz.min()
        bpy.data.objects.remove(bm)
        if h > HEIGHT: hi = mid
        else: lo = mid
    hm = (lo + hi) / 2
    bm = HumanService.create_human(macro_detail_dict=macro_for(hm), feet_on_ground=True, scale=0.1)
    bm.name = "Human"
    troot = os.path.join(os.path.dirname(sys.modules["bl_ext.user_default.mpfb"].__file__), "data", "targets")
    for rel, w in FACE:
        TargetService.load_target(bm, os.path.join(troot, rel + ".target.gz"), weight=w)
    TargetService.bake_targets(bm)
    log("human height macro", round(hm, 4), "verts", len(bm.data.vertices))
    rig = HumanService.add_builtin_rig(bm, "default", import_weights=True)
    for part, f, name in BODY_PARTS:
        o = HumanService.add_mhclo_asset(os.path.join(MPFB_USER, f), bm, asset_type=part, subdiv_levels=0, material_type="MAKESKIN")
        o.name = name
        for mod in list(o.modifiers):
            if mod.type == 'SUBSURF': o.modifiers.remove(mod)
    bm.name = "body"; rig.name = "rig"
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SCRATCH, "base.blend"))
    log("base saved")

def O(name): return bpy.data.objects[name]
def nrm(v): return v / max(np.linalg.norm(v), 1e-12)
def nrm_rows(a): return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
def bone_head(rig, b): return np.array(rig.data.bones[b].head_local, np.float64)
def bone_tail(rig, b): return np.array(rig.data.bones[b].tail_local, np.float64)
def descendants(rig, name):
    out = []
    def rec(b):
        out.append(b.name)
        for c in b.children: rec(c)
    rec(rig.data.bones[name]); return set(out)

def edges_of(mesh):
    e = np.empty(len(mesh.edges) * 2, np.int32); mesh.edges.foreach_get("vertices", e); return e.reshape(-1, 2)

def vnormals(mesh):
    n = np.empty(len(mesh.vertices) * 3, np.float32); mesh.vertex_normals.foreach_get("vector", n); return n.reshape(-1, 3)

def vg_matrix(o):
    names = [g.name for g in o.vertex_groups]
    W = np.zeros((len(o.data.vertices), len(names)), np.float32)
    for v in o.data.vertices:
        for e in v.groups: W[v.index, e.group] = e.weight
    return names, W

def wsum(names, W, sel):
    idx = [i for i, n in enumerate(names) if sel(n)]
    return W[:, idx].sum(1) if idx else np.zeros(len(W), np.float32)

def smooth_field(X, E, mask, iters, lam=0.5, mu=-0.53):
    X = X.astype(np.float64).copy(); n = len(X)
    deg = np.maximum(np.bincount(E.ravel(), minlength=n), 1).astype(np.float64)[:, None]
    for _ in range(iters):
        for f in ((lam,) if mu is None else (lam, mu)):
            S = np.zeros_like(X); np.add.at(S, E[:, 0], X[E[:, 1]]); np.add.at(S, E[:, 1], X[E[:, 0]])
            X += (f * mask)[:, None] * (S / deg - X)
    return X

def set_key(o, name, coords):
    if not o.data.shape_keys: o.shape_key_add(name="Basis", from_mix=False)
    kb = o.data.shape_keys.key_blocks.get(name) or o.shape_key_add(name=name, from_mix=False)
    kb.data.foreach_set("co", np.ascontiguousarray(coords, np.float32).ravel()); kb.value = 0.0
    return kb

def egg_params(X, B, H, rig):
    P = X[H & B]
    eye_z = bone_head(rig, "eye.L")[2]
    top = P[:, 2].max()
    upper = P[P[:, 2] > eye_z + 0.03]
    ax = (upper[:, 0].max() - upper[:, 0].min()) / 2 * 0.97
    yback = P[:, 1].max()
    band = P[(np.abs(P[:, 0]) < 0.02) & (P[:, 2] > eye_z + 0.025) & (P[:, 2] < eye_z + 0.06)]
    fore = band[:, 1].min()
    front = P[(np.abs(P[:, 0]) < 0.03) & (P[:, 1] < fore + 0.035)]
    chin = front[:, 2].min()
    c = np.array([0.0, (yback + fore) / 2 + 0.004, (top + chin) / 2 - 0.004])
    return dict(center=c, ax=ax, ay=(yback - fore) / 2 * 0.98, az=(top - chin) / 2 + 0.004, tilt=math.radians(9), taper=0.2)

def egg_surface(D, e):
    ct, st = math.cos(e["tilt"]), math.sin(e["tilt"])
    dy = D[:, 1] * ct - D[:, 2] * st; dz = D[:, 1] * st + D[:, 2] * ct
    s = 1 - e["taper"] * np.maximum(-dz, 0) ** 1.6
    return 1 / np.sqrt((D[:, 0] / (e["ax"] * s)) ** 2 + (dy / (e["ay"] * s)) ** 2 + (dz / e["az"]) ** 2)

def egg_key(X, N, B, hw, e, E):
    m = smooth01(0.3, 0.97, hw) * B
    d = X - e["center"]; r0 = np.linalg.norm(d, axis=1); D = d / np.maximum(r0, 1e-9)[:, None]
    out = smooth01(-0.25, 0.45, np.sum(N * D, 1))
    r = egg_surface(D, e) * (0.962 + 0.038 * out)
    Y = X + (e["center"] + D * r[:, None] - X) * m[:, None]
    band = np.clip(4 * m * (1 - m), 0, 1)
    return smooth_field(Y, E, band * B, 6)

def closest_on_poly(P, Q):
    best = np.full(len(P), np.inf); C = np.zeros_like(P); A = np.zeros_like(P)
    for i in range(len(Q) - 1):
        a, b = Q[i], Q[i + 1]; d = b - a; L2 = float(d @ d)
        t = np.clip(((P - a) @ d) / L2, 0, 1)
        c = a + t[:, None] * d; dist = np.linalg.norm(P - c, axis=1)
        s = dist < best; best[s] = dist[s]; C[s] = c[s]; A[s] = d / math.sqrt(L2)
    return C, A

def fuse_digits(X, Y, chains, lat, member, overlap=0.0015):
    for k, Q in enumerate(chains):
        idx = np.nonzero(member == k)[0]
        if not len(idx): continue
        P = X[idx]; C, A = closest_on_poly(P, Q)
        rad = np.maximum(np.linalg.norm(P - C, axis=1), 1e-5)
        for j in (k - 1, k + 1):
            if j < 0 or j >= len(chains): continue
            Cj, _ = closest_on_poly(C, chains[j])
            D = Cj - C; D -= A * np.sum(D * A, 1)[:, None]
            gap = np.linalg.norm(D, axis=1); Dn = D / np.maximum(gap, 1e-9)[:, None]
            t = np.sum((P - C) * Dn, 1)
            sel = t > 0
            need = np.maximum(gap / 2 + overlap - t, 0)
            face = np.clip(t / rad, 0, 1)
            Y[idx[sel]] += Dn[sel] * (need * face)[sel][:, None]

def rot_between(a, b):
    a, b = nrm(a), nrm(b); v = np.cross(a, b); c = float(np.dot(a, b)); s = np.linalg.norm(v)
    if s < 1e-9: return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s ** 2)

def sd_capsule(P, a, b, r):
    pa = P - a; ba = b - a; h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
    return np.linalg.norm(pa - h[:, None] * ba, axis=1) - r

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1); return b * (1 - h) + a * h - k * h * (1 - h)

def mitten_key(X, B, names, W, rig, E):
    Y = X.astype(np.float64).copy(); mask = np.zeros(len(X)); paddles = []
    def member_of(groups):
        ws = np.stack([wsum(names, W, g) for g in groups], 1)
        m = np.argmax(ws, 1); m[ws.sum(1) < 0.3] = -1; return m, ws.sum(1), ws
    for side, sg in ((".L", 1.0), (".R", -1.0)):
        member, tot, ws = member_of([lambda n, k=k: n.startswith(f"finger{k}-") and n.endswith(side) for k in range(2, 6)])
        knuck = [bone_head(rig, f"finger{k}-1{side}") for k in range(2, 6)]
        tips = [bone_tail(rig, f"finger{k}-3{side}") for k in range(2, 6)]
        dirs = [nrm(t - kk) for t, kk in zip(tips, knuck)]
        mdir = nrm(dirs[1] + dirs[2])
        mid = (knuck[1] + knuck[2]) / 2
        chains = []
        for i, k in enumerate(range(2, 6)):
            R = rot_between(dirs[i], mdir)
            off = knuck[i] - mid; off -= mdir * np.dot(off, mdir)
            shift = -off * 0.4
            w = ws[:, i][:, None]
            Y += w * (((X - knuck[i]) @ R.T + knuck[i] + shift) - X)
            pts = [bone_head(rig, f"finger{k}-{j}{side}") for j in (1, 2, 3)] + [tips[i]]
            chains.append(np.array([(p - knuck[i]) @ R.T + knuck[i] + shift for p in pts]))
        X2 = Y.copy()
        rads = []
        for i in range(4):
            idx = np.nonzero(member == i)[0]
            C, _ = closest_on_poly(X2[idx], chains[i]); r = np.linalg.norm(X2[idx] - C, axis=1)
            rads.append(float(np.median(r)))
            wp = smooth01(0.2, 0.7, tot[idx])[:, None]
            Y[idx] = X2[idx] + (C + (X2[idx] - C) * 0.82 - X2[idx]) * wp
        paddles.append(dict(side=side, chains=chains, rads=rads, stub=[(Q[0] - mdir * 0.022, Q[0]) for Q in chains]))
        toes = wsum(names, W, lambda n: n.startswith("toe") and n.endswith(side))
        mask = np.maximum(mask, 0.6 * smooth01(0.05, 0.5, toes))
    return smooth_field(Y, E, mask * B, 16), smooth01(0.05, 0.5, wsum(names, W, lambda n: n.startswith("finger"))) * B, paddles

def paddle_sdf(P, chains, rads, stub):
    d = None
    for i, Q in enumerate(chains):
        segs = [sd_capsule(P, Q[j], Q[j + 1], rads[i] * (1.12, 1.04, 0.95)[j]) for j in range(3)]
        segs.append(sd_capsule(P, stub[i][0], stub[i][1], rads[i] * 1.1))
        df = np.min(segs, 0)
        d = df if d is None else smin(d, df, 0.018)
    return d

def make_paddles(paddles, rig, coll):
    objs = []
    for pd in paddles:
        side, chains, rads, stub = pd["side"], pd["chains"], pd["rads"], pd["stub"]
        bm = bmesh.new()
        for i, Q in enumerate(chains):
            segs = [(Q[j], Q[j + 1], rads[i] * (1.12, 1.04, 0.95)[j]) for j in range(3)] + [(stub[i][0], stub[i][1], rads[i] * 1.1)]
            for a, b, r in segs:
                L = np.linalg.norm(b - a)
                for t in np.linspace(0, 1, max(2, int(L / 0.003) + 1)):
                    m = Matrix.Translation(Vector(a + (b - a) * t))
                    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r + 0.005, matrix=m)
        me = bpy.data.meshes.new("mitten" + side); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new("mitten" + side, me); coll.objects.link(o)
        rm = o.modifiers.new("vox", 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = 0.0018
        bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier="vox")
        P = co_array(o.data.vertices).astype(np.float64)
        def grad(P):
            e = 1e-4; g = np.zeros_like(P)
            for a_ in range(3):
                off = np.zeros(3); off[a_] = e
                g[:, a_] = (paddle_sdf(P + off, chains, rads, stub) - paddle_sdf(P - off, chains, rads, stub)) / (2 * e)
            return g
        for _ in range(12):
            g = grad(P); P -= (paddle_sdf(P, chains, rads, stub) / np.maximum(np.sum(g * g, 1), 1e-9))[:, None] * g
        o.data.vertices.foreach_set("co", P.astype(np.float32).ravel())
        for p in o.data.polygons: p.use_smooth = True
        groups = {}
        def add(bn, idx, w):
            g = groups.get(bn) or o.vertex_groups.new(name=bn); groups[bn] = g
            for vi, wi in zip(idx, w):
                if wi > 1e-3: g.add([int(vi)], float(wi), 'ADD')
        best = np.full(len(P), np.inf); fk = np.zeros(len(P), int); sj = np.zeros(len(P), int); st = np.zeros(len(P))
        for i, Q in enumerate(chains):
            for j in range(3):
                a, b = Q[j], Q[j + 1]; ba = b - a; t = np.clip(((P - a) @ ba) / (ba @ ba), 0, 1)
                d = np.linalg.norm(P - a - t[:, None] * ba, axis=1)
                s = d < best; best[s] = d[s]; fk[s] = i; sj[s] = j; st[s] = t[s]
        for vi in range(len(P)):
            k, j, t = fk[vi] + 2, sj[vi], st[vi]
            ws = {f"finger{k}-{j + 1}{side}": 1.0}
            if t < 0.2:
                prev = f"finger{k}-{j}{side}" if j > 0 else (f"metacarpal{k - 1}{side}")
                u = 0.5 + 0.5 * t / 0.2; ws = {f"finger{k}-{j + 1}{side}": u, prev: 1 - u}
            elif t > 0.8 and j < 2:
                u = 0.5 + 0.5 * (1 - t) / 0.2; ws = {f"finger{k}-{j + 1}{side}": u, f"finger{k}-{j + 2}{side}": 1 - u}
            for bn, w in ws.items(): add(bn, [vi], [w])
        C = np.zeros_like(P)
        for i, Q in enumerate(chains):
            sel = fk == i
            C[sel], _ = closest_on_poly(P[sel], Q)
        set_key(o, "open", C + (P - C) * 0.72)
        o.parent = rig
        am = o.modifiers.new("Armature", 'ARMATURE'); am.object = rig
        objs.append(o)
    return objs

def breath_key(X, N, B, names, W):
    chest = wsum(names, W, lambda n: n in ("spine01", "spine02", "breast.L", "breast.R"))
    belly = wsum(names, W, lambda n: n in ("spine03", "spine04"))
    sh = wsum(names, W, lambda n: n.startswith("clavicle") or n.startswith("shoulder01"))
    front = smooth01(-0.2, 0.7, -N[:, 1])
    side = smooth01(0.1, 0.9, np.abs(N[:, 0]))
    amt = (0.0065 * chest * (0.35 + 0.65 * front) + 0.0045 * belly * front + 0.0012 * chest * side) * B
    return X + N * amt[:, None] + np.array([0, 0, 0.0018]) * (sh * B)[:, None]

EXPR = {"blinkL": [("eye-left-closure", 1.0)], "blinkR": [("eye-right-closure", 1.0)],
        "squint": [("eye-left-slit", 0.8), ("eye-right-slit", 0.8), ("mouth-corner-puller", 0.15)],
        "smile": [("mouth-corner-puller", 0.75), ("mouth-elevation", 0.12), ("eye-left-slit", 0.18), ("eye-right-slit", 0.18)],
        "jawOpen": [("mouth-open", 1.0)]}
RACE = {"caucasian": 0.82, "asian": 0.08, "african": 0.10}

def expression_deltas(body):
    _, TargetService, _, _ = mpfb()
    root = os.path.join(os.path.dirname(sys.modules["bl_ext.user_default.mpfb"].__file__), "data", "targets", "expression", "units")
    if not body.data.shape_keys: body.shape_key_add(name="Basis", from_mix=False)
    base = co_array(body.data.shape_keys.key_blocks[0].data)
    cache = {}
    def unit(u):
        if u not in cache:
            acc = np.zeros_like(base)
            for race, w in RACE.items():
                kb = TargetService.load_target(body, os.path.join(root, race, u + ".target.gz"), weight=0.0, name="tmp_" + u)
                acc += w * (co_array(kb.data) - base)
                body.shape_key_remove(kb)
            cache[u] = acc
        return cache[u]
    return {k: sum(w * unit(u) for u, w in parts) for k, parts in EXPR.items()}

def mhclo_fit(mhclo, Xb):
    def size(sc, ax):
        return abs(Xb[sc[0], ax] - Xb[sc[1], ax]) / sc[2]
    xs, ys, zs = size(mhclo.x_scale, 0), size(mhclo.y_scale, 2), size(mhclo.z_scale, 1)
    n = len(mhclo.verts); out = np.empty((n, 3))
    for i in range(n):
        d = mhclo.verts[i]; (a, b, c), (wa, wb, wc), off = d["verts"], d["weights"], d["offsets"]
        out[i] = wa * Xb[a] + wb * Xb[b] + wc * Xb[c] + np.array([off[0] * xs, off[1] * zs, off[2] * ys])
    return out

def load_mhclo(rel):
    _, _, _, Mhclo = mpfb()
    m = Mhclo(); m.load(os.path.join(MPFB_USER, rel)); return m

def boundary_loops(bm):
    adj = {}
    for e in bm.edges:
        if e.is_boundary:
            a, b = e.verts; adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen, loops = set(), []
    for v0 in adj:
        if v0 in seen: continue
        loop, prev, cur = [v0], None, v0; seen.add(v0)
        while True:
            nxt = [w for w in adj[cur] if w is not prev and w not in seen]
            if not nxt: break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        loops.append(loop)
    return loops

def edge_forward(a, b):
    e = next(e for e in a.link_edges if e.other_vert(a) is b)
    f = e.link_faces[0]
    for l in f.loops:
        if l.vert is a and l.link_loop_next.vert is b: return True
    return False

def extrude_rings(bm, loop, rings, closed, uvl, flag):
    prev = loop; n = len(loop)
    fwd = [edge_forward(loop[i], loop[(i + 1) % n]) if (closed or i < n - 1) else True for i in range(n)]
    uv_of = {}
    for v in loop:
        l = v.link_loops[0] if v.link_loops else None
        uv_of[v] = l[uvl].uv.copy() if l else (0, 0)
    newverts = []
    for ring in rings:
        cur = [bm.verts.new(p) for p in ring]
        for v, src in zip(cur, loop): uv_of[v] = uv_of[src]; v[flag] = 1.0
        newverts += cur
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            quad = [prev[j], prev[i], cur[i], cur[j]] if fwd[i] else [prev[i], prev[j], cur[j], cur[i]]
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            for l in f.loops: l[uvl].uv = uv_of[l.vert]
        prev = cur
    return newverts

def roll_cuff(bm, loop, axis, uvl, flag, width=0.05, lip=0.011, seed=0):
    P = np.array([v.co[:] for v in loop]); c0 = P.mean(0)
    rad = P - c0; rad -= np.outer(rad @ axis, axis); R = nrm_rows(rad)
    ang = np.arctan2(R @ np.cross(axis, R[0]), R @ R[0])
    wob = 1 + 0.18 * np.sin(3 * ang + seed) + 0.08 * np.sin(7 * ang + 2 * seed)
    prof = [(0.35, -0.0005), (0.75, -0.004), (1.0, -0.012), (1.0, -0.26), (0.95, -0.55), (0.85, -0.85), (0.5, -1.0), (0.15, -1.02)]
    rings = []
    for rr, aa in prof:
        a_ = aa if aa > -0.02 else aa * width
        rings.append([tuple(P[i] + R[i] * lip * rr * wob[i] + axis * a_) for i in range(len(loop))])
    return extrude_rings(bm, loop, rings, True, uvl, flag)

def bvh_of(o, keep=None):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world)
    if keep is not None:
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context='VERTS')
    t = bvhtree.BVHTree.FromBMesh(bm); bm.free(); return t

def outer_radius(bvhs, origin, d, maxd=0.6):
    best = 0.0
    for t in bvhs:
        o = Vector(origin); dv = Vector(d); travelled = 0.0
        for _ in range(8):
            hit = t.ray_cast(o, dv, maxd - travelled)
            if hit[0] is None: break
            travelled += hit[3] + 1e-4; best = max(best, travelled); o = hit[0] + dv * 1e-4
    return best

def make_clothes(rig, body, B):
    suit = O("suit")
    for kind in ("shirt", "pants"):
        o = suit.copy(); o.data = suit.data.copy(); o.name = o.data.name = kind
        bpy.context.scene.collection.objects.link(o)
        bm = bmesh.new(); bm.from_mesh(o.data)
        uvl = bm.loops.layers.uv.active
        kill = []
        for f in bm.faces:
            u = sum(l[uvl].uv.x for l in f.loops) / len(f.loops); v = sum(l[uvl].uv.y for l in f.loops) / len(f.loops)
            k = "shoe" if (u < .33 and v > .72) or (u > .72 and v > .8) else ("pants" if .35 < u < .73 else "shirt")
            if k != kind: kill.append(f)
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bm.to_mesh(o.data); bm.free()
    bpy.data.objects.remove(suit)
    shirt, pants = O("shirt"), O("pants")
    pants_bvh = bvh_of(pants); body_bvh = bvh_of(body, B)

    bm = bmesh.new(); bm.from_mesh(shirt.data); uvl = bm.loops.layers.uv.active
    flag = bm.verts.layers.float.new("newgeo")
    for v in bm.verts:
        z = v.co.z
        loose = 0.011 * smooth01(1.2, 1.0, z)
        if loose > 0 and abs(v.co.x) < 0.25:
            r = Vector((v.co.x, v.co.y - 0.02, 0));
            if r.length > 1e-6: v.co += r.normalized() * loose
    for side in (1, -1):
        sfx = ".L" if side > 0 else ".R"
        El, Wr = bone_head(rig, "lowerarm01" + sfx), bone_head(rig, "wrist" + sfx)
        axis = nrm(Wr - El); L = np.linalg.norm(Wr - El); sc = 0.34 * L
        s = lambda co: float(np.dot(np.array(co) - El, axis))
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(v.co.x * side > 0.25 and s(v.co) > sc for v in f.verts)], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        loop = max((lp for lp in boundary_loops(bm) if all(v.co.x * side > 0.25 for v in lp)), key=len)
        for v in loop: v.co -= Vector(axis * (s(v.co) - sc))
        roll_cuff(bm, loop, -axis, uvl, flag, width=0.048, lip=0.012, seed=1.3 * side)
    zb = bone_head(rig, "clavicle.L")[2] - 0.062
    neck_y = bone_head(rig, "neck01")[1]
    def in_v(co): return co.y < neck_y - 0.03 and co.z > zb and abs(co.x) < 0.003 + (co.z - zb) * 0.62
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if in_v(f.calc_center_median())], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    for v in bm.verts:
        if not v.is_boundary or v.co.y > neck_y - 0.025 or v.co.z < zb - 0.01: continue
        tgt = 0.003 + max(v.co.z - zb, 0) * 0.62
        if abs(abs(v.co.x) - tgt) < 0.016: v.co.x = math.copysign(tgt, v.co.x if v.co.x != 0 else 1)
    sbvh = bvhtree.BVHTree.FromBMesh(bm)
    neck_loop = max(boundary_loops(bm), key=lambda lp: np.mean([v.co.z for v in lp]))
    vi = [i for i, v in enumerate(neck_loop) if v.co.y < neck_y - 0.02 and v.co.z < zb + 0.14]
    if vi:
        n = len(neck_loop); mark = np.zeros(n, bool); mark[vi] = True
        start = next(i for i in range(n) if mark[i] and not mark[i - 1])
        seq, k = [], 0
        while k < n and mark[(start + k) % n]: seq.append(neck_loop[(start + k) % n]); k += 1
        rings = []
        for frac in (0.0, 0.5, 1.0):
            ring = []
            for v in seq:
                side = 1.0 if v.co.x >= 0 else -1.0
                w = 0.03 * smooth01(zb, zb + 0.1, v.co.z) * frac
                q = v.co + Vector((side * w, -0.002, -0.35 * w))
                loc, nn, _, _ = sbvh.find_nearest(q)
                if loc is not None:
                    if nn.y > 0: nn = -nn
                    q = loc + nn * (0.0025 + 0.002 * frac)
                ring.append(tuple(q))
            rings.append(ring)
        extrude_rings(bm, seq, rings, False, uvl, flag)
    loops = boundary_loops(bm)
    hem = min(loops, key=lambda lp: np.mean([v.co.z for v in lp]))
    P = np.array([v.co[:] for v in hem]); yc = 0.02
    ang = np.arctan2(P[:, 0], -(P[:, 1] - yc))
    drop = 0.11 + 0.05 * np.cos(ang) ** 2
    rings = []
    for k in range(1, 7):
        t = k / 6; ring = []
        for i, p in enumerate(P):
            z = p[2] - drop[i] * t
            d = np.array([p[0], p[1] - yc, 0]); d = nrm(d)
            r_out = outer_radius([pants_bvh, body_bvh], (0, yc, z), tuple(d))
            r0 = np.hypot(p[0], p[1] - yc)
            r_out = min(r_out, r0 + 0.035)
            r = max(r0 + 0.012 * t + 0.004 * math.sin(6 * ang[i] + 1.3) * t, r_out + 0.009)
            ring.append((d[0] * r, yc + d[1] * r, z))
        rings.append(ring)
    extrude_rings(bm, hem, rings, True, uvl, flag)
    bm.to_mesh(shirt.data); bm.free()

    bm = bmesh.new(); bm.from_mesh(pants.data); uvl = bm.loops.layers.uv.active
    flag = bm.verts.layers.float.new("newgeo")
    for side in (1, -1):
        sfx = ".L" if side > 0 else ".R"
        hip, knee, ank = bone_head(rig, "upperleg01" + sfx), bone_head(rig, "lowerleg01" + sfx), bone_head(rig, "foot" + sfx)
        for v in bm.verts:
            if v.co.x * side <= 0.01 or v.co.z > hip[2] - 0.03: continue
            z = v.co.z
            a, b = (hip, knee) if z > knee[2] else (knee, ank)
            t = np.clip((z - a[2]) / (b[2] - a[2]), 0, 1); c = a + (b - a) * t
            d = np.array([v.co.x - c[0], v.co.y - c[1], 0]); d = nrm(d)
            amt = 0.017 * smooth01(hip[2] - 0.03, knee[2], z) + 0.006 * smooth01(knee[2], ank[2], z)
            v.co += Vector(d * amt)
    zc = bone_head(rig, "foot.L")[2] + 0.06
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(v.co.z < zc for v in f.verts)], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    for lp in boundary_loops(bm):
        if np.mean([v.co.z for v in lp]) < zc + 0.05:
            for v in lp: v.co.z = zc
            roll_cuff(bm, lp, np.array([0, 0, 1.0]), uvl, flag, width=0.042, lip=0.0075, seed=0.7 * np.sign(lp[0].co.x))
    bm.to_mesh(pants.data); bm.free()
    return shirt, pants

def transfer_weights(src, dst):
    for g in list(dst.vertex_groups): dst.vertex_groups.remove(g)
    for g in src.vertex_groups: dst.vertex_groups.new(name=g.name)
    mod = dst.modifiers.new("wt", 'DATA_TRANSFER')
    mod.object = src; mod.use_vert_data = True; mod.data_types_verts = {'VGROUP_WEIGHTS'}
    mod.vert_mapping = 'POLYINTERP_NEAREST'; mod.layers_vgroup_select_src = 'ALL'; mod.layers_vgroup_select_dst = 'NAME'
    bpy.context.view_layer.objects.active = dst
    bpy.ops.object.modifier_move_to_index(modifier="wt", index=0)
    bpy.ops.object.modifier_apply(modifier="wt")
    bones = {b.name for b in dst.parent.data.bones}
    for g in list(dst.vertex_groups):
        if g.name not in bones: dst.vertex_groups.remove(g)
    bpy.ops.object.select_all(action='DESELECT'); dst.select_set(True)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
    names, Wt = vg_matrix(dst)
    Ws = smooth_field(Wt, edges_of(dst.data), np.ones(len(Wt)), 3, lam=0.5, mu=None)
    for gi, g in enumerate(dst.vertex_groups):
        col = Ws[:, gi]; nz = np.nonzero(col > 1e-4)[0]
        g.remove(list(range(len(col))))
        for vi in nz: g.add([int(vi)], float(col[vi]), 'REPLACE')
    bpy.context.view_layer.objects.active = dst
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    names, Wt = vg_matrix(dst)
    tot = Wt.sum(1); bad = np.nonzero(tot < 0.99)[0]; good = np.nonzero(tot >= 0.99)[0]
    if len(bad) and len(good):
        P = co_array(dst.data.vertices)
        kd = kdtree.KDTree(len(good))
        for i, j in enumerate(good): kd.insert(P[j], i)
        kd.balance()
        for vi in bad:
            src_i = good[kd.find(P[vi])[1]]
            for gi, g in enumerate(dst.vertex_groups):
                if Wt[src_i, gi] > 0: g.add([int(vi)], float(Wt[src_i, gi]), 'REPLACE')
                elif Wt[vi, gi] > 0: g.remove([int(vi)])
    log("weights", dst.name, "re-bound", int(len(bad)))

def subdivide_with_keys(o, levels=1):
    keys = list(o.data.shape_keys.key_blocks) if o.data.shape_keys else []
    for m in o.modifiers: m.show_viewport = False
    sub = o.modifiers.new("sub", 'SUBSURF'); sub.levels = levels; sub.render_levels = levels
    sub.show_viewport = True
    pos = {}
    for i, k in enumerate(keys):
        for k2 in keys: k2.value = 0.0
        if i > 0: k.value = 1.0
        dg = bpy.context.evaluated_depsgraph_get(); dg.update()
        ev = o.evaluated_get(dg); me = ev.to_mesh(); pos[k.name] = co_array(me.vertices); ev.to_mesh_clear()
    names = [k.name for k in keys]
    if keys: o.shape_key_clear()
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_move_to_index(modifier="sub", index=0)
    bpy.ops.object.modifier_apply(modifier="sub")
    for m in o.modifiers: m.show_viewport = True
    for nm in names: set_key(o, nm, pos[nm]) if nm != names[0] else o.shape_key_add(name=nm, from_mix=False)

def delete_verts(o, sel):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(sel)[0]], context='VERTS')
    bm.to_mesh(o.data); bm.free()

def geodesic(X, E, src, seeds_w=None):
    n = len(X); adj = [[] for _ in range(n)]
    L = np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1)
    for (a, b), l in zip(E, L): adj[a].append((b, l)); adj[b].append((a, l))
    dist = np.full(n, np.inf); dist[src] = 0; pq = [(0.0, src)]
    while pq:
        d, a = heapq.heappop(pq)
        if d > dist[a]: continue
        for b, l in adj[a]:
            nd = d + l
            if nd < dist[b]: dist[b] = nd; heapq.heappush(pq, (nd, b))
    return dist

def build_final():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(SCRATCH, "base.blend"))
    rig, body = O("rig"), O("body")
    for m in list(body.modifiers):
        if m.type == 'MASK': body.modifiers.remove(m)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for m in list(o.modifiers):
                if m.type == 'MASK': o.modifiers.remove(m)
    me = body.data
    if not me.shape_keys: body.shape_key_add(name="Basis", from_mix=False)
    X = co_array(me.vertices).astype(np.float64); N = vnormals(me).astype(np.float64); E = edges_of(me)
    names, W = vg_matrix(body)
    B = W[:, names.index("body")] > 0.5
    head = descendants(rig, "head")
    hw = wsum(names, W, lambda n: n in head)
    ex = expression_deltas(body)
    for k, d in ex.items():
        dx = d[:, 0][np.abs(d).sum(1) > 1e-5]
        log("expr", k, "verts", int((np.abs(d).sum(1) > 1e-5).sum()), "mean x", float(np.mean(X[np.abs(d).sum(1) > 1e-5, 0])) if len(dx) else 0)
    keys = {k: X + d for k, d in ex.items()}
    keys["breath"] = breath_key(X, N, B, names, W)
    e = egg_params(X, B, hw > 0.98, rig)
    keys["egg"] = egg_key(X + ex["blinkL"] + ex["blinkR"], N, B, hw, e, E)
    keys["mitten"], hand_mask, paddles = mitten_key(X, B, names, W, rig, E)
    smooth_mask = B * (1 - smooth01(0.2, 0.8, hw)) * (1 - hand_mask)
    keys["porcelain"] = smooth_field(X, E, smooth_mask, 12)
    for part, rel, name in BODY_PARTS:
        if name == "suit": continue
        o = O(name); mh = load_mhclo(rel)
        base = mhclo_fit(mh, X); cur = co_array(o.data.vertices)
        log("fit check", name, float(np.abs(base - cur).max()))
        for k in ex:
            P = mhclo_fit(mh, keys[k])
            if name != "eyes" and np.abs(P - base).max() > 2e-5: set_key(o, k, cur + (P - base))
    for k in ["blinkL", "blinkR", "squint", "smile", "jawOpen", "breath", "egg", "mitten", "porcelain"]:
        set_key(body, k, keys[k])
    shirt, pants = make_clothes(rig, body, B)
    make_paddles(paddles, rig, bpy.context.scene.collection)
    delete_verts(body, ~B)
    for o in (shirt, pants):
        transfer_weights(body, o)
    kb = body.data.shape_keys.key_blocks
    Xb = co_array(kb["Basis"].data); Db = co_array(kb["breath"].data) - Xb
    kd = kdtree.KDTree(len(Xb))
    for i, p in enumerate(Xb): kd.insert(p, i)
    kd.balance()
    for o in (shirt, pants):
        P = co_array(o.data.vertices)
        D = np.array([np.mean([Db[j] for _, j, _ in kd.find_n(p, 4)], 0) for p in P])
        if o.name == "shirt": set_key(o, "breath", P + D)
    rig["noise_egg"] = json.dumps({k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in e.items()})
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SCRATCH, "final_pre.blend"))
    log("final_pre saved", {o.name: len(o.data.vertices) for o in bpy.data.objects if o.type == 'MESH'})

def scalp_density(X, eye, cy):
    phi = np.abs(np.arctan2(X[:, 0], -(X[:, 1] - cy)))
    K = np.array([[0, .066], [.45, .060], [.75, .045], [1.0, .025], [1.2, -.008], [1.33, -.014], [1.42, .02], [1.62, .02],
                  [1.8, -.02], [2.2, -.055], [2.6, -.075], [math.pi, -.082]])
    H = np.interp(phi, K[:, 0], K[:, 1])
    return smooth01(-0.008, 0.004, X[:, 2] - eye[2] - H)

def grow_strands(roots, norms, dirs, lengths, lift, surf_bvh, segs=6, gravity=0.25, max_off=None, rng=None):
    n = len(roots); out = np.zeros((n, segs + 1, 3)); out[:, 0] = roots
    d = dirs * np.cos(lift)[:, None] + norms * np.sin(lift)[:, None]
    for i in range(n):
        p = Vector(roots[i]); v = Vector(d[i]); L = lengths[i] / segs
        for s in range(1, segs + 1):
            t = s / segs
            v = (v + Vector((0, 0, -gravity * t)) * 0.35).normalized()
            q = p + v * L
            loc, nn, _, dist = surf_bvh.find_nearest(q)
            if loc is not None:
                off = (q - loc).dot(nn)
                lo, hi = 0.0012 + 0.001 * t, max_off(t) if max_off else 0.015
                if off < lo: q = q + nn * (lo - off)
                elif off > hi: q = q - nn * (off - hi) * 0.8
            v = (q - p).normalized(); p = q; out[i, s] = q[:]
    return out

def strand_mesh(name, S, width_root, width_tip, coll, bone, rig, extra=None, rootn=None):
    n, m, _ = S.shape
    V = np.repeat(S.reshape(-1, 3), 2, axis=0)
    T = np.zeros_like(S); T[:, 1:-1] = S[:, 2:] - S[:, :-2]; T[:, 0] = S[:, 1] - S[:, 0]; T[:, -1] = S[:, -1] - S[:, -2]
    T = nrm_rows(T.reshape(-1, 3)); T = np.repeat(T, 2, axis=0)
    faces = []
    for i in range(n):
        b = i * m * 2
        for s in range(m - 1):
            a0, a1, c0, c1 = b + 2 * s, b + 2 * s + 1, b + 2 * s + 2, b + 2 * s + 3
            faces.append((a0, c0, c1, a1))
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], faces); me.update()
    o = bpy.data.objects.new(name, me); coll.objects.link(o)
    uv = me.uv_layers.new(name="UVMap")
    tt = np.tile(np.repeat(np.linspace(0, 1, m), 2), n); side = np.tile([-1.0, 1.0], n * m)
    lv = np.array([l.vertex_index for l in me.loops])
    uv.data.foreach_set("uv", np.stack([tt[lv], side[lv]], 1).astype(np.float32).ravel())
    a = me.attributes.new("_tan", 'FLOAT_VECTOR', 'POINT'); a.data.foreach_set("vector", T.astype(np.float32).ravel())
    col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    rnd = np.repeat(extra if extra is not None else np.zeros((n, 4)), m * 2, axis=0)
    col.data.foreach_set("color", rnd.astype(np.float32).ravel())
    g = o.vertex_groups.new(name=bone); g.add(list(range(len(V))), 1.0, 'REPLACE')
    o.parent = rig; am = o.modifiers.new("Armature", 'ARMATURE'); am.object = rig
    o["noise_strand_width"] = [width_root, width_tip]
    if rootn is not None:
        a = me.attributes.new("_rootn", 'FLOAT_VECTOR', 'POINT')
        a.data.foreach_set("vector", np.repeat(rootn, m * 2, axis=0).astype(np.float32).ravel())
    return o

def scalp_samples(body, X, N, dens, NS, rng):
    tri = []
    for p in body.data.polygons:
        vs = list(p.vertices)
        if max(dens[vs]) <= 0.02: continue
        for k in range(1, len(vs) - 1): tri.append((vs[0], vs[k], vs[k + 1]))
    tri = np.array(tri)
    A = 0.5 * np.linalg.norm(np.cross(X[tri[:, 1]] - X[tri[:, 0]], X[tri[:, 2]] - X[tri[:, 0]]), axis=1)
    w = A * dens[tri].mean(1); w /= w.sum()
    pick = rng.choice(len(tri), NS, p=w)
    r1, r2 = rng.random(NS), rng.random(NS); s1 = np.sqrt(r1)
    bc = np.stack([1 - s1, s1 * (1 - r2), s1 * r2], 1)
    P = np.einsum("ij,ijk->ik", bc, X[tri[pick]]); Nn = nrm_rows(np.einsum("ij,ijk->ik", bc, N[tri[pick]]))
    return P, Nn, np.einsum("ij,ij->i", bc, dens[tri[pick]])

def comb_dir(P, Nn, c):
    rel = P - c
    up = smooth01(0.012, 0.06, rel[:, 2])
    crown = c + np.array([0.01, 0.05, 0.078])
    g = P - crown; g[:, 2] *= 0.2
    d = nrm_rows(g) * up[:, None] + nrm_rows(np.tile([0.0, 0.55, -1.0], (len(P), 1))) * (1 - up)[:, None]
    front = smooth01(-0.035, -0.08, rel[:, 1]) * smooth01(0.0, 0.045, rel[:, 2])
    d = d + np.array([-0.55, 0.35, 0.9]) * (1.4 * front)[:, None]
    d -= Nn * np.sum(d * Nn, 1)[:, None]
    return nrm_rows(d), up, front

def nearest_on(sb, Q):
    loc = np.empty_like(Q); nn = np.empty_like(Q)
    for i, q in enumerate(Q):
        l, n, _, _ = sb.find_nearest(Vector(q)); loc[i] = l[:]; nn[i] = n[:]
    return loc, nn

def turn_about(g, nn, ang):
    return g * np.cos(ang)[:, None] + np.cross(nn, g) * np.sin(ang)[:, None]

def grow_locks(roots, nr, L, lift, lo_hi, follow, turn, sb, c, segs=9, gravity=0.12):
    n = len(roots); out = np.zeros((n, segs + 1, 3)); out[:, 0] = roots
    d0, _, _ = comb_dir(roots, nr, c)
    d0 = turn_about(d0, nr, turn)
    v = nrm_rows(d0 * np.cos(lift)[:, None] + nr * np.sin(lift)[:, None])
    p = roots.copy()
    for s in range(1, segs + 1):
        t = s / segs
        q = p + v * (L / segs)[:, None]
        loc, nn = nearest_on(sb, q)
        off = np.sum((q - loc) * nn, 1); lo, hi = lo_hi(t)
        q += nn * (np.maximum(lo - off, 0) - np.maximum(off - hi, 0) * 0.8)[:, None]
        g, _, _ = comb_dir(q, nn, c)
        g = turn_about(g, nn, turn)
        v = nrm_rows(nrm_rows(q - p) + follow[:, None] * g + np.array([0, 0, -gravity * t]))
        p = q; out[:, s] = q
    return out

def groom(body, rig, rng, NR=9000, m=8):
    X = co_array(body.data.vertices).astype(np.float64); N = vnormals(body.data).astype(np.float64)
    eye = (bone_head(rig, "eye.L") + bone_head(rig, "eye.R")) / 2
    e = json.loads(rig["noise_egg"]); c = np.array(e["center"])
    dens = scalp_density(X, eye, c[1])
    sb = bvh_of(body)
    P, Np, dp = scalp_samples(body, X, N, dens, 40000, rng)
    _, upP, _ = comb_dir(P, Np, c)
    rad = 0.0085 + 0.0035 * upP
    cell = 0.012; grid = {}; cent = []
    for i in rng.permutation(len(P)):
        if dp[i] < 0.25: continue
        k = tuple((P[i] // cell).astype(int)); ok = True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                        if np.linalg.norm(P[j] - P[i]) < max(rad[i], rad[j]): ok = False; break
                    if not ok: break
                if not ok: break
            if not ok: break
        if ok: grid.setdefault(k, []).append(i); cent.append(i)
    cent = np.array(cent); NL = len(cent)
    kd = kdtree.KDTree(NL)
    for i, j in enumerate(cent): kd.insert(P[j], i)
    kd.balance()
    lr, ln = P[cent], Np[cent]
    _, up, front = comb_dir(lr, ln, c)
    rel = lr - c
    phi = np.abs(np.arctan2(rel[:, 0], -rel[:, 1]))
    nape = smooth01(-0.02, -0.075, rel[:, 2])
    Lside = np.interp(phi, [0, 1.2, 1.7, 2.3, math.pi], [.012, .011, .011, .013, .014]) * (1 - 0.5 * nape)
    Ltop = np.interp(phi, [0, .5, 1.2, 2.0, math.pi], [.056, .052, .045, .036, .03])
    L = (Lside + (Ltop - Lside) * up ** 1.5) * rng.uniform(0.88, 1.1, NL)
    lift = (0.12 + 0.28 * up + 0.3 * front) * rng.uniform(0.75, 1.2, NL)
    follow = 0.6 - 0.15 * front
    hi0 = 0.0025 + 0.002 * up + 0.002 * front; hi1 = 0.003 + 0.01 * up + 0.003 * front
    turn = rng.normal(0, 0.1 + 0.14 * up * (1 - 0.6 * front))
    guides = grow_locks(lr, ln, L, lift, lambda t: (0.0012 + 0.0008 * t, hi0 + hi1 * t ** 0.7), follow, turn, sb, c)
    log("hair locks", NL, "mean length", round(float(L.mean()), 4))
    NR = int(NR)
    R, Rn, dr = scalp_samples(body, X, N, dens, int(NR * 1.6), rng)
    keep = rng.random(len(R)) < dr ** 0.6
    R, Rn, dr = R[keep][:NR], Rn[keep][:NR], dr[keep][:NR]; n = len(R)
    own = np.array([kd.find(p)[1] for p in R])
    segs = guides.shape[1] - 1
    t = np.linspace(0, 1, m)
    ls = rng.uniform(0.72, 1.04, n) * (0.55 + 0.45 * dr ** 0.5)
    u = np.clip(t[None, :] * ls[:, None] * segs, 0, segs)
    i0 = np.minimum(np.floor(u).astype(int), segs - 1); fu = (u - i0)[:, :, None]
    Gi = guides[own]
    ar = np.arange(n)[:, None]
    Gt = Gi[ar, i0] * (1 - fu) + Gi[ar, i0 + 1] * fu
    clump = rng.uniform(0.68, 0.92, NL)[own]
    off0 = R - Gi[:, 0]
    S = Gt + off0[:, None, :] * (1 - clump[:, None] * t[None, :] ** 1.3)[:, :, None]
    layer = rng.uniform(-0.2, 1.0, n) * (0.0008 + 0.0022 * up[own] + 0.001 * front[own])
    S += Rn[:, None, :] * (layer[:, None] * np.sin(np.pi * 0.5 * t)[None, :])[:, :, None]
    side = nrm_rows(np.cross(Rn, rng.normal(size=(n, 3))))
    wav = 0.0005 * np.sin(t[None, :] * rng.uniform(2, 5, n)[:, None] + rng.uniform(0, 6.3, n)[:, None]) * t[None, :]
    S += side[:, None, :] * wav[:, :, None]
    loc, nn = nearest_on(sb, S.reshape(-1, 3))
    off = np.sum((S.reshape(-1, 3) - loc) * nn, 1)
    lo = np.tile(0.0010 + 0.0008 * t, n)
    S = (S.reshape(-1, 3) + nn * np.maximum(lo - off, 0)[:, None]).reshape(n, m, 3)
    off = np.maximum(off, lo)
    ck = np.floor(loc / 0.008).astype(int); cmax = {}
    for k, o in zip(map(tuple, ck), off): cmax[k] = max(cmax.get(k, 0.0), o)
    top = np.array([max(cmax.get((a + dx, b + dy, cc + dz), 0.0) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1))
                    for a, b, cc in ck])
    depth = np.clip((off - 0.001) / np.maximum(top - 0.001, 0.002), 0, 1)
    depth = 1 - (1 - depth) * np.repeat(dr, m) ** 1.5
    wscale = rng.uniform(0.75, 1.25, n) * (0.45 + 0.55 * dr) * (0.8 + 0.2 * up[own])
    return dict(S=S, R=R, Rn=Rn, dr=dr, depth=depth, wscale=wscale, own=own, lockrand=rng.random(NL)[own], guides=guides,
                up=up[own], X=X, dens=dens)

def make_hair(body, rig, coll, rng):
    g = groom(body, rig, rng)
    S, R, Rn, depth, X, dens = g["S"], g["R"], g["Rn"], g["depth"], g["X"], g["dens"]
    n, m = S.shape[:2]
    extra = np.stack([rng.random(n), g["wscale"], g["lockrand"], np.ones(n)], 1)
    hair = strand_mesh("hair", S, 0.0016, 0.00035, coll, "head", rig, extra, Rn)
    names, W = vg_matrix(body)
    bones = [i for i, nm in enumerate(names) if nm in rig.data.bones and rig.data.bones[nm].use_deform]
    kdb = kdtree.KDTree(len(X))
    for i, p in enumerate(X): kdb.insert(p, i)
    kdb.balance()
    Wr = W[[kdb.find(p)[1] for p in R]][:, bones]
    Wr /= np.maximum(Wr.sum(1, keepdims=True), 1e-6)
    hair.vertex_groups.clear()
    for j, bi in enumerate(bones):
        nz = np.nonzero(Wr[:, j] > 1e-3)[0]
        if not len(nz): continue
        g = hair.vertex_groups.new(name=names[bi])
        for r in nz: g.add(list(range(r * m * 2, (r + 1) * m * 2)), float(Wr[r, j]), 'REPLACE')
    a = hair.data.attributes.new("_root", 'FLOAT_VECTOR', 'POINT')
    a.data.foreach_set("vector", np.repeat(R, m * 2, axis=0).astype(np.float32).ravel())
    a = hair.data.attributes.new("_ao", 'FLOAT', 'POINT')
    a.data.foreach_set("value", np.repeat(depth, 2).astype(np.float32))
    log("hair ribbons", n, "depth mean", round(float(depth.mean()), 3))
    return hair, dens

def make_brows(body, rig, coll, rng):
    src = O("brows"); me = src.data
    img = next(n.image for m in me.materials for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image)
    W_, H_ = img.size; px = np.array(img.pixels[:], np.float32).reshape(H_, W_, 4)
    V = co_array(me.vertices).astype(np.float64)
    uvl = me.uv_layers.active.data
    tri, tuv = [], []
    for p in me.polygons:
        li = list(p.loop_indices); vs = [me.loops[l].vertex_index for l in li]
        for k in range(1, len(vs) - 1):
            tri.append((vs[0], vs[k], vs[k + 1])); tuv.append((uvl[li[0]].uv[:], uvl[li[k]].uv[:], uvl[li[k + 1]].uv[:]))
    tri = np.array(tri); tuv = np.array(tuv)
    NS = 6000; pick = rng.integers(0, len(tri), NS)
    r1, r2 = rng.random(NS), rng.random(NS); s1 = np.sqrt(r1)
    bc = np.stack([1 - s1, s1 * (1 - r2), s1 * r2], 1)
    P = np.einsum("ij,ijk->ik", bc, V[tri[pick]]); UV = np.einsum("ij,ijk->ik", bc, tuv[pick])
    a = px[np.clip((UV[:, 1] * H_).astype(int), 0, H_ - 1), np.clip((UV[:, 0] * W_).astype(int), 0, W_ - 1), 3]
    keep = rng.random(NS) < a ** 1.5
    P = P[keep]; n = len(P)
    sb = bvh_of(body)
    nr = np.array([sb.find_nearest(Vector(p))[1][:] for p in P])
    roots = np.array([(sb.find_nearest(Vector(p))[0] + sb.find_nearest(Vector(p))[1] * 0.0004)[:] for p in P])
    side = np.sign(P[:, 0]); medial = smooth01(0.035, 0.012, np.abs(P[:, 0]))
    d = np.stack([side * (1 - 0.6 * medial), np.zeros(n), 0.25 + 0.9 * medial], 1)
    d -= nr * np.sum(d * nr, 1)[:, None]; d = nrm_rows(d)
    S = grow_strands(roots, nr, d, rng.uniform(0.006, 0.011, n), np.full(n, 0.25), sb, segs=4, gravity=0.0,
                     max_off=lambda t: 0.0012 + 0.0015 * t)
    o = strand_mesh("browhair", S, 0.00013, 0.00005, coll, "head", rig, np.stack([rng.random(n), np.zeros(n), np.zeros(n), np.ones(n)], 1), nr)
    log("brow strands", n)
    return o, roots

def body_attributes(body, rig, dens_fn):
    me = body.data
    X = co_array(me.vertices).astype(np.float64); N = vnormals(me).astype(np.float64); E = edges_of(me)
    bead = np.array(rig.data.bones["bead"].head_local)
    src = int(np.argmin(np.linalg.norm(X - bead, axis=1)))
    dist = geodesic(X, E, src)
    sb = bvh_of(body)
    thick = np.full(len(X), 0.2)
    for i in range(len(X)):
        o = Vector(X[i] - N[i] * 2e-4); hit = sb.ray_cast(o, Vector(-N[i]), 0.2)
        if hit[0] is not None: thick[i] = hit[3]
    thin = smooth01(0.035, 0.008, thick)
    e = json.loads(rig["noise_egg"]); c = np.array(e["center"])
    eye = (bone_head(rig, "eye.L") + bone_head(rig, "eye.R")) / 2
    dens = dens_fn(X, eye, c[1])
    names, W = vg_matrix(body)
    head = descendants(rig, "head"); hw = wsum(names, W, lambda n: n in head)
    face = smooth01(0.3, 0.97, hw)
    ear = (np.abs(X[:, 0]) > 0.064) & (X[:, 1] > eye[1] + 0.04) & (X[:, 2] > eye[2] - 0.055) & (X[:, 2] < eye[2] + 0.035)
    nose = (np.abs(X[:, 0]) < 0.021) & (X[:, 1] < eye[1] - 0.022) & (X[:, 2] < eye[2] - 0.03) & (X[:, 2] > eye[2] - 0.06)
    thin = np.where(hw > 0.5, thin * (ear | nose), thin)
    col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    C = np.stack([np.clip(dist / 1.25, 0, 1), thin, dens, face], 1)
    col.data.foreach_set("color", C.astype(np.float32).ravel())
    kb = me.shape_keys.key_blocks
    Pe = co_array(kb["egg"].data).astype(np.float64)
    def f(P):
        d = P - c; r = np.linalg.norm(d, axis=1); return r - egg_surface(d / r[:, None], e)
    g = np.zeros_like(Pe); h = 1e-4
    for a in range(3):
        o = np.zeros(3); o[a] = h; g[:, a] = (f(Pe + o) - f(Pe - o)) / (2 * h)
    g = nrm_rows(g)
    ea = me.attributes.new("_eggn", 'FLOAT_VECTOR', 'POINT'); ea.data.foreach_set("vector", g.astype(np.float32).ravel())
    return dist

def bake_ao(objs, occluders, rays=24, maxd=0.25, seed=3):
    bm = bmesh.new()
    for o in occluders:
        t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world)
        me = bpy.data.meshes.new("_occ"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    tree = bvhtree.BVHTree.FromBMesh(bm); bm.free()
    rng = np.random.default_rng(seed)
    u1, u2 = rng.random(rays), rng.random(rays)
    H = np.stack([np.sqrt(u1) * np.cos(2 * np.pi * u2), np.sqrt(u1) * np.sin(2 * np.pi * u2), np.sqrt(1 - u1)], 1)
    for o in objs:
        P = co_array(o.data.vertices).astype(np.float64); N = vnormals(o.data).astype(np.float64)
        ao = np.ones(len(P), np.float32)
        for i in range(len(P)):
            n = N[i]; a = np.array([1, 0, 0]) if abs(n[0]) < .9 else np.array([0, 1, 0])
            t1 = nrm(np.cross(n, a)); t2 = np.cross(n, t1)
            o0 = Vector(P[i] + n * 6e-4); hit = 0
            for d in H:
                dv = Vector(t1 * d[0] + t2 * d[1] + n * d[2])
                if tree.ray_cast(o0, dv, maxd)[0] is not None: hit += 1
            ao[i] = 1 - hit / rays
        a = o.data.attributes.new("_ao", 'FLOAT', 'POINT'); a.data.foreach_set("value", ao)
        log("ao", o.name, float(ao.mean()))

def cloth_attributes(o, body, kind):
    me = o.data
    P = co_array(me.vertices).astype(np.float64)
    Bc = np.array(body.data.color_attributes["Col"].data.foreach_get("color", np.zeros(len(body.data.vertices) * 4, np.float32)) or 0) if False else None
    bc = np.zeros(len(body.data.vertices) * 4, np.float32); body.data.color_attributes["Col"].data.foreach_get("color", bc); bc = bc.reshape(-1, 4)
    Xb = co_array(body.data.vertices)
    kd = kdtree.KDTree(len(Xb))
    for i, p in enumerate(Xb): kd.insert(p, i)
    kd.balance()
    r = np.array([bc[kd.find(p)[1], 0] for p in P])
    ng = np.zeros(len(P), np.float32)
    if "newgeo" in me.attributes: me.attributes["newgeo"].data.foreach_get("value", ng)
    z = P[:, 2]
    if kind == "shirt":
        hemz = np.percentile(z[np.abs(P[:, 0]) < 0.2], 2)
        fl = smooth01(hemz + 0.25, hemz, z) * (np.abs(P[:, 0]) < 0.3) + 0.35 * ng
    else:
        fl = 0.55 * smooth01(0.6, 0.15, z)
    col = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    col.data.foreach_set("color", np.stack([r, ng, np.clip(fl, 0, 1), np.ones(len(P))], 1).astype(np.float32).ravel())

def add_bead(rig, body, coll):
    X = co_array(body.data.vertices).astype(np.float64)
    zt = bone_head(rig, "clavicle.L")[2] - 0.105
    cand = np.nonzero((np.abs(X[:, 0]) < 0.012) & (np.abs(X[:, 2] - zt) < 0.012))[0]
    i = cand[np.argmin(X[cand, 1])]
    p = X[i] + np.array([0, 0.004, 0])
    bpy.context.view_layer.objects.active = rig; rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones.new("bead"); eb.head = Vector(p); eb.tail = Vector(p + np.array([0, 0, 0.03]))
    eb.parent = rig.data.edit_bones["spine01"]; eb.use_deform = True
    bpy.ops.object.mode_set(mode='OBJECT')
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.0075, matrix=Matrix.Translation(Vector(p)))
    me = bpy.data.meshes.new("bead"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("beadglass", me); coll.objects.link(o)
    for poly in me.polygons: poly.use_smooth = True
    g = o.vertex_groups.new(name="bead"); g.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
    o.parent = rig; am = o.modifiers.new("Armature", 'ARMATURE'); am.object = rig
    return o

def tex_path(rel): return os.path.join(MPFB_USER, rel)

def make_material(name, base=None, normal=None, orm=None, alpha=False, color=(0.8, 0.8, 0.8, 1)):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]; bsdf.inputs["Base Color"].default_value = color
    def img(path, non_color=False):
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(path, check_existing=True)
        if non_color: n.image.colorspace_settings.name = "Non-Color"
        return n
    if base:
        t = img(base); nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha: nt.links.new(t.outputs["Alpha"], bsdf.inputs["Alpha"]); m.blend_method = 'HASHED' if hasattr(m, "blend_method") else None
    if normal:
        t = img(normal, True); nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(t.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if orm:
        t = img(orm, True); sp = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t.outputs["Color"], sp.inputs["Color"]); nt.links.new(sp.outputs["Green"], bsdf.inputs["Roughness"])
    return m

def skin_orm():
    out = os.path.join(SCRATCH, "skin_orm.png")
    sp = bpy.data.images.load(tex_path("skins/mindfront_aksel_skin/Aksel_Skin_SPEC.png"))
    w, h = sp.size; a = np.array(sp.pixels[:], np.float32).reshape(h, w, 4)
    s = a[:, :, 0]
    rough = np.clip(0.62 - (s - np.median(s)) * 0.9, 0.3, 0.85)
    img = bpy.data.images.new("skin_orm", w, h); img.pixels.foreach_set(np.dstack([np.ones_like(s), rough, np.zeros_like(s), np.ones_like(s)]).ravel())
    img.filepath_raw = out; img.file_format = 'PNG'; img.save()
    return out

def build_export():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(SCRATCH, "final_pre.blend"))
    rng = np.random.default_rng(7)
    rig, body, coll = O("rig"), O("body"), bpy.context.scene.collection
    add_bead(rig, body, coll)
    for o in (body, O("shirt"), O("pants")):
        subdivide_with_keys(o, 1)
        for p in o.data.polygons: p.use_smooth = True
    hair, _ = make_hair(body, rig, coll, rng)
    brow, _ = make_brows(body, rig, coll, rng)
    bpy.data.objects.remove(O("brows"))
    body_attributes(body, rig, scalp_density)
    for k in ("shirt", "pants"): cloth_attributes(O(k), body, k)
    bake_ao([body], [body])
    cb = bvh_of(O("shirt")); cp = bvh_of(O("pants"))
    Pb = co_array(body.data.vertices).astype(np.float64); Nb = vnormals(body.data).astype(np.float64)
    cov = np.zeros(len(Pb), np.float32)
    for i in range(len(Pb)):
        o = Vector(Pb[i] + Nb[i] * 1e-4); d = Vector(Nb[i])
        if cb.ray_cast(o, d, 0.03)[0] is not None or cp.ray_cast(o, d, 0.03)[0] is not None: cov[i] = 1
    a = body.data.attributes.new("_cov", 'FLOAT', 'POINT'); a.data.foreach_set("value", cov)
    log("covered", float(cov.mean()))
    bake_ao([O("shirt"), O("pants")], [body, O("shirt"), O("pants")])
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name.startswith("mitten"):
            col = o.data.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
            col.data.foreach_set("color", np.tile([0, 0, 0, 1], len(o.data.vertices)).astype(np.float32))
    mats = {
        "body": make_material("skin", arg("--skin", tex_path("skins/young_caucasian_male/young_lightskinned_male_diffuse.png")),
                              tex_path("skins/mindfront_aksel_skin/Aksel_Skin_NRM.png"), skin_orm()),
        "eyes": make_material("eye", tex_path("eyes/materials/brown_eye.png")),
        "lashes": make_material("lash", tex_path("eyelashes/eyelashes01/eyelashes01.png"), alpha=True),
        "teeth": make_material("teeth", tex_path("teeth/teeth_base/teeth.png")),
        "tongue": make_material("tongue", tex_path("tongue/tongue01/tongue01_diffuse.png")),
        "shirt": make_material("linen_shirt", None, tex_path("clothes/male_casualsuit01/male_casualsuit01_normal.png"),
                               None, color=(0.86, 0.84, 0.79, 1)),
        "pants": make_material("linen_trousers", None, tex_path("clothes/male_casualsuit01/male_casualsuit01_normal.png"),
                               None, color=(0.80, 0.77, 0.70, 1)),
        "hair": make_material("hair", color=(0.05, 0.035, 0.025, 1)), "browhair": make_material("browhair", color=(0.05, 0.035, 0.025, 1)),
        "beadglass": make_material("bead", color=(1.0, 0.55, 0.15, 1)),
        "mitten.L": make_material("porcelain_mitten"), "mitten.R": make_material("porcelain_mitten"),
    }
    for name, m in mats.items():
        o = O(name); o.data.materials.clear(); o.data.materials.append(m)
        for p in o.data.polygons: p.material_index = 0
    rig["noise_meta"] = json.dumps({
        "egg": json.loads(rig["noise_egg"]), "height": float(co_array(body.data.vertices)[:, 2].max()),
        "strand_width": {"hair": list(hair["noise_strand_width"]), "browhair": list(brow["noise_strand_width"])},
        "axes": "blender Z-up -Y-forward; glTF = (x, z, -y)"})
    for o in bpy.data.objects:
        o.select_set(o.type in ('MESH', 'ARMATURE'))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SCRATCH, "final.blend"))
    os.makedirs(ASSETS, exist_ok=True)
    out = os.path.join(ASSETS, NAME + ".glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_yup=True, export_apply=False,
                              export_skins=True, export_morph=True, export_morph_normal=True, export_morph_tangent=False,
                              export_animations=False, export_extras=True, export_attributes=True,
                              export_vertex_color='ACTIVE', export_all_vertex_colors=True,
                              export_image_format='WEBP', export_image_quality=90, export_tangents=False,
                              export_def_bones=False, export_texcoords=True, export_normals=True,
                              export_try_sparse_sk=True, export_try_omit_sparse_sk=True)
    log("exported", out, round(os.path.getsize(out) / 1e6, 1), "MB")

if __name__ == "__main__":
    if STAGE in ("base", "all"):
        build_base()
    if STAGE in ("final", "all"):
        build_final()
    if STAGE in ("export", "all"):
        build_export()
