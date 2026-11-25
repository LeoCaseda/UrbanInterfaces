"""Medidas de borde de solo lectura para el panel de simulación.

No altera EditablePathItem, los valores numéricos de los tramos, el
IntersectionService ni los estados persistidos del proyecto.

La media firmada pondera cada VALOR de borde por su longitud geométrica
VISIBLE en coordenadas de escena. Los tramos neutros (valor 0) cuentan
con su longitud. En una interfase se usa ``effective_value`` ya calculado
por IntersectionService, no se vuelve a promediar a sus fuentes.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite
from typing import Iterable, Mapping


@dataclass(frozen=True)
class ResumenBorde:
    promedio: float
    longitud_total: float
    tramos_validos: int


def longitud_polilinea(points) -> float:
    if not isinstance(points, (list, tuple)) or len(points) < 2:
        return 0.0
    total = 0.0
    for a, b in zip(points, points[1:]):
        try:
            ax, ay = float(a[0]), float(a[1])
            bx, by = float(b[0]), float(b[1])
        except (IndexError, TypeError, ValueError):
            return 0.0
        if not all(isfinite(v) for v in (ax, ay, bx, by)):
            return 0.0
        total += hypot(bx - ax, by - ay)
    return total


def _resumir_pares(pares: Iterable[tuple[float, float]]) -> ResumenBorde | None:
    longitud_total = 0.0
    suma = 0.0
    n = 0
    for valor, longitud in pares:
        try:
            valor, longitud = float(valor), float(longitud)
        except (ValueError, TypeError):
            continue
        if not isfinite(valor) or not isfinite(longitud) or longitud <= 1e-10:
            continue
        suma += valor * longitud
        longitud_total += longitud
        n += 1
    if longitud_total <= 1e-10:
        return None
    return ResumenBorde(suma / longitud_total, longitud_total, n)


def resumen_borde_factor(segmentos: Iterable[Mapping]) -> ResumenBorde | None:
    def pares():
        for seg in segmentos or []:
            if not isinstance(seg, Mapping):
                continue
            if 'edge_value' not in seg or 'a' not in seg or 'b' not in seg:
                continue
            yield seg['edge_value'], longitud_polilinea((seg['a'], seg['b']))
    return _resumir_pares(pares())


def resumen_borde_interfase(segmentos: Iterable[Mapping]) -> ResumenBorde | None:
    def pares():
        for seg in segmentos or []:
            if not isinstance(seg, Mapping):
                continue
            if 'effective_value' not in seg or 'points' not in seg:
                continue
            yield seg['effective_value'], longitud_polilinea(seg['points'])
    return _resumir_pares(pares())
