import json, os, sys
import numpy as np
import bpy
import mathutils
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retarget as rt


def mt_smoother(e0, e1, x):
    u = np.clip((np.asarray(x, float) - e0) / max(e1 - e0, 1e-9), 0., 1.)
    return u * u * u * (u * (u * 6 - 15) + 10)


def load_action(path, name):
    if name in bpy.data.actions:
        return bpy.data.actions[name]
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.actions = [name]
    return bpy.data.actions[name]


def set_action(rig, act):
    rt.use_quaternions(rig, act)
    ad = rig.animation_data or rig.animation_data_create()
    ad.action = act
    if getattr(act, 'slots', None) and ad.action_slot is None:
        ad.action_slot = act.slots[0]
    return act


def _ground_bvh(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objs:
        if o.type != 'MESH':
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        M = o.matrix_world
        base = len(verts)
        verts += [M @ v.co for v in me.vertices]
        polys += [[base + i for i in p.vertices] for p in me.polygons]
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys)


def ground_function(rig, objs):
    M = rig.matrix_world.copy()
    Mi = M.inverted()
    bvh = _ground_bvh(objs)
    top = M.translation.z + 200.
    def g(xy):
        out = np.empty(len(xy))
        for i, (x, y) in enumerate(xy):
            w = M @ mathutils.Vector((x, y, 0.))
            hit = bvh.ray_cast(mathutils.Vector((w.x, w.y, top)), mathutils.Vector((0., 0., -1.)))
            out[i] = (Mi @ hit[0]).z if hit[0] is not None else 0.
        return out
    return g


def fit_to_ground(rig, action, ground, sink=0., frames=None, name=None, follow=True, report=None):
    ground = list(ground.all_objects) if isinstance(ground, bpy.types.Collection) else list(ground)
    s = rig.matrix_world.to_scale()
    assert max(abs(v - 1) for v in s) < 1e-4, 'the rig must have scale 1'
    up = rig.matrix_world.to_3x3() @ mathutils.Vector((0, 0, 1))
    assert up.z > .9999, 'the rig may only turn about Z'
    if frames is None:
        frames = range(int(action.frame_range[0]), int(action.frame_range[1]) + 1)
    frames = list(frames)
    R = rt.Rig(rig)
    Rw, Hw = R.read_action(action, frames)
    rep = {} if report is None else report
    gfun = ground_function(rig, ground)
    hint = json.loads(action.get('noise_fit', '{}') or '{}')
    kw = {k: hint[k] for k in ('z_in', 'z_off', 'v_off') if k in hint}
    if 'floor' in hint:
        kw['floor_mode'] = hint['floor']
    if 'follow' in hint:
        follow = bool(hint['follow'])
    Rw0, Hw0 = Rw.copy(), Hw.copy()
    R.lock_feet(Rw, Hw, ground=gfun, sink=sink, follow=follow, report=rep, **kw)
    F_ = np.asarray(frames, float)
    for ka, kb in hint.get('keep', []):
        e_ = 6.
        dz = Hw[:, R.bi['root'], 2] - Hw0[:, R.bi['root'], 2]
        ia, ib = np.searchsorted(F_, ka), np.searchsorted(F_, kb)
        za, zb = dz[max(ia - 1, 0)], dz[min(ib, len(F_) - 1)]
        if hint.get('keep_z') == 'own' or ib >= len(F_):
            za = zb = 0. if hint.get('keep_z') == 'own' else za
        lin = np.interp(F_, [ka, kb], [za, zb])
        w = mt_smoother(ka - e_, ka, F_) * (1. - mt_smoother(kb, kb + e_, F_))
        Hk = Hw0.copy()
        Hk[:, :, 2] += lin[:, None]
        Rw = rt.qslerp(Rw, Rw0, w[:, None] * np.ones(Rw.shape[:2]))
        Hw = Hw * (1 - w)[:, None, None] + Hk * w[:, None, None]
        R.fk_pos(Rw, Hw, Hw[:, R.bi['root']].copy())
    import motion_polish as mp
    for ga, gb in hint.get('ground', []):
        rep.setdefault('ground_feet_mm', []).append(
            mp.ground_feet(R, Rw, Hw, F_, gfun, sink, frames=[ga, gb], tilt=False, speed=.01,
                           toe=bool(hint.get('ground_toe'))))
    twos = any(kp.interpolation == 'CONSTANT' for fc in rt._action_fcurves(action)
               if fc.data_path.endswith('rotation_quaternion') for kp in fc.keyframe_points[:4])
    free = json.loads(action.get('free', '[]') or '[]') if isinstance(action.get('free', '[]'), str) else \
        [list(x) for x in action.get('free', [])]
    skip = [list(x) for x in free] + [list(x) for x in hint.get('skip', [])] + \
        [[ka - 6, kb + 6, 'LR'] for ka, kb in hint.get('keep', [])]
    for it in range(2):
        mp.pin_feet(R, Rw, Hw, F_, None, 'LR', skip=skip, v_max=.02, z_tol=.045, twos=twos)
    rep['feet_after_fit'] = mp.foot_report(R, Rw, Hw, F_, None, v_max=.015, z_tol=.04, twos=twos)
    hands = json.loads(action.get('noise_hands', '[]') or '[]')
    if hands:
        Rw = mp.reapply_hands(R, Rw, Hw, np.asarray(frames, float), hands, ground=gfun)
    new = R.bake(Rw, Hw, name or action.name + '.fit', frame0=frames[0])
    written = {fc.data_path for fc in rt._action_fcurves(new)}
    src = rt._action_fcurves(action)
    for fc in src:
        if fc.data_path not in written:
            mp._copy_curve(new, rig, fc)
    if any(kp.interpolation == 'CONSTANT' for fc in src if fc.data_path.endswith('rotation_quaternion')
           for kp in fc.keyframe_points[:4]):
        for fc in rt._action_fcurves(new):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
    for k in action.keys():
        new[k] = action[k]
    new['fitted_to'] = ', '.join(o.name for o in ground)
    new.use_fake_user = True
    return new


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    path, rig_name, act_name, gname = a[:4]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    bpy.ops.wm.open_mainfile(filepath=path)
    rig = bpy.data.objects[rig_name]
    act = bpy.data.actions[act_name]
    ground = bpy.data.collections[gname] if gname in bpy.data.collections else [bpy.data.objects[gname]]
    fr = opt('--frames')
    frames = range(int(fr.split('-')[0]), int(fr.split('-')[1]) + 1) if fr else None
    rep = {}
    new = fit_to_ground(rig, act, ground, sink=float(opt('--sink', 0)), frames=frames, name=opt('--name'), report=rep)
    set_action(rig, new)
    print('FITTED', new.name, {k: v for k, v in rep.items() if not k.startswith('low')})
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_mainfile()


if __name__ == '__main__' and '--' in sys.argv and len(sys.argv[sys.argv.index('--') + 1:]) >= 4:
    main()
