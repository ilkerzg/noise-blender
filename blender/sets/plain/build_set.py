import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainlib as P
from nodekit import NK

LIB_DIR = os.path.join(P.BL, "lib")
sys.path.append(LIB_DIR)
import noise_passes as npx

PRINT_BOX = (-0.45, -0.45, 0.45, 20.45)
PRINT_RES = 0.0025


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "PLAIN_SET"
    sc.unit_settings.system = "METRIC"
    return sc


def coll(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def img(path, noncolor=True):
    im = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    return im


def tex(aid, m, res):
    ext = "exr" if m == "disp" else "jpg"
    return os.path.join(P.CC0, aid, f"{aid}_{m}_{res}.{ext}")


def mean_lum(im):
    a = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(-1, 4)[::97, :3]
    if not im.is_float and im.colorspace_settings.name == "sRGB":
        a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    return float(np.mean(a[:, 0] * .2126 + a[:, 1] * .7152 + a[:, 2] * .0722))


NEAR = (-12., -6., 12., 30.)


def grid_mesh(name, xs, ys, H, attrs=None, keep=None):
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    verts = np.stack([X.ravel(), Y.ravel(), H.ravel()], 1).astype(np.float32)
    i = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None, :]).ravel()
    quads = np.stack([i, i + 1, i + nx + 1, i + nx], -1).astype(np.int32)
    if keep is not None:
        qx0, qy0 = np.meshgrid(xs[:-1], ys[:-1])
        qx1, qy1 = np.meshgrid(xs[1:], ys[1:])
        quads = quads[keep(qx0.ravel(), qy0.ravel(), qx1.ravel(), qy1.ravel())]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    for k, a in (attrs or {}).items():
        at = me.attributes.new(k, "FLOAT", "POINT")
        at.data.foreach_set("value", a.ravel().astype(np.float32))
    if keep is not None:
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(me)
        bm.free()
    me.shade_smooth()
    return me


STRIP = (-.75, -.5, .75, 20.5)


def build_terrain(c):
    xs, ys, H = P.terrain_grid()
    X, Y = np.meshgrid(xs, ys)
    attrs = {"mud": P.mud_mask(X, Y), "basin": P.basin_mask(X, Y)}
    x0, y0, x1, y1 = NEAR
    sx0, sy0, sx1, sy1 = STRIP
    eps = 1e-6
    inside = lambda a, b, c_, d: (a >= x0 - eps) & (c_ <= x1 + eps) & (b >= y0 - eps) & (d <= y1 + eps)
    instrip = lambda a, b, c_, d: (a >= sx0 - eps) & (c_ <= sx1 + eps) & (b >= sy0 - eps) & (d <= sy1 + eps)
    mats = {m: ground_material(m) for m in ("near", "path", "far")}
    for m in mats.values():
        m.cycles.emission_sampling = "NONE"
    near = bpy.data.objects.new("TerrainNear", grid_mesh("TerrainNear", xs, ys, H, attrs,
                                                         lambda *q: inside(*q) & ~instrip(*q)))
    far = bpy.data.objects.new("TerrainFar", grid_mesh("TerrainFar", xs, ys, H, attrs, lambda *q: ~inside(*q)))
    px = np.arange(sx0 - .05, sx1 + .05 + 1e-6, .025)
    py = np.arange(sy0 - .05, sy1 + .05 + 1e-6, .025)
    PX_, PY_ = np.meshgrid(px, py)
    skirt = (PX_ < sx0 - eps) | (PX_ > sx1 + eps) | (PY_ < sy0 - eps) | (PY_ > sy1 + eps)
    PH = P.terrain_at(PX_, PY_) - .0012 * skirt
    strip = bpy.data.objects.new("PathStrip", grid_mesh("PathStrip", px, py, PH,
                                                         {"mud": P.mud_mask(PX_, PY_), "basin": P.basin_mask(PX_, PY_)}))
    for ob, m, lv in ((near, mats["near"], 4), (far, mats["far"], 0), (strip, mats["path"], 2)):
        c.objects.link(ob)
        ob.data.materials.append(m)
        if lv:
            sub = ob.modifiers.new("Subdivide", "SUBSURF")
            sub.subdivision_type = "SIMPLE"
            sub.levels = 0
            sub.render_levels = lv
    print("terrain near faces", len(near.data.polygons), "far", len(far.data.polygons), "strip", len(strip.data.polygons))
    return near


