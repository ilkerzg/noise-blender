import json
import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

import rlib
from rlib import V

MAPS = os.path.join(rlib.HERE, "maps")


def link_kit(names):
    want = [n for n in names if n not in bpy.data.collections]
    if want:
        with bpy.data.libraries.load(rlib.KIT_BLEND, link=True, relative=True) as (src, dst):
            dst.collections = [n for n in src.collections if n in want]
    return {n: bpy.data.collections[n] for n in names}


def place(kitname, loc, rot=(0, 0, 0), scale=1.0, col=None, name=None):
    c = link_kit([kitname])[kitname]
    e = bpy.data.objects.new(name or kitname.replace("KIT_", "") + "_inst", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = c
    e.location = loc
    e.rotation_euler = rot
    e.scale = (scale,) * 3 if not isinstance(scale, (tuple, list)) else scale
    (col or bpy.context.scene.collection).objects.link(e)
    return e


def kit_material(name):
    if name not in bpy.data.materials:
        with bpy.data.libraries.load(rlib.KIT_BLEND, link=True, relative=True) as (src, dst):
            dst.materials = [name]
    return bpy.data.materials[name]


def graded_axis(lo, hi, flo, fhi, fine, coarse, grow=1.12):
    mid = list(np.arange(flo, fhi, fine)) + [fhi]
    left, x, s = [], flo, fine
    while x > lo:
        s = min(s * grow, coarse)
        x -= s
        left.append(max(x, lo))
    right, x, s = [], fhi, fine
    while x < hi:
        s = min(s * grow, coarse)
        x += s
        right.append(min(x, hi))
    return np.array(sorted(set(left[::-1] + mid + right)))


def terrain(name, hfun, xs, ys, col, mat, attrs=None, adaptive_px=1.0):
    X, Y = np.meshgrid(xs, ys)
    Z = hfun(X, Y)
    nx, ny = len(xs), len(ys)
    me = bpy.data.meshes.new(name)
    me.vertices.add(nx * ny)
    me.vertices.foreach_set("co", np.stack([X, Y, Z], -1).reshape(-1).astype(np.float32))
    i = np.arange(nx * ny).reshape(ny, nx)
    a_, b_, c_, d_ = i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]
    q = np.stack([np.stack([a_, b_, c_], -1), np.stack([a_, c_, d_], -1)], -2).reshape(-1)
    nf = 2 * (nx - 1) * (ny - 1)
    me.loops.add(nf * 3)
    me.loops.foreach_set("vertex_index", q.astype(np.int32))
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", np.arange(0, nf * 3, 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(nf, dtype=bool))
    me.update(calc_edges=True)
    for an, fn in (attrs or {}).items():
        a = me.attributes.new(an, "FLOAT", "POINT")
        a.data.foreach_set("value", np.clip(fn(X, Y, Z), 0, 1).reshape(-1).astype(np.float32))
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    me.materials.append(mat)
    if adaptive_px:
        rlib.adaptive(ob, pixel=adaptive_px)
    return ob


def plants_from_v2(shot, frames=None):
    fr = rlib.v2_frames(shot)
    out = []
    for side, key in ((0, "ankR"), (1, "ankL")):
        run = []
        for a, b in zip(fr, fr[1:]):
            pa, pb = a[key], b[key]
            if pa is None or pb is None:
                continue
            low = pb[1] < 0.085 + (0.0 if shot != "B5" else 10)
            still = math.dist(pa, pb) < 0.004
            if low and still:
                run.append(b)
            elif run:
                out.append(_plant(run, key, side)); run = []
        if run:
            out.append(_plant(run, key, side))
    return out


def _plant(run, key, side):
    p = np.mean([r[key] for r in run], 0)
    psi = run[0]["rot"][1]
    fwd = Vector((-math.sin(psi), -math.cos(psi), 0))
    c = V(p) + fwd * 0.055
    return dict(x=c.x, y=c.y, heading=math.atan2(fwd.y, fwd.x), side=side, frame=run[0]["f"])


def _foot_depth(u, v):
    d = np.zeros_like(u)
    heel = np.exp(-(((u + 0.085) / 0.034) ** 2 + (v / 0.03) ** 2))
    ball = np.exp(-(((u - 0.045) / 0.032) ** 2 + ((v + 0.004) / 0.043) ** 2))
    arch = np.exp(-(((u + 0.02) / 0.06) ** 2 + ((v - 0.022) / 0.014) ** 2))
    toes = np.zeros_like(u)
    for tu, tv, r in ((0.103, -0.03, 0.014), (0.105, -0.008, 0.011), (0.1, 0.01, 0.01), (0.093, 0.026, 0.009),
                      (0.082, 0.04, 0.008)):
        toes = np.maximum(toes, np.exp(-(((u - tu) / r) ** 2 + ((v - tv) / r) ** 2)))
    press = np.maximum.reduce([heel * 1.0, ball * 0.85, arch * 0.45, toes * 0.55])
    d -= 0.008 * np.clip(press * 1.3, 0, 1)
    r = np.sqrt((u / 0.14) ** 2 + (v / 0.065) ** 2)
    d += 0.0018 * np.exp(-((r - 1.1) / 0.25) ** 2) + 0.002 * np.exp(-(((u - 0.15) / 0.035) ** 2 + (v / 0.045) ** 2))
    return d


