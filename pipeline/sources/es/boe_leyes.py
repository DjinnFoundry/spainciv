"""Nine laws of the «Gaceta de Madrid», 1833-1916, for the policy branch «Gaceta de Madrid» of the Unciv mod
(pipeline/build/spain_unciv_leyes.py; DECISIONS F286, E668-E670, A358-A360).

The laws are pinned in data/leyes_gaceta.csv (id, BOE reference, year, a keyword of the title, the short name in
Spanish and English): the short names are the ones Spanish historiography uses, an editorial choice; everything else
comes from the BOE.

* `fetch` caches, for each reference, the page of the BOE's historical collection of the Gazeta
  (https://www.boe.es/buscar/doc.php?id=<ref>, `gaceta/<ref>.html`) and asks the open-data API of consolidated
  legislation for its metadata (`.../legislacion-consolidada/id/<ref>/metadatos`, JSON). Only some old laws are in
  that collection: the others answer 404, which is recorded in `consolidada/absent.json` and asked again by the next
  fetch, never cached as data. Requests go DELAY seconds apart. The PDF of each page is linked, never downloaded
  (robots.txt disallows /datos/pdfs/).
* `process` reads, from each page, the title (<h3 class="documento-tit">, without the «Ver texto consolidado» link
  the BOE appends to a consolidated law), the gazette, number, publication date and pages («Publicado en»), the
  department («- - -» is none) and the PDF's path; from the API, the date it was signed and whether it is in force
  (not repealed, not annulled, not spent). It fails if a field is missing, if the CSV's year is not the publication
  year, if the keyword is not in the title, or if a law was published on or after CUTOFF (E668). A 404 makes no claim
  about whether a law is in force (E670).

Reuse: the BOE's standard licence (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion) allows reuse,
commercial too, citing «Basado en datos de la Agencia Estatal Boletín Oficial del Estado» with a link to
https://www.boe.es, without suggesting the work is official, marking consolidated text as informative and giving the
date of its last update. Laws carry no copyright (art. 13 TRLPI).
"""

from __future__ import annotations

import csv
import html
import json
import re
import time
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

from ...core.fetch import read_manifest
from ...core.lang import tr
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_text
from .boe_titulos import CITATION_ES
from .simo_aceite import MONTH_NUMBER

TABLE = Path(__file__).parent / "data" / "leyes_gaceta.csv"
DOC_URL = "https://www.boe.es/buscar/doc.php?id={ref}"
API_URL = "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{ref}/metadatos"
BOE = "https://www.boe.es"
DELAY = 0.5  # seconds between requests to the BOE
GAZETTE = "Gaceta de Madrid"
CUTOFF = date(1978, 12, 29)  # the Constitution's day in the BOE: no law on or after it (E668)
ABSENT = "consolidada/absent.json"

TITLE = re.compile(r'<h3 class="documento-tit">(.*?)</h3>', re.S)
CONSO_LINK = re.compile(r'<span class="enlaces-doc conso">.*?</span>\s*</span>', re.S)  # «Ver texto consolidado»
FIELD = re.compile(r"<dt>{}:</dt>\s*<dd>(.*?)</dd>", re.S)
PUBLISHED = re.compile(r"^«(?P<gazette>[^»]+)» núm\. (?P<number>\d+), de (?P<day>\d{1,2}) de (?P<month>[a-z]+) de "
                       r"(?P<year>\d{4}), páginas? (?P<first>\d+) a (?P<last>\d+) \(")
PDF = re.compile(r'title="Documento PDF de la publicación original" href="(/datos/pdfs/[^"]+\.pdf)"')
NONE = re.compile(r"^[-\s]+$")  # «- - - - - -»: no department


def doc_file(ref: str) -> str:
    return f"gaceta/{ref}.html"


def api_file(ref: str) -> str:
    return f"consolidada/{ref}.json"


