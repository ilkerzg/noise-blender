import math
import os
import random
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seaworld as W
from nodexpr import NB

BLENDER = HERE.parents[1]
DATA = HERE / "data"
CC0 = BLENDER / "assets" / "cc0" / "polyhaven"
LIB = BLENDER / "lib"
sys.path.insert(0, str(LIB))

SEA_FAR = 12000.0
TIME_REF = (0.0, 0.0)


def fcurves_of(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    a = ad.action
    if hasattr(a, "fcurves"):
        return list(a.fcurves)
    out = []
    for layer in a.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


def set_interp(idb, kind="LINEAR"):
    for fc in fcurves_of(idb):
        for k in fc.keyframe_points:
            k.interpolation = kind


def save_exr(name, arr, half=False):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / f"{name}.exr"
    h, w = arr.shape[:2]
    img = bpy.data.images.get(name) or bpy.data.images.new(name, w, h, alpha=True, float_buffer=True)
    if tuple(img.size) != (w, h):
        img.scale(w, h)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.ascontiguousarray(arr, dtype=np.float32).ravel())
    img.filepath_raw = str(path)
    img.file_format = "OPEN_EXR"
    ims = bpy.context.scene.render.image_settings
    keep = (ims.media_type, ims.file_format, ims.color_depth, ims.exr_codec)
    ims.media_type, ims.file_format = "IMAGE", "OPEN_EXR"
    ims.color_depth, ims.exr_codec = ("16" if half else "32"), "ZIP"
    img.save(filepath=str(path))
    ims.media_type, ims.file_format = keep[0], keep[1]
    ims.color_depth, ims.exr_codec = keep[2], keep[3]
    img.source = "FILE"
    img.filepath = str(path)
    img.reload()
    img.colorspace_settings.name = "Non-Color"
    return img


def load_img(path, noncolor=False):
    path = Path(path)
    img = bpy.data.images.get(path.name)
    if img is None:
        img = bpy.data.images.load(str(path), check_existing=True)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    return img


def mesh_from_grid(name, verts, quads):
    me = bpy.data.meshes.get(name)
    if me is not None:
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", np.asarray(verts, dtype=np.float32).ravel())
    me.loops.add(len(quads) * 4)
    me.loops.foreach_set("vertex_index", np.asarray(quads, dtype=np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, len(quads) * 4, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), dtype=bool))
    return me


def mesh_subset(name, verts, quads, keep):
    q = quads[keep]
    used, inv = np.unique(q.ravel(), return_inverse=True)
    return mesh_from_grid(name, verts[used], inv.reshape(-1, 4))


def obj(name, data, coll):
    o = bpy.data.objects.get(name)
    if o is not None:
        bpy.data.objects.remove(o, do_unlink=True)
    o = bpy.data.objects.new(name, data)
    coll.objects.link(o)
    return o


def collection(name, parent):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
    if c.name not in parent.children:
        parent.children.link(c)
    return c


def graded(lo, hi, f0, f1, fine, ratio=1.07, coarse=None):
    xs = list(np.arange(f0, f1 + 1e-9, fine))
    d, x = fine, f0
    while x > lo:
        d = min(d * ratio, coarse or 1e9)
        x -= d
        xs.insert(0, max(x, lo))
    d, x = fine, xs[-1]
    while x < hi:
        d = min(d * ratio, coarse or 1e9)
        x += d
        xs.append(min(x, hi))
    return np.array(xs)


def make_luts():
    surf = save_exr("sea_surf_lut", W.surf_lut())
    shore = save_exr("sea_shore_lut", np.repeat(W.shore_lut(), 2, axis=0))
    return surf, shore


class Sea:

    def __init__(self, b, surf_img, shore_img, X, Y, t):
        self.b, self.surf_img, self.shore_img = b, surf_img, shore_img
        self.X, self.Y, self.t = X, Y, t
        self.x = X
        self.z = -Y
        sh = self.shore_lut(X)
        self.shore = sh[0]
        self.taux = sh[1]
        self.s = self.z - self.shore

    def _tex(self, img, u, v):
        b = self.b
        if b.geo:
            nd = b.node("GeometryNodeImageTexture", interpolation="Linear", extension="EXTEND")
            nd.inputs["Image"].default_value = img
        else:
            nd = b.node("ShaderNodeTexImage", interpolation="Linear", extension="EXTEND")
            nd.image = img
        b._in(nd.inputs["Vector"], b.comb(u, v, 0.0))
        return b.sep(b.vsock(nd.outputs["Color"]))

    def shore_lut(self, x):
        u = (x - W.LUT_X0) / (W.LUT_X1 - W.LUT_X0)
        return self._tex(self.shore_img, u, 0.5)

    def surf_lut(self, n, x):
        u = (x - W.LUT_X0) / (W.LUT_X1 - W.LUT_X0)
        v = (n - (W.LUT_N0 - 0.5)) / (W.LUT_N1 - W.LUT_N0)
        return self._tex(self.surf_img, u, v)

    def sand_low(self, s):
        b = self.b
        a = -0.21 + 0.04 * (s + 3.0)
        c = b.min(0.07 * s, 0.42 + 0.022 * (s - 6.0))
        h = b.where(b.lt(s, -3.0), a, c)
        return b.max(h, -3.2 + 0.004 * s)

    def tau(self, s):
        b = self.b
        d = 0.036 * b.max(-s, 0.0)
        return 15.97 * ((d + 0.3).sqrt() - 0.5477) * 1.11 + self.taux

    def swash(self):
        b = self.b
        P0 = (self.t + W.SW_OFF) / W.SW_T + (self.taux + 15.97 * (math.sqrt(.3) - .5477) * 1.11) / W.SW_T
        n = P0.floor()
        u = P0 - n
        _, _, R = self.surf_lut(n, self.x)
        up = b.lt(u, 0.28)
        r_up = R * (u * (1.5708 / 0.28)).sin()
        r_dn = R * b.max(1.0 - (u - 0.28) / 0.72, 0.0) ** 1.7
        return b.where(up, r_up, r_dn), u, R

    def swash_lobed(self):
        b, X = self.b, self.X
        r, u, R = self.swash()
        lobe = noise(b, b.comb(X * 0.45, R * 3.7, 0.0), 1.0, 3.0, 0.65) - 0.5
        lob2 = noise(b, b.comb(X * 2.3, R * 5.3, 0.0), 1.0, 2.0, 0.5) - 0.5
        return r + (lobe * 2.2 + lob2 * 0.7) * b.clamp(r * 0.6, 0.0, 1.0), u, R

    def surf(self):
        b, s, x = self.b, self.s, self.x
        P = (self.t + W.SW_OFF) / W.SW_T + self.tau(s) / W.SW_T
        n = P.floor()
        u = P - n
        env = b.smooth(-110.0, -45.0, s)
        d = b.max(-self.sand_low(s), 0.0)
        h, foam, front, broken = 0.0, None, None, None
        shoal = (b.clamp(3.2 / (d + 0.6), 0.5, 2.2)) ** 0.25
        for j in (0, 1):
            m = n + float(j)
            A0, G, _ = self.surf_lut(m, x)
            A = 0.55 * A0
            sb = -14.0 - 9.0 * (A - 0.5) + 2.5 * G
            br = b.smooth(sb - 1.5, sb + 2.5, s)
            a = A * env * b.mix(shoal * 0.8, 0.55 * (d + 0.12) / 0.9, br)
            a = a * b.smooth(0.45, -0.4, s)
            w = b.mix(0.22, 0.05, b.smooth(sb - 18.0, sb, s))
            if j == 0:
                y = (u * -3.2).exp() * (1.0 - b.smooth(1.0 - w, 1.0, u))
                lip = (u * -40.0).exp()
                trail = (u * -1.0 * b.mix(6.0, 2.2, br)).exp()
                bk = br * (u * -3.0).exp()
                fo = br * (lip * 1.1 + trail * 0.8 + (u * -1.1).exp() * 0.3)
            else:
                y = b.smooth(1.0 - w, 1.0, u)
                front = y * (1.0 - b.smooth(0.97, 1.0, u))
                lip = b.smooth(1.0 - w * 1.3, 1.0, u)
                bk = br * b.smooth(0.7, 1.0, u)
                fo = br * lip * 1.1
            fo = fo * b.mix(1.0, 0.75, b.smooth(sb + 3.0, 0.0, s))
            h = a * (y - 0.22) + h
            foam = fo if foam is None else b.max(foam, fo)
            broken = bk if broken is None else b.max(broken, bk)
        return h, foam, front, broken


def sand_mesh(center_v2, focus):
    cx = center_v2[0]
    fx0 = min(f[0] for f in focus)
    fx1 = max(f[2] for f in focus)
    fs0 = min(f[1] for f in focus)
    fs1 = max(f[3] for f in focus)
    xs = graded(cx - 700, cx + 700, fx0, fx1, 0.12, 1.06, 25.0)
    ss = graded(-260.0, 140.0, fs0, fs1, 0.12, 1.06, 20.0)
    X, S = np.meshgrid(xs, ss)
    Z = S + W.shore_x(X)
    H = W.sand_s(S, X, Z)
    verts = np.stack([X, -Z, H], axis=-1).reshape(-1, 3)
    ny, nx = X.shape
    i = np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None, :]
    quads = np.stack([i, i + 1, i + 1 + nx, i + nx], axis=-1).reshape(-1, 4)
    quads = quads[:, ::-1]
    return verts, quads


