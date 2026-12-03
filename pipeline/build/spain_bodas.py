"""bodas.json, the weddings of each month by province and form (civil, religious), for the lens «Bodas del mes» and
its panel «Cuándo se casa España» (web/js/ext/bodas; DECISIONS A252, A253, E552-E555, F226, F227).

* Counts only, as INE's table 77172 gives them for its latest year with twelve whole months (sources/es/ine_daily.py
  `months`; the check fails when that is not the year of the annual figures): Spain, the 52 provinces and the couples who live abroad (`non_resident`, in Spain's total and in no province). The index the
  lens paints, weddings per day of the month over the year's mean per day, is computed in the browser alone
  (web/js/ext/bodas/model.js), so its formula has one home.
* `days` holds the year's real month lengths (a leap year's February has 29). The index counts days, not Saturdays,
  when most weddings are held; the `saturdays` note names the months of the year that had five (E552).
* `min_year` and `domain` are display conventions (E552, E553): a province with fewer weddings of a form in the year
  gets no colour in that form's tab, and the colour scale runs from half to twice a mean day for every month and form.
"""

from __future__ import annotations

import calendar
import json
from pathlib import Path

from ..core.lang import tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.provinces import PROVINCES
from .texts_es import vintage

REQUIRES = ["ine_matrimonios"]
FILE = "bodas"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

SOURCE = "ine_matrimonios"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t=77172"
FORMS = ("total", "civil", "religious")
MIN_YEAR = 120  # weddings of a form in the year below which a province has no colour in that form (about 10 a month)
DOMAIN = [0.5, 2]  # the colour scale: half a mean day to twice one, the same for every month and form
SIZE_LIMIT_KB = 20
MONTHS = (("enero", "January"), ("febrero", "February"), ("marzo", "March"), ("abril", "April"), ("mayo", "May"),
          ("junio", "June"), ("julio", "July"), ("agosto", "August"), ("septiembre", "September"),
          ("octubre", "October"), ("noviembre", "November"), ("diciembre", "December"))


def five_saturdays(year: int) -> list[int]:
    """The months (1-12) of `year` with five Saturdays."""
    return [m for m in range(1, 13)
            if sum(week[calendar.SATURDAY] != 0 for week in calendar.monthcalendar(year, m)) == 5]


