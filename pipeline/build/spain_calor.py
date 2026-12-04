"""calor.json: the deaths MoMo attributes to heat, by province and day of each summer, with the AEMET heat warnings of
those days, for the lens «Muertes atribuidas al calor» (web/js/ext/calor; DECISIONS E704-E706, A394-A396, F298).

* **Held** (F298, A400): while MoMo's licence is undecided (`momo.held()`), build() writes nothing and deletes a
  calor.json left by a preview, and check() fails on one; MOMO_PREVIEW=1 builds it locally.
* **Days** (E704): every day from 16 May to 30 September (the Plan Calor 2025's period, which MoMo's summer 2025 report
  applies to every summer since 2015, table 5.6.1; earlier plans ran 1 June to 15 September) of each year from the first in the source to the last whose window has begun, cut at the source's last day. `dates`
  lists them ascending and `starts` the index of each summer's first day. `spain` is MoMo's national row; the provinces
  are its province rows, both as MoMo writes them (2 decimals). `outside` is Spain's heat-attributable deaths of each
  year outside the window (the last year to the source's last day).
* **Counts and denominators** (A394): the browser divides. `pop` is the INE Padrón of 1 January of the summer's year,
  or of the latest year published (`pop_year` says which); the colour domain is [0, top], top the highest province-
  summer rate rounded up on a 1-2-5 step (spain_covid.nice_up), so a colour means the same in every summer.
* **Warnings** (E705): for each window day inside AEMET's archive, how many land zones of each province (and of Spain)
  had an orange-or-red and a red warning for maximum temperatures (Meteoalerta `AT`) in force, by the zone's INE
  province (spain_vuelta.zone_province). Only days with a warning are listed; days outside the archive have no state.
  `gaps` are the archive's missing stretches, as days.
* **Provisional** days: MoMo corrects the last 28 days for late registrations, so the days from `provisional_from` on
  may still move.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from ..core.lang import join_texts, long_day, tr
from ..core.store import load_interim, load_interim_payload, web_dir, write_web
from ..sources.es import momo as SRC
from ..sources.es.provinces import PROVINCES
from .spain_covid import nice_up
from .spain_vuelta import zone_province
from .texts_es import vintage

REQUIRES = ["isciii_momo", "aemet_avisos", "ine_padron"]
FILE = "calor"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 1
SOURCE = "isciii_momo"
SPAIN = "ES"
PER = 100_000
WINDOW = ((5, 16), (9, 30))  # 16 May to 30 September: «vigencia del Plan Calor 2025», the same for every year (E704)
PROVISIONAL_DAYS = 28  # «Sobre los datos de defunciones notificadas de los últimos 28 días se realiza una corrección»
HEAT = "AT"  # Meteoalerta: «Temperaturas máximas»
# check(): the summer totals of MoMo's reports (Spain, all ages). MoMo revises, so a drift is a WARN, not a FAIL.
ANCHORS = {2022: 4789, 2024: 2011, 2025: 3832}
ANCHOR_DRIFT = 0.01
SUM_SLACK = 1.0  # Σ provinces vs Spain's row per summer: MoMo rounds each to 2 decimals and sums its own way
LINKS = {
    "panel": SRC.PANEL,
    "csv": SRC.URL,
    "report": "https://docmomo.isciii.es/Informe_MoMo_verano_2025.html",
}


def held() -> list[str]:
    """The web files this builder holds back while MoMo's licence is undecided (pipeline.build.held_outputs)."""
    return [f"{FILE}.json", f"{FILE}.en.json"] if SRC.held() else []


def _day(d: date):
    return vintage(long_day(d))


def window(year: int) -> tuple[date, date]:
    (m0, d0), (m1, d1) = WINDOW
    return date(year, m0, d0), date(year, m1, d1)


