import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import meshrig
import noise_assets as na

WORK = 10.0


def open_asset(path):
    bpy.ops.wm.open_mainfile(filepath=str(path))
    return bpy.data.collections[path.stem]


def closed_part(src, name, keep):
    me = src.data.copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    for plane_x, sign in keep:
        geo = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(plane_x, 0, 0), plane_no=(1, 0, 0),
                                     clear_inner=sign > 0, clear_outer=sign < 0)
        cut = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        if cut:
            bmesh.ops.holes_fill(bm, edges=cut, sides=0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    src.users_collection[0].objects.link(ob)
    md = ob.modifiers.new("r", "REMESH")
    md.mode, md.voxel_size, md.adaptivity = "VOXEL", .004, 0.0
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier="r")
    ob.data.shade_smooth()
    return ob


def split_gull():
    path = HERE / "porcelain_bird.blend"
    col = open_asset(path)
    for o in [o for o in bpy.data.objects if o.name.startswith("porcelain_bird.")]:
        bpy.data.objects.remove(o, do_unlink=True)
    src = bpy.data.objects["porcelain_bird"]
    xs = [v.co.x for v in src.data.vertices]
    span = max(xs) - min(xs)
    def height_at(x):
        zs = [v.co.z for v in src.data.vertices if abs(v.co.x - x) < .01 * span]
        return (max(zs) - min(zs)) if zs else 0.0
    h0 = height_at(0.0)
    w = next((k * .005 * span for k in range(1, 100) if height_at(k * .005 * span) < .45 * h0), .1 * span)
    w = min(max(w, .06 * span), .16 * span)
    parts = [closed_part(src, "porcelain_bird.body", [(w, -1), (-w, 1)]),
             closed_part(src, "porcelain_bird.wing_L", [(w, 1)]),
             closed_part(src, "porcelain_bird.wing_R", [(-w, -1)])]
    for p in parts:
        p.data.materials.clear()
        p.data.materials.append(src.data.materials[0])
        p.data.calc_loop_triangles()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    e = na.entry("porcelain_bird")
    e["objects"] = ["porcelain_bird"] + [p.name for p in parts]
    e["notes"] += f" Parts cut at |x| = {w:.3f} m (+X = the bird's left wing)."
    na.library_add(e)
    print("[post] gull split at", w, [p.name for p in parts])


def rig_rung():
    path = HERE / "failed" / "bird3w_rung.blend"
    col = open_asset(path)
    if "bird3w_rung_rig" in bpy.data.objects:
        raise SystemExit("bird3w_rung is rigged already: re-run build_porcelain.py models bird3w_rung first")
    ob = bpy.data.objects["bird3w_rung"]
    ob.data.transform(Matrix.Diagonal((WORK,) * 3 + (1,)))
    vs = [v.co for v in ob.data.vertices]
    xs = [v.x for v in vs]
    span = max(xs) - min(xs)
    body = [v for v in vs if abs(v.x) < .08 * span]
    c = sum(body, Vector()) / len(body)
    g = meshrig.Geo(ob.data, c)
    tips = g.tips(5, .1 * span)
    P = {i: g.vs[i] for i in tips}
    wl = max(tips, key=lambda i: P[i].x)
    wr = min(tips, key=lambda i: P[i].x)
    rest = [i for i in tips if i not in (wl, wr)]
    head = min(rest, key=lambda i: P[i].y)
    back = max((i for i in rest if i != head), key=lambda i: g.dist[i])
    rb = .12 * span

    def limb(tip, fr):
        cl = g.centreline(tip, .05 * span)[::-1]
        k = next((m for m, p in enumerate(cl) if (p - c).length > rb), 0)
        return meshrig.chain(cl[k:], fr)
    ad = bpy.data.armatures.new("bird3w_rung_rig")
    rg = bpy.data.objects.new("bird3w_rung_rig", ad)
    col.objects.link(rg)
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ad.edit_bones
    Z = Vector((0, 0, 1))
    hc = limb(head, (0, .5, 1.0))
    b = eb.new("body")
    b.head, b.tail = c + Vector((0, .1 * span, 0)), hc[0]
    b.align_roll(Z)
    for nm, (h, t) in (("neck", (hc[0], hc[1])), ("head", (hc[1], hc[2]))):
        x = eb.new(nm)
        x.head, x.tail = h, t
        x.align_roll(Z)
        x.parent = eb["body" if nm == "neck" else "neck"]
        x.use_connect = nm == "head"
    for nm, tip in (("wing_L", wl), ("wing_R", wr), ("wing_B", back)):
        pts = limb(tip, (0, .4, .7, 1.0))
        par = "body"
        for k in range(3):
            x = eb.new(f"{nm}_{k + 1:02d}")
            x.head, x.tail = pts[k], pts[k + 1]
            x.align_roll(Z)
            x.parent = eb[par]
            x.use_connect = k > 0
            par = x.name
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rg.pose.bones:
        pb.rotation_mode = "XYZ"
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rg))
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    rg["fold"] = 0.0
    rg.id_properties_ui("fold").update(min=0.0, max=1.0, description="0 three wings spread flat .. 1 folded")
    D = {
        "wing_L_01": ((2, 1.15), (1, 1.1)), "wing_L_02": ((2, -2.3),), "wing_L_03": ((2, 2.4),),
        "wing_R_01": ((2, -1.15), (1, -1.1)), "wing_R_02": ((2, 2.3),), "wing_R_03": ((2, -2.4),),
        "wing_B_01": ((0, -.2), (1, .8)), "wing_B_02": ((2, 2.2),), "wing_B_03": ((2, -2.3),)}
    for bone, chans in D.items():
        for idx, gain in chans:
            fc = rg.pose.bones[bone].driver_add("rotation_euler", idx)
            d = fc.driver
            d.type = "SCRIPTED"
            v = d.variables.new()
            v.name = "fold"
            v.targets[0].id = rg
            v.targets[0].data_path = '["fold"]'
            d.expression = f"{gain}*fold"
    s = 1 / WORK
    rg.scale = (s, s, s)
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rg))
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rg))
    bpy.ops.export_scene.gltf(filepath=str(path.with_suffix(".glb")), export_format="GLB", use_selection=True)
    e = na.entry("bird3w_rung")
    e.update({"kind": "rig/failed", "objects": ["bird3w_rung", "bird3w_rung_rig"], "rig": "bird3w_rung_rig",
              "notes": e["notes"].split(" Rigged:")[0] + " Rigged: bird3w_rung_rig (body, neck, head, "
              "wing_L/R/B_01-03, bone heat); rest = the three wings spread flat (the rung); custom prop "
              "rig['fold'] 0..1 folds all three (drivers on the wing bones; delete them to key bones directly)."})
    na.library_add(e)
    print("[post] rung rigged", {k: tuple(round(x, 3) for x in P[i] / WORK) for k, i in
                                 (("L", wl), ("R", wr), ("head", head), ("back", back))})


ALL = {"porcelain_bird": split_gull, "bird3w_rung": rig_rung}

if __name__ == "__main__":
    names = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(ALL)
    for nm in names:
        ALL[nm]()
