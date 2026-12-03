import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [HERE, os.path.join(HERE, "..", "..", "lib"), os.path.join(HERE, "..", "station")]
import hall_kit as hk

SHOTS = {"L1": dict(frames=(0, 95), freeze=96), "H1": dict(frames=(96, 191), freeze=None)}
BAR = 48


def _link_hall(scene):
    path = os.path.join(hk.OPEN_BLENDER, "sets", "hall.blend")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path}: run sets/hall/build_set.py first")
    with bpy.data.libraries.load(path, link=True, relative=True) as (src, dst):
        dst.collections = ["HALL"]
    scene.collection.children.link(dst.collections[0])


def station_clock(sk, f):
    u = f % BAR
    lens = sk.lens_on(u)
    return dict(lens=lens, aperture=lens, shape=None, stamp=sk.stamp_arm(u), flare=sk.flare(u), lamp=1.)


def build_stations(parent, frames, freeze):
    import station_kit as sk
    coll = hk.new_collection("STATIONS", parent)
    handles = {}
    n = 0
    i = 0
    while True:
        placed = False
        for bx, zv, scale in ((hk.BELT1, 9., .66), (hk.BELT2, 7., 1.)):
            z_v2 = zv + 10. * i
            y = z_v2 * hk.S
            if y > hk.END_Y - 6.:
                continue
            placed = True
            lod = 0 if y < 40. else (1 if y < 120. else 2)
            delay = max(z_v2 - 7., 0.) * .008 * 12.
            for sx in (-1, 1):
                h = sk.build_station(coll, (sx * bx, y, 0.), scale=scale, lod=lod, mirror=sx > 0, name=f"ST_{n:03d}")
                sk.animate_station(h, lambda f: station_clock(sk, f), frames=frames, delay=delay, freeze=freeze)
                handles[(round(sx * bx, 2), i)] = h
                n += 1
        if not placed:
            break
        i += 1
    belts = hk.new_collection("BELTS", parent)
    for bx in (hk.BELT1, hk.BELT2):
        for sx in (-1, 1):
            for y0, y1, lod in ((-hk.CELL * 1.5, 40., 0), (40., 120., 1), (120., hk.END_Y, 2)):
                h = sk.build_belt(belts, sx * bx, y0, y1, lod=lod, name=f"BELT_{'L' if sx < 0 else 'R'}{bx:.0f}_{lod}")
                sk.animate_belt(h, lambda f: f / 24. * .5 * hk.S, frames=frames, delay=0., freeze=freeze)
    return handles


