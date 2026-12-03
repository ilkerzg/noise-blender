import bpy

from rlib import NB, pbr_layer

SAND_COL = (0.80, 0.665, 0.50)


def _attr(nb, name):
    return nb.n("ShaderNodeAttribute", _attribute_name=name, _attribute_type="GEOMETRY").outputs["Fac"]


def _noise(nb, vec, scale, detail=4.0, rough=0.55):
    return nb.n("ShaderNodeTexNoise", Vector=vec, Scale=scale, Detail=detail, Roughness=rough)


def _up(nb):
    geo = nb.n("ShaderNodeNewGeometry")
    sep = nb.n("ShaderNodeSeparateXYZ", Vector=geo.outputs["Normal"])
    return sep.outputs[2], geo


def _cavity(nb, T, vec):
    h = T.get("disp", 0.5)
    c = nb.ramp(nb.math("SUBTRACT", 1.0, h), 0.45, 0.8)
    return nb.math("MULTIPLY", c, nb.ramp(_noise(nb, vec, 12.0, 3).outputs[0], 0.25, 0.65))


def _dust(nb, col, up, vec, amount=0.8, colour=SAND_COL):
    n = _noise(nb, vec, 3.0, 6)
    m = nb.math("MULTIPLY", nb.ramp(up, 0.55, 0.92), nb.ramp(n.outputs[0], 0.38, 0.62))
    m = nb.math("MULTIPLY", m, amount)
    return nb.mix(m, col, colour), m


def mat_stone(name="SR_stone", tint=(1.0, 0.83, 0.64), tex="rock_08", scale=0.75, disp=0.02):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(scale)
    T = pbr_layer(nb, tex, vec)
    blk, brk = _attr(nb, "blk"), _attr(nb, "brk")
    bright = nb.n("ShaderNodeMapRange", Value=blk, To__Min=0.74, To__Max=1.12).outputs[0]
    hue = nb.mix(nb.math("MULTIPLY", nb.math("FRACT", nb.math("MULTIPLY", blk, 7.13)), 0.55), tint, (0.86, 0.80, 0.70))
    col = nb.mix(1.0, T["col"], hue, "MULTIPLY")
    col = nb.mix(1.0, col, nb.n("ShaderNodeCombineXYZ", X=bright, Y=bright, Z=bright), "MULTIPLY")
    col = nb.mix(nb.math("MULTIPLY", brk, 0.3), col, (0.8, 0.68, 0.52))
    up, geo = _up(nb)
    sep = nb.n("ShaderNodeSeparateXYZ", Vector=geo.outputs["Position"])
    sv = nb.n("ShaderNodeMapping", Vector=tc.outputs["Object"], Scale=(9.0, 9.0, 0.35))
    streak = nb.ramp(_noise(nb, sv.outputs[0], 2.0, 3).outputs[0], 0.52, 0.72)
    col = nb.mix(nb.math("MULTIPLY", streak, 0.3), col, (0.25, 0.22, 0.19), "MULTIPLY")
    grime = nb.math("SUBTRACT", 1.0, nb.ramp(sep.outputs[2], 0.0, 0.9))
    col = nb.mix(nb.math("MULTIPLY", grime, 0.45), col, (0.45, 0.38, 0.3), "MULTIPLY")
    lich = nb.math("MULTIPLY", nb.ramp(_noise(nb, vec, 2.3, 5).outputs[0], 0.6, 0.74), nb.ramp(up, -0.2, 0.6))
    col = nb.mix(nb.math("MULTIPLY", lich, 0.55), col, (0.44, 0.47, 0.30))
    cav = _cavity(nb, T, vec)
    col = nb.mix(nb.math("MULTIPLY", cav, 0.6), col, (0.18, 0.15, 0.12), "MULTIPLY")
    mn = _noise(nb, vec, 4.0, 6, 0.6).outputs[0]
    low = nb.math("SUBTRACT", 1.0, nb.ramp(sep.outputs[2], 0.5, 4.0))
    moss = nb.math("MULTIPLY", nb.ramp(cav, 0.12, 0.45), nb.ramp(mn, 0.35, 0.6))
    moss = nb.math("MAXIMUM", moss, nb.math("MULTIPLY", nb.math("MULTIPLY", nb.ramp(up, 0.6, 0.9), nb.ramp(mn, 0.55, 0.7)), 0.8))
    moss = nb.math("MULTIPLY", moss, nb.math("ADD", 0.45, nb.math("MULTIPLY", low, 0.55)), clamp=True)
    mcol = nb.mix(nb.ramp(_noise(nb, vec, 9.0, 3).outputs[0], 0.3, 0.7), (0.12, 0.17, 0.05), (0.3, 0.33, 0.1))
    col = nb.mix(moss, col, mcol)
    col, dust = _dust(nb, col, up, vec, 0.85)
    rough = nb.math("ADD", nb.math("MULTIPLY", T.get("rough", 0.85), 0.25), 0.72, clamp=True)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Normal=T.get("nor"))
    chip = _noise(nb, vec, 1.6, 8, 0.62).outputs[0]
    h = nb.math("ADD", nb.math("MULTIPLY", nb.math("SUBTRACT", T.get("disp", 0.5), 0.5), disp),
                nb.math("MULTIPLY", nb.math("MULTIPLY", nb.math("SUBTRACT", chip, 0.5), brk), 0.06))
    dn = nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0)
    nb.out(bsdf, dn)
    return m


