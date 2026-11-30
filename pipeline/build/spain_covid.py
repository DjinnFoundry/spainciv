"""COVID-19 by province, week by week (covid.json) for the COVID-19 lenses (web/js/ext/covid).

The file holds counts and denominators only: per province (INE code) and for the records with no province (`unknown`),
the weekly cases, hospital admissions and deaths of pipeline/sources/es/covid.py, and the INE Padrón of 1 January
2020-2023 of every province and of Spain. The browser divides (web/js/ext/covid/series.js): a week's rate is its count
÷ the Padrón of its Monday's year × 100,000 (DECISIONS E237, A75).

The build computes only what must be the same every week: each measure's colour domain, [top ÷ 1000, top], where top is
the highest province-week rate of the series rounded up on a 1-2-5 step (`nice_up`). A lower rate, a zero week
included, paints the domain's lowest colour: a drawing convention, said in the legend's "≤" tick. It also prints the
facts DECISIONS E238 quotes (the national peaks, each measure's highest province-week, the 14-day incidence of mid
January 2022), which tests/test_covid.py pins on the written file.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim, write_web
from ..sources.es.covid import CONSOLIDATED, EXTRACTED, SPLIT
from ..sources.es.provinces import PROVINCES

REQUIRES = ["isciii_covid", "ine_padron"]
FILE = "covid"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

MEASURES = ("cases", "hosp", "deaths")
YEARS = ("2020", "2021", "2022", "2023")
SPAIN = "ES"
PER = 100_000
SPAN = 1000  # the domain covers three orders of magnitude below its top
CASE_DEFINITION = "2020-05-11"  # metadata PDF: the dating rule and the case definition change on 11 May 2020
# The two dated changes of the series (the metadata PDF): `label` on the panel's chart, `text` in its notes.
RULES = [
    {"date": CASE_DEFINITION, "label": tr("cambia la definición de caso", "the case definition changes"), "text": tr(
        "Hasta el 10 de mayo de 2020 también cuentan como casos los que se hospitalizaron, ingresaron en UCI o "
        "fallecieron con diagnóstico clínico; desde el 11 de mayo, solo los confirmados con una prueba de infección "
        "activa. Ese día cambia también la fecha que data los casos sin fecha de diagnóstico.",
        "Up to 10 May 2020 the cases admitted to hospital or ICU or who died with a clinical diagnosis also count; "
        "from 11 May only those confirmed by an active-infection test do. The date given to cases without a "
        "diagnosis date also changes that day.")},
    {"date": SPLIT.isoformat(), "label": tr("solo casos de 60 años o más", "only cases aged 60 and over"), "text": tr(
        "Desde el 28 de marzo de 2022 solo se notifican los casos de 60 años o más; los ingresos y las defunciones "
        "siguen para todas las edades.",
        "From 28 March 2022 only cases aged 60 and over are reported; admissions and deaths go on for every age.")},
]


def nice_up(x: float) -> float:
    """The smallest 1, 2 or 5 × 10ⁿ at or above x > 0 (3958.7 → 5000, 184.4 → 200, 57.3 → 100)."""
    e = math.floor(math.log10(x))
    for m in (1, 2, 5, 10):
        v = m * 10 ** e
        if v >= x * (1 - 1e-12):
            return float(v) if v < 1 else float(round(v))
    raise AssertionError(x)


def year_of(monday: str) -> str:
    return monday[:4]


def populations(padron: dict) -> dict:
    """{year: {INE code: n, …, ES: n}} for YEARS, from the ine_padron interim."""
    out = {}
    for y in YEARS:
        row = {code: padron["provinces"][code]["pop"][y] for code in sorted(PROVINCES)}
        row[SPAIN] = padron["nation"][y]
        if sum(row[c] for c in PROVINCES) != row[SPAIN]:
            raise ValueError(f"Padrón {y}: the provinces add up to {sum(row[c] for c in PROVINCES)}, Spain {row[SPAIN]}")
        out[y] = row
    return out


def rate(n: int | None, pop: int) -> float | None:
    return None if n is None else n / pop * PER


def national(doc: dict, measure: str) -> list[int | None]:
    """Spain's weekly count: Σ provinces + the records with no province."""
    rows = [p[measure] for p in doc["provinces"].values()] + [doc["unknown"][measure]]
    return [None if col[0] is None else sum(col) for col in zip(*rows)]


