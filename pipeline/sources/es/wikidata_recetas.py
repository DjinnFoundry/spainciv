"""What Spanish foods are made of, from Wikidata (CC0): the graph behind the recetario of «Tres ciudades».

The recipes are the food and drink items Wikidata gives as Spanish (P495 = Spain) with a material (P186 "made from
material"), and the provincial cuisine items of the Spanish Wikipedia (the `gastronomia_es` interim) that have one.
Each item, and every material or class down to three levels below it (ROUNDS), comes with its statements of P186,
P279 (subclass of), P1582 (natural product of taxon), P171 (parent taxon) and P31 (instance of), and its Spanish,
English and multilingual labels; every taxon comes with its whole P171 chain. The EU register ids of the protected
names (P9854, eAmbrosia) link the `calidad_diferenciada` names to their items, each recipe gets the kinds of food
(KINDS) its classes lead to, and its countries of origin (P495) with those that are Spain or lie in it (P17), which
spain_recetario reads to leave out the dishes of other countries.

The source holds the graph and no rule: which material is which product of the land is pipeline/build/
spain_recetario.py's (DECISIONS E522). Every query goes in turn, with a pause, and is cached under a name made from
its text, so a build reads the cache and a new fetch only asks what changed. On 2026-12-03 the query service was
rate-limited to one query a minute during an outage (DECISIONS F210); core.fetch waits what Retry-After asks.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from ...core.store import load_interim
from .dishes import FOOD_QUERY
from .wikidata import WikidataQueries, qid

NEEDS = ["gastronomia_es", "calidad_diferenciada"]
CHUNK = 200  # values per query, as dishes.py
ROUNDS = 3  # levels of materials and classes below a recipe: its ingredients, theirs and theirs
PROPS = ("P186", "P279", "P1582", "P171", "P31")
LABELS = ("es", "en", "mul")
EXPAND = ("P186", "P279")  # the statements whose values are asked about in the next round
TAXON = "Q16521"
# The kinds a recipe can be, by the class its P31/P279 path reaches (spain_recetario picks one by KIND_ORDER).
KINDS = {
    "Q10943": "cheese",  # queso
    "Q131419": "sausage",  # salchicha
    "Q18560070": "sausage",  # embutido
    "Q260568": "sausage",  # charcutería
    "Q182940": "sweet",  # postre
    "Q5159627": "sweet",  # confitería
    "Q56250611": "sweet",  # dulce
    "Q477248": "sweet",  # repostería
    "Q7802": "bread",  # pan
    "Q40050": "drink",  # bebida
    "Q746549": "dish",  # plato
}

SPAIN = """SELECT DISTINCT ?item WHERE {
  ?item wdt:P495 wd:Q29; wdt:P186 [].
  VALUES ?root { wd:Q2095 wd:Q40050 }
  ?item (wdt:P31|wdt:P279)/wdt:P279* ?root.
}"""  # food or drink from Spain with a material
REGISTERED = """SELECT ?item ?id WHERE { VALUES ?id { %s } ?item wdt:P9854 ?id. }"""
STATEMENTS = """SELECT ?s ?p ?o ?es ?en ?mul WHERE {
  VALUES ?s { %s }
  OPTIONAL { ?s rdfs:label ?es. FILTER(LANG(?es) = "es") }
  OPTIONAL { ?s rdfs:label ?en. FILTER(LANG(?en) = "en") }
  OPTIONAL { ?s rdfs:label ?mul. FILTER(LANG(?mul) = "mul") }
  OPTIONAL { VALUES ?p { %s } ?s ?p ?o. FILTER(ISIRI(?o)) }
}"""
# The optimizer would start from every P171 statement and time out; walking up from each taxon answers in seconds.
ANCESTRY = """SELECT DISTINCT ?a ?parent WHERE {
  hint:Query hint:optimizer "None".
  VALUES ?t { %s }
  ?t wdt:P171* ?a. ?a wdt:P171 ?parent.
}"""
ORIGIN = """SELECT ?item ?country ?spain WHERE {
  VALUES ?item { %s }
  ?item wdt:P495 ?country.
  BIND(EXISTS { ?country wdt:P17 wd:Q29 } AS ?spain)
}"""  # a region of Spain (Catalonia, Navarre) is in Spain: P17
KIND_QUERY = """SELECT DISTINCT ?item ?kind WHERE {
  VALUES ?item { %s }
  VALUES ?kind { %s }
  ?item (wdt:P31|wdt:P279)/wdt:P279* ?kind.
}"""

Ask = Callable[[str, str], list[dict]]  # (step, sparql) → the answer's rows


def items(qids) -> str:
    return " ".join(f"wd:{q}" for q in qids)


def chunks(values: list) -> list[list]:
    return [values[k:k + CHUNK] for k in range(0, len(values), CHUNK)]


def entities(rows: list[dict]) -> dict[str, dict]:
    """{QID: {es, en, mul, P186: [...], P279: [...], …}} from STATEMENTS rows; a label missing in a language is None,
    every PROPS list sorted."""
    out: dict[str, dict] = {}
    for b in rows:
        e = out.setdefault(qid(b["s"]["value"]), {**dict.fromkeys(LABELS), **{p: [] for p in PROPS}})
        for lang in LABELS:
            if lang in b:
                e[lang] = b[lang]["value"]
        if "p" in b and "o" in b:
            p, o = qid(b["p"]["value"]), qid(b["o"]["value"])
            if p in PROPS and o.startswith("Q") and o not in e[p]:
                e[p].append(o)
    for e in out.values():
        for p in PROPS:
            e[p].sort(key=lambda q: int(q[1:]))
    return out


def edges(rows: list[dict]) -> dict[str, list[str]]:
    """{taxon: [parent taxa]} from ANCESTRY rows, each list sorted."""
    out: dict[str, set[str]] = {}
    for b in rows:
        out.setdefault(qid(b["a"]["value"]), set()).add(qid(b["parent"]["value"]))
    return {t: sorted(ps, key=lambda q: int(q[1:])) for t, ps in sorted(out.items())}


def sort_qids(qids) -> list[str]:
    return sorted(set(qids), key=lambda q: int(q[1:]))


def graph(ask: Ask, gastronomia: list[str], eugi: list[str]) -> dict:
    """Every query in order, each one's values from the answers before it: the recipes, the registered names, the
    statements round by round, the taxa, the food filter, the kinds and the countries of origin. `gastronomia`: the QIDs of gastronomia_es;
    `eugi`: the eAmbrosia ids of calidad_diferenciada."""
    spain = sort_qids(qid(b["item"]["value"]) for b in ask("spain", SPAIN))
    registered: dict[str, list[str]] = {}
    for part in chunks(sorted(eugi)):
        for b in ask("registered", REGISTERED % " ".join(json.dumps(i) for i in part)):
            registered.setdefault(b["id"]["value"], []).append(qid(b["item"]["value"]))
    registered = {k: sort_qids(v) for k, v in sorted(registered.items())}
    props = " ".join(f"wdt:{p}" for p in PROPS)
    ents: dict[str, dict] = {}
    todo = sort_qids([*spain, *gastronomia, *(q for v in registered.values() for q in v)])
    for level in range(ROUNDS + 1):
        for part in chunks(todo):
            ents |= entities(ask("statements", STATEMENTS % (items(part), props)))
        if level == ROUNDS:
            break
        todo = sort_qids(o for q in todo if q in ents for p in EXPAND for o in ents[q][p] if o not in ents)
    recipes = sort_qids(q for q in [*spain, *gastronomia] if q in ents and ents[q]["P186"])
    taxa = sort_qids([*(q for q, e in ents.items() if e["P171"]), *(t for e in ents.values() for t in e["P1582"])])
    tree: dict[str, list[str]] = {}
    for part in chunks(taxa):
        tree |= edges(ask("taxa", ANCESTRY % items(part)))
    ingredients = sort_qids(m for q in recipes for m in ents[q]["P186"])
    food = set()
    for part in chunks(ingredients):
        food |= {qid(b["item"]["value"]) for b in ask("food", FOOD_QUERY % items(part))}
    kinds: dict[str, set[str]] = {}
    for part in chunks(recipes):
        for b in ask("kinds", KIND_QUERY % (items(part), items(KINDS))):
            kinds.setdefault(qid(b["item"]["value"]), set()).add(KINDS[qid(b["kind"]["value"])])
    origin: dict[str, set[str]] = {}
    in_spain = set()
    for part in chunks(recipes):
        for b in ask("origin", ORIGIN % items(part)):
            origin.setdefault(qid(b["item"]["value"]), set()).add(c := qid(b["country"]["value"]))
            if b["spain"]["value"] == "true":
                in_spain.add(c)
    return {
        "spain": spain, "recipes": recipes, "registered": registered,
        "entities": {q: ents[q] for q in sort_qids(ents)}, "taxa": tree, "food": sort_qids(food),
        "kinds": {q: sorted(kinds[q]) for q in sort_qids(kinds)},
        "origin": {q: sort_qids(origin[q]) for q in sort_qids(origin)}, "in_spain": sort_qids(in_spain),
    }


def rel_path(step: str, sparql: str) -> str:
    """The cache file of a query: its step and a digest of its text, so a changed list of values asks again."""
    return f"{step}/{hashlib.sha256(' '.join(sparql.split()).encode()).hexdigest()[:12]}.json"


class WikidataRecetas(WikidataQueries, Source):
    info = SourceInfo(
        id="wikidata_recetas",
        title="Wikidata: what Spanish foods and drinks are made of",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage="https://www.wikidata.org/wiki/Property:P186",
        license="CC0 1.0 (public domain dedication)",
        description="The Spanish food and drink items (country of origin Spain, or in a province's cuisine category "
        "of the Spanish Wikipedia) that record what they are made from (P186), with the classes, materials and taxa "
        "(P279, P1582, P171) of every ingredient, the EU register ids of the protected names (P9854) and the kind "
        "of food of each item. Volunteer-edited: many dishes record no ingredient and some record only part of them.",
        used_for=["Three cities game: recetario"],
    )

    def _gather(self, ask: Ask) -> dict:
        try:
            gastronomia, cd = (load_interim(n) for n in NEEDS)
        except FileNotFoundError as exc:
            raise RuntimeError(f"wikidata_recetas needs the interims of {', '.join(NEEDS)} ({exc})") from exc
        return graph(ask, sort_qids(d["qid"] for d in gastronomia["dishes"]), [n["id"] for n in cd["names"]])

    def fetch(self, force=False):
        def ask(step, sparql):
            rel = rel_path(step, sparql)
            self._query(rel, sparql, force)
            return self._rows(rel)
        self._gather(ask)

    def process(self):
        files: list[str] = []

        def ask(step, sparql):
            rel = rel_path(step, sparql)
            if not (self.raw_dir / rel).exists():
                raise RuntimeError(f"wikidata_recetas: {rel} is not cached; run fetch wikidata_recetas --country es")
            files.append(rel)
            return self._rows(rel)
        out = self._gather(ask)
        first = rel_path("spain", SPAIN)
        return {"vintage": f"Wikidata, {read_manifest(self.id)[first]['retrieved'][:10]}", "_files": files, **out}
