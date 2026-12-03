import hashlib, os, subprocess, sys, tempfile
import numpy as np
sys.argv = ['x']; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import build_sfx as B
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, 'mix.wav')
    B.write24(path, np.zeros((4800, 2), np.float32) + .1)
    old = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    fail = os.path.join(d, 'ffmpeg-fail'); open(fail, 'w').write('#!/bin/sh\necho partial > "${@: -1}"\nexit 1\n')
    os.chmod(fail, 0o755)
    B.FFMPEG = fail
    try:
        B.write24(path, np.zeros((4800, 2), np.float32)); raise SystemExit('a failed encode did not raise')
    except subprocess.CalledProcessError:
        pass
    assert hashlib.sha256(open(path, 'rb').read()).hexdigest() == old, 'the old WAV changed'
    assert sorted(os.listdir(d)) == ['ffmpeg-fail', 'mix.wav'], os.listdir(d)
print('write24 OK%s: failed encode raised, old WAV byte-identical, no temp left' % (' (-O)' if not __debug__ else ''))
