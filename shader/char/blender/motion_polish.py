import json, math, os, sys
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retarget as rt
import motion_track as mt

CHAR = os.path.normpath(os.path.join(HERE, '..'))
SPECS = os.path.join(CHAR, 'motion', 'specs')
BASE = os.path.join(CHAR, 'motion', 'base')
LIB = mt.LIB
D = np.radians
I4 = np.array([1., 0., 0., 0.])
FACE_PROPS = ('blink', 'blinkL', 'blinkR', 'squint', 'smile', 'jaw', 'breath')

POSES = {
    'hang': {'curl': [[16, 24, 10], [22, 32, 14], [27, 38, 17], [32, 44, 20]], 'spread': [3, 2, 7],
             'thumb': ('side', [6, 12]), 'wrist': [8, 6]},
    'open': {'curl': [[7, 10, 4], [9, 13, 6], [12, 16, 8], [15, 20, 10]], 'spread': [7, 2, 12],
             'thumb': ('open', [3, 6]), 'wrist': [-6, 3]},
    'sky': {'curl': [[4, 7, 3], [6, 9, 4], [9, 12, 6], [12, 16, 8]], 'spread': [10, 4, 15],
            'thumb': ('wide', [0, 4]), 'wrist': [-12, 0]},
    'rest': {'curl': [[10, 14, 4], [12, 16, 5], [14, 18, 6], [16, 20, 8]], 'spread': [4, 2, 8],
             'thumb': ('rest', [4, 6]), 'wrist': [-20, 4]},
    'touch': {'curl': [[6, 10, 6], [38, 52, 30], [50, 62, 36], [58, 70, 42]], 'spread': [2, 1, 4],
              'thumb': ('tuck', [10, 18]), 'wrist': [5, 0]},
    'cup': {'curl': [[28, 38, 20], [32, 42, 22], [35, 46, 24], [38, 50, 26]], 'spread': [2, 1, 5],
            'thumb': ('wrap', [10, 16]), 'wrist': [5, 4]},
    'curl': {'curl': [[40, 55, 30], [44, 58, 32], [47, 60, 34], [50, 62, 36]], 'spread': [1, 1, 3],
             'thumb': ('wrap', [14, 22]), 'wrist': [8, 4]},
    'grip': {'curl': [[58, 72, 45], [60, 74, 48], [62, 76, 50], [64, 78, 52]], 'spread': [0, 0, 2],
             'thumb': ('wrap', [22, 30]), 'wrist': [0, 4]},
    'fist': {'curl': [[82, 96, 70], [84, 98, 72], [86, 100, 74], [88, 100, 76]], 'spread': [0, 0, 1],
             'thumb': ('wrap', [30, 40]), 'wrist': [0, 6]},
}
POSES.update(
    mitten={'curl': [[10, 14, 6]] * 4, 'spread': [1, 0, 2], 'thumb': ('side', [4, 8]), 'wrist': [6, 4]},
    mtouch={'curl': [[3, 5, 3]] * 4, 'spread': [1, 0, 1], 'thumb': ('side', [2, 4]), 'wrist': [2, 0]},
    mopen={'curl': [[5, 8, 4]] * 4, 'spread': [2, 0, 3], 'thumb': ('open', [2, 4]), 'wrist': [-4, 2]},
    mrest={'curl': [[6, 8, 3]] * 4, 'spread': [1, 0, 2], 'thumb': ('rest', [2, 4]), 'wrist': [-12, 2]})
POSES.update(relax=POSES['hang'], press=POSES['rest'], point=POSES['touch'], spread=POSES['open'])
REST_POSES = ('rest', 'press', 'mrest')


def locals_(R, Rw):
    Lq = Rw.copy()
    for i, p in enumerate(R.parent):
        if p >= 0:
            Lq[:, i] = rt.qmul(rt.qconj(Rw[:, p]), Rw[:, i])
    return Lq


def compose(R, Lq, Hw):
    Rw = Lq.copy()
    for i, p in enumerate(R.parent):
        if p >= 0:
            Rw[:, i] = rt.qmul(Rw[:, p], Lq[:, i])
    Rw = rt.qnorm(Rw)
    R.fk_pos(Rw, Hw, Hw[:, R.bi['root']].copy())
    return Rw


def rot_local(R, Lq, name, axis_rest, ang, local=None):
    i = R.bi[name]
    ax = np.asarray(local, float) if local is not None else rt.qrot(rt.qconj(R.R0[i]), np.asarray(axis_rest, float))
    Lq[:, i] = rt.qmul(Lq[:, i], rt.qaxis(ax, np.asarray(ang, float)))


def rot_world(R, Lq, Rw, name, qw):
    i = R.bi[name]
    p = R.parent[i]
    Lq[:, i] = rt.qmul(rt.qconj(Rw[:, p]), rt.qmul(qw, Rw[:, i]))


def delta(R, Rw, name):
    i = R.bi[name]
    return rt.qmul(Rw[:, i], rt.qconj(R.R0[i])[None])


def tail(R, Rw, Hw, name):
    i = R.bi[name]
    return Hw[:, i] + rt.qrot(Rw[:, i], np.array([0., np.linalg.norm(R.T0[i] - R.H0[i]), 0.]))


def weight(keys, F):
    a, b, c, d = keys
    return mt.smoother(a, b, F) * (1. - mt.smoother(c, d, F))


def kcurve(keys, F):
    return mt.curve([tuple(k) for k in keys])(F) if keys else np.zeros(len(F))


def breathing(R, Lq, Hw, F, keys, h=1., gasps=(), phase0=0.):
    k = np.array(keys, float)
    rate = np.interp(F, k[:, 0], k[:, 1]) / 60. / mt.FPS
    depth = np.interp(F, k[:, 0], k[:, 2]) * h
    ph = 2 * np.pi * (phase0 + np.cumsum(rate))
    u = (ph / (2 * np.pi)) % 1.
    s = np.where(u < .4, mt.smoother(0, .4, u), 1. - mt.smoother(.4, .92, u))
    a = depth * s
    for gp in gasps:
        f, amt = gp[0], gp[1]
        hold, rel = (gp[2], gp[3]) if len(gp) > 3 else (6, 20)
        g = mt.smoother(f, f + 4, F) * (1. - mt.smoother(f + 4 + hold, f + 4 + hold + rel, F))
        a = a * (1. - g) + amt * h * g
    arms = {s_: compose(R, Lq, Hw.copy())[:, R.bi['upperarm01.' + s_]] for s_ in 'LR'}
    rot_local(R, Lq, 'spine02', [1, 0, 0], -D(1.0) * a)
    rot_local(R, Lq, 'spine01', [1, 0, 0], -D(1.8) * a)
    rot_local(R, Lq, 'neck01', [1, 0, 0], D(2.8) * a)
    for s_, sg in (('L', 1.), ('R', -1.)):
        rot_local(R, Lq, 'clavicle.' + s_, [0, 1, 0], -sg * D(3.6) * a)
    Rw = compose(R, Lq, Hw.copy())
    for s_ in 'LR':
        i = R.bi['upperarm01.' + s_]
        Lq[:, i] = rt.qmul(rt.qconj(Rw[:, R.parent[i]]), arms[s_])
    return np.clip(a, 0, 1)


