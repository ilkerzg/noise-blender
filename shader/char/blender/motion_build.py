import json, math, os, sys
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retarget as rt
import motion_track as mt
import motion_preview as mp

CHAR = os.path.normpath(os.path.join(HERE, '..'))
RAW = os.path.join(CHAR, 'motion', 'raw')
R_ = math.radians
_cache = {}
STIFF_JOINTS = ['Spine1', 'Spine2', 'Spine3', 'Neck', 'Head', 'L_Collar', 'R_Collar', 'L_Shoulder', 'R_Shoulder',
                'L_Elbow', 'R_Elbow', 'L_Wrist', 'R_Wrist']


def clip(cid):
    if cid not in _cache:
        if cid.endswith(':m'):
            m = clip(cid[:-2])
            sw = lambda n: ('R_' + n[2:] if n.startswith('L_') else 'L_' + n[2:]) if n[:2] in ('L_', 'R_') else n
            pair = [m.idx[sw(n)] for n in m.names]
            _cache[cid] = rt.Motion(m.names, m.parents, m.J0, m.L[:, pair] * np.array([1., 1., -1., -1.]),
                                    m.P * np.array([-1., 1., 1.]), m.fps, m.name + ':m')
        elif cid.startswith('mocap:'):
            import motion_mocap, motion_loco
            mm = motion_mocap.load(cid[6:])
            ref = clip(REF)
            P = mm.P.copy()
            P[:, 2] -= mm.floor
            Lh, Ph = motion_loco.to_reference(mm, mm.L, P, ref)
            _cache[cid] = rt.Motion(ref.names, ref.parents, ref.J0, Lh, Ph, mm.fps, cid)
        else:
            _cache[cid] = rt.load_smplh(os.path.join(RAW, cid + '.fbx'))
    return _cache[cid]


def load_staging(a):
    st = a.get('staging')
    if not st:
        return
    js = json.load(open(os.path.expanduser(st['file'])))
    sh = js['shots'][st.get('shot', a['name'])] if 'shots' in js else js
    pk = sorted((int(k), v) for k, v in sh.get('path_xyz_dyaw', {}).items())
    if not pk and isinstance(sh.get('local'), list):
        loc = sh['local']
        pk = [(int(e['f']), [-e['right_m'], -e['fwd_m'], e['dz_m'], e.get('turn', 0.)]) for e in loc]
        if st.get('ground', True) and 'ground' not in a:
            prof = sorted({round(e['fwd_m'], 4): e['dz_m'] for e in loc}.items())
            a['ground'] = [[d, z] for d, z in prof]
    if not pk and sh.get('path_local'):
        pk = [(int(e['f']), list(e['pos']) + [e.get('yaw', 0.)]) for e in sh['path_local']]
    if pk and 'path_xy' not in a and st.get('path', True):
        a['path_xy'] = [[f, v[0], v[1]] for f, v in pk]
    if pk and 'yaw_add' not in a and st.get('yaw', True) and any(abs(v[3]) > 1e-4 for f, v in pk):
        a['yaw_add'] = [[f, math.degrees(v[3])] for f, v in pk]
    if isinstance(sh.get('ground'), dict) and 'z' in sh['ground'] and st.get('ground', True):
        a['ground'] = {'grid': sh['ground']}


def grid_ground(g):
    gx, gy, gz = np.array(g['x'], float), np.array(g['y'], float), np.array(g['z'], float)
    if gz.shape != (len(gy), len(gx)):
        gz = gz.reshape(len(gy), len(gx)) if gz.size == len(gx) * len(gy) else gz.T
    def f(xy):
        x = np.clip(xy[:, 0], gx[0], gx[-1]); y = np.clip(xy[:, 1], gy[0], gy[-1])
        i = np.clip(np.searchsorted(gx, x) - 1, 0, len(gx) - 2); j = np.clip(np.searchsorted(gy, y) - 1, 0, len(gy) - 2)
        u = (x - gx[i]) / (gx[i + 1] - gx[i]); v = (y - gy[j]) / (gy[j + 1] - gy[j])
        return ((1 - u) * (1 - v) * gz[j, i] + u * (1 - v) * gz[j, i + 1] + (1 - u) * v * gz[j + 1, i] + u * v * gz[j + 1, i + 1])
    return f


REF = 'd1-walk-d-s8'


