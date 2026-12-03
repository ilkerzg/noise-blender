import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector, Matrix

import pitlib as L
import figure as F
import shotkit as K
import build_pit as BP

SHOT, F0, F1_ = "C1o", 768, 959
GH_S = 1.3
PALM_OFF = Vector((.972, -.169, -.294))
KEYS = L.OPEN + "/glsl/build/climb-keys.json"


def load_keys():
    d = json.load(open(KEYS))
    draws = {x['f']: x for x in d['drawings']}
    return d, draws


def gpose(dr):
    off = Vector((BP.CLIMB_O.x, BP.CLIMB_O.z, BP.CLIMB_O.y))
    C = Vector(dr['C']) + off
    B = Matrix([Vector(c) for c in dr['B']]).transposed()
    return F.GPose(C, B, spine=dr['spine'], head=dr['head'], armL=dr['armL'], armR=dr['armR'],
                   legL=dr['legL'], legR=dr['legR'])

def gpose_at(draws, f):
    if f in draws:
        return gpose(draws[f])
    a, b = f - f % 2, f - f % 2 + 2
    if b not in draws:
        return gpose(draws[a])
    ga, gb = gpose(draws[a]), gpose(draws[b])
    t = (f - a) / 2.
    ga.C = ga.C.lerp(gb.C, t)
    ga.B = ga.B.to_quaternion().slerp(gb.B.to_quaternion(), t).to_matrix()
    return ga


HOLDS = {'legR': [(768, 959)], 'legL': [(768, 959)],
         'armR': [(768, 778), (808, 959)],
         'armL': [(768, 784), (860, 959)]}


def smooth_root(rig, windows=((794, 808, "rotation_euler"), (800, 818, "location"))):
    act = rig.animation_data.action
    for a, b, path in windows:
        for fc in L.fcurves(act):
            if fc.data_path != path:
                continue
            va, vb = fc.evaluate(a), fc.evaluate(b)
            kps = fc.keyframe_points
            for i in reversed([i for i, k in enumerate(kps) if a < k.co.x < b]):
                kps.remove(kps[i], fast=True)
            for f in range(a + 1, b):
                fc.keyframe_points.insert(f, va + (vb - va) * L.ease((f - a) / (b - a)), options={'FAST'})
            fc.update()
    L.log("smooth_root: hips eased over", windows)


