import pytest
from fastapi.testclient import TestClient
from marg.api import app

IIT, FORT = {"lat": 28.5457, "lon": 77.1928}, {"lat": 28.6562, "lon": 77.2410}
TRIP = {"start": IIT, "goal": FORT}


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


def test_cities_and_network(api):
    got = {c["id"]: c for c in api.get("/api/cities").json()}
    assert got["grid"]["nodes"] == 25 and got["delhi"]["nodes"] > 30_000
    net = api.get("/api/network/grid").json()
    assert len(net["lines"]) == 41 and sum(net["one_way"]) == 1
    assert api.get("/api/network/atlantis").status_code == 404


def test_route_adds_up(api):
    r = api.post("/api/route", json=TRIP).json()
    assert sum(s["metres"] for s in r["steps"]) == pytest.approx(r["metres"], abs=len(r["steps"]))
    assert r["steps"][0]["turn"] == "start" and 10_000 < r["metres"] < 30_000


def test_each_goal_wins_its_own_column(api):
    r = api.post("/api/compare", json={**TRIP, "live": {"hour": 9, "zone_fee": 100}}).json()
    for goal, column in (("time", "seconds"), ("distance", "metres"), ("money", "rupees")):
        assert r[goal][column] <= min(x[column] for x in r.values()) * 1.02


def test_race_optimal_racers_agree(api):
    r = api.post("/api/race", json=TRIP).json()
    best = r["dijkstra"]["seconds"]
    assert all(r[k]["seconds"] == pytest.approx(best, abs=0.2) for k in ("bidirectional", "astar", "alt"))
    assert r["greedy"]["seconds"] >= best and r["alt"]["count"] < r["dijkstra"]["count"]


@pytest.mark.parametrize("method", ["pareto", "diverse", "yen"])
def test_alternatives(api, method):
    r = api.post("/api/alternatives", json={**TRIP, "method": method, "k": 3}).json()
    assert 1 <= len(r["routes"]) <= 3


def test_departures_peak_is_slower(api):
    r = {x["hour"]: x["seconds"] for x in api.post("/api/departures", json=TRIP).json()}
    assert len(r) == 35 and r[9.5] > r[6] and r[18.5] > r[22]


def test_ev_and_tour(api):
    r = api.post("/api/ev", json={**TRIP, "battery": 0.15}).json()
    assert r["charger"] and r["total_sec"] > r["seconds"]
    stops = [IIT, FORT, {"lat": 28.5535, "lon": 77.2588}, {"lat": 28.6129, "lon": 77.2294}]
    t = api.post("/api/tour", json={"stops": stops}).json()
    assert sorted(t["order"]) == [0, 1, 2, 3] and len(t["legs"]) == 4
    assert t["seconds"] <= min(t["greedy_seconds"], t["typed_seconds"])


def test_same_start_and_goal(api):
    same = {"start": IIT, "goal": IIT}
    for path in ("route", "compare", "race", "alternatives", "departures", "ev"):
        assert api.post(f"/api/{path}", json=same).status_code == 200, path


@pytest.mark.parametrize("change,code", [
    ({"city": "atlantis"}, 404), ({"live": {"hour": 30}}, 422), ({"live": {"closed": [10**7]}}, 422),
    ({"live": {"jams": {"3": 0.2}}}, 422), ({"goal": {"lat": 19.07, "lon": 72.87}}, 422),
    ({"objective": "weighted", "alpha": 0}, 422), ({"objective": "teleport"}, 422)])
def test_bad_requests(api, change, code):
    assert api.post("/api/route", json={**TRIP, **change}).status_code == code
