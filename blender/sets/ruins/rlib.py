import json
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.abspath(os.path.join(HERE, "../.."))
OPEN = os.path.dirname(BL)
PH = os.path.join(BL, "assets/cc0/polyhaven")
KIT_BLEND = os.path.join(BL, "sets/ruins.blend")
SHOTS = {"B1": (1920, 2063), "B2": (2064, 2255), "B3": (2256, 2447), "B4": (2448, 2687), "B5": (2688, 2975)}
for p in (os.path.join(BL, "lib"), HERE):
    if p not in sys.path:
        sys.path.append(p)


def V(x, y=None, z=None):
    if y is None:
        x, y, z = x
    return Vector((-x, z, y))


def yaw_b(psi):
    return -psi


_V2 = None


def v2():
    global _V2
    if _V2 is None:
        _V2 = json.load(open(os.path.join(HERE, "v2_ruins.json")))
    return _V2


def v2_frames(shot):
    return v2()["shots"][shot]["perFrame"]


def v2_at(shot, f):
    fr = v2_frames(shot)
    return fr[max(0, min(len(fr) - 1, f - fr[0]["f"]))]


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _hash2(ix, iy):
    return np.modf(np.sin(ix * 127.1 + iy * 311.7) * 43758.5453)[0] % 1.0


def vnoise(x, y):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash2(ix, iy), _hash2(ix + 1, iy)
    c, d = _hash2(ix, iy + 1), _hash2(ix + 1, iy + 1)
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def fbm(x, y, octaves=5):
    s, a, w = 0.0, 0.5, 0.0
    for _ in range(octaves):
        s = s + a * vnoise(x, y)
        w += a
        x, y = 1.6 * x - 1.2 * y + 3.1, 1.2 * x + 1.6 * y + 1.7
        a *= 0.5
    return s / w


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def new_scene(shot):
    f0, f1 = SHOTS[shot]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = shot
    r = sc.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    r.fps, r.fps_base = 24, 1.0
    sc.frame_start, sc.frame_end, sc.frame_current = f0, f1, f0
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5
    cy = sc.cycles
    cy.device = "GPU"
    cy.samples = 512
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.01
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    for k, v in dict(max_bounces=10, diffuse_bounces=4, glossy_bounces=4, transmission_bounces=8,
                     volume_bounces=1, transparent_max_bounces=48, caustics_reflective=False,
                     caustics_refractive=False, blur_glossy=0.5, use_light_tree=True).items():
        if hasattr(cy, k):
            setattr(cy, k, v)
    r.film_transparent = False
    sc.unit_settings.system = "METRIC"
    import noise_passes as npx
    npx.setup(sc, shot)
    perf(sc)
    return sc


def perf(sc, tex_limit="2048"):
    r, cy = sc.render, sc.cycles
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    r.use_persistent_data = True
    for k, v in dict(samples=128, use_adaptive_sampling=True, adaptive_threshold=0.03, adaptive_min_samples=16,
                     max_bounces=6, diffuse_bounces=3, glossy_bounces=3, transmission_bounces=6, volume_bounces=0,
                     transparent_max_bounces=12, sample_clamp_direct=0.0, sample_clamp_indirect=8.0,
                     volume_step_rate=4.0, volume_max_steps=256, dicing_rate=2.0, max_subdivisions=4,
                     offscreen_dicing_scale=24.0, use_camera_cull=True, camera_cull_margin=0.15,
                     use_distance_cull=True, distance_cull_margin=60.0, texture_limit_render=tex_limit,
                     caustics_reflective=False, caustics_refractive=False, use_light_tree=True).items():
        if hasattr(cy, k):
            setattr(cy, k, v)


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    par = parent.children if parent else bpy.context.scene.collection.children
    if c.name not in par:
        par.link(c)
    return c


def link(ob, col):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    return ob


