import math

import bpy

import morph
import station_kit as sk

S = sk.S
ZB = (sk.BELTY - .03 + .068) * S
P = sk.QP * S
FIRST = {1: 192, 2: 240, 3: 288, 4: 336, 5: 384, 6: 516}
SHAPE_OF = {1: "tree", 2: "house", 3: "tree", 4: "house", 5: "bird", 6: "tree"}
TICKS = (192, 240, 288, 336, 384, 516)
KEYS = (184, 535)
G_V2 = 62.0
HERO_ACTS = (("R4.blend:R4", 336), ("M1.blend:M1", 384), ("M2.blend:M2", 396), ("M3.blend:M3", 456),
             ("T1.blend:T1", 480))


def ritual_M(u):
    uT = u - (u % 2)
    if u < 24:
        return 0.0
    if u < 33:
        return {24: .3, 26: .55, 28: .75, 30: .88, 32: .95}[uT]
    if u < 38:
        return 1.0
    return 1.0 - sk.smoothstep(38, 45, uT)


def ritual_scale(u):
    if 24 <= u < 26:
        return .97, .95
    if 33 <= u < 35:
        return 1.09, 1.0
    if 35 <= u < 36:
        return .97, 1.0
    if 36 <= u < 38:
        return 1.0, .92
    return 1.0, 1.0


def hero_M(f):
    h = (f - (f % 2)) - 384
    if h < 24:
        return 0.0
    if h < 36:
        return {24: .18, 26: .12, 28: .42, 30: .34, 32: .7, 34: .64}[h]
    if h < 74:
        return 1.0
    return 1.0 - sk.smoothstep(74, 84, h)


def hero_third(f):
    h = (f - (f % 2)) - 384
    if h < 30:
        return 0.0
    if h < 36:
        return {30: .3, 32: .55, 34: .78}[h]
    return 1.0 if h < 74 else 1.0 - sk.smoothstep(74, 84, h)


def hero_scale(f):
    h = (f - (f % 2)) - 384
    if 24 <= h < 36:
        return 1.14 * (1 + .03 * _jit(h))
    if 36 <= h < 38:
        return 1.14 * 1.08
    if 38 <= h < 40:
        return 1.14 * .97
    if h >= 74:
        return 1.0 + .14 * (1 - sk.smoothstep(74, 84, h))
    return 1.14 if h >= 40 else 1.0


def _jit(n):
    x = math.sin(n * 91.345) * 47453.5453
    return (x - math.floor(x)) * 2 - 1


def warp(f):
    return 432 if 432 <= f < 516 else f


def _add_fig(nc, coll_name, name, lod, parent_empty):
    rig = nc.add_man(name=name, h=0.0, collection=coll_name, lod=lod)
    rig.parent = parent_empty
    rig["figure"] = 1
    for m in nc.meshes(rig).values():
        if m is not None:
            m["figure"] = 1
    nc.set_state(rig, bead=0.0, bead_color=(.5, .5, .5))
    return rig


def _strip(nc, rig, action, start, hold=False, blend_in=0.0, blend_out=0.0, repeat=1.0):
    st = nc.set_action(rig, action, start=start)
    st.repeat = repeat
    st.blend_in, st.blend_out = blend_in, blend_out
    st.extrapolation = "HOLD_FORWARD" if hold else "NOTHING"
    return st


def _plan(nc, rig, j, hero_cell):
    phase = (j * 13) % 48
    ticks = TICKS if rig["line_delay"] else TICKS[:-1]
    _strip(nc, rig, "ST_queue_idle.blend:ST_queue_idle", KEYS[0] - 48 - phase, hold=True,
           repeat=(KEYS[1] - KEYS[0] + 48 + phase) / 48.0 + 1)
    if hero_cell and j == 5:
        for B in (192, 240, 288):
            _strip(nc, rig, "ST_queue_idle.blend:ST_queue_lurch", B - 8, blend_in=2, blend_out=3)
        for k, (act, start) in enumerate(HERO_ACTS):
            _strip(nc, rig, act, start, hold=(k == len(HERO_ACTS) - 1), blend_in=1 if k == 0 else 0)
        return
    for B in ticks:
        _strip(nc, rig, "ST_queue_idle.blend:ST_queue_lurch", B - 8, blend_in=2, blend_out=3)
    B = FIRST.get(j)
    if B is not None and B < 516:
        act = "ST_ritual.blend:ST_ritual_" + ("bird_pass" if SHAPE_OF[j] == "bird" else SHAPE_OF[j])
        _strip(nc, rig, act, B, blend_in=1, blend_out=2)


