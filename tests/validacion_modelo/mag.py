import json,sys,statistics as st,glob
sys.path.insert(0, sys.argv[2]); from harness import *
import urban_interfaces.core.models.factor_model as fm, urban_interfaces.simulation.simulation_engine as se
ROOT=sys.argv[1]
proj=json.load(open(ROOT+"/projects/Vittori_Intensidad_20.json",encoding="utf-8")); R=filter_rules(proj["rules"])
R10=filter_rules(json.load(open(ROOT+"/projects/Vittori_Intensidad_10.json",encoding="utf-8"))["rules"])
h0=json.load(open(sorted(glob.glob(ROOT+"/projects/Vittori_Intensidad_20 *.uirun.json"))[0],encoding="utf-8"))["history"][0]
o={"I:1-2-3":0,"I:1-2":1,"I:2-3":2}; h0=dict(h0); h0["intersections"]=sorted(h0["intersections"],key=lambda i:o[i["intersection_id"]])
B={k:dict(getattr(fm,k)) for k in ("REACTIVITY_BETA_MAP","ROLE_WEIGHT_MAP","PERMEABILITY_WEIGHT_MAP")}
def reset():
    for k,v in B.items(): getattr(fm,k).clear(); getattr(fm,k).update(v)
    se.TREND_THRESHOLD=0.1
def summary(rules=R,**kw):
    acc={}; cl=[]
    for s in range(1,101):
        hist,dg=run(h0,rules,s,100,**kw); cl.append(dg.get("clamp_events_total",0))
        for e,v in hist[-1].items(): acc.setdefault(e,[]).append(sum(v.values())/5)
    return {e:round(st.mean(v),3) for e,v in acc.items()}, round(st.mean(cl),1)
V=[("base",lambda:None,{}),("beta_sociales_x0.5",lambda:[fm.REACTIVITY_BETA_MAP.__setitem__(k,0.4) for k in ("social","sociales")],{}),
   ("beta_todos_x0",lambda:[fm.REACTIVITY_BETA_MAP.__setitem__(k,0.0) for k in list(fm.REACTIVITY_BETA_MAP)],{}),
   ("roles_iguales",lambda:[fm.ROLE_WEIGHT_MAP.__setitem__(k,1.0) for k in list(fm.ROLE_WEIGHT_MAP)],{}),
   ("gestor_x1.5",lambda:fm.ROLE_WEIGHT_MAP.__setitem__("gestor",4.5),{}),
   ("umbral_0.2",lambda:setattr(se,"TREND_THRESHOLD",0.2),{}),
   ("promedio",lambda:None,{"average_external_by_emitters":True}),("int10",lambda:None,"R10")]
for n,f,kw in V:
    reset(); f(); rules=R
    if kw=="R10": rules=R10; kw={}
    m,c=summary(rules,**kw); print(n,"clamps",c,m)
