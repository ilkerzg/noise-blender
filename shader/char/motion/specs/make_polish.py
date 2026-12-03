import json
import numpy as np, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def sun_dir(az_right_deg, el=0.):
    a = math.radians(az_right_deg)
    return ['dir', round(-math.sin(a) * math.cos(el), 4), round(-math.cos(a) * math.cos(el), 4), round(math.sin(el), 4)]


def flat_grid(half=2.0, z=0.):
    xs = [round(-half + k * half / 2., 3) for k in range(5)]
    return {'x': xs, 'y': xs, 'z': [[z] * len(xs) for _ in xs]}


def at(f, look):
    return [f] + list(look)


def sea_terrain(shot, half=2.0, step=.1):
    sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '..', 'blender', 'sets', 'sea'))
    import seaworld as W
    pos, yaw = {'D3': (W.shore_pos(3.8), W.D3_YAW), 'D2': (W.shore_pos(2.0), W.D2_YAW0),
                'D1': (W.shore_pos(2.0), W.D2_YAW0)}[shot]
    P = W.bl(pos)
    rz = W.rig_yaw_bl(yaw)
    n = int(round(2 * half / step)) + 1
    xs = [round(-half + i * step, 4) for i in range(n)]
    z = [[round(float(W.sand1(P[0] + math.cos(rz) * x - math.sin(rz) * y,
                               -(P[1] + math.sin(rz) * x + math.cos(rz) * y))) - pos[1], 4) for x in xs] for y in xs]
    return {'x': xs, 'y': xs, 'z': z}


def D1():
    ahead = lambda d, x=0., z=-.9: ['bone', 'root', x, -d, z]
    horizon = sun_dir(30, .012)
    look = [at(4608, ahead(3.0, -1.2)), at(4632, ahead(3.6, -.6)), at(4652, ahead(2.6, -1.4)), at(4676, ahead(4.5, -.4)),
            at(4700, ahead(6., -2.0, -.85)), at(4712, [-.3, -1.4, 0.]), at(4730, [-.3, -1.2, 0.]), at(4746, [-.2, -1.1, 0.]),
            at(4756, [-.5, -4., .4]), at(4774, [-.6, -8., .95]), at(4796, [-.9, -8.2, 1.]), at(4806, [-1.2, -8., 1.05]),
            at(4815, horizon), at(4836, sun_dir(27, .015)), at(4843, horizon)]
    return {'h': 1., 'seed': 11, 'micro': .5,
            'breath': [[4608, 19, .55], [4790, 20, .6], [4806, 14, .75], [4847, 11, .7]],
            'gasps': [[4812, .85]],
            'blinks': {'rate': 15, 'at': [4612, 4703, 4752, 4826], 'avoid': [[4813, 4823], [4828, 4847]]},
            'look': look,
            'props': {'jaw': [[4806, 0], [4816, .05], [4840, .03]]},
            'brows': [[4810, 0], [4830, .3], [4847, .25]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4608, 1]], 'life': 1}],
            'ground_feet': {'grid': sea_terrain('D1'), 'sink': .006},
            'pin_feet': {}}


def D2():
    sun = lambda el=.005, off=0.: sun_dir(70 + off, el)
    look = [at(4848, [.05, -.9, 0.]), at(4861, [-.25, -1.3, 0.]), at(4874, [.1, -.55, 0.]),
            at(4883, [.02, -.22, 0.]),
            at(4899, [.14, -.34, 0.]), at(4911, [-.05, -.28, 0.]), at(4921, [-.35, -1.5, 0.]),
            at(4931, [-1.4, -1.6, -.02]),
            at(4936, sun(.0)), at(4962, sun(.004, -3)), at(4972, sun(.006)),
            at(4994, sun(.004, 6)), at(5002, sun(.008)),
            at(5044, sun(.01, -2.5)), at(5052, sun(.012)),
            at(5074, sun(-.07, -1)),
            at(5084, sun(.014)), at(5112, sun(.02, 2)), at(5122, sun(.02))]
    return {'h': 1., 'seed': 5,
            'breath': [[4848, 12, .45], [4878, 12, .45], [4884, 30, .8], [4904, 22, .7], [4922, 14, .55],
                       [4940, 8, .9], [4990, 9, .8], [5028, 8, 1.], [5064, 10, .85], [5135, 10, .8]],
            'gasps': [[4881, .95], [4938, .8], [5030, 1.]],
            'blinks': {'rate': 9, 'at': [4866, 4893, 4934, 5004, ['half', 5026], 5061, 5108],
                       'avoid': [[4938, 4960], [5064, 5100]]},
            'look': look,
            'props': {'squint': [[4936, 0], [4946, .6], [4958, .45], [4968, .28], [5040, .25], [5135, .22]],
                      'smile': [[4962, 0], [4974, .14], [5010, .1], [5066, .1], [5110, .2], [5135, .22]],
                      'jaw': [[4936, 0], [4944, .09], [4985, .05], [5004, 0], [5028, 0], [5036, .07], [5070, .02]]},
            'brows': [[4876, 0], [4883, -.65], [4904, -.45], [4922, 0], [4936, 0], [4946, .55], [4970, .25],
                      [5030, .3], [5050, .45], [5090, .2], [5135, .15]],
            'corners': [[4962, 0], [4972, .35], [5010, .2], [5070, .25], [5112, .5], [5135, .55]],
            'swallow': [4926, 5016],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4848, 1], [5030, 1], [5070, 0]], 'life': 1},
                        {'side': 'LR', 'pose': 'curl', 'w': [[4880, 0], [4884, .35], [4912, .3], [4924, 0]]},
                        {'side': 'LR', 'pose': 'open', 'w': [[5030, 0], [5052, .55], [5072, 1], [5135, 1]], 'life': 1.3,
                         'breath': .25}],
            'palm_up': [{'side': 'LR', 'w': [[5026, 0], [5060, .7], [5135, .65]], 'max': 60}],
            'ground_feet': {'grid': sea_terrain('D2'), 'sink': .006},
            'pin_feet': {'v_max': .02, 'z_tol': .045}}


