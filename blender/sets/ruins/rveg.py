import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from rlib import NB


def mat_blade(name, base, tip, dry=True):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    h = nb.n("ShaderNodeAttribute", _attribute_name="t", _attribute_type="GEOMETRY").outputs["Fac"]
    v = nb.n("ShaderNodeAttribute", _attribute_name="var", _attribute_type="GEOMETRY").outputs["Fac"]
    col = nb.mix(h, base, tip)
    col = nb.mix(nb.math("MULTIPLY", v, 0.5), col, (0.55, 0.45, 0.3) if dry else (0.25, 0.32, 0.12), "MULTIPLY")
    ao = nb.n("ShaderNodeMapRange", Value=h, To__Min=0.45, To__Max=1.0).outputs[0]
    col = nb.mix(1.0, col, nb.n("ShaderNodeCombineXYZ", X=ao, Y=ao, Z=ao), "MULTIPLY")
    p = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=0.55 if dry else 0.45,
             Subsurface__Weight=0.0, Coat__Weight=0.0)
    tr = nb.n("ShaderNodeBsdfTranslucent", Color=col)
    mx = nb.n("ShaderNodeMixShader", Fac=0.28 if dry else 0.4)
    nb.set(mx.inputs[1], p.outputs[0])
    nb.set(mx.inputs[2], tr.outputs[0])
    nb.out(mx)
    return m


def mat_twig(name="SR_twig"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    tc = nb.n("ShaderNodeTexCoord")
    n = nb.n("ShaderNodeTexNoise", Vector=tc.outputs["Object"], Scale=40.0, Detail=4).outputs[0]
    col = nb.mix(n, (0.32, 0.27, 0.22), (0.55, 0.5, 0.44))
    nb.out(nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=0.8))
    return m


class Acc:
    def __init__(self):
        self.V, self.F, self.t, self.var = [], [], [], []

    def mesh(self, name, mat, col):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.V, [], self.F)
        me.update()
        for an, vals in (("t", self.t), ("var", self.var)):
            a = me.attributes.new(an, "FLOAT", "POINT")
            a.data.foreach_set("value", np.array(vals, np.float32))
        me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        return ob


def blade(acc, rng, base, H, W, az, lean, curl, twist, segs=6, var=0.0):
    d = Vector((math.cos(az), math.sin(az), 0))
    side = Vector((-d.y, d.x, 0))
    i0 = len(acc.V)
    for k in range(segs + 1):
        u = k / segs
        ang = lean + curl * u * u
        p = base + d * (H * math.sin(ang) * u) + Vector((0, 0, H * math.cos(ang) * u))
        w = W * (1 - u) ** 0.8 + 0.0004
        tw = twist * u
        s = side * math.cos(tw) + Vector((0, 0, 1)).cross(side) * math.sin(tw) * 0.3
        acc.V += [tuple(p - s * w * 0.5), tuple(p + s * w * 0.5)]
        acc.t += [u, u]
        acc.var += [var, var]
    for k in range(segs):
        a = i0 + 2 * k
        acc.F.append((a, a + 1, a + 3, a + 2))


def tuft(acc, rng, n, H, spread=0.05, seed_heads=0.0, var=None):
    var = rng.random() if var is None else var
    for i in range(n):
        r = spread * math.sqrt(rng.random())
        a = rng.uniform(0, 2 * math.pi)
        base = Vector((r * math.cos(a), r * math.sin(a), -0.02))
        h = H * rng.uniform(0.45, 1.0)
        out = a + rng.uniform(-0.6, 0.6)
        lean = rng.uniform(0.05, 0.55) * (0.4 + r / max(spread, 1e-3))
        blade(acc, rng, base, h, rng.uniform(0.003, 0.0065), out, lean, rng.uniform(0.1, 0.9), rng.uniform(-1.5, 1.5),
              var=min(1.0, max(0.0, var + rng.uniform(-0.2, 0.2))))
        if seed_heads and rng.random() < seed_heads:
            hs = h * rng.uniform(1.1, 1.4)
            blade(acc, rng, base, hs, 0.0018, out, lean * 0.5, 0.15, 0.0, var=0.9)
            top = base + Vector((math.cos(out), math.sin(out), 0)) * hs * math.sin(lean * 0.5) + Vector((0, 0, hs * math.cos(lean * 0.5)))
            blade(acc, rng, top - Vector((0, 0, 0.07)), 0.08, 0.009, out, lean * 0.5, 0.05, 0.0, segs=3, var=1.0)


