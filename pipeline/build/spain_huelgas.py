"""«Huelgas»: days not worked due to strikes per 1,000 employees, by province and year (DECISIONS A154, A155,
E421-E424, F160).

huelgas.json is a lazy file that only web/js/ext/huelgas (the lens, its dock and the year steps) and the Economy
advisor's «Huelgas» section read; nothing in lenses.json or world.json changes. Each year takes its December edition
of the Ministry of Labour's «Afiliados en Huelgas» series (sources/es/mites_huelgas.py); the year under way takes its
latest edition and is marked `partial`, with Spain's rate in the same months of the year before (`previous`, from
the Ministry's change on the same period) as its only comparison. A complete year whose December edition is still
provisional (the index calls it «Avance», or its note says «Datos provisionales»; when the index gives no label, an
update before FINAL_FROM of the next year) is marked `provisional` until the Ministry replaces it with the final annual
data (E422). A province's rate is

    days not worked in the year ÷ mean of its month-end employees over the months covered × 1,000

with employees as the Ministry counts them for its own ratio (sources/es/ss_afiliados_regimenes.py: all schemes less
RETA and the sea scheme's self-employed). The rates are computed here, once; the browser only shows them.

* **A blank province** (La Rioja in 2020, E422): when exactly one province row of an edition has no figures and the
  source verified every identity without it, its days are TOTAL less the other provinces, listed in `derived`. Two
  blanks in one edition fail. When the edition's table by community gives that province's annual figure (`annual`,
  a one-province community), it goes in the entry and the residual must be within ANNUAL_TOLERANCE of it.
* **Domain**: [floor(p10), nice(p98)] of the provinces' rates over the complete years pooled, the floor rounded down
  to one significant digit, on a log scale; the partial year stays out of it (E422).
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from ..core.lang import Text, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.mites_huelgas import DIFFERENCES_URL, INDEX_URL, METHOD_URL
from ..sources.es.provinces import PROVINCES, display_name
from ..sources.es.ss_afiliados_regimenes import FOLDER, SPAIN
from .lenses import nice
from .texts_es import EN_MONTHS, MONTHS, date_text, vintage

STRIKES = "mites_huelgas"
EMPLOYEES = "ss_afiliados_regimenes"
SOURCES = [STRIKES, EMPLOYEES]
REQUIRES = SOURCES
FILE = "huelgas"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
PER = 1000
RATIO_TOLERANCE = 1e-4  # the partial year's rates against the Ministry's published ratio, relative
DOMAIN_LOW_PERCENTILE = 0.10  # the log scale's floor (a lower rate takes the first colour), one significant digit
DOMAIN_PERCENTILE = 0.98
FINAL_FROM = "03-01"  # without a label on the index, a December edition updated before this day is provisional (E422)
ANNUAL_TOLERANCE = (5, 0.001)  # days, share: a derived figure against the Ministry's annual one (E422)
SIZE_NOTE_KB = 40  # check() notes the file's size; above this it fails

NOTES = {
    "cotizacion": tr(
        "Cada trabajador cuenta en la provincia de la cuenta de cotización de su empresa, como publica el Ministerio. "
        "Una provincia suma las huelgas de su ámbito y lo que en ella tuvieron las huelgas de su comunidad y las "
        "nacionales.",
        "Each worker counts in the province of their employer's contribution account, as the Ministry publishes it. "
        "A province adds the strikes of its own scope and the effect that strikes of its region and national ones had "
        "there."),
    "excluded": tr(
        "Solo cuentan los afiliados a la Seguridad Social del régimen general, del régimen del mar por cuenta ajena y "
        "de la minería del carbón. Quedan fuera los del Régimen de Clases Pasivas del Estado: funcionarios que "
        "ingresaron antes de 2011 en la Administración del Estado, la de Justicia o las Cortes, militares y altos "
        "cargos, entre otros.",
        "Only workers affiliated to the Social Security in the general scheme, the sea scheme as employees and the "
        "coal-mining scheme count. Those under the State's Clases Pasivas scheme are left out: civil servants who "
        "joined the State administration, the justice administration or the Cortes before 2011, the military and "
        "senior officials, among others."),
    "general": tr("Incluye las huelgas generales.", "General strikes are included."),
    "denominator": tr(
        "El divisor son los asalariados: los afiliados a la Seguridad Social el último día de cada mes, sin los "
        "autónomos (RETA) ni los trabajadores del mar por cuenta propia, en media de los meses del periodo. Es la "
        "fórmula del Ministerio para sus jornadas no trabajadas por cada 1000 afiliados.",
        "The divisor is employees: workers affiliated to the Social Security on the last day of each month, without "
        "the self-employed (RETA) or the sea scheme's self-employed, averaged over the months of the period. It is the "
        "Ministry's formula for its days not worked per 1,000 affiliates."),
    "editions": tr(
        "El Ministerio revisa los meses anteriores en cada avance mensual, así que cada año sale de su avance de "
        "diciembre. Unos meses después del cierre del año, el avance de diciembre se sustituye por los datos anuales "
        "definitivos; hasta entonces ese año se marca como provisional.",
        "The Ministry revises earlier months in every monthly release, so each year comes from its December release. "
        "A few months after the year ends, the December release is replaced with the final annual data; until then "
        "that year is marked provisional."),
    "other_series": tr(
        "El Ministerio publica otra estadística de huelgas, «Conflictos Desarrollados», con los cuestionarios de las "
        "autoridades laborales. No incluye las huelgas generales ni las de sector de ámbito nacional, así que sus "
        "cifras no coinciden con estas.",
        "The Ministry publishes another strike statistic, «Conflictos Desarrollados», from the labour authorities' "
        "questionnaires. It leaves out general strikes and national sector strikes, so its figures differ from these."),
}
PARTIAL = tr(
    "{year} llega hasta {to}, con datos provisionales actualizados el {updated}. No se compara con los años completos "
    "ni cuenta para fijar la escala de colores.",
    "{year} runs to {to}, with provisional data updated on {updated}. It is not compared with the full years and does "
    "not count towards setting the colour scale.")
PROVISIONAL = tr(
    "Los datos de {year} son provisionales (actualizados el {updated}) hasta que el Ministerio publique los "
    "definitivos.",
    "The figures for {year} are provisional (updated on {updated}) until the Ministry publishes the final ones.")
DERIVED = tr(
    "En {year} la fila de {name} está vacía en el avance de diciembre. Sus jornadas son el total de España menos las "
    "demás provincias: {days}.",
    "In {year} the {name} row is empty in the December release. Its days are Spain's total less the other provinces: "
    "{days}.")
DERIVED_ANNUAL = tr(
    " La tabla anual por comunidades del mismo avance da {annual}: esa tabla y la de meses se separan en unas pocas "
    "jornadas en casi todas las comunidades, y aquí se usa la de meses para que las provincias sumen el total de "
    "España.",
    " The same release's annual table by region gives {annual}: that table and the monthly one differ by a few days "
    "in almost every region, and the monthly one is used here so that the provinces add up to Spain's total.")


def month_name(month: int) -> Text:
    return tr(MONTHS[month - 1], EN_MONTHS[month - 1])


def months_of(year: int, to: str) -> list[str]:
    return [f"{year}-{m:02d}" for m in range(1, int(to[5:]) + 1)]


def edition_days(e: dict, year: int) -> tuple[dict[str, int], list[dict]]:
    """({code: days} of all 52 provinces, derived entries) of an edition: a single blank province takes TOTAL less the
    others, checked against the Ministry's annual figure when the edition has one; two or more fail."""
    blank = e.get("blank", [])
    if len(blank) > 1:
        raise ValueError(f"{STRIKES} {year}: {len(blank)} blank provinces {blank}, only one can be derived")
    days = dict(e["provinces"])
    derived = []
    for code in blank:
        v = e["total"] - sum(days.values())
        if v < 0:
            raise ValueError(f"{STRIKES} {year}: blank province {code} would have {v} days")
        days[code] = v
        entry = {"province": code, "year": year, "days": v}
        if (annual := (e.get("annual") or {}).get(code)) is not None:
            if not near_annual(v, annual):
                raise ValueError(f"{STRIKES} {year}: blank province {code} would have {v} days, the Ministry's annual "
                                 f"table gives {annual}")
            entry["annual"] = annual
        derived.append(entry)
    if set(days) != set(PROVINCES):
        raise ValueError(f"{STRIKES} {year}: provinces {sorted(set(PROVINCES) ^ set(days))} missing or unknown")
    return days, derived