def mesh_object(name, bm, col, mat=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat:
        me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return ob


def adaptive(ob, levels=2, pixel=1.0):
    m = ob.modifiers.new("adaptive", "SUBSURF")
    m.levels = 0
    m.render_levels = levels
    m.subdivision_type = "SIMPLE"
    m.use_adaptive_subdivision = True
    m.adaptive_pixel_size = pixel
    return m


def save(path):
    bpy.context.preferences.filepaths.save_version = 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path[:-len(".blend")] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    os.replace(tmp, path)


def camera(shot, fstop=4.0, focus=None):
    cd = bpy.data.cameras.new("CAM")
    cam = bpy.data.objects.new("CAM", cd)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.sensor_height = 20.25
    cd.clip_start, cd.clip_end = 0.05, 20000.0
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = 7
    cd.dof.aperture_rotation = 0.3
    prev = None
    for fr in v2_frames(shot):
        f = fr["f"]
        p, t = V(fr["cam"]), V(fr["tgt"])
        q = (t - p).normalized().to_track_quat("-Z", "Y")
        e = q.to_euler("XYZ", prev) if prev else q.to_euler("XYZ")
        prev = e
        cam.location = p
        cam.rotation_euler = e
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        cd.lens = fr["lens"] * 10.125
        cd.keyframe_insert("lens", frame=f)
        fp = focus(f) if focus else V(fr["root"]) + Vector((0, 0, 1.25))
        cd.dof.focus_distance = max((fp - p).length, 0.3)
        cd.dof.keyframe_insert("focus_distance", frame=f)
    for fc in _fcurves(cam) + _fcurves(cd):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    return cam


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    a = ad.action
    if hasattr(a, "fcurves"):
        try:
            return list(a.fcurves)
        except Exception:
            pass
    out = []
    for layer in getattr(a, "layers", []):
        for strip in layer.strips:
            for cb in strip.channelbags:
                out += list(cb.fcurves)
    return out


def sun_sky(sun_v2, strength=4.2, color=(1.0, 0.8, 0.6), sky_strength=0.45, angle=0.6, air=1.0, dust=1.6):
    d = V(sun_v2).normalized()
    sd = bpy.data.lights.new("SUN", "SUN")
    sd.energy = strength
    sd.color = color
    sd.angle = math.radians(angle)
    sun = bpy.data.objects.new("SUN", sd)
    bpy.context.scene.collection.objects.link(sun)
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    w = bpy.data.worlds.new("SKY")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False
    sky.sun_elevation = math.asin(max(d.z, 0.01))
    sky.sun_rotation = math.atan2(d.x, d.y)
    sky.air_density = air
    sky.aerosol_density = dust
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = sky_strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    return sun, w


def haze(name, center, size, density=0.01, height=6.0, color=(1.0, 0.93, 0.85), aniso=0.55, col=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (col or bpy.context.scene.collection).objects.link(ob)
    ob.location = center
    ob.scale = size
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = -1.0 / height
    nt.links.new(sep.outputs[2], mul.inputs[0])
    ex = nt.nodes.new("ShaderNodeMath"); ex.operation = "EXPONENT"
    nt.links.new(mul.outputs[0], ex.inputs[0])
    dm = nt.nodes.new("ShaderNodeMath"); dm.operation = "MULTIPLY"; dm.inputs[1].default_value = density
    nt.links.new(ex.outputs[0], dm.inputs[0])
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (*color, 1)
    pv.inputs["Anisotropy"].default_value = aniso
    nt.links.new(dm.outputs[0], pv.inputs["Density"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    me.materials.append(m)
    ob.visible_shadow = False
    return ob


def cloud_layer(name, alt=1400.0, size=24000.0, cover=0.52, drift=(0.0, 0.0), drift_per_frame=(0.0, 0.0),
                f0=0, shadow=True, col=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size * 0.5)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (col or bpy.context.scene.collection).objects.link(ob)
    ob.location = (0, 0, alt)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 2600.0, 1 / 2600.0, 1)
    L(tc.outputs["Object"], mp.inputs[0])
    sc = bpy.context.scene
    for f in (sc.frame_start, sc.frame_end):
        mp.inputs["Location"].default_value = (drift[0] + drift_per_frame[0] * (f - f0),
                                               drift[1] + drift_per_frame[1] * (f - f0), 0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f)
    warp = nt.nodes.new("ShaderNodeTexNoise")
    warp.inputs["Scale"].default_value = 1.3
    warp.inputs["Detail"].default_value = 3
    L(mp.outputs[0], warp.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "VECTOR"; mix.inputs[0].default_value = 0.35
    L(mp.outputs[0], mix.inputs[4]); L(warp.outputs["Color"], mix.inputs[5])
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 2.2
    n.inputs["Detail"].default_value = 9
    n.inputs["Roughness"].default_value = 0.58
    L(mix.outputs[1], n.inputs[0])
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs[1].default_value = cover
    ramp.inputs[2].default_value = cover + 0.16
    L(n.outputs["Fac"], ramp.inputs[0])
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse"); dif.inputs[0].default_value = (1, 1, 1, 1)
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent"); tr.inputs[0].default_value = (0.9, 0.88, 0.85, 1)
    add = nt.nodes.new("ShaderNodeAddShader")
    L(dif.outputs[0], add.inputs[0]); L(tr.outputs[0], add.inputs[1])
    trn = nt.nodes.new("ShaderNodeBsdfTransparent")
    ms = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    sh = nt.nodes.new("ShaderNodeMath"); sh.operation = "MULTIPLY_ADD"
    sh.inputs[1].default_value = -0.45; sh.inputs[2].default_value = 1.0
    L(lp.outputs["Is Shadow Ray"], sh.inputs[0])
    fac = nt.nodes.new("ShaderNodeMath"); fac.operation = "MULTIPLY"
    L(ramp.outputs[0], fac.inputs[0]); L(sh.outputs[0], fac.inputs[1])
    L(fac.outputs[0], ms.inputs[0]); L(trn.outputs[0], ms.inputs[1]); L(add.outputs[0], ms.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    L(ms.outputs[0], out.inputs[0])
    me.materials.append(m)
    ob.visible_shadow = shadow
    return ob


class NB:

    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.mat = mat

    def n(self, kind, **inputs):
        node = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(node, k[1:], v)
            else:
                self.set(node.inputs[k.replace("__", " ")], v)
        return node

    def set(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.nt.links.new(v.outputs[0], sock)
        else:
            if isinstance(v, (tuple, list)) and len(v) == 3 and sock.type == "RGBA":
                v = (*v, 1.0)
            sock.default_value = v

    def math(self, op, a, b=None, c=None, clamp=False):
        m = self.n("ShaderNodeMath", _operation=op, _use_clamp=clamp)
        for i, x in enumerate((a, b, c)):
            if x is not None:
                self.set(m.inputs[i], x)
        return m.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        m = self.n("ShaderNodeMix", _data_type="RGBA", _blend_type=blend)
        self.set(m.inputs[0], fac)
        self.set(m.inputs[6], a)
        self.set(m.inputs[7], b)
        return m.outputs[2]

    def mixf(self, fac, a, b):
        m = self.n("ShaderNodeMix", _data_type="FLOAT")
        self.set(m.inputs[0], fac)
        self.set(m.inputs[2], a)
        self.set(m.inputs[3], b)
        return m.outputs[0]

    def ramp(self, x, a, b):
        m = self.n("ShaderNodeMapRange", _interpolation_type="SMOOTHSTEP")
        self.set(m.inputs[0], x)
        m.inputs[1].default_value = a
        m.inputs[2].default_value = b
        return m.outputs[0]

    def img(self, path, vec, noncolor=False, box=True, blend=0.25):
        im = bpy.data.images.load(path, check_existing=True)
        if noncolor:
            im.colorspace_settings.name = "Non-Color"
        t = self.n("ShaderNodeTexImage")
        t.image = im
        if box:
            t.projection = "BOX"
            t.projection_blend = blend
        self.set(t.inputs[0], vec)
        return t

    def coords(self, scale, space="Object", rot=(0, 0, 0)):
        tc = self.n("ShaderNodeTexCoord")
        mp = self.n("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (scale, scale, scale) if not isinstance(scale, (tuple, list)) else scale
        mp.inputs["Rotation"].default_value = rot
        self.set(mp.inputs[0], tc.outputs[space])
        return mp.outputs[0], tc

    def out(self, surface, disp=None, volume=None):
        o = self.n("ShaderNodeOutputMaterial")
        self.set(o.inputs["Surface"], surface)
        if disp is not None:
            self.set(o.inputs["Displacement"], disp)
            self.mat.displacement_method = "BOTH"
        if volume is not None:
            self.set(o.inputs["Volume"], volume)
        return o


def ph_maps(aid):
    d = os.path.join(PH, aid)
    out = {}
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        low = f.lower()
        for key, tag in (("diff", "_diffuse_"), ("nor", "_nor_gl_"), ("rough", "_rough_"), ("disp", "_displacement_"),
                         ("ao", "_ao_")):
            if tag in low:
                out[key] = os.path.join(d, f)
    return out


def pbr_layer(nb, aid, vec, blend=0.25):
    m = ph_maps(aid)
    out = {}
    if "diff" in m:
        out["col"] = nb.img(m["diff"], vec, blend=blend).outputs[0]
    if "rough" in m:
        out["rough"] = nb.img(m["rough"], vec, True, blend=blend).outputs[0]
    if "nor" in m:
        t = nb.img(m["nor"], vec, True, blend=blend)
        nm = nb.n("ShaderNodeNormalMap", Color=t.outputs[0])
        out["nor"] = nm.outputs[0]
    if "disp" in m:
        out["disp"] = nb.img(m["disp"], vec, True, blend=blend).outputs[0]
    return out


def mat_get(name):
    m = bpy.data.materials.get(name)
    return m
