from plans.kit import shot, cut, rig, foc, HH_A, HH_INSERT, MAN_ANCHOR

PLAIN = {"MAN": MAN_ANCHOR + " (action 'A', fitted)", "SUN": "empty on the sun / the line's hot point (keyed)",
         "LINE": "empty on the amber line straight ahead (2 km, horizon height)",
         "CRACK": "empty on the lit crack at the fingertip (-.41, 12.77, 0)", "RUINS": "B1's arch in the basin"}
O = "object"

shot("A1", (1152, 1295), "plain", PLAIN, handheld=HH_A, fstop=2.8, notes=(
    "Seen close for the first time outside: the speck flaring on the theme (1 bar), then one over-the-shoulder held "
    "through the turn, the raised hand and the first steps towards the line (2 bars)."), cuts=[
    cut(1152, "THE SPECK", "ECU insert", "his front, chest height", 100, (.45, .5),
        rig("MAN:bead", 74, -4, .7, follow="xyz", smooth=4, yaw=O, ref=1152,
            keys=[{"f": 1158, "az": 74}, {"f": 1196, "az": 4, "ease": "sine"}, {"f": 1199, "dist": .9, "ease": "sine"}]),
        foc("MAN:bead", 2.0), "orbits with him as he turns to the line (1158-1196), staying in front of the speck; a "
        "slow pull back", "the speck flares on the theme's notes (1152-1200)",
        "1152 the theme on the music box", "chest, speck"),
    cut(1200, "THE HAND TO THE LINE", "OTS", "low behind his right shoulder (v2's)", 50, (.62, .5),
        rig("MAN:head@0.4", -165, 4, 1.8, aim="LINE", yaw=O, ref=1212,
            keys=[{"f": 1295, "dist": 1.4, "ease": "sine"}]),
        foc("LINE", 2.8), "slow push (v2); focus on the line: the raised hand a soft moving silhouette in the foreground",
        "he turns to the line, lifts his right hand up and forward to it, at head height right of his head (1206-1268), "
        "lowers it, takes the first step (1272)", "1200 the drone", "hand, the line, his shoulder"),
])

shot("A2", (1296, 1487), "plain", PLAIN, handheld=HH_A, fstop=4.0, notes=(
    "The walk in two 2-bar close shots: his profile tracking across the plain, then the tele close-up with the machine he leaves behind his head."),
     cuts=[
    cut(1296, "WALKING PROFILE", "MCU (tracking)", "his left, profile, eye level", 85, (.62, .37),
        rig("MAN:head@0.4", 90, 0, 3.2, follow="xyz", smooth=6, smooth_z=2, yaw=O), foc("MAN:head@0.4", 2.0),
        "tracking alongside at his pace, riding his height so his head stays steady; head and upper shoulders only, "
        "f/2 on his eyes, the posts and the wire soft behind, a soft post or scrub crossing the low foreground",
        "him crossing the plain, dust streaming past", "1296 the piano dyads", "head, shoulders (profile)"),
    cut(1392, "AGAINST THE MACHINE", "CU (tele)", "ahead of him and to his left, on the machine-to-head line, low",
        135, (.5, .62),
        rig("MAN:head@0.4", 0, -4, 6.0, follow="xyz", smooth=6, smooth_z=2, yaw=-128, ref=1392), foc("MAN:head@0.4", 2.8),
        "tracking backwards with him on the machine's bearing (world yaw -128: the camera ~(-4.7, +3.7) m from him); "
        "the tele stacks the machine's crown and smoke right behind his head",
        "he walks out of the machine's shadow, it towers behind him", "1392, 1440 dyads", "head, chest, the machine"),
])

