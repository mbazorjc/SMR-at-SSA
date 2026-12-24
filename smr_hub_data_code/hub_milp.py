"""hub_milp.py -- hourly least-cost supply of a flat load at one city (linear programme, 8,760 hours).

Used here as a library: parameter register, ATB costs, profiles, tariffs and the programme itself. Its stand-alone entry
point belongs to an earlier use of the code and needs files that are not part of this package.

Inputs: model_inputs.csv and model_inputs/ (city coordinates, PVGIS and renewables.ninja profiles, ATB 2024 extract,
exchange rates, Eskom Megaflex hours). A technology or the grid is offered at a city only if every parameter it needs has
a value.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
import scipy.sparse as sp
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
INP, RES = HERE / "model_inputs", HERE / "results"
CONN = RES  # folder holding m4_pair_thresholds.csv, physical_vs_logical.csv, closure_landing.csv (--conn-dir)
CONN_FILES = ["m4_pair_thresholds.csv", "physical_vs_logical.csv", "closure_landing.csv"]
ATB_KEEP = ("UtilityPV", "LandbasedWind", "Battery", "NaturalGas", "Nuclear")
ATB_PAR = ("CAPEX", "OCC", "Fixed O&M", "Variable O&M", "Heat Rate", "Fuel")
T = 8760
CPI = {  # FRED CPIAUCSL monthly, 2022 and 2024 (https://fred.stlouisfed.org/data/CPIAUCSL.txt)
    2022: [282.543, 284.500, 287.674, 288.561, 291.298, 294.957, 294.913, 295.097, 296.349, 298.007, 298.786, 298.832],
    2024: [309.698, 310.967, 312.345, 313.023, 313.175, 313.044, 313.569, 314.062, 314.732, 315.631, 316.528, 317.604]}
USD22_TO_24 = np.mean(CPI[2024]) / np.mean(CPI[2022])
CC = {"Lagos": "NG", "Abuja": "NG", "Kano": "NG", "Nairobi": "KE", "Chuka": "KE", "Johannesburg": "ZA",
      "Pretoria": "ZA", "Cape Town": "ZA", "Durban": "ZA", "Gqeberha": "ZA"}
WB = {"NG": "NGA", "KE": "KEN", "ZA": "ZAF"}
BASIS = []  # ATB values actually used, written to results/hub_cost_basis.csv


# ------------------------------------------------------------------ parameters
def register(path=HERE / "model_inputs.csv"):
    R = pd.read_csv(path)
    out = {}
    for k, v in zip(R.key, R.value):
        try: v = float(v)
        except (TypeError, ValueError): continue
        if np.isfinite(v): out[k] = v  # blank cells stay missing
    return out


def crf(r, n):
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def atb_costs(path=INP / "atb_extract.csv", scenario="Moderate"):
    """USD2024 per kW (capex, fom) and per MWh (vom, fuel); heat rate MMBtu/MWh. Missing rows stay missing."""
    if not path.exists(): return {}
    A = pd.read_csv(path, low_memory=False)
    A["yr"] = pd.to_numeric(A.core_metric_variable, errors="coerce")
    if "core_metric_case" in A: A = A[A.core_metric_case.astype(str) == "Market"]
    if "crpyears" in A: A = A[A.crpyears.astype(str) == "30"]
    pick = {  # exact (technology, techdetail) labels of ATB 2024
        "pv": ("UtilityPV", "Class1"),
        "wind": ("LandbasedWind", "Class1"),
        "batt": ("Utility-Scale Battery Storage", "4Hr Battery Storage"),
        "gasct": ("NaturalGas_FE", "NG Combustion Turbine (F-Frame)"),
        "gascc": ("NaturalGas_FE", "NG 2-on-1 Combined Cycle (F-Frame)"),
        "smr": ("Nuclear", "Nuclear - Small"),
    }
    par = {"capex": "CAPEX", "fom": "Fixed O&M", "vom": "Variable O&M", "hr": "Heat Rate", "fuel": "Fuel"}
    out = {}
    for k, (tech, det) in pick.items():
        s = A[A.technology.astype(str).eq(tech) & A.techdetail.astype(str).eq(det)]
        if "scenario" in s: s = s[s.scenario.astype(str) == scenario]
        yrs = sorted(s.yr.dropna().unique())
        if not yrs: continue
        yr = 2024 if 2024 in yrs else min(y for y in yrs if y > 2024)  # SMR: ATB starts in 2030
        s = s[s.yr == yr]
        for p, name in par.items():
            v = s[s.core_metric_parameter == name].value
            if len(v):
                v = float(v.median())  # capital and O&M rows are identical across tax-credit cases
                out[f"{k}_{p}"] = v if p == "hr" else v * USD22_TO_24
                BASIS.append(dict(key=f"{k}_{p}", technology=tech, techdetail=det, parameter=name, atb_year=int(yr),
                                  value_usd2022=v, value_model=out[f"{k}_{p}"],
                                  unit="MMBtu/MWh" if p == "hr" else ("USD/kW" if p == "capex" else "USD/kW-yr" if p == "fom" else "USD/MWh")))
    return out


def fx_rates(P):
    f = INP / "fx_2023_2024.json"
    if f.exists():
        js = json.loads(f.read_text())[1]
        for c, iso in WB.items():
            v = [r["value"] for r in js if r["countryiso3code"] == iso and r["date"] == "2024" and r["value"]]
            if v and f"fx_{c}" not in P: P[f"fx_{c}"] = float(v[0])
    return P


def hav(lo1, la1, lo2, la2):
    lo1, la1, lo2, la2 = map(np.radians, (lo1, la1, lo2, la2))
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def ensure_atb_extract():
    """Rebuild model_inputs/atb_extract.csv from model_inputs/ATBe.csv when it lacks the small-reactor rows
    (ATB publishes them from 2030) or the Advanced/Conservative scenarios."""
    f, full = INP / "atb_extract.csv", INP / "ATBe.csv"
    ok = False
    if f.exists():
        A = pd.read_csv(f, low_memory=False, usecols=["techdetail", "scenario", "core_metric_variable"])
        ok = (A.techdetail.astype(str).eq("Nuclear - Small") & A.core_metric_variable.astype(str).eq("2030")).any() \
            and set(A.scenario.astype(str)) >= {"Advanced", "Moderate", "Conservative"}
    if ok: return "ok"
    if not full.exists():
        return "MISSING SMR ROWS: put the 2024 ATB summary file at model_inputs/ATBe.csv (fetch_profiles.py downloads it)"
    keep = []
    for ch in pd.read_csv(full, chunksize=500_000, low_memory=False):
        m = (ch.technology.astype(str).str.contains("|".join(ATB_KEEP)) & ch.core_metric_parameter.isin(ATB_PAR)
             & ch.scenario.astype(str).isin(["Advanced", "Moderate", "Conservative"])
             & ch.core_metric_variable.astype(str).isin(["2023", "2024", "2025", "2030"]))
        keep.append(ch[m])
    pd.concat(keep).to_csv(f, index=False)
    (INP / "atb_extract.csv.source.txt").write_text(
        "https://oedi-data-lake.s3.amazonaws.com/ATB/electricity/csv/2024/ATBe.csv\nNREL 2024 ATB, doi:10.25984/2377191; "
        "rows filtered by hub_milp.py/fetch_profiles.py (years 2023-2025 and 2030; three scenarios)")
    return "rebuilt from ATBe.csv"


def preflight():
    """Stop before solving if an input is missing or stale; print what was found."""
    rows, fatal = [], False
    def line(name, state, bad=False):
        nonlocal fatal; fatal |= bad; rows.append(f"  {'FAIL' if bad else 'ok  '}  {name}: {state}")
    st = ensure_atb_extract(); line("ATB extract with SMR (2030) and three scenarios", st, st.startswith("MISSING"))
    line("Eskom time-of-use hours (model_inputs/za_tou.csv)", "found" if (INP / "za_tou.csv").exists() else
         "MISSING: copy it from the rise folder on D:", not (INP / "za_tou.csv").exists())
    for f in CONN_FILES:
        line(f"connectivity file {f}", str(CONN / f) if (CONN / f).exists() else
             f"MISSING in {CONN}: run connectivity_analysis.py, or pass --conn-dir to the folder that holds it",
             not (CONN / f).exists())
    S = pd.read_csv(INP / "sites.csv")
    for c in S.city:
        f = INP / f"pv_{c.replace(' ', '_')}_2023.json"
        if not f.exists(): line(f"PV profile {c}", "MISSING", True); continue
        tilt = json.loads(f.read_text())["inputs"]["mounting_system"]["fixed"]["slope"]["value"]
        if not 0 <= tilt <= 60: line(f"PV profile {c}", f"tilt {tilt} deg is implausible: rerun fetch_profiles.py", True)
    line("PV profiles", f"{len(S)} sites checked")
    print("Input check:\n" + "\n".join(rows))
    if fatal: raise SystemExit("Stopped: fix the FAIL lines above (nothing was solved).")


# ------------------------------------------------------------------ profiles and prices
def profile(kind, city):
    f = INP / f"{kind}_{city.replace(' ', '_')}_2023.json"
    if not f.exists(): return None
    js = json.loads(f.read_text())
    if kind == "pv":
        x = np.array([h["P"] for h in js["outputs"]["hourly"]], float) / 1000.0  # W per kWp -> kW/kW
    else:
        x = np.array([v["electricity"] for v in js["data"].values()], float)      # kW per kW
    if len(x) != T: raise ValueError(f"{f.name}: {len(x)} hours, expected {T}")
    return np.clip(x, 0, 1)


def grid_price(city, cc, P, sites):
    """USD/MWh for each hour (UTC hour index of 2023) and USD per MW-month of peak import; None if unsourced."""
    flags = []
    if cc == "NG":
        if not {"ng_bandA", "fx_NG"} <= P.keys(): return None, None, ["NG tariff or fx missing"]
        return np.full(T, P["ng_bandA"] * 1000 / P["fx_NG"]), 0.0, ["flat Band A tariff; no demand charge"]
    if cc == "KE":
        if not {"ke_ci5_energy", "ke_fcc", "ke_ci5_demand", "fx_KE"} <= P.keys(): return None, None, ["KE tariff or fx missing"]
        e = (P["ke_ci5_energy"] + P["ke_fcc"]) * 1000 / P["fx_KE"]
        return np.full(T, e), P["ke_ci5_demand"] * 1000 / P["fx_KE"], ["CI5 peak energy charge every hour (off-peak hours not sourced)"]
    # ZA, Megaflex >= 132 kV; zone by distance from Johannesburg
    j = sites.set_index("city").loc["Johannesburg"]; s = sites.set_index("city").loc[city]
    km = float(hav(j.lon, j.lat, s.lon, s.lat))
    zn = "le300" if km <= 300 else "300_600" if km <= 600 else "600_900" if km <= 900 else "gt900"
    need = [f"za_energy_{zn}_{a}_{b}" for a in ("high", "low") for b in ("peak", "standard", "offpeak")] + \
           [f"za_tnc_{zn}", "za_anc", "za_elec_subsidy", "za_afford_subsidy", "fx_ZA"]
    if not set(need) <= P.keys(): return None, None, ["ZA tariff or fx missing"]
    t = pd.date_range("2023-01-01", periods=T, freq="h") + pd.Timedelta(hours=2)  # UTC -> SAST
    season = np.where(t.month.isin([6, 7, 8]), "high", "low")
    adder = P["za_anc"] + P["za_elec_subsidy"] + P["za_afford_subsidy"]
    tou = INP / "za_tou.csv"
    if tou.exists():
        Q = pd.read_csv(tou)  # daytype in {weekday, saturday, sunday}; public holidays not applied
        day = np.where(t.dayofweek < 5, "weekday", np.where(t.dayofweek == 5, "saturday", "sunday"))
        key = dict(zip(zip(Q.daytype, Q.season, Q.hour), Q.period))
        period = np.array([key[(d, s_, h)] for d, s_, h in zip(day, season, t.hour)])
    else:
        period = np.full(T, "standard"); flags.append("Megaflex TOU hours not supplied: standard-period rate every hour")
    c_kwh = np.array([P[f"za_energy_{zn}_{s_}_{p}"] for s_, p in zip(season, period)]) + adder
    flags.append(f"zone {zn} ({km:.0f} km from Johannesburg)")
    return c_kwh * 10 / P["fx_ZA"], P[f"za_tnc_{zn}"] * 1000 / P["fx_ZA"], flags


# ------------------------------------------------------------------ one site, one year
def solve_site(load, techs, price=None, dcharge=0.0, rte=0.85, dur=4.0, cf_smr=0.93):
    """techs: dict name -> dict(ann=USD per MW-yr of capacity, var=USD/MWh, cf=array or None).
    Battery: name 'batt' (ann per MW of power at dur hours). Grid: price array (USD/MWh) or None.
    Returns cost, capacities and hourly dispatch. Variables are stacked by block."""
    gens = [k for k in techs if k != "batt"]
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
    # equality: hourly balance (+ battery state)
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
    # inequalities: x_t - cf_t * C <= 0
    rows, cols, vals, k0 = [], [], [], 0
    def cap(k, ck, cf):
        nonlocal k0
        r = k0 + I; rows.extend(r); cols.extend(off[k] + I); vals.extend([1.0] * T)
        rows.extend(r); cols.extend([off["C_" + ck]] * T); vals.extend(-np.broadcast_to(cf, T)); k0 += T
    for k in gens: cap(k, k, techs[k]["cf"] if techs[k]["cf"] is not None else (cf_smr if k == "smr" else 1.0))
    if has_b: cap("ch", "batt", 1.0); cap("dis", "batt", 1.0); cap("soc", "batt", dur)
    if has_g: cap("grid", "gmax", 1.0)
    A_ub = sp.csr_matrix((vals, (rows, cols)), shape=(k0, n))
    r = linprog(c, A_ub=A_ub, b_ub=np.zeros(k0), A_eq=A_eq, b_eq=b_eq, bounds=(0, None), method="highs",
                options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9})
    if r.status != 0: return dict(status=r.message)
    x = r.x
    disp = {k: x[off[k]:off[k] + T] for k, _ in blocks}
    supply = sum(disp[k] for k in gens) + (disp["dis"] - disp["ch"] if has_b else 0) + (disp["grid"] if has_g else 0)
    assert np.abs(supply - load).max() < 1e-5 * load, "hourly energy balance violated"
    out = dict(status="optimal", cost=float(r.fun), **{"cap_" + k: float(x[off["C_" + k]]) for k in caps})
    for k in gens + (["grid"] if has_g else []): out["mwh_" + k] = float(disp[k].sum())
    return out | {"dispatch": disp}


def site_techs(city, cc, P, C, excl):
    r, n = P.get("wacc"), 30
    techs = {}
    if r is None: excl.append((city, "all", "no sourced WACC")); return techs
    pv, wd = profile("pv", city), profile("wind", city)
    def fixed(k, life=n): return 1000 * (C[f"{k}_capex"] * crf(r, life) + C[f"{k}_fom"])
    for k, cf, more in [("pv", pv, []), ("wind", wd, []), ("smr", None, ["smr_fuel"]), ("gasct", None, ["gasct_hr"]), ("gascc", None, ["gascc_hr"])]:
        need = [f"{k}_capex", f"{k}_fom"] + ([] if k in ("pv", "wind") else [f"{k}_vom"]) + more
        miss = [m for m in need if m not in C] + (["hourly profile"] if k in ("pv", "wind") and cf is None else [])
        if k.startswith("gas") and f"gas_{cc}" not in P: miss.append(f"gas price {cc}")
        if miss: excl.append((city, k, "; ".join(miss))); continue
        var = C.get(f"{k}_vom", 0.0) + (C["smr_fuel"] if k == "smr" else 0) + (C[f"{k}_hr"] * P[f"gas_{cc}"] if k.startswith("gas") else 0)
        techs[k] = dict(ann=fixed(k), var=var, cf=cf)
    if {"batt_capex", "batt_fom", "batt_life", "batt_rte"} <= (C.keys() | P.keys()):
        techs["batt"] = dict(ann=1000 * (C["batt_capex"] * crf(r, P["batt_life"]) + C["batt_fom"]))
    else: excl.append((city, "batt", "ATB battery rows missing"))
    return techs


# ------------------------------------------------------------------ VCL over the eligibility sweep
def vcl_table(Z):
    """Z: dict city -> annual cost (USD) for the case. Returns VCL rows for every (Lambda, nu, d_max, cluster)."""
    Pq = pd.read_csv(CONN / "m4_pair_thresholds.csv").groupby("city")[["L_nu1", "L_nu2_opt", "L_nu2_con"]].min()
    R = pd.read_csv(CONN / "physical_vs_logical.csv").set_index("city")
    Cl = pd.read_csv(CONN / "closure_landing.csv")
    rows = []
    for (d, L), g in Cl.groupby(["d_max_km", "lambda_ms"]):
        for col in Pq.columns:
            elig = [c for c in Z if c in Pq.index and Pq.loc[c, col] <= L and R.loc[c, f"clusters_{d}km"] >= 1]
            if not elig: continue
            zs = min(Z[c] for c in elig); best = min(elig, key=Z.get)
            near = sorted(c for c in elig if Z[c] <= 1.05 * zs)
            for cl, stranded in zip(g.cluster, g.stranded_nodes.fillna("")):
                left = [c for c in elig if c not in [s.strip() for s in stranded.split(";") if s.strip()]]
                z2 = min((Z[c] for c in left), default=np.inf)
                v = z2 - zs
                assert v >= -1e-6, "negative VCL"
                rows.append(dict(lambda_ms=L, requirement=col, d_max_km=d, cluster=cl, z_star_musd=zs / 1e6, best_site=best,
                                 near_optimal_5pct="; ".join(near), z_closed_musd=z2 / 1e6,
                                 next_site=min(left, key=Z.get) if left else "none eligible",
                                 vcl_musd_per_yr=v / 1e6 if np.isfinite(v) else np.inf))
    return pd.DataFrame(rows)


def main(overrides=(), tag="", scenario="Moderate"):
    preflight()
    P = fx_rates(register()); C = atb_costs(scenario=scenario); print("ATB scenario:", scenario)
    for kv in overrides:  # sensitivity: --set key=value replaces a register or ATB value (key names as in hub_cost_basis.csv)
        k, v = kv.split("="); (C if k in C else P)[k] = float(v); print("override", k, "=", v)
    for k in ("batt_life", "batt_rte"): C.setdefault(k, P.get(k))
    sites = pd.read_csv(INP / "sites.csv")
    load = P["hub_it"] * P["pue"]
    excl, rows, keep = [], [], {}
    for city in sites.city:
        cc = CC[city]
        techs = site_techs(city, cc, P, C, excl)
        price, dch, flags = grid_price(city, cc, P, sites)
        if price is None: excl.append((city, "grid", "; ".join(flags)))
        for case, pr in (("grid", price), ("islanded", None)):
            if case == "grid" and pr is None: continue
            r = solve_site(load, techs, pr, dch or 0.0, rte=P.get("batt_rte", 0.85), cf_smr=P.get("smr_cf", 0.93))
            if r.get("status") != "optimal": excl.append((city, case, str(r.get("status")))); continue
            disp = r.pop("dispatch")
            rows.append(dict(city=city, cc=cc, case=case, cost_musd_yr=r["cost"] / 1e6,
                             usd_per_mwh=r["cost"] / (load * T), flags="; ".join(flags) if case == "grid" else "",
                             **{k: v for k, v in r.items() if k.startswith(("cap_", "mwh_"))}))
            keep[city, case] = disp
    S = pd.DataFrame(rows); S.to_csv(RES / f"hub_site_costs{tag}.csv", index=False)
    pd.DataFrame(BASIS).to_csv(RES / f"hub_cost_basis{tag}.csv", index=False)
    pd.DataFrame(excl, columns=["city", "item", "reason"]).to_csv(RES / f"hub_exclusions{tag}.csv", index=False)
    print(S[["city", "case", "cost_musd_yr", "usd_per_mwh"]].round(2).to_string(index=False))
    out = []
    for case in ("grid", "islanded"):
        Z = {c: z * 1e6 for c, z in S[S.case == case].set_index("city").cost_musd_yr.items()}
        if Z: out.append(vcl_table(Z).assign(case=case))
    V = pd.concat(out); V.to_csv(RES / f"vcl_cost{tag}.csv", index=False)
    h = V[(V.lambda_ms == 200) & (V.requirement == "L_nu2_opt") & (V.d_max_km == 500)]
    print("\nheadline (200 ms, two paths, 500 km):\n", h[["case", "cluster", "best_site", "next_site", "vcl_musd_per_yr"]].round(2).to_string(index=False))
    for case in ("grid", "islanded"):  # hourly dispatch of the headline optimum, for the dispatch figure
        b = h[h.case == case].best_site
        if len(b) and (b.iloc[0], case) in keep:
            pd.DataFrame(keep[b.iloc[0], case]).to_csv(RES / f"hub_dispatch_{case}{tag}.csv", index_label="hour_utc")


def selftest():
    """Made-up inputs, for checking the code only; nothing is written."""
    rng = np.random.default_rng(1); h = np.arange(T) % 24
    pv = np.clip(np.sin((h - 6) / 12 * np.pi), 0, None) * rng.uniform(0.6, 1, T)
    wd = rng.uniform(0, 0.6, T)
    t = {"pv": dict(ann=60e3, var=0, cf=pv), "wind": dict(ann=110e3, var=0, cf=wd),
         "gasct": dict(ann=80e3, var=40, cf=None), "batt": dict(ann=50e3)}
    a = solve_site(100.0, t, np.full(T, 120.0), 0)
    b = solve_site(100.0, t, None)
    c = solve_site(100.0, {"gasct": t["gasct"]}, None)
    assert a["status"] == b["status"] == c["status"] == "optimal"
    assert a["cost"] <= b["cost"] + 1e-6 <= c["cost"] + 1e-6, "adding options must not raise cost"
    assert abs(c["cost"] - (80e3 * 100 + 40 * 100 * T)) < 1e-3 * c["cost"], "gas-only cost must equal capacity + fuel"
    Z = {"A": 10e6, "B": 12e6, "C": 11e6}
    left = {"A": ["B", "C"]}; assert min(Z[c] for c in left["A"]) - min(Z.values()) == 1e6
    print("selftest passed:", {k: round(v["cost"] / 1e6, 3) for k, v in zip("abc", (a, b, c))}, "(made-up numbers)")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--selftest", action="store_true")
    a.add_argument("--set", action="append", default=[], help="sensitivity, e.g. --set smr_cf=0.81")
    a.add_argument("--tag", default="", help="suffix for output files, e.g. _smrcf81")
    a.add_argument("--scenario", default="Moderate", choices=["Advanced", "Moderate", "Conservative"], help="ATB cost scenario")
    a.add_argument("--conn-dir", default=None, help="folder with the three connectivity CSVs (default: results/)")
    a.add_argument("--all", action="store_true", help="run the baseline and the four sensitivity cases")
    v = a.parse_args()
    if v.conn_dir: CONN = Path(v.conn_dir)
    if v.all and not v.selftest:
        for tag, sc, st in [("", "Moderate", []), ("_advanced", "Advanced", []), ("_conservative", "Conservative", []),
                            ("_smrcf81", "Moderate", ["smr_cf=0.81"]),
                            ("_irena", "Moderate", ["pv_capex=691", "wind_capex=1041", "batt_capex=768"])]:
            print("\n==========", tag or "baseline"); BASIS.clear(); main(st, tag, sc)
        raise SystemExit
    selftest() if v.selftest else main(v.set, v.tag, v.scenario)
