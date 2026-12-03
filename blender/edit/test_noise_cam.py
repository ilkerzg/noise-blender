import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import noise_cam as ncam

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 100, 195
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080

arm = bpy.data.armatures.new("rig")
man = bpy.data.objects.new("MAN_rig", arm)
sc.collection.objects.link(man)
bpy.context.view_layer.objects.active = man
bpy.ops.object.mode_set(mode="EDIT")
for name, h, t in (("root", (0, 0, .95), (0, 0, 1.1)), ("upperleg01.L", (.1, 0, .9), (.1, 0, .5)),
                   ("upperleg01.R", (-.1, 0, .9), (-.1, 0, .5)), ("head", (0, 0, 1.6), (0, 0, 1.82)),
                   ("wrist.R", (-.35, -.05, 1.0), (-.38, -.08, .95))):
    b = arm.edit_bones.new(name)
    b.head, b.tail = h, t
bpy.ops.object.mode_set(mode="OBJECT")
for f, y, rz in ((100, 0, 0), (150, -2.9, 0), (170, -3.6, math.pi / 2), (195, -3.6, math.pi / 2)):
    man.location = (0, y, 0)
    man.rotation_euler = (0, 0, rz)
    man.keyframe_insert("location", frame=f)
    man.keyframe_insert("rotation_euler", frame=f)
prop = bpy.data.objects.new("PROP", None)
sc.collection.objects.link(prop)
prop.location = (1.5, -1.0, .2)

edit = {
    "shot": "TEST", "frames": [100, 195], "defaults": {"focus": {"fstop": 2.8}},
    "cuts": [
        {"id": "T-01", "frames": [100, 135], "setup": "WIDE", "size": "WS", "angle": "eye, 3/4 front", "lens": 24,
         "screen": [.5, .5], "move": "locked", "why": "", "cue": "",
         "rig": {"pivot": "MAN:root", "aim": "MAN:root", "az": 30, "el": 5, "dist": 8},
         "focus": {"target": "MAN:head", "fstop": 5.6}},
        {"id": "T-02", "frames": [136, 171], "setup": "TRACK", "size": "MS", "angle": "side", "lens": 50,
         "screen": [.62, .38], "move": "tracking, orbit 90 -> 60", "why": "", "cue": "", "offbeat": "test",
         "rig": {"pivot": "MAN:root", "aim": "MAN:head@0.5", "follow": "xy", "smooth": 6, "az": 90, "el": 0,
                 "dist": 3, "yaw": 0, "keys": [{"f": 171, "az": 60, "ease": "sine"}]},
         "focus": {"target": "MAN:head", "rack": [{"f": 160, "to": "PROP", "dur": 6}]},
         "handheld": {"amp": .4, "freq": .6, "seed": 3}},
        {"id": "T-03", "frames": [172, 195], "setup": "INSERT", "size": "ECU", "angle": "high", "lens": 100,
         "screen": [.4, .55], "move": "push 1.2 -> .9", "why": "", "cue": "",
         "rig": {"pivot": "MAN:wrist.R", "follow": "xyz", "az": -60, "el": 25, "dist": 1.2,
                 "keys": [{"f": 195, "dist": .9}]},
         "focus": {"target": "MAN:wrist.R", "fstop": 2}},
    ]}

cams = ncam.apply_edit(sc, "TEST", {"MAN": man, "PROP": prop}, edit=edit)
ok = True


def expect(cond, msg):
    global ok
    print(("ok   " if cond else "FAIL ") + msg)
    ok &= bool(cond)


expect(len(cams) == 3, "three cameras")
mk = sorted((m.frame, m.camera.name) for m in sc.timeline_markers if m.name.startswith("cut:"))
expect(mk == [(100, "CAM_T-01"), (136, "CAM_T-02"), (172, "CAM_T-03")], f"markers {mk}")
expect(cams["T-01"].data.sensor_width == 36 and cams["T-01"].data.lens == 24, "36 mm sensor, 24 mm lens")
expect(sc.render.use_motion_blur and abs(sc.render.motion_blur_shutter - .5) < 1e-6, "motion blur, shutter .5")
dg = bpy.context.evaluated_depsgraph_get


def proj(cam, f, ref):
    sc.frame_set(f)
    anc = ncam.Anchors(sc, {"MAN": man, "PROP": prop})
    p = anc._eval_now(ref)
    v = world_to_camera_view(sc, cam.evaluated_get(dg()), p)
    return v.x, 1 - v.y, v.z


for f in (100, 120, 135):
    x, y, z = proj(cams["T-01"], f, "MAN:root")
    print(f"     T-01 f{f}: root on screen ({x:.3f}, {y:.3f}), {z:.2f} m")
