import math, os
import numpy as np
import bpy
import mathutils


def qmul(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw], -1)


def qconj(q):
    return q * np.array([1., -1., -1., -1.])


def qrot(q, v):
    u = q[..., 1:]
    w = q[..., :1]
    t = 2. * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def qnorm(q):
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def qslerp(a, b, t):
    t = np.asarray(t, float)[..., None] if np.ndim(t) else float(t)
    d = np.sum(a * b, -1, keepdims=True)
    b = np.where(d < 0, -b, b)
    d = np.abs(d)
    lin = d > .9995
    th = np.arccos(np.clip(d, -1, 1))
    s = np.sin(th)
    s = np.where(lin, 1., s)
    wa = np.where(lin, 1. - t, np.sin((1. - t) * th) / s)
    wb = np.where(lin, t, np.sin(t * th) / s)
    return qnorm(wa * a + wb * b)


def qarc(u, v):
    u = u / np.linalg.norm(u, axis=-1, keepdims=True)
    v = v / np.linalg.norm(v, axis=-1, keepdims=True)
    d = np.sum(u * v, -1, keepdims=True)
    c = np.cross(u, v)
    q = np.concatenate([1. + d, c], -1)
    bad = (1. + d[..., 0]) < 1e-8
    if np.any(bad):
        ax = np.cross(u, np.array([1., 0., 0.]))
        ax = np.where(np.linalg.norm(ax, axis=-1, keepdims=True) < 1e-6, np.cross(u, np.array([0., 1., 0.])), ax)
        q = np.where(bad[..., None], np.concatenate([np.zeros_like(d), ax], -1), q)
    return qnorm(q)


def qaxis(axis, ang):
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    ang = np.asarray(ang, float)
    return np.concatenate([np.cos(ang / 2)[..., None], np.sin(ang / 2)[..., None] * axis], -1)


def qyaw(ang):
    return qaxis([0., 0., 1.], ang)


def q_from_mat(m):
    return np.array(mathutils.Matrix(m).to_quaternion())


def q_to_mat(q):
    return np.array(mathutils.Quaternion(q).to_matrix())


def qtwist(q, axis):
    p = np.sum(q[..., 1:] * axis, -1, keepdims=True) * axis
    t = np.concatenate([q[..., :1], p], -1)
    n = np.linalg.norm(t, axis=-1, keepdims=True)
    return np.where(n < 1e-9, np.array([1., 0., 0., 0.]), t / np.maximum(n, 1e-9))


def qcontinuous(q):
    q = q.copy()
    for i in range(1, len(q)):
        s = np.sum(q[i] * q[i - 1], -1) < 0
        q[i][s] *= -1
    return q


def heading(fwd):
    return np.arctan2(fwd[..., 0], -fwd[..., 1])


def smoothstep(e0, e1, x):
    u = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0., 1.)
    return u * u * (3. - 2. * u)


class Motion:

    def __init__(self, names, parents, J0, L, P, fps, name=''):
        self.names, self.parents, self.J0, self.L, self.P, self.fps, self.name = names, parents, J0, L, P, fps, name
        self.idx = {n: i for i, n in enumerate(names)}

    @property
    def n(self):
        return len(self.L)

    def sample(self, t):
        t = np.clip(np.asarray(t, float), 0, self.n - 1)
        i0 = np.floor(t).astype(int)
        i1 = np.minimum(i0 + 1, self.n - 1)
        a = t - i0
        L = qslerp(self.L[i0], self.L[i1], a[..., None] if np.ndim(a) else a)
        P = self.P[i0] + (self.P[i1] - self.P[i0]) * (a[..., None] if np.ndim(a) else a)
        return L, P


def fk(motion, L, P):
    J = len(motion.names)
    D = np.empty(L.shape)
    X = np.empty(L.shape[:-1] + (3,))
    for j in range(J):
        p = motion.parents[j]
        if p < 0:
            D[..., j, :] = L[..., j, :]
            X[..., j, :] = P
        else:
            D[..., j, :] = qmul(D[..., p, :], L[..., j, :])
            X[..., j, :] = X[..., p, :] + qrot(D[..., p, :], motion.J0[j] - motion.J0[p])
    return D, X


