"""MoMo, the daily mortality monitoring system of the Centro Nacional de Epidemiología (ISCIII): for every day since
1 January 2015, the deaths from all causes observed, the deaths a model expects, and the deaths it attributes to heat
and to cold, for Spain, each autonomous community and each province, by sex and age group.

One CSV (about 730 MB), rewritten every day: `defunciones_atrib_exc_temp` is «defunciones estimadas atribuibles al
exceso de temperatura (calor)» (the panel's «Datos» tab). The data «cambian de forma retroactiva, especialmente en días
recientes»: the last 28 days carry a correction for late registrations. `fetch` keeps the cached copy unless --force.

Cleaning (DECISIONS F298, E704): the header must be exactly the 15 names (an HTML page fails here), `ambito` one of
nacional / ccaa / provincia, and a province row's INE code (zero-padded) one of the 52 with its ISO code in
`cod_ambito`. The file is read with `csv`: four province names hold a comma inside quotes («Coruña, A»). Only the rows of
both sexes and all ages of Spain and the provinces are kept; each needs an ISO day, observed and heat-attributable
deaths matching `^\\d+(\\.\\d+)?$` and no repeated (place, day); every series must run daily, without a gap, from
2015-01-01 to one shared last day, for the 52 provinces and Spain. Empty observed deaths, which MoMo leaves in some
sex and age subgroups, are counted and printed, not used.

Held (DECISIONS F298, A397): MoMo publishes no licence and the ISCIII's legal notice reserves reproduction, so until
David decides, `held` is true: the Almanac leaves the source out and spain_calor writes no calor.json. Set
MOMO_PREVIEW=1 to build it locally anyway (a preview; `package` refuses a site that holds it). Once the licence is
decided, LICENCE_DECIDED = True.
"""

from __future__ import annotations

import csv
import os
import re
from datetime import date, timedelta

from ...core.fetch import last_modified_day, read_manifest
from ...core.lang import long_day
from ...core.source import Source, SourceInfo
from .provinces import PROVINCES

URL = "https://momo.isciii.es/public/momo/data"
PANEL = "https://momo.isciii.es/panel_momo/"
FILE = "momo.csv"
HEADER = ("ambito", "cod_ambito", "cod_ine_ambito", "nombre_ambito", "cod_sexo", "nombre_sexo", "cod_gedad",
          "nombre_gedad", "fecha_defuncion", "defunciones_observadas", "defunciones_estimadas_base",
          "defunciones_estimadas_base_q01", "defunciones_estimadas_base_q99", "defunciones_atrib_exc_temp",
          "defunciones_atrib_def_temp")
SCOPES = frozenset({"nacional", "ccaa", "provincia"})
ALL = "all"
FIRST = date(2015, 1, 1)
NUMBER = re.compile(r"^\d+(\.\d+)?$")
ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SPAIN = "ES"
COL = {name: k for k, name in enumerate(HEADER)}
LICENCE_DECIDED = False  # DECISIONS F298
PREVIEW_ENV = "MOMO_PREVIEW"


def held() -> bool:
    """True while nothing built from MoMo may be published (module docstring)."""
    return not LICENCE_DECIDED and os.environ.get(PREVIEW_ENV) != "1"


def _day(s: str, n: int) -> date:
    try:
        if ISO_DAY.match(s):
            return date.fromisoformat(s)
    except ValueError:
        pass
    raise ValueError(f"{FILE} line {n}: {s!r} is not an ISO date")


