import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ASSETS = os.path.join(ROOT, "assets")
PH = os.path.join(ASSETS, "cc0", "polyhaven")
SHOTS = os.path.join(ROOT, "shots")
sys.path.insert(0, os.path.join(ROOT, "lib"))

FPS = 24


M32 = np.uint64(0xFFFFFFFF)


def hash_cell(ix, iy):
    x = np.asarray(ix, dtype=np.int64).astype(np.uint64) & M32
    y = np.asarray(iy, dtype=np.int64).astype(np.uint64) & M32
    h = (x * np.uint64(2246822519) + y * np.uint64(3266489917) + np.uint64(1597334677)) & M32
    h ^= h >> np.uint64(16)
    h = (h * np.uint64(2246822519)) & M32
    return (h ^ (h >> np.uint64(13))).astype(np.float64) / 4294967295.0


def noise2(x, y):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    fx = fx * fx * (3 - 2 * fx)
    fy = fy * fy * (3 - 2 * fy)
    ix = ix.astype(np.int64)
    iy = iy.astype(np.int64)
    a, b = hash_cell(ix, iy), hash_cell(ix + 1, iy)
    c, d = hash_cell(ix, iy + 1), hash_cell(ix + 1, iy + 1)
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def fbm(x, y, o):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    s = np.zeros(np.broadcast(x, y).shape)
    a = .5
    for _ in range(o):
        s = s + a * noise2(x, y)
        x, y = 1.6 * x - 1.2 * y + 11.3, 1.2 * x + 1.6 * y + 4.7
        a *= .5
    return s


def sstep(a, b, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - a) / (b - a), 0., 1.)
    return t * t * (3 - 2 * t)


def ease(u):
    u = np.clip(u, 0., 1.)
    return u * u * (3 - 2 * u)


def pulse(x, a, b, c):
    return sstep(a, b, x) * (1 - sstep(b, c, x))


def b_of(x, y, z):
    return Vector((x, -z, y))


def rotz_of_yaw(yaw):
    return math.pi - yaw


CC = (60., -6.)


def landscape(x, z):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    h = -9. * sstep(-30., 120., x) - 6. * sstep(80., 600., x)
    h = h - 16. * sstep(-30., -320., z + 30. * np.sin(x * .006))
    hs = sstep(-450., -1500., z + 120. * np.sin(x * .0021 + 1.))
    h = h + 150. * hs * (.45 + .75 * fbm(x / 900. + 3., z / 900. + 3., 5))
    h = h + 70. * sstep(160., 900., z) * (.5 + .5 * fbm(x / 700. + 8., z / 700. + 8., 4))
    r = np.hypot(x, z)
    h = h + 14. * (fbm(x / 240. + 9., z / 240. + 9., 4) - .5) * sstep(40., 300., r)
    h = h + 520. * sstep(2200., 6500., r) * np.power(fbm(x / 2600. + 1.7, z / 2600. + 1.7, 5), 1.5)
    return h


def meadow_ground(x, z, shot):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    h = landscape(x, z)
    h = h + .5 * (fbm(x * .07, z * .07, 3) - .5) + .06 * (noise2(x * .9, z * .9) - .5)
    if shot == 3:
        d = np.hypot(x - CC[0], z - CC[1])
        hc = float(landscape(CC[0], CC[1])) - .1
        h = hc + (h - hc) * sstep(6., 20., d)
    if shot == 6:
        h = h + 9. * sstep(405., 460., x + .25 * z) - 3. * sstep(460., 520., x)
    return h


def meadow_grass_h(x, z, shot, gk=1.):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    r = np.hypot(x, z)
    n = fbm(x * .18 + 5., z * .18 + 5., 3)
    h = .62 * gk * (.6 + .7 * n)
    if shot == 1:
        h = h * (.55 + .6 * sstep(-6., 7., x))
    if shot == 3:
        h = h * (.32 + .88 * sstep(5., 9., np.hypot(x - CC[0], z - CC[1])))
    return h * sstep(900., 500., r) * (r <= 900.)


RW = 4.6
STONE_X = [-3.25, -1.95, -.65, .65, 1.95]
STONE_Y = [.13, .1, .16, .11, .14]


def river_x(z):
    return .9 * np.sin(z * .045) + .5 * np.sin(z * .11 + 1.)


def river_ground(x, z):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    ax = np.abs(x - river_x(z))
    s = sstep(0., RW, ax)
    bed = -.45 * (1. - s * s) - .05
    bank = .55 * sstep(RW - .4, RW + 1.2, ax) + .5 * sstep(RW + 2., RW + 14., ax)
    h = bed + bank + .08 * (fbm(x * .6, z * .6, 3) - .5) * sstep(RW - 1., RW + 1., ax)
    h = h + 18. * sstep(40., 400., ax) * fbm(x / 300. + 2., z / 300. + 2., 4)
    h = h + 90. * sstep(800., 3000., np.hypot(x, z)) * fbm(x / 1500., z / 1500., 4)
    return h


def river_grass_h(x, z):
    x = np.asarray(x, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    ax = np.abs(x - river_x(z))
    return .7 * sstep(RW + .3, RW + 1.4, ax) * (.6 + .7 * fbm(x * .2, z * .2, 3)) * sstep(600., 300., np.hypot(x, z))


def setp(obj, **kw):
    for k, v in kw.items():
        if hasattr(obj, k):
            setattr(obj, k, v)
        else:
            print(f"natlib: {type(obj).__name__} has no {k}")


def reset_scene(shot, f0, f1):
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights,
                 bpy.data.collections, bpy.data.node_groups, bpy.data.images, bpy.data.worlds, bpy.data.curves):
        for d in list(coll):
            coll.remove(d)
    sc = bpy.context.scene
    sc.name = shot
    sc.frame_start, sc.frame_end, sc.frame_current = f0, f1, f0
    sc.render.fps, sc.render.fps_base = FPS, 1.
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
    sc.render.engine = "CYCLES"
    setp(sc.cycles, device="GPU", samples=128, use_adaptive_sampling=True, adaptive_threshold=.03,
         use_denoising=True, max_bounces=6, diffuse_bounces=3, glossy_bounces=3, transmission_bounces=6,
         transparent_max_bounces=16, volume_bounces=0, volume_step_rate=4., caustics_reflective=False,
         caustics_refractive=False, blur_glossy=1., sample_clamp_indirect=6., use_light_tree=True)
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = .5
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.
    sc.render.use_persistent_data = True
    for c in list(sc.collection.children):
        sc.collection.children.unlink(c)
    return sc


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    p = parent or bpy.context.scene.collection
    if c.name not in p.children:
        p.children.link(c)
    return c


def link(obj, coll):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def add_camera(lens_mm, coll, name="CAM"):
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.
    cd.sensor_height = 20.25
    cd.lens = lens_mm * 10.125 / 12.
    cd.clip_start = .03
    cd.clip_end = 20000.
    cam = bpy.data.objects.new(name, cd)
    coll.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def look_matrix(ro, ta, roll=0.):
    f = (ta - ro).normalized()
    r = f.cross(Vector((0, 0, 1))).normalized()
    u = r.cross(f)
    if roll:
        r, u = math.cos(roll) * r + math.sin(roll) * u, None
        u = r.cross(f)
    m = Matrix((r, u, -f)).transposed().to_4x4()
    m.translation = ro
    return m


def handheld(frames, amp_deg=.35, seed=0):
    f = np.asarray(frames, dtype=np.float64)
    a = math.radians(amp_deg)
    out = []
    for k in range(3):
        slow = noise2(f / 96. + 13.7 * k + seed, 3.1 * k + seed) - .5
        fast = noise2(f / 18. + 5.3 * k + seed, 7.7 * k + 1. + seed) - .5
        out.append(a * (1.6 * slow + .35 * fast) * (.5 if k == 2 else 1.))
    return out


def key_camera(cam, frames, ro_list, ta_list, roll_list=None, focus=None, fstop=None, hand_deg=0.):
    prev = None
    sway = handheld(frames, hand_deg) if hand_deg else None
    for i, f in enumerate(frames):
        m = look_matrix(ro_list[i], ta_list[i], roll_list[i] if roll_list else 0.)
        if sway is not None:
            m = m @ Euler((float(sway[1][i]), float(sway[0][i]), float(sway[2][i])), "XYZ").to_matrix().to_4x4()
        e = m.to_euler("XYZ", prev) if prev is not None else m.to_euler("XYZ")
        prev = e
        cam.location = m.translation
        cam.rotation_euler = e
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        if focus is not None:
            cam.data.dof.focus_distance = float(focus[i])
            cam.data.dof.keyframe_insert("focus_distance", frame=f)
    if focus is not None:
        cam.data.dof.use_dof = True
        cam.data.dof.aperture_fstop = fstop or 4.
        cam.data.dof.aperture_blades = 7
        cam.data.dof.aperture_ratio = 1.
    set_linear(cam.animation_data.action)
    if cam.data.animation_data:
        set_linear(cam.data.animation_data.action)


def set_linear(action):
    if action is None:
        return
    for fc in iter_fcurves(action):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"


def iter_fcurves(action):
    if hasattr(action, "layers") and len(action.layers):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    yield from bag.fcurves
    elif hasattr(action, "fcurves"):
        yield from action.fcurves


def camera_frames(sc, ro_list, ta_list, lens_mm, step=4):
    out = []
    half_h = 12. / lens_mm
    half_w = half_h * 16 / 9
    for i in range(0, len(ro_list), step):
        m = look_matrix(ro_list[i], ta_list[i]).inverted()
        out.append((np.array(m, dtype=np.float64), half_w, half_h, np.array(ro_list[i])))
    m = look_matrix(ro_list[-1], ta_list[-1]).inverted()
    out.append((np.array(m, dtype=np.float64), half_w, half_h, np.array(ro_list[-1])))
    return out


def edit_cameras(sc, shot, anchors):
    import noise_cam as ncam
    cams = ncam.apply_edit(sc, shot, anchors)
    plan = json.load(open(os.path.join(ROOT, "edit", f"{shot}.json")))
    out = []
    for cut in plan["cuts"]:
        cam = cams.get(cut["id"])
        if cam is None:
            continue
        a, b = cut["frames"]
        fr = []
        for f in sorted(set(list(range(a, b + 1, 3)) + [b])):
            sc.frame_set(f)
            M = cam.matrix_world.copy()
            hw = math.tan(cam.data.angle_x * .5)
            fr.append((np.array(M.inverted(), dtype=np.float64), hw, hw * 9. / 16., np.array(M.translation)))
        out.append((cut["id"], a, b, fr))
    sc.frame_set(sc.frame_start)
    return cams, out


