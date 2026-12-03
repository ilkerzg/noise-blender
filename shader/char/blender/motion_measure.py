import json, os, sys
import numpy as np
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retarget as rt
import motion_polish as mp
import motion_fit


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    src = argv[0]
    ranges = [tuple(map(int, r.split('-'))) for r in argv[1].split(',')]
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(src))
    rig = bpy.data.objects['MAN_rig']
    ad = rig.animation_data
    acts = [st.action for tr in ad.nla_tracks for st in tr.strips if st.action] + ([ad.action] if ad.action else [])
    act = next((a for a in acts if any(fc.data_path.startswith('pose.bones') for fc in rt._action_fcurves(a))), None)
    gnames = argv[argv.index('--ground') + 1].split(',') if '--ground' in argv else \
        (act.get('fitted_to', '').split(', ') if act is not None and act.get('fitted_to') else [])
    ground = [bpy.data.objects[n] for n in gnames if n in bpy.data.objects]
    gfun = motion_fit.ground_function(rig, ground) if ground else None
    hands = json.loads(act.get('noise_hands', '[]') or '[]') if act is not None else []
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type in ('NODES', 'SUBSURF', 'PARTICLE_SYSTEM') and o != rig:
                m.show_viewport = False
    R = rt.Rig(rig)
    mp.Hand._cache = {s: mp.Hand(R, s) for s in 'LR'}
    sc = bpy.context.scene
    out = {'shot': os.path.basename(src), 'action': act.name if act else None, 'ground': gnames, 'ranges': {}}
    pbs = [rig.pose.bones[n] for n in R.names]
    for f0, f1 in ranges:
        F = np.arange(f0, f1 + 1, dtype=float)
        Rw, Hw = np.empty((len(F), len(R.names), 4)), np.empty((len(F), len(R.names), 3))
        for i, f in enumerate(F):
            sc.frame_set(int(f))
            for j, pb in enumerate(pbs):
                Rw[i, j] = rt.q_from_mat(pb.matrix.to_3x3().normalized())
                Hw[i, j] = tuple(pb.matrix.translation)
        Rw = rt.qcontinuous(Rw)
        twos = any(kp.interpolation == 'CONSTANT' for fc in rt._action_fcurves(act)
                   if fc.data_path.endswith('rotation_quaternion') for kp in fc.keyframe_points[:4])
        det = dict(dict(v_max=.015, z_tol=.04), **(json.loads(argv[argv.index('--det') + 1]) if '--det' in argv else {}),
                   twos=twos)
        rep = {'feet': mp.foot_report(R, Rw, Hw, F, None, **det)}
        if gfun is not None:
            for s in 'LR':
                c, _ = mp.foot_contacts(R, Rw, Hw, s, **det)
                gap = R.ground_gap(Rw, Hw, s, gfun)[0]
                d = gap[c]
                rep['sole_mm_' + s] = [round(float(d.min() * 1000), 1), round(float(d.max() * 1000), 1)] if len(d) else None
                rep['sole_runs_mm_' + s] = [[int(F[a]), int(F[e - 1]), round(float(np.median(gap[a:e]) * 1000), 1),
                                             round(float(gap[a:e].min() * 1000), 1)] for a, e in rt._runs(c)]
        hr = []
        for h in hands:
            w = mp.weight(h['keys'], F)
            hold = (F >= h['keys'][1]) & (F <= h['keys'][2])
            if not hold.any():
                continue
            T = mp._target(h, F, gfun, R, Rw, Hw)
            cp = mp.Hand._cache[h['side']].point(R, Rw, Hw, h.get('point', 'palm'))
            e = np.linalg.norm(cp - T, axis=1)[hold]
            hr.append({'side': h['side'], 'point': h.get('point', 'palm'), 'hold': [h['keys'][1], h['keys'][2]],
                       'err_mm_max': round(float(e.max() * 1000), 1), 'err_mm_mean': round(float(e.mean() * 1000), 1)})
        rep['hands'] = hr
        out['ranges']['%d-%d' % (f0, f1)] = rep
    path = argv[argv.index('--out') + 1] if '--out' in argv else '/tmp/anim/measure-%s.json' % os.path.basename(src)[:-6]
    json.dump(out, open(path, 'w'), indent=1)
    print('MEASURE', json.dumps(out))


main()
