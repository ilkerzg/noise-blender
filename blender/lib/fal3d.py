#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import fcntl
import json
import mimetypes
import os
import subprocess
import threading
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import noise_assets as na

BLRUN = LIB / "blrun"
FAL3D = na.ASSETS / "fal3d"
COSTS = FAL3D / "costs.jsonl"
_BL_LOCK = threading.Lock()


def blrun(mode: str, spec: Path) -> int:
    with _BL_LOCK:
        return subprocess.call([sys.executable, str(BLRUN), __file__, "--", mode, str(spec)])


QUEUE = os.environ.get("FAL_QUEUE_URL", "https://queue.fal.run")
REST = "https://rest.fal.ai"
AUTH0_URL = "https://auth.fal.ai/oauth/token"
AUTH0_CLIENT = "TwXR51Vz8JbY8GUUMy6EyuVR0fTO7N4N"
TOKEN_FILE = Path(os.environ.get("FAL_HOME_DIR", str(Path.home() / ".fal"))) / "auth0_token"

PRICE = {
    "fal-ai/hunyuan-3d/v3.1/pro/image-to-3d": .30, "fal-ai/hunyuan-3d/v3.1/pro/text-to-3d": .30,
    "hunyuan-3d/v3.6/image-to-3d": .30, "hunyuan-3d/v3.6/text-to-3d": .30,
    "fal-ai/hyper3d/rodin/v2.5": .40, "fal-ai/hyper3d/rodin/v2.5/text-to-3d": .40,
    "fal-ai/meshy/v7.1/image-to-3d": .80, "fal-ai/meshy/v7.1/text-to-3d": .80,
    "fal-ai/trellis-2": .30, "fal-ai/tripo3d/h3.1/image-to-3d": .40,
    "fal-ai/meshy/v7/retexture": .40, "fal-ai/hyper3d/rigging": .50, "fal-ai/meshy/rigging": .20,
    "fal-ai/nano-banana-pro": .15, "fal-ai/nano-banana-pro/edit": .15, "fal-ai/flux-2-pro": .05,
    "hyper3d/rigging": .40, "meshy/rigging": .80,
    "fal-ai/tripo-3d-private/rig": .25, "fal-ai/tripo-3d-private/rig-check": 0.0,
}
TEAMS = {}


def price(endpoint: str, inp: dict | None = None) -> float:
    if "tripo-3d-private/" in endpoint and "-to-3d" in endpoint:
        inp = inp or {}
        tex = inp.get("texture", True) or inp.get("pbr", True)
        usd = (.10 if "text-to-3d" in endpoint else .20) + (.10 if tex else 0)
        usd += {"detailed": .10, "extreme": .20}.get(inp.get("texture_quality"), 0) if tex else 0
        return round(usd + (.20 if inp.get("geometry_quality") == "detailed" else 0), 3)
    return PRICE.get(endpoint, 0.0)


def _jwt_exp(tok: str) -> float:
    try:
        seg = tok.split(".")[1]
        return float(json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))["exp"])
    except Exception:
        return 0.0


def auth_header() -> str:
    if os.environ.get("FAL_KEY"):
        return "Key " + os.environ["FAL_KEY"]
    if os.environ.get("FAL_KEY_ID") and os.environ.get("FAL_KEY_SECRET"):
        return f"Key {os.environ['FAL_KEY_ID']}:{os.environ['FAL_KEY_SECRET']}"
    lock = open(TOKEN_FILE.parent / ".portalock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        lines = [x.strip() for x in TOKEN_FILE.read_text().splitlines() if x.strip()]
        if not lines:
            raise RuntimeError("no fal credentials: set FAL_KEY or run `fal auth login`")
        refresh, access = lines[0], (lines[1] if len(lines) > 1 else "")
        if access and _jwt_exp(access) - time.time() > 300:
            return "Bearer " + access
        body = urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": AUTH0_CLIENT,
                                       "refresh_token": refresh}).encode()
        with urllib.request.urlopen(urllib.request.Request(AUTH0_URL, data=body), timeout=30) as r:
            d = json.loads(r.read())
        TOKEN_FILE.write_text("\n".join([d.get("refresh_token", refresh), d["access_token"]]))
        return "Bearer " + d["access_token"]
    finally:
        lock.close()


