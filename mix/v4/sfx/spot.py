import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
EV = []


def cuts():
    out = []
    for line in open(os.path.join(OPEN, 'blender', 'EDIT.md')):
        m = re.match(r'\| (\S+-\d\d) \| (\d+)-(\d+) \((\d+)\)', line)
        if m: out.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return out


CUTS = cuts()


def cut_of(f):
    for c, a, b in CUTS:
        if a <= f <= b: return c
    return CUTS[-1][0]


def ev(frame, layer, sound, gain=0.0, pan=0.0, **kw):
    e = dict(frame=round(float(frame), 2), cut=kw.pop('cut', None) or cut_of(int(frame)), layer=layer, sound=sound,
             gain=round(gain, 1), pan=round(pan, 2))
    e.update(kw)
    EV.append(e)


def bed(frame, to, sound, gain, **kw):
    ev(frame, 'amb', sound, gain, to=to, **kw)


def steps(frames, kit, gain, pan=0.0, porc=None, space=None, jitter=0, note=None, **kw):
    for i, f in enumerate(frames):
        p = pan + (0.06 if i % 2 else -0.06)
        e = dict(space=space, note=note) if space or note else {}
        if porc is not None: e['porc'] = porc
        e.update(kw)
        ev(f, 'foley', 'step:' + kit, gain - (1.5 if i % 2 else 0), p, **e)


def grid(a, b, step=12):
    return list(range(a, b + 1, step))


bed(24, 96, 'hall-tone', -18, fade_in=2.5, lp=900, space='hall', note='the lines: the factory far off, filtered')
bed(96, 432, 'hall-hum', -9, space='hall', note='the hall: machine hum')
bed(96, 432, 'hall-tone', -10, space='hall', note='the hall: room tone, distant thumps')
bed(96, 432, 'steam', -24, pan=-.3, space='hall')
bed(96, 432, 'chains', -27, pan=.4, space='hall')
bed(480, 528, 'hall-hum', -9, space='hall', note='the hall again, hard in on the crush')
bed(480, 528, 'hall-tone', -10, space='hall')
bed(528, 610, 'hall-hum', -14, lp=500, fade=2.6, note='the machine recedes above as he falls')
bed(528, 600, 'shaft-metal', -9, space='shaft', fade=0.06, note='the shaft: metal resonance')
bed(528, 600, 'synth:air-rush', -10, fade=0.04, note='air rushing up, cut dead at the landing (600)')
bed(576, 1008, 'pit-tone', -14, space='pit', fade_in=0.8, note='the pit: dead air')
bed(600, 1008, 'synth:settle', -22, space='pit', note='porcelain settling: sparse shard ticks in the heap')
bed(816, 1008, 'shaft-metal', -17, fade_in=3.0, space='shaft', note='the flue: metal resonance as they climb')
bed(768, 1008, 'hall-hum', -24, lp=350, fade_in=4.0, note='the machine faintly above')
bed(1008, 1920, 'plain-wind', -11, note='the plain: wind and dust hiss; full in on the grate (1008)')
bed(1008, 1800, 'hall-hum', -20, lp=200, fade=6.0, note='the machine, a low distant rumble, receding')
bed(1290, 1920, 'dust-gust', -19, pan=.35, fade_in=2.0, note='dust streaming across the plain')
bed(1920, 2976, 'ruins-air', -12, fade_in=0.5, note='the ruins: wind, birds far off')
bed(1880, 2000, 'plain-wind', -16, fade=1.6, note='the plain wind thins into the ruins')
bed(2064, 2256, 'ruins-drips', -20, space='ruins', pan=-.2, note='the basin: drips')
bed(2688, 2976, 'grass-wind', -17, fade_in=3.0, note='the slope: wind rising to the valley')
bed(2880, 3648, 'meadow', -13, fade_in=1.0, note='the valley and the meadow: grass, insects, birds')
bed(2960, 3648, 'meadow-insects', -16, fade_in=1.0)
bed(3648, 3696, 'grass-wind', -13, lp=900, fade=0.025, note='slow motion: the grass muffled, slowed; cut at 3696')
bed(3648, 3696, 'dust-gust', -17, lp=700, rate=0.5, fade=0.025, note='slow-motion air: a low, stretched rush')
bed(3696, 3792, 'grass-wind', -11, fade_in=0.01, note='real time again: the run, grass whipping')
bed(3648, 4008, 'meadow-insects', -18)
bed(3770, 3936, 'river', -9, fade_in=0.9, fade=0.9, note='the stream')
bed(3936, 4100, 'meadow', -15, fade=3.0, note='into the gold')
bed(4008, 4560, 'grass-wind', -19, note='the ridge: evening air')
bed(4008, 4608, 'crickets', -14, fade_in=5.0, fade=1.9, note='dusk and night: crickets')
bed(4416, 4608, 'meadow', -24, fade_in=3.0, fade=1.9, note='dawn: first birds far off')
bed(4560, 5472, 'shore-dawn', -12, fade_in=1.8, note='the shore before dawn: lapping, dune wind')
bed(4608, 5472, 'surf', -15, hp=45, fade_in=2.0, note='the sea: surf')
bed(5088, 5472, 'seabirds', -27, fade_in=3.0, pan=.4, note='the open shore, gulls far off')
for f in grid(192, 420):
    ev(f, 'amb', 'tick', -20 if f % 48 else -17, -.15, space='station', note='the station: belt tick')
for f in grid(516, 524, 12):
    ev(f, 'amb', 'tick', -22, -.15, space='station', note='the line moves on, indifferent')

ev(192, 'transition', 'rise-metal', -18, 0, rev=False, end_on=True, dur=1.0, note='into the station')
ev(192, 'transition', 'rev:stamp-slam', -20, 0, end_on=True, space='hall', note='a reversed stamp into the station')
ev(528, 'transition', 'rev:trap-shut', -17, 0, end_on=True, space='shaft', note='reversed slam into the fall')
ev(528, 'transition', 'rise-air', -20, 0, end_on=True, dur=1.2)
ev(1152, 'transition', 'rev:dust-gust', -19, -.2, end_on=True, dur=1.5, note='a reversed gust into the plain act')
ev(1920, 'transition', 'rev:ruins-air', -20, .2, end_on=True, dur=1.4, note='a reverse swell into the ruins')
ev(1920, 'transition', 'whoosh', -23, .3, end_on=True)
ev(2976, 'transition', 'rev:grass-wind', -19, 0, end_on=True, dur=1.5, note='a reversed grass gust into the meadow')
ev(3648, 'transition', 'rise-air', -21, 0, end_on=True, dur=1.0, note='into the run')
ev(3648, 'transition', 'whoosh', -20, -.3, end_on=True)
ev(3696, 'transition', 'whoosh', -15, .3, end_on=True, rate=1.3, note='snap back to real time (C4a-02)')
ev(4608, 'transition', 'rev:wave-a', -17, 0, end_on=True, dur=2.0, note='a reversed wave into the sea, on black')

