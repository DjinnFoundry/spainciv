"""«Invenciones»: national patent and utility model applications per 100,000 residents, by province and year, and the
Unciv inventive trait (DECISIONS A280, E580-E583, F240).

patentes.json is a lazy file that only web/js/ext/patentes (the lens and its dock) and the Knowledge advisor's
applications section read; nothing in lenses.json or world.json changes, and the Science yield stays R&D personnel
(E583). Each year comes from the newest OEPM edition that has it (sources/es/oepm_invenciones.py). A province's rate is

    applications from residents of the province in the year ÷ its Padrón residents on 1 January of that year × 100,000

for patents, utility models and both («invenciones», the OEPM's own word for the two). The rates are computed here,
once; the browser only shows them.

* **Years**: only complete years get a map (`years`); a complete year without the Padrón of its 1 January is left out
  and `check` warns. The year under way (`partial`) is Spain only: its applications so far and those of the same months
  of the year before, from the monthly columns, never a rate (E580).
* **Domain**: one linear scale per measure, [0, nice(p98)] of the provinces' rates over the complete years pooled. A
  log scale would not fit: Ceuta had none in 2024.
* **Spain**: the applications of the 52 provinces, so the rate divides residents' applications by residents; the
  OEPM's «No Residentes; No Consta» are kept apart (`non_resident`) for the exact figures.
* **The trait** (E581): over the last TRAIT_YEARS complete years pooled, a community's applications (both kinds,
  residents) ÷ the sum of its Padrón residents of those years × 100,000; Spain's the same over the 52 provinces. A
  community gets the trait when the lower end of the exact 95 % Poisson interval of its count (Garwood), as a rate,
  is above Spain's rate: above Spain by more than one year's chance would give. Ceuta and Melilla are city-states in
  the mod and take no trait, but their pooled rate is there too (`city_state`), for the advisor's bars. The bonus
  (`science`) is unciv.INVENTION_SCIENCE. spain_unciv and the advisor read `trait` from this file; nothing else
  computes it.
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from ..core.lang import Text, tr
from ..core.stats import percentile
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.oepm_invenciones import KINDS, PAGES, REPORT_URL, REUSE_URL
from ..sources.es.provinces import COMMUNITIES, COMMUNITY_NAMES, PROVINCES
from .lenses import nice
from .unciv import INVENTION_SCIENCE
from .texts_es import EN_MONTHS, MONTHS, date_text, vintage

SOURCE = "oepm_invenciones"
PADRON = "ine_padron"
SOURCES = [SOURCE, PADRON]
REQUIRES = SOURCES
FILE = "patentes"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)
PER = 100_000
BOTH = "invenciones"
MEASURES = [BOTH, *KINDS]
DOMAIN_PERCENTILE = 98
TRAIT_YEARS = 2
CONFIDENCE = 0.95
CITY_STATES = ("18", "19")  # Ceuta and Melilla: city-states in the Unciv mod
SIZE_NOTE_KB = 30  # check() notes the file's size; above this it fails
SMALL = {"patentes": 5, BOTH: 10}  # the «small» note counts the provinces at or below these a year
TRAIT_KEYS = ("count", "residents", "rate", "lower")  # what check_doc recomputes of each community

NOTES = {
    "domicile": tr(
        "Cada solicitud cuenta en la provincia del domicilio de su primer solicitante, como publica la OEPM. Una "
        "empresa solicita desde su sede, que no siempre está donde se hizo la invención, y eso suma en las "
        "provincias con muchas sedes, como Madrid.",
        "Each application counts in the province of its first applicant's domicile, as the OEPM publishes it. A firm "
        "files from its head office, which is not always where the invention was made, and that adds to provinces "
        "with many head offices, such as Madrid."),
    "route": tr(
        "Son las solicitudes presentadas en la OEPM, incluidas las internacionales (PCT) que entran en su fase "
        "nacional. No cuentan las que se presentan directamente en la Oficina Europea de Patentes.",
        "These are the applications filed at the OEPM, international (PCT) ones in their national phase included. "
        "Applications filed directly at the European Patent Office are not counted."),
    "kinds": tr(
        "Una patente dura 20 años y pasa un examen de fondo; un modelo de utilidad protege invenciones más sencillas, dura "
        "10 años y no tiene ese examen. La OEPM llama a las dos «invenciones».",
        "A patent lasts 20 years and goes through a substantive examination; a utility model protects simpler "
        "inventions, lasts 10 years and has no such examination. The OEPM calls both «invenciones», inventions."),
    "divisor": tr(
        "El divisor son los residentes del Padrón a 1 de enero de cada año (INE). Las solicitudes de no residentes o "
        "sin provincia conocida no cuentan en ninguna provincia ni en la tasa de España.",
        "The divisor is the Padrón residents on 1 January of each year (INE). Applications from non-residents or "
        "without a known province count in no province and not in Spain's rate."),
}
SMALL_NOTE = tr(
    "Entre {first} y {last}, {patentes} de las 52 provincias pidieron cada año cinco solicitudes de patente o menos, y "
    "{both}, diez o menos contando también los modelos de utilidad. Con tan pocas, su puesto en la lista cambia mucho "
    "por azar de un año a otro. Por eso ninguna frase nombra a las de arriba ni a las de abajo.",
    "From {first} to {last}, {patentes} of the 52 provinces filed five patent applications or fewer each year, and "
    "{both} filed ten or fewer counting utility models too. With so few, their place in the list moves a lot by chance "
    "from one year to the next. That is why no sentence names the ones at the top or at the bottom.")
PARTIAL = tr(
    "{year} llega hasta {to}, con datos provisionales actualizados el {updated}. Solo se compara con los mismos meses "
    "de {previous} y no tiene tasa por habitante.",
    "{year} runs to {to}, with provisional data updated on {updated}. It is only compared with the same months of "
    "{previous} and has no rate per resident.")
TRAIT_RULE = tr(
    "Con los dos últimos años completos juntos ({years}), las solicitudes de residentes de cada comunidad, patentes y "
    "modelos de utilidad, entre la suma de sus residentes de esos años, por 100.000. Tiene el rasgo una comunidad si "
    "el extremo inferior del intervalo de Poisson exacto al 95 % de su recuento (Garwood), pasado a tasa, queda por "
    "encima de la tasa de España ({spain}): por encima de España más de lo que daría el azar de un año a otro. Es una "
    "convención nuestra.",
    "With the last two complete years together ({years}), each region's applications from residents, patents and "
    "utility models, over the sum of its residents in those years, per 100,000. A region gets the trait when the "
    "lower end of the exact 95% Poisson interval of its count (Garwood), as a rate, is above Spain's rate ({spain}): "
    "above Spain by more than chance would give from one year to the next. It is our convention.")


# ------------------------------------------------------------------ the exact Poisson interval


def poisson_cdf(k: int, lam: float) -> float:
    """P(X ≤ k) for X ~ Poisson(lam)."""
    if lam <= 0:
        return 1.0
    return min(1.0, sum(math.exp(i * math.log(lam) - lam - math.lgamma(i + 1)) for i in range(k + 1)))


def garwood_lower(k: int, confidence: float = CONFIDENCE) -> float:
    """The lower end of the exact two-sided Poisson interval of a count k (Garwood 1936): the λ at which
    P(X ≥ k) = (1 - confidence) / 2; 0 for k = 0. Bisection, so the standard library is enough."""
    if k <= 0:
        return 0.0
    tail = (1 - confidence) / 2
    lo, hi = 0.0, float(k)
    for _ in range(200):
        mid = (lo + hi) / 2
        if 1 - poisson_cdf(k - 1, mid) < tail:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ------------------------------------------------------------------ the figures


def residents(padron: dict, code: str | None, year: int) -> int | None:
    pop = (padron["nation"] if code is None else padron["provinces"][code]["pop"])
    return pop.get(str(year))


def rate(count: int, people: int) -> float:
    return round(count / people * PER, 2)


def year_totals(e: dict, months: int | None = None) -> dict[str, int]:
    """{province code: applications} of a year's entry over its first `months` months (all it covers by default)."""
    n = e["months"] if months is None else months
    if n > e["months"]:
        raise ValueError(f"{SOURCE}: {n} months asked of an entry that covers {e['months']}")
    return {c: sum(v[:n]) for c, v in e["provinces"].items()}


