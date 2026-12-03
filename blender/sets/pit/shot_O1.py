import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector, Matrix

import pitlib as L
import figure as F
import shotkit as K

SHOT, F0, F1_ = "O1", 1008, 1151
K_O, HZ, CAMH = 3.3, .40432, .875
FIG_AT = Vector((-5.55, 0., 26.))
PLAIN = L.BL + "/sets/plain/plain.blend"
FACING = Vector((-.96, .27))
LINE_A, LINE_B = 1056, 1151
HOT_X, HOT_W = 300., 260.


def end_camera(f):
    A, B, MACH_PX, FIG_PX = 1008., 1151., 8., 21.
    u = L.clamp((f - A) / (B - A))
    d = -.5 * math.cos(math.pi * u)
    fig_rows = K_O * 540 * CAMH / 26
    b = (FIG_PX - MACH_PX) / fig_rows
    return -b * CAMH * d, -(MACH_PX * d) / 540


def fig_pose(f):
    body = -.64
    br = math.sin((f - 1008.) * math.pi / 48.)
    a = f - 1104.
    antic = math.sin(math.pi * (a + 4.) / 4.) if -4. <= a < 0. else 0.
    u = L.clamp(a / 14.)
    eio = L.ease
    turn = 0. if a < 0 else (eio(u) * 1.08 if u < 1 else 1.08 - .08 * eio((a - 14.) / 8.))
    uc = L.clamp((a - 2.) / 14.)
    chest = 0. if a < 2 else (eio(uc) * 1.06 if uc < 1 else 1.06 - .06 * eio((a - 16.) / 8.))
    ry = body - .16 * chest
    c, s = math.cos(ry), math.sin(ry)
    B = Matrix(((c, 0, -s), (0, 1, 0), (s, 0, c)))
    head = (L.mix(-.52, .04, turn) - .06 * antic, L.mix(.05, -.92, turn) + .04 * antic)
    spine = (.05 - .045 * chest + .012 * br - .02 * antic, -.05 * chest)
    return F.GPose(FIG_AT + Vector((0, F.PELVIS_Y, 0)), B, spine=spine, head=head, bob=.004 * br,
                   armL=(.05 + .02 * chest, .06, .16), armR=(.03, .07, .13), legL=(.02, .03, .02),
                   legR=(-.04, .05, .03))


def strength(f):
    if f < LINE_A:
        return 0.
    u = min((f - LINE_A) / (LINE_B - LINE_A), 1.)
    return .06 + .94 * u * u * (3 - 2 * u)


