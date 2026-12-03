import argparse
import json

import farmlib as fl


def frames_arg(s):
    out = []
    for part in s.split(","):
        if "-" in part.strip("-"):
            a, b = part.split("-")
            out += range(int(a), int(b) + 1)
        else:
            out.append(int(part))
    return out


def concat(segs, dst):
    import shutil
    import subprocess
    dst.parent.mkdir(parents=True, exist_ok=True)
    if len(segs) == 1:
        shutil.move(str(next(iter(segs.values()))), dst)
        return dst
    lst = dst.with_suffix(".concat.txt")
    lst.write_text("".join(f"file '{segs[k]}'\n" for k in sorted(segs)))
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(dst)], check=True)
    lst.unlink()
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shot")
    ap.add_argument("frames", type=frames_arg)
    ap.add_argument("--res", type=int, default=960, help="output width, 16:9 (960 or 1920)")
    ap.add_argument("--samples", type=int, help="override the shot file's samples")
    ap.add_argument("--adaptive", type=float, help="override the shot file's adaptive sampling noise threshold")
    ap.add_argument("--denoiser", choices=["OPENIMAGEDENOISE", "OPTIX", "NONE"], help="override the file's denoiser")
    ap.add_argument("--raw", action="store_true", help="no finish: the beauty through the file's view transform")
    ap.add_argument("--exr", action="store_true", help="also download the multilayer EXR of the passes")
    ap.add_argument("--machine", default=fl.MACHINE)
    ap.add_argument("--finish-shot", help="finish params of another shot (for test scenes)")
    ap.add_argument("--per-job", type=int, help="frames per job (each job is one GPU; default 6, clips see above)")
    ap.add_argument("--engine", choices=["cycles", "workbench", "eevee"], default="cycles",
                    help="workbench/eevee: cheap motion previews (raw, no finish)")
    ap.add_argument("--wb-color", default="", help="workbench colour type: RANDOM (default, per object), OBJECT, SINGLE, MATERIAL (black in our sets)")
    ap.add_argument("--clip", help="write a 24 fps H.264 clip of the (contiguous) range here, frame numbers burnt in")
    ap.add_argument("--out-dir", default=str(fl.VARS))
    a = ap.parse_args()
    a.frames = sorted(set(a.frames))
    if a.engine != "cycles":
        a.raw, a.exr = True, False
    if a.clip and a.frames != list(range(a.frames[0], a.frames[-1] + 1)):
        raise SystemExit("--clip needs a contiguous frame range (A-B)")

    b = fl.pack(a.shot)
    app = fl.farm_up(a.machine, pool="preview")
    w, h = a.res, a.res * 9 // 16
    smp, eff_samples, settings = fl.sampling(b, a.samples, a.adaptive, a.denoiser)
    base = {"mode": "preview", "bundle_files": b["files"], "bundle_hash": b["hash"], "blend": b["blend"], **smp,
            "res_x": w, "res_y": h, "raw": a.raw, "return_exr": a.exr,
            "data_pass": fl.data_pass(a.finish_shot or b["shot"]), "engine": a.engine, "wb_color": a.wb_color,
            "clip": bool(a.clip), "clip_label": f"{b['shot']} {a.engine}" if a.clip else ""}
    if a.engine != "cycles":
        settings = f"engine {a.engine}" + (f", samples {a.samples or 16}" if a.engine == "eevee" else "")
    params = {}
    if not a.raw:
        base["finish_hash"], base["finish_files"] = fl.finish_package()
        params = fl.finish_params(a.finish_shot or b["shot"], a.frames, out_size=(w, h), borrowed=bool(a.finish_shot))
    out = fl.Path(a.out_dir)
    got = []

    def saver(frames):
        def cb(r):
            if r.get("video"):
                segs[frames[0]] = fl.download(r["video"]["url"], seg_dir / f"seg{frames[0]:04d}.mp4")
            for f, im in zip(frames, r["images"]):
                got.append(str(fl.download(im["url"], out / f"preview-{b['shot']}-{f}.jpg")))
            for f, ex in zip(frames, r.get("exrs") or []):
                got.append(str(fl.download(ex["url"], out / f"preview-{b['shot']}-{f}.exr")))
            for f, ex in zip(frames, r.get("data_exrs") or []):
                got.append(str(fl.download(ex["url"], out / f"preview-{b['shot']}-{f}.data.exr")))
            for f, cam in (r.get("cameras") or {}).items():
                p = out / f"preview-{b['shot']}-{f}.cam.json"
                p.write_text(json.dumps(cam, indent=1))
                got.append(str(p))
            fl.log(f"[preview] {frames}: " + json.dumps({k: r['stats'].get(k) for k in
                                                         ('gpu', 'runner', 'beauty_s', 'frame_s', 'job_s', 'blender',
                                                          'phases')}))
        return cb

    jobs = []
    per_job = a.per_job or (24 if a.clip else 6)
    if a.clip and not a.per_job:
        spf, basis = fl.estimate(b["shot"], 1, w, eff_samples or 128, a.machine, 1, a.engine)[1:]
        if basis.startswith("median"):
            per_job = max(4, min(len(a.frames), int(2400 // max(spf, 0.1))))
    per_job = max(1, per_job)
    segs = {}
    seg_dir = fl.SCRATCH / f"clip-{fl.os.getpid()}"
    fl.warn_cost(b["shot"], len(a.frames), w, eff_samples, a.machine, jobs=-(-len(a.frames) // per_job),
                 settings=settings, engine=a.engine)
    for i in range(0, len(a.frames), per_job):
        fr = a.frames[i:i + per_job]
        args = dict(base, frames=fr, name=f"preview-{fr[0]}",
                    finish_params={str(f): params[str(f)] for f in fr} if params else {})
        jobs.append((f"{b['shot']} preview {fr[0]}..{fr[-1]}", args, saver(fr)))
    res = fl.run_many(app, jobs, a.machine, b["shot"], parallel=len(jobs))
    if a.clip and len(segs) == len(jobs):
        got.append(str(concat(segs, fl.Path(a.clip))))
    for f in segs.values():
        f.unlink(missing_ok=True)
    if seg_dir.exists():
        seg_dir.rmdir()
    for p in sorted(got):
        print(p)
    if any(isinstance(v, Exception) for v in res.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
