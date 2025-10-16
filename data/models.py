from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Tuple, Optional
import uuid

def utcnow_iso() -> str:
    # ISO-8601 con 'Z' (UTC)
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

Point = Tuple[float, float]

@dataclass
class Shape:
    """Entidad geométrica serializable."""
    type: str                         # "polyline" | "freehand" | ... proximamente mas
    points: List[Point]
    color: str = "#000000"
    edge_value: Optional[float] = None
    closed: bool = False

@dataclass
class Project:
    """Modelo de dominio; no conoce detalles de almacenamiento."""
    name: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=utcnow_iso)
    updated_at: str = field(default_factory=utcnow_iso)
    rules_id: Optional[str] = None
    shapes: List[Shape] = field(default_factory=list)
    notes: str = ""
    schema_version: int = 1

    def touch(self) -> None:
        """Actualiza la marca temporal de modificación."""
        self.updated_at = utcnow_iso()

    # Helpers por si te resultan prácticos:
    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "Project":
        shapes = [Shape(**s) for s in data.get("shapes", [])]
        return Project(
            name=data["name"],
            id=data["id"],
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
            rules_id=data.get("rules_id"),
            shapes=shapes,
            notes=data.get("notes", ""),
            schema_version=data.get("schema_version", 1),
        )
