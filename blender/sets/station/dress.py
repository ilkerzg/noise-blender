import math
import random

import bpy
from mathutils import Matrix, Vector

import station_kit as sk

S = sk.S


def _coll(name, parent):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


def _protos(parent):
    M = sk.materials()
    src = bpy.data.collections.get("ST_PROTOS")
    parts = []

    def mk(name, fn, mat):
        mb = sk.MB()
        fn(mb)
        ob = mb.to_object("DR_" + name, src, [mat])
        parts.append(ob)

    mk("bolt", lambda mb: mb.hexbolt((0, 0, 0), (1, 0, 0.15), .008, .04), M["steel"])
    mk("nut", lambda mb: mb.cyl((0, 0, 0), (0, 0, .008), .011, seg=6, bevel=.001), M["steel"])
    mk("washer", lambda mb: mb.tube((0, 0, 0), (0, 0, 1), .006, .013, 0, .002, 16), M["steel"])
    mk("rivet", lambda mb: (mb.cyl((0, 0, 0), (0, 0, .03), .006, seg=8), mb.rivet((0, 0, .03), (0, 0, 1), .011)),
       M["iron"])
    mk("link", lambda mb: mb.torus((0, 0, .01), (0, 1, 0), .03, .009, 20, 8), M["chain"])
    mk("offcut", lambda mb: mb.box((0, 0, .002), (.05, .018, .002), bevel=.0005), M["plate"])
    mk("angle", lambda mb: (mb.box((0, 0, .002), (.08, .015, .002)), mb.box((0, .013, .015), (.08, .002, .015))),
       M["iron"])
    chip = bpy.data.materials.get("ST_porcelain_morph")
    if chip is not None:
        for i, (a, b, c) in enumerate(((.012, .008, .003), (.02, .01, .004), (.008, .006, .002))):
            mk(f"chip{i}", lambda mb, a=a, b=b, c=c: mb.sphere((0, 0, c), 1.0, seg=6, rings=3, scale=(a, b, c)), chip)
    pc = bpy.data.collections.new("DR_PARTS")
    src.children.link(pc)
    for ob in parts:
        pc.objects.link(ob)
    return pc


