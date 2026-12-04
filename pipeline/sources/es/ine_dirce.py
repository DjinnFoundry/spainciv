"""Active enterprises by municipality and main activity: INE's Directorio Central de Empresas (DIRCE), table 4721
(DECISIONS F296).

The keyless CSV holds the stock of active enterprises on 1 January of each year since 2012 for Spain, each province and
each municipality, in eleven groups of activities: the total, four groups that add up to it (industry, construction,
trade-transport-hospitality and the other services, J to S without public administration) and the six groups of those
services. An enterprise counts in the municipality of its head office (sede). INE's methodological note for the
municipal series (https://www.ine.es/daco/daco42/dirce/metodologia_municipios_dirce.pdf) publishes the total only
under 1,000 inhabitants, the four groups and the total from 1,000 to 5,000, every group above; a cell under 4 enterprises, and some
more under secondary suppression, is secret. In the CSV a cell not published at that size is "" and a secret one is ".":
the interim keeps them apart (null and "s"), which ine.number would not.

The series breaks on 1 January 2023 (FIRST_COMPARABLE): no figure before it reaches the interim but Spain's total of
the year before, which the lens's description quotes to show the break, so nothing downstream can compare across it.
"""

from __future__ import annotations

from ...core.source import SourceInfo
from .ine import CSV, LICENSE, IneTable, split_geo, stream_rows
from .provinces import PROVINCES, display_name
from .tls import FNMT_COMPONENTES

# IOE 30205 (https://www.ine.es/dynt3/metadatos/es/RespuestaDatos.html?oper=43), 15.2: «La entrada en vigor del
# reglamento EBS 2019/2152 y su implementación para los datos a 1 de Enero de 2023 hace que los datos no sean
# comparables con los de años anteriores»; the DIRCE 2024 and 2025 press notes repeat the «ruptura de serie».
FIRST_COMPARABLE = 2023
GROUP_LABELS = {
    "Total": "total",
    "Industria": "industria",
    "F Construcción": "construccion",
    "Comercio, transporte y hostelería": "comercio",
    "Total servicios": "servicios",
    "J Información y comunicaciones": "informacion",
    "K Actividades financieras y de seguros": "financieras",
    "L Actividades inmobiliarias": "inmobiliarias",
    "MN Actividades profesionales y técnicas": "profesionales",
    "Educación, sanidad y servicios sociales": "educacion_sanidad",
    "Otros servicios personales": "otros",
}
GROUPS = ["total", "industria", "construccion", "comercio", "servicios"]  # what a municipality carries
PARTS = GROUPS[1:]  # the four groups that add up to the total
SERVICE_GROUPS = ["informacion", "financieras", "inmobiliarias", "profesionales", "educacion_sanidad", "otros"]
SECRET = "s"


def cell(text: str) -> int | str | None:
    """A CSV cell: "" (not published at this size) → None, "." (secret) → SECRET, "12.345" → 12345."""
    t = text.strip()
    if t == "":
        return None
    if t == ".":
        return SECRET
    digits = t.replace(".", "")
    if not digits.isdigit():
        raise ValueError(f"table 4721: unreadable cell {text!r}")
    return int(digits)


def mismatches(block: dict[str, list], parts: list[str], whole: str) -> list[int]:
    """The year indices where every cell of `parts` and `whole` is a number and the parts do not add up to the whole."""
    out = []
    for k, w in enumerate(block[whole]):
        vals = [block[p][k] for p in parts]
        if isinstance(w, int) and all(isinstance(v, int) for v in vals) and sum(vals) != w:
            out.append(k)
    return out


