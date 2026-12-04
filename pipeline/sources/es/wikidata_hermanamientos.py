"""The twinnings of Spanish municipalities, from Wikidata (CC0): the lens «Hermanados» (DECISIONS E680, E681, F290).

Wikidata's property P190 ("twinned administrative body") links two places that have a twinning, a friendship pact or
a cooperation agreement, official or not: the property's own description says so, and the panel's footer repeats it.
A Spanish municipality is any item with an INE code (P772) of five digits; an item with eleven (a village inside a
municipality, an «entidad singular») counts for the municipality of its first five and keeps its own name; a code of
two (a province) is left out and counted.

Three steps, each answer cached under a name made from its query (as wikidata_recetas):

* ``out``: every P190 statement on an item with an INE code, with its rank, start (P580) and end (P582).
* ``in``: every P190 statement on any item that names an item with an INE code: the pacts recorded only on the
  partner's side (a French town naming a Spanish one).
* ``places`` and ``countries``, in chunks of CHUNK partners: their Spanish, English and multilingual labels, position
  (P625) and INE code, and their country statements (P17) with rank, end and the country's labels.

`process()` keeps the rules about what a statement says (deprecated ones and those whose pact has ended are left out;
E680) and the country of each partner (E681); which municipality's hex a twinning goes to and how the counts are made
is pipeline/build/spain_hermanados.py's.
"""

from __future__ import annotations

import datetime as dt
import re

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .wikidata import WikidataQueries, point, qid, value
from .wikidata_recetas import chunks, items, rel_path, sort_qids

DEPRECATED = "http://wikiba.se/ontology#DeprecatedRank"
PREFERRED = "http://wikiba.se/ontology#PreferredRank"
LABELS = ("es", "en", "mul")
_LABELS = """
  OPTIONAL { ?%(v)s rdfs:label ?es. FILTER(LANG(?es) = "es") }
  OPTIONAL { ?%(v)s rdfs:label ?en. FILTER(LANG(?en) = "en") }
  OPTIONAL { ?%(v)s rdfs:label ?mul. FILTER(LANG(?mul) = "mul") }"""
# ?m is always the item with the INE code, ?p the other end; the rank, start and end are those of the statement.
OUT = """SELECT ?m ?ine ?p ?rank ?start ?end ?es ?en ?mul WHERE {
  ?m wdt:P772 ?ine; p:P190 ?st. ?st ps:P190 ?p; wikibase:rank ?rank.
  OPTIONAL { ?st pq:P580 ?start. }
  OPTIONAL { ?st pq:P582 ?end. }""" + _LABELS % {"v": "m"} + "\n}"
IN = """SELECT ?m ?ine ?p ?rank ?start ?end ?es ?en ?mul WHERE {
  ?p p:P190 ?st. ?st ps:P190 ?m; wikibase:rank ?rank. ?m wdt:P772 ?ine.
  OPTIONAL { ?st pq:P580 ?start. }
  OPTIONAL { ?st pq:P582 ?end. }""" + _LABELS % {"v": "m"} + "\n}"
PLACES = """SELECT ?s ?es ?en ?mul ?coord ?ine WHERE {
  VALUES ?s { %s }""" + _LABELS % {"v": "s"} + """
  OPTIONAL { ?s wdt:P625 ?coord. }
  OPTIONAL { ?s wdt:P772 ?ine. }
}"""
COUNTRIES = """SELECT ?s ?c ?rank ?end ?es ?en ?mul WHERE {
  VALUES ?s { %s }
  ?s p:P17 ?st. ?st ps:P17 ?c; wikibase:rank ?rank.
  OPTIONAL { ?st pq:P582 ?end. }""" + _LABELS % {"v": "c"} + "\n}"
STEPS = ("out", "in", "places", "countries")


def labels(b: dict) -> dict:
    return {lang: value(b, lang) for lang in LABELS}


def named(lab: dict) -> dict | None:
    """{es, en} from a row's labels: Spanish falls back to the multilingual label and then English, English to the
    multilingual and then Spanish; None when the item has none of the three."""
    es = lab.get("es") or lab.get("mul") or lab.get("en")
    en = lab.get("en") or lab.get("mul") or lab.get("es")
    return {"es": es, "en": en} if es else None


def year(date: str | None) -> int | None:
    """The year of a Wikidata time ("1987-01-01T00:00:00Z" → 1987; a negative or unparsable one → None)."""
    m = re.match(r"(\d{4})-", date or "")
    return int(m.group(1)) if m else None


def ended(date: str | None, today: str) -> bool:
    """Whether an end date (P582) lies before `today` (ISO day). An end in the future still holds."""
    return bool(date) and date[:10] < today


def statements(rows: list[dict], side: str) -> list[dict]:
    """The P190 statements of an answer: {m, ine, partner, deprecated, start, end, label}."""
    out = []
    for b in rows:
        out.append({"m": qid(b["m"]["value"]), "ine": value(b, "ine"), "partner": qid(b["p"]["value"]),
                    "deprecated": value(b, "rank") == DEPRECATED, "start": value(b, "start"),
                    "end": value(b, "end"), "label": named(labels(b)), "from": side})
    return out


