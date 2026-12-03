from plans.kit import shot, cut, rig, foc, HH_B, HH_INSERT, MAN_ANCHOR

RUINS = {"MAN": MAN_ANCHOR}
O, OM = "object", "object:MAN"

shot("B1", (1920, 2063), "ruins", {**RUINS, "LENS": "the half-buried machine lens at his left, glass up"},
     handheld=HH_B, fstop=2.8, notes="Into the ruins through the arch (1 bar); the broken lens racking to him (2 bars).",
     cuts=[
    cut(1920, "THROUGH THE ARCH", "OTS (tracking)", "close behind his right shoulder, the broken arch ahead", 50, (.3, .5),
        rig("MAN:head@0.4", -165, 3, 1.7, follow="xyz", smooth=6, smooth_z=2, yaw=O), foc("MAN:head@0.4", 2.0),
        "following at his pace, riding his height; his head and shoulder screen-left, the arch soft ahead",
        "into the ruins: girders, sand drifts, the low sun", "1920 ruins: mystery", "head, shoulder, the arch"),
    cut(1968, "THE BROKEN LENS", "insert -> MCU", "behind the lens, looking past it at him", 85, (.4, .28),
        rig("LENS", 0, 15, 1.5, aim="MAN:head@0.4", aim_follow="xyz", smooth=12, yaw="dir:MAN>LENS", ref=2016),
        foc("LENS", 2.8, rack=[(1984, "MAN:head@0.4", 24)]),
        "locked; the lens a big soft shape below, a slow rack to his head and shoulders as he passes, stops and "
        "looks up", "the mould's eye cracked in the sand; he walks past, looks left, right, stops and looks up (2040)",
        "1968 discovery", "the lens, his head (soft -> sharp)", hh=HH_INSERT),
])

