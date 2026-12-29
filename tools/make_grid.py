"""Write the brief's 5x5 classroom city: small enough to check by hand.

Same columns and layout as the brief, with a fast toll avenue across the middle
row and one diagonal one-way shortcut. Two-way streets are one row with
one_way=0. The avenue replaces the ordinary street it runs along.
"""
import csv
from pathlib import Path

N, SPACING = 5, 300
out = Path(__file__).resolve().parent.parent / "data" / "grid"


def pos(i, j):
    return round(12.90 + i * 0.0027, 6), round(77.50 + j * 0.00277, 6)


def row(a, b, dist, speed, toll, one_way, cls, name):
    return [f"N{a[0]}_{a[1]}", f"N{b[0]}_{b[1]}", *pos(*a), *pos(*b), dist, speed, toll, one_way, cls, name]


rows = []
for i in range(N):
    for j in range(N):
        if j + 1 < N:
            rows.append(row((i, j), (i, j + 1), SPACING, 70, 20, 0, "primary", "Toll Avenue") if i == 2
                        else row((i, j), (i, j + 1), SPACING, 40, 0, 0, "residential", f"Row {i} Street"))
        if i + 1 < N:
            rows.append(row((i, j), (i + 1, j), SPACING, 35, 0, 0, "residential", f"Column {j} Street"))
rows.append(row((0, 0), (1, 1), round(SPACING * 1.42, 1), 50, 0, 1, "unclassified", "One-way Shortcut"))

out.mkdir(parents=True, exist_ok=True)
with open(out / "roads.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow("u,v,lat_u,lon_u,lat_v,lon_v,distance_m,speed_kph,toll,one_way,road_class,name".split(","))
    w.writerows(rows)
with open(out / "places.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "lat", "lon"])
    w.writerows([f"N{i}_{j}", *pos(i, j)] for i in range(N) for j in range(N))
with open(out / "chargers.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "lat", "lon"])
    w.writerow(["Grid charger", *pos(1, 3)])
