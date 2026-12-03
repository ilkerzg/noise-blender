import math

import bpy
import numpy as np
from mathutils import Vector

import natlib as nl
import paths as pa

GOBO_H = 800.


def kit_collections(trees=True):
    kit = nl.collection("KIT")
    plants = nl.build_meadow_kit(kit)
    under = nl.ph_understory(kit)
    near = far = None
    if trees:
        protos = nl.tree_protos(kit)
        far = nl.collection("NAT_TreesFar", kit)
        near = nl.collection("NAT_TreesNear", kit)
        for name, o in protos.items():
            (near if name.endswith("LOD0") else far).objects.link(o)
    bpy.context.view_layer.layer_collection.children[kit.name].exclude = True
    return plants, under, near, far


def wood_field(X, Y, n_up):
    x, z = X, -Y
    w = nl.fbm(x / 160. + 4., z / 160. + 4., 4) + .25 * (1. - n_up) * 4.
    return nl.sstep(.5, .62, w)


def vertex_normals_up(ob):
    me = ob.data
    n = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("normal", n)
    return n.reshape(-1, 3)[:, 2].astype(np.float64)


def build(shot, f0, f1, vshot, fig, cam, near_box, gk_v2, crush_v2=None, crush_key=None, fstop=5.6, focus_h=1.15,
          hdri="wasteland_clouds_puresky", sun_v2=(-.686, .242, -.686), sun_col=(1., .8, .58), sun_strength=8.5,
          sky_strength=.35, cloud_cover=.42, edge=None, clear_figure=False, wood_v2=None, woods_far=True,
          grass_density=240., seed_density=18., flower_density=5., under_density=30., wind=1., r0=5., step=.25,
          extra=None, cam_override=None, hand_deg=.3, edit=True, post=None, sky_tint=(1., 1., 1.), slow=None, level=None, lens_clear=None):
    sc = nl.reset_scene(shot, f0, f1)
    frames = list(range(f0, f1 + 1))
    set_c = nl.collection("SET")
    light_c = nl.collection("LIGHT")
    plants, under, trees_near, trees_far = kit_collections()

    figs = [fig(f) for f in frames]
    root = [nl.b_of(x, y, z) for x, y, z, _ in figs]
    rotz = [nl.rotz_of_yaw(w) for *_, w in figs]
    cams = [cam(f) for f in frames]
    ro = [nl.b_of(*c[0]) for c in cams]
    ta = [nl.b_of(*c[1]) for c in cams]
    lens = 12. * cams[0][2]

    centre = (float(np.mean([r.x for r in ro])), float(np.mean([r.y for r in ro])))
    def ground_b(X, Y):
        h = nl.meadow_ground(X, -Y, vshot)
        if level:
            cx, cy, z, r0, r1 = level
            h = h + (z - h) * (1. - nl.sstep(r0, r1, np.hypot(X - cx, Y - cy)))
        return h

    terrain = nl.terrain_mesh("NAT_terrain", ground_b, near_box, step, 9000., centre, set_c)
    terrain.data.materials.append(nl.ground_material())

    hs = [(f, pa.human_at(f)) for f in frames]
    rig, body, croot = nl.add_man(shot, root[0], rotz[0], hs, ground=[terrain], slow=slow)

    camo = nl.add_camera(lens, nl.collection("CAMERA"))
    W = {"scene": sc, "cam": camo, "rig": rig, "body": body, "root": croot, "terrain": terrain, "set": set_c,
         "light": light_c, "trees_near": trees_near, "trees_far": trees_far, "frames": frames, "fig_root": root,
         "fig_rotz": rotz, "lens": lens}
    if cam_override:
        ro, ta, focus = cam_override(W, frames)
    else:
        focus = [((root[i] + Vector((0, 0, focus_h))) - ro[i]).length for i in range(len(frames))]
    W["ro"], W["ta"] = ro, ta
    nl.key_camera(camo, frames, ro, ta, focus=focus, fstop=fstop, hand_deg=hand_deg)
    if extra:
        extra(W)

    edit_cams = None
    if edit:
        anchors = {"MAN": rig}
        anchors.update(W.get("anchors", {}))
        edit_cams, cms = nl.edit_cameras(sc, shot, anchors)
        W["edit_cams"] = edit_cams
    else:
        cms = nl.camera_frames(sc, ro, ta, lens, step=4)

    P = nl.verts_np(terrain)
    if edit:
        dens, _ = nl.cut_density(cms, P, r0)
        cms = [c for cut in cms for c in cut[3]]
    else:
        vis, dmin = nl.view_weight(P, cms, margin=.3)
        dens = np.where(vis, np.clip((r0 / np.maximum(dmin, 1e-3)) ** 2, 0., 1.), 0.)
        dens[dmin > 900.] = 0.
    if lens_clear:
        dl = np.full(len(P), 1e9)
        for c in cms:
            dl = np.minimum(dl, np.hypot(P[:, 0] - c[3][0], P[:, 1] - c[3][1]))
        dens = dens * nl.sstep(lens_clear[0], lens_clear[1], dl)
    x, z = P[:, 0], -P[:, 1]
    nl.set_point_attr(terrain, "gk", gk_v2(x, z))
    nl.set_point_attr(terrain, "crush", crush_v2(x, z) if crush_v2 else np.zeros(len(P)))
    nl.set_point_attr(terrain, "flow", nl.sstep(.56, .72, nl.fbm(x * .09 + 17., z * .09 + 3., 3)) * .9 + .1)
    nup = vertex_normals_up(terrain)
    wood = wood_field(P[:, 0], P[:, 1], nup) if wood_v2 is None else wood_v2(x, z, P[:, 2], nup)
    wvis, _ = nl.view_weight(P, cms, margin=.15)
    dc = np.hypot(P[:, 0] - centre[0], P[:, 1] - centre[1])
    nl.set_point_attr(terrain, "wood", wood * wvis * (dc < 1800.) * (dc > 25.))

    params = dict(Grass_Density=grass_density, Seed_Density=seed_density, Flower_Density=flower_density,
                  Under_Density=under_density, Wind_Strength=wind)
    W["meadow"] = nl.layered_meadow(terrain, dens, [(r.x, r.y) for r in root], plants, under, body, set_c,
                                    bpy.data.collections["KIT"], params, crush_key=crush_key,
                                    path_t=[f / 24. for f in frames])
    if woods_far:
        nl.add_woods(terrain, trees_far, set_c, Density=.0035, Scale_Min=2.2, Scale_Max=3.4)

    sun_b = nl.sun_vec_b(sun_v2)
    W["sun_b"] = sun_b
    nl.world_sky(hdri, sun_b, strength=sky_strength, tint=sky_tint)
    nl.add_sun(sun_b, sun_strength, sun_col, light_c)
    nl.add_haze(centre, light_c, radius=3000., top=700.)
    ground_ref = float(np.mean([r.z for r in root]))

    def proj(p):
        t = (GOBO_H - p[2]) / sun_b.z
        return (p[0] + sun_b.x * t, p[1] + sun_b.y * t)

    clear = [proj((r.x, r.y, r.z)) for r in root[::24]] if clear_figure else []

    def mask(nb, xy):
        cov = nl.cloud_cover(nb, xy, 900., cloud_cover, seed=3.7)
        for c in clear:
            d = nb.vmath("DISTANCE", xy, (c[0], c[1], 0.))
            cov = nb.math("MULTIPLY", cov, nb.maprange(d, 90., 300., 0., 1., interp="SMOOTHSTEP"))
        if edge is not None:
            sep = nb.n("ShaderNodeSeparateXYZ", {"Vector": xy})
            s = nb.math("SUBTRACT", sep.outputs["X"], nb.math("MULTIPLY", sep.outputs["Y"], .35))
            u = nb.math("ADD", nb.math("MULTIPLY", sep.outputs["X"], .35), sep.outputs["Y"])
            wob = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", xy, scale=1. / 70.), "Detail": 5.,
                                              "Roughness": .6}).outputs["Fac"]
            s2 = nb.math("ADD", s, nb.math("MULTIPLY", nb.math("SUBTRACT", wob, .5), 40.))
            inside = nb.math("MULTIPLY", nb.maprange(s2, -7., 7., 0., 1., interp="SMOOTHSTEP"),
                             nb.maprange(s2, 380., 520., 1., 0., interp="SMOOTHSTEP"))
            inside = nb.math("MULTIPLY", inside, nb.maprange(nb.math("ABSOLUTE", u), 500., 800., 1., 0.,
                                                             interp="SMOOTHSTEP"))
            thin = nb.n("ShaderNodeTexNoise", {"Vector": nb.vmath("SCALE", xy, scale=1. / 120.), "Detail": 4.}).outputs["Fac"]
            inside = nb.math("MULTIPLY", inside, nb.maprange(thin, .62, .7, 1., .82))
            near_edge = nb.maprange(s, -420., -260., 0., 1., interp="SMOOTHSTEP")
            cov = nb.math("MAXIMUM", nb.math("MULTIPLY", cov, nb.math("SUBTRACT", 1., near_edge)), inside)
        return nb.math("MINIMUM", cov, .9)

    gobo = nl.add_gobo("NAT_clouds", light_c, 24000., GOBO_H, mask)
    for f in (f0 - 2, f1 + 2):
        if edge is not None:
            k = (sun_b.x - .35 * sun_b.y) * (GOBO_H - ground_ref) / sun_b.z
            gobo.location = (edge(f) + k, 0., GOBO_H)
        else:
            gobo.location = (-.105 * 2.6 * (f - f0), .02 * 2.6 * (f - f0), GOBO_H)
        gobo.keyframe_insert("location", frame=f)
    nl.set_linear(gobo.animation_data.action)
    lo = np.min(np.array([tuple(r) for r in root]), axis=0) - np.array([6., 6., .1])
    hi = np.max(np.array([tuple(r) for r in root]), axis=0) + np.array([6., 6., 2.6])
    nl.add_motes(set_c, lo, hi, count=int(min(9000, 25. * np.prod(hi - lo))))
    if post:
        post(W)
    return W


