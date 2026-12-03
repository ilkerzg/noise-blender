import os, sys
import numpy as np
sys.argv = ['x']; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import build_sfx as B
dry, late, rest, log = B.render_all(B.CUES['events'])
st = B.make_stems(dry, late, rest)
score = B.read_wav(os.path.join(B.HERE, 'noise-v4-score-lullaby.wav'))
st['amb'] = st['amb'] * B.amb_duck(score)[:, None]
ride = B.sfx_ride(score, st['foley'] + st['fx'] + st['transition'])
for l in ('foley', 'fx', 'transition'): st[l] = st[l] * ride[:, None]
a, b = 432 * B.FS, 480 * B.FS
ok = True
for l, x in st.items():
    z = np.abs(x[a:b]).max()
    pre = 20 * np.log10(np.abs(x[a - B.FS * 4:a]).max() + 1e-12)
    print('%-10s max |x| in [432,480): %g   (428-432 peak %.1f dBFS)' % (l, z, pre))
    ok &= z == 0
hs = [at for e, at in log if e['sound'] == 'hiss-stop']
print('hiss-stop placed %.2f-%.2f f' % (hs[0] / B.FS, hs[0] / B.FS + .15 * 24))
print('FREEZE SILENT' if ok else 'FREEZE NOT SILENT')
