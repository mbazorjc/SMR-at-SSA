"""make_workbook_r1.py -- break-even check workbook with live formulas (no value is pasted from the model except the columns marked 'model')."""
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as L
H = Path(__file__).resolve().parent; OUT = H / "results"; F = "Arial"
blue, blk, grn = Font(name=F, size=10, color="0000FF"), Font(name=F, size=10), Font(name=F, size=10, color="008000"); bold = Font(name=F, size=10, bold=True); head = PatternFill("solid", fgColor="DDE6F0"); key = PatternFill("solid", fgColor="EAF4EA")
wb = Workbook(); I = wb.active; I.title = "Inputs"; W = wb.create_sheet("Worked_example"); P = wb.create_sheet("All_pairs")
def put(ws, c, v, font=blk, fmt=None, fill=None, wrap=False):
    x = ws[c]; x.value = v; x.font = font; x.alignment = Alignment(wrap_text=wrap, vertical="top" if wrap else "center")
    if fmt: x.number_format = fmt
    if fill: x.fill = fill
put(I, "A1", "Break-even overnight cost: inputs", Font(name=F, size=13, bold=True)); put(I, "A2", "Blue cells are inputs; every other number in the workbook is a formula. Change a blue cell and all sheets recalculate.")
for c, h in zip("ABCDE", ("Input", "Value", "Unit", "Source", "Name in the paper")): put(I, c + "4", h, bold, fill=head)
rows = [("it", "Hub IT load, D", 300, "MW", "Assumption (Section 2.1)", "D"), ("pue", "Power usage effectiveness", 1.56, "-", "Uptime Institute 2024 survey, global mean", "P"), ("phi", "Reactor availability", .93, "-", "ATB 2024 capacity factor", "phi"),
 ("r", "Cost of capital", .12, "fraction", "Base case (IRENA 2025, Africa)", "r"), ("n", "Recovery period", 30, "years", "ATB 2024", "n"), ("inf", "Price conversion 2022 to 2024 USD", 1.072009049080497, "-", "US CPI-U annual averages", "-"),
 ("mwe", "Reactor unit size", 300, "MWe", "ATB 2024 Nuclear - Small", "-"), ("tie", "Tie cost", 1e6, "2024 USD/km", "Assumption (Section 2.4)", "tau"),
 ("ka", "Advanced overnight cost", 5500, "2022 USD/kW", "ATB 2024 / INL/RPT-24-77048", "K"), ("ta", "Advanced construction time", 43, "months", "ATB 2024", "Tc"), ("fa", "Advanced fixed O&M", 118, "2022 USD/kW-yr", "ATB 2024", "F"), ("va", "Advanced variable O&M", 2.2, "2022 USD/MWh", "ATB 2024", "v (part)"), ("ua", "Advanced fuel", 10.006, "2022 USD/MWh", "ATB 2024", "v (part)"),
 ("kc", "Gas combined cycle capital", 1475.29, "2022 USD/kW", "ATB 2024 Moderate, cost year 2024", "a_k"), ("fc", "Gas combined cycle fixed O&M", 33.80, "2022 USD/kW-yr", "ATB 2024 Moderate, cost year 2024", "a_k"), ("vc", "Gas combined cycle variable O&M", 2.14, "2022 USD/MWh", "ATB 2024 Moderate, cost year 2024", "v_k"), ("hc", "Gas combined cycle heat rate", 6.332, "MMBtu/MWh", "ATB 2024 Moderate, cost year 2024", "v_k"), ("ec", "Gas combined cycle forced-outage rate", .0491, "-", "NERC GADS class average (ISO New England)", "phi_k"),
 ("kt", "Gas turbine capital", 1329.20, "2022 USD/kW", "ATB 2024 Moderate, cost year 2024", "a_k"), ("ft", "Gas turbine fixed O&M", 25.80, "2022 USD/kW-yr", "ATB 2024 Moderate, cost year 2024", "a_k"), ("et", "Gas turbine forced-outage rate", .0902, "-", "NERC GADS class average (ISO New England)", "phi_k"),
 ("gn", "Gas price, Nigeria", 2.98, "USD/MMBtu", "2.18 regulated power-sector price (2026) + 0.80 transport", "-"), ("gz", "Gas price, South Africa", 5.25, "USD/MMBtu", "Mean of two 2026 regulated maximum prices", "-"),
 ("nz", "Network charge, Cape Town and Gqeberha", 20.30, "ZAR/kVA-month", "Eskom 2024/25 tariff booklet", "delta"), ("xz", "Exchange rate, South Africa", 18.3377562876435, "ZAR/USD", "2024 average, FRED", "-"),
 ("dk", "Demand charge, Kenya CI5", 300, "KES/kVA-month", "Ministry of Energy, LCPDP 2024-2043, Table 2-7", "delta"), ("xk", "Exchange rate, Kenya", 134.8225, "KES/USD", "2024 average, World Bank", "-"), ("pk", "Energy rate, Kenya CI5 peak", 12.12, "KES/kWh", "LCPDP Table 2-7", "pi"), ("ok", "Energy rate, Kenya CI5 off-peak", 6.06, "KES/kWh", "LCPDP Table 2-7", "pi"), ("fk", "Fuel energy cost charge, Kenya", 3.39, "KES/kWh", "EPRA schedule of tariffs", "pi"), ("sk", "Off-peak share of 2023 hours", 4288 / 8760, "-", "4,288 of 8,760 hours; LCPDP Table 2-8", "-")]