class Hand:
    def __init__(self, R, s):
        self.s = s
        self.wi = R.bi['wrist.' + s]
        H0 = R.H0
        kn = np.array([H0[R.bi['finger%d-1.%s' % (k, s)]] for k in (2, 3, 4, 5)])
        wr = H0[self.wi]
        along = kn.mean(0) - wr
        along /= np.linalg.norm(along)
        flex = []
        for k in (2, 3, 4, 5):
            a, c = (R.bi['finger%d-%d.%s' % (k, j, s)] for j in (1, 3))
            v1 = R.T0[a] - R.H0[a]; v3 = R.T0[c] - R.H0[c]
            flex.append(v3 / np.linalg.norm(v3) - v1 / np.linalg.norm(v1))
        n = np.cross(kn[0] - wr, kn[3] - wr)
        n = n if np.dot(n, np.mean(flex, 0)) > 0 else -n
        self.n0 = n / np.linalg.norm(n)
        self.knuckles0 = kn
        self.wrist0 = wr
        n0 = self.n0
        def inplane(v):
            v = v - np.dot(v, n0) * n0
            return v / np.linalg.norm(v)
        dm = inplane(R.T0[R.bi['finger3-1.' + s]] - R.H0[R.bi['finger3-1.' + s]])
        side = inplane(kn[0] - kn[1])
        side = inplane(side - np.dot(side, dm) * dm)
        self.fan0, self.fan_sign = {}, {}
        for k in (2, 4, 5):
            i = R.bi['finger%d-1.%s' % (k, s)]
            d = inplane(R.T0[i] - R.H0[i])
            away = side if k == 2 else -side
            self.fan0[k] = float(np.degrees(np.arctan2(np.dot(d, away), np.dot(d, dm))))
            self.fan_sign[k] = 1. if np.dot(np.cross(n0, d), away) > 0 else -1.

    def normal(self, R, Rw):
        return rt.qrot(delta(R, Rw, 'wrist.' + self.s), self.n0)

    def point(self, R, Rw, Hw, kind):
        s = self.s
        n = self.normal(R, Rw)
        if kind == 'tips':
            p = np.mean([tail(R, Rw, Hw, 'finger%d-3.%s' % (k, s)) for k in (2, 3, 4)], 0)
            return p + .006 * n
        if kind == 'index':
            return tail(R, Rw, Hw, 'finger2-3.' + s) + .005 * n
        kn = np.mean([Hw[:, R.bi['finger%d-1.%s' % (k, s)]] for k in (2, 3, 4, 5)], 0)
        wr = Hw[:, self.wi]
        if kind == 'knuckles':
            return kn - .012 * n
        t = {'palm': .55, 'heel': .2}[kind]
        return wr + t * (kn - wr) + .014 * n


def hand_frame(R, Rw, Hw, s):
    wr = Hw[:, R.bi['wrist.' + s]]
    k2, k3, k5 = (Hw[:, R.bi['finger%d-1.%s' % (k, s)]] for k in (2, 3, 5))
    n = Hand._cache[s].normal(R, Rw)
    along = k3 - wr
    along -= np.sum(along * n, 1, keepdims=True) * n
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    side = np.cross(n, along)
    side *= np.sign(np.sum(side * (k2 - k5), 1, keepdims=True))
    return wr, along, side, n


def _axis_q(ax, ang):
    ax = ax / np.maximum(np.linalg.norm(ax, axis=1, keepdims=True), 1e-9)
    return np.concatenate([np.cos(ang / 2)[:, None], np.sin(ang / 2)[:, None] * ax], 1)


def finger_pose(R, Lq, s, pose, w, F=None, life=0., seed=0, absolute=True, Hw=None, breath=None):
    P = POSES[pose] if isinstance(pose, str) else pose
    N = len(w)
    w = np.asarray(w, float)
    wc = np.clip(w, 0., 1.)
    rng = np.random.default_rng(seed)
    hand = Hand._cache.setdefault(s, Hand(R, s))
    if absolute:
        for k in range(1, 6):
            for j in (1, 2, 3):
                i = R.bi['finger%d-%d.%s' % (k, j, s)]
                rest = rt.qmul(rt.qconj(R.R0[R.parent[i]]), R.R0[i])
                Lq[:, i] = rt.qslerp(Lq[:, i], np.tile(rest, (N, 1)), wc)
    Fx = F if F is not None else np.arange(N, dtype=float)
    def drift(amp):
        if not life:
            return np.zeros(N)
        a1, a2 = amp * life, amp * life * .4
        return (a1 * np.sin(2 * np.pi * Fx / (60 + 50 * rng.random()) + 6.28 * rng.random()) +
                a2 * np.sin(2 * np.pi * Fx / (23 + 14 * rng.random()) + 6.28 * rng.random()))
    br = (np.asarray(breath, float) - .4) if breath is not None else np.zeros(N)
    if absolute and 'spread' in P:
        for k, tgt in zip((2, 4, 5), P['spread']):
            ang = (tgt - hand.fan0[k]) + drift(.6) + 1.5 * br * (k != 4)
            rot_local(R, Lq, 'finger%d-1.%s' % (k, s), hand.n0, D(ang) * hand.fan_sign[k] * w)
    for k in range(2, 6):
        c = P['curl'][k - 2]
        for j in (1, 2, 3):
            ang = c[j - 1] + drift((2.5, 1.8, 1.)[j - 1]) - (2.5 if j == 1 else 1.5) * br
            rot_local(R, Lq, 'finger%d-%d.%s' % (k, j, s), _bone_x(R, 'finger%d-%d.%s' % (k, j, s)), D(ang) * w)
    th = P.get('thumb')
    if th is not None:
        for j, ang in zip((2, 3), th[1]):
            rot_local(R, Lq, 'finger1-%d.%s' % (j, s), _bone_x(R, 'finger1-%d.%s' % (j, s)),
                      D(ang + drift(1.2)) * w)
    if Hw is None:
        return
    Rw = compose(R, Lq, Hw)
    if 'wrist' in P:
        fl, ul = P['wrist']
        wr, along, side, n = hand_frame(R, Rw, Hw, s)
        q = rt.qmul(_axis_q(np.cross(along, -side), D(ul + drift(1.)) * w),
                    _axis_q(np.cross(along, n), D(fl + drift(1.5) - 2.5 * br) * w))
        rot_world(R, Lq, Rw, 'wrist.' + s, q)
        Rw = compose(R, Lq, Hw)
    if th is not None:
        wr, along, side, n = hand_frame(R, Rw, Hw, s)
        i2m = Hw[:, R.bi['finger2-2.' + s]]
        k2 = Hw[:, R.bi['finger2-1.' + s]]
        m2 = Hw[:, R.bi['finger3-2.' + s]]
        tgt = {'side': i2m + .013 * side + .008 * n,
               'open': k2 + .045 * side + .012 * along + .02 * n,
               'wide': k2 + .06 * side + .03 * along + .012 * n,
               'rest': k2 + .022 * side + .03 * along + .006 * n,
               'tuck': m2 + .016 * n + .006 * side,
               'wrap': m2 + .028 * n + .01 * side}[th[0]]
        base = Hw[:, R.bi['finger1-1.' + s]]
        tip = tail(R, Rw, Hw, 'finger1-3.' + s)
        q = rt.qslerp(np.tile(I4, (N, 1)), rt.qarc(tip - base, tgt - base), wc)
        rot_world(R, Lq, Rw, 'finger1-1.' + s, q)


def _bone_x(R, name):
    return rt.qrot(R.R0[R.bi[name]], np.array([1., 0., 0.]))


Hand._cache = {}


def arm_ik(R, Rw, Hw, s, A, elbow=None):
    u1, u2, l1_, l2_, w_ = (R.bi[x + '.' + s] for x in ('upperarm01', 'upperarm02', 'lowerarm01', 'lowerarm02', 'wrist'))
    H, K, A0 = Hw[:, u1], Hw[:, l1_], Hw[:, w_]
    l1 = np.linalg.norm(R.H0[l1_] - R.H0[u1])
    l2 = np.linalg.norm(R.H0[w_] - R.H0[l1_])
    dist = np.linalg.norm(A - H, axis=1)
    d = np.clip(dist, abs(l1 - l2) + 1e-4, (l1 + l2) * .9995)
    u = (A - H) / np.maximum(dist[:, None], 1e-9)
    E = K if elbow is None else elbow
    pole = (E - H) - np.sum((E - H) * u, 1, keepdims=True) * u
    pole /= np.maximum(np.linalg.norm(pole, axis=1, keepdims=True), 1e-9)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    hh = np.sqrt(np.maximum(l1 * l1 - a * a, 0.))
    K2 = H + a[:, None] * u + hh[:, None] * pole
    A2 = H + d[:, None] * u
    q1 = rt.qarc(K - H, K2 - H)
    q2 = rt.qarc(rt.qrot(q1, A0 - K), A2 - K2)
    for b in (u1, u2):
        Rw[:, b] = rt.qmul(q1, Rw[:, b])
    for b in (l1_, l2_):
        Rw[:, b] = rt.qmul(q2, rt.qmul(q1, Rw[:, b]))
    return np.maximum(dist - d, 0.)


def _target(c, F, ground=None, R=None, Rw=None, Hw=None):
    if 'bone' in c and R is not None:
        b = c['bone']
        return Hw[:, R.bi[b[0]]] + rt.qrot(delta(R, Rw, b[0]), np.asarray(b[1:4], float))
    if 'track' in c:
        tk = np.array(c['track'], float)
        T = np.stack([np.interp(F, tk[:, 0], tk[:, k]) for k in (1, 2, 3)], 1)
    else:
        T = np.tile(np.asarray(c['at'], float), (len(F), 1))
    if c.get('on_ground') and ground is not None:
        T[:, 2] = ground(T[:, :2]) + float(c.get('z', 0.))
    return T


