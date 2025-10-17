# data/utils_qt.py
from PyQt5.QtGui import QPainterPath
from typing import List, Tuple

Point = Tuple[float, float]

def path_to_points(path: QPainterPath) -> List[Point]:
    pts: List[Point] = []
    for i in range(path.elementCount()):
        e = path.elementAt(i)
        pts.append((float(e.x), float(e.y)))
    return pts
