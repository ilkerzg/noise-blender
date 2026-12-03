import os, sys
import numpy as np
sys.argv = ['x']; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import build_sfx as B
SR = B.SR
x = (np.random.default_rng(1).standard_normal((SR * 3, 2)) * B.db(-20)).astype(np.float32)
a = int(1.05 * SR); x[a:a + SR // 10] = 0
w = SR // 10; n = len(x) // w
blocks = 20 * np.log10(np.sqrt((x[:n * w].reshape(n, w, 2) ** 2).mean(1)).max(1) + 1e-12)
print('old block check finds:', [i / 10 for i in np.nonzero(blocks < -50)[0]])
found = B.quiet_windows(x, [(0, len(x))])
print('rolling check finds:', found)
assert found == [1.05], found
assert B.quiet_windows(x, [(0, int(1.10 * SR))]) == [], 'a window must lie wholly inside a span'
mix = B.read_wav(os.path.join(B.HERE, 'noise-v4-score-lullaby-sfx.wav'))
fz = B.CUES['freeze']
q = B.quiet_windows(mix, [(0, int(fz[0] * B.FS)), (int(fz[1] * B.FS), len(mix))])
r = B.rolling_rms_db(mix)
print('current lullaby mix: quiet windows outside the freeze %s; quietest window outside the freeze %.1f dBFS' % (
    q, min(r[:int(fz[0] * B.FS) - w].min(), r[int(fz[1] * B.FS):].min())))
