import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector, Matrix, Euler

import pitlib as L
import figure as F
import shotkit as K
import walls as W
import grate as GR
import build_pit as BP

SHOT, F0, F1_ = "G1", 960, 1007
GRIP = (.05, -.08)


def disp_at(L_):
    Kf = [0., 8., 10., 12., 14., 16., 18., 20., 22., 24., 26., 28., 30., 32., 36., 40., 42., 44., 45., 46., 47.]
    V = [0., .002, .006, -.030, -.020, -.011, -.0095, -.010, -.004, -.050, -.037, -.024, -.020, -.022, -.020, -.012,
         -.010, -.032, -.058, -.095, -.15]
    if L_ <= Kf[0]:
        return V[0]
    for i in range(len(Kf) - 1):
        if L_ <= Kf[i + 1]:
            u = (L_ - Kf[i]) / (Kf[i + 1] - Kf[i])
            hit = V[i + 1] < V[i] - .015
            u = 1 - (1 - u) ** 2 if hit else u * u * (3 - 2 * u)
            return V[i] + (V[i + 1] - V[i]) * u
    return V[-1]


def tear_at(L_):
    deg = 0. if L_ < 44 else (1. if L_ < 45 else (3. if L_ < 46 else (6.5 if L_ < 47 else 11.)))
    return math.radians(deg * L.smoothstep(43.5, 44.5, L_))


def twist_at(L_):
    return math.radians(0. if L_ < 45 else (.8 if L_ < 46 else (2. if L_ < 47 else 3.6)))


def local_t(f):
    return f - 960.


def bow_of(gx, gz, bow_d):
    sx = max(0., 1 - (gx / GR.RIM_I[0]) ** 2)
    sz = max(0., 1 - (gz / GR.RIM_I[1]) ** 2)
    return bow_d * sx * sz


def build_wall(col):
    iron = L.mat_iron("machine_outer", base=.07, rust=.75, streak=1.6, paint=.35, tex="ph:rusty_metal_02",
                      tex_scale=.7)
    S = W.plane_surface((-3., 0., -2.38), (1, 0, 0), (0, 0, 1))
    objs = W.riveted_surface("gwall", col, S, (0., 6.), (0., 5.6), plate=(1.0, .75), stagger=True, proud=.004,
                             rivet_pitch=.055, rivet_inset=.028, ribs=[2.38 + 1.37], mat=iron, seed=41,
                             holes=[(3. - .49, 3. + .49, 2.38 - .38, 2.38 + .38)], du=.2, dv=.25)
    bm = bmesh.new()
    ox, oz, ix, iz = .49, .38, GR.OPEN[0], GR.OPEN[1]
    for y in (0., -.012):
        pass
    outer = [(-ox, -oz), (ox, -oz), (ox, oz), (-ox, oz)]
    inner = [(-ix, -iz), (ix, -iz), (ix, iz), (-ix, iz)]
    vs = [[bm.verts.new((x, y, z)) for x, z in pts] for y in (-.012, .006) for pts in (outer, inner)]
    o0, i0, o1, i1 = vs
    for k in range(4):
        k2 = (k + 1) % 4
        bm.faces.new((o0[k], o0[k2], i0[k2], i0[k]))
        bm.faces.new((o1[k2], o1[k], i1[k], i1[k2]))
        bm.faces.new((o0[k2], o0[k], o1[k], o1[k2]))
        bm.faces.new((i0[k], i0[k2], i1[k2], i1[k]))
    me = bpy.data.meshes.new("gflange")
    bm.to_mesh(me)
    bm.free()
    fl = L.mesh_object("gflange", me, col)
    L.bevel_mod(fl, .002, 2)
    L.assign(fl, iron)
    pts, rots = [], []
    for k in range(int(2 * ox / .045)):
        x = -ox + .03 + k * .045
        if x > ox - .03:
            break
        for z in (oz - .03, -oz + .03):
            pts.append((x, -.012, z))
    for k in range(int(2 * oz / .045)):
        z = -oz + .03 + k * .045
        if z > oz - .03:
            break
        for x in (ox - .03, -ox + .03):
            pts.append((x, -.012, z))
    eul = [Vector((0, -1, 0)).to_track_quat('Z', 'Y').to_euler('XYZ')[:]] * len(pts)
    src = bpy.data.objects.get("rivet_src")
    L.point_cloud_object("gflange_rivets", col, pts, eul, [1.15] * len(pts), group=L.gn_instancer("inst_rivet", src))
    inside = L.mat_iron("flue_dark", base=.03, rust=.5, streak=1.0)
    L.add_spill(inside)
    bm = bmesh.new()
    for c, h in (((0, .76, 0), (.7, .01, 2.)), ((-.63, .4, 0), (.01, .36, 2.)), ((.63, .4, 0), (.01, .36, 2.))):
        r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r['verts']:
            v.co = Vector((v.co.x * 2 * h[0], v.co.y * 2 * h[1], v.co.z * 2 * h[2])) + Vector(c)
    me = bpy.data.meshes.new("gflue")
    bm.to_mesh(me)
    bm.free()
    L.assign(L.mesh_object("gflue", me, col), inside)
    return objs


