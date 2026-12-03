"""The days a fiesta falls on, read from its source's date text (`when` in fiestas.json, docs/DATA_CONTRACTS.md), for
«España ahora» (web/js/ext/ahora): which declared fiestas fall today. Rules: DECISIONS F220, E541, A241.

A text gives days only when it pins them without local knowledge:

* explicit days and ranges, with Spanish, Galician and Catalan month names ("Del 30 de noviembre al 8 de diciembre",
  "Agosto: 12 a 20", "29 de septiembre, 30 de septiembre, 10 de octubre"), a range across the new year included
  ("entre el 13 de diciembre y el 6 de enero": its end falls in the next year);
* one year's edition ("13 de febrero de 2026 - 18 de febrero de 2026"), in that year only;
* the nth or last weekday of a month ("Último domingo de septiembre", "Mayo: Segundo domingo");
* a weekday after, before or nearest a day ("Domingo siguiente al 15 de agosto": strictly after; "Domingo anterior al
  5 de octubre": strictly before; "Domingo más próximo al 23 de abril": the nearest, the day itself when it is that
  weekday, never a tie), nested ("Martes siguiente al domingo después del 8 de septiembre");
* days pinned to Easter, Easter Sunday from the anonymous Gregorian algorithm (Jean Meeus, «Astronomical
  Algorithms», 2nd ed., ch. 8): EASTER_DAYS, "N días antes/después de …" (but «40 días», LOOSE_COUNT, only with
  the weekday stated), and «Semana Santa», from Palm Sunday to Easter Sunday as the DLE defines it
  (https://dle.rae.es/semana);
* the years the text states ("años impares", "los años terminados en 0 ó 5").

Anything else stays month-only (no days): a text that needs local knowledge (Corpus Christi, which most Spanish
dioceses keep on a Sunday and some on the Thursday, and anything counted from it; the Ascension; a saint's day by
name), a hedge ("mediados", "finales", "aprox", "variable", "o", a fortnight, a season, a fair) and every weekend rule
("primer fin de semana de agosto": usage differs when a month starts on a Sunday). The parser reads a whole text or
nothing: one unknown word and the text gets no days. Only an apposition with no figure, month, weekday or hedge in it
may follow the date (", festividad de San Jorge"). A text that contradicts its fiesta's own official page stays
month-only too (CONTRADICTED).

No build(): a helper of spain_fiesta.fiesta_calendar. tests/test_fiesta_days.py holds the reading of every distinct
text in the built data (tests/fixtures/fiesta_days.json), reviewed by hand.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from typing import Callable, Iterable

from ..sources.es.fiestas_autonomicas import MONTH

YEARS_AHEAD = 2  # the window: the data's vintage year and the next two

Day = Callable[[int], "dt.date | None"]  # a rule for one day, per year
Span = Callable[[int], "list[tuple[dt.date, dt.date]]"]  # a rule for inclusive ranges, per year


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


MONTHS = {strip_accents(w): m for w, m in MONTH.items()}
WEEKDAYS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
ORDINALS = {"primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4, "quinto": 5,
            "penultimo": -2, "ultimo": -1}
NUMBER_WORDS = {"uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
                "diez": 10}
ORDINAL_DIGITS = {"1": "primer", "2": "segundo", "3": "tercer", "4": "cuarto", "5": "quinto"}
# Days from Easter Sunday, by the names the texts give them.
EASTER_DAYS = {
    "domingo de ramos": -7, "jueves santo": -3, "jueves de semana santa": -3, "viernes santo": -2,
    "viernes de semana santa": -2, "sabado santo": -1, "sabado de gloria": -1, "sabado de semana santa": -1,
    "domingo de resurreccion": 0, "de resurreccion": 0, "domingo de pascua": 0, "lunes de pascua": 1,
    "martes de pascua": 2, "pentecostes": 49, "domingo de pentecostes": 49, "lunes de pentecostes": 50,
    "miercoles de ceniza": -46, "martes de carnaval": -47, "domingo de carnaval": -49,
    "domingo de entroido": -49,  # Entroido: Carnival in Galician
    "viernes de dolores": -9, "domingo de corpus": 63, "domingo de corpus christi": 63,
}
EASTER_SPANS = {"semana santa": (-7, 0), "sabado y domingo de ramos": (-8, -7), "jueves y viernes santo": (-3, -2)}
# The sources' misspellings of those names, read as the names they are.
SPELLING = {"resureccion": "resurreccion", "resurrecion": "resurreccion", "pentescostes": "pentecostes",
            "petencostes": "pentecostes"}
EASTER_WORDS = re.compile(r"ramos|santo|pascua|resurrec|pentecost|ceniza|carnaval|entroido|dolores|corpus|semana santa"
                          r"|gloria")

NUM = r"\d{1,2}|" + "|".join(NUMBER_WORDS)
MON = "|".join(sorted(MONTHS, key=len, reverse=True))
WD = "|".join(WEEKDAYS)
ORD = "|".join(sorted(ORDINALS, key=len, reverse=True))
WEEKEND = re.compile(r"\bfin(?:es)? de seman")
HEADER = re.compile(rf"^({MON})(?:-({MON}))?: ")
# Words around a date that say nothing about the day.
PREFIXES = [re.compile(p) for p in (
    r"^fecha variable(?: segun calendario nacional)?\. ", r"^se celebran? ", r"^(?:cada|en|el|la|los dias de) ",
    r"^(?:la )?(?:noche|manana|madrugada) (?:de|del) ")]
SUFFIXES = [re.compile(p) for p in (
    r",? (?:de )?cada ano$", r"\.? fecha variable$", r" a las \d{1,2}[:.]\d{2}(?: horas)?$", r" por la manana$")]
YEAR_FILTERS = [
    (re.compile(r" ?\(anos (pares|impares)\)| ?,? (?:de )?los anos (pares|impares)"),
     lambda m: (lambda y, odd=(m.group(1) or m.group(2)) == "impares": y % 2 == odd)),
    (re.compile(r",? los anos (?:terminados|acabados) en (\d)(?: (?:o|y) (?:en )?(\d))?"),
     lambda m: (lambda y, ends={m.group(1), m.group(2)}: str(y)[-1] in ends)),
]
# An apposition after the date may name the feast, never qualify the day.
HEDGES = {"o", "si", "salvo", "excepto", "siempre", "variable", "aprox", "aproximadamente", "segun", "cuando", "cada",
          "anos", "mas", "menos", "antes", "despues", "hasta", "desde", "normalmente", "habitualmente", "aunque", "suele",
          "suelen", "dependiendo", "depende"}
# «Cuarenta días antes de …» is the old loose way of saying "before Lent", not a count: the Carnival of Épila («40 días
# antes de Jueves Santo») ran from 12 to 22 February 2026. It gives a day only with the weekday stated ("el sábado, 40
# días antes de …").
LOOSE_COUNT = 40
# Texts that contradict their fiesta's own official tourism page: month-only until the source is fixed (DECISIONS
# F220). Normalised text → the fiesta and the page.
CONTRADICTED = {
    "domingo proximo al 14 septiembre (anos impares)":
        "Morisma de Aínsa: even years, https://www.turismodearagon.com/ficha/la-morisma-de-ainsa/ and "
        "https://patrimonioculturaldearagon.es/patrimonio/la-morisma/",
}
TOKEN = re.compile(r"\d+|[a-z]+|[,\-:]")
FILLER = {"de", "del", "el", "los", "las", "la", "dia", "dias", "noche", "desde", "en"}
RANGE_WORDS = {"al", "a", "-", "hasta"}
LIST_WORDS = {",", "y"}


def easter(year: int) -> dt.date:
    """Easter Sunday of a Gregorian year: the anonymous algorithm in Meeus, «Astronomical Algorithms», ch. 8."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    n, p = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, n, p + 1)


