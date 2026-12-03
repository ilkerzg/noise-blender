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

SHOT, F0, F1_ = "P1", 576, 767
K_LENS = 2.9
FRONT = Vector((-.6971, 0., -.7170))
HERO_H = {0: .8, 1: .5, 2: .55, 3: .62, 4: .85}
HERO_IDS = {0: ["hand6_flat", "hand6_curl", "hand6_half"], 1: ["halfface_a", "halfface_b", "halfface_c"],
            2: ["bird3w_a", "bird3w_b"], 3: ["house_lean_a", "house_lean_b", "house_lean_c"], 4: ["tree_bad_a", "tree_bad_b"]}
SHAPES = [(1, (.58, -.04, -.48), -.1, (.45, -.12), 1.35), (0, (-1.27, 0., -.53), -.15, (.62, .25), .8),
          (2, (.7, 0., .5), .45, (0, 0), .72), (0, (-2.38, -.2, -1.5), .3, (.6, .15), 1.4),
          (2, (1.62, -.02, -1.4), .4, (0, .06), 1.05), (1, (-1.2, -.04, .35), -.4, (.85, .2), 1.),
          (3, (1.08, -.04, .78), .4, (.08, .3), .6), (3, (-.85, -.06, 1.08), -.5, (-.05, -.36), .55),
          (4, (-.3, -.03, 1.3), .7, (.1, .05), .75), (4, (1.5, -.03, .05), 2.6, (-.12, .15), .7),
          (0, (1.0, -.12, -.95), -.45, (.45, -.15), .8), (1, (-.85, -.05, -1.25), .3, (1.15, -.25), .9)]


def body_basis(a, tw):
    c, s = math.cos(tw), math.sin(tw)
    Fv = Vector((c * FRONT.x - s * FRONT.z, 0, s * FRONT.x + c * FRONT.z))
    up = Vector((0, 1, 0))
    Y = math.cos(a) * up - math.sin(a) * Fv
    Fr = math.cos(a) * Fv + math.sin(a) * up
    Z = -Fr
    return Matrix((Y.cross(Z), Y, Z)).transposed()


def figure_at(f):
    mx = L.mix
    a, tw = math.pi / 2, 0.
    C = Vector((0, .115, 0))
    armRfall, armLfall, legRfall, legLfall = (1.55, .55, .35), (1.3, .8, .55), (.5, .08, .4), (.8, .14, .8)
    armRlie, armLlie, legRlie, legLlie = (.12, .5, .3), (-.05, .62, .45), (.04, .06, .1), (.3, .12, .5)
    spine = [0., 0.]
    if f < 600:
        u = L.clamp((f - 576.) / 24.)
        C.y = .115 + 5.8 * (1 - u) ** 1.12
        a = math.pi / 2 + .75 * (1 - u) ** 2
        tw = .35 * (1 - u)
        armR, armL, legR, legL, head = armRfall, armLfall, legRfall, legLfall, (-.3, .1)
    elif f < 632:
        s = f - 600.
        C.y = .115 - .035 * L.ease_out(s / 3.) - .03 * math.sin(L.clamp(s / 8.) * math.pi)
        k, k2 = L.settle(s / 10.), L.settle(max(s - 2., 0.) / 12.)
        armR, armL = mx(armRfall, armRlie, k2), mx(armLfall, armLlie, k2)
        legR, legL = mx(legRfall, legRlie, k), mx(legLfall, legLlie, k)
        head = mx((-.3, .1), (.05, .38), L.settle(max(s - 3., 0.) / 10.))
    else:
        lift = L.ease((f - 632.) / 10.)
        r = L.ease((f - 640.) / 36.)
        over = math.sin(L.clamp((f - 670.) / 14.) * math.pi)
        a = math.pi / 2 * (1 - r) - .1 * over
        kd = L.ease((f - 652.) / 26.)
        legR = (math.pi / 2 - a + .38 * kd, .06 + .04 * kd, .1 + 2.3 * kd)
        legL = (math.pi / 2 - a + .22 * kd + .1 * (1 - kd) * .3, .12 + .18 * kd, .5 + 1.35 * kd)
        push = math.sin(L.clamp((f - 640.) / 40.) * math.pi)
        armL = mx(armLlie, (-.5, .4, .15), L.ease((f - 636.) / 12.))
        armL[0] += .15 * push
        armR = mx(armRlie, (.62, .02, .85), L.ease((f - 662.) / 18.))
        head = [mx(.05, -.45, lift), mx(.38, .05, lift)]
        head[0] = mx(head[0], -.08, L.ease((f - 662.) / 16.))
        spine = [.22 * r + .1 * over, 0.]
        bow = L.ease((f - 699.) / 12.)
        head = mx(head, (-.62, .22), bow)
        spine[0] += .1 * bow
        hand = L.ease((f - 702.) / 22.)
        armR = mx(armR, (.62, -.22, 1.9), hand)
        tw = .05 * bow
    return F.GPose(C, body_basis(a, tw), spine=spine, head=head, armL=armL, armR=armR, legL=legL, legR=legR)


