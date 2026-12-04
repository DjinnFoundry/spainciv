"""Spain's watchtowers and the corsair raids on its coast, from Wikidata (CC0), for the lens «Torres de la costa» and
the Unciv mod's raid event (pipeline/build/spain_torres.py, pipeline/build/spain_unciv_raids.py; DECISIONS F216, F217).

* **towers.json**: every item in Spain (P17 Q29) of the class watchtower (Q947103) or any of its subclasses, with a
  point (P625), one row per combination of its OPTIONAL values: its class, whether it is a Bien de Interés Cultural
  (P1435 Q23712), each place it is in (P131) with its label and whether that place is a municipality of Spain
  (P31 in the tree of Q2074737), and its Spanish Wikipedia title; and, only for an item whose Spanish label carries
  wiki markup (MARKUP), its labels in the other languages of LANGUAGES. Fortified towers (Q81917) are another class and
  are not asked for (F217). A point of "unknown value" comes back as a blank node; `process` counts those items
  (`blank_points`) and keeps them with no point.
* **sacks.json**: every item of the classes saqueo (Q19841484) or incursión esclavista (Q7539194) located in Spain
  (its own P17, or that of its place P276 or of a place that place is in, P131), with its date (P585, or else its start
  P580), its point (P625), its place's point (P276 → P625), its participants (P710) and its English label. Which
  participants make it a corsair raid is the builder's rule.

Both are read through the keyless SPARQL endpoint (wikidata.WikidataQueries), cached like any download.
"""

from __future__ import annotations

import re

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .wikidata import LANGUAGES, WikidataQueries, label, point, qid, value

WATCHTOWER = "Q947103"
BIC = "Q23712"  # Bien de Interés Cultural (P1435)
MUNICIPALITY = "Q2074737"  # municipality of Spain (P31, or a subclass: municipality of Catalonia)
SACK, SLAVE_RAID = "Q19841484", "Q7539194"
TOWERS, SACKS = "towers.json", "sacks.json"
MARKUP = "''"  # wiki italics left in a label («Torre Nova Torre del Llatzaret)''»): the label is broken (F246)
OTHER_LANGUAGES = LANGUAGES.split(",")[1:]  # the fallback for a broken Spanish label, in LANGUAGES' order
TOWERS_QUERY = """SELECT ?s ?sLabel ?t ?coord ?bic ?muni ?muniLabel ?muniEs ?eswiki ?alt WHERE {
  ?s wdt:P31 ?t. ?t wdt:P279* wd:%s.
  ?s wdt:P17 wd:Q29; wdt:P625 ?coord.
  OPTIONAL { ?s wdt:P1435 ?bic. FILTER(?bic = wd:%s) }
  OPTIONAL { ?s wdt:P131 ?muni. BIND(EXISTS { ?muni wdt:P31/wdt:P279* wd:%s } AS ?muniEs) }
  OPTIONAL { ?a schema:about ?s; schema:isPartOf <https://es.wikipedia.org/>; schema:name ?eswiki. }
  OPTIONAL { ?s rdfs:label ?es. FILTER(LANG(?es) = "es" && CONTAINS(?es, "%s"))
             ?s rdfs:label ?alt. FILTER(LANG(?alt) IN (%s)) }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""" % (WATCHTOWER, BIC, MUNICIPALITY, MARKUP, ", ".join(f'"{lang}"' for lang in OTHER_LANGUAGES), LANGUAGES)
SACKS_QUERY = """SELECT ?s ?sLabel ?en ?t ?date ?start ?coord ?place ?pcoord ?who WHERE {
  VALUES ?t { wd:%s wd:%s }
  ?s wdt:P31 ?t.
  FILTER EXISTS { { ?s wdt:P17 wd:Q29. } UNION { ?s wdt:P276/wdt:P131*/wdt:P17 wd:Q29. } }
  OPTIONAL { ?s rdfs:label ?en. FILTER(LANG(?en) = "en") }
  OPTIONAL { ?s wdt:P585 ?date. }
  OPTIONAL { ?s wdt:P580 ?start. }
  OPTIONAL { ?s wdt:P625 ?coord. }
  OPTIONAL { ?s wdt:P276 ?place. OPTIONAL { ?place wdt:P625 ?pcoord. } }
  OPTIONAL { ?s wdt:P710 ?who. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""" % (SACK, SLAVE_RAID, LANGUAGES)
YEAR = re.compile(r"^(\d{4})-")


def year_of(v: str | None) -> int | None:
    """The year of a WDQS date («1550-06-04T00:00:00Z»); None for none or an unknown value."""
    m = YEAR.match(v or "")
    return int(m.group(1)) if m else None