def compute(oepm: dict, padron: dict) -> dict:
    """Everything patentes.json holds but its texts."""
    kinds = oepm["kinds"]
    all_years = sorted(int(y) for y in kinds[KINDS[0]]["years"])
    if sorted(int(y) for y in kinds[KINDS[1]]["years"]) != all_years:
        raise ValueError(f"{SOURCE}: the two kinds cover different years")
    entry = lambda kind, y: kinds[kind]["years"][str(y)]  # noqa: E731
    months = {y: {entry(k, y)["months"] for k in KINDS} for y in all_years}
    if any(len(m) != 1 for m in months.values()):
        raise ValueError(f"{SOURCE}: the two kinds cover different months in a year {months}")
    complete = [y for y in all_years if months[y] == {12}]
    partial = [y for y in all_years if months[y] != {12}]
    if partial and partial != all_years[-1:]:
        raise ValueError(f"{SOURCE}: partial years {partial}; only the last can be")
    years = [y for y in complete if residents(padron, None, y) is not None
             and all(residents(padron, c, y) is not None for c in PROVINCES)]
    if not years:
        raise ValueError(f"{SOURCE}: no complete year with the Padrón of its 1 January")
    codes = sorted(PROVINCES)
    counts = {k: {y: year_totals(entry(k, y)) for y in years} for k in KINDS}

    def row(members: list[str] | None) -> dict:
        """The figures of a set of provinces (None: Spain, whose residents are the nation's)."""
        group = codes if members is None else members
        out = {k: [sum(counts[k][y][c] for c in group) for y in years] for k in KINDS}
        out["residents"] = [residents(padron, None, y) if members is None
                            else sum(residents(padron, c, y) for c in members) for y in years]
        both = [out[KINDS[0]][i] + out[KINDS[1]][i] for i in range(len(years))]
        out["rate"] = {BOTH: [rate(v, p) for v, p in zip(both, out["residents"])],
                       **{k: [rate(v, p) for v, p in zip(out[k], out["residents"])] for k in KINDS}}
        return out

    provinces = {c: row([c]) for c in codes}
    spain = row(None) | {"non_resident": {k: [sum(entry(k, y)["non_resident"][:12]) for y in years] for k in KINDS}}
    communities = {c: {"name": COMMUNITY_NAMES[c], **row(provs)} for c, (_, provs) in COMMUNITIES.items()}
    domain = {m: [0, nice(percentile([v for p in provinces.values() for v in p["rate"][m]], DOMAIN_PERCENTILE), True)]
              for m in MEASURES}
    out_partial = {}
    for y in partial:
        n = months[y].pop()
        prev = y - 1
        out_partial[str(y)] = {
            "to": n, "provisional": any(entry(k, y)["provisional"] for k in KINDS),
            **{k: sum(year_totals(entry(k, y)).values()) for k in KINDS},
            "previous": {"year": prev, **{k: sum(year_totals(entry(k, prev), n).values()) for k in KINDS}}
            if str(prev) in kinds[KINDS[0]]["years"] else None,
        }
    return {"years": years, "default_year": years[-1], "measures": MEASURES, "domain": domain,
            "provinces": provinces, "spain": spain, "communities": communities, "partial": out_partial,
            "trait": trait(years, provinces, spain)}


