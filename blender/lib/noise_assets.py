from __future__ import annotations

import fcntl
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

BLENDER_DIR = Path(__file__).resolve().parents[1]
ASSETS = BLENDER_DIR / "assets"
LIBRARY = ASSETS / "library.json"
CC0 = ASSETS / "cc0"
UA = {"User-Agent": "noise-v4-assets/1.0 (CC0 fetch; contact fal-studio)"}

REQUIRED = ("id", "kind", "file", "source", "endpoint", "request_id", "prompt", "licence", "notes")
KINDS = ("prop", "fal3d", "texture", "hdri", "model", "character", "motion", "rig", "set", "material", "image")


def library() -> dict:
    if not LIBRARY.exists():
        return {"assets": []}
    return json.loads(LIBRARY.read_text())


def entry(asset_id: str) -> dict:
    for e in library()["assets"]:
        if e["id"] == asset_id:
            return e
    raise KeyError(f"asset {asset_id!r} not in {LIBRARY}")


def asset_path(asset_id: str, ext: str | None = None) -> Path:
    p = BLENDER_DIR / entry(asset_id)["file"]
    return p.with_suffix("." + ext.lstrip(".")) if ext else p


def rel(p) -> str:
    return str(Path(p).resolve().relative_to(BLENDER_DIR))


def validate(e: dict) -> None:
    missing = [k for k in REQUIRED if k not in e]
    if missing:
        raise ValueError(f"library entry {e.get('id')!r} misses {missing}")
    if e["kind"].split("/")[0] not in KINDS:
        raise ValueError(f"library entry {e['id']!r}: kind {e['kind']!r} not in {KINDS} (optionally '/<sub>')")
    f = e["file"]
    if not isinstance(f, str) or Path(f).is_absolute() or not f.startswith("assets/"):
        raise ValueError(f"library entry {e['id']!r}: file must be a path relative to OPEN/blender/ ({f!r})")
    if not isinstance(e.get("maps", {}), dict):
        raise ValueError(f"library entry {e['id']!r}: maps must be a dict")


