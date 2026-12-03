import argparse, json, os, subprocess, sys, zlib
import numpy as np
import scipy.io.wavfile as wf
import scipy.signal as ss

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'sfx', 'src')
SR, FS = 48000, 2000

ap = argparse.ArgumentParser()
ap.add_argument('--score', default='both', choices=['both', 'lullaby', 'instrumental'])
ap.add_argument('--no-stems', action='store_true')
A = ap.parse_args()

if __name__ == '__main__':
    subprocess.run([sys.executable, os.path.join(HERE, 'sfx', 'spot.py')], check=True)
CUES = json.load(open(os.path.join(HERE, 'sfx-cues.json')))
N = 5472 * FS

def db(x): return 10 ** (x / 20)


def read_wav(path):
    sr, x = wf.read(path)
    if x.dtype == np.int16: x = x.astype(np.float32) / 32768
    elif x.dtype == np.int32: x = x.astype(np.float32) / 2 ** 31
    else: x = x.astype(np.float32)
    if x.ndim == 1: x = np.stack([x, x], 1)
    assert sr == SR, (path, sr)
    return x


_cache = {}


def src(name):
    if name not in _cache:
        for d in ('gen', 'v2'):
            p = os.path.join(SRC, d, name + '.wav')
            if os.path.exists(p):
                x = read_wav(p); x -= x.mean(0); _cache[name] = x; break
        else: raise FileNotFoundError(name)
    return _cache[name]


