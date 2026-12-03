import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector, Matrix, Euler, noise

import pitlib as L
import walls as W
import frags as FR
import grate as GR

RW, CEIL = 11.0, 10.0
SW = 1.35
BAY_Y, BAY_HW = 10.8, 2.2
CLIMB_O = Vector((0., BAY_Y - 1.3, 0.))
XR, ZM, ZB, YG, SILL = -.45, 1.3, 2.05, 6.9, 2.4
FLUE_HW = .62
FLUE_TOP = 8.6
LKEY = Vector((.06, -.09, 1.0)).normalized()
HOLE = Vector((LKEY.x / LKEY.z * CEIL, LKEY.y / LKEY.z * CEIL, 0.))

FAILED_IDS = ["hand6_flat", "hand6_curl", "hand6_half", "halfface_a", "halfface_b", "halfface_c", "bird3w_a",
              "bird3w_b", "birdcrook_a", "birdcrook_b", "house_lean_a", "house_lean_b", "house_lean_c", "tree_bad_a",
              "tree_bad_b"]


def climb(v):
    return CLIMB_O + L.gl(v)


def _ss(a, b, x):
    return L.smoothstep(a, b, x)


def clear_p1(x, y):
    w = L.mix(1.2, 1.65, _ss(-6., 0., y)) - .35 * _ss(1., 3.5, y)
    back = y - 3.2 + .09 * x * x
    return max(abs(x) - w, back)


def clear_c1(x, y):
    return max(abs(x + .25) - 1.25, (CLIMB_O.y - 1.6) - y, y - BAY_Y)


def heap_h(x, y):
    o = min(clear_p1(x, y), clear_c1(x, y))
    r = math.hypot(x, y)
    side = _ss(2., 7.5, abs(x))
    h = L.mix(.7, 2.4, side) * _ss(0., 5., o) + L.mix(.45, 1.1, side) * _ss(0., 1.2, o)
    h *= .8 + .4 * (noise.noise(Vector((x * .45 + 3., y * .45, 0))) * .5 + .5)
    h += 1.1 * side * _ss(RW - 3.5, RW, r)
    bank = _ss(.35, 1.6, abs(x - XR) - FLUE_HW) * _ss(BAY_Y - 3.5, BAY_Y - .4, y)
    h += 1.7 * bank
    h *= _ss(-.4, .5, o)
    h += .06 * noise.noise(Vector((x * 2.1, y * 2.1, 5.))) + .03 * noise.noise(Vector((x * 6.3, y * 6.3, 9.)))
    return max(h, 0.)


def floor_h(x, y):
    return .025 * noise.noise(Vector((x * 2.7, y * 2.7, 1.))) + .015 * noise.noise(Vector((x * 8.3, y * 8.3, 2.)))


def heap_normal(x, y, e=.05):
    dx = heap_h(x + e, y) - heap_h(x - e, y)
    dy = heap_h(x, y + e) - heap_h(x, y - e)
    return Vector((-dx, -dy, 2 * e)).normalized()


