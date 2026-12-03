import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import noise_passes as npx

MUD = ROOT / "assets/cc0/polyhaven/mud_cracked_dry_03"
GRASS = ROOT / "assets/cc0/polyhaven/grass_medium_02/grass_medium_02_2k.blend"
HDRI = HERE / "tex/kloofendal_48d_partly_cloudy_puresky_4k.hdr"
LIB = HERE / "rftest_lib.blend"
SHOT = HERE / "rftest.blend"


def adaptive(ob, level=1):
    md = ob.modifiers.new("subd", "SUBSURF")
    md.levels = level
    if hasattr(md, "use_adaptive_subdivision"):
        md.use_adaptive_subdivision = True
    else:
        bpy.context.scene.cycles.feature_set = "EXPERIMENTAL"
        ob.cycles.use_adaptive_subdivision = True
    return md


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    if hasattr(m, "displacement_method"):
        m.displacement_method = "BOTH"
    else:
        m.cycles.displacement_method = "BOTH"
    return m, m.node_tree.nodes, m.node_tree.links


bpy.ops.wm.read_factory_settings(use_empty=True)
hero = bpy.data.collections.new("HERO")
bpy.context.scene.collection.children.link(hero)

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1.1, location=(0, 0, 0.9))
rock = bpy.context.object
rock.name = "rock"
adaptive(rock)
m, n, l = mat("rock")
bsdf = n["Principled BSDF"]
noise = n.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 3.0
noise.inputs["Detail"].default_value = 12
vor = n.new("ShaderNodeTexVoronoi")
vor.inputs["Scale"].default_value = 6
mix = n.new("ShaderNodeMath")
mix.operation = "MULTIPLY_ADD"
mix.inputs[1].default_value = 0.6
l.new(noise.outputs["Fac"], mix.inputs[0])
l.new(vor.outputs["Distance"], mix.inputs[2])
disp = n.new("ShaderNodeDisplacement")
disp.inputs["Scale"].default_value = 0.35
l.new(mix.outputs[0], disp.inputs["Height"])
l.new(disp.outputs[0], n["Material Output"].inputs["Displacement"])
ramp = n.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.05, 0.045, 0.04, 1)
ramp.color_ramp.elements[1].color = (0.5, 0.45, 0.4, 1)
l.new(noise.outputs["Fac"], ramp.inputs[0])
l.new(ramp.outputs[0], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.8
rock.data.materials.append(m)

bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.55, location=(2.2, 0.6, 0.55))
ball = bpy.context.object
ball.name = "hairball"
hm = bpy.data.materials.new("hair")
hm.use_nodes = True
hn = hm.node_tree.nodes
hn.remove(hn["Principled BSDF"])
hb = hn.new("ShaderNodeBsdfHairPrincipled")
hb.inputs["Roughness"].default_value = 0.25
hm.node_tree.links.new(hb.outputs[0], hn["Material Output"].inputs["Surface"])
skin = bpy.data.materials.new("hairball_skin")
skin.diffuse_color = (0.08, 0.05, 0.03, 1)
ball.data.materials.append(skin)
hb.parametrization = "COLOR"
hb.inputs["Color"].default_value = (0.45, 0.32, 0.2, 1)
hg = bpy.data.node_groups.new("hair_curves", "GeometryNodeTree")
hg.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
hg.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
hn_, hl_ = hg.nodes, hg.links
hi, ho = hn_.new("NodeGroupInput"), hn_.new("NodeGroupOutput")
hd = hn_.new("GeometryNodeDistributePointsOnFaces")
hd.inputs["Density"].default_value = 65000
line = hn_.new("GeometryNodeCurvePrimitiveLine")
line.inputs["End"].default_value = (0, 0, 0.2)
rs = hn_.new("GeometryNodeResampleCurve")
rs.inputs["Count"].default_value = 4
hl_.new(line.outputs[0], rs.inputs["Curve"])
hio = hn_.new("GeometryNodeInstanceOnPoints")
hl_.new(hd.outputs["Points"], hio.inputs["Points"])
hl_.new(rs.outputs[0], hio.inputs["Instance"])
hl_.new(hd.outputs["Rotation"], hio.inputs["Rotation"])
real = hn_.new("GeometryNodeRealizeInstances")
hl_.new(hio.outputs[0], real.inputs[0])
pos = hn_.new("GeometryNodeInputPosition")
hnoise = hn_.new("ShaderNodeTexNoise")
hnoise.inputs["Scale"].default_value = 4
hl_.new(pos.outputs[0], hnoise.inputs["Vector"])
sub = hn_.new("ShaderNodeVectorMath")
sub.operation = "SUBTRACT"
sub.inputs[1].default_value = (0.5, 0.5, 0.5)
hl_.new(hnoise.outputs["Color"], sub.inputs[0])
par = hn_.new("GeometryNodeSplineParameter")
scl = hn_.new("ShaderNodeVectorMath")
scl.operation = "SCALE"
hl_.new(sub.outputs[0], scl.inputs[0])
fac = hn_.new("ShaderNodeMath")
fac.operation = "MULTIPLY"
fac.inputs[1].default_value = 0.12
hl_.new(par.outputs["Factor"], fac.inputs[0])
hl_.new(fac.outputs[0], scl.inputs["Scale"])
setp = hn_.new("GeometryNodeSetPosition")
hl_.new(real.outputs[0], setp.inputs["Geometry"])
hl_.new(scl.outputs[0], setp.inputs["Offset"])
rad = hn_.new("GeometryNodeSetCurveRadius")
rad.inputs["Radius"].default_value = 0.0015
hl_.new(setp.outputs[0], rad.inputs["Curve"])
smat = hn_.new("GeometryNodeSetMaterial")
smat.inputs["Material"].default_value = hm
hl_.new(rad.outputs[0], smat.inputs["Geometry"])
oi = hn_.new("GeometryNodeObjectInfo")
oi.transform_space = "RELATIVE"
oi.inputs["Object"].default_value = ball
hl_.new(oi.outputs["Geometry"], hd.inputs["Mesh"])
hl_.new(smat.outputs[0], ho.inputs[0])
hair = bpy.data.objects.new("hair", bpy.data.hair_curves.new("hair"))
hair.data.materials.append(hm)
bpy.context.scene.collection.objects.link(hair)
hair.modifiers.new("hair", "NODES").node_group = hg
for ob in (rock, ball, hair):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    hero.objects.link(ob)
bpy.ops.wm.save_as_mainfile(filepath=str(LIB), relative_remap=True, compress=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.frame_start, sc.frame_end = 0, 47
sc.render.fps = 24
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.use_motion_blur = True
sc.cycles.dicing_rate = 1.0
sc.cycles.volume_step_rate = 1.0
sc.cycles.max_bounces = 8
bpy.ops.wm.save_as_mainfile(filepath=str(SHOT))

with bpy.data.libraries.load(str(LIB), link=True, relative=True) as (src, dst):
    dst.collections = ["HERO"]
inst = bpy.data.objects.new("HERO", None)
inst.instance_type = "COLLECTION"
inst.instance_collection = dst.collections[0]
sc.collection.objects.link(inst)

bpy.ops.mesh.primitive_plane_add(size=60)
ground = bpy.context.object
ground.name = "ground"
adaptive(ground)
m, n, l = mat("ground")
bsdf = n["Principled BSDF"]
tc = n.new("ShaderNodeTexCoord")
mp = n.new("ShaderNodeMapping")
mp.inputs["Scale"].default_value = (12, 12, 12)
l.new(tc.outputs["UV"], mp.inputs[0])


def tex(path, data=False):
    t = n.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(path))
    if data:
        t.image.colorspace_settings.name = "Non-Color"
    l.new(mp.outputs[0], t.inputs[0])
    return t


