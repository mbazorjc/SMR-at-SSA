"""paper2_model_v3.py -- connectivity-admitted facility location of compute hubs with bought
landing diversity, N-1 supply (grid may serve as backup) and SMR only at screened candidate sites.

Solver: scipy.optimize.milp (HiGHS), mip_rel_gap = 0.

Sets: s in S (10 study nodes, companion study); l domestic landing clusters (companion study); k cable systems; m buyer markets
(the five original companion study gateways); j SMR candidate sites (gis/smr_sites.csv).
Decisions:
  y_s in {0,1}        hub open at s
  a_{s,l} in {0,1}    attachment s -> cluster l, cost kappa * km_{s,l} (great-circle to nearest landing)
  z_{s,k} in [0,1]    system k reachable from s via bought attachments (nu = 2 only)
  x_{s,m} >= 0        MW IT of market m served from s
  q^L_s >= 0          MW IT supplied at s by the LOCAL option (8,760-h LP cost per MW, node_costs_v4.py)
  q^J_{j,s} >= 0      MW IT supplied at s by an SMR at site j through a tie (closed-form cost per MW)
  t_{j,s} in {0,1}    tie line j -> s built, cost c_tie * km_{j,s}
Constraints (the only ones):
  (C1 demand)        sum_s x_{s,m} = D/|M|                                  every served market
  (C2 admission)     x_{s,m} = 0 unless (s,m) qualifies in the companion study at (day, Lambda, nu, estimator, untested rule)
                     x_{s,m} <= D y_s ;  sum_m x_{s,m} >= (D/|M|) y_s        (minimum hub load)
  (C3 attachment)    sum_l a_{s,l} >= nu y_s ; a <= y ; nu = 2: z_{s,k} <= sum_{l carries k} a_{s,l}, sum_k z_{s,k} >= 2 y_s
  (C4 supply, N-1)   sum_m x_{s,m} = q^L_s + sum_j q^J_{j,s}; the N-1 rule is inside the per-MW costs (power level)
  (C5 SMR site)      q^J_{j,s} <= D t_{j,s};  t_{j,s} <= y_s;  t_{j,s} = 0 unless site j is eligible at the EPZ radius
                     and km_{j,s} <= tie limit
Objective: min sum c^L_s q^L_s + sum c^J_s q^J_{j,s} + c_tie sum km_{j,s} t_{j,s} + kappa sum km_{s,l} a_{s,l}

Imported by the analysis scripts; it writes nothing itself.
"""
import itertools, math, sys, time
from pathlib import Path
import importlib.util

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
P1, GIS = ROOT / "inputs_from_paper1", ROOT / "gis"
GW5 = ["PT_Sines", "PT_Lisbon", "GB_Slough", "NL_Amsterdam", "AE_Dubai"]
DAYS = ["2026-12-02", "2026-12-10", "2026-12-13", "2026-12-16"]
LAMBDAS = [150, 200, 250, 400]
ESTS = ("opt", "con")
TOL_TIE, NEAR = 1e-6, 1.05
PAIRINGS = ((1, "N0"), (2, "N1"), (1, "N1"), (2, "N0"))

# ------------------------------------------------------------------ hub_milp (read only) for ATB and tariffs
_spec = importlib.util.spec_from_file_location("hub_milp", ROOT / "hub_milp.py")
H = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(H)
PREG = H.fx_rates(H.register(ROOT / "model_inputs.csv"))
ATB = {sc: H.atb_costs(scenario=sc) for sc in ("Moderate", "Advanced", "Conservative")}
PUE = PREG["pue"]                     # 1.56, Uptime 2024 (register 'pue')                     MEASURED (transferred)
PHI_SMR = PREG["smr_cf"]              # 0.93, ATB 2024 (register 'smr_cf')                      ASSUMED (external)
PHI_CT = 1 - PREG["rel_efor_gasct"]   # 1 - 0.0902, NERC GADS (register 'rel_efor_gasct')       ASSUMED (transfer)
LIFE = 30                             # ATB 30-yr capital recovery period, as hub_milp          ASSUMED

