import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
BLENDER = HERE.parents[1]
OPEN = BLENDER.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BLENDER / "lib"))
sys.path.insert(0, str(OPEN / "shader" / "char" / "blender"))
import nightlib as nl
import noise_passes as npx
import stage as st

SET_BLEND = HERE.parent / "night.blend"
MOTIONS = BLENDER / "assets" / "motions"

LOOK = {
    "C5a": dict(fstop=4.0, focus="chest", r0=14, wet=0.0, dew_r=0.0, haze=1 / 9000, mist=0.0, wind=.07),
    "C5b": dict(fstop=2.8, focus="chest", r0=10, wet=.15, dew_r=0.0, haze=1 / 9000, mist=0.0, wind=.05),
    "C5c": dict(fstop=2.0, focus="sky", r0=6, wet=.4, dew_r=0.0, haze=1 / 9000, mist=0.0, wind=.04),
    "C5e": dict(fstop=2.0, focus="face", r0=20, wet=.85, dew_r=1.2, haze=1 / 9000, mist=0.0, wind=.03),
    "C5d": dict(fstop=2.0, focus="face", r0=20, wet=.85, dew_r=1.2, haze=1 / 9000, mist=0.0, wind=.03),
}
PREV = {"C5c": "C5b", "C5e": "C5c", "C5d": "C5e"}
LAYOUT = {"C5e": ("C5e", 4416, 4607), "C5d": ("C5e", 4416, 4607)}
FIT_GROUND = {"C5a"}


def load_set():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    with bpy.data.libraries.load(str(SET_BLEND), link=False) as (src, dst):
        dst.collections = ["NIGHT", "NIGHT_Src"]
        dst.worlds = ["NIGHT_World"]
    for c in dst.collections:
        scene.collection.children.link(c)
    scene.world = dst.worlds[0]
    scene.view_layers[0].layer_collection.children["NIGHT_Src"].exclude = True
    heavy = ["NIGHT_GroundNear", "NIGHT_GroundBand", "NIGHT_GroundMid", "NIGHT_GroundFar", "STARS"]
    with bpy.data.libraries.load(str(SET_BLEND), link=True) as (src, dst):
        dst.meshes = heavy
    for me in dst.meshes:
        ob = bpy.data.objects[me.name]
        mats = [sl.material for sl in ob.material_slots]
        old = ob.data
        ob.data = me
        for sl, m in zip(ob.material_slots, mats):
            sl.link = "OBJECT"
            sl.material = m
        bpy.data.meshes.remove(old)
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type == "NODES" and m.name == "Meadow":
                m.show_viewport = False
    return scene


def _bone_w(rig, name, tail=False):
    pb = rig.pose.bones[name]
    return rig.matrix_world @ (pb.tail if tail else pb.head)


def _sample(scene, rig, frames, names=("root", "spine05", "head", "foot.L", "foot.R", "wrist.R")):
    out = {n: [] for n in names}
    out["head_mid"], out["face"] = [], []
    for f in frames:
        scene.frame_set(f)
        for n in names:
            out[n].append(np.array(_bone_w(rig, n)))
        out["head_mid"].append(np.array((_bone_w(rig, "head") + _bone_w(rig, "head", True)) * .5))
        out["face"].append(np.array((_bone_w(rig, "eye.L") + _bone_w(rig, "eye.R")) * .5))
    return {k: np.array(v) for k, v in out.items()}


def _assign(rig, act):
    ad = rig.animation_data_create()
    ad.action = act
    if getattr(act, "slots", None) and len(act.slots):
        ad.action_slot = act.slots[0]


def _load_action(shot):
    import motion_fit
    return motion_fit.load_action(str(MOTIONS / f"{shot}.blend"), shot)


def _pose_at(scene, rig, act, f):
    _assign(rig, act)
    scene.frame_set(f)
    return np.array(_bone_w(rig, "spine05")), np.array(_bone_w(rig, "head"))


def anchor(scene, rig, shot):
    if shot in ("C5a", "C5b"):
        s = st.stage(shot, st.SHOTS[shot][0])
        return s["fig"], s["rot_z"]
    prev = PREV[shot]
    loc, rz = anchor(scene, rig, prev)
    rig.location, rig.rotation_euler = loc, (0, 0, rz)
    a, b = st.SHOTS[prev]
    pp, ph = _pose_at(scene, rig, _load_action(prev), b)
    a2, _ = st.SHOTS[shot]
    rig.location, rig.rotation_euler = (0, 0, 0), (0, 0, 0)
    qp, qh = _pose_at(scene, rig, _load_action(shot), a2)
    v_prev, v_this = (ph - pp)[:2], (qh - qp)[:2]
    yaw = math.atan2(v_prev[1], v_prev[0]) - math.atan2(v_this[1], v_this[0])
    R = np.array([[math.cos(yaw), -math.sin(yaw)], [math.sin(yaw), math.cos(yaw)]])
    mid_prev, mid_this = (pp + ph)[:2] / 2, R @ ((qp + qh)[:2] / 2)
    t = mid_prev - mid_this
    return (float(t[0]), float(t[1]), float(loc[2])), yaw


