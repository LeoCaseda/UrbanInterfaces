"""Genera el escenario PF-01 de 30 factores desde INT-01.

Ejecutar desde la raíz del repositorio:
    python tests/rendimiento/PF-01/generar_pf_01.py

Solo escribe el archivo de destino; no modifica el original.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

COMPONENTS = ("1 - TRAZADO", "2 - PARCELARIO", "3 - DENSIDAD EDILICIA")
CENTERS = (
    (82, 91), (227, 91), (372, 91), (517, 91), (662, 91),
    (120, 723), (300, 723), (480, 723), (660, 723),
)
# Cada terna se cruza en áreas 2x y 3x; los grupos no se solapan entre sí.
OFFSETS = (
    (-46, -26, 18, 28),
    (-14, -34, 48, 20),
    (-6, -12, 36, 36),
)


def generate(source: dict) -> dict:
    assert source.get("version") == "2.1", "El original debe usar el formato 2.1."
    assert [it.get("id") for it in source["items"]] == [1, 2, 3]
    assert [f.get("factor_id") for f in source["factors"]] == [1, 2, 3]
    assert [f.get("componente") for f in source["factors"]] == list(COMPONENTS)
    assert len(source.get("rules", {}).get("reglas", {})) == 9
    assert len(CENTERS) == 9
    output = deepcopy(source)

    for group_index, (cx, cy) in enumerate(CENTERS, start=1):
        for kind_index, (x1, y1, x2, y2) in enumerate(OFFSETS):
            fid = 3 + (group_index - 1) * 3 + kind_index + 1
            original_factor = source["factors"][kind_index]
            factor = deepcopy(original_factor)
            factor["factor_id"] = fid
            factor["nombre"] = f"PF-01 Factor {fid:02d} (grupo {group_index})"
            factor["prev_props"] = dict(factor["props"])
            factor["init_trends"] = [0] * 5
            factor["trends"] = [0] * 5
            factor["alive"] = True
            factor["death_iter"] = None

            points = [
                [float(cx + x1), float(cy + y1)],
                [float(cx + x2), float(cy + y1)],
                [float(cx + x2), float(cy + y2)],
                [float(cx + x1), float(cy + y2)],
            ]
            item = {
                "type": "EditablePathItem",
                "id": fid,
                "shape_type": "Polyline",
                "closed": True,
                "points": points,
                "pen_color": "#00cde8",
                "pen_width": 3.0,
                "item_pos": [0.0, 0.0],
                "handle_pens": [{"color": "#00cde8", "width": 3.0} for _ in points],
                "edge_values": [0.0 for _ in points],
            }
            output["items"].append(item)
            output["factors"].append(factor)

    assert len(output["items"]) == len(output["factors"]) == 30
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, default=Path("projects/INT-01_03_reabierto.json"))
    parser.add_argument("--destino", type=Path, default=Path("projects/PF-01_00_escenario_30_factores.json"))
    args = parser.parse_args()
    source_bytes = args.original.read_bytes()
    source = json.loads(source_bytes)
    data = generate(source)
    args.destino.parent.mkdir(parents=True, exist_ok=True)
    args.destino.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
    print("Fuente: ", args.original)
    print("SHA256 fuente:", sha256(source_bytes).hexdigest())
    print("Destino:", args.destino)
    print("SHA256 destino:", sha256(args.destino.read_bytes()).hexdigest())
    print("Factores / geometrías:", len(data["factors"]), "/", len(data["items"]))
    print("Grupos tripletes agregados:", len(CENTERS))
    print("Matrices dirigidas existentes:", len(data["rules"]["reglas"]))
    print("PLANO BASE: debe existir relativo a la carpeta del JSON:", data.get("background_image"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
