import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix

import pitlib as L
import build_pit as BP

OUT = L.SETS + "/staging.json"
KEYS = L.OPEN + "/glsl/build/climb-keys.json"
F0, F1_, LIFT0 = 768, 959, 816
SEAT = Vector((.04, 8.6))


def r3(v, n=4):
    return [round(float(x), n) for x in v]


def giant_base(draws, f):
    a = f - f % 2
    b = a + 2
    pa = BP.climb(draws[a]['giant'][:3])
    if b not in draws:
        return pa
    return pa.lerp(BP.climb(draws[b]['giant'][:3]), (f - a) / 2.)


def lift_of(draws):
    p0 = giant_base(draws, LIFT0)
    return {f: (giant_base(draws, f) - p0 if f > LIFT0 else Vector()) for f in range(F0, F1_ + 1)}


def char_root(rig, sc, dg, ground_hit):
    er = rig.evaluated_get(dg)
    W = er.matrix_world
    pel = W @ er.pose.bones["root"].head
    left = (W @ er.pose.bones["upperleg01.L"].head) - (W @ er.pose.bones["upperleg01.R"].head)
    fw = left.cross(Vector((0, 0, 1)))
    fw.z = 0.
    fw.normalize()
    rz = math.atan2(fw.x, -fw.y)
    p = Vector((SEAT.x, SEAT.y, pel.z))
    gz = ground_hit(p)
    loc = Vector((p.x, p.y, gz if gz is not None else pel.z - .1))
    return Matrix.Translation(loc) @ Matrix.Rotation(rz, 4, 'Z'), rz, pel, fw