ev(0, 'fx', 'elec-click', -14, 0, space='hall', note='flick: the first line')
ev(12, 'fx', 'elec-click', -16, .1, space='hall', note='flick')
ev(24, 'fx', 'burin', -15, 0, dur=3.0, fade=0.12, fade_in=0.3, space='hall', note='the lines drawn: burin on copper')
for f in grid(96, 180):
    ev(f, 'foley', 'massed-step', -10 if f < 144 else -7, 0, space='hall', note='the queue: massed porcelain step')
ev(108, 'fx', 'iris', -12, .2, space='hall', note='the lenses light')
ev(108, 'fx', 'whir', -16, .2, space='hall')
ev(156, 'fx', 'iris', -11, -.2, space='hall', note='lenses; every head lifts')
ev(156, 'foley', 'neck-creak', -20, 0, space='hall', note='a hundred heads lift')
ev(132, 'fx', 'press-thump', -10, .3, space='hall', note='stamps, distant (on the score\'s anvil)')
ev(180, 'fx', 'press-thump', -8, .3, space='hall', note='stamps')
for bar, a in enumerate(range(192, 384, 48)):
    far = bar == 2
    g = -6 if far else 0
    ev(a, 'fx', 'belt', -11 + g, -.2, space='station', note='belt clank and roll (beat 1)')
    ev(a + 12, 'fx', 'elec-click', -12 + g, .1, space='station', note='the lens lights (beat 2)')
    ev(a + 12.7, 'fx', 'iris', -14 + g, .1, space='station')
    if a != 336:
        ev(a + 24, 'foley', 'porcelain-creak', -14 + g, 0, space='station', note='the figure becomes the shape (beat 3)')
        ev(a + 33, 'foley', 'porcelain-snap', -12 + g, 0, space='station', note='the snap into the shape')
    ev(a + 36, 'fx', 'stamp-slam', -5 + g, 0, space='station', note='the stamp (beat 4, on the score\'s hit)')
    ev(a + 36, 'fx', 'synth:flash-thump', -9 + g, 0, note='the stamp\'s flash-thump')
ev(300, 'fx', 'synth:static', -22, .1, dur=0.5, note='the grey flicker in his chest')
ev(346, 'foley', 'neck-creak', -16, .15, space='station', note='he tilts his head up to the lens')
ev(384, 'foley', 'step:metal', -6, 0, space='station', porc=-3, note='one porcelain step under the lens')
ev(396, 'fx', 'elec-click', -9, 0, space='station', note='click')
ev(396, 'fx', 'whir', -6, 0, space='station', dur=0.45, fade=0.04, note='and whir: the lens shows a bird')
ev(397, 'fx', 'iris', -12, 0, space='station')
ev(408, 'foley', 'porcelain-strain', -8, 0, space='station', dur=1.0, fade=0.05, note='he strains into the bird')
ev(414, 'foley', 'porcelain-creak', -12, 0, space='station', dur=0.75, fade=0.05)
ev(420, 'foley', 'wing-rattle', -15, .1, dur=0.5, fade=0.02, note='the third wing trembles')
ev(432 - 0.15 * 24, 'fx', 'hiss-stop', -8, 0, dur=0.15, fade=0.01, space=None,
   note='the stamp stops short: a 150 ms hiss that ends on 432; then nothing until the crush (432-479 is bare)')
ev(480.74, 'fx', 'trap-open', -5, 0, space='station', note='the floor opens with a jolt (on the score\'s crush, +0.74 f)')
ev(480.74, 'fx', 'land-thud', -6, 0, rate=0.7, note='the jolt, felt')
ev(482, 'foley', 'porcelain-snap', -14, 0, note='his arms fling up')
ev(504.5, 'fx', 'trap-shut', -7, 0, space='shaft', note='the leaves slam shut, echo down the shaft')
ev(528, 'fx', 'whoosh', -10, -.2, rate=0.8, note='he tumbles past')
ev(552, 'fx', 'whoosh', -14, .25, rate=0.7)
ev(540, 'foley', 'wing-rattle', -24, 0, dur=1.4, fade=0.4, note='the flicker in his chest, rattling as he falls')
ev(600, 'fx', 'land-thud', -2, 0, space='pit', note='the landing in the rejects')
ev(600, 'foley', 'step:shards', -6, .1, space='pit', note='shards under him')
ev(603, 'foley', 'shard-slide', -9, .15, space='pit', note='the heap shifts')
ev(612, 'foley', 'shards-settle', -14, -.2, space='pit')
ev(620, 'foley', 'dust-settle', -16, 0, space='pit')
ev(640, 'foley', 'scrape-a', -9, 0, space='pit', note='he sits up: porcelain scrape')
ev(655, 'foley', 'step:shards', -16, -.1, space='pit', note='R foot plants on the shards and drags (motion_measure P1)')
ev(664, 'foley', 'scrape-b', -10, 0, space='pit')
ev(676, 'foley', 'shards-settle', -18, .2, space='pit')
ev(696, 'fx', 'speck', -8, 0, space='pit', note='the speck lights: filament tick and ember')
ev(701, 'fx', 'drip', -22, .6, space='pit')
ev(720, 'foley', 'clinks', -8, 0, space='pit', note='the failed shapes stir and lean in')
ev(728, 'foley', 'slow-grind', -9, 0, space='pit', dur=1.6, fade=0.4)
ev(716, 'foley', 'step:shards', -20, -.1, space='pit', note='R foot replants as his knees settle (motion_measure P1)')
ev(744, 'foley', 'shards-settle', -18, .4, space='pit', note='the pile stirs (no foot contact: he sits still)')
ev(746, 'fx', 'drip', -22, .6, space='pit')