def flakes(col, rnd):
    me = bpy.data.meshes.new("flake")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=.004)
    for v in bm.verts:
        v.co.z += rnd.uniform(-.0008, .0008)
    bm.to_mesh(me)
    bm.free()
    m = L.mat_iron("flake_rust", base=.09, rust=1.5)
    out = []
    for push, n in ((972, 7), (984, 10), (1004, 12)):
        for i in range(n):
            ob = L.mesh_object("flake_%d_%d" % (push, i), me, col)
            L.assign(ob, m)
            x0 = rnd.uniform(-.36, .36)
            p0 = Vector((x0, -.035, GR.RIM_O[1] - .005))
            v0 = Vector((rnd.uniform(-.15, .15), rnd.uniform(-.5, -.1), rnd.uniform(0, .4)))
            spin = Vector((rnd.uniform(-20, 20), rnd.uniform(-20, 20), rnd.uniform(-20, 20)))
            s = rnd.uniform(.6, 1.8)
            ob.scale = (s, s * rnd.uniform(.5, 1), s)
            for f in range(F0, F1_ + 1):
                t = max(f - push, 0) / 24.
                ob.location = p0 + v0 * t + Vector((0, 0, -4.9 * t * t)) + Vector((.02 * math.sin(f * .9 + i), 0, 0)) * t * 4
                ob.rotation_euler = spin * t
                ob.hide_render = f < push
                ob.keyframe_insert("location", frame=f)
                ob.keyframe_insert("rotation_euler", frame=f)
                ob.keyframe_insert("hide_render", frame=f)
            out.append(ob)
    return out


def glow(col, rig):
    me = bpy.data.meshes.new("speck_glow")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=.15)
    bm.to_mesh(me)
    bm.free()
    ob = L.mesh_object("speck_glow", me, col)
    sc = bpy.context.scene
    cam_p = sc.camera.matrix_world.translation.copy()
    bead = F.bead_object(rig)
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f)
        b = bead.matrix_world.translation
        d = cam_p - b
        u = (.02 - b.y) / d.y if abs(d.y) > 1e-6 else 0.
        p = b + d * u
        p.x = max(-.3, min(.3, p.x))
        p.z = max(-.2, min(.2, p.z))
        ob.location = p
        ob.keyframe_insert("location", frame=f)
    t = ob.constraints.new('TRACK_TO')
    t.target = sc.camera
    t.track_axis, t.up_axis = 'TRACK_Z', 'UP_Y'
    m = bpy.data.materials.new("speck_glow")
    m.use_nodes = True
    n = L.NT(m.node_tree)
    tc = n.node('ShaderNodeTexCoord')
    ln = n.node('ShaderNodeVectorMath', operation='LENGTH')
    n.link(tc.outputs['Object'], ln.inputs[0])
    g = n.ramp(ln.outputs['Value'], .15, 0.)
    g = n.math('POWER', g, 2.2)
    tr = n.node('ShaderNodeBsdfTransparent')
    out = n.node('ShaderNodeOutputMaterial')
    n.link(tr.outputs[0], out.inputs['Surface'])
    import noise_passes as npx
    npx.write_aov(m, "amber_a", socket=g)
    L.assign(ob, m)
    ob.visible_shadow = ob.visible_diffuse = ob.visible_glossy = False
    ob.visible_transmission = ob.visible_volume_scatter = False
    return ob


