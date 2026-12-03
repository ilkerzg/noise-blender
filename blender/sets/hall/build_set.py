import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [HERE, os.path.join(HERE, "..", "..", "lib")]
import hall_kit as hk

OUT = os.path.join(hk.OPEN_BLENDER, "sets", "hall.blend")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "hall"
    hk.build_hall(sc)
    bpy.context.preferences.filepaths.save_version = 0
    tmp = OUT[:-6] + ".tmp.blend"
    bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=True, relative_remap=True)
    os.replace(tmp, OUT)
    print("saved", OUT)


main()