def near_annual(days: int, annual: int) -> bool:
    days_off, share_off = ANNUAL_TOLERANCE
    return abs(days - annual) <= max(days_off, share_off * annual)


def is_provisional(e: dict, year: int) -> bool:
    """A complete year's December edition before the final annual data: what the source says (the index's «Avance» or
    the note's «Datos provisionales»), and the date rule only when it could not tell (E422)."""
    if e.get("provisional") is not None:
        return e["provisional"]
    return e["updated"] < f"{year + 1}-{FINAL_FROM}"


def floor1(v: float) -> float:
    """v rounded down to one significant digit (3.32 → 3, 0.47 → 0.4)."""
    mag = 10 ** math.floor(math.log10(v))
    return round(math.floor(v / mag) * mag, 10)


def mean_employees(emp: dict, months: list[str], wanted: list[str], code: str) -> float:
    idx = {m: k for k, m in enumerate(months)}
    if gap := [m for m in wanted if m not in idx]:
        raise ValueError(f"{EMPLOYEES}: no employees for {gap[:3]} (fetch it again: the saved query must reach the "
                         "last month of the strikes)")
    return sum(emp[code][idx[m]] for m in wanted) / len(wanted)


def same_period(e: dict, year: int, emp: dict, months: list[str]) -> dict:
    """Spain in the same months of the year before a partial year: the Ministry's days (its table by community: the
    year's days less their change on the same period) over the mean employees of those months. The table's days so far
    must agree with the edition's TOTAL as the annual figure does (ANNUAL_TOLERANCE)."""
    p = e["previous"]
    if not near_annual(e["total"], p["total"]):
        raise ValueError(f"{STRIKES} {year}: the table by community gives {p['total']} days so far, TOTAL {e['total']}")
    before = year - 1
    mean = mean_employees(emp, months, months_of(before, f"{before}-{e['to'][5:]}"), SPAIN)
    return {"year": before, "days": p["days"], "employees": round(mean), "rate": round(p["days"] / mean * PER, 2)}