def window(vintage: str) -> list[int]:
    """The years fiestas.json gives days for: the latest ISO date's year in the data's vintage and the next
    YEARS_AHEAD. The build never reads the clock."""
    years = [int(y) for y in re.findall(r"\b(\d{4})-\d\d-\d\d\b", vintage)]
    if not years:
        raise ValueError(f"no ISO date in the fiestas' vintage: {vintage!r}")
    return list(range(max(years), max(years) + YEARS_AHEAD + 1))


def normalise(text: str) -> str:
    """Lower case, ordinals as words ("1er", "2º", "4º." → "primer", "segundo", "cuarto"), no accents, the sources'
    misspellings of feast names fixed, one space, no final full stop."""
    s = re.sub(r"\b([1-5])\s*(?:º|ª|er)\.?(?=\s)", lambda m: ORDINAL_DIGITS[m.group(1)], text.lower())
    s = strip_accents(s)
    for wrong, right in SPELLING.items():
        s = s.replace(wrong, right)
    return re.sub(r"\s+", " ", s).strip().rstrip(".").strip()


def _date(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def _number(s: str) -> int:
    return int(s) if s.isdigit() else NUMBER_WORDS[s]


# --- one day ---------------------------------------------------------------------------------------------------------

def _weekday_from(anchor: dt.date, weekday: int, how: str, n: int = 1) -> dt.date:
    """The nth `weekday` strictly after (how "after") or before ("before") `anchor`, or the nearest ("near")."""
    if how == "near":
        ahead = (weekday - anchor.weekday()) % 7
        return anchor + dt.timedelta(days=ahead if ahead <= 3 else ahead - 7)
    step = 1 if how == "after" else -1
    d = anchor + dt.timedelta(days=step)
    while d.weekday() != weekday:
        d += dt.timedelta(days=step)
    return d + dt.timedelta(days=7 * step * (n - 1))


def _nth_weekday(y: int, m: int, weekday: int, n: int) -> dt.date | None:
    """The nth weekday of a month (n < 0 from its end), or None when the month has no such day."""
    if n > 0:
        first = dt.date(y, m, 1)
        d = first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    else:
        last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1))
        d = last - dt.timedelta(days=(last.weekday() - weekday) % 7 + 7 * (-n - 1))
    return d if d.month == m else None


