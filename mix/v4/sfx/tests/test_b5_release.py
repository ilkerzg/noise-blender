import json, os, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spot = os.path.join(H, 'sfx', 'spot.py')
subprocess.run([sys.executable, spot], check=True, capture_output=True)
E = [e for e in json.load(open(os.path.join(H, 'sfx-cues.json')))['events'] if e['cut'] == 'B5-02' and e.get('contact')]
frames = {e['frame'] for e in E}
assert {2848, 2855} <= frames, sorted(frames)
rows = [{"frame": 2848, "side": "R", "kind": "strike", "end": 2858},
        {"frame": 2855, "side": "R", "kind": "strike", "end": 2864}]
with tempfile.TemporaryDirectory() as d:
    json.dump(rows, open(os.path.join(d, 'B5-02.json'), 'w'))
    out = os.path.join(d, 'sfx-cues.json')
    subprocess.run([sys.executable, spot], env=dict(os.environ, SFX_CONTACTS=d, SFX_CUES_OUT=out), check=True,
                   capture_output=True)
    ctl = sorted(e['frame'] for e in json.load(open(out))['events'] if e['cut'] == 'B5-02' and e.get('contact'))
assert ctl == [2848], ctl
print('B5-02 OK: R 2848 and R 2855 both placed (released at 2851); control without a release keeps only', ctl)
