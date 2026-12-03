import argparse
import json
import os
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
OPEN = HERE.parent
B = HERE / "build"
W, H = 1920, 1080
FILM_END = 5472
CONT4 = Path(os.environ.get("NOISE_CONT4", B / "cont4"))
V4_MIX = OPEN / "mix" / "v4" / "noise-v4-score.wav"
CONT4_ANIMATIC = B / "cont4-animatic"
KEYS_V4 = (96, 192, 240, 288, 336, 384, 396, 456, 468, 480, 528, 576, 696, 768, 960, 1008, 1152, 1296, 1488, 1632,
           1920, 2064, 2256, 2448, 2688, 2976, 3168, 3408, 3648, 3792, 3936, 4008, 4224, 4320, 4416, 4464, 4608, 4848,
           5136)


def chunk_frames(folder, first, end):
    chunks = sorted(Path(folder).glob("c*-*.mp4"))
    spans = [tuple(map(int, re.match(r"c(\d+)-(\d+)", c.stem).groups())) for c in chunks]
    want = first
    for (lo, hi), c in zip(spans, chunks):
        if hi < first or lo >= end:
            continue
        if lo != want and not (want == first and lo < first):
            raise SystemExit(f"{folder.name}: gap or overlap at {want} (next chunk {c.name})")
        dec = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(c), "-f", "rawvideo", "-pix_fmt", "bgr24",
                                "-vf", "scale=in_color_matrix=bt709:in_range=tv", "-"], stdout=subprocess.PIPE)
        n = 0
        while True:
            buf = dec.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break
            if first <= lo + n < end:
                yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            n += 1
        dec.wait()
        if n != hi - lo + 1:
            raise SystemExit(f"{c.name}: {n} frames, expected {hi - lo + 1}")
        want = hi + 1
        if want >= end:
            return
    raise SystemExit(f"{folder.name}: ends at {want - 1}, expected {end - 1}")


FADES = ((4560, 4607, "out"), (4608, 4631, "in"))


def fade_gain(f):
    for a, b, kind in FADES:
        if a <= f <= b:
            x = (f - a + 1) / (b - a + 1) if kind == "out" else (f - a) / (b - a + 1)
            s = x * x * (3. - 2. * x)
            return 1. - s if kind == "out" else s
    return 1.


def faded(frames, first):
    for i, im in enumerate(frames):
        g = fade_gain(first + i)
        yield im if g >= 1. else np.round(im.astype(np.float32) * g).astype(np.uint8)


BEATS = HERE / "beats.json"
BEATS_DEFAULT = True
BEAT_LIMITS = {"pulse": .04, "shake": 6., "bloom": .5, "push": .015}
BEAT_MAX_DECAY = {"pulse": 48, "shake": 6, "bloom": 48, "push": 24}
OVERSCAN = .01


def load_beats(path=BEATS):
    acc = json.loads(path.read_text())["accents"]
    for e in acc:
        k = e["kind"]
        if (k not in BEAT_LIMITS or not 0 < e["strength"] <= BEAT_LIMITS[k] or not 1 <= e["decay"] <= BEAT_MAX_DECAY[k]
                or not 0 <= e["frame"] < FILM_END or e.get("key", "luma") not in ("luma", "warm")
                or ("at" in e and (len(e["at"]) != 3 or e["at"][2] <= 0))):
            raise SystemExit(f"{path.name}: accent out of bounds: {e}")
    return acc


def beat_env(k, d):
    return (np.exp(-3. * k / d) - np.exp(-3.)) / (1. - np.exp(-3.))


def beat_states(acc):
    st = {}
    for e in acc:
        f0, k, s, d = e["frame"], e["kind"], e["strength"], e["decay"]
        if k == "push":
            for f in range(max(f0 - d, 0), f0):
                u = (f - f0 + d + 1) / d
                v = st.setdefault(f, [0., {}, 1., 0., 0.])
                v[2] = min(v[2] + s * u * u * (3. - 2. * u), 1. + BEAT_LIMITS["push"])
            continue
        rng = np.random.default_rng(f0)
        for i in range(min(d, FILM_END - f0)):
            a = s * beat_env(i, d)
            v = st.setdefault(f0 + i, [0., {}, 1., 0., 0.])
            if k == "pulse":
                v[0] = min(v[0] + a, BEAT_LIMITS["pulse"])
            elif k == "bloom":
                key = e.get("key", "luma"), tuple(e["at"]) if "at" in e else None
                v[1][key] = min(v[1].get(key, 0.) + a, BEAT_LIMITS["bloom"])
            else:
                v[3] += a * .5 * (2. * rng.random() - 1.)
                v[4] += a * .85 * (-1.) ** i * (.75 + .25 * rng.random())
    for v in st.values():
        r = max(np.hypot(v[3], v[4]) / BEAT_LIMITS["shake"], 2. * abs(v[3]) / W / OVERSCAN,
                2. * abs(v[4]) / H / OVERSCAN)
        if r > 1.:
            v[3] /= r
            v[4] /= r
    return st


