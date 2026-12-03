import math
import os
import sys

import bmesh
import bpy
import mathutils
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainlib as P
from nodekit import NK

sys.path.append(os.path.join(P.BL, "lib"))
import noise_passes as npx

SET_COLLS = ("PLAIN_TERRAIN", "PLAIN_SCATTER", "PLAIN_DRESS", "PLAIN_STEPDUST")
SHOT_VOLS = {"A1": ("PLAIN_AIR",), "A2": ("PLAIN_AIR",), "A3": (), "A4": ("PLAIN_HAZE",)}
DUST_BOX = {"A1": ((-8., -3.5, -.5), (14., 60., 3.)), "A2": ((-5.1, -12., -.5), (55., 24., 3.)),
            "A3": ((-2.2, 6., -.5), (5., 16.1, 2.5)), "A4": ((-16., 8., -.5), (16., 23.5, 4.))}
MACHINE_BLEND = os.path.join(P.BL, "sets/pit/machine_ext.blend")
RUINS_BLEND = os.path.join(P.BL, "sets/ruins.blend")
LINE_R = 5200.0
FSTOP = {"A1": 2.8, "A2": 4.0, "A3": 2.8, "A4": 5.6}


def frames_of(shot):
    a, b = P.SHOTS[shot]
    return list(range(a, b + 1))


def key(owner, path, value, f, index=-1, interp="LINEAR"):
    if index >= 0:
        getattr(owner, path)[index] = value
    else:
        if path.startswith("["):
            owner[path[2:-2]] = value
        else:
            setattr(owner, path, value)
    owner.keyframe_insert(path, frame=f, index=index)


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    a = ad.action
    return list(a.fcurves) if hasattr(a, "fcurves") else [fc for l in a.layers for st in l.strips
                                                           for cb in st.channelbags for fc in cb.fcurves]


