import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
BLENDER = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BLENDER / "lib"))
import seaworld as W
import sea_set as S
import noise_passes as npx
import noise_char as nc

STANDIN = BLENDER.parent / "shader" / "char" / "assets" / "noise-man.blend"


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {"quick": "--quick" in a}


def fresh_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "sea"
    return sc


def make_camera(scene, shot, cam_fn, frames, fstop=5.6):
    cd = bpy.data.cameras.new("CAM")
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 24.0
    cd.sensor_width = 24.0 * 16 / 9
    cd.clip_start = 0.05
    cd.clip_end = 30000.0
    cam = bpy.data.objects.new("CAM", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_mode = "QUATERNION"
    for f in frames:
        c = cam_fn(f)
        cam.location = W.bl(c["pos"])
        d = Vector(W.bl(c["dir"]))
        cam.rotation_quaternion = d.to_track_quat("-Z", "Y")
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cd.lens = c["lens"]
        cd.keyframe_insert("lens", frame=f)
    S.set_interp(cam, "LINEAR")
    S.set_interp(cd, "LINEAR")
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = 7
    return cam


def add_man(scene, shot, pos_v2, yaw_v2, h):
    asset = None if Path(nc.ASSET).exists() else str(STANDIN)
    rig = nc.add_man(scene=scene, name="MAN", h=h, collection="CHAR", lod="hero",
                     location=W.bl(pos_v2), rot_z=W.rig_yaw_bl(yaw_v2), asset=asset) if asset is None else \
        _standin(scene, pos_v2, yaw_v2)
    nc.set_action(rig, shot)
    return rig


def _standin(scene, pos_v2, yaw_v2):
    with bpy.data.libraries.load(str(STANDIN), link=False) as (src, dst):
        dst.objects = list(src.objects)
    parent = bpy.data.collections.get("CHAR") or bpy.data.collections.new("CHAR")
    if parent.name not in scene.collection.children:
        scene.collection.children.link(parent)
    man = bpy.data.collections.new("MAN")
    parent.children.link(man)
    rig = None
    for o in dst.objects:
        if o is None:
            continue
        man.objects.link(o)
        if o.type == "ARMATURE" and rig is None:
            rig = o
    rig.name = "MAN_rig"
    rig.location = W.bl(pos_v2)
    rig.rotation_euler = (0, 0, W.rig_yaw_bl(yaw_v2))
    rig.animation_data_clear()
    return rig


def fit_action(scene, rig, shot, at_v2, half=5.0, step=.04, sink=.006, fit=True):
    sys.path.insert(0, str(BLENDER.parent / "shader" / "char" / "blender"))
    import motion_fit
    cx, cy = W.bl(at_v2)[0], W.bl(at_v2)[1]
    xs = np.arange(cx - half, cx + half + 1e-6, step)
    ys = np.arange(cy - half, cy + half + 1e-6, step)
    X, Y = np.meshgrid(xs, ys)
    Z = np.vectorize(lambda x, y: W.sand1(float(x), float(-y)))(X, Y)
    ny, nx = X.shape
    i = np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None, :]
    quads = np.stack([i, i + 1, i + 1 + nx, i + nx], axis=-1).reshape(-1, 4)
    me = S.mesh_from_grid("SEA_GROUND", np.stack([X, Y, Z], -1).reshape(-1, 3), quads)
    g = bpy.data.objects.new("SEA_GROUND", me)
    scene.collection.objects.link(g)
    g.hide_render = True
    ad = rig.animation_data
    for tr in list(ad.nla_tracks):
        ad.nla_tracks.remove(tr)
    act = motion_fit.load_action(str(BLENDER / "assets" / "motions" / f"{shot}.blend"), shot)
    motion_fit.set_action(rig, act)
    if fit:
        act = motion_fit.fit_to_ground(rig, act, [g], sink=sink)
        motion_fit.set_action(rig, act)
    fitted = act
    g.hide_viewport = True
    print("FIT", shot, fitted.name, "on", fitted.get("fitted_to"))
    return fitted


def foot_contacts(scene, rig, frames, ground_fn):
    out = []
    state = {"L": None, "R": None}
    for f in frames:
        scene.frame_set(f)
        for side in ("L", "R"):
            pb = rig.pose.bones.get(f"foot.{side}")
            if pb is None:
                continue
            hd = rig.matrix_world @ pb.head
            tl = rig.matrix_world @ pb.tail
            fwd = Vector((tl.x - hd.x, tl.y - hd.y))
            if fwd.length < 1e-4:
                continue
            fwd.normalize()
            heel = Vector((hd.x, hd.y)) - fwd * 0.05
            c = heel + fwd * 0.12
            planted = hd.z - ground_fn(hd.x, hd.y) < 0.095
            st = state[side]
            if planted:
                if st is None or (c - st).length > 0.05:
                    state[side] = c.copy()
                    out.append((f, c.x, c.y, math.atan2(fwd.y, fwd.x), side))
            else:
                state[side] = None
    return out


