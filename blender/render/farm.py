import argparse
import collections
import datetime
import json

import farmlib as fl

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["up", "restart", "down", "delete", "status", "costs", "cancel", "inflight",
                                "refinish", "exr-prune", "exr-ls"])
ap.add_argument("args", nargs="*", help="MACHINE (default GPU-RTXPRO6000); cancel: request ids; refinish/exr: SHOT")
ap.add_argument("--frames", help="refinish: A-B (default: the shot's range); exr-prune: only these frames")
ap.add_argument("--before", help="exr-prune: only EXRs written before this time (YYYY-MM-DDTHH:MM, local): a final rendering right now keeps its fresh ones")
ap.add_argument("--out", help="refinish: chunk folder (default shader/build/cont4)")
ap.add_argument("--client-pid", type=int, action="append", help="cancel: every in-flight job of this client pid")
ap.add_argument("--pool", choices=sorted(fl.POOLS), help="one pool only (default: both)")
ap.add_argument("--max", type=int, help="max runners (GPUs) of the pool's app (defaults: render 20, preview 6)")
ap.add_argument("--by", default="machine", choices=["machine", "agent", "shot", "kind", "account"],
                help="costs: group rows by")
a = ap.parse_args()
a.machine = a.args[0] if a.args and a.cmd in ("up", "restart", "down", "delete") else fl.MACHINE
pools = [a.pool] if a.pool else list(fl.POOLS)
inflight = fl.jload(fl.STATE / "inflight.json", {})
if a.cmd in ("up", "restart"):
    for p in pools:
        print(fl.farm_up(a.machine, a.max, restart=a.cmd == "restart", pool=p))
elif a.cmd in ("exr-ls", "exr-prune"):
    from fal.files import FalFileSystem
    fs = FalFileSystem(team=fl.ACCOUNT)

    def kept(shot):
        return [e for e in fs.ls(f"{fl.EXR_DIR}/{shot}", detail=True) if e["name"].endswith(".exr")]
    if a.cmd == "exr-ls":
        shots = a.args[:1] or [d["name"].rstrip("/").split("/")[-1] for d in fs.ls(fl.EXR_DIR, detail=True)]
        total = 0
        for shot in sorted(shots):
            es = kept(shot)
            fr = sorted(int(e["name"].split("/")[-1][1:5]) for e in es)
            size = sum(e["size"] for e in es)
            total += size
            when = sorted(e["mtime"] for e in es)
            print(f"{shot:6s} {len(es):5d} frames {size / 1e9:6.2f} GB  {fr[0] if fr else '-'}-{fr[-1] if fr else '-'}  "
                  "written " + (" .. ".join(datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M")
                                            for t in (when[0], when[-1])) if when else "-"))
        print(f"total {total / 1e9:.2f} GB (cap {fl.EXR_CAP / 1e9:.0f} GB)")
    else:
        if len(a.args) != 1:
            raise SystemExit("exr-prune takes one shot (and --frames A-B for part of it)")
        shot = a.args[0]
        lo, hi = map(int, a.frames.split("-")) if a.frames else (0, 10 ** 6)
        cut = datetime.datetime.fromisoformat(a.before).timestamp() if a.before else float("inf")
        gone = [e for e in kept(shot) if lo <= int(e["name"].split("/")[-1][1:5]) <= hi and e["mtime"] < cut]
        for e in gone:
            fs.rm(e["name"])
        print(f"deleted {len(gone)} EXRs of {shot} ({sum(e['size'] for e in gone) / 1e9:.2f} GB)"
              + (f" in {lo}-{hi}" if a.frames else "") + (f", written before {a.before}" if a.before else ""))
elif a.cmd == "refinish":
    from pathlib import Path
    if len(a.args) != 1:
        raise SystemExit("refinish takes one shot")
    shot = a.args[0]
    lo, hi = map(int, a.frames.split("-")) if a.frames else fl.noise_passes().SHOTS[shot]
    out = Path(a.out or fl.CONT)
    fh, ff = fl.finish_package()
    params = fl.finish_params(shot, range(lo, hi + 1))
    jobs, c = [], lo - lo % fl.BAR
    while c <= hi:
        clo, chi = max(c, lo), min(c + fl.BAR - 1, hi)
        dst = out / f"c{clo:04d}-{chi:04d}.mp4"

        def saver(r, dst=dst):
            fl.download(r["video"]["url"], dst)
            fl.log(f"[refinish] {dst}  job {r['stats']['job_s']} s")
        fr = list(range(clo, chi + 1))
        jobs.append((f"{shot} refinish {dst.stem}",
                     {"mode": "refinish", "keep_exr": shot, "frames": fr, "name": dst.stem, "finish_hash": fh,
                      "finish_files": ff, "finish_params": {str(f): params[str(f)] for f in fr}}, saver))
        c += fl.BAR
    res = fl.run_many(fl.farm_up(fl.MACHINE), jobs, fl.MACHINE, shot, parallel=fl.MAX_RUNNERS)
    bad = [k for k, v in res.items() if isinstance(v, Exception)]
    if bad:
        raise SystemExit(f"{len(bad)} chunk(s) failed: {bad}")