RELATIONS = {"siguiente": "after", "posterior": "after", "despues": "after", "anterior": "before", "previo": "before",
             "antes": "before", "mas proximo": "near", "proximo": "near", "mas cercano": "near", "cercano": "near",
             "cerca": "near"}
REL = "|".join(sorted(RELATIONS, key=len, reverse=True))


def day(s: str, head: int | None, weekday_stated: bool = False) -> Day | None:
    """A rule for one day per year, or None when `s` is not one. `weekday_stated`: the text also names the day's
    weekday, which the caller checks (a LOOSE_COUNT reads as days only then)."""
    s = re.sub(r"^(?:el|la) ", "", s)
    if s in EASTER_DAYS:
        off = EASTER_DAYS[s]
        return lambda y: easter(y) + dt.timedelta(days=off)
    if m := re.fullmatch(rf"(?:dia )?({NUM})(?: de)? ({MON})", s):
        d, mo = _number(m.group(1)), MONTHS[m.group(2)]
        return lambda y: _date(y, mo, d)
    if head and (m := re.fullmatch(rf"(?:dia )?({NUM})", s)):
        d = _number(m.group(1))
        return lambda y: _date(y, head, d)
    if m := re.fullmatch(rf"({ORD}) ({WD})(?: (?:del mes de|de|del))? ({MON})", s):
        n, wd, mo = ORDINALS[m.group(1)], WEEKDAYS[m.group(2)], MONTHS[m.group(3)]
        return lambda y: _nth_weekday(y, mo, wd, n)
    if head and (m := re.fullmatch(rf"({ORD}) ({WD})", s)):
        n, wd = ORDINALS[m.group(1)], WEEKDAYS[m.group(2)]
        return lambda y: _nth_weekday(y, head, wd, n)
    if m := re.fullmatch(rf"(?:({ORD}) )?({WD}) ({REL}) (?:al|a la|a|del|de la|de) (.+)", s):
        how, wd = RELATIONS[m.group(3)], WEEKDAYS[m.group(2)]
        n = ORDINALS[m.group(1)] if m.group(1) else 1
        anchor = day(m.group(4), head)
        if anchor is None or n < 1 or (how == "near" and m.group(1)):
            return None
        return lambda y: (a := anchor(y)) and _weekday_from(a, wd, how, n)
    if m := re.fullmatch(rf"({NUM}) dias? (antes|despues) (?:de la|del|de) (.+)", s):
        if _number(m.group(1)) == LOOSE_COUNT and not weekday_stated:
            return None
        k = _number(m.group(1)) * (1 if m.group(2) == "despues" else -1)
        anchor = day(m.group(3), head)
        return None if anchor is None else (lambda y: (a := anchor(y)) and a + dt.timedelta(days=k))
    return None