def mat_iron(name="SR_iron", scale=1.2):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(scale)
    A = pbr_layer(nb, "rusty_metal_04", vec, 0.2)
    vec2, _ = nb.coords(scale * 0.6)
    B = pbr_layer(nb, "rust_coarse_01", vec2, 0.2)
    mask = nb.ramp(_noise(nb, vec, 0.9, 6).outputs[0], 0.42, 0.62)
    col = nb.mix(mask, A["col"], B["col"])
    col = nb.mix(0.3, col, (1.45, 1.0, 0.72), "MULTIPLY")
    rough = nb.mixf(mask, A.get("rough", 0.6), B.get("rough", 0.8))
    up, geo = _up(nb)
    col, dust = _dust(nb, col, up, vec, 0.9)
    rough = nb.mixf(dust, rough, 0.95)
    col = nb.mix(nb.math("MULTIPLY", _cavity(nb, A, vec), 0.7), col, (0.1, 0.07, 0.05), "MULTIPLY")
    nor = nb.n("ShaderNodeMix", _data_type="VECTOR", Factor=mask)
    nb.set(nor.inputs[4], A["nor"]); nb.set(nor.inputs[5], B["nor"])
    met = nb.math("MULTIPLY", nb.math("SUBTRACT", 1.0, nb.math("MAXIMUM", mask, dust)), 0.35)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Metallic=met, Normal=nor.outputs[1])
    h = nb.math("MULTIPLY", nb.math("SUBTRACT", nb.mixf(mask, A.get("disp", 0.5), B.get("disp", 0.5)), 0.5), 0.004)
    nb.out(bsdf, nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0))
    return m


