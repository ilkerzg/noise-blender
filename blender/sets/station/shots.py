import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.dirname(os.path.dirname(HERE))
sys.path += [HERE, os.path.join(BL, "lib"), os.path.join(BL, "sets", "hall")]
import station_kit as sk

SHOTS = {
    "R1": (192, 239, 0, 4.0), "R2": (240, 287, 1, 4.0), "R3": (288, 335, 2, 5.6), "R4": (336, 383, 3, 2.8),
    "M1": (384, 395, 4, 4.0), "M2": (396, 455, 7, 2.8), "M3": (456, 467, 4, 4.0), "M4": (468, 479, 5, 2.8),
    "T1": (480, 527, 8, 4.0),
}
FIGS = .64

FIG_EXPO = {"R1": .019, "R2": .016, "R3": .053, "R4": .019, "M1": .018, "M2": .033, "M3": .215, "M4": 1.36, "T1": .1}
EXPO = {"R1": 2.4, "R2": 2.4, "R3": 2.2, "R4": 2.4, "M1": 2.4, "M2": 2.2, "M3": 1.9, "M4": .32, "T1": 1.1}
EXPO_FRAMES = {"M2": (((396, 432), .45), ((432, 456), .85))}
FIG_EXPO_FRAMES = {"M2": (((396, 432), .074 / .033), ((432, 456), .195 / .033))}
WALK_FILL = {"R1": 1e4, "R2": 1.2e4, "R4": 4e3, "M1": 4e3}
BAY_FILL = {"R1": 2.4e4, "R2": 2.4e4, "R3": 2.4e4, "R4": 1.2e4, "M1": 1.2e4, "M2": 0.0, "M3": 0.0, "M4": 0.0,
            "T1": 2.4e4}
SHAFT = {"R3": 70.0, "R4": 70.0, "M1": 70.0, "M2": 220.0, "M3": 220.0, "M4": 220.0}
BAY_HAZE = {"R3": .002, "R4": .0035, "M1": .0035, "M2": .007, "M3": .007, "M4": .007}
BACK_FILL = {"R3": 2e4, "R4": 1e4, "M1": 1e4, "M2": 0.0, "M3": 0.0, "M4": 0.0}


def _knob(table, shot, default):
    v = os.environ.get("STL_" + table)
    return float(v) if v else globals()[table].get(shot, default)


def _area(env, name, size, size_y, energy, loc, aim, spread=2.2):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape, ld.size, ld.size_y, ld.spread, ld.energy = "RECTANGLE", size, size_y, spread, energy
    ob = bpy.data.objects.new(name, ld)
    env.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.visible_volume_scatter = False
    ob.visible_camera = False
    return ob


def light_station(sc, env, shot):
    import hall_kit as hk
    x, y = -sk.BELT1 * sk.S, sk.HERO_Z * sk.S
    _area(env, "BAY_fill", 10.0, 36.0, _knob("BAY_FILL", shot, 2.4e4), (-19.0, y, 11.0), (0.0, y, 2.5))
    w = _knob("WALK_FILL", shot, 0.0)
    if w > 0:
        _area(env, "WALK_fill", 6.0, 30.0, w, (3.5, y, 8.0), (x - 6.0, y, 2.5))
    bf = env.objects.get("back_fill")
    if bf is not None:
        bf.data.energy = _knob("BACK_FILL", shot, bf.data.energy)
    shaft = _knob("SHAFT", shot, 30.0)
    for o in env.objects:
        if o.type == "LIGHT" and o.name.startswith("shaft_"):
            o.data.energy = shaft
    d = _knob("BAY_HAZE", shot, 0.0)
    if d > 0:
        mb = hk.MB([hk.mat_haze("st_bayhaze", d)])
        mb.box((0, y + 20.0, 9.0), (hk.WALLX - .1, 45.0, 9.0))
        mb.build("st_bayhaze", env)


