import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BLENDER = os.environ.get("NOISE_BLENDER", "/opt/blender/blender")
CACHE = Path("/tmp/noise-farm")
BL_WORKER = Path(__file__).with_name("bl_worker.py")
KEEP_BUNDLES = 4
OPTIX_SEED = Path("/data/noise-farm/optix-seed")
CANCEL_DIR = Path("/data/noise-farm/cancel")
EXR_STORE = Path("/data/noise-farm/exr")


def store_bytes(root):
    total = 0
    for dirpath, _, names in os.walk(root):
        for n in names:
            try:
                total += os.stat(os.path.join(dirpath, n)).st_size
            except OSError:
                pass
    return total


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def gpu_name():
    try:
        return sh(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"]).strip()
    except Exception as e:
        return f"? ({e.__class__.__name__})"


def encode(src, first, n, out):
    tmp = out.with_suffix(".tmp.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", "24", "-start_number", str(first),
                    "-i", str(src / "f%04d.png"), "-frames:v", str(n),
                    "-vf", "format=rgb24,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-x264-params", "open-gop=0",
                    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
                    "-an", str(tmp)], check=True)
    tmp.rename(out)


def encode_clip(src, first, n, out, label=""):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    text = (label.replace(":", r"\:").replace("'", "") + "  " if label else "") + rf"%{{eif\:n+{first}\:d}}"
    tmp = out.with_suffix(".tmp.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", "24", "-start_number", str(first),
                    "-i", str(src / "f%04d.png"), "-frames:v", str(n),
                    "-vf", f"drawtext=fontfile={font}:text='{text}':x=16:y=16:fontsize=h/20:fontcolor=white:"
                           "box=1:boxcolor=black@0.55:boxborderw=6,format=yuv420p",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-g", "24", "-an", str(tmp)], check=True)
    tmp.rename(out)


def fetch(files, digest, kind):
    import httpx
    dst = CACHE / kind / digest
    if (dst / ".ok").exists():
        (dst / ".ok").touch()
        return dst, 0.0
    t = time.time()
    done = sorted((p.parent for p in (CACHE / kind).glob("*/.ok")), key=lambda p: (p / ".ok").stat().st_mtime)
    for old in done[:-KEEP_BUNDLES]:
        shutil.rmtree(old, ignore_errors=True)
    blobs = CACHE / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    for b in blobs.iterdir():
        if b.stat().st_nlink == 1:
            b.unlink()

    def get(item):
        sha, (url, wrap) = item
        b = blobs / sha
        if b.exists():
            return
        tmp = blobs / f"{sha}.{uuid.uuid4().hex[:6]}.part"
        for attempt in range(5):
            try:
                with httpx.stream("GET", url, follow_redirects=True, timeout=600) as r:
                    r.raise_for_status()
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_bytes(1 << 22):
                            f.write(chunk)
                break
            except httpx.HTTPError:
                if attempt == 4:
                    raise
                time.sleep(3 * (attempt + 1))
        if wrap in ("zip", "tar"):
            raw = tmp.with_suffix(".raw")
            if wrap == "zip":
                import zipfile
                with zipfile.ZipFile(tmp) as zf, zf.open("f") as src, open(raw, "wb") as dst_f:
                    shutil.copyfileobj(src, dst_f, 1 << 22)
            else:
                import tarfile
                with tarfile.open(tmp) as tf, tf.extractfile("f") as src, open(raw, "wb") as dst_f:
                    shutil.copyfileobj(src, dst_f, 1 << 22)
            tmp.unlink()
            tmp = raw
        os.replace(tmp, b)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(get, {v["sha"]: (v["url"], v.get("wrap")) for v in files.values()}.items()))
    shutil.rmtree(dst, ignore_errors=True)
    for arc, v in files.items():
        p = (dst / arc).resolve()
        if not p.is_relative_to(dst.resolve()):
            raise ValueError(f"bad bundle path {arc}")
        p.parent.mkdir(parents=True, exist_ok=True)
        os.link(blobs / v["sha"], p)
    (dst / ".ok").touch()
    return dst, time.time() - t


