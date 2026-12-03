import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1 = "C4b", 3792, 3935
SPLASH_F, SPLASH_XZ = 3863., (3.52, -.2)
BIRD_TOUCH_F, BIRD_TOUCH_XZ = 3884., (.5, -2.4)
SUN_V2 = (-.8, .11, -.59)


def water_nodes():
    ng = bpy.data.node_groups.new("NAT_Water", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for nm, dv in (("Size X", 11.), ("Size Y", 80.), ("Res", .04), ("Depth", .9)):
        s = it.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = dv
    it.new_socket("Stones", in_out="INPUT", socket_type="NodeSocketObject")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = nl.NB(ng)
    G = nb.n("NodeGroupInput").outputs
    go = nb.n("NodeGroupOutput")
    vx = nb.n("FunctionNodeFloatToInt", {0: nb.math("DIVIDE", G["Size X"], G["Res"])}).outputs[0]
    vy = nb.n("FunctionNodeFloatToInt", {0: nb.math("DIVIDE", G["Size Y"], G["Res"])}).outputs[0]
    cube = nb.n("GeometryNodeMeshCube", {"Size": nb.n("ShaderNodeCombineXYZ", {"X": G["Size X"], "Y": G["Size Y"],
                                                                                "Z": G["Depth"]}).outputs[0],
                                         "Vertices X": vx, "Vertices Y": vy, "Vertices Z": 2}).outputs["Mesh"]
    cube = nb.n("GeometryNodeTransform", {"Geometry": cube, "Translation": nb.n("ShaderNodeCombineXYZ", {
        "Y": 30., "Z": nb.math("MULTIPLY", G["Depth"], -.5)}).outputs[0]}).outputs[0]
    p0 = nb.n("ShaderNodeSeparateXYZ", {"Vector": nb.n("GeometryNodeInputPosition").outputs[0]})
    zz = nb.math("MULTIPLY", p0.outputs["Y"], -1.)
    rx = nb.math("ADD", nb.math("MULTIPLY", nb.math("SINE", nb.math("MULTIPLY", zz, .045)), .9),
                 nb.math("MULTIPLY", nb.math("SINE", nb.math("ADD", nb.math("MULTIPLY", zz, .11), 1.)), .5))
    cube = nb.n("GeometryNodeSetPosition", {"Geometry": cube, "Offset": nb.n("ShaderNodeCombineXYZ", {"X": rx}).outputs[0]}).outputs[0]
    pos = nb.n("GeometryNodeInputPosition").outputs[0]
    sep = nb.n("ShaderNodeSeparateXYZ", {"Vector": pos})
    X, Y, Z = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    top = nb.n("FunctionNodeCompare", {"A": Z, "B": -.001}, data_type="FLOAT", operation="GREATER_THAN").outputs[0]
    t = nb.n("GeometryNodeInputSceneTime").outputs["Seconds"]
    zq = nb.math("ADD", nb.math("MULTIPLY", Y, -1.), nb.math("MULTIPLY", t, -.55))
    q = nb.n("ShaderNodeCombineXYZ", {"X": X, "Y": zq}).outputs[0]

    def noise(v, sx, sy, w=None, detail=2.):
        vv = nb.vmath("MULTIPLY", v, (sx, sy, 1.))
        n = nb.n("ShaderNodeTexNoise", {"Vector": vv, "W": w if w is not None else 0., "Scale": 1., "Detail": detail,
                                        "Roughness": .5}, noise_dimensions="4D").outputs["Fac"]
        return nb.math("SUBTRACT", n, .5)
    h = nb.math("MULTIPLY", noise(q, 1.1, .45, nb.math("MULTIPLY", t, .05), 3.), .0035 * 2.)
    h = nb.math("ADD", h, nb.math("MULTIPLY", noise(q, 5., 2.4, nb.math("MULTIPLY", t, .2), 3.), .0016 * 2.))
    h = nb.math("ADD", h, nb.math("MULTIPLY", noise(q, 16., 9., nb.math("MULTIPLY", t, .4), 1.), .0007 * 2.))
    foam = None
    for sx_, sy_ in zip(nl.STONE_X, nl.STONE_Y):
        dx = nb.math("SUBTRACT", X, sx_)
        dy = nb.math("SUBTRACT", nb.math("MULTIPLY", Y, -1.), .05)
        r = nb.math("SQRT", nb.math("ADD", nb.math("MULTIPLY", dx, dx), nb.math("MULTIPLY", nb.math("MULTIPLY", dy, .7),
                                                                                  nb.math("MULTIPLY", dy, .7))))
        env = nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("MAXIMUM", nb.math("SUBTRACT", r, .35), 0.), -3.))
        wav = nb.math("SINE", nb.math("SUBTRACT", nb.math("MULTIPLY", r, 22.), nb.math("MULTIPLY", t, 5.)))
        down = nb.maprange(dy, -.2, .6, 0., 1., interp="SMOOTHSTEP")
        h = nb.math("ADD", h, nb.math("MULTIPLY", nb.math("MULTIPLY", env, wav), nb.math("MULTIPLY", down, .0035 * 1.6)))
        collar = nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("MAXIMUM", nb.math("SUBTRACT", r, .38), 0.), -14.))
        streak = nb.n("ShaderNodeTexNoise", {"Vector": nb.n("ShaderNodeCombineXYZ", {
            "X": nb.math("MULTIPLY", dx, 9.), "Y": nb.math("SUBTRACT", nb.math("MULTIPLY", dy, 3.), nb.math("MULTIPLY", t, 2.2))}).outputs[0],
            "Scale": 1., "Detail": 3.}).outputs["Fac"]
        wake = nb.math("MULTIPLY", nb.math("MULTIPLY", nb.maprange(dy, -.1, .9, 0., 1., interp="SMOOTHSTEP"),
                                           nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("ABSOLUTE", dx), -4.))),
                       nb.maprange(streak, .45, .7, 0., .6))
        wake = nb.math("MULTIPLY", wake, nb.maprange(dy, 1., 3.5, 1., 0.))
        f = nb.math("MAXIMUM", collar, wake)
        foam = f if foam is None else nb.math("MAXIMUM", foam, f)

    def rings(F, cx, cz, amp, k, w, spd, decay, width, foam_k):
        ts = nb.math("SUBTRACT", t, F / 24.)
        on = nb.n("FunctionNodeCompare", {"A": ts, "B": 0.}, data_type="FLOAT", operation="GREATER_THAN").outputs[0]
        dx = nb.math("SUBTRACT", X, cx)
        dz = nb.math("SUBTRACT", nb.math("MULTIPLY", Y, -1.), cz)
        r = nb.math("SQRT", nb.math("ADD", nb.math("MULTIPLY", dx, dx), nb.math("MULTIPLY", dz, dz)))
        e = nb.math("EXPONENT", nb.math("MULTIPLY", ts, -decay))
        band = nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("ABSOLUTE", nb.math("SUBTRACT", r, nb.math("MULTIPLY", ts, spd))), -width))
        wv = nb.math("SINE", nb.math("SUBTRACT", nb.math("MULTIPLY", r, k), nb.math("MULTIPLY", ts, w)))
        hh = nb.math("MULTIPLY", nb.math("MULTIPLY", nb.math("MULTIPLY", e, band), wv), nb.math("MULTIPLY", on, amp))
        ff = nb.math("MULTIPLY", nb.math("MULTIPLY", nb.math("EXPONENT", nb.math("MULTIPLY", ts, -2.)),
                                         nb.maprange(r, 0., nb.math("ADD", .5, nb.math("MULTIPLY", ts, .4)), 1., 0.)),
                     nb.math("MULTIPLY", on, foam_k))
        return hh, ff
    hs, fs = rings(SPLASH_F, SPLASH_XZ[0], SPLASH_XZ[1], .006 * 1.5, 30., 9., .45, 1.2, 5., 1.)
    hb, fb = rings(BIRD_TOUCH_F, BIRD_TOUCH_XZ[0], BIRD_TOUCH_XZ[1], .004 * 1.5, 34., 10., .5, 1.3, 6., .4)
    h = nb.math("ADD", h, nb.math("ADD", hs, hb))
    foam = nb.math("MAXIMUM", foam, nb.math("MAXIMUM", fs, fb))
    geo = nb.n("GeometryNodeSetPosition", {"Geometry": cube, "Selection": top,
                                           "Offset": nb.n("ShaderNodeCombineXYZ", {"Z": h}).outputs[0]}).outputs[0]
    geo = nb.n("GeometryNodeStoreNamedAttribute", {"Geometry": geo, "Name": "foam", "Value": nb.math("MINIMUM", foam, 1.)},
               data_type="FLOAT", domain="POINT").outputs[0]
    geo = nb.n("GeometryNodeSetShadeSmooth", {"Geometry": geo}).outputs[0]
    geo = nb.n("GeometryNodeSetMaterial", {"Geometry": geo, "Material": bpy.data.materials["NAT_water"]}).outputs[0]
    nb.link(geo, go.inputs[0])
    return ng