def D3():
    bird = [.45, -.55, .09]
    look = [at(5136, [0., -1.8, 0.]), at(5146, [0., -1.3, 0.]), at(5162, [.2, -.7, 0.]), at(5176, [.5, .05, 0.]),
            at(5196, [0., -1.6, 0.]), at(5220, [.9, -3.2, .3]), at(5232, [3.4, -2.6, .5]), at(5259, [3.8, -2.2, .5]),
            at(5268, [.4, -8., .7]), at(5277, [1.229, -1.42, .564]), at(5281, [.981, -1.134, .388]),
            at(5285, [.778, -.906, .241]), at(5289, [.618, -.73, .124]), at(5293, [.505, -.608, .078]),
            at(5297, bird), at(5318, [.45, -.55, .12]), at(5338, [.47, -.56, .09]),
            at(5398, [.3, -6., .4]), at(5410, bird), at(5440, [.46, -.54, .09])]
    return {'h': 1., 'seed': 3, 'micro': .6,
            'breath': [[5136, 12, .6], [5170, 14, .8], [5200, 16, .85], [5230, 13, .75], [5262, 10, .7],
                       [5471, 9, .65]],
            'gasps': [[5198, .8], [5250, .85]],
            'blinks': {'rate': 10, 'at': [5139, 5180, 5228, 5250, 5270], 'avoid': [[5282, 5300], [5326, 5336]]},
            'look': look,
            'props': {'smile': [[5298, 0], [5314, .28], [5352, .25], [5380, .12], [5471, .1]],
                      'squint': [[5136, .15], [5228, .2], [5471, .15]]},
            'brows': [[5278, 0], [5286, .45], [5302, .3], [5340, .15], [5360, 0]],
            'corners': [[5298, 0], [5312, .45], [5352, .4], [5390, .2], [5471, .15]],
            'swallow': [5266],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[5136, 1]], 'life': 1}],
            'hands': [{'side': 'L', 'track': [[5186, .47, .09, .041], [5226, .47, .09, .041], [5231, .46, .25, .11],
                                              [5238, .44, .4, .054], [5471, .44, .4, .054]], 'lean_max': 7.,
                       'keys': [5176, 5186, 5476, 5477], 'point': 'palm', 'normal': [0, 0, 1], 'fingers': 'rest'},
                      {'side': 'R', 'track': [[5176, -.12, -.5, .32], [5182, -.11, -.44, .33], [5188, -.1, -.36, .32], [5196, -.12, -.24, .3],
                                              [5208, -.08, 0., .15], [5217, -.07, .24, .06], [5222, -.07, .3, .025], [5308, -.07, .3, .025], [5315, -.1, .06, .26],
                                              [5326, -.07, -.29, .4], [5471, -.07, -.29, .4]], 'lean_max': 5.,
                       'keys': [5164, 5174, 5476, 5477], 'point': 'palm', 'normal': [0, 0, 1], 'fingers': 'rest'}],
            'hand_ground': sea_terrain('D3'),
            'ground_feet': {'grid': sea_terrain('D3'), 'sink': .006},
            'pin_feet': {'v_max': .02, 'z_tol': .045, 'skip': [[5220, 5240, 'L'], [5240, 5262, 'R']]}}


BLEND = os.path.join(HERE, '..', '..', '..', '..', 'blender')


