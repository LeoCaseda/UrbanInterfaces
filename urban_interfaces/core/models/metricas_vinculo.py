"""Cálculos puros para el panel de vínculo de la simulación.

Módulo de preparación: NO está integrado a MainFrame/DrawingView.
No modifica el motor ni el modelo persistido.

Convención pendiente de confirmación con la dirección: los límites
-2.5 y +2.5 pertenecen, respectivamente, a Cerrada y Abierta.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Sequence


@dataclass(frozen=True)
class PermeabilidadDerivada:
    valor: float
    categoria: str
    numero_factores: int
    abiertos: int
    cerrados: int


@dataclass(frozen=True)
class TramoBorde:
    indice: int
    longitud: float
    valor: float


def clasificar_permeabilidad(valor: float, *, tolerancia_cero: float = 1e-10) -> str:
    """Clasificación de Zárate según cortes provisionalmente definidos."""
    valor = float(valor)
    if not isfinite(valor) or not (-5 <= valor <= 5):
        raise ValueError(f"Permeabilidad fuera del dominio [-5,5]: {valor!r}")
    if abs(valor) <= tolerancia_cero:
        return "Balanceada"
    if valor <= -2.5:
        return "Cerrada"
    if valor < 0:
        return "Semicerrada"
    if valor < 2.5:
        return "Semiabierta"
    return "Abierta"


def calcular_permeabilidad_interfase(
    permeabilidades_padres: Iterable[str],
) -> PermeabilidadDerivada:
    """Calcula promedio de (+5 abierto, -5 cerrado) sobre factores únicos.

    Recibe un elemento por factor participante; para integrarlo con
    IntersectionModel usar parent_ids (no fragmentos geométricos).
    Falla ante un padre desconocido para evitar confundir faltantes con cero.
    """
    lista = list(permeabilidades_padres)
    if not lista:
        raise ValueError("La interfase debe contener factores participantes")
    abiertos = cerrados = 0
    for val in lista:
        if not isinstance(val, str):
            raise ValueError(f"Permeabilidad inválida: {val!r}")
        normalizado = val.strip().casefold()
        if normalizado in {"abierto", "abierta"}:
            abiertos += 1
        elif normalizado in {"cerrado", "cerrada"}:
            cerrados += 1
        else:
            raise ValueError(f"Permeabilidad desconocida: {val!r}")
    valor = 5.0 * (abiertos - cerrados) / len(lista)
    return PermeabilidadDerivada(
        valor=valor,
        categoria=clasificar_permeabilidad(valor),
        numero_factores=len(lista),
        abiertos=abiertos,
        cerrados=cerrados,
    )


def promedio_ponderado_borde(tramos: Iterable[TramoBorde]) -> float | None:
    """Promedio según longitudes de tramos del perímetro.

    No confundir con el promedio de valores de bordes entre figuras.
    En interfases la procedencia del borde debe definirse antes de agregar.
    Los tramos de longitud nula no contribuyen.
    """
    numerador = denominador = 0.0
    for tramo in tramos:
        longitud, valor = float(tramo.longitud), float(tramo.valor)
        if not (isfinite(longitud) and isfinite(valor)) or longitud < 0:
            raise ValueError(f"Tramo inválido: {tramo!r}")
        numerador += longitud * valor
        denominador += longitud
    return numerador / denominador if denominador > 0 else None


def consultar_segmento(tramos: Sequence[TramoBorde], indice: int) -> TramoBorde:
    """Devuelve un segmento por índice lógico, sin alterar su valor."""
    coincidencias = [t for t in tramos if t.indice == indice]
    if len(coincidencias) != 1:
        raise KeyError(f"No existe un segmento único con índice {indice}")
    return coincidencias[0]
