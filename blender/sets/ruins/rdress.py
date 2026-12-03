import math
import os

import bpy
import numpy as np

import rlib
import rshot
from rlib import fbm, sstep


def _near(X, Y, pts):
    m = np.zeros_like(X)
    for (x, y, r) in pts:
        m = np.maximum(m, np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (r * r)))
    return m


def masks(clear, walls=(), wet=(), far=60.0, center=(0.0, 0.0), near=16.0):
    def cut(X, Y):
        return 1 - sstep(far * 0.6, far, np.hypot(X - center[0], Y - center[1]))

    def close(X, Y):
        return 1 - sstep(near * 0.6, near, np.hypot(X - center[0], Y - center[1]))

    def gravel(X, Y, Z):
        return (0.5 + 0.5 * fbm(X * 0.7 + 1, Y * 0.7, 3)) * (0.35 + 0.65 * clear(X, Y, Z)) * close(X, Y)

    def dry(X, Y, Z):
        patch = sstep(0.38, 0.62, fbm(X * 0.35 + 4, Y * 0.35 + 2, 4))
        return clear(X, Y, Z) * patch * (1 - _near(X, Y, wet)) * cut(X, Y) * (0.25 + 0.75 * close(X, Y))

    def green(X, Y, Z):
        return clear(X, Y, Z) * np.clip(_near(X, Y, wet) * 1.3, 0, 1) * (0.4 + 0.6 * fbm(X * 0.8, Y * 0.8 + 7, 3))

    def weeds(X, Y, Z):
        return clear(X, Y, Z) * np.clip(_near(X, Y, walls) * 1.5 + 0.15 * sstep(0.55, 0.7, fbm(X * 0.5, Y * 0.5 + 3, 3)), 0, 1) * cut(X, Y)

    def scrub(X, Y, Z):
        return clear(X, Y, Z) * sstep(0.6, 0.72, fbm(X * 0.2 + 9, Y * 0.2, 3)) * cut(X, Y)

    def fern(X, Y, Z):
        return clear(X, Y, Z) * np.clip(_near(X, Y, walls) + _near(X, Y, wet), 0, 1) * sstep(0.45, 0.6, fbm(X * 0.9 + 2, Y * 0.9, 3))

    def sapling(X, Y, Z):
        return clear(X, Y, Z) * _near(X, Y, walls) * sstep(0.58, 0.7, fbm(X * 0.4 + 5, Y * 0.4 + 5, 3))

    return {"scat_gravel": gravel, "scat_dry": dry, "scat_green": green, "scat_weeds": weeds, "scat_scrub": scrub,
            "scat_fern": fern, "scat_sapling": sapling}


_PH = {}


def _ph(aid, lod=1, keep=None):
    if aid not in _PH:
        c = rshot.ph_collection(aid, lod=lod, keep=keep)
        h = rshot.hidden_root()
        if c.name not in h.children:
            h.children.link(c)
        _PH[aid] = c
    return _PH[aid]


def _merge(name, cols):
    c = bpy.data.collections.get(name)
    if c:
        return c
    c = bpy.data.collections.new(name)
    rshot.hidden_root().children.link(c)
    for src in cols:
        for o in src.objects:
            c.objects.link(o)
    return c


