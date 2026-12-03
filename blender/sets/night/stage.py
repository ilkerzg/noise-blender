import json
import math
import os

import numpy as np

SHOTS = {"C5a": (4008, 4223), "C5b": (4224, 4319), "C5c": (4320, 4415), "C5e": (4416, 4463), "C5d": (4464, 4607)}
PI = math.pi
SENSOR_W = 36.0
LAT = math.radians(40.0)
POLE = (0.0, -math.cos(LAT), math.sin(LAT))


def clamp(x, a=0.0, b=1.0):
    return min(max(x, a), b)


def ss(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def mix(a, b, t):
    return a + (b - a) * t


def pulse(x, a, b, c):
    return ss(a, b, x) * (1 - ss(b, c, x))


def lens_mm(K):
    return K * SENSOR_W / (16 / 9) / 2


def v2b(x, y, z):
    return (x, -z, y)


def spring(t, q):
    t = clamp(t)
    k = .12 * (1 - q)
    return t * t * (3 - 2 * t) + k * math.sin(PI * t) * t


MOTION_KEYS = [(1152, .10), (1920, .28), (2976, .50), (3408, .70), (4008, .85), (4320, .93), (4608, .98), (4932, 1)]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "human_keys.json")) as _fh:
    HUMAN_KEYS = [tuple(k) for k in json.load(_fh)["keys"]]


def key_curve(keys, f):
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, a0), (f1, a1) in zip(keys, keys[1:]):
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            return a0 + (a1 - a0) * t * t * (3 - 2 * t)
    return keys[-1][1]


def motion_at(f):
    return key_curve(MOTION_KEYS, f)


def human_at(f):
    return key_curve(HUMAN_KEYS, f)


def _hash(ix, iy, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFF) / float(0xFFFFFF)


def vnoise(x, y, seed=0):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uy = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    ix, iy = ix.astype(np.int64), iy.astype(np.int64)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def fbm(x, y, octaves, seed=0):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    s, a, n = 0.0, .5, 0.0
    c, si = math.cos(.5), math.sin(.5)
    for o in range(octaves):
        s = s + a * vnoise(x, y, seed + 17 * o)
        n += a
        x, y = (c * x - si * y) * 2.03 + 1.7, (si * x + c * y) * 2.03 - 3.1
        a *= .5
    return s / n


def _sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ground(X, Y, detail=True):
    x = np.asarray(X, dtype=np.float64)
    z = -np.asarray(Y, dtype=np.float64)
    zc = z - 6 * np.sin(x * .02)
    h = 14 * np.exp(-zc * zc / 900) - 10 + .8 * (fbm(x * .05, z * .05, 3, 11) - .5)
    h = h - 12 * _sstep(52, 110, x)
    dune = _sstep(55, 75, x)
    h = h + dune * (1.5 * np.sin(x * .12 + z * .05 + 2 * fbm(x * .02, z * .02, 2, 23)) + .05 * np.sin(x * 3.1 + z * .8))
    h = h + 40 * _sstep(120, 900, np.abs(z)) * fbm(x / 500 + 4, z / 500 + 4, 4, 31)
    h = np.maximum(h, -22.0)
    h = np.where(x > 400, h + (-22.5 - h) * _sstep(400, 700, x), h)
    if detail:
        near = np.exp(-np.maximum(np.abs(x - 10) - 60, 0) / 80) * np.exp(-np.maximum(np.abs(z) - 40, 0) / 40)
        h = h + near * (.09 * (fbm(x * .9, z * .9, 3, 41) - .5) + .05 * (vnoise(x * 3.1, z * 3.1, 43) - .5)
                        + .018 * (vnoise(x * 9, z * 9, 47) - .5))
    return h


def ground1(x, y):
    return float(ground(np.array([x]), np.array([y]))[0])


def crest_y(x):
    return -6 * math.sin(.02 * x)


def sun_dir(el, az):
    return (math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))