def ik_targets(rig, col, draws, holds=None):
    tg = {}
    chains = {'armR': (F.ARM['R'][3], 'arm', 'R'), 'armL': (F.ARM['L'][3], 'arm', 'L'),
              'legR': (F.LEG['R'][3], 'leg', 'R'), 'legL': (F.LEG['L'][3], 'leg', 'L')}
    for key, (bone, kind, side) in chains.items():
        e = bpy.data.objects.new("IK_" + key, None)
        e.empty_display_size = .05
        col.objects.link(e)
        for f, dr in sorted(draws.items()):
            gp = gpose(dr)
            pts = gp.arm_points(side) if kind == 'arm' else gp.leg_points(side)
            e.location = L.gl(pts[2])
            e.keyframe_insert("location", frame=f)
        for fc in L.fcurves(e.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = 'LINEAR'
        c = rig.pose.bones[bone].constraints.new('IK')
        c.name = "IK_" + key
        c.target = e
        c.chain_count = 4
        c.use_tail = True
        c.use_stretch = False
        if holds:
            for f in range(min(draws), max(draws) + 2):
                w = max((L.ease((f - a + 4.) / 4.) * (1. - L.ease((f - b) / 4.)) for a, b in holds[key]), default=0.)
                c.influence = w
                c.keyframe_insert("influence", frame=f)
        tg[key] = e
    if holds:
        for fc in L.fcurves(rig.animation_data.action):
            if 'constraints' in fc.data_path and 'IK_' in fc.data_path:
                for k in fc.keyframe_points:
                    k.interpolation = 'LINEAR'
    return tg


def seat_feet(rig, tg, draws, w0=800., w1=852.):
    from mathutils.bvhtree import BVHTree
    sc = bpy.context.scene
    hand = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith("hand6_giant")]
    if not hand:
        return
    feet = {}
    for key in ('legR', 'legL'):
        fb = F.LEG[key[-1]][4]
        e = bpy.data.objects.new("TOE_" + key, None)
        e.empty_display_size = .03
        tg[key].users_collection[0].objects.link(e)
        c = rig.pose.bones[fb].constraints.new('DAMPED_TRACK')
        c.name, c.target, c.track_axis, c.influence = "SEAT_" + key, e, 'TRACK_Y', 0.
        feet[key] = (e, c, fb)
    report = []
    for f in range(int(w0) - 6, int(w1) + 10):
        w = L.ease((f - w0) / 6.) * (1. - L.ease((f - w1) / 8.))
        for key, (e, c, fb) in feet.items():
            c.influence = 0.
            c.keyframe_insert("influence", frame=f)
        if w <= 0:
            continue
        for it in range(6):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            vs, fs = [], []
            for m in hand:
                ev = m.evaluated_get(dg)
                me_ = ev.to_mesh()
                n0 = len(vs)
                vs += [ev.matrix_world @ v.co for v in me_.vertices]
                fs += [[n0 + i for i in p.vertices] for p in me_.polygons]
                ev.to_mesh_clear()
            bvh = BVHTree.FromPolygons(vs, fs)
            er = rig.evaluated_get(dg)
            for key, (e, c, fb) in feet.items():
                pb = er.pose.bones[fb]
                h, t = er.matrix_world @ pb.head, er.matrix_world @ pb.tail
                hh = bvh.ray_cast(h + Vector((0, 0, .4)), Vector((0, 0, -1)), 1.)[0]
                ht = bvh.ray_cast(t + Vector((0, 0, .4)), Vector((0, 0, -1)), 1.)[0]
                if hh is None or ht is None or h.z - .073 - hh.z > .25:
                    continue
                ik = tg[key]
                ik.location.z += (hh.z + .073 - h.z) * w
                ik.keyframe_insert("location", index=2, frame=f)
                e.location = (t.x, t.y, ht.z + .038)
                e.keyframe_insert("location", frame=f)
                c.influence = w
                c.keyframe_insert("influence", frame=f)
                if it == 5:
                    report.append((f, key, round(h.z - .073 - hh.z, 3), round(t.z - .038 - ht.z, 3)))
    for ob in [rig] + [v[0] for v in feet.values()] + list(tg.values()):
        if ob.animation_data and ob.animation_data.action:
            for fc in L.fcurves(ob.animation_data.action):
                if 'SEAT_' in fc.data_path or ob is not rig:
                    for k in fc.keyframe_points:
                        k.interpolation = 'LINEAR'
    worst = max((max(abs(a), abs(b)) for _, _, a, b in report), default=None)
    L.log("seat_feet: %d foot-drawings on the palm, worst heel/toe gap %s m" % (len(report), worst))
    for r in report[::6]:
        L.log("  seat", r)


