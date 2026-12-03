import json
import math
from pathlib import Path

import cv2
import numpy as np

from .core import FAR, LW, coc_sigma, finish_passes, porcelain

HERE = Path(__file__).resolve().parent
PARAMS_DIR = HERE.parent / "finish_params"
SHOTS_DIR = HERE.parents[1] / "shots"
MIST_DEPTH = 1000.0
DISPLAY_KEYS = {"mode", "k", "expo", "gamma", "s", "fig_gain", "fig_expo", "fig_curve", "fig_white", "halo_k", "ink_texture", "black", "local_contrast", "man_expo"}

__all__ = ["porcelain", "fig_tone", "finish_frame", "params_for", "read_exr", "passes_from_exr", "display", "finish_passes"]


def params_for(shot, frames, params_dir=None, shots_dir=None):
    doc = json.loads((Path(params_dir or PARAMS_DIR) / f"{shot}.json").read_text())
    side = Path(shots_dir or SHOTS_DIR) / f"{shot}.display.json"
    over = json.loads(side.read_text()) if side.exists() else {}
    base = dict(doc["shot"])
    base["display"] = dict(base["display"], **{k: v for k, v in over.items() if k in DISPLAY_KEYS})
    base.setdefault("display", {}).setdefault("fig_gain", 1. / .87)
    base["ink_unit_m"] = over.get("ink_unit_m", 1.0)
    if "vp" in over:
        base["vp"] = over["vp"]
    out = {}
    for f in frames:
        fp = doc["frames"].get(str(f))
        if fp is None:
            raise KeyError(f"frame {f} is not in shot {shot}")
        ef = over.get("expo_frames", {}).get(str(f))
        if ef is not None:
            fp = dict(fp, expo=fp.get("expo", 1.0) * float(ef))
        ff = over.get("fig_expo_frames", {}).get(str(f))
        if ff is not None:
            fp = dict(fp, fig_expo=float(ff))
        lf = over.get("local_contrast_frames", {})
        if str(f) in lf:
            fp = dict(fp, local_contrast=lf[str(f)])
        out[str(f)] = {"shot": base, "frame": fp}
        if over.get("pass_mode"):
            out[str(f)]["pass_mode"] = over["pass_mode"]
    return out


DATA_LAYER = "NOISE_DATA"


def _exr_layers(path):
    import OpenEXR
    layers = {}
    with OpenEXR.File(str(path), separate_channels=True) as f:
        for part in f.parts:
            for name, ch in part.channels.items():
                parts = name.rsplit(".", 2)
                if len(parts) == 3:
                    layers.setdefault(parts[0], {}).setdefault(parts[1], {})[parts[2]] = ch.pixels
    return layers


def read_exr(path, data_layer=True, data_path=None):
    layers = _exr_layers(path)
    beauty = next((l for l, ps in layers.items() if l != DATA_LAYER and "Combined" in ps), None)
    if beauty is None:
        raise ValueError(f"{path}: no beauty layer with Combined")
    groups = dict(layers[beauty])
    if data_path is not None:
        dl = _exr_layers(data_path)
        src = dl.get(DATA_LAYER) or next(iter(dl.values()))
        groups.update({p: cs for p, cs in src.items() if p != "Combined"})
    elif data_layer and DATA_LAYER in layers:
        groups.update({p: cs for p, cs in layers[DATA_LAYER].items() if p != "Combined"})
    out = {}
    for p, cs in groups.items():
        order = [c for c in ("R", "G", "B", "A", "X", "Y", "Z", "V") if c in cs] or sorted(cs)
        if p in ("Combined", "amber"):
            order = [c for c in ("R", "G", "B") if c in cs]
        arrs = [np.asarray(cs[c], np.float32) for c in order]
        out[p] = arrs[0] if len(arrs) == 1 else np.stack(arrs, -1)
    return out


def siblings(exr_path):
    p = Path(exr_path)
    stem = p.name[:-4] if p.name.endswith(".exr") else p.stem
    data, cams = [p.with_name(stem + ".data.exr")], [p.with_name(stem + ".cam.json")]
    if stem.startswith("f") and stem[1:].isdigit():
        n = int(stem[1:])
        for w in sorted({len(stem) - 1, 4, 5, 6, 7}):
            data.insert(0, p.with_name(f"d{n:0{w}d}.exr"))
            cams.append(p.with_name(f"f{n:0{w}d}.cam.json"))
    d = next((x for x in data if x.exists()), None)
    c = next((x for x in cams if x.exists()), None)
    return d, c


