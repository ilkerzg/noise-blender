import json
import math
import os

import bpy
from mathutils import Matrix, Vector, Quaternion

import pitlib as L

PELVIS_Y = .92
UPARM, FOREARM, THIGH, SHIN = .28, .25, .43, .42
NECK_BASE = Vector((0, .52, 0))
BEAD = Vector((0, .345, -.118))
V3 = L.OPEN + "/shader/char/assets/noise-man.blend"
NC_ASSET = L.ASSETS + "/char/noise-man.blend"


def add_man(name="MAN", collection="CHAR", h=0.0):
    if os.path.exists(NC_ASSET):
        import noise_char as nc
        rig = nc.add_man(name=name, h=h, collection=collection, lod="hero")
        return rig
    return _standin(name, collection)


def _standin(name, collection):
    col = L.collection(collection)
    sub = L.collection(name, col)
    with bpy.data.libraries.load(V3, link=False) as (src, dst):
        dst.objects = ["rig", "body"]
    rig, body = dst.objects
    sub.objects.link(rig)
    sub.objects.link(body)
    rig.name, body.name = name + "_rig", name + "_body"
    body.parent = rig
    for md in body.modifiers:
        if md.type == 'ARMATURE':
            md.object = rig
    kb = body.data.shape_keys.key_blocks
    for k in ("porcelain", "egg"):
        if k in kb:
            kb[k].value = 1.0
    sub_mod = body.modifiers.new("subd", 'SUBSURF')
    sub_mod.levels, sub_mod.render_levels = 1, 2
    mat = L.mat_porcelain("man_porcelain", base=.84, crack_density=.6, chip=.3, dirt=.35, scale=.5)
    body.data.materials.clear()
    body.data.materials.append(mat)
    rig["h"] = 0.0
    bead = bpy.data.objects.new(name + "_bead", _sphere_mesh("bead_mesh", .0125))
    sub.objects.link(bead)
    bead.parent = rig
    bead.parent_type = 'BONE'
    bead.parent_bone = "bead"
    bead.matrix_parent_inverse = Matrix.Identity(4)
    bead.location = (0, -rig.data.bones["bead"].length, 0)
    bead.data.materials.append(L.mat_simple("bead_standin", (.6, .6, .6), rough=.2, emit=(1, 1, 1), strength=0.))
    rig["bead_standin"] = True
    return rig


def _sphere_mesh(name, r):
    import bmesh
    me = bpy.data.meshes.get(name)
    if me:
        return me
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def body(rig):
    for ob in rig.children_recursive:
        if ob.type == 'MESH' and ob.name.endswith("_body"):
            return ob
    for ob in rig.children_recursive:
        if ob.type == 'MESH' and "body" in ob.name:
            return ob
    return None


def bead_object(rig):
    try:
        import noise_char as nc
        if not rig.get("bead_standin"):
            return nc.bead(rig)
    except ImportError:
        pass
    return bpy.data.objects[rig.name.replace("_rig", "_bead")]


def speck_empty(rig, col):
    sp = bpy.data.objects.get(L.SPECK) or bpy.data.objects.new(L.SPECK, None)
    if sp.name not in col.objects:
        col.objects.link(sp)
    c = sp.constraints.new('COPY_LOCATION')
    c.target = bead_object(rig)
    sp.empty_display_size = .05
    return sp


def Ryz(a):
    c, s = math.cos(a), math.sin(a)
    return Matrix(((1, 0, 0), (0, c, -s), (0, s, c)))


def Rxy(a):
    c, s = math.cos(a), math.sin(a)
    return Matrix(((c, -s, 0), (s, c, 0), (0, 0, 1)))


def Rxz(a):
    c, s = math.cos(a), math.sin(a)
    return Matrix(((c, 0, -s), (0, 1, 0), (s, 0, c)))


P3 = Matrix(((1, 0, 0), (0, 0, 1), (0, 1, 0)))


def limb_dir(p, r, sx):
    return Vector((sx * math.sin(r), -math.cos(r) * math.cos(p), -math.cos(r) * math.sin(p)))