l.new(tex(MUD / "mud_cracked_dry_03_diff_4k.jpg").outputs[0], bsdf.inputs["Base Color"])
l.new(tex(MUD / "mud_cracked_dry_03_rough_4k.jpg", True).outputs[0], bsdf.inputs["Roughness"])
nm = n.new("ShaderNodeNormalMap")
l.new(tex(MUD / "mud_cracked_dry_03_nor_gl_4k.jpg", True).outputs[0], nm.inputs["Color"])
l.new(nm.outputs[0], bsdf.inputs["Normal"])
disp = n.new("ShaderNodeDisplacement")
disp.inputs["Scale"].default_value = 0.06
l.new(tex(MUD / "mud_cracked_dry_03_disp_4k.exr", True).outputs[0], disp.inputs["Height"])
l.new(disp.outputs[0], n["Material Output"].inputs["Displacement"])
ground.data.materials.append(m)

with bpy.data.libraries.load(str(GRASS), link=True, relative=True) as (src, dst):
    dst.collections = list(src.collections)[:1]
    if not dst.collections:
        dst.objects = list(src.objects)
if dst.collections:
    gcoll = dst.collections[0]
else:
    gcoll = bpy.data.collections.new("grass_src")
    for ob in dst.objects:
        gcoll.objects.link(ob)
