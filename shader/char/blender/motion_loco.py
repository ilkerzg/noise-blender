import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motion_mocap as mc
import retarget as rt

FPS = 24.
XF = 3

STYLES = {
    'walk': {'cmu/91_22': 0., 'cmu/104_22': .1, 'cmu/35_01': .1, 'cmu/35_02': .1, 'cmu/91_57': .2, 'cmu/02_01': .2,
             'cmu/10_04': .2, 'cmu/06_01': .3, 'cmu/32_02': .3, 'cmu/82_13': .3, 'cmu/82_12': .4, 'cmu/82_14': .3,
             'cmu/82_08': .3, 'cmu/16_33': .3, 'cmu/16_34': .3},
    'careful': {'cmu/82_11': 0., 'cmu/82_14': 0., 'cmu/82_08': .1, 'cmu/82_09': .2, 'cmu/16_33': .1, 'cmu/16_34': .1,
                'cmu/91_22': .2, 'cmu/05_01': .2, 'cmu/45_01': .3, 'cmu/91_18': .4, 'cmu/82_13': .4},
    'tired': {'cmu/82_10': 0., 'cmu/91_13': .3, 'cmu/82_11': .3, 'cmu/82_14': .3, 'cmu/16_33': .3, 'cmu/16_34': .3,
              'cmu/05_01': .4},
    'slow': {'cmu/07_05': 0., 'cmu/07_04': 0., 'cmu/08_04': .1, 'cmu/104_36': .1, 'cmu/104_35': .1, 'cmu/37_01': .1,
             'cmu/08_11': .2, 'cmu/91_10': .2, 'cmu/91_27': .2, 'cmu/120_19': .3, 'cmu/16_33': .3, 'cmu/16_34': .3},
    'upright': {'cmu/104_36': 0., 'cmu/104_35': 0., 'cmu/91_10': .2, 'cmu/104_22': .3, 'cmu/91_57': .3},
    'joyful': {'cmu/82_12': 0., 'cmu/82_13': .1, 'cmu/104_14': .3, 'cmu/38_02': .3, 'cmu/39_01': .4, 'cmu/39_02': .4,
               'cmu/35_02': .3, 'cmu/91_22': .3},
    'run': {'cmu/78_06': 0., 'cmu/09_05': .1, 'cmu/09_06': .1, 'cmu/09_07': .1, 'cmu/09_08': .1, 'cmu/09_11': .1,
            'cmu/104_37': .2, 'cmu/127_06': .2, 'cmu/127_08': .2, 'cmu/09_01': .2, 'cmu/35_17': .3,
            'cmu/127_05': .3, 'cmu/16_57': .3, 'cmu/104_09': .3, 'cmu/16_08': .3},
    'leap': {'cmu/49_04': 0., 'cmu/49_05': 0., 'cmu/127_06': .3, 'cmu/127_08': .3, 'cmu/09_01': .4},
    'climb': {'cmu/83_27': 0., 'cmu/83_28': 0., 'cmu/83_29': 0., 'cmu/83_30': 0., 'cmu/83_31': 0., 'cmu/83_32': 0.,
              'cmu/114_07': .1, 'cmu/114_08': .1, 'cmu/114_09': .1, 'cmu/111_27': .2, 'cmu/113_20': .2},
}
STIFF = {'Spine1': .55, 'Spine2': .55, 'Spine3': .55, 'Neck': .5, 'Head': .55, 'L_Collar': .4, 'R_Collar': .4,
         'L_Shoulder': .45, 'R_Shoulder': .45, 'L_Elbow': .4, 'R_Elbow': .4, 'L_Wrist': .4, 'R_Wrist': .4}
BODY = mc.CANON[:22]


def stiffness(h):
    return float(np.clip(1. - h / .7, 0., 1.)) ** 1.3


