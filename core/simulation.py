
from typing import List

def run_step(progress: int) -> int:
    """Simula un paso y devuelve el nuevo valor de progreso (0-100)."""
    return min(100, progress + 1)

def compute_nia(values: List[float]) -> float:
    """Calcula un valor NIA simple (promedio)."""
    if not values:
        return 0.0
    return sum(values) / len(values)
