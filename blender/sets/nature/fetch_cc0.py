#!/usr/bin/env python3
import fcntl
import json
import os
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CC0 = os.path.join(ROOT, "assets", "cc0", "polyhaven")
LIB = os.path.join(ROOT, "assets", "library.json")
API = "https://api.polyhaven.com"

MODELS = [
    ("island_tree_01", "tree", "4k", "clearing ring (C3), hedgerows (shared with ruins)"),
    ("island_tree_02", "tree", "2k", "clearing ring (C3), hedgerows"),
    ("island_tree_03", "tree", "2k", "clearing ring (C3), hedgerows"),
    ("tree_small_02", "tree", "2k", "young trees at the clearing's edge, river banks"),
    ("grass_medium_01", "grass", "2k", "meadow clumps mixed with the procedural blades"),
    ("grass_medium_02", "grass", "2k", "meadow clumps mixed with the procedural blades"),
    ("dandelion_01", "flower", "2k", "meadow wildflowers"),
    ("celandine_01", "flower", "2k", "meadow wildflowers (yellow)"),
    ("shrub_03", "plant", "2k", "meadow forbs"),
    ("nettle_plant", "plant", "2k", "river banks, clearing edge"),
    ("rock_moss_set_01", "rock", "2k", "river stones, bank rocks"),
    ("rock_moss_set_02", "rock", "2k", "river stones, bank rocks"),
    ("stone_01", "rock", "2k", "meadow and bank stones"),
    ("boulder_01", "rock", "2k", "river bank boulders"),
]
TEXTURES = [
    ("brown_mud_leaves_01", "2k", "soil under the meadow grass"),
    ("aerial_grass_rock", "4k", "far terrain"),
    ("river_small_rocks", "4k", "river bed pebbles"),
    ("mossy_rock", "2k", "wet stones"),
    ("rock_boulder_dry", "2k", "dry stone tops"),
    ("forest_leaves_02", "2k", "clearing floor under the trees"),
]
HDRIS = [
    ("wasteland_clouds_puresky", "8k", "C1/C3/C4a sky: cumulus, low warm sun"),
    ("kloppenheim_06_puresky", "8k", "C4b/C4c sky: late gold sun, scattered cumulus"),
]
TEX_MAPS = ["Diffuse", "nor_gl", "Rough", "Displacement", "AO"]


UA = {"User-Agent": "noise-film-nature/1.0"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, path)
    return True


def register(entries):
    with open(LIB + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        lib = json.load(open(LIB)) if os.path.exists(LIB) else {"assets": []}
        ids = {a["id"]: i for i, a in enumerate(lib["assets"])}
        for e in entries:
            if e["id"] in ids:
                lib["assets"][ids[e["id"]]] = e
            else:
                lib["assets"].append(e)
        tmp = LIB + ".tmp"
        json.dump(lib, open(tmp, "w"), indent=1)
        os.replace(tmp, LIB)


def main():
    entries = []
    for aid, kind, res, notes in MODELS:
        files = get_json(f"{API}/files/{aid}")["blend"][res]["blend"]
        d = os.path.join(CC0, aid)
        download(files["url"], os.path.join(d, os.path.basename(files["url"])))
        for rel, inc in files.get("include", {}).items():
            download(inc["url"], os.path.join(d, rel))
        entries.append({"id": f"polyhaven/{aid}", "kind": f"model/{kind}", "file": f"assets/cc0/polyhaven/{aid}/{os.path.basename(files['url'])}",
                        "source": f"https://polyhaven.com/a/{aid}", "endpoint": None, "request_id": None, "prompt": None,
                        "licence": "CC0", "notes": f"nature: {notes} ({res})"})
        print("model", aid)
    for aid, res, notes in TEXTURES:
        files = get_json(f"{API}/files/{aid}")
        d = os.path.join(CC0, aid)
        got = []
        for m in TEX_MAPS:
            if m not in files or res not in files[m]:
                continue
            fmt = "png" if m in ("nor_gl", "Displacement") else "jpg"
            u = files[m][res][fmt]["url"]
            download(u, os.path.join(d, os.path.basename(u)))
            got.append(os.path.basename(u))
        entries.append({"id": f"polyhaven/{aid}", "kind": "texture", "file": f"assets/cc0/polyhaven/{aid}/", "source": f"https://polyhaven.com/a/{aid}",
                        "endpoint": None, "request_id": None, "prompt": None, "licence": "CC0",
                        "notes": f"nature: {notes} ({res}: {', '.join(got)})"})
        print("texture", aid, got)
    for aid, res, notes in HDRIS:
        u = get_json(f"{API}/files/{aid}")["hdri"][res]["hdr"]["url"]
        d = os.path.join(CC0, aid)
        download(u, os.path.join(d, os.path.basename(u)))
        entries.append({"id": f"polyhaven/{aid}", "kind": "hdri", "file": f"assets/cc0/polyhaven/{aid}/{os.path.basename(u)}",
                        "source": f"https://polyhaven.com/a/{aid}", "endpoint": None, "request_id": None, "prompt": None,
                        "licence": "CC0", "notes": f"nature: {notes} ({res})"})
        print("hdri", aid)
    register(entries)


if __name__ == "__main__":
    main()
