"""Piecewise-linear KIAS → KCAS from calibration points (SQLite child table rows)."""

from __future__ import annotations

from bisect import bisect_right


def kias_to_kcas(kias: float, pairs: list[tuple[float, float]]) -> float:
    """
    Linear interpolation on (kias, kcas) knots. `pairs` must be sorted by KIAS ascending.
    Raises ValueError if kias is outside the knot range or pairs is empty.
    """
    if not pairs:
        raise ValueError("calibration pairs required")
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    if kias < xs[0] or kias > xs[-1]:
        raise ValueError(f"kias {kias} out of calibration range [{xs[0]}, {xs[-1]}]")
    if len(pairs) == 1:
        return float(ys[0])
    i = bisect_right(xs, kias) - 1
    i = max(0, min(i, len(xs) - 2))
    x0, x1 = xs[i], xs[i + 1]
    y0, y1 = ys[i], ys[i + 1]
    if x1 == x0:
        return float(y0)
    t = (kias - x0) / (x1 - x0)
    return float(y0 + t * (y1 - y0))


def kias_to_kcas_delta_bracket(kias: float, pairs: list[tuple[float, float]]) -> float:
    """
    Tabulated calibration: sort by KIAS ascending. Use the smallest tabulated KIAS that is >= `kias`
    (next higher or equal knot). KCAS = kias + (KCAS_knot - KIAS_knot) for that row.
    Below the first knot uses the first row's delta; above the last uses the last row's delta.
    """
    if not pairs:
        raise ValueError("calibration pairs required")
    p = sorted(pairs, key=lambda t: t[0])
    k0, c0 = p[0]
    if kias <= k0:
        return float(kias + (c0 - k0))
    k_last, c_last = p[-1]
    if kias >= k_last:
        return float(kias + (c_last - k_last))
    for k_tab, c_tab in p:
        if k_tab >= kias:
            return float(kias + (c_tab - k_tab))
    return float(kias + (c_last - k_last))