# ------------------------------------------------------------------ base parameters (declared; see model_inputs.csv)
BASE = dict(atb="Moderate", ke="peak_all", variant="base", wacc=0.12, kappa=5000.0, D=300.0, untested="pass_multi",
            epz="16", smr_capex=None, tie_mult=1.0, tie_limit_km=1000.0, grid_backup=True, gasZA_none=False)
TIE_CAPEX_USD_PER_KM = 1.0e6   # HV tie line, USD2024 per km: ASSUMED (no sourced value in register or params); swept
SMR_CAPEX_SENS = (6417.0, 9650.0, 12681.0)   # USD2022/kW, ATB 2024 Adv/Mod/Cons 

# ------------------------------------------------------------------ network inputs (companion study, cited)
SITES = pd.read_csv(ROOT / "model_inputs" / "sites.csv").set_index("city")
NODES = sorted(SITES.index)
CCN = SITES.cc.to_dict()
LS = pd.read_csv(P1 / "p1_landings_study.csv")
LC = pd.read_csv(P1 / "p1_landing_clusters.csv")
CLUSTERS = list(LC.cluster)
SYS = {r.cluster: [c.strip() for c in str(r.cables).split(";")] for r in LC.itertuples()}
SYSTEMS = sorted({k for v in SYS.values() for k in v})
CLCC = LC.set_index("cluster").cc.to_dict()