ev(768, 'fx', 'hand-rise', -4, .15, space='pit', dur=2.0, fade=0.3, note='the giant hand surfaces')
ev(768, 'fx', 'hand-grind', -10, .15, space='pit', dur=2.0, fade=0.3)
ev(778, 'foley', 'shard-slide', -10, .3, space='pit', note='shards cascade off the hand')
ev(790, 'foley', 'porcelain-creak', -14, 0, space='pit', note='he stands')
ev(806, 'foley', 'step:metal', -8, 0, space='pit', porc=-2, note='porcelain foot onto the porcelain palm')
ev(812, 'foley', 'step:metal', -12, 0, space='pit', porc=-4, note='the second foot')
ev(816, 'fx', 'slow-grind', -9, 0, space='shaft', dur=2.0, fade=0.3, note='the hand lifts him up the wall')
ev(822, 'fx', 'scrape-a', -13, -.2, space='shaft', note='porcelain against the wall')
ev(840, 'fx', 'speck', -16, 0, space='shaft', note='the speck draws its trail')
ev(852, 'foley', 'porcelain-creak', -16, 0, space='shaft', note='he turns to the wall, reaches up')
ev(864, 'foley', 'wing-rattle', -16, 0, dur=0.5, fade=0.15, space='shaft', note='the three-winged birds brace as rungs')
ev(872, 'foley', 'grips', -4, .1, slice=0, space='shaft', note='the grip')
for i, f in enumerate(grid(876, 936)):
    ev(f, 'foley', 'grips', -4 - (i % 2), (.15 if i % 2 else -.15), slice=i + 1, space='shaft',
       porc=-6, note='a pull: grip on a bird-rung (on the beat)')
ev(948, 'foley', 'grip', -6, 0, space='shaft', note='the grip on the grate\'s iron bar')
ev(960, 'foley', 'grip', -9, -.1, space='pit', note='five fingers through the bars')
ev(972.6, 'fx', 'grate-strain', -4, 0, space='pit', note='push (on the score)')
ev(984, 'fx', 'grate-strain', -3, 0, space='pit', rate=0.94, note='push')
ev(1004, 'fx', 'grate-snap', -2, 0, space='pit', note='the give (on the score\'s hit, 1004)')
ev(1005, 'fx', 'land-thud', -12, 0, rate=1.3, note='the give, felt')
ev(1008, 'fx', 'grate-clatter', -6, .1, space='plain', note='the grate clatters in the open air')
ev(1056, 'fx', 'synth:line-hum', -24, -.2, dur=4.0, fade=1.5, fade_in=0.5, note='the amber line: a faint warm hum')
ev(1104, 'foley', 'neck-creak', -10, 0, note='the head turns to the line')
ev(1116, 'foley', 'porcelain-creak', -22, 0, dur=0.4, fade=0.15, note='the chest follows')

for i, f in enumerate([1152, 1176, 1188]):
    ev(f, 'fx', 'synth:static', -24, 0, dur=0.25, note='the speck flares on the theme note')
ev(1158, 'foley', 'porcelain-creak', -18, 0, dur=0.6, fade=0.2, note='he turns to the line')
ev(1194, 'foley', 'porcelain-creak', -17, .2, dur=0.5, fade=0.2, note='the hand starts to lift')
ev(1212, 'foley', 'porcelain-creak', -17, .2, dur=0.5, fade=0.2, note='the hand lifts to the line')
ev(1254, 'foley', 'porcelain-creak', -20, .2, dur=0.4, fade=0.2, note='and lowers')
steps(grid(1272, 1284), 'dust', -9, 0, porc=-6, note='the first steps (L 1272)')
steps(grid(1296, 1380), 'dust', -12, 0, porc=-8, note='crossing the plain (tracking, his left side)')
steps(grid(1392, 1476), 'dust', -20, 0, porc=-12, note='small under the machine (EWS, tele)')
steps([1488, 1500, 1512, 1524], 'mud', -9, 0, porc=-5, space=None, note='A3-01 insert: feet on cracked mud, close')
for f in grid(1488, 1620):
    ev(f, 'fx', 'synth:crack-pulse', -16 if f < 1584 else -19, -.1, note='the crack\'s light pulses on the beat')
steps([1538, 1550], 'mud', -9, 0, porc=-6, note='the last steps')
ev(1564, 'foley', 'kneel', -8, 0, note='kneels')
ev(1596, 'foley', 'crack-touch', -6, 0, note='the fingertip touches the crack')
ev(1596, 'fx', 'speck-flare', -9, 0, note='the flare')
ev(1596, 'fx', 'synth:crack-pulse', -10, 0, note='the crack flares')
ev(1598, 'foley', 'porcelain-snap', -22, 0, note='the flinch')
ev(1624, 'foley', 'porcelain-creak', -20, 0, dur=0.5, fade=0.2, note='the hand withdraws')
ev(1640, 'foley', 'kneel', -16, 0, rate=1.1, note='he rises out of frame')
ev(1650, 'foley', 'step:mud', -14, 0, porc=-8, dur=0.12, fade=0.04, note='a foot beside the other (cut short before the hush)')
steps(grid(1680, 1764), 'dust', -18, 0, porc=-12, note='walking up the rise (tele, far)')
steps(grid(1776, 1824), 'dust', -17, 0, porc=-11, note='the crane: up to the crest')
ev(1836, 'foley', 'step:dust', -14, 0, porc=-9, note='he closes on the crest')
ev(1846, 'foley', 'porcelain-creak', -22, 0, dur=0.9, fade=0.4, note='the chest rises on the crest (porcelain, no breath)')
for f in [1848, 1872, 1884, 1896]:
    ev(f, 'fx', 'synth:static', -28, 0, dur=0.2, note='the speck flares with the cello')

ev(1944, 'foley', 'step:sand', -18, 0, porc=-12, space='ruins', note='off-screen behind the leaves')
steps([1956], 'sand', -8, .3, porc=-9, space='ruins', note='he passes close')
ev(1958, 'foley', 'grass-brush', -14, .3, note='through the leaves')
ev(1968, 'fx', 'lens-broken', -8, -.3, dur=3.2, fade=0.8, space='ruins', note='the broken lens in the sand')
steps(grid(1968, 2016) + [2040], 'sand', -10, .2, porc=-7, space='ruins', note='he walks past the lens, stops (2040)')
ev(2000, 'foley', 'neck-creak', -24, .2, note='looks left, right')
steps(grid(2064, 2112), 'sand', -8, 0, porc=-7, space='ruins', note='to the basin')
ev(2120, 'foley', 'step:stone', -9, 0, porc=-8, space='ruins', note='onto the lip')
ev(2126, 'foley', 'kneel', -10, 0, space='ruins', note='kneels')
ev(2136, 'foley', 'palm-stone', -8, 0, space='ruins', note='hands on the stone')
ev(2220, 'foley', 'water-touch', -6, 0, space='ruins', note='the fingertip touches the water')
ev(2220, 'fx', 'ripples', -11, 0, space='ruins', dur=2.4, fade=0.8, with_step=True, note='the rings break the image')
ev(2236, 'fx', 'drip', -14, 0, space='ruins', with_step=True, note='the fingertip lifts: a drip')
steps(grid(2256, 2328), 'sand', -15, 0, porc=-12, space='ruins', note='to the tree (sand and grit)')
ev(2364, 'foley', 'bark-touch', -3, .1, space='ruins', note='the palm on the bark')
ev(2388, 'fx', 'leaf-fall', -5, 0, note='the leaf lets go')
ev(2418, 'foley', 'bark-touch', -16, .1, rate=1.15, note='the palm slides off')
ev(2436, 'fx', 'leaf-fall', -22, -.1, dur=0.5, fade=0.3, note='the leaf settles')
for f in [2451, 2460, 2470, 2479]:
    ev(f, 'fx', 'wings-flap', -16, .35, dur=0.18, fade=0.06, note='the bird flies in')
