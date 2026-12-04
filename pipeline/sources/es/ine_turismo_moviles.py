"""Tourist trips by month and municipality of main destination: INE's experimental statistics on tourism measured
from mobile phones (DECISIONS F293).

* Residents of Spain, table 53464 («Número de turistas mensuales por CCAA de origen desagregados por municipio de
  destino»), origin "Total Nacional". It counts trips to another province only: a trip that stays in its own province
  is not in the table (origin Alicante has no destination in Alicante).
* Foreign visitors, table 52048 («RECEPTOR - Número de turistas mensuales por municipio de destino, desglosados por
  continente y país de residencia»), country "Total".

A tourist is a trip (unit «Viajes»): it counts once, in its main destination (the municipality where the phone spent
most nights, a night being a phone seen from 22:00 to 06:00), in the month the trip ends. INE hides cells under 30 and
cells that could be worked out by difference; here a hidden cell is 0 and the month's hidden total, Spain's figure less
the sum of its municipalities, is kept as `hidden`.

The CSV exports of these tables fail (INE answers its 599/500 page) and the Tempus API refuses a whole table or more
than one month at a time ("No puede mostrarse por restricciones de volumen"), so the fetch asks for one month of one
table per request (about 5 MB and 15 s each).
"""

from __future__ import annotations

import json

from ...core.source import Source, SourceInfo
from ...core.store import load_interim
from .ine import LICENSE

# The year shown. The receptor page's «Aviso a usuarios» says the municipal figures of foreign visitors stop at December
# 2025 while they are folded into FRONTUR, and that later figures will not be comparable: 2025 is the last whole year
# with both components (F293).
YEAR = 2025
TABLES = {"domestic": (53464, "96:16473"), "foreign": (52048, "96:16420")}  # (table, the "all origins" filter)
URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{table}?tip=AM&tv={tv}&date={day}:{day}"
PAGE = "https://www.ine.es/jaxiT3/Tabla.htm?t={table}"
STAGES = ("Definitivo", "Provisional")
MIN_VALUE = 30  # INE publishes no cell under 30
MIN_SHARE = 0.99  # the municipalities must add up to at least this share of Spain's figure
MUNICIPALITY_VAR = "Municipios"
KIND_VAR, BASE = "Tipo de dato", "Dato base"


def file_name(table: int, year: int, month: int) -> str:
    return f"{table}_{year}{month:02d}.json"


def url(table: int, tv: str, year: int, month: int) -> str:
    return URL.format(table=table, tv=tv, day=f"{year}{month:02d}01")


def municipality(series: dict) -> str | None:
    """The INE code of a series' municipality, or None for the series with no municipality (Spain's)."""
    for m in series.get("MetaData") or []:
        if m.get("T3_Variable") == MUNICIPALITY_VAR:
            return str(m.get("Codigo") or "")
    return None


def kind(series: dict) -> str | None:
    """The series' «Tipo de dato» («Dato base» for the counts)."""
    return next((m.get("Nombre") for m in series.get("MetaData") or [] if m.get("T3_Variable") == KIND_VAR), None)


def period(point: dict) -> tuple:
    """(year, month) of a Tempus point: `Anyo` and `T3_Periodo` ("M08")."""
    p = str(point.get("T3_Periodo") or "")
    return point.get("Anyo"), int(p[1:]) if p[:1] == "M" and p[1:].isdigit() else None


def parse(series: list, year: int, month: int) -> dict:
    """{nation, municipalities: {code: value}, stage} of one month of one table, from the Tempus answer (a list of
    series). Fails on a point of another month, a stage other than final or provisional, two stages, a value under 30
    or not whole, a code that is not five digits, a series that is not the base count and a table without Spain's
    series. A series with no point is a hidden cell and is left out."""
    if not isinstance(series, list):
        raise ValueError(f"not a list of series: {str(series)[:120]}")
    nation, munis, stages = None, {}, set()
    for s in series:
        code = municipality(s)
        if kind(s) not in (None, BASE):
            raise ValueError(f"{s.get('COD')}: «{kind(s)}» is not «{BASE}»")
        for p in s.get("Data") or []:
            if period(p) != (year, month):
                raise ValueError(f"{s.get('COD')}: a point of {period(p)}, not {year}-{month:02d}")
            if p.get("Valor") is None:
                continue
            stage = p.get("T3_TipoDato")
            if stage not in STAGES:
                raise ValueError(f"{s.get('COD')}: stage {stage!r}")
            stages.add(stage)
            v = p["Valor"]
            if v != int(v) or v < MIN_VALUE:
                raise ValueError(f"{s.get('COD')}: value {v} is not a whole number of at least {MIN_VALUE}")
            if code is None:
                nation = int(v)
            elif len(code) == 5 and code.isdigit():
                munis[code] = int(v)
            else:
                raise ValueError(f"{s.get('COD')}: municipality code {code!r}")
    if len(stages) > 1:
        raise ValueError(f"{year}-{month:02d}: stages {sorted(stages)} in one file")
    if nation is None:
        raise ValueError(f"{year}-{month:02d}: no national series")
    return {"nation": nation, "municipalities": munis, "stage": stages.pop() if stages else None}


