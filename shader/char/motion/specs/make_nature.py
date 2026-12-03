import os, sys, json; sys.path.insert(0, '.')
from compose import strikes, cycle_segments, loco, write
ST = '~/Movies/fal-studio/scene/noise/opening/blender/sets/nature/staging/%s.json'
WALK = 'd1-walk-d-s8'
def alt(f0, n, first, step):
    o = 'L' if first == 'R' else 'R'
    return [(f0 + step * k, first if k % 2 == 0 else o) for k in range(n)]
def old(n):
    return json.load(open(n + '.json'))['actions'][0]
def upd(n, segs, **kw):
    a = old(n)
    a['segments'] = segs
    a['staging'] = {"file": ST % n, "yaw": False}
    for k in ('ground', 'path', 'path_xy', 'yaw_add', 'turn'):
        a.pop(k, None)
    a.update(kw)
    write(n, [a])
c1sit = [k for s in old('C1')['segments'] if s.get('clip') == 'c1-sit-s29' for k in s['keys']]
segs = [loco(alt(2976, 7, 'R', 16) + [(3084, 'L')], [2976, 3078], style='slow', stride_weight=25.),
        loco([(3072, 'R'), (3084, 'L'), (3096, 'R'), (3108, 'L'), (3122, 'R')], [3066, 3140], blend=[3070, 3080],
             stop=True, style='walk')]
segs.append({"clip": "c1-sit-s29", "keys": [[3120, 0.0]] + [k for k in c1sit if k[0] > 3120], "blend": [3122, 3136]})
upd('C1', segs, straighten=48, twos=False)
RUN = dict(style='run', warp=[0.87, 1.25])
segs = [loco(alt(3648, 19, 'R', 8), [3648, 3791], **RUN)]
wing = {"clip": "mocap:cmu/54_04", "keys": [[3736, 2.0], [3772, 4.2]], "replace": True,
        "joints": ["L_Collar", "L_Shoulder", "L_Elbow", "L_Wrist"], "weight": [[3738, 0], [3747, 1], [3762, 1], [3771, 0]]}
upd('C4a', segs, straighten=48, floor='global', v_off=.35, z_in=.03, z_off=.05, twos=False, layers=[wing])
leaps = loco(alt(3792, 8, 'L', 12) + [(3888, 'L')], [3792, 3884], style='run', warp=[0.87, 1.6], ballistic=True,
             dwell=-.65)
steps = loco([(3876, 'R')] + alt(3888, 5, 'L', 12), [3874, 3935], blend=[3876, 3888], style='walk',
             stride_weight=25.)
arms = {"clip": "mocap:cmu/54_04", "keys": [[3788, 1.6], [3880, 5.2]], "replace": True,
        "joints": ["L_Collar", "L_Shoulder", "L_Elbow", "L_Wrist", "R_Collar", "R_Shoulder", "R_Elbow", "R_Wrist"],
        "weight": [[3788, .55], [3872, .55], [3888, 0]]}
def bank_ground(n, ya=-8.5, yb=-9.0):
    g = json.load(open(os.path.expanduser(ST % (n + '_ground'))))
    pr = sorted({round(e['fwd_m'], 4): e['dz_m'] for e in json.load(open(os.path.expanduser(ST % n)))['local']}.items())
    def prof(d):
        if d <= pr[0][0]:
            return pr[0][1]
        for (d0, z0), (d1, z1) in zip(pr, pr[1:]):
            if d <= d1:
                return z0 + (z1 - z0) * (d - d0) / (d1 - d0)
        return pr[-1][1]
    xs = [round(g['x0'] + i * g['step'], 4) for i in range(g['nx'])]
    ys = [round(g['y0'] + j * g['step'], 4) for j in range(g['ny'])]
    z = []
    for j, y in enumerate(ys):
        u = min(max((y - ya) / (yb - ya), 0.), 1.)
        u, p = u * u * (3 - 2 * u), prof(-y)
        z.append([round(p + u * (g['z'][j][i] - p), 4) for i in range(len(xs))])
    return {"grid": {"x": xs, "y": ys, "z": z}}
upd('C4b', [leaps, steps], straighten=48, floor='global', v_off=.35, z_in=.03, z_off=.05, twos=False, layers=[arms],
    ground=bank_ground('C4b'))
film = [(3936, 'L'), (3948, 'R'), (3960, 'L'), (3973, 'R'), (3986, 'L'), (3999, 'R'), (4013, 'L')]
upd('C4c', [loco(film, [3936, 4007], style='walk', warp=[0.85, 1.35])], straighten=48, twos=False)