class Graph:
    def __init__(self, clips, mirror=True):
        self.steps, self.clips = [], {}
        for cid, pref in clips.items():
            for c in ([cid, cid + ':m'] if mirror else [cid]):
                m = mc.load(c)
                self.clips[c] = m
                st = mc.steps(m)
                base = len(self.steps)
                for k, (a, b, side) in enumerate(st):
                    T, fw, lat, turn = mc.step_features(m, a, b)
                    if fw < .05 or T < .15:
                        continue
                    ia, ib = int(round(a)), int(round(b))
                    pre = [s for s in m.strikes if s[0] < a]
                    post = [s for s in m.strikes if s[0] > b]
                    still_before = m.speed[:max(ia - int(.7 * m.fps), 1)]
                    still_after = m.speed[min(ib + int(.6 * m.fps), m.n - 1):]
                    start = (not pre or a - pre[-1][0] > 1.3 * m.fps) and len(still_before) > .3 * m.fps and \
                        still_before[-int(.3 * m.fps):].max() < .25
                    stop = (not post or post[0][0] - b > 1.3 * m.fps) and len(still_after) > .2 * m.fps and \
                        still_after[:int(.2 * m.fps)].max() < .25
                    self.steps.append(dict(clip=c, a=a, b=b, side=side, T=T, fwd=fw, lat=lat, turn=turn,
                                           start=bool(start), stop=bool(stop), pref=pref + (.15 if c.endswith(':m') else 0.),
                                           fa=self.pose_feat(m, ia), fb=self.pose_feat(m, ib),
                                           perf=c.split('/')[1].split('_')[0] if c.startswith('cmu') else c.split('/')[0]))
                for i in range(base, len(self.steps) - 1):
                    s, t = self.steps[i], self.steps[i + 1]
                    s['next'] = i + 1 if (t['clip'] == s['clip'] and abs(t['a'] - s['b']) < 1e-6) else None
                if len(self.steps) > base:
                    self.steps[-1].setdefault('next', None)
        for s in self.steps:
            s.setdefault('next', None)

    @staticmethod
    def pose_feat(m, f):
        i = m.idx
        js = [i[n] for n in ('L_Ankle', 'R_Ankle', 'L_Knee', 'R_Knee', 'L_Wrist', 'R_Wrist', 'L_Elbow', 'R_Elbow', 'Head')]
        def at(g):
            g = int(np.clip(g, 0, m.n - 1))
            X = m.X[g]
            hc = .5 * (X[i['L_Hip']] + X[i['R_Hip']])
            q = rt.qyaw(-m.head[g])
            return rt.qrot(q, X[js] - hc)
        d = max(1, int(m.fps / 12))
        p0, p1 = at(f), at(f + d)
        return np.concatenate([p0.ravel(), ((p1 - p0) * (m.fps / d) * .1).ravel()])


def strike_list(st):
    if isinstance(st, dict):
        out, f, s = [], st['first'], st['side']
        while f <= st['last'] + 1e-6:
            out.append((float(f), s))
            f += st['every']
            s = 'R' if s == 'L' else 'L'
        return out
    return [(float(f), s) for f, s in st]


class Path:

    def __init__(self, path_xy, heading, F):
        pk = np.array(path_xy, float)
        self.F = F
        self.xy = np.stack([np.interp(F, pk[:, 0], pk[:, 1]), np.interp(F, pk[:, 0], pk[:, 2])], 1)
        for end, sel in ((0, F < pk[0, 0]), (-1, F > pk[-1, 0])):
            if sel.any():
                a, b = (0, min(len(pk) - 1, np.searchsorted(pk[:, 0], pk[0, 0] + 12))) if end == 0 else \
                       (max(0, np.searchsorted(pk[:, 0], pk[-1, 0] - 12) - 1), len(pk) - 1)
                if pk[b, 0] > pk[a, 0]:
                    v = (pk[b, 1:] - pk[a, 1:]) / (pk[b, 0] - pk[a, 0])
                    self.xy[sel] = pk[end, 1:] + (F[sel] - pk[end, 0])[:, None] * v
        if heading:
            hk = np.array(heading, float)
            self.h = np.radians(np.interp(F, hk[:, 0], hk[:, 1]))
        else:
            sx, sy = mc.smooth_lin(self.xy[:, 0], 6), mc.smooth_lin(self.xy[:, 1], 6)
            dx, dy = np.gradient(sx), np.gradient(sy)
            sp = np.hypot(dx, dy)
            h = np.unwrap(np.arctan2(dx, -dy))
            ok = sp > .004
            idx = np.arange(len(h))
            h = np.interp(idx, idx[ok], h[ok]) if ok.any() else np.zeros(len(h))
            self.h = mc.smooth_lin(h, 8)

    def at(self, f):
        i = np.clip(np.asarray(f, float) - self.F[0], 0, len(self.F) - 1)
        i0 = np.floor(i).astype(int); i1 = np.minimum(i0 + 1, len(self.F) - 1); u = i - i0
        return (self.xy[i0] * (1 - u)[..., None] + self.xy[i1] * u[..., None], self.h[i0] * (1 - u) + self.h[i1] * u)


