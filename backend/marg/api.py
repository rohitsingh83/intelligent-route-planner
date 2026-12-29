"""FastAPI service: validates requests, runs the engine, returns JSON.

Run from the project folder:  uvicorn marg.api:app --app-dir backend --port 8000
"""
import json
import os
import time
from contextlib import asynccontextmanager
from math import inf
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import alternatives as alt
from . import ev, search, tour
from .costs import Conditions, Snapshot, congestion
from .describe import drive, steps
from .geo import encode_polyline, haversine_m
from .graph import load_graph
from .pareto import pareto_routes, pick_spread
from .turns import leave_at, turn_aware

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MARG_DATA", ROOT / "data"))
MAX_SNAP_M = 1500
CITIES = {}


class City:
    def __init__(self, folder):
        self.info = json.loads((folder / "city.json").read_text(encoding="utf-8"))
        self.g = load_graph(folder)
        self.landmarks = search.Landmarks(self.g)
        land = folder / "land.json"
        self.land = json.loads(land.read_text()) if land.exists() else []


@asynccontextmanager
async def lifespan(_app):
    for folder in sorted(DATA.iterdir()):
        if (folder / "city.json").exists():
            CITIES[folder.name] = City(folder)
    yield


app = FastAPI(title="Marg: Intelligent Route Planner", version="1.0.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=2000)


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Live(BaseModel):
    """Conditions on the road. Roads are referred to by their number in /api/network."""
    hour: float = Field(9.0, ge=0, le=24)
    traffic: bool = True
    turns: bool = True
    closed: list[int] = Field([], max_length=200)
    jams: dict[int, float] = Field({}, max_length=200)
    tolls: dict[int, float] = Field({}, max_length=200)
    zone_fee: float = Field(0, ge=0, le=10_000)
    petrol: float = Field(95, gt=0, le=1000)


class Query(BaseModel):
    city: str = "delhi"
    live: Live = Live()


class Trip(Query):
    start: Point
    goal: Point


class RouteQuery(Trip):
    objective: Literal["time", "distance", "money", "eco", "weighted"] = "time"
    alpha: float = Field(1, ge=0, le=100, description="weight per minute")
    beta: float = Field(0, ge=0, le=100, description="weight per kilometre")
    gamma: float = Field(0, ge=0, le=100, description="weight per rupee")


class AlternativesQuery(Trip):
    method: Literal["pareto", "diverse", "yen"] = "pareto"
    k: int = Field(4, ge=1, le=8)


class EvQuery(Trip):
    vehicle: Literal["scooter", "car"] = "scooter"
    battery: float = Field(0.2, ge=0.05, le=1)


class TourQuery(Query):
    stops: list[Point] = Field(min_length=2, max_length=11)
    round_trip: bool = True


class Work:
    """A request with its city, conditions and snapped points resolved."""

    def __init__(self, q):
        if q.city not in CITIES:
            raise HTTPException(404, f"No city called {q.city!r}")
        self.city = CITIES[q.city]
        self.g = self.city.g
        n, live = len(self.g.road_name), q.live
        if any(not 0 <= r < n for r in (*live.closed, *live.jams, *live.tolls)):
            raise HTTPException(422, "Unknown road number")
        try:
            self.cond = Conditions(live.hour, live.closed, live.jams, live.tolls, live.traffic, live.turns, live.petrol,
                                   self.city.info["zone"], live.zone_fee)
        except ValueError as err:
            raise HTTPException(422, str(err)) from err
        self.snap = Snapshot(self.g, self.cond)
        if isinstance(q, Trip):
            self.start, self.goal = self.node(q.start), self.node(q.goal)

    def node(self, p):
        n = self.g.tree.nearest(p.lat, p.lon)
        if haversine_m(p.lat, p.lon, self.g.lat[n], self.g.lon[n]) > MAX_SNAP_M:
            raise HTTPException(422, "That point is outside the map area")
        return n

    def h(self):
        return self.city.landmarks.heuristic(self.start, self.goal)

    def route(self, edges, with_steps=False):
        g = self.g
        out = drive(g, self.snap, edges)
        out["line"] = encode_polyline(g.path_points(edges)) if edges else ""
        out["roads"] = sorted({g.road[e] for e in edges})
        if with_steps:
            out["steps"] = steps(g, edges)
        return out

    def best(self, objective, weights=(1, 0, 0)):
        t = time.perf_counter()
        try:
            r = turn_aware(self.g, self.snap, self.start, self.goal, objective, weights,
                           h=self.h() if objective == "time" else None)
        except ValueError as err:
            raise HTTPException(422, str(err)) from err
        if r.cost == inf:
            raise HTTPException(409, "No route: the closed roads cut these places off")
        return r, round((time.perf_counter() - t) * 1000, 1)


@app.get("/api/cities")
def cities():
    return [{"id": k, **c.info, "nodes": len(c.g.lat), "roads": len(c.g.road_name), "edges": len(c.g.src),
             "places": [{"name": p["name"], "lat": p["lat"], "lon": p["lon"]} for p in c.g.places],
             "chargers": [{"name": p["name"], "lat": p["lat"], "lon": p["lon"]} for p in c.g.chargers]}
            for k, c in CITIES.items()]


@app.get("/api/network/{city}")
def network(city: str):
    """Everything the browser needs to draw the map without a tile server."""
    if city not in CITIES:
        raise HTTPException(404, f"No city called {city!r}")
    c = CITIES[city]
    one_way = [1] * len(c.g.road_name)
    cls = [""] * len(c.g.road_name)
    for e, r in enumerate(c.g.road):
        cls[r] = c.g.cls[e]
        if c.g.flipped[e]:
            one_way[r] = 0
    return {"nodes": [[round(a, 5), round(b, 5)] for a, b in zip(c.g.lat, c.g.lon)],
            "lines": c.g.road_geom, "class": cls, "one_way": one_way, "names": c.g.road_name, "land": c.land}


@app.post("/api/route")
def route(q: RouteQuery):
    w = Work(q)
    r, ms = w.best(q.objective, (q.alpha, q.beta, q.gamma))
    return {**w.route(r.edges, True), "objective": q.objective, "looked_at": len(r.settled), "ms": ms}


@app.post("/api/compare")
def compare(q: Trip):
    """The same trip under all four goals."""
    w, out = Work(q), {}
    for objective in ("time", "distance", "money", "eco"):
        r, ms = w.best(objective)
        out[objective] = {**w.route(r.edges, True), "looked_at": len(r.settled), "ms": ms}
    return out


@app.post("/api/alternatives")
def alternatives(q: AlternativesQuery):
    w = Work(q)
    g, snap, complete = w.g, w.snap, True
    if q.method == "pareto":
        found, complete = pareto_routes(g, snap, w.start, w.goal)
        paths = [p for _, _, p in pick_spread(found, q.k)]
    elif q.method == "diverse":
        paths = [r.edges for r in alt.diverse(g, snap, w.start, w.goal, q.k, h=w.h())]
    else:
        paths = [r.edges for r in alt.yen(g, snap.sec, snap.sec, w.start, w.goal, q.k)]
    if not paths:
        raise HTTPException(409, "No route: the closed roads cut these places off")
    return {"method": q.method, "complete": complete, "routes": [w.route(p, True) for p in paths]}


RACERS = ("dijkstra", "bidirectional", "astar", "alt", "greedy")


@app.post("/api/race")
def race(q: Trip):
    """Five searches, same trip, same costs. `settled` is the replay for the map."""
    w = Work(q)
    g, sec, a, b = w.g, w.snap.sec, w.start, w.goal
    line = lambda: search.straight_line(g, b, 1 / g.max_mps)  # noqa: E731
    run = {
        "dijkstra": lambda: search.dijkstra(g, sec, sec, a, b),
        "bidirectional": lambda: search.bidirectional(g, sec, sec, a, b),
        "astar": lambda: search.best_first(g, sec, sec, a, b, line()),
        "alt": lambda: search.best_first(g, sec, sec, a, b, w.h()),
        "greedy": lambda: search.best_first(g, sec, sec, a, b, line(), greedy=True),
    }
    out = {}
    for name in RACERS:
        t = time.perf_counter()
        r = run[name]()
        ms = (time.perf_counter() - t) * 1000
        if r.cost == inf:
            raise HTTPException(409, "No route: the closed roads cut these places off")
        out[name] = {"ms": round(ms, 1), "seconds": round(sum(sec[e] for e in r.edges), 1),
                     "count": len(r.settled), "settled": r.settled,
                     "line": encode_polyline(g.path_points(r.edges)) if r.edges else ""}
    return out


@app.post("/api/departures")
def departures(q: Trip):
    """Door-to-door time for every half hour from 6 am to 11 pm."""
    w, out = Work(q), []
    for i in range(12, 47):
        w.cond.hour = i / 2
        r = leave_at(w.g, w.snap, w.start, w.goal)
        if r.cost == inf:
            raise HTTPException(409, "No route: the closed roads cut these places off")
        out.append({"hour": i / 2, "seconds": round(r.cost), "congestion": round(congestion(i / 2), 2)})
    return out


@app.post("/api/ev")
def electric(q: EvQuery):
    w, v = Work(q), ev.VEHICLES[q.vehicle]
    r = ev.ev_route(w.g, w.snap, w.start, w.goal, v, q.battery)
    if r is None:
        raise HTTPException(409, "Out of reach: no charger on this map makes the trip possible at this battery level")
    trace = r["trace"]
    keep = max(1, len(trace) // 160)
    thin = [p for i, p in enumerate(trace)
            if i % keep == 0 or i == len(trace) - 1 or p[1] > trace[i - 1][1] or
            (i + 1 < len(trace) and trace[i + 1][1] > p[1])]
    out = w.route(r["edges"])
    return {**out, "vehicle": v.name, "battery_kwh": v.battery_kwh, "charge_kw": v.charge_kw,
            "charger": w.g.chargers[r["charger"]] if r["charger"] is not None else None,
            "charge_sec": round(r["charge_sec"]), "total_sec": round(out["seconds"] + r["charge_sec"]),
            "arrive": round(r["arrive"], 4), "trace": [[round(d), round(b, 4)] for d, b in thin]}


@app.post("/api/tour")
def delivery(q: TourQuery):
    w = Work(q)
    nodes = [w.node(p) for p in q.stops]
    cost, parents = tour.matrix(w.g, w.snap, nodes)
    total, order = tour.held_karp(cost, q.round_trip)
    if total == inf:
        raise HTTPException(409, "No route: the closed roads cut these places off")
    legs = tour.tour_legs(w.g, parents, nodes, order, q.round_trip)
    greedy = tour.nearest_neighbour(cost)
    return {"order": order, "seconds": round(total), "greedy_order": greedy,
            "greedy_seconds": round(tour.tour_cost(cost, greedy, q.round_trip)),
            "typed_seconds": round(tour.tour_cost(cost, list(range(len(nodes))), q.round_trip)),
            "legs": [{"line": encode_polyline(w.g.path_points(p)) if p else "",
                      "seconds": round(sum(w.snap.sec[e] for e in p)), "metres": round(sum(w.g.dist[e] for e in p))}
                     for p in legs]}


web = ROOT / "frontend" / "dist"
if web.exists():
    app.mount("/", StaticFiles(directory=web, html=True), name="web")
