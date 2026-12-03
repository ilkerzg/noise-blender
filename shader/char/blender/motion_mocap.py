import json, math, os, re, sys
import numpy as np

if 'bpy' not in sys.modules:
    try:
        import bpy
    except ImportError:
        import types
        sys.modules['bpy'] = types.ModuleType('bpy')
        mu = types.ModuleType('mathutils')
        mu.Matrix = mu.Quaternion = None
        sys.modules['mathutils'] = mu
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retarget as rt

LIB = os.path.normpath(os.path.join(HERE, '..', 'motion', 'mocap'))

CANON = ['Pelvis', 'L_Hip', 'R_Hip', 'Spine1', 'L_Knee', 'R_Knee', 'Spine2', 'L_Ankle', 'R_Ankle', 'Spine3',
         'L_Foot', 'R_Foot', 'Neck', 'L_Collar', 'R_Collar', 'Head', 'L_Shoulder', 'R_Shoulder', 'L_Elbow',
         'R_Elbow', 'L_Wrist', 'R_Wrist',
         'L_Index1', 'L_Middle1', 'L_Pinky1', 'R_Index1', 'R_Middle1', 'R_Pinky1']
PARENT = {'Pelvis': None, 'L_Hip': 'Pelvis', 'R_Hip': 'Pelvis', 'Spine1': 'Pelvis', 'L_Knee': 'L_Hip',
          'R_Knee': 'R_Hip', 'Spine2': 'Spine1', 'L_Ankle': 'L_Knee', 'R_Ankle': 'R_Knee', 'Spine3': 'Spine2',
          'L_Foot': 'L_Ankle', 'R_Foot': 'R_Ankle', 'Neck': 'Spine3', 'L_Collar': 'Spine3', 'R_Collar': 'Spine3',
          'Head': 'Neck', 'L_Shoulder': 'L_Collar', 'R_Shoulder': 'R_Collar', 'L_Elbow': 'L_Shoulder',
          'R_Elbow': 'R_Shoulder', 'L_Wrist': 'L_Elbow', 'R_Wrist': 'R_Elbow'}
for _s in 'LR':
    for _f in ('Index1', 'Middle1', 'Pinky1'):
        PARENT['%s_%s' % (_s, _f)] = _s + '_Wrist'

MAP_BVH = {
    'Pelvis': ('Hips', 'Hips'), 'Spine1': ('Chest', 'Chest'), 'Spine2': ('Chest2', 'Chest2'),
    'Spine3': ('Chest4', 'Chest3'), 'Neck': ('Neck', 'Neck'), 'Head': ('Head', 'Head')}
MAP_AMC = {
    'Pelvis': ('root', 'root'), 'Spine1': ('lowerback', 'lowerback'), 'Spine2': ('upperback', 'upperback'),
    'Spine3': ('thorax', 'thorax'), 'Neck': ('upperneck', 'lowerneck'), 'Head': ('head', 'head')}
for _s, _n in (('L', 'Left'), ('R', 'Right')):
    MAP_BVH.update({_s + '_Hip': (_n + 'Hip',) * 2, _s + '_Knee': (_n + 'Knee',) * 2,
                    _s + '_Ankle': (_n + 'Ankle',) * 2, _s + '_Foot': (_n + 'Toe',) * 2,
                    _s + '_Collar': (_n + 'Collar',) * 2, _s + '_Shoulder': (_n + 'Shoulder',) * 2,
                    _s + '_Elbow': (_n + 'Elbow',) * 2, _s + '_Wrist': (_n + 'Wrist',) * 2})
    c = _s.lower()
    MAP_AMC.update({_s + '_Hip': (c + 'femur',) * 2, _s + '_Knee': (c + 'tibia',) * 2,
                    _s + '_Ankle': (c + 'foot',) * 2, _s + '_Foot': (c + 'toes',) * 2,
                    _s + '_Collar': (c + 'clavicle',) * 2, _s + '_Shoulder': (c + 'humerus',) * 2,
                    _s + '_Elbow': (c + 'radius',) * 2, _s + '_Wrist': (c + 'hand', c + 'hand')})


