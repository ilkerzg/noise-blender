import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import machkit as mk
import noise_assets as na

TAU = mk.TAU
OUT = HERE


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.engine = "CYCLES"


def M(name, **kw):
    return na.material(name, **kw)


def finish(name, objs, notes, extra=None):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    col.asset_mark()
    col.asset_data.description = notes
    path = OUT / f"{name}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type == "MESH":
            ev = o.evaluated_get(dg)
            m = ev.to_mesh()
            m.calc_loop_triangles()
            tris += len(m.loop_triangles)
            ev.to_mesh_clear()
    e = {"id": name, "kind": "prop/machine", "file": na.rel(path), "source": "script-modelled (build_machines.py)",
         "endpoint": None, "request_id": None, "prompt": None, "licence": "own work; CC0 textures",
         "notes": notes, "collection": name, "objects": [o.name for o in objs], "tris": tris}
    e.update(extra or {})
    na.library_add(e)
    print(f"[machines] {name}: {len(objs)} objects, {tris} tris -> {path}")


def blade_outline(rho=.78, phi0=math.radians(152), span=math.radians(118), w0=.30, w1=.09, n=48):
    left, right = [], []
    for k in range(n + 1):
        s = k / n
        a = phi0 + s * span
        c = Vector((rho * (math.sin(a) - math.sin(phi0)), -rho * (math.cos(a) - math.cos(phi0))))
        t = Vector((math.cos(a), math.sin(a)))
        nn = Vector((-t.y, t.x))
        w = (w0 + (w1 - w0) * s) * .5
        left.append(c + nn * w)
        right.append(c - nn * w)
    tip = [left[-1].lerp(right[-1], .5) + (Vector((math.cos(phi0 + span), math.sin(phi0 + span))) *
           (w1 * .5) * math.sin(math.pi * k / 8)) + (left[-1] - right[-1]) * .5 * math.cos(math.pi * k / 8)
           for k in range(1, 8)]
    heel = [Vector((math.cos(phi0), math.sin(phi0))) * (-w0 * .5) * math.sin(math.pi * k / 8) +
            (right[0] - left[0]) * .5 * math.cos(math.pi * k / 8) for k in range(1, 8)]
    pts = left + tip + right[::-1] + heel
    return [(p.x, p.y) for p in pts]


def min_r(outline, hinge, psi):
    c, s = math.cos(psi), math.sin(psi)
    best = 9.0
    n = len(outline)
    pts = [Vector((hinge.x + c * x - s * y, hinge.y + s * x + c * y)) for x, y in outline]
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        ab = b - a
        t = max(0.0, min(1.0, -a.dot(ab) / max(ab.length_squared, 1e-12)))
        best = min(best, (a + ab * t).length)
    inside = False
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if (a.y > 0) != (b.y > 0) and 0 < a.x + (b.x - a.x) * (-a.y) / (b.y - a.y):
            inside = not inside
    return 0.0 if inside else best


