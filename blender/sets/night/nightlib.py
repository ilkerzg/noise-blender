import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
BLENDER = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BLENDER / "lib"))
import noise_assets as na
import plants
import stage as st
from nodes import Tree

ASSETS = BLENDER / "assets"
PH = ASSETS / "cc0" / "polyhaven"
SKY_R = 25000.0
VENUS_DIR = (math.cos(math.radians(18)) * math.sin(-.75), math.cos(math.radians(18)) * math.cos(-.75), math.sin(math.radians(18)))
LST0_H = 2.0


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    p = parent or bpy.context.scene.collection
    if c.name not in p.children:
        p.children.link(c)
    return c


def grid_object(name, x0, x1, y0, y1, step, col, hole=None, detail=True, mat=None, keep=None):
    xs = np.arange(x0, x1 + step * .5, step)
    ys = np.arange(y0, y1 + step * .5, step)
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    Z = st.ground(X, Y, detail=detail)
    V = np.stack([X, Y, Z], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1))
    a = (j * nx + i).ravel()
    quads = np.stack([a, a + 1, a + nx + 1, a + nx], -1)
    cx = (xs[i] + step * .5).ravel()
    cy = (ys[j] + step * .5).ravel()
    mask = np.ones(len(quads), dtype=bool)
    if hole is not None:
        mask &= ~((cx > hole[0]) & (cx < hole[1]) & (cy > hole[2]) & (cy < hole[3]))
    if keep is not None:
        mask &= keep(cx, cy)
    quads = quads[mask]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel().astype(np.int32))
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", (np.arange(len(quads)) * 4).astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), dtype=bool))
    me.update(calc_edges=True)
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def append_objects(blend, predicate):
    with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if predicate(n)]
    return [o for o in dst.objects if o is not None]


def air_group():
    ng = bpy.data.node_groups.get("NIGHT_Air")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("NIGHT_Air", "ShaderNodeTree")
    ng.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    ng.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    T = Tree(ng)
    gi, go = T.n("NodeGroupInput"), T.n("NodeGroupOutput")
    cam = T.n("ShaderNodeCameraData")
    lp = T.n("ShaderNodeLightPath")
    dens = T.value(1 / 900, "Density")
    haze = T.rgb((.06, .07, .1), "Haze")
    k = T.math("MULTIPLY", (cam, "View Distance"), dens)
    e = T.math("EXPONENT", T.math("MULTIPLY", k, -1.0))
    fog = T.math("MULTIPLY", T.math("SUBTRACT", 1.0, e), (lp, "Is Camera Ray"))
    em = T.n("ShaderNodeEmission")
    T.link(haze, (em, "Color"))
    mx = T.n("ShaderNodeMixShader")
    T.link(fog, (mx, "Fac"))
    T.link((gi, 0), mx.inputs[1])
    T.link((em, 0), mx.inputs[2])
    T.link((mx, 0), (go, 0))
    return ng


def spill_group():
    ng = bpy.data.node_groups.get("NIGHT_Spill")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("NIGHT_Spill", "ShaderNodeTree")
    ng.interface.new_socket("Spill", in_out="OUTPUT", socket_type="NodeSocketColor")
    T = Tree(ng)
    go = T.n("NodeGroupOutput")
    tc = T.n("ShaderNodeTexCoord", name="BeadCoord")
    lvl = T.value(0.0, "Level")
    d = T.vmath("LENGTH", (tc, "Object"))
    g = T.math("MULTIPLY", T.math("EXPONENT", T.math("MULTIPLY", d, -5.0)), .35)
    g = T.math("MULTIPLY", g, lvl)
    cc = T.n("ShaderNodeCombineColor")
    T.link(g, (cc, "Green"))
    T.link((cc, 0), (go, 0))
    return ng


def finish_material(m, spill=True):
    nt = m.node_tree
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if out is None or "NIGHT_Air" in nt.nodes:
        return m
    src = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = air_group()
    g.name = "NIGHT_Air"
    g.location = out.location.x - 150, out.location.y + 150
    if src:
        nt.links.new(src, g.inputs[0])
    nt.links.new(g.outputs[0], out.inputs["Surface"])
    if spill:
        s = nt.nodes.new("ShaderNodeGroup")
        s.node_tree = spill_group()
        s.name = "NIGHT_Spill"
        s.location = out.location.x - 150, out.location.y - 250
        aov = nt.nodes.new("ShaderNodeOutputAOV")
        aov.name = aov.label = "NOISE_AOV_amber"
        aov.aov_name = "amber"
        aov.location = out.location.x, out.location.y - 250
        nt.links.new(s.outputs[0], aov.inputs["Color"])
    return m


def _tex(T, path, colour, vec, proj="FLAT"):
    t = T.n("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(path), check_existing=True)
    t.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    t.projection = proj
    if vec is not None:
        T.link(vec, (t, "Vector"))
    return t


def ground_material():
    m = bpy.data.materials.get("NIGHT_Ground")
    if m:
        return m
    m = bpy.data.materials.new("NIGHT_Ground")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputMaterial")
    bsdf = T.n("ShaderNodeBsdfPrincipled")
    T.link((bsdf, 0), (out, "Surface"))
    tc = T.n("ShaderNodeTexCoord")
    soil = na.fetch("ph:forrest_ground_01", "2k")["maps"]
    sand = na.fetch("ph:coast_sand_01", "2k")["maps"]
    far = na.fetch("ph:aerial_grass_rock", "2k")["maps"]
    m1 = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (m1, "Vector")); T.set(m1, "Scale", (1 / 1.8,) * 3)
    m2 = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (m2, "Vector")); T.set(m2, "Scale", (1 / 2.9,) * 3)
    T.set(m2, "Rotation", (0, 0, 1.1)); T.set(m2, "Location", (.37, .81, 0))
    ms = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (ms, "Vector")); T.set(ms, "Scale", (1 / 2.5,) * 3)
    mf = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (mf, "Vector")); T.set(mf, "Scale", (1 / 35.,) * 3)
    sep = T.n("ShaderNodeSeparateXYZ"); T.link((tc, "Object"), (sep, 0))
    nz = T.n("ShaderNodeTexNoise"); T.link((tc, "Object"), (nz, "Vector")); T.set(nz, "Scale", .35); T.set(nz, "Detail", 4.)
    lay = T.srange((nz, "Fac"), .42, .58)
    nz2 = T.n("ShaderNodeTexNoise"); T.link((tc, "Object"), (nz2, "Vector")); T.set(nz2, "Scale", .08)
    xr = T.math("ADD", (sep, "X"), T.math("MULTIPLY", T.math("SUBTRACT", (nz2, "Fac"), .5), 14.))
    sandk = T.srange(xr, 46., 58., interp="SMOOTHSTEP")
    cols, rghs, nrms, hs = [], [], [], []
    for maps, mp in ((soil, m1), (soil, m2), (sand, ms), (far, mf)):
        cols.append((_tex(T, maps["color"], True, (mp, 0)), "Color"))
        rghs.append((_tex(T, maps["rough"], False, (mp, 0)), "Color"))
        nrms.append((_tex(T, maps["normal"], False, (mp, 0)), "Color"))
        hs.append((_tex(T, maps["disp"], False, (mp, 0)), "Color"))
    cam = T.n("ShaderNodeCameraData")
    fark = T.srange((cam, "View Distance"), 35., 90., interp="SMOOTHSTEP")

    def blend(lst):
        a = T.mix(lst[0], lst[1], lay)
        a = T.mix(a, lst[3], fark)
        return T.mix(a, lst[2], sandk)
    col = blend(cols)
    col = T.mix(col, (.55, .52, .48), 1.0, blend="MULTIPLY")
    T.link(col, (bsdf, "Base Color"))
    T.link(blend(rghs), (bsdf, "Roughness"))
    nm = T.n("ShaderNodeNormalMap"); T.link(blend(nrms), (nm, "Color"))
    bump = T.n("ShaderNodeBump"); T.set(bump, "Strength", .6); T.set(bump, "Distance", .02)
    T.link(blend(hs), (bump, "Height")); T.link((nm, 0), (bump, "Normal"))
    T.link((bump, 0), (bsdf, "Normal"))
    return finish_material(m)


