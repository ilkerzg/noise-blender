import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

import rlib
import rshot
import rdress
from rlib import V, fbm, sstep

SHOT = "B4"
G0, G1 = V(2.75, -0.2, 1.95), V(0.82, 1.24, 0.32)
TREE_AT, TREE_YAW = V(-2.8, 0.0, 4.2), -2.2
LAND, OFF = 2484, 2640


def h_b4(X, Y):
    x, z = -X, Y
    r = np.hypot(x, z)
    h = 0.45 * sstep(1.2, 5.0, r) * fbm(x * 0.25 + 1, z * 0.25 + 1, 3)
    tx, tz = x + 2.8, z - 4.2
    h += 0.25 * np.exp(-(tx * tx + tz * tz) / 1.5)
    h *= sstep(0.3, 1.2, np.hypot(x + 0.25, z - 0.1))
    h += 0.04 * (fbm(x * 1.1, z * 1.1, 4) - 0.5)
    h += sstep(12, 40, r) * 1.4 * fbm(x * 0.05 + 4, z * 0.05, 3)
    return h


def beam(col):
    d = G1 - G0
    L = d.length + 0.05
    q = d.normalized().to_track_quat("X", "Z")
    return rshot.place("KIT_ibeam_d", G0, q.to_euler(), col=col)


def bird(col):
    try:
        import noise_assets as na
    except ImportError as e:
        print("bird: lib/noise_assets.py missing:", e)
        return None
    root = bpy.data.objects.new("BIRD_ROOT", None)
    col.objects.link(root)
    root.rotation_mode = "YXZ"
    names = ("flap", "fold", "spread", "head_tilt", "head_yaw", "head_pitch", "tail", "legs")
    idx = (6, 7, 8, 9, 10, 11, 12, 13)
    for n in names + ("glide",):
        root[n] = 0.0
    rig = na.add_bird("BIRD", parent=root, scale=1.4, drive_from_parent=True)
    prev, turns = None, 0
    for fr in rlib.v2_frames(SHOT):
        f, b = fr["f"], fr["bird"]
        root.location = V(b[0], b[1], b[2]) + Vector((0, 0, 0.11))
        root.rotation_euler = (-b[4], b[5], -b[3])
        for n, i in zip(names, idx):
            v = b[i]
            if n == "flap":
                if prev is not None and v < prev - 0.5:
                    turns += 1
                prev = b[i]
                v = v + turns
            root[n] = v
            root.keyframe_insert(f'["{n}"]', frame=f)
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
    for fc in rshot._fcurves_of(root):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    return root


def gz(x, y):
    return float(h_b4(np.array(float(x)), np.array(float(y))))


