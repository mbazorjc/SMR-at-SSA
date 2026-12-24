"""check_paper_numbers.py -- recomputes the numbers quoted in the paper from results/*.csv and looks each one up in
reported_values.csv, which lists the passages of the paper (M) and supplement (S) that quote them, as printed (LaTeX)."""
import re, sys; from pathlib import Path
import csv; import numpy as np, pandas as pd
R=Path(__file__).resolve().parent/"results"; Q=list(csv.DictReader(open(R.parent.parent/"reported_values.csv",encoding="utf-8")))
M,S=("\n".join(q["passage"] for q in Q if q["document"]==d) for d in "MS"); n=[0,0]
def ck(v,ctx,doc="M"):
    n[0]+=1; ok=ctx.format(v) in (M if doc=="M" else S)
    if not ok: n[1]+=1; print("MISSING:",ctx.format(v))
B=pd.read_csv(R/"r4_breakeven_pairs.csv"); U=pd.read_csv(R/"r1_units.csv"); W=pd.read_csv(R/"r4_breakeven_wacc.csv"); O=pd.read_csv(R/"r4_oat.csv"); D=pd.read_csv(R/"r1_siting.csv"); C=pd.read_csv(R/"r1_redispatch.csv"); L=pd.read_csv(R/"r1_lenya.csv"); P=pd.read_csv(R/"r1_lenya_location.csv"); X=pd.read_csv(R/"r4_side.csv"); N=pd.read_csv(R/"node_costs_v4.csv")
b=lambda s,c,t="-":B[(B.site==s)&(B.city==c)&(B.tariff==t)].iloc[0]
u=lambda s,c,t="-",w=.12,g=True,k="Advanced":U[(U.site==s)&(U.city==c)&(U.tariff==t)&np.isclose(U.wacc,w)&(U.grid_credit==g)&(U["case"]==k)].iloc[0]
f0=lambda v:f"{v:,.0f}"
for s,c in (("Geregu","Abuja"),("Geregu","Lagos"),("Duynefontein","Cape Town"),("Thyspunt","Gqeberha"),("Bantamsklip","Cape Town")):
    x,y=b(s,c),u(s,c); ck(f"{s} & {c} & {x.tie_km:.1f} & {x.local_N1:.1f} & {x.reactor_Advanced:.1f} & {x.reactor_Moderate:.1f} & {f0(x.be_Advanced)} & {f0(y.be_two_units)} & {f0(y.be_one_unit_plus_local)}","{}")
x,y=b("Itu","Abuja"),u("Itu","Abuja"); assert y.be_one_unit_plus_local<0; ck(f"Itu & Abuja & {x.tie_km:.1f} & {x.local_N1:.1f} & {x.reactor_Advanced:.1f} & {x.reactor_Moderate:.1f} & {f0(x.be_Advanced)} & {f0(y.be_two_units)} & below zero","{}")
for c in ("Nairobi","Chuka"):
    h,o,p=(b("Lenya",c,t) for t in ("tou","offpeak","peak")); q=[u("Lenya",c,t) for t in ("tou","offpeak","peak")]; tr=lambda a:f"{f0(a[0])} ({f0(a[1])}--{f0(a[2])})"
    ck(f"{c} & {h.tie_km:.1f} & {h.local_N1:.1f} ({o.local_N1:.1f}--{p.local_N1:.1f}) & {h.reactor_Advanced:.1f} & {h.reactor_Moderate:.1f} & {tr([h.be_Advanced,o.be_Advanced,p.be_Advanced])} & {tr([z.be_two_units for z in q])} & {tr([z.be_one_unit_plus_local for z in q])}","{}")