def water_material():
    m, nb = nl.new_material("NAT_water")
    geo = nb.n("ShaderNodeNewGeometry")
    t = nb.n("ShaderNodeValue")
    d = t.outputs[0].driver_add("default_value")
    d.driver.expression = "frame / 24"
    pos = geo.outputs["Position"]
    adv = nb.vmath("ADD", pos, nb.n("ShaderNodeCombineXYZ", {"Y": nb.math("MULTIPLY", t.outputs[0], .55)}).outputs[0])
    n1 = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("MULTIPLY", adv, (14., 6., 1.)), "W": nb.math("MULTIPLY", t.outputs[0], .6),
                                     "Scale": 1., "Detail": 4., "Roughness": .55}, noise_dimensions="4D").outputs["Fac"]
    n2 = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("MULTIPLY", adv, (40., 22., 1.)), "W": nb.math("MULTIPLY", t.outputs[0], 1.3),
                                     "Scale": 1., "Detail": 2.}, noise_dimensions="4D").outputs["Fac"]
    bump = nb.n("ShaderNodeBump", {"Height": nb.math("ADD", n1, nb.math("MULTIPLY", n2, .35)), "Strength": .22,
                                   "Distance": .004})
    foam_a = nb.n("ShaderNodeAttribute", attribute_name="foam", attribute_type="GEOMETRY").outputs["Fac"]
    fnoise = nb.n("ShaderNodeTexVoronoi", {"Vector": nb.vmath("MULTIPLY", adv, (60., 30., 1.)), "Scale": 1.},
                  feature="SMOOTH_F1").outputs["Distance"]
    foam = nb.math("MULTIPLY", foam_a, nb.maprange(fnoise, .15, .55, 1., .15), clamp=True)
    foam = nb.maprange(foam, .08, .55, 0., 1.)
    glass = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": (1, 1, 1), "Roughness": .015, "IOR": 1.333,
                                              "Transmission Weight": 1., "Normal": bump.outputs[0]})
    froth = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": (.86, .88, .86), "Roughness": .6, "Subsurface Weight": .4,
                                              "Normal": bump.outputs[0]})
    surf = nb.n("ShaderNodeMixShader", {0: foam, 1: glass.outputs[0], 2: froth.outputs[0]})
    lp = nb.n("ShaderNodeLightPath")
    tr = nb.n("ShaderNodeBsdfTransparent")
    surf = nb.n("ShaderNodeMixShader", {0: nb.math("MULTIPLY", lp.outputs["Is Shadow Ray"], nb.math("SUBTRACT", 1., foam)),
                                        1: surf.outputs[0], 2: tr.outputs[0]})
    vol_a = nb.n("ShaderNodeVolumeAbsorption", {"Color": (.2, .62, .6), "Density": 1.4})
    vol_s = nb.n("ShaderNodeVolumeScatter", {"Color": (.55, .75, .7), "Density": .06, "Anisotropy": .6})
    vol = nb.n("ShaderNodeAddShader", {0: vol_a.outputs[0], 1: vol_s.outputs[0]})
    nb.n("ShaderNodeOutputMaterial", {"Surface": surf.outputs[0], "Volume": vol.outputs[0]})
    nl.setp(m.cycles, volume_sampling="EQUIANGULAR")
    return m


