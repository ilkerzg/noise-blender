import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainlib as P
from nodekit import NK

OUT = os.path.join(P.BL, "sets/pit/machine_ext.blend")
PX = .557


def X(px):
    return (px - 1500.) * PX


def Z(py):
    return (800. - py) * PX


_c, _s = math.cos(-P.MACH_ROT_Z), math.sin(-P.MACH_ROT_Z)
WIND = Vector((_c * P.WIND[0] - _s * P.WIND[1], _s * P.WIND[0] + _c * P.WIND[1], 0.)).normalized()


class Mesher:
    def __init__(self):
        self.bm = bmesh.new()

    def box(self, x0, x1, y0, y1, z0, z1):
        r = bmesh.ops.create_cube(self.bm, size=1.0)
        c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
        for v in r["verts"]:
            v.co = Vector((v.co.x * (x1 - x0), v.co.y * (y1 - y0), v.co.z * (z1 - z0))) + c

    def cyl(self, x, y, z0, z1, r0, r1=None, seg=32):
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1 or r0, depth=z1 - z0)
        for v in r["verts"]:
            v.co += Vector((x, y, (z0 + z1) / 2))

    def dome(self, x, y, z, r):
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=32, v_segments=16, radius=r)
        kill = [v for v in res["verts"] if v.co.z < -1e-4]
        for v in res["verts"]:
            v.co += Vector((x, y, z))
        bmesh.ops.delete(self.bm, geom=kill, context="VERTS")

    def tube(self, a, b, r, seg=8):
        a, b = Vector(a), Vector(b)
        d = b - a
        if d.length < 1e-4:
            return
        res = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
        q = d.normalized().to_track_quat("Z", "Y").to_matrix()
        for v in res["verts"]:
            v.co = q @ v.co + (a + b) / 2

    def arc(self, c, R, r, a0, a1, n=24):
        pts = [Vector(c) + Vector((R * math.cos(a0 + (a1 - a0) * i / n), 0, R * math.sin(a0 + (a1 - a0) * i / n)))
               for i in range(n + 1)]
        for p, q in zip(pts, pts[1:]):
            self.tube(p, q, r, 12)

    def truss(self, a, b, w, h, chord=.35, lace=.18, bay=6.):
        a, b = Vector(a), Vector(b)
        d = b - a
        L = d.length
        fwd = d.normalized()
        side = fwd.cross(Vector((0, 0, 1)))
        side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
        up = side.cross(fwd).normalized()
        corners = [side * sx * w / 2 + up * sz * h / 2 for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for c in corners:
            self.tube(a + c, b + c, chord, 6)
        n = max(int(L / bay), 1)
        for i in range(n):
            p0, p1 = a + d * (i / n), a + d * ((i + 1) / n)
            for k in range(4):
                c0, c1 = corners[k], corners[(k + 1) % 4]
                self.tube(p0 + c0, p0 + c1, lace, 4)
                self.tube(p0 + (c0 if i % 2 else c1), p1 + (c1 if i % 2 else c0), lace, 4)

    def obj(self, name, col, mat, bevel=0.):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for p in me.polygons:
            p.use_smooth = False
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        me.materials.append(mat)
        if bevel:
            md = ob.modifiers.new("bevel", "BEVEL")
            md.width, md.segments, md.limit_method, md.angle_limit = bevel, 1, "ANGLE", math.radians(40)
        return ob


def _facade_uv(k, pos):
    n = k.out(k.n("ShaderNodeVectorTransform", vector_type="NORMAL", convert_from="WORLD", convert_to="OBJECT",
                  ins={"Vector": k.out(k.n("ShaderNodeNewGeometry"), "True Normal")}), 0)
    nx, ny, nz = k.sep(n)
    x, y, z = k.sep(pos)
    fy = k.m("GREATER_THAN", k.m("ABSOLUTE", ny), k.m("ABSOLUTE", nx))
    u = k.add(k.mul(x, fy), k.mul(y, k.m("SUBTRACT", 1, fy)))
    wall = k.m("LESS_THAN", k.m("ABSOLUTE", nz), .5)
    return u, z, wall


def machine_material(name, concrete):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.cycles.emission_sampling = "NONE"
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    u, z, wall = _facade_uv(k, pos)
    uz = k.comb(u, z, 0.)
    bw, bh = (6., 2.4) if concrete else (3., 1.5)
    br = k.n("ShaderNodeTexBrick", ins={"Vector": uz, "Scale": 1., "Mortar Size": .05 if concrete else .07,
                                         "Brick Width": bw, "Row Height": bh, "Color1": (1, 1, 1, 1),
                                         "Color2": (.82, .82, .82, 1), "Mortar": (0, 0, 0, 1)}, offset=.5 if concrete else 0.)
    panel = k.sep(k.out(br, "Color"))[0]
    seam = k.m("SUBTRACT", 1, k.out(br, "Fac"))
    st = k.n("ShaderNodeMapping", ins={"Vector": pos, "Scale": (5., 5., .3)})
    streak = k.sstep(.5, .72, k.noise(st.outputs[0], .25, 5, .6))
    bloom = k.sstep(.55, .66, k.noise(pos, 1 / 18., 6, .62))
    foot = k.m("SUBTRACT", 1, k.sstep(0., 14., z))
    if concrete:
        base = k.vm("SCALE", (.34, .33, .31), scale=k.add(.75, k.mul(.35, k.noise(pos, 1 / 9., 4))))
        col = k.mixc(base, (.12, .115, .105), k.mul(k.add(streak, k.mul(foot, .7)), .75))
        rough = .9
        metal = 0.
    else:
        base = k.vm("SCALE", (.04, .039, .038), scale=k.add(.8, k.mul(.5, k.noise(pos, 1 / 6., 4))))
        rust = k.m("MAXIMUM", bloom, k.mul(streak, .8))
        col = k.mixc(base, (.13, .07, .04), rust)
        col = k.mixc(col, (.03, .028, .025), k.mul(foot, .6))
        rough = .65
        metal = .55
    col = k.vm("SCALE", col, scale=k.add(k.mul(panel, 1.), k.mul(seam, -.45)))
    cu = k.m("DIVIDE", u, 2.6)
    cv = k.m("DIVIDE", k.m("SUBTRACT", z, 4.), 3.8)
    cell = k.comb(k.m("FLOOR", cu), k.m("FLOOR", cv), 0.)
    fu, fv = k.m("FRACT", cu), k.m("FRACT", cv)
    inwin = k.mul(k.sstep(.28, .31, fu), k.m("SUBTRACT", 1, k.sstep(.69, .72, fu)),
                  k.sstep(.33, .36, fv), k.m("SUBTRACT", 1, k.sstep(.74, .77, fv)), wall, k.m("GREATER_THAN", z, 4.))
    run = k.comb(k.m("FLOOR", k.m("DIVIDE", cu, 7.)), k.m("FLOOR", cv), 3.)
    band = k.m("GREATER_THAN", k.out(k.n("ShaderNodeTexWhiteNoise", noise_dimensions="3D", ins={"Vector": run}), "Value"), .7)
    inwin = k.mul(inwin, band)
    r1 = k.out(k.n("ShaderNodeTexWhiteNoise", noise_dimensions="3D", ins={"Vector": cell}), "Value")
    r2 = k.out(k.n("ShaderNodeTexWhiteNoise", noise_dimensions="3D", ins={"Vector": k.vm("ADD", cell, (17.3, 5.1, 9.))}), "Value")
    lit = k.mul(inwin, k.m("LESS_THAN", r1, .035))
    t = k.attr("nf", "OBJECT")
    fl = k.noise(k.comb(k.mul(r2, 97.), 0., 0.), 1., 1, .5, "4D", w=k.mul(t, .35))
    flick = k.mixf(1., k.add(.25, k.mul(1.6, k.sstep(.35, .65, fl))), k.m("LESS_THAN", r2, .25))
    glass = (.012, .012, .013)
    col = k.mixc(col, glass, inwin)
    k.set(b.inputs["Base Color"], col)
    k.set(b.inputs["Roughness"], k.mixf(rough, .25, inwin))
    k.set(b.inputs["Metallic"], k.mixf(metal, 0., inwin))
    k.set(b.inputs["Emission Color"], k.mixc((1., .8, .55), (.9, .95, 1.), k.m("GREATER_THAN", r2, .7)))
    k.set(b.inputs["Emission Strength"], k.mul(lit, flick, k.add(.5, k.mul(1.5, r2))))
    bump = k.n("ShaderNodeBump", ins={"Strength": .5, "Distance": .05, "Height": k.add(panel, k.mul(seam, -1.))})
    k.link(bump.outputs[0], b.inputs["Normal"])
    return m


def steel_material():
    m = bpy.data.materials.new("machine_steel")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    rust = k.sstep(.45, .62, k.noise(pos, 1 / 4., 5, .6))
    k.set(b.inputs["Base Color"], k.mixc((.035, .034, .033), (.12, .065, .035), rust))
    b.inputs["Roughness"].default_value = .6
    k.set(b.inputs["Metallic"], k.m("SUBTRACT", .7, k.mul(.6, rust)))
    return m


def hall(m, ribs, rails, x0, x1, ztop, y0, y1, sawtooth=True):
    m.box(x0, x1, y0, y1, 0., ztop)
    if sawtooth and x1 - x0 > 14:
        n = int((y1 - y0) / 9.)
        bm = m.bm
        for k in range(n):
            ya = y0 + k * (y1 - y0) / n
            yb = ya + (y1 - y0) / n
            vs = [bm.verts.new((x, y, z)) for x in (x0 + .5, x1 - .5) for (y, z) in ((ya, ztop), (yb, ztop), (yb, ztop + 4.5))]
            for f in ((0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)):
                bm.faces.new([vs[i] for i in f])
    x = x0 + 2.
    while x < x1 - 1:
        ribs.box(x - .35, x + .35, y0 - .7, y0, 0., ztop)
        x += 4.
    z = 7.5
    while z < ztop - 2:
        ribs.box(x0, x1, y0 - .9, y0, z - .3, z + .3)
        z += 7.6
    x = x0 + 1.
    while x < x1 - .5:
        rails.box(x - .08, x + .08, y0 + .5, y0 + .66, ztop, ztop + 1.1)
        x += 2.5
    rails.box(x0, x1, y0 + .5, y0 + .66, ztop + 1.0, ztop + 1.12)


def column(m, x, y, ztop, r, rings, dome=True):
    m.cyl(x, y, 0., ztop, r, seg=40)
    for z in rings:
        m.cyl(x, y, z - .6, z + .6, r + .6, seg=40)
    if dome:
        m.dome(x, y, ztop, r)


def chimney(m, ladder, x, y, ztop, r0, r1, rings):
    m.cyl(x, y, 0., ztop, r0, r1, seg=40)
    for z in rings:
        rr = r0 + (r1 - r0) * z / ztop
        m.cyl(x, y, z - 2.5, z + 2.5, rr + 1.4, rr + 1.4, seg=40)
    m.cyl(x, y, ztop - 5., ztop, r1 + 2.0, r1 + 2.4, seg=40)
    rr = lambda zz: r0 + (r1 - r0) * zz / ztop
    z = 0.
    while z < ztop - 6:
        ladder.box(x - .45, x + .45, y - rr(z) - 1.1, y - rr(z) - .9, z, z + .12)
        if int(z / 2.4) % 2 == 0:
            ladder.tube((x - .9, y - rr(z) - 1.5, z), (x + .9, y - rr(z) - 1.5, z), .05, 6)
        z += .9
    for sx in (-.45, .45):
        ladder.tube((x + sx, y - r0 - 1.0, 0), (x + sx, y - r1 - 1.0, ztop - 6), .08, 6)
    return Vector((x, y, ztop)), r1


def scaffold(sc, x0, x1, y0, y1, ztop, zclad, bay=21.):
    for x in (x0, (x0 + x1) / 2, x1):
        for y in (y0, y1):
            sc.box(x - .5, x + .5, y - .5, y + .5, 0., ztop)
    z, k = zclad, 0
    while z <= ztop + .1:
        for y in (y0, y1):
            sc.box(x0, x1, y - .4, y + .4, z - .35, z + .35)
        for x in (x0, x1):
            sc.box(x - .4, x + .4, y0, y1, z - .35, z + .35)
        sc.box(x0, x1, y0, y1, z - .08, z + .08)
        z2 = min(z + bay, ztop)
        if z2 > z + 1:
            for y in (y0, y1):
                a, b = ((x0, z), (x1, z2)) if k % 2 == 0 else ((x1, z), (x0, z2))
                sc.tube((a[0], y, a[1]), (b[0], y, b[1]), .3, 6)
            for x in (x0, x1):
                a, b = ((y0, z), (y1, z2)) if k % 2 == 0 else ((y1, z), (y0, z2))
                sc.tube((x, a[0], a[1]), (x, b[0], b[1]), .3, 6)
        z += bay
        k += 1


def stairs(st, x, y, z0, z1, flight=3.6, width=1.2, rise=.18):
    z, d = z0, 1
    run = flight / rise * .26
    while z < z1 - .5:
        za, zb = z, min(z + flight, z1)
        xa, xb = (x, x + d * run) if d > 0 else (x + run, x)
        st.tube((xa, y - .9, za), (xb, y - .9, zb), .12, 4)
        st.tube((xa, y - .9 - width, za), (xb, y - .9 - width, zb), .12, 4)
        st.tube((xa, y - 1.0 - width, za + 1.0), (xb, y - 1.0 - width, zb + 1.0), .04, 4)
        lx = xb if d > 0 else xa
        st.box(lx - .8, lx + .8, y - 2.2, y - .3, zb - .1, zb)
        st.box(lx - .8, lx + .8, y - 2.3, y - 2.2, zb, zb + 1.05)
        z = zb
        d = -d


def tower_crane(cr, x, y, z0, h, jib, rot):
    R = Matrix.Rotation(rot, 3, "Z")
    p = lambda a, b, c: Vector((x, y, z0)) + R @ Vector((a, b, c))
    cr.truss(p(0, 0, 0), p(0, 0, h), 2.2, 2.2, chord=.25, lace=.1, bay=4.)
    cr.truss(p(-1, 0, h + 1.2), p(jib, 0, h + 1.2), 1.6, 2., chord=.2, lace=.09, bay=4.)
    cr.truss(p(1, 0, h + 1.), p(-jib * .32, 0, h + 1.), 1.6, 1.4, chord=.2, lace=.09, bay=4.)
    cr.box(*(lambda c: (c.x - 2, c.x + 2, c.y - 2, c.y + 2, c.z - 1.2, c.z + 1.2))(p(-jib * .3, 0, h + 1.)))
    cr.box(*(lambda c: (c.x - 1.3, c.x + 1.3, c.y - 1.3, c.y + 1.3, c.z - 1.3, c.z + 1.3))(p(1.8, 1.6, h - .4)))
    cr.tube(p(0, 0, h), p(0, 0, h + 9), .3, 6)
    cr.tube(p(0, 0, h + 9), p(jib * .7, 0, h + 2.2), .06, 4)
    cr.tube(p(0, 0, h + 9), p(-jib * .3, 0, h + 1.8), .06, 4)
    cr.tube(p(jib * .55, 0, h + .2), p(jib * .55, 0, h * .45), .04, 4)
    cr.box(*(lambda c: (c.x - .6, c.x + .6, c.y - .6, c.y + .6, c.z - 1.2, c.z))(p(jib * .55, 0, h * .45)))


def smoke_material(name, albedo, dens, rise, spread, life, speed):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    x, y, z = k.sep(pos)
    t = k.m("DIVIDE", k.attr("nf", "OBJECT"), 24.)
    s = k.m("MAXIMUM", x, 0.)
    zc = k.mul(rise, k.m("SUBTRACT", 1, k.m("EXPONENT", k.m("DIVIDE", s, -life * .35))))
    r = k.add(2. + spread * 4, k.mul(s, spread))
    d2 = k.m("DIVIDE", k.add(k.mul(y, y), k.mul(k.m("SUBTRACT", z, zc), k.m("SUBTRACT", z, zc))), k.mul(r, r))
    core = k.m("EXPONENT", k.mul(d2, -1.6))
    q = k.comb(k.m("SUBTRACT", x, k.mul(t, speed)), y, k.m("SUBTRACT", z, zc))
    n = k.noise(k.vm("DIVIDE", q, k.comb(k.add(4., k.mul(s, .08)), k.add(4., k.mul(s, .08)), k.add(4., k.mul(s, .08)))),
                1., 5., .62, "4D", w=k.mul(t, .12))
    fade = k.mul(k.m("EXPONENT", k.m("DIVIDE", s, -life)), k.sstep(-2., 4., x))
    dens_ = k.mul(dens, k.m("MAXIMUM", k.m("SUBTRACT", k.add(core, k.mul(k.m("SUBTRACT", n, .5), 1.4)), .25), 0.), fade,
                  k.m("DIVIDE", 1., k.add(1., k.m("DIVIDE", s, life * .6))))
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (albedo,) * 3, "Density": dens_, "Anisotropy": .4,
                                                "Density Attribute": ""})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    m.cycles.volume_step_rate = 6.
    return m


