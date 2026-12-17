#!/usr/bin/env python3
"""PF-04: tiempo de calculo de interfases segun la cantidad de factores.

Usa IntersectionService de produccion sobre escenarios sinteticos reproducibles
(semilla fija). No abre ventanas ni modifica proyectos.

Ejecutar desde la raiz del proyecto:
    python tests/rendimiento/PF-04/medir_interfases.py
Salida: tests/rendimiento/PF-04/resultados/PF-04_resultado.json y .csv
"""
from __future__ import annotations
import csv, json, math, os, platform, random, statistics, sys, time
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QGuiApplication, QPainterPath, QPolygonF
import shapely
from urban_interfaces.application.services.intersection_service import IntersectionService
from urban_interfaces.core.registries.factor_registry import FactorRegistry
from urban_interfaces.core.models.factor_model import FactorModel

N_VALUES = [2, 5, 10, 15, 20, 30, 40, 50]
REPETICIONES = 5
CANVAS = 2000.0
SEMILLA = 20261213


class ItemSintetico:
    """Figura minima con la interfaz que IntersectionService utiliza."""
    def __init__(self, fid, pts):
        self._fid = fid
        p = QPainterPath()
        p.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
        p.closeSubpath()
        self._path = p
        self._pts = list(pts)
    def get_id(self): return self._fid
    def boundary_segments_scene(self):
        # Valores de borde alternados para incluir la derivacion de bordes heredados.
        n = len(self._pts)
        return [{"a": self._pts[i], "b": self._pts[(i + 1) % n], "base_segment_index": i,
                 "visual_segment_index": i, "edge_value": float((i % 3) - 1)} for i in range(n)]
    def path(self): return self._path
    def mapToScene(self, path): return path


def poligono(rng, cx, cy, r, lados=10):
    pts = []
    for k in range(lados):
        a = 2 * math.pi * k / lados
        rr = r * rng.uniform(0.75, 1.25)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def escenario(n, modo, rng):
    """densidad: factores distribuidos en todo el lienzo (superposicion moderada).
    corredor: factores concentrados en una franja (superposicion alta, como un corredor urbano)."""
    items, fr = [], FactorRegistry()
    for fid in range(1, n + 1):
        if modo == "densidad":
            cx, cy, r = rng.uniform(200, 1800), rng.uniform(200, 1800), rng.uniform(150, 300)
        else:
            cx, cy, r = rng.uniform(700, 1300), rng.uniform(150, 1850), rng.uniform(150, 260)
        items.append(ItemSintetico(fid, poligono(rng, cx, cy, r)))
        fr.add(FactorModel(factor_id=fid, componente="1 - TRAZADO", tipo_factor="Fisicos",
                           props={k: 4.0 for k in ("masa_critica","orden","calidad","entropia","diversidad")},
                           prev_props={k: 4.0 for k in ("masa_critica","orden","calidad","entropia","diversidad")},
                           trends=[0]*5))
    return items, fr


def main():
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    svc = IntersectionService()
    filas = []
    for modo in ("densidad", "corredor"):
        for n in N_VALUES:
            rng = random.Random(f"{SEMILLA}-{modo}-{n}")
            items, fr = escenario(n, modo, rng)
            tiempos, res = [], None
            svc.compute_exclusive_intersections(items, fr)  # calentamiento
            for _ in range(REPETICIONES):
                t0 = time.perf_counter()
                res = svc.compute_exclusive_intersections(items, fr)
                tiempos.append(time.perf_counter() - t0)
            ordenes = [r.order for r in res]
            filas.append({
                "modo": modo, "factores": n, "interfases": len(res),
                "orden_maximo": max(ordenes) if ordenes else 0,
                "tiempo_mediana_ms": round(statistics.median(tiempos) * 1000, 2),
                "tiempo_min_ms": round(min(tiempos) * 1000, 2),
                "tiempo_max_ms": round(max(tiempos) * 1000, 2),
            })
            f = filas[-1]
            print(f"{modo:9} n={n:3}  interfases={f['interfases']:4}  orden_max={f['orden_maximo']}  "
                  f"mediana={f['tiempo_mediana_ms']:9.2f} ms", flush=True)
    out = HERE / "resultados"; out.mkdir(exist_ok=True)
    meta = {"caso": "PF-04", "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "python": platform.python_version(), "shapely": shapely.__version__,
            "sistema": platform.platform(), "procesador": platform.processor(),
            "repeticiones": REPETICIONES, "semilla": SEMILLA,
            "parametros_servicio": {"max_order": svc.max_order, "min_area": svc.min_area},
            "resultados": filas}
    (out / "PF-04_resultado.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out / "PF-04_resultado.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]), delimiter=";"); w.writeheader(); w.writerows(filas)
    print("Resultado guardado en", out)


if __name__ == "__main__":
    main()