def cut_density(cuts, P, r0, far=900., margin=.3, mask=None):
    dens = np.zeros(len(P))
    vis_all = np.zeros(len(P), dtype=bool)
    for cid, a, b, fr in cuts:
        vis, dmin = view_weight(P, fr, margin=margin)
        d = np.where(vis, np.clip((r0 / np.maximum(dmin, 1e-3)) ** 2, 0., 1.), 0.)
        d[dmin > far] = 0.
        dens = np.maximum(dens, d)
        vis_all |= vis
    if mask is not None:
        dens = dens * mask
    return dens, vis_all


def view_weight(P, cams, margin=.25):
    vis = np.zeros(len(P), dtype=bool)
    dmin = np.full(len(P), 1e9)
    Ph = np.c_[P, np.ones(len(P))]
    for m, hw, hh, ro in cams:
        q = Ph @ m.T
        z = -q[:, 2]
        ok = z > -1.
        zz = np.maximum(z, 1e-3)
        x = q[:, 0] / zz
        y = q[:, 1] / zz
        inside = ok & (np.abs(x) < hw * (1 + margin)) & (np.abs(y) < hh * (1 + margin))
        d = np.linalg.norm(P - ro, axis=1)
        inside |= d < 3.
        vis |= inside
        dmin = np.where(inside, np.minimum(dmin, d), dmin)
    return vis, dmin


