import json, os
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
K = json.load(open(os.path.join(H, 'contacts', 'B2-02.json')))
E = [e for e in json.load(open(os.path.join(H, 'sfx-cues.json')))['events'] if e['cut'] == 'B2-02' and e['layer'] in ('foley', 'fx')]
water = [k for k in K if k.get('target') == 'water' or ('target' not in k and 'index' in (k.get('note') or ''))]
assert len(water) == 1, water
f = water[0]['frame']
wt = [e for e in E if e['sound'] == 'water-touch']
rp = [e for e in E if e['sound'] == 'ripples']
assert [e['frame'] for e in wt] == [f], ('water-touch', [e['frame'] for e in wt], f)
assert [e['frame'] for e in rp] == [f + 1], ('ripples', [e['frame'] for e in rp], f + 1)
held = {k['frame'] for k in K if 'when the cut opens' in (k.get('note') or '') or 'planted when' in (k.get('note') or '')}
stone = {k['frame'] for k in K if k is not water[0] and k.get('kind') != 'toe-off'}
assert not [e for e in E if e['sound'] in ('water-touch', 'ripples', 'drip') and e['frame'] in stone | held - {f, f + 1}]
assert not [e for e in E if e.get('contact') and e['frame'] in held and e['frame'] not in stone - held], \
    [(e['frame'], e['sound']) for e in E if e['frame'] in held]
print('B2-02 OK: water-touch %d, ripples %d, held contacts silent at %s' % (f, f + 1, sorted(held)))
for e in sorted(E, key=lambda e: e['frame']):
    print('  %6.0f %-6s %-16s %6.1f dB  %s' % (e['frame'], e['layer'], e['sound'], e['gain'], e.get('note', '')))

K1 = json.load(open(os.path.join(H, 'contacts', 'B2-01.json')))
E1 = [e for e in json.load(open(os.path.join(H, 'sfx-cues.json')))['events'] if e['cut'] == 'B2-01' and e.get('contact')]
for k in K1:
    if k.get('side') != 'hand' or 'when the cut opens' in (k.get('note') or ''): continue
    at = [e for e in E1 if e['frame'] == k['frame']]
    assert at, ('B2-01 hand contact not placed', k)
    if k.get('target') == 'stone':
        assert any(e['sound'] == 'palm-stone' for e in at), ('B2-01 stone hit', k, at)
    if k.get('target') == 'body':
        assert not any(e['sound'] in ('palm-stone', 'water-touch') for e in at), ('B2-01 body touch', k, at)
print('B2-01 OK:', ', '.join('%g %s' % (e['frame'], e['sound']) for e in E1 if e['frame'] >= 2120))

for cut in ('B2-01', 'B2-02', 'B1-02', 'B5-03'):
    KK = json.load(open(os.path.join(H, 'contacts', cut + '.json')))
    EE = [e for e in json.load(open(os.path.join(H, 'sfx-cues.json')))['events'] if e['cut'] == cut and e.get('contact')]
    seen = {}
    for k in KK:
        if k.get('side') != 'knee' or k.get('kind') == 'toe-off': continue
        limb = ((k.get('note') or '?').split() or ['?'])[0], k.get('target')
        prev, seen[limb] = seen.get(limb, -999), k['frame']
        if 'when the cut opens' in (k.get('note') or '') or k['frame'] - prev < 8: continue
        at = [e['sound'] for e in EE if e['frame'] == k['frame']]
        brush = k.get('end') is not None and k['end'] - k['frame'] < 8
        assert at and all(snd == ('porcelain-tap' if brush else 'kneel') for snd in at), ('%s knee at %d plays %s' % (cut, k['frame'], at))
    print('%s knees OK: %s' % (cut, [(k['frame'], k.get('note')) for k in KK if k.get('side') == 'knee']))
