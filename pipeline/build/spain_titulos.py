"""titulos.json: the noble titles whose name is the name of a municipality, with every Carta de Sucesión the BOE has
issued in them since 1 September 1960, for the lenses «Títulos con nombre de municipio» and «Última sucesión» and their
panel (web/js/ext/titulos; DECISIONS E560-E563, A260-A261). The cartas come from pipeline/sources/es/boe_titulos.py,
which keeps no person.

* **A title** is its rank (masculine: a Condesa holds a Condado) and its place, folded (E561): «Marqués de Ariza» and
  «Marquesa de Ariza» are one title.
* **Its municipality** (E561): the place folded (accents, case, punctuation; «del X» read «el X») against each
  municipality's name in reading order (INE, «La Bañeza»), each side of a bilingual «Elx/Elche» on its own; when none
  matches, the place and the names without a leading article and with their accents («Pobla de Claramunt» is La Pobla
  de Claramunt; «las Navas» is not Navàs). One
  municipality places the title on the hex of its capital (spain_fiesta.municipality_cells); several make it
  `ambiguous` and none `sin municipio`: both stay off the map.
* **Left out** (E562): the titles art. 41.1 of Ley 20/2022 abolished, listed by name.
* **Figures**: cartas per year over every title, placed or not; the years between two cartas of one title more than
  MIN_GAP_DAYS apart (a cancelled carta issued again within weeks is one succession), as a median and quartiles.

Sharing a name is a coincidence the map shows, not a claim that a title was granted over that town: the panel says
so. No field holds a person; check() scans the file.
"""

from __future__ import annotations

import json
import re
import statistics
import unicodedata
from datetime import date
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, write_web
from ..countries import active
from ..sources.es.boe_titulos import CITATION_ES, LAW_ID, NAMES
from ..sources.es.provinces import display_name
from .spain_fiesta import municipality_cells
from .texts_es import EN_MONTHS, MONTHS

SOURCE = "boe_titulos"
REQUIRES = ["_world", "siane", "ine_padron", SOURCE]
FILE = "titulos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
MIN_GAP_DAYS = 60
# The dignity of each rank: «Marquesado de Ariza» / "Marquessate of Ariza", in the order of precedence.
RANKS = [
    ("principe", tr("Principado", "Principality")),
    ("duque", tr("Ducado", "Dukedom")),
    ("condeduque", tr("Condado-Ducado", "Count-Dukedom")),
    ("marques", tr("Marquesado", "Marquessate")),
    ("conde", tr("Condado", "County")),
    ("vizconde", tr("Vizcondado", "Viscountcy")),
    ("baron", tr("Baronía", "Barony")),
    ("senor", tr("Señorío", "Lordship")),
]
RANK_INDEX = {r: i for i, (r, _) in enumerate(RANKS)}
ARTICLES = ("el", "la", "los", "las", "l", "els", "les", "es", "sa", "ses", "o", "a", "os", "as")
CITATION = tr(f"{CITATION_ES} (www.boe.es). Elaboración propia: no es una relación oficial de títulos vigentes.",
              f"«{CITATION_ES}» (based on data from the BOE, www.boe.es). Our own work: not an official list of "
              "titles in force.")
# check()'s anchors: the order of 1 January 2026, a title with no municipality; and the Condado de Cheste, on the hex of
# Cheste's capital, in the province of Valencia (the hex's own municipality is Chiva, which holds most of it).
LAGUNAS = ("BOE-A-2026-28", "conde", "las Lagunas")
CHESTE = ("conde", "Cheste", "46109")
FLOORS = {"parsed": 4400, "titles": 2400, "placed": 550}  # from the first real run (DECISIONS F230)


def fold(s: str, accents: bool = False) -> str:
    """Case and punctuation out, and accents too unless `accents`: «L'Alcora» → «l alcora», «Bétera» → «betera»."""
    if not accents:
        s = unicodedata.normalize("NFKD", s.replace("ñ", "\0").replace("Ñ", "\0"))
        s = "".join(c for c in s if not unicodedata.combining(c)).replace("\0", "ñ")
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", s)).strip()


def bare(folded: str) -> str:
    """A folded name without its leading article: «la pobla de claramunt» → «pobla de claramunt»."""
    head, _, rest = folded.partition(" ")
    return rest if rest and head in ARTICLES else folded


def title_key(rank: str, place: str) -> tuple[str, str]:
    return rank, fold(place)


def dignity(rank: str, place: str) -> Text:
    """«Marquesado de Ariza» / "Marquessate of Ariza"; «Condado de las Lagunas» / "County of Las Lagunas"; «del» for
    «de el»."""
    name = dict(RANKS)[rank]
    es = re.sub(r"\bde el\b", "del", f"{name['es']} de {place}")
    return tr(es, f"{name['en']} of {place[:1].upper()}{place[1:]}")