def mat_sand(name="SR_sand", wind=(0.8, 0.6), ripple=0.011, wavelength=0.085):
    import math
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(1 / 1.4, "Object")
    A = pbr_layer(nb, "gravelly_sand", vec, 0.0)
    vec2, _ = nb.coords(1 / 6.0, "Object")
    B = pbr_layer(nb, "coast_sand_01", vec2, 0.0)
    big = nb.ramp(_noise(nb, tc.outputs["Object"], 0.12, 4).outputs[0], 0.35, 0.65)
    col = nb.mix(nb.math("MULTIPLY", big, 0.55), A["col"], B["col"])
    col = nb.mix(0.6, col, SAND_COL, "COLOR")
    col = nb.mix(0.5, col, (1.25, 1.1, 0.95), "MULTIPLY")
    ang = math.atan2(wind[1], wind[0])
    rv = nb.n("ShaderNodeMapping", Vector=tc.outputs["Object"], Rotation=(0, 0, -ang))
    wv = nb.n("ShaderNodeTexWave", Vector=rv.outputs[0], _wave_type="BANDS", _bands_direction="X",
              _wave_profile="SAW", Scale=2 * math.pi / (20.0 * wavelength), Distortion=3.5, Detail=3.0,
              Detail__Scale=1.4, Detail__Roughness=0.55)
    amp = nb.ramp(_noise(nb, tc.outputs["Object"], 0.25, 3).outputs[0], 0.3, 0.6)
    rip = nb.math("MULTIPLY", wv.outputs["Fac"], amp)
    col = nb.mix(nb.math("MULTIPLY", rip, 0.12), col, (0.62, 0.52, 0.40), "MULTIPLY")
    rough = nb.math("ADD", nb.math("MULTIPLY", A.get("rough", 0.9), 0.2), 0.78, clamp=True)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Normal=A.get("nor"))
    h = nb.math("ADD", nb.math("MULTIPLY", rip, ripple),
                nb.math("MULTIPLY", nb.math("SUBTRACT", A.get("disp", 0.5), 0.5), 0.012))
    nb.out(bsdf, nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0))
    return m


def mat_concrete(name="SR_concrete", water_z=-0.1, scale=0.6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(scale)
    T = pbr_layer(nb, "concrete_layers_02", vec)
    brk = _attr(nb, "brk")
    col = nb.mix(0.5, T["col"], (0.86, 0.80, 0.70), "MULTIPLY")
    col = nb.mix(nb.math("MULTIPLY", brk, 0.5), col, (0.62, 0.58, 0.52))
    up, geo = _up(nb)
    z = nb.n("ShaderNodeSeparateXYZ", Vector=geo.outputs["Position"]).outputs[2]
    band = nb.math("MULTIPLY", nb.ramp(z, water_z - 0.02, water_z + 0.01),
                   nb.math("SUBTRACT", 1.0, nb.ramp(z, water_z + 0.04, water_z + 0.14)))
    col = nb.mix(nb.math("MULTIPLY", band, 0.8), col, (0.2, 0.22, 0.12))
    wet = nb.math("SUBTRACT", 1.0, nb.ramp(z, water_z - 0.02, water_z + 0.005))
    col = nb.mix(nb.math("MULTIPLY", wet, 0.85), col, (0.11, 0.16, 0.12), "MULTIPLY")
    sv = nb.n("ShaderNodeMapping", Vector=tc.outputs["Object"], Scale=(8.0, 8.0, 0.4))
    streak = nb.ramp(_noise(nb, sv.outputs[0], 2.0, 3).outputs[0], 0.55, 0.75)
    col = nb.mix(nb.math("MULTIPLY", streak, 0.3), col, (0.3, 0.27, 0.22), "MULTIPLY")
    col = nb.mix(nb.math("MULTIPLY", _cavity(nb, T, vec), 0.6), col, (0.18, 0.16, 0.13), "MULTIPLY")
    col, dust = _dust(nb, col, up, vec, 0.7)
    rough = nb.mixf(wet, nb.math("ADD", nb.math("MULTIPLY", T.get("rough", 0.8), 0.3), 0.65, clamp=True), 0.35)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Normal=T.get("nor"))
    chip = _noise(nb, vec, 2.2, 8, 0.6).outputs[0]
    h = nb.math("ADD", nb.math("MULTIPLY", nb.math("SUBTRACT", T.get("disp", 0.5), 0.5), 0.01),
                nb.math("MULTIPLY", nb.math("MULTIPLY", nb.math("SUBTRACT", chip, 0.5), brk), 0.05))
    nb.out(bsdf, nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0))
    return m