def resolve_contacts(R, Lq, Hw, F, contacts, ground=None):
    if not any(c.get('at_frame') is not None or c.get('self') for c in contacts):
        return
    Rw = compose(R, Lq, Hw)
    for c in contacts:
        if c.get('at_frame') is None and not c.get('self'):
            continue
        hand = Hand._cache.setdefault(c['side'], Hand(R, c['side']))
        p = hand.point(R, Rw, Hw, c.get('point', 'palm'))
        gz = ground(p[:, :2]) if ground is not None else np.zeros(len(F))
        if c.get('at_frame') is not None:
            i = int(np.clip(c['at_frame'] - F[0], 0, len(F) - 1))
            T = np.tile(p[i], (len(F), 1))
            if c.get('on_ground') and ground is not None:
                T[:, 2] = ground(T[:, :2]) + float(c.get('z', 0.))
        else:
            xy = np.stack([rt._smooth(p[:, 0], 2), rt._smooth(p[:, 1], 2)], 1)
            v = np.r_[0., np.linalg.norm(np.diff(xy, axis=0), axis=1)]
            still = rt._clean_mask(v < float(c.get('still', .004)), gap=3, minlen=6)
            runs = rt._runs(still)
            out = xy.copy()
            if runs:
                hold = [np.median(xy[a:e], 0) for a, e in runs]
                for k, (a, e) in enumerate(runs):
                    out[a:e] = hold[k]
                    if k + 1 < len(runs):
                        a2 = runs[k + 1][0]
                        u = mt.smoother(e - 1, a2, np.arange(e, a2))
                        out[e:a2] = hold[k] * (1 - u)[:, None] + hold[k + 1] * u[:, None]
                out[:runs[0][0]] = hold[0]
                out[runs[-1][1]:] = hold[-1]
            hz = p[:, 2] - gz
            up = rt._smooth(np.maximum(hz - float(c.get('lift', .09)), 0.), 3)
            g2 = ground(out) if ground is not None else np.zeros(len(F))
            T = np.concatenate([out, (g2 + float(c.get('z', 0.)) + up)[:, None]], 1)
            c['still_runs'] = [[int(F[a]), int(F[e - 1])] for a, e in runs]
        c['track'] = [[float(F[i]), *(round(float(x), 4) for x in T[i])] for i in range(len(F))]
        for k in ('at_frame', 'self', 'on_ground', 'at'):
            c.pop(k, None)


def lean(R, Lq, Hw, F, contacts, report=None, ground=None):
    Rw = compose(R, Lq, Hw)
    need, u = np.zeros(len(F)), np.zeros((len(F), 3))
    for c in contacts:
        if c.get('lean') is False:
            continue
        s = c['side']
        wi, ui, li = (R.bi[x + '.' + s] for x in ('wrist', 'upperarm01', 'lowerarm01'))
        reach = np.linalg.norm(R.H0[li] - R.H0[ui]) + np.linalg.norm(R.H0[wi] - R.H0[li])
        cp = Hand._cache[s].point(R, Rw, Hw, c.get('point', 'palm'))
        d = _target(c, F, ground, R, Rw, Hw) - (cp - Hw[:, wi]) - Hw[:, ui]
        dist = np.linalg.norm(d, axis=1)
        e = (dist - reach * .985 - .015) * weight(c['keys'], F)
        better = e > need
        need = np.where(better, e, need)
        u = np.where(better[:, None], d / dist[:, None], u)
    lv = need[:, None] * u
    lv = np.stack([rt._smooth(lv[:, k], 4) for k in range(3)], 1)
    ln = np.linalg.norm(lv, axis=1)
    u = np.where((ln > 1e-6)[:, None], lv / np.maximum(ln, 1e-6)[:, None], u)
    need = np.maximum(rt._smooth(np.maximum.reduce([np.roll(need, k) for k in range(-3, 4)]), 3), 0.)
    deg = 0.
    if need.max() > 1e-3:
        P = Hw[:, R.bi['spine04']]
        v0 = .5 * (Hw[:, R.bi['upperarm01.L']] + Hw[:, R.bi['upperarm01.R']]) - P
        r0 = np.linalg.norm(v0, axis=1, keepdims=True)
        up = u - np.sum(u * v0 / r0, 1, keepdims=True) * v0 / r0
        sp = np.linalg.norm(up, axis=1, keepdims=True)
        ax = np.cross(v0, up)
        ax /= np.maximum(np.linalg.norm(ax, axis=1, keepdims=True), 1e-9)
        cap = max([c.get('lean_max', 12.) for c in contacts] + [0.])
        ang = np.clip(need / (r0[:, 0] * np.maximum(sp[:, 0], .35)), 0., D(cap))
        deg = float(np.degrees(ang.max()))
        half = np.concatenate([np.cos(ang / 4)[:, None], np.sin(ang / 4)[:, None] * ax], 1)
        for b in ('spine04', 'spine02'):
            rot_world(R, Lq, Rw, b, half)
            Rw = compose(R, Lq, Hw)
        back = np.concatenate([np.cos(-ang * .35)[:, None], np.sin(-ang * .35)[:, None] * ax], 1)
        rot_world(R, Lq, Rw, 'neck02', back)
        Rw = compose(R, Lq, Hw)
    if report is not None:
        report.setdefault('lean', []).append([round(float(need.max()), 3), round(deg, 1)])
    return need


def hands_ik(R, Lq, Hw, F, contacts, report=None, ground=None):
    for c in contacts:
        if c.get('fingers'):
            finger_pose(R, Lq, c['side'], c['fingers'], weight(c['keys'], F), Hw=Hw)
    for _ in range(max([c.get('lean_iter', 2) for c in contacts])):
        if lean(R, Lq, Hw, F, contacts, report, ground).max() < .004:
            break
    Rw = compose(R, Lq, Hw)
    for ci, c in enumerate(contacts):
        s = c['side']
        hand = Hand._cache.setdefault(s, Hand(R, s))
        w = weight(c['keys'], F)
        sel = np.nonzero(w > 1e-4)[0]
        if not len(sel):
            continue
        T = _target(c, F, ground, R, Rw, Hw)
        kind = c.get('point', 'palm')
        nrm = np.asarray(c.get('normal', [0, 0, 1]), float)
        nrm = np.tile(nrm / np.linalg.norm(nrm), (len(F), 1))
        if 'bone' in c:
            nrm = rt.qrot(delta(R, Rw, c['bone'][0]), nrm)
        orient = float(c.get('orient', 1. if kind in ('palm', 'heel', 'knuckles') else .5))
        Rk, Hk, Lk = Rw[sel].copy(), Hw[sel].copy(), Lq[sel].copy()
        wi = R.bi['wrist.' + s]
        for it in range(3):
            n_cur = hand.normal(R, Rk)
            qo = rt.qslerp(np.tile(I4, (len(sel), 1)), rt.qarc(n_cur, -nrm[sel]), orient)
            if c.get('fwd') is not None:
                ns = nrm[sel]
                inpl = lambda v: v - np.sum(v * ns, 1, keepdims=True) * ns
                fa = inpl(rt.qrot(qo, Hk[:, R.bi['finger3-1.' + s]] - Hk[:, wi]))
                qo = rt.qmul(rt.qarc(fa, inpl(np.tile(np.asarray(c['fwd'], float), (len(sel), 1)))), qo)
            cp = hand.point(R, Rk, Hk, kind)
            c_off = rt.qrot(qo, cp - Hk[:, wi])
            Qd = rt.qmul(qo, Rk[:, wi])
            A = T[sel] - c_off
            if it < 2:
                sh = Hk[:, R.bi['upperarm01.' + s]]
                l1 = np.linalg.norm(R.H0[R.bi['lowerarm01.' + s]] - R.H0[R.bi['upperarm01.' + s]])
                l2 = np.linalg.norm(R.H0[wi] - R.H0[R.bi['lowerarm01.' + s]])
                over = np.linalg.norm(A - sh, axis=1) - (l1 + l2) * .985
                if np.any(over > 0) and it == 0:
                    ci_ = R.bi['clavicle.' + s]
                    ch = Hk[:, ci_]
                    v0 = sh - ch
                    v1 = v0 + np.clip(over, 0, .06)[:, None] * (A - sh) / np.linalg.norm(A - sh, axis=1, keepdims=True)
                    q = rt.qarc(v0, v1)
                    Lk[:, ci_] = rt.qmul(rt.qconj(Rk[:, R.parent[ci_]]), rt.qmul(q, Rk[:, ci_]))
                    Rk = compose(R, Lk, Hk)
                    continue
            arm_ik(R, Rk, Hk, s, A, None if c.get('elbow') is None else
                   np.tile(np.asarray(c['elbow'], float), (len(sel), 1)))
            Lk2 = locals_(R, Rk)
            Lk2[:, wi] = rt.qmul(rt.qconj(Rk[:, R.parent[wi]]), Qd)
            Lk = Lk2
            Rk = compose(R, Lk, Hk)
            break
        chain = [R.bi[x + '.' + s] for x in ('clavicle', 'shoulder01', 'upperarm01', 'upperarm02', 'lowerarm01',
                                             'lowerarm02', 'wrist')]
        for b in chain:
            Lq[sel, b] = rt.qslerp(Lq[sel, b], Lk[:, b], w[sel])
        Rw = compose(R, Lq, Hw)
        if c.get('conform', kind in ('palm', 'heel', 'knuckles')):
            Rw = conform_fingers(R, Lq, Hw, s, T, nrm, w ** 4, rest_on=c.get('fingers') in REST_POSES)
        if report is not None:
            cp = hand.point(R, Rw, Hw, kind)
            err = np.linalg.norm(cp - T, axis=1)
            hold = (F >= c['keys'][1]) & (F <= c['keys'][2])
            report.setdefault('hands', []).append({
                'side': s, 'point': kind, 'frames': c['keys'], 'target': [round(float(x), 4) for x in T[hold][0]],
                'err_hold_mm_max': round(float(err[hold].max() * 1000), 1) if hold.any() else None,
                'err_hold_mm_mean': round(float(err[hold].mean() * 1000), 1) if hold.any() else None,
                'tips_mm_min': round(float(min(np.sum((tail(R, Rw, Hw, 'finger%d-3.%s' % (k, s))[hold] - T[hold]) * nrm[hold],
                                                      1).min() for k in range(1, 6)) * 1000), 1) if hold.any() else None})
    return Rw


