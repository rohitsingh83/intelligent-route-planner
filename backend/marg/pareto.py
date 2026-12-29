"""Exact time-versus-money trade-offs with bi-objective A* (BOA*).

The brief filters the k fastest paths for non-dominated ones, which misses good
cheap routes that are not among the k fastest. This search finds the whole
Pareto front directly.

Labels leave the heap in order of estimated total time, so time never improves
at a given state. A label is therefore useful only if it is strictly cheaper
than every earlier label there: one number per state replaces a list of labels.
"""
import heapq
from math import inf

from .costs import turn_seconds
from .search import tree


def pareto_routes(g, snap, start, goal, tolerance=0.005, max_labels=600_000):
    """List of (seconds, rupees, edges), fastest first, each one cheaper than the last.

    `tolerance` merges near-identical answers: every route left out is at most
    that fraction cheaper than one that is returned. 0 gives the full front.
    Returns (routes, complete); complete is False if the label budget ran out.
    """
    if start == goal:
        return [(0.0, 0.0, [])], True
    time, money = snap.sec, snap.rupees
    idle = snap.objective("money")[1]
    time_left, _ = tree(g, time, time, goal, backward=True)     # perfect lower bounds
    money_left, _ = tree(g, money, time, goal, backward=True)
    if time_left[start] == inf:
        return [], True
    cheapest_at = {}             # edge -> least money of any label already expanded there
    labels, heap = [], []        # label = (edge, seconds, rupees, parent label)
    routes, cheapest_goal = [], inf

    def push(e, t, m, parent):
        v = g.dst[e]
        fm = m + money_left[v]
        if m >= cheapest_at.get(e, inf) or fm >= cheapest_goal * (1 - tolerance) or time_left[v] == inf:
            return
        labels.append((e, t, m, parent))
        heapq.heappush(heap, (t + time_left[v], fm, len(labels) - 1))

    for e in g.out[start]:
        if time[e] is not None:
            push(e, time[e], money[e], -1)
    while heap:
        if len(labels) > max_labels:
            return routes, False
        _, fm, i = heapq.heappop(heap)
        a, t, m, _ = labels[i]
        if m >= cheapest_at.get(a, inf) or fm >= cheapest_goal * (1 - tolerance):
            continue
        cheapest_at[a] = m
        if g.dst[a] == goal:
            cheapest_goal, edges = m, []
            while i != -1:
                edges.append(labels[i][0])
                i = labels[i][3]
            routes.append((t, m, edges[::-1]))
            continue
        for b in g.out[g.dst[a]]:
            if time[b] is None:
                continue
            delay = turn_seconds(g, a, b, snap.cond)
            if delay is not None:
                push(b, t + delay + time[b], m + delay * idle + money[b], i)
    return routes, True


def pick_spread(routes, limit=6):
    """Thin a long front to a few options, always keeping both ends."""
    if len(routes) <= limit:
        return routes
    step = (len(routes) - 1) / (limit - 1)
    return [routes[round(i * step)] for i in range(limit)]