def _http(method: str, url: str, body=None, headers=None, timeout=120, raw=False, tries=4):
    h = {"Authorization": auth_header(), "Accept": "application/json"}
    if body is not None and not isinstance(body, (bytes, bytearray)):
        body = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h, method=method),
                                        timeout=timeout) as r:
                data = r.read()
                return data if raw else (json.loads(data) if data else {})
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:2000]
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(5 * (i + 1))
                continue
            raise RuntimeError(f"{method} {url} -> HTTP {e.code}: {msg}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def submit(endpoint: str, inp: dict, team: str | None = None) -> dict:
    r = _http("POST", f"{QUEUE}/{endpoint}", inp, headers={"X-Fal-User-Id": team} if team else None)
    return {"endpoint": endpoint, "request_id": r["request_id"], "status_url": r["status_url"],
            "response_url": r["response_url"], "team": team}


def wait(handle: dict, timeout: float = 3600, poll: float = 6, log=print) -> dict:
    t0, last = time.time(), None
    while True:
        hd = {"X-Fal-User-Id": handle["team"]} if handle.get("team") else None
        st = _http("GET", handle["status_url"] + "?logs=0", headers=hd)
        s = st.get("status")
        if s != last:
            log(f"[fal3d] {handle['endpoint']} {handle['request_id']}: {s}")
            last = s
        if s == "COMPLETED":
            if st.get("error"):
                raise RuntimeError(f"{handle['endpoint']} failed: {st['error']}")
            return _http("GET", handle["response_url"], headers=hd)
        if time.time() - t0 > timeout:
            raise TimeoutError(f"{handle} still {s} after {timeout}s")
        time.sleep(poll)


def log_cost(endpoint: str, request_id: str, asset_id: str, what: str, usd: float | None = None,
             account: str | None = None) -> float:
    usd = PRICE.get(endpoint, 0.0) if usd is None else usd
    COSTS.parent.mkdir(parents=True, exist_ok=True)
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "endpoint": endpoint, "request_id": request_id,
           "asset": asset_id, "what": what, "usd_est": usd}
    if account:
        row["account"] = account
    with open(COSTS, "a") as f:
        f.write(json.dumps(row) + "\n")
    return usd


def run(endpoint: str, inp: dict, asset_id: str = "", what: str = "", timeout: float = 3600, log=print,
        team: str | None = None):
    h = submit(endpoint, inp, team)
    log(f"[fal3d] submitted {endpoint} {h['request_id']}" + (f" (billed to {team})" if team else ""))
    res = wait(h, timeout=timeout, log=log)
    log_cost(endpoint, h["request_id"], asset_id, what, price(endpoint, inp), team)
    return res, h


def upload(path) -> str:
    p = Path(path)
    ct = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    init = _http("POST", f"{REST}/storage/upload/initiate?storage_type=gcs",
                 {"content_type": ct, "file_name": p.name})
    req = urllib.request.Request(init["upload_url"], data=p.read_bytes(), headers={"Content-Type": ct}, method="PUT")
    with urllib.request.urlopen(req, timeout=300):
        pass
    return init["file_url"]


def _as_url(x: str) -> str:
    return x if x.startswith(("http://", "https://", "data:")) else upload(x)


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "noise-fal3d"}), timeout=600) as r:
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(r.read())
        os.replace(tmp, dest)
    return dest


def find_files(result, exts=(".glb", ".fbx", ".obj", ".zip", ".usdz", ".png", ".jpg", ".jpeg", ".webp")) -> list:
    out = []

    def walk(x, path):
        if isinstance(x, dict):
            u = x.get("url")
            if isinstance(u, str) and u.startswith("http"):
                name = x.get("file_name") or u.split("?")[0]
                ext = Path(name).suffix.lower()
                if not ext and x.get("content_type"):
                    ext = mimetypes.guess_extension(x["content_type"]) or ""
                    ext = ".glb" if "gltf-binary" in x["content_type"] else ext
                out.append((path, u, ext))
            for k, v in x.items():
                walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
        elif isinstance(x, str) and x.startswith("http") and Path(x.split("?")[0]).suffix.lower() in exts:
            out.append((path, x, Path(x.split("?")[0]).suffix.lower()))
    walk(result, "$")
    return [o for o in out if o[2] in exts]


def model_url(result) -> tuple[str, str]:
    files = find_files(result, (".glb", ".fbx", ".obj"))
    for want in (".glb", ".fbx", ".obj"):
        for path, u, ext in files:
            if ext == want and "thumbnail" not in path:
                return u, ext
    raise RuntimeError(f"no model file in result: {json.dumps(result)[:800]}")


