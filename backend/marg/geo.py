"""Small geometry helpers: distance, bearing, polyline encoding and simplification."""
from math import asin, atan2, cos, degrees, hypot, radians, sin, sqrt

EARTH_M = 6_371_000


def haversine_m(lat1, lon1, lat2, lon2):
    """Straight-line ("as the crow flies") distance in metres."""
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_M * asin(sqrt(a))


def bearing(lat1, lon1, lat2, lon2):
    """Compass direction from point 1 to point 2: 0 = north, 90 = east."""
    x = (lon2 - lon1) * cos(radians((lat1 + lat2) / 2))
    return degrees(atan2(x, lat2 - lat1)) % 360


def turn_angle(incoming, outgoing):
    """Signed change of direction in degrees, -180..180. Positive means right."""
    return (outgoing - incoming + 180) % 360 - 180


def simplify(points, tolerance_m):
    """Douglas-Peucker: drop points that sit within `tolerance_m` of the line."""
    if len(points) < 3:
        return list(points)
    k = cos(radians(points[0][0])) * 111_320
    xy = [(lon * k, lat * 111_320) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = xy[a], xy[b]
        dx, dy = x2 - x1, y2 - y1
        span = hypot(dx, dy)
        worst, at = 0.0, None
        for i in range(a + 1, b):
            x, y = xy[i]
            d = abs(dx * (y - y1) - dy * (x - x1)) / span if span > 0.01 else hypot(x - x1, y - y1)
            if d > worst:
                worst, at = d, i
        if at is not None and worst > tolerance_m:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [points[i] for i in sorted(keep)]


def encode_polyline(points):
    """Google's polyline text format, 5 decimals."""
    out, plat, plon = [], 0, 0
    for lat, lon in points:
        lat, lon = round(lat * 1e5), round(lon * 1e5)
        for d in (lat - plat, lon - plon):
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 32:
                out.append(chr((32 | (d & 31)) + 63))
                d >>= 5
            out.append(chr(d + 63))
        plat, plon = lat, lon
    return "".join(out)


def decode_polyline(text):
    points, i, lat, lon = [], 0, 0, 0
    while i < len(text):
        pair = []
        for _ in range(2):
            shift = value = 0
            while True:
                b = ord(text[i]) - 63
                i += 1
                value |= (b & 31) << shift
                shift += 5
                if b < 32:
                    break
            pair.append(~(value >> 1) if value & 1 else value >> 1)
        lat += pair[0]
        lon += pair[1]
        points.append((lat / 1e5, lon / 1e5))
    return points