def choose(G, strikes, path, k, start, stop, report, warp=None, stride_w=6., repeat=None):
    n = len(strikes) - 1
    S = G.steps
    K = len(S)
    T_t = np.array([(strikes[i + 1][0] - strikes[i][0]) / FPS for i in range(n)])
    p, h = path.at(np.array([s[0] for s in strikes]))
    d = p[1:] - p[:-1]
    fw_t = np.array([d[i] @ np.array([math.sin(h[i]), -math.cos(h[i])]) for i in range(n)]) / k
    turn_t = np.diff(h)
    T_s = np.array([s['T'] for s in S]); fw_s = np.array([s['fwd'] for s in S]); tu_s = np.array([s['turn'] for s in S])
    side = np.array([s['side'] for s in S]); pref = np.array([s['pref'] for s in S])
    C = np.full((n, K), np.inf)
    for i in range(n):
        ok = side == strikes[i][1]
        if i == 0 and start:
            ok &= np.array([s['start'] for s in S])
        if i == n - 1 and stop:
            ok &= np.array([s['stop'] for s in S])
        if not ok.any():
            ok = side == strikes[i][1]
        wt = np.log(T_t[i] / T_s)
        if warp:
            inside = ok & (T_t[i] / T_s >= warp[0]) & (T_t[i] / T_s <= warp[1])
            ok = inside if inside.any() else ok
        ws = np.log(max(fw_t[i], .05) / np.maximum(fw_s, .05))
        C[i, ok] = (14 * wt ** 2 + stride_w * ws ** 2 + 3 * (turn_t[i] - tu_s) ** 2 + pref)[ok]
    FA = np.array([s['fa'] for s in S]); FB = np.array([s['fb'] for s in S])
    tr = np.sqrt(((FB[:, None, :] - FA[None, :, :]) ** 2).sum(-1)) * 2. + .35
    perf = np.array([s['perf'] for s in S])
    tr += (perf[:, None] != perf[None, :]) * .6
    take = np.array([s['clip'].replace(':m', '') for s in S]); sa = np.array([s['a'] for s in S])
    tr += ((take[:, None] == take[None, :]) & (sa[None, :] <= sa[:, None])) * 2.
    for a, s in enumerate(S):
        if s['next'] is not None:
            tr[a, s['next']] = 0.
    key = np.array([hash((take[j], round(sa[j], 1))) for j in range(K)])
    beam = [(float(c), [j]) for j, c in enumerate(C[0]) if np.isfinite(c)]
    B = 400
    again = repeat if repeat is not None else (np.inf if K >= n else 3.)
    for i in range(1, n):
        cand = []
        for cost, pth in beam:
            tot = cost + tr[pth[-1]] + C[i]
            used = np.isin(np.arange(K), pth)
            twin = np.isin(key, key[pth]) & ~used
            tot = np.where(used, tot + again, tot + 2. * twin)
            best = np.argsort(tot)[:40]
            cand += [(float(tot[j]), pth + [int(j)]) for j in best if np.isfinite(tot[j])]
        cand.sort(key=lambda x: x[0])
        seen, beam = set(), []
        for c_, p_ in cand:
            sig = tuple(p_[-2:])
            if sig not in seen:
                seen.add(sig); beam.append((c_, p_))
            if len(beam) >= B:
                break
        if not beam:
            raise ValueError('loco: no captured step fits beat %d (%s)' % (i, strikes[i]))
    cost, path_ = beam[0]
    report['cost'] = round(cost, 2)
    report['steps'] = [dict(f=int(strikes[i][0]), side=strikes[i][1], clip=S[j]['clip'], a=round(S[j]['a'], 1),
                            warp=round(float(T_t[i] / S[j]['T']), 3), stride=round(float(fw_t[i] / S[j]['fwd']), 3),
                            turn_deg=round(math.degrees(turn_t[i] - S[j]['turn']), 1))
                       for i, j in enumerate(path_)]
    return path_


