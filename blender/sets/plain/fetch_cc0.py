#!/usr/bin/env python3
import fcntl
import json
import os
import urllib.request

OPEN = os.path.expanduser("~/Movies/fal-studio/scene/noise/opening")
CC0 = os.path.join(OPEN, "blender/assets/cc0/polyhaven")
LIB = os.path.join(OPEN, "blender/assets/library.json")
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "noise-v4-plain/1.0 (CC0 asset fetch)"}

TEXTURES = {
    "moon_dusted_03": ("4k", ["Diffuse", "Displacement", "nor_gl", "Rough"], "the pale dust of the plain (A1-A4)"),
    "moon_flat_macro_01": ("2k", ["Diffuse", "Displacement", "nor_gl"], "macro variation of the dust, far plain"),
    "mud_cracked_dry_03": ("4k", ["Diffuse", "Displacement", "nor_gl", "Rough"], "cracked mud plates (A2 end, A3, A4)"),
    "sand_01": ("2k", ["Diffuse", "Displacement", "nor_gl", "Rough"], "the basin's sand (A4 reveal)"),
}
MODELS = {f"moon_rock_0{i}": ("2k", "pale dusted rocks and pebbles scattered on the plain") for i in range(1, 8)}
MODELS["namaqualand_stones_01"] = ("2k", "small stones / pebbles scatter")


def get(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, dst)


def files(aid):
    with urllib.request.urlopen(urllib.request.Request(API + aid, headers=UA)) as r:
        return json.load(r)


def record(entries):
    with open(LIB, "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        lib = json.load(f)
        have = {a["id"] for a in lib["assets"]}
        for e in entries:
            if e["id"] not in have:
                lib["assets"].append(e)
        f.seek(0)
        json.dump(lib, f, indent=1)
        f.truncate()


def main():
    entries = []
    for aid, (res, maps, use) in TEXTURES.items():
        d = files(aid)
        out = {}
        for m in maps:
            ext = "exr" if m == "Displacement" else "jpg"
            url = d[m][res][ext]["url"]
            dst = os.path.join(CC0, aid, os.path.basename(url))
            get(url, dst)
            out[m] = os.path.relpath(dst, os.path.join(OPEN, "blender/assets"))
        entries.append({"id": "ph_" + aid, "kind": "texture", "file": out, "source": "https://polyhaven.com/a/" + aid,
                        "endpoint": None, "request_id": None, "prompt": None, "licence": "CC0",
                        "notes": f"plain: {use}; {res}"})
        print("texture", aid)
    for aid, (res, use) in MODELS.items():
        d = files(aid)
        b = d["blend"][res]["blend"]
        dst = os.path.join(CC0, aid, os.path.basename(b["url"]))
        get(b["url"], dst)
        for rel, inc in b.get("include", {}).items():
            get(inc["url"], os.path.join(CC0, aid, rel))
        entries.append({"id": "ph_" + aid, "kind": "model", "file": os.path.relpath(dst, os.path.join(OPEN, "blender/assets")),
                        "source": "https://polyhaven.com/a/" + aid, "endpoint": None, "request_id": None, "prompt": None,
                        "licence": "CC0", "notes": f"plain: {use}; {res}"})
        print("model", aid)
    record(entries)


if __name__ == "__main__":
    main()
