import heapq
import random

import networkx as nx
import pytest
from marg.geo import decode_polyline, encode_polyline, haversine_m, turn_angle
from marg.heap import IndexedMinHeap
from marg.kdtree import KDTree
from marg.scc import largest_component


def test_heap_matches_heapq():
    rnd = random.Random(1)
    mine, items = IndexedMinHeap(), {}
    for _ in range(5000):
        k, p = rnd.randrange(800), rnd.random()
        mine.push_or_decrease(k, p)
        items[k] = min(p, items.get(k, 2))
    theirs = [(p, k) for k, p in items.items()]
    heapq.heapify(theirs)
    assert [mine.pop() for _ in range(len(mine))] == [heapq.heappop(theirs) for _ in range(len(theirs))]


def test_heap_ignores_a_higher_priority():
    h = IndexedMinHeap()
    h.push_or_decrease("a", 1)
    h.push_or_decrease("a", 5)
    assert len(h) == 1 and h.pop() == (1, "a") and "a" not in h


def test_kdtree_matches_brute_force():
    rnd = random.Random(2)
    lats = [28 + rnd.random() for _ in range(700)]
    lons = [77 + rnd.random() for _ in range(700)]
    t = KDTree(lats, lons)
    for _ in range(300):
        q = 28 + rnd.random(), 77 + rnd.random()
        d = [(a - q[0]) ** 2 + ((b - q[1]) * t._k) ** 2 for a, b in zip(lats, lons)]
        assert d[t.nearest(*q)] == min(d)


@pytest.mark.parametrize("seed", range(20))
def test_scc_matches_networkx(seed):
    g = nx.gnp_random_graph(60, 0.025, seed=seed, directed=True)
    mine = largest_component([list(g[u]) for u in range(60)])
    sizes = [c for c in nx.strongly_connected_components(g)]
    assert mine in sizes and len(mine) == max(map(len, sizes))


def test_polyline_round_trip():
    pts = [(28.54571, 77.1928), (28.5, 77.0), (-1.5, -0.00001)]
    assert decode_polyline(encode_polyline(pts)) == pts
    assert encode_polyline([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


def test_geometry():
    assert haversine_m(28, 77, 29, 77) == pytest.approx(111_195, rel=1e-3)
    assert turn_angle(0, 90) == 90 and turn_angle(350, 10) == 20 and turn_angle(10, 280) == -90