def hand_targets(rig, col, panel_point):
    side = 'R'
    wrist_b = F.ARM[side][4]
    e = bpy.data.objects.new("IK_hand", None)
    col.objects.link(e)
    rot_e = bpy.data.objects.new("ROT_hand", None)
    col.objects.link(rot_e)
    c = rig.pose.bones[F.ARM[side][3]].constraints.new('IK')
    c.target, c.chain_count, c.use_tail = e, 4, True
    cr = rig.pose.bones[wrist_b].constraints.new('COPY_ROTATION')
    cr.target = rot_e
    rest = rig.data.bones[wrist_b].matrix_local.to_3x3()
    by = rest @ Vector((0, 1, 0))
    pn = Vector((-1, 0, 0)) if wrist_b.endswith(".L") else Vector((1, 0, 0))
    pn = (pn - by * pn.dot(by)).normalized()
    tgt_y = Vector((0, -1, -.25)).normalized()
    tgt_n = Vector((0, -.15, -1)).normalized()
    tgt_n = (tgt_n - tgt_y * tgt_n.dot(tgt_y)).normalized()
    A = Matrix((by, pn, by.cross(pn))).transposed()
    B = Matrix((tgt_y, tgt_n, tgt_y.cross(tgt_n))).transposed()
    fingers = {0: "finger2", 1: "finger3", 2: "finger4", 3: "finger5", 4: "finger1"}
    suffix = wrist_b[-2:]
    for f in range(F0, F1_ + 1):
        Lt = local_t(f)
        o = panel_point(f, (GRIP[0], GRIP[1] + GR.HB_R))
        reach = [L.ease_out(L.clamp((Lt - 2. - i) / 5.)) for i in range(4)] + [L.ease_out(L.clamp((Lt - 5.) / 4.))]
        curl = [L.ease(L.clamp((Lt - 5. - i) / 4.)) + .06 * L.smoothstep(34., 42., Lt) - .06 * L.smoothstep(43.5, 45.5, Lt)
                for i in range(4)] + [L.ease(L.clamp((Lt - 7.) / 4.))]
        r = sum(reach[:4]) / 4.
        e.location = o + Vector((-.01, .02 + .085 * (1 - r) + .1, .03))
        rot_e.rotation_euler = (B @ A.inverted() @ rest).to_euler()
        e.keyframe_insert("location", frame=f)
        rot_e.keyframe_insert("rotation_euler", frame=f)
        for i, fn in fingers.items():
            for j in (1, 2, 3):
                bn = "%s-%d%s" % (fn, j, suffix)
                if bn not in rig.pose.bones:
                    continue
                pb = rig.pose.bones[bn]
                pb.rotation_mode = 'XYZ'
                ang = curl[i] * (.55 if j == 1 else (1.1 if j == 2 else .9)) if i < 4 else curl[i] * .5
                pb.rotation_euler = (ang, 0, 0)
                pb.keyframe_insert("rotation_euler", frame=f)
    return e