def percentile(values: list[float], p: float) -> float:
    """The p-quantile with linear interpolation between order statistics."""
    s = sorted(values)
    k = (len(s) - 1) * p
    lo = math.floor(k)
    return s[lo] if lo == len(s) - 1 else s[lo] + (s[lo + 1] - s[lo]) * (k - lo)


def compute(strikes: dict, employees: dict) -> dict:
    """Everything huelgas.json holds but its texts: years, partial year, per-province and Spain's days, employees and
    rates, derived rows, editions and domain. Checks the partial year's rates against the Ministry's ratio."""
    eds = {int(y): e for y, e in strikes["editions"].items()}
    years = sorted(eds)
    if years != list(range(years[0], years[-1] + 1)):
        raise ValueError(f"{STRIKES}: years {years} are not contiguous")
    partial = [y for y in years if not eds[y]["to"].endswith("-12")]
    if partial and partial != [years[-1]]:
        raise ValueError(f"{STRIKES}: partial years {partial}; only the last can be")
    codes = sorted(PROVINCES)
    months, emp = employees["months"], employees["employees"]
    prov = {c: {"days": [], "employees": [], "rate": []} for c in codes}
    spain = {"days": [], "employees": [], "rate": []}
    derived, raw_rates = [], {}
    for y in years:
        e = eds[y]
        days, d = edition_days(e, y)
        derived += d
        covered = months_of(y, e["to"])
        for c in codes:
            mean = mean_employees(emp, months, covered, c)
            rate = days[c] / mean * PER
            raw_rates[(c, y)] = rate
            prov[c]["days"].append(days[c])
            prov[c]["employees"].append(round(mean))
            prov[c]["rate"].append(round(rate, 2))
        total = sum(days.values())
        if total != e["total"]:
            raise ValueError(f"{STRIKES} {y}: provinces add up to {total}, TOTAL {e['total']}")
        mean = mean_employees(emp, months, covered, SPAIN)
        spain["days"].append(total)
        spain["employees"].append(round(mean))
        spain["rate"].append(round(total / mean * PER, 2))
        raw_rates[(SPAIN, y)] = total / mean * PER
        for code, ratio in (e.get("ratio") or {}).items():
            mine = raw_rates[(code, y)]
            if abs(mine - ratio) > RATIO_TOLERANCE * max(ratio, 1e-9) and not (ratio == 0 == mine):
                raise ValueError(f"{FILE} {y} {code}: {mine:.6f} days per 1,000 against the Ministry's {ratio:.6f}")
    previous = {y: same_period(eds[y], y, emp, months) for y in partial if eds[y].get("previous")}
    full = [y for y in years if y not in partial]
    pooled = [raw_rates[(c, y)] for c in codes for y in full]
    hi = nice(percentile(pooled, DOMAIN_PERCENTILE), True)
    lo = floor1(percentile([v for v in pooled if v > 0], DOMAIN_LOW_PERCENTILE))
    default = full[-1]
    return {
        "years": years,
        "partial": {str(y): {"from": f"{y}-01", "to": eds[y]["to"], "updated": eds[y]["updated"],
                             **({"previous": previous[y]} if y in previous else {})} for y in partial},
        "provisional": {str(y): {"updated": eds[y]["updated"]} for y in full if is_provisional(eds[y], y)},
        "default_year": default, "provinces": prov, "spain": spain, "derived": derived,
        "editions": {str(y): {"file": eds[y]["file"], "updated": eds[y]["updated"]} for y in years},
        "domain": [lo, hi], "scale": "log",
    }


