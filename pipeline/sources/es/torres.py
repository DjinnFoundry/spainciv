"""Spain's watchtowers and the corsair raids on its coast, from Wikidata (CC0), for the lens «Torres de la costa» and
the Unciv mod's raid event (pipeline/build/spain_torres.py, pipeline/build/spain_unciv_raids.py; DECISIONS F216, F217).

* **towers.json**: every item in Spain (P17 Q29) of the class watchtower (Q947103) or any of its subclasses, with a
  point (P625), one row per combination of its OPTIONAL values: its class, whether it is a Bien de Interés Cultural
  (P1435 Q23712), its municipality (P131) and its Spanish Wikipedia title. Fortified towers (Q81917) are another class
  and are not asked for (F217). A point of "unknown value" comes back as a blank node; `process` counts those items
  (`blank_points`) and keeps them with no point.
* **sacks.json**: every item of the classes saqueo (Q19841484) or incursión esclavista (Q7539194) located in Spain
  (its own P17, or that of its place P276 or of a place that place is in, P131), with its date (P585, or else its start
  P580), its point (P625), its place's point (P276 → P625) and its participants (P710). Which participants make it a
  corsair raid is the builder's rule.

Both are read through the keyless SPARQL endpoint (wikidata.WikidataQueries), cached like any download.
"""

from __future__ import annotations

import re

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .wikidata import LANGUAGES, WikidataQueries, label, point, qid, value

WATCHTOWER = "Q947103"
BIC = "Q23712"  # Bien de Interés Cultural (P1435)
SACK, SLAVE_RAID = "Q19841484", "Q7539194"
TOWERS, SACKS = "towers.json", "sacks.json"
TOWERS_QUERY = """SELECT ?s ?sLabel ?t ?coord ?bic ?muniLabel ?eswiki WHERE {
  ?s wdt:P31 ?t. ?t wdt:P279* wd:%s.
  ?s wdt:P17 wd:Q29; wdt:P625 ?coord.
  OPTIONAL { ?s wdt:P1435 ?bic. FILTER(?bic = wd:%s) }
  OPTIONAL { ?s wdt:P131 ?muni. }
  OPTIONAL { ?a schema:about ?s; schema:isPartOf <https://es.wikipedia.org/>; schema:name ?eswiki. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""" % (WATCHTOWER, BIC, LANGUAGES)
SACKS_QUERY = """SELECT ?s ?sLabel ?t ?date ?start ?coord ?place ?pcoord ?who WHERE {
  VALUES ?t { wd:%s wd:%s }
  ?s wdt:P31 ?t.
  FILTER EXISTS { { ?s wdt:P17 wd:Q29. } UNION { ?s wdt:P276/wdt:P131*/wdt:P17 wd:Q29. } }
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


def fold_towers(rows: list[dict]) -> tuple[list[dict], int]:
    """(one tower per item, in QID order; how many items have only an "unknown value" point) from towers.json's rows."""
    items: dict[str, dict] = {}
    for b in rows:
        q = qid(b["s"]["value"])
        d = items.setdefault(q, {"qid": q, "name": None, "points": set(), "bic": False, "municipality": None,
                                 "wiki": None})
        d["name"] = d["name"] or label(b)
        if p := point(value(b, "coord")):
            d["points"].add(p)
        d["bic"] |= "bic" in b
        d["municipality"] = d["municipality"] or value(b, "muniLabel")
        d["wiki"] = d["wiki"] or value(b, "eswiki")
    out = [{**d, "points": sorted(d["points"])} for d in sorted(items.values(), key=lambda d: int(d["qid"][1:]))]
    return out, sum(not d["points"] for d in out)


def fold_sacks(rows: list[dict]) -> list[dict]:
    """One raid per item, in QID order: its name, year (P585, or else P580), its own points or else its places'
    (`points`), and its participants' QIDs."""
    items: dict[str, dict] = {}
    for b in rows:
        q = qid(b["s"]["value"])
        d = items.setdefault(q, {"qid": q, "name": None, "years": set(), "own": set(), "places": set(),
                                 "participants": set()})
        d["name"] = d["name"] or label(b)
        if (y := year_of(value(b, "date")) or year_of(value(b, "start"))) is not None:
            d["years"].add(y)
        if p := point(value(b, "coord")):
            d["own"].add(p)
        if p := point(value(b, "pcoord")):
            d["places"].add(p)
        if "who" in b:
            d["participants"].add(qid(b["who"]["value"]))
    return [{"qid": d["qid"], "name": d["name"], "year": min(d["years"]) if d["years"] else None,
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
