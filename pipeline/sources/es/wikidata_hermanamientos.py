"""The twinnings of Spanish municipalities, from Wikidata (CC0): the lens «Hermanados» (DECISIONS E680, E681, F290).

Wikidata's property P190 ("twinned administrative body") links two places that have a twinning, a friendship pact or
a cooperation agreement, official or not: the property's own description says so, and the panel's footer repeats it.
A Spanish municipality is any item with an INE code (P772) of five digits; an item with eleven (a village inside a
municipality, an «entidad singular») counts for the municipality of its first five and keeps its own name; a code of
two (a province) is left out and counted.

Seven steps, each answer cached under a name made from its query (as wikidata_recetas); the values of each one come
from the answers before it, so a cached run asks nothing:

* ``out``: every P190 statement on an item with an INE code, with its rank, start (P580) and end (P582).
* ``in``: every P190 statement on any item that names an item with an INE code: the pacts recorded only on the
  partner's side (a French town naming a Spanish one).
* ``places`` and ``countries``, in chunks of wikidata_recetas.CHUNK partners: their Spanish, English and multilingual
  labels, position (P625) and INE code, and their country statements (P17) with rank, end and the country's labels.
* ``kinds``: whether each partner in Spain without an INE code is a settlement (Q486972) or an INE population entity
  (Q8776398), the only ones spain_hermanados places by their point (a province or an island never).
* ``parts``: for the partners abroad of one municipality whose names hold one another in the same countries (Kolding
  and Kolding, Perpiñán and its agglomeration), the items each lies in (P131, up to three steps) or holds (P150).
* ``regions``: for two partners of one municipality left with the same name (Kansas City and Kansas City), the
  first-level division each lies in, to tell them apart.

`process()` keeps the rules about what a statement says (deprecated ones and those whose pact has ended are left out;
E680), merges a partner with another of the same municipality that holds it or lies in it (one pact recorded on a city
and on its municipality; E680) and the country of each partner (E681); which municipality's hex a twinning goes to and
how the counts are made is pipeline/build/spain_hermanados.py's.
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
# Partners in Spain without an INE code: a settlement or an INE population entity (a Galician parish), or not.
KINDS = """SELECT ?s ?ok WHERE {
  VALUES ?s { %s }
  BIND(EXISTS { ?s wdt:P31/wdt:P279* wd:Q486972. } || EXISTS { ?s wdt:P31/wdt:P279* wd:Q8776398. } AS ?ok)
}"""
# ?s lies in ?o: P131 up to three steps (a city, its municipality, its state), or P150 read backwards.
PARTS = """SELECT ?s ?o WHERE {
  { VALUES ?s { %(v)s } ?s wdt:P131 ?o. } UNION { VALUES ?s { %(v)s } ?s wdt:P131/wdt:P131 ?o. }
  UNION { VALUES ?s { %(v)s } ?s wdt:P131/wdt:P131/wdt:P131 ?o. } UNION { VALUES ?o { %(v)s } ?o wdt:P150 ?s. }
}"""
# The first-level division (state, region) a place lies in.
REGIONS = """SELECT DISTINCT ?s ?r ?es ?en ?mul WHERE {
  VALUES ?s { %s }
  ?s wdt:P131+ ?r. ?r wdt:P31/wdt:P279* wd:Q10864048.""" + _LABELS % {"v": "r"} + "\n}"
STEPS = ("out", "in", "places", "countries", "kinds", "parts", "regions")
SPAIN = "Q29"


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


def current(group: list[dict], today: str) -> bool:
    """Whether a pair's pact holds (E680): no statement has ended before `today`, or one is newer than every end (its
    own end still ahead, or no end and a start after the latest end: the pact signed again). An open statement with
    no start beside an ended one is read as the same pact, recorded without its end."""
    ends = [s["end"][:10] for s in group if ended(s["end"], today)]
    if not ends:
        return True
    last = max(ends)
    return any(s["end"] and s["end"][:10] >= today or not s["end"] and s["start"] and s["start"][:10] > last
               for s in group)


def pairs(stmts: list[dict], today: str) -> tuple[list[dict], dict]:
    """The twinnings of the statements (E680): one per (municipality, partner), with the earliest start year of its
    statements; a pair whose pact no longer holds (current()) is left out, whichever side recorded the end, and
    deprecated statements are not counted at all. Codes of 11 digits go to their municipality (the first five) and
    keep the locality's item and name; codes of other lengths are left out. Returns (links, counts): `rows` are the
    rows of the two answers (a pact between two Spanish municipalities comes back in both, and an item with two INE
    codes once per code), the next three counts are rows too, and `ended_pairs` counts pairs."""
    groups: dict[tuple[str, str], list[dict]] = {}
    counts = {"rows": len(stmts), "deprecated": 0, "provinces": 0, "other_codes": 0, "ended_pairs": 0}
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
        if not current(group, today):
            counts["ended_pairs"] += 1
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


def abroad(p: dict) -> bool:
    """A partner that is not a Spanish place: no municipality or village code and no Spain among its countries."""
    return not (p.get("ine") and len(p["ine"]) in (5, 11)) and SPAIN not in p.get("countries", [])


def by_town(links: list[dict], places: dict[str, dict]) -> dict[tuple, list[str]]:
    """The partners abroad with a name, by municipality and group of countries: {(ine, countries): [QID]}."""
    out: dict[tuple, list[str]] = {}
    for link in links:
        p = places.get(link["partner"]) or {}
        if p.get("es") and abroad(p):
            out.setdefault((link["ine"], tuple(p.get("countries", []))), []).append(link["partner"])
    return out


def overlapping(links: list[dict], places: dict[str, dict]) -> list[tuple[str, str]]:
    """Pairs of partners abroad of one municipality, in the same countries, whose Spanish names hold one another
    (Kolding and Kolding; Perpiñán and «Comunidad de aglomeración de Perpiñán Mediterráneo»): the only ones the
    `parts` step asks about."""
    out = set()
    for qs in by_town(links, places).values():
        for i, a in enumerate(qs):
            for b in qs[i + 1:]:
                na, nb = places[a]["es"].casefold(), places[b]["es"].casefold()
                if na in nb or nb in na:
                    out.add(tuple(sort_qids((a, b))))
    return sorted(out, key=lambda ab: (int(ab[0][1:]), int(ab[1][1:])))


def inside_of(rows: list[dict]) -> dict[str, set[str]]:
    """{place: the places it lies in} from the `parts` answer."""
    out: dict[str, set[str]] = {}
    for b in rows:
        out.setdefault(qid(b["s"]["value"]), set()).add(qid(b["o"]["value"]))
    return out


def merge(links: list[dict], places: dict[str, dict], inside: dict[str, set[str]]) -> tuple[list[dict], list[list[str]]]:
    """One pact recorded on two items, a place and one it lies in (Kolding the city and Kolding the municipality,
    Perpiñán and its agglomeration), is one twinning (E680): among the overlapping() partners of a municipality, those
    linked by `inside` become one link, on the item that lies in the others (the city, with the city's point), with
    the earliest start. Returns (links, the merged groups as [kept, merged…])."""
    linked = {ab for ab in overlapping(links, places) if ab[1] in inside.get(ab[0], ()) or ab[0] in inside.get(ab[1], ())}
    by_key = {(link["ine"], link["partner"]): link for link in links}
    groups = []
    for (ine, _), qs in sorted(by_town(links, places).items()):
        parent = {q: q for q in qs}

        def root(q):
            while parent[q] != q:
                q = parent[q]
            return q
        for a in qs:
            for b in qs:
                if tuple(sort_qids((a, b))) in linked and a != b:
                    parent[root(a)] = root(b)
        sets: dict[str, list[str]] = {}
        for q in qs:
            sets.setdefault(root(q), []).append(q)
        for members in sets.values():
            if len(members) < 2:
                continue
            # The innermost: the one that lies in the most of the others, then the oldest item.
            others = set(members)  # list.sort empties the list while it runs
            members.sort(key=lambda q: (-len(inside.get(q, set()) & others), int(q[1:])))
            keep, rest = members[0], members[1:]
            group = [by_key[(ine, q)] for q in members]
            starts = [x["start"] for x in group if x["start"]]
            kept = by_key[(ine, keep)]
            kept["start"] = min(starts) if starts else None
            kept["from"] = sorted({f for x in group for f in x["from"]})
            if any(x["local"] is None for x in group):
                kept["local"] = kept["local_name"] = None
            for q in rest:
                del by_key[(ine, q)]
            groups.append([ine, keep, *rest])
    return [link for link in links if (link["ine"], link["partner"]) in by_key], groups


def namesakes(links: list[dict], places: dict[str, dict]) -> list[str]:
    """Partners abroad of one municipality, in the same countries, left with the same Spanish name (Sevilla's two
    Kansas Cities): the `regions` step tells them apart."""
    out = set()
    for qs in by_town(links, places).values():
        names: dict[str, list[str]] = {}
        for q in qs:
            names.setdefault(places[q]["es"].casefold(), []).append(q)
        out.update(q for same in names.values() if len(same) > 1 for q in same)
    return sort_qids(out)


def regions_of(rows: list[dict]) -> dict[str, dict]:
    """{place: {es, en}} of its first-level division, for a place in exactly one."""
    seen: dict[str, dict[str, dict]] = {}
    for b in rows:
        if (n := named(labels(b))):
            seen.setdefault(qid(b["s"]["value"]), {})[qid(b["r"]["value"])] = n
    return {s: next(iter(rs.values())) for s, rs in seen.items() if len(rs) == 1}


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
    spanish = sort_qids(s for s, p in places.items() if SPAIN in p["countries"] and not p["ine"])
    for part in chunks(spanish):
        for b in ask("kinds", KINDS % items(part)):
            places[qid(b["s"]["value"])]["settled"] = value(b, "ok") == "true"
    parts = sort_qids(q for ab in overlapping(links, places) for q in ab)
    inside = inside_of([b for part in chunks(parts) for b in ask("parts", PARTS % {"v": items(part)})])
    links, merged = merge(links, places, inside)
    counts["merged"] = sum(len(g) - 2 for g in merged)
    same = namesakes(links, places)
    regions = regions_of([b for part in chunks(same) for b in ask("regions", REGIONS % items(part))])
    for s, r in regions.items():
        places[s]["region"] = r
    return {"links": links, "places": places, "countries": dict(sorted(countries.items(), key=lambda kv: int(kv[0][1:]))),
            "merged": merged, "counts": counts}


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