def horizon_line(col, eyes, az_c, horizon_el, R=5200., thick_px=1.15):
    n = 1440
    vs = [(R * math.sin(2 * math.pi * i / n), R * math.cos(2 * math.pi * i / n), z) for z in (-300., 0.)
          for i in range(n)]
    fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    me = bpy.data.meshes.new("horizon_line")
    me.from_pydata(vs, [], fs)
    ob = L.mesh_object("horizon_line", me, col)
    m = bpy.data.materials.new("O1_line")
    m.use_nodes = True
    nt = L.NT(m.node_tree)
    geo = nt.node('ShaderNodeNewGeometry')
    sep = nt.node('ShaderNodeSeparateXYZ')
    nt.link(geo.outputs['Position'], sep.inputs[0])
    az = nt.math('ARCTAN2', sep.outputs[0], sep.outputs[1])
    k = nt.node('ShaderNodeAttribute', attribute_type='VIEW_LAYER', attribute_name="line_k").outputs['Fac']
    hot_az = az_c + math.atan(((HOT_X - 960.) / 540.) / K_O)
    hot_w = math.atan((HOT_W / 540.) / K_O)
    da = nt.math('SUBTRACT', nt.math('FLOORED_MODULO', nt.math('ADD', nt.math('SUBTRACT', az, hot_az), math.pi),
                                     2 * math.pi), math.pi)
    x = nt.math('DIVIDE', da, hot_w)
    hot = nt.math('MULTIPLY', nt.math('MULTIPLY', k, k), nt.math('EXPONENT', nt.math('MULTIPLY', nt.math('MULTIPLY', x, x), -1.)))
    on = nt.math('GREATER_THAN', k, 0.)
    core = nt.math('MULTIPLY', nt.math('ADD', .10, nt.math('MULTIPLY', k, .86)), on)
    cc = nt.node('ShaderNodeCombineColor')
    nt.link(core, cc.inputs[2])
    em = nt.node('ShaderNodeEmission', inputs={'Color': (1.3 / 1.03, .95 / 1.03, .6 / 1.03, 1)})
    nt.link(nt.math('MULTIPLY', on, nt.math('ADD', nt.math('MULTIPLY', k, 1.5), nt.math('MULTIPLY', hot, 1.5))),
            em.inputs['Strength'])
    tr = nt.node('ShaderNodeBsdfTransparent')
    mx = nt.node('ShaderNodeMixShader')
    nt.link(on, mx.inputs[0])
    nt.link(tr.outputs[0], mx.inputs[1])
    nt.link(em.outputs[0], mx.inputs[2])
    out = nt.node('ShaderNodeOutputMaterial')
    nt.link(mx.outputs[0], out.inputs['Surface'])
    import noise_passes as npx
    npx.write_aov(m, "amber", socket=cc.outputs[0])
    npx.write_aov(m, "amber_a", socket=hot)
    L.assign(ob, m)
    for a in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(ob, a, False)
    sc = bpy.context.scene
    for f in range(F0, F1_ + 1):
        p = eyes[f]
        el = horizon_el(p, az_c, R)
        ob.location = (p.x, p.y, p.z + R * math.tan(el + thick_px / (K_O * 540.)))
        ob.keyframe_insert("location", frame=f)
        sc["line_k"] = strength(f)
        sc.keyframe_insert('["line_k"]', frame=f)
    L.linear_keys(ob)
    return ob


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, SHOT, name=SHOT)
    sc.cycles.samples = 256
    sys.path.insert(0, L.BL + "/sets/plain")
    import importlib.util
    spec = importlib.util.spec_from_file_location("plain_shotkit", L.BL + "/sets/plain/shotkit.py")
    SK = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(SK)
    import plainlib as PL
    with bpy.data.libraries.load(PLAIN, link=True) as (src, dst):
        dst.collections = [c for c in src.collections if c in SK.SET_COLLS + ("PLAIN_DUST",) and c != "PLAIN_CLOUDS"]
    for cl in dst.collections:
        sc.collection.children.link(cl)
    fr = list(range(F0, F1_ + 1))
    SK.key_props(sc, "A1", fr)
    SK.build_world(sc, "A1", fr)
    SK.add_key_sun(sc, "A1", fr)
    gz = lambda x, y: float(PL.terrain_at(x, y))
    th = math.atan2(FACING.y, FACING.x) - math.atan2(.597, -.8)
    c = Vector((math.cos(th), math.sin(th), 0.))
    r = Vector((c.y, -c.x, 0.))
    up = Vector((0, 0, 1))
    Mcam = Matrix((r, c, up)).transposed()
    def to_world(g):
        return Mcam @ Vector((g[0] - FIG_AT.x, g[2] - FIG_AT.z, g[1]))
    rig = K.man("MAN")
    T = Matrix.Translation((0, 0, gz(0., 0.))) @ Mcam.to_4x4() @ Matrix.Translation(-L.gl(FIG_AT))
    rig.rotation_mode = 'XYZ'
    F.perform(rig, SHOT, range(F0, F1_ + 1), lambda ft: F.transform_gpose(fig_pose(ft), T), mode='yaw', fref=1008)
    sp = F.speck_empty(rig, sc.collection)
    K.key_bead(rig, SHOT, level_fn=L.end_breath, flicker=False)
    K.speck_light(rig, sc.collection, L.end_breath, watts=1.0)
    with bpy.data.libraries.load(L.SETS + "/machine_ext.blend", link=True) as (src, dst):
        dst.collections = [c for c in ("MACHINE_EXT", "MACHINE_SMOKE") if c in src.collections]
    cam0 = to_world((0, CAMH, 0))
    bear = math.radians(-17.)
    dirm = Vector((math.cos(th + bear), math.sin(th + bear), 0))
    mp = Vector((cam0.x, cam0.y, 0)) + dirm * 1450.
    smoke_col = None
    for mc in dst.collections:
        inst = bpy.data.objects.new("MACHINE" if mc.name == "MACHINE_EXT" else "MACHINE_SMOKE_I", None)
        inst.instance_type = 'COLLECTION'
        inst.instance_collection = mc
        if mc.name == "MACHINE_SMOKE":
            smoke_col = L.collection("O1_SMOKE")
            smoke_col["noise_volume"] = 1
            smoke_col.objects.link(inst)
        else:
            sc.collection.objects.link(inst)
        inst.location = (mp.x, mp.y, gz(mp.x, mp.y) - 2.)
        inst.rotation_euler = (0, 0, math.atan2(-dirm.x, dirm.y))
    cam = L.make_camera(K_O, clip=(.05, 20000.))
    eyes = {}
    for f in range(F0, F1_ + 1):
        truck, pan = end_camera(f)
        eye = to_world((truck, 0., 0.))
        eye.z = gz(eye.x, eye.y) + CAMH
        eyes[f] = eye
        L.key_camera(cam, f, eye, c, shift=(pan * 540. / 1920., HZ * 540. / 1920.))
    L.linear_keys(cam)
    L.linear_keys(cam.data)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 26.6
    cam.data.dof.aperture_fstop = 5.6
    horizon_line(L.collection("FX"), eyes, math.atan2(c.x, c.y), PL.horizon_el)
    hot = math.atan2(c.x, c.y) + math.atan(((HOT_X - 960.) / 540.) / K_O)
    dl = Vector((math.sin(hot), math.cos(hot), 0.))
    lp = eyes[F0] + dl * 5200.
    lp.z = eyes[F0].z + 5200. * math.tan(PL.horizon_el(eyes[F0], hot, 5200.))
    line = K.anchor("LINE", lp, front=-dl)
    kd = bpy.data.lights.new("O1_dawn_key", 'SUN')
    kd.energy, kd.angle = 2.5, math.radians(4)
    kd.color = (1., .97, .93)
    ko = bpy.data.objects.new("O1_dawn_key", kd)
    sc.collection.objects.link(ko)
    src_dir = (dl + Vector((0, 0, math.tan(math.radians(10))))).normalized()
    ko.rotation_euler = (-src_dir).to_track_quat('-Z', 'Y').to_euler()
    ko.light_linking.receiver_collection = bpy.data.collections["CHAR"]
    K.finish(sc, SHOT, rig, anchors={"CAM_V2": cam, "LINE": line}, display={"fig_expo": 1.15})


if __name__ == "__main__":
    main()