def day_text(iso: str) -> Text:
    """«1 de septiembre de 1960» / "1 September 1960"."""
    d = date.fromisoformat(iso)
    return tr(f"{d.day} de {MONTHS[d.month - 1]} de {d.year}", f"{d.day} {EN_MONTHS[d.month - 1]} {d.year}")


def window_text(window: dict) -> Text:
    """The vintage: «Sumarios del BOE del 1 de septiembre de 1960 al 3 de diciembre de 2026»."""
    a, b = day_text(window["from"]), day_text(window["to"])
    return tr(f"Sumarios del BOE del {a['es']} al {b['es']}", f"BOE daily summaries, {a['en']} to {b['en']}")


def slug(text: str) -> str:
    """The URL key of a title, ASCII: «Condado de Saldaña» → «condado-de-saldana»."""
    return fold(text).replace("ñ", "n").replace(" ", "-")


class Matcher:
    """A title's place → the INE codes of the municipalities with that name (E561): the whole names without accents,
    case or punctuation; when none, the names without a leading article, accents kept («las Navas» is not Navàs)."""

    def __init__(self, names: dict[str, str]):
        self.full: dict[str, set[str]] = {}
        self.bare: dict[str, set[str]] = {}
        for code, name in names.items():
            for side in name.split("/"):
                if f := fold(side):
                    self.full.setdefault(f, set()).add(code)
                    self.bare.setdefault(bare(fold(side, accents=True)), set()).add(code)

    def __call__(self, place: str) -> list[str]:
        return sorted(self.full.get(fold(place)) or self.bare.get(bare(fold(place, accents=True))) or ())


def municipality_names(siane: list[dict], padron: dict) -> dict[str, str]:
    """INE code → the name in reading order, for every municipality on the map (INE's padrón; SIANE's name read with
    provinces.display_name where the padrón has none)."""
    return {m["geoid"]: padron.get(m["geoid"], {}).get("display") or display_name(m["name"]) for m in siane}


def interval(titles: dict) -> dict:
    """Years between two cartas of one title more than MIN_GAP_DAYS apart: median, quartiles and how many."""
    gaps = []
    for cartas in titles.values():
        days = sorted(date.fromisoformat(c["fecha"]) for c in cartas)
        gaps += [(b - a).days / 365.25 for a, b in zip(days, days[1:]) if (b - a).days > MIN_GAP_DAYS]
    if len(gaps) < 4:
        return {"median": None, "q1": None, "q3": None, "n": len(gaps)}
    q1, med, q3 = statistics.quantiles(gaps, n=4, method="inclusive")
    return {"median": round(med, 1), "q1": round(q1, 1), "q3": round(q3, 1), "n": len(gaps)}


def titulos(src: dict, names: dict[str, str], cells: dict[str, int]) -> dict:
    """The file's body from the interim (its cartas), the municipalities' names and the hex of each capital."""
    match = Matcher(names)
    suppressed = {title_key(r, p) for r, p in src["suppressed"]}
    by: dict[tuple[str, str], list[dict]] = {}
    for c in src["cartas"]:
        by.setdefault(title_key(c["rank"], c["place"]), []).append(c)
    placed, ambiguous, gone, no_place = [], [], [], 0
    for key in sorted(by, key=lambda k: (k[1], RANK_INDEX[k[0]])):
        cartas = sorted(by[key], key=lambda c: (c["fecha"], c["id"]))
        rank, place = key[0], cartas[-1]["place"]  # the latest spelling
        name = dignity(rank, place)
        if key in suppressed:
            gone.append({"name": name})
            continue
        munis = match(place)
        if len(munis) > 1:
            ambiguous.append({"name": name, "munis": munis})
        elif not munis:
            no_place += 1
        else:
            placed.append({"rank": RANK_INDEX[rank], "place": place, "name": name, "slug": slug(name["es"]),
                           "muni": munis[0], "municipality": names[munis[0]], "cell": cells[munis[0]],
                           "cartas": [[c["fecha"], c["id"], c["kind"]] for c in cartas]})
    placed.sort(key=lambda t: (-len(t["cartas"]), [-int(x) for x in t["cartas"][-1][0].split("-")], t["slug"]))
    per_year: dict[str, int] = {str(y): 0 for y in range(int(src["window"]["from"][:4]), int(src["window"]["to"][:4]) + 1)}
    for c in src["cartas"]:
        per_year[c["fecha"][:4]] += 1
    left = src["left_out"]
    totals = {"orders": src["totals"]["orders"], "parsed": src["totals"]["parsed"],
              "overrides": src["totals"]["overrides"], "cartas": len(src["cartas"]), "titles": len(by),
              "placed": len(placed), "ambiguous": len(ambiguous), "no_place": no_place, "suppressed": len(gone),
              "corrections": left["correction"], "solicitudes": left["solicitud"],
              "rehabilitations": left["rehabilitation"], "cancellations": left["cancel"]}
    return {"ranks": [{"id": r, "name": n} for r, n in RANKS], "titles": placed, "per_year": per_year,
            "totals": totals, "ambiguous": ambiguous, "suppressed": gone, "interval": interval(by)}


