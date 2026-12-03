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

SHOT = "B2"
TOUCH_F = 2221
WATER_Z = 0.19
PARAPET_TOP, PARAPET_R = 0.30, (2.465, 2.80)
PARAPET_ARC = (-90.0, 58.0)
PARAPET_BANDS = [(2.465, 2.80, PARAPET_TOP)]
PARAPET_RINGS = [(PARAPET_ARC[0], PARAPET_ARC[1], PARAPET_TOP), (PARAPET_ARC[0] + 180.0, 180.0 - PARAPET_ARC[1], 0.24)]


def seg_dist(X, Y, a, b):
    ax, ay = a
    bx, by = b
    px, py = X - ax, Y - ay
    dx, dy = bx - ax, by - ay
    t = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(px - t * dx, py - t * dy)


def h_b2(X, Y):
    x, z = -X, Y
    r = np.hypot(x, z)
    h = np.where(r < 2.4, -0.9, 0.0)
    path = sstep(0.5, 1.6, seg_dist(x, z, (0.12, -9.0), (0.12, -2.8)))
    h += sstep(3.2, 6.0, r) * 0.35 * fbm(x * 0.2 + 9, z * 0.2 + 9, 3) * path
    h += 0.09 * np.exp(-((r - 2.95) / 0.25) ** 2) * (0.6 + 0.4 * fbm(x * 0.8, z * 0.8, 3))
    h += 0.05 * (fbm(x * 0.9, z * 0.9, 4) - 0.5) * sstep(2.9, 3.3, r)
    h += sstep(12, 40, r) * 1.2 * fbm(x * 0.05 + 2, z * 0.05, 3)
    return h