def build():
    sc = rlib.new_scene(SHOT)
    S = rlib.collection("SET")
    sun, world = rlib.sun_sky(rlib.v2_at(SHOT, 2448)["sun"], strength=7.5, color=(1.0, 0.82, 0.62), dust=1.8)
    world = rshot.nature_sky(rlib.v2_at(SHOT, rlib.SHOTS[SHOT][0])["sun"])
    rshot.sky_fill(world, fill=3.5, camera=1.0)
    plants = rshot.plants_from_v2(SHOT)
    prints = rshot.footprint_map(SHOT, plants, -0.8, -0.6, 0.9, 0.8)
    sand = rshot.sand_with_prints("SR_sand", SHOT, prints)
    xs = rshot.graded_axis(-70, 70, -3.5, 3.5, 0.05, 2.5)
    ys = rshot.graded_axis(-60, 90, -4.5, 5.0, 0.05, 3.0)

    def clear(X, Y, Z):
        return sstep(0.7, 1.3, np.hypot(X - 0.13, Y - 0.09)) * sstep(2.0, 3.6, np.hypot(X + 0.36, Y + 3.5))

    def rubble_mask(X, Y, Z):
        near_beam = np.exp(-((X + 2.6) ** 2 + (Y - 1.8) ** 2) / 3.0)
        return clear(X, Y, Z) * (0.3 + 0.9 * near_beam + 0.5 * sstep(0.5, 0.72, fbm(X * 0.3 + 2, Y * 0.3, 3)))

    def pebble_mask(X, Y, Z):
        return (0.4 + 0.6 * clear(X, Y, Z)) * (0.5 + 0.5 * fbm(X * 0.6 + 1, Y * 0.6, 3))

    WALLS = [(-2.6, 1.8, 1.6), (-3.3, 1.2, 1.2), (-4.6, 6.0, 1.8), (2.8, 4.2, 2.6), (4.6, 1.0, 1.4), (-6.5, 9.0, 2.0),
             (3.5, -1.5, 1.2), (-1.8, -2.8, 1.0)]
    attrs = rdress.masks(clear, walls=WALLS, wet=[(2.8, 4.2, 3.0)], center=(0.0, 0.0), near=10.0, far=40.0)
    attrs.update(rdress.meadow_attrs(clear, wet=[(2.8, 4.2, 3.0), (-2.6, 1.8, 2.0)], center=(0.0, 0.5), near=11.0))
    attrs.update({"scat_rubble": rubble_mask, "scat_pebble": pebble_mask})
    ground = rshot.terrain("ground", h_b4, xs, ys, S, sand, attrs=attrs)

    beam(S)
    rshot.kit_object("KIT_rubble", 5, V(2.6, 0.25, 1.8), (0.0, 0.0, -0.3), 1.6, S)
    rshot.kit_object("KIT_rubble", 9, V(3.3, 0.1, 1.2), (0.2, 0.3, 1.0), 1.1, S)
    rshot.place("KIT_pier_m", V(4.6, 0.0, 6.0) + Vector((0, 0, -0.05)), (0, 0, gz(0, 0) + 0.5), col=S)
    rshot.place("KIT_lattice_a", (6.5, 9.0, gz(6.5, 9.0) + -0.3), (0.1, -0.3, 2.4), col=S)
    rshot.place("KIT_pier_xl", (-9.0, 18.0, gz(-9.0, 18.0) + -0.3), (0, 0, 0.2), col=S)
    rshot.place("KIT_wall_b", (1.2, 4.6, gz(1.2, 4.6) + -0.1), (0, 0, 0.15), col=S)
    rshot.place("KIT_wall_a", (-5.2, 3.4, gz(-5.2, 3.4) + -0.05), (0, 0, -0.5), col=S)
    rshot.place("KIT_drums", (3.8, 1.2, gz(3.8, 1.2) + -0.1), (0, 0, 1.9), col=S)
    rshot.place("KIT_wall_c", (-1.8, -2.9, gz(-1.8, -2.9) + -0.05), (0, 0, 0.3), col=S)
    rshot.place("KIT_arcade", (-20.0, 45.0, gz(-20.0, 45.0) + -0.6), (0, 0, 0.25), 1.0, col=S)
    rdress.debris(S, [("drive_wheel", (4.4, 2.6, gz(4.4, 2.6) + 0.2), (1.3, 0.1, 0.4), 0.9),
                      ("valve_gauge", (-3.0, 0.8, gz(-3.0, 0.8) + 0.05), (1.5, 0.0, 2.6), 1.0),
                      ("boiler", (7.5, 8.5, gz(7.5, 8.5) + 0.6), (math.pi / 2 - 0.05, 0.0, -0.6), 1.0)])
    rdress.hero(S, "ruins_idol", (-6.5, 7.5, gz(-6.5, 7.5) + 0.0), (0.0, 0.9, 0.5), 1.0, sink=0.3)
    rdress.hero(S, "ruins_porcelain_torso", (2.6, 2.4, gz(2.6, 2.4) + 0.0), (0.1, 1.5, -0.8), 1.0, sink=0.1)
    rshot.machine_props(S, [("lens_drum", V(-4.6, 0.1, 1.0) + Vector((0, 0, -0.1)), (0.6, 0.0, -0.9), 0.66)])
    c = rshot.ph_collection("island_tree_01", lod=0, keep=lambda n: n == "island_tree_01_LOD0")
    t = c.objects[0]
    S.objects.link(t)
    t.scale = (1.2,) * 3
    t.location = TREE_AT
    t.rotation_euler = (0, 0, 2.1 + TREE_YAW)
    rshot.local_arc(bpy.data.materials["island_tree_01_leaves"], SHOT, 1)

    kit = rshot.link_kit(["KIT_rubble", "KIT_scrap"])
    rshot.scatter("scatter_rubble", ground, kit["KIT_rubble"], "scat_rubble", 0.3, 1, 0.25, 1.1, 0.3, 0.5, S)
    rshot.scatter("scatter_rubble_s", ground, kit["KIT_rubble"], "scat_rubble", 1.2, 2, 0.05, 0.22, 0.25, 0.8, S)
    rshot.scatter("scatter_scrap", ground, kit["KIT_scrap"], "scat_rubble", 0.06, 3, 0.7, 1.2, 0.02, 0.3, S)
    H = rshot.hidden_root()
    stones = rshot.ph_collection("namaqualand_stones_01", lod=2)
    if stones.name not in H.children:
        H.children.link(stones)
    rshot.scatter("scatter_pebbles", ground, stones, "scat_pebble", 6.0, 4, 0.25, 0.9, 0.2, 0.6, S)

    rdress.ruin_field(S, gz, (0.0, 0.0), 8.0, 34.0, 28, seed=14)
    rdress.skyline(S, gz, [("KIT_pier_xl", -14.0, 45.0, 0.2, 2.2), ("KIT_pier_xl", 22.0, 38.0, -0.3, 2.0),
                           ("KIT_pier_xl", 38.0, -30.0, 0.4, 2.0), ("KIT_pier_l", -40.0, -1.0, 0.1, 1.8),
                           ("KIT_arch", 8.0, 64.0, 0.1, 2.0)])
    rdress.dress(S, ground, SHOT, k=1.0, green_k=0.9)
    rdress.air(S, (0.2, -1.6, 1.6), (5.0, 5.0, 3.2), SHOT, motes=1500, seeds=50, butterflies=6, bfly_center=(0.0, 1.0, 0.3), bfly_size=(9.0, 9.0, 1.4))
    rdress.roots(S, [("pine_roots", (2.8, 4.2, gz(2.8, 4.2) - 0.04), 1.1, 3.0),
                     ("root_cluster_01", (2.0, 3.3, gz(2.0, 3.3) + 0.04), 2.6, 1.6),
                     ("root_cluster_01", (3.7, 3.4, gz(3.7, 3.4) + 0.02), 0.3, 1.4)])
    rdress.wall_tops(S, SHOT, center=(0.0, 2.0), reach=30.0)
    rdress.far_birds(S, 3, (-6.0, 30.0), 10.0, 18.0, SHOT, seed=5)
    b = bird(S)
    root, rig, has_motion = rshot.add_man(SHOT)
    if has_motion:
        plants = rshot.plants_from_rig(rig, SHOT)
        rshot.footprint_map(SHOT, plants, -0.8, -0.6, 0.9, 0.8)
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    perch = V(0.993, 1.285 + 0.062 * 1.4, 0.466) + Vector((0, 0, 0.11))
    cams = rshot.cameras(SHOT, {"MAN": rig, "BIRD": b or rshot.anchor("BIRD", perch), "GIRDER": rshot.anchor("GIRDER", perch)}, fstop=2.8)
    rshot.local_arc(world, SHOT, 3)
    rshot.sightlines(SHOT, cams, (rig, "head"))
    rshot.meadow(ground, rig, clear_r=1.2)
    rshot.cam_fill(SHOT, cams, energy=3.5)
    npx.set_display(SHOT, expo=1.8 * rlib.v2_at(SHOT, 2448)["expo"], fig_expo=0.25,
                    fig_expo_frames=rshot.fig_expo_cuts(SHOT, 0.25, {'B4-02': 0.22, 'B4-03': 0.27}))
    print("no_blur", rshot.no_blur_static())
    rlib.save(os.path.join(rlib.BL, f"shots/{SHOT}.blend"))
    print(f"{SHOT} OK motion={has_motion} bird={b is not None} plants={len(plants)}")


build()