def notes(computed: dict) -> dict:
    out = dict(NOTES)
    for y, p in computed["partial"].items():
        out["partial"] = PARTIAL.format(year=y, to=month_name(int(p["to"][5:])),
                                        updated=date_text(date.fromisoformat(p["updated"])))
    if computed["provisional"]:
        out["provisional"] = Text(**{lang: " ".join(
            PROVISIONAL[lang].format(year=y, updated=date_text(date.fromisoformat(p["updated"]))[lang])
            for y, p in computed["provisional"].items()) for lang in ("es", "en")})
    if computed["derived"]:
        out["derived"] = Text(**{
            lang: " ".join(DERIVED[lang].format(year=d["year"], name=display_name(PROVINCES[d["province"]][1]),
                                                days=d["days"])
                           + (DERIVED_ANNUAL[lang].format(annual=d["annual"]) if "annual" in d else "")
                           for d in computed["derived"])
            for lang in ("es", "en")})
    return out


def doc(strikes_payload: dict, employees_payload: dict) -> dict:
    """huelgas.json (docs/DATA_CONTRACTS.md)."""
    computed = compute(strikes_payload["data"], employees_payload["data"])
    v1, v2 = vintage(strikes_payload["vintage"]), vintage(employees_payload["vintage"])
    return {
        "version": 1, "sources": SOURCES,
        "vintage": tr(f"Huelgas: {v1['es']}. Asalariados: {v2['es']}.", f"Strikes: {v1['en']}. Employees: {v2['en']}."),
        **computed,
        "notes": notes(computed),
        "links": {"stats": INDEX_URL, "method": METHOD_URL, "differences": DIFFERENCES_URL, "pxweb": FOLDER},
    }


def build() -> None:
    out = doc(load_interim_payload(STRIKES), load_interim_payload(EMPLOYEES))
    write_web(f"{FILE}.json", out)
    k = out["years"].index(out["default_year"])
    print(f"    {FILE}.json: {out['years'][0]}–{out['years'][-1]}, Spain {out['default_year']} "
          f"{out['spain']['rate'][k]} per 1,000; domain {out['domain']}; derived {out['derived']}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """huelgas.json against its own invariants and the interims (A155). Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_huelgas)")]
    try:
        strikes = load_interim(STRIKES)
    except FileNotFoundError as e:
        return [("FAIL", f"{FILE}: {e}")]
    return check_doc(json.loads(path.read_text()), strikes, path.stat().st_size)