def _foot_field(lx, ly, side):
    m = -1.0 if side == "R" else 1.0
    lx = lx * m
    parts = [(0.0, 0.035, 0.031, 0.040), (-0.017, 0.10, 0.020, 0.05), (0.004, 0.165, 0.043, 0.036)]
    toes = [(0.026, 0.222, 0.014, 0.017), (0.006, 0.226, 0.010, 0.012), (-0.010, 0.222, 0.009, 0.011),
            (-0.023, 0.214, 0.008, 0.010), (-0.033, 0.202, 0.008, 0.009)]
    e = None
    for cx, cy, rx, ry in parts + toes:
        d = np.sqrt(((lx - cx) / rx) ** 2 + ((ly - cy) / ry) ** 2)
        e = d if e is None else np.minimum(e, d)
    return e


def make_footprints(name, prints, box, px=0.005):
    X0, Y0, X1, Y1 = box
    w = int(math.ceil((X1 - X0) / px))
    h = int(math.ceil((Y1 - Y0) / px))
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., 3] = 1
    for (f, x, y, yaw, side, kind) in prints:
        i0 = int((x - X0) / px)
        j0 = int((y - Y0) / px)
        rr = int(0.22 / px)
        ia, ib = max(i0 - rr, 0), min(i0 + rr, w)
        ja, jb = max(j0 - rr, 0), min(j0 + rr, h)
        if ia >= ib or ja >= jb:
            continue
        I, J = np.meshgrid(np.arange(ia, ib), np.arange(ja, jb))
        wx = X0 + (I + 0.5) * px - x
        wy = Y0 + (J + 0.5) * px - y
        c, s = math.cos(yaw), math.sin(yaw)
        ly = wx * c + wy * s + 0.12
        lx = wx * s - wy * c
        e = _foot_field(lx, ly, side)
        if kind == "wet":
            depth, soft, rim = 0.007, 0.08, 0.15
        else:
            depth, soft, rim = 0.022, 0.25, 0.35
        u = np.clip((1.0 + soft - e) / (2 * soft), 0, 1)
        dep = -depth * u * u * (3 - 2 * u)
        ring = rim * depth * np.exp(-((e - 1.0 - 1.5 * soft) / (0.2 + soft)) ** 2)
        hgt = dep + ring * (1 - u)
        cur = img[ja:jb, ia:ib, 0]
        new = np.where(np.abs(hgt) > np.abs(cur), hgt, cur + hgt * 0.3)
        img[ja:jb, ia:ib, 0] = new
        g = img[ja:jb, ia:ib, 1]
        g[(e < 1.6) & ((g == 0) | (g > f))] = f
    return S.save_exr(name, img, half=True)


def feet_track(scene, rig, frames):
    out = {"L": {}, "R": {}}
    for f in frames:
        scene.frame_set(f)
        ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for side in out:
            pb = ev.pose.bones[f"foot.{side}"]
            hd = ev.matrix_world @ pb.head
            tl = ev.matrix_world @ pb.tail
            d = Vector((tl.x - hd.x, tl.y - hd.y))
            d = d.normalized() if d.length > 1e-4 else Vector((0, 1))
            lift = hd.z - W.sand1(hd.x, -hd.y)
            contact = 1.0 - float(W.smooth(.10, .16, lift))
            out[side][f] = (hd.x - d.x * .05, hd.y - d.y * .05, tl.x + d.x * .06, tl.y + d.y * .06, contact)
    return out


def anchors(scene, rig, at_v2, frames, bird=None):
    coll = bpy.data.collections.get("ANCHORS") or bpy.data.collections.new("ANCHORS")
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    at = Vector(W.bl(at_v2))
    sun = bpy.data.objects.new("SUN_ANCHOR", None)
    coll.objects.link(sun)
    for f in frames:
        sun.location = at + Vector(W.bl(W.sun_dir(f))) * 2000.0
        sun.keyframe_insert("location", frame=f)
    hz = bpy.data.objects.new("HORIZON_ANCHOR", None)
    coll.objects.link(hz)
    hz.location = (at.x, at.y + 1500.0, 0.0)
    a = {"MAN": rig, "SUN": sun, "HORIZON": hz}
    if bird is not None:
        a["BIRD"] = bird
    return a


