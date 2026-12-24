"""siting_v4.py -- facility-location runs with the reactor offered on favourable terms (Paper 2 v4).
Uses solve(), admission and attachment rules of paper2_model_v3.py unchanged; only cost coefficients differ:
local N-1 cost by cost of capital (node_costs_v4.csv, Kenya at the hourly time-of-use tariff or peak rate) and reactor cost from
reactor_analysis_v4.py. Runs: hub free among the ten cities; hub confined to one country. 32 cells each.
  python3 -I siting_v4.py -> results/r4_siting.csv"""
import importlib.util, itertools
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location("r4", HERE / "reactor_analysis_v4.py"); A = importlib.util.module_from_spec(s); s.loader.exec_module(A); M = A.M
def costs(sc, r, tar, credit):
    cL, cJ = {}, {}
    for c in M.NODES:
        cL[c] = A.local(c, r, credit, tar=tar if M.CCN[c] == "KE" else None) * 1e4      # M$/100 MW -> USD per MW
        cJ[c] = A.reactor(c, 0.0, sc, r, credit) * 1e4
    return cL, cJ
rows = []
for where in ("free", "NG", "KE", "ZA"):
    for sc, r, tar, credit, nu in itertools.product(("Advanced", "Moderate"), (.05, .07, .0875, .10, .12), ("tou", "peak"), (True, False), (1, 2)):
        if where in ("NG", "ZA") and tar == "peak": continue
        Sc = dict(M.BASE, wacc=r); C = costs(sc, r, tar, credit); feas = used = 0; hubs, sites, mw = set(), set(), []
        for day, lam, est in M.cells():
            E = M.eligible(day, lam, nu, est, "pass_multi")
            if where != "free": E = {(s, m) for s, m in E if M.CCN[s] == where}
            mk = sorted({m for s, m in E if nu == 1 or s in M.CAPABLE})
            if not mk: continue
            x = M.solve(Sc, E, nu, "N1", mk, costs=C)
            if not isinstance(x, dict): continue
            feas += 1; hubs |= set(x["hubs"]); sites |= set(x["smr_sites"]); used += x["smr_mw"] > 1; mw.append(x["smr_mw"])
        rows.append(dict(hub_region=where, reactor_case=sc, wacc=r, ke_tariff=tar, grid_credit=credit, nu=nu, feasible_cells=feas, cells_with_reactor=used,
                         hubs="; ".join(sorted(hubs)), reactor_sites="; ".join(sorted(sites)), reactor_mw_max=max(mw) if mw else np.nan))
D = pd.DataFrame(rows); D.to_csv(HERE / "results" / "r4_siting.csv", index=False)
print(len(D), "cases;", (D.cells_with_reactor > 0).sum(), "with a reactor"); print(D[(D.cells_with_reactor > 0)].to_string()); print(D[D.feasible_cells < 32].groupby(["hub_region", "nu"]).feasible_cells.agg(["min", "max", "count"]))
print(D[(D.wacc == .12) & (D.reactor_case == "Moderate")].to_string())