def conform_fingers(R, Lq, Hw, s, T, nrm, w, clear=.004, rest_on=True):
    for k in range(1, 6):
        js = ['finger%d-%d.%s' % (k, j, s) for j in (1, 2, 3)]
        for it in range(4):
            Rw = compose(R, Lq, Hw)
            tip = tail(R, Rw, Hw, js[2])
            h = np.sum((tip - T) * nrm, 1)
            err = clear - h
            if not rest_on or k == 1:
                err = np.maximum(err, 0.)
            err = np.clip(err, -.05, .08) * w
            if np.abs(err).max() < .0008:
                break
            base = Hw[:, R.bi[js[0]]]
            v = tip - base
            r = np.linalg.norm(v, axis=1)
            ax = np.cross(v, nrm)
            ax /= np.maximum(np.linalg.norm(ax, axis=1, keepdims=True), 1e-9)
            ang = np.arcsin(np.clip(err / np.maximum(r, 1e-3), -.9, .9))
            q = np.concatenate([np.cos(ang / 2)[:, None], np.sin(ang / 2)[:, None] * ax], 1)
            rot_world(R, Lq, Rw, js[0], q)
    return compose(R, Lq, Hw)


def _fixations(look, F, R, Rw, Hw, rng, micro=1.):
    N = len(F)
    eL, eR = Hw[:, R.bi['eye.L']], Hw[:, R.bi['eye.R']]
    mid = .5 * (eL + eR)
    look = sorted(look, key=lambda e: e[0])
    tgt = np.full((N, 3), np.nan)
    kind = []
    for k, e in enumerate(look):
        f0 = e[0]
        f1 = look[k + 1][0] if k + 1 < len(look) else F[-1] + 1
        sel = (F >= f0) & (F < f1)
        if e[1] is None:
            v = np.full((sel.sum(), 3), np.nan)
        elif e[1] == 'dir':
            v = np.tile(np.asarray(e[2:5], float), (sel.sum(), 1)) * 50. + mid[sel]
        elif e[1] == 'head':
            hd = delta(R, Rw, 'head')[sel]
            yw, pt = np.radians(-e[2]), np.radians(e[3])
            fw, up, lf = (rt.qrot(hd, np.array(v)) for v in ([0., -1., 0.], [0., 0., 1.], [1., 0., 0.]))
            v = mid[sel] + 50. * (np.cos(pt) * (np.cos(yw) * fw + np.sin(yw) * lf) + np.sin(pt) * up)
        elif e[1] == 'bone':
            off = np.asarray(e[3:6] if len(e) >= 6 else [0, 0, 0], float)
            v = Hw[sel, R.bi[e[2]]] + off
        else:
            v = np.tile(np.asarray(e[1:4], float), (sel.sum(), 1))
        tgt[sel] = v
    return tgt, mid


def gaze(R, Lq, Hw, F, look, rng, micro=1., report=None):
    Rw = compose(R, Lq, Hw)
    N = len(F)
    tgt, mid = _fixations(look, F, R, Rw, Hw, rng)
    hd = delta(R, Rw, 'head')
    fwd_h = rt.qrot(hd, np.array([0., -1., 0.]))
    up_h = rt.qrot(hd, np.array([0., 0., 1.]))
    left_h = rt.qrot(hd, np.array([1., 0., 0.]))
    def hp(v):
        v = v / np.linalg.norm(v, axis=1, keepdims=True)
        yaw = np.arctan2(np.sum(v * left_h, 1), np.sum(v * fwd_h, 1))
        pit = np.arcsin(np.clip(np.sum(v * up_h, 1), -1, 1))
        return yaw, pit
    has = ~np.isnan(tgt[:, 0])
    dirv = np.where(has[:, None], tgt - mid, fwd_h)
    yaw, pit = hp(dirv)
    yaw = np.where(has, yaw, 0.)
    pit = np.where(has, pit, hp(rt.qrot(Rw[:, R.bi['eye.L']], np.array([0., 1., 0.])))[1])
    keys = sorted({int(e[0]) for e in look})
    sacc = []
    Y, P = yaw.copy(), pit.copy()
    for f in keys:
        i = int(f - F[0])
        if i <= 0 or i >= N:
            continue
        amp = math.degrees(math.hypot(yaw[i] - yaw[i - 1], pit[i] - pit[i - 1]))
        dur = int(round(2 + min(amp, 40) / 12))
        j = min(i + dur, N - 1)
        u = mt.smoother(0, j - i, np.arange(j - i + 1))
        Y[i:j + 1] = yaw[i - 1] + (yaw[j] - yaw[i - 1]) * u + (yaw[i:j + 1] - (yaw[i - 1] + (yaw[j] - yaw[i - 1]) * np.linspace(0, 1, j - i + 1))) * u
        P[i:j + 1] = pit[i - 1] + (pit[j] - pit[i - 1]) * u + (pit[i:j + 1] - (pit[i - 1] + (pit[j] - pit[i - 1]) * np.linspace(0, 1, j - i + 1))) * u
        sacc.append((int(f), amp))
    if micro:
        f = 6
        oy = op = 0.
        while f < N - 3:
            a = D(rng.uniform(.3, .9)) * micro
            off = math.hypot(oy, op)
            th = rng.uniform(0, 2 * np.pi)
            if off > D(.6) * micro:
                back = math.atan2(-op, -oy)
                th = back + rng.normal(0, .6)
            dy, dp_ = a * np.cos(th) * .8, a * np.sin(th) * .6
            oy, op = oy + dy, op + dp_
            step = mt.smoother(f, f + 2, np.arange(N))
            Y += dy * step
            P += dp_ * step
            f += int(rng.uniform(.35, 1.1) * mt.FPS)
    Y = np.clip(Y, -D(34), D(34))
    P = np.clip(P, -D(28), D(24))
    out = {}
    for s in 'LR':
        ei = R.bi['eye.' + s]
        fwd0 = rt.qrot(Rw[:, ei], np.array([0., 1., 0.]))
        e = Hw[:, ei]
        own = np.where(has[:, None], tgt - e, dirv)
        oy, op = hp(own)
        cy = np.where(has, oy - yaw, 0.)
        cp_ = np.where(has, op - pit, 0.)
        yy, pp = Y + np.clip(cy, -D(6), D(6)), P + cp_
        d = (np.cos(pp)[:, None] * (np.cos(yy)[:, None] * fwd_h + np.sin(yy)[:, None] * left_h) +
             np.sin(pp)[:, None] * up_h)
        q = rt.qarc(fwd0, d)
        rot_world(R, Lq, Rw, 'eye.' + s, q)
        _, p0 = hp(fwd0)
        dp = pp - p0
        for lid, k_up, k_dn in (('orbicularis03.', .45, .55), ('orbicularis04.', .25, .3)):
            ang = -np.where(dp > 0, k_up, k_dn) * dp
            ql = np.concatenate([np.cos(ang / 2)[:, None], np.sin(ang / 2)[:, None] * left_h], 1)
            rot_world(R, Lq, Rw, lid + s, ql)
        out[s] = (yy, pp)
    if report is not None:
        report['saccades'] = [(f, round(a, 1)) for f, a in sacc]
    return sacc


