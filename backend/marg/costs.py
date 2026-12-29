"""What an edge costs: time, distance, money and CO2, under live conditions.

`Conditions` is an overlay on the graph. The brief copies the whole graph for
every request; here closures, jams and tolls are looked up while searching, so
a request costs no copying and can never damage the shared graph.
"""
from .geo import haversine_m, turn_angle

# Simulated congestion over a day: (hour, level 0..1). Not a live feed.
RUSH = [(0, .05), (5, .05), (7, .35), (8.5, .85), (9.5, 1.0), (11, .7), (13, .5), (15, .5),
        (17, .85), (18.5, 1.0), (20, .75), (22, .3), (24, .05)]
# How strongly each road class feels the rush hour: 1.2 means 2.2x slower at peak.
SENSITIVITY = {"motorway": .8, "trunk": 1.1, "primary": 1.2, "secondary": 1.0, "tertiary": .7}
OTHER_ROADS = .35

PETROL_RS_PER_LITRE = 95.0   # assumption, change to today's price
CO2_G_PER_LITRE = 2310.0     # burning one litre of petrol
IDLE_LITRES_PER_SEC = 0.8 / 3600

# India drives on the left, so a RIGHT turn crosses oncoming traffic.
TURN_SEC = {"straight": 0.0, "left": 4.0, "right": 12.0, "u-turn": 45.0}


def congestion(hour):
    hour %= 24
    for (h0, c0), (h1, c1) in zip(RUSH, RUSH[1:]):
        if hour <= h1:
            return c0 + (c1 - c0) * (hour - h0) / (h1 - h0)
    return RUSH[-1][1]


def litres_per_km(kph):
    """U-shaped fuel curve: crawling wastes fuel idling, high speed fights the air."""
    return (80 / kph + 3.5 + 0.0004 * kph * kph) / 100


CHEAPEST_LITRES_PER_KM = min(litres_per_km(v) for v in range(5, 131))


def turn_kind(angle):
    a = abs(angle)
    return "straight" if a < 35 else "u-turn" if a > 165 else "right" if angle > 0 else "left"


class Conditions:
    """Departure time plus everything the user changed on the map."""

    def __init__(self, hour=9.0, closed=(), jams=None, tolls=None, traffic=True, turns=True,
                 petrol=PETROL_RS_PER_LITRE, zone=None, zone_fee=0.0):
        self.hour, self.traffic, self.turns, self.petrol = hour, traffic, turns, petrol
        self.closed = frozenset(closed)      # road numbers nobody may use
        self.jams = dict(jams or {})         # road number -> slowdown factor, at least 1
        self.tolls = dict(tolls or {})       # road number -> extra rupees
        self.zone, self.zone_fee = zone, zone_fee  # what-if congestion charge
        if zone_fee < 0 or petrol <= 0:
            raise ValueError("the zone fee must be >= 0 and the petrol price positive")
        if any(f < 1 for f in self.jams.values()) or any(t < 0 for t in self.tolls.values()):
            raise ValueError("jam factors must be >= 1 and tolls >= 0")


def seconds(g, e, cond, elapsed=0.0):
    """Travel time of edge e when it is entered `elapsed` seconds after departure."""
    sec = g.base_sec[e]
    if cond.traffic:
        sec *= 1 + SENSITIVITY.get(g.cls[e], OTHER_ROADS) * congestion(cond.hour + elapsed / 3600)
    if cond.jams:
        sec *= cond.jams.get(g.road[e], 1.0)
    return sec


def turn_seconds(g, a, b, cond):
    """Delay for going from edge a onto edge b; None when the turn is not allowed."""
    if (a, b) in g.banned:
        return None
    if g.road[a] == g.road[b] and len(g.out[g.dst[a]]) > 1:
        return None  # no U-turn in the middle of a road, except at a dead end
    if not cond.turns or len(g.out[g.dst[a]]) < 2:
        return 0.0
    return TURN_SEC[turn_kind(turn_angle(g.arrives[a], g.leaves[b]))]


def zone_nodes(g, zone):
    lat, lon, r = zone["lat"], zone["lon"], zone["radius_m"]
    return [haversine_m(a, b, lat, lon) <= r for a, b in zip(g.lat, g.lon)]


class Snapshot:
    """All edge costs with traffic frozen at the departure time.

    cost arrays: sec, rupees, co2 (grams), dist (metres). Closed edges are None
    in `sec`, which is the one place every algorithm checks.
    """

    def __init__(self, g, cond):
        self.g, self.cond = g, cond
        level = congestion(cond.hour) if cond.traffic else 0.0
        factor = {c: 1 + SENSITIVITY.get(c, OTHER_ROADS) * level for c in set(g.cls)}
        self.dist = g.dist
        self.sec = [b * factor[c] for b, c in zip(g.base_sec, g.cls)]
        extra = {}
        if cond.jams or cond.closed or cond.tolls:
            for e, r in enumerate(g.road):
                if r in cond.jams:
                    self.sec[e] *= cond.jams[r]
                if r in cond.tolls:
                    extra[e] = cond.tolls[r]
        if cond.zone and cond.zone_fee:  # pay on every road that crosses into the zone
            inside = zone_nodes(g, cond.zone)
            for e, (u, v) in enumerate(zip(g.src, g.dst)):
                if inside[v] and not inside[u]:
                    extra[e] = extra.get(e, 0.0) + cond.zone_fee
        litres = [d / 1000 * litres_per_km(d / s * 3.6) for d, s in zip(g.dist, self.sec)]
        self.co2 = [x * CO2_G_PER_LITRE for x in litres]
        self.rupees = [x * cond.petrol + t for x, t in zip(litres, g.toll)]
        self.tolls = list(g.toll)
        for e, t in extra.items():
            self.rupees[e] += t
            self.tolls[e] += t
        if cond.closed:
            for e, r in enumerate(g.road):
                if r in cond.closed:
                    self.sec[e] = None

    def objective(self, name, weights=(1.0, 0.0, 0.0)):
        """(cost per edge, cost per second of turning, lowest possible cost per metre)."""
        petrol_m = CHEAPEST_LITRES_PER_KM / 1000
        idle = IDLE_LITRES_PER_SEC
        if name == "time":
            return self.sec, 1.0, 1 / self.g.max_mps
        if name == "distance":
            return self.dist, 0.0, 1.0
        if name == "money":
            return self.rupees, idle * self.cond.petrol, petrol_m * self.cond.petrol
        if name == "eco":
            return self.co2, idle * CO2_G_PER_LITRE, petrol_m * CO2_G_PER_LITRE
        if name == "weighted":  # alpha*minutes + beta*km + gamma*rupees
            a, b, c = weights
            if min(weights) < 0 or max(weights) <= 0:
                raise ValueError("weights must be zero or more, and not all zero")
            cost = [None if s is None else a * s / 60 + b * d / 1000 + c * r
                    for s, d, r in zip(self.sec, self.dist, self.rupees)]
            return (cost, a / 60 + c * idle * self.cond.petrol,
                    a / 60 / self.g.max_mps + b / 1000 + c * petrol_m * self.cond.petrol)
        raise ValueError(f"unknown objective {name!r}")
