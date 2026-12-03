import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainlib as P

sys.path.insert(0, os.path.join(P.OPEN, "shader/char/blender"))
import retarget as rt
import motion_polish as mp

shot = sys.argv[sys.argv.index("--") + 1]
cuts = [(c["id"], c["frames"][0], c["frames"][1])
        for c in json.load(open(os.path.join(P.BL, "edit", shot + ".json")))["cuts"]]
OUT = os.path.join(P.OPEN, "mix/v4/contacts")
bpy.ops.wm.open_mainfile(filepath=os.path.join(P.BL, "shots", shot + ".blend"), load_ui=False)
sc = bpy.context.scene
rig = bpy.data.objects["MAN_rig"]
for o in sc.objects:
    for md in getattr(o, "modifiers", []):
        if md.type == "NODES":
            md.show_viewport = False
pb = rig.pose.bones
TIPS = {s: [f"finger{i}-3.{s}" for i in (2, 3, 4) if f"finger{i}-3.{s}" in pb] for s in "LR"}
pad = 24
f0, f1 = cuts[0][1], cuts[-1][2]
F = list(range(f0 - pad, f1 + pad + 1))
tr = {k: [] for k in ("ankL", "ankR", "toeL", "toeR", "kneeL", "kneeR", "tipL", "tipR")}
R = rt.Rig(rig)
pbs = [pb[n] for n in R.names]
Rw, Hw = np.empty((len(F), len(R.names), 4)), np.empty((len(F), len(R.names), 3))
for i, f in enumerate(F):
    sc.frame_set(f)
    mw = rig.matrix_world
    for s in "LR":
        tr["ank" + s].append(tuple(mw @ pb["foot." + s].head))
        tr["toe" + s].append(tuple(mw @ pb["toe1-1." + s].tail))
        tr["knee" + s].append(tuple(mw @ pb["lowerleg01." + s].head))
        tr["tip" + s].append(tuple(np.mean([np.array(mw @ pb[b].tail) for b in TIPS[s]], 0)))
    for j, b in enumerate(pbs):
        Rw[i, j] = rt.q_from_mat(b.matrix.to_3x3().normalized())
        Hw[i, j] = tuple(b.matrix.translation)
tr = {k: np.array(v) for k, v in tr.items()}
Rw = rt.qcontinuous(Rw)


def gz(p):
    return float(P.terrain_at(p[0], p[1]))


def h(track):
    return np.array([p[2] - gz(p) for p in track])


def hyst(x, on, off):
    m, cur = np.zeros(len(x), bool), False
    for i, v in enumerate(x):
        cur = v < on if not cur else v <= off
        m[i] = cur
    return m


def runs(mask):
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j + 1 < len(mask) and mask[j + 1]:
                j += 1
            out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


ev = []


def add(i, side, kind, p, end=None):
    e = {"frame": F[i], "side": side, "kind": kind}
    if end is not None:
        e["end"] = F[end]
    e["note"] = "mud" if float(P.mud_mask(p[0], p[1])) > .5 else "dust"
    ev.append(e)


for s in "LR":
    ank, toe = tr["ank" + s], tr["toe" + s]
    c, _ = mp.foot_contacts(R, Rw, Hw, s, v_max=.015, z_tol=.04, twos=False)
    planted = [(i, e - 1) for i, e in rt._runs(c)]
    planted = [(i, j) for n, (i, j) in enumerate(planted)
               if j - i >= 4 or n + 1 == len(planted) or planted[n + 1][0] - j > 4]
    for n, (i, j) in enumerate(planted):
        if i > 0:
            add(i, s, "strike", ank[i], j)
        if j + 1 < len(F):
            k = j
            while (k + 1 < len(F) and np.linalg.norm(toe[k + 1, :2] - toe[j, :2]) < .01
                   and toe[k + 1, 2] - toe[j, 2] < .012):
                k += 1
            add(k, s, "toe-off", toe[k])
    kn = tr["knee" + s]
    for i, j in runs(hyst(h(kn) - .04, .02, .045)):
        if i > 0:
            add(i, "knee", "strike", kn[i], j)
    tip = tr["tip" + s]
    ht_ = np.abs(h(tip))
    for i, j in runs(hyst(ht_, .006, .015)):
        if i > 0 and j - i >= 2:
            add(i, "hand", "touch", tip[i], j)
ev.sort(key=lambda e: (e["frame"], e["side"]))
os.makedirs(OUT, exist_ok=True)
for cut, a, b in cuts:
    mine = [e for e in ev if a <= e["frame"] <= b]
    with open(os.path.join(OUT, cut + ".json"), "w") as fh:
        json.dump(mine, fh, indent=1)
    print(cut, a, b, len(mine), "contacts:", " ".join(f"{e['frame']}{e['side'][0]}{e['kind'][0]}" for e in mine))