def add_man(scene, shot):
    import noise_char as nc
    a, b = st.SHOTS[shot]
    rig = nc.add_man(scene=scene, name="MAN", h=st.human_at(a), collection="CHAR", lod="hero")
    rig["arc_nature"] = 1.0
    loc, rz = anchor(scene, rig, shot)
    rig.location = (loc[0], loc[1], st.ground1(loc[0], loc[1]))
    rig.rotation_euler = (0, 0, rz)
    _assign(rig, _load_action(shot))
    if shot in FIT_GROUND:
        import motion_fit
        _assign(rig, motion_fit.fit_to_ground(rig, rig.animation_data.action,
                                              ground=[bpy.data.objects["NIGHT_GroundNear"]], sink=.015))
    for f in range(a, b + 1, 4):
        nc.set_state(rig, frame=f, h=st.human_at(f))
    nc.set_state(rig, frame=b, h=st.human_at(b))
    for f in range(a, b + 1):
        nc.set_state(rig, frame=f, bead=npx.speck_level(shot, f))
    if not any(fc.data_path == '["breath"]' for fc in npx._fcurves(rig.animation_data.action)):
        for f in range(a, b + 1):
            nc.set_state(rig, frame=f, breath=.5 + .5 * math.sin(2 * math.pi * (f - a) / 96))
    return rig


def look_at(ob, eye, target, f, prev=None, up=None):
    ob.location = Vector(eye)
    ob.rotation_mode = "QUATERNION"
    fw = (Vector(target) - Vector(eye)).normalized()
    if up is None:
        q = fw.to_track_quat("-Z", "Y")
    else:
        y = (Vector(up) - fw * fw.dot(Vector(up))).normalized()
        x = y.cross(-fw)
        q = Matrix((x, y, -fw)).transposed().to_quaternion()
    if prev is not None and prev.dot(q) < 0:
        q.negate()
    ob.rotation_quaternion = q
    ob.keyframe_insert("location", frame=f)
    ob.keyframe_insert("rotation_quaternion", frame=f)
    return q


HANDHELD = {"C5a": (.012, .004), "C5b": (.01, .004), "C5c": (.004, .0025), "C5e": (.003, .003), "C5d": (.012, .004)}


def handheld(shot, f):
    amp, rot = HANDHELD[shot]
    t = f / 24.0
    def n(k):
        return (math.sin(t * 1.27 + k * 1.7) * .5 + math.sin(t * .61 + k * 2.9) * .35 + math.sin(t * 2.3 + k * .4) * .15)
    return Vector((n(1) * amp, n(2) * amp, n(3) * amp * .6)), (n(4) * rot, n(5) * rot, n(6) * rot * .5)


