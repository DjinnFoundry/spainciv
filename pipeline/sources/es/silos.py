"""The State's wheat silos and granaries (Red Nacional de Silos y Graneros, 1940s-1980s): each unit from Wikidata
(CC0), and what FEGA, the agency that inherited them, says of the network and of the units it still owns and has sold
(pipeline/build/spain_silos.py, web/js/ext/silos; DECISIONS F171, E465-E468).

* **wikidata_silos**: every item that is part of (P361) the Red Nacional de Silos y Graneros (Q27882848), in one
  SPARQL query, with its classes (P31), point (P625), inception (P571), architectural style (P149, where Wikidata keeps
  the SENPA type, «Tipo D»), area (P2046, the floor area in m²), state of conservation (P5816), dissolution (P576),
  municipality (P131), its Spanish label and its Spanish Wikipedia title. P571 is referenced to Barciela (2007) and
  P149 and P2046 to SENPA (1978); no item has a capacity. A year-precision date comes back as «1957-01-01T00:00:00Z»:
  only its first four characters are read. A castle the network fitted out as a store (P31 castle, type Z) has two
  inceptions, the castle's and the network's; the later one is the year it entered the network (E466).
* **fega_silos**: FEGA's page «Silos y parcelas» (the network's totals, the Red Básica, the units FEGA still has), read
  with regular expressions that fail if its sentences change; and two PDF tables, the units it owns (with a capacity in
  tonnes for each silo) and the units it sold, transcribed into data/fega_silos.csv by tools/fega_silos_pdf.py, which
  leaves out buyers and prices. `process` refuses a cached PDF whose SHA256 is not the one in the CSV's header (the
  sisle_listas_espera precedent). The auction results PDF is cached for provenance only.

Reuse: Wikidata is CC0. FEGA's legal notice (https://www.fega.gob.es/es/aviso-legal) allows reuse citing the source
and without altering the content.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import re
from pathlib import Path

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .wikidata import WikidataQueries, point, qid, value

NETWORK = "Q27882848"  # Red Nacional de Silos y Graneros
SILO, GRANARY, CASTLE = "Q213643", "Q114768", "Q23413"
DEMOLISHED = "Q56556915"  # P5816 «demolished or destroyed»
# One row per combination of the OPTIONAL values (about a thousand for some 950 items): small enough for one answer.
QUERY = """SELECT ?s ?l_es ?t ?coord ?inc ?type ?type_es ?area ?state ?muni ?muni_es ?dis ?eswiki WHERE {
  ?s wdt:P361 wd:%s.
  OPTIONAL { ?s rdfs:label ?l_es. FILTER(LANG(?l_es) = "es") }
  OPTIONAL { ?s wdt:P31 ?t. }
  OPTIONAL { ?s wdt:P625 ?coord. }
  OPTIONAL { ?s wdt:P571 ?inc. }
  OPTIONAL { ?s wdt:P149 ?type. OPTIONAL { ?type rdfs:label ?type_es. FILTER(LANG(?type_es) = "es") } }
  OPTIONAL { ?s wdt:P2046 ?area. }
  OPTIONAL { ?s wdt:P5816 ?state. }
  OPTIONAL { ?s wdt:P131 ?muni. OPTIONAL { ?muni rdfs:label ?muni_es. FILTER(LANG(?muni_es) = "es") } }
  OPTIONAL { ?s wdt:P576 ?dis. }
  OPTIONAL { ?a schema:about ?s; schema:isPartOf <https://es.wikipedia.org/>; schema:name ?eswiki. }
}""" % NETWORK
FILE = "network.json"
TYPE = re.compile(r"^Tipo ([A-Z]{1,2})$")  # the SENPA type as Wikidata labels it


def kind_of(classes: set[str]) -> str | None:
    """'z' (a castle fitted out as a store), 's' (silo) or 'g' (granary), from P31; None for none of them."""
    if CASTLE in classes and SILO in classes:
        return "z"
    if SILO in classes:
        return "s"
    if GRANARY in classes:
        return "g"
    return None


def year_of(v: str | None) -> int | None:
    """The year of a WDQS date («1957-01-01T00:00:00Z», year precision or finer): its first four characters."""
    return int(v[:4]) if v and re.match(r"^\d{4}-", v) else None


class WikidataSilos(WikidataQueries, Source):
    info = SourceInfo(
        id="wikidata_silos",
        title="Wikidata: the units of the Red Nacional de Silos y Graneros (place, year, type, floor area)",
        publisher="Wikidata (Wikimedia Foundation and volunteer editors)",
        homepage=f"https://www.wikidata.org/wiki/{NETWORK}",
        license="CC0 1.0 (public domain dedication)",
        description="Every item that is part of (P361) the Red Nacional de Silos y Graneros (Q27882848): silos, "
        "granaries and castles fitted out as stores, with their point (P625), year of inception (P571, referenced to "
        "Barciela 2007), SENPA type (P149) and floor area (P2046, both referenced to SENPA 1978), whether they were "
        "demolished (P5816, P576), their municipality and their Spanish Wikipedia article, from Wikidata's SPARQL "
        "service. No item records a capacity. Volunteer-edited: its count differs from FEGA's.",
        used_for=["Wheat silos lens", "Land advisor", "Daily game clue", "Unciv mod building"],
    )

    def fetch(self, force=False):
        self._query(FILE, QUERY, force)

    def process(self):
        items: dict[str, dict] = {}
        for b in self._rows(FILE):
            q = qid(b["s"]["value"])
            d = items.setdefault(q, {"qid": q, "name": None, "classes": set(), "points": set(), "years": set(),
                                     "types": set(), "areas": set(), "demolished": False, "municipality": None,
                                     "wiki": None})
            d["name"] = d["name"] or value(b, "l_es")
            if "t" in b:
                d["classes"].add(qid(b["t"]["value"]))
            if p := point(value(b, "coord")):
                d["points"].add(p)
            if (y := year_of(value(b, "inc"))) is not None:
                d["years"].add(y)
            if m := TYPE.match(value(b, "type_es") or ""):
                d["types"].add(m.group(1))
            if value(b, "area"):
                d["areas"].add(float(value(b, "area")))
            d["demolished"] |= "state" in b and qid(b["state"]["value"]) == DEMOLISHED or "dis" in b
            d["municipality"] = d["municipality"] or value(b, "muni_es")
            d["wiki"] = d["wiki"] or value(b, "eswiki")
        out = []
        for q in sorted(items, key=lambda q: int(q[1:])):
            d = items[q]
            out.append({
                "qid": q, "name": d["name"], "kind": kind_of(d["classes"]),
                "points": sorted(d["points"]),
                # the year it entered the network: the latest inception (a castle's earlier one is the castle's)
                "year": max(d["years"]) if d["years"] else None,
                "type": "/".join(sorted(d["types"])) or None,
                "area": max(d["areas"]) if d["areas"] else None,
                "demolished": d["demolished"], "municipality": d["municipality"], "wiki": d["wiki"],
            })
        retrieved = read_manifest(self.id)[FILE]["retrieved"][:10]
        return {"vintage": f"Wikidata, {retrieved}", "retrieved": retrieved, "_files": [FILE], "items": out}


# --- FEGA ----------------------------------------------------------------------------------------------------------

FEGA = "https://www.fega.gob.es"
PAGE = f"{FEGA}/es/el-fega/silos-parcelas"
DOCS = f"{FEGA}/sites/default/files/files/document/"
OWNED_PDF = "CUADRO_RESUMEN_SILOS-18-WEB-FEBRERO_2026.pdf"
SOLD_PDF = "CUADRO_VENTAS_A_17-02-2026.pdf"
MONTHS = ("ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE",
          "NOVIEMBRE", "DICIEMBRE")
_m = re.search(r"-(%s)_(\d{4})\.pdf$" % "|".join(MONTHS), OWNED_PDF)
OWNED_AS_OF = f"{_m[2]}-{MONTHS.index(_m[1]) + 1:02d}"  # the owned table's month, from its file name
RESULTS_PDF = "VENTAS_DE_UNIDADES_DE_ALMACENAMIENTO_17-02-2026.pdf"  # auction results: provenance only
PAGE_FILE = "silos-parcelas.html"
CSV_PATH = Path(__file__).parent / "data" / "fega_silos.csv"
LEGAL = f"{FEGA}/es/aviso-legal"
OWNED, SOLD = "propiedad", "vendido"
# The page's sentences (E465, E467). Each must match once, or process() fails: a changed page is read again by hand.
SENTENCES = {
    "built": re.compile(r"Entre (?P<from>\d{4}) y (?P<to>\d{4}), los organismos predecesores del FEGA construyeron "
                        r"(?P<silos>[\d.]+) silos y (?P<graneros>[\d.]+) graneros, con una capacidad total de "
                        r"(?P<tonnes>[\d.]+) toneladas"),
    "basic": re.compile(r"Red Básica de Almacenamiento Público, con (?P<red_basica>\d+) unidades"),
    "sale": re.compile(r"En (?P<sale_from>\d{4}), el FEGA decidió enajenar estos silos"),
    "now": re.compile(r"Actualmente el FEGA dispone de (?P<page_units>\d+) unidades de almacenamiento"),
    "updated": re.compile(r"Fecha de actualización de la página (?P<d>\d\d)/(?P<m>\d\d)/(?P<y>\d{4})"),
}


def page_text(raw: str) -> str:
    """The page's visible text, one space between words."""
    raw = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def totals(raw: str) -> dict:
    """The network's figures as the page says them; ValueError naming the sentence that no longer matches."""
    text, out = page_text(raw), {}
    for name, rx in SENTENCES.items():
        found = rx.findall(text)
        if len(found) != 1:
            raise ValueError(f"FEGA's page «Silos y parcelas»: the sentence '{name}' is not there once ({len(found)} "
                             f"matches); read the page again and update SENTENCES")
        out |= rx.search(text).groupdict()
    n = lambda k: int(out.pop(k).replace(".", ""))
    updated = f"{out.pop('y')}-{out.pop('m')}-{out.pop('d')}"
    return {"silos": n("silos"), "graneros": n("graneros"), "tonnes": n("tonnes"), "from": n("from"), "to": n("to"),
            "red_basica": n("red_basica"), "sale_from": n("sale_from"), "page_units": n("page_units"), "updated": updated}


def read_csv(text: str) -> tuple[dict[str, str], dict, int, list[dict]]:
    """({file: sha256}, the owned table's TOTAL row, the count printed under the sold table, the rows) of
    fega_silos.csv. Owned rows carry `tonnes` (a list, one per silo), sold rows `deed_year`; both `qids` (a list)."""
    hashes, total, printed, body = {}, None, None, []
    for line in text.splitlines():
        if m := re.match(r"#\s*file=(\S+)\s+sha256=([0-9a-f]{64})", line):
            hashes[m.group(1)] = m.group(2)
        elif m := re.match(r"#\s*total: units=(\d+) silos=(\d+) tonnes=(\d+)", line):
            total = {"units": int(m[1]), "silos": int(m[2]), "tonnes": int(m[3])}
        elif m := re.match(r"#\s*printed under the table of sold units: (\d+)", line):
            printed = int(m[1])
        elif not line.startswith("#"):
            body.append(line)
    rows = []
    for r in csv.DictReader(io.StringIO("\n".join(body))):
        row = {"list": r["list"], "locality": r["locality"], "province": r["province"],
               "qids": r["qids"].split(";") if r["qids"] else []}
        if r["list"] == OWNED:
            row |= {"silos": int(r["silos"]), "tonnes": [int(x) for x in r["capacity_t"].split(";")]}
        else:
            row["deed_year"] = int(r["deed_year"])
        rows.append(row)
    return hashes, total, printed, rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FegaSilos(Source):
    info = SourceInfo(
        id="fega_silos",
        title="FEGA: the State's silos, the units it still owns and those it has sold",
        publisher="Fondo Español de Garantía Agraria (FEGA), Ministerio de Agricultura, Pesca y Alimentación",
        homepage=PAGE,
        license=f"Reuse allowed citing the source and without altering the content ({LEGAL})",
        description="FEGA's page «Silos y parcelas» (how many silos and granaries its predecessors built from 1945 to "
        "1986 and their total capacity, the units kept in the Red Básica, how many it still has) and two of its PDF "
        "tables: the storage units it owns, with a capacity in tonnes for each silo, and the units it has sold since "
        "2015, of which only the place and the year of the deed are kept (the buyers include private people).",
        used_for=["Wheat silos lens", "Land advisor", "Unciv mod building"],
    )

    def fetch(self, force=False):
        self.download(PAGE, PAGE_FILE, force=force)
        for name in (OWNED_PDF, SOLD_PDF, RESULTS_PDF):
            self.download(DOCS + name, name, force=force, expect_binary=True)

    def process(self):
        hashes, total, printed, rows = read_csv(CSV_PATH.read_text(encoding="utf-8"))
        for name in (OWNED_PDF, SOLD_PDF):
            got, want = sha256(self.raw_dir / name), hashes.get(name)
            if got != want:
                raise RuntimeError(f"{name} has changed (SHA256 {got}, read from {want}): re-read it with "
                                   "tools/fega_silos_pdf.py and update data/fega_silos.csv")
        page = totals((self.raw_dir / PAGE_FILE).read_text(encoding="utf-8", errors="replace"))
        owned = [r for r in rows if r["list"] == OWNED]
        if (len(owned), sum(r["silos"] for r in owned), sum(sum(r["tonnes"]) for r in owned)) != \
                (total["units"], total["silos"], total["tonnes"]):
            raise RuntimeError("data/fega_silos.csv: the owned rows do not add up to its TOTAL line")
        manifest = read_manifest(self.id)
        files = [PAGE_FILE, OWNED_PDF, SOLD_PDF, RESULTS_PDF]
        return {
            "vintage": f"FEGA, {page['updated']}",
            "_files": files,
            "urls": {PAGE_FILE: PAGE, **{n: DOCS + n for n in files[1:]}},
            "retrieved": manifest[PAGE_FILE]["retrieved"][:10],
            "page": page,
            "owned": {"as_of": OWNED_AS_OF, "total": total, "rows": owned, "url": DOCS + OWNED_PDF},
            "sold": {"printed": printed, "rows": [r for r in rows if r["list"] == SOLD], "url": DOCS + SOLD_PDF},
        }
