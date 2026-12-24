"""extra_v4.py -- one-at-a-time sensitivities and side calculations quoted in the v4 paper. -> results/r4_oat.csv, r4_side.csv"""
import importlib.util
from pathlib import Path
import numpy as np, pandas as pd
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location("r4",HERE/"reactor_analysis_v4.py"); A=importlib.util.module_from_spec(s); s.loader.exec_module(A); M=A.M
r=.12; R=[]
def add(pair,par,low,high,f):
    R.append(dict(pair=pair,parameter=par,low_value=low,high_value=high,be_low=f(low),be_high=f(high)))
for j,c,t in (("Lenya","Nairobi","tou"),("Geregu","Abuja",None),("Duynefontein","Cape Town",None)):
    km=A.KMJ[j,c]; L=A.local(c,tar=t); base=A.breakeven(L,c,km,"Advanced",r); p=f"{j}-{c}"
    R.append(dict(pair=p,parameter="base",be_low=base,be_high=base))
    add(p,"cost of capital",.05,.156,lambda x:A.breakeven(A.local(c,x,tar=t),c,km,"Advanced",x))
    if t: add(p,"tariff (off-peak all hours; peak all hours)","offpeak","peak",lambda x:A.breakeven(A.local(c,tar=x),c,km,"Advanced",r))
    add(p,"tie cost multiplier",.5,2.,lambda x:A.breakeven(L,c,km,"Advanced",r,mult=x))
    add(p,"hub size MW IT",100.,500.,lambda x:A.breakeven(L,c,km,"Advanced",r,d=x))
    add(p,"recovery years",30,60,lambda x:A.breakeven(L,c,km,"Advanced",r,n=x))
    add(p,"grid as backup (0 no,1 yes)",0,1,lambda x:A.breakeven(A.local(c,r,bool(x),tar=t),c,km,"Advanced",r,bool(x)))
    def phi(x):
        # availability enters slope and FOM as 1/phi
        o=A.PHI; A.PHI=x; v=A.breakeven(L,c,km,"Advanced",r); A.PHI=o; return v
    add(p,"reactor availability",.85,.95,phi)
    def tc(x):
        o=A.SC["Advanced"]["tc"]; A.SC["Advanced"]["tc"]=x/12; v=A.breakeven(L,c,km,"Advanced",r); A.SC["Advanced"]["tc"]=o; return v
    add(p,"construction months",43,107,tc)
D=pd.DataFrame(R); D.to_csv(HERE/"results/r4_oat.csv",index=False); print(D.to_string())
# geothermal price benchmark, 7 USc/kWh, second element: grid capacity or standby CT
S=[]; E=70*A.MWH/1e6; dch=A.PUE*12*A.DCH["Nairobi"]*100/1e6
for nm,L,cr in (("geothermal+grid backup",E+min(dch,A.standby(r)),True),("geothermal+standby CT",E+A.standby(r),False)):
    for k in ("Advanced","Moderate"): S.append((nm,k,L,A.breakeven(L,"Nairobi",A.KMJ["Lenya","Nairobi"],k,r,cr)))
print("energy at 7c",E,"grid cap charge",dch); print(S)
print("energy-only price at which each reactor case breaks even, Nairobi incl tie & backup, USD/MWh:",{k:(A.reactor("Nairobi",A.KMJ["Lenya","Nairobi"],k,r))*1e6/A.MWH for k in A.SC})
# whole units
need=300*A.PUE; print("facility MW",need,"units needed",need/.93/300,"two-unit utilisation",need/(2*300*.93),"annual M$ for two units, Geregu/Lenya:")
u=need/(2*300*.93)
for j,c,t in (("Lenya","Nairobi","tou"),("Geregu","Abuja",None),("Duynefontein","Cape Town",None)): 
    km=A.KMJ[j,c]; L=A.local(c,tar=t)
    fom=lambda k:A.PUE/A.PHI*1000*A.SC[k]["fom"]*A.INF*100/1e6
    print(j,c,{k:(A.breakeven(L,c,km,k,r)*u - fom(k)*(1-u)/A.slope(r,A.SC[k]["tc"])) for k in ("Advanced","Moderate")})
# Geregu crossing gas price by WACC (Advanced, Moderate)
G=pd.read_csv(HERE/"results/r4_gas_sweep.csv"); 
for j in ("Geregu","Duynefontein"):
    for w in (.05,.07,.10,.12,.156):
        q=G[(G.site==j)&np.isclose(G.wacc,w)&G.grid_credit].sort_values("gas")
        for k in ("Advanced","Moderate"):
            d=(q.local-q[k]).values; g=q.gas.values; i=np.where(d>0)[0]
            x=None if len(i)==0 else g[i[0]-1]+(g[i[0]]-g[i[0]-1])*(-d[i[0]-1])/(d[i[0]]-d[i[0]-1])
            print(j,w,k,"cross gas",None if x is None else round(x,2),"carbon USD/t",None if x is None else round((x-(2.98 if j=="Geregu" else 5.25))/.05306,0),"local at 25",round(q.local.iloc[-1],1))
# local slope per USD/MMBtu
q=G[(G.site=="Geregu")&np.isclose(G.wacc,.12)&G.grid_credit]; print(q[["gas","local","be_Advanced","be_Moderate"]].round(1).to_string())
# gas CC with IDC-consistent capital: assume 24-month build
a=M.ATB["Moderate"]; print({k:v for k,v in a.items() if 'gas' in k})
# Darlington-like all-in cost
for allin in (12583.,): 
    for c,j,t in (("Nairobi","Lenya","tou"),("Abuja","Geregu",None)):
        cst=allin*A.PUE/A.PHI*1000*A.CRF(r)*100/1e6+A.opex(A.SC["Moderate"])+A.backup(c,r,True)+A.tie(A.KMJ[j,c],r); print("at",allin,"all-in",c,cst,cst*1e6/A.MWH)

x=.1*a["gascc_capex"]*A.CRF(r)*1000*A.PUE*100/(1-.0491)/1e6; print("10% higher gas CC capital: M$/yr",x,"-> USD2022/kW",x/A.slope(r,43/12))
pd.DataFrame(S,columns=["benchmark","case","local_musd","breakeven"]).to_csv(HERE/"results/r4_side.csv",index=False)
W=pd.read_csv(HERE/"results/r4_breakeven_wacc.csv"); print(W[W.wins_Advanced|W.wins_Moderate|W.wins_Conservative][["city","tariff","wacc","grid_credit","be_Advanced","be60_Advanced"]].round(0).to_string())
print("share of facility load in Kenyan peak",468/2514.28,"one 300 MWe",300/2514.28)
print("max be60 vs occ", W[(W.be60_Advanced>5500)|(W.be60_Moderate>8000)][["city","tariff","wacc","grid_credit","be60_Advanced","be60_Moderate"]].round(0).to_string())
