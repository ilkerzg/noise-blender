import json, os
import numpy as np
import retarget as rt

FPS = 24.


def monotone(keys):
    x = np.array([k[0] for k in keys], float)
    y = np.array([k[1] for k in keys], float)
    if len(x) == 1:
        return lambda f: y[0] + (np.asarray(f, float) - x[0]) / FPS
    d = np.diff(y) / np.diff(x)
    m = np.empty(len(x))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        m[i] = 0. if d[i - 1] * d[i] <= 0 else 2. / (1. / d[i - 1] + 1. / d[i])

    def ev(f):
        f = np.asarray(f, float)
        out = np.empty_like(f)
        lo, hi = f < x[0], f > x[-1]
        out[lo] = y[0] + (f[lo] - x[0]) / FPS
        out[hi] = y[-1] + (f[hi] - x[-1]) / FPS
        mid = ~(lo | hi)
        fm = f[mid]
        i = np.clip(np.searchsorted(x, fm, side='right') - 1, 0, len(x) - 2)
        h = x[i + 1] - x[i]
        t = (fm - x[i]) / h
        t2, t3 = t * t, t * t * t
        out[mid] = ((2 * t3 - 3 * t2 + 1) * y[i] + (t3 - 2 * t2 + t) * h * m[i] +
                    (-2 * t3 + 3 * t2) * y[i + 1] + (t3 - t2) * h * m[i + 1])
        return out
    return ev


def smoother(e0, e1, x):
    u = np.clip((np.asarray(x, float) - e0) / max(e1 - e0, 1e-9), 0., 1.)
    return u * u * u * (u * (u * 6 - 15) + 10)


def curve(keys):
    def ev(f):
        f = np.asarray(f, float)
        v = np.full(f.shape, float(keys[0][1]))
        for (f0, v0), (f1, v1) in zip(keys[:-1], keys[1:]):
            v = np.where(f >= f0, v0 + (v1 - v0) * smoother(f0, f1, f), v)
        return v
    return ev


class Seg:
    def __init__(self, motion, keys, blend=None, name=''):
        self.m, self.warp, self.blend, self.name = motion, monotone(keys), blend, name or motion.name
        self.keys = keys
        self.yaw, self.offset = 0., np.zeros(3)

    def raw(self, frames):
        t = self.warp(frames) * self.m.fps
        return self.m.sample(t)

    def at(self, frames):
        L, P = self.raw(frames)
        return rt.transform_root(L, P, self.yaw, offset=self.offset)


class Layer:
    def __init__(self, motion, keys, ref, weight, joints=None, root=True, name='', replace=False):
        self.m, self.warp, self.ref, self.w = motion, monotone(keys), ref, curve(weight)
        self.joints, self.root, self.name, self.replace = joints, root and not replace, name or motion.name, replace


def hips_xy(m, X):
    i = m.idx
    return .5 * (X[..., i['L_Hip'], :2] + X[..., i['R_Hip'], :2])


class Tweak:
    def __init__(self, joints, axis, angle, pre=False):
        self.joints, self.axis, self.angle, self.pre = joints, np.asarray(axis, float), curve(angle), pre