def dress(S, ground, shot, k=1.0, green_k=1.0):
    kit = rshot.link_kit(["KIT_rubble", "KIT_scrap", "VEG_drygrass", "VEG_greengrass", "VEG_weeds", "VEG_scrub"])
    stones = _ph("namaqualand_stones_01", lod=2)
    sc = rshot.scatter
    sc("dress_gravel", ground, stones, "scat_gravel", 40.0 * k, 31, 0.12, 0.55, 0.25, 1.2, S)
    sc("dress_stones", ground, stones, "scat_gravel", 6.0 * k, 32, 0.6, 1.6, 0.3, 0.8, S)
    sc("dress_brick", ground, kit["KIT_rubble"], "scat_gravel", 2.5 * k, 33, 0.03, 0.12, 0.3, 1.0, S)
    sc("dress_rubble_m", ground, kit["KIT_rubble"], "scat_weeds", 0.6 * k, 34, 0.25, 0.8, 0.35, 0.6, S)
    sc("dress_scrap", ground, kit["KIT_scrap"], "scat_weeds", 0.15 * k, 35, 0.5, 1.1, 0.03, 0.4, S)
    sc("dress_dry", ground, kit["VEG_drygrass"], "scat_dry", 3.0 * k, 36, 0.6, 1.3, 0.02, 0.25, S)
    sc("dress_green", ground, kit["VEG_greengrass"], "scat_green", 9.0 * k * green_k, 37, 0.6, 1.2, 0.02, 0.2, S)
    sc("dress_weeds", ground, kit["VEG_weeds"], "scat_weeds", 5.0 * k, 38, 0.6, 1.5, 0.01, 0.2, S)
    sc("dress_scrub", ground, kit["VEG_scrub"], "scat_scrub", 0.25 * k, 39, 0.6, 1.4, 0.05, 0.25, S)
    ph_grass = _merge("PH_ruins_grass", [_ph("grass_medium_01", lod=1), _ph("weed_plant_02", lod=1)])
    sc("dress_phgrass", ground, ph_grass, "scat_green", 2.0 * k * green_k, 40, 0.5, 1.0, 0.02, 0.2, S)
    flowers = _merge("PH_ruins_flowers", [_ph("dandelion_01", lod=1), _ph("celandine_01", lod=1)])
    sc("dress_flowers", ground, flowers, "scat_green", 1.5 * k * green_k, 41, 0.7, 1.2, 0.01, 0.15, S)
    ferns = _merge("PH_ruins_ferns", [_ph("fern_02", lod=1), _ph("shrub_03", lod=1)])
    sc("dress_ferns", ground, ferns, "scat_fern", 0.9 * k, 42, 0.5, 1.1, 0.02, 0.2, S)
    sap = _merge("PH_ruins_saplings", [_ph("tree_small_02", lod=-1, keep=lambda n: "leaves_" not in n and "branches_" not in n),
                                       _ph("shrub_01", lod=1)])
    sc("dress_saplings", ground, sap, "scat_sapling", 0.05 * k, 43, 0.35, 0.7, 0.05, 0.12, S)
    for ob in S.objects:
        if ob.name.startswith("dress_") and ob.name not in ("dress_saplings", "dress_scrub", "dress_stones", "dress_rubble_m"):
            ob.cycles.use_distance_cull = True


def debris(S, items):
    return rshot.machine_props(S, items)


def hero(S, aid, loc, rot=(0, 0, 0), s=1.0, sink=0.0):
    path = os.path.join(rlib.BL, f"assets/fal3d/ruins/{aid}.blend")
    if not os.path.exists(path):
        print(f"hero: {aid} not generated yet")
        return None
    if aid not in bpy.data.collections:
        with bpy.data.libraries.load(path, link=True, relative=True) as (src, dst):
            dst.collections = [n for n in src.collections][:1]
        c = dst.collections[0]
    else:
        c = bpy.data.collections[aid]
    e = rshot.place_collection(c, (loc[0], loc[1], loc[2] - sink), rot, s, S)
    e.name = f"hero_{aid}"
    return e


def air(S, center, size, shot, motes=1800, seeds=60, butterflies=0, bfly_center=None, bfly_size=(8.0, 8.0, 1.4)):
    import rveg
    h = sum(map(ord, shot))
    rveg.dust_motes(f"motes_{shot}", center, size, motes, S, seed=h & 255)
    sd = rveg.dust_motes(f"seeds_{shot}", center, size, seeds, S, seed=(h + 7) & 255, drift=(0.25, 0.08, 0.03))
    if butterflies:
        c = bfly_center or (center[0], center[1], 0.25)
        rveg.butterflies(f"butterflies_{shot}", c, bfly_size, butterflies, S, seed=(h + 13) & 255)
    ng = sd.modifiers[0].node_group
    for n in ng.nodes:
        if n.bl_idname == "FunctionNodeRandomValue" and n.data_type == "FLOAT":
            n.inputs["Min"].default_value, n.inputs["Max"].default_value = 0.002, 0.004