def footprint_map(shot, plants, x0, y0, x1, y1, px=0.004):
    W, H = int((x1 - x0) / px), int((y1 - y0) / px)
    D = np.zeros((H, W), np.float32)
    F = np.full((H, W), 1e6, np.float32)
    for p in plants:
        ci, cj = int((p["x"] - x0) / px), int((p["y"] - y0) / px)
        r = int(0.2 / px)
        i0, i1, j0, j1 = max(ci - r, 0), min(ci + r, W), max(cj - r, 0), min(cj + r, H)
        if i0 >= i1 or j0 >= j1:
            continue
        gx, gy = np.meshgrid(x0 + (np.arange(i0, i1) + 0.5) * px - p["x"], y0 + (np.arange(j0, j1) + 0.5) * px - p["y"])
        c, s = math.cos(p["heading"]), math.sin(p["heading"])
        u = gx * c + gy * s
        v = -gx * s + gy * c
        if p["side"] == 1:
            v = -v
        v = -v
        d = _foot_depth(u, v)
        m = np.abs(d) > 2e-4
        sub = F[j0:j1, i0:i1]
        newer = m & (sub > p["frame"])
        D[j0:j1, i0:i1] = np.where(newer & (np.abs(D[j0:j1, i0:i1]) < 1e-4), d, np.where(m, np.minimum(D[j0:j1, i0:i1], d), D[j0:j1, i0:i1]))
        F[j0:j1, i0:i1] = np.where(m, np.minimum(sub, p["frame"]), sub)
    os.makedirs(MAPS, exist_ok=True)
    path = os.path.join(MAPS, f"{shot}_prints.exr")
    img = bpy.data.images.new(f"{shot}_prints", W, H, alpha=False, float_buffer=True)
    pix = np.zeros((H, W, 4), np.float32)
    pix[..., 0] = D
    pix[..., 1] = F
    pix[..., 3] = 1
    img.pixels.foreach_set(pix.reshape(-1))
    img.filepath_raw = path
    img.file_format = "OPEN_EXR"
    img.save()
    bpy.data.images.remove(img)
    return path, (x0, y0, x1, y1)


def sand_with_prints(base_name, shot, prints):
    import rmat
    m = rmat.mat_sand(f"SR_sand_{shot}")
    if not prints:
        return m
    path, (x0, y0, x1, y1) = prints
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    disp = out.inputs["Displacement"].links[0].from_node
    h_in = disp.inputs["Height"]
    old = h_in.links[0].from_socket
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.vector_type = "POINT"
    mp.inputs["Location"].default_value = (-x0 / (x1 - x0), -y0 / (y1 - y0), 0)
    mp.inputs["Scale"].default_value = (1 / (x1 - x0), 1 / (y1 - y0), 1)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    im = nt.nodes.new("ShaderNodeTexImage")
    im.image = bpy.data.images.load(path, check_existing=True)
    im.image.colorspace_settings.name = "Non-Color"
    im.extension = "CLIP"
    im.interpolation = "Cubic"
    nt.links.new(mp.outputs[0], im.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(im.outputs["Color"], sep.inputs[0])
    add = nt.nodes.new("ShaderNodeMath"); add.operation = "ADD"
    nt.links.new(old, add.inputs[0]); nt.links.new(sep.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], h_in)
    return m


