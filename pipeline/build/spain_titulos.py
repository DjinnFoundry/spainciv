"""titulos.json: the noble titles whose name is the name of a municipality, with every Carta de Sucesión the BOE has
issued in them since 1 September 1960, for the lenses «Títulos con nombre de municipio» and «Última sucesión» and their
panel (web/js/ext/titulos; DECISIONS E560-E563, A260-A261). The cartas come from pipeline/sources/es/boe_titulos.py,
which keeps no person.

* **A title** is its rank (masculine: a Condesa holds a Condado) and its place, folded without its article, spaces or
  hyphens (E561): «Marqués de Ariza» and «Marquesa de Ariza» are one title, and so are «Condado del Valle» and
  «Condado de Valle». TYPOS joins the BOE's misprints to their title; DISTINCT keeps apart the pairs that fold together
  but are two titles (their cartas interleave, held by other families).
* **Its municipality** (E561): the place folded (accents, case, punctuation; «del X» read «el X») against each
  municipality's name in reading order (INE, «La Bañeza»), each side of a bilingual «Elx/Elche» on its own; then both
  without spaces («Torre Hermosa» is Torrehermosa); then, only for a place with no article of its own, the names
  without theirs («Pobla de Claramunt» is La Pobla de Claramunt, while «la Conquista» is not Conquista). The Spanish
  forms of Catalan, Galician and Basque names (Gerona, Lérida, Villagarcía) do not match: INE writes the official
  names only. One municipality places the title on the hex of its capital (spain_fiesta.municipality_cells); several
  make it `ambiguous` and none `sin municipio`: both stay off the map.
* **Left out** (E562): the titles art. 41.1 of Ley 20/2022 abolished, listed by name.
* **Figures**: cartas per year over every title, placed or not; the years between two cartas of one title more than
  MIN_GAP_DAYS apart (a cancelled carta issued again within weeks is one succession), as a median and quartiles,
  leaving out a gap that ends in a carta issued by court ruling or within REISSUE_DAYS of an order that cancelled a
  carta of that title. Only titles with two cartas inside the window give a gap, so long gaps are under-represented.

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
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.boe_titulos import CITATION_ES, LAW_ID, NAMES
from ..sources.es.provinces import display_name
from .spain_fiesta import municipality_cells
from .texts_es import vintage

SOURCE = "boe_titulos"
REQUIRES = ["_world", "siane", "ine_padron", SOURCE]
FILE = "titulos.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
MIN_GAP_DAYS = 60
REISSUE_DAYS = 365  # a carta this soon after an order that cancelled one of its title is a re-issue, not a succession
# The dignity of each rank: «Marquesado de Ariza» / "Marquessate of Ariza", in the order of precedence.
RANKS = [
    ("principe", tr("Principado", "Principality")),
    ("duque", tr("Ducado", "Dukedom")),
    ("condeduque", tr("Condado-Ducado", "Count-Dukedom")),
    ("marques", tr("Marquesado", "Marquessate")),
    ("conde", tr("Condado", "Countship")),
    ("vizconde", tr("Vizcondado", "Viscountcy")),
    ("baron", tr("Baronía", "Barony")),
    ("senor", tr("Señorío", "Lordship")),
]
RANK_INDEX = {r: i for i, (r, _) in enumerate(RANKS)}
ARTICLES = ("el", "la", "los", "las", "l", "els", "les", "es", "sa", "ses", "o", "a", "os", "as")
CITATION = tr(f"{CITATION_ES}. Elaboración propia: no es una relación oficial de títulos vigentes.",
              f"«{CITATION_ES}» (based on data from the BOE). Our own work: not an official list of titles in force.")
# check()'s anchors: the order of 1 January 2026, a title with no municipality; and the Condado de Cheste, on the hex of
# Cheste's capital, in the province of Valencia (the hex's own municipality is Chiva, which holds most of it).
LAGUNAS = ("BOE-A-2026-28", "conde", "las Lagunas")
CHESTE = ("conde", "Cheste", "46109")
FLOORS = {"parsed": 4400, "titles": 2400, "placed": 550}  # from the first real run (DECISIONS F230)
# Misprints of a title's place in the BOE, (rank, folded place) → the folded place of its other cartas: the same
# family holds the title before and after, or the word exists nowhere else («Capmpollano», «Viliarrubio»). Checked
# against the order titles of 3 December 2026 (DECISIONS E561).
TYPOS = {
    ("baron", "alcahali y san juan de mosquera"): "alcalali y san juan de mosquera",
    ("baron", "canet de borenguer"): "canet de berenguer",
    ("baron", "la torre de endelsa"): "la torre de endolsa",
    ("conde", "canete de las torres"): "cañete de las torres",
    ("conde", "castelflorit"): "castellflorit",
    ("conde", "cavanillas de los torneros de enriquez"): "canillas de los torneros de enriquez",
    ("conde", "fuente el sance"): "fuente el salce",
    ("conde", "monteaguo de mendoza"): "monteagudo de mendoza",
    ("conde", "torre de sanchez dalp"): "torres de sanchez dalp",
    ("conde", "torres saura"): "torre saura",
    ("conde", "torres velarde"): "torre velarde",
    ("marques", "alhendin de la vega y granada"): "alhendin de la vega de granada",
    ("marques", "bellmar"): "bellamar",
    ("marques", "capmpollano"): "campollano",
    ("marques", "cellos carvajal"): "ceballos carvajal",
    ("marques", "jaral de berrio"): "jaral del berrio",
    ("marques", "las riveras de bocono y del masparro"): "las riveras del bocono y del masparro",
    ("marques", "motesa"): "montesa",
    ("marques", "villar del tajo"): "villar de tajo",
    ("marques", "vinet"): "vinent",
    ("vizconde", "peñaparda flores"): "peñaparda de flores",
    ("vizconde", "viliarrubio"): "villarrubio",
}
# Pairs that fold to one key but are two titles: their cartas interleave, each spelling held by its own family over the
# years (the order titles of 3 December 2026; DECISIONS E561). Each keeps its whole folded place as its key. Not a
# pair: Torre Hermosa and Torrehermosa, one title that a 2014 court ruling took back from the line that held it in 2008.
DISTINCT = {
    ("conde", "mejorada"), ("conde", "la mejorada"), ("conde", "villamar"), ("conde", "villa mar"),
    ("conde", "villanueva"), ("conde", "la villanueva"), ("marques", "arcos"), ("marques", "los arcos"),
    ("marques", "salinas"), ("marques", "las salinas"), ("marques", "torreblanca"), ("marques", "torre blanca"),
}


def fold(s: str) -> str:
    """Accents (ñ kept), case and punctuation out: «L'Alcora» → «l alcora», «Bétera-Ñora» → «betera ñora»."""
    s = unicodedata.normalize("NFKD", s.replace("ñ", "\0").replace("Ñ", "\0"))
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("\0", "ñ").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", s)).strip()