def parse(lines) -> dict:
    """The heat-attributable deaths of Spain and each province, all sexes and ages, from MoMo's CSV (an iterable of text
    lines): {first, last, spain: [x × days], provinces: {INE: [x × days]}, empty_observed}. Raises ValueError on
    anything the cleaning rules (module docstring) reject."""
    rows = csv.reader(lines)
    header = tuple(next(rows, ()))
    if header != HEADER:
        raise ValueError(f"{FILE}: header {header[:6]!r} is not MoMo's {HEADER[:6]!r}…")
    series: dict[str, dict[date, float]] = {}
    empty = 0
    for n, row in enumerate(rows, start=2):
        if len(row) != len(HEADER):
            raise ValueError(f"{FILE} line {n}: {len(row)} fields, expected {len(HEADER)}")
        scope, iso, ine = row[COL["ambito"]], row[COL["cod_ambito"]], row[COL["cod_ine_ambito"]]
        if scope not in SCOPES:
            raise ValueError(f"{FILE} line {n}: ambito {scope!r} is not one of {sorted(SCOPES)}")
        if scope == "provincia":
            code = ine.zfill(2)
            if code not in PROVINCES or PROVINCES[code][0] != iso:
                raise ValueError(f"{FILE} line {n}: province {ine!r} / {iso!r} is not an INE province with its ISO code")
        else:
            code = SPAIN
        everyone = row[COL["cod_sexo"]] == ALL and row[COL["cod_gedad"]] == ALL
        if not everyone or scope == "ccaa":
            empty += row[COL["defunciones_observadas"]] == ""
            continue
        d = _day(row[COL["fecha_defuncion"]], n)
        observed, heat = row[COL["defunciones_observadas"]], row[COL["defunciones_atrib_exc_temp"]]
        if not NUMBER.match(observed) or not NUMBER.match(heat):
            raise ValueError(f"{FILE} line {n}: observed {observed!r} or heat-attributable {heat!r} is not a number")
        days = series.setdefault(code, {})
        if d in days:
            raise ValueError(f"{FILE} line {n}: {code} {d} twice")
        days[d] = float(heat)
    want = {*PROVINCES, SPAIN}
    if missing := sorted(want - set(series)):
        raise ValueError(f"{FILE}: no all-ages rows for {missing}")
    last = max(max(days) for days in series.values())
    span = (last - FIRST).days + 1
    out = {}
    for code, days in series.items():
        if min(days) != FIRST or max(days) != last or len(days) != span:
            raise ValueError(f"{FILE}: {code} runs {min(days)}…{max(days)} with {len(days)} days, expected every day "
                             f"{FIRST}…{last}")
        out[code] = [days[FIRST + timedelta(days=k)] for k in range(span)]
    return {"first": FIRST.isoformat(), "last": last.isoformat(), "spain": out.pop(SPAIN),
            "provinces": {code: out[code] for code in sorted(PROVINCES)}, "empty_observed": empty}


class IsciiiMomo(Source):
    info = SourceInfo(
        id="isciii_momo",
        title="MoMo daily mortality monitoring: deaths from all causes attributable to heat, by province and day",
        publisher="Centro Nacional de Epidemiología, Instituto de Salud Carlos III (ISCIII)",
        homepage=PANEL,
        license="No licence is published; the ISCIII's legal notice reserves reproduction. Pending David's decision "
        "(DECISIONS F298): proposed, the same regime as F98 (Ley 37/2007, RD 1495/2011), cited as \"MoMo, Centro "
        "Nacional de Epidemiología (ISCIII)\" with the date of the data, without distorting them; the ISCIII does not "
        "endorse this map",
        description="MoMo compares each day's deaths from all causes, registered in the civil registries, with those a "
        "model expects from the series of earlier years, and estimates how many of them are attributable to heat: the "
        "model takes the degrees by which the maximum temperature passes the threshold of the provincial capital, "
        "multiplied by the consecutive days it has stayed above it. Since summer 2023 the thresholds are the Plan "
        "Calor's health-impact ones; before, those of a study of heat-mortality trigger temperatures in 2000-2009 "
        "(MoMo's summer 2025 report, 3.2 and 3.4). These are a statistical model's estimates, not a count of death "
        "certificates; MoMo itself warns that they must not be read as deaths from a specific cause. The data change "
        "retroactively, most of all in the last 28 days, which carry a correction for late registrations.",
        used_for=["Heat-attributed deaths lens: deaths MoMo attributes to heat per 100,000 residents by province, day "
                  "by day from 16 May to 30 September"],
    )

    @property
    def held(self) -> bool:
        return held()

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        with open(self.raw_dir / FILE, encoding="utf-8", newline="") as lines:
            out = parse(lines)
        modified = last_modified_day(read_manifest(self.id).get(FILE, {}))
        print(f"    {len(out['provinces'])} provinces and Spain, {out['first']}…{out['last']}; "
              f"{out.pop('empty_observed')} empty observed cells in sex or age subgroups (not used)")
        return {"vintage": f"MoMo (CNE-ISCIII), {long_day(date.fromisoformat(out['last']))}", "data_until": out["last"],
                "modified": modified, "first": out["first"], "provinces": out["provinces"], "spain": out["spain"],
                "_files": [FILE]}