def table() -> list[dict]:
    with open(TABLE, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def text_of(fragment: str) -> str:
    """An HTML fragment as plain text: tags out, entities read, spaces folded."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def field(page: str, name: str, ref: str) -> str:
    m = re.search(FIELD.pattern.format(re.escape(name)), page, re.S)
    if not m:
        raise RuntimeError(f"boe_leyes: no «{name}» on the page of {ref}")
    return text_of(m.group(1))


def parse_doc(page: str, ref: str) -> dict:
    """The page of the Gazeta collection: title, gazette, number, publication date, pages, department and PDF."""
    m = TITLE.search(page)
    if not m:
        raise RuntimeError(f"boe_leyes: no title on the page of {ref}")
    title = text_of(CONSO_LINK.sub("", m.group(1)))
    published = field(page, "Publicado en", ref)
    p = PUBLISHED.match(published)
    if not p or p["month"] not in MONTH_NUMBER:
        raise RuntimeError(f"boe_leyes: «Publicado en» of {ref} not understood: {published!r}")
    if (shown := field(page, "Referencia", ref)) != ref:
        raise RuntimeError(f"boe_leyes: the page of {ref} is {shown}")
    department = field(page, "Departamento", ref)
    pdf = PDF.search(page)
    if not pdf:
        raise RuntimeError(f"boe_leyes: no PDF link on the page of {ref}")
    return {"title": title, "gazette": p["gazette"], "number": int(p["number"]),
            "published": date(int(p["year"]), MONTH_NUMBER[p["month"]], int(p["day"])).isoformat(),
            "pages": [int(p["first"]), int(p["last"])], "department": None if NONE.match(department) else department,
            "doc_url": DOC_URL.format(ref=ref), "pdf_url": BOE + pdf.group(1)}


def iso_day(compact: str) -> str:
    """«18890724» or «20260907T125934Z» → «1889-07-24» / «2026-09-07»."""
    return f"{compact[:4]}-{compact[4:6]}-{compact[6:8]}"


def parse_consolidated(body: dict, ref: str) -> dict:
    """The API's metadata of a consolidated law: signed, in force (none of the three flags set), last updated, links."""
    if body.get("status", {}).get("code") != "200" or len(body.get("data", [])) != 1:
        raise RuntimeError(f"boe_leyes: the consolidated metadata of {ref} is not one document")
    d = body["data"][0]
    if d["identificador"] != ref:
        raise RuntimeError(f"boe_leyes: the consolidated metadata of {ref} is {d['identificador']}")
    flags = (d["estatus_derogacion"], d["estatus_anulacion"], d["vigencia_agotada"])
    if not set(flags) <= {"S", "N"}:
        raise RuntimeError(f"boe_leyes: unknown status flags of {ref}: {flags}")
    return {"signed": iso_day(d["fecha_disposicion"]), "in_force": flags == ("N", "N", "N"),
            "updated": iso_day(d["fecha_actualizacion"]), "url": d["url_html_consolidada"], "eli": d["url_eli"]}


def law(row: dict, page: str, consolidated: dict | None) -> dict:
    """One law of the interim, after the checks of E668: the CSV's year and keyword, the gazette and the cutoff."""
    ref = row["boe"]
    doc = parse_doc(page, ref)
    published = date.fromisoformat(doc["published"])
    if published.year != int(row["year"]):
        raise RuntimeError(f"boe_leyes: {ref} was published in {published.year}, the table says {row['year']}")
    if row["keyword"].lower() not in doc["title"].lower():
        raise RuntimeError(f"boe_leyes: «{row['keyword']}» is not in the title of {ref}: {doc['title']!r}")
    if published >= CUTOFF:
        raise RuntimeError(f"boe_leyes: {ref} was published on {published}, on or after {CUTOFF}")
    if doc["gazette"] != GAZETTE:
        raise RuntimeError(f"boe_leyes: {ref} is in «{doc['gazette']}», not the {GAZETTE}")
    return {"id": row["id"], "boe": ref, "name": tr(row["name_es"], row["name_en"]), **doc,
            "consolidated": consolidated}


class BoeLeyes(Source):
    info = SourceInfo(
        id="boe_leyes",
        title="«Boletín Oficial del Estado»: nine laws of the «Gaceta de Madrid», 1833-1916 (historical collection "
        "of the Gazeta and the open-data API of consolidated legislation)",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage="https://www.boe.es/buscar/gazeta.php",
        license=f"BOE standard reuse licence (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion): "
        f"reuse, commercial too, citing «{CITATION_ES}» with a link to https://www.boe.es, without suggesting the work "
        f"is official, marking consolidated text as informative and with the date of its last update; laws carry no "
        f"copyright (art. 13 TRLPI)",
        description="For each of nine laws published in the «Gaceta de Madrid» between 1833 and 1916, its page in the "
        "BOE's historical collection (official title, gazette number, publication date, pages, department, PDF) and, "
        "when the law is in the BOE's consolidated legislation, the date it was signed, whether it is in force and the "
        "date of the last update of its consolidated text. The short names are the usual ones in Spanish history.",
        used_for=["Unciv mod: the policy branch «Gaceta de Madrid»"],
    )

    def fetch(self, force=False):
        rows = table()
        for row in rows:
            ref = row["boe"]
            if force or not (self.raw_dir / doc_file(ref)).exists():
                self.download(DOC_URL.format(ref=ref), doc_file(ref), force=force)
                time.sleep(DELAY)
        absent = []
        for row in rows:
            ref = row["boe"]
            if not force and (self.raw_dir / api_file(ref)).exists():
                continue
            try:
                self.download(API_URL.format(ref=ref), api_file(ref), force=force,
                              headers={"Accept": "application/json"})
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                exc.close()
                absent.append(ref)  # not in the consolidated collection: no claim either way (E670)
            time.sleep(DELAY)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        atomic_write_text(self.raw_dir / ABSENT, json.dumps({"asked": now, "refs": absent}, indent=2) + "\n")
        print(f"    {len(rows)} laws, {len(rows) - len(absent)} in the consolidated collection")

    def consolidated(self, ref: str, absent: set[str]) -> dict | None:
        path = self.raw_dir / api_file(ref)
        if path.exists():
            return parse_consolidated(json.loads(path.read_text(encoding="utf-8")), ref)
        if ref in absent:
            return None
        raise RuntimeError(f"boe_leyes: nothing cached for {ref} in the consolidated API; run fetch boe_leyes --country es")

    def process(self):
        rows = table()
        absent_path = self.raw_dir / ABSENT
        if not absent_path.exists():
            raise RuntimeError("boe_leyes: nothing cached; run fetch boe_leyes --country es")
        absent = set(json.loads(absent_path.read_text(encoding="utf-8"))["refs"])
        laws = []
        for row in rows:
            path = self.raw_dir / doc_file(row["boe"])
            if not path.exists():
                raise RuntimeError(f"boe_leyes: no page cached for {row['boe']}; run fetch boe_leyes --country es")
            laws.append(law(row, path.read_text(encoding="utf-8"), self.consolidated(row["boe"], absent)))
        if len({x["id"] for x in laws}) != len(laws) or len({x["boe"] for x in laws}) != len(laws):
            raise RuntimeError("boe_leyes: a law or a reference is repeated in the table")
        files = [doc_file(x["boe"]) for x in laws] + [api_file(x["boe"]) for x in laws if x["consolidated"]]
        manifest = read_manifest(self.id)
        retrieved = max(manifest[f]["retrieved"] for f in files)[:10]
        print(f"    {len(laws)} laws, {laws[0]['published']} to {laws[-1]['published']}; in force: "
              f"{[x['boe'] for x in laws if x['consolidated'] and x['consolidated']['in_force']]}")
        return {"_files": files, "retrieved": retrieved, "cutoff": CUTOFF.isoformat(), "laws": laws}