def beat_bloom(im, mixes):
    small = cv2.resize(im, (W // 4, H // 4), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.
    glow = 0.
    for (key, at), b in mixes.items():
        if key == "warm":
            mx, mn = small.max(2), small.min(2)
            sat = (mx - mn) / np.maximum(mx, 1e-3)
            m = np.clip((mx - .45) / .4, 0., 1.) * np.clip((sat - .3) / .3, 0., 1.) * (small[..., 2] > small[..., 0])
        else:
            lum = small @ np.float32([.0722, .7152, .2126])
            t = min(max(.6, float(np.percentile(lum, 99.5)) - .12), .88)
            m = np.clip((lum - t) / (1. - t), 0., 1.)
        if at:
            x, y, r = (c / 4. for c in at)
            u = np.clip(2. * np.hypot(*np.ogrid[-y:H // 4 - y, -x:W // 4 - x]) / r - 1., 0., 1.)
            m = m * (1. - u * u * (3. - 2. * u))
        hl = small * m[..., None]
        glow = glow + b * (cv2.GaussianBlur(hl, (0, 0), 3) + 2. * cv2.GaussianBlur(hl, (0, 0), 12))
    glow = cv2.resize(np.minimum(glow, 1.), (W, H), interpolation=cv2.INTER_LINEAR)
    return np.round(255. - (255. - im.astype(np.float32)) * (1. - glow)).astype(np.uint8)


def beat_frame(im, lift, blooms, scale, dx, dy):
    if scale != 1. or dx or dy:
        s = scale * (1. + 2. * max(abs(dx) / W, abs(dy) / H))
        m = np.float32([[s, 0., (1. - s) * W / 2. + dx], [0., s, (1. - s) * H / 2. + dy]])
        im = cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT101)
    if blooms:
        im = beat_bloom(im, blooms)
    if lift:
        x = np.arange(256, dtype=np.float32) / 255.
        im = cv2.LUT(im, np.round(255. * np.minimum(x * (1. + lift * (1. - x ** 4)), 1.)).astype(np.uint8))
    return im


def accented(frames, first, acc):
    st = beat_states(acc)
    for i, im in enumerate(frames):
        v = st.get(first + i)
        yield im if v is None else beat_frame(im, *v)


def encode_v4(first, last, animatic=False, mix=None, beats=BEATS_DEFAULT):
    src = CONT4_ANIMATIC if animatic else CONT4
    mix = Path(mix).resolve() if mix else V4_MIX
    if not mix.exists():
        raise SystemExit(f"missing {mix}")
    spans = sorted(tuple(map(int, re.match(r"c(\d+)-(\d+)", c.stem).groups())) for c in src.glob("c*-*.mp4"))
    want = first
    for lo, hi in spans:
        if lo <= want <= hi and (lo == want or want == first):
            want = hi + 1
    if want <= last:
        raise SystemExit(f"{src}: frames {first}-{last} not covered contiguously (missing from {want})")
    n = last - first + 1
    whole = (first, last) == (0, FILM_END - 1)
    name = "noise-v4-animatic" if animatic else "noise-v4"
    if mix != V4_MIX:
        tag = mix.stem.replace("noise-v4-score", "").strip("-_") or mix.stem
        name += f"-{tag}"
    out = B / (f"{name}.mp4" if whole else f"{name}-{first:04d}-{last:04d}.mp4")
    keys = "+".join(f"eq(n,{k - first})" for k in KEYS_V4 if first < k <= last)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-framerate", "24", "-i", "-", "-ss", f"{first / 24:.6f}", "-t", f"{n / 24:.6f}", "-i", str(mix),
           "-map", "0:v", "-map", "1:a", "-frames:v", str(n),
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-x264-params", "open-gop=0"]
    if keys:
        cmd += ["-force_key_frames", f"expr:{keys}", "-forced-idr", "1"]
    cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(out)]
    frames = chunk_frames(src, first, last + 1)
    if beats:
        frames = accented(frames, first, load_beats())
    return out, cmd, faded(frames, first), 120 if whole else 24


def encode(out, cmd, frames, every):
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    sheet = []
    for f, im in enumerate(frames):
        p.stdin.write(np.ascontiguousarray(im).tobytes())
        if f % every == 0:
            sheet.append(cv2.resize(im, (240, 135), interpolation=cv2.INTER_AREA))
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("encode failed")
    cols = 8
    while len(sheet) % cols:
        sheet.append(np.zeros_like(sheet[0]))
    cv2.imwrite(str(out.with_name(out.stem + "-sheet.jpg")),
                np.vstack([np.hstack(sheet[i:i + cols]) for i in range(0, len(sheet), cols)]),
                [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", type=int, default=0, help="first film frame")
    ap.add_argument("--last", type=int, default=FILM_END - 1, help="last film frame")
    ap.add_argument("--animatic", action="store_true", help="from build/cont4-animatic (submit.py --animatic)")
    ap.add_argument("--mix", help="the audio (default mix/v4/noise-v4-score.wav)")
    ap.add_argument("--beats", action=argparse.BooleanOptionalAction, default=BEATS_DEFAULT,
                    help="the beat accents of shader/beats.json")
    a = ap.parse_args()
    if not 0 <= a.first <= a.last < FILM_END:
        raise SystemExit(f"--first/--last must lie in 0..{FILM_END - 1}")
    out, cmd, frames, every = encode_v4(a.first, a.last, a.animatic, a.mix, a.beats)
    encode(out, cmd, frames, every)


if __name__ == "__main__":
    main()