ev(2484, 'fx', 'bird-land', -8, .3, note='it lands on the girder')
ev(2484, 'fx', 'grip', -18, .3, rate=1.6, note='claws on the iron')
ev(2490, 'fx', 'wings-flap', -20, .3, dur=0.3, fade=0.1, note='wings fold')
ev(2517, 'foley', 'step:sand', -14, 0, porc=-12, note='a stepping turn: L strike (motion_measure, B4.blend)')
ev(2533, 'foley', 'step:sand', -15, 0, porc=-12, note='R strike (motion_measure)')
ev(2540, 'fx', 'chirp', -22, .4, dur=0.5, fade=0.15, note='the bird tilts its head (a small real chirp)')
ev(2576, 'foley', 'porcelain-creak', -20, 0, dur=0.6, fade=0.2, note='his arms begin to open')
ev(2608, 'foley', 'whoosh', -22, 0, rate=0.6, note='arms like wings: one slow beat')
ev(2620, 'foley', 'porcelain-creak', -22, 0, dur=0.5, fade=0.2)
ev(2640, 'fx', 'wings-takeoff', -6, .2, note='the bird takes off (uplift)')
for f in [2652, 2664, 2676]:
    ev(f, 'fx', 'wings-flap', -18 - (f - 2652) / 6, -.2 + (f - 2652) / 40, dur=0.25, fade=0.1, note='it circles')
steps(grid(2688, 2772), 'gravel', -11, 0, porc=-14, note='the rubble slope')
ev(2730, 'foley', 'shard-slide', -20, .2, note='gravel slides under a foot')
steps(grid(2784, 2868), 'gravel', -13, 0, porc=-14, note='the last stretch to the crest')
ev(2820, 'foley', 'shard-slide', -22, -.2, note='grit underfoot')
ev(2880, 'foley', 'step:gravel', -14, 0, porc=-14, note='the crest')
ev(2900, 'foley', 'step:grass', -16, 0, porc=-15, note='the right foot closes')

steps(grid(2976, 3060), 'grass', -12, 0, porc=-16, note='down into the meadow')
ev(3000, 'foley', 'grass-brush', -18, .2, dur=1.5, fade=0.5, note='grass against his legs')
steps(grid(3072, 3120), 'grass', -18, 0, porc=-16, note='C1-02 far, under the shafts of light')
ev(3140, 'foley', 'cloth-move', -26, 0, rate=1.2, dur=0.8, fade=0.3, note='hands back')
ev(3160, 'foley', 'sit-grass', -10, 0, note='he sits down into the grass')
steps(grid(3552, 3636), 'grass', -15, 0, note='a turn, dance-like steps of his own (on the beat)')


def slowmo_landing(f, **kw):
    kw.pop('note', None)
    ev(f, 'foley', 'step:slowrun', -6, 0, note='slow-motion landing (1/3 speed)', until=3696, **kw)
    ev(f + 1, 'foley', 'grass-brush', -15, .15, rate=0.5, dur=0.9, fade=0.5, fade_in=0.08, until=3696,
       note='a stretched grass swish', with_step=True, **kw)


for f in (3648, 3672):
    slowmo_landing(f)
ev(3650, 'fx', 'whoosh', -21, -.5, rate=0.45, until=3696, note='air drifting past the camera, slowed')
ev(3674, 'fx', 'whoosh', -23, .5, rate=0.45, until=3696)
steps(grid(3696, 3786, 6), 'run', -12, 0, note='the run, further off')
for f in grid(3708, 3772, 16):
    ev(f, 'fx', 'wings-flap', -25, .4, dur=0.15, fade=0.05, note='the bird alongside (between his steps)')
ev(3728, 'foley', 'whoosh', -18, .2, rate=0.8, note='he lifts an arm to it like a wing')
hops = [3792, 3804, 3816, 3828, 3840, 3852]
steps(hops, 'stone', -7, 0, note='stone to stone, arms out (landings on the beat)')
for f in hops: ev(f + 1, 'fx', 'stones-river', -18, 0, dur=0.3, fade=0.1, with_step=True,
                  note='water about the stone')
ev(3863, 'fx', 'splash', -2, 0, space='stream', pinned=True,
   note='the splash: his foot enters the water (picture re-keyed to 3863, a frame before the score\'s hit)')
ev(3863, 'fx', 'water-touch', -12, 0, pinned=True, note='the splash\'s water')
steps([3876], 'stone', -10, 0)
ev(3870, 'fx', 'wings-flap', -18, .4, dur=0.3, fade=0.1, note='the bird skims the water')
steps(grid(3888, 3924), 'gravel', -16, 0, note='he comes across to the far bank')
steps(grid(3936, 3948, 6) + grid(3960, 3996), 'grass', -15, 0, note='slowing to a walk into the gold')
steps(grid(4008, 4068), 'grass', -18, 0, note='the ridge against the dusk')
steps(grid(4080, 4164), 'grass', -21, 0, note='walking under the first star (off-frame feet)')
ev(4080, 'foley', 'cloth-move', -24, 0, dur=1.0, fade=0.4, note='linen as he looks up')
steps(grid(4176, 4212), 'grass', -22, 0, note='small under the sky')
ev(4256, 'foley', 'sit-grass', -10, 0, note='he sits')
ev(4276, 'foley', 'cloth-move', -18, 0, dur=1.0, fade=0.3, note='leans back on his elbows')
ev(4290, 'foley', 'lie-grass', -10, 0, note='he lies back in the grass')
ev(4380, 'foley', 'cloth-move', -20, 0, dur=1.2, fade=0.4, note='he lifts a hand to the stars')
ev(4418, 'foley', 'cloth-move', -22, 0, dur=1.0, fade=0.4, note='the arm comes to rest')
ev(4436, 'foley', 'lie-grass', -26, 0, dur=0.8, fade=0.4, note='his head turns in the grass')

