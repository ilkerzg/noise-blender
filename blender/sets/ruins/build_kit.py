import math
import os
import random
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Matrix, Vector

import kit
import rlib
import rmat
import rveg


IVY = {}


def obj(name, bd, col, mat, adaptive=True, pixel=1.0, ivy=None):
    ob = rlib.mesh_object(name, bd.finish(), col, mat)
    if ivy and IVY.get("leaves"):
        rveg.add_ivy(ob, IVY["leaves"], *ivy, seed=len(name) * 7 + sum(map(ord, name)) % 97)
    if adaptive and name.startswith("arch_"):
        rlib.adaptive(ob, pixel=pixel)
    return ob


def kcol(name, root):
    c = bpy.data.collections.new(name)
    root.children.link(c)
    return c


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    root = rlib.collection("KIT")
    far = rlib.collection("RUINS_FAR")
    M = dict(stone=rmat.mat_stone(), iron=rmat.mat_iron(), conc=rmat.mat_concrete(), sand=rmat.mat_sand())
    veg = bpy.data.collections.new("VEG")
    root.children.link(veg)
    rveg.build_kits(veg)
    IVY["leaves"] = rveg.ivy_leaves(veg)

    c = kcol("KIT_arch", root)
    rnd = random.Random(11)
    bd = kit.Builder()
    kit.ashlar_pier(bd, 0.55, 0.55, 5.2, rnd, base=Matrix.Translation((-2.6, 0, 0)), broken=False,
                    top=lambda x, y: 5.2)
    obj("arch_pier_L", bd, c, M["stone"], ivy=(1100, 3.5, 1.2))
    bd = kit.Builder()
    kit.ashlar_pier(bd, 0.55, 0.55, 4.2, rnd, base=Matrix.Translation((2.6, 0, 0)),
                    top=kit.jagged_top(4.15, 0.55, 0.25, 3.3))
    obj("arch_pier_R", bd, c, M["stone"], ivy=(1100, 2.5, 1.5))
    bd = kit.Builder()
    kit.arch_ring(bd, rnd, R=2.4, T=0.88, depth=0.55, n=17, base=Matrix.Translation((0, 0, 5.2)),
                  keep=lambda a: a > 1.42,
                  break_fn=lambda a: ((Vector((2.4 * math.cos(a) + 0.15, 0, 2.4 * math.sin(a) + 0.4))),
                                      Vector((0.9, 0.15, -0.35)).normalized()) if a < 1.42 + math.pi / 17 else None)
    for (x, y, z, rz, ry, s) in ((3.6, 1.6, 0.12, 0.5, 0.25, 0.9), (1.9, 2.9, 0.05, -0.8, 0.4, 0.7),
                                 (4.4, -1.2, 0.0, 1.1, 0.0, 0.6), (5.2, 2.4, -0.05, 2.0, 0.3, 0.75),
                                 (2.9, 4.1, -0.1, 0.3, -0.5, 0.55)):
        Mf = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(ry, 4, "X")
        kit.rubble_chunk(bd, rnd, size=s, M=Mf)
    obj("arch_ring", bd, c, M["stone"], ivy=(900, 0.6, 1.8))
    bd = kit.Builder()
    for sx, sy, hx, hy in ((0, -1, 0.61, 0.012), (0, 1, 0.61, 0.012), (-1, 0, 0.012, 0.61), (1, 0, 0.012, 0.61)):
        kit.Builder.box(bd, Matrix.Translation((-2.6 + sx * 0.6, sy * 0.6, 5.0)), hx, hy, 0.16, rnd, 0.0, 0.004, 1)
    for i in range(24):
        u = -0.55 + 1.1 * (i + 0.5) / 24
        for dz in (-0.09, 0.09):
            bd.rivet(Vector((-2.6 + u, -0.615, 5.0 + dz)), Vector((0, -1, 0)))
            bd.rivet(Vector((-2.6 + u, 0.615, 5.0 + dz)), Vector((0, 1, 0)))
            bd.rivet(Vector((-2.6 - 0.615, u, 5.0 + dz)), Vector((-1, 0, 0)))
            bd.rivet(Vector((-2.6 + 0.615, u, 5.0 + dz)), Vector((1, 0, 0)))
    p0, p1 = Vector((0.15, 0.3, 7.99)), Vector((0.55, 0.35, 6.8))
    d = p1 - p0
    bd.cyl(Matrix.Translation((p0 + p1) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4(), 0.035, d.length, 10)
    obj("arch_iron", bd, c, M["iron"])

    for name, w, h, seed in (("s", 0.65, 4.2, 4), ("m", 0.7, 5.4, 8), ("l", 1.1, 10.0, 5), ("xl", 1.2, 14.0, 7)):
        c = kcol(f"KIT_pier_{name}", root)
        rnd = random.Random(100 + seed)
        bd = kit.Builder()
        kit.ashlar_pier(bd, w, w, h, rnd, course=0.45 if w < 1 else 0.55, top=kit.jagged_top(h, 0.6 * w / 0.7, 0.3, seed))
        obj(f"pier_{name}", bd, c, M["stone"], ivy=(900, 3.0 if h < 6 else 5.0, 2.0))

    for name, L, d, h, seed in (("a", 2.2, 0.3, 1.4, 1), ("b", 3.2, 0.35, 2.6, 2), ("c", 1.4, 0.3, 0.9, 3)):
        c = kcol(f"KIT_wall_{name}", root)
        rnd = random.Random(150 + seed)
        bd = kit.Builder()
        kit.ashlar_pier(bd, L, d, h, rnd, course=0.36, plinth=False,
                        top=lambda x, y, h=h, L=L, sd=seed: h * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(x / L * 2.3 + sd))) - 0.25 * abs(math.sin(x * 3.1 + sd)))
        obj(f"wall_{name}", bd, c, M["stone"], ivy=(1000, 1.2, 0.8))
    c = kcol("KIT_drums", root)
    rnd = random.Random(170)
    bd = kit.Builder()
    for i, (x, y, z, rz) in enumerate(((0, 0, 0.36, 0.1), (1.05, 0.12, 0.33, 0.25), (2.3, 0.4, 0.3, 0.5))):
        Mc = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")
        vs = bd.cyl(Mc, 0.4, 0.92, 28, blk=rnd.random())
        bd.cut(vs, Mc @ Vector((0.25, 0.2, 0.4)), Mc.to_3x3() @ Vector((0.5, 0.4, 0.8)).normalized(), 0.04, i * 5.0)
    obj("drums", bd, c, M["stone"], ivy=(600, 0.5, 0.6))

    c = kcol("KIT_arcade", root)
    BAY, PW, PD, IMP, R, TOP = 11.0, 1.25, 1.5, 10.5, 4.25, 17.0
    rnd = random.Random(31)
    hk = lambda k: (math.sin(k * 12.9898 + 3.7 * 78.233) * 43758.5453) % 1.0
    ph = {}
    for k in range(-5, 5):
        end = k in (-5, 4)
        h = 4 + 5 * hk(k) if end else (6 + 6 * hk(k) if hk(k) < 0.25 else TOP)
        ph[k] = h
        bd = kit.Builder()
        kit.ashlar_pier(bd, PW, PD, h, rnd, course=0.6, base=Matrix.Translation((k * BAY, 0, 0)),
                        top=kit.jagged_top(h + (0.4 if h >= TOP else 0), 0.8, 0.15, k), bevel=0.025, joint=0.012)
        obj(f"arcade_pier_{k + 5}", bd, c, M["stone"], pixel=2.0, ivy=(110, 6.0, 3.0))
    for j in range(-5, 4):
        hj = (math.sin(j * 12.9898 + 9.1 * 78.233) * 43758.5453) % 1.0
        brk = hj < 0.3 or ph[j] < TOP or ph[j + 1] < TOP or j in (-5, 3)
        xc = (j + 0.5) * BAY
        bd = kit.Builder()
        gapc, gapw = (math.pi / 2 + (hj - 0.5) * 0.8, 0.35 + 0.6 * hj) if brk else (0, -1)
        kit.arch_ring(bd, rnd, R=R, T=0.95, depth=PD * 0.9, n=23, base=Matrix.Translation((xc, 0, IMP)),
                      keep=lambda a, g=gapc, w=gapw: abs(a - g) > w, bevel=0.025, joint=0.012)
        zc = IMP
        crs = 0
        while zc < TOP - 0.1:
            ch = 0.6
            x = xc - BAY / 2 + (0.0 if crs % 2 else 0.45)
            while x < xc + BAY / 2 - 0.05:
                bl = min(rnd.uniform(0.8, 1.3), xc + BAY / 2 - x)
                cx, cz = x + bl / 2, zc + ch / 2
                rr = math.hypot(cx - xc, cz - IMP)
                topz = TOP - 1.4 * max(0.0, math.sin(cx * 0.17 * 3.1 + 2.0)) * 0.8
                gx = xc + (R + 0.5) * math.cos(gapc)
                half = (R + 0.5) * math.sin(gapw) + 0.4 + 0.35 * (cz - IMP)
                in_gap = brk and abs(cx - gx) < half
                if rr > R + 1.0 and cz < topz and not in_gap:
                    vs, fs = bd.box(Matrix.Translation((cx, 0, cz)), bl / 2 - 0.012, PD * 0.9, ch / 2 - 0.012, rnd,
                                    0.008, 0.025)
                    if cz + ch / 2 > topz:
                        bd.cut(vs, Vector((cx, 0, topz)), Vector((rnd.uniform(-.4, .4), 0.1, 1)).normalized(), 0.05,
                               rnd.random() * 40)
                x += bl
            zc += ch
            crs += 1
        obj(f"arcade_bay_{j + 5}", bd, c, M["stone"], pixel=2.0, ivy=(90, 2.0, 4.0))
        if brk:
            bd = kit.Builder()
            for i in range(14):
                s = rnd.uniform(0.35, 0.8)
                Mf = Matrix.Translation((xc + rnd.uniform(-5, 5), rnd.uniform(-5, 5), rnd.uniform(-0.2, 0.1) + s * 0.3)) @ \
                    Matrix.Rotation(rnd.uniform(0, 6.3), 4, "Z") @ Matrix.Rotation(rnd.uniform(-.5, .5), 4, "X")
                kit.rubble_chunk(bd, rnd, size=s, M=Mf)
            obj(f"arcade_fall_{j + 5}", bd, c, M["stone"], pixel=2.0)

    for name, L, H, W, seed in (("a", 6.5, 0.7, 0.55, 1), ("b", 13.0, 1.1, 0.9, 2), ("c", 5.0, 0.6, 0.5, 3),
                                ("d", 4.5, 0.5, 0.4, 4), ("e", 7.5, 0.8, 0.5, 5)):
        c = kcol(f"KIT_lattice_{name}", root)
        bd = kit.Builder()
        kit.lattice_girder(bd, random.Random(200 + seed), L=L, H=H, W=W)
        obj(f"lattice_{name}", bd, c, M["iron"], adaptive=False)
    for name, L, H, B, seed in (("a", 4.2, 0.34, 0.2, 1), ("b", 4.6, 0.38, 0.22, 2), ("c", 3.0, 0.3, 0.2, 3),
                                ("d", 2.95, 0.3, 0.2, 4)):
        c = kcol(f"KIT_ibeam_{name}", root)
        bd = kit.Builder()
        kit.ibeam(bd, random.Random(300 + seed), L=L, H=H, B=B)
        obj(f"ibeam_{name}", bd, c, M["iron"], adaptive=False)

    c = kcol("KIT_rubble", root)
    for i in range(16):
        rnd = random.Random(400 + i)
        bd = kit.Builder()
        kit.rubble_chunk(bd, rnd, size=0.5, kind="flag" if i % 5 == 4 else "ashlar")
        ob = obj(f"rubble_{i:02d}", bd, c, M["stone"], pixel=1.5)
    c2 = kcol("KIT_scrap", root)
    for i in range(6):
        rnd = random.Random(500 + i)
        bd = kit.Builder()
        kit.iron_scrap(bd, rnd)
        obj(f"scrap_{i}", bd, c2, M["iron"], adaptive=False)

    c = kcol("KIT_basin", root)
    rnd = random.Random(600)
    bd = kit.Builder()
    from mathutils import noise as mn

    def chip(a):
        v = mn.noise(Vector((math.cos(a) * 1.7, math.sin(a) * 1.7, 0.3))) * 0.5 + 0.5
        return 0.14 * max(0.0, (v - 0.55) / 0.3)
    kit.basin(bd, rnd, crack_a=math.pi - 1.9, chip=chip)
    obj("basin", bd, c, M["conc"])
    bd = kit.Builder()
    for a in (math.pi - 1.9 - 0.02, math.pi - 1.9 + 0.02):
        for z in (-0.45, -0.2, 0.0):
            for r in (2.55, 2.75):
                p = Vector((r * math.cos(a), r * math.sin(a), z))
                tng = Vector((-math.sin(a), math.cos(a), 0)) * (-1 if a < math.pi - 1.9 else 1)
                q = p + tng * rnd.uniform(0.03, 0.12) + Vector((0, 0, rnd.uniform(-0.03, 0.06)))
                d = q - p
                bd.cyl(Matrix.Translation((p + q) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4(), 0.006,
                       d.length, 8)
    obj("basin_rebar", bd, c, M["iron"], adaptive=False)

    c = kcol("KIT_lensring", root)
    bd = kit.Builder()
    bm = bd.bm
    nU, nV = 96, 14
    vs = []
    for i in range(nU):
        a = 2 * math.pi * i / nU
        row = []
        for j in range(nV):
            b = 2 * math.pi * j / nV
            r = 0.8 + 0.09 * math.cos(b)
            row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), 0.09 * math.sin(b))))
        vs.append(row)
    for i in range(nU):
        for j in range(nV):
            f = bm.faces.new((vs[i][j], vs[(i + 1) % nU][j], vs[(i + 1) % nU][(j + 1) % nV], vs[i][(j + 1) % nV]))
            f[bd.blk] = 0.5
    for k in range(20):
        a = 2 * math.pi * k / 20
        bd.cyl(Matrix.Translation((0.8 * math.cos(a), 0.8 * math.sin(a), 0.1)), 0.022, 0.04, 6)
    obj("lensring", bd, c, M["iron"], adaptive=False)

    def far_kit(src):
        fname = f"{src}_far"
        if fname in bpy.data.collections:
            return bpy.data.collections[fname]
        fc = bpy.data.collections.new(fname)
        root.children.link(fc)
        for o in bpy.data.collections[src].all_objects:
            c = bpy.data.objects.new(o.name + "_far", o.data)
            c.matrix_world = o.matrix_world.copy()
            fc.objects.link(c)
            for slot in c.material_slots:
                m = slot.material
                if m is None:
                    continue
                slot.link = "OBJECT"
                slot.material = bump_only(m)
        return fc

    def bump_only(m):
        fm = bpy.data.materials.get(m.name + "_far")
        if fm is None:
            fm = m.copy()
            fm.name = m.name + "_far"
            fm.displacement_method = "BUMP"
        return fm

    def far_inst(name, src, loc, rz=0.0, s=1.0):
        fc = bpy.data.collections.new(f"RUINS_FAR_{name}")
        far.children.link(fc)
        e = bpy.data.objects.new(f"far_{name}", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = far_kit(src) if not name.startswith("B1SET") else bpy.data.collections[src]
        e.location = loc
        e.rotation_euler = (0, 0, rz)
        e.scale = (s, s, s)
        fc.objects.link(e)
    far_inst("ARCH1", "KIT_arch", (2.5, 92.0, 0.0), 0.0, 1.0)
    far_inst("ARCH2", "KIT_arch", (-50.0, 182.0, 0.0), 0.1, 2.4)
    far_inst("ARCADE", "KIT_arcade", (-4.0, 134.0, 0.0), 0.06, 1.0)
    far_inst("GIRDER", "KIT_lattice_e", (-9.0 - 3.75 * math.cos(0.7), 108.0 - 3.75 * math.sin(0.7), 0.3), 0.7, 1.0)
    far_inst("PIER", "KIT_pier_m", (8.0, 112.0, 0.0), -0.2, 1.4)

    rf = random.Random(77)
    for i, (x, y, rz, s) in enumerate(((-4.0, 200.0, math.pi / 2 + 0.03, 1.0), (-1.0, 300.0, -math.pi / 2 + 0.02, 1.05),
                                       (2.0, 405.0, math.pi / 2 - 0.02, 1.1), (44.0, 230.0, -math.pi / 2, 1.15),
                                       (47.0, 335.0, math.pi / 2 + 0.04, 1.2), (52.0, 445.0, -math.pi / 2, 1.25))):
        far_inst(f"GALLERY_{i}", "KIT_arcade", (x, y, 0.0), rz, s)
    for i, (x, y, s, rz) in enumerate(((-70.0, 520.0, 2.4, 0.3), (-20.0, 610.0, 3.0, 1.1), (90.0, 560.0, 2.6, 2.0),
                                       (-130.0, 680.0, 3.1, 0.7), (150.0, 650.0, 2.8, 2.6))):
        far_inst(f"TOWER_{i}", "KIT_pier_xl", (x, y, 0.0), rz, s)
        side = (math.cos(rz) * 1.25 * s, math.sin(rz) * 1.25 * s)
        far_inst(f"TOWER_{i}_LENS", "KIT_lensring", (x + side[0], y + side[1], 14.0 * s * 0.58), rz, 2.2 * s)
        bpy.data.objects[f"far_TOWER_{i}_LENS"].rotation_euler = (1.25, 0.35, rz)
        far_inst(f"TOWER_{i}_FALLEN", "KIT_pier_l", (x - 2.5 * s, y + 3.0 * s, 0.0), rz + 1.4, 0.9 * s)
        bpy.data.objects[f"far_TOWER_{i}_FALLEN"].rotation_euler = (math.pi / 2 - 0.15, 0.0, rz + 1.4)
        far_inst(f"TOWER_{i}_GIRDER", "KIT_lattice_b", (x - 1.5 * s, y + 1.0 * s, 0.0), rz + 0.8, 1.4 * s)
    pieces = ["KIT_lattice_b", "KIT_lattice_e", "KIT_ibeam_b", "KIT_drums", "KIT_wall_b", "KIT_pier_s", "KIT_pier_l",
              "KIT_wall_a", "KIT_lensring"]
    for i in range(40):
        x, y = rf.uniform(-120, 120), rf.uniform(100, 320)
        if abs(x + 4) < 8 and 120 < y < 150:
            continue
        k = rf.choice(pieces)
        s = rf.uniform(1.0, 2.2) if not k.startswith("KIT_lensring") else rf.uniform(2.0, 3.0)
        far_inst(f"DEBRIS_{i:02d}", k, (x, y, 0.0), rf.uniform(0, 6.28), s)
    for i in range(24):
        x, y = rf.uniform(-150, 150), rf.uniform(100, 380)
        far_inst(f"MOUND_{i:02d}", "KIT_rubble", (x, y, 0.0), rf.uniform(0, 6.28), rf.uniform(4.0, 9.0))
    for i, (k, x, y, rz) in enumerate((("KIT_wall_b", -2.6, -6.2, 0.12), ("KIT_drums", 2.2, -7.4, 1.2), ("KIT_wall_a", 5.3, -3.2, 1.35),
                                       ("KIT_wall_c", -5.6, 2.4, -0.4), ("KIT_pier_m", 6.5, 6.0, 0.3), ("KIT_pier_s", -7.2, 8.2, -0.2),
                                       ("KIT_wall_b", 1.5, 12.5, -0.08), ("KIT_pier_l", -11.0, 16.0, 0.4), ("KIT_pier_xl", 12.0, 22.0, -0.3),
                                       ("KIT_lattice_a", -6.8, 4.8, math.atan2(-4.8, 4.2)), ("KIT_ibeam_a", 4.8, -5.0, 0.35 + math.pi),
                                       ("KIT_lattice_d", 7.5, -1.5, 2.2))):
        far_inst(f"B1SET_{i:02d}", k, (2.5 + x, 92.0 + y, 0.0), rz, 1.0)

    vl = bpy.context.view_layer
    for lc in vl.layer_collection.children:
        lc.exclude = False
    rlib.save(rlib.KIT_BLEND)
    print("KIT OK", sorted(c.name for c in bpy.data.collections))


build()