class GPose:

    def __init__(self, C, B, spine=(0, 0), head=(0, 0), armL=(.02, .07, .12), armR=(.02, .07, .12),
                 legL=(0, .01, 0), legR=(0, .01, 0), bob=0.):
        self.C, self.B = Vector(C), Matrix(B)
        self.spine, self.head = tuple(spine), tuple(head)
        self.armL, self.armR, self.legL, self.legR = tuple(armL), tuple(armR), tuple(legL), tuple(legR)
        self.bob = bob

    def c2p(self):
        return Ryz(-self.spine[0]) @ Rxy(-self.spine[1])

    def h2c(self):
        return Ryz(self.head[0]) @ Rxz(self.head[1])

    def world(self, q):
        return self.C + self.B @ (Vector(q) + Vector((0, self.bob, 0)))

    def chest_world(self, c):
        return self.world(self.c2p() @ Vector(c))

    def bead(self):
        return self.chest_world(BEAD)

    def arm_points(self, side):
        sx = 1. if side == 'R' else -1.
        A = self.armR if side == 'R' else self.armL
        S = Vector((.172 * sx, .425, .005))
        E = S + limb_dir(A[0], A[1], sx) * UPARM
        fd = limb_dir(A[0] + A[2], A[1] * .6, sx)
        Wr = E + fd * FOREARM
        return [self.chest_world(x) for x in (S, E, Wr, Wr + fd * .085, Wr + fd * .17)]

    def leg_points(self, side):
        sx = 1. if side == 'R' else -1.
        Lg = self.legR if side == 'R' else self.legL
        H = Vector((.082 * sx, -.02, 0))
        K = H + limb_dir(Lg[0], Lg[1], sx) * THIGH
        sp = Lg[0] - Lg[2]
        An = K + limb_dir(sp, Lg[1], sx) * SHIN
        fr = Ryz(-sp * .7)
        sole = An + fr @ Vector((0, -.075, -.055))
        toe = An + fr @ Vector((0, -.075, -.16))
        return [self.world(x) for x in (H, K, An, sole, toe)]

    def dirs_local(self):
        out = {}
        M = self.c2p()
        for side, sx, A in (('R', 1., self.armR), ('L', -1., self.armL)):
            out['uparm' + side] = M @ limb_dir(A[0], A[1], sx)
            out['farm' + side] = M @ limb_dir(A[0] + A[2], A[1] * .6, sx)
        for side, sx, Lg in (('R', 1., self.legR), ('L', -1., self.legL)):
            out['thigh' + side] = limb_dir(Lg[0], Lg[1], sx)
            out['shin' + side] = limb_dir(Lg[0] - Lg[2], Lg[1], sx)
            out['footrot' + side] = Ryz(-(Lg[0] - Lg[2]) * .7)
        return out


SPINE = ["spine05", "spine04", "spine03", "spine02", "spine01"]
NECK = ["neck01", "neck02", "neck03"]
ARM = {'R': ("upperarm01.L", "upperarm02.L", "lowerarm01.L", "lowerarm02.L", "wrist.L"),
       'L': ("upperarm01.R", "upperarm02.R", "lowerarm01.R", "lowerarm02.R", "wrist.R")}
LEG = {'R': ("upperleg01.L", "upperleg02.L", "lowerleg01.L", "lowerleg02.L", "foot.L"),
       'L': ("upperleg01.R", "upperleg02.R", "lowerleg01.R", "lowerleg02.R", "foot.R")}


def _rot_to(rest3, d):
    r = (rest3 @ Vector((0, 1, 0))).normalized()
    return r.rotation_difference(d.normalized()).to_matrix() @ rest3


def _slerp_m(M, t):
    return Quaternion().slerp(M.to_quaternion(), t).to_matrix()


