from dataclasses import dataclass
from typing import List, Optional, Dict, Iterable, Any

from shapely.geometry import GeometryCollection, LineString, MultiLineString, Point
from shapely.ops import unary_union, polygonize, substring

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
            valid_items=valid_items,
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
        """Intersecciones base: ampliación incremental con poda por AABB y área.

        Equivalente a enumerar combinations(range(n), k), pero solo extiende
        una tupla cuando todas sus intersecciones prefijas tienen área válida.
        El orden de inserción se conserva: k creciente y tuplas lexicográficas.

        No se cambia min_area, el uso de buffer(0), ni la exclusividad.
        En escenas densas, el número de interfases puede crecer igualmente
        de forma combinatoria: esta optimización no modifica max_order.
        """
        base_geoms = {}
        base_meta = {}
        max_order = min(self.max_order, n)
        if max_order < 2:
            return base_geoms, base_meta

        # Grafo de candidatos: una arista solo si las envolventes se tocan
        # o superponen, exactamente con _bounds_intersect de la versión base.
        # No modificamos la interpretación de min_area ni de las tangencias.
        eligible = [i for i in range(n)
                    if geoms[i] is not None and factor_ids[i] is not None]
        adjacent = {i: set() for i in eligible}
        for p, i in enumerate(eligible):
            for j in eligible[p + 1:]:
                if self._bounds_intersect(bounds[i], bounds[j]):
                    adjacent[i].add(j)

        # El orden de las tuplas coincide con itertools.combinations: primero
        # (0,1), (0,2), ...; las extensiones se ordenan por índice creciente.
        # La geometría de cada prefijo utiliza la misma secuencia de GEOS.
        current = []
        for p, i in enumerate(eligible):
            for j in eligible[p + 1:]:
                if j not in adjacent[i]:
                    continue
                inter = geoms[i].intersection(geoms[j])
                if not inter.is_valid:
                    inter = inter.buffer(0)
                if inter.is_empty:
                    continue
                try:
                    if inter.area < self.min_area:
                        continue
                except Exception:
                    pass

                comb = (i, j)
                current.append((comb, inter))
                key = frozenset(comb)
                base_geoms[key] = inter
                base_meta[key] = {
                    "parent_ids": [int(factor_ids[i]), int(factor_ids[j])],
                    "order": 2,
                }

        for order in range(3, max_order + 1):
            following = []
            for comb, prefix_geom in current:
                # Cada nuevo factor debe intersecar las envolventes de TODOS
                # los padres anteriores; si no, el conjunto es imposible.
                candidates = set(adjacent[comb[0]])
                for i in comb[1:]:
                    candidates.intersection_update(adjacent[i])
                    if not candidates:
                        break

                for j in sorted(k for k in candidates if k > comb[-1]):
                    inter = prefix_geom.intersection(geoms[j])
                    if not inter.is_valid:
                        inter = inter.buffer(0)
                    if inter.is_empty:
                        continue
                    try:
                        if inter.area < self.min_area:
                            continue
                    except Exception:
                        pass

                    new_comb = (*comb, j)
                    following.append((new_comb, inter))
                    key = frozenset(new_comb)
                    base_geoms[key] = inter
                    base_meta[key] = {
                        "parent_ids": [int(factor_ids[idx]) for idx in new_comb],
                        "order": order,
                    }
            current = following
            if not current:
                break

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
    # 5.1) Borde derivado de las interfases
    # ============================================================
    @staticmethod
    def _iter_line_geometries(geom):
        """Itera únicamente componentes lineales no vacíos de una geometría."""
        if geom is None or getattr(geom, "is_empty", True):
            return

        if isinstance(geom, LineString):
            if geom.length > 0:
                yield geom
            return

        if isinstance(geom, MultiLineString):
            for g in geom.geoms:
                if g is not None and not g.is_empty and g.length > 0:
                    yield g
            return

        if isinstance(geom, GeometryCollection):
            for g in geom.geoms:
                yield from IntersectionService._iter_line_geometries(g)

    @staticmethod
    def _unique_sorted_positions(values, eps: float = 1e-7):
        vals = sorted(float(v) for v in values)
        out = []
        for v in vals:
            if not out or abs(v - out[-1]) > eps:
                out.append(v)
        return out

    def _factor_boundary_sources(self, item, factor_registry: FactorRegistry):
        """
        Convierte el borde visual de un factor en fuentes lineales con
        procedencia y valor de borde.
        """
        if item is None or not hasattr(item, "boundary_segments_scene"):
            return []

        try:
            fid = item.get_id() if hasattr(item, "get_id") else None
            if fid is None:
                return []
            fid = int(fid)
        except Exception:
            return []

        model = None
        try:
            model = factor_registry.get(fid)
        except Exception:
            pass

        if model is None or not bool(getattr(model, "alive", True)):
            return []

        out = []
        for data in item.boundary_segments_scene():
            try:
                a = data.get("a")
                b = data.get("b")
                line = LineString([a, b])
                if line.is_empty or line.length <= 1e-9:
                    continue

                out.append({
                    "factor_id": fid,
                    "base_segment_index": int(data.get("base_segment_index", 0)),
                    "visual_segment_index": int(data.get("visual_segment_index", 0)),
                    "edge_value": float(data.get("edge_value", 0.0)),
                    "line": line,
                })
            except Exception:
                continue

        return out

    @staticmethod
    def _resolve_boundary_edge_value(sources, zero_tol: float = 1e-12):
        """
        Resuelve el valor de borde heredado por un tramo de interfase.

        Regla acordada para el modelo:
        - los valores 0 no constituyen un aporte y se excluyen del cálculo;
        - con un único aporte no nulo, se hereda ese valor;
        - con dos aportes no nulos, se promedian ambos;
        - con más de dos, se conservan los dos de mayor valor absoluto y
          se promedian, manteniendo siempre sus signos originales;
        - los empates en valor absoluto se resuelven de forma determinista
          por factor_id y luego por índice de segmento base.

        Se devuelven por separado los aportes no nulos y los dominantes para
        conservar trazabilidad. Un resultado efectivo 0 puede provenir tanto
        de ausencia de aportes como de la neutralización de dos aportes reales.
        """
        contributing = []

        for src in sources or []:
            try:
                value = float(src.get("edge_value", 0.0))
            except Exception:
                value = 0.0

            if abs(value) <= float(zero_tol):
                continue

            contributing.append(src)

        ranked = sorted(
            contributing,
            key=lambda src: (
                -abs(float(src.get("edge_value", 0.0))),
                int(src.get("factor_id", 0)),
                int(src.get("base_segment_index", 0)),
            ),
        )

        dominant = ranked[:2]

        if not dominant:
            effective = 0.0
        elif len(dominant) == 1:
            effective = float(dominant[0].get("edge_value", 0.0))
        else:
            effective = (
                float(dominant[0].get("edge_value", 0.0))
                + float(dominant[1].get("edge_value", 0.0))
            ) / 2.0

        return contributing, dominant, float(effective)

    def _derive_boundary_segments(self, geom, *, parent_items, factor_registry):
        """
        Deriva el borde de una interfase desde los bordes de sus factores padres.

        Reglas:
        - cada subtramo conserva todas sus fuentes (factor + segmento base);
        - los valores 0 se conservan para trazabilidad, pero no aportan;
        - con más de dos aportes se seleccionan los dos de mayor |valor|;
        - el valor efectivo es el único aporte o el promedio de los dos
          aportes dominantes, conservando sus signos;
        - el borde se parte cuando cambia el conjunto de fuentes;
        - segmentos sin borde padre directo quedan neutros (valor 0);
        - el resultado es runtime y se recalcula junto con la intersección.
        """
        if geom is None or getattr(geom, "is_empty", True):
            return []

        source_segments = []
        for item in parent_items or []:
            source_segments.extend(
                self._factor_boundary_sources(item, factor_registry)
            )

        boundary = getattr(geom, "boundary", None)
        if boundary is None or boundary.is_empty:
            return []

        # Las geometrías de interfase se construyen a partir de los mismos
        # puntos que estos bordes, por lo que la coincidencia normal es exacta.
        # La tolerancia solo absorbe ruido numérico mínimo de Shapely.
        match_tol = 1e-6
        min_piece = 1e-7

        derived = []

        for component in self._iter_line_geometries(boundary):
            comp_len = float(component.length)
            if comp_len <= min_piece:
                continue

            cut_positions = [0.0, comp_len]

            # Los extremos de toda coincidencia padre/interfase son puntos de
            # corte potenciales. Así el tramo cambia justo donde cambia la fuente.
            for src in source_segments:
                try:
                    overlap = component.intersection(src["line"])
                except Exception:
                    continue

                for line_part in self._iter_line_geometries(overlap):
                    coords = list(line_part.coords)
                    if len(coords) < 2:
                        continue
                    try:
                        cut_positions.append(
                            float(component.project(Point(coords[0])))
                        )
                        cut_positions.append(
                            float(component.project(Point(coords[-1])))
                        )
                    except Exception:
                        pass

            cut_positions = self._unique_sorted_positions(cut_positions)

            component_pieces = []

            for a_pos, b_pos in zip(cut_positions, cut_positions[1:]):
                if (b_pos - a_pos) <= min_piece:
                    continue

                try:
                    piece = substring(component, a_pos, b_pos)
                except Exception:
                    continue

                if not isinstance(piece, LineString) or piece.is_empty:
                    continue

                piece_len = float(piece.length)
                if piece_len <= min_piece:
                    continue

                sources_here = []

                for src in source_segments:
                    try:
                        # Primero coincidencia lineal exacta.
                        ov = piece.intersection(src["line"])
                        ov_len = sum(
                            float(g.length)
                            for g in self._iter_line_geometries(ov)
                        )

                        # Fallback muy pequeño para ruido de precisión.
                        if ov_len + match_tol < piece_len:
                            mid = piece.interpolate(0.5, normalized=True)
                            if src["line"].distance(mid) > match_tol:
                                continue
                        elif ov_len <= min_piece:
                            continue

                        sources_here.append(src)
                    except Exception:
                        continue

                # Una misma fuente lógica no debe contarse varias veces porque
                # Chaikin haya producido varios tramos visuales.
                unique_sources = {}
                for src in sources_here:
                    key = (
                        int(src["factor_id"]),
                        int(src["base_segment_index"]),
                    )
                    unique_sources[key] = src

                clean_sources = []
                for key in sorted(unique_sources):
                    src = unique_sources[key]
                    clean_sources.append({
                        "factor_id": int(src["factor_id"]),
                        "base_segment_index": int(src["base_segment_index"]),
                        "edge_value": float(src["edge_value"]),
                    })

                contributing_sources, dominant_sources, effective = (
                    self._resolve_boundary_edge_value(clean_sources)
                )

                points = [
                    (float(x), float(y))
                    for x, y in piece.coords
                ]

                signature = tuple(
                    (
                        src["factor_id"],
                        src["base_segment_index"],
                        round(float(src["edge_value"]), 12),
                    )
                    for src in clean_sources
                )

                # Fusionar piezas consecutivas que tienen exactamente la misma
                # procedencia para no fragmentar innecesariamente el borde.
                if component_pieces and component_pieces[-1]["_signature"] == signature:
                    prev = component_pieces[-1]
                    if prev["points"] and points:
                        px, py = prev["points"][-1]
                        qx, qy = points[0]
                        if (px - qx) ** 2 + (py - qy) ** 2 <= match_tol ** 2:
                            prev["points"].extend(points[1:])
                            continue

                component_pieces.append({
                    "points": points,
                    # Todas las fuentes se conservan para trazabilidad,
                    # incluidos los valores 0 (que no aportan al cálculo).
                    "sources": clean_sources,
                    "contributing_sources": [
                        dict(src) for src in contributing_sources
                    ],
                    "dominant_sources": [
                        dict(src) for src in dominant_sources
                    ],
                    "effective_value": float(effective),
                    "source_count": int(len(clean_sources)),
                    "contributing_source_count": int(len(contributing_sources)),
                    "dominant_source_count": int(len(dominant_sources)),
                    "_signature": signature,
                })

            for seg in component_pieces:
                seg.pop("_signature", None)
                derived.append(seg)

        return derived

    # ============================================================
    # 6) Construcción de modelos
    # ============================================================
    def _build_models(
        self,
        *,
        exclusive_geoms: Dict[frozenset, Any],
        base_meta: Dict[frozenset, Dict[str, Any]],
        factor_registry: FactorRegistry,
        valid_items: List[Any],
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

            # --------------------------------------------------------
            # Borde derivado de la interfase
            # --------------------------------------------------------
            # No se persiste: se reconstruye siempre a partir de la geometría
            # actual y de los valores de borde actuales de los factores padres.
            try:
                parent_items = [valid_items[i] for i in sorted(key)]
                boundary_segments = self._derive_boundary_segments(
                    geom,
                    parent_items=parent_items,
                    factor_registry=factor_registry,
                )
            except Exception:
                boundary_segments = []

            # Atributo runtime deliberadamente fuera del esquema persistente.
            model.boundary_segments = boundary_segments

            results.append(
                ComputedIntersection(
                    model=model,
                    geom=geom,
                    order=order,
                )
            )

        return results