for f, g, p in [(4640, -10, -.2), (4688, -12, .2), (4748, -11, -.1), (4796, -12, .15), (4836, -10, 0)]:
    ev(f, 'amb', 'wave-a' if f % 96 else 'wave-b', g, p, hp=60, dur=4.5, fade=1.5, note='a wave rolls in and washes up')
ev(4720, 'foley', 'step:wetsand', -16, .1, note='his weight shifts on the wet sand')
ev(4772, 'foley', 'step:wetsand', -18, .1)
ev(4818, 'foley', 'cloth-move', -22, 0, dur=0.8, fade=0.3, note='the head lifts to the horizon')
ev(4860, 'fx', 'sea-swell', -13, 0, hp=70, dur=4.2, fade=1.2, fade_in=1.5, note='the sunrise swell (peaking on the disc, 4932)')
ev(4881, 'foley', 'swash-feet', -5, -.1, dur=3.2, fade=1.0, note='the swash over his feet')
ev(4932, 'fx', 'rise-air', -20, 0, rev=True, dur=1.6, fade=1.0, note='the light reaches him: a soft air bloom')
ev(4956, 'foley', 'cloth-move', -24, 0, dur=0.7, fade=0.3, note='the squint, the speck under the linen')
for f, side in ((5011, 'L'), (5034, 'R')):
    ev(f, 'foley', 'step:wetsand', -15 - (1.5 if side == 'L' else 0), (-.06, .06)[side == 'R'],
       note='he turns to face the sun: %s strike' % side)
ev(5035, 'foley', 'cloth-move', -18, 0, dur=1.2, fade=0.4, note='his arms open')
ev(5040, 'amb', 'wave-b', -9, .2, hp=60, dur=5.0, fade=2.0, note='a wave as the disc clears the sea')
ev(5110, 'amb', 'wave-a', -11, -.2, hp=60, dur=5.0, fade=2.0)
ev(5160, 'foley', 'sit-sand', -14, 0, rate=1.05, note='a hand back to the sand')
ev(5204, 'foley', 'sit-sand', -8, 0, note='he sits')
ev(5216, 'foley', 'cloth-move', -20, 0, dur=1.0, fade=0.3, note='arms round his knees')
ev(5180, 'amb', 'wave-b', -11, .1, hp=60, dur=5.0, fade=2.0)
for f in [5262, 5268, 5274]:
    ev(f, 'fx', 'wings-flap', -14, -.35, dur=0.2, fade=0.06, with_step=True, note='the bird glides in')
ev(5280, 'fx', 'bird-land', -6, -.3, with_step=True, note='it lands (the last statement)')
ev(5284, 'foley', 'cloth-move', -22, 0, dur=0.8, fade=0.3, note='he turns his head to it')
ev(5290, 'amb', 'wave-a', -11, 0, hp=60, dur=5.0, fade=2.0)
for f in [5340, 5352, 5370]:
    ev(f, 'fx', 'grip', -24, -.2, rate=1.8, dur=0.1, fade=0.03, note='the bird hops round (tiny feet on sand)')
ev(5390, 'amb', 'wave-b', -12, 0, hp=60, dur=5.0, fade=2.0)


ev(3204, 'fx', 'speck-flare', -16, 0, note='the speck glows and throws its rays')
ev(3216, 'fx', 'kintsugi', -20, -.1, slice=2, note='a first glint in the chest')
ev(3228, 'fx', 'kintsugi', -21, .1, slice=5)
ev(3222, 'foley', 'porcelain-creak', -20, .1, dur=0.5, fade=0.2, note='the arm lifts')
ev(3237, 'foley', 'porcelain-tap', -7, 0, note='the palm lands on the heart (contact 3236-3238)')
ev(3240, 'foley', 'heart-felt', -16, 0, slice=0, lp=500, note='the first felt heartbeat, as the palm settles')
for f, g in ((3264, -8), (3288, -8)):
    ev(f, 'foley', 'heart-felt', g, 0, slice=0, lp=500, note='the heartbeat under the palm (every 2 beats)')
for i, f in enumerate((3276, 3300)):
    ev(f, 'fx', 'kintsugi', -19, (-.15, .15)[i], slice=7 + i, note='gold under the fingers')
ev(3264, 'foley', 'porcelain-skin', -9, 0, dur=2.0, fade=0.6, fade_in=0.2, note='porcelain warming to skin')
ev(3312, 'foley', 'heart-felt', -14, 0, slice=0, lp=500, note='the heartbeat, receding')
ev(3336, 'foley', 'heart-felt', -20, 0, slice=0, lp=450)
ev(3312, 'amb', 'dust-gust', -14, -.3, hp=250, dur=4.0, fade=1.5, fade_in=0.8, note='wind across his face')
ev(3320, 'foley', 'grass-brush', -13, .3, dur=2.2, fade=0.8, note='seeds drifting past')
ev(3372, 'foley', 'grass-brush', -15, -.3, dur=1.6, fade=0.6, note='seeds')
ev(3338, 'foley', 'porcelain-skin', -8, 0, dur=1.1, fade=0.4, fade_in=0.15, note='the face turns from porcelain to skin')
ev(3356, 'fx', 'heal-gold', -20, 0, dur=1.0, fade=0.5, fade_in=0.1, note='the eyes open: a warm shimmer (~3360)')
ev(3384, 'foley', 'cloth-move', -18, 0, dur=0.8, fade=0.3, note='the head lifts in the linen collar')
ev(3408, 'foley', 'soil-fingers', -1, 0, dur=1.0, fade=0.3, note='fingers press into the soil')
ev(3422, 'foley', 'soil-fingers', -5, .1, rate=1.1, dur=0.6, fade=0.2, note='and press again')
ev(3434, 'foley', 'cloth-move', -11, 0, dur=1.0, fade=0.3, note='he rises')
ev(3446, 'foley', 'step:grass', -7, 0, note='a foot plants')
ev(3452, 'foley', 'step:grass', -9, 0, note='standing')
ev(3456, 'fx', 'speck-flare', -9, 0, note='the arms-up flare (the tutti)')
ev(3456, 'foley', 'cloth-move', -13, 0, dur=1.0, fade=0.3, note='arms up: linen')
ev(3508, 'foley', 'cloth-move', -13, 0, dur=1.2, fade=0.4, note='the arms lower out like wings')
ev(3510, 'foley', 'whoosh', -26, 0, rate=0.6, note='air under the arms')
ev(3532, 'foley', 'step:grass', -11, 0, note='weight settles')


CONTACT_SIDE = {'kneel': 'knee', 'palm-stone': 'hand', 'crack-touch': 'hand', 'water-touch': 'hand', 'bark-touch': 'hand',
                'porcelain-tap': 'hand', 'soil-fingers': 'hand', 'grips': 'hand', 'grip': 'hand', 'sit-grass': 'hips',
                'sit-sand': 'hips', 'lie-grass': 'hips', 'bird-land': 'bird', 'wings-flap': 'bird'}