def blink_curve(F, starts):
    shape = np.array([0., .55, 1., 1., .72, .42, .2, .07, 0.])
    v = np.zeros(len(F))
    for st in starts:
        amp = 1.
        if isinstance(st, (list, tuple)):
            amp, st = (.6 if st[0] == 'half' else float(st[0])), st[1]
        i = int(round(st - F[0]))
        for k, s in enumerate(shape):
            if 0 <= i + k < len(F):
                v[i + k] = max(v[i + k], s * amp)
    return v


def auto_blinks(F, spec, sacc, rng):
    if isinstance(spec, list):
        starts = list(spec)
    else:
        rate = spec.get('rate', 14.)
        starts = list(spec.get('at', []))
        avoid = spec.get('avoid', [])
        f = F[0] + rng.uniform(.3, 1.) * 60 / rate * mt.FPS
        while f < F[-1] - 8:
            if not any(a <= f <= b for a, b in avoid) and all(abs(f - (s if not isinstance(s, list) else s[1])) > 14
                                                             for s in starts):
                starts.append(int(f) if rng.random() > .2 else ['half', int(f)])
            f += rng.gamma(4., 60. / rate * mt.FPS / 4.)
    for f, amp in sacc:
        if amp > 22 and all(abs(f - (s if not isinstance(s, list) else s[1])) > 10 for s in starts):
            starts.append(int(f) - 1)
    return sorted(starts, key=lambda s: s if not isinstance(s, list) else s[1])


def brows(R, Lq, Rw, Hw, F, keys, asym=0.):
    v = kcurve(keys, F)
    hd = delta(R, Rw, 'head')
    up = rt.qrot(hd, np.array([0., 0., 1.]))
    for s, sg in (('L', 1.), ('R', -1.)):
        a = v * (1. + (asym if s == 'L' else -asym))
        o2, o1 = R.bi['oculi02.' + s], R.bi['oculi01.' + s]
        P2, P1 = Hw[:, o2], Hw[:, o1]
        inward = rt.qrot(hd, np.array([-sg, 0., 0.]))
        dz = np.where(a > 0, .0055 * a, .0035 * a)
        din = np.where(a < 0, -.003 * a, 0.)
        tgt = P1 + up * dz[:, None] + inward * din[:, None]
        q = rt.qarc(P1 - P2, tgt - P2)
        rot_world(R, Lq, Rw, 'oculi02.' + s, q)
    return v


def corners(R, Lq, Rw, Hw, F, keys, side='LR'):
    v = kcurve(keys, F)
    hd = delta(R, Rw, 'head')
    up = rt.qrot(hd, np.array([0., 0., 1.]))
    for s, sg in (('L', 1.), ('R', -1.)):
        if s not in side:
            continue
        i = R.bi['risorius03.' + s]
        H = Hw[:, i]
        T = tail(R, Rw, Hw, 'risorius03.' + s)
        out = rt.qrot(hd, np.array([sg, 0., 0.]))
        tgt = T + (up * .004 + out * .003) * v[:, None]
        rot_world(R, Lq, Rw, 'risorius03.' + s, rt.qarc(T - H, tgt - H))
    return v


def swallow(F, starts):
    hp_ = np.zeros(len(F))
    for st in starts:
        u = (F - st) / 14.
        hp_ += 2.2 * np.where((u >= 0) & (u <= 1), np.sin(np.pi * np.clip(u, 0, 1)) ** 2, 0.)
    return hp_


def foot_contacts(R, Rw, Hw, s, v_max=.012, z_tol=.018, win=6, twos=False):
    cp, lz = R.contact_point(Rw, Hw, s)
    sl = np.linalg.norm(R.slide(Rw, Hw, s), axis=1)
    if twos:
        sl = .5 * np.maximum(sl, np.roll(sl, -1))
    N = len(lz)
    zmin = np.array([lz[max(0, i - win):i + win + 1].min() for i in range(N)])
    c = (lz - zmin < z_tol) & (sl < v_max)
    return rt._clean_mask(c, gap=2, minlen=4), sl


def foot_report(R, Rw, Hw, F, frames=None, **det):
    out = {}
    for s in 'LR':
        c, sl = foot_contacts(R, Rw, Hw, s, **det)
        runs = []
        for a, e in rt._runs(c):
            if frames and (F[e - 1] < frames[0] or F[a] > frames[1]):
                continue
            xy = R.contact_point(Rw[a:e], Hw[a:e], s)[0].mean(0)
            runs.append([int(F[a]), int(F[e - 1]), round(float(sl[a + 1:e].sum() * 1000), 1),
                         round(float(xy[0]), 3), round(float(xy[1]), 3), round(float(xy[2]), 3)])
        out[s] = runs
    return out


def pin_feet(R, Rw, Hw, F, frames=None, sides='LR', blend=4, skip=(), **det):
    for s in sides:
        c, _ = foot_contacts(R, Rw, Hw, s, **det)
        if frames:
            c &= (F >= frames[0] - 12) & (F <= frames[1] + 12)
        for fa, fb, sd in skip:
            if s in sd:
                c &= ~((F >= fa) & (F <= fb))
        fi = R.sole[s][0]
        sl = R.slide(Rw, Hw, s)
        runs = rt._runs(c)
        off = np.zeros((len(F), 2))
        for a, e in runs:
            for f in range(a + 1, e):
                off[f] = off[f - 1] - sl[f]
        for k, (a, e) in enumerate(runs):
            nxt = runs[k + 1][0] if k + 1 < len(runs) else None
            if nxt is None:
                n_ = min(len(F), e + 10)
                u = mt.smoother(e - 1, n_, np.arange(e, n_))
                off[e:n_] = off[e - 1] * (1 - u)[:, None]
            else:
                u = rt.smoothstep(0, 1, (np.arange(e, nxt) - (e - 1)) / (nxt - (e - 1)))
                off[e:nxt] = off[e - 1] * (1 - u)[:, None]
        tgt = Hw[:, fi].copy()
        tgt[:, :2] += off
        R._leg_ik(Rw, Hw, s, tgt)


