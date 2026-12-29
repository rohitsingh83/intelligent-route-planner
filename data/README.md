# Data

`delhi/` holds 34,461 junctions and 49,121 roads, taken from the
[Overture Maps](https://overturemaps.org) release of 16 December 2026. The roads come from OpenStreetMap.

- Roads, water and parks: © OpenStreetMap contributors, available under the
  [Open Database License](https://opendatacommons.org/licenses/odbl/). The CSV files here are a derived database under the same licence.
- Chargers: Overture places data (CDLA Permissive 2.0).
- `places.csv` is a short hand-made list of landmarks, with positions checked against the same data.

`grid/` is the 5x5 classroom city from the course brief, written by `tools/make_grid.py`.

`tools/import_overture.py` explains how to rebuild Delhi or import another city.