bpy.ops.mesh.primitive_plane_add(size=16, location=(1, 1.5, 0.01))
patch = bpy.context.object
patch.name = "grass_patch"
ng = bpy.data.node_groups.new("scatter_grass", "GeometryNodeTree")
ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
gn, gl = ng.nodes, ng.links
gi, go = gn.new("NodeGroupInput"), gn.new("NodeGroupOutput")
dist = gn.new("GeometryNodeDistributePointsOnFaces")
dist.inputs["Density"].default_value = 60
ci = gn.new("GeometryNodeCollectionInfo")
ci.inputs["Collection"].default_value = gcoll
ci.inputs["Separate Children"].default_value = True
ci.inputs["Reset Children"].default_value = True
iop = gn.new("GeometryNodeInstanceOnPoints")
iop.inputs["Pick Instance"].default_value = True
rnd_r = gn.new("FunctionNodeRandomValue")
rnd_r.data_type = "FLOAT_VECTOR"
rnd_r.inputs["Max"].default_value = (0, 0, 2 * math.pi)
rnd_s = gn.new("FunctionNodeRandomValue")
rnd_s.data_type = "FLOAT"
fmin, fmax = [s for s in rnd_s.inputs if s.type == "VALUE" and s.name in ("Min", "Max")][:2]
fmin.default_value, fmax.default_value = 0.6, 1.4
gl.new(gi.outputs[0], dist.inputs["Mesh"])
gl.new(dist.outputs["Points"], iop.inputs["Points"])
gl.new(ci.outputs[0], iop.inputs["Instance"])
gl.new(rnd_r.outputs[0], iop.inputs["Rotation"])
gl.new(next(o for o in rnd_s.outputs if o.type == "VALUE"), iop.inputs["Scale"])
gl.new(iop.outputs[0], go.inputs[0])
patch.modifiers.new("scatter", "NODES").node_group = ng

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 3))
fog = bpy.context.object
fog.name = "fog"
fog.scale = (30, 30, 6)
fm = bpy.data.materials.new("fog")
fm.use_nodes = True
fn, fl_ = fm.node_tree.nodes, fm.node_tree.links
fn.remove(fn["Principled BSDF"])
pv = fn.new("ShaderNodeVolumePrincipled")
fnoise = fn.new("ShaderNodeTexNoise")
fnoise.inputs["Scale"].default_value = 0.4
fnoise.inputs["Detail"].default_value = 4
fmul = fn.new("ShaderNodeMath")
fmul.operation = "MULTIPLY"
fmul.inputs[1].default_value = 0.06
fl_.new(fnoise.outputs["Fac"], fmul.inputs[0])
fl_.new(fmul.outputs[0], pv.inputs["Density"])
fl_.new(pv.outputs[0], fn["Material Output"].inputs["Volume"])
fog.data.materials.append(fm)
for i in range(7):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-6 + i * 1.6, 7, 7))
    s = bpy.context.object
    s.name = f"slat{i}"
    s.scale = (0.7, 0.2, 6)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(180)))
sun = bpy.context.object
sun.data.energy = 4.0
sun.data.angle = math.radians(0.6)

w = bpy.data.worlds.new("World")
sc.world = w
w.use_nodes = True
env = w.node_tree.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(str(HDRI))
w.node_tree.links.new(env.outputs[0], w.node_tree.nodes["Background"].inputs["Color"])

cam_d = bpy.data.cameras.new("CAM")
cam_d.lens = 40
cam_d.dof.use_dof = True
cam_d.dof.aperture_fstop = 2.8
cam = bpy.data.objects.new("CAM", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
target = bpy.data.objects.new("CAM_target", None)
target.location = (0.6, 0, 0.9)
sc.collection.objects.link(target)
cam_d.dof.focus_object = target
tr = cam.constraints.new("TRACK_TO")
tr.target = target
cam.location = (-7.5, -9.5, 2.3)
cam.keyframe_insert("location", frame=0)
cam.location = (-3.5, -10.5, 1.7)
cam.keyframe_insert("location", frame=47)

for vl in sc.view_layers:
    npx.setup_view_layer(vl)
npx.setup_mist(sc)
npx.setup_output(sc)
sc.render.use_compositing = sc.render.use_sequencer = False
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(SHOT), relative_remap=True, compress=True)
print("built", SHOT)
