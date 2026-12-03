import sys; sys.path.insert(0, '.')
from compose import write
Q0, H0 = .0, 0.
def tremble(frames, amp, f0, f1, step=2):
    k = [[f0 - 1, 0]]
    s = 1
    for f in range(f0, f1 + 1, step):
        k.append([f, amp * s]); s = -s
    return k
def act(name, fr, segs, **kw):
    d = {"name": name, "frames": fr, "q": Q0, "h": H0, "twos": False, "turn": 0,
         "segments": [dict(clip=c, keys=k, **({"blend": b} if b else {})) for c, k, b in segs]}
    d.update(kw); return d
TS = 'mocap:100style/TogetherStep_FW'
def pair(r, l, fps=59.9988):
    return r / fps, l / fps
a_, b_ = pair(2639, 2666)
PORC = {"k": .6}
step = act('loop_step', [0, 11], [(TS, [[0, a_ - .15], [5, a_], [9, b_], [12, b_ + .06]], None)], loop=1, stiff=PORC,
           step_cycle={"travel": .836, "feet": {"R": [0, 5], "L": [5, 9]}},
           tweaks=[{"joints": {"Spine1": .5, "Spine2": .5}, "axis": [1, 0, 0], "deg": [[8, 0], [10, 2.5], [12, 0]]}],
           meta={"beats": {"beat (lift)": 0, "right foot down": 5, "left joins, settled": 9, "anticipation dip": "9-11"},
                 "use": "NLA strip per figure, repeat; travel per cycle in loop_travel_m"})
step_ip = dict(step, name='loop_step_inplace', inplace=True, step_cycle=None, loop=4)
look = act('look_up', [0, 23], [('o-idle-s6', [[0, 0.5], [23, 1.5]], None)],
           tweaks=[{"joints": {"Spine3": .15, "Neck": .4, "Head": .45}, "axis": [1, 0, 0], "deg": [[0, 0], [6, -28], [23, -28]]}],
           meta={"beats": {"head lifts to the lens": "0-6", "holds": "6-23"}, "use": "on the lens beats (108, 156), then back to loop_step"})
write('LOOPS_hall', [step, step_ip, look])
idle = act('ST_queue_idle', [0, 47], [('o-idle-s6', [[0, 0.3], [47, 2.3]], None)], loop=8, inplace=True,
           meta={"use": "48 f loop, offset per figure"})
lurch = act('ST_queue_lurch', [0, 23], [('o-idle-s6', [[0, 2.3], [23, 3.3]], None)], inplace=True,
            tweaks=[{"joints": {"Spine1": .35, "Spine2": .35, "Spine3": .3}, "axis": [1, 0, 0],
                     "deg": [[7, 0], [11, -4], [15, 1.2], [19, -.4], [23, 0]]}],
            meta={"beats": {"belt lurch": 8, "sways back": "8-11", "settles": "11-23"}})
def ritual(name, clip, keys, glance=True):
    tw = [{"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[11, 0], [16, -14], [19, -14], [22, 0]]}]
    return act(name, [0, 47], [(clip, keys, None)], tweaks=tw if glance else [],
               meta={"beats": {"glance up": "12-18", "crouch": "20-23", "reach into the shape": "24-33 (snap 33)", "hold": "33-38", "return": "38-45"}})
tree = ritual('ST_ritual_tree', 'o-tree-s6', [[0, 0.0], [12, 0.03], [20, 0.12], [23, 0.4], [33, 1.0], [38, 1.9], [45, 2.65], [47, 2.75]])
house = ritual('ST_ritual_house', 'o-house-s29', [[0, 0.0], [12, 0.03], [20, 0.2], [23, 0.6], [33, 1.2], [38, 2.0], [45, 2.65], [47, 2.75]])
bird = ritual('ST_ritual_bird_pass', 'o-bird-s29', [[0, 0.0], [12, 0.03], [20, 0.15], [23, 0.4], [33, 1.0], [38, 1.67], [45, 2.45], [47, 2.6]])
write('ST_queue_idle', [idle, lurch])
write('ST_ritual', [tree, house, bird])
write('R4', [act('R4', [336, 383], [('o-idle-s29', [[336, 0.0], [383, 1.95]], None)], inplace=True,
    tweaks=[{"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[346, 0], [352, -9], [372, -9], [380, 0]]}],
    meta={"beats": {"head tilts up to the lens": "346-352", "back": "372-380", "the figure ahead passes": 372}})])
a_, b_ = pair(1735, 1760)
write('M1', [act('M1', [384, 395], [(TS, [[384, a_ - .2], [387, a_], [393, b_], [395, b_ + .1]], None)], inplace=True,
    stiff=PORC,
    meta={"beats": {"steps under the lens": "384-391", "settles": "391-395"}})])
m2 = act('M2', [396, 455], [('o-idle-s6', [[396, 1.0], [410, 1.5]], None),
                            ('o-m2-s29', [[406, 0.25], [414, 0.6], [420, 1.0], [432, 1.6], [455, 1.66]], [406, 420])],
         tweaks=[{"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[396, 0], [404, -12], [408, -12], [416, 0]]},
                 {"joints": {"L_Shoulder": .5, "R_Shoulder": .5, "Spine3": .3}, "axis": [1, 0, 0], "deg": tremble(None, .8, 420, 455)}],
         meta={"beats": {"glance up": "396-408", "strains into the bird": "408-420", "trembles": "420-455", "frozen dead": "432-455 (tremble only)"}})
write('M2', [m2])
write('M3', [act('M3', [456, 479], [('o-m3-s6', [[456, 0.67], [466, 1.9], [472, 2.45], [479, 2.7]], None)], inplace=True,
    tweaks=[{"joints": {"L_Elbow": .5, "R_Elbow": .5}, "axis": [0, 1, 0], "deg": tremble(None, .6, 468, 479)}],
    meta={"beats": {"folds back to human": "456-466", "looks at its hands, palms up": "466-479"}})])
write('T1', [act('T1', [480, 490], [('o-t1-s29', [[480, 0.0], [490, 0.6]], None)], inplace=True,
    tweaks=[{"joints": {"L_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[480, 0], [483, -40], [490, -28]]},
            {"joints": {"R_Shoulder": 1.}, "axis": [0, 1, 0], "deg": [[480, 0], [483, 40], [490, 28]]},
            {"joints": {"Spine1": .5, "Spine2": .5}, "axis": [1, 0, 0], "deg": [[480, 0], [482, -6], [486, 2], [490, 0]]},
            {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[480, 0], [482, -10], [490, -4]]}],
    meta={"beats": {"jolt, arms fling up": "480-486"}})])
a_, b_ = pair(2332, 2358)
write('T1_next', [act('T1_next', [516, 527], [(TS, [[516, a_ - .35], [519, a_ - .2], [521, a_], [526, b_], [527, b_ + .04]], None)],
    inplace=True, stiff=PORC,
    tweaks=[{"joints": {"Spine1": .4, "Spine2": .4}, "axis": [1, 0, 0], "deg": [[515, 0], [517, -3], [520, 0]]}],
    meta={"beats": {"belt lurch": 516, "steps onto the spot": "519-524", "settles": "524-527"}})])