LIE_XZ = (12.0, 6 * math.sin(.24))
LIE_YAW = PI * .5 + .45


def fig_from_local(fig, yaw, q):
    c, s = math.cos(yaw), math.sin(yaw)
    x, y, z = q
    wx, wz = c * x - s * z, s * x + c * z
    return (fig[0] + wx, fig[1] - wz, fig[2] + y)


def _cam(ro_v2, ta_v2):
    return v2b(*ro_v2), v2b(*ta_v2)


def stage(shot, f):
    fc = f
    q = motion_at(f)
    d = {"shot": shot, "f": f, "q": q, "h": human_at(f), "flat": None, "night_rot": 0.0, "trail": 0.0,
         "dawn": 0.0, "grass_k": .55}
    if shot == "C5a":
        u = (fc - 4008) / 216
        x = -2 + 1.24 * (f - 4008) / 24
        z = 6 * math.sin(x * .02)
        gy = ground1(x, -z)
        figv2 = (x, gy, z)
        yaw = PI * .5
        d["sun_az"] = -1.4
        d["sun_el"] = mix(-.012, -.11, u)
        d["star_k"] = ss(4060, 4200, fc)
        cu = ease(u)
        c = (x + 7.2 - 3.4 * u, 0, z + 4.6 - .8 * cu)
        ro = (c[0], ground1(c[0], -c[2]) + 1.05, c[2])
        ta = (x - 2.2, gy + 1.2, z - 1.4)
        K = 3.333
        d["look_star"] = pulse(f, 4070, 4086, 4130)
    elif shot == "C5b":
        x, z = LIE_XZ
        gy = ground1(x, -z)
        figv2 = (x, gy, z)
        yaw = LIE_YAW
        u = (fc - 4224) / 96
        d["sun_el"], d["sun_az"] = mix(-.11, -.17, u), -1.95
        d["star_k"] = 1.0
        cx, cz = x + .6 - .3 * ease(u), z + 3.4 - .9 * ease(u)
        hi = ease((fc - 4262) / 50)
        ro = (cx, ground1(cx, -cz) + .85 + 1.2 * hi, cz - .6 * hi)
        ta = (x - .3, gy + mix(.75, .15, ease((fc - 4240) / 60)), z - .4 * hi)
        K = 3.333
        d["flat"] = (x, -(z - .2))
    elif shot in ("C5c", "C5e"):
        x, z = LIE_XZ
        gy = ground1(x, -z)
        figv2 = (x, gy, z)
        yaw = LIE_YAW
        u = (fc - 4320) / 144
        el = -.17 - .25 * math.sin(PI * u)
        el = mix(el, -.13, ss(.62, 1, u))
        d["sun_el"] = el
        d["sun_az"] = mix(-1.95, -4.33, u)
        d["star_k"] = 1 - .6 * ss(.8, 1, u)
        d["night_rot"] = 1.6 * ease(u) * 1.1
        d["trail"] = .22 * ss(.05, .5, u) * (1 - ss(.85, 1, u))
        d["grass_k"] = .45
        d["flat"] = (x, -(z - .2))
        d["dawn"] = ss(-.2, -.06, el) * (1 if math.sin(d["sun_az"]) > 0 else 0)
        head = fig_from_local((x, -z, gy), yaw, (0, .2, .85))
        d["head_v2"] = head
        if shot == "C5c":
            hv = (head[0], head[2], -head[1])
            ro = (hv[0] - .45, ground1(hv[0] - .45, -(hv[2] - .2)) + .4, hv[2] - .2)
            ta = (ro[0] + .42, ro[1] + .62, ro[2] + .66)
            K = 2.6
            d["lift"] = spring((f - 4372) / 22, q) * (1 - ease((f - 4412) / 22))
        else:
            uu = (fc - 4416) / 48
            cd = (-math.sin(yaw), math.cos(yaw))
            sd = (-cd[1], cd[0])
            hv = (head[0], head[2], -head[1])
            k = .12 - .03 * ease(uu)
            ro = (hv[0] - cd[0] * k + sd[0] * .1, hv[1] + 1.05 - .12 * ease(uu), hv[2] - cd[1] * k + sd[1] * .1)
            ta = (hv[0] + cd[0] * .02, hv[1] + .02, hv[2] + cd[1] * .02)
            K = 4.2
            d["grass_k"] = .3
            d["turn"] = spring((f - 4436) / 16, q)
            d["blink"] = 1 - ss(0, 3, abs(f - 4426))
            d["rake"] = .4 + .6 * ease((fc - 4416) / 40)
    elif shot == "C5d":
        x0, z0 = LIE_XZ
        u = (fc - 4464) / 144
        gy = ground1(x0, -z0)
        figv2 = (x0, gy, z0)
        yaw = LIE_YAW
        d["sun_el"], d["sun_az"] = mix(-.13, -.075, u), mix(-4.33 + 2 * PI, 1.7, ease(u))
        d["star_k"] = .4 * (1 - ss(0, .6, u))
        d["night_rot"] = 1.6 * 1.1
        d["dawn"] = 1.0
        d["grass_k"] = .3
        d["flat"] = (x0, -(z0 - .2))
        cx = x0 - 4.6 + 1.6 * u
        ro = (cx, ground1(cx, -(z0 - .8)) + .95, z0 - .8)
        ta = (x0 + 4, gy + .8, z0 + .3)
        K = 3.333
    else:
        raise KeyError(shot)
    d["fig"] = v2b(*figv2)
    d["rot_z"] = PI - yaw
    cam, tgt = _cam(ro, ta)
    d["cam"], d["tgt"], d["K"], d["lens"] = cam, tgt, K, lens_mm(K)
    if shot in ("C5c", "C5e"):
        d["head"] = d.pop("head_v2")
    return d