def env_db(m, hop=SR // 200):
    n = len(m) // hop
    return 20 * np.log10(np.sqrt((m[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9), hop


def onsets(x, rise=9.0, gap=0.12, floor=-36):
    m = np.abs(x).max(1)
    e, hop = env_db(m)
    top = e.max()
    out = [0] if e[:3].max() > top - 20 else []
    for i in range(2, len(e)):
        if e[i] - e[i - 2] > rise and e[i] > top + floor and (not out or (i * hop - out[-1]) > gap * SR):
            j = (i - 2) * hop
            seg = m[j:j + 3 * hop]
            k = j + int(np.argmax(seg > 0.3 * seg.max())) if seg.size else j
            out.append(max(0, k - int(.003 * SR)))
    return out


_slices = {}


def slices(name, maxlen=0.45):
    if name not in _slices:
        x = src(name); on = onsets(x)
        out = []
        for i, a in enumerate(on):
            b = on[i + 1] - int(.008 * SR) if i + 1 < len(on) else len(x)
            b = min(b, a + int(maxlen * SR))
            s = x[a:b].copy()
            if len(s) < int(.04 * SR): continue
            s = fade(s, 0.0015, min(0.04, len(s) / SR / 3))
            pk = np.abs(s).max()
            if pk < db(-30) * np.abs(x).max(): continue
            out.append(s / pk * db(-1))
        assert out, name
        _slices[name] = out
    return _slices[name]


KITS = {
    'metal': [('steps-metal', 0)], 'shards': [('steps-shards', 0)], 'dust': [('steps-dust', 0)],
    'mud': [('steps-dust', 0), ('steps-rubble', -9)], 'sand': [('steps-sand', 0)], 'stone': [('steps-stone', 0)],
    'gravel': [('steps-rubble', 0)], 'grass': [('steps-grass', 0)], 'run': [('run-grass', 0)],
    'wetsand': [('steps-wetsand', 0)],
    'slowrun': [('run-grass', 0), ('steps-grass', -4), ('land-thud', -15)],
}
KIT_RATE = {'slowrun': 0.5}
KIT_LP = {'slowrun': 2600}
SEGMENTS = {'grass-brush': ('run-grass', 1500)}
SYNC_PEAK = {'kneel', 'sit-grass', 'sit-sand', 'bark-touch', 'bird-land', 'lie-grass', 'grip', 'wings-takeoff',
             'crack-touch', 'water-touch', 'splash', 'land-thud', 'stones-river', 'palm-stone', 'speck-flare',
             'wings-flap', 'trap-shut', 'drip', 'speck'}
_rr = {}


def rr(name, n, seed):
    k = _rr.get(name, -1)
    j = (k + 1 + seed % max(1, n - 1)) % n if n > 1 else 0
    if j == k: j = (j + 1) % n
    _rr[name] = j
    return j


def fade(x, a, b):
    x = x.copy(); na, nb = int(a * SR), int(b * SR)
    if na: x[:na] *= np.linspace(0, 1, na)[:, None] ** 2
    if nb: x[-nb:] *= np.linspace(1, 0, nb)[:, None] ** 2
    return x


def filt(x, kind, hz, order=2):
    return ss.sosfilt(ss.butter(order, hz, kind, fs=SR, output='sos'), x, axis=0).astype(np.float32)


def rate(x, r):
    if abs(r - 1) < 1e-3: return x
    t = np.arange(0, len(x) - 1, r)
    return np.stack([np.interp(t, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1).astype(np.float32)


def pan(x, p):
    if not p: return x
    a = (p + 1) * np.pi / 4
    return x * np.array([np.cos(a), np.sin(a)], np.float32) * np.float32(np.sqrt(2))


def ir(rt60, pre=0.01, bright=6000, dark=None, metal=False, seed=1):
    rng = np.random.default_rng(seed)
    n = int(SR * min(rt60 * 1.1, 5.0))
    t = np.arange(n) / SR
    e = np.exp(-6.91 * t / rt60)
    x = rng.standard_normal((n, 2)).astype(np.float32) * e[:, None]
    x = filt(x, 'low', bright)
    if dark: x = filt(x, 'low', dark)
    if metal:
        for f0, a in ((97, .5), (211, .35), (389, .25), (743, .15)):
            x += (a * np.sin(2 * np.pi * f0 * t) * np.exp(-6.91 * t / (rt60 * 1.2)))[:, None] * \
                 rng.standard_normal((1, 2)) * .02
    x = filt(x, 'high', 120)
    x = np.concatenate([np.zeros((int(pre * SR), 2), np.float32), x])
    return (x / np.sqrt((x ** 2).sum(0))).astype(np.float32)


SPACES = {
    'hall': dict(rt60=3.4, wet=.42, pre=.03, bright=5000),
    'station': dict(rt60=2.2, wet=.30, pre=.02, bright=6000),
    'shaft': dict(rt60=4.2, wet=.48, pre=.04, bright=3500, metal=True),
    'pit': dict(rt60=1.5, wet=.30, pre=.015, bright=3000),
    'plain': dict(rt60=0.6, wet=.07, pre=.05, bright=4000),
    'ruins': dict(rt60=1.2, wet=.20, pre=.02, bright=5000),
    'valley': dict(rt60=0.7, wet=.06, pre=.06, bright=4000),
    'meadow': dict(rt60=0.35, wet=.05, pre=.01, bright=5000),
    'stream': dict(rt60=0.5, wet=.08, pre=.02, bright=6000),
    'night': dict(rt60=0.8, wet=.08, pre=.04, bright=3500),
    'sea': dict(rt60=0.6, wet=.06, pre=.05, bright=5000),
}


def default_space(old):
    for end, s in ((192, 'hall'), (528, 'station'), (600, 'shaft'), (816, 'pit'), (960, 'shaft'), (1008, 'pit'),
                   (1920, 'plain'), (2688, 'ruins'), (2976, 'valley'), (3792, 'meadow'), (3936, 'stream'),
                   (4320, 'meadow'), (4608, 'night'), (10 ** 6, 'sea')):
        if old < end: return s


def synth(kind, dur, seed):
    rng = np.random.default_rng(seed)
    n = int(dur * SR); t = np.arange(n) / SR
    if kind == 'flash-thump':
        n = int(.35 * SR); t = np.arange(n) / SR
        f = 70 * np.exp(-t * 6) + 38
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)
        x[:96] += rng.standard_normal(96) * np.linspace(.6, 0, 96)
        x = np.stack([x, x], 1)
    elif kind == 'static':
        x = np.zeros(n)
        k = rng.integers(0, n, max(3, int(dur * 90)))
        x[k] = rng.uniform(-1, 1, len(k))
        x = ss.sosfilt(ss.butter(2, [1800, 7000], 'band', fs=SR, output='sos'), x)
        x *= np.minimum(1, (n - np.arange(n)) / (.02 * SR))
        x = np.stack([x, np.roll(x, 37)], 1)
    elif kind == 'crack-pulse':
        n = int(.55 * SR); t = np.arange(n) / SR
        e = (1 - np.exp(-t / .025)) * np.exp(-t / .16)
        x = (np.sin(2 * np.pi * 138.6 * t) + .5 * np.sin(2 * np.pi * 277.2 * t) + .25 * np.sin(2 * np.pi * 554.4 * t)
             + .12 * np.sin(2 * np.pi * 2217.5 * t) * np.exp(-t / .05)) * e
        sh = ss.sosfilt(ss.butter(2, [3000, 6000], 'band', fs=SR, output='sos'), rng.standard_normal(n)) * e * .15
        x = np.stack([x + sh, x - sh], 1)
    elif kind == 'line-hum':
        e = np.ones(n)
        x = (np.sin(2 * np.pi * 69.3 * t) + .6 * np.sin(2 * np.pi * 138.6 * t + 1) + .2 * np.sin(2 * np.pi * 207.9 * t))
        x *= 1 + .15 * np.sin(2 * np.pi * .7 * t)
        x = np.stack([x, x], 1)
    elif kind == 'air-rush':
        w = rng.standard_normal((n, 2))
        x = np.zeros_like(w)
        for i, (a, b) in enumerate(((0, n // 3), (n // 3, 2 * n // 3), (2 * n // 3, n))):
            lp = (600, 1400, 3200)[i]
            seg = ss.sosfilt(ss.butter(2, lp, 'low', fs=SR, output='sos'), w, axis=0)
            x[a:b] = seg[a:b]
        x = filt(x.astype(np.float32), 'low', 2500)
        x *= (np.linspace(.25, 1, n) ** 1.6)[:, None]
    elif kind == 'settle':
        x = np.zeros((n, 2), np.float32)
        sl = slices('clinks', .25) + slices('shards-settle', .3)
        p = int(rng.uniform(.3, 1.2) * SR)
        while p < n:
            s = sl[rng.integers(len(sl))] * db(rng.uniform(-14, 0))
            s = pan(rate(s, rng.uniform(.8, 1.3)), rng.uniform(-.7, .7))
            m = min(len(s), n - p); x[p:p + m] += s[:m]
            p += int(rng.uniform(.6, 2.2) * SR)
        return x
    else: raise ValueError(kind)
    x = np.asarray(x, np.float32)
    return x / (np.abs(x).max() + 1e-9) * db(-1)


LAYERS = ('amb', 'foley', 'fx', 'transition')


def loop_to(x, n, seed, xf=0.5):
    rng = np.random.default_rng(seed)
    nx = int(xf * SR)
    if len(x) >= n + 1:
        a = rng.integers(0, len(x) - n) if len(x) > n else 0
        return x[a:a + n].copy()
    out = np.zeros((n, 2), np.float32); p = 0
    ramp = np.linspace(0, 1, nx, dtype=np.float32)[:, None]
    while p < n:
        a = int(rng.integers(0, max(1, len(x) // 3)))
        s = x[a:].copy()
        if p: s[:nx] *= ramp; out[p:p + nx] *= 1 - ramp[:max(0, min(nx, n - p))]
        m = min(len(s), n - p); out[p:p + m] += s[:m]
        p += len(s) - nx
    return out


def render_event(e, seed):
    s = e['sound']; layer = e['layer']
    if s.startswith('step:'):
        kname = s[5:]; kit = KITS[kname]
        x = None
        for k, (name, g) in enumerate(kit):
            sl = slices(name)
            y = sl[rr(name, len(sl), seed + k)] * db(g)
            y = rate(y, KIT_RATE.get(kname, 1) * (1 + ((seed % 7) - 3) * .012))
            x = y if x is None else (np.pad(x, ((0, max(0, len(y) - len(x))), (0, 0))) +
                                     np.pad(y, ((0, max(0, len(x) - len(y))), (0, 0))))
        if e.get('porc') is not None:
            hs = slices('porcelain-step', .2)
            h = filt(rate(hs[seed % len(hs)], 1.05 + (seed % 5) * .04), 'high', 900) * db(e['porc'] + 2)
            x = np.pad(x, ((0, max(0, len(h) - len(x))), (0, 0)))
            x[:len(h)] += h
        if kname in KIT_LP: x = filt(x, 'low', KIT_LP[kname])
        return x
    if s.startswith('synth:'):
        d = e.get('dur') or ((e['to'] - e['frame']) / 24 if 'to' in e else 1.0)
        return synth(s[6:], d, seed)
    if s in SEGMENTS:
        name, hp = SEGMENTS[s]
        x = src(name); d = int((e.get('dur') or 1.0) * SR)
        a = np.random.default_rng(seed).integers(0, max(1, len(x) - d))
        return filt(x[a:a + d], 'high', hp) / (np.abs(x).max() + 1e-9) * db(-1)
    rev = s.startswith('rev:') or e.get('rev')
    name = s[4:] if s.startswith('rev:') else s
    x = src(name)
    if 'to' in e:
        n = int((e['to'] - e['frame']) * FS)
        x = loop_to(x, n, seed)
        idx, L = short_term(x, .4, .05)
        med = np.median(L[L > -90])
        over = np.clip(L - (med + e.get('level_db', 5.0)), 0, None)
        from scipy.ndimage import maximum_filter1d
        over = np.convolve(maximum_filter1d(over, 7), np.ones(7) / 7, 'same')
        return x * db(-np.interp(np.arange(n), idx, over) - 20 - med)[:, None].astype(np.float32)
    if 'slice' in e:
        sl = slices(name); x = sl[e['slice'] % len(sl)]
    else:
        m = np.abs(x).max(1)
        a = max(0, int(np.argmax(m > .03 * m.max())) - int(.002 * SR))
        if name in SYNC_PEAK:
            h = int(np.argmax(m > .5 * m.max()))
            a = max(a, h - int(.15 * SR))
            e['_pre'] = h - a
        x = x[a:] / (m.max() + 1e-9) * db(-1)
    if rev:
        sp = e.get('space')
        if sp:
            w = room(x, sp, tail=True) * 1.2
            w[:len(x)] += x
            x = w
        x = x[::-1].copy()
    return x


_irs = {}


def room(x, space, tail=True):
    if space not in _irs:
        p = SPACES[space]
        _irs[space] = ir(p['rt60'], p['pre'], p['bright'], metal=p.get('metal', False),
                         seed=zlib.crc32(space.encode()) & 0xffff)
    h = _irs[space]
    y = np.stack([ss.oaconvolve(x[:, c], h[:, c]) for c in (0, 1)], 1).astype(np.float32)
    return y if tail else y[:len(x)]


def place(buf, x, at):
    if at >= len(buf) or at + len(x) <= 0: return
    if at < 0: x = x[-at:]; at = 0
    m = min(len(x), len(buf) - at)
    buf[at:at + m] += x[:m]


def prepare(e):
    seed = (zlib.crc32(('%s|%s|%.2f' % (e['sound'], e['layer'], e['frame'])).encode()) & 0x7fffffff)
    x = render_event(e, seed)
    if e.get('rate'): x = rate(x, e['rate'])
    if e.get('lp'): x = filt(x, 'low', e['lp'])
    if e.get('hp'): x = filt(x, 'high', e['hp'])
    if not ('to' in e or e.get('end_on') or e.get('rev') or e['sound'].startswith('rev:') or e['sound'] in SYNC_PEAK):
        m = np.abs(x).max(1)
        x = x[max(0, int(np.argmax(m > .1 * m.max())) - int(.002 * SR)):]
    pre = int(round(e.get('_pre', 0) / (e.get('rate') or 1)))
    at = int(round(e['frame'] * FS)) - pre
    if e.get('end_on'):
        m = np.abs(x).max(1); env = np.convolve(m, np.ones(480) / 480, 'same')
        pk = int(np.argmax(env)) if not e['sound'].startswith('rev:') else len(x)
        x = x[:pk]
        if e.get('dur'): x = x[-int(e['dur'] * SR):]
        x = fade(x, min(.25, len(x) / SR / 2), 0.004)
        at -= len(x)
    else:
        if e.get('dur') and 'to' not in e: x = x[:pre + int(e['dur'] * SR)]
        if 'to' in e: x = x[:int((e['to'] - e['frame']) * FS)]
        if e.get('until'): x = x[:max(0, int(e['until'] * FS) - at)]
        fi = e.get('fade_in', 0.002 if 'to' not in e else 0.02)
        fo = e.get('fade', 0.006 if 'to' not in e else 0.05)
        x = fade(x, min(fi, len(x) / SR / 2), min(fo, len(x) / SR / 2))
    return pan(x * db(e['gain']), e.get('pan', 0)), at


def render_all(events):
    dry = {l: np.zeros((N, 2), np.float32) for l in LAYERS}
    sends = {}
    late = {l: np.zeros((N, 2), np.float32) for l in LAYERS}
    rest = {l: np.zeros((N, 2), np.float32) for l in LAYERS}
    rests = [(int(a * FS), int(b * FS)) for a, b in CUES['rests']]
    log = []
    for e in events:
        x, at = prepare(e)
        if e.get('freeze'):
            place(late[e['layer']], x, at); log.append((e, at)); continue
        inrest = e['layer'] != 'amb' and any(a <= at + e.get('_pre', 0) < b for a, b in rests)
        place((rest if inrest else dry)[e['layer']], x, at)
        sp = e.get('space')
        if sp is None and 'to' not in e and e['layer'] != 'transition':
            sp = default_space(e['frame'])
        if sp:
            key = (e['layer'], sp, inrest)
            if key not in sends: sends[key] = np.zeros((N, 2), np.float32)
            place(sends[key], x * SPACES[sp]['wet'], at)
        log.append((e, at))
    for (layer, sp, inrest), b in sends.items():
        nz = np.nonzero(np.abs(b).max(1) > 1e-7)[0]
        if not len(nz): continue
        a, z = nz[0], min(N, nz[-1] + 1)
        y = room(b[a:z], sp)
        place((rest if inrest else dry)[layer], y, a)
    return dry, late, rest, log


def gate(n, windows, ramp_in=0.004, ramp_out=0.03):
    g = np.ones(n, np.float32)
    for a, b in windows:
        a, b = int(a * FS), int(b * FS)
        ro, ri = int(ramp_out * SR), int(ramp_in * SR)
        g[a:b] = 0
        g[max(0, a - ro):a] *= np.linspace(1, 0, min(ro, a))
        g[b:b + ri] *= np.linspace(0, 1, len(g[b:b + ri]))
    return g


def kweight(x):
    b1, a1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621]
    return ss.lfilter(b2, a2, ss.lfilter(b1, a1, x, axis=0), axis=0)


def lufs(x):
    y = kweight(x.astype(np.float64)); bl, hop = int(.4 * SR), int(.1 * SR)
    p = (y ** 2).sum(1); c = np.concatenate([[0], np.cumsum(p)])
    z = (c[bl::hop][:len(range(0, len(p) - bl + 1, hop))] - c[0:len(p) - bl + 1:hop]) / bl
    l = -0.691 + 10 * np.log10(z + 1e-12)
    z = z[l > -70]; l = l[l > -70]
    rel = -0.691 + 10 * np.log10(z.mean()) - 10
    return -0.691 + 10 * np.log10(z[l > rel].mean())


def short_term(x, win=.4, hop=.05):
    y = kweight(x.astype(np.float64)).astype(np.float32); bl, h = int(win * SR), int(hop * SR)
    p = (y ** 2).sum(1); c = np.concatenate([[0], np.cumsum(p, dtype=np.float64)])
    idx = np.arange(0, len(p), h)
    a = np.clip(idx - bl // 2, 0, len(p)); b = np.clip(idx + bl // 2, 0, len(p))
    return idx, -0.691 + 10 * np.log10((c[b] - c[a]) / np.maximum(b - a, 1) + 1e-12)


def os_peak(x, chunk=SR * 10):
    out = np.zeros(len(x), np.float32); pad = 64
    for s in range(0, len(x), chunk):
        a, b = max(0, s - pad), min(len(x), s + chunk + pad)
        u = np.abs(ss.resample_poly(x[a:b], 4, 1, axis=0)).max(1).reshape(-1, 4).max(1)
        out[s:min(len(x), s + chunk)] = u[s - a:s - a + min(chunk, len(x) - s)]
    return out


def limit(x, ceil_db=-1.4, look=.0015, rel=.08):
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    ceil = db(ceil_db)
    need = np.minimum(1, ceil / np.maximum(os_peak(x), 1e-9)).astype(np.float32)
    L = int(look * SR)
    g = np.minimum(uniform_filter1d(minimum_filter1d(need, 2 * L + 1), L), need)
    a = np.exp(-1 / (rel * SR))
    idx = np.nonzero(g < 1)[0]
    if len(idx):
        brk = np.nonzero(np.diff(idx) > int(rel * SR * 6))[0]
        for lo, hi in zip(np.r_[idx[0], idx[brk + 1]], np.r_[idx[brk], idx[-1]]):
            hi = min(len(g), hi + int(rel * SR * 6)); cur = 1.0
            seg = g[lo:hi].tolist()
            for k, v in enumerate(seg):
                cur = v if v < cur else cur * a + (1 - a) * v
                seg[k] = cur
            g[lo:hi] = seg
    return x * g[:, None], float(1 - g.min())


def rolling_rms_db(x, win=0.1):
    n = int(win * SR)
    if len(x) < n: return np.empty(0)
    c = np.zeros((len(x) + 1, x.shape[1]))
    np.cumsum(x.astype(np.float64) ** 2, axis=0, out=c[1:])
    ms = (c[n:] - c[:-n]) / n
    return 10 * np.log10(np.maximum(ms.max(1), 1e-24))


def quiet_windows(x, spans, floor=-50.0, win=0.1):
    out = []
    for a, b in spans:
        r = rolling_rms_db(x[a:b], win)
        q = np.nonzero(r < floor)[0]
        if len(q):
            starts = q[np.r_[True, np.diff(q) > 1]]
            out += [float(round((a + i) / SR, 3)) for i in starts]
    return out


def true_peak_db(x): return float(20 * np.log10(os_peak(x).max() + 1e-12))


FFMPEG = 'ffmpeg'


def write24(path, x):
    tmp = path[:-4] + '.tmp%d.wav' % os.getpid()
    try:
        subprocess.run([FFMPEG, '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', 'pipe:',
                        '-c:a', 'pcm_s24le', tmp], input=np.ascontiguousarray(x, np.float32).tobytes(), check=True)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.remove(tmp)


STEM_GAIN = {'amb': 6.0, 'foley': 12.0, 'fx': 6.0, 'transition': -1.0}
SCORE_DUCK = [(480.74, 3.0, .45), (504.5, 2.0, .35), (600, 3.0, .5), (1004, 2.5, .4),
              (3863, 2.0, .35)]


def duck_env(n, hits):
    g = np.zeros(n, np.float32)
    for f, d, hold in hits:
        a = int(f * FS); att, h, rl = int(.012 * SR), int(hold * SR), int(.35 * SR)
        seg = np.concatenate([np.linspace(0, d, att), np.full(h, d), d * (1 - np.linspace(0, 1, rl)) ** 1.5])
        s = max(0, a - att); m = min(len(seg), n - s)
        g[s:s + m] = np.maximum(g[s:s + m], seg[:m])
    return db(-g)


def sfx_ride(score, sfx, margin=1.0, maxd=10.0):
    from scipy.ndimage import maximum_filter1d
    idx, Ls = short_term(score, .2, .01)
    _, Lx = short_term(sfx, .2, .01)
    d = np.clip(Lx - (Ls - margin), 0, maxd)
    for f, _, hold in SCORE_DUCK:
        d[(idx >= (f / 24 - .1) * SR) & (idx <= (f / 24 + hold + .5) * SR)] = 0
    d = maximum_filter1d(d, 11, origin=-5)
    a = np.exp(-1 / 30.0); out = d.copy(); cur = 0.0
    for k, v in enumerate(d):
        cur = v if v > cur else cur * a + (1 - a) * v
        out[k] = cur
    return db(-np.interp(np.arange(len(score)), idx, out)).astype(np.float32)


def amb_duck(score):
    idx, st = short_term(score, .8, .05)
    ref = np.median(st[st > -60])
    d = np.clip((st - ref - 1.0) * .7, 0, 6.0)
    d = np.convolve(d, np.ones(9) / 9, 'same')
    return db(-np.interp(np.arange(N), idx, d)).astype(np.float32)


def make_stems(dry, late, inrest):
    g_rest = gate(N, CUES['rests'])
    g_freeze = gate(N, [CUES['freeze']], ramp_in=0.004, ramp_out=0.004)
    stems = {}
    for l in LAYERS:
        y = dry[l]
        if l != 'amb': y = y * g_rest[:, None]
        y = (y + late[l] + inrest[l]) * db(STEM_GAIN[l])
        if l == 'foley':
            y = y + .58 * filt(y, 'high', 2500)
        if l in ('foley', 'fx'):
            y = limit(y, -3.0, rel=.04)[0]
        stems[l] = y * g_freeze[:, None]
    return stems


def main():
    events = CUES['events']
    print('events: %d' % len(events))
    dry, late, inrest, log = render_all(events)
    fz = CUES['freeze']
    stems = make_stems(dry, late, inrest)
    scores = {'lullaby': 'noise-v4-score-lullaby', 'instrumental': 'noise-v4-score'}
    which = ['lullaby', 'instrumental'] if A.score == 'both' else [A.score]
    report = {}
    for k in which:
        base = scores[k]
        sp = os.path.join(HERE, base + '.wav')
        if not os.path.exists(sp): sys.exit('missing score: ' + sp)
        score = read_wav(sp)
        assert len(score) == N, (sp, len(score), N)
        ad = amb_duck(score)
        st = dict(stems); st['amb'] = stems['amb'] * ad[:, None]
        ride = sfx_ride(score, stems['foley'] + stems['fx'] + stems['transition'])
        for l in ('foley', 'fx', 'transition'): st[l] = stems[l] * ride[:, None]
        sfx = sum(st.values())
        sc = score * duck_env(N, SCORE_DUCK)[:, None]
        mix = sc + sfx
        g = 0.0
        for it in range(4):
            y, gr = limit(mix * db(g))
            L = lufs(y)
            if abs(L + 14.0) < 0.05: break
            g += -14.0 - L
        tp = true_peak_db(y)
        out = os.path.join(HERE, base + '-sfx.wav')
        write24(out, y)
        quiet = quiet_windows(y, [(0, int(fz[0] * FS)), (int(fz[1] * FS), len(y))])
        fr = rolling_rms_db(y[int(fz[0] * FS):int(fz[1] * FS)])
        rep = dict(file=os.path.basename(out), lufs=round(lufs(y), 2), true_peak_dbtp=round(tp, 2),
                   master_gain_db=round(g, 2), limiter_max_gr_db=round(-20 * np.log10(1 - gr + 1e-9), 2),
                   score_lufs=round(lufs(score), 2), sfx_lufs=round(lufs(sfx * db(g)), 2),
                   quiet_windows_outside_freeze=quiet[:20],
                   freeze_min_dbfs=round(float(fr.min()), 1) if len(fr) else None)
        for l in LAYERS: rep[l + '_lufs'] = round(lufs(st[l] * db(g)), 1) if np.abs(st[l]).max() > 0 else None
        print(json.dumps(rep))
        report[k] = rep
        if k == 'lullaby' and not A.no_stems:
            d = os.path.join(HERE, 'stems', 'sfx')
            os.makedirs(d, exist_ok=True)
            for l in LAYERS:
                write24(os.path.join(d, ('transitions' if l == 'transition' else l) + '.wav'), st[l] * db(g))
    json.dump(dict(report=report,
                   placed=[dict(frame=e['frame'], sound=e['sound'], layer=e['layer'], sample=at) for e, at in log]),
              open(os.path.join(HERE, 'sfx', 'build.json'), 'w'), indent=0)


if __name__ == '__main__':
    main()
