import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1, VSHOT = "C3", 3408, 3647, 3
SUN_V2 = (-.72, .2, -.66)


def ring(x, z):
    dc = np.hypot(x - nl.CC[0], z - nl.CC[1])
    w = nl.sstep(36., 44., dc) * (1. - nl.sstep(80., 100., dc)) * (.45 + .55 * nl.noise2(x * .03, z * .03))
    return w


def main():
    def gk(x, z):
        return nl.meadow_grass_h(x, z, VSHOT, 1.)

    def far_wood(x, z, Z, nup):
        dc = np.hypot(x - nl.CC[0], z - nl.CC[1])
        return ms.wood_field(x, -z, nup) * nl.sstep(110., 160., dc)

    def extra(W):
        import bpy
        from mathutils import Vector
        ld = bpy.data.lights.new("C3_BOUNCE", "AREA")
        ld.shape, ld.size, ld.energy, ld.color = "SQUARE", 2.0, 45., (1., .74, .48)
        lb = bpy.data.objects.new("C3_BOUNCE", ld)
        W["light"].objects.link(lb)
        x, y, z, _ = pa.c3_fig(F0)
        chest = nl.b_of(x, y + 1.15, z)
        sun = nl.sun_vec_b(SUN_V2)
        away = Vector((-sun.x, -sun.y, 0.)).normalized()
        lb.location = chest + away * 2.0 + Vector((0., 0., -.45))
        lb.rotation_euler = (chest - lb.location).to_track_quat("-Z", "Y").to_euler()
        lb.light_linking.receiver_collection = bpy.data.collections["CHAR"]
        t = W["terrain"]
        P = nl.verts_np(t)
        x, z = P[:, 0], -P[:, 1]
        nl.set_point_attr(t, "wood_ring", ring(x, z))
        nl.add_woods(t, W["trees_far"], W["set"], name="NAT_ring", Attribute="wood_ring", Density=.011,
                     Scale_Min=2.3, Scale_Max=3.3, Seed=5.)
        import math
        import noise_char as nc
        rig = W["rig"]

        def speck(f):
            if f < 3456:
                return 0.
            return 8. * math.exp(-(f - 3456) / 10.) + .6 * (1. - float(nl.sstep(3490., 3550., f)))

        for f in W["frames"]:
            nc.set_state(rig, frame=f, bead=1. + speck(f))
        rig["bead"] = 1.
        rig.keyframe_insert('["bead"]', frame=3455.5)
        sd = bpy.data.lights.new("C3_SPECK", "POINT")
        sd.color, sd.shadow_soft_size = (1., .42, .1), .08
        sp = bpy.data.objects.new("C3_SPECK", sd)
        W["light"].objects.link(sp)
        cl = sp.constraints.new("COPY_LOCATION")
        cl.target, cl.subtarget, cl.use_offset = rig, "bead", True
        yaw = pa.c3_fig(F0)[3]
        sp.location = (.1 * math.sin(yaw), .1 * math.cos(yaw), 0.)
        for f in W["frames"]:
            sd.energy = 2.5 * speck(f)
            sd.keyframe_insert("energy", frame=f)
        sd.energy = 0.
        sd.keyframe_insert("energy", frame=3455.5)
        rx = bpy.data.collections.new("C3_SPECK_RX")
        rx.objects.link(bpy.data.objects["MAN_shirt"])
        sp.light_linking.receiver_collection = rx
        import noise_passes as npx
        at = bpy.data.objects.new("C3_BEAD_AT", None)
        W["set"].objects.link(at)
        ca = at.constraints.new("COPY_LOCATION")
        ca.target, ca.subtarget = rig, "bead"
        shirt = bpy.data.objects["MAN_shirt"]
        for slot in shirt.material_slots:
            mat = slot.material.copy()
            slot.material = mat
            nt = mat.node_tree
            tc = nt.nodes.new("ShaderNodeTexCoord")
            tc.object = at
            ln = nt.nodes.new("ShaderNodeVectorMath")
            ln.operation = "LENGTH"
            nt.links.new(tc.outputs["Object"], ln.inputs[0])

            def m(op, a, b=None):
                n = nt.nodes.new("ShaderNodeMath")
                n.operation = op
                for i, v in enumerate((a, b)):
                    if v is None:
                        continue
                    if isinstance(v, float):
                        n.inputs[i].default_value = v
                    else:
                        nt.links.new(v, n.inputs[i])
                return n.outputs[0]

            d = ln.outputs["Value"]
            gauss = m("EXPONENT", m("MULTIPLY", m("MULTIPLY", d, d), -1. / (2. * .04 ** 2)))
            gate = nt.nodes.new("ShaderNodeValue")
            drv = gate.outputs[0].driver_add("default_value").driver
            drv.type = "SCRIPTED"
            var = drv.variables.new()
            var.name, var.type = "b", "SINGLE_PROP"
            var.targets[0].id_type, var.targets[0].id, var.targets[0].data_path = "OBJECT", rig, '["bead"]'
            drv.expression = "max(0., min(1., (b - 1.) / .5))"
            cc = nt.nodes.new("ShaderNodeCombineColor")
            nt.links.new(m("MULTIPLY", m("MULTIPLY", gauss, .15), gate.outputs[0]), cc.inputs[0])
            npx.write_aov(mat, "amber", socket=cc.outputs[0])

    ms.build(SHOT, F0, F1, VSHOT, pa.c3_fig, pa.c3_cam, near_box=(10., 110., -55., 55.), gk_v2=gk, fstop=4.,
             focus_h=1.0, hdri="wasteland_clouds_puresky", sun_v2=SUN_V2, sun_col=(1., .71, .42), sky_tint=(1., .9, .78),
             sun_strength=8.5, cloud_cover=.46, clear_figure=True, wood_v2=far_wood, extra=extra)
    base = 2.8
    fx = {f: 1. for f in range(3408, 3456)}
    fx.update({f: (1.73 + (3.34 - 1.73) * min(max((f - 3480) / 60., 0.), 1.)) / base for f in range(3456, 3552)})
    fx.update({f: 2.65 / base for f in range(3552, 3648)})
    nl.save_shot(SHOT, halo_k=.4, fig_expo=base, fig_expo_frames=fx)


main()
