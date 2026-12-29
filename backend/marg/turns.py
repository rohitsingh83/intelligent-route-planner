"""Turn-aware routing on the edge-based graph.

Turn costs break the usual state "I am at junction n": the next turn depends on
how you arrived. So the state here is the directed edge you are on. The brief's
sample tracks (node, previous node) but overwrites parents when a worse route
reaches the same state, which can return a wrong path. Here a parent changes
only when the cost improves.
"""
import heapq
from math import inf

from .costs import OTHER_ROADS, SENSITIVITY, congestion, seconds, turn_seconds
from .search import Result, straight_line, tree


def turn_aware(g, snap, start, goal, objective="time", weights=(1.0, 0.0, 0.0), h=None):
    """A* over edges.

    For "time" the clock runs while driving, so an edge reached at 9:20 uses the
    9:20 traffic. This stays exact because leaving later never means arriving
    earlier (the FIFO property). Other objectives use traffic at departure.
    """
    if start == goal:
        return Result(0.0, [], [start])
    cond = snap.cond
    cost, per_turn_sec, per_metre = snap.objective(objective, weights)
    usable, live = snap.sec, objective == "time"
    h = h or straight_line(g, goal, per_metre)
    best, parent, done, order, heap = {}, {}, set(), [], []

    def relax(e, base, came_from):
        c = base + (seconds(g, e, cond, base) if live else cost[e])
        if c < best.get(e, inf):
            best[e], parent[e] = c, came_from
            heapq.heappush(heap, (c + h(g.dst[e]), e))

    for e in g.out[start]:
        if usable[e] is not None:
            relax(e, 0.0, None)
    while heap:
        _, a = heapq.heappop(heap)
        if a in done:
            continue
        done.add(a)
        order.append(g.dst[a])
        if g.dst[a] == goal:
            total, edges = best[a], []
            while a is not None:
                edges.append(a)
                a = parent[a]
            return Result(total, edges[::-1], order)
        for b in g.out[g.dst[a]]:
            if usable[b] is None or b in done:
                continue
            t = turn_seconds(g, a, b, cond)
            if t is not None:
                relax(b, best[a] + t * per_turn_sec, a)
    return Result(settled=order)


def leave_at(g, snap, start, goal, window_h=1.5):
    """Fastest route with a sharper guess, used when planning many departures.

    One backward Dijkstra with the *lightest* traffic of the next `window_h`
    hours gives the remaining time. It is a true lower bound for any trip that
    ends inside the window; a longer trip falls back to the ordinary search.
    """
    cond = snap.cond
    level = 0.0
    if cond.traffic:  # congestion is piecewise linear, so checking every 6 minutes plus a margin is safe
        level = max(0.0, min(congestion(cond.hour + i / 10) for i in range(int(window_h * 10) + 1)) - 0.05)
    factor = {c: 1 + SENSITIVITY.get(c, OTHER_ROADS) * level for c in set(g.cls)}
    cost = [b * factor[c] for b, c in zip(g.base_sec, g.cls)]
    left, _ = tree(g, cost, snap.sec, goal, backward=True)
    r = turn_aware(g, snap, start, goal, h=left.__getitem__)
    return r if r.cost <= window_h * 3600 else turn_aware(g, snap, start, goal)
