#!/usr/bin/env python3
import gzip
import os
import sys
import urllib.request
from pathlib import Path

BLENDER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BLENDER / "lib"))
import noise_assets as na

NASA = na.CC0 / "nasa"
MODELS = ["grass_medium_01", "grass_medium_02", "grass_bermuda_01", "dandelion_01", "celandine_01", "shrub_03",
          "periwinkle_plant", "rock_07", "rock_09", "boulder_01", "stone_01", "rock_moss_set_01", "rock_moss_set_02"]
TEXTURES = {"forrest_ground_01": "4k",
            "aerial_grass_rock": "2k",
            "coast_sand_01": "2k",
            "lichen_rock": "2k"}


def get(url, dst, tries=4):
    if dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    for _ in range(tries):
        have = tmp.stat().st_size if tmp.exists() else 0
        req = urllib.request.Request(url, headers={**na.UA, **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(req, timeout=900) as r, open(tmp, "ab" if have else "wb") as f:
                total = int(r.headers.get("Content-Range", "/0").split("/")[-1] or 0) or int(r.headers["Content-Length"])
                if r.status == 200 and have:
                    f.seek(0); f.truncate()
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
        except OSError as e:
            print("  retry", url, e)
            continue
        if tmp.stat().st_size == total:
            os.replace(tmp, dst)
            return
    raise RuntimeError(f"incomplete download {url}")


def milkyway():
    p = NASA / "milkyway_2020_8k.exr"
    get("https://svs.gsfc.nasa.gov/vis/a000000/a004800/a004851/milkyway_2020_8k.exr", p)
    na.library_add({"id": "nasa/milkyway_2020_8k", "kind": "texture/sky", "file": na.rel(p),
                    "source": "https://svs.gsfc.nasa.gov/4851", "endpoint": None, "request_id": None, "prompt": None,
                    "licence": "public domain (NASA SVS)",
                    "notes": "Deep Star Maps 2020: the Milky Way's diffuse light without the stars; equirectangular, "
                             "celestial (RA 0h at the centre, RA increasing left), linear EXR. night's night sky."})


def hipparcos():
    p = NASA / "hip_v85.csv"
    if not p.exists():
        raw = gzip.decompress(urllib.request.urlopen(urllib.request.Request(
            "https://heasarc.gsfc.nasa.gov/FTP/heasarc/dbase/tdat_files/heasarc_hipparcos.tdat.gz", headers=na.UA),
            timeout=600).read()).decode("latin-1")
        lines = raw.splitlines()
        fields = next(l for l in lines if l.startswith("line[1]")).split("=", 1)[1].split()
        ix = {k: fields.index(k) for k in ("ra", "dec", "vmag", "bv_color")}
        rows = []
        for l in lines[lines.index("<DATA>") + 1:]:
            if l.startswith("<END>"):
                break
            c = l.split("|")
            try:
                vm = float(c[ix["vmag"]])
            except ValueError:
                continue
            if vm <= 8.5:
                bv = c[ix["bv_color"]].strip()
                rows.append(f"{c[ix['ra']].strip()},{c[ix['dec']].strip()},{vm:.2f},{float(bv) if bv else .6:.3f}")
        NASA.mkdir(parents=True, exist_ok=True)
        p.write_text("ra,dec,vmag,bv\n" + "\n".join(rows) + "\n")
        print("hipparcos:", len(rows), "stars")
    na.library_add({"id": "nasa/hipparcos_v85", "kind": "texture/starcatalog", "file": na.rel(p),
                    "source": "https://heasarc.gsfc.nasa.gov/W3Browse/all/hipparcos.html", "endpoint": None,
                    "request_id": None, "prompt": None,
                    "licence": "public domain (ESA Hipparcos main catalogue via NASA HEASARC)",
                    "notes": "V <= 8.5: ra/dec (deg, ICRS), V, B-V. night's star field and star trails."})


def main():
    for m in MODELS:
        print("model", m, na.fetch_model(m, "2k"))
    for t, res in TEXTURES.items():
        print("texture", t, sorted(na.fetch(f"ph:{t}", res)["maps"]))
    milkyway()
    hipparcos()


if __name__ == "__main__":
    main()
