import json,sys,glob
sys.path.insert(0, sys.argv[2]); from harness import *
ROOT=sys.argv[1]
R=filter_rules(json.load(open(ROOT+"/projects/Vittori_Intensidad_20.json",encoding="utf-8"))["rules"])
h0=json.load(open(sorted(glob.glob(ROOT+"/projects/Vittori_Intensidad_20 *.uirun.json"))[0],encoding="utf-8"))["history"][0]
o={"I:1-2-3":0,"I:1-2":1,"I:2-3":2}; h0=dict(h0); h0["intersections"]=sorted(h0["intersections"],key=lambda i:o[i["intersection_id"]])
a,_=run(h0,R,7,100); b,_=run(h0,R,7,100,average_external_by_emitters=True)
mx=max(abs(a[t][e][p]-b[t][e][p]) for t in range(101) for e in a[t] for p in PROPS); print("max diff suma vs promedio",mx)
# cuantos impactos externos activos
eng,fr,ir=build(h0,R,7); n=0;tot=0
for t in range(100):
    eng.run_step_internal_only()
    ps={m.factor_id:m for m in fr.all()}
    for i in ir.all():
        par=[ps[x] for x in i.key.parent_ids]
        for s in par:
            for d in par:
                if s is d: continue
                dl,act=eng._calculate_directional_impact_detail(s,d); tot+=1; n+=bool(act)
print("pares direccionales con impacto activo",n,"de",tot)
