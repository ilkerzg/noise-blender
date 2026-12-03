import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

OPEN_BLENDER = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
S = 1.607
BELT1, BELT2, BELTW, BELTZ = 2.75 * S, 7.1 * S, .72 * S, 1.3 * S
PILX, CELL, WALLX, ROOFZ, GIRZ = 4.3 * S, 10. * S, 12.6 * S, 25. * S, 13. * S
RIDGE = 3.5 * S
WALKW = 1.25 * S
CATZ = 9.5 * S
WIN_Y, WIN_Z0, WIN_Z1 = 3.6 * S, 6. * S, 23.4 * S
MULL = 1.2 * S
TRUSSZ = GIRZ + 2.5 * S
N_BAYS = 15
END_Y = N_BAYS * CELL
TRAP_HOLE = (-5.48, -3.36, 13.75, 15.17)
L_SUN = Vector((-.66, .36, .58)).normalized()


def v2(x, y, z):
    return Vector((x * S, z * S, y * S))


def _nodes(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt, nt.nodes, nt.links


def _n(nodes, kind, loc=(0, 0), **props):
    n = nodes.new(kind)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def _math(nodes, links, op, a, b=None, clamp=False):
    m = nodes.new("ShaderNodeMath")
    m.operation = op
    m.use_clamp = clamp
    for i, x in enumerate((a, b)):
        if x is None:
            continue
        if isinstance(x, (int, float)):
            m.inputs[i].default_value = x
        else:
            links.new(x, m.inputs[i])
    return m.outputs[0]


def _noise(nodes, links, vec, scale, detail=6., rough=.6, dist=0., four_d=None):
    t = nodes.new("ShaderNodeTexNoise")
    if four_d is not None:
        t.noise_dimensions = "4D"
        t.inputs["W"].default_value = four_d
    t.inputs["Scale"].default_value = scale
    t.inputs["Detail"].default_value = detail
    t.inputs["Roughness"].default_value = rough
    t.inputs["Distortion"].default_value = dist
    links.new(vec, t.inputs["Vector"])
    return t.outputs["Fac"]


def _ramp(nodes, links, fac, a, b, lo=0., hi=1.):
    m = nodes.new("ShaderNodeMapRange")
    m.interpolation_type = "SMOOTHSTEP"
    links.new(fac, m.inputs["Value"])
    m.inputs["From Min"].default_value = lo
    m.inputs["From Max"].default_value = hi
    m.inputs["To Min"].default_value = a
    m.inputs["To Max"].default_value = b
    return m.outputs[0]


def _mixc(nodes, links, fac, c1, c2):
    m = nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    if isinstance(fac, (int, float)):
        m.inputs["Factor"].default_value = fac
    else:
        links.new(fac, m.inputs["Factor"])
    for sock, c in ((m.inputs[6], c1), (m.inputs[7], c2)):
        if isinstance(c, tuple):
            sock.default_value = c + (1.,) if len(c) == 3 else c
        else:
            links.new(c, sock)
    return m.outputs[2]


def _world_pos(nodes):
    return nodes.new("ShaderNodeNewGeometry").outputs["Position"]


def _scaled(nodes, links, vec, sx, sy, sz):
    m = nodes.new("ShaderNodeVectorMath")
    m.operation = "MULTIPLY"
    links.new(vec, m.inputs[0])
    m.inputs[1].default_value = (sx, sy, sz)
    return m.outputs[0]


def _edge_mask(nodes, links, radius=.012):
    bev = nodes.new("ShaderNodeBevel")
    bev.samples = 4
    bev.inputs["Radius"].default_value = radius
    geo = nodes.new("ShaderNodeNewGeometry")
    d = nodes.new("ShaderNodeVectorMath")
    d.operation = "DOT_PRODUCT"
    links.new(bev.outputs[0], d.inputs[0])
    links.new(geo.outputs["Normal"], d.inputs[1])
    return _ramp(nodes, links, d.outputs["Value"], 1., 0., .82, .99)


def _cavity(nodes, links, dist=.25):
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 4
    ao.only_local = True
    ao.inputs["Distance"].default_value = dist
    return ao.outputs["AO"]


_MATS = {}


def mat_iron(name="hall_iron", base=.075, rust=.35, streak=.5, edge=.6):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (600, 0))
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    p = _world_pos(N)
    big = _noise(N, L, p, .35, 4, .55)
    fine = _noise(N, L, p, 6., 8, .65)
    streaks = _noise(N, L, _scaled(N, L, p, 3., 3., .25), 1.4, 6, .6, dist=.4)
    paint = _mixc(N, L, _ramp(N, L, big, 0., 1., .35, .65), (base * 1.25, base * 1.2, base * 1.1), (base * .75, base * .74, base * .72))
    rust_m = _math(N, L, "MULTIPLY", _ramp(N, L, streaks, 0., 1., .52, .72), rust)
    col = _mixc(N, L, rust_m, paint, (.09, .052, .03))
    cav = _cavity(N, L)
    grime = _ramp(N, L, cav, .75, 0., .35, 1.)
    col = _mixc(N, L, grime, col, (.018, .017, .016))
    em = _math(N, L, "MULTIPLY", _edge_mask(N, L), _ramp(N, L, fine, edge * .4, edge, .3, .7))
    col = _mixc(N, L, em, col, (.32, .31, .3))
    L.new(col, bsdf.inputs["Base Color"])
    L.new(_ramp(N, L, em, .0, .85), bsdf.inputs["Metallic"])
    rough = _math(N, L, "SUBTRACT", _ramp(N, L, fine, .55, .85, .3, .7), _math(N, L, "MULTIPLY", em, .25))
    L.new(rough, bsdf.inputs["Roughness"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .18
    bump.inputs["Distance"].default_value = .002
    pit = _noise(N, L, p, 38., 4, .7)
    L.new(_math(N, L, "ADD", pit, _math(N, L, "MULTIPLY", rust_m, _noise(N, L, p, 90., 3, .6))), bump.inputs["Height"])
    L.new(bump.outputs[0], bsdf.inputs["Normal"])
    _MATS[name] = mat
    return mat


def mat_brass(name="hall_brass"):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (600, 0))
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    p = _world_pos(N)
    tarn = _noise(N, L, p, 1.6, 6, .6)
    cav = _cavity(N, L, .15)
    col = _mixc(N, L, _ramp(N, L, tarn, 0., 1., .35, .7), (.5, .4, .24), (.16, .13, .09))
    col = _mixc(N, L, _ramp(N, L, cav, .8, 0., .3, 1.), col, (.03, .028, .025))
    col = _mixc(N, L, _edge_mask(N, L, .008), col, (.75, .62, .42))
    L.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 1.
    L.new(_ramp(N, L, tarn, .22, .55, .3, .7), bsdf.inputs["Roughness"])
    _MATS[name] = mat
    return mat


def mat_steel(name="hall_steel", base=.12, rough=.5, wet=False):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (600, 0))
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    p = _world_pos(N)
    n1 = _noise(N, L, p, 2.5, 6, .6)
    col = _mixc(N, L, _ramp(N, L, n1, 0., 1., .3, .7), (base, base, base * .97), (base * .45, base * .44, base * .42))
    col = _mixc(N, L, _edge_mask(N, L, .006), col, (.42, .41, .4))
    col = _mixc(N, L, _ramp(N, L, _cavity(N, L, .1), .8, 0., .3, 1.), col, (.015, .015, .015))
    L.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = .75
    r = _ramp(N, L, n1, rough - .15, rough + .2, .3, .7)
    if wet:
        w = _ramp(N, L, _noise(N, L, _scaled(N, L, p, .5, .25, 1.), .9, 4, .5, dist=.3), 0., 1., .5, .58)
        r = _math(N, L, "MAXIMUM", _math(N, L, "MULTIPLY", r, _math(N, L, "SUBTRACT", 1., w)), .04)
    L.new(r, bsdf.inputs["Roughness"])
    _MATS[name] = mat
    return mat