# --- explicit days and ranges --------------------------------------------------------------------------------------

def explicit(s: str, head: int | None) -> Span | None:
    """Days written out ("del 5 al 10 de enero", "31 de agosto, 1, 2 y 3 de septiembre", "13 de febrero de 2026 - 18
    de febrero de 2026"): every word a number, a month, a year, a connector or a filler, or None."""
    tokens = TOKEN.findall(s)
    if "".join(tokens) != re.sub(r"\s", "", s):
        return None  # a character the grammar has no place for
    items: list[dict] = []
    links: list[set] = []  # links[k]: the connectors before item k
    pending: set = set()
    between = False
    for t in tokens:
        if t.isdigit() and len(t) == 4:
            dated = [it for it in items if it["m"] is not None and it["y"] is None]
            if not dated:
                return None
            for it in dated:
                it["y"] = int(t)
        elif t.isdigit() or t in NUMBER_WORDS:
            items.append({"d": _number(t), "m": None, "y": None})
            links.append(pending)
            pending = set()
        elif t in MONTHS:
            waiting = [it for it in items if it["m"] is None]
            if not waiting:
                return None
            for it in waiting:
                it["m"] = MONTHS[t]
        elif t in RANGE_WORDS:
            pending.add("range")
        elif t in LIST_WORDS:
            pending.add("list")
        elif t == "entre":
            between = True
        elif t not in FILLER:
            return None
    if pending or not items or links[0]:
        return None
    for it in items:
        it["m"] = it["m"] or head
        if it["m"] is None or not 1 <= it["d"] <= 31:
            return None
    if len({it["y"] is None for it in items}) > 1:
        return None
    if between:
        if len(items) != 2 or links[1] != {"list"}:
            return None
        links[1] = {"range"}
    pairs, k = [], 0
    while k < len(items):
        if k + 1 < len(items) and "range" in links[k + 1]:
            if len(links[k + 1]) > 1 or (k + 2 < len(items) and "range" in links[k + 2]):
                return None
            pairs.append((items[k], items[k + 1]))
            k += 2
        else:
            pairs.append((items[k], items[k]))
            k += 1

    def rule(y: int) -> list[tuple[dt.date, dt.date]]:
        out = []
        for a, b in pairs:
            if a["y"] is not None:
                start, end = _date(a["y"], a["m"], a["d"]), _date(b["y"], b["m"], b["d"])
                if start and start.year != y:
                    continue
            else:
                start, end = _date(y, a["m"], a["d"]), _date(y, b["m"], b["d"])
                if start and end and end < start:
                    end = _date(y + 1, b["m"], b["d"])
            if start and end and start <= end:
                out.append((start, end))
        return out
    return rule


# --- a text --------------------------------------------------------------------------------------------------------

