"""Battles and sieges fought in today's Spain, from Wikidata (CC0): the map's timeline of military operations
(pipeline/build/spain_batallas.py, web/js/ext/batallas; DECISIONS F110-F111, E265-E267).

What counts (E265) is an item whose P31 is in the tree of battle (Q178561) or in that of siege (Q188055): siege is not
a subclass of battle (its superclasses are blockade, armed conflict and military operation), so both roots. The two
mythological classes of the battle tree (theomachy, grypomachy) are left out; legendary battle stays, flagged.

The candidates come from two kinds of query: the items with coordinates (P625) inside a box around Spain (the
peninsula, the Balearics, the Canaries, Ceuta and Melilla), filtered on the server with geof:longitude/latitude
(`wikibase:box` answered 502 when this was measured); and, for each root, the items without coordinates whose
country (P17) is Spain or whose location (P276) is in Spain, with the coordinates and types of their locations. Then,
in batches, two queries per batch so the rows do not multiply: the dates (P585 point in time, P580 start, P582 end,
with rank, precision and calendar model), and everything else (labels, P31, every P625, P361 "part of" with its
labels, the sitelink count, the es/en Wikipedia titles, whether there is a P1120 number of deaths), plus one for the
locations (P276) of every candidate, so that an item located in Gibraltar is known as such wherever its point falls.
The class trees of battle, siege and naval battle tell the kinds apart; those of river, strait and mountain range mark
a location whose point is a mouth or a centroid, as the great people's AREAS do for countries and regions. The answers are cached like any download (WikidataQueries), so a
build is reproducible from the cache.

Dates: WDQS gives day-precision Julian dates converted to the proleptic Gregorian calendar, keeping the Julian
calendar model ("the calendar model is the original value's calendar model even if timeValue was converted",
https://www.mediawiki.org/wiki/Wikibase/Indexing/RDF_Dump_Format, section Time). process() turns those back into the
Julian date Wikidata holds (Las Navas de Tolosa: 1212-07-23 in the answer, +1212-07-16 Julian in the item), with the
fixed-day arithmetic of Reingold and Dershowitz, Calendrical Calculations (Cambridge University Press). Year- and
month-precision values come back unconverted. Years are astronomical, as in the answer (0 = 1 BC).
"""

from __future__ import annotations

import re

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .personajes import AREAS, TREE, _items, batches, qid_number
from .wikidata import WikidataQueries, point, qid, value

BATTLE, SIEGE, NAVAL = "Q178561", "Q188055", "Q1261499"
ROOTS = (BATTLE, SIEGE)
CLASSES = (BATTLE, SIEGE, NAVAL)  # the trees fetched: what counts, and the kinds
LEGENDARY = "Q26913948"
MYTHOLOGICAL = {"Q12083320": "theomachy", "Q113303442": "grypomachy"}  # in the battle tree, not battles on a map
JULIAN, GREGORIAN = "Q1985786", "Q1985727"
SPAIN = "Q29"
GIBRALTAR = "Q1410"
# Locations whose P625 is no battlefield: a river's (its mouth, or a point on its course), a strait's or a mountain
# range's (a centroid), with every subclass. Besides the great people's AREAS (countries, regions).
AREA_CLASSES = {"Q4022": "river", "Q37901": "strait", "Q46831": "mountain range"}
# lon −18.5..4.6, lat 27.4..44.0: the peninsula, the Balearics, the Canaries, Ceuta and Melilla.
BOX = (-18.5, 27.4, 4.6, 44.0)
BATCH = 200  # items per pair of detail queries
# Items Wikidata has wrong in a way the rules cannot see, with why. check() says when an entry can go (its points no
# longer fall in Spain).
EXCLUDE = {
    "Q4438358": "Battle of the Muottental (1799): its P625 is near Seville (-5.936, 37.549); the battle was fought in "
                "the Muota valley, canton of Schwyz, Switzerland",
    "Q15622355": "Battle of Castulo (211 BC): its P625 is near Tarragona (1.230, 41.228), on Vallmoll; Castulo is at "
                 "Linares (Jaén), and its P276 is the Guadalquivir",
    "Q1458235": "Battle of the Upper Baetis (211 BC): its P625 is the mouth of the Guadalquivir (-6.35, 36.78), at "
                "Sanlúcar de Barrameda; the battle was fought on the upper Baetis",
    "Q2890569": "Bielsa pocket: dated 15 June 1939 (P585), after the war's end; the pocket held from April to June 1938",
    "Q61054185": "Siege of Almadén: dated October 1934 (P585) and part of the Spanish Civil War (P361), which began in "
                 "July 1936; 0 sitelinks to check it against",
}

