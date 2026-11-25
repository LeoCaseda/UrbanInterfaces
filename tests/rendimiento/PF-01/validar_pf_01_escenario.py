"""Validación independiente de PREPARACIÓN de PF-01 (no certifica rendimiento).

    python tests/rendimiento/PF-01/validar_pf_01_escenario.py

Requiere shapely (ya utilizada por el cálculo geométrico del proyecto).
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

try:
    from shapely.geometry import Polygon
except ImportError:
    print("ERROR: falta Shapely. Instalá las dependencias del proyecto.")
    raise SystemExit(2)

COMPONENTS = ("1 - TRAZADO", "2 - PARCELARIO", "3 - DENSIDAD EDILICIA")
PROPS = ("masa_critica", "orden", "calidad", "entropia", "diversidad")


def geometries(data):
    out = {}
    for it in data["items"]:
        dx, dy = it.get("item_pos", [0, 0])
        pts = [(float(x) + float(dx), float(y) + float(dy)) for x, y in it["points"]]
        out[int(it["id"])] = Polygon(pts)
    return out


def run(original: Path, project: Path) -> bool:
    src = json.loads(original.read_text(encoding="utf-8"))
    data = json.loads(project.read_text(encoding="utf-8"))
    checks = {}

    def ck(name, valid):
        checks[name] = bool(valid)
        print(f"  {name:51} : {'APROBADO' if valid else 'FALLIDO'}")

    items, factors = data.get("items", []), data.get("factors", [])
    ids = [x.get("id") for x in items]
    fids = [x.get("factor_id") for x in factors]
    ck("30_items_y_30_factores", len(items) == len(factors) == 30)
    ck("identificadores_1_a_30", ids == list(range(1, 31)) and fids == list(range(1, 31)))
    ck("tres_geometrias_originales_intactas", items[:3] == src["items"])
    ck("tres_factores_originales_intactos", factors[:3] == src["factors"])
    ck("reglas_y_catalogo_originales_intactos", data.get("rules") == src.get("rules"))
    ck("required_rules_originales_intactas", data.get("required_rules") == src.get("required_rules"))
    ck("metadatos_raiz_y_plano_conservados", all(data.get(k) == src.get(k) for k in
       ("version", "canvas_width", "canvas_height", "background_image")))
    components = Counter(f.get("componente") for f in factors)
    ck("diez_factores_por_componente", components == Counter({c: 10 for c in COMPONENTS}))
    ck("nueve_matrices_dirigidas_definidas", set(data.get("rules", {}).get("reglas", {})) ==
       {f"{a}|{b}" for a in COMPONENTS for b in COMPONENTS})
    ck("propiedades_en_rango", all(
        all(isinstance(f.get("props", {}).get(k), (int, float)) and
            math.isfinite(f["props"][k]) and 1 <= f["props"][k] <= 7 for k in PROPS)
        and all(isinstance(f.get(key), (int, float)) and 0 <= f[key] <= 2 for key in
                ("coef_crecimiento", "coef_mantenimiento"))
        and f.get("alive") is True for f in factors
    ))
    ck("segmentos_y_bordes_compatibles", all(it.get("closed") is True
         and it.get("shape_type") == "Polyline"
         and len(it.get("points", [])) == len(it.get("edge_values", [])) == len(it.get("handle_pens", []))
         for it in items))

    polygons = geometries(data)
    ck("30_geometrias_validas_y_con_area", len(polygons) == 30 and all(
        p.is_valid and p.area > 1 and not p.is_empty for p in polygons.values()))
    # Para cada grupo agregado: existe zona exclusiva de solapamiento triple
    # y las tres parejas tienen también región estrictamente 2x positiva.
    groups_ok = True
    total_new_pair_regions = 0
    total_new_triple_regions = 0
    for group in range(9):
        ids_group = [4 + group * 3 + n for n in range(3)]
        a, b, c = [polygons[i] for i in ids_group]
        trip = a.intersection(b).intersection(c)
        triples_ok = trip.area > 1
        pairs = [(a, b, c), (a, c, b), (b, c, a)]
        pair_count = sum(p1.intersection(p2).difference(other).area > 1 for p1, p2, other in pairs)
        # Ningún otro grupo ni factores originales deben tocar esta terna.
        other = [p for fid, p in polygons.items() if fid not in ids_group]
        isolated = all(p.intersection(o).area < 1e-7 for p in (a, b, c) for o in other)
        groups_ok &= triples_ok and pair_count == 3 and isolated
        total_new_pair_regions += pair_count
        total_new_triple_regions += int(triples_ok)
    ck("nueve_grupos_aislados_con_interfases_2x_y_3x", groups_ok)
    ck("27_pares_exclusivos_y_9_triples_nuevos",
       total_new_pair_regions == 27 and total_new_triple_regions == 9)
    # El grupo inicial puede tener regiones adicionales y no se modifica.
    ck("interfase_triple_de_los_originales", polygons[1].intersection(polygons[2]).intersection(polygons[3]).area > 1)
    rel = data.get("background_image")
    bg_path = project.parent / rel if isinstance(rel, str) else None
    print("\nResumen:")
    print("  Componentes:", dict(components))
    print("  Grupos nuevos:", 9, "| 2x excl.:", total_new_pair_regions,
          "| 3x excl.:", total_new_triple_regions)
    print("  SHA256 escenario:", sha256(project.read_bytes()).hexdigest())
    print("  Plano base:", bg_path)
    # Se muestra advertencia separada: los archivos de assets no viajan en el JSON.
    if bg_path and not bg_path.is_file():
        print("  ADVERTENCIA: no está el plano base en esa ruta. Debe copiarse desde el proyecto original.")
    else:
        print("  Plano base: disponible")
    status = "PREPARACION_APROBADA" if all(checks.values()) else "PREPARACION_FALLIDA"
    print("\nRESULTADO PF-01 (estructura):", status)
    print("RESULTADO PF-01 (rendimiento): PENDIENTE_DE_MEDICION_EN_GUI")
    return all(checks.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, default=Path("projects/INT-01_03_reabierto.json"))
    parser.add_argument("--proyecto", type=Path, default=Path("projects/PF-01_00_escenario_30_factores.json"))
    args = parser.parse_args()
    try:
        return 0 if run(args.original, args.proyecto) else 1
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as e:
        print("ERROR:", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
