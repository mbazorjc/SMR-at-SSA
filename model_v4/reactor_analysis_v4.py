"""reactor_analysis_v4.py -- reactor costs and break-even.
All costs USD2024 unless stated; reactor overnight cost (OCC) in USD2022/kW as published in ATB 2024 (INL/RPT-24-77048).
Reactor capital = OCC x IDC(r, Tc), IDC = ((1+r)^Tc - 1)/(Tc ln(1+r)) (uniform spending over the ATB construction time),
so that interest during construction uses the SAME cost of capital as the annuity. ATB's own CAPEX/OCC ratios (1.167,
1.206, 1.268) correspond to about 8-9 %/yr and are not used. Gas plants keep the ATB CAPEX (effect tested below).
Local N-1 supply: results/node_costs_v4.csv (LP). Kenya without grid credit: closed form = N0 supply + two diesel
standby CTs. Reactor N-1 without grid credit: reactor + one standby CT.
  python3 -I reactor_analysis_v4.py -> results/r4_*.csv"""
import importlib.util, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; OUT = HERE / "results"
s = importlib.util.spec_from_file_location("m3", HERE / "paper2_model_v3.py"); M = importlib.util.module_from_spec(s); s.loader.exec_module(M)
PUE, PHI, INF, CRF, KMJ, DCH = M.PUE, M.PHI_SMR, M.H.USD22_TO_24, M.crf, M.KMJ, M.DCH
SC = {"Advanced": dict(occ=5500., fom=118., vom=2.2, fuel=10.006, tc=43 / 12), "Moderate": dict(occ=8000., fom=136., vom=2.6, fuel=11.016, tc=55 / 12),
      "Conservative": dict(occ=10000., fom=216., vom=2.8, fuel=12.118, tc=71 / 12)}
TIE, D, MWH = 1.0e6, 300., PUE * 8760 * 100       # USD/km; MW IT; MWh/yr per 100 MW IT
N4 = pd.read_csv(OUT / "node_costs_v4.csv"); A = M.ATB["Moderate"]
def idc(r, tc): return ((1 + r) ** tc - 1) / (tc * math.log(1 + r))
def standby(r): return PUE * 1000 * (A["gasct_capex"] * CRF(r) + A["gasct_fom"]) / M.PHI_CT * 100 / 1e6     # M$/yr per 100 MW IT
def slope(r, tc, n=30): return PUE / PHI * 1000 * CRF(r, n) * idc(r, tc) * INF * 100 / 1e6                # M$/yr per 100 MW per USD2022/kW
def opex(c): return (PUE / PHI * 1000 * c["fom"] + PUE * 8760 * (c["vom"] + c["fuel"])) * INF * 100 / 1e6
def backup(city, r, credit): return min(PUE * 12 * DCH[city] * 100 / 1e6, standby(r)) if credit else standby(r)
def tie(km, r, mult=1., d=D): return TIE * mult * CRF(r) * km / d * 100 / 1e6
def reactor(city, km, sc, r, credit=True, occ=None, n=30, mult=1., d=D):
    c = SC[sc]; return (c["occ"] if occ is None else occ) * slope(r, c["tc"], n) + opex(c) + backup(city, r, credit) + tie(km, r, mult, d)
def breakeven(L, city, km, sc, r, credit=True, n=30, mult=1., d=D):
    c = SC[sc]; return (L - opex(c) - backup(city, r, credit) - tie(km, r, mult, d)) / slope(r, c["tc"], n)
ALIAS = {"Lagos": "Abuja", "Kano": "Abuja", "Durban": "Cape Town", "Johannesburg": "Cape Town", "Pretoria": "Cape Town"}
def local(city, r=.12, credit=True, gas=None, tar=None):
    cc = M.CCN[city]
    if cc == "KE":
        n1 = _get(city, "N1", r, None, tar or "tou"); return n1 if credit else n1 + standby(r)      # second standby unit
    return _get(city if city in ("Abuja", "Cape Town", "Gqeberha") else ALIAS[city], "N1" if credit else "N1_gridnotfirm", r, gas, "-")
def _get(city, lev, r, gas, tar):
    q = N4[(N4.city == city) & (N4.level == lev) & np.isclose(N4.wacc, r) & (N4.tariff == tar)]
    base = {"Abuja": 2.98, "Cape Town": 5.25, "Gqeberha": 5.25}.get(city)
    if base is not None: q = q[np.isclose(q.gas_price, base if gas is None else gas)]
    assert len(q) == 1 and q.status.iloc[0] == "optimal", (city, lev, r, gas, tar, len(q)); return float(q.cost_musd_yr.iloc[0])