COORDS = """SELECT DISTINCT ?s ?coord WHERE {
  hint:Query hint:optimizer "None".
  VALUES ?root { %s }
  ?t wdt:P279* ?root.
  ?s wdt:P31 ?t; wdt:P625 ?coord.
  FILTER(geof:longitude(?coord) >= %s && geof:longitude(?coord) <= %s && geof:latitude(?coord) >= %s
         && geof:latitude(?coord) <= %s)
}""" % (_items(ROOTS), BOX[0], BOX[2], BOX[1], BOX[3])
# One root at a time: items with no coordinates, in Spain by their country or a location's country; every location
# with its coordinates and types (an area's point is a centroid).
LOCATED = """SELECT DISTINCT ?s ?loc ?coord ?lt WHERE {
  hint:Query hint:optimizer "None".
  ?t wdt:P279* wd:%s.
  ?s wdt:P31 ?t.
  FILTER NOT EXISTS { ?s wdt:P625 ?any. }
  { ?s wdt:P17 wd:""" + SPAIN + """. } UNION { ?s wdt:P276 ?in. ?in wdt:P17 wd:""" + SPAIN + """. }
  OPTIONAL { ?s wdt:P276 ?loc. OPTIONAL { ?loc wdt:P625 ?coord. } OPTIONAL { ?loc wdt:P31 ?lt. } }
}"""
# A date property's statement, not deprecated, with its value's precision and calendar model (one OPTIONAL each, as
# the great people's DETAILS: a UNION here made the endpoint time out).
_DATE = """OPTIONAL {{ ?s p:{p} ?{k}s. ?{k}s wikibase:rank ?{k}r; psv:{p} [ wikibase:timeValue ?{k}; wikibase:timePrecision ?{k}p;
             wikibase:timeCalendarModel ?{k}c ]. FILTER(?{k}r != wikibase:DeprecatedRank) }}"""
DATE_PROPS = {"when": "P585", "start": "P580", "end": "P582"}
DATES = ("SELECT ?s " + " ".join(f"?{k} ?{k}p ?{k}c ?{k}r" for k in DATE_PROPS) + " WHERE {\n  VALUES ?s { %s }\n  "
         + "\n  ".join(_DATE.format(k=k, p=p) for k, p in DATE_PROPS.items()) + "\n}")
LABEL_LANGS = ("es", "mul", "ca", "gl", "eu", "en")
# Labels (one OPTIONAL per language: at most one row each), types, points and the conflicts the item is part of with
# their labels, sitelinks, the Wikipedia titles and whether a number of deaths is recorded.
ITEMS = ("SELECT ?s " + " ".join(f"?l_{x}" for x in LABEL_LANGS) + " ?t ?coord ?part ?part_es ?part_en ?sl ?eswiki ?enwiki "
         "?deaths WHERE {\n  VALUES ?s { %s }\n  ?s wikibase:sitelinks ?sl.\n  "
         + "\n  ".join(f'OPTIONAL {{ ?s rdfs:label ?l_{x}. FILTER(LANG(?l_{x}) = "{x}") }}' for x in LABEL_LANGS) + """
  OPTIONAL { ?s wdt:P31 ?t. }
  OPTIONAL { ?s wdt:P625 ?coord. }
  OPTIONAL { ?s wdt:P361 ?part. OPTIONAL { ?part rdfs:label ?part_es. FILTER(LANG(?part_es) = "es") }
             OPTIONAL { ?part rdfs:label ?part_en. FILTER(LANG(?part_en) = "en") } }
  OPTIONAL { ?esa schema:about ?s; schema:isPartOf <https://es.wikipedia.org/>; schema:name ?eswiki. }
  OPTIONAL { ?ena schema:about ?s; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?enwiki. }
  BIND(EXISTS { ?s wdt:P1120 ?d. } AS ?deaths)
}""")
SPANISH_SIDE, ENGLISH_SIDE = ("es", "mul", "ca", "gl", "eu"), ("en", "mul")  # label fallbacks of each language