def fig_tone(lum, fc):
    lift, knee, k = float(fc[0]), float(fc[1]), float(fc[2])
    g = float(fc[3]) if len(fc) > 3 else 1.
    y = np.maximum(lum, 0.) * k
    if g != 1.:
        y = np.power(y, g)
    sh = np.where(y < knee, y, knee + (1. - knee) * (1. - np.exp(-(y - knee) / max(1. - knee, 1e-3))))
    return np.clip(lift + (1. - lift) * sh, 0., 1.).astype(np.float32)


def display(beauty, d, expo=1.0):
    mode = d.get("mode", "lum")
    x = np.maximum(beauty, 0.) * np.float32(expo * d.get("expo", 1.0))
    if mode == "lum":
        lum = x @ LW
        L = 1. - np.exp(-float(d.get("k", 1.5)) * lum)
        return np.where((lum > 1e-5)[..., None], x * (L / np.maximum(lum, 1e-5))[..., None], 0.).astype(np.float32)
    if mode == "aces":
        c = np.clip(x * (2.51 * x + .03) / (x * (2.43 * x + .59) + .14), 0., 1.)
        return np.power(c, 1. / 2.2).astype(np.float32)
    if mode == "expgamma":
        dd = np.power(1. - np.exp(-float(d.get("k", .86)) * x), 1. / float(d.get("gamma", 2.2)))
        s = float(d.get("s", 0.))
        return (dd + (dd * dd * (3. - 2. * dd) - dd) * s).astype(np.float32)
    raise ValueError(f"display mode {mode!r}")


def undisplay(E, d, expo=1.0):
    mode = d.get("mode", "lum")
    xs = np.geomspace(1e-6, 1e3, 4096).astype(np.float32)
    scale = np.float32(expo * d.get("expo", 1.0))
    E = np.clip(np.asarray(E, np.float32), 0., 1.)
    if mode == "lum":
        k = float(d.get("k", 1.5))
        L = E @ LW
        lum = -np.log(np.maximum(1. - L, 1e-4)) / k
        x = np.where((L > 1e-6)[..., None], E * (lum / np.maximum(L, 1e-6))[..., None], 0.)
        return (x / scale).astype(np.float32)
    ys = display(np.repeat(xs[:, None], 3, 1), dict(d, expo=1.0), 1.0)[:, 0]
    ys = np.maximum.accumulate(ys)
    return (np.interp(E, ys, xs) / scale).astype(np.float32)


def figure_tone(E3, beauty, w, shot, fp):
    d = shot["display"]
    fe = float(d.get("fig_expo", 1.0)) * float(fp.get("fig_expo", 1.0))
    fc = d.get("fig_curve")
    if fc:
        x = np.maximum(beauty, 0.) * np.float32(float(d.get("expo", 1.0)) * float(fp.get("expo", 1.0)) * fe)
        lum = x @ LW
        t = fig_tone(lum, fc)
        Lp = .5 + (t - .5) / 1.12
        Ef = np.where((lum > 1e-6)[..., None], x * (Lp / np.maximum(lum, 1e-6))[..., None], Lp[..., None])
        Ef = Ef * np.minimum(1., .97 / np.maximum(Ef.max(-1, keepdims=True), 1e-6))
        E3 += (Ef - E3) * (w * porcelain(fp))
        me = float(d.get("man_expo", 1.0))
        if me != 1.:
            Em = display(beauty, d, float(fp.get("expo", 1.0)) * me)
            E3 += (Em - E3) * (w * (1. - porcelain(fp)))
        return
    if fe != 1.:
        Ef = display(beauty, d, float(fp.get("expo", 1.0)) * fe)
        E3 += (Ef - E3) * w
    g = float(d.get("fig_gain", 1. / .87))
    if g != 1.:
        E3 *= (1. + (g - 1.) * w)


