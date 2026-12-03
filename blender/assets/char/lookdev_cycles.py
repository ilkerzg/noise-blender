import bpy, sys, os, math
from mathutils import Vector, Quaternion, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(OPEN, "blender", "lib"))
import noise_char as nc

argv = sys.argv[sys.argv.index("--") + 1:]
def opt(name, default):
    if name in argv:
        i = argv.index(name); v = argv[i + 1]; del argv[i:i + 2]; return v
    return default
ASSET = opt("--asset", nc.ASSET)
SKIN = opt("--skin", None)
SAMPLES = int(opt("--samples", "128"))
SCALE = float(opt("--scale", "1.0"))
OUT, VIEWS = argv[0], argv[1:]
os.makedirs(os.path.dirname(os.path.abspath(OUT)) if OUT.endswith(".blend") else OUT, exist_ok=True)

G = lambda v: Vector((v[0], -v[2], v[1]))
LOWSUN = dict(sun=(.8, .13, .05), col=(1., .68, .42), strength=5.5, sky=(.30, .38, .58), ground=(.42, .37, .31))
DAWN = dict(sun=(-.55, .36, .75), col=(1., .8, .62), strength=4.0, sky=(.55, .58, .66), ground=(.42, .37, .31))
FACE_AT = lambda az, el=0., d=.72, ty=1.645: dict(pos=(math.sin(az) * d, ty + .01 + el, .03 + math.cos(az) * d), target=(0, ty, .03))
V = {
    "face": dict(size=(1920, 1080), h=1, cam=dict(pos=(-.38, 1.66, .62), target=(-.015, 1.635, .05)), lens=85, light=LOWSUN,
                 expr=dict(squint=.15, smile=.12)),
    "faceFront": dict(size=(1920, 1080), h=1, cam=dict(pos=(0, 1.66, .7), target=(0, 1.64, 0)), lens=85, light=LOWSUN),
    "face34": dict(size=(1920, 1080), h=1, cam=FACE_AT(.8, .02), lens=85, light=DAWN),
    "faceProfile": dict(size=(1920, 1080), h=1, cam=FACE_AT(-math.pi / 2, .01), lens=85, light=DAWN),
    "faceBack": dict(size=(1920, 1080), h=1, cam=FACE_AT(math.pi * .8, .12), lens=85, light=DAWN),
    "mid": dict(size=(1920, 1080), h=1, cam=dict(pos=(-.75, 1.45, 1.9), target=(0, 1.38, 0)), lens=50, light=LOWSUN),
    "hand": dict(size=(1920, 1080), h=1, pose="hand", cam=dict(bone="finger3-1.L", rel=(.12, .1, .5)), lens=70, light=DAWN),
    "seams": dict(size=(1920, 1080), h=.3, heal=.8, cam=dict(pos=(.25, 1.35, .9), target=(0, 1.3, .1)), lens=85, light=DAWN),
}
V["mitten"] = dict(V["hand"], h=0)
for h in (.25, .3, .4, .5, .53, .6):
    V[f"eyes-{h}"] = dict(size=(1920, 1080), h=h, cam=FACE_AT(.35, .01, .62), lens=85, light=DAWN)
V["seams-front"] = dict(V["seams"], heal=.55)
V["seams-healed"] = dict(V["seams"], heal=1.)
V["scalp-0.5"] = dict(size=(1920, 1080), h=.5, cam=FACE_AT(-.6, .12), lens=85, light=LOWSUN)
GOLDEN = dict(sun=(.3, .12, -.9), col=(1., .64, .38), strength=6.5, sky=(.42, .4, .45), ground=(.4, .33, .27))
V["hand100-palm"] = dict(size=(1920, 1080), h=1, pose="hand", cam=dict(bone="finger3-1.L", rel=(.15, .12, .57)), lens=100,
                         light=dict(GOLDEN, sun=(-.35, .3, .9)))
V["hand100-back"] = dict(size=(1920, 1080), h=1, cam=dict(bone="finger3-1.L", rel=(.5, .05, .28)), lens=100,
                         light=dict(GOLDEN, sun=(.7, .3, .65)))
