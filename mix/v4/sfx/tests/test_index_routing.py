import json, os, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
rows = [{"frame": 2190, "side": "hand", "kind": "touch", "end": 2200, "note": "R index"},
        {"frame": 2205, "side": "hand", "kind": "touch", "end": 2215, "note": "R index", "target": "stone"},
        {"frame": 2225, "side": "hand", "kind": "touch", "end": 2255, "note": "L palm", "target": "water"}]
with tempfile.TemporaryDirectory() as d:
    json.dump(rows, open(os.path.join(d, 'B2-02.json'), 'w'))
    out = os.path.join(d, 'sfx-cues.json')
    subprocess.run([sys.executable, os.path.join(H, 'sfx', 'spot.py')], env=dict(os.environ, SFX_CONTACTS=d,
                   SFX_CUES_OUT=out), check=True, capture_output=True)
    got = sorted((e['frame'], e['sound']) for e in json.load(open(out))['events']
                 if e['cut'] == 'B2-02' and e.get('contact') and e['layer'] in ('foley', 'fx'))
want = [(2190, 'water-touch'), (2191, 'ripples'), (2201, 'drip'),
        (2205, 'palm-stone'), (2225, 'water-touch'), (2226, 'ripples')]
assert got == want, got
print('B2-02 index routing OK:', got)
