import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Vector, Matrix, Quaternion

OPEN = os.path.expanduser("~/Movies/fal-studio/scene/noise/opening")
BL = OPEN + "/blender"
LIB = BL + "/lib"
SETS = BL + "/sets/pit"
SHOTS = BL + "/shots"
ASSETS = BL + "/assets"
for p in (LIB, SETS, OPEN + "/shader/char/blender"):
    if p not in sys.path:
        sys.path.insert(0, p)


def argv():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def log(*a):
    print("[pit]", *a, flush=True)


def gl(v):
    return Vector((v[0], v[2], v[1]))


def gl_cols(cols):
    c = [gl(v) for v in cols]
    return Matrix((c[0], c[1], c[2])).transposed()


def clamp(x, a=0., b=1.):
    return a if x < a else (b if x > b else x)


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 2


def settle(x):
    x = max(x, 0.)
    return 1 - math.exp(-4.5 * x) * math.cos(5.5 * x)


def smoothstep(a, b, x):
    return ease((x - a) / (b - a))


def mix(a, b, t):
    if isinstance(a, (list, tuple, Vector)):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a + (b - a) * t


def pit_speck_level(f):
    if f < 696:
        return 0.
    notes = [(696, 1.2), (720, .55), (733, .5), (744, .6), (756, .35), (768, .35), (780, .35), (792, .35)]
    p = sum(a * math.exp(-(f - n) / 4.5) for n, a in notes if f >= n)
    return (1 + .08 * math.sin((f - 696) * math.pi / 12)) * (1 + p)


def climb_speck_level(f):
    notes = [(696, 1.2), (720, .55), (733, .5), (744, .6), (756, .35), (768, .9), (792, .42), (805, .38), (816, .45),
             (864, .75), (888, .32), (901, .3), (912, .35)]
    p = sum(a * math.exp(-(f - n) / 4.5) for n, a in notes if f >= n)
    x = clamp((f - 768) / (959 - 768))
    return (1 + .08 * math.sin((f - 696) * math.pi / 12)) * (1 + p) * (1 + .22 * x * x * (3 - 2 * x))


def end_breath(f):
    return 1 + .08 * math.sin((f - 696) * math.pi / 12)


def speck_flicker(f):
    h = (math.sin(f * 91.733 + 4.1) * 43758.5453) % 1.0
    return .25 + .75 * h * h


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    return sc


def setup_render(sc, shot=None, f0=None, f1=None, name=None):
    if name:
        sc.name = name
    if shot:
        import noise_passes as npx
        npx.setup(sc, shot)
    else:
        sc.render.engine = 'CYCLES'
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100
        sc.render.fps, sc.render.fps_base = 24, 1.0
        sc.view_settings.view_transform = 'Standard'
        sc.frame_start, sc.frame_end = f0, f1
    sc.frame_set(sc.frame_start)
    cy = sc.cycles
    cy.samples = 256
    cy.use_adaptive_sampling = True
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 8, 4, 4
    cy.transmission_bounces, cy.volume_bounces, cy.transparent_max_bounces = 8, 2, 16
    cy.sample_clamp_indirect = 8.0
    cy.caustics_reflective = cy.caustics_refractive = False
    cy.volume_step_rate = 1.0
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = .5
    return sc


SPECK = "SPECK"