def check_doc(d: dict, strikes: dict, size: int = 0) -> list[tuple[str, str]]:
    bad = []
    years = d.get("years", [])
    n = len(years)
    if not years or years != list(range(years[0], years[0] + n)):
        return [("FAIL", f"{FILE}: years {years} are not contiguous")]
    partial = sorted(int(y) for y in d.get("partial", {}))
    if partial and partial != years[-1:]:
        bad.append(f"partial years {partial}: only the last can be")
    provisional = sorted(int(y) for y in d.get("provisional", {}))
    if set(provisional) - set(years) or set(provisional) & set(partial):
        bad.append(f"provisional years {provisional} must be complete years of the file")
    for y, e in strikes["editions"].items():
        if int(y) not in partial and e["to"].endswith("-12") and is_provisional(e, int(y)) != (int(y) in provisional):
            bad.append(f"{y}: provisional in the interim is {is_provisional(e, int(y))}, not in the file")
    for y, p in d.get("partial", {}).items():
        prev, src = p.get("previous"), strikes["editions"].get(y, {}).get("previous")
        if (prev is None) != (src is None):
            bad.append(f"{y}: the same period of {int(y) - 1} is in only one of the file and the interim")
        elif prev and (prev["year"] != int(y) - 1 or prev["days"] != src["days"] or prev["employees"] <= 0
                       or abs(prev["rate"] - prev["days"] / prev["employees"] * PER) > 0.006 + 1e-4 * prev["rate"]):
            bad.append(f"{y}: the same period {prev} is not the interim's days ÷ employees × 1000")
    provs = d.get("provinces", {})
    if sorted(provs) != sorted(PROVINCES):
        bad.append(f"{len(provs)} provinces, not the 52")
    rows = {**provs, SPAIN: d.get("spain", {})}
    shaped = sorted(provs) == sorted(PROVINCES)  # the cross-checks below need every row with an entry per year
    for code, r in rows.items():
        arrays = [r.get(k, []) for k in ("days", "employees", "rate")]
        if any(len(a) != n for a in arrays):
            bad.append(f"{code}: arrays of {[len(a) for a in arrays]} for {n} years")
            shaped = False
            continue
        days, emp, rate = arrays
        if any(v < 0 for v in days + rate):
            bad.append(f"{code}: a negative value")
        if any(e <= 0 for e in emp):
            bad.append(f"{code}: employees ≤ 0")
            shaped = False
            continue
        if off := [years[k] for k in range(n) if abs(rate[k] - days[k] / emp[k] * PER) > 0.006 + 1e-4 * rate[k]]:
            bad.append(f"{code}: rate is not days ÷ employees × 1000 in {off}")
    if shaped:
        for k, y in enumerate(years):
            if (s := sum(provs[c]["days"][k] for c in provs)) != d["spain"]["days"][k]:
                bad.append(f"{y}: provinces add up to {s} days, Spain {d['spain']['days'][k]}")
            e = strikes["editions"].get(str(y), {})
            for code, ratio in (e.get("ratio") or {}).items():
                r = rows[code]
                mine = r["days"][k] / r["employees"][k] * PER  # rounded employees: within 1e-4 for the smallest
                if abs(mine - ratio) > RATIO_TOLERANCE * max(ratio, 1e-9) and not (ratio == 0 == mine):
                    bad.append(f"{y} {code}: {mine:.5f} per 1,000 against the Ministry's {ratio:.5f}")
        for dv in d.get("derived", []):
            e = strikes["editions"].get(str(dv["year"]), {})
            if dv["province"] not in e.get("blank", []):
                bad.append(f"derived {dv} is not blank in the interim")
            elif dv.get("annual") != (e.get("annual") or {}).get(dv["province"]) or (
                    "annual" in dv and not near_annual(dv["days"], dv["annual"])):
                bad.append(f"derived {dv}: the Ministry's annual figure is missing, another or too far")
            elif dv["year"] not in years or provs[dv["province"]]["days"][years.index(dv["year"])] != dv["days"]:
                bad.append(f"derived {dv} is not the file's figure")
        for y, e in strikes["editions"].items():
            if e.get("blank") and not any(dv["year"] == int(y) for dv in d.get("derived", [])):
                bad.append(f"{y}: blank provinces {e['blank']} not derived")
    lo, hi = d.get("domain", [0, 0])
    if not 0 < lo < hi:
        bad.append(f"domain {d.get('domain')}")
    if size > SIZE_NOTE_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_NOTE_KB} kB")
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    k = years.index(d["default_year"])
    return [("NOTE", f"{FILE}.json: {size / 1e3:.0f} kB"),
            ("PASS", f"{FILE}: 52 provinces × {n} years ({years[0]}–{years[-1]}"
                     f"{', ' + str(partial[0]) + ' partial' if partial else ''}); Spain {d['default_year']} "
                     f"{d['spain']['rate'][k]} days per 1,000 employees; {len(d.get('derived', []))} derived")]
