#!/usr/bin/env python3
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "v2_ruins.json")))
SHOTS = {"B1": (1920, 2063), "B2": (2064, 2255), "B3": (2256, 2447), "B4": (2448, 2687), "B5": (2688, 2975)}


def V(p):
    return [-p[0], p[2], p[1]]


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def local(root, yaw, w):
    dx, dy, dz = w[0] - root[0], w[1] - root[1], w[2] - root[2]
    c, s = math.cos(-yaw), math.sin(-yaw)
    return [round(c * dx - s * dy, 4), round(s * dx + c * dy, 4), round(dz, 4)]


def r4(v):
    return [round(x, 4) for x in v]


CONTACTS = {
    "B1": [],
    "B2": [
        {"frame": 2122, "what": "left foot steps up onto the basin's concrete lip (lip top z .06, ring r 2.45-2.85 about the "
                                "world origin)", "v2": [-0.085, 0.06, -2.62]},
        {"frame": 2132, "what": "right knee down on the lip (kneel), right foot behind on the sand", "v2": [0.09, 0.06, -2.62]},
        {"frame": 2138, "what": "left palm flat on the lip, ahead-left, takes the weight", "v2": [0.5, 0.07, -2.5]},
        {"frame": 2220, "what": "right index fingertip touches the still water (surface z -0.10); rings spread; 2236 lifts, "
                                "drips", "v2": [-0.03, -0.1, -2.39]},
    ],
    "B3": [
        {"frame": 2364, "what": "right palm laid flat on the bark (trunk surface; exact point re-measured on the tree "
                                "mesh in shot_B3.py: see 'contacts_measured'), pressed to 2418, slides off by 2442",
         "v2": [0.2, 1.32, -0.22]},
        {"frame": 2388, "what": "a leaf lets go of the canopy above (3.85 m) and falls past his face; the head snaps up to it "
                                "2394-2404 and follows it down; it lands on the sand 2436", "v2": [0.22, 3.85, -0.5]},
    ],
    "B4": [
        {"frame": 2484, "what": "the bird lands on the I-beam's torn top end beside him (perch)", "v2": [0.993, 1.372, 0.466]},
        {"frame": 2496, "what": "stepping turn towards the bird: right foot 2496-2506, left 2506-2516; facing from yaw "
                                "-0.31 to +0.785 (v2), i.e. Blender Z from +0.31 to -0.785", "v2": None},
        {"frame": 2576, "what": "arms open like wings: dip 2566-2580, elbows lead the rise 2576-2600 (arms ~80 deg out), one "
                                "slow beat 2608-2632 with the forearms trailing", "v2": None},
        {"frame": 2640, "what": "take-off: startled upward, arms lift in sympathy, then lower slowly (upper arms first) "
                                "2652-2687 while the head follows the bird circling overhead (centre v2 (.3, 2.45, 1.5), r 1.6)",
         "v2": None},
    ],
    "B5": [
        {"frame": 2688, "what": "climbs the rubble slope along the path (world X 0, +Y): ground z = 2.8 * smoothstep(-.5, 8, y) "
                                "with loose blocks either side; hands reach forward on the steep part (2720-2840)", "v2": None},
        {"frame": 2880, "what": "the crest: last step lands, weight sinks past it and recovers, arms hang; the head lifts to "
                                "the valley before the chest straightens; breathes hard then easier (to 2960)", "v2": None},
        {"frame": 2900, "what": "the right foot closes beside the left at the crest", "v2": None},
    ],
}


def main():
    out = {"note": 'Ruins staging for motion_build: per shot the CHAR_ROOT, the root path and facing, the ground and the contact targets (blender/sets/ruins/staging.json)'.strip(), "frame": "Blender act-B frame: X = -v2.x, Y = v2.z, Z = v2.y (metres, Z up)",
           "rig": "rest faces -Y; CHAR_ROOT carries world position + Z yaw; actions in CHAR_ROOT-local space with the "
                  "feet centred on (0,0,0) at the shot's first frame", "shots": {}}
    ev = D["events"]
    for shot, (f0, f1) in SHOTS.items():
        fr = D["shots"][shot]["perFrame"]
        a = fr[0]
        psi0 = a["rot"][1] + 0.5 * a["twist"]
        root = V(a["root"])
        yaw = -psi0
        path = []
        for x in fr[::4] + [fr[-1]]:
            w = V(x["root"])
            path.append({"f": x["f"], "pos": local(root, yaw, w),
                         "yaw": round(-(x["rot"][1] + 0.5 * x["twist"]) - yaw, 4),
                         "ankR": local(root, yaw, V(x["ankR"])) if x["ankR"] else None,
                         "ankL": local(root, yaw, V(x["ankL"])) if x["ankL"] else None})
        cs = []
        for c in CONTACTS[shot]:
            e = dict(c)
            if c["v2"]:
                w = V(c["v2"])
                e["world"] = r4(w)
                e["local"] = local(root, yaw, w)
            cs.append(e)
        ground = None
        if shot == "B5":
            ground = {"profile": "world z = 2.8 * smoothstep(-0.5, 8, world_y + 0) along X = 0 (v2 ruB5G with z = Y)",
                      "samples": [[round(y, 2), round(2.8 * ss(-0.5, 8, y), 4)] for y in [i * 0.25 - 1.5 for i in range(42)]]}
        out["shots"][shot] = {
            "frames": [f0, f1], "CHAR_ROOT": {"location": r4(root), "rot_z": round(yaw, 4)},
            "h": [a["h"], fr[-1]["h"]], "q": [a["q"], fr[-1]["q"]],
            "path_local": path, "contacts": cs, "ground": ground or "sand, nearly flat along the path (|dz| < 5 cm); "
            "fit to the shot's ground object 'ground' with motion_fit.fit_to_ground",
            "beats": [e for e in ev if f0 <= e["frame"] <= f1 and e["kind"] != "wing"],
            "camera": "v2 camera per frame in v2_ruins.json (cam, tgt, lens); shots/%s.blend CAM" % shot,
        }
    json.dump(out, open(os.path.join(HERE, "staging.json"), "w"), indent=1)
    print("staging.json", {s: len(v["path_local"]) for s, v in out["shots"].items()})


if __name__ == "__main__":
    main()