def nature_profile(shot):
    loc = json.load(open(os.path.join(BLEND, 'sets', 'nature', 'staging', shot + '.json')))['local']
    return [[d, z] for d, z in sorted({round(e['fwd_m'], 4): e['dz_m'] for e in loc}.items())]


def nature_grid(shot):
    pr = nature_profile(shot)
    ys = sorted({round(-d, 4) for d, z in pr})
    zf = {round(-d, 4): z for d, z in pr}
    xs = [-2., 0., 2.]
    return {'x': xs, 'y': ys, 'z': [[zf[y]] * 3 for y in ys]}


def night_grid(shot):
    return json.load(open(os.path.join(BLEND, 'sets', 'night', 'staging.json')))['shots'][shot]['ground']


def ahead(d, x=0., z=-.9):
    return ['bone', 'root', x, -d, z]


RUN = {'v_max': .6, 'z_tol': .05, 'win': 4}
FIT_RUN = {'floor': 'contacts', 'v_off': .35, 'z_in': .03, 'z_off': .05}


def C1():
    return {'h': .55, 'seed': 21,
            'breath': [[2976, 13, .6], [3060, 12, .7], [3167, 12, .6]], 'gasps': [[3066, .9, 10, 30]],
            'blinks': {'rate': 13}, 'micro': .8,
            'look': [at(2976, ahead(3.)), at(2996, ahead(2.2, -.4)), at(3012, ahead(1.4, -.5, -.5)),
                     at(3030, ahead(1.0, -.45, -.4)), at(3046, ahead(3.5, .3)), at(3060, ['head', 0, 16]),
                     at(3084, ['head', -6, 20]), at(3100, ['head', 4, 18]), at(3126, ahead(2.5)),
                     at(3140, ahead(.9, 0., -.9))],
            'props': {'smile': [[3064, 0], [3090, .12], [3130, .06]]},
            'brows': [[3058, 0], [3068, .4], [3110, .2], [3140, 0]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[2976, 1]], 'life': 1},
                        {'side': 'R', 'pose': 'open', 'w': [[3016, 0], [3026, 1], [3058, 1], [3066, 0]], 'life': 1.5}],
            'pin_feet': {}}


def C2():
    return {'h': .5, 'seed': 22,
            'breath': [[3168, 10, .5], [3236, 9, .6], [3264, 7, .8], [3311, 7, .8], [3360, 8, .8], [3407, 9, .7]],
            'gasps': [[3264, 1., 20, 30], [3352, 1., 18, 34]],
            'blinks': {'rate': 9, 'at': [3390], 'avoid': [[3168, 3372]]},
            'look': [at(3168, ['bone', 'bead', 0, -.02, 0]), at(3196, ['bone', 'bead', -.03, -.02, .02]),
                     at(3214, ['bone', 'bead', 0, -.02, 0]), at(3226, ['bone', 'wrist.R']),
                     at(3240, ['bone', 'bead', -.04, -.03, 0]), at(3290, ['bone', 'bead', -.01, -.02, -.01]),
                     at(3312, ['head', 0, -14]), at(3362, ['head', 2, -8]), at(3378, ['head', -3, 0]),
                     at(3394, ['head', -9, 8])],
            'brows': [[3168, .1], [3236, .3], [3290, .4], [3340, .2], [3362, .45], [3384, .2], [3404, .3]],
            'props': {'blink': [[3312, 1], [3357, 1], [3366, 0]],
                      'heart': [[3168, 0], [3237, 0], [3263, .08], [3264, .2], [3311, 1], [3407, 1]],
                      'smile': [[3372, 0], [3400, .12], [3407, .14]]},
            'swallow': [3248, 3340],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[3168, 1]], 'life': 1}],
            'hands': [{'side': 'R', 'bone': ['bead', -.075, -.024, -.006], 'normal': [0, -.97, .22],
                       'keys': [3221, 3237, 3374, 3396], 'point': 'palm', 'fingers': 'rest'}],
            'ground_feet': {'grid': flat_grid(), 'sink': -.0095, 'sides': 'L'}}


