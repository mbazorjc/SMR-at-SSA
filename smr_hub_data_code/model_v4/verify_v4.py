"""verify_v4.py -- independent recomputation of the break-evens of the paper from Eqs. (1)-(3) and published inputs only (no import of the analysis code).
Local costs are read from node_costs_v4.csv; everything else is typed from the paper."""
import csv, math
from pathlib import Path
H=Path(__file__).resolve().parent/"results"; INF=1.072009; P,phi=1.56,.93; r=.12
rows=list(csv.DictReader(open(H/"node_costs_v4.csv")))
def loc(c,t): return [float(x["cost_musd_yr"]) for x in rows if x["city"]==c and x["level"]=="N1" and x["wacc"]=="0.12" and x["tariff"]==t and (t!="-" or abs(float(x["gas_price"])-{"Abuja":2.98,"Cape Town":5.25,"Gqeberha":5.25}[c])<1e-9)][0]*1e4
crf=r*(1+r)**30/((1+r)**30-1); beta=lambda m:((1+r)**(m/12)-1)/(m/12*math.log(1+r))
C={"Advanced":(43,118,2.2+10.006),"Moderate":(55,136,2.6+11.016)}
ch={"Abuja":0.,"Nairobi":300/134.8225*1000,"Chuka":300/134.8225*1000,"Cape Town":None,"Gqeberha":None}     # USD/MW-month; ZA from table of tariffs
def hav(a,b):
    p,q=map(math.radians,(a[0],b[0])); h=math.sin((q-p)/2)**2+math.cos(p)*math.cos(q)*math.sin(math.radians(b[1]-a[1])/2)**2; return 2*6371.0088*math.asin(math.sqrt(h))
S={"Itu":(5.2016,7.9861),"Geregu":(7.5649,6.6847),"Lenya":(-.15,34.0978),"Duynefontein":(-33.675,18.433),"Thyspunt":(-34.192,24.715),"Bantamsklip":(-34.707,19.553)}
T={"Abuja":(9.0791,7.4679),"Lagos":(6.4871,3.494),"Nairobi":(-1.3229,36.8527),"Chuka":(-.3229,37.6546),"Cape Town":(-33.9801,18.4625),"Gqeberha":(-33.9386,25.5796)}
pub={(x["site"],x["city"],x["tariff"]):x for x in csv.DictReader(open(H/"r4_breakeven_pairs.csv"))}; worst=0
for (j,s,t),x in pub.items():
    c=loc("Abuja" if s=="Lagos" else s,t); m=ch["Abuja" if s=="Lagos" else s]; b=P*12*(m if m is not None else 20.30/18.3378*1000)
    for k,(mo,F,v) in C.items():
        K=(phi*(c-8760*P*v*INF-b-1e6*hav(S[j],T[s])*crf/300)/P/1000-F*INF)/(beta(mo)*crf)/INF
        d=K-float(x["be_"+k]); worst=max(worst,abs(d)); print(f"{j:13s}{s:10s}{t:8s}{k:9s}{K:8.0f} model {float(x['be_'+k]):8.0f}  diff {d:6.1f}")
print("largest difference USD/kW",round(worst,1))
