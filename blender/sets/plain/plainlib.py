import math
import os

import numpy as np

OPEN = os.path.expanduser("~/Movies/fal-studio/scene/noise/opening")
BL = os.path.join(OPEN, "blender")
HERE = os.path.join(BL, "sets/plain")
SET_BLEND = os.path.join(HERE, "plain.blend")
PRINTS_EXR = os.path.join(HERE, "prints.exr")
CC0 = os.path.join(BL, "assets/cc0/polyhaven")

FPS = 24
SHOTS = {"A1": (1152, 1295), "A2": (1296, 1487), "A3": (1488, 1631), "A4": (1632, 1919)}
SUN_AZ = -0.1745
MACH_DIR = (0.78, -0.62)
MACH_D = 1500.0
MACH_POS = (MACH_DIR[0] * MACH_D, MACH_DIR[1] * MACH_D, 0.0)
MACH_ROT_Z = math.atan2(MACH_DIR[0], -MACH_DIR[1]) + math.pi
WIND = (-0.287, 0.958)
EARTH_R = 6.4e6
PB_SL = 0.6
PB_STEP = 12.0


def v2b(p):
    return (p[0], p[2], p[1])


def sstep(a, b, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - a) / (b - a), 0.0, 1.0)
    r = t * t * (3 - 2 * t)
    return float(r) if np.ndim(r) == 0 else r


