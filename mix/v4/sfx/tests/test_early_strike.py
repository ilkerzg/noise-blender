import json, os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spot = os.path.join(H, 'sfx', 'spot.py')
rows = [{"frame": 2160, "side": "hand", "kind": "touch", "end": 2172, "note": "R palm, held when the cut opens"},
        {"frame": 2160, "side": "hand", "kind": "touch", "end": 2166, "note": "L palm, held when the cut opens"},
        {"frame": 2160, "side": "knee", "kind": "touch", "end": 2171, "note": "L knee, down when the cut opens"},
        {"frame": 2163, "side": "L", "kind": "strike", "end": 2167}]
with tempfile.TemporaryDirectory() as d:
    json.dump(rows, open(os.path.join(d, 'B2-02.json'), 'w'))
    shutil.copy(os.path.join(H, 'contacts', 'B5-01.json'), d)
    r = subprocess.run([sys.executable, spot], env=dict(os.environ, SFX_CONTACTS=d, SFX_CUES_OUT=os.path.join(d, 'c.json')),
                       check=True, capture_output=True, text=True)
assert 'B2-02.json: L strike at 2163 is within 4 frames' in r.stderr, r.stderr
assert 'B5-01.json: L strike at 2692' not in r.stderr, r.stderr
print('early-strike OK: B2-02 (held hands/knee only) warns at 2163; B5-01 (held foot) quiet at 2692')