def build_prints():
    x0, y0, x1, y1 = PRINT_BOX
    W, Hh = int(round((x1 - x0) / PRINT_RES)), int(round((y1 - y0) / PRINT_RES))
    R = np.zeros((Hh, W), np.float32)
    G = np.zeros((Hh, W), np.float32)
    B = np.zeros((Hh, W), np.float32)
    best = np.zeros((Hh, W), np.float32)
    for (cx, cy, fr, kind, side, yaw) in P.contacts():
        pad = .3
        i0, i1 = int((cx - pad - x0) / PRINT_RES), int((cx + pad - x0) / PRINT_RES)
        j0, j1 = int((cy - pad - y0) / PRINT_RES), int((cy + pad - y0) / PRINT_RES)
        i0, j0, i1, j1 = max(i0, 0), max(j0, 0), min(i1, W), min(j1, Hh)
        xx = x0 + (np.arange(i0, i1) + .5) * PRINT_RES
        yy = y0 + (np.arange(j0, j1) + .5) * PRINT_RES
        Xw, Yw = np.meshgrid(xx, yy)
        dx, dy = Xw - cx, Yw - cy
        sy, cyaw = math.sin(yaw), math.cos(yaw)
        u, v = dx * cyaw - dy * sy, dx * sy + dy * cyaw
        if kind == "knee":
            e = np.hypot(u / .052, (v - .01) / .07)
            depth = .012 * (1 - P.sstep(.55, 1., e))
            shin = np.hypot(u / .04, (v + .12) / .1)
            depth = np.maximum(depth, .004 * (1 - P.sstep(.5, 1., shin)))
            inside = 1 - P.sstep(.85, 1.05, np.minimum(e, shin))
            rim_e = np.minimum(e, shin)
        else:
            vv = v - .055
            heel = np.hypot(u / .034, (vv + .075) / .045)
            ball = np.hypot((u - (.006 if side == "R" else -.006)) / .046, (vv - .04) / .062)
            toes = np.hypot(u / .04, (vv - .1) / .03)
            arch = np.hypot(u / .03, vv / .08)
            e = np.minimum(np.minimum(heel, ball), np.minimum(toes, arch * 1.15))
            depth = np.maximum.reduce([.0115 * (1 - P.sstep(.6, 1., heel)), .0095 * (1 - P.sstep(.6, 1., ball)),
                                       .0065 * (1 - P.sstep(.6, 1., toes)), .006 * (1 - P.sstep(.6, 1., arch * 1.15))])
            inside = 1 - P.sstep(.85, 1.05, e)
            rim_e = e
        crumble = P.fbm(Xw * 90 + cx * 13, Yw * 90 + fr, 3, int(fr) % 97)
        rim = .0034 * np.exp(-(rim_e - 1.12) ** 2 / .035) * (.65 + .6 * crumble)
        if kind == "foot":
            ahead = np.exp(-((u / .05) ** 2) - ((v - .23) / .06) ** 2) * .0012 * (.5 + crumble)
            rim = rim + ahead
        h = -depth * (1 + .15 * crumble) + rim
        infl = np.maximum(inside, np.clip(np.abs(rim) / .003, 0, 1))
        sl = (slice(j0, j1), slice(i0, i1))
        take = infl > best[sl]
        R[sl] = np.where(take, h, R[sl]).astype(np.float32)
        G[sl] = np.where(take, fr, G[sl])
        B[sl] = np.maximum(B[sl], inside)
        best[sl] = np.maximum(best[sl], infl)
    im = bpy.data.images.get("prints") or bpy.data.images.new("prints", W, Hh, alpha=True, float_buffer=True)
    if tuple(im.size) != (W, Hh):
        im.scale(W, Hh)
    px = np.stack([R, G, B, np.ones_like(R)], -1).astype(np.float32)
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw = P.PRINTS_EXR
    im.file_format = "OPEN_EXR"
    im.save()
    bpy.data.images.remove(im)
    print("prints", W, Hh)


