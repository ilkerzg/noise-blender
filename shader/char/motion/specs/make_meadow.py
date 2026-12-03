import sys; sys.path.insert(0, '.')
from compose import loco, write

write('C2', [{"name": "C2", "frames": [3168, 3407], "q": 1., "h": .4, "turn": 0, "twos": False,
  "segments": [{"clip": "mocap:cmu/82_05", "keys": [[3168, 10.2], [3280, 12.7], [3292, 12.85], [3304, 12.7],
                                                     [3407, 10.9]]}],
  "ground": 0, "pin": True,
  "seat": {"w": [[3168, 1], [3407, 1]], "sink": .01},
  "tweaks": [{"joints": {"Neck": .45, "Head": .55}, "axis": [1, 0, 0],
              "deg": [[3168, 26], [3214, 28], [3240, 34], [3300, 34], [3352, 30], [3372, 28], [3404, -4],
                      [3407, -4]]},
             {"joints": {"Spine1": .3, "Spine2": .35, "Spine3": .35}, "axis": [1, 0, 0],
              "deg": [[3168, -19], [3240, -17], [3360, -17], [3372, -16], [3404, -27], [3407, -27]]}],
  "meta": {"beats": {"seated, knees up, looking at the speck": "3168-3221", "the arm lifts": 3222,
                     "the palm lands on the heart": 3237, "the first slow breath under the palm": "3264-3300",
                     "the eyes open": 3360, "the long breath out lifts the head": "3372-3404"},
           "sources": "CMU 82_05 (10.2-12.85 s, out and back)",
           "staging": "seated in place facing -Y (rig-local: feet centre at the origin at 3168); flat turf"}}])

ARMS = [s + j for s in ('L_', 'R_') for j in ('Collar', 'Shoulder', 'Elbow', 'Wrist', 'Index1', 'Middle1', 'Pinky1')]
TURN = {"cmu/69_15": 0., "cmu/69_10": 0., "cmu/69_12": 0., "cmu/69_13": 0., "cmu/69_14": 0., "cmu/91_22": .1,
        "cmu/104_22": .2}
C3_SHIFT = [0., 0.]
C3_YAW = 0.
sx, sy = C3_SHIFT
write('C3', [{"name": "C3", "frames": [3408, 3647], "q": 1., "h": .85, "twos": False,
  "segments": [{"clip": "mocap:cmu/111_06", "keys": [[3408, 7.05], [3426, 8.2]]},
               {"clip": "mocap:cmu/23_03", "keys": [[3417, 3.55], [3428, 4.02], [3444, 5.0], [3460, 5.35]],
                "blend": [3417, 3429]},
               {"clip": "mocap:cmu/113_23", "keys": [[3446, .1], [3457, .55], [3470, 1.6], [3480, 2.0], [3500, 3.3]],
                "blend": [3448, 3458]},
               {"clip": "mocap:cmu/113_23", "keys": [[3494, 4.25], [3520, 5.55], [3548, 5.95], [3566, 7.0]],
                "blend": [3494, 3504]},
               loco([(3564, 'L'), (3573, 'R'), (3582, 'L'), (3591, 'R'), (3600, 'L'), (3609, 'R'), (3620, 'L'),
                     (3631, 'R'), (3642, 'L')], [3556, 3647], blend=[3556, 3566], start=True, style='walk',
                    clips=TURN, h=.95,
                    heading=[[3556, C3_YAW], [3560, C3_YAW + 3], [3606, C3_YAW + 357], [3612, C3_YAW + 360],
                             [3647, C3_YAW + 360]])],
  "layers": [{"clip": "mocap:cmu/111_06", "keys": [[3417, 8.0], [3425, 8.2], [3435, 9.2], [3444, 9.95],
                                                   [3454, 10.45]],
              "weight": [[3417, 0], [3425, 1], [3444, 1], [3454, 0]], "joints": ARMS, "replace": True}],
  "path_xy": [[3408, sx, sy], [3604, sx, sy - .05], [3612, sx, sy - .25], [3647, sx, sy - 1.45]],
  "ground": 0, "pin": True,
  "meta": {"beats": {"kneeling, palms pressed into the soil": "3408-3426", "presses again": 3422,
                     "hands off the soil, onto the right knee": "3424-3430", "he rises": "3430-3444", "a foot plants": 3446,
                     "standing": 3450,
                     "the flare: the arms rise": "3457-3472", "the tree": "3472-3500",
                     "out like wings": "3504-3520", "the wings held": "3520-3548", "the arms fall": "3548-3566",
                     "one turn to his left": "3558-3608", "a few steps forward": "3609-3647"},
           "sources": "CMU 111_06, 23_03, 113_23, 69_10/12/13/14/15, 91_22",
           "staging": "rig-local: feet centre at the origin at 3408, facing -Y; in place until the turn, then ~1.4 m "
                      "along his 3408 front (-Y); flat turf"}}])
