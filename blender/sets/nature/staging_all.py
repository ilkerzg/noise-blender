import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa


def fr(a, b):
    return list(range(a, b + 1))


def c2_fig(f):
    x, z = pa.C1_SIT[0] + .25, pa.C1_SIT[1]
    return x, pa.mg(x, z, 1), z, pa.C2_YAW


def c2_cam(fc):
    ro, ta, K, _ = pa.c2_cam_rel(fc)
    return tuple(ro), tuple(ta), K


ms.staging("C1", pa.c1_fig, pa.c1_cam, fr(2976, 3167), notes={
    "action": "walk down the meadow slope (stride .62 m, a step every 12 frames: right foot plants 2976, 3000, ..; "
              "left 2988, 3012, ..) to 3108 (6.82 m), the last half step 3108-3122 (+.34 m, feet together); downhill",
    "beats": {"3006-3084": "right hand drifts out and down, palm down, fingers trailing through the seed heads (grass "
                           "tops ~.55-.75 m above the ground here)",
              "2990-3052": "head down, watching the grass",
              "3058-3112": "looks up into the light as it breaks (the sun is behind-left of him, low, ~14 deg)",
              "3122-3166": "looks down, bends the knees, leans over its feet, hands reach back into the grass (3150), "
                           "sits (3160): right leg out, left knee up (C2's start pose)"}})

ms.staging("C2", c2_fig, c2_cam, fr(3168, 3407), notes={
    "action": "seated in the grass where C1 left him (same spot), turned so the low sun is behind him; camera 85 mm "
              "close on chest and hands (camera entries here are RELATIVE to the bead, v2 figure frame)",
    "beats": {"3205-3218": "anticipation before the right hand rises", "3214-3250": "right hand from the thigh to the "
              "chest (elbow leads, an arc)", "3252": "fingertips touch the chest beside the bead (overshoot settle "
              "3244-3266)", "3292-3326": "hand comes away and turns palm up before the face; head follows it "
              "(3298-3330), fingers open/close slowly 3300-3340", "3344-3372": "hand lowers open onto the thigh; left "
              "hand opens on the knee 3350-3376", "3360-3407": "long breath out (3372), lifts the head to the light "
              "(3380-3406)"}})

ms.staging("C3", pa.c3_fig, pa.c3_cam, fr(3408, 3647), notes={
    "action": "the clearing: gets up from C2's seated pose and dances in place round the clearing's centre (short "
              "turf, level ground); facing rot_z below at the start; camera circles him at 3.5-3.9 m",
    "beats": {"3410-3420": "leans forward, hands to the ground", "3418-3430": "onto the right knee",
              "3428-3450": "up over the front foot, settle (3446-3458)", "3455-3476": "startle of wonder (the speck "
              "flare): chest lifts, head up, arms float", "3462-3490": "arms rise overhead like a tree, swaying on the "
              "beat (12 f)", "3490-3528": "arms out like wings, up on the toes 3506, leaning to fly, two slow beats",
              "3528-3550": "lets go: arms fall with overshoot, heels down, a bounce, small head shake",
              "3546-3594": "a free turn (one full turn, arms loose and out)", "3594-3640": "steps of its own: R out "
              "3594, L closes 3606, R forward on an arm sweep 3612, L across with a quarter turn 3620; ends open, "
              "head up (3628-3642)"}})

ms.staging("C4a", pa.c4a_fig, pa.c4a_cam, fr(3648, 3791), notes={
    "action": "run east (+X) in a straight line through tall grass (~.7 m), 4.2 m/s, footfalls every 6 frames from "
              "3648 (R), slight uphill/downhill per the root z",
    "beats": {"3702-3768": "head turns to his LEFT, where the bird flies alongside",
              "3738-3771": "left arm lifts out to the bird like a wing (hand riding the air, fingers spread)"},
    "bird": "BIRD_C4a: from behind/above 3690, alongside on his left at his depth, ~.7 m out and above his shoulder "
            "3720-3768, rises ahead 3768-3791",
    "slow": "C4a-01 plays story 3680-3696 at 1/3 over film 3648-3695 (the set's remap; the action is real time)"})

ms.staging("C4b", pa.c4b_fig, pa.c4b_cam, fr(3792, 3935), notes={
    "action": "crosses the river east (+X) leaping stone to stone, a leap every 12 frames (stride 1.3 m), landing "
              "loads the leg (sink ~7 cm) and pushes off, arms out for balance, eyes on the footing",
    "contacts": {"3804": "R on stone 1, top z .13", "3816": "L on stone 2, top z .10", "3828": "R on stone 3, top z .16",
                 "3840": "L on stone 4, top z .11", "3852": "R on stone 5, top z .14",
                 "3864": "L into the water (no stone): foot to the bed z -.18 (water surface z 0); lurch forward and "
                         "down, arms fly up (3861-3878)",
                 "3876": "R up on the east bank (z per root), then light steps every 12 f (L 3888, R 3900, ..) at "
                         "1.6 m/s"},
    "stones_x_world": nl.STONE_X, "stones_top_z": nl.STONE_Y})

ms.staging("C4c", pa.c4c_fig, pa.c4c_cam, fr(3936, 4007), notes={
    "action": "walks up the far bank to the crest: 1.45 m/s slowing to 1.15 (steps "
              "every ~12 f slowing to ~14 f), 3.9 m over the cut; uphill (see root z)",
    "bird": "circles over him (r 2.2 m, 2.6 m up)"})
print("staging written")