def ground_material(mode="near"):
    mat = bpy.data.materials.new({"near": "PL_Ground", "path": "PL_GroundPath", "far": "PL_GroundFar"}[mode])
    mat.use_nodes = True
    mat.displacement_method = "BUMP" if mode == "far" else "BOTH"
    mat.max_vertex_displacement = .25
    nt = mat.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    x, y, z = k.sep(pos)
    mud = k.attr("mud")
    basin = k.attr("basin")
    prints_f = k.attr("pl_prints", "VIEW_LAYER") if mode == "path" else None

    blendN = k.sstep(.42, .58, k.noise(pos, .55, 2))

    def two(im, tile, rot=.61, s2=.77, off=(.31, .71, 0)):
        a = k.vm("SCALE", pos, scale=1 / tile)
        rv = k.n("ShaderNodeVectorRotate", rotation_type="Z_AXIS", ins={"Vector": pos, "Angle": rot})
        b = k.vm("ADD", k.vm("SCALE", rv.outputs[0], scale=1 / (tile * s2)), off)
        ca, cb = k.image(im, a), k.image(im, b)
        return k.mixc(ca, cb, blendN)

    dust_d = img(tex("moon_dusted_03", "disp", "4k"))
    dust_c = img(tex("moon_dusted_03", "diff", "4k"), noncolor=False)
    mac_d = img(tex("moon_flat_macro_01", "disp", "2k"))
    mac_c = img(tex("moon_flat_macro_01", "diff", "2k"), noncolor=False)
    dust_mean, mac_mean = mean_lum(dust_c), mean_lum(mac_c)
    d_dust = k.mul(k.m("SUBTRACT", k.sep(two(dust_d, .4))[0], .5), .007)
    d_mac = k.mul(k.m("SUBTRACT", k.sep(two(mac_d, 3.7, .3, .83))[0], .5), .006)
    wdot = k.vm("DOT_PRODUCT", pos, (P.WIND[0], P.WIND[1], 0))
    a = k.add(k.mul(wdot, 9.5), k.mul(k.m("SUBTRACT", k.noise(pos, .9, 1), .5), 3.6),
              k.mul(k.m("SUBTRACT", k.noise(pos, 3.1, 1), .5), 1.2))
    r = k.m("FRACT", k.m("DIVIDE", a, 6.2831))
    rip = k.mul(k.sstep(0, .75, r), k.m("SUBTRACT", 1, k.sstep(.75, 1., r)))
    ramp = k.mul(.0035, k.add(.6, k.mul(.8, k.m("SUBTRACT", k.noise(pos, .4, 1), .5))))
    ripzone = k.sstep(.35, .65, k.noise(pos, .08, 2))
    d_rip = k.mul(rip, ramp, k.add(.35, k.mul(.65, ripzone)))
    grit = k.mul(k.m("SUBTRACT", k.noise(pos, 70., 3, .6), .5), .0018)
    D_dust = k.add(d_dust, d_mac, d_rip, grit)

    mud_d = img(tex("mud_cracked_dry_03", "disp", "4k"))
    mud_c = img(tex("mud_cracked_dry_03", "diff", "4k"), noncolor=False)
    mud_mean = mean_lum(mud_c)
    d_mtex = k.mul(k.m("SUBTRACT", k.sep(two(mud_d, 1.5, .9, .71, (.13, .57, 0)))[0], .5), .012)
    warp = k.vm("SUBTRACT", k.out(k.n("ShaderNodeTexNoise", ins={"Vector": pos, "Scale": 6., "Detail": 2.}), "Color"),
                (.5, .5, .5))
    vin = k.vm("ADD", k.vm("SCALE", pos, scale=3.4), k.vm("SCALE", warp, scale=1.2))
    vor = k.n("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", voronoi_dimensions="2D", ins={"Vector": vin, "Scale": 1.})
    bd = k.m("DIVIDE", k.out(vor, "Distance"), 3.4)
    crack = k.m("SUBTRACT", 1, k.sstep(.0018, .0062, bd))
    plate = k.add(k.mul(.004, k.sstep(0, .05, bd)), k.mul(.0028, k.m("EXPONENT", k.m("DIVIDE", bd, -.008))))
    vcell = k.n("ShaderNodeTexVoronoi", feature="F1", voronoi_dimensions="2D", ins={"Vector": vin, "Scale": 1.})
    tilt = k.mul(k.m("SUBTRACT", k.out(vcell, "Color"), .5), .006)
    D_mud = k.add(d_mtex, plate, k.mul(crack, -.022), k.sep(tilt)[0])

    snd_d = img(tex("sand_01", "disp", "2k"))
    snd_c = img(tex("sand_01", "diff", "2k"), noncolor=False)
    snd_mean = mean_lum(snd_c)
    dunes = k.mul(k.m("SUBTRACT", k.noise(pos, .12, 3), .5), .35)
    D_sand = k.add(k.mul(k.m("SUBTRACT", k.sep(two(snd_d, 1.5, .4, .79))[0], .5), .02), dunes)

    cy = k.add(P.CRACK_Y, k.mul(.11, k.m("SINE", k.add(k.mul(x, 2.3), .4))), k.mul(.045, k.m("SINE", k.add(k.mul(x, 6.7), 1.))),
               k.mul(.02, k.m("SINE", k.mul(x, 17.))))
    dcr = k.m("ABSOLUTE", k.m("SUBTRACT", y, cy))
    wcr = k.mul(k.add(.004, k.mul(.005, k.add(.5, k.mul(.5, k.m("SINE", k.add(k.mul(x, 4.1), 2.)))))),
                k.m("SUBTRACT", 1, k.sstep(1.4, 2.6, k.m("ABSOLUTE", k.add(x, .2)))))
    on = k.m("GREATER_THAN", wcr, .0006)
    groove = k.mul(k.m("SUBTRACT", 1, k.sstep(k.mul(wcr, .6), k.mul(wcr, 1.4), dcr)), on)
    D_crack = k.mul(groove, -.05)

    D = k.add(k.mixf(k.mixf(D_dust, D_mud, mud), D_sand, basin), D_crack)
    pmask = 0.
    if mode == "path":
        x0, y0, x1, y1 = PRINT_BOX
        pim = img(P.PRINTS_EXR)
        pv = k.vm("DIVIDE", k.vm("SUBTRACT", pos, (x0, y0, 0)), (x1 - x0, y1 - y0, 1))
        pr = k.sep(k.image(pim, pv, "Linear", "CLIP"))
        pt = k.sep(k.image(pim, pv, "Closest", "CLIP"))[1]
        vis = k.m("GREATER_THAN", k.add(prints_f, .5), pt)
        D = k.add(D, k.mul(pr[0], vis, k.m("SUBTRACT", 1, k.mul(.6, mud))))
        pmask = k.mul(pr[2], vis)
    disp = k.n("ShaderNodeDisplacement", ins={"Height": D, "Midlevel": 0., "Scale": 1.})

    def norm_col(c, mean, base, tint):
        lum = k.out(k.n("ShaderNodeRGBToBW", ins={"Color": c}), 0)
        f = k.m("MINIMUM", k.m("MAXIMUM", k.m("DIVIDE", lum, mean), .45), 1.6)
        return k.vm("SCALE", tint, scale=k.mul(f, base))

    lum_far = k.add(.9, k.mul(.2, k.noise(pos, .07, 3)), k.mul(.06, k.noise(pos, 1.7, 2)))
    a_dust = norm_col(k.mixc(two(dust_c, .4), two(mac_c, 3.7, .3, .83), .35), dust_mean * .65 + mac_mean * .35, .52,
                      (1.04, 1., .93))
    a_mud = norm_col(two(mud_c, 1.5, .9, .71, (.13, .57, 0)), mud_mean, .5, (1.07, .99, .87))
    a_mud = k.vm("SCALE", a_mud, scale=k.m("SUBTRACT", 1, k.mul(.6, crack)))
    a_snd = norm_col(two(snd_c, 1.5, .4, .79), snd_mean, .43, (1.09, 1., .84))
    alb = k.mixc(k.mixc(a_dust, a_mud, mud), a_snd, basin)
    alb = k.vm("SCALE", alb, scale=k.mul(lum_far, k.m("SUBTRACT", 1, k.mul(.12, pmask)), k.m("SUBTRACT", 1, k.mul(.8, groove))))

    bsdf = k.n("ShaderNodeBsdfPrincipled", ins={"Base Color": alb, "Roughness": .93, "Specular IOR Level": .3})
    outn = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(aerial(k, bsdf.outputs[0], static=mode != "far"), outn.inputs["Surface"])
    k.link(k.out(disp, 0), outn.inputs["Displacement"])
    if mode == "far":
        disp.inputs["Scale"].default_value = .2
    return mat