def far_birds(S, n, center, radius, alt, shot, seed=0):
    try:
        import noise_assets as na
    except ImportError:
        return []
    f0, f1 = rlib.SHOTS[shot]
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        e = bpy.data.objects.new(f"farbird_{i}", None)
        S.objects.link(e)
        e["flap"], e["glide"], e["fold"], e["spread"], e["tail"], e["legs"] = 0.0, 0.0, 0.0, 1.0, 0.3, 0.0
        r = radius * rng.uniform(0.6, 1.2)
        w = rng.uniform(0.25, 0.45) * (1 if rng.random() < 0.5 else -1)
        ph0 = rng.uniform(0, 6.3)
        hz = rng.uniform(4.0, 5.5)
        for f in range(f0, f1 + 1, 2):
            t = (f - f0) / 24.0
            a = ph0 + w * t
            e.location = (center[0] + r * math.cos(a), center[1] + r * math.sin(a), alt + 1.5 * math.sin(t * 0.7 + i))
            e.rotation_euler = (0.0, 0.25 * np.sign(w), a + (math.pi if w > 0 else 0.0))
            gl = 1.0 if math.sin(t * 1.3 + i) > 0.3 else 0.0
            e["glide"] = gl
            e["flap"] = t * hz
            for p in ("location", "rotation_euler", '["glide"]', '["flap"]'):
                e.keyframe_insert(p, frame=f)
        na.add_bird(f"farbird_{i}_rig", parent=e, scale=1.0, drive_from_parent=True, lod="flight")
        out.append(e)
    return out


def ruin_field(S, gz, center=(0.0, 0.0), r0=9.0, r1=34.0, n=26, seed=0, keep_out=()):
    rng = np.random.default_rng(seed)
    kinds = (["KIT_pier_s"] * 4 + ["KIT_pier_m"] * 4 + ["KIT_pier_l"] * 3 + ["KIT_pier_xl"] + ["KIT_wall_a"] * 4 +
             ["KIT_wall_b"] * 4 + ["KIT_wall_c"] * 3 + ["KIT_drums"] * 2 + ["KIT_lattice_b", "KIT_lattice_e", "KIT_ibeam_b"])
    placed = []
    tries = 0
    while len(placed) < n and tries < n * 20:
        tries += 1
        a = rng.uniform(0, 2 * math.pi)
        if any(abs((math.degrees(a) - k + 180) % 360 - 180) < w for k, w in keep_out):
            continue
        r = r0 + (r1 - r0) * rng.random() ** 0.7
        x, y = center[0] + r * math.cos(a), center[1] + r * math.sin(a)
        if any(math.hypot(x - px, y - py) < 3.5 for px, py in placed):
            continue
        kind = kinds[rng.integers(len(kinds))]
        rot = (0.0, 0.0, rng.uniform(0, 2 * math.pi))
        sink = 0.25
        if kind.startswith(("KIT_lattice", "KIT_ibeam")):
            rot = (rng.uniform(-0.1, 0.1), -rng.uniform(0.05, 0.35), rot[2])
            sink = 0.3
        rshot.place(kind, (x, y, gz(x, y) - sink), rot, 1.0, col=S, name=f"field_{len(placed):02d}")
        placed.append((x, y))
    return placed


def meadow_attrs(clear, wet=(), center=(0.0, 0.0), near=14.0, dry_gk=0.35, wet_gk=0.55):
    def dens(X, Y, Z):
        d = np.hypot(X - center[0], Y - center[1])
        patch = 0.35 + 0.65 * sstep(0.35, 0.6, fbm(X * 0.3 + 3, Y * 0.3 + 8, 4))
        return clear(X, Y, Z) * np.clip(patch + _near(X, Y, wet), 0, 1) * (1 - sstep(near * 0.7, near * 1.6, d))

    def gk(X, Y, Z):
        return dry_gk + (wet_gk - dry_gk) * np.clip(_near(X, Y, wet), 0, 1)

    def flow(X, Y, Z):
        return sstep(0.56, 0.72, fbm(X * 0.09 + 17, Y * 0.09 + 3, 3)) * 0.9 + 0.1

    return {"dens": dens, "gk": gk, "crush": lambda X, Y, Z: 0 * X, "flow": flow}