def terrain_mesh(name, height_b, near_box, near_step, far_radius, centre, coll, rings=150, sectors=360,
                 hole=None):
    from mathutils.geometry import delaunay_2d_cdt
    x0, x1, y0, y1 = near_box
    nx = int((x1 - x0) / near_step) + 1
    ny = int((y1 - y0) / near_step) + 1
    gx, gy = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(y0, y1, ny))
    pts = [np.c_[gx.ravel(), gy.ravel()]]
    rmin = .5 * min(x1 - x0, y1 - y0)
    rs = rmin * np.power(far_radius / rmin, np.linspace(0, 1, rings))
    th = np.linspace(0, 2 * np.pi, sectors, endpoint=False)
    R, T = np.meshgrid(rs, th)
    T = T + (np.arange(rings)[None, :] % 2) * (np.pi / sectors)
    px = centre[0] + (R * np.cos(T)).ravel()
    py = centre[1] + (R * np.sin(T)).ravel()
    far = np.c_[px, py]
    pad = near_step * 1.5
    keep = ~((far[:, 0] > x0 - pad) & (far[:, 0] < x1 + pad) & (far[:, 1] > y0 - pad) & (far[:, 1] < y1 + pad))
    pts.append(far[keep])
    P2 = np.vstack(pts)
    vs = [Vector((float(a), float(b))) for a, b in P2]
    out = delaunay_2d_cdt(vs, [], [], 0, 1e-6)
    V2 = np.array([(v.x, v.y) for v in out[0]])
    faces = out[2]
    Z = height_b(V2[:, 0], V2[:, 1])
    me = bpy.data.meshes.new(name)
    nv = len(V2)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", np.c_[V2, Z].astype(np.float32).ravel())
    nf = len(faces)
    me.loops.add(nf * 3)
    me.polygons.add(nf)
    me.loops.foreach_set("vertex_index", np.array(faces, dtype=np.int32).ravel())
    me.polygons.foreach_set("loop_start", np.arange(0, nf * 3, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def set_point_attr(ob, name, values, kind="FLOAT"):
    me = ob.data
    a = me.attributes.get(name) or me.attributes.new(name, kind, "POINT")
    a.data.foreach_set("value", np.asarray(values, dtype=np.float32).ravel())


def verts_np(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)


def _sock(sockets, key):
    if isinstance(key, int):
        return sockets[key]
    for s in sockets:
        if (s.name == key or s.identifier == key) and s.enabled and not s.is_unavailable:
            return s
    for s in sockets:
        if s.name == key or s.identifier == key:
            return s
    raise KeyError(key)


def _setdv(s, v):
    if s.type == "RGBA":
        if isinstance(v, (int, float)):
            v = (v, v, v, 1.)
        elif len(v) == 3:
            v = tuple(v) + (1.,)
    elif s.type == "VECTOR" and isinstance(v, (int, float)):
        v = (v, v, v)
    s.default_value = v


class NB:

    def __init__(self, tree):
        self.t = tree
        self.x = 0

    def n(self, typ, ins=None, **props):
        node = self.t.nodes.new(typ)
        node.location = (self.x, 0)
        self.x += 180
        for k, v in props.items():
            setattr(node, k, v)
        for k, v in (ins or {}).items():
            s = _sock(node.inputs, k)
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, s)
            elif isinstance(v, bpy.types.Node):
                self.t.links.new(v.outputs[0], s)
            else:
                _setdv(s, v)
        return node

    def link(self, a, b):
        self.t.links.new(a if isinstance(a, bpy.types.NodeSocket) else a.outputs[0], b)

    @staticmethod
    def o(node, key=0):
        return _sock(node.outputs, key)

    def math(self, op, a, b=None, c=None, clamp=False):
        ins = {0: a}
        if b is not None:
            ins[1] = b
        if c is not None:
            ins[2] = c
        return self.n("ShaderNodeMath", ins, operation=op, use_clamp=clamp).outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        ins = {0: a}
        if b is not None:
            ins[1] = b
        if scale is not None:
            ins["Scale"] = scale
        node = self.n("ShaderNodeVectorMath", ins, operation=op)
        return node.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else node.outputs["Vector"]

    def mix(self, fac, a, b, dtype="RGBA", blend="MIX", clamp=True):
        node = self.n("ShaderNodeMix", None, data_type=dtype, blend_type=blend, clamp_result=False, clamp_factor=clamp)
        ins = [s for s in node.inputs if s.enabled and not s.is_unavailable]
        for s, v in zip(ins, (fac, a, b)):
            if isinstance(v, (bpy.types.NodeSocket, bpy.types.Node)):
                self.link(v, s)
            else:
                _setdv(s, v)
        return [s for s in node.outputs if s.enabled and not s.is_unavailable][0]

    def maprange(self, v, a, b, c=0., d=1., interp="LINEAR", clamp=True):
        return self.n("ShaderNodeMapRange", {"Value": v, "From Min": a, "From Max": b, "To Min": c, "To Max": d},
                      interpolation_type=interp, clamp=clamp).outputs["Result"]


def new_material(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    return m, NB(nt)


def img(path, colorspace="sRGB"):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def tex_set(nb, folder, res, coord, scale=1., disp_scale=None):
    d = os.path.join(PH, folder)
    files = os.listdir(d)

    def f(tag):
        for fn in files:
            if f"_{tag}_" in fn and res in fn:
                return os.path.join(d, fn)
        return None

    v = nb.vmath("SCALE", coord, scale=scale)
    out = {}
    p = f("diff") or f("diffuse")
    out["color"] = nb.n("ShaderNodeTexImage", {"Vector": v}, image=img(p)).outputs["Color"]
    p = f("rough")
    if p:
        out["rough"] = nb.n("ShaderNodeTexImage", {"Vector": v}, image=img(p, "Non-Color")).outputs["Color"]
    p = f("nor_gl")
    if p:
        t = nb.n("ShaderNodeTexImage", {"Vector": v}, image=img(p, "Non-Color")).outputs["Color"]
        out["normal"] = nb.n("ShaderNodeNormalMap", {"Color": t}).outputs["Normal"]
    p = f("disp")
    if p:
        out["disp"] = nb.n("ShaderNodeTexImage", {"Vector": v}, image=img(p, "Non-Color")).outputs["Color"]
    return out


HDRI = {
    "wasteland_clouds_puresky": ("wasteland_clouds_puresky_8k.hdr", .60010, 7.56),
    "kloppenheim_06_puresky": ("kloppenheim_06_puresky_8k.hdr", .61280, 4.75),
}


def sun_vec_b(v2_sun):
    s = b_of(*v2_sun)
    return s.normalized()


def world_sky(hdri, sun_b, strength=1., cap=24., tint=(1, 1, 1)):
    fn, u, _ = HDRI[hdri]
    w = bpy.data.worlds.new("NAT_sky")
    bpy.context.scene.world = w
    nt = w.node_tree
    nt.nodes.clear()
    nb = NB(nt)
    az_img = -(u - .5) * 2 * math.pi
    az_tgt = math.atan2(sun_b.y, sun_b.x)
    tc = nb.n("ShaderNodeTexCoord")
    mp = nb.n("ShaderNodeMapping", {"Vector": tc.outputs["Generated"], "Rotation": (0, 0, az_img - az_tgt)},
              vector_type="POINT")
    env = nb.n("ShaderNodeTexEnvironment", {"Vector": mp}, image=img(os.path.join(PH, hdri, fn), "Linear Rec.709"))
    sep = nb.n("ShaderNodeSeparateColor", {"Color": env.outputs["Color"]})
    ch = [nb.math("MINIMUM", sep.outputs[i], cap) for i in range(3)]
    comb = nb.n("ShaderNodeCombineColor", {"Red": ch[0], "Green": ch[1], "Blue": ch[2]})
    tinted = nb.mix(1., comb, tint, blend="MULTIPLY")
    bg = nb.n("ShaderNodeBackground", {"Color": tinted, "Strength": strength})
    nb.n("ShaderNodeOutputWorld", {"Surface": bg})
    setp(w.cycles, sampling_method="MANUAL", sample_map_resolution=2048)
    return w


def add_sun(sun_b, strength, color, coll, angle_deg=.53, name="SUN"):
    ld = bpy.data.lights.new(name, "SUN")
    ld.energy = strength
    ld.color = color
    ld.angle = math.radians(angle_deg)
    ob = bpy.data.objects.new(name, ld)
    ob.rotation_euler = Vector((0, 0, 1)).rotation_difference(sun_b).to_euler()
    coll.objects.link(ob)
    return ob


def add_haze(centre, coll, radius=2500., top=700., density=1.2e-4, falloff=380., aniso=.62, color=(.86, .9, 1.)):
    me = bpy.data.meshes.new("NAT_haze")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("NAT_haze", me)
    ob.location = (centre[0], centre[1], (top - 300.) / 2)
    ob.scale = (2 * radius, 2 * radius, top + 300.)
    coll.objects.link(ob)
    m, nb = new_material("NAT_haze")
    vol = nb.n("ShaderNodeVolumePrincipled", {"Color": color, "Density": density, "Anisotropy": aniso})
    nb.n("ShaderNodeOutputMaterial", {"Volume": vol.outputs[0]})
    setp(m.cycles, volume_sampling="MULTIPLE_IMPORTANCE")
    me.materials.append(m)
    ob.visible_shadow = False
    no_blur(ob)
    return ob


def add_gobo(name, coll, size, height, mask_builder):
    me = bpy.data.meshes.new(name)
    h = size / 2
    me.from_pydata([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, me)
    ob.location = (0, 0, height)
    coll.objects.link(ob)
    m, nb = new_material(name)
    tc = nb.n("ShaderNodeTexCoord")
    cov = mask_builder(nb, tc.outputs["Object"])
    tr = nb.n("ShaderNodeBsdfTransparent")
    df = nb.n("ShaderNodeBsdfDiffuse", {"Color": (0, 0, 0)})
    mx = nb.n("ShaderNodeMixShader", {0: cov, 1: tr.outputs[0], 2: df.outputs[0]})
    nb.n("ShaderNodeOutputMaterial", {"Surface": mx})
    me.materials.append(m)
    for attr in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
        setattr(ob, attr, False)
    ob.visible_shadow = True
    return ob


def cloud_cover(nb, xy, scale_m, cover, seed=0., soft=.18, offset=None):
    v = nb.vmath("SCALE", xy, scale=1. / scale_m)
    if offset is not None:
        v = nb.vmath("ADD", v, offset)
    n = nb.n("ShaderNodeTexNoise", {"Vector": v, "W": seed, "Scale": 1., "Detail": 7., "Roughness": .58,
                                    "Distortion": .25}, noise_dimensions="4D").outputs["Fac"]
    th = 1. - cover
    return nb.maprange(n, th - soft * .5, th + soft, 0., 1., interp="SMOOTHSTEP")


def _mesh_from(name, V, F, attrs=None, mat_idx=None, mats=None, uv=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(f) for f in F])
    if uv is not None:
        lay = me.uv_layers.new(name="UVMap")
        loops = np.empty(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", loops)
        lay.data.foreach_set("uv", np.asarray(uv, dtype=np.float32)[loops].ravel())
    for k, vals in (attrs or {}).items():
        a = me.attributes.new(k, "FLOAT", "POINT")
        a.data.foreach_set("value", np.asarray(vals, dtype=np.float32))
    for m in mats or []:
        me.materials.append(m)
    if mat_idx is not None:
        me.polygons.foreach_set("material_index", np.asarray(mat_idx, dtype=np.int32))
    me.shade_smooth()
    return me


class MeshAcc:
    def __init__(self):
        self.V, self.F, self.h, self.uv, self.mi = [], [], [], [], []

    def add(self, V, F, h, uv, mi):
        o = len(self.V)
        self.V += list(V)
        self.F += [[i + o for i in f] for f in F]
        self.h += list(h)
        self.uv += list(uv)
        self.mi += [mi] * len(F)

    def mesh(self, name, mats):
        return _mesh_from(name, self.V, self.F, {"h01": self.h}, self.mi, mats, self.uv)


def _strip(acc, base, H, W, az, lean, curl, twist, rng, segs=8, fold=.3, mi=0, taper=1.4, tipw=0., hoff=0.):
    dirh = np.array([math.cos(az), math.sin(az), 0.])
    side0 = np.array([-dirh[1], dirh[0], 0.])
    p = np.array(base, dtype=float)
    V, F, h, uv = [], [], [], []
    for i in range(segs + 1):
        t = i / segs
        phi = lean + curl * t * t
        tang = math.sin(phi) * dirh + math.cos(phi) * np.array([0, 0, 1.])
        tw = twist * t
        side = math.cos(tw) * side0 + math.sin(tw) * np.cross(tang, side0)
        nrm = np.cross(side, tang)
        w = W * max(1 - t ** taper, 0.) + tipw * t
        if i == segs and tipw <= 0:
            V.append(p.copy())
            h.append(hoff + (1 - hoff) * t)
            uv.append((.5, t))
        else:
            V += [p - side * w * .5, p + nrm * w * fold, p + side * w * .5]
            h += [hoff + (1 - hoff) * t] * 3
            uv += [(0, t), (.5, t), (1, t)]
        if i < segs:
            p = p + tang * H / segs
    for i in range(segs):
        a = 3 * i
        if i == segs - 1 and tipw <= 0:
            tip = 3 * segs
            F += [[a, a + 1, tip], [a + 1, a + 2, tip]]
        else:
            F += [[a, a + 1, a + 4, a + 3], [a + 1, a + 2, a + 5, a + 4]]
    acc.add(V, F, h, uv, mi)
    return p


def _tube(acc, pts, r0, r1, sides=4, mi=0, h0=0., h1=1.):
    pts = [np.array(q, dtype=float) for q in pts]
    n = len(pts)
    V, F, h, uv = [], [], [], []
    for i, q in enumerate(pts):
        t = i / (n - 1)
        tang = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        tang /= np.linalg.norm(tang) + 1e-9
        a = np.cross(tang, [1, 0, 0]) if abs(tang[0]) < .9 else np.cross(tang, [0, 1, 0])
        a /= np.linalg.norm(a)
        b = np.cross(tang, a)
        r = r0 + (r1 - r0) * t
        for k in range(sides):
            ang = 2 * math.pi * k / sides
            V.append(q + r * (math.cos(ang) * a + math.sin(ang) * b))
            h.append(h0 + (h1 - h0) * t)
            uv.append((k / sides, t))
    for i in range(n - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            F.append([a, b, b + sides, a + sides])
    acc.add(V, F, h, uv, mi)


def _ellipsoid(acc, c, axis, length, radius, mi, h, rings=5, sides=6, rng=None, rough=0.):
    axis = np.array(axis, dtype=float)
    axis /= np.linalg.norm(axis)
    a = np.cross(axis, [1, 0, 0]) if abs(axis[0]) < .9 else np.cross(axis, [0, 1, 0])
    a /= np.linalg.norm(a)
    b = np.cross(axis, a)
    V, F, hh, uv = [], [], [], []
    V.append(np.array(c) - axis * length * .5)
    hh.append(h)
    uv.append((.5, 0))
    for i in range(1, rings):
        t = i / rings
        z = -math.cos(math.pi * t)
        rr = radius * math.sin(math.pi * t)
        for k in range(sides):
            ang = 2 * math.pi * k / sides
            jit = 1 + (rng.uniform(-rough, rough) if rng is not None and rough else 0)
            V.append(np.array(c) + axis * z * length * .5 + rr * jit * (math.cos(ang) * a + math.sin(ang) * b))
            hh.append(h)
            uv.append((k / sides, t))
    V.append(np.array(c) + axis * length * .5)
    hh.append(h)
    uv.append((.5, 1))
    top = len(V) - 1
    for k in range(sides):
        F.append([0, 1 + (k + 1) % sides, 1 + k])
    for i in range(rings - 2):
        for k in range(sides):
            a0 = 1 + i * sides + k
            a1 = 1 + i * sides + (k + 1) % sides
            F.append([a0, a1, a1 + sides, a0 + sides])
    base = 1 + (rings - 2) * sides
    for k in range(sides):
        F.append([base + k, base + (k + 1) % sides, top])
    acc.add(V, F, hh, uv, mi)


def _stem_pts(rng, H, lean, az, segs=8):
    dirh = np.array([math.cos(az), math.sin(az), 0.])
    p = np.array([rng.uniform(-.02, .02), rng.uniform(-.02, .02), 0.])
    pts = [p.copy()]
    curl = rng.uniform(.05, .35)
    for i in range(segs):
        t = (i + 1) / segs
        phi = lean + curl * t * t
        p = p + (math.sin(phi) * dirh + math.cos(phi) * np.array([0, 0, 1.])) * H / segs
        pts.append(p.copy())
    return pts


def build_meadow_kit(coll):
    mats = meadow_materials()
    rng = np.random.default_rng(7)
    out = {}
    grass = collection("NAT_Grass", coll)
    for v in range(14):
        acc = MeshAcc()
        nbl = int(rng.integers(9, 22))
        Hc = rng.uniform(.38, .95)
        for j in range(nbl):
            r = rng.uniform(0, .05) ** .8
            a = rng.uniform(0, 2 * math.pi)
            base = (r * math.cos(a), r * math.sin(a), 0.)
            H = Hc * rng.uniform(.45, 1.)
            W = rng.uniform(.003, .0075)
            lean = rng.uniform(.03, .45) * (1.3 if H < Hc * .6 else 1.)
            _strip(acc, base, H, W, a + rng.normal(0, .5), lean, rng.uniform(.1, 1.3) * (H / .9), rng.uniform(-.8, .8),
                   rng, segs=9, mi=0)
        for j in range(int(rng.integers(1, 5))):
            a = rng.uniform(0, 2 * math.pi)
            _strip(acc, (0, 0, 0), rng.uniform(.12, .35), rng.uniform(.003, .006), a, rng.uniform(.6, 1.2), 1.2, .5,
                   rng, segs=6, mi=1)
        ob = bpy.data.objects.new(f"NAT_grass_{v:02d}", acc.mesh(f"NAT_grass_{v:02d}", [mats["blade"], mats["dry"]]))
        grass.objects.link(ob)
    out["grass"] = grass

    seeds = collection("NAT_Seeds", coll)
    kinds = ["timothy"] * 3 + ["bent"] * 4 + ["brome"] * 3 + ["foxtail"] * 2
    for v, kind in enumerate(kinds):
        acc = MeshAcc()
        nst = int(rng.integers(1, 4))
        for s in range(nst):
            H = rng.uniform(.65, 1.05)
            az = rng.uniform(0, 2 * math.pi)
            pts = _stem_pts(rng, H, rng.uniform(.02, .2), az)
            _tube(acc, pts, .0014, .0008, 4, mi=0, h0=0., h1=.85)
            for k in range(2):
                q = pts[2 + 2 * k]
                _strip(acc, q, rng.uniform(.12, .22), .004, rng.uniform(0, 6.28), .7, .9, .3, rng, segs=6, mi=0,
                       hoff=.25 + .2 * k)
            top = pts[-1]
            axis = pts[-1] - pts[-2]
            axis /= np.linalg.norm(axis)
            if kind == "timothy":
                L = rng.uniform(.06, .11)
                c = top + axis * L * .5
                for k in range(26):
                    t = k / 25
                    for m in range(5):
                        ang = 2 * math.pi * (m / 5 + t * 1.7)
                        sp = c + axis * (t - .5) * L
                        perp = np.cross(axis, [0, 0, 1.]) + 1e-6
                        perp /= np.linalg.norm(perp)
                        b2 = np.cross(axis, perp)
                        rr = .0035 * math.sin(math.pi * min(t * 1.1 + .05, 1.))
                        _ellipsoid(acc, sp + rr * (math.cos(ang) * perp + math.sin(ang) * b2), axis, .0032, .0011, 2,
                                   .9 + .1 * t, rings=3, sides=4)
            elif kind == "foxtail":
                L = rng.uniform(.05, .08)
                c0 = top
                for k in range(40):
                    t = k / 39
                    sp = c0 + axis * t * L + np.array([0, 0, -1.]) * (t * t) * .02
                    for m in range(3):
                        ang = 2 * math.pi * (m / 3 + t * 3.1)
                        d = np.array([math.cos(ang), math.sin(ang), .6])
                        _tube(acc, [sp, sp + d * .012], .0004, .0001, 3, mi=3, h0=.95, h1=1.)
                    _ellipsoid(acc, sp, axis, .004, .0018, 2, .95, rings=3, sides=4)
            elif kind == "bent":
                for wv in range(6):
                    t = wv / 6
                    node = top - axis * (.16 * (1 - t))
                    for b in range(int(rng.integers(3, 6))):
                        ang = rng.uniform(0, 2 * math.pi)
                        out_d = np.array([math.cos(ang), math.sin(ang), 0.])
                        up = rng.uniform(.4, 1.1)
                        L = .07 * (1 - .6 * t) * rng.uniform(.6, 1.2)
                        d = out_d * math.sin(up) + axis * math.cos(up)
                        e = node + d * L
                        mid = node + d * L * .5 + np.array([0, 0, -.006])
                        _tube(acc, [node, mid, e], .0003, .00018, 3, mi=0, h0=.8, h1=.92)
                        for k in range(int(rng.integers(3, 7))):
                            tt = rng.uniform(.35, 1.)
                            q = node + d * L * tt + np.array([0, 0, -.006 * math.sin(math.pi * tt)])
                            _ellipsoid(acc, q, d + rng.normal(0, .3, 3), .0028, .0008, 2, .97, rings=3, sides=4)
            elif kind == "brome":
                for k in range(int(rng.integers(5, 10))):
                    ang = rng.uniform(0, 2 * math.pi)
                    t = k / 9
                    node = top - axis * .05 * t
                    out_d = np.array([math.cos(ang), math.sin(ang), 0.])
                    L = rng.uniform(.03, .06)
                    p1 = node + out_d * L * .6 + np.array([0, 0, .01])
                    p2 = node + out_d * L + np.array([0, 0, -.015])
                    _tube(acc, [node, p1, p2], .00035, .00025, 3, mi=0, h0=.85, h1=.92)
                    ax2 = p2 - p1
                    ax2 = ax2 / np.linalg.norm(ax2) + np.array([0, 0, -.8])
                    Ls = rng.uniform(.016, .024)
                    _ellipsoid(acc, p2 + ax2 / np.linalg.norm(ax2) * Ls * .5, ax2, Ls, .0028, 2, .97, rings=6, sides=5)
                    _tube(acc, [p2, p2 + ax2 / np.linalg.norm(ax2) * (Ls + .012)], .00015, .00005, 3, mi=3, h0=1, h1=1)
        ob = bpy.data.objects.new(f"NAT_seed_{kind}_{v:02d}",
                                  acc.mesh(f"NAT_seed_{kind}_{v:02d}", [mats["stem"], mats["dry"], mats["seed"], mats["awn"]]))
        seeds.objects.link(ob)
    out["seeds"] = seeds

    flowers = collection("NAT_Flowers", coll)
    fkinds = ["daisy"] * 4 + ["buttercup"] * 3 + ["clover"] * 2 + ["yarrow"] * 2 + ["knapweed"] * 2
    for v, kind in enumerate(fkinds):
        acc = MeshAcc()
        H = {"daisy": rng.uniform(.4, .7), "buttercup": rng.uniform(.35, .6), "clover": rng.uniform(.15, .3),
             "yarrow": rng.uniform(.4, .65), "knapweed": rng.uniform(.45, .75)}[kind]
        az = rng.uniform(0, 2 * math.pi)
        pts = _stem_pts(rng, H, rng.uniform(.02, .15), az)
        _tube(acc, pts, .0018, .0011, 5, mi=0, h0=0, h1=.85)
        for k in range(3):
            q = pts[1 + k * 2]
            _strip(acc, q, rng.uniform(.05, .12), rng.uniform(.008, .016), rng.uniform(0, 6.28), .9, .6, .2, rng,
                   segs=5, mi=0, hoff=.2)
        top = pts[-1]
        axis = (pts[-1] - pts[-2])
        axis /= np.linalg.norm(axis)
        face = axis + np.array([math.cos(az), math.sin(az), 0.]) * .5
        face /= np.linalg.norm(face)
        a = np.cross(face, [1, 0, 0])
        a /= np.linalg.norm(a)
        b = np.cross(face, a)
        if kind == "daisy":
            _ellipsoid(acc, top + face * .003, face, .006, .0075, 2, 1., rings=4, sides=12)
            n = int(rng.integers(18, 26))
            for k in range(n):
                ang = 2 * math.pi * k / n + rng.normal(0, .05)
                d = math.cos(ang) * a + math.sin(ang) * b
                droop = rng.uniform(-.25, .15)
                L = rng.uniform(.013, .018)
                pts2 = [top + d * .006, top + d * (.006 + L * .5) + face * droop * L * .3,
                        top + d * (.006 + L) + face * droop * L]
                acc_V = []
                V, F, hh, uv = [], [], [], []
                for i, q in enumerate(pts2):
                    w = .0028 * (1. if i < 2 else .7)
                    side = np.cross(face, d)
                    V += [q - side * w * .5, q + side * w * .5]
                    hh += [1, 1]
                    uv += [(0, i / 2), (1, i / 2)]
                F = [[0, 1, 3, 2], [2, 3, 5, 4]]
                acc.add(V, F, hh, uv, 1)
        elif kind == "buttercup":
            _ellipsoid(acc, top + face * .002, face, .004, .003, 4, 1., rings=3, sides=8)
            for k in range(5):
                ang = 2 * math.pi * k / 5
                d = math.cos(ang) * a + math.sin(ang) * b
                V, F, hh, uv = [], [], [], []
                for i in range(4):
                    t = i / 3
                    q = top + d * (.002 + .009 * t) + face * (.006 * t * t + .001)
                    side = np.cross(face, d)
                    w = .0085 * math.sin(math.pi * (.15 + .7 * t))
                    V += [q - side * w * .5, q + side * w * .5]
                    hh += [1, 1]
                    uv += [(0, t), (1, t)]
                F = [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(3)]
                acc.add(V, F, hh, uv, 3)
        elif kind == "clover":
            for k in range(60):
                d = rng.normal(0, 1, 3)
                d[2] = abs(d[2]) * .6 + .2
                d /= np.linalg.norm(d)
                q = top + face * .008 + d * .005
                _tube(acc, [q, q + d * .009], .0011, .0006, 4, mi=5, h0=1, h1=1)
            for k in range(3):
                ang = 2 * math.pi * k / 3
                _ellipsoid(acc, pts[-3] + np.array([math.cos(ang), math.sin(ang), 0.]) * .012, [0, 0, 1], .002, .011,
                           0, .7, rings=3, sides=8)
        elif kind == "yarrow":
            for k in range(int(rng.integers(14, 24))):
                r = .022 * math.sqrt(rng.uniform())
                ang = rng.uniform(0, 2 * math.pi)
                q = top + face * .004 + r * (math.cos(ang) * a + math.sin(ang) * b)
                _tube(acc, [top - axis * .02, q], .0005, .0004, 3, mi=0, h0=.9, h1=.95)
                _ellipsoid(acc, q + face * .0015, face, .002, .0024, 1, 1., rings=3, sides=6)
        elif kind == "knapweed":
            _ellipsoid(acc, top, axis, .014, .0065, 0, .95, rings=5, sides=8, rng=rng, rough=.12)
            for k in range(36):
                d = rng.normal(0, 1, 3)
                d = d + axis * 1.6
                d /= np.linalg.norm(d)
                q = top + axis * .004
                _tube(acc, [q, q + d * rng.uniform(.008, .013)], .0007, .0002, 3, mi=6, h0=1, h1=1)
        ob = bpy.data.objects.new(f"NAT_flower_{kind}_{v:02d}", acc.mesh(
            f"NAT_flower_{kind}_{v:02d}",
            [mats["stem"], mats["petal_white"], mats["disc"], mats["petal_yellow"], mats["disc"], mats["clover"],
             mats["knapweed"]]))
        flowers.objects.link(ob)
    out["flowers"] = flowers
    for c in out.values():
        c.hide_render = False
    return out


def meadow_materials():
    if bpy.data.materials.get("NAT_blade"):
        return {k: bpy.data.materials[f"NAT_{k}"] for k in
                ("blade", "dry", "stem", "seed", "awn", "petal_white", "petal_yellow", "disc", "clover", "knapweed")}
    mats = {}

    def plant(name, base_lo, base_hi, tip, rough=.5, trans=.38, spec=.35, sheen=0., tip_pow=2.5):
        m, nb = new_material(f"NAT_{name}")
        h = nb.n("ShaderNodeAttribute", attribute_name="h01", attribute_type="GEOMETRY").outputs["Fac"]
        rnd = nb.n("ShaderNodeAttribute", attribute_name="nat_rand", attribute_type="INSTANCER").outputs["Fac"]
        dry = nb.n("ShaderNodeAttribute", attribute_name="nat_dry", attribute_type="INSTANCER").outputs["Fac"]
        c = nb.mix(rnd, base_lo, base_hi)
        tipk = nb.math("MULTIPLY", nb.math("POWER", h, tip_pow), nb.math("ADD", nb.math("MULTIPLY", dry, .8), .2), clamp=True)
        c = nb.mix(tipk, c, tip)
        c = nb.mix(nb.maprange(h, 0., .25, 1., 0.), c, nb.mix(.5, c, (0.02, .03, .01), blend="MULTIPLY"))
        p = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": c, "Roughness": rough, "Specular IOR Level": spec,
                                              "Sheen Weight": sheen, "Sheen Roughness": .4})
        tc = nb.mix(1., c, (1.25, 1.3, .7), blend="MULTIPLY")
        t = nb.n("ShaderNodeBsdfTranslucent", {"Color": tc})
        sh = nb.n("ShaderNodeMixShader", {0: trans, 1: p.outputs[0], 2: t.outputs[0]})
        nb.n("ShaderNodeOutputMaterial", {"Surface": sh})
        mats[name] = m
        return m

    plant("blade", (.045, .11, .018), (.11, .17, .03), (.42, .36, .16))
    plant("dry", (.25, .2, .1), (.38, .31, .16), (.48, .4, .22), rough=.7, trans=.3)
    plant("stem", (.07, .13, .03), (.15, .19, .05), (.5, .42, .2), tip_pow=3.)
    plant("seed", (.32, .22, .16), (.45, .36, .2), (.6, .48, .26), rough=.55, trans=.45, sheen=.6)
    plant("awn", (.5, .42, .25), (.6, .5, .3), (.7, .6, .35), rough=.5, trans=.55)
    plant("petal_white", (.78, .78, .74), (.88, .87, .82), (.9, .9, .86), rough=.45, trans=.5, sheen=.3)
    plant("petal_yellow", (.85, .62, .03), (.92, .72, .05), (.95, .75, .08), rough=.12, trans=.35, spec=.8)
    plant("disc", (.7, .45, .02), (.82, .55, .04), (.85, .6, .05), rough=.6, trans=.15)
    plant("clover", (.55, .16, .3), (.68, .25, .42), (.75, .4, .5), rough=.55, trans=.4, sheen=.4)
    plant("knapweed", (.42, .14, .45), (.55, .2, .55), (.6, .3, .6), rough=.55, trans=.4, sheen=.3)
    return mats


def append_objects(blend, names=None, prefix=None, link=False):
    with bpy.data.libraries.load(blend, link=link, relative=True) as (src, dst):
        sel = [n for n in src.objects if (names and n in names) or (prefix and n.startswith(prefix))]
        dst.objects = sel
    return [o for o in dst.objects if o is not None]


def ph_blend(asset, prefer=("2k", "4k", "1k")):
    d = os.path.join(PH, asset)
    fs = [fn for fn in os.listdir(d) if fn.endswith(".blend")]
    for r in prefer:
        for fn in fs:
            if fn.endswith(f"_{r}.blend"):
                return os.path.join(d, fn)
    raise FileNotFoundError(d)


def ph_understory(coll):
    under = collection("NAT_Under", coll)
    picks = [("grass_medium_02", ["grass_medium_02_a", "grass_medium_02_b", "grass_medium_02_c", "grass_medium_02_d",
                                  "grass_medium_02_e"]),
             ("grass_medium_01", ["grass_medium_01_mid_a_LOD0", "grass_medium_01_mid_b_LOD0", "grass_medium_01_tall_a_LOD0",
                                  "grass_medium_01_tall_b_LOD0", "grass_medium_01_large_a_LOD0"]),
             ("shrub_03", ["shrub_03_a_LOD0", "shrub_03_b_LOD0", "shrub_03_c_LOD0"]),
             ("celandine_01", ["celandine_01_a_LOD0", "celandine_01_c_LOD0", "celandine_01_d_LOD0"]),
             ("dandelion_01", ["dandelion_01_a_LOD0", "dandelion_01_b_LOD0", "dandelion_01_c_LOD0"]),
             ("periwinkle_plant", ["periwinkle_plant_01_LOD0", "periwinkle_plant_03_LOD0"])]
    for asset, names in picks:
        for o in append_objects(ph_blend(asset), names=names, link=True):
            under.objects.link(o)
    return under


def wind_rotate(nb, inst, t, wind, strength, speed, r1):
    ipos = nb.n("GeometryNodeInputPosition").outputs[0]
    adv = nb.vmath("SUBTRACT", ipos, nb.vmath("SCALE", wind, scale=nb.math("MULTIPLY", t, speed)))
    gust = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", adv, scale=.045), "W": nb.math("MULTIPLY", t, .07),
                                       "Scale": 1., "Detail": 2., "Roughness": .5}, noise_dimensions="4D").outputs["Fac"]
    gust = nb.maprange(gust, .3, .72, 0., 1., interp="SMOOTHSTEP")
    rr = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 50., "ID": nb.n("GeometryNodeInputIndex").outputs[0],
                                          "Seed": 5}, data_type="FLOAT").outputs[0]
    flutter = nb.math("SINE", nb.math("ADD", nb.math("MULTIPLY", t, nb.maprange(r1, 0., 1., 5., 9.)), rr))
    ang = nb.math("ADD", nb.math("MULTIPLY", gust, .34),
                  nb.math("ADD", .06, nb.math("MULTIPLY", flutter, nb.math("ADD", .025, nb.math("MULTIPLY", gust, .05)))))
    ang = nb.math("MULTIPLY", ang, strength)
    axis = nb.vmath("CROSS_PRODUCT", (0, 0, 1), wind)
    wrot = nb.n("FunctionNodeAxisAngleToRotation", {"Axis": axis, "Angle": ang}).outputs[0]
    return nb.n("GeometryNodeRotateInstances", {"Instances": inst, "Rotation": wrot, "Pivot Point": ipos,
                                                "Local Space": False}).outputs[0]


