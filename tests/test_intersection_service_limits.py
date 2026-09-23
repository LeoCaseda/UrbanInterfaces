"""
Pruebas automatizadas de borde para IntersectionService.

Ejecutar desde la raíz del proyecto:

    python tests/test_intersection_service_limits.py

No requiere pytest.
Usa únicamente Shapely y los módulos del proyecto.

Casos:
- CP-INTSEC-016: umbral mínimo de área.
- CP-INTSEC-017: límite de orden de superposición (max_order=9).
"""

import math
import sys
from pathlib import Path

# Permitir ejecución tanto desde /tests como desde la raíz.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from shapely.geometry import box

from urban_interfaces.application.services.intersection_service import (
    IntersectionService,
)


def _build_base(service, geoms, factor_ids):
    bounds = [g.bounds if g is not None else None for g in geoms]
    return service._build_base_intersections(
        geoms=geoms,
        factor_ids=factor_ids,
        bounds=bounds,
        n=len(geoms),
    )


def _areas_by_order(base_geoms, base_meta):
    out = {}
    for key, geom in base_geoms.items():
        order = int(base_meta[key]["order"])
        out.setdefault(order, []).append(float(geom.area))
    return out


def cp_intsec_016():
    """
    Verifica la frontera exacta de min_area=1.0.

    A) área 0.5  -> debe descartarse
    B) área 1.0  -> debe conservarse
    C) área 1.5  -> debe conservarse
    """
    service = IntersectionService(
        max_order=9,
        min_area=1.0,
        min_component_area=1.0,
    )

    # Figura base: [0,2] x [0,2]
    a = box(0.0, 0.0, 2.0, 2.0)

    # A) solapamiento = 0.5 * 1 = 0.5
    b_small = box(1.5, 0.0, 3.5, 1.0)
    base, meta = _build_base(service, [a, b_small], [1, 2])
    assert len(base) == 0, (
        "CP-INTSEC-016/A FALLÓ: una intersección de área 0.5 "
        "no debería superar min_area=1.0."
    )

    # B) solapamiento = 1 * 1 = 1.0
    b_equal = box(1.0, 0.0, 3.0, 1.0)
    base, meta = _build_base(service, [a, b_equal], [1, 2])
    assert len(base) == 1, (
        "CP-INTSEC-016/B FALLÓ: una intersección de área exactamente 1.0 "
        "debería conservarse porque el código descarta solo area < min_area."
    )
    area_equal = next(iter(base.values())).area
    assert math.isclose(area_equal, 1.0, rel_tol=0.0, abs_tol=1e-9), (
        f"CP-INTSEC-016/B FALLÓ: área esperada 1.0, obtenida {area_equal}."
    )

    # C) solapamiento = 1.5 * 1 = 1.5
    b_large = box(0.5, 0.0, 3.0, 1.0)
    base, meta = _build_base(service, [a, b_large], [1, 2])
    assert len(base) == 1, (
        "CP-INTSEC-016/C FALLÓ: una intersección de área 1.5 debería conservarse."
    )
    area_large = next(iter(base.values())).area
    assert math.isclose(area_large, 1.5, rel_tol=0.0, abs_tol=1e-9), (
        f"CP-INTSEC-016/C FALLÓ: área esperada 1.5, obtenida {area_large}."
    )

    print("CP-INTSEC-016: APROBADO")
    print("  área 0.5  -> descartada")
    print("  área 1.0  -> conservada")
    print("  área 1.5  -> conservada")