elif a.cmd == "down":
    for p in pools:
        fl.farm_down(a.machine, p)
elif a.cmd == "delete":
    for p in pools:
        fl.farm_delete(a.machine, p)
elif a.cmd == "status":
    print(json.dumps(fl.farm_status(), indent=1))
elif a.cmd == "inflight":
    import concurrent.futures as cf
    import os

    def state(e):
        r = fl.queue_call("GET", e["status_url"])
        return r.json().get("status") if r.status_code in (200, 202) else f"gone ({r.status_code})"

    def alive(pid):
        try:
            os.kill(pid, 0)
            return True
        except (TypeError, ProcessLookupError, PermissionError):
            return False
    with cf.ThreadPoolExecutor(16) as ex:
        st = dict(zip(inflight, ex.map(state, inflight.values())))
    stale = {k for k, e in inflight.items() if st[k] not in ("IN_QUEUE", "IN_PROGRESS") and not alive(e.get("pid"))}
    for k, e in sorted(inflight.items(), key=lambda i: i[1].get("t", 0)):
        age = (datetime.datetime.now().timestamp() - e.get("t", 0)) / 60
        print(f"{e['request_id']}  pid {e.get('pid', '?'):>6}  {age:6.1f} min  {st[k]:12s} {e.get('label')}"
              + ("  (stale: dropped)" if k in stale else ""))
    if stale:
        with fl.locked("inflight"):
            cur = fl.jload(fl.STATE / "inflight.json", {})
            fl.jsave(fl.STATE / "inflight.json", {k: v for k, v in cur.items() if k not in stale})
        print(f"dropped {len(stale)} stale record(s) (finished or gone, no waiting client)")
elif a.cmd == "cancel":
    pids = set(a.client_pid or [])
    todo = [e for e in inflight.values() if e["request_id"] in a.args or e.get("pid") in pids]
    unknown = set(a.args) - {e["request_id"] for e in todo}
    todo += [{"request_id": r, "app": f"{fl.ACCOUNT}/{fl.app_name(fl.MACHINE)}", "label": "?"} for r in unknown]
    if unknown:
        print(f"not in .farm/inflight.json (queue cancel only, no runner flag): {sorted(unknown)}")
    if not todo:
        raise SystemExit("nothing to cancel")
    fl.cancel(todo)
else:
    rows = fl.cost_rows()
    idle = fl.runner_idle(rows)
    rate = lambda r: fl.RATES.get(r.get("machine")) or 0
    tot = collections.defaultdict(lambda: [0.0, 0.0, 0])

    def add(key, s, usd):
        tot[key][0] += s
        tot[key][1] += usd
        tot[key][2] += 1

    group = (lambda r, kind: (r.get(a.by) or "?", kind)) if a.by != "kind" else (lambda r, kind: (kind, r.get("machine")))
    for r in rows:
        add(group(r, r["kind"]), r["seconds"], r["usd"] or 0)
    for _, s, r in idle:
        add(group(r, "idle (runners)"), s, s * rate(r) / 3600)
    for (g, kind), (s, usd, n) in sorted(tot.items(), key=str):
        print(f"{str(g):24s} {str(kind):16s} {n:5d} rows {s / 3600:8.2f} h  ${usd:9.2f}")
    print("idle (runners) = gaps between jobs on one runner + its keep-alive tail, from the runner ids of the jobs; "
          "old per-command 'idle' rows are ignored (they counted a shared runner once per command)")

    now = datetime.datetime.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for label, since in (("today", day), ("last hour", now - datetime.timedelta(hours=1))):
        acc = collections.defaultdict(lambda: collections.Counter())
        for r in rows:
            if fl._ts(r["t"]) >= since:
                acc[r["account"]][r["kind"]] += r["usd"] or 0
        for end, s, r in idle:
            if end >= since:
                acc[r["account"]]["idle"] += s * rate(r) / 3600
        for acct, c in sorted(acc.items()):
            busy = c["job"] + c["setup"]
            print(f"{label:10s} {acct:20s} ${sum(c.values()):8.2f}  (jobs ${c['job']:.2f}, setup ${c['setup']:.2f}, "
                  f"idle ${c['idle']:.2f} = {100 * c['idle'] / busy if busy else 0:.0f}% of job+setup)")
    print("list prices; L40 rows have no list price. The billed truth is fal's dashboard (Usage, per app).")
