import json
import os
import re
import sys
import time

import bpy

cfg = json.load(open(sys.argv[sys.argv.index("--") + 1]))
if cfg.get("t0"):
    print(f"NOISEFARM_LOAD {time.time() - cfg['t0']:.2f}", flush=True)
scene = bpy.context.scene
r = scene.render
c = scene.cycles
r.engine = "CYCLES"


def pick_device():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.refresh_devices()
        devs = [d for d in prefs.devices if d.type == kind]
        if devs:
            for d in prefs.devices:
                d.use = d.type == kind
            return kind, ", ".join(d.name for d in devs)
    return "CPU", "cpu"


kind, names = pick_device()
print(f"NOISEFARM_DEVICE {kind} {names}", flush=True)
c.device = "CPU" if kind == "CPU" else "GPU"


if cfg.get("res_x"):
    r.resolution_x, r.resolution_y = cfg["res_x"], cfg["res_y"]
r.resolution_percentage = 100
r.use_border = False
r.use_persistent_data = cfg.get("persistent", True)
r.use_compositing = False
r.use_sequencer = False
if cfg.get("samples"):
    c.samples = cfg["samples"]
if cfg.get("adaptive_threshold"):
    c.use_adaptive_sampling = True
    c.adaptive_threshold = cfg["adaptive_threshold"]
c.time_limit = 0
c.use_animated_seed = True
den = cfg.get("denoiser") or (c.denoiser if c.use_denoising else "NONE")
if den == "OPTIX" and kind != "OPTIX":
    den = "OPENIMAGEDENOISE"
c.use_denoising = den != "NONE"
if c.use_denoising:
    if cfg.get("denoiser"):
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.denoiser = den
    c.denoising_use_gpu = c.device == "GPU"
print("NOISEFARM_INFO " + json.dumps({"samples": c.samples, "adaptive": c.adaptive_threshold if c.use_adaptive_sampling
                                      else None, "denoiser": den, "max_bounces": c.max_bounces}), flush=True)

engine = cfg.get("engine") or "cycles"
if engine != "cycles":
    for vl in scene.view_layers:
        if vl.name == "NOISE_DATA":
            vl.use = False
if engine == "workbench":
    r.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = cfg.get("wb_color") or "RANDOM"
    sh.show_shadows = False
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    scene.display.render_aa = cfg.get("wb_aa") or "FXAA"
    r.use_motion_blur = False
    for cam in bpy.data.cameras:
        if cam.library is None:
            cam.dof.use_dof = False
    sys.path.insert(0, cfg["lib"])
    import noise_passes as npx
    for ob in scene.objects:
        if npx.is_volume_shell(ob):
            try:
                ob.hide_render = True
            except AttributeError:
                print(f"NOISEFARM_WARN workbench: linked volume {ob.name} stays visible", flush=True)
elif engine == "eevee":
    for ident in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            r.engine = ident
            break
        except TypeError:
            continue
    scene.eevee.taa_render_samples = cfg.get("samples") or 16
if engine != "cycles":
    print("NOISEFARM_INFO " + json.dumps({"engine": r.engine}), flush=True)

im = r.image_settings
want_exr = not cfg["raw"] or cfg.get("exr")
if want_exr:
    sys.path.insert(0, cfg["lib"])
    import noise_passes as npx
    npx.setup_data_layer(scene, **({"samples": cfg["data_samples"]} if cfg.get("data_samples") else {}))
    try:
        npx.setup_mist(scene)
    except AttributeError as e:
        m = scene.world.mist_settings
        print(f"NOISEFARM_WARN mist not set ({e}); world has start {m.start} depth {m.depth} {m.falloff}", flush=True)

info = {"autoexec_fail": bpy.app.autoexec_fail,
        "data_samples": scene.view_layers[npx.DATA_LAYER].samples if want_exr else None}
print("NOISEFARM_INFO " + json.dumps(info), flush=True)


def use_exr():
    npx.setup_output(scene)


def use_png():
    im.media_type = "IMAGE"
    im.file_format, im.color_mode, im.color_depth, im.compression = "PNG", "RGB", "8", 15


