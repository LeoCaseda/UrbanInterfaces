import json,sys,glob,statistics as st,csv
sys.path.insert(0, sys.argv[2]); from harness import *
ROOT=sys.argv[1]; OUT=sys.argv[3]
h0=json.load(open(sorted(glob.glob(ROOT+"/projects/Vittori_Intensidad_20 *.uirun.json"))[0],encoding="utf-8"))["history"][0]
o={"I:1-2-3":0,"I:1-2":1,"I:2-3":2}; h0=dict(h0); h0["intersections"]=sorted(h0["intersections"],key=lambda i:o[i["intersection_id"]])
for n in ("20","10"):
    R=filter_rules(json.load(open(ROOT+f"/projects/Vittori_Intensidad_{n}.json",encoding="utf-8"))["rules"])
    runs=[run(h0,R,s,100)[0] for s in range(1,101)]
    with open(f"{OUT}/series_{n}.csv","w",newline="") as f:
        w=csv.writer(f,delimiter=";"); w.writerow(["elemento","propiedad","tick","media","p10","p90"])
        for e in runs[0][0]:
            for p in list(PROPS)+["nia"]:
                for t in range(101):
                    vals=[(sum(r[t][e].values())/5 if p=="nia" else r[t][e][p]) for r in runs]
                    vs=sorted(vals); w.writerow([e,p,t,round(st.mean(vals),5),round(vs[9],5),round(vs[90],5)])
print("ok")
