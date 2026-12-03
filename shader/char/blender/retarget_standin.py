import sys
import addon_utils
import bpy

out = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 1 else '/tmp/ml/stand.blend'
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
from bl_ext.user_default.mpfb.services.humanservice import HumanService

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
body = HumanService.create_human(macro_detail_dict={
    'gender': 1.0, 'age': 0.5, 'muscle': 0.6, 'weight': 0.5, 'height': 0.6, 'proportions': 0.7, 'cupsize': 0.5,
    'firmness': 0.5, 'race': {'african': .2, 'asian': .2, 'caucasian': .6}})
HumanService.add_builtin_rig(body, 'default')
bpy.ops.wm.save_as_mainfile(filepath=out)