def C3():
    return {'h': .85, 'seed': 23,
            'breath': [[3408, 14, .6], [3430, 20, .9], [3456, 16, .8], [3500, 12, .7], [3546, 16, .8],
                       [3600, 18, .7], [3647, 18, .7]],
            'gasps': [[3416, .8, 6, 12], [3452, 1., 8, 22], [3500, .8, 10, 24]],
            'blinks': {'rate': 14, 'avoid': [[3456, 3470]]},
            'look': [at(3408, ahead(.45, 0., -.6)), at(3422, ahead(.5, .1, -.6)), at(3436, ahead(2.5, 0., -.6)),
                     at(3450, ['head', 0, 4]), at(3458, ['head', 0, 22]), at(3474, ['head', 4, 32]),
                     at(3490, ['head', -4, 28]), at(3506, ['head', 22, 4]), at(3520, ['head', -20, 4]),
                     at(3536, ['head', 0, 6]), at(3558, ['head', -28, 0]), at(3574, ['head', -30, 2]),
                     at(3590, ['head', -28, 2]), at(3604, ['head', -12, 4]), at(3614, ['head', 0, 4]),
                     at(3630, ['head', 4, 6])],
            'props': {'smile': [[3500, 0], [3530, .25], [3600, .4], [3630, .5], [3647, .5]],
                      'jaw': [[3452, 0], [3460, .14], [3478, .05], [3500, 0]]},
            'brows': [[3408, -.1], [3436, -.25], [3452, 0], [3460, .5], [3480, .35], [3540, .25], [3600, .4],
                      [3647, .35]],
            'corners': [[3520, 0], [3560, .4], [3600, .6], [3647, .6]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[3408, 1], [3458, 1], [3468, 0], [3550, 0], [3564, 1]],
                         'life': 1},
                        {'side': 'LR', 'pose': 'sky', 'w': [[3458, 0], [3468, 1], [3548, 1], [3562, 0]],
                         'life': 1.2}],
            'hands': [{'side': 'L', 'at_frame': 3412, 'on_ground': True, 'z': -.008, 'keys': [3404, 3408, 3418, 3428], 'lean_max': 16.,
                       'point': 'palm', 'fingers': 'rest'},
                      {'side': 'R', 'at_frame': 3412, 'on_ground': True, 'z': -.008, 'keys': [3404, 3408, 3418, 3428], 'lean_max': 16.,
                       'point': 'palm', 'fingers': 'rest'}],
            'hand_ground': nature_profile('C3'),
            'pin_feet': {'v_max': .02, 'z_tol': .045}}


def C4a():
    bird = ['bone', 'shoulder01.L', .6, -.05, .25]
    return {'fit': FIT_RUN, 'h': .9, 'seed': 24,
            'breath': [[3648, 40, .7], [3791, 44, .8]],
            'blinks': {'rate': 16, 'avoid': [[3676, 3700], [3736, 3748]]}, 'micro': .6,
            'look': [at(3648, ahead(5.)), at(3702, ahead(4., .5)), at(3734, bird), at(3772, ahead(5.))],
            'props': {'jaw': [[3648, .1], [3791, .14]], 'smile': [[3736, 0], [3750, .3], [3774, .15]]},
            'brows': [[3730, 0], [3742, .35], [3766, .25], [3780, 0]],
            'head': [{'axis': [0, 0, 1], 'deg': [[3728, 0], [3742, 48], [3764, 48], [3778, 0]]},
                     {'axis': [1, 0, 0], 'deg': [[3728, 0], [3742, -7], [3764, -7], [3778, 0]]}],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[3648, 1]], 'life': 1},
                        {'side': 'L', 'pose': 'sky', 'w': [[3738, 0], [3746, 1], [3765, 1], [3773, 0]], 'life': 1.2}]}


def C4b():
    st = [(-.097, -.766), (-.049, -2.148), (-.096, -3.391), (.113, -4.805), (.01, -5.967)]
    return {'h': .9, 'seed': 25,
            'breath': [[3792, 34, .7], [3864, 40, .9], [3890, 32, .9], [3935, 26, .8]], 'gasps': [[3864, 1.]],
            'blinks': {'rate': 12, 'avoid': [[3800, 3858]]}, 'micro': .5,
            'look': [at(3792, ahead(1.6, 0., -1.)), at(3802, ahead(2.2, 0., -1.)), at(3814, ahead(2.2, 0., -1.)),
                     at(3826, ahead(2.2, 0., -1.)), at(3838, ahead(2.2, 0., -1.)), at(3850, ahead(2., 0., -1.)),
                     at(3864, ahead(.8, .1, -1.)), at(3878, ahead(4.))],
            'brows': [[3860, 0], [3866, .6], [3880, .1]],
            'props': {'jaw': [[3862, 0], [3866, .25], [3884, .08]]},
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[3792, 1]], 'life': 1},
                        {'side': 'LR', 'pose': 'open', 'w': [[3792, .8], [3860, .8], [3866, 1], [3880, 1], [3892, 0]],
                         'life': 1}],
            'fit': dict(FIT_RUN, keep=[[3860, 3935]], keep_z='own'),
            'pin_feet': dict(v_max=.02, z_tol=.045, body=True, plants=[['R', 3804, *st[0]], ['L', 3816, *st[1]], ['R', 3828, *st[2]],
                                          ['L', 3840, *st[3]], ['R', 3852, *st[4]]])}


