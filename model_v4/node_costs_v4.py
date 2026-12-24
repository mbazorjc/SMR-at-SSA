"""node_costs_v4.py -- extra 8,760-h least-cost LPs for the break-even analysis.
Covers: (1) Kenyan CI5 hourly time-of-use tariff (off-peak: weekdays 22-06, Saturday 00-08 and 14-24, Sunday all day,
local time; Ministry of Energy LCPDP 2024-2043, Tables 2-7 and 2-8; public holidays not applied);
(2) cost-of-capital sweep; (3) gas-price sweep; (4) gas price x cost of capital grid. 100 MW IT, PUE 1.56.
  python3 -I node_costs_v4.py   -> results/node_costs_v4.csv"""
import importlib.util, itertools, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location("nc3", HERE / "paper2_node_costs_v3.py"); N = importlib.util.module_from_spec(s); s.loader.exec_module(N)
H, R = N.H, N.R
_gp = H.grid_price
t = pd.date_range("2023-01-01", periods=H.T, freq="h") + pd.Timedelta(hours=3)   # UTC -> EAT
OFF = np.where(t.dayofweek == 6, True, np.where(t.dayofweek == 5, (t.hour < 8) | (t.hour >= 14), (t.hour < 6) | (t.hour >= 22)))
def gp(city, cc, P, sites):
    price, d, f = _gp(city, cc, P, sites)
    if cc == "KE" and P.get("ke_tou", 0.0) == 1.0:
        pk = (P["ke_ci5_energy"] + P["ke_fcc"]) * 1000 / P["fx_KE"]; op = (P["ke_ci5_offpeak"] + P["ke_fcc"]) * 1000 / P["fx_KE"]
        return np.where(OFF, op, pk), d, ["CI5 hourly TOU"]
    return price, d, f
H.grid_price = gp
def job(a):
    city, level, w, gas, tar = a
    cc = H.CC[city]; o = dict(N.BASE, wacc=w)
    if gas is not None: o["gas_" + cc] = gas
    lst = [f"{k}={v}" for k, v in o.items()] + {"peak": [], "tou": ["ke_tou=1"], "offpeak": ["ke_offpeak_all=1"], "-": []}[tar]
    r = R.solve_case((city, "grid", level, "", "Moderate", lst))
    g = dict(city=city, cc=cc, level=level, wacc=w, gas_price=o.get("gas_" + cc, np.nan) if cc != "KE" else np.nan, tariff=tar)
    if r is None or r.get("status") != "optimal": return g | dict(status="infeasible")
    return g | dict(status="optimal", cost_musd_yr=r["cost_musd_yr"], usd_per_mwh=r["usd_per_mwh"], **{k: r.get(k, 0.0) for k in
        ("cap_pv", "cap_wind", "cap_gascc", "cap_gasct", "cap_batt", "cap_gmax", "mwh_grid", "mwh_gascc", "mwh_gasct", "mwh_wind", "mwh_pv")})
def jobs():
    J = []; W = (0.05, 0.07, 0.0875, 0.10, 0.12, 0.156); G = (2, 4, 6, 8, 10, 12, 15, 20, 25)
    for w in W:
        for c in ("Nairobi", "Chuka"):
            for tar in ("peak", "tou", "offpeak"): J += [(c, l, w, None, tar) for l in ("N0", "N1")]
        for c in ("Abuja", "Cape Town", "Gqeberha"): J += [(c, l, w, None, "-") for l in ("N1", "N1_gridnotfirm")]
    for w in (0.05, 0.07, 0.10, 0.12, 0.156):
        for c in ("Abuja", "Cape Town"): J += [(c, "N1", w, float(g), "-") for g in G]
    J += [(c, "N1_gridnotfirm", 0.12, float(g), "-") for c in ("Abuja", "Cape Town") for g in G]
    return J
if __name__ == "__main__":
    t0 = time.time(); print("off-peak share of 2023 hours", OFF.mean())
    with Pool(2) as p: D = pd.DataFrame(p.map(job, jobs(), chunksize=1))
    D.to_csv(HERE / "results" / "node_costs_v4.csv", index=False); print(len(D), "LPs", round(time.time() - t0), "s;", (D.status != "optimal").sum(), "infeasible")
