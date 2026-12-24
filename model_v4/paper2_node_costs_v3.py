"""paper2_node_costs_v3.py -- local supply at a city: wraps hub_milp.py and hub_milp_reliability.py.

Both are loaded with importlib and two functions are replaced in memory:
  1. hub_milp.site_techs  -> no reactor inside the local option. A reactor stands only at a screened site and is priced
     separately (reactor_analysis_v4.py).
  2. hub_milp.grid_price  -> Kenyan CI5 off-peak energy charge in every hour when ke_offpeak_all = 1 (lower bound).
Base inputs that replace register rows: gas 2.98 USD/MMBtu in Nigeria and 5.25 in South Africa (2026), cost of capital 12%.
Imported by node_costs_v4.py; it writes nothing itself.
"""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_spec = importlib.util.spec_from_file_location("hub_milp_reliability", ROOT / "hub_milp_reliability.py")
R = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(R)
H = R.H
CC = H.CC

_site_techs, _grid_price = H.site_techs, H.grid_price


def site_techs_v3(city, cc, P, C, excl):
    t = _site_techs(city, cc, P, C, excl)
    if P.get("keep_smr_at_node", 0.0) != 1.0:
        t.pop("smr", None)
    return t


def grid_price_v3(city, cc, P, sites):
    price, dch, flags = _grid_price(city, cc, P, sites)
    if cc == "KE" and price is not None and P.get("ke_offpeak_all", 0.0) == 1.0:
        e = (P["ke_ci5_offpeak"] + P["ke_fcc"]) * 1000 / P["fx_KE"]
        return np.full(H.T, e), dch, ["CI5 OFF-PEAK energy charge every hour (lower bound)"]
    return price, dch, flags


H.site_techs, H.grid_price = site_techs_v3, grid_price_v3

BASE = {"wacc": 0.12, "gas_NG": 2.98, "gas_ZA": 5.25}
