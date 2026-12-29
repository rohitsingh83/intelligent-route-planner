"""Electric trips: arrive without running flat, stopping to charge if needed.

A label here needs two numbers, minutes and battery, because the fastest way to
a charger may use too much charge. For each trip we therefore consider two
paths, the fastest and the one that uses least energy. Two forward trees from
the start and two backward trees from the goal give every "start -> charger ->
goal" combination, so four Dijkstra runs answer the question for all chargers.
"""
from dataclasses import dataclass
from math import inf

from .search import tree, tree_path


@dataclass(frozen=True)
class Vehicle:
    name: str
    battery_kwh: float
    charge_kw: float      # assumed charging speed, the open data does not list it
    idle_kw: float        # lights, cooling: hurts most when crawling
    rolling: float        # kWh per 100 km
    drag: float           # grows with speed squared

    def kwh(self, metres, sec):
        kph = metres / sec * 3.6
        return metres / 1e5 * (self.idle_kw * 100 / kph + self.rolling + self.drag * kph * kph)


VEHICLES = {
    "scooter": Vehicle("Electric scooter", 3.0, 0.9, 0.05, 2.0, 0.0006),
    "car": Vehicle("Electric hatchback", 24.0, 7.4, 0.7, 9.0, 0.0015),
}
RESERVE = 0.05    # never plan to go below 5%
DAILY_FULL = 0.90  # stop charging at 90%


def ev_route(g, snap, start, goal, vehicle, battery):
    """Return dict(edges, charger, charge_sec, battery trace) or None if out of reach.

    battery is the charge at departure, 0..1.
    """
    sec, cap = snap.sec, vehicle.battery_kwh
    kwh = [None if s is None else vehicle.kwh(d, s) for d, s in zip(g.dist, sec)]
    floor = RESERVE * cap
    have = battery * cap

    # (label, cost list) for the two path styles, each way
    fwd = [tree(g, c, sec, start) for c in (sec, kwh)]
    if fwd[0][0][goal] == inf:
        return None
    best = None
    for _, parent in fwd:
        path = tree_path(g, parent, goal)
        t, used = sum(sec[e] for e in path), sum(kwh[e] for e in path)
        if have - used >= floor and (best is None or t < best["sec"]):
            best = dict(sec=t, edges=path, charger=None, charge_sec=0.0, legs=[path], added=0.0)
    if best is None:
        back = [tree(g, c, sec, goal, backward=True) for c in (sec, kwh)]
        for i, c in enumerate(g.chargers):
            n = c["node"]
            if fwd[0][0][n] == inf or back[0][0][n] == inf:
                continue
            for _, p1 in fwd:
                first = tree_path(g, p1, n)
                use1 = sum(kwh[e] for e in first)
                if have - use1 < floor:
                    continue
                for _, p2 in back:
                    second = tree_path(g, p2, n, backward=True)
                    use2 = sum(kwh[e] for e in second)
                    add = max(0.0, use2 + floor - (have - use1))
                    if have - use1 + add > DAILY_FULL * cap:
                        continue
                    wait = add / vehicle.charge_kw * 3600
                    t = sum(sec[e] for e in first) + wait + sum(sec[e] for e in second)
                    if best is None or t < best["sec"]:
                        best = dict(sec=t, edges=first + second, charger=i, charge_sec=wait,
                                    legs=[first, second], added=add)
    if best is None:
        return None
    # battery level along the way, for the chart
    level, dist, trace = have, 0.0, [(0.0, battery)]
    for k, leg in enumerate(best["legs"]):
        if k:
            level += best["added"]
            trace.append((dist, level / cap))
        for e in leg:
            level -= kwh[e]
            dist += g.dist[e]
            trace.append((dist, level / cap))
    best["trace"] = trace
    best["arrive"] = level / cap
    return best