N = {}
for k, (s, lab, v, u, src, sym) in enumerate(rows, 5):
    N[s] = f"Inputs!$B${k}"; put(I, f"A{k}", lab); put(I, f"B{k}", v, blue, "0.0%" if s == "r" else "#,##0" if isinstance(v, (int, float)) and v >= 1000 else "0.0000" if s in ("inf", "ec", "et", "sk", "xk", "xz") else "General"); put(I, f"C{k}", u); put(I, f"D{k}", src); put(I, f"E{k}", sym)
q0 = len(rows) + 7; put(I, f"A{q0}", "Coordinates (decimal degrees)", bold)
for c, h in zip("ABCD", ("Place", "Latitude", "Longitude", "Source")): put(I, f"{c}{q0+1}", h, bold, fill=head)
XY = [("Itu", 5.2016, 7.9861, "Global Energy Monitor (approximate)"), ("Geregu", 7.5649, 6.6847, "Global Energy Monitor (approximate)"), ("Lenya", -.15, 34.097778, "Supplied by the authors; not official"), ("Duynefontein", -33.675, 18.433, "Eskom Nuclear-1 EIA, App. E4"), ("Thyspunt", -34.192, 24.715, "Eskom Nuclear-1 EIA, App. E4"), ("Bantamsklip", -34.707, 19.553, "Eskom Nuclear-1 EIA, App. E4")]
S = pd.read_csv(H.parent / "model_inputs" / "sites.csv").set_index("city"); XY += [(c, float(S.lat[c]), float(S.lon[c]), "City node of the companion study") for c in ("Abuja", "Lagos", "Nairobi", "Chuka", "Cape Town", "Gqeberha")]
R0 = {}
for k, (a, la, lo, src) in enumerate(XY, q0 + 2): R0[a] = k; put(I, f"A{k}", a); put(I, f"B{k}", la, blue, "0.0000"); put(I, f"C{k}", lo, blue, "0.0000"); put(I, f"D{k}", src)
def dist(a, b): la, lo, lb, lp = f"RADIANS(Inputs!$B${R0[a]})", f"RADIANS(Inputs!$C${R0[a]})", f"RADIANS(Inputs!$B${R0[b]})", f"RADIANS(Inputs!$C${R0[b]})"; return f"=2*6371.0088*ASIN(SQRT(SIN(({lb}-{la})/2)^2+COS({la})*COS({lb})*SIN(({lp}-{lo})/2)^2))"
# worked example
put(W, "A1", "Worked example: Geregu to Abuja, 12% cost of capital, Advanced operating cost and schedule", Font(name=F, size=13, bold=True)); put(W, "A2", "All annual amounts are per MW of IT load unless the unit says otherwise. Steps follow Eqs. (1) to (3) of the paper.")
for c, h in zip("ABCDE", ("Step", "Quantity", "Value", "Unit", "How")): put(W, c + "4", h, bold, fill=head)
St = [("1", "Capital recovery factor", f"={N['r']}*(1+{N['r']})^{N['n']}/((1+{N['r']})^{N['n']}-1)", "1/yr", "r(1+r)^n / ((1+r)^n - 1)", "0.000000"),
 ("2", "Interest during construction, beta", f"=((1+{N['r']})^({N['ta']}/12)-1)/(({N['ta']}/12)*LN(1+{N['r']}))", "-", "Eq. (2), Tc = 43/12 years", "0.0000"),
 ("3", "Facility load per MW IT", f"={N['pue']}", "MW", "power usage effectiveness", "0.00"),
 ("4", "Combined cycle capacity after derating", f"=C7/(1-{N['ec']})", "MW", "load / (1 - forced-outage rate)", "0.0000"),
 ("5", "Combined cycle annual fixed cost", f"=C8*1000*({N['kc']}*{N['inf']}*C5+{N['fc']}*{N['inf']})", "USD/yr", "capacity x (capital x CRF + fixed O&M)", "#,##0"),
 ("6", "Combined cycle fuel and variable cost", f"=8760*C7*({N['vc']}*{N['inf']}+{N['hc']}*{N['gn']})", "USD/yr", "energy x (variable O&M + heat rate x gas price)", "#,##0"),
 ("7", "Local N-1 supply cost, c_s", "=C9+C10", "USD/yr", "grid backup has no capacity charge in Nigeria", "#,##0"),
 ("8", "Reactor capacity per MW IT, P/phi", f"=C7/{N['phi']}", "MWe", "1.56 / 0.93", "0.0000"),
 ("9", "Reactor energy cost, 8760 P v", f"=8760*C7*({N['va']}+{N['ua']})*{N['inf']}", "USD/yr", "variable O&M and fuel", "#,##0"),
 ("10", "Backup, b_s", 0, "USD/yr", "grid capacity charge in Nigeria is zero", "#,##0"),
 ("11", "Tie length", dist("Geregu", "Abuja"), "km", "great-circle distance", "0.0"),
 ("12", "Tie cost per MW IT", f"={N['tie']}*C15*C5/{N['it']}", "USD/yr", "tau d CRF / D", "#,##0"),
 ("13", "Left for reactor capital and fixed O&M", "=C11-C13-C14-C16", "USD/yr", "step 7 - 9 - 10 - 12", "#,##0"),
 ("14", "The same per kWe of reactor", "=C17/(C12*1000)", "2024 USD/kWe-yr", "divide by step 8", "0.00"),
 ("15", "The same in 2022 dollars", f"=C18/{N['inf']}", "2022 USD/kWe-yr", "divide by the price conversion", "0.00"),
 ("16", "Less fixed O&M", f"=C19-{N['fa']}", "2022 USD/kWe-yr", "step 15 - F", "0.00"),
 ("17", "Break-even overnight cost, K*", "=C20/(C6*C5)", "2022 USD/kWe", "step 16 / (beta x CRF)", "#,##0.0")]
