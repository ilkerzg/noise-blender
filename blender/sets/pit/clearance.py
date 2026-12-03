import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector

import pitlib as L

POINTS = (("head", "head", 1.), ("chest", "spine03", .5), ("feet", "foot.L", 0.), ("feet", "foot.R", 0.))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    shot = argv[0]
    frames = []
    for r in argv[1].split(","):
        a, b = (r.split("-") + [r])[:2]
        frames += range(int(a), int(b) + 1, int(argv[argv.index("--every") + 1]) if "--every" in argv else 1)
    bpy.ops.wm.open_mainfile(filepath=L.SHOTS + "/%s.blend" % shot)
    sc = bpy.context.scene
    rig = bpy.data.objects["MAN_rig"]

    def under_man(o):
        while o is not None:
            if o == rig:
                return True
            o = o.parent
        return False
    man = {o.name for o in bpy.data.objects if under_man(o)}
    dirs = [Vector(v).normalized() for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
                                             (1, 1, 1), (-1, -1, 1), (1, -1, -1), (-1, 1, -1), (1, -1, 1), (-1, 1, 1),
                                             (1, 1, -1), (-1, -1, -1))]
    bad = []
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        cam = sc.camera.matrix_world.translation.copy()
        back = 0
        inside = []
        for d in dirs:
            ok, loc, nrm, idx, ob, M = sc.ray_cast(dg, cam, d, distance=50.)
            if ok and ob.name not in man and nrm.dot(d) > 0:
                back += 1
                inside.append(ob.name)
        er = rig.evaluated_get(dg)
        blocked = []
        for nm, bone, t in POINTS:
            pb = er.pose.bones[bone]
            p = er.matrix_world @ pb.head.lerp(pb.tail, t)
            d = p - cam
            o = cam
            for _ in range(6):
                ok, loc, nrm, idx, ob, M = sc.ray_cast(dg, o, d.normalized(), distance=(p - o).length - .03)
                if not ok:
                    break
                if ob.name in man:
                    o = loc + d.normalized() * .002
                    continue
                blocked.append((nm, ob.name))
                break
        is_in = back >= 9
        hard = is_in or any(nm in ("head", "chest") for nm, _ in blocked)
        if hard or blocked:
            print("CHK %d %s cam (%.2f, %.2f, %.2f) blocked %s inside %s" % (
                f, sc.camera.name, *cam, blocked, sorted(set(inside)) if is_in else []))
        if hard:
            bad.append(f)
    print("BAD", bad)


if __name__ == "__main__":
    main()