def tower_name(es: str | None, alts: dict[str, str]) -> str | None:
    """The tower's label: the label service's, or, when it carries MARKUP, its label in the first of OTHER_LANGUAGES
    that has one, with a capital (Q18008382 «Torre del Moro II Torre d'En Pasqualet)''» → «Torre d'en Pasqualet»).
    With no other label, the markup and an unbalanced closing parenthesis go."""
    if es is None or MARKUP not in es:
        return es
    if alt := next((alts[lang] for lang in OTHER_LANGUAGES if lang in alts), None):
        return alt[:1].upper() + alt[1:]
    bare = es.replace(MARKUP, "").strip()
    return bare.replace(")", "").strip() if bare.count(")") > bare.count("(") else bare


def municipality(places: dict[str, tuple[str | None, bool]]) -> str | None:
    """The label of the place (P131) a tower is in, chosen the same way whatever order the rows come in: a municipality
    of Spain first, then the lowest QID."""
    ranked = sorted(places.items(), key=lambda kv: (not kv[1][1], int(kv[0][1:])))
    return next((name for _, (name, _) in ranked if name), None)


def fold_towers(rows: list[dict]) -> tuple[list[dict], int]:
    """(one tower per item, in QID order; how many items have only an "unknown value" point) from towers.json's rows."""
    items: dict[str, dict] = {}
    for b in rows:
        q = qid(b["s"]["value"])
        d = items.setdefault(q, {"qid": q, "label": None, "alts": {}, "points": set(), "bic": False, "places": {},
                                 "wiki": None})
        d["label"] = d["label"] or label(b)
        if "alt" in b:
            d["alts"][b["alt"]["xml:lang"]] = b["alt"]["value"]
        if p := point(value(b, "coord")):
            d["points"].add(p)
        d["bic"] |= "bic" in b
        if "muni" in b:
            d["places"][qid(b["muni"]["value"])] = (value(b, "muniLabel"), value(b, "muniEs") == "true")
        d["wiki"] = d["wiki"] or value(b, "eswiki")
    out = [{"qid": d["qid"], "name": tower_name(d["label"], d["alts"]), "points": sorted(d["points"]),
            "bic": d["bic"], "municipality": municipality(d["places"]), "wiki": d["wiki"]}
           for d in sorted(items.values(), key=lambda d: int(d["qid"][1:]))]
    return out, sum(not d["points"] for d in out)


def fold_sacks(rows: list[dict]) -> list[dict]:
    """One raid per item, in QID order: its name, its English label (None without one), year (P585, or else P580), its
    own points or else its places' (`points`), and its participants' QIDs."""
    items: dict[str, dict] = {}
    for b in rows:
        q = qid(b["s"]["value"])
        d = items.setdefault(q, {"qid": q, "name": None, "en": None, "years": set(), "own": set(), "places": set(),
                                 "participants": set()})
        d["name"] = d["name"] or label(b)
        d["en"] = d["en"] or value(b, "en")
        if (y := year_of(value(b, "date")) or year_of(value(b, "start"))) is not None:
            d["years"].add(y)
        if p := point(value(b, "coord")):
            d["own"].add(p)
        if p := point(value(b, "pcoord")):
            d["places"].add(p)
        if "who" in b:
            d["participants"].add(qid(b["who"]["value"]))
    return [{"qid": d["qid"], "name": d["name"], "en": d["en"], "year": min(d["years"]) if d["years"] else None,
             "points": sorted(d["own"] or d["places"]), "participants": sorted(d["participants"], key=lambda q: int(q[1:]))}
            for d in sorted(items.values(), key=lambda d: int(d["qid"][1:]))]


class WikidataTorres(WikidataQueries, Source):
    info = SourceInfo(
        id="wikidata_torres",
        title="Wikidata: watchtowers in Spain and the corsair raids on its coast",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage=f"https://www.wikidata.org/wiki/{WATCHTOWER}",
        license="CC0 1.0 (public domain dedication)",
        description="Every item in Spain of the class watchtower (Q947103) or a subclass, with its point (P625), "
        "whether it is one of the Bienes de Interés Cultural (P1435), its municipality and its Spanish Wikipedia article; and "
        "every sack (Q19841484) or slave raid (Q7539194) located in Spain, with its date, its point or its place's, "
        "and its participants (P710), from Wikidata's SPARQL service. Volunteer-edited: some coasts are better "
        "covered than others, and the raids are a sample, not a record.",
        used_for=["Coastal watchtowers lens", "Unciv mod: the raid event and the coastal watchtower"],
    )

    def fetch(self, force=False):
        self._query(TOWERS, TOWERS_QUERY, force)
        self._query(SACKS, SACKS_QUERY, force)

    def process(self):
        towers, blank = fold_towers(self._rows(TOWERS))
        retrieved = read_manifest(self.id)[TOWERS]["retrieved"][:10]
        return {"vintage": f"Wikidata, {retrieved}", "retrieved": retrieved, "_files": [TOWERS, SACKS],
                "towers": towers, "sacks": fold_sacks(self._rows(SACKS)), "blank_points": blank}