def target_leg(arm):
    R = rt.Rig(arm)
    return float(np.mean([np.linalg.norm(R.H0[R.bi['lowerleg01.' + s]] - R.H0[R.bi['upperleg01.' + s]]) +
                          np.linalg.norm(R.H0[R.bi['foot.' + s]] - R.H0[R.bi['lowerleg01.' + s]]) for s in 'LR']))


def pin_measured(a, R, Rw, Hw, F, twos):
    import motion_polish
    for s in 'LR':
        cut = [(fa, fb) for fa, fb, sides in a.get('free', []) if s in sides]
        wins, lo = [], F[0]
        for ca, cb in sorted(cut):
            if ca - 1 > lo:
                wins.append((lo, ca - 1))
            lo = max(lo, cb + 1)
        if lo < F[-1]:
            wins.append((lo, F[-1]))
        for wa, wb in wins:
            fr = (wa + 12 if wa > F[0] else wa, wb - 12 if wb < F[-1] else wb)
            for it in range(2):
                motion_polish.pin_feet(R, Rw, Hw, F, frames=fr, sides=s, v_max=.02, z_tol=.045, twos=twos)


SEAT_BONES = ('root', 'pelvis.L', 'pelvis.R', 'upperleg01.L', 'upperleg01.R', 'upperleg02.L', 'upperleg02.R')


def seat_points(R, n_max=4000):
    arm = R.arm
    inv = arm.matrix_world.inverted()
    hz = max(R.H0[R.bi['upperleg01.L'], 2], R.H0[R.bi['upperleg01.R'], 2])
    seat = {R.bi[b] for b in SEAT_BONES}
    P, B, W = [], [], []
    for o in arm.children:
        if o.type != 'MESH' or o.name not in ('pants', 'body'):
            continue
        mw = inv @ o.matrix_world
        gi = {g.index: R.bi.get(g.name) for g in o.vertex_groups}
        for v in o.data.vertices:
            ws = sorted(((g.weight, gi.get(g.group)) for g in v.groups if gi.get(g.group) is not None and g.weight > 0),
                        reverse=True)[:4]
            tot = sum(w for w, _ in ws)
            if tot <= 0 or sum(w for w, b in ws if b in seat) < .5 * tot:
                continue
            co = mw @ v.co
            if co.z > hz + .02:
                continue
            ws += [(0., ws[0][1])] * (4 - len(ws))
            P.append(tuple(co)); B.append([b for _, b in ws]); W.append([w / tot for w, _ in ws])
    P, B, W = np.array(P), np.array(B, int), np.array(W)
    if len(P) > n_max:
        k = np.linspace(0, len(P) - 1, n_max).astype(int)
        P, B, W = P[k], B[k], W[k]
    return P, B, W


def seat_low(R, Rw, Hw, pts):
    P, B, W = pts
    X = np.zeros((len(Rw), len(P), 3))
    for j in range(4):
        q = rt.qmul(Rw[:, B[:, j]], rt.qconj(R.R0[B[:, j]])[None])
        X += W[None, :, j, None] * (Hw[:, B[:, j]] + rt.qrot(q, (P - R.H0[B[:, j]])[None]))
    k = np.argmin(X[:, :, 2], 1)
    return X[np.arange(len(X)), k]


def seat(spec, R, Rw, Hw, F, ground):
    gf = ground if callable(ground) else (lambda xy, g0=float(ground): np.full(len(xy), g0))
    w = np.clip(mt.curve([tuple(k) for k in spec['w']])(F), 0., 1.)
    pts = seat_points(R)
    ank = {s: Hw[:, R.bi['foot.' + s]].copy() for s in 'LR'}
    tot = np.zeros(len(F))
    for it in range(3):
        low = seat_low(R, Rw, Hw, pts)
        dz = w * (gf(low[:, :2]) - spec.get('sink', .01) - low[:, 2])
        Hw[:, :, 2] += dz[:, None]
        tot += dz
        for s in 'LR':
            R._leg_ik(Rw, Hw, s, ank[s])
    low2 = seat_low(R, Rw, Hw, pts)
    on = w > .99
    gap = (low2[:, 2] - gf(low2[:, :2]))[on]
    miss = max(float(np.linalg.norm(Hw[:, R.bi['foot.' + s]] - ank[s], axis=1).max()) for s in 'LR')
    import motion_polish
    lift_hand = {}
    for s in 'LR':
        hb = [R.bi[n] for n in R.names if n.endswith('.' + s) and n.split('-')[0] in
              ('wrist', 'metacarpal1', 'metacarpal2', 'metacarpal3', 'metacarpal4', 'finger1', 'finger2', 'finger3',
               'finger4', 'finger5')]
        hz = Hw[:, hb, 2].min(1) - gf(Hw[:, R.bi['wrist.' + s], :2]) - .012
        d = np.maximum(-hz, 0.)
        d = np.maximum(rt._smooth(np.maximum.reduce([np.roll(d, k) for k in range(-3, 4)]), 2), d)
        if d.max() > 1e-4:
            A = Hw[:, R.bi['wrist.' + s]].copy()
            A[:, 2] += d
            motion_polish.arm_ik(R, Rw, Hw, s, A)
            R.fk_pos(Rw, Hw, Hw[:, R.bi['root']].copy())
        lift_hand[s] = round(float(d.max()), 3)
    return {'points': len(pts[0]), 'dz_min': float(tot.min()), 'dz_max': float(tot.max()),
            'gap_mm': [round(float(gap.min()) * 1000, 1), round(float(gap.max()) * 1000, 1)] if len(gap) else None,
            'feet_miss_m': miss, 'hand_lift_m': lift_hand}