def mat_grating(name, along="Y", pitch=.03, bar=.005, rod_pitch=.1, rod=.006):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (1100, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (800, 0))
    p = _world_pos(N)
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(p, sep.inputs[0])
    across = sep.outputs[0] if along == "Y" else sep.outputs[1]
    length = sep.outputs[1] if along == "Y" else sep.outputs[0]

    def stripes(coord, per, width):
        ph = _math(N, L, "PINGPONG", _math(N, L, "DIVIDE", coord, per), .5)
        return _ramp(N, L, ph, 1., 0., width / per * .5 - .01, width / per * .5 + .01)
    bars = stripes(across, pitch, bar)
    rods = stripes(length, rod_pitch, rod)
    solid = _math(N, L, "MAXIMUM", bars, rods)
    n1 = _noise(N, L, p, 3., 6, .6)
    col = _mixc(N, L, _ramp(N, L, n1, 0., 1., .3, .7), (.13, .13, .125), (.05, .05, .048))
    col = _mixc(N, L, _math(N, L, "MULTIPLY", bars, _ramp(N, L, _noise(N, L, p, 40., 3, .6), 0., .6, .4, .7)), col, (.38, .37, .36))
    col = _mixc(N, L, solid, (.004, .004, .004), col)
    L.new(col, bsdf.inputs["Base Color"])
    L.new(_math(N, L, "MULTIPLY", solid, .8), bsdf.inputs["Metallic"])
    L.new(_ramp(N, L, n1, .3, .6, .3, .7), bsdf.inputs["Roughness"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .9
    bump.inputs["Distance"].default_value = .003
    L.new(solid, bump.inputs["Height"])
    L.new(bump.outputs[0], bsdf.inputs["Normal"])
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    _MATS[name] = mat
    return mat


def mat_concrete(name="hall_floor"):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (1100, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (800, 0))
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    p = _world_pos(N)
    big = _noise(N, L, p, .12, 5, .6)
    mid = _noise(N, L, p, 1.3, 8, .6)
    fine = _noise(N, L, p, 22., 6, .7)
    base = _mixc(N, L, _ramp(N, L, big, 0., 1., .3, .7), (.2, .195, .185), (.1, .098, .095))
    base = _mixc(N, L, _ramp(N, L, mid, 0., .6, .4, .8), base, (.26, .255, .25))
    oil = _ramp(N, L, _noise(N, L, p, .55, 3, .5, dist=.6), 0., 1., .6, .72)
    base = _mixc(N, L, oil, base, (.025, .024, .023))
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(p, sep.inputs[0])
    jx = _math(N, L, "PINGPONG", _math(N, L, "DIVIDE", sep.outputs[0], 3.214), .5)
    jy = _math(N, L, "PINGPONG", _math(N, L, "DIVIDE", sep.outputs[1], 3.214), .5)
    joint = _ramp(N, L, _math(N, L, "MINIMUM", jx, jy), 1., 0., .002, .006)
    vor = N.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = .9
    vor.inputs["Detail"].default_value = 2.
    L.new(p, vor.inputs["Vector"])
    crack = _math(N, L, "MULTIPLY", _ramp(N, L, vor.outputs["Distance"], 1., 0., .0, .012),
                  _ramp(N, L, _noise(N, L, p, .8, 2, .5), 0., 1., .5, .6))
    dark = _math(N, L, "MAXIMUM", joint, crack)
    base = _mixc(N, L, dark, base, (.012, .012, .012))
    sep2 = N.new("ShaderNodeSeparateXYZ")
    L.new(p, sep2.inputs[0])
    ax = _math(N, L, "ABSOLUTE", sep2.outputs[0])
    feet = None
    for bx in (BELT1, BELT2):
        d = _math(N, L, "ABSOLUTE", _math(N, L, "SUBTRACT", ax, bx))
        band = _ramp(N, L, d, 1., 0., BELTW - .1, BELTW + 1.1)
        feet = band if feet is None else _math(N, L, "MAXIMUM", feet, band)
    dx = _math(N, L, "SUBTRACT", sep2.outputs[0], -4.42)
    dy = _math(N, L, "SUBTRACT", sep2.outputs[1], 14.46)
    rr = _math(N, L, "SQRT", _math(N, L, "ADD", _math(N, L, "MULTIPLY", dx, dx), _math(N, L, "MULTIPLY", dy, dy)))
    pool = _ramp(N, L, rr, 1., 0., .8, 3.2)
    grime_n = _noise(N, L, p, 1.1, 7, .65, dist=.5)
    grime = _math(N, L, "MULTIPLY", _math(N, L, "MAXIMUM", feet, pool), _ramp(N, L, grime_n, .35, 1., .3, .7))
    base = _mixc(N, L, _math(N, L, "MULTIPLY", grime, .8), base, (.014, .013, .012))
    oil2 = _math(N, L, "MULTIPLY", _math(N, L, "MAXIMUM", _math(N, L, "MULTIPLY", feet, .7), pool),
                 _ramp(N, L, _noise(N, L, p, .9, 3, .5, dist=.8), 0., 1., .55, .65))
    oil = _math(N, L, "MAXIMUM", oil, oil2)
    wet = _ramp(N, L, _noise(N, L, _scaled(N, L, p, .45, .22, 1.), .7, 4, .5, dist=.3), 0., 1., .52, .6)
    wet = _math(N, L, "MAXIMUM", wet, oil2)
    base = _mixc(N, L, _math(N, L, "MULTIPLY", wet, .55), base, (.01, .01, .01))
    L.new(base, bsdf.inputs["Base Color"])
    rough = _math(N, L, "SUBTRACT", _ramp(N, L, fine, .7, .95, .3, .7), _math(N, L, "MULTIPLY", oil, .55))
    rough = _math(N, L, "MAXIMUM", _math(N, L, "MULTIPLY", rough, _math(N, L, "SUBTRACT", 1., wet)), .035)
    L.new(rough, bsdf.inputs["Roughness"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .35
    bump.inputs["Distance"].default_value = .004
    L.new(_math(N, L, "SUBTRACT", _math(N, L, "ADD", fine, _math(N, L, "MULTIPLY", mid, .5)), _math(N, L, "MULTIPLY", dark, 2.)), bump.inputs["Height"])
    L.new(bump.outputs[0], bsdf.inputs["Normal"])
    _MATS[name] = mat
    return mat


def mat_brick(name="hall_brick"):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (1100, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (800, 0))
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    p = _world_pos(N)
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(p, sep.inputs[0])
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(sep.outputs[1], comb.inputs[0])
    L.new(sep.outputs[2], comb.inputs[1])
    L.new(sep.outputs[0], comb.inputs[2])
    br = N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1.
    br.inputs["Mortar Size"].default_value = .011
    br.inputs["Brick Width"].default_value = .23
    br.inputs["Row Height"].default_value = .075
    br.inputs["Color1"].default_value = (.15, .13, .12, 1)
    br.inputs["Color2"].default_value = (.09, .08, .075, 1)
    br.inputs["Mortar"].default_value = (.2, .2, .19, 1)
    L.new(comb.outputs[0], br.inputs["Vector"])
    soot = _ramp(N, L, _noise(N, L, _scaled(N, L, p, 1., .6, .15), .5, 5, .6), 0., 1., .35, .75)
    col = _mixc(N, L, soot, br.outputs["Color"], (.025, .024, .023))
    L.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .9
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .5
    bump.inputs["Distance"].default_value = .01
    L.new(_math(N, L, "ADD", _math(N, L, "MULTIPLY", br.outputs["Fac"], -1.), _math(N, L, "MULTIPLY", _noise(N, L, p, 30., 5, .7), .3)), bump.inputs["Height"])
    L.new(bump.outputs[0], bsdf.inputs["Normal"])
    _MATS[name] = mat
    return mat


def mat_window_glass(name="hall_winglass"):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    p = _world_pos(N)
    dirt = _ramp(N, L, _noise(N, L, _scaled(N, L, p, 1., 1., .4), 1.8, 6, .65), 0., 1., .35, .8)
    tr = N.new("ShaderNodeBsdfTranslucent")
    L.new(_mixc(N, L, dirt, (.9, .9, .9), (.35, .34, .32)), tr.inputs["Color"])
    gl = N.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = .15
    mix1 = N.new("ShaderNodeMixShader")
    mix1.inputs[0].default_value = .12
    L.new(tr.outputs[0], mix1.inputs[1])
    L.new(gl.outputs[0], mix1.inputs[2])
    em = N.new("ShaderNodeEmission")
    lp = N.new("ShaderNodeLightPath")
    seen = _math(N, L, "MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Glossy Ray"])
    L.new(_math(N, L, "MULTIPLY", _ramp(N, L, dirt, 2.2, .9), seen), em.inputs["Strength"])
    mat.cycles.emission_sampling = "NONE"
    add = N.new("ShaderNodeAddShader")
    L.new(mix1.outputs[0], add.inputs[0])
    L.new(em.outputs[0], add.inputs[1])
    tp = N.new("ShaderNodeBsdfTransparent")
    mix2 = N.new("ShaderNodeMixShader")
    L.new(lp.outputs["Is Shadow Ray"], mix2.inputs[0])
    L.new(add.outputs[0], mix2.inputs[1])
    L.new(tp.outputs[0], mix2.inputs[2])
    L.new(mix2.outputs[0], out.inputs["Surface"])
    _MATS[name] = mat
    return mat


def mat_painted_glass(name="hall_paintglass"):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = _n(N, "ShaderNodeBsdfPrincipled", (600, 0))
    p = _world_pos(N)
    thin = _ramp(N, L, _noise(N, L, _scaled(N, L, p, 2., 2., 2.), 2.5, 6, .7), 0., 1., .62, .8)
    bsdf.inputs["Base Color"].default_value = (.035, .035, .033, 1)
    bsdf.inputs["Roughness"].default_value = .35
    bsdf.inputs["Emission Color"].default_value = (1, 1, 1, 1)
    L.new(_math(N, L, "MULTIPLY", thin, .8), bsdf.inputs["Emission Strength"])
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    _MATS[name] = mat
    return mat


def mat_glow(name, strength, dirty=True):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    em = N.new("ShaderNodeEmission")
    if dirty:
        p = _world_pos(N)
        k = _ramp(N, L, _noise(N, L, _scaled(N, L, p, .8, .8, .8), .9, 6, .6), strength * .45, strength, .35, .7)
        L.new(k, em.inputs["Strength"])
    else:
        em.inputs["Strength"].default_value = strength
    L.new(em.outputs[0], out.inputs["Surface"])
    _MATS[name] = mat
    return mat


def mat_haze(name, density):
    if name in _MATS:
        return _MATS[name]
    mat = bpy.data.materials.new(name)
    nt, N, L = _nodes(mat)
    out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
    vol = N.new("ShaderNodeVolumePrincipled")
    vol.inputs["Anisotropy"].default_value = .45
    vol.inputs["Color"].default_value = (1, 1, 1, 1)
    vol.inputs["Density"].default_value = density
    L.new(vol.outputs[0], out.inputs["Volume"])
    _MATS[name] = mat
    return mat


class MB:

    def __init__(self, mats):
        self.bm = bmesh.new()
        self.mats = list(mats)

    def _tag(self, verts, m):
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = m

    def box(self, c, h, m=0, rot=None):
        M = Matrix.Translation(Vector(c))
        if rot is not None:
            M = M @ rot.to_4x4()
        M = M @ Matrix.Diagonal((h[0] * 2, h[1] * 2, h[2] * 2, 1.))
        r = bmesh.ops.create_cube(self.bm, size=1., matrix=M)
        self._tag(r["verts"], m)

    def span(self, a, b, w, t, m=0, up=Vector((0, 0, 1))):
        a, b = Vector(a), Vector(b)
        d = b - a
        ln = d.length
        if ln < 1e-6:
            return
        z = d / ln
        x = z.cross(up)
        if x.length < 1e-4:
            x = z.cross(Vector((1, 0, 0)))
        x.normalize()
        y = z.cross(x)
        R = Matrix((x, y, z)).transposed()
        self.box((a + b) * .5, (w * .5, t * .5, ln * .5), m, R)

    def cyl(self, a, b, r, seg=24, m=0, r2=None, caps=True):
        a, b = Vector(a), Vector(b)
        d = b - a
        ln = d.length
        R = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        M = Matrix.Translation((a + b) * .5) @ R
        res = bmesh.ops.create_cone(self.bm, cap_ends=caps, cap_tris=False, segments=seg, radius1=r,
                                    radius2=r if r2 is None else r2, depth=ln, matrix=M)
        self._tag(res["verts"], m)

    def ring(self, c, axis, R, r, seg=32, rseg=8, m=0):
        Q = Vector(axis).normalized().to_track_quat("Z", "Y").to_matrix()
        verts = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for j in range(rseg):
                b = 2 * math.pi * j / rseg
                p = Vector(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
                verts.append(self.bm.verts.new(Vector(c) + Q @ p))
        for i in range(seg):
            for j in range(rseg):
                i2, j2 = (i + 1) % seg, (j + 1) % rseg
                f = self.bm.faces.new((verts[i * rseg + j], verts[i2 * rseg + j], verts[i2 * rseg + j2], verts[i * rseg + j2]))
                f.material_index = m
                f.smooth = True

    def sphere(self, c, r, m=0, seg=12, rings=8):
        M = Matrix.Translation(Vector(c))
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=seg, v_segments=rings, radius=r, matrix=M)
        self._tag(res["verts"], m)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.smooth = True

    def quad(self, pts, m=0):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = m

    def build(self, name, coll, bevel=0., smooth_angle=35., loc=(0, 0, 0)):
        me = bpy.data.meshes.new(name)
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        self.bm.to_mesh(me)
        self.bm.free()
        for mt in self.mats:
            me.materials.append(mt)
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
        ob = bpy.data.objects.new(name, me)
        ob.location = loc
        coll.objects.link(ob)
        if bevel > 0:
            bv = ob.modifiers.new("bevel", "BEVEL")
            bv.width = bevel
            bv.segments = 2
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(40)
            bv.harden_normals = True
            bv.miter_outer = "MITER_ARC"
        return ob


_RIVET = {}


def rivet_head(kind="rivet"):
    if kind in _RIVET:
        return _RIVET[kind]
    coll = kit_collection()
    bm = bmesh.new()
    if kind == "rivet":
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.)
        for v in list(bm.verts):
            if v.co.z < -.05:
                bm.verts.remove(v)
        for v in bm.verts:
            v.co.z = max(v.co.z, 0.) * .55
    else:
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=1., radius2=1., depth=.7,
                              matrix=Matrix.Translation((0, 0, .35)))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=1.35, radius2=1.35, depth=.15,
                              matrix=Matrix.Translation((0, 0, .075)))
    me = bpy.data.meshes.new("rivet_" + kind)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_iron())
    me.shade_smooth()
    if kind != "rivet":
        me.set_sharp_from_angle(angle=math.radians(30))
    ob = bpy.data.objects.new("KIT_" + kind, me)
    coll.objects.link(ob)
    _RIVET[kind] = ob
    return ob


def _rivet_group(kind):
    name = f"HALL_rivets_{kind}"
    g = bpy.data.node_groups.get(name)
    if g:
        return g
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = "ORIGINAL"
    oi.inputs["As Instance"].default_value = True
    oi.inputs["Object"].default_value = rivet_head(kind)
    nrm = N.new("GeometryNodeInputNamedAttribute")
    nrm.data_type = "FLOAT_VECTOR"
    nrm.inputs["Name"].default_value = "nrm"
    rs = N.new("GeometryNodeInputNamedAttribute")
    rs.data_type = "FLOAT"
    rs.inputs["Name"].default_value = "rs"
    al = N.new("FunctionNodeAlignRotationToVector")
    al.axis = "Z"
    L.new(nrm.outputs["Attribute"], al.inputs["Vector"])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(gi.outputs["Geometry"], iop.inputs["Points"])
    L.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    L.new(al.outputs["Rotation"], iop.inputs["Rotation"])
    L.new(rs.outputs["Attribute"], iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs["Geometry"])
    return g


class Rivets:
    def __init__(self):
        self.p, self.n, self.r = [], [], []

    def add(self, p, n, r=.03):
        self.p.append(tuple(p))
        self.n.append(tuple(n))
        self.r.append(r)

    def line(self, a, b, n, pitch, r=.03, skip_ends=0):
        a, b = Vector(a), Vector(b)
        k = max(1, int((b - a).length / pitch))
        for i in range(skip_ends, k + 1 - skip_ends):
            self.add(a.lerp(b, i / k), n, r)

    def circle(self, c, axis, R, count, r=.03, normal_out=False):
        Q = Vector(axis).normalized().to_track_quat("Z", "Y").to_matrix()
        for i in range(count):
            a = 2 * math.pi * i / count
            off = Q @ Vector((math.cos(a) * R, math.sin(a) * R, 0))
            self.add(Vector(c) + off, (off.normalized() if normal_out else Vector(axis)), r)

    def build(self, name, coll, kind="rivet"):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.p, [], [])
        a = me.attributes.new("nrm", "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", [c for v in self.n for c in v])
        b = me.attributes.new("rs", "FLOAT", "POINT")
        b.data.foreach_set("value", self.r)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        md = ob.modifiers.new("rivets", "NODES")
        md.node_group = _rivet_group(kind)
        return ob


