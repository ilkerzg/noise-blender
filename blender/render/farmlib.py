import concurrent.futures as cf
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import types
import uuid
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OPEN = ROOT.parent
CONT = Path(os.environ.get("NOISE_CONT", OPEN / "shader" / "build" / "cont4"))
VARS = Path("/tmp/vars")
STATE = HERE / ".farm"
CACHE = HERE / ".cache"
COSTS = HERE / "costs.jsonl"
BLRUN = ROOT / "lib" / "blrun"
FAL = HERE / ".venv" / "bin" / "fal"
SCRATCH = Path("/tmp/noise-pack")
BAR = 48
MACHINE = os.environ.get("NOISE_FARM_MACHINE", "GPU-RTXPRO6000")
MAX_RUNNERS = int(os.environ.get("NOISE_FARM_MAX", "20"))
POOLS = {"render": MAX_RUNNERS, "preview": int(os.environ.get("NOISE_FARM_PREVIEW_MAX", "6"))}
WARN_USD = 5.0
EXR_CAP = float(os.environ.get("NOISE_FARM_EXR_CAP_GB", "60")) * 1e9
EXR_DIR = "data/noise-farm/exr"
AGENT = os.environ.get("NOISE_AGENT") or Path(os.environ.get("PI_SESSION_FILE", "user")).stem
AGENT = "local" if AGENT[:1].isdigit() else AGENT
KEEP_ALIVE = 30
RATES = {"GPU-RTXPRO6000": 4.00, "GPU-H100": 4.50, "GPU-H200": 6.00, "GPU-B200": 7.99, "GPU-L40": None}
CODE = ("farm_app.py", "farm_worker.py", "bl_worker.py")
_print_lock = threading.Lock()


def log(*a):
    with _print_lock:
        print(*a, flush=True)


@contextmanager
def locked(name):
    STATE.mkdir(parents=True, exist_ok=True)
    f = open(STATE / f"{name}.lock", "a")
    fcntl.flock(f, fcntl.LOCK_EX)
    try:
        yield
    finally:
        f.close()


def jload(p, default):
    try:
        return json.loads(Path(p).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def jsave(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=1))
    os.replace(tmp, p)


def noise_passes():
    if "noise_passes" not in sys.modules:
        sys.modules.setdefault("bpy", types.ModuleType("bpy"))
        sys.path.insert(0, str(ROOT / "lib"))
        import noise_passes
    return sys.modules["noise_passes"]


def resolve_shot(shot):
    p = Path(shot)
    if p.suffix == ".blend":
        p = p.resolve()
        return p.stem, p
    return shot, ROOT / "shots" / f"{shot}.blend"


def shot_frames(name, manifest):
    sh = noise_passes().SHOTS
    if name in sh:
        return sh[name]
    s = manifest["scene"]
    return s["frame_start"], s["frame_end"]


def data_pass(shot):
    return jload(ROOT / "shots" / f"{shot}.display.json", {}).get("data_pass", "single")


def exr_keep(shot):
    pol = jload(HERE / "exr_policy.json", {})
    if shot in pol.get("mp4_only", []):
        return None, f"[exr] {shot} is MP4-only (exr_policy.json): no EXRs kept"
    res = {s: n for s, n in pol.get("reserve", {}).items() if s != shot}
    if shot in pol.get("reserve", {}) or not res:
        return EXR_CAP, ""
    import datetime
    from fal.files import FalFileSystem
    fs = FalFileSystem(team=ACCOUNT)
    since = datetime.datetime.fromisoformat(pol["reserve_since"]).timestamp()
    left = {s: max(0, n - sum(e["mtime"] >= since and e["name"].endswith(".exr")
                              for e in fs.ls(f"{EXR_DIR}/{s}", detail=True))) for s, n in res.items()}
    held = sum(left.values()) * pol["mb_per_frame"] * 1e6
    return EXR_CAP - held, (f"[exr] {shot} keeps EXRs only while the store stays under {(EXR_CAP - held) / 1e9:.1f} GB: "
                            f"{held / 1e9:.1f} GB of the {EXR_CAP / 1e9:.0f} GB cap is reserved for "
                            + ", ".join(f"{s} ({n} frames)" for s, n in left.items() if n)) if held else ""


