import bpy, bmesh, sys, os, math, json, time
import numpy as np
from mathutils import Vector, Matrix, bvhtree

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(OPEN, "shader", "char", "blender"))
import build_character as bc
sys.path.insert(0, os.path.join(OPEN, "blender", "lib"))
import noise_passes as npx

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default
SRC = arg("--src", os.path.join(HERE, "src", "final_pre.blend"))
SKIN = arg("--skin", os.path.join(HERE, "face", "skin_face_r4.png"))
NHAIR = int(arg("--hair", "60000"))
RES = int(arg("--res", "4096"))
OUT = arg("--out", os.path.join(HERE, "noise-man.blend"))
T0 = time.time()
def log(*a): print(f"[man {time.time() - T0:6.1f}s]", *a, flush=True)

PROPS = {"h": 1.0, "heal": -1.0, "warm": -1.0, "bead": 1.0, "seam_glow": .15, "arc_nature": 0.0, "heart": -1.0, "heart_tone": .7,
         "blink": 0.0, "blinkL": 0.0, "blinkR": 0.0, "squint": 0.0, "smile": 0.0, "jaw": 0.0, "breath": 0.0}
GOLD = (1.0, 0.77, 0.36)
AMBER = (1.0, 0.52, 0.14)
EGG_E = (.4, .57)

def O(n): return bpy.data.objects[n]

def drive(owner, path, expr, rig, names, index=-1):
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    d = fc.driver; d.type = 'SCRIPTED'
    for nm in names:
        v = d.variables.new(); v.name = nm; v.type = 'SINGLE_PROP'
        v.targets[0].id_type = 'OBJECT'; v.targets[0].id = rig; v.targets[0].data_path = f'["{nm}"]'
    d.expression = expr
    assert d.is_simple_expression, expr
    return fc

