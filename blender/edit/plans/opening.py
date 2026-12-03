from plans.kit import shot, cut, rig, foc, MAN_ANCHOR

NONE = None


def deep(d=12.0, fstop=8.0):
    return {"distance": d, "fstop": fstop}


HALL = {"VP": "an empty at the hall's white-hot vanishing point on the centre axis, at camera height, -Y facing back "
              "up the hall",
        "ROW": "the first figure of a belt queue near the camera, -Y = the way the queue faces",
        "CAM_V2": "your v2-port camera (L1 and H1's first cut keep its composition)"}

shot("L1", (0, 95), "hall", HALL, handheld=NONE, fstop=8.0, notes=(
    "Black; the hall's lines draw themselves to the vanishing point. One locked frame: H1's opening camera."), cuts=[
    cut(0, "THE LINES", "EWS", "centre axis, symmetrical", 24, (.5, .48), {"use": "CAM_V2"}, deep(20.0),
        "locked (H1's opening camera)", "the drawing of the hall on the beat flicks", "0, 12 flicks; 24-91 the lines",
        "the hall (lines)"),
])

shot("H1", (96, 191), "hall", HALL, handheld=NONE, fstop=8.0, notes=(
    "The hall, alive: two held bars. The v2 push-in (the lenses light 108, the stamps 132 inside it), then the queue "
    "in one-point perspective with a rail-straight dolly back one place on every beat with the queue's step."), cuts=[
    cut(96, "THE HALL", "EWS", "centre axis, 1.6 FH above the belt, symmetrical, tilted up 10 deg", 24, (.5, .48),
        {"use": "CAM_V2", "tilt": 10.0}, deep(20.0),
        "the v2 push-in (1.1 FH/s, eased in over a beat), tilted up so the frame's bottom cuts the lanes at head "
        "height: the queue reads only as rows of heads stepping on the beat under the machinery and the light",
        "hard cut to the hall wide: the mould in full", "96 the hall; 108 the lenses light; 132 the stamps",
        "the hall, rows of heads"),
    cut(144, "THE QUEUE", "MCU (tele)", "low, in front of the queue, one-point perspective: the faces stacked", 135,
        (.5, .42),
        rig("ROW:spine03", 0, 12, 4.5, aim={"ref": "ROW:spine03", "off": [0, 0, .45]}, yaw="object:ROW", ref=144,
            keys=[{"f": 153, "dist": 5.336, "ease": "sine"}, {"f": 156, "dist": 5.336},
                  {"f": 165, "dist": 6.172, "ease": "sine"}, {"f": 168, "dist": 6.172},
                  {"f": 177, "dist": 7.008, "ease": "sine"}, {"f": 180, "dist": 7.008},
                  {"f": 189, "dist": 7.844, "ease": "sine"}]), foc("ROW:spine03", 8.0),
        "rail-straight dolly back one place (0.836 m) on each beat with the queue's step: the rows stay locked, the "
        "hall slides", "identical figures in depth; the lenses light and every head lifts at once (156)",
        "156 the lenses; 180 the stamps", "crowd (faces)"),
])

STATION = {"STATION": "an empty at our station's spot (the figure's soles under the lens)",
           "MAN": MAN_ANCHOR + " (our figure, from R3)", "QFRONT": "the figure at the head of our queue (R3)",
           "TRAP": "the trapdoor's centre"}
SIDE = dict(pivot={"ref": "STATION", "off": [0, 0, 1.25]}, az=90, el=3, dist=5.5)

shot("R1", (192, 239), "station", STATION, handheld=NONE, fstop=8.0, notes=(
    "The ritual as one held side view across R1 and R2 (identical cameras: no cut at 240): the machine is the "
    "metronome (belt, lens, reshape, stamp on the beats), the camera holds."), cuts=[
    cut(192, "THE STATION", "WS", "side view from the walkway, chest height", 35, (.5, .5),
        rig(SIDE["pivot"], 90, 3, 5.5, yaw=0, ref=202), deep(5.5), "locked; continues through R2",
        "one ritual cycle a bar: the belt ticks, the lens shows the tree, the figure becomes it, the stamp (228)",
        "192 the mould's beat hits; 228 the first stamp", "full"),
])

