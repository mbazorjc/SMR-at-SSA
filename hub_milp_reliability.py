"""hub_milp_reliability.py -- forced-outage derating and the single-contingency (N-1) capacity rule.

hub_milp.py is not modified. This script loads it from its own folder (importlib) and reuses its parameter register,
ATB cost loading, profiles, tariffs and technology set; it rebuilds the hourly linear programme of hub_milp.solve_site
with three additions:

  1. Forced-outage derate. Dispatchable output is limited to phi_k * C_k in every hour, with phi = 1 - EFORd for gas
     (NERC GADS class averages, register keys rel_efor_*). The SMR keeps the ATB availability 0.93 (smr_cf).
  2. Single-contingency (N-1) security. The supply elements are each dispatchable technology at the site and the grid
     connection. For every hour t and every element j, the supply still available after losing j must cover the load:
         sum_{k in D} phi_k C_k + sum_{k in V} phi_{k,t} C_k + (1-u) M  -  loss_j  >=  (1 + RM) L,
     with D the dispatchable technologies, V wind and PV at their hourly availability, M the grid import capacity and
     u the grid unavailability. loss_j = phi_j C_j for a technology built as one unit (C_j <= U_j, U_j the reference
     unit size), loss_j = phi_j U_j for a technology built from modules of size U_j (C_j >= U_j; capacity above one
     module is continuous, a declared relaxation), and loss_grid = (1-u) M. The battery is neither an element nor
     counted as contingency supply (its four hours cannot bridge a forced outage); this is conservative.
  3. A standby unit where no gas price exists (South Africa, Kenya): costed as the ATB F-frame combustion turbine
     (capital, fixed and variable O&M, heat rate) and fuelled by diesel (rel_diesel_usd_mmbtu_*). It is reported in the
     gasct columns. In Nigeria the gas turbine on gas plays this role.

Levels used in the paper: N0 (no contingency), N1 (single contingency, each technology one unit) and N1_gridnotfirm (as N1,
with the grid not counted as backup). Used here as a library by model_v4/node_costs_v4.py; its stand-alone entry point needs
files that are not part of this package.
"""
import argparse, importlib.util, itertools, math, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
import scipy.sparse as sp
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("hub_milp", HERE / "hub_milp.py")
H = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(H)
T, RES, INP = H.T, HERE / "results", HERE / "model_inputs"
DISP = ("smr", "gasct", "gascc", "sbct")
COLS = ["city", "cc", "case", "cost_musd_yr", "usd_per_mwh", "flags", "cap_pv", "cap_wind", "cap_smr", "cap_gasct",
        "cap_gascc", "cap_batt", "cap_gmax", "mwh_pv", "mwh_wind", "mwh_smr", "mwh_gasct", "mwh_gascc", "mwh_grid"]
COST_CASES = [("", "Moderate", []), ("_advanced", "Advanced", []), ("_conservative", "Conservative", []),
              ("_smrcf81", "Moderate", ["smr_cf=0.81"]),
              ("_irena", "Moderate", ["pv_capex=691", "wind_capex=1041", "batt_capex=768"])]
LEVELS = {  # name: (derate, standby, n1, regime, u_grid, rm, grid counted as contingency supply: "all" | "notNG" | "none")
    "N0": (False, False, False, None, 0.0, 0.0, "all"),
    "N0for": (True, True, False, None, 0.0, 0.0, "all"),
    "N1": (True, True, True, "unit", 0.0, 0.0, "all"),
    "N1_nostandby": (True, False, True, "unit", 0.0, 0.0, "all"),
    "N1_mod50": (True, True, True, "module", 0.0, 0.0, "all"),
    "N1_u05": (True, True, True, "unit", 0.05, 0.0, "all"),
    "N1_u10": (True, True, True, "unit", 0.10, 0.0, "all"),
    "N1_ngnotfirm": (True, True, True, "unit", 0.0, 0.0, "notNG"),
    "N1_gridnotfirm": (True, True, True, "unit", 0.0, 0.0, "none"),
    "N0for_rm15": (True, True, False, None, 0.0, 0.15, "all"),
}