def hav(lo1, la1, lo2, la2):
    lo1, la1, lo2, la2 = map(math.radians, (lo1, la1, lo2, la2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


KM = {}
for s in NODES:
    for l in CLUSTERS:
        if CLCC[l] != CCN[s]: continue
        KM[s, l] = min(hav(SITES.lon[s], SITES.lat[s], r.lon, r.lat) for r in LS[LS.cluster == l].itertuples())
CAPABLE = {s for s in NODES if len({l for (s2, l) in KM if s2 == s}) >= 2}

TH = pd.read_csv(P1 / "p1_pair_thresholds.csv")
TH = TH[TH.gateway.isin(GW5) & TH.node.isin(NODES)]
NV = TH.groupby("node").n_vantages.max().to_dict()

# ------------------------------------------------------------------ SMR candidate sites (GIS screen)
SMR = pd.read_csv(GIS / "smr_sites.csv")
SMR["key"] = SMR.site.str.split(" ").str[0].str.replace(",", "")
EPZCOL = {"0.4": "eligible_site_boundary", "3.2": "eligible_2mi", "16": "eligible_10mi"}
DIST = pd.read_csv(GIS / "site_city_distance.csv")
DIST["key"] = DIST.site.str.split(" ").str[0].str.replace(",", "")
KMJ = {(r.key, r.city): float(r.km) for r in DIST.itertuples()}
SITES_J = sorted(SMR.key)


def smr_eligible(epz):
    """site -> 'pass' | 'conditional' (eligible with flag); ineligible sites omitted. epz '80' is not screened."""
    if epz == "80": return None
    out = {}
    for r in SMR.itertuples():
        v = str(getattr(r, EPZCOL[epz]))
        if v.startswith("pass"): out[r.key] = "pass"
        elif v.startswith("conditional"): out[r.key] = "conditional"
    return out


# ------------------------------------------------------------------ cost coefficients
DCH = {}
for s in NODES:
    _, d, _ = H.grid_price(s, CCN[s], PREG, SITES.reset_index())
    DCH[s] = d or 0.0            # USD per MW-month of grid import capacity (Eskom TNC / KE CI5 demand / NG 0)


def crf(r, n=LIFE): return r * (1 + r) ** n / ((1 + r) ** n - 1)


def smr_cost(Sc, level):
    """USD/yr per MW IT of SMR supply delivered at node s (tie cost excluded; it is a fixed charge per tie).
    N0: C = PUE/phi_smr per MW IT;  cost = C*1000*(capex*CRF + fom) + PUE*8760*(vom + fuel).
    N1: + PUE * min(12*DCH_s [grid as backup, if allowed], 1000*(capex_ct*CRF + fom_ct)/phi_ct)  (loss of SMR or tie)."""
    A = ATB[Sc["atb"]]
    capex = A["smr_capex"] if Sc["smr_capex"] is None else Sc["smr_capex"] * H.USD22_TO_24
    r = Sc["wacc"]
    e = PUE / PHI_SMR * 1000 * (capex * crf(r) + A["smr_fom"]) + PUE * 8760 * (A["smr_vom"] + A["smr_fuel"])
    ct = 1000 * (A["gasct_capex"] * crf(r) + A["gasct_fom"]) / PHI_CT
    out = {}
    for s in NODES:
        b = 0.0
        if level == "N1": b = PUE * (min(12 * DCH[s], ct) if Sc["grid_backup"] else ct)
        out[s] = e + b
    return out


def tie_ann_per_km(Sc): return TIE_CAPEX_USD_PER_KM * Sc["tie_mult"] * crf(Sc["wacc"])


# ------------------------------------------------------------------ admission (companion study tensor, cited)
def eligible(day, lam, nu, est, untested):
    E = set()
    for r in TH[TH.day == day].itertuples():
        if not r.lambda_nu1_ms <= lam: continue
        if nu == 1: E.add((r.node, r.gateway)); continue
        l2 = r.lambda_nu2_opt_ms if est == "opt" else r.lambda_nu2_con_ms
        unt = r.n_evidenced < 2
        if l2 <= lam or (unt and (untested == "pass" or (untested == "pass_multi" and NV[r.node] >= 2))):
            E.add((r.node, r.gateway))
    return E


def servable(day, lam, est=None, unt=None):
    one = {m for (_, m) in eligible(day, lam, 1, "opt", "fail")}
    if est is None: return sorted(one)
    two = {m for (s, m) in eligible(day, lam, 2, est, unt) if s in CAPABLE}
    return sorted(one & two)


# ------------------------------------------------------------------ the MILP
def solve(Sc, E, nu, level, markets, force=None, relax=None, costs=None):  # costs = (local, reactor), USD/yr per MW IT
    cL, cJ = costs
    S = list(NODES)
    xs = sorted((s, m) for (s, m) in E if m in markets)
    if relax == "conn" and force is not None:
        xs = sorted(set(xs) | {(force, m) for m in markets})
    if not markets or {m for _, m in xs} != set(markets): return None
    elig = smr_eligible(Sc["epz"]) if relax != "smr" else {j: "relaxed" for j in SITES_J}
    if elig is None: return "not evaluable"
    lim = Sc["tie_limit_km"] if relax != "smr" else np.inf
    tie_c = tie_ann_per_km(Sc) if relax != "smr" else 0.0
    T_ = [(j, s) for j in sorted(elig) for s in S if KMJ[j, s] <= lim]
    A = [(s, l) for (s, l) in KM]
    skip_att = {force} if relax == "conn" else set()
    Z = [(s, k) for s in S for k in SYSTEMS if any(k in SYS[l] for (s2, l) in A if s2 == s)] if nu == 2 else []
    idx, n = {}, 0
    def var(name, keys):
        nonlocal n
        idx[name] = {v: n + i for i, v in enumerate(keys)}; n += len(keys)
    var("y", S); var("a", A); var("z", Z); var("x", xs); var("qL", S); var("qJ", T_); var("t", T_)
    cost = np.zeros(n)
    for (s, l), j in idx["a"].items(): cost[j] = Sc["kappa"] * KM[s, l]
    for s, j in idx["qL"].items(): cost[j] = cL.get(s, 0.0)
    for (jj, s), j in idx["qJ"].items(): cost[j] = cJ[s]
    for (jj, s), j in idx["t"].items(): cost[j] = tie_c * KMJ[jj, s]
    ri, ci, vv, lo, hi = [], [], [], [], []
    def add(coefs, l_, h_):
        r = len(lo)
        for j, v in coefs: ri.append(r); ci.append(j); vv.append(v)
        lo.append(l_); hi.append(h_)
    D = Sc["D"]; d = D / len(markets)
    X, Y = idx["x"], idx["y"]
    for m in markets: add([(X[s, m2], 1) for (s, m2) in xs if m2 == m], d, d)                      # C1
    for s in S:
        xj = [X[s, m] for (s2, m) in xs if s2 == s]
        for j in xj: add([(j, 1), (Y[s], -D)], -np.inf, 0)                                         # C2
        add([(j, 1) for j in xj] + [(Y[s], -d)], 0, np.inf)
        if s not in skip_att:                                                                       # C3
            aj = [idx["a"][s, l] for (s2, l) in A if s2 == s]
            add([(j, 1) for j in aj] + [(Y[s], -nu)], 0, np.inf)
            if nu == 2:
                zj = [idx["z"][s, k] for (s2, k) in Z if s2 == s]
                add([(j, 1) for j in zj] + [(Y[s], -2)], 0, np.inf)
        add([(j, 1) for j in xj] + [(idx["qL"][s], -1)] + [(idx["qJ"][jj, s2], -1) for (jj, s2) in T_ if s2 == s], 0, 0)  # C4
    for (s, l), j in idx["a"].items(): add([(j, 1), (Y[s], -1)], -np.inf, 0)
    for (s, k), j in idx["z"].items():
        add([(j, 1)] + [(idx["a"][s, l], -1) for (s2, l) in A if s2 == s and k in SYS[l]], -np.inf, 0)
    for (jj, s), j in idx["t"].items():                                                             # C5
        add([(idx["qJ"][jj, s], 1), (j, -D)], -np.inf, 0)
        add([(j, 1), (Y[s], -1)], -np.inf, 0)
    M = csr_matrix((vv, (ri, ci)), shape=(len(lo), n))
    integ = np.zeros(n)
    for nm in ("y", "a", "t"): integ[list(idx[nm].values())] = 1
    lb, ub = np.zeros(n), np.full(n, np.inf)
    for nm in ("y", "a", "z", "t"): ub[list(idx[nm].values())] = 1
    for s, j in idx["qL"].items():
        if s not in cL: ub[j] = 0.0                       # no local option at this node and level
    if force is not None: lb[Y[force]] = 1
    res = milp(cost, constraints=LinearConstraint(M, lo, hi), integrality=integ, bounds=Bounds(lb, ub),
               options={"mip_rel_gap": 0, "disp": False})
    if res.status != 0: return None
    v = res.x
    # CHECK: objective recomputed from the solution; every market served exactly; supply balances
    obj = sum(cost[j] * (round(v[j]) if integ[j] else v[j]) for j in range(n))
    assert abs(obj - res.fun) <= 1e-6 * max(1.0, abs(res.fun)), (obj, res.fun)
    for m in markets: assert abs(sum(v[X[s, m2]] for (s, m2) in xs if m2 == m) - d) < 1e-6
    assert abs(sum(v[j] for j in X.values()) - D) < 1e-5
    hubs = sorted(s for s in S if v[Y[s]] > 0.5)
    att = sorted(f"{s}>{l}" for (s, l), j in idx["a"].items() if v[j] > 0.5)
    alloc = "; ".join(f"{s}<-{m}:{v[j]:.1f}" for (s, m), j in sorted(X.items()) if v[j] > 1e-6)
    mix = "; ".join(f"{s}: local {v[idx['qL'][s]]:.1f}" + "".join(f" + SMR@{jj} {v[idx['qJ'][jj, s2]]:.1f}"
                    for (jj, s2) in T_ if s2 == s and v[idx['qJ'][jj, s2]] > 1e-6) for s in hubs)
    used = sorted({jj for (jj, s), j in idx["qJ"].items() if v[j] > 1e-6})
    flags = sorted({f"{jj}:{elig[jj]}" for jj in used})
    smr_mw = sum(v[j] for j in idx["qJ"].values())
    return dict(z=res.fun, hubs=hubs, attachments=att, alloc=alloc, mix=mix, smr_sites=used, smr_flags=flags,
                smr_mw=smr_mw, ties=sorted(f"{jj}>{s}" for (jj, s), j in idx["t"].items() if v[j] > 0.5))


# ------------------------------------------------------------------ sweeps
def cells():
    return list(itertools.product(DAYS, LAMBDAS, ESTS))