class Worker:
    def __init__(self):
        t = time.time()
        CACHE.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("OPTIX_CACHE_PATH", str(CACHE / "optix-cache"))
        Path(os.environ["OPTIX_CACHE_PATH"]).mkdir(parents=True, exist_ok=True)
        self.gpu = gpu_name()
        driver = self.gpu.split(", ")[1] if self.gpu.count(", ") >= 2 else "unknown"
        self.seed = OPTIX_SEED / f"{Path(BLENDER).resolve().parent.name}-driver-{driver}"
        self.kernel_seed()
        probe = CACHE / "probe"
        probe.mkdir(exist_ok=True)
        cfg = {"warmup": True, "out": str(probe), "frames": [1], "res_x": 64, "res_y": 64, "samples": 4,
               "adaptive_threshold": 0.05, "denoiser": "OPENIMAGEDENOISE", "raw": True}
        log = self._blender(None, cfg, lambda line: None)
        self.device = next((ln.split(" ", 1)[1] for ln in log if ln.startswith("NOISEFARM_DEVICE")), "?")
        self.setup_s = time.time() - t
        self.runner = os.environ.get("FAL_JOB_ID") or uuid.uuid4().hex[:12]
        self.jobs = 0
        self.kernel_publish()
        print(f"[farm] setup {self.setup_s:.1f}s gpu={self.gpu} device={self.device}", flush=True)

    def kernel_seed(self):
        try:
            for f in self.seed.iterdir() if self.seed.is_dir() else ():
                if not f.name.startswith("."):
                    shutil.copy2(f, Path(os.environ["OPTIX_CACHE_PATH"]) / f.name)
        except OSError as e:
            print(f"[farm] kernel cache not seeded: {e}", flush=True)

    def kernel_publish(self):
        try:
            self.seed.mkdir(parents=True, exist_ok=True)
            for f in Path(os.environ["OPTIX_CACHE_PATH"]).iterdir():
                seed = self.seed / f.name
                if f.is_file() and (not seed.exists() or f.stat().st_size > seed.stat().st_size):
                    tmp = self.seed / f".{f.name}.{self.runner}.tmp"
                    shutil.copy2(f, tmp)
                    os.replace(tmp, seed)
        except OSError as e:
            print(f"[farm] kernel cache not published: {e}", flush=True)

    def _blender(self, blend, cfg, on_line, first_limit=0, cancel_key=""):
        import threading
        cancelled = {"v": False}
        cfg_path = Path(cfg["out"]) / "job.json"
        cfg_path.write_text(json.dumps(dict(cfg, t0=time.time())))
        cmd = [BLENDER, "-b", "-y", "--factory-startup"] + ([blend] if blend else []) + \
              ["-P", str(BL_WORKER), "--", str(cfg_path)]
        tail = deque(maxlen=400)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        guard = {"loaded": None, "sampling": None, "first": False, "killed": None}
        prep_limit = max(600.0, 5 * first_limit)
        self.blender_info = {"drivers_blocked": 0, "gpu_mem_peak_mb": 0}
        self.phases = {}

        def watchdog():
            while proc.poll() is None and not guard["first"]:
                now = time.time()
                if guard["sampling"] and now - guard["sampling"] > first_limit:
                    guard["killed"] = f"the first frame's render took more than {first_limit:.0f} s"
                elif guard["loaded"] and not guard["sampling"] and now - guard["loaded"] > prep_limit:
                    guard["killed"] = f"the first frame's sync (BVH, dicing, textures, kernels) took more than " \
                                      f"{prep_limit:.0f} s"
                if guard["killed"]:
                    proc.kill()
                    return
                time.sleep(1)

        def gpu_mem():
            while proc.poll() is None:
                try:
                    mb = max(int(x) for x in sh(["nvidia-smi", "--query-gpu=memory.used",
                                                 "--format=csv,noheader,nounits"]).split())
                    self.blender_info["gpu_mem_peak_mb"] = max(self.blender_info["gpu_mem_peak_mb"], mb)
                except (OSError, ValueError, subprocess.CalledProcessError):
                    return
                time.sleep(2)

        def cancel_watch():
            flag = CANCEL_DIR / cancel_key
            while proc.poll() is None:
                if flag.exists():
                    cancelled["v"] = True
                    proc.kill()
                    return
                time.sleep(5)
        if first_limit:
            threading.Thread(target=watchdog, daemon=True).start()
        threading.Thread(target=gpu_mem, daemon=True).start()
        if cancel_key:
            threading.Thread(target=cancel_watch, daemon=True).start()
        for line in proc.stdout:
            line = line.rstrip("\n")
            tail.append(line)
            if "automatic scripts are disabled" in line or "Auto-run disabled" in line:
                self.blender_info["drivers_blocked"] += 1
            if line.startswith("NOISEFARM_"):
                if line.startswith("NOISEFARM_LOAD"):
                    guard["loaded"] = time.time()
                elif line.startswith("NOISEFARM_SAMPLING"):
                    guard["sampling"] = time.time()
                elif line.startswith(("NOISEFARM_BEAUTY", "NOISEFARM_FRAME")):
                    guard["first"] = True
                elif line.startswith("NOISEFARM_DONE"):
                    guard["done"] = True
                elif line.startswith("NOISEFARM_PHASES"):
                    _, key, js = line.split(" ", 2)
                    self.phases[key] = json.loads(js)
                elif line.startswith("NOISEFARM_CAMREC"):
                    self.blender_info["camrec_s"] = round(self.blender_info.get("camrec_s", 0)
                                                          + float(line.split()[2]), 2)
                elif line.startswith("NOISEFARM_INFO"):
                    self.blender_info.update(json.loads(line.split(" ", 1)[1]))
                print(line, flush=True)
                on_line(line)
            elif not line.startswith("Fra:"):
                print(line[:400], flush=True)
        rc = proc.wait()
        if cancelled["v"]:
            raise RuntimeError(f"CANCELLED by request (flag {cancel_key})")
        if guard["killed"]:
            raise RuntimeError(f"FRAME GUARD: {guard['killed']} (budget); chunk aborted. Tune the shot "
                               "(samples/threshold, bounces, volume step, dicing) and profile one frame with "
                               "submit.py --frames f-f")
        if rc != 0 and guard.get("done"):
            print(f"[farm] blender exited {rc} after writing every frame: ignored", flush=True)
        elif rc != 0:
            crash = sorted(Path("/tmp").glob("*.crash.txt"), key=lambda p: p.stat().st_mtime)
            report = crash[-1].read_text(errors="replace")[-4000:] if crash else ""
            for p in crash:
                p.unlink(missing_ok=True)
            raise RuntimeError("blender failed:\n" + "\n".join(list(tail)[-30:])
                               + (f"\n--- Blender crash report ---\n{report}" if report else ""))
        return list(tail)

    def run(self, job):
        t0 = time.time()
        self.jobs += 1
        work = CACHE / "jobs" / uuid.uuid4().hex[:8]
        frames_dir = work / "frames"
        frames_dir.mkdir(parents=True)
        refinish = job["mode"] == "refinish"
        bundle, dl_bundle = (None, 0.0) if refinish else fetch(job["bundle_files"], job["bundle_hash"], "bundles")
        finish = None
        dl_finish = 0.0
        if not job["raw"] and job.get("finish_files"):
            fdir, dl_finish = fetch(job["finish_files"], job["finish_hash"], "finish")
            import importlib
            old = sys.modules.get("finish")
            if old is not None and not getattr(old, "__file__", "").startswith(str(fdir) + "/"):
                for name in [n for n in sys.modules if n == "finish" or n.startswith("finish.")]:
                    del sys.modules[name]
            sys.path[:] = [p for p in sys.path if not p.startswith(str(CACHE / "finish"))]
            sys.path.insert(0, str(fdir))
            finish = importlib.import_module("finish")
        if finish is None and not job["raw"]:
            raise ValueError("no finish package given; pass raw=true for the plain beauty")
        params = {int(k): v for k, v in (job.get("finish_params") or {}).items()}
        if finish is not None and hasattr(finish, "prepare"):
            finish.prepare(params)

        preview = job["mode"] == "preview"
        keep = job.get("keep_exr") and not preview and not job["raw"] and not refinish
        kept = {"frames": 0, "bytes": 0}
        if keep:
            used = store_bytes(EXR_STORE)
            replace = all((EXR_STORE / job["keep_exr"] / f"f{f:04d}.exr").exists() for f in job["frames"])
            if used > job.get("keep_exr_cap", 0) and not replace:
                keep = False
                kept["skipped"] = f"store at {used / 1e9:.1f} GB, over the cap: prune with farm.py exr-prune"
            else:
                (EXR_STORE / job["keep_exr"]).mkdir(parents=True, exist_ok=True)
        cfg = {"out": str(frames_dir), "frames": job["frames"], "res_x": job["res_x"], "res_y": job["res_y"],
               "samples": job["samples"], "adaptive_threshold": job["adaptive_threshold"],
               "denoiser": job["denoiser"], "lib": str(bundle / "lib") if bundle else "", "raw": job["raw"],
               "exr": job["return_exr"] or job["write_exr"], "data_samples": job["data_samples"],
               "data_pass": job["data_pass"], "persistent": job["persistent"], "engine": job["engine"],
               "wb_color": job["wb_color"]}
        pool = ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 4) - 2)))
        futures, frame_s, beauty_s = [], {}, {}

        def finish_one(f):
            import cv2
            exr = (EXR_STORE / job["keep_exr"] / f"f{f:04d}.exr") if refinish else frames_dir / f"f{f:04d}.exr"
            png = frames_dir / f"f{f:04d}.png"
            if finish is not None:
                rgb = finish.finish_frame(str(exr), f, params.get(f, {}))
                cv2.imwrite(str(png), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            if keep and not refinish:
                from finish.slim import write_slim
                d_exr = frames_dir / f"d{f:04d}.exr"
                cam = frames_dir / f"f{f:04d}.cam.json"
                kept["bytes"] += write_slim(str(exr), str(EXR_STORE / job["keep_exr"] / f"f{f:04d}.exr"),
                                            data_exr=str(d_exr) if d_exr.exists() else None,
                                            camera=json.loads(cam.read_text()) if cam.exists() else None)
                kept["frames"] += 1
            if preview:
                img = cv2.imread(str(png))
                cv2.imwrite(str(frames_dir / f"f{f:04d}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, job["jpeg_quality"]])
            elif not job["return_exr"] and not refinish:
                for p in (exr, frames_dir / f"d{f:04d}.exr", frames_dir / f"f{f:04d}.cam.json"):
                    p.unlink(missing_ok=True)

        def on_line(line):
            parts = line.split()
            if parts[0] == "NOISEFARM_BEAUTY":
                beauty_s[int(parts[1])] = float(parts[2])
            elif parts[0] == "NOISEFARM_FRAME":
                f = int(parts[1])
                frame_s[f] = float(parts[2])
                futures.append(pool.submit(finish_one, f))

        t_render = time.time()
        if refinish:
            missing = [f for f in job["frames"] if not (EXR_STORE / job["keep_exr"] / f"f{f:04d}.exr").exists()]
            if missing:
                raise FileNotFoundError(f"no kept EXR for {job['keep_exr']} frames {missing[:12]}"
                                        f"{' ...' if len(missing) > 12 else ''} ({len(missing)} missing)")
            log, self.phases, self.blender_info = [], {}, {}
            futures += [pool.submit(finish_one, f) for f in job["frames"]]
        else:
            log = self._blender(str(bundle / job["blend"]), cfg, on_line, first_limit=job["max_first_frame_s"],
                                cancel_key=job.get("cancel_key", ""))
        render_s = time.time() - t_render
        for fu in futures:
            fu.result()
        pool.shutdown()
        finish_tail_s = time.time() - t_render - render_s

        out = {"images": [], "exrs": [], "data_exrs": [], "cameras": {}}
        fr = sorted(job["frames"])
        if preview and job.get("clip"):
            if fr != list(range(fr[0], fr[-1] + 1)):
                raise ValueError("a clip needs consecutive frames")
            mp4 = work / f"{job['name']}.mp4"
            encode_clip(frames_dir, fr[0], len(fr), mp4, job.get("clip_label", ""))
            out["video"] = str(mp4)
        elif preview:
            out["images"] = [str(frames_dir / f"f{f:04d}.jpg") for f in fr]
        else:
            if fr != list(range(fr[0], fr[-1] + 1)):
                raise ValueError("a chunk needs consecutive frames")
            mp4 = work / f"{job['name']}.mp4"
            encode(frames_dir, fr[0], len(fr), mp4)
            out["video"] = str(mp4)
        if job["return_exr"]:
            out["exrs"] = [str(frames_dir / f"f{f:04d}.exr") for f in fr]
            out["data_exrs"] = [str(frames_dir / f"d{f:04d}.exr") for f in fr
                                if (frames_dir / f"d{f:04d}.exr").exists()]
            out["cameras"] = {str(f): json.loads((frames_dir / f"f{f:04d}.cam.json").read_text()) for f in fr
                              if (frames_dir / f"f{f:04d}.cam.json").exists()}
        sync = [ln.split(" ", 2) for ln in log if ln.startswith("NOISEFARM_LOAD")]
        out["stats"] = {
            "runner": self.runner, "gpu": self.gpu, "device": self.device, "runner_setup_s": round(self.setup_s, 1),
            "runner_job": self.jobs, "download_s": round(dl_bundle + dl_finish, 1),
            "load_s": float(sync[0][1]) if sync else None, "render_s": round(render_s, 1),
            "frame_s": {str(k): v for k, v in sorted(frame_s.items())}, "finish_tail_s": round(finish_tail_s, 1),
            "beauty_s": {str(k): v for k, v in sorted(beauty_s.items())},
            "job_s": round(time.time() - t0, 1), "blender": self.blender_info, "phases": self.phases,
            "exr_kept": kept if job.get("keep_exr") and not refinish and not preview else None,
        }
        prev = getattr(self, "_prev_work", None)
        if prev:
            shutil.rmtree(prev, ignore_errors=True)
        self._prev_work = work
        self.kernel_publish()
        return out