def kit_collection():
    c = bpy.data.collections.get("HALL_KIT")
    if c is None:
        c = bpy.data.collections.new("HALL_KIT")
        bpy.context.scene.collection.children.link(c)
        _exclude(c)
    return c


def _exclude(coll):
    def walk(lc):
        if lc.collection == coll:
            lc.exclude = True
            return True
        return any(walk(ch) for ch in lc.children)
    for vl in bpy.context.scene.view_layers:
        walk(vl.layer_collection)


def new_collection(name, parent=None, exclude=False):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    if exclude:
        _exclude(c)
    return c


def _pillar(coll, rng):
    iron, brass = mat_iron(), mat_brass()
    mb = MB([iron, mat_iron("hall_iron_dark", base=.035, rust=.5)])
    rv = Rivets()
    hw = .69 * S
    for sx in (-1, 1):
        x0 = sx * PILX
        mb.box((x0, 0, ROOFZ / 2), (hw, hw, ROOFZ / 2))
        for cx in (-1, 1):
            for cy in (-1, 1):
                ax, ay = x0 + cx * (hw + .02), cy * (hw + .02)
                mb.box((ax, ay - cy * .085, ROOFZ / 2), (.02, .085, ROOFZ / 2))
                mb.box((ax - cx * .085, ay, ROOFZ / 2), (.085, .02, ROOFZ / 2))
                rv.line((ax + cx * .022, ay - cy * .1, 2.4), (ax + cx * .022, ay - cy * .1, ROOFZ - .3), (cx, 0, 0), .13, .03)
                rv.line((ax - cx * .1, ay + cy * .022, 2.4), (ax - cx * .1, ay + cy * .022, ROOFZ - .3), (0, cy, 0), .13, .03)
        z = 2.57 * 1.5
        while z < ROOFZ - 1.:
            mb.box((x0, 0, z), (hw + .06, hw + .06, .09), 1)
            for zz in (z - .05, z + .05):
                for face in range(4):
                    n = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)][face]
                    if face < 2:
                        a = (x0 + n[0] * (hw + .06), -hw + .15, zz)
                        b = (x0 + n[0] * (hw + .06), hw - .15, zz)
                    else:
                        a = (x0 - hw + .15, n[1] * (hw + .06), zz)
                        b = (x0 + hw - .15, n[1] * (hw + .06), zz)
                    rv.line(a, b, n, .11, .028)
            z += 2.57
        for face in range(4):
            n = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)][face]
            p = (x0 + n[0] * (hw + .005), n[1] * (hw + .005), 0)
            mb.box((p[0], p[1], ROOFZ / 2), (.006 + abs(n[1]) * .13, .006 + abs(n[0]) * .13, ROOFZ / 2), 1)
            t = Vector((abs(n[1]), abs(n[0]), 0))
            for off in (-.075, .075):
                q = Vector(p) + Vector(n) * .008 + t * off
                rv.line((q.x, q.y, 2.5), (q.x, q.y, ROOFZ - .4), n, .12, .028)
        mb.box((x0, 0, 1.125), (1.17 * S * .5 * 2, 1.17 * S, 1.125))
        mb.box((x0, 0, 2.32), (.93 * S * .5 * 2, .93 * S, .11))
        mb.box((x0, 0, .08), (1.3 * S, 1.3 * S, .08), 1)
        for cx in (-1, 1):
            for cy in (-1, 1):
                for k in range(3):
                    rv.add((x0 + cx * (1.3 * S - .18), cy * (1.3 * S - .18 - k * .5), .16), (0, 0, 1), .045)
                    rv.add((x0 + cx * (1.3 * S - .18 - k * .5), cy * (1.3 * S - .18), .16), (0, 0, 1), .045)
        mb.box((x0, 0, GIRZ - 1.45), (1.12, 1.12, .2))
        mb.box((x0, 0, GIRZ - 1.95), (.98, .98, .3))
        for cy in (-1, 1):
            mb.span((x0, cy * hw, GIRZ - 4.), (x0, cy * 1.7, GIRZ - 1.2), .25, .06)
        px, py = sx * (PILX - 1.02 * S * .9), -.48
        mb.cyl((px, py, 0), (px, py, ROOFZ - 2), .177, 20)
        for z in [k * 3.214 + 1.6 for k in range(12)]:
            mb.box((px, py, z), (.25, .25, .06))
            mb.box(((px + sx * hw * .4 + x0 * .0 + (x0 - sx * hw - px) * .5), py, z), (abs(x0 - sx * hw - px) * .5 + .02, .05, .04))
            rv.circle((px, py, z + .065), (0, 0, 1), .21, 6, .018)
        for z in (3.2, 11.25, 19.3, 27.3, 35.3):
            mb.cyl((px, py, z - .05), (px, py, z + .05), .26, 24)
            rv.circle((px, py, z + .055), (0, 0, 1), .22, 8, .02, False)
    o = mb.build("pillars", coll, bevel=.012)
    rv.build("pillars_rivets", coll)
    return o


def _lattice_girders(coll):
    mb = MB([mat_iron()])
    rv = Rivets()
    hh, pitch, w = .65 * S, 1.25 * S, .2 * S
    for sx in (-1, 1):
        x0 = sx * PILX
        for zc in (GIRZ - hh, GIRZ + hh):
            mb.box((x0, 0, zc), (w, CELL / 2, .05))
            for side in (-1, 1):
                mb.box((x0 + side * (w - .02), 0, zc - (zc - GIRZ) / abs(zc - GIRZ) * .14), (.02, CELL / 2, .14))
                rv.line((x0 + side * (w + .002), -CELL / 2 + .1, zc - (zc - GIRZ) / abs(zc - GIRZ) * .16),
                        (x0 + side * (w + .002), CELL / 2 - .1, zc - (zc - GIRZ) / abs(zc - GIRZ) * .16), (side, 0, 0), .17, .018)
            rv.line((x0 - w + .06, -CELL / 2 + .1, zc + (zc - GIRZ) / abs(zc - GIRZ) * .052),
                    (x0 - w + .06, CELL / 2 - .1, zc + (zc - GIRZ) / abs(zc - GIRZ) * .052), (0, 0, (zc - GIRZ) / abs(zc - GIRZ)), .17, .016)
            rv.line((x0 + w - .06, -CELL / 2 + .1, zc + (zc - GIRZ) / abs(zc - GIRZ) * .052),
                    (x0 + w - .06, CELL / 2 - .1, zc + (zc - GIRZ) / abs(zc - GIRZ) * .052), (0, 0, (zc - GIRZ) / abs(zc - GIRZ)), .17, .016)
        mb.box((x0, 0, GIRZ + hh + .09), (.14, CELL / 2, .02))
        mb.box((x0, 0, GIRZ + hh + .16), (.035, CELL / 2, .06))
        mb.box((x0, 0, GIRZ + hh + .215), (.05, CELL / 2, .015))
        for k in range(int(CELL / .6)):
            for side in (-1, 1):
                mb.box((x0 + side * .09, -CELL / 2 + (k + .5) * .6, GIRZ + hh + .13), (.04, .06, .02))
                rv.add((x0 + side * .11, -CELL / 2 + (k + .5) * .6, GIRZ + hh + .15), (0, 0, 1), .014)
        n = int(round(CELL / pitch))
        for k in range(n):
            y0 = -CELL / 2 + k * pitch
            y1 = y0 + pitch
            a, b = ((y0, GIRZ - hh + .1), (y1, GIRZ + hh - .1)) if k % 2 == 0 else ((y0, GIRZ + hh - .1), (y1, GIRZ - hh + .1))
            for side in (-1, 1):
                xx = x0 + side * .12
                mb.span((xx, a[0], a[1]), (xx, b[0], b[1]), .2, .025, up=Vector((1, 0, 0)))
            mb.box((x0, y0, GIRZ), (w * .6, .035, hh - .1))
            for side in (-1, 1):
                for zc in (GIRZ - hh + .22, GIRZ + hh - .22):
                    mb.box((x0 + side * (w * .62), y0, zc), (.012, .3, .18))
                    for dy in (-.18, 0, .18):
                        for dz in (-.08, .08):
                            rv.add((x0 + side * (w * .62 + .013), y0 + dy, zc + dz), (side, 0, 0), .017)
    o = mb.build("girders", coll, bevel=.008)
    rv.build("girders_rivets", coll)
    return o


def _cross_truss(coll):
    mb = MB([mat_iron()])
    rv = Rivets()
    hh = .55 * S
    for zc in (TRUSSZ - hh, TRUSSZ + hh):
        mb.box((0, 0, zc), (WALLX, .19, .14))
        mb.box((0, 0, zc), (WALLX, .05, .2))
        for side in (-1, 1):
            rv.line((-WALLX + .2, side * .195, zc), (WALLX - .2, side * .195, zc), (0, side, 0), .2, .018)
    step = 1.1 * S
    n = int(2 * WALLX / step)
    for k in range(n):
        x0 = -WALLX + k * step
        x1 = x0 + step
        a, b = ((x0, TRUSSZ - hh), (x1, TRUSSZ + hh)) if k % 2 == 0 else ((x0, TRUSSZ + hh), (x1, TRUSSZ - hh))
        for side in (-1, 1):
            mb.span((a[0], side * .09, a[1]), (b[0], side * .09, b[1]), .16, .03, up=Vector((0, 1, 0)))
        mb.box((x0, 0, TRUSSZ), (.056, .11, hh))
        for zc in (TRUSSZ - hh + .2, TRUSSZ + hh - .2):
            for side in (-1, 1):
                mb.box((x0, side * .13, zc), (.28, .01, .17))
                for dx in (-.16, 0, .16):
                    rv.add((x0 + dx, side * .142, zc), (0, side, 0), .016)
    o = mb.build("truss", coll, bevel=.006)
    rv.build("truss_rivets", coll)
    return o


def _roof(coll):
    mb = MB([mat_iron(), mat_glow("hall_roofglass", .35)])
    rv = Rivets()

    def top(x):
        return ROOFZ + RIDGE * (1 - abs(x) / WALLX)
    mb.box((0, 0, ROOFZ), (WALLX, .16, .12))
    for sx in (-1, 1):
        mb.span((0, 0, top(0)), (sx * WALLX, 0, top(sx * WALLX)), .3, .22, up=Vector((0, 1, 0)))
    step = 1.05 * S
    n = int(WALLX / step)
    for sx in (-1, 1):
        for k in range(n):
            x0, x1 = sx * k * step, sx * (k + 1) * step
            if k % 2 == 0:
                mb.span((x0, 0, ROOFZ), (x1, 0, top(x1)), .12, .07, up=Vector((0, 1, 0)))
            else:
                mb.span((x0, 0, top(x0)), (x1, 0, ROOFZ), .12, .07, up=Vector((0, 1, 0)))
            mb.box((x1, 0, (ROOFZ + top(x1)) / 2), (.05, .09, (top(x1) - ROOFZ) / 2))
            rv.add((x1, .17, ROOFZ), (0, 1, 0), .02)
            rv.add((x1, -.17, ROOFZ), (0, -1, 0), .02)
    for sx in (-1, 1):
        x = 0.
        while x <= WALLX:
            mb.box((sx * x, 0, top(sx * x) + .48 * .5 + .2), (.11, CELL / 2, .16))
            x += 1.4 * S
    for sx in (-1, 1):
        z0, z1 = top(0) + .74, top(sx * WALLX) + .74
        mb.quad([(0, -CELL / 2, z0), (sx * WALLX, -CELL / 2, z1), (sx * WALLX, CELL / 2, z1), (0, CELL / 2, z0)][::sx], 1)
        y = -CELL / 2
        while y < CELL / 2:
            mb.span((0, y, z0 - .05), (sx * WALLX, y, z1 - .05), .05, .09, up=Vector((0, 1, 0)))
            y += .6
    o = mb.build("roof", coll, bevel=.0)
    rv.build("roof_rivets", coll)
    return o


