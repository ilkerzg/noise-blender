import math
import os

import bpy
from mathutils import Vector

import pitlib as L
import figure as F


def append_collection(path, name, parent=None):
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.collections = [name]
    col = dst.collections[0]
    (parent or bpy.context.scene.collection).children.link(col)
    return col


def man(name="MAN"):
    rig = F.add_man(name)
    return rig


def key_bead(rig, shot, level_fn=None, flicker=True):
    sc = bpy.context.scene
    real = not rig.get("bead_standin")
    nc = None
    if real:
        import noise_char as nc
    bead = F.bead_object(rig)
    if not real:
        m = bead.data.materials[0]
        bs = m.node_tree.nodes["Principled BSDF"]
        import noise_passes as npx
        attr = m.node_tree.nodes.new('ShaderNodeAttribute')
        attr.attribute_type, attr.attribute_name = 'VIEW_LAYER', "speck_on"
        cc = m.node_tree.nodes.new('ShaderNodeCombineColor')
        m.node_tree.links.new(attr.outputs['Fac'], cc.inputs[0])
        npx.write_aov(m, "amber", socket=cc.outputs[0])
    for f in range(sc.frame_start, sc.frame_end + 1):
        lv = level_fn(f) if level_fn else 0.
        if lv > 0:
            col, strength = (1.0, .52, .14), 1.0 * lv
        elif flicker:
            col, strength = (1., 1., 1.), .55 * L.speck_flicker(f)
        else:
            col, strength = (1., 1., 1.), 0.
        sc["speck_on"] = 1.0 if lv > 0 else 0.0
        sc.keyframe_insert('["speck_on"]', frame=f)
        if real:
            nc.set_state(rig, frame=f, bead=strength, bead_color=col)
        else:
            bs.inputs['Emission Color'].default_value = (*col, 1)
            bs.inputs['Emission Strength'].default_value = strength * 40.
            bs.inputs['Emission Color'].keyframe_insert("default_value", frame=f)
            bs.inputs['Emission Strength'].keyframe_insert("default_value", frame=f)
    for idb in (sc, bead.data.materials[0].node_tree if not real else None):
        if idb is None:
            continue
        ad = idb.animation_data
        if ad and ad.action:
            for fc in L.fcurves(ad.action):
                for k in fc.keyframe_points:
                    k.interpolation = 'CONSTANT' if 'speck_on' in fc.data_path or 'Emission' in fc.data_path else k.interpolation
    return bead


def speck_light(rig, col, level_fn, watts=1.2, radius=.006):
    ld = bpy.data.lights.new("speck_light", 'POINT')
    ld.color = (1.0, .6, .25)
    ld.shadow_soft_size = radius
    ld.use_soft_falloff = False
    lo = bpy.data.objects.new("speck_light", ld)
    col.objects.link(lo)
    c = lo.constraints.new('COPY_LOCATION')
    c.target = F.bead_object(rig)
    sc = bpy.context.scene
    for f in range(sc.frame_start, sc.frame_end + 1):
        ld.energy = watts * level_fn(f)
        ld.keyframe_insert("energy", frame=f)
    L.linear_keys(ld)
    return lo


def bind_spill(speck_obj):
    g = bpy.data.node_groups.get("pit_speck_spill")
    if g:
        for nd in g.nodes:
            if nd.type == 'TEX_COORD':
                nd.object = speck_obj


def anchor(name, loc, front=(0, -1, 0), col=None):
    e = bpy.data.objects.get(name) or bpy.data.objects.new(name, None)
    if e.name not in (col or bpy.context.scene.collection).objects:
        (col or bpy.context.scene.collection).objects.link(e)
    e.empty_display_size = .25
    e.location = loc
    f = Vector(front)
    e.rotation_euler = (0, 0, math.atan2(f.x, -f.y))
    return e


def static_blur_off(sc):
    def moves(o):
        while o is not None:
            if (o.animation_data and (o.animation_data.action or o.animation_data.drivers)) or o.constraints:
                return True
            o = o.parent
        return False
    char = bpy.data.collections.get("CHAR")
    keep = set(char.all_objects) if char else set()
    n = 0
    for o in sc.objects:
        if o.library or o in keep or moves(o) or o.type in ('CAMERA', 'LIGHT', 'EMPTY'):
            continue
        cy = getattr(o, "cycles", None)
        for owner, attr in ((cy, "use_motion_blur"), (cy, "use_deform_motion"), (o, "use_motion_blur")):
            if owner is not None and hasattr(owner, attr):
                setattr(owner, attr, False)
        n += 1
    L.log("static blur off on", n, "objects")


ONES_PATHS = ("location", "rotation_euler", "rotation_quaternion", "scale", '["fold"]', "co")


def to_ones(sc):
    n = 0
    for idb in list(bpy.data.objects) + list(bpy.data.curves) + list(bpy.data.shape_keys):
        ad = getattr(idb, "animation_data", None)
        if idb.library or not ad or not ad.action:
            continue
        for fc in L.fcurves(ad.action):
            last = fc.data_path.rsplit(".", 1)[-1]
            if not (fc.data_path in ONES_PATHS or last in ONES_PATHS or fc.data_path.endswith(".value")):
                continue
            kps = fc.keyframe_points
            if not any(k.interpolation == 'CONSTANT' for k in kps):
                continue
            drop, i = [], 0
            while i < len(kps):
                j = i
                while j + 1 < len(kps) and abs(kps[j + 1].co.y - kps[i].co.y) < 1e-7 and kps[j + 1].co.x - kps[j].co.x <= 1.01:
                    j += 1
                if j - i == 1:
                    drop.append(j)
                elif j - i >= 2:
                    drop += list(range(i + 1, j))
                i = j + 1
            for i in sorted(drop, reverse=True):
                kps.remove(kps[i], fast=True)
            for k in kps:
                k.interpolation = 'BEZIER'
                k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
            fc.update()
            n += 1
    L.log("on ones:", n, "curves")


def finish(sc, shot, rig, display=None, anchors=None):
    import noise_passes as npx
    npx.mark_figures(bpy.data.collections["CHAR"])
    if display:
        npx.set_display(shot, **display)
    if os.path.exists(L.BL + "/edit/%s.json" % shot):
        import noise_cam as ncam
        a = {"MAN": rig}
        a.update(anchors or {})
        cams = ncam.apply_edit(sc, shot, a)
        L.log("edit", shot, len(cams), "cuts:", ", ".join(sorted(cams)))
    to_ones(sc)
    static_blur_off(sc)
    L.save(L.SHOTS + "/%s.blend" % shot)