def _empty(name, loc, rot_z=0.):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"
    e.location = loc
    e.rotation_euler = (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(e)
    return e


def edit_anchors(sc, cam, handles, crowd):
    import math
    anchors = {"CAM_V2": cam}
    h = handles.get((round(hk.BELT1, 2), 0))
    if h is not None:
        sc.frame_set(132)
        anchors["STAMP"] = _empty("STAMP", h["die"].matrix_world.translation.copy(), -math.pi / 2)
    if crowd is not None:
        sc.frame_set(144)
        lane = sorted((o for o in crowd.objects if abs(o.location.x - hk.BELT1) < .1), key=lambda o: o.location.y)
        head = min(lane, key=lambda o: abs(o.location.y - ROW_Y))
        anchors["ROW"] = _row_marker(head.location.copy())
        _queue_key(sc, head)
        for o in lane:
            if o.location.y < head.location.y - .3:
                for f, v in ((143, False), (144, True), (191, True), (192, False)):
                    o.hide_render = v
                    o.keyframe_insert("hide_render", frame=f)
                ad = o.animation_data.action
                for layer in ad.layers:
                    for st in layer.strips:
                        for bag in st.channelbags:
                            for fc in bag.fcurves:
                                if fc.data_path == "hide_render":
                                    for kp in fc.keyframe_points:
                                        kp.interpolation = "CONSTANT"
    return anchors


QUEUE_KEY_W, QUEUE_KEY_OFF = 4500., (-4.0, -1.0, 3.0)


def _queue_key(sc, head):
    from mathutils import Vector
    sc.frame_set(156)
    y1 = head.location.y
    sc.frame_set(144)
    feet = head.location.copy()
    pitch = feet.y - y1
    ld = bpy.data.lights.new("queue_key", "SPOT")
    ld.energy = QUEUE_KEY_W
    ld.spot_size = math.radians(34)
    ld.spot_blend = .35
    ld.shadow_soft_size = .25
    ob = bpy.data.objects.new("queue_key", ld)
    sc.collection.objects.link(ob)
    off = Vector(QUEUE_KEY_OFF)
    ob.rotation_euler = (Vector((0., 0., 1.35)) - off).to_track_quat("-Z", "Y").to_euler()
    for f in (144, 191):
        ob.location = feet + off + Vector((0., -pitch * (f - 144) / 12., 0.))
        ob.keyframe_insert("location", frame=f)
    for f, v in ((143, True), (144, False), (191, False), (192, True)):
        ob.hide_render = v
        ob.keyframe_insert("hide_render", frame=f)
    _constant_keys(ob)
    return ob


def _constant_keys(ob):
    act = ob.animation_data.action
    for layer in act.layers:
        for st in layer.strips:
            for bag in st.channelbags:
                for fc in bag.fcurves:
                    for kp in fc.keyframe_points:
                        if fc.data_path == "hide_render":
                            kp.interpolation = "CONSTANT"
                        elif fc.data_path == "location":
                            kp.interpolation = "LINEAR"


def _row_marker(feet):
    arm = bpy.data.armatures.new("ROW")
    ob = bpy.data.objects.new("ROW", arm)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = feet
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    b = arm.edit_bones.new("spine03")
    b.head, b.tail = (0, 0, 1.25), (0, 0, 1.45)
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


PRACTICALS = .33


def _dim_practicals(k):
    done = set()
    for ob in bpy.data.objects:
        if ob.type != "LIGHT" or not ob.name.startswith("ST_") or ob.data.name in done:
            continue
        ld = ob.data
        done.add(ld.name)
        ld.energy *= k
        ad = ld.animation_data
        act = ad.action if ad else None
        for layer in (act.layers if act else []):
            for st in layer.strips:
                for bag in st.channelbags:
                    for fc in bag.fcurves:
                        if fc.data_path == "energy":
                            for kp in fc.keyframe_points:
                                kp.co.y *= k
                                kp.handle_left.y *= k
                                kp.handle_right.y *= k


ROW_Y = 10.5


def build_motion_puffed(coll, frames):
    import station_kit as sk
    hk.build_chains(coll, frames)
    hk.build_line_shafts(coll, frames)
    hk.build_cranes(coll, frames)
    cols = hk.build_steam(coll, frames, freeze=frames[0])
    hk.build_foreground(coll, frames)
    pc = hk.new_collection("NOISE_VOLUMES_PUFFS")
    pc["noise_volume"] = 1
    specs = []
    for i, o in enumerate(cols):
        base = (o.location.x, o.location.y, o.location.z - o.scale.z * .8)
        vent = o.name.startswith("vent")
        specs.append((f"PUFF_{o.name}", base, .9 if vent else 1.4, 1.6 if vent else 3.0,
                      lambda f: (f - 96) % 12, .55))
    sk.puffs(pc, specs, frames)


def build(shot, resolution=(1920, 1080), out=None, stations=True, crowd=True):
    import hall_crowd
    cfg = SHOTS[shot]
    f0, f1 = cfg["frames"]
    freeze = cfg["freeze"]
    key_range = (f0, f1) if freeze is None else None
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = shot
    hk.build_world(sc)
    hk.setup_render(sc, shot, resolution=resolution)
    _link_hall(sc)
    env = hk.new_collection("ENV")
    hk.build_atmosphere(env)
    hk.build_lights(env)
    cam = hk.build_camera(sc, shot, f0, f1, env)
    mot = hk.new_collection("MOTION")
    if freeze is None:
        build_motion_puffed(mot, key_range)
    else:
        hk.build_motion(mot, key_range, freeze)
    handles = build_stations(mot, key_range, freeze) if stations else {}
    _dim_practicals(PRACTICALS)
    crowd_coll = None
    if crowd:
        crowd_coll, n, pitch = hall_crowd.build_crowd(sc.collection, key_range or (96, 191), freeze)
        print(f"{shot}: {n} figures at pitch {pitch:.3f} m")
    vc, nv = hk.gather_volumes(sc)
    motes = hk.build_motes(vc)
    if freeze is None:
        hk._animate(motes, "location", 2, lambda f: -.004 * (f - f0), key_range, None)
        hk._animate(motes, "location", 0, lambda f: .0025 * (f - f0), key_range, None)
    print(f"{shot}: {nv} volume objects in {vc.name}")
    import noise_passes as npx
    npx.setup_data_layer(sc)
    import noise_cam as ncam
    anchors = edit_anchors(sc, cam, handles, crowd_coll if shot == "H1" else None) if shot == "H1" else {"CAM_V2": cam}
    cams = ncam.apply_edit(sc, shot, anchors)
    print(f"{shot}: cuts", sorted(cams))
    if shot == "H1":
        tune_h1(sc, npx)
    sc.frame_set(f0)
    out = out or os.path.join(hk.OPEN_BLENDER, "shots", f"{shot}.blend")
    bpy.context.preferences.filepaths.save_version = 0
    tmp = out[:-6] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True, relative_remap=True)
    os.replace(tmp, out)
    print("saved", out)


H1_FIG_EXPO, H1_QUEUE_FIG = .55, .171
H1_HALL_BACK_FILL, H1_QUEUE_BACK_FILL, H1_SHAFT = 2.5e3, 8e3, 90.


def tune_h1(sc, npx):
    npx.set_display("H1", fig_expo=H1_FIG_EXPO, fig_expo_frames={f: H1_QUEUE_FIG for f in range(144, 192)})
    for o in sc.objects:
        if o.type == "LIGHT" and o.name.startswith("shaft_"):
            o.data.energy = H1_SHAFT
    bf = sc.objects.get("back_fill")
    if bf is not None:
        for f, e in ((143, H1_HALL_BACK_FILL), (144, H1_QUEUE_BACK_FILL)):
            bf.data.energy = e
            bf.data.keyframe_insert("energy", frame=f)
        for layer in bf.data.animation_data.action.layers:
            for st in layer.strips:
                for bag in st.channelbags:
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"
