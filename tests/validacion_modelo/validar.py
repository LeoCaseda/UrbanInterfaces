import json,sys,csv,statistics as st
sys.path.insert(0, sys.argv[2]); from harness import *
import urban_interfaces.core.models.factor_model as fm
ROOT=sys.argv[1]; OUT=sys.argv[3]
proj=json.load(open(ROOT+"/projects/Vittori_Intensidad_20.json",encoding="utf-8"))
run20=json.load(open(sorted(__import__('glob').glob(ROOT+"/projects/Vittori_Intensidad_20 *.uirun.json"))[0],encoding="utf-8"))
h0=run20["history"][0]
order={"I:1-2-3":0,"I:1-2":1,"I:2-3":2}
h0=dict(h0); h0["intersections"]=sorted(h0["intersections"],key=lambda i:order[i["intersection_id"]])
RULES=filter_rules(proj["rules"])
p10=json.load(open(ROOT+"/projects/Vittori_Intensidad_10.json",encoding="utf-8")); RULES10=filter_rules(p10["rules"])
SEEDS=list(range(1,101)); T=100
HYP=[("Flujo1","F3","masa_critica",+1),("Flujo1","F3","diversidad",+1),("Flujo1","F3","entropia",+1),("Flujo1","F3","orden",-1),("Flujo1","F3","calidad",-1),
     ("Uso1","F1","masa_critica",+1),("Uso1","F1","diversidad",+1),("Uso1","F1","entropia",+1)]
for I in ("I:1-2","I:1-2-3","I:2-3"):
    HYP+= [(I,I,"orden",-1),(I,I,"calidad",-1),(I,I,"entropia",+1)]
def sgn(x): return 1 if x>0.1 else (-1 if x<-0.1 else 0)
def evaluate(rules=RULES, **kw):
    agree=[]; deltas={}
    for s in SEEDS:
        hist,_=run(h0,rules,s,T,**kw)
        ok=0
        for name,key,p,exp in HYP:
            d=st.mean(hist[t][key][p] for t in range(51,T+1))-hist[0][key][p]
            deltas.setdefault((name,p),[]).append(d)
            ok+= (sgn(d)==exp)
        agree.append(ok/len(HYP))
    return agree,deltas
BASE={k:dict(v) for k,v in [("beta",fm.REACTIVITY_BETA_MAP),("role",fm.ROLE_WEIGHT_MAP),("perm",fm.PERMEABILITY_WEIGHT_MAP)]}
def reset():
    fm.REACTIVITY_BETA_MAP.clear(); fm.REACTIVITY_BETA_MAP.update(BASE["beta"])
    fm.ROLE_WEIGHT_MAP.clear(); fm.ROLE_WEIGHT_MAP.update(BASE["role"])
    fm.PERMEABILITY_WEIGHT_MAP.clear(); fm.PERMEABILITY_WEIGHT_MAP.update(BASE["perm"])
# 1) validación base
agree,deltas=evaluate()
with open(OUT+"/vittori_hipotesis.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f,delimiter=";"); w.writerow(["elemento","propiedad","esperado","delta_medio","delta_min","delta_max","semillas_coinciden","semillas"])
    for name,key,p,exp in HYP:
        ds=deltas[(name,p)]; c=sum(sgn(d)==exp for d in ds)
        w.writerow([name,p,"+" if exp>0 else "-",round(st.mean(ds),3),round(min(ds),3),round(max(ds),3),c,len(ds)])
print("BASE coincidencia media", round(st.mean(agree),3), "min",round(min(agree),3))
# 2) sensibilidad OAT
variants=[("base",None,None)]
for t in ("sociales","fisicos","simbolicos"):
    for fac in (0.5,1.5): variants.append((f"beta_{t}_x{fac}","beta",(t,fac)))
for r in ("gestor","transmisor"):
    for fac in (0.5,1.5): variants.append((f"rol_{r}_x{fac}","role",(r,fac)))
variants.append(("roles_iguales","roles_eq",None))
for th in (0.05,0.2): variants.append((f"umbral_{th}","thr",th))
variants.append(("promedio_emisores","avg",None))
variants.append(("intensidad_10pct_Zarate","r10",None))
rows=[]
for name,kind,arg in variants:
    reset(); kw={}; rules=RULES; thr=None
    if kind=="beta":
        t,fac=arg
        for k in list(fm.REACTIVITY_BETA_MAP):
            if k.startswith(t[:-1]): fm.REACTIVITY_BETA_MAP[k]=BASE["beta"][k]*fac
    elif kind=="role":
        r,fac=arg; fm.ROLE_WEIGHT_MAP[r]=BASE["role"][r]*fac
    elif kind=="roles_eq":
        for k in fm.ROLE_WEIGHT_MAP: fm.ROLE_WEIGHT_MAP[k]=1.0
    elif kind=="thr": fm.TREND_THRESHOLD=arg
    elif kind=="avg": kw["average_external_by_emitters"]=True
    elif kind=="r10": rules=RULES10
    import urban_interfaces.simulation.simulation_engine as se
    se.TREND_THRESHOLD = arg if kind=="thr" else 0.1
    ag,dl=evaluate(rules,**kw)
    hits={(n,p):sum(sgn(d)==e for d in dl[(n,p)]) for n,k,p,e in HYP}
    rows.append([name,round(st.mean(ag),3),round(min(ag),3)]+[hits[(n,p)] for n,k,p,e in HYP])
    print(name, rows[-1][1], rows[-1][2])
reset()
with open(OUT+"/vittori_sensibilidad.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f,delimiter=";"); w.writerow(["variante","coincidencia_media","coincidencia_min"]+[f"{n}:{p}" for n,k,p,e in HYP]); w.writerows(rows)
