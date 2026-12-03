import math

import cv2
import numpy as np

FAR = 190.0
LW = np.array([.2126, .7152, .0722], np.float32)
REP, R101 = cv2.BORDER_REPLICATE, cv2.BORDER_REFLECT_101

K_CROSS = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], np.uint8)
K_DISC2 = np.array([[1 if not ((abs(i) == 2 and j != 0) or (abs(j) == 2 and i != 0)) else 0
                     for i in range(-2, 3)] for j in range(-2, 3)], np.uint8)


def pcg(v):
    s = v * np.uint32(747796405) + np.uint32(2891336453)
    w = ((s >> ((s >> np.uint32(28)) + np.uint32(4))) ^ s) * np.uint32(277803737)
    return (w >> np.uint32(22)) ^ w


def h21(x, y, seed):
    xu = np.asarray(x).astype(np.int64).astype(np.uint32)
    yu = np.asarray(y).astype(np.int64).astype(np.uint32)
    with np.errstate(over="ignore"):
        v = pcg(xu * np.uint32(1973) + pcg(yu * np.uint32(9277) + np.uint32(seed & 0xFFFFFFFF)))
    return (v >> np.uint32(8)).astype(np.float32) / np.float32(16777216.)


def _lattice(fn, x0, x1, y0, y1):
    xs = np.arange(x0, x1 + 1)
    ys = np.arange(y0, y1 + 1)
    X, Y = np.meshgrid(xs, ys)
    return fn(X, Y)


def _ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0., 1.)
    return t * t * (3. - 2. * t)


def q8(x):
    return np.round(np.clip(x, 0., 1.) * 255.) / 255.


def q16(x):
    return x.astype(np.float16).astype(np.float32)


