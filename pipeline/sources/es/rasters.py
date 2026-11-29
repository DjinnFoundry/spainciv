"""The two lon/lat windows Spain's GeoTIFF sources keep (the wind atlas, PVGIS): the peninsula with the Balearic
Islands, Ceuta and Melilla, and the Canary Islands. Shared by global_wind_atlas.py and pvgis_irradiacion.py so both
interims have the same shape (docs/DATA_CONTRACTS.md, "Spain's energy lenses")."""

from __future__ import annotations

from pathlib import Path

from ...core import tiff

WINDOWS = {  # name → (west, south, east, north), degrees
    "peninsula": (-9.4, 35.1, 4.4, 43.9),
    "canarias": (-18.2, 27.6, -13.3, 29.5),
}


def windows(path: Path, level: int, digits: int, boxes: dict[str, tuple] = WINDOWS) -> list[dict]:
    """Each window of `boxes` read from image `level` of the GeoTIFF, values rounded to `digits` (0 = whole numbers);
    nodata and NaN are null."""
    out = []
    for name, box in boxes.items():
        w = tiff.read_window(path, level, *box)
        w["values"] = [None if v is None else (round(v) if digits == 0 else round(v, digits)) for v in w["values"]]
        out.append({"name": name, **{k: round(w[k], 9) if isinstance(w[k], float) else w[k] for k in w}})
    return out
