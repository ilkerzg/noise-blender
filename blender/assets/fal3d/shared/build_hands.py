import heapq
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "lib")]
import noise_assets as na

FAILED = HERE / "failed"
SRC = FAILED / "hand6_flat.blend"
WORK = 10.0


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load(src=SRC, cname="hand6_flat"):
    with bpy.data.libraries.load(str(src), link=False) as (s, d):
        d.collections = [cname]
    ob = [o for o in d.collections[0].all_objects if o.type == "MESH"][0]
    bpy.context.scene.collection.objects.link(ob)
    return ob


def digits(ob):
    me = ob.data
    vs = [v.co.copy() for v in me.vertices]
    n = len(vs)
    ys = [v.y for v in vs]
    y0, y1 = min(ys), max(ys)
    L = y1 - y0
    band = [v for v in vs if y1 - .55 * L < v.y < y1 - .35 * L]
    pc = sum(band, Vector()) / len(band)
    pc.z = sum(v.z for v in vs) / n
    adj = [[] for _ in range(n)]
    for e in me.edges:
        a, b = e.vertices
        w = (vs[a] - vs[b]).length
        adj[a].append((b, w))
        adj[b].append((a, w))
    d2 = [((v - pc) * Vector((1, 1, 0))).length for v in vs]
    src = min(range(n), key=lambda i: (vs[i] - pc).length)
    dist = [1e9] * n
    prev = [-1] * n
    dist[src] = 0
    pq = [(0.0, src)]
    while pq:
        dd, i = heapq.heappop(pq)
        if dd > dist[i]:
            continue
        for j, w in adj[i]:
            if dd + w < dist[j]:
                dist[j], prev[j] = dd + w, i
                heapq.heappush(pq, (dist[j], j))
    kd = KDTree(n)
    for i, v in enumerate(vs):
        kd.insert(v, i)
    kd.balance()
    R = .055 * L
    cand = sorted(range(n), key=lambda i: -dist[i])
    tips = []
    for i in cand:
        if vs[i].y > pc.y + .05 * L:
            continue
        if any((vs[i] - vs[t]).length < 1.2 * R for t in tips):
            continue
        if all(dist[i] >= dist[j] for _, j, _ in kd.find_range(vs[i], R)):
            tips.append(i)
        if len(tips) == 6:
            break
    if len(tips) < 6:
        raise RuntimeError(f"found {len(tips)} digits, expected 6")
    chains = []
    for t in tips:
        path = [t]
        while prev[path[-1]] != -1:
            path.append(prev[path[-1]])
        pts = [vs[i] for i in path]
        cl = []
        for p in pts:
            near = [vs[j] for _, j, _ in kd.find_range(p, .045 * L)]
            cl.append(sum(near, Vector()) / len(near))
        tip = vs[t]
        dmax = d2[t]
        k = next((m for m, p in enumerate(cl) if ((p - pc) * Vector((1, 1, 0))).length < .42 * dmax +
                  .12 * L), len(cl) - 1)
        seg = cl[:k + 1][::-1]
        acc = [0.0]
        for a, b in zip(seg, seg[1:]):
            acc.append(acc[-1] + (b - a).length)
        tot = acc[-1]

        def at(f):
            for m in range(1, len(acc)):
                if acc[m] >= f * tot:
                    u = (f * tot - acc[m - 1]) / max(acc[m] - acc[m - 1], 1e-9)
                    return seg[m - 1].lerp(seg[m], u)
            return seg[-1]
        chains.append([at(0), at(.45), at(.75), tip.copy()])
    lens = [sum((c[i + 1] - c[i]).length for i in range(3)) for c in chains]
    side = [abs(c[0].x - pc.x) for c in chains]
    th = max(range(6), key=lambda i: side[i] / max(lens[i], 1e-9))
    sgn = 1 if chains[th][0].x > pc.x else -1
    rest = sorted((i for i in range(6) if i != th), key=lambda i: -sgn * chains[i][3].x)
    named = [("thumb", chains[th])] + [(f"f{m + 1}", chains[i]) for m, i in enumerate(rest)]
    wrist = Vector((pc.x, y1, pc.z))
    return named, pc, wrist


