import math

import numpy as np

import natlib as nl

E = lambda u: float(nl.ease(u))
PU = lambda x, a, b, c: float(nl.pulse(x, a, b, c))


def mg(x, z, shot):
    return float(nl.meadow_ground(x, z, shot))


C1_STOP, C1_STRIDE, C1_X0 = 3108., .62, -5.2


def c1_x(f):
    wf = (min(f, C1_STOP) - 2976.) / 24.
    return C1_X0 + 2. * C1_STRIDE * wf + C1_STRIDE * .55 * E((f - C1_STOP) / 14.)


def c1_fig(f):
    x = c1_x(f)
    return x, mg(x, 0., 1), 0., math.pi * .5


def c1_cam(fc):
    cx = -5.9 + 1.2 * (fc - 2976.) / 24. * .98
    pe = E((fc - 3100.) / 67.)
    cx = cx + (2.05 - cx) * E((fc - 3090.) / 60.) * .9
    cz = 4.3 + (2.6 - 4.3) * pe
    ro = (cx, mg(cx, cz, 1) + .92 - .12 * pe, cz)
    gx = c1_x(fc)
    tx = (cx + .55) + (gx + .1 - (cx + .55)) * .7
    ta = (tx, mg(tx, 0., 1) + .95 - .38 * pe, 0.)
    return ro, ta, 2.333


C1_SIT = (c1_x(3166.) - .25, 0.)


def c3_fig(f):
    return nl.CC[0], mg(nl.CC[0], nl.CC[1], 3), nl.CC[1], 2.09


def c3_cam(fc):
    u = (fc - 3408.) / 240.
    th = math.radians(12. + (112. - 12.) * u * u * (1.5 - .5 * u))
    R = 3.9 + (3.5 - 3.9) * u
    cx, cz = nl.CC[0] + R * math.cos(th), nl.CC[1] + R * math.sin(th)
    ro = (cx, mg(cx, cz, 3) + 1.3 - .25 * E((fc - 3408.) / 40.) * (1. - E((fc - 3440.) / 40.)), cz)
    rise = E((fc - 3412.) / 50.)
    gy = mg(nl.CC[0], nl.CC[1], 3)
    ta = (nl.CC[0], gy + .55 + (1.05 - .55) * rise, nl.CC[1])
    return ro, ta, 2.917


def c4a_fig(f):
    x = 140. + 2. * 1.05 * (f - 3648.) / 12.
    z = -22.
    return x, mg(x, z, 4), z, math.pi * .5


def c4a_cam(fc):
    cxv = 140. + 4.2 / 24. * (fc - 3648.) + .6
    z = -22.
    x = 140. + 2. * 1.05 * (fc - 3648.) / 12.
    ro = (cxv, mg(cxv, z + 4., 4) + 1.45, z + 4.)
    ta = (cxv - .2, mg(x, z, 4) + 1.05, z)
    return ro, ta, 2.


def c4a_bird(fc):
    x, gy, z, _ = c4a_fig(fc)
    bt = min(max((fc - 3690.) / 30., 0.), 1.)
    ahead = E((fc - 3768.) / 22.)
    eb = E(bt)
    bp = (x - (6. + (-.5 - 6.) * eb) + 3.5 * ahead, gy + 3.2 + (1.95 - 3.2) * eb + .15 * math.sin(fc * .21) + 1.4 * ahead,
          z - .7 + .2 * ahead)
    glide = PU(fc, 3738., 3746., 3762.)
    flap = (fc / 24. * 5.) % 1.
    return dict(pos=bp, yaw=math.pi * .5, pitch=.25 * ahead - .1 * (1. - eb), roll=-.15 * math.sin(fc * .05),
                flap=flap, glide=glide, head_yaw=.5 * PU(fc, 3706., 3716., 3740.), on=fc > 3690.)


C4C_DIR = (1. / math.hypot(1., .25), .25 / math.hypot(1., .25))


C4C_V0, C4C_V1, C4C_D0 = 1.45, 1.15, 10.31 - 3.9


def c4c_dist(f):
    tt = min(max((f - 3936.) / 24., 0.), 3.)
    t = tt / 3.
    return C4C_D0 + C4C_V0 * tt + (C4C_V1 - C4C_V0) * 3. * (t ** 3 - .5 * t ** 4) + C4C_V1 * max((f - 4008.) / 24., 0.)


def c4c_fig(f):
    d = c4c_dist(f)
    x, z = 420. + C4C_DIR[0] * d, 30. + C4C_DIR[1] * d
    return x, mg(x, z, 6), z, math.atan2(C4C_DIR[0], -C4C_DIR[1])


def c4c_cam(fc):
    u = (fc - 3936.) / 72.
    d = c4c_dist(fc)
    dx, dz = C4C_DIR
    cx = 420. + dx * (d - 3.3 - 1. * u) + (-dz) * -1.8
    cz = 30. + dz * (d - 3.3 - 1. * u) + dx * -1.8
    ro = (cx, mg(cx, cz, 6) + .7 + 1.4 * E(u), cz)
    fx, fy, fz, _ = c4c_fig(fc)
    ta = (fx + dx * 2., fy + 1.2 + .5 * u, fz + dz * 2.)
    return ro, ta, 2.