def bed_material():
    m, nb = nl.new_material("NAT_riverbed")
    geo = nb.n("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    peb = nl.tex_set(nb, "river_small_rocks", "4k", pos, 1. / 1.4)
    soil = nl.tex_set(nb, "brown_mud_leaves_01", "2k", pos, 1. / 2.2)
    z = nb.n("ShaderNodeSeparateXYZ", {"Vector": pos}).outputs["Z"]
    under = nb.maprange(z, .12, .02, 0., 1., interp="SMOOTHSTEP")
    wet = nb.maprange(z, .22, .02, 0., 1., interp="SMOOTHSTEP")
    col = nb.mix(under, soil["color"], peb["color"])
    col = nb.mix(nb.math("MULTIPLY", wet, .5), col, nb.mix(1., col, (.45, .45, .45), blend="MULTIPLY"))
    t = nb.n("ShaderNodeValue")
    d = t.outputs[0].driver_add("default_value")
    d.driver.expression = "frame / 24"
    cq = nb.vmath("ADD", nb.vmath("MULTIPLY", pos, (8., 8., 0.)), nb.n("ShaderNodeCombineXYZ", {
        "Y": nb.math("MULTIPLY", t.outputs[0], 1.2)}).outputs[0])
    v1 = nb.n("ShaderNodeTexVoronoi", {"Vector": cq, "W": nb.math("MULTIPLY", t.outputs[0], .9), "Scale": 1.},
              voronoi_dimensions="4D", feature="DISTANCE_TO_EDGE").outputs["Distance"]
    v2 = nb.n("ShaderNodeTexVoronoi", {"Vector": nb.vmath("SCALE", cq, scale=1.7), "W": nb.math("MULTIPLY", t.outputs[0], 1.3),
                                       "Scale": 1.}, voronoi_dimensions="4D", feature="DISTANCE_TO_EDGE").outputs["Distance"]
    caus = nb.math("MULTIPLY", nb.maprange(v1, 0., .08, 1., 0.), nb.maprange(v2, 0., .12, 1., .3))
    depthk = nb.maprange(z, 0., -.12, 0., 1.)
    col = nb.mix(nb.math("MULTIPLY", nb.math("MULTIPLY", caus, depthk), 1.6), col, nb.mix(1., col, (2.2, 2.1, 1.8),
                                                                                         blend="MULTIPLY"))
    rough = nb.mix(wet, nb.mix(under, soil["rough"], peb["rough"]), .18)
    nrm = nb.n("ShaderNodeMix", None, data_type="VECTOR")
    nrm_out = nb.mix(under, soil["normal"], peb["normal"], dtype="VECTOR")
    p = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": col, "Roughness": rough, "Normal": nrm_out})
    out = nb.n("ShaderNodeOutputMaterial", {"Surface": p.outputs[0]})
    disp = nb.n("ShaderNodeDisplacement", {"Height": nb.mix(under, soil["disp"], peb["disp"]), "Midlevel": .5,
                                            "Scale": .035})
    nb.link(disp.outputs[0], out.inputs["Displacement"])
    m.displacement_method = "BOTH"
    return m


def wetify(mat, water_z=0., band=.06):
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    nb = nl.NB(nt)
    geo = nb.n("ShaderNodeNewGeometry")
    sep = nb.n("ShaderNodeSeparateXYZ", {"Vector": geo.outputs["Position"]})
    rag = nb.n("ShaderNodeTexNoise", {"Vector": geo.outputs["Position"], "Scale": 9., "Detail": 4.}).outputs["Fac"]
    zz = nb.math("ADD", sep.outputs["Z"], nb.math("MULTIPLY", nb.math("SUBTRACT", rag, .5), .05))
    wet = nb.maprange(zz, water_z + band, water_z + band * .3, 0., 1., interp="SMOOTHSTEP")
    for name, fn in (("Base Color", lambda src: nb.mix(nb.math("MULTIPLY", wet, .55), src,
                                                         nb.mix(1., src, (.35, .35, .35), blend="MULTIPLY"))),
                     ("Roughness", lambda src: nb.mix(wet, src, .08, dtype="FLOAT"))):
        sock = bsdf.inputs[name]
        if sock.is_linked:
            src = sock.links[0].from_socket
            nt.links.remove(sock.links[0])
        else:
            src = sock.default_value if name == "Roughness" else tuple(sock.default_value)
        nt.links.new(fn(src), sock)


def stones(coll):
    objs = nl.append_objects(nl.ph_blend("rock_moss_set_02"),
                             names=["rock_moss_set_02_rock08", "rock_moss_set_02_rock09", "rock_moss_set_02_rock12",
                                    "rock_moss_set_02_rock10", "rock_moss_set_02_rock11"])
    out = []
    rng = np.random.default_rng(3)
    for i, (o, sx, sy) in enumerate(zip(objs, nl.STONE_X, nl.STONE_Y)):
        o.parent = None
        coll.objects.link(o)
        dx, dy, dz = o.dimensions
        k = .82 / max(dx, dy)
        o.scale = (k, k, k * .9)
        o.rotation_euler = (0, 0, float(rng.uniform(0, 6.28)))
        bpy.context.view_layer.update()
        zmax = max((o.matrix_world @ v.co).z for v in o.data.vertices)
        o.location = (sx, -.05 * (float(nl.hash_cell(i, 7)) - .5), o.location.z + sy - zmax)
        out.append(o)
    for m in {s.material_slots[0].material for s in out if s.material_slots}:
        wetify(m)
    return out


def splash_nodes():
    ng = bpy.data.node_groups.new("NAT_Splash", "GeometryNodeTree")
    it = ng.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nb = nl.NB(ng)
    go = nb.n("NodeGroupOutput")
    t = nb.n("GeometryNodeInputSceneTime").outputs["Seconds"]
    ts = nb.math("SUBTRACT", t, SPLASH_F / 24.)
    pts = nb.n("GeometryNodePoints", {"Count": 90}).outputs[0]
    idx = nb.n("GeometryNodeInputIndex").outputs[0]

    def rnd(seed, a, b):
        return nb.n("FunctionNodeRandomValue", {"Min": a, "Max": b, "ID": idx, "Seed": seed}, data_type="FLOAT").outputs[0]
    a, v, up = rnd(1, 0., 6.2832), rnd(2, .5, 2.), rnd(3, 1., 2.9)
    tt = nb.math("MAXIMUM", ts, 0.)
    x = nb.math("ADD", SPLASH_XZ[0], nb.math("MULTIPLY", nb.math("COSINE", a), nb.math("MULTIPLY", v, tt)))
    zv = nb.math("ADD", SPLASH_XZ[1], nb.math("MULTIPLY", nb.math("SINE", a), nb.math("MULTIPLY", v, nb.math("MULTIPLY", tt, .7))))
    y = nb.math("SUBTRACT", nb.math("MULTIPLY", up, tt), nb.math("MULTIPLY", 4.9, nb.math("MULTIPLY", tt, tt)))
    y = nb.math("ADD", y, -.02)
    P = nb.n("ShaderNodeCombineXYZ", {"X": x, "Y": nb.math("MULTIPLY", zv, -1.), "Z": y}).outputs[0]
    pts = nb.n("GeometryNodeSetPosition", {"Geometry": pts, "Position": P}).outputs[0]
    alive = nb.n("FunctionNodeBooleanMath", {0: nb.n("FunctionNodeCompare", {"A": y, "B": -.01}, data_type="FLOAT",
                                                     operation="GREATER_THAN").outputs[0],
                                             1: nb.n("FunctionNodeCompare", {"A": ts, "B": 0.}, data_type="FLOAT",
                                                     operation="GREATER_THAN").outputs[0]}, operation="AND").outputs[0]
    pts = nb.n("GeometryNodeDeleteGeometry", {"Geometry": pts, "Selection": nb.n("FunctionNodeBooleanMath", {0: alive},
                                                                                  operation="NOT").outputs[0]},
               domain="POINT").outputs[0]
    sph = nb.n("GeometryNodeMeshUVSphere", {"Segments": 10, "Rings": 6, "Radius": 1.}).outputs["Mesh"]
    rad = rnd(4, .0035, .011)
    inst = nb.n("GeometryNodeInstanceOnPoints", {"Points": pts, "Instance": sph, "Scale": rad}).outputs[0]
    inst = nb.n("GeometryNodeSetMaterial", {"Geometry": inst, "Material": bpy.data.materials["NAT_drop"]}).outputs[0]
    nb.link(inst, go.inputs[0])
    return ng


def drop_material():
    m, nb = nl.new_material("NAT_drop")
    p = nb.n("ShaderNodeBsdfPrincipled", {"Base Color": (1, 1, 1), "Roughness": 0., "IOR": 1.333, "Transmission Weight": 1.})
    nb.n("ShaderNodeOutputMaterial", {"Surface": p.outputs[0]})
    return m


def main():
    sc = nl.reset_scene(SHOT, F0, F1)
    frames = list(range(F0, F1 + 1))
    set_c = nl.collection("SET")
    light_c = nl.collection("LIGHT")
    import meadow_shot
    plants, under, trees_near, trees_far = ms.kit_collections()

    figs = [pa.c4b_fig(f) for f in frames]
    root = [nl.b_of(x, y, z) for x, y, z, _ in figs]
    rotz = [nl.rotz_of_yaw(w) for *_, w in figs]
    cams = [pa.c4b_cam(f) for f in frames]
    ro = [nl.b_of(*c[0]) for c in cams]
    ta = [nl.b_of(*c[1]) for c in cams]
    lens = 24.

    def ground_b(X, Y):
        h = nl.river_ground(X, -Y)
        d = np.hypot(X - 2.9, (-Y - 0.) * 1.3)
        bar = np.maximum(h, h + (np.maximum(h, -.3) - h) * (1. - nl.sstep(.9, 1.7, d)))
        return bar - .05 * (1. - nl.sstep(.32, .55, np.hypot(X - 4.2, Y - .1)))

    terrain = nl.terrain_mesh("NAT_river_land", ground_b, (-14., 30., -12., 70.), .12, 7000.,
                              (6., 20.), set_c, rings=130)
    terrain.data.materials.append(bed_material())
    stone_c = nl.collection("STONES", set_c)
    st = stones(stone_c)

    wm = water_material()
    drop_material()
    wme = bpy.data.meshes.new("NAT_water")
    water = bpy.data.objects.new("NAT_water", wme)
    set_c.objects.link(water)
    water.location = (0., 0., 0.)
    mod = water.modifiers.new("NAT_Water", "NODES")
    mod.show_viewport = False
    mod.node_group = water_nodes()
    nl.set_inputs(mod, Size_X=2 * nl.RW + .6, Size_Y=82., Res=.05, Depth=.9)
    wme.materials.append(wm)
    splash = bpy.data.objects.new("NAT_splash", bpy.data.meshes.new("NAT_splash"))
    set_c.objects.link(splash)
    sm = splash.modifiers.new("NAT_Splash", "NODES")
    sm.show_viewport = False
    sm.node_group = splash_nodes()
    nl.no_blur(water)

    hs = [(f, pa.human_at(f)) for f in frames]
    rig, body, croot = nl.add_man(SHOT, root[0], rotz[0], hs, ground=[terrain] + st)

    camo = nl.add_camera(lens, nl.collection("CAMERA"))
    focus = [((root[i] + Vector((0, 0, 1.))) - ro[i]).length for i in range(len(frames))]
    nl.key_camera(camo, frames, ro, ta, focus=focus, fstop=4., hand_deg=.3)

    B = [pa.c4b_bird(f) for f in frames]
    bird = nl.add_bird_rig(SHOT, nl.collection("BIRD"), frames, [nl.b_of(*b["pos"]) for b in B],
                           [b["yaw"] for b in B], [b["pitch"] for b in B], [b["roll"] for b in B],
                           {"flap": [b["flap"] for b in B], "glide": [b["glide"] for b in B]}, [b["on"] for b in B])
    sp = bpy.data.objects.new("SPLASH", None)
    sp.empty_display_size = .2
    sp.location = nl.b_of(SPLASH_XZ[0], 0., SPLASH_XZ[1])
    set_c.objects.link(sp)

    edit_cams, cms = nl.edit_cameras(sc, SHOT, {"MAN": rig, "BIRD": bird, "SPLASH": sp})

    P = nl.verts_np(terrain)
    x, z = P[:, 0], -P[:, 1]
    gk = nl.river_grass_h(x, z)
    dens, _ = nl.cut_density(cms, P, 5., mask=(gk > .03))
    cms = [c for cut in cms for c in cut[3]]
    vis, dmin = nl.view_weight(P, cms, margin=.3)
    nl.set_point_attr(terrain, "gk", gk)
    nl.set_point_attr(terrain, "crush", np.zeros(len(P)))
    nl.set_point_attr(terrain, "flow", nl.sstep(.56, .72, nl.fbm(x * .09 + 17., z * .09 + 3., 3)) * .9 + .1)
    ax = np.abs(x - nl.river_x(z))
    nup = ms.vertex_normals_up(terrain)
    bankwood = nl.sstep(9., 14., ax) * (1. - nl.sstep(40., 70., ax)) * nl.sstep(.45, .6, nl.fbm(x * .03, z * .03, 3))
    wood = np.maximum(bankwood, ms.wood_field(P[:, 0], P[:, 1], nup) * nl.sstep(80., 120., ax))
    wvis, _ = nl.view_weight(P, cms, margin=.15)
    nl.set_point_attr(terrain, "wood", wood * wvis)
    nl.layered_meadow(terrain, dens, [(r.x, r.y) for r in root], plants, under, body, set_c,
                      bpy.data.collections["KIT"], dict(Grass_Density=240., Seed_Density=18., Flower_Density=6.,
                                                        Under_Density=30., Wind_Strength=1.),
                      path_t=[f / 24. for f in frames])
    nl.add_woods(terrain, trees_far, set_c, Density=.004, Scale_Min=2.2, Scale_Max=3.3)
    rocks_c = nl.collection("NAT_BedRocks", bpy.data.collections["KIT"])
    for o in nl.append_objects(nl.ph_blend("stone_01"), names=["stone_01_LOD0"]) + \
            nl.append_objects(nl.ph_blend("rock_07"), names=["rock_07_LOD0"]) + \
            nl.append_objects(nl.ph_blend("rock_09"), names=["rock_09_LOD0"]):
        o.parent = None
        o.location = (0, 0, 0)
        rocks_c.objects.link(o)
        for s in o.material_slots:
            if s.material:
                wetify(s.material, band=.08)
    shore = np.exp(-((ax - nl.RW) / .9) ** 2) + .35 * (ax < nl.RW)
    nl.set_point_attr(terrain, "rocks", shore * vis * np.clip((6. / np.maximum(dmin, 1e-3)) ** 2, 0., 1.))
    rob = bpy.data.objects.new("NAT_bedrocks", terrain.data)
    set_c.objects.link(rob)
    rm = rob.modifiers.new("NAT_Woods", "NODES")
    rm.show_viewport = False
    rm.node_group = nl.woods_nodes()
    nl.no_blur(rob)
    nl.set_inputs(rm, Trees=rocks_c, Attribute="rocks", Density=14., Scale_Min=.6, Scale_Max=2.4, Sink=.02, Seed=9.)

    sun_b = nl.sun_vec_b(SUN_V2)
    nl.world_sky("kloppenheim_06_puresky", sun_b, strength=.4)
    nl.add_sun(sun_b, 7.5, (1., .62, .32), light_c)
    nl.add_haze((6., 20.), light_c, radius=2500., top=600., density=2.6e-4)

    lo = np.min(np.array([tuple(r) for r in root]), axis=0) - np.array([5., 8., .4])
    hi = np.max(np.array([tuple(r) for r in root]), axis=0) + np.array([5., 8., 2.2])
    nl.add_motes(set_c, lo, hi, count=6000, wind=(.3, -1., 0.), speed=.25)
    nl.save_shot(SHOT, fig_expo=1.)


main()