shot("R2", (240, 287), "station", STATION, handheld=NONE, fstop=8.0, notes="R1's camera continues (no cut).",
     cuts=[
    cut(240, "THE STATION (cont.)", "WS", "side view from the walkway, chest height", 35, (.5, .5),
        rig(SIDE["pivot"], 90, 3, 5.5, yaw=0, ref=250), deep(5.5), "locked (R1's camera)",
        "the next figure: the house, the stamp (276): a pass", "276 the stamp", "full"),
])

shot("R3", (288, 335), "station", STATION, handheld=NONE, fstop=2.8, notes=(
    "The first shallow frame of the film: a telephoto down the queue, racking from its head to the one figure with "
    "the grey flicker."), cuts=[
    cut(288, "THE FLICKER", "MS (tele)", "down the queue from its head, off the line", 85, (.5, .45),
        rig("MAN:spine03", 20, 2, 9.0, yaw=0, ref=312), foc("QFRONT:spine03", 2.8, rack=[(304, "MAN:bead", 20)]),
        "locked; a slow rack from the head of the queue to our figure", "one figure in the queue has a grey "
        "flicker in its chest: isolated by focus", "288; 300 lens", "crowd, our figure (chest)"),
])

NEXT_IN_LINE = dict(pivot={"ref": "STATION", "off": [0, 0, 1.25]})
PUSH = [{"f": 336, "dist": 6.0}, {"f": 395, "dist": 3.6, "ease": "sine"}]
shot("R4", (336, 383), "station", STATION, handheld=NONE, fstop=2.8, notes=(
    "Our figure next in line, held through M1 (identical camera: no cut at 384): he moves up, tilts his head to the "
    "lens, the figure ahead passes, he steps under the lens."), cuts=[
    cut(336, "NEXT IN LINE", "WS (shallow)", "downstream, from the walkway side: the lit frosted panel behind him", 35, (.45, .4),
        rig(NEXT_IN_LINE["pivot"], 30, 5, 6.0, aim={"ref": "STATION", "off": [0, 0, 1.65]}, yaw=0, ref=346, keys=PUSH), foc("MAN:head@0.4", 2.8),
        "a slow push-in 6 -> 3.6 m through the head tilt, continuing through M1; focus follows his head", "he tilts his head up to the lens (346-352); the figure ahead passes "
        "(372)", "336; 372 the stamp", "full, face (egg)"),
])

shot("M1", (384, 395), "station", STATION, handheld=NONE, fstop=2.8, notes="R4's camera continues (no cut).",
     cuts=[
    cut(384, "UNDER THE LENS (cont.)", "WS (shallow)", "downstream, from the walkway side: the lit frosted panel behind him", 35, (.45, .4),
        rig(NEXT_IN_LINE["pivot"], 30, 5, 6.0, aim={"ref": "STATION", "off": [0, 0, 1.65]}, yaw=0, ref=346, keys=PUSH), foc("MAN:head@0.4", 2.8),
        "R4's push continues (the same keys)",
        "he steps under the lens (384)", "384 one porcelain step", "full"),
])

FREEZE = dict(az=120, el=15, dist=14.0)
shot("M2", (396, 455), "station", STATION, handheld=NONE, fstop=5.6, notes=(
    "The mistake held wide enough for the three wings to read; on 432 the cut to the frozen hall, held through M3 "
    "(the light goes out) and M4 (it looks at its hands): identical cameras, no cuts at 456/468."), cuts=[
    cut(396, "THREE WINGS", "WS (low)", "low front-left, looking up: the shape under the lit lens", 24, (.5, .45),
        rig("MAN:spine03", 30, -10, 5.5, aim={"ref": "MAN:head@0.4", "off": [0, 0, 1.0]}, yaw=0, ref=408), foc("MAN:spine03", 2.8),
        "locked, low; the machinery soft behind",
        "the lens shows a bird; he strains and becomes a bird with three wings (408-420); the third trembles",
        "396 click and whir; 408-432 the strain", "full (the bird)"),
    cut(432, "THE FREEZE", "EWS", "high, the stations in depth", 24, (.5, .5),
        rig("STATION", 120, 15, 14.0, yaw=0), deep(14.0), "locked; continues through M3 and M4",
        "the stamp stops short; everything stops dead; only the third wing trembles", "432 the freeze",
        "crowd, full"),
])