def upright(spec, R, Rw, Hw, F):
    kmax = math.radians(spec.get('knee', 8.))
    reach = spec.get('reach', .995)
    w = np.zeros(len(F))
    for fa, fb in spec['frames']:
        w = np.maximum(w, mt.smoother(fa - 8, fa, F) * (1. - mt.smoother(fb, fb + 8, F)))
    ank, lim = {}, {}
    for s in 'LR':
        hi, ki, fi = (R.bi[n + '.' + s] for n in ('upperleg01', 'lowerleg01', 'foot'))
        l1, l2 = np.linalg.norm(R.H0[ki] - R.H0[hi]), np.linalg.norm(R.H0[fi] - R.H0[ki])
        ank[s] = Hw[:, fi].copy()
        v = Hw[:, hi] - ank[s]
        dxy2 = np.sum(v[:, :2] ** 2, 1)
        dk = math.sqrt(l1 * l1 + l2 * l2 + 2 * l1 * l2 * math.cos(kmax))
        lim[s] = (np.sqrt(np.maximum(dk * dk - dxy2, 0.)) - v[:, 2],
                  np.sqrt(np.maximum((reach * (l1 + l2)) ** 2 - dxy2, 0.)) - v[:, 2])
    lower = ank['L'][:, 2] < ank['R'][:, 2]
    want = np.where(lower, lim['L'][0], lim['R'][0])
    cap = np.minimum(lim['L'][1], lim['R'][1])
    lift = np.clip(np.minimum(want, cap), 0., None)
    lift = np.minimum(rt._smooth(lift, 4), cap)
    lift = np.clip(rt._smooth(np.clip(lift, 0., None), 2), 0., None) * w
    lift = np.minimum(lift, np.clip(cap, 0., None))
    Hw[:, :, 2] += lift[:, None]
    for s in 'LR':
        R._leg_ik(Rw, Hw, s, ank[s])
    return float(lift.max())


LOOK_NECK = (('neck01', .3), ('neck02', .3), ('neck03', .2), ('head', .2))


def head_look(spec, R, Rw, Hw, F):
    keys = spec['keys']
    T = np.stack([mt.curve([(k[0], k[i]) for k in keys])(F) for i in (1, 2, 3)], 1)
    w = np.clip(mt.curve([tuple(k) for k in spec['w']])(F), 0., 1.)
    kr = float(spec.get('keep_roll', .25))
    hi = R.bi['head']
    nz = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
    qh = rt.qmul(Rw[:, hi], rt.qconj(R.R0[hi]))
    fwd = rt.qrot(qh, np.array([0., -1., 0.]))
    up = rt.qrot(qh, np.array([0., 0., 1.]))
    eye = Hw[:, hi] + rt.qrot(qh, np.array([0., -.09, .07]))
    d = nz(T - eye)
    z = np.array([0., 0., 1.])
    ut = z + kr * (up - z)
    ut = nz(ut - np.sum(ut * d, 1, keepdims=True) * d)
    q1 = rt.qarc(fwd, d)
    u1 = rt.qrot(q1, up)
    ang = np.arctan2(np.sum(np.cross(u1, ut) * d, 1), np.sum(u1 * ut, 1))
    q2 = np.concatenate([np.cos(ang / 2)[:, None], d * np.sin(ang / 2)[:, None]], 1)
    I = np.tile([1., 0., 0., 0.], (len(F), 1))
    qt = rt.qslerp(I, rt.qmul(q2, q1), w)
    sp = float(spec.get('spine', .6))
    chain = [(b, sp / 3) for b in ('spine03', 'spine02', 'spine01')] + [(b, (1 - sp) * k) for b, k in LOOK_NECK]
    for name, frac in chain:
        j = R.bi[name]
        qj = rt.qslerp(I, qt, frac)
        piv = Hw[:, j].copy()
        for i in [j] + [i for i in range(len(R.names)) if R._below(i, j)]:
            Rw[:, i] = rt.qmul(qj, Rw[:, i])
            Hw[:, i] = piv + rt.qrot(qj, Hw[:, i] - piv)
    qh2 = rt.qmul(Rw[:, hi], rt.qconj(R.R0[hi]))
    err = np.degrees(np.arccos(np.clip(np.sum(rt.qrot(qh2, np.array([0., -1., 0.])) * d, 1), -1, 1)))
    on = w > .99
    turn = np.degrees(2 * np.arccos(np.clip(np.abs(qt[:, 0]), 0, 1)))
    return {'turn_deg_max': float(turn.max()), 'aim_err_deg_max': float(err[on].max()) if on.any() else None}


