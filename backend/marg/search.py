"""Point-to-point searches over junctions, all written from scratch.

Every function takes the same `cost` list (cost per edge) and `usable` list
(None marks a closed edge) and returns a Result, so they can be raced fairly.
"""
import heapq
from dataclasses import dataclass, field
from math import inf

from .geo import haversine_m
from .heap import IndexedMinHeap


@dataclass
class Result:
    cost: float = inf
    edges: list = field(default_factory=list)
    settled: list = field(default_factory=list)  # nodes in the order they were finalised


def _walk_back(g, parent, node):
    edges = []
    while parent[node] is not None:
        edges.append(parent[node])
        node = g.src[parent[node]]
    return edges[::-1]


def best_first(g, cost, usable, start, goal, h=None, greedy=False):
    """Dijkstra, A* and greedy search are one loop with a different priority.

    Dijkstra: priority = g(n)            cost so far
    A*      : priority = g(n) + h(n)     plus an optimistic guess of the rest
    Greedy  : priority = h(n)            the guess alone: quick, but not optimal
    """
    dist, parent = {start: 0.0}, {start: None}
    heap, done, order = IndexedMinHeap(), set(), []
    heap.push_or_decrease(start, h(start) if h else 0.0)
    while heap:
        _, u = heap.pop()
        done.add(u)
        order.append(u)
        if u == goal:
            return Result(dist[u], _walk_back(g, parent, u), order)
        du = dist[u]
        for e in g.out[u]:
            v = g.dst[e]
            if usable[e] is None or v in done:
                continue
            nd = du + cost[e]
            if nd < dist.get(v, inf):
                if greedy and v in dist:
                    continue
                dist[v], parent[v] = nd, e
                heap.push_or_decrease(v, h(v) if greedy else nd + h(v) if h else nd)
    return Result(settled=order)


def dijkstra(g, cost, usable, start, goal):
    return best_first(g, cost, usable, start, goal)


def bidirectional(g, cost, usable, start, goal):
    """Two Dijkstras, one from each end, meeting in the middle.

    Stopping as soon as the frontiers touch is a famous bug: the first meeting
    point need not be on the best path. The search may stop only when the two
    smallest priorities add up to at least the best connection found so far.
    """
    if start == goal:
        return Result(0.0, [], [start])
    dist = ({start: 0.0}, {goal: 0.0})
    parent = ({start: None}, {goal: None})
    heaps, done, order = (IndexedMinHeap(), IndexedMinHeap()), (set(), set()), []
    heaps[0].push_or_decrease(start, 0.0)
    heaps[1].push_or_decrease(goal, 0.0)
    best, meet = inf, None
    while heaps[0] and heaps[1]:
        if heaps[0].peek_priority() + heaps[1].peek_priority() >= best:
            break
        side = 0 if heaps[0].peek_priority() <= heaps[1].peek_priority() else 1
        du, u = heaps[side].pop()
        done[side].add(u)
        order.append(u)
        mine, other = dist[side], dist[1 - side]
        for e in (g.out[u] if side == 0 else g.into[u]):
            v = g.dst[e] if side == 0 else g.src[e]
            if usable[e] is None or v in done[side]:
                continue
            nd = du + cost[e]
            if nd < mine.get(v, inf):
                mine[v], parent[side][v] = nd, e
                heaps[side].push_or_decrease(v, nd)
                if nd + other.get(v, inf) < best:
                    best, meet = nd + other[v], v
    if meet is None:
        return Result(settled=order)
    edges, n = _walk_back(g, parent[0], meet), meet
    while parent[1][n] is not None:
        edges.append(parent[1][n])
        n = g.dst[parent[1][n]]
    return Result(best, edges, order)


def straight_line(g, goal, per_metre):
    """A* heuristic: no road is shorter than a straight line, no metre cheaper than this."""
    lat, lon, k = g.lat[goal], g.lon[goal], per_metre * 0.999  # margin for rounded lengths
    glat, glon, memo = g.lat, g.lon, {}

    def h(n):
        v = memo.get(n)
        if v is None:
            v = memo[n] = k * haversine_m(glat[n], glon[n], lat, lon)
        return v
    return h


def tree(g, cost, usable, root, backward=False, targets=None):
    """One-to-all Dijkstra. Returns (cost list, parent edge list).

    Uses heapq with lazy deletion (push duplicates, skip stale ones), the other
    standard way to live without decrease-key. backward=True gives costs *to* root.
    """
    dist, parent = [inf] * len(g.lat), [None] * len(g.lat)
    dist[root] = 0.0
    links, end = (g.into, g.src) if backward else (g.out, g.dst)
    left = set(targets) if targets is not None else None
    heap = [(0.0, root)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        if left is not None:
            left.discard(u)
            if not left:
                break
        for e in links[u]:
            if usable[e] is None:
                continue
            nd = d + cost[e]
            v = end[e]
            if nd < dist[v]:
                dist[v], parent[v] = nd, e
                heapq.heappush(heap, (nd, v))
    return dist, parent


def tree_path(g, parent, node, backward=False):
    edges = []
    while parent[node] is not None:
        e = parent[node]
        edges.append(e)
        node = g.dst[e] if backward else g.src[e]
    return edges if backward else edges[::-1]


class Landmarks:
    """ALT: A*, Landmarks and the Triangle inequality.

    Costs from and to a few far-apart landmarks L are computed once. Then
        d(n, goal) >= d(n, L) - d(goal, L)   and   d(n, goal) >= d(L, goal) - d(L, n)
    gives a much sharper guess than a straight line. The tables use free-flow
    times; traffic, jams and closures only make trips slower, so the guess stays
    optimistic and answers stay optimal without recomputing anything.
    """

    def __init__(self, g, count=8):
        usable = cost = g.base_sec
        self.nodes, self.tables = [], []
        d, _ = tree(g, cost, usable, 0)
        nearest = d
        for _ in range(min(count, len(g.lat))):
            pick = max(range(len(nearest)), key=lambda n: nearest[n] if nearest[n] < inf else -1)
            frm, _ = tree(g, cost, usable, pick)
            to, _ = tree(g, cost, usable, pick, backward=True)
            self.nodes.append(pick)
            self.tables.append((frm, to))
            nearest = frm if len(self.nodes) == 1 else [min(a, b) for a, b in zip(nearest, frm)]

    def heuristic(self, start, goal, active=3):
        """Use only the few landmarks that give the best bound for this trip."""
        def bound(t, n):
            frm, to = t
            return max(to[n] - to[goal], frm[goal] - frm[n])
        best = sorted(self.tables, key=lambda t: -bound(t, start))[:active]
        rows = [(frm, to, frm[goal], to[goal]) for frm, to in best]
        memo = {}

        def h(n):
            v = memo.get(n)
            if v is None:
                v = 0.0
                for frm, to, fg, tg in rows:
                    a, b = to[n] - tg, fg - frm[n]
                    if a > v:
                        v = a
                    if b > v:
                        v = b
                memo[n] = v
            return v
        return h