def meadow_nodes(name="NAT_Meadow", static=False):
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Grass", in_out="INPUT", socket_type="NodeSocketCollection")
    it.new_socket("Seeds", in_out="INPUT", socket_type="NodeSocketCollection")
    it.new_socket("Flowers", in_out="INPUT", socket_type="NodeSocketCollection")
    it.new_socket("Under", in_out="INPUT", socket_type="NodeSocketCollection")
    sk = it.new_socket("Density Attribute", in_out="INPUT", socket_type="NodeSocketString")
    sk.default_value = "dens"
    sk = it.new_socket("Include Ground", in_out="INPUT", socket_type="NodeSocketBool")
    sk.default_value = True
    for nm, dv in (("Grass Density", 260.), ("Seed Density", 26.), ("Flower Density", 5.), ("Under Density", 40.),
                   ("Wind Strength", 1.), ("Wind Speed", 4.), ("Collider Radius", .32), ("Seed", 0.),
                   ("LOD Max Scale", 2.2), ("Crush Amount", 1.)):
        sk = it.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        sk.default_value = dv
    sk = it.new_socket("Wind Direction", in_out="INPUT", socket_type="NodeSocketVector")
    sk.default_value = (.94, -.34, 0.)
    it.new_socket("Collider", in_out="INPUT", socket_type="NodeSocketObject")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = NB(ng)
    gi = nb.n("NodeGroupInput")
    go = nb.n("NodeGroupOutput")
    G = gi.outputs
    wind = nb.vmath("NORMALIZE", G["Wind Direction"])
    if not static:
        t = nb.n("GeometryNodeInputSceneTime").outputs["Seconds"]
        collider = nb.n("GeometryNodeObjectInfo", {"Object": G["Collider"]}, transform_space="RELATIVE")

    def attr(nm):
        return nb.n("GeometryNodeInputNamedAttribute", {"Name": nm}, data_type="FLOAT").outputs["Attribute"]

    def layer(coll_sock, dens_sock, seed_off, hmode):
        dens = attr(G["Density Attribute"])
        dfac = nb.math("MULTIPLY", dens, attr("flow")) if hmode == "flower" else dens
        dist = nb.n("GeometryNodeDistributePointsOnFaces",
                    {"Mesh": G["Geometry"], "Density": nb.math("MULTIPLY", dfac, dens_sock),
                     "Seed": nb.n("FunctionNodeFloatToInt", {0: nb.math("ADD", G["Seed"], seed_off)}).outputs[0]},
                    distribute_method="RANDOM")
        pts = dist.outputs["Points"]
        idx = nb.n("GeometryNodeInputIndex").outputs[0]
        r1 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 1., "ID": idx, "Seed": 11 + seed_off},
                  data_type="FLOAT").outputs[0]
        r2 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 6.2832, "ID": idx, "Seed": 23 + seed_off},
                  data_type="FLOAT").outputs[0]
        rint = nb.n("FunctionNodeRandomValue", {"Min": 0, "Max": 9999, "ID": idx, "Seed": 31 + seed_off},
                    data_type="INT").outputs[0]
        gk = attr("gk")
        lodk = nb.math("MINIMUM", nb.math("POWER", nb.math("MAXIMUM", dens, .0005), -.3), G["LOD Max Scale"])
        if hmode == "grass":
            hs = nb.math("MULTIPLY", nb.math("DIVIDE", gk, .62), nb.maprange(r1, 0., 1., .75, 1.2))
        elif hmode == "seed":
            hs = nb.math("MULTIPLY", nb.math("DIVIDE", gk, .62), nb.maprange(r1, 0., 1., .85, 1.15))
            hs = nb.math("MAXIMUM", hs, .45)
        elif hmode == "flower":
            hs = nb.math("MAXIMUM", nb.math("MULTIPLY", nb.math("DIVIDE", gk, .62), nb.maprange(r1, 0., 1., .7, 1.1)), .5)
        else:
            hs = nb.maprange(r1, 0., 1., .8, 1.5)
        crush = nb.math("MULTIPLY", attr("crush"), G["Crush Amount"])
        if not static:
            dt = nb.math("SUBTRACT", t, attr("tpass"))
            down = nb.maprange(dt, -.06, .12, 0., 1., interp="SMOOTHSTEP")
            spring = nb.math("ADD", .5, nb.math("MULTIPLY", .5, nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("MAXIMUM", dt, 0.), -.9))))
            trail = nb.math("MULTIPLY", nb.math("MULTIPLY", attr("trailw"), down), nb.math("MULTIPLY", spring, .75))
            crush = nb.math("MAXIMUM", crush, trail)
        hs = nb.math("MULTIPLY", hs, nb.math("SUBTRACT", 1., nb.math("MULTIPLY", crush, .55)))
        sxy = nb.math("MULTIPLY", lodk, nb.maprange(r1, 0., 1., .85, 1.2))
        scale = nb.n("ShaderNodeCombineXYZ", {"X": sxy, "Y": sxy, "Z": hs}).outputs[0]
        keep = nb.n("FunctionNodeCompare", {"A": hs, "B": .08}, data_type="FLOAT", operation="GREATER_THAN").outputs[0]
        rot = nb.n("ShaderNodeCombineXYZ", {"Z": r2}).outputs[0]
        ci = nb.n("GeometryNodeCollectionInfo", {"Collection": coll_sock, "Separate Children": True, "Reset Children": True},
                  transform_space="ORIGINAL")
        inst = nb.n("GeometryNodeInstanceOnPoints",
                    {"Points": pts, "Selection": keep, "Instance": ci.outputs[0], "Pick Instance": True,
                     "Instance Index": rint, "Rotation": rot, "Scale": scale}).outputs[0]
        inst = nb.n("GeometryNodeStoreNamedAttribute", {"Geometry": inst, "Name": "nat_rand", "Value": r1},
                    data_type="FLOAT", domain="INSTANCE").outputs[0]
        pos = nb.n("GeometryNodeInputPosition").outputs[0]
        drynoise = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", pos, scale=.09), "Scale": 1., "Detail": 3.},
                        noise_dimensions="3D").outputs["Fac"]
        inst = nb.n("GeometryNodeStoreNamedAttribute",
                    {"Geometry": inst, "Name": "nat_dry", "Value": nb.maprange(drynoise, .38, .68)},
                    data_type="FLOAT", domain="INSTANCE").outputs[0]
        ipos = nb.n("GeometryNodeInputPosition").outputs[0]
        if not static:
            inst = wind_rotate(nb, inst, t, wind, G["Wind Strength"], G["Wind Speed"], r1)
        else:
            mrot = nb.n("FunctionNodeAxisAngleToRotation", {"Axis": nb.vmath("CROSS_PRODUCT", (0, 0, 1), wind),
                                                            "Angle": nb.math("MULTIPLY", G["Wind Strength"], .09)}).outputs[0]
            inst = nb.n("GeometryNodeRotateInstances", {"Instances": inst, "Rotation": mrot, "Pivot Point": ipos,
                                                        "Local Space": False}).outputs[0]
        cdir = nb.n("ShaderNodeCombineXYZ", {"X": nb.math("COSINE", nb.math("MULTIPLY", r2, .25)),
                                             "Y": nb.math("SINE", nb.math("MULTIPLY", r2, .25))}).outputs[0]
        crot = nb.n("FunctionNodeAxisAngleToRotation",
                    {"Axis": nb.vmath("CROSS_PRODUCT", (0, 0, 1), cdir), "Angle": nb.math("MULTIPLY", crush, 1.15)}).outputs[0]
        inst = nb.n("GeometryNodeRotateInstances", {"Instances": inst, "Rotation": crot, "Pivot Point": ipos, "Local Space": False}).outputs[0]
        if not static:
            prox = nb.n("GeometryNodeProximity", {"Target": collider.outputs["Geometry"], "Source Position": pos},
                        target_element="FACES")
            away = nb.vmath("NORMALIZE", nb.vmath("MULTIPLY", nb.vmath("SUBTRACT", pos, prox.outputs["Position"]), (1., 1., 0.)))
            push = nb.math("MULTIPLY", nb.maprange(prox.outputs["Distance"], 0., G["Collider Radius"], 1., 0.,
                                                   interp="SMOOTHSTEP"), prox.outputs["Is Valid"])
            prot = nb.n("FunctionNodeAxisAngleToRotation",
                        {"Axis": nb.vmath("CROSS_PRODUCT", (0, 0, 1), away), "Angle": push}).outputs[0]
            inst = nb.n("GeometryNodeRotateInstances", {"Instances": inst, "Rotation": prot, "Pivot Point": ipos, "Local Space": False}).outputs[0]
        return inst

    parts = [layer(G["Grass"], G["Grass Density"], 0, "grass"),
             layer(G["Seeds"], G["Seed Density"], 100, "seed"),
             layer(G["Flowers"], G["Flower Density"], 200, "flower"),
             layer(G["Under"], G["Under Density"], 300, "under")]
    join = nb.n("GeometryNodeJoinGeometry")
    for p in reversed(parts):
        nb.link(p, join.inputs[0])
    ground = nb.n("GeometryNodeSwitch", {"Switch": G["Include Ground"], "True": G["Geometry"]}, input_type="GEOMETRY")
    nb.link(ground.outputs[0], join.inputs[0])
    nb.link(join.outputs[0], go.inputs[0])
    return ng


