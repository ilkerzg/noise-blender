import math
import bpy
import mathutils


def setup(size=(640, 640), color=(.80, .74, .68)):
    scn = bpy.context.scene
    scn.render.engine = 'BLENDER_WORKBENCH'
    scn.display.shading.light = 'STUDIO'
    scn.display.shading.color_type = 'SINGLE'
    scn.display.shading.single_color = color
    scn.display.shading.show_shadows = True
    scn.display.shading.show_cavity = True
    scn.display.shading.cavity_type = 'BOTH'
    scn.display.light_direction = (-.4, -.5, .75)
    scn.render.resolution_x, scn.render.resolution_y = size
    scn.render.film_transparent = False
    scn.world = scn.world or bpy.data.worlds.new('w')
    scn.render.image_settings.file_format = 'PNG'
    if 'preview_ground' not in bpy.data.objects:
        me = bpy.data.meshes.new('preview_ground')
        s = 4.
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
        g = bpy.data.objects.new('preview_ground', me)
        scn.collection.objects.link(g)
        for i in range(-8, 9):
            for ax in (0, 1):
                lm = bpy.data.meshes.new('gl')
                a, b = (i * .25, -s, .001), (i * .25, s, .001)
                if ax: a, b = (a[1], a[0], .001), (b[1], b[0], .001)
                w = .004
                if ax:
                    v = [(a[0], a[1] - w, .001), (b[0], b[1] - w, .001), (b[0], b[1] + w, .001), (a[0], a[1] + w, .001)]
                else:
                    v = [(a[0] - w, a[1], .001), (b[0] - w, b[1], .001), (b[0] + w, b[1], .001), (a[0] + w, a[1], .001)]
                lm.from_pydata(v, [], [(0, 1, 2, 3)])
                lo = bpy.data.objects.new('gl', lm)
                lo.color = (.2, .2, .2, 1)
                scn.collection.objects.link(lo)
    if scn.camera is None:
        cd = bpy.data.cameras.new('preview_cam')
        cam = bpy.data.objects.new('preview_cam', cd)
        scn.collection.objects.link(cam)
        scn.camera = cam
    return scn


def aim(cam, loc, target, lens):
    cam.location = loc
    d = mathutils.Vector(target) - mathutils.Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens


def render_frames(frames, out_pattern, cams):
    scn = bpy.context.scene
    paths = []
    for f in frames:
        scn.frame_set(f)
        for tag, loc, tgt, lens in cams(f):
            aim(scn.camera, loc, tgt, lens)
            scn.render.filepath = out_pattern.format(f=f, tag=tag)
            bpy.ops.render.render(write_still=True)
            paths.append(scn.render.filepath)
    return paths


def orbit(target, dist, az, el, lens):
    t = mathutils.Vector(target)
    d = mathutils.Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    return tuple(t + d * dist), tuple(t), lens
