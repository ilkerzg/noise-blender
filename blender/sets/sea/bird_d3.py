import math
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "lib"))
import seaworld as W
import noise_assets as na

SCALE = 1.4
FOOT = .062
LAND = (-.45, 0.0, -.55)
A0, A1 = (-5.5, 3.4, -7.0), (-2.2, 1.3, -2.4)
FACE = 1.9
DT = 20


def ez(u):
    return W.ez(u)


def flap_phase(f, hz):
    v = f / 24.0 * hz
    return v - math.floor(v)


def mixv(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


FOLD_KEYS = ((5280, 0.0), (5282, .5), (5285, .75), (5292, .97), (5294, 1.0))


def fold_curve(f):
    for (f0, v0), (f1, v1) in zip(FOLD_KEYS, FOLD_KEYS[1:]):
        if f <= f1:
            u = min(max((f - f0) / (f1 - f0), 0.0), 1.0)
            return v0 + (v1 - v0) * u * u * (3 - 2 * u)
    return 1.0


def pose(f, at, yaw):
    f = f - DT
    a0, a1 = A0, A1
    a2 = LAND
    u = min(max((f - 5226.0) / 54.0, 0.0), 1.0)
    uu = 1 - (1 - u) ** 1.6
    bp = mixv(mixv(a0, a1, uu), mixv(a1, a2, uu), uu) if u < 1 else list(LAND)
    on = 1.0 if f >= 5280 else 0.0
    d = mixv([a1[i] - a0[i] for i in range(3)], [a2[i] - a1[i] for i in range(3)], uu)
    byaw = W.yaw_of(d[0], d[2])
    brake = float(W.smooth(5258., 5272., f)) * (1 - on)
    flap = flap_phase(f, 5.) if f < 5246 else (.27 if f < 5258 else flap_phase(f, 6.5))
    settle = ez((f - 5280.) / 10.)
    pitch = (-.12 + (.55 + .12) * brake) * (1 - on)
    spread = 1 - .25 * brake
    tail = brake + (1 - settle) * on
    legs = max(float(W.smooth(5262., 5274., f)), on)
    fold = on * fold_curve(f)
    if on:
        flap = flap_phase(f, 6.5) + (.27 - flap_phase(f, 6.5)) * settle
    hop = ez((f - 5360.) / 6.)
    face = ez((f - 5284.) / 8.)
    by = ((byaw + (FACE - byaw) * face) + (0.0 - (byaw + (FACE - byaw) * face)) * hop) if on else byaw
    tilt = on * (.45 * ez((f - 5298.) / 5.) * (1 - ez((f - 5318.) / 5.))
                 - .4 * ez((f - 5330.) / 5.) * (1 - ez((f - 5346.) / 6.)))
    hpitch = on * .1 * math.sin((f - 5280.) * .21) * (1 - hop)
    lp = list(bp)
    lp[1] += on * .07 * math.sin(math.pi * min(max((f - 5360.) / 6., 0), 1))
    wl = W.to_world(lp, yaw)
    sand = W.sand1(at[0] + wl[0], at[2] + wl[2]) - at[1]
    if on:
        lp[1] = sand + FOOT * SCALE + lp[1]
    else:
        lp[1] = max(lp[1], sand + FOOT * SCALE)
    wp = W.to_world(lp, yaw)
    pos = [at[0] + wp[0], at[1] + wp[1], at[2] + wp[2]]
    props = dict(flap=flap, glide=1.0 if 5246 <= f < 5258 else 0.0, fold=fold, spread=spread, tail=tail, legs=legs,
                 head_tilt=tilt, head_pitch=hpitch, head_yaw=0.0)
    return pos, by + yaw, pitch, props


def stage(scene, rig, at_v2, f0=5136, f1=5471):
    coll = bpy.data.collections.get("BIRD") or bpy.data.collections.new("BIRD")
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    bird = na.add_bird("BIRD_rig", collection=coll, scale=SCALE)
    bird.rotation_mode = "XYZ"
    yaw = W.D3_YAW
    for f in range(f0 - 2, f1 + 3):
        if f < 5226 + DT:
            bird.hide_render = True
            bird.keyframe_insert("hide_render", frame=f)
            for ch in bird.children:
                ch.hide_render = True
                ch.keyframe_insert("hide_render", frame=f)
            continue
        bird.hide_render = False
        bird.keyframe_insert("hide_render", frame=f)
        for ch in bird.children:
            ch.hide_render = False
            ch.keyframe_insert("hide_render", frame=f)
        pos, byaw, pitch, props = pose(f, at_v2, yaw)
        bird.location = W.bl(pos)
        bird.rotation_euler = (-pitch, 0.0, W.rig_yaw_bl(byaw))
        bird.keyframe_insert("location", frame=f)
        bird.keyframe_insert("rotation_euler", frame=f)
        for k, v in props.items():
            if k in bird.keys():
                bird[k] = float(v)
                bird.keyframe_insert(f'["{k}"]', frame=f)
    return bird