def parent_to_bone(o, rig, bone):
    b = rig.data.bones[bone]
    o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = bone
    o.matrix_parent_inverse = (rig.matrix_world @ b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()

class NT:
    def __init__(self, tree): self.t = tree; self.N = tree.nodes; self.L = tree.links; self.x = 0
    def node(self, kind, **kw):
        n = self.N.new(kind); n.location = (self.x, 0); self.x += 40
        for k, v in kw.items():
            if hasattr(n, k): setattr(n, k, v)
            else: n.inputs[k].default_value = v
        return n
    def link(self, a, b):
        self.L.new(a, b)
    def out(self, s):
        return s.outputs[0] if hasattr(s, "outputs") else s
    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: self.link(self.out(v), n.inputs[i])
        return n.outputs[0]
    def ss(self, e0, e1, x):
        n = self.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP', clamp=True)
        for i, v in ((0, x), (1, e0), (2, e1)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: self.link(self.out(v), n.inputs[i])
        n.inputs[3].default_value = 0; n.inputs[4].default_value = 1
        return n.outputs[0]
    def mixc(self, f, a, b):
        n = self.node('ShaderNodeMix', data_type='RGBA', blend_type='MIX', clamp_factor=True)
        for sock, v in ((n.inputs[0], f), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, (int, float)): sock.default_value = v
            elif isinstance(v, tuple): sock.default_value = v + (1,) * (4 - len(v))
            else: self.link(self.out(v), sock)
        return n.outputs[2]
    def mulc(self, a, b):
        n = self.node('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY', clamp_factor=True)
        n.inputs[0].default_value = 1
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, tuple): sock.default_value = v + (1,) * (4 - len(v))
            else: self.link(self.out(v), sock)
        return n.outputs[2]
    def prop(self, name):
        n = self.node('ShaderNodeAttribute', attribute_type='INSTANCER', attribute_name=name)
        return n.outputs['Fac'], n.outputs['Color']
    def attr(self, name):
        n = self.node('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name=name)
        return n
    def tex(self, img, noncolor=False, uv=None):
        n = self.node('ShaderNodeTexImage', image=img)
        if noncolor: img.colorspace_settings.name = 'Non-Color'
        if uv is not None: self.link(uv, n.inputs['Vector'])
        return n
    def sep(self, col):
        n = self.node('ShaderNodeSeparateColor'); self.link(self.out(col), n.inputs[0]); return n.outputs
    def principled(self, **kw):
        n = self.node('ShaderNodeBsdfPrincipled')
        for k, v in kw.items():
            if isinstance(v, (int, float)): n.inputs[k].default_value = v
            elif isinstance(v, tuple): n.inputs[k].default_value = v + (1,) * (4 - len(v)) if len(n.inputs[k].default_value) == 4 else v
            elif isinstance(v, str): setattr(n, k, v)
            else: self.link(self.out(v), n.inputs[k])
        return n
    def mixs(self, f, a, b):
        n = self.node('ShaderNodeMixShader')
        if isinstance(f, (int, float)): n.inputs[0].default_value = f
        else: self.link(self.out(f), n.inputs[0])
        self.link(self.out(a), n.inputs[1]); self.link(self.out(b), n.inputs[2]); return n.outputs[0]
    def addc(self, a, b):
        n = self.node('ShaderNodeMix', data_type='RGBA', blend_type='ADD', clamp_factor=True); n.inputs[0].default_value = 1
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, tuple): sock.default_value = v + (1,) * (4 - len(v))
            else: self.link(self.out(v), sock)
        return n.outputs[2]
    def combine(self, r, g, b):
        n = self.node('ShaderNodeCombineColor')
        for i, v in enumerate((r, g, b)):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: self.link(self.out(v), n.inputs[i])
        return n.outputs[0]
    def output(self, shader):
        n = self.node('ShaderNodeOutputMaterial', target='ALL'); self.link(self.out(shader), n.inputs['Surface'])

def new_material(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, NT(m.node_tree)

def stage_values(t):
    h, _ = t.prop("h")
    heal, _ = t.prop("heal"); warm, _ = t.prop("warm")
    autoheal = t.ss(.24, .4, h)
    useh = t.math('GREATER_THAN', heal, -0.5)
    healE = t.math('ADD', t.math('MULTIPLY', useh, heal), t.math('MULTIPLY', t.math('SUBTRACT', 1, useh), autoheal))
    autowarm = t.ss(.04, .45, h)
    usew = t.math('GREATER_THAN', warm, -0.5)
    warmE = t.math('ADD', t.math('MULTIPLY', usew, warm), t.math('MULTIPLY', t.math('SUBTRACT', 1, usew), autowarm))
    return dict(h=h, heal=healE, warm=warmE, seamFade=t.math('SUBTRACT', 1, t.ss(.62, .92, h)))

def figure_arc(t, h):
    return t.math('MULTIPLY', t.ss(.2, .6, h), .85)

def glaze(t, h):
    coat = t.math('MULTIPLY', t.math('EXPONENT', t.math('MULTIPLY', h, -5.)), t.math('SUBTRACT', 1, t.ss(.35, .5, h)))
    wear = t.ss(0., .5, h)
    return dict(coat=coat, rough=t.math('MULTIPLY_ADD', wear, .29, .16), coat_rough=t.math('MULTIPLY_ADD', wear, .15, .05))

def hand_rework(body, rig):
    me = body.data; kb = me.shape_keys.key_blocks
    X = bc.co_array(kb["Basis"].data).astype(np.float64)
    names, Wv = bc.vg_matrix(body)
    hb = bc.descendants(rig, "wrist.L") | bc.descendants(rig, "wrist.R")
    hw = np.clip(bc.wsum(names, Wv, lambda n: n in hb), 0, 1)
    B = lambda n: (bc.bone_head(rig, n), bc.bone_tail(rig, n))
    gauss = lambda z, w: np.exp(-(z / w) ** 2)
    delta = np.zeros_like(X); keys = []
    for s, sx in (("L", 1), ("R", -1)):
        idx = np.nonzero((X[:, 0] * sx > .3) & (hw > .05))[0]; P = X[idx]
        k2, k3, k5 = B(f"finger2-1.{s}")[0], B(f"finger3-1.{s}")[0], B(f"finger5-1.{s}")[0]
        lat = bc.nrm(k5 - k2); palmar = bc.nrm(np.cross(bc.nrm(B(f"finger3-3.{s}")[1] - k3), lat))
        if palmar @ (B(f"finger1-3.{s}")[1] - k3) < 0: palmar = -palmar
        segs = [(k, j) for k in range(1, 6) for j in range(1, 4)]
        D = np.stack([seg_dist(P, *B(f"finger{k}-{j}.{s}")) for k, j in segs], 1)
        own = np.argmin(D, 1); near = D[np.arange(len(P)), own] < .013
        for k in range(1, 6):
            dor = (-palmar * .6 + bc.nrm(k2 - k5) * .8) if k == 1 else -palmar
            for j in (1, 2, 3):
                a, b = B(f"finger{k}-{j}.{s}"); L = np.linalg.norm(b - a); ax = (b - a) / L
                dj = bc.nrm(dor - ax * (dor @ ax))
                fing = near & np.isin(own, [segs.index((k, jj)) for jj in (1, 2, 3)])
                m = fing & (own == segs.index((k, j)))
                if m.any():
                    Q = P[m] - a; z = Q @ ax; r = Q - np.outer(z, ax)
                    g = (j - 1) + np.clip(z / L, 0, 1)
                    sc = (1 - (.035 * g + .012 * g * g) * (.5 if k == 1 else 1.)) * smooth(0., .4, g) + (1 - smooth(0., .4, g))
                    delta[idx[m]] += r * (sc - 1)[:, None]
                mm = fing & (np.abs((P - a) @ ax) < .012)
                if not mm.any(): continue
                Q = P[mm] - a; z = Q @ ax; r = Q - np.outer(z, ax)
                rn = r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-9); c = rn @ dj
                back, front = smooth(.1, .7, c), smooth(.1, .7, -c)
                bulge = (.0016 if j == 1 else .0012) * back * gauss(z, .006)
                fold = -.0011 * front * gauss(z, .0022) + .0005 * front * (gauss(z - .0035, .0016) + gauss(z + .0035, .0016))
                d = np.zeros_like(X); d[idx[mm]] = rn * (bulge + fold)[:, None]
                parent = rig.data.bones[f"finger{k}-{j}.{s}"].parent.name
                pa, pb = B(parent); a0 = math.acos(np.clip(bc.nrm(pb - pa) @ ax, -1, 1))
                keys.append((f"bend_finger{k}-{j}.{s}", d, parent, f"finger{k}-{j}.{s}", a0))
    for blk in kb:
        co = bc.co_array(blk.data).astype(np.float64); blk.data.foreach_set("co", (co + delta).astype(np.float32).ravel())
    X += delta
    for name, d, parent, child, a0 in keys:
        kbk = bc.set_key(body, name, X + d)
        fc = kbk.driver_add("value"); dr = fc.driver; dr.type = 'SCRIPTED'
        v = dr.variables.new(); v.name = "a"; v.type = 'ROTATION_DIFF'
        v.targets[0].id = rig; v.targets[0].bone_target = parent; v.targets[1].id = rig; v.targets[1].bone_target = child
        dr.expression = f"min(max((a - {a0:.4f}) / 1.4, 0), 1)"
        assert dr.is_simple_expression
    g = body.vertex_groups.new(name="noise_hands_dq")
    for i in np.nonzero(hw > .01)[0]: g.add([int(i)], float(min(hw[i] * 1.3, 1.)), 'REPLACE')
    arm = next(md for md in body.modifiers if md.type == 'ARMATURE')
    dq = body.modifiers.new("noise_hands_dq", 'ARMATURE'); dq.object = arm.object
    dq.use_deform_preserve_volume = True; dq.use_multi_modifier = True; dq.vertex_group = "noise_hands_dq"
    i_arm = list(body.modifiers).index(arm)
    with bpy.context.temp_override(object=body):
        bpy.ops.object.modifier_move_to_index(modifier=dq.name, index=i_arm + 1)
    log("hands: taper max", round(float(np.linalg.norm(delta, axis=1).max() * 1000), 2), "mm,", len(keys), "joint correctives, DQ skinning")
def hash13(p):
    p = np.mod(p * .1031, 1.0)
    p = p + (p * (p[:, ::-1] + 31.32)).sum(1, keepdims=True)
    return np.mod((p[:, 0] + p[:, 1]) * p[:, 2], 1.0)

def vnoise(p):
    i = np.floor(p); f = p - i; f = f * f * (3 - 2 * f)
    def h(dx, dy, dz): return hash13(i + np.array([dx, dy, dz], np.float64))
    x00 = h(0, 0, 0) * (1 - f[:, 0]) + h(1, 0, 0) * f[:, 0]; x10 = h(0, 1, 0) * (1 - f[:, 0]) + h(1, 1, 0) * f[:, 0]
    x01 = h(0, 0, 1) * (1 - f[:, 0]) + h(1, 0, 1) * f[:, 0]; x11 = h(0, 1, 1) * (1 - f[:, 0]) + h(1, 1, 1) * f[:, 0]
    return (x00 * (1 - f[:, 1]) + x10 * f[:, 1]) * (1 - f[:, 2]) + (x01 * (1 - f[:, 1]) + x11 * f[:, 1]) * f[:, 2]

def fbm3(p):
    return .5 * vnoise(p) + .25 * vnoise(p * 2.03 + 7.1) + .125 * vnoise(p * 4.01 + 3.3) + .0625 * vnoise(p * 8.07 + 1.7)

def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def cracks(q, bead, px):
    c = q - bead
    r = np.hypot(c[:, 0], c[:, 1]); a = np.arctan2(c[:, 1], c[:, 0])
    gate = smooth(-.12, -.03, c[:, 2])
    cr = np.zeros(len(q)); crW = np.zeros(len(q)); halo = np.zeros(len(q))
    aa = lambda e0, e1, d: 1 - smooth(e0 - px * .5, e1 + px * .5, d)
    for k in range(6):
        ak = k * 1.047 + .4 * math.sin(k * 2.3) + .18 * (vnoise(np.stack([r * 22., np.full_like(r, k * 7.), np.zeros_like(r)], 1)) - .5)
        ln = .09 + .22 * (math.sin(k * 91.7) * 437.5 % 1.0)
        da = np.abs(np.mod(a - ak + math.pi, 2 * math.pi) - math.pi) * r
        span = (r > .011) * (1 - smooth(ln * .7, ln, r)) * gate
        cr = np.maximum(cr, aa(.0007, .0022, da) * span); crW = np.maximum(crW, aa(.0012, .0035, da) * span)
        halo = np.maximum(halo, np.exp(-da / .006) * span)
    for k in range(9):
        fk = k + 11.
        ak = fk * .698 + .5 * math.sin(fk * 1.7) + .3 * (vnoise(np.stack([r * 40., np.full_like(r, fk * 3.), np.ones_like(r)], 1)) - .5)
        r0 = .02 + .05 * (math.sin(fk * 53.1) * 917.3 % 1.0); ln = r0 + .03 + .07 * (math.sin(fk * 17.9) * 331.7 % 1.0)
        da = np.abs(np.mod(a - ak + math.pi, 2 * math.pi) - math.pi) * r
        span = smooth(r0, r0 + .006, r) * (1 - smooth(ln * .75, ln, r)) * gate
        m = aa(.0004, .0012, da) * span
        cr = np.maximum(cr, m * .75); crW = np.maximum(crW, m * .75)
    g = q * 7.
    n = vnoise(g) * .6 + vnoise(g * 1.7 + 3.) * .4
    gt = smooth(.5, .68, vnoise(q * 2.4 + 11.))
    dn = np.abs(n - .5); fw = np.maximum(px * 7. * 1.2, 1e-4)
    cr = np.maximum(cr, (1 - smooth(.003, .003 + 1.5 * fw, dn)) * gt * .85)
    crW = np.maximum(crW, (1 - smooth(.005, .005 + 2. * fw, dn)) * gt * .85)
    halo = np.maximum(halo, np.exp(-dn / .03) * gt * .7)
    h2 = q * 26.
    fz = vnoise(h2) * .65 + vnoise(h2 * 1.9 + 7.) * .35
    fw2 = np.maximum(px * 26. * 1.2, 1e-4)
    m2 = (1 - smooth(.004, .004 + 1.5 * fw2, np.abs(fz - .5))) * (1 - smooth(.08, .2, np.linalg.norm(c, axis=1))) * .7
    cr = np.maximum(cr, m2 * .6)
    return cr, crW, halo

def rasterize(me, res, values):
    LV = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", LV)
    UV = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", UV); UV = UV.reshape(-1, 2) * res - .5
    rows, cols, out = [], [], {k: [] for k in values}
    for p in me.polygons:
        li = list(p.loop_indices)
        for k in range(1, len(li) - 1):
            tri = [li[0], li[k], li[k + 1]]; U = UV[tri]
            x0, y0 = np.floor(U.min(0)).astype(int); x1, y1 = np.ceil(U.max(0)).astype(int)
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)); xs = xs.ravel(); ys = ys.ravel()
            T = np.array([[U[0, 0] - U[2, 0], U[1, 0] - U[2, 0]], [U[0, 1] - U[2, 1], U[1, 1] - U[2, 1]]])
            if abs(np.linalg.det(T)) < 1e-9: continue
            l12 = np.linalg.inv(T) @ np.stack([xs - U[2, 0], ys - U[2, 1]])
            l = np.vstack([l12, 1 - l12.sum(0)])
            ok = (l >= -1e-3).all(0) & (xs >= 0) & (ys >= 0) & (xs < res) & (ys < res)
            if not ok.any(): continue
            l = l[:, ok]; vi = LV[tri]
            rows.append(ys[ok]); cols.append(xs[ok])
            for name, arr in values.items(): out[name].append(l.T @ arr[vi])
    return np.concatenate(rows), np.concatenate(cols), {k: np.concatenate(v) for k, v in out.items()}

def dilate(img, filled, iters=6):
    img = img.copy(); f = filled.copy()
    for _ in range(iters):
        acc = np.zeros_like(img); cnt = np.zeros(f.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(np.roll(img * f[..., None], dy, 0), dx, 1); cnt += np.roll(np.roll(f, dy, 0), dx, 1)
        new = (~f) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]; f = f | new
    return img