def parse(rows, first: int = FIRST_COMPARABLE) -> dict:
    """{years, spain, provinces, municipalities, before} from the CSV rows (header skipped), the years from `first` on
    (`before`: Spain's total in the last year before it, or None); raises
    on an unknown group label, a file without `first`, provinces that do not add up to Spain and groups that do not add
    up to their total."""
    spain: dict[str, dict[int, int | str | None]] = {}
    provinces: dict[str, dict[str, dict[int, int | str | None]]] = {}
    munis: dict[str, dict] = {}
    years: set[int] = set()
    before: dict[int, int | str | None] = {}  # Spain's total in the years before `first`
    for row in rows:
        if len(row) < 6:
            continue
        _, prov, muni, group, period, value = row[:6]
        key = GROUP_LABELS.get(group.strip())
        if key is None:
            raise ValueError(f"table 4721: unknown group {group!r}")
        year = int(period)
        if year < first:
            if key == "total" and not prov.strip() and not muni.strip():
                before[year] = cell(value)
            continue
        years.add(year)
        v = cell(value)
        if muni.strip():
            code, name = split_geo(muni)
            if key in GROUPS:
                m = munis.setdefault(code, {"name": display_name(name), "cells": {}})
                m["cells"].setdefault(key, {})[year] = v
        elif prov.strip():
            code, _ = split_geo(prov)
            provinces.setdefault(code, {}).setdefault(key, {})[year] = v
        else:
            spain.setdefault(key, {})[year] = v
    if first not in years:
        raise ValueError(f"table 4721: no {first} in the file, the first comparable year")
    ys = sorted(years)
    series = lambda by_year: [by_year.get(y) for y in ys]  # noqa: E731
    keys = GROUPS + SERVICE_GROUPS
    out_spain = {k: series(spain.get(k, {})) for k in keys}
    out_provinces = {p: {k: series(provinces[p].get(k, {})) for k in keys} for p in sorted(provinces)}
    if sorted(out_provinces) != sorted(PROVINCES):
        raise ValueError(f"table 4721: provinces {sorted(out_provinces)} are not Spain's 52")
    for where, block in [("Spain", out_spain), *out_provinces.items()]:
        if any(not isinstance(v, int) for k in keys for v in block[k]):
            raise ValueError(f"table 4721: {where} has a cell that is not a number")
    for k in keys:
        for i in range(len(ys)):
            added = sum(b[k][i] for b in out_provinces.values())
            if added != out_spain[k][i]:
                raise ValueError(f"table 4721: provinces add up to {added} {k} in {ys[i]}, Spain has {out_spain[k][i]}")
    for where, block in [("Spain", out_spain), *out_provinces.items()]:
        if bad := mismatches(block, PARTS, "total") or mismatches(block, SERVICE_GROUPS, "servicios"):
            raise ValueError(f"table 4721: {where}'s groups do not add up in {[ys[i] for i in bad]}")
    out_munis = {}
    for code, m in sorted(munis.items()):
        block = {k: series(m["cells"].get(k, {})) for k in GROUPS}
        if bad := mismatches(block, PARTS, "total"):
            raise ValueError(f"table 4721: {code} {m['name']}'s four groups do not add up to its total in "
                             f"{[ys[i] for i in bad]}")
        out_munis[code] = {"name": m["name"], **block}
    last_before = max(before, default=None)
    return {"years": ys, "spain": out_spain, "provinces": out_provinces, "municipalities": out_munis,
            "before": {"year": last_before, "total": before[last_before]} if last_before else None}


class IneDirceMunicipios(IneTable):
    info = SourceInfo(
        id="ine_dirce_municipios",
        title="Active enterprises by municipality and main activity (DIRCE), table 4721",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=4721",
        license=LICENSE,
        description="Active enterprises on 1 January of each year by municipality, from INE's Directorio Central de "
        "Empresas, counted where each has its head office, in INE's groups of activities: industry, construction, "
        "trade-transport-hospitality and the other services (all of CNAE-09 but agriculture, fishing, public administration and "
        "households as employers). Only the years from 1 January 2023 are used: INE warns the earlier ones are not "
        "comparable. Under 1,000 inhabitants INE gives the total only; a cell under 4 enterprises is secret.",
        used_for=["Net change in businesses lens", "Economy advisor (active businesses)"],
    )
    TABLE = 4721

    def fetch(self, force=False):
        # INE's server sends its certificate without the FNMT intermediate that signs it.
        self.download(CSV.format(table=self.TABLE), self._file(), force=force, cafile=FNMT_COMPONENTES)

    def process(self):
        data = parse(stream_rows(self.raw_dir / self._file()))
        return {"table": self.TABLE, "first_comparable": FIRST_COMPARABLE, "years": data["years"],
                "groups": GROUPS, "service_groups": SERVICE_GROUPS, "spain": data["spain"],
                "provinces": data["provinces"], "municipalities": data["municipalities"], "before": data["before"],
                "vintage": f"INE DIRCE, 1 January {data['years'][-1]}", "_files": [self._file()]}