def assemble(G, strikes, choice, f0, f1, dwell):
    S = G.steps
    F = np.arange(f0, f1 + 1, dtype=float)
    N = len(F)
    runs = []
    for i, j in enumerate(choice):
        if runs and S[runs[-1][2][-1]]['next'] == j:
            runs[-1][1] = i + 1; runs[-1][2].append(j)
        else:
            runs.append([i, i + 1, [j]])
    sf = np.array([s[0] for s in strikes])

    def warp(r, f):
        i0, i1, js = r
        knots_f = sf[i0:i1 + 1]
        knots_s = [S[j]['a'] for j in js] + [S[js[-1]]['b']]
        f = np.asarray(f, float)
        out = np.empty_like(f)
        for q, ff in enumerate(f):
            if ff <= knots_f[0]:
                rate = (knots_s[1] - knots_s[0]) / (knots_f[1] - knots_f[0])
                out[q] = knots_s[0] + (ff - knots_f[0]) * rate
            elif ff >= knots_f[-1]:
                rate = (knots_s[-1] - knots_s[-2]) / (knots_f[-1] - knots_f[-2])
                out[q] = knots_s[-1] + (ff - knots_f[-1]) * rate
            else:
                b = min(np.searchsorted(knots_f, ff, side='right') - 1, len(knots_f) - 2)
                u = (ff - knots_f[b]) / (knots_f[b + 1] - knots_f[b])
                u = u - dwell * math.sin(2 * math.pi * u) / (2 * math.pi)
                out[q] = knots_s[b] + u * (knots_s[b + 1] - knots_s[b])
        return out

    L = np.empty((N, len(mc.CANON), 4)); P = np.empty((N, 3))
    cont = {s: np.zeros((N, 2), bool) for s in 'LR'}
    yaw, off = 0., np.zeros(2)
    prev = None
    for ri, r in enumerate(runs):
        m = G.clips[S[r[2][0]]['clip']]
        t = warp(r, F)
        Lr, Pr = m.sample(t)
        Pr = Pr.copy()
        Pr[:, 2] -= m.floor
        if prev is not None:
            fj = sf[r[0]]
            j = int(round(fj - f0))
            pm, pyaw, poff = prev
            tj = warp(r, np.array([fj]))[0]
            tp = warp(runs[ri - 1], np.array([fj]))[0]
            mid_n = _ankle(m, tj, strikes[r[0]][1])
            mid_p = _ankle(pm, tp, strikes[r[0]][1])
            h_n = float(np.interp(tj, np.arange(m.n), m.head))
            h_p = float(np.interp(tp, np.arange(pm.n), pm.head))
            yaw = pyaw + h_p - h_n
            mid_p_w = _rot2(pyaw, mid_p) + poff
            off = mid_p_w - _rot2(yaw, mid_n)
        q = rt.qyaw(yaw)
        Lr[:, 0] = rt.qmul(q, Lr[:, 0])
        Pr[:, :2] = _rot2(yaw, Pr[:, :2]) + off
        ti = np.clip(np.round(t).astype(int), 0, m.n - 1)
        cr = {s: np.stack([m.contacts[s][0][ti], m.contacts[s][1][ti]], 1) for s in 'LR'}
        if prev is None:
            L[:], P[:] = Lr, Pr
            for s in 'LR':
                cont[s][:] = cr[s]
        else:
            fj = sf[r[0]]
            w = _smoother(fj - XF, fj + XF, F)
            L = rt.qslerp(L, Lr, w[:, None])
            P = P + (Pr - P) * w[:, None]
            for s in 'LR':
                cont[s] = np.where((w >= .5)[:, None], cr[s], cont[s])
        prev = (m, yaw, off)
    return rt.qnorm(L), P, cont, runs


def _ankle(m, t, s):
    i = m.idx
    a = np.clip(t, 0, m.n - 1)
    i0 = int(np.floor(a)); i1 = min(i0 + 1, m.n - 1); u = a - i0
    X = m.X[i0] * (1 - u) + m.X[i1] * u
    return X[i[s + '_Ankle'], :2]


def _rot2(a, v):
    c, s = math.cos(a), math.sin(a)
    v = np.asarray(v, float)
    return np.stack([c * v[..., 0] - s * v[..., 1], s * v[..., 0] + c * v[..., 1]], -1)


def _smoother(e0, e1, x):
    u = np.clip((np.asarray(x, float) - e0) / max(e1 - e0, 1e-9), 0., 1.)
    return u * u * u * (u * (u * 6 - 15) + 10)


def onto_path(m, L, P, path, k, F, sigma=12):
    D, X = rt.fk(m, L, P)
    i = m.idx
    hip = .5 * (X[:, i['L_Hip'], :2] + X[:, i['R_Hip'], :2])
    S = np.stack([mc.smooth_lin(hip[:, 0], sigma), mc.smooth_lin(hip[:, 1], sigma)], 1)
    Sh = mc.smooth_lin(np.unwrap(rt.src_heading(m, D, X)), sigma)
    Txy, Th = path.at(F)
    Txy = Txy / k
    dyaw = Th - Sh
    L = L.copy(); P = P.copy()
    L[:, 0] = rt.qmul(rt.qyaw(dyaw), L[:, 0])
    for f in range(len(F)):
        P[f, :2] = _rot2(dyaw[f], P[f, :2] - S[f]) + Txy[f]
    return L, P