def outage_profile(u, block=2):
    """Grid availability a_t in {0,1}: outages in blocks of `block` hours spread evenly over the year, share u of hours
    (a declared synthetic pattern; the real hours are not known)."""
    a = np.ones(T)
    nb = int(round(u * T / block))
    for i in range(nb):
        s0 = int(i * T / nb); a[s0:s0 + block] = 0.0
    return a


# ------------------------------------------------------------------ LP (hub_milp.solve_site plus reliability rows)
def solve_rel(load, techs, price=None, dcharge=0.0, rte=0.85, dur=4.0, phi=None, n1=False, regimes=None, u=0.0,
              rm=0.0, ubounds=None, grid_firm=True):
    """phi: dict dispatchable -> availability. regimes: dict dispatchable -> ('unit', U) or ('module', U).
    u: share of hours with the grid out (energy); the N-1 rows count the grid connection at its capacity M when
    grid_firm, and not at all otherwise (the grid then supplies energy only)."""
    a_t = outage_profile(u) if u > 0 else 1.0
    gens = [k for k in techs if k != "batt"]
    disp_k = [k for k in gens if techs[k]["cf"] is None]
    vre_k = [k for k in gens if techs[k]["cf"] is not None]
    has_b, has_g = "batt" in techs, price is not None
    blocks = [(k, T) for k in gens] + ([("ch", T), ("dis", T), ("soc", T)] if has_b else []) + ([("grid", T)] if has_g else [])
    caps = gens + (["batt"] if has_b else []) + (["gmax"] if has_g else [])
    off, n = {}, 0
    for k, m in blocks: off[k] = n; n += m
    for k in caps: off["C_" + k] = n; n += 1
    c = np.zeros(n); I = np.arange(T)
    for k in gens:
        c[off[k]:off[k] + T] = techs[k]["var"]; c[off["C_" + k]] = techs[k]["ann"]
    if has_b: c[off["C_batt"]] = techs["batt"]["ann"]
    if has_g: c[off["grid"]:off["grid"] + T] = price; c[off["C_gmax"]] = 12 * dcharge
    rows, cols, vals = [], [], []
    def add(r, k, v, t=I): rows.extend(r); cols.extend(off[k] + t); vals.extend(np.broadcast_to(v, len(r)))
    for k in gens: add(I, k, 1.0)
    if has_b: add(I, "dis", 1.0); add(I, "ch", -1.0)
    if has_g: add(I, "grid", 1.0)
    neq, b_eq = T, [load] * T
    if has_b:
        eta = math.sqrt(rte); r = T + I
        add(r, "soc", 1.0); add(r, "soc", -1.0, np.roll(I, 1)); add(r, "ch", -eta); add(r, "dis", 1 / eta)
        neq += T; b_eq += [0.0] * T
    A_eq = sp.csr_matrix((vals, (rows, cols)), shape=(neq, n))
    rows, cols, vals, k0, b_ub = [], [], [], 0, []
    def cap(k, ck, cf):
        nonlocal k0
        r = k0 + I; rows.extend(r); cols.extend(off[k] + I); vals.extend([1.0] * T)
        rows.extend(r); cols.extend([off["C_" + ck]] * T); vals.extend(-np.broadcast_to(cf, T)); k0 += T; b_ub.extend([0.0] * T)
    for k in gens: cap(k, k, techs[k]["cf"] if techs[k]["cf"] is not None else phi[k])
    if has_b: cap("ch", "batt", 1.0); cap("dis", "batt", 1.0); cap("soc", "batt", dur)
    if has_g: cap("grid", "gmax", a_t)
    # reliability rows: -available + loss_j <= -(1+rm) L
    elements = []
    if n1: elements = [(k, regimes[k]) for k in disp_k] + ([("grid", None)] if has_g and grid_firm else [])
    elif rm > 0: elements = [("none", None)]
    for j, reg in elements:
        const = -(1 + rm) * load
        coef = {k: -phi[k] for k in disp_k}
        if has_g and grid_firm: coef["gmax"] = -1.0
        if j == "grid": coef["gmax"] = 0.0
        elif j != "none":
            if reg[0] == "unit": coef[j] = 0.0
            else: const -= phi[j] * reg[1]  # module: loss phi_j U_j moved to the right-hand side
        nr = T if vre_k else 1
        r = k0 + np.arange(nr)
        for k, v in coef.items():
            if v != 0.0: rows.extend(r); cols.extend([off["C_" + k]] * nr); vals.extend([v] * nr)
        for k in vre_k:
            cf = np.asarray(techs[k]["cf"], float)
            rows.extend(r); cols.extend([off["C_" + k]] * nr); vals.extend(-cf[:nr] if nr == T else [-cf.min()])
        k0 += nr; b_ub.extend([const] * nr)
    A_ub = sp.csr_matrix((vals, (rows, cols)), shape=(k0, n))
    bounds = [(0, None)] * n
    for k, (lo, hi) in (ubounds or {}).items():
        if "C_" + k in off: bounds[off["C_" + k]] = (lo, hi)
    r = linprog(c, A_ub=A_ub, b_ub=np.array(b_ub), A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs",
                options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9})
    if r.status != 0: return dict(status=r.message)
    x = r.x
    disp = {k: x[off[k]:off[k] + T] for k, _ in blocks}
    supply = sum(disp[k] for k in gens) + (disp["dis"] - disp["ch"] if has_b else 0) + (disp["grid"] if has_g else 0)
    assert np.abs(supply - load).max() < 1e-5 * load, "hourly energy balance violated"
    capv = {k: float(x[off["C_" + k]]) for k in caps}
    # check the contingency rule on the solution, hour by hour
    avail = sum(phi[k] * capv[k] for k in disp_k) + sum(np.asarray(techs[k]["cf"]) * capv[k] for k in vre_k) + \
        (capv["gmax"] if has_g and grid_firm else 0.0)
    worst = []
    for j, reg in elements:
        loss = 0.0 if j == "none" else capv["gmax"] if j == "grid" else \
            phi[j] * (capv[j] if reg[0] == "unit" else reg[1])
        worst.append((avail - loss).min() / load - 1)
    if elements: assert min(worst) >= rm - 1e-6, "contingency rule violated"
    out = dict(status="optimal", cost=float(r.fun), **{"cap_" + k: v for k, v in capv.items()},
               reserve_margin=float(avail.min() / load - 1), worst_post_contingency_margin=min(worst) if worst else np.nan)
    for k in gens + (["grid"] if has_g else []): out["mwh_" + k] = float(disp[k].sum())
    return out


