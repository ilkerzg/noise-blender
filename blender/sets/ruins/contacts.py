import json
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

OPEN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(OPEN, "shader/char/blender"))
import motion_fit
import motion_polish as mp
import retarget as rt

KNEE_UP = 0.09
HAND_TOL, FOOT_TOL = 0.015, 0.01
STONE_RINGS = {"B2": [((0.0, 0.0), 2.3, 2.95)]}


def main():
    cut = sys.argv[sys.argv.index("--") + 1]
    shot = cut.split("-")[0]
    plan = json.load(open(os.path.join(OPEN, "blender/edit", f"{shot}.json")))
    f0, f1 = next(c["frames"] for c in plan["cuts"] if c["id"] == cut)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OPEN, "blender/shots", f"{shot}.blend"))
    rig = bpy.data.objects["MAN_rig"]
    ad = rig.animation_data
    acts = [st.action for tr in ad.nla_tracks for st in tr.strips if st.action] + ([ad.action] if ad.action else [])
    act = next(a for a in acts if any(fc.data_path.startswith("pose.bones") for fc in rt._action_fcurves(a)))
    gnames = act.get("fitted_to", "").split(", ") if act.get("fitted_to") else ["ground"]
    ground = [bpy.data.objects[n] for n in gnames if n in bpy.data.objects]
    gfun = motion_fit.ground_function(rig, ground)
    SOLID = ("scatter_big", "scatter_rubble", "dress_rubble_m", "dress_stones")
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type in ("NODES", "SUBSURF", "PARTICLE_SYSTEM") and o != rig and not o.name.startswith(SOLID):
                m.show_viewport = False
    R = rt.Rig(rig)
    pbs = [rig.pose.bones[n] for n in R.names]
    sc = bpy.context.scene
    F = np.arange(f0, f1 + 1, dtype=float)
    Rw, Hw = np.empty((len(F), len(R.names), 4)), np.empty((len(F), len(R.names), 3))
    knee = {s: np.empty((len(F), 3)) for s in "LR"}
    for i, f in enumerate(F):
        sc.frame_set(int(f))
        for j, pb in enumerate(pbs):
            Rw[i, j] = rt.q_from_mat(pb.matrix.to_3x3().normalized())
            Hw[i, j] = tuple(pb.matrix.translation)
        for s in "LR":
            knee[s][i] = tuple(rig.matrix_world @ rig.pose.bones[f"lowerleg01.{s}"].head)
    Rw = rt.qcontinuous(Rw)
    M = np.array(rig.matrix_world)

    def world(P):
        return P @ M[:3, :3].T + M[:3, 3]

    char = set(bpy.data.collections["CHAR"].all_objects) if "CHAR" in bpy.data.collections else set()
    for o in bpy.data.objects:
        if o in char or o.name.startswith(("HAZE", "AERIAL", "NAT_haze")) or \
                any(c.name.startswith("NOISE_VOLUMES") for c in o.users_collection):
            o.hide_viewport = True
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()

    def probe(p):
        ok, loc, _, _, ob, _ = sc.ray_cast(dg, Vector((p[0], p[1], p[2] + 0.3)), Vector((0, 0, -1)), distance=2.0)
        if not ok:
            return "sand", None
        n = ob.name
        if os.environ.get("M1_DEBUG") == "2":
            print("HIT", n, round(loc.z, 3))
        if n.startswith("water"):
            kind = "water"
        elif "tree" in n.lower():
            kind = "bark"
        elif n in gnames or n == "ground":
            mats = [m.name for m in getattr(ob.data, "materials", []) if m]
            ring = any(r0 <= np.hypot(p[0] - c[0], p[1] - c[1]) <= r1 for c, r0, r1 in STONE_RINGS.get(shot, ()))
            kind = "stone" if ring or any("rubble" in m for m in mats) else "sand"
        else:
            kind = "stone"
        return kind, p[2] - loc.z

    out = []
    kdown = np.zeros(len(F), bool)
    for s in "LR":
        hgt = np.array([probe(p)[1] if probe(p)[1] is not None else 9.0 for p in knee[s]])
        down = hgt < KNEE_UP
        for a, e in rt._runs(down):
            if e - a < 8 and 0 < a and e < len(F):
                continue
            kdown[a:e] = True
            k = {"frame": int(F[a]), "side": "knee", "kind": "touch", "target": probe(knee[s][a])[0],
                 "end": int(F[e - 1]), "note": f"{s} knee"}
            if a == 0:
                k["note"] += ", down when the cut opens"
            out.append(k)
    for s in "LR":
        cp, lz = R.contact_point(Rw, Hw, s)
        P = world(np.c_[cp[:, :2], lz])
        gap = np.array([(lambda r: r[1] if r[1] is not None else 9.0)(probe(P[i])) for i in range(len(F))])
        c = gap <= 0.015
        if os.environ.get("M1_DEBUG"):
            print("GAP", s, " ".join(f"{int(F[i])}:{gap[i] * 1000:+.0f}" for i in range(0, len(F), 3)))
        runs = [(a, e) for a, e in rt._runs(c) if not (e - a < 2 and 0 < a and e < len(F))]
        cv, _ = mp.foot_contacts(R, Rw, Hw, s, v_max=.015, z_tol=.04, twos=False)
        starts = [a for a, _ in runs]
        for av, ev in rt._runs(cv):
            if av > 0 and gap[av] <= 0.03 and not any(-4 <= av - a0 < 12 for a0 in starts):
                runs.append((av, ev))
        runs.sort()
        for a, e in runs:
            shift = bool(kdown[a])
            st = {"frame": int(F[a]), "side": s, "kind": "shift" if shift else "strike", "target": probe(P[a])[0],
                  "end": int(F[e - 1])}
            notes = (["planted when the cut opens"] if a == 0 else []) + (["a knee is down"] if shift else [])
            if notes:
                st["note"] = ", ".join(notes)
            out.append(st)
            if e < len(F) and not shift:
                out.append({"frame": int(F[e - 1]), "side": s, "kind": "toe-off", "target": probe(P[e - 1])[0]})
    mp.Hand._cache = {s: mp.Hand(R, s) for s in "LR"}
    for h in json.loads(act.get("noise_hands", "[]") or "[]"):
        b = int(h["keys"][2])
        T = mp._target(h, F, gfun, R, Rw, Hw)
        cp = mp.Hand._cache[h["side"]].point(R, Rw, Hw, h.get("point", "palm"))
        e = np.linalg.norm(cp - T, axis=1)
        span = (F >= h["keys"][0]) & (F <= b)
        if "bone" in h:
            win = np.flatnonzero(span & (e < 0.01))
            tgt = "body"
        else:
            W = world(cp)
            pr = [probe(W[i]) if span[i] else ("sand", None) for i in range(len(F))]
            g = np.array([r[1] if r[1] is not None else 9.0 for r in pr])
            tol = float(g[span].min()) + 0.005 if span.any() else HAND_TOL
            win = np.flatnonzero(span & (g <= tol))
            tgt = pr[win[0]][0] if len(win) else None
            if span.any() and g[span].min() > 0.05:
                win = np.flatnonzero(span & (e < 0.01))
                if len(win):
                    Tw = world(T[win[0]:win[0] + 1])[0]
                    best = None
                    for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                        o = Vector(Tw) - Vector(d) * 0.1
                        ok, loc, _, _, ob, _ = sc.ray_cast(dg, o, Vector(d), distance=0.2)
                        if ok and (best is None or (loc - Vector(Tw)).length < best[0]):
                            best = ((loc - Vector(Tw)).length, ob.name)
                    tgt = ("bark" if best and "tree" in best[1].lower() else "stone") if best else "stone"
        if not len(win):
            continue
        i0 = win[0]
        a = int(F[i0])
        out.append({"frame": a, "side": "hand", "kind": "touch", "target": tgt, "end": min(b, f1),
                    "note": f"{h['side']} {h.get('point', 'palm')}" + (", held when the cut opens" if a == f0 else "")})
    out.sort(key=lambda x: (x["frame"], x["side"]))
    dst = os.path.join(OPEN, "mix/v4/contacts", f"{cut}.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    json.dump(out, open(tmp, "w"), indent=1)
    os.replace(tmp, dst)
    print("CONTACTS", dst, len(out))


main()