def bare(folded: str) -> str:
    """A folded name without its leading article: «la pobla de claramunt» → «pobla de claramunt»."""
    head, _, rest = folded.partition(" ")
    return rest if rest and head in ARTICLES else folded


def squeeze(folded: str) -> str:
    """A folded name without its spaces (so without hyphens either), its article kept apart: «torre hermosa» →
    «torrehermosa», «el villar» → «el villar» (not Elvillar)."""
    rest = bare(folded)
    return folded[:len(folded) - len(rest)] + rest.replace(" ", "")


def title_key(rank: str, place: str) -> tuple[str, str]:
    """A title's identity: its rank and its place folded, without its article or spaces, misprints joined (TYPOS); a
    DISTINCT pair keeps its whole folded place («=» first, so it never meets a squeezed key)."""
    f = fold(place)
    f = TYPOS.get((rank, f), f)
    return (rank, "=" + f) if (rank, f) in DISTINCT else (rank, squeeze(bare(f)))


def dignity(rank: str, place: str, municipal: bool = False) -> Text:
    """«Marquesado de Ariza» / "Marquessate of Ariza"; «del» for «de el». In English the place is written as the BOE
    writes it («Countship of las Lagunas») unless it is a municipality's name, capitalised as INE writes it
    («Countship of El Real»)."""
    name = dict(RANKS)[rank]
    es = re.sub(r"\bde el\b", "del", f"{name['es']} de {place}")
    return tr(es, f"{name['en']} of {place[:1].upper() + place[1:] if municipal else place}")


def slug(text: str) -> str:
    """The URL key of a title, ASCII: «Condado de Saldaña» → «condado-de-saldana»."""
    return fold(text).replace("ñ", "n").replace(" ", "-")


class Matcher:
    """A title's place → the INE codes of the municipalities with that name (E561), the first step that finds any: the
    whole names folded; the same without spaces; and, for a place with no article of its own, the municipalities' names
    without theirs, also without spaces. A place with an article only meets a name with the same article."""

    STEPS = (lambda f: f, squeeze, bare, lambda f: squeeze(bare(f)))

    def __init__(self, names: dict[str, str]):
        self.tables: list[dict[str, set[str]]] = [{} for _ in self.STEPS]
        for code, name in names.items():
            for side in name.split("/"):
                if f := fold(side):
                    for table, step in zip(self.tables, self.STEPS):
                        table.setdefault(step(f), set()).add(code)

    def __call__(self, place: str) -> list[str]:
        f = fold(place)
        keys = (f, squeeze(f)) + ((f, squeeze(f)) if bare(f) == f else ())
        return sorted(next((codes for table, k in zip(self.tables, keys) if (codes := table.get(k))), ()))


def municipality_names(siane: list[dict], padron: dict) -> dict[str, str]:
    """INE code → the name in reading order, for every municipality on the map (INE's padrón; SIANE's name read with
    provinces.display_name where the padrón has none)."""
    return {m["geoid"]: padron.get(m["geoid"], {}).get("display") or display_name(m["name"]) for m in siane}


