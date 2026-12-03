"""Population and Housing Census 2021 (INE): main dwellings by the year their building was built, for the lens
«Viviendas anteriores a…» and the panel «¿Aguanta tu casa?» (pipeline/build/spain_sismo.py; DECISIONS F237, E573).

Two of the census's predefined housing tables (tpx, updated 17 August 2023), each with conventional family dwellings
by type (total, main, not main) and building's year of construction in INE's bands (before 1900, 1900-1920,
1921-1940, then by decade to 2011-2020, and «No consta»):

* 59521: Spain, the 19 autonomous communities and the 52 provinces. Communities and provinces share two-digit codes
  («04 Balears, Illes» is the community, «04 Almería» the province; «17 Rioja, La» and «26 Rioja, La»): a row is a
  province's only when its (code, name) is exactly PROVINCES[code]. Exactly 52 must come out.
* 59527: the provincial capitals and the municipalities of more than 50,000 inhabitants (151).

Only main dwellings (vivienda principal, where a household lives) are kept, with the table's total for the fold. «No
consta» is kept apart: the shares are taken over the dwellings with a known year. The census microdata (ANO_CONS in
the 2021 persons file) are not used: a 10 % sample of people without weights, which does not count dwellings.
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from .ine import LICENSE, TPX_CSV, number, read_rows, split_geo
from .provinces import PROVINCES
from .tls import FNMT_COMPONENTES

TABLES = {"provinces": 59521, "municipalities": 59527}
MAIN = "Vivienda principal"
TOTAL = "Total"
NOT_KNOWN = "No consta"
# INE's bands with a year, in order: (label, first year or None, last year).
BANDS = [("Antes de 1900", None, 1899), ("De 1900 a 1920", 1900, 1920), ("De 1921 a 1940", 1921, 1940),
         ("De 1941 a 1950", 1941, 1950), ("De 1951 a 1960", 1951, 1960), ("De 1961 a 1970", 1961, 1970),
         ("De 1971 a 1980", 1971, 1980), ("De 1981 a 1990", 1981, 1990), ("De 1991 a 2000", 1991, 2000),
         ("De 2001 a 2010", 2001, 2010), ("De 2011 a 2020", 2011, 2020)]
LABELS = {label: k for k, (label, _, _) in enumerate(BANDS)}
HOMEPAGES = {k: f"https://www.ine.es/jaxi/Tabla.htm?tpx={t}" for k, t in TABLES.items()}


def is_province(code: str | None, name: str) -> bool:
    """A row of table 59521 is a province's only when its code and name are exactly the province's."""
    return code in PROVINCES and PROVINCES[code][1] == name


def counts() -> dict:
    return {"principal": [0] * len(BANDS), "no_consta": 0, "total": 0}


def read(rows: list[list[str]], geo_col: int, type_col: int, band_col: int, value_col: int, keep) -> dict[str, dict]:
    """{code: counts} of the main dwellings of the rows whose geography `keep(code, name)` accepts ('ES' for Spain);
    the total is INE's own row, so the bands can be checked against it."""
    out: dict[str, dict] = {}
    for row in rows:
        if len(row) <= value_col or row[type_col].strip() != MAIN:
            continue
        code, name = split_geo(row[geo_col])
        key = "ES" if name == "Total Nacional" else code
        if key != "ES" and not keep(code, name):
            continue
        v = number(row[value_col])
        if v is None:
            raise ValueError(f"{row[geo_col]} {row[band_col]}: no value")
        c = out.setdefault(key, counts())
        band = row[band_col].strip()
        if band == TOTAL:
            c["total"] = int(v)
        elif band == NOT_KNOWN:
            c["no_consta"] = int(v)
        elif band in LABELS:
            c["principal"][LABELS[band]] = int(v)
        else:
            raise ValueError(f"unknown band {band!r}")
    for key, c in out.items():
        if sum(c["principal"]) + c["no_consta"] != c["total"]:
            raise ValueError(f"{key}: the bands and «No consta» do not add up to its total {c['total']}")
    return out


class IneCensoViviendas(Source):
    info = SourceInfo(
        id="ine_censo_viviendas",
        title="Population and Housing Census 2021: main dwellings by year of construction of the building (tables 59521 "
        "and 59527)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=HOMEPAGES["provinces"],
        license=LICENSE,
        description="Conventional main dwellings (where a household lives) on 1 January 2021 by the year their "
        "building was built, in INE's bands (before 1900, 1900-1920, 1921-1940, then by decade to 2011-2020), for "
        "Spain and every province (table 59521) and for the provincial capitals and the municipalities of more than "
        "50,000 inhabitants (151, table 59527). The rest of each province is the province minus its listed "
        "municipalities. Dwellings whose year is not known («No consta») are left out of the shares.",
        used_for=["«Viviendas anteriores a…» lens", "«¿Aguanta tu casa?» panel"],
    )

    def _file(self, table: int) -> str:
        return f"{table}.csv"

    def fetch(self, force=False):
        for table in TABLES.values():
            # INE's server sends its certificate without FNMT's intermediate (checked on 3-12-2026)
            self.download(TPX_CSV.format(table=table), self._file(table), force=force, cafile=FNMT_COMPONENTES)

    def process(self):
        prov_rows = read_rows(self.raw_dir / self._file(TABLES["provinces"]))
        muni_rows = read_rows(self.raw_dir / self._file(TABLES["municipalities"]))
        provinces = read(prov_rows, 1, 0, 2, 3, is_province)
        spain = provinces.pop("ES")
        munis = read(muni_rows, 0, 1, 2, 3, lambda code, _: code is not None and len(code) == 5)
        names = {split_geo(r[0])[0]: split_geo(r[0])[1] for r in muni_rows if r}
        if len(provinces) != len(PROVINCES):
            raise RuntimeError(f"{self.id}: {len(provinces)} provinces in table {TABLES['provinces']}, not 52")
        for k in range(len(BANDS)):
            if sum(p["principal"][k] for p in provinces.values()) != spain["principal"][k]:
                raise RuntimeError(f"{self.id}: the provinces do not add up to Spain in {BANDS[k][0]}")
        return {
            "vintage": "INE Censos de Población y Viviendas 2021, 1 January 2021",
            "_files": [self._file(t) for t in TABLES.values()],
            "bands": [{"label": label, "from": a, "to": b} for label, a, b in BANDS],
            "spain": spain,
            "provinces": dict(sorted(provinces.items())),
            "municipalities": {c: {"name": names[c], **v} for c, v in sorted(munis.items())},
        }