A=U[np.isclose(U.wacc,.12)&U.grid_credit&(U["case"]=="Advanced")]; d=(1-A.be_two_units/A.be_continuous)*100
cc=A.site.map(dict(Itu="NG",Geregu="NG",Lenya="KE",Duynefontein="ZA",Bantamsklip="ZA",Thyspunt="ZA")); g=d.groupby(cc)
ck(f"{d.min():.0f}--{d.max():.0f}\\%","{}"); ck(f"{g.min()['KE']:.0f}--{g.max()['KE']:.0f}\\% in Kenya, {g.min()['ZA']:.0f}\\% in South Africa and {g.min()['NG']:.0f}--{g.max()['NG']:.0f}\\% in Nigeria","{}")
w=lambda c,t,r,cr=True:W[(W.site=="Lenya")&(W.city==c)&(W.tariff==t)&np.isclose(W.wacc,r)&(W.grid_credit==cr)].iloc[0]
ck(f0(w("Nairobi","tou",.07).be_Advanced),"to {} at 7\\%"); ck(f0(w("Nairobi","tou",.05).be_Advanced),"to {} at 5\\%"); ck(f0(w("Nairobi","tou",.12,False).be_Advanced),"to {} USD/kW"); ck(f0(w("Nairobi","tou",.12).be60_Advanced-w("Nairobi","tou",.12).be_Advanced),"adds only {} USD/kW"); ck(f0(w("Nairobi","tou",.05).be60_Advanced-w("Nairobi","tou",.05).be_Advanced),"but {} at 5\\%")
V=U[(U["case"]=="Advanced")&(U.wacc<.13)]; ck((V.be_one_unit_plus_local>5500).sum(),"wins in {} of the "+str((V.be_continuous>5500).sum())+" combinations"); assert not (U[U["case"]=="Moderate"].filter(like="be_")>8000).any().any()
two=V[V.be_two_units>5500]; assert set(zip(two.city,two.tariff,two.wacc.round(3),two.grid_credit))=={("Nairobi","peak",.05,True),("Nairobi","peak",.05,False),("Chuka","tou",.05,False),("Chuka","peak",.05,True),("Chuka","peak",.05,False),("Chuka","peak",.07,True),("Chuka","peak",.07,False)}
o=lambda k:O[(O.pair=="Lenya-Nairobi")&(O.parameter==k)].iloc[0]
ck(f"{f0(o('tie cost multiplier').be_low)} or {f0(o('tie cost multiplier').be_high)} USD/kW","{}"); ck(f0(o("hub size MW IT").be_low),"lowers it to {}"); ck(f0(o("construction months").be_low-o("construction months").be_high),"removes {} USD/kW")
F=D[(D.ke_landings=="one cluster")&(D.hub_region=="free")]; assert (F.cells_with_reactor==0).all() and len(F)==2*2*80; ck(len(F)//4,"{} economic cases")
K=D[(D.ke_landings=="one cluster")&(D.hub_region=="KE")&(D.nu==1)&(D.untested=="pass_multi")]; ck((K[K.capacity=="continuous"].cells_with_reactor>0).sum(),"in {} of the 40 one-path cases"); ck((K[K.capacity!="continuous"].cells_with_reactor>0).sum(),"selected in {} of the 40")
for ru,nu,ho in (("pass_multi",1,"Lagos:32"),("pass_multi",2,"Abuja:32"),("fail",1,"Lagos:32"),("fail",2,"Cape Town:10; Cape Town+Durban:9; Cape Town+Lagos:9")): q=F[(F.untested==ru)&(F.nu==nu)]; assert (q.hubs==ho).all(); ck(q.feasible_cells.iloc[0],"& {} & no")
T=D[(D.ke_landings=="three landings")&(D.capacity=="continuous")]; q=T[(T.untested=="pass_multi")&(T.hub_region=="KE")]; ck(q.feasible_cells.iloc[0],"feasible in {} of 32 cells"); assert (q.cells_with_reactor>0).sum()==9
q=T[(T.untested=="fail")&(T.hub_region=="free")]; ck((q.cells_with_reactor>0).sum(),"in 2 of 28 cells in {} of the 40 cases"); assert q.cells_with_reactor.max()==2 and (D[(D.ke_landings=="three landings")&(D.hub_region=="free")&(D.capacity!="continuous")].cells_with_reactor==0).all()
assert C.hours_short.sum()==0; ck(len(C),"({} losses)","S"); ck(len(N),"In total {} programmes","S"); assert len(N[N.level!="N0"])==180
ck(f"{(P.pass_f16_2019).mean()*100:.0f}\\% meet the 16 km limit at the 2019 density and {P.pass_f16_2026.mean()*100:.0f}\\%","{}"); ck(f"{P.pass_f32_2019.mean()*100:.0f}\\% and {P.pass_f32_2026.mean()*100:.0f}\\% meet the","{}"); ck(len(P),"{} land points")
ck(f0(X[X["case"]=="Advanced"].breakeven.iloc[0]),"fall to {} USD/kW"); ck(f"{X.local_musd.iloc[2]:.1f}","pay {} million"); ck(f"{.0491*4/24*8760:.0f}","about {} hours a year")
print(n[0],"numbers checked;",n[1],"missing"); sys.exit(n[1]>0)
