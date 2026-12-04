"""What the workbooks of MITECO's Anuario de Estadística Forestal (AEF) share: the spellings of the provinces in their
sheets and how a cell says it has no figure. Read by miteco_caza (caza.py) and miteco_repoblaciones
(repoblaciones.py); DECISIONS A276.
"""

from __future__ import annotations

# Each spelling the AEF sheets use (2016-2024 files) → INE province code (provinces.PROVINCES). A name not here fails
# the source that reads it: add the spelling, never guess it. "huelva" is the 2020 planting sheet's.
PROVINCE_CODES = {
    "Álava": "01", "Araba": "01", "Albacete": "02", "Alicante": "03", "Almería": "04", "Ávila": "05",
    "Badajoz": "06", "Baleares": "07", "Barcelona": "08", "Burgos": "09", "Cáceres": "10", "Cádiz": "11",
    "Castellón": "12", "Ciudad Real": "13", "Córdoba": "14", "La Coruña": "15", "A Coruña": "15", "Cuenca": "16",
    "Gerona": "17", "Girona": "17", "Granada": "18", "Guadalajara": "19", "Guipúzcoa": "20", "Guipuzcoa": "20",
    "Gipuzkoa": "20", "Huelva": "21", "huelva": "21", "Huesca": "22", "Jaén": "23", "León": "24", "Lérida": "25",
    "Lleida": "25", "La Rioja": "26", "Lugo": "27", "Madrid": "28", "Málaga": "29", "Murcia": "30", "Navarra": "31",
    "Orense": "32", "Ourense": "32", "Asturias": "33", "Palencia": "34", "Las Palmas": "35", "Pontevedra": "36",
    "Salamanca": "37", "Tenerife": "38", "Santa Cruz de Tenerife": "38", "S.C. Tenerife": "38", "Cantabria": "39",
    "Segovia": "40", "Sevilla": "41", "Soria": "42", "Tarragona": "43", "Teruel": "44", "Toledo": "45",
    "Valencia": "46", "Valladolid": "47", "Vizcaya": "48", "Bizkaia": "48", "Zamora": "49", "Zaragoza": "50",
    "Ceuta": "51", "Melilla": "52",
}
NO_FIGURE = {"…", "...", "s.d."}  # what the sheets write where a figure is not available


def is_blank(cell: str | None) -> bool:
    """An empty cell: a sheet leaves out what it has nothing to put."""
    return cell is None or not str(cell).strip()


def cell_ha(cell: str | None) -> float | None:
    """A cell's hectares, or None where it has no figure (empty, "…" or "s.d."). Whether an empty cell means zero
    depends on its row, so the caller decides that."""
    if is_blank(cell) or cell.strip() in NO_FIGURE:
        return None
    return float(cell)
