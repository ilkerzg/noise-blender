import json, os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spot = os.path.join(H, 'sfx', 'spot.py')
D = {'D1-02': [{"frame": 4704, "side": "L", "kind": "strike", "note": "L planted when the cut opens"},
               {"frame": 4722, "side": "R", "kind": "strike", "end": 4790}],
     'D1-03': [{"frame": 4806, "side": "R", "kind": "strike", "end": 4812},
               {"frame": 4818, "side": "L", "kind": "strike", "end": 4847},
               {"frame": 4830, "side": "knee", "kind": "touch", "end": 4840},
               {"frame": 4836, "side": "hand", "kind": "touch", "note": "L", "target": "sand", "end": 4842}],
     'D3-02': [{"frame": 5232, "side": "hand", "kind": "touch", "note": "L hand held when the cut opens"},
               {"frame": 5232, "side": "hips", "kind": "touch", "note": "seated when the cut opens"},
               {"frame": 5254, "side": "hand", "kind": "touch", "note": "R", "target": "sand"},
               {"frame": 5310, "side": "knee", "kind": "touch", "end": 5330}],
     'D3-03': [{"frame": 5328, "side": "bird", "kind": "touch", "note": "down when the cut opens"},
               {"frame": 5336, "side": "L", "kind": "strike", "end": 5345},
               {"frame": 5340, "side": "hips", "kind": "touch", "target": "sand"},
               {"frame": 5350, "side": "knee", "kind": "touch", "end": 5360},
               {"frame": 5390, "side": "hand", "kind": "touch", "note": "R", "target": "sand"},
               {"frame": 5420, "side": "hand", "kind": "touch", "note": "L", "target": "sand"}]}
BIRD = {"frame": 5300, "side": "bird", "kind": "touch", "target": "sand"}
def run(bird):
    with tempfile.TemporaryDirectory() as d:
        for f in os.listdir(os.path.join(H, 'contacts')): shutil.copy(os.path.join(H, 'contacts', f), d)
        for c, rows in D.items():
            json.dump(rows + ([BIRD] if bird and c == 'D3-02' else []), open(os.path.join(d, c + '.json'), 'w'))
        out = os.path.join(d, 'sfx-cues.json')
        subprocess.run([sys.executable, spot], env=dict(os.environ, SFX_CONTACTS=d, SFX_CUES_OUT=out), check=True,
                       capture_output=True)
        return [(e['frame'], e['cut'], e['layer'], e['sound'], e['gain'], e['pan']) for e in json.load(open(out))['events']
                if 4704 <= e['frame'] <= 5471 and e['layer'] != 'amb']
ev = run(True)
man = [e[:4] for e in ev if e[3].startswith('step:') or e[3] == 'sit-sand']
assert (4722.0, 'D1-02', 'foley', 'step:wetsand') in man and not any(e[0] == 4704 for e in man), man
assert (4720.0, 'D1-02', 'foley', 'step:wetsand') not in man, man
assert (5254.0, 'D3-02', 'foley', 'sit-sand') in man and not any(e[0] == 5232 for e in man), man
d13 = [(e[0], e[3]) for e in ev if e[1] == 'D1-03']
assert d13 == [(4818.0, 'cloth-move')], d13
d33 = [(e[0], e[3]) for e in ev if e[1] == 'D3-03']
assert d33 == [(5390.0, 'sit-sand')], d33
bird = [e for e in ev if e[3] in ('bird-land', 'wings-flap', 'grip') and e[1] == 'D3-02']
assert bird == [(5282.0, 'D3-02', 'fx', 'wings-flap', -14, .35), (5288.0, 'D3-02', 'fx', 'wings-flap', -14, .35),
                (5294.0, 'D3-02', 'fx', 'wings-flap', -14, .35), (5300.0, 'D3-02', 'fx', 'bird-land', -6, .3),
                (5301.0, 'D3-02', 'fx', 'grip', -24, .3)], bird
ctl = [e for e in run(False) if e[3] in ('bird-land', 'wings-flap', 'grip') and e[1] == 'D3-02']
assert [e[0] for e in ctl] == [5262.0, 5268.0, 5274.0, 5280.0], ctl
print('D rules OK: man', man, '| bird', [(e[0], e[3]) for e in bird], '| no bird row keeps', [e[0] for e in ctl])
