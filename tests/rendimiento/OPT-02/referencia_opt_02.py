"""Copia literal del método base suministrado, para comparar regresiones.
No sustituir por una segunda implementación optimizada: es el oráculo original.
"""
from itertools import combinations

def construir_base_original(self, *, geoms, factor_ids, bounds, n: int):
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