def mat_water(name="SR_water", touch=(0.0, 0.0), touch_frame=None, absorb=(0.12, 0.6, 0.52), density=4.5, mirror_k=0.32,
              volume=True):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    geo = nb.n("ShaderNodeNewGeometry")
    sep = nb.n("ShaderNodeSeparateXYZ", Vector=geo.outputs["Position"])
    breeze = _noise(nb, geo.outputs["Position"], 7.0, 2).outputs[0]
    h = nb.math("MULTIPLY", breeze, 0.0004)
    if touch_frame is not None:
        fr = nb.n("ShaderNodeAttribute", _attribute_name="ring_frame", _attribute_type="GEOMETRY").outputs["Fac"]
        tt = nb.math("MAXIMUM", nb.math("DIVIDE", nb.math("SUBTRACT", fr, touch_frame), 24.0), 0.0)
        tx = nb.n("ShaderNodeValue"); tx.label = "touch_x"; tx.outputs[0].default_value = touch[0]
        ty = nb.n("ShaderNodeValue"); ty.label = "touch_y"; ty.outputs[0].default_value = touch[1]
        dx = nb.math("SUBTRACT", sep.outputs[0], tx.outputs[0])
        dy = nb.math("SUBTRACT", sep.outputs[1], ty.outputs[0])
        r = nb.math("SQRT", nb.math("ADD", nb.math("MULTIPLY", dx, dx), nb.math("MULTIPLY", dy, dy)))
        on = nb.math("GREATER_THAN", fr, touch_frame - 0.5)
        for i in range(5):
            tf = nb.math("SUBTRACT", tt, i * 0.16)
            live = nb.math("GREATER_THAN", tf, 0.0)
            tfc = nb.math("MAXIMUM", tf, 0.0)
            front = nb.math("ADD", nb.math("MULTIPLY", tfc, 0.62), 0.02)
            wid = nb.math("ADD", nb.math("MULTIPLY", tfc, 0.12), 0.06)
            q = nb.math("DIVIDE", nb.math("SUBTRACT", r, front), wid)
            env = nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("MULTIPLY", q, q), -1.0))
            env = nb.math("MULTIPLY", env, nb.math("EXPONENT", nb.math("MULTIPLY", tfc, -0.95)))
            env = nb.math("DIVIDE", env, nb.math("ADD", 1.0, nb.math("MULTIPLY", front, 1.2)))
            wave = nb.math("COSINE", nb.math("MULTIPLY", nb.math("SUBTRACT", r, front), 45.0))
            ring = nb.math("MULTIPLY", nb.math("MULTIPLY", env, wave), 0.014 * (1 - 0.15 * i))
            h = nb.math("ADD", h, nb.math("MULTIPLY", nb.math("MULTIPLY", ring, live), on))
    bump = nb.n("ShaderNodeBump", Height=h, Distance=1.0, Strength=1.0)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=(1, 1, 1), Roughness=0.015, IOR=1.333,
                Transmission__Weight=1.0, Normal=bump)
    mirror = nb.n("ShaderNodeBsdfGlossy", Color=(1, 1, 1), Roughness=0.01, Normal=bump)
    mx = nb.n("ShaderNodeMixShader", Fac=mirror_k)
    nb.set(mx.inputs[1], bsdf.outputs[0]); nb.set(mx.inputs[2], mirror.outputs[0])
    vol = nb.n("ShaderNodeVolumeAbsorption", Color=absorb, Density=density) if volume else None
    nb.out(mx, volume=vol)
    return m