def _block(x, n):
    h, w = x.shape[:2]
    h, w = h - h % n, w - w % n
    return x[:h, :w].reshape(h // n, n, w // n, n, *x.shape[2:]).mean(axis=(1, 3), dtype=np.float32)


def _up(x, w, h):
    return cv2.resize(x, (w, h), interpolation=cv2.INTER_LINEAR)


def _gauss_blur(x, sigma, exact):
    r = min(int(math.ceil(sigma * 3.)), 48)
    k = np.exp(-np.arange(-r, r + 1, dtype=np.float64) ** 2 / (2. * sigma * sigma))
    k = (k / k.sum()).astype(np.float32)
    t = cv2.sepFilter2D(x, cv2.CV_32F, k, np.ones(1, np.float32), borderType=R101)
    if exact:
        t = q16(t)
    t = cv2.sepFilter2D(t, cv2.CV_32F, np.ones(1, np.float32), k, borderType=R101)
    return q16(t) if exact else t


def _frag(h, w):
    return (np.arange(w, dtype=np.float32) + .5)[None, :], (np.arange(h, dtype=np.float32) + .5)[:, None]


def decode_t(d):
    return np.where(d >= .999, 1e4, np.exp(d * math.log(1. + FAR)) - 1.).astype(np.float32)


TEXTURE_DENSITY = (.15, .35)


def _texture_thin(ink, edges, texture):
    if texture <= 0.:
        return ink
    win = max(3, int(round(48 * ink.shape[0] / 2160.)) | 1)
    den = cv2.blur(edges.astype(np.float32), (win, win), borderType=REP)
    return ink * (1. - float(texture) * _ss(TEXTURE_DENSITY[0], TEXTURE_DENSITY[1], den))


def _nms(mag, angle, where):
    q = (np.round(angle / (np.pi / 4.)).astype(np.int32)) % 4
    p = np.pad(mag, 1, mode="edge")
    H, W = mag.shape
    sh = lambda dy, dx: p[1 + dy:1 + dy + H, 1 + dx:1 + dx + W]
    keep = np.zeros(mag.shape, bool)
    for k, (dy, dx) in enumerate(((0, 1), (1, 1), (1, 0), (1, -1))):
        m = q == k
        keep |= m & (mag >= sh(dy, dx)) & (mag >= sh(-dy, -dx))
    return keep | ~where


def contours(D, N, FIG, vp, exact=False, native=False, thin=None, texture=0.):
    D = D.astype(np.float32)
    gx = cv2.Sobel(D, cv2.CV_32F, 1, 0, ksize=3, borderType=REP)
    gy = cv2.Sobel(D, cv2.CV_32F, 0, 1, ksize=3, borderType=REP)
    gm = np.sqrt(gx * gx + gy * gy)
    sil = gm / (D + .02) > (.18 if native else .09)
    if thin is not None:
        sil &= _nms(gm, np.arctan2(gy, gx), thin)
    ng = np.zeros_like(D)
    if thin is not None:
        jxx, jyy, jxy = np.zeros_like(D), np.zeros_like(D), np.zeros_like(D)
    for c in range(3):
        n = np.ascontiguousarray(N[..., c], np.float32)
        a = cv2.Sobel(n, cv2.CV_32F, 1, 0, ksize=3, borderType=REP)
        b = cv2.Sobel(n, cv2.CV_32F, 0, 1, ksize=3, borderType=REP)
        ng += a * a + b * b
        if thin is not None:
            jxx += a * a; jyy += b * b; jxy += a * b
    crease = (np.sqrt(ng) > (2.2 if native else 1.1)) & ~sil
    if thin is not None:
        crease &= _nms(ng, .5 * np.arctan2(2. * jxy, jxx - jyy), thin)
    fig = (FIG > .5).astype(np.uint8)
    dmin = cv2.erode(D, K_CROSS if native else K_DISC2, borderType=REP)
    if exact:
        hi = np.floor(dmin * 255.) / 255.
        dmin = hi + q8(dmin * 255. - np.floor(dmin * 255.)) / 255.
    t = decode_t(dmin)
    bands = [t < 10., (t >= 10.) & (t < 40.), (t >= 40.) & (t < 80.), t >= 80.]
    ink = np.zeros(D.shape, np.float32)
    if native:
        near = sil & (D <= .5 * (cv2.erode(D, None, borderType=REP) + cv2.dilate(D, None, borderType=REP)))
        fdil = cv2.dilate(fig, K_CROSS, borderType=REP)
        cr = crease & (fig == 0) & (fdil == 0)
        spec = [(cv2.dilate(near.astype(np.uint8), K_CROSS, borderType=REP), cr, 1.),
                (sil.astype(np.uint8), cr, .6), (near.astype(np.uint8), cr, .54), (near.astype(np.uint8), None, .4)]
        for b, (s, c, a) in zip(bands, spec):
            np.maximum(ink, (s & b) * np.float32(a), out=ink)
            if c is not None:
                np.maximum(ink, (c & b) * np.float32(a * .85), out=ink)
        ink = _texture_thin(ink, sil | cr, texture)
        fero = cv2.erode(fig, K_CROSS, borderType=REP)
        np.maximum(ink, (fig - fero).astype(np.float32) + .5 * (fdil - fig).astype(np.float32), out=ink)
    else:
        fdil = cv2.dilate(fig, K_CROSS, borderType=REP)
        fero = cv2.erode(fig, K_DISC2, borderType=REP)
        spec = [(K_DISC2, K_CROSS, 1.), (K_CROSS, None, 1.), (None, None, .9), (None, "none", .4)]
        cr = crease & (fdil == 0)
        for b, (ks, kc, a) in zip(bands, spec):
            s = (sil & b).astype(np.uint8)
            if ks is not None:
                s = cv2.dilate(s, ks, borderType=REP)
            np.maximum(ink, s * np.float32(a), out=ink)
            if isinstance(kc, str):
                continue
            c = (cr & b).astype(np.uint8)
            if kc is not None:
                c = cv2.dilate(c, kc, borderType=REP)
            np.maximum(ink, c * np.float32(a * .85), out=ink)
        ink = _texture_thin(ink, sil | cr, texture)
        np.maximum(ink, np.clip(fdil.astype(np.float32) - fero, 0., 1.), out=ink)
    if vp is not None:
        H, W = D.shape
        fx, fy = _frag(H, W)
        r = np.sqrt((fx - vp[0]) ** 2 + (fy - vp[1]) ** 2) / H
        ink *= np.clip((r - .13) / .02, 0., 1.)
    if exact:
        ink = q8(ink)
    return ink, fig.astype(np.float32)


_PAL = np.array([[.22, .52, .55], [.86, .60, .28], [.42, .56, .29], [.76, .43, .43], [.44, .60, .78]], np.float32)


def _at_lum(c, l):
    return c * (l / np.maximum(c @ LW, 1e-3))[..., None]


def arc_colour(l, chroma, arc):
    if float(arc.max()) <= 0.:
        return np.repeat(l[..., None], 3, axis=2)
    l3 = l[..., None]
    lo, mid, hi = np.array([.10, .072, .05], np.float32), np.array([.80, .55, .28], np.float32), \
        np.array([.98, .93, .84], np.float32)
    a = _ss(0., .62, l)[..., None]
    duo = (lo + (mid - lo) * a)
    duo = duo + (hi - duo) * _ss(.5, 1., l)[..., None]
    duo = np.clip(_at_lum(duo, l), 0., 1.)
    cd = chroma - (chroma @ LW)[..., None]
    sat = np.sqrt((cd * cd).sum(-1))
    pd = _PAL - (_PAL @ LW)[:, None]
    pdn = np.linalg.norm(pd, axis=1)
    cos = (cd @ pd.T) / np.maximum(sat[..., None] * pdn, 1e-4)
    w = np.exp(8. * cos)
    inks = _PAL / (_PAL @ LW)[:, None].clip(1e-3)
    ink = (w @ inks) / w.sum(-1, keepdims=True)
    pal = duo + (np.clip(ink * l3, 0., 1.) - duo) * _ss(.04, .2, sat)[..., None]
    full = np.clip(l3 * (1. + (chroma - 1.) * 1.1), 0., 1.)
    col = l3 + (duo - l3) * _ss(0., .25, arc)[..., None]
    col = col + (pal - col) * _ss(.25, .55, arc)[..., None]
    return col + (full - col) * _ss(.55, .85, arc)[..., None]


def grain_at(H, W, frame):
    seed = (int(frame // 2) * 7919 + 1977) & 0xFFFFFFFF
    gx = np.arange(W, dtype=np.float32) * .5 - .25
    gy = np.arange(H, dtype=np.float32) * .5 - .25
    ix, iy = np.floor(gx).astype(np.int64), np.floor(gy).astype(np.int64)
    fx, fy = gx - ix, gy - iy
    fx, fy = fx * fx * (3. - 2. * fx), fy * fy * (3. - 2. * fy)
    x0, y0 = int(ix.min()), int(iy.min())

    def nval(X, Y):
        return (h21(X, Y, seed) + h21(X, Y, seed + 1) + h21(X, Y, seed + 2) + h21(X, Y, seed + 3) - 2.) * 1.732
    T = _lattice(nval, x0, int(ix.max()) + 1, y0, int(iy.max()) + 1)
    cx, cy = ix - x0, iy - y0
    n00 = T[cy[:, None], cx[None, :]]
    n10 = T[cy[:, None], cx[None, :] + 1]
    n01 = T[cy[:, None] + 1, cx[None, :]]
    n11 = T[cy[:, None] + 1, cx[None, :] + 1]
    fx, fy = fx[None, :], fy[:, None]
    a = (n00 * (1 - fx) + n10 * fx) * (1 - fy) + (n01 * (1 - fx) + n11 * fx) * fy
    return (a * 1.55).astype(np.float32)


def lut(x, table):
    f = np.clip(x, 0., 1.) * 255.
    i = np.floor(f).astype(np.int32)
    j = np.minimum(i + 1, 255)
    t = np.asarray(table, np.float32)
    return t[i] + (t[j] - t[i]) * (f - i)


PAPER_T = np.array([.949, .753, .502], np.float32)
GLOW = np.array([.941, .565, .173], np.float32)
SPECK = np.array([1., .710, .278], np.float32)
CORE = np.array([1., .957, .878], np.float32)
HOT = np.array([1., .784, .157], np.float32)


def porcelain(fp):
    h = float(fp.get("h", 0.))
    t = min(max((h - .3) / .55, 0.), 1.)
    return 1. - t * t * (3. - 2. * t)


def _mix(a, b, t):
    return a + (b - a) * t


COC_SIGMA = .25
_LEVELS = (0., .5, 1., 2., 4., 8., 16., 32., 64.)


def coc_sigma(z_m, cam, W, H):
    f = float(cam["lens_mm"])
    n = max(float(cam["fstop"]), .1)
    S = max(float(cam["focus_m"]) * 1000., f * 1.001)
    fit = cam.get("sensor_fit", "AUTO")
    vertical = fit == "VERTICAL" or (fit == "AUTO" and H > W)
    sensor = float(cam["sensor_h_mm"] if fit == "VERTICAL" else cam["sensor_w_mm"])
    px_per_mm = (H if vertical else W) / sensor
    s = np.where(z_m >= 1e6, np.inf, np.maximum(z_m, 1e-3) * 1000.).astype(np.float64)
    with np.errstate(invalid="ignore"):
        rel = np.where(np.isinf(s), 1., np.abs(s - S) / s)
    c = (f * f / (n * (S - f))) * rel * px_per_mm
    sig = np.minimum(c * COC_SIGMA, _LEVELS[-1]).astype(np.float32)
    fg = np.where(s < S, sig, 0.).astype(np.float32)
    out = sig.copy()
    for L in _LEVELS[2:]:
        m = (fg >= L).astype(np.uint8)
        if not m.any():
            break
        d = _down_factor(L, H, W)
        ms = cv2.resize(m, (W // d, H // d), interpolation=cv2.INTER_AREA) if d > 1 else m
        r = max(1, int(round(2. * L / d)))
        ms = cv2.dilate(ms, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        if d > 1:
            ms = cv2.resize(ms, (W, H), interpolation=cv2.INTER_NEAREST)
        np.maximum(out, ms.astype(np.float32) * L, out=out)
    return out


def _down_factor(sigma, H, W):
    d = 1
    while sigma / d >= 4. and min(H, W) / (2 * d) >= 64:
        d *= 2
    return d


def _blur_level(x, sigma):
    if sigma <= 0.:
        return x
    H, W = x.shape[:2]
    d = _down_factor(sigma, H, W)
    xs = cv2.resize(x, (W // d, H // d), interpolation=cv2.INTER_AREA) if d > 1 else x
    xs = cv2.GaussianBlur(xs, (0, 0), sigma / d, borderType=REP)
    return cv2.resize(xs, (W, H), interpolation=cv2.INTER_LINEAR) if d > 1 else xs


def defocus(x, sig):
    smax = float(sig.max())
    if smax < .25:
        return x
    n = next((i for i, L in enumerate(_LEVELS) if L >= smax), len(_LEVELS) - 1) + 1
    lv = np.asarray(_LEVELS[:n], np.float32)
    pos = np.interp(sig, lv, np.arange(n, dtype=np.float32)).astype(np.float32)
    x = np.ascontiguousarray(x, np.float32)
    out = np.zeros_like(x)
    for i in range(n):
        w = np.clip(1. - np.abs(pos - i), 0., 1.)
        if not w.any():
            continue
        b = _blur_level(x, float(lv[i]))
        out += b * (w[..., None] if x.ndim == 3 else w)
    return out


def soft_figure(FIG, k):
    G = cv2.GaussianBlur(np.clip(FIG, 0., 1.).astype(np.float32), (0, 0), 2. * k, borderType=REP)
    F = ((G > .03) & (G < .97)).astype(np.float32)
    if not F.any():
        return np.zeros_like(F)
    m = (G > .5).astype(np.uint8)
    B = (m - cv2.erode(m, K_CROSS, borderType=REP)).astype(np.float32)
    s = 12. * k
    width = cv2.GaussianBlur(F, (0, 0), s, borderType=REP) / np.maximum(cv2.GaussianBlur(B, (0, 0), s, borderType=REP), .02 / s)
    return _ss(13. * k, 24. * k, width).astype(np.float32)


def finish_passes(E, D, N, FIG, A, frame, shot, fp, exact=False, ss=2, dof=None, dof_in_data=False):
    SH, SW = D.shape
    OH, OW = SH // ss, SW // ss
    k = SH / 2160.
    vps = vpo = None
    if shot.get("vp"):
        vx, vy = shot["vp"]
        vps, vpo = (vx * SW, (1 - vy) * SH), (vx * OW, (1 - vy) * OH)
    tex = float(shot.get("display", {}).get("ink_texture", 0.))
    ink, fig = contours(D, N, FIG, vps, exact, native=ss == 1, texture=tex)
    if dof is not None and dof_in_data and float(dof.max()) > .5:
        wt = _ss(.5, 2., dof).astype(np.float32)
        thin = wt > 0.
        half = (dof * .5).astype(np.float32)
        Ds = np.where(thin, defocus(D, half), D).astype(np.float32)
        Ns = np.where(thin[..., None], defocus(N, half), N).astype(np.float32)
        ink_t, _ = contours(Ds, Ns, FIG, vps, exact, native=ss == 1, thin=thin, texture=tex)
        ink = ink + (ink_t - ink) * wt
    if dof is not None:
        ink, fig = defocus(ink, dof), defocus(fig, dof)
        E = E.copy()
        E[..., 3] = defocus(E[..., 3], dof)
        if A is not None:
            A = defocus(A, dof)
    if dof_in_data:
        sf = soft_figure(FIG, k)
        if sf.any():
            ink = ink * (1. - sf)
            fig = fig + (np.clip(FIG, 0., 1.).astype(np.float32) - fig) * sf
    if shot.get("kind") == "lines":
        return _lines(E, ink, frame, vps, vpo, k, exact, ss)
    sto = q16 if exact else (lambda x: x)
    br = sto(_block(np.maximum(E[..., 0] * (1. - .92 * ink) - .985, 0.) * 4., 8))
    g4, g16 = _gauss_blur(br, 4. * k, exact), _gauss_blur(br, 16. * k, exact)
    w0, w1 = (.66833, .16583) if ss == 2 else (1., 0.)
    kk = np.array([w1, w0, w1], np.float32)
    ink3 = cv2.sepFilter2D(ink, cv2.CV_32F, kk, kk, borderType=REP)
    L = E[..., :3] @ LW
    chroma = np.where((L > 1e-4)[..., None], E[..., :3] / np.maximum(L, 1e-4)[..., None], 1.).astype(np.float32)
    img = L * (1. - .4 * ink3 * float(fp["ink_k"]))
    img = np.clip(.5 + (img - .5) * 1.12, 0., 1.)
    glow = .6 * _up(g4, SW, SH) + .4 * _up(g16, SW, SH)
    comp = np.empty((SH, SW, 4), np.float32)
    comp[..., :3] = chroma * img[..., None] + 1.6 * float(shot.get("display", {}).get("halo_k", 1.)) * glow[..., None]
    comp[..., 3] = np.clip(1. - E[..., 3], 0., 1.)
    comp = sto(comp)
    del glow, chroma, img, ink3, L
    colour = bool(fp["color_on"])
    lv = float(fp["speck_level"])
    if colour:
        s = max(.6, 4.5 * k * float(fp["speck_size"]))
        aglow = _gauss_blur(sto(_block(np.ascontiguousarray(A[..., 0]), 8)), s, exact)
    c4 = _block(comp, ss)
    rgb = c4[..., :3]
    arc = np.maximum(float(fp["arc"]), c4[..., 3])
    lum = rgb @ LW
    chroma = np.where((lum > 1e-4)[..., None], rgb / np.maximum(lum, 1e-4)[..., None], 1.).astype(np.float32)
    img = np.clip(lum, 0., 1.)
    fx, fy = _frag(OH, OW)
    if vpo is not None:
        r = np.sqrt((fx - vpo[0]) ** 2 + (fy - vpo[1]) ** 2) / OH
        img = img + (1. - img) * (np.exp(-np.maximum(r - .08, 0.) / .07) * .45)
    if ss == 2:
        ws = np.exp(-((np.arange(-2, 4) - .5) * .5) ** 2 / (2. * .49)).astype(np.float32)
        kf = np.outer(ws, ws)
        figo = cv2.filter2D(fig, cv2.CV_32F, kf / kf.sum(), anchor=(2, 2), borderType=REP)[::2, ::2]
    else:
        figo = cv2.GaussianBlur(fig, (5, 5), .7, borderType=REP)
    fw = float(shot.get("display", {}).get("fig_white", .87))
    if shot.get("display", {}).get("fig_curve"):
        figo = figo * porcelain(fp)
        fa = float(fp["arc"])
        chroma = chroma + (1. - chroma) * (figo * (1. - _ss(fa + .05, fa + .25, c4[..., 3])))[..., None]
    lc = fp["local_contrast"] if "local_contrast" in fp else shot.get("display", {}).get("local_contrast")
    if lc:
        a_lc, s_lc = float(lc[0]), float(lc[1]) * OH / 1080.
        q = 4
        small = cv2.resize(img, (OW // q, OH // q), interpolation=cv2.INTER_AREA)
        mean = cv2.bilateralFilter(small.astype(np.float32), -1, .12, s_lc / q)
        mean = cv2.resize(mean, (OW, OH), interpolation=cv2.INTER_LINEAR)
        img = np.clip(img - a_lc * np.maximum(mean - img, 0.) * (1. - figo), 0., 1.)
    img = (1. - figo) * lut(img, shot["tone_lut"]) + figo * img * fw
    gk = float(shot.get("grain_k", 2.2))
    g = grain_at(OH, OW, frame)
    amp = np.where(img > .5, 5. / 244., 3. / 60.) * gk
    img = img * (1. + np.clip(g * amp, -.06 * gk, .06 * gk))
    img = 8. / 255. + np.clip(img, 0., 1.) * (1. - 8. / 255.)
    o = np.floor(np.clip(img, 0., 1.) * 255. + .5) / 255.
    col = arc_colour(o.astype(np.float32), chroma, arc)
    if colour:
        a = _block(A, ss)
        ar, ag, ab, aa = (a[..., i] for i in range(4))
        spill = (np.clip(ag, 0., 1.) * _ss(.35, .6, col[..., 0]))[..., None]
        col = np.where(spill > 0., col * (1. - spill) + PAPER_T * spill * col / .949, col)
        gl = np.clip(_up(aglow, OW, OH) * 60. * float(fp["speck_glow"]), 0., 1.2) * lv
        col = col + np.where(gl > .002, gl, 0.)[..., None] * .5 * GLOW
        line = int(fp["line_mode"]) == 1
        if not line:
            col = col + np.where(aa > .002, np.clip(aa, 0., 1.), 0.)[..., None] * .1 * GLOW * lv
        b = np.clip(ab, 0., 1.)[..., None]
        on = (ab > .002)[..., None]
        if line:
            col = np.where(on, _mix(col, _mix(SPECK, HOT, np.clip(aa, 0., 1.)[..., None]), b), col)
        else:
            col = np.where(on, _mix(col, SPECK, b * .6), col)
        cov = np.clip(ar, 0., 1.) * min(lv, 1.)
        col = _mix(col, SPECK, _ss(.2, .5, cov)[..., None])
        col = _mix(col, CORE, _ss(.7, .95, cov)[..., None])
    return np.clip(col, 0., 1.)


def _lines(E, ink, frame, vps, vpo, k, exact, ss=2):
    sto = q16 if exact else (lambda x: x)
    SH, SW = ink.shape
    OH, OW = SH // ss, SW // ss
    fx, fy = _frag(SH, SW)
    dx, dy = (fx - vps[0]) / SW, (fy - vps[1]) / SH
    r = np.sqrt(dx * dx + dy * dy) / math.hypot(.5, .52)
    qx, qy = fx / SH, fy / SH
    n = np.zeros((SH, SW), np.float32)
    for w, sc in ((.55, 9.), (.3, 23.), (.15, 61.)):
        X, Y = (qx * sc).astype(np.float32), (qy * sc).astype(np.float32)
        ix, iy = np.floor(X).astype(np.int64), np.floor(Y).astype(np.int64)
        f1, f2 = X - ix, Y - iy
        f1, f2 = f1 * f1 * (3. - 2. * f1), f2 * f2 * (3. - 2. * f2)
        T = _lattice(lambda a, b: h21(a, b, 5), 0, int(ix.max()) + 1, 0, int(iy.max()) + 1)
        c00, c10 = T[iy, ix], T[iy, ix + 1]
        c01, c11 = T[iy + 1, ix], T[iy + 1, ix + 1]
        n += w * ((c00 + (c10 - c00) * f1) + ((c01 + (c11 - c01) * f1) - (c00 + (c10 - c00) * f1)) * f2)
    x = min(max((frame - 18.) / (91. - 18.), 0.), 1.)
    prog = x * x * (3. - 2. * x)
    front = r + .26 * (n - .5) - (1. - 1.12 * prog)
    reveal = _ss(0., .05, front)
    edge = np.exp(-front * front / .0006) * (front >= 0.)
    level = .74 + .26 * math.exp(-(frame % 12) / 1.8)
    ls = np.empty((SH, SW, 2), np.float32)
    ls[..., 0] = ink * (reveal * level + .35 * edge)
    ls[..., 1] = _ss(80., 95., float(frame)) * .42 * E[..., 0]
    ls = sto(ls)
    ld = sto(_block(np.ascontiguousarray(ls[..., 0]), 8))
    g4, g16 = _gauss_blur(ld, 4. * k, exact), _gauss_blur(ld, 16. * k, exact)
    s = _block(ls, ss)
    v = 8. / 255. + s[..., 1] + s[..., 0] * (214. / 255.)
    v = v + .6 * (.6 * _up(g4, OW, OH) + .4 * _up(g16, OW, OH))
    g = min(max(frame / 95., 0.), 1.)
    rad = (.0025 + (.08 - .0025) * g ** 3) * OH
    pulse = .55 + .45 * math.exp(-(frame % 12) / 2.2)
    ox, oy = _frag(OH, OW)
    dist = np.sqrt((ox - vpo[0]) ** 2 + (oy - vpo[1]) ** 2)
    disc = np.clip(rad + 1. - dist, 0., 1.) * (pulse + (1. - pulse) * g * g)
    halo = np.exp(-np.maximum(dist - rad, 0.) / (OH * (.012 + (.09 - .012) * g))) * (.25 + .5 * g * g) * pulse
    v = np.maximum(v, disc) + (1. - v) * halo
    seed = (int(frame) * 7919 + 77) & 0xFFFFFFFF
    cx = (np.arange(OW) // 2)[None, :]
    cy = (np.arange(OH) // 2)[:, None]
    T = _lattice(lambda a, b: h21(a, b, seed) + h21(a, b, seed + 1) + h21(a, b, seed + 2), 0, OW // 2, 0, OH // 2)
    nn = (T[cy, cx] - 1.5) * 2.
    v = v + nn * (2.2 + 6. * v) / 255.
    v = np.clip(v, 8. / 255., 1.)
    return np.repeat(v[..., None], 3, axis=2).astype(np.float32)
