import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

OPEN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CONTACTS = os.path.join(OPEN, "mix", "v4", "contacts")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_EDIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "edit")
CUTS = {c["id"]: (c["frames"][0], c["frames"][1], None) for n in sorted(os.listdir(_EDIT)) if n.endswith(".json") for c in json.load(open(os.path.join(_EDIT, n)))["cuts"]}

PARTS = {"L": (.03, .025, .05), "R": (.03, .025, .05), "hips": (.12, .02, .08), "knee.L": (.05, .02, .06),
         "knee.R": (.05, .02, .06)}
HOLD = 2
REST_WIN = 12
MERGE = 6
BOUNCE = .06
SAME_SPOT = .10
KNEEL = .45
SEATED = .12


def weights(ob, names):
    gi = {g.index for g in ob.vertex_groups if g.name in names}
    w = np.zeros(len(ob.data.vertices))
    for v in ob.data.vertices:
        w[v.index] = sum(g.weight for g in v.groups if g.group in gi)
    return w


def vertex_sets(body):
    me = body.data
    co = np.array([v.co[:] for v in me.vertices])
    nrm = np.array([v.normal[:] for v in me.vertices])
    vg = {g.name for g in body.vertex_groups}
    sets = {}
    for s in "LR":
        foot = [n for n in vg if n == f"foot.{s}" or n.startswith("toe") and n.endswith(f".{s}")]
        w = weights(body, foot)
        sets[s] = np.nonzero((w > .5) & (co[:, 2] < .12))[0]
        leg = [n for n in vg if n in (f"lowerleg01.{s}", f"upperleg02.{s}")]
        wk = weights(body, leg)
        sets[f"knee.{s}"] = np.nonzero((wk > .3) & (co[:, 2] > .42) & (co[:, 2] < .58) & (nrm[:, 1] < -.4)
                                       & (np.sign(co[:, 0]) == (1 if s == "L" else -1)))[0]
    seat = [n for n in vg if n.startswith("pelvis") or n.startswith("upperleg01")]
    ws = weights(body, seat)
    sets["hips"] = np.nonzero((ws > .3) & (nrm[:, 1] > .35) & (co[:, 2] > .62) & (co[:, 2] < 1.0))[0]
    return sets


def ground_bvh(names):
    dg = bpy.context.evaluated_depsgraph_get()
    vs, fs = [], []
    for n in names:
        o = bpy.data.objects[n]
        me = o.evaluated_get(dg).to_mesh()
        off = len(vs)
        vs += [o.matrix_world @ v.co for v in me.vertices]
        fs += [[i + off for i in p.vertices] for p in me.polygons]
        o.evaluated_get(dg).to_mesh_clear()
    return BVHTree.FromPolygons(vs, fs)


def surface(gnames, p, water):
    best, name = None, None
    for n in gnames:
        hit = ground_bvh([n]).ray_cast(Vector((p[0], p[1], p[2] + 3.)), Vector((0., 0., -1.)), 50.)
        if hit[0] is not None and (best is None or hit[0].z > best):
            best, name = hit[0].z, n
    if name is not None and "rock" in name.lower():
        return "stone"
    if best is not None and best < water:
        return "water"
    return "grass"


def heights(bvh, P):
    out = np.empty(len(P))
    for i, p in enumerate(P):
        hit = bvh.ray_cast(Vector((p[0], p[1], p[2] + 3.)), Vector((0., 0., -1.)), 50.)
        out[i] = p[2] - hit[0].z if hit[0] is not None else 1e3
    return float(out.min())


def contact_runs(lift, low, up, down, hold=HOLD):
    runs, n = [], len(lift)
    planted = low[0] < down
    start, opened, armed, up_run = (0, True, False, 0) if planted else (None, False, False, 0)
    for i in range(1, n):
        lifted = lift[i] > up
        up_run = up_run + 1 if lifted else 0
        if planted:
            if up_run >= hold:
                runs.append((start, i - up_run, opened))
                planted, opened, armed = False, False, True
        else:
            if up_run >= hold:
                armed = True
            if armed and low[i] < down:
                planted, start, armed = True, i, False
    if planted:
        runs.append((start, n - 1, opened))
    return runs