def model_input(endpoint: str, *, prompt: str | None, image_url: str | None, faces: int, textured: bool,
                extra: dict | None = None) -> dict:
    e = endpoint
    if "hunyuan-3d/v3.1" in e:
        d = {"face_count": max(40000, min(faces, 1500000)), "generate_type": "Normal" if textured else "Geometry",
             "enable_pbr": textured}
        d.update({"prompt": prompt} if "text-to-3d" in e else {"input_image_url": image_url})
    elif "hunyuan-3d/v3.6" in e:
        d = {"face_count": faces, "generate_type": "Normal" if textured else "Geometry", "enable_pbr": textured,
             "texture_resolution": "4k"}
        d.update({"prompt": prompt} if "text-to-3d" in e else {"image_url": image_url})
    elif "hyper3d/rodin" in e:
        opts = [(2000, "2K Triangle"), (20000, "20K Triangle"), (50000, "50K Triangle"), (150000, "150K Triangle"),
                (500000, "500K Triangle"), (1000000, "1M Triangle"), (2000000, "2M Triangle")]
        q = next((o for n, o in opts if n >= faces), "2M Triangle")
        d = {"quality_mesh_option": q, "geometry_file_format": "glb", "material": "PBR" if textured else "None",
             "tier": "Gen-2.5-High"}
        if image_url:
            d["image_urls"] = [image_url]
        if prompt:
            d["prompt"] = prompt
    elif "meshy" in e and ("image-to-3d" in e or "text-to-3d" in e):
        d = {"target_polycount": min(faces, 300000), "topology": "triangle", "should_remesh": True,
             "enable_pbr": textured}
        if "text-to-3d" in e:
            d.update({"prompt": prompt[:600], "mode": "full" if textured else "preview"})
        else:
            d.update({"image_url": image_url, "should_texture": textured})
    elif "trellis" in e:
        d = {"image_url": image_url, "resolution": 1536, "decimation_target": max(20000, min(faces, 1000000)),
             "texture_size": 2048 if textured else 1024}
    elif "tripo-3d-private/" in e:
        d = {"face_limit": faces, "texture": textured, "pbr": textured, "geometry_quality": "detailed",
             "texture_quality": "detailed" if textured else "standard"}
        d.update({"prompt": prompt} if "text-to-3d" in e else {"image_url": image_url} if image_url else {})
    elif "tripo3d" in e:
        d = {"image_url": image_url, "face_limit": faces, "texture": textured, "pbr": textured,
             "geometry_quality": "detailed", "texture_quality": "detailed" if textured else "standard"}
    else:
        d = {"prompt": prompt} if prompt else {"image_url": image_url}
    d.update(extra or {})
    return {k: v for k, v in d.items() if v is not None}


CONCEPT_STYLE = ("Studio product photograph of a single object, centred, whole object in frame with margin, "
                 "three-quarter front view, plain light grey seamless background, soft even light, no text, "
                 "no props, no shadow clutter. ")


def concept(prompt: str, out: Path | None = None, endpoint: str = "fal-ai/nano-banana-pro", asset_id: str = "",
            aspect: str = "1:1", style: bool = True, log=print) -> dict:
    inp = {"prompt": (CONCEPT_STYLE if style else "") + prompt, "num_images": 1, "output_format": "png"}
    if "nano-banana" in endpoint:
        inp.update({"aspect_ratio": aspect, "resolution": "2K"})
    else:
        inp.update({"image_size": "square_hd"})
    res, h = run(endpoint, inp, asset_id, "concept", log=log)
    url = res["images"][0]["url"]
    path = download(url, out) if out else None
    return {"url": url, "path": str(path) if path else None, "request_id": h["request_id"], "endpoint": endpoint}


def _dirs(asset_id: str, group: str) -> tuple[Path, Path]:
    g = FAL3D / group
    return g / f"{asset_id}.blend", g / "_raw" / asset_id


def _meta(asset_id: str, group: str) -> tuple[Path, dict]:
    _, raw = _dirs(asset_id, group)
    raw.mkdir(parents=True, exist_ok=True)
    p = raw / "meta.json"
    return p, (json.loads(p.read_text()) if p.exists() else {})


def make_concept(asset_id: str, concept_prompt: str, group: str = "shared",
                 endpoint: str = "fal-ai/nano-banana-pro", regen: bool = False, edit: str | None = None,
                 from_url: str | None = None, from_request: str | None = None) -> dict:
    p, meta = _meta(asset_id, group)
    raw = p.parent
    if meta.get("concept") and not regen and not edit and not from_url:
        return meta["concept"]
    if (raw / "concept.png").exists():
        os.replace(raw / "concept.png", raw / "concept_prev.png")
    if edit:
        src = from_url or meta["concept"]["url"]
        res, h = run("fal-ai/nano-banana-pro/edit", {"prompt": edit, "image_urls": [src], "num_images": 1,
                                                     "output_format": "png", "resolution": "2K"},
                     asset_id, "concept-edit")
        url = res["images"][0]["url"]
        download(url, raw / "concept.png")
        c = {"url": url, "path": str(raw / "concept.png"), "request_id": h["request_id"],
             "endpoint": "fal-ai/nano-banana-pro/edit", "edit": edit, "from": src}
        meta["cost_usd"] = round(meta.get("cost_usd", 0) + PRICE["fal-ai/nano-banana-pro/edit"], 3)
    elif from_url:
        download(from_url, raw / "concept.png")
        c = {"url": from_url, "path": str(raw / "concept.png"), "request_id": from_request,
             "endpoint": endpoint, "adopted": True}
    else:
        c = concept(concept_prompt, raw / "concept.png", endpoint, asset_id)
        meta["cost_usd"] = round(meta.get("cost_usd", 0) + PRICE.get(endpoint, 0), 3)
    meta["concept"] = c
    meta.pop("model", None)
    p.write_text(json.dumps(meta, indent=1))
    return c


