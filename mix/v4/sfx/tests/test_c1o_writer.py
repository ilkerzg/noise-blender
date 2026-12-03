import json, os, subprocess, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spot = os.path.join(H, 'sfx', 'spot.py')
rows = [{"frame": 864, "side": "L", "kind": "planted", "end": 880, "note": "planted when the cut opens", "target": "palm"},
        {"frame": 872, "side": "hand", "kind": "touch", "end": 884, "note": "rung", "limb": "R_hand", "target": "rung 0 R v=0.011"},
        {"frame": 876, "side": "hand", "kind": "touch", "end": 890, "note": "rung", "limb": "L_hand", "target": "rung 1 L v=0.009"},
        {"frame": 880, "side": "L", "kind": "toe-off", "note": "palm", "target": "palm"},
        {"frame": 888, "side": "hand", "kind": "touch", "end": 900, "note": "rung", "limb": "R_hand", "target": "rung 2 R v=0.010"},
        {"frame": 948, "side": "hand", "kind": "touch", "end": 959, "note": "bar", "limb": "L_hand", "target": "bar 1 L v=0.008"},
        {"frame": 952, "side": "hand", "kind": "touch", "end": 959, "note": "bar", "limb": "R_hand", "target": "bar 0 R v=0.007"},
        {"frame": 956, "side": "hand", "kind": "touch", "end": 959, "note": "bar", "limb": "L_hand",
         "target": "grate bar k -1, near its centre"}]
rows01 = [{"frame": 768, "side": "R", "kind": "planted", "end": 776, "note": "planted when the cut opens", "target": "heap (measured)"},
          {"frame": 788, "side": "R", "kind": "strike", "end": 792, "note": "heap", "target": "heap (measured)"},
          {"frame": 793, "side": "L", "kind": "strike", "end": 797, "note": "heap", "target": "heap (measured)"},
          {"frame": 807, "side": "R", "kind": "strike", "end": 816, "note": "palm", "target": "palm 0 R"},
          {"frame": 812, "side": "L", "kind": "strike", "end": 816, "note": "palm", "target": "palm 1 L"}]
with tempfile.TemporaryDirectory() as d:
    json.dump(rows, open(os.path.join(d, 'C1o-03.json'), 'w'))
    json.dump(rows01, open(os.path.join(d, 'C1o-01.json'), 'w'))
    out = os.path.join(d, 'sfx-cues.json')
    subprocess.run([sys.executable, spot], env=dict(os.environ, SFX_CONTACTS=d, SFX_CUES_OUT=out), check=True,
                   capture_output=True)
    ALL = json.load(open(out))['events']
    E = [e for e in ALL if e['cut'] == 'C1o-03' and e.get('contact')]
    E01 = sorted((e['frame'], e['sound']) for e in ALL if e['cut'] == 'C1o-01' and e.get('contact'))
got = sorted((e['frame'], e['sound'], e.get('slice'), e.get('dur')) for e in E)
want = [(872, 'grips', 0, .3), (876, 'grips', 1, .3), (888, 'grips', 2, .3), (948, 'grip', None, .5), (952, 'grip', None, .5), (956, 'grip', None, .5)]
assert got == want, got
print('C1o writer format OK:', got)
assert E01 == [(788, 'step:shards'), (793, 'step:shards'), (807, 'step:metal'), (812, 'step:metal')], E01
print('C1o-01 heap/palm OK:', E01)
