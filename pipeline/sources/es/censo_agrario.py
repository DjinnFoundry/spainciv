"""Spain's farm livestock: the INE's Censo Agrario 2020 by agricultural comarca.

Table 51175 gives, for each of the INE's 326 agricultural comarcas, the holdings, heads and livestock units (UGT) of
eight kinds of stock: cattle, sheep, goats, pigs, poultry, breeding rabbits, beehives and equines (horses, mules and
donkeys). The UGT weigh each animal by the coefficients of Regulation (EU) 2018/1091, annex I (a dairy cow 1, a sheep
or goat 0.1, a sow 0.5, a broiler 0.007). INE's table gives equines and beehives no livestock units (it publishes them
as 0), and holdings that keep only equines are not in the census: it counts 239,990 equines against the 639,000 of the Ministry of Agriculture's
register (REGA, published only by autonomous community), the horses of the countryside without riding centres. The
reference day is 30 September 2020 and a holding counts at its largest parcel. The comarcas are complete (the sum of
the comarcas matches the national row within rounding, ROUNDING) except Ceuta and Melilla, whose cells INE hides: they are kept
with `livestock: null`. The municipal tables (75476-75480) hide a quarter of the municipalities and swap data between
nearby ones, so the comarca is the finest complete geography. Which municipalities make up each comarca comes from
table 75479 (any Censo Agrario table published down to municipalities).
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .ine import LICENSE, TPX_CSV, number, read_rows, split_geo

TABLES = {"livestock": 51175, "municipalities": 75479}
# Table 51175: the kind of stock (column 1) → our id, the holder and datum we keep, and the measures (column 3).
SPECIES = {"1 Bovinos": "bovino", "2 Ovinos": "ovino", "3 Caprinos": "caprino", "4 Porcinos": "porcino",
           "5 Aves de corral": "aves", "6 Conejas madres": "conejas", "7 Colmenas": "colmenas", "8 Equinos": "equinos"}
ALL_HOLDERS, VALUE = "Todas las personalidades jurídicas", "Valor"
MEASURES = {"Explotaciones": "holdings", "Cabezas": "heads", "UGT": "ugt"}
NATIONAL = "Total Nacional"
MIN_COMARCAS = 300
# consistent(): the comarcas may differ from the national row by this share of it plus this many units (INE rounds
# each comarca; the hidden ones are a few farms), and never by more than one unit per comarca. The largest difference
# measured is 15 (sheep and goat UGT); for the 2,808 holdings of breeding rabbits the bound is 22.8.
ROUNDING = (0.001, 20)


class IneCensoAgrario(Source):
    info = SourceInfo(
        id="ine_censo_agrario",
        title="Censo Agrario 2020: livestock holdings, heads and livestock units by agricultural comarca (table 51175) "
        "and the comarca of every municipality (table 75479)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxi/Tabla.htm?tpx=51175&L=0",
        license=LICENSE,
        description="Holdings, heads and livestock units (UGT) of cattle, sheep, goats, pigs, poultry, breeding rabbits, "
        "beehives and equines on agricultural holdings on 30 September 2020, by the INE's agricultural comarcas, and the "
        "municipalities of each comarca. A holding counts at its largest parcel. INE's table gives equines and "
        "beehives no livestock units, and holdings with only equines are not in the census. INE hides the figures of Ceuta and Melilla.",
        used_for=["Livestock lenses", "Horses and cattle of the Unciv map", "Three cities game: recetario"],
    )

    def fetch(self, force=False):
        for table in TABLES.values():
            self.download(TPX_CSV.format(table=table), f"{table}.csv", force=force)

    def process(self):
        comarcas, national = livestock(read_rows(self.raw_dir / f"{TABLES['livestock']}.csv"))
        comarca_of = {}
        for row in read_rows(self.raw_dir / f"{TABLES['municipalities']}.csv"):
            if len(row) >= 5 and row[3] and row[4]:
                comarca_of[split_geo(row[4])[0]] = split_geo(row[3])[0]
        consistent(comarcas, national, set(comarca_of.values()))
        return {"vintage": "Censo Agrario 2020 (INE)", "_files": [f"{t}.csv" for t in TABLES.values()],
                "comarcas": comarcas, "comarca_of": comarca_of}


def livestock(rows: list[list[str]]) -> tuple[dict, dict]:
    """The rows of table 51175 → ({comarca: {"name", "livestock": {species: {holdings, heads, ugt}} or None when INE
    hides every cell}}, the national row {species: {measure: value}}). A comarca with some cells hidden and others not
    fails: its sums would be wrong."""
    cells: dict[str, dict] = {}
    national: dict[str, dict] = {}
    for row in rows:
        if len(row) < 6 or row[1] not in SPECIES or row[2] != ALL_HOLDERS or row[3] not in MEASURES or row[4] != VALUE:
            continue
        species, measure, value = SPECIES[row[1]], MEASURES[row[3]], number(row[5])
        if row[0].strip() == NATIONAL:
            national.setdefault(species, {})[measure] = value
            continue
        code, name = split_geo(row[0])
        if code and len(code) == 4:
            c = cells.setdefault(code, {"name": name, "cells": {}})
            c["cells"].setdefault(species, {})[measure] = value
    comarcas = {}
    for code, c in sorted(cells.items()):
        values = [v for sp in c["cells"].values() for v in sp.values()]
        if all(v is None for v in values):
            comarcas[code] = {"name": c["name"], "livestock": None}
            continue
        if any(v is None for v in values) or set(c["cells"]) != set(SPECIES.values()) \
                or any(set(sp) != set(MEASURES.values()) for sp in c["cells"].values()):
            raise RuntimeError(f"Censo Agrario: comarca {code} {c['name']} has hidden or missing cells: {c['cells']}")
        comarcas[code] = {"name": c["name"], "livestock": {
            sp: {m: int(v) for m, v in sorted(measures.items())} for sp, measures in c["cells"].items()}}
    return comarcas, national


def consistent(comarcas: dict, national: dict, wanted: set[str]) -> None:
    """Fails unless every comarca of the municipalities has rows, there are at least MIN_COMARCAS, and the comarcas
    shown add up to the national row within ROUNDING for every species and measure."""
    missing = sorted(wanted - set(comarcas))
    if missing or len(comarcas) < MIN_COMARCAS:
        raise RuntimeError(f"Censo Agrario: {len(comarcas)} comarcas; no row for {missing}")
    shown = [c["livestock"] for c in comarcas.values() if c["livestock"]]
    for sp in SPECIES.values():
        for m in MEASURES.values():
            total, spain = sum(c[sp][m] for c in shown), (national.get(sp) or {}).get(m)
            if spain is None or abs(total - spain) > min(len(comarcas), ROUNDING[0] * spain + ROUNDING[1]):
                raise RuntimeError(f"Censo Agrario: {sp} {m} of the comarcas add up to {total}, Spain's row {spain}")