def trait(years: list[int], provinces: dict, spain: dict) -> dict:
    """The inventive trait (E581): the last TRAIT_YEARS complete years pooled, both kinds, residents; Garwood's lower
    bound of each community's count, as a rate, against Spain's rate."""
    if len(years) < TRAIT_YEARS:
        raise ValueError(f"{FILE}: the trait needs {TRAIT_YEARS} complete years, there are {years}")
    idx = range(len(years) - TRAIT_YEARS, len(years))
    pooled = lambda r: (sum(r[k][i] for k in KINDS for i in idx), sum(r["residents"][i] for i in idx))  # noqa: E731
    s_count, s_people = pooled(spain)
    s_rate = s_count / s_people * PER
    comms = {}
    for code, (_, provs) in COMMUNITIES.items():
        count = sum(pooled(provinces[p])[0] for p in provs)
        people = sum(pooled(provinces[p])[1] for p in provs)
        comms[code] = {"count": count, "residents": people, "rate": round(count / people * PER, 2)}
        if code in CITY_STATES:  # rated for the advisor's bars, no trait in the mod
            comms[code]["city_state"] = True
            continue
        lower = garwood_lower(count) / people * PER
        comms[code] |= {"lower": round(lower, 2), "above": lower > s_rate}
    return {"years": [years[i] for i in idx], "spain_rate": round(s_rate, 2), "confidence": CONFIDENCE,
            "science": INVENTION_SCIENCE, "communities": comms,
            "above": [c for c, v in comms.items() if v.get("above")]}