def warn(msg):
    print('spot.py: WARNING ' + msg, file=sys.stderr)


FOOT_KITS = {'metal', 'shards', 'dust', 'mud', 'sand', 'stone', 'gravel', 'grass', 'run', 'wetsand', 'slowrun'}
CONTACT_SOUNDS = {'kneel', 'palm-stone', 'crack-touch', 'water-touch', 'bark-touch', 'porcelain-tap', 'soil-fingers',
                  'sit-grass', 'sit-sand', 'lie-grass', 'grips', 'grip'}
C1O_HANDS = {'target:rung': ('grips', -4, dict(slice='next', dur=0.3, fade=0.08)),
             'target:bar': ('grip', -6, dict(dur=0.5, fade=0.15)),
             'target:palm': ('porcelain-tap', -10), 'target:heap': ('shards-settle', -14, dict(dur=0.4, fade=0.2))}
for _k in list(C1O_HANDS): C1O_HANDS['note:' + _k[7:]] = C1O_HANDS[_k]
CONTACT_SPOT = {
    'C1o-01': ('metal', -8, -2, 'pit', C1O_HANDS), 'C1o-02': ('metal', -10, -3, 'shaft', C1O_HANDS),
    'C1o-03': ('metal', -10, -3, 'shaft', C1O_HANDS),
    'A1-02': ('dust', -9, -6, None, {}), 'A2-01': ('dust', -12, -8, None, {}), 'A2-02': ('dust', -20, -12, None, {}),
    'A3-01': ('mud', -9, -5, None, {}), 'A3-02': ('mud', -9, -6, None, {'knee': ('kneel', -8), 'hand': ('crack-touch', -6)}),
    'A4-01': ('mud', -14, -8, None, {'knee': ('kneel', -16)}), 'A4-02': ('dust', -18, -12, None, {}),
    'A4-03': ('dust', -17, -11, None, {}), 'A4-04': ('dust', -14, -9, None, {}),
    'B1-01': ('sand', -8, -7, 'ruins', {}), 'B1-02': ('sand', -10, -7, 'ruins', {}),
    'B2-01': ('sand', -8, -7, 'ruins', {'knee': ('kneel', -10), 'hand': ('palm-stone', -8)}),
    'B2-02': ('stone', -24, None, 'ruins', {'target:water': ('water-touch', -6), 'note:index': ('water-touch', -6),
                                            'target:stone': ('palm-stone', -10), 'hand': ('palm-stone', -10),
                                            'knee': ('kneel', -14)}),
    'A1-01': ('dust', -12, -8, None, {}),
    'B4-01': ('sand', -14, -12, 'ruins', {}), 'B4-02': ('sand', -14, -12, 'ruins', {}),
    'B4-03': ('sand', -14, -12, 'ruins', {}),
    'B3-01': ('sand', -15, -12, 'ruins', {}), 'B3-02': ('sand', -15, -12, 'ruins', {'hand': ('bark-touch', -3)}),
    'B5-01': ('gravel', -11, -14, None, {}), 'B5-02': ('gravel', -13, -14, None, {}), 'B5-03': ('grass', -14, -15, None, {}),
    'C1-01': ('grass', -12, -16, None, {}), 'C1-02': ('grass', -18, -16, None, {'hips': ('sit-grass', -10)}),
    'C2-01': ('grass', -14, None, None, {'hand': ('porcelain-tap', -7)}), 'C2-02': ('grass', -14, None, None, {}),
    'C2-03': ('grass', -14, None, None, {}),
    'C3-01': ('grass', -7, None, None, {'hand': ('soil-fingers', -1), 'knee': ('kneel', -14)}),
    'C3-02': ('grass', -11, None, None, {}), 'C3-03': ('grass', -12, None, None, {}),
    'C4a-01': ('slowrun', -6, None, None, {}), 'C4a-02': ('run', -12, None, None, {}),
    'C4b-01': ('stone', -7, None, 'stream', {}), 'C4b-02': ('gravel', -16, None, None, {}),
    'C4c-01': ('grass', -15, None, None, {}),
    'C5a-01': ('grass', -18, None, None, {}), 'C5a-02': ('grass', -21, None, None, {}), 'C5a-03': ('grass', -22, None, None, {}),
    'D1-02': ('wetsand', -16, None, None, {}), 'D1-03': ('wetsand', -24, None, None, {}),
    'D3-01': ('wetsand', -12, None, 'sea', {'hand': ('sit-sand', -15, dict(dur=0.45, fade=0.2)), 'hips': ('sit-sand', -8)}),
    'D3-02': ('wetsand', -18, None, 'sea', {'hand': ('sit-sand', -16, dict(dur=0.45, fade=0.2)), 'hips': ('sit-sand', -10),
                                            'bird': ('bird-land', -6, dict(layer='fx', pan=.3))}),
    'D3-03': ('wetsand', -20, None, 'sea', {'hand': ('sit-sand', -18, dict(dur=0.45, fade=0.2)), 'hips': ('sit-sand', -12)}),
}
CONTACT_SURFACE = {'B2-01': [(2120, 'stone')],
                   'C4b-01': [(0, 'stone'), (3860, 'splash'), (3872, 'gravel'), (3880, 'dust')]}
SURFACE_ALIAS = {'heap': 'shards', 'water': 'splash', 'river': 'splash', 'bank': 'dust', 'soil': 'dust', 'earth': 'dust', 'rock': 'stone'}
CDIR = os.environ.get('SFX_CONTACTS') or os.path.join(HERE, '..', 'contacts')
def continues_walk(c, k):
    i = [cc for cc, a, b in CUTS].index(c)
    pf = os.path.join(CDIR, CUTS[i - 1][0] + '.json') if i else None
    if not pf or not os.path.exists(pf): return False
    prev = [q for q in json.load(open(pf)) if q.get('kind') == 'strike' and q.get('side') in ('L', 'R')]
    return bool(prev) and prev[-1]['side'] != k['side'] and k['frame'] - prev[-1]['frame'] >= 6


