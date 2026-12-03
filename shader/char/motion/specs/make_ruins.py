import sys, json, os; sys.path.insert(0, '.')
from compose import strikes, cycle_segments, loco, write
ST = '~/Movies/fal-studio/scene/noise/opening/blender/sets/ruins/staging.json'
WALK, STEADY = 'd1-walk-d-s8', (2.9, 6.5)
def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.), 1.); return t * t * (3 - 2 * t)
def alt(f0, n, first='R', step=12):
    return [(f0 + step * k, first if k % 2 == 0 else ('L' if first == 'R' else 'R')) for k in range(n)]
def seg(clip, keys, blend=None):
    d = {"clip": clip, "keys": keys}
    if blend: d["blend"] = blend
    return d
def shot(name, fr, segs, q, h, **kw):
    d = {"name": name, "frames": fr, "q": q, "h": h, "twos": False, "segments": segs,
         "staging": {"file": ST, "shot": name, "yaw": False}}
    d.update(kw); return d
ARMS_IN = lambda f0, f1: [{"joints": {"L_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[f0, 14], [f1, 14]]},
                          {"joints": {"R_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[f0, -14], [f1, -14]]}]
film = alt(1920, 9) + [(2040, 'L')]
B1_PATH = [[1920 + 12 * k, 0., -.55 * k] for k in range(8)] + [[2016, 0., -4.30], [2040, 0., -4.62], [2063, 0., -4.62]]
segs = [loco(film, [1920, 2063], stop=True, style='walk', h=.7)]
write('B1', [shot('B1', [1920, 2063], segs, .28, .0, twos=False, pin=True, path_xy=B1_PATH,
    staging={"file": ST, "shot": "B1", "path": False, "yaw": False},
    tweaks=ARMS_IN(1920, 2063) + [
            {"joints": {"Spine3": .2, "Neck": .4, "Head": .4}, "axis": [0, 0, 1], "deg": [[1994, 0], [2006, 28], [2012, 28], [2022, -24], [2030, -24], [2040, 0]]},
            {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[2032, 0], [2044, -24], [2063, -22]]}],
    meta={"beats": {"steps": "R 1920, then every 12 f to 2016; a last small step 2040, stands", "looks left": "1996-2012",
                    "looks right": "2016-2030", "looks up": "2036-2048, held"}, "reference": "B1-01, B1-02"})])
B2_LIP = [[0., 0.], [1.585, 0.], [1.60, .30], [1.93, .30], [1.94, -.10], [3.5, -.10]]
segs = [loco(alt(2064, 5), [2064, 2116], style='walk', h=.7,
             path_xy=[[2064, 0., -.10], [2076, 0., -.50], [2088, 0., -.84], [2100, 0., -.97], [2112, 0., -1.03]])]
segs.append(seg('mocap:cmu/23_03:m', [[2104, 0.05], [2112, 0.25], [2126, 2.0], [2140, 2.5], [2160, 3.1], [2180, 3.3]], [2106, 2114]))
segs.append(seg('mocap:cmu/111_06', [[2160, 8.2], [2184, 7.95], [2221, 7.85], [2255, 7.75]], [2162, 2184]))
L_, R_ = 'L_', 'R_'
tw = [
    {"joints": {L_ + "Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2064, 14], [2108, 14], [2118, 0]]},
    {"joints": {R_ + "Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2064, -16], [2112, -16], [2126, -6], [2160, -4], [2176, 0]]},
    {"joints": {"Spine1": .4, "Spine2": .3, "Spine3": .3}, "axis": [1, 0, 0], "deg": [[2108, 0], [2116, -22], [2126, -24], [2136, -20], [2160, -18], [2176, 0]]},
    {"joints": {L_ + "Shoulder": 1.}, "axis": [1, 0, 0], "pre": True, "deg": [[2122, 0], [2136, -22], [2160, -24], [2180, 0]]},
    {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[2126, 0], [2140, 22], [2160, 26], [2200, 30], [2221, 34], [2255, 34]]},
    {"joints": {"Spine1": .3, "Spine2": .35, "Spine3": .35}, "axis": [1, 0, 0], "deg": [[2166, 0], [2200, 36], [2221, 38], [2255, 38]]},
    {"joints": {L_ + "Shoulder": 1.}, "axis": [1, 0, 0], "pre": True, "deg": [[2168, 0], [2190, -95], [2255, -95]]},
    {"joints": {L_ + "Elbow": 1.}, "axis": [1, 0, 0], "pre": True, "deg": [[2168, 0], [2190, -55], [2255, -55]]},
    {"joints": {L_ + "Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2168, 0], [2186, 10], [2255, 10]]},
    {"joints": {R_ + "Shoulder": 1.}, "axis": [1, 0, 0], "pre": True, "deg": [[2170, 0], [2190, -92], [2204, -94], [2216, -100], [2221, -98], [2255, -98]]},
    {"joints": {R_ + "Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2176, 0], [2190, -12], [2204, -14], [2218, -30], [2255, -30]]}]
lay = [{"clip": "mocap:cmu/111_28", "keys": [[2064, 5.0], [2255, 13.0]], "ref": 5.0, "replace": True,
        "joints": [L_ + "Collar", L_ + "Shoulder", L_ + "Elbow", L_ + "Wrist"], "weight": [[2104, 0], [2116, 1], [2166, 1], [2180, 0]]}]
write('B2', [shot('B2', [2064, 2255], segs, .31, .05, ground=B2_LIP, turn=0, tweaks=tw, layers=lay,
    staging={"file": ST, "shot": "B2", "path": False, "yaw": False},
    knee_floor=[[2118, 2255, "L", .02], [2178, 2255, "R", .02]],
    plant=[[2130, 2166, "L"]],
    root_offset=[[2176, 0., 0., 0.], [2200, 0., -.26, .09], [2255, 0., -.26, .09]],
    foot_targets=[{"side": "L", "keys": [2160, 2166, 2255, 2256], "at": [.16, -.94, .18]},
                  {"side": "R", "keys": [2176, 2186, 2255, 2256], "at": [-.08, -1.12, .18]}],
    meta={"beats": {"steps": "R 2064 + 12 f, the right foot plants 2112", "left knee down (right foot planted, knee up, right hand on it)": 2126,
                    "kneels on the path before the parapet (top z .30), left palm on its top": 2136, "fairly upright, head bowed to his reflection, breathing": "2136-2160",
                    "B2-02: the right knee comes down, the chest down over the lip": "2162-2190", "left hand to the inner edge": "2170-2186",
                    "still": "2190-2204", "right hand reaches down past the lip": "2204-2221",
                    "index tip on the water (rings from 2222)": 2221, "still": "2221-2255"},
          "reference": "B2-01, B2-02",
          "contacts": [{"limb": "R_foot", "f0": 2112, "f1": 2255, "target": "lip/sand (planted, knee up)"}, {"limb": "L_knee", "f0": 2126, "f1": 2255, "target": "lip"},
                       {"limb": "R_hand", "f0": 2126, "f1": 2168, "target": "his right knee"},
                       {"limb": "L_hand", "f0": 2136, "f1": 2168, "target": "lip (palm, by the knee)"}, {"limb": "R_knee", "f0": 2184, "f1": 2255, "target": "lip"},
                       {"limb": "L_hand", "f0": 2184, "f1": 2255, "target": "lip inner edge (fingers curled over), world y -2.48"},
                       {"limb": "R_hand", "f0": 2186, "f1": 2202, "target": "lip (palm)"}, {"limb": "R_hand", "f0": 2221, "f1": 2255, "target": "water: index tip (.03, -2.39, -.10) world"}]})])
film = alt(2256, 7)
segs = [loco(film, [2256, 2344], stop=True, style='walk', h=.7)]
segs.append(seg('b3-bark-s29', [[2336, 2.2], [2350, 2.4], [2364, 2.9], [2418, 3.6], [2442, 4.3], [2447, 4.5]], [2334, 2348]))
write('B3', [shot('B3', [2256, 2447], segs, .36, .085, twos=False,
    yaw_add=[[2334, 0], [2368, 11]],
    tweaks=ARMS_IN(2256, 2336) + [{"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[2392, 0], [2396, -32], [2404, -36], [2420, -5], [2436, 18], [2447, 14]]}],
    meta={"beats": {"steps": "R 2256 + 12 f, last R 2328, stands", "turns to the tree": "2334-2368", "palm on the bark": "2364-2418",
                    "slides off": "2418-2442", "head snaps up to the leaf": "2394-2404", "follows it down": "2404-2436"},
          "reference": "B3-01",
          "contacts": "palm on the bark: staging contacts_measured.palm_on_bark_world (IK the hand to it)"})])
segs = [seg('b3-bark-s6', [[2448, 2.67], [2494, 4.6]]),
        seg('b3-bark-s29', [[2492, 6.05], [2506, 6.33], [2516, 7.37], [2530, 7.9]], [2490, 2500]),
        seg('b4-wings-s29', [[2526, 1.0], [2566, 2.0], [2580, 2.4], [2600, 3.33], [2608, 3.6]], [2524, 2540]),
        seg('b4-beat-s29', [[2604, 0.67], [2632, 2.0], [2640, 2.3], [2652, 3.9], [2687, 4.9]], [2602, 2614])]
write('B4', [shot('B4', [2448, 2687], segs, .42, .13, staging={"file": ST, "shot": "B4"},
    tweaks=[{"joints": {"Neck": .5, "Head": .5}, "axis": [0, 0, 1], "deg": [[2482, 0], [2492, -35], [2506, -15], [2516, 0], [2640, 0], [2660, -20], [2687, 22]]},
            {"joints": {"Spine1": .5, "Spine2": .5}, "axis": [1, 0, 0], "deg": [[2564, 0], [2574, 6], [2588, 0]]},
            {"joints": {"L_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2638, 0], [2644, -14], [2656, 0]]},
            {"joints": {"R_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[2638, 0], [2644, 14], [2656, 0]]},
            {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[2638, 0], [2648, -28], [2687, -22]]}],
    meta={"beats": {"bird lands, head turns to it (his right)": "2484-2494", "stepping turn": "R 2496-2506, L 2506-2516",
                    "arms open: dip": "2566-2580", "rise (elbows lead)": "2576-2600", "one slow beat": "2608-2632",
                    "take-off: startled, arms lift": "2640-2648", "arms lower slowly": "2652-2687", "head follows the bird": "2640-2687"}})])
film = alt(2688, 17)
segs = [loco(film, [2688, 2896], stop=True, h=.7, stride_weight=25.,
             clips={'cmu/74_14': 0., 'cmu/74_15': 0., 'cmu/74_16': 0., 'cmu/74_17': 0., 'cmu/74_18': .1, 'cmu/74_19': .1,
                    'cmu/36_05': .2, 'cmu/36_10': .2})]
b5path = [[2688, 0., -4.29], [2700, 0., -4.52], [2868, 0., -9.05], [2880, 0., -9.29], [2975, 0., -9.29]]
segs.append(seg('b5-top-s29', [[2884, 0.15], [2900, 0.63], [2930, 1.33], [2975, 3.3]], [2880, 2894]))
gx = [x * .5 for x in range(-6, 7)]
gy = [y * .25 for y in range(-48, 9)]
grid = {"x": gx, "y": gy, "z": [[2.8 * ss(-.5, 8., -1.29 - y) for x in gx] for y in gy]}
write('B5', [shot('B5', [2688, 2975], segs, .48, .19, ground={"grid": grid}, pin=True, v_off=.1, straighten=48, z_in=.035, z_off=.07, floor='trend',
    path_xy=b5path, staging={"file": ST, "shot": "B5", "yaw": False, "ground": False, "path": False},
    meta={"reference": "B5-01, B5-02", "beats": {"climbs (17 steps on the beat)": "R 2688 + 12 f .. L 2868, crest R 2880, world Y 3.0 -> 8.0", "crest": 2880,
                    "right foot closes": 2900, "head lifts to the valley, chest follows": "2884-2930", "breathes": "2900-2960"},
          "ground": "z = 2.8 * smoothstep(-.5, 8, world_y), CHAR_ROOT (0, -1.29) rot pi"})])