def build_chamber(col):
    iron = L.mat_iron("pit_iron", base=.055, rust=.7, streak=1.4, tex="ph:rusty_metal_04", tex_scale=.5)
    L.add_spill(iron)
    out = []
    a_half = math.asin(BAY_HW / RW)
    S = W.cylinder_inside(RW)
    u0 = RW * (math.pi / 2 + a_half)
    u1 = RW * (math.pi / 2 - a_half + 2 * math.pi)
    out += W.riveted_surface("drum", col, S, (u0, u1), (0., CEIL), plate=(1.0, 1.2), stagger=True,
                             rivet_pitch=.15, ribs=[1.2 + 2.4 * k for k in range(4)], mat=iron, seed=11,
                             du=.25, dv=.6)
    S = W.plane_surface((-BAY_HW, BAY_Y, 0.), (1, 0, 0), (0, 0, 1))
    fx0, fx1 = XR - FLUE_HW + BAY_HW, XR + FLUE_HW + BAY_HW
    out += W.riveted_surface("bay", col, S, (0., 2 * BAY_HW), (0., CEIL), plate=(1.0, .75), stagger=True,
                             rivet_pitch=.055, rivet_inset=.03, ribs=[1.2, 9.6], holes=[(fx0, fx1, SILL, FLUE_TOP)],
                             mat=iron, seed=12, du=.25, dv=.375)
    gx0, gx1 = FLUE_HW - GR.OPEN[0], FLUE_HW + GR.OPEN[0]
    S = W.plane_surface((XR - FLUE_HW, BAY_Y + .75, SILL), (1, 0, 0), (0, 0, 1))
    out += W.riveted_surface("flue_back", col, S, (0., 2 * FLUE_HW), (0., FLUE_TOP - SILL), plate=(.62, .75),
                             stagger=True, rivet_pitch=.055, rivet_inset=.03,
                             holes=[(gx0, gx1, YG - SILL - GR.OPEN[1], YG - SILL + GR.OPEN[1])],
                             mat=iron, seed=13, du=.2, dv=.25)
    for sx in (-1, 1):
        x = XR + sx * FLUE_HW
        n_in = Vector((-sx, 0, 0))
        u = Vector((0, 0, 1)).cross(n_in)
        o = Vector((x, BAY_Y + (.75 if u.y < 0 else 0.), SILL))
        S = W.plane_surface(o, u, (0, 0, 1))
        out += W.riveted_surface("flue_side%+d" % sx, col, S, (0., .75), (0., FLUE_TOP - SILL), plate=(.75, .75),
                                 stagger=False, rivet_pitch=.055, rivet_inset=.03, mat=iron, seed=14 + sx,
                                 du=.25, dv=.25)
    bm = bmesh.new()
    for z0, z1 in ((SILL - .05, SILL), (FLUE_TOP, FLUE_TOP + .06)):
        r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r['verts']:
            v.co = Vector((XR + v.co.x * 2 * (FLUE_HW + .03), BAY_Y - .04 + .41 + v.co.y * .86, (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    for sx in (-1, 1):
        r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r['verts']:
            v.co = Vector((sx * BAY_HW + v.co.x * .3, BAY_Y - .1 + v.co.y * .3, CEIL / 2 + v.co.z * CEIL))
    me = bpy.data.meshes.new("bay_frame")
    bm.to_mesh(me)
    bm.free()
    fr = L.mesh_object("bay_frame", me, col)
    L.bevel_mod(fr, .006, 2)
    L.assign(fr, iron)
    out.append(fr)
    hx, hy = HOLE.x, HOLE.y
    S = W.plane_surface((-RW, -RW, CEIL), (0, 1, 0), (1, 0, 0))
    out += W.riveted_surface("ceiling", col, S, (0., 2 * RW), (0., 2 * RW), plate=(1.2, 1.2), stagger=False,
                             holes=[(RW + hy - SW, RW + hy + SW, RW + hx - SW, RW + hx + SW)], mat=iron, seed=21,
                             du=.6, dv=.6, rivet_pitch=.2)
    bm = bmesh.new()
    for k in range(12):
        a = k * math.pi / 6 + math.pi / 12
        d = Vector((math.cos(a), math.sin(a), 0))
        b = HOLE.dot(d)
        t1 = -b + math.sqrt(b * b - (HOLE.length_squared - RW * RW)) + .2
        r0, r1 = SW * 1.45, t1
        mid = HOLE + d * (r0 + r1) / 2
        R = Matrix.Rotation(a, 3, 'Z')
        for (gx, gy, gz, oz) in ((.5 * (r1 - r0), .11, .012, -.012), (.5 * (r1 - r0), .008, .2, -.22),
                                 (.5 * (r1 - r0), .11, .012, -.43)):
            r = bmesh.ops.create_cube(bm, size=1.0)
            for v in r['verts']:
                v.co = R @ Vector((v.co.x * 2 * gx, v.co.y * 2 * gy, v.co.z * 2 * gz)) + mid + Vector((0, 0, CEIL + oz))
    for sx in (-1, 1):
        for axis in (0, 1):
            r = bmesh.ops.create_cube(bm, size=1.0)
            for v in r['verts']:
                c = Vector((sx * (SW + .12), 0, CEIL - .2)) if axis == 0 else Vector((0, sx * (SW + .12), CEIL - .2))
                h = Vector((.12, SW + .24, .2)) if axis == 0 else Vector((SW + .24, .12, .2))
                v.co = Vector((v.co.x * 2 * h.x, v.co.y * 2 * h.y, v.co.z * 2 * h.z)) + c + HOLE
    me = bpy.data.meshes.new("girders")
    bm.to_mesh(me)
    bm.free()
    gi = L.mesh_object("girders", me, col)
    L.bevel_mod(gi, .004, 1)
    L.assign(gi, iron)
    out.append(gi)
    for n_in in (Vector((-1, 0, 0)), Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 1, 0))):
        u = Vector((0, 0, 1)).cross(n_in)
        o = -n_in * SW - u * SW + Vector((hx, hy, CEIL))
        S = W.plane_surface(o, u, (0, 0, 1))
        out += W.riveted_surface("shaftlow%+d%+d" % (int(n_in.x), int(n_in.y)), col, S, (0, 2 * SW), (0, 6.),
                                 plate=(.9, 1.2), stagger=False, rivet_pitch=.15, ribs=[1.2, 3.6], mat=iron,
                                 seed=31 + int(3 * n_in.x + n_in.y), du=.45, dv=.6)
    return out


def build_floor(col):
    me = bpy.data.meshes.new("pit_floor")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=180, y_segments=180, size=RW + .3)
    for v in bm.verts:
        v.co.z = floor_h(v.co.x, v.co.y)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    fl = L.mesh_object("pit_floor", me, col)
    m = L.mat_floor("pit_floor")
    L.add_spill(m)
    L.assign(fl, m)
    return fl


