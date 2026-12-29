"""Turn raw Overture Maps parquet extracts into the small CSV files the app loads.

You only need this to rebuild the Delhi data or to import another city; the
ready-made files are already in data/delhi.

    pip install pyarrow shapely
    python tools/fetch_overture.py "theme=transportation/type=segment/"   raw/seg.pq     77.13,28.49,77.29,28.66
    python tools/fetch_overture.py "theme=transportation/type=connector/" raw/con.pq     77.13,28.49,77.29,28.66
    python tools/fetch_overture.py "theme=places/type=place/"             raw/place.pq   77.13,28.49,77.29,28.66
    python tools/fetch_overture.py "theme=base/type=water/"               raw/water.pq   77.13,28.49,77.29,28.66
    python tools/fetch_overture.py "theme=base/type=land_use/"            raw/landuse.pq 77.13,28.49,77.29,28.66
    python tools/import_overture.py raw data/delhi

Steps: keep drivable roads -> split them at junctions -> read one-way, speed
and turn rules -> keep the largest strongly connected part (so every place can
reach every other) -> merge nodes that are not real junctions -> write CSV.
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
from shapely import wkb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from marg.geo import encode_polyline, haversine_m, simplify  # noqa: E402
from marg.scc import largest_component  # noqa: E402

DEFAULT_SPEED = {
    "motorway": 70, "trunk": 60, "primary": 50, "secondary": 45, "tertiary": 35,
    "unclassified": 30, "residential": 22, "living_street": 15,
}


def covers(rule, at):
    b = rule.get("between")
    return not b or (b[0] or 0) <= at <= (b[1] if b[1] is not None else 1)


def access(seg, at):
    """(forward allowed, backward allowed) for a car at position `at` of a segment."""
    fwd = back = True
    for r in seg["access_restrictions"] or []:
        if not covers(r, at):
            continue
        w = r["when"] or {}
        if w.get("during") or w.get("vehicle"):
            continue  # time windows and truck limits are outside this model
        modes = w.get("mode")
        if modes and not {"motor_vehicle", "car"} & set(modes):
            continue
        if w.get("recognized") or w.get("using"):
            if r["access_type"] == "allowed":
                return False, False  # private or customers only
            continue
        ok = r["access_type"] != "denied"
        if w.get("heading") != "backward":
            fwd = ok
        if w.get("heading") != "forward":
            back = ok
    return fwd, back


def speed(seg, at):
    for r in seg["speed_limits"] or []:
        w = r["when"] or {}
        if covers(r, at) and r["max_speed"] and not any(w.get(k) for k in ("during", "mode", "vehicle", "using")):
            v = r["max_speed"]
            return round(v["value"] * (1.609 if v["unit"] == "mph" else 1))
    s = DEFAULT_SPEED[seg["class"]]
    return round(s * 0.7) if seg["subclass"] == "link" else s


def split(coords, cuts):
    """Cut a polyline at fractions of its length; yields one coordinate list per piece."""
    cum = [0.0]
    for a, b in zip(coords, coords[1:]):
        cum.append(cum[-1] + haversine_m(a[1], a[0], b[1], b[0]))
    total = cum[-1] or 1

    def point(d):
        for i in range(1, len(cum)):
            if d <= cum[i]:
                t = (d - cum[i - 1]) / ((cum[i] - cum[i - 1]) or 1)
                a, b = coords[i - 1], coords[i]
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        return coords[-1]

    for lo, hi in zip(cuts, cuts[1:]):
        a, b = lo * total, hi * total
        yield [point(a)] + [c for c, d in zip(coords, cum) if a + 1e-6 < d < b - 1e-6] + [point(b)]


def length(coords):
    return sum(haversine_m(a[1], a[0], b[1], b[0]) for a, b in zip(coords, coords[1:]))


def main(raw, out):
    raw, out = Path(raw), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    segs = [s for s in pq.read_table(raw / "seg.pq").to_pylist()
            if s["subtype"] == "road" and s["class"] in DEFAULT_SPEED]
    pos = {}
    for c in pq.read_table(raw / "con.pq", columns=["id", "geometry"]).to_pylist():
        p = wkb.loads(c["geometry"])
        pos[c["id"]] = (p.x, p.y)

    # rows: [u, v, coords, speed, one_way, class, name, segment id]
    rows, bans = [], []
    for s in segs:
        cons = sorted(s["connectors"], key=lambda c: c["at"])
        if len(cons) < 2:
            continue
        geom = list(wkb.loads(s["geometry"]).coords)
        for a, b, piece in zip(cons, cons[1:], split(geom, [c["at"] for c in cons])):
            u, v = a["connector_id"], b["connector_id"]
            mid = (a["at"] + b["at"]) / 2
            fwd, back = access(s, mid)
            if u == v or u not in pos or v not in pos or not (fwd or back):
                continue
            if not fwd:
                u, v, piece = v, u, piece[::-1]
            rows.append([u, v, piece, speed(s, mid), int(not (fwd and back)), s["class"],
                         (s["names"] or {}).get("primary") or "", s["id"]])
        for t in s["prohibited_transitions"] or []:
            w = t["when"] or {}
            if len(t["sequence"]) == 1 and not (w.get("during") or w.get("vehicle") or w.get("mode")):
                bans.append((s["id"], t["sequence"][0]["connector_id"], t["sequence"][0]["segment_id"]))

    # Largest strongly connected component (our own Kosaraju).
    ids = {}
    for r in rows:
        ids.setdefault(r[0], len(ids))
        ids.setdefault(r[1], len(ids))
    adj = [[] for _ in ids]
    for r in rows:
        adj[ids[r[0]]].append(ids[r[1]])
        if not r[4]:
            adj[ids[r[1]]].append(ids[r[0]])
    keep = largest_component(adj)
    rows = [r for r in rows if ids[r[0]] in keep and ids[r[1]] in keep]
    print("strongly connected:", len(keep), "of", len(ids), "nodes;", len(rows), "road pieces")

    # Merge pass-through nodes: exactly two road pieces with identical attributes.
    fixed = {via for _, via, _ in bans}
    at = defaultdict(set)
    for i, r in enumerate(rows):
        at[r[0]].add(i)
        at[r[1]].add(i)
    alive = [True] * len(rows)
    for n in list(at):
        if n in fixed or len(at[n]) != 2:
            continue
        i, j = at[n]
        a, b = rows[i], rows[j]
        if a[3:7] != b[3:7]:
            continue
        if a[4]:  # one-way: must flow through
            if a[0] == n:
                i, j, a, b = j, i, b, a
            if a[1] != n or b[0] != n:
                continue
        else:
            if a[0] == n:
                a[0], a[1], a[2] = a[1], a[0], a[2][::-1]
            if b[1] == n:
                b[0], b[1], b[2] = b[1], b[0], b[2][::-1]
        if a[0] == b[1] or a[0] == n or b[1] == n:
            continue
        at[b[1]].discard(j)
        at[b[1]].add(i)
        a[1], a[2] = b[1], a[2] + b[2][1:]
        alive[j] = False
        del at[n]
    rows = [r for r, ok in zip(rows, alive) if ok]

    order = {}
    for r in rows:
        order.setdefault(r[0], len(order))
        order.setdefault(r[1], len(order))
    print("after merging:", len(order), "nodes;", len(rows), "roads")
    with open(out / "nodes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "lat", "lon"])
        for n in order:
            w.writerow([order[n], round(pos[n][1], 6), round(pos[n][0], 6)])
    with open(out / "roads.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow("u,v,distance_m,speed_kph,toll,one_way,road_class,name,geometry".split(","))
        for r in rows:
            shape = simplify([(c[1], c[0]) for c in r[2]], 2.5)
            w.writerow([order[r[0]], order[r[1]], round(max(length(r[2]), 1), 1), r[3], 0, r[4], r[5], r[6],
                        encode_polyline(shape)])
    ends = defaultdict(list)
    for i, r in enumerate(rows):
        ends[r[7], r[0]].append(i)
        ends[r[7], r[1]].append(i)
    with open(out / "banned_turns.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["from_road", "via_node", "to_road"])
        n = 0
        for a, via, b in bans:
            for i in ends.get((a, via), []):
                for j in ends.get((b, via), []):
                    if i != j:
                        w.writerow([i, order[via], j])
                        n += 1
    print("banned turns:", n)
    places(raw, out, [(pos[n][1], pos[n][0]) for n in order])


def places(raw, out, nodes):
    lat0, lat1 = min(n[0] for n in nodes), max(n[0] for n in nodes)
    lon0, lon1 = min(n[1] for n in nodes), max(n[1] for n in nodes)
    chargers = []
    for p in pq.read_table(raw / "place.pq", columns=["geometry", "names", "taxonomy", "confidence"]).to_pylist():
        if "charg" in str(p["taxonomy"]) and p["confidence"] >= 0.5:
            g = wkb.loads(p["geometry"])
            if lat0 < g.y < lat1 and lon0 < g.x < lon1:
                chargers.append([p["names"]["primary"], round(g.y, 6), round(g.x, 6)])
    with open(out / "chargers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "lat", "lon"])
        w.writerows(sorted(chargers))
    print("chargers:", len(chargers))

    shapes = []
    for file, kind, classes in (("water", "water", {"river", "lake", "reservoir", "water", "pond", "canal"}),
                                ("landuse", "park", {"park", "garden", "golf_course", "nature_reserve", "forest"})):
        for p in pq.read_table(raw / f"{file}.pq", columns=["geometry", "class"]).to_pylist():
            if p["class"] not in classes:
                continue
            g = wkb.loads(p["geometry"])
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon" or poly.area * 111_000 * 97_000 < 6000:
                    continue
                shapes.append({"k": kind, "p": encode_polyline(
                    simplify([(y, x) for x, y, *_ in poly.exterior.coords], 6))})
    (out / "land.json").write_text(json.dumps(shapes))
    print("land shapes:", len(shapes))


if __name__ == "__main__":
    main(*sys.argv[1:3])