class Performance:
    def __init__(self, f0, f1, segs, layers=(), tweaks=()):
        self.f0, self.f1, self.segs, self.layers, self.tweaks = f0, f1, segs, list(layers), list(tweaks)
        self.frames = np.arange(f0, f1 + 1, dtype=float)
        m = segs[0].m
        ab = [i for i, s in enumerate(segs) if getattr(s, 'absolute', False)]
        first = ab[0] if ab else 0
        for i in range(first - 1, -1, -1):
            self._align(m, segs[i + 1], segs[i], segs[i + 1].blend)
        for i in range(first + 1, len(segs)):
            if not getattr(segs[i], 'absolute', False):
                self._align(m, segs[i - 1], segs[i], segs[i].blend)

    @staticmethod
    def _align(m, a, b, blend):
        fc = np.array([.5 * (blend[0] + blend[1])])
        La, Pa = a.at(fc)
        Lb, Pb = b.raw(fc)
        Da, Xa = rt.fk(m, La, Pa)
        Db, Xb = rt.fk(m, Lb, Pb)
        b.yaw = float(rt.src_heading(m, Da, Xa)[0] - rt.src_heading(m, Db, Xb)[0])
        Lb2, Pb2 = rt.transform_root(Lb, Pb, b.yaw)
        Db2, Xb2 = rt.fk(m, Lb2, Pb2)
        d = hips_xy(m, Xa)[0] - hips_xy(m, Xb2)[0]
        dz = feet_low(m, Xa)[0] - feet_low(m, Xb2)[0]
        b.offset = np.array([d[0], d[1], dz])

    def weights(self):
        F = self.frames
        W = np.zeros((len(self.segs), len(F)))
        W[0] = 1.
        for k, s in enumerate(self.segs[1:], 1):
            w = smoother(s.blend[0], s.blend[1], F)
            W[:k] *= (1. - w)
            W[k] = w
        return W

    def sample(self):
        F = self.frames
        L, P = self.segs[0].at(F)
        for s in self.segs[1:]:
            w = smoother(s.blend[0], s.blend[1], F)
            Ls, Ps = s.at(F)
            L = rt.qslerp(L, Ls, w[:, None])
            P = P + (Ps - P) * w[:, None]
        m = self.segs[0].m
        for lay in self.layers:
            w = lay.w(F)
            t = lay.warp(F) * lay.m.fps
            if lay.replace:
                Ll, _ = lay.m.sample(t)
                mask = np.isin(m.names, lay.joints)
                L[:, mask] = rt.qslerp(L[:, mask], Ll[:, mask], w[:, None])
                continue
            Ll, Pl = lay.m.sample(t)
            Lr, Pr = lay.m.sample(np.array([lay.ref * lay.m.fps]))
            dq = rt.qmul(rt.qconj(Lr), Ll)
            mask = np.ones(len(m.names), bool) if lay.joints is None else np.isin(m.names, lay.joints)
            if not lay.root:
                mask[0] = False
            dq[:, ~mask] = [1., 0., 0., 0.]
            dq = rt.qslerp(np.array([1., 0., 0., 0.]), dq, w[:, None])
            L = rt.qmul(L, dq)
            if lay.root:
                Dl, Xl = rt.fk(m, Lr, Pr)
                D, X = rt.fk(m, L, P)
                dyaw = rt.src_heading(m, D, X) - rt.src_heading(m, Dl, Xl)[0]
                P = P + rt.qrot(rt.qyaw(dyaw), (Pl - Pr)) * w[:, None]
        for tw in self.tweaks:
            a = tw.angle(F)
            for j, share in tw.joints.items():
                k = m.idx[j]
                q = rt.qaxis(tw.axis, a * share)
                L[:, k] = rt.qmul(q, L[:, k]) if tw.pre else rt.qmul(L[:, k], q)
        return rt.qnorm(L), P


def feet_low(m, X):
    i = m.idx
    return np.min(np.stack([X[..., i[j], 2] for j in ('L_Ankle', 'R_Ankle', 'L_Foot', 'R_Foot')], -1), -1)


def feet_xy(m, X):
    i = m.idx
    return .25 * (X[..., i['L_Ankle'], :2] + X[..., i['R_Ankle'], :2] + X[..., i['L_Foot'], :2] + X[..., i['R_Foot'], :2])


def normalize(m, L, P, heading0=0., n_avg=12):
    D, X = rt.fk(m, L, P)
    h = rt.src_heading(m, D, X)
    yaw = heading0 - np.angle(np.mean(np.exp(1j * h[:n_avg])))
    L, P = rt.transform_root(L, P, yaw)
    D, X = rt.fk(m, L, P)
    c = feet_xy(m, X)[0]
    P = P - np.array([c[0], c[1], 0.])
    return L, P


def fit_turn(m, L, P, total, n_avg=12):
    D, X = rt.fk(m, L, P)
    h = np.unwrap(rt.src_heading(m, D, X))
    h0, h1 = h[:n_avg].mean(), h[-n_avg:].mean()
    if abs(total) < 1e-9:
        k, corr = 0., -(h - h0)
    else:
        k = total / (h1 - h0) if abs(h1 - h0) > 1e-6 else 1.
        corr = (h - h0) * (k - 1.)
    piv = hips_xy(m, X)
    Lc, Pc = L.copy(), P.copy()
    for f in range(len(L)):
        Lc[f:f + 1], Pc[f:f + 1] = rt.transform_root(L[f:f + 1], P[f:f + 1], corr[f], pivot=piv[f])
    return Lc, Pc, {'turn_src_deg': float(np.degrees(h1 - h0)), 'scale': float(k)}