def sway_nodes(name="NAT_Sway"):
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Source", in_out="INPUT", socket_type="NodeSocketObject")
    for nm, dv in (("Wind Strength", 1.), ("Wind Speed", 4.)):
        sk = it.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        sk.default_value = dv
    sk = it.new_socket("Wind Direction", in_out="INPUT", socket_type="NodeSocketVector")
    sk.default_value = (.94, -.34, 0.)
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = NB(ng)
    G = nb.n("NodeGroupInput").outputs
    go = nb.n("NodeGroupOutput")
    t = nb.n("GeometryNodeInputSceneTime").outputs["Seconds"]
    src = nb.n("GeometryNodeObjectInfo", {"Object": G["Source"]}, transform_space="RELATIVE").outputs["Geometry"]
    r1 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 1., "ID": nb.n("GeometryNodeInputIndex").outputs[0],
                                          "Seed": 11}, data_type="FLOAT").outputs[0]
    inst = wind_rotate(nb, src, t, nb.vmath("NORMALIZE", G["Wind Direction"]),
                       nb.math("MULTIPLY", G["Wind Strength"], .75), G["Wind Speed"], r1)
    nb.link(inst, go.inputs[0])
    return ng


def mod_input(mod, name):
    ident = {s.name: s.identifier for s in mod.node_group.interface.items_tree
             if getattr(s, "in_out", "") == "INPUT"}[name]
    return getattr(mod.properties.inputs, ident)