def seat_contacts(rig, targets, step=6, iters=2):
    from mathutils.bvhtree import BVHTree
    sc = bpy.context.scene
    body = bpy.data.objects["MAN_body"]
    vg = {g.index: g.name for g in body.vertex_groups}
    sole = {s: [v.index for v in body.data.vertices
                if any(vg.get(g.group, "").startswith(("foot.", "toe")) and vg[g.group].endswith(s) and g.weight > .3
                       for g in v.groups)] for s in "LR"}
    hand = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith("hand6_giant")]

    def surface(tgt):
        if tgt.startswith(("palm", "fingers")):
            return hand
        if tgt.startswith("rung"):
            c = bpy.data.collections.get("BIRD_%d_parts" % int(tgt.split()[1]))
            return [o for o in c.all_objects if o.type == 'MESH'] if c else []
        return []
    report = []
    for e in targets:
        limb, f0 = e.name.split("_")[1] + "_" + e.name.split("_")[2], int(e.name.split("_")[-1])
        objs = surface(e["target"])
        if not limb.endswith("foot") or not objs:
            continue
        f1 = max(int(k.co.x) for fc in L.fcurves(rig.animation_data.action)
                 if fc.data_path.endswith('constraints["%s"].influence' % e.name)
                 for k in fc.keyframe_points if k.co.y > .999)
        for it in range(iters):
            gaps = []
            for f in range(f0, f1 + 1, step):
                sc.frame_set(f)
                dg = bpy.context.evaluated_depsgraph_get()
                vs, fs = [], []
                for m in objs:
                    ev = m.evaluated_get(dg)
                    me = ev.to_mesh()
                    n0 = len(vs)
                    vs += [ev.matrix_world @ v.co for v in me.vertices]
                    fs += [[n0 + i for i in p.vertices] for p in me.polygons]
                    ev.to_mesh_clear()
                bvh = BVHTree.FromPolygons(vs, fs)
                eb = body.evaluated_get(dg)
                me = eb.to_mesh()
                M = eb.matrix_world
                pts = [M @ me.vertices[i].co for i in sole[limb[0]]]
                eb.to_mesh_clear()
                lo = min(p.z for p in pts)
                best = None
                for p in pts:
                    if p.z > lo + .05:
                        continue
                    hit = bvh.ray_cast(p + Vector((0, 0, .3)), Vector((0, 0, -1)), .8)[0]
                    if hit is not None:
                        best = p.z - hit.z if best is None else min(best, p.z - hit.z)
                if best is not None:
                    gaps.append(best)
            if not gaps:
                break
            g = sorted(gaps)[len(gaps) // 2]
            for fc in L.fcurves(e.animation_data.action):
                if fc.data_path == "location" and fc.array_index == 2:
                    for k in fc.keyframe_points:
                        k.co.y -= g
                        k.handle_left.y -= g
                        k.handle_right.y -= g
                    fc.update()
            report.append((e.name, it, round(g * 100, 1), round((max(gaps) - min(gaps)) * 100, 1)))
    L.log("seat_contacts (window, pass, median gap cm, spread cm):", report)


def giant_hand(col, draws):
    import noise_assets as na
    lib = {e["id"] for e in na.library().get("assets", [])}
    if "hand6_giant" not in lib:
        L.log("giant hand: hand6_giant not in the library yet (the asset library)")
        return None
    src = na.append_asset("hand6_giant")
    if src.name not in [c.name for c in col.children]:
        col.children.link(src)
    rig = next((o for o in src.all_objects if o.type == 'ARMATURE'), None)
    meshes = [o for o in src.all_objects if o.type == 'MESH']
    mat = L.mat_porcelain("giant_porcelain", base=.84, crack_density=1.4, chip=1.0, dirt=.8, scale=.8)
    L.add_spill(mat)
    for m in meshes:
        m.data.materials.clear()
        m.data.materials.append(mat)
    import bmesh
    ys = [(m.matrix_world @ Vector(c)).y for m in meshes for c in m.bound_box]
    for m in meshes:
        bm = bmesh.new()
        bm.from_mesh(m.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if (m.matrix_world @ v.co).y > .03], context='VERTS')
        bm.to_mesh(m.data)
        bm.free()
    fd_a, up_a = Vector((0, -1, 0)), Vector((0, 0, 1))
    A = Matrix((fd_a.cross(up_a), fd_a, up_a)).transposed()
    scale = 1.0 / max(-min(ys), .05)
    root = bpy.data.objects.new("GIANT_ROOT", None)
    col.objects.link(root)
    for o in src.all_objects:
        if o.parent is None:
            o.parent = root
    fingers = [pb for pb in rig.pose.bones if pb.name.startswith(("thumb_", "f1_", "f2_", "f3_", "f4_", "f5_"))]
    fan = {"thumb": -2.5, "f1": -1.5, "f2": -.5, "f3": .5, "f4": 1.5, "f5": 2.5}
    root.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for m in meshes:
        ev = m.evaluated_get(dg)
        me_ = ev.to_mesh()
        pts += [ev.matrix_world @ v.co for v in me_.vertices]
        ev.to_mesh_clear()
    cen = sum(pts, Vector()) / len(pts)
    near = [p for p in pts if (p.xy - cen.xy).length < .25 * (max(p.y for p in pts) - min(p.y for p in pts))]
    palm_local = Vector((cen.x, cen.y, max(p.z for p in near)))
    L.log("giant hand: palm (root-local)", tuple(round(x, 3) for x in palm_local))
    for f, dr in sorted(draws.items()):
        gx, gy, gz, tilt, curl, spread = dr['giant']
        tilt *= 1. - L.ease((f - 782.) / 12.)
        Fd = Vector((-1, 0, 0))
        Np = Vector((0, math.cos(tilt), -math.sin(tilt)))
        Fd_b, Np_b = L.gl(Fd), L.gl(Np)
        Wm = Matrix((Fd_b.cross(Np_b), Fd_b, Np_b)).transposed()
        R = Wm @ A.inverted()
        M = Matrix.Translation(BP.CLIMB_O + L.gl((gx, gy, gz))) @ R.to_4x4() @ Matrix.Scale(scale, 4)
        root.matrix_world = Matrix.Translation(PALM_OFF) @ M
        root.keyframe_insert("location", frame=f)
        root.keyframe_insert("rotation_euler", frame=f)
        root.keyframe_insert("scale", frame=f)
        for pb in fingers:
            pb.rotation_mode = 'XYZ'
            base = pb.name.endswith("_01")
            k = fan[pb.name.split("_")[0]]
            stand = L.ease((f - 788.) / 8.) * (1. - L.ease((f - 880.) / 10.))
            sp = L.mix(spread, .05, stand)
            cu = L.mix(curl, min(curl, 0.), stand)
            pb.rotation_euler = (cu * (.35 if base else .6), 0, (sp - .5) * .14 * k if base else 0.)
            pb.keyframe_insert("rotation_euler", frame=f)
    sd = bpy.data.lights.new("palm_light", 'SPOT')
    sd.energy, sd.spot_size, sd.spot_blend, sd.shadow_soft_size = 70., math.radians(70), .6, .3
    sl = bpy.data.objects.new("palm_light", sd)
    col.objects.link(sl)
    sl.parent = root
    sl.location = palm_local + Vector((0, 0, 1.6 / scale))
    sl.visible_camera = False
    for ob in (root, rig):
        if ob.animation_data and ob.animation_data.action:
            for fc in L.fcurves(ob.animation_data.action):
                for k in fc.keyframe_points:
                    k.interpolation = 'LINEAR'
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=.13 * 1.3, radius2=.1 * 1.3, depth=1.0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, .5))
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > .5], cuts=12)
    me = bpy.data.meshes.new("giant_forearm")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    arm = L.mesh_object("giant_forearm", me, col)
    arm.data.materials.append(mat)
    arm.rotation_mode = 'QUATERNION'
    base = BP.climb((-.05, -3.2, .85))
    for f, dr in sorted(draws.items()):
        w = BP.climb(dr['giant'][:3]) + Vector((0, 0, -.04)) + PALM_OFF
        d = w - base
        arm.location = base
        arm.rotation_quaternion = d.normalized().to_track_quat('Z', 'Y')
        arm.scale = (1, 1, d.length)
        for p in ("location", "rotation_quaternion", "scale"):
            arm.keyframe_insert(p, frame=f)
    for fc in L.fcurves(arm.animation_data.action):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'
    return root


