"""The Spanish monuments the Unciv mod lets a city build as World Wonders, from Wikidata (CC0): their names and other
names in Spanish and English, their date of inception (P571, with its precision) and their coordinates (P625).

One SPARQL query over the items in QIDS (pipeline/build/spain_unciv_wonders.py says why these), cached like any
download. The shared wikidata_es queries stay untouched: this answer only feeds the Unciv mod.

Dates: of an item's P571 statements, the preferred ones if any, else the normal ones (deprecated statements never
count), and among those the earliest (best_inception). Coordinates: every P625 point, sorted; the builder places the
monument at the first and checks that all fall in one municipality (the Mezquita-catedral has two, both in Córdoba).
"""

from __future__ import annotations

import json
import urllib.parse

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .wikidata import ENDPOINT, HEADERS, point, qid, value

# Tower of Hercules, Aqueduct of Segovia, Mosque-Cathedral of Córdoba, Cathedral of Santiago de Compostela, Monastery
# of El Escorial, Sagrada Família, Guggenheim Museum Bilbao and the Alhambra (Unciv's own wonder).
QIDS = ("Q245151", "Q244947", "Q33200", "Q205136", "Q28471", "Q48435", "Q179199", "Q47476")
LANGS = ("es", "en")
FILE = "wonders.json"

QUERY = """
SELECT ?s ?label ?alias ?t ?prec ?rank ?coord WHERE {
  VALUES ?s { %s }
  OPTIONAL { ?s rdfs:label ?label FILTER(LANG(?label) IN ("es", "en")) }
  OPTIONAL { ?s skos:altLabel ?alias FILTER(LANG(?alias) IN ("es", "en")) }
  OPTIONAL { ?s p:P571 ?st. ?st psv:P571 ?v; wikibase:rank ?rank. ?v wikibase:timeValue ?t; wikibase:timePrecision ?prec }
  OPTIONAL { ?s wdt:P625 ?coord }
}""" % " ".join(f"wd:{q}" for q in QIDS)

RANKS = ("PreferredRank", "NormalRank")  # best first; DeprecatedRank never counts


def year(timestamp: str) -> int:
    """The year of a Wikidata time value in historical numbering, -100 for 100 BC ('+1882-03-19T00:00:00Z' → 1882).
    The query service writes xsd:dateTime in XSD 1.1's astronomical numbering, with +0000 for 1 BC and -0099 for
    100 BC (mediawiki.org/wiki/Wikibase/Indexing/RDF_Dump_Format, "Time"), so a year up to 0 is one year earlier."""
    y = int(timestamp.lstrip("+-").split("-", 1)[0]) * (-1 if timestamp.startswith("-") else 1)
    return y if y > 0 else y - 1


def best_inception(statements: set[tuple[str, str, int]]) -> dict | None:
    """{year, precision} of the best of (rank, time value, precision) statements: the best rank, then the earliest."""
    for rank in RANKS:
        found = sorted((year(t), t, prec) for r, t, prec in statements if r == rank)
        if found:
            y, _, prec = found[0]
            return {"year": y, "precision": prec}
    return None


def items(rows: list[dict]) -> dict[str, dict]:
    """QID → its labels, aliases, inception and coordinates, from the query's rows (one per combination of them)."""
    out: dict[str, dict] = {}
    for b in rows:
        q = qid(b["s"]["value"])
        it = out.setdefault(q, {"labels": {}, "aliases": {lang: set() for lang in LANGS}, "dates": set(),
                                "coords": set()})
        if "label" in b:
            it["labels"][b["label"]["xml:lang"]] = value(b, "label")
        if "alias" in b:
            it["aliases"][b["alias"]["xml:lang"]].add(value(b, "alias"))
        if "t" in b:
            it["dates"].add((value(b, "rank").rsplit("#", 1)[-1], value(b, "t"), int(value(b, "prec"))))
        if point(value(b, "coord")):
            it["coords"].add(point(value(b, "coord")))
    return {q: {"labels": it["labels"], "aliases": {lang: sorted(a) for lang, a in it["aliases"].items()},
                "inception": best_inception(it["dates"]), "coords": [list(c) for c in sorted(it["coords"])]}
            for q, it in sorted(out.items(), key=lambda kv: QIDS.index(kv[0]))}


class WikidataMaravillas(Source):
    info = SourceInfo(
        id="wikidata_maravillas",
        title="Wikidata: names, dates of inception and coordinates of the Spanish monuments buildable as wonders in Unciv",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0 (public domain dedication)",
        description="Eight monuments (the Tower of Hercules, the Aqueduct of Segovia, the Mosque-Cathedral of Córdoba, "
        "the Cathedral of Santiago de Compostela, El Escorial, the Sagrada Família, the Guggenheim Museum Bilbao and "
        "the Alhambra) with their labels and other names in Spanish and English, their inception date (P571) with its "
        "precision and rank, and their coordinates (P625), from Wikidata's SPARQL service.",
        used_for=["Unciv: buildable wonders"],
    )

    def fetch(self, force=False):
        self.download(ENDPOINT + urllib.parse.quote(" ".join(QUERY.split())), FILE, force=force, headers=HEADERS)

    def process(self):
        rows = json.loads((self.raw_dir / FILE).read_text())["results"]["bindings"]
        found = items(rows)
        missing = [q for q in QIDS if q not in found or not found[q]["inception"] or not found[q]["coords"]]
        if missing:
            raise RuntimeError(f"wikidata_maravillas: no inception or no coordinates for {missing}")
        return {"vintage": f"Wikidata, {read_manifest(self.id)[FILE]['retrieved'][:10]}", "_files": [FILE],
                "items": found}