def plant_feet(R, Rw, Hw, F, plants, body=False, **det):
    N = len(F)
    if body:
        ev = []
        for s, f, x, y in plants:
            c, _ = foot_contacts(R, Rw, Hw, s, **det)
            i = int(f - F[0])
            runs = [r for r in rt._runs(c) if r[0] - 4 <= i < r[1] + 4]
            if not runs:
                print('PLANT: no %s contact near %d' % (s, f))
                continue
            a, e = runs[0]
            h_, b_, _t = R.sole_points(Rw, Hw, s)
            m_ = (a + e) // 2
            ev.append((a, e, np.array([x, y]) - .5 * (h_[m_, :2] + b_[m_, :2])))
        ev.sort(key=lambda t: t[0])
        off = np.zeros((N, 2))
        for k, (a, e, d) in enumerate(ev):
            off[a:e] = d
            if k + 1 < len(ev):
                a2 = ev[k + 1][0]
                u = mt.smoother(e - 1, max(a2, e), np.arange(e, max(a2, e)))
                off[e:a2] = d * (1 - u)[:, None] + ev[k + 1][2] * u[:, None]
        if ev:
            a0, e1 = ev[0][0], ev[-1][1]
            off[:a0] = ev[0][2] * mt.smoother(a0 - 12, a0, np.arange(a0))[:, None]
            off[e1:] = ev[-1][2] * (1 - mt.smoother(e1 - 1, e1 + 12, np.arange(e1, N)))[:, None]
        Hw[:, :, :2] += off[:, None, :]
        return
    for s in 'LR':
        ps = [p for p in plants if p[0] == s]
        if not ps:
            continue
        c, _ = foot_contacts(R, Rw, Hw, s, **det)
        runs = rt._runs(c)
        if not runs:
            continue
        h_, b_, _t = R.sole_points(Rw, Hw, s)
        cp = .5 * (h_ + b_)
        D = [np.zeros(2) for _ in runs]
        for _, f, x, y in ps:
            i = int(f - F[0])
            k = min(range(len(runs)), key=lambda r: 0 if runs[r][0] <= i < runs[r][1] else
                    min(abs(i - runs[r][0]), abs(i - runs[r][1] + 1)))
            a, e = runs[k]
            if not (a - 4 <= i < e + 4):
                print('PLANT: no %s contact near %d (nearest %d-%d)' % (s, f, F[a], F[e - 1]))
                continue
            m_ = (a + e) // 2
            D[k] = np.array([x, y]) - cp[m_, :2]
        off = np.zeros((N, 2))
        for k, (a, e) in enumerate(runs):
            off[a:e] = D[k]
            if k + 1 < len(runs):
                a2 = runs[k + 1][0]
                u = mt.smoother(e - 1, a2, np.arange(e, a2))
                off[e:a2] = D[k] * (1 - u)[:, None] + D[k + 1] * u[:, None]
        a0, e1 = runs[0][0], runs[-1][1]
        off[:a0] = D[0] * mt.smoother(a0 - 12, a0, np.arange(a0))[:, None]
        off[e1:] = D[-1] * (1 - mt.smoother(e1 - 1, e1 + 12, np.arange(e1, N)))[:, None]
        fi = R.sole[s][0]
        tgt = Hw[:, fi].copy()
        tgt[:, :2] += off
        R._leg_ik(Rw, Hw, s, tgt)


def pelvis_floor(R, Rw, Hw, F, ground, lo, smooth=3):
    ri = R.bi['root']
    ph = Hw[:, ri, 2] - ground(Hw[:, ri, :2])
    lift = np.maximum(lo - ph, 0.)
    lift = np.maximum(rt._smooth(np.maximum.reduce([np.roll(lift, k) for k in range(-smooth, smooth + 1)]), smooth), 0.)
    ank = {s: Hw[:, R.sole[s][0]].copy() for s in 'LR'}
    Hw[:, :, 2] += lift[:, None]
    for s in 'LR':
        R._leg_ik(Rw, Hw, s, ank[s])
    miss = max(float(np.linalg.norm(Hw[:, R.sole[s][0]] - ank[s], axis=1).max()) for s in 'LR')
    return float(lift.max()), miss


def ground_feet(R, Rw, Hw, F, ground, sink=.005, frames=None, sides='LR', tilt=True, toe=False, **det):
    out = {}
    speed = det.pop('speed', None)
    for s in sides:
        if speed:
            cp0, _ = R.contact_point(Rw, Hw, s)
            v = np.r_[0., np.linalg.norm(np.diff(cp0[:, :2], axis=0), axis=1)]
            c = rt._clean_mask(v < speed, gap=2, minlen=3)
        else:
            c, _ = foot_contacts(R, Rw, Hw, s, **det)
        if frames:
            c &= (F >= frames[0]) & (F <= frames[1])
        w = np.maximum(np.clip(rt._smooth(c.astype(float), 3), 0, 1), c)
        if not c.any():
            continue
        fi = R.sole[s][0]
        if tilt:
            cp, _ = R.contact_point(Rw, Hw, s)
            e = .05
            xy = cp[:, :2]
            gx = (ground(xy + [e, 0]) - ground(xy - [e, 0])) / (2 * e)
            gy = (ground(xy + [0, e]) - ground(xy - [0, e])) / (2 * e)
            nrm = np.stack([-gx, -gy, np.ones(len(F))], 1)
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
            for a_, e_ in rt._runs(c):
                nrm[a_:e_] = nrm[a_:e_].mean(0)
            z = np.tile([0., 0., 1.], (len(F), 1))
            qt = rt.qslerp(np.tile(I4, (len(F), 1)), rt.qarc(z, nrm), w)
            sub = [i for i in range(len(R.names)) if i == fi or R._below(i, fi)]
            piv = Hw[:, fi].copy()
            for i in sub:
                Rw[:, i] = rt.qmul(qt, Rw[:, i])
                Hw[:, i] = piv + rt.qrot(qt, Hw[:, i] - piv)
        d = -sink - R.ground_gap(Rw, Hw, s, ground)[0]
        dd = np.zeros(len(F))
        for a_, e_ in rt._runs(c):
            dd[a_:e_] = np.median(d[a_:e_])
        runs = rt._runs(c)
        for k, (a_, e_) in enumerate(runs):
            nxt = runs[k + 1][0] if k + 1 < len(runs) else None
            if nxt is not None:
                u = mt.smoother(e_ - 1, nxt, np.arange(e_, nxt))
                dd[e_:nxt] = dd[e_ - 1] * (1 - u) + dd[nxt] * u
        if runs:
            a0, e1 = runs[0][0], runs[-1][1]
            dd[:a0] = dd[a0] * mt.smoother(a0 - 8, a0, np.arange(a0))
            dd[e1:] = dd[e1 - 1] * (1 - mt.smoother(e1 - 1, e1 + 8, np.arange(e1, len(F))))
        if frames:
            dd *= mt.smoother(frames[0] - 8, frames[0], F) * (1 - mt.smoother(frames[1], frames[1] + 8, F))
        tgt = Hw[:, fi].copy()
        tgt[:, 2] += dd
        R._leg_ik(Rw, Hw, s, tgt)
        short = R.ground_gap(Rw, Hw, s, ground)[0] + sink
        cp, lz = R.contact_point(Rw, Hw, s)
        sub = [i for i in range(len(R.names)) if i == fi or R._below(i, fi)]
        ti = R.bi['toe1-1.' + s] if 'toe1-1.' + s in R.bi else sub[-1]
        for i in (np.nonzero((short > .008) & (np.abs(dd) > 1e-4))[0] if toe else []):
            piv = Hw[i, fi].copy()
            fwd = Hw[i, ti] - piv
            L_ = max(np.linalg.norm(fwd), .05)
            ax = np.cross(fwd, [0., 0., 1.])
            ax /= max(np.linalg.norm(ax), 1e-9)
            ang = -math.asin(min(short[i] / L_, .8))
            q = np.r_[math.cos(ang / 2), math.sin(ang / 2) * ax]
            for j in sub:
                Rw[i, j] = rt.qmul(q, Rw[i, j])
                Hw[i, j] = piv + rt.qrot(q[None], (Hw[i, j] - piv)[None])[0]
            cp2, lz2 = R.contact_point(Rw[i:i + 1], Hw[i:i + 1], s)
            if lz2[0] > lz[i]:
                q2 = np.r_[math.cos(-ang), math.sin(-ang) * ax]
                for j in sub:
                    Rw[i, j] = rt.qmul(q2, Rw[i, j])
                    Hw[i, j] = piv + rt.qrot(q2[None], (Hw[i, j] - piv)[None])[0]
        out[s] = [round(float(dd[c].min() * 1000), 1), round(float(dd[c].max() * 1000), 1)]
    return out


def kneel_foot(R, Rw, Hw, F, f0, f1, s, g=0., ease=6):
    w = mt.smoother(f0, f0 + ease, F) * (1. - mt.smoother(f1 - ease, f1, F))
    ki, fi = R.bi['lowerleg01.' + s], R.bi['foot.' + s]
    sub = [i for i in range(len(R.names)) if i == ki or R._below(i, ki)]
    fsub = [i for i in range(len(R.names)) if i == fi or R._below(i, fi)]
    l2 = np.linalg.norm(R.H0[fi] - R.H0[ki])
    for f in np.nonzero(w > 1e-4)[0]:
        K = Hw[f, ki].copy()
        v = Hw[f, fi] - K
        want = max(v[2] + K[2], g + .075)
        dz = np.clip(want - K[2], -l2, l2 * .98)
        hz = v[:2] / max(np.linalg.norm(v[:2]), 1e-6)
        t = np.array([*(hz * np.sqrt(max(l2 ** 2 - dz ** 2, 0.))), dz])
        q = rt.qslerp(I4[None], rt.qarc(v[None], t[None]), np.array([w[f]]))[0]
        for i in sub:
            Rw[f, i] = rt.qmul(q, Rw[f, i])
            Hw[f, i] = K + rt.qrot(q, Hw[f, i] - K)
        A = Hw[f, fi].copy()
        _, _, tip = R.sole_points(Rw[f:f + 1], Hw[f:f + 1], s)
        tv = tip[0] - A
        r = np.linalg.norm(tv)
        tz = np.clip(g + .008 - A[2], -r * .98, r * .98)
        hv = tv[:2] / max(np.linalg.norm(tv[:2]), 1e-6)
        tt = np.array([*(hv * np.sqrt(max(r ** 2 - tz ** 2, 0.))), tz])
        q = rt.qslerp(I4[None], rt.qarc(tv[None], tt[None]), np.array([w[f]]))[0]
        for i in fsub:
            Rw[f, i] = rt.qmul(q, Rw[f, i])
            Hw[f, i] = A + rt.qrot(q, Hw[f, i] - A)


