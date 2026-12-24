"""revision_r1.py -- whole reactor units, facility location and post-outage dispatch.
 A  whole 300 MWe units instead of continuous reactor capacity, every site-city pair and cost of capital  -> r1_units.csv
 B  facility location, re-implemented: integer reactor units or continuous capacity; untested pairs admitted or excluded;
    Kenyan landings as one cluster (companion study, 25 km linkage) or as three landings                         -> r1_siting.csv
    Checked against (i) paper2_model_v3.solve and (ii) solver-free enumeration of all market-to-hub assignments.
 C  chronological post-contingency redispatch: each supply element removed for all 8,760 h                 -> r1_redispatch.csv
  python3 -I revision_r1.py [A] [B] [C]"""
import importlib.util, itertools, sys, math
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix
HERE = Path(__file__).resolve().parent; OUT = HERE / "results"
def load(n, f):
    s = importlib.util.spec_from_file_location(n, HERE / f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
A = load("r4", "reactor_analysis_v4.py"); M = A.M
MWE, WACCS = 300.0, (.05, .07, .0875, .10, .12)
UIT = MWE * A.PHI / A.PUE                                   # MW of IT load one unit carries (178.85)
def fix_unit(sc, r, K=None):                                # M$/yr per unit (capital + fixed O&M), USD2024
    c = A.SC[sc]; return MWE * 1000 * ((c["occ"] if K is None else K) * A.idc(r, c["tc"]) * A.CRF(r) + c["fom"]) * A.INF / 1e6
def var_100(sc): c = A.SC[sc]; return A.PUE * 8760 * (c["vom"] + c["fuel"]) * A.INF * 100 / 1e6
def be_units(L, city, km, sc, r, n, it, credit=True):
    """break-even OCC when n whole units carry `it` MW of IT load (no value for surplus output)."""
    c = A.SC[sc]; room = (L - var_100(sc) - A.backup(city, r, credit)) * it / 100 - A.TIE * A.CRF(r) * km / 1e6      # M$/yr left for capital + FOM
    return (room * 1e6 / (n * MWE * 1000 * A.INF) - c["fom"]) / (A.idc(r, c["tc"]) * A.CRF(r))
def partA():
    R = []
    for j, s in A.PAIRS:
        km = A.KMJ[j, s]
        for r in WACCS + (.156,):
            for t in (("offpeak", "tou", "peak") if M.CCN[s] == "KE" else ("-",)):
                for cr in (True, False):
                    L = A.local(s, r, cr, tar=None if t == "-" else t)
                    for sc in ("Advanced", "Moderate"):
                        R.append(dict(site=j, city=s, wacc=r, tariff=t, grid_credit=cr, case=sc, occ=A.SC[sc]["occ"], be_continuous=A.breakeven(L, s, km, sc, r, cr),
                            be_two_units=be_units(L, s, km, sc, r, 2, 300., cr), be_one_unit_plus_local=be_units(L, s, km, sc, r, 1, UIT, cr), be_two_units_full_hub=be_units(L, s, km, sc, r, 2, 2 * UIT, cr)))
    D = pd.DataFrame(R)
    chk = D.apply(lambda x: A.breakeven(A.local(x.city, x.wacc, x.grid_credit, tar=None if x.tariff == "-" else x.tariff), x.city, A.KMJ[x.site, x.city], x["case"], x.wacc, x.grid_credit, d=UIT), axis=1)
    assert np.allclose(chk, D.be_one_unit_plus_local, atol=1e-6)      # one full unit = continuous formula at a 178.85 MW hub
    D.to_csv(OUT / "r1_units.csv", index=False); print("MW IT per unit", round(UIT, 2))
    q = D[(D.wacc == .12) & D.grid_credit & (D["case"] == "Advanced")]; print(q.drop(columns=["wacc", "grid_credit", "case", "occ"]).round(0).to_string())
    for col in ("be_continuous", "be_two_units", "be_one_unit_plus_local"):
        w = D[D[col] > D.occ]; print(col, len(w), "winning rows:"); print(w[["city", "tariff", "wacc", "grid_credit", "case", col]].round(3).to_string())
# ---------------------------------------------------------------- B
KE3 = {"Mombasa": (39.6728, -4.05321), "Nyali": (39.70005, -4.0505), "Mtwapa": (39.74507, -3.94613)}          # landing coordinates
KE3SYS = {"Mombasa": ["Africa-1", "2Africa", "DARE1", "PEACE", "TEAMS", "EASSy"], "Nyali": ["Daraja", "DARE1", "LION2"], "Mtwapa": ["2Africa"]}  # cables whose mapped end is at the landing (<0.1 km); SEACOM 1.4 km from Nyali left out
def net(ke_split):
    KM = dict(M.KM); S = {l: list(v) for l, v in M.SYS.items()}
    if ke_split:
        KM = {k: v for k, v in KM.items() if M.CCN[k[0]] != "KE"}
        for s in ("Nairobi", "Chuka"):
            for l, (lo, la) in KE3.items(): KM[s, l] = M.hav(M.SITES.lon[s], M.SITES.lat[s], lo, la); S[l] = KE3SYS[l]
    return KM, S
def attach(KM, S, s, nu, kappa=5000.):
    """cheapest set of landing attachments for hub s: at least nu clusters; for nu=2 at least two distinct systems."""
    ls = [l for (c, l) in KM if c == s]; best = None
    for n in range(nu, len(ls) + 1):
        for c in itertools.combinations(ls, n):
            if nu == 2 and len({k for l in c for k in S[l]}) < 2: continue
            z = kappa * sum(KM[s, l] for l in c) / 1e6; best = z if best is None or z < best else best
    return best
def costs(sc, r, tar, credit):
    cL = {s: A.local(s, r, credit, tar=tar if M.CCN[s] == "KE" else None) for s in M.NODES}                    # M$/yr per 100 MW IT
    cv = {s: var_100(sc) + A.backup(s, r, credit) for s in M.NODES}
    return cL, cv
ELIG = sorted(M.smr_eligible("16"))
def solve(E, mk, nu, sc, r, C, units, KM, S, D=300.):
    """MILP. Reactor capital and FOM: per whole unit (units=True) or proportional to load. Returns (Z, hubs, reactor MW, units)."""
    cL, cv = C; fx = fix_unit(sc, r); d = D / len(mk)
    nodes = [s for s in M.NODES if any((s, m) in E for m in mk) and attach(KM, S, s, nu) is not None]
    X = [(s, m) for s in nodes for m in mk if (s, m) in E]
    if {m for _, m in X} != set(mk): return None
    T = [(j, s) for j in ELIG for s in nodes if A.KMJ[j, s] <= 1000]
    ns, nx, nt = len(nodes), len(X), len(T); N = ns + nx + ns + 3 * nt                                         # y, x, qL, qJ, t, n
    iy, ix, il, iq, it, iu = 0, ns, ns + nx, 2 * ns + nx, 2 * ns + nx + nt, 2 * ns + nx + 2 * nt
    c = np.zeros(N); 
    for i, s in enumerate(nodes): c[iy + i] = attach(KM, S, s, nu); c[il + i] = cL[s] / 100
    for i, (j, s) in enumerate(T): c[iq + i] = cv[s] / 100; c[it + i] = A.TIE * A.CRF(r) * A.KMJ[j, s] / 1e6; c[iu + i] = fx
    rows, lo, hi = [], [], []
    def add(co, a, b): rows.append(co); lo.append(a); hi.append(b)
    for m in mk: add({ix + k: 1 for k, (s, m2) in enumerate(X) if m2 == m}, d, d)
    for i, s in enumerate(nodes):
        xs = {ix + k: 1. for k, (s2, _) in enumerate(X) if s2 == s}
        add({**xs, iy + i: -D}, -np.inf, 0); add({**xs, iy + i: -d}, 0, np.inf)
        add({**xs, il + i: -1., **{iq + k: -1. for k, (_, s2) in enumerate(T) if s2 == s}}, 0, 0)
    for k, (j, s) in enumerate(T):
        add({iq + k: 1., it + k: -D}, -np.inf, 0); add({iq + k: 1., iu + k: -UIT}, -np.inf, 0); add({it + k: 1., iy + nodes.index(s): -1.}, -np.inf, 0)
    R, Cc, V = zip(*[(a, b, v) for a, co in enumerate(rows) for b, v in co.items()])
    ub = np.full(N, np.inf); ub[iy:ix] = 1; ub[it:iu] = 1; g = np.zeros(N); g[iy:ix] = 1; g[it:iu] = 1
    if units: g[iu:] = 1
    z = milp(c, constraints=LinearConstraint(csr_matrix((V, (R, Cc)), shape=(len(rows), N)), lo, hi), integrality=g, bounds=Bounds(np.zeros(N), ub), options={"mip_rel_gap": 0})
    if z.status != 0: return None
    v = z.x; return z.fun, [nodes[i] for i in range(ns) if v[iy + i] > .5], float(v[iq:it].sum()), float(v[iu:].sum()), sorted({T[k][0] for k in range(nt) if v[iq + k] > 1e-6})
def enumerate_opt(E, mk, nu, sc, r, C, KM, S, D=300.):
    """Solver-free optimum for continuous reactor capacity: every assignment of whole markets to admitted hubs."""
    cL, cv = C; per = fix_unit(sc, r) / UIT * 100; d = D / len(mk); memo = {}
    def sup(s, q):
        if (s, q) not in memo:
            a = attach(KM, S, s, nu); o = [cL[s] * q / 100] + [(per + cv[s]) * q / 100 + A.TIE * A.CRF(r) * A.KMJ[j, s] / 1e6 for j in ELIG if A.KMJ[j, s] <= 1000]
            memo[s, q] = np.inf if a is None else a + min(o)
        return memo[s, q]
    opts = [[s for s in M.NODES if (s, m) in E] for m in mk]
    if not all(opts): return None
    b = min(sum(sup(s, d * a.count(s)) for s in set(a)) for a in itertools.product(*opts)); return None if b == np.inf else b
def partB():
    rows = []; memo = {}; dev = [0., 0.]; nchk = 0
    for split in (False, True):
        KM, S = net(split)
        cap2 = {s for s in M.NODES if attach(KM, S, s, 2) is not None}
        for rule in ("pass_multi", "fail"):
            for where in (("free", "NG", "KE", "ZA") if not split else ("free", "KE")):
                for sc, r, tar, credit, nu in itertools.product(("Advanced", "Moderate"), WACCS, ("tou", "peak"), (True, False), (1, 2)):
                    if where in ("NG", "ZA") and tar == "peak": continue
                    if split and nu == 1: continue
                    C = costs(sc, r, tar, credit); rec = {u: dict(f=0, w=0, h={}, mw=0., n=0., js=set()) for u in (False, True)}
                    for day, lam, est in M.cells():
                        E = M.eligible(day, lam, nu, est, rule)
                        if where != "free": E = {(s, m) for s, m in E if M.CCN[s] == where}
                        mk = tuple(sorted({m for s, m in E if nu == 1 or s in cap2}))
                        if not mk: continue
                        for u in (False, True):
                            key = (split, nu, sc, r, tar, credit, u, mk, frozenset(E))
                            if key not in memo:
                                memo[key] = solve(E, mk, nu, sc, r, C, u, KM, S)
                                if not u and nchk < 1500:                                                      # two independent checks
                                    e = enumerate_opt(E, mk, nu, sc, r, C, KM, S); dev[1] = max(dev[1], abs(e - memo[key][0])); nchk += 1
                                    if not split:
                                        cc = ({s: v * 1e4 for s, v in C[0].items()}, {s: (fix_unit(sc, r) / UIT * 100 + v) * 1e4 for s, v in C[1].items()})
                                        o = M.solve(dict(M.BASE, wacc=r), E, nu, "N1", list(mk), costs=cc); dev[0] = max(dev[0], abs(o["z"] / 1e6 - memo[key][0]))
                            z = memo[key]
                            if z is None: continue
                            q = rec[u]; q["f"] += 1; q["w"] += z[2] > 1; h = "+".join(sorted(z[1])); q["h"][h] = q["h"].get(h, 0) + 1; q["mw"] = max(q["mw"], z[2]); q["n"] = max(q["n"], z[3] if z[2] > 1 else 0); q["js"] |= set(z[4])
                    for u, q in rec.items():
                        rows.append(dict(ke_landings="three landings" if split else "one cluster", untested=rule, hub_region=where, reactor_case=sc, wacc=r, ke_tariff=tar, grid_credit=credit, nu=nu, capacity="whole units" if u else "continuous",
                            feasible_cells=q["f"], cells_with_reactor=q["w"], hubs="; ".join(f"{k}:{v}" for k, v in sorted(q["h"].items(), key=lambda x: -x[1])), reactor_mw_max=q["mw"], units_max=q["n"], sites="; ".join(sorted(q["js"]))))
    D = pd.DataFrame(rows); D.to_csv(OUT / "r1_siting.csv", index=False)
    print(len(D), "case rows;", len(memo), "distinct MILPs;", nchk, "checked; max |Z - original MILP|", dev[0], " max |Z - enumeration|", dev[1], "M$/yr")
    print(D.groupby(["ke_landings", "untested", "hub_region", "nu", "capacity"]).agg(cases=("wacc", "size"), fmin=("feasible_cells", "min"), fmax=("feasible_cells", "max"), with_reactor=("cells_with_reactor", lambda x: (x > 0).sum())).to_string())
    print(D[D.cells_with_reactor > 0].drop(columns=["hubs"]).to_string())
    print(D[(D.wacc == .12) & (D.reactor_case == "Advanced") & D.grid_credit & (D.ke_tariff == "tou") & (D.capacity == "continuous")][["ke_landings", "untested", "hub_region", "nu", "feasible_cells", "hubs"]].to_string())
# ---------------------------------------------------------------- C
def partC():
    N4 = pd.read_csv(OUT / "node_costs_v4.csv"); H = M.H; L = 156.0; R = []
    ph = {"cc": 1 - M.PREG["rel_efor_gascc"], "ct": 1 - M.PREG["rel_efor_gasct"]}
    q = N4[(N4.level.isin(["N1", "N1_gridnotfirm"])) & (N4.status == "optimal")]
    for x in q.itertuples():
        w = np.asarray(H.profile("wind", x.city), float)[:8760] if x.cap_wind > 1e-6 else np.zeros(8760)
        av = {"gas CC": np.full(8760, x.cap_gascc * ph["cc"]), "gas/standby CT": np.full(8760, x.cap_gasct * ph["ct"]), "wind": w * x.cap_wind}
        if x.level == "N1": av["grid"] = np.full(8760, x.cap_gmax)
        av = {k: v for k, v in av.items() if v.max() > 1e-6}
        for lost in av:
            res = sum(v for k, v in av.items() if k != lost); sh = np.maximum(L - res, 0); sh[sh < 1e-6 * L] = 0
            R.append(dict(city=x.city, level=x.level, wacc=x.wacc, gas=x.gas_price, tariff=x.tariff, element_lost=lost, hours_short=int((sh > 0).sum()), unserved_mwh=sh.sum(), min_margin_mw=(res - L).min()))
    D = pd.DataFrame(R); D.to_csv(OUT / "r1_redispatch.csv", index=False)
    print(len(q), "supply solutions,", len(D), "element losses x 8,760 h;", "hours short:", D.hours_short.sum(), "unserved MWh:", D.unserved_mwh.sum(), "min margin MW:", D.min_margin_mw.min())
    print(D[(D.wacc == .12)].groupby(["city", "level", "element_lost"]).min_margin_mw.min())
if __name__ == "__main__":
    a = sys.argv[1:] or ["A", "B", "C"]
    pd.options.display.width = 250; pd.options.display.max_columns = 40; pd.options.display.max_rows = 400
    for k in a: print("=====", k); {"A": partA, "B": partB, "C": partC}[k]()
