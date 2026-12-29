"""The road network as a weighted directed graph stored in adjacency lists.

A CSV row is a *road*. A two-way road becomes two directed *edges*, a one-way
road becomes one. Edges are integers, and every attribute is a list indexed by
edge number, which is much lighter than one object per edge.
"""
import csv
from pathlib import Path

from .geo import bearing, decode_polyline, encode_polyline
from .kdtree import KDTree


class Graph:
    def __init__(self, name):
        self.name = name
        self.lat, self.lon, self.node_id = [], [], []
        self.out, self.into = [], []  # node -> outgoing / incoming edge numbers
        # one entry per directed edge
        self.src, self.dst, self.dist, self.speed, self.base_sec = [], [], [], [], []
        self.toll, self.cls, self.road, self.flipped = [], [], [], []
        self.leaves, self.arrives = [], []  # compass bearing at the start / end of the edge
        # one entry per road
        self.road_name, self.road_geom = [], []
        self.banned = set()  # (incoming edge, outgoing edge) pairs
        self.places, self.chargers = [], []

    def add_node(self, node_id, lat, lon):
        self.node_id.append(node_id)
        self.lat.append(lat)
        self.lon.append(lon)
        self.out.append([])
        self.into.append([])
        return len(self.lat) - 1

    def add_road(self, u, v, dist, speed, toll=0.0, one_way=False, cls="residential", name="", geom=None):
        if dist <= 0 or speed <= 0:
            raise ValueError("distance and speed must be positive")
        r = len(self.road_name)
        pts = decode_polyline(geom) if geom else [(self.lat[u], self.lon[u]), (self.lat[v], self.lon[v])]
        if len(pts) < 2:
            pts = [(self.lat[u], self.lon[u]), (self.lat[v], self.lon[v])]
        self.road_name.append(name)
        self.road_geom.append(geom or encode_polyline(pts))
        start, end = bearing(*pts[0], *pts[1]), bearing(*pts[-2], *pts[-1])
        self._edge(u, v, dist, speed, toll, cls, r, False, start, end)
        if not one_way:
            self._edge(v, u, dist, speed, toll, cls, r, True, (end + 180) % 360, (start + 180) % 360)
        return r

    def _edge(self, u, v, dist, speed, toll, cls, road, flipped, leaves, arrives):
        e = len(self.src)
        for column, value in ((self.src, u), (self.dst, v), (self.dist, dist), (self.speed, speed),
                              (self.base_sec, dist / (speed / 3.6)), (self.toll, toll), (self.cls, cls),
                              (self.road, road), (self.flipped, flipped),
                              (self.leaves, leaves), (self.arrives, arrives)):
            column.append(value)
        self.out[u].append(e)
        self.into[v].append(e)

    def finish(self):
        self.tree = KDTree(self.lat, self.lon)
        self.max_mps = max(self.speed) / 3.6
        return self

    def edge_points(self, e):
        pts = decode_polyline(self.road_geom[self.road[e]])
        return pts[::-1] if self.flipped[e] else pts

    def path_points(self, edges):
        pts = []
        for e in edges:
            seg = self.edge_points(e)
            pts += seg[1:] if pts else seg
        return pts


def _rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def load_graph(folder):
    """Load a data folder: roads.csv plus optional nodes, turn bans, chargers, places.

    roads.csv may follow the course schema, with lat_u, lon_u, lat_v, lon_v in
    each row, or refer to a separate nodes.csv, which avoids repeating them.
    """
    folder = Path(folder)
    g, index = Graph(folder.name), {}
    if (folder / "nodes.csv").exists():
        for r in _rows(folder / "nodes.csv"):
            index[r["id"]] = g.add_node(r["id"], float(r["lat"]), float(r["lon"]))
    for r in _rows(folder / "roads.csv"):
        for end in "uv":
            if r[end] not in index:
                index[r[end]] = g.add_node(r[end], float(r["lat_" + end]), float(r["lon_" + end]))
        g.add_road(index[r["u"]], index[r["v"]], float(r["distance_m"]), float(r["speed_kph"]), float(r["toll"]),
                   r["one_way"] == "1", r["road_class"], r.get("name") or "", r.get("geometry"))
    if (folder / "banned_turns.csv").exists():
        by_road = {}
        for e, road in enumerate(g.road):
            by_road.setdefault(road, []).append(e)
        for r in _rows(folder / "banned_turns.csv"):
            via = index[r["via_node"]]
            for a in by_road[int(r["from_road"])]:
                for b in by_road[int(r["to_road"])]:
                    if g.dst[a] == via == g.src[b]:
                        g.banned.add((a, b))
    g.finish()
    for file, target in (("chargers.csv", g.chargers), ("places.csv", g.places)):
        if (folder / file).exists():
            for r in _rows(folder / file):
                lat, lon = float(r["lat"]), float(r["lon"])
                target.append({"name": r["name"], "lat": lat, "lon": lon, "node": g.tree.nearest(lat, lon)})
    return g
