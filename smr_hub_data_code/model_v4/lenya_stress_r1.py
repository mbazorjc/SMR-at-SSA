"""lenya_stress_r1.py -- how robust is the population screen at Lenya? Inputs: Natural Earth 10m land and lakes; census densities (KNBS 2019, Vol. II):
Bondo sub-county 330 per km2 (197,883 on 599 km2); Central Sakwa location 282 per km2 (31,794 on 112.7 km2); growth 2.3 %/yr (Bondo, 2009-2019). Limit 193 persons/km2 over the full circle.
Location test: every land point of a 0.5 km grid within 5 km of the supplied coordinate. -> r1_lenya.csv, r1_lenya_location.csv, r1_screen_stress.csv"""
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import Point, box
from shapely.prepared import prep
H = Path(__file__).resolve().parent; NE = H.parent / "gis" / "ne"; OUT = H / "results"
LAT, LON = -.15, 34 + 5 / 60 + 52 / 3600; LIM = 193.0
crs = f"+proj=aeqd +lat_0={LAT} +lon_0={LON} +datum=WGS84 +units=km"
b = box(LON - .5, LAT - .5, LON + .5, LAT + .5)
land = gpd.read_file(NE / "ne_10m_land.geojson").clip(b).to_crs(crs).union_all().difference(gpd.read_file(NE / "ne_10m_lakes.geojson").clip(b).to_crs(crs).union_all())
def frac(x, y, r): c = Point(x, y).buffer(r, 128); return c.intersection(land).area / c.area
f = {r: frac(0, 0, r) for r in (3.2, 16.)}; print("land fraction", f)
R = []
for nm, d in (("Bondo sub-county", 330.0), ("Central Sakwa location", 282.0)):
    for yr in (2019, 2026):
        g = 1.023 ** (yr - 2019)
        for r in (3.2, 16.):
            full = d * g * f[r]; A = np.pi * r * r
            R.append(dict(density=nm, year=yr, radius_km=r, people=d * g * f[r] * A, limit=LIM * A, density_full_circle=full, density_land_only=d * g, pass_full_circle=full <= LIM, pass_land_only=d * g <= LIM))
D = pd.DataFrame(R); D.to_csv(OUT / "r1_lenya.csv", index=False); print(D.round(1).to_string())
P = prep(land); L = []
for x in np.arange(-5, 5.01, .5):
    for y in np.arange(-5, 5.01, .5):
        q = np.hypot(x, y)
        if q <= 5.0001 and P.contains(Point(x, y)): L.append(dict(dx_km=x, dy_km=y, dist=q, f32=frac(x, y, 3.2), f16=frac(x, y, 16.)))
L = pd.DataFrame(L); dB = 330.0
for k, g in (("2019", 1.), ("2026", 1.023 ** 7)):
    for r in ("f32", "f16"): L[f"pass_{r}_{k}"] = dB * g * L[r] <= LIM
L.to_csv(OUT / "r1_lenya_location.csv", index=False)
for d in (1, 2, 5): q = L[L.dist <= d + 1e-9]; print(d, "km:", len(q), "land points; share passing", {c: round(q[c].mean(), 2) for c in L if c.startswith("pass")}, "both 2019", round((q.pass_f32_2019 & q.pass_f16_2019).mean(), 2), "both 2026", round((q.pass_f32_2026 & q.pass_f16_2026).mean(), 2))