def aerial(k, shader, static=False):
    dist = k.out(k.n("ShaderNodeCameraData"), "View Distance")
    fog = k.m("SUBTRACT", 1, k.m("EXPONENT", k.m("DIVIDE", dist, -9000.)))
    cam = k.out(k.n("ShaderNodeLightPath"), "Is Camera Ray")
    inc = k.out(k.n("ShaderNodeNewGeometry"), "Incoming")
    vx, vy, _ = k.sep(inc)
    sx, sy = -math.sin(P.SUN_AZ), -math.cos(P.SUN_AZ)
    cosd = k.m("DIVIDE", k.add(k.mul(vx, sx), k.mul(vy, sy)), k.m("MAXIMUM", k.m("SQRT", k.add(k.mul(vx, vx), k.mul(vy, vy))), 1e-4))
    da = k.m("ARCCOSINE", k.m("MINIMUM", k.m("MAXIMUM", cosd, -1.), 1.))
    warm, sunK = (.45, .2) if static else (k.attr("pl_warm", "VIEW_LAYER"), k.attr("pl_sunK", "VIEW_LAYER"))
    azf = k.m("EXPONENT", k.m("DIVIDE", k.mul(da, da, -1.), k.add(.25, k.mul(warm, .6), k.mul(sunK, .4))))
    col = k.mixc((.62, .66, .72), (.86, .7, .52), k.mul(azf, k.add(.35, warm), .8))
    col = k.vm("SCALE", col, scale=k.add(1., k.mul(azf, warm, .3)))
    em = k.n("ShaderNodeEmission", ins={"Color": col, "Strength": 1.})
    mx = k.n("ShaderNodeMixShader", ins={"Fac": k.mul(fog, cam)})
    k.link(shader, mx.inputs[1])
    k.link(em.outputs[0], mx.inputs[2])
    return mx.outputs[0]


def append_rocks(lib):
    rocks = []
    names = [f"moon_rock_0{i}" for i in range(1, 8)] + ["namaqualand_stones_01"]
    for aid in names:
        path = os.path.join(P.CC0, aid, f"{aid}_2k.blend")
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = [o for o in src.objects]
        for o in dst.objects:
            if o is None or o.type != "MESH":
                continue
            lib.objects.link(o)
            me = o.data
            co = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            lo, hi = co.min(0), co.max(0)
            s = float(np.max(hi - lo))
            co = (co - (lo + hi) / 2) / s
            me.vertices.foreach_set("co", co.ravel())
            me.update()
            o.location = (0, 0, 0)
            o.rotation_euler = (0, 0, 0)
            o.scale = (1, 1, 1)
            o.parent = None
            rocks.append(o)
    for im in bpy.data.images:
        if im.filepath.startswith("//") and not os.path.exists(bpy.path.abspath(im.filepath)):
            for aid in names:
                cand = os.path.join(P.CC0, aid, im.filepath[2:])
                if os.path.exists(cand):
                    im.filepath = cand
                    break
    print("rocks", len(rocks))
    return rocks


def scatter_tree(lib_coll):
    ng = bpy.data.node_groups.new("PL_Scatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    k = NK(ng)
    gin, gout = k.n("NodeGroupInput"), k.n("NodeGroupOutput")
    base = gin.outputs[0]
    pos = k.out(k.n("GeometryNodeInputPosition"), 0)
    x, y, z = k.sep(pos)
    mud = k.out(k.n("GeometryNodeInputNamedAttribute", data_type="FLOAT", ins={"Name": "mud"}), "Attribute")
    rocks = k.out(k.n("GeometryNodeCollectionInfo", transform_space="ORIGINAL",
                      ins={"Collection": lib_coll, "Separate Children": True, "Reset Children": True}), 0)
    ax = k.m("ABSOLUTE", x)
    corridor = k.mul(k.m("SUBTRACT", 1, k.sstep(.18, .4, ax)), k.sstep(-.6, -.3, y), k.m("SUBTRACT", 1, k.sstep(20.3, 20.6, y)))
    keep = k.m("SUBTRACT", 1, k.mul(.75, corridor))
    near = k.mul(k.m("SUBTRACT", 1, k.sstep(10., 16., ax)), k.sstep(-14., -8., y), k.m("SUBTRACT", 1, k.sstep(26., 32., y)))
    layers = [(70., .004, .012, 1, near, .5, .35), (12., .012, .04, 2, None, .35, .3), (.3, .05, .18, 3, None, .5, .3),
              (.005, .25, .7, 4, k.sstep(3., 5., ax), 1., .35)]
    outs = []
    for dens, s0, s1, seed, extra, mudf, sink in layers:
        d = k.mul(dens, keep, k.mixf(1., mudf, mud))
        if extra is not None:
            d = k.mul(d, extra)
        dist = k.n("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM",
                   ins={"Mesh": base, "Density": d, "Seed": seed})
        r1 = k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": 0., "Max": 1., "Seed": seed * 7}), 0)
        size = k.mul(s0, k.m("POWER", s1 / s0, k.mul(r1, r1)))
        rot = k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT_VECTOR",
                        ins={"Min": (0, 0, 0), "Max": (6.283, 6.283, 6.283), "Seed": seed * 13}), 0)
        flat = k.comb(size, k.mul(size, k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT",
                                                   ins={"Min": .6, "Max": 1., "Seed": seed * 17}), 0)),
                      k.mul(size, k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT",
                                             ins={"Min": .35, "Max": .8, "Seed": seed * 19}), 0)))
        inst = k.n("GeometryNodeInstanceOnPoints", ins={"Points": k.out(dist, "Points"), "Instance": rocks,
                                                        "Pick Instance": True, "Rotation": rot, "Scale": flat})
        idx = k.out(k.n("FunctionNodeRandomValue", data_type="INT", ins={"Min": 0, "Max": 99, "Seed": seed * 23}), 0)
        k.set(k._in(inst, "Instance Index"), idx)
        tr = k.n("GeometryNodeTranslateInstances", ins={"Instances": inst.outputs[0],
                                                        "Translation": k.comb(0, 0, k.mul(size, -sink)), "Local Space": False})
        outs.append(tr.outputs[0])
    join = k.n("GeometryNodeJoinGeometry")
    for o in reversed(outs):
        k.link(o, join.inputs[0])
    k.link(join.outputs[0], gout.inputs[0])
    return ng


