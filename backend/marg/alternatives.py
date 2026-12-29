"""Other ways to get there: Yen's k shortest paths, and visibly different routes."""
import copy
import heapq
from math import inf

from .costs import seconds, turn_seconds
from .search import Result, best_first, tree
from .turns import turn_aware


def yen(g, cost, usable, start, goal, k=5):
    """Yen's algorithm: the k cheapest loop-free paths, in order.

    Each new path leaves an earlier one at a "spur" junction. For every spur we
    ban the edges earlier paths took from there, and the junctions already used.
    One backward Dijkstra supplies an exact heuristic, so each spur search
    walks almost straight to the goal.
    """
    left, _ = tree(g, cost, usable, goal, backward=True)
    if left[start] == inf:
        return []
    first = best_first(g, cost, usable, start, goal, h=left.__getitem__)
    found, seen, pool = [first], {tuple(first.edges)}, []
    while len(found) < k:
        prev, spent = found[-1].edges, 0.0
        used_nodes = set()
        for i, edge in enumerate(prev):
            spur, root = g.src[edge], prev[:i]
            banned = {p.edges[i] for p in found if len(p.edges) > i and p.edges[:i] == root}
            r = _spur(g, cost, usable, spur, goal, left, banned, used_nodes)
            if r:
                path = root + r.edges
                if tuple(path) not in seen:
                    seen.add(tuple(path))
                    heapq.heappush(pool, (spent + r.cost, path))
            used_nodes.add(spur)
            spent += cost[edge]
        if not pool:
            break
        c, path = heapq.heappop(pool)
        found.append(Result(c, path))
    return found


def _spur(g, cost, usable, start, goal, left, banned_edges, banned_nodes):
    dist, parent, heap, done = {start: 0.0}, {start: None}, [(left[start], start)], set()
    while heap:
        _, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == goal:
            edges = []
            while parent[u] is not None:
                edges.append(parent[u])
                u = g.src[parent[u]]
            return Result(dist[goal], edges[::-1])
        for e in g.out[u]:
            v = g.dst[e]
            if usable[e] is None or e in banned_edges or v in banned_nodes or v in done or left[v] == inf:
                continue
            nd = dist[u] + cost[e]
            if nd < dist.get(v, inf):
                dist[v], parent[v] = nd, e
                heapq.heappush(heap, (nd + left[v], v))
    return None


def overlap(g, a, b):
    """Share of route a's length that also lies on route b."""
    other = {g.road[e] for e in b}
    total = sum(g.dist[e] for e in a)
    return sum(g.dist[e] for e in a if g.road[e] in other) / total if total else 1.0


def diverse(g, snap, start, goal, k=3, max_overlap=0.6, max_stretch=1.5, h=None):
    """Penalty method: make used roads dearer and search again.

    Yen's answers on a real map differ by a side street. Drivers want routes
    that look different, so keep one only if it is new enough and not too slow.
    """
    first = turn_aware(g, snap, start, goal, h=h)
    if first.cost == inf or not first.edges:
        return [first] if first.cost < inf else []
    keep = [first]
    jams = dict(snap.cond.jams)
    cond = snap.cond
    for _ in range(k * 3):
        if len(keep) == k:
            break
        for e in roads_of(g, keep[-1].edges if len(keep) > 1 else first.edges):
            jams[e] = min(jams.get(e, 1.0) * 1.35, 20)
        slowed = _with_jams(snap, jams)
        r = turn_aware(g, slowed, start, goal, h=h)
        if r.cost == inf:
            break
        true = drive_seconds(g, cond, r.edges)
        for e in roads_of(g, r.edges):
            jams[e] = min(jams.get(e, 1.0) * 1.2, 20)
        if true <= first.cost * max_stretch and all(overlap(g, r.edges, p.edges) <= max_overlap for p in keep):
            keep.append(Result(true, r.edges))
    return keep


def roads_of(g, edges):
    return {g.road[e] for e in edges}


def _with_jams(snap, jams):
    s, c = copy.copy(snap), copy.copy(snap.cond)
    c.jams, s.cond = dict(jams), c
    return s


def drive_seconds(g, cond, edges):
    """Drive a fixed route with the clock running."""
    t, prev = 0.0, None
    for e in edges:
        if prev is not None:
            t += turn_seconds(g, prev, e, cond) or 0.0
        t += seconds(g, e, cond, t)
        prev = e
    return t
