import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "lib"))
import noise_assets as na

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = Path(ARGS[0]) if ARGS else HERE / "compare" / "bird_raw_hunyuan31.blend"
SRC_COL = ARGS[1] if len(ARGS) > 1 else SRC.stem
OUT = HERE / "bird.blend"
PROPS = dict(flap=.27, glide=0.0, fold=1.0, spread=1.0, head_yaw=0.0, head_pitch=0.0, head_tilt=0.0, tail=0.0,
             legs=1.0)
WORK = 10.0
FOLD_FIT = (.6, (.05, .12, -.05))


def load_mesh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(SRC), link=False) as (src, dst):
        dst.collections = [SRC_COL]
    ob = [o for o in dst.collections[0].all_objects if o.type == "MESH"][0]
    bpy.context.scene.collection.objects.link(ob)
    ob.name = ob.data.name = "bird_body"
    plumage(ob)
    return ob


SLATE, RUST, CREAM = (.010, .016, .042), (.32, .065, .022), (.60, .50, .36)


def plumage(ob, remap=True):
    old = ob.data.materials[0]
    col_img = next(n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE"
                   and n.outputs["Color"].links and n.outputs["Color"].links[0].to_socket.name == "Base Color")
    nrm_img = next((n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE"
                    and n.outputs["Color"].links and n.outputs["Color"].links[0].to_node.type == "NORMAL_MAP"), None)
    m = bpy.data.materials.new("bird_plumage")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new

    def math(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    def ramp(v, a, b, lo=0.0, hi=1.0):
        n = N("ShaderNodeMapRange"); n.clamp = True
        L(v, n.inputs["Value"])
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
        n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = lo, hi
        return n.outputs["Result"]

    def mix(fac, a, b):
        n = N("ShaderNodeMix"); n.data_type = "RGBA"
        L(fac, n.inputs["Factor"])
        for sock, v in ((n.inputs["A"], a), (n.inputs["B"], b)):
            if isinstance(v, tuple):
                sock.default_value = (*v, 1)
            else:
                L(v, sock)
        return n.outputs["Result"]
    out = N("ShaderNodeOutputMaterial")
    bsdf = N("ShaderNodeBsdfPrincipled")
    L(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tex = N("ShaderNodeTexImage"); tex.image = col_img
    hsv = N("ShaderNodeSeparateColor"); hsv.mode = "HSV"
    L(tex.outputs["Color"], hsv.inputs["Color"])
    H, S, Vv = hsv.outputs[0], hsv.outputs[1], hsv.outputs[2]
    if remap:
        rust = math("MULTIPLY", math("MULTIPLY", ramp(math("ABSOLUTE", math("SUBTRACT", H, .065)), .07, .035),
                                     ramp(S, .3, .52)), ramp(Vv, .72, .58))
        cream = math("MULTIPLY", ramp(Vv, .55, .72), ramp(S, .5, .28))
        gen = N("ShaderNodeTexCoord")
        gx = N("ShaderNodeSeparateXYZ")
        L(gen.outputs["Generated"], gx.inputs["Vector"])
        cream = math("MULTIPLY", cream, ramp(math("ABSOLUTE", math("SUBTRACT", gx.outputs["X"], .5)), .13, .09))
        slate_m = math("SUBTRACT", 1.0, math("ADD", rust, cream), clamp=True)
        tone = ramp(Vv, .05, .55, .25, 1.35)
        base = mix(cream, SLATE, CREAM)
        base = mix(rust, base, RUST)
        toned = N("ShaderNodeMix"); toned.data_type = "RGBA"; toned.blend_type = "MULTIPLY"
        toned.inputs["Factor"].default_value = 1.0
        L(base, toned.inputs["A"])
        tv = N("ShaderNodeCombineColor")
        for i in range(3):
            L(tone, tv.inputs[i])
        L(tv.outputs["Color"], toned.inputs["B"])
        L(toned.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        slate_m = math("MULTIPLY", ramp(Vv, .42, .25), ramp(math("ABSOLUTE", math("SUBTRACT", H, .62)), .14, .06))
        gam = N("ShaderNodeGamma"); gam.inputs["Gamma"].default_value = 1.15
        L(tex.outputs["Color"], gam.inputs["Color"])
        L(gam.outputs["Color"], bsdf.inputs["Base Color"])
    L(ramp(slate_m, 0, 1, .62, .42), bsdf.inputs["Roughness"])
    L(math("MULTIPLY", slate_m, 420.0), bsdf.inputs["Thin Film Thickness"])
    bsdf.inputs["Thin Film IOR"].default_value = 1.56
    L(math("MULTIPLY", slate_m, .12), bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = .32
    L(math("MULTIPLY", math("SUBTRACT", 1.0, slate_m), .45), bsdf.inputs["Sheen Weight"])
    bsdf.inputs["Sheen Roughness"].default_value = .45
    tc = N("ShaderNodeTexCoord")
    barbs = N("ShaderNodeTexWave"); barbs.wave_type = "BANDS"; barbs.bands_direction = "DIAGONAL"
    barbs.inputs["Scale"].default_value = 900.0
    barbs.inputs["Distortion"].default_value = 6.0
    L(tc.outputs["Object"], barbs.inputs["Vector"])
    scal = N("ShaderNodeTexVoronoi"); scal.feature = "F1"
    scal.inputs["Scale"].default_value = 160.0
    L(tc.outputs["Object"], scal.inputs["Vector"])
    h = math("ADD", math("MULTIPLY", barbs.outputs["Fac"], .35), math("MULTIPLY", scal.outputs["Distance"], .65))
    bump = N("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .6
    bump.inputs["Distance"].default_value = .0004
    L(h, bump.inputs["Height"])
    if nrm_img is not None:
        nimg = N("ShaderNodeTexImage"); nimg.image = nrm_img
        nm = N("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.2
        L(nimg.outputs["Color"], nm.inputs["Color"])
        L(nm.outputs["Normal"], bump.inputs["Normal"])
    L(bump.outputs["Normal"], bsdf.inputs["Normal"])
    L(bump.outputs["Normal"], bsdf.inputs["Coat Normal"])
    ob.data.materials.clear()
    ob.data.materials.append(m)


HERO = (HERE / "hero" / "bird_hero_h36.blend", "bird_hero_h36")
HERO_BONES = ("body", "neck", "head", "tail", "tail.L", "tail.R")


def build_hero(rig, flight):
    path, cname = HERO
    if not path.exists():
        print("[bird] no hero mesh", path)
        return None
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.collections = [cname]
    ob = [o for o in dst.collections[0].all_objects if o.type == "MESH"][0]
    bpy.context.scene.collection.objects.link(ob)
    ob.name = ob.data.name = "bird_body_hero"
    plumage(ob, remap=False)
    me = ob.data
    vs = [v.co for v in me.vertices]
    dx = max(v.x for v in vs) - min(v.x for v in vs)
    dy = max(v.y for v in vs) - min(v.y for v in vs)
    if dx > dy:
        me.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
    vs = [v.co for v in me.vertices]
    y0, y1 = min(v.y for v in vs), max(v.y for v in vs)
    L = y1 - y0
    top0 = max(v.z for v in vs if v.y < y0 + .25 * L)
    top1 = max(v.z for v in vs if v.y > y1 - .25 * L)
    if top1 > top0:
        me.transform(Matrix.Rotation(math.pi, 4, "Z"))
    for k, v in PROPS.items():
        rig[k] = v
    bpy.context.view_layer.update()
    ev = flight.evaluated_get(bpy.context.evaluated_depsgraph_get())
    fm = ev.to_mesh()
    fv = [ev.matrix_world @ v.co for v in fm.vertices]
    ev.to_mesh_clear()
    fy0, fy1, fz0 = min(v.y for v in fv), max(v.y for v in fv), min(v.z for v in fv)
    vs = [v.co for v in me.vertices]
    y0, y1, z0 = min(v.y for v in vs), max(v.y for v in vs), min(v.z for v in vs)
    xs = sum(v.x for v in vs) / len(vs)
    s = (fy1 - fy0) / (y1 - y0)
    me.transform(Matrix.Translation((-xs * s, fy0 - y0 * s, fz0 - z0 * s)) @ Matrix.Diagonal((s, s, s, 1)))
    add_eyes(ob)
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rig))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    keep = {vg.index for vg in ob.vertex_groups if vg.name in HERO_BONES}
    bodyg = ob.vertex_groups["body"]
    for v in me.vertices:
        ws = [(g.group, g.weight) for g in v.groups if g.group in keep]
        tot = sum(w for _, w in ws)
        if tot < 1e-3:
            bodyg.add([v.index], 1.0, "REPLACE")
        else:
            for gi, w in ws:
                ob.vertex_groups[gi].add([v.index], w / tot, "REPLACE")
    for vg in list(ob.vertex_groups):
        if vg.name not in HERO_BONES:
            ob.vertex_groups.remove(vg)
    me.calc_loop_triangles()
    print("[bird] hero", len(me.loop_triangles), "tris, scale", round(s, 4))
    return ob


ALIGN = (.5, .97)
DISSOLVE = (.75, .97)


def _ramp(a, b):
    return f"smoothstep({a},{b},fold)"


def _drive(o, path, expr, rig, index=-1, var=("fold", '["fold"]')):
    fc = o.driver_add(path, index) if index >= 0 else o.driver_add(path)
    d = fc.driver
    d.type = "SCRIPTED"
    v = d.variables.new()
    v.name = var[0]
    v.targets[0].id = rig
    v.targets[0].data_path = var[1]
    d.expression = expr


def _posture(o):
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    P = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    c = sum(P, Vector()) / len(P)
    syy = sum((p.y - c.y) ** 2 for p in P)
    szz = sum((p.z - c.z) ** 2 for p in P)
    syz = sum((p.y - c.y) * (p.z - c.z) for p in P)
    return c, .5 * math.atan2(2 * syz, syy - szz)


def add_swap(rig, ob, flight):
    rig["fold"] = 1.0
    bpy.context.view_layer.update()
    cf, pf = _posture(flight)
    ch, ph = _posture(ob)
    dp = ph - pf
    R = Matrix.Rotation(dp, 4, "X")
    loc = ch - (R @ cf)
    print("[bird] hand-over: pitch", round(math.degrees(dp), 1), "deg, offset", tuple(round(x, 4) for x in loc))
    w = _ramp(*ALIGN)
    md = flight.modifiers.new("handover_align", "NODES")
    md.node_group = _align_group()
    ids = {it.name: it.identifier for it in md.node_group.interface.items_tree if it.item_type == "SOCKET"
           and it.in_out == "INPUT" and it.name != "Geometry"}
    for name, expr in (("pitch", f"{dp:.5f}*{w}"), ("dy", f"{loc.y:.5f}*{w}"), ("dz", f"{loc.z:.5f}*{w}")):
        _drive(flight, f'modifiers["handover_align"].properties.inputs.{ids[name]}.value', expr, rig)
    v = _ramp(*DISSOLVE)
    for o, expr, hide in ((ob, v, f"fold < {DISSOLVE[0]}"), (flight, f"1-{v}", f"fold >= {DISSOLVE[1]}")):
        o["vis"] = 1.0
        _drive(o, '["vis"]', expr, rig)
        for prop in ("hide_render", "hide_viewport"):
            _drive(o, prop, hide, rig)
        for m in o.data.materials:
            _fade(m)


def _align_group():
    g = bpy.data.node_groups.get("bird_handover_align")
    if g:
        return g
    g = bpy.data.node_groups.new("bird_handover_align", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for n in ("pitch", "dy", "dz"):
        g.interface.new_socket(n, in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes.new, g.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    rot, mov = N("ShaderNodeCombineXYZ"), N("ShaderNodeCombineXYZ")
    L(gi.outputs["pitch"], rot.inputs["X"])
    L(gi.outputs["dy"], mov.inputs["Y"])
    L(gi.outputs["dz"], mov.inputs["Z"])
    tr = N("GeometryNodeTransform")
    L(gi.outputs["Geometry"], tr.inputs["Geometry"])
    L(rot.outputs["Vector"], tr.inputs["Rotation"])
    L(mov.outputs["Vector"], tr.inputs["Translation"])
    L(tr.outputs["Geometry"], go.inputs["Geometry"])
    return g


def _fade(m):
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    if not out.inputs["Surface"].links or any(n.type == "BSDF_TRANSPARENT" for n in nt.nodes):
        return
    surf = out.inputs["Surface"].links[0].from_socket
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_type, at.attribute_name = "OBJECT", "vis"
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(at.outputs["Fac"], mx.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
    nt.links.new(surf, mx.inputs[2])
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])


def add_eyes(ob):
    import numpy as np
    me = ob.data
    img = next(n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE"
               and n.image.colorspace_settings.name == "sRGB")
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    lum = px.reshape(h, w, 4)[..., :3].mean(-1)
    uv = me.uv_layers.active.data
    vs = [v.co for v in me.vertices]
    y0, y1 = min(v.y for v in vs), max(v.y for v in vs)
    L = y1 - y0
    ztop = max(v.z for v in vs if v.y < y0 + .16 * L)
    head = {}
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = vs[me.loops[li].vertex_index]
            if co.y > y0 + .16 * L or abs(co.x) < .004 * L or co.z < ztop - .06 * L:
                continue
            u, v = uv[li].uv
            if lum[min(int(v * h), h - 1), min(int(u * w), w - 1)] < .06:
                head.setdefault(1 if co.x > 0 else -1, []).append(co)
    eye = bpy.data.materials.new("bird_eye")
    eye.use_nodes = True
    b = eye.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.004, .003, .003, 1)
    b.inputs["Roughness"].default_value = .04
    b.inputs["Coat Weight"].default_value = 1.0
    b.inputs["Coat Roughness"].default_value = .01
    me.materials.append(eye)
    mi = len(me.materials) - 1
    bm = bmesh.new()
    bm.from_mesh(me)
    r = .0095 * L
    cs = {sd: sum(p, Vector()) / len(p) for sd, p in head.items() if len(p) >= 8}
    if not cs:
        return
    ax = sum(abs(c.x) for c in cs.values()) / len(cs)
    ay = sum(c.y for c in cs.values()) / len(cs)
    az = sum(c.z for c in cs.values()) / len(cs)
    from mathutils.kdtree import KDTree
    kd = KDTree(len(me.vertices))
    for v in me.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    for side in (1, -1):
        co, vi, _ = kd.find(Vector((side * ax, ay, az)))
        n = me.vertices[vi].normal
        c = co - n * .45 * r
        res = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=r,
                                        matrix=Matrix.Translation(c))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = mi
            f.smooth = True
        print("[bird] eye", side, tuple(round(x / WORK, 4) for x in c))
    bm.to_mesh(me)
    bm.free()


def verts(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def orient(ob):
    vs = verts(ob)
    ys = [v.y for v in vs]
    y0, y1 = min(ys), max(ys)
    L = y1 - y0
    body = [v for v in vs if abs(v.x) < .1 * (max(v.x for v in vs) - min(v.x for v in vs))]

    def spread(at_min):
        sel = [v for v in body if (v.y < y0 + .08 * L if at_min else v.y > y1 - .08 * L)]
        return sum(abs(v.x) for v in sel) / max(len(sel), 1)
    flip = spread(True) > spread(False)
    R = Matrix.Rotation(math.pi if flip else 0.0, 4, "Z")
    ob.data.transform(R)
    vs = verts(ob)
    span = max(v.x for v in vs) - min(v.x for v in vs)
    body = [v for v in vs if abs(v.x) < .12 * span]
    c = sum(body, Vector()) / len(body)
    ob.data.transform(Matrix.Translation(-c))
    ob.data.transform(Matrix.Diagonal((WORK,) * 3 + (1,)))
    print("[bird] flipped" if flip else "[bird] head already at -Y", "span", span)


def landmarks(ob):
    vs = verts(ob)
    xs = [v.x for v in vs]
    span = max(xs) - min(xs)
    body = [v for v in vs if abs(v.x) < .1 * span]
    yb0, yb1 = min(v.y for v in body), max(v.y for v in body)
    Lb = yb1 - yb0
    zc = sum(v.z for v in body) / len(body)

    def slab(cond):
        s = [v for v in vs if cond(v)]
        return (sum(s, Vector()) / len(s)) if s else None
    beak = min(body, key=lambda v: v.y)
    head = slab(lambda v: abs(v.x) < .1 * span and v.y < yb0 + .18 * Lb)
    neck = slab(lambda v: abs(v.x) < .1 * span and yb0 + .18 * Lb < v.y < yb0 + .3 * Lb)
    rump = slab(lambda v: abs(v.x) < .1 * span and yb0 + .55 * Lb < v.y < yb0 + .65 * Lb)
    tail_tips = {}
    for side in (1, -1):
        s = [v for v in vs if side * v.x > 0 and v.y > yb0 + .8 * Lb and abs(v.x) < .25 * span]
        tail_tips[side] = max(s, key=lambda v: v.y) if s else Vector((side * .05 * span, yb1, zc))
    tail_root = slab(lambda v: abs(v.x) < .05 * span and yb0 + .68 * Lb < v.y < yb0 + .75 * Lb)
    wing = {}
    for side in (1, -1):
        def lead(x0, x1):
            s = [v for v in vs if x0 <= side * v.x <= x1]
            if not s:
                return None
            ymin, ymax = min(v.y for v in s), max(v.y for v in s)
            front = [v for v in s if v.y < ymin + .3 * (ymax - ymin)]
            return sum(front, Vector()) / len(front)
        xm = max(side * v.x for v in vs)
        shoulder = lead(.07 * span, .09 * span)
        elbow = lead(.17 * span, .2 * span)
        wrist = lead(.27 * span, .3 * span)
        tip = max((v for v in vs if side * v.x > 0), key=lambda v: side * v.x)
        shoulder.x = side * .06 * span
        wing[side] = (shoulder, elbow, wrist, tip)
    feet = {}
    for side in (1, -1):
        s = [v for v in body if side * v.x >= 0 and abs(v.y - (yb0 + .45 * Lb)) < .2 * Lb]
        low = min(s, key=lambda v: v.z)
        feet[side] = low
    return dict(span=span, beak=beak, head=head, neck=neck, rump=rump, tail_root=tail_root, tail_tips=tail_tips,
                wing=wing, feet=feet, zc=zc, yb0=yb0, yb1=yb1)


def build_armature(lm):
    ad = bpy.data.armatures.new("bird_rig")
    rig = bpy.data.objects.new("bird_rig", ad)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ad.edit_bones
    Z = Vector((0, 0, 1))

    def bone(name, h, t, parent=None, roll_to=Z, connect=False):
        b = eb.new(name)
        b.head, b.tail = Vector(h), Vector(t)
        b.align_roll(roll_to)
        if parent:
            b.parent = eb[parent]
            b.use_connect = connect
        return b
    zc = lm["zc"]
    bone("body", (0, lm["rump"].y, zc), (0, lm["neck"].y, zc))
    bone("neck", lm["neck"], lm["head"], "body")
    bone("head", lm["head"], lm["beak"], "neck", connect=True)
    bone("tail", lm["rump"], lm["tail_root"], "body")
    for side, sfx in ((1, "L"), (-1, "R")):
        bone(f"tail.{sfx}", lm["tail_root"], lm["tail_tips"][side], "tail")
        sh, el, wr, tip = lm["wing"][side]
        bone(f"shoulder.{sfx}", (0, sh.y, sh.z), sh, "body")
        bone(f"arm.{sfx}", sh, el, f"shoulder.{sfx}", connect=True)
        bone(f"forearm.{sfx}", el, wr, f"arm.{sfx}", connect=True)
        bone(f"hand.{sfx}", wr, tip, f"forearm.{sfx}", connect=True)
        ft = lm["feet"][side]
        hip = Vector((side * .035 * lm["span"], ft.y - .02 * WORK, zc - .01 * WORK))
        knee = (hip + ft) / 2 + Vector((0, .006 * WORK, 0))
        bone(f"thigh.{sfx}", hip, knee, "body", roll_to=Vector((0, -1, 0)))
        bone(f"shin.{sfx}", knee, ft, f"thigh.{sfx}", connect=True, roll_to=Vector((0, -1, 0)))
        bone(f"foot.{sfx}", ft, ft + Vector((0, -.018 * WORK, -.002 * WORK)), f"shin.{sfx}", connect=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
    return rig


def skin(rig, body):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    empty = [vg.name for vg in body.vertex_groups if not any(w for w in [0])]
    print("[bird] vertex groups:", [vg.name for vg in body.vertex_groups])
    return empty


def solve_fold(rig, slope=1.6, dz=(-.1, .25, .12)):
    out = {}
    B = rig.data.bones
    for sfx, side in (("L", 1), ("R", -1)):
        a, f, h = B[f"arm.{sfx}"], B[f"forearm.{sfx}"], B[f"hand.{sfx}"]

        def V(x, y, z):
            return Vector((side * x, y, z)).normalized()
        d_a, d_f, d_h = V(.35, 1, dz[0]), V(.1, -1, dz[1]), V(-.25, 1, dz[2])
        outward = Vector((side, 0, slope)).normalized()

        def R(d):
            z = (outward - d * outward.dot(d)).normalized()
            return Matrix((d.cross(z), d, z)).transposed()
        Ra, Rf, Rh = R(d_a), R(d_f), R(d_h)
        ra, rf, rh = (b.matrix_local.to_3x3() for b in (a, f, h))
        ba = ra.inverted() @ Ra
        bf = (Ra @ ra.inverted() @ rf).inverted() @ Rf
        bh = (Rf @ rf.inverted() @ rh).inverted() @ Rh
        for nm, m in (("arm", ba), ("forearm", bf), ("hand", bh)):
            out[f"{nm}.{sfx}"] = tuple(m.to_euler("XYZ"))
    return out


def drivers(rig):
    for k, v in PROPS.items():
        rig[k] = v
        lo, hi = (-1.5, 1.5) if k.startswith("head") else (0.0, 1.0)
        if k == "flap":
            lo, hi = -1e6, 1e6
        rig.id_properties_ui(k).update(min=lo, max=hi)

    def drv(bone, path, idx, expr, props):
        pb = rig.pose.bones[bone]
        fc = pb.driver_add(path, idx)
        d = fc.driver
        d.type = "SCRIPTED"
        for p in props:
            var = d.variables.new()
            var.name = p
            var.targets[0].id = rig
            var.targets[0].data_path = f'["{p}"]'
        d.expression = expr
        return fc
    ALL = ("flap", "glide", "fold", "spread")
    FOLD = solve_fold(rig, *FOLD_FIT)
    el = "((.85*cos(6.2832*flap)+.12)*(1-glide)+.03*glide)"
    for sfx, s in (("L", 1), ("R", -1)):
        flight = {
            ("arm", 0): el,
            ("arm", 1): f"{s}*(-.12*sin(6.2832*flap))*(1-glide)",
            ("arm", 2): f"{s}*(.18+.25*(1-spread))",
            ("forearm", 0): "(.2*cos(6.2832*flap-.6))*(1-glide)",
            ("forearm", 1): "0",
            ("forearm", 2): f"{s}*(-.35*(1-spread))",
            ("hand", 0): "(.45*cos(6.2832*flap-1.1))*(1-glide)",
            ("hand", 1): "0",
            ("hand", 2): f"{s}*((.45+.6*(1-spread))*.5-.22)",
        }
        for (bone, ch), expr in flight.items():
            t = FOLD[f"{bone}.{sfx}"][ch]
            drv(f"{bone}.{sfx}", "rotation_euler", ch, f"({expr})*(1-fold)+{t:.5f}*fold", ALL)
        drv(f"tail.{sfx}", "rotation_euler", 2, f"{-s}*.38*tail", ("tail",))
        drv(f"thigh.{sfx}", "rotation_euler", 0, "-1.1*legs", ("legs",))
        drv(f"shin.{sfx}", "rotation_euler", 0, ".9*legs", ("legs",))
        drv(f"foot.{sfx}", "rotation_euler", 0, ".35*legs", ("legs",))
    drv("tail", "rotation_euler", 0, "-.25*tail", ("tail",))
    for b, share in (("neck", .4), ("head", .6)):
        drv(b, "rotation_euler", 2, f"{-share}*head_yaw", ("head_yaw",))
        drv(b, "rotation_euler", 0, f"{share}*head_pitch", ("head_pitch",))
        drv(b, "rotation_euler", 1, f"{share}*head_tilt", ("head_tilt",))
    drv("body", "location", 2, "-.04*cos(6.2832*flap)*(1-glide)*(1-fold)", ALL)


def key(rig, frame, interp="BEZIER", **vals):
    for k, v in vals.items():
        rig[k] = v
        rig.keyframe_insert(f'["{k}"]', frame=frame)


def new_action(rig, name):
    rig.animation_data_create()
    rig.animation_data.action = None
    for k, v in PROPS.items():
        rig[k] = v
    return name


def finish_action(rig, name, cyclic=False, linear=()):
    act = rig.animation_data.action
    act.name = name
    act.use_fake_user = True
    for fc in fcurves(act):
        prop = fc.data_path.split('"')[1]
        if prop in linear:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
            fc.extrapolation = "LINEAR"
        elif cyclic:
            fc.modifiers.new("CYCLES")
    act.use_frame_range = True
    rng = [k.co.x for fc in fcurves(act) for k in fc.keyframe_points]
    act.frame_range = (min(rng), max(rng))
    act.use_cyclic = cyclic
    rig.animation_data.action = None
    return act


def fcurves(act):
    if hasattr(act, "layers") and act.layers:
        return [fc for L in act.layers for s in L.strips for cb in s.channelbags for fc in cb.fcurves]
    return list(act.fcurves)


def actions(rig):
    out = []
    new_action(rig, "bird_flap")
    key(rig, 0, flap=0.0, glide=0.0, fold=0.0, spread=1.0, legs=0.0, tail=0.0)
    key(rig, 5, flap=1.0)
    out.append(finish_action(rig, "bird_flap", linear=("flap",)))
    new_action(rig, "bird_glide")
    key(rig, 0, flap=.27, glide=1.0, fold=0.0, spread=1.0, tail=.15, legs=0.0)
    key(rig, 24, flap=.27, glide=.92)
    key(rig, 48, flap=.27, glide=1.0)
    out.append(finish_action(rig, "bird_glide", cyclic=True))
    new_action(rig, "bird_land")
    key(rig, 0, flap=0.0, glide=0.0, fold=0.0, spread=1.0, tail=0.0, legs=0.0, head_pitch=0.0)
    key(rig, 5, flap=1.0)
    key(rig, 11, flap=2.0)
    key(rig, 18, flap=2.85, spread=.7, tail=.8, legs=.6)
    key(rig, 22, flap=3.0, glide=.6, spread=.55, tail=1.0, legs=1.0, head_pitch=.15)
    key(rig, 26, flap=3.45, glide=.2)
    key(rig, 28, flap=3.62, glide=.0, spread=.6, head_pitch=-.1)
    key(rig, 31, fold=.35, spread=.8, tail=.7)
    key(rig, 36, fold=.95, tail=.2, head_pitch=.05)
    key(rig, 40, fold=1.0, tail=0.0, head_pitch=0.0, glide=0.0, flap=3.62, spread=1.0)
    out.append(finish_action(rig, "bird_land"))
    new_action(rig, "bird_perch")
    snaps = [(0, 0, 0, 0), (10, .5, .05, .0), (22, .5, .05, .3), (31, -.35, .2, 0), (44, -.35, .2, -.25),
             (52, .1, -.15, 0), (63, .7, 0, .15), (75, .2, .1, 0), (86, 0, 0, 0), (96, 0, 0, 0)]
    key(rig, 0, fold=1.0, legs=1.0, tail=0.0, glide=0.0, flap=.27, spread=1.0)
    for f, yaw, pitch, tilt in snaps:
        key(rig, f, head_yaw=yaw, head_pitch=pitch, head_tilt=tilt)
        key(rig, f + 2 if f < 96 else f, head_yaw=yaw, head_pitch=pitch, head_tilt=tilt)
    key(rig, 56, tail=0.0)
    key(rig, 58, tail=.45)
    key(rig, 61, tail=0.0)
    key(rig, 70, fold=1.0)
    key(rig, 73, fold=.88)
    key(rig, 77, fold=1.0)
    key(rig, 96, fold=1.0, legs=1.0, tail=0.0)
    act = finish_action(rig, "bird_perch", cyclic=True)
    for fc in fcurves(act):
        if "head" in fc.data_path:
            pts = fc.keyframe_points
            for i, k in enumerate(pts):
                k.interpolation = "LINEAR" if i % 2 == 0 else "CONSTANT"
    out.append(act)
    new_action(rig, "bird_takeoff")
    key(rig, 0, fold=1.0, legs=1.0, tail=0.0, flap=.27, glide=0.0, spread=1.0, head_pitch=0.0)
    key(rig, 3, fold=1.0, head_pitch=.15, tail=.4)
    key(rig, 7, fold=0.0, flap=.0, spread=.8)
    key(rig, 11, flap=1.0, spread=1.0)
    key(rig, 15, flap=2.0, legs=.3, tail=.6)
    key(rig, 19, flap=3.0, legs=0.0, head_pitch=0.0)
    key(rig, 24, flap=4.0, tail=0.0)
    out.append(finish_action(rig, "bird_takeoff"))
    new_action(rig, "bird_fold")
    key(rig, 0, fold=0.0, flap=.27, glide=1.0, legs=1.0)
    key(rig, 10, fold=1.0)
    out.append(finish_action(rig, "bird_fold"))
    return out


def main():
    body = load_mesh()
    orient(body)
    lm = landmarks(body)
    print("[bird] landmarks", {k: (tuple(round(c, 3) for c in v) if isinstance(v, Vector) else v)
                               for k, v in lm.items() if k not in ("wing", "tail_tips", "feet")})
    rig = build_armature(lm)
    skin(rig, body)
    drivers(rig)
    acts = actions(rig)
    hero = build_hero(rig, body)
    meshes = [body] + ([hero] if hero else [])
    s = 1 / WORK
    rig.scale = (s, s, s)
    for o in bpy.context.scene.objects:
        o.select_set(o in [rig] + meshes)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    fc = rig.animation_data.drivers.find('pose.bones["body"].location', index=2)
    fc.driver.expression = fc.driver.expression.replace("-.04*", f"-{.04 * s:.4f}*")
    if hero:
        add_swap(rig, hero, body)
    for o in [rig] + meshes:
        assert max(o.dimensions) < 1.0, (o.name, tuple(o.dimensions))
    col = bpy.data.collections.new("bird")
    bpy.context.scene.collection.children.link(col)
    for o in [rig] + meshes + [o for o in bpy.context.scene.objects if o.parent in meshes]:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    col.asset_mark()
    col.asset_data.description = "NOISE v4 bird (swallow), rigged, parametric controls + actions"
    for k, v in PROPS.items():
        rig[k] = v
    bpy.context.view_layer.update()
    tips = {sfx: tuple(round(c, 3) for c in rig.matrix_world @ rig.pose.bones[f"hand.{sfx}"].tail)
            for sfx in ("L", "R")}
    wrists = {sfx: tuple(round(c, 3) for c in rig.matrix_world @ rig.pose.bones[f"hand.{sfx}"].head)
              for sfx in ("L", "R")}
    print("[bird] folded wingtips", tips, "wrists", wrists)
    bpy.ops.file.pack_all()
    tmp = OUT.with_name(".bird.saving.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(tmp, OUT)
    me = body.data
    me.calc_loop_triangles()
    na.library_add({
        "id": "bird", "kind": "rig/bird", "file": na.rel(OUT), "source": "fal (concept + image-to-3D) + hand rig",
        "endpoint": SRC_ENDPOINT, "request_id": SRC_REQUEST, "prompt": SRC_PROMPT,
        "licence": "fal output (commercial use ok)", "collection": "bird", "objects": ["bird_rig", "bird_body"] + (["bird_body_hero"] if hero else []),
        "actions": [a.name for a in acts], "props": PROPS, "tris": len(me.loop_triangles),
        "notes": "Barn swallow, scale 1 = body .19 m / span .34 m, origin at the body centre, facing -Y. "
                 "noise_assets.add_bird(name, parent=empty, scale=..) appends a fresh copy, parents it, and drives "
                 "the controls from the parent's custom props. See build_bird.py's docstring for the controls."})
    print("[bird] saved", OUT, [a.name for a in acts])


import json

_meta = json.loads((SRC.parent / "_raw" / SRC_COL / "meta.json").read_text()) if (SRC.parent / "_raw" / SRC_COL /
                                                                                   "meta.json").exists() else {}
SRC_ENDPOINT = _meta.get("endpoint")
SRC_REQUEST = _meta.get("request_id")
SRC_PROMPT = (_meta.get("concept") or {}).get("url") and "concept: " + json.dumps(_meta.get("concept", {}).get("url"))

if __name__ == "__main__":
    main()
