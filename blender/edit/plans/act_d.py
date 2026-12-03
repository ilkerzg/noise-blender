from plans.kit import shot, cut, rig, foc, HH_D, HH_INSERT, MAN_ANCHOR

SEA = {"MAN": MAN_ANCHOR, "SUN": "an empty on the sun's disc (him + sun direction x 2 km; keyed if the sun moves)",
       "HORIZON": "an empty on the horizon straight out to sea from him (~1.5 km)"}

shot("D1", (4608, 4847), "sea", SEA, handheld=HH_D, fstop=2.8, notes=(
    "Pre-dawn blue; the act fades up from black at 4608 with him already at the sea. He stands at the waterline the "
    "whole shot (breath, weight, the head lifting 4818-4834)."), cuts=[
    cut(4608, "THE SHORE BEFORE DAWN", "WS", "low behind him on the beach, dune grass soft in the foreground", 35,
        (.5, .58), rig("MAN:spine03", 160, 4, 9.0, follow="xy", smooth=24, yaw="object",
                       keys=[{"f": 4703, "el": 2, "dist": 7.5, "ease": "sine"}]),
        foc("MAN:spine03", 5.6), "a slow push in, low; fades up from black (4608-4631)",
        "him at the waterline, the sea and the pale sky; waves roll in", "4608 the sea cue: hushed anticipation",
        "full (back)"),
    cut(4704, "PROFILE AT THE WATERLINE", "WS/MS (tele)", "side-on from the sea side (his right), low over the wet sand, full figure; the dunes behind him", 85, (.55, .55),
        rig("MAN:spine03", -90, 2, 10.0, follow="xy", smooth=12, yaw="object",
            keys=[{"f": 4704, "ty": .8}, {"f": 4799, "ty": -.8, "ease": "sine"}]),
        foc("MAN:spine03", 2.8), "a slow lateral dolly along him (parallax on the swash)",
        "standing at the edge of the sea",
        "4704", "full (profile)"),
    cut(4800, "THE HORIZON", "CU", "close behind his left shoulder, low, looking over him to the sea: the back of his "
        "head against the pink sky", 85, (.5, .45),
        rig("MAN:head@0.4", 130, -3, 1.6, ref=4812, keys=[{"f": 4847, "dist": 1.45, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.0), "locked, a breath of push", "his head lifts to the pale horizon (4818-4834)",
        "4818 head lifts", "head, shoulder, sky"),
])

shot("D2", (4848, 5135), "sea", SEA, handheld=HH_D, fstop=4.0, notes=(
    "The gate shot, four cuts: a 2-bar push from the waterline wide into his profile as the sun breaks behind him "
    "(the swash at 4881 and the disc at 4932 inside the move), the orbit round to his face, the silhouette on the "
    "exact sun line through the turn and the opening (2 bars), the crane up over the shore."), cuts=[
    cut(4848, "THE SUN BREAKS", "WS -> MCU", "low at the waterline, his left, the sun behind him", 50, (.72, .42),
        rig("MAN:head@0.4", -15, -2, 9.0, yaw="dir:SUN>MAN:head", ref=4932,
            keys=[{"f": 4940, "dist": 2.2, "el": -3, "ease": "sine"}]),
        foc("MAN:head@0.4", 4.0), "a slow push from the wide to his profile (9 -> 2.2 m), eased; focus held on his "
        "eyes at f/4 so the profile and the disc's edge both hold",
        "the amber line (4848), the swash over his feet (4881), the disc breaking behind his profile (4932), the "
        "light reaching him (4938)", "4848 the swell; 4932 the sunrise climax (inside the move)", "full -> face", preview=4932),
    cut(4944, "COMES ROUND TO HIS FACE", "CU", "orbit from his left profile round his front to the sun side", 50,
        (.58, .4), rig("MAN:head@0.4", 80, -4, 1.6, ref=4848,
                       keys=[{"f": 4991, "az": -35, "el": -2, "dist": 1.35, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.0), "eased orbit 80 -> -35 deg (the v2 move)",
        "the first sun on his face: the squint, the speck's flare under the linen", "4956, 4968 theme notes", "face"),
    cut(4992, "SILHOUETTE IN THE SUN", "MS (tele)", "on the sun line, the disc directly behind him", 135, (.5, .45),
        rig("MAN:head@0.4", 0, 0, 6.5, aim="SUN", follow="xy", smooth=8, yaw="dir:SUN>MAN:head", ref=4992,
            keys=[{"f": 5030, "dist": 6.5, "sy": .45}, {"f": 5060, "dist": 11.0, "sy": .34, "ease": "sine"}]),
        foc("MAN:head@0.4", 5.6),
        "rides the sun line with him (follows his steps in xy, smoothed): head and shoulders on the disc through the "
        "steps, then easing back as he stands still so his opening arms fill the frame (5030-5060)", "he turns to face the sun (to 5024) and his arms open (5030-5060): a silhouette "
        "against the huge disc as it clears the sea (5052)", "4992 the horns' answer; 5052 the disc clears", "full (silhouette)", hh={"amp": .06, "freq": .3, "loc": 0}),
    cut(5088, "THE SHORE, ARMS OPEN", "WS", "behind him, rising", 24, (.5, .62),
        rig("MAN:spine03", 150, 6, 8.0, ref=4848, keys=[{"f": 5135, "el": 18, "dist": 11.0, "ease": "sine"}]),
        foc("MAN:spine03", 5.6), "crane up and back, eased", "him small on the shore under the full sky",
        "5088", "full (back)"),
])

shot("D3", (5136, 5471), "sea", {**SEA, "BIRD": "the bird (na.add_bird rig or its parent empty)"},
     handheld=HH_D, fstop=2.8, notes=(
         "Three held shots: he sits (wide side, 2 bars), the two-shot as the bird glides in and lands beside him (2 "
         "bars), the long pull-back to the end (3 bars, no fade)."), cuts=[
    cut(5136, "HE SITS", "MS", "his left side, eye level, booming down with him", 50, (.5, .28),
        rig("MAN:spine03", 100, 2, 4.0, aim="MAN:head@0.4", aim_follow="xyz", smooth=8, ref=5136,
            keys=[{"f": 5156, "el": 2, "sy": .28}, {"f": 5196, "el": -4, "sy": .45, "ease": "sine"},
                  {"f": 5231, "dist": 3.6, "ease": "sine"}]),
        foc("MAN:head@0.4", 2.8), "the tilt follows his head; the camera booms down with him as he sits (5156-5196), "
        "a slow push as he settles: head and body through the descent, the seated figure at the end, knees up, his "
        "head on the sea line", "he looks down, gathers, sits (hips down ~5176), arms round his knees",
        "5136 D3: E; 5184 B/D#", "upper body -> seated (side)"),
    cut(5232, "TWO-SHOT", "MS two-shot", "front three-quarter from the sea side, low: him seated, the dunes behind, "
        "the swash into the foreground, the bird landing screen right", 35, (.45, .3),
        rig("MAN:head@0.4", -20, -2, 3.8, ref=5300), foc("MAN:head@0.4", 2.8, rack=[(5288, "BIRD", 10),
                                                                                       (5316, "MAN:head@0.4", 10)]),
        "locked, floating; rack to the bird as it lands, back to his face as he turns to it",
        "the bird flies in from his front-left over the water and lands on the wet sand (5300), folds (5300-5314); "
        "he turns his head to it", "5280 the last statement (inside the shot)", "face, bird"),
    cut(5328, "THE PULL-BACK", "MS -> EWS", "behind them, crane back and up to very wide", 35, (.5, .55),
        rig("MAN:spine03", 165, 10, 3.2, ref=5340, aim="MAN:spine03",
            keys=[{"f": 5440, "el": 34, "dist": 30.0, "ease": "quint"}, {"f": 5471, "dist": 32.0, "el": 35}]),
        foc("MAN:spine03", 4.0, fstop_keys=[{"f": 5340, "fstop": 4.0}, {"f": 5440, "fstop": 8.0}]),
        "crane back and up 3 -> 30 m, eased, then a slow drift to the last frame",
        "both turn back to the sun, the bird hops round; they become small on the vast bright shore",
        "5424 the resolve onto C sharp major (inside the crane's end); hold to 5471, no fade", "full",
        hh={"amp": .08, "freq": .25, "loc": 0}),
])