def cp_intsec_017():
    """
    Verifica el límite configurado max_order=9.

    A) Con exactamente 9 geometrías idénticas:
       - debe existir una intersección de orden 9;
       - luego de volver exclusivas las intersecciones, debe sobrevivir
         solamente esa región 9x.

    B) Con 10 geometrías idénticas:
       - el servicio no debe generar orden 10 porque max_order=9;
       - sí debe detener el cálculo en orden 9.

    NOTA:
    El apartado B documenta una limitación deliberada del modelo actual.
    Una zona física con 10 factores simultáneos no puede representarse como
    "10x" mientras max_order permanezca en 9.
    """
    service = IntersectionService(
        max_order=9,
        min_area=1.0,
        min_component_area=1.0,
    )

    # ------------------------------------------------------------
    # A) Exactamente 9 factores
    # ------------------------------------------------------------
    geom = box(0.0, 0.0, 10.0, 10.0)
    geoms_9 = [geom for _ in range(9)]
    ids_9 = list(range(1, 10))

    base_9, meta_9 = _build_base(service, geoms_9, ids_9)

    orders_9 = [int(m["order"]) for m in meta_9.values()]
    assert orders_9, "CP-INTSEC-017/A FALLÓ: no se generaron intersecciones."
    assert max(orders_9) == 9, (
        f"CP-INTSEC-017/A FALLÓ: orden máximo esperado 9, obtenido {max(orders_9)}."
    )

    order9_keys = [
        key for key, m in meta_9.items()
        if int(m["order"]) == 9
    ]
    assert len(order9_keys) == 1, (
        f"CP-INTSEC-017/A FALLÓ: con 9 factores debería existir "
        f"una única combinación 9x; se obtuvieron {len(order9_keys)}."
    )

    order9_key = order9_keys[0]
    assert sorted(meta_9[order9_key]["parent_ids"]) == ids_9, (
        "CP-INTSEC-017/A FALLÓ: los padres de la 9x no coinciden con 1..9."
    )

    exclusive_9 = service._make_exclusive(base_9)
    assert len(exclusive_9) == 1, (
        f"CP-INTSEC-017/A FALLÓ: para 9 figuras idénticas, luego de exclusividad "
        f"debería sobrevivir solo la zona 9x; sobrevivieron {len(exclusive_9)}."
    )
    only_key = next(iter(exclusive_9.keys()))
    assert len(only_key) == 9, (
        "CP-INTSEC-017/A FALLÓ: la única región exclusiva superviviente no es 9x."
    )
    assert math.isclose(
        float(exclusive_9[only_key].area),
        100.0,
        rel_tol=0.0,
        abs_tol=1e-9,
    ), "CP-INTSEC-017/A FALLÓ: área 9x esperada 100."

    # ------------------------------------------------------------
    # B) Diez factores: confirmar el límite, no una capacidad 10x.
    # ------------------------------------------------------------
    geoms_10 = [geom for _ in range(10)]
    ids_10 = list(range(1, 11))

    base_10, meta_10 = _build_base(service, geoms_10, ids_10)
    orders_10 = [int(m["order"]) for m in meta_10.values()]

    assert orders_10, "CP-INTSEC-017/B FALLÓ: no se generaron intersecciones."
    assert max(orders_10) == 9, (
        f"CP-INTSEC-017/B FALLÓ: con max_order=9 el máximo debe seguir siendo 9, "
        f"pero se obtuvo {max(orders_10)}."
    )
    assert all(order <= 9 for order in orders_10), (
        "CP-INTSEC-017/B FALLÓ: apareció una intersección por encima del límite."
    )
    assert not any(order == 10 for order in orders_10), (
        "CP-INTSEC-017/B FALLÓ: no debería generarse orden 10."
    )

    print("CP-INTSEC-017: APROBADO")
    print("  9 factores idénticos -> región exclusiva 9x correcta")
    print("  10 factores idénticos -> cálculo limitado a orden 9")
    print("  NOTA: una superposición física 10x queda fuera del alcance actual.")


def main():
    print("=" * 68)
    print("PRUEBAS AUTOMATIZADAS - INTERSECTION SERVICE")
    print("=" * 68)

    cp_intsec_016()
    print("-" * 68)
    cp_intsec_017()

    print("=" * 68)
    print("RESULTADO GLOBAL: 2/2 CASOS APROBADOS")
    print("=" * 68)


if __name__ == "__main__":
    main()