def summers(first: date, last: date) -> list[tuple[int, date, date]]:
    """(year, first day, last day) of each summer window inside [first, last], the last one cut at `last`."""
    out = []
    for y in range(first.year, last.year + 1):
        a, b = window(y)
        a, b = max(a, first), min(b, last)
        if a <= b:
            out.append((y, a, b))
    return out


def days_of(spans: list[tuple[int, date, date]]) -> tuple[list[str], list[int]]:
    """The window days, ascending, and the index of each summer's first day."""
    dates, starts = [], []
    for _, a, b in spans:
        starts.append(len(dates))
        dates += [(a + timedelta(days=k)).isoformat() for k in range((b - a).days + 1)]
    return dates, starts


def compact(v: float) -> float | int:
    """A whole number without its ".0": 70% of the province-days are 0, and the file is a third smaller."""
    return int(v) if v == int(v) else v


def cut(series: list[float], first: date, dates: list[str]) -> list[float | int]:
    """The values of a daily series starting on `first` at `dates`."""
    return [compact(series[(date.fromisoformat(d) - first).days]) for d in dates]


def outside(spain: list[float], first: date, spans: list[tuple[int, date, date]]) -> dict[str, float]:
    """Spain's heat-attributable deaths of each summer's year outside its window, to 2 decimals."""
    by_year: dict[int, float] = {}
    for k, v in enumerate(spain):
        y = (first + timedelta(days=k)).year
        by_year[y] = by_year.get(y, 0.0) + v
    inside = {y: sum(spain[(a - first).days:(b - first).days + 1]) for y, a, b in spans}
    return {str(y): round(by_year[y] - inside[y], 2) for y in inside}


def populations(padron: dict, years: list[int]) -> tuple[dict, dict]:
    """{summer: {INE: n, …, ES: n}} from the Padrón of the summer's year or the latest before it, and {summer: the
    Padrón year used}."""
    have = sorted(int(y) for y in padron["nation"])
    pop, used = {}, {}
    for y in years:
        p = max((h for h in have if h <= y), default=None)
        if p is None:
            raise ValueError(f"no Padrón year at or before {y}")
        row = {code: padron["provinces"][code]["pop"][str(p)] for code in sorted(PROVINCES)}
        row[SPAIN] = padron["nation"][str(p)]
        pop[str(y)], used[str(y)] = row, p
    return pop, used


def domain(provinces: dict, starts: list[int], n: int, years: list[int], pop: dict) -> tuple[list[float], tuple]:
    """[0, nice_up(top)] and (top, INE, summer) of the highest province-summer rate per 100,000."""
    ends = starts[1:] + [n]
    best = (0.0, "", 0)
    for code, s in provinces.items():
        for y, a, b in zip(years, starts, ends):
            r = sum(s[a:b]) / pop[str(y)][code] * PER
            best = max(best, (r, code, y))
    return [0, compact(nice_up(best[0])) if best[0] > 0 else 1], best


def warnings(src: dict, dates: list[str]) -> dict:
    """The AEMET block (module docstring): land zones per province, and per window day inside the archive the zones of
    each province (and Spain) in orange-or-red and in red for maximum temperatures."""
    first, last = date.fromisoformat(src["first_snapshot"][:10]), date.fromisoformat(src["end"])
    land = sorted(z for z, v in src["zones"].items() if not v["coastal"])
    zones = {code: 0 for code in sorted(PROVINCES)}
    for z in land:
        zones[zone_province(z)] += 1
    at = {o: k for k, o in enumerate(date.fromisoformat(d).toordinal() for d in dates)
          if first <= date.fromisoformat(dates[k]) <= last}
    prov: dict[str, dict[int, list[int]]] = {code: {} for code in zones}
    spain: dict[int, list[int]] = {}
    for z in land:
        heat = src["days"].get(z, {}).get(HEAT, {})
        code = zone_province(z)
        for col, key in ((1, "o"), (2, "r")):
            for o in heat.get(key, []):
                if o in at:
                    k = at[o]
                    for acc in (prov[code], spain):
                        acc.setdefault(k, [k, 0, 0])[col] += 1
    gaps = [[g["from"][:10], g["to"][:10]] for g in src["gaps"]]
    return {"first": first.isoformat(), "last": last.isoformat(), "zones": zones,
            "provinces": {code: [v for _, v in sorted(days.items())] for code, days in prov.items()},
            "spain": [v for _, v in sorted(spain.items())], "gaps": gaps}


