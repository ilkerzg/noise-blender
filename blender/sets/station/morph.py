import bpy

GROUP = "ST_Morph"
VOXEL = .013
BOUNDS = ((-1.7, -.7, -.05), (1.7, .7, 2.7))
SOCKETS = (("Body", "NodeSocketObject", None), ("Shape", "NodeSocketObject", None),
           ("M", "NodeSocketFloat", 0.0), ("Height", "NodeSocketFloat", 1.95),
           ("Reach", "NodeSocketFloat", 0.0), ("Erode", "NodeSocketFloat", 0.0), ("ShapeErode", "NodeSocketFloat", .09),
           ("Smooth", "NodeSocketFloat", .05), ("Voxel", "NodeSocketFloat", VOXEL),
           ("HalfWidth", "NodeSocketFloat", BOUNDS[1][0]), ("Material", "NodeSocketMaterial", None))


def _math(ng, op, a=None, b=None, loc=(0, 0), clamp=False):
    n = ng.nodes.new("ShaderNodeMath")
    n.operation = op
    n.location = loc
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            ng.links.new(v, n.inputs[i])
    return n.outputs[0]


def group():
    if GROUP in bpy.data.node_groups:
        return bpy.data.node_groups[GROUP]
    ng = bpy.data.node_groups.new(GROUP, "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, tp, dv in SOCKETS:
        s = it.new_socket(nm, in_out="INPUT", socket_type=tp)
        if dv is not None:
            s.default_value = dv
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, Lk = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    gi.location, go.location = (-1800, 0), (1600, 0)

    def info(sock, loc, space):
        n = N.new("GeometryNodeObjectInfo")
        n.transform_space = space
        n.location = loc
        Lk.new(gi.outputs[sock], n.inputs["Object"])
        return n.outputs["Geometry"]

    body, shape = info("Body", (-1500, 300), "RELATIVE"), info("Shape", (-1500, -300), "ORIGINAL")
    vox = gi.outputs["Voxel"]

    def sdf(geo, vsize, band, loc):
        n = N.new("GeometryNodeMeshToSDFGrid")
        n.location = loc
        Lk.new(geo, n.inputs["Mesh"])
        if isinstance(vsize, (int, float)):
            n.inputs["Voxel Size"].default_value = vsize
        else:
            Lk.new(vsize, n.inputs["Voxel Size"])
        n.inputs["Band Width"].default_value = band
        return n.outputs[0]

    vox4 = _math(ng, "MULTIPLY", vox, 4.0, (-1300, 0))
    gA = sdf(body, vox, 12, (-1200, 400))
    gAc = sdf(body, vox4, 26, (-1200, 200))
    gB = sdf(shape, vox, 12, (-1200, -300))
    pos = N.new("GeometryNodeInputPosition").outputs[0]

    def sample(g, loc):
        n = N.new("GeometryNodeSampleGrid")
        n.location = loc
        Lk.new(g, n.inputs["Grid"])
        Lk.new(pos, n.inputs["Position"])
        return n.outputs["Value"]

    dA, dAc, dB = sample(gA, (-900, 400)), sample(gAc, (-900, 200)), sample(gB, (-900, -300))
    sep = N.new("ShaderNodeSeparateXYZ")
    sep.location = (-900, 0)
    Lk.new(pos, sep.inputs[0])
    z = sep.outputs["Z"]
    zh = _math(ng, "DIVIDE", z, gi.outputs["Height"], (-700, 0))
    st = _math(ng, "SUBTRACT", 1.0, zh, (-550, 0))
    st6 = _math(ng, "MULTIPLY", st, .6, (-400, 0))
    m16 = _math(ng, "MULTIPLY", gi.outputs["M"], 1.6, (-400, 150))
    g = _math(ng, "SUBTRACT", m16, st6, (-250, 100), clamp=True)
    omg = _math(ng, "SUBTRACT", 1.0, g, (-100, -100))
    er = _math(ng, "MULTIPLY", omg, gi.outputs["ShapeErode"], (50, -100))
    dBe = _math(ng, "ADD", dB, er, (200, -200))
    reach = _math(ng, "MULTIPLY", gi.outputs["Reach"], g, (50, 150))
    dAr = _math(ng, "SUBTRACT", dAc, reach, (200, 150))
    dS = _math(ng, "MAXIMUM", dBe, dAr, (350, -50))
    eb = _math(ng, "MULTIPLY", gi.outputs["Erode"], g, (200, 400))
    dBody = _math(ng, "ADD", dA, eb, (350, 400))
    k = gi.outputs["Smooth"]
    diff = _math(ng, "SUBTRACT", dBody, dS, (500, 200))
    ad = _math(ng, "ABSOLUTE", diff, None, (650, 200))
    kmd = _math(ng, "SUBTRACT", k, ad, (800, 200))
    hpos = _math(ng, "MAXIMUM", kmd, 0.0, (950, 200))
    h = _math(ng, "DIVIDE", hpos, k, (1100, 200))
    h2 = _math(ng, "MULTIPLY", h, h, (1100, 50))
    hk = _math(ng, "MULTIPLY", h2, k, (1250, 50))
    hk4 = _math(ng, "MULTIPLY", hk, .25, (1400, 50))
    mn = _math(ng, "MINIMUM", dBody, dS, (1250, 200))
    d = _math(ng, "SUBTRACT", mn, hk4, (1400, 200))
    dens = _math(ng, "MULTIPLY", d, -1.0, (1550, 200))
    hw = gi.outputs["HalfWidth"]
    top = N.new("GeometryNodeCubeGridTopology")
    top.location = (1550, 450)
    bmin, bmax = N.new("ShaderNodeCombineXYZ"), N.new("ShaderNodeCombineXYZ")
    Lk.new(_math(ng, "MULTIPLY", hw, -1.0, (1250, 750)), bmin.inputs["X"])
    Lk.new(hw, bmax.inputs["X"])
    for i, a in ((1, "Y"), (2, "Z")):
        bmin.inputs[a].default_value = BOUNDS[0][i]
        bmax.inputs[a].default_value = BOUNDS[1][i]
    Lk.new(bmin.outputs[0], top.inputs["Bounds Min"])
    Lk.new(bmax.outputs[0], top.inputs["Bounds Max"])
    Lk.new(_math(ng, "DIVIDE", _math(ng, "MULTIPLY", hw, 2.0, (1250, 600)), vox, (1400, 600)), top.inputs["Resolution X"])
    for i, a in ((1, "Y"), (2, "Z")):
        Lk.new(_math(ng, "DIVIDE", BOUNDS[1][i] - BOUNDS[0][i], vox, (1400, 600 + 60 * i)), top.inputs["Resolution " + a])
    f2g = N.new("GeometryNodeFieldToGrid")
    f2g.location = (1700, 200)
    f2g.grid_items.new("FLOAT", "Density")
    Lk.new(top.outputs[0], f2g.inputs["Topology"])
    Lk.new(dens, f2g.inputs[1])
    v2m = N.new("GeometryNodeGridToMesh")
    v2m.location = (1900, 200)
    Lk.new(f2g.outputs[0], v2m.inputs["Grid"])
    v2m.inputs["Threshold"].default_value = 0.0
    v2m.inputs["Adaptivity"].default_value = 0.0
    blur = N.new("GeometryNodeBlurAttribute")
    blur.data_type = "FLOAT_VECTOR"
    blur.location = (2100, 0)
    Lk.new(pos, blur.inputs["Value"])
    blur.inputs["Iterations"].default_value = 3
    blur.inputs["Weight"].default_value = .6
    sp = N.new("GeometryNodeSetPosition")
    sp.location = (2300, 200)
    Lk.new(v2m.outputs[0], sp.inputs["Geometry"])
    Lk.new(blur.outputs[0], sp.inputs["Position"])
    ss = N.new("GeometryNodeSetShadeSmooth")
    ss.location = (2500, 200)
    Lk.new(sp.outputs[0], ss.inputs["Geometry"])
    sm = N.new("GeometryNodeSetMaterial")
    sm.location = (2700, 200)
    Lk.new(ss.outputs[0], sm.inputs["Geometry"])
    Lk.new(gi.outputs["Material"], sm.inputs["Material"])
    on = N.new("FunctionNodeCompare")
    on.data_type = "FLOAT"
    on.operation = "GREATER_THAN"
    on.location = (2700, 450)
    Lk.new(gi.outputs["M"], on.inputs[0])
    on.inputs[1].default_value = 1e-4
    sw = N.new("GeometryNodeSwitch")
    sw.input_type = "GEOMETRY"
    sw.location = (2900, 200)
    Lk.new(on.outputs[0], sw.inputs["Switch"])
    gg = _math(ng, "SUBTRACT", 1.0, g, (2500, 600))
    st4 = _math(ng, "MULTIPLY", g, gg, (2650, 600))
    strain = _math(ng, "MULTIPLY", st4, 4.0, (2800, 600), clamp=True)
    sna = N.new("GeometryNodeStoreNamedAttribute")
    sna.data_type = "FLOAT"
    sna.domain = "POINT"
    sna.inputs["Name"].default_value = "strain"
    sna.location = (2800, 200)
    Lk.new(sm.outputs[0], sna.inputs["Geometry"])
    Lk.new(strain, sna.inputs["Value"])
    Lk.new(sna.outputs[0], sw.inputs["True"])
    Lk.new(sw.outputs[0], go.inputs[0])
    go.location = (3100, 200)
    return ng


def ids():
    ng = group()
    return {it.name: it.identifier for it in ng.interface.items_tree if getattr(it, "in_out", "") == "INPUT"}


def add(coll, name, body, shape, height=1.95, material=None, parent=None, voxel=VOXEL, half_width=BOUNDS[1][0]):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    mod = ob.modifiers.new("GN", "NODES")
    mod.node_group = group()
    mod.show_viewport = False
    I = ids()
    import station_kit as sk
    sk.gn_set(mod, I["Body"], body)
    sk.gn_set(mod, I["Shape"], shape)
    sk.gn_set(mod, I["Height"], float(height))
    sk.gn_set(mod, I["Voxel"], float(voxel))
    sk.gn_set(mod, I["HalfWidth"], float(half_width))
    if material is not None:
        sk.gn_set(mod, I["Material"], material)
    return ob


def key(ob, frames, Ms, reach=1.4, erode=.14, interp="CONSTANT"):
    import station_kit as sk
    I = ids()
    mod = ob.modifiers["GN"]
    sk.key(ob, sk.gn_path(mod, I["M"]), frames, Ms, interp=interp)
    sk.key(ob, sk.gn_path(mod, I["Reach"]), frames, [reach * min(1.0, m * 1.25) for m in Ms], interp=interp)
    sk.key(ob, sk.gn_path(mod, I["Erode"]), frames, [erode * max(0.0, m - .25) / .75 for m in Ms],
           interp=interp)


def porcelain(name="ST_porcelain_morph"):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    N, Lk = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bs = N.new("ShaderNodeBsdfPrincipled")
    bs.location = (400, 0)
    bs.inputs["Base Color"].default_value = (.85, .84, .82, 1)
    bs.inputs["Roughness"].default_value = .16
    bs.inputs["Coat Weight"].default_value = 1.0
    bs.inputs["Coat Roughness"].default_value = .05
    bs.inputs["Subsurface Weight"].default_value = .12
    bs.inputs["Subsurface Radius"].default_value = (.02, .018, .015)
    tc = N.new("ShaderNodeTexCoord")
    tc.location = (-700, 0)
    vo = N.new("ShaderNodeTexVoronoi")
    vo.feature = "DISTANCE_TO_EDGE"
    vo.inputs["Scale"].default_value = 24.0
    vo.inputs["Randomness"].default_value = .9
    vo.location = (-450, 0)
    Lk.new(tc.outputs["Object"], vo.inputs["Vector"])
    at = N.new("ShaderNodeAttribute")
    at.attribute_name = "strain"
    at.location = (-700, -250)
    wid = N.new("ShaderNodeMapRange")
    wid.location = (-450, -250)
    wid.inputs["To Min"].default_value = .0015
    wid.inputs["To Max"].default_value = .02
    Lk.new(at.outputs["Fac"], wid.inputs["Value"])
    cr = N.new("ShaderNodeMapRange")
    cr.location = (-200, 0)
    cr.inputs["From Min"].default_value = 0.0
    cr.inputs["To Min"].default_value = .3
    cr.inputs["To Max"].default_value = 1.0
    Lk.new(vo.outputs["Distance"], cr.inputs["Value"])
    Lk.new(wid.outputs["Result"], cr.inputs["From Max"])
    bump = N.new("ShaderNodeBump")
    bump.location = (150, -200)
    bump.inputs["Strength"].default_value = .4
    bump.inputs["Distance"].default_value = .001
    Lk.new(cr.outputs["Result"], bump.inputs["Height"])
    Lk.new(bump.outputs["Normal"], bs.inputs["Normal"])
    mul = N.new("ShaderNodeMixRGB")
    mul.blend_type = "MULTIPLY"
    mul.location = (100, 100)
    mul.inputs["Fac"].default_value = 1.0
    mul.inputs["Color1"].default_value = (.85, .84, .82, 1)
    ao = N.new("ShaderNodeAmbientOcclusion")
    ao.location = (-200, 250)
    ao.inputs["Distance"].default_value = .25
    aom = N.new("ShaderNodeMixRGB")
    aom.blend_type = "MULTIPLY"
    aom.inputs["Fac"].default_value = .85
    aom.location = (250, 150)
    Lk.new(mul.outputs[0], aom.inputs["Color1"])
    Lk.new(ao.outputs["Color"], aom.inputs["Color2"])
    Lk.new(cr.outputs["Result"], mul.inputs["Color2"])
    Lk.new(aom.outputs[0], bs.inputs["Base Color"])
    Lk.new(bs.outputs[0], out.inputs["Surface"])
    return m