def set_inputs(mod, **params):
    for k, v in params.items():
        mod_input(mod, k.replace("_", " ")).value = v


def add_meadow(terrain, kit, under, collider=None, static=False, name="NAT_Meadow", **params):
    mod = terrain.modifiers.new(name, "NODES")
    mod.show_viewport = False
    mod.node_group = meadow_nodes("NAT_MeadowStatic" if static else "NAT_Meadow", static=static)
    set_inputs(mod, Grass=kit["grass"], Seeds=kit["seeds"], Flowers=kit["flowers"], Under=under)
    if collider is not None and not static:
        mod_input(mod, "Collider").value = collider
    set_inputs(mod, **params)
    return mod


def no_blur(ob):
    setp(ob.cycles, use_motion_blur=False, use_deform_motion=False)


def mesh_subset(src, name, face_mask, coll, attrs=None):
    me = src.data
    nf = len(me.polygons)
    ls = np.empty(nf, dtype=np.int32)
    lt = np.empty(nf, dtype=np.int32)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    lv = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", lv)
    sel = np.nonzero(face_mask)[0]
    faces = [lv[ls[i]:ls[i] + lt[i]] for i in sel]
    used = np.unique(np.concatenate(faces)) if faces else np.zeros(0, dtype=np.int32)
    remap = -np.ones(len(me.vertices), dtype=np.int64)
    remap[used] = np.arange(len(used))
    co = verts_np(src)[used]
    nm = bpy.data.meshes.new(name)
    nm.from_pydata([tuple(v) for v in co], [], [tuple(remap[f]) for f in faces])
    nm.shade_smooth()
    ob = bpy.data.objects.new(name, nm)
    coll.objects.link(ob)
    for k, v in (attrs or {}).items():
        set_point_attr(ob, k, np.asarray(v)[used])
    return ob


def layered_meadow(terrain, dens, path_xy, kit, under, body, coll, kit_coll, params, crush_key=None,
                   hero_r=(1.2, 1.8), mid_thr=.12, path_t=None):
    P = verts_np(terrain)
    from mathutils.kdtree import KDTree
    kd = KDTree(len(path_xy))
    for i, (x, y) in enumerate(path_xy):
        kd.insert((x, y, 0.), i)
    kd.balance()
    near = [kd.find((x, y, 0.)) for x, y in P[:, :2]]
    dpath = np.array([n[2] for n in near])
    tpass = np.array([(path_t[n[1]] if path_t is not None else -1e3) for n in near])
    w = 1. - sstep(hero_r[0], hero_r[1], dpath)
    rest = dens * (1. - w)
    mid = rest * (dens >= mid_thr)
    far = rest * (dens < mid_thr)
    set_point_attr(terrain, "dens", dens)
    set_point_attr(terrain, "dens_far", far)
    add_meadow(terrain, kit, under, static=True, name="NAT_MeadowFar", Density_Attribute="dens_far", **params)
    no_blur(terrain)
    me = terrain.data
    lv = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", lv)
    nf = len(me.polygons)
    ls = np.empty(nf, dtype=np.int32)
    me.polygons.foreach_get("loop_start", ls)
    tri = lv.reshape(-1, 3) if len(lv) == 3 * nf else None
    fmax_mid = mid[tri].max(axis=1) if tri is not None else None
    fmax_w = w[tri].max(axis=1) if tri is not None else None
    attrs = {}
    for k in ("gk", "crush", "flow"):
        a = me.attributes[k]
        v = np.empty(len(me.vertices), dtype=np.float32)
        a.data.foreach_get("value", v)
        attrs[k] = v
    src = mesh_subset(terrain, "NAT_meadow_mid_src", fmax_mid > 0., kit_coll, dict(attrs, dens=mid))
    add_meadow(src, kit, under, static=True, name="NAT_MeadowMid", Include_Ground=False, **params)
    sway = bpy.data.objects.new("NAT_meadow_sway", bpy.data.meshes.new("NAT_meadow_sway"))
    coll.objects.link(sway)
    sm = sway.modifiers.new("NAT_Sway", "NODES")
    sm.show_viewport = False
    sm.node_group = sway_nodes()
    set_inputs(sm, Source=src, Wind_Strength=params.get("Wind_Strength", 1.))
    no_blur(sway)
    trailw = (1. - sstep(.15, .45, dpath)) * (path_t is not None)
    hero = mesh_subset(terrain, "NAT_meadow_hero", fmax_w > 0., coll,
                       dict(attrs, dens=np.maximum(dens, .9) * w * (dens > 0.), tpass=tpass, trailw=trailw))
    hero.visible_shadow = True
    mod = add_meadow(hero, kit, under, collider=body, name="NAT_MeadowHero", Include_Ground=False, **params)
    if crush_key:
        ca = mod_input(mod, "Crush Amount")
        for f, v in crush_key:
            ca.value = v
            ca.keyframe_insert("value", frame=f)
    return {"hero": hero, "mid_src": src, "sway": sway, "n_hero_faces": int((fmax_w > 0.).sum()),
            "n_mid_faces": int((fmax_mid > 0.).sum())}