V["hand100-backlit"] = dict(size=(1920, 1080), h=1, pose="reach", cam=dict(bone="finger3-1.L", rel=(-.5, -.12, -.25)), lens=100,
                           light=dict(GOLDEN, sky=(1.1, .72, .46)), backlit=True)
V["hand100-bent"] = dict(V["hand100-back"], pose="bent")
for h in (.4, .45, .5, .57, .65, .71):
    for v, yaw, cx in (("F", 0, 0), ("B", math.pi, 0), ("Q", 0, 2.4)):
        V[f"lin{v}-{h}"] = dict(size=(640, 1440), h=h, yaw=yaw, cam=dict(pos=(cx, 1.05, 4.6 - (.6 if cx else 0)), target=(0, .9, 0)),
                                lens=50, light=DAWN)
for h in (.4, .45, .5, .55, .6):
    V[f"hairF-{h}"] = dict(size=(1920, 1080), h=h, cam=FACE_AT(0, .06, .7, 1.68), lens=85, light=DAWN)
    V[f"hair34-{h}"] = dict(size=(1920, 1080), h=h, cam=FACE_AT(.8, .06, .7, 1.68), lens=85, light=DAWN)
for h in (.26, .28):
    V[f"m1med-{h}"] = dict(size=(1920, 1080), h=h, pose="heart", cam=dict(pos=(.75, 1.45, 1.7), target=(0, 1.3, 0)), lens=50, light=DAWN)
    V[f"m1face-{h}"] = dict(size=(1920, 1080), h=h, pose="heart", cam=FACE_AT(.4, -.08, .75), lens=85, light=DAWN)
for h in (.28, .3, .32):
    V[f"m1chest-{h}"] = dict(size=(1920, 1080), h=h, pose="heart", cam=dict(bone="bead", rel=(.02, .02, .55)), lens=85, light=DAWN)
for h in (.45, .5, .536, .55, .62):
    V[f"m1face-{h}"] = dict(size=(1920, 1080), h=h, cam=FACE_AT(.4, -.08, .75), lens=85, light=DAWN)
for h in (.75, .82, .88, .95, .96):
    V[f"m1mid-{h}"] = dict(size=(1920, 1080), h=h, cam=dict(pos=(-.75, 1.45, 1.9), target=(0, 1.38, 0)), lens=50, light=DAWN)
for h in (.26,):
    V[f"m1bow-{h}"] = dict(size=(1920, 1080), h=h, pose="heartbow", cam=FACE_AT(.4, -.08, .75), lens=85, light=DAWN)
    V[f"m1bowmed-{h}"] = dict(size=(1920, 1080), h=h, pose="heartbow", cam=dict(pos=(.75, 1.45, 1.7), target=(0, 1.3, 0)), lens=50, light=DAWN)
V["m1chest-ht7"] = dict(V["m1chest-0.3"], h=.31, expr={"heart": .7})
V["m1chest-ht10"] = dict(V["m1chest-0.3"], h=.31, expr={"heart": .7, "heart_tone": 1.})
for h in (.48, .5, .52):
    V[f"m1lit-{h}"] = dict(size=(1920, 1080), h=h, cam=FACE_AT(.4, -.08, .75), lens=85, light=GOLDEN, backlit=True)
for h in (0, .15, .3, .4, .5, .6, .7, .75, .9, 1):
    V[f"stage-{h}"] = dict(size=(640, 1440), h=h, cam=dict(pos=(.9, 1.05, 4.6), target=(0, .9, 0)), lens=50, light=DAWN)
for i, yaw in enumerate((0, math.pi / 2, math.pi)):
    V[f"turn-{i}"] = dict(size=(640, 1440), h=1, yaw=yaw, cam=dict(pos=(0, 1.05, 4.6), target=(0, .9, 0)), lens=50, light=DAWN)

sc = bpy.context.scene
for o in list(sc.objects): bpy.data.objects.remove(o)
sc.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons["cycles"].preferences
for dev in ("METAL", "OPTIX", "CUDA", "HIP"):
    try:
        prefs.compute_device_type = dev; prefs.get_devices()
        if any(d.type == dev for d in prefs.devices): break
    except TypeError:
        continue
