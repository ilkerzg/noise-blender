import json
import os
from pathlib import Path

import bpy

OPEN = Path(__file__).resolve().parents[2]
BLENDER = OPEN / "blender"
PARAMS = BLENDER / "render" / "finish_params"
SHOTS_DIR = BLENDER / "shots"

SHOTS = {
    "L1": (0, 95), "H1": (96, 191),
    "R1": (192, 239), "R2": (240, 287), "R3": (288, 335), "R4": (336, 383), "M1": (384, 395), "M2": (396, 455),
    "M3": (456, 467), "M4": (468, 479), "T1": (480, 527),
    "F1": (528, 575), "P1": (576, 767), "C1o": (768, 959), "G1": (960, 1007), "O1": (1008, 1151),
    "A1": (1152, 1295), "A2": (1296, 1487), "A3": (1488, 1631), "A4": (1632, 1919),
    "B1": (1920, 2063), "B2": (2064, 2255), "B3": (2256, 2447), "B4": (2448, 2687), "B5": (2688, 2975),
    "C1": (2976, 3167), "C2": (3168, 3407), "C3": (3408, 3647), "C4a": (3648, 3791), "C4b": (3792, 3935),
    "C4c": (3936, 4007),
    "C5a": (4008, 4223), "C5b": (4224, 4319), "C5c": (4320, 4415), "C5e": (4416, 4463), "C5d": (4464, 4607),
    "D1": (4608, 4847), "D2": (4848, 5135), "D3": (5136, 5471),
}

MIST_DEPTH = 1000.0
FIGURE_INDEX = 1
DATA_LAYER = "NOISE_DATA"
DATA_SAMPLES = 16

PASSES = {
    "format": {"media_type": "MULTI_LAYER_IMAGE", "file_format": "OPEN_EXR_MULTILAYER", "color_depth": "16",
               "exr_codec": "DWAA", "resolution": [3840, 2160], "pattern": "f####.exr"},
    "view_layer": {"use_pass_combined": True, "use_pass_mist": True, "use_pass_normal": True, "use_pass_z": True},
    "aovs": [("figure", "VALUE"), ("amber", "COLOR"), ("amber_a", "VALUE"), ("local_arc", "VALUE")],
    "mist": {"start": 0.0, "depth": MIST_DEPTH, "falloff": "LINEAR"},
    "channels": {
        "Combined": "RGB", "Mist": "Z", "Normal": "XYZ", "figure": "X", "amber": "RGB", "amber_a": "X",
        "local_arc": "X"},
}


def shot_range(shot):
    if shot not in SHOTS:
        raise KeyError(f"unknown shot {shot!r} (PLAN.md names; the opening's climb is C1o)")
    return SHOTS[shot]


def ensure_aovs(view_layer):
    have = {a.name: a for a in view_layer.aovs}
    for name, typ in PASSES["aovs"]:
        a = have.get(name) or view_layer.aovs.add()
        a.name, a.type = name, typ


def setup_view_layer(view_layer):
    scene = view_layer.id_data
    data = view_layer.name == DATA_LAYER or DATA_LAYER not in scene.view_layers
    for k, v in PASSES["view_layer"].items():
        setattr(view_layer, k, v if data or k == "use_pass_combined" else False)
    if data:
        ensure_aovs(view_layer)
    else:
        for a in list(view_layer.aovs):
            view_layer.aovs.remove(a)


def _copy_layer_state(src, dst):
    def walk(a, b):
        b.exclude, b.holdout, b.indirect_only = a.exclude, a.holdout, a.indirect_only
        b.hide_viewport = a.hide_viewport
        kids = {c.name: c for c in b.children}
        for c in a.children:
            if c.name in kids:
                walk(c, kids[c.name])
    walk(src.layer_collection, dst.layer_collection)
    for ob in src.objects:
        if ob.name in dst.objects:
            ob.hide_set(ob.hide_get(view_layer=src), view_layer=dst)


VOLUME_COLLECTION = "NOISE_VOLUMES"


def _is_volume_collection(coll):
    return coll.name.startswith(VOLUME_COLLECTION) or bool(coll.get("noise_volume"))