def build_scatter(c, lib):
    append_rocks(lib)
    xs = np.arange(-40, 40.001, .5)
    ys = np.arange(-30, 45.001, .5)
    X, Y = np.meshgrid(xs, ys)
    me = grid_mesh("ScatterBase", xs, ys, P.height(X, Y), {"mud": P.mud_mask(X, Y)})
    ob = bpy.data.objects.new("Scatter", me)
    c.objects.link(ob)
    md = ob.modifiers.new("Scatter", "NODES")
    md.node_group = scatter_tree(lib)
    md.show_viewport = False
    return ob


def volume_box(name, c, lo, hi, mat):
    me = bpy.data.meshes.new(name)
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me.from_pydata(v, [], f)
    ob = bpy.data.objects.new(name, me)
    c.objects.link(ob)
    me.materials.append(mat)
    ob.visible_shadow = True
    return ob


def dust_material():
    mat = bpy.data.materials.new("PL_DustSheets")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    x, y, z = k.sep(pos)
    t = k.m("DIVIDE", k.attr("pl_frame", "VIEW_LAYER"), 24.)
    dustK = k.attr("pl_dust", "VIEW_LAYER")
    wx, wy = P.WIND
    q = k.vm("SUBTRACT", pos, k.vm("SCALE", (wx, wy, 0), scale=k.mul(t, 2.4)))
    qx, qy, qz = k.sep(q)
    along = k.add(k.mul(qx, wx), k.mul(qy, wy))
    across = k.add(k.mul(qx, wy), k.mul(qy, -wx))
    qs = k.comb(k.mul(across, .9), k.mul(along, .32), k.mul(qz, 2.2))
    n = k.noise(qs, .8, 3., .55, "4D", w=k.mul(t, .3))
    gust = k.sstep(.3, .7, k.noise(k.comb(k.mul(along, .025), k.mul(qx, .02), 0), 1., 2.))
    ground = k.mul(.9, k.sstep(13.5, 20.5, y))
    gy = k.m("MAXIMUM", k.m("SUBTRACT", z, ground), 0.)
    dens = k.mul(.05, k.sstep(.55, .72, n), k.m("EXPONENT", k.m("DIVIDE", gy, -.45)), k.add(.25, k.mul(.75, gust)), dustK)
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (.93, .9, .85), "Density": dens, "Anisotropy": .35,
                                                "Density Attribute": ""})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    mat.cycles.volume_step_rate = 1.0
    return mat


def haze_material():
    mat = bpy.data.materials.new("PL_BasinHaze")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    x, y, z = k.sep(pos)
    inB = k.mul(k.sstep(18., 60., y), k.m("SUBTRACT", 1, k.sstep(500., 700., y)))
    zf = k.m("MAXIMUM", k.add(z, 24.), 0.)
    brk = k.add(.55, k.mul(.9, k.noise(pos, 1 / 45., 3)))
    layers = k.add(k.mul(.0014, k.m("EXPONENT", k.m("DIVIDE", zf, -9.))),
                   k.mul(.006, k.m("EXPONENT", k.m("DIVIDE", zf, -2.5)), brk),
                   k.mul(.0005, k.sstep(-8., -2., z), k.m("SUBTRACT", 1, k.sstep(4., 12., z)), brk))
    dens = k.mul(inB, layers, k.attr("pl_haze", "VIEW_LAYER"))
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (.95, .93, .9), "Density": dens, "Anisotropy": .72,
                                                "Density Attribute": ""})
    mat.cycles.volume_step_rate = 3.
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    a = bpy.data.materials.new("PL_MachineAir")
    a.use_nodes = True
    nt = a.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    z = k.sep(pos)[2]
    ground = k.mul(1 / 2600., k.m("EXPONENT", k.m("DIVIDE", k.m("MAXIMUM", z, 0.), -30.)))
    band = k.mul(1 / 2600., k.sstep(140., 175., z), k.m("SUBTRACT", 1, k.sstep(200., 250., z)),
                 k.add(.4, k.mul(1.2, k.noise(pos, 1 / 140., 3))))
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (.84, .87, .92), "Density": k.add(1 / 9000., ground, band),
                                                "Anisotropy": .2, "Density Attribute": ""})
    a.cycles.volume_step_rate = 8.
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    return mat, a