def figure_coverage(fig, k=1.):
    f = np.clip(np.ascontiguousarray(fig, np.float32), 0., 1.)
    if not f.any():
        return f, np.ones_like(f)
    fb = cv2.GaussianBlur(f, (0, 0), max(.5, 2. * k), borderType=cv2.BORDER_REPLICATE)
    r = max(1, int(round(16. * k)))
    lvl = cv2.dilate(fb, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    lvl = cv2.GaussianBlur(lvl, (0, 0), 8. * k, borderType=cv2.BORDER_REPLICATE)
    lvl = np.maximum(lvl, .08)
    on = f > 0.
    return (np.where(on, np.clip(fb / lvl, 0., 1.), 0.).astype(np.float32),
            np.where(on, lvl, 1.).astype(np.float32))


PASS_MODES = ("up", "nearest", "native")


def passes_from_exr(ex, params, out_size=(1920, 1080), mode=None, camera=None):
    shot, fp = params["shot"], params["frame"]
    mode = mode or params.get("pass_mode") or default_mode(ex, out_size)
    if mode not in PASS_MODES:
        raise ValueError(f"pass mode {mode!r} not in {PASS_MODES}")
    ss = 1 if mode == "native" else 2
    W, H = out_size[0] * ss, out_size[1] * ss
    data_interp = cv2.INTER_NEAREST if mode == "nearest" else cv2.INTER_LINEAR

    def fit(a, interp=cv2.INTER_LINEAR):
        a = np.ascontiguousarray(a, np.float32)
        if a.shape[:2] != (H, W):
            interp = interp if a.shape[0] < H else cv2.INTER_AREA
            a = cv2.resize(a, (W, H), interpolation=interp)
        return np.flipud(a)
    zeros = np.zeros((H, W), np.float32)
    beauty = fit(ex["Combined"][..., :3])
    fig, flvl = (figure_coverage(fit(ex["figure"], data_interp), H / 2160.) if "figure" in ex
                 else (zeros, np.ones_like(zeros)))
    E = np.empty((H, W, 4), np.float32)
    E[..., :3] = display(beauty, shot["display"], float(fp.get("expo", 1.0)))
    b = float(shot["display"].get("black", 0.))
    if b > 0.:
        Ls = E[..., :3] @ LW
        E[..., :3] *= (np.maximum(Ls - b, 0.) / (1. - b) / np.maximum(Ls, 1e-6))[..., None]
    if "figure" in ex:
        figure_tone(E[..., :3], beauty, np.clip(fig, 0., 1.)[..., None], shot, fp)
    if "local_arc" in ex:
        la = fit(ex["local_arc"], data_interp)
        la = la / flvl
        E[..., 3] = 1. - np.clip(la, 0., 1.)
    else:
        E[..., 3] = 1.
    mist = fit(ex["Mist"], data_interp)
    t = mist * (MIST_DEPTH / float(shot.get("ink_unit_m", 1.0)))
    D = np.where(mist >= .9999, 1., np.clip(np.log1p(t) / math.log(1. + FAR), 0., 1.)).astype(np.float32)
    N = fit(ex["Normal"][..., :3], data_interp)
    n = np.linalg.norm(N, axis=-1, keepdims=True)
    N = np.where(n > .05, N / np.maximum(n, 1e-6), 0.).astype(np.float32)
    A = None
    if fp.get("color_on"):
        A = np.zeros((H, W, 4), np.float32)
        if "amber" in ex:
            A[..., :3] = fit(ex["amber"][..., :3])
        if "amber_a" in ex:
            A[..., 3] = fit(ex["amber_a"])
    dof = None
    if camera and camera.get("use_dof") and "Depth" in ex:
        z = fit(ex["Depth"], cv2.INTER_NEAREST)
        dof = coc_sigma(z, camera, W, H)
    return E, D, N, fig, A, ss, dof


def default_mode(ex, out_size):
    h = ex["Combined"].shape[0]
    return "up" if h >= 2 * out_size[1] else LOWRES_MODE


LOWRES_MODE = "nearest"


def finish_frame(exr_path, frame, params, out_size=None, mode=None, data_exr=None, camera=None):
    from .slim import read_meta
    out_size = tuple(out_size or params.get("out_size") or (1920, 1080))
    if params.get("display_only") is True:
        b = np.ascontiguousarray(read_exr(exr_path)["Combined"][..., :3], np.float32)
        if b.shape[:2] != (out_size[1], out_size[0]):
            b = cv2.resize(b, out_size, interpolation=cv2.INTER_AREA if b.shape[0] > out_size[1] else cv2.INTER_LINEAR)
        E = display(b, params["shot"]["display"], float(params["frame"].get("expo", 1.0)))
        return np.round(np.clip(E, 0., 1.) * 255.).astype(np.uint8)
    if data_exr is None or camera is None:
        d, c = siblings(exr_path)
        data_exr = data_exr or d
        if camera is None and c is not None:
            camera = json.loads(Path(c).read_text())
    hcam, sharp = read_meta(exr_path)
    camera = camera or hcam
    ex = read_exr(exr_path, data_path=data_exr)
    if params.get("display_only") == "fig":
        E = passes_from_exr(ex, params, out_size, "native", None)[0]
        return np.ascontiguousarray(np.flipud(np.round(np.clip(E[..., :3], 0., 1.) * 255.).astype(np.uint8)))
    E, D, N, FIG, A, ss, dof = passes_from_exr(ex, params, out_size, mode, camera)
    del ex
    col = finish_passes(E, D, N, FIG, A, int(frame), params["shot"], params["frame"], ss=ss, dof=dof,
                        dof_in_data=data_exr is None and not sharp)
    return np.ascontiguousarray(np.flipud(np.round(col * 255.).astype(np.uint8)))
