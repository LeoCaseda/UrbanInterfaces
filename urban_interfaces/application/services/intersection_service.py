from dataclasses import dataclass
from itertools import combinations
from typing import List, Optional, Dict, Iterable, Any

from shapely.geometry import LineString
from shapely.ops import unary_union, polygonize

from ...core.models.intersection_model import IntersectionModel
from ...core.registries.factor_registry import FactorRegistry


@dataclass
class ComputedIntersection:
    """
    Resultado de una intersección ya calculada.
    - model: modelo lógico de la intersección
    - geom: geometría shapely exclusiva
    - order: orden de superposición (2, 3, 4, ...)
    """
    model: IntersectionModel
    geom: Any
    order: int


class IntersectionService:
    """
    Servicio encargado de:
    - filtrar figuras válidas
    - convertir items a geometría shapely
    - calcular intersecciones base
    - volverlas exclusivas
    - construir IntersectionModel

    No dibuja nada.
    No usa scene.addItem().
    """

    def __init__(self, *, max_order: int = 9, min_area: float = 1.0, min_component_area: float = 1.0):
        self.max_order = int(max_order)
        self.min_area = float(min_area)
        self.min_component_area = float(min_component_area)

    # ============================================================
    # API pública
    # ============================================================
    def compute_exclusive_intersections(
        self,
        items: Iterable[Any],
        factor_registry: FactorRegistry,
        *,
        scene=None,
    ) -> List[ComputedIntersection]:
        """
        Calcula intersecciones exclusivas a partir de una colección de items.

        Parameters
        ----------
        items : iterable
            Lista de shapes/items de la vista.
        factor_registry : FactorRegistry
            Registro de factores.
        scene : opcional
            Si se pasa, se usa para filtrar items que sigan en esa escena.
        iteration : int | None
            Iteración actual de simulación, para guardarla en IntersectionModel.

        Returns
        -------
        list[ComputedIntersection]
        """
        valid_items = self._filter_valid_items(
            items,
            factor_registry=factor_registry,
            scene=scene,
        )
        n = len(valid_items)
        if n < 2:
            return []

        item_to_factor_id = self._build_item_to_factor_id(valid_items, factor_registry)
        geoms, factor_ids, bounds = self._precompute_geoms(valid_items, item_to_factor_id)

        base_geoms, base_meta = self._build_base_intersections(
            geoms=geoms,
            factor_ids=factor_ids,
            bounds=bounds,
            n=n,
        )
        if not base_geoms:
            return []

        exclusive_geoms = self._make_exclusive(base_geoms)
        if not exclusive_geoms:
            return []

        results = self._build_models(
            exclusive_geoms=exclusive_geoms,
            base_meta=base_meta,
            factor_registry=factor_registry,
        )
        return results

    # ============================================================
    # 1) Filtrado de items válidos
    # ============================================================
    def _filter_valid_items(
        self,
        items: Iterable[Any],
        factor_registry: FactorRegistry,
        scene=None,
    ) -> List[Any]:
        """
        Filtra únicamente por pertenencia lógica al proyecto/escenario.

        IMPORTANTE:
        ``QGraphicsItem.isVisible()`` NO participa de esta decisión. La
        visibilidad pertenece a la capa de presentación y puede cambiar por
        filtros de Main_Frame. Ocultar una figura para analizar resultados no
        debe borrar esa figura ni sus interfases del modelo lógico.

        Una figura participa si:
        - existe y sigue perteneciendo a la escena indicada;
        - dispone de geometría;
        - tiene un FactorModel asociado;
        - el factor está lógicamente activo (alive=True).

        De este modo:
            filtro visual != participación en el cálculo.
        """
        valid_items = []

        for s in items:
            try:
                if s is None:
                    continue

                if scene is not None and s.scene() != scene:
                    continue

                if not hasattr(s, "path"):
                    continue

                # Resolver el FactorModel sin depender de la visibilidad Qt.
                model = None

                try:
                    model = factor_registry.get_by_item(s)
                except Exception:
                    model = None

                if model is None:
                    try:
                        fid = s.get_id() if hasattr(s, "get_id") else None
                        if fid is not None:
                            model = factor_registry.get(int(fid))
                    except Exception:
                        model = None

                # Una figura sin modelo no puede formar una interfase válida.
                if model is None:
                    continue

                # alive=False sí es estado lógico, por lo que deja de participar.
                if not bool(getattr(model, "alive", True)):
                    continue

                valid_items.append(s)

            except RuntimeError:
                continue
            except Exception:
                continue

        return valid_items

    # ============================================================
    # 2) Item -> factor_id
    # ============================================================
    def _build_item_to_factor_id(self, items: List[Any], factor_registry: FactorRegistry) -> Dict[Any, Optional[int]]:
        item_to_factor_id: Dict[Any, Optional[int]] = {}

        for it in items:
            fid = None

            # Camino principal: registry.get_by_item(item)
            try:
                fm = factor_registry.get_by_item(it)
                if fm is not None:
                    fid = int(fm.factor_id)
            except Exception:
                pass

            # Fallback: get_id() del item
            if fid is None:
                try:
                    if hasattr(it, "get_id"):
                        raw = it.get_id()
                        if raw is not None:
                            fid = int(raw)
                except Exception:
                    fid = None

            item_to_factor_id[it] = fid

        return item_to_factor_id

    # ============================================================
    # 3) Conversión a shapely
    # ============================================================
    def _item_to_shapely(self, item: Any):
        """
        Convierte un EditablePathItem a región shapely robusta.
        """
        try:
            path = item.path()
            path_scene = item.mapToScene(path)
            poly_qt = path_scene.toFillPolygon()

            if poly_qt.size() < 3:
                return None

            coords = [(p.x(), p.y()) for p in poly_qt]
            if not coords:
                return None

            if coords[0] != coords[-1]:
                coords.append(coords[0])

            line = LineString(coords)
            if line.is_empty:
                return None

            noded = unary_union(line)

            faces = [
                p for p in polygonize(noded)
                if p is not None and not p.is_empty and p.area > 0
            ]
            if not faces:
                return None

            big_faces = [p for p in faces if p.area >= self.min_component_area]

            if not big_faces:
                biggest = max(faces, key=lambda p: p.area)
                big_faces = [biggest]

            geom = unary_union(big_faces)

            if geom.is_empty:
                return None

            return geom

        except Exception:
            return None

    def _precompute_geoms(self, items: List[Any], item_to_factor_id: Dict[Any, Optional[int]]):
        geoms = []
        factor_ids = []
        bounds = []

        for it in items:
            g = self._item_to_shapely(it)
            g_ok = g if g is not None and not g.is_empty else None
            geoms.append(g_ok)
            factor_ids.append(item_to_factor_id.get(it))
            bounds.append(g_ok.bounds if g_ok else None)

        return geoms, factor_ids, bounds

    # ============================================================
    # 4) Intersecciones base
    # ============================================================
    @staticmethod
    def _bounds_intersect(b1, b2) -> bool:
        if b1 is None or b2 is None:
            return False
        return not (b1[2] < b2[0] or b2[2] < b1[0] or b1[3] < b2[1] or b2[3] < b1[1])

    def _build_base_intersections(self, *, geoms, factor_ids, bounds, n: int):
        base_geoms = {}
        base_meta = {}

        max_order = min(self.max_order, n)

        for k in range(2, max_order + 1):
            for comb in combinations(range(n), k):

                # pruning por bounds
                ok = True
                for i in range(len(comb)):
                    for j in range(i + 1, len(comb)):
                        if not self._bounds_intersect(bounds[comb[i]], bounds[comb[j]]):
                            ok = False
                            break
                    if not ok:
                        break
                if not ok:
                    continue

                inter = geoms[comb[0]]
                if inter is None:
                    continue

                empty = False
                for idx in comb[1:]:
                    g = geoms[idx]
                    if g is None:
                        empty = True
                        break

                    inter = inter.intersection(g)
                    if not inter.is_valid:
                        inter = inter.buffer(0)

                    if inter.is_empty:
                        empty = True
                        break

                if empty or inter.is_empty:
                    continue

                try:
                    if inter.area < self.min_area:
                        continue
                except Exception:
                    pass

                parent_ids = [factor_ids[i] for i in comb]
                if any(pid is None for pid in parent_ids):
                    continue

                key = frozenset(comb)
                base_geoms[key] = inter
                base_meta[key] = {
                    "parent_ids": [int(x) for x in parent_ids],
                    "order": int(k),
                }

        return base_geoms, base_meta

    # ============================================================
    # 5) Exclusividad
    # ============================================================
    def _make_exclusive(self, base_geoms: Dict[frozenset, Any]) -> Dict[frozenset, Any]:
        exclusive_geoms = {}
        by_size = {}

        for kset in base_geoms:
            by_size.setdefault(len(kset), []).append(kset)

        max_k = max(by_size.keys()) if by_size else 0

        for key in sorted(base_geoms.keys(), key=lambda s: len(s), reverse=True):
            geom = base_geoms[key]
            k = len(key)

            supersets = []
            for kk in range(k + 1, max_k + 1):
                for sup in by_size.get(kk, []):
                    if key.issubset(sup):
                        gsup = base_geoms.get(sup)
                        if gsup is not None and not gsup.is_empty:
                            supersets.append(gsup)

            if supersets:
                try:
                    geom = geom.difference(unary_union(supersets))
                    if not geom.is_valid:
                        geom = geom.buffer(0)
                except Exception:
                    pass

            if geom.is_empty:
                continue

            try:
                if geom.area < self.min_area:
                    continue
            except Exception:
                pass

            exclusive_geoms[key] = geom

        return exclusive_geoms

    # ============================================================
    # 6) Construcción de modelos
    # ============================================================
    def _build_models(
        self,
        *,
        exclusive_geoms: Dict[frozenset, Any],
        base_meta: Dict[frozenset, Dict[str, Any]],
        factor_registry: FactorRegistry,
    ) -> List[ComputedIntersection]:
        results: List[ComputedIntersection] = []

        for key, geom in exclusive_geoms.items():
            meta = base_meta[key]
            order = int(meta["order"])
            parent_ids = sorted(int(x) for x in meta["parent_ids"])

            parent_models = []

            for fid in parent_ids:
                try:
                    fm = factor_registry.get(fid)

                    if fm is not None:
                        parent_models.append(fm)

                except Exception:
                    pass

            if len(parent_models) < 2:
                continue

            area_val = 0.0
            try:
                area_val = float(getattr(geom, "area", 0.0) or 0.0)
            except Exception:
                area_val = 0.0

            model = IntersectionModel.build(
                parent_models,
                exclusive=True,
                order=order,
                area=area_val,
                iteration=0,
            )

            results.append(
                ComputedIntersection(
                    model=model,
                    geom=geom,
                    order=order,
                )
            )

        return results