def library_add(e: dict, replace: bool = True) -> dict:
    validate(e)
    e.setdefault("created", time.strftime("%Y-%m-%dT%H:%M:%S"))
    LIBRARY.parent.mkdir(parents=True, exist_ok=True)
    with open(str(LIBRARY) + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        lib = library()
        others = [x for x in lib["assets"] if x["id"] != e["id"]]
        if not replace and len(others) != len(lib["assets"]):
            raise ValueError(f"asset {e['id']!r} exists")
        lib["assets"] = others + [e]
        fd, tmp = tempfile.mkstemp(dir=LIBRARY.parent, suffix=".json")
        with os.fdopen(fd, "w") as f:
            json.dump(lib, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, LIBRARY)
    return e


def check_library() -> list[str]:
    errs, seen = [], set()
    for e in library()["assets"]:
        try:
            validate(e)
        except ValueError as x:
            errs.append(str(x))
            continue
        if e["id"] in seen:
            errs.append(f"duplicate id {e['id']}")
        seen.add(e["id"])
        for p in [e["file"], *e.get("maps", {}).values(), *([e["glb"]] if e.get("glb") else [])]:
            if not (BLENDER_DIR / p).exists():
                errs.append(f"{e['id']}: missing file {p}")
    return errs


def normalize_library() -> int:
    def fix(p):
        return p if p.startswith("assets/") else "assets/" + p
    n = 0
    with open(str(LIBRARY) + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        lib = library()
        for e in lib["assets"]:
            before = json.dumps(e, sort_keys=True)
            f = e.get("file")
            if isinstance(f, dict):
                e["maps"] = {k: fix(v) for k, v in f.items()}
                e["file"] = str(Path(next(iter(e["maps"].values()))).parent) + "/"
            elif isinstance(f, str) and f:
                e["file"] = fix(f)
            if "maps" in e:
                e["maps"] = {k: fix(v) for k, v in e["maps"].items()}
            if e.get("glb"):
                e["glb"] = fix(e["glb"])
            n += before != json.dumps(e, sort_keys=True)
        fd, tmp = tempfile.mkstemp(dir=LIBRARY.parent, suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(lib, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, LIBRARY)
    return n


def _get(url: str, dest: Path | None = None, tries: int = 4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                if dest is None:
                    return r.read()
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
                os.replace(tmp, dest)
                return dest
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def _json(url: str):
    return json.loads(_get(url))


_PH_SLOTS = {"Diffuse": "color", "Rough": "rough", "nor_gl": "normal", "Displacement": "disp", "AO": "ao",
             "Metal": "metal", "Opacity": "alpha", "Mask": "alpha", "arm": "arm"}
_PH_FMT = {"color": ("jpg", "png"), "rough": ("jpg", "png", "exr"), "normal": ("png", "jpg", "exr"),
           "disp": ("png", "exr", "jpg"), "ao": ("jpg", "png"), "metal": ("jpg", "png", "exr"), "alpha": ("png", "jpg"),
           "arm": ("jpg", "png")}
_ACG_SLOTS = {"_Color.": "color", "_Roughness.": "rough", "_NormalGL.": "normal", "_Displacement.": "disp",
              "_AmbientOcclusion.": "ao", "_Metalness.": "metal", "_Opacity.": "alpha"}


def _src(key: str) -> tuple[str, str]:
    if ":" not in key:
        raise ValueError(f"CC0 key must be 'ph:<id>' or 'acg:<id>', got {key!r}")
    s, i = key.split(":", 1)
    if s not in ("ph", "acg"):
        raise ValueError(f"unknown CC0 source {s!r}")
    return s, i


def _have(lid: str) -> bool:
    try:
        entry(lid)
        return True
    except KeyError:
        return False


def fetch(key: str, res: str = "2k", fmt: str = "JPG") -> dict:
    s, aid = _src(key)
    res = res.lower()
    src = "polyhaven" if s == "ph" else "ambientcg"
    d = CC0 / src / aid
    meta = d / (f"meta_{res}.json" if s == "ph" else f"meta_{res}-{fmt.lower()}.json")
    if meta.exists():
        m = json.loads(meta.read_text())
        maps = {k: str(d / v) for k, v in m["maps"].items()}
        _register_tex(f"{src}/{aid}", d, m["source"], key, res, maps)
        return {"maps": maps, "dir": str(d), "key": key}
    maps = {}
    if s == "ph":
        files = _json(f"https://api.polyhaven.com/files/{aid}")
        for name, slot in _PH_SLOTS.items():
            if name not in files or slot in maps:
                continue
            levels = files[name]
            r = res if res in levels else sorted(levels, key=lambda x: abs(int(x[:-1]) - int(res[:-1])))[0]
            for f in _PH_FMT[slot]:
                if f in levels[r]:
                    url = levels[r][f]["url"]
                    p = d / Path(url).name
                    maps[slot] = (p if p.exists() else _get(url, p)).name
                    break
        src_url = f"https://polyhaven.com/a/{aid}"
    else:
        url = f"https://ambientcg.com/get?file={aid}_{res.upper()}-{fmt.upper()}.zip"
        with tempfile.TemporaryDirectory() as t:
            z = _get(url, Path(t) / "a.zip")
            with zipfile.ZipFile(z) as zf:
                for n in zf.namelist():
                    for suf, slot in _ACG_SLOTS.items():
                        if suf in n and slot not in maps:
                            d.mkdir(parents=True, exist_ok=True)
                            (d / Path(n).name).write_bytes(zf.read(n))
                            maps[slot] = Path(n).name
        src_url = f"https://ambientcg.com/view?id={aid}"
    if not maps:
        raise RuntimeError(f"no maps found for {key} at {res}")
    d.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"key": key, "res": res, "maps": maps, "source": src_url}, indent=1))
    maps = {k: str(d / v) for k, v in maps.items()}
    _register_tex(f"{src}/{aid}", d, src_url, key, res, maps)
    return {"maps": maps, "dir": str(d), "key": key}


def _register_tex(lid, d, src_url, key, res, maps):
    if any(e.get("source") == src_url for e in library()["assets"]):
        return
    library_add({"id": lid, "kind": "texture", "file": rel(d) + "/", "source": src_url,
                 "endpoint": None, "request_id": None, "prompt": None, "licence": "CC0",
                 "maps": {k: rel(v) for k, v in maps.items()},
                 "notes": f"PBR maps at {res}; noise_assets.fetch('{key}', res) / material('{key}')"})


def fetch_hdri(aid: str, res: str = "4k", fmt: str = "hdr") -> Path:
    p = CC0 / "polyhaven" / aid / f"{aid}_{res}.{fmt}"
    if not p.exists():
        files = _json(f"https://api.polyhaven.com/files/{aid}")["hdri"]
        _get(files[res][fmt]["url"], p)
    if not _have(f"polyhaven/{aid}"):
        library_add({"id": f"polyhaven/{aid}", "kind": "hdri", "file": rel(p),
                     "source": f"https://polyhaven.com/a/{aid}", "endpoint": None, "request_id": None,
                     "prompt": None, "licence": "CC0", "notes": f"equirect {res} {fmt}"})
    return p


def fetch_model(aid: str, res: str = "2k", fmt: str = "blend", kind: str = "model") -> Path:
    d = CC0 / "polyhaven" / aid
    files = _json(f"https://api.polyhaven.com/files/{aid}")[fmt][res][fmt]
    main = d / Path(files["url"]).name
    if not main.exists():
        for r, inc in files.get("include", {}).items():
            if not (d / r).exists():
                _get(inc["url"], d / r)
        _get(files["url"], main)
    if not _have(f"polyhaven/{aid}"):
        library_add({"id": f"polyhaven/{aid}", "kind": kind, "file": rel(main),
                     "source": f"https://polyhaven.com/a/{aid}", "endpoint": None, "request_id": None,
                     "prompt": None, "licence": "CC0", "notes": f"Poly Haven model, {res} textures, {fmt}"})
    return main


PRESETS = {
    "riveted_iron_painted": dict(src="acg:Metal063", tint=None, rough=(1.1, .08), metal=None,
                                 disp=.0015, wear=.5, dirt=.5, scale=1.2),
    "riveted_plate_rust": dict(src="acg:MetalPlates012", tint=None, rough=(1.0, .0), disp=.003, wear=.2, dirt=.4,
                               scale=1.6),
    "rusted_iron": dict(src="acg:Metal053C", rough=(1.0, .05), disp=.002, wear=.3, dirt=.5, scale=1.0),
    "rust_heavy": dict(src="acg:Metal054C", rough=(1.0, .0), disp=.003, wear=.0, dirt=.4, scale=1.0),
    "rust_streaks": dict(src="acg:Metal022", rough=(1.0, .0), disp=.001, wear=.2, dirt=.3, scale=1.5),
    "cast_iron": dict(src="acg:Metal052C", tint=(.42, .42, .42), rough=(1.0, .18), disp=.0015, wear=.5, dirt=.5,
                      scale=.8),
    "cast_iron_painted": dict(src="acg:Metal046B", tint=(.8, .8, .8), rough=(1.0, .1), disp=.0015,
                              wear=.6, dirt=.5, scale=1.0),
    "brass_worn": dict(src="acg:Metal042B", tint=(1.0, .86, .62), rough=(1.0, .05), disp=.0005, wear=.8, dirt=.6,
                       scale=.6),
    "steel_checker_plate": dict(src="acg:DiamondPlate008C", rough=(1.0, .0), disp=.003, wear=.3, dirt=.4,
                                scale=1.0),
    "steel_grating": dict(src="acg:MetalWalkway001", rough=(1.0, .0), disp=.0, wear=.3, dirt=.3, scale=1.0),
    "concrete_floor": dict(src="ph:concrete_floor_worn_001", rough=(1.0, .0), disp=.004, dirt=.3, scale=4.0),
    "concrete_floor_oily": dict(src="ph:hangar_concrete_floor", rough=(.8, .0), disp=.003, dirt=.4, scale=4.0),
    "porcelain_bisque": dict(src=None, procedural="porcelain", glaze=0.0),
    "porcelain_glazed": dict(src=None, procedural="porcelain", glaze=1.0),
    "glass_frosted": dict(src=None, procedural="glass", rough=.35),
    "glass_clear": dict(src=None, procedural="glass", rough=.02),
}
PRESETS["painted_rusted_iron"] = PRESETS["riveted_iron_painted"]
PRESETS["rough_cast_iron"] = PRESETS["cast_iron"]


def _bpy():
    import bpy
    return bpy


def _img(path: str, colour: bool):
    bpy = _bpy()
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    return im


def pbr_material(name: str, maps: dict, *, mapping: str = "uv", scale: float = 1.0, tint=None, rough=(1.0, 0.0),
                 metal=None, normal_strength: float = 1.0, displacement: bool = False, disp_scale: float = .01,
                 disp_mid: float = .5, wear: float = 0.0, dirt: float = 0.0, ao: float = 0.0, replace=False):
    bpy = _bpy()
    if name in bpy.data.materials and not replace:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name) if name not in bpy.data.materials else bpy.data.materials[name]
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial"); out.location = (900, 0)
    bsdf = N("ShaderNodeBsdfPrincipled"); bsdf.location = (550, 0)
    L(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tc = N("ShaderNodeTexCoord"); tc.location = (-1100, 0)
    mp = N("ShaderNodeMapping"); mp.location = (-900, 0)
    if mapping == "box":
        L(tc.outputs["Object"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (1 / scale,) * 3
    else:
        L(tc.outputs["UV"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (scale,) * 3
    y = [300]

    def tex(slot, colour):
        t = N("ShaderNodeTexImage")
        t.image = _img(maps[slot], colour)
        t.location = (-600, y[0]); y[0] -= 280
        if mapping == "box":
            t.projection = "BOX"
            t.projection_blend = .25
        L(mp.outputs["Vector"], t.inputs["Vector"])
        return t

    col = None
    if "color" in maps:
        col = tex("color", True).outputs["Color"]
        if tint is not None:
            mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.location = (-250, 300)
            mx.inputs["Factor"].default_value = 1.0
            L(col, mx.inputs["A"]); mx.inputs["B"].default_value = (*tint, 1)
            col = mx.outputs["Result"]
        if "ao" in maps and ao > 0:
            mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.location = (-100, 300)
            mx.inputs["Factor"].default_value = ao
            L(col, mx.inputs["A"]); L(tex("ao", False).outputs["Color"], mx.inputs["B"])
            col = mx.outputs["Result"]
    rgh = None
    if "rough" in maps:
        r = tex("rough", False).outputs["Color"]
        mr = N("ShaderNodeMath"); mr.operation = "MULTIPLY_ADD"; mr.location = (-250, 0)
        L(r, mr.inputs[0]); mr.inputs[1].default_value = rough[0]; mr.inputs[2].default_value = rough[1]
        mr.use_clamp = True
        rgh = mr.outputs[0]
    if "metal" in maps:
        L(tex("metal", False).outputs["Color"], bsdf.inputs["Metallic"])
    elif metal is not None:
        bsdf.inputs["Metallic"].default_value = metal
    if "alpha" in maps:
        L(tex("alpha", False).outputs["Color"], bsdf.inputs["Alpha"])
    if "normal" in maps:
        nm = N("ShaderNodeNormalMap"); nm.location = (200, -500)
        nm.inputs["Strength"].default_value = normal_strength
        L(tex("normal", False).outputs["Color"], nm.inputs["Color"])
        L(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if "disp" in maps:
        dn = N("ShaderNodeDisplacement"); dn.location = (550, -600)
        dn.inputs["Midlevel"].default_value = disp_mid
        dn.inputs["Scale"].default_value = disp_scale
        L(tex("disp", False).outputs["Color"], dn.inputs["Height"])
        L(dn.outputs["Displacement"], out.inputs["Displacement"])
    m.displacement_method = "BOTH" if (displacement and "disp" in maps) else "BUMP"
    if (wear > 0 or dirt > 0) and col is not None:
        if wear > 0:
            aw = N("ShaderNodeAmbientOcclusion"); aw.inside = True; aw.samples = 8; aw.location = (-250, 600)
            aw.inputs["Distance"].default_value = .012
            ramp = N("ShaderNodeMapRange"); ramp.location = (-50, 600)
            L(aw.outputs["AO"], ramp.inputs["Value"])
            ramp.inputs["From Min"].default_value = .55; ramp.inputs["From Max"].default_value = .9
            ramp.inputs["To Min"].default_value = wear; ramp.inputs["To Max"].default_value = 0.0
            mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "SCREEN"; mx.location = (150, 450)
            L(ramp.outputs["Result"], mx.inputs["Factor"]); L(col, mx.inputs["A"])
            mx.inputs["B"].default_value = (.35, .34, .32, 1)
            col = mx.outputs["Result"]
            if rgh is not None:
                rr = N("ShaderNodeMath"); rr.operation = "MULTIPLY_ADD"; rr.location = (150, 100); rr.use_clamp = True
                L(ramp.outputs["Result"], rr.inputs[0]); rr.inputs[1].default_value = -.5
                L(rgh, rr.inputs[2]); rgh = rr.outputs[0]
        if dirt > 0:
            ad = N("ShaderNodeAmbientOcclusion"); ad.samples = 8; ad.location = (-250, 850)
            ad.inputs["Distance"].default_value = .06
            pw = N("ShaderNodeMath"); pw.operation = "POWER"; pw.location = (-50, 850)
            L(ad.outputs["AO"], pw.inputs[0]); pw.inputs[1].default_value = 1.5
            mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.location = (300, 600)
            fm = N("ShaderNodeMath"); fm.operation = "MULTIPLY_ADD"; fm.location = (150, 850); fm.use_clamp = True
            L(pw.outputs[0], fm.inputs[0]); fm.inputs[1].default_value = -dirt; fm.inputs[2].default_value = dirt
            L(fm.outputs[0], mx.inputs["Factor"]); L(col, mx.inputs["A"])
            mx.inputs["B"].default_value = (.12, .1, .08, 1)
            col = mx.outputs["Result"]
    if col is not None:
        L(col, bsdf.inputs["Base Color"])
    if rgh is not None:
        L(rgh, bsdf.inputs["Roughness"])
    return m


def porcelain_material(name: str = "porcelain_bisque", glaze: float = 0.0, colour=(.86, .84, .80), replace=False):
    bpy = _bpy()
    if name in bpy.data.materials and not replace:
        return bpy.data.materials[name]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial"); out.location = (700, 0)
    b = N("ShaderNodeBsdfPrincipled"); b.location = (350, 0)
    L(b.outputs["BSDF"], out.inputs["Surface"])
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Subsurface Weight"].default_value = .25
    b.inputs["Subsurface Radius"].default_value = (.9, .7, .5)
    b.inputs["Subsurface Scale"].default_value = .004
    b.inputs["Roughness"].default_value = .58 - .4 * glaze
    b.inputs["Coat Weight"].default_value = glaze
    b.inputs["Coat Roughness"].default_value = .04
    tc = N("ShaderNodeTexCoord"); tc.location = (-800, 0)
    nz = N("ShaderNodeTexNoise"); nz.location = (-550, -200)
    nz.inputs["Scale"].default_value = 900.0; nz.inputs["Detail"].default_value = 4.0
    L(tc.outputs["Object"], nz.inputs["Vector"])
    bm = N("ShaderNodeBump"); bm.location = (100, -300)
    bm.inputs["Strength"].default_value = .12 * (1 - .7 * glaze); bm.inputs["Distance"].default_value = .0004
    L(nz.outputs["Fac"], bm.inputs["Height"]); L(bm.outputs["Normal"], b.inputs["Normal"])
    mot = N("ShaderNodeTexNoise"); mot.location = (-550, 200); mot.inputs["Scale"].default_value = 6.0
    L(tc.outputs["Object"], mot.inputs["Vector"])
    mr = N("ShaderNodeMapRange"); mr.location = (-300, 200)
    mr.inputs["To Min"].default_value = .96; mr.inputs["To Max"].default_value = 1.02
    L(mot.outputs["Fac"], mr.inputs["Value"])
    mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.location = (0, 200)
    mx.inputs["Factor"].default_value = 1.0; mx.inputs["A"].default_value = (*colour, 1)
    L(mr.outputs["Result"], mx.inputs["B"]); L(mx.outputs["Result"], b.inputs["Base Color"])
    return m


def glass_material(name: str, rough: float = .35, replace=False):
    bpy = _bpy()
    if name in bpy.data.materials and not replace:
        return bpy.data.materials[name]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputMaterial"); out.location = (600, 0)
    b = N("ShaderNodeBsdfPrincipled"); b.location = (300, 0)
    b.inputs["Base Color"].default_value = (.95, .97, .96, 1)
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = rough
    b.inputs["IOR"].default_value = 1.5
    L(b.outputs["BSDF"], out.inputs["Surface"])
    if rough > .1:
        tc = N("ShaderNodeTexCoord"); tc.location = (-500, 0)
        nz = N("ShaderNodeTexNoise"); nz.location = (-300, 0); nz.inputs["Scale"].default_value = 40.0
        L(tc.outputs["Object"], nz.inputs["Vector"])
        mr = N("ShaderNodeMapRange"); mr.location = (0, -150)
        mr.inputs["To Min"].default_value = rough * .7; mr.inputs["To Max"].default_value = min(1, rough * 1.3)
        L(nz.outputs["Fac"], mr.inputs["Value"]); L(mr.outputs["Result"], b.inputs["Roughness"])
    return m


def material(key: str, res: str = "2k", displacement: bool = False, name: str | None = None, **kw):
    if key in PRESETS:
        p = dict(PRESETS[key])
        nm = name or key
        if p.get("procedural") == "porcelain":
            return porcelain_material(nm, glaze=p["glaze"], replace=kw.get("replace", False))
        if p.get("procedural") == "glass":
            return glass_material(nm, rough=p["rough"], replace=kw.get("replace", False))
        src = p.pop("src")
        args = dict(mapping="box", scale=p.get("scale", 1.0), tint=p.get("tint"), rough=p.get("rough", (1, 0)),
                    metal=p.get("metal"), disp_scale=p.get("disp", .005), wear=p.get("wear", 0.0),
                    dirt=p.get("dirt", 0.0))
    else:
        src, nm = key, name or key.replace(":", "_")
        args = dict(mapping="uv", scale=1.0)
    args.update(kw)
    fmt = "PNG" if (displacement and src.startswith("acg:")) else "JPG"
    maps = fetch(src, res, fmt)["maps"]
    if displacement and nm == (name or key):
        nm = nm + ".disp"
    return pbr_material(nm, maps, displacement=displacement, **args)


def adaptive_subdiv(obj, pixel_size: float = 1.0, levels: int = 1):
    md = obj.modifiers.get("adaptive") or obj.modifiers.new("adaptive", "SUBSURF")
    md.levels = levels
    md.render_levels = levels
    md.use_adaptive_subdivision = True
    md.adaptive_pixel_size = pixel_size
    return md


def hdri_world(aid: str, res: str = "4k", strength: float = 1.0, rotation_deg: float = 0.0, name: str | None = None):
    bpy = _bpy()
    import math
    p = fetch_hdri(aid, res)
    w = bpy.data.worlds.get(name or aid) or bpy.data.worlds.new(name or aid)
    w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear(); N, L = nt.nodes.new, nt.links.new
    out = N("ShaderNodeOutputWorld"); bg = N("ShaderNodeBackground"); env = N("ShaderNodeTexEnvironment")
    tc = N("ShaderNodeTexCoord"); mp = N("ShaderNodeMapping")
    env.image = bpy.data.images.load(str(p), check_existing=True)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rotation_deg))
    bg.inputs["Strength"].default_value = strength
    L(tc.outputs["Generated"], mp.inputs["Vector"]); L(mp.outputs["Vector"], env.inputs["Vector"])
    L(env.outputs["Color"], bg.inputs["Color"]); L(bg.outputs["Background"], out.inputs["Surface"])
    bpy.context.scene.world = w
    return w


def append_asset(asset_id: str, link: bool = False):
    bpy = _bpy()
    e = entry(asset_id)
    path = str(BLENDER_DIR / e["file"])
    cname = e.get("collection", asset_id)
    for c in bpy.data.collections:
        if c.name == cname and (c.library is not None) == link and \
                (not link or bpy.path.abspath(c.library.filepath) == path):
            return c
    acts = e.get("actions", [])
    with bpy.data.libraries.load(path, link=link) as (src, dst):
        if cname not in src.collections:
            raise KeyError(f"{path} has no collection {cname!r}")
        dst.collections = [cname]
        dst.actions = [a for a in acts if a in src.actions]
    for a in dst.actions:
        if a is not None:
            a.use_fake_user = True
    return dst.collections[0]


def instance(col, location=(0, 0, 0), rotation=(0, 0, 0), scale=1.0, name: str | None = None,
             parent_collection=None):
    bpy = _bpy()
    ob = bpy.data.objects.new(name or col.name, None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = col
    ob.location = location
    ob.rotation_euler = rotation
    ob.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    (parent_collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def place(asset_id: str, parent_collection=None):
    bpy = _bpy()
    col = append_asset(asset_id, link=False)
    tgt = parent_collection or bpy.context.scene.collection
    if col.name not in tgt.children:
        tgt.children.link(col)
    return col


BIRD_PROPS = ("flap", "glide", "fold", "spread", "head_yaw", "head_pitch", "head_tilt", "tail", "legs")


def add_bird(name: str, parent=None, collection=None, scale: float = 1.0, drive_from_parent: bool = True,
             action: str | None = None, lod: str = "auto"):
    bpy = _bpy()
    e = entry("bird")
    path = str(BLENDER_DIR / e["file"])
    have = {a.name for a in bpy.data.actions}
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.collections = ["bird"]
        dst.actions = [a for a in e.get("actions", []) if a in src.actions and a not in have]
    for a in dst.actions:
        if a is not None:
            a.use_fake_user = True
    col = dst.collections[0]
    col.name = name
    rig = next(o for o in col.objects if o.type == "ARMATURE")
    body = next(o for o in col.objects if o.type == "MESH" and o.name.startswith("bird_body")
                and not o.name.startswith("bird_body_hero"))
    hero = next((o for o in col.objects if o.type == "MESH" and o.name.startswith("bird_body_hero")), None)
    rig.name, body.name = name, f"{name}.body"
    if hero is not None:
        hero.name = f"{name}.body_hero"
        drop = {"flight": hero, "hero": body}.get(lod)
        if drop is not None:
            keep = body if drop is hero else hero
            if keep.animation_data:
                for fc in list(keep.animation_data.drivers):
                    keep.animation_data.drivers.remove(fc)
            for md in [m for m in keep.modifiers if m.name == "handover_align"]:
                keep.modifiers.remove(md)
            keep["vis"] = 1.0
            keep.hide_render = keep.hide_viewport = False
            me = drop.data
            bpy.data.objects.remove(drop, do_unlink=True)
            if me.users == 0:
                bpy.data.meshes.remove(me)
    rig.data = rig.data.copy()
    (collection or bpy.context.scene.collection).children.link(col)
    rig.scale = (scale,) * 3
    if parent is not None:
        rig.parent = parent
        rig.matrix_parent_inverse.identity()
        rig.location = (0, 0, 0)
        if drive_from_parent:
            if "flap" in parent.keys() and "fold" not in parent.keys():
                rig["fold"], rig["legs"] = 0.0, 0.0
            for k in BIRD_PROPS:
                if k in parent.keys():
                    fc = rig.driver_add(f'["{k}"]')
                    d = fc.driver
                    d.type = "AVERAGE"
                    v = d.variables.new()
                    v.targets[0].id = parent
                    v.targets[0].data_path = f'["{k}"]'
    if action:
        rig.animation_data_create()
        rig.animation_data.action = bpy.data.actions[action]
    return rig


def _main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print('usage: python3 blender/lib/noise_assets.py fetch <ph:id|acg:id> [res] | hdri <id> [res] | model <id> [res] | presets | check')
        return
    cmd = argv[0]
    if cmd == "fetch":
        print(json.dumps(fetch(argv[1], *(argv[2:3] or ["2k"])), indent=1))
    elif cmd == "hdri":
        print(fetch_hdri(argv[1], *(argv[2:3] or ["4k"])))
    elif cmd == "model":
        print(fetch_model(argv[1], *(argv[2:3] or ["2k"])))
    elif cmd == "presets":
        for k, v in PRESETS.items():
            print(f"{k:24s} {v.get('src') or v.get('procedural')}")
    elif cmd == "check":
        errs = check_library()
        print("\n".join(errs) if errs else f"library ok: {len(library()['assets'])} assets")
        sys.exit(1 if errs else 0)
    else:
        sys.exit(f"unknown command {cmd!r}\n{'usage: python3 blender/lib/noise_assets.py fetch <ph:id|acg:id> [res] | hdri <id> [res] | model <id> [res] | presets | check'}")


if __name__ == "__main__":
    _main(sys.argv[1:])
