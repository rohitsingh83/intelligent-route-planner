"""Turn a list of edges into what people read: totals and turn-by-turn steps."""
from .costs import IDLE_LITRES_PER_SEC, CO2_G_PER_LITRE, litres_per_km, seconds, turn_kind, turn_seconds
from .geo import turn_angle


def drive(g, snap, edges):
    """Drive the route with the clock running and add everything up."""
    cond, t, prev = snap.cond, 0.0, None
    metres = litres = tolls = waiting = 0.0
    for e in edges:
        if prev is not None:
            w = turn_seconds(g, prev, e, cond) or 0.0
            t += w
            waiting += w
        s = seconds(g, e, cond, t)
        t += s
        metres += g.dist[e]
        litres += g.dist[e] / 1000 * litres_per_km(g.dist[e] / s * 3.6)
        tolls += snap.tolls[e]
        prev = e
    litres += waiting * IDLE_LITRES_PER_SEC
    return {"seconds": round(t, 1), "metres": round(metres, 1), "rupees": round(litres * cond.petrol + tolls, 1),
            "tolls": round(tolls, 1), "co2_g": round(litres * CO2_G_PER_LITRE), "turn_seconds": round(waiting)}


def steps(g, edges):
    """Merge consecutive edges on the same road into one instruction."""
    out, prev = [], None
    for e in edges:
        name = g.road_name[g.road[e]]
        kind = None
        if prev is not None and len(g.out[g.dst[prev]]) > 1:
            kind = turn_kind(turn_angle(g.arrives[prev], g.leaves[e]))
        same = out and (name == out[-1]["road"] or not name) and kind in (None, "straight")
        if same:
            out[-1]["metres"] += g.dist[e]
        else:
            out.append({"turn": "start" if prev is None else kind or "straight", "road": name,
                        "metres": g.dist[e], "at": [g.lat[g.src[e]], g.lon[g.src[e]]]})
        prev = e
    for s in out:
        s["metres"] = round(s["metres"])
        s["road"] = s["road"] or "unnamed road"
    return out
