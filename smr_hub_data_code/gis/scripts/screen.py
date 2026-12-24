import json, math, csv
import geopandas as gpd
from shapely.geometry import Point
from pyproj import CRS
from pathlib import Path; G=Path(__file__).resolve().parent.parent; NE=str(G/"ne")+"/"
land=gpd.read_file(NE+'ne_10m_land.geojson').to_crs(4326)
lakes=gpd.read_file(NE+'ne_10m_lakes.geojson').to_crs(4326)
sites=[ # name,country,lat,lon
 ('Itu','NG',5.2016,7.9861),
 ('Geregu','NG',7.5649,6.6847),
 ('Lenya','KE',-0.15,34.097778),
 ('Duynefontein','ZA',-33.675,18.433),
 ('Thyspunt','ZA',-34.192,24.715),
 ('Bantamsklip','ZA',-34.707,19.553),
]
R=6371.0088
def hav(a,b,c,d):
    p1,p2=math.radians(a),math.radians(c); dp=p2-p1; dl=math.radians(d-b)
    h=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(h))
out={}
for n,cc,la,lo in sites:
    aeqd=CRS.from_proj4(f'+proj=aeqd +lat_0={la} +lon_0={lo} +datum=WGS84 +units=m')
    pt=gpd.GeoSeries([Point(lo,la)],crs=4326).to_crs(aeqd)
    bbox=(lo-0.5,la-0.5,lo+0.5,la+0.5)
    L=land.cx[bbox[0]:bbox[2],bbox[1]:bbox[3]].to_crs(aeqd)
    K=lakes.cx[bbox[0]:bbox[2],bbox[1]:bbox[3]].to_crs(aeqd)
    lu=L.union_all() if len(L) else None
    ku=K.union_all() if len(K) else None
    res={}
    for r in (0.4,3.2,16.0):
        c=pt.buffer(r*1000,resolution=128).iloc[0]
        a=c.area
        la_=c.intersection(lu).area if lu is not None else 0
        if ku is not None: la_-=c.intersection(lu).intersection(ku).area
        res[r]=(a/1e6, la_/1e6, la_/a)
    out[n]=res
    print(n, {k:(round(v[0],2),round(v[1],2),round(v[2],3)) for k,v in res.items()})
json.dump({k:{str(r):v for r,v in d.items()} for k,d in out.items()},open(str(G/'scripts/landfrac.json'),'w'),indent=1)
# distances to reference PA points
pa={'Duynefontein':[('Koeberg Nature Reserve (centroid, Wikipedia)',-33.647194,18.428694)],
    'Bantamsklip':[('Dyer Island Provincial NR (Ramsar 2384 coords)',-(34+41/60+5/3600),19+24/60+59/3600),('Pearly Beach village (Wikipedia)',-34.665,19.501)],
    'Lenya':[('Lake Kanyaboli (Wikipedia coords)',0.059,34.16),('Lake Kanyaboli NR (internationalparks coords)',0.083,34.15)],
    'Thyspunt':[('Oyster Bay village (Wikipedia)',-34.16944,24.65417),('St Francis Bay town (Wikipedia)',-34.162,24.830)],
    'Geregu':[('Ajaokuta town (Wikipedia coords)',7.55611,6.655),('Lokoja (Wikipedia coords)',7.80194,6.74417)],
    'Itu':[('Itu NPP (Wikipedia coords)',5.205,7.97)]}
S={n:(la,lo) for n,cc,la,lo in sites}
for k,v in pa.items():
    for nm,a,b in v: print('PA/ref',k,nm,round(hav(S[k][0],S[k][1],a,b),2),'km')
# site-city
cities=list(csv.DictReader(open(str(G.parent/'model_inputs/sites.csv'))))
with open(str(G/'site_city_distance.csv'),'w',newline='') as f:
    w=csv.writer(f); w.writerow(['site','country','city','city_cc','km','tag'])
    for n,cc,la,lo in sites:
        for c in cities:
            w.writerow([n,cc,c['city'],c['cc'],round(hav(la,lo,float(c['lat']),float(c['lon'])),1),'DERIVED (haversine, R=6371.0088 km)'])
