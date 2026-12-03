import math

import bmesh
import bpy
import numpy as np

import plainlib as P
from nodekit import NK


def _mat(name, col, rough, metal=0.0, spec=.5, coat=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    var = k.add(.8, k.mul(.4, k.noise(pos, 30., 3)))
    k.set(b.inputs["Base Color"], k.vm("SCALE", col, scale=var))
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    b.inputs["Coat Weight"].default_value = coat
    return m


def rust_material():
    m = bpy.data.materials.get("PL_Rust")
    if m:
        return m
    m = bpy.data.materials.new("PL_Rust")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    k = NK(nt)
    pos = k.out(k.n("ShaderNodeTexCoord"), "Object")
    rust = k.sstep(.42, .62, k.noise(pos, 9., 5, .6))
    col = k.mixc((.05, .045, .04), (.16, .085, .045), rust)
    dust = k.sstep(.55, .75, k.add(k.noise(pos, 4., 3), k.mul(.25, k.sep(k.out(k.n("ShaderNodeNewGeometry"), "Normal"))[2])))
    col = k.mixc(col, (.42, .4, .37), k.mul(dust, .7))
    k.set(b.inputs["Base Color"], col)
    k.set(b.inputs["Roughness"], k.add(.55, k.mul(.4, rust)))
    k.set(b.inputs["Metallic"], k.m("SUBTRACT", .85, k.mul(.85, k.m("MAXIMUM", rust, dust))))
    bump = k.n("ShaderNodeBump", ins={"Strength": .4, "Distance": .002, "Height": k.noise(pos, 80., 4)})
    k.link(bump.outputs[0], b.inputs["Normal"])
    return m


def grass_tufts(lib, n_var=6, seed=3):
    rng = np.random.default_rng(seed)
    m = _mat("PL_DryGrass", (.5, .46, .38), .75, spec=.3)
    obs = []
    for v in range(n_var):
        nb = int(rng.integers(25, 70))
        segs = 6
        hc = bpy.data.hair_curves.new(f"DryTuft{v}")
        hc.add_curves([segs] * nb)
        pts = []
        H = rng.uniform(.08, .26)
        for b in range(nb):
            r0 = rng.uniform(0, .025)
            a0 = rng.uniform(0, 2 * math.pi)
            base = np.array((r0 * math.cos(a0), r0 * math.sin(a0), 0.))
            out = rng.uniform(.15, .9)
            az = a0 + rng.normal(0, .5)
            L = H * rng.uniform(.45, 1.15) * (.4 if rng.random() < .15 else 1.)
            for s in range(segs):
                t = s / (segs - 1)
                lean = out * t * t
                p = base + L * np.array((lean * math.cos(az), lean * math.sin(az), t * (1 - .35 * lean)))
                pts.append(p)
        hc.position_data.foreach_set("vector", np.array(pts, np.float32).ravel())
        rad = hc.attributes.new("radius", "FLOAT", "POINT")
        rr = np.tile(np.linspace(.0011, .0002, segs), nb).astype(np.float32)
        rad.data.foreach_set("value", rr)
        hc.materials.append(m)
        o = bpy.data.objects.new(f"DryTuft{v}", hc)
        lib.objects.link(o)
        obs.append(o)
    return obs


def shard_meshes(lib, n_var=8, seed=11):
    rng = np.random.default_rng(seed)
    m = _mat("PL_Shard", (.86, .84, .8), .18, spec=.6, coat=.6)
    obs = []
    for v in range(n_var):
        bm = bmesh.new()
        R = rng.uniform(.04, .15)
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=R)
        ax = rng.normal(0, 1, 3)
        ax /= np.linalg.norm(ax)
        ang = rng.uniform(.25, .6)
        ph = rng.uniform(0, 6.28, 3)
        kill = []
        for f in bm.faces:
            c = np.array(f.calc_center_median()) / R
            u = np.cross(ax, (0, 0, 1.)) if abs(ax[2]) < .9 else np.cross(ax, (1, 0, 0.))
            u /= np.linalg.norm(u)
            w = np.cross(ax, u)
            th = math.atan2(c @ w, c @ u)
            jag = ang * (1 + .35 * math.sin(3 * th + ph[0]) + .2 * math.sin(7 * th + ph[1]) + .12 * math.sin(13 * th + ph[2]))
            if math.acos(max(-1, min(1, c @ ax))) > jag:
                kill.append(f)
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v_ for v_ in bm.verts if not v_.link_faces], context="VERTS")
        me = bpy.data.meshes.new(f"Shard{v}")
        bm.to_mesh(me)
        bm.free()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) - (ax * R)[None, :].astype(np.float32)
        me.vertices.foreach_set("co", co.ravel())
        o = bpy.data.objects.new(f"Shard{v}", me)
        o.modifiers.new("thick", "SOLIDIFY").thickness = float(rng.uniform(.002, .004))
        me.materials.append(m)
        me.shade_smooth()
        lib.objects.link(o)
        obs.append(o)
    return obs