def notes(doc: dict) -> dict:
    av = doc["avisos"]
    last_used = max(doc["pop_year"].values())
    later = [y for y, p in doc["pop_year"].items() if int(y) != p]
    gaps = [tr("del {a} al {b}", "from {a} to {b}").format(a=_day(date.fromisoformat(a)), b=_day(date.fromisoformat(b)))
            for a, b in av["gaps"]]
    padron = tr("La tasa divide entre los residentes de la provincia en el Padrón del INE a 1 de enero del año del verano.",
                "The rate divides by the province's residents in INE's Padrón of 1 January of the summer's year.")
    if later:
        padron += tr(" El verano de {ys} usa el de {p}, el último publicado.",
                     " The summer of {ys} uses that of {p}, the latest published.").format(ys=", ".join(later), p=str(last_used))
    out = {
        "model": tr(
            "MoMo compara las defunciones por todas las causas de cada día con las que espera un modelo estadístico "
            "ajustado con los años anteriores, provincia a provincia. Las atribuidas al calor son la diferencia entre "
            "lo que el modelo espera con la temperatura y lo que espera sin ella. La temperatura entra como los grados "
            "que la máxima pasa del umbral de la capital de provincia, multiplicados por los días seguidos que lleva por "
            "encima. Desde 2023 ese umbral es el de impacto en salud del Plan Calor; antes, el de un estudio de "
            "2000-2009 (informe de verano de MoMo de 2025, apartados 3.2 y 3.4). Por eso las muertes pueden llegar unos "
            "días después de los avisos, o salir sin aviso de AEMET.",
            "MoMo compares each day's deaths from all causes with those a statistical model fitted on earlier years "
            "expects, province by province. Those attributed to heat are the difference between what the model expects "
            "with the temperature and what it expects without it. Temperature enters as the degrees by which the maximum "
            "passes the threshold of the provincial capital, multiplied by the consecutive days it has stayed above it. "
            "Since 2023 that threshold is the Plan Calor's health-impact one; before, that of a 2000-2009 study (MoMo's "
            "summer 2025 report, sections 3.2 and 3.4). So deaths can come a few days after the warnings, or show up "
            "without an AEMET warning."),
        "estimate": tr(
            "Son estimaciones de un modelo, no un recuento de certificados de defunción. MoMo avisa de que no sirve "
            "para dar números de defunciones por una causa concreta.",
            "These are a model's estimates, not a count of death certificates. MoMo warns that it must not be used to "
            "give numbers of deaths from a specific cause."),
        "window": tr(
            "El verano va del 16 de mayo al 30 de septiembre todos los años, el periodo del Plan Calor de 2025, que el "
            "informe de verano de MoMo de ese año aplica a todos los veranos desde 2015. Los planes anteriores iban del "
            "1 de junio al 15 de septiembre; una sola ventana deja comparar los veranos. Lo que MoMo atribuye al calor "
            "fuera de esas fechas sale solo en las cifras exactas.",
            "The summer runs from 16 May to 30 September every year, the period of the Plan Calor 2025, which MoMo's "
            "report for that summer applies to every summer since 2015. Earlier plans ran from 1 June to 15 September; "
            "one window lets the summers be compared. What MoMo attributes to heat outside those dates shows only in "
            "the exact figures."),
        "revisions": tr(
            "MoMo rehace el fichero cada día y corrige los últimos 28 días por el retraso en la notificación de "
            "defunciones, así que las cifras pueden cambiar. Datos hasta el {until}; fichero del {modified}.",
            "MoMo rewrites the file every day and corrects the last 28 days for late death registrations, so the "
            "figures can change. Data to {until}; file of {modified}.").format(
            until=_day(date.fromisoformat(doc["data_until"])), modified=_day(date.fromisoformat(doc["modified"]))),
        "padron": padron,
        "aemet": tr(
            "Los avisos son los naranjas y rojos de AEMET por temperaturas máximas, de su archivo de OpenData, del {a} "
            "al {b}. Una provincia tiene aviso si lo tiene alguna de sus zonas de tierra. AEMET fija sus umbrales por "
            "zona y no son los que usa MoMo.",
            "The warnings are AEMET's orange and red ones for maximum temperatures, from its OpenData archive, from {a} "
            "to {b}. A province has a warning when any of its land zones has one. AEMET sets its thresholds per zone, "
            "and they are not the ones MoMo uses.").format(
            a=_day(date.fromisoformat(av["first"])), b=_day(date.fromisoformat(av["last"]))),
        "source": tr(
            "Fuente: MoMo, Centro Nacional de Epidemiología (ISCIII), datos hasta el {until}; AEMET (Meteoalerta); INE "
            "(Padrón). Elaboración propia; ni el ISCIII ni AEMET avalan este mapa.",
            "Source: MoMo, Centro Nacional de Epidemiología (ISCIII), data to {until}; AEMET (Meteoalerta); INE "
            "(Padrón). Our own work; neither the ISCIII nor AEMET endorses this map.").format(
            until=_day(date.fromisoformat(doc["data_until"]))),
    }
    if gaps:
        out["gap"] = tr("Faltan boletines de avisos {g}: esos días pueden tener menos avisos de los que hubo.",
                        "Warning issuances are missing {g}: those days may show fewer warnings than there were.").format(
            g=join_texts(gaps, "; "))
    return out


