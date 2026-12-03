import json


STRIKES = __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'strikes')


def strikes(cid):
    return [tuple(x) for x in json.load(open(__import__('os').path.join(STRIKES, cid + '.json')))['strikes']]


def cycle_segments(clip, T, film, steady, tail=None, head=None, blend_from_prev=True):
    Ts = [(t, s) for t, s in T if steady[0] - 1e-6 <= t <= steady[1] + 1e-6]
    segs, cur, j = [], None, 0
    for k, (f, foot) in enumerate(film):
        if cur is None or j >= len(Ts) or Ts[j][1] != foot:
            j = next(i for i, (t, s) in enumerate(Ts) if s == foot and (cur is None or i >= 1))
            cur = {'clip': clip, 'keys': []}
            if k and segs:
                pf = film[k - 1][0]
                cur['keys'].append([pf, Ts[j - 1][0]])
                cur['blend'] = [pf - 2, f - 2]
            elif head:
                cur['keys'] += head
            segs.append(cur)
        cur['keys'].append([f, Ts[j][0]])
        j += 1
    if tail:
        cur['keys'] += tail
    return segs


def loco(film, frames, blend=None, start=False, stop=False, style='walk', **kw):
    d = {'loco': dict({'frames': list(frames), 'strikes': [[f, s] for f, s in film], 'start': start, 'stop': stop,
                       'style': style}, **kw)}
    if blend:
        d['blend'] = list(blend)
    return d


def write(name, actions):
    json.dump({'file': name, 'actions': actions}, open(name + '.json', 'w'), indent=1)


