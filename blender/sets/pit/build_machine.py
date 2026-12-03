import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector, Matrix

import pitlib as L

PX = .557


def X(px):
    return (px - 1500.) * PX


def Z(py):
    return (800. - py) * PX


class Mesher:
    def __init__(self):
        self.bm = bmesh.new()

    def box(self, x0, x1, y0, y1, z0, z1):
        r = bmesh.ops.create_cube(self.bm, size=1.0)
        c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
        for v in r['verts']:
            v.co = Vector((v.co.x * (x1 - x0), v.co.y * (y1 - y0), v.co.z * (z1 - z0))) + c

    def cyl(self, x, y, z0, z1, r0, r1=None, seg=32):
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1 or r0, depth=z1 - z0)
        for v in r['verts']:
            v.co += Vector((x, y, (z0 + z1) / 2))

    def dome(self, x, y, z, r):
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=32, v_segments=16, radius=r)
        kill = [v for v in res['verts'] if v.co.z < -1e-4]
        for v in res['verts']:
            v.co += Vector((x, y, z))
        bmesh.ops.delete(self.bm, geom=kill, context='VERTS')

    def tube(self, a, b, r, seg=12):
        a, b = Vector(a), Vector(b)
        d = b - a
        res = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
        q = d.normalized().to_track_quat('Z', 'Y').to_matrix()
        for v in res['verts']:
            v.co = q @ v.co + (a + b) / 2

    def arc(self, c, R, r, a0, a1, plane='XZ', n=24):
        pts = []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            if plane == 'XZ':
                pts.append(Vector(c) + Vector((R * math.cos(a), 0, R * math.sin(a))))
            else:
                pts.append(Vector(c) + Vector((R * math.cos(a), R * math.sin(a), 0)))
        for p, q in zip(pts, pts[1:]):
            self.tube(p, q, r)

    def obj(self, name, col, mat, bevel=0.):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        ob = L.mesh_object(name, me, col)
        L.assign(ob, mat)
        if bevel:
            L.bevel_mod(ob, bevel, 1)
        return ob


def hall(m, ribs, rails, rnd, x0, x1, ztop, y0, y1, sawtooth=True):
    m.box(x0, x1, y0, y1, 0., ztop)
    if sawtooth and x1 - x0 > 14:
        n = int((y1 - y0) / 9.)
        for k in range(n):
            ya = y0 + k * (y1 - y0) / n
            yb = ya + (y1 - y0) / n
            bm = m.bm
            h = 4.5
            vs = [bm.verts.new((x, y, z)) for x in (x0 + .5, x1 - .5) for (y, z) in ((ya, ztop), (yb, ztop), (yb, ztop + h))]
            for f in ((0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)):
                bm.faces.new([vs[i] for i in f])
    x = x0 + 2.
    while x < x1 - 1:
        ribs.box(x - .35, x + .35, y0 - .7, y0, 0., ztop)
        x += 4.
    for zz in (ztop * .35, ztop * .7):
        ribs.box(x0, x1, y0 - .9, y0, zz - .4, zz + .4)
    x = x0 + 1.
    while x < x1 - .5:
        rails.box(x - .08, x + .08, y0 + .5, y0 + .66, ztop, ztop + 1.1)
        x += 2.5
    rails.box(x0, x1, y0 + .5, y0 + .66, ztop + 1.0, ztop + 1.12)


def column(m, rails, x, y, ztop, r, rings, dome=True):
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
    z = 0.
    rr = lambda zz: r0 + (r1 - r0) * zz / ztop
    while z < ztop - 6:
        ladder.box(x - .45, x + .45, y - rr(z) - 1.1, y - rr(z) - .9, z, z + .12)
        if int(z / 2.4) % 2 == 0:
            ladder.tube((x - .9, y - rr(z) - 1.5, z), (x + .9, y - rr(z) - 1.5, z), .05, seg=6)
        z += .9
    for sx in (-.45, .45):
        ladder.tube((x + sx, y - r0 - 1.0, 0), (x + sx, y - r1 - 1.0, ztop - 6), .08, seg=6)


def scaffold(sc, x0, x1, y0, y1, ztop, zclad, bay=21.):
    for x in (x0, (x0 + x1) / 2, x1):
        for y in (y0, y1):
            sc.box(x - .5, x + .5, y - .5, y + .5, 0., ztop)
    z = zclad
    k = 0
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
                sc.tube((a[0], y, a[1]), (b[0], y, b[1]), .3, seg=6)
            for x in (x0, x1):
                a, b = ((y0, z), (y1, z2)) if k % 2 == 0 else ((y1, z), (y0, z2))
                sc.tube((x, a[0], a[1]), (x, b[0], b[1]), .3, seg=6)
        z += bay
        k += 1