def save_map(name, arr, byte=False):
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=not byte)
    img.colorspace_settings.name = 'Non-Color'; img.alpha_mode = 'CHANNEL_PACKED'
    rgba = np.concatenate([arr, np.ones(arr.shape[:2] + (1,), np.float32)], 2) if arr.shape[2] == 3 else arr
    img.pixels.foreach_set(np.clip(rgba, 0, None if not byte else 1).astype(np.float32).ravel())
    os.makedirs(os.path.join(HERE, "tex"), exist_ok=True)
    img.filepath_raw = os.path.join(HERE, "tex", name + (".png" if byte else ".exr"))
    img.file_format = 'PNG' if byte else 'OPEN_EXR'
    img.save(); img.colorspace_settings.name = 'Non-Color'; img.alpha_mode = 'CHANNEL_PACKED'
    return img

PALM_LINES = {
    "heart": [(1.08, .2), (.78, .17), (.5, .13), (.3, .07), (.14, .0)],
    "head": [(-.06, .3), (.2, .32), (.48, .4), (.78, .52)],
    "life": [(-.06, .32), (.04, .48), (.1, .66), (.15, .84), (.17, 1.02)],
}

def seg_dist(P, a, b):
    ab = b - a; t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)

def hand_detail(X, rig):
    H = np.zeros(len(X)); NAIL = np.zeros(len(X)); LUN = np.zeros(len(X))
    B = lambda n: (bc.bone_head(rig, n), bc.bone_tail(rig, n))
    gauss = lambda z, w: np.exp(-(z / w) ** 2)
    W = .00045
    for s, sx in (("L", 1), ("R", -1)):
        side = np.nonzero(X[:, 0] * sx > .3)[0]
        P = X[side]
        k2, k3, k5 = B(f"finger2-1.{s}")[0], B(f"finger3-1.{s}")[0], B(f"finger5-1.{s}")[0]
        tip3 = B(f"finger3-3.{s}")[1]; thumb = B(f"finger1-3.{s}")[1]
        lat = bc.nrm(k5 - k2); ax3 = bc.nrm(tip3 - k3)
        palmar = bc.nrm(np.cross(ax3, lat))
        if palmar @ (thumb - k3) < 0: palmar = -palmar
        segs = [(k, j) for k in range(1, 6) for j in range(1, 4)]
        D = np.stack([seg_dist(P, *B(f"finger{k}-{j}.{s}")) for k, j in segs], 1)
        own = np.argmin(D, 1); dmin = D[np.arange(len(P)), own]
        h = np.zeros(len(P)); nail = np.zeros(len(P)); lun = np.zeros(len(P))
        near = dmin < .013
        def frame(m, k, j):
            a, b = B(f"finger{k}-{j}.{s}"); L = np.linalg.norm(b - a); ax = (b - a) / L
            dor = (-palmar * .6 + bc.nrm(k2 - k5) * .8) if k == 1 else -palmar
            dor = bc.nrm(dor - ax * (dor @ ax)); lt = np.cross(ax, dor)
            Q = P[m] - a; z = Q @ ax; r = Q - np.outer(z, ax)
            rn = r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-9)
            c, sn = rn @ dor, rn @ lt
            return L, z, c, sn, smooth(.15, .65, c), smooth(.15, .65, -c), .0025 * sn ** 2
        for i, (k, j) in enumerate(segs):
            if j >= 2:
                m = near & ((own == i) | (own == i - 1))
                if m.any():
                    L, z, c, sn, back, front, arc = frame(m, k, j)
                    dep = (.55, .35)[j - 2] if k > 1 else .4
                    h[m] -= back * dep * sum(gauss(z + arc - o, W * 1.1) * (1 - abs(o) / .0045) for o in (-.003, -.0015, 0., .0014, .0027))
                    creases = (-.0008, .0011) if (k > 1 and j == 2) else (.0002,)
                    h[m] -= front * .85 * sum(gauss(z - arc - o, W) for o in creases)
            m = near & (own == i)
            if not m.any(): continue
            L, z, c, sn, back, front, arc = frame(m, k, j)
            if j == 1:
                h[m] -= front * .7 * gauss(z - arc - .32 * L, W * 1.2)
                h[m] -= back * .25 * sum(gauss(z + arc - o, W * 1.3) for o in (-.002, .0005))
            if j == 3:
                z0 = .34 * L - .0015 * (1 - np.clip(sn / .8, -1, 1) ** 2)
                on = smooth(.5, .62, c) * smooth(z0 - .0002, z0 + .0004, z)
                nail[m] = np.maximum(nail[m], on)
                h[m] += on * .25 - back * .7 * gauss(z - z0, W * .9)
                lun[m] = np.maximum(lun[m], on * (1 - smooth(z0 + .0015, z0 + .0032, z)) * smooth(.75, .9, c))
        wr = B(f"wrist.{s}")[0]; O = (k2 + k5) / 2; U = bc.nrm(wr - O); Lp = np.linalg.norm(wr - O)
        Xl = bc.nrm(lat - U * (lat @ U)); x2, x5 = (k2 - O) @ Xl, (k5 - O) @ Xl
        R = P - O; px_ = ((R @ Xl) - x2) / (x5 - x2); py_ = (R @ U) / Lp
        pm = (dmin > .006) & ((R @ palmar) > -.004) & (py_ > -.1) & (py_ < 1.1) & (px_ > -.25) & (px_ < 1.2)
        if pm.any():
            Pp = np.stack([px_[pm] * (x5 - x2), py_[pm] * Lp, np.zeros(pm.sum())], 1)
            for nm_, pts in PALM_LINES.items():
                poly = np.array([(x * (x5 - x2), y * Lp, 0.) for x, y in pts])
                d = np.min(np.stack([seg_dist(Pp, poly[i], poly[i + 1]) for i in range(len(poly) - 1)], 1), 1)
                h[pm] -= .9 * gauss(d, W * 1.3) * (.75 + .5 * vnoise(P[pm] * 900.))
        H[side] = h; NAIL[side] = nail; LUN[side] = lun
    return H, NAIL, LUN