def make(asset_id: str, *, endpoint: str, prompt: str | None = None, image: str | None = None,
         concept_prompt: str | None = None, concept_endpoint: str = "fal-ai/nano-banana-pro", group: str = "shared",
         textured: bool | None = None, faces: int = 150000, params: dict | None = None,
         retexture: str | None = None, regen: bool = False, kind: str = "prop", notes: str = "",
         preview: bool = False, team: str | None = None, **clean_opts) -> dict:
    blend, raw = _dirs(asset_id, group)
    if regen:
        (raw / "meta.json").unlink(missing_ok=True)
    meta_p, meta = _meta(asset_id, group)
    mat = clean_opts.get("material", "keep")
    if textured is None:
        textured = mat == "keep"
    if not meta.get("model"):
        img_url = None
        if concept_prompt:
            img_url = make_concept(asset_id, concept_prompt, group, concept_endpoint)["url"]
            meta_p, meta = _meta(asset_id, group)
        elif image:
            img_url = _as_url(image)
            meta["image"] = img_url
        cost = meta.get("cost_usd", 0.0)
        inp = model_input(endpoint, prompt=prompt, image_url=img_url, faces=faces, textured=textured, extra=params)
        (raw / "request.json").write_text(json.dumps({"endpoint": endpoint, "input": inp}, indent=1))
        res, h = run(endpoint, inp, asset_id, "model", team=team)
        (raw / "result.json").write_text(json.dumps(res, indent=1))
        url, ext = model_url(res)
        cost += price(endpoint, inp)
        if retexture:
            rt, rh = run("fal-ai/meshy/v7/retexture", {"model_url": url, "text_style_prompt": retexture,
                                                        "enable_pbr": True, "texture_resolution": "4k"},
                         asset_id, "retexture")
            (raw / "retexture.json").write_text(json.dumps(rt, indent=1))
            url, ext = model_url(rt)
            cost += PRICE["fal-ai/meshy/v7/retexture"]
            meta["retexture"] = {"prompt": retexture, "request_id": rh["request_id"]}
        download(url, raw / f"model{ext}")
        meta.update({"endpoint": endpoint, "request_id": h["request_id"], "prompt": prompt or concept_prompt or "",
                     "model": f"model{ext}", "model_url": url, "cost_usd": round(cost, 3)})
        if team:
            meta["account"] = team
        meta_p.write_text(json.dumps(meta, indent=1))
    stats = clean(asset_id, group=group, faces=faces, **clean_opts)
    e = {"id": asset_id, "kind": kind, "file": na.rel(blend), "source": "fal", "endpoint": meta["endpoint"],
         "request_id": meta["request_id"], "prompt": meta["prompt"], "licence": "fal output (commercial use ok)",
         "notes": notes, "collection": asset_id, "objects": stats["objects"], "dims_m": stats["dims_m"],
         "tris": stats["tris"], "cost_usd": meta.get("cost_usd", 0), "raw": na.rel(raw / meta["model"])}
    if "concept" in meta:
        e["concept"] = {"endpoint": meta["concept"]["endpoint"], "request_id": meta["concept"]["request_id"],
                        "image": na.rel(raw / "concept.png")}
    if meta.get("retexture"):
        e["retexture"] = meta["retexture"]
    if stats.get("glb"):
        e["glb"] = na.rel(stats["glb"])
    na.library_add(e)
    if preview:
        render_preview(blend, asset_id, Path(f"/tmp/vars/assets-{asset_id}.jpg"))
    return {"id": asset_id, "blend": str(blend), "glb": stats.get("glb"), "raw": str(raw / meta["model"]),
            "request_id": meta["request_id"], "stats": stats, "cost_usd": meta.get("cost_usd", 0)}


def clean(asset_id: str, *, group: str = "shared", height: float | None = None, longest: float | None = None,
          scale: float | None = None, rot_z: float = 0.0, rot=None, faces: int = 150000, remesh=None,
          material: str = "keep", keep_parts: bool = False, smooth_angle: float = 40.0,
          min_island: float = .002, glb: bool = False, rough_mul: float = 1.0, fit=None) -> dict:
    blend, raw = _dirs(asset_id, group)
    meta = json.loads((raw / "meta.json").read_text())
    spec = dict(id=asset_id, raw=str(raw / meta["model"]), out=str(blend), height=height, longest=longest,
                scale=scale, rot_z=rot_z, rot=rot, faces=faces, remesh=remesh, material=material, keep_parts=keep_parts,
                smooth_angle=smooth_angle, min_island=min_island, glb=glb, rough_mul=rough_mul, fit=fit,
                stats=str(raw / "stats.json"))
    sp = raw / "clean.json"
    sp.write_text(json.dumps(spec, indent=1))
    rc = blrun("blender-clean", sp)
    if rc != 0:
        raise RuntimeError(f"Blender cleanup of {asset_id} failed ({rc})")
    return json.loads((raw / "stats.json").read_text())


