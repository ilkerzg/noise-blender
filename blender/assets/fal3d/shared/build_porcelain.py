#!/usr/bin/env python3
import concurrent.futures as cf
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "lib"))
import fal3d

EP = "hunyuan-3d/v3.6/image-to-3d"
BISQUE = ("unglazed bone-white bisque porcelain sculpture, matte chalky surface, perfectly smooth, no glaze, no "
          "colour, no painted details, no cracks; ")

S = {}


def spec(aid, concept, *, group, size, faces, notes, kind="prop/porcelain", material="porcelain_bisque",
         fit=None, glb=False, ep=EP, remesh="auto", rot=None):
    S[aid] = dict(concept=concept, group=group, size=size, faces=faces, notes=notes, kind=kind,
                  material=material, fit=fit, glb=glb, ep=ep, remesh=remesh, rot=rot)


spec("porcelain_tree", BISQUE + "a stylised tree: a straight smooth cylindrical trunk, two short smooth boughs, and a "
     "round cloud-like crown of five smooth rounded lobes; elegant museum ceramic; the crown is wide and fairly flat in "
     "depth; it stands on a small round base. Front view, slightly from above.",
     group="shared", size=dict(height=1.95), fit=[1.3, .5, None], faces=200000,
     notes="Ritual shape R1/R3: tree 1.95 m tall, crown 1.3 m wide, 0.5 m deep. Watertight.")
spec("porcelain_house", BISQUE + "a little gabled house: plain rectangular walls, a steep pitched roof, one chimney, "
     "a recessed door in the middle of the front wall and two recessed square windows; simple, toy-like but "
     "elegant, slightly narrow and deep; stands on a thin plinth. Front view, slightly from the side and above.",
     group="shared", size=dict(height=2.4), fit=[1.2, .62, None], faces=200000,
     notes="Ritual shape R2/R4: gabled house 2.4 m tall (walls ~1.1x0.5x1.5, roof apex 2.4), chimney, door, two "
           "windows. Watertight.")
spec("porcelain_bird", BISQUE + "a gull rising, its body held upright and vertical like a standing figure, the head "
     "up with a clear long beak, the neck long, the two wings spread wide and level to both sides, the tail and "
     "the folded feet pointing down; heraldic and symmetrical. Front view.",
     group="shared", size=dict(longest=2.8), faces=200000,
     notes="Ritual shape M2: gull, wingspan 2.8 m, torso upright (place the origin/tail at z 0.75 so the body "
           "centre sits ~1.6 m up). Watertight union 'porcelain_bird' plus split parts porcelain_bird.body, "
           ".wing_L, .wing_R (each watertight).")
FS = dict(group="shared/failed", material="grey", glb=True, kind="prop/failed")
spec("hand6_flat", BISQUE + "a life-size human hand with SIX fingers - one thumb and five long fingers side by side, "
     "count them: six digits in total - lying open and flat, palm up, fingers slightly spread, a short stub of wrist. "
     "View from above.", size=dict(longest=.25), faces=120000, rot=[-90, 0, 180],
     notes="Six-fingered hand, flat palm up, 0.25 m.", **FS)
spec("hand6_curl", BISQUE + "a life-size human hand with SIX fingers - one thumb and five fingers, six digits in "
     "total - the fingers curled into a loose claw, palm up, a stub of wrist. Three-quarter view.",
     size=dict(longest=.22), faces=120000, notes="Six-fingered hand, curled, 0.22 m.", **FS)
spec("hand6_half", BISQUE + "a life-size human hand with SIX fingers - one thumb and five fingers, six digits - "
     "half closed, as if letting go, a stub of wrist, resting on its side. Three-quarter view.",
     size=dict(longest=.23), faces=120000, notes="Six-fingered hand, half closed, 0.23 m.", **FS)
for k, extra in (("a", "calm classical features, the left half present, the right half broken away down the "
                      "middle with a sharp jagged break"),
                 ("b", "a faint classical face, only one eye, half a nose and half a mouth remain, the other half "
                      "sheared off clean down the middle"),
                 ("c", "a smooth almost faceless mask, the brow and one cheek, broken in half down the middle, the "
                      "break chipped")):
    spec(f"halfface_{k}", BISQUE + f"a broken porcelain face mask, {extra}; hollow behind like a mask, a thick rim. "
         "Front three-quarter view.", size=dict(height=.3), faces=100000, notes=f"Half face {k}, 0.3 m.", **FS)
spec("bird3w_a", BISQUE + "a dove figurine with THREE wings: the two normal wings raised, and a third wing growing "
     "out of the middle of its back, pointing up; it stands on its feet. Three-quarter view.",
     size=dict(longest=.45), faces=100000, notes="Three-winged dove, wings raised, span ~0.45 m.", **FS)
spec("bird3w_b", BISQUE + "a dove figurine with THREE wings, all three half open and uneven, the third wing out of "
     "its back to one side, the head turned; it sits low. Three-quarter view.",
     size=dict(longest=.4), faces=100000, notes="Three-winged dove, sitting, ~0.4 m.", **FS)