# ------------------------------------------------------------------ inputs
def load_inputs(tag, scenario, overrides):
    H.BASIS.clear()
    P = H.fx_rates(H.register(HERE / "model_inputs.csv")); C = H.atb_costs(scenario=scenario)
    for kv in overrides:
        k, v = kv.split("="); (C if k in C else P)[k] = float(v)
    for k in ("batt_life", "batt_rte"): C.setdefault(k, P.get(k))
    return P, C


def site_problem(city, P, C, level):
    derate, standby, n1, regime, u, rm, gfirm = LEVELS[level]
    sites = pd.read_csv(INP / "sites.csv"); cc = H.CC[city]; excl = []
    techs = H.site_techs(city, cc, P, C, excl)
    flags_sb = ""
    if standby and "gasct" not in techs:  # standby turbine on diesel where no gas price exists
        r_, ann = P["wacc"], 1000 * (C["gasct_capex"] * H.crf(P["wacc"], 30) + C["gasct_fom"])
        techs["sbct"] = dict(ann=ann, var=C["gasct_vom"] + C["gasct_hr"] * P[f"rel_diesel_usd_mmbtu_{cc}"], cf=None)
        flags_sb = "gasct columns = standby CT on diesel"
    phi = {"smr": P.get("smr_cf", 0.93), "gasct": 1.0, "gascc": 1.0, "sbct": 1.0}
    if derate: phi.update(gasct=1 - P["rel_efor_gasct"], gascc=1 - P["rel_efor_gascc"], sbct=1 - P["rel_efor_gasct"])
    U = {"smr": P["smr_size"], "gasct": P["rel_unit_gasct"], "gascc": P["rel_unit_gascc"], "sbct": P["rel_unit_gasct"]}
    price, dch, flags = H.grid_price(city, cc, P, sites)
    return dict(cc=cc, techs=techs, phi=phi, U=U, n1=n1, regime=regime, u=u, rm=rm, price=price, dch=dch or 0.0,
                grid_firm=(gfirm == "all") or (gfirm == "notNG" and cc != "NG"),
                flags=flags, flags_sb=flags_sb, load=P["hub_it"] * P["pue"], rte=P.get("batt_rte", 0.85),
                module=P["rel_module_small"])