def _rot(axis, deg):
    a = np.radians(np.asarray(deg, float))
    c, s = np.cos(a), np.sin(a)
    o, z = np.ones_like(a), np.zeros_like(a)
    if axis == 'X':
        m = [[o, z, z], [z, c, -s], [z, s, c]]
    elif axis == 'Y':
        m = [[c, z, s], [z, o, z], [-s, z, c]]
    else:
        m = [[c, -s, z], [s, c, z], [z, z, o]]
    return np.moveaxis(np.array(m), (0, 1), (-2, -1))


def _mat2q(M):
    M = np.asarray(M, float)
    m00, m01, m02 = M[..., 0, 0], M[..., 0, 1], M[..., 0, 2]
    m10, m11, m12 = M[..., 1, 0], M[..., 1, 1], M[..., 1, 2]
    m20, m21, m22 = M[..., 2, 0], M[..., 2, 1], M[..., 2, 2]
    cand = np.stack([np.stack([1 + m00 + m11 + m22, m21 - m12, m02 - m20, m10 - m01], -1),
                     np.stack([m21 - m12, 1 + m00 - m11 - m22, m01 + m10, m02 + m20], -1),
                     np.stack([m02 - m20, m01 + m10, 1 - m00 + m11 - m22, m12 + m21], -1),
                     np.stack([m10 - m01, m02 + m20, m12 + m21, 1 - m00 - m11 + m22], -1)], -2)
    k = np.argmax(np.stack([1 + m00 + m11 + m22, 1 + m00 - m11 - m22, 1 - m00 + m11 - m22, 1 - m00 - m11 + m22], -1), -1)
    q = np.take_along_axis(cand, k[..., None, None], -2)[..., 0, :]
    return rt.qnorm(q)


def parse_bvh(path):
    tok = open(path).read().split()
    names, parents, offs, chans = [], [], [], []
    stack, i, cur = [], 0, -1
    while tok[i] != 'MOTION':
        t = tok[i]
        if t in ('ROOT', 'JOINT'):
            names.append(tok[i + 1]); parents.append(stack[-1] if stack else -1); cur = len(names) - 1; i += 2
        elif t == 'End':
            cur = None; i += 2
        elif t == '{':
            stack.append(cur); i += 1
        elif t == '}':
            stack.pop(); i += 1
        elif t == 'OFFSET':
            if cur is not None:
                offs.append([float(x) for x in tok[i + 1:i + 4]])
            i += 4
        elif t == 'CHANNELS':
            n = int(tok[i + 1]); chans.append(tok[i + 2:i + 2 + n]); i += 2 + n
        else:
            i += 1
    nf = int(tok[i + 2]); dt = float(tok[i + 5])
    data = np.array(tok[i + 6:i + 6 + nf * sum(len(c) for c in chans)], float).reshape(nf, -1)
    J = len(names)
    offs = np.array(offs)
    Rl = np.empty((nf, J, 3, 3)); pos = np.zeros((nf, 3)); col = 0
    for j, ch in enumerate(chans):
        R = np.tile(np.eye(3), (nf, 1, 1))
        for c in ch:
            if c.endswith('position'):
                if j == 0:
                    pos[:, 'XYZ'.index(c[0])] = data[:, col]
            else:
                R = R @ _rot(c[0], data[:, col])
            col += 1
        Rl[:, j] = R
    Rw = np.empty_like(Rl); H = np.empty((nf, J, 3)); H0 = np.empty((J, 3))
    for j, p in enumerate(parents):
        if p < 0:
            Rw[:, j] = Rl[:, j]; H[:, j] = pos + offs[j]; H0[j] = offs[j]
        else:
            Rw[:, j] = Rw[:, p] @ Rl[:, j]
            H[:, j] = H[:, p] + np.einsum('nab,b->na', Rw[:, p], offs[j]); H0[j] = H0[p] + offs[j]
    return names, parents, H0, Rw, H, 1. / dt