def speck_spill_group():
    g = bpy.data.node_groups.get("pit_speck_spill")
    if g:
        return g
    g = bpy.data.node_groups.new("pit_speck_spill", 'ShaderNodeTree')
    g.interface.new_socket("Spill", in_out='OUTPUT', socket_type='NodeSocketFloat')
    n = NT(g, clear=False)
    go = n.node('NodeGroupOutput')
    tc = n.node('ShaderNodeTexCoord')
    tc.object = bpy.data.objects.get(SPECK)
    lv = n.node('ShaderNodeAttribute', attribute_type='VIEW_LAYER', attribute_name="speck_level").outputs['Fac']
    reach = n.node('ShaderNodeAttribute', attribute_type='VIEW_LAYER', attribute_name="speck_reach").outputs['Fac']
    vl = n.node('ShaderNodeVectorMath', operation='LENGTH')
    n.link(tc.outputs['Object'], vl.inputs[0])
    d = n.math('DIVIDE', vl.outputs['Value'], n.math('MAXIMUM', reach, .01))
    q = n.math('DIVIDE', d, .28)
    fall = n.math('DIVIDE', 1.0, n.math('ADD', 1.0, n.math('MULTIPLY', q, q)))
    fall = n.math('MULTIPLY', fall, n.ramp(d, 1.15, .55))
    neg = n.node('ShaderNodeVectorMath', operation='SCALE', inputs={'Scale': -1.0})
    n.link(tc.outputs['Object'], neg.inputs[0])
    nrm = n.node('ShaderNodeVectorMath', operation='NORMALIZE')
    n.link(neg.outputs[0], nrm.inputs[0])
    geo = n.node('ShaderNodeNewGeometry')
    dot = n.node('ShaderNodeVectorMath', operation='DOT_PRODUCT')
    n.link(geo.outputs['Normal'], dot.inputs[0]); n.link(nrm.outputs[0], dot.inputs[1])
    face = n.math('ADD', .3, n.math('MULTIPLY', n.math('MAXIMUM', dot.outputs['Value'], 0.), .7))
    gain = n.math('ADD', .75, n.math('MULTIPLY', n.math('MINIMUM', lv, 2.), .25))
    on = n.math('GREATER_THAN', lv, 0.)
    s = n.math('MULTIPLY', n.math('MULTIPLY', fall, face), n.math('MULTIPLY', gain, on), clamp_=True)
    s = n.math('MULTIPLY', s, n.math('GREATER_THAN', s, .03))
    n.link(s, go.inputs[0])
    return g


def add_spill(mat):
    nt = mat.node_tree
    if nt.nodes.get("PIT_SPILL"):
        return
    gn = nt.nodes.new('ShaderNodeGroup')
    gn.name = "PIT_SPILL"
    gn.node_tree = speck_spill_group()
    cc = nt.nodes.new('ShaderNodeCombineColor')
    nt.links.new(gn.outputs[0], cc.inputs[1])
    import noise_passes as npx
    npx.write_aov(mat, "amber", socket=cc.outputs[0])


def key_speck_scene(sc, level_fn, reach_fn=None):
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc["speck_level"] = float(level_fn(f))
        sc["speck_reach"] = float(reach_fn(f) if reach_fn else 1.0)
        sc.keyframe_insert('["speck_level"]', frame=f)
        sc.keyframe_insert('["speck_reach"]', frame=f)
    linear_keys(sc)


def collection(name, parent=None):
    sc = bpy.context.scene
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    par = parent or sc.collection
    if col.name not in [c.name for c in par.children]:
        par.children.link(col)
    return col


def link(ob, col):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    return ob


def mesh_object(name, me, col):
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def make_camera(K, name="CAM", col=None, clip=(0.02, 5000.)):
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = 'HORIZONTAL'
    cd.sensor_width, cd.sensor_height = 36., 20.25
    cd.lens = 10.125 * K
    cd.clip_start, cd.clip_end = clip
    ob = bpy.data.objects.new(name, cd)
    (col or bpy.context.scene.collection).objects.link(ob)
    ob.rotation_mode = 'QUATERNION'
    bpy.context.scene.camera = ob
    return ob


def cam_quat(fw, up):
    fw = Vector(fw).normalized()
    rt = fw.cross(Vector(up)).normalized()
    u2 = rt.cross(fw)
    return Matrix((rt, u2, -fw)).transposed().to_quaternion()


def key_camera(cam, f, eye, fw, up=(0, 0, 1), lens=None, shift=None):
    cam.location = eye
    q = cam_quat(fw, up)
    if f > bpy.context.scene.frame_start and cam.animation_data and cam.animation_data.action:
        prev = cam.rotation_quaternion.copy()
        if prev.dot(q) < 0:
            q.negate()
    cam.rotation_quaternion = q
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    if lens is not None:
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=f)
    if shift is not None:
        cam.data.shift_x, cam.data.shift_y = shift
        cam.data.keyframe_insert("shift_x", frame=f)
        cam.data.keyframe_insert("shift_y", frame=f)