def c4c_bird(fc):
    fx, fy, fz, _ = c4c_fig(fc)
    a = fc * .11
    h = .3 * math.sin(fc * .07)
    pos = (fx + 1.0 * math.cos(a), fy + 2.25 + .5 * h, fz + 1.0 * math.sin(a))
    yaw = math.atan2(-math.sin(a), -math.cos(a))
    return dict(pos=pos, yaw=yaw, pitch=0., roll=.45, flap=(fc / 24. * 4.6) % 1., glide=0., head_yaw=0., on=True)


LEAP = 1.3


def c4b_fig(f):
    x = nl.STONE_X[0] + LEAP * (f - 3804.) / 12. + 2. * LEAP * .36 * .5
    k = (x - nl.STONE_X[0] + .65) / LEAP
    ki = int(min(max(math.floor(k), 0), 4))
    y = nl.STONE_Y[ki] + .05
    sy = y
    if f > 3858.:
        y = sy + (-.18 - sy) * E((f - 3860.) / 4.)
    if f > 3868.:
        y = -.18 + (float(nl.river_ground(x, 0.)) + .18) * E((f - 3868.) / 8.)
    if f > 3876.:
        t = f - 3876.
        xa = nl.STONE_X[0] + LEAP * (3876. - 3804.) / 12. + 2. * LEAP * .36 * .5
        tau = min(t / 16., 1.)
        lag = t - 16. * (tau ** 3 - .5 * tau ** 4) if t < 16. else 8.
        x = xa + (1.6 * t - (1.6 - .4) * lag) / 24.
        y = float(nl.river_ground(x, 0.))
    return x, y, 0., math.pi * .5


def c4b_cam(fc):
    fx = c4b_fig(fc)[0]
    fy = c4b_fig(fc)[1]
    px = E((fc - 3792.) / 140.)
    tr = max(fx - 3.5, 0.)
    ro = [-.2 + 1.6 * px + .95 * tr, .62 + .05 * tr, 5.2 - .25 * min(tr, 4.)]
    ro[1] = max(ro[1], float(nl.river_ground(ro[0], ro[2])) + float(nl.river_grass_h(ro[0], ro[2])) * 1.1
                + .55 * float(nl.sstep(0., 2., tr)))
    ta = (fx * .85 + .3 + .2 * tr, max(.55 + .1 * px + .12 * tr, fy + .9), 0.)
    return tuple(ro), ta, 2.


def c4b_bird(fc):
    u = min(max((fc - 3862.) / 50., 0.), 1.)
    fx, fy, fz, _ = c4b_fig(fc)
    p0, p1, p2 = np.array([-1.2, .9, -24.]), np.array([.6, .12, -2.]), np.array([fx - 1.3, fy + 1.7, -.6])
    a = E(u)
    bp = (p0 + (p1 - p0) * a) + ((p1 + (p2 - p1) * a) - (p0 + (p1 - p0) * a)) * a
    dp = (p1 - p0) + ((p2 - p1) - (p1 - p0)) * a
    yaw = math.atan2(dp[0], -dp[2])
    glide = PU(fc, 3876., 3882., 3892.)
    return dict(pos=tuple(bp), yaw=yaw, pitch=-.15 + .4 * float(nl.sstep(3884., 3900., fc)), roll=0.,
                flap=(fc / 24. * 5.2) % 1., glide=glide, head_yaw=0., on=fc > 3860.)


C2_YAW = -4.038495
C2_SUN = (-.686, .305, -.686)


def rot_xz(v, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return v[0] * c - v[2] * s, v[1], v[0] * s + v[2] * c


def sit_level():
    x, z = C1_SIT[0] + .25, C1_SIT[1]
    fx, _, fz = rot_xz((0., 0., -1.), C2_YAW)
    cx, cz = x - .25 * fx, z - .25 * fz
    return cx, -cz, mg(x, z, 1), .85, 1.7


def c2_cam_rel(fc):
    u = (fc - 3168.) / 240.
    lift = E((fc - 3372.) / 36.)
    d = np.array([.38, .07, -1.])
    d = d / np.linalg.norm(d)
    focus = 3.35 + (2.95 - 3.35) * E(u)
    ro = np.array([.08, .02, 0.]) + d * focus + np.array([0., .1 * lift, 0.])
    ta = np.array([0., .05 + .1 * E((fc - 3292.) / 40.) * (1. - E((fc - 3346.) / 30.)) + .2 * lift, 0.])
    return ro, ta, 7.08, focus


def c2_heal(f):
    a = E((f - 3204.) / 60.) * .2
    b = E((f - 3250.) / 134.) * .8
    return min(max(a + b, 0.), 1.)


def c2_speck(fc):
    return (1. + .1 * math.sin((fc - 696.) * math.pi / 12.)) * (1. + .9 * PU(fc, 3202., 3205., 3226.)
                                                               + .6 * PU(fc, 3250., 3253., 3272.) + .5 * E((fc - 3204.) / 120.))


import json as _json
import os as _os

HUMAN_KEYS = [tuple(k) for k in _json.load(open(_os.path.join(nl.ASSETS, "human_keys.json")))["keys"]]


def human_at(f):
    k = HUMAN_KEYS
    if f <= k[0][0]:
        return k[0][1]
    for (f0, a0), (f1, a1) in zip(k, k[1:]):
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            return a0 + (a1 - a0) * t * t * (3 - 2 * t)
    return k[-1][1]
