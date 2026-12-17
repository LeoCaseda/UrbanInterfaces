import json, sys, glob, copy
ROOT = sys.argv[1]
sys.path.insert(0, ROOT)
from urban_interfaces.simulation.simulation_engine import SimulationEngine
from urban_interfaces.core.registries.factor_registry import FactorRegistry
from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
from urban_interfaces.core.models.factor_model import FactorModel
from urban_interfaces.core.models.intersection_model import IntersectionModel
PROPS=("masa_critica","orden","calidad","entropia","diversidad")

def filter_rules(raw):
    out={}
    for comb, filas in raw.get("reglas",{}).items():
        fv={}
        for r, cols in filas.items():
            cv={}
            for c, cell in cols.items():
                if not isinstance(cell, dict) or cell.get("type")=="autoreforzante": continue
                if cell.get("type") in ("rules_v2","rules") and cell.get("data"):
                    cv[c]=cell
            if cv: fv[r]=cv
        if fv: out[comb]=fv
    return out

def build(run0, rules, seed, **kw):
    fr=FactorRegistry(); models={}
    for f in run0["factors"]:
        p={k:float(f["properties"][k]) for k in PROPS}
        m=FactorModel(factor_id=int(f["factor_id"]), tipo_factor=f["tipo_factor"], componente=f["componente"],
            nombre=f["nombre"], tipo_rol=f["tipo_rol"], permeabilidad=f["permeabilidad"],
            valoracion_social=f.get("valoracion_social","Media"), props=p, prev_props=dict(p),
            coef_crecimiento=float(f["coef_crecimiento"]), coef_mantenimiento=float(f["coef_mantenimiento"]),
            init_trends=list(f["init_trends"]), trends=list(f["trends"]))
        fr.add(m); models[m.factor_id]=m
    ir=IntersectionRegistry()
    for it in run0["intersections"]:
        ir.upsert(IntersectionModel.build([models[i] for i in it["parent_ids"]], exclusive=it["exclusive"], order=it["order"], area=it["area"]))
    eng=SimulationEngine(fr, ir, rules, seed=seed, **kw)
    return eng, fr, ir

def state(fr, ir):
    s={}
    for m in fr.all(): s[f"F{m.factor_id}"]={k:float(m.props[k]) for k in PROPS}
    for m in ir.all(): s["I:"+"-".join(map(str,m.key.parent_ids))]={k:float(m.props[k]) for k in PROPS}
    return s

def run(run0, rules, seed, ticks, **kw):
    eng, fr, ir = build(run0, rules, seed, **kw)
    hist=[state(fr,ir)]
    for _ in range(ticks):
        assert eng.run_step_internal_only() is True
        hist.append(state(fr,ir))
    return hist, eng.get_diagnostics()
