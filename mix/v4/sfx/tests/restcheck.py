import os, sys
import numpy as np
sys.argv = ['x']; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import build_sfx as B
(r0, r1), = B.CUES['rests']
ev = [e for e in B.CUES['events'] if r0 - 60 <= e['frame'] < r1 + 30 and e['layer'] in ('foley', 'fx')]
inside = [e for e in ev if e.get('contact') and r0 <= e['frame'] < r1]
assert inside, 'no measured contact starts inside the rest %d-%d: nothing to test' % (r0, r1)
dry, late, rest, log = B.render_all(ev)
st = B.make_stems(dry, late, rest)
x = np.abs(st['foley'] + st['fx']).max(1)


def pk(a, b): return 20 * np.log10(x[int(a * B.FS):int(b * B.FS)].max() + 1e-12)


for e in inside:
    f = e['frame']
    p = pk(f, min(f + 3, r1))
    print('%7.1f %-14s peak %6.1f dBFS in the processed stem (inside the rest)' % (f, e['sound'], p))
    assert p > -40, ('a contact inside the rest is muted', f, e['sound'], p)
first = min(e['frame'] for e in inside)
tail = pk(r0 + 0.1, first) if first > r0 + 0.2 else None
print('incoming tails inside the rest (%d to %g): %s' % (r0, first, 'n/a' if tail is None else '%.1f dBFS' % tail))
assert tail is None or tail < -200, ('a tail from before the rest leaks into it', tail)
print('REST OK: %d contact(s) inside %d-%d sound, incoming tails silent' % (len(inside), r0, r1))
