import argparse
import statistics
import threading

import farmlib as fl

CASES = [("1080p", 1920, 1080, 128), ("1080p", 1920, 1080, 256), ("2160p", 3840, 2160, 64),
         ("2160p", 3840, 2160, 128)]
FRAMES = [0, 12, 24, 36]


def cold_start(first):
    s = first["stats"]
    return {"queued_s": first["_client"]["queued_s"], "setup_s": s.get("runner_setup_s"),
            "fresh_runner": s.get("runner_job") == 1}


def bench(machine, bundle, results):
    app = fl.farm_up(machine)
    rows, first = [], None
    for label, w, h, spp in CASES:
        args = {"mode": "preview", "bundle_files": bundle["files"], "bundle_hash": bundle["hash"],
                "blend": bundle["blend"], "frames": FRAMES, "res_x": w, "res_y": h, "samples": spp, "raw": True,
                "return_exr": False, "write_exr": True, "denoiser": "OPENIMAGEDENOISE", "adaptive_threshold": 0.01,
                "name": "bench"}
        r = fl.run_job(app, args, f"bench {machine} {label} {spp}", machine, "bench")
        first = first or r
        fs = [r["stats"]["frame_s"][str(f)] for f in FRAMES]
        rows.append({"res": label, "spp": spp, "first_s": fs[0], "steady_s": round(statistics.mean(fs[1:]), 2),
                     "frames_s": fs, "gpu": r["stats"]["gpu"], "device": r["stats"]["device"]})
        fl.log(f"[bench] {machine} {label} {spp} spp: first {fs[0]} s, steady {rows[-1]['steady_s']} s")
    results[machine] = {"rows": rows, "cold": cold_start(first), "rate": fl.RATES.get(machine)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--machines", default="GPU-L40,GPU-RTXPRO6000,GPU-H100")
    a = ap.parse_args()
    bundle = fl.pack(fl.HERE / "test" / "rftest.blend")
    results = {}
    th = [threading.Thread(target=bench, args=(m, bundle, results)) for m in a.machines.split(",")]
    for t in th:
        t.start()
    for t in th:
        t.join()
    fl.jsave(fl.HERE / "bench.json", results)
    print("| machine | GPU | res | spp | first frame s | steady s/frame | $/frame (list) |")
    print("|---|---|---|---|---|---|---|")
    for m, v in results.items():
        for r in v["rows"]:
            usd = f"{r['steady_s'] * v['rate'] / 3600:.4f}" if v["rate"] else "?"
            print(f"| {m} | {r['device']} | {r['res']} | {r['spp']} | {r['first_s']} | {r['steady_s']} | {usd} |")
    for m, v in results.items():
        print(m, "cold start", v["cold"])


if __name__ == "__main__":
    main()
