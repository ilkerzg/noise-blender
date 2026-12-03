import sys; sys.path.insert(0, '.')
from compose import loco, write
ST = '~/Movies/fal-studio/scene/noise/opening/blender/sets/night/staging.json'
film = [(4008 + 12 * k, 'R' if k % 2 == 0 else 'L') for k in range(21)]
segs = [loco(film, [4008, 4223], style='walk')]
write('C5a', [{"name": "C5a", "frames": [4008, 4223], "q": .87, "h": .74, "twos": False, "segments": segs, "straighten": 48,
  "staging": {"file": ST, "shot": "C5a"}, "face_path": True,
  "head_look": {"keys": [[4064, 15.5, -42.6, 22.7], [4204, 15.5, -42.6, 22.7]], "spine": .3,
                "w": [[4064, 0], [4088, 1], [4178, 1], [4204, 0]]},
  "meta": {"beats": {"steps": "R heel 4008, a step every 12 f", "look up to the evening star (up 25, left 20)": "4068-4088, holds through C5a-02, back 4180-4204"}}}])
write('C5e', [{"name": "C5e", "frames": [4416, 4463], "q": .95, "h": .9, "turn": 0,
  "segments": [{"clip": "c5-hand-s29", "keys": [[4416, 4.5], [4440, 5.95]]}],
  "tweaks": [{"joints": {"Neck": .4, "Head": .6}, "axis": [0, 0, 1], "deg": [[4436, 0], [4452, -10]]},
             {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[4436, 0], [4452, 4]]}],
  "meta": {"beats": {"right arm comes down to rest": "4416-4434", "head turns ~10 to his right, chin down (eyes lead: gaze)": "4436-4452"}}}])
write('C5d', [{"name": "C5d", "frames": [4464, 4607], "q": .97, "h": .94, "turn": 0,
  "segments": [{"clip": "c5-hand-s29", "keys": [[4464, 6.0], [4607, 6.0]]}],
  "tweaks": [{"joints": {"Neck": .4, "Head": .6}, "axis": [0, 0, 1], "deg": [[4464, -10], [4486, -10], [4540, -14]]},
             {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[4464, 4], [4540, 5]]}],
  "meta": {"beats": {"lying, continues C5e (head to the first light)": "4464-4607",
                     "slow small smile": "4470-4500", "head settles towards the light": "4486-4540"},
           "staging": "at C5e's spot: same CHAR_ROOT as C5e (lying, rig-local feet at the origin)"}}])