def build() -> None:
    if held():
        for name in held():
            (web_dir() / name).unlink(missing_ok=True)
        print(f"    held: MoMo's licence is undecided (DECISIONS F298); {SRC.PREVIEW_ENV}=1 builds a local preview")
        return
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    first, until = date.fromisoformat(src["first"]), date.fromisoformat(src["data_until"])
    spans = summers(first, until)
    years = [y for y, _, _ in spans]
    dates, starts = days_of(spans)
    provinces = {code: cut(src["provinces"][code], first, dates) for code in sorted(PROVINCES)}
    pop, pop_year = populations(load_interim("ine_padron"), years)
    dom, (top, code, year) = domain(provinces, starts, len(dates), years, pop)
    doc = {
        "version": VERSION, "source": SOURCE, "sources": REQUIRES, "vintage": vintage(payload["vintage"]),
        "modified": src["modified"], "data_until": src["data_until"],
        "provisional_from": (until - timedelta(days=PROVISIONAL_DAYS - 1)).isoformat(),
        "window": [f"{m:02d}-{d:02d}" for m, d in WINDOW], "summers": years, "starts": starts, "dates": dates,
        "spain": cut(src["spain"], first, dates), "provinces": provinces,
        "outside": outside(src["spain"], first, spans), "pop": pop, "pop_year": pop_year,
        "domain": dom, "scale": "sqrt", "avisos": warnings(load_interim("aemet_avisos"), dates), "links": LINKS,
    }
    doc["notes"] = notes(doc)
    totals = {y: round(sum(doc["spain"][a:b]), 1) for y, a, b in zip(years, starts, starts[1:] + [len(dates)])}
    print(f"    {len(years)} summers {years[0]}–{years[-1]}, {len(dates)} days; Spain by summer: {totals}")
    print(f"    highest province-summer rate {top:.1f} per 100,000 ({PROVINCES[code][1]}, {year}); domain {dom}")
    nat = doc["avisos"]["spain"]
    print(f"    AEMET: {len(nat)} window days with a land zone in orange or red for heat, "
          f"{sum(1 for _, _, r in nat if r)} with one in red")
    write_web(f"{FILE}.json", doc)


