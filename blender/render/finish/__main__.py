import argparse
import json
import time

import cv2

import numpy as np

from . import display, fig_tone, finish_frame, params_for, read_exr, siblings
from .core import LW, lut, porcelain


def report_figures(exr, data, p, target=None):
    d, fp = p["shot"]["display"], p["frame"]
    fc = d.get("fig_curve")
    ex = read_exr(exr, data_path=data or siblings(exr)[0])
    if not fc or "figure" not in ex or not (ex["figure"] > .5).any():
        return
    if target is None:
        target = .92 if p["shot"]["start"] < 1152 else .85
    fig = ex["figure"] > .5
    beauty = ex["Combined"][..., :3][fig]
    xe = float(d.get("expo", 1)) * float(fp.get("expo", 1))
    ff = float(fp.get("fig_expo", 1.))
    fw = float(d.get("fig_white", .87))
    wp = porcelain(fp)
    Ls = display(beauty[None], d, float(fp.get("expo", 1)))[0] @ LW
    scene = lut(np.clip(.5 + (Ls - .5) * 1.12, 0., 1.), p["shot"]["tone_lut"]) if p["shot"].get("tone_lut") else Ls
    l = (beauty @ LW) * xe
    tone = lambda fe: wp * fig_tone(l * fe, fc) * fw + (1. - wp) * scene
    q = lambda t: f"{np.percentile(t, 10):.2f}/{np.percentile(t, 50):.2f}/{np.percentile(t, 95):.2f}"
    now = tone(float(d.get("fig_expo", 1.)) * ff)
    head = f"figures (h {float(fp.get('h', 0)):.2f}, porcelain weight {wp:.2f}): tone p10/p50/p95 {q(now)}"
    if wp < .05:
        print(head + "; human stage: fig_expo has no effect, he is toned by the shot's expo/curve like the rest")
        return
    lo, hi = 1e-3, 1e3
    for _ in range(60):
        m = (lo * hi) ** .5
        lo, hi = (m, hi) if np.percentile(tone(m), 95) < target else (lo, m)
    if np.percentile(tone(1e3), 95) < target or np.percentile(tone(1e-3), 95) > target:
        print(head + f"; fig_expo can't reach p95 {target} at this porcelain weight: tone the man with the shot's expo")
        return
    print(head + f" at fig_expo {d.get('fig_expo', 1.)} x frame {ff}; suggested total fig_expo {lo:.3f} "
          f"(p95 -> {target})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exr")
    ap.add_argument("--shot", required=True)
    ap.add_argument("--frame", type=int, required=True)
    ap.add_argument("-o", "--out", default="/tmp/finish-preview.jpg")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--expo", type=float, help="try an exposure (multiplies the shot's display expo)")
    ap.add_argument("--data", help="the frame's data render (default: the d####.exr / X.data.exr sibling)")
    ap.add_argument("--cam", help="the frame's camera record JSON (default: the X.cam.json sibling)")
    ap.add_argument("--fig-expo", type=float, help="try a figure exposure (replaces the shot's fig_expo)")
    ap.add_argument("--mode", choices=("up", "nearest", "native"), help="pass mode (default: by the EXR's size)")
    a = ap.parse_args()
    p = params_for(a.shot, [a.frame])[str(a.frame)]
    if a.expo:
        p["shot"] = dict(p["shot"], display=dict(p["shot"]["display"], expo=p["shot"]["display"].get("expo", 1) * a.expo))
    if a.fig_expo:
        p["shot"] = dict(p["shot"], display=dict(p["shot"]["display"], fig_expo=a.fig_expo))
    report_figures(a.exr, a.data, p)
    w, h = map(int, a.size.split("x"))
    t0 = time.time()
    cam = json.loads(open(a.cam).read()) if a.cam else None
    rgb = finish_frame(a.exr, a.frame, p, (w, h), a.mode, a.data, cam)
    cv2.imwrite(a.out, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"wrote {a.out} ({time.time() - t0:.2f} s)")


if __name__ == "__main__":
    main()