shot("M3", (456, 467), "station", STATION, handheld=NONE, fstop=8.0, notes="M2's freeze camera continues.", cuts=[
    cut(456, "THE DARK STATION (cont.)", "EWS", "high, the stations in depth", 24, (.5, .5),
        rig("STATION", 120, 15, 14.0, yaw=0), deep(14.0), "locked (M2's camera)",
        "our station's light goes out (456): the one dark station among the lit", "456 silence", "crowd"),
])

shot("M4", (468, 479), "station", STATION, handheld=NONE, fstop=8.0, notes="M2's freeze camera continues.", cuts=[
    cut(468, "HANDS (cont.)", "EWS", "high, the stations in depth", 24, (.5, .5),
        rig("STATION", 120, 15, 14.0, yaw=0), deep(14.0), "locked (M2's camera)",
        "in the dark station, it looks at its hands", "468 the dread rises", "crowd, full"),
])

shot("T1", (480, 527), "station", STATION, handheld=NONE, fstop=8.0, notes=(
    "The crush: one held high shot from the walkway: the leaves drop (480), slam (504); the line holds, the doors stay "
    "empty."),
     cuts=[
    cut(480, "THE TRAP", "WS (high)", "high, from the walkway", 24, (.5, .5),
        rig("TRAP", 90, 50, 5.0, yaw=0), deep(5.0), "locked",
        "the floor opens with a jolt (480), he is gone by 488; the leaves slam shut (504); the line holds",
        "480 the crush (the film's hardest cut)", "full, machine"),
])

PIT = {"MAN": MAN_ANCHOR, "LAND": "where he lands in the heap (600)",
       "PALM": "the six-fingered hand's palm (C1o)", "GRATE": "the grate's centre, -Y facing outside",
       "LINE": "the amber line on the horizon (O1)", "CAM_V2": "your v2-port camera (O1's first cut)"}

shot("F1", (528, 575), "pit", PIT, handheld=NONE, fstop=5.6, notes="The fall: straight up the shaft.", cuts=[
    cut(528, "UP THE SHAFT", "WS", "below him, straight up, falling with him", 24, (.5, .5),
        rig("MAN:spine03", 0, -89, 3.0, follow="xyz", yaw="object:MAN"), foc("MAN:spine03", 5.6),
        "falls with him (v2)", "the square of light shrinks; he tumbles between us and it, the flicker in his chest",
        "528 the fall", "full (silhouette)"),
])

shot("P1", (576, 767), "pit", PIT, handheld=NONE, fstop=4.0, notes=(
    "The pit in four: the drop and landing (1.5 bars, high), the sit-up as a silhouette (1 bar), the first colour "
    "(the one short shot: the speck lights, 1 s), the shapes leaning in (2 bars)."), cuts=[
    cut(576, "THE DROP", "WS (high)", "3 FH above, 30 deg down (v2)", 35, (.5, .58),
        rig("LAND", 0, 30, 5.4, yaw="object:MAN", ref=600, keys=[{"f": 647, "dist": 4.8, "ease": "sine"}]),
        foc("LAND", 5.6), "a slow push (2 % a bar)", "he drops in through the shaft's light, lands (600), lies still",
        "576 the pit; 600 the landing", "full"),
    cut(648, "HE SITS UP", "MS", "behind-above him, against the shaft's light", 50, (.5, .5),
        rig("MAN:spine03", -150, 20, 3.5, yaw="object:MAN", ref=672), foc("MAN:spine03", 4.0), "locked",
        "he sits up among the rejects", "648 grief", "full (back)"),
    cut(696, "THE FIRST COLOUR", "ECU", "3/4 above the chest", 100, (.5, .5),
        rig("MAN:bead", 35, 30, 1.3, yaw="subject", ref=696), foc("MAN:bead", 2.0), "locked",
        "the speck lights: amber, the film's first colour (696)", "696 wonder: the theme's first statement",
        "chest, speck", preview=700),
    cut(720, "THEY LEAN IN", "WS", "above front 3/4, the heap around him", 24, (.5, .55),
        rig("MAN:spine03", 30, 25, 3.5, yaw="subject", ref=744, keys=[{"f": 767, "dist": 3.0, "ease": "sine"}]),
        foc("MAN:spine03", 5.6), "a slow push", "his head bowed to the light; the failed shapes stir and lean in",
        "720-744 theme notes", "full, failed shapes"),
])

