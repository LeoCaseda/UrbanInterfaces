from __future__ import annotations

import base64
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.fernet import Fernet, InvalidToken
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
except Exception:  # pragma: no cover - se informa como estado explícito.
    InvalidSignature = Exception
    Fernet = None
    InvalidToken = Exception
    Ed25519PublicKey = None

from ...utils.paths import project_root, resource_path


# Clave pública correspondiente a la clave privada que queda fuera del proyecto.
# Es seguro distribuirla: únicamente permite VERIFICAR licencias, no firmarlas.
PUBLIC_KEY_B64 = "lRY6uBf9Byp/sym50cb7Jv37IX1D8yhTLdoz7C1SAFU="

# Protección local ligera del último instante válido conocido. No reemplaza la
# firma Ed25519 de license.json; únicamente dificulta la edición casual del
# estado antirretroceso del reloj.
_STATE_FERNET_KEY = b"9QIOv2g8KEVOv2kOC4Lv-PGL-LIuBF5Jmb0Pp9FvdII="

EXPECTED_PRODUCT_ID = "urban_interfaces"
SUPPORTED_LICENSE_TYPES = {"evaluation"}
CLOCK_ROLLBACK_TOLERANCE = timedelta(minutes=5)


class LicenseStatus(str, Enum):
    VALID = "valid"
    LICENSE_NOT_FOUND = "license_not_found"
    MALFORMED_LICENSE = "malformed_license"
    INVALID_SIGNATURE = "invalid_signature"
    INVALID_PRODUCT = "invalid_product"
    INVALID_TYPE = "invalid_type"
    EXPIRED = "expired"
    CLOCK_ROLLBACK = "clock_rollback"
    INVALID_LOCAL_STATE = "invalid_local_state"
    CRYPTO_UNAVAILABLE = "crypto_unavailable"


@dataclass(frozen=True)
class LicenseInfo:
    schema_version: int
    license_id: str
    product_id: str
    product_name: str
    license_type: str
    recipient: str
    issued_at: datetime
    expires_at: datetime

    @property
    def expiration_display(self) -> str:
        """Fecha visible según la zona horaria definida por la propia licencia."""
        return self.expires_at.strftime("%d/%m/%Y")

    @property
    def expiration_time_display(self) -> str:
        return self.expires_at.strftime("%d/%m/%Y %H:%M")


@dataclass(frozen=True)
class LicenseValidationResult:
    status: LicenseStatus
    info: Optional[LicenseInfo] = None
    detail: str = ""

    @property
    def is_valid(self) -> bool:
        return self.status == LicenseStatus.VALID and self.info is not None


