# Marg मार्ग: an intelligent route planner for Delhi

**[Try it live](https://marg-route-planner.vercel.app)** (the first visit after a quiet spell takes a few seconds to start)

Plan a trip across the real road network of Delhi, change the conditions, and watch the graph algorithms that find the answer. Every algorithm is written from scratch in Python: the app uses no graph library.

![Fastest, shortest, cheapest and least-fuel routes compared](docs/screenshots/route.jpg)

## What it does

**Route.** Compares the fastest, shortest, cheapest and least-fuel routes side by side, or lets you weigh time, distance and money yourself. It gives turn-by-turn steps, says why the route won, and finds the best time to leave.

**Race.** Five searches look for the same route at the same speed: Dijkstra, two-way Dijkstra, A*, A* with landmarks, and greedy. You see how much of the city each one has to check.

![Dijkstra spreading across south Delhi](docs/screenshots/race.jpg)

**Options.** Finds every fair trade between time and money. Try a ₹60 charge to enter central Delhi and see when a detour pays off.

![Time against money with a central charge](docs/screenshots/tradeoffs.jpg)

**Electric.** Plans a scooter or car trip on a low battery and picks the charger that gets you there soonest.

![A scooter trip with a charging stop](docs/screenshots/electric.jpg)

**Deliveries.** Puts up to 10 stops in the best possible order and shows what that saves.

![Six deliveries in the best order](docs/screenshots/deliveries.jpg)

**Live changes.** Click any road to close it, jam it or put a toll on it. The route updates at once.

![Two closed roads force a new route](docs/screenshots/closure.jpg)

## Algorithms

| Problem | Method | File |
|---|---|---|
| Priority queue | Indexed binary heap with decrease-key | `backend/marg/heap.py` |
| Nearest junction to a click | k-d tree | `backend/marg/kdtree.py` |
| Streets you can enter but not leave | Strongly connected components (Kosaraju) | `backend/marg/scc.py` |
| Shortest path | Dijkstra, two-way Dijkstra, A*, A* with landmarks (ALT) | `backend/marg/search.py` |
| Turn delays and banned turns | A* on the edge-based graph | `backend/marg/turns.py` |
| Traffic that changes during the trip | Time-dependent search | `backend/marg/turns.py` |
| Time against money | Bi-objective A* (exact Pareto front) | `backend/marg/pareto.py` |
| Other routes | Yen's k shortest paths, penalty method | `backend/marg/alternatives.py` |
| Charging stop | Four Dijkstra trees that meet at the chargers | `backend/marg/ev.py` |
| Order of deliveries | Held-Karp dynamic programming | `backend/marg/tour.py` |

## Results

Medians over 60 random trips, from `python tools/benchmark.py`. Times depend on the computer.

Free-flowing roads, 60 random trips

| Search | Junctions checked (median) | Time (median) | Optimal | Average extra trip time |
|---|---:|---:|---:|---:|
| Dijkstra | 15,125 | 59 ms | 60 of 60 | 0% |
| Two-way Dijkstra | 7,470 | 27 ms | 60 of 60 | 0% |
| A* | 9,503 | 40 ms | 60 of 60 | 0% |
| A* with landmarks | 1,372 | 9 ms | 60 of 60 | 0% |
| Greedy | 160 | 1 ms | 0 of 60 | 53% |

Morning peak, 9:30, 60 random trips

| Search | Junctions checked (median) | Time (median) | Optimal | Average extra trip time |
|---|---:|---:|---:|---:|
| Dijkstra | 15,017 | 57 ms | 60 of 60 | 0% |
| Two-way Dijkstra | 8,370 | 28 ms | 60 of 60 | 0% |
| A* | 12,280 | 49 ms | 60 of 60 | 0% |
| A* with landmarks | 7,476 | 33 ms | 60 of 60 | 0% |
| Greedy | 160 | 1 ms | 0 of 60 | 37% |

At rush hour both kinds of A* save less, because their guesses assume empty roads. That keeps the guess optimistic, which is what guarantees the best answer.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest backend/tests
```

The tests run every search on 25 random cities and compare the answers with NetworkX, brute force, or a slower and simpler method. NetworkX is a referee in the tests only.

## Run it

With Docker:

```bash
docker build -t marg . && docker run -p 8000:8000 marg
```

Or with Python 3.11+ and Node 22:

```bash
pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
uvicorn marg.api:app --app-dir backend --port 8000
```

Then open http://localhost:8000. The API is documented at http://localhost:8000/docs. For frontend work, run `npm run dev` in `frontend` beside the server.

## How it fits together

```
CSV files -> Graph (adjacency lists) -> Snapshot (costs under today's conditions) -> search -> FastAPI -> React and Leaflet
```

Closures, jams and tolls sit in a small overlay, so a request never copies or changes the shared graph. The browser draws the map itself from the same road data, so it needs no map tiles or API key.

## What is real and what is assumed

- **Real:** roads, one-way streets, 36 banned turns, some speed limits, parks, water and charger locations. See [data/README.md](data/README.md).
- **Assumed:** the daily traffic pattern, default speeds where the map has none, turn delays, petrol at ₹95 a litre, fuel and battery use, and charging speed. The central charge is a what-if, not a real toll.
- **Left out:** traffic signals and live traffic. The race, "Next fastest", electric and delivery planners choose roads without turn delays. An electric trip has at most one charging stop.

Tech: Python, FastAPI, React, TypeScript, Leaflet, Docker, GitHub Actions.