def solve_case(args):
    city, case, level, tag, scenario, overrides = args
    P, C = load_inputs(tag, scenario, overrides)
    S = site_problem(city, P, C, level)
    price = S["price"] if case == "grid" else None
    if case == "grid" and price is None: return None
    dk = [k for k in S["techs"] if k in DISP]
    best = None
    if S["regime"] == "module":  # exact two-regime enumeration per dispatchable technology
        combos = list(itertools.product(("unit", "module"), repeat=len(dk)))
    else: combos = [("unit",) * len(dk)]
    for combo in combos:
        reg, ub = {}, {}
        for k, m in zip(dk, combo):
            Uk = S["module"] if S["regime"] == "module" else S["U"][k]
            reg[k] = (m, Uk)
            if S["n1"]: ub[k] = (0, Uk) if m == "unit" else (Uk, None)
        r = solve_rel(S["load"], S["techs"], price, S["dch"], rte=S["rte"], phi=S["phi"], n1=S["n1"], regimes=reg,
                      u=S["u"], rm=S["rm"], ubounds=ub, grid_firm=S["grid_firm"])
        if r.get("status") != "optimal": continue
        r["regimes"] = ";".join(f"{k}:{m}" for k, m in zip(dk, combo))
        if best is None or r["cost"] < best["cost"]: best = r
    if best is None: return dict(city=city, case=case, level=level, tag=tag, status="infeasible")
    # map standby into gasct columns
    if "cap_sbct" in best:
        best["cap_gasct"] = best.pop("cap_sbct"); best["mwh_gasct"] = best.pop("mwh_sbct")
    flags = "; ".join(([f for f in S["flags"]] if case == "grid" else []) + ([S["flags_sb"]] if S["flags_sb"] else []))
    return dict(city=city, cc=S["cc"], case=case, level=level, tag=tag, cost_musd_yr=best["cost"] / 1e6,
                usd_per_mwh=best["cost"] / (S["load"] * T), flags=flags,
                **{k: v for k, v in best.items() if k.startswith(("cap_", "mwh_"))},
                reserve_margin=best["reserve_margin"], worst_post_contingency_margin=best["worst_post_contingency_margin"],
                regimes=best["regimes"], status="optimal")


# ------------------------------------------------------------------ eligibility and headline
def eligibility(lam=200, dmax=500):
    Pq = pd.read_csv(RES / "m4_pair_thresholds.csv").groupby("city")[["L_nu1", "L_nu2_opt", "L_nu2_con"]].min()
    R = pd.read_csv(RES / "physical_vs_logical.csv").set_index("city")
    return {col: [c for c in Pq.index if Pq.loc[c, col] <= lam and R.loc[c, f"clusters_{dmax}km"] >= 1] for col in Pq.columns}


