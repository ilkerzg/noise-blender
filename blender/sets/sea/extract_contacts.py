import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
OPEN = HERE.parents[2]
sys.path.insert(0, str(HERE))
import seaworld as W

TOUCH, LIFT, STILL = .012, .025, .012
SEAT_TOUCH = .02

ARGS = sys.argv[sys.argv.index("--") + 1:]
shot, cut, rng = ARGS[:3]
f0, f1 = map(int, rng.split("-"))
bpy.ops.wm.open_mainfile(filepath=str(OPEN / "blender" / "shots" / f"{shot}.blend"))
sc = bpy.context.scene
for o in bpy.data.objects:
    if not o.name.startswith(("MAN", "BIRD")):
        for m in o.modifiers:
            if m.type in ("NODES", "SUBSURF"):
                m.show_viewport = False
rig = bpy.data.objects["MAN_rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("MAN") and o.name.endswith("body"))
sand = np.vectorize(lambda x, y: W.sand1(float(x), float(-y)))

parts = {"L": ("foot.L", .13), "R": ("foot.R", .13), "handL": ("wrist.L", .14), "handR": ("wrist.R", .14),
         "kneeL": ("lowerleg01.L", .07), "kneeR": ("lowerleg01.R", .07)}


def seat_vertices():
    vg = {g.index: g.name for g in body.vertex_groups}
    rest = {b.name: b for b in rig.data.bones}
    hip_y = (rest["pelvis.L"].head_local.y + rest["pelvis.R"].head_local.y) / 2
    mid_thigh = (rest["upperleg01.L"].head_local.z + rest["lowerleg01.L"].head_local.z) / 2
    seat = []
    for v in body.data.vertices:
        bw = [e for e in v.groups if vg.get(e.group, "") in rest]
        if not bw:
            continue
        g = max(bw, key=lambda e: e.weight)
        name = vg[g.group]
        if g.weight > .5 and name.split(".")[0] in ("pelvis", "upperleg01") and v.co.z > mid_thigh and v.co.y > hip_y:
            seat.append(v.index)
    return np.array(seat)


bird_rig = bpy.data.objects.get("BIRD_rig")
birds = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == bird_rig] if bird_rig else []
bird_gap = {}
SEAT = seat_vertices()
print("SEAT vertices", len(SEAT))
track = {k: [] for k in list(parts) + ["hips"]}
pelvis_h = {}
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    M = np.array(ev.matrix_world)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    ev.to_mesh_clear()
    lows = []
    for bo in birds:
        eb = bo.evaluated_get(dg)
        if eb.hide_render:
            continue
        bm = eb.to_mesh()
        bc = np.empty(len(bm.vertices) * 3, np.float32)
        bm.vertices.foreach_get("co", bc)
        BM = np.array(eb.matrix_world)
        bc = bc.reshape(-1, 3) @ BM[:3, :3].T + BM[:3, 3]
        eb.to_mesh_clear()
        if len(bc):
            lows.append(float((bc[:, 2] - sand(bc[:, 0], bc[:, 1])).min()))
    if lows:
        bird_gap[f] = min(lows)
    er = rig.evaluated_get(dg)
    pv = np.array(er.matrix_world @ er.pose.bones["pelvis.L"].head)
    pelvis_h[f] = float(pv[2] - W.sand1(float(pv[0]), float(-pv[1])))
    ps = co[SEAT]
    gs = ps[:, 2] - sand(ps[:, 0], ps[:, 1])
    track["hips"].append((f, float(gs.min()), ps[int(np.argmin(gs))]))
    for k, (bone, rad) in parts.items():
        pb = er.pose.bones[bone]
        c = np.array(er.matrix_world @ (pb.tail if k.startswith("hand") else pb.head))
        if k in ("L", "R"):
            tl = np.array(er.matrix_world @ pb.tail)
            d = tl[:2] - c[:2]
            ln = max(np.linalg.norm(d), 1e-6)
            d = d / ln
            rel = co[:, :2] - c[:2]
            along = rel @ d
            sel = (along > -.09) & (along < ln + .09) & (np.abs(rel @ np.array([-d[1], d[0]])) < .07) & \
                (co[:, 2] < c[2] + .03)
        else:
            sel = np.linalg.norm(co - c, axis=1) < rad
        p = co[sel]
        if not len(p):
            track[k].append((f, 9., c))
            continue
        g = p[:, 2] - sand(p[:, 0], p[:, 1])
        i = int(np.argmin(g))
        track[k].append((f, float(g[i]), p[i]))

rows = []
for k, tr in track.items():
    on = None
    for j, (f, g, p) in enumerate(tr):
        v = np.linalg.norm(p - tr[j - 1][2]) if j else 0.
        seated = k != "hips" or pelvis_h[f] < .30
        if on is None and g < (SEAT_TOUCH if k == "hips" else TOUCH) and seated and \
                (v < STILL or k == "hips" or k.startswith("knee")):
            on = f
            side = {"handL": "hand", "handR": "hand", "kneeL": "knee", "kneeR": "knee"}.get(k, k)
            note = {"handL": "L", "handR": "R", "kneeL": "L", "kneeR": "R"}.get(k, "")
            kind = "strike" if k in ("L", "R") else "touch"
            rows.append({"frame": f, "side": side, "kind": kind, "note": note, "gap_mm": round(g * 1000, 1),
                         "_k": k})
            on_row = rows[-1]
        elif on is not None and g > LIFT:
            on_row["end"] = f
            if k in ("L", "R"):
                rows.append({"frame": f, "side": k, "kind": "toe-off", "note": "", "_k": k})
            on = None
for r in rows:
    r.pop("_k")
    if not r["note"]:
        r.pop("note")
for r in rows:
    if r["frame"] == f0 and r["kind"] != "toe-off":
        r["note"] = (r.get("note", "") + " " if r.get("note") else "") + "down when the cut opens"
landed = [f for f in sorted(bird_gap) if bird_gap[f] < TOUCH]
if landed and landed[0] > f0:
    rows.append({"frame": landed[0], "side": "bird", "kind": "touch", "gap_mm": round(bird_gap[landed[0]] * 1000, 1)})
elif landed:
    rows.append({"frame": f0, "side": "bird", "kind": "touch", "note": "down when the cut opens"})
rows.sort(key=lambda r: (r["frame"], r["side"]))
out = Path(ARGS[3]) if len(ARGS) > 3 else OPEN / "mix" / "v4" / "contacts" / f"{cut}.json"
out.parent.mkdir(parents=True, exist_ok=True)
tmp = out.with_suffix(".tmp")
tmp.write_text(json.dumps(rows, indent=1))
tmp.replace(out)
print("CONTACTS", out, len(rows))
print("PELVIS", {f: round(h, 3) for f, h in pelvis_h.items() if f % 4 == 0})
print("BIRD mm", {f: round(g * 1000) for f, g in bird_gap.items() if f % 2 == 0})
print("GAPS mm", {k: {f: round(g * 1000) for f, g, _ in tr if f % 4 == 0} for k, tr in track.items() if k in ("hips", "L", "R", "handL", "handR")})
for r in rows:
    print("ROW", json.dumps(r))