shot("B2", (2064, 2255), "ruins", {**RUINS, "POOL": "the water surface where his fingertip touches",
                                       "REFLECT": "the mirror image of his head under the pool's surface"},
     handheld=HH_B, fstop=2.8, notes=(
         "The pool in two held shots: across the water as he comes to the lip and kneels, him and his reflection in "
         "one frame (2 bars); then, locked over the water, looking down across the curved lip at his one reflection: "
         "his head, shoulders and hands at the top edge, the fingertip touches and the rings break the image "
         "(2 bars)."), cuts=[
    cut(2064, "ACROSS THE WATER", "MCU -> MS", "across the pool, low over the water, frontal on his kneel", 85, (.5, .32),
        rig("MAN:head@0.4", 0, 3, 3.8, follow="xyz", smooth=8, yaw="subject", ref=2136,
            keys=[{"f": 2112, "dist": 3.8}, {"f": 2140, "dist": 6.4, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.8), "tracking his head chest-up through the walk-in (to 2118), then easing back as "
        "he kneels so the kneel, the lip and the water sit in frame",
        "he walks to the basin, steps onto the lip, kneels, rests his palm: him and his reflection in one frame",
        "2064 the harp", "full -> face (egg), reflection"),
    cut(2160, "THE REFLECTION", "MS (high, into the water)", "over the pool facing him, looking down across the lip into the "
        "water: his head and shoulders at the top, the fingertip below them, his reflection big below the lip", 32, (.5, .2),
        rig("POOL", 0, 28, 2.4, aim="MAN:head@0.4", aim_follow="xyz", smooth=8, yaw=180, ref=2221),
        foc("REFLECT", 5.6),
        "fixed position ~1 m over the water near the basin's centre (no handheld); the tilt follows his head down as he "
        "bows, so his reflection rises into the frame",
        "he bows over the lip and sees himself; the fingertip touches (2221): the rings spread across the reflection",
        "2221 the touch: celesta, harp glint, bowl", "reflection, hand (fingertip), water", hh=None,
        preview=2221),
])

shot("B3", (2256, 2447), "ruins", {**RUINS, "TREE": "the bark where his palm lands (2364)",
                                       "LEAF": "the falling leaf (2388-2436)"},
     handheld=HH_B, fstop=2.8, notes=(
         "The living tree: close over his shoulder as he walks to it (2 bars); one held MCU beside the trunk (2 bars): the palm "
         "lands on the bark, the leaf falls past his face, he follows it down."), cuts=[
    cut(2256, "THE TREE", "OTS (tracking)", "close behind his right shoulder, the tree ahead", 50, (.35, .45),
        rig("MAN:head@0.4", -165, 4, 1.4, follow="xyz", smooth=6, smooth_z=2, follow_z=.65, yaw=O),
        foc("TREE", 4.0), "following; his head and shoulders soft screen-left (chest-up to the end), the tree sharp ahead",
        "a real tree grown through the rubble; he goes to it and turns to it", "2256 wonder at the tree",
        "head, shoulder, the tree"),
    cut(2352, "THE PALM AND THE LEAF", "MS", "from the open south-east: palm, bark and his face in profile", 50, (.5, .5),
        rig("TREE", 29, 2, 2.3, yaw=0, ref=2380),
        foc("TREE", 2.8, rack=[(2372, "MAN:head@0.4", 12), (2412, "LEAF", 12)]),
        "locked; racks palm -> his face -> the leaf", "the palm on the bark (2364), the leaf lets go (2388), his head "
        "follows it down (2404-2436)", "2364 the horn on the palm; 2388 the celesta falls", "hand, face (egg), leaf"),
])

shot("B4", (2448, 2687), "ruins", {**RUINS, "BIRD": "the bird (rig or parent empty)",
                                       "GIRDER": "the bird's landing point on the girder (2484)"},
     handheld=HH_B, fstop=2.8, notes=(
         "The real bird: it lands (1 bar), the over-the-bird shot through his turn and their look (2 bars), the low "
         "wide behind him through the wing beat and the take-off, panning with the bird (2 bars)."), cuts=[
    cut(2448, "THE BIRD LANDS", "insert", "from his side towards the girder", 85, (.5, .5),
        rig("GIRDER", 90, 5, 1.5, yaw=OM, ref=2472), foc("GIRDER", 2.8),
        "locked on the perch: the bird flies into focus and lands", "a real two-winged bird flies in and lands on the girder (2484)",
        "2484 the flute", "bird", hh=HH_INSERT, preview=2490),
    cut(2496, "OVER THE BIRD", "OTS", "behind the bird, towards him", 75, (.6, .4),
        rig("BIRD", -90, 5, .9, aim="MAN:head@0.4", yaw=OM, ref=2496), foc("MAN:head@0.4", 2.8),
        "locked; the bird soft in the foreground", "he turns to face it; they look at each other; it tilts its "
        "head (2540); his arms begin to open (2566)", "2498, 2540 chirps", "face (egg), torso, bird"),
    cut(2592, "TAKE-OFF", "WS", "low behind him, looking up; pans with the bird", 24, (.5, .4),
        rig("MAN:spine03", 160, -10, 3.0, aim="BIRD", aim_follow="xyz", smooth=8, yaw="subject", ref=2600),
        foc("MAN:head@0.4", 5.6), "held, pans/tilts with the bird (smoothed)",
        "his arms like wings, one slow beat (2608-2632); the bird takes off and circles (2640); his arms lower",
        "2640 uplift: the theme on the flute (inside the shot)", "full (back), bird"),
])

shot("B5", (2688, 2975), "ruins", {**RUINS, "VALLEY": "a point in the green valley beyond the crest"},
     handheld=HH_B, fstop=4.0, notes=(
         "The climb out: close over his shoulder up the slope (2 bars), his profile rising to the crest (2 bars), the "
         "valley over his shoulder (2 bars), all close and upper-body."), cuts=[
    cut(2688, "THE SLOPE", "OTS (tracking)", "close behind his right shoulder, a little below, up the slope", 50, (.35, .55),
        rig("MAN:head@0.4", -165, -6, 1.6, follow="xyz", smooth=12, yaw=O), foc("MAN:head@0.4", 4.0),
        "following him up from just below; his head and shoulders low screen-left, the slope and the sky above it ahead",
        "the rubble slope against the sky: the way out", "2688 the climb", "head, shoulder, the slope"),
    cut(2784, "RISING TO THE CREST", "MCU (tracking)", "his left, profile, low against the sky", 85, (.6, .45),
        rig("MAN:head@0.4", 90, -5, 3.4, follow="xyz", smooth=12, yaw=O), foc("MAN:head@0.4", 2.8),
        "tracking up with him: head and shoulders against the opening sky", "the last stretch to the crest; the sky "
        "opens", "2784 strings growing", "head, shoulders (profile)"),
    cut(2880, "THE VALLEY", "OTS", "high behind his right shoulder", 24, (.58, .5),
        rig("MAN:head@0.4", -160, 10, 1.6, aim="VALLEY", yaw="subject", ref=2880),
        foc("MAN:head@0.4", 4.0, rack=[(2892, "VALLEY", 24)]), "locked; a slow rack to the valley",
        "the whole valley beyond, green under moving clouds; he breathes", "2880 the majestic valley: choir, horn",
        "shoulder, the valley"),
])