def rosette(acc, rng, R, n=14, var=None):
    var = rng.random() if var is None else var
    for i in range(n):
        a = 2 * math.pi * i / n + rng.uniform(-0.2, 0.2)
        blade(acc, rng, Vector((0, 0, -0.005)), R * rng.uniform(0.6, 1.0), R * rng.uniform(0.18, 0.3), a,
              rng.uniform(1.0, 1.35), rng.uniform(0.0, 0.5), rng.uniform(-0.3, 0.3), segs=5, var=var)
    for i in range(rng.randint(1, 3)):
        h = R * rng.uniform(2.0, 4.0)
        blade(acc, rng, Vector((0, 0, 0)), h, 0.004, rng.uniform(0, 6.3), rng.uniform(0.0, 0.25), 0.1, 0, var=0.95)


def twig_bush(bm, rng, H, depth=0, base=Vector(), d=Vector((0, 0, 1)), r=0.012):
    L = H * rng.uniform(0.5, 0.8)
    end = base + d * L
    M = Matrix.Translation((base + end) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, segments=5, radius1=r, radius2=r * 0.6, depth=L, matrix=M, cap_ends=False)
    if depth < 3:
        for _ in range(rng.randint(2, 4)):
            nd = (d + Vector((rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9), rng.uniform(-0.1, 0.6)))).normalized()
            twig_bush(bm, rng, H * 0.62, depth + 1, base + d * L * rng.uniform(0.5, 1.0), nd, r * 0.6)