def stepdust_tree(mat_grain, mat_puff):
    ng = bpy.data.node_groups.new("PL_StepDust", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    k = NK(ng)
    gin, gout = k.n("NodeGroupInput"), k.n("NodeGroupOutput")
    fr_now = k.out(k.n("GeometryNodeInputSceneTime"), "Frame")
    K = 90
    pts = k.n("GeometryNodeMeshToPoints", mode="VERTICES", ins={"Mesh": gin.outputs[0]})
    dup = k.n("GeometryNodeDuplicateElements", domain="POINT", ins={"Geometry": k.out(pts, 0), "Amount": K})
    fc = k.out(k.n("GeometryNodeInputNamedAttribute", data_type="FLOAT", ins={"Name": "frame"}), "Attribute")
    knee = k.out(k.n("GeometryNodeInputNamedAttribute", data_type="FLOAT", ins={"Name": "knee"}), "Attribute")
    age = k.m("DIVIDE", k.m("SUBTRACT", fr_now, fc), 24.)
    idx = k.out(k.n("GeometryNodeInputIndex"), 0)

    def rnd(lo, hi, seed):
        return k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": lo, "Max": hi, "ID": idx, "Seed": seed}), 0)

    ang = rnd(0., 6.283, 3)
    sp = k.mul(rnd(.05, .55, 5), k.add(1., k.mul(knee, .6)))
    vz = rnd(.1, .7, 7)
    tau = .22
    drag = k.mul(tau, k.m("SUBTRACT", 1, k.m("EXPONENT", k.m("DIVIDE", k.m("MAXIMUM", age, 0.), -tau))))
    ox = k.mul(k.m("COSINE", ang), sp, drag)
    oy = k.mul(k.m("SINE", ang), sp, drag)
    wind = k.mul(k.m("MAXIMUM", age, 0.), rnd(.3, 1.1, 9))
    up = k.m("MAXIMUM", k.m("SUBTRACT", k.mul(vz, drag), k.mul(.35, age, age)), .0015)
    start = k.comb(k.mul(rnd(-.06, .06, 11), 1.), k.mul(rnd(-.12, .14, 13), 1.), 0.)
    off = k.vm("ADD", start, k.comb(k.add(ox, k.mul(wind, P.WIND[0])), k.add(oy, k.mul(wind, P.WIND[1])), up))
    pos = k.vm("ADD", k.out(k.n("GeometryNodeInputPosition"), 0), off)
    life = rnd(.6, 1.6, 15)
    alive = k.mul(k.m("GREATER_THAN", age, 0.), k.m("LESS_THAN", age, life))
    rad = k.mul(rnd(.0003, .0011, 17), alive, k.m("SUBTRACT", 1, k.sstep(.6, 1., k.m("DIVIDE", age, life))))
    sp_ = k.n("GeometryNodeSetPosition", ins={"Geometry": k.out(dup, "Geometry"), "Position": pos})
    sr = k.n("GeometryNodeSetPointRadius", ins={"Points": sp_.outputs[0], "Radius": rad})
    grains = k.n("GeometryNodeSetMaterial", ins={"Geometry": sr.outputs[0], "Material": mat_grain})
    a2 = age
    alive2 = k.mul(k.m("GREATER_THAN", a2, 0.), k.m("LESS_THAN", a2, 1.6))
    prad = k.mul(k.add(.03, k.mul(.12, k.m("SQRT", k.m("MAXIMUM", a2, 0.)))), k.add(1., k.mul(knee, .5)))
    pden = k.mul(alive2, k.m("EXPONENT", k.m("DIVIDE", k.m("MAXIMUM", a2, 0.), -.45)))
    ppos = k.vm("ADD", k.out(k.n("GeometryNodeInputPosition"), 0),
                k.comb(k.mul(a2, .55 * P.WIND[0]), k.mul(a2, .55 * P.WIND[1]), k.mul(prad, .55)))
    p2 = k.n("GeometryNodeSetPosition", ins={"Geometry": k.out(pts, 0), "Position": ppos})
    p3 = k.n("GeometryNodeSetPointRadius", ins={"Points": p2.outputs[0], "Radius": k.mul(prad, alive2)})
    sel = k.n("GeometryNodeDeleteGeometry", domain="POINT", mode="ALL",
              ins={"Geometry": p3.outputs[0], "Selection": k.m("LESS_THAN", pden, .01)})
    vol = k.n("GeometryNodePointsToVolume", ins={"Points": sel.outputs[0], "Density": 1., "Voxel Size": .02,
                                                 "Radius": k.out(k.n("GeometryNodeInputRadius"), 0)})
    k.set(k._in(vol, "Resolution Mode"), "Size")
    puffs = k.n("GeometryNodeSetMaterial", ins={"Geometry": vol.outputs[0], "Material": mat_puff})
    join = k.n("GeometryNodeJoinGeometry")
    k.link(puffs.outputs[0], join.inputs[0])
    k.link(grains.outputs[0], join.inputs[0])
    k.link(join.outputs[0], gout.inputs[0])
    return ng


def build_dust(c, c_step, c_haze, c_air):
    volume_box("DustSheets", c, (-30, -25, -.5), (30, 24, 3.5), dust_material())
    haze, air = haze_material()
    volume_box("BasinHaze", c_haze, (-260, 22, -32), (260, 520, 6), haze)
    mb = volume_box("MachineAir", c_air, (-650, 250, -20), (650, 1280, 480), air)
    mb.rotation_euler = (0, 0, math.atan2(-P.MACH_DIR[0], P.MACH_DIR[1]))
    mg = bpy.data.materials.new("PL_Grain")
    mg.use_nodes = True
    b = mg.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.78, .75, .7, 1)
    b.inputs["Roughness"].default_value = 1.
    mp = bpy.data.materials.new("PL_Puff")
    mp.use_nodes = True
    nt = mp.node_tree
    nt.nodes.clear()
    k = NK(nt)
    wisp = k.sstep(.45, .75, k.noise(k.out(k.n("ShaderNodeTexCoord"), "Object"), 14., 3, .6))
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (.9, .87, .82), "Density": k.mul(k.attr("density"), wisp, .9),
                                                "Anisotropy": .3, "Density Attribute": ""})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    cs = P.contacts()
    me = bpy.data.meshes.new("Contacts")
    me.vertices.add(len(cs))
    co = []
    for (x, y, fr, kind, side, yaw) in cs:
        ahead = .055 if kind == "foot" else 0.
        co += [x + ahead * math.sin(yaw), y + ahead * math.cos(yaw), float(P.height(x, y))]
    me.vertices.foreach_set("co", co)
    a = me.attributes.new("frame", "FLOAT", "POINT")
    a.data.foreach_set("value", [cc[2] if cc[2] > 1150 else -1e4 for cc in cs])
    a = me.attributes.new("knee", "FLOAT", "POINT")
    a.data.foreach_set("value", [1. if cc[3] == "knee" else 0. for cc in cs])
    ob = bpy.data.objects.new("StepDust", me)
    c_step.objects.link(ob)
    md = ob.modifiers.new("StepDust", "NODES")
    md.node_group = stepdust_tree(mg, mp)
    md.show_viewport = False