def file_hash(p, cache):
    st = p.stat()
    key = str(p)
    hit = cache.get(key)
    if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns:
        return hit[2]
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    cache[key] = [st.st_size, st.st_mtime_ns, h.hexdigest()]
    return cache[key][2]


def url_ok(url):
    import httpx
    try:
        return httpx.head(url, follow_redirects=True, timeout=30).status_code == 200
    except httpx.HTTPError:
        return False


def upload_one(p, sha):
    import zipfile
    SCRATCH.mkdir(parents=True, exist_ok=True)
    for old in SCRATCH.glob("*.*.zip"):
        try:
            os.kill(int(old.name.split(".")[1]), 0)
        except (ProcessLookupError, ValueError):
            old.unlink(missing_ok=True)
        except PermissionError:
            pass
    tar = SCRATCH / f"{sha[:24]}.{os.getpid()}.zip"
    with zipfile.ZipFile(tar, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(p, arcname="f")
    deadline = 180 + tar.stat().st_size / 300e3
    code = "import sys, fal_client; print(fal_client.upload_file(sys.argv[1]))"
    try:
        for attempt in range(6):
            try:
                r = subprocess.run([sys.executable, "-c", code, str(tar)], capture_output=True, text=True,
                                   timeout=deadline)
                url = r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else None
                if url and url.startswith("https://"):
                    return url
                err = (r.stderr.strip().splitlines() or ["?"])[-1]
            except subprocess.TimeoutExpired:
                err = f"no answer in {deadline:.0f} s"
            if attempt == 5:
                raise RuntimeError(f"upload of {p} failed: {err}")
            log(f"[pack] upload of {p.name} failed ({err}), retry {attempt + 1}/5")
            time.sleep(10 * (attempt + 1))
    finally:
        tar.unlink()


def upload_members(kind, members):
    with locked("hashes"):
        hc = jload(CACHE / "hashes.json", {})
        shas = {arc: file_hash(p, hc) for arc, p in members}
        jsave(CACHE / "hashes.json", hc)
    digest = hashlib.sha256("\n".join(f"{a}:{shas[a]}" for a in sorted(shas)).encode()).hexdigest()[:32]
    size = sum(p.stat().st_size for _, p in members)
    blobs = jload(CACHE / "blobs.json", {})
    paths = dict(members)
    known = {a for a in shas if shas[a] in blobs}
    with cf.ThreadPoolExecutor(16) as ex:
        alive = dict(zip(known, ex.map(lambda a: url_ok(blobs[shas[a]]["url"]), known)))
    todo = sorted({shas[a]: a for a in shas if not alive.get(a)}.items())
    if todo:
        mb = sum(paths[a].stat().st_size for _, a in todo) / 1e6
        log(f"[pack] {kind}: uploading {len(todo)} of {len(members)} files ({mb:.1f} MB); the rest are cached")

        def send(item):
            sha, a = item
            with locked(f"blob-{sha[:16]}"):
                cur = jload(CACHE / "blobs.json", {}).get(sha)
                if cur and cur["url"] != blobs.get(sha, {}).get("url") and url_ok(cur["url"]):
                    return sha, cur
                t = time.time()
                url = upload_one(paths[a], sha)
                rec = {"url": url, "wrap": "zip", "bytes": paths[a].stat().st_size, "name": a,
                       "t": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t, 1)}
                with locked("blobs"):
                    b = jload(CACHE / "blobs.json", {})
                    b[sha] = rec
                    jsave(CACHE / "blobs.json", b)
                return sha, rec
        with cf.ThreadPoolExecutor(2) as ex:
            for sha, rec in ex.map(send, todo):
                blobs[sha] = rec
    return digest, {a: {"url": blobs[shas[a]]["url"], "sha": shas[a], "wrap": blobs[shas[a]].get("wrap")}
                    for a in sorted(shas)}, size


