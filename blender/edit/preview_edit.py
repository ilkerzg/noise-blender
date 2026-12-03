import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import noise_cam as ncam

argv = sys.argv[sys.argv.index("--") + 1:]
shot = argv[0]
extra = json.loads(argv[argv.index("--anchors") + 1]) if "--anchors" in argv else {}
src = HERE.parent / "shots" / f"{shot}.blend"
bpy.ops.wm.open_mainfile(filepath=str(src))
sc = bpy.context.scene
e = ncam.load_edit(shot)
need = ncam.required_anchors(e)
anc = {}
man = bpy.data.objects.get("MAN_rig")
if man is not None:
    anc["MAN"] = man


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    sc.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


sc.frame_set(e["frames"][0])
if "SUN" in need and "SUN" not in extra:
    lamp = bpy.data.objects.get("SUN")
    anc["SUN"] = empty("ANCHOR_SUN", (0, 0, 2000.0), lamp)
if "HORIZON" in need and "HORIZON" not in extra and man is not None:
    a = ncam.Anchors(sc, {"MAN": man})
    a.at([("yaw", "MAN", e["frames"][0]), ("p", "MAN:root", e["frames"][0])])
    yaw = a.get("yaw", "MAN", e["frames"][0])
    p = a.get("p", "MAN:root", e["frames"][0])
    front = Vector((math.sin(yaw), -math.cos(yaw), 0))
    anc["HORIZON"] = empty("ANCHOR_HORIZON", (p.x + front.x * 1500, p.y + front.y * 1500, 0.0))
for k, v in extra.items():
    anc[k] = v
missing = [n for n in need if n not in anc]
if missing:
    print("MISSING anchors:", missing)
only = [c["id"] for c in e["cuts"] if set(ncam.required_anchors({"cuts": [c]})) <= set(anc)]
cams = ncam.apply_edit(sc, shot, anc, edit=e, only=only)
print("CAMS", len(cams))
out = HERE / "preview" / f"{shot}.blend"
out.parent.mkdir(exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(out), relative_remap=True, compress=False, copy=True)
print("SAVED", out)

if "MAN" in anc:
    from bpy_extras.object_utils import world_to_camera_view
    A = ncam.Anchors(sc, anc)
    for cid, f in ncam.preview_frames(e):
        if cid not in cams:
            print(f"CUT {cid}: skipped (missing anchors)")
            continue
        sc.frame_set(f)
        cam = sc.camera
        ce = cam.evaluated_get(bpy.context.evaluated_depsgraph_get())
        eye = A._eval_now("MAN:head@0.4")
        feet = A._eval_now("MAN:foot.L")
        v = world_to_camera_view(sc, ce, eye)
        print(f"CUT {cid} f{f} {cam.name}: cam z {ce.matrix_world.translation.z:.2f} (feet z {feet.z:.2f}), "
              f"eyes at ({v.x:.2f}, {1 - v.y:.2f}) {v.z:.1f} m, focus {cam.data.dof.focus_object.name if cam.data.dof.focus_object else cam.data.dof.focus_distance}")