def linear_keys(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return
    for fc in fcurves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'


def fcurves(action):
    if hasattr(action, "layers") and len(action.layers):
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out += list(cb.fcurves)
        return out
    return list(getattr(action, "fcurves", []))


class NT:

    def __init__(self, tree, clear=True):
        self.t = tree
        if clear:
            tree.nodes.clear()
        self.x = 0

    def node(self, kind, inputs=None, **props):
        nd = self.t.nodes.new(kind)
        nd.location = (self.x, 0)
        self.x += 200
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (inputs or {}).items():
            sock = nd.inputs[k]
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sock)
            else:
                sock.default_value = v
        return nd

    def link(self, a, b):
        self.t.links.new(a, b)

    def math(self, op, a, b=None, clamp_=False):
        nd = self.node('ShaderNodeMath', operation=op, use_clamp=clamp_)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.link(v, nd.inputs[i])
            else:
                nd.inputs[i].default_value = v
        return nd.outputs[0]

    def mix(self, fac, a, b, blend='MIX', dtype='RGBA'):
        nd = self.node('ShaderNodeMix', data_type=dtype, blend_type=blend)
        ins = {'RGBA': (0, 6, 7), 'FLOAT': (0, 2, 3)}[dtype]
        for i, v in zip(ins, (fac, a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.link(v, nd.inputs[i])
            else:
                scalar = dtype == 'FLOAT' or i == 0 or not isinstance(v, (int, float))
                nd.inputs[i].default_value = v if scalar else (v, v, v, 1)
        return nd.outputs[{'RGBA': 2, 'FLOAT': 0}[dtype]]

    def ramp(self, fac, a, b, va=0., vb=1.):
        nd = self.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
        self.link(fac, nd.inputs[0])
        nd.inputs[1].default_value, nd.inputs[2].default_value = a, b
        nd.inputs[3].default_value, nd.inputs[4].default_value = va, vb
        return nd.outputs[0]


def aov_out(n, name, value, is_color=True):
    nd = n.node('ShaderNodeOutputAOV')
    nd.aov_name = name
    n.link(value, nd.inputs['Color' if is_color else 'Value'])
    return nd


def _coords(n, space='Object'):
    tc = n.node('ShaderNodeTexCoord')
    return tc.outputs[space], tc


def mat_porcelain(name="porcelain", base=.80, crack_density=1.0, chip=1.0, dirt=1.0, scale=1.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = NT(m.node_tree)
    co, tc = _coords(n)
    oi = n.node('ShaderNodeObjectInfo')
    rnd = oi.outputs['Random']
    seedv = n.node('ShaderNodeCombineXYZ')
    n.link(n.math('MULTIPLY', rnd, 37.1), seedv.inputs[0])
    n.link(n.math('MULTIPLY', rnd, 11.7), seedv.inputs[1])
    p = n.node('ShaderNodeVectorMath', operation='ADD')
    n.link(co, p.inputs[0]); n.link(seedv.outputs[0], p.inputs[1])
    pv = n.node('ShaderNodeVectorMath', operation='SCALE')
    n.link(p.outputs[0], pv.inputs[0]); pv.inputs['Scale'].default_value = 1.0 / scale
    P = pv.outputs[0]
    warp = n.node('ShaderNodeTexNoise', inputs={'Scale': 3.0, 'Detail': 4.0, 'Roughness': .55})
    n.link(P, warp.inputs['Vector'])
    pw = n.node('ShaderNodeMix', data_type='VECTOR', blend_type='MIX')
    pw.inputs[0].default_value = .12
    n.link(P, pw.inputs[4]); n.link(warp.outputs['Color'], pw.inputs[5])
    W = pw.outputs[1]
    vor1 = n.node('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE', inputs={'Scale': 7.0, 'Randomness': 1.0})
    n.link(W, vor1.inputs['Vector'])
    vor2 = n.node('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE', inputs={'Scale': 19.0, 'Randomness': 1.0})
    n.link(W, vor2.inputs['Vector'])
    c1 = n.ramp(vor1.outputs['Distance'], .006, 0.0)
    c2 = n.ramp(vor2.outputs['Distance'], .004, 0.0)
    region = n.node('ShaderNodeTexNoise', inputs={'Scale': 1.6, 'Detail': 2.0})
    n.link(P, region.inputs['Vector'])
    rmask1 = n.ramp(region.outputs['Fac'], .5 - .08 * crack_density, .62 - .08 * crack_density)
    rmask2 = n.ramp(region.outputs['Fac'], .56 - .06 * crack_density, .66 - .06 * crack_density)
    crack = n.math('MAXIMUM', n.math('MULTIPLY', c1, rmask1), n.math('MULTIPLY', c2, rmask2))
    chn = n.node('ShaderNodeTexNoise', inputs={'Scale': 4.5, 'Detail': 6.0, 'Roughness': .6})
    n.link(P, chn.inputs['Vector'])
    chipm = n.math('MULTIPLY', n.ramp(chn.outputs['Fac'], .69 - .03 * chip, .7 - .03 * chip), float(chip > 0))
    ao = n.node('ShaderNodeAmbientOcclusion', samples=8, inputs={'Distance': .12})
    grime = n.math('MULTIPLY', n.ramp(ao.outputs['AO'], .35, .95, 1., 0.), .7 * dirt)
    gn = n.node('ShaderNodeTexNoise', inputs={'Scale': 14.0, 'Detail': 8.0})
    n.link(P, gn.inputs['Vector'])
    grime = n.math('MULTIPLY', grime, n.ramp(gn.outputs['Fac'], .35, .65, .55, 1.))
    geo = n.node('ShaderNodeNewGeometry')
    nz = n.node('ShaderNodeSeparateXYZ')
    n.link(geo.outputs['Normal'], nz.inputs[0])
    dust = n.math('MULTIPLY', n.ramp(nz.outputs['Z'], .45, .95), n.math('MULTIPLY', n.ramp(gn.outputs['Fac'], .4, .7), .35 * dirt))
    var = n.math('ADD', base - .04, n.math('MULTIPLY', rnd, .08))
    col = n.node('ShaderNodeCombineColor')
    for i in range(3):
        n.link(var, col.inputs[i])
    c = col.outputs[0]
    c = n.mix(chipm, c, (base * .82, base * .82, base * .8, 1))
    c = n.mix(dust, c, (.52, .52, .52, 1))
    c = n.mix(grime, c, (.10, .10, .10, 1))
    c = n.mix(crack, c, (.035, .035, .035, 1))
    rough = n.mix(chipm, .52, .85, dtype='FLOAT')
    rough = n.mix(dust, rough, .9, dtype='FLOAT')
    grain = n.node('ShaderNodeTexNoise', inputs={'Scale': 260.0, 'Detail': 2.0})
    n.link(P, grain.inputs['Vector'])
    h = n.math('ADD', n.math('MULTIPLY', crack, -1.0), n.math('MULTIPLY', chipm, -.8))
    h = n.math('ADD', h, n.math('MULTIPLY', grain.outputs['Fac'], .06))
    bump = n.node('ShaderNodeBump', inputs={'Strength': .35, 'Distance': .0015})
    n.link(h, bump.inputs['Height'])
    bs = n.node('ShaderNodeBsdfPrincipled', inputs={'Specular IOR Level': .32, 'Subsurface Weight': .12,
                                                    'Subsurface Scale': .006, 'IOR': 1.5})
    n.link(c, bs.inputs['Base Color']); n.link(rough, bs.inputs['Roughness'])
    n.link(bump.outputs[0], bs.inputs['Normal'])
    bs.inputs['Subsurface Radius'].default_value = (1., .95, .9)
    out = n.node('ShaderNodeOutputMaterial')
    n.link(bs.outputs[0], out.inputs['Surface'])
    return m


def mat_iron(name="iron", base=.07, rust=.6, paint=0.0, streak=1.0, scale=1.0, tex=None, tex_scale=.5, tex_mix=.7):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = NT(m.node_tree)
    tc = n.node('ShaderNodeTexCoord')
    P0 = tc.outputs['Object']
    pv = n.node('ShaderNodeVectorMath', operation='SCALE', inputs={'Scale': 1.0 / scale})
    n.link(P0, pv.inputs[0])
    P = pv.outputs[0]
    st = n.node('ShaderNodeMapping', inputs={'Scale': (6.0, 6.0, .35)})
    n.link(P, st.inputs['Vector'])
    sn = n.node('ShaderNodeTexNoise', inputs={'Scale': 3.0, 'Detail': 6.0, 'Roughness': .6})
    n.link(st.outputs[0], sn.inputs['Vector'])
    streaks = n.math('MULTIPLY', n.ramp(sn.outputs['Fac'], .45, .75), streak)
    bn = n.node('ShaderNodeTexNoise', inputs={'Scale': 1.2, 'Detail': 8.0, 'Roughness': .65})
    n.link(P, bn.inputs['Vector'])
    bloom = n.ramp(bn.outputs['Fac'], .62 - .12 * rust, .72 - .12 * rust)
    pit = n.node('ShaderNodeTexVoronoi', inputs={'Scale': 90.0})
    n.link(P, pit.inputs['Vector'])
    pits = n.ramp(pit.outputs['Distance'], .12, .0)
    fine = n.node('ShaderNodeTexNoise', inputs={'Scale': 40.0, 'Detail': 10.0, 'Roughness': .7})
    n.link(P, fine.inputs['Vector'])
    rustm = n.math('MAXIMUM', bloom, n.math('MULTIPLY', streaks, .7))
    rustm = n.math('MULTIPLY', rustm, n.ramp(fine.outputs['Fac'], .3, .6, .6, 1.))
    steel = n.mix(n.ramp(fine.outputs['Fac'], .3, .7), (base, base, base * 1.02, 1), (base * 1.6, base * 1.6, base * 1.6, 1))
    tnorm = trough = None
    if tex:
        import noise_assets as na
        maps = na.fetch(tex, "2k")["maps"]
        uvm = n.node('ShaderNodeMapping', inputs={'Scale': (tex_scale, tex_scale, tex_scale)})
        n.link(tc.outputs['UV'], uvm.inputs['Vector'])

        def img(path, colour):
            t = n.node('ShaderNodeTexImage')
            t.image = bpy.data.images.load(path, check_existing=True)
            t.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
            n.link(uvm.outputs[0], t.inputs['Vector'])
            return t.outputs['Color']
        tcol = img(maps["color"], True)
        steel = n.mix(tex_mix, steel, n.mix(.55, tcol, (0, 0, 0, 1), blend='MULTIPLY'))
        if "rough" in maps:
            trough = img(maps["rough"], False)
        if "normal" in maps:
            nm = n.node('ShaderNodeNormalMap', inputs={'Strength': .8})
            n.link(img(maps["normal"], False), nm.inputs['Color'])
            tnorm = nm.outputs[0]
    rustc = n.mix(n.ramp(fine.outputs['Fac'], .2, .8), (.09, .045, .025, 1), (.21, .11, .05, 1))
    c = n.mix(n.math('MULTIPLY', rustm, .8 if tex else 1.), steel, rustc)
    if paint > 0:
        pn = n.node('ShaderNodeTexNoise', inputs={'Scale': 2.2, 'Detail': 9.0, 'Roughness': .7})
        n.link(P, pn.inputs['Vector'])
        paintm = n.math('MULTIPLY', n.ramp(pn.outputs['Fac'], .42, .46), paint)
        c = n.mix(paintm, c, (.035, .036, .038, 1))
    ao = n.node('ShaderNodeAmbientOcclusion', samples=8, inputs={'Distance': .25})
    c = n.mix(n.ramp(ao.outputs['AO'], .3, 1., .75, 0.), c, (.012, .011, .01, 1))
    metal = n.math('SUBTRACT', 1.0, n.math('MAXIMUM', rustm, 0.15))
    rough = n.mix(rustm, n.ramp(fine.outputs['Fac'], .2, .8, .38, .62), .92, dtype='FLOAT')
    if trough is not None:
        rough = n.mix(.5, rough, trough, dtype='FLOAT')
    h = n.math('ADD', n.math('MULTIPLY', rustm, .6), n.math('MULTIPLY', pits, -.5))
    h = n.math('ADD', h, n.math('MULTIPLY', fine.outputs['Fac'], .4))
    bump = n.node('ShaderNodeBump', inputs={'Strength': .45, 'Distance': .002})
    n.link(h, bump.inputs['Height'])
    if tnorm is not None:
        n.link(tnorm, bump.inputs['Normal'])
    bs = n.node('ShaderNodeBsdfPrincipled')
    n.link(c, bs.inputs['Base Color']); n.link(rough, bs.inputs['Roughness']); n.link(metal, bs.inputs['Metallic'])
    n.link(bump.outputs[0], bs.inputs['Normal'])
    out = n.node('ShaderNodeOutputMaterial')
    n.link(bs.outputs[0], out.inputs['Surface'])
    return m


def mat_simple(name, color, rough=.8, metal=0., emit=None, strength=0.):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs['Base Color'].default_value = (*color, 1)
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metal
    if emit:
        bs.inputs['Emission Color'].default_value = (*emit, 1)
        bs.inputs['Emission Strength'].default_value = strength
    return m


def mat_floor(name="pit_floor"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = NT(m.node_tree)
    co, _ = _coords(n)
    g = n.node('ShaderNodeTexNoise', inputs={'Scale': 3.0, 'Detail': 10.0, 'Roughness': .7})
    n.link(co, g.inputs['Vector'])
    grit = n.node('ShaderNodeTexVoronoi', inputs={'Scale': 160.0})
    n.link(co, grit.inputs['Vector'])
    gm = n.ramp(grit.outputs['Distance'], .25, .05)
    c = n.mix(n.ramp(g.outputs['Fac'], .3, .7), (.025, .025, .025, 1), (.06, .06, .058, 1))
    c = n.mix(n.math('MULTIPLY', gm, .5), c, (.35, .35, .34, 1))
    bump = n.node('ShaderNodeBump', inputs={'Strength': .6, 'Distance': .004})
    n.link(n.math('ADD', gm, g.outputs['Fac']), bump.inputs['Height'])
    bs = n.node('ShaderNodeBsdfPrincipled', inputs={'Roughness': .93})
    n.link(c, bs.inputs['Base Color']); n.link(bump.outputs[0], bs.inputs['Normal'])
    out = n.node('ShaderNodeOutputMaterial')
    n.link(bs.outputs[0], out.inputs['Surface'])
    return m


def mat_haze(name, density=.02, anisotropy=.45, color=(1, 1, 1)):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = NT(m.node_tree)
    co, _ = _coords(n)
    nz = n.node('ShaderNodeTexNoise', inputs={'Scale': .35, 'Detail': 3.0})
    n.link(co, nz.inputs['Vector'])
    d = n.math('MULTIPLY', n.ramp(nz.outputs['Fac'], .3, .75, .55, 1.3), density)
    vol = n.node('ShaderNodeVolumePrincipled', inputs={'Anisotropy': anisotropy, 'Color': (*color, 1)})
    n.link(d, vol.inputs['Density'])
    out = n.node('ShaderNodeOutputMaterial')
    n.link(vol.outputs[0], out.inputs['Volume'])
    return m


def assign(ob, mat):
    if ob.data.materials:
        ob.data.materials[0] = mat
    else:
        ob.data.materials.append(mat)


def gn_instancer(name, src_col_or_obj, pick=False):
    g = bpy.data.node_groups.get(name)
    if g:
        return g
    g = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    g.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nd = g.nodes
    gi = nd.new('NodeGroupInput'); go = nd.new('NodeGroupOutput')
    iop = nd.new('GeometryNodeInstanceOnPoints')
    if isinstance(src_col_or_obj, bpy.types.Collection):
        ci = nd.new('GeometryNodeCollectionInfo')
        ci.inputs['Collection'].default_value = src_col_or_obj
        ci.inputs['Separate Children'].default_value = True
        ci.inputs['Reset Children'].default_value = True
        g.links.new(ci.outputs[0], iop.inputs['Instance'])
        iop.inputs['Pick Instance'].default_value = True
        ia = nd.new('GeometryNodeInputNamedAttribute'); ia.data_type = 'INT'
        ia.inputs['Name'].default_value = "idx"
        g.links.new(ia.outputs['Attribute'], iop.inputs['Instance Index'])
    else:
        oi = nd.new('GeometryNodeObjectInfo')
        oi.inputs['Object'].default_value = src_col_or_obj
        oi.inputs['As Instance'].default_value = True
        g.links.new(oi.outputs['Geometry'], iop.inputs['Instance'])
    ra = nd.new('GeometryNodeInputNamedAttribute'); ra.data_type = 'FLOAT_VECTOR'
    ra.inputs['Name'].default_value = "rot"
    e2r = nd.new('FunctionNodeEulerToRotation')
    g.links.new(ra.outputs['Attribute'], e2r.inputs[0])
    g.links.new(e2r.outputs[0], iop.inputs['Rotation'])
    sa = nd.new('GeometryNodeInputNamedAttribute'); sa.data_type = 'FLOAT_VECTOR'
    sa.inputs['Name'].default_value = "scl"
    g.links.new(sa.outputs['Attribute'], iop.inputs['Scale'])
    g.links.new(gi.outputs[0], iop.inputs['Points'])
    g.links.new(iop.outputs[0], go.inputs[0])
    return g


def point_cloud_object(name, col, pts, rots, scls, idxs=None, group=None):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", [c for p in pts for c in p])
    a = me.attributes.new("rot", 'FLOAT_VECTOR', 'POINT')
    a.data.foreach_set("vector", [c for r in rots for c in r])
    s = me.attributes.new("scl", 'FLOAT_VECTOR', 'POINT')
    s.data.foreach_set("vector", [c for v in scls for c in ((v, v, v) if isinstance(v, (int, float)) else v)])
    if idxs is not None:
        ia = me.attributes.new("idx", 'INT', 'POINT')
        ia.data.foreach_set("value", list(idxs))
    ob = mesh_object(name, me, col)
    if group:
        md = ob.modifiers.new("inst", 'NODES')
        md.node_group = group
    return ob


def rivet_mesh(name="rivet", r=.011, h=.007):
    me = bpy.data.meshes.get(name)
    if me:
        return me
    bm = bmesh.new()
    seg, rings = 14, 5
    verts = []
    for j in range(rings + 1):
        t = j / rings * (math.pi / 2)
        rr = r * math.cos(t) * (1.0 if j else 1.08)
        z = h * math.sin(t)
        ring = [bm.verts.new((rr * math.cos(2 * math.pi * i / seg), rr * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)]
        verts.append(ring)
    for j in range(rings):
        for i in range(seg):
            bm.faces.new((verts[j][i], verts[j][(i + 1) % seg], verts[j + 1][(i + 1) % seg], verts[j + 1][i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def hex_bolt_mesh(name="bolt", r=.0105, h=.0045):
    me = bpy.data.meshes.get(name)
    if me:
        return me
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, h / 2))
    washer = bmesh.new()
    bmesh.ops.create_cone(washer, cap_ends=True, segments=20, radius1=r * 1.45, radius2=r * 1.45, depth=.0015)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    washer.free()
    return me


def bevel_mod(ob, width=.002, segments=2, angle=40):
    md = ob.modifiers.new("bevel", 'BEVEL')
    md.width, md.segments = width, segments
    md.limit_method = 'ANGLE'
    md.angle_limit = math.radians(angle)
    md.harden_normals = False
    return md


def save(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, relative_remap=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    log("saved", path)