def pose_rig(rig, gp, root_z=None):
    bones = rig.data.bones
    rz = root_z if root_z is not None else bones["root"].head_local.z
    Bw = P3 @ gp.B @ P3
    Mw = Matrix.Translation(L.gl(gp.C) + Bw @ Vector((0, 0, gp.bob))) @ Bw.to_4x4() @ Matrix.Translation((0, 0, -rz))
    rig.matrix_world = Mw
    want = {}
    C2P = P3 @ gp.c2p() @ P3
    H2C = P3 @ gp.h2c() @ P3
    for i, b in enumerate(SPINE):
        want[b] = _slerp_m(C2P, (i + 1) / len(SPINE)) @ bones[b].matrix_local.to_3x3()
    for i, b in enumerate(NECK):
        want[b] = C2P @ _slerp_m(H2C, (i + 1) / (len(NECK) + 1)) @ bones[b].matrix_local.to_3x3()
    want["head"] = C2P @ H2C @ bones["head"].matrix_local.to_3x3()
    d = gp.dirs_local()
    for side in ('R', 'L'):
        u1, u2, l1, l2, wr = ARM[side]
        up = P3 @ d['uparm' + side]
        fa = P3 @ d['farm' + side]
        for b in (u1, u2):
            want[b] = _rot_to(bones[b].matrix_local.to_3x3(), up)
        for b in (l1, l2, wr):
            want[b] = _rot_to(bones[b].matrix_local.to_3x3(), fa)
        t1, t2, s1, s2, ft = LEG[side]
        th = P3 @ d['thigh' + side]
        sh = P3 @ d['shin' + side]
        for b in (t1, t2):
            want[b] = _rot_to(bones[b].matrix_local.to_3x3(), th)
        for b in (s1, s2):
            want[b] = _rot_to(bones[b].matrix_local.to_3x3(), sh)
        want[ft] = (P3 @ d['footrot' + side] @ P3) @ bones[ft].matrix_local.to_3x3()
    pose = {}
    for b in sorted(bones, key=lambda x: len(x.parent_recursive)):
        rest = b.matrix_local
        if b.parent:
            base = pose[b.parent.name] @ b.parent.matrix_local.inverted() @ rest
        else:
            base = rest.copy()
        if b.name in want:
            des = want[b.name].to_4x4()
            des.translation = base.translation
            basis = base.inverted() @ des
        else:
            basis = Matrix.Identity(4)
        pose[b.name] = base @ basis
        pb = rig.pose.bones[b.name]
        if b.name in want:
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = basis.to_quaternion()
            pb.location = (0, 0, 0)
    return pose


def key_rig(rig, f, interp='CONSTANT'):
    rig.keyframe_insert("location", frame=f)
    rig.keyframe_insert("rotation_euler", frame=f)
    for b in SPINE + NECK + ["head"] + [x for s in 'RL' for x in ARM[s] + LEG[s]]:
        rig.pose.bones[b].keyframe_insert("rotation_quaternion", frame=f)


def drive(rig, frames, pose_fn, twos=True, root_on_ones=None):
    rig.rotation_mode = 'XYZ'
    prev = None
    for f in frames:
        ft = f - (f % 2) if twos else f
        gp = pose_fn(ft)
        if root_on_ones:
            r = root_on_ones(f)
            gp.C, gp.B = r.C, r.B
        pose_rig(rig, gp)
        if prev is not None:
            e = rig.matrix_world.to_euler('XYZ', prev)
            rig.rotation_euler = e
        prev = rig.rotation_euler.copy()
        key_rig(rig, f)
    ad = rig.animation_data
    for fc in L.fcurves(ad.action):
        on_ones = root_on_ones is not None and fc.data_path in ("location", "rotation_euler")
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR' if (on_ones or not twos) else 'CONSTANT'


MOTIONS = L.ASSETS + "/motions"


def fig_matrix(rig, gp):
    rz = rig.data.bones["root"].head_local.z
    Bw = P3 @ gp.B @ P3
    return Matrix.Translation(L.gl(gp.C) + Bw @ Vector((0, 0, gp.bob))) @ Bw.to_4x4() @ Matrix.Translation((0, 0, -rz))