# Every candidate's locations (P276): one row per location.
PLACES = """SELECT ?s ?loc WHERE {
  VALUES ?s { %s }
  ?s wdt:P276 ?loc.
}"""


def class_file(cls: str) -> str:
    return f"classes/{cls}.json"


def located_file(root: str) -> str:
    return f"located/{'battle' if root == BATTLE else 'siege'}.json"


# --- calendars (Reingold and Dershowitz, Calendrical Calculations, ch. 2-3; astronomical years, floor division) ------

def _gregorian_leap(y: int) -> bool:
    return y % 4 == 0 and y % 400 not in (100, 200, 300)


def fixed_from_gregorian(y: int, m: int, d: int) -> int:
    """The day number (R.D. 1 = 1 January AD 1, Gregorian) of a proleptic Gregorian date, year 0 = 1 BC."""
    return (365 * (y - 1) + (y - 1) // 4 - (y - 1) // 100 + (y - 1) // 400 + (367 * m - 362) // 12
            + (0 if m <= 2 else -1 if _gregorian_leap(y) else -2) + d)


JULIAN_EPOCH = fixed_from_gregorian(0, 12, 30)  # 1 January AD 1 (Julian) is 30 December 1 BC (Gregorian)


def fixed_from_julian(y: int, m: int, d: int) -> int:
    """The day number of a Julian date, astronomical year (0 = 1 BC, a leap year like every year divisible by 4)."""
    return (JULIAN_EPOCH - 1 + 365 * (y - 1) + (y - 1) // 4 + (367 * m - 362) // 12
            + (0 if m <= 2 else -1 if y % 4 == 0 else -2) + d)


def julian_from_fixed(n: int) -> tuple[int, int, int]:
    """(year, month, day) of a day number in the Julian calendar, astronomical year."""
    y = (4 * (n - JULIAN_EPOCH) + 1464) // 1461
    prior = n - fixed_from_julian(y, 1, 1)
    correction = 0 if n < fixed_from_julian(y, 3, 1) else 1 if y % 4 == 0 else 2
    m = (12 * (prior + correction) + 373) // 367
    return y, m, n - fixed_from_julian(y, m, 1) + 1


TIME = re.compile(r"^([+-]?)(\d+)-(\d\d)-(\d\d)T")


def parse_time(v: str, precision: int, calendar: str, rank: str) -> dict | None:
    """A WDQS timeValue as {year, month, day, precision, calendar, rank}: month and day only where the precision has
    them (10 month, 11 day). A day-precision value whose calendar model is Julian comes back from WDQS converted to the
    proleptic Gregorian calendar, and is turned back into the Julian date (E267). None for anything unreadable."""
    m = TIME.match(v or "")
    if not m:
        return None
    y = -int(m.group(2)) if m.group(1) == "-" else int(m.group(2))
    mo, d = int(m.group(3)), int(m.group(4))
    julian = calendar.rsplit("/", 1)[-1] == JULIAN
    if precision >= 11 and julian:
        y, mo, d = julian_from_fixed(fixed_from_gregorian(y, mo, d))
    return {"year": y, "month": mo if precision >= 10 else None, "day": d if precision >= 11 else None,
            "precision": precision, "calendar": "julian" if julian else "gregorian", "rank": rank.rsplit("#", 1)[-1]}


