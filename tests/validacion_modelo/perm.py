import json,glob,sys,itertools
sys.path.insert(0, sys.argv[2]); from harness import *
for f in sorted(glob.glob(sys.argv[1]+"/projects/Vittori_Intensidad_*.uirun.json")):
  d=json.load(open(f,encoding="utf-8")); h=d["history"]; seed=d["metadata"]["engine_config"]["seed"]
  rules=filter_rules(d["metadata"]["rules_snapshot"])
  res=[]
  for perm in itertools.permutations(h[0]["intersections"]):
    r0=dict(h[0]); r0["intersections"]=list(perm)
    hist,_=run(r0, rules, seed, len(h)-1)
    mx=max(abs(e["properties"][k]-hist[t][e.get("intersection_id") or f"F{e['factor_id']}"][k]) for t,s in enumerate(h) for e in s["factors"]+s["intersections"] for k in PROPS)
    res.append(([i["intersection_id"] for i in perm],mx))
  print(f.split("/")[-1].split("·")[1], [r for r in res if r[1]<1e-9])
