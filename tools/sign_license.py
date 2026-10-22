from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from urban_interfaces.application.services.license_service import canonical_license_bytes  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Genera una license.json firmada con la clave privada Ed25519 del proyecto."
    )
    parser.add_argument("--private-key", required=True, type=Path, help="Clave privada Ed25519 PEM")
    parser.add_argument("--output", type=Path, default=ROOT / "license.json", help="Archivo de licencia de salida")
    parser.add_argument("--license-id", default="eval-academica-2026-001")
    parser.add_argument("--recipient", default="Equipo de evaluación")
    parser.add_argument("--issued", default="2026-10-16T00:00:00-03:00")
    parser.add_argument("--expires", default="2026-12-17T23:59:59-03:00")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    private_key = serialization.load_pem_private_key(
        args.private_key.read_bytes(),
        password=None,
    )

    payload = {
        "schema_version": 1,
        "license_id": args.license_id,
        "product_id": "urban_interfaces",
        "producto": "Simulación de Interfases Urbanas",
        "tipo": "evaluation",
        "destinatario": args.recipient,
        "emitida": args.issued,
        "vence": args.expires,
    }

    signature = private_key.sign(canonical_license_bytes(payload))
    document = dict(payload)
    document["firma"] = base64.b64encode(signature).decode("ascii")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Licencia generada: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