def parse_asf_amc(asf, amc):
    txt = open(asf).read()
    bones = {}
    for blk in re.findall(r'begin(.*?)end', txt.split(':bonedata')[1].split(':hierarchy')[0], re.S):
        d = {}
        for line in blk.strip().splitlines():
            w = line.split()
            if not w:
                continue
            if w[0] == 'name': d['name'] = w[1]
            elif w[0] == 'direction': d['dir'] = np.array(w[1:4], float)
            elif w[0] == 'length': d['len'] = float(w[1])
            elif w[0] == 'axis': d['axis'] = np.array(w[1:4], float)
            elif w[0] == 'dof': d['dof'] = w[1:]
        d.setdefault('dof', [])
        bones[d['name']] = d
    hier = {}
    for line in txt.split(':hierarchy')[1].split('begin')[1].split('end')[0].strip().splitlines():
        w = line.split()
        for c in w[1:]:
            hier[c] = w[0]
    names = ['root']
    while len(names) < len(bones) + 1:
        for b in bones:
            if b not in names and hier.get(b) in names:
                names.append(b)
    parents = [-1] + [names.index(hier[n]) for n in names[1:]]
    frames, cur = [], None
    for line in open(amc):
        w = line.split()
        if not w or w[0].startswith(('#', ':')):
            continue
        if len(w) == 1 and w[0].isdigit():
            cur = {}; frames.append(cur)
        elif cur is not None:
            cur[w[0]] = np.array(w[1:], float)
    nf, J = len(frames), len(names)
    def euler(v):
        return _rot('Z', v[..., 2]) @ _rot('Y', v[..., 1]) @ _rot('X', v[..., 0])
    Rw = np.empty((nf, J, 3, 3)); Hh = np.empty((nf, J, 3)); Tt = np.empty((nf, J, 3)); H0 = np.zeros((J, 3))
    T0 = np.zeros((J, 3))
    root = np.array([fr['root'] for fr in frames])
    Rw[:, 0] = euler(root[:, 3:6]); Hh[:, 0] = Tt[:, 0] = root[:, :3]
    for j in range(1, J):
        b = bones[names[j]]; p = parents[j]
        C = euler(b['axis'][None])[0]
        v = np.zeros((nf, 3))
        for k, dname in enumerate(b['dof']):
            v[:, 'xyz'.index(dname[1])] = np.array([fr.get(names[j], np.zeros(3))[k] if len(fr.get(names[j], [])) > k
                                                    else 0. for fr in frames])
        Rw[:, j] = Rw[:, p] @ C @ euler(v) @ C.T
        Hh[:, j] = Tt[:, p]
        Tt[:, j] = Hh[:, j] + np.einsum('nab,b->na', Rw[:, j], b['dir'] * b['len'])
        H0[j] = T0[p]; T0[j] = H0[j] + b['dir'] * b['len']
    return names, parents, H0, Rw, Hh, 120.


TPL = {'Pelvis': (0., 0., 0.), 'L_Hip': (.107, 0., 0.), 'Spine1': (0., 0., .13), 'L_Knee': (.107, 0., -.436),
       'Spine2': (0., 0., .232), 'L_Ankle': (.107, 0., -.868), 'Spine3': (0., 0., .325), 'L_Foot': (.107, -.192, -.965),
       'Neck': (0., 0., .551), 'L_Collar': (.032, 0., .493), 'Head': (0., 0., .641), 'L_Shoulder': (.19, 0., .467),
       'L_Elbow': (.501, 0., .467), 'L_Wrist': (.757, 0., .467), 'L_Index1': (.842, -.025, .467),
       'L_Middle1': (.847, 0., .467), 'L_Pinky1': (.832, .03, .467)}
