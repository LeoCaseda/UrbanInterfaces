import json,glob,sys
sys.path.insert(0, sys.argv[2]); from harness import *
for f in sorted(glob.glob(sys.argv[1]+"/projects/Vittori_Intensidad_*.uirun.json")):
    d=json.load(open(f,encoding="utf-8")); h=d["history"]; seed=d["metadata"]["engine_config"]["seed"]
    rules=filter_rules(d["metadata"]["rules_snapshot"])
    hist,_=run(h[0], rules, seed, len(h)-1)
    mx=0
    for t,snap in enumerate(h):
        for e in snap["factors"]:
            for k in PROPS: mx=max(mx,abs(e["properties"][k]-hist[t][f"F{e['factor_id']}"][k]))
        for e in snap["intersections"]:
            for k in PROPS: mx=max(mx,abs(e["properties"][k]-hist[t][e["intersection_id"]][k]))
    print(f.split("/")[-1], "ticks",len(h)-1,"max_abs_diff",mx)