def build() -> None:
    world = load_interim("_world")
    grid, owner, proj = HexGrid(**world["grid"]), world["owner"], active().world_projection(world)
    siane = load_interim("siane")["municipalities"]
    names = municipality_names(siane, load_interim("ine_padron")["municipalities"])
    src = load_interim(SOURCE)
    body = titulos(src, names, municipality_cells(grid, owner, proj, siane))
    t = body["totals"]
    print(f"    {t['titles']} titles in {t['cartas']} cartas of {t['orders']} orders: {t['placed']} on the map, "
          f"{t['ambiguous']} ambiguous, {t['no_place']} with no municipality, {t['suppressed']} abolished; "
          f"interval {body['interval']}")
    write_web(FILE, {"version": VERSION, "sources": [SOURCE], "vintage": window_text(src["window"]),
                     "retrieved": src["retrieved"], "window": src["window"], **body, "law": LAW_ID,
                     "citation": CITATION})


# --- check -----------------------------------------------------------------------------------------------------------

def strings(x):
    """Every string in a JSON value."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def people(doc) -> list[str]:
    """The strings of the file that look like a person (boe_titulos.NAMES: «favor», or «don»/«doña» and two words)."""
    return [s for s in strings(doc) if NAMES.search(s)]


def check(web_dir) -> list[tuple[str, str]]:
    """No person in the file (no string with «favor», or «don»/«doña» and two words after it), the floors of the
    first real run, every title on a Spanish land hex, the totals adding up, BOE-A-2026-28 read as the Condado de las
    Lagunas and left off the map (no municipality has that name), and the Condado de Cheste with Cheste's INE code on a
    hex of the province of Valencia."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the noble titles lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    overlay = web_dir / FILE.replace(".json", ".en.json")
    world = json.loads((web_dir / "world.json").read_text())
    owner = world["owner"]
    bad, t = [], doc["totals"]
    for p, d in ((path, doc), (overlay, json.loads(overlay.read_text()) if overlay.exists() else {})):
        if found := people(d):
            bad.append(f"{p.name} holds what looks like a person: {found[:3]}")
    if low := [k for k, v in FLOORS.items() if t[k] < v]:
        bad.append("below the first run's floors: " + ", ".join(f"{k} {t[k]} < {FLOORS[k]}" for k in low))
    if off := [x["slug"] for x in doc["titles"] if not (0 <= x["cell"] < len(owner) and owner[x["cell"]] >= 0)]:
        bad.append(f"{len(off)} titles off Spanish land ({', '.join(off[:5])})")
    if t["placed"] + t["ambiguous"] + t["no_place"] + t["suppressed"] != t["titles"]:
        bad.append("placed, ambiguous, no_place and suppressed do not add up to the titles")
    if sum(doc["per_year"].values()) != t["cartas"]:
        bad.append("the cartas per year do not add up to the cartas")
    ident, rank, place = LAGUNAS
    try:
        cartas = load_interim(SOURCE)["cartas"]
    except FileNotFoundError:
        cartas = None
    if cartas is not None and not any((c["id"], c["rank"], c["place"]) == LAGUNAS for c in cartas):
        bad.append(f"{ident} is not read as {rank} of {place}")
    if any(fold(x["place"]) == fold(place) for x in doc["titles"]):
        bad.append(f"{place} is on the map, but no municipality has that name")
    rank, place, code = CHESTE
    ch = next((x for x in doc["titles"] if (doc["ranks"][x["rank"]]["id"], x["place"]) == (rank, place)), None)
    if ch is None or ch["muni"] != code or world["states"][owner[ch["cell"]]]["fips"] != code[:2]:
        bad.append(f"the {rank} of {place} is not on a hex of its province with INE code {code}")
    notes = [("NOTE", f"{FILE}: {t['orders']} orders ({t['overrides']} read from OVERRIDES), {t['titles']} titles, "
                      f"{t['ambiguous']} ambiguous, {t['no_place']} with no municipality, {t['suppressed']} abolished")]
    if bad:
        return notes + [("FAIL", f"{FILE}: " + "; ".join(bad))]
    return notes + [("PASS", f"{FILE}: {t['placed']} titles on the map with {sum(len(x['cartas']) for x in doc['titles'])} "
                             f"cartas, no person in the file, the Condado de Cheste in Valencia")]