def ground_far_material():
    m = bpy.data.materials.get("NIGHT_GroundFar")
    if m:
        return m
    m = bpy.data.materials.new("NIGHT_GroundFar")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputMaterial")
    bsdf = T.n("ShaderNodeBsdfPrincipled")
    T.link((bsdf, 0), (out, "Surface"))
    tc = T.n("ShaderNodeTexCoord")
    far = na.fetch("ph:aerial_grass_rock", "2k")["maps"]
    sand = na.fetch("ph:coast_sand_01", "2k")["maps"]
    mf = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (mf, "Vector")); T.set(mf, "Scale", (1 / 40.,) * 3)
    ms = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (ms, "Vector")); T.set(ms, "Scale", (1 / 6.,) * 3)
    c1 = _tex(T, far["color"], True, (mf, 0))
    c2 = _tex(T, sand["color"], True, (ms, 0))
    nz = T.n("ShaderNodeTexNoise"); T.link((tc, "Object"), (nz, "Vector")); T.set(nz, "Scale", .01); T.set(nz, "Detail", 6.)
    tint = T.mix((.16, .16, .08), (.09, .12, .05), (nz, "Fac"))
    canopy = T.mix((c1, "Color"), tint, .65, blend="OVERLAY")
    canopy = T.mix(canopy, tint, .5)
    fields = T.n("ShaderNodeTexVoronoi", feature="F1")
    T.link((tc, "Object"), (fields, "Vector")); T.set(fields, "Scale", .006); T.set(fields, "Randomness", .9)
    canopy = T.mix(canopy, T.mix(canopy, (.06, .07, .035), .6), T.srange((fields, "Color"), .3, .9), blend="MIX")
    streak_m = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (streak_m, "Vector")); T.set(streak_m, "Scale", (.05, .006, .05))
    streak = T.n("ShaderNodeTexNoise"); T.link((streak_m, 0), (streak, "Vector")); T.set(streak, "Scale", 4.0); T.set(streak, "Detail", 3.)
    canopy = T.mix(canopy, (.22, .2, .11), T.math("MULTIPLY", T.srange((streak, "Fac"), .5, .75), .35))
    scrub = T.n("ShaderNodeTexNoise"); T.link((tc, "Object"), (scrub, "Vector")); T.set(scrub, "Scale", .08); T.set(scrub, "Detail", 6.)
    hol = T.srange((sep0 := T.n("ShaderNodeSeparateXYZ"), "Z"), -14.0, -6.0, 1.0, 0.0)
    T.link((tc, "Object"), (sep0, 0))
    canopy = T.mix(canopy, (.025, .035, .02), T.math("MULTIPLY", T.srange((scrub, "Fac"), .55, .7), T.math("ADD", .3, T.math("MULTIPLY", hol, .7))))
    sep = T.n("ShaderNodeSeparateXYZ"); T.link((tc, "Object"), (sep, 0))
    sandk = T.srange((sep, "X"), 50., 70., interp="SMOOTHSTEP")
    lowk = T.srange((sep, "Z"), -18., -21.5, interp="SMOOTHSTEP")
    sk = T.math("MAXIMUM", sandk, lowk)
    col = T.mix(canopy, (c2, "Color"), sk)
    T.link(col, (bsdf, "Base Color"))
    T.set(bsdf, "Roughness", .85)
    nm = T.n("ShaderNodeNormalMap"); T.link((_tex(T, far["normal"], False, (mf, 0)), "Color"), (nm, "Color"))
    bump = T.n("ShaderNodeBump"); T.set(bump, "Strength", .35); T.set(bump, "Distance", .4)
    T.link((scrub, "Fac"), (bump, "Height")); T.link((nm, 0), (bump, "Normal"))
    T.link((bump, 0), (bsdf, "Normal"))
    T.set(bsdf, "Sheen Weight", .3); T.set(bsdf, "Sheen Roughness", .4)
    return finish_material(m)


