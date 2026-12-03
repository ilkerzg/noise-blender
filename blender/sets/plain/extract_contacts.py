import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainlib as P

A = os.path.join(P.BL, "assets/motions/A.blend")
bpy.ops.wm.open_mainfile(filepath=A, load_ui=False)
sc = bpy.context.scene
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
if rig.name not in sc.objects:
    sc.collection.objects.link(rig)
sys.path.insert(0, os.path.join(P.OPEN, "shader/char/blender"))
import motion_fit
motion_fit.set_action(rig, bpy.data.actions["A"])
rig.matrix_world = Matrix.Translation((0, 0, -.008)) @ Matrix.Rotation(math.pi, 4, "Z")

F = list(range(1152, 1920))
pb = rig.pose.bones
names = {"ankL": ("foot.L", "head"), "ankR": ("foot.R", "head"), "toeL": ("toe1-1.L", "head"),
         "toeR": ("toe1-1.R", "head"), "kneeL": ("lowerleg01.L", "head"), "kneeR": ("lowerleg01.R", "head"),
         "tipL": ("finger3-3.L", "tail"), "tipR": ("finger3-3.R", "tail"), "wristL": ("wrist.L", "head")}
tr = {k: [] for k in names}
for f in F:
    sc.frame_set(f)
    mw = rig.matrix_world
    for k, (b, end) in names.items():
        tr[k].append(tuple(mw @ getattr(pb[b], end)))
tr = {k: np.array(v) for k, v in tr.items()}
gz = lambda x, y: P.ground_path(y)

out = {"contacts": [], "touch": None, "source": "assets/motions/A.blend:A"}
for side in ("L", "R"):
    ank, toe = tr["ank" + side], tr["toe" + side]
    h = np.array([a[2] - gz(a[0], a[1]) for a in ank])
    sp = np.r_[0, np.linalg.norm(ank[2:, :2] - ank[:-2, :2], axis=1) / 2, 0]
    hs = np.percentile(h, 10)
    low = (h < hs + .035) & (sp < .01)
    print(side, "ankle standing height", round(float(hs), 3), "min", round(float(h.min()), 3))
    i = 0
    while i < len(F):
        if low[i]:
            j = i
            while j + 1 < len(F) and low[j + 1]:
                j += 1
            if j - i >= 3:
                m = (i + j) // 2
                d = toe[m, :2] - ank[m, :2]
                out["contacts"].append({"x": float(ank[m, 0]), "y": float(ank[m, 1]), "frame": F[i] if F[i] > 1152 else 1100,
                                        "kind": "foot", "side": side, "yaw": float(math.atan2(d[0], d[1])),
                                        "until": F[j]})
            i = j + 1
        else:
            i += 1
for side in ("L", "R"):
    kn = tr["knee" + side]
    hk = np.array([a[2] - gz(a[0], a[1]) for a in kn])
    idx = np.where(hk < .09)[0]
    if len(idx):
        m = idx[len(idx) // 2]
        out["contacts"].append({"x": float(kn[m, 0]), "y": float(kn[m, 1]), "frame": F[idx[0]], "kind": "knee",
                                "side": side, "yaw": 0.0, "until": F[idx[-1]]})
win = [i for i, f in enumerate(F) if P.TOUCH_F - 8 <= f <= P.TOUCH_F + 8]
for side in ("L", "R"):
    tp = tr["tip" + side][win]
    i = int(np.argmin(tp[:, 2]))
    print("tip", side, "lowest", F[win[i]], tp[i].round(3))
tl = tr["tipL"][win]
i = int(np.argmin(tl[:, 2]))
out["touch"] = {"frame": F[win[i]], "tip": [float(v) for v in tl[i]], "wrist": [float(v) for v in tr["wristL"][win][i]]}
out["contacts"].sort(key=lambda c: c["frame"])
for c in out["contacts"]:
    print(c["kind"], c["side"], c["frame"], round(c["x"], 3), round(c["y"], 3), round(math.degrees(c["yaw"]), 1))
json.dump(out, open(os.path.join(HERE, "contacts.json"), "w"), indent=1)
print("wrote contacts.json", len(out["contacts"]))