def top_province_week(doc: dict, pop: dict, measure: str) -> tuple[float, str, str]:
    """(rate, INE code, Monday) of the highest province-week rate of a measure."""
    best = (-1.0, "", "")
    for code, p in doc["provinces"].items():
        for monday, n in zip(doc["weeks"], p[measure]):
            r = rate(n, pop[year_of(monday)][code])
            if r is not None and r > best[0]:
                best = (r, code, monday)
    return best


def domains(doc: dict, pop: dict) -> dict:
    out = {}
    for m in MEASURES:
        top = nice_up(top_province_week(doc, pop, m)[0])
        out[m] = [top / SPAN, top]
    return out


def incidence_14(doc: dict, pop: dict, k: int) -> float:
    """Spain's cases in weeks k-1 and k per 100,000 (the Padrón of week k's year): the Ministry's 14-day indicator."""
    nat = national(doc, "cases")
    return (nat[k] + nat[k - 1]) / pop[year_of(doc["weeks"][k])][SPAIN] * PER


def build() -> None:
    src = load_interim("isciii_covid")
    pop = populations(load_interim("ine_padron"))
    weeks = src["weeks"]
    doc = {"source": "isciii_covid", "consolidated": CONSOLIDATED, "extracted": EXTRACTED, "weeks": weeks,
           "cases_until": src["cases_until"], "rules": RULES, "domains": None, "pop": pop,
           "provinces": {code: {m: src["provinces"][code][m] for m in MEASURES} for code in sorted(PROVINCES)},
           "unknown": {m: src["unknown"][m] for m in MEASURES}}
    doc["domains"] = domains(doc, pop)
    for m in MEASURES:
        nat = national(doc, m)
        k = max((i for i, v in enumerate(nat) if v is not None), key=lambda i: (nat[i], -i))
        r, code, monday = top_province_week(doc, pop, m)
        print(f"    {m}: Spain's peak the week of {weeks[k]} ({nat[k]}); highest province-week {PROVINCES[code][1]} "
              f"{monday} ({r:.1f} per 100,000); domain {doc['domains'][m]}")
    k = weeks.index("2022-01-10")
    print(f"    14-day incidence to {date.fromisoformat(weeks[k]) + timedelta(days=6)}: "
          f"{incidence_14(doc, pop, k):.0f} per 100,000")
    write_web(f"{FILE}.json", doc)


def _sum(series: list) -> int:
    return sum(v for v in series if v is not None)


def check(web_dir) -> list[tuple[str, str]]:
    """covid.json: 182 Mondays a week apart, the 52 provinces, cases null exactly after cases_until, and every measure's
    sum equal to the source's totals minus the days dropped outside the complete weeks."""
    from ..countries import active

    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json: not built")] if active().id in COUNTRIES else []
    doc = json.loads(path.read_text())
    weeks, cu, bad = doc["weeks"], doc["cases_until"], []
    days = [date.fromisoformat(w) for w in weeks]
    if len(days) != 182 or any(d.weekday() for d in days) or any(b - a != timedelta(days=7) for a, b in zip(days, days[1:])):
        bad.append(f"{len(days)} weeks, expected 182 Mondays a week apart")
    if sorted(doc["provinces"]) != sorted(PROVINCES):
        bad.append(f"{len(doc['provinces'])} provinces, expected the 52")
    for code, p in [*doc["provinces"].items(), ("NC", doc["unknown"])]:
        if any(len(p[m]) != len(weeks) for m in MEASURES):
            bad.append(f"{code}: a series is not {len(weeks)} weeks long")
            break
        if any((v is None) != (k > cu) for k, v in enumerate(p["cases"])) or None in p["hosp"] + p["deaths"]:
            bad.append(f"{code}: cases must be null exactly after week {cu} and the other measures never")
            break
    out = []
    try:
        src = load_interim("isciii_covid")
    except FileNotFoundError:
        src = None
    if src is None:
        out.append(("NOTE", f"{FILE}.json: no isciii_covid interim; sums not compared with the source"))
    elif not bad:
        for m in MEASURES:
            want = sum(t[side][m] for t in src["totals"].values() for side in ("provinces", "unknown")) \
                - sum(d[m] for d in src["dropped"].values())
            got = sum(_sum(p[m]) for p in doc["provinces"].values()) + _sum(doc["unknown"][m])
            if got != want:
                bad.append(f"{m}: {got} in the file, {want} in the source minus the dropped days")
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}.json: {len(weeks)} weeks {weeks[0]}…{weeks[-1]}, 52 provinces, cases to "
                           f"{weeks[cu]}, sums = the source's")]