shot("A3", (1488, 1631), "plain", PLAIN, handheld=HH_A, fstop=2.0, notes=(
    "The crack: the feet on cracked earth (1 bar), then one held low shot across the lit crack (2 bars): he kneels "
    "into the frame (1586), the fingertip touches (1596), he tilts his head at the light."), cuts=[
    cut(1488, "FEET ON CRACKED EARTH", "insert", "ground level, his right side", 85, (.5, .62),
        rig("MAN:foot.R", -80, 4, 1.8, follow="xy", smooth=12, yaw=O), foc("MAN:foot.R", 2.0),
        "tracking with the feet, settling as he stops (1524)", "cracked mud; the crack's light pulses on each beat",
        "1488 celesta every beat", "feet", hh=HH_INSERT),
    cut(1536, "THE TOUCH", "MS", "above the crack, his front-right: the crack low, his bowed head above", 35, (.5, .5),
        rig("CRACK", -45, 25, 1.2, aim={"ref": "CRACK", "off": [0, 0, .3]}, yaw="subject", ref=1596,
            keys=[{"f": 1556, "dist": 1.2}, {"f": 1586, "dist": 2.2, "ease": "sine"}]),
        foc("CRACK", 2.8, rack=[(1606, "MAN:head@0.4", 12)]),
        "close on the lit crack while his feet come in (a close insert), easing back to 2.2 m as he kneels (1556-1586); "
        "rack to the crack for the touch, back to his head",
        "he kneels into the frame (1586), the fingertip touches the crack (1596): flare; the head tilts at the light",
        "1596 tenderness: glass bowl + celesta", "face (egg), hand"),
])

shot("A4", (1632, 1919), "plain", PLAIN, handheld=HH_A, fstop=4.0, notes=(
    "Up to the reveal: the crack fades as he rises (1 bar), the walk up into the low sun (2 bars), the crane reveal "
    "(1.5 bars), the over-the-shoulder into the ruins on the crest (1.5 bars)."), cuts=[
    cut(1632, "THE CRACK FADES", "low insert", "ground level, from the line's side", 50, (.5, .7),
        rig("CRACK", 0, 6, 1.5, yaw=O, ref=1632), foc("CRACK", 2.0),
        "locked", "he rises out of the top of frame, soft; the crack's light settles in the hush", "1632",
        "the crack, knees (soft)", hh=HH_INSERT),
    cut(1680, "INTO THE SUN", "OTS (tracking)", "close behind his right shoulder, the low sun ahead", 50, (.55, .5),
        rig("MAN:head@0.4", -170, 3, 1.6, aim="LINE", follow="xyz", smooth=8, smooth_z=2, yaw=O), foc("LINE", 4.0),
        "following at his pace; his head and shoulder a dark edge screen-left, the line resolving into the low sun "
        "(1739) sharp ahead", "he walks up the rise into the sun", "1680 the cello's entry", "head edge, the sun"),
    cut(1776, "THE CRANE", "landscape: low -> HWS", "on the crest just ahead of where he stops, looking away from him "
        "into the basin", 35, (.5, .5),
        rig("MAN:head@0.4", 0, -40, 2.0, aim="RUINS", yaw=O, ref=1847,
            keys=[{"f": 1840, "el": 35, "dist": 4.0, "ease": "sine"}]),
        foc("RUINS", 5.6), "crane up from ground level over the crest edge: the basin and the arches rise into view; "
        "he is behind the camera (not in frame) and arrives at the crest for the next cut",
        "the crane clears the crest (1790): the basin, the arches", "1790 the reveal; 1836 the crest", "the ruins"),
    cut(1848, "THE RUINS", "OTS", "behind his right shoulder, above", 50, (.62, .55),
        rig("MAN:head@0.4", -165, 8, 2.0, aim="RUINS", yaw=O, ref=1848),
        foc("MAN:head@0.4", 4.0, rack=[(1872, "RUINS", 20)]), "locked; a slow rack from him to the arches",
        "the breath on the crest, then what he walks to next: the ruins in the low sun", "1848 awe: the theme on "
        "the cello", "shoulder, the ruins"),
])
