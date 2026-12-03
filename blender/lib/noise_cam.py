from __future__ import annotations

import json
import math
import sys
from pathlib import Path
import zlib


def _yaw_ref(r):
    yaw = r.get("yaw", "subject")
    if yaw not in ("subject", "object"):
        return yaw
    p = r.get("pivot", "MAN")
    p = p["ref"] if isinstance(p, dict) else p
    if not isinstance(p, str):
        return [0.0, 0.0, 0.0]
    name = p.split(":")[0].split("@")[0]
    return "object:" + name if yaw == "object" else name


BLENDER = Path(__file__).resolve().parents[1]
EDIT_DIR = BLENDER / "edit"
FPS, BEAT, BAR = 24, 12, 48
SENSOR_W = 36.0
COLL = "EDIT_CAMS"
CHANNELS = ("az", "el", "dist", "tx", "ty", "tz", "pan", "tilt", "roll", "sx", "sy", "ax", "ay", "az_aim")


def load_edit(shot):
    p = EDIT_DIR / f"{shot}.json"
    return json.loads(p.read_text())


def preview_frames(shot_or_edit):
    e = load_edit(shot_or_edit) if isinstance(shot_or_edit, str) else shot_or_edit
    out = []
    for c in e["cuts"]:
        a, b = c["frames"]
        f = c.get("preview")
        if f is None:
            f = a + (b - a + 1) // 2
            f = min(b, max(a, f - f % 6)) if b - a > 8 else f
        out.append((c["id"], int(f)))
    return out


def _refs(x, acc):
    if isinstance(x, str):
        acc.add(x.split(":")[0].split("@")[0])
    elif isinstance(x, dict) and "ref" in x:
        _refs(x["ref"], acc)
    elif isinstance(x, list) and x and isinstance(x[0], (str, dict)):
        for y in x:
            _refs(y, acc)


def required_anchors(shot_or_edit):
    e = load_edit(shot_or_edit) if isinstance(shot_or_edit, str) else shot_or_edit
    acc = set()
    for c in e["cuts"]:
        r = c["rig"]
        if "use" in r:
            _refs(r["use"], acc)
        for k in ("pivot", "aim"):
            if k in r:
                _refs(r[k], acc)
        if isinstance(r.get("yaw"), str) and r["yaw"] not in ("subject", "object"):
            y = r["yaw"].removeprefix("object:").removeprefix("dir:")
            for part in y.split(">"):
                _refs(part, acc)
        foc = c.get("focus", {})
        if "target" in foc:
            _refs(foc["target"], acc)
        for k in foc.get("rack", []):
            _refs(k["to"], acc)
    return sorted(acc)


def check(shot_or_edit):
    e = load_edit(shot_or_edit) if isinstance(shot_or_edit, str) else shot_or_edit
    errs = []
    a0, b0 = e["frames"]
    prev = a0 - 1
    for c in e["cuts"]:
        a, b = c["frames"]
        cid = c["id"]
        if a != prev + 1:
            errs.append(f"{cid}: starts {a}, expected {prev + 1} (gap/overlap)")
        if b < a:
            errs.append(f"{cid}: empty")
        if a % BEAT and a != a0 and not c.get("offbeat"):
            errs.append(f"{cid}: cut at {a} is off the beat and has no 'offbeat' reason")
        for k in ("setup", "size", "angle", "lens", "move", "why", "cue", "rig", "focus", "screen"):
            if k not in c:
                errs.append(f"{cid}: missing {k}")
        lens = c.get("lens", 0)
        if not 12 <= lens <= 200:
            errs.append(f"{cid}: lens {lens}")
        prev = b
    if prev != b0:
        errs.append(f"cuts end at {prev}, shot ends at {b0}")
    return errs


def _bpy():
    import bpy
    return bpy


def _coll(scene, name=COLL):
    bpy = _bpy()
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    return c


def _empty(name, coll, parent=None, size=.1):
    bpy = _bpy()
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = size
    o.empty_display_type = "PLAIN_AXES"
    coll.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def fcurves(idblock):
    from bpy_extras import anim_utils
    ad = idblock.animation_data
    if ad is None or ad.action is None:
        return []
    cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(cb.fcurves) if cb else []