BEATS = {
    "C5a": {"what": "a slow, easy walk east along the grassy ridge crest in the afterglow, a step on every beat (12 f), "
                    "right heel 4008; at the evening star he lifts his face to it and slows a touch (look up 4070-4086, "
                    "holds, back by 4130), right arm drifts out a little with the look",
            "steps": list(range(4008, 4223, 12)), "look_up": [4070, 4086, 4130]},
    "C5b": {"what": "walks in (still mid-stride at 4224), stops (4228, feet together by ~4236), sits down in the grass "
                    "where he stopped (4230-4262, soft landing 4256: knees up, hands behind), leans back onto his "
                    "elbows (4276) and lies back flat (4290), looking up; breathing",
            "stop": 4228, "sit": [4230, 4256, 4262], "elbows": 4276, "lie": 4290},
    "C5c": {"what": "lies on his back in the grass, still, breathing; lifts his RIGHT hand to the stars, arm straight up, "
                    "fingers opening as if to touch them (rise 4372-4394), holds with small finger play, lowers it "
                    "(4412-4434, continues into C5e)", "lift": [4372, 4394, 4412, 4434]},
    "C5e": {"what": "lying, the right arm just come down; he blinks (4426), his eyes then his head turn a little toward "
                    "the dawn light on his right/east (eyes lead 4430-4438, head 4436-4452); breathing",
            "blink": 4426, "turn": [4430, 4436, 4452]},
    "C5d": {"what": "lying as C5e leaves him (no getting up: C5e's crane continues, no cut at 4464); the head settles "
                    "~4 deg further toward the light (4486-4540), a slow small smile (4470-4500), a deep breath (4492), "
                    "slow blinks (4486, half 4530), eyes on the dawn; breathing",
            "smile": [4470, 4500], "breath": 4492, "blinks": [4486, 4530]},
}