def build(col):
    rnd = random.Random(3)
    iron = L.mat_iron("machine_iron", base=.035, rust=.6, streak=1.2, paint=.3, scale=12.)
    m, ribs, rails, ladder, sc, pipes = Mesher(), Mesher(), Mesher(), Mesher(), Mesher(), Mesher()
    B = 800.
    halls = [(1147., 1210., 728.), (1205., 1300., 652.), (1252., 1300., 592.), (1268., 1300., 578.),
             (1392., 1505., 468.), (1554., 1618., 548.), (1612., 1662., 533.), (1684., 1730., 533.),
             (1728., 1754., 549.), (1786., 1833., 597.), (1831., 1846., 700.), (1844., 1853., 747.),
             (1184., 1192., 687.)]
    for i, (a, b, t) in enumerate(halls):
        d = rnd.uniform(50., 140.)
        y0 = -125. + rnd.uniform(0., 25.)
        hall(m, ribs, rails, rnd, X(a), X(b), Z(t), y0, y0 + d, sawtooth=(b - a) > 30)
    cxA, yA = X(1350.), -60.
    column(m, rails, cxA, yA, Z(375.), 30 * PX, [Z(y) for y in range(400, 780, 26)])
    m.box(X(1342.), X(1348.), yA - 2, yA + 2, Z(380.), Z(352.))
    m.box(X(1290.), X(1400.), yA - 32, yA + 32, 0., Z(560.))
    scaffold(sc, X(1300.), X(1392.), yA - 30, yA + 30, Z(413.), Z(560.), bay=38 * PX)
    column(m, rails, X(1457.5), -40., Z(462.), 17.5 * PX, [Z(y) for y in range(480, 790, 26)])
    m.box(X(1453.), X(1461.), -42, -38, Z(462.), Z(446.))
    chimney(m, ladder, X(1531.), -20., Z(262.), 25 * PX, 22 * PX, [Z(422.), Z(504.)])
    chimney(m, ladder, X(1672.5), 10., Z(333.), 12.5 * PX, 12.5 * PX, [Z(421.)])
    chimney(m, ladder, X(1771.5), 30., Z(420.), 11.5 * PX, 11.5 * PX, [])
    pipes.tube((X(1380.), -70., Z(520.)), (X(1440.), -50., Z(520.)), 4 * PX)
    pipes.arc((X(1595.), -90., Z(560.)), 40 * PX, 4 * PX, 0., math.pi)
    pipes.tube((X(1555.), -96., Z(600.)), (X(1555.), -96., Z(680.)), 5 * PX)
    pipes.tube((X(1635.), -96., Z(560.)), (X(1635.), -96., 0.), 5 * PX)
    pipes.tube((X(1600.), -88., Z(528.)), (X(1740.), -88., Z(528.)), 2.5 * PX)
    pipes.arc((X(1424.), -95., Z(470.)), 16 * PX, 2.5 * PX, 0., math.pi)
    pipes.arc((X(1712.), -92., Z(535.)), 14 * PX, 2.5 * PX, 0., math.pi)
    for k in range(9):
        x = X(1150.) + k * 45.
        for y in (-40., 10., 60.):
            pipes.box(x - .6, x + .6, y - .6, y + .6, 0., 22.)
            pipes.box(x - 4, x + 4, y - .5, y + .5, 21., 22.)
        for dx in (-3., -1., 1., 3.):
            pipes.tube((x + dx, -40., 23.), (x + dx, 60., 23.), .7)
    for a, b, t, bot in ((1228., 1232., 636., 652.), (1405., 1409., 448., 468.), (1488., 1494., 452., 468.),
                         (1596., 1601., 530., 548.), (1806., 1810., 584., 597.), (1160., 1166., 716., 728.)):
        m.cyl((X(a) + X(b)) / 2, -110., Z(bot), Z(t), (X(b) - X(a)) / 2 + .3)
    for k in range(14):
        x0 = rnd.uniform(-190., 150.)
        w = rnd.uniform(25., 70.)
        hgt = rnd.uniform(35., 110.)
        y0 = rnd.uniform(20., 90.)
        hall(m, ribs, rails, rnd, x0, x0 + w, hgt, y0, y0 + rnd.uniform(30., 60.))
    for k in range(7):
        x, y = rnd.uniform(-160., 160.), rnd.uniform(40., 110.)
        r = rnd.uniform(9., 18.)
        h = rnd.uniform(20., 45.)
        m.cyl(x, y, 0., h, r, seg=40)
        m.dome(x, y, h, r * .98)
    for k in range(3):
        x = rnd.uniform(-150., 120.)
        sc.box(x, x + 1.5, -100., 100., 58., 61.)
        for y in (-100., 100.):
            sc.box(x - .5, x + 2., y - 1., y + 1., 0., 58.)
    out = [m.obj("machine_mass", col, iron, bevel=.15), ribs.obj("machine_ribs", col, iron),
           rails.obj("machine_rails", col, iron), ladder.obj("machine_ladders", col, iron),
           sc.obj("machine_scaffold", col, iron), pipes.obj("machine_pipes", col, iron)]
    for o in out:
        for p in o.data.polygons:
            p.use_smooth = False
    win = L.mat_simple("machine_window", (.02, .02, .02), rough=.4, emit=(1., .96, .9), strength=.6)
    wm = Mesher()
    for (a, b, t) in halls[:12]:
        x0, x1, zt = X(a), X(b), Z(t)
        if zt < Z(560.):
            continue
        x = x0 + 2.5
        while x < x1 - 2:
            z = 6.
            while z < Z(560.) - 4:
                if rnd.random() < .07:
                    wm.box(x - 1.2, x + 1.2, -126.2, -126., z, z + 3.)
                z += 7.8
            x += 6.1
    out.append(wm.obj("machine_windows", col, win))
    return out


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, f0=1008, f1=1151, name="machine")
    col = L.collection("MACHINE_EXT")
    build(col)
    L.save(L.SETS + "/machine_ext.blend")


if __name__ == "__main__":
    main()
