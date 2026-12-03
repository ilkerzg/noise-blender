from plans.kit import shot, cut, rig, foc, HH_C, HH_RUN, HH_INSERT, MAN_ANCHOR

NAT = {"MAN": MAN_ANCHOR}
O, S = "object", "subject"

shot("C1", (2976, 3167), "nature", NAT, handheld=HH_C, fstop=2.8, notes=(
    "Into the meadow (2 bars, a close front 3/4 tracking shot over the seed heads), then his face up into the light "
    "shafts, sinking out of frame as he sits down into the grass (2 bars)."),
     cuts=[
    cut(2976, "INTO THE MEADOW", "MCU (tracking)", "front-left 3/4, low in the grass, seed heads in the foreground", 85,
        (.6, .35),
        rig("MAN:head@0.4", 60, -2, 3.4, follow="xyz", smooth=6, smooth_z=2, follow_z=.5, yaw=O), foc("MAN:head@0.4", 2.0),
        "tracking with him, riding his height; head and shoulders over the seed heads at f/2, the grass sliding soft "
        "through the lower frame",
        "down into the meadow, the light on his face", "2976 warm joy: piano triplets", "head, shoulders, grass"),
    cut(3072, "SHAFTS ON THE MEADOW", "CU", "front, a little left, low: his face up into the light shafts", 85,
        (.45, .4),
        rig("MAN:head@0.4", 20, -4, 2.6, yaw=S, ref=3108), foc("MAN:head@0.4", 2.8),
        "locked on his head's place at 3108: he looks up into the shafts, then sinks out of the bottom of frame as he "
        "sits (3160), leaving the light over the meadow", "the shafts move over the grass; he looks up, sits down "
        "(3160)", "3072", "face, the light"),
])