def staging_notes(step=4):
    out = {"space": "Blender metres, Z up; story-east +X, story-north -Y. The man's rig: the motion pipeline convention "
                    "(rig-local, feet centred on 0 at the action's first frame, facing -Y). Each shot puts the rig at "
                    "identity under CHAR_ROOT, CHAR_ROOT at `anchor` (xyz) turned by `rot_z` about Z. `path`: where the "
                    "figure origin (between the feet) should be, in CHAR_ROOT space, per frame (front = -Y). "
                    "`ground`: heights in CHAR_ROOT space on a grid (x across, y along), for the feet.",
           "source": "OPEN/shader/src/glsl/scenes/nature_night.glsl (v2), ported in blender/sets/night/stage.py",
           "shots": {}}
    for shot, (a, b) in SHOTS.items():
        s0 = stage(shot, a)
        ax, ay, az = s0["fig"]
        if shot in ("C5c", "C5e", "C5d"):
            ax, ay, az = stage("C5b", 4319)["fig"]
        rz = stage(shot, a)["rot_z"] if shot != "C5d" else stage("C5b", 4319)["rot_z"]
        c, s = math.cos(-rz), math.sin(-rz)
        path = {}
        for f in range(a, b + 1, step):
            p = stage(shot, f)
            dx, dy = p["fig"][0] - ax, p["fig"][1] - ay
            path[f] = [round(c * dx - s * dy, 3), round(s * dx + c * dy, 3), round(p["fig"][2] - az, 3),
                       round(p["rot_z"] - rz, 4)]
        xs = np.arange(-3, 3.01, .25)
        ys = np.arange(-4, 16.01, .25) if shot == "C5a" else np.arange(-3, 3.01, .25)
        GX, GY = np.meshgrid(xs, ys)
        cc, sc = math.cos(rz), math.sin(rz)
        WX, WY = ax + cc * GX - sc * GY, ay + sc * GX + cc * GY
        H = ground(WX, WY) - az
        out["shots"][shot] = {
            "frames": [a, b], "q": [round(motion_at(a), 3), round(motion_at(b), 3)],
            "h": [round(human_at(a), 3), round(human_at(b), 3)],
            "anchor": [round(ax, 4), round(ay, 4), round(az, 4)], "rot_z": round(rz, 5),
            "beats": BEATS[shot], "path_every": step, "path_xyz_dyaw": path,
            "ground": {"x": xs.round(3).tolist(), "y": ys.round(3).tolist(), "z": H.round(4).tolist()},
        }
    return out


def v2_expo(shot, f):
    if shot == "C5e":
        return 1.9
    s = stage(shot, f)
    el, az = s["sun_el"], s["sun_az"]
    day = ss(-.2, .0, el)
    pre = ss(-.2, -.06, el) * (1.0 if math.cos(el) * math.sin(az) >= 0 else 0.0)
    return mix(2.6, 1.15, max(day, pre))


def write_expo(path):
    out = {sh: {str(f): round(v2_expo(sh, f), 4) for f in range(a, b + 1)} for sh, (a, b) in SHOTS.items()}
    a, b = SHOTS["C5d"]
    step = v2_expo("C5e", a - 1) - v2_expo("C5d", a)
    for f in range(a, b + 1):
        out["C5d"][str(f)] = round(v2_expo("C5d", f) + step * (1 - ss(a - 1, a + 24, f)), 4)
    with open(path, "w") as fh:
        json.dump(out, fh)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "staging.json"), "w") as fh:
        json.dump(staging_notes(), fh, indent=1)
    write_expo(os.path.join(here, "expo.json"))
    for sh, (a, b) in SHOTS.items():
        for f in (a, (a + b) // 2, b):
            s = stage(sh, f)
            print(sh, f, "fig", [round(v, 2) for v in s["fig"]], "rz %.2f" % s["rot_z"], "cam",
                  [round(v, 2) for v in s["cam"]], "tgt", [round(v, 2) for v in s["tgt"]], "lens %.1f" % s["lens"],
                  "sun %.3f %.2f" % (s["sun_el"], s["sun_az"]), "stars %.2f" % s["star_k"])
