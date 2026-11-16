#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO-01: verifica IntersectionService contra 5 áreas analíticas de 2.500 u².

Se ejecuta en la raíz del repositorio, sin abrir Qt ni copiar el servicio:
    python tests/validacion_geometrica/validar_geo_01.py

El adaptador solo representa las coordenadas del JSON mediante los métodos
que consume _item_to_shapely (isVisible, path, mapToScene, toFillPolygon).
Las intersecciones y la exclusividad las calcula el servicio real.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib
import inspect
import json
import math
from pathlib import Path
import sys
import traceback
from typing import Any

EXPECTED = {
    (1, 2): 2500.0,
    (3, 4): 2500.0,
    (5, 6): 2500.0,
    (7, 8): 2500.0,
    (9, 10): 2500.0,
}
EPS = 1e-6  # tolerancia absoluta (unidades cuadradas)


class _Point:
    def __init__(self, x: float, y: float):
        self._x, self._y = float(x), float(y)

    def x(self):
        return self._x

    def y(self):
        return self._y


class _Polygon(list):
    def size(self):
        return len(self)


class _JsonShapeAdapter:
    """Adaptación mínima de polígonos guardados al protocolo de la API Qt.

    No reproduce QGraphicsScene ni el editor. Solo ofrece los puntos en
    coordenadas de escena que usa IntersectionService para sus operaciones.
    Se prohíben transformaciones no contempladas para evitar falsos OK.
    """

    def __init__(self, record: dict[str, Any]):
        if record.get("type") != "EditablePathItem":
            raise ValueError(f"Tipo de item no admitido: {record.get('type')!r}")
        if not record.get("closed", False):
            raise ValueError(f"Factor {record.get('id')}: polígono no cerrado")
        if record.get("shape_type") != "Polyline":
            raise ValueError(f"Factor {record.get('id')}: esta prueba admite Polyline, no {record.get('shape_type')}")
        for name in ("rotation", "scale", "transform", "freehand"):
            if record.get(name) not in (None, [], {}, 0, 1, 0.0, 1.0):
                raise ValueError(f"Factor {record.get('id')}: transformación '{name}' no soportada")
        raw_points = record.get("points", [])
        if len(raw_points) < 3:
            raise ValueError("Los polígonos deben contener >=3 vértices")
        pos = record.get("item_pos", (0.0, 0.0))
        if len(pos) != 2:
            raise ValueError("item_pos inválido")
        dx, dy = float(pos[0]), float(pos[1])
        self._points = _Polygon(_Point(float(pt[0]) + dx, float(pt[1]) + dy)
                                for pt in raw_points)
        self._id = int(record["id"])
        for pt in self._points:
            if not (math.isfinite(pt.x()) and math.isfinite(pt.y())):
                raise ValueError(f"Factor {self._id}: coordenada no finita")

    def get_id(self) -> int:
        return self._id

    def isVisible(self) -> bool:
        return True

    def path(self):
        return self

    def mapToScene(self, path):
        if path is not self:
            raise ValueError("Se recibió una geometría ajena al factor")
        return self

    def toFillPolygon(self):
        return self._points


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _imports_from_current_project(root: Path):
    """Carga el servicio REAL desde la estructura modular vigente del proyecto.

    La distribución reciente mantiene el servicio en application/services,
    FactorModel en core/models y FactorRegistry en core/registries. Se admite
    además el diseño anterior core/ para compatibilidad con otros commits.
    """
    root = root.resolve()

    # Carpeta `urban_interfaces` en la raíz y variantes de proyecto extraído.
    package_bases = (root / "urban_interfaces", root / "urban_interfaces" / "urban_interfaces", root)
    modern_paths = (
        "application/services/intersection_service.py",
        "core/registries/factor_registry.py",
        "core/models/factor_model.py",
    )
    legacy_paths = (
        "core/intersection_service.py",
        "core/factor_registry.py",
        "core/factor_model.py",
    )

    candidates = []
    for base in package_bases:
        if all((base / p).is_file() for p in modern_paths):
            candidates.append((base, "moderna", (
                "urban_interfaces.application.services.intersection_service",
                "urban_interfaces.core.registries.factor_registry",
                "urban_interfaces.core.models.factor_model",
            ), base.parent))
        if all((base / p).is_file() for p in legacy_paths):
            candidates.append((base, "anterior", (
                "core.intersection_service",
                "core.factor_registry",
                "core.factor_model",
            ), base))

    if not candidates:
        raise FileNotFoundError(
            "No se encontró el servicio de intersecciones. En la versión vigente se espera "
            "urban_interfaces/application/services/intersection_service.py, "
            "urban_interfaces/core/registries/factor_registry.py y "
            "urban_interfaces/core/models/factor_model.py. "
            f"Raíz examinada: {root}. Comprobá que --repo-root señale la carpeta del proyecto."
        )

    base, layout, imports, python_root = candidates[0]
    if str(python_root) not in sys.path:
        sys.path.insert(0, str(python_root))
    importlib.invalidate_caches()
    try:
        isvc = importlib.import_module(imports[0])
        freg = importlib.import_module(imports[1])
        fmodel = importlib.import_module(imports[2])
    except Exception as exc:
        raise RuntimeError(
            "Se encontraron los archivos de la estructura " + layout +
            f" ({base}), pero falló la importación real: {type(exc).__name__}: {exc}. "
            "Ejecutá con el mismo entorno Python y las mismas dependencias que la aplicación."
        ) from exc

    # Protección contra importaciones de copias antiguas presentes en PYTHONPATH.
    imported = Path(inspect.getfile(isvc.IntersectionService)).resolve()
    expected_service = (base / (
        "application/services/intersection_service.py" if layout == "moderna" else
        "core/intersection_service.py"
    )).resolve()
    if imported != expected_service:
        raise RuntimeError(
            f"Se importó un servicio distinto al seleccionado: {imported}. "
            f"Se esperaba {expected_service}. Revisá PYTHONPATH y el entorno."
        )
    return isvc.IntersectionService, freg.FactorRegistry, fmodel.FactorModel

