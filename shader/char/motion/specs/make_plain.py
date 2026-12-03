import os, sys; sys.path.insert(0, '.')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'blender', 'sets', 'plain'))
import plainlib
from compose import loco, write
def alt(f0, n, first='L', step=12):
    return [(f0 + step * k, first if k % 2 == 0 else ('R' if first == 'L' else 'L')) for k in range(n)]
def path(f0, f1, d0, d1, ramp=(.25, .65, .9)):
    n = (f1 - f0) // 12
    w = list(ramp) + [1.] * (n - 2 * len(ramp)) + list(ramp[::-1])
    tot = sum(w); d, keys = d0, [[f0, 0., -d0]]
    for i, x in enumerate(w):
        d += (d1 - d0) * x / tot; keys.append([f0 + 12 * (i + 1), 0., -d])
    return keys
segs = [{"clip": "mocap:cmu/69_16:m", "keys": [[1152, 0.0], [1158, 0.05], [1194, 1.0], [1256, 1.3]]}]
segs.append(loco(alt(1272, 15, 'L', 18) + [(1542, 'R')], [1246, 1550], blend=[1246, 1266], start=True, stop=True,
                 style='upright', h=1., stride_weight=25.))
segs.append({"clip": "mocap:cmu/23_03:m", "keys": [[1544, 0.3], [1556, 0.75], [1572, 1.9], [1636, 3.95], [1656, 4.95],
                                                   [1664, 5.2]], "blend": [1542, 1552]})
segs.append(loco(alt(1680, 10, 'L', 16) + [(1836, 'L')], [1654, 1850], blend=[1656, 1672], start=True, stop=True,
                 style='upright', h=1., stride_weight=25.))
segs.append({"clip": "a4-breath-s29", "keys": [[1840, 0.3], [1919, 3.6]], "blend": [1836, 1850]})
KNEEL = .12
pxy = [[1152, 0., -2.4], [1254, 0., -2.4]] + path(1254, 1542, 2.4, 12.3 + KNEEL)[1:] + [[1640, 0., -12.3 - KNEEL],
      [1656, 0., -12.6]] + path(1656, 1836, 12.6, 19.8)[1:] + [[1919, 0., -19.8]]
gx = [round(-1. + .1 * i, 2) for i in range(21)]
gy = [round(-23. + .1 * j, 2) for j in range(231)]
grid = {"x": gx, "y": gy, "z": [[round(float(plainlib.terrain_at(-x, -y)), 4) for x in gx] for y in gy]}
L, R = 'L_', 'R_'
tw = [
  {"joints": {"Neck": .4, "Head": .6}, "axis": [0, 0, 1], "deg": [[1152, -10], [1240, -10], [1258, 0]]},
  {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[1172, 0], [1186, -12], [1230, -12], [1250, -2]]},
  {"joints": {"Spine1": .3, "Spine2": .35, "Spine3": .35}, "axis": [1, 0, 0], "deg": [[1262, 0], [1278, -8], [1528, -8], [1544, 0], [1668, 0], [1684, -8], [1832, -8], [1846, 0]]},
  {"joints": {"Pelvis": 1.}, "axis": [1, 0, 0], "deg": [[1544, 0], [1556, -14], [1564, -10], [1572, 0], [1590, 22], [1626, 22], [1640, 0]]},
  {"joints": {"Spine1": .35, "Spine2": .35, "Spine3": .3}, "axis": [1, 0, 0], "deg": [[1544, 0], [1556, -24], [1580, -24], [1594, -30], [1626, -30], [1640, 0]]},
  {"joints": {"Spine1": .35, "Spine2": .35, "Spine3": .3}, "axis": [0, 1, 0], "deg": [[1572, 0], [1590, 18], [1626, 18], [1640, 0]]},
  {"joints": {R + "Hip": 1.}, "axis": [0, 1, 0], "deg": [[1566, 0], [1586, -20], [1628, -20], [1642, 0]]},
  {"joints": {"Neck": .5, "Head": .5}, "axis": [0, 1, 0], "deg": [[1598, 0], [1608, 10], [1622, 10], [1632, 0]]},
  {"joints": {"Spine2": .5, "Spine3": .5}, "axis": [1, 0, 0], "deg": [[1840, 0], [1860, -4], [1884, 0]]},
  {"joints": {"Neck": .5, "Head": .5}, "axis": [1, 0, 0], "deg": [[1840, 0], [1862, -8], [1919, -6]]},
  {"joints": {L + "Shoulder": 1.}, "axis": [0, 1, 0], "pre": True, "deg": [[1852, 0], [1866, -12], [1878, -10]]},
  {"joints": {R + "Shoulder": 1.}, "axis": [0, 1, 0], "pre": True, "deg": [[1852, 0], [1866, 12], [1878, 10]]}]
actA = {"name": "A", "frames": [1152, 1919], "q": .1, "h": 0., "twos": False, "segments": segs, "path_xy": pxy,
  "ground": {"grid": grid},
  "upright": {"frames": [[1268, 1532], [1676, 1838]], "knee": 8},
  "hips_offset": [[1562, 0., 0., 0.], [1584, 0., .30, -.11], [1604, 0., .30, -.12], [1626, 0., .30, -.16], [1638, 0., 0., 0.]],
  "straighten": 48, "free": [[1640, 1660, "L"]], "plant": [[1556, 1638, "L"], [1554, 1668, "R"]], "preview_frames": [1212, 1232, 1272, 1320, 1560, 1572, 1596, 1700], "tweaks": tw,
  "layers": [{"clip": "mocap:cmu/15_07", "keys": [[1206, 1.3], [1232, 1.85], [1250, 2.55], [1268, 3.3]], "replace": True,
              "joints": [R + "Collar", R + "Shoulder", R + "Elbow", R + "Wrist"], "weight": [[1204, 0], [1212, 1], [1262, 1], [1272, 0]]},
             {"clip": "mocap:cmu/77_08", "keys": [[1540, 1.2], [1580, 2.3], [1596, 2.75], [1626, 3.05], [1640, 3.5]], "replace": True,
              "joints": [L + "Collar", L + "Shoulder", L + "Elbow", L + "Wrist"], "weight": [[1540, 0], [1550, 1], [1634, 1], [1644, 0]]}],
  "head_look": {"keys": [[1544, .1, -12.9, 0.], [1640, .12, -12.885, 0.]], "w": [[1540, 0], [1556, 1], [1580, 1], [1592, .55], [1626, .55], [1632, 1], [1646, 0]],
                "keep_roll": .6, "spine": 0.},
  "meta": {"beats": {"A1 turns from facing (-.96,.27) to square +Y": "1158-1256 (head leads 10 deg)", "head lifts to the line": "1172-1186",
                     "right arm reaches to the light, open palm": "rises 1206-1232, holds to 1250, lowers to 1268",
                     "walk 1": "from rig (0, -2.4): L 1272 + 18 f ... L 1524, R 1542 closes at the crack (12.3 m)",
                     "kneels (left knee)": "1550-1586, knee down ~1586", "left hand reaches to the crack": "1580-1594",
                     "fingertip on the crack": 1596, "head tilt": "1600-1626", "withdraw": "1626-1640", "rises": "1636-1656",
                     "walk 2": "L 1680 + 16 f ... R 1824, L closes on the crest 1836 (19.8 m)", "breath": "1846-1884",
                     "arms open a little": "1852-1878"},
           "contacts": "ankles/knee/fingertip targets from STAGING_A.md; IK the knee (-.085,12.44) and fingertip (-.12,12.81) in your shot if they must hit exactly"}}
write('A', [actA])