def camera_v2(shot, f):
    BELT1, HERO_Z, BELTY, QP = sk.BELT1, sk.HERO_Z, sk.BELTY, sk.QP
    if 6.5 < shot < 7.5:
        tg = Vector((-BELT1, 2.62, HERO_Z))
        th, D = math.radians(28), 4.35 - .12 * sk.clamp((f - 396) / 36)
        ro = tg + Vector((math.sin(th), 0, -math.cos(th))) * D
        ro.y = 2.05
        return ro, tg, 2.9
    if shot > 7.5:
        tg = Vector((-BELT1, 1.55, HERO_Z + .1))
        return tg + Vector((1.45, 3.25, -1.85)), tg, 2.9
    if shot < .5 or 3.5 < shot < 4.5 or shot > 5.5:
        tg = Vector((-BELT1, 2.85, HERO_Z))
        th = math.radians(34)
        D = 4.6 if 3.5 < shot < 4.5 else 5.0
        if 3.5 < shot < 4.5:
            D -= .3 * sk.clamp((f - 384) / 84)
        ro = tg + Vector((math.sin(th), 0, -math.cos(th))) * D
        ro.y = 2.3
        return ro, tg, 2.9
    if shot < 1.5:
        tg = Vector((-BELT1, 2.8, HERO_Z))
        th, D = math.radians(27), 4.7
        ro = tg + Vector((math.sin(th), 0, -math.cos(th))) * D
        ro.y = 1.95
        return ro, tg, 2.9
    if shot < 2.5:
        return Vector((1.05, 3.85, .6)), Vector((-3.3, 2.35, 22.)), 2.0
    d = shot < 3.5
    K = 4.2
    ch = Vector((-BELT1, BELTY + .04 + 1.22 * FIGS, HERO_Z + (QP if d else 0.)))
    th, D = math.radians(25 if d else 62), 3.6 if d else 2.9
    if d:
        D *= 1 - .025 * sk.clamp((f - 336) / 48)
    ro = ch + Vector((math.sin(th), 0, -math.cos(th))) * D
    ro.y = ch.y + .05
    fw = (ch - ro).normalized()
    rt = Vector((0, 1, 0)).cross(fw).normalized()
    ta = ch + rt * (D * .59 / K) + Vector((0, .12 if d else -.05, 0))
    return ro, ta, K


def build_camera(scene, shot, coll):
    f0, f1, cam_id, fstop = SHOTS[shot]
    cd = bpy.data.cameras.new("CAM")
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.clip_start, cd.clip_end = .05, 600.0
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = 7
    cd.dof.aperture_rotation = math.radians(12)
    cam = bpy.data.objects.new("CAM", cd)
    coll.objects.link(cam)
    scene.camera = cam
    cam.rotation_mode = "QUATERNION"
    fs = list(range(f0 - 2, f1 + 3))
    locs, rots, focus = [], [], []
    for f in fs:
        ro, ta, K = camera_v2(cam_id, f)
        a, b = sk.V(*ro), sk.V(*ta)
        locs.append(a)
        rots.append((b - a).to_track_quat("-Z", "Y"))
        focus.append((b - a).length)
    cd.lens = 18.0 / ((16 / 9) / K)
    for i in range(3):
        sk.key(cam, "location", fs, [v[i] for v in locs], index=i)
    for i in range(4):
        sk.key(cam, "rotation_quaternion", fs, [q[i] for q in rots], index=i)
    sk.key(cd, "dof.focus_distance", fs, focus)
    return cam


def machine_frame(f):
    return f if f < 432 else (432.0 if f < 516 else f - 84.0)


def _link(path, name, scene):
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path}: build it first")
    with bpy.data.libraries.load(path, link=True, relative=True) as (src, dst):
        dst.collections = [name]
    scene.collection.children.link(dst.collections[0])
    return dst.collections[0]


