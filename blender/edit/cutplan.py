import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE))
import noise_cam as ncam

from plans.kit import SHOTS
import importlib
for _m in ("opening", "act_a", "act_b", "act_c", "act_d"):
    if (HERE / "plans" / f"{_m}.py").exists():
        importlib.import_module("plans." + _m)

ORDER = ["L1", "H1", "R1", "R2", "R3", "R4", "M1", "M2", "M3", "M4", "T1", "F1", "P1", "C1o", "G1", "O1",
         "A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4", "B5", "C1", "C2", "C3", "C4a", "C4b", "C4c",
         "C5a", "C5b", "C5c", "C5e", "C5d", "D1", "D2", "D3"]
ACTS = [("Opening · the factory, the pit, outside (0-1151)", ORDER[:16]), ("Act A · the plain (1152-1919)", ORDER[16:20]),
        ("Act B · the ruins (1920-2975)", ORDER[20:25]), ("Act C · nature and night (2976-4607)", ORDER[25:36]),
        ("Act D · the sea at dawn (4608-5471)", ORDER[36:])]


def md_shot(d):
    a, b = d["frames"]
    L = [f"### {d['shot']} · {a}-{b} ({b - a + 1} f, {(b - a + 1) / 24:.1f} s) · {d['set']} · {len(d['cuts'])} cuts", ""]
    if d.get("notes"):
        L += [d["notes"], ""]
    L += ["Anchors: " + "; ".join(f"`{k}` {v}" for k, v in d["anchors"].items()), ""]
    L += ["| cut | frames | setup · size · angle | lens · f/ | move | focus | subject on screen | for | cue |",
          "|---|---|---|---|---|---|---|---|---|"]
    for c in d["cuts"]:
        f0, f1 = c["frames"]
        n = f1 - f0 + 1
        fo = c["focus"]
        ft = fo.get("target", c["rig"].get("aim", c["rig"].get("pivot", c["rig"].get("use"))))
        fs = (f"`{ft}`" if ft else f"{fo.get('distance', 'set')} m") + "".join(f" → `{r['to']}` @{r['f']}" for r in fo.get("rack", []))
        ob = f" (off-beat: {c['offbeat']})" if c.get("offbeat") else ""
        hh = c.get("handheld", d["defaults"].get("handheld"))
        mv = c["move"] + ("" if hh else "; locked-off, no shake") if not hh else c["move"] + f"; handheld {hh['amp']}°"
        L.append(f"| {c['id']} | {f0}-{f1} ({n}){ob} | **{c['setup']}** · {c['size']} · {c['angle']} | "
                 f"{c['lens']} mm · f/{fo.get('fstop', d['defaults']['focus']['fstop'])} | {mv} | {fs} | "
                 f"{c['screen'][0]:.2f}, {c['screen'][1]:.2f} | {c['why']} | {c['cue']} |")
    return "\n".join(L) + "\n"


CLOSE = ("face", "hands", "feet", "hand", "foot", "eyes", "chest")


def md_closeups():
    L = ["| shot | cut | frames | camera | shows |", "|---|---|---|---|---|"]
    for s in ORDER:
        d = SHOTS.get(s)
        if not d:
            continue
        for c in d["cuts"]:
            if any(k in c["shows"] for k in CLOSE):
                L.append(f"| {s} | {c['id']} | {c['frames'][0]}-{c['frames'][1]} | CAM_{c['id']} {c['size']} "
                         f"{c['lens']} mm | {c['shows']} |")
    return "\n".join(L) + "\n"


def write_all(only):
    for s, d in SHOTS.items():
        if only and s not in only:
            continue
        errs = ncam.check(d)
        if errs:
            print(s, errs)
        (HERE / f"{s}.json").write_text(json.dumps(d, indent=1) + "\n")
    head = (HERE / "EDIT_head.md").read_text()
    n = sum(len(d["cuts"]) for d in SHOTS.values())
    out = [head.replace("{NCUTS}", str(n)).replace("{NSHOTS}", str(len(SHOTS)))]
    for title, shots in ACTS:
        have = [s for s in shots if s in SHOTS]
        if not have:
            continue
        a = SHOTS[have[0]]["frames"][0]
        k = sum(len(SHOTS[s]["cuts"]) for s in have)
        out.append(f"## {title} · {k} cuts\n")
        for s in have:
            out.append(md_shot(SHOTS[s]))
        _ = a
    out.append("## Close views for the animation (face, hands, feet)\n\nThe man is seen close only here: polish "
               "expressions, eye lines and finger/foot contacts in these ranges first.\n")
    out.append(md_closeups())
    (HERE.parent / "EDIT.md").write_text("\n".join(out))
    print(f"{len(SHOTS)} shots, {n} cuts")


if __name__ == "__main__":
    write_all(set(sys.argv[1:]))
