"""make_tables_r1.py -- supplement tables written straight from results/*.csv (no typed numbers). python3 -I make_tables_r1.py <output folder>"""
import sys; from pathlib import Path
import numpy as np, pandas as pd
R=Path(__file__).resolve().parent/"results"; O=Path(sys.argv[1] if len(sys.argv)>1 else R)
T={"-":"--","peak":"peak","tou":"hourly","offpeak":"off-peak"}; out=[]
def f(v,o): s="below 0" if v<0 else f"{v:,.0f}"; return f"\\textbf{{{s}}}" if v>=o else s
Q=pd.read_csv(R/"r4_oat.csv"); P=["Lenya-Nairobi","Duynefontein-Cape Town","Geregu-Abuja"]
n={"cost of capital":"Cost of capital, 5\\% / 15.6\\%","tariff (off-peak all hours; peak all hours)":"Kenyan tariff, off-peak / peak all hours","tie cost multiplier":"Tie cost, $\\times$0.5 / $\\times$2","hub size MW IT":"Hub size, 100 / 500~MW IT","recovery years":"Recovery period, 30 / 60 years","grid as backup (0 no,1 yes)":"Grid as backup, no / yes","reactor availability":"Reactor availability, 0.85 / 0.95","construction months":"Construction time, 43 / 107 months"}
out.append("\\begin{table}[htbp]\\centering\\caption{One-at-a-time sensitivity of the break-even overnight cost (2022~USD/kW), continuous capacity, Advanced operating cost and schedule, 12\\% cost of capital. Each cell: low / high value of the parameter.}\\label{tab:oat}\\small\\begin{tabular}{@{}lrrr@{}}\\toprule Parameter & Lenya--Nairobi & Duynefontein--Cape Town & Geregu--Abuja \\\\ \\midrule")
out.append("Base & "+" & ".join(f"{Q[(Q.pair==p)&(Q.parameter=='base')].be_low.iloc[0]:,.0f}" for p in P)+" \\\\")
for k,l in n.items():
    c=[]
    for p in P: q=Q[(Q.pair==p)&(Q.parameter==k)]; c.append("--" if q.empty else f"{q.be_low.iloc[0]:,.0f} / {q.be_high.iloc[0]:,.0f}")
    out.append(l+" & "+" & ".join(c)+" \\\\")