def camera_at(f):
    s = max(f - 624., 0.)
    x = s * s / 24. if s < 12. else s - 6.
    scale = 1. + .02 * x / 48.
    T = Vector((0, .32, 0))
    back = Vector((0, .515, -.857)).normalized()
    ro = T + back * (6.6 / scale)
    d0 = (T - ro).normalized()
    r0 = Vector((0, 1, 0)).cross(d0).normalized()
    u0 = d0.cross(r0)
    fw = (d0 + u0 * (.16 / K_LENS)).normalized()
    return ro, fw


def stir_at(ft, dist):
    t0 = 720. + 5. * dist
    x = (ft - t0) / 26.
    return 0. if x <= 0 else 1 - math.exp(-3.6 * x) * math.cos(3.2 * x)


def heroes(col, bead_at):
    import noise_assets as na
    lib = {e["id"] for e in na.library().get("assets", [])}
    mat = L.mat_porcelain("hero_porcelain", base=.82, crack_density=1.1, chip=.9, dirt=.8, scale=.5)
    L.add_spill(mat)
    made = []
    for i, (typ, pos, yaw, lean, s) in enumerate(SHAPES):
        ids = [x for x in HERO_IDS[typ] if x in lib]
        if not ids:
            L.log("hero", i, "type", typ, ": no asset in the library yet (the asset library)")
            continue
        src = na.append_asset(ids[i % len(ids)])
        meshes = [o for o in src.all_objects if o.type == 'MESH']
        dg = bpy.context.evaluated_depsgraph_get()
        bm = bmesh.new()
        for o in meshes:
            tmp = o.evaluated_get(dg).to_mesh()
            tmp.transform(o.matrix_world)
            bm.from_mesh(tmp)
            o.evaluated_get(dg).to_mesh_clear()
        zmin = min(v.co.z for v in bm.verts)
        zmax = max(v.co.z for v in bm.verts)
        k = HERO_H[typ] * s / max(zmax - zmin, 1e-3)
        for v in bm.verts:
            v.co = Vector((v.co.x * k, v.co.y * k, (v.co.z - zmin) * k))
        me = bpy.data.meshes.new("hero_%02d" % i)
        bm.to_mesh(me)
        bm.free()
        me.materials.clear()
        me.materials.append(mat)
        ob = L.mesh_object("hero_%02d" % i, me, col)
        for o in list(src.all_objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(src)
        sink = .08 * HERO_H[typ] * s
        base = L.gl(pos) - Vector((0, 0, sink))
        ob.rotation_mode = 'QUATERNION'
        for f in range(F0, F1_ + 1, 2):
            bw = bead_at(f)
            dv = Vector((bw.x - pos[0], bw.z - pos[2]))
            dist = dv.length
            dv = dv / max(dist, 1e-3)
            st = stir_at(f, dist)
            amt = st * (.16 + .08 * L.smoothstep(3., .5, dist))
            lx, ly = lean[0] + amt * dv.y, lean[1] - amt * dv.x
            R = Matrix.Rotation(ly, 3, 'Z') @ Matrix.Rotation(lx, 3, 'X') @ Matrix.Rotation(yaw, 3, 'Y')
            if typ == 2:
                trem = (.05 + .07 * st) * math.sin(f * 1.9 + i * 1.37) + .03 * math.sin(f * 4.3)
                R = R @ Matrix.Rotation(.12 * trem, 3, 'Z')
            Rb = F.P3 @ R @ F.P3
            ob.location = base
            ob.rotation_quaternion = Rb.to_quaternion()
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_quaternion", frame=f)
        for fc in L.fcurves(ob.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
        made.append(ob)
    return made


def dust_puff(col):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    me = bpy.data.meshes.new("dust_puff")
    bm.to_mesh(me)
    bm.free()
    ob = L.mesh_object("dust_puff", me, col)
    m = bpy.data.materials.new("dust_puff")
    m.use_nodes = True
    n = L.NT(m.node_tree)
    tc = n.node('ShaderNodeTexCoord')
    nz = n.node('ShaderNodeTexNoise', inputs={'Scale': 2.6, 'Detail': 6.0, 'Roughness': .6})
    n.link(tc.outputs['Object'], nz.inputs['Vector'])
    grad = n.node('ShaderNodeVectorMath', operation='LENGTH')
    n.link(tc.outputs['Object'], grad.inputs[0])
    env = n.ramp(grad.outputs['Value'], 1.0, .45)
    amp = n.node('ShaderNodeValue', name="amp")
    amp.label = "amp"
    dens = n.math('MULTIPLY', n.math('MULTIPLY', env, n.ramp(nz.outputs['Fac'], .42, .75)), amp.outputs[0])
    vol = n.node('ShaderNodeVolumePrincipled', inputs={'Color': (.75, .75, .75, 1), 'Anisotropy': .3})
    n.link(n.math('MULTIPLY', dens, 4.5), vol.inputs['Density'])
    out = n.node('ShaderNodeOutputMaterial')
    n.link(vol.outputs[0], out.inputs['Volume'])
    L.assign(ob, m)
    for f in range(F0, F1_ + 1, 2):
        age = (f - 600.) / 24.
        A = 0. if (age < 0 or age > 2.2) else math.exp(-age * 1.5) * L.smoothstep(0., .04, age)
        R = .4 + 1.15 * (1 - math.exp(-max(age, 0.) * 2.6))
        ob.location = (0, 0, .08 + .22 * max(age, 0.))
        ob.scale = (R, R, R / 1.7)
        amp.outputs[0].default_value = A
        amp.outputs[0].keyframe_insert("default_value", frame=f)
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("scale", frame=f)
        ob.hide_render = A <= 0
        ob.keyframe_insert("hide_render", frame=f)
    return ob


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, SHOT, name=SHOT)
    sc.cycles.samples = 256
    K.append_collection(L.SETS + "/pit.blend", "PIT")
    sc.world = bpy.data.worlds.new("pit_world")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (1, 1, 1, 1)
    bg.inputs["Strength"].default_value = .012
    chars = L.collection("CHAR")
    rig = K.man("MAN")
    F.perform(rig, SHOT, range(F0, F1_ + 1), figure_at, mode='yaw', fref=767)
    sp = F.speck_empty(rig, sc.collection)
    K.bind_spill(sp)
    K.key_bead(rig, SHOT, level_fn=L.pit_speck_level, flicker=True)
    K.speck_light(rig, sc.collection, L.pit_speck_level, watts=1.5)
    L.key_speck_scene(sc, L.pit_speck_level)
    props = L.collection("PROPS")

    def bead_at(f):
        return figure_at(f - f % 2).bead()
    heroes(props, bead_at)
    dust_puff(props)
    cam = L.make_camera(K_LENS)
    for f in range(F0, F1_ + 1):
        ro, fw = camera_at(f)
        L.key_camera(cam, f, L.gl(ro), L.gl(fw))
    L.linear_keys(cam)
    dof = cam.data.dof
    dof.use_dof = True
    dof.aperture_fstop = 2.8
    dof.focus_object = F.bead_object(rig)
    shapes = [bpy.data.objects[n] for n in ("hero_00", "hero_01", "hero_02") if n in bpy.data.objects]
    sh = sum((o.matrix_world.translation for o in shapes), Vector()) / len(shapes) + Vector((0, 0, .3)) if shapes \
        else Vector((-.05, -.1, .3))
    K.finish(sc, SHOT, rig, anchors={"LAND": K.anchor("LAND", (0, 0, .1)), "SHAPES": K.anchor("SHAPES", sh)})


if __name__ == "__main__":
    main()
