"""Douglas-Peucker line simplification (standard library only), for rings and lines in any planar units."""

from __future__ import annotations

import math


def simplify(pts: list[tuple], eps: float) -> list[tuple]:
    """Douglas-Peucker on an open polyline (iterative). Fewer than 4 points come back unchanged.

    A closed ring (first point == last point) works too: the first far point splits it. Same algorithm as
    pipeline/build/simple.py's simplify().
    """
    if len(pts) < 4:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    todo = [(0, len(pts) - 1)]
    while todo:
        a, b = todo.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        far, far_i = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / length if length else math.hypot(px - ax, py - ay)
            if d > far:
                far, far_i = d, i
        if far > eps:
            keep[far_i] = True
            todo += [(a, far_i), (far_i, b)]
    return [p for p, k in zip(pts, keep) if k]
