import glob
import json
import os
import re
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = os.path.abspath(argv[0]), argv[1]
fixed_path = argv[2] if len(argv) > 2 else None
bpy.ops.wm.open_mainfile(filepath=blend, load_ui=False)

files, dirs, missing, absolute = set(), set(), [], []


def lib_of(idb):
    return getattr(idb, "library", None)


def resolve(path, idb=None, lib=None):
    lib = lib if lib is not None else lib_of(idb)
    cands = [bpy.path.abspath(path, library=lib)] if lib else []
    cands.append(bpy.path.abspath(path))
    cands = [os.path.normpath(c) for c in cands]
    return next((c for c in cands if os.path.exists(c) or glob.glob(c.replace("<UDIM>", "*"))), cands[0])


def note_abs(path, idb):
    if path and not path.startswith("//"):
        absolute.append({"id": f"{type(idb).__name__}:{idb.name}", "path": path,
                         "library": lib_of(idb).filepath if lib_of(idb) else None})


BUILTIN = os.path.normpath(bpy.utils.resource_path("LOCAL")) + os.sep


def builtin(p, idb=None):
    lib = lib_of(idb) if idb is not None else None
    return p.startswith(BUILTIN) or (lib is not None and bpy.path.abspath(lib.filepath).startswith(BUILTIN))


def add(path, idb=None, kind="file"):
    if not path:
        return
    p = resolve(path, idb)
    if builtin(p, idb):
        return
    note_abs(path, idb)
    if kind == "seq":
        d, base = os.path.split(p)
        pat = re.sub(r"(<UDIM>|<UVTILE>|#+|\d+)(?=[^\d]*$)", "*", base)
        hits = glob.glob(os.path.join(d, pat))
        if not hits:
            missing.append(p)
        files.update(hits)
    elif kind == "dir":
        (dirs.add(p) if os.path.isdir(p) else None)
    elif os.path.exists(p):
        files.add(p)
    else:
        missing.append(p)


for lib in bpy.data.libraries:
    p = resolve(lib.filepath, lib=lib.parent)
    if builtin(p):
        continue
    note_abs(lib.filepath, lib)
    (files.add(p) if os.path.exists(p) else missing.append(p))

for im in bpy.data.images:
    if im.packed_file or im.source in {"GENERATED", "VIEWER"} or not im.filepath:
        continue
    add(im.filepath, im, "seq" if im.source in {"SEQUENCE", "TILED"} else "file")
for coll, attr in ((bpy.data.movieclips, "filepath"), (bpy.data.sounds, "filepath"), (bpy.data.fonts, "filepath"),
                   (bpy.data.cache_files, "filepath")):
    for idb in coll:
        if getattr(idb, "packed_file", None) or getattr(idb, attr) in ("", "<builtin>"):
            continue
        add(getattr(idb, attr), idb)
for v in bpy.data.volumes:
    if v.packed_file or not v.filepath:
        continue
    add(v.filepath, v, "seq" if v.is_sequence else "file")

stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
for ob in bpy.data.objects:
    for md in getattr(ob, "modifiers", []):
        if md.type == "NODES" and getattr(md, "bake_target", "PACKED") == "DISK":
            add(md.bake_directory or f"//blendcache_{stem}", ob, "dir")
            for b in getattr(md, "bakes", []):
                if getattr(b, "use_custom_path", False) and b.directory:
                    add(b.directory, ob, "dir")
        elif md.type == "FLUID" and md.fluid_type == "DOMAIN":
            add(md.domain_settings.cache_directory, ob, "dir")
        elif md.type in {"PARTICLE_SYSTEM", "CLOTH", "SOFT_BODY", "DYNAMIC_PAINT"}:
            pc = getattr(getattr(md, "point_cache", None), "use_disk_cache", False) or any(
                p.point_cache.use_disk_cache for p in ob.particle_systems)
            if pc:
                add(f"//blendcache_{stem}", ob, "dir")

for p in bpy.utils.blend_paths(absolute=True, packed=False, local=False):
    p = os.path.normpath(p)
    if p in files or builtin(p) or any(p.startswith(d + os.sep) for d in dirs) or re.search(r"<UDIM>|<UVTILE>|#", p):
        continue
    if os.path.isdir(p):
        dirs.add(p)
    elif os.path.exists(p):
        files.add(p)
    elif not any(m == p for m in missing):
        missing.append(p)

fixed = False
main_abs = [a for a in absolute if a["library"] is None]
if main_abs and fixed_path:
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=fixed_path, copy=True, relative_remap=False, compress=True)
    absolute = [a for a in absolute if a["library"] is not None]
    fixed = True

files.discard(blend)
sc = bpy.context.scene
scene = {"name": sc.name, "frame_start": sc.frame_start, "frame_end": sc.frame_end,
         "resolution": [sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage],
         "camera": sc.camera.name if sc.camera else None, "engine": sc.render.engine,
         "sampling": {"samples": sc.cycles.samples, "adaptive": sc.cycles.use_adaptive_sampling,
                      "adaptive_threshold": round(sc.cycles.adaptive_threshold, 5),
                      "denoiser": sc.cycles.denoiser if sc.cycles.use_denoising else "NONE",
                      "max_bounces": sc.cycles.max_bounces}}
json.dump({"blend": blend, "scene": scene, "files": sorted(files), "dirs": sorted(dirs),
           "missing": sorted(set(missing)), "absolute": absolute, "fixed": fixed}, open(out, "w"), indent=1)
print("NOISEPACK ok", len(files), "files", len(dirs), "dirs", len(missing), "missing", flush=True)
