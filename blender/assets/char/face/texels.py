import bpy, bmesh, sys, numpy as np
from mathutils import Vector, bvhtree
argv = sys.argv[sys.argv.index("--") + 1:]
RES, OUT = int(argv[0]), argv[1]
body = bpy.data.objects["body"]; me = body.data
kb = me.shape_keys.key_blocks["Basis"] if me.shape_keys else None
nv = len(me.vertices)
X = np.empty(nv * 3, np.float32); (kb.data if kb else me.vertices).foreach_get("co", X); X = X.reshape(-1, 3).astype(np.float64)
N = np.empty(nv * 3, np.float32); me.vertex_normals.foreach_get("vector", N); N = N.reshape(-1, 3).astype(np.float64)
cam = np.array([0, -1.03, 1.665]); 
bm = bmesh.new(); bm.from_mesh(me); tree = bvhtree.BVHTree.FromBMesh(bm); bm.free()
front = (X[:, 2] > 1.45) & (X[:, 1] < 0.03) & (np.abs(X[:, 0]) < 0.11)
vis = np.zeros(nv)
for i in np.nonzero(front)[0]:
    d = cam - X[i]; L = np.linalg.norm(d); d /= L
    hit = tree.ray_cast(Vector(X[i] + d * 3e-4), Vector(d), L)
    vis[i] = 1.0 if hit[0] is None else 0.0
uvl = me.uv_layers.active.data
UV = np.empty(len(me.loops) * 2, np.float32); uvl.foreach_get("uv", UV); UV = UV.reshape(-1, 2).astype(np.float64)
LV = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", LV)
tri = []
for p in me.polygons:
    li = list(p.loop_indices)
    if not front[LV[li]].all(): continue
    for k in range(1, len(li) - 1): tri.append((li[0], li[k], li[k + 1]))
tri = np.array(tri)
tx, ty, P, Nn, Vs = [], [], [], [], []
for a, b, c in tri:
    U = UV[[a, b, c]] * RES - 0.5
    x0, y0 = np.floor(U.min(0)).astype(int); x1, y1 = np.ceil(U.max(0)).astype(int)
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)); xs = xs.ravel(); ys = ys.ravel()
    T = np.array([[U[0, 0] - U[2, 0], U[1, 0] - U[2, 0]], [U[0, 1] - U[2, 1], U[1, 1] - U[2, 1]]])
    det = np.linalg.det(T)
    if abs(det) < 1e-12: continue
    Ti = np.linalg.inv(T)
    l12 = Ti @ np.stack([xs - U[2, 0], ys - U[2, 1]])
    l = np.vstack([l12, 1 - l12.sum(0)])
    ok = (l >= -1e-4).all(0)
    if not ok.any(): continue
    l = l[:, ok]; vi = LV[[a, b, c]]
    tx.append(xs[ok]); ty.append(ys[ok])
    P.append(l.T @ X[vi]); Nn.append(l.T @ N[vi]); Vs.append(l.T @ vis[vi])
tx = np.concatenate(tx); ty = np.concatenate(ty)
P = np.concatenate(P); Nn = np.concatenate(Nn); Vs = np.concatenate(Vs)
Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
np.savez(OUT, tx=tx, ty=ty, P=P, N=Nn, vis=Vs, res=RES)
print("texels", len(tx), "tris", len(tri))
