import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

import pitlib as L
import figure as F

SHOT = "C1o"
CUTS = (("C1o-01", 768, 815), ("C1o-02", 816, 863), ("C1o-03", 864, 959))
OUT = L.OPEN + "/mix/v4/contacts"
HEAP = (768, 805)
V_PLANT, LIFT = .015, .025


def heap_plants(rig):
    sc = bpy.context.scene
    body = bpy.data.objects["MAN_body"]
    vg = {g.index: g.name for g in body.vertex_groups}
    sole = {s: [v.index for v in body.data.vertices
                if any(vg.get(g.group, "").startswith(("foot.", "toe")) and vg[g.group].endswith(s) and g.weight > .3
                       for g in v.groups)] for s in "LR"}
    a0, a1 = HEAP[0] - 9, HEAP[1] + 9
    ank, low = {}, {}
    for f in range(a0, a1 + 1):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        er = rig.evaluated_get(dg)
        eb = body.evaluated_get(dg)
        me = eb.to_mesh()
        for s in "LR":
            ank[s, f] = er.pose.bones[F.LIMB_IK[s + "_foot"]].tail.copy()
            low[s, f] = min((eb.matrix_world @ me.vertices[i].co).z for i in sole[s])
        eb.to_mesh_clear()
    out = []
    for s in "LR":
        planted = [f for f in range(HEAP[0], HEAP[1] + 1)
                   if (ank[s, f + 1] - ank[s, f - 1]).length / 2. < V_PLANT]
        runs, run = [], None
        for f in range(HEAP[0], HEAP[1] + 2):
            if f in planted:
                run = (run[0], f) if run else (f, f)
            elif run:
                runs.append(run)
                run = None
        runs = [r for r in runs if r[1] - r[0] >= 2 or r[0] == HEAP[0]]
        def up(a):
            return sum(low[s, f] > low[s, a] + LIFT for f in range(a - 8, a))
        opening = []
        if runs and runs[0][0] == HEAP[0]:
            for r in runs:
                if r is not runs[0] and up(r[0]) >= 2:
                    break
                opening.append(r)
        lift1 = opening[-1][1] + 1 if opening else HEAP[0]
        if opening and opening[0][0] == HEAP[0]:
            out.append({"frame": HEAP[0], "side": s, "kind": "planted", "end": opening[-1][1] + 1,
                        "note": "planted when the cut opens", "target": "heap (measured)"})
        for a, b in runs:
            if a >= lift1:
                up = sum(low[s, f] > low[s, a] + LIFT for f in range(a - 8, a))
                if up >= 2:
                    out.append({"frame": a, "side": s, "kind": "strike", "end": b + 1, "note": "heap",
                                "target": "heap (measured)"})
            if (a, b) in opening[:-1]:
                continue
            if b < HEAP[1] and sum(low[s, f] > low[s, b] + LIFT for f in range(b + 1, b + 9)) >= 2:
                out.append({"frame": b + 1, "side": s, "kind": "toe-off", "note": "heap", "target": "heap (measured)"})
        L.log("heap", s, "runs", runs, "lift before each (frames above +%.1f cm):" % (LIFT * 100),
              [(a, sum(low[s, f] > low[s, a] + LIFT for f in range(a - 8, a))) for a, b in runs])
    return out


def main():
    bpy.ops.wm.open_mainfile(filepath=L.SHOTS + "/%s.blend" % SHOT)
    rig = bpy.data.objects["MAN_rig"]
    f_lo, f_hi = CUTS[0][1], CUTS[-1][2]
    events = heap_plants(rig)
    for limb, bone in F.LIMB_IK.items():
        for con in rig.pose.bones[bone].constraints:
            if con.type != 'IK' or not con.name.startswith("IK_" + limb + "_"):
                continue
            fc = next(fc for fc in L.fcurves(rig.animation_data.action)
                      if fc.data_path.endswith('constraints["%s"].influence' % con.name))
            full = [int(k.co.x) for k in fc.keyframe_points if k.co.y > .999]
            on, off = min(full), max(full) + 1
            tgt = str(con.target.get("target", ""))
            kind = tgt.split()[0] if tgt else ""
            if kind == "grate":
                kind = "bar"
            if kind == "auto":
                kind = "heap" if on < 806 else "rung"
            if limb.endswith("hand"):
                events.append({"frame": on, "side": "hand", "kind": "touch", "end": off, "note": kind, "limb": limb,
                               "target": tgt})
            else:
                side = limb[0]
                events.append({"frame": on, "side": side, "kind": "strike", "end": off, "note": kind, "target": tgt})
                if off <= f_hi:
                    events.append({"frame": off, "side": side, "kind": "toe-off", "note": kind, "target": tgt})
    os.makedirs(OUT, exist_ok=True)
    for cut, a, b in CUTS:
        ev = sorted((e for e in events if a <= e["frame"] <= b), key=lambda e: (e["frame"], e["side"]))
        json.dump(ev, open("%s/%s.json" % (OUT, cut), "w"), indent=1)
        L.log("contacts", cut, len(ev), [(e["frame"], e["side"], e["kind"], e["note"]) for e in ev])


if __name__ == "__main__":
    main()