def build_lens_drum():
    reset()
    brass, iron, paint = M("brass_worn"), M("cast_iron"), M("cast_iron_painted")
    glass = M("glass_clear")
    iris_m = na.pbr_material("iris_blued_steel", na.fetch("acg:Metal052C")["maps"], mapping="box", scale=.5,
                             tint=(.1, .105, .12), rough=(.7, .05), wear=0.0, dirt=.3)
    hose = mk.rubber()
    AX = mk.frame_axis("-Y")
    objs = []
    h = mk.Part("lens_drum.housing")
    h.tube(1.22, .94, -.48, .28, brass, 160, AX)
    for zb in (-.36, -.02, .22):
        h.tube(1.245, 1.2, zb - .035, zb + .035, brass, 160, AX)
    h.torus(1.05, .1, brass, 160, 20, Matrix.Translation((0, -.30, 0)) @ AX)
    h.tube(1.22, .92, .26, .30, brass, 160, AX)
    for p, n, a in mk.ring_points(1.17, 24, .31, math.pi / 24, AX):
        h.hexbolt(p, Vector((0, -1, 0)), .07, iron)
    for zb in (-.36, -.02, .22):
        for p, n, a in mk.ring_points(1.245, 48, zb, 0, AX):
            h.rivet(p, n, .016, brass)
    h.tube(.92, .80, -.48, .26, iron, 120, AX)
    h.cyl(.93, -.22, -.18, iron, 120, AX)
    h.lathe([(0, -.43), (.86, -.43), (.86, -.47), (.78, -.47), (.78, -1.07), (.74, -1.10), (0, -1.10)],
            brass, 128, AX)
    h.tube(.9, .5, -.5, -.43, iron, 128, AX)
    for p, n, a in mk.ring_points(.86, 16, -.5, 0, AX):
        h.hexbolt(p + Vector((0, .0, 0)), Vector((0, 1, 0)), .05, iron)
    h.lathe([(0, -.95), (.42, -.95), (.42, -1.33), (.39, -1.35), (0, -1.35)], brass, 96, AX)
    for p, n, a in mk.ring_points(.42, 24, -1.1, 0, AX):
        h.rivet(p, n, .012, brass)
    h.box((.22, .16, .3), iron, Matrix.Translation((0, 1.2, .55)))
    h.sweep([(0, 1.2, .7), (0, 1.25, .95), (.1, 1.1, 1.4), (.25, .8, 1.9)], .03, hose)
    h.box((.42, .006, .16), paint, Matrix.Translation((0, .1, -1.245)) @ Matrix.Rotation(0, 4, "Z"))
    housing = h.obj(bevel=.005)
    housing["aperture"] = .5
    housing.id_properties_ui("aperture").update(min=0.0, max=1.2, soft_min=0, soft_max=1,
                                                description="iris: 0 closed .. 1 open (v2 gAperture .1-.56)")
    objs.append(housing)
    d = mk.Part("lens_drum.dome")
    R, C, rim = 2.45, 2.2, .98
    prof = [(0, 0.0), (rim, 0.0), (rim, C - math.sqrt(R * R - rim * rim))]
    for k in range(1, 33):
        r = rim * (1 - k / 32)
        prof.append((r, C - math.sqrt(R * R - r * r)))
    d.lathe(prof, glass, 128, Matrix.Translation((0, -.02, 0)) @ AX)
    d.torus(.975, .022, brass, 128, 12, Matrix.Translation((0, -.075, 0)) @ AX)
    dome = d.obj(bevel=0)
    objs.append(dome)
    Rh = .97
    outline = blade_outline()
    psis = [math.radians(a) for a in range(-180, 181)]
    rs = [min_r(outline, Vector((Rh, 0)), p) for p in psis]
    closed = min((p for p, r in zip(psis, rs) if r < .02), key=lambda p: abs(p), default=0.0)
    step = math.radians(.25)
    sgn = 1 if min_r(outline, Vector((Rh, 0)), closed + .1) > min_r(outline, Vector((Rh, 0)), closed - .1) else -1
    p = closed
    while min_r(outline, Vector((Rh, 0)), p) < .58 and abs(p - closed) < math.pi:
        p += sgn * step
    opened = p
    for i in range(9):
        th = TAU * i / 9
        bp = mk.Part(f"lens_drum.iris_{i:02d}")
        bp.extrude2d(outline, -.003, .003, iris_m)
        ob = bp.obj(bevel=.0015, bevel_segs=2)
        ob.rotation_mode = "ZXY"
        ob.location = (Rh * math.cos(th), -.06 + .0075 * i, Rh * math.sin(th))
        ob.rotation_euler = (math.radians(90), 0, th + closed)
        fc = ob.driver_add("rotation_euler", 2)
        fc.driver.type = "SCRIPTED"
        v = fc.driver.variables.new()
        v.name = "ap"
        v.targets[0].id = housing
        v.targets[0].data_path = '["aperture"]'
        fc.driver.expression = f"{th + closed:.6f} + {opened - closed:.6f} * ap"
        ob.parent = housing
        objs.append(ob)
    y = mk.Part("lens_drum.yoke")
    for sx in (-1, 1):
        y.cyl(.2, 0, .16, paint, 48, Matrix.Translation((sx * 1.19, .05, 0)) @ mk.frame_axis("X" if sx > 0 else "-X"))
        y.cyl(.12, .14, .22, iron, 32, Matrix.Translation((sx * 1.19, .05, 0)) @ mk.frame_axis("X" if sx > 0 else "-X"))
        y.box((.14, .32, 1.7), paint, Matrix.Translation((sx * 1.38, .05, .75)))
        for zz in (.12, .55, .98, 1.4):
            for yy in (-.08, .18):
                y.rivet((sx * 1.45, yy, zz), (sx, 0, 0), .014, paint)
    y.box((2.9, .36, .24), paint, Matrix.Translation((0, .05, 1.62)))
    for k in range(12):
        y.rivet((-1.3 + k * 2.6 / 11, -.13, 1.62), (0, -1, 0), .014, paint)
    yoke = y.obj(bevel=.006)
    objs.append(yoke)
    a = mk.Part("lens_drum.arm")
    k1, k2, k3 = Vector((0, .05, 1.75)), Vector((.75, .35, 2.6)), Vector((.25, .2, 3.7))
    a.sphere(.2, paint, Matrix.Translation(k1))
    a.cyl(.13, 0, (k2 - k1).length, paint, 32, mk.look_along(k1, k2))
    a.cyl(.12, 0, (k3 - k2).length, paint, 32, mk.look_along(k2, k3))
    a.sphere(.2, paint, Matrix.Translation(k2))
    a.cyl(.26, -.09, .09, iron, 48, Matrix.Translation(k2) @ mk.frame_axis("Y"))
    a.sphere(.2, paint, Matrix.Translation(k3))
    bx = Matrix.Translation((.25, .2, 0))
    a.cyl(.3, 4.0, 7.2, paint, 64, bx)
    zc = 4.2
    while zc < 7.1:
        a.cyl(.36, zc - .045, zc + .045, iron, 64, bx)
        for p, n, _ in mk.ring_points(.36, 12, zc, 0, bx):
            a.hexbolt(p, n, .03, iron, washer=False)
        zc += .55
    a.cyl(.11, 3.62, 4.0, brass, 32, bx)
    a.box((.7, .5, .06), iron, Matrix.Translation((.25, .2, 7.23)))
    for sgn in (1, -1):
        pts = []
        for k in range(25):
            t = k / 24
            z = 5.0 + 2.8 * t
            x = .25 + sgn * (.38 + .9 * math.sin(t * math.pi) * (1 + .3 * sgn))
            yv = .2 - .35 * math.sin(t * math.pi)
            pts.append((x, yv, z))
        a.sweep(pts, .07, hose, 16)
    arm = a.obj(bevel=.006)
    objs.append(arm)
    finish("lens_drum", objs, "The machine's lens: brass drum Ø2.44 m, bezel with 24 bolts, back cans, plano-convex "
           "glass dome, 9 iris blades (driver: lens_drum.housing['aperture'] 0 closed .. 1 open = r .58 m), "
           "yoke, jointed arm with hydraulic barrel and hoses. Origin at the drum centre, front -Y; the arm reaches "
           "z 7.25 (the girder).",
           {"parts": {"housing": "brass drum, bezel, bolts, cans", "dome": "glass", "iris_00..08": "blades, origin "
                      "at hinge, rotation_mode ZXY, local Z = lens axis", "yoke": "pivots+arms+crossbar",
                      "arm": "knuckle, links, barrel, hoses"},
            "aperture": {"closed_rad": closed, "open_rad": opened}})