PREVIEW_DIR = FAL3D / "_preview"
FARM_PY = LIB.parent / "render" / ".venv" / "bin" / "python"


def farm_frames(blend, frames: str, out_dir: Path, samples: int = 64, res: int = 960) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rc = subprocess.call([str(FARM_PY), str(LIB.parent / "render" / "preview.py"), str(blend), frames, "--raw",
                          "--res", str(res), "--samples", str(samples), "--out-dir", str(out_dir)],
                         cwd=str(LIB.parent))
    if rc != 0:
        raise RuntimeError(f"farm preview of {blend} failed ({rc})")
    got = sorted(out_dir.glob("preview-*.jpg"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    return got


def render_preview(blend, collection: str, out: Path, views: int = 4, size: int = 640, elev: float = 12.0,
                   samples: int = 64, gpu: bool = False) -> Path:
    return render_lineup([(blend, collection)], collection, out, views=views, elev=elev, samples=samples)


def render_lineup(items, name: str, out: Path, views: int = 2, elev: float = 12.0, samples: int = 64,
                  normalize: bool = False, res: int = 960, stack: str = "h") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = PREVIEW_DIR / f"{name}.blend"
    spec = dict(items=[(str(Path(b).resolve()), c) for b, c in items], scene=str(scene), views=views, elev=elev,
                samples=samples, normalize=normalize)
    sp = Path(f"/tmp/fal3d-preview-{os.getpid()}-{name}.json")
    sp.write_text(json.dumps(spec))
    rc = blrun("blender-preview", sp)
    sp.unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(f"preview scene {name} failed ({rc})")
    tmp = Path(f"/tmp/fal3d-farm-{name}")
    for f in tmp.glob("*"):
        f.unlink()
    frames = farm_frames(scene, f"1-{views}", tmp, samples, res)
    subprocess.call(["magick", *map(str, frames), "+append" if stack == "h" else "-append", "-resize", "1920x>",
                     "-quality", "88", str(out)])
    return out


def total_costs() -> dict:
    tot, by = 0.0, {}
    if COSTS.exists():
        for ln in COSTS.read_text().splitlines():
            r = json.loads(ln)
            tot += r["usd_est"]
            by[r["endpoint"]] = by.get(r["endpoint"], 0) + r["usd_est"]
    return {"total_usd_est": round(tot, 2), "by_endpoint": {k: round(v, 2) for k, v in sorted(by.items())}}


def _bl_reset():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    return bpy


def _bl_import(path: str):
    import bpy
    ext = Path(path).suffix.lower()
    before = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    else:
        raise ValueError(f"cannot import {path}")
    return [o for o in bpy.data.objects if o not in before]


def _bake_transforms(objs):
    import bpy
    meshes = [o for o in objs if o.type == "MESH"]
    for o in meshes:
        if o.data.users > 1:
            o.data = o.data.copy()
        mw = o.matrix_world.copy()
        o.parent = None
        o.data.transform(mw)
        o.matrix_world.identity()
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        o.shape_key_clear() if o.data.shape_keys else None
    for o in objs:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def _clean_mesh(me, min_island: float):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    if not bm.faces:
        bm.free()
        return
    span = max((max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts)) for i in range(3)) or 1.0
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=span * 1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=span * 1e-7)
    loose_e = [e for e in bm.edges if not e.link_faces]
    bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose_v = [v for v in bm.verts if not v.link_edges]
    bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    bm.faces.ensure_lookup_table()
    seen, islands = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        islands.append(isl)
    n = len(bm.faces)
    kill = []
    for isl in islands:
        if len(isl) < min_island * n:
            vs = {v for f in isl for v in f.verts}
            ext = max((max(v.co[i] for v in vs) - min(v.co[i] for v in vs)) for i in range(3))
            if ext < .04 * span:
                kill.extend(isl)
    if kill and len(kill) < n:
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()


def _bbox(objs):
    from mathutils import Vector
    lo = Vector((1e9,) * 3)
    hi = Vector((-1e9,) * 3)
    for o in objs:
        for v in o.data.vertices:
            c = o.matrix_world @ v.co
            lo = Vector(map(min, lo, c))
            hi = Vector(map(max, hi, c))
    return lo, hi


def _fix_materials(objs, asset_id: str, rough_mul: float):
    import bpy
    done = set()
    for o in objs:
        for slot in o.material_slots:
            m = slot.material
            if m is None or m.name in done:
                continue
            done.add(m.name)
            m.name = f"{asset_id}.{len(done):02d}"
            if not m.use_nodes:
                continue
            b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if b is None:
                continue
            a = b.inputs["Alpha"]
            if a.is_linked:
                src = a.links[0].from_node
                img = getattr(src, "image", None)
                opaque = img is None or img.alpha_mode == "NONE" or img.depth in (24, 48)
                if opaque or img.size[0] == 0:
                    m.node_tree.links.remove(a.links[0])
                    a.default_value = 1.0
            r = b.inputs["Roughness"]
            if rough_mul != 1.0 and not r.is_linked:
                r.default_value = min(1.0, r.default_value * rough_mul)
            b.inputs["Specular IOR Level"].default_value = .5
    for im in bpy.data.images:
        if im.source == "FILE" and im.name not in ("Render Result", "Viewer Node"):
            nm = im.name.lower()
            if any(k in nm for k in ("normal", "rough", "metal", "orm", "occlu")):
                im.colorspace_settings.name = "Non-Color"