def gn_tree(name):
    t = bpy.data.node_groups.get(name)
    if t is not None:
        bpy.data.node_groups.remove(t)
    t = bpy.data.node_groups.new(name, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    return t


def build_water_gn(surf_img, shore_img, cam, center_bl, n_seg=640, r0=1.0, r1=SEA_FAR):
    t = gn_tree("SeaWater")
    b = NB(t)
    gi = b.node("NodeGroupInput")
    go = b.node("NodeGroupOutput")
    pos = b.vsock(b.node("GeometryNodeInputPosition").outputs[0])
    X, Y, _ = b.sep(pos)
    st = b.node("GeometryNodeInputSceneTime")
    tsec = b.sock(st.outputs["Seconds"])
    sea = Sea(b, surf_img, shore_img, X, Y, tsec)
    s = sea.s
    oi = b.node("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    oi.inputs["Object"].default_value = cam
    cpos = b.vsock(oi.outputs["Location"])
    dist = (pos - cpos).length()
    fp = b.max(dist * 0.00065, 0.002)
    sw = 0.0
    xz_x, xz_z = X, -Y
    for i in range(W.SW_WAVES):
        (dx, dz), k, a, ph = W.sw_wave(i)
        lam = 2 * math.pi / k
        keep = b.smooth(2.0, 6.0, lam / fp)
        th = (xz_x * (dx * k) + xz_z * (dz * k)) - tsec * math.sqrt(W.SW_G * k) + ph
        term = keep * (((th.sin() - 1.0) * 2.2).exp() - 0.3) * a
        sw = term + sw if not isinstance(sw, float) else term
    sw = sw * (0.25 + 0.75 * (1.0 - b.smooth(-25.0, -2.0, s)))
    h_s, foam, front, broken = sea.surf()
    seaward = b.lt(s, 0.5)
    h = sw + h_s * seaward
    foam = foam * seaward
    front = front * seaward
    broken = broken * seaward
    r, u, R = sea.swash_lobed()
    sand = sea.sand_low(s)
    inside = b.lt(s, r + 0.3)
    taper = b.clamp(1.0 - s / b.max(r, 0.01), 0.0, 1.0) ** 0.6
    th = b.max(0.045 * taper * b.where(b.lt(u, 0.28), 1.0, 1.0 - 0.55 * (u - 0.28) / 0.72), 0.0006)
    th_in = b.where(inside, th, -1.0)
    wet = inside
    sunk = sand - 0.03
    h_land = b.where(wet, sand + th_in + 0.008, sunk)
    h_mid = b.max(h, sand + b.max(th_in, 0.0) + 0.008)
    beach = b.gt(s, -1.5)
    land = b.gt(s, 0.0)
    h = b.where(beach, b.where(land, h_land, h_mid), h)
    h = b.where(b.gt(s, 7.5), sunk, h)
    depth = b.max(h - sea.sand_low(s), 0.0)
    off = b.comb(0.0, front * -0.35 * b.smooth(-60.0, -8.0, s), h)
    nr = int(math.ceil(math.log(r1 / r0) / math.log(1 + 2 * math.pi / n_seg))) + 1
    grid = b.node("GeometryNodeMeshGrid")
    grid.inputs["Size X"].default_value = 1.0
    grid.inputs["Size Y"].default_value = 1.0
    grid.inputs["Vertices X"].default_value = nr
    grid.inputs["Vertices Y"].default_value = n_seg + 1
    gx, gy, _ = b.sep(pos)
    rr = ((gx + 0.5) * math.log(r1 / r0)).exp() * r0
    th = (gy + 0.5) * (2 * math.pi) - math.pi / 2
    polar = b.comb(rr * th.cos() + center_bl[0], rr * th.sin() + center_bl[1], 0.0)
    sp0 = b.node("GeometryNodeSetPosition")
    t.links.new(grid.outputs["Mesh"], sp0.inputs["Geometry"])
    b._in(sp0.inputs["Position"], polar)
    dl = b.node("GeometryNodeDeleteGeometry", domain="POINT")
    t.links.new(sp0.outputs["Geometry"], dl.inputs["Geometry"])
    b._in(dl.inputs["Selection"], b.gt(s, 6.0))
    sp = b.node("GeometryNodeSetPosition")
    t.links.new(dl.outputs["Geometry"], sp.inputs["Geometry"])
    b._in(sp.inputs["Offset"], off)
    geo = sp.outputs["Geometry"]
    sheet = b.where(b.gt(s, -1.5), b.max(th_in, 0.0), depth)
    for name, val in (("foam", foam), ("front", front), ("broken", broken), ("depth", depth), ("swash_r", r),
                      ("swash_u", u), ("swash_R", R), ("s", s), ("sheet", sheet)):
        na = b.node("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
        na.inputs["Name"].default_value = name
        t.links.new(geo, na.inputs["Geometry"])
        b._in(na.inputs["Value"], val)
        geo = na.outputs["Geometry"]
    ss = b.node("GeometryNodeSetShadeSmooth")
    t.links.new(geo, ss.inputs["Geometry"])
    t.links.new(ss.outputs["Geometry"], go.inputs["Geometry"])
    return t


def mat_new(name):
    m = bpy.data.materials.get(name)
    if m is not None:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.cycles.emission_sampling = "NONE"
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


def time_value(b):
    nd = b.node("ShaderNodeValue")
    nd.label = "seconds"
    nd.outputs[0].default_value = 0.0
    nd.outputs[0].keyframe_insert("default_value", frame=0)
    nd.outputs[0].default_value = 6000.0 / 24.0
    nd.outputs[0].keyframe_insert("default_value", frame=6000)
    set_interp(b.tree, "LINEAR")
    return b.sock(nd.outputs[0])


def keyed_value(b, label, fn, frames):
    nd = b.node("ShaderNodeValue")
    nd.label = nd.name = label
    for f in frames:
        nd.outputs[0].default_value = fn(f)
        nd.outputs[0].keyframe_insert("default_value", frame=f)
    return b.sock(nd.outputs[0])


def tex(b, img, vec, noncolor=False):
    nd = b.node("ShaderNodeTexImage", interpolation="Cubic" if not noncolor else "Linear", extension="REPEAT")
    nd.image = img
    b._in(nd.inputs["Vector"], vec)
    return nd


def noise(b, vec, scale, detail=4.0, rough=0.5, dims="3D", w=None, distortion=0.0):
    nd = b.node("ShaderNodeTexNoise", noise_dimensions=dims)
    b._in(nd.inputs["Vector"], vec)
    nd.inputs["Scale"].default_value = scale
    nd.inputs["Detail"].default_value = detail
    nd.inputs["Roughness"].default_value = rough
    nd.inputs["Distortion"].default_value = distortion
    if w is not None and dims in ("4D", "1D"):
        b._in(nd.inputs["W"], w)
    return b.sock(nd.outputs["Fac"])


def voronoi_edge(b, vec, scale, rand=1.0, w=None):
    nd = b.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", voronoi_dimensions="4D" if w is not None else "3D")
    b._in(nd.inputs["Vector"], vec)
    nd.inputs["Scale"].default_value = scale
    nd.inputs["Randomness"].default_value = rand
    if w is not None:
        b._in(nd.inputs["W"], w)
    return b.sock(nd.outputs["Distance"])


def color(b, rgb):
    nd = b.node("ShaderNodeRGB")
    nd.outputs[0].default_value = (*rgb, 1.0)
    return b.vsock(nd.outputs[0])


def vmix(b, a, c, t):
    return a + (c - a) * t


SKY_ROT = math.atan2(-W.bl((W.SUN_H[0], 0, W.SUN_H[1]))[0], W.bl((W.SUN_H[0], 0, W.SUN_H[1]))[1])
V2_GAIN = 11.0
HAZE_K = 0.0009


def sky_node(b, frames, disc):
    sk = b.node("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING")
    sk.sun_size = 2 * W.SUN_R
    sk.altitude = 2.0
    sk.air_density = 1.0
    sk.aerosol_density = 2.2
    sk.ozone_density = 1.0
    sk.sun_disc = disc
    sk.sun_rotation = SKY_ROT
    for f in frames:
        sk.sun_elevation = W.sun_el(f)
        sk.keyframe_insert("sun_elevation", frame=f)
    return sk


def sun_keys(b, frames):
    sx = keyed_value(b, "sun_x", lambda f: W.bl(W.sun_dir(f))[0], frames)
    sy = keyed_value(b, "sun_y", lambda f: W.bl(W.sun_dir(f))[1], frames)
    sz = keyed_value(b, "sun_z", lambda f: W.bl(W.sun_dir(f))[2], frames)
    cr = keyed_value(b, "sun_r", lambda f: W.sun_light(f)[0], frames)
    cg = keyed_value(b, "sun_g", lambda f: W.sun_light(f)[1], frames)
    cb = keyed_value(b, "sun_b", lambda f: W.sun_light(f)[2], frames)
    return b.comb(sx, sy, sz), b.comb(cr, cg, cb)


def with_haze(b, surf_out, out_node, frames, sky_level, post=None):
    cd = b.node("ShaderNodeCameraData")
    d = b.sock(cd.outputs["View Distance"])
    g = b.node("ShaderNodeNewGeometry")
    rd = b.vsock(g.outputs["Incoming"]) * -1.0
    rx, ry, _ = b.sep(rd)
    sdir, scol = sun_keys(b, frames)
    sx, sy, _ = b.sep(sdir)
    mu = (rx * sx + ry * sy) / b.max(((rx * rx + ry * ry) * (sx * sx + sy * sy)).sqrt(), 1e-5)
    cp = [keyed_value(b, f"haze_p{i}", (lambda i: lambda f: W.haze_horizon(f, 1.0)[i])(i), frames) for i in range(3)]
    c0 = [keyed_value(b, f"haze_0{i}", (lambda i: lambda f: W.haze_horizon(f, 0.0)[i])(i), frames) for i in range(3)]
    cm = [keyed_value(b, f"haze_m{i}", (lambda i: lambda f: W.haze_horizon(f, -1.0)[i])(i), frames) for i in range(3)]
    hc = [c0[i] + mu * ((cp[i] - cm[i]) * 0.5) + mu * mu * ((cp[i] + cm[i]) * 0.5 - c0[i]) for i in range(3)]
    hzc = b.comb(*hc)
    T = (d * -HAZE_K).exp()
    cs = rd.dot(sdir)
    ins = scol * ((((cs - 1.0) * 8.0).exp() * 0.035 + 0.006) * (1.0 - (d * -0.02).exp()))
    hz = b.node("ShaderNodeEmission")
    b._in(hz.inputs["Color"], hzc * V2_GAIN)
    mx = b.node("ShaderNodeMixShader")
    b._in(mx.inputs["Fac"], 1.0 - T)
    b.tree.links.new(surf_out, mx.inputs[1])
    b.tree.links.new(hz.outputs[0], mx.inputs[2])
    em = b.node("ShaderNodeEmission")
    b._in(em.inputs["Color"], ins * V2_GAIN if post is None else ins * V2_GAIN + post(T))
    add = b.node("ShaderNodeAddShader")
    b.tree.links.new(mx.outputs[0], add.inputs[0])
    b.tree.links.new(em.outputs[0], add.inputs[1])
    b.tree.links.new(add.outputs[0], out_node.inputs["Surface"])


R_MEAN = 2.65


def build_sand_material(surf_img, shore_img, foot_img, foot_box, frames, deep_level, sky_level, f_start,
                        dynamic=False, name="sea_sand"):
    m = mat_new(name)
    m.displacement_method = "BOTH"
    nt = m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    out.target = "CYCLES"
    geo = b.node("ShaderNodeNewGeometry")
    P = b.vsock(geo.outputs["Position"])
    X, Y, Zp = b.sep(P)
    t = time_value(b)
    sea = Sea(b, surf_img, shore_img, X, Y, t)
    s = sea.s
    r, u, R = sea.swash()
    damp = b.max(1.0 - b.smooth(R * 0.9 + 0.5, R + 2.5, s), 1.0 - b.smooth(1.5, 4.5, s))
    v0 = (u - 0.28) / 0.72
    vs = 1.0 - b.clamp(s / b.max(R, 0.1), 0.0, 1.0) ** (1.0 / 1.7)
    gl = (b.max(v0 - vs, 0.0) * (-0.72 * W.SW_T / 1.4)).exp()
    gl = gl * b.lt(s, R) * b.gt(u, 0.28) * b.gt(s, r)
    gloss = b.max(gl, 0.25 * damp)
    uv1 = b.comb(X / 2.1, Y / 2.1, 0.0)
    uv2 = b.comb((X * 0.8 + Y * 0.6) / 2.9 + 0.37, (Y * 0.8 - X * 0.6) / 2.9 + 0.71, 0.0)
    brk = b.smooth(0.42, 0.58, noise(b, P, 0.35, 3.0))
    dry_c = CC0 / "coast_sand_01" / "coast_sand_01_diff_4k.jpg"
    dry_r = CC0 / "coast_sand_01" / "coast_sand_01_rough_4k.jpg"
    dry_n = CC0 / "coast_sand_01" / "coast_sand_01_nor_gl_4k.png"
    dry_d = CC0 / "coast_sand_01" / "coast_sand_01_disp_4k.png"
    wet_c = CC0 / "damp_beach_sand" / "damp_beach_sand_diff_4k.jpg"
    wet_n = CC0 / "damp_beach_sand" / "damp_beach_sand_nor_gl_4k.png"
    wet_d = CC0 / "damp_beach_sand" / "damp_beach_sand_disp_4k.png"

    def tex2(path, noncolor):
        img = load_img(path, noncolor)
        a = b.vsock(tex(b, img, uv1, noncolor).outputs["Color"])
        c = b.vsock(tex(b, img, uv2, noncolor).outputs["Color"])
        return vmix(b, a, c, brk)

    dryC = tex2(dry_c, False)
    wetC = tex2(wet_c, False)
    dryD, _, _ = b.sep(tex2(dry_d, True))
    wetD, _, _ = b.sep(tex2(wet_d, True))
    dryR, _, _ = b.sep(tex2(dry_r, True))
    lumD = dryC.dot((0.2126, 0.7152, 0.0722))
    lumW = wetC.dot((0.2126, 0.7152, 0.0722))
    dryv = 0.4 + 0.6 * noise(b, P, 0.35 * 0.5, 3.0)
    albD = vmix(b, color(b, (.50, .39, .26)), color(b, (.62, .50, .34)), dryv)
    albD = albD * (dryC * (1.0 / 0.33) * 0.35 + lumD * (1.0 / 0.33) * 0.65)
    albD = vmix(b, albD, albD * (1.08, 1.06, 1.02), b.smooth(7.0, 12.0, s))
    albW = color(b, (.24, .18, .12)) * (wetC * (1.0 / 0.25) * 0.4 + lumW * (1.0 / 0.25) * 0.6)
    alb = vmix(b, albD, albW, damp * 0.85)
    fx0, fy0, fx1, fy1 = foot_box
    fuv = b.comb((X - fx0) / (fx1 - fx0), (Y - fy0) / (fy1 - fy0), 0.0)
    fnd = b.node("ShaderNodeTexImage", interpolation="Linear", extension="CLIP")
    fnd.image = foot_img
    b._in(fnd.inputs["Vector"], fuv)
    fD, fF, _ = b.sep(b.vsock(fnd.outputs["Color"]))
    frame_now = t * 24.0
    old = b.gt(fF, 0.5) * b.lt(fF, f_start + 1.5)
    shown = b.lt(fF, frame_now + 0.5) * b.gt(fF, 0.5)
    washed = 1.0 - 0.6 * (1.0 - b.smooth(R * 0.8, R + 0.6, s)) * b.smooth(0.0, 96.0, frame_now - fF)
    foot = fD * shown * washed
    washed_d = 1.0 - 0.6 * (1.0 - b.smooth(R_MEAN * 0.8, R_MEAN + 0.6, s)) * old
    foot_d = fD * (shown if dynamic else old) * washed_d
    damp_d = b.max(1.0 - b.smooth(R_MEAN * 0.9 + 0.5, R_MEAN + 2.5, s), 1.0 - b.smooth(1.5, 4.5, s))
    warp = b.comb(noise(b, P, 0.6, 2.0) - 0.5, noise(b, P + (7.0, 3.0, 0.0), 0.6, 2.0) - 0.5, 0.0) * 0.35
    q = P + warp
    qx, qy, _ = b.sep(q)
    rip = ((qx * 0.38 + qy * 0.92) * (2 * math.pi / 0.11)).sin() * 0.5 + 0.5
    rip = rip ** 1.6
    ripk = b.smooth(5.0, 8.0, s) * (0.6 + 0.4 * noise(b, P, 0.15, 2.0))
    rip2 = ((qx * 0.45 + qy * 0.89) * (2 * math.pi / 0.34)).sin() * 0.5 + 0.5
    dune_rip = b.smooth(9.0, 14.0, s)
    ripple = rip * 0.006 * ripk + rip2 * 0.012 * dune_rip
    rills = (noise(b, b.comb(X * 1.4, Y * 5.0, 0.0), 2.2, 3.0) - 0.5) * 0.004 * damp_d
    dtex = b.mix(dryD, wetD, damp_d) - 0.5
    disp_h = ripple + rills + dtex * b.mix(0.012, 0.004, damp_d) + foot_d
    dsp = b.node("ShaderNodeDisplacement", space="WORLD")
    b._in(dsp.inputs["Height"], disp_h)
    dsp.inputs["Midlevel"].default_value = 0.0
    dsp.inputs["Scale"].default_value = 1.0
    nt.links.new(dsp.outputs[0], out.inputs["Displacement"])
    alb = alb * (1.0 - b.clamp(-foot * 12.0, 0.0, 0.25))
    bs = b.node("ShaderNodeBsdfPrincipled")
    b._in(bs.inputs["Base Color"], alb)
    b._in(bs.inputs["Roughness"], b.mix(0.55 + 0.4 * dryR, 0.45, damp))
    bs.inputs["IOR"].default_value = 1.5
    b._in(bs.inputs["Coat Weight"], b.clamp(gloss * 1.2, 0.0, 1.0))
    dbg = b.node("ShaderNodeEmission")
    dbg.name = dbg.label = "DBG"
    b._in(dbg.inputs["Color"], b.comb(gloss, damp, 0.0))
    b._in(bs.inputs["Coat Roughness"], b.mix(0.25, 0.02, gloss))
    bs.inputs["Coat IOR"].default_value = 1.33
    bs.inputs["Specular IOR Level"].default_value = 0.4
    lp = b.node("ShaderNodeLightPath")
    under = b.gt(b.sock(lp.outputs["Transmission Depth"]), 0.5)
    L = b.sock(lp.outputs["Ray Length"])
    Tr = b.comb(((L * -1.35).exp()), ((L * -0.27).exp()), ((L * -0.18).exp()))
    deep = color(b, (.010, .055, .070)) * (deep_level * 0.6 * V2_GAIN)
    em = b.node("ShaderNodeEmission")
    b._in(em.inputs["Color"], (1.0 - Tr) * deep)
    em.inputs["Strength"].default_value = 1.0
    tint = b.node("ShaderNodeBsdfPrincipled")
    b._in(tint.inputs["Base Color"], alb * Tr)
    tint.inputs["Roughness"].default_value = 0.9
    addn = b.node("ShaderNodeAddShader")
    nt.links.new(tint.outputs[0], addn.inputs[0])
    nt.links.new(em.outputs[0], addn.inputs[1])
    mixn = b.node("ShaderNodeMixShader")
    b._in(mixn.inputs["Fac"], under)
    nt.links.new(bs.outputs[0], mixn.inputs[1])
    nt.links.new(addn.outputs[0], mixn.inputs[2])
    with_haze(b, mixn.outputs[0], out, frames, sky_level)
    return m


def build_water_material(surf_img, shore_img, frames, sun_level, line_fn, cam_height, sky_level, feet=()):
    m = mat_new("sea_water")
    nt = m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    out.target = "CYCLES"
    geo = b.node("ShaderNodeNewGeometry")
    P = b.vsock(geo.outputs["Position"])
    X, Y, Zp = b.sep(P)
    t = time_value(b)
    sea = Sea(b, surf_img, shore_img, X, Y, t)
    s = sea.s

    def attr(name):
        a = b.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name)
        return b.sock(a.outputs["Fac"])

    foamA, front, depth = attr("foam"), attr("front"), attr("depth")
    u = attr("swash_u")
    sheet = attr("sheet")
    r = attr("swash_r")
    cd = b.node("ShaderNodeCameraData")
    vd = b.sock(cd.outputs["View Distance"])
    lp = b.node("ShaderNodeLightPath")
    tw = t * 0.35
    warp = b.comb(noise(b, b.comb(X * 0.8, Y * 0.8, 0.0), 1.0, 3.0) - 0.5,
                  noise(b, b.comb(X * 0.8 + 5.3, Y * 0.8 + 1.7, 0.0), 1.0, 3.0) - 0.5, 0.0) * 0.8
    lace1 = 1.0 - b.smooth(0.0, 0.06, voronoi_edge(b, b.comb(X * 1.6, Y * 3.4, 0.0) + warp, 6.0, 1.0, w=tw))
    lace2 = 1.0 - b.smooth(0.0, 0.08, voronoi_edge(b, b.comb(X * 1.1, Y * 2.0, 0.0) + warp, 20.0, 1.0, w=tw * 1.7))
    brk = b.smooth(0.4, 0.62, noise(b, b.comb(X * 2.2, Y * 2.2, t * 0.2), 1.0, 3.0))
    blot = noise(b, b.comb(X * 0.55, Y * 1.4, 0.0), 1.2, 5.0, 0.6)
    lace = b.clamp(b.max(lace1, lace2 * 0.8) * 0.75 * brk + blot * 0.6 - 0.15, 0.0, 1.0)
    edge = r - s
    beachz = b.gt(s, -1.5)
    up = b.lt(u, 0.28)
    band = (b.max(edge, 0.0) * -1.0 / b.mix(0.22, 0.12, u)).exp() * b.where(up, 1.0, 1.0 - (u - 0.28) / 0.72)
    swf = b.max(band * b.smooth(0.45, 0.75, lace + band * 0.25),
                b.smooth(0.66, 0.85, lace) * 0.25 * (1.0 - b.smooth(0.0, 0.9, edge)) * (1.0 - u))
    swf = swf * b.gt(s, -2.0)
    far = b.smooth(40.0, 250.0, vd)
    fk = 1.0 - far
    foam = b.max(foamA * 1.25, swf)
    for side, track in (feet or {}).items():
        fr = sorted(track)
        hx, hy, tx, ty, ct = [keyed_value(b, f"foot_{side}{i}", (lambda i: lambda f: track[f][i])(i), fr)
                              for i in range(5)]
        px, py = X - hx, Y - hy
        bx, by = tx - hx, ty - hy
        hh = b.clamp((px * bx + py * by) / b.max(bx * bx + by * by, 1e-4), 0.0, 1.0)
        qx, qy = px - bx * hh, py - by * hh
        dd0 = (qx * qx + qy * qy).sqrt() - 0.045
        dc = b.max(dd0, 0.0)
        lf = noise(b, P * 9.0 + b.comb(0.0, t * 1.3, 0.0), 1.0, 3.0)
        ring = (1.0 - b.smooth(0.0, 0.06 + 0.08 * lf, dc)) * b.smooth(-0.02, 0.004, dd0)
        foam = b.max(foam, ring * b.smooth(0.35, 0.7, lace + 0.35 * ring) * b.gt(edge, 0.0) * ct)
    foam = b.clamp(foam * b.mix(0.85, b.smooth(1.0 - foam, 1.2 - foam * 0.6, lace + 0.25), fk), 0.0, 1.0)
    thin = b.where(beachz, b.smooth(0.0, 0.35, edge), 1.0) * b.smooth(0.0, 0.0004, sheet + b.lt(s, -1.5))
    thin_f = b.where(beachz, b.smooth(-0.03, 0.02, edge), 1.0)
    cg = b.max(b.vsock(geo.outputs["True Normal"]).dot(b.vsock(geo.outputs["Incoming"])), 0.04)
    fp = vd * 0.0004 / cg

    def keepw(lam):
        return b.smooth(2.0, 6.0, lam / fp)

    k_w1, k_w2, k_r1, k_r2, k_s = keepw(0.9), keepw(0.4), keepw(0.28), keepw(0.07), keepw(0.17)
    lost = 0.035 * (1.0 - k_w1) + 0.012 * (1.0 - k_w2) + 0.004 * (1.0 - k_r1)
    rip = noise(b, b.comb(X * 1.0, Y * 1.6, t * 0.6), 2.8, 6.0, 0.55, dims="3D")
    rip2 = noise(b, b.comb(X * 1.0, Y * 1.0, t * 1.3), 11.0, 4.0, 0.5, dims="3D")
    w1 = noise(b, b.comb(X * 0.35, Y * 1.1 + t * 0.45, t * 0.15), 1.0, 4.0, 0.55)
    w2 = noise(b, b.comb(X * 0.9 + Y * 0.3, Y * 2.4 + t * 0.9, t * 0.3), 1.0, 3.0, 0.5)
    calm = b.smooth(-2.0, -12.0, s)
    cat = noise(b, b.comb(X * 0.022, Y * 0.010, t * 0.015), 1.0, 4.0, 0.6)
    slick = b.smooth(0.5, 0.66, noise(b, b.comb(X * 0.0045, Y * 0.0011 + 0.3, t * 0.004), 1.0, 3.0, 0.55))
    rk = b.clamp(0.4 + (cat - 0.5) * 3.2, 0.12, 1.7) * (1.0 - 0.7 * slick)
    waves = ((w1 - 0.5) * 0.45 * k_w1 + (w2 - 0.5) * 0.12 * k_w2) * calm
    sw_r = ((noise(b, b.comb(X * 2.0, Y * 0.7, t * 0.8), 1.0, 4.0, 0.6) - 0.5) * 0.08
            + (noise(b, b.comb(X * 6.0, Y * 2.5, t * 2.0), 1.0, 3.0, 0.5) - 0.5) * 0.015 * k_s) * (1.0 - calm)
    bump = b.node("ShaderNodeBump")
    b._in(bump.inputs["Height"], (rip * 0.012 * k_r1 + rip2 * 0.003 * k_r2) * b.mix(1.0, rk, calm) + waves + sw_r)
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 1.0
    water = b.node("ShaderNodeBsdfPrincipled")
    shallow = b.smooth(-9.0, -3.0, s)
    body = vmix(b, color(b, (.016, .070, .062)), color(b, (.006, .026, .050)), b.smooth(-20.0, -220.0, s))
    b._in(water.inputs["Base Color"], vmix(b, body, color(b, (0.78, 0.84, 0.80)), shallow))
    rough = b.mix(0.015, 0.09, b.smooth(15.0, 600.0, vd)) + (lost * 2.0).sqrt() * 0.3 + (rk - 0.4) * 0.08 * calm
    b._in(water.inputs["Roughness"], b.clamp(b.mix(0.05, rough, calm), 0.01, 0.3))
    water.inputs["IOR"].default_value = 1.333
    b._in(water.inputs["Transmission Weight"], shallow)
    nt.links.new(bump.outputs[0], water.inputs["Normal"])
    inc = b.vsock(geo.outputs["Incoming"])
    glow = b.node("ShaderNodeEmission")
    sun_x = keyed_value(b, "sun_x", lambda f: W.bl(W.sun_dir(f))[0], frames)
    sun_y = keyed_value(b, "sun_y", lambda f: W.bl(W.sun_dir(f))[1], frames)
    sun_z = keyed_value(b, "sun_z", lambda f: W.bl(W.sun_dir(f))[2], frames)
    sdir = b.comb(sun_x, sun_y, sun_z)
    back = b.max((inc * -1.0).dot(sdir), 0.0) ** 3.0
    sl = keyed_value(b, "sun_level", sun_level, frames)
    b._in(glow.inputs["Color"], color(b, (.06, .16, .15)) * (back * (front * 0.9 + 0.1) * sl * 0.4 * V2_GAIN))
    glow.inputs["Strength"].default_value = 1.0
    wadd = b.node("ShaderNodeAddShader")
    nt.links.new(water.outputs[0], wadd.inputs[0])
    nt.links.new(glow.outputs[0], wadd.inputs[1])
    fm = b.node("ShaderNodeBsdfPrincipled")
    fm.inputs["Base Color"].default_value = (0.93, 0.95, 0.96, 1)
    fm.inputs["Roughness"].default_value = 0.55
    fm.inputs["Subsurface Weight"].default_value = 0.3
    fm.inputs["Subsurface Radius"].default_value = (0.02, 0.02, 0.02)
    flit = keyed_value(b, "foam_light", lambda f: sum(W.haze_horizon(f, 0.0)) / 3.0 * V2_GAIN * 0.7, frames)
    fem = b.node("ShaderNodeEmission")
    b._in(fem.inputs["Color"], color(b, (.92, .94, .95)) * flit)
    fadd = b.node("ShaderNodeAddShader")
    nt.links.new(fm.outputs[0], fadd.inputs[0])
    nt.links.new(fem.outputs[0], fadd.inputs[1])
    mixf = b.node("ShaderNodeMixShader")
    foam_a = b.clamp(foam * 1.4, 0.0, 1.0) * thin_f
    cover = b.max(b.max(thin, foam_a), b.lt(s, -0.5))
    dbg = b.node("ShaderNodeEmission")
    dbg.name = dbg.label = "DBG"
    b._in(dbg.inputs["Color"], b.comb(thin, foam_a, cover))
    b._in(mixf.inputs["Fac"], foam_a / b.max(cover, 1e-4))
    nt.links.new(wadd.outputs[0], mixf.inputs[1])
    nt.links.new(fadd.outputs[0], mixf.inputs[2])
    tr = b.node("ShaderNodeBsdfTransparent")
    b._in(tr.inputs["Color"], b.comb(1.0 - foam * 0.6, 1.0 - foam * 0.6, 1.0 - foam * 0.6))
    mixs = b.node("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mixs.inputs["Fac"])
    nt.links.new(mixf.outputs[0], mixs.inputs[1])
    nt.links.new(tr.outputs[0], mixs.inputs[2])
    tr2 = b.node("ShaderNodeBsdfTransparent")
    mixt = b.node("ShaderNodeMixShader")
    b._in(mixt.inputs["Fac"], cover)
    nt.links.new(tr2.outputs[0], mixt.inputs[1])
    nt.links.new(mixs.outputs[0], mixt.inputs[2])
    nb = b.vsock(bump.outputs["Normal"])
    gx = keyed_value(b, "glint_x", lambda f: W.bl(glint_dir(f))[0], frames)
    gy = keyed_value(b, "glint_y", lambda f: W.bl(glint_dir(f))[1], frames)
    gz = keyed_value(b, "glint_z", lambda f: W.bl(glint_dir(f))[2], frames)
    gl = b.comb(gx, gy, gz)
    hv = (inc + gl).norm()
    nh = b.max(nb.dot(hv), 0.0)
    nl = b.max(nb.dot(gl), 0.0)
    nv = b.max(nb.dot(inc), 1e-3)
    a2 = 0.012 + lost * 1.6 + 0.01 * b.smooth(300.0, 3000.0, vd)
    dd = nh * nh * (a2 - 1.0) + 1.0
    D = a2 / (dd * dd * math.pi)
    vis = 0.5 / b.max(nl * (nv * nv * (1.0 - a2) + a2).sqrt() + nv * (nl * nl * (1.0 - a2) + a2).sqrt(), 1e-5)
    sp = noise(b, P, 6.0, 2.0, 0.5, dims="4D", w=t * 1.6)
    sparkle = b.mix(0.2 + 2.4 * b.smooth(0.52, 0.72, sp), 1.0, b.smooth(25.0, 250.0, vd))
    g = D * vis * nl * math.pi * b.mix(1.1, 0.45, b.smooth(20.0, 150.0, vd)) * sparkle
    g = g * (1.0 - foam) * cover * b.sock(lp.outputs["Is Camera Ray"])
    dbg2 = b.node("ShaderNodeEmission")
    dbg2.name = dbg2.label = "DBG2"
    b._in(dbg2.inputs["Color"], b.comb(g * 0.01, lost * 20.0, nh))
    gc = [keyed_value(b, f"glint_c{i}", (lambda i: lambda f: glint_color(f)[i] * V2_GAIN)(i), frames) for i in range(3)]
    with_haze(b, mixt.outputs[0], out, frames, sky_level, post=lambda T: b.comb(*gc) * (g * T ** 0.35))
    if line_fn is not None:
        amber_line(b, inc * -1.0, line_fn, frames, cam_height, target=m)
    return m


def glint_dir(f):
    el = W.sun_el(f)
    lo, hi = max(el - W.SUN_R, 0.0), el + W.SUN_R
    eg = max((lo + hi) * 0.5, 0.001)
    return (W.SUN_H[0] * math.cos(eg), math.sin(eg), W.SUN_H[1] * math.cos(eg))


def glint_color(f):
    el = W.sun_el(f)
    vis = min(max((el + W.SUN_R + 0.002) / W.SUN_R, 0.0), 1.0) ** 1.2
    k = float(W.smooth(0, .09, el))
    return [c * 5.5 * vis for c in (1.0, .55 + .25 * k, .22 + .25 * k)]


def amber_line(b, rdv, line_fn, frames, cam_height, target):
    import noise_passes as npx
    rx, ry, rz = b.sep(rdv)
    hz = -math.atan2(cam_height, SEA_FAR)
    pixn = b.node("ShaderNodeValue")
    pixn.label = pixn.name = "line_pix"
    pixn.outputs[0].default_value = (24.0 / 2160.0) / 50.0
    dy = (rz - hz) / b.sock(pixn.outputs[0])
    line = keyed_value(b, "uLine", line_fn, frames)
    sh = (W.bl((W.SUN_H[0], 0, W.SUN_H[1]))[0], W.bl((W.SUN_H[0], 0, W.SUN_H[1]))[1])
    hl = (rx * rx + ry * ry).sqrt()
    cosang = (rx * sh[0] + ry * sh[1]) / b.max(hl, 1e-5)
    ang = b.math("ARCCOSINE", b.clamp(cosang, -1.0, 1.0))
    hot = ((ang / 0.12) ** 2.0 * -1.0).exp()
    core = 1.0 - b.smooth(1.6, 2.6, (dy + 0.5).abs())
    bch = core * line * (0.35 + 0.65 * b.mix(0.55, 1.0, hot))
    gch = (1.0 - b.gt(core, 0.0)) * ((dy.abs() / (5.0 + 5.0 * line)) ** 2.0 * -1.0).exp() * (0.1 + 0.4 * line) * (0.5 + hot)
    a = core * hot * b.gt(line, 0.001)
    col = b.comb(0.0, gch * b.gt(line, 0.001), bch)
    npx.write_aov(target, "amber", socket=col.s)
    npx.write_aov(target, "amber_a", socket=a.s)


def key_line_pix(scene, frames):
    import noise_cam as ncam
    trees = [w.node_tree for w in bpy.data.worlds if w.node_tree] + \
        [m.node_tree for m in bpy.data.materials if m.node_tree]
    nodes = [t.nodes["line_pix"] for t in trees if "line_pix" in t.nodes]
    for f in frames:
        cam = ncam.frame_of_camera(scene, f) or scene.camera
        d = cam.data
        sw = d.sensor_width if d.sensor_fit != "VERTICAL" else d.sensor_height * 16 / 9
        v = (sw / 3840.0) / d.lens
        for n in nodes:
            n.outputs[0].default_value = v
            n.outputs[0].keyframe_insert("default_value", frame=f)
    for t in trees:
        if t.animation_data and t.animation_data.action:
            for fc in fcurves_of(t):
                if "line_pix" in fc.data_path:
                    for k in fc.keyframe_points:
                        k.interpolation = "CONSTANT"


def build_world(scene, frames, sky_level, line_fn, cam_height, fill_fn=lambda f: 1.0):
    w = bpy.data.worlds.get("sea_world") or bpy.data.worlds.new("sea_world")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    b = NB(nt)
    out = b.node("ShaderNodeOutputWorld")
    out.target = "CYCLES"
    sky = sky_node(b, frames, False)
    lp = b.node("ShaderNodeLightPath")
    cam = b.sock(lp.outputs["Is Camera Ray"])
    skyc = b.vsock(sky.outputs["Color"])
    tc = b.node("ShaderNodeTexCoord")
    rd = b.vsock(tc.outputs["Generated"])
    dx, dy, dz = b.sep(rd)
    b._in(sky.inputs["Vector"], b.comb(dx, dy, dz.abs()))
    t = time_value(b)
    dzc = b.max(dz, 0.0)
    px = dx / (dzc + 0.05) * 0.8 + t * 0.012
    py = dy / (dzc + 0.05) * 0.8
    q = b.comb(px * 0.42, py * 1.05, 0.0)
    det = noise(b, q * 2.6 + (7.3, 7.3, 0.0), 1.0, 4.0, 0.55)
    base = noise(b, q * 0.55 + (3.1, 8.2, 0.0), 1.0, 4.0, 0.5)
    dens = b.smooth(0.5, 0.74, base + 0.2 * (det - 0.5) * 2.0)
    fadeH = b.smooth(0.006, 0.07, dz) * (1.0 - b.smooth(0.45, 0.9, dz))
    dens = dens * fadeH
    sun_x = keyed_value(b, "sun_x", lambda f: W.bl(W.sun_dir(f))[0], frames)
    sun_y = keyed_value(b, "sun_y", lambda f: W.bl(W.sun_dir(f))[1], frames)
    sun_z = keyed_value(b, "sun_z", lambda f: W.bl(W.sun_dir(f))[2], frames)
    sdir = b.comb(sun_x, sun_y, sun_z)
    shl = b.max((sun_x * sun_x + sun_y * sun_y).sqrt(), 1e-4)
    q2 = b.comb((px + sun_x / shl * 0.22) * 0.42, (py + sun_y / shl * 0.22) * 1.05, 0.0)
    base2 = noise(b, q2 * 0.55 + (3.1, 8.2, 0.0), 1.0, 4.0, 0.5)
    d2 = b.smooth(0.5, 0.74, base2 + 0.2 * (det - 0.5) * 2.0) * fadeH
    edgec = b.clamp((dens - d2) * 2.2 + 0.35, 0.0, 1.0)
    cs = rd.dot(sdir)
    dawn = keyed_value(b, "dawn", W.dawn, frames)
    sel = keyed_value(b, "sun_el", W.sun_el, frames)
    lit = b.smooth(-0.13, 0.03, sel)
    tow = 0.5 + 0.5 * cs
    lv = keyed_value(b, "sky_level", sky_level, frames)
    shade = vmix(b, color(b, (.060, .068, .14)), color(b, (.19, .19, .26)), dawn) * (1.0 - 0.35 * dens)
    warm = vmix(b, color(b, (.85, .27, .27)), color(b, (1.0, .40, .12)), b.smooth(0.55, 1.0, tow))
    glow = warm * (b.mix(0.25, 1.1, lit) * (0.4 + 0.9 * edgec) * b.mix(0.55, 1.0, tow))
    ccol = vmix(b, shade, glow, b.clamp(lit * (0.35 + 0.65 * edgec) + 0.15 * tow, 0.0, 1.0))
    lining = (((cs - 1.0) * 40.0).exp() * edgec * (1.0 - dens * 0.5) * lit * 1.8)
    ccol = ccol + color(b, (1.0, .7, .38)) * lining
    sky_lv = skyc * lv
    g = b.smooth(-0.12, 0.0, sel)
    sgl = color(b, (1.0, .55, .24)) * (g * (((cs - 1.0) * 12.0).exp() * 0.35 + ((cs - 1.0) * 70.0).exp() * 0.28))
    shz = b.comb(sun_x, sun_y, 0.0)
    rhz = b.comb(dx, dy, 0.0)
    mu = rhz.dot(shz) / b.max(rhz.length() * shl, 1e-4)
    band = color(b, (1.0, .5, .2)) * (g * 0.4 * (dzc * -22.0).exp() * (0.5 + 0.5 * mu) ** 6.0)
    sky_all = sky_lv + (sgl + band) * V2_GAIN
    final = vmix(b, sky_all, ccol * V2_GAIN, dens * 0.9 * 0.85)
    deepw = color(b, (.010, .055, .070)) * (0.6 * V2_GAIN)
    final = vmix(b, final, deepw, b.smooth(0.0, -0.01, dz) * b.sock(lp.outputs["Is Transmission Ray"]))
    pixd = (24.0 / 1080.0) / 50.0
    r = b.math("ARCCOSINE", b.clamp(rd.dot(sdir), -1.0, 1.0))
    seen = b.max(cam, b.sock(lp.outputs["Is Glossy Ray"]))
    disc = (1.0 - b.smooth(W.SUN_R - pixd, W.SUN_R + pixd, r)) * seen * (1.0 - dens * 0.7)
    mud = b.max(1.0 - (r / W.SUN_R) * (r / W.SUN_R), 0.0).sqrt() ** 0.45
    limb = vmix(b, color(b, (1.0, .55, .2)), color(b, (1.0, 1.0, 1.0)), mud)
    dlev = keyed_value(b, "disc_level", lambda f: 80.0 * V2_GAIN * (.5 + .5 * float(np.clip((W.sun_el(f) + .01) / .04, 0, 1))), frames)
    final = vmix(b, final, limb * dlev, disc)
    dbg = b.node("ShaderNodeEmission")
    dbg.name = dbg.label = "DBG_DISC"
    b._in(dbg.inputs["Color"], b.comb(disc, r / W.SUN_R, dens))
    fill = keyed_value(b, "fill", fill_fn, frames)
    keep = b.max(cam, b.sock(lp.outputs["Is Glossy Ray"]))
    final = final * (keep + (1.0 - keep) * fill)
    bg = b.node("ShaderNodeBackground")
    b._in(bg.inputs["Color"], final)
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    if line_fn is not None:
        amber_line(b, rd, line_fn, frames, cam_height, target=w)
    return w


def build_sun(coll, frames, sun_level_fn):
    ld = bpy.data.lights.get("SUN") or bpy.data.lights.new("SUN", "SUN")
    ld.angle = 2 * W.SUN_R
    ld.use_shadow = True
    ld.specular_factor = 0.0
    o = obj("SUN", ld, coll)
    o.rotation_mode = "QUATERNION"
    from mathutils import Vector
    for f in frames:
        d = Vector(W.bl(W.sun_dir(f)))
        o.rotation_quaternion = (-d).to_track_quat("-Z", "Y")
        o.keyframe_insert("rotation_quaternion", frame=f)
        c = W.sun_light(f)
        lvl = max(c)
        ld.color = [v / lvl for v in c] if lvl > 0 else (1, .42, .16)
        ld.energy = sun_level_fn(f)
        ld.keyframe_insert("color", frame=f)
        ld.keyframe_insert("energy", frame=f)
    return o


def tuft_mesh(name, rng, blades=60):
    verts, faces, dead = [], [], []
    for bi in range(blades):
        L = rng.uniform(0.32, 0.95)
        az = rng.uniform(0, 2 * math.pi)
        tilt = rng.uniform(0.05, 0.6)
        arch = rng.uniform(0.1, 0.55) * L
        w0 = rng.uniform(0.0035, 0.0065)
        r0 = rng.uniform(0, 0.05)
        bx, by = r0 * math.cos(az), r0 * math.sin(az)
        ox, oy = math.cos(az), math.sin(az)
        px, py = -oy, ox
        tw = rng.uniform(-0.6, 0.6)
        dd = 1.0 if rng.random() < 0.22 else rng.uniform(0, 0.25)
        nseg = 7
        start = len(verts)
        for k in range(nseg + 1):
            tt = k / nseg
            up = L * tt * math.cos(tilt) - arch * tt ** 2.2
            out = L * tt * math.sin(tilt) + arch * 0.6 * tt ** 1.5
            cx, cy = bx + ox * out, by + oy * out
            w = w0 * (1 - tt) ** 0.8 + 0.0004
            a = tw * tt
            ex, ey = px * math.cos(a) + ox * math.sin(a) * 0.3, py * math.cos(a) + oy * math.sin(a) * 0.3
            verts.append((cx - ex * w, cy - ey * w, max(up, 0.0)))
            verts.append((cx + ex * w, cy + ey * w, max(up, 0.0)))
            dead.extend([dd, dd])
        for k in range(nseg):
            i = start + 2 * k
            faces.append((i, i + 1, i + 3, i + 2))
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    a = me.attributes.get("dead") or me.attributes.new("dead", "FLOAT", "POINT")
    a.data.foreach_set("value", np.array(dead, dtype=np.float32))
    me.shade_smooth()
    return me


def shell_mesh(name, rng):
    nu, nv = 28, 10
    ribs = rng.choice([18, 22, 26])
    sx, sy, sz = rng.uniform(.012, .022), rng.uniform(.010, .019), rng.uniform(.005, .009)
    verts = []
    for i in range(nv + 1):
        th = (i / nv) * math.pi / 2
        for j in range(nu):
            ph = 2 * math.pi * j / nu
            rr = 1 + 0.06 * math.cos(ribs * ph) * math.sin(th)
            verts.append((sx * math.sin(th) * math.cos(ph) * rr, sy * math.sin(th) * math.sin(ph) * rr,
                          sz * math.cos(th) * rr))
    faces = []
    for i in range(nv):
        for j in range(nu):
            a = i * nu + j
            b2 = i * nu + (j + 1) % nu
            faces.append((a, b2, b2 + nu, a + nu))
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    return me


def weed_mesh(name, rng):
    verts, faces = [], []
    for k in range(rng.randint(6, 14)):
        x, y = rng.uniform(-.15, .15), rng.uniform(-.15, .15)
        ang = rng.uniform(0, 2 * math.pi)
        w = rng.uniform(.003, .012)
        n = 10
        st = len(verts)
        for i in range(n + 1):
            ang += rng.uniform(-.5, .5)
            x += math.cos(ang) * .03
            y += math.sin(ang) * .03
            z = .002 + .004 * rng.random()
            px, py = -math.sin(ang) * w, math.cos(ang) * w
            verts += [(x - px, y - py, z), (x + px, y + py, z)]
        for i in range(n):
            a = st + 2 * i
            faces.append((a, a + 1, a + 3, a + 2))
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    return me


def build_props(root, frames, sky_level):
    src = collection("SEA_SRC", root)
    src.hide_render = False
    rng = random.Random(7)
    grass_m = mat_new("sea_marram")
    nt = grass_m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    at = b.sock(b.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="dead").outputs["Fac"])
    ins = b.sock(b.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="tone").outputs["Fac"])
    green = vmix(b, color(b, (.20, .25, .15)), color(b, (.30, .33, .20)), ins)
    straw = color(b, (.55, .47, .32))
    bs = b.node("ShaderNodeBsdfPrincipled")
    b._in(bs.inputs["Base Color"], vmix(b, green, straw, at))
    bs.inputs["Roughness"].default_value = 0.45
    bs.inputs["Subsurface Weight"].default_value = 0.0
    trn = b.node("ShaderNodeBsdfTranslucent")
    b._in(trn.inputs["Color"], vmix(b, green, straw, at) * 0.6)
    mx = b.node("ShaderNodeMixShader")
    mx.inputs["Fac"].default_value = 0.3
    nt.links.new(bs.outputs[0], mx.inputs[1])
    nt.links.new(trn.outputs[0], mx.inputs[2])
    with_haze(b, mx.outputs[0], out, frames, sky_level)
    tufts = collection("SEA_TUFTS", src)
    for i in range(8):
        me = tuft_mesh(f"marram_{i}", rng, blades=rng.randint(35, 90))
        me.materials.clear()
        me.materials.append(grass_m)
        o = obj(f"marram_{i}", me, tufts)
    shell_m = mat_new("sea_shell")
    nt = shell_m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    ins = b.sock(b.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="tone").outputs["Fac"])
    bs = b.node("ShaderNodeBsdfPrincipled")
    b._in(bs.inputs["Base Color"], vmix(b, color(b, (.78, .72, .64)), color(b, (.62, .50, .48)), ins))
    bs.inputs["Roughness"].default_value = 0.5
    bs.inputs["Subsurface Weight"].default_value = 0.2
    bs.inputs["Subsurface Radius"].default_value = (.003, .002, .002)
    nt.links.new(bs.outputs[0], out.inputs["Surface"])
    shells = collection("SEA_SHELLS", src)
    for i in range(6):
        me = shell_mesh(f"shell_{i}", rng)
        me.materials.clear()
        me.materials.append(shell_m)
        obj(f"shell_{i}", me, shells)
    weed_m = mat_new("sea_weed")
    nt = weed_m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    bs = b.node("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (.06, .05, .03, 1)
    bs.inputs["Roughness"].default_value = 0.35
    nt.links.new(bs.outputs[0], out.inputs["Surface"])
    weeds = collection("SEA_WEED", src)
    for i in range(6):
        me = weed_mesh(f"weed_{i}", rng)
        me.materials.clear()
        me.materials.append(weed_m)
        obj(f"weed_{i}", me, weeds)
    peb_m = mat_new("sea_pebble")
    nt = peb_m.node_tree
    b = NB(nt)
    out = b.node("ShaderNodeOutputMaterial")
    ins = b.sock(b.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="tone").outputs["Fac"])
    bs = b.node("ShaderNodeBsdfPrincipled")
    pc = vmix(b, vmix(b, color(b, (.32, .30, .27)), color(b, (.55, .50, .44)), ins), color(b, (.18, .17, .16)),
              b.smooth(0.8, 0.95, ins))
    tc = b.node("ShaderNodeTexCoord")
    speck = noise(b, b.vsock(tc.outputs["Object"]), 140.0, 2.0)
    b._in(bs.inputs["Base Color"], pc * (0.85 + 0.3 * speck))
    bs.inputs["Roughness"].default_value = 0.55
    nt.links.new(bs.outputs[0], out.inputs["Surface"])
    pebbles = collection("SEA_PEBBLES", src)
    import bmesh
    for i in range(8):
        me = bpy.data.meshes.get(f"pebble_{i}") or bpy.data.meshes.new(f"pebble_{i}")
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        ax = (rng.uniform(.012, .028), rng.uniform(.009, .02), rng.uniform(.005, .012))
        ph = [rng.uniform(0, 6.28) for _ in range(3)]
        for v in bm.verts:
            x, y, z = v.co
            lump = 1 + .12 * math.sin(3 * x + ph[0]) * math.sin(2 * y + ph[1]) + .08 * math.sin(4 * z + ph[2])
            v.co = (x * ax[0] * lump, y * ax[1] * lump, z * ax[2] * lump + ax[2] * .55)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.clear()
        me.materials.append(peb_m)
        obj(f"pebble_{i}", me, pebbles)
    src.hide_viewport = True
    return {"tufts": tufts, "shells": shells, "weed": weeds, "pebbles": pebbles}