def knee_lift(c, k, kit, KS):
    last = next(b for cc, a, b in CUTS if cc == c)
    e = k.get('end')
    if e is None or e == last or e + 1 > 5471: return
    if any(q.get('side') == 'knee' and e < q['frame'] <= e + 8 for q in KS): return
    f = e + 1
    if CONTACT_AUDIBLE.get(cut_of(f), {'knee': 1}).get('knee', 0) <= 0: return
    kw = dict(cut=cut_of(f), lift_of=c, contact=True, note='the knee lifts (contacts/%s.json knee end %d)' % (c, e))
    ev(f, 'foley', 'kneel', -16, 0, rate=1.35, lp=3000, dur=0.35, fade=0.18, **kw)
    if kit in ('dust', 'mud', 'sand', 'wetsand', 'gravel'):
        ev(f, 'foley', 'dust-settle', -24, 0, dur=0.5, fade=0.3, **kw)
    elif kit in ('grass', 'run', 'slowrun'):
        ev(f, 'foley', 'grass-brush', -22, 0, dur=0.4, fade=0.25, **kw)
    if f >= 3168:
        ev(f, 'foley', 'cloth-move', -24, 0, dur=0.5, fade=0.25, **kw)


def held_at_open(k):
    note = k.get('note') or ''
    return 'when the cut opens' in note or 'planted when' in note


def match_keys(k, extra):
    note, t = k.get('note') or '', str(k.get('target') or '')
    keys = ['target:' + t, 'target:' + t.split()[0]] if t.split() else []
    known = any(q in extra for q in keys) or target_touch(k) is not None
    notes = [] if known else ['note:' + w for w in note.replace(',', ' ').split()] + [note]
    return keys + notes + [k.get('side')]


def limb(k):
    side, w = k.get('side'), (k.get('note') or '').split()
    if k.get('limb'): return side + ':' + str(k['limb'])
    return side if side in ('L', 'R') else side + ':' + (w[0] if w and w[0] in ('L', 'R') else '?')


def target_touch(k):
    side, t = k.get('side'), k.get('target')
    if not t or side in ('L', 'R'): return None
    if side == 'knee': return ('kneel', -10)
    if t == 'body': return ('porcelain-tap', -16) if k['frame'] < 3168 else ('cloth-move', -18, dict(dur=0.5, fade=0.25))
    pat = dict(dur=0.45, fade=0.2)
    return {('hand', 'stone'): ('palm-stone', -8), ('hand', 'sand'): ('sit-sand', -14, pat), ('hand', 'water'): ('water-touch', -6),
            ('hand', 'grass'): ('sit-grass', -14, pat), ('hand', 'bark'): ('bark-touch', -3), ('hips', 'sand'): ('sit-sand', -8), ('hips', 'grass'): ('sit-grass', -10),
            ('hips', 'stone'): ('sit-sand', -10)}.get((side, t))


def default_touch(side, kit, g):
    soft = 'sit-grass' if kit in ('grass', 'run') else 'palm-stone' if kit in ('stone', 'gravel', 'metal', 'shards') \
        else 'sit-sand'
    return {'knee': ('kneel', g - 2), 'hand': (soft, g - 4, dict(dur=0.45, fade=0.2)), 'hips': ('sit-grass' if soft == 'sit-grass' else
                                                                       'sit-sand', g)}.get(side)


CONTACT_KEEP = {'B2-01': {'knee'}, 'D3-02': {'bird'}}
CONTACT_FX = {
    'B2-02': {k: [('ripples', -11, 1, False, dict(space='ruins', dur=2.4, fade=0.8)),
                  ('drip', -14, 1, True, dict(space='ruins'))]
              for k in ('target:water', 'note:index')},
    'C4b-01': {'foot:stone': [('stones-river', -18, 1, False, dict(dur=0.3, fade=0.1))]},
    'D3-02': {'bird': [('wings-flap', -14, off, False, dict(pan=.35, dur=0.2, fade=0.06)) for off in (-18, -12, -6)]
              + [('grip', -24, 1, False, dict(pan=.3, rate=1.8, dur=0.1, fade=0.03))]},
}
HAND_LIFT = {'C3-01': ('soil-fingers', -6, dict(dur=0.6, fade=0.3))}
CONTACT_AUDIBLE = {'D1-03': {}, 'D3-03': {'hand': 1}}
CONTACT_CUTS = sorted(f[:-5] for f in os.listdir(CDIR) if f.endswith('.json')) if os.path.isdir(CDIR) else []
missing = [c for c in CONTACT_CUTS if c not in CONTACT_SPOT]
if missing:
    sys.exit('spot.py: no spotting rule (CONTACT_SPOT) for contacts/%s.json' % ', '.join(missing))
