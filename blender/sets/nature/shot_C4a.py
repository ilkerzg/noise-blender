import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import natlib as nl
import meadow_shot as ms
import paths as pa

SHOT, F0, F1, VSHOT = "C4a", 3648, 3791, 4
SLOW = [(3640, 3696, 3680 - 8 / 3, 3696)]


def main():
    st = nl.story_time(SLOW)

    def gk(x, z):
        return nl.meadow_grass_h(x, z, VSHOT, 1.12)

    def extra(W):
        frames = W["frames"]
        B = [pa.c4a_bird(st(f)) for f in frames]
        W.setdefault("anchors", {})["BIRD"] = nl.add_bird_rig(
            SHOT, nl.collection("BIRD"), frames, [nl.b_of(*b["pos"]) for b in B], [b["yaw"] for b in B],
            [b["pitch"] for b in B], [b["roll"] for b in B],
            {"flap": [b["flap"] for b in B], "glide": [b["glide"] for b in B], "head_yaw": [b["head_yaw"] for b in B]},
            [b["on"] for b in B])

    def post(W):
        clock = nl.story_clock(W["set"], st, F0, F1)
        n = nl.use_clock(clock)
        nl.slow_handheld("CAM_C4a-01", 3.)
        print(f"C4a: story clock in {n} geometry-nodes time inputs")

    ms.build(SHOT, F0, F1, VSHOT, pa.c4a_fig, pa.c4a_cam, near_box=(115., 215., -30., 60.), gk_v2=gk, fstop=4.,
             focus_h=1.05, hdri="wasteland_clouds_puresky", sun_v2=(-.74, .16, -.65), sun_col=(1., .68, .37),
             sun_strength=8.5, cloud_cover=.42, clear_figure=True, wind=1.2, extra=extra, post=post,
             slow=SLOW, lens_clear=(.9, 1.8))
    nl.save_shot(SHOT, fig_expo=.72)


main()