def kind_of(types: set[str], trees: dict[str, set[str]]) -> str | None:
    """'naval' (a P31 in the naval battle tree), else 'siege' (in the siege tree), else 'battle'; None when no P31 is in
    the battle or siege trees once the mythological classes are out."""
    valid = types & ((trees[BATTLE] | trees[SIEGE]) - set(MYTHOLOGICAL))
    if not valid:
        return None
    return "naval" if valid & trees[NAVAL] else "siege" if valid & trees[SIEGE] else "battle"


def first_label(labels: dict[str, str], order: tuple[str, ...]) -> str | None:
    return next((labels[x] for x in order if labels.get(x)), None)


class WikidataBatallas(WikidataQueries, Source):
    info = SourceInfo(
        id="wikidata_batallas",
        title="Wikidata: battles and sieges in Spain (places, dates, the wars they belong to)",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0 (public domain dedication)",
        description="Battles, naval battles and sieges (P31 in the trees of Q178561 and Q188055) with coordinates in or "
        "around Spain, or with Spain as their country or their location's country, with their dates (P585, P580, "
        "P582, with precision and calendar), their locations (P276), the conflicts they are part of (P361), labels, "
        "sitelinks and Wikipedia titles, from Wikidata's SPARQL service. Volunteer-edited: it follows what Wikipedia "
        "covers, and one event can have two items.",
        used_for=["Battles and sieges lens and timeline", "Daily game clue"],
    )

    def fetch(self, force=False):
        for cls in (*CLASSES, *AREA_CLASSES):
            self._query(class_file(cls), TREE % cls, force)
        self._query("coords.json", COORDS, force)
        for root in ROOTS:
            self._query(located_file(root), LOCATED % root, force)
        candidates = sorted(self._candidates(), key=qid_number)
        for rel, chunk in batches(candidates, "dates", BATCH).items():
            self._query(rel, DATES % _items(chunk), force)
        for rel, chunk in batches(candidates, "items", BATCH).items():
            self._query(rel, ITEMS % _items(chunk), force)
        for rel, chunk in batches(candidates, "places", BATCH).items():
            self._query(rel, PLACES % _items(chunk), force)

    def _tree(self, cls: str) -> set[str]:
        return {qid(b["x"]["value"]) for b in self._rows(class_file(cls))}

    def _trees(self) -> dict[str, set[str]]:
        return {cls: self._tree(cls) for cls in CLASSES}

    def _areas(self) -> set[str]:
        """The location types whose point is no battlefield: AREAS and the trees of AREA_CLASSES."""
        return set(AREAS).union(*(self._tree(cls) for cls in AREA_CLASSES))

    def _candidates(self, areas: set[str] = AREAS) -> dict[str, list[dict]]:
        """QID → its locations (empty for an item found by its own coordinates): every item of the box query and of
        the located queries. A location is an area when one of its types is in `areas`."""
        out: dict[str, dict[str, dict]] = {qid(b["s"]["value"]): {} for b in self._rows("coords.json")}
        for root in ROOTS:
            for b in self._rows(located_file(root)):
                locs = out.setdefault(qid(b["s"]["value"]), {})
                if "loc" not in b or "/entity/Q" not in b["loc"]["value"]:
                    continue
                q = qid(b["loc"]["value"])
                loc = locs.setdefault(q, {"qid": q, "point": None, "types": set()})
                loc["point"] = loc["point"] or point(value(b, "coord"))
                if "lt" in b:
                    loc["types"].add(qid(b["lt"]["value"]))
        return {q: [{"qid": x["qid"], "point": list(x["point"]) if x["point"] else None, "area": bool(x["types"] & areas)}
                    for x in sorted(locs.values(), key=lambda x: qid_number(x["qid"]))] for q, locs in out.items()}

    def process(self):
        trees = self._trees()
        candidates = self._candidates(self._areas())
        date_files = list(batches(list(candidates), "dates", BATCH))
        item_files = list(batches(list(candidates), "items", BATCH))
        place_files = list(batches(list(candidates), "places", BATCH))
        facts: dict[str, dict] = {q: {"labels": {}, "types": set(), "points": [], "parts": {}, "sitelinks": 0,
                                      "wiki": {"es": None, "en": None}, "deaths": False,
                                      "dates": {"when": [], "start": [], "end": []}, "in": set()} for q in candidates}
        for rel in item_files:
            for b in self._rows(rel):
                d = facts[qid(b["s"]["value"])]
                for x in LABEL_LANGS:
                    if f"l_{x}" in b:
                        d["labels"][x] = value(b, f"l_{x}")
                if "t" in b and "/entity/Q" in b["t"]["value"]:
                    d["types"].add(qid(b["t"]["value"]))
                if (p := point(value(b, "coord"))) and list(p) not in d["points"]:
                    d["points"].append(list(p))
                if "part" in b and "/entity/Q" in b["part"]["value"]:
                    q = qid(b["part"]["value"])
                    part = d["parts"].setdefault(q, {"qid": q, "es": None, "en": None})
                    part["es"], part["en"] = part["es"] or value(b, "part_es"), part["en"] or value(b, "part_en")
                d["sitelinks"] = int(value(b, "sl"))
                d["deaths"] |= value(b, "deaths") == "true"
                for lang in ("es", "en"):
                    d["wiki"][lang] = d["wiki"][lang] or value(b, f"{lang}wiki")
        for rel in place_files:
            for b in self._rows(rel):
                if "/entity/Q" in b["loc"]["value"]:
                    facts[qid(b["s"]["value"])]["in"].add(qid(b["loc"]["value"]))
        for rel in date_files:
            for b in self._rows(rel):
                dates = facts[qid(b["s"]["value"])]["dates"]
                for k in DATE_PROPS:
                    if k in b:
                        t = parse_time(value(b, k), int(value(b, f"{k}p")), value(b, f"{k}c"), value(b, f"{k}r"))
                        if t and t not in dates[k]:
                            dates[k].append(t)
        items, excluded = [], {}
        for q in sorted(candidates, key=qid_number):
            d = facts[q]
            kind = kind_of(d["types"], trees)
            if q in EXCLUDE:
                excluded[q] = EXCLUDE[q]
            elif kind is None:
                names = sorted(MYTHOLOGICAL[t] for t in d["types"] if t in MYTHOLOGICAL)
                excluded[q] = f"mythological class ({', '.join(names)})" if names else "no class of the battle or siege trees"
            items.append({
                "qid": q, "label_es": first_label(d["labels"], SPANISH_SIDE), "label_en": first_label(d["labels"], ENGLISH_SIDE),
                "kind": kind, "legendary": LEGENDARY in d["types"], "points": d["points"], "locations": candidates[q],
                "in": sorted(d["in"], key=qid_number),
                "dates": {k: sorted(v, key=lambda t: (t["year"], t["month"] or 0, t["day"] or 0)) for k, v in d["dates"].items()},
                "parts": sorted(d["parts"].values(), key=lambda p: qid_number(p["qid"])), "sitelinks": d["sitelinks"],
                "wiki": d["wiki"], "deaths": d["deaths"],
            })
        retrieved = read_manifest(self.id)["coords.json"]["retrieved"][:10]
        files = ([class_file(c) for c in (*CLASSES, *AREA_CLASSES)] + ["coords.json"] + [located_file(r) for r in ROOTS]
                 + date_files + item_files + place_files)
        return {
            "vintage": f"Wikidata, {retrieved}",
            "retrieved": retrieved,
            "_files": files,
            "candidates": len(items),
            "excluded": excluded,
            "items": items,
        }