def manifest(blend):
    key = re.sub(r"[^A-Za-z0-9_.-]", "_", str(blend.relative_to(ROOT) if blend.is_relative_to(ROOT) else blend))
    mpath = CACHE / "manifests" / f"{key}.json"
    fixed = SCRATCH / "fixed" / key
    old = jload(mpath, None)

    def stamp(paths):
        out = {}
        for p in paths:
            try:
                st = os.stat(p)
                out[p] = [st.st_size, st.st_mtime_ns]
            except FileNotFoundError:
                out[p] = None
        return out

    if old and "sampling" in old["m"]["scene"] and old["stamp"] == stamp(list(old["stamp"])) \
            and (not old["m"]["fixed"] or fixed.exists()):
        return old["m"], fixed
    out = SCRATCH / f"manifest-{os.getpid()}.json"
    SCRATCH.mkdir(parents=True, exist_ok=True)
    fixed.parent.mkdir(parents=True, exist_ok=True)
    log(f"[pack] listing dependencies of {blend.name} in Blender ...")
    r = subprocess.run([sys.executable, str(BLRUN), str(HERE / "pack_bl.py"), "--", str(blend), str(out), str(fixed)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise SystemExit(f"pack_bl failed on {blend}:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    m = json.loads(out.read_text())
    out.unlink()
    files = [m["blend"]] + m["files"]
    jsave(mpath, {"stamp": stamp(files), "m": m})
    return m, fixed


def pack(shot, upload=True):
    name, blend = resolve_shot(shot)
    if not blend.exists():
        raise SystemExit(f"no such shot file: {blend}")
    m, fixed = manifest(blend)
    errors = []
    if m["missing"]:
        errors.append("missing files:\n  " + "\n  ".join(m["missing"]))
    if m["absolute"]:
        errors.append("absolute paths inside libraries (make them relative, //...):\n  " +
                      "\n  ".join(f"{a['library']}: {a['id']} -> {a['path']}" for a in m["absolute"]))
    members = []
    for p in [blend] + [Path(f) for f in m["files"]]:
        if not p.resolve().is_relative_to(ROOT):
            errors.append(f"outside {ROOT}: {p}")
            continue
        src = fixed if (p == blend and m["fixed"]) else p
        members.append((str(p.resolve().relative_to(ROOT)), src))
    for d in m["dirs"]:
        d = Path(d)
        if not d.resolve().is_relative_to(ROOT):
            errors.append(f"outside {ROOT}: {d}/")
            continue
        members += [(str(f.resolve().relative_to(ROOT)), f) for f in sorted(d.rglob("*")) if f.is_file()]
    members.append(("lib/noise_passes.py", ROOT / "lib" / "noise_passes.py"))
    if errors:
        raise SystemExit(f"cannot pack {blend}:\n" + "\n".join(errors))
    if m["fixed"]:
        log(f"[pack] note: {blend.name} stores absolute paths; bundled a relative copy (fix it in the shot script)")
    members = sorted(set(members))
    rel = str(blend.resolve().relative_to(ROOT))
    if not upload:
        return {"shot": name, "blend": rel, "n_files": len(members),
                "bytes": sum(p.stat().st_size for _, p in members), "scene": m["scene"]}
    digest, files, size = upload_members("bundle", members)
    return {"shot": name, "blend": rel, "hash": digest, "files": files, "n_files": len(members), "bytes": size,
            "scene": m["scene"]}


def finish_package():
    root = HERE / "finish"
    if not (root / "__init__.py").exists():
        raise SystemExit(f"{root}/__init__.py not found (the finish's finish port); use --raw for the plain beauty")
    members = [(str(p.relative_to(HERE)), p) for p in sorted(root.rglob("*"))
               if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".pyc", ".jpg", ".png", ".exr"}]
    digest, files, _ = upload_members("finish", members)
    return digest, files


def finish_params(shot, frames, out_size=None, borrowed=False):
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import finish
    frames = list(frames)
    if borrowed:
        s0, s1 = noise_passes().SHOTS[shot]
        src = {f: min(s0 + f - frames[0], s1) for f in frames}
        got = finish.params_for(shot, sorted(set(src.values())))
        p = {str(f): dict(got[str(src[f])]) for f in frames}
    else:
        p = finish.params_for(shot, frames)
    if out_size:
        for v in p.values():
            v["out_size"] = list(out_size)
    return p


ACCOUNT = os.environ.get("NOISE_FARM_ACCOUNT", "")
DEV = os.environ.get("NOISE_FARM_DEV") == "1"


def code_hash():
    return hashlib.sha256(b"".join((HERE / n).read_bytes() for n in CODE)).hexdigest()[:12]


def app_name(machine, pool="render"):
    name = "noise-farm" if machine == "GPU-RTXPRO6000" else f"noise-farm-{machine.lower().removeprefix('gpu-')}"
    name += "" if pool == "render" else f"-{pool}"
    return f"{name}-dev" if DEV else name


def pool_of(args):
    return "preview" if args.get("mode") == "preview" else "render"


def fal_cli(*args, timeout=600, env=None):
    r = subprocess.run([str(FAL), *args, "--team", ACCOUNT], cwd=HERE, capture_output=True, text=True,
                       timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise SystemExit(f"fal {' '.join(args)} failed:\n{(r.stdout + r.stderr)[-4000:]}")
    return r.stdout


def _deploy(machine, name, max_runners):
    log(f"[farm] deploying {name} ({machine}, max {max_runners}) on {ACCOUNT} ...")
    t = time.time()
    env = dict(os.environ, NOISE_FARM_MACHINE=machine, NOISE_FARM_MAX=str(max_runners),
               NOISE_FARM_KEEPALIVE=str(KEEP_ALIVE))
    out = fal_cli("deploy", "farm_app.py::NoiseFarm", "--app-name", name, "--auth", "private", "--reset-scale",
                  "--yes", "--attach", timeout=3600, env=env)
    (STATE / f"deploy-{name}.log").write_text(out)
    mo = re.search(r"https://(?:queue\.)?fal\.run/([\w-]+/" + re.escape(name) + r")\b", out)
    st = {"app_id": mo.group(1) if mo else f"{ACCOUNT}/{name}", "name": name, "account": ACCOUNT,
          "machine": machine, "max": max_runners, "keep_alive": KEEP_ALIVE, "code": code_hash(),
          "deployed": time.strftime("%Y-%m-%dT%H:%M:%S"), "deploy_s": round(time.time() - t, 1)}
    log(f"[farm] {name} deployed: {st['app_id']} ({st['deploy_s']} s)")
    return st


def _scale(name, max_runners):
    fal_cli("apps", "scale", name, "--min-concurrency", "0", "--max-concurrency", str(max_runners),
            "--keep-alive", str(KEEP_ALIVE))
    log(f"[farm] {name} scaled to 0..{max_runners} runners, keep-alive {KEEP_ALIVE} s")


def farm_up(machine=MACHINE, max_runners=None, restart=False, pool="render"):
    name = app_name(machine, pool)
    with locked(f"deploy-{name}"):
        sp = STATE / f"deploy-{name}.json"
        st = jload(sp, None)
        if st is None or restart:
            st = _deploy(machine, name, max_runners or (st or {}).get("max") or POOLS[pool])
            jsave(sp, st)
        elif st["max"] == 0 or (max_runners and max_runners != st["max"]) or st.get("keep_alive") != KEEP_ALIVE:
            st["max"] = max_runners or st["max"] or POOLS[pool]
            st["keep_alive"] = KEEP_ALIVE
            _scale(name, st["max"])
            jsave(sp, st)
        if st.get("code") != code_hash():
            log(f"[farm] note: farm code changed since {name} was deployed; `farm.py restart {machine}` applies it")
        return st["app_id"]


def farm_down(machine=MACHINE, pool="render"):
    name = app_name(machine, pool)
    with locked(f"deploy-{name}"):
        sp = STATE / f"deploy-{name}.json"
        st = jload(sp, None)
        if st is None:
            log(f"[farm] {name} is not deployed")
            return
        fal_cli("apps", "scale", name, "--min-concurrency", "0", "--max-concurrency", "1", "--keep-alive", "0")
        rs = json.loads(fal_cli("apps", "runners", name, "--json", timeout=120))
        for r in (rs.get("runners", rs) if isinstance(rs, dict) else rs):
            fal_cli("runners", "stop", r["runner_id"])
        st["max"], st["keep_alive"] = 0, 0
        jsave(sp, st)
        log(f"[farm] {name} down: keep-alive 0, runners stopped")


def farm_delete(machine=MACHINE, pool="render"):
    name = app_name(machine, pool)
    with locked(f"deploy-{name}"):
        if not (STATE / f"deploy-{name}.json").exists():
            log(f"[farm] {name} is not deployed")
            return
        fal_cli("apps", "delete", name)
        (STATE / f"deploy-{name}.json").unlink(missing_ok=True)
        log(f"[farm] {name} deleted from {ACCOUNT}")


def farm_status():
    out = []
    for sp in sorted(STATE.glob("deploy-*.json")):
        st = jload(sp, None)
        if not st:
            continue
        try:
            rs = json.loads(fal_cli("apps", "runners", st["name"], "--json", timeout=120))
            rs = rs.get("runners", rs) if isinstance(rs, dict) else rs
            st["runners"] = [{k: r.get(k) for k in ("runner_id", "state", "in_flight_requests", "uptime_seconds",
                                                    "expiration_countdown")} for r in rs]
        except (SystemExit, ValueError, subprocess.TimeoutExpired) as e:
            st["runners"] = f"? ({str(e)[:300]})"
        out.append(st)
    for sp in sorted(STATE.glob("app-*.json")):
        st = jload(sp, None)
        if st:
            try:
                os.kill(st["pid"], 0)
                st["alive"] = True
            except (ProcessLookupError, PermissionError):
                st["alive"] = False
            out.append(st)
    return out


def cost_log(**kw):
    rate = RATES.get(kw.get("machine"))
    kw["usd"] = round(kw["seconds"] * rate / 3600, 4) if rate else None
    kw["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    kw["agent"] = AGENT
    kw["account"] = ACCOUNT
    kw["keep_alive"] = KEEP_ALIVE
    with locked("costs"):
        with open(COSTS, "a") as f:
            f.write(json.dumps(kw) + "\n")


def _ts(s):
    import datetime
    return datetime.datetime.fromisoformat(s)


def cost_rows():
    out = []
    for ln in open(COSTS):
        r = json.loads(ln)
        if r["kind"] == "idle":
            continue
        r["account"] = r.get("account") or "fal-ai"
        r.setdefault("keep_alive", 180 if r["account"] == "fal-ai" else 120)
        out.append(r)
    return out


def runner_idle(rows):
    import datetime
    by = {}
    for r in rows:
        if r["kind"] == "job" and r.get("runner"):
            by.setdefault(r["runner"], []).append(r)
    out = []
    for rs in by.values():
        rs.sort(key=lambda r: r["t"])
        prev_end = None
        for r in rs:
            end = _ts(r["t"])
            start = end - datetime.timedelta(seconds=r["seconds"])
            if prev_end is not None and start > prev_end:
                out.append((start, min((start - prev_end).total_seconds(), r["keep_alive"]), r))
            prev_end = max(prev_end or end, end)
        last = rs[-1]
        out.append((prev_end + datetime.timedelta(seconds=last["keep_alive"]), float(last["keep_alive"]), last))
    return out


def estimate(shot, n_frames, res_x, samples, machine=MACHINE, jobs=1, engine="cycles"):
    hist = [r for r in cost_rows() if r["kind"] == "job" and r.get("shot") == shot and r.get("frames")
            and (r.get("res") or [0])[0] and r.get("engine", "cycles") == engine]
    same = [r for r in hist if r["res"][0] == res_x][-12:]
    if same:
        per = sorted(r["seconds"] / r["frames"] for r in same)
        spf, basis = per[len(per) // 2], f"median of {len(same)} recent {shot} jobs at {res_x} px"
    elif hist:
        per = sorted(r["seconds"] / r["frames"] * (res_x / r["res"][0]) ** 2 for r in hist[-12:])
        spf, basis = per[len(per) // 2], f"median of {len(hist[-12:])} recent {shot} jobs, scaled to {res_x} px"
    elif engine != "cycles":
        spf, basis = 2.0, f"a guess for {engine} (no {shot} history)"
    else:
        spf, basis = 10.4 * (res_x / 1920) ** 2 * samples / 128, "the benchmark scene"
    rate = RATES.get(machine) or 4.0
    return (n_frames * spf + jobs * (15 + KEEP_ALIVE)) * rate / 3600, spf, basis


def warn_cost(shot, n_frames, res_x, samples, machine=MACHINE, jobs=1, settings="", engine="cycles"):
    usd, spf, basis = estimate(shot, n_frames, res_x, samples or 128, machine, jobs, engine)
    msg = (f"[cost] estimate ${usd:.2f}: {n_frames} frame(s) x ~{spf:.0f} s ({basis}), {jobs} job(s); "
           f"{res_x} px wide, {settings}")
    log(msg if usd <= WARN_USD else f"{msg}\n[cost] WARNING: above ${WARN_USD:.0f}; reduce frames/samples/res "
                                    "or confirm the spend")
    return usd


def sampling(bundle, samples=None, adaptive=None, denoiser=None):
    f = bundle["scene"].get("sampling") or {}
    fields = {"samples": samples or 0, "adaptive_threshold": adaptive or 0, "denoiser": denoiser or "",
              "file_samples": f.get("samples")}
    eff_s = samples or f.get("samples")
    eff_a = adaptive or (f.get("adaptive_threshold") if f.get("adaptive", True) else "off")
    src = lambda flag: "flag" if flag else "file"
    desc = (f"samples {eff_s} ({src(samples)}), adaptive {eff_a} ({src(adaptive)}), denoiser "
            f"{denoiser or f.get('denoiser')} ({src(denoiser)}), max bounces {f.get('max_bounces')} (file)")
    return fields, eff_s, desc


_auth = {"t": 0.0, "h": None}
_auth_lock = threading.Lock()


def auth_headers():
    if os.environ.get("FAL_KEY"):
        return {"Authorization": f"Key {os.environ['FAL_KEY']}"}
    with _auth_lock:
        if _auth["h"] is None or time.time() - _auth["t"] > 600:
            from fal.auth import UserAccess
            ua = UserAccess()
            _auth["h"] = {"Authorization": ua.bearer_token, "X-Fal-User-Id": ua.get_account(ACCOUNT)["user_id"]}
            _auth["t"] = time.time()
        return dict(_auth["h"])


def queue_call(method, url, **kw):
    import httpx
    for attempt in range(6):
        try:
            r = httpx.request(method, url, headers=auth_headers(), timeout=120, **kw)
        except httpx.TransportError as e:
            log(f"[queue] {e.__class__.__name__}, retrying")
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code in (502, 503, 504):
            time.sleep(5 * (attempt + 1))
            continue
        return r
    raise RuntimeError(f"{method} {url}: no answer")


def error_text(r):
    try:
        d = r.json().get("detail", r.json())
    except ValueError:
        return r.text[:3000]
    if isinstance(d, list):
        return "; ".join(f"{'.'.join(map(str, e.get('loc', [])))}: {e.get('msg')}" for e in d)[:3000]
    return str(d)[:6000]


CANCEL_DIR = "data/noise-farm/cancel"
_mine = {}


def cancel(entries):
    def one(e):
        r = queue_call("PUT", f"https://queue.fal.run/{e['app']}/requests/{e['request_id']}/cancel")
        msg = f"queue {r.status_code}"
        if e.get("cancel_key"):
            flag = SCRATCH / f"cancel-{e['cancel_key']}"
            SCRATCH.mkdir(parents=True, exist_ok=True)
            flag.write_text(e["request_id"])
            try:
                fal_cli("files", "upload", str(flag), f"{CANCEL_DIR}/{e['cancel_key']}", timeout=120)
                msg += ", runner flag set"
            finally:
                flag.unlink(missing_ok=True)
        log(f"[cancel] {e.get('label')} {e['request_id']}: {msg}")
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(one, entries))
    gone = {e["request_id"] for e in entries}
    with locked("inflight"):
        inflight = jload(STATE / "inflight.json", {})
        jsave(STATE / "inflight.json", {k: v for k, v in inflight.items() if v["request_id"] not in gone})


def cancel_mine(signum=None, frame=None):
    if _mine:
        log(f"[cancel] signal {signum}: cancelling {len(_mine)} in-flight job(s) of this client")
        cancel(list(_mine.values()))
    os._exit(130 if signum == 2 else 143)


def install_cancel():
    import signal
    signal.signal(signal.SIGINT, cancel_mine)
    signal.signal(signal.SIGTERM, cancel_mine)


def run_job(app_id, args, label, machine, shot, _retry=True):
    key = hashlib.sha256(json.dumps([app_id, args], sort_keys=True).encode()).hexdigest()[:20]
    with locked("inflight"):
        inflight = jload(STATE / "inflight.json", {})
        req = inflight.get(key)
    if req and queue_call("GET", req["status_url"]).status_code != 200:
        req = None
    if req:
        log(f"[{label}] reattached {req['request_id']}")
        with locked("inflight"):
            inflight = jload(STATE / "inflight.json", {})
            inflight[key] = req = dict(req, pid=os.getpid())
            jsave(STATE / "inflight.json", inflight)
    else:
        ck = f"{key}-{uuid.uuid4().hex[:8]}"
        r = queue_call("POST", f"https://queue.fal.run/{app_id}/", json=dict(args, cancel_key=ck))
        if r.status_code != 200:
            raise RuntimeError(f"submit refused ({r.status_code}): {error_text(r)}")
        req = {k: r.json()[k] for k in ("request_id", "status_url", "response_url")}
        code = jload(STATE / f"deploy-{app_id.split('/')[-1]}.json", {}).get("code")
        req = dict(req, app=app_id, label=label, t=time.time(), cancel_key=ck, pid=os.getpid(), code=code)
        with locked("inflight"):
            inflight = jload(STATE / "inflight.json", {})
            inflight[key] = req
            jsave(STATE / "inflight.json", inflight)
        log(f"[{label}] submitted {req['request_id']}")
    _mine[key] = req
    rid = req["request_id"]
    t_sub, t_run = time.time(), None
    gone = False
    while True:
        r = queue_call("GET", req["status_url"])
        if r.status_code in (404, 410):
            gone = True
            break
        st = r.json().get("status")
        if st == "IN_PROGRESS" and t_run is None:
            t_run = time.time()
            log(f"[{label}] running (queued {t_run - t_sub:.0f} s)")
        if st == "COMPLETED":
            break
        time.sleep(4)
    r = None if gone else queue_call("GET", req["response_url"])
    if gone or (r.status_code >= 500 and _retry):
        with locked("inflight"):
            inflight = jload(STATE / "inflight.json", {})
            inflight.pop(key, None)
            jsave(STATE / "inflight.json", inflight)
        _mine.pop(key, None)
        if not _retry:
            raise RuntimeError(f"job {rid} lost twice (app gone or runner died)")
        log(f"[{label}] job {rid} lost ({'app gone' if gone else r.status_code}); resubmitting once")
        return run_job(farm_up(machine, pool=pool_of(args)), args, label, machine, shot, _retry=False)
    t_done = time.time()
    with locked("inflight"):
        inflight = jload(STATE / "inflight.json", {})
        inflight.pop(key, None)
        jsave(STATE / "inflight.json", inflight)
    _mine.pop(key, None)
    if r.status_code != 200:
        if t_run:
            cost_log(kind="failed", shot=shot, label=label, frames=len(args["frames"]), machine=machine,
                     seconds=round(time.time() - t_run, 1), request_id=rid, app=app_id,
                     engine=args.get("engine", "cycles"), error=error_text(r)[:200])
        raise RuntimeError(f"job {rid} failed ({r.status_code}): {error_text(r)}")
    res = r.json()
    s = res.get("stats", {})
    run_s = t_done - (t_run or t_sub)
    cost_log(kind="job", shot=shot, label=label, frames=len(args["frames"]), machine=machine, gpu=s.get("gpu"),
             seconds=round(max(run_s, s.get("job_s", 0)), 1), request_id=rid, runner=s.get("runner"),
             samples=args.get("samples") or args.get("file_samples"), res=[args.get("res_x"), args.get("res_y")],
             app=app_id, engine=args.get("engine", "cycles"))
    if s.get("runner_job") == 1:
        cost_log(kind="setup", shot=shot, label=label, machine=machine, gpu=s.get("gpu"),
                 seconds=s.get("runner_setup_s", 0), runner=s.get("runner"))
    res["_client"] = {"queued_s": round((t_run or t_done) - t_sub, 1), "run_s": round(run_s, 1)}
    if s.get("code") != req.get("code"):
        log(f"[{label}] note: answered by farm revision {s.get('code')} (pinned at submission: {req.get('code')})")
    if (args.get("clip") and not res.get("video")) or \
            (args.get("engine", "cycles") != "cycles" and not (s.get("blender") or {}).get("engine")):
        raise RuntimeError(f"job {rid} was answered by a farm revision without engine/clip support "
                           f"(code {s.get('code')}): rerun the command")
    return res


def run_many(app_id, jobs, machine, shot, parallel):
    install_cancel()
    out = {}
    with cf.ThreadPoolExecutor(max(1, parallel)) as ex:
        futs = {ex.submit(run_job, app_id, a, lab, machine, shot): (lab, cb) for lab, a, cb in jobs}
        for fu in cf.as_completed(futs):
            lab, cb = futs[fu]
            try:
                r = fu.result()
                cb(r)
                out[lab] = r
            except Exception as e:
                log(f"[{lab}] FAILED: {e}")
                out[lab] = e
    return out


def download(url, dst):
    import httpx
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=600) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for b in r.iter_bytes(1 << 20):
                f.write(b)
    if dst.suffix != ".zip" and open(tmp, "rb").read(4) == b"PK\x03\x04":
        import zipfile
        raw = dst.with_name(dst.name + ".raw")
        with zipfile.ZipFile(tmp) as zf, zf.open(zf.namelist()[0]) as src, open(raw, "wb") as out:
            for b in iter(lambda: src.read(1 << 20), b""):
                out.write(b)
        tmp.unlink()
        tmp = raw
    os.replace(tmp, dst)
    return dst
