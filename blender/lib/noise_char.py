import os
import bpy

OPEN = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ASSET = os.path.join(OPEN, "blender", "assets", "char", "noise-man.blend")
MOTIONS = os.path.join(OPEN, "blender", "assets", "motions")
PROPS = ("h", "heal", "warm", "bead", "bead_color", "seam_glow", "arc_nature", "heart", "heart_tone", "blink", "blinkL",
         "blinkR", "squint", "smile", "jaw", "breath")
HERO_ONLY = ("eyes", "lashes", "teeth", "tongue", "shirt", "pants", "hair", "browhair")


def _dedupe(before):
    for coll in (bpy.data.materials, bpy.data.images, bpy.data.node_groups):
        for idb in list(coll):
            if idb.name in before or idb.library:
                continue
            base, _, num = idb.name.rpartition(".")
            orig = coll.get(base) if num.isdigit() else None
            if orig is not None and orig != idb and orig.name in before:
                idb.user_remap(orig)
                coll.remove(idb)


def add_man(scene=None, name="MAN", h=0.0, collection="CHAR", lod="hero", location=(0.0, 0.0, 0.0), rot_z=0.0,
            asset=None):
    scene = scene or bpy.context.scene
    before = {i.name for c in (bpy.data.materials, bpy.data.images, bpy.data.node_groups) for i in c}
    with bpy.data.libraries.load(asset or ASSET, link=False) as (src, dst):
        dst.collections = ["noise_man"]
    man = dst.collections[0]
    man.name = name
    parent = bpy.data.collections.get(collection)
    if parent is None:
        parent = bpy.data.collections.new(collection)
    if parent.name not in {c.name for c in scene.collection.children_recursive}:
        scene.collection.children.link(parent)
    parent.children.link(man)
    _dedupe(before)
    rig = None
    for o in list(man.objects):
        kind = o.get("noise_kind", o.name)
        if o.type == 'ARMATURE':
            rig = o
            o.name = name + "_rig"
        else:
            o.name = f"{name}_{'bead' if kind == 'beadglass' else kind}"
        if lod == "crowd" and kind in HERO_ONLY:
            bpy.data.objects.remove(o)
            continue
        for md in getattr(o, "modifiers", []):
            if md.type == 'SUBSURF' and lod == "crowd":
                md.render_levels = 0
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    rig.location = location
    rig.rotation_euler = (0.0, 0.0, rot_z)
    rig["noise_lod"] = lod
    set_state(rig, h=h)
    return rig


def meshes(rig):
    return {o.get("noise_kind", o.name): o for o in rig.children_recursive if o.type in ('MESH', 'CURVES')}


def body(rig):
    return meshes(rig)["body"]


def bead(rig):
    return meshes(rig)["beadglass"]


def set_state(rig, frame=None, **kw):
    for k, v in kw.items():
        if v is None:
            continue
        if k not in PROPS:
            raise KeyError(f"{k!r}: not a state of the man {PROPS}")
        rig[k] = list(v) if k == "bead_color" else float(v)
        if frame is not None:
            rig.keyframe_insert(f'["{k}"]', frame=frame)
    rig.update_tag()
    for o in meshes(rig).values():
        o.update_tag()


def set_action(rig, action, start=None, offset=0.0, speed=1.0, blend_in=0.0):
    if isinstance(action, str):
        path, _, aname = action.rpartition(":") if ":" in action else (os.path.join(MOTIONS, action + ".blend"), "", action)
        if not os.path.isabs(path):
            path = os.path.join(MOTIONS, path)
        act = next((a for a in bpy.data.actions if a.name == aname and a.get("noise_src") == path), None)
        if act is None:
            with bpy.data.libraries.load(path, link=False) as (src, dst):
                dst.actions = [aname]
            act = dst.actions[0]
            act["noise_src"] = path
    else:
        act = action
    ad = rig.animation_data_create()
    f0, f1 = act.frame_range
    track = ad.nla_tracks.new()
    track.name = act.name
    strip = track.strips.new(act.name, int(round(start if start is not None else f0)), act)
    if hasattr(strip, "action_slot") and len(getattr(act, "slots", [])):
        strip.action_slot = act.slots[0]
    strip.action_frame_start = f0 + offset
    strip.action_frame_end = f1
    strip.scale = 1.0 / speed
    strip.blend_in = blend_in
    strip.extrapolation = 'HOLD'
    return strip