def main():
    bpy.ops.wm.open_mainfile(filepath=L.SHOTS + "/C1o.blend")
    sc = bpy.context.scene
    d = json.load(open(KEYS))
    draws = {x['f']: x for x in d['drawings']}
    rig = bpy.data.objects["MAN_rig"]
    groot = bpy.data.objects["GIANT_ROOT"]

    def under_man(o):
        while o is not None:
            if o == rig:
                return True
            o = o.parent
        return False
    for o in bpy.data.objects:
        if o.type in ('MESH', 'CURVE') and (under_man(o) or o.name.startswith("speck_trail")):
            o.hide_render = True
            o.hide_viewport = True
    lift = lift_of(draws)

    def down(p, dg, top=3.):
        ok, loc, nrm, idx, ob, M = sc.ray_cast(dg, Vector((p.x, p.y, p.z + top)), Vector((0, 0, -1)), distance=top + 6.)
        return (loc, ob.name) if ok else (None, None)

    sc.frame_set(F0)
    dg = bpy.context.evaluated_depsgraph_get()

    def ground_z(p):
        loc = down(p, dg)[0]
        return loc.z if loc is not None else None
    T0, rz, pel, fw = char_root(rig, sc, dg, ground_z)
    Ti = T0.inverted()
    R3i = Ti.to_3x3()

    def A(p, f):
        return Ti @ (Vector(p) - lift[f])

    out = {"note": "C1o staging for motion_build: the CHAR_ROOT, the palm's lift and the static holds in action space (blender/sets/pit/staging.json)", "frame": F0, "rig": "MAN_rig", "shots": {}}
    sh = {"frames": [F0, F1_], "h": [0, 0], "q": [.1, .1],
          "CHAR_ROOT": {"location": r3(T0.translation), "rot_z": round(rz, 5)},
          "lift": {str(f): r3(lift[f]) for f in range(F0, F1_ + 1) if f >= LIFT0},
          "lift_note": "world translation added to the rig from 816 (the palm's carry); 0 before"}
    L.log("CHAR_ROOT", r3(T0.translation), "rot_z %.1f deg" % math.degrees(rz), "pelvis", r3(pel), "facing", r3(fw))
    sc.frame_set(LIFT0)
    dg = bpy.context.evaluated_depsgraph_get()
    hand = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith("hand6_giant")]
    top = []
    for m in hand:
        ev = m.evaluated_get(dg)
        me = ev.to_mesh()
        N = ev.matrix_world.to_3x3()
        for p in me.polygons:
            if (N @ p.normal).normalized().z > .85:
                top.append(A(ev.matrix_world @ p.center, LIFT0))
        ev.to_mesh_clear()
    fd = (R3i @ (groot.matrix_world.to_3x3() @ Vector((0, -1, 0)))).normalized()
    fd.z = 0.
    fd.normalize()
    side = fd.cross(Vector((0, 0, 1)))
    wrist = A(groot.matrix_world.translation, LIFT0)
    al = [(p - wrist).dot(fd) for p in top]
    ac = [(p - wrist).dot(side) for p in top]
    L_ = max(al)
    cut = min(al) + .5 * (L_ - min(al))
    palm_pts = [p for p, a in zip(top, al) if a < cut]
    fing_pts = [p for p, a in zip(top, al) if a >= cut]
    pc = sum(palm_pts, Vector()) / max(len(palm_pts), 1)
    fc = sum(fing_pts, Vector()) / max(len(fing_pts), 1)
    contacts = {"palm": {"centre": r3(pc), "top_z": round(sorted(p.z for p in palm_pts)[len(palm_pts) // 2], 4),
                         "wrist": r3(wrist), "finger_axis": r3(fd), "side_axis": r3(side),
                         "along_from_wrist": [round(min(al), 3), round(L_, 3)],
                         "across": [round(min(ac), 3), round(max(ac), 3)],
                         "knuckles_from_wrist": round(cut, 3),
                         "note": "palm up, flat from ~794; stand on the palm part (wrist .. knuckles), the fingers "
                                 "lie closed and flat beyond it"},
                "fingers": {"centre": r3(fc), "top_z": round(sorted(p.z for p in fing_pts)[len(fing_pts) // 2], 4)
                            if fing_pts else None,
                            "note": "a hand on the fingers for balance while crouched (812-816)"}}
    gx = [round(-3. + .1 * i, 2) for i in range(61)]
    gy = [round(-3. + .1 * j, 2) for j in range(61)]
    Z = []
    for y in gy:
        row = []
        for x in gx:
            pw = T0 @ Vector((x, y, 0.)) + lift[LIFT0]
            loc, ob = down(Vector((pw.x, pw.y, -.7)), dg)
            row.append(round((Ti @ loc).z, 4) if loc is not None else None)
        Z.append(row)
    lo = min(v for r in Z for v in r if v is not None)
    Z = [[v if v is not None else lo for v in r] for r in Z]
    sh["ground"] = {"x": gx, "y": gy, "z": Z,
                    "note": "top of the heap (scatter included) and of the giant palm at its standing pose, action "
                            "space; z rows per y"}
    f = 900
    contacts["wall"] = {"point": r3(A((BP.XR + 1.5, BP.BAY_Y, 3.), f)), "normal": r3(R3i @ Vector((0, -1, 0))),
                        "flue_mouth_left": r3(A((BP.XR - BP.FLUE_HW, BP.BAY_Y, BP.SILL), f)),
                        "flue_mouth_right": r3(A((BP.XR + BP.FLUE_HW, BP.BAY_Y, BP.SILL), f)),
                        "flue_back_normal": r3(R3i @ Vector((0, -1, 0))),
                        "flue_back_point": r3(A((BP.XR, BP.BAY_Y + .75, 4.), f)),
                        "flue_top_z": round(A((BP.XR, BP.BAY_Y, BP.FLUE_TOP), f).z, 4),
                        "note": "the bay wall's face beside the flue (a hand on the wall during the lift, ~822); "
                                "the flue: a 1.24 m wide, 0.75 m deep slot in the wall from the sill up; valid from "
                                "848 (the lift's end; before it the wall slides down past him in action space)"}
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    rungs = []
    for j in range(d['NBIRD']):
        parts = bpy.data.collections.get("BIRD_%d_parts" % j)
        ps = []
        for m in (parts.all_objects if parts else []):
            if m.type == 'MESH':
                ev = m.evaluated_get(dg)
                me = ev.to_mesh()
                ps += [ev.matrix_world @ v.co for v in me.vertices]
                ev.to_mesh_clear()
        if not ps:
            continue
        zt = max(p.z for p in ps)
        near = [p for p in ps if p.z > zt - .025]
        t0 = 864. + 2. * abs(j - 3.)
        r = {"j": j, "usable_from": t0 + 8,
             "body_top": r3(A((BP.XR, sum(p.y for p in near) / len(near), zt), f))}
        for nm, sx in (("grip_left", -1.), ("grip_right", 1.)):
            wing = [p for p in ps if abs(p.x - (BP.XR + sx * .35)) < .06]
            if wing:
                wz = max(p.z for p in wing)
                top = [p for p in wing if p.z > wz - .02]
                r[nm] = r3(A((sum(p.x for p in top) / len(top), sum(p.y for p in top) / len(top), wz), f))
        wing = [p for p in ps if .12 < abs(p.x - BP.XR) < .6]
        r["wing_span_x_world"] = [round(min(p.x for p in wing), 3), round(max(p.x for p in wing), 3)] if wing else None
        rungs.append(r)
    contacts["rungs"] = rungs
    if len(rungs) > 1 and "grip_left" in rungs[0] and "grip_left" in rungs[-1]:
        contacts["rung_spacing"] = round((rungs[-1]["grip_left"][2] - rungs[0]["grip_left"][2]) / (len(rungs) - 1), 4)
    contacts["rungs_note"] = ("nine three-winged porcelain birds braced across the flue's mouth (in front of the wall), "
                              "bottom to top; the wing top is the rung. grip_left / grip_right: the wing's top edge "
                              "0.35 m either side of the bird's body (world -X / +X: his left / right hand when he "
                              "faces the wall); feet stand on the wings the same way. Each braces at 864 + 2|j-3| "
                              "(wings snap flat, settle) and holds weight from usable_from")
    gyw = BP.BAY_Y + .75 + .012
    contacts["grate_bars"] = [{"k": k, "left_end": r3(A((BP.XR - .36, gyw, BP.YG + .08 * k), 950)),
                               "right_end": r3(A((BP.XR + .36, gyw, BP.YG + .08 * k), 950)), "radius": .0095}
                              for k in range(-3, 4)]
    contacts["grate_note"] = ("the grate (0.72 x 0.50 m opening) in the flue's back wall at its top; seven horizontal "
                              "round bars, k -3 (bottom) .. 3 (top); v2's grip: his right hand on bar k -1 near the "
                              "centre at 948, the head lifts to it 948-954")
    holds = {}
    for key, fr in (("armR", (812, 872, 876, 888, 900, 912, 924, 936, 948, 954)), ("armL", (872, 884, 896, 908, 920, 932)),
                    ("legR", (806, 816, 852, 900, 936)), ("legL", (812, 816, 852, 900, 936))):
        e = bpy.data.objects.get("IK_" + key)
        if e is None:
            continue
        for f2 in fr:
            sc.frame_set(f2)
            holds.setdefault(key, {})[str(f2)] = r3(A(e.matrix_world.translation, f2), 3)
    contacts["v2_holds"] = holds
    contacts["v2_holds_note"] = ("v2's wrist/ankle hold points (IK_armR is the man's .L, v2's labels are mirrored); "
                                 "reference only, the new performance need not use them")
    sh["contacts"] = contacts
    sh["beats"] = [{"frame": 768, "kind": "cue", "note": "the giant hand surfaces beside him, opens flat by ~782"},
                   {"frame": 778, "kind": "cue", "note": "shards cascade off the hand"},
                   {"frame": 790, "kind": "cue", "note": "he stands"},
                   {"frame": 806, "kind": "step", "note": "first foot onto the palm"},
                   {"frame": 812, "kind": "step", "note": "second foot; crouched, one hand on the fingers 812-816"},
                   {"frame": 816, "kind": "cue", "note": "the lift begins (palm rises ~2.95 m by 848)"},
                   {"frame": 822, "kind": "cue", "note": "porcelain against the wall (a hand to the wall)"},
                   {"frame": 840, "kind": "cue", "note": "standing on the rising palm, knees soft"},
                   {"frame": 852, "kind": "cue", "note": "turns to the wall, reaches up"},
                   {"frame": 864, "kind": "cue", "note": "the birds brace as rungs"},
                   {"frame": 872, "kind": "touch", "note": "the grip"},
                   {"frame": 876, "kind": "touch", "note": "pulls on the beat: 876, 888, 900, 912, 924, 936"},
                   {"frame": 948, "kind": "touch", "note": "a hand grips the grate's bar; the head lifts; hold to 959"}]
    sh["camera"] = "the edit's cuts (blender/edit/C1o.json): C1o-01 768-815, C1o-02 816-863, C1o-03 864-959"
    out["shots"]["C1o"] = sh
    json.dump(out, open(OUT, "w"), indent=1)
    L.log("wrote", OUT, "palm centre", contacts["palm"]["centre"], "dist %.2f" % pc.xy.length,
          "palm top", contacts["palm"]["top_z"], "along", contacts["palm"]["along_from_wrist"],
          "across", contacts["palm"]["across"], "rungs", len(rungs), "spacing", contacts.get("rung_spacing"),
          "rung0", rungs[0].get("grip_left") if rungs else None, "bar0", contacts["grate_bars"][2]["left_end"],
          "ground z range %.2f..%.2f" % (lo, max(v for r in Z for v in r)))


if __name__ == "__main__":
    main()