def fcurve(idblock, path, index=0):
    for fc in fcurves(idblock):
        if fc.data_path == path and fc.array_index == index:
            return fc
    return None


_EASE = {"sine": "SINE", "quad": "QUAD", "cubic": "CUBIC", "quart": "QUART", "quint": "QUINT", "expo": "EXPO",
         "circ": "CIRC", "back": "BACK", "linear": "LINEAR", "hold": "CONSTANT", "bezier": "BEZIER"}


def _key(obj, path, index, frame, value, ease="bezier"):
    if "." not in path and "[" not in path and hasattr(getattr(obj, path), "__len__"):
        getattr(obj, path)[index] = value
        obj.keyframe_insert(path, index=index, frame=frame)
    else:
        index = 0
        _set_path(obj, path, value)
        obj.keyframe_insert(path, frame=frame)
    fc = fcurve(obj, path, index)
    if fc is None:
        return
    kps = fc.keyframe_points
    for kp in kps:
        kp.interpolation = "BEZIER"
        kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
    eases = _EASES.setdefault((obj.name_full, path, index), {})
    eases[round(frame)] = ease
    pts = sorted(kps, key=lambda k: k.co.x)
    for p0, p1 in zip(pts, pts[1:]):
        e = eases.get(round(p1.co.x), "bezier")
        mode = _EASE.get(e, "BEZIER")
        p0.interpolation = mode
        if mode not in ("BEZIER", "LINEAR", "CONSTANT"):
            p0.easing = "EASE_IN_OUT"
    fc.update()


_EASES = {}


def _set_path(obj, path, value):
    if "." in path:
        head, attr = path.rsplit(".", 1)
        setattr(obj.path_resolve(head), attr, value)
    else:
        setattr(obj, path, value)


class Anchors:

    def __init__(self, scene, anchors):
        self.scene = scene
        self.map = dict(anchors or {})
        self.cache = {}

    def resolve(self, ref):
        bpy = _bpy()
        off = (0.0, 0.0, 0.0)
        if isinstance(ref, dict):
            off = tuple(ref.get("off", off))
            ref = ref["ref"]
        if isinstance(ref, (list, tuple)) and len(ref) == 3 and all(isinstance(v, (int, float)) for v in ref):
            return None, None, 0.0, tuple(float(v) + o for v, o in zip(ref, off))
        ht = 0.0
        if "@" in ref:
            ref, t = ref.split("@")
            ht = float(t)
        name, bone = (ref.split(":", 1) + [None])[:2]
        if name not in self.map:
            raise KeyError(f"noise_cam: anchor '{name}' not provided (have {sorted(self.map)})")
        v = self.map[name]
        if isinstance(v, str):
            n2, b2 = (v.split(":", 1) + [None])[:2]
            v = (bpy.data.objects[n2], b2) if b2 else bpy.data.objects[n2]
        if isinstance(v, tuple) and len(v) == 2 and not isinstance(v[0], (int, float)):
            obj, b0 = v
            bone = bone or b0
        elif isinstance(v, (tuple, list)) or hasattr(v, "to_tuple") and not hasattr(v, "matrix_world"):
            return None, None, 0.0, tuple(float(a) + o for a, o in zip(v, off))
        else:
            obj = v
        if bone and (obj.type != "ARMATURE" or bone not in obj.pose.bones):
            raise KeyError(f"noise_cam: anchor '{name}' has no bone '{bone}'")
        return obj, bone, ht, off

    def _eval_now(self, ref):
        from mathutils import Vector
        obj, bone, ht, off = self.resolve(ref)
        if obj is None:
            return Vector(off)
        dg = _bpy().context.evaluated_depsgraph_get()
        ob = obj.evaluated_get(dg)
        if bone:
            pb = ob.pose.bones[bone]
            p = ob.matrix_world @ (pb.head.lerp(pb.tail, ht))
        else:
            p = ob.matrix_world.translation.copy()
        return p + Vector(off)

    def _yaw_now(self, ref):
        from mathutils import Vector
        if isinstance(ref, str) and ref.startswith("dir:"):
            a, b = ref[4:].split(">")
            d = self._eval_now(b) - self._eval_now(a)
            return math.atan2(d.x, -d.y)
        use_axis = isinstance(ref, str) and ref.startswith("object:")
        obj, bone, ht, off = self.resolve(ref[7:] if use_axis else ref)
        if obj is None:
            return 0.0
        ob = obj.evaluated_get(_bpy().context.evaluated_depsgraph_get())
        if ob.type == "ARMATURE" and not use_axis:
            for l, r in (("upperleg01.L", "upperleg01.R"), ("thigh.L", "thigh.R"), ("clavicle.L", "clavicle.R")):
                if l in ob.pose.bones and r in ob.pose.bones:
                    lat = (ob.matrix_world @ ob.pose.bones[l].head) - (ob.matrix_world @ ob.pose.bones[r].head)
                    front = lat.cross(Vector((0, 0, 1)))
                    if front.length > 1e-6:
                        return math.atan2(front.x, -front.y)
        front = ob.matrix_world.to_3x3() @ Vector((0, -1, 0))
        return math.atan2(front.x, -front.y)

    def at(self, requests):
        sc = self.scene
        keep = sc.frame_current
        todo = {}
        for kind, ref, f in requests:
            k = (kind, json.dumps(ref, sort_keys=True), int(f))
            if k not in self.cache:
                todo.setdefault(int(f), []).append((k, kind, ref))
        for f in sorted(todo):
            sc.frame_set(f)
            for k, kind, ref in todo[f]:
                self.cache[k] = self._eval_now(ref) if kind == "p" else self._yaw_now(ref)
        if todo:
            sc.frame_set(keep)
        return self.cache

    def get(self, kind, ref, f):
        return self.cache[(kind, json.dumps(ref, sort_keys=True), int(f))]