def span(s: str, head: int | None) -> Span | None:
    """A rule for the ranges of `s`, or None when the grammar does not read all of it."""
    if s in EASTER_SPANS:
        a, b = EASTER_SPANS[s]
        return lambda y: [(easter(y) + dt.timedelta(days=a), easter(y) + dt.timedelta(days=b))]
    if rule := explicit(s, head):
        return rule
    if m := re.fullmatch(r"(?:del|desde(?: el)?|entre(?: el)?) (.+)", s):
        rest = m.group(1)
        for c in re.finditer(r" (?:y hasta el|y hasta|hasta el|hasta|y el|al|a|y) ", rest):
            first, last = day(rest[:c.start()], head), day(rest[c.end():], head)
            if first and last:
                def rule(y, first=first, last=last):
                    a, b = first(y), last(y)
                    if a and b and b < a:
                        b = last(y + 1)
                    return [(a, b)] if a and b and a <= b else []
                return rule
    for c in re.finditer(r" y |, ", s):
        left, right = span(s[:c.start()], head), span(s[c.end():], head)
        if left and right:
            return lambda y, left=left, right=right: left(y) + right(y)
    if m := re.fullmatch(rf"({WD}), (.+)", s):  # "el jueves, 60 días después de …": the weekday must agree
        wd, rule = WEEKDAYS[m.group(1)], day(m.group(2), head, weekday_stated=True)
        return None if rule is None else (lambda y: [(d, d)] if (d := rule(y)) and d.weekday() == wd else [])
    if rule := day(s, head):
        return lambda y: [(d, d)] if (d := rule(y)) else []
    return None


def _trimmed(s: str) -> str:
    """`s` without the words around a date that say nothing about the day (PREFIXES, SUFFIXES)."""
    while True:
        t = s
        for p in PREFIXES + SUFFIXES:
            t = p.sub("", t)
        if t == s:
            return s
        s = t


def _plain(comment: str) -> bool:
    """An apposition that names the feast and says nothing about the day: no figure, month, weekday or hedge."""
    words = re.findall(r"[a-z]+", comment)
    return not re.search(r"\d", comment) and not any(w in MONTHS or w in WEEKDAYS or w in HEDGES for w in words)


def reading(text: str) -> tuple[Span | None, Callable[[int], bool]]:
    """One text (no "; ") → (its rule or None, the years it holds in)."""
    s = normalise(text)
    keep = lambda y: True
    if s in CONTRADICTED:
        return None, keep
    for pattern, make in YEAR_FILTERS:
        if m := pattern.search(s):
            keep = make(m)
            s = (s[:m.start()] + s[m.end():]).strip()
    head = None
    if m := HEADER.match(s):
        head = None if m.group(2) else MONTHS[m.group(1)]
        s = s[m.end():]
    s = _trimmed(s)
    if WEEKEND.search(s):
        return None, keep
    if rule := span(s, head):
        return rule, keep
    for c in re.finditer(r", | durante ", s):
        if _plain(s[c.end():]) and (rule := span(_trimmed(s[:c.start()]), head)):
            return rule, keep
    return None, keep


def days(when: str | None, years: Iterable[int]) -> list[list[str]]:
    """The inclusive ranges [ISO start, ISO end] a source's date text gives in `years` (each range listed in the year
    it starts), merged where they touch, in order; [] when it gives no exact day. Texts joined by "; " (spain_fiesta
    twin_dates) are read one by one and their ranges united."""
    years = list(years)
    found: set[tuple[dt.date, dt.date]] = set()
    for part in (when or "").split("; "):
        rule, keep = reading(part)
        if rule is None:
            continue
        for y in years:
            if keep(y):
                found.update((a, b) for a, b in rule(y) if a.year in years and a.year == y)
    merged: list[list[dt.date]] = []
    for a, b in sorted(found):
        if merged and a <= merged[-1][1] + dt.timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [[a.isoformat(), b.isoformat()] for a, b in merged]


def easter_tied(when: str) -> bool:
    """Whether a text names a feast counted from Easter (its days may fall outside the months it names)."""
    return bool(EASTER_WORDS.search(normalise(when)))
