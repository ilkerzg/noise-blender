
SHOTS = {}


def rig(pivot, az, el, dist, aim=None, follow=None, smooth=None, yaw=None, ref=None, keys=None, **kw):
    r = {"pivot": pivot, "az": az, "el": el, "dist": dist}
    if aim:
        r["aim"] = aim
    if follow:
        r["follow"] = follow
    if smooth:
        r["smooth"] = smooth
    if yaw is not None:
        r["yaw"] = yaw
    if ref is not None:
        r["ref"] = ref
    if keys:
        r["keys"] = keys
    r.update(kw)
    return r


def foc(target, fstop, rack=None, **kw):
    f = {"target": target, "fstop": fstop}
    if rack:
        f["rack"] = [{"f": a, "to": b, "dur": c} for a, b, c in rack]
    f.update(kw)
    return f


def cut(f, setup, size, angle, lens, screen, rig_, focus, move, why, cue, shows, hh="default", offbeat=None,
        preview=None):
    c = {"start": f, "setup": setup, "size": size, "angle": angle, "lens": lens, "screen": list(screen),
         "rig": rig_, "focus": focus, "move": move, "why": why, "cue": cue, "shows": shows}
    if hh != "default":
        c["handheld"] = hh
    if offbeat:
        c["offbeat"] = offbeat
    if preview:
        c["preview"] = preview
    return c


def shot(name, frames, set_owner, anchors, cuts, handheld=None, notes="", fstop=4.0, clip=None):
    a, b = frames
    out = []
    for i, c in enumerate(cuts):
        end = cuts[i + 1]["start"] - 1 if i + 1 < len(cuts) else b
        c = dict(c)
        c["frames"] = [c.pop("start"), end]
        c = {"id": f"{name}-{i + 1:02d}", **c}
        out.append(c)
    d = {"shot": name, "frames": [a, b], "set": set_owner, "anchors": anchors, "notes": notes,
         "defaults": {"focus": {"fstop": fstop}, "handheld": handheld}, "shutter": 0.5, "cuts": out}
    if clip:
        d["defaults"]["clip"] = clip
    SHOTS[name] = d


HH_A = {"amp": .12, "freq": .35, "loc": .002}
HH_B = {"amp": .2, "freq": .45, "loc": .003}
HH_C = {"amp": .3, "freq": .55, "loc": .004}
HH_D = {"amp": .28, "freq": .4, "loc": .004}
HH_RUN = {"amp": .55, "freq": .9, "loc": .008}
HH_INSERT = {"amp": .18, "freq": .5, "loc": .001}

MAN_ANCHOR = "the man's armature (noise_char rig); bones: root, head (@.4 = eyes), bead, wrist.L/R, finger2-3.L/R, foot.L/R, toe1-1.L/R"