def build_scatter_gn(name, sand_obj, inst_coll, density_fn, seed, scale_rng, focus, wind=False):
    t = gn_tree(name)
    b = NB(t)
    gi = b.node("NodeGroupInput")
    go = b.node("NodeGroupOutput")
    oi = b.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    oi.inputs["Object"].default_value = sand_obj
    dist = b.node("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    t.links.new(oi.outputs["Geometry"], dist.inputs["Mesh"])
    pos = b.vsock(b.node("GeometryNodeInputPosition").outputs[0])
    X, Y, Z = b.sep(pos)
    shore_s = -Y - (2.2 * (X * 0.018 + 1.3).sin() + 1.1 * (X * 0.047 + 0.4).sin())
    fd = (pos - tuple(focus)).length()
    dens = density_fn(b, shore_s, fd, pos)
    b._in(dist.inputs["Density"], dens)
    dist.inputs["Seed"].default_value = seed
    iop = b.node("GeometryNodeInstanceOnPoints")
    t.links.new(dist.outputs["Points"], iop.inputs["Points"])
    ci = b.node("GeometryNodeCollectionInfo", transform_space="ORIGINAL")
    ci.inputs["Collection"].default_value = inst_coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    t.links.new(ci.outputs["Instances"], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    rv = b.node("FunctionNodeRandomValue", data_type="INT")
    rv.inputs["Min"].default_value = 0
    rv.inputs["Max"].default_value = 99
    rv.inputs["Seed"].default_value = seed + 1
    t.links.new(rv.outputs["Value"], iop.inputs["Instance Index"])
    rr = b.node("FunctionNodeRandomValue", data_type="FLOAT")
    rr.inputs["Min"].default_value = 0.0
    rr.inputs["Max"].default_value = 6.283
    rr.inputs["Seed"].default_value = seed + 2
    rs = b.node("FunctionNodeRandomValue", data_type="FLOAT")
    rs.inputs["Min"].default_value = scale_rng[0]
    rs.inputs["Max"].default_value = scale_rng[1]
    rs.inputs["Seed"].default_value = seed + 3
    rot_z = b.sock(rr.outputs["Value"])
    if wind:
        nz = b.node("ShaderNodeTexNoise", noise_dimensions="3D")
        b._in(nz.inputs["Vector"], pos * 0.15)
        nz.inputs["Scale"].default_value = 1.0
        sway = (b.sock(nz.outputs["Fac"]) - 0.5) * 0.35 + 0.08
        rx = sway * 0.9
        ry = sway * -0.35
        rot = b.comb(rx, ry, rot_z)
    else:
        rot = b.comb(0.0, 0.0, rot_z)
    b._in(iop.inputs["Rotation"], rot)
    t.links.new(rs.outputs["Value"], iop.inputs["Scale"])
    tone = b.node("FunctionNodeRandomValue", data_type="FLOAT")
    tone.inputs["Seed"].default_value = seed + 4
    na = b.node("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="INSTANCE")
    na.inputs["Name"].default_value = "tone"
    t.links.new(iop.outputs["Instances"], na.inputs["Geometry"])
    t.links.new(tone.outputs["Value"], na.inputs["Value"])
    t.links.new(na.outputs["Geometry"], go.inputs["Geometry"])
    return t


def scatter_object(name, coll, tree):
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    o = obj(name, me, coll)
    md = o.modifiers.new("scatter", "NODES")
    md.node_group = tree
    o.cycles.use_motion_blur = False
    return o


def build_spray_gn(water_obj):
    t = gn_tree("SeaSpray")
    b = NB(t)
    gi = b.node("NodeGroupInput")
    go = b.node("NodeGroupOutput")
    oi = b.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    oi.inputs["Object"].default_value = water_obj
    dist = b.node("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    t.links.new(oi.outputs["Geometry"], dist.inputs["Mesh"])
    fr = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    fr.inputs["Name"].default_value = "front"
    br = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    br.inputs["Name"].default_value = "broken"
    fo = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    fo.inputs["Name"].default_value = "foam"
    pos = b.vsock(b.node("GeometryNodeInputPosition").outputs[0])
    X, Y, Z = b.sep(pos)
    near = 1.0 - b.smooth(25.0, 70.0, (b.comb(X, Y, 0.0) - (-2.0, -4.0, 0.0)).length())
    dens = (b.sock(fr.outputs["Attribute"]) * b.sock(br.outputs["Attribute"]) * 120.0
            + b.sock(fo.outputs["Attribute"]) * 6.0) * near
    b._in(dist.inputs["Density"], dens)
    st = b.node("GeometryNodeInputSceneTime")
    b._in(dist.inputs["Seed"], b.math("FLOOR", b.sock(st.outputs["Frame"])))
    rv = b.node("FunctionNodeRandomValue", data_type="FLOAT_VECTOR")
    rv.inputs["Min"].default_value = (-0.15, -0.35, 0.0)
    rv.inputs["Max"].default_value = (0.15, 0.05, 0.55)
    sp = b.node("GeometryNodeSetPosition")
    t.links.new(dist.outputs["Points"], sp.inputs["Geometry"])
    t.links.new(rv.outputs["Value"], sp.inputs["Offset"])
    rad = b.node("GeometryNodeSetPointRadius")
    t.links.new(sp.outputs["Geometry"], rad.inputs["Points"])
    rr = b.node("FunctionNodeRandomValue", data_type="FLOAT")
    rr.inputs["Min"].default_value = 0.0015
    rr.inputs["Max"].default_value = 0.006
    t.links.new(rr.outputs["Value"], rad.inputs["Radius"])
    sm = b.node("GeometryNodeSetMaterial")
    t.links.new(rad.outputs["Points"], sm.inputs["Geometry"])
    m = mat_new("sea_spray")
    nt = m.node_tree
    bb = NB(nt)
    out = bb.node("ShaderNodeOutputMaterial")
    bs = bb.node("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (.9, .93, .95, 1)
    bs.inputs["Roughness"].default_value = 0.3
    bs.inputs["Subsurface Weight"].default_value = 0.5
    bs.inputs["Subsurface Radius"].default_value = (.01, .01, .01)
    nt.links.new(bs.outputs[0], out.inputs["Surface"])
    sm.inputs["Material"].default_value = m
    t.links.new(sm.outputs["Geometry"], go.inputs["Geometry"])
    return t


def sun_level_default(f):
    c = W.sun_light(f)
    return max(c) * math.pi


def sky_level_default(f):
    el = W.sun_el(f)
    lum = math.exp(np.interp(el, [-.08, -.07, -.04, 0.0, .04, .085, .12],
                             [math.log(.002), math.log(.004), math.log(.02), math.log(.2), math.log(.3),
                              math.log(.45), math.log(.55)]))
    target = np.interp(el, [-.08, -.045, 0.0, .085], [.45, .55, .75, .9])
    return float(target / lum)


def dicing_camera(scene, coll):
    cd = bpy.data.cameras.get("DICE") or bpy.data.cameras.new("DICE")
    cd.sensor_fit, cd.sensor_width, cd.lens = "HORIZONTAL", 36.0, 35.0
    cd.clip_start, cd.clip_end = 0.05, 30000.0
    o = obj("DICE", cd, coll)
    scene.cycles.dicing_camera = o
    return o


def build(scene, shot, center_v2, focus_v2, foot_img, foot_box, cam_obj=None, cam_height=1.0, line=False, feet=(),
          fill=lambda f: 1.0, hero_box=None,
          sky_level=sky_level_default, sun_level=sun_level_default):
    f0, f1 = W.SHOTS[shot]
    frames = range(f0 - 2, f1 + 3)
    root = scene.collection
    setc = collection("SEA", root)
    dice = dicing_camera(scene, setc)
    surf_img, shore_img = make_luts()
    deep_level = 1.0
    verts, quads = sand_mesh(center_v2, focus_v2)
    sm = build_sand_material(surf_img, shore_img, foot_img, foot_box, frames, deep_level, sky_level, f0)
    parts = [("SAND", np.ones(len(quads), bool), sm)]
    if hero_box is not None:
        c = verts[quads].mean(axis=1)
        inside = (c[:, 0] > hero_box[0]) & (c[:, 0] < hero_box[2]) & (c[:, 1] > hero_box[1]) & (c[:, 1] < hero_box[3])
        hm = build_sand_material(surf_img, shore_img, foot_img, foot_box, frames, deep_level, sky_level, f0,
                                 dynamic=True, name="sea_sand_hero")
        parts = [("SAND", ~inside, sm), ("SAND_HERO", inside, hm)]
    for nm, keep, mat in parts:
        me = mesh_subset(nm, verts, quads, keep)
        o = obj(nm, me, setc)
        me.materials.append(mat)
        sub = o.modifiers.new("adaptive", "SUBSURF")
        sub.use_adaptive_subdivision = True
        sub.adaptive_pixel_size = 1.0
        sub.subdivision_type = "SIMPLE"
        sub.levels = 0
        sub.render_levels = 1
        o.cycles.use_motion_blur = False
        if nm == "SAND":
            sand = o
    base = obj("SAND_BASE", mesh_from_grid("SAND_BASE", verts, quads), setc)
    base.hide_render = True
    base.hide_viewport = True
    cbl = W.bl((center_v2[0], 0, center_v2[1]))
    wme = bpy.data.meshes.get("SEA") or bpy.data.meshes.new("SEA")
    sea = obj("SEA", wme, setc)
    gn = build_water_gn(surf_img, shore_img, dice, cbl)
    md = sea.modifiers.new("water", "NODES")
    md.node_group = gn
    wm = build_water_material(surf_img, shore_img, frames, lambda f: W.sun_light(f)[0],
                              W.d2_line if line else None, cam_height, sky_level, feet)
    wme.materials.append(wm)
    go = next(n for n in gn.nodes if n.type == "GROUP_OUTPUT")
    last = go.inputs["Geometry"].links[0].from_socket
    smt = gn.nodes.new("GeometryNodeSetMaterial")
    smt.inputs["Material"].default_value = wm
    gn.links.new(last, smt.inputs["Geometry"])
    gn.links.new(smt.outputs["Geometry"], go.inputs["Geometry"])
    sea.cycles.use_motion_blur = False
    spray_me = bpy.data.meshes.get("SPRAY") or bpy.data.meshes.new("SPRAY")
    spray = obj("SPRAY", spray_me, setc)
    md = spray.modifiers.new("spray", "NODES")
    md.node_group = build_spray_gn(sea)
    spray.cycles.use_motion_blur = False
    props = build_props(root, frames, sky_level)
    focus_bl = W.bl((center_v2[0], 0, center_v2[1]))

    def grass_density(b, s, fd, pos):
        clump = b.smooth(0.45, 0.68, noise(b, pos * 0.09, 1.0, 3.0))
        return b.smooth(8.5, 13.0, s) * (0.3 + 2.6 * clump) * (1.0 - b.smooth(90.0, 160.0, fd))

    def shell_density(b, s, fd, pos):
        wrack = (((s - 4.8) / 0.9) ** 2.0 * -1.0).exp()
        return (0.6 + 9.0 * wrack) * b.smooth(0.5, 2.0, s) * (1.0 - b.smooth(10.0, 25.0, fd))

    def weed_density(b, s, fd, pos):
        wrack = (((s - 5.0) / 0.6) ** 2.0 * -1.0).exp()
        patch = b.smooth(0.45, 0.65, noise(b, pos * 0.25, 1.0, 2.0))
        return 6.0 * wrack * patch * (1.0 - b.smooth(15.0, 40.0, fd))

    def pebble_density(b, s, fd, pos):
        return (0.6 + 8.0 * (((s - 4.6) / 0.8) ** 2.0 * -1.0).exp()) * b.smooth(0.0, 1.0, s) * (1.0 - b.smooth(10.0, 25.0, fd))

    gt = build_scatter_gn("SeaGrass", base, props["tufts"], grass_density, 11, (0.7, 1.35), focus_bl, wind=True)
    scatter_object("DUNE_GRASS", setc, gt)
    st = build_scatter_gn("SeaShells", base, props["shells"], shell_density, 23, (0.7, 1.4), focus_bl)
    scatter_object("SHELLS", setc, st)
    wt = build_scatter_gn("SeaWeed", base, props["weed"], weed_density, 31, (0.6, 1.5), focus_bl)
    scatter_object("WRACK", setc, wt)
    pt = build_scatter_gn("SeaPebbles", base, props["pebbles"], pebble_density, 41, (0.35, 1.0), focus_bl)
    scatter_object("PEBBLES", setc, pt)
    build_world(scene, frames, sky_level, W.d2_line if line else None, cam_height, fill)
    sun = build_sun(setc, frames, sun_level)
    return {"sand": sand, "sea": sea, "sun": sun, "coll": setc}