def _scatter_group():
    if "DR_Scatter" in bpy.data.node_groups:
        return bpy.data.node_groups["DR_Scatter"]
    ng = bpy.data.node_groups.new("DR_Scatter", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, tp in (("Parts", "NodeSocketCollection"), ("Density", "NodeSocketFloat"), ("Seed", "NodeSocketInt"),
                   ("MinDist", "NodeSocketFloat")):
        it.new_socket(nm, in_out="INPUT", socket_type=tp)
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dp = N.new("GeometryNodeDistributePointsOnFaces")
    dp.distribute_method = "POISSON"
    L.new(gi.outputs[0], dp.inputs["Mesh"])
    L.new(gi.outputs["Density"], dp.inputs["Density Max"])
    L.new(gi.outputs["MinDist"], dp.inputs["Distance Min"])
    L.new(gi.outputs["Seed"], dp.inputs["Seed"])
    ci = N.new("GeometryNodeCollectionInfo")
    ci.transform_space = "ORIGINAL"
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    L.new(gi.outputs["Parts"], ci.inputs["Collection"])
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (-.25, -.25, 0)
    rv.inputs["Max"].default_value = (.25, .25, 6.283)
    L.new(gi.outputs["Seed"], rv.inputs["Seed"])
    eu = N.new("FunctionNodeEulerToRotation")
    L.new(rv.outputs["Value"], eu.inputs["Euler"])
    rs = N.new("FunctionNodeRandomValue")
    rs.data_type = "FLOAT"
    rs.inputs["Min"].default_value = .7
    rs.inputs["Max"].default_value = 1.4
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(dp.outputs["Points"], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    ri = N.new("FunctionNodeRandomValue")
    ri.data_type = "INT"
    ri.inputs["Min"].default_value = 0
    ri.inputs["Max"].default_value = 64
    L.new(ri.outputs["Value"], iop.inputs["Instance Index"])
    L.new(eu.outputs[0], iop.inputs["Rotation"])
    L.new(rs.outputs["Value"], iop.inputs["Scale"])
    L.new(iop.outputs[0], go.inputs[0])
    return ng


def _strip_mesh(name, coll, x0, x1, y0, y1, z=.002):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def floor_scatter(coll, parts, y0, y1):
    ng = _scatter_group()
    k = 0
    for bx in (sk.BELT1, sk.BELT2):
        for sx in (-1, 1):
            xc = sx * bx * S
            for side in (-1, 1):
                xa = xc + side * (sk.BELTW + .2) * S
                xb = xa + side * .9
                for dens, (a, b) in ((26.0, (xa, xa + side * .35)), (9.0, (xa + side * .35, xb))):
                    ob = _strip_mesh(f"DR_floor{k}", coll, min(a, b), max(a, b), y0, y1)
                    md = ob.modifiers.new("GN", "NODES")
                    md.node_group = ng
                    ids = {i.name: i.identifier for i in ng.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
                    sk.gn_set(md, ids["Parts"], parts)
                    sk.gn_set(md, ids["Density"], dens)
                    sk.gn_set(md, ids["Seed"], k * 7 + 3)
                    sk.gn_set(md, ids["MinDist"], .03)
                    md.show_viewport = False
                    k += 1
    return k


def cables(coll, hero_xy, rng):
    M = sk.materials()
    n = 0
    for j in range(-2, 12):
        for bx in (sk.BELT1,):
            for sx in (-1, 1):
                y = (sk.HERO_Z + sk.CELL * j) * S + rng.uniform(-3, 3)
                x0 = sx * (bx + sk.BELTW) * S
                x1 = sx * (sk.PILX - .5) * S
                cu = bpy.data.curves.new(f"DR_cable{n}", "CURVE")
                cu.dimensions = "3D"
                cu.bevel_depth = rng.uniform(.012, .028)
                cu.bevel_resolution = 3
                sp = cu.splines.new("BEZIER")
                pts = [Vector((x0, y, .6)), Vector((x0 + sx * .15, y + .1, .04))]
                for t in (.3, .6):
                    pts.append(Vector((x0 + (x1 - x0) * t, y + rng.uniform(-.6, .6), cu.bevel_depth)))
                pts += [Vector((x1, y + rng.uniform(-.3, .3), cu.bevel_depth)), Vector((x1, y, 1.2))]
                sp.bezier_points.add(len(pts) - 1)
                for bp, p in zip(sp.bezier_points, pts):
                    bp.co = p
                    bp.handle_left_type = bp.handle_right_type = "AUTO"
                ob = bpy.data.objects.new(cu.name, cu)
                cu.materials.append(M["rubber"])
                coll.objects.link(ob)
                n += 1
    return n


def drip_trays(coll, rng):
    M = sk.materials()
    oil = bpy.data.materials.get("DR_oil") or bpy.data.materials.new("DR_oil")
    oil.use_nodes = True
    bs = oil.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (.004, .004, .004, 1)
    bs.inputs["Roughness"].default_value = .04
    bs.inputs["Coat Weight"].default_value = 1.0
    mb = sk.MB()
    mo = sk.MB()
    n = 0
    for j in range(-1, 10):
        for bx, off in ((sk.BELT1, 4.0), (sk.BELT2, 2.0)):
            for sx in (-1, 1):
                if rng.random() < .35:
                    continue
                y = ((off + sk.CELL * j) + rng.uniform(2.5, 7.5)) * S
                x = sx * bx * S + rng.uniform(-.3, .3)
                w, l = rng.uniform(.4, .6), rng.uniform(.5, .9)
                mb.mat_index = 0
                mb.box((x, y, .006), (w, l, .006), bevel=.003)
                for s2 in (-1, 1):
                    mb.box((x + s2 * w, y, .03), (.006, l, .03), bevel=.002)
                    mb.box((x, y + s2 * l, .03), (w, .006, .03), bevel=.002)
                mo.box((x, y, .02), (w - .01, l - .01, .002))
                n += 1
    mb.to_object("DR_trays", coll, [M["iron_dark"]])
    mo.to_object("DR_oil", coll, [oil])
    return n


def machines(coll, stations_xy, rng):
    try:
        import noise_assets as na
    except ImportError:
        return 0
    n = 0
    cols = {}
    for aid in ("valve_gauge", "drive_wheel", "chain_hook", "boiler"):
        try:
            cols[aid] = na.append_asset(aid)
        except Exception as e:
            print(f"dress: {aid} unavailable: {e}")
    for name, (x, y) in stations_xy.items():
        if y > 70:
            continue
        side = -1 if x < 0 else 1
        if "valve_gauge" in cols:
            na.instance(cols["valve_gauge"], location=(x - side * 1.25 * S * (-1), y - .25, 1.6),
                        rotation=(0, 0, math.pi if side > 0 else 0), parent_collection=coll)
            n += 1
        if "chain_hook" in cols and rng.random() < .6:
            na.instance(cols["chain_hook"], location=(x + rng.uniform(-1, 1), y + rng.uniform(2, 6), 9.5),
                        rotation=(0, 0, rng.uniform(0, 6.28)), parent_collection=coll)
            n += 1
    for j in range(-1, 8):
        for bx in (sk.BELT1, sk.BELT2):
            for sx in (-1, 1):
                if "drive_wheel" in cols:
                    na.instance(cols["drive_wheel"], location=(sx * (bx + sk.BELTW + .45) * S, (j * sk.CELL + 6.0) * S,
                                                               .75), parent_collection=coll)
                    n += 1
    if "boiler" in cols:
        for dy in (-7.0, 6.5, 22.0):
            na.instance(cols["boiler"], location=(-(sk.PILX + 1.6) * S, sk.HERO_Z * S + dy, 0),
                        rotation=(0, 0, math.pi / 2), scale=.85, parent_collection=coll)
            n += 1
    return n


def _motes_group():
    if "DR_Motes" in bpy.data.node_groups:
        return bpy.data.node_groups["DR_Motes"]
    ng = bpy.data.node_groups.new("DR_Motes", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Time", in_out="INPUT", socket_type="NodeSocketFloat")
    it.new_socket("Count", in_out="INPUT", socket_type="NodeSocketInt")
    it.new_socket("Material", in_out="INPUT", socket_type="NodeSocketMaterial")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    bb = N.new("GeometryNodeBoundBox")
    L.new(gi.outputs[0], bb.inputs[0])
    pts = N.new("GeometryNodePoints")
    L.new(gi.outputs["Count"], pts.inputs["Count"])
    rp = N.new("FunctionNodeRandomValue")
    rp.data_type = "FLOAT_VECTOR"
    L.new(bb.outputs["Min"], rp.inputs["Min"])
    L.new(bb.outputs["Max"], rp.inputs["Max"])
    L.new(rp.outputs["Value"], pts.inputs["Position"])
    rr = N.new("FunctionNodeRandomValue")
    rr.data_type = "FLOAT"
    rr.inputs["Min"].default_value = .0006
    rr.inputs["Max"].default_value = .0018
    L.new(rr.outputs["Value"], pts.inputs["Radius"])
    pos = N.new("GeometryNodeInputPosition")
    nz = N.new("ShaderNodeTexNoise")
    nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = .6
    L.new(pos.outputs[0], nz.inputs["Vector"])
    L.new(gi.outputs["Time"], nz.inputs["W"])
    sub = N.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    L.new(nz.outputs["Color"], sub.inputs[0])
    sub.inputs[1].default_value = (.5, .5, .5)
    scl = N.new("ShaderNodeVectorMath")
    scl.operation = "SCALE"
    L.new(sub.outputs[0], scl.inputs[0])
    scl.inputs["Scale"].default_value = .6
    sp = N.new("GeometryNodeSetPosition")
    L.new(pts.outputs[0], sp.inputs["Geometry"])
    L.new(scl.outputs[0], sp.inputs["Offset"])
    sm = N.new("GeometryNodeSetMaterial")
    L.new(sp.outputs[0], sm.inputs["Geometry"])
    L.new(gi.outputs["Material"], sm.inputs["Material"])
    L.new(sm.outputs[0], go.inputs[0])
    return ng


def motes(coll, hero_xy):
    hx, hy = hero_xy
    mb = sk.MB()
    mb.box((0, 0, 0), (7.0, 11.0, 3.5))
    ob = mb.to_object("DR_motes", coll, [])
    ob.location = (hx + 1.5, hy - 2.0, 3.6)
    ob.display_type = "BOUNDS"
    mat = bpy.data.materials.get("DR_mote") or bpy.data.materials.new("DR_mote")
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (.8, .8, .8, 1)
    bs.inputs["Roughness"].default_value = .8
    md = ob.modifiers.new("GN", "NODES")
    ng = _motes_group()
    md.node_group = ng
    md.show_viewport = False
    ids = {i.name: i.identifier for i in ng.interface.items_tree if getattr(i, "in_out", "") == "INPUT"}
    sk.gn_set(md, ids["Count"], 30000)
    sk.gn_set(md, ids["Material"], mat)
    sk.gn_set(md, ids["Time"], 0.0)
    fs = list(range(184, 536))
    x0, y0, z0 = ob.location
    sk.key(ob, "location", fs, [y0 - .06 * sk.machine_time(f) for f in fs], index=1)
    sk.key(ob, "location", fs, [z0 - .025 * sk.machine_time(f) for f in fs], index=2)
    return ob

def _lagging():
    m = bpy.data.materials.get("DR_lagging")
    if m is not None:
        return m
    m = bpy.data.materials.new("DR_lagging")
    nt = sk._nt(m)
    out = sk._node(nt, "ShaderNodeOutputMaterial", (700, 0))
    bs = sk._node(nt, "ShaderNodeBsdfPrincipled", (400, 0), Roughness=.92)
    tc = sk._node(nt, "ShaderNodeTexCoord", (-600, 0))
    nz = sk._node(nt, "ShaderNodeTexNoise", (-400, 0), Scale=1.4, Detail=8.0, Roughness=.65)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    rr = sk._node(nt, "ShaderNodeMapRange", (-150, 0), **{"From Min": .35, "From Max": .7, "To Min": .18, "To Max": .42})
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Base Color"])
    wv = sk._node(nt, "ShaderNodeTexWave", (-400, -250), Scale=60.0, wave_type="RINGS", rings_direction="Y")
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    bump = sk._node(nt, "ShaderNodeBump", (150, -250), Strength=.3, Distance=.002)
    nt.links.new(wv.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def service_pipes(coll, stations_xy, rng, y0=-20.0, y1=120.0):
    M = sk.materials()
    lag = _lagging()
    U = S
    n = 0
    for bx, faces in ((sk.BELT1, ("in",)), (sk.BELT2, ("in", "out"))):
        for sx in (-1, 1):
            xc = sx * bx * U
            for face in faces:
                fd = -sx if face == "in" else sx
                mb = sk.MB()
                xo = xc + fd * ((sk.BELTW + .1) * U + .16)
                zs = (.62, .92)
                mb.mat_index = 1
                mb.cyl((xo, y0, zs[1]), (xo, y1, zs[1]), .07, seg=20)
                mb.mat_index = 0
                mb.cyl((xo + fd * .05, y0, zs[0]), (xo + fd * .05, y1, zs[0]), .04, seg=14)
                y = y0 + 1.25 * U
                while y < y1:
                    mb.box((xo - fd * .1, y, (zs[0] + zs[1]) / 2), (.12, .025, .26), bevel=.004)
                    for z, r in ((zs[1], .085), (zs[0], .055)):
                        mb.tube((xo + (fd * .05 if r < .06 else 0), y, z), (0, 1, 0), r, r + .012, -.02, .02, 16)
                    y += 2.5 * U
                y = y0 + 3.0
                while y < y1:
                    for xx, z, r in ((xo, zs[1], .085), (xo + fd * .05, zs[0], .055)):
                        mb.cyl((xx, y - .018, z), (xx, y + .018, z), r + .035, seg=20, bevel=.003)
                        for i in range(6):
                            a = 2 * math.pi * i / 6
                            p = (xx + (r + .02) * math.cos(a), y + .018, z + (r + .02) * math.sin(a))
                            mb.hexbolt(p, (0, 1, 0), .008, .02)
                    y += 6.0
                mb.mat_index = 2
                y = y0 + .45
                while y < y1:
                    mb.tube((xo, y, zs[1]), (0, 1, 0), .07, .074, -.012, .012, 20)
                    y += .9
                for name, (x, ys) in stations_xy.items():
                    if abs(x - xc) > .5 or not (y0 < ys < min(y1, 70)):
                        continue
                    yv = ys + rng.uniform(-2.5, -1.2)
                    mb.mat_index = 0
                    mb.cyl((xo, yv - .14, zs[1]), (xo, yv + .14, zs[1]), .1, seg=20, bevel=.006)
                    mb.cyl((xo, yv, zs[1]), (xo + fd * .32, yv, zs[1] + .18), .02, seg=10)
                    mb.mat_index = 3
                    mb.torus((xo + fd * .33, yv, zs[1] + .19), (fd, 0, .55), .11, .012, 28, 8)
                    mb.mat_index = 0
                    yg = yv + .7
                    mb.cyl((xo, yg, zs[1] + .07), (xo, yg, zs[1] + .45), .015, seg=8)
                    sk._gauge(mb, Vector((xo + fd * .03, yg, zs[1] + .52)), (fd, 0, 0), .07, rng.uniform(-1, 1.5),
                              M_idx=(3, 0, 4))
                    yt = ys + rng.uniform(1.0, 2.0)
                    mb.cyl((xo + fd * .05, yt, zs[0]), (xo + fd * .05, yt, .18), .03, seg=10)
                    mb.box((xo + fd * .05, yt, .14), (.06, .08, .05), bevel=.01)
                    mb.cyl((xo + fd * .05, yt + .08, .12), (xo + fd * .05, yt + .3, .02), .012, seg=8)
                    n += 1
                mb.to_object(f"DR_pipes_{'L' if sx < 0 else 'R'}{int(bx)}{face}", coll,
                             [M["iron_dark"], lag, M["steel"], M["brass"], M["black"]])
    return n


def build(parent, stations_xy, hero_xy, y0=-20.0, y1=120.0):
    rng = random.Random(1907)
    d = _coll("DRESS", parent)
    parts = _protos(d)
    nf = floor_scatter(_coll("DR_FLOOR", d), parts, y0, y1)
    nc = cables(d, hero_xy, rng)
    nt = drip_trays(d, rng)
    nm = machines(_coll("DR_MACHINES", d), stations_xy, rng)
    allxy = dict(stations_xy, HERO=hero_xy)
    npp = service_pipes(_coll("DR_PIPES", d), allxy, rng, y0, y1)
    motes(d, hero_xy)
    print(f"dress: {nf} scatter strips, {nc} cables, {nt} trays, {nm} machine props, {npp} pipe fittings, motes")
    return d
