import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1, VSHOT = "C4c", 3936, 4007, 6


def main():
    def gk(x, z):
        return nl.meadow_grass_h(x, z, VSHOT, 1.)

    def extra(W):
        frames = W["frames"]
        B = [pa.c4c_bird(f) for f in frames]
        W.setdefault("anchors", {})["BIRD"] = nl.add_bird_rig(SHOT, nl.collection("BIRD"), frames, [nl.b_of(*b["pos"]) for b in B], [b["yaw"] for b in B],
                        [b["pitch"] for b in B], [b["roll"] for b in B],
                        {"flap": [b["flap"] for b in B], "glide": [b["glide"] for b in B]}, [b["on"] for b in B])

    ms.build(SHOT, F0, F1, VSHOT, pa.c4c_fig, pa.c4c_cam, near_box=(395., 495., -60., 30.), gk_v2=gk, fstop=4.,
             focus_h=1.1, hdri="kloppenheim_06_puresky", sun_v2=(-.78, .07, -.62), sun_col=(1., .56, .26),
             sun_strength=7., sky_strength=.4, cloud_cover=.38, clear_figure=True, extra=extra)
    nl.save_shot(SHOT, fig_expo=.44)


main()
