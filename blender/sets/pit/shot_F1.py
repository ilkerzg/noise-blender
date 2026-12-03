import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Matrix

import pitlib as L
import figure as F
import shotkit as K
from build_shaft import TOP

SHOT, F0, F1_ = "F1", 528, 575


def d_top(f):
    u = L.clamp((f - 528.) / 48., 0., 1.2)
    return 8.5 + 24. * u ** 1.6


def basis_at(tt):
    th, ph = .55 + .52 * tt, .22 * math.sin(tt * 1.7)
    Y = Vector((math.cos(th) * math.cos(ph), math.sin(ph), math.sin(th) * math.cos(ph)))
    down = Vector((0, -1, 0))
    Fr = (down - Y * down.dot(Y)).normalized()
    a = .25 * math.sin(tt * 1.2)
    c, s = math.cos(a), math.sin(a)
    Fr = Vector((c * Fr.x - s * Fr.z, Fr.y, s * Fr.x + c * Fr.z))
    Fr = (Fr - Y * Fr.dot(Y)).normalized()
    Z = -Fr
    X = Y.cross(Z)
    return Matrix((X, Y, Z)).transposed()


def pose_at(ft):
    tt = (ft - 528.) / 24.
    fl, fl2 = math.sin(tt * 2.3), math.sin(tt * 1.7 + 1.)
    return dict(armR=(1.75 + .12 * fl, 1.1 + .08 * fl2, .25 + .1 * fl),
                armL=(1.45 - .1 * fl2, 1.25 + .1 * fl, .55 + .12 * fl2),
                legR=(.12 + .06 * fl2, .1, .12 + .05 * fl),
                legL=(.5 + .08 * fl, .2, .9 + .12 * fl2),
                head=(-.45 + .06 * fl, .25), spine=(-.06, .04 * fl2))


def glsl_pose(f, ft):
    t = (f - 528.) / 24.
    cam_y = -d_top(f)
    C = Vector((.22 * math.sin(t * .8 + .4), cam_y + 5.7 + .25 * math.sin(t * 1.3), .12 * math.cos(t * .9)))
    C.y += TOP
    return F.GPose(C, basis_at((ft - 528.) / 24.), **pose_at(ft))


def main():
    L.reset()
    sc = bpy.context.scene
    L.setup_render(sc, SHOT, name=SHOT)
    sc.cycles.samples = 192
    K.append_collection(L.SETS + "/shaft.blend", "SHAFT")
    sc.world = sc.world or bpy.data.worlds.new("World")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    rig = K.man("MAN")
    F.perform(rig, SHOT, range(F0, F1_ + 1), lambda ft: glsl_pose(ft, ft), mode='full',
              root_on_ones=lambda f: glsl_pose(f, f - f % 2))
    K.key_bead(rig, SHOT, level_fn=None, flicker=True)
    cam = L.make_camera(2.0)
    a = .12
    rt = Vector((math.cos(a), math.sin(a), 0))
    up = Vector((math.sin(a), -math.cos(a), 0))
    for f in range(F0, F1_ + 1):
        eye = Vector((0, 0, TOP - d_top(f)))
        L.key_camera(cam, f, eye, (0, 0, 1), up=up)
    L.linear_keys(cam)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 5.7
    cam.data.dof.aperture_fstop = 4.0
    K.finish(sc, SHOT, rig, display=None)


if __name__ == "__main__":
    main()