def bake_body_maps(body, rig, skin_path):
    me = body.data
    Xb = bc.co_array(me.shape_keys.key_blocks["Basis"].data).astype(np.float64)
    Q = np.stack([Xb[:, 0], Xb[:, 2], -Xb[:, 1]], 1)
    col = np.zeros(len(me.vertices) * 4, np.float32); me.color_attributes["Col"].data.foreach_get("color", col)
    col = col.reshape(-1, 4)
    names, Wv = bc.vg_matrix(body)
    hb = bc.descendants(rig, "wrist.L") | bc.descendants(rig, "wrist.R") | {"wrist.L", "wrist.R"}
    hw = np.clip(bc.wsum(names, Wv, lambda n: n in hb) * 1.4, 0, 1)
    bb = np.array(rig.data.bones["bead"].head_local); bead = np.array([bb[0], bb[2], -bb[1]])
    rows, cols, v = rasterize(me, RES, {"q": Q, "geo": col[:, :1].astype(np.float64), "x": Xb, "hw": hw[:, None], "face": col[:, 3:4].astype(np.float64)})
    log("texels", len(rows))
    q, g, hwt = v["q"], v["geo"][:, 0], v["hw"][:, 0]
    px = 1.7 / RES * 1.2
    C = np.zeros((len(q), 3)); F = np.zeros((len(q), 4)); F[:, 3] = hwt
    for s in range(0, len(q), 1 << 20):
        sl = slice(s, s + (1 << 20)); qq = q[sl]
        cr, crW, halo = cracks(qq, bead, px)
        C[sl] = np.stack([cr, crW, halo], 1)
        F[sl, 0] = g[sl] + .16 * (fbm3(qq * 6.) - .5) + .03 * (fbm3(qq * 40.) - .5)
        F[sl, 1] = g[sl] * (1. + .25 * (vnoise(qq * 9.) - .5))
        F[sl, 2] = g[sl]
    hs = np.nonzero(hwt > .05)[0]
    Hh, Hn, Hl = hand_detail(v["x"][hs], rig)
    Hd = np.zeros((len(q), 3)); Hd[:, 0] = .5
    Hd[hs] = np.stack([np.clip(.5 + .4 * Hh, 0, 1), Hn, Hl], 1)
    log("hand texels", len(hs), "nail texels", int((Hn > .5).sum()))
    sk = bpy.data.images.load(skin_path, check_existing=True); sw, sh_ = sk.size
    pix = np.empty(sw * sh_ * 4, np.float32); sk.pixels.foreach_get(pix); pix = pix.reshape(sh_, sw, 4)[..., :3]
    lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    idx = np.nonzero(hwt > .8)[0]
    handC = lin(pix[(rows[idx] * sh_ // RES), (cols[idx] * sw // RES)]).mean(0) * np.array([.84, .8, .72]); del pix
    lum = lambda c: c @ np.array([.2126, .7152, .0722])
    target = np.array([.50, .32, .235])
    gain = (target / target[0]) / (handC / handC[0]); gain *= lum(handC) / lum(handC * gain)
    gain = np.clip(gain, .75, 1.4)
    log("hand tone gain", gain.round(3), "hand (after the olive shift)", handC.round(3))
    filled = np.zeros((RES, RES), bool); filled[rows, cols] = True
    Ci = np.zeros((RES, RES, 3), np.float32); Ci[rows, cols] = C
    Fi = np.zeros((RES, RES, 4), np.float32); Fi[rows, cols] = F
    Hi = np.zeros((RES, RES, 3), np.float32); Hi[..., 0] = .5; Hi[rows, cols] = Hd
    Ci = dilate(Ci, filled); Fi = dilate(Fi, filled); Hi = dilate(Hi, filled)
    q4 = RES // 4
    Fq = Fi.reshape(q4, 4, q4, 4, 4).mean((1, 3))
    return (save_map("noise_man_cracks", Ci, byte=True), save_map("noise_man_fields", Fq),
            save_map("noise_man_hands", Hi, byte=True), tuple(float(x) for x in gain))

def hair_curves(name, S, radius_root, radius_tip, coll, rig, growth, extra_curve=None):
    n, m, _ = S.shape
    cv = bpy.data.hair_curves.new(name)
    cv.add_curves([m] * n)
    cv.position_data.foreach_set("vector", S.reshape(-1).astype(np.float32))
    t = np.tile(np.linspace(0, 1, m), n)
    rad = radius_root + (radius_tip - radius_root) * t ** 1.4
    if "radius" not in cv.attributes: cv.attributes.new("radius", 'FLOAT', 'POINT')
    cv.attributes["radius"].data.foreach_set("value", rad.astype(np.float32))
    a = cv.attributes.new("growth", 'FLOAT', 'CURVE'); a.data.foreach_set("value", growth.astype(np.float32))
    for k, arr in (extra_curve or {}).items():
        a = cv.attributes.new(k, 'FLOAT', 'CURVE'); a.data.foreach_set("value", arr.astype(np.float32))
    o = bpy.data.objects.new(name, cv); coll.objects.link(o)
    parent_to_bone(o, rig, "head")
    return o

def append_hair_assets():
    p = os.path.join(os.path.dirname(bpy.app.binary_path), "..", "Resources", f"{bpy.app.version[0]}.{bpy.app.version[1]}",
                     "datafiles", "assets", "nodes", "procedural_hair_node_assets.blend")
    with bpy.data.libraries.load(os.path.normpath(p), link=False) as (src, dst):
        dst.node_groups = ["Frizz Hair Curves"]
    return bpy.data.node_groups["Frizz Hair Curves"]

def hair_growth_nodes(name, frizz_group, dens_e, len_e, frizz, radius, flat_e=None):
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket("h", in_out='INPUT', socket_type='NodeSocketFloat'); s.default_value = 1.0
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = ng.nodes, ng.links
    gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
    def mr(e0, e1):
        n = N.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'; n.clamp = True
        L.new(gi.outputs["h"], n.inputs[0]); n.inputs[1].default_value = e0; n.inputs[2].default_value = e1
        return n.outputs[0]
    dens = mr(*dens_e); ln = mr(*len_e)
    lmax = N.new('ShaderNodeMath'); lmax.operation = 'MAXIMUM'; L.new(ln, lmax.inputs[0]); lmax.inputs[1].default_value = .03
    ga = N.new('GeometryNodeInputNamedAttribute'); ga.data_type = 'FLOAT'; ga.inputs["Name"].default_value = "growth"
    gt = N.new('FunctionNodeCompare'); gt.data_type = 'FLOAT'; gt.operation = 'GREATER_THAN'
    L.new(ga.outputs["Attribute"], gt.inputs[0]); L.new(dens, gt.inputs[1])
    de = N.new('GeometryNodeDeleteGeometry'); de.domain = 'CURVE'
    L.new(gi.outputs["Geometry"], de.inputs["Geometry"]); L.new(gt.outputs[0], de.inputs["Selection"])
    geo = de.outputs[0]
    if flat_e:
        fa = N.new('GeometryNodeInputNamedAttribute'); fa.data_type = 'FLOAT_VECTOR'; fa.inputs["Name"].default_value = "flat"
        pos = N.new('GeometryNodeInputPosition')
        mx = N.new('ShaderNodeMix'); mx.data_type = 'VECTOR'; mx.clamp_factor = True
        L.new(mr(*flat_e), mx.inputs[0]); L.new(fa.outputs["Attribute"], mx.inputs[4]); L.new(pos.outputs[0], mx.inputs[5])
        sp = N.new('GeometryNodeSetPosition'); L.new(geo, sp.inputs["Geometry"]); L.new(mx.outputs[1], sp.inputs["Position"])
        geo = sp.outputs[0]
    ea = N.new('GeometryNodeInputNamedAttribute'); ea.data_type = 'FLOAT_VECTOR'; ea.inputs["Name"].default_value = "egg_off"
    ew = N.new('ShaderNodeMath'); ew.operation = 'SUBTRACT'; ew.inputs[0].default_value = 1.; L.new(mr(*EGG_E), ew.inputs[1])
    es = N.new('ShaderNodeVectorMath'); es.operation = 'SCALE'; L.new(ea.outputs["Attribute"], es.inputs[0]); L.new(ew.outputs[0], es.inputs["Scale"])
    so = N.new('GeometryNodeSetPosition'); L.new(geo, so.inputs["Geometry"]); L.new(es.outputs[0], so.inputs["Offset"])
    geo = so.outputs[0]
    fr = N.new('GeometryNodeGroup'); fr.node_tree = frizz_group
    L.new(geo, fr.inputs["Geometry"]); fr.inputs["Distance"].default_value = frizz; fr.inputs["Shape"].default_value = .6
    tr = N.new('GeometryNodeTrimCurve'); tr.mode = 'FACTOR'
    L.new(fr.outputs[0], tr.inputs["Curve"]); L.new(lmax.outputs[0], tr.inputs[3] if tr.inputs[3].name == "End" else tr.inputs["End"])
    par = N.new('GeometryNodeSplineParameter')
    tp = N.new('ShaderNodeMath'); tp.operation = 'POWER'; L.new(par.outputs["Factor"], tp.inputs[0]); tp.inputs[1].default_value = 1.4
    rr = N.new('ShaderNodeMapRange'); rr.clamp = True; L.new(tp.outputs[0], rr.inputs[0])
    rr.inputs[3].default_value, rr.inputs[4].default_value = radius
    sr = N.new('GeometryNodeSetCurveRadius'); L.new(tr.outputs[0], sr.inputs["Curve"]); L.new(rr.outputs[0], sr.inputs["Radius"])
    L.new(sr.outputs[0], go.inputs[0])
    return ng

def lay_flat(S, R, Rn, sb, c):
    n, m, _ = S.shape
    L = np.linalg.norm(np.diff(S, axis=1), axis=2).sum(1); step = L / (m - 1)
    out = np.zeros_like(S); out[:, 0] = R
    d = S[:, 1] - S[:, 0]; d -= Rn * np.sum(d * Rn, 1)[:, None]; d = bc.nrm_rows(d)
    p, nn = R.copy(), Rn.copy()
    for k in range(1, m):
        t = k / (m - 1)
        g, _, _ = bc.comb_dir(p, nn, c)
        d = d - nn * np.sum(d * nn, 1)[:, None]; d = bc.nrm_rows(bc.nrm_rows(d) * .7 + g * .3)
        loc, nn = bc.nearest_on(sb, p + d * step[:, None])
        p = loc + nn * (.0005 + .0006 * t); out[:, k] = p
    return out

def mat_body(skin_img, nrm_img, orm_img, crack_img, field_img, hands_img, hand_gain):
    m, t = new_material("noise_man_skin")
    st = stage_values(t); h = st["h"]
    uv = t.node('ShaderNodeUVMap', uv_map="UVMap").outputs[0]
    fT = t.tex(field_img, True, uv); Cc = t.sep(t.tex(crack_img, True, uv).outputs[0]); Ff = t.sep(fT.outputs[0])
    handM = fT.outputs['Alpha']
    Hs = t.sep(t.tex(hands_img, True, uv).outputs[0]); nail, lun = Hs[1], Hs[2]
    cr, crW, halo = Cc[0], Cc[1], Cc[2]
    dsk0, dheal = Ff[0], Ff[1]
    col = t.attr("Col"); colS = t.sep(col.outputs['Color'])
    face = col.outputs['Alpha']; scalp = colS[2]
    R = t.math('MULTIPLY', st["heal"], 1.3)
    healed = t.math('MULTIPLY', t.math('SUBTRACT', 1, t.ss(t.math('SUBTRACT', R, .03), R, dheal)), t.math('GREATER_THAN', st["heal"], 0.0))
    fill = t.math('MULTIPLY', t.ss(.45, .85, crW), healed)
    seam = t.math('MULTIPLY', fill, st["seamFade"])
    crack = t.math('MULTIPLY', cr, t.math('SUBTRACT', 1, fill))
    hal = t.math('MULTIPLY', t.math('MULTIPLY', halo, healed), st["seamFade"])
    moving = t.math('MULTIPLY', t.math('GREATER_THAN', st["heal"], 0.0), t.math('LESS_THAN', st["heal"], 1.0))
    front = t.math('MULTIPLY', t.math('EXPONENT', t.math('DIVIDE', t.math('ABSOLUTE', t.math('ADD', t.math('SUBTRACT', dheal, R), .015)), -.025)), moving)
    glow, _ = t.prop("seam_glow")
    glowS = t.math('MULTIPLY', t.math('MULTIPLY', glow, 4.), t.math('MULTIPLY', front, t.math('MAXIMUM', seam, t.math('MULTIPLY', hal, .4))))
    hp, _ = t.prop("heart")
    useHt = t.math('GREATER_THAN', hp, -0.5)
    heartE = t.math('ADD', t.math('MULTIPLY', useHt, hp), t.math('MULTIPLY', t.math('SUBTRACT', 1, useHt), t.ss(.265, .32, h)))
    _, hat = t.prop("heart_at")
    geo = t.node('ShaderNodeNewGeometry')
    dv = t.node('ShaderNodeVectorMath', operation='DISTANCE'); t.link(geo.outputs['Position'], dv.inputs[0]); t.link(hat, dv.inputs[1])
    d3 = dv.outputs['Value']
    dm = t.math('ADD', d3, t.math('MULTIPLY', t.math('SUBTRACT', Ff[0], Ff[2]), .6))
    rH = t.math('MULTIPLY_ADD', heartE, .15, .03)
    hon = t.ss(0., .08, heartE)
    ht, _ = t.prop("heart_tone")
    hchest = t.math('MULTIPLY', t.math('SUBTRACT', 1, t.ss(t.math('SUBTRACT', rH, .05), rH, dm)), hon)
    hhand = t.math('MULTIPLY', t.math('MULTIPLY', handM, t.math('SUBTRACT', 1, t.ss(.17, .22, d3))), t.ss(0., .15, heartE))
    hfull = t.math('MAXIMUM', hchest, hhand)
    hskin = t.math('MAXIMUM', t.math('MULTIPLY', hchest, ht), hhand)
    hwarm = t.math('MULTIPLY', t.math('MULTIPLY', t.ss(t.math('ADD', rH, .07), t.math('SUBTRACT', rH, .01), dm), hon), ht)
    skinR = t.math('MULTIPLY_ADD', t.ss(.22, .9, h), 1.3, -.06)
    dsk = t.math('SUBTRACT', t.math('SUBTRACT', dsk0, t.math('MULTIPLY', hal, .12)), t.math('MULTIPLY', seam, .06))
    dsk = t.math('SUBTRACT', dsk, t.math('MULTIPLY', face, .18))
    skinG = t.math('SUBTRACT', 1, t.ss(t.math('SUBTRACT', skinR, .32), t.math('ADD', skinR, .05), dsk))
    skin = t.math('MAXIMUM', skinG, hskin)
    hdes = t.math('MULTIPLY', t.math('MULTIPLY', t.math('SUBTRACT', 1, ht), hchest),
                  t.math('MULTIPLY', t.math('SUBTRACT', 1, handM), t.math('SUBTRACT', 1, skinG)))
    frontWarm = t.math('MULTIPLY', t.ss(t.math('ADD', skinR, .4), t.math('SUBTRACT', skinR, .02), dsk), t.ss(.18, .3, h))
    alive = t.math('MAXIMUM', t.math('MAXIMUM', t.math('MULTIPLY', t.ss(.15, .55, h), .75), t.math('MULTIPLY', frontWarm, .75)),
                   t.math('MULTIPLY', hwarm, .75))
    bis = t.mixc(st["warm"], (.79, .78, .768), (.85, .76, .64))
    bis = t.mixc(alive, bis, (.58, .44, .34))
    bis = t.mulc(bis, t.combine(*(t.math('SUBTRACT', 1, t.math('MULTIPLY', crack, .55)),) * 3))
    relief = t.math('SUBTRACT', seam, t.math('MULTIPLY', crack, .15))
    en = t.attr("egg_n").outputs['Vector']
    _, qv = t.prop("head_qv"); qw, _ = t.prop("head_qw")
    def vm(op, a, b=None, s=None):
        n = t.node('ShaderNodeVectorMath', operation=op); t.link(a, n.inputs[0])
        if b is not None: t.link(b, n.inputs[1])
        if s is not None:
            if isinstance(s, (int, float)): n.inputs['Scale'].default_value = s
            else: t.link(s, n.inputs['Scale'])
        return n.outputs['Vector']
    c1 = vm('CROSS_PRODUCT', qv, en)
    nw = vm('ADD', vm('ADD', en, vm('SCALE', c1, s=t.math('MULTIPLY', qw, 2.))), vm('SCALE', vm('CROSS_PRODUCT', qv, c1), s=2.))
    eggF = t.math('MULTIPLY', face, t.ss(.75, 1., t.math('SUBTRACT', 1, t.ss(*EGG_E, h))))
    mn = t.node('ShaderNodeMix', data_type='VECTOR', clamp_factor=True); t.link(eggF, mn.inputs[0])
    t.link(geo.outputs['Normal'], mn.inputs[4]); t.link(nw, mn.inputs[5])
    bp = t.node('ShaderNodeBump'); bp.inputs['Strength'].default_value = 1.; bp.inputs['Distance'].default_value = .0005
    t.link(relief, bp.inputs['Height']); t.link(vm('NORMALIZE', mn.outputs[1]), bp.inputs['Normal'])
    glz = glaze(t, h)
    porc = t.principled(**{"Base Color": bis, "Roughness": glz["rough"], "Coat Weight": glz["coat"], "Coat Roughness": glz["coat_rough"], "Coat IOR": 1.5,
                           "Subsurface Weight": t.math('MULTIPLY', t.math('SUBTRACT', 1, eggF), .25), "Subsurface Scale": .002, "Subsurface Radius": (1., .85, .7),
                           "Specular IOR Level": .5, "Normal": bp.outputs[0], "Coat Normal": bp.outputs[0]})
    gn = t.node('ShaderNodeTexNoise', noise_dimensions='2D'); t.link(uv, gn.inputs['Vector']); gn.inputs['Scale'].default_value = 900.
    gold = t.principled(**{"Base Color": GOLD, "Metallic": 1., "Roughness": t.math('MULTIPLY_ADD', gn.outputs['Fac'], .16, .14),
                           "Normal": bp.outputs[0], "Emission Color": GOLD, "Emission Strength": glowS})
    pshader = t.mixs(seam, porc, gold)
    alb = t.mulc(t.tex(skin_img, False, uv).outputs[0], (.84, .8, .72))
    alb = t.mixc(t.math('MAXIMUM', t.ss(.35, .8, h), hfull), (.55, .43, .35), alb)
    under = t.math('MULTIPLY', t.math('MULTIPLY', t.math('POWER', scalp, 2.), t.ss(.44, .54, h)), .96)
    alb = t.mixc(under, alb, (.032, .02, .013))
    alb = t.mixc(t.math('MULTIPLY', seam, .8), alb, GOLD)
    alb = t.mixc(handM, alb, t.mulc(alb, hand_gain))
    gw = t.node('ShaderNodeRGBToBW'); t.link(alb, gw.inputs[0])
    alb = t.mixc(hdes, alb, gw.outputs[0])
    alb = t.mixc(nail, alb, t.mixc(t.math('MULTIPLY', lun, .6), t.mulc(alb, (1.08, .9, .86)), (.86, .78, .74)))
    orm = t.sep(t.tex(orm_img, True, uv).outputs[0])
    rough = t.math('MAXIMUM', t.math('MAXIMUM', t.math('MULTIPLY_ADD', orm[1], .5, .35), .55), t.math('MULTIPLY', under, .95))
    rough = t.math('ADD', t.math('MULTIPLY', rough, t.math('SUBTRACT', 1, nail)), t.math('MULTIPLY', nail, .24))
    nm = t.node('ShaderNodeNormalMap', uv_map="UVMap"); t.link(t.tex(nrm_img, True, uv).outputs[0], nm.inputs['Color'])
    nm.inputs['Strength'].default_value = .45
    bs = t.node('ShaderNodeBump'); bs.inputs['Strength'].default_value = 1.; bs.inputs['Distance'].default_value = .0003
    t.link(seam, bs.inputs['Height']); t.link(nm.outputs[0], bs.inputs['Normal'])
    vor = t.node('ShaderNodeTexVoronoi', feature='F1'); t.link(uv, vor.inputs['Vector']); vor.inputs['Scale'].default_value = 5200.
    fine = t.node('ShaderNodeTexNoise', noise_dimensions='2D'); t.link(uv, fine.inputs['Vector']); fine.inputs['Scale'].default_value = 2400.
    pores = t.math('ADD', t.math('MULTIPLY', t.math('SUBTRACT', t.ss(0., .45, vor.outputs['Distance']), 1.), .5),
                   t.math('MULTIPLY', t.math('SUBTRACT', fine.outputs['Fac'], .5), .4))
    relief_h = t.math('MULTIPLY', t.math('ADD', t.math('MULTIPLY', t.math('SUBTRACT', Hs[0], .5), 2.5),
                                         t.math('MULTIPLY', pores, t.math('MULTIPLY', t.math('SUBTRACT', 1, nail), .35))), handM)
    bh = t.node('ShaderNodeBump'); bh.inputs['Strength'].default_value = 1.; bh.inputs['Distance'].default_value = .00025
    t.link(relief_h, bh.inputs['Height']); t.link(bs.outputs[0], bh.inputs['Normal'])
    notunder = t.math('SUBTRACT', 1, under)
    sk = t.principled(**{"Base Color": alb, "Roughness": rough, "Normal": bh.outputs[0],
                         "Subsurface Weight": t.math('SUBTRACT', 1, t.math('MULTIPLY', nail, .6)),
                         "Subsurface Radius": t.mixc(handM, (1., .38, .2), (1., .42, .26)),
                         "Subsurface Scale": t.math('ADD', .0045, t.math('MULTIPLY', handM, .0015)),
                         "Subsurface Anisotropy": t.math('MULTIPLY', handM, .8),
                         "subsurface_method": 'RANDOM_WALK_SKIN',
                         "Specular IOR Level": t.math('ADD', t.math('MULTIPLY', notunder, .45), t.math('MULTIPLY', nail, .2)),
                         "Sheen Weight": t.math('MULTIPLY', notunder, .08),
                         "Sheen Roughness": .4, "Metallic": t.math('MULTIPLY', seam, .75),
                         "Coat Weight": t.math('MULTIPLY', nail, .5), "Coat Roughness": .12,
                         "Emission Color": GOLD, "Emission Strength": glowS})
    t.output(t.mixs(skin, pshader, sk))
    fh = t.math('MAXIMUM', t.math('MULTIPLY', seam, .9), t.math('MAXIMUM', t.math('MULTIPLY', healed, .72), t.math('MULTIPLY', st["warm"], .8)))
    arc = t.math('MAXIMUM', t.math('MULTIPLY', fh, t.math('SUBTRACT', 1, skin)), t.math('MULTIPLY', figure_arc(t, h), skin))
    nat, _ = t.prop("arc_nature")
    arc = t.math('MAXIMUM', arc, t.math('MULTIPLY', nat, t.math('MULTIPLY', t.ss(0., .5, skin), .85)))
    npx.write_aov(m, "local_arc", socket=arc)
    return m

def mat_porcelain_paddle():
    m, t = new_material("noise_man_paddle")
    st = stage_values(t); h = st["h"]
    fade = t.ss(.07, .21, h)
    gen = t.node('ShaderNodeTexCoord').outputs['Generated']
    n1 = t.node('ShaderNodeTexNoise', noise_dimensions='3D'); t.link(gen, n1.inputs['Vector']); n1.inputs['Scale'].default_value = 40.
    crumble = t.math('SUBTRACT', t.math('MULTIPLY', fade, 1.25), t.math('MULTIPLY', n1.outputs['Fac'], .25))
    n2 = t.node('ShaderNodeTexNoise', noise_dimensions='3D'); t.link(gen, n2.inputs['Vector']); n2.inputs['Scale'].default_value = 25.
    alpha = t.math('LESS_THAN', crumble, t.math('MULTIPLY_ADD', n2.outputs['Fac'], .5, .02))
    bis = t.mixc(st["warm"], (.79, .78, .768), (.85, .76, .64))
    glz = glaze(t, h)
    p = t.principled(**{"Base Color": bis, "Roughness": glz["rough"], "Coat Weight": glz["coat"], "Coat Roughness": glz["coat_rough"], "Alpha": alpha,
                        "Subsurface Weight": .25, "Subsurface Scale": .002, "Specular IOR Level": .5})
    t.output(p)
    return m

def mat_linen(name, albedo, nrm_img, trousers=False):
    m, t = new_material(name)
    st = stage_values(t); h = st["h"]
    uv = t.node('ShaderNodeUVMap', uv_map="UVMap").outputs[0]
    col = t.attr("Col"); cs = t.sep(col.outputs['Color'])
    if trousers:
        linR = t.math('ADD', t.math('MULTIPLY', t.ss(.34, .42, h), .45), t.math('MULTIPLY_ADD', t.ss(.42, .66, h), .65, -.06))
    else:
        linR = t.math('MULTIPLY_ADD', t.ss(.4, .7, h), 1.7, -.06)
    nz = t.node('ShaderNodeTexNoise', noise_dimensions='2D'); t.link(uv, nz.inputs['Vector']); nz.inputs['Scale'].default_value = 60.
    dl = t.math('ADD', cs[0], t.math('MULTIPLY', t.math('SUBTRACT', nz.outputs['Fac'], .5), .08))
    tf = t.math('DIVIDE', t.math('SUBTRACT', linR, dl), .2, clamp=True)
    w1 = t.node('ShaderNodeTexWave', wave_type='BANDS', bands_direction='X'); t.link(uv, w1.inputs['Vector']); w1.inputs['Scale'].default_value = 700.
    w2 = t.node('ShaderNodeTexWave', wave_type='BANDS', bands_direction='Y'); t.link(uv, w2.inputs['Vector']); w2.inputs['Scale'].default_value = 700.
    for w in (w1, w2): w.inputs['Distortion'].default_value = 2.
    weave = t.math('MULTIPLY', w1.outputs['Fac'], w2.outputs['Fac'])
    nm = t.node('ShaderNodeNormalMap', uv_map="UVMap"); t.link(t.tex(nrm_img, True, uv).outputs[0], nm.inputs['Color'])
    t.link(t.math('MULTIPLY', t.math('SUBTRACT', 1, cs[1]), .9), nm.inputs['Strength'])
    bu = t.node('ShaderNodeBump'); bu.inputs['Strength'].default_value = .12; bu.inputs['Distance'].default_value = .0003
    t.link(weave, bu.inputs['Height']); t.link(nm.outputs[0], bu.inputs['Normal'])
    slub = t.node('ShaderNodeTexNoise', noise_dimensions='2D'); t.link(uv, slub.inputs['Vector']); slub.inputs['Scale'].default_value = 300.
    alb = t.mulc(t.combine(*[t.math('MULTIPLY_ADD', slub.outputs['Fac'], .12, .94)] * 3), albedo)
    p = t.principled(**{"Base Color": alb, "Roughness": .82, "Normal": bu.outputs[0], "Sheen Weight": .7, "Sheen Roughness": .45,
                        "Specular IOR Level": .3, "Alpha": tf, "Subsurface Weight": .15, "Subsurface Scale": .002})
    tr = t.node('ShaderNodeBsdfTranslucent'); t.link(alb, tr.inputs['Color']); t.link(bu.outputs[0], tr.inputs['Normal'])
    mix = t.mixs(.16, p.outputs[0], tr.outputs[0])
    tp = t.node('ShaderNodeBsdfTransparent')
    t.output(t.mixs(tf, tp.outputs[0], mix))
    return m

def mat_hair(name, melanin, redness):
    m, t = new_material(name)
    p = t.node('ShaderNodeBsdfHairPrincipled', parametrization='MELANIN', model='CHIANG')
    for k, v in {"Melanin": melanin, "Melanin Redness": redness, "Roughness": .26, "Radial Roughness": .32, "Coat": .15,
                 "IOR": 1.55, "Random Color": .12, "Random Roughness": .18}.items():
        if k in p.inputs: p.inputs[k].default_value = v
    t.output(p)
    return m

def mat_simple(name, img=None, color=(.8, .8, .8), rough=.4, sss=0., alpha_from_tex=False, alpha_stage=None):
    m, t = new_material(name)
    kw = {"Roughness": rough, "Subsurface Weight": sss, "Subsurface Scale": .002}
    if img is not None:
        tx = t.tex(img); kw["Base Color"] = tx.outputs[0]
        if alpha_from_tex:
            a = tx.outputs['Alpha']
            if alpha_stage:
                h, _ = t.prop("h"); a = t.math('MULTIPLY', a, t.ss(*alpha_stage, h))
            kw["Alpha"] = a
    else:
        kw["Base Color"] = color
    t.output(t.principled(**kw))
    return m

def mat_eye(img):
    m, t = new_material("noise_man_eye")
    p = t.principled(**{"Base Color": t.tex(img).outputs[0], "Roughness": .25, "Subsurface Weight": .1, "Subsurface Scale": .002,
                        "Coat Weight": 0.})
    t.output(p)
    return m

def mat_cornea():
    m, t = new_material("noise_man_cornea")
    p = t.principled(**{"Base Color": (1, 1, 1), "Roughness": 0., "Transmission Weight": 1., "IOR": 1.376})
    t.output(p)
    return m

def mat_bead():
    m, t = new_material("noise_man_bead")
    lvl, _ = t.prop("bead"); _, colr = t.prop("bead_color")
    em = t.node('ShaderNodeEmission'); t.link(colr, em.inputs['Color']); t.link(t.math('MULTIPLY', lvl, 8.), em.inputs['Strength'])
    glass = t.principled(**{"Base Color": AMBER, "Roughness": .05, "Transmission Weight": .6, "IOR": 1.54})
    t.output(t.mixs(.55, glass.outputs[0], em.outputs[0]))
    npx.write_aov(m, "amber", color=(1, 0, 0))
    return m

def build():
    bpy.ops.wm.open_mainfile(filepath=SRC)
    rng = np.random.default_rng(7)
    rig, body = O("rig"), O("body")
    coll = bpy.data.collections.new("noise_man"); bpy.context.scene.collection.children.link(coll)
    for o in list(bpy.data.objects):
        for c in list(o.users_collection): c.objects.unlink(o)
        coll.objects.link(o)
    for c in list(bpy.data.collections):
        if c != coll: bpy.data.collections.remove(c)
    bc.add_bead(rig, body, coll)
    for k, v in PROPS.items(): rig[k] = v
    for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
    rig["bead_color"] = list(AMBER)
    bc.body_attributes(body, rig, bc.scalp_density)
    for k in ("shirt", "pants"): bc.cloth_attributes(O(k), body, k)
    pants = O("pants"); Pp = bc.co_array(pants.data.vertices).astype(np.float64)
    crotch = (bc.bone_head(rig, "upperleg01.L") + bc.bone_head(rig, "upperleg01.R")) / 2 - np.array([0, 0, .06])
    pc = np.zeros(len(Pp) * 4, np.float32); pants.data.color_attributes["Col"].data.foreach_get("color", pc); pc = pc.reshape(-1, 4)
    pc[:, 0] = np.clip(np.linalg.norm(Pp - crotch, axis=1) / 1.25, 0, 1)
    pants.data.color_attributes["Col"].data.foreach_set("color", pc.ravel())
    cbv, cpv = bc.bvh_of(O("shirt")), bc.bvh_of(O("pants"))
    Xb = bc.co_array(body.data.vertices).astype(np.float64); Nb = bc.vnormals(body.data).astype(np.float64)
    cov = np.array([float(cbv.ray_cast(Vector(p + n * 1e-4), Vector(n), .03)[0] is not None or
                          cpv.ray_cast(Vector(p + n * 1e-4), Vector(n), .03)[0] is not None) for p, n in zip(Xb, Nb)])
    bc.set_key(body, "under_linen", Xb - Nb * (.007 * cov)[:, None])
    log("body attributes, under_linen", float(cov.mean()))
    hand_rework(body, rig)
    g = bc.groom(body, rig, rng, NR=NHAIR, m=10)
    frizz = append_hair_assets()
    hair = hair_curves("hair", g["S"], 4.2e-5, 1.4e-5, coll, rig, rng.random(len(g["S"])), {"lock": g["lockrand"]})
    flat = lay_flat(g["S"], g["R"], g["Rn"], bc.bvh_of(body), np.array(json.loads(rig["noise_egg"])["center"]))
    hair.data.attributes.new("flat", 'FLOAT_VECTOR', 'POINT').data.foreach_set("vector", flat.reshape(-1).astype(np.float32))
    log("hair strands", len(g["S"]), "laid flat for the first growth")
    brow_mesh, _ = bc.make_brows(body, rig, coll, rng)
    V = bc.co_array(brow_mesh.data.vertices)[::2].reshape(-1, 5, 3).astype(np.float64)
    bpy.data.objects.remove(brow_mesh); bpy.data.objects.remove(O("brows"))
    brows = hair_curves("browhair", V, 3.2e-5, 1.0e-5, coll, rig, rng.random(len(V)))
    kbb = body.data.shape_keys.key_blocks
    Xs = bc.co_array(kbb["Basis"].data).astype(np.float64); De = bc.co_array(kbb["egg"].data).astype(np.float64) - Xs
    from mathutils import kdtree
    kd = kdtree.KDTree(len(Xs))
    for i, p in enumerate(Xs): kd.insert(Vector(p), i)
    kd.balance()
    for o, roots, m in ((hair, g["R"], g["S"].shape[1]), (brows, V[:, 0], V.shape[1])):
        off = np.zeros((len(roots), 3))
        for j, r in enumerate(roots):
            nb = kd.find_n(Vector(r), 4); w = np.array([1 / (d + 1e-4) for _, _, d in nb])
            off[j] = (De[[i for _, i, _ in nb]] * w[:, None]).sum(0) / w.sum()
        o.data.attributes.new("egg_off", 'FLOAT_VECTOR', 'POINT').data.foreach_set("vector", np.repeat(off, m, axis=0).ravel().astype(np.float32))
        log(o.name, "egg offsets up to", round(float(np.linalg.norm(off, axis=1).max()) * 1000, 1), "mm")
    for o, dens_e, len_e, fz, rad, flat_e in ((hair, (.44, .53), (.44, .85), .00012, (4.2e-5, 1.4e-5), (.55, .85)),
                                              (brows, (.5, .8), (.5, .8), .00008, (3.2e-5, 1.0e-5), None)):
        md = o.modifiers.new("noise_growth", 'NODES')
        md.node_group = hair_growth_nodes(o.name + "_growth", frizz, dens_e, len_e, fz, rad, flat_e)
        sid = next(i.identifier for i in md.node_group.interface.items_tree if getattr(i, "name", "") == "h")
        sock = getattr(md.properties.inputs, sid); sock.value = 1.0
        drive(o, sock.path_from_id("value"), "h", rig, ["h"])
    for k in ("body", "shirt", "pants"):
        md = O(k).modifiers.new("noise_subdiv", 'SUBSURF'); md.levels = 0; md.render_levels = 1
    img = lambda p: bpy.data.images.load(p, check_existing=True)
    crack_img, field_img, hands_img, hand_gain = bake_body_maps(body, rig, SKIN)
    log("body maps baked")
    mats = {
        "body": mat_body(img(SKIN), img(bc.tex_path("skins/mindfront_aksel_skin/Aksel_Skin_NRM.png")), img(bc.skin_orm()),
                         crack_img, field_img, hands_img, hand_gain),
        "shirt": mat_linen("noise_man_shirt", (.74, .71, .64), img(bc.tex_path("clothes/male_casualsuit01/male_casualsuit01_normal.png"))),
        "pants": mat_linen("noise_man_pants", (.66, .62, .54), img(bc.tex_path("clothes/male_casualsuit01/male_casualsuit01_normal.png")), trousers=True),
        "hair": mat_hair("noise_man_hair", .82, .5), "browhair": mat_hair("noise_man_brows", .78, .45),
        "lashes": mat_simple("noise_man_lashes", img(bc.tex_path("eyelashes/eyelashes01/eyelashes01.png")), rough=.5,
                             alpha_from_tex=True, alpha_stage=(.48, .78)),
        "teeth": mat_simple("noise_man_teeth", img(bc.tex_path("teeth/teeth_base/teeth.png")), rough=.3, sss=.3),
        "tongue": mat_simple("noise_man_tongue", img(bc.tex_path("tongue/tongue01/tongue01_diffuse.png")), rough=.35, sss=.5),
        "beadglass": mat_bead(),
    }
    paddle = mat_porcelain_paddle()
    mats["mitten.L"] = mats["mitten.R"] = paddle
    for name, m in mats.items():
        o = O(name); o.data.materials.clear(); o.data.materials.append(m)
        if o.type == 'MESH':
            for p in o.data.polygons: p.material_index = 0
    eyes = O("eyes"); eyes.data.materials.clear(); eyes.data.materials.append(mat_eye(img(bc.tex_path("eyes/materials/brown_eye.png"))))
    eyes.data.materials.append(mat_cornea())
    uvd = eyes.data.uv_layers.active.data
    for p in eyes.data.polygons:
        uvs = np.array([uvd[l].uv[:] for l in p.loop_indices])
        p.material_index = 1 if ((uvs[:, 0] > .85) & (uvs[:, 1] < .15)).all() else 0
    for o in coll.objects:
        if o.type == 'MESH':
            for p in o.data.polygons: p.use_smooth = True
    for o in coll.objects:
        if o.type in ('MESH', 'CURVES'):
            for k in ("h", "heal", "warm", "bead", "seam_glow", "arc_nature", "heart", "heart_tone"):
                o[k] = PROPS[k]; drive(o, f'["{k}"]', k, rig, [k])
            o["bead_color"] = list(AMBER)
            for i in range(3):
                fc = o.driver_add('["bead_color"]', i); d = fc.driver; d.type = 'SCRIPTED'
                v = d.variables.new(); v.name = "c"; v.targets[0].id = rig; v.targets[0].data_path = f'["bead_color"][{i}]'
                d.expression = "c"
    body["heart_at"] = [0.0, 0.0, 0.0]
    for i, ax in enumerate("XYZ"):
        fc = body.driver_add('["heart_at"]', i); d = fc.driver; d.type = 'SCRIPTED'
        v = d.variables.new(); v.name = "p"; v.type = 'TRANSFORMS'; tg = v.targets[0]
        tg.id = rig; tg.bone_target = "bead"; tg.transform_type = f'LOC_{ax}'; tg.transform_space = 'WORLD_SPACE'
        d.expression = "p"
    EGG = f"(1 - smoothstep({EGG_E[0]}, {EGG_E[1]}, h))"
    kb = body.data.shape_keys.key_blocks
    e = json.loads(rig["noise_egg"]); ec = np.array(e["center"])
    Pg = bc.co_array(kb["egg"].data).astype(np.float64)
    def egg_r(P):
        d = P - ec; r = np.linalg.norm(d, axis=1); return d, r, bc.egg_surface(d / r[:, None], e)
    def egg_f(P):
        _, r, rs = egg_r(P); return r - rs
    X0e = bc.co_array(kb["Basis"].data).astype(np.float64)
    dg_, rg_, rsg = egg_r(Pg)
    sunk = (np.linalg.norm(Pg - X0e, axis=1) > 1e-5) & (rg_ < rsg - .00003)
    Pg[sunk] = ec + dg_[sunk] / rg_[sunk, None] * (rsg[sunk, None] - .00003)
    kb["egg"].data.foreach_set("co", Pg.astype(np.float32).ravel())
    log("egg: raised", int(sunk.sum()), "cavity verts to the surface")
    gN = np.zeros_like(Pg)
    for a in range(3):
        o = np.zeros(3); o[a] = 1e-4; gN[:, a] = (egg_f(Pg + o) - egg_f(Pg - o)) / 2e-4
    ea = body.data.attributes.get("egg_n") or body.data.attributes.new("egg_n", 'FLOAT_VECTOR', 'POINT')
    ea.data.foreach_set("vector", bc.nrm_rows(gN).astype(np.float32).ravel())
    qr = (rig.matrix_world @ rig.data.bones["head"].matrix_local).to_quaternion()
    bw, bx, by, bz = (f"({v:.7f})" for v in (qr.w, -qr.x, -qr.y, -qr.z))
    body["head_qw"] = 1.0; body["head_qv"] = [0.0, 0.0, 0.0]
    for path, idx, ex in (('["head_qw"]', -1, f"w*{bw} - x*{bx} - y*{by} - z*{bz}"),
                          ('["head_qv"]', 0, f"w*{bx} + x*{bw} + y*{bz} - z*{by}"),
                          ('["head_qv"]', 1, f"w*{by} - x*{bz} + y*{bw} + z*{bx}"),
                          ('["head_qv"]', 2, f"w*{bz} + x*{by} - y*{bx} + z*{bw}")):
        fc = body.driver_add(path, idx) if idx >= 0 else body.driver_add(path); d = fc.driver; d.type = 'SCRIPTED'
        for nm in "wxyz":
            v = d.variables.new(); v.name = nm; v.type = 'TRANSFORMS'; tg = v.targets[0]
            tg.id = rig; tg.bone_target = "head"; tg.transform_type = f'ROT_{nm.upper()}'
            tg.rotation_mode = 'QUATERNION'; tg.transform_space = 'WORLD_SPACE'
        d.expression = ex
        assert d.is_simple_expression, ex
    drive(kb["egg"], "value", EGG, rig, ["h"])
    eyes = O("eyes"); Xe = bc.co_array(eyes.data.vertices).astype(np.float64)
    Pe = bc.co_array(kb["egg"].data).astype(np.float64)
    bme = bmesh.new(); bme.from_mesh(body.data)
    for v, p in zip(bme.verts, Pe): v.co = Vector(p)
    egg_tree = bvhtree.BVHTree.FromBMesh(bme); bme.free()
    Ye = Xe.copy()
    for s in (1, -1):
        sel = Xe[:, 0] * s > 0; need = 0.0
        for p in Xe[sel]:
            hit = egg_tree.ray_cast(Vector((p[0], -.5, p[2])), Vector((0, 1, 0)), 1.)
            if hit[0] is not None: need = max(need, hit[0].y - p[1] + .002)
        Ye[sel, 1] += need
        log("eye", "L" if s > 0 else "R", "sinks", round(need * 1000, 1), "mm into the egg")
    eyes.shape_key_add(name="Basis", from_mix=False)
    drive(bc.set_key(eyes, "egg", Ye), "value", EGG, rig, ["h"])
    for b in ("eye.L", "eye.R"):
        con = rig.pose.bones[b].constraints.new('LIMIT_ROTATION'); con.name = "noise_eyes_shut"; con.owner_space = 'LOCAL'
        for ax in "xyz":
            setattr(con, f"use_limit_{ax}", True); setattr(con, f"min_{ax}", 0.0); setattr(con, f"max_{ax}", 0.0)
        drive(con, "influence", f"smoothstep(0.1, 0.3, {EGG})", rig, ["h"])
    HEART = "((heart > -0.5) * heart + (heart < -0.5) * smoothstep(0.265, 0.32, h))"
    X0 = bc.co_array(kb["Basis"].data).astype(np.float64)
    rside = (X0[:, 0] < 0)[:, None]
    names, Wv = bc.vg_matrix(body)
    hbR = bc.descendants(rig, "wrist.R") | {"wrist.R"}
    mR = np.clip(bc.wsum(names, Wv, lambda n: n in hbR) * 1.4, 0, 1)[:, None]
    Xm, Xp = (bc.co_array(kb[k].data).astype(np.float64) for k in ("mitten", "porcelain"))
    mitR = bc.set_key(body, "mitten.R", np.where(rside, Xm, X0)); kb["mitten"].data.foreach_set("co", np.where(rside, X0, Xm).astype(np.float32).ravel())
    porR = bc.set_key(body, "porcelain.handR", X0 + (Xp - X0) * mR)
    kb["porcelain"].data.foreach_set("co", (X0 + (Xp - X0) * (1 - mR)).astype(np.float32).ravel())
    drive(kb["porcelain"], "value", "1 - smoothstep(0.02, 0.8, h)", rig, ["h"])
    drive(kb["mitten"], "value", "1 - smoothstep(0.1, 0.5, h)", rig, ["h"])
    drive(mitR, "value", f"(1 - smoothstep(0.1, 0.5, h)) * (1 - smoothstep(0, 0.12, {HEART}))", rig, ["h", "heart"])
    drive(porR, "value", f"(1 - smoothstep(0.02, 0.8, h)) * (1 - smoothstep(0, 0.12, {HEART}))", rig, ["h", "heart"])
    drive(kb["under_linen"], "value", "smoothstep(0.42, 0.7, h)", rig, ["h"])
    shut = "(1 - smoothstep(0.515, 0.55, h))"
    lid = f"max({shut} - {EGG}, 0)"
    face = f"(1 - {EGG})"
    expr = {"blinkL": f"max({lid}, max(blink, blinkL) * {face})",
            "blinkR": f"max({lid}, max(blink, blinkR) * {face})",
            "squint": f"squint * {face}", "smile": f"smile * {face}", "jawOpen": f"jaw * {face}", "breath": "breath"}
    names = {"blinkL": ["h", "blink", "blinkL"], "blinkR": ["h", "blink", "blinkR"], "squint": ["h", "squint"],
             "smile": ["h", "smile"], "jawOpen": ["h", "jaw"], "breath": ["breath"]}
    for o in (body, O("lashes"), O("teeth"), O("tongue"), O("shirt")):
        if not o.data.shape_keys: continue
        for k, e in expr.items():
            if k in o.data.shape_keys.key_blocks: drive(o.data.shape_keys.key_blocks[k], "value", e, rig, names[k])
    for p in (O("mitten.L"), O("mitten.R")):
        drive(p.data.shape_keys.key_blocks["open"], "value", "smoothstep(0.03, 0.16, h)", rig, ["h"])
        drive(p, "hide_render", "h > 0.22", rig, ["h"]); drive(p, "hide_viewport", "h > 0.22", rig, ["h"])
    for k, e in (("eyes", f"{EGG} > 0.97"), ("teeth", f"{EGG} > 0.3"), ("tongue", f"{EGG} > 0.3"), ("lashes", "h < 0.48"),
                 ("shirt", "h < 0.4"), ("pants", "h < 0.34"), ("hair", "h < 0.44"), ("browhair", "h < 0.5")):
        drive(O(k), "hide_render", e, rig, ["h"]); drive(O(k), "hide_viewport", e, rig, ["h"])
    rig["noise_man"] = json.dumps({"kinds": {o.name: o.name for o in coll.objects}, "version": 1})
    for o in coll.objects: o["noise_kind"] = o.name
    bpy.context.scene.render.engine = 'CYCLES'
    for mat in {s.material for o in coll.objects for s in getattr(o, "material_slots", []) if s.material}:
        if mat.name == "noise_man_skin": continue
        t = NT(mat.node_tree)
        if mat.name == "noise_man_bead": npx.write_aov(mat, "local_arc", value=.9)
        elif mat.name == "noise_man_paddle": npx.write_aov(mat, "local_arc", socket=t.math('MULTIPLY', stage_values(t)["warm"], .8))
        else: npx.write_aov(mat, "local_arc", socket=figure_arc(t, t.prop("h")[0]))
    npx.mark_figures(coll)
    for vl in bpy.context.scene.view_layers:
        npx.ensure_aovs(vl)
    for lib in list(bpy.data.libraries):
        if "datafiles" in lib.filepath: bpy.data.libraries.remove(lib)
    import shutil
    tex = os.path.join(HERE, "tex"); os.makedirs(tex, exist_ok=True)
    for im in list(bpy.data.images):
        if im.users == 0:
            bpy.data.images.remove(im); continue
        p = bpy.path.abspath(im.filepath) if im.filepath else ""
        if p and os.path.exists(p) and not p.startswith(tex + os.sep):
            dst = os.path.join(tex, os.path.basename(p))
            shutil.copy2(p, dst); im.filepath = dst
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    tmp = OUT[:-len(".blend")] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    os.replace(tmp, OUT)
    log("saved", OUT, round(os.path.getsize(OUT) / 1e6, 1), "MB")

if __name__ == "__main__":
    build()