use_exr() if want_exr else use_png()
r.use_file_extension = True
t_frame = [time.time()]
phase = ["beauty"]
beauty_s = {}
ph = {"cat": "scene update", "t": time.time(), "acc": {}}


def stat_cat(s):
    pre = "data " if "NOISE_DATA" in s else ""
    for key, cat in (("kernel", "kernels"), ("Denois", "denoise"), ("Sample", "sample"), ("Path Tracing", "sample"),
                     ("Synchroniz", "sync"), ("Loading", "load"), ("Updating", None)):
        if key in s:
            if cat:
                return pre + cat
            w = s[s.index("Updating"):].split()
            return pre + "update " + (w[1].lower() if len(w) > 1 else "")
    rest = [x.strip() for x in s.split("|")
            if x.strip() and not x.strip().startswith(("Fra:", "Time:", "Mem:", "Remaining:", "Peak"))]
    return pre + "other: " + " ".join(re.sub(r"[\d/.,:%()]+", " ", rest[-1]).split()[:4]) if rest else pre + "other"


def phase_close(cat):
    now = time.time()
    ph["acc"][ph["cat"]] = ph["acc"].get(ph["cat"], 0.0) + now - ph["t"]
    ph.update(cat=cat, t=now)


@bpy.app.handlers.persistent
def on_stats(s, *_):
    cat = stat_cat(str(s))
    if cat != ph["cat"]:
        if cat.endswith("sample") and not ph.get("sampling"):
            ph["sampling"] = True
            print("NOISEFARM_SAMPLING", flush=True)
        phase_close(cat)


@bpy.app.handlers.persistent
def on_write(sc, *_):
    now = time.time()
    f, dt = sc.frame_current, now - t_frame[0]
    t_frame[0] = now
    phase_close("scene update")
    key = f"{f}" if phase[0] == "beauty" else f"{f}d"
    print(f"NOISEFARM_PHASES {key} " + json.dumps({k: round(v, 2) for k, v in ph["acc"].items() if v >= 0.01}),
          flush=True)
    ph["acc"] = {}
    if phase[0] == "beauty":
        beauty_s[f] = dt
        print(f"NOISEFARM_BEAUTY {f} {dt:.2f}", flush=True)
        if not separate:
            print(f"NOISEFARM_FRAME {f} {dt:.2f}", flush=True)
    else:
        print(f"NOISEFARM_FRAME {f} {beauty_s.get(f, 0) + dt:.2f}", flush=True)


def write_cameras(a, b):
    t = time.time()
    for f, rec in npx.camera_records(scene, range(a, b + 1)).items():
        with open(f"{cfg['out']}/f{f:04d}.cam.json", "w") as fh:
            json.dump(rec, fh)
    print(f"NOISEFARM_CAMREC {a}-{b} {time.time() - t:.2f}", flush=True)


def runs_of(frames, split):
    runs = []
    for f in sorted(frames):
        if runs and f == runs[-1][1] + 1 and not split:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    return runs


def render_range(a, b, prefix):
    scene.frame_start, scene.frame_end, scene.frame_step = a, b, 1
    r.filepath = f"{cfg['out']}/{prefix}####"
    t_frame[0] = time.time()
    ph.update(cat="scene update", t=t_frame[0], acc={})
    bpy.ops.render.render(animation=True)


bpy.app.handlers.render_write.append(on_write)
bpy.app.handlers.render_stats.append(on_stats)
separate = want_exr and cfg.get("data_pass") == "separate"
if separate:
    npx.beauty_pass(scene)
for a, b in runs_of(cfg["frames"], split=cfg["raw"] and want_exr):
    if want_exr:
        write_cameras(a, b)
    render_range(a, b, "f")
    if cfg["raw"] and want_exr:
        use_png()
        bpy.data.images["Render Result"].save_render(f"{cfg['out']}/f{a:04d}.png", scene=scene)
        use_exr()
if separate:
    phase[0] = "data"
    npx.data_pass(scene, True)
    for a, b in runs_of(cfg["frames"], split=False):
        render_range(a, b, "d")
    npx.data_pass(scene, False)
print("NOISEFARM_DONE", flush=True)
sys.stdout.flush()
os._exit(0)
