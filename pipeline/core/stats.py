"""Small statistics the builders share."""

from __future__ import annotations


def percentile(values: list, q: float):
    """Nearest-rank percentile, q in 0–100 (0 for no values)."""
    if not values:
        return 0
    s = sorted(values)
    return s[max(0, min(len(s) - 1, round(q / 100 * (len(s) - 1))))]