def stage_layer(L, h, sigma=10):
    s = stiffness(h)
    if s <= 0:
        return L
    L = L.copy()
    for jn, amp in STIFF.items():
        j = mc.CANON.index(jn)
        q = rt.qcontinuous(L[:, j].copy())
        qs = rt.qnorm(np.stack([mc.smooth_lin(q[:, c], sigma) for c in range(4)], 1))
        L[:, j] = rt.qslerp(q, qs, s * (1. - amp))
    return L


_fingers = {}


def to_reference(m, L, P, ref, head=None):
    D, X = rt.fk(m, L, P)
    N = len(L)
    ri = ref.idx
    ci = mc.CANON.index
    Dh = np.tile([1., 0., 0., 0.], (N, len(ref.names), 1))
    for n in BODY:
        q = D[:, ci(n)]
        if n in mc.SEG_REF:
            c = mc.SEG_REF[n]
            q = rt.qmul(q, rt.qarc(ref.J0[ri[c]] - ref.J0[ri[n]], mc.J0C[ci(c)] - mc.J0C[ci(n)]))
        Dh[:, ri[n]] = q
    _clean_head(Dh, ref, gait=head == 'gait', fps=m.fps)
    if ref.name not in _fingers:
        _fingers[ref.name] = {n: rt.qnorm(rt.qcontinuous(ref.L[:, j].copy()).mean(0))
                              for j, n in enumerate(ref.names) if n not in BODY}
    Lh = np.empty_like(Dh)
    for j, n in enumerate(ref.names):
        p = ref.parents[j]
        if n in BODY:
            Lh[:, j] = Dh[:, j] if p < 0 else rt.qmul(rt.qconj(Dh[:, p]), Dh[:, j])
        else:
            Lh[:, j] = _fingers[ref.name][n]
    kh = (mc.leg_length(_canon_view(ref.J0, ref)) + mc.leg_length(_canon_view(ref.J0, ref), 'R')) / \
         (mc.leg_length(mc.J0C) + mc.leg_length(mc.J0C, 'R'))
    hip = .5 * (X[:, ci('L_Hip')] + X[:, ci('R_Hip')]) * kh
    Ph = hip - rt.qrot(Dh[:, 0], .5 * (ref.J0[ri['L_Hip']] + ref.J0[ri['R_Hip']]) - ref.J0[0])
    return rt.qcontinuous(rt.qnorm(Lh)), Ph


def _qlog(q):
    q = q * np.where(q[..., :1] < 0, -1., 1.)
    a = 2 * np.arccos(np.clip(q[..., 0], -1., 1.))
    s = np.sqrt(np.maximum(1. - q[..., 0] ** 2, 1e-12))
    return q[..., 1:] / s[..., None] * a[..., None]


def _qexp(v):
    a = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.concatenate([np.cos(a / 2), v * np.where(a > 1e-9, np.sin(a / 2) / np.maximum(a, 1e-9), .5)], -1)


def _clean_head(Dh, ref, gait=False, fps=FPS):
    ri = ref.idx
    up = ref.J0[ri['Head']] - ref.J0[ri['Pelvis']]
    up /= np.linalg.norm(up)
    left = ref.J0[ri['L_Hip']] - ref.J0[ri['R_Hip']]
    left -= up * left.dot(up)
    left /= np.linalg.norm(left)
    fwd = np.cross(left, up)
    ch = Dh[:, ri['Spine3']]
    v = np.degrees(_qlog(rt.qmul(rt.qconj(ch), Dh[:, ri['Head']])))
    turn, nod, tilt = v @ up, v @ left, v @ fwd
    turn = turn - np.median(turn)
    tilt = tilt - np.median(tilt)
    if gait:
        r = max(1, int(round(.25 * fps)))
        turn, tilt = turn - mc.smooth_lin(turn, r), tilt - mc.smooth_lin(tilt, r)
        nod = nod - mc.smooth_lin(nod, r) + np.median(nod)
    soft = lambda x, lo, hi: np.where(x > 0, hi * np.tanh(x / hi), lo * np.tanh(x / lo))
    turn, nod, tilt = soft(turn, 60., 60.), soft(nod, 25., 35.), soft(tilt, 10., 10.)
    v2 = np.radians(turn[:, None] * up + nod[:, None] * left + tilt[:, None] * fwd)
    Dh[:, ri['Neck']] = rt.qmul(ch, _qexp(.45 * v2))
    Dh[:, ri['Head']] = rt.qmul(ch, _qexp(v2))