def _walls(coll, rng):
    brick, iron, glass = mat_brick(), mat_iron(), mat_window_glass()
    mb = MB([brick, iron, glass, mat_grating("hall_grate_cat", "Y", .06, .006, .3, .016), mat_painted_glass()])
    rv = Rivets()
    t = .55
    for sx in (-1, 1):
        xi = sx * WALLX
        xc = sx * (WALLX + t / 2)
        mb.box((xc, 0, WIN_Z0 / 2), (t / 2, CELL / 2, WIN_Z0 / 2))
        top_h = ROOFZ + 1.2 - WIN_Z1
        mb.box((xc, 0, WIN_Z1 + top_h / 2), (t / 2, CELL / 2, top_h / 2))
        side_w = CELL / 2 - WIN_Y
        for sy in (-1, 1):
            mb.box((xc, sy * (WIN_Y + side_w / 2), (WIN_Z0 + WIN_Z1) / 2), (t / 2, side_w / 2, (WIN_Z1 - WIN_Z0) / 2))
        mb.box((xi - sx * .08, 0, WIN_Z0 - .1), (.2, WIN_Y + .25, .1), 1)
        mb.box((xi - sx * .03, 0, WIN_Z1 + .2), (.12, WIN_Y + .35, .2), 1)
        xw = sx * (WALLX + .22)
        ny = int(round(2 * WIN_Y / MULL))
        nz = int(round((WIN_Z1 - WIN_Z0) / MULL))
        for i in range(ny + 1):
            y = -WIN_Y + i * 2 * WIN_Y / ny
            mb.box((xw, y, (WIN_Z0 + WIN_Z1) / 2), (.06, .072, (WIN_Z1 - WIN_Z0) / 2), 1)
            for k in range(3 if i < ny else 0):
                yy = y + (k + 1) * (2 * WIN_Y / ny) / 3
                if k < 2:
                    mb.box((xw, yy, (WIN_Z0 + WIN_Z1) / 2), (.025, .014, (WIN_Z1 - WIN_Z0) / 2), 1)
        for j in range(nz + 1):
            z = WIN_Z0 + j * (WIN_Z1 - WIN_Z0) / nz
            mb.box((xw, 0, z), (.06, WIN_Y, .072), 1)
            for k in range(1, 4):
                if j < nz:
                    mb.box((xw, 0, z + k * (WIN_Z1 - WIN_Z0) / nz / 4), (.025, WIN_Y, .012), 1)
        pw, ph = 2 * WIN_Y / ny / 3, (WIN_Z1 - WIN_Z0) / nz / 4
        clear_cols = {i for i in range(ny * 3) if rng.random() < .45}
        for i in range(ny * 3):
            for j in range(nz * 4):
                if rng.random() < .06:
                    continue
                y0, z0 = -WIN_Y + i * pw, WIN_Z0 + j * ph
                xg = sx * (WALLX + .25)
                pts = [(xg, y0, z0), (xg, y0 + pw, z0), (xg, y0 + pw, z0 + ph), (xg, y0, z0 + ph)]
                clear = (i in clear_cols and rng.random() < .9) or rng.random() < .15
                mb.quad(pts if sx < 0 else pts[::-1], 2 if clear else 4)
        for sy in (-1, 1):
            mb.box((xi - sx * .3, sy * (CELL / 2 - .4), ROOFZ / 2 + .3), (.32, .4, ROOFZ / 2 + .3), 1)
            rv.line((xi - sx * .625, sy * (CELL / 2 - .1), 1.), (xi - sx * .625, sy * (CELL / 2 - .1), ROOFZ), (-sx, 0, 0), .2, .02)
            rv.line((xi - sx * .625, sy * (CELL / 2 - .7), 1.), (xi - sx * .625, sy * (CELL / 2 - .7), ROOFZ), (-sx, 0, 0), .2, .02)
        mb.box((xi - sx * .25, 0, 8. * S), (.25, CELL / 2, .24), 1)
        rv.line((xi - sx * .505, -CELL / 2, 8. * S + .16), (xi - sx * .505, CELL / 2, 8. * S + .16), (-sx, 0, 0), .18, .018)
        rv.line((xi - sx * .505, -CELL / 2, 8. * S - .16), (xi - sx * .505, CELL / 2, 8. * S - .16), (-sx, 0, 0), .18, .018)
        x0, x1 = sx * 9.6 * S, xi
        xm = (x0 + x1) / 2
        hwid = abs(x1 - x0) / 2
        mb.box((xm, 0, CATZ - .2), (hwid, CELL / 2, .025), 1)
        mb.box((x0, 0, CATZ - .1), (.04, CELL / 2, .16), 1)
        q = [(xm - hwid, -CELL / 2, CATZ + .005), (xm + hwid, -CELL / 2, CATZ + .005), (xm + hwid, CELL / 2, CATZ + .005),
             (xm - hwid, CELL / 2, CATZ + .005)]
        mb.quad(q, 3)
        mb.box((x0 + sx * .02, 0, CATZ + .1), (.006, CELL / 2, .1), 1)
        for z in (CATZ + .55, CATZ + 1.05):
            mb.cyl((x0, -CELL / 2, z), (x0, CELL / 2, z), .03 if z > CATZ + .6 else .022, 12, 1)
        for k in range(8):
            y = -CELL / 2 + (k + .5) * CELL / 8
            mb.box((x0, y, CATZ + .55), (.025, .025, .55), 1)
        for y in (-CELL / 4, CELL / 4):
            mb.span((xi - sx * .1, y, 7.6 * S - .5), (x0 + sx * .4, y, CATZ - .22), .12, .2, 1, up=Vector((0, 1, 0)))
            mb.box((xi - sx * .1, y, 7.6 * S - .5), (.1, .2, .3), 1)
            mb.box((xm, y, CATZ - .32), (hwid, .07, .1), 1)
    o = mb.build("walls", coll, bevel=.01)
    rv.build("walls_rivets", coll)
    return o


def _cross_catwalk(coll):
    mb = MB([mat_iron(), mat_grating("hall_grate_x", "X", .06, .006, .3, .016)])
    rv = Rivets()
    z = CATZ
    w = .7 * S
    mb.box((0, 0, z - .29), (WALLX, .06, .18))
    for sy in (-1, 1):
        mb.box((0, sy * (w - .04), z - .2), (WALLX, .04, .15))
        rv.line((-WALLX, sy * w, z - .2), (WALLX, sy * w, z - .2), (0, sy, 0), .25, .018)
        mb.box((0, sy * (w - .02), z + .1), (WALLX, .006, .1))
        for zz, r in ((z + .55, .022), (z + 1.05, .03)):
            mb.cyl((-WALLX, sy * (w - .02), zz), (WALLX, sy * (w - .02), zz), r, 12)
        x = -WALLX
        while x < WALLX:
            mb.box((x, sy * (w - .02), z + .55), (.025, .025, .55))
            x += 1.1 * S
    mb.quad([(-WALLX, -w, z + .005), (WALLX, -w, z + .005), (WALLX, w, z + .005), (-WALLX, w, z + .005)], 1)
    for sx in (-1, 1):
        for x in (sx * 2.2, sx * 9.):
            for sy in (-1, 1):
                mb.cyl((x, sy * w, z - .2), (x, sy * .12, TRUSSZ - .9), .025, 8)
    o = mb.build("crosswalk", coll, bevel=.005)
    rv.build("crosswalk_rivets", coll)
    return o


def _floor_walkway(coll):
    mb = MB([mat_iron(), mat_grating("hall_grate_walk", "Y", .03, .005, .1, .006), mat_steel("hall_chainsteel", .16, .45)])
    rv = Rivets()
    h = .24 * S
    for sx in (-1, 1):
        mb.box((sx * (WALKW - .05), 0, h / 2), (.05, CELL / 2, h / 2))
        rv.line((sx * WALKW, -CELL / 2 + .1, h * .5), (sx * WALKW, CELL / 2 - .1, h * .5), (sx, 0, 0), .25, .016)
    for k in range(int(CELL / 1.6)):
        mb.box((0, -CELL / 2 + (k + .5) * 1.6, h * .45), (WALKW - .1, .04, h * .4))
    mb.box((0, 0, h - .06), (WALKW - .05, CELL / 2, .006), 0)
    mb.quad([(-WALKW, -CELL / 2, h), (WALKW, -CELL / 2, h), (WALKW, CELL / 2, h), (-WALKW, CELL / 2, h)], 1)
    for sx in (-1, 1):
        x = sx * (WALKW + .02)
        for k in range(int(CELL / 1.6)):
            y = -CELL / 2 + (k + .5) * 1.6
            mb.cyl((x, y, h), (x, y, h + 1.0), .024, 10, 2)
            mb.cyl((x, y, h), (x, y, h + .02), .06, 12, 2)
        mb.cyl((x, -CELL / 2, h + 1.0), (x, CELL / 2, h + 1.0), .03, 14, 2)
        mb.cyl((x, -CELL / 2, h + .52), (x, CELL / 2, h + .52), .02, 10, 2)
        mb.box((x, 0, h + .07), (.004, CELL / 2, .07), 0)
    for sx in (-1, 1):
        for y in (-CELL / 4, CELL / 4):
            x = sx * (BELT1 + BELTW + 1.1)
            mb.box((x, y, .006), (.32, .32, .006), 0)
            for i in range(7):
                mb.box((x - .27 + i * .09, y, .014), (.012, .27, .01), 1)
    o = mb.build("walkway", coll, bevel=.003)
    rv.build("walkway_rivets", coll)
    return o


def _boilers(coll, rng):
    iron, brass, steel = mat_iron("hall_boiler", base=.07, rust=.45), mat_brass(), mat_steel()
    mb = MB([iron, brass, steel, mat_iron()])
    rv = Rivets()
    bolts = Rivets()
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * 11.05 * S, sy * 2.5 * S
            hr = (.78 - .08 * rng.random()) * S
            H = 5.6 * S
            mb.cyl((cx, cy, 0), (cx, cy, H), hr, 48)
            mb.sphere((cx, cy, H), hr, 0, 48, 24)
            mb.cyl((cx, cy, 0), (cx, cy, .35), hr + .12, 48)
            z = .9
            while z < H - .3:
                mb.cyl((cx, cy, z - .07), (cx, cy, z + .07), hr + .025, 48)
                rv.circle((cx, cy, z), (0, 0, 1), hr + .03, 64, .022, True)
                z += .9 * S
            for k in range(4):
                a = k * math.pi / 2 + .3
                n = Vector((math.cos(a), math.sin(a), 0))
                rv.line((cx + n.x * (hr + .005), cy + n.y * (hr + .005), .5), (cx + n.x * (hr + .005), cy + n.y * (hr + .005), H - .2), n, .12, .02)
            mx = cx - sx * (hr + .02)
            mb.cyl((mx + sx * .05, cy, 2.), (mx - sx * .08, cy, 2.), .42, 32, 3)
            bolts.circle((mx - sx * .085, cy, 2.), (-sx, 0, 0), .36, 16, .028)
            v = Vector((cx - sx * (hr + .35 * S), cy + .2 * S, 1.6 * S))
            mb.cyl(v + Vector((sx * .5, 0, 0)), v, .05, 12, 1)
            mb.cyl(v + Vector((sx * .62, 0, 0)), v + Vector((sx * .35, 0, 0)), .12, 16, 1)
            mb.ring(v, (1, 0, 0), .3 * S, .035 * S, 40, 10, 1)
            for k in range(6):
                a = k * math.pi / 3
                mb.cyl(v, v + Vector((0, math.cos(a), math.sin(a))) * .3 * S, .022 * S, 8, 1)
            mb.cyl(v - Vector((sx * .03, 0, 0)), v + Vector((sx * .03, 0, 0)), .07, 16, 1)
            g = Vector((cx - sx * (hr + .08 * S), cy - .35 * S, 3.4 * S))
            mb.cyl(g + Vector((sx * .02, 0, 0)), g - Vector((sx * .1, 0, 0)), .2 * S, 32, 1)
            mb.ring(g - Vector((sx * .1, 0, 0)), (1, 0, 0), .2 * S, .025 * S, 32, 8, 1)
            mb.cyl(g + Vector((sx * .25, 0, -.3)), g + Vector((sx * .02, 0, -.3)), .025, 8, 2)
            mb.cyl((cx, cy + .3, H + hr - .1), (cx, cy + .3, H + hr + .5), .14, 20, 1)
            mb.cyl((cx, cy + .3, H + hr + .5), (cx, cy + .3, H + hr + .58), .22, 20, 1)
            lp = Vector((cx + sx * .2 * S, cy, 4.4 * S))
            prev = None
            for i in range(19):
                a = math.pi * i / 18
                p = lp + Vector((sx * .9 * S * math.sin(a) * 0 + sx * .9 * S * (1 - math.cos(a)) * .5, .45 * S * 0, .9 * S * math.sin(a)))
                p = Vector((lp.x + sx * (.9 * S) * (1 - math.cos(a)) * .5 - sx * .3, cy + .45 * S, lp.z - .6 + .9 * S * math.sin(a) * .6))
                if prev is not None:
                    mb.cyl(prev, p, .09 * S, 16, 2)
                prev = p
    for sx in (-1, 1):
        for i in range(4):
            x = sx * (11.6 - .45 * (i % 2)) * S
            z = (2.2 + .62 * i) * S
            r = (.16 + .05 * (i % 3)) * S
            mb.cyl((x, -CELL / 2, z), (x, CELL / 2, z), r, 32, 2)
            for y in ((-CELL / 2 + (i * 1.3 * S) % (4 * S)) + k * 4 * S for k in range(3)):
                if -CELL / 2 < y < CELL / 2 - .2:
                    mb.cyl((x, y - .06, z), (x, y + .06, z), r + .07, 32, 2)
                    bolts.circle((x, y + .065, z), (0, 1, 0), r + .04, 10, .018)
                    bolts.circle((x, y - .065, z), (0, -1, 0), r + .04, 10, .018)
        for y in (-CELL / 2 + 1.2, 0, CELL / 2 - 1.2):
            mb.box((sx * (WALLX - .3), y, 3.0 * S), (.3, .08, 2.2), 3)
            for i in range(4):
                mb.box((sx * ((11.6 - .45 * (i % 2)) * S + (WALLX - (11.6 - .45 * (i % 2)) * S) / 2), y, (2.2 + .62 * i) * S - (.16 + .05 * (i % 3)) * S - .05),
                       ((WALLX - (11.6 - .45 * (i % 2)) * S) / 2, .07, .04), 3)
    o = mb.build("boilers", coll, bevel=.006, smooth_angle=50)
    rv.build("boilers_rivets", coll)
    bolts.build("boilers_bolts", coll, "bolt")
    return o