def build_action(arm, a, report):
    load_staging(a)
    f0, f1 = a['frames']
    n_loop = int(a.get('loop') or 0)
    f1 += n_loop
    if a.get('path') and not a.get('path_xy'):
        a['path_xy'] = [[k[0], 0., -k[1]] for k in a['path']]
    segs = []
    for s in a['segments']:
        if 'loco' in s:
            import motion_loco
            rep = {}
            ml = motion_loco.synth(s['loco'], a, target_leg(arm), ref=clip(s['loco'].get('ref', REF)), report=rep)
            seg = mt.Seg(ml, [(s['loco']['frames'][0], 0.)], blend=tuple(s['blend']) if s.get('blend') else None,
                         name='loco')
            seg.absolute = True
            report.setdefault('loco', []).append(rep)
            segs.append(seg)
            continue
        segs.append(mt.Seg(clip(s['clip']), [tuple(k) for k in s['keys']],
                           blend=tuple(s['blend']) if s.get('blend') else None, name=s['clip']))
    layers = [mt.Layer(clip(l['clip']), [tuple(k) for k in l['keys']], ref=l.get('ref', 0.),
                       weight=[tuple(w) for w in l['weight']], joints=l.get('joints'), root=l.get('root', False),
                       replace=bool(l.get('replace')))
              for l in a.get('layers', [])]
    tweaks = [mt.Tweak(t['joints'], t['axis'], [(k[0], R_(k[1])) for k in t['deg']], pre=bool(t.get('pre')))
              for t in a.get('tweaks', [])]
    m = segs[0].m
    perf = mt.Performance(f0, f1, segs, layers, tweaks)
    L, P = perf.sample()
    W = perf.weights()
    wf = 1. - sum(W[k] for k, s in enumerate(segs) if getattr(s, 'absolute', False)) if \
        any(getattr(s, 'absolute', False) for s in segs) else None
    if wf is None:
        L, P = mt.normalize(m, L, P)
        if a.get('straighten'):
            L, P = mt.straighten(m, L, P, window=a['straighten'])
    if a.get('stiff'):
        st = a['stiff']
        Fq = np.arange(f0, f1 + 1, dtype=float)
        k = mt.curve([tuple(x) for x in st['k']])(Fq) if isinstance(st['k'], list) else np.full(len(Fq), float(st['k']))
        if wf is not None:
            k = k * wf
        for jn in st.get('joints', STIFF_JOINTS):
            j = m.idx[jn]
            q = rt.qcontinuous(L[:, j].copy())
            qs = rt.qnorm(np.stack([rt._smooth(q[:, c], st.get('window', 6)) for c in range(4)], 1))
            L[:, j] = rt.qslerp(q, qs, k)
    if a.get('face_path') and a.get('path_xy') and wf is None:
        pk = np.array(a['path_xy'], float)
        Fq = np.arange(f0, f1 + 1, dtype=float)
        px, py = np.interp(Fq, pk[:, 0], pk[:, 1]), np.interp(Fq, pk[:, 0], pk[:, 2])
        dx, dy = np.gradient(rt._smooth(px, 12)), np.gradient(rt._smooth(py, 12))
        sp = np.hypot(dx, dy)
        h = np.degrees(np.unwrap(np.arctan2(dx, -dy)))
        h = np.where(sp > 1e-4, h, np.nan)
        idx = np.arange(len(h)); ok = ~np.isnan(h)
        h = np.interp(idx, idx[ok], h[ok]) if ok.any() else np.zeros(len(h))
        a['yaw_add'] = [[float(f), float(v)] for f, v in zip(Fq[::4], h[::4])] if not a.get('yaw_add') else a['yaw_add']
    if a.get('yaw_add'):
        yk = np.array(a['yaw_add'], float)
        yc = np.radians(mt.curve([tuple(k) for k in yk])(np.arange(f0, f1 + 1, dtype=float)))
        if wf is not None:
            yc = yc * wf
        Dq, Xq = rt.fk(m, L, P)
        piv = mt.hips_xy(m, Xq)
        for i in range(len(L)):
            L[i:i + 1], P[i:i + 1] = rt.transform_root(L[i:i + 1], P[i:i + 1], yc[i], pivot=piv[i])
    if a.get('turn') is not None and wf is None:
        L, P, turn = mt.fit_turn(m, L, P, R_(a['turn']))
        report['turn'] = turn
    D, X = rt.fk(m, L, P)
    R = rt.Retargeter(arm, m)
    Rw, Hw = R.solve(D, X)
    N = len(L)
    F = np.arange(f0, f1 + 1, dtype=float)
    wp = np.ones(N) if wf is None else wf
    if a.get('path_xy'):
        pk = np.array(a['path_xy'], float)
        tx, ty = np.interp(F, pk[:, 0], pk[:, 1]), np.interp(F, pk[:, 0], pk[:, 2])
        ft = .5 * (Hw[:, R.bi['foot.L'], :2] + Hw[:, R.bi['foot.R'], :2])
        sm = np.stack([rt._smooth(ft[:, 0], 12), rt._smooth(ft[:, 1], 12)], 1)
        Hw[:, :, 0] += ((tx - sm[:, 0]) * wp)[:, None]
        Hw[:, :, 1] += ((ty - sm[:, 1]) * wp)[:, None]
    if a.get('inplace'):
        hip = .5 * (Hw[:, R.bi['upperleg01.L'], :2] + Hw[:, R.bi['upperleg01.R'], :2])
        sm = np.stack([rt._smooth(hip[:, 0], 12), rt._smooth(hip[:, 1], 12)], 1)
        Hw[:, :, :2] -= (sm - sm[0])[:, None, :]
    g = a.get('ground', 0.)
    if isinstance(g, dict):
        ground = grid_ground(g['grid'])
    elif isinstance(g, list):
        gk = np.array(g, float)
        ground = lambda xy: np.interp(-xy[:, 1], gk[:, 0], gk[:, 1])
    else:
        ground = float(g)
    if a.get('airborne'):
        report['airborne'] = True
    else:
        free = None
        if a.get('free'):
            free = {s: np.zeros(N, bool) for s in 'LR'}
            for fa, fb, sides in a['free']:
                for s in sides:
                    free[s][(F >= fa) & (F <= fb)] = True
        known = None
        if wf is not None:
            import motion_polish
            known = {s: (np.zeros(N, bool), np.zeros(N, bool)) for s in 'LR'}
            for k, sg in enumerate(segs):
                if not getattr(sg, 'absolute', False):
                    continue
                idx = np.round(F - sg.keys[0][0]).astype(int)
                ok = (W[k] > .5) & (idx >= 0) & (idx < sg.m.n)
                for s in 'LR':
                    pl = sg.m.contacts[s][:, 0] | sg.m.contacts[s][:, 1]
                    known[s][0][ok] = pl[idx[ok]]
                    known[s][1][ok] = True
            for s in 'LR':
                still, _ = motion_polish.foot_contacts(R, Rw, Hw, s, v_max=.015, z_tol=.04)
                known[s][0][:] |= still & known[s][1]
        hold = None
        if a.get('off_ground'):
            hold = np.zeros(N, bool)
            for fa, fb in a['off_ground']:
                hold[(F >= fa) & (F <= fb)] = True
        R.lock_feet(Rw, Hw, ground=ground, sink=a.get('sink', 0.), floor_mode=a.get('floor', 'track'), free=free,
                    known=known, hold=hold, v_off=a.get('v_off', .06), z_in=a.get('z_in', .012), z_off=a.get('z_off', .03),
                    report=report)
        if wf is not None or a.get('pin'):
            pin_measured(a, R, Rw, Hw, F, False)
        for fa, fb, sd in a.get('plant', []):
            fi = R.bi['foot.' + sd]
            i0 = int(np.argmin(np.abs(F - fa)))
            w = mt.smoother(fa - 4, fa, F) * (1. - mt.smoother(fb, fb + 4, F))
            tgt = Hw[:, fi] + (Hw[i0, fi] - Hw[:, fi]) * w[:, None]
            sub = [fi] + [i for i in range(len(R.names)) if R._below(i, fi)]
            Rw[:, sub] = rt.qslerp(Rw[:, sub], np.broadcast_to(Rw[i0, sub], Rw[:, sub].shape), w[:, None])
            R._leg_ik(Rw, Hw, sd, tgt)
        if a.get('plant') and (wf is not None or a.get('pin')):
            pin_measured(a, R, Rw, Hw, F, False)
    if a.get('upright'):
        report['upright_lift_m'] = upright(a['upright'], R, Rw, Hw, F)
    if a.get('root_offset'):
        ro = np.array(a['root_offset'], float)
        for c in range(3):
            Hw[:, :, c] += mt.curve([(k[0], k[c + 1]) for k in ro])(F)[:, None]
    if a.get('hips_offset'):
        ho = np.array(a['hips_offset'], float)
        ank = {s: Hw[:, R.bi['foot.' + s]].copy() for s in 'LR'}
        for c in range(3):
            Hw[:, :, c] += mt.curve([(k[0], k[c + 1]) for k in ho])(F)[:, None]
        for s in 'LR':
            R._leg_ik(Rw, Hw, s, ank[s])
    if a.get('root_z'):
        dz = mt.curve([tuple(k) for k in a['root_z']])(F)
        Hw[:, :, 2] += dz[:, None]
        report['root_z_max'] = float(dz.max())
    for sd in 'LR':
        fts = [t for t in a.get('foot_targets', []) if t['side'] == sd]
        if not fts:
            continue
        fi = R.bi['foot.' + sd]
        tgt = Hw[:, fi].copy()
        for t in fts:
            k0, k1, k2, k3 = t['keys']
            w = mt.smoother(k0, k1, F) * (1. - mt.smoother(k2, k3, F))
            tgt += (np.asarray(t['at'], float)[None] - tgt) * w[:, None]
        R._leg_ik(Rw, Hw, sd, tgt)
    for sd, keys in a.get('knee_swing', {}).items():
        th = np.radians(mt.curve([tuple(k) for k in keys])(F))
        hi, ki, fi = (R.bi[x + '.' + sd] for x in ('upperleg01', 'lowerleg01', 'foot'))
        H, K, A = Hw[:, hi], Hw[:, ki], Hw[:, fi]
        u = (A - H) / np.maximum(np.linalg.norm(A - H, axis=1, keepdims=True), 1e-9)
        p = (K - H) - np.sum((K - H) * u, 1, keepdims=True) * u
        lat = Hw[:, R.bi['upperleg01.L']] - Hw[:, R.bi['upperleg01.R']]
        side = -1. if sd == 'L' else 1.
        phi = side * th * np.sign(np.sum(np.cross(u, p) * lat, 1))
        q = np.concatenate([np.cos(phi / 2)[:, None], u * np.sin(phi / 2)[:, None]], 1)
        for b in ('upperleg01', 'upperleg02', 'lowerleg01', 'lowerleg02'):
            Rw[:, R.bi[b + '.' + sd]] = rt.qmul(q, Rw[:, R.bi[b + '.' + sd]])
        R.fk_pos(Rw, Hw, Hw[:, R.bi['root']].copy())
        report.setdefault('knee_swing_deg_max', {})[sd] = float(np.degrees(np.abs(th)).max())
    for fa, fb, sd, clr in a.get('knee_floor', []):
        gf = ground if callable(ground) else (lambda xy, g0=float(ground): np.full(len(xy), g0))
        ki, fi = R.bi['lowerleg01.' + sd], R.bi['foot.' + sd]
        oth = 'R' if sd == 'L' else 'L'
        sel = (F >= fa) & (F <= fb)
        lift = np.where(sel, np.maximum(clr + gf(Hw[:, ki, :2]) - Hw[:, ki, 2], 0.), 0.)
        lift = np.maximum(rt._smooth(np.maximum.reduce([np.roll(lift, k) for k in (-2, -1, 0, 1, 2)]), 2), lift)
        keep = Hw[:, R.bi['foot.' + oth]].copy()
        Hw[:, :, 2] += lift[:, None]
        R._leg_ik(Rw, Hw, oth, keep)
        l2 = np.linalg.norm(R.H0[fi] - R.H0[ki])
        sub = [i for i in range(len(R.names)) if i == ki or R._below(i, ki)]
        for f in np.nonzero(lift > 1e-4)[0]:
            K = Hw[f, ki]
            v = Hw[f, fi] - K
            h = v[:2] / max(np.linalg.norm(v[:2]), 1e-6)
            dz = np.clip(gf(Hw[f:f + 1, fi, :2])[0] + .07 - K[2], -l2, 0.)
            t = np.array([*(h * np.sqrt(max(l2 ** 2 - dz ** 2, 0.))), dz])
            if v[2] <= dz:
                continue
            q = rt.qarc(v[None], t[None])[0]
            for i in sub:
                Rw[f, i] = rt.qmul(q, Rw[f, i])
                Hw[f, i] = K + rt.qrot(q, Hw[f, i] - K)
        report['knee_lift_max'] = float(lift.max())
    if a.get('head_look'):
        report['head_look'] = head_look(a['head_look'], R, Rw, Hw, F)
    if a.get('seat'):
        report['seat'] = seat(a['seat'], R, Rw, Hw, F, ground)
    if a.get('step_cycle'):
        sc = a['step_cycle']
        tr = float(sc['travel'])
        n = N - n_loop
        ri = R.bi['root']
        y = Hw[:, ri, 1] - Hw[0, ri, 1]
        prog = np.clip(y / (y[n] if abs(y[n]) > 1e-6 else 1.), 0., 1.)
        prog = np.maximum.accumulate(prog)
        dx = -(Hw[:, ri, 0] - Hw[0, ri, 0])
        dy = -tr * prog - y
        Hw[:, :, 0] += dx[:, None]
        Hw[:, :, 1] += dy[:, None]
        Fr = np.arange(N, dtype=float)
        for sd, (lift, land) in sc['feet'].items():
            fi = R.bi['foot.' + sd]
            p0 = Hw[0, fi, :2].copy()
            u = mt.smoother(lift, land, Fr)
            tgt = Hw[:, fi].copy()
            tgt[:, 0] = p0[0]
            tgt[:, 1] = p0[1] - tr * u
            R._leg_ik(Rw, Hw, sd, tgt)
        report['cycle_travel'] = [float(Hw[n, ri, 0] - Hw[0, ri, 0]), float(Hw[n, ri, 1] - Hw[0, ri, 1])]
        Rw, Hw, N = Rw[:n].copy(), Hw[:n].copy(), n
        k = max(2, n // 3)
        w = mt.smoother(n - k - 1, n, np.arange(n))
        legs = [i for i, nm in enumerate(R.names) if nm.startswith(('upperleg', 'lowerleg', 'foot.', 'toe'))]
        upper = [i for i in range(len(R.names)) if i not in legs and i != ri]
        for i in range(n - k, n):
            Rw[i, upper] = rt.qslerp(Rw[i, upper], Rw[0, upper], w[i] * .85)
        R.fk_pos(Rw, Hw, Hw[:, ri].copy())
        report['loop_travel'] = [0., -tr]
        n_loop = 0
    if n_loop:
        Nm = N - n_loop
        ri = R.bi['root']
        d = Hw[Nm, ri] - Hw[0, ri]
        d[2] = 0.
        w = mt.smoother(-1, n_loop, np.arange(n_loop))
        for i in range(n_loop):
            Rw[i] = rt.qslerp(Rw[Nm + i], Rw[i], w[i])
            Hw[i] = (Hw[Nm + i] - d) + (Hw[i] - (Hw[Nm + i] - d)) * w[i]
        Rw, Hw, N = Rw[:Nm].copy(), Hw[:Nm].copy(), Nm
        report['loop_travel'] = [float(d[0]), float(d[1])]
    if a.get('mirror'):
        Rw, Hw = R.mirror(Rw, Hw)
        report['mirrored'] = True
    twos = a.get('twos', a.get('q', 1.) < .5)
    if twos:
        for i in range(1, N, 2):
            Rw[i], Hw[i] = Rw[i - 1], Hw[i - 1]
        if wf is not None and not a.get('airborne'):
            pin_measured(a, R, Rw, Hw, F, True)
            for i in range(1, N, 2):
                Rw[i], Hw[i] = Rw[i - 1], Hw[i - 1]
    act = R.bake(Rw, Hw, a['name'], frame0=f0)
    if twos:
        for fc in rt._action_fcurves(act):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
    gf = ground if callable(ground) else (lambda xy: np.full(len(xy), float(ground)))
    for sd in 'LR':
        cp, lz = R.contact_point(Rw, Hw, sd)
        near = (lz - gf(cp[:, :2]) + a.get('sink', 0.)) < .005
        sl = np.linalg.norm(R.slide(Rw, Hw, sd), axis=1)
        report['skate_mm_' + sd] = round(float(sl[near].sum() * 1000), 1)
    report['beats'] = mt.beat_table(m, L[:N], P[:N], f0, step=12)
    return act, R, Rw, Hw


def publish_file(arm, actions, fname, metas):
    lib = mt.LIB
    os.makedirs(lib, exist_ok=True)
    for act, meta in zip(actions, metas):
        act.use_fake_user = True
        for k, v in meta.items():
            act[k] = json.dumps(v) if isinstance(v, (dict, list)) else v
    keep = arm.name
    arm.name = 'noise_rig'
    arm.animation_data.action = actions[0]
    bpy.data.libraries.write(os.path.join(lib, fname + '.blend'), set(actions) | {arm}, fake_user=True, compress=True)
    arm.name = keep
    out = {'file': fname + '.blend', 'actions': {}}
    for act, meta in zip(actions, metas):
        fr = act.frame_range
        out['actions'][act.name] = dict(meta, frames=[int(fr[0]), int(fr[1])])
    json.dump(out, open(os.path.join(lib, fname + '.json'), 'w'), indent=1)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    specs = [p for p in argv if p.endswith('.json')]
    rig = opt('--rig') or rt.character_rig(CHAR)
    if opt('--lib'):
        import motion_polish
        mt.LIB = motion_polish.LIB = opt('--lib')
        motion_polish.BASE = os.path.join(opt('--lib'), 'base')
    built = []
    for sp in specs:
        spec = json.load(open(sp))
        bpy.ops.wm.open_mainfile(filepath=rig)
        arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
        acts, metas = [], []
        for a in spec['actions']:
            rep = {}
            act, R, Rw, Hw = build_action(arm, a, rep)
            meta = dict(a.get('meta', {}), q=a.get('q'), h=a.get('h'),
                        sources=sorted({s['clip'] for s in a['segments'] if 'clip' in s} |
                                       {c for r in rep.get('loco', []) for c in r['sources']} |
                                       {l['clip'] for l in a.get('layers', [])}),
                        twos=bool(a.get('twos', a.get('q', 1.) < .5)), inplace=bool(a.get('inplace')),
                        loop=a.get('loop'), convention='rig-local: feet at (0,0,0) facing -Y on the first frame, Z up, film frames')
            if a.get('free'):
                meta['free'] = a['free']
            if 'loop_travel' in rep:
                meta['loop_travel_m'] = rep['loop_travel']
            if rep.get('loco'):
                meta['loco'] = [{k: r[k] for k in ('frames', 'h', 'runs', 'sources')} for r in rep['loco']]
            acts.append(act)
            metas.append(meta)
            print('ACTION', a['name'], json.dumps({k: v for k, v in rep.items() if not k.startswith(('low', 'beats'))}))
            json.dump(rep, open('/tmp/ml/build-%s.json' % a['name'], 'w'), indent=1)
            if '--preview' in argv:
                preview(arm, act, a, R, Hw)
        publish_file(arm, acts, spec.get('file', spec['actions'][0]['name']), metas)
        built.append(spec.get('file', spec['actions'][0]['name']))
    import motion_polish
    for fname in built:
        if os.path.exists(os.path.join(motion_polish.SPECS, fname + '.polish.json')):
            motion_polish.run(fname)


def preview(arm, act, a, R, Hw):
    arm.animation_data.action = act
    mp.setup((480, 360))
    f0, f1 = a['frames']
    fr = a.get('preview_frames') or [int(round(f0 + (f1 - f0) * k / 7)) for k in range(8)]
    os.makedirs('/tmp/ml/prev', exist_ok=True)
    def cam(f):
        h = Hw[f - f0, R.bi['root']]
        c = (h[0], h[1], max(h[2], .5))
        return [('p', *mp.orbit(c, 4.0, -.7, .12, 40))]
    mp.render_frames(fr, '/tmp/ml/prev/%s_{f:04d}.png' % a['name'], cam)


if __name__ == '__main__':
    main()