def _grey_material(name="clay_grey"):
    import bpy
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (.7, .7, .7, 1)
    b.inputs["Roughness"].default_value = .6
    return m


def blender_clean(spec_path: str):
    import math
    bpy = _bl_reset()
    S = json.loads(Path(spec_path).read_text())
    aid = S["id"]
    objs = _bl_import(S["raw"])
    meshes = _bake_transforms(objs)
    if not meshes:
        raise RuntimeError("no meshes in " + S["raw"])
    for o in meshes:
        _clean_mesh(o.data, S["min_island"])
    meshes = [o for o in meshes if len(o.data.polygons)]
    if not S["keep_parts"] and len(meshes) > 1:
        ctx = {"active_object": meshes[0], "selected_editable_objects": meshes, "selected_objects": meshes}
        with bpy.context.temp_override(**ctx):
            bpy.ops.object.join()
        meshes = [meshes[0]]
    from mathutils import Matrix
    from mathutils import Euler
    if S.get("rot"):
        R = Euler([math.radians(a) for a in S["rot"]], "XYZ").to_matrix().to_4x4()
        for o in meshes:
            o.data.transform(R)
    if S["rot_z"]:
        R = Matrix.Rotation(math.radians(S["rot_z"]), 4, "Z")
        for o in meshes:
            o.data.transform(R)
    lo, hi = _bbox(meshes)
    dims = hi - lo
    s = 1.0
    if S["height"]:
        s = S["height"] / dims.z
    elif S["longest"]:
        s = S["longest"] / max(dims)
    elif S["scale"]:
        s = S["scale"]
    T = Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
    for o in meshes:
        o.data.transform(T)
    if S.get("fit"):
        d2 = (hi - lo) * s
        f = [(S["fit"][i] / d2[i]) if S["fit"][i] else 1.0 for i in range(3)]
        for o in meshes:
            o.data.transform(Matrix.Diagonal((*f, 1)))
    for o in meshes:
        if S["remesh"]:
            if S["material"] == "keep":
                raise ValueError("remesh destroys UVs/textures: use material grey or a preset with remesh")
            lo2, hi2 = _bbox([o])
            vox = max(hi2 - lo2) / 700 if S["remesh"] == "auto" else float(S["remesh"])
            md = o.modifiers.new("remesh", "REMESH")
            md.mode = "VOXEL"
            md.voxel_size = vox
            md.adaptivity = 0.0
            with bpy.context.temp_override(object=o, active_object=o):
                bpy.ops.object.modifier_apply(modifier=md.name)
        o.data.calc_loop_triangles()
        tris = len(o.data.loop_triangles)
        budget = S["faces"] / len(meshes)
        if tris > budget * 1.05:
            md = o.modifiers.new("decimate", "DECIMATE")
            md.ratio = budget / tris
            md.use_collapse_triangulate = True
            with bpy.context.temp_override(object=o, active_object=o):
                bpy.ops.object.modifier_apply(modifier=md.name)
        o.data.shade_smooth()
        o.data.set_sharp_from_angle(angle=math.radians(S["smooth_angle"]))
    if S["material"] == "keep":
        _fix_materials(meshes, aid, S["rough_mul"])
    else:
        if S["material"] == "grey":
            mat = _grey_material("porcelain")
        else:
            mat = na.material(S["material"])
        for o in meshes:
            o.data.materials.clear()
            o.data.materials.append(mat)
    col = bpy.data.collections.new(aid)
    bpy.context.scene.collection.children.link(col)
    for i, o in enumerate(meshes):
        o.name = aid if len(meshes) == 1 else f"{aid}.part{i:02d}"
        o.data.name = o.name
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    col.asset_mark()
    col.asset_data.description = f"NOISE v4 fal3d asset {aid}"
    for o in meshes:
        o.data.calc_loop_triangles()
    lo, hi = _bbox(meshes)
    stats = {"objects": [o.name for o in meshes], "tris": sum(len(o.data.loop_triangles) for o in meshes),
             "dims_m": [round(v, 4) for v in (hi - lo)], "materials": sorted({m.name for o in meshes
                                                                              for m in o.data.materials if m})}
    for o in meshes:
        bm_ok = _is_manifold(o.data)
        stats.setdefault("manifold", {})[o.name] = bm_ok
    for im in bpy.data.images:
        if im.source == "FILE" and not im.packed_file:
            try:
                im.pack()
            except RuntimeError:
                pass
    bpy.data.orphans_purge(do_recursive=True)
    Path(S["out"]).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=S["out"], compress=True)
    if S["glb"]:
        g = str(Path(S["out"]).with_suffix(".glb"))
        for o in meshes:
            o.select_set(True)
        bpy.ops.export_scene.gltf(filepath=g, export_format="GLB", use_selection=True, export_yup=True,
                                  export_apply=True)
        stats["glb"] = g
    Path(S["stats"]).write_text(json.dumps(stats, indent=1))
    print("[fal3d] cleaned", aid, json.dumps(stats))