for d in prefs.devices: d.use = True
sc.cycles.device = 'GPU'
sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.max_bounces = 12; sc.cycles.transparent_max_bounces = 64; sc.cycles.transmission_bounces = 12
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'None'
sc.render.film_transparent = False
world = bpy.data.worlds.new("lookdev"); sc.world = world; world.use_nodes = True
wn = world.node_tree.nodes; bg = wn["Background"]
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
sun.data.angle = math.radians(1.1)
gm = bpy.data.meshes.new("ground"); gm.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
ground = bpy.data.objects.new("ground", gm); sc.collection.objects.link(ground)
gmat = bpy.data.materials.new("sand"); gmat.use_nodes = True; ground.data.materials.append(gmat)
cam = bpy.data.objects.new("CAM", bpy.data.cameras.new("CAM")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.sensor_fit = 'VERTICAL'; cam.data.sensor_height = 24.

rig = nc.add_man(sc, name="MAN", h=1.0, asset=ASSET)
if SKIN:
    for n in bpy.data.materials["noise_man_skin"].node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and n.image.colorspace_settings.name != 'Non-Color':
            n.image = bpy.data.images.load(os.path.abspath(SKIN))
rest = {pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}

def W(pb): return rig.matrix_world @ pb.head
def aim(bone, child, d, amt=1.0):
    bpy.context.view_layer.update()
    pb, cb = rig.pose.bones[bone], rig.pose.bones[child]
    cur = (W(cb) - W(pb)).normalized(); q = Quaternion((1, 0, 0, 0)).slerp(cur.rotation_difference(Vector(d).normalized()), amt)
    rotw(pb, q)
def rotw(pb, q):
    M = rig.matrix_world @ pb.matrix; hd = M.translation.copy()
    M2 = Matrix.Translation(hd) @ q.to_matrix().to_4x4() @ Matrix.Translation(-hd) @ M
    pb.matrix = rig.matrix_world.inverted() @ M2
    bpy.context.view_layer.update()

def pose(kind):
    for pb in rig.pose.bones: pb.matrix_basis = rest[pb.name]
    bpy.context.view_layer.update()
    if kind == "rest": return
    for s, sx in (("L", 1), ("R", -1)):
        if kind == "hand" and s == "L":
            aim(f"upperarm01.{s}", f"lowerarm01.{s}", G((sx * .22, -1, .2)))
            aim(f"lowerarm01.{s}", f"wrist.{s}", G((-sx * .25, .45, 1)))
        elif kind == "reach" and s == "L":
            aim(f"upperarm01.{s}", f"lowerarm01.{s}", G((sx * .2, .45, 1)))
            aim(f"lowerarm01.{s}", f"wrist.{s}", G((sx * .1, .6, 1)))
        elif kind in ("heart", "heartbow") and s == "R":
            bpy.context.view_layer.update()
            S, E, Wr = (W(rig.pose.bones[b]) for b in ("upperarm01.R", "lowerarm01.R", "wrist.R"))
            a, b2 = (E - S).length, (Wr - E).length
            T = W(rig.pose.bones["bead"]) + G((-.085, -.035, .05))
            u = T - S; d = min(u.length, a + b2 - 1e-3); u.normalize()
            p = G((-.6, -1, -.3)); p = (p - u * p.dot(u)).normalized()
            x = (a * a - b2 * b2 + d * d) / (2 * d); Ew = S + u * x + p * math.sqrt(max(a * a - x * x, 0))
            aim("upperarm01.R", "lowerarm01.R", Ew - S)
            aim("lowerarm01.R", "wrist.R", T - W(rig.pose.bones["lowerarm01.R"]))
            aim("wrist.R", "finger3-1.R", G((1, .3, .12)))
            pw = rig.pose.bones["wrist.R"]
            dd = (W(rig.pose.bones["finger3-1.R"]) - W(pw)).normalized()
            lat = (W(rig.pose.bones["finger5-1.R"]) - W(rig.pose.bones["finger2-1.R"])).normalized()
            n = dd.cross(lat).normalized()
            if n.dot(W(rig.pose.bones["finger1-3.R"]) - W(pw)) < 0: n = -n
            tg = G((0, 0, -1)); tg = (tg - dd * tg.dot(dd)).normalized()
            rotw(pw, n.rotation_difference(tg))
        else:
            aim(f"upperarm01.{s}", f"lowerarm01.{s}", G((sx * .16, -1, .04)))
            aim(f"lowerarm01.{s}", f"wrist.{s}", G((sx * .03, -1, .28)))
        curl = {"hand": (.3, .5, .35), "bent": (1.0, 1.35, .8), "heart": (.08, .14, .1), "heartbow": (.08, .14, .1)}.get(kind, (.12, .2, .14))
        for k in range(1, 6):
            for j in range(1, 4):
                b = f"finger{k}-{j}.{s}"
                if b not in rig.pose.bones: continue
                pb = rig.pose.bones[b]
                d = ((rig.matrix_world @ pb.tail) - W(pb)).normalized()
                k2, k5 = W(rig.pose.bones[f"finger2-1.{s}"]), W(rig.pose.bones[f"finger5-1.{s}"])
                lat = (k5 - k2).normalized(); n = d.cross(lat).normalized()
                if n.dot(W(rig.pose.bones[f"finger1-3.{s}"]) - W(pb)) < 0: n = -n
                a = .2 * (.5 if j == 1 else 1) if k == 1 else curl[j - 1] * (1 + .15 * (k - 2))
                rotw(pb, Quaternion(d.cross(n).normalized(), a))
    if kind == "heartbow":
        rotw(rig.pose.bones["head"], Quaternion((1, 0, 0), math.radians(25)) @ Quaternion((0, 0, 1), math.radians(-20)))

def light(L):
    d = G(L["sun"]).normalized()
    sun.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    sun.data.color = L["col"]; sun.data.energy = L["strength"]
    bg.inputs["Color"].default_value = (*L["sky"], 1); bg.inputs["Strength"].default_value = 1.0
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*L["ground"], 1)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .95

