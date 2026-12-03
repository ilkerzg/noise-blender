import math

import bmesh
import bpy
from bpy_extras import anim_utils
from mathutils import Matrix, Vector

S = 1.8 / 1.12
LIGHT = dict(diffuser=2.5, beam=70.0, flash=2500.0, bulb=30.0, lamp=90.0, panel=.55)
APERTURE = .8
FPS = 24

QP = 1.25
LIFT = .3
HERO_Z = 9.0
BELT1, BELT2, BELTW, BELTY = 2.75, 7.1, .72, 1.3
CELL, PILX, WALLX, ROOFY, GIRY = 10.0, 4.3, 12.6, 25.0, 13.0
LENS1 = .66


def V(x, y, z):
    return Vector((x * S, z * S, y * S))


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def back_out(t, s):
    t = clamp(t) - 1.0
    return 1.0 + t * t * ((s + 1.0) * t + s)


TICK_LEN = 12.0


def tick_ease(u):
    t = clamp(u / TICK_LEN)
    return t * t * t * (t * (6 * t - 15) + 10)


def cyc_at(f):
    if f < 432:
        return (f - 192) % 48
    if f < 516:
        return 47.99
    return (f - 516) % 48


def ticks_at(f):
    if f < 192:
        return 0.0
    if f < 432:
        return math.floor((f - 192) / 48) + tick_ease((f - 192) % 48)
    if f < 516:
        return 5.0
    return 5.0 + (0.0 if f <= 516 else back_out((f - 516) / 8.0, 1.2))


def line_ticks(f, d=0):
    if d == 0 and f >= 516:
        return 5.0
    return ticks_at(line_frame(f, d))


def belt_travel(f, d=0):
    return line_ticks(f, d) * QP * S


def machine_time(f):
    return f / 24 if f < 432 else (18.0 if f < 516 else (f - 84) / 24)


def shape_at(f):
    return "tree" if f < 240 else "house" if f < 288 else "tree" if f < 336 else "house" if f < 384 \
        else "bird" if f < 516 else "tree"


def lens_on(u):
    return smoothstep(11.5, 12.5, u) * (1 - smoothstep(39.5, 41.5, u))


def stamp_arm(u):
    up = -.08 * smoothstep(28, 31, u) * (0 if u >= 32 else 1)
    d = clamp((u - 32) / 4.0)
    d *= d
    return up + d * (1 - smoothstep(39, 46, u))


def flare(u):
    return math.exp(-(u - 36) / 1.6) if u >= 36 else 0.0


def iris_open(lit, u):
    over = .14 * math.sin(clamp((u - 12.5) / 4.0) * math.pi) * math.exp(-max(u - 12.5, 0) / 6.0) if u > 12.5 else 0
    return lit * (1 + over)


def twos(f):
    return f - (f % 2)


def ritual_clock(f):
    u, uT = cyc_at(f), cyc_at(twos(f))
    lit = smoothstep(11.5, 12.5, f - 384) if 384 <= f < 516 else lens_on(u)
    return dict(lens=lit, aperture=iris_open(lit, u if f < 384 or f >= 516 else f - 384), shape=shape_at(f),
                stamp=stamp_arm(uT), flare=flare(u) if f < 384 else 0.0, lamp=1.0,
                steam=u, mt=machine_time(f))


def hero_clock(f):
    if f < 384:
        return dict(ritual_clock(f), panel=0.0)
    c = ritual_clock(f)
    h, hT = f - 384, twos(f) - 384
    if f < 516:
        lit = smoothstep(11.5, 12.5, h) * (0 if h >= 72 else 1)
        c.update(lens=lit, aperture=iris_open(lit, h), shape="bird", flare=0.0, steam=-1.0)
        c["stamp"] = 0 if hT < 48 else .28 if hT < 50 else .62 if hT < 52 else .74 if hT < 54 else .7
        c["lamp"] = 0.0 if f >= 456 else 1.0
    else:
        c["stamp"] = .7 * (1 - smoothstep(516, 524, f))
    return c

def line_frame(f, d=0):
    if f < 432:
        return f - d
    return 432 - d if f < 516 else f


def line_clock(d=0, lamp=None):
    def clock(f):
        c = ritual_clock(line_frame(f, d))
        if lamp is not None:
            c["lamp"] = lamp(line_frame(f, d))
        return c
    return clock


def flicker(f):
    g = math.floor(f)
    x = math.sin(g * 12.9898 + 4.1) * 43758.5453
    r = x - math.floor(x)
    burst = (g % 55) < 9 or 30 <= (g % 71) < 35
    if not burst:
        return 1.0
    return .05 if r < .45 else .35 if r < .65 else 1.0


def trap_angle(f):
    t = f - 480
    if t < 0: return 0.0
    if t < 1: return -.07
    if t < 2: return .62
    if t < 3: return 1.38
    if t < 4: return 1.66
    if t < 5: return 1.44
    if t < 6: return 1.55
    if t < 20: return 1.5 + .02 * math.sin((t - 6) * 1.3) * math.exp(-(t - 6) / 5)
    if t < 24: return 1.5 * (1 - ((t - 20) / 4) ** 2)
    if t < 25: return .07
    return 0.0


def _channelbag(idb):
    ad = idb.animation_data or idb.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(idb.name + "_anim")
    act = ad.action
    if ad.action_slot is None:
        ad.action_slot = act.slots.new(id_type=idb.id_type, name=idb.name)
    return anim_utils.action_ensure_channelbag_for_slot(act, ad.action_slot)


_INTERP = {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}


def key(idb, path, frames, values, index=0, interp="LINEAR"):
    cb = _channelbag(idb)
    fc = cb.fcurves.find(path, index=index) or cb.fcurves.new(path, index=index)
    fc.keyframe_points.clear()
    n = len(frames)
    fc.keyframe_points.add(n)
    fc.keyframe_points.foreach_set("co", [c for fv in zip(frames, values) for c in (float(fv[0]), float(fv[1]))])
    fc.keyframe_points.foreach_set("interpolation", [_INTERP[interp]] * n)
    fc.update()
    return fc


def _set_path(idb, path, v):
    if "." in path:
        head, attr = path.rsplit(".", 1)
        setattr(idb.path_resolve(head), attr, v)
    else:
        setattr(idb, path, v)


def _nt(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt


def _node(nt, kind, loc=(0, 0), **inputs):
    n = nt.nodes.new(kind)
    n.location = loc
    for k, v in inputs.items():
        if k in n.inputs:
            n.inputs[k].default_value = v
        else:
            setattr(n, k, v)
    return n


def _try_na():
    try:
        import noise_assets as na
        return na
    except ImportError:
        return None


def _metal(name, base, rough, metallic, grime=.5, scale=1.0, edge=.25, rust=0.0):
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (900, 0))
    bs = _node(nt, "ShaderNodeBsdfPrincipled", (600, 0))
    tc = _node(nt, "ShaderNodeTexCoord", (-900, 0))
    mp = _node(nt, "ShaderNodeMapping", (-720, 0))
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    n1 = _node(nt, "ShaderNodeTexNoise", (-520, 200), Scale=3.0, Detail=8.0, Roughness=.62)
    n2 = _node(nt, "ShaderNodeTexNoise", (-520, -60), Scale=38.0, Detail=4.0, Roughness=.7)
    nt.links.new(mp.outputs["Vector"], n1.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], n2.inputs["Vector"])
    st = _node(nt, "ShaderNodeMapping", (-720, -300))
    st.inputs["Scale"].default_value = (9 * scale, 9 * scale, .6 * scale)
    nt.links.new(tc.outputs["Object"], st.inputs["Vector"])
    n3 = _node(nt, "ShaderNodeTexNoise", (-520, -320), Scale=2.0, Detail=6.0, Roughness=.55)
    nt.links.new(st.outputs["Vector"], n3.inputs["Vector"])
    ao = _node(nt, "ShaderNodeAmbientOcclusion", (-520, 420), Distance=.12 * scale ** -.5)
    ao.samples = 8
    geo = _node(nt, "ShaderNodeNewGeometry", (-520, 620))
    ramp1 = _node(nt, "ShaderNodeMapRange", (-300, 200), **{"From Min": .3, "From Max": .7,
                                                               "To Min": 1 - grime * .45, "To Max": 1.0})
    nt.links.new(n1.outputs["Fac"], ramp1.inputs["Value"])
    cav = _node(nt, "ShaderNodeMapRange", (-300, 420), **{"From Min": .2, "From Max": 1.0,
                                                            "To Min": 1 - grime * .7, "To Max": 1.0})
    nt.links.new(ao.outputs["AO"], cav.inputs["Value"])
    edg = _node(nt, "ShaderNodeMapRange", (-300, 620), **{"From Min": .52, "From Max": .6, "To Min": 0, "To Max": edge})
    nt.links.new(geo.outputs["Pointiness"], edg.inputs["Value"])
    strk = _node(nt, "ShaderNodeMapRange", (-300, -320), **{"From Min": .45, "From Max": .75,
                                                              "To Min": 1.0, "To Max": 1 - rust})
    nt.links.new(n3.outputs["Fac"], strk.inputs["Value"])
    m1 = _node(nt, "ShaderNodeMath", (-80, 300), operation="MULTIPLY")
    nt.links.new(ramp1.outputs["Result"], m1.inputs[0])
    nt.links.new(cav.outputs["Result"], m1.inputs[1])
    m2 = _node(nt, "ShaderNodeMath", (60, 300), operation="MULTIPLY")
    nt.links.new(m1.outputs[0], m2.inputs[0])
    nt.links.new(strk.outputs["Result"], m2.inputs[1])
    m3 = _node(nt, "ShaderNodeMath", (200, 300), operation="MULTIPLY_ADD")
    m3.inputs[1].default_value = base
    nt.links.new(m2.outputs[0], m3.inputs[0])
    nt.links.new(edg.outputs["Result"], m3.inputs[2])
    nt.links.new(m3.outputs[0], bs.inputs["Base Color"])
    rr = _node(nt, "ShaderNodeMapRange", (200, 60), **{"To Min": rough * .7, "To Max": min(rough * 1.3, 1)})
    nt.links.new(n2.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    bs.inputs["Metallic"].default_value = metallic
    bump = _node(nt, "ShaderNodeBump", (300, -200), Strength=.12, Distance=.002)
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def _emit(name, strength=10.0, color=(1, 1, 1)):
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (300, 0))
    em = _node(nt, "ShaderNodeEmission", (0, 0), Strength=strength)
    em.name = "EMIT"
    em.inputs["Color"].default_value = (*color, 1)
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def _glass(name, rough=0.0, ior=1.08, frost=False):
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (900, 0))
    bs = _node(nt, "ShaderNodeBsdfPrincipled", (600, 0))
    bs.inputs["Transmission Weight"].default_value = 1.0
    bs.inputs["IOR"].default_value = ior
    bs.inputs["Coat Weight"].default_value = .7
    bs.inputs["Coat IOR"].default_value = 1.5
    tc = _node(nt, "ShaderNodeTexCoord", (-700, 0))
    nz = _node(nt, "ShaderNodeTexNoise", (-450, 150), Scale=9.0, Detail=6.0, Roughness=.65)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    rr = _node(nt, "ShaderNodeMapRange", (-200, 150), **{"From Min": .5, "From Max": .75,
                                                          "To Min": rough + .02, "To Max": rough + (.22 if not frost else .35)})
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    sc = _node(nt, "ShaderNodeMapping", (-450, -100))
    sc.inputs["Scale"].default_value = (1.0, 1.0, 80.0)
    sc.inputs["Rotation"].default_value = (0.0, .5, 0.0)
    nt.links.new(tc.outputs["Object"], sc.inputs["Vector"])
    sn = _node(nt, "ShaderNodeTexNoise", (-250, -100), Scale=30.0, Detail=2.0)
    nt.links.new(sc.outputs["Vector"], sn.inputs["Vector"])
    cr = _node(nt, "ShaderNodeMapRange", (-50, -100), **{"From Min": .62, "From Max": .7, "To Min": .03, "To Max": .3})
    nt.links.new(sn.outputs["Fac"], cr.inputs["Value"])
    mx = _node(nt, "ShaderNodeMath", (150, -100), operation="MAXIMUM")
    nt.links.new(rr.outputs["Result"], mx.inputs[0])
    nt.links.new(cr.outputs["Result"], mx.inputs[1])
    nt.links.new(mx.outputs[0], bs.inputs["Coat Roughness"])
    vo = _node(nt, "ShaderNodeTexVoronoi", (-450, -350), Scale=40.0, Randomness=1.0)
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    sp = _node(nt, "ShaderNodeMapRange", (-250, -350), **{"From Min": .16, "From Max": .06, "To Min": 0.0, "To Max": 1.0})
    nt.links.new(vo.outputs["Distance"], sp.inputs["Value"])
    pick = _node(nt, "ShaderNodeMapRange", (-250, -550), **{"From Min": .55, "From Max": .6, "To Min": 0.0, "To Max": 1.0})
    sep = _node(nt, "ShaderNodeSeparateColor", (-350, -550))
    nt.links.new(vo.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs[0], pick.inputs["Value"])
    dm = _node(nt, "ShaderNodeMath", (-50, -400), operation="MULTIPLY")
    nt.links.new(sp.outputs["Result"], dm.inputs[0])
    nt.links.new(pick.outputs["Result"], dm.inputs[1])
    tint = _node(nt, "ShaderNodeMapRange", (150, -400), **{"To Min": .95, "To Max": .12})
    nt.links.new(dm.outputs[0], tint.inputs["Value"])
    nt.links.new(tint.outputs["Result"], bs.inputs["Base Color"])
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def _diffuser(name, radius, centre):
    m = bpy.data.materials.new(name)
    m.cycles.emission_sampling = "NONE"
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (900, 0))
    em = _node(nt, "ShaderNodeEmission", (650, 0), Strength=0.0)
    em.name = "EMIT"
    tc = _node(nt, "ShaderNodeTexCoord", (-900, 0))
    sub = _node(nt, "ShaderNodeVectorMath", (-700, 0), operation="SUBTRACT")
    sub.inputs[1].default_value = tuple(centre)
    nt.links.new(tc.outputs["Object"], sub.inputs[0])
    flat = _node(nt, "ShaderNodeVectorMath", (-550, 0), operation="MULTIPLY")
    flat.inputs[1].default_value = (1.0, 0.0, 1.0)
    nt.links.new(sub.outputs[0], flat.inputs[0])
    ln = _node(nt, "ShaderNodeVectorMath", (-400, 0), operation="LENGTH")
    nt.links.new(flat.outputs[0], ln.inputs[0])
    r = _node(nt, "ShaderNodeMath", (-250, 0), operation="DIVIDE")
    r.inputs[1].default_value = radius * .45
    nt.links.new(ln.outputs["Value"], r.inputs[0])
    r2 = _node(nt, "ShaderNodeMath", (-100, 0), operation="POWER")
    r2.inputs[1].default_value = 2.0
    nt.links.new(r.outputs[0], r2.inputs[0])
    ng = _node(nt, "ShaderNodeMath", (50, 0), operation="MULTIPLY")
    ng.inputs[1].default_value = -1.0
    nt.links.new(r2.outputs[0], ng.inputs[0])
    ex = _node(nt, "ShaderNodeMath", (200, 0), operation="EXPONENT")
    nt.links.new(ng.outputs[0], ex.inputs[0])
    prof = _node(nt, "ShaderNodeMath", (350, 0), operation="MULTIPLY_ADD")
    prof.inputs[1].default_value = .75
    prof.inputs[2].default_value = .25
    nt.links.new(ex.outputs[0], prof.inputs[0])
    rings = _node(nt, "ShaderNodeMath", (-100, -200), operation="MULTIPLY")
    rings.inputs[1].default_value = 2 * math.pi * 26 / radius
    nt.links.new(ln.outputs["Value"], rings.inputs[0])
    sn = _node(nt, "ShaderNodeMath", (50, -200), operation="SINE")
    nt.links.new(rings.outputs[0], sn.inputs[0])
    rk = _node(nt, "ShaderNodeMath", (200, -200), operation="MULTIPLY_ADD")
    rk.inputs[1].default_value = .07
    rk.inputs[2].default_value = 1.0
    nt.links.new(sn.outputs[0], rk.inputs[0])
    mo = _node(nt, "ShaderNodeTexNoise", (-100, -400), Scale=6.0 / radius, Detail=4.0)
    nt.links.new(tc.outputs["Object"], mo.inputs["Vector"])
    mk = _node(nt, "ShaderNodeMapRange", (200, -400), **{"To Min": .92, "To Max": 1.08})
    nt.links.new(mo.outputs["Fac"], mk.inputs["Value"])
    a = _node(nt, "ShaderNodeMath", (450, -100), operation="MULTIPLY")
    nt.links.new(prof.outputs[0], a.inputs[0])
    nt.links.new(rk.outputs[0], a.inputs[1])
    b = _node(nt, "ShaderNodeMath", (550, -200), operation="MULTIPLY")
    nt.links.new(a.outputs[0], b.inputs[0])
    nt.links.new(mk.outputs["Result"], b.inputs[1])
    nt.links.new(b.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def _matte(name, v=.02, rough=.9):
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (300, 0))
    bs = _node(nt, "ShaderNodeBsdfPrincipled", (0, 0))
    bs.inputs["Base Color"].default_value = (v, v, v, 1)
    bs.inputs["Roughness"].default_value = rough
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