def build_kits(root):
    out = {}
    dry = mat_blade("SR_grass_dry", (0.42, 0.36, 0.22), (0.86, 0.78, 0.58))
    green = mat_blade("SR_grass_green", (0.16, 0.24, 0.07), (0.5, 0.56, 0.24), dry=False)
    weed = mat_blade("SR_weed", (0.2, 0.28, 0.1), (0.46, 0.5, 0.25), dry=False)
    twig = mat_twig()
    for name, mat, n_var, args in (("VEG_drygrass", dry, 8, dict(n=(40, 110), H=(0.22, 0.7), seed=0.25)),
                                   ("VEG_greengrass", green, 8, dict(n=(50, 120), H=(0.18, 0.55), seed=0.1))):
        c = bpy.data.collections.new(name)
        root.children.link(c)
        for i in range(n_var):
            rng = random.Random(hash((name, i)) & 0xffff)
            acc = Acc()
            tuft(acc, rng, rng.randint(*args["n"]), rng.uniform(*args["H"]), rng.uniform(0.03, 0.09), args["seed"])
            acc.mesh(f"{name}_{i}", mat, c)
        out[name] = c
    c = bpy.data.collections.new("VEG_weeds")
    root.children.link(c)
    for i in range(6):
        rng = random.Random(900 + i)
        acc = Acc()
        rosette(acc, rng, rng.uniform(0.06, 0.16), rng.randint(10, 18))
        acc.mesh(f"VEG_weed_{i}", weed, c)
    out["VEG_weeds"] = c
    c = bpy.data.collections.new("VEG_scrub")
    root.children.link(c)
    for i in range(5):
        rng = random.Random(950 + i)
        bm = bmesh.new()
        for _ in range(rng.randint(3, 6)):
            d = Vector((rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 1)).normalized()
            twig_bush(bm, rng, rng.uniform(0.4, 1.0), 0, Vector((0, 0, -0.03)), d, 0.016)
        me = bpy.data.meshes.new(f"VEG_scrub_{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(twig)
        ob = bpy.data.objects.new(f"VEG_scrub_{i}", me)
        c.objects.link(ob)
    out["VEG_scrub"] = c
    return out


def dust_motes(name, center, size, count, col, seed=0, drift=(0.02, 0.006, 0.004)):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.location = center
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    go = N("NodeGroupOutput")
    pts = N("GeometryNodePoints")
    pts.inputs["Count"].default_value = count
    rv = N("FunctionNodeRandomValue"); rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = tuple(-s / 2 for s in size)
    rv.inputs["Max"].default_value = tuple(s / 2 for s in size)
    rv.inputs["Seed"].default_value = seed
    L(rv.outputs[0], pts.inputs["Position"])
    rad = N("FunctionNodeRandomValue"); rad.data_type = "FLOAT"
    rad.inputs["Min"].default_value = 0.0004; rad.inputs["Max"].default_value = 0.0012
    L(rad.outputs[0], pts.inputs["Radius"])
    st = N("GeometryNodeInputSceneTime")
    pos = N("GeometryNodeInputPosition")
    no = N("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 0.6
    comb = N("ShaderNodeVectorMath"); comb.operation = "ADD"
    sc = N("ShaderNodeVectorMath"); sc.operation = "SCALE"
    L(st.outputs["Seconds"], sc.inputs["Scale"])
    sc.inputs[0].default_value = (0.05, 0.03, 0.08)
    L(pos.outputs[0], comb.inputs[0]); L(sc.outputs[0], comb.inputs[1])
    L(comb.outputs[0], no.inputs["Vector"])
    off = N("ShaderNodeVectorMath"); off.operation = "SUBTRACT"
    L(no.outputs["Color"], off.inputs[0]); off.inputs[1].default_value = (0.5, 0.5, 0.5)
    amp = N("ShaderNodeVectorMath"); amp.operation = "SCALE"; amp.inputs["Scale"].default_value = 0.35
    L(off.outputs[0], amp.inputs[0])
    dr = N("ShaderNodeVectorMath"); dr.operation = "SCALE"
    dr.inputs[0].default_value = drift
    L(st.outputs["Seconds"], dr.inputs["Scale"])
    tot = N("ShaderNodeVectorMath"); tot.operation = "ADD"
    L(amp.outputs[0], tot.inputs[0]); L(dr.outputs[0], tot.inputs[1])
    sp = N("GeometryNodeSetPosition")
    L(pts.outputs[0], sp.inputs["Geometry"]); L(tot.outputs[0], sp.inputs["Offset"])
    ico = N("GeometryNodeMeshIcoSphere"); ico.inputs["Radius"].default_value = 1.0; ico.inputs["Subdivisions"].default_value = 1
    ip = N("GeometryNodeInstanceOnPoints")
    L(sp.outputs[0], ip.inputs["Points"]); L(ico.outputs["Mesh"], ip.inputs["Instance"])
    rr = N("GeometryNodeInputRadius")
    L(rr.outputs[0], ip.inputs["Scale"])
    m = bpy.data.materials.get("SR_dust") or bpy.data.materials.new("SR_dust")
    nb = NB(m)
    p = nb.n("ShaderNodeBsdfPrincipled", Base__Color=(0.9, 0.82, 0.68), Roughness=0.6)
    tr = nb.n("ShaderNodeBsdfTranslucent", Color=(1.0, 0.9, 0.75))
    mx = nb.n("ShaderNodeMixShader", Fac=0.6)
    nb.set(mx.inputs[1], p.outputs[0]); nb.set(mx.inputs[2], tr.outputs[0])
    nb.out(mx)
    sm = N("GeometryNodeSetMaterial"); sm.inputs["Material"].default_value = m
    L(ip.outputs[0], sm.inputs["Geometry"])
    L(sm.outputs[0], go.inputs[0])
    md = ob.modifiers.new("dust", "NODES")
    md.node_group = ng
    ob.visible_shadow = False
    return ob


def mat_wing(name="SR_wing"):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    nb = NB(m)
    sp = nb.n("ShaderNodeAttribute", _attribute_name="sp", _attribute_type="INSTANCER").outputs["Fac"]
    uv = nb.n("ShaderNodeAttribute", _attribute_name="wuv", _attribute_type="GEOMETRY").outputs["Vector"]
    sep = nb.n("ShaderNodeSeparateXYZ", Vector=uv)
    r = nb.math("SQRT", nb.math("ADD", nb.math("MULTIPLY", sep.outputs[0], sep.outputs[0]),
                                 nb.math("MULTIPLY", sep.outputs[1], sep.outputs[1])))
    base = nb.mix(nb.ramp(sp, 0.33, 0.34), (0.86, 0.84, 0.74), (0.85, 0.36, 0.06))
    base = nb.mix(nb.ramp(sp, 0.72, 0.73), base, (0.36, 0.22, 0.1))
    tip = nb.ramp(r, 0.78, 0.9)
    col = nb.mix(tip, base, (0.05, 0.04, 0.035))
    vein = nb.n("ShaderNodeTexWave", Vector=uv, _wave_type="RINGS", Scale=6.0, Distortion=0.5).outputs["Fac"]
    col = nb.mix(nb.math("MULTIPLY", nb.ramp(vein, 0.8, 1.0), 0.35), col, (0.08, 0.06, 0.05))
    p = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=0.55, Sheen__Weight=0.4)
    tr = nb.n("ShaderNodeBsdfTranslucent", Color=col)
    mx = nb.n("ShaderNodeMixShader", Fac=0.35)
    nb.set(mx.inputs[1], p.outputs[0]); nb.set(mx.inputs[2], tr.outputs[0])
    nb.out(mx)
    return m


def _wing_mesh(side):
    name = f"SR_wing_{'R' if side > 0 else 'L'}"
    me = bpy.data.meshes.get(name)
    if me:
        return me
    n = 24
    pts = [(0.0, 0.0)]
    for k in range(n + 1):
        a = -math.pi / 2 + math.pi * k / n
        fore = 0.024 * (1.0 if a > 0 else 0.8) * (0.75 + 0.25 * math.cos(2 * a)) ** 0.5
        pts.append((side * fore * math.cos(a), 0.022 * math.sin(a) * (1.1 if a > 0 else 0.9)))
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x, y, 0.0) for x, y in pts], [], [(0, k, k + 1) for k in range(1, n + 1)])
    a = me.attributes.new("wuv", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", np.array([(abs(x) / 0.024, y / 0.024, 0.0) for x, y in pts], np.float32).ravel())
    me.materials.append(mat_wing())
    return me


def _live(node):
    return next(o for o in node.outputs if getattr(o, "enabled", True) and not getattr(o, "is_unavailable", False))


def butterflies(name, center, size, count, col, seed=0, hz=9.0):
    hide = bpy.data.collections.get("_butterfly_parts")
    if hide is None:
        hide = bpy.data.collections.new("_butterfly_parts")
        import rshot
        rshot.hidden_root().children.link(hide)
    parts = {}
    for side in (1, -1):
        nm = f"SR_wing_{'R' if side > 0 else 'L'}"
        parts[side] = bpy.data.objects.get(nm) or bpy.data.objects.new(nm, _wing_mesh(side))
        if parts[side].name not in hide.objects:
            hide.objects.link(parts[side])
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.location = center
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes.new, ng.links.new
    go = N("NodeGroupOutput")
    pts = N("GeometryNodePoints"); pts.inputs["Count"].default_value = count
    rv = N("FunctionNodeRandomValue"); rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (-size[0] / 2, -size[1] / 2, 0.0)
    rv.inputs["Max"].default_value = (size[0] / 2, size[1] / 2, size[2])
    rv.inputs["Seed"].default_value = seed
    L(rv.outputs[0], pts.inputs["Position"])
    st = N("GeometryNodeInputSceneTime")
    idx = N("GeometryNodeInputIndex")
    ph = N("FunctionNodeRandomValue"); ph.data_type = "FLOAT"
    ph.inputs["Min"].default_value, ph.inputs["Max"].default_value = 0.0, 100.0
    L(idx.outputs[0], ph.inputs["ID"])

    def math_(op, a, b):
        m = N("ShaderNodeMath"); m.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                L(v, m.inputs[i])
        return m.outputs[0]

    def vec(x, y, z):
        c = N("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            if isinstance(v, (int, float)):
                c.inputs[i].default_value = v
            else:
                L(v, c.inputs[i])
        return c.outputs[0]

    tt = math_("ADD", math_("MULTIPLY", st.outputs["Seconds"], 0.22), _live(ph))
    pos = N("GeometryNodeInputPosition")

    def noise4(scale, t):
        no = N("ShaderNodeTexNoise"); no.noise_dimensions = "4D"; no.inputs["Scale"].default_value = scale
        no.inputs["Detail"].default_value = 1.0
        L(pos.outputs[0], no.inputs["Vector"]); L(t, no.inputs["W"])
        sub = N("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"
        L(no.outputs["Color"], sub.inputs[0]); sub.inputs[1].default_value = (0.5, 0.5, 0.5)
        return sub.outputs[0]

    wander = N("ShaderNodeVectorMath"); wander.operation = "MULTIPLY"
    L(noise4(0.3, tt), wander.inputs[0]); wander.inputs[1].default_value = (4.0, 4.0, 1.6)
    tq = math_("MULTIPLY", tt, 9.0)
    flut = N("ShaderNodeVectorMath"); flut.operation = "MULTIPLY"
    L(noise4(0.3, tq), flut.inputs[0]); flut.inputs[1].default_value = (0.12, 0.12, 0.18)
    off = N("ShaderNodeVectorMath"); off.operation = "ADD"
    L(wander.outputs[0], off.inputs[0]); L(flut.outputs[0], off.inputs[1])
    tt2 = math_("ADD", tt, 0.02)
    ahead = N("ShaderNodeVectorMath"); ahead.operation = "MULTIPLY"
    L(noise4(0.3, tt2), ahead.inputs[0]); ahead.inputs[1].default_value = (4.0, 4.0, 1.6)
    dv = N("ShaderNodeVectorMath"); dv.operation = "SUBTRACT"
    L(ahead.outputs[0], dv.inputs[0]); L(wander.outputs[0], dv.inputs[1])
    dsep = N("ShaderNodeSeparateXYZ"); L(dv.outputs[0], dsep.inputs[0])
    yaw = math_("ARCTAN2", dsep.outputs[0], dsep.outputs[1])
    yaw = math_("MULTIPLY", yaw, -1.0)
    sp = N("GeometryNodeSetPosition")
    L(pts.outputs[0], sp.inputs["Geometry"]); L(off.outputs[0], sp.inputs["Offset"])
    beat = math_("COSINE", math_("MULTIPLY", math_("ADD", math_("MULTIPLY", st.outputs["Seconds"], hz), _live(ph)),
                                 2 * math.pi), 0.0)
    glide = N("ShaderNodeMapRange"); glide.inputs[1].default_value, glide.inputs[2].default_value = 0.55, 0.7
    gn = N("ShaderNodeTexNoise"); gn.noise_dimensions = "1D"; gn.inputs["Scale"].default_value = 0.6
    L(math_("ADD", st.outputs["Seconds"], _live(ph)), gn.inputs["W"])
    L(gn.outputs["Fac"], glide.inputs[0])
    flap = math_("ADD", 0.78, math_("MULTIPLY", beat, 0.62))
    mixf = N("ShaderNodeMix"); mixf.data_type = "FLOAT"
    L(glide.outputs[0], mixf.inputs["Factor"]); L(flap, mixf.inputs["A"]); mixf.inputs["B"].default_value = 0.35
    ang = mixf.outputs["Result"]
    stor = N("GeometryNodeStoreNamedAttribute"); stor.data_type = "FLOAT"; stor.domain = "POINT"
    stor.inputs["Name"].default_value = "sp"
    spv = N("FunctionNodeRandomValue"); spv.data_type = "FLOAT"
    spv.inputs["Seed"].default_value = seed + 5
    L(sp.outputs[0], stor.inputs["Geometry"]); L(_live(spv), stor.inputs["Value"])
    j = N("GeometryNodeJoinGeometry")
    scl = N("FunctionNodeRandomValue"); scl.data_type = "FLOAT"
    scl.inputs["Min"].default_value, scl.inputs["Max"].default_value = 0.8, 1.2
    for side in (1, -1):
        oi = N("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = parts[side]
        oi.inputs["As Instance"].default_value = True
        ip = N("GeometryNodeInstanceOnPoints")
        L(stor.outputs[0], ip.inputs["Points"]); L(oi.outputs["Geometry"], ip.inputs["Instance"])
        L(vec(0.0, math_("MULTIPLY", ang, -side), yaw), ip.inputs["Rotation"])
        L(_live(scl), ip.inputs["Scale"])
        L(ip.outputs[0], j.inputs[0])
    body = N("GeometryNodeMeshUVSphere")
    body.inputs["Segments"].default_value, body.inputs["Rings"].default_value = 8, 6
    body.inputs["Radius"].default_value = 0.0025
    tr = N("GeometryNodeTransform"); tr.inputs["Scale"].default_value = (1.0, 4.0, 1.0)
    L(body.outputs["Mesh"], tr.inputs["Geometry"])
    bm_ = bpy.data.materials.get("SR_bfly_body") or bpy.data.materials.new("SR_bfly_body")
    NB(bm_).out(NB(bm_).n("ShaderNodeBsdfPrincipled", Base__Color=(0.03, 0.025, 0.02), Roughness=0.7))
    smb = N("GeometryNodeSetMaterial"); smb.inputs["Material"].default_value = bm_
    L(tr.outputs[0], smb.inputs["Geometry"])
    ipb = N("GeometryNodeInstanceOnPoints")
    L(stor.outputs[0], ipb.inputs["Points"]); L(smb.outputs[0], ipb.inputs["Instance"])
    L(vec(0.0, 0.0, yaw), ipb.inputs["Rotation"]); L(_live(scl), ipb.inputs["Scale"])
    L(ipb.outputs[0], j.inputs[0])
    L(j.outputs[0], go.inputs[0])
    md = ob.modifiers.new("butterflies", "NODES")
    md.node_group = ng
    return ob


def mat_ivy(name="SR_ivy"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    oi = nb.n("ShaderNodeObjectInfo")
    rnd = nb.n("ShaderNodeAttribute", _attribute_name="leafvar", _attribute_type="INSTANCER").outputs["Fac"]
    col = nb.mix(rnd, (0.07, 0.13, 0.04), (0.22, 0.3, 0.08))
    col = nb.mix(nb.ramp(rnd, 0.85, 1.0), col, (0.42, 0.3, 0.1))
    tc = nb.n("ShaderNodeTexCoord")
    vein = nb.n("ShaderNodeTexWave", Vector=tc.outputs["Generated"], _wave_type="RINGS", Scale=3.0, Distortion=2.0)
    col = nb.mix(nb.math("MULTIPLY", vein.outputs["Fac"], 0.15), col, (0.6, 0.66, 0.4))
    p = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=0.32, Coat__Weight=0.25, Coat__Roughness=0.2)
    tr = nb.n("ShaderNodeBsdfTranslucent", Color=nb.mix(0.5, col, (0.4, 0.55, 0.1)))
    mx = nb.n("ShaderNodeMixShader", Fac=0.3)
    nb.set(mx.inputs[1], p.outputs[0]); nb.set(mx.inputs[2], tr.outputs[0])
    nb.out(mx)
    return m


def ivy_leaves(root):
    c = bpy.data.collections.new("VEG_ivyleaf")
    root.children.link(c)
    m = mat_ivy()
    for i in range(5):
        rng = random.Random(1200 + i)
        s = rng.uniform(0.04, 0.09)
        lobes = rng.choice((3, 5))
        bm = bmesh.new()
        ctr = bm.verts.new((0, s * 0.45, 0.012))
        ring = []
        n = 40
        for k in range(n):
            a = 2 * math.pi * k / n
            lob = 0.62 + 0.38 * abs(math.cos(a * lobes / 2)) ** 1.5
            r = s * 0.5 * lob * (1.0 - 0.25 * math.cos(a))
            x, y = r * math.sin(a), s * 0.45 + r * math.cos(a)
            z = 0.012 + 0.018 * (r / s) ** 2 - 0.006 * abs(x) / s
            ring.append(bm.verts.new((x, y, z)))
        for k in range(n):
            bm.faces.new((ctr, ring[k], ring[(k + 1) % n]))
        bmesh.ops.create_cone(bm, segments=4, radius1=0.0015, radius2=0.001, depth=s * 0.5,
                              matrix=Matrix.Translation((0, s * 0.1, 0.006)) @ Matrix.Rotation(-math.pi / 2 + 0.3, 4, "X"))
        me = bpy.data.meshes.new(f"VEG_ivyleaf_{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m)
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(f"VEG_ivyleaf_{i}", me)
        c.objects.link(ob)
    return c


def ivy_group(leaves):
    ng = bpy.data.node_groups.get("SR_ivy")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("SR_ivy", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for n, t, v in (("Density", "NodeSocketFloat", 900.0), ("Reach", "NodeSocketFloat", 3.0),
                    ("Hang", "NodeSocketFloat", 1.6), ("Seed", "NodeSocketInt", 0)):
        s = it.new_socket(n, in_out="INPUT", socket_type=t)
        s.default_value = v
    N, L = ng.nodes.new, ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    pos = N("GeometryNodeInputPosition")
    sep = N("ShaderNodeSeparateXYZ"); L(pos.outputs[0], sep.inputs[0])
    nz = N("ShaderNodeTexNoise"); nz.noise_dimensions = "2D"; nz.inputs["Scale"].default_value = 0.35
    L(pos.outputs[0], nz.inputs["Vector"])
    reach = N("ShaderNodeMath"); reach.operation = "MULTIPLY"
    L(nz.outputs["Fac"], reach.inputs[0]); L(gi.outputs["Reach"], reach.inputs[1])
    reach2 = N("ShaderNodeMath"); reach2.operation = "MULTIPLY"; reach2.inputs[1].default_value = 2.0
    L(reach.outputs[0], reach2.inputs[0])
    climb = N("ShaderNodeMath"); climb.operation = "LESS_THAN"
    L(sep.outputs[2], climb.inputs[0]); L(reach2.outputs[0], climb.inputs[1])
    bb = N("GeometryNodeBoundBox"); L(gi.outputs[0], bb.inputs[0])
    bsep = N("ShaderNodeSeparateXYZ"); L(bb.outputs["Max"], bsep.inputs[0])
    dtop = N("ShaderNodeMath"); dtop.operation = "SUBTRACT"
    L(bsep.outputs[2], dtop.inputs[0]); L(sep.outputs[2], dtop.inputs[1])
    nz2 = N("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 0.8
    L(pos.outputs[0], nz2.inputs["Vector"])
    hangk = N("ShaderNodeMath"); hangk.operation = "MULTIPLY"
    L(nz2.outputs["Fac"], hangk.inputs[0]); L(gi.outputs["Hang"], hangk.inputs[1])
    hang = N("ShaderNodeMath"); hang.operation = "LESS_THAN"
    L(dtop.outputs[0], hang.inputs[0]); L(hangk.outputs[0], hang.inputs[1])
    gate = N("ShaderNodeMath"); gate.operation = "GREATER_THAN"; gate.inputs[1].default_value = 0.52
    nz3 = N("ShaderNodeTexNoise"); nz3.inputs["Scale"].default_value = 1.3
    L(pos.outputs[0], nz3.inputs["Vector"]); L(nz3.outputs["Fac"], gate.inputs[0])
    either = N("ShaderNodeMath"); either.operation = "MAXIMUM"
    L(climb.outputs[0], either.inputs[0]); L(hang.outputs[0], either.inputs[1])
    mask = N("ShaderNodeMath"); mask.operation = "MULTIPLY"
    L(either.outputs[0], mask.inputs[0]); L(gate.outputs[0], mask.inputs[1])
    dens = N("ShaderNodeMath"); dens.operation = "MULTIPLY"
    L(mask.outputs[0], dens.inputs[0]); L(gi.outputs["Density"], dens.inputs[1])
    dp = N("GeometryNodeDistributePointsOnFaces")
    L(gi.outputs[0], dp.inputs["Mesh"]); L(dens.outputs[0], dp.inputs["Density"]); L(gi.outputs["Seed"], dp.inputs["Seed"])
    ci = N("GeometryNodeCollectionInfo"); ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ci.inputs["Collection"].default_value = leaves
    idx = N("FunctionNodeRandomValue"); idx.data_type = "INT"
    idx.inputs["Min"].default_value = 0; idx.inputs["Max"].default_value = 99
    scl = N("FunctionNodeRandomValue"); scl.data_type = "FLOAT"
    scl.inputs["Min"].default_value = 0.6; scl.inputs["Max"].default_value = 1.4
    ip = N("GeometryNodeInstanceOnPoints")
    L(dp.outputs["Points"], ip.inputs["Points"]); L(ci.outputs[0], ip.inputs["Instance"])
    ip.inputs["Pick Instance"].default_value = True
    L(idx.outputs[0], ip.inputs["Instance Index"])
    L(dp.outputs["Rotation"], ip.inputs["Rotation"]); L(scl.outputs[0], ip.inputs["Scale"])
    spin = N("FunctionNodeRandomValue"); spin.data_type = "FLOAT_VECTOR"
    spin.inputs["Min"].default_value = (-0.5, -0.5, 0.0); spin.inputs["Max"].default_value = (0.5, 0.5, 6.283)
    ri = N("GeometryNodeRotateInstances"); ri.inputs["Local Space"].default_value = True
    L(ip.outputs[0], ri.inputs["Instances"]); L(spin.outputs[0], ri.inputs["Rotation"])
    var = N("FunctionNodeRandomValue"); var.data_type = "FLOAT"
    sa = N("GeometryNodeStoreNamedAttribute"); sa.data_type = "FLOAT"; sa.domain = "INSTANCE"
    sa.inputs["Name"].default_value = "leafvar"
    L(ri.outputs[0], sa.inputs["Geometry"]); L(var.outputs[0], sa.inputs["Value"])
    j = N("GeometryNodeJoinGeometry")
    L(sa.outputs[0], j.inputs[0]); L(gi.outputs[0], j.inputs[0])
    L(j.outputs[0], go.inputs[0])
    return ng


def add_ivy(ob, leaves, density=900.0, reach=3.0, hang=1.6, seed=0):
    md = ob.modifiers.new("ivy", "NODES")
    md.node_group = ivy_group(leaves)
    ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if getattr(s, "in_out", "") == "INPUT"}
    for k, v in (("Density", density), ("Reach", reach), ("Hang", hang), ("Seed", seed)):
        getattr(md.properties.inputs, ids[k]).value = v
    for m in list(ob.modifiers):
        if m.type == "SUBSURF":
            bpy.context.view_layer.objects.active = ob
            with bpy.context.temp_override(object=ob):
                bpy.ops.object.modifier_move_to_index(modifier=m.name, index=len(ob.modifiers) - 1)
    return md
