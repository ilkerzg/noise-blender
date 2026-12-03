import sys, json, os; sys.path.insert(0, '.')
from compose import write
def act(name, fr, segs, q, **kw):
    d = {"name": name, "frames": fr, "q": q, "h": 0., "twos": False, "turn": 0,
         "segments": [dict(clip=c, keys=k, **({"blend": b} if b else {})) for c, k, b in segs]}
    d.update(kw); return d
write('F1', [act('F1', [528, 575], [('o-land-s6', [[528, 0.25], [575, 0.55]], None)], 0., airborne=True, inplace=True,
    tweaks=[{"joints": {"L_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[528, -10], [552, -25], [575, -15]]},
            {"joints": {"R_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[528, 12], [552, 22], [575, 14]]}],
    meta={"beats": {"slow mid-air tumble, limbs loose and trailing": "528-575"}, "use": "body only: the set keys the root's fall and rotation"})])
write('P1', [act('P1', [576, 767], [('o-land-s29', [[576, 0.25], [600, 0.62], [624, 1.3], [631, 1.6]], None),
                                    ('o-situp-s29', [[626, 0.2], [632, 0.67], [642, 1.1], [676, 2.45], [684, 2.75], [699, 3.3], [724, 4.4], [767, 7.9]], [626, 638])], .05, mirror=True,
    tweaks=[{"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[670, 0], [684, -40], [699, -40], [716, 0]]}],
    meta={"beats": {"falling back first": "576-599", "lands on its back (soft), limbs settle": "600-623", "lies": "600-631",
                    "sit-up: head first 632-642, torso 640-676 (left arm pushes), knees up, settle": "632-684",
                    "head bows to the chest": "699-724", "seated, breathing": "724-767"}})])
ST_PIT = '~/Movies/fal-studio/blender/sets/pit/staging.json'.replace('fal-studio/blender', 'fal-studio/scene/noise/opening/blender')
c1o = [('mocap:cmu/69_75:m', [[768, 2.98], [776, 3.15], [790, 3.85], [796, 4.3], [800, 5.0], [806, 5.98], [812, 6.42], [818, 6.75], [826, 7.08]], None),
       ('mocap:cmu/69_70', [[820, 6.95], [832, 7.25], [848, 8.12], [854, 8.35]], [820, 830]),
       ('mocap:cmu/14_33', [[850, 0.75], [856, 0.95], [864, 1.62], [876, 2.3], [888, 2.95], [900, 3.6], [912, 4.25], [924, 4.9], [936, 5.55], [948, 6.2], [959, 6.5]], [848, 858])]
RG = json.load(open(os.path.expanduser(ST_PIT)))['shots']['C1o']['contacts']['rungs']
ANK = .07
def wing(j, sd):
    g = RG[j]['grip_left' if sd == 'L' else 'grip_right']
    return [round(g[0], 3), round(g[1], 3), round(g[2] + ANK, 3)]
feet = [('R', [872, 876, 892, 896], wing(1, 'R')), ('L', [884, 888, 904, 908], wing(2, 'L')),
        ('R', [896, 900, 916, 920], wing(3, 'R')), ('L', [908, 912, 928, 932], wing(4, 'L')),
        ('R', [920, 924, 959, 960], wing(5, 'R')), ('L', [932, 936, 959, 960], wing(6, 'L'))]
PALM = json.load(open(os.path.expanduser(ST_PIT)))['shots']['C1o']['contacts']['palm']
def on_palm(along, across, z=.13):
    w, ax, sx = PALM['wrist'], PALM['finger_axis'], PALM['side_axis']
    return [round(w[0] + along * ax[0] + across * sx[0], 3), round(w[1] + along * ax[1] + across * sx[1], 3), round(z + .073, 3)]
c1o_feet = [{"side": "R", "keys": [802, 806, 870, 874], "at": on_palm(1.04, .06)},
            {"side": "L", "keys": [808, 812, 882, 886], "at": on_palm(1.16, .29)}]
c1o_feet += [{"side": sd, "keys": k, "at": at} for sd, k, at in feet]
c1o_rise = [[862, 0.], [868, .06], [880, .23], [892, .49], [904, .71], [916, 1.02], [928, 1.25], [940, 1.55], [948, 1.6], [959, 1.52]]
hands = [{"limb": "L_hand", "f0": 868, "f1": 878, "target": "rung 4 grip_left"}, {"limb": "R_hand", "f0": 868, "f1": 886, "target": "rung 5 grip_right"},
         {"limb": "L_hand", "f0": 886, "f1": 908, "target": "rung 6 grip_left"}, {"limb": "R_hand", "f0": 894, "f1": 918, "target": "rung 7 grip_right"},
         {"limb": "L_hand", "f0": 916, "f1": 959, "target": "rung 8 grip_left"}, {"limb": "R_hand", "f0": 926, "f1": 938, "target": "rung 8 grip_right"},
         {"limb": "R_hand", "f0": 948, "f1": 959, "target": "grate bar k -1, near its centre (he leans into the flue 936-948)"}]
feet_c = [{"limb": sd + "_foot", "f0": k[1], "f1": k[2], "target": "rung %d grip_%s" % (j, 'left' if sd == 'L' else 'right')}
          for (sd, k, at), j in zip(feet, (1, 2, 3, 4, 5, 6))]
write('C1o', [act('C1o', [768, 959], c1o, .1, twos=False, turn=None, off_ground=[[866, 959]],
    staging={"file": ST_PIT, "shot": "C1o", "path": False, "yaw": False}, root_z=c1o_rise, foot_targets=c1o_feet, plant=[[806, 870, 'R'], [812, 882, 'L']],
    path_xy=[[768, 0., 0.], [784, 0., 0.], [800, -.45, .30], [806, -.76, .48], [812, -1.06, .56], [818, -1.16, .56], [836, -1.16, .56],
             [852, -1.05, .66], [864, -1.22, .78], [876, -1.30, .78], [928, -1.31, .79], [944, -1.42, .92], [959, -1.46, .97]],
    tweaks=[{"joints": {"Spine1": .3, "Spine2": .35, "Spine3": .35}, "axis": [1, 0, 0], "deg": [[930, 0], [946, 34], [959, 38]]},
            {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[940, 0], [948, -10], [954, -26], [959, -26]]}],
    meta={"beats": {"crouched": 768, "head turns to the hand": "772-782", "stands, turning to it": "778-800",
                    "right foot onto the palm": 806, "left foot": 812, "crouched, a hand on the fingers": "812-832",
                    "lift": 816, "stands up on the rising palm": "832-848", "turns to the wall, reaches up": "852-864",
                    "grip": 872, "pulls (a foot up two rungs, the opposite hand up)": "876, 888, 900, 912, 924, 936",
                    "grips the grate bar": 948, "hold": "948-959"},
          "contacts": [{"limb": "R_foot", "f0": 806, "f1": 870, "target": "palm"}, {"limb": "L_foot", "f0": 812, "f1": 882, "target": "palm"}] + feet_c + hands,
          "reference": "C1o-01, C1o-02, C1o-03"})])
write('O1', [act('O1', [1008, 1151], [('o-o1-s6', [[1008, 0.0], [1151, 5.95]], None)], .28, mirror=True,
    tweaks=[{"joints": {"Neck": .4, "Head": .6}, "axis": [0, 0, 1], "deg": [[1100, 0], [1103, -3], [1112, 42], [1120, 39], [1126, 38]]},
            {"joints": {"Spine3": .6, "Spine2": .4}, "axis": [0, 0, 1], "deg": [[1102, 0], [1114, 10], [1124, 9], [1128, 9]]},
            {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[1100, 0], [1103, 2], [1112, -10], [1126, -8]]}],
    meta={"beats": {"stands in the wind, breathing": "1008-1100", "anticipation": "1100-1103", "head turns to his right (to the line, screen left) and lifts": "1104-1112, chest 2 f late, settles 1126"}})])
