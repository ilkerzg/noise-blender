import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np

import rlib
import rmat
import rshot
import rdress

from rlib import V, fbm, sstep

SHOT = "B1"


def h_b1(X, Y):
    x, z = -X, Y
    side = sstep(1.1, 4.5, np.abs(x - 0.1))
    h = side * (0.75 * fbm(x * 0.17 + 3, z * 0.17 + 3, 3) + 0.25)
    h += 0.6 * np.exp(-(((x - 3.4) ** 2 + (z - 0.6) ** 2) / 1.6 ** 2))
    h += 0.5 * np.exp(-(((x + 3.6) ** 2 + (z - 1.0) ** 2) / 1.9 ** 2))
    h += sstep(10, 40, z) * 1.6 * fbm(x * 0.05, z * 0.05, 3)
    h += 0.05 * (fbm(x * 0.9, z * 0.9, 4) - 0.5)
    h += sstep(25, 60, z) * 0.8
    return h


def gz(x, y):
    return float(h_b1(np.array(float(x)), np.array(float(y))))


def build():
    sc = rlib.new_scene(SHOT)
    S = rlib.collection("SET")
    sun, world = rlib.sun_sky(rlib.v2_at(SHOT, 1920)["sun"], strength=7.5, color=(1.0, 0.78, 0.55), dust=2.2)
    world = rshot.nature_sky(rlib.v2_at(SHOT, rlib.SHOTS[SHOT][0])["sun"])
    rshot.sky_fill(world, fill=4.0, camera=0.35, sun=rlib.v2_at(SHOT, 1920)["sun"], sun_k=0.15)
    rlib.haze("HAZE", (0, 6, 6), (16, 26, 12), density=0.0012, height=7.0, col=S)
    plants = rshot.plants_from_v2(SHOT)
    prints = rshot.footprint_map(SHOT, plants, -1.2, -2.5, 1.0, 4.5)
    sand = rshot.sand_with_prints("SR_sand", SHOT, prints)
    xs = rshot.graded_axis(-60, 60, -3.0, 3.0, 0.05, 2.5)
    ys = rshot.graded_axis(-25, 160, -11.0, 7.0, 0.05, 3.0)

    def path_clear(X, Y, Z):
        return sstep(0.7, 1.6, np.abs(X + 0.1)) * (1 - sstep(1.0, 3.0, np.abs(Y - 0.0) - 5.5) * 0)

    WALLS = [(2.6, 0.0, 1.6), (-2.6, 0.0, 1.6), (5.2, -3.0, 1.5), (-5.6, 2.5, 1.8), (-2.2, -6.0, 1.4),
             (3.0, -7.2, 1.2), (6.5, 6.0, 2.0), (-7.0, 8.0, 2.0), (4.3, -3.4, 1.2), (0.0, 12.0, 2.5)]
    attrs = rdress.masks(path_clear, walls=WALLS, wet=[(-4.5, 5.0, 2.2), (6.0, 7.0, 2.0)], center=(0.0, -2.0), near=16.0)
    attrs.update(rdress.meadow_attrs(path_clear, wet=[(-4.5, 5.0, 2.2), (6.0, 7.0, 2.0), (2.6, 0.0, 1.5), (-2.6, 0.0, 1.5)], center=(0.0, 0.0), near=14.0))
    ground = rshot.terrain("ground", h_b1, xs, ys, S, sand, attrs=attrs)

    rshot.place("KIT_arch", (0, 0, 0), col=S)
    rshot.place("KIT_lattice_a", (-6.8, 4.8, gz(-6.8, 4.8) + -0.25), (0, -0.62, math.atan2(-4.8, 4.2)), col=S)
    rshot.place("KIT_ibeam_a", (4.8, -5.0, gz(4.8, -5.0) + -0.06), (0.05, 0.0, 0.35 + math.pi), col=S)
    rshot.place("KIT_lattice_d", (7.5, -1.5, gz(7.5, -1.5) + -0.2), (0.25, 0.08, 2.2), col=S)
    LENS_AT, STAMP_AT = (-3.9, 3.4, gz(-3.9, 3.4) + 0.1), (3.3, 3.2, gz(3.3, 3.2) + -0.15)
    LENS_ROT, LENS_S = (-0.75, 0.0, 0.9), 0.55
    rshot.machine_props(S, [("lens_drum", LENS_AT, LENS_ROT, LENS_S),
                           ("stamp_head", STAMP_AT, (0.2, 0.0, 2.6), 1.0)])
    rshot.place("KIT_wall_b", (-2.6, -6.2, gz(-2.6, -6.2) + -0.1), (0, 0, 0.12), col=S)
    rshot.place("KIT_drums", (2.2, -7.4, gz(2.2, -7.4) + -0.12), (0, 0, 1.2), col=S)
    rshot.place("KIT_wall_a", (5.3, -3.2, gz(5.3, -3.2) + -0.05), (0, 0.04, 1.35), col=S)
    rshot.place("KIT_wall_c", (-5.6, 2.4, gz(-5.6, 2.4) + -0.05), (0, 0, -0.4), col=S)
    rshot.place("KIT_pier_m", (6.5, 6.0, gz(6.5, 6.0) + -0.2), (0, 0, 0.3), col=S)
    rshot.place("KIT_pier_s", (-7.2, 8.2, gz(-7.2, 8.2) + -0.15), (0, 0, -0.2), col=S)
    rshot.place("KIT_wall_b", (1.5, 12.5, gz(1.5, 12.5) + -0.2), (0, 0, -0.08), col=S)
    rshot.place("KIT_pier_l", (-11.0, 16.0, gz(-11.0, 16.0) + -0.3), (0, 0, 0.4), col=S)
    rshot.place("KIT_pier_xl", (12.0, 22.0, gz(12.0, 22.0) + -0.3), (0, 0, -0.3), col=S)
    rdress.debris(S, [("drive_wheel", (-1.6, 6.4, gz(-1.6, 6.4) + 0.15), (1.2, 0.0, 0.6), 1.0),
                      ("chain_hook", (0.35, 0.3, 7.75), (0, 0, 0.3), 1.0),
                      ("valve_gauge", (3.4, -1.6, gz(3.4, -1.6) + 0.05), (1.4, 0.2, 2.0), 1.0),
                      ("boiler", (-8.5, 4.5, gz(-8.5, 4.5) + 0.6), (math.pi / 2 - 0.1, 0.0, 0.9), 1.0)])
    rdress.hero(S, "ruins_statue_head", (5.0, 7.2, gz(5.0, 7.2) + 0.0), (0.15, 0.5, 2.4), 1.0, sink=0.35)
    rdress.hero(S, "ruins_idol", (7.0, 2.0, gz(7.0, 2.0) + 0.0), (0.0, 1.2, -0.6), 1.0, sink=0.3)
    rdress.hero(S, "ruins_capital", (1.9, -3.4, gz(1.9, -3.4) + 0.0), (0.3, 0.1, 0.7), 1.0, sink=0.15)
    import re as _re
    with bpy.data.libraries.load(rlib.KIT_BLEND, link=True, relative=True) as (src, dst):
        names = [n for n in src.collections if n.startswith("RUINS_FAR_") and not n.startswith(("RUINS_FAR_ARCH1", "RUINS_FAR_B1SET"))]
    for k in names:
        c = rshot.link_kit([k])[k]
        ob0 = next(iter(c.objects))
        gx, gy = ob0.location.x - 2.5, ob0.location.y - 92.0
        base = -0.6 if "ARCADE" in k or "GALLERY" in k else -0.4
        e = bpy.data.objects.new(k.lower(), None)
        e.instance_type = "COLLECTION"
        e.instance_collection = c
        e.location = (-2.5, -92.0, float(h_b1(np.array(gx), np.array(gy))) + base)
        S.objects.link(e)

    rdress.dress(S, ground, SHOT, k=1.0, green_k=0.6)
    rdress.air(S, (0.1, -3.5, 1.6), (7.0, 13.0, 3.2), SHOT, butterflies=7, bfly_center=(0.0, 0.0, 0.3), bfly_size=(9.0, 12.0, 1.3))
    rdress.wall_tops(S, SHOT, center=(0.0, 4.0), reach=30.0)
    rdress.far_birds(S, 3, (-4.0, 40.0), 9.0, 16.0, SHOT, seed=1)

    root, rig, has_motion = rshot.add_man(SHOT)
    if has_motion:
        plants = rshot.plants_from_rig(rig, SHOT)
        rshot.footprint_map(SHOT, plants, -1.2, -2.5, 1.0, 4.5)
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    from mathutils import Euler, Vector
    glass = Vector(LENS_AT) + Euler(LENS_ROT).to_matrix() @ Vector((0, -0.62 * LENS_S, 0))
    cams = rshot.cameras(SHOT, {"MAN": rig, "LENS": rshot.anchor("LENS", glass),
                         "STAMP": rshot.anchor("STAMP", (STAMP_AT[0], STAMP_AT[1], STAMP_AT[2] + 0.75))}, fstop=2.8)
    rshot.local_arc(world, SHOT, 3)
    rshot.sightlines(SHOT, cams, (rig, "head"))
    rshot.avoid_radius(("dress_scrub", "dress_saplings", "dress_weeds"), 1.8)
    rshot.meadow(ground, rig, clear_r=1.2)
    rshot.cam_fill(SHOT, cams, energy=2.5)
    npx.set_display(SHOT, expo=1.8 * rlib.v2_at(SHOT, 1920)["expo"], fig_expo=0.38,
                    fig_expo_frames={}, expo_frames=rshot.cut_frames(SHOT, {"B1-02": 0.8}))
    print("no_blur", rshot.no_blur_static())
    rlib.save(os.path.join(rlib.BL, f"shots/{SHOT}.blend"))
    print(f"{SHOT} OK motion={has_motion} plants={len(plants)}")


build()