def signals(m, L, P):
    D, X = rt.fk(m, L, P)
    i = m.idx
    hd = np.degrees(np.unwrap(rt.src_heading(m, D, X)))
    def pitch(j):
        f = rt.qrot(D[:, i[j]], np.array([0., -1., 0.]))
        return np.degrees(np.arcsin(np.clip(f[:, 2], -1, 1)))
    axis = .5 * (X[:, i['L_Hip']] + X[:, i['R_Hip']])
    spread = .5 * sum(np.linalg.norm((X[:, i[s + '_Wrist']] - axis)[:, :2], axis=1) for s in 'LR')
    return {'heading': hd, 'head_pitch': pitch('Head'), 'chest_pitch': pitch('Spine3'), 'spread': spread,
            'pelvis_z': X[:, 0, 2]}


def straighten(m, L, P, window=24, lateral=True):
    D, X = rt.fk(m, L, P)
    h = np.unwrap(rt.src_heading(m, D, X))
    drift = rt._smooth(h - h[0], window // 2) if window > 1 else h - h[0]
    piv = hips_xy(m, X)
    Lc, Pc = L.copy(), P.copy()
    for f in range(len(L)):
        Lc[f:f + 1], Pc[f:f + 1] = rt.transform_root(L[f:f + 1], P[f:f + 1], -drift[f], pivot=piv[f])
    if lateral:
        D, X = rt.fk(m, Lc, Pc)
        fwd = np.array([np.sin(h[0]), -np.cos(h[0])])
        side = np.array([-fwd[1], fwd[0]])
        hx = hips_xy(m, X)
        off = (hx - hx[0]) @ side
        Pc[:, :2] -= rt._smooth(off, window // 2)[:, None] * side
    return Lc, Pc


def bake_shot(arm, m, L, P, name, out_glb, ground=0., sink=0., extra=None, hip_shift=None, report=None, f0=0):
    D, X = rt.fk(m, L, P)
    R = rt.Retargeter(arm, m)
    Rw, Hw = R.solve(D, X)
    if hip_shift is not None:
        sh = hip_shift(R, Hw) if callable(hip_shift) else hip_shift
        Hw[:, :, :2] += np.asarray(sh)[:, None, :]
    rep = {} if report is None else report
    R.lock_feet(Rw, Hw, ground=ground, sink=sink, report=rep)
    g = ground if callable(ground) else (lambda xy: np.full(len(xy), float(ground)))
    for sd in 'LR':
        cp, lz = R.contact_point(Rw, Hw, sd)
        near = (lz - g(cp[:, :2]) + sink) < .02
        sl = np.linalg.norm(R.slide(Rw, Hw, sd), axis=1)
        rep['skate_mm_per_frame_max_' + sd] = round(float(sl[near].max() * 1000) if near.any() else 0., 2)
        rep['skate_mm_total_' + sd] = round(float(sl[near].sum() * 1000), 1)
    act = R.bake(Rw, Hw, name, frame0=f0, extra=extra)
    import bpy
    scn = bpy.context.scene
    scn.frame_start, scn.frame_end = f0, f0 + len(L) - 1
    scn.render.fps = 24
    rt.export_clips(arm, out_glb, [act])
    arm.animation_data.action = act
    return R, Rw, Hw, act, rep


def beat_table(m, L, P, f0, step=6):
    sg = signals(m, L, P)
    return ['%d  heading %7.1f  head %6.1f  chest %5.1f  spread %.3f  pelvis %.3f' % (
        f, sg['heading'][f - f0], sg['head_pitch'][f - f0], sg['chest_pitch'][f - f0], sg['spread'][f - f0],
        sg['pelvis_z'][f - f0]) for f in range(f0, f0 + len(L), step)]


LIB = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'blender', 'assets',
                                    'motions'))


def publish(arm, act, shot, meta=None, lib=LIB):
    import bpy
    os.makedirs(lib, exist_ok=True)
    act.name = shot
    act.use_fake_user = True
    for k, v in (meta or {}).items():
        act[k] = json.dumps(v) if isinstance(v, (dict, list)) else v
    keep = arm.name
    arm.name = 'noise_rig'
    arm.animation_data.action = act
    path = os.path.join(lib, shot + '.blend')
    bpy.data.libraries.write(path, {act, arm}, fake_user=True, compress=True)
    arm.name = keep
    fr = act.frame_range
    json.dump(dict(meta or {}, shot=shot, action=shot, frames=[int(fr[0]), int(fr[1])], file=shot + '.blend'),
              open(os.path.join(lib, shot + '.json'), 'w'), indent=1)
    return path