for _k in list(TPL):
    if _k.startswith('L_'):
        TPL['R_' + _k[2:]] = (-TPL[_k][0],) + TPL[_k][1:]
J0C = np.array([TPL[n] for n in CANON])
SEG = {}
for _s in 'LR':
    SEG.update({_s + '_Hip': _s + '_Knee', _s + '_Knee': _s + '_Ankle', _s + '_Ankle': _s + '_Foot',
                _s + '_Shoulder': _s + '_Elbow', _s + '_Elbow': _s + '_Wrist'})
SEG.update({'Spine1': 'Spine2', 'Spine2': 'Spine3', 'Spine3': 'Neck', 'Neck': 'Head'})
RELAX = ('L_Collar', 'R_Collar')
SEG_REF = dict(SEG, L_Collar='L_Shoulder', R_Collar='R_Shoulder')


def leg_length(J0, s='L'):
    i = CANON.index
    return (np.linalg.norm(J0[i(s + '_Knee')] - J0[i(s + '_Hip')]) + np.linalg.norm(J0[i(s + '_Ankle')] - J0[i(s + '_Knee')]))


def canonical(names, H0, Rw, H, fps, cmap, unit, name):
    si = {n: i for i, n in enumerate(names)}
    Ax = np.array([[1., 0., 0.], [0., 0., -1.], [0., 1., 0.]])
    N, ci = len(Rw), CANON.index
    J0 = np.zeros((len(CANON), 3)); D = np.tile([1., 0., 0., 0.], (N, len(CANON), 1)); X = np.zeros((N, len(CANON), 3))
    for k, cn in enumerate(CANON):
        if cn in cmap:
            rs, ps = cmap[cn]
            J0[k] = Ax @ H0[si[ps]] * unit
            X[:, k] = H[:, si[ps]] @ Ax.T * unit
            D[:, k] = _mat2q(Ax @ Rw[:, si[rs]] @ Ax.T)
    for j, c in SEG.items():
        us, ut = J0[ci(c)] - J0[ci(j)], J0C[ci(c)] - J0C[ci(j)]
        D[:, ci(j)] = rt.qmul(D[:, ci(j)], rt.qarc(ut, us))
    for j in RELAX:
        p = ci(PARENT[j])
        lc = rt.qcontinuous(rt.qmul(rt.qconj(D[:, p]), D[:, ci(j)]))
        mean = rt.qnorm(lc.mean(0))
        D[:, ci(j)] = rt.qmul(D[:, p], rt.qmul(lc, rt.qconj(mean)))
    for s in 'LR':
        for f in ('Index1', 'Middle1', 'Pinky1'):
            D[:, ci('%s_%s' % (s, f))] = D[:, ci(s + '_Wrist')]
    k = leg_length(J0C) / (.5 * (leg_length(J0, 'L') + leg_length(J0, 'R')))
    hip = .5 * (X[:, ci('L_Hip')] + X[:, ci('R_Hip')]) * k
    P = hip - rt.qrot(D[:, 0], .5 * (J0C[ci('L_Hip')] + J0C[ci('R_Hip')]) - J0C[0])
    par = [ci(PARENT[n]) if PARENT[n] else -1 for n in CANON]
    L = np.empty_like(D)
    for j, p in enumerate(par):
        L[:, j] = D[:, j] if p < 0 else rt.qmul(rt.qconj(D[:, p]), D[:, j])
    L = rt.qcontinuous(rt.qnorm(L))
    return rt.Motion(list(CANON), par, J0C.copy(), L, P, fps, name)