def _cables(coll, rng):
    mb = MB([mat_steel("hall_cable", .03, .6)])
    for sx in (-1, 1):
        for i, (dx, r, sag, dz) in enumerate([(-.4, .045, 2.9, -.95), (.4, .04, 3.6, -.7), (.72, .03, 1.9, -1.1), (.84, .03, 2.4, -1.25), (.96, .03, 3.1, -1.4)]):
            x = sx * (PILX + dx)
            prev = None
            for k in range(33):
                t = k / 32
                y = -CELL / 2 + t * CELL
                z = GIRZ + dz - sag * 4 * t * (1 - t)
                p = (x, y, z)
                if prev:
                    mb.cyl(prev, p, r, 10, 0, caps=False)
                prev = p
    return mb.build("cables", coll, smooth_angle=80)


def build_bay_collection(variant=0, seed=7):
    name = f"HALL_BAY_{variant}"
    c = bpy.data.collections.get(name)
    if c:
        return c
    c = new_collection(name, kit_collection())
    rng = random.Random(seed + variant * 101)
    _pillar(c, rng)
    _lattice_girders(c)
    _cross_truss(c)
    _roof(c)
    _walls(c, rng)
    if variant % 2 == 0:
        _cross_catwalk(c)
    _floor_walkway(c)
    _boilers(c, rng)
    _cables(c, rng)
    _lamps(c)
    _pillar_dressing(c, rng)
    _floor_plates(c, rng)
    _debris(c, rng)
    return c


def _pillar_dressing(coll, rng):
    iron, brass, steel = mat_iron(), mat_brass(), mat_steel()
    paint = mat_iron("hall_enamel", base=.25, rust=.15, edge=.4)
    mb = MB([iron, brass, steel, paint])
    rv = Rivets()
    hw = .69 * S
    for sx in (-1, 1):
        x0 = sx * PILX
        fx = x0 - sx * (hw + .03)
        jy, jz = .35, 2.9
        mb.box((fx - sx * .16, jy, jz), (.16, .32, .42))
        mb.box((fx - sx * .33, jy, jz), (.012, .29, .39), 3)
        for dz in (-.3, .3):
            mb.cyl((fx - sx * .345, jy - .25, jz + dz - .05), (fx - sx * .345, jy - .25, jz + dz + .05), .025, 10, 1)
        rv.line((fx - sx * .345, jy - .25, jz - .38), (fx - sx * .345, jy + .25, jz - .38), (-sx, 0, 0), .1, .012)
        rv.line((fx - sx * .345, jy - .25, jz + .38), (fx - sx * .345, jy + .25, jz + .38), (-sx, 0, 0), .1, .012)
        for k, dy in enumerate((-.2, 0., .2)):
            x = fx - sx * (.08 + .05 * k)
            mb.cyl((x, jy + dy, jz + .42), (x, jy + dy, GIRZ - .75 * S), .022, 10, 2)
            for z in (jz + 1.6, jz + 4.2, jz + 6.8):
                mb.box((x, jy + dy, z), (.04, .035, .03), 0)
        sy, sz = -.45, 1.9
        mb.box((fx - sx * .12, sy, sz), (.12, .16, .22), 3)
        lever = Vector((fx - sx * .26, sy + .17, sz + .05))
        mb.cyl(lever, lever + Vector((0, .02, .26)), .018, 8, 1)
        mb.sphere(lever + Vector((0, .02, .28)), .035, 1, 10, 6)
        mb.box((fx - sx * .01, 0, 4.6), (.012, .42, .26), 1)
        for dy in (-.36, .36):
            for dz in (-.2, .2):
                rv.add((fx - sx * .025, dy, 4.6 + dz), (-sx, 0, 0), .016)
        bx = x0 + sx * .0
        by = (hw + .04)
        mb.box((bx, by, 1.75), (.03, .03, .08), 0)
        mb.cyl((bx, by + .2, 1.2), (bx, by + .2, 1.55), .17, 20, 3, r2=.12)
        mb.ring((bx, by + .2, 1.55), (0, 0, 1), .17, .012, 24, 6, 3)
        ry = -(hw + .2)
        mb.cyl((x0 - .12, ry, 1.5), (x0 + .12, ry, 1.5), .36, 32, 0)
        for i in range(6):
            mb.ring((x0 - .09 + i * .036, ry, 1.5), (1, 0, 0), .26, .018, 24, 6, 2)
        mb.cyl((x0, -(hw + .02), 1.5), (x0, ry, 1.5), .04, 10, 2)
    o = mb.build("pillar_dressing", coll, bevel=.004, smooth_angle=45)
    rv.build("pillar_dressing_rivets", coll, "bolt")
    return o


def _floor_plates(coll, rng):
    plate = mat_steel("hall_plate", .09, .45, wet=True)
    mb = MB([plate, mat_iron()])
    bolts = Rivets()
    for sx in (-1, 1):
        for xc, w in ((sx * (BELT1 + BELTW + .95), .7), (sx * (BELT2 - BELTW - 1.0), .75)):
            y = -CELL / 2
            while y < CELL / 2 - .1:
                L = min(1.6, CELL / 2 - y)
                tilt = rng.uniform(-.004, .004)
                mb.box((xc, y + L / 2, .012), (w, L / 2 - .006, .012), 0, Matrix.Rotation(tilt, 3, "Y"))
                for dx in (-w + .06, w - .06):
                    for dy in (.06, L - .06):
                        bolts.add((xc + dx, y + dy, .025), (0, 0, 1), .014)
                y += L
        xt = sx * (BELT1 + BELT2) / 2
        mb.box((xt, 0, .006), (.32, CELL / 2, .006), 1)
        for k in range(int(CELL / .25)):
            mb.box((xt, -CELL / 2 + (k + .5) * .25, .016), (.28, .03, .01), 1)
    o = mb.build("floor_plates", coll, bevel=.002)
    bolts.build("floor_plates_bolts", coll, "bolt")
    return o


_DEBRIS = None