def scatter_group():
    ng = bpy.data.node_groups.get("SR_scatter")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("SR_scatter", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for n, t in (("Terrain", "NodeSocketObject"), ("Instances", "NodeSocketCollection"), ("Mask", "NodeSocketString"),
                 ("Density", "NodeSocketFloat"), ("Seed", "NodeSocketInt"), ("Scale Min", "NodeSocketFloat"),
                 ("Scale Max", "NodeSocketFloat"), ("Sink", "NodeSocketFloat"), ("Tilt", "NodeSocketFloat"),
                 ("Avoid", "NodeSocketCollection"), ("Avoid R", "NodeSocketFloat")):
        it.new_socket(n, in_out="INPUT", socket_type=t)
    N, L = ng.nodes.new, ng.links.new
    gi, go = N("NodeGroupInput"), N("NodeGroupOutput")
    oi = N("GeometryNodeObjectInfo"); oi.transform_space = "RELATIVE"
    L(gi.outputs["Terrain"], oi.inputs["Object"])
    na = N("GeometryNodeInputNamedAttribute"); na.data_type = "FLOAT"
    L(gi.outputs["Mask"], na.inputs["Name"])
    dm = N("ShaderNodeMath"); dm.operation = "MULTIPLY"
    L(na.outputs["Attribute"], dm.inputs[0]); L(gi.outputs["Density"], dm.inputs[1])
    dp = N("GeometryNodeDistributePointsOnFaces"); dp.distribute_method = "RANDOM"
    L(oi.outputs["Geometry"], dp.inputs["Mesh"]); L(dm.outputs[0], dp.inputs["Density"]); L(gi.outputs["Seed"], dp.inputs["Seed"])
    sc = N("FunctionNodeRandomValue"); sc.data_type = "FLOAT"
    L(gi.outputs["Scale Min"], sc.inputs["Min"]); L(gi.outputs["Scale Max"], sc.inputs["Max"]); L(gi.outputs["Seed"], sc.inputs["Seed"])
    sink = N("ShaderNodeMath"); sink.operation = "MULTIPLY"
    L(sc.outputs[0], sink.inputs[0]); L(gi.outputs["Sink"], sink.inputs[1])
    neg = N("ShaderNodeMath"); neg.operation = "MULTIPLY"; neg.inputs[1].default_value = -1.0
    L(sink.outputs[0], neg.inputs[0])
    cz = N("ShaderNodeCombineXYZ"); L(neg.outputs[0], cz.inputs[2])
    av = N("GeometryNodeCollectionInfo"); av.transform_space = "RELATIVE"
    L(gi.outputs["Avoid"], av.inputs["Collection"])
    real = N("GeometryNodeRealizeInstances"); L(av.outputs[0], real.inputs[0])
    prox = N("GeometryNodeProximity"); prox.target_element = "POINTS"
    L(real.outputs[0], prox.inputs[0])
    near = N("FunctionNodeCompare"); near.data_type = "FLOAT"; near.operation = "LESS_THAN"
    L(prox.outputs["Distance"], near.inputs[0]); L(gi.outputs["Avoid R"], near.inputs[1])
    dl = N("GeometryNodeDeleteGeometry"); dl.domain = "POINT"
    L(dp.outputs["Points"], dl.inputs["Geometry"]); L(near.outputs[0], dl.inputs["Selection"])
    sp = N("GeometryNodeSetPosition")
    L(dl.outputs[0], sp.inputs["Geometry"]); L(cz.outputs[0], sp.inputs["Offset"])
    ci = N("GeometryNodeCollectionInfo"); ci.transform_space = "ORIGINAL"
    L(gi.outputs["Instances"], ci.inputs["Collection"])
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    idx = N("FunctionNodeRandomValue"); idx.data_type = "INT"
    idx.inputs["Min"].default_value = 0; idx.inputs["Max"].default_value = 999
    L(gi.outputs["Seed"], idx.inputs["Seed"])
    rot = N("FunctionNodeRandomValue"); rot.data_type = "FLOAT_VECTOR"
    tiltn = N("ShaderNodeCombineXYZ"); tiltp = N("ShaderNodeCombineXYZ")
    ntl = N("ShaderNodeMath"); ntl.operation = "MULTIPLY"; ntl.inputs[1].default_value = -1.0
    L(gi.outputs["Tilt"], ntl.inputs[0])
    L(ntl.outputs[0], tiltn.inputs[0]); L(ntl.outputs[0], tiltn.inputs[1])
    L(gi.outputs["Tilt"], tiltp.inputs[0]); L(gi.outputs["Tilt"], tiltp.inputs[1]); tiltp.inputs[2].default_value = 6.2832
    L(tiltn.outputs[0], rot.inputs["Min"]); L(tiltp.outputs[0], rot.inputs["Max"])
    L(gi.outputs["Seed"], rot.inputs["Seed"])
    ip = N("GeometryNodeInstanceOnPoints")
    L(sp.outputs[0], ip.inputs["Points"]); L(ci.outputs[0], ip.inputs["Instance"])
    ip.inputs["Pick Instance"].default_value = True
    L(idx.outputs[0], ip.inputs["Instance Index"])
    L(rot.outputs[0], ip.inputs["Rotation"])
    L(sc.outputs[0], ip.inputs["Scale"])
    L(ip.outputs[0], go.inputs[0])
    return ng


def scatter(name, terrain_ob, coll, mask, density, seed=0, smin=0.6, smax=1.4, sink=0.15, tilt=0.35, col=None):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    (col or bpy.context.scene.collection).objects.link(ob)
    ob.cycles.use_camera_cull = True
    ob.cycles.use_distance_cull = smax < 0.5
    md = ob.modifiers.new("scatter", "NODES")
    md.node_group = scatter_group()
    ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if getattr(s, "in_out", "") == "INPUT"}
    for k, v in (("Terrain", terrain_ob), ("Instances", coll), ("Mask", mask), ("Density", density), ("Seed", seed),
                 ("Scale Min", smin), ("Scale Max", smax), ("Sink", sink), ("Tilt", tilt)):
        getattr(md.properties.inputs, ids[k]).value = v
    return ob