def budget(sc):
    c = sc.cycles
    c.use_adaptive_sampling = True
    c.adaptive_threshold = .045
    c.samples = 80
    c.max_bounces = 5
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transmission_bounces = 4
    c.transparent_max_bounces = 12
    c.volume_bounces = 0
    c.volume_step_rate = 4.0
    c.volume_max_steps = 128
    c.sample_clamp_indirect = 6.0
    c.caustics_reflective = c.caustics_refractive = False
    c.use_light_tree = True
    sc.render.use_persistent_data = True

FIG_OF = {"R1": 1, "R2": 2, "R3": 3, "R4": 4}


def anchors(sc, coll, shot):
    import figline as fl
    x, y = -sk.BELT1 * sk.S, sk.HERO_Z * sk.S

    def emp(name, loc, rz=math.radians(90)):
        e = bpy.data.objects.new(name, None)
        e.location = loc
        e.rotation_euler = (0, 0, rz)
        coll.objects.link(e)
        return e
    lens_z = sk.LIFT * sk.S + sk.LENS1 * 5.2 * sk.S
    return {"STATION": emp("A_STATION", (x, y, fl.ZB)),
            "LENS": emp("A_LENS", (x, y - .3, lens_z), rz=0.0),
            "TRAP": emp("A_TRAP", (x, y, (sk.BELTY - .05) * sk.S)),
            "STAMP": "HERO_die",
            "MAN": "HEROQ_F5_rig", "QFRONT": "HEROQ_F4_rig", "NEXT": "HEROQ_F6_rig",
            "FIG": f"HEROQ_F{FIG_OF.get(shot, 5)}_rig"}


def build(shot, resolution=None, out=None):
    import hall_kit as hk
    import noise_passes as npx
    f0, f1, cam_id, _ = SHOTS[shot]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = shot
    hk.build_world(sc)
    hk.setup_render(sc, shot, resolution=resolution or (1920, 1080))
    budget(sc)
    sc.frame_start, sc.frame_end = f0, f1
    _link(os.path.join(BL, "sets", "hall.blend"), "HALL", sc)
    station = _link(os.path.join(BL, "sets", "station.blend"), "STATION", sc)
    env = bpy.data.collections.new("ENV")
    sc.collection.children.link(env)
    hk.build_atmosphere(env)
    hk.build_lights(env)
    light_station(sc, env, shot)
    if os.path.exists(os.path.join(BL, "edit", f"{shot}.json")):
        import noise_cam as ncam
        cams = ncam.apply_edit(sc, shot, anchors(sc, env, shot))
        sc.camera = cams[min(cams)]
    else:
        build_camera(sc, shot, env)
    mot = bpy.data.collections.new("MOTION")
    sc.collection.children.link(mot)
    hall_motion(hk, mot, (f0 - 2, f1 + 2), f0)
    npx.mark_volumes(sc, [o for o in sc.objects if o.library is None and hk._has_volume(o)])
    def frames(table):
        out = {}
        for (a, b), k in table.get(shot, ()):
            out.update({f: k for f in range(a, b)})
        return out
    npx.set_display(shot, ink_unit_m=sk.S, expo=EXPO[shot], fig_expo=FIG_EXPO.get(shot, .35),
                    expo_frames=frames(EXPO_FRAMES), fig_expo_frames=frames(FIG_EXPO_FRAMES))
    sc.frame_set(f0)
    out = out or os.path.join(BL, "shots", f"{shot}.blend")
    bpy.context.preferences.filepaths.save_version = 0
    tmp = out[:-6] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True, relative_remap=True)
    os.replace(tmp, out)
    print("saved", out)


def hall_motion(hk, coll, frames, f0):
    hk._CLOCK = machine_frame
    try:
        hk.build_chains(coll, frames)
        hk.build_line_shafts(coll, frames)
        hk.build_cranes(coll, frames)
        hk.build_steam(coll, frames, freeze=f0)
        hk.build_foreground(coll, frames)
    finally:
        hk._CLOCK = None