def plE(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def mix(a, b, t):
    if isinstance(a, (list, tuple)):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a + (b - a) * t


def pbS(f, f0, N):
    t, e = (f - f0) / PB_STEP, N + 2
    if t <= 0:
        return 0.0
    if t >= e:
        return float(N)
    if t < 2:
        return t * t / 4
    if t > e - 2:
        u = e - t
        return N - u * u / 4
    return t - 1


def pbBodyZ(s, N):
    ss = lambda a, b, x: plE((x - a) / (b - a))
    return PB_SL * (s - .5 * ss(0, 1, s) - .5 * ss(N - 1, N, s))


def pbFootZ(j, N):
    return PB_SL * (0 if j <= 0 else (N - 1 if j >= N else j))


def ground_path(y):
    return 0.9 * plE((y - 13.5) / 7)


def fig_y(f):
    if f < 1248:
        return 0.0
    if f < 1524:
        return pbBodyZ(pbS(f, 1248, 21), 21)
    if f < 1656:
        return 12 + .45 * plE((f - 1544) / 19) + .15 * plE((f - 1636) / 18)
    return 12.6 + pbBodyZ(pbS(f, 1656, 13), 13)


CONTACTS_JSON = os.path.join(HERE, "contacts.json")


def contacts():
    if os.path.exists(CONTACTS_JSON):
        import json
        with open(CONTACTS_JSON) as fh:
            cs = json.load(fh)["contacts"]
        return [(c["x"], c["y"], float(c["frame"]), c["kind"], c["side"], c["yaw"]) for c in cs]
    out = []

    def seg(f0, N, y0):
        for j in range(N + 1):
            fr = f0 + 12 * (j + 1) if j < N else f0 + 12 * (N + 2)
            if j == 0:
                if f0 == 1248:
                    out.append((-.085, y0, 1100.0, "foot", "L", 0.))
                    out.append((.085, y0, 1100.0, "foot", "R", 0.))
                continue
            x = -.085 if j % 2 == 1 else .085
            out.append((x, y0 + pbFootZ(j, N), float(fr), "foot", "L" if x < 0 else "R", 0.))

    seg(1248, 21, 0.0)
    out.append((.085, 12.6, 1550.0, "foot", "R", 0.))
    out.append((-.085, 12.44, 1562.0, "knee", "L", 0.))
    out.append((-.085, 12.6, 1652.0, "foot", "L", 0.))
    seg(1656, 13, 12.6)
    return out


def touch():
    import json
    t = None
    if os.path.exists(CONTACTS_JSON):
        with open(CONTACTS_JSON) as fh:
            t = json.load(fh).get("touch")
    x = -.3 if t is None else min(max(t["tip"][0], -.5), .3)
    tip = (x, float(crack_y(x)), float(ground_path(float(crack_y(x)))) + .004)
    off = (0., -.06, .12) if t is None else tuple(w - p for w, p in zip(t["wrist"], t["tip"]))
    return TOUCH_F, tip, off


CRACK_Y = 12.88


def crack_y(x):
    return CRACK_Y + .11 * np.sin(x * 2.3 + .4) + .045 * np.sin(x * 6.7 + 1.) + .02 * np.sin(x * 17.)


def crack_w(x):
    return (.004 + .005 * (.5 + .5 * np.sin(x * 4.1 + 2.))) * (1 - sstep(1.4, 2.6, np.abs(x + .2)))


def speck(f):
    notes = [(1152, 1.0), (1176, .5), (1188, .45), (1200, .6), (1596, .9), (1608, .4), (1620, .45),
             (1848, .8), (1872, .4), (1884, .35), (1896, .55)]
    p = sum(a * math.exp(-(f - n) / 4.5) for n, a in notes if f >= n)
    return (1 + .08 * math.sin((f - 696) * math.pi / 12)) * (1 + p)


TOUCH_F = 1596


def crack_k(f):
    if f < 1460:
        return 0.0
    beat = math.exp(-((f % 12)) / 3.2)
    k = (.3 + .45 * plE((f - 1500) / 50)) * (.72 + .28 * beat) * plE((f - 1460) / 20)
    if f >= TOUCH_F:
        k += .9 * math.exp(-(f - TOUCH_F) / 10) + .25 * beat
    return k * (1 - .6 * plE((f - 1640) / 60))


MOTION_KEYS = [(1152, .10), (1920, .28), (2976, .50)]
ARC_KEYS = [(1152, 0), (1920, .22), (2976, .45), (3648, .62), (4608, .82), (4848, .95), (5471, 1)]


def motion_q(f):
    k = MOTION_KEYS
    if f <= k[0][0]:
        return k[0][1]
    for (f0, a0), (f1, a1) in zip(k, k[1:]):
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            return a0 + (a1 - a0) * t * t * (3 - 2 * t)
    return k[-1][1]


def arc(f):
    K = ARC_KEYS
    if f <= K[0][0]:
        return 0.0

    def slope(j):
        if j <= 0 or j >= len(K) - 1:
            return 0.0
        d0 = (K[j][1] - K[j - 1][1]) / (K[j][0] - K[j - 1][0])
        d1 = (K[j + 1][1] - K[j][1]) / (K[j + 1][0] - K[j][0])
        return 0.0 if d0 * d1 <= 0 else 2 / (1 / d0 + 1 / d1)

    for i in range(1, len(K)):
        f1, a1 = K[i]
        f0, a0 = K[i - 1]
        if f <= f1:
            h = f1 - f0
            t = (f - f0) / h
            t2, t3 = t * t, t * t * t
            return ((2 * t3 - 3 * t2 + 1) * a0 + (t3 - 2 * t2 + t) * h * slope(i - 1) +
                    (-2 * t3 + 3 * t2) * a1 + (t3 - t2) * h * slope(i))
    return 1.0


KEY_AZ0 = {"A1": -1.45, "A2": .15, "A3": .25, "A4": .25}
DUST = {"A1": .5, "A2": 1.0, "A3": .45, "A4": .35}


def state(f, shot):
    az0 = KEY_AZ0[shot]
    sunK = plE((f - 1640) / 240)
    sunEl = -.02 + .16 * plE((f - 1690) / 229)
    keyAz = az0 + (SUN_AZ - az0) * sunK
    keyEl = .5 + (max(sunEl, .03) - .5) * sunK
    return {
        "frame": f, "sunK": sunK, "sunEl": sunEl, "keyAz": keyAz, "keyEl": keyEl, "keySoft": 4 + 10 * sunK,
        "lineK": 1.1 + .35 * math.exp(-max(f - 1152, 0) / 18),
        "warm": min(1, .15 + .25 * plE((f - 1152) / 140) + .25 * plE((f - 1296) / 330) + .35 * plE((f - 1640) / 240)),
        "crack": crack_k(f), "speck": speck(f), "haze": plE((f - 1650) / 200), "dust": DUST[shot],
        "q": motion_q(f), "arc": arc(f),
    }


def az_el_dir(az, el):
    return (math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))