def _canon_view(J0, m):
    return np.array([J0[m.idx[n]] if n in m.idx else np.zeros(3) for n in mc.CANON])


def canon_leg():
    return .5 * (mc.leg_length(mc.J0C) + mc.leg_length(mc.J0C, 'R'))


def synth(spec, action, target_leg, ref=None, report=None):
    rep = {} if report is None else report
    f0, f1 = spec['frames']
    strikes = strike_list(spec['strikes'])
    M = 24
    oth = {'L': 'R', 'R': 'L'}
    if not spec.get('start'):
        d = strikes[1][0] - strikes[0][0]
        while strikes[0][0] > f0 - M:
            strikes.insert(0, (strikes[0][0] - d, oth[strikes[0][1]]))
    if not spec.get('stop'):
        d = strikes[-1][0] - strikes[-2][0]
        while strikes[-1][0] < f1 + M:
            strikes.append((strikes[-1][0] + d, oth[strikes[-1][1]]))
    h = spec.get('h', action.get('h', 1.))
    clips = spec.get('clips') or STYLES[spec.get('style', 'walk')]
    G = Graph(clips)
    k = target_leg / canon_leg()
    F = np.arange(f0 - M, f1 + M + 1, dtype=float)
    path = Path(spec.get('path_xy') or action['path_xy'], spec.get('heading'), F)
    choice = choose(G, strikes, path, k, bool(spec.get('start')), bool(spec.get('stop')), rep, warp=spec.get('warp'),
                    stride_w=spec.get('stride_weight', 6.), repeat=spec.get('repeat'))
    dwell = spec.get('dwell', .2 * stiffness(h))
    L, P, cont, runs = assemble(G, strikes, choice, F[0], F[-1], dwell)
    m0 = G.clips[G.steps[choice[0]]['clip']]
    L = stage_layer(L, h)
    L, P = onto_path(m0, L, P, path, k, F)
    sl = slice(M, M + f1 - f0 + 1)
    L, P = L[sl], P[sl]
    cont = {s: c[sl].copy() for s, c in cont.items()}
    for f, s in strikes:
        i = int(round(f - f0))
        j = i
        while 0 <= j < len(cont[s]) and j < i + 8 and not cont[s][j].any():
            j += 1
        if 0 <= i < len(cont[s]) and j < len(cont[s]) and cont[s][j].any():
            cont[s][i:j, 0] = True
    if spec.get('ballistic'):
        both = cont['L'].any(1) | cont['R'].any(1)
        for a, e in rt._runs(~both):
            if a == 0 or e >= len(P):
                continue
            T = (e - a + 1) / FPS
            t = (np.arange(a, e) - (a - 1)) / FPS
            u = t / T
            P[a:e, 2] = P[a - 1, 2] + (P[e, 2] - P[a - 1, 2]) * u + .5 * 9.81 / k * t * (T - t)
    rep.update(dict(frames=[f0, f1], h=h, stiffness=round(stiffness(h), 3), dwell=round(dwell, 3), k=round(k, 4),
                    runs=[[int(strikes[r[0]][0]), int(strikes[r[1]][0]), G.steps[r[2][0]]['clip']] for r in runs],
                    sources=sorted({G.steps[j]['clip'].replace(':m', '') for j in choice})))
    if ref is None:
        out = rt.Motion(list(mc.CANON), m0.parents, mc.J0C.copy(), L, P, FPS, 'loco')
    else:
        Lh, Ph = to_reference(m0, L, P, ref, head=spec.get('head'))
        out = rt.Motion(ref.names, ref.parents, ref.J0, Lh, Ph, FPS, 'loco')
    out.contacts = cont
    out.loco = rep
    return out


def main():
    argv = sys.argv[1:]
    if argv[0] == 'test':
        import motion_build as mb
        spec = json.load(open(argv[1]))
        a = next(x for x in spec['actions'] if x['name'] == argv[2])
        mb.load_staging(a)
        locos = [s['loco'] for s in a['segments'] if 'loco' in s]
        for lo in locos:
            rep = {}
            m = synth(lo, a, .868, report=rep)
            print(json.dumps({k: v for k, v in rep.items() if k != 'steps'}))
            for s in rep['steps']:
                print('  ', s)


if __name__ == '__main__':
    main()
