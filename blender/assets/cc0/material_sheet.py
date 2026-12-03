import math
import sys
from pathlib import Path

import bpy

LIB = Path(__file__).resolve().parents[2] / "lib"
sys.path.insert(0, str(LIB))
import noise_assets as na

args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]
names = args[1:] or [k for k in na.PRESETS if k not in ("painted_rusted_iron", "rough_cast_iron")]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
cols = 6
for i, nm in enumerate(names):
    x, y = (i % cols) * 1.3, -(i // cols) * 1.5
    bpy.ops.mesh.primitive_cube_add(size=.7, location=(x - .22, y, .35))
    cube = bpy.context.object
    bv = cube.modifiers.new("b", "BEVEL")
    bv.width, bv.segments = .03, 3
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.28, location=(x + .32, y - .25, .28), segments=64, ring_count=32)
    sph = bpy.context.object
    bpy.ops.object.shade_smooth()
    m = na.material(nm)
    for o in (cube, sph):
        o.data.materials.append(m)
    t = bpy.data.curves.new(nm, "FONT")
    t.body = nm
    t.size = .11
    to = bpy.data.objects.new(nm + "_label", t)
    to.location = (x - .55, y - .62, .001)
    sc.collection.objects.link(to)
bpy.ops.mesh.primitive_plane_add(size=40, location=(3, -2, 0))
g = bpy.context.object
gm = bpy.data.materials.new("g")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.35, .35, .35, 1)
g.data.materials.append(gm)
w = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Strength"].default_value = .25
sc.world = w
for nm_, loc, e, s in (("key", (-2, -8, 8), 2500, 4), ("rim", (8, 6, 6), 1500, 3)):
    ld = bpy.data.lights.new(nm_, "AREA")
    ld.energy, ld.size = e, s
    lo = bpy.data.objects.new(nm_, ld)
    lo.location = loc
    sc.collection.objects.link(lo)
    c = lo.constraints.new("TRACK_TO")
    tgt = bpy.data.objects.new("t" + nm_, None)
    tgt.location = (3.2, -1.5, 0)
    sc.collection.objects.link(tgt)
    c.target, c.track_axis, c.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
cd = bpy.data.cameras.new("c")
cd.type = "ORTHO"
rows = math.ceil(len(names) / cols)
cd.ortho_scale = cols * 1.3 + .4
cam = bpy.data.objects.new("c", cd)
ty = -1.5 * (rows - 1) / 2 - .1
cam.location = (3.25, ty - 20 * math.cos(math.radians(40)), .35 + 20 * math.sin(math.radians(40)))
cam.rotation_euler = (math.radians(50), 0, 0)
sc.collection.objects.link(cam)
sc.camera = cam
sc.render.engine = "CYCLES"
sc.cycles.samples = 64
sc.render.resolution_x, sc.render.resolution_y = 1800, int(1800 * (rows * 1.5 * .72 + .5) / (cols * 1.3 + .4))
sc.render.image_settings.file_format = "JPEG"
sc.view_settings.view_transform = "AgX"
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