def ph_collection(aid, lod=1, keep=None):
    name = f"PH_{aid}"
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    d = os.path.join(rlib.PH, aid)
    import re
    blends = [f for f in os.listdir(d) if f.endswith(".blend")]
    res = lambda f: int(re.search(r"_(\d+)k\.blend$", f).group(1)) if re.search(r"_(\d+)k\.blend$", f) else 0
    blend = os.path.join(d, max(blends, key=res))
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        lods = sorted({int(re.search(r"_LOD(\d+)$", n).group(1)) for n in src.objects if re.search(r"_LOD\d+$", n)})
        want = (lods[-1] if lod < 0 else min(lod, lods[-1])) if lods else 0
        names = [n for n in src.objects if re.search(r"_LOD\d+$", n) is None or n.endswith(f"_LOD{want}")]
        names = [n for n in names if "geometry_nodes" not in n and (keep is None or keep(n))]
        dst.objects = names
    c = bpy.data.collections.new(name)
    for ob in dst.objects:
        if ob is not None and ob.type == "MESH":
            c.objects.link(ob)
    for im in bpy.data.images:
        if im.filepath and not os.path.exists(bpy.path.abspath(im.filepath)):
            cand = os.path.join(d, "textures", os.path.basename(im.filepath))
            if os.path.exists(cand):
                im.filepath = cand
    return c


def hidden_root():
    c = rlib.collection("_instances")
    bpy.context.view_layer.layer_collection.children[c.name].exclude = True
    return c


def add_man(shot, col_name="CHAR"):
    f0, f1 = rlib.SHOTS[shot]
    fr0 = rlib.v2_at(shot, f0)
    psi0 = fr0["rot"][1] + 0.5 * fr0["twist"]
    root = bpy.data.objects.new("CHAR_ROOT", None)
    bpy.context.scene.collection.objects.link(root)
    root.location = V(fr0["root"][0], 0.0, fr0["root"][2])
    root.location.z = fr0["root"][1]
    root.rotation_euler = (0, 0, rlib.yaw_b(psi0))
    root.empty_display_size = 0.3
    char_blend = os.path.join(rlib.BL, "assets/char/noise-man.blend")
    motion = os.path.join(rlib.BL, f"assets/motions/{shot}.blend")
    rig = None
    if os.path.exists(char_blend):
        import noise_char as nc
        rig = nc.add_man(name="MAN", h=fr0["h"], collection=col_name, lod="hero")
        rig.parent = root
        rig.matrix_parent_inverse = Matrix()
        rig.location = (0, 0, 0)
        rig.rotation_euler = (0, 0, 0)
        for f in range(f0, f1 + 1, 4):
            nc.set_state(rig, frame=f, h=rlib.v2_at(shot, f)["h"])
        nc.set_state(rig, frame=f1, h=rlib.v2_at(shot, f1)["h"])
        speck(rig, shot)
        if os.path.exists(motion):
            apply_motion(rig, shot, motion)
            return root, rig, True
        _walk_standin(shot, root, rig)
        return root, rig, False
    p = os.path.join(rlib.OPEN, "shader/char/assets/noise-man.blend")
    with bpy.data.libraries.load(p, link=False) as (src, dst):
        dst.objects = list(src.objects)
    c = rlib.collection(col_name)
    for ob in dst.objects:
        c.objects.link(ob)
        if ob.name.split(".")[0] in ("shirt", "pants", "hair", "browhair", "lashes"):
            ob.hide_render = ob.hide_viewport = True
    rig = next(o for o in dst.objects if o.type == "ARMATURE")
    body = next(o for o in dst.objects if o.name.startswith("body"))
    por = bpy.data.materials.new("STANDIN_porcelain")
    nb = rlib.NB(por)
    b = nb.n("ShaderNodeBsdfPrincipled", Base__Color=(0.86, 0.83, 0.78), Roughness=0.25,
             Subsurface__Weight=0.25, Subsurface__Radius=(0.3, 0.25, 0.2), Coat__Weight=0.6, Coat__Roughness=0.08)
    nb.out(b)
    body.data.materials.clear()
    body.data.materials.append(por)
    mover = bpy.data.objects.new("STANDIN_MOVE", None)
    bpy.context.scene.collection.objects.link(mover)
    mover.parent = root
    rig.parent = mover
    rig.location = (0, 0, 0)
    rig.rotation_euler = (0, 0, 0)
    _walk_standin(shot, root, mover)
    return root, rig, False


def _walk_standin(shot, root, target):
    Mi = root.matrix_world.inverted() if root.parent is None else root.matrix_world.inverted()
    bpy.context.view_layer.update()
    Mi = root.matrix_world.inverted()
    yaw0 = root.rotation_euler.z
    for fr in rlib.v2_frames(shot)[::2]:
        p = V(fr["root"][0], 0.0, fr["root"][2])
        p.z = fr["root"][1]
        target.location = Mi @ p
        target.rotation_euler = (0, 0, rlib.yaw_b(fr["rot"][1] + 0.5 * fr["twist"]) - yaw0)
        target.keyframe_insert("location", frame=fr["f"])
        target.keyframe_insert("rotation_euler", frame=fr["f"])


def key_value_node(mat_or_world, label, values):
    nt = mat_or_world.node_tree
    n = nt.nodes.new("ShaderNodeValue")
    n.label = label
    vs = list(values.values())
    if max(vs) - min(vs) < 1e-4:
        n.outputs[0].default_value = vs[0]
        return n.outputs[0]
    for f, v in values.items():
        n.outputs[0].default_value = v
        n.outputs[0].keyframe_insert("default_value", frame=f)
    return n.outputs[0]


