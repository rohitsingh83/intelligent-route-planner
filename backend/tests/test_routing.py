"""Every algorithm is checked against NetworkX or brute force on random cities.

NetworkX is only the referee here. The app itself never imports it.
"""
import itertools
import random
from math import inf

import networkx as nx
import pytest
from conftest import random_city
from marg.alternatives import diverse, drive_seconds, overlap, yen
from marg.costs import Conditions, Snapshot, congestion, seconds, turn_kind, turn_seconds
from marg.ev import RESERVE, VEHICLES, ev_route
from marg.graph import Graph
from marg.pareto import pareto_routes
from marg.search import Landmarks, best_first, bidirectional, dijkstra, straight_line, tree
from marg.tour import held_karp, nearest_neighbour, tour_cost
from marg.turns import leave_at, turn_aware

SEEDS = range(25)


def as_nx(g, cost):
    G = nx.DiGraph()
    G.add_nodes_from(range(len(g.lat)))
    for e, c in enumerate(cost):
        if c is not None:
            u, v = g.src[e], g.dst[e]
            if not G.has_edge(u, v) or G[u][v]["w"] > c:
                G.add_edge(u, v, w=c)
    return G


def turn_graph(g, snap, objective):
    """The same problem with every edge turned into a node, for NetworkX."""
    cost, per_turn, _ = snap.objective(objective)
    G = nx.DiGraph()
    for a in range(len(g.src)):
        if snap.sec[a] is None:
            continue
        G.add_edge(("from", g.src[a]), a, w=cost[a])
        G.add_edge(a, ("to", g.dst[a]), w=0)
        for b in g.out[g.dst[a]]:
            t = turn_seconds(g, a, b, snap.cond)
            if t is not None and snap.sec[b] is not None:
                G.add_edge(a, b, w=cost[b] + t * per_turn)
    return G


def connected(g, edges, a, b):
    here = a
    for e in edges:
        assert g.src[e] == here
        here = g.dst[e]
    assert here == b


@pytest.mark.parametrize("seed", SEEDS)
def test_all_searches_agree_with_networkx(seed):
    g = random_city(seed)
    rnd = random.Random(seed)
    lm = Landmarks(g, 4)
    snap = Snapshot(g, Conditions(rnd.uniform(0, 24), closed=rnd.sample(range(len(g.road_name)), 5),
                                  jams={rnd.randrange(len(g.road_name)): 3}))
    c = snap.sec
    truth = dict(nx.all_pairs_dijkstra_path_length(as_nx(g, c), weight="w"))
    for _ in range(12):
        a, b = rnd.randrange(30), rnd.randrange(30)
        want = truth[a].get(b, inf)
        for r in (dijkstra(g, c, c, a, b), bidirectional(g, c, c, a, b),
                  best_first(g, c, c, a, b, straight_line(g, b, 1 / g.max_mps)),
                  best_first(g, c, c, a, b, lm.heuristic(a, b))):
            assert r.cost == pytest.approx(want)
            if want < inf:
                connected(g, r.edges, a, b)
                assert sum(c[e] for e in r.edges) == pytest.approx(want)
        assert tree(g, c, c, a)[0][b] == pytest.approx(want)
        assert tree(g, c, c, b, backward=True)[0][a] == pytest.approx(want)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("objective", ["distance", "money", "eco"])
def test_turn_aware_is_optimal(seed, objective):
    g = random_city(seed)
    snap = Snapshot(g, Conditions(9, closed=[seed % 10]))
    G = turn_graph(g, snap, objective)
    for a, b in ((0, 7), (3, 21), (15, 2), (29, 11)):
        try:
            want = nx.dijkstra_path_length(G, ("from", a), ("to", b), weight="w")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            want = inf
        assert turn_aware(g, snap, a, b, objective).cost == pytest.approx(want)


@pytest.mark.parametrize("seed", SEEDS)
def test_moving_traffic_is_optimal(seed):
    """Time-dependent search against plain label correcting, which needs no heuristic."""
    g = random_city(seed)
    cond = Conditions(7.8)
    snap = Snapshot(g, cond)
    lm = Landmarks(g, 4)
    for a, b in ((0, 7), (3, 21), (15, 2)):
        best = {e: seconds(g, e, cond, 0) for e in g.out[a]}
        queue = list(best)
        while queue:
            x = queue.pop()
            for y in g.out[g.dst[x]]:
                t = turn_seconds(g, x, y, cond)
                if t is None:
                    continue
                arrive = best[x] + t * 1.0
                arrive += seconds(g, y, cond, arrive)
                if arrive < best.get(y, inf) - 1e-9:
                    best[y] = arrive
                    queue.append(y)
        want = min((v for e, v in best.items() if g.dst[e] == b), default=inf)
        r = turn_aware(g, snap, a, b, "time", h=lm.heuristic(a, b))
        assert r.cost == pytest.approx(want)
        if want < inf:
            assert drive_seconds(g, cond, r.edges) == pytest.approx(want)