def check(web_dir) -> list[tuple[str, str]]:
    """calor.json: shape (lengths, the 52 provinces, ascending window days, `starts`), no negative value, the provinces
    adding up to Spain within SUM_SLACK per summer, AEMET counts within the province's land zones and inside the
    archive, a Padrón for every summer; a WARN when a summer drifts from MoMo's reports by more than ANCHOR_DRIFT."""
    from ..countries import active

    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        if active().id not in COUNTRIES:
            return []
        why = "MoMo's licence is undecided, DECISIONS F298" if held() else "no MoMo download"
        return [("NOTE", f"{FILE}.json: not built ({why})")]
    if held():
        return [("FAIL", f"{FILE}.json: a local preview of MoMo data whose licence is undecided (DECISIONS F298); "
                         "delete it before publishing")]
    doc = json.loads(path.read_text())
    bad, out = [], []
    dates, starts, years = doc["dates"], doc["starts"], doc["summers"]
    n = len(dates)
    if dates != sorted(set(dates)):
        bad.append("dates are not ascending and distinct")
    if len(starts) != len(years) or any(dates[s][:4] != str(y) for s, y in zip(starts, years)) \
            or any(dates[s - 1][:4] == dates[s][:4] for s in starts[1:]) or (starts and starts[0] != 0):
        bad.append("starts do not match the summers")
    lo, hi = doc["window"]
    if any(not lo <= d[5:] <= hi for d in dates):
        bad.append(f"a day outside {lo}…{hi}")
    if sorted(doc["provinces"]) != sorted(PROVINCES):
        bad.append(f"{len(doc['provinces'])} provinces, expected the 52")
    series = [("ES", doc["spain"]), *doc["provinces"].items()]
    if any(len(s) != n for _, s in series):
        bad.append(f"a series is not {n} days long")
    elif any(v is None or v < 0 for _, s in series for v in s):
        bad.append("a negative or missing value")
    else:
        for y, a, b in zip(years, starts, starts[1:] + [n]):
            nat, prov = sum(doc["spain"][a:b]), sum(sum(s[a:b]) for s in doc["provinces"].values())
            if abs(nat - prov) > SUM_SLACK:
                bad.append(f"{y}: provinces add up to {prov:.1f}, Spain {nat:.1f}")
            if y in ANCHORS and abs(nat - ANCHORS[y]) > ANCHOR_DRIFT * ANCHORS[y]:
                out.append(("WARN", f"{FILE}.json: summer {y} is {nat:.0f}, MoMo's report says {ANCHORS[y]} (MoMo revises)"))
    if missing := [y for y in years if str(y) not in doc["pop"] or sorted(doc["pop"][str(y)]) != sorted([*PROVINCES, SPAIN])]:
        bad.append(f"summers without a Padrón: {missing}")
    av = doc["avisos"]
    span = (av["first"], av["last"])
    for code, rows in [*av["provinces"].items(), ("ES", av["spain"])]:
        cap = sum(av["zones"].values()) if code == "ES" else av["zones"].get(code, 0)
        if any(r > o or o > cap or o <= 0 for _, o, r in rows):
            bad.append(f"AEMET {code}: red over orange-or-red, or more zones than its {cap}")
            break
        if any(not 0 <= k < n or not span[0] <= dates[k] <= span[1] for k, _, _ in rows):
            bad.append(f"AEMET {code}: a day outside the window or the archive")
            break
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad[:8]))]
    totals = ", ".join(f"{y} {sum(doc['spain'][a:b]):.0f}" for y, a, b in zip(years, starts, starts[1:] + [n]))
    return out + [("PASS", f"{FILE}.json: {len(years)} summers, {n} days, 52 provinces, Σ provinces ≈ Spain; {totals}"),
                  ("PASS", f"{FILE}.json: AEMET heat warnings on {len(av['spain'])} days, within each province's land zones")]