def _is_manifold(me) -> bool:
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    ok = all(e.is_manifold for e in bm.edges)
    bm.free()
    return ok


def studio(scene, center, radius, world_strength=.35):
    import bpy
    from mathutils import Vector
    import math
    w = bpy.data.worlds.new("studio")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (.5, .5, .52, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = world_strength
    scene.world = w
    for name, az, el, power, sz in (("key", -40, 45, 380, 1.2), ("fill", 60, 15, 110, 2.0), ("rim", 160, 50, 260, 1.0)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = power * radius * radius
        ld.size = sz * radius
        lo = bpy.data.objects.new(name, ld)
        a, e = math.radians(az), math.radians(el)
        d = 4 * radius
        lo.location = center + Vector((d * math.sin(a) * math.cos(e), -d * math.cos(a) * math.cos(e), d * math.sin(e)))
        lo.rotation_euler = (center - lo.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lo)


def blender_preview(spec_path: str):
    import math
    import bpy
    from mathutils import Vector
    S = json.loads(Path(spec_path).read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    sc = bpy.context.scene
    Path(S["scene"]).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=S["scene"])
    boxes = []
    for blend, cname in S["items"]:
        with bpy.data.libraries.load(bpy.path.relpath(blend), link=True) as (src, dst):
            dst.collections = [cname]
        col = dst.collections[0]
        lo = Vector((1e9,) * 3)
        hi = Vector((-1e9,) * 3)
        for o in col.all_objects:
            if o.type in ("MESH", "CURVE"):
                for c in o.bound_box:
                    w = o.matrix_world @ Vector(c)
                    lo = Vector(map(min, lo, w))
                    hi = Vector(map(max, hi, w))
        boxes.append((col, lo, hi))
    big = max(max(hi - lo) for _, lo, hi in boxes)
    x = 0.0
    lo_all = Vector((1e9,) * 3)
    hi_all = Vector((-1e9,) * 3)
    for col, lo, hi in boxes:
        s = big / max(hi - lo) if S.get("normalize") else 1.0
        inst = bpy.data.objects.new(col.name, None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = col
        inst.scale = (s, s, s)
        w = (hi.x - lo.x) * s
        inst.location = (x - lo.x * s, -(lo.y + hi.y) / 2 * s, -lo.z * s)
        sc.collection.objects.link(inst)
        lo_all = Vector(map(min, lo_all, Vector((x, -(hi.y - lo.y) * s / 2, 0))))
        hi_all = Vector(map(max, hi_all, Vector((x + w, (hi.y - lo.y) * s / 2, (hi.z - lo.z) * s))))
        x += w + .25 * big
    lo, hi = lo_all, hi_all
    ctr = (lo + hi) / 2
    rad = max((hi - lo).length / 2, 1e-3)
    single = len(boxes) == 1
    bpy.ops.mesh.primitive_plane_add(size=rad * 14, location=(ctr.x, ctr.y, lo.z))
    g = bpy.context.object
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.42, .42, .43, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .8
    g.data.materials.append(gm)
    studio(sc, ctr, rad)
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 70
    cam = bpy.data.objects.new("CAM", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.engine = "CYCLES"
    sc.cycles.samples = S["samples"]
    sc.render.resolution_x, sc.render.resolution_y = 960, 540
    sc.view_settings.view_transform = "AgX"
    ang_y = 2 * math.atan(math.tan(cam_d.angle / 2) * 9 / 16)
    ang_x = cam_d.angle
    half_h, half_w = (hi.z - lo.z) / 2 + .05 * rad, (hi.x - lo.x) / 2 + .05 * rad
    dist = max(half_h / math.tan(ang_y / 2), half_w / math.tan(ang_x / 2), rad * .8) * 1.15 + (hi.y - lo.y) / 2
    if single:
        dist = rad / math.tan(ang_y / 2) * 1.08
    el = math.radians(S["elev"])
    n = S["views"]
    for i in range(n):
        a = 2 * math.pi * i / n if single else math.radians(-35 + 70 * i / max(n - 1, 1)) if n > 1 else 0.0
        cam.location = ctr + Vector((dist * math.sin(a) * math.cos(el), -dist * math.cos(a) * math.cos(el),
                                     dist * math.sin(el)))
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=i + 1)
        cam.keyframe_insert("rotation_euler", frame=i + 1)
    set_constant(cam)
    sc.frame_start, sc.frame_end = 1, S["views"]
    bpy.ops.file.make_paths_relative()
    for lib in bpy.data.libraries:
        lib.filepath = bpy.path.relpath(bpy.path.abspath(lib.filepath))
    bpy.ops.wm.save_as_mainfile(filepath=S["scene"], relative_remap=True)
    print("[fal3d] preview scene", S["scene"])


def action_fcurves(action):
    if hasattr(action, "layers") and action.layers:
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
        return out
    return list(getattr(action, "fcurves", []))


def set_constant(ob):
    for fc in action_fcurves(ob.animation_data.action):
        for k in fc.keyframe_points:
            k.interpolation = "CONSTANT"


def _cli():
    ap = argparse.ArgumentParser(description='fal 3D assets: make, clean, concept, run, upload, preview, costs', formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cleanargs(p):
        p.add_argument("--group", default="shared")
        p.add_argument("--height", type=float)
        p.add_argument("--longest", type=float)
        p.add_argument("--scale", type=float)
        p.add_argument("--rot-z", type=float, default=0.0)
        p.add_argument("--faces", type=int, default=150000)
        p.add_argument("--remesh")
        p.add_argument("--material", default="keep")
        p.add_argument("--keep-parts", action="store_true")
        p.add_argument("--smooth-angle", type=float, default=40.0)
        p.add_argument("--glb", action="store_true")

    m = sub.add_parser("make")
    m.add_argument("id")
    m.add_argument("--endpoint", required=True)
    m.add_argument("--prompt")
    m.add_argument("--image")
    m.add_argument("--concept")
    m.add_argument("--concept-endpoint", default="fal-ai/nano-banana-pro")
    m.add_argument("--retexture")
    m.add_argument("--param", action="append", default=[], help="key=json, merged into the model input")
    m.add_argument("--textured", choices=("yes", "no"))
    m.add_argument("--kind", default="prop")
    m.add_argument("--notes", default="")
    m.add_argument("--regen", action="store_true")
    m.add_argument("--preview", action="store_true")
    m.add_argument("--team", help="bill the model request to this team (nickname in TEAMS or a user id)")
    cleanargs(m)
    c = sub.add_parser("clean")
    c.add_argument("id")
    cleanargs(c)
    k = sub.add_parser("concept")
    k.add_argument("prompt")
    k.add_argument("--out", default="concept.png")
    k.add_argument("--endpoint", default="fal-ai/nano-banana-pro")
    r = sub.add_parser("run")
    r.add_argument("endpoint")
    r.add_argument("input")
    r.add_argument("--team")
    u = sub.add_parser("upload")
    u.add_argument("file")
    pv = sub.add_parser("preview")
    pv.add_argument("blend")
    pv.add_argument("collection")
    pv.add_argument("out")
    pv.add_argument("--views", type=int, default=4)
    pv.add_argument("--size", type=int, default=640)
    pv.add_argument("--gpu", action="store_true")
    sub.add_parser("costs")
    a = ap.parse_args()
    copts = lambda a: dict(group=a.group, height=a.height, longest=a.longest, scale=a.scale, rot_z=a.rot_z,
                           faces=a.faces, remesh=a.remesh, material=a.material, keep_parts=a.keep_parts,
                           smooth_angle=a.smooth_angle, glb=a.glb)
    if a.cmd == "make":
        params = {kv.split("=", 1)[0]: json.loads(kv.split("=", 1)[1]) for kv in a.param}
        tx = None if a.textured is None else a.textured == "yes"
        r = make(a.id, endpoint=a.endpoint, prompt=a.prompt, image=a.image, concept_prompt=a.concept,
                 concept_endpoint=a.concept_endpoint, retexture=a.retexture, params=params, textured=tx,
                 kind=a.kind, notes=a.notes, regen=a.regen, preview=a.preview,
                 team=TEAMS.get(a.team, a.team) if a.team else None, **copts(a))
        print(json.dumps(r, indent=1))
    elif a.cmd == "clean":
        print(json.dumps(clean(a.id, **copts(a)), indent=1))
    elif a.cmd == "concept":
        print(json.dumps(concept(a.prompt, Path(a.out), a.endpoint), indent=1))
    elif a.cmd == "run":
        res, h = run(a.endpoint, json.loads(a.input), team=TEAMS.get(a.team, a.team) if a.team else None)
        print(json.dumps({"handle": h, "result": res}, indent=1))
    elif a.cmd == "upload":
        print(upload(a.file))
    elif a.cmd == "preview":
        print(render_preview(a.blend, a.collection, Path(a.out), a.views, a.size, gpu=a.gpu))
    elif a.cmd == "costs":
        print(json.dumps(total_costs(), indent=1))


if __name__ == "__main__":
    if "bpy" in sys.modules:
        args = sys.argv[sys.argv.index("--") + 1:]
        {"blender-clean": blender_clean, "blender-preview": blender_preview}[args[0]](args[1])
    else:
        _cli()
