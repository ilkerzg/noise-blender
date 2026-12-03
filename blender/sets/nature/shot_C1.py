import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1, VSHOT = "C1", 2976, 3167, 1


def main():
    def gk(x, z):
        return nl.meadow_grass_h(x, z, VSHOT, 1.)

    def crush(x, z):
        return .6 * (1. - nl.sstep(.45, 1.3, np.hypot(x - pa.C1_SIT[0], z - pa.C1_SIT[1])))

    def post(W):
        import bpy
        band = nl.lens_band(bpy.data.objects["CAM_C1-01"], range(2970, 3076, 3), W["terrain"],
                            list(bpy.data.collections["NAT_Seeds"].objects), W["set"], show=(2976, 3071), seed=11)
        print(f"C1: {len(band)} seed clumps in the lens band")

    ms.build(SHOT, F0, F1, VSHOT, pa.c1_fig, pa.c1_cam, near_box=(-30., 95., -45., 45.), gk_v2=gk, crush_v2=crush,
                 crush_key=[(3128, 0.), (3162, 1.)], fstop=5.6,
                 hdri="wasteland_clouds_puresky", sun_v2=(-.686, .242, -.686), sun_col=(1., .8, .58),
                 sun_strength=8.5, cloud_cover=.42, edge=lambda f: -40. + (f - 2976.) * .48, level=pa.sit_level(),
                 post=post)
    import json
    fx = json.load(open(os.path.join(nl.ROOT, "render", "finish_verify", "C1_fig_expo.json")))
    nl.save_shot(SHOT, fig_expo=fx["fig_expo"], fig_expo_frames=fx["fig_expo_frames"])


main()