def _follow(obj, anchors, ref, mode, frames, smooth, smooth_z=None, follow_z=None):
    a, b = frames
    if mode in ("static", None):
        obj.location = anchors.get("p", ref, a)
        return
    gain = 1.0 if follow_z is None else float(follow_z)
    if mode == "xyz" and gain != 1.0 and not smooth:
        smooth = 1
    if mode in ("xy", "xyz") and not smooth:
        tobj, bone, ht, off = anchors.resolve(ref)
        p0 = anchors.get("p", ref, a)
        if tobj is None:
            obj.location = p0
            return
        c = obj.constraints.new("COPY_LOCATION")
        c.name = "follow"
        c.target = tobj
        if bone:
            c.subtarget = bone
            c.head_tail = ht
        c.use_z = mode == "xyz"
        c.use_offset = True
        obj.location = (off[0], off[1], p0.z if mode == "xy" else off[2])
        return
    zs = _z_track(anchors, ref, frames, gain, smooth_z or smooth) if mode == "xyz" else None
    z0 = anchors.get("p", ref, a).z
    for axes, fs in _sample_frames(mode, smooth, smooth_z, frames):
        for f in fs:
            p = anchors.get("p", ref, f)
            for i in axes:
                _key(obj, "location", i, f, p[i] if i < 2 else (zs[f] if zs is not None else z0))


Z_TREND_SIGMA = 8.0


def _z_track(anchors, ref, frames, gain, zstep):
    grid = _z_grid(frames, zstep)
    if gain == 1.0:
        return {f: anchors.get("p", ref, f).z for f in grid}
    w = int(3 * Z_TREND_SIGMA)
    ks = [(k, math.exp(-.5 * (k / Z_TREND_SIGMA) ** 2)) for k in range(-w, w + 1)]
    den = sum(g for _, g in ks)
    out = {}
    for f in grid:
        trend = sum(g * anchors.get("p", ref, f + k).z for k, g in ks) / den
        out[f] = trend + gain * (anchors.get("p", ref, f).z - trend)
    return out


def _z_grid(frames, zstep):
    a, b = frames
    step = max(1, int(zstep or 12))
    fs = list(range(a, b + 1, step))
    if fs[-1] != b:
        fs.append(b)
    return [a - step] + fs + [b + step]


def _z_frames(frames, zstep, gain):
    grid = _z_grid(frames, zstep)
    if gain == 1.0:
        return grid
    w = int(3 * Z_TREND_SIGMA)
    return list(range(grid[0] - w, grid[-1] + w + 1))