def ground_material(name="NAT_ground", far_start=60., far_end=220.):
    m, nb = new_material(name)
    tc = nb.n("ShaderNodeTexCoord")
    geo = nb.n("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    near = tex_set(nb, "brown_mud_leaves_01", "2k", pos, 1. / 2.2)
    far = tex_set(nb, "aerial_grass_rock", "4k", pos, 1. / 90.)
    cd = nb.n("ShaderNodeCameraData")
    k = nb.maprange(cd.outputs["View Distance"], far_start, far_end, 0., 1., interp="SMOOTHSTEP")
    n1 = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", pos, scale=1. / 60.), "Detail": 6.}).outputs["Fac"]
    n2 = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", pos, scale=1. / 160.), "Detail": 4.}).outputs["Fac"]
    canopy = nb.mix(n1, (.07, .11, .025), (.17, .19, .05))
    canopy = nb.mix(nb.maprange(n2, .55, .68), canopy, (.025, .055, .02))
    canopy = nb.mix(.35, canopy, far["color"], blend="OVERLAY")
    col = nb.mix(k, near["color"], canopy)
    rough = nb.mix(k, near["rough"], .85)
    p = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": col, "Roughness": rough, "Normal": near["normal"]})
    out = nb.n("ShaderNodeOutputMaterial", {"Surface": p.outputs[0]})
    disp = nb.n("ShaderNodeDisplacement", {"Height": near["disp"], "Midlevel": .5,
                                            "Scale": nb.math("MULTIPLY", nb.math("SUBTRACT", 1., k), .05)})
    nb.link(disp.outputs[0], out.inputs["Displacement"])
    m.displacement_method = "BOTH"
    return m


TREES = [("island_tree_01", "island_tree_01_LOD0", "island_tree_01_LOD1"),
         ("island_tree_02", "island_tree_02_LOD0", "island_tree_02_LOD1"),
         ("island_tree_03", "island_tree_03_LOD0", "island_tree_03_LOD1"),
         ("tree_small_02", "tree_small_02_LOD0", "tree_small_02_LOD1")]


def tree_protos(coll):
    protos = {}
    proto_coll = collection("NAT_TreeProtos", coll)
    for asset, lod0, lod1 in TREES:
        for o in append_objects(ph_blend(asset), names=[lod0, lod1], link=True):
            proto_coll.objects.link(o)
            protos[o.name] = o
    proto_coll.hide_render = True
    proto_coll.hide_viewport = True
    return protos


def woods_nodes(name="NAT_Woods"):
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Trees", in_out="INPUT", socket_type="NodeSocketCollection")
    s = it.new_socket("Attribute", in_out="INPUT", socket_type="NodeSocketString")
    s.default_value = "wood"
    for nm, dv in (("Density", .004), ("Scale Min", 2.), ("Scale Max", 3.), ("Seed", 0.), ("Sink", .25)):
        s = it.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = dv
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = NB(ng)
    gi = nb.n("NodeGroupInput")
    go = nb.n("NodeGroupOutput")
    G = gi.outputs
    wood = nb.n("GeometryNodeInputNamedAttribute", {"Name": G["Attribute"]}, data_type="FLOAT").outputs["Attribute"]
    dist = nb.n("GeometryNodeDistributePointsOnFaces",
                {"Mesh": G["Geometry"], "Density": nb.math("MULTIPLY", wood, G["Density"]),
                 "Seed": nb.n("FunctionNodeFloatToInt", {0: G["Seed"]}).outputs[0]}, distribute_method="RANDOM")
    idx = nb.n("GeometryNodeInputIndex").outputs[0]
    r1 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 1., "ID": idx, "Seed": 3}, data_type="FLOAT").outputs[0]
    r2 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 6.2832, "ID": idx, "Seed": 4}, data_type="FLOAT").outputs[0]
    ri = nb.n("FunctionNodeRandomValue", {"Min": 0, "Max": 9999, "ID": idx, "Seed": 5}, data_type="INT").outputs[0]
    tilt = nb.n("FunctionNodeRandomValue", {"Min": (-.04, -.04, 0.), "Max": (.04, .04, 0.), "ID": idx, "Seed": 6},
                data_type="FLOAT_VECTOR").outputs[0]
    rot = nb.vmath("ADD", tilt, nb.n("ShaderNodeCombineXYZ", {"Z": r2}).outputs[0])
    sc = nb.maprange(r1, 0., 1., G["Scale Min"], G["Scale Max"])
    pts = nb.n("GeometryNodeSetPosition", {"Geometry": dist.outputs["Points"],
                                            "Offset": nb.n("ShaderNodeCombineXYZ", {"Z": nb.math("MULTIPLY", G["Sink"], -1.)}).outputs[0]}).outputs[0]
    ci = nb.n("GeometryNodeCollectionInfo", {"Collection": G["Trees"], "Separate Children": True, "Reset Children": True},
              transform_space="ORIGINAL")
    inst = nb.n("GeometryNodeInstanceOnPoints", {"Points": pts, "Instance": ci.outputs[0], "Pick Instance": True,
                                                  "Instance Index": ri, "Rotation": rot, "Scale": sc}).outputs[0]
    inst = nb.n("GeometryNodeStoreNamedAttribute", {"Geometry": inst, "Name": "nat_rand", "Value": r1},
                data_type="FLOAT", domain="INSTANCE").outputs[0]
    nb.link(inst, go.inputs[0])
    return ng


def add_woods(terrain, trees_coll, coll, name="NAT_woods", **params):
    ob = bpy.data.objects.new(name, terrain.data)
    coll.objects.link(ob)
    mod = ob.modifiers.new("NAT_Woods", "NODES")
    mod.show_viewport = False
    mod.node_group = woods_nodes()
    set_inputs(mod, Trees=trees_coll, **params)
    no_blur(ob)
    return ob


def place_tree(proto, loc, rot_z, scale, coll, name):
    o = bpy.data.objects.new(name, proto.data)
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    o.scale = (scale, scale, scale)
    coll.objects.link(o)
    return o


def add_man(shot, root_loc, root_rotz, h_frames, ground=None, coll_name="CHAR", slow=None):
    import noise_char as nc
    sys.path.insert(0, os.path.join(ROOT, "..", "shader", "char", "blender"))
    import motion_fit
    coll = collection(coll_name)
    root = bpy.data.objects.new("CHAR_ROOT", None)
    root.empty_display_type = "PLAIN_AXES"
    root.location = root_loc
    root.rotation_euler = (0, 0, root_rotz)
    coll.objects.link(root)
    rig = nc.add_man(name="MAN", h=h_frames[0][1], collection=coll_name, lod="hero")
    rig.parent = root
    rig.matrix_parent_inverse.identity()
    rig.location = (0, 0, 0)
    rig.rotation_euler = (0, 0, 0)
    mpath = os.path.join(ASSETS, "motions", f"{shot}.blend")
    if os.path.exists(mpath):
        act = motion_fit.load_action(mpath, shot)
        motion_fit.set_action(rig, act)
        if ground:
            bpy.context.view_layer.update()
            act = motion_fit.set_action(rig, motion_fit.fit_to_ground(rig, act, ground=ground, sink=.015))
        if slow:
            motion_fit.set_action(rig, slow_action(rig, act, slow, h_frames[0][0], h_frames[-1][0]))
    for f, h in h_frames:
        nc.set_state(rig, frame=f, h=h)
    hmap = dict(h_frames)
    for f, h in h_frames:
        if f - 1 in hmap and abs(h - hmap[f - 1]) > .03:
            rig["h"] = h
            rig.keyframe_insert('["h"]', frame=f - .5)
    for fc in iter_fcurves(rig.animation_data.action):
        if fc.data_path == '["h"]':
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
    nc.set_state(rig, arc_nature=1)
    ms = nc.meshes(rig)
    for kind, h_on in (("hair", .38), ("browhair", .38), ("brows", .38), ("lashes", .5)):
        o = ms.get(kind)
        if o is None:
            continue
        for f, h in h_frames:
            o.hide_render = o.hide_viewport = h < h_on
            o.keyframe_insert("hide_render", frame=f)
            o.keyframe_insert("hide_viewport", frame=f)
    return rig, nc.body(rig), root


def key_root(ob, frames, locs, rotzs):
    prev = None
    for f, l, r in zip(frames, locs, rotzs):
        if prev is not None:
            while r - prev > math.pi:
                r -= 2 * math.pi
            while r - prev < -math.pi:
                r += 2 * math.pi
        prev = r
        ob.location = l
        ob.rotation_euler = (0, 0, r)
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
    set_linear(ob.animation_data.action)


def add_bird_rig(shot, coll, frames, locs, yaw, pitch, roll, props, visible, scale=1.4):
    e = bpy.data.objects.new(f"BIRD_{shot}", None)
    e.empty_display_type = "SINGLE_ARROW"
    e.empty_display_size = .15
    e.rotation_mode = "YXZ"
    coll.objects.link(e)
    for k in props:
        e[k] = 0.
    for i, f in enumerate(frames):
        e.location = locs[i]
        e.rotation_euler = Euler((-pitch[i], -roll[i], math.pi - yaw[i]), "YXZ")
        e.hide_render = not visible[i]
        e.keyframe_insert("location", frame=f)
        e.keyframe_insert("rotation_euler", frame=f)
        e.keyframe_insert("hide_render", frame=f)
        for k, vals in props.items():
            e[k] = float(vals[i])
            e.keyframe_insert(f'["{k}"]', frame=f)
    set_linear(e.animation_data.action)
    try:
        import noise_assets as na
        if hasattr(na, "add_bird"):
            na.add_bird(f"BIRD_{shot}_rig", parent=e, collection=coll, scale=scale, drive_from_parent=True)
    except ImportError:
        pass
    return e


def write_staging(shot, data):
    d = os.path.join(HERE, "staging")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{shot}.json"), "w") as f:
        json.dump(data, f, indent=1)


def save_shot(shot, expo=None, **display):
    import noise_passes as npx
    sc = bpy.context.scene
    npx.setup(sc, shot)
    if bpy.data.collections.get("CHAR"):
        npx.mark_figures(bpy.data.collections["CHAR"])
    if expo is not None:
        display["expo"] = expo
    if display:
        npx.set_display(shot, **display)
    os.makedirs(SHOTS, exist_ok=True)
    path = os.path.join(SHOTS, f"{shot}.blend")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, relative_remap=True, compress=True)
    return path


