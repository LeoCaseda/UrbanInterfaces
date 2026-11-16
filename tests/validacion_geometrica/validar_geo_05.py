#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GEO-05: valida una geometría Freehand cerrada y suavizada superpuesta con
una figura Polyline, usando dos variantes guardadas desde DrawingFrame.

El script NO dibuja ni modifica JSON. Carga dos estados reales exportados por
la aplicación, reconstruye la geometría visual Freehand (Chaikin) y ejecuta
el IntersectionService real del repositorio.

Ejecución desde la raíz:
  python tests/validacion_geometrica/validar_geo_05.py

Dependencia del kit:
  tests/validacion_geometrica/validar_geo_01.py
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback
from typing import Any

from shapely.geometry import Polygon

try:
    from validar_geo_01 import _imports_from_current_project
except Exception as exc:
    raise RuntimeError(
        "No se pudo importar _imports_from_current_project desde "
        "tests/validacion_geometrica/validar_geo_01.py. "
        "Conservá el validador GEO-01 corregido junto a este archivo."
    ) from exc


EPS = 1e-6
MIN_AREA = 1.0


class _Point:
    def __init__(self, x: float, y: float):
        self._x = float(x)
        self._y = float(y)

    def x(self):
        return self._x

    def y(self):
        return self._y


class _PolygonPoints(list):
    def size(self):
        return len(self)


def _chaikin_closed(points: list[tuple[float, float]], iterations: int):
    """Replica smooth_chaikin(..., closed=True) de EditablePathItem."""
    pts = [(float(x), float(y)) for x, y in points]
    for _ in range(iterations):
        out = []
        n = len(pts)
        for i in range(n):
            px, py = pts[i]
            qx, qy = pts[(i + 1) % n]
            out.append((0.75 * px + 0.25 * qx, 0.75 * py + 0.25 * qy))
            out.append((0.25 * px + 0.75 * qx, 0.25 * py + 0.75 * qy))
        pts = out
    return pts


class _JsonShapeAdapter:
    """Adaptador del JSON al protocolo Qt consumido por IntersectionService."""

    def __init__(self, record: dict[str, Any]):
        if record.get("type") != "EditablePathItem":
            raise ValueError(f"Item {record.get('id')}: tipo no admitido.")
        if record.get("closed") is not True:
            raise ValueError(f"Item {record.get('id')}: la figura no está cerrada.")

        shape_type = record.get("shape_type")
        if shape_type not in ("Freehand", "Polyline"):
            raise ValueError(
                f"Item {record.get('id')}: se esperaba Freehand o Polyline; "
                f"se recibió {shape_type!r}."
            )

        for name in ("rotation", "scale", "transform"):
            value = record.get(name)
            if value not in (None, [], {}, 0, 1, 0.0, 1.0):
                raise ValueError(
                    f"Item {record.get('id')}: transformación '{name}' no contemplada."
                )

        raw_points = record.get("points", [])
        if not isinstance(raw_points, list) or len(raw_points) < 3:
            raise ValueError(f"Item {record.get('id')}: se requieren al menos 3 puntos.")

        base_points = [(float(p[0]), float(p[1])) for p in raw_points]
        if not all(math.isfinite(v) for p in base_points for v in p):
            raise ValueError(f"Item {record.get('id')}: hay coordenadas no finitas.")

        self.shape_type = shape_type
        self.settings = None
        if shape_type == "Freehand":
            fh = record.get("freehand")
            if not isinstance(fh, dict):
                raise ValueError("La figura Freehand no contiene metadatos 'freehand'.")

            min_step = float(fh.get("min_step", float("nan")))
            rdp_eps = float(fh.get("rdp_eps", float("nan")))
            chaikin = int(fh.get("chaikin", -1))

            if not math.isfinite(min_step) or min_step <= 0:
                raise ValueError("Freehand: min_step ausente o inválido.")
            if not math.isfinite(rdp_eps) or rdp_eps <= 0:
                raise ValueError("Freehand: rdp_eps ausente o inválido.")
            if chaikin not in (1, 2, 3):
                raise ValueError(
                    f"Freehand: para GEO-05 se requiere suavizado Chaikin 1, 2 o 3; "
                    f"se recibió {chaikin}."
                )

            original = fh.get("raw_original_points", [])
            working = fh.get("raw_working_points", [])
            if len(original) < 3 or len(working) < 3:
                raise ValueError(
                    "Freehand: faltan puntos del trazo original o de trabajo."
                )

            source_indices = fh.get("base_source_indices", [])
            if source_indices and len(source_indices) != len(base_points):
                raise ValueError(
                    "Freehand: base_source_indices no coincide con la cantidad "
                    "de puntos base persistidos."
                )

            self.settings = {
                "min_step": min_step,
                "rdp_eps": rdp_eps,
                "chaikin": chaikin,
                "raw_original_points": len(original),
                "raw_working_points": len(working),
                "base_points": len(base_points),
                "visual_points": len(_chaikin_closed(base_points, chaikin)),
            }
            visual_points = _chaikin_closed(base_points, chaikin)
        else:
            visual_points = base_points

        pos = record.get("item_pos", [0.0, 0.0])
        if not isinstance(pos, (list, tuple)) or len(pos) != 2:
            raise ValueError(f"Item {record.get('id')}: item_pos inválido.")
        dx, dy = float(pos[0]), float(pos[1])

        self._points = _PolygonPoints(
            _Point(x + dx, y + dy) for x, y in visual_points
        )
        self._id = int(record["id"])

    def get_id(self) -> int:
        return self._id

    def isVisible(self) -> bool:
        return True

    def path(self):
        return self

    def mapToScene(self, path):
        if path is not self:
            raise ValueError("Se recibió una geometría ajena al factor.")
        return self

    def toFillPolygon(self):
        return self._points


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _polygon_from_adapter(adapter: _JsonShapeAdapter):
    coords = [(p.x(), p.y()) for p in adapter.toFillPolygon()]
    if len(coords) < 3:
        raise ValueError(f"Figura {adapter.get_id()}: menos de tres puntos visuales.")
    poly = Polygon(coords)
    if poly.is_empty or poly.area <= 0:
        raise ValueError(f"Figura {adapter.get_id()}: polígono vacío o sin área.")
    if not poly.is_valid:
        raise ValueError(
            f"Figura {adapter.get_id()}: polígono inválido o autointersectado. "
            "Revisá el cierre y el contorno Freehand en la aplicación."
        )
    return poly


