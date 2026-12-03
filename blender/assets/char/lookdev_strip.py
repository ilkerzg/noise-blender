import bpy, sys, os, math
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
import noise_char as nc

OUT = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
sc = bpy.context.scene
for o in list(sc.objects): bpy.data.objects.remove(o)
sc.render.engine = 'CYCLES'; sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.view_settings.view_transform = 'AgX'
world = bpy.data.worlds.new("dawn"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (.55, .58, .66, 1)
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 4.0; sun.data.color = (1., .8, .62); sun.data.angle = math.radians(1.1)
sun.rotation_euler = Vector((-.55, -.75, .36)).normalized().to_track_quat('Z', 'Y').to_euler()
gm = bpy.data.meshes.new("ground"); gm.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("ground", gm); sc.collection.objects.link(ground)
gmat = bpy.data.materials.new("sand"); gmat.use_nodes = True; ground.data.materials.append(gmat)
gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.42, .37, .31, 1)
cam = bpy.data.objects.new("CAM", bpy.data.cameras.new("CAM")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 50
for i, h in enumerate((0, .15, .3, .5, .75, 1)):
    nc.add_man(sc, name=f"S{i}", h=h, location=((i - 2.5) * 1.15, 0, 0))
for i, yaw in enumerate((0, -math.pi / 2, math.pi)):
    nc.add_man(sc, name=f"T{i}", h=1.0, location=(30 + (i - 1) * 1.5, 0, 0), rot_z=yaw)
for f, (x, d) in enumerate(((0, 8.6), (30, 5.6)), 1):
    cam.location = (x, -d, 1.0); cam.rotation_euler = (Vector((x, 0, .9)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
sc.frame_start, sc.frame_end = 1, 2
bpy.ops.wm.save_as_mainfile(filepath=OUT, relative_remap=True)
print("saved", OUT)