def _keys(keys, f):
    if f <= keys[0][0]:
        return keys[0][1], keys[0][2]
    n = len(keys)
    if f >= keys[-1][0]:
        return keys[-1][1], keys[-1][2]
    i = 0
    while keys[i + 1][0] < f:
        i += 1
    k0, k1, k2, k3 = keys[max(i - 1, 0)], keys[i], keys[i + 1], keys[min(i + 2, n - 1)]
    u = (f - k1[0]) / (k2[0] - k1[0])

    def cr(ia):
        a, b, c, d = k0[ia], k1[ia], k2[ia], k3[ia]
        res = []
        for j in range(3):
            m1 = 0 if i == 0 else (c[j] - a[j]) * (k2[0] - k1[0]) / (k2[0] - k0[0])
            m2 = 0 if i + 2 >= n else (d[j] - b[j]) * (k2[0] - k1[0]) / (k3[0] - k1[0])
            u2, u3 = u * u, u * u * u
            res.append((2 * u3 - 3 * u2 + 1) * b[j] + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * c[j] + (u3 - u2) * m2)
        return res

    return cr(1), cr(2)


PL_A4 = [
    [1632, [.5, .5, 8.8], [0, .7, 16]],
    [1700, [.6, .9, 9.5], [0, 1.4, 22]],
    [1780, [1.2, 2.8, 8.8], [0, 1.2, 40]],
    [1850, [1.6, 4.4, 10.0], [-2, -3, 100]],
    [1919, [1.6, 5.0, 11.0], [-3, -5, 108]]]


def camera(f, shot):
    if shot == "A1":
        e = plE((f - 1152) / 143)
        p, t, foc = mix([-1.25, 1.0, -3.6], [-1.0, 1.04, -2.7], e), mix([2.9, 1.32, 20], [2.4, 1.26, 20], e), 4.17
    elif shot == "A2":
        u = (f - 1296) / 191
        zc = 4.47 + (10.32 - 4.47) * u
        p = [-5.2, .7, zc]
        t, foc = [p[0] + 9.78, .45, zc - 2.08], 2.33
    elif shot == "A3":
        k = plE((f - 1540) / 30)
        p = [-2.21, ground_path(16.03) + .17, 16.03]
        t, foc = mix([-.1, .2, 12.3], [-.1, .34, 12.8], k), 7.08
    else:
        p, t = _keys(PL_A4, f)
        foc = 2.15
    return v2b(p), v2b(t), foc


def _hash(ix, iy, seed=0):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) & 0xFFFFFFFF


def gnoise(x, y, seed=0):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ix, iy = ix.astype(np.int64), iy.astype(np.int64)

    def g(dx, dy):
        a = _hash(ix + dx, iy + dy, seed).astype(np.float64) * (2 * np.pi / 4294967296.0)
        return np.cos(a) * (fx - dx) + np.sin(a) * (fy - dy)

    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uy = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    n00, n10, n01, n11 = g(0, 0), g(1, 0), g(0, 1), g(1, 1)
    return 1.4 * (n00 + ux * (n10 - n00) + uy * (n01 - n00) + ux * uy * (n00 - n10 - n01 + n11))


def fbm(x, y, oct, seed=0):
    s, a, n = 0.0, .5, 0.0
    for i in range(oct):
        s = s + a * gnoise(x, y, seed + i)
        n += a
        a *= .5
        x, y = 2.03 * (.8 * x + .6 * y) + 1.7, 2.03 * (-.6 * x + .8 * y) + 9.2
    return s / n


def eroded(x, y, oct, seed=0):
    h, a = 0.0, .5
    slx, sly = 0.0, 0.0
    e = 1e-3
    for i in range(oct):
        n = gnoise(x, y, seed + 31 * i)
        dx = (gnoise(x + e, y, seed + 31 * i) - n) / e
        dy = (gnoise(x, y + e, seed + 31 * i) - n) / e
        slx, sly = slx + dx, sly + dy
        h = h + a * n / (1 + slx * slx + sly * sly)
        a *= .5
        x, y = 2 * (.8 * x + .6 * y), 2 * (-.6 * x + .8 * y)
    return 2 * h


def rim_y(x, y):
    return y + 4.5 * np.sin(x * .05) + 2.5 * (np.sin(x * .13 + 1.) - math.sin(1.)) + x * x / 3000.