def bake(rigs):
    sc = bpy.context.scene
    fs = list(range(KEYS[0], KEYS[1] + 1))
    paths = {}
    for rig, clock in rigs:
        ps = set()
        for tr in rig.animation_data.nla_tracks:
            for st in tr.strips:
                cb = sk.anim_utils.action_get_channelbag_for_slot(st.action, st.action_slot)
                for fc in (cb.fcurves if cb else []):
                    if fc.data_path.startswith("pose.bones"):
                        ps.add(fc.data_path)
        paths[rig.name] = sorted(ps)
    need = sorted({clock(f) for _, clock in rigs for f in fs})
    samples = {rig.name: {} for rig, _ in rigs}
    for t in need:
        sc.frame_set(int(t))
        for rig, _ in rigs:
            d = {}
            for p in paths[rig.name]:
                v = rig.path_resolve(p)
                d[p] = tuple(v) if hasattr(v, "__len__") else (v,)
            samples[rig.name][t] = d
    for rig, clock in rigs:
        ad = rig.animation_data
        for tr in list(ad.nla_tracks):
            ad.nla_tracks.remove(tr)
        ad.action = None
        for p in paths[rig.name]:
            n = len(samples[rig.name][need[0]][p])
            for i in range(n):
                vals = [samples[rig.name][clock(f)][p][i] for f in fs]
                if max(vals) - min(vals) < 1e-6:
                    _set_static(rig, p, i, vals[0])
                    continue
                sk.key(rig, p, fs, vals, index=i, interp="CONSTANT")


def _set_static(rig, path, i, v):
    tgt = rig.path_resolve(path)
    if hasattr(tgt, "__len__"):
        tgt[i] = v
    else:
        head, attr = path.rsplit(".", 1)
        setattr(rig.path_resolve(head), attr, v)


def slide(rig, j, drop=False, d=0):
    fs = list(range(KEYS[0], KEYS[1] + 1))
    sk.key(rig, "location", fs, [0.0] * len(fs), index=0)
    sk.key(rig, "location", fs, [(j - sk.line_ticks(f, d)) * P for f in fs], index=1)
    sk.key(rig, "location", fs, [ZB - (.5 * G_V2 * (max(f - 481, 0) / 24.0) ** 2 * S if drop else 0.0) for f in fs],
           index=2)


def speck(rig):
    fs = list(range(KEYS[0], KEYS[1] + 1))
    vals = []
    for f in fs:
        x = math.sin(f * 17.31 + 3.7) * 43758.5453
        hh = x - math.floor(x)
        vals.append(sk.smoothstep(286, 292, f) * (.08 + .5 * hh * hh))
    sk.key(rig, '["bead"]', fs, vals, interp="CONSTANT")


def _visibility(objs, fs, on):
    for ob in objs:
        for attr in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
                     "visible_volume_scatter", "visible_shadow"):
            sk.key(ob, attr, fs, [1.0 if on(f) else 0.0 for f in fs], interp="CONSTANT")


VOXEL_HERO_CELL, VOXEL_LINES, VOXEL_OURS = .022, .032, .018


def _half_width(shape_obj):
    xs = [abs(v.co.x) for v in shape_obj.data.vertices] if shape_obj.type == "MESH" and shape_obj.data.vertices else []
    return min(morph.BOUNDS[1][0], max(max(xs, default=morph.BOUNDS[1][0]) * 1.12, .9) + .05)

STILL_AT, STILL_FROM, STILL_TO = 433, 434, 516
_STILLS = []


def _morph_for(coll, nc, rig, shape_obj, height, Mfn, scale_fn, name, voxel=VOXEL_LINES):
    body = nc.body(rig)
    mo = morph.add(coll, name, body, shape_obj, height=height, material=morph.porcelain(), parent=rig, voxel=voxel,
                   half_width=_half_width(shape_obj))
    mo["figure"] = 1
    fs = list(range(KEYS[0], KEYS[1] + 1))
    Ms = [Mfn(f) for f in fs]
    still = int(rig.get("line_delay", 0)) > 0 and Mfn(STILL_AT) > 1e-4
    morph.key(mo, fs, [0.0 if (still and STILL_FROM <= f < STILL_TO) else m for f, m in zip(fs, Ms)])
    if still:
        _STILLS.append(mo)
    sc = [scale_fn(f) for f in fs]
    sk.key(mo, "scale", fs, [s[0] for s in sc], index=0, interp="CONSTANT")
    sk.key(mo, "scale", fs, [s[0] for s in sc], index=1, interp="CONSTANT")
    sk.key(mo, "scale", fs, [s[0] * s[1] for s in sc], index=2, interp="CONSTANT")
    hide = [m for m in nc.meshes(rig).values() if m is not None and not m.name.startswith(coll.name + "_M")]
    _visibility(hide, fs, lambda f, M=dict(zip(fs, Ms)): M[f] <= 1e-4)
    return mo


def freeze_stills():
    sc = bpy.context.scene
    sc.frame_set(STILL_AT)
    fs = list(range(KEYS[0], KEYS[1] + 1))
    for mo in _STILLS:
        md = mo.modifiers["GN"]
        md.show_viewport = True
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(mo.evaluated_get(dg))
        md.show_viewport = False
        me.name = mo.name + "_still"
        st = bpy.data.objects.new(mo.name + "_still", me)
        for c in mo.users_collection:
            c.objects.link(st)
        st.parent = mo.parent
        st.matrix_parent_inverse = mo.matrix_parent_inverse.copy()
        st.location, st.rotation_euler = mo.location.copy(), mo.rotation_euler.copy()
        st["figure"] = 1
        st.cycles.use_deform_motion = False
        s0 = tuple(mo.scale)
        for ax in range(3):
            sk.key(st, "scale", fs, [s0[ax] if STILL_FROM <= f < STILL_TO else 0.0 for f in fs], index=ax,
                   interp="CONSTANT")
    sc.frame_set(KEYS[0])
    return len(_STILLS)


