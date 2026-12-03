import json, os, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spot = os.path.join(H, 'sfx', 'spot.py')
def run(end):
    rows = [{"frame": 3872, "side": "R", "kind": "strike", "end": 3880},
            {"frame": 3886, "side": "L", "kind": "strike", "end": end}]
    with tempfile.TemporaryDirectory() as d:
        json.dump(rows, open(os.path.join(d, 'C4b-01.json'), 'w'))
        out = os.path.join(d, 'sfx-cues.json')
        subprocess.run([sys.executable, spot], env=dict(os.environ, SFX_CONTACTS=d, SFX_CUES_OUT=out), check=True,
                       capture_output=True)
        return [e['frame'] for e in json.load(open(out))['events']
                if e['cut'] == 'C4b-02' and e['sound'].startswith('step:') and e['frame'] == 3888]
carried, control = run(3893), run(3887)
assert carried == [], carried
assert control == [3888], control
print('carried plant (end 3893): 3888 dropped; control (end 3887): 3888 kept', control)