def cloud_puffs(seed=7):
    rng = np.random.default_rng(seed)
    base = 380.
    P_, R_ = [], []
    clouds = []
    tries = 0
    while len(clouds) < 64 and tries < 5000:
        tries += 1
        az = rng.uniform(-math.pi, math.pi)
        d = 3200. * 4.5 ** rng.random()
        if abs(math.atan2(math.sin(az - P.SUN_AZ), math.cos(az - P.SUN_AZ))) < .13:
            continue
        W = (420. + .075 * d) * rng.uniform(.65, 1.45)
        cx, cy = d * math.sin(az), d * math.cos(az)
        if any(math.hypot(cx - a, cy - b) < .55 * (W + w) for a, b, w in clouds):
            continue
        clouds.append((cx, cy, W))
    for cx, cy, W in clouds:
        Hc = W * rng.uniform(.42, .78)
        rot = rng.uniform(0, math.pi)
        n0 = rng.integers(6, 11)
        for _ in range(n0):
            u, v = rng.normal(0, .26, 2)
            ex, ey = u * W * .5, v * W * .35
            px = cx + ex * math.cos(rot) - ey * math.sin(rot)
            py = cy + ex * math.sin(rot) + ey * math.cos(rot)
            r0 = W * rng.uniform(.15, .24)
            towr = math.exp(-(u * u + v * v) / .12)
            pz = base + r0 * .55 + towr * (Hc - 1.6 * r0) * rng.uniform(.5, 1.)
            P_.append((px, py, pz))
            R_.append(r0)
            for _ in range(rng.integers(7, 11)):
                dvec = rng.normal(0, 1, 3)
                dvec[2] = abs(dvec[2]) + .15
                dvec /= np.linalg.norm(dvec)
                r1 = r0 * rng.uniform(.33, .5)
                c1 = np.array((px, py, pz)) + dvec * r0 * rng.uniform(.7, .95)
                if c1[2] - r1 * .5 < base:
                    continue
                P_.append(tuple(c1))
                R_.append(r1)
                for _ in range(rng.integers(3, 7)):
                    d2 = rng.normal(0, 1, 3)
                    d2[2] = abs(d2[2]) + .3
                    d2 /= np.linalg.norm(d2)
                    r2 = r1 * rng.uniform(.3, .46)
                    c2 = c1 + d2 * r1 * rng.uniform(.75, .98)
                    if c2[2] - r2 * .3 < base:
                        continue
                    P_.append(tuple(c2))
                    R_.append(r2)
    return np.array(P_), np.array(R_), clouds


def cloud_material():
    mat = bpy.data.materials.new("PL_Cumulus")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    z = k.sep(pos)[2]
    f = k.attr("density")
    n = k.noise(pos, 1 / 55., 5., .55)
    nf = k.noise(pos, 1 / 14., 3., .5)
    e = k.add(k.mul(f, 1.25), k.mul(k.m("SUBTRACT", n, .5), .9), k.mul(k.m("SUBTRACT", nf, .5), .35), -.32)
    dens = k.mul(.012, k.sstep(.0, .45, e), k.sstep(380., 398., z))
    lms = k.add(.2, k.mul(.55, k.sstep(380., 1150., z)))
    pv = k.n("ShaderNodeVolumePrincipled", ins={"Color": (.95, .95, .95), "Density": dens, "Anisotropy": .5,
                                                "Density Attribute": "", "Emission Color": (1., .99, .97),
                                                "Emission Strength": k.mul(dens, lms)})
    o = k.n("ShaderNodeOutputMaterial", target="CYCLES")
    k.link(pv.outputs[0], o.inputs["Volume"])
    mat.cycles.volume_step_rate = 4.
    return mat


def build_clouds(c):
    Pp, Rr, clouds = cloud_puffs()
    mat = cloud_material()
    for name, sel, vox in (("CumulusNear", np.hypot(Pp[:, 0], Pp[:, 1]) < 6500, 18.), ("CumulusFar", None, 36.)):
        if sel is None:
            sel = np.hypot(Pp[:, 0], Pp[:, 1]) >= 6500
        pp, rr = Pp[sel], Rr[sel]
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(pp))
        me.vertices.foreach_set("co", pp.astype(np.float32).ravel())
        a = me.attributes.new("prad", "FLOAT", "POINT")
        a.data.foreach_set("value", rr.astype(np.float32))
        ob = bpy.data.objects.new(name, me)
        c.objects.link(ob)
        ng = bpy.data.node_groups.new("PL_" + name, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        k = NK(ng)
        gin, gout = k.n("NodeGroupInput"), k.n("NodeGroupOutput")
        prad = k.out(k.n("GeometryNodeInputNamedAttribute", data_type="FLOAT", ins={"Name": "prad"}), "Attribute")
        pts = k.n("GeometryNodeMeshToPoints", mode="VERTICES", ins={"Mesh": gin.outputs[0], "Radius": prad})
        vol = k.n("GeometryNodePointsToVolume", ins={"Points": pts.outputs[0], "Density": 1., "Voxel Size": vox,
                                                     "Radius": k.out(k.n("GeometryNodeInputRadius"), 0)})
        k.set(k._in(vol, "Resolution Mode"), "Size")
        sm = k.n("GeometryNodeSetMaterial", ins={"Geometry": vol.outputs[0], "Material": mat})
        k.link(sm.outputs[0], gout.inputs[0])
        md = ob.modifiers.new("Cumulus", "NODES")
        md.node_group = ng
        md.show_viewport = False
        print(name, len(pp), "puffs")
    print("clouds", len(clouds))


def black_iron():
    m = bpy.data.materials.get("PL_MachineIron")
    if m:
        return m
    m = bpy.data.materials.new("PL_MachineIron")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.025, .024, .023, 1)
    b.inputs["Roughness"].default_value = .55
    b.inputs["Metallic"].default_value = .6
    k = NK(nt)
    k.link(aerial(k, b.outputs[0]), nt.nodes["Material Output"].inputs["Surface"])
    return m


def box(name, c, ctr, size, mat, rot=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=ctr, rotation=(0, 0, rot))
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    for cc in o.users_collection:
        cc.objects.unlink(o)
    c.objects.link(o)
    o.data.materials.append(mat)
    return o


