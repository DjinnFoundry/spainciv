"""Crops and irrigation on Spain's farms: the INE's Censo Agrario 2020 by agricultural comarca.

Table 51128 ("Distribución general de la SAU por tamaño de la explotación según SAU") gives the hectares of every crop
item of the census questionnaire (93 labels, from «SAU» down to «1.3.8.3.3 Otros vinos») for Spain, its communities,
provinces and 326 agricultural comarcas; table 51131 gives the irrigable area of each comarca (open-air land the holding
could irrigate with its usual water and equipment, methodology §5.17). Only the rows of all holdings are read: the
tables also split every figure by the holding's size. Ceuta and Melilla are secret ("..") and stay null.

The labels are kept exactly as INE writes them, and keyed by the whole label: INE's numbering is irregular
(«1.1.5.3.1 Girasol» hangs from «1.1.5.2 Cultivos oleaginosos» and tobacco is «1.1.5.3. Tabaco»), so the code alone does
not say where an item belongs. A holding counts in the municipality where most of its land lies (methodology §5.2).
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .ine import LICENSE, TPX_CSV, number, read_rows, split_geo, stream_rows

TABLES = {"sau": 51128, "irrigation": 51131}
ALL_HOLDINGS = "Todas las explotaciones"
AREA = "Superficie (ha.)"
IRRIGABLE = "Superficie regable (ha.)"
SAU = "SAU"
NATION = "Total Nacional"
MIN_COMARCAS = 300  # INE publishes 326; fewer means the table changed shape
TOLERANCE = 0.001  # the comarcas' SAU must add up to Spain's within 0.1 % (INE rounds each figure)


def comarca_code(label: str) -> tuple[str | None, str]:
    """'0401 Los Vélez' → ('0401', 'Los Vélez'); a nation, community or province row → (None, name)."""
    code, name = split_geo(label)
    return (code, name) if code and len(code) == 4 else (None, name)


def parse_sau(rows) -> tuple[list[str], dict[str, float | None], dict[str, dict[str, float | None]], dict[str, str]]:
    """Table 51128 → (labels in table order, Spain's hectares by label, comarca → hectares by label, comarca → name).
    A secret value ("..") is None."""
    labels: list[str] = []
    nation: dict[str, float | None] = {}
    comarcas: dict[str, dict[str, float | None]] = {}
    names: dict[str, str] = {}
    for row in rows:
        if len(row) < 5 or row[2].strip() != AREA or row[3].strip() != ALL_HOLDINGS:
            continue
        label = row[1].strip()
        if label not in labels:
            labels.append(label)
        if row[0].strip() == NATION:
            nation[label] = number(row[4])
            continue
        code, name = comarca_code(row[0])
        if code:
            names[code] = name
            comarcas.setdefault(code, {})[label] = number(row[4])
    return labels, nation, comarcas, names


def parse_irrigable(rows) -> tuple[float | None, dict[str, float | None]]:
    """Table 51131 → (Spain's irrigable hectares, comarca → irrigable hectares)."""
    nation, comarcas = None, {}
    for row in rows:
        if len(row) < 4 or row[1].strip() != ALL_HOLDINGS or row[2].strip() != IRRIGABLE:
            continue
        if row[0].strip() == NATION:
            nation = number(row[3])
            continue
        code, _ = comarca_code(row[0])
        if code:
            comarcas[code] = number(row[3])
    return nation, comarcas


def tidy(labels: list[str], nation: dict, comarcas: dict, names: dict, irrigable_nation, irrigable: dict) -> dict:
    """The interim payload; fails if the comarcas are too few or their SAU misses Spain's by more than TOLERANCE."""
    if len(comarcas) < MIN_COMARCAS:
        raise RuntimeError(f"Censo Agrario table {TABLES['sau']}: only {len(comarcas)} comarcas")
    if nation.get(SAU) is None or irrigable_nation is None:
        raise RuntimeError("Censo Agrario: no national SAU or irrigable area")
    total = sum(c.get(SAU) or 0 for c in comarcas.values())
    if abs(total - nation[SAU]) > TOLERANCE * nation[SAU]:
        raise RuntimeError(f"Censo Agrario: the comarcas add up to {total:,.0f} ha of SAU, Spain has {nation[SAU]:,.0f}")
    missing = sorted(set(comarcas) - set(irrigable))
    if missing:
        raise RuntimeError(f"Censo Agrario table {TABLES['irrigation']}: no irrigable area for comarcas {missing}")
    out = {}
    for code in sorted(comarcas):
        ha = comarcas[code]
        secret = ha.get(SAU) is None
        out[code] = {"name": names[code],
                     "ha": None if secret else {k: v for k, v in ha.items() if v},
                     "irrigable": irrigable[code]}
    return {"vintage": "Censo Agrario 2020 (INE)", "_files": [f"{t}.csv" for t in TABLES.values()], "labels": labels,
            "nation": {"ha": nation, "irrigable": irrigable_nation}, "comarcas": out}


class IneCensoCultivos(Source):
    info = SourceInfo(
        id="ine_censo_cultivos",
        title="Censo Agrario 2020: hectares of each crop (table 51128) and irrigable area (table 51131) by agricultural "
        "comarca",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxi/Tabla.htm?tpx=51128&L=0",
        license=LICENSE,
        description="Utilised agricultural area (SAU) of every crop of the census (cereals, olive groves, vineyards, "
        "citrus, greenhouses…) and the irrigable area, for Spain and its 326 agricultural comarcas, campaign October "
        "2019 to September 2020. A holding counts in the municipality where most of its land lies. Ceuta and Melilla "
        "are statistical secrets.",
        used_for=["Crops lens", "Irrigation lens", "Land advisor", "Wheat and Cotton of the Unciv map", "Three cities game: recetario"],
    )

    def fetch(self, force=False):
        for table in TABLES.values():
            self.download(TPX_CSV.format(table=table), f"{table}.csv", force=force)

    def process(self):
        labels, nation, comarcas, names = parse_sau(stream_rows(self.raw_dir / f"{TABLES['sau']}.csv"))
        irrigable_nation, irrigable = parse_irrigable(read_rows(self.raw_dir / f"{TABLES['irrigation']}.csv"))
        return tidy(labels, nation, comarcas, names, irrigable_nation, irrigable)
