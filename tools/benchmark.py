"""Race the searches over random trips and print a table.

    python tools/benchmark.py [trips]
"""
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from marg import search  # noqa: E402
from marg.costs import Conditions, Snapshot  # noqa: E402
from marg.graph import load_graph  # noqa: E402

g = load_graph(ROOT / "data" / "delhi")
lm = search.Landmarks(g)
rnd = random.Random(7)
trips = [tuple(rnd.sample(range(len(g.lat)), 2)) for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 60)]

for title, cond in (("Free-flowing roads", Conditions(3, traffic=False)), ("Morning peak, 9:30", Conditions(9.5))):
    c = Snapshot(g, cond).sec
    line = lambda b: search.straight_line(g, b, 1 / g.max_mps)  # noqa: E731
    racers = {
        "Dijkstra": lambda a, b: search.dijkstra(g, c, c, a, b),
        "Two-way Dijkstra": lambda a, b: search.bidirectional(g, c, c, a, b),
        "A*": lambda a, b: search.best_first(g, c, c, a, b, line(b)),
        "A* with landmarks": lambda a, b: search.best_first(g, c, c, a, b, lm.heuristic(a, b)),
        "Greedy": lambda a, b: search.best_first(g, c, c, a, b, line(b), greedy=True),
    }
    truth = [search.dijkstra(g, c, c, a, b).cost for a, b in trips]
    print(f"\n{title}, {len(trips)} random trips\n")
    print("| Search | Junctions checked (median) | Time (median) | Optimal | Average extra trip time |")
    print("|---|---:|---:|---:|---:|")
    for name, run in racers.items():
        seen, ms, extra = [], [], []
        for (a, b), want in zip(trips, truth):
            t = time.perf_counter()
            r = run(a, b)
            ms.append((time.perf_counter() - t) * 1000)
            seen.append(len(r.settled))
            extra.append(sum(c[e] for e in r.edges) / want - 1)
        best = sum(x < 1e-6 for x in extra)
        print(f"| {name} | {statistics.median(seen):,.0f} | {statistics.median(ms):.0f} ms | {best} of {len(trips)} "
              f"| {statistics.mean(extra) * 100:.0f}% |")