def build_stamp_press():
    reset()
    paint, iron, rust = M("riveted_iron_painted"), M("cast_iron"), M("rust_streaks")
    brass = M("brass_worn")
    hose = mk.rubber()
    f = mk.Part("stamp_press.frame")
    for sx in (-1, 1):
        f.box((.32, .6, 5.3), paint, Matrix.Translation((sx * 1.05, 0, 2.65)))
        f.box((.6, .9, .08), iron, Matrix.Translation((sx * 1.05, 0, .04)))
        for yy in (-.36, .36):
            for xx in (-.2, .2):
                f.hexbolt((sx * 1.05 + xx, yy, .08), (0, 0, 1), .05, iron)
        for zz in [.4 + .3 * k for k in range(16)]:
            for yy in (-.22, .22):
                f.rivet((sx * (1.05 + .16), yy, zz), (sx, 0, 0), .016, paint)
        f.box((.2, .66, .06), paint, Matrix.Translation((sx * 1.05, 0, 1.3)))
    f.box((2.7, 1.1, 1.1), paint, Matrix.Translation((0, 0, 5.35)))
    f.box((2.84, 1.2, .16), iron, Matrix.Translation((0, 0, 5.35)))
    for sx in (-1, 1):
        for zz in (5.0, 5.7):
            for k in range(6):
                f.rivet((sx * 1.36, -.5 + k * .2, zz), (sx, 0, 0), .022, paint)
    for zz in (4.95, 5.75):
        for k in range(13):
            f.rivet((-1.2 + k * .2, -.56, zz), (0, -1, 0), .022, paint)
    f.cyl(.38, 5.9, 7.3, rust, 64)
    for zc in (6.1, 6.6, 7.1):
        f.cyl(.43, zc - .05, zc + .05, iron, 64)
        for p, n, _ in mk.ring_points(.43, 16, zc):
            f.hexbolt(p, n, .035, iron, washer=False)
    for sx in (-1, 1):
        bm_ = Matrix.Translation((sx * .82, -.42, 0))
        f.cyl(.13, 4.0, 5.1, rust, 32, bm_)
        f.cyl(.17, 4.0, 4.1, iron, 32, bm_)
        f.cyl(.17, 5.0, 5.1, iron, 32, bm_)
        f.sweep([(sx * .82, -.42, 5.1), (sx * .9, -.6, 5.5), (sx * 1.1, -.7, 6.4), (sx * 1.2, -.5, 7.6)], .045, hose)
    frame = f.obj(bevel=.008)
    r = mk.Part("stamp_press.rod")
    r.cyl(.14, -1.4, 0, brass, 48)
    r.cyl(.2, -1.45, -1.3, iron, 48)
    rod = r.obj(bevel=.004)
    rod.location = (0, 0, 4.82)
    ram = mk.Part("stamp_press.ram")
    ram.box((1.24, .9, .34), paint, Matrix.Translation((0, 0, -.17)))
    ram.box((1.3, .96, .06), iron, Matrix.Translation((0, 0, -.37)))
    for k in range(7):
        for yy in (-.47,):
            ram.rivet((-.54 + k * .18, yy, -.17), (0, -1, 0), .018, paint)
    ramo = ram.obj(bevel=.006)
    ramo.location = (0, 0, 3.47)
    ramo.parent = rod
    ramo.matrix_parent_inverse = rod.matrix_world.inverted()
    finish("stamp_press", [frame, rod, ramo],
           "The hall's overhead stamp press (2.84 m wide, 7.3 m tall, straddles a 1.9 m belt). stamp_press.rod "
           "(origin at its top, z 4.82) carries stamp_press.ram (child): animate rod location z (rest 0 offset; "
           "the v2 ramDrop moves the head ~.6 m down).")