def rig(ob, named, pc, wrist, name, forearm=None):
    ad = bpy.data.armatures.new(name)
    rg = bpy.data.objects.new(name, ad)
    bpy.context.scene.collection.objects.link(rg)
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.mode_set(mode="EDIT")
    eb = ad.edit_bones
    up = Vector((0, 0, 1))
    if forearm:
        b = eb.new("forearm")
        b.head, b.tail = forearm, wrist
        b.align_roll(up)
    h = eb.new("hand")
    h.head, h.tail = wrist, pc
    h.align_roll(up)
    if forearm:
        h.parent = eb["forearm"]
    for nm, ch in named:
        par = "hand"
        for k in range(3):
            b = eb.new(f"{nm}_{k + 1:02d}")
            b.head, b.tail = ch[k], ch[k + 1]
            b.align_roll(up)
            b.parent = eb[par]
            b.use_connect = k > 0
            par = b.name
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rg.pose.bones:
        pb.rotation_mode = "XYZ"
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rg))
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    return rg


def apply_pose(rg, curls, spread=0.0):
    for nm, (a, b, c) in curls.items():
        for k, ang in enumerate((a, b, c)):
            rg.pose.bones[f"{nm}_{k + 1:02d}"].rotation_euler.x = ang
        if spread:
            rg.pose.bones[f"{nm}_01"].rotation_euler.z = spread * (1 if nm in ("f1", "thumb") else -1) * .1


def baked_copy(ob, name, voxel):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    nob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(nob)
    nob.matrix_world = ob.matrix_world
    md = nob.modifiers.new("r", "REMESH")
    md.mode, md.voxel_size, md.adaptivity = "VOXEL", voxel, 0.0
    with bpy.context.temp_override(object=nob, active_object=nob):
        bpy.ops.object.modifier_apply(modifier="r")
    return nob


def finish_mesh(nob, faces):
    nob.data.calc_loop_triangles()
    t = len(nob.data.loop_triangles)
    if t > faces:
        md = nob.modifiers.new("d", "DECIMATE")
        md.ratio = faces / t
        with bpy.context.temp_override(object=nob, active_object=nob):
            bpy.ops.object.modifier_apply(modifier="d")
    nob.data.shade_smooth()
    nob.data.set_sharp_from_angle(angle=math.radians(40))


def to_base(objs):
    lo = Vector((1e9,) * 3)
    hi = Vector((-1e9,) * 3)
    for o in objs:
        if o.type != "MESH":
            continue
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def save(objs, aid, notes, extra=None, glb=True):
    col = bpy.data.collections.new(aid)
    bpy.context.scene.collection.children.link(col)
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    col.asset_mark()
    keep = set(objs)
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.orphans_purge(do_recursive=True)
    path = FAILED / f"{aid}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    if glb:
        for o in objs:
            o.select_set(True)
        bpy.ops.export_scene.gltf(filepath=str(path.with_suffix(".glb")), export_format="GLB", use_selection=True)
    tris = 0
    for o in objs:
        if o.type == "MESH":
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    lo, hi = to_base(objs)
    flat = na.entry("hand6_flat")
    e = {"id": aid, "kind": "prop/failed", "file": na.rel(path), "source": "fal (via hand6_flat) + rig",
         "endpoint": flat["endpoint"], "request_id": flat["request_id"], "prompt": "posed from hand6_flat",
         "licence": flat["licence"], "notes": notes, "collection": aid, "objects": [o.name for o in objs],
         "tris": tris, "dims_m": [round(x, 4) for x in (hi - lo)], "glb": na.rel(path.with_suffix(".glb"))}
    e.update(extra or {})
    na.library_add(e)
    print("[hands]", aid, e["dims_m"], tris)


