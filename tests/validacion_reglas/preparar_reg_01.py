#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Crea una copia de trabajo REG-01 sin sobrescribir archivos existentes."""
from __future__ import annotations

from pathlib import Path
import shutil
import sys


def main():
    root = Path(__file__).resolve().parents[2]
    source = root / "tests" / "fixtures" / "REG-01_base_2_factores.json"
    destination = root / "projects" / "REG-01_trabajo_2_factores.json"
    if not source.is_file():
        print("ERROR: falta fixture:", source)
        return 1
    if destination.exists():
        print("SIN CAMBIOS: ya existe", destination)
        print("No se sobrescribe para evitar perder datos de prueba. Use una copia o renombre manualmente.")
        return 2
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    print("Proyecto de trabajo preparado:", destination)
    print("Abrilo desde la ventana de inicio y configura las reglas con la interfaz.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