def birds(col, d):
    import noise_assets as na
    lib = {e["id"] for e in na.library().get("assets", [])}
    if "bird3w_rung" not in lib:
        L.log("birds: bird3w_rung not in the library yet (the asset library)")
        return []
    mat = L.mat_porcelain("bird_porcelain", base=.83, crack_density=1.2, chip=.9, dirt=.9, scale=.4)
    L.add_spill(mat)
    out = []
    span = 2 * BP.FLUE_HW + .08
    base = na.append_asset("bird3w_rung")
    b_objs = list(base.all_objects)
    for j in range(d['NBIRD']):
        sub = bpy.data.collections.new("BIRD_%d_parts" % j)
        col.children.link(sub)
        remap = {o: o.copy() for o in b_objs}
        for o, c in remap.items():
            sub.objects.link(c)
            if o.parent in remap:
                c.parent = remap[o.parent]
            for md in c.modifiers:
                if md.type == 'ARMATURE' and md.object in remap:
                    md.object = remap[md.object]
            if c.type == 'ARMATURE':
                c.animation_data_clear()
        objs = list(remap.values())
        meshes = [o for o in objs if o.type == 'MESH']
        rig = next((o for o in objs if o.type == 'ARMATURE'), None)
        for m in meshes:
            m.data.materials.clear()
            m.data.materials.append(mat)
        dims = max(m.dimensions.x for m in meshes)
        root = bpy.data.objects.new("BIRD_%d" % j, None)
        col.objects.link(root)
        for o in objs:
            if o.parent is None:
                o.parent = root
        s = span / max(dims, 1e-3)
        y = d['BIRD_Y'][j]
        root.location = BP.climb((d['XR'], y, d['BIRD_Z']))
        root.rotation_euler = (0, .05 * math.sin(j * 1.9 + .4), .04 * math.sin(j * 3.3))
        root.scale = (s, s, s)
        t0 = 864. + 2. * abs(j - 3.)
        crook = .07 * math.sin(j * 2.7 + 1.1)
        if rig:
            for f in range(F0, F1_ + 1, 2):
                if f < t0 - 2:
                    a = .85
                elif f < t0:
                    a = .85 + .12 * L.ease((f - t0 + 2.) / 2.)
                else:
                    a = L.mix(.97, crook, L.settle((f - t0) / 8.))
                rig["fold"] = max(a, 0.) / .97
                rig.keyframe_insert('["fold"]', frame=f)
                root.rotation_euler.y = .05 * math.sin(j * 1.9 + .4) + (min(a, 0.) if f >= t0 else 0.)
                root.keyframe_insert("rotation_euler", frame=f)
            for ob in (rig, root):
                for fc in L.fcurves(ob.animation_data.action):
                    for k in fc.keyframe_points:
                        k.interpolation = 'CONSTANT'
        out.append(root)
    return out