class LicenseStateStore:
    """
    Guarda el último instante válido conocido fuera de la carpeta del ejecutable.

    En Windows usa %%LOCALAPPDATA%%/UrbanInterfaces/license_state.dat. El contenido
    se cifra/autentica con Fernet para evitar que una edición casual del archivo
    permita retroceder la fecha sin ser detectada.

    La protección es deliberadamente ligera y offline: un atacante con control
    completo del equipo podría eliminar todo el estado local. La defensa fuerte
    de la licencia está en la firma Ed25519 del archivo license.json.
    """

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path is not None else self._default_path()

    @staticmethod
    def _default_path() -> Path:
        if sys.platform.startswith("win"):
            base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
            if base:
                return Path(base) / "UrbanInterfaces" / "license_state.dat"

        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "UrbanInterfaces" / "license_state.dat"

        base = os.environ.get("XDG_STATE_HOME")
        if base:
            return Path(base) / "UrbanInterfaces" / "license_state.dat"
        return Path.home() / ".local" / "state" / "UrbanInterfaces" / "license_state.dat"

    def _fernet(self):
        if Fernet is None:
            raise RuntimeError("cryptography no está disponible")
        return Fernet(_STATE_FERNET_KEY)

    def load_last_valid_utc(self) -> Optional[datetime]:
        if not self.path.exists():
            return None

        try:
            token = self.path.read_bytes()
            plain = self._fernet().decrypt(token)
            data = json.loads(plain.decode("utf-8"))
            raw = str(data.get("last_valid_utc", "")).strip()
            parsed = _parse_datetime(raw)
            if parsed.tzinfo is None:
                raise ValueError("last_valid_utc no posee zona horaria")
            return parsed.astimezone(timezone.utc)
        except (InvalidToken, ValueError, TypeError, json.JSONDecodeError, OSError) as exc:
            raise ValueError("El estado local de licencia no pudo validarse") from exc

    def save_last_valid_utc(self, value: datetime) -> None:
        value = _ensure_aware(value).astimezone(timezone.utc)
        payload = {
            "schema_version": 1,
            "product_id": EXPECTED_PRODUCT_ID,
            "last_valid_utc": value.isoformat(timespec="seconds"),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        token = self._fernet().encrypt(raw)

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        temp_path.write_bytes(token)
        os.replace(temp_path, self.path)


class LicenseService:
    def __init__(
        self,
        license_path: Optional[Path] = None,
        state_store: Optional[LicenseStateStore] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        if license_path is not None:
            self.license_path = Path(license_path)
        else:
            # Prioridad 1: licencia externa junto al ejecutable. Esto permite
            # renovar/reemplazar la licencia sin recompilar la aplicación.
            external_license = project_root() / "license.json"

            # Prioridad 2: licencia de evaluación incluida dentro del paquete.
            # Permite distribuir inicialmente un único .exe en builds onefile.
            bundled_license = resource_path("license.json")

            self.license_path = (
                external_license
                if external_license.exists()
                else bundled_license
            )

        self.state_store = state_store or LicenseStateStore()
        self.now_provider = now_provider or (lambda: datetime.now(timezone.utc))

    def validate(self) -> LicenseValidationResult:
        if Ed25519PublicKey is None or Fernet is None:
            return LicenseValidationResult(
                LicenseStatus.CRYPTO_UNAVAILABLE,
                detail="No se encuentra disponible la dependencia cryptography.",
            )

        if not self.license_path.exists():
            return LicenseValidationResult(
                LicenseStatus.LICENSE_NOT_FOUND,
                detail=str(self.license_path),
            )

        try:
            raw_data = json.loads(self.license_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return LicenseValidationResult(
                LicenseStatus.MALFORMED_LICENSE,
                detail=str(exc),
            )

        if not isinstance(raw_data, dict):
            return LicenseValidationResult(
                LicenseStatus.MALFORMED_LICENSE,
                detail="La raíz del archivo debe ser un objeto JSON.",
            )

        signature_b64 = raw_data.get("firma")
        if not isinstance(signature_b64, str) or not signature_b64.strip():
            return LicenseValidationResult(
                LicenseStatus.MALFORMED_LICENSE,
                detail="La licencia no contiene una firma válida.",
            )

        payload = dict(raw_data)
        payload.pop("firma", None)

        try:
            signature = base64.b64decode(signature_b64, validate=True)
            public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64))
            public_key.verify(signature, canonical_license_bytes(payload))
        except (InvalidSignature, ValueError, TypeError) as exc:
            return LicenseValidationResult(
                LicenseStatus.INVALID_SIGNATURE,
                detail=str(exc),
            )

        try:
            info = _license_info_from_payload(payload)
        except Exception as exc:
            return LicenseValidationResult(
                LicenseStatus.MALFORMED_LICENSE,
                detail=str(exc),
            )

        if info.product_id != EXPECTED_PRODUCT_ID:
            return LicenseValidationResult(
                LicenseStatus.INVALID_PRODUCT,
                info=info,
                detail=f"Producto recibido: {info.product_id}",
            )

        if info.license_type not in SUPPORTED_LICENSE_TYPES:
            return LicenseValidationResult(
                LicenseStatus.INVALID_TYPE,
                info=info,
                detail=f"Tipo recibido: {info.license_type}",
            )

        try:
            now_utc = _ensure_aware(self.now_provider()).astimezone(timezone.utc)
        except Exception as exc:
            return LicenseValidationResult(
                LicenseStatus.MALFORMED_LICENSE,
                info=info,
                detail=f"No se pudo obtener la fecha actual: {exc}",
            )

        issued_utc = info.issued_at.astimezone(timezone.utc)
        expires_utc = info.expires_at.astimezone(timezone.utc)

        # También evita un retroceso evidente del reloj antes de la propia
        # fecha de emisión en una primera ejecución sin estado previo.
        if now_utc + CLOCK_ROLLBACK_TOLERANCE < issued_utc:
            return LicenseValidationResult(
                LicenseStatus.CLOCK_ROLLBACK,
                info=info,
                detail=(
                    f"La fecha actual ({now_utc.isoformat()}) es anterior a "
                    f"la emisión de la licencia ({issued_utc.isoformat()})."
                ),
            )

        if now_utc > expires_utc:
            return LicenseValidationResult(
                LicenseStatus.EXPIRED,
                info=info,
            )

        try:
            last_valid_utc = self.state_store.load_last_valid_utc()
        except ValueError as exc:
            return LicenseValidationResult(
                LicenseStatus.INVALID_LOCAL_STATE,
                info=info,
                detail=str(exc),
            )

        if last_valid_utc is not None and now_utc + CLOCK_ROLLBACK_TOLERANCE < last_valid_utc:
            return LicenseValidationResult(
                LicenseStatus.CLOCK_ROLLBACK,
                info=info,
                detail=(
                    f"Último instante válido: {last_valid_utc.isoformat()} | "
                    f"instante actual: {now_utc.isoformat()}"
                ),
            )

        # Nunca retrocedemos el estado persistido por una corrección menor de reloj.
        to_store = now_utc if last_valid_utc is None else max(now_utc, last_valid_utc)
        try:
            self.state_store.save_last_valid_utc(to_store)
        except Exception as exc:
            return LicenseValidationResult(
                LicenseStatus.INVALID_LOCAL_STATE,
                info=info,
                detail=f"No se pudo persistir el estado local: {exc}",
            )

        return LicenseValidationResult(LicenseStatus.VALID, info=info)


def canonical_license_bytes(payload: dict) -> bytes:
    """Representación estable que se firma y verifica con Ed25519."""
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _parse_datetime(value: str) -> datetime:
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Fecha vacía")
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    return datetime.fromisoformat(raw)


def _ensure_aware(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("Se esperaba datetime")
    if value.tzinfo is None:
        # Para evitar interpretar silenciosamente una fecha sin zona horaria,
        # la tratamos como UTC únicamente en proveedores de prueba/controlados.
        return value.replace(tzinfo=timezone.utc)
    return value


def _license_info_from_payload(payload: dict) -> LicenseInfo:
    required = (
        "schema_version",
        "license_id",
        "product_id",
        "producto",
        "tipo",
        "destinatario",
        "emitida",
        "vence",
    )
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError("Faltan campos obligatorios: " + ", ".join(missing))

    issued_at = _parse_datetime(str(payload["emitida"]))
    expires_at = _parse_datetime(str(payload["vence"]))

    if issued_at.tzinfo is None or expires_at.tzinfo is None:
        raise ValueError("Las fechas de licencia deben incluir zona horaria.")
    if expires_at <= issued_at:
        raise ValueError("La fecha de vencimiento debe ser posterior a la emisión.")

    schema_version = int(payload["schema_version"])
    if schema_version != 1:
        raise ValueError(f"Versión de esquema de licencia no soportada: {schema_version}")

    return LicenseInfo(
        schema_version=schema_version,
        license_id=str(payload["license_id"]).strip(),
        product_id=str(payload["product_id"]).strip(),
        product_name=str(payload["producto"]).strip(),
        license_type=str(payload["tipo"]).strip(),
        recipient=str(payload["destinatario"]).strip(),
        issued_at=issued_at,
        expires_at=expires_at,
    )
