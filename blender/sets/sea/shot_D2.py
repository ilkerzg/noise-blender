import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_common as C
from shot_common import W, S, npx, nc, bpy

SHOT = "D2"
F0, F1 = W.SHOTS[SHOT]


def main():
    a = C.args()
    sc = C.fresh_scene()
    npx.setup(sc, SHOT, resolution=(1920, 1080))
    frames = range(F0 - 2, F1 + 3)
    cam = C.make_camera(sc, SHOT, W.d2_camera, frames, fstop=5.6)
    pos = W.shore_pos(2)
    rig = C.add_man(sc, SHOT, pos, W.D2_YAW0, 1.0)
    for f in frames:
        nc.set_state(rig, frame=f, h=W.human_at(f), bead=W.speck_level(f) * .45)
    cam.data.dof.focus_object = rig
    cam.data.dof.focus_subtarget = "head"
    ground = lambda X, Y: W.sand1(X, -Y)
    contacts = C.foot_contacts(sc, rig, range(F0, F1 + 1), ground)
    prints = []
    for i, (f, x, y, yaw, side) in enumerate(contacts):
        s = -y - W.shore1(x)
        prints.append((1.0 if f <= F0 + 1 else float(f), x, y, yaw, side, "wet" if s < 4.5 else "dry"))
    bx, by = pos[0] + 0.3, -(pos[2] + 0.55)
    dx, dy = 0.05, 0.9987
    px_, py_ = dy, -dx
    for k in range(1, 12):
        side = "L" if k % 2 else "R"
        off = 0.09 if side == "R" else -0.09
        X = bx - dx * 0.7 * k + px_ * off
        Y = by - dy * 0.7 * k + py_ * off
        s = -Y - W.shore1(X)
        prints.append((1.0, X, Y, math.atan2(dy, dx), side, "wet" if s < 4.5 else "dry"))
    box = (pos[0] - 4.0, -(pos[2] + 11.0), pos[0] + 4.0, -(pos[2] - 3.0))
    foot_img = C.make_footprints("sea_feet_D2", prints, box)
    sc.frame_set(F0)
    S.build(sc, SHOT, center_v2=(pos[0], W.shore1(pos[0]) + 9.0),
            focus_v2=[(-14.0, -5.0, 9.0, 15.0)], foot_img=foot_img, foot_box=box, hero_box=C.hero_box(prints, F0),
            cam_height=1.45, line=True, feet=C.feet_track(sc, rig, frames),
            fill=lambda f: .35 if 4992 <= f <= 5087 else 1.0)
    vl = sc.view_layers[0]
    vl.layer_collection.children["SEA_SRC"].exclude = True
    cams = C.apply_cuts(sc, SHOT, C.anchors(sc, rig, pos, frames))
    C.key_dicing_camera(sc, cams, rig)
    S.key_line_pix(sc, frames)
    r = sc.render
    for f, v in ((F0, .5), (4919, .5), (4920, .25), (4943, .25), (4944, .5)):
        r.motion_blur_shutter = v
        sc.keyframe_insert('render.motion_blur_shutter', frame=f)
    S.set_interp(sc, "CONSTANT")
    C.char_fill(sc, rig, frames, off=[(4992, 5087)], gain=[(4846, 4943, 1.6)])
    npx.mark_figures(bpy.data.collections["CHAR"])
    C.render_settings(sc, quick=a["quick"])
    npx.set_display(SHOT, expo=0.09, fig_expo=1.0)
    sc.frame_set(F0)
    C.finish_and_save(sc, SHOT)


main()