x, y, z = proj(cams["T-01"], 100, "MAN:root")
expect(abs(x - .5) < .01 and abs(y - .5) < .01, "T-01 locked: root centred at its first frame")
x2, _, _ = proj(cams["T-01"], 135, "MAN:root")
expect(x2 != x, "T-01 locked: the man moves in the frame (camera static)")
sc.frame_set(100)
expect(sc.camera.name == "CAM_T-01", "scene camera follows the markers (100)")
sc.frame_set(140)
expect(sc.camera.name == "CAM_T-02", "scene camera follows the markers (140)")
xs = []
for f in (138, 150, 160):
    x, y, z = proj(cams["T-02"], f, "MAN:head@0.5")
    xs.append((x, y))
    print(f"     T-02 f{f}: eyes on screen ({x:.3f}, {y:.3f}) at {z:.2f} m")
expect(all(abs(x - .62) < .06 and abs(y - .38) < .06 for x, y in xs), "T-02 tracking keeps the eyes near (.62, .38)")
c2 = cams["T-02"]
fcs = ncam.fcurves(c2)
nmods = sum(len(fc.modifiers) for fc in fcs)
expect(nmods == 3, f"T-02 handheld: {nmods} noise modifiers on the camera's rotation")
r1 = c2.matrix_world.to_euler()
sc.frame_set(151)
r2 = c2.matrix_world.to_euler()
print(f"     T-02 handheld wobble 150->151: {math.degrees(r2.x - r1.x):.3f} deg")


def focus_dist(cam, f):
    sc.frame_set(f)
    ce = cam.evaluated_get(dg())
    fe = cam.data.dof.focus_object.evaluated_get(dg())
    return (fe.matrix_world.translation - ce.matrix_world.translation).length


d_head = focus_dist(c2, 155)
d_prop = focus_dist(c2, 168)
sc.frame_set(168)
p_prop = (prop.matrix_world.translation - c2.evaluated_get(dg()).matrix_world.translation).length
print(f"     T-02 focus: {d_head:.2f} m at 155 (head), {d_prop:.2f} m at 168 (prop at {p_prop:.2f} m)")
expect(abs(d_prop - p_prop) < 1e-3 and abs(d_head - d_prop) > .3, "T-02 rack focus head -> prop")
o = bpy.data.objects["T-02.orbit"]
sc.frame_set(136)
a0 = math.degrees(o.rotation_euler.z)
sc.frame_set(171)
a1 = math.degrees(o.rotation_euler.z)
expect(abs(a0 - 90) < .01 and abs(a1 - 60) < .01, f"T-02 orbit eased 90 -> 60 ({a0:.1f} -> {a1:.1f})")
fc = ncam.fcurve(o, "rotation_euler", 2)
expect(fc.keyframe_points[0].interpolation == "SINE", "T-02 orbit ease = sine in-out")
for f in (172, 195):
    x, y, z = proj(cams["T-03"], f, "MAN:wrist.R")
    print(f"     T-03 f{f}: wrist on screen ({x:.3f}, {y:.3f}) at {z:.2f} m")
expect(abs(z - .9) < .02 and abs(x - .4) < .01 and abs(y - .55) < .01, "T-03 insert: push in to .9 m, wrist at (.4, .55)")
e2 = {"shot": "TEST2", "frames": [100, 195], "cuts": [
    {"id": "T2-01", "frames": [100, 195], "setup": "", "size": "", "angle": "", "lens": 50, "screen": [.5, .5],
     "move": "", "why": "", "cue": "", "rig": {"pivot": "MAN:head", "az": 90, "el": 20, "dist": 3, "ref": 170},
     "focus": {"target": "MAN:head"}}]}
c2 = ncam.apply_edit(sc, "TEST2", {"MAN": man}, edit=e2)["T2-01"]
x, y, z = proj(c2, 170, "MAN:head")
expect(abs(x - .5) < .01 and abs(y - .5) < .01, f"static rig with ref 170 centres the head at 170 ({x:.3f}, {y:.3f})")
cams = ncam.apply_edit(sc, "TEST", {"MAN": man, "PROP": prop}, edit=edit)
lods = ncam.lod_markers(sc, {"T-01": cams["T-01"], "T-03": cams["T-03"]})
l = bpy.data.objects["LOD_T-03.2"]
sc.frame_set(195)
d = (l.matrix_world.translation - cams["T-03"].matrix_world.translation).length
expect(len(lods) == 2 and d < 1e-4 and not (l.animation_data and l.animation_data.action), f"LOD markers static at the cut's camera ({d:.5f} m)")
print("frames:", ncam.preview_frames(edit))
print("anchors:", ncam.required_anchors(edit))
print("check:", ncam.check(edit) or "clean")
ncam.apply_edit(sc, "TEST", {"MAN": man, "PROP": prop}, edit=edit)
expect(len([o for o in bpy.data.objects if o.type == "CAMERA" and o.name.startswith("CAM_T-")]) == 3, "rebuild replaces the cameras")
print("ALL OK" if ok else "SOME FAILED")