def is_volume_shell(ob):
    mats = [s.material for s in getattr(ob, "material_slots", []) if s.material]
    if ob.type == "VOLUME":
        return True
    if not mats:
        return False
    for m in mats:
        if not (m.use_nodes and m.node_tree):
            return False
        out = next((n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        if out is None or not out.inputs["Volume"].is_linked or out.inputs["Surface"].is_linked:
            return False
    return True


def volume_collection(scene):
    c = bpy.data.collections.get(VOLUME_COLLECTION)
    if c is None or c.library is not None:
        c = bpy.data.collections.new(VOLUME_COLLECTION)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    return c


def mark_volumes(scene, objects):
    vc = volume_collection(scene)
    for ob in objects:
        if ob.library is not None:
            raise ValueError(f"{ob.name} is linked: put its collection under NOISE_VOLUMES (or noise_volume = 1) "
                             "in the library instead")
        if vc not in ob.users_collection:
            vc.objects.link(ob)
        for c in list(ob.users_collection):
            if c is not vc and not _is_volume_collection(c):
                c.objects.unlink(ob)


def setup_data_layer(scene, samples=DATA_SAMPLES, auto_volumes=True):
    beauty = [vl for vl in scene.view_layers if vl.name != DATA_LAYER and vl.use]
    if not beauty:
        raise ValueError("no beauty view layer in use")
    if auto_volumes:
        shells = [o for o in beauty[0].objects if is_volume_shell(o)
                  and not any(_is_volume_collection(c) for c in o.users_collection)]
        local = [o for o in shells if o.library is None]
        if local:
            mark_volumes(scene, local)
        for o in shells:
            if o.library is not None:
                print(f"noise_passes: WARNING linked volume {o.name} is not in a NOISE_VOLUMES collection: "
                      "its shell will corrupt the data passes", flush=True)
    vl = scene.view_layers.get(DATA_LAYER) or scene.view_layers.new(DATA_LAYER)
    _copy_layer_state(beauty[0], vl)

    def exclude(lc):
        for c in lc.children:
            if _is_volume_collection(c.collection):
                c.exclude = True
            else:
                exclude(c)
    exclude(vl.layer_collection)
    vl.use = True
    vl.use_volumes = False
    vl.use_motion_blur = beauty[0].use_motion_blur
    vl.samples = samples
    vl.cycles.use_denoising = False
    vl.material_override = None
    for v in scene.view_layers:
        setup_view_layer(v)
    return vl


def data_pass(scene, on, _saved={}):
    key = scene.name
    if on:
        _saved[key] = {
            "layers": {vl.name: vl.use for vl in scene.view_layers},
            "dof": {c.name: c.dof.use_dof for c in bpy.data.cameras},
        }
        for vl in scene.view_layers:
            vl.use = vl.name == DATA_LAYER
        for c in bpy.data.cameras:
            if c.dof.use_dof:
                if c.library is not None:
                    raise ValueError(f"camera {c.name} is linked: its DOF can't be switched off for the data pass "
                                     "(make the cameras local in the shot file)")
                c.dof.use_dof = False
    else:
        s = _saved.pop(key, None)
        if s is None:
            return
        for vl in scene.view_layers:
            vl.use = s["layers"].get(vl.name, vl.use)
        for c in bpy.data.cameras:
            if c.name in s["dof"]:
                c.dof.use_dof = s["dof"][c.name]


def beauty_pass(scene):
    for vl in scene.view_layers:
        vl.use = vl.name != DATA_LAYER


def camera_record(scene, depsgraph=None):
    cam = scene.camera
    if depsgraph is not None:
        cam = cam.evaluated_get(depsgraph)
    d = cam.data
    dof = d.dof
    focus = dof.focus_distance
    fo = dof.focus_object
    if fo is not None:
        if depsgraph is not None:
            fo = fo.evaluated_get(depsgraph)
        p = fo.matrix_world.translation
        sub = getattr(dof, "focus_subtarget", "")
        if sub and fo.type == "ARMATURE" and sub in fo.pose.bones:
            p = fo.matrix_world @ fo.pose.bones[sub].head
        focus = -(cam.matrix_world.inverted() @ p).z
    r = scene.render
    return {"camera": cam.name, "lens_mm": d.lens, "sensor_w_mm": d.sensor_width, "sensor_h_mm": d.sensor_height,
            "sensor_fit": d.sensor_fit, "use_dof": bool(dof.use_dof), "fstop": dof.aperture_fstop,
            "focus_m": max(float(focus), 1e-3), "res": [r.resolution_x, r.resolution_y],
            "shift": [d.shift_x, d.shift_y], "motion_blur": bool(r.use_motion_blur),
            "shutter": r.motion_blur_shutter}


def camera_records(scene, frames):
    keep = scene.frame_current
    out = {}
    try:
        for f in frames:
            scene.frame_set(int(f))
            out[int(f)] = camera_record(scene, bpy.context.evaluated_depsgraph_get())
    finally:
        scene.frame_set(keep)
    return out


def setup_output(scene, out_dir=None):
    im = scene.render.image_settings
    f = PASSES["format"]
    im.media_type = f["media_type"]
    im.file_format = f["file_format"]
    im.color_depth = f["color_depth"]
    im.exr_codec = f["exr_codec"]
    if out_dir:
        scene.render.filepath = str(Path(out_dir) / "f####")
    scene.render.use_file_extension = True


def setup_mist(scene):
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    m = scene.world.mist_settings
    m.start, m.depth, m.falloff = PASSES["mist"]["start"], PASSES["mist"]["depth"], PASSES["mist"]["falloff"]


def setup(scene, shot, out_dir=None, resolution=None):
    a, b = shot_range(shot)
    r = scene.render
    r.engine = "CYCLES"
    r.fps, r.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end = a, b
    w, h = resolution or PASSES["format"]["resolution"]
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1.0
    r.use_compositing = False
    r.use_sequencer = False
    r.film_transparent = False
    vs = scene.view_settings
    vs.view_transform, vs.look, vs.exposure, vs.gamma = "Standard", "None", 0.0, 1.0
    scene.display_settings.display_device = "sRGB"
    scene.cycles.film_exposure = 1.0
    setup_data_layer(scene)
    setup_mist(scene)
    setup_output(scene, out_dir)


def _aov_node(nt, name):
    key = f"NOISE_AOV_{name}"
    n = nt.nodes.get(key)
    if n is None:
        n = nt.nodes.new("ShaderNodeOutputAOV")
        n.name = n.label = key
    n.aov_name = name
    return n


def write_aov(target, name, value=None, color=None, socket=None):
    types = dict(PASSES["aovs"])
    if name not in types:
        raise KeyError(f"{name!r} is not a contract AOV {list(types)}")
    target.use_nodes = True
    nt = target.node_tree
    n = _aov_node(nt, name)
    inp = n.inputs["Color" if types[name] == "COLOR" else "Value"]
    for l in list(inp.links):
        nt.links.remove(l)
    if socket is not None:
        nt.links.new(socket, inp)
    elif color is not None:
        inp.default_value = (*color[:3], 1.0)
    elif value is not None:
        if types[name] == "COLOR":
            raise ValueError(f"{name} is a colour AOV: pass color=(r, g, b)")
        inp.default_value = float(value)
    return n


def _objects(things):
    if isinstance(things, bpy.types.Collection):
        return list(things.all_objects)
    if isinstance(things, bpy.types.Object):
        return [things]
    return list(things)


def mark_figures(things, value=1.0):
    objs = _objects(things)
    figset = set(objs)
    users = {}
    for ob in bpy.data.objects:
        for s in getattr(ob, "material_slots", []):
            if s.material:
                users.setdefault(s.material.name, set()).add(ob)
    done = {}
    for ob in objs:
        if ob.type not in {"MESH", "CURVE", "CURVES", "SURFACE", "META", "FONT", "POINTCLOUD", "VOLUME"}:
            continue
        ob.pass_index = FIGURE_INDEX
        for s in ob.material_slots:
            m = s.material
            if m is None:
                continue
            if users.get(m.name, set()) - figset:
                if m.name not in done:
                    done[m.name] = m.copy()
                    done[m.name].name = m.name + ".fig"
                s.link = "OBJECT"
                s.material = done[m.name]
                m = done[m.name]
            write_aov(m, "figure", value=value)


def _params(shot):
    p = PARAMS / f"{shot}.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} (the finish generates finish_params/)")
    return json.loads(p.read_text())


def speck_level(shot, frame):
    return _params(shot)["frames"][str(frame)]["speck_level"]


def key_speck_level(prop_owner, shot, data_path="default_value", scale=1.0, offset=0.0, index=-1):
    fr = _params(shot)["frames"]
    a, b = shot_range(shot)
    for f in range(a, b + 1):
        v = offset + scale * fr[str(f)]["speck_level"]
        if index >= 0:
            getattr(prop_owner, data_path)[index] = v
        else:
            setattr(prop_owner, data_path, v)
        prop_owner.keyframe_insert(data_path, index=index, frame=f)
    ad = prop_owner.id_data.animation_data
    if ad and ad.action:
        for fc in _fcurves(ad.action):
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


def set_display(shot, **kw):
    shot_range(shot)
    allowed = {"mode", "k", "expo", "gamma", "s", "fig_gain", "fig_expo", "fig_curve", "fig_white", "halo_k", "ink_texture", "black", "local_contrast", "man_expo", "data_pass", "ink_unit_m", "vp", "expo_frames", "fig_expo_frames", "local_contrast_frames", "pass_mode"}
    for key in ("expo_frames", "fig_expo_frames"):
        if key in kw:
            kw[key] = {str(int(f)): float(v) for f, v in kw[key].items()}
    if "local_contrast_frames" in kw:
        kw["local_contrast_frames"] = {str(int(f)): (None if v is None else [float(x) for x in v])
                                       for f, v in kw["local_contrast_frames"].items()}
    bad = set(kw) - allowed
    if bad:
        raise KeyError(f"unknown display keys {sorted(bad)}; allowed {sorted(allowed)}")
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    p = SHOTS_DIR / f"{shot}.display.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d.update(kw)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1))
    os.replace(tmp, p)
    return d