def main():
    import random
    rnd = random.Random(9)
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, SHOT, name=SHOT)
    sc.cycles.samples = 256
    col = L.collection("GRATE_SET")
    protos = L.collection("PROTOS")
    protos.hide_render = True
    src = bpy.data.objects.new("rivet_src", L.rivet_mesh())
    protos.objects.link(src)
    sp_tmp = bpy.data.objects.new(L.SPECK, None)
    sc.collection.objects.link(sp_tmp)
    L.assign(src, L.mat_iron("machine_outer", base=.07, rust=.75, streak=1.6, paint=.35, tex="ph:rusty_metal_02",
                             tex_scale=.7))
    build_wall(col)
    car = bpy.data.objects.new("G_CARRIAGE", None)
    piv = bpy.data.objects.new("G_PIVOT", None)
    col.objects.link(car)
    col.objects.link(piv)
    piv.parent = car
    piv.location = (-GR.RIM_O[0], -.03, -GR.RIM_O[1])
    root, parts = GR.build_panel(col, "GRATE")
    root.parent = piv
    root.location = (GR.RIM_O[0], .03, GR.RIM_O[1])
    bow_objs = [parts["vbars"], parts["hbars"], parts["welds"]]
    for f in range(F0, F1_ + 1):
        Lt = local_t(f)
        d = disp_at(Lt)
        bow_d = .7 * disp_at(min(Lt, 43.))
        rim_d = d - bow_d
        car.location = (0, -(-rim_d), 0) if False else (0, rim_d, 0)
        piv.rotation_euler = (tear_at(Lt), 0, -twist_at(Lt))
        car.keyframe_insert("location", frame=f)
        piv.keyframe_insert("rotation_euler", frame=f)
        for ob in bow_objs:
            kb = ob.data.shape_keys.key_blocks["bow"]
            kb.slider_min = -2.
            kb.value = -bow_d / .1
            kb.keyframe_insert("value", frame=f)
    fly = {6: (24., (.5, .35, -1.6), True), 0: (45., (-.7, .6, -2.2), False), 3: (46., (.15, .9, -2.6), False)}
    for i, b in enumerate(parts["bolts"]):
        if i not in fly:
            continue
        t0, v, twos = fly[i]
        home = b.matrix_world.copy()
        for f in range(F0, F1_ + 1):
            Lf = f - 960.
            Lb = (Lf - Lf % 2) if twos else Lf
            s = max(Lb - t0, 0.) / 24.
            if s <= 0:
                b.location = Vector(GR.bolt_pos(i)[:1] + (-.03,) + GR.bolt_pos(i)[1:])
                b.rotation_euler = (math.pi / 2, 0, .7 * i)
            else:
                off = Vector((v[0], v[2], v[1])) * s + Vector((0, 0, -4.9 * s * s))
                b.location = Vector((GR.bolt_pos(i)[0], -.03, GR.bolt_pos(i)[1])) + off
                spin = (Lb - t0) * 1.3
                b.rotation_euler = (math.pi / 2 + spin * .6, spin, .7 * i)
            b.keyframe_insert("location", frame=f)
            b.keyframe_insert("rotation_euler", frame=f)
    flakes(col, rnd)
    sc.world = bpy.data.worlds.new("day")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.8, .8, .8, 1)
    bg.inputs["Strength"].default_value = 1.4
    sun = bpy.data.lights.new("day_sun", 'SUN')
    sun.energy, sun.angle = 4.5, math.radians(8)
    so = bpy.data.objects.new("day_sun", sun)
    so.rotation_euler = Euler((math.radians(35), 0, math.radians(-30)))
    col.objects.link(so)
    rig = K.man("MAN")
    with open(L.OPEN + "/glsl/build/climb-keys.json") as fh:
        ck = json.load(fh)
    dr = [x for x in ck['drawings'] if x['f'] == 958][0]
    import shot_C1o as C
    gc = Vector((BP.XR, BP.BAY_Y + .75, BP.YG))
    T = Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Translation(-gc)
    F.pose_rig(rig, C.gpose(dr))
    M0 = T @ rig.matrix_world
    rig.matrix_world = M0
    sc.camera = None

    def panel_point(f, gxz):
        Lt = local_t(f)
        d = disp_at(Lt)
        bow_d = .7 * disp_at(min(Lt, 43.))
        p = Vector((gxz[0], GR.HB_Z + bow_of(gxz[0], gxz[1], bow_d), gxz[1]))
        p.y = p.y if False else GR.HB_Z - bow_of(gxz[0], gxz[1], -bow_d)
        pv = Vector((-GR.RIM_O[0], -.03, -GR.RIM_O[1]))
        R = Euler((tear_at(Lt), 0, -twist_at(Lt))).to_matrix()
        return pv + R @ (p - pv) + Vector((0, d - bow_d, 0))
    ctrl = L.collection("RIG_CTRL")
    hand_targets(rig, ctrl, panel_point)
    o0 = panel_point(F0, (GRIP[0], GRIP[1]))
    for f in range(F0, F1_ + 1):
        o = panel_point(f, (GRIP[0], GRIP[1]))
        rig.matrix_world = Matrix.Translation(o - o0) @ M0
        rig.keyframe_insert("location", frame=f)
        rig.keyframe_insert("rotation_euler", frame=f)
    spk = F.speck_empty(rig, sc.collection)
    K.bind_spill(spk)
    K.key_bead(rig, SHOT, level_fn=L.end_breath, flicker=False)
    K.speck_light(rig, sc.collection, L.end_breath, watts=1.5)
    L.key_speck_scene(sc, L.end_breath)
    cam = L.make_camera(2.33)
    ro, ta = Vector((.16, -.33, -.37)), Vector((.075, -.055, 0.))
    L.key_camera(cam, F0, L.gl(ro), L.gl(ta - ro))
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (ta - ro).length
    cam.data.dof.aperture_fstop = 4.0
    glow(L.collection("FX"), rig)
    K.finish(sc, SHOT, rig, anchors={"GRATE": K.anchor("GRATE", (0, 0, 0))})


if __name__ == "__main__":
    main()