def interval(titles: dict, cancelled: dict) -> dict:
    """Years between two cartas of one title more than MIN_GAP_DAYS apart: median, quartiles, how many gaps and from
    how many titles. A gap is left out when its later carta is issued by court ruling, or within REISSUE_DAYS after an
    order that cancelled a carta of that title (`cancelled`: title key → dates): both re-issue, nobody succeeds."""
    gaps, giving = [], 0
    for key, cartas in titles.items():
        cs = sorted(cartas, key=lambda c: c["fecha"])
        mine = [(b - a).days / 365.25 for a, b, kind in
                ((date.fromisoformat(x["fecha"]), date.fromisoformat(y["fecha"]), y["kind"]) for x, y in zip(cs, cs[1:]))
                if (b - a).days > MIN_GAP_DAYS and kind != "sentencia"
                and not any(0 <= (b - c).days <= REISSUE_DAYS for c in cancelled.get(key, ()))]
        gaps += mine
        giving += bool(mine)
    if len(gaps) < 4:
        return {"median": None, "q1": None, "q3": None, "n": len(gaps), "titles": giving}
    q1, med, q3 = statistics.quantiles(gaps, n=4, method="inclusive")
    return {"median": round(med, 1), "q1": round(q1, 1), "q3": round(q3, 1), "n": len(gaps), "titles": giving}


def titulos(src: dict, names: dict[str, str], cells: dict[str, int]) -> dict:
    """The file's body from the interim (its cartas), the municipalities' names and the hex of each capital."""
    match = Matcher(names)
    suppressed = {title_key(r, p) for r, p in src["suppressed"]}
    by: dict[tuple[str, str], list[dict]] = {}
    for c in src["cartas"]:
        by.setdefault(title_key(c["rank"], c["place"]), []).append(c)
    placed, ambiguous, gone, no_place = [], [], [], 0
    cancelled: dict[tuple[str, str], list[date]] = {}
    for c in src["cancellations"]:
        cancelled.setdefault(title_key(c["rank"], c["place"]), []).append(date.fromisoformat(c["fecha"]))
    for key in sorted(by, key=lambda k: (k[1].lstrip("="), RANK_INDEX[k[0]])):
        cartas = sorted(by[key], key=lambda c: (c["fecha"], c["id"]))
        rank = key[0]
        # the latest spelling that is no misprint
        place = next((c["place"] for c in reversed(cartas) if (rank, fold(c["place"])) not in TYPOS), cartas[-1]["place"])
        if key in suppressed:
            gone.append({"name": dignity(rank, place)})
            continue
        munis = match(place)
        if len(munis) > 1:
            ambiguous.append({"name": dignity(rank, place), "munis": munis})
        elif not munis:
            no_place += 1
        else:
            name = dignity(rank, place, municipal=True)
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
              "rehabilitations": left["rehabilitation"], "cancellations": left["cancel"],
              "dignities": left["dignidad"], "other": left["other"]}
    return {"ranks": [{"id": r, "name": n} for r, n in RANKS], "titles": placed, "per_year": per_year,
            "totals": totals, "ambiguous": ambiguous, "suppressed": gone, "interval": interval(by, cancelled)}


def build() -> None:
    world = load_interim("_world")
    grid, owner, proj = HexGrid(**world["grid"]), world["owner"], active().world_projection(world)
    siane = load_interim("siane")["municipalities"]
    names = municipality_names(siane, load_interim("ine_padron")["municipalities"])
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    body = titulos(src, names, municipality_cells(grid, owner, proj, siane))
    t = body["totals"]
    print(f"    {t['titles']} titles in {t['cartas']} cartas of {t['orders']} orders: {t['placed']} on the map, "
          f"{t['ambiguous']} ambiguous, {t['no_place']} with no municipality, {t['suppressed']} abolished; "
          f"interval {body['interval']}")
    write_web(FILE, {"version": VERSION, "sources": [SOURCE], "vintage": vintage(payload["vintage"]),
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
    first real run, every title on a Spanish land hex, the totals adding up, no two titles of one rank on one
    municipality (bar a DISTINCT pair), no title whose place has an article on a municipality whose name lacks it
    («la Conquista» is not Conquista), BOE-A-2026-28 read as the Condado de las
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
    keys = [title_key(doc["ranks"][x["rank"]]["id"], x["place"]) for x in doc["titles"]]
    shared: dict[tuple, list[str]] = {}
    for x, key in zip(doc["titles"], keys):
        if not key[1].startswith("="):  # a DISTINCT pair may share its municipality
            shared.setdefault((x["rank"], x["muni"]), []).append(x["slug"])
    if twice := [v for v in shared.values() if len(v) > 1]:
        bad.append(f"{len(twice)} municipalities hold two titles of one rank ({twice[:3]})")
    sides = lambda name: {squeeze(fold(s)) for s in name.split("/")}
    if article := [x["slug"] for x in doc["titles"]
                   if bare(fold(x["place"])) != fold(x["place"]) and squeeze(fold(x["place"])) not in sides(x["municipality"])]:
        bad.append(f"{len(article)} titles with an article on a municipality without it ({', '.join(article[:5])})")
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