def _load_and_validate(path: Path, Service, Registry, Factor):
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    factors = data.get("factors", [])

    if len(items) != 2 or len(factors) != 2:
        raise ValueError(
            f"{path.name}: GEO-05 requiere exactamente 2 figuras y 2 factores; "
            f"se encontraron {len(items)} y {len(factors)}."
        )

    item_ids = [int(x["id"]) for x in items]
    factor_ids = [int(x["factor_id"]) for x in factors]
    if len(set(item_ids)) != 2 or set(item_ids) != set(factor_ids):
        raise ValueError(
            "Los IDs de las dos figuras deben corresponder uno a uno con "
            "los factor_id del proyecto."
        )

    adapters = [_JsonShapeAdapter(x) for x in items]
    by_type = {a.shape_type: a for a in adapters}
    if len(by_type) != 2 or set(by_type) != {"Freehand", "Polyline"}:
        raise ValueError(
            "Se requiere exactamente una figura Freehand y una figura Polyline."
        )

    freehand = by_type["Freehand"]
    polyline = by_type["Polyline"]
    freehand_poly = _polygon_from_adapter(freehand)
    polyline_poly = _polygon_from_adapter(polyline)

    reference = freehand_poly.intersection(polyline_poly)
    if reference.is_empty or reference.area < MIN_AREA:
        raise ValueError(
            f"{path.name}: la superposición de referencia es nula o menor "
            f"que {MIN_AREA} u². Reubicá la Polyline para lograr una zona "
            "de intersección positiva y suficientemente grande."
        )
    if not reference.is_valid:
        raise ValueError("La intersección de referencia no es geométricamente válida.")

    registry = Registry()
    for f in factors:
        model = Factor(
            factor_id=int(f["factor_id"]),
            tipo_factor=f.get("tipo_factor", "Fisicos"),
            componente=f.get("componente", ""),
            nombre=f.get("nombre", ""),
            tipo_rol=f.get("tipo_rol", "Transmisor"),
            permeabilidad=f.get("permeabilidad", "Abierto"),
            valoracion_social=f.get("valoracion_social", "Media"),
            props=f.get("props"),
            prev_props=f.get("prev_props"),
            coef_crecimiento=float(f.get("coef_crecimiento", 1.0)),
            coef_mantenimiento=float(f.get("coef_mantenimiento", 1.0)),
        )
        registry.add(model)

    service = Service(max_order=9, min_area=MIN_AREA, min_component_area=MIN_AREA)
    results = service.compute_exclusive_intersections(adapters, registry)

    rows = []
    for result in results:
        model = result.model
        geom = result.geom
        parent_ids = sorted(int(x) for x in model.parent_ids)
        geom_valid = bool(geom is not None and not geom.is_empty and geom.is_valid)
        observed_area = float(getattr(model, "area", 0.0) or 0.0)
        service_geom_area = float(getattr(geom, "area", 0.0) or 0.0)
        symdiff_area = (
            float(geom.symmetric_difference(reference).area) if geom_valid else None
        )
        ok = (
            parent_ids == sorted(item_ids)
            and int(result.order) == 2
            and bool(model.exclusive)
            and geom_valid
            and math.isclose(observed_area, float(reference.area), rel_tol=0.0, abs_tol=EPS)
            and math.isclose(service_geom_area, float(reference.area), rel_tol=0.0, abs_tol=EPS)
            and symdiff_area is not None
            and symdiff_area <= EPS
        )
        rows.append({
            "id": str(model.intersection_id),
            "factor_ids": parent_ids,
            "orden": int(result.order),
            "exclusiva": bool(model.exclusive),
            "area_modelo": observed_area,
            "area_geometria_servicio": service_geom_area,
            "area_referencia_directa": float(reference.area),
            "diferencia_simetrica_area": symdiff_area,
            "geometria_valida": geom_valid,
            "coincide": bool(ok),
        })

    passed = len(rows) == 1 and rows[0]["coincide"]
    return {
        "archivo": str(path),
        "sha256_proyecto": _sha256(path),
        "cantidad_figuras": len(items),
        "figuras": [
            {
                "id": freehand.get_id(),
                "tipo": "Freehand",
                "validez": bool(freehand_poly.is_valid),
                "area": float(freehand_poly.area),
                "bounds": list(freehand_poly.bounds),
                "parametros": freehand.settings,
            },
            {
                "id": polyline.get_id(),
                "tipo": "Polyline",
                "validez": bool(polyline_poly.is_valid),
                "area": float(polyline_poly.area),
                "bounds": list(polyline_poly.bounds),
            },
        ],
        "referencia_interseccion": {
            "valida": bool(reference.is_valid),
            "area": float(reference.area),
            "tipo": reference.geom_type,
            "componentes": len(getattr(reference, "geoms", [reference])),
        },
        "interfases_obtenidas": rows,
        "resultado": "APROBADO" if passed else "NO_APROBADO",
        "_freehand_polygon": freehand_poly,
        "_polyline_polygon": polyline_poly,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="GEO-05: geometría irregular Freehand con suavizado."
    )
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument(
        "--fiel",
        type=Path,
        default=Path("tests/fixtures/GEO-05_01_muy_fiel.json"),
    )
    parser.add_argument(
        "--simplificado",
        type=Path,
        default=Path("tests/fixtures/GEO-05_02_simplificado.json"),
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("tests/validacion_geometrica/resultados/GEO-05_resultado.json"),
    )
    args = parser.parse_args()
    root = args.repo_root.resolve()

    def absolute(p: Path) -> Path:
        return p.resolve() if p.is_absolute() else (root / p).resolve()

    fiel_path = absolute(args.fiel)
    simpl_path = absolute(args.simplificado)
    output = absolute(args.salida)

    report = {
        "caso": "GEO-05",
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metodo": "IntersectionService.compute_exclusive_intersections + referencia Shapely directa",
        "alcance": (
            "Dos estados JSON guardados desde DrawingFrame; una figura Freehand cerrada "
            "y suavizada superpuesta con una Polyline. Se valida geometría persistida, "
            "validez poligonal, intersección exclusiva y efecto de variar la simplificación. "
            "La ejecución headless no sustituye la evidencia visual de dibujo y respuesta GUI."
        ),
        "criterio": (
            "En ambas variantes: dos polígonos válidos, una única interfase 2x exclusiva, "
            "área y geometría coincidentes con la intersección de referencia directa. "
            "Entre variantes: parámetros de simplificación distintos, cambio efectivo "
            "de la geometría Freehand y Polyline sin modificaciones."
        ),
        "tolerancia_area": EPS,
        "estados": [],
        "comparacion_variantes": {},
        "evidencia_gui": "Debe acompañarse con capturas de ambas variantes desde DrawingFrame.",
    }

    try:
        missing = [str(p) for p in (fiel_path, simpl_path) if not p.is_file()]
        if missing:
            raise FileNotFoundError(
                "Faltan los JSON guardados desde DrawingFrame: " + ", ".join(missing)
            )

        Service, Registry, Factor = _imports_from_current_project(root)
        service_path = Path(__import__("inspect").getfile(Service)).resolve()
        report["servicio_real"] = str(service_path)
        report["sha256_servicio"] = _sha256(service_path)

        first = _load_and_validate(fiel_path, Service, Registry, Factor)
        second = _load_and_validate(simpl_path, Service, Registry, Factor)

        first_free = first.pop("_freehand_polygon")
        first_poly = first.pop("_polyline_polygon")
        second_free = second.pop("_freehand_polygon")
        second_poly = second.pop("_polyline_polygon")

        report["estados"] = [
            {"estado": "01_muy_fiel", **first},
            {"estado": "02_simplificado", **second},
        ]

        p1 = report["estados"][0]["figuras"][0]["parametros"]
        p2 = report["estados"][1]["figuras"][0]["parametros"]
        simplification_changed = (
            not math.isclose(p1["min_step"], p2["min_step"], abs_tol=EPS)
            or not math.isclose(p1["rdp_eps"], p2["rdp_eps"], abs_tol=EPS)
        )
        freehand_delta = float(first_free.symmetric_difference(second_free).area)
        polyline_delta = float(first_poly.symmetric_difference(second_poly).area)
        geometry_changed = freehand_delta > EPS
        polyline_preserved = polyline_delta <= EPS

        comparison_ok = simplification_changed and geometry_changed and polyline_preserved
        report["comparacion_variantes"] = {
            "min_step_muy_fiel": p1["min_step"],
            "rdp_eps_muy_fiel": p1["rdp_eps"],
            "chaikin_muy_fiel": p1["chaikin"],
            "min_step_simplificado": p2["min_step"],
            "rdp_eps_simplificado": p2["rdp_eps"],
            "chaikin_simplificado": p2["chaikin"],
            "parametros_de_simplificacion_diferentes": simplification_changed,
            "diferencia_simetrica_area_freehand": freehand_delta,
            "geometria_freehand_modificada": geometry_changed,
            "diferencia_simetrica_area_polyline": polyline_delta,
            "polyline_sin_modificaciones": polyline_preserved,
            "resultado": "APROBADO" if comparison_ok else "NO_APROBADO",
        }

        all_states_ok = all(s["resultado"] == "APROBADO" for s in report["estados"])
        report["resultado"] = (
            "APROBADO" if all_states_ok and comparison_ok else "NO_APROBADO"
        )

    except Exception as exc:
        report["resultado"] = "ERROR_DE_EJECUCION"
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["traceback"] = traceback.format_exc(limit=10)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== GEO-05 · GEOMETRÍA IRREGULAR Y MANO ALZADA ===")
    if report.get("error"):
        print("ERROR:", report["error"])
        print("Archivo de evidencia:", output)
        return 2

    print("Servicio:", report.get("servicio_real"))
    print("SHA-256 servicio:", report.get("sha256_servicio"))
    for state in report.get("estados", []):
        ref = state.get("referencia_interseccion", {})
        inters = state.get("interfases_obtenidas", [])
        observed = inters[0].get("area_modelo") if inters else 0.0
        print(
            f"{state['estado']:18s} | interfases={len(inters)} | "
            f"área ref={ref.get('area', 0.0):.6f} | "
            f"área servicio={observed or 0.0:.6f} | {state['resultado']}"
        )
    comp = report.get("comparacion_variantes", {})
    if comp:
        print("Comparación de simplificación:", comp)
    print("RESULTADO GEO-05:", report["resultado"])
    print("Archivo de evidencia:", output)
    return 0 if report["resultado"] == "APROBADO" else 1


if __name__ == "__main__":
    raise SystemExit(main())