def plume(col, name, top, mat, length, width, height):
    me = bpy.data.meshes.new(name)
    vs = [(x, y, z) for x in (-6., length) for y in (-width, width) for z in (-height * .25, height)]
    me.from_pydata(vs, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)])
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.location = top
    ob.rotation_euler = (0, 0, math.atan2(WIND.y, WIND.x))
    col.objects.link(ob)
    ob["nf"] = 0.
    fc = ob.driver_add('["nf"]')
    fc.driver.expression = "frame"
    ob.cycles.use_motion_blur = False
    return ob


def build(col, smoke):
    rnd = random.Random(3)
    iron, conc, steel = machine_material("machine_iron", False), machine_material("machine_concrete", True), steel_material()
    mi, mc, ribs, rails, ladder, sc, pipes, open_ = (Mesher() for _ in range(8))
    halls = [(1147., 1210., 728.), (1205., 1300., 652.), (1252., 1300., 592.), (1268., 1300., 578.),
             (1392., 1505., 468.), (1554., 1618., 548.), (1612., 1662., 533.), (1684., 1730., 533.),
             (1728., 1754., 549.), (1786., 1833., 597.), (1831., 1846., 700.), (1844., 1853., 747.),
             (1184., 1192., 687.)]
    fronts = []
    for i, (a, b, t) in enumerate(halls):
        d = rnd.uniform(50., 140.)
        y0 = -125. + rnd.uniform(0., 25.)
        hall(mc if i % 3 == 1 else mi, ribs, rails, X(a), X(b), Z(t), y0, y0 + d, sawtooth=(b - a) > 30)
        fronts.append((X(a), X(b), Z(t), y0))
        if (b - a) > 25 and rnd.random() < .6:
            w = (X(b) - X(a)) * rnd.uniform(.3, .6)
            xa = X(a) + rnd.uniform(0, X(b) - X(a) - w)
            (mi if i % 3 == 1 else mc).box(xa, xa + w, y0 + 6, y0 + d * .6, Z(t), Z(t) + rnd.uniform(8., 22.))
    cxA, yA = X(1350.), -60.
    column(mi, cxA, yA, Z(375.), 30 * PX, [Z(y) for y in range(400, 780, 26)])
    mi.box(X(1342.), X(1348.), yA - 2, yA + 2, Z(380.), Z(352.))
    mc.box(X(1290.), X(1400.), yA - 32, yA + 32, 0., Z(560.))
    scaffold(sc, X(1300.), X(1392.), yA - 30, yA + 30, Z(413.), Z(560.), bay=38 * PX)
    column(mi, X(1457.5), -40., Z(462.), 17.5 * PX, [Z(y) for y in range(480, 790, 26)])
    mi.box(X(1453.), X(1461.), -42, -38, Z(462.), Z(446.))
    tops = [chimney(mi, ladder, X(1531.), -20., Z(262.), 25 * PX, 22 * PX, [Z(422.), Z(504.)]),
            chimney(mi, ladder, X(1672.5), 10., Z(333.), 12.5 * PX, 12.5 * PX, [Z(421.)]),
            chimney(mi, ladder, X(1771.5), 30., Z(420.), 11.5 * PX, 11.5 * PX, [])]
    pipes.tube((X(1380.), -70., Z(520.)), (X(1440.), -50., Z(520.)), 4 * PX, 16)
    pipes.arc((X(1595.), -90., Z(560.)), 40 * PX, 4 * PX, 0., math.pi)
    pipes.tube((X(1555.), -96., Z(600.)), (X(1555.), -96., Z(680.)), 5 * PX, 16)
    pipes.tube((X(1635.), -96., Z(560.)), (X(1635.), -96., 0.), 5 * PX, 16)
    pipes.tube((X(1600.), -88., Z(528.)), (X(1740.), -88., Z(528.)), 2.5 * PX, 12)
    pipes.arc((X(1424.), -95., Z(470.)), 16 * PX, 2.5 * PX, 0., math.pi)
    pipes.arc((X(1712.), -92., Z(535.)), 14 * PX, 2.5 * PX, 0., math.pi)
    for i, (x0, x1, zt, y0) in enumerate(fronts[:11]):
        for k in range(rnd.randint(1, 3)):
            xx = rnd.uniform(x0 + 2, x1 - 2)
            pipes.tube((xx, y0 - 2.2, 0.), (xx, y0 - 2.2, zt + 3), rnd.uniform(.4, 1.1), 10)
        zz = rnd.uniform(.3, .8) * zt
        pipes.tube((x0, y0 - 1.8, zz), (x1, y0 - 1.8, zz), rnd.uniform(.3, .8), 10)
    for k in range(9):
        x = X(1150.) + k * 45.
        for y in (-40., 10., 60.):
            pipes.box(x - .6, x + .6, y - .6, y + .6, 0., 22.)
            pipes.box(x - 4, x + 4, y - .5, y + .5, 21., 22.)
        for dx in (-3., -1., 1., 3.):
            pipes.tube((x + dx, -40., 23.), (x + dx, 60., 23.), .7, 8)
    vents = []
    for a, b, t, bot in ((1228., 1232., 636., 652.), (1405., 1409., 448., 468.), (1488., 1494., 452., 468.),
                         (1596., 1601., 530., 548.), (1806., 1810., 584., 597.), (1160., 1166., 716., 728.)):
        xm = (X(a) + X(b)) / 2
        mi.cyl(xm, -110., Z(bot), Z(t), (X(b) - X(a)) / 2 + .3)
        vents.append((Vector((xm, -110., Z(t))), (X(b) - X(a)) / 2 + .3))
    for k in range(16):
        x0 = rnd.uniform(-190., 150.)
        w = rnd.uniform(25., 70.)
        hgt = rnd.uniform(35., 120.)
        y0 = rnd.uniform(20., 90.)
        hall(mc if k % 3 == 0 else mi, ribs, rails, x0, x0 + w, hgt, y0, y0 + rnd.uniform(30., 60.))
    for k in range(7):
        x, y = rnd.uniform(-160., 160.), rnd.uniform(40., 110.)
        r, h = rnd.uniform(9., 18.), rnd.uniform(20., 45.)
        mi.cyl(x, y, 0., h, r, seg=40)
        mi.dome(x, y, h, r * .98)
    for k in range(3):
        x = rnd.uniform(-150., 120.)
        sc.box(x, x + 1.5, -100., 100., 58., 61.)
        for y in (-100., 100.):
            sc.box(x - .5, x + 2., y - 1., y + 1., 0., 58.)
    for (xa, za, xb, zb, y) in ((X(1300.), 52., X(1392.), 70., -95.), (X(1505.), 40., X(1554.), 75., -100.),
                                (X(1662.), 46., X(1684.), 55., -98.), (X(1754.), 62., X(1786.), 95., -105.),
                                (X(1210.), 30., X(1252.), 85., -102.), (-150., 60., -60., 110., 0.), (20., 45., 120., 90., 40.)):
        open_.truss((xa, y, za), (xb, y, zb), 5., 5., chord=.45, lace=.2, bay=5.)
        if abs(za - zb) < 12:
            mi.box(min(xa, xb), max(xa, xb), y - 2.4, y + 2.4, max(za, zb) + 2.8, max(za, zb) + 4.5)
    tower_crane(open_, X(1430.), -20., Z(468.), 58., 62., .4)
    tower_crane(open_, X(1700.), 40., Z(533.), 46., 48., 2.2)
    for (x0, x1, zt, y0) in fronts[:12]:
        if zt > 30 and rnd.random() < .7:
            stairs(open_, rnd.uniform(x0 + 3, max(x0 + 4, x1 - 12)), y0, 0., zt)
    out = [mi.obj("machine_mass", col, iron, bevel=.15), mc.obj("machine_concrete", col, conc, bevel=.1),
           ribs.obj("machine_ribs", col, iron), rails.obj("machine_rails", col, steel),
           ladder.obj("machine_ladders", col, steel), sc.obj("machine_scaffold", col, steel),
           pipes.obj("machine_pipes", col, steel), open_.obj("machine_steelwork", col, steel)]
    for o in out:
        if o.data.materials[0] in (iron, conc):
            o["nf"] = 0.
            o.driver_add('["nf"]').driver.expression = "frame"
        o.cycles.use_motion_blur = False
    smk = smoke_material("machine_smoke", .32, .06, 140., .16, 900., 7.)
    stm = smoke_material("machine_steam", .92, .12, 35., .22, 90., 4.)
    for i, (top, r) in enumerate(tops):
        plume(smoke, f"smoke_{i}", top + Vector((0, 0, 2.)), smk, 1100., 220., 360.)
    for i, (top, r) in enumerate(vents):
        plume(smoke, f"steam_{i}", top + Vector((0, 0, 1.)), stm, 160., 40., 70.)
    return out


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "machine"
    col = bpy.data.collections.new("MACHINE_EXT")
    smoke = bpy.data.collections.new("MACHINE_SMOKE")
    smoke["noise_volume"] = 1
    for c in (col, smoke):
        sc.collection.children.link(c)
    build(col, smoke)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True, relative_remap=True)
    print("saved", OUT, "objects", len(col.objects), "plumes", len(smoke.objects))


if __name__ == "__main__":
    main()