spec("bird3w_rung", BISQUE + "a dove figurine with THREE wings all spread out flat and horizontal like a "
     "three-pointed star seen from above, two to the sides and the third straight back over the tail, the body "
     "level, the head forward. View from above at an angle.",
     size=dict(longest=.6), faces=100000,
     notes="Three-winged dove, three wings spread horizontally (the climb's rungs), span 0.6 m.", **FS)
spec("birdcrook_a", BISQUE + "a bird figurine gone wrong: the neck twisted backwards into a kink, the beak bent "
     "sideways, one wing too small; it stands on its feet. Three-quarter view.",
     size=dict(longest=.4), faces=90000, notes="Crooked bird a (wrong neck), 0.4 m.", **FS)
spec("birdcrook_b", BISQUE + "a bird figurine gone wrong: a long crooked neck that droops to the ground, a beak "
     "split in two, the body hunched. Three-quarter view.",
     size=dict(longest=.4), faces=90000, notes="Crooked bird b (drooping neck, split beak), 0.4 m.", **FS)
for k, h, extra in (("a", .5, "leaning steeply to the right as if melting, the roof slipping"),
                    ("b", .35, "skewed into a parallelogram, the walls slanted, the door crooked"),
                    ("c", .45, "tall and narrow, bent in the middle and leaning forward, a crooked chimney")):
    spec(f"house_lean_{k}", BISQUE + f"a small house figurine, {extra}; one door and two windows, pitched roof. "
         "Three-quarter view.", size=dict(height=h), faces=80000, notes=f"Leaning house {k}, {h} m.", **FS)
spec("tree_bad_a", BISQUE + "a tree figurine gone wrong: a kinked trunk with a burl, one branch growing back down "
     "into the ground, twigs like a claw, a lopsided small crown. Three-quarter view.",
     size=dict(height=.5), faces=100000, notes="Malformed tree a, 0.5 m.", **FS)
spec("tree_bad_b", BISQUE + "a tree figurine gone wrong: two trunks twisted around each other, branches bending "
     "the wrong way, no crown, roots in the air. Three-quarter view.",
     size=dict(height=.5), faces=100000, notes="Malformed tree b, 0.5 m.", **FS)
spec("hand6_giant", BISQUE + "a forearm and an open hand with SIX fingers - one thumb and five fingers, six digits "
     "in total - the palm up and flat, the fingers spread apart with clear gaps between them, the forearm "
     "straight; like a large sculpture fragment. View from above at an angle.",
     size=dict(longest=1.0), faces=150000,
     notes="The climb's big six-fingered hand + forearm, palm up, 1.0 m (scale ~1.3x); rigged: hand6_giant_rig.",
     **FS)


def concepts(ids):
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(fal3d.make_concept, a, S[a]["concept"], S[a]["group"]): a for a in ids}
        for f in cf.as_completed(futs):
            try:
                print("concept", futs[f], f.result()["url"])
            except Exception as x:
                print("FAILED concept", futs[f], x)


def sheet(ids, out="/tmp/vars/assets-concepts.jpg"):
    tiles = []
    for a in ids:
        p = fal3d.FAL3D / S[a]["group"] / "_raw" / a / "concept.png"
        if p.exists():
            t = f"/tmp/assets/tile_{a}.jpg"
            subprocess.call(["magick", str(p), "-resize", "360x360", "-gravity", "North", "-font",
                             "/System/Library/Fonts/Supplemental/Arial.ttf", "-pointsize", "20", "-fill", "black",
                             "-annotate", "+0+6", a, t])
            tiles.append(t)
    subprocess.call(["magick", "montage", *tiles, "-tile", "6x", "-geometry", "+3+3", out])
    print(out)


def model(a):
    s = S[a]
    return fal3d.make(a, endpoint=s["ep"], concept_prompt=s["concept"], group=s["group"], textured=False,
                      faces=s["faces"], remesh=s["remesh"], material=s["material"], glb=s["glb"], fit=s["fit"],
                      rot=s["rot"], kind=s["kind"], notes=s["notes"], **s["size"])


def models(ids):
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(model, a): a for a in ids}
        for f in cf.as_completed(futs):
            try:
                r = f.result()
                print("model", futs[f], r["stats"]["tris"], r["stats"]["dims_m"], r["stats"]["manifold"])
            except Exception as x:
                print("FAILED model", futs[f], x)


def previews(ids):
    for a in ids:
        b = fal3d.FAL3D / S[a]["group"] / f"{a}.blend"
        if b.exists():
            fal3d.render_preview(b, a, Path(f"/tmp/assets/prev_{a}.jpg"), views=3, size=420)


if __name__ == "__main__":
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "fix":
        print(fal3d.make_concept(rest[0], S[rest[0]]["concept"], S[rest[0]]["group"], edit=rest[1]))
        sys.exit()
    ids = rest or list(S)
    {"concepts": concepts, "sheet": sheet, "models": models, "previews": previews}[cmd](ids)
