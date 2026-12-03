import json
import math
import random

import bpy

import hall_kit as hk

S = hk.S
FIG_Z = (1.3 + .04) * S
BELT2_OFF = .6 * S
MOTIONS = "LOOPS_hall"
STEP = "loop_step"
LOOK = "look_up"
BEAT = 12
OURS_LATE = 3
OURS_Y96 = 22.0
HEAD = ('"neck01"', '"neck02"', '"neck03"', '"head"')


def _head_only(action):
    for layer in action.layers:
        for st in layer.strips:
            for slot in action.slots:
                bag = st.channelbag(slot)
                if bag is None:
                    continue
                for fc in list(bag.fcurves):
                    if not any(h in fc.data_path for h in HEAD):
                        bag.fcurves.remove(fc)
    return action


def _animate_copy(nc, rig, step, look, start, frames, freeze, late=0):
    strip = nc.set_action(rig, step, start=start + late)
    strip.action_frame_end = strip.action_frame_start + BEAT
    strip.use_sync_length = False
    strip.repeat = math.ceil((frames[1] + 2 * BEAT - start) / BEAT)
    if look is not None and freeze is None:
        bar = (frames[0] // 48) * 48
        while bar <= frames[1]:
            s = nc.set_action(rig, look, start=bar + 12 + late)
            s.blend_type = "REPLACE"
            s.blend_in, s.blend_out = 3, 4
            s.extrapolation = "NOTHING"
            bar += 48
    if freeze is not None:
        for tr in rig.animation_data.nla_tracks:
            for s in tr.strips:
                s.use_animated_time = True
                span = s.action_frame_end - s.action_frame_start
                s.strip_time = s.action_frame_start + ((freeze - s.frame_start) % span) if s.repeat > 1 else \
                    min(max(freeze - s.frame_start + s.action_frame_start, s.action_frame_start), s.action_frame_end)
    return strip


def _travel_keys(inst, y0, pitch, start, frames, freeze):
    def y_at(f):
        return y0 - pitch * math.floor((f - start) / BEAT)
    if freeze is not None:
        inst.location.y = y_at(freeze)
        return
    ad = inst.animation_data_create()
    ad.action = bpy.data.actions.new(inst.name)
    fc = ad.action.fcurve_ensure_for_datablock(inst, "location", index=1)
    ks = list(range(start + math.ceil((frames[0] - 2 - start) / BEAT) * BEAT, frames[1] + 3, BEAT))
    pts = [(frames[0] - 2, y_at(frames[0] - 2))] + [(k, y_at(k)) for k in ks if k > frames[0] - 2]
    fc.keyframe_points.add(len(pts))
    fc.keyframe_points.foreach_set("co", [c for p in pts for c in p])
    for kp in fc.keyframe_points:
        kp.interpolation = "CONSTANT"
    fc.update()
    inst.location.y = pts[0][1]


def _bead_flicker(nc, rig, frames, freeze, seed=696):
    grey = (.62, .62, .62)
    rng = random.Random(seed)
    if freeze is not None:
        nc.set_state(rig, bead=.55, bead_color=grey)
        return
    nc.set_state(rig, frame=frames[0] - 2, bead_color=grey)
    for f in range(frames[0] - 2, frames[1] + 3, 2):
        nc.set_state(rig, frame=f, bead=.25 + .75 * rng.random() ** 1.6)
    act = rig.animation_data.action if rig.animation_data else None
    for layer in (act.layers if act else []):
        for st in layer.strips:
            for slot in act.slots:
                bag = st.channelbag(slot)
                for fc in (bag.fcurves if bag else []):
                    if '"bead"' in fc.data_path:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"


def build_crowd(parent, frames=(96, 191), freeze=None, y_range=(-6., hk.END_Y - 4.)):
    import noise_char as nc
    import noise_passes as npx
    base = hk.OPEN_BLENDER + "/assets/motions/" + MOTIONS
    meta = json.load(open(base + ".json"))["actions"][STEP]
    tx, ty = meta["loop_travel_m"]
    if abs(tx) > .02 or abs(abs(ty) - .52 * S) > .1:
        raise ValueError(f"{STEP}: travel per cycle {tx:.3f}, {ty:.3f} m; the queue needs (0, -{.52 * S:.3f}) (one place a beat)")
    pitch = abs(ty)
    with bpy.data.libraries.load(base + ".blend", link=False) as (src, dst):
        dst.actions = [n for n in (STEP, LOOK) if n in src.actions]
    acts = {a.name.split(".")[0]: a for a in dst.actions}
    step = acts[STEP]
    look = _head_only(acts[LOOK]) if LOOK in acts else None
    src_coll = bpy.data.collections.get("CHAR") or hk.new_collection("CHAR")
    start = (frames[0] // BEAT - 2) * BEAT
    copies = {}
    for name, late in (("FIG_mould", 0), ("FIG_ours", OURS_LATE)):
        rig = nc.add_man(name=name, h=0.0, collection="CHAR", lod="crowd")
        _animate_copy(nc, rig, step, look, start, frames, freeze, late)
        if late:
            _bead_flicker(nc, rig, frames, freeze)
        else:
            nc.set_state(rig, bead=0.)
        coll = bpy.data.collections[name]
        copies[name] = coll
        for ob in coll.all_objects:
            ob.cycles.use_motion_blur = True
        npx.mark_figures(coll)
    hk._exclude(src_coll)
    crowd = hk.new_collection("CROWD", parent)
    extra = math.ceil((frames[1] - frames[0] + 2 * BEAT) / BEAT)
    n = 0
    ours = None
    for bx, off in ((hk.BELT1, 0.), (hk.BELT2, BELT2_OFF)):
        for sx in (-1, 1):
            y = y_range[0] + off
            while y < y_range[1] + extra * pitch:
                y96 = y - pitch * math.floor((frames[0] - start) / BEAT)
                is_ours = ours is None and sx < 0 and bx == hk.BELT1 and y96 >= OURS_Y96
                inst = hk._instance(crowd, copies["FIG_ours" if is_ours else "FIG_mould"], f"fig_{n:05d}", (sx * bx, y, FIG_Z))
                _travel_keys(inst, y, pitch, start + (OURS_LATE if is_ours else 0), frames, freeze)
                if is_ours:
                    ours = inst
                    inst.name = "fig_OURS"
                y += pitch
                n += 1
    return crowd, n, pitch