def convert(path, cid, asf=None, rng=None, meta=None):
    if path.endswith('.bvh'):
        names, parents, H0, Rw, H, fps = parse_bvh(path)
        m = canonical(names, H0, Rw, H, fps, MAP_BVH, .01, cid)
    else:
        names, parents, H0, Rw, H, fps = parse_asf_amc(asf, path)
        m = canonical(names, H0, Rw, H, fps, MAP_AMC, (1. / .45) * .0254, cid)
    a, b = rng if rng else (0, m.n)
    os.makedirs(os.path.join(LIB, os.path.dirname(cid)), exist_ok=True)
    np.savez_compressed(os.path.join(LIB, cid + '.npz'), names=np.array(m.names), parents=np.array(m.parents),
                        J0=m.J0, L=m.L[a:b].astype(np.float32), P=m.P[a:b].astype(np.float32), fps=m.fps)
    lp = os.path.join(LIB, 'library.json')
    lib = json.load(open(lp)) if os.path.exists(lp) else {}
    lib[cid] = dict(meta or {}, frames=[int(a), int(b)], fps=m.fps, n=int(b - a))
    json.dump(lib, open(lp, 'w'), indent=1, sort_keys=True)
    return cid


_cache = {}


def load(cid):
    if cid in _cache:
        return _cache[cid]
    if cid.endswith(':m'):
        m0 = load(cid[:-2])
        sw = lambda n: ('R_' + n[2:] if n.startswith('L_') else 'L_' + n[2:]) if n[:2] in ('L_', 'R_') else n
        pair = [m0.idx[sw(n)] for n in m0.names]
        J0 = m0.J0[pair] * np.array([-1., 1., 1.])
        m = rt.Motion(m0.names, m0.parents, J0, m0.L[:, pair] * np.array([1., 1., -1., -1.]),
                      m0.P * np.array([-1., 1., 1.]), m0.fps, cid)
    else:
        z = np.load(os.path.join(LIB, cid + '.npz'))
        m = rt.Motion([str(x) for x in z['names']], [int(x) for x in z['parents']], z['J0'].astype(float),
                      rt.qnorm(z['L'].astype(float)), z['P'].astype(float), float(z['fps']), cid)
    analyse(m)
    _cache[cid] = m
    return m


def analyse(m):
    D, X = rt.fk(m, m.L, m.P)
    i = m.idx
    fps = m.fps
    m.X = X
    m.floor = np.percentile(np.minimum(X[:, i['L_Foot'], 2], X[:, i['R_Foot'], 2]), 5)
    sm = lambda x, s: smooth_lin(x, max(1, int(round(s * fps))))
    hip = .5 * (X[:, i['L_Hip'], :2] + X[:, i['R_Hip'], :2])
    m.traj = np.stack([sm(hip[:, 0], .25), sm(hip[:, 1], .25)], 1)
    m.head = sm(np.unwrap(rt.src_heading(m, D, X)), .25)
    m.speed = np.linalg.norm(np.gradient(m.traj, axis=0), axis=1) * fps
    fwd = np.stack([np.sin(m.head), -np.cos(m.head)], 1)
    m.contacts, ev = {}, []
    g = lambda s: int(round(s * fps)) + 1
    w = int(.3 * fps)
    for s in 'LR':
        za = X[:, i[s + '_Ankle']]; zt = X[:, i[s + '_Foot']]
        za0, zt0 = local_floor(za[:, 2], fps), local_floor(zt[:, 2], fps)
        va = np.linalg.norm(np.gradient(za[:, :2], axis=0), axis=1) * fps
        vt = np.linalg.norm(np.gradient(zt[:, :2], axis=0), axis=1) * fps
        heel = rt._clean_mask((za[:, 2] < za0 + .035) & (va < .5), gap=g(.05), minlen=g(.05))
        toe = rt._clean_mask((zt[:, 2] < zt0 + .06) & (vt < .5), gap=g(.05), minlen=g(.05))
        foot = rt._clean_mask(heel | toe, gap=g(.1), minlen=g(.1))
        m.contacts[s] = (heel, toe, foot)
        rel = sm(np.sum((za[:, :2] - hip) * fwd, 1), .02)
        mine = []
        for t in range(1, m.n - 1):
            if rel[t] >= rel[t - 1] and rel[t] > rel[t + 1] and za[t, 2] < za0[t] + .12:
                lo = rel[max(t - w, 0):t + w + 1].min()
                if rel[t] - lo > .12 and (rel[t] > .08):
                    t2 = t
                    while t2 < min(t + .2 * fps, m.n - 1) and za[t2, 2] > za0[t2] + .025 and zt[t2, 2] > zt0[t2] + .025:
                        t2 += 1
                    mine.append(float(t2))
        for a, e in rt._runs(foot):
            if a == 0 or any(a - .35 * fps <= t <= a + .1 * fps for t in mine):
                continue
            prev = [r for r in rt._runs(foot) if r[1] <= a]
            if prev and np.linalg.norm(za[a, :2] - za[prev[-1][1] - 1, :2]) < .1:
                continue
            b = a
            while b > 0 and a - b < .2 * fps and za[b - 1, 2] < za0[b - 1] + .03:
                b -= 1
            mine.append(float(b))
        ev += [(t, s) for t in mine]
    ev.sort()
    m.strikes = [e for k, e in enumerate(ev) if k == 0 or e[1] != ev[k - 1][1] or e[0] - ev[k - 1][0] > .25 * fps]
    return m