def zstar(S, case, elig):
    z = S[(S.case == case) & S.city.isin(elig)].set_index("city").cost_musd_yr
    if z.empty: return np.nan, "none eligible", ""
    zs = z.min(); best = z.idxmin()
    return zs, best, "; ".join(sorted(z[z <= 1.05 * zs + 1e-9].index))


def comparison(costs):
    """costs: dict (level, costtag) -> DataFrame (hub_site_costs columns). One row per power level x cost case x
    supply case x estimator x Lambda."""
    rows = []
    for lam in (150, 200, 250):
        E = eligibility(lam)
        for (lev, tag), S in costs.items():
            for case in ("grid", "islanded"):
                z0, s0, n0 = zstar(S, case, E["L_nu1"])
                for est in ("L_nu2_opt", "L_nu2_con"):
                    z1, s1, n1 = zstar(S, case, E[est])
                    rows.append(dict(lambda_ms=lam, d_max_km=500, power_level=lev, cost_case=tag.strip("_") or "baseline",
                                     case=case, estimator=est, z_net_N0_musd=z0, site_net_N0=s0, near_opt_net_N0=n0,
                                     z_net_N1_musd=z1, site_net_N1=s1, near_opt_net_N1=n1,
                                     cost_of_second_path_musd=z1 - z0))
    return pd.DataFrame(rows)


def main(jobs=2, quick=False, only=None):
    tasks = []
    cities = list(pd.read_csv(INP / "sites.csv").city)
    plan = [(lev, cc_) for lev in ("N0", "N0for", "N1") for cc_ in (COST_CASES[:1] if quick else COST_CASES)]
    plan += [(lev, COST_CASES[0]) for lev in ("N1_nostandby", "N1_mod50", "N1_u05", "N1_u10", "N1_ngnotfirm",
                                               "N1_gridnotfirm", "N0for_rm15")]
    if only: plan = [(lev, cc_) for lev, cc_ in plan if lev in only]
    for lev, (tag, sc, ov) in plan:
        for city in cities:
            for case in ("grid", "islanded"):
                if case == "islanded" and lev in ("N1_u05", "N1_u10", "N1_ngnotfirm", "N1_gridnotfirm"): continue
                tasks.append((city, case, lev, tag, sc, ov))
    t0 = time.time(); print(len(tasks), "linear programmes", flush=True)
    with Pool(jobs) as pool:
        out = [r for r in pool.imap_unordered(solve_case, tasks) if r is not None]
    print(f"solved in {time.time() - t0:.0f} s", flush=True)
    D = pd.DataFrame(out)
    f = RES / "m2_solution_detail.csv"
    if only and f.exists():  # merge with the levels solved before
        old = pd.read_csv(f, keep_default_na=False, na_values=[""]); old["tag"] = old["tag"].fillna("")
        D = pd.concat([old[~old.level.isin(only)], D])
    D["tag"] = D["tag"].fillna("")
    D = D.sort_values(["level", "tag", "city", "case"]); D.to_csv(f, index=False)
    report(D, quick)


