#!/usr/bin/env python3
"""OPT-01: aplicar/revertir un cambio mínimo de rendimiento en ui/main_frame.py.

Ejecutar desde la raíz del proyecto: python aplicar_opt_01.py
No cambia otros módulos ni el motor. Exige la huella SHA-256 de la versión medida.
"""
from __future__ import annotations
import argparse
import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

ORIGINAL_SHA = "784f2047b82d0b3db48572fc1a9cbbeae7103c4d12a05308839d0e43d6fd6c1d"
CORREGIDO_SHA = "263c5d0064a165741bc3779a15d86448a51c43e27eab58ae3c8c63c413195bab"
MARCADOR = ("            # Recalcular intersecciones inmediatamente.\n"
           "            try:\n"
           "                self.view.refresh_intersections(\n"
           "                    immediate=True,\n"
           "                    reason=\"main_frame_load_project\"\n"
           "                )\n"
           "            except Exception:\n"
           "                pass\n"
           "\n").encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_write(path: Path, data: bytes):
    fd, tmppath = tempfile.mkstemp(prefix=".main_frame_OPT01_", suffix=".py", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(data)
        os.replace(tmppath, path)
    finally:
        if os.path.exists(tmppath):
            os.unlink(tmppath)


def main():
    parser = argparse.ArgumentParser(description="Aplicar o revertir OPT-01 de forma segura.")
    parser.add_argument("--revertir", action="store_true", help="Volver al archivo original desde la copia de seguridad.")
    args = parser.parse_args()
    root = Path.cwd()
    target = root / "ui" / "main_frame.py"
    backup = root / "ui" / "main_frame.py.bak_OPT01"
    if not target.is_file():
        print(f"ERROR: No existe {target}. Ejecutá desde la raíz del repositorio.")
        return 2
    current = target.read_bytes()
    current_sha = sha(current)
    if args.revertir:
        if current_sha != CORREGIDO_SHA:
            print("ERROR: El archivo actual no coincide con OPT-01. No se sobrescribe nada.")
            return 2
        if not backup.is_file() or sha(backup.read_bytes()) != ORIGINAL_SHA:
            print("ERROR: Falta la copia de seguridad original o su hash es diferente.")
            return 2
        atomic_write(target, backup.read_bytes())
        print("OPT-01 REVERTIDO. main_frame.py volvió al contenido original.")
        return 0
    if current_sha == CORREGIDO_SHA:
        print("OPT-01 YA APLICADO. No se hicieron cambios.")
        return 0
    if current_sha != ORIGINAL_SHA:
        print("ERROR: Versión no compatible. No se modificó ningún archivo.")
        print("SHA-256 encontrado:",current_sha)
        print("SHA-256 esperado:  ",ORIGINAL_SHA)
        print("En este caso adjuntá el ui/main_frame.py actual para adaptar OPT-01.")
        return 2
    if current.count(MARCADOR) != 1:
        print("ERROR: No se encontró exactamente el bloque esperado. Sin cambios.")
        return 2
    changed = current.replace(MARCADOR, b"", 1)
    if sha(changed) != CORREGIDO_SHA:
        print("ERROR: La transformación no produce el hash esperado. Sin cambios.")
        return 2
    compile(changed.decode("utf-8"),str(target),"exec")
    if backup.exists() and sha(backup.read_bytes()) != ORIGINAL_SHA:
        print("ERROR: Existe una copia .bak_OPT01 distinta. Sin cambios.")
        return 2
    if not backup.exists():
        shutil.copy2(target,backup)
        if sha(backup.read_bytes()) != ORIGINAL_SHA:
            print("ERROR: No se pudo verificar la copia de seguridad. Sin cambios.")
            return 2
    atomic_write(target, changed)
    assert sha(target.read_bytes()) == CORREGIDO_SHA
    print("OPT-01 APLICADO CORRECTAMENTE")
    print("Archivo:",target)
    print("Backup: ",backup)
    print("SHA-256:",CORREGIDO_SHA)
    print("Siguiente paso: python validar_opt_01.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