def scrap_meshes(lib, seed=17):
    rust = rust_material()
    obs = []

    def add(name, bm):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(rust)
        o = bpy.data.objects.new(name, me)
        lib.objects.link(o)
        bv = o.modifiers.new("bevel", "BEVEL")
        bv.width, bv.segments, bv.limit_method = .0012, 2, "ANGLE"
        obs.append(o)

    for i, (r, h) in enumerate(((.018, .014), (.026, .02))):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=r, depth=h)
        add(f"Nut{i}", bm)
    for i, (r, L) in enumerate(((.008, .09), (.012, .14))):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=r, radius2=r, depth=L)
        head = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r * 2.1, radius2=r * 2.1, depth=r * 1.3)
        bmesh.ops.translate(bm, verts=head["verts"], vec=(0, 0, L / 2))
        add(f"Bolt{i}", bm)
    for i, (L, w, t, bend) in enumerate(((.3, .04, .006, .5), (.55, .05, .008, -.3))):
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=24, y_segments=1, size=.5)
        for v in bm.verts:
            x = (v.co.x + .5) * L
            v.co = (x, v.co.y * w, bend * max(x - L * .6, 0) ** 2 * 3)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=t)
        add(f"Strap{i}", bm)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=(.22, .16, .01), verts=bm.verts)
    for x in (-.09, -.03, .03, .09):
        for y in (-.06, .06):
            r = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=.009)
            bmesh.ops.translate(bm, verts=r["verts"], vec=(x, y, .005))
    add("RivetPlate", bm)
    return obs