def _sample_frames(mode, smooth, smooth_z, frames):
    a, b = frames

    def grid(step):
        fs = list(range(a, b + 1, step))
        if fs[-1] != b:
            fs.append(b)
        return [a - step] + fs + [b + step]
    step = int(smooth or 12)
    if mode != "xyz":
        return [((0, 1), grid(step)), ((2,), [a])]
    zstep = max(1, int(smooth_z)) if smooth_z else step
    return [((0, 1), grid(step)), ((2,), grid(zstep))]


def _smooth_frames(mode, smooth, frames, smooth_z=None, follow_z=None):
    a, b = frames
    if mode in ("static", None) or (mode in ("xy", "xyz") and not smooth):
        return [a]
    fs = {f for _, fs in _sample_frames(mode, smooth, smooth_z, frames) for f in fs}
    if mode == "xyz":
        fs |= set(_z_frames(frames, smooth_z or smooth, 1.0 if follow_z is None else float(follow_z)))
    return sorted(fs)


def add_camera(scene, name, lens=50.0, fstop=4.0, clip=(0.03, 30000.0), coll=None, blades=7):
    bpy = _bpy()
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = SENSOR_W
    cd.sensor_height = SENSOR_W * 9 / 16
    cd.lens = lens
    cd.clip_start, cd.clip_end = clip
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = blades
    cd.dof.aperture_rotation = math.radians(12)
    cam = bpy.data.objects.new(name, cd)
    (coll or _coll(scene)).objects.link(cam)
    return cam


def focus_on(cam, target, bone=None, head_tail=0.0, distance=None):
    bpy = _bpy()
    cd = cam.data
    if distance is not None:
        cd.dof.focus_object = None
        cd.dof.focus_distance = distance
        return None
    fe = bpy.data.objects.get(cam.name + ".focus")
    if fe is None:
        fe = bpy.data.objects.new(cam.name + ".focus", None)
        fe.empty_display_size = .05
        for c in cam.users_collection:
            c.objects.link(fe)
    c = fe.constraints.new("COPY_LOCATION")
    c.name = f"focus{len(fe.constraints) - 1}"
    c.target = target
    if bone:
        c.subtarget = bone
        c.head_tail = head_tail
    cd.dof.focus_object = fe
    return fe


def rack_focus(cam, target, bone=None, frame=0, frames=8, head_tail=0.0, ease="sine"):
    fe = _bpy().data.objects[cam.name + ".focus"]
    focus_on(cam, target, bone, head_tail)
    c = fe.constraints[-1]
    _key(fe, f'constraints["{c.name}"].influence', 0, frame, 0.0, "bezier")
    _key(fe, f'constraints["{c.name}"].influence', 0, frame + frames, 1.0, ease)
    return c


def key_move(obj, path, keys, index=None):
    for k in keys:
        f, v = k[0], k[1]
        e = k[2] if len(k) > 2 else "bezier"
        if index is None and hasattr(v, "__len__"):
            for i, vi in enumerate(v):
                _key(obj, path, i, f, vi, e)
        else:
            _key(obj, path, index or 0, f, v, e)


def handheld(obj, amp_deg=0.3, freq=0.5, seed=0, loc=0.0, frames=None):
    for path in ("rotation_euler",) + (("location",) if loc else ()):
        for i in range(3):
            if fcurve(obj, path, i) is None:
                obj.keyframe_insert(path, index=i, frame=(frames[0] if frames else 1))
    chans = [("rotation_euler", i, math.radians(amp_deg) * (0.6 if i == 2 else 1.0)) for i in range(3)]
    if loc:
        chans += [("location", i, loc) for i in range(3)]
    for n, (path, i, amp) in enumerate(chans):
        fc = fcurve(obj, path, i)
        m = fc.modifiers.new("NOISE")
        m.blend_type = "REPLACE"
        m.strength = 2.0 * amp
        m.scale = FPS / max(freq, 1e-3) * (1.0 + 0.23 * (n % 3))
        m.phase = 1.0 + 7.31 * seed + 3.7 * n
        m.offset = 1000.0 * seed + 97.0 * n
        m.depth = 1
        if frames:
            m.use_restricted_range = True
            m.frame_start, m.frame_end = frames[0] - 2, frames[1] + 2
    return obj