def _instancer(name, S, coll, pts):
    import bmesh
    from mathutils import Vector
    me = bpy.data.meshes.new(name)
    P = np.array(pts, np.float64).reshape(-1, 7)
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", P[:, :3].astype(np.float32).ravel())
    for i, an in ((3, "pick"), (4, "scl"), (5, "rz"), (6, "tilt")):
        a = me.attributes.new(an, "FLOAT", "POINT")
        a.data.foreach_set("value", P[:, i].astype(np.float32))
    ob = bpy.data.objects.new(name, me)
    S.objects.link(ob)
    ng = bpy.data.node_groups.get("SR_pick_instancer")
    if ng is None:
        ng = bpy.data.node_groups.new("SR_pick_instancer", "GeometryNodeTree")
        it = ng.interface
        it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        it.new_socket("Collection", in_out="INPUT", socket_type="NodeSocketCollection")
        it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, L = ng.nodes.new, ng.links.new
        gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
        ci = N("GeometryNodeCollectionInfo")
        ci.inputs["Separate Children"].default_value = True
        ci.inputs["Reset Children"].default_value = True
        L(gi.outputs["Collection"], ci.inputs["Collection"])
        att = {}
        for an in ("pick", "scl", "rz", "tilt"):
            na_ = N("GeometryNodeInputNamedAttribute"); na_.data_type = "FLOAT"
            na_.inputs["Name"].default_value = an
            att[an] = next(o for o in na_.outputs if getattr(o, "enabled", True) and o.type == "VALUE")
        pick = N("FunctionNodeFloatToInt"); L(att["pick"], pick.inputs[0])
        rot = N("ShaderNodeCombineXYZ"); L(att["tilt"], rot.inputs[0]); L(att["rz"], rot.inputs[2])
        ip = N("GeometryNodeInstanceOnPoints")
        L(gi.outputs[0], ip.inputs["Points"]); L(ci.outputs[0], ip.inputs["Instance"])
        ip.inputs["Pick Instance"].default_value = True
        L(pick.outputs[0], ip.inputs["Instance Index"])
        L(rot.outputs[0], ip.inputs["Rotation"]); L(att["scl"], ip.inputs["Scale"])
        L(ip.outputs[0], go.inputs[0])
    md = ob.modifiers.new("instances", "NODES")
    md.node_group = ng
    ids = {x.name: x.identifier for x in ng.interface.items_tree if getattr(x, "in_out", "") == "INPUT"}
    getattr(md.properties.inputs, ids["Collection"]).value = coll
    return ob


def _heights(coll):
    import re
    key = lambda o: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", o.name)]
    out = []
    for o in sorted(coll.objects, key=key):
        zs = [v[2] for v in o.bound_box]
        out.append(max(max(zs) - min(zs), 1e-3))
    return out


def _tops(S, min_h=0.9, cell=0.45, center=(0.0, 0.0), reach=40.0):
    from mathutils import Matrix
    out = []
    for e in S.all_objects:
        c = e.instance_collection if e.instance_type == "COLLECTION" else None
        if c is None or not c.name.startswith(("KIT_wall", "KIT_pier", "KIT_arch", "KIT_arcade", "KIT_drums")):
            continue
        if math.hypot(e.location.x - center[0], e.location.y - center[1]) > reach:
            continue
        M0 = e.matrix_world @ Matrix.Translation(-c.instance_offset)
        for ob in c.all_objects:
            if ob.type != "MESH" or not ob.data.polygons:
                continue
            me = ob.data
            n = len(me.polygons)
            C = np.empty(n * 3); Nn = np.empty(n * 3); A = np.empty(n)
            me.polygons.foreach_get("center", C); me.polygons.foreach_get("normal", Nn); me.polygons.foreach_get("area", A)
            M = np.array(M0 @ ob.matrix_world)
            R, t = M[:3, :3], M[:3, 3]
            C = C.reshape(-1, 3) @ R.T + t
            Nw = Nn.reshape(-1, 3) @ np.linalg.inv(R)
            Nw /= np.linalg.norm(Nw, axis=1, keepdims=True) + 1e-9
            sc = abs(np.linalg.det(R)) ** (2 / 3)
            up = (Nw[:, 2] > 0.82) & (C[:, 2] - e.location.z > min_h)
            if not up.any():
                continue
            C, A = C[up], A[up] * sc
            key = np.floor(C[:, :2] / cell).astype(np.int64)
            k = key[:, 0] * 100003 + key[:, 1]
            order = np.lexsort((-C[:, 2], k))
            top = np.zeros(len(k), bool)
            first = np.r_[True, k[order][1:] != k[order][:-1]]
            zmax = np.maximum.reduceat(C[order, 2], np.flatnonzero(first))
            grp = np.cumsum(first) - 1
            top[order] = C[order, 2] >= zmax[grp] - 0.06
            for (x, y, z), a in zip(C[top], A[top]):
                out.append((x, y, z, a, z - e.location.z))
    return out