_CC0 = {"iron": "cast_iron_painted", "iron_dark": "cast_iron", "plate": "riveted_plate_rust",
        "tread": "steel_checker_plate", "brass": "brass_worn"}


def materials(prefix="ST"):
    key_ = prefix + "_iron"
    if key_ in bpy.data.materials:
        return {k: bpy.data.materials[prefix + "_" + k] for k in
                ("iron", "iron_dark", "plate", "brass", "steel", "rubber", "glass", "black", "chain", "tread")}
    na = _try_na()
    M = {}
    for k, args in (("iron", (.16, .55, .55, .55, 1.0, .22, .25)), ("iron_dark", (.07, .6, .5, .7, 1.0, .18, .3)),
                    ("plate", (.12, .5, .6, .6, .8, .2, .45)), ("brass", (.30, .32, 1.0, .35, 1.4, .18, .2)),
                    ("steel", (.42, .22, 1.0, .25, 1.6, .15, .05)), ("chain", (.25, .35, 1.0, .5, 3.0, .2, .2)),
                    ("tread", (.18, .45, .8, .7, 1.0, .3, .2))):
        cc = _CC0.get(k)
        mat = None
        if na is not None and cc:
            try:
                mat = na.material(cc, res="2k", displacement=False)
                mat = mat.copy()
            except Exception as e:
                print(f"station_kit: noise_assets.material({cc}) unavailable: {e}")
                mat = None
        if mat is None:
            mat = _metal(prefix + "_" + k, *args)
        mat.name = prefix + "_" + k
        M[k] = mat
    M["rubber"] = _matte(prefix + "_rubber", .025, .55)
    M["rubber"].name = prefix + "_rubber"
    M["glass"] = _glass(prefix + "_glass", .0)
    M["black"] = _matte(prefix + "_black", .008, 1.0)
    return M


