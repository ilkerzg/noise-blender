import json, os, sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retarget as rt

RAW = os.path.normpath(os.path.join(HERE, '..', 'motion', 'raw'))
OUT = os.path.normpath(os.path.join(HERE, '..', 'motion', 'strikes'))


def strikes(arm, m, floor_mode='track', v_off=.06):
    D, X = rt.fk(m, m.L, m.P)
    R = rt.Retargeter(arm, m)
    Rw, Hw = R.solve(D, X)
    con = R.lock_feet(Rw, Hw, floor_mode=floor_mode, v_off=v_off)
    st, li = [], []
    for s in 'LR':
        for a, e in rt._runs(con[s]):
            st.append([round(a / m.fps, 3), s])
            li.append([round(e / m.fps, 3), s])
    return sorted(st), sorted(li)


def minima_strikes(m, gap=.18):
    import numpy as np
    D, X = rt.fk(m, m.L, m.P)
    out = []
    for s in 'LR':
        z = X[:, m.idx[s + '_Ankle'], 2]
        lo = np.percentile(z, 5)
        last = -1e9
        for i in range(1, len(z) - 1):
            if z[i] <= z[i - 1] and z[i] < z[i + 1] and z[i] < lo + .05 and (i - last) / m.fps > gap:
                out.append([round(i / m.fps, 3), s])
                last = i
    return sorted(out)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:]
    bpy.ops.wm.open_mainfile(filepath=a[0])
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    os.makedirs(OUT, exist_ok=True)
    for cid in a[1:]:
        run = cid.startswith(('c4-run', 'c4-leap', 'c4-uphill'))
        m = rt.load_smplh(os.path.join(RAW, cid + '.fbx'))
        st, li = strikes(arm, m, 'global' if run else 'track', .15 if run else .06)
        if run:
            st, li = minima_strikes(m), []
        json.dump({'fps': m.fps, 'duration': m.n / m.fps, 'strikes': st, 'lifts': li}, open(os.path.join(OUT, cid + '.json'), 'w'))
        print('STRIKES', cid, ' '.join('%s%.2f' % (s, t) for t, s in st))
