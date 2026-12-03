import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector

import pitlib as L
import walls as W

SW, CEIL, TOP = 1.35, 10.0, 50.0


def iron():
    return L.mat_iron("shaft_iron", base=.06, rust=.55, streak=1.2, tex="ph:rusty_metal_02", tex_scale=.5)


def box(bm, c, h, rot=None):
    r = bmesh.ops.create_cube(bm, size=1.0)
    for v in r['verts']:
        v.co = Vector((v.co.x * 2 * h[0], v.co.y * 2 * h[1], v.co.z * 2 * h[2]))
        if rot:
            v.co = rot @ v.co
        v.co += Vector(c)
    return r


def build(col):
    mat = iron()
    objs = []
    for n_in in (Vector((-1, 0, 0)), Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 1, 0))):
        u = Vector((0, 0, 1)).cross(n_in)
        o = -n_in * SW - u * SW + Vector((0, 0, CEIL))
        S = W.plane_surface(o, u, (0, 0, 1))
        nm = "shaft_w%+d%+d" % (int(n_in.x), int(n_in.y))
        ribs = [v - CEIL for v in [CEIL + 1.2 + 2.4 * k for k in range(20)] if v < TOP - 1.0]
        objs += W.riveted_surface(nm, col, S, (0, 2 * SW), (0, TOP - CEIL), plate=(.9, 1.2), stagger=False,
                                  rivet_pitch=.15, rivet_inset=.04, ribs=ribs, rib_size=(.09, .07, .01), mat=mat,
                                  seed=hash(nm) & 0xffff, du=.45, dv=.6)
    bm = bmesh.new()
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * (SW - .08), sy * (SW - .01)
            box(bm, (sx * (SW - .08), sy * (SW - .012), (CEIL + TOP) / 2), (.08, .012, (TOP - CEIL) / 2))
            box(bm, (sx * (SW - .012), sy * (SW - .08), (CEIL + TOP) / 2), (.012, .08, (TOP - CEIL) / 2))
    for sx in (-1, 1):
        box(bm, (sx * (SW - .07), 0, TOP - .225), (.07, SW, .225))
        box(bm, (0, sx * (SW - .07), TOP - .225), (SW - .14, .07, .225))
    me = bpy.data.meshes.new("shaft_frame")
    bm.to_mesh(me)
    bm.free()
    fr = L.mesh_object("shaft_frame", me, col)
    L.bevel_mod(fr, .004, 2)
    L.assign(fr, mat)
    objs.append(fr)
    pts, rots = [], []
    for sx in (-1, 1):
        for sy in (-1, 1):
            z = CEIL + .1
            while z < TOP - .5:
                pts.append(Vector((sx * (SW - .1), sy * (SW - .024), z))); rots.append(Vector((0, -sy, 0)))
                pts.append(Vector((sx * (SW - .024), sy * (SW - .1), z))); rots.append(Vector((-sx, 0, 0)))
                z += .15
    for sx in (-1, 1):
        for k in range(18):
            t = -SW + .15 + k * .15
            pts.append(Vector((sx * (SW - .14), t, TOP - .1))); rots.append(Vector((-sx, 0, 0)))
            pts.append(Vector((t, sx * (SW - .14), TOP - .1))); rots.append(Vector((0, -sx, 0)))
            pts.append(Vector((sx * (SW - .14), t, TOP - .35))); rots.append(Vector((-sx, 0, 0)))
            pts.append(Vector((t, sx * (SW - .14), TOP - .35))); rots.append(Vector((0, -sx, 0)))
    eul = [n.to_track_quat('Z', 'Y').to_euler('XYZ')[:] for n in rots]
    src = bpy.data.objects.get("rivet_src")
    objs.append(L.point_cloud_object("shaft_frame_rivets", col, pts, eul, [1.0] * len(pts),
                                     group=L.gn_instancer("inst_rivet", src)))
    bm = bmesh.new()
    for sx in (-1, 1):
        box(bm, (sx * (SW + 3), 0, TOP + .1), (3, SW + 6, .1))
        box(bm, (0, sx * (SW + 3), TOP + .1), (SW, 3, .1))
    me = bpy.data.meshes.new("hall_floor")
    bm.to_mesh(me)
    bm.free()
    hf = L.mesh_object("hall_floor", me, col)
    L.assign(hf, mat)
    objs.append(hf)
    bm = bmesh.new()
    box(bm, (-.05, 0, -1.15), (.035, 1.16, 1.15))
    for k in range(4):
        box(bm, (-.1, 0, -.3 - .6 * k), (.04, 1.12, .04))
    box(bm, (-.1, 1.08, -1.15), (.04, .04, 1.12))
    box(bm, (-.1, -1.08, -1.15), (.04, .04, 1.12))
    for y in (-.8, 0., .8):
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=.045, radius2=.045, depth=.22)
        for v in r['verts']:
            v.co = Vector((v.co.x, v.co.z, v.co.y)) + Vector((0, y, 0))
    me = bpy.data.meshes.new("trap_leaf")
    bm.to_mesh(me)
    bm.free()
    leaf = L.mesh_object("trap_leaf", me, col)
    leaf.location = (SW - .16, 0, TOP - .3)
    leaf.rotation_euler = (0, -.16, 0)
    L.bevel_mod(leaf, .006, 2)
    L.assign(leaf, L.mat_iron("leaf_iron", base=.09, rust=.4, paint=.5, tex="ph:metal_plate_02", tex_scale=.5))
    objs.append(leaf)
    me = bpy.data.meshes.new("hall_sky")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=40)
    bm.to_mesh(me)
    bm.free()
    sky = L.mesh_object("hall_sky", me, col)
    sky.location = (0, 0, TOP + 24)
    sky.rotation_euler = (math.pi, 0, 0)
    m = bpy.data.materials.new("hall_glow")
    m.use_nodes = True
    n = L.NT(m.node_tree)
    tc = n.node('ShaderNodeTexCoord')
    sep = n.node('ShaderNodeSeparateXYZ')
    n.link(tc.outputs['Object'], sep.inputs[0])
    gx = n.ramp(n.math('ABSOLUTE', n.math('SUBTRACT', n.math('FRACT', n.math('MULTIPLY', sep.outputs[0], .25)), .5)), .44, .5)
    gy = n.ramp(n.math('ABSOLUTE', n.math('SUBTRACT', n.math('FRACT', n.math('MULTIPLY', sep.outputs[1], .25)), .5)), .44, .5)
    grid = n.math('MAXIMUM', gx, gy)
    strength = n.math('MULTIPLY', n.math('SUBTRACT', 1.0, n.math('MULTIPLY', grid, .55)), 4.0)
    em = n.node('ShaderNodeEmission', inputs={'Color': (1, 1, 1, 1)})
    n.link(strength, em.inputs['Strength'])
    out = n.node('ShaderNodeOutputMaterial')
    n.link(em.outputs[0], out.inputs['Surface'])
    L.assign(sky, m)
    objs.append(sky)
    ld = bpy.data.lights.new("hall_light", 'AREA')
    ld.shape, ld.size = 'SQUARE', 2.4
    ld.energy = 300.
    ld.spread = math.radians(70)
    lo = bpy.data.objects.new("hall_light", ld)
    lo.location = (0, 0, TOP + .6)
    col.objects.link(lo)
    me = bpy.data.meshes.new("shaft_haze")
    bm = bmesh.new()
    box(bm, (0, 0, (CEIL + TOP) / 2), (SW - .02, SW - .02, (TOP - CEIL) / 2))
    bm.to_mesh(me)
    bm.free()
    hz = L.mesh_object("shaft_haze", me, col)
    L.assign(hz, L.mat_haze("shaft_haze", density=.002, anisotropy=.55))
    objs.append(hz)
    return objs


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, f0=528, f1=575, name="shaft")
    col = L.collection("SHAFT")
    protos = L.collection("PROTOS")
    src = bpy.data.objects.new("rivet_src", L.rivet_mesh())
    protos.objects.link(src)
    L.assign(src, iron())
    protos.hide_render = True
    build(col)
    L.save(L.SETS + "/shaft.blend")


if __name__ == "__main__":
    main()