class MB:

    def __init__(self):
        self.bm = bmesh.new()
        self.mat_index = 0

    def _tag(self, geom):
        for f in [g for g in geom if isinstance(g, bmesh.types.BMFace)]:
            f.material_index = self.mat_index
        return geom

    def box(self, c, half, m=None, bevel=0.0, seg=2):
        bm = self.bm
        r = bmesh.ops.create_cube(bm, size=1.0)
        verts = r["verts"]
        bmesh.ops.scale(bm, vec=Vector(half) * 2, verts=verts)
        if bevel > 0:
            edges = list({e for v in verts for e in v.link_edges})
            w = min(bevel, min(half) * .45)
            res = bmesh.ops.bevel(bm, geom=edges, offset=w, segments=seg, profile=.5, affect="EDGES",
                                  clamp_overlap=True)
            verts = self._connected([v for v in res["verts"] if v.is_valid] + [v for v in verts if v.is_valid])
        if m is not None:
            bmesh.ops.transform(bm, matrix=Matrix(m).to_4x4(), verts=verts)
        bmesh.ops.translate(bm, vec=Vector(c), verts=verts)
        self._tag({f for v in verts for f in v.link_faces})
        return verts

    def _connected(self, seed):
        seen, stack = set(seed), list(seed)
        while stack:
            v = stack.pop()
            for e in v.link_edges:
                o = e.other_vert(v)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
        return list(seen)

    def cyl(self, p0, p1, r0, r1=None, seg=24, cap=True, bevel=0.0):
        bm = self.bm
        r1 = r0 if r1 is None else r1
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        L = d.length
        res = bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r0, radius2=r1, depth=L)
        verts = res["verts"]
        bm.normal_update()
        if bevel > 0 and cap:
            rim = [e for e in {e for v in verts for e in v.link_edges} if len(e.link_faces) == 2 and
                   abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < .3]
            if rim:
                res = bmesh.ops.bevel(bm, geom=rim, offset=min(bevel, r0 * .3, L * .3), segments=2, profile=.5,
                                      affect="EDGES", clamp_overlap=True)
                verts = [v for v in res["verts"] if v.is_valid] + [v for v in verts if v.is_valid]
            verts = self._connected([v for v in verts if v.is_valid])
        rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=rot, verts=verts)
        bmesh.ops.translate(bm, vec=(p0 + p1) / 2, verts=verts)
        self._tag({f for v in verts for f in v.link_faces})
        for f in {f for v in verts for f in v.link_faces}:
            if abs(f.normal.dot(d.normalized())) < .5:
                f.smooth = True
        return verts

    def tube(self, c, axis, r_in, r_out, a, b, seg=64):
        bm = self.bm
        ax = Vector(axis).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(ax).to_matrix()
        rings = []
        for z, r in ((a, r_out), (b, r_out), (b, r_in), (a, r_in)):
            ring = []
            for i in range(seg):
                t = 2 * math.pi * i / seg
                ring.append(bm.verts.new(Vector(c) + rot @ Vector((r * math.cos(t), r * math.sin(t), z))))
            rings.append(ring)
        faces = []
        for k in range(4):
            r0, r1 = rings[k], rings[(k + 1) % 4]
            for i in range(seg):
                j = (i + 1) % seg
                f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
                f.smooth = k in (0, 2)
                faces.append(f)
        self._tag(faces)
        return [v for r in rings for v in r]

    def torus(self, c, axis, R, r, seg=64, rseg=12):
        bm = self.bm
        ax = Vector(axis).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(ax).to_matrix()
        grid = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            ring = []
            for j in range(rseg):
                s = 2 * math.pi * j / rseg
                p = Vector(((R + r * math.cos(s)) * math.cos(t), (R + r * math.cos(s)) * math.sin(t), r * math.sin(s)))
                ring.append(bm.verts.new(Vector(c) + rot @ p))
            grid.append(ring)
        faces = []
        for i in range(seg):
            for j in range(rseg):
                f = bm.faces.new((grid[i][j], grid[(i + 1) % seg][j], grid[(i + 1) % seg][(j + 1) % rseg],
                                  grid[i][(j + 1) % rseg]))
                f.smooth = True
                faces.append(f)
        self._tag(faces)

    def sphere(self, c, r, seg=16, rings=8, scale=(1, 1, 1)):
        bm = self.bm
        res = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
        verts = res["verts"]
        bmesh.ops.scale(bm, vec=Vector(scale), verts=verts)
        bmesh.ops.translate(bm, vec=Vector(c), verts=verts)
        for f in {f for v in verts for f in v.link_faces}:
            f.smooth = True
        self._tag({f for v in verts for f in v.link_faces})
        return verts

    def rivet(self, c, n, r, seg=10):
        bm = self.bm
        n = Vector(n).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(n).to_matrix()
        verts, rings = [], []
        prof = ((1.0, 0.0), (.96, .28), (.8, .55), (.5, .78), (0.0, .85))
        for k, (rr, hh) in enumerate(prof[:-1]):
            ring = [bm.verts.new(Vector(c) + rot @ Vector((r * rr * math.cos(2 * math.pi * i / seg),
                                                               r * rr * math.sin(2 * math.pi * i / seg),
                                                               r * hh - r * .15))) for i in range(seg)]
            rings.append(ring)
        top = bm.verts.new(Vector(c) + rot @ Vector((0, 0, r * prof[-1][1] - r * .15)))
        faces = []
        for a, b in zip(rings, rings[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
        for i in range(seg):
            faces.append(bm.faces.new((rings[-1][i], rings[-1][(i + 1) % seg], top)))
        for f in faces:
            f.smooth = True
        self._tag(faces)

    def rivet_line(self, p0, p1, n, pitch, r, seg=8):
        p0, p1 = Vector(p0), Vector(p1)
        L = (p1 - p0).length
        k = max(1, int(L / pitch))
        for i in range(k + 1):
            self.rivet(p0.lerp(p1, i / k), n, r, seg)

    def hexbolt(self, c, n, r, h):
        n = Vector(n).normalized()
        self.cyl(Vector(c) - n * .002, Vector(c) + n * h * .25, r * 1.5, seg=16)
        self.cyl(Vector(c) + n * h * .25, Vector(c) + n * h, r, seg=6, bevel=r * .15)
        self.cyl(Vector(c) + n * h, Vector(c) + n * h * 1.45, r * .55, seg=10)

    def to_object(self, name, coll, mats, parent=None, sharp=math.radians(38)):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in mats:
            me.materials.append(m)
        try:
            me.set_sharp_from_angle(angle=sharp)
        except AttributeError:
            pass
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        if parent is not None:
            ob.parent = parent
        return ob


def empty(name, coll, loc=(0, 0, 0), parent=None, kind="PLAIN_AXES", size=.3):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = kind
    ob.empty_display_size = size
    ob.location = loc
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


IRIS_N = 9


def _blade_outline(R=1.0, n=28):
    piv = Vector((R * .97, 0.0))
    pts_out, pts_in = [], []
    for i in range(n + 1):
        t = i / n
        a = -.25 + 1.55 * t
        ro = R * (1.0 - .02 * t)
        ri = R * (.5 + .38 * t + .1 * math.sin(math.pi * t))
        w = .5 + .5 * math.sin(math.pi * min(t * 1.2, 1))
        rin = ro - (ro - ri) * w
        pts_out.append(Vector((ro * math.cos(a), ro * math.sin(a))))
        pts_in.append(Vector((rin * math.cos(a), rin * math.sin(a))))
    return piv, pts_out, pts_in


def _rot2(p, piv, ang):
    c, s = math.cos(ang), math.sin(ang)
    d = p - piv
    return piv + Vector((c * d.x - s * d.y, s * d.x + c * d.y))


def iris_table(R=1.0):
    piv, po, pi = _blade_outline(R)
    tab = []
    for k in range(0, 91):
        ang = math.radians(k)
        rmin = min(_rot2(p, piv, ang).length for p in pi)
        tab.append((ang, rmin / R))
    return tab


def iris_angle_for(aperture, tab=None):
    tab = tab or _IRIS_TAB
    target = .06 + .86 * clamp(aperture, 0, 1.15)
    best = min(tab, key=lambda t: abs(t[1] - target))
    return best[0]


_IRIS_TAB = None


def build_station(coll, origin, scale=1.0, lod=0, mirror=False, name="ST", hero=False, panel=None):
    global _IRIS_TAB
    if _IRIS_TAB is None:
        _IRIS_TAB = iris_table()
    M = materials()
    s = scale
    root = empty(name, coll, origin, kind="ARROWS", size=.5)
    if mirror:
        root.scale.x = -1
    seg = 96 if lod == 0 else 48 if lod == 1 else 24
    U = S

    lensroot = empty(name + "_lensroot", coll, (0, 0, LIFT * S), root)
    lensroot.scale = (s, s, s)

    def L(x, y, z):
        return Vector((-x * U, z * U, y * U))

    C = L(0, 5.2, 0)
    Y = Vector((0, 1, 0))
    mb = MB()
    mb.mat_index = 0
    mb.tube(C, Y, .94 * U, 1.22 * U, -.28 * U, .48 * U, seg)
    mb.tube(C, Y, 1.0 * U, 1.30 * U, -.28 * U, -.2 * U, seg)
    mb.tube(C, Y, 1.0 * U, 1.28 * U, .4 * U, .48 * U, seg)
    for k in range(3):
        y = (-.08 + .16 * k) * U
        mb.tube(C, Y, 1.2 * U, 1.255 * U, y - .025 * U, y + .025 * U, seg)
    mb.mat_index = 1
    mb.torus(C + Y * (-.3 * U), Y, 1.05 * U, .1 * U, seg, 16 if lod == 0 else 8)
    mb.mat_index = 0
    if lod < 2:
        for i in range(24):
            a = 2 * math.pi * (i + .5) / 24
            p = C + Vector((1.2 * U * math.cos(a), -.29 * U, 1.2 * U * math.sin(a)))
            mb.hexbolt(p, (0, -1, 0), .035 * U, .08 * U)
        for i in range(16):
            a = 2 * math.pi * i / 16
            d = Vector((math.cos(a), 0, math.sin(a)))
            m = Matrix((d, Y, d.cross(Y))).transposed()
            mb.box(C + d * 1.1 * U + Y * .6 * U, (.2 * U, .12 * U, .018 * U), m, bevel=.004)
    mb.cyl(C + Y * .43 * U, C + Y * 1.07 * U, .78 * U, seg=seg // 2, bevel=.01)
    mb.cyl(C + Y * .95 * U, C + Y * 1.35 * U, .42 * U, seg=seg // 2, bevel=.01)
    mb.tube(C, Y, .76 * U, .84 * U, .43 * U, .5 * U, seg // 2)
    if lod < 2:
        for i in range(20):
            a = 2 * math.pi * i / 20
            d = Vector((math.cos(a), 0, math.sin(a)))
            m = Matrix((d, Y, d.cross(Y))).transposed()
            mb.box(C + d * .86 * U + Y * .78 * U, (.08 * U, .24 * U, .012 * U), m, bevel=.003)
        for i in range(12):
            a = 2 * math.pi * i / 12
            mb.hexbolt(C + Vector((.34 * U * math.cos(a), 1.35 * U, .34 * U * math.sin(a))), Y, .025 * U, .05 * U)
    mb.cyl(C + Vector((0, 1.15 * U, .4 * U)), C + Vector((0, 1.15 * U, 1.9 * U)), .07 * U, seg=16)
    for sx in (-1, 1):
        mb.cyl(C + Vector((sx * 1.19 * U, .05 * U, 0)), C + Vector((sx * 1.35 * U, .05 * U, 0)), .2 * U, seg=32,
               bevel=.01)
        mb.box(C + Vector((sx * 1.38 * U, .05 * U, .75 * U)), (.07 * U, .16 * U, .85 * U), bevel=.008)
        mb.cyl(C + Vector((sx * 1.3 * U, .05 * U, 0)), C + Vector((sx * 1.47 * U, .05 * U, 0)), .09 * U, seg=6)
        if lod == 0:
            for k in range(7):
                mb.rivet(C + Vector((sx * 1.455 * U, (-.05 + .1 * (k % 2)) * U, (.15 + .2 * k) * U)),
                         (sx, 0, 0), .022 * U)
        mb.box(C + Vector((sx * 1.2 * U, .05 * U, 1.5 * U)), (.18 * U, .02 * U, .1 * U), bevel=.003)
    mb.box(C + Vector((0, .05 * U, 1.62 * U)), (1.45 * U, .18 * U, .12 * U), bevel=.01)
    if lod == 0:
        mb.rivet_line(C + Vector((-1.35 * U, -.135 * U, 1.66 * U)), C + Vector((1.35 * U, -.135 * U, 1.66 * U)),
                      (0, -1, 0), .12 * U, .02 * U)
        mb.rivet_line(C + Vector((-1.35 * U, -.135 * U, 1.58 * U)), C + Vector((1.35 * U, -.135 * U, 1.58 * U)),
                      (0, -1, 0), .12 * U, .02 * U)
    k1, k2, k3 = L(0, 1.75 + 5.2, .05), L(.75, 2.6 + 5.2, .35), L(.25, 3.7 + 5.2, .2)
    for a, b, r in ((k1, k2, .12), (k2, k3, .11)):
        d = (b - a).normalized()
        side = d.cross(Y).normalized()
        for sg in (-1, 1):
            m = Matrix((d, side, d.cross(side))).transposed()
            mb.box((a + b) / 2 + Y * sg * .09 * U, ((b - a).length / 2, r * U, .025 * U),
                   Matrix((d, d.cross(Y).normalized(), Y)).transposed(), bevel=.006)
    for k, rr in ((k1, .16), (k2, .2), (k3, .18)):
        mb.cyl(k - Y * .15 * U, k + Y * .15 * U, rr * U, seg=32, bevel=.008)
        mb.cyl(k - Y * .2 * U, k + Y * .2 * U, .06 * U, seg=12)
    mb.cyl(k2 - Y * .1 * U, k2 + Y * .1 * U, .26 * U, seg=32, bevel=.01)
    bc = L(.25, 0, .2)
    mb.mat_index = 2
    mb.cyl(bc + Vector((0, 0, (4.0 + 5.2) * U)), bc + Vector((0, 0, (7.2 + 5.2) * U)), .3 * U, seg=40, bevel=.01)
    for k in range(6):
        z = (4.2 + .55 * k + 5.2) * U
        mb.cyl(bc + Vector((0, 0, z - .045 * U)), bc + Vector((0, 0, z + .045 * U)), .36 * U, seg=40, bevel=.006)
        if lod == 0:
            for i in range(12):
                a = 2 * math.pi * i / 12
                mb.hexbolt(bc + Vector((.33 * U * math.cos(a), .33 * U * math.sin(a), z + .045 * U)), (0, 0, 1),
                           .014 * U, .03 * U)
    mb.mat_index = 3
    mb.cyl(bc + Vector((0, 0, (3.65 + 5.2) * U)), bc + Vector((0, 0, (4.25 + 5.2) * U)), .11 * U, seg=24)
    mb.mat_index = 0
    for sg in (-1, 1):
        mb.cyl(bc + Vector((sg * .28 * U, 0, (6.9 + 5.2) * U)), bc + Vector((sg * .42 * U, 0, (6.9 + 5.2) * U)),
               .06 * U, seg=12)
    cy = (GIRY - .1) * U
    mb.box(Vector((0, .2 * U, cy)), (2.2 * U, .2 * U, .025 * U * 2), bevel=.004)
    mb.box(Vector((0, .2 * U, cy - .2 * U)), (2.2 * U, .2 * U, .05 * U), bevel=.004)
    mb.box(Vector((0, .2 * U, cy + .2 * U)), (2.2 * U, .2 * U, .05 * U), bevel=.004)
    mb.box(Vector((0, .2 * U, cy)), (2.2 * U, .025 * U, .2 * U), bevel=.003)
    if lod == 0:
        for sg in (-1, 1):
            mb.rivet_line(Vector((-2.1 * U, (.2 + sg * .2) * U, cy + .255 * U)),
                          Vector((2.1 * U, (.2 + sg * .2) * U, cy + .255 * U)), (0, 0, 1), .14 * U, .02 * U)
    if s < .99:
        top = (GIRY * S - LIFT * S) / s
        for sx in (-1.9, 1.9):
            mb.cyl(Vector((sx * U, .2 * U, cy + .25 * U)), Vector((sx * U, .2 * U, top)), .045 * U, seg=12)
            mb.cyl(Vector((sx * U, .2 * U, cy + .25 * U)), Vector((sx * U, .2 * U, cy + .5 * U)), .09 * U, seg=6)
    lens_ob = mb.to_object(name + "_lens", coll, [M["iron_dark"], M["brass"], M["plate"], M["steel"]], lensroot)

    if lod < 2:
        for sg in (1, -1):
            cu = bpy.data.curves.new(name + f"_hose{sg}", "CURVE")
            cu.dimensions = "3D"
            cu.bevel_depth = .07 * U
            cu.bevel_resolution = 4
            sp = cu.splines.new("BEZIER")
            pts = []
            for i in range(7):
                t = i / 6
                x = .25 + sg * (.38 + .9 * math.sin(t * math.pi) * (1 + .3 * sg))
                z = .2 - .35 * math.sin(t * math.pi)
                pts.append(L(x, 5.0 + 5.2 + 2.8 * t, z))
            sp.bezier_points.add(len(pts) - 1)
            for bp, p in zip(sp.bezier_points, pts):
                bp.co = p
                bp.handle_left_type = bp.handle_right_type = "AUTO"
            hob = bpy.data.objects.new(name + f"_hose{sg}", cu)
            cu.materials.append(M["rubber"])
            coll.objects.link(hob)
            hob.parent = lensroot

    gm = MB()
    R, cz, rr = 2.45 * U, 2.2 * U, .98 * U
    th_max = math.asin(rr / R)
    nr, ns = 18, seg
    verts = []
    bm = gm.bm
    apex = bm.verts.new(C + Vector((0, cz - R, 0)))
    rings = []
    for i in range(1, nr + 1):
        th = th_max * i / nr
        ring = []
        for j in range(ns):
            a = 2 * math.pi * j / ns
            ring.append(bm.verts.new(C + Vector((R * math.sin(th) * math.cos(a), cz - R * math.cos(th),
                                                 R * math.sin(th) * math.sin(a)))))
        rings.append(ring)
    back = [bm.verts.new(C + Vector((rr * math.cos(2 * math.pi * j / ns), 0, rr * math.sin(2 * math.pi * j / ns))))
            for j in range(ns)]
    for j in range(ns):
        bm.faces.new((apex, rings[0][(j + 1) % ns], rings[0][j])).smooth = True
    for a, b in zip(rings, rings[1:]):
        for j in range(ns):
            bm.faces.new((a[j], a[(j + 1) % ns], b[(j + 1) % ns], b[j])).smooth = True
    for j in range(ns):
        bm.faces.new((rings[-1][j], rings[-1][(j + 1) % ns], back[(j + 1) % ns], back[j]))
    bm.faces.new(back)
    glass_ob = gm.to_object(name + "_glass", coll, [M["glass"]], lensroot, sharp=math.radians(60))

    ir = MB()
    ir.tube(C + Y * .04 * U, Y, .9 * U, .98 * U, -.03 * U, .1 * U, seg)
    ring_ob = ir.to_object(name + "_irisring", coll, [M["iron_dark"]], lensroot)
    blades = []
    piv2, po, pi = _blade_outline(.94 * U)
    for i in range(IRIS_N):
        a0 = 2 * math.pi * i / IRIS_N
        y = (.03 + .006 * i) * U
        pv = empty(name + f"_iris{i}", coll, C + Vector((piv2.x * math.cos(a0), y, piv2.x * math.sin(a0))),
                   lensroot, size=.05)
        pv.rotation_mode = "XYZ"
        bmb = MB()
        bb = bmb.bm
        top, bot = [], []
        for p in po + list(reversed(pi)):
            q = p - piv2
            rx = q.x * math.cos(a0) - q.y * math.sin(a0)
            rz = q.x * math.sin(a0) + q.y * math.cos(a0)
            top.append(bb.verts.new((rx, -.006 * U, rz)))
            bot.append(bb.verts.new((rx, .006 * U, rz)))
        ft = bb.faces.new(top)
        fb = bb.faces.new(list(reversed(bot)))
        n = len(top)
        for k in range(n):
            bb.faces.new((top[k], bot[k], bot[(k + 1) % n], top[(k + 1) % n]))
        bob = bmb.to_object(name + f"_blade{i}", coll, [M["steel"]], pv)
        bob.rotation_mode = "XYZ"
        blades.append(pv)

    sil_root = empty(name + "_silroot", coll, C + Y * .16 * U, lensroot, size=.2)
    dm = MB()
    dm.cyl(C + Y * .3 * U, C + Y * .33 * U, .95 * U, seg=seg)
    diff_mat = _diffuser(name + "_diffuser", .95 * U, C)
    diff_ob = dm.to_object(name + "_diffuser", coll, [diff_mat], lensroot)
    beam = None
    if lod == 0:
        ld = bpy.data.lights.new(name + "_lensbeam", "SPOT")
        ld.energy = 0.0
        ld.shadow_soft_size = .42 * U
        ld.spot_size = math.radians(34)
        ld.spot_blend = .35
        ld.use_soft_falloff = False
        beam = bpy.data.objects.new(name + "_lensbeam", ld)
        coll.objects.link(beam)
        beam.parent = lensroot
        beam.location = C + Vector((0, -.1 * U, -1.0 * U))
        beam.rotation_euler = (0, 0, 0)

    def Q(qx, qy, qz):
        return Vector((qx * U, qz * U, qy * U))

    PX, PY = -1.25, 3.0
    sm = MB()
    sm.mat_index = 0
    for sz in (-1, 1):
        sm.box(Q(PX, PY / 2, sz * .1), (.11 * U, .015 * U, PY / 2 * U), bevel=.003)
    sm.box(Q(PX, PY / 2, 0), (.012 * U, .1 * U, PY / 2 * U), bevel=.002)
    sm.box(Q(PX, .04, 0), (.24 * U, .24 * U, .04 * U), bevel=.006)
    sm.box(Q(PX, 2.2, 0), (.11 * U, .13 * U, .02 * U), bevel=.003)
    for bx in (-.18, .18):
        for bz in (-.18, .18):
            sm.hexbolt(Q(PX + bx, .08, bz), (0, 0, 1), .018 * U, .045 * U)
    if lod == 0:
        for sz in (-1, 1):
            for col in (-.06, .06):
                sm.rivet_line(Q(PX + col, .2, sz * .118), Q(PX + col, PY - .25, sz * .118), (0, sz, 0), .11 * U,
                              .016 * U)
    sm.box(Q(PX, PY - .05, 0), (.14 * U, .16 * U, .1 * U), bevel=.008)
    sm.cyl(Q(PX, PY, -.17), Q(PX, PY, .17), .13 * U, seg=32, bevel=.006)
    sm.cyl(Q(PX, PY + .25, -.13), Q(PX, PY + .25, .13), .07 * U, seg=24, bevel=.004)
    sm.box(Q(PX - .2, 2.0, 0), (.2 * U, .05 * U, .09 * U), bevel=.004)
    sm.cyl(Q(PX - .38, 2.0, -.1), Q(PX - .38, 2.0, .1), .05 * U, seg=16)
    post_ob = sm.to_object(name + "_stamppost", coll, [M["iron"], M["steel"]], root)

    arm_piv = empty(name + "_armpivot", coll, Q(PX, PY, 0), root, size=.2)
    arm_piv.rotation_mode = "XYZ"
    ARM = 1.3
    am = MB()
    for sz in (-1, 1):
        am.box(Vector((ARM / 2 * U, sz * .06 * U, 0)), (ARM / 2 * U + .05 * U, .015 * U, .075 * U), bevel=.004)
        if lod == 0:
            am.rivet_line(Vector((.05 * U, sz * .076 * U, .04 * U)), Vector(((ARM - .05) * U, sz * .076 * U, .04 * U)),
                          (0, sz, 0), .1 * U, .012 * U)
            am.rivet_line(Vector((.05 * U, sz * .076 * U, -.04 * U)), Vector(((ARM - .05) * U, sz * .076 * U, -.04 * U)),
                          (0, sz, 0), .1 * U, .012 * U)
    for x in (.0, .35, .7, 1.0):
        am.box(Vector((x * U + .05 * U, 0, 0)), (.02 * U, .045 * U, .06 * U))
    am.cyl(Vector((ARM * U, -.12 * U, 0)), Vector((ARM * U, .12 * U, 0)), .07 * U, seg=24, bevel=.004)
    arm_ob = am.to_object(name + "_arm", coll, [M["iron"]], arm_piv)
    pist_at = empty(name + "_pistonat", coll, (.55 * U, 0, -.08 * U), arm_piv, size=.05)
    link_piv = empty(name + "_linkpivot", coll, Q(PX, PY + .25, 0), root, size=.1)
    link_piv.rotation_mode = "XYZ"
    lm = MB()
    lm.box(Vector((ARM / 2 * U, 0, 0)), (ARM / 2 * U, .012 * U, .03 * U), bevel=.003)
    lm.cyl(Vector((ARM * U, -.05 * U, 0)), Vector((ARM * U, .05 * U, 0)), .04 * U, seg=16)
    link_ob = lm.to_object(name + "_link", coll, [M["iron"]], link_piv)
    die = empty(name + "_die", coll, Q(PX + ARM, PY, 0), root, size=.2)
    dmb = MB()
    dmb.box(Vector((0, 0, .125 * U)), (.04 * U, .1 * U, .16 * U), bevel=.004)
    dmb.cyl(Vector((0, -.12 * U, 0)), Vector((0, .12 * U, 0)), .05 * U, seg=16)
    dmb.cyl(Vector((0, -.08 * U, .25 * U)), Vector((0, .08 * U, .25 * U)), .04 * U, seg=16)
    dmb.box(Vector((0, 0, -.18 * U)), (.3 * U, .27 * U, .1 * U), bevel=.012)
    dmb.box(Vector((0, 0, -.31 * U)), (.24 * U, .21 * U, .03 * U), bevel=.006)
    for sx in (-1, 1):
        dmb.box(Vector((sx * .2 * U, 0, -.03 * U)), (.015 * U, .2 * U, .06 * U), bevel=.002)
    if lod == 0:
        for sx in (-.22, -.11, 0, .11, .22):
            for sy in (-1, 1):
                dmb.rivet(Vector((sx * U, sy * .2 * U, -.08 * U)), (0, 0, 1), .018 * U)
        for sy in (-1, 1):
            for sx in (-.25, -.15, -.05, .05, .15, .25):
                dmb.rivet(Vector((sx * U, sy * .271 * U, -.18 * U)), (0, sy, 0), .016 * U)
    die_ob = dmb.to_object(name + "_dieslab", coll, [M["iron_dark"]], die)
    DIE_DROP = .25
    pfoot = empty(name + "_pistonfoot", coll, Q(PX - .38, 2.0, 0), root, size=.05)
    pb = MB()
    pb.cyl(Vector((0, 0, 0)), Vector((0, 0, .5 * U)), .055 * U, seg=20, bevel=.004)
    pb.cyl(Vector((0, 0, .5 * U)), Vector((0, 0, .54 * U)), .07 * U, seg=20)
    pbar = pb.to_object(name + "_pistonbarrel", coll, [M["plate"]], pfoot)
    dt = pfoot.constraints.new("DAMPED_TRACK")
    dt.target = pist_at
    dt.track_axis = "TRACK_Z"
    pr = MB()
    pr.cyl(Vector((0, 0, 0)), Vector((0, 0, 1.0)), .025 * U, seg=16)
    rod = pr.to_object(name + "_pistonrod", coll, [M["steel"]], pfoot)
    st_c = rod.constraints.new("STRETCH_TO")
    st_c.target = pist_at
    st_c.rest_length = 1.0
    st_c.volume = "NO_VOLUME"

    flash = None
    if lod == 0:
        fl = bpy.data.lights.new(name + "_flash", "POINT")
        fl.energy = 0.0
        fl.shadow_soft_size = .3
        flash = bpy.data.objects.new(name + "_flash", fl)
        coll.objects.link(flash)
        flash.parent = root
        flash.location = Q(0, 2.45, -.4)
        flash.visible_volume_scatter = False
    sparks = None
    if lod == 0:
        sparks = _sparks(name + "_sparks", coll, root, Vector((0, 0, 4.1)))

    lp = Q(0, 3.0, .62)
    wm = MB()
    wm.mat_index = 0
    nsg = 40 if lod == 0 else 20
    wm.cyl(lp + Vector((0, 0, .02 * U)), lp + Vector((0, 0, .1 * U)), .07 * U, .05 * U, seg=nsg, bevel=.003)
    wm.tube(lp, Vector((0, 0, 1)), .07 * U, .085 * U, -.0, .02 * U, nsg)
    sh = wm.bm
    rings = []
    for k, (r, z) in enumerate(((.075, .01), (.2, -.16), (.215, -.17))):
        rings.append([sh.verts.new(lp + Vector((r * U * math.cos(2 * math.pi * i / nsg),
                                                 r * U * math.sin(2 * math.pi * i / nsg), z * U))) for i in range(nsg)])
    for a, b in zip(rings, rings[1:]):
        for i in range(nsg):
            f = sh.faces.new((a[i], a[(i + 1) % nsg], b[(i + 1) % nsg], b[i]))
            f.smooth = True
    wm.cyl(lp + Vector((0, 0, .1 * U)), Q(0, 5.0, .62), .006 * U, seg=8)
    wm.mat_index = 1
    wm.sphere(lp + Vector((0, 0, -.05 * U)), .035 * U, seg=16, rings=8)
    lamp_body = wm.to_object(name + "_lamp", coll, [M["iron"], M["steel"]], root)
    bulb_mat = _emit(name + "_bulb", LIGHT["bulb"], (1, 1, 1))
    bm2 = MB()
    bm2.sphere(lp + Vector((0, 0, -.075 * U)), .045 * U, seg=20, rings=10)
    bulb = bm2.to_object(name + "_bulb", coll, [bulb_mat], root)
    sl = bpy.data.lights.new(name + "_lampspot", "SPOT")
    sl.energy = LIGHT["lamp"]
    sl.shadow_soft_size = .05
    sl.spot_size = math.radians(64)
    sl.spot_blend = .25
    lspot = bpy.data.objects.new(name + "_lampspot", sl)
    coll.objects.link(lspot)
    lspot.parent = root
    lspot.location = lp + Vector((0, 0, -.1 * U))
    lspot.rotation_euler = (math.atan2(-.42, 1.0), 0, 0)

    if lod == 0:
        _details(name, coll, root, lensroot, Q, L, C, M, bulb_mat)

    panel_ob = panel_mat = None
    if hero or panel:
        panel_ob, panel_mat = _panel(name, coll, root, Q, M, lod)

    h = dict(name=name, root=root, lensroot=lensroot, lens=lens_ob, glass=glass_ob, blades=blades, sil_root=sil_root,
             sil={}, diffuser=diff_mat, beam=beam, arm=arm_piv, link=link_piv, die=die, die_ob=die_ob,
             ARM=ARM, PX=PX, PY=PY, DIE_DROP=DIE_DROP, flash=flash, bulb=bulb_mat, lampspot=lspot,
             panel=panel_ob, panel_frame=bpy.data.objects.get(name + "_panelframe") if panel_ob else None,
             panel_mat=panel_mat, scale=s, contact=None, sparks=sparks,
             vent=Q(-1.25 + .05, 3.45, .25), strike=Q(0, 2.6, 0))
    return h


def _gauge(mb, c, n, r, needle_ang, M_idx=(1, 0, 3)):
    n = Vector(n).normalized()
    rot = Vector((0, 0, 1)).rotation_difference(n).to_matrix()
    mb.mat_index = M_idx[0]
    mb.torus(c + n * r * .12, n, r, r * .12, 32, 8)
    mb.mat_index = M_idx[1]
    mb.cyl(c - n * r * .25, c + n * r * .05, r * 1.02, seg=32)
    for k in range(12):
        a = -2.4 + 4.8 * k / 11
        d = rot @ Vector((math.cos(a), math.sin(a), 0))
        mb.box(c + n * r * .07 + d * r * .78, (r * .1, r * .012, r * .02), Matrix((d, n.cross(d), n)).transposed())
    mb.mat_index = M_idx[2]
    d = rot @ Vector((math.cos(needle_ang), math.sin(needle_ang), 0))
    mb.box(c + n * r * .1 + d * r * .3, (r * .4, r * .03, r * .015), Matrix((d, n.cross(d), n)).transposed())
    mb.cyl(c + n * r * .05, c + n * r * .14, r * .08, seg=12)


def _details(name, coll, root, lensroot, Q, L, C, M, pilot=None):
    U = S
    Y = Vector((0, 1, 0))
    mb = MB()
    for zz, ang in ((.45, .4), (.85, -.9), (1.25, 1.8)):
        _gauge(mb, C + Vector((1.47 * U + .01, -.05 * U, zz * U)), (1, 0, 0), .09 * U, ang)
    mb.mat_index = 0
    for k in range(5):
        off = Vector(((k - 2) * .035 * U, 0, 0))
        mb.cyl(C + Vector((0, 1.2 * U, .6 * U)) + off, C + Vector((0, 1.2 * U, 2.6 * U)) + off, .014 * U, seg=8)
    for z in (.8, 1.2, 1.6, 2.0, 2.4):
        mb.box(C + Vector((0, 1.2 * U, z * U)), (.11 * U, .03 * U, .012 * U), bevel=.002)
    pul = C + Vector((-1.9 * U, .2 * U, 2.6 * U))
    mb.mat_index = 1
    mb.cyl(pul - Y * .04 * U, pul + Y * .04 * U, .16 * U, seg=32, bevel=.004)
    mb.mat_index = 0
    mb.tube(pul, Y, .02 * U, .17 * U, -.05 * U, .05 * U, 32)
    mb.box(pul + Vector((0, 0, .2 * U)), (.03 * U, .06 * U, .2 * U), bevel=.003)
    cw = pul + Vector((-.16 * U, 0, -1.6 * U))
    mb.box(cw, (.12 * U, .12 * U, .22 * U), bevel=.01)
    for z in (-.15, 0, .15):
        mb.box(cw + Vector((0, 0, z * U)), (.125 * U, .125 * U, .012 * U))
    lnk = .05 * U
    zc, k = pul.z - .02 * U, 0
    mb.mat_index = 2
    while zc > cw.z + .22 * U:
        mb.torus(Vector((cw.x, cw.y, zc)), (1, 0, 0) if k % 2 else (0, 1, 0), lnk * .45, .009 * U, 12, 6)
        zc -= lnk * .8
        k += 1
    lo = mb.to_object(name + "_lensdetail", coll, [M["iron_dark"], M["brass"], M["chain"], M["steel"]], lensroot)
    PX = -1.25
    sm = MB()
    gb = Q(PX, .75, -.32)
    sm.mat_index = 0
    sm.box(gb, (.2 * U, .1 * U, .28 * U), bevel=.006)
    for i in range(9):
        sm.box(gb + Vector(((-.17 + .0425 * i) * U, -.105 * U, 0)), (.006 * U, .006 * U, .25 * U))
    sm.mat_index = 1
    for gx, gz, gr, teeth in ((-.07, .1, .1, 24), (.08, -.06, .07, 16), (-.02, -.16, .05, 12)):
        cg = gb + Vector((gx * U, -.06 * U, gz * U))
        sm.cyl(cg - Y * .015 * U, cg + Y * .015 * U, gr * U, seg=teeth * 2)
        for t in range(teeth):
            a = 2 * math.pi * t / teeth
            d = Vector((math.cos(a), 0, math.sin(a)))
            sm.box(cg + d * (gr + .012) * U, (.012 * U, .014 * U, .008 * U), Matrix((d, Y, d.cross(Y))).transposed())
        sm.cyl(cg - Y * .04 * U, cg + Y * .02 * U, .015 * U, seg=10)
    sm.mat_index = 0
    for bx in (-.17, .17):
        for bz in (-.25, .25):
            sm.hexbolt(gb + Vector((bx * U, -.1 * U, bz * U)), (0, -1, 0), .01 * U, .025 * U)
    hp = [Q(PX - .55, 0, -.15), Q(PX - .55, 1.75, -.15), Q(PX - .4, 1.95, -.15)]
    for a, b in zip(hp, hp[1:]):
        sm.cyl(a, b, .03 * U, seg=16)
    for z in (.05, .6, 1.2, 1.7):
        p = Q(PX - .55, z, -.15)
        sm.cyl(p - Vector((0, 0, .02 * U)), p + Vector((0, 0, .02 * U)), .055 * U, seg=16, bevel=.002)
        for i in range(6):
            a = 2 * math.pi * i / 6
            sm.hexbolt(p + Vector((.045 * U * math.cos(a), .045 * U * math.sin(a), .02 * U)), (0, 0, 1), .006 * U,
                       .015 * U)
    vw = Q(PX - .55, 1.0, -.27)
    sm.mat_index = 1
    sm.torus(vw, (0, 1, 0), .1 * U, .012 * U, 32, 8)
    for i in range(5):
        a = 2 * math.pi * i / 5
        sm.cyl(vw, vw + Vector((.1 * U * math.cos(a), 0, .1 * U * math.sin(a))), .008 * U, seg=6)
    sm.mat_index = 0
    sm.cyl(vw, Q(PX - .55, 1.0, -.15), .02 * U, seg=10)
    vb, vt = Q(PX + .05, 1.0, .25), Q(PX + .05, 3.3, .25)
    sm.cyl(vb, vt, .04 * U, seg=16)
    sm.cyl(vt, vt + Vector((0, 0, .12 * U)), .04 * U, .085 * U, seg=20)
    sh = Q(PX, 1.3, -.12)
    sm.box(sh, (.13 * U, .006 * U, .45 * U), bevel=.002)
    for z in (-.44, .44):
        sm.cyl(sh + Vector((-.13 * U, -.006 * U, z * U)), sh + Vector((.13 * U, -.006 * U, z * U)), .004 * U, seg=6)
    cb = Q(PX + .19, 1.85, 0)
    sm.mat_index = 0
    sm.box(cb, (.07 * U, .11 * U, .16 * U), bevel=.006)
    sm.box(cb + Vector((.072 * U, 0, 0)), (.004 * U, .1 * U, .15 * U), bevel=.002)
    for z in (-.12, .12):
        sm.cyl(cb + Vector((.075 * U, -.105 * U, (z - .03) * U)), cb + Vector((.075 * U, -.105 * U, (z + .03) * U)),
               .008 * U, seg=8)
    sm.cyl(cb + Vector((0, 0, .16 * U)), Q(PX + .19, 2.95, 0), .018 * U, seg=10)
    for z in (.5, 1.0):
        sm.box(Q(PX + .19, 1.85 + .16 + z, 0), (.03 * U, .03 * U, .008 * U))
    sm.mat_index = 2
    sm.cyl(cb + Vector((.075 * U, .06 * U, -.08 * U)), cb + Vector((.2 * U, .06 * U, -.01 * U)), .008 * U, seg=8)
    sm.mat_index = 1
    for k in range(3):
        sm.tube(cb + Vector((.078 * U, (-.06 + .045 * k) * U, .08 * U)), (1, 0, 0), .012 * U, .018 * U, 0, .008 * U, 16)
    po = sm.to_object(name + "_postdetail", coll, [M["iron"], M["brass"], M["steel"]], root)
    if pilot is not None:
        pl = MB()
        for k in range(3):
            pl.sphere(cb + Vector((.082 * U, (-.06 + .045 * k) * U, .08 * U)), .011 * U, seg=12, rings=6,
                      scale=(.6, 1, 1))
        pl.to_object(name + "_pilots", coll, [pilot], root)
    marks = MB()
    for mx, mz, w, h in ((-.07, .25, .04, .012), (.0, .25, .02, .012), (.06, .25, .03, .012),
                         (-.05, .15, .08, .006), (.05, .05, .015, .015)):
        marks.box(sh + Vector((mx * U, -.0075 * U, mz * U)), (w * U, .0005, h * U))
    paint = bpy.data.materials.get("ST_stencil") or _matte("ST_stencil", .55, .7)
    marks.to_object(name + "_marks", coll, [paint], root)
    return lo, po


def _panel(name, coll, root, Q, M, lod):
    U = S
    c = Q(0, 2.25, .5)
    pm = MB()
    hw, hh = .92 * U, .86 * U
    for sx in (-1, 1):
        pm.box(c + Vector((sx * (hw + .04 * U), 0, 0)), (.04 * U, .06 * U, (hh + .08 * U)), bevel=.004)
        pm.box(c + Vector((sx * (hw + .04 * U), 0, -(hh + .08 * U) / 2 - c.z / 2)),
               (.035 * U, .035 * U, (c.z - hh) / 2 + .02), bevel=.004)
        pm.box(Vector((c.x + sx * (hw + .04 * U), c.y, .03)), (.12 * U, .12 * U, .03), bevel=.004)
        if lod == 0:
            a = Vector((c.x + sx * (hw + .04 * U), c.y + .1 * U, .25))
            b = Vector((c.x + sx * (hw + .04 * U), c.y + .5 * U, .04))
            pm.cyl(a, b, .018 * U, seg=8)
    for sz in (-1, 1):
        pm.box(c + Vector((0, 0, sz * (hh + .04 * U))), (hw + .08 * U, .06 * U, .04 * U), bevel=.004)
    for k in (-1, 1):
        x = k * hw / 3
        pm.box(c + Vector((x, 0, 0)), (.014 * U, .045 * U, hh), bevel=.002)
        pm.box(c + Vector((x, -.03 * U, 0)), (.04 * U, .006 * U, hh), bevel=.001)
        z = k * hh / 3
        pm.box(c + Vector((0, 0, z)), (hw, .045 * U, .014 * U), bevel=.002)
        pm.box(c + Vector((0, -.03 * U, z)), (hw, .006 * U, .04 * U), bevel=.001)
    if lod == 0:
        for sx in (-1, 1):
            pm.rivet_line(c + Vector((sx * (hw + .04 * U), -.061 * U, -hh)), c + Vector((sx * (hw + .04 * U), -.061 * U, hh)),
                          (0, -1, 0), .2 * U, .018 * U)
        for sz in (-1, 1):
            pm.rivet_line(c + Vector((-hw, -.061 * U, sz * (hh + .04 * U))), c + Vector((hw, -.061 * U, sz * (hh + .04 * U))),
                          (0, -1, 0), .2 * U, .018 * U)
        for k in (-1, 1):
            for j in (-1, 1):
                pm.hexbolt(c + Vector((k * hw / 3, -.036 * U, j * hh / 3)), (0, -1, 0), .012 * U, .025 * U)
        pm.box(c + Vector((0, .2 * U, 0)), (hw + .06 * U, .012 * U, hh + .06 * U), bevel=.003)
        for sx in (-1, 1):
            pm.box(c + Vector((sx * (hw + .06 * U), .11 * U, 0)), (.012 * U, .09 * U, hh + .06 * U), bevel=.002)
        pm.box(c + Vector((0, .11 * U, hh + .06 * U)), (hw + .06 * U, .09 * U, .012 * U), bevel=.002)
        pm.cyl(c + Vector((.3 * U, .12 * U, hh + .07 * U)), c + Vector((.3 * U, .12 * U, hh + .16 * U)), .03 * U,
               seg=12, bevel=.003)
        pm.cyl(c + Vector((.3 * U, .12 * U, hh + .16 * U)), c + Vector((.3 * U, .12 * U, 4.0 * U)), .012 * U, seg=8)
    frame = pm.to_object(name + "_panelframe", coll, [M["iron"]], root)
    mat = _panel_glass(name + "_panelglass", c, hw, hh)
    g = MB()
    g.box(c, (hw, .015 * U, hh))
    glass = g.to_object(name + "_panelglass", coll, [mat], root)
    return glass, mat


def _panel_glass(name, c, hw, hh):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    out = _node(nt, "ShaderNodeOutputMaterial", (1500, 0))
    L = nt.links

    def m(op, a, b=None, loc=(0, 0)):
        n = _node(nt, "ShaderNodeMath", loc, operation=op)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def rng(v, a, b, c_, d, loc=(0, 0)):
        n = _node(nt, "ShaderNodeMapRange", loc, **{"From Min": a, "From Max": b, "To Min": c_, "To Max": d})
        L.new(v, n.inputs["Value"])
        return n.outputs["Result"]
    tc = _node(nt, "ShaderNodeTexCoord", (-1400, 0))
    sub = _node(nt, "ShaderNodeVectorMath", (-1250, 0), operation="SUBTRACT")
    sub.inputs[1].default_value = tuple(c)
    L.new(tc.outputs["Object"], sub.inputs[0])
    sep = _node(nt, "ShaderNodeSeparateXYZ", (-1100, 0))
    L.new(sub.outputs[0], sep.inputs[0])
    x, z = sep.outputs["X"], sep.outputs["Z"]
    gx = m("POWER", m("DIVIDE", x, hw * 1.05), 2.0)
    gz = m("POWER", m("DIVIDE", m("SUBTRACT", z, hh * .3), hh * 1.25), 2.0)
    glow = m("MULTIPLY_ADD", m("EXPONENT", m("MULTIPLY", m("ADD", gx, gz), -1.0)), .5)
    glow.node.inputs[2].default_value = .5
    vo = _node(nt, "ShaderNodeTexVoronoi", (-900, -300), Scale=24.0, feature="SMOOTH_F1")
    L.new(tc.outputs["Object"], vo.inputs["Vector"])
    ham = rng(vo.outputs["Distance"], 0.0, .6, .9, 1.08)
    def wire(axis):
        f = m("FRACT", m("DIVIDE", axis, .025))
        d = m("MINIMUM", f, m("SUBTRACT", 1.0, f))
        return rng(d, .02, .06, .55, 1.0)
    mesh = m("MULTIPLY", wire(x), wire(z))
    def edge(axis, half):
        p = m("FRACT", m("DIVIDE", m("ADD", axis, half), 2 * half / 3))
        d = m("MULTIPLY", m("MINIMUM", p, m("SUBTRACT", 1.0, p)), 2 * half / 3)
        return rng(d, .0, .07, .62, 1.0)
    soot = m("MULTIPLY", edge(x, hw), edge(z, hh))
    nz = _node(nt, "ShaderNodeTexNoise", (-900, -700), Scale=7.0, Detail=8.0, Roughness=.6)
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    low = rng(z, -hh, -hh * .2, 0.0, 1.0)
    splash = rng(m("MULTIPLY", nz.outputs["Fac"], m("SUBTRACT", 1.0, low)), .2, .5, 1.0, .7)
    st = _node(nt, "ShaderNodeMapping", (-1100, -900))
    st.inputs["Scale"].default_value = (14.0, 14.0, .8)
    L.new(tc.outputs["Object"], st.inputs["Vector"])
    sn = _node(nt, "ShaderNodeTexNoise", (-900, -900), Scale=3.0, Detail=5.0)
    L.new(st.outputs["Vector"], sn.inputs["Vector"])
    streak = rng(sn.outputs["Fac"], .5, .7, 1.0, .82)
    tex = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", ham, mesh), m("MULTIPLY", soot, splash)), streak)
    col = m("MAXIMUM", m("MULTIPLY", glow, tex), .3)
    em = _node(nt, "ShaderNodeEmission", (1000, -200), Strength=0.0)
    em.name = "EMIT"
    L.new(col, em.inputs["Color"])
    bs = _node(nt, "ShaderNodeBsdfPrincipled", (1000, 200))
    L.new(m("MULTIPLY", tex, .03), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = .5
    bs.inputs["Coat Weight"].default_value = .35
    bs.inputs["Coat Roughness"].default_value = .12
    bump = _node(nt, "ShaderNodeBump", (800, 300), Strength=.25, Distance=.003)
    L.new(vo.outputs["Distance"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bs.inputs["Coat Normal"])
    add = _node(nt, "ShaderNodeAddShader", (1300, 0))
    L.new(bs.outputs["BSDF"], add.inputs[0])
    L.new(em.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs["Surface"])
    return mat


def _sparks_group():
    if "ST_Sparks" in bpy.data.node_groups:
        return bpy.data.node_groups["ST_Sparks"]
    ng = bpy.data.node_groups.new("ST_Sparks", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, tp in (("Age", "NodeSocketFloat"), ("On", "NodeSocketFloat"), ("Material", "NodeSocketMaterial")):
        it.new_socket(nm, in_out="INPUT", socket_type=tp)
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, Lk = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    cnt = N.new("ShaderNodeMath")
    cnt.operation = "MULTIPLY"
    cnt.inputs[1].default_value = 160
    Lk.new(gi.outputs["On"], cnt.inputs[0])
    pts = N.new("GeometryNodePoints")
    Lk.new(cnt.outputs[0], pts.inputs["Count"])
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (-3.5, -3.5, .5)
    rv.inputs["Max"].default_value = (3.5, 3.5, 4.0)
    vt = N.new("ShaderNodeVectorMath")
    vt.operation = "SCALE"
    Lk.new(rv.outputs["Value"], vt.inputs[0])
    Lk.new(gi.outputs["Age"], vt.inputs["Scale"])
    t2 = N.new("ShaderNodeMath")
    t2.operation = "MULTIPLY"
    Lk.new(gi.outputs["Age"], t2.inputs[0])
    Lk.new(gi.outputs["Age"], t2.inputs[1])
    gz = N.new("ShaderNodeMath")
    gz.operation = "MULTIPLY"
    gz.inputs[1].default_value = -4.9
    Lk.new(t2.outputs[0], gz.inputs[0])
    cz = N.new("ShaderNodeCombineXYZ")
    Lk.new(gz.outputs[0], cz.inputs["Z"])
    add = N.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    Lk.new(vt.outputs[0], add.inputs[0])
    Lk.new(cz.outputs[0], add.inputs[1])
    Lk.new(add.outputs[0], pts.inputs["Position"])
    rr = N.new("FunctionNodeRandomValue")
    rr.data_type = "FLOAT"
    rr.inputs["Min"].default_value = .002
    rr.inputs["Max"].default_value = .006
    Lk.new(rr.outputs["Value"], pts.inputs["Radius"])
    sm = N.new("GeometryNodeSetMaterial")
    Lk.new(pts.outputs[0], sm.inputs["Geometry"])
    Lk.new(gi.outputs["Material"], sm.inputs["Material"])
    Lk.new(sm.outputs[0], go.inputs[0])
    return ng


def _sparks(name, coll, parent, loc):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    md = ob.modifiers.new("GN", "NODES")
    ng = _sparks_group()
    md.node_group = ng
    ids = {i.name: i.identifier for i in ng.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
    mat = bpy.data.materials.get("ST_spark") or _emit("ST_spark", 40.0, (1, 1, 1))
    gn_set(md, ids["Material"], mat)
    ob.visible_shadow = False
    return ob, ids


def _sil_porcelain(name="ST_sil_porcelain"):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    out = _node(nt, "ShaderNodeOutputMaterial", (600, 0))
    bs = _node(nt, "ShaderNodeBsdfPrincipled", (100, 100))
    bs.inputs["Base Color"].default_value = (.6, .6, .58, 1)
    bs.inputs["Roughness"].default_value = .45
    tl = _node(nt, "ShaderNodeBsdfTranslucent", (100, -150))
    tl.inputs["Color"].default_value = (.5, .5, .48, 1)
    lw = _node(nt, "ShaderNodeLayerWeight", (-200, 0), Blend=.35)
    mix = _node(nt, "ShaderNodeMixShader", (350, 0))
    nt.links.new(lw.outputs["Facing"], mix.inputs[0])
    nt.links.new(bs.outputs[0], mix.inputs[1])
    nt.links.new(tl.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def set_lens_shapes(h, shapes):
    M = materials()
    U = S
    for key_, src in shapes.items():
        if src.type != "MESH":
            continue
        me = bpy.data.meshes.get("SIL_" + key_)
        if me is None:
            me = src.data.copy()
            me.name = "SIL_" + key_
            me.materials.clear()
            me.materials.append(_sil_porcelain())
            co = [v.co for v in me.vertices]
            lo = Vector((min(c.x for c in co), min(c.y for c in co), min(c.z for c in co)))
            hi = Vector((max(c.x for c in co), max(c.y for c in co), max(c.z for c in co)))
            k = .7 * 2 * .94 * U / max(hi.x - lo.x, hi.z - lo.z)
            ky = .18 * k
            me.transform(Matrix.Diagonal((k, ky, k, 1)) @ Matrix.Translation(-(lo + hi) / 2))
        ob = bpy.data.objects.new(h["name"] + "_sil_" + key_, me)
        h["sil_root"].users_collection[0].objects.link(ob)
        ob.parent = h["sil_root"]
        h["sil"][key_] = ob


def stamp_angle(a, contact=0.0):
    return math.radians(90.0) + (contact - math.radians(90.0)) * a


def contact_angle(h, top_z):
    U = S
    pz = h["PY"] * U
    drop = (h["DIE_DROP"] + .34) * U
    sn = (top_z + drop - pz) / (h["ARM"] * U)
    return math.asin(clamp(sn, -1, 1))


def animate_station(h, clock, frames=(192, 527), delay=0.0, freeze=None, shape_tops=None):
    tops = shape_tops or {}
    fs = list(range(frames[0], frames[1] + 1)) if freeze is None else [freeze]
    cs = {}
    for f in fs:
        c = dict(clock(f - delay))
        c.setdefault("steam", -1.0)
        c.setdefault("mt", (f - delay) / FPS)
        c.setdefault("flare", 0.0)
        c.setdefault("lamp", 1.0)
        c.setdefault("aperture", c.get("lens", 0.0))
        cs[f] = c
    U = S

    def series(ob, path, fn, index=0, interp="LINEAR"):
        if ob is None:
            return
        vals = [fn(cs[f]) for f in fs]
        if freeze is not None or max(vals) - min(vals) < 1e-9:
            v = vals[0]
            arr = ob.path_resolve(path)
            if hasattr(arr, "__len__") and not isinstance(arr, (float, int)):
                arr[index] = v
            else:
                _set_path(ob, path, v)
            return
        key(ob, path, fs, vals, index=index, interp=interp)

    diff = h["diffuser"].node_tree
    series(diff, 'nodes["EMIT"].inputs[1].default_value', lambda c: LIGHT["diffuser"] * c["lens"])
    series(h["beam"].data if h["beam"] else None, "energy", lambda c: LIGHT["beam"] * c["lens"])
    for i, pv in enumerate(h["blades"]):
        a0 = 2 * math.pi * i / IRIS_N
        series(pv, "rotation_euler", lambda c: -iris_angle_for(c["aperture"] * APERTURE), index=1)
    for k_, ob in h["sil"].items():
        base = tuple(ob.scale)
        for ax in range(3):
            series(ob, "scale", lambda c, k_=k_, ax=ax: base[ax] if (c["shape"] == k_ and c["lens"] > .01) else 0.0,
                   index=ax, interp="CONSTANT")
    def ang(c):
        top = tops.get(c["shape"], 4.08)
        return stamp_angle(c["stamp"], contact_angle(h, top))
    series(h["arm"], "rotation_euler", lambda c: -ang(c), index=1, interp="CONSTANT")
    series(h["link"], "rotation_euler", lambda c: -ang(c), index=1, interp="CONSTANT")
    px, pz = h["PX"] * U, h["PY"] * U
    series(h["die"], "location", lambda c: px + h["ARM"] * U * math.cos(ang(c)), index=0, interp="CONSTANT")
    series(h["die"], "location", lambda c: pz + h["ARM"] * U * math.sin(ang(c)), index=2, interp="CONSTANT")
    series(h["flash"].data if h["flash"] else None, "energy", lambda c: LIGHT["flash"] * c["flare"])
    if h.get("sparks") is not None:
        sp, ids = h["sparks"]
        md = sp.modifiers["GN"]
        series(sp, gn_path(md, ids["Age"]),
               lambda c: (c["steam"] - 36) / FPS if 36 <= c["steam"] < 46 and c["flare"] > 0 else 0.0)
        series(sp, gn_path(md, ids["On"]),
               lambda c: 1.0 if 36 <= c["steam"] < 46 and c["flare"] > 0 else 0.0, interp="CONSTANT")
    series(h["bulb"].node_tree, 'nodes["EMIT"].inputs[1].default_value', lambda c: LIGHT["bulb"] * c["lamp"],
           interp="CONSTANT")
    series(h["lampspot"].data, "energy", lambda c: LIGHT["lamp"] * c["lamp"], interp="CONSTANT")
    if h["panel_mat"] is not None:
        series(h["panel_mat"].node_tree, 'nodes["EMIT"].inputs[1].default_value',
               lambda c: LIGHT["panel"] * c.get("panel", c["lens"]))
        for ob in (h["panel"], h["panel_frame"]):
            if ob is not None:
                series(ob, "hide_render", lambda c: 1.0 if "panel" in c else 0.0, interp="CONSTANT")


def gn_set(mod, ident, value):
    getattr(mod.properties.inputs, ident).value = value


def gn_path(mod, ident):
    return f'modifiers["{mod.name}"].properties.inputs.{ident}.value'


def _array_group():
    if "ST_Array" in bpy.data.node_groups:
        return bpy.data.node_groups["ST_Array"]
    ng = bpy.data.node_groups.new("ST_Array", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, tp in (("Object", "NodeSocketObject"), ("Count", "NodeSocketInt"), ("Start", "NodeSocketVector"),
                   ("Step", "NodeSocketVector"), ("Spin", "NodeSocketFloat"), ("Shift", "NodeSocketFloat"),
                   ("Period", "NodeSocketFloat"), ("SpinAxis", "NodeSocketVector")):
        it.new_socket(nm, in_out="INPUT", socket_type=tp)
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    line = N.new("GeometryNodeMeshLine")
    line.mode = "OFFSET"
    ng.links.new(gi.outputs["Count"], line.inputs["Count"])
    ng.links.new(gi.outputs["Start"], line.inputs["Start Location"])
    ng.links.new(gi.outputs["Step"], line.inputs["Offset"])
    md = N.new("ShaderNodeMath")
    md.operation = "FLOORED_MODULO"
    ng.links.new(gi.outputs["Shift"], md.inputs[0])
    ng.links.new(gi.outputs["Period"], md.inputs[1])
    nrm = N.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    ng.links.new(gi.outputs["Step"], nrm.inputs[0])
    sc = N.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    ng.links.new(nrm.outputs[0], sc.inputs[0])
    ng.links.new(md.outputs[0], sc.inputs["Scale"])
    sp = N.new("GeometryNodeSetPosition")
    ng.links.new(line.outputs[0], sp.inputs["Geometry"])
    ng.links.new(sc.outputs[0], sp.inputs["Offset"])
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = "ORIGINAL"
    ng.links.new(gi.outputs["Object"], oi.inputs["Object"])
    oi.inputs["As Instance"].default_value = True
    aa = N.new("FunctionNodeAxisAngleToRotation")
    ng.links.new(gi.outputs["SpinAxis"], aa.inputs["Axis"])
    ng.links.new(gi.outputs["Spin"], aa.inputs["Angle"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    ng.links.new(sp.outputs[0], iop.inputs["Points"])
    ng.links.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    ng.links.new(aa.outputs[0], iop.inputs["Rotation"])
    ng.links.new(iop.outputs[0], go.inputs[0])
    return ng


def _gn_array(name, coll, parent, proto, count, start, step, spin_axis=(1, 0, 0), period=None):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.parent = parent
    mod = ob.modifiers.new("GN", "NODES")
    ng = _array_group()
    mod.node_group = ng
    ids = {it.name: it.identifier for it in ng.interface.items_tree if getattr(it, "in_out", "") == "INPUT"}
    gn_set(mod, ids["Object"], proto)
    gn_set(mod, ids["Count"], int(count))
    gn_set(mod, ids["Start"], tuple(start))
    gn_set(mod, ids["Step"], tuple(step))
    gn_set(mod, ids["Spin"], 0.0)
    gn_set(mod, ids["Shift"], 0.0)
    gn_set(mod, ids["Period"], float(period if period else Vector(step).length))
    gn_set(mod, ids["SpinAxis"], tuple(spin_axis))
    ob["_ids"] = str(ids)
    return ob, ids


def _proto_coll():
    c = bpy.data.collections.get("ST_PROTOS")
    if c is None:
        c = bpy.data.collections.new("ST_PROTOS")
        bpy.context.scene.collection.children.link(c)
        c.hide_render = True
        c.hide_viewport = True
    return c


def build_belt(coll, x, y0, y1, lod=0, name="BELT", trap_at=None):
    M = materials()
    U = S
    root = empty(name, coll, (x, 0, 0), kind="ARROWS", size=.6)
    L = y1 - y0
    yc = (y0 + y1) / 2
    bw = BELTW * U
    ztop = BELTY * U
    mb = MB()
    for sx in (-1, 1):
        xo = sx * (bw + .06 * U)
        mb.box((xo, yc, (BELTY - .2) * U), (.012 * U, L / 2, .22 * U), bevel=.002)
        mb.box((sx * (bw + .02 * U), yc, (BELTY - .42 + .012) * U), (.1 * U, L / 2, .012 * U), bevel=.002)
        mb.box((sx * (bw + .02 * U), yc, (BELTY + .02 - .012) * U), (.1 * U, L / 2, .012 * U), bevel=.002)
        if lod == 0:
            for zz in (-.12, .12):
                y = y0 + .15 * U
                while y < y1:
                    mb.rivet((xo + sx * .012 * U, y, (BELTY - .2 + zz) * U), (sx, 0, 0), .028 * U, 8)
                    y += .3 * U
    mb.box((0, yc, .78 * U), ((BELTW - .05) * U, L / 2, .28 * U), bevel=.006)
    y = y0 + .6 * U
    while y < y1:
        for sx in (-1, 1):
            mb.box((sx * (BELTW - .05) * U, y, .78 * U), (.012 * U, .025 * U, .27 * U))
        y += .6 * U
    y = y0 + 1.25 * U
    while y < y1:
        for sx in (-1, 1):
            mb.box((sx * (BELTW - .1) * U, y, .35 * U), (.09 * U, .09 * U, .35 * U), bevel=.008)
            mb.box((sx * (BELTW - .1) * U, y, .02 * U), (.16 * U, .16 * U, .02 * U), bevel=.004)
            if lod == 0:
                for bx in (-.11, .11):
                    for by in (-.11, .11):
                        mb.hexbolt((sx * (BELTW - .1 + bx) * U, y + by * U, .04 * U), (0, 0, 1), .012 * U, .03 * U)
        mb.box((0, y, .12 * U), ((BELTW + .1) * U, .14 * U, .03 * U), bevel=.004)
        y += 2.5 * U
    body = mb.to_object(name + "_body", coll, [M["iron"], M["steel"]], root)

    protos = _proto_coll()
    pm = MB()
    pm.cyl((-bw, 0, 0), (bw, 0, 0), .068 * U, seg=20)
    pm.cyl((-bw - .02 * U, 0, 0), (bw + .02 * U, 0, 0), .02 * U, seg=8)
    roller_proto = pm.to_object(name + "_rollerproto", protos, [M["steel"]])
    pitch = .17 * U
    rollers_parts = []
    spans = [(y0, y1)]
    if trap_at is not None:
        spans = [(y0, trap_at - .44 * U), (trap_at + .44 * U, y1)]
    for k, (a, b) in enumerate(spans):
        n = int((b - a) / pitch)
        ob, ids = _gn_array(name + f"_rollers{k}", coll, root, roller_proto, n, (0, a + pitch / 2, (BELTY - .03) * U),
                            (0, pitch, 0))
        rollers_parts.append((ob, ids))
    chains, sprockets = [], []
    if lod < 2:
        cp = MB()
        cpitch = .2 * U
        for sx in (-1, 1):
            cp.box((sx * .025 * U, 0, 0), (.006 * U, cpitch * .62, .045 * U), bevel=.004)
        cp.cyl((-.04 * U, -cpitch / 2, 0), (.04 * U, -cpitch / 2, 0), .012 * U, seg=8)
        cp.cyl((-.02 * U, -cpitch / 2, 0), (.02 * U, -cpitch / 2, 0), .025 * U, seg=12)
        link_proto = cp.to_object(name + "_linkproto", protos, [M["chain"]])
        for sx in (-1, 1):
            n = int(L / cpitch)
            ob, ids = _gn_array(name + f"_chain{sx}", coll, root, link_proto, n,
                                (sx * (bw + .2 * U), y0, (BELTY - .58) * U), (0, cpitch, 0), period=cpitch)
            chains.append((ob, ids))
        sp = MB()
        rr = .44 * U
        nt = 18
        bmh = sp.bm
        outline = []
        for i in range(nt * 4):
            a = 2 * math.pi * i / (nt * 4)
            r = rr + (.04 * U if (i % 4) in (1, 2) else 0)
            outline.append((r * math.cos(a), r * math.sin(a)))
        top = [bmh.verts.new((-.05 * U, p[0], p[1])) for p in outline]
        bot = [bmh.verts.new((.05 * U, p[0], p[1])) for p in outline]
        inner_t = [bmh.verts.new((-.05 * U, .37 * U * math.cos(2 * math.pi * i / len(outline)),
                                  .37 * U * math.sin(2 * math.pi * i / len(outline)))) for i in range(len(outline))]
        inner_b = [bmh.verts.new((.05 * U, v.co.y, v.co.z)) for v in inner_t]
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            bmh.faces.new((top[i], top[j], inner_t[j], inner_t[i]))
            bmh.faces.new((bot[j], bot[i], inner_b[i], inner_b[j]))
            bmh.faces.new((top[j], top[i], bot[i], bot[j]))
            bmh.faces.new((inner_t[i], inner_t[j], inner_b[j], inner_b[i]))
        for i in range(6):
            a = 2 * math.pi * i / 6
            d = Vector((0, math.cos(a), math.sin(a)))
            m = Matrix((Vector((1, 0, 0)), d, Vector((1, 0, 0)).cross(d))).transposed()
            sp.box(d * .2 * U, (.035 * U, .19 * U, .035 * U), m, bevel=.004)
        sp.cyl((-.12 * U, 0, 0), (.12 * U, 0, 0), .09 * U, seg=24, bevel=.006)
        sp.cyl((-.16 * U, 0, 0), (.16 * U, 0, 0), .035 * U, seg=12)
        sprocket_proto = sp.to_object(name + "_sprocketproto", protos, [M["brass"]])
        for sx in (-1, 1):
            n = int(L / (6.25 * U)) + 1
            first = y0 + ((4.0 * U - y0) % (6.25 * U))
            ob, ids = _gn_array(name + f"_sprockets{sx}", coll, root, sprocket_proto, n,
                                (sx * (bw + .17 * U), first, (BELTY - .58) * U), (0, 6.25 * U, 0))
            sprockets.append((ob, ids))
    trap = None
    if trap_at is not None:
        trap = _trap(name, coll, root, trap_at, M, lod)
    return dict(name=name, root=root, rollers=rollers_parts, chains=chains, sprockets=sprockets, trap=trap)


def _trap(name, coll, root, yc, M, lod):
    U = S
    leaves = []
    for sg in (-1, 1):
        hinge = empty(name + f"_hinge{sg}", coll, (0, yc + sg * .42 * U, (BELTY - .05) * U), root, size=.1)
        hinge.rotation_mode = "XYZ"
        lm = MB()
        lm.box((0, -sg * .21 * U, 0), (.64 * U, .205 * U, .045 * U), bevel=.008)
        for rx in (-.4, 0, .4):
            lm.box((rx * U, -sg * .21 * U, -.075 * U), (.015 * U, .19 * U, .03 * U), bevel=.002)
        lm.cyl((-.64 * U, 0, 0), (.64 * U, 0, 0), .055 * U, seg=24, bevel=.004)
        for kx in (-.5, -.1, .3):
            lm.cyl(((kx - .05) * U, 0, 0), ((kx + .05) * U, 0, 0), .07 * U, seg=24)
        if lod == 0:
            for i in range(8):
                for j in range(3):
                    lm.rivet(((-.56 + .16 * i) * U, -sg * (.07 + .14 * j) * U, .045 * U), (0, 0, 1), .018 * U)
        lm.torus((0, -sg * .36 * U, .045 * U), (0, 0, 1), .04 * U, .008 * U, 24, 8)
        leaf = lm.to_object(name + f"_leaf{sg}", coll, [M["steel"]], hinge)
        leaves.append((hinge, sg))
    fm = MB()
    for sg in (-1, 1):
        fm.box((0, yc + sg * .47 * U, (BELTY - .06) * U), (.7 * U, .05 * U, .06 * U), bevel=.004)
        fm.box((sg * .68 * U, yc, (BELTY - .06) * U), (.04 * U, .47 * U, .06 * U), bevel=.004)
    depth = 8.0 * U
    for sg in (-1, 1):
        fm.box((0, yc + sg * .45 * U, (BELTY - .1) * U - depth / 2), (.68 * U, .015 * U, depth / 2))
        fm.box((sg * .67 * U, yc, (BELTY - .1) * U - depth / 2), (.015 * U, .45 * U, depth / 2))
    if lod == 0:
        for sg in (-1, 1):
            for zz in range(0, 18):
                z = (BELTY - .2) * U - zz * .25 * U
                fm.rivet_line((-.6 * U, yc + sg * .434 * U, z), (.6 * U, yc + sg * .434 * U, z), (0, -sg, 0),
                              .2 * U, .015 * U, 6)
    frame = fm.to_object(name + "_trapframe", coll, [M["iron_dark"]], root)
    return dict(leaves=leaves, frame=frame)


def animate_belt(b, travel, frames=(192, 527), delay=0.0, freeze=None, mt=None, trap=None):
    mt = mt or machine_time
    U = S
    fs = list(range(frames[0], frames[1] + 1)) if freeze is None else [freeze]

    def put(ob, ident, fn):
        path = gn_path(ob.modifiers["GN"], ident)
        if freeze is not None:
            gn_set(ob.modifiers["GN"], ident, fn(freeze - delay))
            return
        key(ob, path, fs, [fn(f - delay) for f in fs])

    r = .068 * U
    for ob, ids in b["rollers"]:
        put(ob, ids["Spin"], lambda f: travel(f) / r)
    for ob, ids in b["chains"]:
        put(ob, ids["Shift"], lambda f: mt(f) * .5 * U)
    for ob, ids in b["sprockets"]:
        put(ob, ids["Spin"], lambda f: mt(f) * 1.14)
    if b["trap"] is not None and trap is not None:
        for hinge, sg in b["trap"]["leaves"]:
            if freeze is not None:
                hinge.rotation_euler[0] = sg * trap(freeze)
            else:
                key(hinge, "rotation_euler", fs, [sg * trap(f) for f in fs], index=0)


def _puff_material(name="ST_puff"):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    nt = _nt(m)
    L = nt.links
    out = _node(nt, "ShaderNodeOutputMaterial", (1000, 0))
    at = _node(nt, "ShaderNodeAttribute", (-600, 300), attribute_type="OBJECT", attribute_name="puff")
    lw = _node(nt, "ShaderNodeLayerWeight", (-600, 0), Blend=.5)
    core = _node(nt, "ShaderNodeMath", (-400, 0), operation="SUBTRACT")
    core.inputs[0].default_value = 1.0
    L.new(lw.outputs["Facing"], core.inputs[1])
    core2 = _node(nt, "ShaderNodeMath", (-250, 0), operation="POWER")
    core2.inputs[1].default_value = 3.0
    L.new(core.outputs[0], core2.inputs[0])
    tc = _node(nt, "ShaderNodeTexCoord", (-800, -250))
    nz = _node(nt, "ShaderNodeTexNoise", (-600, -250), Scale=3.5, Detail=8.0, Roughness=.68, Distortion=.9)
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    bill = _node(nt, "ShaderNodeMapRange", (-400, -250), **{"From Min": .42, "From Max": .68})
    L.new(nz.outputs["Fac"], bill.inputs["Value"])
    a1 = _node(nt, "ShaderNodeMath", (-100, 100), operation="MULTIPLY")
    L.new(at.outputs["Fac"], a1.inputs[0])
    L.new(core2.outputs[0], a1.inputs[1])
    a2 = _node(nt, "ShaderNodeMath", (50, 100), operation="MULTIPLY")
    L.new(a1.outputs[0], a2.inputs[0])
    L.new(bill.outputs["Result"], a2.inputs[1])
    a3 = _node(nt, "ShaderNodeMath", (200, 100), operation="MULTIPLY", use_clamp=True)
    a3.inputs[1].default_value = 1.4
    L.new(a2.outputs[0], a3.inputs[0])
    tr = _node(nt, "ShaderNodeBsdfTransparent", (400, 250))
    tl = _node(nt, "ShaderNodeBsdfTranslucent", (250, -100))
    tl.inputs["Color"].default_value = (.26, .26, .26, 1)
    df = _node(nt, "ShaderNodeBsdfDiffuse", (250, -250))
    df.inputs["Color"].default_value = (.2, .2, .2, 1)
    mw = _node(nt, "ShaderNodeMixShader", (450, -150))
    mw.inputs[0].default_value = .45
    L.new(tl.outputs[0], mw.inputs[1])
    L.new(df.outputs[0], mw.inputs[2])
    mx = _node(nt, "ShaderNodeMixShader", (750, 0))
    L.new(a3.outputs[0], mx.inputs[0])
    L.new(tr.outputs[0], mx.inputs[1])
    L.new(mw.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], out.inputs["Surface"])
    return m


def _puff_mesh(name="ST_puffmesh"):
    me = bpy.data.meshes.get(name)
    if me is not None:
        return me
    bm = bmesh.new()
    for (x, y, z), r in (((0, 0, .32), .34), ((.2, .05, .45), .26), ((-.18, -.06, .48), .25),
                         ((.02, .12, .62), .22), ((-.05, -.1, .2), .22)):
        res = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
        bmesh.ops.translate(bm, vec=(x, y, z), verts=res["verts"])
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(_puff_material())
    return me


def puffs(coll, specs, frames=(184, 535)):
    me = _puff_mesh()
    fs = list(range(frames[0], frames[1] + 1))
    obs = []
    for i, (name, loc, size, rise, age_fn, peak) in enumerate(specs):
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        ob.visible_shadow = False
        ob.rotation_euler = (0, 0, 2.39996 * i)
        ob["puff"] = 0.0
        lv, sc, zs, xs = [], [], [], []
        for f in fs:
            a = age_fn(f)
            lev = peak * math.exp(-a / 7.0) if a is not None and a < 30 else 0.0
            if lev < .015:
                lv.append(0.0)
                sc.append(.001)
                zs.append(loc[2])
                xs.append(loc[0])
                continue
            g = 1 - math.exp(-a / 5.0)
            lv.append(lev)
            sc.append(size * (.3 + .9 * g))
            zs.append(loc[2] + rise * (1 - math.exp(-a / 9.0)))
            xs.append(loc[0] + .08 * rise * math.sin(i * 1.7) * g)
        ob.location = loc
        key(ob, '["puff"]', fs, lv)
        for ax in range(3):
            key(ob, "scale", fs, sc, index=ax)
        key(ob, "location", fs, xs, index=0)
        key(ob, "location", fs, zs, index=2)
        obs.append(ob)
    return obs