POSES = {
    "hand6_curl": ({"thumb": (.35, .5, .5), "f1": (.9, 1.2, .9), "f2": (1.0, 1.3, 1.0), "f3": (1.05, 1.35, 1.0),
                    "f4": (1.0, 1.3, 1.0), "f5": (.95, 1.25, .9)}, .22, "Six-fingered hand, curled into a claw, "
                   "palm up, 0.22 m."),
    "hand6_half": ({"thumb": (.2, .3, .2), "f1": (.3, .5, .3), "f2": (.6, .7, .45), "f3": (.75, .9, .6),
                    "f4": (.5, .8, .5), "f5": (.9, 1.1, .7)}, .23, "Six-fingered hand, half closed (letting go), "
                   "palm up, 0.23 m."),
}


def main():
    for aid, (curls, longest, notes) in POSES.items():
        reset()
        ob = load()
        ob.data.transform(Matrix.Diagonal((WORK,) * 3 + (1,)))
        named, pc, wrist = digits(ob)
        rg = rig(ob, named, pc, wrist, "tmp_rig")
        apply_pose(rg, curls)
        bpy.context.view_layer.update()
        nob = baked_copy(ob, aid, .0016 * WORK)
        finish_mesh(nob, 120000)
        lo, hi = to_base([nob])
        s = longest / max(hi - lo)
        c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        nob.data.transform(Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation(-c))
        nob.data.materials.clear()
        nob.data.materials.append(ob.data.materials[0])
        save([nob], aid, notes)
    reset()
    ob = load()
    ob.data.transform(Matrix.Diagonal((WORK,) * 3 + (1,)))
    named, pc, wrist = digits(ob)
    vs = [v.co for v in ob.data.vertices]
    stub = [v for v in vs if v.y > wrist.y - .06 * WORK * .25]
    ww = (max(v.x for v in stub) - min(v.x for v in stub)) / 2
    wh = (max(v.z for v in stub) - min(v.z for v in stub)) / 2
    zc = (max(v.z for v in stub) + min(v.z for v in stub)) / 2
    L = (max(v.y for v in vs) - min(v.y for v in vs))
    bm = bmesh.new()
    rings = []
    segs, steps = 48, 24
    flen = 1.55 * L
    for k in range(steps + 1):
        t = k / steps
        y = wrist.y - .04 * L + t * flen
        rx = ww * (.92 + .45 * t ** .8)
        rz = wh * (.95 + .55 * t ** .8)
        rings.append([bm.verts.new((wrist.x + rx * math.cos(2 * math.pi * i / segs), y,
                                    zc + rz * math.sin(2 * math.pi * i / segs))) for i in range(segs)])
    for A, B in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new([A[i], A[j], B[j], B[i]])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    fme = bpy.data.meshes.new("forearm")
    bm.to_mesh(fme)
    fo = bpy.data.objects.new("forearm", fme)
    bpy.context.scene.collection.objects.link(fo)
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, fo))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()
    md = ob.modifiers.new("r", "REMESH")
    md.mode, md.voxel_size, md.adaptivity = "VOXEL", .0018 * WORK, 0.0
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier="r")
    sm = ob.modifiers.new("s", "CORRECTIVE_SMOOTH")
    sm.iterations = 6
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier="s")
    finish_mesh(ob, 150000)
    ob.name = ob.data.name = "hand6_giant"
    fore_end = Vector((wrist.x, wrist.y + flen - .04 * L, zc))
    rg = rig(ob, named, pc, wrist, "hand6_giant_rig", forearm=fore_end)
    lo, hi = to_base([ob])
    s = 1.0 / max(hi - lo)
    for o in (rg,):
        o.location = (-wrist.x * s, -wrist.y * s, -lo.z * s)
        o.scale = (s, s, s)
    for o in bpy.context.scene.objects:
        o.select_set(o in (ob, rg))
    bpy.context.view_layer.objects.active = rg
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    save([rg, ob], "hand6_giant",
         "The climb's six-fingered hand + forearm, 1.0 m (scale ~1.3x), palm up (+Z), fingers -Y, forearm +Y; "
         "armature hand6_giant_rig: forearm, hand, thumb_01-03, f1_01-03..f5_01-03 (local +Y along the digit, "
         "positive local-X rotation curls towards the palm); rest = flat. Origin at the wrist joint.",
         {"kind": "rig/failed", "rig": "hand6_giant_rig"})


if __name__ == "__main__":
    main()