def use_motion(rig, shot, frames, pose_fn, mode='yaw', fref=None, root_on_ones=None):
    import motion_fit
    act = motion_fit.load_action("%s/%s.blend" % (MOTIONS, shot), shot)
    motion_fit.set_action(rig, act)
    sc = bpy.context.scene
    rig.rotation_mode = 'XYZ'
    rig.matrix_world = Matrix.Identity(4)
    R0 = rig.data.bones["root"].matrix_local
    roots = {}
    for f in frames:
        sc.frame_set(f)
        ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        roots[f] = ev.pose.bones["root"].matrix.copy()
    yaw = 0.
    if mode == 'yaw':
        fref = fref if fref is not None else frames[-1]
        fa = roots[fref].to_3x3() @ Vector((0, 1, 0))
        gp = pose_fn(fref - fref % 2)
        ft = L.gl(-gp.B.col[2])
        yaw = math.atan2(ft.y, ft.x) - math.atan2(fa.y, fa.x)
    Rz = Matrix.Rotation(yaw, 4, 'Z')
    prev = None
    for f in frames:
        gp = pose_fn(f)
        if root_on_ones:
            r = root_on_ones(f)
            gp.C, gp.B = r.C, r.B
        want = fig_matrix(rig, gp) @ R0
        if mode == 'full':
            M = want @ roots[f].inverted()
        else:
            M = Matrix.Translation(want.translation - (Rz @ roots[f]).translation) @ Rz
        rig.matrix_world = M
        if prev is not None:
            rig.rotation_euler = M.to_euler('XYZ', prev)
        prev = rig.rotation_euler.copy()
        rig.keyframe_insert("location", frame=f)
        rig.keyframe_insert("rotation_euler", frame=f)
    for fc in L.fcurves(act):
        if fc.data_path in ("location", "rotation_euler"):
            for k in fc.keyframe_points:
                k.interpolation = 'LINEAR' if root_on_ones else 'CONSTANT'
    L.log("motion", shot, "on", rig.name, "mode", mode, "yaw %.1f deg" % math.degrees(yaw))
    return act


def perform(rig, shot, frames, pose_fn, mode='yaw', fref=None, root_on_ones=None):
    if os.path.exists("%s/%s.blend" % (MOTIONS, shot)):
        return use_motion(rig, shot, frames, pose_fn, mode, fref, root_on_ones)
    drive(rig, frames, pose_fn, twos=True, root_on_ones=root_on_ones)
    return None


def staged_contacts(shot):
    path = "%s/%s.json" % (MOTIONS, shot)
    if not os.path.exists(path):
        return None
    a = json.load(open(path)).get("actions", {}).get(shot, {})
    return a.get("contacts") or a.get("meta", {}).get("contacts")


def use_staged(rig, shot, frames, T0, lift):
    import motion_fit
    act = motion_fit.load_action("%s/%s.blend" % (MOTIONS, shot), shot)
    motion_fit.set_action(rig, act)
    rig.rotation_mode = 'XYZ'
    for f in frames:
        rig.matrix_world = Matrix.Translation(lift.get(f, Vector())) @ T0
        rig.keyframe_insert("location", frame=f)
        rig.keyframe_insert("rotation_euler", frame=f)
    for fc in L.fcurves(act):
        if fc.data_path in ("location", "rotation_euler"):
            for k in fc.keyframe_points:
                k.interpolation = 'LINEAR'
    L.log("motion", shot, "staged on", rig.name)
    return act


LIMB_IK = {"L_hand": ARM['R'][3], "R_hand": ARM['L'][3], "L_foot": LEG['R'][3], "R_foot": LEG['L'][3]}
FOOT_BONE = {"L_foot": LEG['R'][4], "R_foot": LEG['L'][4]}