def events_for(part, F, h, a, b, xy=None):
    up, down, top = PARTS[part]
    side = "knee" if part.startswith("knee") else part
    rest = np.array([h[max(0, i - REST_WIN):i + REST_WIN + 1].min() for i in range(len(h))])
    lift = h - rest
    out = []
    runs = contact_runs(lift, np.where(h < top, lift, np.inf), up, down)
    merged = []
    for r in runs:
        if (merged and side in ("L", "R") and r[0] - merged[-1][1] <= MERGE
                and lift[merged[-1][1]:r[0] + 1].max() < BOUNCE
                and (xy is None or np.linalg.norm(xy[r[0]] - xy[merged[-1][1]]) < SAME_SPOT)):
            merged[-1] = (merged[-1][0], r[1], merged[-1][2])
        else:
            merged.append(r)
    for s, e, opened in merged:
        fs, fe = int(F[s]), int(F[e])
        if fe < a or fs > b:
            continue
        d = {"frame": max(fs, a), "side": side, "kind": "strike", "end": fe,
             "note": f"{part} down {fs}-{fe}, min {round(float(h[s:e + 1].min()) * 1000)} mm"}
        if opened or fs < a:
            d["note"] = "planted when the cut opens; " + d["note"]
        out.append(d)
        if side in ("L", "R") and a <= fe + 1 <= b and e + 1 < len(F):
            out.append({"frame": fe + 1, "side": side, "kind": "toe-off"})
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(argv[0]))
    gnames = argv[1].split(",")
    cuts = argv[2].split(",")
    dry = "--dry" in argv
    sc = bpy.context.scene
    rig = bpy.data.objects["MAN_rig"]
    body = bpy.data.objects["MAN_body"]
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type in ("NODES", "SUBSURF") and o != rig:
                m.show_viewport = False
    sets = vertex_sets(body)
    if "--parts" in argv:
        keep = argv[argv.index("--parts") + 1].split(",")
        sets = {k: v for k, v in sets.items() if k in keep or (k.startswith("knee") and "knee" in keep)}
    bvh = ground_bvh(gnames)
    f0 = min(CUTS[c][0] for c in cuts) - 6
    f1 = max(CUTS[c][1] for c in cuts) + 6
    F = np.arange(max(f0, sc.frame_start - 6), min(f1, sc.frame_end + 6) + 1)
    H = {p: np.empty(len(F)) for p in sets}
    LOW = {p: np.zeros((len(F), 3)) for p in sets if p in ("L", "R")}
    dg = bpy.context.evaluated_depsgraph_get()
    for i, f in enumerate(F):
        sc.frame_set(int(f))
        ev = body.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ np.array(body.matrix_world.to_3x3()).T + np.array(body.matrix_world.translation)
        ev.to_mesh_clear()
        for p, idx in sets.items():
            H[p][i] = heights(bvh, co[idx]) if len(idx) else 1e3
            if p in LOW:
                LOW[p][i] = co[idx][np.argmin(co[idx][:, 2])]
    act = None
    ad = rig.animation_data
    for a in ([ad.action] if ad.action else []) + [s.action for t in ad.nla_tracks for s in t.strips]:
        if a is not None and a.get("noise_hands"):
            act = a
    hands = json.loads(act.get("noise_hands", "[]")) if act is not None else []
    if "--debug" in argv:
        for p in argv[argv.index("--debug") + 1].split(","):
            print("HEIGHTS", p, [(int(f), round(float(x) * 1000)) for f, x in zip(F, H[p])])
    for cut in cuts:
        a, b, _ = CUTS[cut]
        ev = []
        seated = {int(f) for f, x in zip(F, H["hips"]) if x < SEATED}
        for p in sets:
            e = events_for(p, F, H[p], a, b, LOW[p][:, :2] if p in LOW else None)
            if p in ("L", "R"):
                e = [x for x in e if x["frame"] not in seated or x.get("note", "").startswith("planted when")]
                if "--water" in argv:
                    wz = float(argv[argv.index("--water") + 1])
                    for x in e:
                        if x["kind"] == "strike":
                            i = int(np.searchsorted(F, x["frame"]))
                            x["target"] = surface(gnames, LOW[p][i], wz)
            if p.startswith("knee"):
                low = {int(f) for f, x in zip(F, H["hips"]) if x < KNEEL}
                e = [x for x in e if x["frame"] in low]
            ev += e
        for hd in hands:
            k = hd["keys"]
            if a <= k[1] <= b:
                d = {"frame": int(k[1]), "side": "hand", "kind": "touch", "end": int(k[2]),
                     "note": f"{hd['side']} {hd.get('point', 'palm')} ({hd.get('target', 'contact')})"}
                if k[1] == a and k[0] < a:
                    d["note"] = "planted when the cut opens; " + d["note"]
                ev.append(d)
        ev.sort(key=lambda e: (e["frame"], e["side"]))
        print("CONTACTS", cut, json.dumps(ev))
        if not dry:
            os.makedirs(CONTACTS, exist_ok=True)
            with open(os.path.join(CONTACTS, f"{cut}.json"), "w") as fh:
                json.dump(ev, fh, indent=1)
    print("SETS", {p: len(v) for p, v in sets.items()})


if __name__ == "__main__":
    main()