def test_departure_heuristic_keeps_the_answer(delhi):
    p = {x["name"]: x["node"] for x in delhi.places}
    a, b = p["Qutub Minar"], p["Red Fort"]
    for hour in (0.5, 7, 10, 19, 23.8):
        snap = Snapshot(delhi, Conditions(hour))
        plain = turn_aware(delhi, snap, a, b)
        assert leave_at(delhi, snap, a, b).cost == pytest.approx(plain.cost)


def test_leaving_later_never_arrives_earlier(delhi):
    slow = max(range(len(delhi.src)), key=lambda e: delhi.base_sec[e])
    for h in range(0, 24 * 60):
        c = Conditions(h / 60)
        assert seconds(delhi, slow, c, 0) <= 1 + seconds(delhi, slow, c, 1) + 1e-9
    assert congestion(0) == congestion(24)


@pytest.mark.parametrize("seed", SEEDS)
def test_pareto_front_is_exact(seed):
    g = random_city(seed)
    snap = Snapshot(g, Conditions(9))
    idle = snap.objective("money")[1]
    a, b = 0, 8
    # Slow but simple referee: keep every non-dominated label at every edge.
    labels, queue = {}, [(e, snap.sec[e], snap.rupees[e]) for e in g.out[a]]
    while queue:
        e, t, m = queue.pop()
        kept = labels.setdefault(e, [])
        if any(x <= t + 1e-9 and y <= m + 1e-9 for x, y in kept):
            continue
        kept[:] = [(x, y) for x, y in kept if not (t <= x and m <= y)] + [(t, m)]
        for x in g.out[g.dst[e]]:
            w = turn_seconds(g, e, x, snap.cond)
            if w is not None:
                queue.append((x, t + w + snap.sec[x], m + w * idle + snap.rupees[x]))
    front, low = [], inf
    for t, m in sorted(p for e, ps in labels.items() if g.dst[e] == b for p in ps):
        if m < low - 1e-9:
            front.append((t, m))
            low = m
    got, complete = pareto_routes(g, snap, a, b, tolerance=0)
    assert complete and len(got) == len(front)
    for (t, m, edges), want in zip(got, front):
        assert (t, m) == pytest.approx(want)
        connected(g, edges, a, b)


@pytest.mark.parametrize("seed", SEEDS)
def test_yen_matches_networkx(seed):
    g = random_city(seed, 14)
    c = Snapshot(g, Conditions(9)).sec
    G = as_nx(g, c)
    if not nx.has_path(G, 0, 9):
        return
    want = [nx.path_weight(G, p, "w") for p in itertools.islice(nx.shortest_simple_paths(G, 0, 9, "w"), 6)]
    got = yen(g, c, c, 0, 9, 6)
    assert [r.cost for r in got] == pytest.approx(want)
    for r in got:
        connected(g, r.edges, 0, 9)
        assert sum(c[e] for e in r.edges) == pytest.approx(r.cost)


@pytest.mark.parametrize("round_trip", [True, False])
@pytest.mark.parametrize("n", [1, 2, 3, 5, 7])
def test_held_karp_matches_brute_force(n, round_trip):
    rnd = random.Random(n)
    cost = [[0 if i == j else rnd.uniform(1, 100) for j in range(n)] for i in range(n)]
    total, order = held_karp(cost, round_trip)
    want = min(tour_cost(cost, [0, *p], round_trip) for p in itertools.permutations(range(1, n)))
    assert total == pytest.approx(want) and tour_cost(cost, order, round_trip) == pytest.approx(want)
    assert sorted(order) == list(range(n)) and order[0] == 0
    assert tour_cost(cost, nearest_neighbour(cost), round_trip) >= total - 1e-9


# ---- behaviour people can check by eye on the classroom grid ----

def N(g, name):
    return g.node_id.index(name)


def test_grid_goals_differ(grid):
    a, b = N(grid, "N2_0"), N(grid, "N2_4")
    snap = Snapshot(grid, Conditions(9))
    fast, cheap = (turn_aware(grid, snap, a, b, o) for o in ("time", "money"))
    assert {grid.road_name[grid.road[e]] for e in fast.edges} == {"Toll Avenue"}
    assert all(grid.toll[e] == 0 for e in cheap.edges)