def local_arc(mat_or_world, shot, index, gain=1.0, per_cut=False):
    import noise_passes as npx
    vals = {fr["f"]: fr["local"][index] * gain for fr in rlib.v2_frames(shot)[::2]}
    if per_cut:
        plan = json.load(open(os.path.join(rlib.BL, f"edit/{shot}.json")))
        for cut in plan["cuts"]:
            a, b = cut["frames"]
            fs = [f for f in vals if a <= f <= b]
            if fs:
                mean = round(sum(vals[f] for f in fs) / len(fs), 3)
                for f in fs:
                    vals[f] = mean
    if max(vals.values()) <= 0:
        return
    s = key_value_node(mat_or_world, f"local_arc[{index}]", vals)
    npx.write_aov(mat_or_world, "local_arc", socket=s)


def machine_props(col, items):
    try:
        import noise_assets as na
    except ImportError:
        print("machine_props: lib/noise_assets.py not published yet:", [i[0] for i in items])
        return []
    out = []
    iron = kit_material("SR_iron")
    for aid, loc, rot, s in items:
        try:
            c = na.append_asset(aid)
        except Exception as e:
            print(f"machine_props: {aid} not available yet ({e})")
            continue
        for ob in list(c.all_objects):
            if ob.name.split(".")[-1] in ("arm", "yoke"):
                c.objects.unlink(ob) if ob.name in c.objects else None
                continue
            if ob.type != "MESH":
                continue
            for i, m in enumerate(ob.data.materials):
                if m and "glass" not in m.name.lower() and "lens" not in m.name.lower().split(".")[-1]:
                    ob.data.materials[i] = iron
        e = place_collection(c, loc, rot, s, col)
        out.append(e)
    return out