def palm_up(R, Lq, Hw, F, side, w, max_deg=70.):
    Rw = compose(R, Lq, Hw)
    for s in side:
        hand = Hand._cache[s]
        n = hand.normal(R, Rw)
        l1, w_ = R.bi['lowerarm01.' + s], R.bi['wrist.' + s]
        ax = Hw[:, w_] - Hw[:, l1]
        ax /= np.linalg.norm(ax, axis=1, keepdims=True)
        z = np.array([0., 0., 1.])
        pn = n - np.sum(n * ax, 1, keepdims=True) * ax
        pz = z - np.sum(z * ax, 1, keepdims=True) * ax
        ang = np.arctan2(np.sum(np.cross(pn, pz) * ax, 1), np.sum(pn * pz, 1))
        ang = np.clip(rt._smooth(ang, 3), -D(max_deg), D(max_deg)) * w
        for b in ('lowerarm01.', 'lowerarm02.'):
            rot_local(R, Lq, b + s, None, ang / 2, local=[0., 1., 0.])


def polish_action(arm, act, a, report):
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    F = np.arange(f0, f1 + 1, dtype=float)
    N = len(F)
    R = rt.Rig(arm)
    Rw, Hw = R.read_action(act, F)
    fcs = rt._action_fcurves(act)
    twos = any(kp.interpolation == 'CONSTANT' for fc in fcs if fc.data_path.endswith('rotation_quaternion')
               for kp in fc.keyframe_points[:4])
    rng = np.random.default_rng(int(a.get('seed', 7)))
    if a.get('shift'):
        sk = np.array(a['shift'], float)
        Hw[:, :, 0] += np.interp(F, sk[:, 0], sk[:, 1])[:, None]
        Hw[:, :, 1] += np.interp(F, sk[:, 0], sk[:, 2])[:, None]
    ground = None
    if a.get('terrain'):
        if isinstance(a['terrain'], list):
            gk = np.array(a['terrain'], float)
            ground = lambda xy: np.interp(-xy[:, 1], gk[:, 0], gk[:, 1])
        else:
            from motion_build import grid_ground
            ground = grid_ground(a['terrain'])
    if ground is not None or a.get('lift') or a.get('swing') or a.get('bob'):
        ank = {s: Hw[:, R.sole[s][0]].copy() for s in 'LR'}
        if ground is not None:
            for s in 'LR':
                ank[s][:, 2] += ground(ank[s][:, :2]) - ground(np.zeros((1, 2)))[0]
        Hw[:, :, 2] += kcurve(a.get('lift', []), F)[:, None]
        for f0_, f1_, k in a.get('bob', []):
            hz = .5 * (Hw[:, R.bi['upperleg01.L'], 2] + Hw[:, R.bi['upperleg01.R'], 2])
            lo = np.array([hz[max(0, i - 7):i + 8].min() for i in range(len(F))])
            lo = rt._smooth(lo, 3)
            w = mt.smoother(f0_ - 6, f0_, F) * (1. - mt.smoother(f1_, f1_ + 6, F))
            Hw[:, :, 2] += ((k - 1.) * np.maximum(hz - lo, 0.) * w)[:, None]
        for f0_, f1_, sd, k in a.get('swing', []):
            sel = (F >= f0_) & (F <= f1_)
            base = ank[sd][sel, 2].min()
            w = mt.smoother(f0_, f0_ + 3, F) * (1. - mt.smoother(f1_ - 3, f1_, F))
            ank[sd][:, 2] = np.where(sel, base + (ank[sd][:, 2] - base) * (1. - (1. - k) * w), ank[sd][:, 2])
        for s in 'LR':
            R._leg_ik(Rw, Hw, s, ank[s])
    if a.get('ground_feet'):
        gf_ = a['ground_feet']
        from motion_build import grid_ground
        report['ground_feet_mm'] = ground_feet(R, Rw, Hw, F, grid_ground(gf_['grid']), gf_.get('sink', .005),
                                               gf_.get('frames'), gf_.get('sides', 'LR'), v_max=.02, z_tol=.045)
    for kf in a.get('kneel_foot', []):
        kneel_foot(R, Rw, Hw, F, *kf)
    for f0_, f1_, sd, dz in a.get('foot_lift', []):
        u = np.clip((F - f0_) / max(f1_ - f0_, 1), 0, 1)
        tgt = Hw[:, R.sole[sd][0]].copy()
        tgt[:, 2] += dz * np.sin(np.pi * u) ** 2
        R._leg_ik(Rw, Hw, sd, tgt)
    if a.get('pin_feet') is not None:
        pf = a['pin_feet']
        det = dict({k: pf[k] for k in ('v_max', 'z_tol', 'win') if k in pf}, twos=twos)
        report['feet_before'] = foot_report(R, Rw, Hw, F, pf.get('frames'), **det)
        pin_feet(R, Rw, Hw, F, pf.get('frames'), pf.get('sides', 'LR'), skip=pf.get('skip', ()), **det)
        if pf.get('plants'):
            plant_feet(R, Rw, Hw, F, pf['plants'], body=pf.get('body', False), **det)
    if a.get('pelvis_floor'):
        pfl = a['pelvis_floor']
        pk = np.array(pfl['profile'], float) if 'profile' in pfl else None
        gfl = ground if pk is None else (lambda xy: np.interp(-xy[:, 1], pk[:, 0], pk[:, 1]))
        report['pelvis_lift_max_m'], report['pelvis_feet_miss_m'] = pelvis_floor(R, Rw, Hw, F, gfl, pfl['min'])
    Lq = locals_(R, Rw)
    props = {}
    new_bones = set()
    h = float(a.get('h', 1.))
    if a.get('breath'):
        props['breath'] = breathing(R, Lq, Hw, F, a['breath'], h, a.get('gasps', ()), a.get('breath_phase0', 0.))
        new_bones |= {'spine02', 'spine01', 'neck01', 'clavicle.L', 'clavicle.R', 'upperarm01.L', 'upperarm01.R'}
    for hd in a.get('head', []):
        v = np.radians(kcurve(hd['deg'], F))
        for b, share in (('neck02', .4), ('head', .6)):
            rot_local(R, Lq, b, hd['axis'], v * share)
        new_bones |= {'neck02', 'head'}
    if a.get('swallow'):
        rot_local(R, Lq, 'head', [1, 0, 0], np.radians(swallow(F, a['swallow'])))
        new_bones.add('head')
    for bl in a.get('balance', []):
        f0_, f1_, amp = bl
        w = mt.smoother(f0_, f0_ + 12, F) * (1. - mt.smoother(f1_ - 12, f1_, F))
        ph = rng.uniform(0, 6.28, 4)
        sx = (np.sin(2 * np.pi * F / 71. + ph[0]) + .5 * np.sin(2 * np.pi * F / 29. + ph[1])) / 1.5
        sy = (np.sin(2 * np.pi * F / 57. + ph[2]) + .5 * np.sin(2 * np.pi * F / 23. + ph[3])) / 1.5
        for b, k in (('spine04', 1.), ('spine02', -.4), ('neck01', -.5)):
            rot_local(R, Lq, b, [1, 0, 0], D(amp) * k * sx * w)
            rot_local(R, Lq, b, [0, 1, 0], D(amp) * k * sy * w)
        new_bones |= {'spine04', 'spine02', 'neck01'}
    for r_ in a.get('rot', []):
        rot_local(R, Lq, r_['bone'], r_.get('axis'), np.radians(kcurve(r_['deg'], F)), local=r_.get('local'))
        new_bones.add(r_['bone'])
    for s in 'LR':
        Hand._cache[s] = Hand(R, s)
    for fp in a.get('fingers', []):
        w = kcurve(fp['w'], F)
        for s in fp.get('side', 'LR'):
            finger_pose(R, Lq, s, fp['pose'], w, F, life=fp.get('life', 1.), seed=ord(s) + int(a.get('seed', 7)),
                        Hw=Hw, breath=props.get('breath'))
        new_bones |= {'finger%d-%d.%s' % (k, j, s) for k in range(1, 6) for j in (1, 2, 3) for s in 'LR'}
    for pu in a.get('palm_up', []):
        palm_up(R, Lq, Hw, F, pu.get('side', 'LR'), kcurve(pu['w'], F), pu.get('max', 70.))
        new_bones |= {b + s for b in ('lowerarm01.', 'lowerarm02.') for s in pu.get('side', 'LR')}
    if a.get('hands'):
        hg = ground
        if a.get('hand_ground') is not None:
            g_ = a['hand_ground']
            if isinstance(g_, list):
                gk_ = np.array(g_, float)
                hg = lambda xy, gk_=gk_: np.interp(-xy[:, 1], gk_[:, 0], gk_[:, 1])
            else:
                from motion_build import grid_ground
                hg = grid_ground(g_)
        resolve_contacts(R, Lq, Hw, F, a['hands'], hg)
        hands_ik(R, Lq, Hw, F, a['hands'], report, hg)
        for c in a['hands']:
            if c.get('on_ground') and 'at' in c and hg is not None:
                c['at'] = [c['at'][0], c['at'][1], float(hg(np.array([c['at'][:2]], float))[0]) + float(c.get('z', 0.))]
        new_bones |= {x + '.' + s for x in ('clavicle', 'shoulder01', 'upperarm01', 'upperarm02', 'lowerarm01',
                                            'lowerarm02', 'wrist') for s in 'LR'}
        new_bones |= {'finger%d-%d.%s' % (k, j, s) for k in range(1, 6) for j in (1, 2, 3) for s in 'LR'}
    sacc = []
    if a.get('look'):
        sacc = gaze(R, Lq, Hw, F, a['look'], rng, micro=a.get('micro', 1.), report=report)
        new_bones |= {'eye.L', 'eye.R', 'orbicularis03.L', 'orbicularis03.R', 'orbicularis04.L', 'orbicularis04.R'}
    if a.get('blinks') is not None:
        st = auto_blinks(F, a['blinks'], sacc, rng)
        b = blink_curve(F, st)
        props['blink'] = b
        report['blinks'] = [s if not isinstance(s, list) else s for s in st]
    Rw = compose(R, Lq, Hw)
    if a.get('brows'):
        brows(R, Lq, Rw, Hw, F, a['brows'], a.get('brows_asym', 0.))
        new_bones |= {'oculi02.L', 'oculi02.R'}
        Rw = compose(R, Lq, Hw)
    if a.get('corners'):
        corners(R, Lq, Rw, Hw, F, a['corners'], a.get('corners_side', 'LR'))
        new_bones |= {'risorius03.L', 'risorius03.R'}
    for k, keys in a.get('props', {}).items():
        v = kcurve(keys, F)
        props[k] = np.clip(props.get(k, 0.) + v, 0, 1)
    for k in props:
        props[k] = np.clip(props[k], 0, 1)
    Rw = compose(R, Lq, Hw)
    pf = a.get('pin_feet') or {}
    report['feet'] = foot_report(R, Rw, Hw, F, pf.get('frames'), twos=twos,
                                 **{k: pf[k] for k in ('v_max', 'z_tol', 'win') if k in pf})
    if twos:
        for i in range(1, N, 2):
            Rw[i], Hw[i] = Rw[i - 1], Hw[i - 1]
            for k in props:
                props[k][i] = props[k][i - 1]
    R.keyed |= new_bones
    name = act.name
    new = R.bake(Rw, Hw, name + '__polish', frame0=f0)
    written = {fc.data_path for fc in rt._action_fcurves(new)}
    for fc in fcs:
        if fc.data_path not in written:
            _copy_curve(new, arm, fc)
    for k, v in props.items():
        if k not in arm.keys():
            arm[k] = 0.
        rt._write_curves(new, arm, '["%s"]' % k, F, np.asarray(v)[:, None], 'face')
    if twos:
        for fc in rt._action_fcurves(new):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
    for k in act.keys():
        new[k] = act[k]
    new['noise_hands'] = json.dumps(a.get('hands', []))
    fit = dict(a.get('fit', {}))
    if (a.get('pin_feet') or {}).get('skip'):
        fit['skip'] = a['pin_feet']['skip']
    if fit:
        new['noise_fit'] = json.dumps(fit)
    new['noise_polish'] = json.dumps({k: report[k] for k in ('hands', 'blinks') if k in report})
    new.use_fake_user = True
    bpy.data.actions.remove(act)
    new.name = name
    report['twos'] = twos
    report['bones_added'] = sorted(new_bones)
    report['props'] = sorted(props)
    return new