def C4c():
    return {'h': .9, 'seed': 26,
            'breath': [[3936, 26, .9], [3971, 22, .85], [4007, 18, .8]],
            'blinks': {'rate': 18, 'at': [3946, 3966]}, 'micro': .6,
            'look': [at(3936, ahead(4.)), at(3950, ahead(6., .6, -.4)), at(3962, ahead(5., -.4, -.6)),
                     at(3980, ahead(6.))],
            'props': {'jaw': [[3936, .14], [3971, .1], [4007, .06]], 'smile': [[3950, 0], [3970, .18], [4007, .2]]},
            'brows': [[3936, -.2], [3960, 0], [3980, .15]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[3936, 1]], 'life': 1}],
            'fit': {'floor': 'none', 'follow': False, 'z_in': .03, 'ground': [[3936, 3946]], 'ground_toe': True},
            'pin_feet': {'v_max': .02, 'z_tol': .045}}


def C5a():
    star = [15.5, -42.6, 22.7]
    return {'h': .95, 'seed': 27,
            'breath': [[4008, 15, .6], [4223, 14, .6]], 'gasps': [[4070, .8, 12, 30]],
            'blinks': {'rate': 14, 'at': [4058, 4130], 'avoid': [[4061, 4092], [4172, 4184]]},
            'look': [at(4008, ahead(3.)), at(4030, ahead(2.5, .4)), at(4046, ahead(3.5, -.3)),
                     at(4060, star), at(4118, [15.3, -42.6, 22.9]), at(4142, star),
                     at(4176, ahead(5., .3)), at(4198, ahead(3.)), at(4212, ahead(2.6, -.2))],
            'props': {'smile': [[4078, 0], [4098, .18], [4150, .14], [4190, .06]],
                      'jaw': [[4068, 0], [4078, .06], [4112, 0]]},
            'brows': [[4062, 0], [4074, .45], [4110, .22], [4180, .1], [4200, 0]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4008, 1]], 'life': 1}],
            'pin_feet': {'v_max': .015, 'z_tol': .04}}


def C5b():
    g = night_grid('C5b')
    return {'h': 1., 'seed': 28,
            'breath': [[4224, 14, .6], [4262, 11, .8], [4319, 8, .8]], 'gasps': [[4258, .8, 8, 24], [4292, 1., 12, 36]],
            'blinks': {'rate': 10, 'at': [4258]},
            'look': [at(4224, ahead(3.)), at(4240, ahead(1.2, 0., -.8)), at(4262, ['head', 0, 6]),
                     at(4276, ['head', 0, 18]), at(4290, ['head', -4, 10]), at(4304, ['head', 6, 12])],
            'props': {'smile': [[4280, 0], [4300, .16], [4319, .18]]},
            'brows': [[4276, 0], [4290, .25], [4319, .2]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4224, 1]], 'life': 1}],
            'hands': [{'side': 'R', 'at': [-.21, .97, 0], 'on_ground': True, 'z': -.015, 'keys': [4248, 4256, 4266, 4274],
                       'point': 'palm', 'fingers': 'rest'},
                      {'side': 'L', 'at': [.44, .93, 0], 'on_ground': True, 'z': -.015, 'keys': [4249, 4257, 4266, 4274],
                       'point': 'palm', 'fingers': 'rest'}],
            'hand_ground': g, 'pin_feet': {}}


def C5c():
    return {'h': 1., 'seed': 29,
            'breath': [[4320, 8, .7], [4415, 9, .7]], 'gasps': [[4378, .8, 10, 30]],
            'blinks': {'rate': 8, 'at': [4372]},
            'look': [at(4320, ['head', 0, 4]), at(4348, ['head', -8, 6]), at(4362, ['head', 4, 2]),
                     at(4376, ['bone', 'finger3-2.R']), at(4398, ['bone', 'finger3-2.R', 0, 0, .3]),
                     at(4408, ['head', 0, 4])],
            'props': {'smile': [[4380, 0], [4396, .2], [4415, .15]]},
            'brows': [[4374, 0], [4384, .35], [4415, .15]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4320, 1], [4372, 1], [4382, 0], [4406, 0], [4414, 1]],
                         'life': 1},
                        {'side': 'R', 'pose': 'sky', 'w': [[4372, 0], [4384, 1], [4404, 1], [4414, 0]], 'life': 1.5}]}


def C5e():
    return {'h': 1., 'seed': 30,
            'breath': [[4416, 9, .7], [4463, 10, .7]],
            'blinks': {'rate': 6, 'at': [4426], 'avoid': [[4434, 4463]]}, 'micro': .7,
            'look': [at(4416, ['head', 0, 2]), at(4432, ['head', 22, -3]),
                     at(4446, ['head', 20, -2]), at(4456, ['head', 23, -3])],
            'props': {'squint': [[4436, 0], [4452, .08]], 'smile': [[4440, 0], [4460, .12]]},
            'brows': [[4430, 0], [4442, .3]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4416, 1]], 'life': 1}]}


