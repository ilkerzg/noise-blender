import os
import sys

import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.dirname(os.path.dirname(HERE))
sys.path += [HERE, os.path.join(BL, "lib")]
import station_kit as sk

OUT = os.path.join(BL, "sets", "station.blend")
KEYS = (184, 535)
N_CELLS = 15
END_Y = 15 * sk.CELL * sk.S


def coll(name, parent=None, exclude=False):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    if exclude:
        lc = _layer_coll(bpy.context.view_layer.layer_collection, name)
        lc.exclude = True
    return c


def _layer_coll(lc, name):
    if lc.collection.name == name:
        return lc
    for c in lc.children:
        r = _layer_coll(c, name)
        if r:
            return r
    return None


def shapes():
    try:
        import noise_assets as na
    except ImportError:
        return {}
    out = {}
    src = bpy.data.collections.get("ST_SHAPES") or coll("ST_SHAPES", exclude=True)
    for key, aid, obname, height in (("tree", "porcelain_tree", "porcelain_tree", 1.95),
                                     ("house", "porcelain_house", "porcelain_house", 1.9),
                                     ("bird", "porcelain_bird", "porcelain_bird", 2.05)):
        try:
            c = na.append_asset(aid)
        except Exception as e:
            print(f"build_set: shape {aid} not available yet: {e}")
            continue
        ob = c.objects.get(obname) or next((o for o in c.objects if o.type == "MESH"), None)
        if ob is None:
            continue
        zs = [v.co.z for v in ob.data.vertices]
        k = height / max(1e-6, max(zs) - min(zs))
        me = ob.data.copy()
        me.transform(Matrix.Translation((0, 0, -min(zs) * k)) @ Matrix.Scale(k, 4))
        sh = bpy.data.objects.new("SHAPE_" + key, me)
        src.objects.link(sh)
        out[key] = (sh, height)
        if key == "bird":
            w = c.objects.get("porcelain_bird.wing_L")
            if w is not None:
                wm = w.data.copy()
                wm.transform(Matrix.Translation((0, 0, -min(zs) * k)) @ Matrix.Scale(k, 4) @ w.matrix_basis)
            else:
                wm = _wing_from(me, .28)
            wo = bpy.data.objects.new("SHAPE_wing", wm)
            src.objects.link(wo)
            out["wing"] = (wo, height)
    return out