def local_floor(z, fps, win=.6):
    r = max(1, int(win * fps))
    zp = np.pad(z, r, mode='edge')
    lo = np.lib.stride_tricks.sliding_window_view(zp, 2 * r + 1).min(1)
    return smooth_lin(lo, max(1, r // 2))


def smooth_lin(x, r):
    x = np.asarray(x, float)
    if r <= 0 or len(x) < 2:
        return x.copy()
    k = np.exp(-.5 * (np.arange(-2 * r, 2 * r + 1) / r) ** 2)
    k /= k.sum()
    n = min(2 * r, len(x) - 1)
    xp = np.concatenate([2 * x[0] - x[n:0:-1], x, 2 * x[-1] - x[-2:-n - 2:-1]])
    xp = np.pad(xp, 2 * r - n, mode='edge') if n < 2 * r else xp
    return np.convolve(xp, k, mode='valid')


def steps(m):
    out = []
    for (a, sa), (b, sb) in zip(m.strikes[:-1], m.strikes[1:]):
        if sa != sb and (b - a) / m.fps < 1.2:
            out.append((a, b, sa))
    return out


def step_features(m, a, b):
    ia, ib = int(round(a)), int(round(b))
    h0 = m.head[ia]
    fwd = np.array([math.sin(h0), -math.cos(h0)])
    left = np.array([math.cos(h0), math.sin(h0)])
    d = m.traj[ib] - m.traj[ia]
    return (b - a) / m.fps, float(d @ fwd), float(d @ left), float(m.head[ib] - h0)


def main():
    argv = sys.argv[1:]
    if argv[0] == 'convert':
        opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
        rng = tuple(map(int, opt('--range').split('-'))) if opt('--range') else None
        meta = json.loads(opt('--meta', '{}'))
        print(convert(argv[1], argv[2], asf=opt('--asf'), rng=rng, meta=meta))
    elif argv[0] == 'info':
        for cid in argv[1:]:
            m = load(cid)
            st = steps(m)
            fe = np.array([step_features(m, a, b) for a, b, s in st]) if st else np.zeros((0, 4))
            print(cid, 'frames', m.n, 'fps', m.fps, 'floor %.3f' % m.floor, 'strikes', len(m.strikes), 'steps', len(st))
            if len(fe):
                print('  dur s  median %.3f [%.3f %.3f]' % (np.median(fe[:, 0]), fe[:, 0].min(), fe[:, 0].max()))
                print('  stride m median %.3f [%.3f %.3f]  speed %.2f m/s' % (
                    np.median(fe[:, 1]), fe[:, 1].min(), fe[:, 1].max(), np.median(fe[:, 1] / fe[:, 0])))
                print('  turn deg', np.round(np.degrees(fe[:, 3]), 0)[:40].tolist())


if __name__ == '__main__':
    main()