def staging(shot, fig, cam, frames, notes, extra=None):
    figs = [fig(f) for f in frames]
    root = [nl.b_of(x, y, z) for x, y, z, _ in figs]
    rotz = [nl.rotz_of_yaw(w) for *_, w in figs]
    cams = [cam(f) for f in frames]
    r0, rz0 = root[0], rotz[0]
    fwd = (math.sin(rz0), -math.cos(rz0))
    right = (-math.cos(rz0), -math.sin(rz0))
    local = []
    for f, r, rz in zip(frames, root, rotz):
        d = r - r0
        local.append({"f": f, "fwd_m": round(d.x * fwd[0] + d.y * fwd[1], 4),
                      "right_m": round(d.x * right[0] + d.y * right[1], 4), "dz_m": round(d.z, 4),
                      "turn": round(rz - rz0, 4)})
    data = {"shot": shot, "frames": [frames[0], frames[-1]],
            "coords": "Blender metres, Z up, scene frame = film frame. root = the man's feet centre on the ground "
                      "(v2 path, exact). local = in his start frame (CHAR_ROOT, rig-local): fwd_m along his facing "
                      "(-Y), right_m to his right (-X), dz_m height change, turn = yaw change (rad, about Z)",
            "char_root": {"location": [round(v, 4) for v in r0], "rot_z": round(rz0, 4)},
            "notes": notes,
            "root": [{"f": f, "x": round(r.x, 4), "y": round(r.y, 4), "z": round(r.z, 4), "rot_z": round(rz, 4)}
                     for f, r, rz in zip(frames, root, rotz)],
            "local": local,
            "camera": [{"f": f, "ro": [round(v, 3) for v in nl.b_of(*c[0])], "ta": [round(v, 3) for v in nl.b_of(*c[1])],
                        "lens_mm": round(12. * c[2], 2)} for f, c in zip(frames, cams)]}
    if extra:
        data.update(extra)
    nl.write_staging(shot, data)