def _linear(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return
    acts = [ad.action]
    for a in acts:
        fcs = a.fcurves if hasattr(a, "fcurves") else [fc for l in a.layers for s in l.strips
                                                       for cb in s.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def key_props(scene, shot, frames=None):
    frames = frames or frames_of(shot)
    for k in ("pl_frame", "pl_dust", "pl_crack", "pl_haze", "pl_warm", "pl_sunK", "pl_line"):
        scene[k] = 0.0
    fc = scene.driver_add('["pl_frame"]')
    fc.driver.expression = "frame"
    for f in frames:
        s = P.state(f, shot)
        for k, v in (("pl_dust", s["dust"]), ("pl_crack", s["crack"]), ("pl_haze", s["haze"]), ("pl_warm", s["warm"]),
                     ("pl_sunK", s["sunK"]), ("pl_line", s["lineK"])):
            key(scene, f'["{k}"]', float(v), f)
    _linear(scene)
    scene["pl_prints"] = 1100.
    made = sorted({c[2] for c in P.contacts()})
    for f in [frames[0]] + [c for c in made if frames[0] < c <= frames[-1]]:
        key(scene, '["pl_prints"]', float(max([1100.] + [c for c in made if c <= f])), f)
    for fc in _fcurves(scene):
        if fc.data_path == '["pl_prints"]':
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


SKY_HDRI = "kloppenheim_06_puresky"


def _sky_hdri():
    d = os.path.join(P.CC0, SKY_HDRI)
    small = bpy.data.images.load(os.path.join(d, f"{SKY_HDRI}_1k.hdr"), check_existing=True)
    W, H = small.size
    a = np.empty(W * H * 4, np.float32)
    small.pixels.foreach_get(a)
    lum = (a.reshape(H, W, 4)[..., :3] @ np.array([.2126, .7152, .0722], np.float32))
    j, i = np.unravel_index(np.argmax(lum), lum.shape)
    u_s = (i + .5) / W
    th = 2 * math.pi * (u_s - .5)
    rot = (math.pi - th) - (math.pi / 2 - P.SUN_AZ)
    el = (np.arange(H) + .5) / H * math.pi - math.pi / 2
    az = (np.arange(W) + .5) / W
    band = (el > math.radians(10)) & (el < math.radians(35))
    far = np.abs(((az - u_s + .5) % 1.) - .5) > .25
    sky = float(np.median(lum[band][:, far])) if band.any() else 1.
    bpy.data.images.remove(small)
    big = bpy.data.images.load(os.path.join(d, f"{SKY_HDRI}_8k.hdr"), check_existing=True)
    return big, rot, .6 / max(sky, 1e-4)


def build_world(scene, shot, frames=None):
    frames = frames or frames_of(shot)
    w = bpy.data.worlds.get("PlainWorld_" + shot) or bpy.data.worlds.new("PlainWorld_" + shot)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    k = NK(nt)
    vals = {}
    for name in ("warm", "sunK", "lineK", "sunEl"):
        v = k.n("ShaderNodeValue", label=name, name=name)
        vals[name] = v
    warm, sunK, lineK, sunEl = (vals[n].outputs[0] for n in ("warm", "sunK", "lineK", "sunEl"))
    d = k.out(k.n("ShaderNodeTexCoord"), "Generated")
    d = k.vm("NORMALIZE", d)
    dx, dy, dz = k.sep(d)
    el = k.m("ARCSINE", k.m("MINIMUM", k.m("MAXIMUM", dz, -1.), 1.))
    sx, sy = math.sin(P.SUN_AZ), math.cos(P.SUN_AZ)
    dh = k.m("MAXIMUM", k.m("SQRT", k.add(k.mul(dx, dx), k.mul(dy, dy))), 1e-4)
    da = k.m("ARCCOSINE", k.m("MINIMUM", k.m("MAXIMUM", k.m("DIVIDE", k.add(k.mul(dx, sx), k.mul(dy, sy)), dh), -1.), 1.))
    da2 = k.mul(da, da)
    elp = k.m("MAXIMUM", el, 0.)
    L0 = k.mixf(.68, .5, k.sstep(0., .4, el))
    band = k.m("EXPONENT", k.m("DIVIDE", k.mul(elp, -1.), k.add(.035, k.mul(warm, .07), k.mul(sunK, .05))))
    azf = k.m("EXPONENT", k.m("DIVIDE", k.mul(da2, -1.), k.add(.25, k.mul(warm, .6), k.mul(sunK, .4))))
    g = k.mul(band, k.add(.25, k.mul(azf, .75)))
    L = k.add(L0, k.mul(g, k.add(.04, k.mul(warm, .1), k.mul(sunK, .05)), k.add(.4, k.mul(lineK, .6))))
    tw = k.add(k.mul(g, azf, k.add(.35, warm)),
               k.mul(.25, sunK, k.m("EXPONENT", k.m("DIVIDE", da2, -.6)), k.m("SUBTRACT", 1, k.sstep(0., .3, el))))
    ch = k.mixc((.9, .97, 1.1), (1.3, .97, .62), k.m("MINIMUM", tw, 1.))
    se = k.m("MAXIMUM", sunEl, -.002)
    sd = k.comb(k.mul(sx, k.m("COSINE", se)), k.mul(sy, k.m("COSINE", se)), k.m("SINE", se))
    ang = k.m("ARCCOSINE", k.m("MINIMUM", k.m("MAXIMUM", k.vm("DOT_PRODUCT", d, sd), -1.), 1.))
    cor = k.mul(sunK, k.add(k.mul(.3, k.m("EXPONENT", k.m("DIVIDE", ang, -.01))), k.mul(.1, k.m("EXPONENT", k.m("DIVIDE", ang, -.07)))))
    L = k.add(L, cor)
    ch = k.mixc(ch, (1.25, .98, .7), k.m("MINIMUM", k.mul(cor, 1.5), 1.))
    disc = k.mul(k.m("SUBTRACT", 1, k.sstep(.0075, .0085, ang)), k.sstep(-.01, 0., sunEl), sunK,
                 k.m("GREATER_THAN", el, -.0005))
    L = k.mixf(L, 60., disc)
    ch = k.mixc(ch, (1.08, 1., .9), disc)
    lum = k.add(k.mul(k.sep(ch)[0], .2126), k.mul(k.sep(ch)[1], .7152), k.mul(k.sep(ch)[2], .0722))
    col = k.vm("SCALE", ch, scale=k.m("DIVIDE", L, lum))
    img, rot, expo = _sky_hdri()
    mp = k.n("ShaderNodeMapping", vector_type="VECTOR", ins={"Vector": d, "Rotation": (0, 0, rot)})
    env = k.n("ShaderNodeTexEnvironment", image=img, interpolation="Cubic", ins={"Vector": mp.outputs[0]})
    hl = k.out(k.n("ShaderNodeRGBToBW", ins={"Color": k.out(env, "Color")}), 0)
    hl = k.mul(.58, k.m("POWER", k.m("MAXIMUM", k.mul(hl, expo / .52), 0.), 1.45))
    hl = k.m("MINIMUM", hl, k.mixf(1.1, 2.5, sunK))
    Lc = k.add(k.m("SUBTRACT", L, L0), hl)
    Lc = k.mixf(Lc, 60., disc)
    colc = k.vm("SCALE", ch, scale=k.m("DIVIDE", Lc, lum))
    camray = k.out(k.n("ShaderNodeLightPath"), "Is Camera Ray")
    col = k.mixc(col, colc, camray)
    bg = k.n("ShaderNodeBackground", ins={"Color": col, "Strength": 1.})
    out = k.n("ShaderNodeOutputWorld", target="CYCLES")
    k.link(bg.outputs[0], out.inputs["Surface"])
    for f in frames:
        s = P.state(f, shot)
        for n in ("warm", "sunK", "lineK", "sunEl"):
            vals[n].outputs[0].default_value = float(s[n])
            vals[n].outputs[0].keyframe_insert("default_value", frame=f)
    _linear(nt)
    scene.world = w
    w.light_settings.ao_factor = 1.0
    return w


def add_key_sun(scene, shot, frames=None, coll=None):
    frames = frames or frames_of(shot)
    la = bpy.data.lights.new("KeySun_" + shot, "SUN")
    ob = bpy.data.objects.new("KeySun", la)
    (coll or scene.collection).objects.link(ob)
    ob.rotation_mode = "QUATERNION"
    la.use_shadow = True
    prev = None
    for f in frames:
        s = P.state(f, shot)
        d = mathutils.Vector(P.az_el_dir(s["keyAz"], s["keyEl"]))
        q = d.to_track_quat("Z", "Y")
        if prev is not None and prev.dot(q) < 0:
            q.negate()
        prev = q
        key(ob, "rotation_quaternion", q, f)
        Ik = 1.15 + 1.1 * s["sunK"]
        key(la, "energy", math.pi * Ik * .8, f)
        kc = np.array(P.mix([1., .99, .97], [1.28, .98, .68], min(max(.12 + .85 * s["sunK"], 0), 1)))
        kc = kc / (kc @ np.array([.2126, .7152, .0722]))
        key(la, "color", tuple(kc), f)
        soft = 2. / s["keySoft"] * .6
        risen = P.plE((f - 1739) / 120.)
        key(la, "angle", float(P.mix(soft, math.radians(1.2), risen)), f)
    _linear(ob)
    _linear(la)
    return ob


def line_material():
    m = bpy.data.materials.get("PL_Line")
    if m:
        return m
    m = bpy.data.materials.new("PL_Line")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeNewGeometry"), "Position")
    x, y, _ = k.sep(pos)
    az = k.m("ARCTAN2", x, y)
    da = k.m("ABSOLUTE", k.m("SUBTRACT", k.m("FLOORED_MODULO", k.add(k.m("SUBTRACT", az, P.SUN_AZ), math.pi), 2 * math.pi), math.pi))
    lk = k.attr("pl_line", "VIEW_LAYER")
    kaz = k.add(.3, k.mul(.7, k.m("EXPONENT", k.m("DIVIDE", k.mul(da, da), -.5))))
    hot = k.m("MINIMUM", k.mul(lk, lk, k.m("EXPONENT", k.m("DIVIDE", k.mul(da, da), -.03))), 1.)
    core = k.m("MINIMUM", k.mul(k.add(.1, k.mul(lk, .86)), kaz), 1.)
    em = k.n("ShaderNodeEmission", ins={"Color": (1.3 / 1.03, .95 / 1.03, .6 / 1.03),
                                        "Strength": k.add(.75, k.mul(lk, .9, kaz), k.mul(hot, 1.5))})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(em.outputs[0], o.inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    npx.write_aov(m, "amber", socket=k.comb(0, 0, core))
    npx.write_aov(m, "amber_a", socket=hot)
    npx.write_aov(m, "local_arc", socket=k.mul(.46, lk))
    return m


def add_line(scene, shot, cam=None, frames=None, coll=None, thick_px=1.15):
    frames = frames or frames_of(shot)
    if cam is None:
        def cam(f):
            scene.frame_set(f)
            c = scene.camera
            return tuple(c.matrix_world.translation), None, c.data.lens / (c.data.sensor_width * 9 / 32)
    n = 1440
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    vs = [(LINE_R * math.sin(t), LINE_R * math.cos(t), z) for z in (-300., 0.) for t in a]
    fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    me = bpy.data.meshes.new("HorizonLine")
    me.from_pydata(vs, [], fs)
    me.materials.append(line_material())
    ob = bpy.data.objects.new("HorizonLine", me)
    (coll or scene.collection).objects.link(ob)
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(ob, attr, False)
    for f in frames:
        p, _, foc = P.camera(f, shot) if cam is None else cam(f)
        el = P.horizon_el(p, P.SUN_AZ, LINE_R)
        z = p[2] + LINE_R * math.tan(el + thick_px / (foc * 540.))
        ob.location = (p[0], p[1], 0.)
        ob.keyframe_insert("location", frame=f)
        key(ob, "location", z, f, index=2)
    _linear(ob)
    return ob


def add_crack_light(scene, shot, frames=None, coll=None):
    frames = frames or frames_of(shot)
    xs = np.linspace(-2.75, 2.35, 220)
    ys = P.crack_y(xs)
    w = P.crack_w(xs)
    pts = [(x, y, float(P.terrain_at(x, y)) - .012) for x, y, ww in zip(xs, ys, w)]
    cu = bpy.data.curves.new("CrackThread", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p_, (x, y, z), ww in zip(sp.points, pts, w):
        p_.co = (x, y, z, 1)
        p_.radius = max(ww / .009, .02)
    cu.bevel_depth = .0009
    cu.bevel_resolution = 2
    m = bpy.data.materials.new("PL_CrackThread")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    k = NK(nt)
    ck = k.attr("pl_crack", "VIEW_LAYER")
    em = k.n("ShaderNodeEmission", ins={"Color": (1., .55, .2), "Strength": k.mul(ck, 12.)})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(em.outputs[0], o.inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    npx.write_aov(m, "amber", socket=k.comb(0, k.m("MINIMUM", ck, 1.), 0))
    npx.write_aov(m, "local_arc", value=.8)
    cu.materials.append(m)
    ob = bpy.data.objects.new("CrackThread", cu)
    (coll or scene.collection).objects.link(ob)
    ob.visible_shadow = False
    n = len(xs)
    vs, fs = [], []
    dy = np.gradient(ys, xs)
    for x, y, d in zip(xs, ys, dy):
        nx, ny = -d / math.hypot(1, d), 1 / math.hypot(1, d)
        for o in (-.08, 0., .08):
            px_, py_ = x + nx * o, y + ny * o
            vs.append((px_, py_, float(P.terrain_at(px_, py_)) + .002))
    for i in range(n - 1):
        for j in range(2):
            a = i * 3 + j
            fs.append((a, a + 3, a + 4, a + 1))
    me = bpy.data.meshes.new("CrackGlowRibbon")
    me.from_pydata(vs, [], fs)
    uv = me.attributes.new("across", "FLOAT", "POINT")
    uv.data.foreach_set("value", [o for _ in range(n) for o in (-1., 0., 1.)])
    wv = me.attributes.new("width", "FLOAT", "POINT")
    wv.data.foreach_set("value", [float(ww) for ww in w for _ in range(3)])
    gm = bpy.data.materials.new("PL_CrackGlow")
    gm.use_nodes = True
    gm.cycles.emission_sampling = "NONE"
    nt = gm.node_tree
    nt.nodes.clear()
    k = NK(nt)
    ck = k.attr("pl_crack", "VIEW_LAYER")
    acr = k.m("ABSOLUTE", k.attr("across"))
    on = k.m("GREATER_THAN", k.attr("width"), .0006)
    glow = k.mul(k.m("EXPONENT", k.mul(acr, -9.)), ck, on)
    em = k.n("ShaderNodeEmission", ins={"Color": (1., .58, .22), "Strength": k.mul(glow, 1.1)})
    tr = k.n("ShaderNodeBsdfTransparent")
    ad = k.n("ShaderNodeAddShader")
    k.link(tr.outputs[0], ad.inputs[0])
    k.link(em.outputs[0], ad.inputs[1])
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(ad.outputs[0], o.inputs["Surface"])
    npx.write_aov(gm, "amber", socket=k.comb(0, k.m("MINIMUM", k.mul(glow, .5), 1.), 0))
    npx.write_aov(gm, "local_arc", socket=k.m("MINIMUM", k.mul(glow, .55), .8))
    me.materials.append(gm)
    ro = bpy.data.objects.new("CrackGlowRibbon", me)
    (coll or scene.collection).objects.link(ro)
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(ro, attr, False)
    lights = []
    for x in np.linspace(-2.2, 1.9, 9):
        y = float(P.crack_y(x))
        la = bpy.data.lights.new("CrackGlow", "POINT")
        la.color = (1., .6, .28)
        la.shadow_soft_size = .006
        lo = bpy.data.objects.new("CrackGlow", la)
        lo.location = (x, y, float(P.terrain_at(x, y)) - .006)
        (coll or scene.collection).objects.link(lo)
        wgt = float(1 - P.sstep(1.4, 2.6, abs(x + .2)))
        lights.append((la, wgt))
    for f in frames:
        ck = P.crack_k(f)
        for la, wgt in lights:
            key(la, "energy", .35 * ck * wgt, f)
    for la, _ in lights:
        _linear(la)
    return ob


def add_grains(scene, shot, lo, hi, count, coll=None):
    ng = bpy.data.node_groups.new("PL_Grains_" + shot, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    k = NK(ng)
    gout = k.n("NodeGroupOutput")
    idx = k.out(k.n("GeometryNodeInputIndex"), 0)
    t = k.out(k.n("GeometryNodeInputSceneTime"), "Seconds")

    def rnd(a, b, seed, vec=False):
        nd = k.n("FunctionNodeRandomValue", data_type="FLOAT_VECTOR" if vec else "FLOAT",
                 ins={"Min": a, "Max": b, "ID": idx, "Seed": seed})
        return nd.outputs[0]

    size = [hi[i] - lo[i] for i in range(2)]
    base = rnd((lo[0], lo[1], 0), (hi[0], hi[1], 0), 1, True)
    sp = rnd(3.2, 4.0, 2)
    gust = k.add(.75, k.mul(.25, k.m("SINE", k.add(k.mul(t, 1.3), rnd(0, 6.28, 3)))))
    drift = k.mul(t, sp, gust)
    p = k.vm("ADD", base, k.vm("SCALE", (P.WIND[0], P.WIND[1], 0), scale=drift))
    p = k.vm("WRAP", p, (hi[0], hi[1], 1e6), (lo[0], lo[1], -1e6))
    px, py, _ = k.sep(p)
    edge = k.m("MINIMUM", k.m("MINIMUM", k.m("SUBTRACT", px, lo[0]), k.m("SUBTRACT", hi[0], px)),
               k.m("MINIMUM", k.m("SUBTRACT", py, lo[1]), k.m("SUBTRACT", hi[1], py)))
    fade = k.sstep(0., .4, edge)
    h = k.m("MINIMUM", k.mul(-.42, k.m("LOGARITHM", k.m("MAXIMUM", rnd(0., 1., 4), 1e-4), math.e)), 1.8)
    bob = k.mul(.05, k.m("SINE", k.add(k.mul(t, rnd(2., 5., 5)), rnd(0, 6.28, 6))))
    gz = k.mul(.9, k.sstep(13.5, 20.5, py))
    pos = k.comb(px, py, k.add(gz, h, bob, .004))
    rad = k.mul(rnd(.00035, .0011, 7), fade, k.m("SUBTRACT", 1, k.sstep(1.2, 1.8, h)))
    pts = k.n("GeometryNodePoints", ins={"Count": count, "Position": pos, "Radius": rad})
    mat = bpy.data.materials.get("PL_Grain")
    sm = k.n("GeometryNodeSetMaterial", ins={"Geometry": pts.outputs[0], "Material": mat})
    k.link(sm.outputs[0], gout.inputs[0])
    me = bpy.data.meshes.new("Grains")
    ob = bpy.data.objects.new("Grains", me)
    (coll or scene.collection).objects.link(ob)
    md = ob.modifiers.new("Grains", "NODES")
    md.node_group = ng
    md.show_viewport = False
    return ob


SENSOR_W = 36.0
HALF_H = SENSOR_W * 9 / 16 / 2
HANDHELD = {"A1": .12, "A2": .12, "A3": .12, "A4": .08}


def add_camera(scene, shot, rig=None, frames=None, focus=None):
    frames = frames or frames_of(shot)
    cd = bpy.data.cameras.new("CAM")
    cam = bpy.data.objects.new("CAM", cd)
    crig = bpy.data.objects.new("CAM_rig", None)
    for o in (crig, cam):
        scene.collection.objects.link(o)
    cam.parent = crig
    scene.camera = cam
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = SENSOR_W
    cd.sensor_height = SENSOR_W * 9 / 16
    cd.clip_start = .03
    cd.clip_end = 60000.
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = FSTOP[shot]
    cd.dof.aperture_blades = 7
    fe = bpy.data.objects.new("CAM_focus", None)
    scene.collection.objects.link(fe)
    cd.dof.focus_object = fe
    if focus is None and rig is not None:
        con = fe.constraints.new("COPY_LOCATION")
        con.target, con.subtarget, con.head_tail = rig, "head", .4
    crig.rotation_mode = "QUATERNION"
    prev = None
    for f in frames:
        p, t, foc = P.camera(f, shot)
        p, t = mathutils.Vector(p), mathutils.Vector(t)
        q = (t - p).to_track_quat("-Z", "Y")
        if prev is not None and prev.dot(q) < 0:
            q.negate()
        prev = q
        key(crig, "location", p, f)
        key(crig, "rotation_quaternion", q, f)
        key(cd, "lens", foc * HALF_H, f)
        if focus is not None:
            key(fe, "location", mathutils.Vector(focus(f)), f)
        elif rig is None:
            key(fe, "location", mathutils.Vector((0., P.fig_y(f), float(P.terrain_at(0., P.fig_y(f))) + 1.5)), f)
    _linear(crig)
    _linear(cd)
    import noise_cam as ncam
    ncam.handheld(cam, amp_deg=HANDHELD[shot], seed=int(shot[1]), frames=(frames[0], frames[-1]))
    return cam


def add_char(scene, shot, frames=None):
    frames = frames or frames_of(shot)
    try:
        import noise_char as nc
        rig = nc.add_man(scene=scene, name="MAN", h=0.0, collection="CHAR", lod="hero", rot_z=math.pi)
    except Exception as e:
        print("CHAR: not available:", e)
        return None
    path = os.path.join(P.BL, "assets/motions/A.blend")
    if os.path.exists(path):
        sys.path.insert(0, os.path.join(P.OPEN, "shader/char/blender"))
        import motion_fit as mf
        act = mf.load_action(path, "A")
        mf.set_action(rig, act)
        rig.location.z = -.008
    else:
        print("CHAR: no motion yet (assets/motions/A.blend): standing stand-in, moved along the path")
        for f in frames:
            y = P.fig_y(f)
            rig.location = (0., y, float(P.terrain_at(0., y)))
            rig.keyframe_insert("location", frame=f)
    print("CHAR: noise-man asset with heart:", "heart" in rig.keys())
    for f in frames:
        nc.set_state(rig, frame=f, h=0.0, bead=float(P.speck(f)))
    npx.mark_figures(bpy.data.collections["CHAR"])
    la = bpy.data.lights.new("SpeckSpill", "POINT")
    la.color = (1., .55, .2)
    la.shadow_soft_size = .006
    lo = bpy.data.objects.new("SpeckSpill", la)
    bpy.data.collections["CHAR"].objects.link(lo)
    if "bead" in rig.data.bones:
        lo.parent = rig
        lo.parent_type = "BONE"
        lo.parent_bone = "bead"
        lo.location = (0, -.02, 0)
    for f in frames:
        key(la, "energy", .05 * P.speck(f), f)
    _linear(la)
    return rig


def render_settings(scene, shot):
    npx.setup(scene, shot, resolution=(1920, 1080))
    c = scene.cycles
    c.samples = 96
    c.use_adaptive_sampling = True
    c.adaptive_threshold = .04
    c.adaptive_min_samples = 16
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 6
    c.diffuse_bounces = 3
    c.glossy_bounces = 2
    c.transmission_bounces = 4
    c.volume_bounces = 1
    c.transparent_max_bounces = 12
    c.sample_clamp_indirect = 6.
    c.caustics_reflective = c.caustics_refractive = False
    c.max_subdivisions = 10
    c.volume_step_rate = 2.
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = .5
    scene.render.use_persistent_data = True
    a, b = P.SHOTS[shot]
    p, t, foc = P.camera((a + b) // 2, shot)
    dc = bpy.data.cameras.new("DICE_CAM")
    dc.sensor_fit, dc.sensor_width, dc.lens = "HORIZONTAL", SENSOR_W, foc * HALF_H
    do = bpy.data.objects.new("DICE_CAM", dc)
    do.location = p
    do.rotation_euler = (mathutils.Vector(t) - mathutils.Vector(p)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(do)
    c.dicing_camera = do
    c.offscreen_dicing_scale = 8.


def _link(path, cname):
    if not os.path.exists(path):
        return None
    with bpy.data.libraries.load(path, link=True) as (src, dst):
        if cname not in src.collections:
            return None
        dst.collections = [cname]
    return dst.collections[0]


def link_set(scene, shot):
    want = SET_COLLS + SHOT_VOLS[shot]
    with bpy.data.libraries.load(P.SET_BLEND, link=True) as (src, dst):
        dst.collections = [c for c in want + ("PLAIN_MACHINE_STANDIN", "PLAIN_RUINS_STANDIN") if c in src.collections]
        dst.materials = [m for m in ("PL_Grain", "PL_DustSheets") if m in src.materials]
    got = {c.name: c for c in dst.collections}
    for n in want:
        scene.collection.children.link(got[n])
    lo, hi = DUST_BOX[shot]
    v = [(lo[0], lo[1], lo[2]), (hi[0], lo[1], lo[2]), (hi[0], hi[1], lo[2]), (lo[0], hi[1], lo[2]),
         (lo[0], lo[1], hi[2]), (hi[0], lo[1], hi[2]), (hi[0], hi[1], hi[2]), (lo[0], hi[1], hi[2])]
    me = bpy.data.meshes.new("DustSheets")
    me.from_pydata(v, [], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    me.materials.append(bpy.data.materials["PL_DustSheets"])
    scene.collection.objects.link(bpy.data.objects.new("DustSheets", me))
    far = bpy.data.collections.new("PLAIN_FAR")
    scene.collection.children.link(far)
    c = _link(MACHINE_BLEND, "MACHINE_EXT")
    if c is None:
        far.children.link(got["PLAIN_MACHINE_STANDIN"])
        print("far: MACHINE_EXT missing -> stand-in")
    else:
        e = bpy.data.objects.new("MACHINE_EXT", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = c
        e.location = P.MACH_POS
        e.rotation_euler = (0, 0, P.MACH_ROT_Z)
        far.objects.link(e)
        print("far: MACHINE_EXT linked")
        sm = _link(MACHINE_BLEND, "MACHINE_SMOKE")
        if sm is not None and SHOT_VOLS[scene.name]:
            vc = bpy.data.collections.new("PLAIN_MACHINE_SMOKE")
            vc["noise_volume"] = 1
            scene.collection.children.link(vc)
            e = bpy.data.objects.new("MACHINE_SMOKE", None)
            e.instance_type = "COLLECTION"
            e.instance_collection = sm
            e.location = P.MACH_POS
            e.rotation_euler = (0, 0, P.MACH_ROT_Z)
            vc.objects.link(e)
    if shot != "A4":
        return
    c = _link(RUINS_BLEND, "RUINS_FAR")
    if c is None:
        far.children.link(got["PLAIN_RUINS_STANDIN"])
        print("far: RUINS_FAR missing -> stand-in")
        return
    sink = {"ARCH1": -.35, "ARCH2": -.35, "ARCADE": -.6}
    for ch in c.children:
        name = ch.name.replace("RUINS_FAR_", "")
        src = next((o for o in ch.objects), None)
        if src is None:
            continue
        x, y = src.location[0], src.location[1]
        e = bpy.data.objects.new("far_" + name, None)
        e.instance_type = "COLLECTION"
        e.instance_collection = ch
        e.location = (0, 0, float(P.terrain_at(x, y)) + sink.get(name, 0.))
        far.objects.link(e)
        print("far: RUINS_FAR", name, "at", round(x, 1), round(y, 1), "z", round(e.location[2], 2))


def add_anchors(scene, shot, rig, coll):
    def empty(name, loc):
        e = bpy.data.objects.new(name, None)
        e.location = loc
        coll.objects.link(e)
        return e
    a = {"MAN": rig} if rig is not None else {}
    sun = empty("SUN", (0, 0, 0))
    for f in frames_of(shot):
        el = max(P.state(f, shot)["sunEl"], P.horizon_el((0., P.fig_y(f), 1.5), P.SUN_AZ) + .0015)
        key(sun, "location", mathutils.Vector(P.az_el_dir(P.SUN_AZ, el)) * 2000., f)
    _linear(sun)
    hz = P.horizon_el((0., 0., 1.5), 0.)
    a["SUN"] = sun
    a["HORIZON"] = a["LINE"] = empty("HORIZON", (0., 2000., 1.5 + 2000. * math.tan(hz)))
    _, tip, _ = P.touch()
    a["CRACK"] = empty("CRACK", tip)
    a["MACHINE"] = empty("MACHINE", (P.MACH_POS[0], P.MACH_POS[1], 140.))
    a["RUINS"] = empty("RUINS", (2.5, 92., float(P.terrain_at(2.5, 92.)) + 5.))
    return a


def add_lens_scrub(scene, cam, f0, f1, coll, seed=41):
    rng = np.random.default_rng(seed)
    m = bpy.data.materials.new("PL_DryStalk")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.50, .45, .36, 1)
    b.inputs["Roughness"].default_value = .8
    wood = bpy.data.materials.new("PL_OldPost")
    wood.use_nodes = True
    wb = wood.node_tree.nodes["Principled BSDF"]
    wb.inputs["Base Color"].default_value = (.34, .31, .27, 1)
    wb.inputs["Roughness"].default_value = .85
    track = []
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        mw = cam.matrix_world.copy()
        track.append((f, mw.translation.copy(), (mw.to_3x3() @ mathutils.Vector((0, 0, -1))).normalized()))
    half_v = math.atan(math.tan(cam.data.angle_x / 2) * 9 / 16)
    ys = [t[1].y for t in track]
    rig = scene.objects["MAN_rig"]

    def post_at(f, cp, x, y, d, H, n, aim=None, r=.05):
        g = float(P.terrain_at(x, y))
        scene.frame_set(f)
        if aim is None:
            aim = rig.matrix_world @ rig.pose.bones["spine03"].head - mathutils.Vector((0, 0, .1))
        dist = max((aim - cp).length, d + .1)
        H = min(H, cp.z + (aim.z - cp.z) * d / dist - g + .15)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r, radius2=r * .84, depth=H)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, H / 2))
        me = bpy.data.meshes.new(f"LensPost{n:02d}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(wood)
        ob = bpy.data.objects.new(f"LensPost{n:02d}", me)
        ob.location = (x, y, g - .15)
        ob.rotation_euler = (rng.normal(0, .07), rng.normal(0, .07), 0)
        coll.objects.link(ob)

    n, fi = 0, int(rng.integers(4, 10))
    while fi < len(track):
        f, cp, fwd = track[fi]
        fi += int(rng.integers(14, 27))
        y = cp.y + rng.normal(0, .05)
        side = mathutils.Vector((fwd.x, fwd.y, 0)).normalized()
        post = rng.random() < .6
        d = rng.uniform(.6, .9) if post else rng.uniform(1.0, 1.5)
        x = cp.x + side.x * d
        g = float(P.terrain_at(x, y))
        pitch = math.asin(max(-1., min(1., fwd.z)))
        bottom = cp.z + d * math.tan(pitch - half_v)
        top = bottom + 2 * d * math.tan(half_v) * rng.uniform(.1, .35) - g
        if post:
            post_at(f, cp, x, y, d, top + .15, n)
            n += 1
            continue
        stems = int(rng.integers(18, 40))
        segs = 8
        hc = bpy.data.hair_curves.new(f"LensScrub{n:02d}")
        heads = int(rng.integers(3, 7))
        hc.add_curves([segs] * stems + [4] * (stems * heads))
        pts, rad = [], []
        tips = []
        for s in range(stems):
            a0, r0 = rng.uniform(0, 2 * math.pi), rng.uniform(0, .04)
            base = np.array((r0 * math.cos(a0), r0 * math.sin(a0), 0.))
            L = top * rng.uniform(.8, 1.05)
            lean = np.array((rng.normal(0, .06), rng.normal(0, .06)))
            for k in range(segs):
                t = k / (segs - 1)
                pts.append(base + np.array((lean[0] * t * L, lean[1] * t * L, t * L)))
                rad.append(.009 * (1 - .6 * t))
            tips.append(pts[-1])
        for tip in tips:
            for h in range(heads):
                az, up = rng.uniform(0, 2 * math.pi), rng.uniform(.3, 1.)
                ln = rng.uniform(.04, .12)
                o = tip - np.array((0, 0, rng.uniform(0, .08)))
                dv = np.array((math.cos(az) * (1 - up * .6), math.sin(az) * (1 - up * .6), up))
                for k in range(4):
                    pts.append(o + dv * ln * k / 3)
                    rad.append(.002 * (1 - .6 * k / 3))
        hc.position_data.foreach_set("vector", np.array(pts, np.float32).ravel())
        ra = hc.attributes.new("radius", "FLOAT", "POINT")
        ra.data.foreach_set("value", np.array(rad, np.float32))
        hc.materials.append(m)
        ob = bpy.data.objects.new(f"LensScrub{n:02d}", hc)
        ob.location = (x, y, g - .01)
        coll.objects.link(ob)
        n += 1
    from bpy_extras.object_utils import world_to_camera_view
    pts = [b for s in "LR" for b in (f"lowerarm02.{s}", f"wrist.{s}", f"finger1-3.{s}", f"finger3-3.{s}",
                                      f"finger5-3.{s}") if b in rig.pose.bones]
    seen = []
    for f, cp, fwd in track:
        scene.frame_set(f)
        pb = rig.pose.bones
        hit = [rig.matrix_world @ p for b in pts for p in (pb[b].head, pb[b].tail)]
        hit = [p for p in hit if (lambda v: 0 <= v.x <= 1 and 0 <= v.y <= 1 and v.z > 0)(
            world_to_camera_view(scene, cam, p))]
        if hit:
            seen.append((f, cp, fwd, max(hit, key=lambda p: p.z)))
    runs, cur = [], []
    for s in seen:
        if cur and s[0] - cur[-1][0] > 2:
            runs.append(cur)
            cur = []
        cur.append(s)
    if cur:
        runs.append(cur)
    for r in runs:
        f, cp, fwd, arm = r[0]
        f, cp, fwd = track[max(0, [t[0] for t in track].index(f) - 2)]
        v = mathutils.Vector((arm.x - cp.x, arm.y - cp.y, 0)).normalized()
        top = mathutils.Vector((arm.x, arm.y, max(s[3].z for s in r) + .15))
        post_at(f, cp, cp.x + v.x * .75, cp.y + v.y * .75, .75, 3., n, aim=top, r=.16)
        n += 1
    print("lens scrub:", n, "pieces along y", round(min(ys), 1), "..", round(max(ys), 1), "; arm covers at",
          [(r[0][0], r[-1][0]) for r in runs])


def build_shot(shot, grains=None, crack=False, focus=None, save=True, scrub=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = shot
    link_set(scene, shot)
    fx = bpy.data.collections.new("SHOT_FX")
    scene.collection.children.link(fx)
    key_props(scene, shot)
    build_world(scene, shot)
    add_key_sun(scene, shot, coll=fx)
    if crack:
        add_crack_light(scene, shot, coll=fx)
    if grains:
        add_grains(scene, shot, *grains, coll=fx)
    rig = add_char(scene, shot)
    render_settings(scene, shot)
    anchors = add_anchors(scene, shot, rig, fx)
    cam = add_camera(scene, shot, rig=rig, focus=focus)
    plan = os.path.join(P.BL, "edit", shot + ".json")
    if os.path.exists(plan) and rig is not None:
        import noise_cam as ncam
        cams = ncam.apply_edit(scene, shot, anchors)
        print("cuts:", ", ".join(cams))
        if scrub:
            for cut, (a, b) in scrub.items():
                add_lens_scrub(scene, cams[cut], a, b, fx)
    else:
        import noise_cam as ncam
        ncam.motion_blur(scene, .5)
    add_line(scene, shot, coll=fx)
    moving = {"Grains", "StepDust"}
    for o in scene.objects:
        if o.name not in moving and not any(c.name.startswith("CHAR") or c.name == "MAN" for c in o.users_collection):
            o.cycles.use_motion_blur = False
    scene.frame_set(P.SHOTS[shot][0])
    if save:
        out = os.path.join(P.BL, "shots", shot + ".blend")
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
        print("saved", out)
    return scene, cam
