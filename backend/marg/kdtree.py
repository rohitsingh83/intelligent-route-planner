"""2-d tree: finds the junction nearest to a map click in O(log n) on average."""
from math import cos, radians


class KDTree:
    def __init__(self, lats, lons):
        self._k = cos(radians(sum(lats) / len(lats)))  # shrink longitude so distances are fair
        self._pts = [(lat, lon * self._k) for lat, lon in zip(lats, lons)]
        self._left, self._right = [-1] * len(lats), [-1] * len(lats)
        self._root = self._build(list(range(len(lats))), 0)

    def _build(self, ids, axis):
        if not ids:
            return -1
        ids.sort(key=lambda i: self._pts[i][axis])
        m = len(ids) // 2
        self._left[ids[m]] = self._build(ids[:m], 1 - axis)
        self._right[ids[m]] = self._build(ids[m + 1:], 1 - axis)
        return ids[m]

    def nearest(self, lat, lon):
        q = (lat, lon * self._k)
        best, best_d = -1, float("inf")
        stack = [(self._root, 0, 0.0)]  # node, axis, squared distance to its half-plane
        while stack:
            i, axis, gap = stack.pop()
            if i < 0 or gap >= best_d:
                continue
            p = self._pts[i]
            d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
            if d < best_d:
                best, best_d = i, d
            side = q[axis] - p[axis]
            near, far = (self._left[i], self._right[i]) if side < 0 else (self._right[i], self._left[i])
            stack.append((far, 1 - axis, side * side))
            stack.append((near, 1 - axis, 0.0))  # searched first
        return best
