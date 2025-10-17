# data/storage.py
from __future__ import annotations
import json
import shutil
import tempfile
from pathlib import Path
from typing import Iterable, Protocol, Optional

from .models import Project

class ProjectStore(Protocol):
    """Interfaz estable para persistencia de proyectos."""
    def save(self, project: Project) -> None: ...
    def load(self, project_id: str) -> Project: ...
    def delete(self, project_id: str) -> None: ...
    def list(self) -> Iterable[Project]: ...

class JsonProjectStore:
    """
    Backend JSON simple con escritura atómica y un índice ligero.
    Estructura:
      root/
        index.json
        <project_id>.json
    """
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        if not self.index_path.exists():
            self._write_atomic(self.index_path, {"projects": []})

    # ---------- Helpers ----------
    def _project_path(self, pid: str) -> Path:
        return self.root / f"{pid}.json"

    @staticmethod
    def _read_json(path: Path) -> dict:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def _write_atomic(path: Path, data: dict) -> None:
        tmp = tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8")
        try:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
            tmp.close()
            shutil.move(tmp.name, path)
        finally:
            try:
                Path(tmp.name).unlink(missing_ok=True)
            except Exception:
                pass

    def _upsert_index(self, p: Project) -> None:
        idx = self._read_json(self.index_path)
        items = {it["id"]: it for it in idx.get("projects", [])}
        items[p.id] = {
            "id": p.id,
            "name": p.name,
            "created_at": p.created_at,
            "updated_at": p.updated_at,
        }
        self._write_atomic(self.index_path, {"projects": list(items.values())})

    def _remove_index(self, pid: str) -> None:
        idx = self._read_json(self.index_path)
        idx["projects"] = [it for it in idx.get("projects", []) if it["id"] != pid]
        self._write_atomic(self.index_path, idx)

    # ---------- API ----------
    def save(self, project: Project) -> None:
        project.touch()
        self._write_atomic(self._project_path(project.id), project.to_dict())
        self._upsert_index(project)

    def load(self, project_id: str) -> Project:
        data = self._read_json(self._project_path(project_id))
        return Project.from_dict(data)

    def delete(self, project_id: str) -> None:
        self._project_path(project_id).unlink(missing_ok=True)
        self._remove_index(project_id)

    def list(self) -> Iterable[Project]:
        idx = self._read_json(self.index_path)
        # Ordenado por última modificación (desc)
        for it in sorted(idx.get("projects", []), key=lambda x: x["updated_at"], reverse=True):
            # Cabecera sin shapes para listados rápidos
            yield Project(
                name=it["name"],
                id=it["id"],
                created_at=it.get("created_at"),
                updated_at=it.get("updated_at"),
                shapes=[],
            )