def report(D, quick=False):
    bad = D[D.status != "optimal"]
    if len(bad): print("INFEASIBLE:\n", bad[["city", "case", "level", "tag"]].to_string(index=False))
    infeasible = set(zip(bad.level, bad.tag, bad.case))
    D = D[D.status == "optimal"]
    costs = {}
    for (lev, tag), g in D.groupby(["level", "tag"]):
        S = g.reindex(columns=COLS)
        S.to_csv(RES / f"m2_hub_site_costs_power{lev}{tag}.csv", index=False)
        costs[lev, tag] = S
    for tag, *_ in (COST_CASES[:1] if quick else COST_CASES):  # N0 of this builder against hub_milp's own files
        ref = pd.read_csv(RES / f"hub_site_costs{tag}.csv").set_index(["city", "case"]).cost_musd_yr
        mine = costs["N0", tag].set_index(["city", "case"]).cost_musd_yr
        dev = (mine - ref.reindex(mine.index)).abs().max()
        print(f"N0{tag or ' baseline'}: max |Z - hub_milp| = {dev:.2e} M USD"); assert dev < 1e-4
    Cmp = comparison(costs)
    Cmp = Cmp[~(Cmp.z_net_N0_musd.isna() & (Cmp.site_net_N0 == "none eligible") &
                ~Cmp.apply(lambda r: (r.power_level, "" if r.cost_case == "baseline" else "_" + r.cost_case, r.case) in infeasible, axis=1))]
    for col in ("site_net_N0", "site_net_N1"):
        m = Cmp.apply(lambda r: (r.power_level, "" if r.cost_case == "baseline" else "_" + r.cost_case, r.case) in infeasible, axis=1)
        Cmp.loc[m & Cmp[col].eq("none eligible"), col] = "infeasible (see m2_solution_detail.csv)"
    Cmp.to_csv(RES / "m2_reliability_comparison.csv", index=False)
    h = Cmp[(Cmp.lambda_ms == 200) & (Cmp.estimator == "L_nu2_opt")]
    print(h[["power_level", "cost_case", "case", "z_net_N0_musd", "site_net_N0", "z_net_N1_musd", "site_net_N1",
             "near_opt_net_N1", "cost_of_second_path_musd"]].round(2).to_string(index=False))
    rows = []
    b = h[h.cost_case == "baseline"].set_index(["power_level", "case"])
    for case in ("grid", "islanded"):
        z00, s00 = b.loc[("N0", case), ["z_net_N0_musd", "site_net_N0"]]
        z10, s10 = b.loc[("N0", case), ["z_net_N1_musd", "site_net_N1"]]
        z01, s01 = b.loc[("N1", case), ["z_net_N0_musd", "site_net_N0"]]
        z11, s11 = b.loc[("N1", case), ["z_net_N1_musd", "site_net_N1"]]
        for net, pw, z, s in (("N-0", "N-0", z00, s00), ("N-1", "N-0", z10, s10), ("N-0", "N-1", z01, s01), ("N-1", "N-1", z11, s11)):
            rows.append(dict(case=case, network=net, power=pw, z_star_musd=z, site=s))
        rows.append(dict(case=case, network="N-1 minus N-0", power="N-0", z_star_musd=z10 - z00, site="cost of second path, unmatched (published)"))
        rows.append(dict(case=case, network="N-1 minus N-0", power="N-1", z_star_musd=z11 - z01, site="cost of second path, matched (base case)"))
        rows.append(dict(case=case, network="N-0", power="N-1 minus N-0", z_star_musd=z01 - z00, site="cost of power N-1, one path"))
        rows.append(dict(case=case, network="N-1", power="N-1 minus N-0", z_star_musd=z11 - z10, site="cost of power N-1, two paths"))
        rows.append(dict(case=case, network="(N-1,N-1) minus (N-0,N-0)", power="", z_star_musd=z11 - z00, site="matched diagonal"))
    pd.DataFrame(rows).to_csv(RES / "m2_reliability_headline.csv", index=False)
    print(pd.DataFrame(rows).round(2).to_string(index=False))


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--jobs", type=int, default=2); a.add_argument("--quick", action="store_true")
    a.add_argument("--levels", nargs="+", help="re-solve only these levels (baseline costs) and merge")
    a.add_argument("--report", action="store_true", help="rebuild outputs from results/m2_solution_detail.csv")
    a.add_argument("--one", nargs=3, metavar=("CITY", "CASE", "LEVEL"), help="solve one node and print it")
    v = a.parse_args()
    if v.one:
        t0 = time.time(); r = solve_case((v.one[0], v.one[1], v.one[2], "", "Moderate", []))
        print({k: (round(x, 3) if isinstance(x, float) else x) for k, x in r.items()}, f"{time.time() - t0:.1f} s")
    elif v.report:
        D = pd.read_csv(RES / "m2_solution_detail.csv", keep_default_na=False, na_values=[""]); D["tag"] = D["tag"].fillna("")
        report(D, v.quick)
    else: main(v.jobs, v.quick, v.levels)