def span(lo: int, hi: int) -> Text:
    """«de 13 a 16» / «13 to 16», or the one number when both ends agree."""
    return tr(str(lo), str(lo)) if lo == hi else tr(f"de {lo} a {hi}", f"{lo} to {hi}")


def small_counts(computed: dict) -> dict[str, tuple[int, int]]:
    """{measure: (fewest, most)} provinces a year at or below SMALL[measure] applications, over the complete years."""
    provinces, n = computed["provinces"], len(computed["years"])
    count = lambda p, m, i: p[KINDS[0]][i] + p[KINDS[1]][i] if m == BOTH else p[m][i]  # noqa: E731
    per_year = {m: [sum(count(p, m, i) <= cap for p in provinces.values()) for i in range(n)]
                for m, cap in SMALL.items()}
    return {m: (min(v), max(v)) for m, v in per_year.items()}


def notes(computed: dict, updated: str) -> dict:
    out = dict(NOTES)
    small = {m: span(*v) for m, v in small_counts(computed).items()}
    years = computed["years"]
    out["small"] = Text(**{lang: SMALL_NOTE[lang].format(first=years[0], last=years[-1], patentes=small["patentes"][lang],
                                                         both=small[BOTH][lang]) for lang in ("es", "en")})
    for y, p in computed["partial"].items():
        out["partial"] = Text(**{lang: PARTIAL[lang].format(
            year=y, to=(MONTHS if lang == "es" else EN_MONTHS)[p["to"] - 1],
            updated=date_text(date.fromisoformat(updated))[lang], previous=int(y) - 1) for lang in ("es", "en")})
    t = computed["trait"]
    spain = {"es": f"{t['spain_rate']:.2f}".replace(".", ","), "en": f"{t['spain_rate']:.2f}"}
    out["trait"] = Text(**{lang: TRAIT_RULE[lang].format(years=f"{t['years'][0]}-{t['years'][-1]}", spain=spain[lang])
                           for lang in ("es", "en")})
    return out


def padron_years(years: list[int]) -> Text:
    """The Padrón editions the rates divide by: «INE Padrón, 1 de enero de 2024 y 2025»."""
    es = ", ".join(map(str, years[:-1])) + " y " + str(years[-1]) if len(years) > 1 else str(years[0])
    en = ", ".join(map(str, years[:-1])) + " and " + str(years[-1]) if len(years) > 1 else str(years[0])
    return tr(f"INE Padrón, 1 de enero de {es}", f"INE Padrón, 1 January {en}")