def load_smplh(path, name=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE')
    scn = bpy.context.scene
    act = arm.animation_data.action
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    bones = list(arm.data.bones)
    names = [b.name for b in bones]
    parents = [names.index(b.parent.name) if b.parent else -1 for b in bones]
    W = arm.matrix_world
    R0 = [q_from_mat((W @ b.matrix_local).to_3x3().normalized()) for b in bones]
    J0 = np.array([tuple(W @ b.head_local) for b in bones])
    N = f1 - f0 + 1
    Dw = np.empty((N, len(bones), 4))
    P = np.empty((N, 3))
    pbs = [arm.pose.bones[n] for n in names]
    for i, f in enumerate(range(f0, f1 + 1)):
        scn.frame_set(f)
        for j, pb in enumerate(pbs):
            Rw = q_from_mat((W @ pb.matrix).to_3x3().normalized())
            Dw[i, j] = qmul(Rw, qconj(R0[j]))
        P[i] = tuple(W @ pbs[0].head)
    fps = scn.render.fps / scn.render.fps_base
    L = np.empty_like(Dw)
    for j, p in enumerate(parents):
        L[:, j] = Dw[:, j] if p < 0 else qmul(qconj(Dw[:, p]), Dw[:, j])
    L = qcontinuous(qnorm(L))
    acts = {o.animation_data.action for o in new if o.animation_data and o.animation_data.action}
    datas = {o.data for o in new if o.data is not None}
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    for d in datas:
        if isinstance(d, bpy.types.Mesh): bpy.data.meshes.remove(d)
        elif isinstance(d, bpy.types.Armature): bpy.data.armatures.remove(d)
    for a in acts:
        bpy.data.actions.remove(a)
    m = Motion(names, parents, J0, L, P, fps, name or os.path.splitext(os.path.basename(path))[0])
    return m


def src_heading(motion, D, X):
    i = motion.idx
    across = (X[..., i['L_Hip'], :] - X[..., i['R_Hip'], :]) + (X[..., i['L_Shoulder'], :] - X[..., i['R_Shoulder'], :])
    fwd = np.cross(across, np.array([0., 0., 1.]))
    return heading(fwd)


def transform_root(L, P, yaw, pivot=(0., 0.), offset=(0., 0., 0.)):
    q = qyaw(np.asarray(yaw, float))
    L = L.copy()
    L[..., 0, :] = qmul(q, L[..., 0, :])
    pv = np.array([pivot[0], pivot[1], 0.])
    P = qrot(q, P - pv) + pv + np.asarray(offset, float)
    return L, P


S = ('L', 'R')


def default_map():
    m = {
        'root': ('Pelvis', 'keep', None),
        'spine05': (('Pelvis', 'Spine1', .5), 'keep', None),
        'spine04': ('Spine1', 'keep', None),
        'spine03': ('Spine2', 'keep', None),
        'spine02': (('Spine2', 'Spine3', .5), 'keep', None),
        'spine01': ('Spine3', 'keep', None),
        'neck01': (('Spine3', 'Neck', 1 / 3), 'keep', None),
        'neck02': (('Spine3', 'Neck', 2 / 3), 'keep', None),
        'neck03': ('Neck', 'keep', None),
        'head': ('Head', 'keep', None),
    }
    for s in S:
        m.update({
            'clavicle.' + s: (s + '_Collar', 'dir', (s + '_Collar', s + '_Shoulder', 'upperarm01.' + s)),
            'shoulder01.' + s: (s + '_Collar', 'keep', None),
            'upperarm01.' + s: (s + '_Shoulder', 'dir', (s + '_Shoulder', s + '_Elbow', 'lowerarm01.' + s)),
            'upperarm02.' + s: (s + '_Shoulder', 'keep', None),
            'lowerarm01.' + s: (s + '_Elbow', 'dir', (s + '_Elbow', s + '_Wrist', 'wrist.' + s)),
            'lowerarm02.' + s: (s + '_Elbow', 'twist', (s + '_Wrist', .5)),
            'wrist.' + s: (s + '_Wrist', 'frame', (s + '_Wrist', s + '_Middle1', s + '_Index1', s + '_Pinky1')),
            'upperleg01.' + s: (s + '_Hip', 'dir', (s + '_Hip', s + '_Knee', 'lowerleg01.' + s)),
            'upperleg02.' + s: (s + '_Hip', 'keep', None),
            'lowerleg01.' + s: (s + '_Knee', 'dir', (s + '_Knee', s + '_Ankle', 'foot.' + s)),
            'lowerleg02.' + s: (s + '_Knee', 'keep', None),
            'foot.' + s: (s + '_Ankle', 'dir', (s + '_Ankle', s + '_Foot', 'toe3-1.' + s)),
        })
        for k in range(1, 6):
            m['toe%d-1.%s' % (k, s)] = (s + '_Foot', 'keep', None)
        for k, f in enumerate(('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'), 1):
            for n in (1, 2, 3):
                a = '%s_%s%d' % (s, f, n)
                b = '%s_%s%d' % (s, f, n + 1) if n < 3 else None
                tn = 'finger%d-%d.%s' % (k, n, s)
                seg = (a, b, 'finger%d-%d.%s' % (k, n + 1, s)) if b else ('%s_%s%d' % (s, f, n - 1), a, None)
                m[tn] = (a, 'dir', seg)
    return m


class Rig:

    def __init__(self, arm):
        self.arm = arm
        bones = list(arm.data.bones)
        self.names = [b.name for b in bones]
        self.bi = {n: i for i, n in enumerate(self.names)}
        self.parent = [self.bi[b.parent.name] if b.parent else -1 for b in bones]
        self.R0 = np.array([q_from_mat(b.matrix_local.to_3x3().normalized()) for b in bones])
        self.H0 = np.array([tuple(b.head_local) for b in bones])
        self.T0 = np.array([tuple(b.tail_local) for b in bones])
        self.keyed = set()
        self.sole = {}
        for s in S:
            fi = self.bi['foot.' + s]
            ank = self.H0[fi]
            toes = np.mean([self.H0[self.bi['toe%d-1.%s' % (k, s)]] for k in range(1, 6)], 0)
            fwd = toes - ank
            fwd[2] = 0
            fwd /= np.linalg.norm(fwd)
            heel = np.array([ank[0], ank[1], 0.]) - .045 * fwd
            ball = np.array([toes[0], toes[1], 0.])
            tip = ball + .055 * fwd
            self.sole[s] = (fi, self.bi['toe3-1.' + s], heel, ball, tip)

    def read_action(self, action, frames):
        arm = self.arm
        if arm.animation_data is None:
            arm.animation_data_create()
        ad = arm.animation_data
        keep, keep_slot = ad.action, getattr(ad, 'action_slot', None)
        ad.action = action
        if getattr(action, 'slots', None) and ad.action_slot is None:
            ad.action_slot = action.slots[0]
        use_quaternions(arm, action)
        scn = bpy.context.scene
        N, B = len(frames), len(self.names)
        Rw, Hw = np.empty((N, B, 4)), np.empty((N, B, 3))
        pbs = [arm.pose.bones[n] for n in self.names]
        for i, f in enumerate(frames):
            scn.frame_set(int(f))
            for j, pb in enumerate(pbs):
                m = pb.matrix
                Rw[i, j] = q_from_mat(m.to_3x3().normalized())
                Hw[i, j] = tuple(m.translation)
        ad.action = keep
        if keep is not None and keep_slot is not None and getattr(ad, 'action_slot', 1) is None:
            ad.action_slot = keep_slot
        for fc in _action_fcurves(action):
            if fc.data_path.startswith('pose.bones["'):
                self.keyed.add(fc.data_path.split('"')[1])
        return qcontinuous(Rw), Hw


    def mirror(self, Rw, Hw):
        sw = lambda n: n[:-2] + ('.R' if n.endswith('.L') else '.L') if n.endswith(('.L', '.R')) else n
        pair = [self.bi.get(sw(n), i) for i, n in enumerate(self.names)]
        D = qmul(Rw, qconj(self.R0)[None])[:, pair] * np.array([1., 1., -1., -1.])
        return qcontinuous(qmul(D, self.R0[None])), Hw[:, pair] * np.array([-1., 1., 1.])

    def fk_pos(self, Rw, Hw, rootH):
        for i, n in enumerate(self.names):
            p = self.parent[i]
            if p < 0:
                Hw[:, i] = rootH
            else:
                Hw[:, i] = Hw[:, p] + qrot(qmul(Rw[:, p], qconj(self.R0[p])), self.H0[i] - self.H0[p])

    def sole_points(self, Rw, Hw, s):
        fi, ti, heel, ball, tip = self.sole[s]
        qf = qmul(Rw[:, fi], qconj(self.R0[fi]))
        qt = qmul(Rw[:, ti], qconj(self.R0[ti]))
        h = Hw[:, fi] + qrot(qf, heel - self.H0[fi])
        b = Hw[:, fi] + qrot(qf, ball - self.H0[fi])
        t = Hw[:, ti] + qrot(qt, tip - self.H0[ti])
        return h, b, t

    def contact_point(self, Rw, Hw, s, weights=False):
        pts = np.stack(self.sole_points(Rw, Hw, s), 1)
        z = pts[..., 2]
        w = np.exp(-(z - z.min(1, keepdims=True)) / .008)
        w /= w.sum(1, keepdims=True)
        cp = np.sum(pts * w[..., None], 1)
        return (cp, z.min(1), pts, w) if weights else (cp, z.min(1))

    def ground_gap(self, Rw, Hw, s, ground, dxy=None):
        pts = np.stack(self.sole_points(Rw, Hw, s), 1)
        xy = pts[..., :2] if dxy is None else pts[..., :2] + dxy[:, None, :]
        gap = pts[..., 2] - np.asarray(ground(xy.reshape(-1, 2)), float).reshape(len(pts), 3)
        return gap.min(1), gap

    def slide(self, Rw, Hw, s):
        cp, lz, pts, w = self.contact_point(Rw, Hw, s, weights=True)
        d = np.zeros((len(cp), 2))
        d[1:] = np.sum((pts[1:, :, :2] - pts[:-1, :, :2]) * w[1:, :, None], 1)
        return d

    def lock_feet(self, Rw, Hw, ground=0., z_in=.012, z_off=.03, v_off=.06, blend=4, sink=0., follow=True,
                  floor_mode='track', free=None, known=None, hold=None, report=None):
        N = len(Rw)
        terrain = callable(ground)
        gfun = ground if terrain else (lambda xy: np.full(len(xy), float(ground)))
        ri = self.bi['root']
        def rel_low(s):
            cp, _ = self.contact_point(Rw, Hw, s)
            return cp, self.ground_gap(Rw, Hw, s, gfun)[0]
        def flat_low(s):
            return self.contact_point(Rw, Hw, s)
        low = flat_low if terrain and floor_mode != 'none' else rel_low
        lows = np.minimum(*[low(s)[1] for s in S])
        if floor_mode == 'none':
            floor_t = np.zeros(N)
        elif floor_mode == 'contacts':
            fz = []
            for s in S:
                _, lz_ = low(s)
                v_ = np.linalg.norm(self.slide(Rw, Hw, s), axis=1)
                loc = np.array([lz_[max(0, i - 4):i + 5].min() for i in range(N)])
                st = (lz_ - loc < .015) & (v_ < max(v_off, .02))
                fz += [(i, lz_[i]) for i in np.nonzero(st)[0]]
            if fz:
                fz.sort()
                fi_ = np.array([f for f, _ in fz], float)
                zz = np.array([z for _, z in fz])
                ui, inv = np.unique(fi_, return_inverse=True)
                zm = np.full(len(ui), np.inf)
                np.minimum.at(zm, inv, zz)
                floor_t = _smooth(np.interp(np.arange(N), ui, zm), 3)
            else:
                floor_t = np.full(N, np.percentile(lows, 10))
        else:
            floor_t = (_smooth(lows, 6) if floor_mode == 'track' else _smooth(lows, 24) if floor_mode == 'trend' else
                       np.full(N, np.percentile(lows, 10)))
        if hold is not None and hold.any():
            for i in range(N):
                if hold[i]:
                    floor_t[i] = floor_t[i - 1] if i else floor_t[np.argmin(hold)]
        Hw[:, :, 2] -= floor_t[:, None]
        floor = float(np.median(floor_t))
        contacts, targets, clear = {}, {}, {}
        for s in S:
            cp, lz = low(s)
            clear[s] = np.maximum(lz, 0.)
            v = np.linalg.norm(self.slide(Rw, Hw, s), axis=1)
            c = np.zeros(N, bool)
            on = False
            for f in range(N):
                on = (lz[f] < z_off and v[f] < v_off) if on else (lz[f] < z_in and v[f] < v_off)
                c[f] = on
            if known is not None and s in known:
                c = np.where(known[s][1], known[s][0], c)
            if free is not None and s in free:
                c &= ~free[s]
            if hold is not None:
                c &= ~hold
            contacts[s] = _clean_mask(c, gap=3, minlen=3)
        if terrain and follow:
            Hw[:, :, 2] += _smooth(gfun(Hw[:, ri, :2]), 4)[:, None]
        for s in S:
            fi = self.sole[s][0]
            cp, lz = rel_low(s)
            c = contacts[s]
            wc = np.clip(_smooth(c.astype(float), max(blend // 2, 1)), 0, 1)
            wc = np.maximum(wc, c)
            if terrain:
                e = .05
                xy = cp[:, :2]
                gx = (gfun(xy + [e, 0]) - gfun(xy - [e, 0])) / (2 * e)
                gy = (gfun(xy + [0, e]) - gfun(xy - [0, e])) / (2 * e)
                nrm = np.stack([-gx, -gy, np.ones(N)], 1)
                nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
                for a_, e_ in _runs(c):
                    nrm[a_:e_] = nrm[a_:e_].mean(0)
                qt = qslerp(np.tile([1., 0., 0., 0.], (N, 1)), qarc(np.tile([0., 0., 1.], (N, 1)), nrm), wc)
                for i, n in enumerate(self.names):
                    if n == 'foot.' + s or self._below(i, fi):
                        piv = Hw[:, fi]
                        Rw[:, i] = qmul(qt, Rw[:, i])
                        Hw[:, i] = piv + qrot(qt, Hw[:, i] - piv)
                cp, lz = rel_low(s)
            lz = lz + sink
            ank = Hw[:, fi].copy()
            off = np.zeros((N, 2))
            runs = _runs(c)
            sl = self.slide(Rw, Hw, s)
            for a, e_ in runs:
                for f in range(a + 1, e_):
                    off[f] = off[f - 1] - sl[f]
            for k, (a, e_) in enumerate(runs):
                nxt = runs[k + 1][0] if k + 1 < len(runs) else None
                if nxt is None:
                    off[e_:] = off[e_ - 1]
                else:
                    up = np.nonzero(lz[e_:nxt] > .015)[0]
                    l0 = e_ + min(int(up[0]) if len(up) else 0, int(.6 * (nxt - e_)))
                    off[e_:l0] = off[e_ - 1]
                    u = smoothstep(0, 1, (np.arange(l0, nxt) - (l0 - 1)) / (nxt - (l0 - 1)))
                    off[l0:nxt] = off[e_ - 1] * (1 - u)[:, None]
            if terrain:
                gap = self.ground_gap(Rw, Hw, s, gfun, off)[0]
                lz = gap + sink
                sw = np.maximum(np.maximum(clear[s] - gap, -lz), 0.)
            else:
                sw = np.maximum(-lz, 0.)
            dz = wc * (-lz) + (1 - wc) * sw
            tgt = ank.copy()
            tgt[:, :2] += off
            tgt[:, 2] += dz
            targets[s] = (tgt, wc)
        drop = np.zeros(N)
        for s in S:
            u, l_, f_ = (self.bi[x + '.' + s] for x in ('upperleg01', 'lowerleg01', 'foot'))
            l1 = np.linalg.norm(self.H0[l_] - self.H0[u])
            l2 = np.linalg.norm(self.H0[f_] - self.H0[l_])
            reach = (l1 + l2) * .995
            A = targets[s][0]
            Hh = Hw[:, u]
            dxy = np.linalg.norm(A[:, :2] - Hh[:, :2], axis=1)
            need = (Hh[:, 2] - A[:, 2]) - np.sqrt(np.maximum(reach ** 2 - dxy ** 2, 0.))
            drop = np.maximum(drop, need)
        drop = _smooth(np.maximum(drop, 0.), 3)
        Hw[:, :, 2] -= drop[:, None]
        for s in S:
            self._leg_ik(Rw, Hw, s, targets[s][0])
        if report is not None:
            report['floor'] = floor
            report['max_drop'] = float(drop.max())
            for s in S:
                c = contacts[s]
                gap = self.ground_gap(Rw, Hw, s, gfun)[0]
                sl = np.linalg.norm(self.slide(Rw, Hw, s), axis=1)
                slide = 0.
                for a, e in _runs(c):
                    slide = max(slide, float(np.sum(sl[a + 1:e])))
                report['contact_' + s] = [list(map(int, r)) for r in _runs(c)]
                report['low_' + s] = [round(float(x), 3) for x in gap[::6]]
                report['slide_' + s] = slide
                report['sink_' + s] = float(-min(gap.min(), 0.))
        return contacts

    def _below(self, i, anc):
        p = self.parent[i]
        while p >= 0:
            if p == anc:
                return True
            p = self.parent[p]
        return False

    def _leg_ik(self, Rw, Hw, s, A):
        u1, u2, l1_, l2_, f_ = (self.bi[x + '.' + s] for x in ('upperleg01', 'upperleg02', 'lowerleg01', 'lowerleg02', 'foot'))
        H, K, A0 = Hw[:, u1], Hw[:, l1_], Hw[:, f_]
        l1 = np.linalg.norm(self.H0[l1_] - self.H0[u1])
        l2 = np.linalg.norm(self.H0[f_] - self.H0[l1_])
        d = np.clip(np.linalg.norm(A - H, axis=1), abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4)
        u = (A - H) / np.linalg.norm(A - H, axis=1, keepdims=True)
        pole = (K - H) - np.sum((K - H) * u, 1, keepdims=True) * u
        pole /= np.maximum(np.linalg.norm(pole, axis=1, keepdims=True), 1e-9)
        a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
        hh = np.sqrt(np.maximum(l1 * l1 - a * a, 0.))
        K2 = H + a[:, None] * u + hh[:, None] * pole
        A2 = H + d[:, None] * u
        q1 = qarc(K - H, K2 - H)
        q2 = qarc(qrot(q1, A0 - K), A2 - K2)
        for b in (u1, u2):
            Rw[:, b] = qmul(q1, Rw[:, b])
        for b in (l1_, l2_):
            Rw[:, b] = qmul(q2, qmul(q1, Rw[:, b]))
        self.fk_pos(Rw, Hw, Hw[:, self.bi['root']].copy())

    def bake(self, Rw, Hw, action_name, frame0=0, extra=None):
        arm = self.arm
        N, B = Rw.shape[:2]
        keys = {}
        for i, n in enumerate(self.names):
            if n not in self.keyed and not (n.startswith(('upperleg', 'lowerleg', 'foot.', 'toe')) or n == 'root'):
                continue
            p = self.parent[i]
            if p < 0:
                q = qmul(qconj(self.R0[i]), Rw[:, i])
                loc = qrot(qconj(self.R0[i]), Hw[:, i] - self.H0[i])
                keys[n] = (qcontinuous(qnorm(q)), loc)
            else:
                rel = qmul(qconj(self.R0[p]), self.R0[i])
                q = qmul(qconj(rel), qmul(qconj(Rw[:, p]), Rw[:, i]))
                keys[n] = (qcontinuous(qnorm(q)), None)
        for n, (axis, ang) in (extra or {}).items():
            i = self.bi[n]
            ax = qrot(qconj(self.R0[i]), np.asarray(axis, float))
            dq = qaxis(ax, np.asarray(ang, float))
            q0, loc = keys.get(n, (np.tile([1., 0., 0., 0.], (N, 1)), None))
            keys[n] = (qcontinuous(qnorm(qmul(q0, dq))), loc)
        act = bpy.data.actions.get(action_name) or bpy.data.actions.new(action_name)
        act.use_fake_user = True
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = act
        for pb in arm.pose.bones:
            pb.rotation_mode = 'QUATERNION'
        frames = np.arange(N, dtype=float) + frame0
        for n, (q, loc) in keys.items():
            _write_curves(act, arm, 'pose.bones["%s"].rotation_quaternion' % n, frames, q, n)
            if loc is not None:
                _write_curves(act, arm, 'pose.bones["%s"].location' % n, frames, loc, n)
        return act


class Retargeter(Rig):
    def __init__(self, arm, src, bone_map=None):
        assert arm.matrix_world == mathutils.Matrix.Identity(4), 'target armature must sit at the origin'
        super().__init__(arm)
        self.src = src
        self.map = bone_map or default_map()
        self.keyed = set(self.map)
        bones = list(arm.data.bones)
        si = src.idx
        J0 = src.J0
        C = np.tile([1., 0., 0., 0.], (len(bones), 1))
        cref = np.tile([1., 0., 0., 0.], (len(bones), 1))
        for i, n in enumerate(self.names):
            p = self.parent[i]
            inh = cref[p] if p >= 0 else np.array([1., 0., 0., 0.])
            if n not in self.map:
                cref[i] = inh
                continue
            srcb, mode, seg = self.map[n]
            if mode == 'dir':
                if seg[2] is not None:
                    tdir = self.H0[self.bi[seg[2]]] - self.H0[i]
                else:
                    p = self.parent[i]
                    tdir = self.H0[i] - self.H0[p]
                sdir = J0[si[seg[1]]] - J0[si[seg[0]]]
                C[i] = qmul(qarc(qrot(inh, tdir), sdir), inh)
            elif mode == 'frame':
                w, mid, ind, pin = seg
                s = n.split('.')[-1]
                tp = self.H0[self.bi['finger3-1.' + s]] - self.H0[i]
                ts = self.H0[self.bi['finger2-1.' + s]] - self.H0[self.bi['finger5-1.' + s]]
                sp = J0[si[mid]] - J0[si[w]]
                ss = J0[si[ind]] - J0[si[pin]]
                C[i] = frame_align(tp, ts, sp, ss)
            else:
                C[i] = inh
            cref[i] = C[i]
        self.C = C
        self.R1 = qmul(C, self.R0)
        def leg(a, b, c):
            return np.linalg.norm(a - b) + np.linalg.norm(b - c)
        sl = leg(J0[si['L_Hip']], J0[si['L_Knee']], J0[si['L_Ankle']])
        tl = leg(self.H0[self.bi['upperleg01.L']], self.H0[self.bi['lowerleg01.L']], self.H0[self.bi['foot.L']])
        self.k = tl / sl
        self.hip_t0 = .5 * (self.H0[self.bi['upperleg01.L']] + self.H0[self.bi['upperleg01.R']])

    def solve(self, Dsrc, Xsrc):
        si = self.src.idx
        N, B = len(Dsrc), len(self.names)
        Rw = np.empty((N, B, 4))
        Hw = np.empty((N, B, 3))
        for i, n in enumerate(self.names):
            p = self.parent[i]
            if n in self.map:
                srcb, mode, seg = self.map[n]
                if isinstance(srcb, tuple):
                    D = qslerp(Dsrc[:, si[srcb[0]]], Dsrc[:, si[srcb[1]]], srcb[2])
                else:
                    D = Dsrc[:, si[srcb]]
                if mode == 'twist':
                    s = n.split('.')[-1]
                    w = Dsrc[:, si[seg[0]]]
                    loc = qmul(qconj(D), w)
                    ax = self.src.J0[si[s + '_Wrist']] - self.src.J0[si[s + '_Elbow']]
                    ax /= np.linalg.norm(ax)
                    D = qmul(D, qslerp(np.array([1., 0., 0., 0.]), qtwist(loc, ax), seg[1]))
                Rw[:, i] = qmul(D, self.R1[i])
            else:
                Rw[:, i] = qmul(Rw[:, p], qmul(qconj(self.R0[p]), self.R0[i]))
        hipS = .5 * (Xsrc[:, si['L_Hip']] + Xsrc[:, si['R_Hip']])
        hipT = hipS * self.k
        ri = self.bi['root']
        rootH = hipT - qrot(qmul(Rw[:, ri], qconj(self.R0[ri])), self.hip_t0 - self.H0[ri])
        self.fk_pos(Rw, Hw, rootH)
        return Rw, Hw

def frame_align(tp, ts, sp, ss):
    def basis(p, s):
        x = p / np.linalg.norm(p)
        z = np.cross(x, s)
        z /= np.linalg.norm(z)
        y = np.cross(z, x)
        return np.stack([x, y, z], 1)
    M = basis(sp, ss) @ basis(tp, ts).T
    return q_from_mat(M)


def _action_fcurves(act):
    try:
        return list(act.fcurves)
    except AttributeError:
        return [fc for l in act.layers for st in l.strips for cb in st.channelbags for fc in cb.fcurves]


def _write_curves(act, obj, path, frames, vals, group):
    vals = np.asarray(vals)
    for k in range(vals.shape[1]):
        try:
            fc = act.fcurve_ensure_for_datablock(obj, path, index=k, group_name=group)
        except (AttributeError, TypeError):
            fc = act.fcurves.find(path, index=k) or act.fcurves.new(path, index=k, action_group=group)
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(frames))
        co = np.empty(2 * len(frames))
        co[0::2] = frames
        co[1::2] = vals[:, k]
        fc.keyframe_points.foreach_set('co', co)
        fc.keyframe_points.foreach_set('interpolation', [1] * len(frames))
        fc.update()


def _runs(mask):
    out, a = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and a is None: a = i
        if not m and a is not None:
            out.append((a, i)); a = None
    return out


def _clean_mask(c, gap, minlen):
    c = c.copy()
    r = _runs(~c)
    for a, e in r:
        if e - a < gap and a > 0 and e < len(c): c[a:e] = True
    for a, e in _runs(c):
        if e - a < minlen: c[a:e] = False
    return c


def _smooth(x, r):
    if r <= 0: return x
    k = np.exp(-.5 * (np.arange(-2 * r, 2 * r + 1) / r) ** 2)
    k /= k.sum()
    xp = np.pad(x, 2 * r, mode='edge')
    return np.convolve(xp, k, mode='valid')


def use_quaternions(arm, action):
    for fc in _action_fcurves(action):
        if fc.data_path.endswith('].rotation_quaternion') and fc.data_path.startswith('pose.bones["'):
            pb = arm.pose.bones.get(fc.data_path.split('"')[1])
            if pb is not None and pb.rotation_mode != 'QUATERNION':
                pb.rotation_mode = 'QUATERNION'


def character_rig(char_dir):
    a = os.path.join(char_dir, 'assets')
    cands = sorted((f for f in os.listdir(a) if f.startswith('noise-man') and f.endswith('.blend')),
                   key=lambda f: (len(f), f)) if os.path.isdir(a) else []
    return os.path.join(a, cands[-1]) if cands else '/tmp/ml/stand.blend'


def export_clips(arm, path, actions, fps=24):
    scn = bpy.context.scene
    scn.render.fps, scn.render.fps_base = fps, 1.
    for o in bpy.context.view_layer.objects:
        o.select_set(o == arm)
    bpy.context.view_layer.objects.active = arm
    ad = arm.animation_data
    ad.action = None
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
    for a in actions:
        tr = ad.nla_tracks.new()
        tr.name = a.name
        tr.strips.new(a.name, int(a.frame_range[0]), a)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_animations=True,
                              export_animation_mode='NLA_TRACKS', export_force_sampling=True, export_frame_step=1,
                              export_anim_slide_to_zero=True, export_reset_pose_bones=True,
                              export_optimize_animation_size=False, export_def_bones=False,
                              export_skins=False, export_morph=False, export_materials='NONE')
    for t in list(ad.nla_tracks):
        ad.nla_tracks.remove(t)
