import sys, numpy as np, cv2
from scipy.interpolate import RBFInterpolator
from scipy.ndimage import map_coordinates
tx_f, ren_f, ren_lm_f, por_f, por_lm_f, skin_f, out_f = sys.argv[1:8]
D = np.load(tx_f); tx, ty, P, Nn, vis, RES = D["tx"], D["ty"], D["P"], D["N"], D["vis"], int(D["res"])
ren = cv2.imread(ren_f); H, W = ren.shape[:2]
Lr = np.load(ren_lm_f); Lp = np.load(por_lm_f)
por = cv2.imread(por_f).astype(np.float32) / 255.
cam = np.array([0, -1.03, 1.665]); tgt = np.array([0, -0.03, 1.655]); K = 85 / 12
f = (tgt - cam) / np.linalg.norm(tgt - cam); r = np.cross(f, [0, 0, 1]); r /= np.linalg.norm(r); u = np.cross(r, f)
d = P - cam; z = d @ f
qx = (d @ r / z * K / (W / H) * .5 + .5) * W; qy = (1 - (d @ u / z * K * .5 + .5)) * H
eye = np.array([[0.032, -0.1305, 1.6616], [-0.032, -0.1305, 1.6616]])
de = eye - cam; print("eyes project to", np.stack([(de @ r / (de @ f) * K * .5 + .5) * W, (1 - (de @ u / (de @ f) * K * .5 + .5)) * H], 1).round(1),
                      "iris landmarks", Lr[[468, 473]].round(1))
fr = np.array([[x, y] for x in np.linspace(0, W, 5) for y in np.linspace(0, H, 5) if x in (0, W) or y in (0, H)])
s = np.ptp(Lp[:, 0]) / np.ptp(Lr[:, 0])
cr, cp = Lr.mean(0), Lp.mean(0)
src = np.vstack([Lr, fr]); dst = np.vstack([Lp, cp + (fr - cr) * (np.ptp(Lp[:, 1]) / np.ptp(Lr[:, 1]))])
rbf = RBFInterpolator(src, dst, kernel="thin_plate_spline", smoothing=1.0)
g = 4; gy, gx = np.mgrid[0:H:g, 0:W:g]
M = rbf(np.stack([gx.ravel(), gy.ravel()], 1).astype(np.float64)).reshape(gy.shape + (2,))
mx = cv2.resize(M[..., 0].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
my = cv2.resize(M[..., 1].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
warped = cv2.remap(por, mx, my, cv2.INTER_LINEAR)
cv2.imwrite("/tmp/gf/warped.jpg", np.hstack([ren, (warped * 255).astype(np.uint8)]))
hull = cv2.convexHull(Lr.astype(np.float32)).astype(np.int32)
hm = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hm, hull, 255)
hm = cv2.erode(hm, np.ones((9, 9), np.uint8))
dist = cv2.distanceTransform(hm, cv2.DIST_L2, 5); hmask = np.clip(dist / 45., 0, 1); hmask = hmask * hmask * (3 - 2 * hmask)
vd = cam - P; vd /= np.linalg.norm(vd, axis=1, keepdims=True)
cosf = np.abs(np.sum(Nn * vd, 1))
wface = np.clip((cosf - .4) / .35, 0, 1); wface = wface * wface * (3 - 2 * wface)
inside = (qx >= 0) & (qx < W - 1) & (qy >= 0) & (qy < H - 1)
wt = np.zeros(len(tx)); wt[inside] = map_coordinates(hmask, [qy[inside], qx[inside]], order=1)
wt *= wface * np.clip(vis, 0, 1) * (tx > .6 * RES)
px = map_coordinates(mx, [qy, qx], order=1, mode="nearest"); py = map_coordinates(my, [qy, qx], order=1, mode="nearest")
col = np.stack([map_coordinates(por[..., c], [py, px], order=1, mode="nearest") for c in range(3)], 1)
skin = cv2.imread(skin_f).astype(np.float32) / 255.
T = cv2.resize(skin, (RES, RES), interpolation=cv2.INTER_CUBIC)
row = RES - 1 - ty
Pt = np.zeros_like(T); Wt = np.zeros((RES, RES), np.float32); Cov = np.zeros((RES, RES), np.float32)
ok = (tx >= 0) & (tx < RES) & (row >= 0) & (row < RES)
Pt[row[ok], tx[ok]] = col[ok]; Wt[row[ok], tx[ok]] = wt[ok]; Cov[row[ok], tx[ok]] = (wt[ok] > 0.02)
pos = np.zeros((RES, RES, 3), np.float32); pos[row[ok], tx[ok]] = P[ok]
i = np.argsort(wt)[-2000:]
dpx = np.linalg.norm(pos[row[i], np.minimum(tx[i] + 1, RES - 1)] - pos[row[i], tx[i]], axis=1)
tpm = 1 / np.median(dpx[dpx > 0]); print("texels per mm", tpm / 1000)
sig = 12e-3 * tpm
def nblur(img, m, s):
    a = cv2.GaussianBlur(img * m[..., None], (0, 0), s); b = cv2.GaussianBlur(m, (0, 0), s)
    return a / np.maximum(b, 1e-4)[..., None]
lin = lambda x: np.power(np.clip(x, 0, 1), 2.2)
Pl, Tl = lin(Pt), lin(T)
bP = nblur(Pl, Cov, sig); bT = nblur(Tl, Cov, sig)
ratio = np.clip(bT / np.maximum(bP, 1e-4), 0.4, 2.5) ** 0.85
Pd = Pl * ratio
loc = nblur(Pd, Cov, 2e-3 * tpm)
lum = lambda x: x @ np.array([.2126, .7152, .0722], np.float32)
ex = np.clip(lum(Pd) / np.maximum(lum(loc), 1e-4) - 1.08, 0, None)
Pd = Pd / (1 + 2.5 * ex)[..., None]
Wb = cv2.GaussianBlur(Wt, (0, 0), 1.5)
out = Tl * (1 - Wb[..., None]) + Pd * Wb[..., None]
out = np.power(np.clip(out, 0, 1), 1 / 2.2)
cv2.imwrite(out_f, (out * 255 + .5).astype(np.uint8))
cv2.imwrite("/tmp/gf/faceweight.jpg", (cv2.resize(Wb, (1024, 1024)) * 255).astype(np.uint8))
print("written", out_f, "weight sum", float(Wb.sum()))
if len(sys.argv) > 8:
    cam_ = cam; vd_ = cam_ - P; vd_ /= np.linalg.norm(vd_, axis=1, keepdims=True); c_ = (Nn * vd_).sum(1)
    m = (np.abs(P[:, 0]) < .02) & (P[:, 2] > 1.555) & (P[:, 2] < 1.585) & (P[:, 1] < -.145) & (c_ > .5)
    print("lips: wt", wt[m].mean(), "wface", wface[m].mean(), "inside", inside[m].mean(),
          "hmask", map_coordinates(hmask, [qy[m], qx[m]], order=1).mean(), "q", qx[m].mean(), qy[m].mean(), "Wt at", Wt[row[m], tx[m]].mean())