def C5d():
    dawn = ['head', 23, -3]
    c5e = C5e()['breath']
    ph0 = sum(float(__import__('numpy').interp(f, [k[0] for k in c5e], [k[1] for k in c5e])) / 60. / 24.
              for f in range(4416, 4464))
    return {'h': 1., 'seed': 30, 'breath_phase0': ph0,
            'breath': [[4464, 10, .7], [4520, 8, .75], [4607, 7, .7]], 'gasps': [[4492, .9, 16, 40]],
            'blinks': {'rate': 7, 'at': [4486, ['half', 4530]]}, 'micro': .6,
            'look': [at(4464, dawn), at(4500, ['head', 21, -2]), at(4512, dawn), at(4560, ['head', 25, -4])],
            'props': {'smile': [[4464, .12], [4470, .12], [4500, .3], [4560, .26], [4607, .24]],
                      'squint': [[4464, .08], [4607, .12]]},
            'brows': [[4464, .3], [4500, .18], [4607, .1]],
            'corners': [[4470, 0], [4500, .45], [4607, .35]],
            'fingers': [{'side': 'LR', 'pose': 'hang', 'w': [[4464, 1]], 'life': 1}]}


def B1():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[1920, 1]], 'life': .5}], 'h': .5, 'seed': 41, 'breath': [[1920, 10, .4], [2063, 10, .4]],
            'balance': [[2040, 2063, .5]],
            'rot': [{'bone': 'head', 'axis': [0, 1, 0], 'deg': [[1994, 0], [2002, -4], [2014, -3], [2022, 0]]}],
            'pin_feet': {}}


def B2():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[2064, 1]], 'life': .5}], 'h': .5, 'seed': 42,
            'breath': [[2064, 10, .4], [2255, 9, .45]], 'gasps': [[2168, .7, 14, 30]],
            'rot': [{'bone': 'head', 'axis': [0, 1, 0], 'deg': [[2160, 0], [2172, 5], [2196, 4], [2206, 0]]}]
                   + [{'bone': b, 'axis': [1, 0, 0], 'deg': [[2160, 0], [2196, d], [2255, d]]}
                      for b, d in (('spine05', -6), ('spine04', -6), ('spine03', -5), ('spine02', -4))],
            'head': [{'axis': [1, 0, 0], 'deg': [[2160, 0], [2196, 10], [2255, 10]]}],
            'hands': [{'side': 'R', 'bone': ['lowerleg01.R', 0., -.03, .065], 'normal': [0, 0, 1], 'point': 'palm',
                       'keys': [2120, 2130, 2172, 2178], 'fingers': 'mrest', 'lean_max': 4.},
                      {'side': 'L', 'at': [.20, -1.70, .31], 'keys': [2128, 2136, 2176, 2186], 'point': 'palm',
                       'fingers': 'mrest', 'lean_max': 3., 'lean_iter': 2},
                      {'side': 'L', 'at': [.22, -1.935, .315], 'keys': [2176, 2186, 2256, 2257], 'point': 'palm',
                       'elbow': [.20, -1.62, .36], 'fwd': [0, -1, 0], 'conform': False, 'fingers': 'curl', 'lean_max': 3., 'lean_iter': 2},
                      {'side': 'R', 'track': [[2172, -.24, -1.66, .50], [2179, -.17, -1.76, .45], [2185, -.13, -1.82, .41],
                                              [2189, -.12, -1.84, .34], [2192, -.12, -1.84, .31], [2204, -.12, -1.84, .31]],
                       'keys': [2172, 2179, 2198, 2204], 'point': 'palm', 'fingers': 'mrest', 'lean_max': 3.,
                       'elbow': [-1.6, -1.70, .90]},
                      {'side': 'R', 'track': [[2198, -.13, -1.90, .37], [2206, -.14, -1.965, .36],
                                              [2214, -.15, -1.995, .27], [2221, -.15, -2.01, .185],
                                              [2255, -.15, -2.01, .185]],
                       'keys': [2198, 2204, 2256, 2257], 'point': 'index', 'normal': [0, 0, 1], 'orient': .4,
                       'fingers': 'mtouch', 'conform': False, 'lean_max': 3., 'lean_iter': 2,
                       'elbow': [-.30, -2.05, .65]}],
            'pin_feet': {'v_max': .02, 'z_tol': .045, 'skip': [[2114, 2200, 'L'], [2172, 2200, 'R']]}}