def build_cell(nc, coll, shapes, hero=False, hero_shape=None, delay=0):
    root = sk.empty(coll.name + "_root", coll, (0, 0, 0), size=.4)
    out = []
    for j in range(8):
        lod = "hero" if (hero and j == 5) else "crowd"
        rig = _add_fig(nc, coll.name, f"{coll.name}_F{j}", lod, root)
        rig["line_delay"] = delay
        _plan(nc, rig, j, hero)
        out.append((rig, j, hero))
        B = FIRST.get(j)
        if B is None or B >= 516 or (hero and j == 5):
            continue
        shape = SHAPE_OF[j]
        if shape not in shapes:
            continue

        def Mfn(f, B=B):
            u = sk.line_frame(f, delay) - B
            return ritual_M(u) if 0 <= u < 48 else 0.0

        def Sfn(f, B=B):
            u = sk.line_frame(f, delay) - B
            return ritual_scale(u) if 0 <= u < 48 else (1.0, 1.0)
        _morph_for(coll, nc, rig, shapes[shape][0], shapes[shape][1], Mfn, Sfn, f"{coll.name}_M{j}",
                   voxel=VOXEL_HERO_CELL if hero else VOXEL_LINES)
    if hero and hero_shape is not None:
        _morph_for(coll, nc, out[5][0], hero_shape, 2.05, hero_M, lambda f: (hero_scale(f), 1.0), f"{coll.name}_M5",
                   voxel=VOXEL_OURS)
    return root, out


def finish(figs):
    def clock(rig, ours):
        if ours:
            return lambda f: f
        d = int(rig.get("line_delay", 0))
        return lambda f: sk.line_frame(f, d)
    bake([(rig, clock(rig, hc and j == 5)) for rig, j, hc in figs])
    for rig, j, hc in figs:
        ours = hc and j == 5
        slide(rig, j, drop=ours, d=int(rig.get("line_delay", 0)))
        if ours:
            speck(rig)
    print(f"figline: {freeze_stills()} held morphs as stills through the freeze")

def hero_shape(coll, bird, wing_src):
    me = bpy.data.meshes.new("HERO_SHAPE")
    ob = bpy.data.objects.new("HERO_SHAPE", me)
    coll.objects.link(ob)
    ng = bpy.data.node_groups.get("ST_Join2") or _join_group()
    mod = ob.modifiers.new("GN", "NODES")
    mod.node_group = ng
    ids = {it.name: it.identifier for it in ng.interface.items_tree if getattr(it, "in_out", "") == "INPUT"}
    wm = wing_src.data.copy()
    vs = sorted(wm.vertices, key=lambda v: abs(v.co.x))[:max(1, len(wm.vertices) // 12)]
    root = sum((v.co for v in vs), sk.Vector()) / len(vs)
    wm.transform(sk.Matrix.Translation(-root))
    w3 = bpy.data.objects.new("HERO_WING3", wm)
    coll.objects.link(w3)
    w3.parent = ob
    w3.location = root + sk.Vector((0.0, .03, -.3))
    w3.rotation_mode = "XYZ"
    sk.gn_set(mod, ids["A"], bird)
    sk.gn_set(mod, ids["B"], w3)
    fs = list(range(KEYS[0], KEYS[1] + 1))
    th = [hero_third(f) for f in fs]
    for i in range(3):
        sk.key(w3, "scale", fs, [max(t, .001) for t in th], index=i, interp="CONSTANT")
    trem = [.13 * _jit(f * 1.7) if 420 <= f < 489 else 0.0 for f in fs]
    sk.key(w3, "rotation_euler", fs, [.35 + t for t in trem], index=1)
    sk.key(w3, "rotation_euler", fs, [.06 * _jit(f * 2.3 + 1) if 420 <= f < 489 else 0.0 for f in fs], index=0)
    return ob


def _join_group():
    ng = bpy.data.node_groups.new("ST_Join2", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("A", in_out="INPUT", socket_type="NodeSocketObject")
    it.new_socket("B", in_out="INPUT", socket_type="NodeSocketObject")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    a, b = ng.nodes.new("GeometryNodeObjectInfo"), ng.nodes.new("GeometryNodeObjectInfo")
    a.transform_space = "ORIGINAL"
    b.transform_space = "RELATIVE"
    ng.links.new(gi.outputs["A"], a.inputs["Object"])
    ng.links.new(gi.outputs["B"], b.inputs["Object"])
    j = ng.nodes.new("GeometryNodeJoinGeometry")
    ng.links.new(a.outputs["Geometry"], j.inputs[0])
    ng.links.new(b.outputs["Geometry"], j.inputs[0])
    r = ng.nodes.new("GeometryNodeRealizeInstances")
    ng.links.new(j.outputs[0], r.inputs[0])
    ng.links.new(r.outputs[0], go.inputs[0])
    return ng
