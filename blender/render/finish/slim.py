import argparse
import json
import os
from pathlib import Path

import numpy as np

DATA = "NOISE_DATA"
_DATA_PASSES = (("Mist", "Z"), ("Depth", "Z"), ("Normal", "XYZ"), ("figure", "X"), ("amber", "RGB"), ("amber_a", "X"),
                ("local_arc", "X"))
DEPTH_MAX = 6e4


def write_slim(beauty_exr, out, data_exr=None, camera=None):
    import OpenEXR
    from . import DATA_LAYER, _exr_layers
    layers = _exr_layers(beauty_exr)
    beauty = next((l for l, ps in layers.items() if l != DATA_LAYER and "Combined" in ps), None)
    if beauty is None:
        raise ValueError(f"{beauty_exr}: no beauty layer with Combined")
    if data_exr is not None:
        dl = _exr_layers(data_exr)
        data = dl.get(DATA_LAYER) or next(iter(dl.values()))
    else:
        data = layers.get(DATA_LAYER) or layers[beauty]
    kb = {f"{beauty}.Combined.{c}": np.asarray(layers[beauty]["Combined"][c]).astype(np.float16) for c in "RGB"}
    kd = {}
    for p, chans in _DATA_PASSES:
        if p not in data:
            continue
        for c in chans:
            if c not in data[p]:
                continue
            v = np.asarray(data[p][c])
            if p == "Mist":
                kd[f"{DATA}.{p}.{c}"] = v.astype(np.float32)
            elif p == "Depth":
                kd[f"{DATA}.{p}.{c}"] = np.minimum(v, DEPTH_MAX).astype(np.float16)
            else:
                kd[f"{DATA}.{p}.{c}"] = v.astype(np.float16)
    hb = {"compression": OpenEXR.DWAA_COMPRESSION, "type": OpenEXR.scanlineimage}
    if camera is not None:
        hb["noise_camera"] = json.dumps(camera)
    if data_exr is not None:
        hb["noise_data_sharp"] = "1"
    hd = {"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    OpenEXR.File([OpenEXR.Part(hb, kb, name=beauty), OpenEXR.Part(hd, kd, name=DATA)]).write(str(tmp))
    os.replace(tmp, out)
    return out.stat().st_size


def read_meta(path):
    import OpenEXR
    cam, sharp = None, False
    with OpenEXR.File(str(path)) as f:
        for part in f.parts:
            h = part.header
            if "noise_camera" in h:
                cam = json.loads(h["noise_camera"])
            if str(h.get("noise_data_sharp", "")) == "1":
                sharp = True
    return cam, sharp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exr")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--data", help="the frame's separate data render (d####.exr), if any")
    ap.add_argument("--cam", help="the frame's camera record JSON (default: the f####.cam.json / X.cam.json sibling)")
    a = ap.parse_args()
    from . import siblings
    d, c = siblings(a.exr)
    cam = json.loads(Path(a.cam or c).read_text()) if (a.cam or c) else None
    n = write_slim(a.exr, a.out, a.data or d, cam)
    print(f"wrote {a.out} ({n / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