shot("C1o", (768, 959), "pit", PIT, handheld=NONE, fstop=4.0, notes=(
    "The climb in three: the hand rises (1 bar), the lift (1 bar), the climb up the bird-rungs to the grate (2 bars, "
    "from below, off the flue's axis: the hand contacts read as shape)."), cuts=[
    cut(768, "THE HAND RISES", "MS", "frontal, above", 65, (.6, .45),
        rig("MAN:spine03", 0, 20, 3.2, aim="MAN:head@0.4", aim_follow="xyz", smooth=6,
            yaw="subject", ref=768), foc("MAN:head@0.4", 4.0, rack=[(776, "PALM", 10)]),
        "locked; rack to the hand as his head turns to it", "a big six-fingered hand surfaces and opens; he stands "
        "and steps onto it", "768 the theme again", "full, the hand", preview=812),
    cut(816, "THE LIFT", "WS (low)", "front-left of him on the pit side, slightly below, rising with him", 24, (.5, .45),
        rig("MAN:spine03", 0, 10, 4.5, follow="xyz", smooth=6, yaw=-36, ref=816,
            keys=[{"f": 826, "el": 10}, {"f": 846, "el": -8, "ease": "sine"}]), foc("MAN:spine03", 5.6),
        "rises with him (v2), eased", "the hand lifts him up the wall; the speck draws its trail", "816",
        "full (silhouette)"),
    cut(864, "THE CLIMB", "MCU (tracking)", "behind him on the pit side, a little below his head: his back, head and "
        "hands on the rungs above", 35, (.6, .58),
        rig("MAN:head@0.4", 165, -15, 2.2, follow="xyz", smooth=6, yaw="subject", ref=876), foc("MAN:head@0.4", 4.0),
        "rises with him", "the three-winged birds brace as rungs (864), six reaches on the beat, the grip on the "
        "grate's bar (948), the head lifts to the grey light", "864 the theme; the taps", "full (silhouette)"),
])

shot("G1", (960, 1007), "pit", PIT, handheld=NONE, fstop=5.6, notes="The grate from outside, held.", cuts=[
    cut(960, "THE GRATE", "MS", "outside, low, looking up (v2)", 28, (.5, .45),
        rig("GRATE", 0, -25, 1.3, yaw="object:GRATE"), foc("GRATE", 5.6), "locked",
        "five fingers come through; push (972), push (984), the give (1004-1007)", "972, 984 the pushes",
        "hands, machine"),
])

shot("O1", (1008, 1151), "pit", PIT, handheld=NONE, fstop=5.6, notes=(
    "Outside: the widest shot (v2, 2 bars, the line appears inside it), then him from behind turning to it."), cuts=[
    cut(1008, "THE PLAIN", "EWS", "0.5 FH high, horizon at 70 % (v2)", 40, (.5, .7), {"use": "CAM_V2"}, deep(60.0),
        "the v2 drift", "the empty plain, the clouds, the machine's black mass; him tiny; the amber line (1056)",
        "1008 release; 1056 the line", "full (tiny)"),
    cut(1104, "HE TURNS TO IT", "MS (low)", "behind him, the line beyond", 50, (.55, .45),
        rig("MAN:head@0.4", 150, -5, 2.4, yaw="subject", ref=1104), foc("MAN:head@0.4", 4.0), "locked",
        "the head turns to the line and lifts (1104-1126); hold to the last frame", "1104 creak", "head, the line"),
])