for c in CONTACT_CUTS:
    kit, g, porc, space, extra = CONTACT_SPOT[c]
    keep, removed = [], []
    for e in EV:
        if e['cut'] != c or e['layer'] not in ('foley', 'fx'): keep.append(e); continue
        contact = (e['sound'].startswith('step:') or e['sound'] in CONTACT_SOUNDS or e.get('with_step')) \
            and not e.get('pinned') and not e.get('lift_of')
        (removed if contact else keep).append(e)
    EV[:] = keep
    KS = json.load(open(os.path.join(CDIR, c + '.json')))
    sides = {k.get('side') for k in KS if k.get('kind') != 'toe-off'}
    for e in removed:
        side = CONTACT_SIDE.get(e['sound'])
        if side == 'knee' and any(q.get('lift_of') and q['cut'] == c and abs(q['frame'] - e['frame']) <= 12 for q in EV):
            continue
        if side and side not in sides:
            if side in CONTACT_KEEP.get(c, ()):
                e['note'] = (e.get('note') or '') + ' (kept until contacts has a %s)' % side
                EV.append(e)
                print('spot.py: kept %s at %g in %s until contacts/%s.json has a %s contact'
                      % (e['sound'], e['frame'], c, c, side), file=sys.stderr)
            else:
                warn('contacts/%s.json: removed %s at %g, the file has no %s contact' % (c, e['sound'], e['frame'], side))
    first, last = next((a, b) for cc, a, b in CUTS if cc == c)
    for k in KS:
        if not first <= k['frame'] <= last:
            warn('contacts/%s.json: %s %s at %d is outside the cut (%d-%d)' % (c, k.get('side'), k.get('kind'),
                                                                            k['frame'], first, last))
        elif k.get('kind') == 'strike' and k.get('side') in ('L', 'R') and k['frame'] - first <= 4 \
                and not held_at_open(k) and not continues_walk(c, k) \
                and not any(held_at_open(q) and q.get('side') in ('L', 'R') for q in KS):
            warn('contacts/%s.json: %s strike at %d is within 4 frames of the cut\'s first frame (%d): probably a foot '
                 'already down' % (c, k['side'], k['frame'], first))
    last_touch, slice_no = {}, {}
    audible = dict(CONTACT_AUDIBLE[c]) if c in CONTACT_AUDIBLE else None
    for i, k in enumerate(KS):
        side, note = k.get('side'), k.get('note') or ''
        if audible is not None:
            if k.get('kind') in ('toe-off', 'planted') or held_at_open(k) or audible.get(side, 0) <= 0: continue
            audible[side] -= 1
        brush = side == 'knee' and k.get('end') is not None and k['end'] - k['frame'] < 8
        if side == 'knee' and not brush:
            knee_lift(c, k, kit, KS)
        if side == 'hand' and c in HAND_LIFT and k.get('end') is not None and k['end'] < last:
            sound, sg, xkw = HAND_LIFT[c]
            pair = any(e.get('hand_lift') and e['cut'] == c and abs(e['frame'] - (k['end'] + 1)) <= 2 for e in EV)
            ev(k['end'] + 1, 'foley', sound, sg - (6 if pair else 0), 0, cut=c, contact=True, hand_lift=True,
               note='the hand leaves the ground (contacts/%s.json hand end %d)' % (c, k['end']), **xkw)
        if k.get('kind') in ('toe-off', 'planted') or held_at_open(k): continue
        keys = match_keys(k, extra)
        if side not in ('L', 'R'):
            lk = (limb(k), k.get('target') or '')
            gap = k['frame'] - last_touch.get(lk, -999)
            last_touch[lk] = k['frame']
            if gap < 8: continue
            resettle = gap < 24
        else:
            resettle = False
            prev, prev_end = last_touch.get(('foot', side), (-999, None))
            last_touch[('foot', side)] = (k['frame'], k.get('end'))
            if k['frame'] - prev < 8:
                released = (prev_end is not None and prev_end < k['frame']) or any(
                    q.get('kind') == 'toe-off' and q.get('side') == side and prev < q['frame'] <= k['frame'] for q in KS)
                if released:
                    warn('contacts/%s.json: %s strike at %d only %d frames after the same foot\'s %d (released in '
                         'between): both played' % (c, side, k['frame'], k['frame'] - prev, prev))
                else:
                    warn('contacts/%s.json: %s strike at %d only %d frames after the same foot\'s %d with no release: '
                         'played once' % (c, side, k['frame'], k['frame'] - prev, prev))
                    continue
        if side == 'hand':
            snd = next((extra[q] for q in keys[:-1] if q in extra), None) or target_touch(k) or extra.get(side)
        elif brush:
            keys = [side]
            snd = ('porcelain-tap', -22) if k['frame'] < 3168 else ('cloth-move', -24, dict(dur=0.3, fade=0.15))
        else:
            keys = [side]
            snd = extra.get(side) or (target_touch(k) if side not in ('L', 'R') else None)
        snd = snd or default_touch(side, kit, g)
        if snd is None and side not in ('L', 'R'):
            print('spot.py: contacts/%s.json frame %s: unknown side %r, not placed' % (c, k['frame'], side), file=sys.stderr)
            continue
        kw = dict(cut=c, note='measured contact: %s %s %s' % (side, k.get('kind'), note), contact=True)
        if k.get('end') is not None: kw['end'] = k['end']
        if space: kw['space'] = space
        if snd:
            sound, sg = snd[:2]
            if len(snd) > 2: kw.update(snd[2])
            if kw.get('slice') == 'next':
                kw['slice'] = slice_no[sound] = slice_no.get(sound, -1) + 1
            if sound.startswith('step:'):
                ev(k['frame'], 'foley', sound, sg, 0, porc=porc, **kw) if porc is not None else \
                    ev(k['frame'], 'foley', sound, sg, 0, **kw)
            else:
                pair = any(e.get('contact') and e['cut'] == c and e['sound'] == sound and abs(e['frame'] - k['frame']) <= 2
                           for e in EV)
                layer, p = kw.pop('layer', 'foley'), kw.pop('pan', 0)
                ev(k['frame'], layer, sound, sg - (8 if resettle else 0) - (6 if pair else 0), p, **kw)
        elif side in ('L', 'R'):
            if porc is not None: kw['porc'] = porc
            t = (str(k.get('target') or '').split() or [None])[0]
            t = SURFACE_ALIAS.get(t, t)
            fk = note if note in FOOT_KITS else t if t in FOOT_KITS or t == 'splash' else \
                next((sk for f0, sk in reversed(CONTACT_SURFACE.get(c, [])) if k['frame'] >= f0), kit)
            if fk == 'splash':
                continue
            if fk == 'slowrun':
                slowmo_landing(k['frame'], **kw); continue
            graze = k.get('end') is not None and k['end'] - k['frame'] <= 2 and k['end'] < last
            ev(k['frame'], 'foley', 'step:' + fk, g - (1.5 if side == 'L' else 0) - (8 if graze else 0),
               (-.06, .06)[side == 'R'], **kw)
        fx = CONTACT_FX.get(c, {})
        fkeys = keys + (['foot:' + fk, 'foot'] if side in ('L', 'R') else [])
        for snd2, g2, off, at_end, kw2 in next((fx[q] for q in fkeys if q in fx), []):
            if at_end:
                if k.get('end') is None or k['end'] >= last: continue
                f2 = k['end'] + off
            else:
                f2 = k['frame'] + off
            kw2 = dict(kw2)
            ev(f2, 'fx', snd2, g2, kw2.pop('pan', 0), cut=c, contact=True, with_step=True,
               note='with the measured %s %s' % (side, 'lift' if at_end else 'contact'), **kw2)
def carried(e):
    for m in EV:
        if not (m.get('contact') and m['layer'] == 'foley' and m['sound'].startswith('step:')) or m['cut'] == e['cut']:
            continue
        m_last = next(b for cc, a, b in CUTS if cc == m['cut'])
        if 0 < e['frame'] - m['frame'] <= 4 and m.get('end') is not None and m['end'] > m_last and m['end'] >= e['frame']:
            return True
    return False


EV[:] = [e for e in EV if e.get('contact') or not e['sound'].startswith('step:') or not carried(e)]
EV.sort(key=lambda e: (e['frame'], e['layer']))
doc = {
    'about': 'NOISE v4 sound effects: every event of the effects layer (spot.py writes it, build_sfx.py mixes it).',
    'fps': 24, 'bpm': 120, 'frame_samples': 2000,
    'contact_cuts': CONTACT_CUTS,
    'rests': [[1653, 1677]], 'freeze': [432, 480],
    'events': EV,
}
path = os.environ.get('SFX_CUES_OUT') or os.path.join(HERE, '..', 'sfx-cues.json')
tmp = path + '.tmp%d' % os.getpid()
with open(tmp, 'w') as f:
    json.dump(doc, f, indent=0)
os.replace(tmp, path)
n = {}
for e in EV: n[e['layer']] = n.get(e['layer'], 0) + 1
print(path, len(EV), n)
