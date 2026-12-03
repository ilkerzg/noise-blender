import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1, VSHOT = "C2", 3168, 3407, 1
SIT_X = pa.C1_SIT[0] + .25


def fig(f):
    return SIT_X, pa.mg(SIT_X, 0., VSHOT), 0., pa.C2_YAW


def cam_approx(fc):
    ro, ta, K, _ = pa.c2_cam_rel(fc)
    x, y, z, _ = fig(fc)
    bead = np.array([x, y + .62, z])
    ro = np.array(pa.rot_xz(ro, pa.C2_YAW)) + bead
    ta = np.array(pa.rot_xz(ta, pa.C2_YAW)) + bead
    return tuple(ro), tuple(ta), K


def main():
    def gk(x, z):
        return nl.meadow_grass_h(x, z, VSHOT, 1.)

    def crush(x, z):
        return .6 * (1. - nl.sstep(.45, 1.3, np.hypot(x - pa.C1_SIT[0], z - pa.C1_SIT[1])))

    def extra(W):
        rig, camo = W["rig"], W["cam"]
        import noise_char as nc
        frames = W["frames"]
        for f in frames:
            nc.set_state(rig, frame=f, heal=pa.c2_heal(f), bead=pa.c2_speck(f),
                         seam_glow=.6 if 3264 <= f <= 3311 else .15)
        camo.animation_data_clear()
        camo.data.animation_data_clear()
        anchor = bpy.data.objects.new("C2_BEAD", None)
        anchor.empty_display_size = .05
        W["set"].objects.link(anchor)
        c = anchor.constraints.new("COPY_LOCATION")
        c.target, c.subtarget = rig, "bead"
        aim = bpy.data.objects.new("C2_AIM", None)
        aim.empty_display_size = .03
        W["set"].objects.link(aim)
        aim.parent = anchor
        camo.parent = anchor
        sway = nl.handheld(frames, .22, seed=4.)
        for i, f in enumerate(frames):
            ro, ta, K, focus = pa.c2_cam_rel(f)
            cro = nl.b_of(*pa.rot_xz(ro, pa.C2_YAW))
            cta = nl.b_of(*pa.rot_xz(ta, pa.C2_YAW))
            fwd = (cta - cro).normalized()
            right = fwd.cross(Vector((0, 0, 1))).normalized()
            up = right.cross(fwd)
            d = (cta - cro).length
            camo.location = cro
            aim.location = cta + right * (d * float(sway[0][i])) + up * (d * float(sway[1][i]))
            camo.keyframe_insert("location", frame=f)
            aim.keyframe_insert("location", frame=f)
        nl.set_linear(camo.animation_data.action)
        nl.set_linear(aim.animation_data.action)
        tr = camo.constraints.new("TRACK_TO")
        tr.target, tr.track_axis, tr.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
        camo.data.dof.use_dof = True
        camo.data.dof.focus_object = anchor
        camo.data.dof.aperture_fstop = 2.
        camo.data.dof.aperture_blades = 7
        ld = bpy.data.lights.new("C2_BOUNCE", "AREA")
        ld.shape, ld.size, ld.energy, ld.color = "SQUARE", 1.4, 28., (1., .74, .48)
        lb = bpy.data.objects.new("C2_BOUNCE", ld)
        W["light"].objects.link(lb)
        x, y, z, _ = fig(F0)
        fwd = nl.b_of(*pa.rot_xz((0., 0., -1.), pa.C2_YAW)).normalized()
        tgt = nl.b_of(x, y + .62, z)
        lb.location = tgt + fwd * 1.6 + nl.Vector((0., 0., -.25))
        lb.rotation_euler = (tgt - lb.location).to_track_quat("-Z", "Y").to_euler()
        lb.light_linking.receiver_collection = bpy.data.collections["CHAR"]
        nl.setp(W["scene"].cycles, samples=96, adaptive_threshold=.045)

    ms.build(SHOT, F0, F1, VSHOT, fig, cam_approx, near_box=(-25., 60., -45., 45.), gk_v2=gk, crush_v2=crush,
             fstop=2., focus_h=.62, hdri="wasteland_clouds_puresky", sun_v2=pa.C2_SUN, sun_col=(1., .76, .47), sky_tint=(1., .9, .78),
             sun_strength=8.5, cloud_cover=.42, clear_figure=True, r0=5., extra=extra, level=pa.sit_level())
    nl.save_shot(SHOT, halo_k=.4, man_expo=1.6, fig_expo=4.1, fig_expo_frames={**{f: .8 for f in range(3168, 3264)}, **{f: .7 for f in range(3312, 3408)}})


main()