def _wing_from(bird_me, cut):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(bird_me)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(cut, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
    rim = [e for e in bm.edges if e.is_boundary]
    if rim:
        bmesh.ops.holes_fill(bm, edges=rim, sides=0)
    me = bpy.data.meshes.new("SHAPE_wing")
    bm.to_mesh(me)
    bm.free()
    return me


LINES = {("B1", "L"): 0, ("B1", "R"): 12, ("B2", "L"): 24, ("B2", "R"): 36}
GAP = (("B1", "R"), (2, 3))
FLICKER = (("B2", "L"), 0)


def build_queue(root, src, stations, shp):
    try:
        import noise_char as nc
    except ImportError as e:
        print(f"build_set: no queue yet ({e})")
        return 0
    import figline as fl
    shp_q = {k: v for k, v in shp.items() if k in ("tree", "house", "bird")}
    q = coll("QUEUE", root)
    cells, figs = {}, []
    for d in sorted(set(LINES.values())):
        c = coll(f"CELLQ_d{d:02d}", src)
        _, fg = fl.build_cell(nc, c, shp_q, delay=d)
        cells[d] = c
        figs += fg
    n = 0
    for name, (x, y, d) in stations.items():
        e = bpy.data.objects.new("QI_" + name, None)
        e.instance_type = "COLLECTION"
        e.instance_collection = cells[d]
        e.location = (x, y, 0)
        q.objects.link(e)
        n += 1
    heroq = coll("HEROQ", q)
    hs = None
    if "bird" in shp and "wing" in shp:
        hs = fl.hero_shape(bpy.data.collections["ST_SHAPES"], shp["bird"][0], shp["wing"][0])
    root_e, hfigs = fl.build_cell(nc, heroq, shp_q, hero=True, hero_shape=hs)
    root_e.location = (-sk.BELT1 * sk.S, sk.HERO_Z * sk.S, 0)
    fl.finish(figs + hfigs)
    return n


def steam(root, near, hero, hero_xy):
    vc = coll("NOISE_VOLUMES_ST", root)
    vc["noise_volume"] = 1
    strike, vent = hero["strike"], hero["vent"]
    specs = []
    for i, (x, y, mir, d) in enumerate(near + [(hero_xy[0], hero_xy[1], 1, None)]):
        ours = d is None
        dd = 0 if ours else d

        def stamp_age(f, dd=dd, ours=ours):
            if ours and f >= 384:
                return f - 372 if f < 396 else None
            return (sk.cyc_at(sk.line_frame(f, dd)) - 36) % 48
        period = (24, 36, 48)[i % 3]
        phase = (12 * (i * 7 + 1)) % period

        def vent_age(f, dd=dd, period=period, phase=phase):
            return (sk.line_frame(f, dd) - phase) % period
        tag = "HERO" if ours else f"{i:02d}"
        for k, dy in enumerate((-.55, .55)):
            specs.append((f"PUFF_stamp_{tag}_{k}", (x + mir * strike.x, y + strike.y + dy, strike.z - .25), .9, .7,
                          stamp_age, .9))
        specs.append((f"PUFF_vent_{tag}", (x + mir * vent.x, y + vent.y, vent.z), .7, 1.3, vent_age, .7))
    sk.puffs(vc, specs, KEYS)
    return len(specs)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "station"
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 192, 527
    root = coll("STATION")
    src = coll("ST_SRC", exclude=True)
    stations = coll("STATIONS", root)
    belts = coll("BELTS", root)
    shp = shapes()
    tops = {k: v[1] + (sk.BELTY + .04) * sk.S for k, v in shp.items()}

    srcs = {}

    def source(bl, d, lod, flick=False):
        k = (bl, d, lod, flick)
        if k not in srcs:
            nm = f"ST_{bl}_d{d:02d}_L{lod}" + ("_flick" if flick else "")
            c = coll(nm, src)
            h = sk.build_station(c, (0, 0, 0), scale=sk.LENS1 if bl == "B1" else 1.0, lod=lod, name=nm)
            if shp:
                sk.set_lens_shapes(h, {k_: v[0] for k_, v in shp.items() if k_ != "wing"})
            sk.animate_station(h, sk.line_clock(d, sk.flicker if flick else None), KEYS, shape_tops=tops)
            srcs[k] = (c, h)
        return srcs[k]
    n = 0
    qspots, near, spots = {}, [], {}
    for k in range(-1, N_CELLS):
        for bl, bx, zv in (("B1", sk.BELT1, 9.0), ("B2", sk.BELT2, 7.0)):
            y = (zv + sk.CELL * k) * sk.S
            if y > END_Y - 6:
                continue
            lod = 0 if y < 60 else 1
            for sx in (-1, 1):
                side = "L" if sx < 0 else "R"
                if bl == "B1" and sx < 0 and k == 0:
                    continue
                d = LINES[(bl, side)]
                flick = lod == 0 and FLICKER == ((bl, side), k)
                c, _ = source(bl, d, lod, flick)
                e = bpy.data.objects.new(f"STI_{bl}_{side}{k:02d}", None)
                e.instance_type = "COLLECTION"
                e.instance_collection = c
                e.location = (sx * bx * sk.S, y, 0)
                e.scale = (-1 if sx > 0 else 1, 1, 1)
                stations.objects.link(e)
                n += 1
                spots[e.name[4:]] = (sx * bx * sk.S, y)
                if not (GAP[0] == (bl, side) and k in GAP[1]):
                    qspots[e.name[4:]] = (sx * bx * sk.S, y, d)
                if lod == 0:
                    near.append((sx * bx * sk.S, y, -1 if sx > 0 else 1, d))
    hero = sk.build_station(stations, (-sk.BELT1 * sk.S, sk.HERO_Z * sk.S, 0), scale=sk.LENS1, lod=0, name="HERO",
                            hero=True)
    if shp:
        sk.set_lens_shapes(hero, {k: v[0] for k, v in shp.items() if k != "wing"})
    sk.animate_station(hero, sk.hero_clock, KEYS, shape_tops=tops)
    npuff = steam(root, near, hero, (-sk.BELT1 * sk.S, sk.HERO_Z * sk.S))
    from mathutils import Vector
    hx, hy = -sk.BELT1 * sk.S, sk.HERO_Z * sk.S
    ld = bpy.data.lights.new("HERO_rim", "SPOT")
    ld.energy, ld.spot_size, ld.spot_blend, ld.shadow_soft_size = 350.0, 0.7, .3, .08
    rim = bpy.data.objects.new("HERO_rim", ld)
    stations.objects.link(rim)
    rim.location = (hx - 1.2, hy + 3.2, 5.6)
    rim.rotation_euler = (Vector((hx, hy, 3.3)) - rim.location).to_track_quat("-Z", "Y").to_euler()
    for nm, loc, aim, energy, size in (("HERO_key", (hx + 3.2, hy - 1.6, 6.4), (hx, hy, 3.4), 900.0, 1.8),
                                       ("HERO_fill", (hx + 2.6, hy + 1.2, 2.9), (hx, hy + .8, 3.0), 260.0, 2.4)):
        ld = bpy.data.lights.new(nm, "AREA")
        ld.shape, ld.size, ld.energy = "DISK", size, energy
        ld.spread = 1.2
        ob = bpy.data.objects.new(nm, ld)
        stations.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
        ob.visible_volume_scatter = False

    hy = sk.HERO_Z * sk.S
    for bx, bl in ((sk.BELT1, "B1"), (sk.BELT2, "B2")):
        for sx in (-1, 1):
            side = "L" if sx < 0 else "R"
            d = LINES[(bl, side)]
            for y0, y1, lod in ((-sk.CELL * sk.S * 1.5, 60.0, 0), (60.0, END_Y, 1)):
                trap = hy if (bx == sk.BELT1 and sx < 0 and lod == 0) else None
                b = sk.build_belt(belts, sx * bx * sk.S, y0, y1, lod=lod, name=f"BELT_{side}{int(bx)}_{lod}",
                                  trap_at=trap)
                sk.animate_belt(b, lambda f, d=d: sk.belt_travel(f, d), KEYS,
                                mt=lambda f, d=d: sk.machine_time(sk.line_frame(f, d)),
                                trap=sk.trap_angle if trap else None)

    nq = build_queue(root, src, qspots, shp)
    import dress
    dress.build(root, spots, (-sk.BELT1 * sk.S, sk.HERO_Z * sk.S))
    import morph
    import noise_passes as npx
    npx.mark_figures([o for o in bpy.data.objects if o.get("figure") and o.type == "MESH" and o.material_slots])
    npx.write_aov(morph.porcelain(), "figure", value=1.0)
    nmb = motion_blur_flags()
    sc.frame_set(192)
    bpy.context.preferences.filepaths.save_version = 0
    tmp = OUT[:-6] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True, relative_remap=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    os.replace(tmp, OUT)
    print(f"saved {OUT}: {n} station instances + ours; {nq} queue cells + ours; shapes {sorted(shp)}; "
          f"motion blur off on {nmb[0]} static objects, deformation blur off on {nmb[1]} meshes; {npuff} puffs")


def _moves(ob):
    while ob is not None:
        ad = ob.animation_data
        if (ad and (ad.action or ad.drivers or ad.nla_tracks)) or ob.constraints:
            return True
        ob = ob.parent
    return False


def motion_blur_flags():
    a = b = 0
    for ob in bpy.data.objects:
        cy = getattr(ob, "cycles", None)
        if cy is None or ob.type not in ("MESH", "CURVE", "CURVES", "EMPTY"):
            continue
        if not _moves(ob) and not ob.modifiers:
            cy.use_motion_blur = False
            a += 1
        morph_ob = any(m.type == "NODES" and m.node_group and m.node_group.name == "ST_Morph" for m in ob.modifiers)
        if ob.type == "MESH" and (morph_ob or any(c.name.startswith("CELLQ_") for c in ob.users_collection)):
            cy.use_deform_motion = False
            b += 1
    return a, b


main()