def mat_rubble_ground(name="SR_rubble_ground"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(1 / 2.0, "Object")
    A = pbr_layer(nb, "dry_ground_rocks", vec, 0.0)
    vec2, _ = nb.coords(1 / 1.4, "Object")
    B = pbr_layer(nb, "gravelly_sand", vec2, 0.0)
    up, geo = _up(nb)
    sandk = nb.math("MULTIPLY", nb.ramp(_noise(nb, tc.outputs["Object"], 0.35, 4).outputs[0], 0.42, 0.62), nb.ramp(up, 0.8, 0.97))
    col = nb.mix(sandk, nb.mix(0.45, A["col"], (0.86, 0.76, 0.62), "MULTIPLY"), nb.mix(0.6, B["col"], SAND_COL, "COLOR"))
    rough = nb.mixf(sandk, A.get("rough", 0.9), B.get("rough", 0.9))
    nor = nb.n("ShaderNodeMix", _data_type="VECTOR", Factor=sandk)
    nb.set(nor.inputs[4], A["nor"]); nb.set(nor.inputs[5], B["nor"])
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Normal=nor.outputs[1])
    h = nb.math("MULTIPLY", nb.math("SUBTRACT", nb.mixf(sandk, A.get("disp", 0.5), B.get("disp", 0.5)), 0.5), 0.05)
    nb.out(bsdf, nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0))
    return m


def mat_valley(name="SR_valley"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    vec, tc = nb.coords(1 / 24.0, "Object")
    G = pbr_layer(nb, "aerial_grass_rock", vec, 0.0)
    vec2, _ = nb.coords(1 / 6.0, "Object")
    R = pbr_layer(nb, "dry_ground_rocks", vec2, 0.2)
    pos = tc.outputs["Object"]
    n1 = nb.n("ShaderNodeTexNoise", Vector=pos, Scale=1 / 40.0, Detail=6, Roughness=0.6).outputs[0]
    n2 = nb.n("ShaderNodeTexNoise", Vector=pos, Scale=1 / 7.0, Detail=4).outputs[0]
    meadow = nb.mix(n1, (0.30, 0.44, 0.18), (0.52, 0.58, 0.27))
    meadow = nb.mix(nb.ramp(n2, 0.3, 0.7), meadow, nb.mix(0.5, meadow, (0.62, 0.6, 0.35)))
    col = nb.mix(0.55, G["col"], meadow, "COLOR")
    col = nb.mix(0.5, col, meadow)
    sep = nb.n("ShaderNodeSeparateXYZ", Vector=pos)
    sy = nb.math("SINE", nb.math("DIVIDE", sep.outputs[1], 190.0))
    rx = nb.math("ADD", sep.outputs[0], nb.math("ADD", nb.math("MULTIPLY", sy, 55.0), 20.0))
    bank = nb.math("EXPONENT", nb.math("MULTIPLY", nb.math("MULTIPLY", rx, rx), -1 / 900.0))
    col = nb.mix(nb.math("MULTIPLY", bank, 0.6), col, (0.16, 0.3, 0.1))
    up, geo = _up(nb)
    steep = nb.math("SUBTRACT", 1.0, nb.ramp(up, 0.55, 0.8))
    col = nb.mix(steep, col, nb.mix(0.4, R["col"], (0.8, 0.72, 0.6), "MULTIPLY"))
    rough = nb.mixf(steep, 0.9, R.get("rough", 0.9))
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=col, Roughness=rough, Normal=G.get("nor"))
    h = nb.math("MULTIPLY", nb.math("SUBTRACT", nb.mixf(steep, G.get("disp", 0.5), R.get("disp", 0.5)), 0.5), 0.4)
    nb.out(bsdf, nb.n("ShaderNodeDisplacement", Height=h, Midlevel=0.0, Scale=1.0))
    return m


def mat_river(name="SR_river"):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nb = NB(m)
    tc = nb.n("ShaderNodeTexCoord")
    n = nb.n("ShaderNodeTexNoise", Vector=tc.outputs["Object"], Scale=0.8, Detail=6)
    bump = nb.n("ShaderNodeBump", Height=n.outputs[0], Distance=0.02, Strength=0.25)
    bsdf = nb.n("ShaderNodeBsdfPrincipled", Base__Color=(0.04, 0.1, 0.1), Roughness=0.04, IOR=1.333, Normal=bump)
    nb.out(bsdf)
    return m


def set_touch(mat, xy):
    for n in mat.node_tree.nodes:
        if n.label in ("touch_x", "touch_y"):
            n.outputs[0].default_value = xy[0] if n.label == "touch_x" else xy[1]