PAIRS = [("Itu", "Abuja"), ("Geregu", "Abuja"), ("Geregu", "Lagos"), ("Lenya", "Nairobi"), ("Lenya", "Chuka"), ("Duynefontein", "Cape Town"), ("Bantamsklip", "Cape Town"), ("Thyspunt", "Gqeberha")]
if __name__ == "__main__":
    pd.options.display.width = 220
    print("standby at 0.12:", round(standby(.12), 2), "IDC 12%:", {k: round(idc(.12, v["tc"]), 4) for k, v in SC.items()}, "opex", {k: round(opex(v), 2) for k, v in SC.items()})
    # v3 consistency: with IDC=ATB ratio the closed form must equal the v3 SMR cost
    v3 = M.smr_cost(dict(M.BASE), "N0")["Abuja"] * 100 / 1e6; chk = 9650.001 * PUE / PHI * 1000 * CRF(.12) * INF * 100 / 1e6 + opex(SC["Moderate"]); assert abs(v3 - chk) < 0.02, (v3, chk)
    for c, l in (("Abuja", 67.0755), ("Cape Town", 88.7903), ("Gqeberha", 88.7903)): assert abs(local(c) - l) < 1e-3, (c, local(c))
    assert abs(local("Nairobi", tar="peak") - 187.0028) < 1e-3
    R = []
    for j, c in PAIRS:
        km = KMJ[j, c]
        for tar in (("peak", "tou", "offpeak") if M.CCN[c] == "KE" else ("-",)):
            t = None if tar == "-" else tar; L = local(c, tar=t); Ln = local(c, credit=False, tar=t)
            R.append(dict(site=j, city=c, tie_km=km, tariff=tar, local_N1=L, local_usd_mwh=L * 1e6 / MWH, **{f"reactor_{k}": reactor(c, km, k, .12) for k in SC},
                **{f"be_{k}": breakeven(L, c, km, k, .12) for k in SC}, local_nogrid=Ln, **{f"nogrid_reactor_{k}": reactor(c, km, k, .12, False) for k in SC}, **{f"nogrid_be_{k}": breakeven(Ln, c, km, k, .12, False) for k in SC}))
    T = pd.DataFrame(R); T.to_csv(OUT / "r4_breakeven_pairs.csv", index=False); print(T.round(2).T.to_string())
    W = []
    for j, c in PAIRS:
        for r in (.05, .07, .0875, .10, .12, .156):
            for tar in (("peak", "tou", "offpeak") if M.CCN[c] == "KE" else ("-",)):
                t = None if tar == "-" else tar
                for cr in (True, False):
                    L = local(c, r, cr, tar=t)
                    W.append(dict(site=j, city=c, tariff=tar, wacc=r, grid_credit=cr, local=L, **{f"be_{k}": breakeven(L, c, KMJ[j, c], k, r, cr) for k in SC}, **{f"be60_{k}": breakeven(L, c, KMJ[j, c], k, r, cr, 60) for k in SC}, **{f"wins_{k}": reactor(c, KMJ[j, c], k, r, cr) < L for k in SC}))
    W = pd.DataFrame(W); W.to_csv(OUT / "r4_breakeven_wacc.csv", index=False)
    print(W[W.grid_credit][["site", "city", "tariff", "wacc", "local", "be_Advanced", "be_Moderate", "be_Conservative", "be60_Advanced", "be60_Moderate"]].round(0).to_string())
    print("WINS:"); print(W[W.wins_Advanced | W.wins_Moderate | W.wins_Conservative][["site", "city", "tariff", "wacc", "grid_credit", "wins_Advanced", "wins_Moderate", "wins_Conservative"]].to_string())
    G = []
    for j, c in (("Geregu", "Abuja"), ("Duynefontein", "Cape Town")):
        for r in (.05, .07, .10, .12, .156):
            for g in (2, 4, 6, 8, 10, 12, 15, 20, 25):
                L = local(c, r, True, float(g)); G.append(dict(site=j, city=c, wacc=r, gas=g, grid_credit=True, local=L, **{k: reactor(c, KMJ[j, c], k, r) for k in SC}, **{f"be_{k}": breakeven(L, c, KMJ[j, c], k, r) for k in SC}))
        for g in (2, 4, 6, 8, 10, 12, 15, 20, 25):
            L = local(c, .12, False, float(g)); G.append(dict(site=j, city=c, wacc=.12, gas=g, grid_credit=False, local=L, **{k: reactor(c, KMJ[j, c], k, .12, False) for k in SC}, **{f"be_{k}": breakeven(L, c, KMJ[j, c], k, .12, False) for k in SC}))
    G = pd.DataFrame(G); G.to_csv(OUT / "r4_gas_sweep.csv", index=False); print(G.round(1).to_string())
