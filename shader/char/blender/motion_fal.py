import json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MOTION = os.path.join(HERE, '..', 'motion')
LIB = os.path.join(MOTION, 'library.json')
EP = 'fal-ai/hunyuan-motion'
PRICE = 0.08


def parse(path):
    s = open(path).read()
    return json.JSONDecoder().raw_decode(s[s.index('{'):])[0]


def load_lib():
    return json.load(open(LIB)) if os.path.exists(LIB) else {'endpoint': EP, 'fps': 30, 'clips': []}


def save_lib(lib):
    json.dump(lib, open(LIB, 'w'), indent=1)


def pending(batch):
    lib = load_lib()
    have = {c['id'] for c in lib['clips'] if os.path.exists(os.path.join(MOTION, 'raw', c['id'] + '.fbx'))}
    return [b for b in batch if b['id'] not in have][:8]


def requests(batch, ids_path=None):
    reqs = []
    chunk = pending(batch)
    if ids_path:
        json.dump([b['id'] for b in chunk], open(ids_path, 'w'))
    for i, b in enumerate(chunk):
        inp = {'prompt': b['prompt'], 'duration': b['duration'], 'seed': b['seed'], 'output_format': 'fbx'}
        if 'guidance_scale' in b: inp['guidance_scale'] = b['guidance_scale']
        reqs.append({'index': i, 'endpoint_id': EP, 'input': inp})
    if reqs: print(json.dumps({'requests': reqs}))


def jobs(sub):
    print(json.dumps({'jobs': [{x: j[x] for x in ('index', 'endpoint_id', 'request_id', 'status_url', 'response_url')}
                               for j in sub['jobs']], 'timeout_seconds': 40}))


def record(batch, w, ids_path=None):
    if ids_path and os.path.exists(ids_path):
        byid = {b['id']: b for b in batch}
        chunk = [byid[i] for i in json.load(open(ids_path))]
    else:
        chunk = pending(batch)
    lib = load_lib()
    if not w.get('all_terminal'):
        print('NOT TERMINAL'); sys.exit(3)
    for j in w['jobs']:
        b = chunk[j['index']]
        res = j.get('result') or {}
        url = (res.get('fbx_file') or {}).get('url')
        if not url:
            print('FAILED', b['id'], json.dumps(j)[:400]); continue
        urllib.request.urlretrieve(url, os.path.join(MOTION, 'raw', b['id'] + '.fbx'))
        entry = {'id': b['id'], 'shot': b['shot'], 'prompt': b['prompt'], 'seed': b['seed'],
                 'duration': b['duration'], 'guidance_scale': b.get('guidance_scale', 5), 'source_url': url,
                 'request_id': j['request_id'], 'cost_usd': PRICE, 'notes': b.get('notes', '')}
        lib['clips'] = [c for c in lib['clips'] if c['id'] != b['id']] + [entry]
        save_lib(lib)
        print('OK', b['id'], url)
    print('spend so far: $%.2f (%d clips)' % (sum(c.get('cost_usd', 0) for c in lib['clips']), len(lib['clips'])))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'requests': requests(json.load(open(sys.argv[2])), sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == 'jobs': jobs(parse(sys.argv[2]))
    elif cmd == 'record': record(json.load(open(sys.argv[2])), parse(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
