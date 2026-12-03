import json
import math
import os

import numpy as np

FPS = 24
D1 = (4608, 4847)
D2 = (4848, 5135)
D3 = (5136, 5471)
SHOTS = {"D1": D1, "D2": D2, "D3": D3}


def bl(v):
    return (v[0], -v[2], v[1])


M32 = np.uint64(0xFFFFFFFF)


def _u32(a):
    return np.asarray(a, dtype=np.uint64) & M32


def sw_hash2(ix, iy):
    qx = _u32(np.asarray(ix, dtype=np.int64) + 32768)
    qy = _u32(np.asarray(iy, dtype=np.int64) + 32768)
    h = (qx * np.uint64(1664525) + qy * np.uint64(1013904223)) & M32
    h = h ^ (h >> np.uint64(16))
    h = (h * np.uint64(2246822519)) & M32
    h = h ^ (h >> np.uint64(13))
    h = (h * np.uint64(3266489917)) & M32
    h = h ^ (h >> np.uint64(16))
    a = h.astype(np.float64) * (6.2831853 / 4294967295.0)
    return np.cos(a), np.sin(a)


def sw_grad(px, py):
    px = np.asarray(px, dtype=np.float64)
    py = np.asarray(py, dtype=np.float64)
    ix, iy = np.floor(px), np.floor(py)
    fx, fy = px - ix, py - iy
    q = lambda t: t * t * t * (t * (t * 6 - 15) + 10)
    ux, uy = q(fx), q(fy)
    ix = ix.astype(np.int64)
    iy = iy.astype(np.int64)

    def d(ox, oy):
        gx, gy = sw_hash2(ix + ox, iy + oy)
        return gx * (fx - ox) + gy * (fy - oy)

    a, b, c, e = d(0, 0), d(1, 0), d(0, 1), d(1, 1)
    return 1.4 * ((a + (b - a) * ux) * (1 - uy) + (c + (e - c) * ux) * uy)


def sw_fbm(px, py, oct):
    px = np.asarray(px, dtype=np.float64)
    py = np.asarray(py, dtype=np.float64)
    s, a, n = 0.0, 0.5, 0.0
    for _ in range(oct):
        s = s + a * sw_grad(px, py)
        n += a
        px, py = 1.6 * px - 1.2 * py + 3.1, 1.2 * px + 1.6 * py + 7.7
        a *= 0.5
    return s / n


def smooth(e0, e1, x):
    u = np.clip((np.asarray(x, dtype=np.float64) - e0) / (e1 - e0), 0, 1)
    return u * u * (3 - 2 * u)