def build_core(col, res=.07):
    n = int(2 * RW / res)
    bm = bmesh.new()
    verts = {}
    for j in range(n + 1):
        for i in range(n + 1):
            x, y = -RW + i * res, -RW + j * res
            if math.hypot(x, y) > RW + .2 or (y > BAY_Y and abs(x) < BAY_HW + .2):
                continue
            h = heap_h(x, y)
            verts[(i, j)] = bm.verts.new((x, y, h - .02))
    for j in range(n):
        for i in range(n):
            q = [verts.get(k) for k in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
            if all(q) and max(v.co.z for v in q) > .005:
                bm.faces.new(q)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    me = bpy.data.meshes.new("heap_core")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    core = L.mesh_object("heap_core", me, col)
    m = L.mat_porcelain("heap_core", base=.22, crack_density=2.5, chip=2.0, dirt=2.0, scale=.15)
    L.add_spill(m)
    L.assign(core, m)
    return core


def load_failed(col):
    import noise_assets as na
    lib = {e["id"]: e for e in na.library().get("assets", [])}
    protos = []
    for aid in FAILED_IDS:
        if aid not in lib:
            continue
        src = na.append_asset(aid)
        meshes = [o for o in src.all_objects if o.type == 'MESH']
        if not meshes:
            continue
        dg = bpy.context.evaluated_depsgraph_get()
        bm = bmesh.new()
        for o in meshes:
            tmp = o.evaluated_get(dg).to_mesh()
            tmp.transform(o.matrix_world)
            bm.from_mesh(tmp)
            o.evaluated_get(dg).to_mesh_clear()
        c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        for v in bm.verts:
            v.co -= c
        me = bpy.data.meshes.new("fail_" + aid)
        bm.to_mesh(me)
        bm.free()
        ob = L.mesh_object("fail_" + aid, me, col)
        me.materials.clear()
        me.materials.append(L.mat_porcelain("failed_porcelain", base=.82, crack_density=1.0, chip=.8, dirt=.9, scale=.5))
        ob["kind"] = "failed:" + aid
        protos.append(ob)
        for o in list(src.all_objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(src)
    return protos


def scatter(col, protos, rnd, count_scale=1.0):
    pts, rots, scls, idx = [], [], [], []
    fails = [i for i, p in enumerate(protos) if str(p.get("kind", "")).startswith("failed")]
    order = {nm: i for i, nm in enumerate(sorted(p.name for p in protos))}
    step = .16 / math.sqrt(count_scale)
    y = -RW
    while y < RW:
        x = -RW
        while x < RW:
            px, py = x + rnd.uniform(-.5, .5) * step, y + rnd.uniform(-.5, .5) * step
            r = math.hypot(px, py)
            if r < RW - .15 and not (py > BAY_Y - .1 and abs(px) < BAY_HW):
                h = heap_h(px, py)
                near = min(math.hypot(px, py), (Vector((px, py, 0)) - CLIMB_O).length)
                keep = .35 + .65 * _ss(12., 2., near)
                if h > .08 and rnd.random() < keep:
                    for layer in (0, 1):
                        if layer == 1 and rnd.random() < .45:
                            continue
                        k = rnd.randrange(len(protos))
                        if fails and rnd.random() < .16:
                            k = rnd.choice(fails)
                        n = heap_normal(px, py)
                        q = n.to_track_quat('Z', 'Y')
                        tilt = Euler((rnd.uniform(-.9, .9), rnd.uniform(-.9, .9), rnd.uniform(0, 6.283)), 'XYZ')
                        R = q.to_matrix() @ tilt.to_matrix()
                        s = rnd.uniform(.75, 1.5) * (1.25 if layer == 0 else 1.0) * (1 + .5 * _ss(4., 9., near))
                        sink = (.45 if layer == 0 else .15) * .15 * s
                        pts.append(Vector((px, py, h - sink - .02 * layer)))
                        rots.append(R.to_euler('XYZ')[:])
                        scls.append(s)
                        idx.append(order[protos[k].name])
            x += step
        y += step
    pc = bpy.data.collections["HEAP_PROTOS"]
    g = L.gn_instancer("inst_heap", pc)
    ob = L.point_cloud_object("heap_scatter", col, pts, rots, scls, idx, group=g)
    L.log("scatter", len(pts), "instances of", len(protos), "prototypes")
    return ob


def pile(col, protos, rnd, name, region, keepout, n, frames=150, drop=(.25, 1.6)):
    sc = bpy.context.scene
    tmp = L.collection("_SIM")
    if sc.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    rbw = sc.rigidbody_world
    rbw.substeps_per_frame = 12
    rbw.solver_iterations = 24
    rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, frames
    rbw.collection = bpy.data.collections.get("RBW") or bpy.data.collections.new("RBW")
    passive = [bpy.data.objects["heap_core"], bpy.data.objects["pit_floor"]]
    for p in bpy.data.collections["PIT"].objects:
        if p.type == 'MESH' and p.name.startswith(("drum_plates", "bay_plates", "bay_frame", "flue_")) \
                and not p.name.endswith("_rivets"):
            passive.append(p)
    pieces = []
    for i in range(n):
        for _ in range(30):
            x, y = region()
            if not keepout(Vector((x, y, 0))):
                break
        proto = rnd.choice(protos)
        ob = proto.copy()
        ob.modifiers.clear()
        tmp.objects.link(ob)
        h = max(heap_h(x, y), floor_h(x, y))
        ob.location = (x, y, h + rnd.uniform(*drop) + .1 * (i % 7))
        ob.rotation_euler = (rnd.uniform(0, 6.3), rnd.uniform(0, 6.3), rnd.uniform(0, 6.3))
        s = rnd.uniform(.8, 1.4)
        ob.scale = (s, s, s)
        pieces.append(ob)
    bpy.context.view_layer.update()
    with bpy.context.temp_override(selected_objects=passive, active_object=passive[0], object=passive[0]):
        bpy.ops.rigidbody.objects_add(type='PASSIVE')
    for p in passive:
        p.rigid_body.collision_shape = 'MESH'
        p.rigid_body.friction = .9
    with bpy.context.temp_override(selected_objects=pieces, active_object=pieces[0], object=pieces[0]):
        bpy.ops.rigidbody.objects_add(type='ACTIVE')
    for p in pieces:
        rb = p.rigid_body
        rb.collision_shape = 'CONVEX_HULL'
        rb.friction, rb.restitution = .85, .05
        rb.linear_damping, rb.angular_damping = .35, .6
        rb.collision_margin = .002
        rb.mass = max(.05, 2.4 * p.dimensions.x * p.dimensions.y * p.dimensions.z * .3 * 1000 / 1000)
    for f in range(1, frames + 1):
        sc.frame_set(f)
    mats = {p.name: p.matrix_world.copy() for p in pieces}
    with bpy.context.temp_override(selected_objects=pieces + passive, active_object=pieces[0], object=pieces[0]):
        bpy.ops.rigidbody.objects_remove()
    sc.frame_set(1)
    keep = L.collection(name, col)
    kept = 0
    for p in pieces:
        M = mats[p.name]
        p.matrix_world = M
        if keepout(M.translation) or M.translation.z < -.2:
            bpy.data.objects.remove(p)
            continue
        tmp.objects.unlink(p)
        keep.objects.link(p)
        L.bevel_mod(p, .0012, 1, 50)
        kept += 1
    bpy.ops.rigidbody.world_remove()
    bpy.data.collections.remove(tmp)
    L.log("pile", name, kept, "of", n)
    return keep


def build_light(col):
    sun = bpy.data.lights.new("shaft_sun", 'SUN')
    sun.energy = 6.0
    sun.angle = math.radians(.8)
    so = bpy.data.objects.new("shaft_sun", sun)
    so.rotation_euler = (-LKEY).to_track_quat('-Z', 'Y').to_euler()
    col.objects.link(so)
    bm = bmesh.new()
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co = Vector((v.co.x * 9., v.co.y * 9., v.co.z * (CEIL - .05))) + Vector((0, 0, (CEIL - .05) / 2))
    me = bpy.data.meshes.new("pit_haze")
    bm.to_mesh(me)
    bm.free()
    hz = L.mesh_object("pit_haze", me, col)
    L.assign(hz, L.mat_haze("pit_haze", density=.018, anisotropy=.6))
    me = bpy.data.meshes.new("grate_day")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0)
    bm.to_mesh(me)
    bm.free()
    day = L.mesh_object("grate_day", me, col)
    day.location = (XR, BAY_Y + .75 + 1.2, YG)
    day.rotation_euler = (math.pi / 2, 0, 0)
    dm = L.mat_simple("grate_daylight", (0, 0, 0), emit=(1, 1, 1), strength=6.0)
    L.assign(day, dm)
    al = bpy.data.lights.new("grate_light", 'AREA')
    al.shape, al.size, al.size_y = 'RECTANGLE', .72, .5
    al.energy = 140.
    alo = bpy.data.objects.new("grate_light", al)
    alo.location = (XR, BAY_Y + .75 + .25, YG)
    alo.rotation_euler = (-math.pi / 2 + math.radians(25), 0, 0)
    col.objects.link(alo)


def main():
    quick = "--quick" in L.argv()
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, f0=576, f1=959, name="pit")
    sp = bpy.data.objects.new(L.SPECK, None)
    sc.collection.objects.link(sp)
    col = L.collection("PIT")
    protos_col = L.collection("PROTOS")
    protos_col.hide_render = True
    src = bpy.data.objects.new("rivet_src", L.rivet_mesh())
    protos_col.objects.link(src)
    iron = L.mat_iron("pit_iron", base=.055, rust=.7, streak=1.4, tex="ph:rusty_metal_04", tex_scale=.5)
    L.assign(src, iron)
    build_chamber(col)
    build_floor(col)
    core = build_core(col, res=.12 if quick else .07)
    groot, parts = GR.build_panel(col, "GRATE")
    groot.location = (XR, BAY_Y + .75, YG)
    groot.rotation_euler = (0, 0, math.pi)
    build_light(col)
    hp = L.collection("HEAP_PROTOS")
    hp.hide_render = True
    rnd = random.Random(5)
    protos = FR.make_fragments(hp, n=24 if quick else 64, seed=7)
    protos += load_failed(hp)
    for p in protos:
        L.add_spill(p.data.materials[0])
    heap = L.collection("HEAP", col)
    scatter(heap, protos, rnd, count_scale=.25 if quick else 1.0)
    fig_axis = (Vector((-.75, -.75, 0)), Vector((.75, .75, 0)))

    def seg_d(p, a, b):
        ab = b - a
        t = max(0., min(1., (p - a).dot(ab) / ab.length_squared))
        return (p - (a + ab * t)).length

    heroes = [(.58, -.48, .4), (-1.27, -.53, .3), (.7, .5, .3), (-2.38, -1.5, .5), (1.62, -1.4, .4), (-1.2, .35, .35),
              (1.08, .78, .25), (-.85, 1.08, .25), (-.3, 1.3, .3), (1.5, .05, .3), (1.0, -.95, .3), (-.85, -1.25, .35)]

    def keep_p1(p):
        if seg_d(p, *fig_axis) < .5:
            return True
        return any((p - Vector((x, y, 0))).length < r for x, y, r in heroes)

    def region_p1():
        a = rnd.uniform(0, 2 * math.pi)
        r = .55 + 2.6 * math.sqrt(rnd.random())
        return r * math.cos(a), r * math.sin(a)

    n_p1 = 60 if quick else 320
    pile(col, protos, rnd, "PILE_P1", region_p1, keep_p1, n_p1)
    co = CLIMB_O

    def keep_c1(p):
        q = p - co
        if q.length < .6:
            return True
        if -1.05 < p.x < .4 and co.y + .05 < p.y < BAY_Y + .1:
            return True
        return False

    def region_c1():
        return co.x + rnd.uniform(-2.4, 2.0), co.y + rnd.uniform(-1.6, 1.25)

    pile(col, protos, rnd, "PILE_C1", region_c1, keep_c1, 50 if quick else 260)
    sc.frame_set(576)
    L.save(L.SETS + "/pit.blend")


if __name__ == "__main__":
    main()
