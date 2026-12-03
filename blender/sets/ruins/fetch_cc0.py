#!/usr/bin/env python3
import fcntl
import json
import os
import sys
import urllib.request

BL = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
DST = os.path.join(BL, "assets/cc0/polyhaven")
LIB = os.path.join(BL, "assets/library.json")
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "noise-v4-ruins/1.0 (fal-studio)"}

TEX_MAPS = ["Diffuse", "nor_gl", "Rough", "Displacement", "AO"]
WANT_TEX = {
    "gravelly_sand": "4k", "coast_sand_01": "2k", "dry_ground_rocks": "4k",
    "rock_08": "4k", "rusty_metal_04": "4k", "rust_coarse_01": "2k",
    "concrete_layers_02": "4k", "aerial_grass_rock": "2k",
}
WANT_MOD = {
    "island_tree_01": "4k", "island_tree_02": "2k", "island_tree_03": "1k", "jacaranda_tree": "1k",
    "tree_small_02": "1k", "shrub_01": "1k", "shrub_03": "1k", "namaqualand_stones_01": "2k",
}


def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, path)
    return True


def files(aid):
    with urllib.request.urlopen(urllib.request.Request(API + aid, headers=UA), timeout=60) as r:
        return json.load(r)


def record(entries):
    with open(LIB + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        lib = json.load(open(LIB)) if os.path.exists(LIB) else {"assets": []}
        have = {a["id"] for a in lib["assets"]}
        for e in entries:
            if e["id"] not in have:
                lib["assets"].append(e)
        tmp = LIB + ".tmp"
        json.dump(lib, open(tmp, "w"), indent=1)
        os.replace(tmp, LIB)


def fetch_texture(aid, res):
    d = files(aid)
    out = {}
    for m in TEX_MAPS:
        if m not in d:
            continue
        fm = d[m][res]
        ext = "jpg" if "jpg" in fm else ("png" if "png" in fm else "exr")
        if m in ("Displacement", "nor_gl") and "png" in fm:
            ext = "png"
        rel = f"{aid}/{aid}_{m.lower()}_{res}.{ext}"
        get(fm[ext]["url"], os.path.join(DST, rel))
        out[m] = rel
    return {"id": f"ph_{aid}", "kind": "texture", "file": f"assets/cc0/polyhaven/{aid}/", "source": f"https://polyhaven.com/a/{aid}",
            "endpoint": None, "request_id": None, "prompt": None, "licence": "CC0",
            "notes": f"ruins, {res}, maps " + ", ".join(sorted(out))}


def fetch_model(aid, res):
    d = files(aid)["blend"][res]["blend"]
    base = os.path.join(DST, aid)
    get(d["url"], os.path.join(base, os.path.basename(d["url"])))
    for rel, v in d.get("include", {}).items():
        get(v["url"], os.path.join(base, rel))
    return {"id": f"ph_{aid}", "kind": "model", "file": f"assets/cc0/polyhaven/{aid}/{os.path.basename(d['url'])}",
            "source": f"https://polyhaven.com/a/{aid}", "endpoint": None, "request_id": None, "prompt": None,
            "licence": "CC0", "notes": f"ruins, {res} blend with textures"}


def main():
    entries = []
    for aid, res in WANT_TEX.items():
        entries.append(fetch_texture(aid, res)); print("tex", aid, flush=True)
    for aid, res in WANT_MOD.items():
        entries.append(fetch_model(aid, res)); print("model", aid, flush=True)
    record(entries)


if __name__ == "__main__":
    main()