def place_collection(c, loc, rot=(0, 0, 0), s=1.0, col=None):
    e = bpy.data.objects.new(c.name + "_inst", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = c
    e.location, e.rotation_euler, e.scale = loc, rot, (s, s, s)
    (col or bpy.context.scene.collection).objects.link(e)
    if c.name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(c)
    return e


def kit_object(colname, index, loc, rot=(0, 0, 0), scale=1.0, col=None, name=None):
    c = link_kit([colname])[colname]
    src = sorted(c.objects, key=lambda o: o.name)[index % len(c.objects)]
    ob = bpy.data.objects.new(name or f"{src.name}_{index}", src.data)
    ob.location, ob.rotation_euler = loc, rot
    ob.scale = (scale,) * 3 if not isinstance(scale, (tuple, list)) else scale
    for m in src.modifiers:
        if m.type == "SUBSURF":
            rlib.adaptive(ob, pixel=m.adaptive_pixel_size)
    (col or bpy.context.scene.collection).objects.link(ob)
    return ob


def speck(rig, shot):
    import noise_passes as npx
    f0, f1 = rlib.SHOTS[shot]
    for f in range(f0, f1 + 1):
        rig["bead"] = float(npx.speck_level(shot, f))
        rig.keyframe_insert('["bead"]', frame=f)


def spill(mat, bead_ob, shot, radius=0.35, gain=0.5):
    import noise_passes as npx
    if mat is None or bead_ob is None or mat.library:
        return
    nt = mat.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.object = bead_ob
    ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    f = nt.nodes.new("ShaderNodeMapRange"); f.inputs[1].default_value = radius; f.inputs[2].default_value = 0.0
    nt.links.new(ln.outputs["Value"], f.inputs[0])
    sq = nt.nodes.new("ShaderNodeMath"); sq.operation = "POWER"; sq.inputs[1].default_value = 2.0
    nt.links.new(f.outputs[0], sq.inputs[0])
    f0, f1 = rlib.SHOTS[shot]
    lvl = key_value_node(mat, "speck_level", {f: gain * npx.speck_level(shot, f) for f in range(f0, f1 + 1, 2)})
    g = nt.nodes.new("ShaderNodeMath"); g.operation = "MULTIPLY"
    nt.links.new(sq.outputs[0], g.inputs[0]); nt.links.new(lvl, g.inputs[1])
    cc = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(g.outputs[0], cc.inputs[1])
    npx.write_aov(mat, "amber", socket=cc.outputs[0])


def bead_of(rig):
    try:
        import noise_char as nc
        return nc.bead(rig)
    except Exception:
        return None


def spill_all(rig, shot, mats):
    b = bead_of(rig)
    for m in mats:
        spill(bpy.data.materials.get(m) if isinstance(m, str) else m, b, shot)


def apply_motion(rig, shot, path, ground=("ground",), sink=0.012):
    sys_path = os.path.join(rlib.OPEN, "shader/char/blender")
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    import motion_fit
    act = motion_fit.load_action(path, shot)
    motion_fit.set_action(rig, act)
    gobs = [bpy.data.objects[g] for g in ground if g in bpy.data.objects]
    bpy.context.view_layer.update()
    if gobs:
        fitted = motion_fit.fit_to_ground(rig, act, gobs, sink=sink, name=f"{shot}.fit")
        motion_fit.set_action(rig, fitted)
    return rig


def _bone_world(rig, name, tail=True):
    pb = rig.pose.bones[name]
    return rig.matrix_world @ (pb.tail if tail else pb.head)


def contact_ik(rig, side, target, keys, tip=("finger2-3", True), name=None):
    sc = bpy.context.scene
    f_full = next(f for f, v in keys if v >= 0.999)
    cur = sc.frame_current
    sc.frame_set(f_full)
    tipw = _bone_world(rig, f"{tip[0]}.{side}", tip[1])
    wr = _bone_world(rig, f"lowerarm02.{side}", True)
    sc.frame_set(cur)
    e = bpy.data.objects.new(name or f"IK_{side}_{f_full}", None)
    sc.collection.objects.link(e)
    e.location = Vector(target) - (tipw - wr)
    e.empty_display_size = 0.05
    c = rig.pose.bones[f"lowerarm02.{side}"].constraints.new("IK")
    c.name = e.name
    c.target = e
    c.chain_count = 4
    c.use_tail = True
    c.use_stretch = False
    for f, v in keys:
        c.influence = v
        c.keyframe_insert("influence", frame=f)
    return e, c


def plants_from_rig(rig, shot, ground_name="ground", step=2):
    sc = bpy.context.scene
    f0, f1 = rlib.SHOTS[shot]
    off = []
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type in ("NODES", "SUBSURF") and m.show_viewport and o != rig:
                m.show_viewport = False
                off.append(m)
    g = bpy.data.objects.get(ground_name)
    gi = g.matrix_world.inverted() if g else None

    def gz(p):
        if not g:
            return 0.0
        ok, hit, n, _ = g.ray_cast(gi @ (p + Vector((0, 0, 2))), Vector((0, 0, -1)), distance=6.0)
        return (g.matrix_world @ hit).z if ok else p.z - 0.07
    track = {"L": [], "R": []}
    for f in range(f0, f1 + 1, step):
        sc.frame_set(f)
        for s in ("L", "R"):
            a = _bone_world(rig, f"foot.{s}", False)
            t = _bone_world(rig, f"toe1-1.{s}", False)
            track[s].append((f, a.copy(), t.copy()))
    for m in off:
        m.show_viewport = True
    out = []
    for s, tr in track.items():
        run = []
        for (fa, a0, _), (fb, a1, t1) in zip(tr, tr[1:]):
            still = (a1 - a0).length < 0.006 * step
            low = a1.z - gz(a1) < 0.14
            if still and low:
                run.append((fb, a1, t1))
            elif run:
                if len(run) >= 3:
                    out.append(_plant_rig(run, s))
                run = []
        if len(run) >= 3:
            out.append(_plant_rig(run, s))
    return out


def _plant_rig(run, s):
    a = sum((r[1] for r in run), Vector()) / len(run)
    t = sum((r[2] for r in run), Vector()) / len(run)
    d = (t - a)
    c = a + d * 0.45
    return dict(x=c.x, y=c.y, heading=math.atan2(d.y, d.x), side=1 if s == "L" else 0, frame=run[0][0])


def _fcurves_of(idb):
    return rlib._fcurves(idb)


def anchor(name, loc, col=None):
    e = bpy.data.objects.new(name, None)
    e.location = loc
    e.empty_display_size = 0.2
    (col or bpy.context.scene.collection).objects.link(e)
    return e


def mirror_anchor(name, rig, bone, plane_z):
    e = anchor(name, (0, 0, 2 * plane_z))
    c = e.constraints.new("COPY_LOCATION")
    c.target, c.subtarget = rig, bone
    c.invert_z = True
    c.use_offset = True
    return e


def cameras(shot, anchors, fstop=2.8, clear_r=0.9):
    cam = rlib.camera(shot, fstop=fstop)
    cams = {}
    path = os.path.join(rlib.BL, f"edit/{shot}.json")
    if os.path.exists(path):
        import noise_cam as ncam
        bpy.context.view_layer.update()
        cams = ncam.apply_edit(bpy.context.scene, shot, anchors)
    bub = bpy.data.collections.get("CAM_BUBBLES") or bpy.data.collections.new("CAM_BUBBLES")
    if bub.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(bub)
    sc = bpy.context.scene
    f_keep = sc.frame_current
    plan = json.load(open(path)) if os.path.exists(path) else {"cuts": []}
    rng = {c["id"]: c["frames"] for c in plan["cuts"]}
    for cid, c in cams.items():
        a, b_ = rng.get(cid, (sc.frame_start, sc.frame_end))
        pts = []
        for f in list(range(a, b_ + 1, 2)) + [b_]:
            sc.frame_set(f)
            pts.append(tuple(c.matrix_world.translation))
        me = bpy.data.meshes.new(f"{c.name}.bubble")
        me.from_pydata(pts, [], [])
        bub.objects.link(bpy.data.objects.new(f"{c.name}.bubble", me))
    sc.frame_set(f_keep)
    for ob in bpy.data.objects:
        for md in ob.modifiers:
            if md.type == "NODES" and md.node_group and md.node_group.name == "SR_scatter":
                ids = {s.name: s.identifier for s in md.node_group.interface.items_tree if getattr(s, "in_out", "") == "INPUT"}
                getattr(md.properties.inputs, ids["Avoid"]).value = bub
                getattr(md.properties.inputs, ids["Avoid R"]).value = clear_r
    return cams


def _natlib():
    p = os.path.join(rlib.BL, "sets/nature")
    import sys
    if p not in sys.path:
        sys.path.append(p)
    import natlib
    return natlib


def meadow(terrain, rig=None, grass=150.0, seeds=12.0, flowers=4.0, under=24.0, wind=0.8, clear_r=1.0,
           hero_r=(1.2, 1.8), sway=True, hero_static=False):
    nl = _natlib()
    h = hidden_root()
    kc = bpy.data.collections.new("NAT_KIT")
    h.children.link(kc)
    plants = nl.build_meadow_kit(kc)
    und = nl.ph_understory(kc)
    body = None
    if rig is not None:
        try:
            import noise_char as nc
            body = nc.body(rig)
        except Exception:
            body = None
    params = dict(Grass_Density=grass, Seed_Density=seeds, Flower_Density=flowers, Under_Density=under,
                  Wind_Strength=wind)
    if rig is None:
        return nl.add_meadow(terrain, plants, und, static=True, **params)
    sc = bpy.context.scene
    f_keep = sc.frame_current
    path = []
    for f in range(sc.frame_start, sc.frame_end + 1, 3):
        sc.frame_set(f)
        p = rig.matrix_world @ rig.pose.bones["root"].head
        path.append((p.x, p.y))
    sc.frame_set(f_keep)
    me = terrain.data
    dens = np.empty(len(me.vertices), np.float32)
    me.attributes["dens"].data.foreach_get("value", dens)
    bub = bpy.data.collections.get("CAM_BUBBLES")
    pts = [tuple(o.matrix_world @ v.co) for o in (bub.objects if bub else []) if o.type == "MESH" for v in o.data.vertices]
    if pts:
        from mathutils.kdtree import KDTree
        kd = KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
        kd.balance()
        P = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", P)
        P = P.reshape(-1, 3)
        M = terrain.matrix_world
        Q = np.array(pts)
        W = P @ np.array(M.to_3x3()).T + np.array(M.translation)
        near = (dens > 0) & np.all((W >= Q.min(0) - clear_r) & (W <= Q.max(0) + clear_r), axis=1)
        for i in np.flatnonzero(near):
            d = kd.find(M @ Vector(P[i]))[2]
            if d < clear_r:
                dens[i] *= max(0.0, (d - 0.6 * clear_r) / (0.4 * clear_r))
        me.attributes["dens"].data.foreach_set("value", dens)
    col = terrain.users_collection[0]
    W = nl.layered_meadow(terrain, dens, path, plants, und, body, col, kc, params, hero_r=hero_r)
    if hero_static:
        h = W["hero"]
        for md in list(h.modifiers):
            if md.type == "NODES":
                h.modifiers.remove(md)
        nl.add_meadow(h, plants, und, static=True, name="NAT_MeadowHeroStatic", Include_Ground=False, **params)
        h.cycles.use_motion_blur = False
        h.cycles.use_deform_motion = False
    if not sway:
        kc.objects.unlink(W["mid_src"])
        col.objects.link(W["mid_src"])
        W["mid_src"].cycles.use_motion_blur = False
        bpy.data.objects.remove(W["sway"])
        W["sway"] = None
    return W


def nature_sky(sun_v2, strength=0.35, hdri="wasteland_clouds_puresky"):
    nl = _natlib()
    w = nl.world_sky(hdri, V(sun_v2).normalized(), strength=strength)
    return w


def sky_fill(world, fill=1.0, camera=1.0, glossy=None, sun=None, sun_k=1.0, sun_deg=(35.0, 4.0)):
    glossy = camera if glossy is None else glossy
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    s0 = bg.inputs["Strength"].default_value
    lp = nt.nodes.new("ShaderNodeLightPath")
    g = nt.nodes.new("ShaderNodeMath"); g.operation = "MULTIPLY_ADD"
    nt.links.new(lp.outputs["Is Glossy Ray"], g.inputs[0])
    g.inputs[1].default_value = s0 * (glossy - fill)
    g.inputs[2].default_value = s0 * fill
    k = nt.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY_ADD"
    cam = nt.nodes.new("ShaderNodeMath"); cam.operation = "MULTIPLY"
    nt.links.new(lp.outputs["Is Camera Ray"], cam.inputs[0])
    cam.inputs[1].default_value = 1.0
    nt.links.new(cam.outputs[0], k.inputs[0])
    k.inputs[1].default_value = s0 * (camera - fill)
    if sun is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nv = nt.nodes.new("ShaderNodeVectorMath"); nv.operation = "NORMALIZE"
        nt.links.new(tc.outputs["Generated"], nv.inputs[0])
        dt = nt.nodes.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"
        nt.links.new(nv.outputs[0], dt.inputs[0]); dt.inputs[1].default_value = tuple(V(sun).normalized())
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs[1].default_value = math.cos(math.radians(sun_deg[0]))
        mr.inputs[2].default_value = math.cos(math.radians(sun_deg[1]))
        mr.inputs[3].default_value, mr.inputs[4].default_value = 1.0, sun_k
        nt.links.new(dt.outputs["Value"], mr.inputs[0])
        cm = nt.nodes.new("ShaderNodeMath"); cm.operation = "MULTIPLY_ADD"
        nt.links.new(mr.outputs[0], cm.inputs[0]); cm.inputs[1].default_value = s0 * camera
        cm.inputs[2].default_value = -s0 * fill
        nt.links.new(cm.outputs[0], k.inputs[1])
    nt.links.new(g.outputs[0], k.inputs[2])
    nt.links.new(k.outputs[0], bg.inputs["Strength"])
    return world


def cam_fill(shot, cams, energy=1.5, color=(1.0, 0.86, 0.7), angle=50.0):
    import json
    plan = json.load(open(os.path.join(rlib.BL, f"edit/{shot}.json")))
    col = bpy.data.collections.get("CAM_FILL") or bpy.data.collections.new("CAM_FILL")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    f0, f1 = rlib.SHOTS[shot]
    out = []
    for cut in plan["cuts"]:
        cam = cams.get(cut["id"])
        if cam is None:
            continue
        ld = bpy.data.lights.new(f"{cam.name}.fill", "SUN")
        ld.color = color
        ld.angle = math.radians(angle)
        ob = bpy.data.objects.new(f"{cam.name}.fill", ld)
        col.objects.link(ob)
        ob.parent = cam
        ob.visible_glossy = False
        a, b = cut["frames"]
        for f, e in ((f0 - 1, 0.0), (a, energy), (b + 1, 0.0)):
            ld.energy = e
            ld.keyframe_insert("energy", frame=f)
        for fc in rlib._fcurves(ld):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
        out.append(ob)
    return out


def fig_expo_cuts(shot, base, per_cut):
    return cut_frames(shot, {k: v / base for k, v in per_cut.items()})


def cut_frames(shot, per_cut):
    import json
    plan = json.load(open(os.path.join(rlib.BL, f"edit/{shot}.json")))
    return {f: v for cut in plan["cuts"] if cut["id"] in per_cut
            for f, v in ((f, per_cut[cut["id"]]) for f in range(cut["frames"][0], cut["frames"][1] + 1))}


def no_blur_static(keep=("CHAR", "MAN", "BIRD", "bird", "farbird", "butterflies", "leaf_fall", "CAM", "SUN", "NAT_clouds")):
    char = set()
    for cn in ("CHAR",):
        c = bpy.data.collections.get(cn)
        if c:
            char |= set(c.all_objects)
    n = 0
    for ob in bpy.context.scene.objects:
        if ob in char or ob.name.startswith(keep) or (ob.parent and ob.parent.name.startswith(keep)):
            continue
        ob.cycles.use_motion_blur = False
        ob.cycles.use_deform_motion = False
        n += 1
    return n


def sightlines(shot, cams, target, keep=1.2, step=0.3, ground=None):
    sc = bpy.context.scene
    f_keep = sc.frame_current
    plan = json.load(open(os.path.join(rlib.BL, f"edit/{shot}.json")))
    bub = bpy.data.collections["CAM_BUBBLES"]
    for cut in plan["cuts"]:
        cam = cams.get(cut["id"])
        if cam is None:
            continue
        a, b = cut["frames"]
        pts = []
        for f in sorted(set(list(range(a, b + 1, 4)) + [b])):
            sc.frame_set(f)
            c = cam.matrix_world.translation.copy()
            t = (target[0].matrix_world @ target[0].pose.bones[target[1]].head) if isinstance(target, tuple) \
                else target.matrix_world.translation.copy()
            d = t - c
            n = int(max(0.0, d.length - keep) / step)
            line = [c + d.normalized() * (i * step) for i in range(n + 1)]
            pts += [tuple(p) for p in line]
            if ground is not None:
                mi = ground.matrix_world.inverted()
                for p in line:
                    ok, hit, _, _ = ground.ray_cast(mi @ (p + Vector((0, 0, 50.0))), Vector((0, 0, -1)))
                    if ok:
                        pts.append(tuple(ground.matrix_world @ hit))
        me = bpy.data.meshes.new(f"{cam.name}.sightline")
        me.from_pydata(pts, [], [])
        bub.objects.link(bpy.data.objects.new(f"{cam.name}.sightline", me))
    sc.frame_set(f_keep)


def avoid_radius(names, r):
    for n in names:
        ob = bpy.data.objects.get(n)
        if ob is None:
            continue
        for md in ob.modifiers:
            if md.type == "NODES" and md.node_group and md.node_group.name == "SR_scatter":
                ids = {x.name: x.identifier for x in md.node_group.interface.items_tree if getattr(x, "in_out", "") == "INPUT"}
                getattr(md.properties.inputs, ids["Avoid R"]).value = r