def doc(oepm_payload: dict, padron_payload: dict) -> dict:
    """patentes.json (docs/DATA_CONTRACTS.md)."""
    data = oepm_payload["data"]
    computed = compute(data, padron_payload["data"])
    v1, v2 = vintage(oepm_payload["vintage"]), padron_years(computed["years"])
    return {
        "version": 1, "sources": SOURCES,
        "vintage": tr(f"Solicitudes: {v1['es']}. Residentes: {v2['es']}.",
                      f"Applications: {v1['en']}. Residents: {v2['en']}."),
        "updated": data["updated"],
        **computed,
        "notes": notes(computed, data["updated"]),
        "links": {"patentes": PAGES["patentes"][0], "modelos_utilidad": PAGES["modelos_utilidad"][0],
                  "report": REPORT_URL, "reuse": REUSE_URL},
    }


def build() -> None:
    out = doc(load_interim_payload(SOURCE), load_interim_payload(PADRON))
    write_web(f"{FILE}.json", out)
    k = out["years"].index(out["default_year"])
    print(f"    {FILE}.json: {out['years'][0]}–{out['years'][-1]}, Spain {out['default_year']} "
          f"{out['spain']['rate'][BOTH][k]} per 100,000; domain {out['domain']}; trait {out['trait']['above']}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """patentes.json against its own invariants and the interim (A280). Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_patentes)")]
    try:
        oepm = load_interim(SOURCE)
    except FileNotFoundError as e:
        return [("FAIL", f"{FILE}: {e}")]
    return check_doc(json.loads(path.read_text()), oepm, path.stat().st_size)


def trait_problems(t: dict, again: dict) -> list[str]:
    """What of a file's `trait` differs from the rule recomputed on its own provinces (`again`)."""
    bad = []
    if again["above"] != t.get("above") or abs(again["spain_rate"] - t.get("spain_rate", -1)) > 0.006:
        bad.append(f"trait: {t.get('above')} is not the rule's {again['above']}")
    for k in ("years", "science"):
        if t.get(k) != again[k]:
            bad.append(f"trait {k}: {t.get(k)} is not {again[k]}")
    comms = t.get("communities", {})
    if sorted(comms) != sorted(again["communities"]):
        return bad + [f"trait: communities {sorted(comms)}, not the {len(again['communities'])} of the rule"]
    for c, want in again["communities"].items():
        got = comms[c]
        if bool(got.get("city_state")) != bool(want.get("city_state")) or got.get("above") != want.get("above"):
            bad.append(f"trait community {c}: city_state or above is not the rule's")
        for k in TRAIT_KEYS:
            if (k in want) != (k in got) or (k in want and abs(got[k] - want[k]) > 0.006):
                bad.append(f"trait community {c}: {k} {got.get(k)} is not the rule's {want.get(k)}")
    return bad


def errata_notes(oepm: dict) -> list[tuple[str, str]]:
    """A NOTE for each OEPM cell the interim replaced (sources/es/oepm_invenciones.py, ERRATUM), so an override is
    seen and its disappearance noticed."""
    return [("NOTE", f"{FILE}: OEPM erratum, {kind} {y} month {e['month']}: TOTAL {e['published']} published, "
                     f"{e['used']} used (the sum of its provinces)")
            for kind in KINDS for y, entry in oepm["kinds"][kind]["years"].items() for e in entry.get("errata", [])]


