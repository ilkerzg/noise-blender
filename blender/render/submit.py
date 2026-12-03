import argparse
import json
from pathlib import Path

import farmlib as fl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shot")
    ap.add_argument("--frames", help="A-B (default: the shot's range)")
    ap.add_argument("--samples", type=int, help="override the shot file's samples")
    ap.add_argument("--res", type=int, default=1920,
                    help="render width, 16:9 (finals 1920x1080; the finish upsamples); 0 = the file's")
    ap.add_argument("--adaptive", type=float, help="override the shot file's adaptive sampling noise threshold")
    ap.add_argument("--denoiser", choices=["OPENIMAGEDENOISE", "OPTIX", "NONE"], help="override the file's denoiser")
    ap.add_argument("--machine", default=fl.MACHINE)
    ap.add_argument("--parallel", type=int, default=fl.MAX_RUNNERS)
    ap.add_argument("--force", action="store_true", help="re-render chunks that exist")
    ap.add_argument("--keep-exr", action="store_true", help="keep the slim EXRs whatever --out is")
    ap.add_argument("--no-keep-exr", action="store_true",
                    help="don't keep the slim EXRs (kept by default for finals: --out cont4 or under cont4-stage/)")
    ap.add_argument("--per-frame", action="store_true",
                    help="also print each frame's seconds and its largest Cycles phases (stats always go to "
                         ".farm/stats/<shot>-<chunk>.json)")
    ap.add_argument("--raw", action="store_true", help="no finish (the beauty through the file's view transform)")
    ap.add_argument("--finish-shot", help="finish params of another shot (for test scenes)")
    ap.add_argument("--out", default=None, help="chunk folder (default shader/build/cont4, animatic: cont4-animatic)")
    ap.add_argument("--animatic", action="store_true",
                    help="cheap rhythm/animation check: 960x540 render, 16 spp (unless --samples), data layer 4 spp, "
                         "first-frame guard 30 s, finished 1920x1080 chunks into shader/build/cont4-animatic/")
    ap.add_argument("--max-first", type=float, default=None,
                    help="abort a chunk whose first frame renders (path tracing, after load and sync) longer than "
                         "this (default 90, animatic 30; 0: no guard)")
    a = ap.parse_args()
    if a.max_first is None:
        a.max_first = 30 if a.animatic else 90
    if a.animatic:
        a.res, a.samples = 960, a.samples or 16
        a.out = a.out or str(fl.CONT.parent / "cont4-animatic")
    a.out = a.out or str(fl.CONT)

    b = fl.pack(a.shot)
    lo, hi = (map(int, a.frames.split("-"))) if a.frames else fl.shot_frames(b["shot"], {"scene": b["scene"]})
    out = Path(a.out)
    chunks, c = [], lo - lo % fl.BAR
    while c <= hi:
        clo, chi = max(c, lo), min(c + fl.BAR - 1, hi)
        dst = out / f"c{clo:04d}-{chi:04d}.mp4"
        if a.force or not dst.exists():
            chunks.append((clo, chi, dst))
        c += fl.BAR
    if not chunks:
        print("all chunks exist")
        return
    smp, eff_samples, settings = fl.sampling(b, a.samples, a.adaptive, a.denoiser)
    base = {"mode": "chunk", "bundle_files": b["files"], "bundle_hash": b["hash"], "blend": b["blend"], **smp,
            "raw": a.raw, "max_first_frame_s": a.max_first, "res_x": a.res, "res_y": a.res * 9 // 16,
            "data_samples": 4 if a.animatic else 0, "data_pass": fl.data_pass(a.finish_shot or b["shot"])}
    final = Path(a.out).resolve() == fl.CONT.resolve() or "cont4-stage" in Path(a.out).parts
    if not (a.animatic or a.raw or a.no_keep_exr or a.finish_shot) and (final or a.keep_exr):
        cap, note = fl.exr_keep(b["shot"])
        if note:
            print(note)
        if cap is not None:
            base.update(keep_exr=b["shot"], keep_exr_cap=cap)
    elif not (a.animatic or a.raw or a.no_keep_exr or a.finish_shot):
        print(f"[exr] no EXRs kept: --out {a.out} is neither cont4 nor a cont4-stage/ folder "
              "(stage finals under shader/build/cont4-stage/, or add --keep-exr)")
    params = {}
    if not a.raw:
        base["finish_hash"], base["finish_files"] = fl.finish_package()
        params = fl.finish_params(a.finish_shot or b["shot"], range(lo, hi + 1), borrowed=bool(a.finish_shot))
    app = fl.farm_up(a.machine)

    def saver(dst):
        def cb(r):
            fl.download(r["video"]["url"], dst)
            s = r["stats"]
            ph = {}
            for v in (s.get("phases") or {}).values():
                for k, x in v.items():
                    ph[k] = ph.get(k, 0) + x
            fl.log(f"[chunk] {dst.name}  {s['gpu'].split(',')[0]}  render {s['render_s']} s, job {s['job_s']} s, "
                   f"GPU memory peak {s.get('blender', {}).get('gpu_mem_peak_mb')} MB; "
                   + (f"EXRs kept {s['exr_kept']}; " if s.get("exr_kept") else "") + "phases "
                   + ", ".join(f"{k} {x:.0f} s" for k, x in sorted(ph.items(), key=lambda i: -i[1])))
            if a.per_frame:
                for f, t in (s.get("frame_s") or {}).items():
                    top = sorted((s.get("phases") or {}).get(f, {}).items(), key=lambda i: -i[1])[:6]
                    fl.log(f"[frame] {b['shot']} {f}: {t:.1f} s; " + ", ".join(f"{k} {x:.1f}" for k, x in top))
            sp = fl.STATE / "stats" / f"{b['shot']}-{dst.stem}.json"
            sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_text(json.dumps(s, indent=1))
        return cb

    jobs = [(f"{b['shot']} {dst.stem}",
             dict(base, frames=list(range(clo, chi + 1)), name=dst.stem,
                  finish_params={str(f): params[str(f)] for f in range(clo, chi + 1)} if params else {}),
             saver(dst)) for clo, chi, dst in chunks]
    print(f"{len(jobs)} chunk(s) of {b['shot']} -> {out}")
    fl.warn_cost(b["shot"], sum(chi - clo + 1 for clo, chi, _ in chunks), a.res or 1920, eff_samples, a.machine,
                 jobs=len(jobs), settings=settings)
    res = fl.run_many(app, jobs, a.machine, b["shot"], parallel=a.parallel)
    bad = [k for k, v in res.items() if isinstance(v, Exception)]
    if bad:
        raise SystemExit(f"{len(bad)} chunk(s) failed (rerun to retry): {bad}")


if __name__ == "__main__":
    main()