def contact_ik(rig, col, contacts, T0, lift, frames=None, blend=4., v_max=.015, lock_deg=15.):
    sc = bpy.context.scene
    f_a = min([c["f0"] for c in contacts] + ([frames[0]] if frames else []))
    f_b = max([c["f1"] for c in contacts] + ([frames[-1]] if frames else []))
    lo, hi = f_a - int(blend) - 1, f_b + int(blend) + 1
    pts, rots = {}, {}
    for f in range(lo, hi + 1):
        sc.frame_set(f)
        ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for limb, bone in LIMB_IK.items():
            pts[limb, f] = ev.pose.bones[bone].tail.copy()
            if limb.endswith("foot"):
                rots[limb, f] = ev.pose.bones[FOOT_BONE[limb]].matrix.to_quaternion()

    def planted_runs(limb, f0, f1):
        runs, run = [], None
        for f in range(f0, f1 + 2):
            if f <= f1 and (pts[limb, min(f + 1, hi)] - pts[limb, max(f - 1, lo)]).length / 2. < v_max:
                run = (run[0], f) if run else (f, f)
            elif run:
                runs.append(run)
                run = None
        return [r for r in runs if r[1] - r[0] >= 2]
    trims, locks = [], []
    wins = []
    for c in sorted(contacts, key=lambda c: (c["f0"], c["limb"])):
        limb, f0, f1 = c["limb"], int(c["f0"]), int(c["f1"])
        runs = planted_runs(limb, f0, f1)
        a, b = runs[0] if runs else (f0, f1)
        wins.append((limb, a, b, c))
        if (a, b) != (f0, f1):
            trims.append((limb, f0, f1, a, b))
    autos = []
    if frames:
        for limb in ("L_foot", "R_foot"):
            busy = {f for l2, a, b, _ in wins if l2 == limb for f in range(a - int(blend) - 1, b + int(blend) + 2)}
            for a, b in planted_runs(limb, frames[0], frames[-1]):
                free = [f for f in range(a, b + 1) if f not in busy]
                if len(free) >= 3 and free[-1] - free[0] == len(free) - 1:
                    wins.append((limb, free[0], free[-1], {"target": "auto"}))
                    autos.append((limb, free[0], free[-1]))
    out = []
    for limb, f0, f1, c in wins:
        a, b = f0, f1
        p = sum((pts[limb, f] for f in range(a, b + 1)), Vector()) / (b - a + 1)
        lock = None
        if limb.endswith("foot"):
            qs = [rots[limb, f] for f in range(a, b + 1)]
            qs = [q if q.dot(qs[0]) >= 0 else -q for q in qs]
            qm = Quaternion((sum(q.w for q in qs), sum(q.x for q in qs), sum(q.y for q in qs), sum(q.z for q in qs)))
            qm.normalize()
            spread = max(math.degrees(qm.rotation_difference(q).angle) for q in qs)
            lock = (T0.to_quaternion() @ qm) if spread < lock_deg else None
            locks.append((limb, a, round(spread, 1), lock is not None))
        e = bpy.data.objects.new("IK_%s_%d" % (limb, f0), None)
        e.empty_display_size = .04
        col.objects.link(e)
        e["target"] = str(c.get("target", ""))
        if lock is not None:
            e.rotation_mode = 'QUATERNION'
            e.rotation_quaternion = lock
        for f in range(lo, hi + 1):
            e.location = Matrix.Translation(lift.get(f, Vector())) @ T0 @ p
            e.keyframe_insert("location", frame=f)
        con = rig.pose.bones[LIMB_IK[limb]].constraints.new('IK')
        con.name = e.name
        con.target = e
        con.chain_count = 4
        con.use_tail = True
        con.use_stretch = False
        cons = [con]
        if lock is not None:
            cr = rig.pose.bones[FOOT_BONE[limb]].constraints.new('COPY_ROTATION')
            cr.name = "ROT_" + e.name[3:]
            cr.target = e
            cons.append(cr)
        for f in range(lo, hi + 1):
            for cn in cons:
                cn.influence = L.ease((f - f0 + blend) / blend) * (1. - L.ease((f - f1) / blend))
                cn.keyframe_insert("influence", frame=f)
        out.append(e)
    for ob in out + [rig]:
        for fc in L.fcurves(ob.animation_data.action):
            if ob is not rig or ('constraints' in fc.data_path and ('IK_' in fc.data_path or 'ROT_' in fc.data_path)):
                for k in fc.keyframe_points:
                    k.interpolation = 'LINEAR'
    L.log("contact IK:", len(out), "windows; trimmed to the planted frames:", trims, "; auto (uncovered plants):", autos)
    L.log("contact IK: foot rotation locks (limb, f0, turn deg, locked):", locks)
    return out


def transform_gpose(gp, T):
    g = GPose(gp.C, gp.B, gp.spine, gp.head, gp.armL, gp.armR, gp.legL, gp.legR, gp.bob)
    c = T @ L.gl(gp.C)
    g.C = Vector((c.x, c.z, c.y))
    R = T.to_3x3()
    g.B = P3 @ (R @ (P3 @ gp.B @ P3)) @ P3
    return g