shot("C2", (3168, 3407), "nature", NAT, handheld=HH_C, fstop=2.0, notes=(
    "The kintsugi in three: seated in the grass with a slow push to the chest as the first seams fill and the hand "
    "comes to the chest (2 bars), the seams ECU (1 bar), his face as he heals and breathes out (2 bars)."), cuts=[
    cut(3168, "SEATED IN THE GRASS", "MS -> CU", "front 3/4, grass soft in the foreground", 50, (.42, .45),
        rig("MAN:head@0.4", 30, -4, 2.2, yaw=S, ref=3168, keys=[{"f": 3263, "dist": 1.5, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.8, rack=[(3236, "MAN:bead", 16)]), "a slow push in; rack from his face to the speck",
        "seated, looking at his chest; the first seam (3204); his hand comes to the chest (3240-3256)",
        "3168 the kintsugi: deep drama", "face, chest, hand"),
    cut(3264, "THE SEAMS", "ECU", "chest, frontal", 100, (.5, .5),
        rig("MAN:bead", 5, 0, .8, yaw=S, ref=3264, keys=[{"f": 3311, "dist": .7, "ease": "sine"}]),
        foc("MAN:bead", 2.0), "a slow push", "the cracks fill with gold from the speck outward", "3264-3300 seams",
        "chest"),
    cut(3312, "HEALED", "CU", "low frontal 3/4", 85, (.55, .42),
        rig("MAN:head@0.4", 20, -8, 1.5, yaw=S, ref=3312), foc("MAN:head@0.4", 1.8),
        "locked, floating", "his face as the seams spread; the long breath out, the head lifts (3372-3400)",
        "3372 breath; 3384 the last seam", "face"),
])

shot("C3", (3408, 3647), "nature", NAT, handheld=HH_C, fstop=2.8, notes=(
    "He chooses his own shape: he rises (1 bar), the flare on the tutti and his tries at the tree and the wings, one "
    "low frontal orbiting shot (2 bars: the theme's notes ride in the action), then his own shape: the arms fall, one "
    "turn, a few relaxed steps towards us (2 bars, low frontal, a slow push)."), cuts=[
    cut(3408, "HE RISES", "MCU", "frontal, above", 85, (.5, .4),
        rig("MAN:head@0.4", 60, 12, 3.2, aim_follow="xyz", smooth=6, yaw=S, ref=3408), foc("MAN:head@0.4", 2.8),
        "held, the tilt follows him up", "hands to the ground, he pushes up (3420), stands (3450)", "3408",
        "full"),
    cut(3456, "THE FLARE, THE TREE, THE WINGS", "WS", "low frontal, a slow orbit", 24, (.5, .38),
        rig("MAN:head@0.4", 0, -6, 4.5, aim_follow="xyz", smooth=6, yaw=S, ref=3456,
            keys=[{"f": 3551, "az": 60, "ease": "sine"}]),
        foc("MAN:head@0.4", 4.0), "a slow orbit 0 -> 60 deg, low against the sky",
        "the speck flares on the tutti (3456); arms up like a tree (3466), out like wings (3494): he tries the "
        "shapes and lets them go", "3456 the theme's full statement (the cut lands on it); 3480, 3492, 3504 notes",
        "full (silhouette)"),
    cut(3552, "HIS OWN SHAPE", "MS -> MCU", "low frontal on his walk line (his heading after the turn)", 85, (.5, .3),
        rig("MAN:spine03", 0, -4, 5.8, aim="MAN:head@0.4", aim_follow="xyz", smooth=8, yaw=S, ref=3606,
            keys=[{"f": 3647, "dist": 4.4, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.8),
        "low, a slow push in (5.8 -> 4.4 m) while he walks into it (him ~3.1 m away at the end)",
        "the arms fall (3546-3564), one full turn to his left (3558-3606), then four relaxed steps towards the lens "
        "(3609-3647): waist-up -> chest-up", "3552 the answer phrase", "waist -> chest"),
])

shot("C4a", (3648, 3791), "nature", {**NAT, "BIRD": "the bird (from 3696)"}, handheld=HH_RUN, fstop=2.8, notes=(
    "The run: side-on (1 bar), then the bird alongside from behind-left (2 bars). Never straight-on."), cuts=[
    cut(3648, "THE RUN", "MCU (tracking)", "side-on, his right, grass whipping through the foreground", 85, (.42, .4),
        rig("MAN:head@0.4", -90, 0, 3.5, follow="xy", smooth=6, yaw=O), foc("MAN:head@0.4", 2.8),
        "tracking at his pace; head to waist, the arms' swing cropped and soft", "he runs through the grass (slowed)",
        "3648 the run: adventure", "head, chest (profile)"),
    cut(3696, "THE BIRD ALONGSIDE", "OTS two-shot (tracking)", "close behind his left shoulder", 50, (.6, .45),
        rig("MAN:head@0.4", 150, 4, 2.2, follow="xy", smooth=6, yaw=O), foc("MAN:head@0.4", 2.8),
        "tracking; his head and shoulder screen-right, the bird alongside off his left shoulder (screen-left)",
        "the bird returns and flies alongside; he lifts an arm out to it like a wing", "3696 the flute; 3728 the arm",
        "head, shoulder, arm, bird"),
])

shot("C4b", (3792, 3935), "nature", {**NAT, "BIRD": "the bird"}, handheld=HH_RUN, fstop=2.8, notes=(
    "The river: at water level tracking his leaps (2 bars; the splash 3864 inside; no stone contact framed), then the "
    "far bank (1 bar)."), cuts=[
    cut(3792, "AT WATER LEVEL", "MCU (tele, tracking)", "side-on, the lens low over the water", 85, (.5, .4),
        rig("MAN:head@0.4", -90, -2, 3.6, follow="xy", aim_follow="xyz", smooth=6, yaw=O,
            keys=[{"f": 3852, "tilt": 0}, {"f": 3862, "tilt": -22, "ease": "sine"}, {"f": 3874, "tilt": -22},
                  {"f": 3887, "tilt": -8, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.8),
        "tracking; head to waist, then the operator tilts down to the water for the splash (3852-3862): his foot "
        "landing and the spray rising (a close insert), and eases back up towards him",
        "stone to stone, arms out; the splash (3864); the bird skims the water", "3864 the splash", "head, chest"),
    cut(3888, "THE FAR BANK", "MCU (tracking)", "front-left 3/4, from the far bank", 85, (.5, .45),
        rig("MAN:head@0.4", 25, -2, 3.0, follow="xyz", smooth=8, yaw=O), foc("MAN:head@0.4", 2.8),
        "tracking backwards in front of him", "he comes across, breathing; the bird above", "3888", "head, chest"),
])

shot("C4c", (3936, 4007), "nature", NAT, handheld=HH_C, fstop=2.8, notes="One shot from behind into the gold.",
     cuts=[
    cut(3936, "INTO THE GOLD", "OTS (tracking)", "close behind his right shoulder, the gold ahead", 50, (.3, .55),
        rig("MAN:head@0.4", -170, 4, 1.7, follow="xyz", smooth=6, smooth_z=2, follow_z=.5, yaw=O), foc("MAN:head@0.4", 2.8),
        "following, his head a dark edge screen-left against the low gold light", "he slows to a walk into the late "
        "gold light", "3936", "head, shoulder, the gold"),
])

NIGHT = {"MAN": MAN_ANCHOR}

shot("C5a", (4008, 4223), "night", {**NIGHT, "STAR": "the evening star"}, handheld=HH_C, fstop=2.8, notes=(
    "Dusk on the ridge: his lit profile tracking against the dusk (1.5 bars), the walk close as he looks up to the "
    "first star (2 bars), over his shoulder under the darkening sky (1 bar)."), cuts=[
    cut(4008, "THE RIDGE", "MCU (tele, tracking)", "profile, below the ridge line, against the dusk", 135, (.4, .55),
        rig("MAN:head@0.4", 90, -3, 5.5, follow="xyz", smooth=6, smooth_z=2, follow_z=.6, yaw=O), foc("MAN:head@0.4", 2.8),
        "tracking, riding his height: head and shoulders in lit profile against the dusk sky, the arm swing below the "
        "frame, the ridge grass soft across the lower edge",
        "him on the ridge against the dusk",
        "4008 dusk", "head, shoulders (silhouette)"),
    cut(4080, "THE FIRST STAR", "MCU (tracking)", "his front-left 3/4, low", 85, (.62, .38),
        rig("MAN:head@0.4", 40, -8, 3.0, follow="xyz", smooth=6, smooth_z=2, follow_z=.6, yaw=O),
        foc("MAN:head@0.4", 2.0),
        "tracking; focus held on him (the star stays in his eyeline, off frame)", "he looks up to the evening star (4070-4130); the speck "
        "under the linen", "4080 the first star", "face, sky", preview=4168),
    cut(4176, "SMALL UNDER THE SKY", "OTS (high, tracking)", "close behind and above him, the sky ahead", 50, (.45, .72),
        rig("MAN:head@0.4", 165, 12, 1.8, follow="xyz", smooth=6, smooth_z=2, follow_z=.75, yaw=O), foc("MAN:head@0.4", 2.8),
        "following; his head low in frame, the darkening sky and the first stars above", "him under the first stars",
        "4176", "head, shoulders, sky"),
])

shot("C5b", (4224, 4319), "night", NIGHT, handheld=HH_C, fstop=2.8, notes=(
    "He lies down, seen from a high wide that cranes up to the overhead (2 bars): the sit and the lie read as shape."),
     cuts=[
    cut(4224, "HE LIES DOWN", "WS -> high", "high front 3/4, craning up to 70 deg above him", 35, (.5, .5),
        rig("MAN:head@0.4", 30, 35, 5.0, yaw=S, ref=4290, keys=[{"f": 4319, "el": 70, "dist": 2.6, "ease": "sine"}]),
        foc("MAN:spine03", 2.8), "crane up and over to the overhead", "he sits (4256), leans back (4276), lies back "
        "(4290); him lying in the grass looking up, the speck glowing", "4224", "full, face", preview=4312),
])

shot("C5c", (4320, 4415), "night", {**NIGHT, "ZENITH": "a point high in the sky above him"}, handheld=None,
     fstop=4.0, notes="The night passes: the star wheel over him, his hand rising into it.", cuts=[
    cut(4320, "THE STAR WHEEL", "MS (up)", "low beside him, looking up past his hand", 24, (.5, .8),
        rig("MAN:wrist.R", 150, -15, 1.6, yaw=S, ref=4392), foc("MAN:wrist.R", 4.0),
        "locked (a time-lapse)", "night passes, the stars wheel; he lifts a hand to them (4380)",
        "4320 cosmic wonder", "sky, hand"),
])

DAWN_RISE = [{"f": 4416, "az": 150, "el": 40, "dist": 1.0, "sy": .45},
             {"f": 4600, "az": 0, "el": 12, "dist": 18.0, "sy": .78, "ease": "sine"}]

shot("C5e", (4416, 4463), "night", NIGHT, handheld=None, fstop=2.0, notes=(
    "The end of the night is one slow shot across C5e and C5d (identical rigs, the same keys: no cut at 4464): close "
    "on his face as the first light comes, then a slow crane up and back until he lies small in the grass on the "
    "ridge under the paling sky, the sea far off. He does not get up. Fade out over the last bar (4560-4607)."),
     cuts=[
    cut(4416, "DAWN ON HIS FACE", "CU -> EWS", "above-side, lying; craning up and back", 35, (.55, .45),
        rig("MAN:head@0.4", 150, 40, 1.0, yaw=-90, ref=4416, keys=DAWN_RISE),
        foc("MAN:head@0.4", 2.0, fstop_keys=[{"f": 4416, "fstop": 2.0}, {"f": 4560, "fstop": 8.0}]),
        "locked on his face, then the crane begins (eased, quint): continues through C5d",
        "the arm comes to rest; he blinks (4426); his eyes open to the first light (4436-4452), a slow small smile",
        "4430 the high strings swell", "face"),
])

shot("C5d", (4464, 4607), "night", NIGHT, handheld=None, fstop=2.0, notes="C5e's crane continues (no cut).",
     cuts=[
    cut(4464, "THE RIDGE AT DAWN (cont.)", "CU -> EWS", "craning up and back from his face", 35, (.55, .45),
        rig("MAN:head@0.4", 150, 40, 1.0, yaw=-90, ref=4416, keys=DAWN_RISE),
        foc("MAN:head@0.4", 2.0, fstop_keys=[{"f": 4416, "fstop": 2.0}, {"f": 4560, "fstop": 8.0}]),
        "C5e's crane continues up and back to 18 m, then holds; the finish fades it out over 4560-4607",
        "he lies breathing in the grass on the ridge, small, the sky paling, the sea far off; he stays",
        "4608 the sea cue begins on black (the 192 s join)", "full (small)", preview=4590),
])