def ez(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def ez5(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (u * (u * 6 - 15) + 10)


def lerp_f(f, f0, f1, a, b):
    u = min(max((f - f0) / (f1 - f0), 0.0), 1.0)
    return a + (b - a) * u


def shore_x(x):
    x = np.asarray(x, dtype=np.float64)
    return 2.2 * np.sin(x * 0.018 + 1.3) + 1.1 * np.sin(x * 0.047 + 0.4) + 0.5 * sw_grad(x * 0.06, np.full_like(x, 3.0))


def sand_s(s, x, z):
    s = np.asarray(s, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    h = np.where(s < -3, -0.21 + 0.04 * (s + 3), np.where(s < 6, 0.07 * s, 0.42 + 0.022 * (s - 6)))
    h = np.maximum(h, -3.2 + 0.004 * s)
    dz = smooth(6.5, 9, s)
    c1 = 20 + 2.5 * sw_grad(x * 0.03, np.full_like(x, 2.0)) + 0.004 * (x - 1) ** 2
    face = smooth(c1 - 13, c1 + 0.5, s)
    back = 1 - 0.45 * smooth(c1 + 1, c1 + 14, s)
    amp = 0.75 + 0.3 * sw_fbm(x * 0.022 + 4.1, z * 0.03 + 1.7, 3)
    ridge2 = smooth(c1 + 14, c1 + 30, s) * (1.2 + 1.4 * (sw_fbm(x * 0.03 + 5.5, z * 0.03 + 5.5, 2) * 0.5 + 0.5))
    knolls = 0.55 * sw_fbm(x * 0.08 + 9.3, z * 0.08 + 9.3, 2) * smooth(10, 18, s)
    return h + np.where(dz > 0, 3.1 * amp * face * back + ridge2 + knolls, 0.0)


def sand(x, z):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    return sand_s(z - shore_x(x), x, z)


def sand1(x, z):
    return float(sand(np.array([x]), np.array([z]))[0])


def shore1(x):
    return float(shore_x(np.array([x]))[0])


SW_T = 4.0
SW_OFF = 1.0
SW_G = 9.81


def sw_h1(n):
    v = np.sin(np.asarray(n, dtype=np.float64) * 127.1 + 11.3) * 43758.5453
    return v - np.floor(v)


def sw_hi(n, salt):
    n = np.asarray(n, dtype=np.int64)
    h = (_u32(n + 4096) * np.uint64(747796405) + np.uint64(salt) * np.uint64(2891336453)) & M32
    h = (((h >> ((h >> np.uint64(28)) + np.uint64(4))) ^ h) * np.uint64(277803737)) & M32
    h = (h >> np.uint64(22)) ^ h
    return h.astype(np.float64) / 4294967295.0


def sw_amp(n, x):
    n = np.asarray(n, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    st = 0.75 + 0.45 * sw_hi(n, 1) + 0.25 * (np.mod(n, 3.0) > 0.5)
    return st * np.clip(0.8 + 0.7 * sw_grad(x * 0.06 + n * 3.7, n * 1.3), 0.3, 1.5)


def tau_x(x):
    x = np.asarray(x, dtype=np.float64)
    return (0.55 * np.sin(x * 0.031 + 0.7) + 0.75 * sw_grad(x * 0.03, np.full_like(x, 1.3))
            + 0.35 * sw_grad(x * 0.09, np.full_like(x, 4.1)))


def tau(s, x):
    d = 0.036 * np.maximum(-np.asarray(s, dtype=np.float64), 0)
    return 15.97 * (np.sqrt(d + 0.3) - 0.5477) * 1.11 + tau_x(x)


def swash(x, t):
    x = np.asarray(x, dtype=np.float64)
    P0 = (t + SW_OFF) / SW_T + tau(0.0, x) / SW_T
    n = np.floor(P0)
    u = P0 - n
    R = (1.3 + 1.5 * sw_amp(n, x)) * (1 + 0.22 * sw_grad(x * 0.16, n * 3.1))
    r = np.where(u < 0.28, R * np.sin(1.5708 * u / 0.28), R * np.power(np.maximum(1 - (u - 0.28) / 0.72, 0), 1.7))
    return r, u, R


LUT_N0, LUT_N1 = 30, 96
LUT_X0, LUT_X1 = -600.0, 600.0
LUT_W = 16384


def lut_x_coords():
    return LUT_X0 + (np.arange(LUT_W) + 0.5) * (LUT_X1 - LUT_X0) / LUT_W


def surf_lut():
    xs = lut_x_coords()
    ns = np.arange(LUT_N0, LUT_N1, dtype=np.float64)
    X, N = np.meshgrid(xs, ns)
    A = sw_amp(N, X)
    G = sw_grad(X * 0.07, N * 2.1)
    R = (1.3 + 1.5 * A) * (1 + 0.22 * sw_grad(X * 0.16, N * 3.1))
    return np.stack([A, G, R, np.ones_like(A)], axis=-1).astype(np.float32)


def shore_lut():
    xs = lut_x_coords()
    return np.stack([shore_x(xs), tau_x(xs), np.zeros_like(xs), np.ones_like(xs)], axis=-1)[None].astype(np.float32)


def sw_wave(i):
    fi = float(i)
    a = 1.5708 + (0.25 + (1.2 - 0.25) * min(fi / 10.0, 1.0)) * (2 * float(sw_h1(fi * 3.1)) - 1)
    k = 6.2831853 / (26.0 * 0.78 ** fi * (0.85 + 0.3 * float(sw_h1(fi * 5.7))))
    amp = 0.26 * 0.72 ** fi
    ph = 6.2831853 * float(sw_h1(fi * 9.3))
    return (math.cos(a), math.sin(a)), k, amp, ph


SW_WAVES = 22

MOTION_KEYS = [[1152, .10], [1920, .28], [2976, .50], [3408, .70], [4008, .85], [4320, .93], [4608, .98], [4932, 1]]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "human_keys.json")) as _fh:
    HUMAN_KEYS = [list(k) for k in json.load(_fh)["keys"]]


def key_curve(keys, f):
    if f <= keys[0][0]:
        return keys[0][1]
    for i in range(1, len(keys)):
        f1, a1 = keys[i]
        f0, a0 = keys[i - 1]
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            return a0 + (a1 - a0) * t * t * (3 - 2 * t)
    return keys[-1][1]


def human_at(f):
    return key_curve(HUMAN_KEYS, f)


def motion_at(f):
    return key_curve(MOTION_KEYS, f)


def sun_el(f):
    if f < 4848:
        return lerp_f(f, 4608, 4847, -.07, -.045)
    if f < 5136:
        if f < 4928:
            return lerp_f(f, 4848, 4928, -.04, -SUN_R)
        return lerp_f(f, 4928, 5135, -SUN_R, .04)
    return lerp_f(f, 5136, 5471, .045, .085)


SUN_H = (-.387 / math.hypot(.387, .922), -.922 / math.hypot(.387, .922))
SUN_R = .0165


def sun_dir(f):
    el = sun_el(f)
    return (SUN_H[0] * math.cos(el), math.sin(el), SUN_H[1] * math.cos(el))


def dawn(f):
    return float(smooth(-.09, .05, sun_el(f)))


def sun_light(f):
    el = sun_el(f)
    vis = min(max((el + SUN_R * .9) / (1.8 * SUN_R), 0), 1)
    k = float(smooth(0, .09, el))
    return [c * 5.5 * vis * vis for c in (1, .42 + .3 * k, .16 + .3 * k)]


def speck_level(f):
    flare = .6 * math.exp(-(f - 4938) / 30) if f >= 4938 else 0
    return (1 + .08 * math.sin((f - 696) * math.pi / 12)) * (1 + flare)


def close_glow(f):
    u = min(max((f - 4944) / 180, 0), 1)
    return .12 - .1 * (u * u * u * (u * (u * 6 - 15) + 10))


def d2_line(f):
    return float(smooth(4846, 4868, f) * (1 - .65 * smooth(5030, 5130, f)))


D2_YAW0 = -1.62


def yaw_of(dx, dz):
    return math.atan2(dx, -dz)


def sun_yaw():
    return yaw_of(*SUN_H)


def shore_pos(up):
    x = -2.0
    z = shore1(x) + up
    return [x, sand1(x, z), z]


def d2_yaw(f):
    bu = (f - 4980) / 36
    body = 0 if f < 4980 else (ez5(bu) * 1.03 if bu < 1 else 1.03 - .03 * ez((f - 5016) / 10))
    return D2_YAW0 + (sun_yaw() - D2_YAW0) * .8 * body


def _norm(v):
    l = math.sqrt(sum(c * c for c in v))
    return [c / l for c in v]


def d2_camera(f):
    at = shore_pos(2)
    u = ez((f - 4848) / 287)
    hd = .215 + .02 * u
    fwd = [-math.sin(hd), -math.cos(hd)]
    rgt = [fwd[1], -fwd[0]]
    dist = 6.6 + (6.0 - 6.6) * u
    cW = [at[0] - fwd[0] * dist + rgt[0] * 1.1, at[2] - fwd[1] * dist + rgt[1] * 1.1]
    roW = [cW[0], sand1(cW[0], cW[1]) + .82, cW[1]]
    dW = _norm([fwd[0], -.012, fwd[1]])
    pu = ez5((f - 4944) / 180)
    ro, d = roW, dW
    if pu > 0:
        yawF = D2_YAW0 + (sun_yaw() - D2_YAW0) * .8
        front = [math.sin(yawF), -math.cos(yawF)]
        a0 = math.atan2(cW[1] - at[2], cW[0] - at[0])
        a1 = math.atan2(front[1], front[0]) - .45
        x = a1 - a0 + math.pi
        da = x - 2 * math.pi * math.floor(x / (2 * math.pi)) - math.pi
        ang = a0 + da * pu
        rad = math.hypot(cW[0] - at[0], cW[1] - at[2]) * (1 - pu) + 2.5 * pu
        cC = [at[0] + rad * math.cos(ang), at[2] + rad * math.sin(ang)]
        ro = [cC[0], max(sand1(cC[0], cC[1]) + .82 + (1.52 - .82) * pu, at[1] + .5), cC[1]]
        head = [at[0], at[1] + 1.6, at[2]]
        hv = [head[i] - ro[i] for i in range(3)]
        side = _norm([-hv[2], 0, hv[0]])
        taC = [head[0] - side[0] * .2, head[1] - .16, head[2] - side[2] * .2]
        dC = _norm([taC[i] - ro[i] for i in range(3)])
        k = ez(pu * 3.5)
        d = _norm([dW[i] + (dC[i] - dW[i]) * k for i in range(3)])
    return {"pos": ro, "dir": d, "lens": 50.0}


D1_FROM = (.9, 20.8)
D1_DIR = (-.07, -.9975)
D1_STEP = .7


def d1_dist(f):
    g = f - 4608
    if f > 4776:
        m = min(f, 4800) - 4776
        g = 168 + m - m * m / 48
    return max(g, 0) * D1_STEP / 12


def d1_pos(f):
    x0 = D1_FROM[0]
    z0 = D1_FROM[1] + shore1(D1_FROM[0])
    D = d1_dist(f)
    x = x0 + D1_DIR[0] * D
    z = z0 + D1_DIR[1] * D
    return [x, sand1(x, z), z]


def d1_yaw():
    return math.atan2(D1_DIR[0], -D1_DIR[1])


def d1_camera(f):
    fp = d1_pos(f - 6)
    back = (-D1_DIR[0], -D1_DIR[1])
    side = (-D1_DIR[1], D1_DIR[0])
    u = ez((f - 4608) / 239)
    dist = 4.6 + 1.0 * u
    so = .7 + .4 * u
    cx = fp[0] + back[0] * dist + side[0] * so
    cz = fp[2] + back[1] * dist + side[1] * so
    K = 35 / 12
    cy = max(sand1(cx, cz) + 1.45, fp[1] + 1.25)
    hx = fp[0] + D1_DIR[0] * 2 - cx
    hz = fp[2] + D1_DIR[1] * 2 - cz
    hl = math.hypot(hx, hz)
    hx /= hl
    hz /= hl
    hdist = math.hypot(fp[0] - cx, fp[2] - cz)
    pitch = math.atan((fp[1] + .85 - cy) / hdist) + .3 / K
    return {"pos": [cx, cy, cz], "dir": _norm([hx, math.tan(pitch), hz]), "lens": 35.0}


D3_YAW = D2_YAW0 + (sun_yaw() - D2_YAW0) * .8


def to_world(l, a):
    return [l[0] * math.cos(a) - l[2] * math.sin(a), l[1], l[0] * math.sin(a) + l[2] * math.cos(a)]


def d3_camera(f):
    at = shore_pos(3.8)
    yaw = D3_YAW
    sitP = ez((f - 5150) / 45)
    u = ez5((f - 5330) / 110)
    drift = max(f - 5440, 0) / 31
    lens = 50 + (32 - 50) * u
    r0 = 5.0 + (3.4 - 5.0) * sitP
    r = r0 * (12.5 / r0) ** u + .3 * drift
    elev = (.17 + .1 * sitP) * (1 - u) + .36 * u
    az = .62 + (.25 - .62) * u
    back = to_world([math.sin(az), 0, math.cos(az)], yaw)
    sb = to_world([0, 0, .4 * sitP], yaw)
    c = [at[0] + sb[0], at[1] + 1.0 + (.42 - 1.0) * sitP, at[2] + sb[2]]
    ro = [c[0] + back[0] * r * math.cos(elev), c[1] + r * math.sin(elev), c[2] + back[2] * r * math.cos(elev)]
    ro[1] = max(ro[1], sand1(ro[0], ro[2]) + .5)
    ahead = (.7 - .1 * sitP) * (1 - u) + 9 * u
    off = to_world([0, 0, -ahead], yaw)
    aim = [c[0] + off[0], c[1] * (1 - u) + .35 * u, c[2] + off[2]]
    d = _norm([aim[i] - ro[i] for i in range(3)])
    return {"pos": ro, "dir": d, "lens": lens}


CAMERAS = {"D1": d1_camera, "D2": d2_camera, "D3": d3_camera}


def wind(f):
    g = .55 + .25 * math.sin(f / 24 * .9) + .15 * math.sin(f / 24 * 2.3 + 1)
    return (.35 * g, 0.0, .9 * g)


def rig_yaw_bl(yaw_v2):
    return math.pi - yaw_v2


def _mix(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def sw_lin(d):
    return [-math.log(max(1 - min(max(c, 0), .995) ** 2.2, 1e-4)) for c in d]


def haze_horizon(f, mu):
    k = dawn(f)
    tw = .5 + .5 * mu
    low = _mix([.58, .64, .71], _mix([.62, .72, .86], [.92, .80, .62], tw * tw), k)
    c = low
    tow = (.5 + .5 * mu) ** 3
    band = _mix([.84, .76, .62], [1., .78, .50], k)
    c = _mix(c, band, tow * (.75 + .15 * k))
    away = (.5 - .5 * mu) ** 2 * (1 - k * .7)
    c = _mix(c, [.40, .46, .60], away * .55 * (1 - k))
    L = sw_lin(c)
    g = float(smooth(-.12, 0., sun_el(f)))
    return [l + b * g * .4 * (.5 + .5 * mu) ** 6 for l, b in zip(L, [1., .5, .2])]
