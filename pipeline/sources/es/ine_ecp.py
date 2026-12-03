"""Resident population by province on 1 January (INE, Estadística Continua de Población, table 56945; DECISIONS F233).

The divisor of the public employees lens: the bulletin of public staff (sources/es/epsap.py) counts people on 1 January
of its edition's year, and the Padrón the rest of the map uses lags a year behind it. The ECP is quarterly; the fetch
asks INE's JSON API (Tempus) for the 1 January of the EPSAP edition's year only (`date=`), all ages and both sexes, so
a newer quarter never replaces it. Each series is named «Total. Todas las edades. <provincia>. Población. Número.»,
Spain's «Total Nacional. …»; the province is matched by its folded INE name, and an unknown one fails. 52 provinces
and Spain, one figure each, the same date for all, and Spain equal to the sum of the provinces, or process() fails.
INE's own stage of the figure (`T3_TipoDato`: «Provisional», «Definitivo») is kept.
"""

from __future__ import annotations

import json
from datetime import date

from ...core.source import Source, SourceInfo
from .epsap import EDITION
from .ine import LICENSE
from .provinces import PROVINCES, fold_name

TABLE = 56945
YEAR = int(EDITION[:4])
DAY = date(YEAR, 1, 1)
# All ages (356:15668) and both sexes (18:451), on DAY.
URL = (f"https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{TABLE}?date={DAY:%Y%m%d}"
       "&tv=356:15668&tv=18:451&tip=A")
PAGE_URL = f"https://www.ine.es/jaxiT3/Tabla.htm?t={TABLE}"
FILE = f"{TABLE}_{DAY:%Y%m%d}.json"
SPAIN = "total nacional"
NAMES = {fold_name(name): code for code, (_, name) in PROVINCES.items()}


def province_of(series_name: str) -> str | None:
    """«Total. Todas las edades. Soria. Población. Número. » → "42"; Spain's series → None. Another name fails."""
    parts = [p.strip() for p in series_name.split(". ")]
    if fold_name(parts[0]) == SPAIN:
        return None
    if len(parts) < 3 or fold_name(parts[2]) not in NAMES:
        raise ValueError(f"INE ECP: unknown series «{series_name.strip()}»")
    return NAMES[fold_name(parts[2])]


def parse(series: list[dict], day: date = DAY) -> dict:
    """Tempus series → {date, label, provinces: {code: people}, spain}."""
    provinces, spain, labels = {}, None, set()
    for s in series:
        code = province_of(s.get("Nombre", ""))
        data = s.get("Data") or []
        if len(data) != 1:
            raise ValueError(f"INE ECP: {len(data)} figures in «{s.get('Nombre', '').strip()}», not one")
        d = data[0]
        if (d.get("Fecha") or "")[:10] != day.isoformat():
            raise ValueError(f"INE ECP: «{s.get('Nombre', '').strip()}» is of {d.get('Fecha')}, not {day.isoformat()}")
        value = d.get("Valor")
        if value is None or value != int(value) or value <= 0:
            raise ValueError(f"INE ECP: «{s.get('Nombre', '').strip()}» has no whole figure ({value})")
        labels.add(d.get("T3_TipoDato") or "")
        if code is None:
            spain = int(value)
        elif code in provinces:
            raise ValueError(f"INE ECP: two series for province {code}")
        else:
            provinces[code] = int(value)
    if sorted(provinces) != sorted(PROVINCES) or spain is None:
        raise ValueError(f"INE ECP: {len(provinces)} provinces and {'a' if spain else 'no'} Spain series, not the 52 "
                         "and Spain")
    if (total := sum(provinces.values())) != spain:
        raise ValueError(f"INE ECP: the provinces add up to {total}, Spain is {spain}")
    if len(labels) != 1 or "" in labels:
        raise ValueError(f"INE ECP: stages {sorted(labels)}, not one")
    return {"date": day.isoformat(), "label": labels.pop(), "provinces": dict(sorted(provinces.items())), "spain": spain}


class IneEcpProvincias(Source):
    info = SourceInfo(
        id="ine_ecp_provincias",
        title="Continuous Population Statistics (ECP): resident population by province on 1 January, table 56945",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE_URL,
        license=LICENSE,
        description="Resident population of Spain and each province on 1 January of the public staff bulletin's year, "
        "all ages and both sexes, from INE's quarterly Continuous Population Statistics (ECP). It is the divisor of "
        "public employees per 1,000 residents, on the same date as the staff count.",
        used_for=["Public employees lens: the residents each province's staff is divided by"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        parsed = parse(json.loads((self.raw_dir / FILE).read_text(encoding="utf-8")))
        return {"vintage": f"INE Estadística Continua de Población, 1 January {YEAR}",
                "_files": [FILE], "url": URL, **parsed}