def machine_standin(c):
    m = black_iron()
    root = bpy.data.objects.new("MachineStandIn", None)
    c.objects.link(root)
    rng = np.random.default_rng(3)
    parts = [((0, 0, 70), (420, 250, 140)), ((-60, 20, 175), (240, 180, 70)), ((40, 10, 225), (120, 120, 30)),
             ((-150, -40, 110), (90, 120, 80)), ((170, 30, 95), (70, 160, 50))]
    for i, (p, s) in enumerate(parts):
        box(f"MachineHull{i}", c, p, s, m).parent = root
    for i, (sx, sy, h) in enumerate([(-110, 40, 275), (-70, 60, 250), (60, -20, 262), (100, 30, 238)]):
        bpy.ops.mesh.primitive_cylinder_add(radius=9 + 3 * rng.random(), depth=h, location=(sx, sy, h / 2), vertices=24)
        o = bpy.context.active_object
        o.name = f"MachineStack{i}"
        for cc in o.users_collection:
            cc.objects.unlink(o)
        c.objects.link(o)
        o.data.materials.append(m)
        o.parent = root
    for i in range(6):
        box(f"MachineGantry{i}", c, (-180 + 70 * i, -130, 150 + 20 * rng.random()), (4, 40, 4), m).parent = root
    root.location = P.MACH_POS
    root.rotation_euler = (0, 0, P.MACH_ROT_Z)
    return root


def stone():
    m = bpy.data.materials.get("PL_RuinStone")
    if m:
        return m
    m = bpy.data.materials.new("PL_RuinStone")
    m.use_nodes = True
    nt = m.node_tree
    k = NK(nt)
    b = nt.nodes["Principled BSDF"]
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    col = k.vm("SCALE", (.55, .47, .36), scale=k.add(.85, k.mul(.3, k.noise(pos, 1.3, 4))))
    k.set(b.inputs["Base Color"], col)
    b.inputs["Roughness"].default_value = .9
    k.link(aerial(k, b.outputs[0]), nt.nodes["Material Output"].inputs["Surface"])
    return m


def ruins_standin(c):
    s, iron = stone(), black_iron()
    gz = lambda x, y: float(P.height(x, y))
    root = bpy.data.objects.new("RuinsStandIn", None)
    c.objects.link(root)
    ax, ay = -4., 134.
    base = gz(ax, ay) - .6
    rng = np.random.default_rng(9)
    for kk in range(-5, 5):
        x = ax + kk * 11.
        hk = rng.random()
        h = 4 + 5 * hk if kk in (-5, 4) else (6 + 6 * hk if hk < .25 else 17.)
        box(f"ArcPier{kk}", c, (x, ay, base + h / 2), (2.5, 3., h), s, .06).parent = root
        if -5 < kk < 4 and h > 16 and rng.random() > .3:
            box(f"ArcSpanL{kk}", c, (x + 2.75, ay, base + 13.75), (2.9, 2.7, 6.5), s, .06).parent = root
            box(f"ArcSpanR{kk}", c, (x + 8.25, ay, base + 13.75), (2.9, 2.7, 6.5), s, .06).parent = root
            box(f"ArcCrown{kk}", c, (x + 5.5, ay, base + 15.9), (2.6, 2.7, 2.2), s, .06).parent = root
    for (x, y, sc) in ((2.5, 92., 1.), (-50., 182., 2.4)):
        b = gz(x, y) - .35
        for sx in (-1, 1):
            box("ArchLeg", c, (x + sx * 4 * sc, y, b + 5 * sc), (1.6 * sc, 1.6 * sc, 10 * sc), s).parent = root
        box("ArchTop", c, (x, y, b + 10.6 * sc), (9.6 * sc, 1.6 * sc, 1.4 * sc), s).parent = root
    g = box("Girder", c, (-9., 108., gz(-9, 108) + 1.4), (15., .72, .52), iron, .7)
    g.rotation_euler = (0, .16, .7)
    g.parent = root
    bpy.ops.mesh.primitive_cylinder_add(radius=2.3, depth=1.4, location=(13., 116., gz(13, 116) + .3), vertices=48,
                                        rotation=(.5, 0, .3))
    o = bpy.context.active_object
    for cc in o.users_collection:
        cc.objects.unlink(o)
    c.objects.link(o)
    o.data.materials.append(iron)
    o.parent = root
    box("LonePier", c, (8., 112., gz(8, 112) + 3.9), (2.5, 2.1, 7.8), s, -.2).parent = root
    return root


def build_far(cm, cr):
    machine_standin(cm)
    ruins_standin(cr)


def main():
    sc = reset()
    build_prints()
    root = sc.collection
    cT, cS, cD, cC = (coll(n) for n in ("PLAIN_TERRAIN", "PLAIN_SCATTER", "PLAIN_DUST", "PLAIN_CLOUDS"))
    cDx = [coll(n) for n in ("PLAIN_STEPDUST", "PLAIN_HAZE", "PLAIN_AIR")]
    for c_ in (cC, cDx[1], cDx[2]):
        c_["noise_volume"] = 1
    cF = (coll("PLAIN_MACHINE_STANDIN"), coll("PLAIN_RUINS_STANDIN"))
    lib = coll("PL_LIB")
    build_terrain(cT)
    scatter = build_scatter(cS, coll("PL_LIB_ROCKS", lib))
    import dress
    dress.build_dress(coll("PLAIN_DRESS"), lib, scatter)
    build_dust(cD, *cDx)
    build_clouds(cC)
    build_far(*cF)
    for o in bpy.data.objects:
        if o.name not in ("StepDust",):
            o.cycles.use_motion_blur = False
    for vl in sc.view_layers:
        vl.layer_collection.children["PL_LIB"].exclude = True
    import shotkit
    shotkit.build_world(sc, "A1", frames=[1152])
    npx.setup(sc, "A1")
    for o in bpy.data.objects:
        if o.name == "Scatter":
            o.hide_viewport = False
    _ = root
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=P.SET_BLEND, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=P.SET_BLEND, compress=True)
    print("saved", P.SET_BLEND)


if __name__ == "__main__":
    main()