def _copy_curve(new, arm, fc):
    kp = fc.keyframe_points
    co = np.empty(2 * len(kp))
    kp.foreach_get('co', co)
    try:
        nf = new.fcurve_ensure_for_datablock(arm, fc.data_path, index=fc.array_index,
                                             group_name=fc.group.name if fc.group else 'misc')
    except (AttributeError, TypeError):
        nf = new.fcurves.new(fc.data_path, index=fc.array_index)
    nf.keyframe_points.clear()
    nf.keyframe_points.add(len(kp))
    nf.keyframe_points.foreach_set('co', co)
    ip = [0] * len(kp)
    kp.foreach_get('interpolation', ip)
    nf.keyframe_points.foreach_set('interpolation', ip)
    nf.update()


def reapply_hands(R, Rw, Hw, F, contacts, ground=None):
    for s in 'LR':
        Hand._cache[s] = Hand(R, s)
    Lq = locals_(R, Rw)
    cs = [dict(c, fingers=None) for c in contacts]
    Rw2 = hands_ik(R, Lq, Hw, F, cs, ground=ground)
    return Rw2


def run(fname):
    spec = json.load(open(os.path.join(SPECS, fname + '.polish.json')))
    path = os.path.join(LIB, fname + '.blend')
    base = os.path.join(BASE, fname + '.blend')
    bpy.ops.wm.open_mainfile(filepath=path)
    if any('noise_polish' in a for a in bpy.data.actions):
        bpy.ops.wm.open_mainfile(filepath=base)
    else:
        os.makedirs(BASE, exist_ok=True)
        arm0 = bpy.data.objects['noise_rig']
        bpy.data.libraries.write(base, set(bpy.data.actions) | {arm0}, fake_user=True, compress=True)
    arm = bpy.data.objects['noise_rig']
    scn = bpy.context.scene
    if arm.name not in scn.collection.objects:
        scn.collection.objects.link(arm)
    arm.location, arm.rotation_euler, arm.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
    reports = {}
    for name, a in spec['actions'].items():
        act = bpy.data.actions[name]
        rep = {}
        polish_action(arm, act, a, rep)
        reports[name] = rep
        print('POLISH', name, json.dumps({k: v for k, v in rep.items() if k != 'bones_added'}))
    acts = set(a for a in bpy.data.actions if not a.name.endswith('__polish'))
    arm.animation_data.action = bpy.data.actions[next(iter(spec['actions']))]
    if arm.animation_data.action.slots:
        arm.animation_data.action_slot = arm.animation_data.action.slots[0]
    bpy.data.libraries.write(path, acts | {arm}, fake_user=True, compress=True)
    js = os.path.join(LIB, fname + '.json')
    meta = json.load(open(js)) if os.path.exists(js) else {}
    for name, rep in reports.items():
        entry = {k: rep[k] for k in ('hands', 'blinks', 'saccades', 'props') if k in rep}
        if 'actions' in meta and name in meta['actions']:
            meta['actions'][name]['polish'] = entry
        else:
            meta.setdefault('polish', {})[name] = entry
    json.dump(meta, open(js, 'w'), indent=1)
    os.makedirs('/tmp/anim', exist_ok=True)
    json.dump(reports, open('/tmp/anim/polish-%s.json' % fname, 'w'), indent=1)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for f in argv:
        run(f)


if __name__ == '__main__':
    main()