def pairs(stmts: list[dict], today: str) -> tuple[list[dict], dict]:
    """The twinnings of the statements (E680): one per (municipality, partner), with the earliest start year of its
    statements; a pair any of whose statements ended before `today` is left out (the pact ended, whichever side
    recorded it), and deprecated statements are not counted at all. Codes of 11 digits go to their municipality (the
    first five) and keep the locality's item and name; codes of other lengths are left out. Returns (links, counts)."""
    groups: dict[tuple[str, str], list[dict]] = {}
    counts = {"statements": len(stmts), "deprecated": 0, "ended": 0, "provinces": 0, "other_codes": 0}
    for s in stmts:
        ine = s["ine"] or ""
        if s["deprecated"]:
            counts["deprecated"] += 1
            continue
        if not re.fullmatch(r"\d{5}|\d{11}", ine):
            counts["provinces" if re.fullmatch(r"\d{2}", ine) else "other_codes"] += 1
            continue
        groups.setdefault((ine[:5], s["partner"]), []).append(s)
    links = []
    for (ine, partner), group in sorted(groups.items()):
        if any(ended(s["end"], today) for s in group):
            counts["ended"] += 1
            continue
        local = next((s for s in sorted(group, key=lambda s: (s["from"] != "out", s["m"])) if len(s["ine"]) == 11), None)
        whole = any(len(s["ine"]) == 5 for s in group)  # the municipality's own item records it: no locality to name
        starts = [y for y in (year(s["start"]) for s in group) if y]
        links.append({
            "ine": ine, "partner": partner, "start": min(starts) if starts else None,
            "local": None if whole or not local else local["m"],
            "local_name": None if whole or not local else (local["label"] or {}).get("es"),
            "from": sorted({s["from"] for s in group}),
        })
    return links, counts


def countries_of(rows: list[dict], today: str) -> tuple[dict[str, list[str]], dict[str, dict]]:
    """Each place's current countries (E681): its P17 statements that are not deprecated and have not ended; when any
    of those is preferred, only the preferred ones. Several left: the place keeps them all (a disputed or shared one).
    Returns ({place: [country QIDs]}, {country: {es, en}})."""
    stmts: dict[str, list[tuple[str, bool]]] = {}
    names: dict[str, dict] = {}
    for b in rows:
        if value(b, "rank") == DEPRECATED or ended(value(b, "end"), today):
            continue
        s, c = qid(b["s"]["value"]), qid(b["c"]["value"])
        if (c, value(b, "rank") == PREFERRED) not in stmts.setdefault(s, []):
            stmts[s].append((c, value(b, "rank") == PREFERRED))
        if (n := named(labels(b))) and c not in names:
            names[c] = n
    out = {}
    for s, cs in stmts.items():
        best = [c for c, pref in cs if pref] or [c for c, _ in cs]
        out[s] = sort_qids(best)
    return out, names


def places_of(rows: list[dict]) -> dict[str, dict]:
    """{place: {es, en, coord, ine}}: the first position and the five-digit INE code over the eleven-digit one."""
    out: dict[str, dict] = {}
    for b in rows:
        s = qid(b["s"]["value"])
        p = out.setdefault(s, {"name": named(labels(b)), "coord": None, "ine": None})
        p["coord"] = p["coord"] or point(value(b, "coord"))
        ine = value(b, "ine")
        if ine and (p["ine"] is None or len(ine) == 5 and len(p["ine"]) != 5):
            p["ine"] = ine
    return {s: {"es": (p["name"] or {}).get("es"), "en": (p["name"] or {}).get("en"), "coord": p["coord"],
                "ine": p["ine"]} for s, p in sorted(out.items(), key=lambda kv: int(kv[0][1:]))}


def gather(ask, today: str) -> dict:
    """Every query in order (ask(step, sparql) → rows) and the interim's body."""
    stmts = statements(ask("out", OUT), "out") + statements(ask("in", IN), "in")
    links, counts = pairs(stmts, today)
    partners = sort_qids(s["partner"] for s in stmts)  # all of them, so the queries do not depend on the day
    place_rows, country_rows = [], []
    for part in chunks(partners):
        place_rows += ask("places", PLACES % items(part))
    for part in chunks(partners):
        country_rows += ask("countries", COUNTRIES % items(part))
    places = places_of(place_rows)
    where, countries = countries_of(country_rows, today)
    for s, p in places.items():
        p["countries"] = where.get(s, [])
    return {"links": links, "places": places, "countries": dict(sorted(countries.items(), key=lambda kv: int(kv[0][1:]))),
            "counts": counts}


class WikidataHermanamientos(WikidataQueries, Source):
    info = SourceInfo(
        id="wikidata_hermanamientos",
        title="Wikidata: twinnings of Spanish municipalities (P190)",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/wiki/Property:P190",
        license="CC0 1.0 (public domain dedication)",
        description="Every twinning (P190 \"twinned administrative body\") recorded on a Spanish municipality's item "
        "(INE code, P772) or on the partner's item, with its start and end dates (P580, P582), and each partner's "
        "names, position (P625) and country (P17). Wikidata's P190 mixes official twinnings with friendship and "
        "cooperation pacts, and volunteers have recorded them for only some municipalities.",
        used_for=["Twinned towns lens"],
    )

    def fetch(self, force=False):
        def ask(step, sparql):
            rel = rel_path(step, sparql)
            self._query(rel, sparql, force)
            return self._rows(rel)
        gather(ask, self._today())

    def _today(self) -> str:
        """The day of the cached `out` answer: the date the twinnings are as of, and the one end dates are read
        against. A fresh fetch has none yet: today."""
        entry = read_manifest(self.id).get(rel_path("out", OUT))
        return entry["retrieved"][:10] if entry else dt.date.today().isoformat()

    def process(self):
        files: list[str] = []

        def ask(step, sparql):
            rel = rel_path(step, sparql)
            if not (self.raw_dir / rel).exists():
                raise RuntimeError(f"{self.id}: {rel} is not cached; run fetch {self.id} --country es")
            files.append(rel)
            return self._rows(rel)
        today = self._today()
        return {"vintage": f"Wikidata, {today}", "_files": files, **gather(ask, today)}
