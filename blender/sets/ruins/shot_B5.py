import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import numpy as np
from mathutils import Vector

import rlib
import rmat
import rshot
import rdress
from rlib import V, fbm, sstep

SHOT = "B5"


def river_x(Y):
    return -(55 * np.sin(Y / 190.0) + 20)


def h_b5(X, Y):
    x, z = -X, Y
    h = 2.8 * sstep(-0.5, 8, z)
    h += 1.6 * sstep(2.5, 9, np.abs(x)) * (1 - sstep(8, 18, z))
    h -= 62 * sstep(9.6, 70, z)
    far = sstep(30, 200, z)
    rx = x - 55 * np.sin(z / 190.0) - 20
    h += far * (10 * fbm(x / 160, z / 160, 5) - 5 + 140 * sstep(150, 900, np.abs(rx)) * (0.5 + 0.5 * fbm(x / 500 + 2, z / 500 + 2, 3)))
    h += 260 * sstep(1200, 3000, z) * fbm(x / 900 + 5, z / 900 + 5, 4)
    h -= far * 1.5 * np.exp(-rx * rx / 60)
    h += 1.5 * sstep(9.0, 14.0, z) * (1 - sstep(40, 70, z)) * (fbm(x * 0.15, z * 0.15, 4) - 0.5)
    h += 0.35 * sstep(0.6, 1.6, np.abs(x)) * (1 - sstep(9, 12, z)) * fbm(x * 0.7 + 3, z * 0.7, 4)
    return h


def valley_masks(X, Y, Z):
    rx = -X - 55 * np.sin(Y / 190.0) - 20
    flat = 1.0
    river = 1 - np.exp(-rx * rx / 260)
    copse = sstep(0.62, 0.74, fbm(-X / 18 + 3, Y / 18 + 3, 3))
    beyond = sstep(40, 70, Y)
    return copse * river * beyond, (1 - copse) * river * beyond * 0.5


def river(col):
    ys = np.concatenate([np.arange(40, 600, 4.0), np.arange(600, 4000, 25.0)])
    bm = bmesh.new()
    rows = []
    for y in ys:
        cx = float(river_x(np.array(y)))
        w = 4.0 + 1.5 * math.sin(y / 37.0)
        dydx = -(55 / 190.0) * math.cos(y / 190.0)
        nx, ny = 1.0, -dydx
        nl = math.hypot(nx, ny)
        nx, ny = nx / nl, ny / nl
        z = float(h_b5(np.array(cx), np.array(y))) + 0.9
        rows.append((bm.verts.new((cx - nx * w, y - ny * w, z)), bm.verts.new((cx + nx * w, y + ny * w, z))))
    for (a, b), (c, d) in zip(rows, rows[1:]):
        bm.faces.new((a, b, d, c))
    return rlib.mesh_object("river", bm, col, rmat.mat_river())


def gz(x, y):
    return float(h_b5(np.array(x), np.array(y)))