def apply_cuts(scene, shot, anch):
    import noise_cam as ncam
    cams = ncam.apply_edit(scene, shot, anch)
    print("CUTS", shot, sorted(cams))
    return cams


def hero_box(prints, f0, pad=0.45):
    new = [(x, y) for (f, x, y, *_r) in prints if f > f0 + 1]
    if not new:
        return None
    xs, ys = [p[0] for p in new], [p[1] for p in new]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def key_dicing_camera(scene, cams, rig):
    import json
    dice = bpy.data.objects["DICE"]
    dice.rotation_mode = "QUATERNION"
    head_b = rig.pose.bones["head"]
    keep = scene.frame_current
    order = sorted(cams.values(), key=lambda c: json.loads(c["noise_cut"])["frames"][0])
    for i, cam in enumerate(order):
        info = json.loads(cam["noise_cut"])
        a, b = info["frames"]
        best = None
        for f in range(a, b + 1, 3):
            scene.frame_set(f)
            m = cam.matrix_world.copy()
            d = (m.translation - rig.matrix_world @ head_b.head).length
            if best is None or d < best[0]:
                best = (d, m)
        loc, rot, _ = best[1].decompose()
        dice.location, dice.rotation_quaternion = loc, rot
        dice.data.lens = min(info.get("lens", cam.data.lens), 50.0)
        for fr in ((scene.frame_start, a) if i == 0 else (a,)):
            dice.keyframe_insert("location", frame=fr)
            dice.keyframe_insert("rotation_quaternion", frame=fr)
            dice.data.keyframe_insert("lens", frame=fr)
    S.set_interp(dice, "CONSTANT")
    S.set_interp(dice.data, "CONSTANT")
    scene.frame_set(keep)
    print("DICE keyed for", [json.loads(c["noise_cut"])["id"] for c in order])


def char_fill(scene, rig, frames, watts=None, off=(), gain=()):
    import noise_cam as ncam
    import os
    watts = watts if watts is not None else float(os.environ.get("SEA_FILL_W", "450"))
    ld = bpy.data.lights.new("CHAR_FILL", "AREA")
    ld.shape, ld.size = "DISK", 1.2
    ld.color = (1.0, .93, .84)
    o = bpy.data.objects.new("CHAR_FILL", ld)
    scene.collection.objects.link(o)
    ll = o.light_linking
    ll.receiver_collection = bpy.data.collections["CHAR"]
    ll.blocker_collection = bpy.data.collections["CHAR"]
    o.rotation_mode = "QUATERNION"
    head_b = rig.pose.bones["head"]
    for f in frames:
        scene.frame_set(f)
        head = rig.matrix_world @ head_b.head
        cam = ncam.frame_of_camera(scene, f) or scene.camera
        d = cam.matrix_world.translation - head
        d.z = 0
        d = d.normalized() if d.length > 1e-3 else Vector((0, -1, 0))
        side = Vector((-d.y, d.x, 0))
        pos = head + (d * .9 + side * .35).normalized() * 2.5 + Vector((0, 0, .45))
        o.location = pos
        o.rotation_quaternion = (head - pos).to_track_quat("-Z", "Y")
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_quaternion", frame=f)
        k = next((x for a, b, x in gain if a <= f <= b), 1.0)
        ld.energy = 0.0 if any(a <= f <= b for a, b in off) else watts * k
        ld.keyframe_insert("energy", frame=f)
    return o


def render_settings(scene, quick=False):
    c = scene.cycles
    c.device = "GPU"
    c.samples = 32 if quick else 128
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.03
    c.use_denoising = True
    c.max_bounces = 6
    c.diffuse_bounces = 2
    c.glossy_bounces = 3
    c.transmission_bounces = 4
    c.transparent_max_bounces = 8
    c.volume_bounces = 0
    c.sample_clamp_indirect = 6.0
    c.blur_glossy = 0.5
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.use_light_tree = True
    c.dicing_rate = 1.5
    c.offscreen_dicing_scale = 8.0
    c.max_subdivisions = 8
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.render.use_persistent_data = True


def finish_and_save(scene, shot):
    path = BLENDER / "shots" / f"{shot}.blend"
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(filepath=str(path), compress=True)
    missing = [i.filepath for i in bpy.data.images if i.source == "FILE" and not Path(bpy.path.abspath(i.filepath)).exists()]
    if missing:
        print("MISSING", missing)
    print("SAVED", path)
    return path