for k, (a, b, c, u, h, f) in enumerate(St, 5): put(W, f"A{k}", a); put(W, f"B{k}", b, bold if a == "17" else blk); put(W, f"C{k}", c, bold if a == "17" else blk, f, key if a == "17" else None); put(W, f"D{k}", u); put(W, f"E{k}", h)
put(W, "A23", "Check: put K* back into Eq. (1)", bold); put(W, "B24", "Reactor cost at K*, c_js"); put(W, "C24", f"=C12*1000*(C21*C6*C5+{N['fa']})*{N['inf']}+C13+C14+C16", blk, "#,##0"); put(W, "D24", "USD/yr"); put(W, "B25", "Difference from local supply cost"); put(W, "C25", "=C24-C11", blk, "0.000000"); put(W, "D25", "USD/yr")
put(W, "B26", "Local supply per 100 MW IT"); put(W, "C26", "=C11*100/1000000", blk, "0.00"); put(W, "D26", "million USD/yr"); put(W, "B27", "Local supply per MWh"); put(W, "C27", "=C11/(8760*C7)", blk, "0.0"); put(W, "D27", "USD/MWh")
# all pairs
put(P, "A1", "All site-city pairs, 12% cost of capital, Advanced operating cost and schedule, grid credited as backup", Font(name=F, size=13, bold=True)); put(P, "A2", "Costs in million 2024 USD per year per 100 MW IT. Break-even in 2022 USD/kW. 'Model' columns are outputs of the analysis code, shown only for comparison.")
hd = ["Site", "City", "Tariff", "Tie (km)", "Local N-1 supply", "Basis of local cost", "Reactor energy", "Backup", "Tie", "Break-even, continuous capacity", "Model", "Difference", "Break-even, two whole units", "Model", "Difference", "Break-even, one unit + local supply", "Model", "Difference"]
for k, h in enumerate(hd, 1): put(P, f"{L(k)}4", h, bold, fill=head, wrap=True)
M = pd.read_csv(OUT / "r1_units.csv"); M = M[(M.wacc == .12) & M.grid_credit & (M["case"] == "Advanced")].set_index(["site", "city", "tariff"])
lp = pd.read_csv(OUT / "node_costs_v4.csv"); lp = float(lp[(lp.city == "Nairobi") & (lp.level == "N1") & (lp.wacc == .12) & (lp.tariff == "peak")].cost_musd_yr.iloc[0])
crf, bet = "Worked_example!$C$5", "Worked_example!$C$6"; stand = f"({N['pue']}/(1-{N['et']})*1000*({N['kt']}*{N['inf']}*{crf}+{N['ft']}*{N['inf']})*100/1000000)"
def cc(g): return f"({N['pue']}/(1-{N['ec']})*1000*({N['kc']}*{N['inf']}*{crf}+{N['fc']}*{N['inf']})+8760*{N['pue']}*({N['vc']}*{N['inf']}+{N['hc']}*{N[g]}))*100/1000000"
zc = f"{N['pue']}*12*{N['nz']}/{N['xz']}*1000*100/1000000"; kc = f"{N['pue']}*12*{N['dk']}/{N['xk']}*1000*100/1000000"
def ke(s): w = {"peak": f"{N['pk']}", "offpeak": f"{N['ok']}", "tou": f"((1-{N['sk']})*{N['pk']}+{N['sk']}*{N['ok']})"}[s]; return f"8760*{N['pue']}*({w}+{N['fk']})/{N['xk']}*1000*100/1000000+{kc}+{stand}"
r0 = 5
for k, (j, s, t) in enumerate([("Geregu", "Abuja", "-"), ("Geregu", "Lagos", "-"), ("Itu", "Abuja", "-"), ("Duynefontein", "Cape Town", "-"), ("Thyspunt", "Gqeberha", "-"), ("Bantamsklip", "Cape Town", "-")] + [("Lenya", c, t) for c in ("Nairobi", "Chuka") for t in ("offpeak", "tou", "peak")], r0):
    put(P, f"A{k}", j); put(P, f"B{k}", s); put(P, f"C{k}", {"-": "-", "offpeak": "off-peak all hours", "tou": "hourly", "peak": "peak all hours"}[t]); put(P, f"D{k}", dist(j, s), blk, "0.0")
    if s in ("Abuja", "Lagos"): e, b, bk = "=" + cc("gn"), "formula: combined cycle", 0
    elif s in ("Cape Town", "Gqeberha"): e, b, bk = "=" + cc("gz") + "+" + zc, "formula: combined cycle + network charge", "=" + zc
    elif s == "Nairobi" and t == "peak": e, b, bk = lp, "model output (hourly programme builds 241 MW of wind)", "=" + kc
    else: e, b, bk = "=" + ke(t), "formula: grid energy + demand charge + standby turbine", "=" + kc
    put(P, f"E{k}", e, blue if isinstance(e, float) else blk, "0.00"); put(P, f"F{k}", b); put(P, f"G{k}", f"=8760*{N['pue']}*({N['va']}+{N['ua']})*{N['inf']}*100/1000000", blk, "0.00"); put(P, f"H{k}", bk, blk, "0.00"); put(P, f"I{k}", f"={N['tie']}*D{k}*{crf}/{N['it']}*100/1000000", blk, "0.00")
    def K(room, mwe): return f"=(({room})*1000000/(({mwe})*1000*{N['inf']})-{N['fa']})/({bet}*{crf})"
    rm = f"E{k}-G{k}-H{k}"; tie_y = f"{N['tie']}*D{k}*{crf}/1000000"; uit = f"{N['mwe']}*{N['phi']}/{N['pue']}"
    put(P, f"J{k}", K(f"{rm}-I{k}", f"{N['pue']}/{N['phi']}*100"), bold, "#,##0", key); put(P, f"M{k}", K(f"({rm})*{N['it']}/100-{tie_y}", f"2*{N['mwe']}"), bold, "#,##0", key); put(P, f"P{k}", K(f"({rm})*{uit}/100-{tie_y}", f"{N['mwe']}"), bold, "#,##0", key)
    m = M.loc[(j, s, t)]
    for c, v, a in (("K", m.be_continuous, "J"), ("N", m.be_two_units, "M"), ("Q", m.be_one_unit_plus_local, "P")): put(P, f"{c}{k}", round(float(v), 3), grn, "#,##0"); put(P, f"{chr(ord(c)+1)}{k}", f"={a}{k}-{c}{k}", blk, "0.0")
e = r0 + 11; put(P, f"A{e+2}", "Largest absolute difference (USD/kW)", bold)
for c in "LOR": put(P, f"{c}{e+2}", f"=MAX(MAX({c}{r0}:{c}{e}),-MIN({c}{r0}:{c}{e}))", bold, "0.0")
put(P, f"A{e+3}", "Units needed for the 300 MW IT hub"); put(P, f"D{e+3}", f"={N['it']}*{N['pue']}/({N['mwe']}*{N['phi']})", blk, "0.000"); put(P, f"A{e+4}", "IT load carried by one unit (MW)"); put(P, f"D{e+4}", f"={N['mwe']}*{N['phi']}/{N['pue']}", blk, "0.0")
for ws, w in ((I, (44, 14, 18, 58, 18)), (W, (7, 42, 14, 20, 50)), (P, (14, 12, 18, 9, 11, 46, 10, 9, 8) + (13, 9, 11) * 3)):
    for k, x in enumerate(w, 1): ws.column_dimensions[L(k)].width = x
    ws.sheet_view.showGridLines = False
P.row_dimensions[4].height = 54; P.freeze_panes = "D5"; I.freeze_panes = "A5"
wb.save(OUT / "break_even_check.xlsx")