def _debris_kit():
    global _DEBRIS
    if _DEBRIS:
        return _DEBRIS
    kc = bpy.data.collections.get("HALL_DEBRIS_KIT") or new_collection("HALL_DEBRIS_KIT", kit_collection())
    porcelain = bpy.data.materials.get("hall_shard") or bpy.data.materials.new("hall_shard")
    porcelain.use_nodes = True
    b = porcelain.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (.82, .8, .76, 1)
    b.inputs["Roughness"].default_value = .45
    items = []
    mb = MB([mat_steel()])
    mb.cyl((0, 0, 0), (0, 0, .014), .018, 6)
    items.append(mb.build("deb_nut", kc, smooth_angle=30))
    mb = MB([mat_steel()])
    mb.ring((0, 0, .002), (0, 0, 1), .016, .0035, 16, 6)
    items.append(mb.build("deb_washer", kc))
    mb = MB([mat_steel()])
    mb.cyl((0, 0, .012), (.11, 0, .012), .009, 10)
    mb.cyl((-.012, 0, .012), (.01, 0, .012), .02, 6)
    items.append(mb.build("deb_bolt", kc, smooth_angle=30))
    mb = MB([mat_steel("hall_tool", .2, .35)])
    mb.box((0, 0, .006), (.11, .012, .005))
    mb.ring((.13, 0, .006), (0, 0, 1), .025, .008, 16, 6)
    mb.ring((-.13, 0, .006), (0, 0, 1), .022, .008, 16, 6)
    items.append(mb.build("deb_spanner", kc))
    for i in range(3):
        bm = bmesh.new()
        r = random.Random(40 + i)
        pts = [(math.cos(a) * r.uniform(.03, .07), math.sin(a) * r.uniform(.02, .05)) for a in sorted(r.uniform(0, 6.28) for _ in range(6))]
        top = [bm.verts.new((x, y, .006 + 1.2 * (x * x + y * y))) for x, y in pts]
        bot = [bm.verts.new((x, y, 1.2 * (x * x + y * y))) for x, y in pts]
        bm.faces.new(top)
        bm.faces.new(bot[::-1])
        for k in range(len(pts)):
            j = (k + 1) % len(pts)
            bm.faces.new((bot[k], bot[j], top[j], top[k]))
        me = bpy.data.meshes.new(f"deb_shard{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(porcelain)
        ob = bpy.data.objects.new(f"deb_shard{i}", me)
        kc.objects.link(ob)
        items.append(ob)
    _DEBRIS = kc
    return kc


def _scatter_group():
    g = bpy.data.node_groups.get("HALL_scatter")
    if g:
        return g
    g = bpy.data.node_groups.new("HALL_scatter", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = "POISSON"
    dist.inputs["Distance Min"].default_value = .05
    dist.inputs["Density Max"].default_value = 3.
    dist.inputs["Seed"].default_value = 11
    L.new(gi.outputs[0], dist.inputs["Mesh"])
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ci.inputs["Collection"].default_value = _debris_kit()
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    L.new(dist.outputs["Points"], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    rnd = N.new("FunctionNodeRandomValue")
    rnd.data_type = "INT"
    rnd.inputs["Min"].default_value = 0
    rnd.inputs["Max"].default_value = 7
    L.new(rnd.outputs["Value"], iop.inputs["Instance Index"])
    rr = N.new("FunctionNodeRandomValue")
    rr.data_type = "FLOAT_VECTOR"
    rr.inputs["Min"].default_value = (0, 0, 0)
    rr.inputs["Max"].default_value = (.05, .05, 6.28)
    rr.inputs["Seed"].default_value = 3
    L.new(rr.outputs["Value"], iop.inputs["Rotation"])
    sc = N.new("FunctionNodeRandomValue")
    sc.inputs["Min"].default_value = .7
    sc.inputs["Max"].default_value = 1.3
    sc.inputs["Seed"].default_value = 5
    L.new(sc.outputs["Value"], iop.inputs["Scale"])
    L.new(iop.outputs[0], go.inputs[0])
    return g


def _debris(coll, rng):
    mb = MB([mat_concrete()])
    for sx in (-1, 1):
        for xc, w in ((sx * (BELT1 + BELTW + .25), .25), (sx * (PILX - 1.3 * S - .2), .25), (sx * (BELT2 + BELTW + .3), .3)):
            mb.quad([(xc - w, -CELL / 2, .03), (xc + w, -CELL / 2, .03), (xc + w, CELL / 2, .03), (xc - w, CELL / 2, .03)])
    ob = mb.build("debris", coll)
    ob.modifiers.new("scatter", "NODES").node_group = _scatter_group()
    return ob


def _lamps(coll):
    shade = mat_iron("hall_enamel", base=.25, rust=.15, edge=.4)
    mb = MB([shade, mat_glow("hall_bulb", 40., dirty=False), mat_steel("hall_chainsteel", .16, .45)])
    pts = []
    for sx in (-1, 1):
        for y in (-CELL / 4, CELL / 4):
            x, z = sx * (PILX + 1.2), 11.5
            mb.cyl((x, y, GIRZ - 1.05), (x, y, z + .35), .012, 6, 2)
            mb.cyl((x, y, z + .35), (x, y, z + .2), .06, 16, 0)
            mb.cyl((x, y, z + .2), (x, y, z), .07, 24, 0, r2=.42)
            mb.ring((x, y, z), (0, 0, 1), .42, .015, 32, 6, 0)
            mb.sphere((x, y, z + .02), .07, 1, 16, 10)
            pts.append((x, y, z - .05))
    o = mb.build("lamps", coll, smooth_angle=60)
    for i, p in enumerate(pts):
        ld = bpy.data.lights.get("hall_lamp") or bpy.data.lights.new("hall_lamp", "POINT")
        ld.energy = 120.
        ld.shadow_soft_size = .07
        ld.color = (1., .93, .82)
        lo = bpy.data.objects.new(f"lamp_{i}", ld)
        lo.location = p
        coll.objects.link(lo)
    return o


def _keys(ob, path, index, frames, fn, interp="LINEAR"):
    ad = ob.animation_data or ob.animation_data_create()
    if ad.action is None:
        ad.action = bpy.data.actions.new(ob.name + "_act")
    fc = ad.action.fcurve_ensure_for_datablock(ob, path, index=index)
    fl = list(frames)
    fc.keyframe_points.add(len(fl))
    co = []
    for f in fl:
        co += [f, fn(f)]
    fc.keyframe_points.foreach_set("co", co)
    for k in fc.keyframe_points:
        k.interpolation = interp
    fc.extrapolation = "LINEAR"
    fc.update()
    return fc


_CLOCK = None


def _mframe(f):
    return f if _CLOCK is None else _CLOCK(f)


def _animate(ob, path, index, fn, frames, freeze):
    if freeze is not None:
        getattr(ob, path)[index] = fn(_mframe(freeze))
    else:
        _keys(ob, path, index, range(frames[0] - 2, frames[1] + 3), lambda f: fn(_mframe(f)))


_CHAIN_MESH = {}


def _chain_mesh(n_links, hook):
    key = (n_links, hook)
    if key in _CHAIN_MESH:
        return _CHAIN_MESH[key]
    mb = MB([mat_steel("hall_chainsteel", .16, .45), mat_iron()])
    pitch, R, r = .42, .1, .035
    for i in range(n_links):
        z = -(i + .5) * pitch
        Q = Matrix.Rotation(math.pi / 2 * (i % 2), 3, "Z")
        verts_ring = []
        seg, rseg = 20, 6
        L = .07
        for s in range(seg):
            a = 2 * math.pi * s / seg
            cz = (L if math.sin(a) > 0 else -L)
            c = Vector((R * math.cos(a), 0, R * math.sin(a) + cz))
            t = Vector((-math.sin(a), 0, math.cos(a)))
            nrm = Vector((math.cos(a), 0, math.sin(a)))
            ring = []
            for j in range(rseg):
                b = 2 * math.pi * j / rseg
                p = c + r * (math.cos(b) * nrm + math.sin(b) * Vector((0, 1, 0)))
                ring.append(mb.bm.verts.new(Q @ p + Vector((0, 0, z))))
            verts_ring.append(ring)
        for s in range(seg):
            for j in range(rseg):
                a, b = verts_ring[s], verts_ring[(s + 1) % seg]
                f = mb.bm.faces.new((a[j], b[j], b[(j + 1) % rseg], a[(j + 1) % rseg]))
                f.smooth = True
    zb = -n_links * pitch
    if hook == "hook":
        mb.cyl((0, 0, zb + .05), (0, 0, zb - .35), .06, 16, 1)
        mb.cyl((0, 0, zb - .35), (0, 0, zb - .45), .12, 16, 1)
        prev = None
        for i in range(25):
            a = math.pi * 1.35 * i / 24 - math.pi * .1
            p = (.2 * math.sin(a) * -1 + .0, 0, zb - .65 - .2 * math.cos(a) * -1 - .2)
            p = (-.2 * math.sin(a), 0, zb - .85 + .2 * math.cos(a) * -1)
            if prev:
                mb.cyl(prev, p, .045 * (1 - .4 * i / 24), 12, 1)
            prev = p
    else:
        for sy in (-1, 1):
            mb.box((0, sy * .09, zb - .45), (.24, .02, .34), 1)
        mb.cyl((0, -.06, zb - .4), (0, .06, zb - .4), .2, 24, 1)
        mb.cyl((0, -.13, zb - .4), (0, .13, zb - .4), .045, 12, 1)
        mb.cyl((0, 0, zb - .8), (0, 0, zb - 1.0), .07, 12, 1)
    me_ob = mb.build(f"chain_{n_links}_{hook}", kit_collection(), smooth_angle=70)
    _CHAIN_MESH[key] = me_ob.data
    bpy.data.objects.remove(me_ob)
    return _CHAIN_MESH[key]


def _h1(x):
    return (math.sin(x * 127.1) * 43758.5453) % 1.


def build_chains(coll, frames=(96, 191), freeze=None, bays=range(-1, N_BAYS)):
    out = []
    for k in bays:
        idv = float(k)
        yc = (k + .5) * CELL
        specs = [(1.6 + 2.6 * _h1(idv * 3.1 + 1.), -2.5, 5. + 7. * _h1(idv * 7.7), 1.),
                 (6.8 + 1.5 * _h1(idv * 5.3), 1.5, 3. + 6. * _h1(idv * 9.1 + 2.), 2.),
                 (3.6 + 1.2 * _h1(idv * 2.3), 4.2, 8. + 6. * _h1(idv * 4.4), 3.),
                 (9.2 + 1.3 * _h1(idv * 6.1), -.4, 4. + 7. * _h1(idv * 8.2), 4.)]
        for sx in (-1, 1):
            for j, (cx, dz, ln, kk) in enumerate(specs):
                n = max(4, int(ln * S / .42 * .8))
                hook = "block" if _h1(idv * 3.7 + kk + sx) > .7 else "hook"
                ob = bpy.data.objects.new(f"chain_{k:02d}_{'L' if sx < 0 else 'R'}{j}", _chain_mesh(n, hook))
                ob.location = (sx * cx * S, yc + dz * S, ROOFZ)
                coll.objects.link(ob)
                w = (1.1 + .3 * _h1(idv + kk)) / 24.
                ph = 6.28 * _h1(idv * 1.7 + kk)
                _animate(ob, "rotation_euler", 1, lambda f, w=w, ph=ph, sx=sx: -sx * .035 * math.sin(f * w + ph), frames, freeze)
                _animate(ob, "rotation_euler", 0, lambda f, w=w, ph=ph: .012 * math.sin(f * w * .73 + ph * 1.3), frames, freeze)
                out.append(ob)
    return out


def build_line_shafts(coll, frames=(96, 191), freeze=None, rpm=60.):
    steel, iron = mat_steel("hall_shaft", .25, .3), mat_iron()
    leather = mat_steel("hall_leather", .05, .8)
    obs = []
    x_s, z_s = 16.2, 13.4
    r_p, r_f = .55, .95
    for sx in (-1, 1):
        mb = MB([steel, iron])
        y0, y1 = -CELL * 1.5, END_Y
        mb.cyl((0, y0, 0), (0, y1, 0), .07, 20, 0)
        k = -1
        while (k + .5) * CELL < y1:
            yp = (k + .5) * CELL + 2.2
            mb.cyl((0, yp - .14, 0), (0, yp + .14, 0), r_p, 40, 1)
            mb.cyl((0, yp - .2, 0), (0, yp + .2, 0), .16, 20, 1)
            for i in range(6):
                a = i * math.pi / 3
                mb.span((0, yp, 0), (r_p * .95 * math.cos(a), yp, r_p * .95 * math.sin(a)), .09, .05, 1, up=Vector((0, 1, 0)))
            for yc in (yp - 1.3, yp + 1.3):
                mb.cyl((0, yc - .08, 0), (0, yc + .08, 0), .15, 16, 1)
            k += 1
        rot = mb.build(f"lineshaft_{'L' if sx < 0 else 'R'}", coll, bevel=.004, smooth_angle=50)
        rot.location = (sx * x_s, 0, z_s)
        _animate(rot, "rotation_euler", 1, lambda f, sx=sx: sx * f / 24. * rpm / 60. * 2 * math.pi, frames, freeze)
        obs.append(rot)
        mb = MB([iron, leather, steel])
        rv = Rivets()
        k = -1
        while (k + .5) * CELL < y1:
            yc = (k + .5) * CELL
            for yb in (yc - 2.5, yc + 4.5):
                x = sx * x_s
                mb.box((x, yb, z_s + .14), (.14, .12, .1))
                mb.cyl((x, yb - .13, z_s), (x, yb + .13, z_s), .13, 20)
                mb.span((x, yb, z_s + .2), (x - sx * .3, yb, CATZ - .35), .12, .08, up=Vector((0, 1, 0)))
                mb.span((x, yb, z_s + .2), (x + sx * .45, yb, CATZ - .35), .12, .08, up=Vector((0, 1, 0)))
                mb.box((x + sx * .07, yb, CATZ - .33), (.5, .14, .03))
                for dx in (-.35, .35):
                    rv.add((x + sx * .07 + dx, yb, CATZ - .3), (0, 0, 1), .022)
            yp = yc + 2.2
            px, pz = sx * 15.0, r_f + .35
            mb.box((px, yp + .2, .3), (.6, .9, .3))
            mb.box((px, yp + .9, .9), (.38, .45, .55))
            mb.cyl((px, yp + .9, 1.45), (px, yp + .9, 1.95), .32, 32)
            mb.cyl((px, yp - .14, pz), (px, yp + .14, pz), r_f, 48, 2)
            mb.cyl((px, yp - .25, pz), (px, yp + .6, pz), .08, 16, 2)
            bolts_y = yp + .2
            for dx in (-.5, .5):
                for dy in (-.75, .75):
                    rv.add((px + dx, bolts_y + dy, .6), (0, 0, 1), .03)
            top_c, bot_c = Vector((sx * x_s, yp, z_s)), Vector((px, yp, pz))
            d = (top_c - bot_c).normalized()
            nrm = Vector((-d.z, 0, d.x))
            for s, rr in ((1, 1), (-1, 1)):
                a = top_c + nrm * r_p * s
                b = bot_c + nrm * r_f * s
                mb.span(a, b, .012, .24, 1, up=Vector((0, 1, 0)))
            k += 1
        st = mb.build(f"lineshaft_fix_{'L' if sx < 0 else 'R'}", coll, bevel=.006)
        rv.build(f"lineshaft_fix_{'L' if sx < 0 else 'R'}_rivets", coll, "bolt")
        obs.append(st)
        mbw = MB([iron])
        mbw.ring((0, 0, 0), (0, 1, 0), r_f - .06, .06, 48, 10)
        mbw.cyl((0, -.12, 0), (0, .12, 0), .14, 20)
        for i in range(6):
            a = i * math.pi / 3
            mbw.span((0, 0, 0), ((r_f - .08) * math.cos(a), 0, (r_f - .08) * math.sin(a)), .07, .05, up=Vector((0, 1, 0)))
        wheel = mbw.build("flywheel_mesh", kit_collection(), bevel=.004, smooth_angle=50)
        k = -1
        while (k + .5) * CELL < y1:
            w = bpy.data.objects.new(f"flywheel_{'L' if sx < 0 else 'R'}{k:02d}", wheel.data)
            w.location = (sx * 15.0, (k + .5) * CELL + 2.2 - .3, r_f + .35)
            coll.objects.link(w)
            ratio = r_p / r_f
            _animate(w, "rotation_euler", 1, lambda f, sx=sx, ratio=ratio, ph=k * .7: sx * ratio * f / 24. * rpm / 60. * 2 * math.pi + ph, frames, freeze)
            obs.append(w)
            g = bpy.data.objects.new(f"bullgear_{'L' if sx < 0 else 'R'}{k:02d}", _gear_mesh("bullgear", .82, 48, .16))
            g.location = (sx * 15.0, (k + .5) * CELL + 2.2 + .42, r_f + .35)
            coll.objects.link(g)
            _animate(g, "rotation_euler", 1, lambda f, sx=sx, ratio=ratio, ph=k * .7: sx * ratio * f / 24. * rpm / 60. * 2 * math.pi + ph, frames, freeze)
            p = bpy.data.objects.new(f"pinion_{'L' if sx < 0 else 'R'}{k:02d}", _gear_mesh("pinion", .82 * 14 / 48 + .005, 14, .2))
            p.location = (sx * 15.0, (k + .5) * CELL + 2.2 + .42, r_f + .35 + .82 + .82 * 14 / 48 - .03)
            coll.objects.link(p)
            _animate(p, "rotation_euler", 1, lambda f, sx=sx, ratio=ratio: -sx * ratio * 48 / 14 * f / 24. * rpm / 60. * 2 * math.pi + math.pi / 14, frames, freeze)
            obs.append(g)
            obs.append(p)
            k += 1
    return obs


_GEARS = {}


def _gear_mesh(name, R, teeth, width, spokes=6):
    key = (name, R, teeth, width)
    if key in _GEARS:
        return _GEARS[key]
    mb = MB([mat_iron("hall_gear", base=.09, rust=.25, edge=.9), mat_brass()])
    bm = mb.bm
    m = 2 * R / teeth
    ro, rr, ri = R + m, R - 1.25 * m, R - 1.25 * m - max(.04, R * .12)
    pts = []
    for t in range(teeth):
        a0 = 2 * math.pi * t / teeth
        da = 2 * math.pi / teeth
        for frac, r in ((0., rr), (.18, rr), (.32, ro), (.5, ro), (.64, rr)):
            pts.append((a0 + frac * da, r))
        pts.append((a0 + .82 * da, rr))
    n = len(pts)
    loops = []
    for y in (-width / 2, width / 2):
        outer = [bm.verts.new((r * math.cos(a), y, r * math.sin(a))) for a, r in pts]
        inner = [bm.verts.new((ri * math.cos(a), y, ri * math.sin(a))) for a, r in pts]
        loops.append((outer, inner))
    (o0, i0), (o1, i1) = loops
    for j in range(n):
        k2 = (j + 1) % n
        bm.faces.new((o0[j], o0[k2], i0[k2], i0[j]))
        bm.faces.new((o1[j], i1[j], i1[k2], o1[k2]))
        bm.faces.new((o0[j], o1[j], o1[k2], o0[k2]))
        bm.faces.new((i0[j], i0[k2], i1[k2], i1[j]))
    hub = max(.08, R * .2)
    mb.cyl((0, -width * .9, 0), (0, width * .9, 0), hub, 24)
    mb.cyl((0, -width, 0), (0, width, 0), hub * .45, 16, 1)
    if R > .4:
        for i in range(spokes):
            a = 2 * math.pi * i / spokes + .2
            mb.span((0, 0, 0), ((ri + .02) * math.cos(a), 0, (ri + .02) * math.sin(a)), R * .12, width * .5, up=Vector((0, 1, 0)))
        mb.ring((0, 0, 0), (0, 1, 0), ri - .01, width * .3, 48, 8)
    else:
        mb.cyl((0, -width * .25, 0), (0, width * .25, 0), ri + .01, 32)
    ob = mb.build(f"gear_{name}", kit_collection(), bevel=.003, smooth_angle=40)
    _GEARS[key] = ob.data
    bpy.data.objects.remove(ob)
    return _GEARS[key]


def build_cranes(coll, frames=(96, 191), freeze=None, starts=(58., 141.), speed=-.32):
    iron = mat_iron("hall_crane", base=.075, rust=.3)
    steel = mat_steel("hall_rope", .2, .35)
    span = PILX
    zr = GIRZ + .65 * S + .23
    obs = []
    for ci, y0 in enumerate(starts):
        mb = MB([iron, steel, mat_brass()])
        rv = Rivets()
        zb = zr + .55
        for sy in (-1, 1):
            yg = sy * 1.1
            mb.box((0, yg, zb + .7), (span - .3, .3, .7))
            mb.box((0, yg, zb + 1.42), (span - .3, .38, .03))
            mb.box((0, yg, zb - .02), (span - .3, .38, .03))
            x = -span + .6
            while x < span - .5:
                for side in (-1, 1):
                    mb.box((x, yg + side * .31, zb + .7), (.04, .012, .66))
                    rv.line((x - .07, yg + side * .323, zb + .1), (x - .07, yg + side * .323, zb + 1.3), (0, side, 0), .13, .014)
                    rv.line((x + .07, yg + side * .323, zb + .1), (x + .07, yg + side * .323, zb + 1.3), (0, side, 0), .13, .014)
                x += 1.2
            for side in (-1, 1):
                rv.line((-span + .4, yg + side * .38, zb + 1.43), (span - .4, yg + side * .38, zb + 1.43), (0, 0, 1), .15, .014)
                rv.line((-span + .4, yg + side * .38, zb - .03), (span - .4, yg + side * .38, zb - .03), (0, 0, -1), .15, .014)
        for sx in (-1, 1):
            mb.box((sx * span, 0, zr + .55), (.32, 2.4, .45))
            for sy in (-1, 1):
                mb.cyl((sx * span - .25, sy * 1.8, zr + .35), (sx * span + .25, sy * 1.8, zr + .35), .35, 32, 2)
                mb.box((sx * span, sy * 2.45, zr + .3), (.25, .06, .2))
            rv.circle((sx * (span + .33), 0, zr + .6), (sx, 0, 0), .3, 10, .02)
        mb.box((0, 1.75, zb + .05), (span - .3, .35, .02))
        for z in (zb + .6, zb + 1.1):
            mb.cyl((-span + .3, 2.08, z), (span - .3, 2.08, z), .022, 10, 1)
        tx = -1.3 + 2.6 * ((ci * .37) % 1.)
        mb.box((tx, 0, zb - .25), (1.1, .8, .22))
        mb.cyl((tx - .7, 0, zb - .25), (tx + .7, 0, zb - .25), .38, 32, 1)
        for i in range(14):
            xx = tx - .65 + i * .1
            mb.ring((xx, 0, zb - .25), (1, 0, 0), .4, .022, 24, 6, 1)
        mb.box((tx + .95, 0, zb - .25), (.18, .45, .35))
        mb.cyl((tx + 1.13, -.25, zb - .2), (tx + 1.6, -.25, zb - .2), .2, 20)
        zh = 16.8 + 1.4 * ci
        for dx in (-.32, -.12, .12, .32):
            mb.cyl((tx + dx, .1 * (1 if dx > 0 else -1), zb - .45), (tx + dx * .6, .05, zh + .55), .018, 6, 1)
        mb.box((tx, 0, zh + .3), (.42, .2, .38))
        for dx in (-.25, .25):
            mb.cyl((tx + dx, -.22, zh + .45), (tx + dx, .22, zh + .45), .16, 20, 1)
        mb.cyl((tx, 0, zh - .1), (tx, 0, zh - .3), .09, 16)
        prev = None
        for i in range(25):
            a = math.pi * 1.4 * i / 24 - math.pi * .15
            p = (tx - .32 * math.sin(a), 0, zh - .65 + .32 * math.cos(a) * -1 + .0)
            if prev:
                mb.cyl(prev, p, .085 * (1 - .45 * i / 24), 14)
            prev = p
        ob = mb.build(f"crane_{ci}", coll, bevel=.008, smooth_angle=45)
        r = rv.build(f"crane_{ci}_rivets", coll)
        r.parent = ob
        _animate(ob, "location", 1, lambda f, y0=y0: y0 + speed * (f - 96) / 24., frames, freeze)
        obs.append(ob)
    return obs


def build_steam(coll, frames=(96, 191), freeze=None, bays=range(0, 9)):
    mat = bpy.data.materials.get("hall_steam_flow")
    if mat is None:
        mat = bpy.data.materials.new("hall_steam_flow")
        nt, N, L = _nodes(mat)
        out = _n(N, "ShaderNodeOutputMaterial", (900, 0))
        vol = N.new("ShaderNodeVolumePrincipled")
        vol.inputs["Anisotropy"].default_value = .35
        tc = N.new("ShaderNodeTexCoord")
        geo = _world_pos(N)
        flow = N.new("ShaderNodeValue")
        flow.name = "flow"
        cmb = N.new("ShaderNodeCombineXYZ")
        L.new(_math(N, L, "MULTIPLY", flow.outputs[0], -1.), cmb.inputs[2])
        add = N.new("ShaderNodeVectorMath")
        L.new(geo, add.inputs[0])
        L.new(cmb.outputs[0], add.inputs[1])
        nz = _noise(N, L, add.outputs[0], .55, 7, .62, dist=.6)
        grad = N.new("ShaderNodeTexGradient")
        grad.gradient_type = "SPHERICAL"
        L.new(tc.outputs["Object"], grad.inputs["Vector"])
        shape = _ramp(N, L, grad.outputs["Fac"], 0., 1., 0., .75)
        d = _math(N, L, "MULTIPLY", _ramp(N, L, nz, 0., 1., .5, .78), shape)
        puff = N.new("ShaderNodeValue")
        puff.name = "puff"
        gain = _math(N, L, "ADD", _math(N, L, "MULTIPLY", puff.outputs[0], 1.6), .35)
        L.new(_math(N, L, "MULTIPLY", _math(N, L, "MULTIPLY", d, 1.2), gain), vol.inputs["Density"])
        L.new(vol.outputs[0], out.inputs["Volume"])
    flow = mat.node_tree.nodes["flow"]
    puff = mat.node_tree.nodes["puff"]
    speed = 1.1 / 24.

    def puff_at(f):
        u = _mframe(f) % 12.
        return math.exp(-u / 3.)
    if freeze is not None:
        flow.outputs[0].default_value = _mframe(freeze) * speed
        puff.outputs[0].default_value = puff_at(freeze)
    else:
        nt = mat.node_tree
        ad = nt.animation_data or nt.animation_data_create()
        ad.action = bpy.data.actions.new("hall_steam_flow")
        fc = ad.action.fcurve_ensure_for_datablock(nt, 'nodes["flow"].outputs[0].default_value')
        fl = list(range(frames[0] - 2, frames[1] + 3))
        acc, prev = 0., None
        co = []
        for f in fl:
            acc += speed * (1. + 2.5 * puff_at(f))
            co += [f, acc + frames[0] * speed]
        fc.keyframe_points.add(len(fl))
        fc.keyframe_points.foreach_set("co", co)
        fp = ad.action.fcurve_ensure_for_datablock(nt, 'nodes["puff"].outputs[0].default_value')
        fp.keyframe_points.add(len(fl))
        fp.keyframe_points.foreach_set("co", [c for f in fl for c in (f, puff_at(f))])
        for c in (fc, fp):
            for kp in c.keyframe_points:
                kp.interpolation = "LINEAR"
            c.extrapolation = "CONSTANT"
            c.update()
    mb_unit = bpy.data.meshes.get("steam_unit")
    if mb_unit is None:
        mb = MB([mat])
        mb.box((0, 0, 0), (1, 1, 1))
        u = mb.build("steam_unit", kit_collection())
        mb_unit = u.data
        bpy.data.objects.remove(u)
    obs = []
    for k in bays:
        yc = (k + .5) * CELL
        for sx in (-1, 1):
            for sy in (-1, 1):
                if _h1(k * 2.3 + sx + sy * .5) < .45:
                    continue
                hr = .78 * S
                o = bpy.data.objects.new(f"steam_{k:02d}{sx:+d}{sy:+d}", mb_unit)
                o.location = (sx * 11.05 * S, yc + sy * 2.5 * S + .3, 5.6 * S + hr + 3.2)
                o.scale = (1.3, 1.3, 3.4)
                coll.objects.link(o)
                obs.append(o)
            if k < 5:
                for j, dy in enumerate((-.3 * CELL, .2 * CELL)):
                    o = bpy.data.objects.new(f"vent_{k:02d}{sx:+d}{j}", mb_unit)
                    o.location = (sx * (BELT1 + BELT2) / 2, yc + dy, 1.6)
                    o.scale = (.55, .7, 1.9)
                    coll.objects.link(o)
                    obs.append(o)
    return obs


def build_foreground(coll, frames=(96, 191), freeze=None):
    obs = []
    for name, x, y, n in (("fg_chain_L", -1.35, 2.2, 52), ("fg_chain_R", 1.6, 4.8, 49)):
        ob = bpy.data.objects.new(name, _chain_mesh(n, "hook"))
        ob.location = (x, y, ROOFZ)
        coll.objects.link(ob)
        ph = 2.1 if x < 0 else 4.4
        _animate(ob, "rotation_euler", 0, lambda f, ph=ph: .02 * math.sin(f / 24. * 1.3 + ph), frames, freeze)
        _animate(ob, "rotation_euler", 1, lambda f, ph=ph: .012 * math.sin(f / 24. * .9 + ph * 1.7), frames, freeze)
        obs.append(ob)
    return obs


def build_motes(coll, n=36000, seed=9):
    rng = random.Random(seed)
    pts = []
    for _ in range(n):
        pts.append((rng.uniform(-WALLX + .5, WALLX - .5), rng.uniform(-4., 70.), rng.uniform(1.2, ROOFZ - 2.)))
    me = bpy.data.meshes.new("motes")
    me.from_pydata(pts, [], [])
    a = me.attributes.new("nrm", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", [c for i in range(n) for c in (rng.uniform(-1, 1), rng.uniform(-1, 1), 1.)])
    b = me.attributes.new("rs", "FLOAT", "POINT")
    b.data.foreach_set("value", [rng.uniform(.002, .006) for _ in range(n)])
    ob = bpy.data.objects.new("motes", me)
    coll.objects.link(ob)
    md = ob.modifiers.new("motes", "NODES")
    g = bpy.data.node_groups.get("HALL_motes")
    if g is None:
        g = _rivet_group("rivet").copy()
        g.name = "HALL_motes"
        oi = next(nd for nd in g.nodes if nd.bl_idname == "GeometryNodeObjectInfo")
        mm = bpy.data.materials.get("hall_mote") or bpy.data.materials.new("hall_mote")
        mm.use_nodes = True
        bs = mm.node_tree.nodes["Principled BSDF"]
        bs.inputs["Base Color"].default_value = (.9, .9, .88, 1)
        bs.inputs["Roughness"].default_value = 1.
        mb = MB([mm])
        mb.sphere((0, 0, 0), 1., 0, 6, 4)
        head = mb.build("KIT_mote", kit_collection())
        oi.inputs["Object"].default_value = head
    md.node_group = g
    return ob


def build_motion(coll, frames=(96, 191), freeze=None, clock=None):
    global _CLOCK
    _CLOCK = clock
    try:
        build_chains(coll, frames, freeze)
        build_line_shafts(coll, frames, freeze)
        build_cranes(coll, frames, freeze)
        build_steam(coll, frames, freeze)
        build_foreground(coll, frames, freeze)
    finally:
        _CLOCK = None


def _instance(coll, src, name, loc, rot=(0, 0, 0), scale=(1, 1, 1)):
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = src
    e.location = loc
    e.rotation_euler = rot
    e.scale = scale
    coll.objects.link(e)
    return e


def _end_wall(coll):
    mb = MB([mat_iron(), mat_glow("hall_burn", 60., dirty=False), mat_brick()])
    rv = Rivets()
    y = END_Y
    R, zc = 11.5, 11.8
    H = ROOFZ + RIDGE + 1
    W = WALLX + 1.
    n = 96
    bm = mb.bm
    for face_y in (y - .6, y + .6):
        inner, outer = [], []
        for i in range(n):
            a = 2 * math.pi * i / n
            c, s_ = math.cos(a), math.sin(a)
            inner.append(bm.verts.new((R * c, face_y, zc + R * s_)))
            t = min(W / max(abs(c), 1e-6), (H - zc if s_ > 0 else zc) / max(abs(s_), 1e-6))
            outer.append(bm.verts.new((t * c, face_y, max(0., min(H, zc + t * s_)))))
        for i in range(n):
            j = (i + 1) % n
            q = (inner[i], inner[j], outer[j], outer[i])
            f = bm.faces.new(q if face_y > y else q[::-1])
            f.material_index = 2
    mb.cyl((0, y - .7, zc), (0, y + .7, zc), R, n, 2, caps=False)
    mb.ring((0, y - .9, zc), (0, 1, 0), R + .35, .35, 96, 12, 0)
    mb.ring((0, y - .2, zc), (0, 1, 0), R + .25, .2, 96, 10, 0)
    rv.circle((0, y - 1.26, zc), (0, -1, 0), R + .35, 120, .05)
    rv.circle((0, y - 1.0, zc), (0, -1, 0), R + .95, 140, .04)
    for i in range(12):
        a = 2 * math.pi * (i + .5) / 12
        a0 = Vector((math.cos(a) * (R + .6), y - .9, zc + math.sin(a) * (R + .6)))
        a1 = Vector((math.cos(a) * (R + 6.), y - .7, zc + math.sin(a) * (R + 6.)))
        if a1.z < .3 or a1.z > H:
            continue
        mb.span(a0, a1, .5, .3, 0, up=Vector((0, 1, 0)))
        rv.line(a0 + Vector((0, -.16, 0)), a1 + Vector((0, -.16, 0)), (0, -1, 0), .22, .035)
    mb.box((0, y - 1.1, zc + R + 1.6), (W, .4, .7))
    rv.line((-W + .5, y - 1.51, zc + R + 1.6), (W - .5, y - 1.51, zc + R + 1.6), (0, -1, 0), .25, .04)
    mb.box((0, y + 14., zc), (R * 2.2, .3, R * 2.), 1)
    o = mb.build("hall_end", coll, bevel=.01, smooth_angle=50)
    rv.build("hall_end_rivets", coll)
    return o


def build_hall(scene=None, n_bays=N_BAYS, parent=None):
    scene = scene or bpy.context.scene
    hall = new_collection("HALL", parent)
    bays = [build_bay_collection(v) for v in range(4)]
    rng = random.Random(3)
    for k in range(-1, n_bays):
        v = (k % 2) + 2 * rng.randrange(2)
        _instance(hall, bays[v], f"bay_{k:02d}", (0, (k + .5) * CELL, 0))
    mb = MB([mat_concrete()])
    hx0, hx1, hy0, hy1 = TRAP_HOLE
    xa, xb, ya, yb = -WALLX - 1, WALLX + 1, -CELL * 1.5, END_Y + 30
    for q in ((xa, ya, xb, hy0), (xa, hy1, xb, yb), (xa, hy0, hx0, hy1), (hx1, hy0, xb, hy1)):
        mb.quad([(q[0], q[1], 0), (q[2], q[1], 0), (q[2], q[3], 0), (q[0], q[3], 0)])
    mb.build("floor", hall)
    mb = MB([mat_brick()])
    mb.box((0, -CELL * 1.5, ROOFZ / 2 + 3), (WALLX + 1, .5, ROOFZ / 2 + 3))
    mb.build("back_wall", hall)
    _end_wall(hall)
    return hall


def build_atmosphere(coll):
    zt = ROOFZ + RIDGE
    y0 = -CELL * 1.5
    layers = [("haze_hall", .00275, (y0, END_Y + 20.), (0., zt)),
              ("haze_floor", .002, (y0, END_Y + 20.), (0., 10.)),
              ("haze_far", .004, (120., END_Y + 20.), (0., zt)),
              ("haze_end", .007, (185., END_Y + 20.), (0., zt))]
    obs = []
    for name, d, (ya, yb), (za, zb) in layers:
        mb = MB([mat_haze(name, d)])
        mb.box((0, (ya + yb) / 2, (za + zb) / 2), (WALLX - .05, (yb - ya) / 2, (zb - za) / 2))
        obs.append(mb.build(name, coll))
    return obs


def _has_volume(ob):
    for sl in getattr(ob, "material_slots", []):
        m = sl.material
        if m and m.node_tree and any(n.type == "OUTPUT_MATERIAL" and n.inputs["Volume"].is_linked for n in m.node_tree.nodes):
            return True
    return False


def gather_volumes(scene, name="NOISE_VOLUMES"):
    vc = bpy.data.collections.get(name) or new_collection(name)
    vc["noise_volume"] = 1
    n = 0
    for ob in list(scene.objects):
        if ob.type == "MESH" and _has_volume(ob) and vc not in ob.users_collection:
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            vc.objects.link(ob)
            n += 1
    return vc, n


def build_lights(coll, sun=25., shaft=30.):
    out = []
    for sx in (1, -1):
        d = Vector((L_SUN.x * sx, L_SUN.y, L_SUN.z))
        for name, e, surf in (("sun", sun, True), ("shaft", shaft, False)):
            ld = bpy.data.lights.new(f"{name}_{'L' if sx > 0 else 'R'}", "SUN")
            ld.energy = e
            ld.angle = math.radians(.6)
            ob = bpy.data.objects.new(ld.name, ld)
            ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
            ob.visible_diffuse = ob.visible_glossy = ob.visible_transmission = surf
            ob.visible_volume_scatter = not surf
            coll.objects.link(ob)
            out.append(ob)
    ld = bpy.data.lights.new("furnace", "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = 18., 30.
    ld.energy = 4.0e6
    ob = bpy.data.objects.new("furnace", ld)
    ob.location = (0, END_Y + 8., 14.)
    ob.rotation_euler = (math.radians(90), 0, math.radians(180))
    coll.objects.link(ob)
    out.append(ob)
    ld = bpy.data.lights.new("back_fill", "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = 2 * WALLX - 2, ROOFZ - 4
    ld.energy = 4.5e4
    ld.spread = math.radians(120)
    ob = bpy.data.objects.new("back_fill", ld)
    ob.location = (0, -CELL * 1.5 + 1.5, ROOFZ / 2)
    ob.rotation_euler = (math.radians(90), 0, 0)
    ob.visible_camera = False
    coll.objects.link(ob)
    out.append(ob)
    return out


def build_world(scene, strength=1.0):
    w = scene.world or bpy.data.worlds.new("hall_sky")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    bg.inputs["Color"].default_value = (.92, .93, .95, 1)
    bg.inputs["Strength"].default_value = strength
    return w


def setup_render(scene, shot, out_dir=None, resolution=None):
    import noise_passes as npx
    npx.setup(scene, shot, out_dir=out_dir, resolution=resolution)
    c = scene.cycles
    c.device = "GPU"
    c.samples = 128
    c.use_adaptive_sampling = True
    c.adaptive_threshold = .03
    c.use_light_tree = True
    c.max_bounces = 5
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transmission_bounces = 4
    c.transparent_max_bounces = 8
    c.volume_bounces = 0
    c.volume_step_rate = 4.
    c.volume_max_steps = 128
    c.sample_clamp_indirect = 6.
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.dicing_rate = 2.
    c.max_subdivisions = 6
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = .5
    npx.set_display(shot, ink_unit_m=S, expo=1.55,
                    fig_expo=.75)


def hall_push_z(f):
    s, r = (f - 96) / 24, .5
    if s <= 0:
        return 0.
    if s < r:
        u = s / r
        return 1.25 * r * (u ** 3 - .5 * u ** 4)
    return 1.25 * (r * .5 + (s - r))


def cam_z_units(shot, f):
    if shot == "L1":
        return -2.4 * (1 - f / 96) ** 2
    return hall_push_z(f)


def build_camera(scene, shot, f0, f1, coll):
    K = 2.0
    cd = bpy.data.cameras.new("CAM")
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.
    cd.lens = 18. / ((16 / 9) / K)
    cd.clip_start, cd.clip_end = .1, 600.
    cd.dof.use_dof = True
    cd.dof.focus_distance = 18.
    cd.dof.aperture_fstop = 2.8
    cam = bpy.data.objects.new("CAM", cd)
    coll.objects.link(cam)
    scene.camera = cam
    pitch = math.atan2(1.2, 60.)
    cam.rotation_euler = (math.radians(90) - pitch, 0, 0)
    h = (BELTZ / S + 1.6 * 1.12 + 1.6) * S
    act = bpy.data.actions.new(f"CAM_{shot}")
    cam.animation_data_create().action = act
    fc = act.fcurve_ensure_for_datablock(cam, "location", index=1)
    frames = list(range(f0, f1 + 1))
    fc.keyframe_points.add(len(frames))
    co = []
    for f in frames:
        co += [f, (-2. + cam_z_units(shot, f)) * S]
    fc.keyframe_points.foreach_set("co", co)
    for k in fc.keyframe_points:
        k.interpolation = "LINEAR"
    fc.extrapolation = "LINEAR"
    fc.update()
    cam.location = (0, (-2. + cam_z_units(shot, f0)) * S, h)
    return cam
