"""Noble titles in the BOE: every order that issues a Carta de Sucesión since 1 September 1960, from the daily
summaries of the BOE's open-data API (pipeline/build/spain_titulos.py, web/js/ext/titulos; DECISIONS F230-F231,
A260-A261, E560-E563).

`fetch` asks the API for the summary of every day from FIRST_DAY (the first one it serves; the days before answer 404)
to today, in XML: the JSON of some days answers HTTP 500 ("Server error - Code: 101", 1970-01-02) where the XML is
whole. A day without a BOE answers 404. Each year's days go over one kept-alive connection (fetch.get_many), YEARS_AT_ONCE
years at a time, DELAY seconds between requests. A whole summary is 50-300 kB and the sixty-six years would take
2-3 GB, so each year keeps an extract (the download_prefix precedent): `sumarios/YYYY.json` holds the filter it used, the
status and the diario numbers of every day, and only the items whose title matches BROAD, verbatim, with the date,
section, department and heading they were published under. A finished year is not asked again; the current one
resumes after its last day with a BOE, so a summary not out yet when the fetch ran is asked again. A new FILTER_VERSION
asks for everything again. A day that still fails after the retries is recorded as an error, asked again by the next
fetch, and stops `process`.

`process` turns the extracts into the issuing orders, with no person in them (A261): each holder's name is in the
order's title, «a favor de don/doña …», and is dropped here; the interim keeps the date, the BOE identifier, the rank
(masculine), the place of the title and the kind of succession; and, of the orders that only cancel a carta or a
rehabilitation, the date and the title they name (the builder leaves the gap that ends in the re-issue out of its
interval).

1. Completeness: every day 200 or 404, and in each year the diario numbers contiguous (GAPS pins any known hole).
2. The issuing orders, «… por la que se manda expedir … Carta de Sucesión …», in each era's wording: «Carta de
   Sucesión en el título de Marqués de X» (to 1981), «Real Carta de Sucesión en el título de …» (from 28 February 1976),
   «Real Carta de Sucesión como Marquesa de X» (now), with «, con Grandeza de España», «por cesión», «por
   distribución» or «en trámite de ejecución de sentencia» where they apply, and several titles in one order.
3. Left out: corrections of errors, the notices that someone has asked for a succession (Section V-B), the
   rehabilitations (orders and notices), and an order that only cancels an earlier carta (its title kept apart).
4. An issuing order the parser cannot read must be in OVERRIDES, transcribed from its BOE title without the name, or
   process fails.
5. The 33 titles Ley 20/2022 de Memoria Democrática abolished (art. 41.1, SUPRIMIDOS_LEY_20_2022) must all be in the
   cached text of the law.

Licence (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion): reuse, commercial too, citing «Basado en
datos de la Agencia Estatal Boletín Oficial del Estado» with a link to https://www.boe.es, without suggesting the work
is official, with the date of the last update; personal data under the GDPR and the LOPDGDD, which is why no name goes
past the raw extract.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from ...core import fetch as core_fetch
from ...core.lang import long_day
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_text

API = "https://www.boe.es/datosabiertos/api/boe/sumario/{}"
HEADERS = {"Accept": "application/xml"}
FIRST_DAY = date(1960, 9, 1)
DELAY = 0.1
YEARS_AT_ONCE = 8
RECHECK = 7  # days: a 404 this recent after the last BOE is asked again (the day's summary may come out later)
FLUSH_EVERY = 60  # days: an interrupted year resumes from its last flush
DIR = "sumarios"
LAW_ID = "BOE-A-2022-17099"
LAW_URL = f"https://www.boe.es/buscar/act.php?id={LAW_ID}"
LAW_FILE = "ley_20_2022.html"
# What an extract keeps: every item that could be about a noble title. Broad on purpose (process decides).
FILTER_VERSION = 1
BROAD = re.compile(
    r"Carta de (Sucesi|Rehabilit)|t[íi]tulos? (nobiliari|de (Duque|Marqu|Conde|Vizconde|Bar[oó]n|Se[ñn]or|Pr[íi]ncipe))"
    r"|Grandeza de Espa|(sucesi[oó]n|rehabilitaci[oó]n) (como|en (el|los) t)", re.I)
CITATION_ES = "Basado en datos de la Agencia Estatal Boletín Oficial del Estado"


def year_file(year: int) -> str:
    return f"{DIR}/{year}.json"


def _days(year: int, today: date) -> list[date]:
    first, last = max(FIRST_DAY, date(year, 1, 1)), min(today, date(year, 12, 31))
    return [first + timedelta(n) for n in range((last - first).days + 1)]


def key(d: date) -> str:
    return d.strftime("%Y%m%d")


def _filter() -> dict:
    return {"version": FILTER_VERSION, "regex": BROAD.pattern}


def todo(extract: dict, year: int, today: date) -> list[date]:
    """The days of `year` (to `today`) the extract still needs: never asked, failed, or, in the last RECHECK days, after
    the last day with a BOE (a summary that was not out yet when it was asked)."""
    days = extract.get("days", {})
    with_boe = [k for k, v in days.items() if v.get("status") == 200]
    last = max(with_boe, default="")
    return [d for d in _days(year, today)
            if days.get(key(d), {}).get("status") not in (200, 404) or (key(d) > last and (today - d).days < RECHECK)]


def parse_summary(body: bytes, day: str) -> tuple[list[int], list[dict]]:
    """A day's XML summary → (the numbers of its diarios, the items whose title matches BROAD), each item its fields
    verbatim plus `fecha`, `seccion`, `departamento` and `epigrafe` (None when the item sits right under its
    department). ValueError when the answer is not a whole summary of that day."""
    root = ET.fromstring(body)
    if (root.findtext("status/code") or "").strip() != "200":
        raise ValueError(f"{day}: status {root.findtext('status/code')!r}")
    sumario = root.find("data/sumario")
    if sumario is None or sumario.findtext("metadatos/fecha_publicacion") != day:
        raise ValueError(f"{day}: no summary of that day in the answer")
    numeros, items = [], []
    for diario in sumario.findall("diario"):
        numeros.append(int(diario.get("numero")))
        for seccion in diario.findall("seccion"):
            for dep in seccion.findall("departamento"):
                groups = [(e.get("nombre"), e.findall("item")) for e in dep.findall("epigrafe")]
                groups.append((None, dep.findall("item")))
                for epigrafe, found in groups:
                    for item in found:
                        titulo = item.findtext("titulo") or ""
                        if BROAD.search(titulo):
                            items.append({**{c.tag: (c.text or "").strip() for c in item}, "fecha": day,
                                          "seccion": seccion.get("nombre"), "departamento": dep.get("nombre"),
                                          "epigrafe": epigrafe})
    return numeros, items


def fetch_year(raw_dir, year: int, today: date, record) -> int:
    """Bring `sumarios/<year>.json` up to `today`; returns the days asked."""
    path = raw_dir / year_file(year)
    extract = json.loads(path.read_text()) if path.exists() else {}
    if extract.get("filter") != _filter():
        extract = {}
    extract = {"filter": _filter(), "days": extract.get("days", {}), "items": extract.get("items", [])}
    days = todo(extract, year, today)
    if not days:
        return 0
    asked = {key(d) for d in days}
    extract["items"] = [i for i in extract["items"] if i["fecha"] not in asked]

    def save():
        extract["items"].sort(key=lambda i: (i["fecha"], i.get("identificador", "")))
        extract["days"] = dict(sorted(extract["days"].items()))
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(extract, ensure_ascii=False, indent=1))
        record(year_file(year))

    try:
        for n, (url, status, body) in enumerate(core_fetch.get_many([API.format(key(d)) for d in days],
                                                                     headers=HEADERS, delay=DELAY), 1):
            day = url.rsplit("/", 1)[1]
            if status == 200:
                try:
                    numeros, items = parse_summary(body, day)
                except (ET.ParseError, ValueError) as exc:
                    extract["days"][day] = {"status": "error", "why": str(exc)[:200]}
                else:
                    extract["days"][day] = {"status": 200, "diarios": numeros}
                    extract["items"].extend(items)
            elif status == 404:
                extract["days"][day] = {"status": 404}
            else:
                extract["days"][day] = {"status": "error", "why": f"HTTP {status}" if status else "no answer"}
            if n % FLUSH_EVERY == 0:
                save()
    finally:
        save()
    errors = sum(v["status"] == "error" for v in extract["days"].values())
    print(f"    {year}: {len(days)} days asked, {len(extract['items'])} items kept"
          + (f", {errors} days failed" if errors else ""))
    return len(days)


# --- completeness ----------------------------------------------------------------------------------------------------

# Known holes in a year's diario numbers, {year: {number: why}}, and numbers the API gives that are not the issue's,
# {year: {number: why}}, left out of the check. Found by the fetch of 3 December 2026; every other year runs without one.
# 1962 is a numbering slip, not a lost issue: the PDFs print «Núm. 146» on 19 and on 20 June, then 147, 148 and 149 on
# 21, 22 and 23 June, and 151 on 25 June (24 June was a Sunday without a BOE, 404 in the API and at
# www.boe.es/boe/dias/1962/06/24/). The API keeps the printed 147-149 and calls the second 146 «946».
GAPS: dict[int, dict[int, str]] = {
    1962: {150: "never printed: the issues of 20-23 June 1962 print one number less than their place (146-149), "
                "25 June prints 151"},
}
ODD: dict[int, dict[int, str]] = {
    1962: {946: "the API numbers the issue of 20 June 1962 «946» (BOE-S-1962-946); its PDF prints «Núm. 146»"},
}


def complete(extracts: dict[int, dict], today: date | None = None) -> str:
    """Fail unless every day from FIRST_DAY to the last day fetched answered 200 or 404, and each year's diario numbers
    run without a hole (GAPS and ODD aside). Returns the last day with a BOE, ISO."""
    problems, last = [], ""
    years = sorted(extracts)
    if not years or years[0] != FIRST_DAY.year or years != list(range(years[0], years[-1] + 1)):
        raise RuntimeError(f"boe_titulos: the years cached are not {FIRST_DAY.year} to the last one: {years}")
    for y in years:
        days = extracts[y]["days"]
        if extracts[y].get("filter") != _filter():
            problems.append(f"{y}: extract made with another filter; fetch again")
        end = date(y, 12, 31) if y < years[-1] else max((date(int(k[:4]), int(k[4:6]), int(k[6:])) for k in days),
                                                        default=date(y, 1, 1))
        want = {key(d) for d in _days(y, end)}
        if missing := sorted(want - set(days)):
            problems.append(f"{y}: {len(missing)} days never asked (first {missing[0]})")
        if bad := sorted(k for k, v in days.items() if v["status"] not in (200, 404)):
            problems.append(f"{y}: {len(bad)} days failed (first {bad[0]}: {days[bad[0]].get('why')})")
        numeros = sorted({n for v in days.values() for n in v.get("diarios", ())} - set(ODD.get(y, {})))
        holes = [n for n in range(numeros[0], numeros[-1] + 1) if n not in set(numeros) and n not in GAPS.get(y, {})] \
            if numeros else []
        if holes:
            problems.append(f"{y}: diario numbers missing: {holes[:10]}")
        last = max([last, *(k for k, v in days.items() if v["status"] == 200)])
    if problems:
        raise RuntimeError("boe_titulos: the summaries are not complete: " + "; ".join(problems))
    return f"{last[:4]}-{last[4:6]}-{last[6:]}"


# --- the orders ------------------------------------------------------------------------------------------------------

# Ranks, by their masculine id (the identity of a title), with every form the titles write: feminine, the dignity
# («Marquesado de X», «Señorío de Meirás»), unaccented, lower-case (matched case-insensitively).
RANKS = {
    "condeduque": r"conde-duque(?:sa)?",  # before «conde»: the Conde-Duque de Olivares
    "duque": r"duque(?:sa)?|ducado",
    "marques": r"marqu[eé]s(?:a|ado)?",
    "conde": r"conde(?:sa)?|condado",
    "vizconde": r"vizconde(?:sa)?|vizcondado",
    "baron": r"bar[oó]n(?:esa)?|baron[ií]a",
    "senor": r"se[ñn]or(?:a|[íi]o)?",
    "principe": r"pr[ií]ncipe|princesa|principado",
}
RANK_RE = re.compile(r"\b(%s)\b" % "|".join(f"(?P<{k}>{v})" for k, v in RANKS.items()), re.I)
CORRECTION = re.compile(r"^\W*Correcci[oó]n de (?:erratas|errores)", re.I)
# «se manda expedir», with the typos the BOE prints («manda, expedir», «expedri», «expepedir», «expelir», «manda
# «pedir»). Not «se mandó expedir»: that names the carta an order cancels.
ISSUE = re.compile(r"\bmanda\W+(?:expe\w*|pedir)\b", re.I)
# «Orden … mandando expedir» issues too, unless the order cancels: then the gerund names the carta it cancels.
ISSUING = re.compile(r"\bmandando\W+expe\w*\b", re.I)
# «Carta de Sucesión», also «Cartas», «Cara», «Carta, de», «Carta Sucesión», «Suceción».
CARTA = re.compile(r"\bCar\w*,?\s+(?:de\s+)?Suce\w+", re.I)
CANCEL = re.compile(r"\bdej(?:a|an|ando) sin efecto\b|\brevoca\b|\bcancela\b", re.I)
REHAB = re.compile(r"\brehabilit", re.I)
# Up to the holder: «, a favor de don …», «a favor da don …» (a typo), «en favor de …».
HOLDER = re.compile(r",?\s*\b(?:a|en)\s+fa[vb]or\b.*$", re.I | re.S)
KINDS = (("sentencia", re.compile(r"ejecuci[oó]n de sentencia", re.I)), ("cesion", re.compile(r"\bpor\s+cesi[oó]n", re.I)),
         ("distribucion", re.compile(r"\bpor\s+distribuci[oó]n", re.I)))
TITULO = r"t\S{0,2}tulos?"  # título, titulo, t´tulo
# What names the titles: «en el título de», «en los títulos de», «de título de», «como»; or «en el mismo título» of a
# decree that cancels a carta and issues it anew («en el referido título», «en dicho título»), whose title is the
# first one the text names.
SUBJECT = re.compile(r"\b(?:(?:en|de)\s+(?:(?:el|los)\s+)?|del\s+)%s\s+de\s+|\bcomo\s+"
                     r"|\ben\s+la\s+merced\s+nobiliaria\s+de\s+"
                     r"|\ben\s+(?:el|la)\s+(?=(?:Ducado|Marquesado|Condado|Vizcondado|Baron[ií]a|Se[ñn]or[ií]o|Principado)\b)"
                     % TITULO, re.I)
SAME = re.compile(r"^[^.]{0,80}?\ben\s+(?:el\s+(?:mismo|referido|citado)|dicho)\s+%s\b" % TITULO, re.I)
FIRST_TITLE = re.compile(r"\b%s\s+de\s+" % TITULO, re.I)
# Where an order that cancels names its title: «en el título (nobiliario) de», «del título de», «en el Marquesado de».
NAMED = re.compile(r"\b%s(?:\s+nobiliario)?\s+de\s+|\ben\s+el\s+(?=(?:Ducado|Marquesado|Condado|Vizcondado|Baron[ií]a"
                   r"|Se[ñn]or[ií]o|Principado)\b)" % TITULO, re.I)
# A carta of a dignity that is no title of a rank: a Grandeza de España alone, the Almirante de Aragón, the Mariscal
# de Alcalá del Valle.
DIGNITY = re.compile(r"\bdignidad\s+(?:nobiliaria\s+)?de\s+(?:Grande\s+de\s+Espa|Almirante|Adelantado|Mariscal)"
                     r"|\bcomo\s+Grande\s+de\s+Espa", re.I)
# The kind of succession or «sin perjuicio…» written after the title («…como Duquesa de X, en trámite de ejecución de
# sentencia, a favor de…»): not part of its name.
ASIDE = re.compile(r",?\s*\b(?:por\s+(?:cesi[oó]n|distribuci[oó]n)|en\s+tr[aá]mite\s+de\s+ejecuci[oó]n\s+de\s+sentencia"
                   r"|sin\s+perjuicio\s+de(?:l)?\s+tercero\s+de\s+mejor\s+derecho)\b", re.I)
FIRST_END = re.compile(r"\s+a\s+fa[vb]or\b|;|,?\s+y\s*,|,\s+(?:se|en)\s", re.I)
# What follows a title's name and is no part of it: «, con la denominación de Marqués de X de Y», «y dictado honorífico
# de Almirante…».
TAIL = re.compile(r",?\s*\bcon\s+la\s+denominaci[oó]n\s+de\b.*$|\s+y\s+dictado\s+honor[ií]fico\b.*$", re.I | re.S)
GRANDEZA = re.compile(r",?\s*con\s+Grandeza\s+de\s+Espa[ñn]a\b", re.I)
# A title in a list starts after «, », «; » or « y » with a rank followed by «de»/«del».
SPLIT = re.compile(r"\s*(?:[,;]\s*(?:y\s+)?|\s+y\s+)(?=(?:%s)\s+d)" % "|".join(RANKS.values()), re.I)
# A rank, then its place after «de», «del» or «d'»; also the typos the BOE prints, a comma after the rank («Marqués, de
# Santa María del Villar»), «de» stuck to the place («deTorre Tagle») or no «de» at all («Conde Bryas»), when the place
# starts with a capital or an article.
PLACE = re.compile(r"^(?:%s)\s*,?\s*(de\s+|del\s+|d['’]|de(?=[A-ZÁÉÍÓÚÑ])|(?=[A-ZÁÉÍÓÚÑ]|(?:la|las|los|el)\s))(.+)$"
                   % "|".join(RANKS.values()), re.I | re.S)
# The same after the whole rank word («Marquesado», not «Marquesa» and «do»), case-sensitive.
AFTER_RANK = re.compile(r"^\s*,?\s*(de\s+|del\s+|d['’]|de(?=[A-ZÁÉÍÓÚÑ])|(?=[A-ZÁÉÍÓÚÑ]|(?:la|las|los|el)\s))(.+)$", re.S)
PLACE_CASED = re.compile(r"^\s*,?\s*(?:de|del|d['’]|de(?=[A-ZÁÉÍÓÚÑ])|(?=[A-ZÁÉÍÓÚÑ])|(?:la|las|los|el)\s)")
# What a person left in a place looks like: «favor» (or «fabor»), or «don»/«doña» with two words or more after it (a
# given name and a surname). One word is a place's own: Valencia de Don Juan, Conde de Doña Marina.
NAMES = re.compile(r"\bf[ae][vb]or\b|\b(?:don|doña|dona)\s+\S+\s+\S", re.I)

# Issuing orders the rules cannot read, transcribed from the BOE title without the holder: {identificador: [(rank,
# place), ...]}. process fails on an issuing order that is neither read nor here.
OVERRIDES: dict[str, list[tuple[str, str]]] = {
    # «en el título de Hervias», with no rank: the order's PDF reads «Conde de H[ervias]» (OCR of the scan)
    "BOE-A-1961-20793": [("conde", "Hervias")],
    "BOE-A-1965-9082": [("conde", "Coello de Portugal")],  # «Conde da Coello de Portugal»
    "BOE-A-1968-49700": [("marques", "la Constancia")],  # «tíutlo»
    "BOE-A-1970-34719": [("marques", "Valdecilla")],  # «en el título vacante de Marqués de Valdecilla en Grandeza…»
    "BOE-A-1972-42984": [("conde", "la Vega del Ren")],  # «conce de la Vega del Ren»
    "BOE-A-1974-36914": [("marques", "Montefuerte")],  # «tílulo»
    "BOE-A-2001-23593": [("marques", "Casas Novas")],  # «títuilo»
    "BOE-A-1969-49442": [("marques", "Monte Olivar")],  # «Monte Olivara favor de»
    "BOE-A-1980-887": [("marques", "Bustamante")],  # «Marqués de Bustamante de favor a»
    "BOE-A-1981-24878": [("marques", "Altagracia")],  # «Marqués de Alta, Gracia»
    # a second dignity after the title, with a comma: the title alone
    "BOE-A-2015-6666": [("conde", "Lerin")],  # «Conde de Lerin, Condestable de Navarra»
    "BOE-A-2018-7376": [("conde", "los Molares")],  # «Conde de los Molares, Adelantado Mayor de Andalucía»
}


def rank_of(word: str) -> str:
    m = RANK_RE.fullmatch(word.strip())
    if not m:
        raise ValueError(f"not a rank: {word!r}")
    return next(k for k in RANKS if m.group(k))


def place_of(prep: str, rest: str) -> str:
    """«de Ariza» → «Ariza», «del Real» → «el Real», «de las Lagunas» → «las Lagunas» (the article in lower case, as the
    BOE writes it; any other first word with a capital)."""
    rest = re.sub(r"\s+", " ", rest).strip(" ,.;")
    head = rest.split(" ", 1)[0]
    if head not in ("el", "la", "los", "las"):
        rest = rest[:1].upper() + rest[1:]  # «Conde de luna» → «Luna»
    prep = prep.strip().lower()
    if prep in ("", "de"):
        return rest
    if prep == "del":
        return f"el {rest}"
    if prep.startswith("d") and prep != "de":
        return f"{prep}{rest}"  # d'
    return rest


def issuing(text: str) -> re.Match | None:
    """Where an order says it issues a carta: «manda expedir», or «mandando expedir» in an order that cancels nothing."""
    return ISSUE.search(text) or (None if CANCEL.search(text) else ISSUING.search(text))


def titles_in(text: str) -> list[tuple[str, str]] | None:
    """The (rank, place) of every title an issuing order names, from its title text («, con Grandeza de España» out);
    None when the wording is not one the rules read."""
    issue = issuing(text)
    m = CARTA.search(text, issue.end()) if issue else None
    if not m:
        return None
    rest = text[m.end():]
    if SAME.match(rest):  # cancelled and issued anew «en el mismo título»: the title the text names first, to its end
        first = FIRST_TITLE.search(text)
        rest = FIRST_END.split(text[first.end():], 1)[0] if first else ""
    else:
        subject = SUBJECT.search(rest)
        # Between the carta and the subject only the kind of succession and «sin perjuicio…», never a rank.
        if not subject or RANK_RE.search(rest[:subject.start()]) or len(rest[:subject.start()]) > 120:
            return None
        rest = rest[subject.end():]
    rest = TAIL.sub("", ASIDE.sub("", HOLDER.sub("", rest))).strip(" .,;«»\"“”")
    out = []
    for part in SPLIT.split(rest):
        part = GRANDEZA.sub("", part).strip(" .,;«»\"“”")
        pm = PLACE.match(part)
        rank_word = RANK_RE.match(part)
        # The case-insensitive PLACE lets «de» stand for a capital: the place must start with one, or an article.
        if not pm or not rank_word or not PLACE_CASED.match(part[rank_word.end():]):
            return None
        place = place_of(pm.group(1), pm.group(2))
        if NAMES.search(place) or "," in place:  # the holder not cut off («Monte Olivara favor de…»), a stray comma
            return None
        out.append((rank_of(rank_word.group(0)), place))
    return out or None


def title_named(text: str) -> tuple[str, str] | None:
    """The (rank, place) of the first title an order names («en el título de Marqués de X», «en el Marquesado de X»),
    up to the holder, a comma or a semicolon; None when there is none (a Grandeza alone)."""
    m = NAMED.search(text)
    if not m:
        return None
    part = re.split(r"[,;]", FIRST_END.split(HOLDER.sub("", text[m.end():]), 1)[0], maxsplit=1)[0].strip(" .«»\"“”")
    rank_word = RANK_RE.match(part)
    pm = rank_word and AFTER_RANK.match(part[rank_word.end():])
    if not pm:
        return None
    place = place_of(pm.group(1), pm.group(2))
    return None if NAMES.search(place) else (rank_of(rank_word.group(0)), place)


def kind_of(text: str) -> str:
    return next((k for k, rx in KINDS if rx.search(text)), "sucesion")


def classify(item: dict) -> str:
    """What an item is: "issue" (an order issuing a Carta de Sucesión, also one that cancels an earlier one and issues
    anew), "cancel" (cancels only), "correction", "rehabilitation", "solicitud" (a notice that someone asked for a
    succession, or a call to the parties), "dignidad" (a carta of a dignity that is no title of a rank: a Grandeza de
    España alone, the Almirante de Aragón), or "other"."""
    t = item["titulo"]
    if CORRECTION.search(t):
        return "correction"
    issue = issuing(t)
    if issue and CARTA.search(t, issue.end()):
        return "dignidad" if DIGNITY.search(t) else "issue"
    if CANCEL.search(t):
        return "cancel"
    if REHAB.search(t):
        return "rehabilitation"
    if re.search(r"sucesi[oó]n", t, re.I):
        return "solicitud"
    return "other"


def orders(items) -> dict:
    """The cartas of every issuing order, with no person: {cartas: [{fecha, id, rank, place, kind}], cancellations:
    [{fecha, id, rank, place}] (the orders that only cancel, whose title is read), totals, left_out}. Fails on an issuing
    order neither the rules nor OVERRIDES read, and on any name left in a place."""
    cartas, cancellations, left = [], [], {k: 0 for k in ("cancel", "correction", "rehabilitation", "solicitud", "dignidad", "other")}
    totals = {"orders": 0, "parsed": 0, "overrides": 0}
    unread, seen = [], set()
    for item in items:
        ident = item["identificador"]
        if ident in seen:  # the same item in two diarios of one day
            continue
        seen.add(ident)
        what = classify(item)
        f = item["fecha"]
        day = f"{f[:4]}-{f[4:6]}-{f[6:]}"
        if what != "issue":
            left[what] += 1
            if what == "cancel" and (title := title_named(item["titulo"])):
                cancellations.append({"fecha": day, "id": ident, "rank": title[0], "place": title[1]})
            continue
        totals["orders"] += 1
        found = titles_in(item["titulo"])
        if found is not None:
            totals["parsed"] += 1
        elif ident in OVERRIDES:
            totals["overrides"] += 1
            found = OVERRIDES[ident]
        else:
            unread.append(ident)
            continue
        kind = kind_of(item["titulo"])
        cartas += [{"fecha": day, "id": ident, "rank": rank, "place": place, "kind": kind} for rank, place in found]
    if unread:
        raise RuntimeError(f"boe_titulos: {len(unread)} issuing orders the rules cannot read and OVERRIDES lacks: "
                           f"{', '.join(unread[:20])}")
    if named := [c["id"] for c in cartas if NAMES.search(c["place"])]:
        raise RuntimeError(f"boe_titulos: a name is left in the place of {', '.join(named[:10])}")
    return {"cartas": cartas, "cancellations": cancellations, "totals": totals, "left_out": left}


# --- Ley 20/2022 -----------------------------------------------------------------------------------------------------

# Art. 41.1 of Ley 20/2022 de Memoria Democrática (BOE-A-2022-17099), its 33 entries as the law writes them, with the
# title each abolishes as (rank, place), or None for the two that abolish a Grandeza and no title (14, the Grandeza of
# the Conde de Rodezno, whose title stays; 26, one granted to a person). The law writes «lturmendi» with an «l».
SUPRIMIDOS_LEY_20_2022 = [
    ("Duque de Primo de Rivera, con Grandeza de España.", ("duque", "Primo de Rivera")),
    ("Duque de Calvo Sotelo, con Grandeza de España.", ("duque", "Calvo Sotelo")),
    ("Duque de Mola, con Grandeza de España.", ("duque", "Mola")),
    ("Conde del Alcázar de Toledo, con Grandeza de España.", ("conde", "el Alcázar de Toledo")),
    ("Conde de Labajos.", ("conde", "Labajos")),
    ("Marqués de Dávila y la Grandeza de España que se le une.", ("marques", "Dávila")),
    ("Marqués de Saliquet.", ("marques", "Saliquet")),
    ("Marqués de Queipo de Llano.", ("marques", "Queipo de Llano")),
    ("Marqués de Alborán.", ("marques", "Alborán")),
    ("Conde del Jarama.", ("conde", "el Jarama")),
    ("Marqués de Varela de San Fernando.", ("marques", "Varela de San Fernando")),
    ("Conde de Benjumea.", ("conde", "Benjumea")),
    ("Marqués de Somosierra.", ("marques", "Somosierra")),
    ("Grandeza de España otorgada al conde de Rodezno.", None),
    ("Marqués de San Leonardo de Yagüe.", ("marques", "San Leonardo de Yagüe")),
    ("Conde de la Cierva.", ("conde", "la Cierva")),
    ("Marqués de Vigón.", ("marques", "Vigón")),
    ("Conde de Fenosa.", ("conde", "Fenosa")),
    ("Conde del Castillo de la Mota.", ("conde", "el Castillo de la Mota")),
    ("Marqués de Suanzes.", ("marques", "Suanzes")),
    ("Marqués de Kindelán.", ("marques", "Kindelán")),
    ("Conde de Pallasar.", ("conde", "Pallasar")),
    ("Marqués de Casa Cervera.", ("marques", "Casa Cervera")),
    ("Conde de Martín Moreno.", ("conde", "Martín Moreno")),
    ("Marqués de Bilbao Eguía.", ("marques", "Bilbao Eguía")),
    ("Grandeza de España a don Fernando Suárez de Tangil y de Angulo.", None),
    ("Conde de Bau.", ("conde", "Bau")),
    ("Duque de Carrero Blanco, con Grandeza de España.", ("duque", "Carrero Blanco")),
    ("Señorío de Meirás, con Grandeza de España.", ("senor", "Meirás")),
    ("Duque de Franco, con Grandeza de España.", ("duque", "Franco")),
    ("Marqués de Arias Navarro, con Grandeza de España.", ("marques", "Arias Navarro")),
    ("Conde de Rodríguez de Valcárcel.", ("conde", "Rodríguez de Valcárcel")),
    ("Conde de lturmendi.", ("conde", "Iturmendi")),
]


def law_titles(html_text: str) -> list[list[str]]:
    """The titles art. 41.1 abolished, [rank, place], after checking that each of its 33 entries is in the cached
    law (its text with the tags out and the spaces folded)."""
    import html as _html
    text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", html_text)))
    start = text.find("Artículo 41.")
    if start < 0:
        raise RuntimeError(f"boe_titulos: no «Artículo 41.» in {LAW_FILE}")
    article = text[start:text.find("Artículo 42.", start)]
    if missing := [entry for entry, _ in SUPRIMIDOS_LEY_20_2022 if entry not in article]:
        raise RuntimeError(f"boe_titulos: {len(missing)} entries of art. 41.1 not in the cached law: {missing[:3]}")
    return [list(t) for _, t in SUPRIMIDOS_LEY_20_2022 if t]


class BoeTitulos(Source):
    info = SourceInfo(
        id="boe_titulos",
        title="«Boletín Oficial del Estado»: daily summaries (open-data API), the orders issuing letters of succession "
        "(«Cartas de Sucesión») of noble titles since 1 September 1960; «Ley 20/2022 de Memoria Democrática», art. 41.1",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage="https://www.boe.es/datosabiertos/api/api.php",
        license=f"BOE reuse terms (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion): reuse with the "
        f"citation «{CITATION_ES}» and a link to https://www.boe.es, without suggesting the work is official, with the "
        f"date of the last update; personal data under the GDPR and the LOPDGDD (no name is kept past the raw extract)",
        description="Every order of the Ministry of Justice (now the Ministry for the Presidency, Justice and Relations "
        "with Parliament) that issues a letter of succession in a noble title, read from the title of each item of the "
        "BOE's daily summary, from the first summary the API serves (1 September 1960). The holder's name is dropped; "
        "what is kept is the date, the BOE identifier, the rank and the name of the title. The text of the law «Ley "
        "20/2022» gives the 33 titles and Grandezas its article 41.1 abolished.",
        used_for=["Titles named after a municipality lens and Latest succession lens", "Noble titles panel"],
    )

    def _record(self, rel: str) -> None:
        """The manifest entry of a year's extract (the cartociudad precedent: one entry per file, its digest now)."""
        body = (self.raw_dir / rel).read_bytes()
        manifest = core_fetch.read_manifest(self.id)
        old = manifest.get(rel, {})
        sha = hashlib.sha256(body).hexdigest()
        if old.get("sha256") == sha:
            return
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        manifest[rel] = {"url": API.format(rel[len(DIR) + 1:len(DIR) + 5] + "MMDD"), "sha256": sha, "bytes": len(body),
                         "first_retrieved": old.get("first_retrieved", now), "retrieved": now,
                         "partial": "extract: per-day status and diario numbers, and the items whose title matches "
                         "boe_titulos.BROAD (boe_titulos.py)"}
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def fetch(self, force=False):
        self.download(LAW_URL, LAW_FILE, force=force)
        today = date.today()
        if force:
            for p in (self.raw_dir / DIR).glob("*.json"):
                p.unlink()
        lock = threading.Lock()

        def record(rel):
            with lock:
                self._record(rel)

        years = range(FIRST_DAY.year, today.year + 1)
        with ThreadPoolExecutor(YEARS_AT_ONCE) as ex:
            asked = sum(ex.map(lambda y: fetch_year(self.raw_dir, y, today, record), years))
        print(f"    {asked} days asked")

    def cite(self, files: list[dict]) -> list[dict]:
        """The Almanac lists the year extracts as one row (their bytes summed, the latest retrieval, a hash of their
        hashes) with the API's day pattern: sixty-odd rows of one endpoint say nothing more (the aemet_avisos
        precedent)."""
        years = [f for f in files if f["file"].startswith(f"{DIR}/")]
        if not years:
            return files
        joined = hashlib.sha256("".join(f["sha256"] for f in years).encode()).hexdigest()
        entry = {"file": f"{DIR}/*.json ({len(years)})", "url": API.format("{AAAAMMDD}"),
                 "retrieved": max(f["retrieved"] for f in years), "sha256": joined, "bytes": sum(f["bytes"] for f in years)}
        return [f for f in files if f not in years] + [entry]

    def extracts(self) -> dict[int, dict]:
        files = sorted((self.raw_dir / DIR).glob("*.json"))
        if not files:
            raise RuntimeError("boe_titulos: nothing cached; run fetch boe_titulos --country es")
        return {int(f.stem): json.loads(f.read_text()) for f in files}

    def process(self):
        extracts = self.extracts()
        law = (self.raw_dir / LAW_FILE).read_text(encoding="utf-8")
        to = complete(extracts)
        laws = law_titles(law)
        out = orders(item for y in sorted(extracts) for item in extracts[y]["items"])
        manifest = core_fetch.read_manifest(self.id)
        retrieved = max(m["retrieved"] for k, m in manifest.items() if k.startswith(DIR))[:10]
        print(f"    {out['totals']['orders']} issuing orders, {len(out['cartas'])} cartas, "
              f"{out['totals']['overrides']} from OVERRIDES; left out {out['left_out']}")
        return {
            "vintage": f"BOE daily summaries, {long_day(FIRST_DAY)} – {long_day(date.fromisoformat(to))}", "_files": [LAW_FILE, *(year_file(y) for y in extracts)],
            "retrieved": retrieved, "window": {"from": FIRST_DAY.isoformat(), "to": to},
            **out, "suppressed": laws,
        }