def height(x, y, oct=7, curvature=True):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    zr = rim_y(x, y)
    out = sstep(300., 680., zr)
    basin = -24. * sstep(21., 78., zr) * (1 - out) * (1 - sstep(260., 520., np.abs(x - 30.)))
    h = .9 * sstep(13.5, 20.5, zr) + basin - .9 * out
    w = sstep(22., 32., zr) * (1 - sstep(72., 115., zr))
    if np.any(w > 0):
        h = h + w * 3.2 * eroded(x * .03 + 4.3, zr * .011 + 4.3, oct)
    path = sstep(1.0, 12., np.abs(x))
    h = h + path * (.28 * fbm(x * .013 + 7.1, y * .013 + 7.1, 3, 11) + .05 * fbm(x * .11 + 2.3, y * .11 + 2.3, 2, 23))
    r = np.hypot(x, y)
    az = np.arctan2(x, y)
    ds = np.abs(np.angle(np.exp(1j * (az - SUN_AZ))))
    dm = np.abs(np.angle(np.exp(1j * (az - 2.245))))
    fm = sstep(1300., 2200., r) * sstep(.55, 1.1, ds) * sstep(.3, .5, dm) * (r > 1250)
    if np.any(fm > 0):
        m = fbm(x / 900. + 1.3, y / 900. + 1.3, 4, 41)
        rr = 1 - np.abs(gnoise(x / 320., y / 320., 53) * 1.5)
        h = h + fm * (52. * sstep(-.06, .3, m) * (.55 + .45 * rr * rr) + 9. * eroded(x / 260., y / 260., min(oct, 5), 61))
    if curvature:
        h = h - r * r / (2 * EARTH_R)
    return h


def mud_mask(x, y):
    n = fbm(x * .35 + 3.1, y * .35 + 3.1, 2, 71)
    core = sstep(9.2, 10.8, y + 1.2 * n) * (1 - sstep(16., 18.5, y + 1.5 * n)) * (1 - sstep(4., 9., np.abs(x)))
    n2 = fbm(x * .06 + 5.7, y * .06 + 1.9, 3, 83)
    crust = sstep(11., 15., y + 3 * n2) * sstep(.0, .18, n2 + .05) * (1 - sstep(60., 120., y))
    return np.clip(np.maximum(core, crust), 0, 1)


def basin_mask(x, y):
    zr = rim_y(x, y)
    return sstep(22., 40., zr) * (1 - sstep(400., 650., zr))


def axis_coords(fine_lo, fine_hi, fine, mid_lo, mid_hi, mid, far, growth=1.12):
    pts = list(np.arange(fine_lo, fine_hi + 1e-9, fine))
    x, d = pts[-1], fine
    while x < far:
        d = min(d * growth, mid) if x < mid_hi else d * growth
        x += d
        pts.append(min(x, far))
    x, d = pts[0], fine
    lo = []
    while x > -far:
        d = min(d * growth, mid) if x > mid_lo else d * growth
        x -= d
        lo.append(max(x, -far))
    return np.array(sorted(set(lo[::-1] + pts)))


_GRID = None


def terrain_grid():
    global _GRID
    if _GRID is None:
        xs = axis_coords(-40, 40, .25, -260, 260, 2., 15000., 1.12)
        ys = axis_coords(-30, 45, .25, -200, 280, 2., 15000., 1.12)
        X, Y = np.meshgrid(xs, ys)
        _GRID = (xs, ys, height(X, Y))
    return _GRID


def terrain_at(x, y):
    xs, ys, H = terrain_grid()
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    j = np.clip(np.searchsorted(ys, y) - 1, 0, len(ys) - 2)
    u = np.clip((x - xs[i]) / (xs[i + 1] - xs[i]), 0, 1)
    v = np.clip((y - ys[j]) / (ys[j + 1] - ys[j]), 0, 1)
    return (H[j, i] * (1 - u) * (1 - v) + H[j, i + 1] * u * (1 - v) + H[j + 1, i] * (1 - u) * v + H[j + 1, i + 1] * u * v)


def horizon_el(cam, az, far=14000.):
    d = np.geomspace(20., far, 3000)
    x, y = cam[0] + d * math.sin(az), cam[1] + d * math.cos(az)
    return float(np.max(np.arctan2(terrain_at(x, y) - cam[2], d)))
