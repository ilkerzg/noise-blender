import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_common as C
from shot_common import W, S, npx, nc, bpy

SHOT = "D3"
F0, F1 = W.SHOTS[SHOT]


def main():
    a = C.args()
    sc = C.fresh_scene()
    npx.setup(sc, SHOT, resolution=(1920, 1080))
    frames = range(F0 - 2, F1 + 3)
    cam = C.make_camera(sc, SHOT, W.d3_camera, frames, fstop=4.0)
    pos = W.shore_pos(3.8)
    rig = C.add_man(sc, SHOT, pos, W.D3_YAW, 1.0)
    C.fit_action(sc, rig, SHOT, pos, fit=False)
    for f in frames:
        nc.set_state(rig, frame=f, h=1.0, bead=W.speck_level(f) * .45)
    cam.data.dof.focus_object = rig
    cam.data.dof.focus_subtarget = "head"
    ground = lambda X, Y: W.sand1(X, -Y)
    contacts = C.foot_contacts(sc, rig, range(F0, F1 + 1), ground)
    prints = []
    for (f, x, y, yaw, side) in contacts:
        s = -y - W.shore1(x)
        prints.append((1.0 if f <= F0 + 1 else float(f), x, y, yaw, side, "wet" if s < 4.5 else "dry"))
    bx, by = W.bl(pos)[0] + 0.25, W.bl(pos)[1] - 0.5
    dx, dy = 0.05, 0.9987
    for k in range(1, 12):
        side = "L" if k % 2 else "R"
        off = 0.09 if side == "R" else -0.09
        X = bx - dx * 0.7 * k + dy * off
        Y = by - dy * 0.7 * k - dx * off
        s = -Y - W.shore1(X)
        prints.append((1.0, X, Y, math.atan2(dy, dx), side, "wet" if s < 4.5 else "dry"))
    box = (W.bl(pos)[0] - 4.0, W.bl(pos)[1] - 10.0, W.bl(pos)[0] + 4.0, W.bl(pos)[1] + 3.0)
    foot_img = C.make_footprints("sea_feet_D3", prints, box)
    sc.frame_set(F0)
    S.build(sc, SHOT, center_v2=(pos[0], W.shore1(pos[0]) + 9.0),
            focus_v2=[(-16.0, -5.0, 16.0, 16.0)], foot_img=foot_img, foot_box=box, hero_box=C.hero_box(prints, F0),
            cam_height=2.5, line=False, feet=C.feet_track(sc, rig, frames))
    sc.view_layers[0].layer_collection.children["SEA_SRC"].exclude = True
    bird = None
    try:
        import bird_d3
        bird = bird_d3.stage(sc, rig, pos)
    except ImportError:
        print("D3: no bird yet (bird_d3.py)")
    cams = C.apply_cuts(sc, SHOT, C.anchors(sc, rig, pos, frames, bird=bird))
    C.key_dicing_camera(sc, cams, rig)
    C.char_fill(sc, rig, frames, off=[])
    npx.mark_figures(bpy.data.collections["CHAR"])
    C.render_settings(sc, quick=a["quick"])
    npx.set_display(SHOT, expo=0.09, fig_expo=1.0)
    sc.frame_set(F0)
    C.finish_and_save(sc, SHOT)


main()