def plant_materials():
    if "NP_blade" in bpy.data.materials:
        return {k: bpy.data.materials["NP_" + k] for k in
                ("blade", "dry", "stem", "seed", "petal", "disc", "clover", "bell", "achene", "pappus")}
    wet = bpy.data.node_groups.get("NIGHT_Wet") or _wet_group()

    def mk(name, base, tip, rough=.5, trans=.35, sss=0.0, var=.25, sheen=0.0, alpha=1.0):
        m = bpy.data.materials.new("NP_" + name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        T = Tree(nt)
        out = T.n("ShaderNodeOutputMaterial")
        uv = T.n("ShaderNodeUVMap")
        sep = T.n("ShaderNodeSeparateXYZ"); T.link((uv, 0), (sep, 0))
        at = T.n("ShaderNodeAttribute", attribute_name="bl", attribute_type="GEOMETRY")
        oi = T.n("ShaderNodeObjectInfo")
        r = T.math("FRACT", T.math("ADD", (at, "Fac"), T.math("MULTIPLY", (oi, "Random"), 3.17)))
        col = T.mix(base, tip, T.math("POWER", (sep, "Y"), 1.6))
        hsv = T.n("ShaderNodeHueSaturation")
        T.link(col, (hsv, "Color"))
        T.link(T.math("ADD", .5, T.math("MULTIPLY", T.math("SUBTRACT", r, .5), var * .12)), (hsv, "Hue"))
        T.link(T.math("ADD", .85, T.math("MULTIPLY", r, var * .6)), (hsv, "Saturation"))
        T.link(T.math("ADD", .75, T.math("MULTIPLY", r, var * 1.6)), (hsv, "Value"))
        b = T.n("ShaderNodeBsdfPrincipled")
        T.link((hsv, 0), (b, "Base Color"))
        T.set(b, "Roughness", rough)
        if sheen:
            T.set(b, "Sheen Weight", sheen)
        g = T.n("ShaderNodeGroup"); g.node_tree = wet
        T.link((g, "Coat"), (b, "Coat Weight"))
        T.link((g, "Normal"), (b, "Coat Normal"))
        T.set(b, "Coat Roughness", .03)
        shader = (b, 0)
        if trans > 0:
            tr = T.n("ShaderNodeBsdfTranslucent")
            tcol = T.mix((hsv, 0), (1.0, .95, .5), .15)
            T.link(tcol, (tr, "Color"))
            mx = T.n("ShaderNodeMixShader")
            T.set(mx, "Fac", trans)
            T.link(shader, mx.inputs[1]); T.link((tr, 0), mx.inputs[2])
            shader = (mx, 0)
        if alpha < 1:
            tp = T.n("ShaderNodeBsdfTransparent")
            mx = T.n("ShaderNodeMixShader")
            T.set(mx, "Fac", 1 - alpha)
            T.link(shader, mx.inputs[1]); T.link((tp, 0), mx.inputs[2])
            shader = (mx, 0)
        T.link(shader, (out, "Surface"))
        return finish_material(m)

    M = {
        "blade": mk("blade", (.055, .1, .028), (.38, .35, .15), rough=.42, trans=.4),
        "dry": mk("dry", (.2, .16, .07), (.55, .46, .26), rough=.55, trans=.3, var=.4),
        "stem": mk("stem", (.07, .09, .03), (.42, .36, .18), rough=.5, trans=.25),
        "seed": mk("seed", (.32, .25, .12), (.5, .4, .25), rough=.6, trans=.3, sheen=.4, var=.5),
        "petal": mk("petal", (.82, .82, .78), (.9, .9, .86), rough=.45, trans=.45, var=.08),
        "disc": mk("disc", (.75, .45, .02), (.85, .55, .04), rough=.6, trans=.1, var=.1),
        "clover": mk("clover", (.55, .2, .35), (.75, .4, .55), rough=.5, trans=.3, var=.2),
        "bell": mk("bell", (.25, .25, .65), (.4, .38, .8), rough=.4, trans=.45, var=.15),
        "achene": mk("achene", (.18, .12, .07), (.25, .18, .1), rough=.6, trans=.0),
        "pappus": mk("pappus", (.85, .85, .82), (.95, .95, .92), rough=.35, trans=.5, sheen=.8, var=.05),
    }
    return M


def _wet_group():
    ng = bpy.data.node_groups.new("NIGHT_Wet", "ShaderNodeTree")
    ng.interface.new_socket("Coat", in_out="OUTPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("Normal", in_out="OUTPUT", socket_type="NodeSocketVector")
    T = Tree(ng)
    go = T.n("NodeGroupOutput")
    wet = T.value(0.0, "Wet")
    tc = T.n("ShaderNodeTexCoord")
    vo = T.n("ShaderNodeTexVoronoi", feature="F1")
    T.link((tc, "Object"), (vo, "Vector"))
    T.set(vo, "Scale", 900.0)
    dome = T.srange((vo, "Distance"), .32, .0, 0.0, 1.0, interp="SMOOTHSTEP")
    sel = T.n("ShaderNodeTexNoise"); T.link((tc, "Object"), (sel, "Vector")); T.set(sel, "Scale", 40.0)
    k = T.math("MULTIPLY", T.math("MULTIPLY", dome, T.srange((sel, "Fac"), .45, .6)), wet)
    T.link(k, (go, "Coat"))
    bump = T.n("ShaderNodeBump"); T.set(bump, "Strength", 1.0); T.set(bump, "Distance", .0006)
    T.link(dome, (bump, "Height"))
    T.link((bump, 0), (go, "Normal"))
    return ng


def water_material():
    m = bpy.data.materials.get("NIGHT_Dew")
    if m:
        return m
    m = bpy.data.materials.new("NIGHT_Dew")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (1, 1, 1, 1)
    b.inputs["Roughness"].default_value = .0
    b.inputs["IOR"].default_value = 1.333
    b.inputs["Transmission Weight"].default_value = 1.0
    return finish_material(m, spill=False)


def sea_material():
    m = bpy.data.materials.get("NIGHT_FarSea")
    if m:
        return m
    m = bpy.data.materials.new("NIGHT_FarSea")
    m.use_nodes = True
    nt = m.node_tree
    T = Tree(nt)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.004, .012, .016, 1)
    b.inputs["Roughness"].default_value = .06
    b.inputs["IOR"].default_value = 1.333
    tc = T.n("ShaderNodeTexCoord")
    mp = T.n("ShaderNodeMapping"); T.link((tc, "Object"), (mp, "Vector")); T.set(mp, "Scale", (1 / 3., 1 / 9., 1))
    nz = T.n("ShaderNodeTexNoise"); T.link((mp, 0), (nz, "Vector")); T.set(nz, "Scale", 1.0); T.set(nz, "Detail", 8.)
    bump = T.n("ShaderNodeBump"); T.set(bump, "Strength", .25); T.link((nz, "Fac"), (bump, "Height"))
    T.link((bump, 0), (b, "Normal"))
    return finish_material(m, spill=False)


def _socket(ng, name, typ, default=None, mn=None, mx=None):
    s = ng.interface.new_socket(name, in_out="INPUT", socket_type=typ)
    if default is not None:
        s.default_value = default
    if mn is not None:
        s.min_value = mn
    if mx is not None:
        s.max_value = mx
    return s


MEADOW_CUTS = 4


def meadow_group(static=False):
    name = "NIGHT_MeadowStatic" if static else "NIGHT_Meadow"
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    _socket(ng, "Geometry", "NodeSocketGeometry")
    _socket(ng, "Terrain", "NodeSocketObject")
    _socket(ng, "Density", "NodeSocketFloat", 22.0, 0, 200)
    for k in ("Grass", "Stems", "Flowers", "Filler", "Stones", "Dune"):
        _socket(ng, k, "NodeSocketCollection")
    _socket(ng, "Tall", "NodeSocketFloat", 1.0, 0, 3)
    _socket(ng, "Seed", "NodeSocketInt", 0)
    if static:
        _socket(ng, "Hole", "NodeSocketObject")
        for i in range(MEADOW_CUTS):
            _socket(ng, f"Cut{i}", "NodeSocketObject")
            _socket(ng, f"R0_{i}", "NodeSocketFloat", 0.0, 0, 100)
            _socket(ng, f"Cull{i}", "NodeSocketFloat", .45, -1, 1)
            _socket(ng, f"Near{i}", "NodeSocketFloat", 5.0, 0, 100)
    else:
        _socket(ng, "R0", "NodeSocketFloat", 6.0, .5, 100)
        _socket(ng, "CullCos", "NodeSocketFloat", .45, -1, 1)
        _socket(ng, "Flat", "NodeSocketObject")
        _socket(ng, "FlatK", "NodeSocketFloat", 0.0, 0, 1)
        _socket(ng, "Trail", "NodeSocketObject")
        _socket(ng, "TrailK", "NodeSocketFloat", 0.0, 0, 1)
        _socket(ng, "Wind", "NodeSocketFloat", .06, 0, 1)
        _socket(ng, "DewAt", "NodeSocketObject")
        _socket(ng, "DewR", "NodeSocketFloat", 0.0, 0, 10)
        _socket(ng, "DewDensity", "NodeSocketFloat", 400.0, 0, 100000)
        _socket(ng, "DewMat", "NodeSocketMaterial")
    T = Tree(ng)
    gi = T.n("NodeGroupInput")
    go = T.n("NodeGroupOutput")
    G = lambda k: (gi, k)
    ter = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    T.link(G("Terrain"), (ter, "Object"))
    TER = (ter, "Geometry")
    pos = T.n("GeometryNodeInputPosition")

    def cam_lod(cam_ob, r0, cull, near):
        cam = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL")
        T.link(cam_ob, (cam, "Object"))
        v = T.vmath("SUBTRACT", (pos, 0), (cam, "Location"))
        dist = T.vmath("LENGTH", v)
        fwd = T.n("FunctionNodeRotateVector")
        T.set(fwd, "Vector", (0, 0, -1))
        T.link((cam, "Rotation"), (fwd, "Rotation"))
        cosang = T.vmath("DOT_PRODUCT", T.vmath("NORMALIZE", v), (fwd, 0))
        incone = T.math("MAXIMUM", T.math("GREATER_THAN", cosang, cull), T.math("LESS_THAN", dist, near))
        r0s = T.math("MAXIMUM", r0, .001)
        dr = T.math("DIVIDE", T.math("MAXIMUM", T.math("SUBTRACT", dist, r0s), 0.0), r0s)
        lod = T.math("DIVIDE", 1.0, T.math("POWER", T.math("ADD", 1.0, dr), 2.5))
        lod = T.math("MULTIPLY", lod, T.math("LESS_THAN", dist, T.math("MULTIPLY", r0s, 20.0)))
        lod = T.math("MULTIPLY", lod, T.math("GREATER_THAN", r0, .0005))
        return T.math("MULTIPLY", incone, lod)

    if static:
        prox = T.n("GeometryNodeProximity", target_element="FACES")
        hole = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL")
        T.link(G("Hole"), (hole, "Object"))
        T.link((hole, "Geometry"), (prox, "Geometry"))
        hsize = T.n("GeometryNodeAttributeDomainSize", component="MESH")
        T.link((hole, "Geometry"), (hsize, "Geometry"))
        inside = T.math("MULTIPLY", T.math("LESS_THAN", (prox, "Distance"), .02),
                        T.math("GREATER_THAN", (hsize, "Face Count"), 0))
        dg_ = T.n("GeometryNodeDeleteGeometry", domain="FACE")
        T.link(TER, (dg_, "Geometry"))
        T.link(inside, (dg_, "Selection"))
        TER = (dg_, "Geometry")
        lod = None
        for i in range(MEADOW_CUTS):
            li = cam_lod(G(f"Cut{i}"), G(f"R0_{i}"), G(f"Cull{i}"), G(f"Near{i}"))
            lod = li if lod is None else T.math("MAXIMUM", lod, li)
        base0 = lod
    else:
        acam = T.n("GeometryNodeInputActiveCamera")
        lod = cam_lod((acam, 0), G("R0"), G("CullCos"), 5.0)
        base0 = lod
    sep = T.n("ShaderNodeSeparateXYZ"); T.link((pos, 0), (sep, 0))
    nzs = T.n("ShaderNodeTexNoise"); T.link((pos, 0), (nzs, "Vector")); T.set(nzs, "Scale", .08)
    xr = T.math("ADD", (sep, "X"), T.math("MULTIPLY", T.math("SUBTRACT", (nzs, "Fac"), .5), 14.0))
    sand = T.srange(xr, 46.0, 58.0, interp="SMOOTHSTEP")
    grassland = T.math("SUBTRACT", 1.0, sand)
    edge = T.math("MULTIPLY", T.srange(T.math("ABSOLUTE", (sep, "Y")), 58.0, 48.0, interp="SMOOTHSTEP"),
                  T.srange((sep, "X"), -395.0, -330.0, interp="SMOOTHSTEP"))
    patch = T.n("ShaderNodeTexNoise"); T.link((pos, 0), (patch, "Vector")); T.set(patch, "Scale", .35); T.set(patch, "Detail", 3.)
    patchk = T.srange((patch, "Fac"), .3, .7)
    base = T.math("MULTIPLY", base0, edge)

    tall = T.n("ShaderNodeTexNoise"); T.link((pos, 0), (tall, "Vector")); T.set(tall, "Scale", .12); T.set(tall, "Detail", 2.)
    tallk = T.math("MULTIPLY", T.srange((tall, "Fac"), .3, .7, .55, 1.3), G("Tall"))

    def layer(col_key, dens_mult, mask, seed, smin, smax, widen=False, align=.35, sink=0.0, zscale=True):
        dp = T.n("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
        T.link(TER, (dp, "Mesh"))
        T.link(T.math("MULTIPLY", T.math("MULTIPLY", G("Density"), dens_mult), mask), (dp, "Density"))
        T.link(T.math("ADD", G("Seed"), seed), (dp, "Seed"))
        ci = T.n("GeometryNodeCollectionInfo", transform_space="ORIGINAL")
        T.link(G(col_key), (ci, "Collection"))
        T.set(ci, "Separate Children", True)
        T.set(ci, "Reset Children", True)
        ri = T.n("FunctionNodeRandomValue", data_type="INT")
        T.set(ri, "Min", 0); T.set(ri, "Max", 999); T.set(ri, "Seed", seed + 1)
        ry = T.n("FunctionNodeRandomValue", data_type="FLOAT")
        T.set(ry, "Min", 0.0); T.set(ry, "Max", 6.2832); T.set(ry, "Seed", seed + 2)
        cz = T.n("ShaderNodeCombineXYZ"); T.link((ry, "Value"), (cz, "Z"))
        e2r = T.n("FunctionNodeEulerToRotation"); T.link((cz, 0), (e2r, 0))
        al = T.n("FunctionNodeAlignRotationToVector", axis="Z")
        T.link((e2r, 0), (al, "Rotation")); T.link((dp, "Normal"), (al, "Vector")); T.set(al, "Factor", align)
        rs = T.n("FunctionNodeRandomValue", data_type="FLOAT")
        T.set(rs, "Min", smin); T.set(rs, "Max", smax); T.set(rs, "Seed", seed + 3)
        s = (rs, "Value")
        sz = T.math("MULTIPLY", s, tallk) if zscale else s
        if widen:
            w = T.math("MINIMUM", T.math("POWER", T.math("DIVIDE", 1.0, T.math("MAXIMUM", lod, .01)), .5), 6.0)
            sxy = T.math("MULTIPLY", s, w)
        else:
            sxy = s
        sc = T.n("ShaderNodeCombineXYZ")
        T.link(sxy, (sc, "X")); T.link(sxy, (sc, "Y")); T.link(sz, (sc, "Z"))
        ip = T.n("GeometryNodeInstanceOnPoints")
        T.link((dp, "Points"), (ip, "Points"))
        T.link((ci, 0), (ip, "Instance"))
        T.set(ip, "Pick Instance", True)
        T.link((ri, "Value"), (ip, "Instance Index"))
        T.link((al, 0), (ip, "Rotation"))
        T.link((sc, 0), (ip, "Scale"))
        out = (ip, "Instances")
        if sink:
            tr = T.n("GeometryNodeTranslateInstances")
            T.link(out, (tr, "Instances"))
            cz2 = T.n("ShaderNodeCombineXYZ"); T.link(T.math("MULTIPLY", s, -sink), (cz2, "Z"))
            T.link((cz2, 0), (tr, "Translation"))
            out = (tr, "Instances")
        return out

    gl = T.math("MULTIPLY", base, grassland)
    gmask = T.math("MULTIPLY", gl, T.math("ADD", .55, T.math("MULTIPLY", patchk, .45)))
    grass = layer("Grass", 1.0, gmask, 11, .8, 1.25, widen=True)
    stems = layer("Stems", .28, T.math("MULTIPLY", gl, patchk), 21, .85, 1.15)
    drift = T.n("ShaderNodeTexNoise"); T.link((pos, 0), (drift, "Vector")); T.set(drift, "Scale", .5); T.set(drift, "Detail", 2.)
    fmask = T.math("MULTIPLY", gl, T.srange((drift, "Fac"), .5, .68))
    flowers = layer("Flowers", .22, fmask, 31, .8, 1.2)
    filler = layer("Filler", .1, gl, 41, .7, 1.2)
    stones = layer("Stones", .05, base, 51, .5, 2.2, align=.9, sink=.03, zscale=False)
    dune = layer("Dune", .12, T.math("MULTIPLY", T.math("MULTIPLY", base, sand), T.srange((drift, "Fac"), .45, .6)), 61,
                 .8, 1.4)

    plants_j = T.n("GeometryNodeJoinGeometry")
    for g in (grass, stems, flowers, filler, dune):
        T.link(g, (plants_j, 0))
    inst = (plants_j, 0)
    if static:
        j = T.n("GeometryNodeJoinGeometry")
        T.link(inst, (j, 0))
        T.link(stones, (j, 0))
        T.link((j, 0), (go, 0))
        return ng

    ipos = T.n("GeometryNodeInputPosition")
    fl = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL"); T.link(G("Flat"), (fl, "Object"))
    rel = T.vmath("SUBTRACT", (ipos, 0), (fl, "Location"))
    inv = T.n("FunctionNodeInvertRotation"); T.link((fl, "Rotation"), (inv, 0))
    loc = T.n("FunctionNodeRotateVector"); T.link(rel, (loc, "Vector")); T.link((inv, 0), (loc, "Rotation"))
    lsc = T.vmath("DIVIDE", (loc, 0), (fl, "Scale"))
    lsep = T.n("ShaderNodeSeparateXYZ"); T.link(lsc, (lsep, 0))
    lxy = T.n("ShaderNodeCombineXYZ"); T.link((lsep, "X"), (lxy, "X")); T.link((lsep, "Y"), (lxy, "Y"))
    r = T.vmath("LENGTH", (lxy, 0))
    flat = T.math("MULTIPLY", T.srange(r, 1.15, .7, interp="SMOOTHSTEP"), G("FlatK"))
    rsep = T.n("ShaderNodeSeparateXYZ"); T.link(rel, (rsep, 0))
    rxy = T.n("ShaderNodeCombineXYZ"); T.link((rsep, "X"), (rxy, "X")); T.link((rsep, "Y"), (rxy, "Y"))
    tilt_f = T.vmath("SCALE", T.vmath("NORMALIZE", (rxy, 0)), scale=T.math("MULTIPLY", flat, 1.35))
    tro = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL"); T.link(G("Trail"), (tro, "Object"))
    near = T.n("GeometryNodeSampleNearest", domain="POINT")
    T.link((tro, "Geometry"), (near, "Geometry"))
    T.link((ipos, 0), (near, "Sample Position"))
    sp = T.n("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
    T.link((tro, "Geometry"), (sp, "Geometry")); T.link((near, "Index"), (sp, "Index"))
    T.link((T.n("GeometryNodeInputPosition"), 0), (sp, "Value"))
    na_ = T.n("GeometryNodeInputNamedAttribute", data_type="FLOAT"); T.set(na_, "Name", "pf")
    spf = T.n("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT")
    T.link((tro, "Geometry"), (spf, "Geometry")); T.link((near, "Index"), (spf, "Index"))
    T.link((na_, "Attribute"), (spf, "Value"))
    tpw = T.vmath("ADD", (sp, 0), (tro, "Location"))
    trel = T.vmath("SUBTRACT", (ipos, 0), tpw)
    tsep = T.n("ShaderNodeSeparateXYZ"); T.link(trel, (tsep, 0))
    txy = T.n("ShaderNodeCombineXYZ"); T.link((tsep, "X"), (txy, "X")); T.link((tsep, "Y"), (txy, "Y"))
    td = T.vmath("LENGTH", (txy, 0))
    time = T.n("GeometryNodeInputSceneTime")
    age = T.math("SUBTRACT", (time, "Frame"), (spf, 0))
    passed = T.math("GREATER_THAN", age, -.5)
    fade = T.math("ADD", .35, T.math("MULTIPLY", .65, T.math("EXPONENT", T.math("DIVIDE", T.math("MAXIMUM", age, 0.0), -30.0))))
    tk = T.math("MULTIPLY", T.math("MULTIPLY", T.srange(td, .42, .1, interp="SMOOTHSTEP"), passed), fade)
    tk = T.math("MULTIPLY", tk, G("TrailK"))
    tilt_t = T.vmath("SCALE", T.vmath("NORMALIZE", (txy, 0)), scale=T.math("MULTIPLY", tk, .9))
    tilt = T.vmath("ADD", tilt_f, tilt_t)
    ang = T.math("MINIMUM", T.vmath("LENGTH", tilt), 1.4)
    axis = T.vmath("CROSS_PRODUCT", (0.0, 0.0, 1.0), tilt)
    aa = T.n("FunctionNodeAxisAngleToRotation")
    T.link(T.vmath("NORMALIZE", axis), (aa, "Axis")); T.link(ang, (aa, "Angle"))
    rot1 = T.n("GeometryNodeRotateInstances")
    T.link(inst, (rot1, "Instances")); T.link((aa, 0), (rot1, "Rotation")); T.set(rot1, "Local Space", False)
    T.link((ipos, 0), (rot1, "Pivot Point"))
    squash = T.n("GeometryNodeScaleInstances")
    T.link((rot1, "Instances"), (squash, "Instances"))
    sqz = T.n("ShaderNodeCombineXYZ")
    T.set(sqz, "X", 1.0); T.set(sqz, "Y", 1.0)
    T.link(T.math("SUBTRACT", 1.0, T.math("MULTIPLY", flat, .35)), (sqz, "Z"))
    T.link((sqz, 0), (squash, "Scale")); T.set(squash, "Local Space", True)
    rot2 = T.n("GeometryNodeRotateInstances")
    T.link((squash, "Instances"), (rot2, "Instances")); T.link(wind_rotation(T, ipos, time, G("Wind")), (rot2, "Rotation"))
    T.set(rot2, "Local Space", False); T.link((ipos, 0), (rot2, "Pivot Point"))
    bent = (rot2, "Instances")

    dw = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL"); T.link(G("DewAt"), (dw, "Object"))
    dsel = T.math("LESS_THAN", T.vmath("DISTANCE", (ipos, 0), (dw, "Location")), G("DewR"))
    sepg = T.n("GeometryNodeSeparateGeometry", domain="INSTANCE")
    T.link(bent, (sepg, "Geometry")); T.link(dsel, (sepg, "Selection"))
    real = T.n("GeometryNodeRealizeInstances"); T.link((sepg, "Selection"), (real, 0))
    ddp = T.n("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    T.link((real, 0), (ddp, "Mesh")); T.link(G("DewDensity"), (ddp, "Density"))
    T.link(T.math("ADD", G("Seed"), 77), (ddp, "Seed"))
    ico = T.n("GeometryNodeMeshIcoSphere"); T.set(ico, "Radius", 1.0); T.set(ico, "Subdivisions", 2)
    smat = T.n("GeometryNodeSetMaterial"); T.link((ico, 0), (smat, "Geometry")); T.link(G("DewMat"), (smat, "Material"))
    rds = T.n("FunctionNodeRandomValue", data_type="FLOAT"); T.set(rds, "Min", .0005); T.set(rds, "Max", .0016)
    T.set(rds, "Seed", 79)
    dsc = T.n("ShaderNodeCombineXYZ")
    T.link((rds, "Value"), (dsc, "X")); T.link((rds, "Value"), (dsc, "Y")); T.link(T.math("MULTIPLY", (rds, "Value"), .75), (dsc, "Z"))
    dal = T.n("FunctionNodeAlignRotationToVector", axis="Z")
    T.link((ddp, "Normal"), (dal, "Vector"))
    dip = T.n("GeometryNodeInstanceOnPoints")
    T.link((ddp, "Points"), (dip, "Points")); T.link((smat, 0), (dip, "Instance"))
    T.link((dsc, 0), (dip, "Scale")); T.link((dal, 0), (dip, "Rotation"))
    dew_on = T.math("GREATER_THAN", G("DewR"), .001)
    dsw = T.n("GeometryNodeSwitch", input_type="GEOMETRY")
    T.link(dew_on, (dsw, "Switch")); T.link((dip, "Instances"), (dsw, "True"))

    j = T.n("GeometryNodeJoinGeometry")
    T.link(bent, (j, 0))
    T.link(stones, (j, 0))
    T.link((dsw, 0), (j, 0))
    T.link((j, 0), (go, 0))
    return ng


def wind_rotation(T, ipos, time, wind):
    wn = T.n("ShaderNodeTexNoise", noise_dimensions="4D")
    T.link((ipos, 0), (wn, "Vector")); T.set(wn, "Scale", .25); T.set(wn, "Detail", 2.)
    T.link(T.math("MULTIPLY", (time, "Seconds"), .35), (wn, "W"))
    wv = T.vmath("SUBTRACT", (wn, "Color"), (.5, .5, .5))
    wsep = T.n("ShaderNodeSeparateXYZ"); T.link(wv, (wsep, 0))
    weu = T.n("ShaderNodeCombineXYZ")
    T.link(T.math("MULTIPLY", (wsep, "X"), T.math("MULTIPLY", wind, 4.0)), (weu, "X"))
    T.link(T.math("MULTIPLY", (wsep, "Y"), T.math("MULTIPLY", wind, 4.0)), (weu, "Y"))
    we = T.n("FunctionNodeEulerToRotation"); T.link((weu, 0), (we, 0))
    return (we, 0)


def sway_group():
    ng = bpy.data.node_groups.get("NIGHT_MeadowSway")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("NIGHT_MeadowSway", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    _socket(ng, "Geometry", "NodeSocketGeometry")
    _socket(ng, "Source", "NodeSocketObject")
    _socket(ng, "Wind", "NodeSocketFloat", .06, 0, 1)
    T = Tree(ng)
    gi, go = T.n("NodeGroupInput"), T.n("NodeGroupOutput")
    src = T.n("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    T.link((gi, "Source"), (src, "Object"))
    ipos = T.n("GeometryNodeInputPosition")
    time = T.n("GeometryNodeInputSceneTime")
    rot = T.n("GeometryNodeRotateInstances")
    T.link((src, "Geometry"), (rot, "Instances"))
    T.link(wind_rotation(T, ipos, time, (gi, "Wind")), (rot, "Rotation"))
    T.set(rot, "Local Space", False); T.link((ipos, 0), (rot, "Pivot Point"))
    T.link((rot, "Instances"), (go, 0))
    return ng


def _input(mod, name):
    for item in mod.node_group.interface.items_tree:
        if getattr(item, "in_out", None) == "INPUT" and item.name == name:
            return getattr(mod.properties.inputs, item.identifier)
    raise KeyError(name)


def set_inputs(ob, mod_name, **vals):
    mod = ob.modifiers[mod_name]
    for k, v in vals.items():
        _input(mod, k).value = v
    ob.update_tag()


def key_input(ob, mod_name, name, value, frame):
    it = _input(ob.modifiers[mod_name], name)
    it.value = value
    it.keyframe_insert("value", frame=frame)


def radec_world(ra, dec, lst):
    H = lst - ra
    phi = st.LAT
    E = -np.cos(dec) * np.sin(H)
    N = np.sin(dec) * math.cos(phi) - np.cos(dec) * np.cos(H) * math.sin(phi)
    U = np.sin(dec) * math.sin(phi) + np.cos(dec) * np.cos(H) * math.cos(phi)
    return np.stack([-E, -N, U], -1)


def sky_matrix(lst):
    c = [radec_world(np.array([0.0]), np.array([0.0]), lst)[0], radec_world(np.array([PI2 / 4]), np.array([0.0]), lst)[0],
         radec_world(np.array([0.0]), np.array([PI2 / 4]), lst)[0]]
    return Matrix([[c[0][i], c[1][i], c[2][i]] for i in range(3)])


PI2 = 2 * math.pi


def star_mesh(col):
    if "STARS" in bpy.data.objects:
        return bpy.data.objects["STARS"]
    d = np.genfromtxt(ASSETS / "cc0" / "nasa" / "hip_v85.csv", delimiter=",", skip_header=1)
    ra, dec, vm, bv = np.radians(d[:, 0]), np.radians(d[:, 1]), d[:, 2], np.clip(d[:, 3], -.4, 2.0)
    P = np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], -1) * SKY_R
    temp = 4600 * (1 / (.92 * bv + 1.7) + 1 / (.92 * bv + .62))
    me = bpy.data.meshes.new("STARS")
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    for name, val in (("mag", vm), ("temp", temp), ("rnd", np.random.default_rng(5).random(len(P)))):
        a = me.attributes.new(name, "FLOAT", "POINT")
        a.data.foreach_set("value", val.astype(np.float32))
    ob = bpy.data.objects.new("STARS", me)
    col.objects.link(ob)
    return ob


def stars_group():
    ng = bpy.data.node_groups.get("NIGHT_Stars")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("NIGHT_Stars", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    _socket(ng, "Geometry", "NodeSocketGeometry")
    _socket(ng, "PxA", "NodeSocketFloat", .00056, 0, 1)
    _socket(ng, "Trail", "NodeSocketFloat", 0.0, 0, 7)
    _socket(ng, "MagLim", "NodeSocketFloat", 8.5, -5, 12)
    _socket(ng, "StarK", "NodeSocketFloat", 1.0, 0, 10)
    _socket(ng, "Material", "NodeSocketMaterial")
    T = Tree(ng)
    gi, go = T.n("NodeGroupInput"), T.n("NodeGroupOutput")
    G = lambda k: (gi, k)
    mag = T.n("GeometryNodeInputNamedAttribute", data_type="FLOAT"); T.set(mag, "Name", "mag")
    rnd = T.n("GeometryNodeInputNamedAttribute", data_type="FLOAT"); T.set(rnd, "Name", "rnd")
    flux = T.math("MULTIPLY", .3, T.math("POWER", 10.0, T.math("MULTIPLY", T.math("SUBTRACT", (mag, "Attribute"), 6.0), -.28)))
    vis = T.srange(T.math("SUBTRACT", G("MagLim"), (mag, "Attribute")), -.3, .7, interp="SMOOTHSTEP")
    time = T.n("GeometryNodeInputSceneTime")
    tw = T.math("ADD", .78, T.math("MULTIPLY", .22, T.math("SINE", T.math("ADD", T.math("MULTIPLY", (time, "Frame"), 1.7),
                                                                       T.math("MULTIPLY", (rnd, "Attribute"), 90.0)))))
    trailing = T.math("GREATER_THAN", G("Trail"), .0005)
    tw = T.mix(tw, .8, trailing, dtype="FLOAT")
    gain = T.math("MULTIPLY", T.math("MULTIPLY", T.math("MULTIPLY", flux, vis), T.math("MULTIPLY", G("StarK"), tw)), 1 / (math.pi * 1.44))
    store = T.n("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    T.link(G("Geometry"), (store, "Geometry")); T.set(store, "Name", "gain"); T.link(gain, (store, "Value"))
    rad = T.math("MULTIPLY", T.math("MULTIPLY", G("PxA"), 1.2), SKY_R)
    ico = T.n("GeometryNodeMeshIcoSphere"); T.set(ico, "Subdivisions", 1); T.link(rad, (ico, "Radius"))
    sel = T.math("GREATER_THAN", gain, 1e-5)
    icom = T.n("GeometryNodeSetMaterial"); T.link((ico, 0), (icom, "Geometry")); T.link(G("Material"), (icom, "Material"))
    ip = T.n("GeometryNodeInstanceOnPoints")
    T.link((store, 0), (ip, "Points")); T.link((icom, 0), (ip, "Instance")); T.link(sel, (ip, "Selection"))
    dots = ip
    N = 40
    keep = T.n("GeometryNodeSeparateGeometry", domain="POINT")
    bright = T.math("LESS_THAN", (mag, "Attribute"), 6.8)
    T.link((store, 0), (keep, "Geometry")); T.link(T.math("MULTIPLY", sel, bright), (keep, "Selection"))
    m2p = T.n("GeometryNodeMeshToPoints")
    T.link((keep, "Selection"), (m2p, "Mesh"))
    sid = T.n("GeometryNodeStoreNamedAttribute", data_type="INT", domain="POINT")
    T.link((m2p, 0), (sid, "Geometry")); T.set(sid, "Name", "sid")
    T.link((T.n("GeometryNodeInputIndex"), 0), (sid, "Value"))
    dup = T.n("GeometryNodeDuplicateElements", domain="POINT")
    T.link((sid, 0), (dup, "Geometry")); T.set(dup, "Amount", N)
    pos = T.n("GeometryNodeInputPosition")
    a = T.math("MULTIPLY", T.math("DIVIDE", (dup, "Duplicate Index"), N - 1), G("Trail"))
    vr = T.n("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    T.link((pos, 0), (vr, "Vector")); T.link(a, (vr, "Angle"))
    setp = T.n("GeometryNodeSetPosition"); T.link((dup, "Geometry"), (setp, "Geometry")); T.link((vr, 0), (setp, "Position"))
    sidr = T.n("GeometryNodeInputNamedAttribute", data_type="INT"); T.set(sidr, "Name", "sid")
    p2c = T.n("GeometryNodePointsToCurves")
    T.link((setp, 0), (p2c, "Points")); T.link((sidr, "Attribute"), (p2c, "Curve Group ID"))
    T.link((dup, "Duplicate Index"), (p2c, "Weight"))
    circ = T.n("GeometryNodeCurvePrimitiveCircle", mode="RADIUS"); T.set(circ, "Resolution", 4)
    T.link(T.math("MULTIPLY", rad, .6), (circ, "Radius"))
    c2m = T.n("GeometryNodeCurveToMesh"); T.link((p2c, 0), (c2m, "Curve")); T.link((circ, "Curve"), (c2m, "Profile Curve"))
    c2mm = T.n("GeometryNodeSetMaterial"); T.link((c2m, 0), (c2mm, "Geometry")); T.link(G("Material"), (c2mm, "Material"))
    sw = T.n("GeometryNodeSwitch", input_type="GEOMETRY")
    T.link(trailing, (sw, "Switch")); T.link((dots, 0), (sw, "False")); T.link((c2mm, 0), (sw, "True"))
    sm = sw
    T.link((sm, 0), (go, 0))
    return ng


def star_material():
    m = bpy.data.materials.get("NIGHT_Star")
    if m:
        return m
    m = bpy.data.materials.new("NIGHT_Star")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputMaterial")
    def attr(name):
        a = T.n("ShaderNodeAttribute", attribute_name=name, attribute_type="GEOMETRY")
        b = T.n("ShaderNodeAttribute", attribute_name=name, attribute_type="INSTANCER")
        return T.math("ADD", (a, "Fac"), (b, "Fac"))
    g = attr("gain")
    bb = T.n("ShaderNodeBlackbody"); T.link(attr("temp"), (bb, "Temperature"))
    col = T.mix((bb, 0), (1, 1, 1), .35)
    geo = T.n("ShaderNodeNewGeometry")
    z = T.n("ShaderNodeSeparateXYZ"); T.link(T.vmath("NORMALIZE", (geo, "Position")), (z, 0))
    ext = T.srange((z, "Z"), -.02, .25, .0, 1.0, interp="SMOOTHSTEP")
    em = T.n("ShaderNodeEmission")
    T.link(col, (em, "Color"))
    T.link(T.math("MULTIPLY", g, ext), (em, "Strength"))
    T.link((em, 0), (out, "Surface"))
    return m


def venus(col):
    if "VENUS" in bpy.data.objects:
        return bpy.data.objects["VENUS"]
    d = Vector(VENUS_DIR).normalized()
    me = bpy.data.meshes.new("VENUS")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("VENUS", me)
    ob.location = d * SKY_R
    col.objects.link(ob)
    m = bpy.data.materials.new("NIGHT_Venus")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputMaterial")
    lvl = T.value(0.0, "VenusLevel")
    geo = T.n("ShaderNodeNewGeometry")
    x = T.math("SUBTRACT", 1.0, T.math("ABSOLUTE", T.vmath("DOT_PRODUCT", (geo, "Normal"), (geo, "Incoming"))))
    core = T.math("EXPONENT", T.math("MULTIPLY", x, -25.0))
    halo = T.math("MULTIPLY", T.math("EXPONENT", T.math("MULTIPLY", x, -6.7)), .03)
    em = T.n("ShaderNodeEmission")
    T.set(em, "Color", (1.0, .97, .9, 1))
    T.link(T.math("MULTIPLY", T.math("ADD", core, halo), lvl), (em, "Strength"))
    tp = T.n("ShaderNodeBsdfTransparent")
    add = T.n("ShaderNodeAddShader")
    T.link((tp, 0), add.inputs[0]); T.link((em, 0), add.inputs[1])
    T.link((add, 0), (out, "Surface"))
    me.materials.append(m)
    return ob


def world():
    w = bpy.data.worlds.get("NIGHT_World")
    if w:
        return w
    w = bpy.data.worlds.new("NIGHT_World")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputWorld")
    bg = T.n("ShaderNodeBackground")
    T.link((bg, 0), (out, "Surface"))
    sky = T.n("ShaderNodeTexSky", name="Sky", sky_type="MULTIPLE_SCATTERING", sun_disc=False)
    gain = T.value(1.0, "SkyGain")
    skyc = T.mix((sky, 0), gain, 1.0, blend="MULTIPLY")
    tc = T.n("ShaderNodeTexCoord")
    dz = T.n("ShaderNodeSeparateXYZ"); T.link((tc, "Generated"), (dz, 0))
    y = T.math("MAXIMUM", (dz, "Z"), 0.0)
    hor = T.math("EXPONENT", T.math("MULTIPLY", y, -7.0))
    zen = T.rgb((.009, .014, .032), "NightZen")
    hz = T.rgb((.028, .042, .08), "NightHor")
    night = T.mix(zen, hz, T.math("MULTIPLY", hor, .7))
    airglow = T.math("MULTIPLY", T.math("EXPONENT", T.math("MULTIPLY", T.math("ABSOLUTE", T.math("SUBTRACT", y, .16)), -14.0)), .0025)
    ag = T.mix((0, 0, 0), (.6, 1.0, .55), airglow, dtype="RGBA")
    nk = T.value(1.0, "NightK")
    nightc = T.mix(T.mix(night, ag, 1.0, blend="ADD"), nk, 1.0, blend="MULTIPLY")
    m0 = T.n("ShaderNodeMapping", name="SkyFrame", vector_type="POINT")
    T.link((tc, "Generated"), (m0, "Vector"))
    m1 = T.n("ShaderNodeMapping", name="SkyTurn", vector_type="POINT")
    T.link((m0, 0), (m1, "Vector"))
    env = T.n("ShaderNodeTexEnvironment", name="MilkyWay")
    env.image = bpy.data.images.load(str(ASSETS / "cc0" / "nasa" / "milkyway_2020_8k.exr"), check_existing=True)
    env.image.colorspace_settings.name = "Linear Rec.709"
    T.link((m1, 0), (env, "Vector"))
    mwg = T.value(0.0, "MWGain")
    ext = T.srange((dz, "Z"), -.02, .25, .0, 1.0, interp="SMOOTHSTEP")
    mw = T.mix(T.mix((env, 0), mwg, 1.0, blend="MULTIPLY"), ext, 1.0, blend="MULTIPLY")
    total = T.mix(T.mix(skyc, nightc, 1.0, blend="ADD"), mw, 1.0, blend="ADD")
    T.link(total, (bg, "Color"))
    T.set(bg, "Strength", 1.0)
    Mi = sky_matrix(math.radians(LST0_H * 15)).transposed()
    m0.inputs["Rotation"].default_value = Mi.to_euler("XYZ")
    w.cycles.sampling_method = "MANUAL"
    w.cycles.sample_map_resolution = 2048
    return w


_PHYS_EL = [5, 0, -2, -4, -6, -9, -12, -18, -30]
_PHYS_ZEN = [.665, .207, .0688, .0159, .0058, .00224, .00089, .00014, .00001]


def phys_zen(el):
    e = math.degrees(el)
    lg = np.interp(-e, [-x for x in _PHYS_EL], np.log(_PHYS_ZEN))
    return float(np.exp(lg))


def v2_zen(el, sun_x):
    day = st.ss(-.21, .02, el)
    zen = [st.mix(a, b, day) for a, b in zip((.004, .006, .014), (.05, .1, .26))]
    hor = math.exp(0)
    c = [st.mix(z, st.mix(a, b, 1 - day), 0.0) for z, a, b in zip(zen, (.12, .17, .3), (.02, .03, .06))]
    pre = st.ss(-.2, -.06, el) * (1.0 if sun_x >= 0 else 0.0)
    dawn = [(.14 + (.5 - .14) * 0) * .9, .2 * .9, .34 * .9]
    c = [st.mix(a, b, pre) for a, b in zip(c, dawn)]
    del hor
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def sky_gain(el, az):
    sun_x = math.cos(el) * math.sin(az)
    target = max(v2_zen(el, sun_x) - .0055, 0.0)
    return float(np.clip(target / phys_zen(el), 1.0, 80.0))


def key_sky(scene, s, f):
    w = scene.world
    nt = w.node_tree
    sky = nt.nodes["Sky"]
    sky.sun_elevation = s["sun_el"]
    sky.sun_rotation = s["sun_az"] % PI2
    sky.keyframe_insert("sun_elevation", frame=f)
    sky.keyframe_insert("sun_rotation", frame=f)
    g = nt.nodes["SkyGain"].outputs[0]
    g.default_value = sky_gain(s["sun_el"], s["sun_az"])
    g.keyframe_insert("default_value", frame=f)
    mw = nt.nodes["MWGain"].outputs[0]
    mw.default_value = .4 * s["star_k"]
    mw.keyframe_insert("default_value", frame=f)
    turn = nt.nodes["SkyTurn"].inputs["Rotation"]
    turn.default_value = (0, 0, s["night_rot"])
    turn.keyframe_insert("default_value", frame=f)


PI = math.pi


def _ph_objects(aid, pred=lambda n: n.endswith("LOD0")):
    blend = next((PH / aid).glob(f"{aid}_*.blend"))
    obs = append_objects(blend, pred)
    for o in obs:
        for s in o.material_slots:
            if s.material and s.material.use_nodes:
                finish_material(s.material)
    return obs


def _normalise(ob, size, name):
    me = ob.data.copy()
    me.name = name
    V = np.zeros(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    lo, hi = V.min(0), V.max(0)
    k = size / max((hi - lo).max(), 1e-6)
    V = (V - np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])) * k
    me.vertices.foreach_set("co", V.ravel())
    me.update()
    return bpy.data.objects.new(name, me)


def sources(src_root):
    cg = collection("NIGHT_SrcGrass", src_root)
    cs = collection("NIGHT_SrcStems", src_root)
    cf = collection("NIGHT_SrcFlowers", src_root)
    cfi = collection("NIGHT_SrcFiller", src_root)
    cst = collection("NIGHT_SrcStones", src_root)
    cdu = collection("NIGHT_SrcDune", src_root)
    crk = collection("NIGHT_SrcRocks", src_root)
    if cg.objects:
        return dict(grass=cg, stems=cs, flowers=cf, filler=cfi, stones=cst, dune=cdu, rocks=crk)
    mats = plant_materials()
    plants.build_plants(mats, cg, cs, cf)
    plants.dune_clumps(mats, cdu)
    tmp = collection("NIGHT_tmp", src_root)
    for aid, pred in (("dandelion_01", lambda n: n.endswith("LOD0")), ("celandine_01", lambda n: n.endswith("LOD0")),
                      ("grass_medium_01", lambda n: n.endswith("LOD0") and "tiny" not in n),
                      ("grass_bermuda_01", lambda n: "small" in n), ("shrub_03", lambda n: n.endswith("LOD0"))):
        for o in _ph_objects(aid, pred):
            o.location = (0, 0, 0)
            o.rotation_euler = (0, 0, 0)
            cfi.objects.link(o)
    rng = np.random.default_rng(3)
    for aid, pred in (("rock_moss_set_01", lambda n: True), ("rock_moss_set_02", lambda n: True),
                      ("stone_01", lambda n: n.endswith("LOD0")), ("rock_07", lambda n: n.endswith("LOD1")),
                      ("rock_09", lambda n: n.endswith("LOD1"))):
        for o in _ph_objects(aid, pred):
            tmp.objects.link(o)
            for k in range(2):
                s = _normalise(o, float(rng.uniform(.04, .2)), f"NST_{o.name}_{k}")
                cst.objects.link(s)
            if aid in ("rock_07", "rock_09"):
                pass
    for aid in ("rock_07", "rock_09", "boulder_01"):
        for o in _ph_objects(aid):
            o.location = (0, 0, 0)
            crk.objects.link(o)
    for o in list(tmp.objects):
        bpy.data.objects.remove(o)
    bpy.data.collections.remove(tmp)
    return dict(grass=cg, stems=cs, flowers=cf, filler=cfi, stones=cst, dune=cdu, rocks=crk)


ROCK_KEEP_OUT = [((-6, 22), 3.5)]


def place_rocks(col, src, seed=12):
    rng = np.random.default_rng(seed)
    protos = list(src.objects)
    placed = []
    spots = [(-34, 1.0, 1.6), (-52, -2.5, 2.4), (-71, 3.0, 1.2), (-96, -1.0, 3.2), (-130, 2.0, 2.0), (31, 4.5, 1.1),
             (44, -3.0, 1.7), (24, -9.0, .9), (5, 9.5, .8), (-14, -8.5, 1.3)]
    for i in range(60):
        if i < len(spots):
            x, dy, s = spots[i]
            y = st.crest_y(x) + dy
        else:
            x = float(rng.uniform(-150, 70))
            y = float(rng.uniform(-55, 55))
            s = float(rng.lognormal(-.6, .5))
            if abs(y - st.crest_y(x)) < 5 and -10 < x < 30:
                continue
        bury = .25 + .2 * rng.random()
        p = protos[i % len(protos)]
        o = bpy.data.objects.new(f"NIGHT_Rock_{i:02d}", p.data)
        dims = max(p.dimensions) or 1.0
        k = s / dims * 1.6
        o.scale = (k * rng.uniform(.8, 1.2), k * rng.uniform(.8, 1.2), k * rng.uniform(.6, 1.0))
        o.rotation_euler = (rng.uniform(-.2, .2), rng.uniform(-.2, .2), rng.uniform(0, 6.28))
        o.location = (x, y, st.ground1(x, y) - bury * s)
        col.objects.link(o)
        placed.append(o)
    return placed


def far_sea(col):
    if "NIGHT_FarSea" in bpy.data.objects:
        return bpy.data.objects["NIGHT_FarSea"]
    me = bpy.data.meshes.new("NIGHT_FarSea")
    x0, x1, y0, y1 = 380.0, 16000.0, -16000.0, 16000.0
    me.from_pydata([(x0, y0, -22.0), (x1, y0, -22.0), (x1, y1, -22.0), (x0, y1, -22.0)], [], [(0, 1, 2, 3)])
    me.materials.append(sea_material())
    ob = bpy.data.objects.new("NIGHT_FarSea", me)
    col.objects.link(ob)
    return ob


def mist(col):
    if "NIGHT_Mist" in bpy.data.objects:
        return bpy.data.objects["NIGHT_Mist"]
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name = ob.data.name = "NIGHT_Mist"
    for c in ob.users_collection:
        c.objects.unlink(ob)
    col.objects.link(ob)
    ob.scale = (2400, 1800, 30)
    ob.location = (300, 0, -12)
    m = bpy.data.materials.new("NIGHT_MistMat")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    T = Tree(nt)
    out = T.n("ShaderNodeOutputMaterial")
    pv = T.n("ShaderNodeVolumePrincipled")
    T.link((pv, 0), (out, "Volume"))
    tc = T.n("ShaderNodeTexCoord")
    geo = T.n("ShaderNodeNewGeometry")
    z = T.n("ShaderNodeSeparateXYZ"); T.link((geo, "Position"), (z, 0))
    hgt = T.math("EXPONENT", T.math("DIVIDE", T.math("SUBTRACT", (z, "Z"), -6.0), -5.0))
    nz = T.n("ShaderNodeTexNoise"); T.link((geo, "Position"), (nz, "Vector")); T.set(nz, "Scale", .012); T.set(nz, "Detail", 5.)
    patch = T.srange((nz, "Fac"), .35, .7)
    dens = T.value(0.0, "MistDensity")
    d = T.math("MULTIPLY", T.math("MULTIPLY", T.math("MINIMUM", hgt, 3.0), patch), dens)
    T.link(d, (pv, "Density"))
    T.set(pv, "Color", (.85, .88, .95, 1))
    T.set(pv, "Anisotropy", .35)
    ob.data.materials.append(m)
    ob.display_type = "BOUNDS"
    return ob


def build_set():
    scene = bpy.context.scene
    scene.name = "NIGHT"
    root = collection("NIGHT")
    src_root = collection("NIGHT_Src")
    ct = collection("NIGHT_Terrain", root)
    cr = collection("NIGHT_Rocks", root)
    cs = collection("NIGHT_Sky", root)
    csea = collection("NIGHT_Sea", root)
    cm = collection("NIGHT_Mist", root)
    scene.world = world()
    g = ground_material()
    gf = ground_far_material()
    near = grid_object("NIGHT_GroundNear", -45, 65, -35, 35, .1, ct, mat=g)
    band = grid_object("NIGHT_GroundBand", -400, 140, -60, 60, .5, ct, hole=(-45, 65, -35, 35), mat=g)
    grid_object("NIGHT_GroundMid", -1500, 2000, -1500, 1500, 5.0, ct, hole=(-400, 140, -60, 60), mat=gf)
    grid_object("NIGHT_GroundFar", -15000, 15000, -15000, 15000, 100.0, ct, hole=(-1500, 2000, -1500, 1500),
                detail=False, mat=gf)
    src = sources(src_root)
    ng = meadow_group(static=True)
    for ter, dens in ((near, 30.0), (band, 30.0)):
        ob = bpy.data.objects.new(ter.name.replace("Ground", "Meadow"), bpy.data.meshes.new(ter.name.replace("Ground", "Meadow")))
        ct.objects.link(ob)
        mod = ob.modifiers.new("Meadow", "NODES")
        mod.show_viewport = False
        mod.node_group = ng
        set_inputs(ob, "Meadow", Density=dens, Grass=src["grass"], Stems=src["stems"], Flowers=src["flowers"],
                   Filler=src["filler"], Stones=src["stones"], Dune=src["dune"], Terrain=ter,
                   Seed=0 if ter is near else 1000)
    place_rocks(cr, src["rocks"])
    frame = bpy.data.objects.get("SKY_FRAME") or bpy.data.objects.new("SKY_FRAME", None)
    if frame.name not in cs.objects:
        cs.objects.link(frame)
    frame.matrix_world = sky_matrix(math.radians(LST0_H * 15)).to_4x4()
    stars = star_mesh(cs)
    stars.parent = frame
    stars.matrix_parent_inverse = Matrix.Identity(4)
    smod = stars.modifiers.get("Stars") or stars.modifiers.new("Stars", "NODES")
    smod.show_viewport = False
    smod.node_group = stars_group()
    sm = star_material()
    sm.cycles.emission_sampling = "NONE"
    set_inputs(stars, "Stars", Material=sm)
    stars.visible_shadow = False
    stars.cycles.use_motion_blur = False
    v = venus(cs)
    v.data.materials[0].cycles.emission_sampling = "NONE"
    v.visible_shadow = False
    far_sea(csea)
    mist(cm)
    vl = scene.view_layers[0]
    vl.layer_collection.children["NIGHT_Src"].exclude = True
    return scene