def build_stamp_arm():
    reset()
    paint, iron, brass = M("cast_iron_painted"), M("cast_iron"), M("brass_worn")
    p = mk.Part("stamp_arm.post")
    p.box((.14, .18, 3.0), paint, Matrix.Translation((0, 0, 1.5)))
    p.box((.4, .4, .12), iron, Matrix.Translation((0, 0, .06)))
    for xx in (-.14, .14):
        for yy in (-.14, .14):
            p.hexbolt((xx, yy, .12), (0, 0, 1), .04, iron)
    for k in range(13):
        p.rivet((0, -.09, .2 + .22 * k), (0, -1, 0), .02, paint)
        p.rivet((0, .09, .2 + .22 * k), (0, 1, 0), .02, paint)
    p.cyl(.13, -.15, .15, iron, 48, Matrix.Translation((0, 0, 3.0)) @ mk.frame_axis("Y"))
    p.cyl(.06, -.2, .2, brass, 24, Matrix.Translation((0, 0, 3.0)) @ mk.frame_axis("Y"))
    p.cyl(.055, 0, .05, iron, 24, Matrix.Translation((0, 0, 2.05)) @ mk.frame_axis("X"))
    post = p.obj(bevel=.005)
    a = mk.Part("stamp_arm.arm")
    a.box((.13, .14, .925), paint, Matrix.Translation((0, 0, .4625)))
    a.box((.6, .54, .24), paint, Matrix.Translation((0, 0, .925 + .02)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    a.box((.44, .40, .06), iron, Matrix.Translation((-.14 - .03, 0, .945)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    for k in range(5):
        for yy in (-.2, .2):
            a.rivet((.12, yy, .945 - .3 + .15 * k), (1, 0, 0), .025, paint)
    a.cyl(.03, -.03, .03, iron, 16, Matrix.Translation((0, 0, .45)) @ mk.frame_axis("X"))
    arm = a.obj(bevel=.006)
    arm.location = (0, 0, 3.0)
    arm.rotation_mode = "XYZ"
    lug_post = bpy.data.objects.new("stamp_arm.lug_post", None)
    lug_post.location = (0, 0, 2.05)
    lug_arm = bpy.data.objects.new("stamp_arm.lug_arm", None)
    lug_arm.parent = arm
    lug_arm.location = (0, 0, .45)
    for e in (lug_post, lug_arm):
        e.empty_display_size = .05
        bpy.context.scene.collection.objects.link(e)
    b = mk.Part("stamp_arm.piston_barrel")
    b.cyl(.055, 0, .5, M("rust_streaks"), 24)
    b.cyl(.07, .44, .5, iron, 24)
    barrel = b.obj(bevel=.003)
    barrel.location = lug_post.location
    c = barrel.constraints.new("DAMPED_TRACK")
    c.target, c.track_axis = lug_arm, "TRACK_Z"
    r = mk.Part("stamp_arm.piston_rod")
    r.cyl(.025, 0, .55, brass, 16)
    rod = r.obj(bevel=.002)
    rod.parent = arm
    rod.location = (0, 0, .45)
    c = rod.constraints.new("DAMPED_TRACK")
    c.target, c.track_axis = lug_post, "TRACK_Z"
    finish("stamp_arm", [post, arm, barrel, rod, lug_post, lug_arm],
           "The station's side stamp arm: post 3 m, arm (origin at the pivot, z 3.0) swings about its local Y: "
           "rotation_euler.y 0 = straight up, the v2 swing goes 0 -> +123.5 deg (mix(90,-33.5) about z in v2) to "
           "land the slab on the shape; the piston barrel/rod track each other (Damped Track).")


def build_stamp_head():
    reset()
    rust, iron = M("rusted_iron"), M("rust_heavy")
    h = mk.Part("stamp_head.block")
    h.box((1.4, 1.1, .9), rust, Matrix.Translation((0, 0, .45)))
    h.box((1.64, 1.32, .16), iron, Matrix.Translation((0, 0, .08)))
    h.cyl(.3, .9, 1.0, iron, 48)
    for p, n, _ in mk.ring_points(.3, 10, .97):
        h.hexbolt(p + Vector((0, 0, .03)) - n * .06, Vector((0, 0, 1)), .045, iron)
    for k in range(7):
        for yy in (-1, 1):
            h.rivet((-.6 + .2 * k, yy * .55, .72), (0, yy, 0), .025, rust)
            h.rivet((-.6 + .2 * k, yy * .55, .28), (0, yy, 0), .025, rust)
    for xx in (-1, 1):
        for k in range(5):
            h.rivet((xx * .7, -.4 + .2 * k, .72), (xx, 0, 0), .025, rust)
    block = h.obj(bevel=.01)
    r = mk.Part("stamp_head.rod")
    bm_prof = []
    r.cyl(.16, .95, 1.25, iron, 48)
    rod = r.obj(bevel=.004)
    import random
    random.seed(7)
    for v in rod.data.vertices:
        if v.co.z > 1.2:
            v.co.z += .02 + .18 * random.random() * (1 - abs(v.co.x) / .16 * .5)
    finish("stamp_head", [block, rod],
           "The ruins' toppled stamp head: block 1.4x1.1x0.9 m on a 1.64x1.32 m striking plate, collar and a "
           "snapped piston rod (stamp_head.rod, hide or swap it). Origin at the plate's base centre.")


def build_drive_wheel():
    reset()
    brass, iron = M("brass_worn"), M("cast_iron")
    AXX = mk.frame_axis("X")
    w = mk.Part("drive_wheel.wheel")
    s = 1.4 / (2 * .48)
    w.extrude2d(mk.sprocket_outline(.44 * s, .48 * s, 18, 18 * 20), -.05 * s, .05 * s, iron, AXX,
                holes=[mk.circle2d(.37 * s, 18 * 20)])
    w.tube(.37 * s, .345 * s, -.035 * s, .035 * s, iron, 144, AXX)
    for k in range(6):
        a = TAU * k / 6
        mid = (.09 + .36) * .5 * s
        Mspk = AXX @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((mid, 0, 0))
        w.box(((.36 - .09) * s + .02, .07 * s, .05 * s), iron, Mspk)
    w.lathe([(.04 * s, -.12 * s), (.09 * s, -.12 * s), (.12 * s, -.08 * s), (.12 * s, .08 * s),
             (.09 * s, .12 * s), (.04 * s, .12 * s)], iron, 64, AXX)
    w.cyl(.04 * s, -.2 * s, .2 * s, M("cast_iron"), 32, AXX)
    for p, n, a in mk.ring_points(.075 * s, 6, .12 * s, 0, AXX):
        w.hexbolt(p, Vector((1, 0, 0)), .025 * s, iron, washer=False)
    w.box((.012 * s, .025 * s, .05 * s), iron, AXX @ Matrix.Translation((.04 * s + .012, 0, 0)))
    wheel = w.obj(bevel=.003)
    pn = mk.Part("drive_wheel.pinion")
    pn.extrude2d(mk.sprocket_outline(.2 * s, .235 * s, 10, 200), -.05 * s, .05 * s, brass, AXX,
                 holes=[mk.circle2d(.05 * s, 200)])
    pn.lathe([(.05 * s, -.08 * s), (.09 * s, -.08 * s), (.09 * s, .08 * s), (.05 * s, .08 * s)], brass, 48, AXX)
    pinion = pn.obj(bevel=.003)
    pinion.location = (0, -.2 * s, .62 * s)
    finish("drive_wheel", [wheel, pinion],
           "Drive sprocket Ø1.4 m (18 teeth, 6 spokes, keyed hub) and its 10-tooth pinion, both rotate about "
           "their local X (axle along X, origin on the axle). Pinion sits meshed at (0, -.29, .9); turn it "
           "-1.8x the wheel's angle.")


def build_valve_gauge():
    reset()
    brass, iron = M("brass_worn"), M("cast_iron")
    glass = M("glass_clear")
    v = mk.Part("valve_gauge.handwheel")
    AY = mk.frame_axis("-Y")
    v.torus(.3, .035, brass, 96, 16, AY)
    for k in range(6):
        a = TAU * k / 6
        v.box((.3, .04, .03), brass, AY @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((.15, 0, 0)))
    v.lathe([(0, -.04), (.06, -.04), (.06, .04), (0, .04)], brass, 32, AY)
    v.cyl(.025, .04, .09, iron, 6, AY)
    v.cyl(.04, -.2, -.04, iron, 32, AY)
    hand = v.obj(bevel=.003)
    g = mk.Part("valve_gauge.gauge")
    g.lathe([(0, 0), (.2, 0), (.2, .05), (.19, .06), (0, .06)], brass, 96, AY)
    g.torus(.2, .03, brass, 96, 12, Matrix.Translation((0, -.06, 0)) @ AY)
    g.lathe([(0, .061), (.18, .061), (.18, .063), (0, .063)], mk.paper(), 96, AY)
    g.lathe([(0, .07), (.185, .07), (.185, .066), (0, .075)], glass, 96, AY)
    g.box((.006, .004, .15), iron, Matrix.Translation((.0, -.066, .05)) @ Matrix.Rotation(-.6, 4, "Y"))
    g.cyl(.012, -.07, -.06, iron, 16, mk.frame_axis("Y"))
    g.cyl(.03, 0, .12, brass, 24, Matrix.Translation((0, 0, -.2)) @ mk.frame_axis("-Z"))
    gauge = g.obj(bevel=.002)
    gauge.location = (.6, 0, .6)
    finish("valve_gauge", [hand, gauge],
           "Valve hand-wheel Ø0.6 m (6 spokes, stem to +Y; rotate about local Y) and a blank round gauge Ø0.4 m "
           "with one needle (no numbers: the factory has no words). Both face -Y; place on the tank side.")


def build_boiler():
    reset()
    paint, iron, rust = M("riveted_iron_painted"), M("cast_iron"), M("rust_streaks")
    t = mk.Part("boiler")
    R = .8
    prof = [(0, 0), (R + .06, 0), (R + .06, .12), (R, .14), (R, 5.2)]
    for k in range(1, 17):
        a = k / 16 * math.pi / 2
        prof.append((R * math.cos(a), 5.2 + R * .8 * math.sin(a)))
    t.lathe(prof, rust, 128)
    zb = .5
    while zb < 5.1:
        t.tube(R + .03, R - .01, zb - .04, zb + .04, paint, 128)
        for p, n, _ in mk.ring_points(R + .03, 48, zb):
            t.rivet(p, n, .016, paint)
        zb += .9
    for k in range(4):
        a = TAU * k / 4 + .3
        for j in range(34):
            z = .25 + j * .145
            p = Vector((R * math.cos(a), R * math.sin(a), z))
            t.rivet(p, Vector((math.cos(a), math.sin(a), 0)), .014, paint)
    t.lathe([(0, 0), (.32, 0), (.32, .1), (0, .1)], iron, 48,
            Matrix.Translation((0, -R + .02, 1.4)) @ mk.frame_axis("-Y"))
    for p, n, _ in mk.ring_points(.27, 12, .1, 0, Matrix.Translation((0, -R + .02, 1.4)) @ mk.frame_axis("-Y")):
        t.hexbolt(p, Vector((0, -1, 0)), .04, iron, washer=False)
    loop = [(R * .6 + .9 * math.cos(a) * 0 + .2, -.45 - .9 * math.sin(a) * 0, 4.4 + .9 * math.sin(a))
            for a in [math.pi * k / 24 - math.pi / 2 for k in range(25)]]
    loop = [(.2 + .9 * math.cos(a), .45, 4.4 + .9 * math.sin(a)) for a in [math.pi * k / 24 - math.pi / 2
                                                                           for k in range(25)]]
    t.sweep(loop, .09, iron, 20)
    for zz in (3.5, 5.3):
        t.tube(.13, .09, -.03, .03, iron, 24, Matrix.Translation((1.1, .45, zz)) @ mk.frame_axis("Z"))
    boiler = t.obj(bevel=.006)
    finish("boiler", [boiler], "Riveted boiler/tank Ø1.6 m x 5.84 m: domed top, 6 banded rivet rings, 4 riveted "
           "vertical seams, bolted manway (front -Y, z 1.4), a pipe loop on the +X side. Origin at base centre.")


def build_chain_hook():
    reset()
    iron = M("rusted_iron")
    c = mk.Part("chain_hook.chain")
    pitch, n = .26 * .5, 22
    for k in range(n):
        z = -k * pitch
        rot = Matrix.Rotation(math.pi / 2 * (k % 2), 4, "Z")
        Ml = Matrix.Translation((0, 0, z)) @ rot @ Matrix.Rotation(math.pi / 2, 4, "X")
        for sy in (1, -1):
            c.torus(.065, .022, iron, 24, 10, Ml @ Matrix.Translation((0, sy * .035, 0)),
                    a0=0 if sy > 0 else math.pi, a1=math.pi if sy > 0 else TAU)
        for sx in (1, -1):
            c.cyl(.022, -.035, .035, iron, 10, Ml @ Matrix.Translation((sx * .065, 0, 0)) @ mk.frame_axis("Y"))
    chain = c.obj(bevel=0, merge=.0005)
    h = mk.Part("chain_hook.hook")
    z0 = -n * pitch - .02
    h.lathe([(0, 0), (.05, 0), (.05, -.16), (0, -.16)], iron, 24, Matrix.Translation((0, 0, z0)))
    hk = []
    for k in range(40):
        a = math.pi * 1.55 * k / 39 - math.pi * .5
        hk.append((.2 * math.cos(a + math.pi), 0, z0 - .16 - .2 - .2 * math.sin(a + math.pi)))
    hk = [(0, 0, z0 - .16)] + [(-.2 * math.sin(a), 0, z0 - .36 + .2 * math.cos(a))
                               for a in [math.pi * 1.5 * k / 39 for k in range(40)]]
    h.sweep(hk, .04, iron, 14)
    hook = h.obj(bevel=0)
    finish("chain_hook", [chain, hook], "A hanging chain (22 links, 2.9 m, from z 0 down) with a hook. Origin at "
           "the hanging point. Rotate about Z freely; for sway, rotate the whole collection instance about X/Y.")


ALL = {"lens_drum": build_lens_drum, "stamp_press": build_stamp_press, "stamp_arm": build_stamp_arm,
       "stamp_head": build_stamp_head, "drive_wheel": build_drive_wheel, "valve_gauge": build_valve_gauge,
       "boiler": build_boiler, "chain_hook": build_chain_hook}

if __name__ == "__main__":
    names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(ALL)
    for nm in names:
        ALL[nm]()