def test_closure_forces_a_detour_and_leaves_graph_alone(grid):
    a, b = N(grid, "N2_0"), N(grid, "N2_4")
    before = turn_aware(grid, Snapshot(grid, Conditions(9)), a, b)
    shut = grid.road[before.edges[0]]
    after = turn_aware(grid, Snapshot(grid, Conditions(9, closed=[shut])), a, b)
    assert shut not in {grid.road[e] for e in after.edges} and after.cost > before.cost
    assert turn_aware(grid, Snapshot(grid, Conditions(9)), a, b).cost == before.cost


def test_no_way_through(grid):
    corner = N(grid, "N4_4")
    shut = {grid.road[e] for e in grid.into[corner]}
    snap = Snapshot(grid, Conditions(9, closed=shut))
    assert turn_aware(grid, snap, 0, corner).cost == inf
    assert pareto_routes(grid, snap, 0, corner) == ([], True)
    assert yen(grid, snap.sec, snap.sec, 0, corner) == [] and diverse(grid, snap, 0, corner) == []
    assert ev_route(grid, snap, 0, corner, VEHICLES["car"], 1.0) is None


def test_right_turns_cost_more_than_left():
    """Left-hand traffic: a right turn crosses the oncoming lane."""
    assert turn_kind(90) == "right" and turn_kind(-90) == "left" and turn_kind(5) == "straight"
    g = Graph("cross")
    s, m, e, w = (g.add_node(k, *p) for k, p in dict(S=(28.0, 77.0), M=(28.01, 77.0), E=(28.01, 77.01),
                                                     W=(28.01, 76.99)).items())
    for a, b in ((s, m), (m, e), (m, w)):
        g.add_road(a, b, 1200, 40)
    snap = Snapshot(g.finish(), Conditions(3, traffic=False))
    right, left = turn_aware(g, snap, s, e), turn_aware(g, snap, s, w)
    assert right.cost - left.cost == pytest.approx(8)


def test_banned_turn_is_respected(delhi):
    snap = Snapshot(delhi, Conditions(9))
    assert delhi.banned
    for a, b in sorted(delhi.banned)[:20]:
        r = turn_aware(delhi, snap, delhi.src[a], delhi.dst[b])
        assert (a, b) not in set(zip(r.edges, r.edges[1:]))


def test_zone_fee_changes_the_cheapest_route(delhi):
    zone = {"lat": 28.622, "lon": 77.216, "radius_m": 2600}
    p = {x["name"]: x["node"] for x in delhi.places}
    a, b = p["IIT Delhi"], p["Red Fort"]
    free = turn_aware(delhi, Snapshot(delhi, Conditions(9, zone=zone)), a, b, "money")
    snap = Snapshot(delhi, Conditions(9, zone=zone, zone_fee=100))
    paid = turn_aware(delhi, snap, a, b, "money")
    front, _ = pareto_routes(delhi, snap, a, b)
    assert free.edges != paid.edges and sum(snap.tolls[e] for e in paid.edges) == 0
    assert front[-1][1] == pytest.approx(paid.cost, rel=0.006) and len(front) > 1


def test_diverse_routes_look_different(delhi):
    p = {x["name"]: x["node"] for x in delhi.places}
    r = diverse(delhi, Snapshot(delhi, Conditions(9)), p["IIT Delhi"], p["Red Fort"], 3)
    assert len(r) >= 2
    for x, y in itertools.combinations(r, 2):
        assert overlap(delhi, y.edges, x.edges) <= 0.6


def test_ev_charges_only_when_needed(delhi):
    p = {x["name"]: x["node"] for x in delhi.places}
    a, b = p["IIT Delhi"], p["Red Fort"]
    snap, v = Snapshot(delhi, Conditions(9)), VEHICLES["scooter"]
    full, low = ev_route(delhi, snap, a, b, v, 1.0), ev_route(delhi, snap, a, b, v, 0.15)
    assert full["charger"] is None and low["charger"] is not None
    assert low["charge_sec"] > 0 and min(level for _, level in low["trace"]) >= RESERVE - 1e-9
    assert low["arrive"] == pytest.approx(RESERVE)


def test_bad_inputs_are_refused():
    g = Graph("x")
    g.add_node("a", 1, 1), g.add_node("b", 1, 2)
    for bad in ((0, 40), (100, 0), (-5, 40)):
        with pytest.raises(ValueError):
            g.add_road(0, 1, *bad)
    for kw in ({"jams": {1: 0.5}}, {"tolls": {1: -3}}, {"zone_fee": -1}, {"petrol": 0}):
        with pytest.raises(ValueError):
            Conditions(9, **kw)