def B3():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[2256, 1]], 'life': .5}], 'h': .5, 'seed': 43, 'breath': [[2256, 10, .4], [2447, 11, .45]], 'gasps': [[2394, .8]],
            'hands': [{'side': 'R', 'track': [[2364, -.071, -3.0367, 1.32], [2418, -.071, -3.0367, 1.32],
                                              [2442, -.06, -3.03, 1.18]],
                       'keys': [2352, 2364, 2430, 2446], 'point': 'palm', 'normal': [.248, .969, 0.],
                       'fingers': 'mrest'}],
            'pin_feet': {}}


def B4():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[2448, 1]], 'life': .5}], 'h': .5, 'seed': 44, 'breath': [[2448, 10, .45], [2566, 9, .6], [2687, 11, .5]],
            'gasps': [[2568, .9, 20, 40], [2640, .9]], 'pin_feet': {}}


def B5():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[2688, 1]], 'life': .5}], 'h': .5, 'seed': 45, 'breath': [[2688, 20, .5], [2880, 22, .7], [2975, 14, .6]],
            'gasps': [[2884, 1., 10, 40], [2932, .8, 16, 40]],
            'balance': [[2900, 2975, .4]], 'pin_feet': {'v_max': .015, 'z_tol': .04}}


def A():
    cx, cy = .12, -12.885
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[1152, 1]], 'life': .5},
                        {'side': 'R', 'pose': 'mopen', 'w': [[1216, 0], [1226, 1], [1252, 1], [1262, 0]], 'life': .6}],
            'h': .5, 'seed': 51,
            'breath': [[1152, 10, .35], [1846, 9, .4], [1919, 9, .35]], 'gasps': [[1846, 1., 14, 24]],
            'balance': [[1152, 1240, .45], [1836, 1919, .4]],
            'head': [{'axis': [0, 0, 1], 'deg': [[1218, 0], [1234, -9], [1250, -9], [1266, 0]]}],
            'hands': [{'side': 'R', 'track': [[1228, -.48, -2.80, 1.67], [1240, -.49, -2.81, 1.69], [1250, -.485, -2.80, 1.68]],
                       'keys': [1212, 1228, 1250, 1262], 'point': 'palm', 'normal': [0, 1, 0], 'fwd': [-.2, 0, 1],
                       'orient': 1., 'conform': False, 'fingers': 'mopen', 'elbow': [-.70, -2.62, 1.30]},
                      {'side': 'R', 'bone': ['lowerleg01.R', 0., -.03, .065], 'normal': [0, 0, 1], 'point': 'palm',
                       'keys': [1580, 1590, 1628, 1638], 'fingers': 'mrest', 'lean_max': 3.},
                      {'side': 'L', 'track': [[1578, cx - .02, cy + .08, .14], [1586, cx - .01, cy + .04, .07],
                                              [1592, cx, cy + .01, .02], [1596, cx, cy, .004], [1626, cx, cy, .004],
                                              [1633, cx - .01, cy + .03, .06], [1640, cx - .02, cy + .07, .14]],
                       'keys': [1576, 1590, 1626, 1640], 'point': 'tips', 'normal': [0, 0, 1], 'orient': .3,
                       'fingers': 'mtouch', 'conform': True, 'lean_max': 10.}],
            'foot_lift': [[1546, 1556, 'L', .04], [1638, 1656, 'L', .06]],
            'ground_feet': {'grid': flat_grid(), 'sink': -.004, 'frames': [1557, 1664], 'sides': 'R'},
            'pin_feet': {'v_max': .02, 'z_tol': .045, 'skip': [[1546, 1590, 'L'], [1634, 1656, 'L']]}}


def M3():
    return {'h': .4, 'seed': 61, 'breath': [[456, 9, .3], [479, 9, .3]],
            'fingers': [{'side': 'LR', 'pose': 'mopen', 'w': [[464, 0], [470, 1]]}],
            'hands': [{'side': 'L', 'at': [.13, -.30, 1.02], 'keys': [462, 471, 479, 480], 'point': 'palm',
                       'normal': [0, 0, -1], 'fingers': 'mopen', 'conform': False, 'lean': False},
                      {'side': 'R', 'at': [-.13, -.30, 1.02], 'keys': [462, 471, 479, 480], 'point': 'palm',
                       'normal': [0, 0, -1], 'fingers': 'mopen', 'conform': False, 'lean': False}],
            'head': [{'axis': [1, 0, 0], 'deg': [[462, 0], [472, 24], [479, 26]]}], 'pin_feet': {}}