def motion_blur(scene, shutter=0.5, position="START"):
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = shutter
    scene.render.motion_blur_position = position


def bind_cuts(scene, cuts, prefix="cut"):
    for m in list(scene.timeline_markers):
        if m.name.startswith(prefix + ":"):
            scene.timeline_markers.remove(m)
    for c in sorted(cuts, key=lambda c: c[0]):
        f, cam = c[0], c[1]
        name = c[2] if len(c) > 2 else cam.name
        m = scene.timeline_markers.new(f"{prefix}:{name}", frame=int(f))
        m.camera = cam
    first = sorted(cuts, key=lambda c: c[0])
    cur = [c for c in first if c[0] <= scene.frame_current]
    scene.camera = (cur[-1] if cur else first[0])[1]


def frame_of_camera(scene, frame):
    best = None
    for m in scene.timeline_markers:
        if m.camera and m.frame <= frame and (best is None or m.frame > best.frame):
            best = m
    return best.camera if best else scene.camera

def lod_markers(scene, cams=None, coll_name="EDIT_LOD"):
    bpy = _bpy()
    if cams is None:
        cams = {json.loads(o["noise_cut"])["id"]: o for o in bpy.data.objects if o.type == "CAMERA" and "noise_cut" in o}
    old = bpy.data.collections.get(coll_name)
    if old is not None:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    coll = _coll(scene, coll_name)
    keep = scene.frame_current
    out = {}
    for cid, cam in cams.items():
        info = json.loads(cam["noise_cut"])
        a, b = info["frames"]
        fs = (a, (a + b) // 2, b)
        pts = []
        for f in fs:
            scene.frame_set(f)
            pts.append(cam.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy())
        root = _empty(f"LOD_{cid}", coll, size=.4)
        root.location = pts[1]
        root["frames"] = [a, b]
        root["lens"] = info.get("lens", cam.data.lens)
        for i, p in enumerate(pts):
            e = _empty(f"LOD_{cid}.{i}", coll, size=.2)
            e.location = p
            e["frame"] = fs[i]
        out[cid] = root
    scene.frame_set(keep)
    return out


def _chan_keys(cut, name, default):
    a = cut["frames"][0]
    r = cut["rig"]
    keys = [k for k in r.get("keys", []) if name in k]
    ks = [] if any(int(k["f"]) < a for k in keys) else [(a, r.get(name, default), "bezier")]
    for k in keys:
        f = int(k["f"])
        if ks and f == a:
            ks[0] = (a, k[name], "bezier")
        else:
            ks.append((f, k[name], k.get("ease", "bezier")))
    return sorted(ks, key=lambda x: x[0])


def _screen_rot(sx, sy, lens):
    sh = SENSOR_W * 9 / 16
    ry = math.atan((sx - .5) * SENSOR_W / lens)
    rx = math.atan((sy - .5) * sh / lens)
    return rx, ry


def build_cut(scene, shot, cut, anchors, coll, defaults):
    bpy = _bpy()
    cid = cut["id"]
    a, b = cut["frames"]
    r = cut["rig"]
    lens = float(cut["lens"])
    foc = dict(defaults.get("focus", {}))
    foc.update(cut.get("focus", {}))
    if "use" in r:
        obj, _, _, _ = anchors.resolve(r["use"])
        if not (r.get("tilt") or r.get("pan")):
            return obj
        cam = bpy.data.objects.new(f"CAM_{cid}", obj.data.copy())
        coll.objects.link(cam)
        cam.parent = obj
        cam.rotation_mode = "XYZ"
        cam.rotation_euler = (math.radians(float(r.get("tilt", 0.0))), math.radians(float(r.get("pan", 0.0))), 0.0)
        return cam
    fstop = float(foc.get("fstop", 4.0))
    pre = f"{cid}"
    yaw = r.get("yaw", "subject")
    pivot_ref = r.get("pivot", "MAN")
    aim_ref = r.get("aim", pivot_ref)
    ref_f = int(r.get("ref", a))
    piv = _empty(pre + ".pivot", coll, size=.3)
    if isinstance(yaw, (int, float)):
        yaw_r = math.radians(yaw)
    else:
        yaw_r = anchors.get("yaw", _yaw_ref(r), ref_f)
        yaw_r += math.radians(float(r.get("yaw_off", 0.0)))
    piv.rotation_euler = (0, 0, yaw_r)
    _follow(piv, anchors, pivot_ref, r.get("follow", "static"), (a, b), _smooth_of(r, "follow"), r.get("smooth_z"),
            r.get("follow_z"))
    if r.get("follow", "static") == "static" and ref_f != a:
        piv.location = anchors.get("p", pivot_ref, ref_f)
    truck = _empty(pre + ".truck", coll, piv)
    orbit = _empty(pre + ".orbit", coll, truck)
    boom = _empty(pre + ".boom", coll, orbit)
    head = _empty(pre + ".head", coll, boom, size=.2)
    for i, ch in enumerate(("tx", "ty", "tz")):
        key_move(truck, "location", [(f, v, e) for f, v, e in _chan_keys(cut, ch, 0.0)], index=i)
    key_move(orbit, "rotation_euler", [(f, math.radians(v), e) for f, v, e in _chan_keys(cut, "az", 0.0)], index=2)
    key_move(boom, "rotation_euler", [(f, -math.radians(v), e) for f, v, e in _chan_keys(cut, "el", 0.0)], index=0)
    key_move(head, "location", [(f, -v, e) for f, v, e in _chan_keys(cut, "dist", 3.0)], index=1)
    aim0 = _empty(pre + ".aim", coll, size=.15)
    aim0.rotation_euler = (0, 0, yaw_r)
    _follow(aim0, anchors, aim_ref, r.get("aim_follow", r.get("follow", "static")), (a, b), _smooth_of(r, "aim_follow"),
            r.get("smooth_z"), r.get("follow_z"))
    if r.get("aim_follow", r.get("follow", "static")) == "static" and ref_f != a:
        aim0.location = anchors.get("p", aim_ref, ref_f)
    aim = _empty(pre + ".aimoff", coll, aim0, size=.1)
    for i, ch in enumerate(("ax", "ay", "az_aim")):
        key_move(aim, "location", [(f, v, e) for f, v, e in _chan_keys(cut, ch, 0.0)], index=i)
    tt = head.constraints.new("TRACK_TO")
    tt.target = aim
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    cam = add_camera(scene, f"CAM_{cid}", lens=lens, fstop=fstop, coll=coll, clip=tuple(defaults.get("clip", (0.03, 30000.0))))
    cam.parent = head
    cam.rotation_mode = "XYZ"
    scr = cut.get("screen", [.5, .5])
    sx_k = _chan_keys(cut, "sx", scr[0])
    sy_k = _chan_keys(cut, "sy", scr[1])
    pan_k, tilt_k, roll_k = _chan_keys(cut, "pan", 0.0), _chan_keys(cut, "tilt", 0.0), _chan_keys(cut, "roll", 0.0)
    fs = sorted({k[0] for ks in (sx_k, sy_k, pan_k, tilt_k, roll_k) for k in ks})

    def val(ks, f):
        prev = ks[0]
        for k in ks:
            if k[0] <= f:
                prev = k
        return prev[1], prev[2]
    for f in fs:
        sx, e1 = val(sx_k, f)
        sy, e2 = val(sy_k, f)
        rx, ry = _screen_rot(sx, sy, lens)
        pan, e3 = val(pan_k, f)
        tilt, e4 = val(tilt_k, f)
        roll, e5 = val(roll_k, f)
        e = next((x for x in (e1, e2, e3, e4, e5) if x != "bezier"), "bezier")
        key_move(cam, "rotation_euler", [(f, (rx + math.radians(tilt), ry + math.radians(pan), math.radians(roll)), e)])
    hh = cut.get("handheld", defaults.get("handheld"))
    if hh:
        handheld(cam, amp_deg=hh.get("amp", .3), freq=hh.get("freq", .5), seed=hh.get("seed", zlib.crc32(cid.encode()) % 97),
                 loc=hh.get("loc", 0.0), frames=(a, b))
    if "distance" in foc:
        focus_on(cam, None, distance=float(foc["distance"]))
    else:
        t = foc.get("target", aim_ref)
        tobj, bone, ht, off = anchors.resolve(t)
        if tobj is None:
            fe = _empty(cam.name + ".focus", coll, size=.05)
            fe.location = off
            cam.data.dof.focus_object = fe
        else:
            focus_on(cam, tobj, bone, ht)
        for rk in foc.get("rack", []):
            tobj, bone, ht, off = anchors.resolve(rk["to"])
            if tobj is None:
                tobj = _empty(f"{cam.name}.rack{rk['f']}", coll, size=.05)
                tobj.location = off
            rack_focus(cam, tobj, bone, frame=int(rk["f"]), frames=int(rk.get("dur", 8)), head_tail=ht,
                       ease=rk.get("ease", "sine"))
    if "fstop_keys" in foc:
        key_move(cam.data, "dof.aperture_fstop", [(k["f"], k["fstop"], k.get("ease", "bezier")) for k in foc["fstop_keys"]])
    cam["noise_cut"] = json.dumps({k: cut[k] for k in ("id", "frames", "setup", "size", "lens") if k in cut})
    return cam


def _anchor_requests(cut):
    a, b = cut["frames"]
    r = cut["rig"]
    if "use" in r:
        return []
    pivot = r.get("pivot", "MAN")
    aim = r.get("aim", pivot)
    ref_f = int(r.get("ref", a))
    req = [("p", pivot, a), ("p", aim, a), ("p", pivot, ref_f), ("p", aim, ref_f)]
    yaw = r.get("yaw", "subject")
    if not isinstance(yaw, (int, float)):
        req.append(("yaw", _yaw_ref(r), ref_f))
    for f in _smooth_frames(r.get("follow", "static"), _smooth_of(r, "follow"), (a, b), r.get("smooth_z"),
                            r.get("follow_z")):
        req.append(("p", pivot, f))
    for f in _smooth_frames(r.get("aim_follow", r.get("follow", "static")), _smooth_of(r, "aim_follow"), (a, b),
                            r.get("smooth_z"), r.get("follow_z")):
        req.append(("p", aim, f))
    return req


def _smooth_of(r, key):
    mode = r.get(key, r.get("follow", "static")) if key == "aim_follow" else r.get("follow", "static")
    if r.get("smooth"):
        return r["smooth"]
    if mode == "xyz" and r.get("follow_z") is not None and float(r["follow_z"]) != 1.0:
        return 1
    return None


def apply_edit(scene, shot, anchors, edit=None, only=None, blur=True):
    bpy = _bpy()
    e = edit or load_edit(shot)
    old = bpy.data.collections.get(COLL)
    if old is not None:
        for o in list(old.objects):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0:
                bpy.data.cameras.remove(data)
    coll = _coll(scene)
    _EASES.clear()
    anc = Anchors(scene, anchors)
    cuts = [c for c in e["cuts"] if not only or c["id"] in only]
    reqs = [rq for c in cuts for rq in _anchor_requests(c)]
    anc.at(reqs)
    defaults = e.get("defaults", {})
    cams = {}
    for c in cuts:
        cams[c["id"]] = build_cut(scene, shot, c, anc, coll, defaults)
    bind_cuts(scene, [(c["frames"][0], cams[c["id"]], c["id"]) for c in cuts])
    if blur:
        motion_blur(scene, e.get("shutter", 0.5))
    return cams


def _main(argv):
    if not argv:
        sys.exit('usage: python3 blender/lib/noise_cam.py frames <shot> | anchors <shot> | check [shot ...]')
    cmd, rest = argv[0], argv[1:]
    if cmd == "frames":
        print(",".join(str(f) for _, f in preview_frames(rest[0])))
    elif cmd == "anchors":
        print(" ".join(required_anchors(rest[0])))
    elif cmd == "check":
        shots = rest or sorted(p.stem for p in EDIT_DIR.glob("*.json"))
        bad = 0
        n = 0
        for s in shots:
            errs = check(s)
            n += len(load_edit(s)["cuts"])
            for x in errs:
                print(f"{s}: {x}")
            bad += len(errs)
        print(f"{len(shots)} shots, {n} cuts, {bad} problems")
        sys.exit(1 if bad else 0)
    else:
        sys.exit('usage: python3 blender/lib/noise_cam.py frames <shot> | anchors <shot> | check [shot ...]')


if __name__ == "__main__":
    _main(sys.argv[1:])
