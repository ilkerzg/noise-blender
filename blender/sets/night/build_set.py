import os
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import nightlib as nl

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
nl.build_set()
out = HERE.parent / "night.blend"
tmp = out.with_name(out.stem + ".tmp.blend")
bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True, relative_remap=True)
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_mainfile(compress=True)
os.replace(tmp, out)
print("SAVED", out)