def assemble(months: dict[str, list[dict]], known: set[str], year: int) -> dict:
    """The interim body from the twelve parsed months of each component: zeros where a municipality has no value, the
    hidden total of each month, Spain's figures and the stages. Fails on a missing month, an unknown code and
    municipalities that add up to more than Spain or to less than 99 % of it."""
    stage, nation, hidden, munis = {}, {}, {}, {}
    for comp, parsed in months.items():
        if len(parsed) != 12 or any(p is None for p in parsed):
            raise ValueError(f"{comp}: {sum(p is not None for p in parsed)} months of {year}, not 12")
        stage[comp] = [p["stage"] for p in parsed]
        nation[comp] = [p["nation"] for p in parsed]
        hidden[comp] = []
        for k, p in enumerate(parsed):
            unknown = sorted(set(p["municipalities"]) - known)
            if unknown:
                raise ValueError(f"{comp} {year}-{k + 1:02d}: codes not in the Padrón {unknown[:5]}")
            total = sum(p["municipalities"].values())
            if total > p["nation"] or total < MIN_SHARE * p["nation"]:
                raise ValueError(f"{comp} {year}-{k + 1:02d}: the municipalities add up to {total:,}, Spain to "
                                 f"{p['nation']:,}")
            hidden[comp].append(p["nation"] - total)
            for code, v in p["municipalities"].items():
                munis.setdefault(code, {c: [0] * 12 for c in months})[comp][k] = v
    return {"year": year, "stage": stage, "nation": nation, "hidden": hidden,
            "municipalities": dict(sorted(munis.items()))}


def padron_codes(year: int) -> set[str]:
    """The municipalities with residents in the Padrón of `year` (the ine_padron interim): every code INE publishes in
    these tables must be one of them."""
    return {code for code, m in load_interim("ine_padron")["municipalities"].items() if m["pop"].get(str(year))}


class IneTurismoMoviles(Source):
    info = SourceInfo(
        id="ine_turismo_moviles",
        title="Tourist trips by month and municipality of destination, measured from mobile phones (INE experimental "
              "statistics), tables 53464 and 52048",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE.format(table=53464),
        license=LICENSE,
        description="Trips that end in each month of 2025, by municipality of main destination: trips of residents of "
        "Spain to another province (table 53464) and trips of foreign visitors (table 52048), both counted from mobile "
        "phones. Cells under 30 are hidden. One Tempus request per month and table.",
        used_for=["Tourists per resident lens", "Tourists by month lens and panel", "Expeditions"],
    )

    def files(self, year: int = YEAR) -> list[tuple[str, str, int, str]]:
        """(component, file, month, url) of every request."""
        return [(comp, file_name(table, year, m), m, url(table, tv, year, m))
                for comp, (table, tv) in TABLES.items() for m in range(1, 13)]

    def fetch(self, force=False):
        for _, name, _, link in self.files():
            path = self.download(link, name, force=force)
            try:
                body = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                body = None
            if not isinstance(body, list):
                self.discard(name)
                raise RuntimeError(f"{link}: not a list of series ({str(body)[:120]}); the file was discarded")

    def process(self):
        months: dict[str, list] = {comp: [None] * 12 for comp in TABLES}
        names = []
        for comp, name, m, _ in self.files():
            months[comp][m - 1] = parse(json.loads((self.raw_dir / name).read_text(encoding="utf-8")), YEAR, m)
            names.append(name)
        body = assemble(months, padron_codes(YEAR), YEAR)
        return {"vintage": f"INE, medición del turismo a partir de teléfonos móviles, {YEAR}", "_files": names,
                "tables": {comp: PAGE.format(table=t) for comp, (t, _) in TABLES.items()}, **body}
