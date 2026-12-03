import json
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import rlib
import rmat
import rshot
import rdress
from rlib import NB, V, fbm, sstep

SHOT = "B3"
PALM = V(0.2, 1.32, -0.22)
TREE_SCALE = 1.2


def seg_dist(X, Y, a, b):
    px, py = X - a[0], Y - a[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(px - t * dx, py - t * dy)


def h_b3(X, Y):
    x, z = -X, Y
    r2 = x * x + z * z
    h = 0.45 * sstep(1.2, 5.0, np.sqrt(r2)) * fbm(x * 0.25 + 1, z * 0.25 + 1, 3)
    h += 0.25 * np.exp(-r2 / 1.5)
    h *= sstep(0.25, 1.3, seg_dist(x, z, (2.4, -3.3), (0.45, -0.55))) * 0.7 + 0.3
    h += 0.04 * (fbm(x * 1.1, z * 1.1, 4) - 0.5)
    h += sstep(12, 40, np.sqrt(r2)) * 1.4 * fbm(x * 0.05, z * 0.05 + 3, 3)
    return h


def tree(col):
    c = rshot.ph_collection("island_tree_01", lod=0, keep=lambda n: n == "island_tree_01_LOD0")
    t = c.objects[0]
    col.objects.link(t)
    t.scale = (TREE_SCALE,) * 3
    t.rotation_euler = (0, 0, 2.1)
    bpy.context.view_layer.update()
    for _ in range(2):
        src = PALM + Vector((-0.45, -0.35, 0)).normalized() * 0.8
        d = (PALM - src).normalized()
        mi = t.matrix_world.inverted()
        ok, hit, n, _ = t.ray_cast(mi @ src, (mi.to_3x3() @ d).normalized(), distance=3.0)
        if not ok:
            break
        hw = t.matrix_world @ hit
        t.location += PALM - hw
        bpy.context.view_layer.update()
    for m in t.data.materials:
        if m and m.name.startswith("island_tree_01") and "leaves" not in m.name and "branches" not in m.name:
            m.displacement_method = "BOTH"
    return t, PALM


def leaf(col):
    bm = bmesh.new()
    n = 28
    L, W = 0.075, 0.022
    out = []
    for i in range(n + 1):
        u = i / n
        w = W * math.sin(math.pi * u) ** 0.85 * (1 - 0.25 * u)
        out.append((u * L - L / 2, w))
    verts_l = [bm.verts.new((x, w, 0)) for x, w in out]
    verts_r = [bm.verts.new((x, -w, 0)) for x, w in out[1:-1]]
    mid = [bm.verts.new((x, 0, 0)) for x, _ in out[1:-1]]
    for i in range(len(mid) - 1):
        bm.faces.new((verts_l[i + 1], verts_l[i + 2], mid[i + 1], mid[i]))
        bm.faces.new((mid[i], mid[i + 1], verts_r[i + 1], verts_r[i]))
    bm.faces.new((verts_l[0], verts_l[1], mid[0]))
    bm.faces.new((verts_l[0], mid[0], verts_r[0]))
    bm.faces.new((mid[-1], verts_l[-2], verts_l[-1]))
    bm.faces.new((mid[-1], verts_l[-1], verts_r[-1]))
    for v in bm.verts:
        v.co.z += 0.18 * abs(v.co.y) + 4.0 * v.co.x * v.co.x * 0.25
    pet = bmesh.ops.create_cone(bm, segments=6, radius1=0.0012, radius2=0.0008, depth=0.012,
                                matrix=Matrix.Translation((-L / 2 - 0.006, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    m = bpy.data.materials.new("SR_leaf_fall")
    nb = NB(m)
    tc = nb.n("ShaderNodeTexCoord")
    vein = nb.n("ShaderNodeTexWave", Vector=tc.outputs["Object"], _wave_type="BANDS", _bands_direction="X", Scale=9.0,
                Distortion=1.5)
    blot = nb.ramp(nb.n("ShaderNodeTexNoise", Vector=tc.outputs["Object"], Scale=60.0, Detail=4).outputs[0], 0.45, 0.7)
    col_ = nb.mix(blot, (0.62, 0.58, 0.18), (0.55, 0.36, 0.1))
    col_ = nb.mix(nb.math("MULTIPLY", vein.outputs["Fac"], 0.15), col_, (0.85, 0.8, 0.45))
    p = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col_, Roughness=0.45, Coat__Weight=0.2)
    tr = nb.n("ShaderNodeBsdfTranslucent", Color=col_)
    mx = nb.n("ShaderNodeMixShader", Fac=0.35)
    nb.set(mx.inputs[1], p.outputs[0]); nb.set(mx.inputs[2], tr.outputs[0])
    nb.out(mx)
    ob = rlib.mesh_object("leaf_fall", bm, col, m)
    ob.rotation_mode = "YXZ"
    for fr in rlib.v2_frames(SHOT):
        f = fr["f"]
        lf = fr["leaf"]
        ob.location = V(lf[0], lf[1], lf[2])
        ob.rotation_euler = (lf[4], lf[5], -lf[3])
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
        on = lf[6] > 0.5 or f >= 2386
        ob.hide_render = not on
        ob.keyframe_insert("hide_render", frame=f)
    rshot.local_arc(m, SHOT, 1)
    return ob


def gz(x, y):
    return float(h_b3(np.array(float(x)), np.array(float(y))))


def build():
    sc = rlib.new_scene(SHOT)
    rlib.perf(sc, tex_limit="4096")
    S = rlib.collection("SET")
    sun, world = rlib.sun_sky(rlib.v2_at(SHOT, 2256)["sun"], strength=7.5, color=(1.0, 0.84, 0.66), dust=1.8)
    world = rshot.nature_sky(rlib.v2_at(SHOT, rlib.SHOTS[SHOT][0])["sun"])
    rshot.sky_fill(world, fill=4.5, camera=1.0)
    plants = rshot.plants_from_v2(SHOT)
    prints = rshot.footprint_map(SHOT, plants, -2.6, -3.4, 0.2, 0.2)
    sand = rshot.sand_with_prints("SR_sand", SHOT, prints)
    xs = rshot.graded_axis(-50, 50, -3.2, 2.0, 0.05, 2.5)
    ys = rshot.graded_axis(-60, 95, -4.0, 2.5, 0.05, 3.0)

    def clear(X, Y, Z):
        return sstep(0.4, 1.0, seg_dist(-X, Y, (2.4, -3.3), (0.45, -0.55))) * sstep(0.6, 1.0, np.hypot(X, Y))

    def rubble_mask(X, Y, Z):
        return clear(X, Y, Z) * (0.35 + 0.65 * sstep(0.5, 0.72, fbm(X * 0.3 + 5, Y * 0.3, 3))) * (1 - sstep(20, 35, np.abs(X)))

    def pebble_mask(X, Y, Z):
        return (0.4 + 0.6 * clear(X, Y, Z)) * (0.5 + 0.5 * fbm(X * 0.6 + 2, Y * 0.6, 3))

    def litter_mask(X, Y, Z):
        return np.exp(-(X * X + Y * Y) / 6.0) * (0.3 + 0.7 * clear(X, Y, Z))

    WALLS = [(-3.2, 3.5, 1.6), (2.3, 3.0, 1.8), (-0.9, 0.7, 1.0), (0.9, 0.9, 1.0), (-3.5, -1.5, 1.4),
             (2.8, -1.2, 1.3), (7.0, 14.0, 2.5), (-4.5, 6.0, 1.8)]
    attrs = rdress.masks(clear, walls=WALLS, wet=[(0.0, 0.0, 3.2), (-2.5, 2.5, 1.5)], center=(-0.5, -1.5), near=10.0, far=40.0)
    attrs.update(rdress.meadow_attrs(clear, wet=[(0.0, 0.0, 3.5), (-2.5, 2.5, 1.5)], center=(-0.5, -1.0), near=10.0))
    attrs.update({"scat_rubble": rubble_mask, "scat_pebble": pebble_mask, "scat_litter": litter_mask})
    ground = rshot.terrain("ground", h_b3, xs, ys, S, sand, attrs=attrs)
    t, palm = tree(S)
    rshot.local_arc(bpy.data.materials["island_tree_01_leaves"], SHOT, 1)
    leaf(S)
    rshot.kit_object("KIT_rubble", 3, (-0.9, 0.7, 0.12), (0.3, 0.0, 0.6), 1.3, S)
    rshot.kit_object("KIT_rubble", 7, (0.9, 0.9, 0.05), (0.0, 0.1, -0.4), 1.1, S)
    rshot.place("KIT_pier_s", (3.2, 3.5, gz(3.2, 3.5) + -0.05), (0, 0, 0.3), col=S)
    rshot.place("KIT_lattice_c", (-2.3, 3.0, gz(-2.3, 3.0) + -0.25), (0.15, -0.5, 2.0), col=S)
    rshot.place("KIT_pier_l", (-7.0, 14.0, gz(-7.0, 14.0) + -0.2), (0, 0, -0.3), col=S)
    rshot.place("KIT_arch", (6.0, 22.0, -0.3), (0, 0, -0.4), 1.6, col=S)
    rshot.place("KIT_wall_b", (-3.6, -1.6, gz(-3.6, -1.6) + -0.1), (0, 0, 2.1), col=S)
    rshot.place("KIT_wall_a", (2.9, -1.4, gz(2.9, -1.4) + -0.05), (0, 0, -1.2), col=S)
    rshot.place("KIT_wall_c", (-4.6, 6.2, gz(-4.6, 6.2) + -0.1), (0, 0, 0.5), col=S)
    rshot.place("KIT_drums", (3.0, 6.0, gz(3.0, 6.0) + -0.1), (0, 0, 2.6), col=S)
    rshot.place("KIT_pier_m", (-9.0, 9.0, gz(-9.0, 9.0) + -0.2), (0, 0, 0.2), col=S)
    rdress.debris(S, [("drive_wheel", (0.75, 0.75, gz(0.75, 0.75) + 0.35), (1.1, 0.25, 2.3), 0.8),
                      ("valve_gauge", (-1.6, 1.8, gz(-1.6, 1.8) + 0.05), (1.3, 0.0, 0.7), 1.0),
                      ("chain_hook", (-0.9, 0.6, 3.2), (0, 0, 0.6), 0.7)])
    rdress.hero(S, "ruins_porcelain_torso", (-1.9, 2.2, gz(-1.9, 2.2) + 0.0), (0.0, 1.45, 1.0), 1.0, sink=0.12)
    rdress.hero(S, "ruins_statue_head", (4.6, 7.0, gz(4.6, 7.0) + 0.0), (0.2, -0.4, 3.6), 1.1, sink=0.3)
    rdress.ruin_field(S, gz, (0.0, 0.0), 8.0, 30.0, 24, seed=13)
    rdress.skyline(S, gz, [("KIT_pier_xl", 16.0, 40.0, 0.2, 2.2), ("KIT_pier_xl", -24.0, 36.0, -0.4, 1.8),
                           ("KIT_pier_xl", -6.0, 72.0, 0.0, 2.6), ("KIT_arcade", 10.0, 62.0, 0.3, 1.0),
                           ("KIT_pier_l", -35.0, -20.0, 0.3, 2.0), ("KIT_arch", -28.0, 10.0, 1.2, 1.8)])
    rdress.dress(S, ground, SHOT, k=1.0, green_k=1.2)
    rdress.air(S, (-0.4, -1.6, 1.6), (5.0, 5.0, 3.4), SHOT, motes=1500, seeds=40, butterflies=6, bfly_center=(-0.5, -1.5, 0.3), bfly_size=(8.0, 8.0, 1.6))
    rdress.roots(S, [("pine_roots", (0.45, 0.35, gz(0.45, 0.35) - 0.04), 0.4, 2.8),
                     ("root_cluster_01", (-0.95, 0.75, gz(-0.95, 0.75) + 0.05), 2.1, 1.5),
                     ("root_cluster_01", (1.05, 1.0, gz(1.05, 1.0) + 0.02), -0.9, 1.3)])
    rdress.wall_tops(S, SHOT, center=(0.0, 0.0), reach=30.0)
    rdress.far_birds(S, 2, (2.0, 20.0), 8.0, 14.0, SHOT, seed=3)

    kit = rshot.link_kit(["KIT_rubble", "KIT_scrap"])
    rshot.scatter("scatter_rubble", ground, kit["KIT_rubble"], "scat_rubble", 0.25, 1, 0.25, 1.0, 0.3, 0.5, S)
    rshot.scatter("scatter_rubble_s", ground, kit["KIT_rubble"], "scat_rubble", 1.2, 2, 0.05, 0.2, 0.25, 0.8, S)
    rshot.scatter("scatter_scrap", ground, kit["KIT_scrap"], "scat_rubble", 0.04, 3, 0.7, 1.2, 0.02, 0.3, S)
    H = rshot.hidden_root()
    stones = rshot.ph_collection("namaqualand_stones_01", lod=2)
    if stones.name not in H.children:
        H.children.link(stones)
    rshot.scatter("scatter_pebbles", ground, stones, "scat_pebble", 6.0, 4, 0.25, 0.9, 0.2, 0.6, S)
    cards = bpy.data.collections.new("PH_island_tree_01_cards")
    H.children.link(cards)
    with bpy.data.libraries.load(os.path.join(rlib.PH, "island_tree_01", "island_tree_01_4k.blend")) as (src, dst):
        dst.objects = [n for n in src.objects if ("leaves_" in n or "branches_" in n) and n.endswith("_LOD1")]
    for o in dst.objects:
        cards.objects.link(o)
    rshot.scatter("scatter_litter", ground, cards, "scat_litter", 14.0, 6, 0.6, 1.2, 0.01, 1.2, S)

    root, rig, has_motion = rshot.add_man(SHOT)
    if has_motion:
        plants = rshot.plants_from_rig(rig, SHOT)
        rshot.footprint_map(SHOT, plants, -2.6, -3.4, 0.2, 0.2)
    rshot.spill_all(rig, SHOT, ["SR_leaf_fall"])
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    cams = rshot.cameras(SHOT, {"MAN": rig, "TREE": rshot.anchor("TREE", palm), "LEAF": bpy.data.objects["leaf_fall"]}, fstop=2.0)
    rshot.local_arc(world, SHOT, 3)
    rshot.sightlines(SHOT, cams, (rig, "head"))
    rshot.meadow(ground, rig, clear_r=1.2)
    rshot.cam_fill(SHOT, cams, energy=4.5)
    npx.set_display(SHOT, expo=1.3 * rlib.v2_at(SHOT, 2256)["expo"], fig_expo=0.22,
                    fig_expo_frames={})
    st = os.path.join(rlib.HERE, "staging.json")
    if os.path.exists(st):
        d = json.load(open(st))
        d["shots"][SHOT]["contacts_measured"] = {"palm_on_bark_world": [round(v, 4) for v in palm],
                                                 "tree_location": [round(v, 4) for v in t.location]}
        json.dump(d, open(st, "w"), indent=1)
    print("no_blur", rshot.no_blur_static())
    rlib.save(os.path.join(rlib.BL, f"shots/{SHOT}.blend"))
    print(f"{SHOT} OK motion={has_motion} plants={len(plants)} tree at {tuple(round(v, 3) for v in t.location)}")


build()