def _compute(root: Path, project: Path) -> dict[str, Any]:
    data = json.loads(project.read_text(encoding="utf-8"))
    items = data.get("items", [])
    factors = data.get("factors", [])
    if len(items) != 10 or len(factors) != 10:
        raise ValueError(f"El fixture GEO-01 requiere 10 items y 10 factores; hay {len(items)} / {len(factors)}")
    item_ids = [int(x["id"]) for x in items]
    factor_ids = [int(x["factor_id"]) for x in factors]
    if sorted(item_ids) != list(range(1, 11)) or sorted(factor_ids) != list(range(1, 11)):
        raise ValueError("Se requieren IDs exactamente del 1 al 10 en items y factors")

    IntersectionService, FactorRegistry, FactorModel = _imports_from_current_project(root)
    registry = FactorRegistry()
    for factor in factors:
        # Dejar en el registry los metadatos originales del proyecto.
        model = FactorModel(
            factor_id=int(factor["factor_id"]),
            tipo_factor=factor.get("tipo_factor", "Fisicos"),
            componente=factor.get("componente", ""),
            nombre=factor.get("nombre", ""),
            tipo_rol=factor.get("tipo_rol", "Transmisor"),
            permeabilidad=factor.get("permeabilidad", "Abierto"),
            valoracion_social=factor.get("valoracion_social", "Media"),
            props=factor.get("props"),
            prev_props=factor.get("prev_props"),
            coef_crecimiento=float(factor.get("coef_crecimiento", 1.0)),
            coef_mantenimiento=float(factor.get("coef_mantenimiento", 1.0)),
        )
        registry.add(model)

    shapes = [_JsonShapeAdapter(item) for item in items]
    # Esta es la misma API que invoca DrawingView; sin reemplazar el algoritmo.
    service = IntersectionService(max_order=9, min_area=1.0, min_component_area=1.0)
    intersections = service.compute_exclusive_intersections(shapes, registry)
    observed = {}
    actual = []
    for result in intersections:
        model = result.model
        ids = tuple(sorted(int(fid) for fid in model.parent_ids))
        row = {
            "id": str(model.intersection_id),
            "factor_ids": list(ids),
            "orden": int(result.order),
            "exclusiva": bool(model.exclusive),
            "area": float(model.area),
        }
        row["estado"] = "OK" if (
            ids in EXPECTED
            and row["id"] == "I:" + "-".join(map(str, ids))
            and row["orden"] == 2
            and row["exclusiva"] is True
            and math.isclose(row["area"], EXPECTED[ids], abs_tol=EPS, rel_tol=0.0)
        ) else "FALLO"
        actual.append(row)
        observed.setdefault(ids, []).append(row)

    missing = sorted([list(k) for k in EXPECTED if k not in observed])
    duplicates = sorted([list(k) for k, vals in observed.items() if len(vals) > 1])
    extras = sorted([list(k) for k in observed if k not in EXPECTED])
    passing = (len(intersections) == 5 and not missing and not extras and not duplicates
               and all(x["estado"] == "OK" for x in actual))
    codepath = Path(inspect.getfile(IntersectionService)).resolve()
    actual.sort(key=lambda r: r["factor_ids"])
    return {
        "caso": "GEO-01",
        "resultado": "APROBADO" if passing else "NO_APROBADO",
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "proyecto": str(project),
        "sha256_proyecto": _sha256(project),
        "servicio_real": str(codepath),
        "sha256_servicio": _sha256(codepath),
        "metodo": "IntersectionService.compute_exclusive_intersections",
        "alcance": "Adaptador headless de polígonos del JSON; no evalúa representación Qt ni editor",
        "tolerancia_area": EPS,
        "factores": len(items),
        "esperadas": [
            {"factor_ids": list(ids), "id": "I:" + "-".join(map(str, ids)), "orden": 2,
             "exclusiva": True, "area": area} for ids, area in EXPECTED.items()
        ],
        "obtenidas": actual,
        "ausentes": missing,
        "duplicadas": duplicates,
        "inesperadas": extras,
        "cantidad_obtenida": len(intersections),
        "area_total_obtenida": sum(row["area"] for row in actual),
        "area_total_esperada": 12500.0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="GEO-01: ejecuta el servicio geométrico real sobre 10 factores")
    default_root = Path(__file__).resolve().parents[2]
    ap.add_argument("--repo-root", type=Path, default=default_root, help="Raíz del proyecto donde está urban_interfaces/")
    ap.add_argument("--proyecto", type=Path, default=Path("tests/fixtures/GEO-01_Fixture_10_factores_5_pares.json"))
    ap.add_argument("--salida", type=Path, default=Path("tests/validacion_geometrica/resultados/GEO-01_resultado.json"))
    args = ap.parse_args()
    root = args.repo_root.expanduser().resolve()
    project = args.proyecto if args.proyecto.is_absolute() else root / args.proyecto
    output = args.salida if args.salida.is_absolute() else root / args.salida
    try:
        report = _compute(root, project)
    except Exception as exc:
        report = {
            "caso": "GEO-01", "resultado": "ERROR_DE_EJECUCION",
            "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "proyecto": str(project), "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(limit=8),
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== GEO-01 · VERIFICACIÓN DEL SERVICIO DE INTERSECCIONES ===")
    if report["resultado"] == "ERROR_DE_EJECUCION":
        print("ERROR:", report["error"])
        print("Revisá el registro:", output)
        return 2
    print("Servicio:", report["servicio_real"])
    print("SHA-256 servicio:", report["sha256_servicio"])
    print("Factores:", report["factores"], "| Interfases:", report["cantidad_obtenida"])
    print(f"{'Interfase':<14} {'Orden':<7} {'Área (u²)':<15} Estado")
    for r in report["obtenidas"]:
        print(f"{r['id']:<14} {r['orden']:<7} {r['area']:<15.6f} {r['estado']}")
    print("Área total:", f"{report['area_total_obtenida']:.6f}", "(esperada: 12500.000000)")
    print("RESULTADO GEO-01:", report["resultado"])
    print("Archivo de evidencia:", output)
    return 0 if report["resultado"] == "APROBADO" else 1


if __name__ == "__main__":
    raise SystemExit(main())