out.append("\\bottomrule\\end{tabular}\\end{table}")
W=pd.read_csv(R/"r4_breakeven_wacc.csv")
out.append("\\begin{table}[htbp]\\centering\\caption{Break-even overnight cost (2022~USD/kW) by cost of capital, continuous capacity, Advanced operating cost and schedule, grid credited as backup, 30-year recovery. Bold: at or above the Advanced overnight cost of 5,500.}\\label{tab:wacc}\\small\\begin{tabular}{@{}lllrrrrrr@{}}\\toprule Site & City & Tariff & 5\\% & 7\\% & 8.75\\% & 10\\% & 12\\% & 15.6\\% \\\\ \\midrule")
for (s,c,t),q in W[W.grid_credit].groupby(["site","city","tariff"],sort=False): out.append(f"{s} & {c} & {T[t]} & "+" & ".join(f(v,5500) for v in q.sort_values("wacc").be_Advanced)+" \\\\")
out.append("\\bottomrule\\end{tabular}\\end{table}")
U=pd.read_csv(R/"r1_units.csv"); q=U[U.grid_credit&(U["case"]=="Advanced")&(U.wacc!=.156)]
out.append("\\begin{table}[htbp]\\centering\\caption{Break-even overnight cost with whole 300~MWe units (2022~USD/kW), Advanced operating cost and schedule, grid credited. A: two units, no value for surplus. B: one unit carrying 179~MW of IT load, local supply for the rest. Bold: at or above 5,500.}\\label{tab:units}\\footnotesize\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{@{}lllrrrrrrrrrr@{}}\\toprule & & & \\multicolumn{2}{c}{5\\%} & \\multicolumn{2}{c}{7\\%} & \\multicolumn{2}{c}{8.75\\%} & \\multicolumn{2}{c}{10\\%} & \\multicolumn{2}{c}{12\\%} \\\\ Site & City & Tariff & A & B & A & B & A & B & A & B & A & B \\\\ \\midrule")
for (s,c,t),g in q.groupby(["site","city","tariff"],sort=False): g=g.sort_values("wacc"); out.append(f"{s} & {c} & {T[t]} & "+" & ".join(f"{f(a,5500)} & {f(b,5500)}" for a,b in zip(g.be_two_units,g.be_one_unit_plus_local))+" \\\\")
out.append("\\bottomrule\\end{tabular}\\end{table}")
m=U[U.grid_credit&(U["case"]=="Moderate")&np.isclose(U.wacc,.12)]
out.append("\\begin{table}[htbp]\\centering\\caption{Break-even overnight cost at 12\\% with Moderate operating cost and schedule (2022~USD/kW), grid credited; compare with an overnight cost of 8,000.}\\label{tab:mod}\\small\\begin{tabular}{@{}lllrrr@{}}\\toprule Site & City & Tariff & Continuous & Two whole units & One unit $+$ local \\\\ \\midrule")
for x in m.itertuples(): out.append(f"{x.site} & {x.city} & {T[x.tariff]} & {f(x.be_continuous,8000)} & {f(x.be_two_units,8000)} & {f(x.be_one_unit_plus_local,8000)} \\\\")
out.append("\\bottomrule\\end{tabular}\\end{table}")
G=pd.read_csv(R/"r4_gas_sweep.csv"); G=G[G.grid_credit]
def g(s,r,x,k): return G[(G.site==s)&np.isclose(G.wacc,r)&np.isclose(G.gas,x)][k].iloc[0]
out.append("\\begin{table}[htbp]\\centering\\caption{Local $N-1$ supply cost (million 2024~USD per year per 100~MW IT) by delivered gas price and cost of capital. Reactor rows include tie and backup, with continuous capacity.}\\label{tab:gas}\\small\\begin{tabular}{@{}lrrrrrr@{}}\\toprule & \\multicolumn{3}{c}{Abuja (Geregu)} & \\multicolumn{3}{c}{Cape Town (Duynefontein)} \\\\ Gas (USD/MMBtu) & 5\\% & 7\\% & 12\\% & 5\\% & 7\\% & 12\\% \\\\ \\midrule")
for x in (2,4,6,8,10,12,15,20,25): out.append(f"{x} & "+" & ".join(f"{g(s,r,x,'local'):.1f}" for s in ("Geregu","Duynefontein") for r in (.05,.07,.12))+" \\\\")
out.append("\\midrule")
for k in ("Advanced","Moderate","Conservative"): out.append(f"{k} reactor & "+" & ".join(f"{g(s,r,2,k):.1f}" for s in ("Geregu","Duynefontein") for r in (.05,.07,.12))+" \\\\")
out.append("\\bottomrule\\end{tabular}\\end{table}")
D=pd.read_csv(R/"r1_siting.csv"); reg={"free":"Any of ten cities","NG":"Nigeria only","KE":"Kenya only","ZA":"South Africa only"}
def hubs(s): return "; ".join(x.replace("+"," and ").replace(":"," (")+")" for x in s.split("; ")) if isinstance(s,str) and s else "none"
def fl(split,cap,lab):
    out.append("\\begin{table}[htbp]\\centering\\caption{"+cap+"}\\label{"+lab+"}\\footnotesize\\setlength{\\tabcolsep}{4pt}\\begin{tabularx}{\\textwidth}{@{}llrrrrr>{\\RaggedRight\\arraybackslash}X@{}}\\toprule Untested & Hub region & Paths & Cases & Feasible cells & \\multicolumn{2}{c}{With a reactor} & Hubs (cells) at base cost \\\\ pairs & & & & of 32 & contin. & whole & \\\\ \\midrule")
    for ru,rn in (("pass_multi","admitted"),("fail","excluded")):
        for h in reg:
            for nu in (1,2):
                q=D[(D.ke_landings==split)&(D.untested==ru)&(D.hub_region==h)&(D.nu==nu)]
                if q.empty: continue
                c=q[q.capacity=="continuous"]; w=q[q.capacity!="continuous"]; assert c.feasible_cells.nunique()==1
                b=c[(c.wacc==.12)&c.grid_credit&(c.reactor_case=="Moderate")&(c.ke_tariff=="tou")].hubs.iloc[0]
                out.append(f"{rn} & {reg[h]} & {nu} & {len(c)} & {c.feasible_cells.iloc[0]} & {(c.cells_with_reactor>0).sum()} & {(w.cells_with_reactor>0).sum()} & {hubs(b)} \\\\")
    out.append("\\bottomrule\\end{tabularx}\\end{table}")
fl("one cluster","Facility-location runs with Kenyan landings as one cluster (the adopted rule). Contin.: continuous reactor capacity; whole: whole 300~MWe units.","tab:fl")
fl("three landings","Sensitivity: Mombasa, Nyali and Mtwapa counted as three separate landings; two-path cases only.","tab:fl3")
(O/"supptab_r1.tex").write_text("\n".join(out)+"\n")
L=pd.read_csv(R/"r1_lenya.csv"); o=[]; pf=lambda b:"pass" if b else "fail"
for d in ("Bondo sub-county","Central Sakwa location"):
    for y in (2019,2026): q=L[(L.density==d)&(L.year==y)].set_index("radius_km"); o.append(f"{d} & {y} & {q.density_land_only.iloc[0]:.0f} & {q.people[3.2]:,.0f} & {pf(q.pass_full_circle[3.2])} & {q.people[16.0]:,.0f} & {pf(q.pass_full_circle[16.0])} & {pf(q.pass_land_only[16.0])} \\\\")
(O/"lenyatab.tex").write_text("\\begin{table}[htbp]\\centering\\caption{Population screen at Lenya under alternative densities and years. Limits: 6,210 people within 3.2~km and 155,261 within 16~km (full circle), or 193~persons/km$^2$ on land only. Growth: 2.3\\% a year, the 2009--2019 rate of Bondo sub-county.}\\label{tab:lenya}\\small\\begin{tabular}{@{}lrrrlrll@{}}\\toprule Density source & Year & Per km$^2$ & 3.2 km & & 16 km & & Land only \\\\ \\midrule "+" ".join(o)+" \\bottomrule\\end{tabular}\\end{table}\n")
