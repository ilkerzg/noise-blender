import math

import bmesh
import bpy
from mathutils import Vector, Matrix

import pitlib as L

OPEN = (.36, .25)
RIM_O, RIM_I = (.415, .305), (.352, .242)
VB_PITCH, VB_R, VB_Z = .10, .011, -.026
HB_PITCH, HB_R, HB_Z = .08, .0095, -.012


def bolt_pos(i):
    if i < 7:
        return (-.384 + .128 * i, RIM_O[1] - .031)
    if i < 14:
        return (-.384 + .128 * (i - 7), -RIM_O[1] + .031)
    if i < 17:
        return (-RIM_O[0] + .031, -.137 + .137 * (i - 14))
    return (RIM_O[0] - .031, -.137 + .137 * (i - 17))


def grate_iron():
    return L.mat_iron("grate_iron", base=.08, rust=.85, streak=1.4, tex="ph:rust_coarse_01", tex_scale=2.0,
                      tex_mix=.8)


def _bar(bm, a, b, r, seg=16, rings=24):
    a, b = Vector(a), Vector(b)
    ax = (b - a)
    ln = ax.length
    ax.normalize()
    q = ax.to_track_quat('Z', 'Y').to_matrix()
    rings_v = []
    for j in range(rings + 1):
        t = j / rings
        c = a + ax * ln * t
        ring = [bm.verts.new(c + q @ Vector((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), 0)))
                for i in range(seg)]
        rings_v.append(ring)
    for j in range(rings):
        for i in range(seg):
            bm.faces.new((rings_v[j][i], rings_v[j][(i + 1) % seg], rings_v[j + 1][(i + 1) % seg], rings_v[j + 1][i]))
    for ring, sgn in ((rings_v[0], -1), (rings_v[-1], 1)):
        c = sum((v.co for v in ring), Vector()) / len(ring)
        tip = bm.verts.new(c + ax * sgn * r * .7)
        for i in range(seg):
            vs = (ring[i], ring[(i + 1) % seg], tip) if sgn > 0 else (ring[(i + 1) % seg], ring[i], tip)
            bm.faces.new(vs)


def _bow_key(ob, amount=.1):
    ob.shape_key_add(name="Basis")
    k = ob.shape_key_add(name="bow")
    for v, kv in zip(ob.data.vertices, k.data):
        sx = max(0., 1 - (v.co.x / RIM_I[0]) ** 2)
        sz = max(0., 1 - (v.co.z / RIM_I[1]) ** 2)
        kv.co = v.co + Vector((0, -amount * sx * sz, 0))
    return k


def build_panel(col, name="GRATE"):
    mat = grate_iron()
    root = bpy.data.objects.new(name + "_PANEL", None)
    root.empty_display_size = .3
    col.objects.link(root)
    parts = {}
    bm = bmesh.new()
    ox, oz = RIM_O
    ix, iz = RIM_I
    y0, y1 = -.03, -.02
    outer = [(-ox, -oz), (ox, -oz), (ox, oz), (-ox, oz)]
    inner = [(-ix, -iz), (ix, -iz), (ix, iz), (-ix, iz)]
    vf = [[bm.verts.new((x, y, z)) for x, z in pts] for y in (y0, y1) for pts in (outer, inner)]
    o0, i0, o1, i1 = vf
    for k in range(4):
        k2 = (k + 1) % 4
        bm.faces.new((o0[k], o0[k2], i0[k2], i0[k]))
        bm.faces.new((o1[k2], o1[k], i1[k], i1[k2]))
        bm.faces.new((o0[k2], o0[k], o1[k], o1[k2]))
        bm.faces.new((i0[k], i0[k2], i1[k2], i1[k]))
    me = bpy.data.meshes.new(name + "_rim")
    bm.to_mesh(me)
    bm.free()
    rim = L.mesh_object(name + "_rim", me, col)
    L.bevel_mod(rim, .0015, 2)
    L.assign(rim, mat)
    rim.parent = root
    parts["rim"] = rim
    for nm, vertical in (("vbars", True), ("hbars", False)):
        bm = bmesh.new()
        for k in range(-3, 4):
            if vertical:
                x = k * VB_PITCH
                _bar(bm, (x, VB_Z, -iz - .014), (x, VB_Z, iz + .014), VB_R, rings=28)
            else:
                z = k * HB_PITCH
                _bar(bm, (-ix - .004, HB_Z, z), (ix + .004, HB_Z, z), HB_R, rings=36)
        me = bpy.data.meshes.new(name + "_" + nm)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        ob = L.mesh_object(name + "_" + nm, me, col)
        L.assign(ob, mat)
        ob.parent = root
        _bow_key(ob)
        parts[nm] = ob
    bm = bmesh.new()
    for i in range(-3, 4):
        for j in range(-3, 4):
            r = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=.0085)
            for v in r['verts']:
                v.co = Vector((v.co.x * 1.2, v.co.y * .8, v.co.z)) + Vector((i * VB_PITCH, (VB_Z + HB_Z) / 2, j * HB_PITCH))
    me = bpy.data.meshes.new(name + "_welds")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    welds = L.mesh_object(name + "_welds", me, col)
    L.assign(welds, mat)
    welds.parent = root
    _bow_key(welds)
    parts["welds"] = welds
    bolts = []
    bmesh_me = L.hex_bolt_mesh("grate_bolt")
    for i in range(20):
        x, z = bolt_pos(i)
        b = bpy.data.objects.new("%s_bolt%02d" % (name, i), bmesh_me)
        col.objects.link(b)
        b.parent = root
        b.location = (x, -.03, z)
        b.rotation_euler = (math.pi / 2, 0, .7 * i)
        L.assign(b, mat)
        bolts.append(b)
    parts["bolts"] = bolts
    return root, parts