SAVE = OUT.endswith(".blend")
def key(owner, path, f):
    owner.keyframe_insert(path, frame=f)
for f, v in enumerate(VIEWS, 1):
    J = V[v]
    st = dict(h=J["h"], heal=J.get("heal", -1), warm=-1, bead=1, heart=-1, heart_tone=.7, blink=0, squint=0, smile=0, jaw=0, breath=0)
    st.update(J.get("expr", {}))
    nc.set_state(rig, frame=f if SAVE else None, **st)
    rig.rotation_euler = (0, 0, J.get("yaw", 0))
    pose(J.get("pose", "relaxed"))
    light(J["light"])
    c = J["cam"]
    if "bone" in c:
        tg = W(rig.pose.bones[c["bone"]]); pos = tg + G(c["rel"])
    else:
        tg, pos = G(c["target"]), G(c["pos"])
    cam.location = pos; cam.rotation_euler = (tg - pos).to_track_quat('-Z', 'Y').to_euler()
    if J.get("backlit"):
        d = (tg - pos).normalized(); d.z += .14
        sun.rotation_euler = d.normalized().to_track_quat('Z', 'Y').to_euler()
    cam.data.lens = J["lens"]; cam.data.clip_start = .02
    sc.render.resolution_x, sc.render.resolution_y = (int(J["size"][0] * SCALE), int(J["size"][1] * SCALE))
    sc.render.resolution_percentage = 100
    if SAVE:
        key(rig, "rotation_euler", f)
        for pb in rig.pose.bones:
            key(pb, "rotation_quaternion" if pb.rotation_mode == 'QUATERNION' else "rotation_euler", f); key(pb, "location", f)
        key(sun, "rotation_euler", f); key(sun.data, "color", f); key(sun.data, "energy", f)
        key(bg.inputs["Color"], "default_value", f)
        key(gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"], "default_value", f)
        key(cam, "location", f); key(cam, "rotation_euler", f); key(cam.data, "lens", f)
        print("keyed", f, v, flush=True)
        continue
    sc.render.filepath = os.path.join(OUT, v + ".png")
    bpy.ops.render.render(write_still=True)
    print("rendered", v, flush=True)
if SAVE:
    for a in bpy.data.actions:
        for fc in getattr(a, "fcurves", []):
            for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT'
    sc.frame_start, sc.frame_end = 1, len(VIEWS)
    for lib in list(bpy.data.libraries):
        if "datafiles" in lib.filepath: bpy.data.libraries.remove(lib)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(OUT), relative_remap=True)
    print("saved", OUT, flush=True)