def dress_tree(lib_grass, lib_debris):
    ng = bpy.data.node_groups.new("PL_Dress", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    k = NK(ng)
    gin, gout = k.n("NodeGroupInput"), k.n("NodeGroupOutput")
    base = gin.outputs[0]
    pos = k.out(k.n("GeometryNodeInputPosition"), 0)
    x, y, z = k.sep(pos)
    ax = k.m("ABSOLUTE", x)
    mud = k.out(k.n("GeometryNodeInputNamedAttribute", data_type="FLOAT", ins={"Name": "mud"}), "Attribute")
    path = k.mul(k.m("SUBTRACT", 1, k.sstep(.3, .9, ax)), k.sstep(-1., 0., y), k.m("SUBTRACT", 1, k.sstep(20.2, 21., y)))
    off_path = k.m("SUBTRACT", 1, path)
    outs = []

    def scatter(coll, dens, seed, s0, s1, sink, upright):
        dist = k.n("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM",
                   ins={"Mesh": base, "Density": dens, "Seed": seed})
        src = k.out(k.n("GeometryNodeCollectionInfo", transform_space="ORIGINAL",
                        ins={"Collection": coll, "Separate Children": True, "Reset Children": True}), 0)
        r = k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": 0., "Max": 1., "Seed": seed * 3}), 0)
        sc = k.mul(s0, k.m("POWER", s1 / s0, r))
        if upright:
            rot = k.comb(k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": -.25, "Max": .25, "Seed": seed * 5}), 0),
                         k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": -.25, "Max": .25, "Seed": seed * 7}), 0),
                         k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT", ins={"Min": 0., "Max": 6.283, "Seed": seed * 11}), 0))
        else:
            rot = k.out(k.n("FunctionNodeRandomValue", data_type="FLOAT_VECTOR",
                            ins={"Min": (-.6, -.6, 0), "Max": (.6, .6, 6.283), "Seed": seed * 13}), 0)
        inst = k.n("GeometryNodeInstanceOnPoints", ins={"Points": k.out(dist, "Points"), "Instance": src,
                                                        "Pick Instance": True, "Rotation": rot, "Scale": sc})
        k.set(k._in(inst, "Instance Index"),
              k.out(k.n("FunctionNodeRandomValue", data_type="INT", ins={"Min": 0, "Max": 99, "Seed": seed * 17}), 0))
        tr = k.n("GeometryNodeTranslateInstances", ins={"Instances": inst.outputs[0],
                                                        "Translation": (0, 0, -sink), "Local Space": False})
        outs.append(tr.outputs[0])

    patch = k.sstep(.5, .7, k.noise(k.vm("SCALE", pos, scale=.25), 1., 3))
    toward = k.add(.15, k.mul(.85, k.sstep(-5., 22., y)))
    scatter(lib_grass, k.mul(5.5, patch, toward, k.m("SUBTRACT", 1, k.mul(.85, mud)), off_path), 31, .7, 1.4, .004, True)
    near0 = k.m("EXPONENT", k.m("DIVIDE", k.m("MAXIMUM", y, 0.), -6.))
    scatter(lib_debris, k.mul(.35, near0, k.add(.3, k.mul(.7, off_path))), 37, .7, 1.3, .002, False)
    join = k.n("GeometryNodeJoinGeometry")
    for o in reversed(outs):
        k.link(o, join.inputs[0])
    k.link(join.outputs[0], gout.inputs[0])
    return ng


def boundary(c, y0=7.0, step=4.0, half=120.0, seed=23):
    rng = np.random.default_rng(seed)
    rust = rust_material()
    bm = bmesh.new()
    for dx, dy, sx, sy in ((0, 0, .05, .006), (0, .022, .006, .05)):
        r = bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=(sx, sy, 1.75), verts=r["verts"])
        bmesh.ops.translate(bm, verts=r["verts"], vec=(dx, dy - .022, .875 - .4))
    me = bpy.data.meshes.new("PostT")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(rust)
    tops = []
    xs = np.arange(-half, half + .1, step)
    for i, x in enumerate(xs):
        if abs(x) < 1.0:
            continue
        o = bpy.data.objects.new(f"Post{i:03d}", me)
        bv = o.modifiers.new("bevel", "BEVEL")
        bv.width, bv.segments = .0015, 1
        jitter = rng.normal(0, .12)
        yy = y0 + jitter
        g = float(P.height(x, yy))
        fallen = rng.random() < .1 and abs(x) > 6
        lean = (rng.normal(0, .06), rng.normal(0, .08))
        if fallen:
            o.location = (x + rng.normal(0, .3), yy + rng.normal(0, .4), g + .03)
            o.rotation_euler = (math.pi / 2 - .03, 0, rng.uniform(0, math.pi))
        else:
            sink = rng.uniform(0, .25)
            o.location = (x, yy, g - sink)
            o.rotation_euler = (lean[0] + (rng.normal(0, .25) if rng.random() < .15 else 0), lean[1], rng.normal(0, .15))
            h = 1.35 - .4 - sink
            tops.append((x + math.sin(o.rotation_euler[1]) * h, yy - math.sin(o.rotation_euler[0]) * h, g - sink + h * .97, x))
        c.objects.link(o)
    tops.sort(key=lambda t: t[3])
    cu = bpy.data.curves.new("BoundaryWire", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = .0016
    cu.bevel_resolution = 2

    def span(a, b, broken_end=None):
        n = 12
        pts = []
        for j in range(n + 1):
            t = j / n
            p = np.array(a[:3]) * (1 - t) + np.array(b[:3]) * t
            p[2] -= .12 * 4 * t * (1 - t)
            pts.append(p)
        return pts

    strands = []
    cur = [np.array(tops[0][:3])]
    for a, b in zip(tops, tops[1:]):
        if a[3] < 0 < b[3]:
            for end, sgn in ((a, 1), (b, -1)):
                pts = [np.array(end[:3])]
                for j in range(1, 9):
                    t = j / 8
                    xx = end[0] + sgn * 1.4 * t
                    yy = end[1] + .2 * t
                    pts.append(np.array((xx, yy, max(end[2] * (1 - t) ** 2, float(P.height(xx, yy)) + .002))))
                if sgn == 1:
                    cur += pts[1:]
                    strands.append(cur)
                else:
                    cur = pts[::-1]
            continue
        cur += span(a, b)[1:]
    strands.append(cur)
    for s in strands:
        sp = cu.splines.new("POLY")
        sp.points.add(len(s) - 1)
        for p_, q in zip(sp.points, s):
            p_.co = (q[0], q[1], q[2], 1)
    cu.materials.append(rust)
    wo = bpy.data.objects.new("BoundaryWire", cu)
    c.objects.link(wo)


def build_dress(c, lib, base_obj):
    lg = bpy.data.collections.new("PL_LIB_GRASS")
    ld = bpy.data.collections.new("PL_LIB_DEBRIS")
    lib.children.link(lg)
    lib.children.link(ld)
    grass_tufts(lg)
    shard_meshes(ld)
    scrap_meshes(ld)
    ob = bpy.data.objects.new("Dress", base_obj.data)
    c.objects.link(ob)
    md = ob.modifiers.new("Dress", "NODES")
    md.node_group = dress_tree(lg, ld)
    md.show_viewport = False
    boundary(c)