def water(col):
    bm = bmesh.new()
    top = WATER_Z - 0.003
    bmesh.ops.create_cone(bm, cap_ends=True, segments=192, radius1=2.465, radius2=2.465, depth=top + 0.62,
                          matrix=Matrix.Translation((0, 0, (top - 0.62) / 2)))
    mb = bpy.data.materials.new("SR_water_body")
    nb = NB(mb)
    skin = nb.n("ShaderNodeBsdfPrincipled", Base__Color=(1, 1, 1), Roughness=0.0, IOR=1.0, Transmission__Weight=1.0)
    nb.out(skin, volume=nb.n("ShaderNodeVolumeAbsorption", Color=(0.12, 0.6, 0.52), Density=4.5))
    rlib.mesh_object("water_body", bm, col, mb)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=192, radius=2.465, matrix=Matrix.Translation((0, 0, WATER_Z)))
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    m = rmat.mat_water("SR_water", touch=tuple(V(-0.03, 0, -2.39))[:2], touch_frame=TOUCH_F, volume=False)
    ob = rlib.mesh_object("water", bm, col, m)
    for p in ob.data.polygons:
        p.use_smooth = False
    ng = bpy.data.node_groups.new("SR_ring_clock", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    st = ng.nodes.new("GeometryNodeInputSceneTime")
    mx = ng.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = TOUCH_F - 1
    ng.links.new(st.outputs["Frame"], mx.inputs[0])
    sa = ng.nodes.new("GeometryNodeStoreNamedAttribute"); sa.data_type = "FLOAT"; sa.domain = "POINT"
    sa.inputs["Name"].default_value = "ring_frame"
    ng.links.new(gi.outputs[0], sa.inputs["Geometry"]); ng.links.new(mx.outputs[0], sa.inputs["Value"])
    ng.links.new(sa.outputs[0], go.inputs[0])
    ob.modifiers.new("ring_clock", "NODES").node_group = ng
    rshot.local_arc(m, SHOT, 0, per_cut=True)
    return ob


def parapet(col):
    import kit
    rnd = __import__("random").Random(2221)
    bd = kit.Builder()
    rm_all = sum(PARAPET_R) / 2
    for az, hs, arc_top in PARAPET_RINGS:
        a0, span = math.radians(az), math.radians(hs)
        zb = min(gz(rm_all * math.cos(a0 + t * span), rm_all * math.sin(a0 + t * span))
                 for t in (-1, -0.5, 0, 0.5, 1)) - 0.25
        _arc(bd, rnd, a0, span, zb, arc_top)
    return rlib.mesh_object("parapet", bd.finish(), col, rshot.kit_material("SR_stone"))


def _arc(bd, rnd, a0, span, zb, arc_top):
    for r0, r1, top in PARAPET_BANDS:
        top = min(top, arc_top)
        rm, hd = (r0 + r1) / 2, (r1 - r0) / 2 - 0.004
        courses = max(1, round((top - zb) / 0.17))
        ch = (top - zb) / courses
        for k in range(courses):
            blk = 0.42 + 0.08 * rnd.random()
            n = max(2, int(2 * span * rm / blk))
            off = 0.5 if (k + int(r0 * 10)) % 2 else 0.0
            for i in range(n):
                t0, t1 = (i + off) / n, (i + off + 1) / n
                if t1 > 1.0:
                    continue
                a_ = a0 - span + 2 * span * (t0 + t1) / 2
                half = span * rm * (t1 - t0) - 0.006
                sink = 0.02 * rnd.random() if k == courses - 1 else 0.0
                M = (Matrix.Translation((rm * math.cos(a_), rm * math.sin(a_), zb + ch * (k + 0.5) - sink))
                     @ Matrix.Rotation(a_ + math.pi / 2, 4, "Z"))
                bd.box(M, half, hd, ch / 2 - 0.004, rnd, 0.006, 0.02,
                       brk=0.4 if k == courses - 1 and rnd.random() < 0.3 else 0.0)


def reflection_fill(rig, col):
    ld = bpy.data.lights.new("REFLECT_FILL", "AREA")
    ld.shape, ld.size = "DISK", 2.0
    ld.energy, ld.color = 70.0, (0.92, 0.96, 1.0)
    ld.use_shadow = False
    ob = bpy.data.objects.new("REFLECT_FILL", ld)
    col.objects.link(ob)
    ob.location = (0.0, -1.2, WATER_Z + 0.02)
    ob.rotation_euler = Vector((0.0, -1.0, 0.75)).to_track_quat("-Z", "Y").to_euler()
    for k in ("visible_camera", "visible_glossy", "visible_transmission", "visible_diffuse"):
        if hasattr(ob, k) and k != "visible_diffuse":
            setattr(ob, k, False)
    ob.light_linking.receiver_collection = bpy.data.collections["CHAR"]
    return ob


def gz(x, y):
    return float(h_b2(np.array(float(x)), np.array(float(y))))


def build():
    sc = rlib.new_scene(SHOT)
    S = rlib.collection("SET")
    sun, world = rlib.sun_sky(rlib.v2_at(SHOT, 2064)["sun"], strength=7.5, color=(1.0, 0.79, 0.57), dust=2.0)
    world = rshot.nature_sky(rlib.v2_at(SHOT, rlib.SHOTS[SHOT][0])["sun"])
    rshot.sky_fill(world, fill=6.0, camera=1.0, glossy=12.0)
    plants = rshot.plants_from_v2(SHOT)
    prints = rshot.footprint_map(SHOT, plants, -1.0, -5.2, 0.8, -2.3)
    sand = rshot.sand_with_prints("SR_sand", SHOT, prints)
    xs = rshot.graded_axis(-60, 60, -3.2, 3.2, 0.05, 2.5)
    ys = rshot.graded_axis(-95, 120, -7.0, 3.5, 0.05, 3.0)

    def clear(X, Y, Z):
        r = np.hypot(X, Y)
        return sstep(2.95, 3.4, r) * sstep(0.6, 1.4, seg_dist(-X, Y, (0.12, -9.0), (0.12, -2.8)))

    def rubble_mask(X, Y, Z):
        return clear(X, Y, Z) * (0.3 + 0.7 * sstep(0.5, 0.72, fbm(X * 0.25 + 3, Y * 0.25, 3))) * (1 - sstep(25, 40, np.abs(X)))

    def pebble_mask(X, Y, Z):
        return sstep(2.9, 3.1, np.hypot(X, Y)) * (0.45 + 0.55 * fbm(X * 0.6, Y * 0.6 + 4, 3))

    WALLS = [(-3.6, 5.4, 1.6), (3.9, 3.6, 1.5), (2.6, 4.8, 1.2), (0.0, 0.0, 3.4), (-4.5, -2.0, 1.4), (4.8, -1.0, 1.4),
             (6.0, 16.0, 2.5), (-4.0, 19.0, 2.5)]
    attrs = rdress.masks(clear, walls=WALLS, wet=[(0.0, 0.0, 3.8)], center=(0.0, -3.0), near=12.0, far=40.0)
    attrs.update(rdress.meadow_attrs(clear, wet=[(0.0, 0.0, 4.2)], center=(0.0, -2.0), near=12.0))
    attrs.update({"scat_rubble": rubble_mask, "scat_pebble": pebble_mask})
    ground = rshot.terrain("ground", h_b2, xs, ys, S, sand, attrs=attrs)

    rshot.place("KIT_basin", (0, 0, gz(0, 0) + 0), col=S)
    parapet(S)
    water(S)
    kit = rshot.link_kit(["KIT_rubble", "KIT_scrap"])

    rshot.place("KIT_pier_m", (-3.6, 5.4, gz(-3.6, 5.4) + -0.1), (0, 0, 0.12), col=S)
    rshot.place("KIT_ibeam_b", (2.6, 4.8, gz(2.6, 4.8) + -0.12), (0.0, -0.105, math.atan2(-2.6, -3.0)), col=S)
    rshot.place("KIT_pier_l", (6.0, 16.0, gz(6.0, 16.0) + -0.2), (0, 0, -0.2), col=S)
    rshot.place("KIT_pier_xl", (-4.0, 19.0, gz(-4.0, 19.0) + -0.3), (0, 0, 0.35), col=S)
    rshot.place("KIT_arch", (-10.5, 24.0, -0.4), (0, 0, 0.25), 1.9, col=S)
    rshot.place("KIT_lattice_b", (12.0, 12.0, gz(12.0, 12.0) + -0.3), (0.0, -0.18, 2.6), col=S)
    rshot.machine_props(S, [("lens_drum", (3.9, 3.6, gz(3.9, 3.6) + 0.0), (0.5, 0.0, 0.9), 0.74)])
    rshot.place("KIT_wall_a", (-4.6, -2.2, gz(-4.6, -2.2) + -0.05), (0, 0, 1.0), col=S)
    rshot.place("KIT_wall_c", (4.9, -1.2, gz(4.9, -1.2) + -0.05), (0, 0, -0.9), col=S)
    rshot.place("KIT_drums", (-5.5, 2.0, gz(-5.5, 2.0) + -0.1), (0, 0, 0.6), col=S)
    rshot.place("KIT_wall_b", (5.5, 8.0, gz(5.5, 8.0) + -0.1), (0, 0, -0.3), col=S)
    rdress.debris(S, [("drive_wheel", (-2.2, 4.4, gz(-2.2, 4.4) + 0.2), (1.25, 0.2, 0.3), 0.8),
                      ("valve_gauge", (3.2, -2.4, gz(3.2, -2.4) + 0.04), (1.5, 0.0, 1.2), 1.0),
                      ("chain_hook", (1.0, 3.25, 0.62), (1.45, 0.0, -0.4), 0.8)])
    rdress.hero(S, "ruins_capital", (-3.2, 3.1, gz(-3.2, 3.1) + 0.0), (0.25, 0.15, 1.9), 1.0, sink=0.15)
    rdress.hero(S, "ruins_porcelain_torso", (3.4, 1.2, gz(3.4, 1.2) + 0.0), (0.0, 1.5, 2.6), 0.9, sink=0.08)
    rshot.place("KIT_arch", (0.4, -16.0, gz(0.4, -16.0) - 0.4), (0, 0, 0.1), 1.0, col=S)
    rshot.place("KIT_pier_l", (-7.5, -12.0, gz(-7.5, -12.0) - 0.3), (0, 0, 0.3), col=S)
    rshot.place("KIT_pier_m", (6.0, -9.5, gz(6.0, -9.5) - 0.2), (0, 0, -0.2), col=S)
    rshot.place("KIT_wall_b", (-3.8, -8.5, gz(-3.8, -8.5) - 0.1), (0, 0, 0.3), col=S)
    rshot.place("KIT_wall_a", (3.6, -7.0, gz(3.6, -7.0) - 0.05), (0, 0, -0.2), col=S)
    rshot.place("KIT_lattice_b", (10.0, -14.0, gz(10.0, -14.0) - 0.3), (0.0, -0.2, 2.2), col=S)
    rshot.place("KIT_arcade", (-6.0, -38.0, gz(-6.0, -38.0) - 0.6), (0, 0, 0.12), 1.0, col=S)
    rdress.hero(S, "ruins_statue_head", (-5.0, -5.5, gz(-5.0, -5.5)), (0.1, 0.4, 0.9), 1.0, sink=0.3)
    rdress.ruin_field(S, gz, (0.0, 0.0), 9.0, 34.0, 26, seed=12)
    rdress.skyline(S, gz, [("KIT_pier_xl", -18.0, -48.0, 0.3, 2.0), ("KIT_pier_xl", 22.0, -62.0, -0.2, 2.4),
                           ("KIT_pier_l", -40.0, -30.0, 0.5, 1.8), ("KIT_arch", -30.0, -72.0, 0.2, 2.2),
                           ("KIT_pier_xl", 30.0, 45.0, 0.1, 2.0), ("KIT_arcade", 15.0, 75.0, -0.2, 1.0)])
    rdress.dress(S, ground, SHOT, k=1.0, green_k=1.3)
    for n in ("dress_ferns", "dress_saplings"):
        bpy.data.objects.remove(bpy.data.objects[n])
    rdress.air(S, (0.0, -3.0, 1.2), (6.0, 6.0, 2.6), SHOT, motes=1400, seeds=40, butterflies=5, bfly_center=(0.0, -1.0, 0.3), bfly_size=(9.0, 9.0, 1.2))
    rdress.far_birds(S, 3, (3.0, 30.0), 10.0, 15.0, SHOT, seed=2)

    rshot.scatter("scatter_rubble", ground, kit["KIT_rubble"], "scat_rubble", 0.2, 1, 0.25, 1.1, 0.3, 0.5, S)
    rshot.scatter("scatter_rubble_s", ground, kit["KIT_rubble"], "scat_rubble", 1.0, 2, 0.06, 0.22, 0.25, 0.8, S)
    rshot.scatter("scatter_scrap", ground, kit["KIT_scrap"], "scat_rubble", 0.05, 3, 0.7, 1.2, 0.02, 0.3, S)
    H = rshot.hidden_root()
    stones = rshot.ph_collection("namaqualand_stones_01", lod=2)
    if stones.name not in H.children:
        H.children.link(stones)
    rshot.scatter("scatter_pebbles", ground, stones, "scat_pebble", 6.0, 4, 0.25, 0.9, 0.2, 0.6, S)

    root, rig, has_motion = rshot.add_man(SHOT)
    reflection_fill(rig, S)
    if has_motion:
        plants = rshot.plants_from_rig(rig, SHOT)
        rshot.footprint_map(SHOT, plants, -1.0, -5.2, 0.8, -2.3)
    sc_ = bpy.context.scene
    f_keep = sc_.frame_current
    sc_.frame_set(TOUCH_F)
    tips = [rig.matrix_world @ rig.pose.bones[f"finger2-3.{s_}"].tail for s_ in "LR"]
    tip = min(tips, key=lambda p: abs(p.z - WATER_Z))
    sc_.frame_set(f_keep)
    rmat.set_touch(bpy.data.materials["SR_water"], (tip.x, tip.y))
    print(f"touch at {TOUCH_F}: fingertip ({tip.x:.3f}, {tip.y:.3f}, {tip.z:.3f})")
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    cams = rshot.cameras(SHOT, {"MAN": rig, "POOL": rshot.anchor("POOL", (0.03, -2.39, WATER_Z)),
                         "REFLECT": rshot.mirror_anchor("REFLECT", rig, "head", WATER_Z)}, fstop=2.0, clear_r=1.8)
    rshot.sightlines(SHOT, cams, (rig, "head"), keep=0.35, ground=ground)
    rshot.local_arc(world, SHOT, 3)
    rdress.wall_tops(S, SHOT, center=(0.0, 0.0), reach=30.0)
    rshot.meadow(ground, rig, clear_r=1.2, hero_r=(0.5, 0.9), sway=False, hero_static=True, under=6.0)
    rshot.cam_fill(SHOT, cams, energy=6.0)
    npx.set_display(SHOT, expo=0.9 * rlib.v2_at(SHOT, 2064)["expo"], fig_expo=0.4,
                    fig_expo_frames={},
                    local_contrast_frames=rshot.cut_frames(SHOT, {"B2-01": [1.5, 30]}))
    print("no_blur", rshot.no_blur_static())
    rlib.save(os.path.join(rlib.BL, f"shots/{SHOT}.blend"))
    print(f"{SHOT} OK motion={has_motion} plants={len(plants)}")


build()
