"""batallas.json: the battles and sieges fought in today's Spain, for the lens «Batallas y asedios» and its timeline
(web/js/ext/batallas; DECISIONS F112-F113, E270-E308, A93-A104). The source is Wikidata
(pipeline/sources/es/batallas.py, which also says what counts and how dates come back from WDQS).

* **Where** (E271): an item located (P276) in Gibraltar, or with any point in it, is Gibraltar's. Otherwise the item's
  own points (P625); without any, those of its locations (P276), leaving out a location that is a country or a region
  (its point is a centroid; the great people's AREAS), a river, a strait or a mountain range (its point is a mouth or a
  centroid; the source's AREA_CLASSES). A point is in today's Spain inside
  a municipal outline (SIANE), or, outside every outline (the 1:3M coast is simplified), where the great people's
  Placer finds a Spanish land hex for it, unless the point is inside a neighbouring country's Natural Earth polygon
  (Portugal, France, Andorra, Gibraltar, Morocco) or within BORDER_KM of it: Gibraltar is outside SIANE and smaller than
  a hex, so the grid alone would put it on La Línea. A point at sea within SEA_KM of a municipal outline, with no neighbour polygon as near, goes
  to the nearest Spanish land hex and is marked `sea`. An item whose points lie more than SPREAD_KM apart is left out
  (several places), and so is one in the source's EXCLUDE.
* **When** (E272): P585 at its best rank (preferred, else normal); else P580 with P582. Several values at the best rank
  are all printed ("718 o 722") and the event spans from the first to the last. A date vaguer than a century, or none,
  leaves the item out (`no_date`); an end before the start too (`inconsistent`). The years of an event are an interval
  of astronomical years, a decade or a century counted in full (spain_personajes.span).
* **Windows**: a decade or a century counted on historical numbering, exactly span() of precision 8 and 7 (1800–1809;
  the 19th century is 1801–1900). An event counts in every window it overlaps. The file names the decade with most
  battles (`default`), which the panel opens on.

Nothing else from Wikidata is shown: no sides, winners, commanders or casualties (E273).
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from ..core.geo import Shape, ShapeIndex, lonlat_scale, spread_mean
from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import load_interim, load_interim_payload, write_web
from ..countries import active
from ..sources.es.batallas import EXCLUDE, GIBRALTAR as GIBRALTAR_QID
from .cities import nearest_land
from .spain_personajes import Placer, date_text, historical, span
from .texts_es import EN_MONTHS, MONTHS, vintage
from .world import WATER

REQUIRES = ["_world", "siane", "natural_earth_es", "wikidata_batallas"]
FILE = "batallas.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
SOURCE = "wikidata_batallas"
SPREAD_KM = 50.0  # points of one item farther apart than this are several places
# Outside every municipal outline, a point this near a neighbour's Natural Earth polygon is the neighbour's: the strip
# between the two sources at Gibraltar (SIANE's outline of La Línea ends at about 36.153 N, Natural Earth's 1:10m
# Gibraltar at 36.141 N, measured on the files: the isthmus, which neither holds) is 1.3 to 1.6 km wide.
BORDER_KM = 1.6
SEA_KM = 22.2  # 12 nautical miles, the breadth of the territorial sea (UNCLOS art. 3), used here as a map convention
KINDS = [("battle", tr("Batalla", "Battle")), ("siege", tr("Asedio", "Siege")), ("naval", tr("Batalla naval", "Naval battle"))]
KIND_INDEX = {k: i for i, (k, _) in enumerate(KINDS)}
REASONS = ("abroad", "gibraltar", "sea_far", "area", "spread", "no_coordinates", "excluded", "no_date", "inconsistent")
GIBRALTAR = "Gibraltar"  # its Natural Earth name
RANK = {"PreferredRank": 0, "NormalRank": 1}
BC = (" a. C.", " BC")
# check()'s anchors: Las Navas de Tolosa, whose Julian day WDQS converts (the calendar inversion), and Bailén.
NAVAS = ("Q219697", "16 de julio de 1212", [1212, 1212])
BAILEN = ("Q1364346", "Bailén")


# --- where -----------------------------------------------------------------------------------------------------------

class Where:
    """Where a point falls: (hex, sea?, municipality index) or the reason it is not in today's Spain."""

    def __init__(self, world: dict, municipalities: list[dict], neighbours: list[dict]):
        self.proj = active().world_projection(world)
        self.grid = HexGrid(**world["grid"])
        self.owner = world["owner"]
        self.municipalities = municipalities
        self.placer = Placer(self.proj, self.grid, self.owner, municipalities)
        self.neighbours = [(n["name"], Shape(n["rings"])) for n in neighbours]

    def neighbour(self, lon: float, lat: float, km: float = 0.0) -> str | None:
        """The neighbour whose polygon holds the point, or is within `km` of it."""
        kx, ky = lonlat_scale(lat)
        return next((name for name, s in self.neighbours if (s.distance(lon, lat, kx, ky) <= km if km else s.contains(lon, lat))), None)

    def nearest(self, x: float, y: float, limit: float) -> tuple[float, int]:
        """(km, index) of the nearest municipal outline within `limit` km of map point x/y (inf, -1 for none)."""
        index, cell = self.placer.index, self.placer.index.cell
        reach = int(limit // cell) + 1
        seen, best = set(), (float("inf"), -1)
        gx, gy = int(x // cell), int(y // cell)
        for i in range(gx - reach, gx + reach + 1):
            for j in range(gy - reach, gy + reach + 1):
                for k in index.buckets.get((i, j), ()):
                    if k not in seen:
                        seen.add(k)
                        x0, y0, x1, y1 = index.shapes[k].bbox
                        if x0 - limit <= x <= x1 + limit and y0 - limit <= y <= y1 + limit:
                            best = min(best, (index.shapes[k].distance(x, y), k))
        return best if best[0] <= limit else (float("inf"), -1)

    def neighbour_km(self, lon: float, lat: float) -> float:
        kx, ky = lonlat_scale(lat)
        return min((s.distance(lon, lat, kx, ky) for _, s in self.neighbours), default=float("inf"))

    def at(self, lon: float, lat: float) -> tuple[int, bool, int] | str:
        x, y = self.proj(lon, lat)
        cell = self.grid.cell_at(x, y)
        if cell < 0:
            return "abroad"
        k = self.placer.index.locate(x, y)
        if k >= 0:
            c = self.placer.cell(lon, lat)
            return (c, False, k) if c is not None else "abroad"
        foreign = self.neighbour(lon, lat, BORDER_KM)
        if foreign:
            return "gibraltar" if foreign == GIBRALTAR else "abroad"
        c = self.placer.cell(lon, lat)
        if c is not None:
            return c, False, self.nearest(x, y, SPREAD_KM)[1]
        if self.owner[cell] != WATER:
            return "abroad"  # a land hex outside every outline, next to foreign land
        km, k = self.nearest(x, y, SEA_KM)
        if k < 0 or self.neighbour_km(lon, lat) <= km:
            return "sea_far"
        c = nearest_land(self.grid, self.owner, cell, x, y, -1, max_rings=4)
        return (c, True, k) if c >= 0 else "sea_far"


def place(item: dict, where: Where) -> tuple[int, bool, int] | str:
    """Where an item goes (E271): (hex, sea?, municipality index), or why it is left out. Gibraltar wins: an item
    located (P276) there or with any point there is Gibraltar's, wherever its other points fall."""
    if GIBRALTAR_QID in item.get("in", ()):
        return "gibraltar"
    points = item["points"]
    if not points:
        usable = [x for x in item["locations"] if x["point"] and not x["area"]]
        if not usable:
            return "area" if any(x["area"] for x in item["locations"]) else "no_coordinates"
        points = [x["point"] for x in usable]
    if spread_mean([tuple(p) for p in points], SPREAD_KM) is None:
        return "spread"
    found = [where.at(*p) for p in points]
    if "gibraltar" in found:
        return "gibraltar"
    return next((f for f in found if not isinstance(f, str)), found[0])


# --- when ------------------------------------------------------------------------------------------------------------

def best(values: list[dict]) -> list[dict]:
    """The values at the best rank (preferred, else normal)."""
    if not values:
        return []
    top = min(RANK.get(v["rank"], 2) for v in values)
    return [v for v in values if RANK.get(v["rank"], 2) == top]


def chosen(dates: dict) -> tuple[list[dict], list[dict]]:
    """(starts, ends) the event is dated by: P585's values at their best rank, as both; else P580's and P582's."""
    when = [v for v in best(dates.get("when", [])) if span(v)]
    if when:
        return when, when
    return [v for v in best(dates.get("start", [])) if span(v)], [v for v in best(dates.get("end", [])) if span(v)]


def years(dates: dict) -> tuple[int, int] | str:
    """[from, to] in astronomical years (E272), or 'no_date' / 'inconsistent'."""
    starts, ends = chosen(dates)
    starts, ends = starts or ends, ends or starts
    if not starts:
        return "no_date"
    first, last = min(span(v)[0] for v in starts), max(span(v)[1] for v in ends)
    if last < first or _before(ends, starts):
        return "inconsistent"
    return first, last


def _key(v: dict) -> tuple[int, int, int]:
    return v["year"], v["month"] or 0, v["day"] or 0


def _before(ends: list[dict], starts: list[dict]) -> bool:
    """An end to the day before a start to the day (the years alone can agree)."""
    days = [v for v in starts if v["precision"] >= 11], [v for v in ends if v["precision"] >= 11]
    return bool(days[0] and days[1]) and max(map(_key, days[1])) < min(map(_key, days[0]))


def first_day(dates: dict) -> tuple[int, int, int]:
    """(year, month, day) the event starts on, 0 for what the precision leaves out: the list's order within a year."""
    starts, ends = chosen(dates)
    return min(map(_key, starts or ends))


def approx(dates: dict) -> bool:
    """A decade or a century among the dates used: they count in full."""
    starts, ends = chosen(dates)
    return any(v["precision"] < 9 for v in starts + ends)


def _one(v: dict, lang: str, year: bool = True) -> str:
    """'16 de julio de 1212' / '16 July 1212', 'julio de 1212', '1212', '45 a. C.'; a decade or a century as the great
    people's date_text. `year=False` leaves the year out (the first half of a range in one year)."""
    if v["precision"] < 9:
        return date_text(v, lang)
    n, bc = historical(v["year"])
    tail = f"{n}{BC[lang == 'en'] if bc else ''}"
    if v["precision"] == 9:
        return tail
    month = (MONTHS if lang == "es" else EN_MONTHS)[v["month"] - 1]
    if lang == "es":
        head = f"{v['day']} de {month}" if v["precision"] >= 11 else month
        return f"{head} de {tail}" if year else head
    head = f"{v['day']} {month}" if v["precision"] >= 11 else month
    return f"{head} {tail}" if year else head


def _dash(a: str, b: str) -> str:
    """An en dash, spaced when the first part has words of its own («16 de julio – 3 de agosto», «julio–agosto»)."""
    return f"{a} – {b}" if " " in a else f"{a}–{b}"


def range_text(a: dict, b: dict, lang: str) -> str:
    """A date range with its shared parts once: «16–19 de julio de 1808», «16 de julio – 3 de agosto de 1808»,
    «134–133 a. C.», «1694–1727»."""
    if _one(a, lang) == _one(b, lang):
        return _one(a, lang)
    same_year = a["precision"] >= 9 and b["precision"] >= 9 and a["year"] == b["year"]
    if same_year and a["precision"] >= 10 and b["precision"] >= 10:
        if a["month"] == b["month"] and a["precision"] >= 11 and b["precision"] >= 11:
            return f"{a['day']}–{_one(b, lang)}"
        if a["precision"] == b["precision"]:
            return _dash(_one(a, lang, year=False), _one(b, lang))
    if same_year:
        return _one(a if a["precision"] <= b["precision"] else b, lang)
    ha, hb = historical(a["year"]), historical(b["year"])
    if a["precision"] == b["precision"] == 9 and ha[1] and hb[1]:
        return f"{ha[0]}–{hb[0]}{BC[lang == 'en']}"
    return _dash(_one(a, lang), _one(b, lang))


def date_label(dates: dict) -> Text:
    """The event's date as the list and the tooltip print it (E272): one date, a range, or several values of one rank
    ("718 o 722")."""
    starts, ends = chosen(dates)
    if dates.get("when") and starts is ends and len(starts) > 1:
        words = {"es": " o ", "en": " or "}
        return Text(**{lang: words[lang].join(dict.fromkeys(_one(v, lang) for v in starts)) for lang in ("es", "en")})
    starts, ends = starts or ends, ends or starts
    a, b = min(starts, key=_key), max(ends, key=_key)
    return Text(**{lang: range_text(a, b, lang) for lang in ("es", "en")})


def window(y: int, step: int) -> tuple[int, int]:
    """The decade (step 10) or century (100) holding astronomical year y, on historical numbering: span() of precision
    8 or 7."""
    return span({"year": y, "precision": 8 if step == 10 else 7})


def busiest_decade(intervals: list[tuple[int, int]]) -> int:
    """The first year of the decade window that holds most events (the earliest on a tie)."""
    lo, hi = min(a for a, _ in intervals), max(b for _, b in intervals)
    w, best_ = window(lo, 10), None
    while w[0] <= hi:
        n = sum(a <= w[1] and b >= w[0] for a, b in intervals)
        if best_ is None or n > best_[0]:
            best_ = (n, w[0])
        w = window(w[1] + 1, 10)
    return best_[1]


# --- texts -----------------------------------------------------------------------------------------------------------

def capital(s: str) -> str:
    """A label as the map shows it: its first letter capitalised («batalla de Bailén» → «Batalla de Bailén»)."""
    return s[:1].upper() + s[1:]


def name_of(es: str | None, en: str | None, fallback: str) -> Text | str:
    """Text when Wikidata has a label on both sides; the one label, the same in both languages, otherwise."""
    if es and en:
        return Text(es=capital(es), en=capital(en)) if capital(es) != capital(en) else capital(es)
    return capital(es or en or fallback)


def wiki_url(item: dict) -> Text | str:
    """The Wikipedia article in each language when Wikidata has that sitelink, else the Wikidata item."""
    def url(lang):
        title = item["wiki"].get(lang)
        return (f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}" if title
                else f"https://www.wikidata.org/wiki/{item['qid']}")
    es, en = url("es"), url("en")
    return es if es == en else Text(es=es, en=en)


def texts(n: int, deaths: int) -> tuple[Text, Text]:
    rules = tr(
        "Cuenta los elementos de Wikidata que son una batalla o un asedio (o una subclase de los dos), salvo las "
        "batallas mitológicas. Cada uno va al hexágono de sus coordenadas o, si no tiene, de las de su lugar (P276), "
        "cuando caen en un municipio de España (contornos del IGN, SIANE), en su costa fuera de los países vecinos "
        "(Natural Earth), o en el mar a 22,2 km o menos de la costa española (12 millas náuticas, la anchura del mar "
        "territorial, que aquí se usa como convención del mapa) y más cerca de ella que de otro país. Un elemento con "
        "puntos a más de 50 km entre sí queda fuera. La fecha es el momento (P585) o el inicio y el fin (P580, P582) "
        "del rango mejor; si hay dos valores del mismo rango salen los dos. Cada batalla cuenta en cada década o "
        "siglo que toca, y una fecha dada por década o por siglo cuenta entera. Cada fecha va en el calendario que le "
        "da Wikidata, casi siempre el juliano antes de 1582. El nombre es la etiqueta de Wikidata en español con la "
        "primera letra en mayúscula; si no la hay, la de otra lengua.",
        "Counts the Wikidata items that are a battle or a siege (or a subclass of either), leaving out mythological "
        "battles. Each goes to the hex of its coordinates or, without them, of its location's (P276), when they fall "
        "in a municipality of Spain (IGN outlines, SIANE), on its coast outside the neighbouring countries (Natural "
        "Earth), or at sea within 22.2 km of the Spanish coast (12 nautical miles, the breadth of the territorial sea, "
        "used here as a map convention) and nearer to it than to another country. An item with points more than 50 km "
        "apart is left out. The date is the point in time (P585) or the start and end (P580, P582) of the best rank; "
        "two values of the same rank are both shown. Each battle counts in every decade or century it touches, and a "
        "date given by decade or century counts in full. Each date is in the calendar model Wikidata gives it, mostly "
        "Julian before 1582. The name is the English Wikidata label with its first letter capitalised; without one, "
        "another language's.")
    note = tr(
        "Wikidata lo editan voluntarios: un mismo hecho puede tener dos elementos (el primer sitio de Gerona y la "
        "batalla de Gerona, ambos de 1808) y aquí no se fusionan. No se muestran bandos, vencedores ni bajas: solo "
        "{deaths} de los {n} elementos del mapa tienen número de muertos (P1120) en Wikidata.",
        "Wikidata is edited by volunteers: one event can have two items (the first siege of Girona and the battle of "
        "Girona, both in 1808), and they are not merged here. No sides, winners or casualties are shown: only {deaths} "
        "of the {n} items on the map have a number of deaths (P1120) in Wikidata.").format(deaths=deaths, n=n)
    return rules, note


# --- build -----------------------------------------------------------------------------------------------------------

def battles(items: list[dict], excluded: dict, where: Where) -> tuple[list[dict], dict, list[dict], int]:
    """(the battles on the map, the left-out counts by reason, the conflicts they are part of, how many of the battles
    have a number of deaths in Wikidata)."""
    left = {r: 0 for r in REASONS}
    placed = []
    for it in items:
        if it["qid"] in excluded:
            left["excluded"] += 1
            continue
        at = place(it, where)
        if isinstance(at, str):
            left[at] += 1
            continue
        when = years(it["dates"])
        if isinstance(when, str):
            left[when] += 1
            continue
        placed.append((it, at, when))
    parts = {}
    for it, _, _ in placed:
        for p in it["parts"]:
            parts.setdefault(p["qid"], p)
    order = sorted(parts, key=lambda q: int(q[1:]))
    conflicts = [{"qid": q, "name": name_of(parts[q]["es"], parts[q]["en"], q)} for q in order]
    conflict_index = {q: i for i, q in enumerate(order)}
    out = []
    for it, (cell, sea, k), when in sorted(placed, key=lambda x: (x[2][0], first_day(x[0]["dates"]), -x[0]["sitelinks"],
                                                                   int(x[0]["qid"][1:]))):
        muni = where.municipalities[k]["name"] if k >= 0 else None
        place_ = tr(f"frente a la costa de {muni}", f"off the coast of {muni}") if sea else muni
        b = {"qid": it["qid"], "name": name_of(it["label_es"], it["label_en"], it["qid"]), "kind": KIND_INDEX[it["kind"]],
             "cell": cell, "place": place_, "years": list(when), "date": date_label(it["dates"]),
             "parts": [conflict_index[p["qid"]] for p in it["parts"]], "wiki": wiki_url(it), "sitelinks": it["sitelinks"]}
        if sea:
            b["sea"] = True
        if approx(it["dates"]):
            b["approx"] = True
        if it["legendary"]:
            b["legendary"] = True
        out.append(b)
    return out, left, conflicts, sum(bool(it.get("deaths")) for it, _, _ in placed)


def per_hex(battles_: list[dict]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for b in battles_:
        counts[b["cell"]] = counts.get(b["cell"], 0) + 1
    return counts


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    where = Where(world, load_interim("siane")["municipalities"], load_interim("natural_earth_es")["countries"])
    out, left, conflicts, deaths = battles(src["items"], src["excluded"], where)
    print(f"    {len(out)} battles and sieges on the map of {src['candidates']} candidates; left out: {left}")
    print(f"    {sum(b.get('sea', False) for b in out)} at sea, {sum(b.get('legendary', False) for b in out)} legendary, "
          f"{len(conflicts)} conflicts, {deaths} with a number of deaths")
    intervals = [tuple(b["years"]) for b in out]
    first = busiest_decade(intervals)
    rules, note = texts(len(out), deaths)
    write_web(FILE, {
        "version": VERSION, "sources": [SOURCE], "vintage": vintage(payload["vintage"]), "retrieved": src["retrieved"],
        "kinds": [{"id": k, "name": name} for k, name in KINDS], "conflicts": conflicts, "battles": out,
        "domain": [1, max(per_hex(out).values())], "range": [min(a for a, _ in intervals), max(b for _, b in intervals)],
        "default": {"anio": first, "paso": 10}, "left_out": left, "rules": rules, "note": note,
    })


# --- check -----------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """Every battle on a Spanish land hex, each `years` two whole years in order, the counts and left_out adding up to
    the interim's candidates, Las Navas de Tolosa dated 16 July 1212 (Julian: the anchor of the calendar inversion) and
    Bailén on the hex of Bailén. NOTEs: the left-out counts, the legendary battles, the battles on the map dated to the
    day before 1582 in the Gregorian calendar model (the rules say «mostly Julian»), and EXCLUDE entries whose points no
    longer fall in Spain (Wikidata fixed them: the entry can go)."""
    web_dir = Path(web_dir)
    path = web_dir / FILE
    if not path.exists():
        world = web_dir / "world.json"
        is_es = world.exists() and json.loads(world.read_text()).get("country", {}).get("id") == "es"
        return [("NOTE", f"{FILE}: missing (the battles lens is off)")] if is_es else []
    doc = json.loads(path.read_text())
    world = json.loads((web_dir / "world.json").read_text())
    owner, county, counties = world["owner"], world["county"], world["counties"]
    bs, bad, out = doc["battles"], [], []
    if off := [b["qid"] for b in bs if not (0 <= b["cell"] < len(owner) and owner[b["cell"]] >= 0)]:
        bad.append(f"{len(off)} battles off Spanish land ({', '.join(off[:5])})")
    if odd := [b["qid"] for b in bs if not (isinstance(b["years"], list) and len(b["years"]) == 2
                                            and all(type(y) is int for y in b["years"]) and b["years"][0] <= b["years"][1])]:
        bad.append(f"{len(odd)} battles whose years are not two whole years in order ({', '.join(odd[:5])})")
    by = {b["qid"]: b for b in bs}
    q, text, span_ = NAVAS
    if q not in by or (by[q]["date"], by[q]["years"]) != (text, span_):
        bad.append(f"Las Navas de Tolosa ({q}) is not dated {text}: {by.get(q, {}).get('date')}")
    q, town = BAILEN
    if q not in by or counties[county[by[q]["cell"]]]["name"] != town:
        bad.append(f"Bailén ({q}) is not on the hex of {town}")
    try:
        src = load_interim(SOURCE)
    except FileNotFoundError:
        src = None
    left = doc["left_out"]
    if src is None:
        out.append(("NOTE", f"{FILE}: no {SOURCE} interim; the counts are not checked against its candidates"))
    else:
        if len(bs) + sum(left.values()) != src["candidates"]:
            bad.append(f"{len(bs)} battles and {sum(left.values())} left out do not add up to {src['candidates']} candidates")
        out += fixed_upstream(src)
        if gregorian := gregorian_days(src, {b["qid"] for b in bs}):
            out.append(("NOTE", f"{FILE}: {len(gregorian)} battles dated to the day before 1582 in the Gregorian calendar "
                                f"model ({', '.join(gregorian[:5])})"))
    out.append(("NOTE", f"{FILE}: left out " + ", ".join(f"{k} {v}" for k, v in left.items())))
    if legend := [b["name"] for b in bs if b.get("legendary")]:
        out.append(("NOTE", f"{FILE}: {len(legend)} legendary battles, flagged in the panel ({', '.join(legend[:5])})"))
    if bad:
        return out + [("FAIL", f"{FILE}: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}: {len(bs)} battles and sieges on land hexes, {doc['range'][0]} to {doc['range'][1]}, "
                           f"Las Navas de Tolosa on 16 July 1212 and Bailén in Bailén")]


def gregorian_days(src: dict, on_map: set[str]) -> list[str]:
    """The battles on the map with a date to the day before 1582 whose calendar model is Gregorian."""
    return [it["qid"] for it in src["items"] if it["qid"] in on_map
            and any(v["precision"] >= 11 and v["year"] < 1582 and v["calendar"] == "gregorian"
                    for vs in it["dates"].values() for v in vs)]


def fixed_upstream(src: dict) -> list[tuple[str, str]]:
    """A NOTE for each EXCLUDE entry whose Wikidata points no longer fall in Spain."""
    items = {it["qid"]: it for it in src["items"] if it["qid"] in EXCLUDE}
    if not items:
        return [("NOTE", f"{FILE}: {', '.join(EXCLUDE)} no longer candidates; the EXCLUDE entries can go")] if EXCLUDE else []
    world = load_interim("_world")
    where = Where(world, load_interim("siane")["municipalities"], load_interim("natural_earth_es")["countries"])
    return [("NOTE", f"{FILE}: {q} no longer falls in Spain in Wikidata; its EXCLUDE entry can go")
            for q, it in items.items() if isinstance(place(it, where), str)]
