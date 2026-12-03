import itertools
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_bird as bb

body = bb.load_mesh()
bb.orient(body)
lm = bb.landmarks(body)
rig = bb.build_armature(lm)
bb.skin(rig, body)
W = bb.WORK
gi = {vg.index for vg in body.vertex_groups if vg.name.split(".")[0] in ("arm", "forearm", "hand")}
wing = [v.index for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > .5]
print("[fit] wing verts", len(wing))


def score(slope, dz):
    F = bb.solve_fold(rig, slope, dz)
    for name, e in F.items():
        rig.pose.bones[name].rotation_euler = e
    bpy.context.view_layer.update()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    P = [me.vertices[i].co / W for i in wing]
    ev.to_mesh_clear()
    zs = sorted(p.z for p in P)
    high = zs[int(.97 * len(zs))] - .031
    inside = sum(1 for p in P if (p.x / .03) ** 2 + ((p.y - .008) / .068) ** 2 + (p.z / .031) ** 2 < .85) / len(P)
    wide = sorted(abs(p.x) for p in P)[int(.97 * len(P))] - .03
    return max(high, 0) * 4 + max(wide, 0) * 3 + inside * .05, (round(high, 4), round(wide, 4), round(inside, 3))


best = []
for slope, a, f, h in itertools.product((.6, 1.0, 1.6, 2.6), (-.25, -.1, .05), (0.0, .12, .25), (-.05, .05, .12)):
    s, d = score(slope, (a, f, h))
    best.append((s, slope, (a, f, h), d))
best.sort(key=lambda b: b[0])
for b in best[:6]:
    print("[fit]", round(b[0], 4), "FOLD_FIT =", (b[1], b[2]), "high/wide/inside", b[3])
s, d = score(*bb.FOLD_FIT)
print("[fit] current", bb.FOLD_FIT, round(s, 4), d)