def wall_tops(S, shot, center=(0.0, 0.0), reach=40.0, trees=0.8, tufts=16.0, seed=0, avoid_r=2.5):
    rng = np.random.default_rng(seed + sum(map(ord, shot)))
    sap = _merge("PH_ruins_walltrees", [_ph("pine_sapling_small", lod=1), _ph("fir_sapling", lod=1),
                                         _ph("tree_small_02", lod=-1, keep=lambda n: "leaves_" not in n and "branches_" not in n),
                                         _ph("shrub_01", lod=1)])
    kit = rshot.link_kit(["VEG_drygrass", "VEG_weeds"])
    tuf = _merge("PH_ruins_walltufts", [kit["VEG_drygrass"], kit["VEG_weeds"], _ph("moss_01", lod=1),
                                         _ph("fern_02", lod=1), _ph("grass_medium_01", lod=1)])
    hs, ht = _heights(sap), _heights(tuf)
    T, G = [], []
    for x, y, z, a, hgt in _tops(S, center=center, reach=reach):
        for _ in range(rng.poisson(a * trees)):
            i = int(rng.integers(len(hs)))
            want = rng.uniform(0.7, 2.4) * (1.0 if hgt > 2.0 else 0.6)
            jx, jy = rng.uniform(-0.2, 0.2, 2)
            T.append((x + jx, y + jy, z - 0.04, i, want / hs[i], rng.uniform(0, 6.283), rng.uniform(-0.15, 0.15)))
        for _ in range(rng.poisson(a * tufts)):
            i = int(rng.integers(len(ht)))
            want = rng.uniform(0.12, 0.45)
            jx, jy = rng.uniform(-0.22, 0.22, 2)
            G.append((x + jx, y + jy, z - 0.02, i, want / ht[i], rng.uniform(0, 6.283), rng.uniform(-0.25, 0.25)))
    bub = bpy.data.collections.get("CAM_BUBBLES")
    pts = [tuple(o.matrix_world @ v.co) for o in (bub.objects if bub else []) if o.type == "MESH" for v in o.data.vertices]
    if pts:
        Q = np.array(pts)
        far = lambda L: [p for p in L if np.min(np.linalg.norm(Q - np.array(p[:3]), axis=1)) > avoid_r]
        T, G = far(T), far(G)
    print(f"wall_tops {shot}: {len(T)} young trees, {len(G)} tufts")
    out = []
    if T:
        out.append(_instancer(f"walltrees_{shot}", S, sap, T))
    if G:
        g = _instancer(f"walltufts_{shot}", S, tuf, G)
        g.cycles.use_distance_cull = True
        out.append(g)
    return out


def roots(S, items):
    out = []
    for aid, loc, rz, span in items:
        c = _ph(aid, lod=0)
        lo = np.full(3, 1e9); hi = np.full(3, -1e9)
        for o in c.objects:
            P = np.array([o.matrix_world @ __import__("mathutils").Vector(v) for v in o.bound_box])
            lo, hi = np.minimum(lo, P.min(0)), np.maximum(hi, P.max(0))
        c.instance_offset = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2])
        s = span / max(hi[0] - lo[0], hi[1] - lo[1])
        e = rshot.place_collection(c, loc, (0.0, 0.0, rz), s, S)
        e.name = f"roots_{aid}_{len(out)}"
        out.append(e)
    return out


def skyline(S, gz, items):
    for i, (kind, x, y, rz, sc) in enumerate(items):
        rshot.place(f"{kind}_far", (x, y, gz(x, y) - 0.5 * sc), (0.0, 0.0, rz), sc, col=S, name=f"skyline_{i:02d}")
