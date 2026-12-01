"""Cultural heritage of Spain from Wikidata (CC0), via its keyless SPARQL endpoint.

Each query is cached as its JSON answer, like any other download, so a build is reproducible from the cache; a new
fetch with --force takes Wikidata as it is that day. Wikidata is edited by volunteers: counts can differ slightly from
the official registers (the World Heritage list has 50 Spanish sites; Wikidata records 49 with a Spanish component).
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .names import title_es

ENDPOINT = "https://query.wikidata.org/sparql?format=json&query="
HEADERS = {"User-Agent": "spainciv/0.1 (https://github.com/DjinnFoundry/spainciv)", "Accept": "application/sparql-results+json"}

# Items in Spain of a class (or any subclass) with coordinates, leaving out those Wikidata records as demolished (P576).
STANDING = """
SELECT ?s ?sLabel ?coord WHERE {
  ?s wdt:P31/wdt:P279* wd:%s; wdt:P17 wd:Q29; wdt:P625 ?coord.
  FILTER NOT EXISTS { ?s wdt:P576 ?end. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%%s". }
}"""

_QUERIES = {
    # Every item in Spain designated World Heritage, with its UNESCO site id (components share the site's number).
    "world_heritage": """
SELECT ?s ?id ?sLabel ?coord ?crit WHERE {
  ?s wdt:P1435 wd:Q9259; wdt:P17 wd:Q29; wdt:P757 ?id.
  OPTIONAL { ?s wdt:P625 ?coord. }
  OPTIONAL { ?s wdt:P2614 ?c. ?c rdfs:label ?crit. FILTER(LANG(?crit) = "en") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""",
    # Spanish parts of World Heritage sites whose own items sit abroad or lack a Spanish position (beech forests, Almadén).
    "world_heritage_parts": """
SELECT ?s ?sLabel ?id ?coord WHERE {
  ?site wdt:P1435 wd:Q9259; wdt:P757 ?id.
  ?s wdt:P361 ?site; wdt:P17 wd:Q29; wdt:P625 ?coord.
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""",
    # Cathedrals and co-cathedrals in Spain with coordinates.
    "cathedrals": """
SELECT ?s ?sLabel ?coord ?whid WHERE {
  VALUES ?t { wd:Q2977 wd:Q56242215 wd:Q2306160 }
  ?s wdt:P31 ?t; wdt:P17 wd:Q29; wdt:P625 ?coord.
  OPTIONAL { ?s wdt:P757 ?whid. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
}""",
    # Museums in Spain (any subclass of museum) with coordinates, and their yearly visitors when recorded.
    "museums": """
SELECT ?s ?sLabel ?coord (MAX(?v) AS ?visitors) WHERE {
  ?s wdt:P31/wdt:P279* wd:Q33506; wdt:P17 wd:Q29; wdt:P625 ?coord.
  OPTIONAL { ?s wdt:P1174 ?v. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
} GROUP BY ?s ?sLabel ?coord""",
    # Castles (any subclass: tower houses, alcazabas, alcázares, castle ruins).
    "castles": STANDING % "Q23413",
    # Bullrings (plaza de toros, Q1193438, and its classes by category).
    "bullrings": STANDING % "Q1193438",
    # Bienes de Interés Cultural (Spain's highest heritage protection) with coordinates.
    "bic": """
SELECT ?s ?coord WHERE { ?s wdt:P1435 wd:Q23712; wdt:P625 ?coord. }""",
}

LANGUAGES = "es,mul,gl,ca,eu,en"  # label fallback order: Spanish, then "mul" (where Wikidata now keeps many
# labels), then the regional languages; English last, for items no one has named in a language of Spain
QUERIES = {k: (v % LANGUAGES if "%s" in v else v) for k, v in _QUERIES.items()}
POINT = re.compile(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)")


def point(wkt: str | None) -> tuple[float, float] | None:
    m = POINT.match(wkt or "")
    return (round(float(m.group(1)), 5), round(float(m.group(2)), 5)) if m else None


def qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def value(b: dict, key: str) -> str | None:
    return b[key]["value"] if key in b else None


class WikidataQueries:
    """Cached SPARQL answers for a Wikidata source made of many queries (personajes, batallas): one file each under
    the source's raw folder, asked for with a pause before each new query and again when an answer comes back cut
    short."""

    PAUSE = 10  # seconds before each new query (see _query)

    def _query(self, rel: str, sparql: str, force: bool) -> None:
        """Download one SPARQL answer. The endpoint can cut an answer short at its time limit and still send 200, so
        an answer that is not valid JSON is discarded and asked for again (twice), then reported. Each new query waits
        PAUSE seconds first: the endpoint answers 429 to a client that spends more than a minute of query time in a
        minute."""
        url = ENDPOINT + urllib.parse.quote_plus(" ".join(sparql.split()), safe=":")  # short: the Almanac cites it
        for attempt in range(3):
            if force or attempt or not (self.raw_dir / rel).exists():
                time.sleep(self.PAUSE)
            path = self.download(url, rel, force=force or attempt > 0, headers=HEADERS)
            try:
                json.loads(path.read_text())
                return
            except json.JSONDecodeError:
                self.discard(rel)
        raise RuntimeError(f"{self.id}: {rel} came back cut short three times; try again later")

    def _rows(self, rel: str) -> list[dict]:
        return json.loads((self.raw_dir / rel).read_text())["results"]["bindings"]


def label(b: dict) -> str | None:
    """The label service's answer, with Spanish capitalisation ('Torre De Garay' → 'Torre de Garay'); it returns the
    bare QID when no language in LANGUAGES has a label."""
    v = value(b, "sLabel")
    return None if v is None or re.fullmatch(r"Q\d+", v) else title_es(v)


class WikidataEs(Source):
    info = SourceInfo(
        id="wikidata_es",
        title="Wikidata: World Heritage sites, cathedrals, museums, Bienes de Interés Cultural, castles and bullrings in Spain",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0 (public domain dedication)",
        description="Items in Spain designated World Heritage (grouped by their UNESCO site number), cathedrals and "
        "co-cathedrals, museums, Bienes de Interés Cultural, castles and bullrings, with their coordinates, from "
        "Wikidata's SPARQL service. Volunteer-edited: coverage is close to, but not exactly, the official registers.",
        used_for=["World Heritage and cathedral wonders", "Heritage lens (Bienes de Interés Cultural)", "Museums lens",
                  "Castles lens", "Bullrings lens"],
    )

    def fetch(self, force=False):
        for name, sparql in QUERIES.items():
            self.download(ENDPOINT + urllib.parse.quote(" ".join(sparql.split())), f"{name}.json", force=force,
                          headers=HEADERS)

    def _rows(self, name: str) -> list[dict]:
        return json.loads((self.raw_dir / f"{name}.json").read_text())["results"]["bindings"]

    def process(self):
        sites: dict[str, dict] = {}
        for b in self._rows("world_heritage"):
            raw_id = value(b, "id")
            site = re.match(r"\d+", raw_id).group(0)
            s = sites.setdefault(site, {"unesco_id": site, "items": {}, "criteria": set()})
            item = s["items"].setdefault(qid(b["s"]["value"]), {"label": label(b), "coord": None, "main": False})
            item["coord"] = item["coord"] or point(value(b, "coord"))
            item["main"] = item["main"] or raw_id == site
            if value(b, "crit"):
                s["criteria"].add(value(b, "crit"))
        for b in self._rows("world_heritage_parts"):
            site = re.match(r"\d+", value(b, "id")).group(0)
            if site in sites:
                sites[site]["items"].setdefault(qid(b["s"]["value"]), {"label": label(b), "coord": point(value(b, "coord")),
                                                                      "main": False})
        heritage = []
        for site, s in sorted(sites.items(), key=lambda kv: int(kv[0])):
            items = [{"qid": k, **v} for k, v in s["items"].items()]
            main = next((i for i in items if i["main"]), None) or items[0]
            crit = sorted(s["criteria"])
            natural = bool(crit) and all(c.strip("()").lower() in ("vii", "viii", "ix", "x") for c in crit)
            heritage.append({
                "unesco_id": site, "name": main["label"] or next((i["label"] for i in items if i["label"]), site),
                "qid": main["qid"], "natural": natural, "criteria": crit,
                "components": [{"qid": i["qid"], "label": i["label"], "coord": i["coord"]} for i in items if i["coord"]],
            })
        cathedrals = {}
        for b in self._rows("cathedrals"):
            q = qid(b["s"]["value"])
            c = cathedrals.setdefault(q, {"qid": q, "label": label(b), "coord": point(value(b, "coord")),
                                          "world_heritage": None})
            if value(b, "whid"):
                c["world_heritage"] = re.match(r"\d+", value(b, "whid")).group(0)
        museums = self._named("museums", lambda b: {
            "visitors": round(float(value(b, "visitors"))) if value(b, "visitors") else None})
        bic = {qid(b["s"]["value"]): point(value(b, "coord")) for b in self._rows("bic")}
        castles, bullrings = (sorted(self._named(n), key=lambda i: (i["label"], i["qid"]))
                              for n in ("castles", "bullrings"))
        return {
            "vintage": f"Wikidata, {read_manifest(self.id)['world_heritage.json']['retrieved'][:10]}",
            "_files": [f"{n}.json" for n in QUERIES],
            "world_heritage": heritage,
            "cathedrals": sorted(cathedrals.values(), key=lambda c: c["label"] or c["qid"]),
            "bic": [c for c in bic.values() if c],
            "museums": sorted(museums, key=lambda m: (-(m["visitors"] or 0), m["label"])),
            "castles": castles,
            "bullrings": bullrings,
        }

    def _named(self, name: str, extra=lambda b: {}) -> list[dict]:
        """The items of a query with a label and a position, once each (the first row of one with several), with
        `extra(row)`'s fields, in the query's order."""
        items: dict[str, dict] = {}
        for b in self._rows(name):
            q = qid(b["s"]["value"])
            if q not in items and label(b) and point(value(b, "coord")):
                items[q] = {"qid": q, "label": label(b), "coord": point(value(b, "coord")), **extra(b)}
        return list(items.values())