def smooth(P, w=25):
    if len(P) < 3:
        return P
    k = np.ones(w) / w
    pad = np.pad(P, ((w // 2, w // 2), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, i], k, mode="valid") for i in range(P.shape[1])], -1)


def camera_track(shot, frames, S):
    out = []
    root = smooth(S["root"]) if shot in ("C5a", "C5d") else S["root"]
    for i, f in enumerate(frames):
        s = st.stage(shot, f)
        up = None
        fig_v2 = Vector(s["fig"])
        eye, tgt = Vector(s["cam"]), Vector(s["tgt"])
        if shot in ("C5a", "C5d"):
            fx, fy = root[i][0], root[i][1]
            fz = st.ground1(fx, fy)
            d = Vector((fx, fy, fz)) - fig_v2
            if shot == "C5d":
                eye_d = Vector((0, 0, 0))
                d.z = 0
                tgt = tgt + d
                eye = eye + eye_d
            else:
                eye = eye + Vector((d.x, d.y, 0))
                eye.z = st.ground1(eye.x, eye.y) + 1.05
                tgt = tgt + d
        elif shot == "C5c":
            h0 = Vector(S["head_mid"][0])
            eye = Vector((h0.x - .45, h0.y + .2, 0))
            eye.z = st.ground1(eye.x, eye.y) + .4
            tgt = eye + Vector((.42, -.66, .62))
        elif shot == "C5e":
            fc_ = Vector(smooth(S["face"], 9)[i])
            pel = Vector(smooth(S["spine05"], 9)[i])
            cd = (fc_ - pel); cd.z = 0; cd.normalize()
            sd = Vector((cd.y, -cd.x, 0))
            u = (f - 4416) / 48
            eye = fc_ - cd * (.2 - .04 * st.ease(u)) + Vector((0, 0, .78 - .1 * st.ease(u))) + sd * .06
            tgt = fc_ + cd * .015
            up = cd
        chest = Vector(S["spine05"][i]) + Vector((0, 0, .35))
        if LOOK[shot]["focus"] == "chest":
            foc = (chest - eye).length
        elif LOOK[shot]["focus"] == "face":
            foc = (Vector(S["face"][i]) - eye).length
        else:
            foc = 2000.0
        out.append((eye, tgt, foc, s["lens"], s, up))
    return out


def trail_object(scene, shot, frames, S):
    pts, pf = [], []
    for i, f in enumerate(frames):
        for k in ("foot.L", "foot.R"):
            p = S[k][i]
            if p[2] - st.ground1(p[0], p[1]) < .14:
                pts.append(p); pf.append(f)
    if not pts:
        pts, pf = [np.array([1e4, 1e4, 0])], [1e9]
    me = bpy.data.meshes.new("NIGHT_Trail")
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.array(pts, dtype=np.float32).ravel())
    a = me.attributes.new("pf", "FLOAT", "POINT")
    a.data.foreach_set("value", np.array(pf, dtype=np.float32))
    ob = bpy.data.objects.new("NIGHT_Trail", me)
    ob.hide_render = True
    scene.collection.objects.link(ob)
    return ob


def flat_object(scene, rig, shot):
    ob = bpy.data.objects.new("NIGHT_Flat", None)
    scene.collection.objects.link(ob)
    if shot == "C5a":
        ob.location = (1e4, 1e4, 0)
        return ob, None
    b = st.SHOTS["C5b"][1]
    loc, rz = anchor(scene, rig, "C5b")
    rig_loc, rig_rot = rig.location.copy(), rig.rotation_euler.copy()
    ad = rig.animation_data
    act, slot = ad.action, ad.action_slot
    rig.location, rig.rotation_euler = loc, (0, 0, rz)
    pp, ph = _pose_at(scene, rig, _load_action("C5b"), b)
    rig.location, rig.rotation_euler = rig_loc, rig_rot
    ad.action = act
    ad.action_slot = slot
    axis = (ph - pp)[:2]
    ang = math.atan2(axis[1], axis[0])
    c = (pp[:2] + ph[:2]) / 2 - axis / np.linalg.norm(axis) * .25
    ob.location = (c[0], c[1], st.ground1(c[0], c[1]))
    ob.rotation_euler = (0, 0, ang)
    ob.scale = (1.05, .42, 1)
    return ob, (4236, 4262)


def plan_anchors(scene, shot, rig, S):
    base = Vector(S["spine05"][0])
    pts = {"STAR": base + Vector(nl.VENUS_DIR).normalized() * 1000.0,
           "ZENITH": base + Vector(st.POLE) * 1000.0,
           "DAWN": base + Vector((math.sin(1.7), math.cos(1.7), .02)).normalized() * 1000.0}
    out = {"MAN": rig}
    for k, p in pts.items():
        e = bpy.data.objects.new(k, None)
        e.location = p
        scene.collection.objects.link(e)
        out[k] = e
    return out

def cut_spans(scene, a, b):
    ms = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)
    if not ms:
        return [(scene.camera, a, b)]
    out = []
    for i, m in enumerate(ms):
        lo, hi = max(m.frame, a), min(ms[i + 1].frame - 1 if i + 1 < len(ms) else b, b)
        if i == 0:
            lo = a
        if lo <= hi:
            out.append((m.camera, lo, hi))
    return out


NEAR_BOX = (-44.9, 64.9, -34.9, 34.9)


def meadow(scene, shot, frames, S, rig, look, lens_at):
    a, b = frames[0], frames[-1]
    lshot, la, lb = LAYOUT.get(shot, (shot, a, b))
    spans = cut_spans(scene, la, lb)
    assert len(spans) <= nl.MEADOW_CUTS, spans
    k = nl.MEADOW_CUTS // len(spans)
    parts = []
    for cam, lo, hi in spans:
        edges = np.linspace(lo, hi + 1, k + 1).round().astype(int)
        parts += [(cam, int(edges[i]), int(edges[i + 1]) - 1) for i in range(k) if edges[i + 1] > edges[i]]
    r0 = look["r0"]
    rects, slots = [], []
    for cam, lo, hi in parts:
        fs = sorted(set(list(range(lo, hi + 1, 4)) + [hi]))
        M, L = [], []
        for f in fs:
            scene.frame_set(f)
            M.append(cam.matrix_world.copy())
            L.append(cam.data.lens)
        mid = M[len(M) // 2]
        pm, fm = mid.translation, -mid.col[2].xyz.normalized()
        disp = max((m.translation - pm).length for m in M)
        sweep = max(math.acos(max(-1.0, min(1.0, fm.dot(-m.col[2].xyz.normalized())))) for m in M)
        half_diag = math.atan(math.hypot(18.0, 18.0 * 9 / 16) / min(L))
        q = mid.to_quaternion()
        q = type(q)([round(x, 2) for x in q]).normalized()
        slots.append(dict(loc=Vector([round(x * 4) / 4 for x in pm]), rot=q,
                          R0=round(2 * (r0 * min(max(L[len(L) // 2] / 35.0, .6), 4.0) + disp)) / 2,
                          Cull=round(math.cos(min(half_diag + math.radians(22) + sweep, math.pi * .95)), 2),
                          Near=round(2 * (5.0 + disp)) / 2))
        pts = []
        for m in M:
            p = m.translation
            if p.z - st.ground1(p.x, p.y) > 3.0:
                continue
            fw = Vector((-m.col[2].x, -m.col[2].y))
            fw = fw.normalized() if fw.length > .2 else Vector((0, 0))
            t = math.tan(math.atan(18.0 / min(L)))
            for d in (0.0, 1.5, 3.0, 5.0):
                c, pad = Vector((p.x, p.y)) + fw * d, 1.2 + d * t
                pts += [(c.x - pad, c.y - pad), (c.x + pad, c.y + pad)]
        if pts:
            P = np.array(pts)
            rects.append((*P.min(0), *P.max(0)))
    body = np.concatenate([S[k][:, :2] for k in ("root", "head", "foot.L", "foot.R")])
    rects.append((*(body.min(0) - 1.6), *(body.max(0) + 1.6)))
    R = []
    for x0, y0, x1, y1 in rects:
        x0, x1 = max(math.floor(x0), NEAR_BOX[0]), min(math.ceil(x1), NEAR_BOX[1])
        y0, y1 = max(math.floor(y0), NEAR_BOX[2]), min(math.ceil(y1), NEAR_BOX[3])
        if x0 < x1 and y0 < y1:
            R.append((round(x0, 1), round(x1, 1), round(y0, 1), round(y1, 1)))
    U = np.array(R)

    def keep(cx, cy):
        k = np.zeros(cx.shape, dtype=bool)
        for x0, x1, y0, y1 in R:
            k |= (cx > x0) & (cx < x1) & (cy > y0) & (cy < y1)
        return k

    hc = bpy.data.collections.new("NIGHT_Hero")
    scene.collection.children.link(hc)
    scene.view_layers[0].layer_collection.children["NIGHT_Hero"].exclude = True
    hero_ground = nl.grid_object("NIGHT_HeroGround", U[:, 0].min(), U[:, 1].max(), U[:, 2].min(), U[:, 3].max(), .1,
                                 hc, keep=keep)
    print(f"MEADOW {shot}: hero ground {len(hero_ground.data.polygons) * .01:.0f} m2 in rects {R}")
    tall = st.stage(lshot, la)["grass_k"] / .55 * .9 + .1
    for name in ("NIGHT_MeadowNear", "NIGHT_MeadowBand"):
        ob = bpy.data.objects[name]
        ob.cycles.use_motion_blur = ob.cycles.use_deform_motion = False
        nl.set_inputs(ob, "Meadow", Hole=hero_ground, Tall=tall)
        for i in range(nl.MEADOW_CUTS):
            s = slots[i] if i < len(slots) else None
            e = None
            if s:
                e = bpy.data.objects.get(f"NIGHT_LOD{i}") or bpy.data.objects.new(f"NIGHT_LOD{i}", None)
                if e.name not in scene.collection.objects:
                    scene.collection.objects.link(e)
                e.rotation_mode = "QUATERNION"
                e.location, e.rotation_quaternion = s["loc"], s["rot"]
            nl.set_inputs(ob, "Meadow", **{f"Cut{i}": e, f"R0_{i}": s["R0"] if s else 0.0,
                                           f"Cull{i}": s["Cull"] if s else 1.0, f"Near{i}": s["Near"] if s else 0.0})
    near = bpy.data.objects["NIGHT_MeadowNear"]
    for c in list(near.users_collection):
        c.objects.unlink(near)
    hc.objects.link(near)
    sw = bpy.data.objects.new("NIGHT_MeadowSway", bpy.data.meshes.new("NIGHT_MeadowSway"))
    bpy.data.collections["NIGHT_Terrain"].objects.link(sw)
    sw.cycles.use_motion_blur = sw.cycles.use_deform_motion = False
    smod = sw.modifiers.new("Sway", "NODES")
    smod.show_viewport = False
    smod.node_group = nl.sway_group()
    nl.set_inputs(sw, "Sway", Source=near, Wind=look["wind"])

    trail = trail_object(scene, shot, frames, S)
    flat, ramp = flat_object(scene, rig, shot)
    dew_at = bpy.data.objects.new("NIGHT_DewAt", None)
    scene.collection.objects.link(dew_at)
    hm = S["head_mid"][-1] if shot == "C5e" else S["head_mid"][0] if shot == "C5d" else S["spine05"][-1]
    dew_at.location = Vector([round(x * 20) / 20 for x in hm])
    ob = bpy.data.objects.new("NIGHT_MeadowHero", bpy.data.meshes.new("NIGHT_MeadowHero"))
    bpy.data.collections["NIGHT_Terrain"].objects.link(ob)
    ob.cycles.use_motion_blur = ob.cycles.use_deform_motion = False
    mod = ob.modifiers.new("Meadow", "NODES")
    mod.show_viewport = False
    mod.node_group = nl.meadow_group(static=False)
    src = {k: bpy.data.collections[f"NIGHT_Src{k}"] for k in ("Grass", "Stems", "Flowers", "Filler", "Stones", "Dune")}
    nl.set_inputs(ob, "Meadow", Terrain=hero_ground, Density=30.0, Seed=2000, Tall=tall, DewMat=nl.water_material(),
                  Flat=flat, Trail=trail, TrailK=1.0 if shot in ("C5a", "C5b") else 0.0,
                  Wind=look["wind"], DewAt=dew_at, DewR=look["dew_r"], **src)
    for f in frames:
        half_diag = math.atan(math.hypot(18.0, 18.0 * 9 / 16) / lens_at[f])
        nl.key_input(ob, "Meadow", "CullCos", math.cos(min(half_diag + math.radians(22), math.pi * .95)), f)
        nl.key_input(ob, "Meadow", "R0", r0 * min(max(lens_at[f] / 35.0, .6), 4.0), f)
    if shot == "C5b":
        for f, v in ((a, 0.0), (ramp[0], 0.0), (ramp[1], 1.0)):
            nl.key_input(ob, "Meadow", "FlatK", v, f)
    else:
        nl.set_inputs(ob, "Meadow", FlatK=0.0 if shot == "C5a" else 1.0)

FG_TUFTS = {"C5a": {"C5a-01": (4008, 4079)}}


def fg_tufts(scene, cam, cut, lo, hi, end, seed=7):
    rng = np.random.default_rng(seed)
    d_ = cam.data
    sw, shh = d_.sensor_width, d_.sensor_width * 9 / 16
    pts, idx, rz, sc = [], [], [], []
    grass = sorted((o for o in bpy.data.collections["NIGHT_SrcGrass"].objects if o.name.startswith("NG_meadow")),
                   key=lambda o: o.name)
    stems = sorted((o for o in bpy.data.collections["NIGHT_SrcStems"].objects if not o.name.startswith("NS_quaking")),
                   key=lambda o: o.name)
    src = sorted(grass + stems, key=lambda o: o.name)
    for f in range(lo, hi + 1, 4):
        scene.frame_set(f)
        m = cam.matrix_world.copy()
        lens = d_.lens
        for i in range(20):
            d = float(rng.uniform(3.6, 4.7))
            u = float(rng.uniform(-1.3, 1.3))
            yt = float(rng.uniform(.16, .40))
            top = m @ Vector((u * d * sw / 2 / lens, (yt - .5) * d * shh / lens, -d))
            gz = st.ground1(top.x, top.y)
            hgt = top.z - gz
            if not 1.0 < hgt < 2.4:
                continue
            o = grass[int(rng.integers(len(grass)))] if i % 4 else stems[int(rng.integers(len(stems)))]
            zs = hgt / max(o.dimensions.z, .05)
            xy = float(rng.uniform(2.0, 3.0)) if o in grass else float(rng.uniform(1.0, 1.4))
            pts.append((top.x, top.y, gz))
            idx.append(src.index(o))
            rz.append(float(rng.uniform(0, 2 * math.pi)))
            sc.append((xy, xy, zs))
    col = bpy.data.collections.get("NIGHT_FgSrc") or bpy.data.collections.new("NIGHT_FgSrc")
    if col.name not in bpy.data.collections["NIGHT_Src"].children:
        bpy.data.collections["NIGHT_Src"].children.link(col)
    for o in src:
        if o.name not in col.objects:
            col.objects.link(o)
    me = bpy.data.meshes.new("NIGHT_FgTufts")
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.array(pts, dtype=np.float32).ravel())
    for name, typ, vals in (("idx", "INT", idx), ("rz", "FLOAT", rz)):
        me.attributes.new(name, typ, "POINT").data.foreach_set("value", np.array(vals))
    me.attributes.new("sc", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.array(sc, dtype=np.float32).ravel())
    ob = bpy.data.objects.new("NIGHT_FgTufts", me)
    bpy.data.collections["NIGHT_Hero"].objects.link(ob)
    ng = bpy.data.node_groups.new("NIGHT_FgTufts", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    from nodes import Tree
    T = Tree(ng)
    gi, go = T.n("NodeGroupInput"), T.n("NodeGroupOutput")
    ci = T.n("GeometryNodeCollectionInfo", transform_space="ORIGINAL")
    T.set(ci, "Collection", col); T.set(ci, "Separate Children", True); T.set(ci, "Reset Children", True)
    ai = T.n("GeometryNodeInputNamedAttribute", data_type="INT"); T.set(ai, "Name", "idx")
    ar = T.n("GeometryNodeInputNamedAttribute", data_type="FLOAT"); T.set(ar, "Name", "rz")
    asc = T.n("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR"); T.set(asc, "Name", "sc")
    cz = T.n("ShaderNodeCombineXYZ"); T.link((ar, "Attribute"), (cz, "Z"))
    e2r = T.n("FunctionNodeEulerToRotation"); T.link((cz, 0), (e2r, 0))
    ip = T.n("GeometryNodeInstanceOnPoints")
    T.link((gi, 0), (ip, "Points")); T.link((ci, 0), (ip, "Instance")); T.set(ip, "Pick Instance", True)
    T.link((ai, "Attribute"), (ip, "Instance Index")); T.link((e2r, 0), (ip, "Rotation"))
    T.link((asc, "Attribute"), (ip, "Scale"))
    T.link((ip, "Instances"), (go, 0))
    mod = ob.modifiers.new("Tufts", "NODES")
    mod.node_group = ng
    sw_ob = bpy.data.objects.new("NIGHT_FgSway", bpy.data.meshes.new("NIGHT_FgSway"))
    bpy.data.collections["NIGHT_Terrain"].objects.link(sw_ob)
    sw_ob.cycles.use_motion_blur = sw_ob.cycles.use_deform_motion = False
    smod = sw_ob.modifiers.new("Sway", "NODES")
    smod.show_viewport = False
    smod.node_group = nl.sway_group()
    nl.set_inputs(sw_ob, "Sway", Source=ob, Wind=.04)
    for f, hide in ((lo, False), (hi + 1, True)):
        if f <= end:
            sw_ob.hide_render = hide
            sw_ob.keyframe_insert("hide_render", frame=f)
    if sw_ob.animation_data and sw_ob.animation_data.action:
        for fc in npx._fcurves(sw_ob.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"
    print(f"FG_TUFTS {cut}: {len(pts)} tufts")


def bead_light(scene, rig, shot):
    import noise_char as nc
    a, b = st.SHOTS[shot]
    ld = bpy.data.lights.new("BEAD_Light", "POINT")
    ld.color = (1.0, .55, .2)
    ld.shadow_soft_size = .06
    ld.use_soft_falloff = True
    lo = bpy.data.objects.new("BEAD_Light", ld)
    bpy.data.collections["CHAR"].objects.link(lo)
    lo.parent, lo.parent_type, lo.parent_bone = rig, "BONE", "bead"
    lo.matrix_parent_inverse = Matrix.Identity(4)
    lo.location = (0, -rig.pose.bones["bead"].length, 0)
    blk = bpy.data.collections.new("BEAD_Through")
    m = nc.meshes(rig)
    for k in ("body", "shirt", "beadglass"):
        if k in m:
            blk.objects.link(m[k])
    for co in blk.collection_objects:
        co.light_linking.link_state = "EXCLUDE"
    lo.light_linking.blocker_collection = blk
    npx.key_speck_level(ld, shot, data_path="energy", scale=4 * math.pi ** 2 * .02 * 1.15)
    return lo


def dawn_rake(scene, a, b):
    ld = bpy.data.lights.new("DAWN_Rake", "SUN")
    ld.color = (.73, .82, 1.0)
    ld.angle = math.radians(8)
    lo = bpy.data.objects.new("DAWN_Rake", ld)
    scene.collection.objects.link(lo)
    lo.rotation_mode = "QUATERNION"
    lo.rotation_quaternion = (-Vector((.85, -.2, .38)).normalized()).to_track_quat("-Z", "Y")
    for f in sorted(set(range(a, b + 1, 4)) | {b}):
        ld.energy = .9 * (.4 + .6 * st.ease((f - 4416) / 40)) * (1 + .5 * st.ease((f - 4464) / 140))
        ld.keyframe_insert("energy", frame=f)


def haze_colour(s):
    day = st.ss(-.2, .0, s["sun_el"])
    pre = st.ss(-.2, -.06, s["sun_el"]) * (1 if math.sin(s["sun_az"]) > 0 else 0)
    amb = [st.mix(a, b, day * day) for a, b in zip((.006, .009, .02), (.2, .22, .34))]
    amb = [st.mix(a, b, pre) for a, b in zip(amb, (.12, .15, .22))]
    return tuple(1.2 * x for x in amb)


CRANE = HERE / "crane.json"
CRANE_RANGE = (4416, 4607)


def crane_bake(scene, cam):
    out = {}
    for f in range(CRANE_RANGE[0], CRANE_RANGE[1] + 1):
        scene.frame_set(f)
        d = cam.data.dof
        foc = -(cam.matrix_world.inverted() @ d.focus_object.matrix_world.translation).z if d.focus_object \
            else d.focus_distance
        out[f] = dict(m=[x for row in cam.matrix_world for x in row], lens=cam.data.lens, focus=foc,
                      fstop=d.aperture_fstop)
    tmp = CRANE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out))
    os.replace(tmp, CRANE)


def crane_apply(scene, cam):
    data = json.loads(CRANE.read_text())
    cam.parent = None
    cam.constraints.clear()
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.data.dof.focus_object = None
    cam.rotation_mode = "QUATERNION"
    for f in range(CRANE_RANGE[0], CRANE_RANGE[1] + 1):
        r = data[str(f)]
        cam.matrix_world = Matrix([r["m"][i:i + 4] for i in range(0, 16, 4)])
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam.data.lens = r["lens"]
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.dof.focus_distance = r["focus"]
        cam.data.dof.keyframe_insert("focus_distance", frame=f)
        cam.data.dof.aperture_fstop = r["fstop"]
        cam.data.dof.keyframe_insert("aperture_fstop", frame=f)
    for idb in (cam, cam.data):
        for fc in npx._fcurves(idb.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"


def build(shot, save=True):
    a, b = st.SHOTS[shot]
    frames = list(range(a, b + 1))
    scene = load_set()
    npx.setup(scene, shot, resolution=(1920, 1080))
    look = LOOK[shot]
    cy = scene.cycles
    cy.samples, cy.adaptive_min_samples = 128, 16
    cy.use_adaptive_sampling, cy.adaptive_threshold = True, .03
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 6, 3, 2
    cy.transmission_bounces, cy.volume_bounces, cy.transparent_max_bounces = 6, 0, 12
    cy.caustics_reflective = cy.caustics_refractive = False
    cy.sample_clamp_indirect = 6.0
    cy.use_light_tree = True
    cy.volume_step_rate = 4.0
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = .5
    scene.frame_current = a

    rig = add_man(scene, shot)
    S = _sample(scene, rig, frames)

    cam_d = bpy.data.cameras.new("CAM")
    cam_d.sensor_fit, cam_d.sensor_width = "HORIZONTAL", st.SENSOR_W
    cam_d.clip_start, cam_d.clip_end = .02, 60000.0
    cam_d.dof.use_dof = True
    cam_d.dof.aperture_fstop = look["fstop"]
    cam_d.dof.aperture_blades = 7
    cam_d.dof.aperture_ratio = 1.0
    cam = bpy.data.objects.new("CAM", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    track = camera_track(shot, frames, S)
    q = None
    for f, (eye, tgt, foc, lens, s, up) in zip(frames, track):
        dp, (rp, ry, rr) = handheld(shot, f)
        q = look_at(cam, eye + dp, tgt + dp, f, q, up)
        from mathutils import Euler
        cam.rotation_quaternion = cam.rotation_quaternion @ Euler((rp, ry, rr)).to_quaternion()
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam_d.lens = lens
        cam_d.keyframe_insert("lens", frame=f)
        cam_d.dof.focus_distance = foc
        cam_d.dof.keyframe_insert("focus_distance", frame=f)

    import noise_cam as ncam
    if (BLENDER / "edit" / f"{shot}.json").exists():
        ncam.apply_edit(scene, shot, plan_anchors(scene, shot, rig, S))
    if shot == "C5e":
        crane_bake(scene, ncam.frame_of_camera(scene, a))
    elif shot == "C5d":
        crane_apply(scene, ncam.frame_of_camera(scene, a))
    lens_at = {f: ncam.frame_of_camera(scene, f).data.lens for f in frames}

    stars = bpy.data.objects["STARS"]
    vmat = bpy.data.materials["NIGHT_Venus"].node_tree.nodes["VenusLevel"].outputs[0]
    for f in frames:
        s = st.stage(shot, f)
        nl.key_sky(scene, s, f)
        stars.rotation_euler = (0, 0, -s["night_rot"])
        stars.keyframe_insert("rotation_euler", index=2, frame=f)
        pxa = 2.0 * 10.125 / (1080 * lens_at[f])
        maglim = -1.0 + 9.5 * min(s["star_k"] * 1.6, 1.0) if shot == "C5a" else 8.5
        nl.key_input(stars, "Stars", "PxA", pxa, f)
        nl.key_input(stars, "Stars", "Trail", s["trail"], f)
        nl.key_input(stars, "Stars", "MagLim", maglim, f)
        nl.key_input(stars, "Stars", "StarK", s["star_k"], f)
        vk = st.ss(4076, 4084, f) * (1 - st.ss(4300, 4330, f))
        vr = 12.0 * pxa * nl.SKY_R
        bpy.data.objects["VENUS"].scale = (vr, vr, vr)
        bpy.data.objects["VENUS"].keyframe_insert("scale", frame=f)
        vmat.default_value = 200.0 / (math.pi * 144 * .08) * vk
        vmat.keyframe_insert("default_value", frame=f)
        air = bpy.data.node_groups["NIGHT_Air"].nodes
        air["Haze"].outputs[0].default_value = haze_colour(s) + (1.0,)
        air["Haze"].outputs[0].keyframe_insert("default_value", frame=f)
        air["Density"].outputs[0].default_value = look["haze"]
        air["Density"].outputs[0].keyframe_insert("default_value", frame=f)
    mist = bpy.data.materials["NIGHT_MistMat"].node_tree.nodes["MistDensity"].outputs[0]
    mist.default_value = look["mist"]
    mob = bpy.data.objects["NIGHT_Mist"]
    mob.hide_render = look["mist"] <= 0
    if not mob.hide_render:
        mob.scale, mob.location = (900, 700, 14), (520, 0, -16)
    bpy.data.node_groups["NIGHT_Wet"].nodes["Wet"].outputs[0].default_value = look["wet"]

    meadow(scene, shot, frames, S, rig, look, lens_at)
    for cut, (lo, hi) in FG_TUFTS.get(shot, {}).items():
        fg_tufts(scene, ncam.frame_of_camera(scene, lo), cut, lo, hi, b)

    import noise_char as nc
    bead = nc.bead(rig)
    sp = bpy.data.node_groups["NIGHT_Spill"]
    sp.nodes["BeadCoord"].object = bead
    npx.key_speck_level(sp.nodes["Level"].outputs[0], shot)
    bead_light(scene, rig, shot)
    if shot in ("C5e", "C5d"):
        dawn_rake(scene, a, b)
    npx.mark_figures(bpy.data.collections["CHAR"])
    expo = json.loads((HERE / "expo.json").read_text())[shot]
    npx.set_display(shot, mode="aces", expo=1.0, expo_frames=expo, fig_expo=1.0)
    for fc in _all_fcurves(scene):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    scene.frame_set(a)
    if save:
        out = BLENDER / "shots" / f"{shot}.blend"
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_name(out.stem + ".tmp.blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_mainfile(compress=True)
        os.replace(tmp, out)
        print("SAVED", out)
    return scene


def _all_fcurves(scene):
    ids = [scene.world, scene.world.node_tree, bpy.data.objects["CAM"], bpy.data.objects["CAM"].data,
           bpy.data.objects["STARS"], bpy.data.objects["VENUS"], bpy.data.materials["NIGHT_Venus"].node_tree,
           bpy.data.node_groups["NIGHT_Air"], bpy.data.objects["NIGHT_MeadowHero"]]
    for idb in ids:
        ad = getattr(idb, "animation_data", None)
        if ad and ad.action:
            yield from npx._fcurves(ad.action)