def build():
    sc = rlib.new_scene(SHOT)
    S = rlib.collection("SET")
    sun, world = rlib.sun_sky(rlib.v2_at(SHOT, 2688)["sun"], strength=7.5, color=(1.0, 0.8, 0.6), dust=1.6)
    world = rshot.nature_sky(rlib.v2_at(SHOT, rlib.SHOTS[SHOT][0])["sun"])
    rshot.sky_fill(world, fill=4.0, camera=1.0)
    rlib.haze("HAZE_NEAR", (0, 4, 4), (40, 30, 6), density=0.008, height=5.0, col=S)
    rlib.haze("AERIAL", (0, 2650, 100), (5000, 4700, 300), density=0.0007, height=160.0,
              color=(0.85, 0.9, 1.0), aniso=0.3, col=S)

    xs = rshot.graded_axis(-35, 35, -3.5, 3.5, 0.06, 1.0)
    ys = rshot.graded_axis(-14, 11.0, -3.0, 10.5, 0.06, 1.0)
    keep = lambda X, Y, Z: sstep(0.3, 0.75, np.abs(X))
    WALLS = [(-2.4, 3.0, 1.5), (2.2, 6.0, 1.5), (-2.6, 8.6, 1.2), (5.5, 4.0, 1.8), (-6.5, 7.0, 2.0), (7.0, -2.0, 1.8),
             (-4.2, 2.5, 1.4), (3.5, 9.0, 1.6)]
    attrs = rdress.masks(lambda X, Y, Z: keep(X, Y, Z) * (1 - sstep(10.0, 11.0, Y)), walls=WALLS,
                         wet=[(x, 9.5, 2.5) for x in (-6.0, -2.5, 2.5, 6.0)] + [(-7.0, 7.0, 2.0)], center=(0.0, 4.0), near=14.0, far=40.0)
    attrs.update(rdress.meadow_attrs((lambda X, Y, Z: keep(X, Y, Z) * (1 - sstep(10.0, 11.0, Y))), wet=[(x, 9.5, 3.0) for x in (-6.0, -2.5, 2.5, 6.0)], center=(0.0, 5.0), near=14.0))
    attrs.update({"scat_rubble": lambda X, Y, Z: keep(X, Y, Z) * (1 - sstep(9.5, 10.5, Y)),
                  "scat_big": lambda X, Y, Z: sstep(1.2, 2.5, np.abs(X)) * (1 - sstep(9.0, 10.5, Y)),
                  "scat_pebble": lambda X, Y, Z: 0.5 + 0.5 * keep(X, Y, Z)})
    near = rshot.terrain("ground", h_b5, xs, ys, S, rmat.mat_rubble_ground(), attrs=attrs)
    vx = rshot.graded_axis(-3500, 3500, -40, 40, 1.0, 45.0, 1.05)
    vy = rshot.graded_axis(10.5, 5200, 10.5, 90, 0.8, 45.0, 1.05)
    valley = rshot.terrain("valley", lambda X, Y: h_b5(X, Y) - 0.02, vx, vy, S, rmat.mat_valley(),
                           attrs={"scat_trees": lambda X, Y, Z: valley_masks(X, Y, Z)[0],
                                  "scat_shrubs": lambda X, Y, Z: valley_masks(X, Y, Z)[1]}, adaptive_px=None)
    rshot.local_arc(bpy.data.materials["SR_valley"], SHOT, 2)
    river(S)

    rshot.place("KIT_lattice_d", V(-2.4, 0.6, 3.0), (0.0, -0.5, 0.4), col=S)
    rshot.place("KIT_ibeam_c", V(2.2, 1.6, 6.0), (0.0, -0.3, 2.5), col=S)
    rshot.place("KIT_lensring", V(2.6, 2.3, 8.6), (1.25, 0.0, 0.6), col=S)
    rshot.place("KIT_pier_s", (5.5, 4.0, gz(5.5, 4.0) - 0.2), (0.08, 0.05, 0.4), col=S)
    rshot.place("KIT_pier_m", (-6.5, 7.0, gz(-6.5, 7.0) - 0.3), (-0.05, 0.0, -0.3), col=S)
    rshot.place("KIT_lattice_a", (7.0, -2.0, gz(7.0, -2.0) - 0.2), (0.2, -0.25, 1.2), col=S)
    rshot.machine_props(S, [("stamp_head", (-4.2, 2.5, gz(-4.2, 2.5) - 0.1), (0.4, 0.5, 0.8), 1.0)])
    rshot.place("KIT_wall_a", (-3.2, 9.2, gz(-3.2, 9.2) - 0.1), (0.05, 0.0, 0.2), col=S)
    rshot.place("KIT_drums", (2.8, 8.4, gz(2.8, 8.4) - 0.15), (0.1, 0.0, -0.4), col=S)
    rshot.place("KIT_wall_c", (4.2, 1.5, gz(4.2, 1.5) - 0.1), (0.15, 0.0, 1.4), col=S)
    rdress.debris(S, [("drive_wheel", (-1.8, 5.5, gz(-1.8, 5.5) + 0.15), (1.0, 0.3, 0.8), 1.0),
                      ("boiler", (6.5, 6.0, gz(6.5, 6.0) + 0.5), (math.pi / 2 + 0.2, 0.1, 0.5), 1.0),
                      ("valve_gauge", (1.4, 3.2, gz(1.4, 3.2) + 0.03), (1.2, 0.3, 2.0), 1.0)])
    rdress.hero(S, "ruins_idol", (-3.6, 7.6, gz(-3.6, 7.6)), (0.0, 1.35, 0.4), 1.2, sink=0.3)
    rdress.hero(S, "ruins_capital", (2.6, 4.2, gz(2.6, 4.2)), (0.4, 0.2, 2.2), 1.0, sink=0.2)
    rdress.dress(S, near, SHOT, k=1.3, green_k=1.2)
    rdress.air(S, (0.3, 3.0, 2.8), (6.0, 12.0, 3.5), SHOT, motes=1200, seeds=80, butterflies=8, bfly_center=(0.0, 4.0, 1.5), bfly_size=(10.0, 12.0, 1.6))
    rdress.wall_tops(S, SHOT, center=(0.0, 4.0), reach=30.0)
    rdress.far_birds(S, 5, (-20.0, 120.0), 25.0, 20.0, SHOT, seed=7)
    kit = rshot.link_kit(["KIT_rubble", "KIT_scrap"])
    rshot.scatter("scatter_big", near, kit["KIT_rubble"], "scat_big", 0.35, 7, 1.2, 2.6, 0.25, 0.6, S)
    rshot.scatter("scatter_rubble", near, kit["KIT_rubble"], "scat_rubble", 1.1, 1, 0.3, 1.2, 0.3, 0.6, S)
    rshot.scatter("scatter_rubble_s", near, kit["KIT_rubble"], "scat_rubble", 4.0, 2, 0.06, 0.25, 0.25, 0.9, S)
    rshot.scatter("scatter_scrap", near, kit["KIT_scrap"], "scat_rubble", 0.12, 3, 0.7, 1.3, 0.03, 0.4, S)
    H = rshot.hidden_root()
    stones = rshot.ph_collection("namaqualand_stones_01", lod=2)
    if stones.name not in H.children:
        H.children.link(stones)
    rshot.scatter("scatter_pebbles", near, stones, "scat_pebble", 10.0, 4, 0.3, 1.0, 0.2, 0.6, S)

    nl = rshot._natlib()
    import meadow_shot
    kitc = bpy.data.collections.new("NAT_TREEKIT")
    rshot.hidden_root().children.link(kitc)
    protos = nl.tree_protos(kitc)
    far = bpy.data.collections.new("NAT_TreesFar")
    kitc.children.link(far)
    for name, o in protos.items():
        if not name.endswith("LOD0"):
            far.objects.link(o)
    P = nl.verts_np(valley)
    nup = meadow_shot.vertex_normals_up(valley)
    wood = meadow_shot.wood_field(P[:, 0], P[:, 1], nup) * sstep(40.0, 80.0, P[:, 1])
    nl.set_point_attr(valley, "wood", wood)
    nl.add_woods(valley, far, S, Density=0.0035, Scale_Min=2.2, Scale_Max=3.4)
    gobo = nl.add_gobo("NAT_clouds", S, 24000.0, 800.0,
                       lambda nb, xy: nb.math("MINIMUM", nl.cloud_cover(nb, xy, 900.0, 0.42, seed=3.7), 0.9))
    for f in (2686, 2977):
        gobo.location = (-0.273 * (f - 2976), 0.052 * (f - 2976), 800.0)
        gobo.keyframe_insert("location", frame=f)
    nl.set_linear(gobo.animation_data.action)

    root, rig, has_motion = rshot.add_man(SHOT)
    rshot.meadow(near, rig)
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    vp = (-10.0, 150.0, float(h_b5(np.array(-10.0), np.array(150.0))) + 2.0)
    cams = rshot.cameras(SHOT, {"MAN": rig, "VALLEY": rshot.anchor("VALLEY", vp)}, fstop=8.0)
    rshot.local_arc(world, SHOT, 3)
    rshot.cam_fill(SHOT, cams, energy=5.0)
    npx.set_display(SHOT, expo=1.8 * rlib.v2_at(SHOT, 2688)["expo"], fig_expo=0.21,
                    fig_expo_frames={})
    print("no_blur", rshot.no_blur_static())
    rlib.save(os.path.join(rlib.BL, f"shots/{SHOT}.blend"))
    print(f"{SHOT} OK motion={has_motion}")


build()
