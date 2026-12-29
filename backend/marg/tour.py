"""Delivery round: visit every stop in the best order (travelling salesman).

First a Dijkstra from each stop gives the stop-to-stop time matrix. Then
Held-Karp dynamic programming finds the provably best order in O(n^2 * 2^n):
for 10 stops about 100 thousand steps, against 3.6 million orders by brute force.
"""
from math import inf

from .search import tree, tree_path


def matrix(g, snap, nodes):
    """Travel time between all stops, plus the trees needed to draw the paths."""
    rows, parents = [], []
    for n in nodes:
        dist, parent = tree(g, snap.sec, snap.sec, n, targets=nodes)
        rows.append([dist[m] for m in nodes])
        parents.append(parent)
    return rows, parents


def held_karp(cost, round_trip=True):
    """Best order starting at stop 0. Returns (total, order)."""
    n = len(cost)
    if n == 1:
        return 0.0, [0]
    # best[mask][j]: cheapest way to leave 0, visit the stops in mask, end at j.
    # Bit i of mask stands for stop i+1.
    m = n - 1
    best = [[inf] * m for _ in range(1 << m)]
    prev = [[-1] * m for _ in range(1 << m)]
    for j in range(m):
        best[1 << j][j] = cost[0][j + 1]
    for mask in range(1, 1 << m):
        for j in range(m):
            b = best[mask][j]
            if b == inf:
                continue
            for k in range(m):
                if mask >> k & 1:
                    continue
                nxt, c = mask | 1 << k, b + cost[j + 1][k + 1]
                if c < best[nxt][k]:
                    best[nxt][k], prev[nxt][k] = c, j
    full = (1 << m) - 1
    total, j = min((best[full][j] + (cost[j + 1][0] if round_trip else 0.0), j) for j in range(m))
    if total == inf:
        return inf, []
    order, mask = [], full
    while j != -1:
        order.append(j + 1)
        mask, j = mask ^ 1 << j, prev[mask][j]
    return total, [0] + order[::-1]


def nearest_neighbour(cost):
    """Greedy order: always drive to the closest stop left. Used as a comparison."""
    order, left = [0], set(range(1, len(cost)))
    while left:
        nxt = min(left, key=lambda j: cost[order[-1]][j])
        order.append(nxt)
        left.remove(nxt)
    return order


def tour_cost(cost, order, round_trip=True):
    legs = zip(order, order[1:] + ([order[0]] if round_trip else []))
    return sum(cost[a][b] for a, b in legs)


def tour_legs(g, parents, nodes, order, round_trip=True):
    stops = order + ([order[0]] if round_trip and len(order) > 1 else [])
    return [tree_path(g, parents[a], nodes[b]) for a, b in zip(stops, stops[1:])]