def listed(words: list[str], conj: str) -> str:
    """«marzo, mayo y agosto»; «March, May and August»."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {conj} {words[-1]}"


def notes(months: dict) -> dict:
    away, year = months["non_resident"], months["year"]
    fives = five_saturdays(year)
    return {
        "residence": tr(
            "Cada boda cuenta en la provincia donde vive la pareja, no en la que se celebró.",
            "Each wedding counts in the province where the couple lives, not where it was held."),
        "denomination": tr(
            "El INE no separa las bodas católicas de las de otras confesiones: «religiosas» las reúne todas.",
            "INE does not separate Catholic weddings from those of other denominations: “religious” covers them all."),
        "non_resident": tr(
            "{n} bodas de parejas que viven fuera de España ({r} de ellas religiosas) cuentan en el total de España y "
            "en ninguna provincia.",
            "{n} weddings of couples who live outside Spain ({r} of them religious) count in Spain's total and in no "
            "province.").format(n=sum(away["total"]), r=sum(away["religious"])),
        "few": tr(
            "Una provincia con menos de {min} bodas al año de la forma que se muestra queda sin color en esa pestaña: "
            "son unas diez al mes, y con tan pocas un mes dice poco. Es una convención de este mapa; sus cifras salen "
            "igualmente al pasar el ratón por la provincia.",
            "A province with fewer than {min} weddings a year of the form shown has no colour in that tab: that is "
            "about ten a month, too few for one month to say much. It is a convention of this map; its figures are "
            "still in the province's tooltip.").format(min=MIN_YEAR),
        "saturdays": tr(
            "El índice cuenta los días, no los sábados, que es cuando se celebran la mayoría de las bodas: en {year}, "
            "{es} tuvieron cinco y el resto, cuatro.",
            "The index counts days, not Saturdays, when most weddings are held: in {year}, {en} had five and the "
            "other months four.").format(year=str(year), es=listed([MONTHS[m - 1][0] for m in fives], "y"),
                                         en=listed([MONTHS[m - 1][1] for m in fives], "and")),
    }


def doc(payload: dict) -> dict:
    """bodas.json from the ine_matrimonios interim payload ({vintage, data})."""
    src = payload["data"]
    months = src["months"]
    year = months["year"]

    def pick(forms):
        return {k: list(forms[k]) for k in FORMS}

    return {
        "version": 1,
        "source": SOURCE,
        "vintage": vintage(payload["vintage"]),
        "year": year,
        "table_url": TABLE_URL,
        "days": [calendar.monthrange(year, m)[1] for m in range(1, 13)],
        "forms": list(FORMS),
        "min_year": MIN_YEAR,
        "domain": DOMAIN,
        "nation": pick(months["nation"]),
        "non_resident": pick(months["non_resident"]),
        "provinces": {code: pick(months["provinces"][code]) for code in sorted(months["provinces"])},
        "notes": notes(months),
    }


def build() -> None:
    payload = load_interim_payload(SOURCE)
    if not payload["data"].get("months"):
        print(f"    {FILE}.json not written: {SOURCE} has no year with twelve whole months (the check fails)")
        return
    out = doc(payload)
    write_web(f"{FILE}.json", out)
    few = {f: sum(sum(p[f]) < MIN_YEAR for p in out["provinces"].values()) for f in FORMS}
    print(f"    {FILE}.json: {out['year']}, Spain {sum(out['nation']['total']):,} weddings; provinces under "
          f"{MIN_YEAR} a year: {few}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    """bodas.json against its own sums and the interim's year. Nothing on another country's map."""
    if active().id not in COUNTRIES:
        return []
    path = Path(web_dir) / f"{FILE}.json"
    if not path.exists():
        return [("FAIL", f"{FILE}.json not built (run: build spain_bodas)")]
    try:
        interim = load_interim(SOURCE)
    except FileNotFoundError as e:
        return [("FAIL", f"{FILE}: {e}")]
    if not interim.get("months"):
        return [("FAIL", f"{FILE}: {SOURCE} has no year of table 77172 with twelve whole months")]
    year = interim["year"]
    return check_doc(json.loads(path.read_text()), year, path.stat().st_size)


def check_doc(d: dict, year: int | None = None, size: int = 0) -> list[tuple[str, str]]:
    """The 52 provinces and Spain, twelve whole months of each form, civil plus religious the total, the provinces and
    the couples abroad adding up to Spain, `days` the year's, the year of the annual figures (`year`, which the religious
    weddings lens shows) and the size budget."""
    bad = []
    if year is not None and d.get("year") != year:
        bad.append(f"months of {d.get('year')}, the annual figures are of {year}")
    if d.get("days") != [calendar.monthrange(d.get("year", 2001), m)[1] for m in range(1, 13)]:
        bad.append(f"days {d.get('days')} are not {d.get('year')}'s")
    provinces = d.get("provinces", {})
    if sorted(provinces) != sorted(PROVINCES):
        bad.append(f"provinces missing {sorted(set(PROVINCES) - set(provinces))}, unknown "
                   f"{sorted(set(provinces) - set(PROVINCES))}")
    places = {"Spain": d.get("nation"), "non_resident": d.get("non_resident"), **provinces}
    for name, p in places.items():
        series = [(p or {}).get(f) for f in FORMS]
        if any(not isinstance(s, list) or len(s) != 12 or any(not isinstance(v, int) or v < 0 for v in s)
               for s in series):
            bad.append(f"{name}: a form is not twelve counts")
        elif any(c + r != t for t, c, r in zip(*series)):
            bad.append(f"{name}: civil plus religious is not the total in some month")
    if not bad:
        for f in FORMS:
            for m in range(12):
                parts = sum(p[f][m] for p in provinces.values()) + d["non_resident"][f][m]
                if parts != d["nation"][f][m]:
                    bad.append(f"{f} month {m + 1}: the provinces and the couples abroad add up to {parts}, Spain "
                               f"to {d['nation'][f][m]}")
    if size > SIZE_LIMIT_KB * 1000:
        bad.append(f"{size / 1e3:.0f} kB, over the budget of {SIZE_LIMIT_KB} kB")
    if bad:
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:5]))]
    few = sum(sum(p["religious"]) < d["min_year"] for p in provinces.values())
    return [("NOTE", f"{FILE}.json: {size / 1e3:.0f} kB; {few} provinces under {d['min_year']} religious weddings "
                     f"in {d['year']}"),
            ("PASS", f"{FILE}.json: {d['year']}, Spain and {len(provinces)} provinces × 12 months × {len(FORMS)} forms "
                     "add up")]