def check_doc(d: dict, oepm: dict, size: int = 0) -> list[tuple[str, str]]:
    bad, warn = [], []
    years = d.get("years", [])
    n = len(years)
    kinds = oepm["kinds"]
    complete = sorted(int(y) for y, e in kinds[KINDS[0]]["years"].items() if e["months"] == 12)
    if not years or not set(years) <= set(complete):
        return [("FAIL", f"{FILE}: years {years} are not complete years of the interim {complete}")]
    if missing := [y for y in complete if y not in years]:
        warn.append(f"complete years {missing} left out (no Padrón of their 1 January yet?)")
    provs = d.get("provinces", {})
    if sorted(provs) != sorted(PROVINCES):
        bad.append(f"{len(provs)} provinces, not the 52")
    shaped = sorted(provs) == sorted(PROVINCES)
    for code, r in {**provs, "ES": d.get("spain", {}), **{f"C{c}": v for c, v in d.get("communities", {}).items()}}.items():
        arrays = [r.get(k, []) for k in (*KINDS, "residents")] + [r.get("rate", {}).get(m, []) for m in MEASURES]
        if any(len(a) != n for a in arrays):
            bad.append(f"{code}: arrays of {[len(a) for a in arrays]} for {n} years")
            shaped = False
            continue
        if any(v < 0 for a in arrays for v in a) or any(p <= 0 for p in r["residents"]):
            bad.append(f"{code}: a negative count or residents ≤ 0")
            shaped = False
            continue
        for m in MEASURES:
            for i in range(n):
                count = r[KINDS[0]][i] + r[KINDS[1]][i] if m == BOTH else r[m][i]
                if abs(r["rate"][m][i] - count / r["residents"][i] * PER) > 0.006:
                    bad.append(f"{code} {years[i]}: the {m} rate is not count ÷ residents × 100,000")
    if shaped:
        for i, y in enumerate(years):
            for k in KINDS:
                e = kinds[k]["years"][str(y)]
                if any(provs[c][k][i] != sum(e["provinces"][c]) for c in provs):
                    bad.append(f"{y} {k}: a province is not the interim's")
                if (s := sum(provs[c][k][i] for c in provs)) != d["spain"][k][i]:
                    bad.append(f"{y} {k}: provinces add up to {s}, Spain {d['spain'][k][i]}")
                if s + d["spain"]["non_resident"][k][i] != sum(e["total"]):
                    bad.append(f"{y} {k}: Spain and the non-residents do not add up to the OEPM's TOTAL")
        for c, (_, members) in COMMUNITIES.items():
            com = d.get("communities", {}).get(c)
            if not com or any(com[k] != [sum(provs[p][k][i] for p in members) for i in range(n)] for k in KINDS):
                bad.append(f"community {c} is not the sum of its provinces")
    for y, p in d.get("partial", {}).items():
        e = {k: kinds[k]["years"].get(y) for k in KINDS}
        if any(v is None or v["months"] != p["to"] or v["months"] == 12 for v in e.values()):
            bad.append(f"partial {y} does not match the interim")
        elif any(p[k] != sum(sum(v[:p["to"]]) for v in e[k]["provinces"].values()) for k in KINDS):
            bad.append(f"partial {y}: the year so far is not the interim's")
        elif (prev := p.get("previous")) and any(
                prev[k] != sum(sum(v[:p["to"]]) for v in kinds[k]["years"][str(prev["year"])]["provinces"].values())
                for k in KINDS):
            bad.append(f"partial {y}: the same months of {prev['year']} are not the interim's")
    for m in MEASURES:
        lo, hi = d.get("domain", {}).get(m, [None, None])
        if lo != 0 or not hi or hi <= 0:
            bad.append(f"domain of {m}: {d.get('domain', {}).get(m)}")
    t = d.get("trait", {})
    if shaped and t:
        bad += trait_problems(t, trait(years, provs, d["spain"]))
    elif not t:
        bad.append("no trait")
    if size > SIZE_NOTE_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_NOTE_KB} kB")
    if bad:
        return [("FAIL", f"{FILE}: {m}") for m in bad]
    k = years.index(d["default_year"])
    return [("WARN", f"{FILE}: {m}") for m in warn] + errata_notes(oepm) + [
        ("NOTE", f"{FILE}.json: {size / 1e3:.0f} kB"),
        ("PASS", f"{FILE}: 52 provinces × {n} years ({years[0]}–{years[-1]}); Spain {d['default_year']} "
                 f"{d['spain']['rate'][BOTH][k]} applications per 100,000; trait {t['above']}")]
