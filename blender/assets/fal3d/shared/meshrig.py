import heapq

from mathutils import Vector
from mathutils.kdtree import KDTree


class Geo:

    def __init__(self, me, centre):
        self.vs = [v.co.copy() for v in me.vertices]
        n = len(self.vs)
        adj = [[] for _ in range(n)]
        for e in me.edges:
            a, b = e.vertices
            w = (self.vs[a] - self.vs[b]).length
            adj[a].append((b, w))
            adj[b].append((a, w))
        src = min(range(n), key=lambda i: (self.vs[i] - centre).length)
        self.dist = [1e18] * n
        self.prev = [-1] * n
        self.dist[src] = 0.0
        pq = [(0.0, src)]
        while pq:
            dd, i = heapq.heappop(pq)
            if dd > self.dist[i]:
                continue
            for j, w in adj[i]:
                if dd + w < self.dist[j]:
                    self.dist[j], self.prev[j] = dd + w, i
                    heapq.heappush(pq, (self.dist[j], j))
        self.kd = KDTree(n)
        for i, v in enumerate(self.vs):
            self.kd.insert(v, i)
        self.kd.balance()

    def tips(self, count, radius, keep=lambda v: True):
        out = []
        for i in sorted(range(len(self.vs)), key=lambda i: -self.dist[i]):
            v = self.vs[i]
            if not keep(v) or any((v - self.vs[t]).length < 1.6 * radius for t in out):
                continue
            if all(self.dist[i] >= self.dist[j] for _, j, _ in self.kd.find_range(v, radius)):
                out.append(i)
            if len(out) == count:
                break
        return out

    def centreline(self, tip, thickness):
        path = [tip]
        while self.prev[path[-1]] != -1:
            path.append(self.prev[path[-1]])
        cl = []
        for i in path:
            near = [self.vs[j] for _, j, _ in self.kd.find_range(self.vs[i], thickness)]
            cl.append(sum(near, Vector()) / len(near))
        return cl


def chain(points, fractions):
    acc = [0.0]
    for a, b in zip(points, points[1:]):
        acc.append(acc[-1] + (b - a).length)
    tot = acc[-1] or 1e-9
    out = []
    for f in fractions:
        for m in range(1, len(acc)):
            if acc[m] >= f * tot:
                u = (f * tot - acc[m - 1]) / max(acc[m] - acc[m - 1], 1e-12)
                out.append(points[m - 1].lerp(points[m], u))
                break
        else:
            out.append(points[-1].copy())
    return out