def add_motes(coll, box_min, box_max, count=4000, wind=(.94, -.34, 0.), speed=.35, name="NAT_motes"):
    m, nb = new_material("NAT_mote")
    rnd = nb.n("ShaderNodeAttribute", attribute_name="nat_rand", attribute_type="INSTANCER").outputs["Fac"]
    col = nb.mix(rnd, (1., .93, .78), (.95, .85, .62))
    tr = nb.n("ShaderNodeBsdfTranslucent", {"Color": col})
    em = nb.n("ShaderNodeEmission", {"Color": col, "Strength": .35})
    mx = nb.n("ShaderNodeAddShader", {0: tr.outputs[0], 1: em.outputs[0]})
    nb.n("ShaderNodeOutputMaterial", {"Surface": mx.outputs[0]})
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = NB(ng)
    go = nb.n("NodeGroupOutput")
    t = nb.n("GeometryNodeInputSceneTime").outputs["Seconds"]
    pts = nb.n("GeometryNodePoints", {"Count": count}).outputs[0]
    idx = nb.n("GeometryNodeInputIndex").outputs[0]
    base = nb.n("FunctionNodeRandomValue", {"Min": tuple(box_min), "Max": tuple(box_max), "ID": idx, "Seed": 1},
                data_type="FLOAT_VECTOR").outputs[0]
    r1 = nb.n("FunctionNodeRandomValue", {"Min": 0., "Max": 1., "ID": idx, "Seed": 2}, data_type="FLOAT").outputs[0]
    ph = nb.n("FunctionNodeRandomValue", {"Min": (0., 0., 0.), "Max": (6.28, 6.28, 6.28), "ID": idx, "Seed": 3},
              data_type="FLOAT_VECTOR").outputs[0]
    w = Vector(wind).normalized()
    drift = nb.vmath("SCALE", (w.x, w.y, .04), scale=nb.math("MULTIPLY", t, nb.maprange(r1, 0., 1., speed * .6, speed * 1.4)))
    wob = nb.vmath("SCALE", nb.n("ShaderNodeCombineXYZ", {
        "X": nb.math("SINE", nb.math("ADD", nb.math("MULTIPLY", t, .9), nb.n("ShaderNodeSeparateXYZ", {"Vector": ph}).outputs[0])),
        "Y": nb.math("SINE", nb.math("ADD", nb.math("MULTIPLY", t, .7), nb.n("ShaderNodeSeparateXYZ", {"Vector": ph}).outputs[1])),
        "Z": nb.math("SINE", nb.math("ADD", nb.math("MULTIPLY", t, 1.1), nb.n("ShaderNodeSeparateXYZ", {"Vector": ph}).outputs[2]))}).outputs[0],
        scale=.06)
    p = nb.vmath("ADD", nb.vmath("ADD", base, drift), wob)
    sep = nb.n("ShaderNodeSeparateXYZ", {"Vector": p})
    wr = [nb.n("ShaderNodeMath", {0: sep.outputs[i], 1: box_max[i], 2: box_min[i]}, operation="WRAP").outputs[0]
          for i in range(3)]
    p = nb.n("ShaderNodeCombineXYZ", {"X": wr[0], "Y": wr[1], "Z": wr[2]}).outputs[0]
    pts = nb.n("GeometryNodeSetPosition", {"Geometry": pts, "Position": p}).outputs[0]
    sph = nb.n("GeometryNodeMeshIcoSphere", {"Radius": 1., "Subdivisions": 1}).outputs["Mesh"]
    inst = nb.n("GeometryNodeInstanceOnPoints", {"Points": pts, "Instance": sph,
                                                  "Scale": nb.maprange(r1, 0., 1., .0008, .0022)}).outputs[0]
    inst = nb.n("GeometryNodeStoreNamedAttribute", {"Geometry": inst, "Name": "nat_rand", "Value": r1},
                data_type="FLOAT", domain="INSTANCE").outputs[0]
    inst = nb.n("GeometryNodeSetMaterial", {"Geometry": inst, "Material": m}).outputs[0]
    nb.link(inst, go.inputs[0])
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    coll.objects.link(ob)
    mod = ob.modifiers.new(name, "NODES")
    mod.node_group = ng
    mod.show_viewport = False
    ob.visible_shadow = False
    return ob


def story_time(segments):
    def st(f):
        for fa, fb, sa, sb in segments:
            if fa <= f <= fb:
                return sa + (f - fa) * (sb - sa) / (fb - fa)
        return f
    return st


def retime_action(act, st, f0, f1, pad=8):
    new = act.copy()
    new.name = act.name + ".retime"
    F = np.arange(f0 - pad, f1 + pad + 1, dtype=float)
    S = [st(f) for f in F]
    for fc in iter_fcurves(new):
        co = np.column_stack([F, [fc.evaluate(t) for t in S]]).ravel()
        kp = fc.keyframe_points
        kp.clear()
        kp.add(len(F))
        kp.foreach_set("co", co)
        for k in kp:
            k.interpolation = "LINEAR"
        fc.update()
    return new


def slow_action(rig, act, segments, f0, f1, pad=8):
    sys.path.insert(0, os.path.join(ROOT, "..", "shader", "char", "blender"))
    import retarget as rt
    import motion_polish as mp
    st = story_time(segments)
    new = retime_action(act, st, f0, f1, pad)
    F = np.arange(f0 - pad, f1 + pad + 1, dtype=float)
    R = rt.Rig(rig)
    Rw, Hw = R.read_action(new, list(F))
    for fa, fb, sa, sb in segments:
        k = (fb - fa) / (sb - sa)
        for _ in range(2):
            mp.pin_feet(R, Rw, Hw, F, (fa, fb), "LR", v_max=.02 / k, z_tol=.045, win=int(round(6 * k)))
    out = R.bake(Rw, Hw, act.name + ".slow", frame0=int(F[0]))
    written = {fc.data_path for fc in rt._action_fcurves(out)}
    for fc in rt._action_fcurves(new):
        if fc.data_path not in written:
            mp._copy_curve(out, rig, fc)
    for key in act.keys():
        out[key] = act[key]
    out["story_time"] = json.dumps(segments)
    out.use_fake_user = True
    return out


def story_clock(coll, st, f0, f1, name="NAT_CLOCK"):
    e = bpy.data.objects.new(name, None)
    coll.objects.link(e)
    for f in range(f0 - 4, f1 + 5):
        e.location = (st(f) / FPS, 0., 0.)
        e.keyframe_insert("location", index=0, frame=f)
    set_linear(e.animation_data.action)
    return e


def use_clock(clock):
    n = 0
    for ng in bpy.data.node_groups:
        if ng.bl_idname != "GeometryNodeTree":
            continue
        for node in [nd for nd in ng.nodes if nd.bl_idname == "GeometryNodeInputSceneTime"]:
            oi = ng.nodes.new("GeometryNodeObjectInfo")
            oi.inputs["Object"].default_value = clock
            oi.transform_space = "ORIGINAL"
            sep = ng.nodes.new("ShaderNodeSeparateXYZ")
            ng.links.new(oi.outputs["Location"], sep.inputs[0])
            fr = ng.nodes.new("ShaderNodeMath")
            fr.operation = "MULTIPLY"
            fr.inputs[1].default_value = FPS
            ng.links.new(sep.outputs["X"], fr.inputs[0])
            for out, src in (("Seconds", sep.outputs["X"]), ("Frame", fr.outputs[0])):
                for l in list(node.outputs[out].links):
                    ng.links.new(src, l.to_socket)
            ng.nodes.remove(node)
            n += 1
    return n


def lens_band(cam, frames, ground, protos, coll, show=None, dist=(.55, 1.4), ndc_y=(-.95, -.55), per=4, seed=0):
    from mathutils.bvhtree import BVHTree
    rng = np.random.default_rng(seed)
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    gm = ground.evaluated_get(dg).to_mesh()
    bvh = BVHTree.FromPolygons([ground.matrix_world @ v.co for v in gm.vertices], [p.vertices for p in gm.polygons])
    ground.evaluated_get(dg).to_mesh_clear()
    made = []
    for f in frames:
        sc.frame_set(int(f))
        M = cam.matrix_world.copy()
        hw = cam.data.sensor_width * .5 / cam.data.lens
        hh = hw * sc.render.resolution_y / sc.render.resolution_x
        for k in range(per):
            d = rng.uniform(*dist)
            P = M @ Vector((rng.uniform(-1.1, 1.1) * hw * d, rng.uniform(*ndc_y) * hh * d, -d))
            hit = bvh.ray_cast(Vector((P.x, P.y, P.z + 5.)), Vector((0., 0., -1.)), 20.)
            if hit[0] is None:
                continue
            need = P.z - hit[0].z
            if not .3 < need < 2.:
                continue
            pr = protos[int(rng.integers(len(protos)))]
            ob = bpy.data.objects.new(f"NAT_lens_{int(f)}_{k}", pr.data)
            coll.objects.link(ob)
            sz = need / max(pr.dimensions.z, 1e-3)
            ob.location = (P.x, P.y, hit[0].z - .02)
            ob.rotation_euler = (0., 0., rng.uniform(0., 6.283))
            ob.scale = (sz * rng.uniform(.8, 1.1), sz * rng.uniform(.8, 1.1), sz)
            ob.keyframe_insert("rotation_euler", frame=int(frames[0]))
            for fc in iter_fcurves(ob.animation_data.action):
                if fc.array_index < 2:
                    mod = fc.modifiers.new("NOISE")
                    mod.strength, mod.scale, mod.phase = .07, 40., rng.uniform(0., 100.)
            if show:
                for fr, hide in ((show[0] - 1, True), (show[0], False), (show[1] + 1, True)):
                    ob.hide_render = hide
                    ob.keyframe_insert("hide_render", frame=fr)
                for fc in iter_fcurves(ob.animation_data.action):
                    if fc.data_path == "hide_render":
                        for kp in fc.keyframe_points:
                            kp.interpolation = "CONSTANT"
            made.append(ob)
    return made


def slow_handheld(prefix, factor):
    for ob in bpy.data.objects:
        if not ob.name.startswith(prefix) or not ob.animation_data or not ob.animation_data.action:
            continue
        for fc in iter_fcurves(ob.animation_data.action):
            for m in fc.modifiers:
                if m.type == "NOISE":
                    m.scale *= factor