def C1o():
    st = json.load(open(os.path.join(BLEND, 'sets', 'pit', 'staging.json')))['shots']['C1o']['contacts']
    meta = json.load(open(os.path.join(BLEND, 'assets', 'motions', 'C1o.json')))['actions']['C1o']['contacts']
    n = np.array(st['wall']['normal'], float)
    ga, gb = st['grate_bars'][2]['left_end'], st['grate_bars'][2]['right_end']
    bar = [round(float(x), 4) for x in .5 * (np.array(ga) + np.array(gb)) + .02 * n]
    holds = {'L': [], 'R': []}
    fingers = None
    for c in meta:
        if not c['limb'].endswith('_hand'):
            continue
        s_, t = c['limb'][0], c['target']
        if t.startswith('rung'):
            j_, side = int(t.split()[1]), t.split()[2]
            holds[s_].append((c['f0'], c['f1'], st['rungs'][j_][side]))
        elif t.startswith('grate'):
            holds[s_].append((c['f0'], c['f1'], bar))
        elif t.startswith('fingers'):
            fingers = (s_, c['f0'], c['f1'])

    def track(hs):
        out = []
        for k, (f0, f1, p) in enumerate(hs):
            if k:
                pf, pp = hs[k - 1][1], np.array(hs[k - 1][2], float)
                m = .5 * (pp + np.array(p, float)) + .12 * n + [0, 0, .06]
                out.append([.5 * (pf + f0)] + [round(float(x), 4) for x in m])
            out += [[f0] + list(p), [f1] + list(p)]
        return out
    up, toward = [0, 0, 1], list(-n)
    grip = dict(point='palm', normal=up, fwd=toward, conform=False, fingers='grip', lean_max=8.)
    hands = []
    if fingers and False:
        s_, f0, f1 = fingers
        hands.append({'side': s_, 'at': [st['fingers']['centre'][0], st['fingers']['centre'][1],
                                         st['fingers']['top_z'] + .004],
                      'keys': [f0 - 6, f0, f1, f1 + 6], 'point': 'palm', 'normal': up, 'fingers': 'mrest',
                      'lean_max': 10.})
    for s_ in 'LR':
        hs = sorted(holds[s_])
        if hs:
            hands.append(dict(grip, side=s_, track=track(hs), keys=[hs[0][0] - 10, hs[0][0], hs[-1][1], hs[-1][1] + 1]))
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[768, 1]], 'life': .5}], 'h': .3, 'seed': 60,
            'breath': [[768, 10, .4], [812, 14, .6], [866, 20, .8], [959, 22, .85]],
            'gasps': [[806, .7, 6, 14], [872, .8, 6, 16], [948, 1., 8, 20]],
            'hands': hands}


def O1():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[1008, 1]], 'life': .5}], 'h': .5, 'seed': 62, 'breath': [[1008, 10, .4], [1100, 10, .4], [1151, 11, .45]],
            'gasps': [[1100, .8, 8, 30]], 'balance': [[1008, 1100, .5]], 'pin_feet': {}}


def P1():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[576, 1]], 'life': .5}], 'h': .5, 'seed': 63, 'breath': [[576, 12, .4], [690, 9, .5], [767, 10, .45]],
            'gasps': [[606, .9, 10, 30], [696, .8, 14, 30]], 'pin_feet': {'frames': [636, 767]}}


def R4():
    return {'fingers': [{'side': 'LR', 'pose': 'mitten', 'w': [[336, 1]], 'life': .5}], 'h': .4, 'seed': 64, 'breath': [[336, 9, .3], [383, 9, .3]], 'balance': [[336, 383, .35]]}


ACTS = {'D1': {'D1': D1}, 'D2': {'D2': D2}, 'D3': {'D3': D3},
        'C1': {'C1': C1}, 'C2': {'C2': C2}, 'C3': {'C3': C3}, 'C4a': {'C4a': C4a}, 'C4b': {'C4b': C4b},
        'C4c': {'C4c': C4c}, 'C5a': {'C5a': C5a}, 'C5b': {'C5b': C5b}, 'C5c': {'C5c': C5c}, 'C5e': {'C5e': C5e},
        'C5d': {'C5d': C5d},
        'B1': {'B1': B1}, 'B2': {'B2': B2}, 'B3': {'B3': B3}, 'B4': {'B4': B4}, 'B5': {'B5': B5},
        'A': {'A': A}, 'M3': {'M3': M3}, 'O1': {'O1': O1}, 'P1': {'P1': P1}, 'R4': {'R4': R4},
        'C1o': {'C1o': C1o}}


def main():
    names = sys.argv[1:] or list(ACTS)
    for f in names:
        spec = {'actions': {}}
        for an, fn in ACTS[f].items():
            a = fn()
            spec['actions'][an] = a
        json.dump(spec, open(os.path.join(HERE, f + '.polish.json'), 'w'), indent=1)
        print('wrote', f + '.polish.json')


if __name__ == '__main__':
    main()
