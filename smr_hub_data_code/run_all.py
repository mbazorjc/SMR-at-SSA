"""Rebuilds every result of the paper and checks it. Usage: python3 run_all.py [--full]
Default (about 5 min): everything except the 216 hourly programmes, whose saved output is used. --full also re-solves them (about 12 min more)."""
import hashlib, shutil, subprocess, sys, tempfile
from pathlib import Path
H=Path(__file__).resolve().parent; M=H/"model_v4"; R=M/"results"
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
T=[l.split("  ",1) for l in (H/"SHA256SUMS.txt").read_text().splitlines()]; bad=[n for h,n in T if sha(H/n)!=h]; print("files as released:",len(T)-len(bad),"of",len(T),bad or "")
keep=Path(tempfile.mkdtemp())/"released"; shutil.copytree(R,keep)
S=(["node_costs_v4.py"] if "--full" in sys.argv else [])+["reactor_analysis_v4.py","extra_v4.py","siting_v4.py","revision_r1.py","lenya_stress_r1.py","verify_v4.py","make_tables_r1.py","make_workbook_r1.py"]
for s in S:
    print("running",s,flush=True); r=subprocess.run([sys.executable,"-W","ignore",str(M/s)],capture_output=True,text=True)
    if r.returncode: print(r.stderr[-1500:]); sys.exit(1)
    if s=="verify_v4.py": print("  ",r.stdout.strip().splitlines()[-1])
import pandas as pd, numpy as np
ok=0; dif=[]
for f in sorted(keep.glob("r[14]_*.csv"))+[keep/"node_costs_v4.csv"]:
    a,b=pd.read_csv(f),pd.read_csv(R/f.name)
    try: pd.testing.assert_frame_equal(a,b,rtol=1e-6,atol=1e-6); ok+=1
    except AssertionError: dif.append(f.name)
print("result tables reproduced:",ok,"different:",dif or "none")
r=subprocess.run([sys.executable,str(M/"check_paper_numbers.py")],capture_output=True,text=True); print("paper:",(r.stdout+r.stderr).strip())
sys.exit(bool(dif) or r.returncode)