def trail(col, draws, rig):
    cu = bpy.data.curves.new("speck_trail", 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = .0016
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    sp = cu.splines.new('POLY')
    sp.points.add(3)
    ob = bpy.data.objects.new("speck_trail", cu)
    col.objects.link(ob)
    m = bpy.data.materials.new("speck_trail")
    m.use_nodes = True
    n = L.NT(m.node_tree)
    tc = n.node('ShaderNodeTexCoord')
    tc.object = bpy.data.objects[L.SPECK]
    dl = n.node('ShaderNodeVectorMath', operation='LENGTH')
    n.link(tc.outputs['Object'], dl.inputs[0])
    tlen = n.node('ShaderNodeValue')
    tlen.name = "trail_len"
    along = n.math('MINIMUM', n.math('DIVIDE', dl.outputs['Value'], n.math('MAXIMUM', tlen.outputs[0], .01)), 1.)
    fade = n.math('MULTIPLY', n.math('SUBTRACT', 1., along), n.math('SUBTRACT', 1., along))
    on = n.node('ShaderNodeValue')
    on.name = "trail_on"
    cov = n.math('MULTIPLY', fade, on.outputs[0])
    cc = n.node('ShaderNodeCombineColor')
    n.link(cov, cc.inputs[2])
    tr = n.node('ShaderNodeBsdfTransparent')
    out = n.node('ShaderNodeOutputMaterial')
    n.link(tr.outputs[0], out.inputs['Surface'])
    import noise_passes as npx
    npx.write_aov(m, "amber", socket=cc.outputs[0])
    cu.materials.append(m)
    ob.visible_shadow = False
    ob.visible_diffuse = ob.visible_glossy = ob.visible_transmission = ob.visible_volume_scatter = False
    sc = bpy.context.scene
    bead = F.bead_object(rig)
    fs = sorted(draws)
    beads = {}
    for f in fs:
        sc.frame_set(f)
        beads[f] = bead.matrix_world.translation.copy()
    for i, f in enumerate(fs):
        pts = [beads[fs[max(i - k, 0)]] for k in range(4)]
        speed = (beads[f] - beads[fs[max(i - 1, 0)]]).length * 12.
        v = L.smoothstep(.9, 2.2, speed) if f >= 696 else 0.
        for k, p in enumerate(pts):
            sp.points[k].co = (*p, 1.)
            sp.points[k].keyframe_insert("co", frame=f)
        on.outputs[0].default_value = v
        on.outputs[0].keyframe_insert("default_value", frame=f)
        tlen.outputs[0].default_value = sum((pts[k] - pts[k + 1]).length for k in range(3))
        tlen.outputs[0].keyframe_insert("default_value", frame=f)
    for idb in (cu, m.node_tree):
        for fc in L.fcurves(idb.animation_data.action):
            for k in fc.keyframe_points:
                k.interpolation = 'CONSTANT'
    return ob


def climb_light(sc):
    col = L.collection("CLIMB_LIGHT")
    specs = [
        ("flue_down", 'AREA', (BP.XR, BP.BAY_Y + .45, BP.YG - .35), (BP.XR, BP.BAY_Y + .2, BP.SILL), 260., (1.0, .5)),
        ("bay_graze", 'AREA', (BP.XR + .4, BP.BAY_Y - 4.5, 9.6), (BP.XR, BP.BAY_Y, 4.0), 2700., (3.0, 3.0)),
        ("heap_bounce", 'AREA', (BP.XR - .3, BP.BAY_Y - 3.2, .6), (BP.XR, BP.BAY_Y, 3.2), 800., (4.0, 2.0)),
    ]
    for name, kind, loc, aim, energy, size in specs:
        ld = bpy.data.lights.new(name, kind)
        ld.shape = 'RECTANGLE'
        ld.size, ld.size_y = size
        ld.energy = energy
        ld.color = (1., 1., 1.)
        ob = bpy.data.objects.new(name, ld)
        col.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .06
    for ob in sc.objects:
        if ob.type == 'LIGHT':
            ob.visible_camera = False


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, SHOT, name=SHOT)
    sc.cycles.samples = 256
    K.append_collection(L.SETS + "/pit.blend", "PIT")
    sc.world = bpy.data.worlds.new("pit_world")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Strength"].default_value = .012
    d, draws = load_keys()
    rig = K.man("MAN")
    L.log("man: heart prop", "heart" in rig.keys())
    rigs = L.collection("RIG_CTRL")
    contacts = F.staged_contacts(SHOT)
    tg, ikt = None, None
    if contacts:
        st = json.load(open(L.SETS + "/staging.json"))["shots"][SHOT]
        T0 = Matrix.Translation(st["CHAR_ROOT"]["location"]) @ Matrix.Rotation(st["CHAR_ROOT"]["rot_z"], 4, 'Z')
        lift = {int(f): Vector(v) for f, v in st["lift"].items()}
        F.use_staged(rig, SHOT, range(F0, F1_ + 1), T0, lift)
        ikt = F.contact_ik(rig, rigs, contacts, T0, lift, frames=range(806, F1_ + 1))
    else:
        act = F.perform(rig, SHOT, range(F0, F1_ + 1), lambda f: gpose_at(draws, f), mode='yaw', fref=768)
        smooth_root(rig)
        tg = ik_targets(rig, rigs, draws, HOLDS if act else None)
    sp = F.speck_empty(rig, sc.collection)
    K.bind_spill(sp)
    K.key_bead(rig, SHOT, level_fn=L.climb_speck_level, flicker=False)
    K.speck_light(rig, sc.collection, L.climb_speck_level, watts=1.5)
    L.key_speck_scene(sc, L.climb_speck_level, lambda f: 1. + .35 * L.smoothstep(768., 959., f))
    props = L.collection("PROPS")
    giant_hand(props, draws)
    birds(props, d)
    trail(props, draws, rig)
    if ikt:
        seat_contacts(rig, ikt)
    if tg:
        seat_feet(rig, tg, draws)
    cam = L.make_camera(d['K'])
    for i, f in enumerate(range(F0, F1_ + 1)):
        cx, cy, cz, pitch = d['cams'][i]
        yaw = d['yaw'][i]
        fw = Vector((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)))
        L.key_camera(cam, f, BP.CLIMB_O + L.gl((cx, cy, cz)), L.gl(fw))
    L.linear_keys(cam)
    dof = cam.data.dof
    dof.use_dof = True
    dof.aperture_fstop = 2.8
    dof.focus_object = F.bead_object(rig)
    climb_light(sc)
    palm = K.anchor("PALM", (0, 0, 0))
    for f, dr in sorted(draws.items()):
        palm.location = BP.climb(dr['giant'][:3]) + L.gl((-.33 * GH_S, .04, 0.)) + PALM_OFF
        palm.keyframe_insert("location", frame=f)
    L.linear_keys(palm)
    top = d['BIRD_S'] * .441
    rungs = K.anchor("RUNGS", BP.climb((d['XR'], d['BIRD_Y'][3] + top, d['BIRD_Z'])))
    hand_y = gpose(draws[924]).arm_points('R')[3].y - BP.CLIMB_O.z
    j = min(range(d['NBIRD']), key=lambda k: abs(d['BIRD_Y'][k] + top - hand_y))
    rung = K.anchor("RUNG", BP.climb((d['XR'], d['BIRD_Y'][j] + top, d['BIRD_Z'])))
    K.finish(sc, SHOT, rig, anchors={"PALM": palm, "RUNGS": rungs, "RUNG": rung}, display={"fig_expo": .29})


if __name__ == "__main__":
    main()
