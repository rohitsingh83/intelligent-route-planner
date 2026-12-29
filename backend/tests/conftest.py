import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from marg.graph import Graph, load_graph  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="session")
def grid():
    return load_graph(DATA / "grid")


@pytest.fixture(scope="session")
def delhi():
    return load_graph(DATA / "delhi")


def random_city(seed, n=30):
    """A messy random road network: one-ways, tolls, mixed speeds, dead ends."""
    rnd = random.Random(seed)
    g = Graph(f"random{seed}")
    for i in range(n):
        g.add_node(str(i), 28.5 + rnd.random() * 0.05, 77.2 + rnd.random() * 0.05)
    from marg.geo import haversine_m
    pairs = set()
    for i in range(1, n):
        pairs.add((rnd.randrange(i), i))
    while len(pairs) < n * 2:
        a, b = rnd.sample(range(n), 2)
        if (b, a) not in pairs:
            pairs.add((a, b))
    for i, (a, b) in enumerate(sorted(pairs)):
        d = haversine_m(g.lat[a], g.lon[a], g.lat[b], g.lon[b]) * rnd.uniform(1, 1.6)
        g.add_road(a, b, d, rnd.choice([20, 35, 50, 70]), rnd.choice([0, 0, 0, 15, 40]),
                   rnd.random() < 0.25, rnd.choice(["residential", "primary", "secondary"]))
    return g.finish()
