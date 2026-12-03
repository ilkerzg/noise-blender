import bpy, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
OPEN_B = os.path.normpath(os.path.join(HERE, "..", ".."))
a = sys.argv[sys.argv.index("--") + 1:]
shot, out, kv = a[0], os.path.abspath(a[1]), dict(x.split("=") for x in a[2:])
bpy.ops.wm.open_mainfile(filepath=os.path.join(OPEN_B, "shots", shot + ".blend"))
with bpy.data.libraries.load(os.path.join(HERE, "noise-man.blend"), link=False) as (src, dst):
    dst.materials = [m for m in src.materials if m.startswith("noise_man_")]
new = {m.name.split(".")[0]: m for m in dst.materials if m}
swapped = 0
for o in bpy.data.objects:
    if "noise_kind" not in o or o.type not in ('MESH', 'CURVES'): continue
    for s in o.material_slots:
        if s.material and s.material.name.split(".")[0] in new and s.material != new[s.material.name.split(".")[0]]:
            s.material = new[s.material.name.split(".")[0]]; swapped += 1
    for k, v in kv.items(): o[k] = float(v)
print("swapped", swapped, "material slots; props", kv)
bpy.ops.wm.save_as_mainfile(filepath=out, relative_remap=True)
print("saved", out)
