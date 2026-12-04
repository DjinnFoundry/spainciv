"""Ley 7/1985, Reguladora de las Bases del Régimen Local, art. 26.1: the services every municipality must provide, and
those it must add above 5,000, 20,000 and 50,000 inhabitants. The cuts and the services give the ranks of «Tres
ciudades» (pipeline/build/spain_rangos.py, web/js/ext/game/rango.js; DECISIONS F282, E656-E658, A346-A348).

`fetch` asks the BOE's open-data API for the block of art. 26 of the consolidated text, in XML. The block keeps every
wording the article has had (1985, 1993, 1996, 2013, 2016): only the last one is in force, and it differs from the
first (the 1985 text listed «mercado», «matadero» and «control de alimentos»), so `parse` reads the last <version>
and checks that no other one came into force later.

`process` keeps paragraphs 1.a to 1.d verbatim, each with the population it applies above («población superior a N
habitantes»; 1.a applies to every municipality). It fails unless it finds exactly those four, so a new wording of the
article stops the build instead of passing silently.

Licence: legal texts carry no copyright in Spain (art. 13 of the Ley de Propiedad Intelectual, RDL 1/1996); the BOE
allows reuse citing it (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion), the same basis as
lenguas_es (Llei 4/1983, art. 36, through this API) and hora_oficial.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date

from ...core.source import Source, SourceInfo

LAW_ID = "BOE-A-1985-5392"
API = f"https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{LAW_ID}/texto/bloque/a26"
PAGE = f"https://www.boe.es/buscar/act.php?id={LAW_ID}#a26"
FILE = "lrbrl_art26.xml"
LETTERS = ("a", "b", "c", "d")
PARAGRAPH = re.compile(r"([a-z])\) (.+)", re.S)
OVER = re.compile(r"población superior a ([\d.]+) habitantes")


def _text(p: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(p.itertext())).strip()


def _day(yyyymmdd: str) -> str:
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"


def parse(body: bytes) -> dict:
    """The API's answer for art. 26 → {"version": {"id_norma", "in_force"}, "paragraphs": [{"letter", "over", "text"}]}
    of the wording in force (the last <version>). ValueError when the answer is not that article or its section 1 has
    other paragraphs than a) to d)."""
    root = ET.fromstring(body)
    if (root.findtext("status/code") or "").strip() != "200":
        raise ValueError(f"{FILE}: status {root.findtext('status/code')!r}")
    versions = root.findall("data/bloque/version")
    if not versions:
        raise ValueError(f"{FILE}: no <version> in the answer")
    last = versions[-1]
    if any(v.get("fecha_vigencia", "") > last.get("fecha_vigencia", "") for v in versions):
        raise ValueError(f"{FILE}: the last <version> is not the latest in force")
    paragraphs, inside = [], False
    for p in last.findall("p"):
        text = _text(p)
        if re.match(r"\d+\. ", text):
            inside = text.startswith("1. ")
            continue
        m = PARAGRAPH.fullmatch(text)
        if inside and m:
            over = OVER.search(m.group(2))
            paragraphs.append({"letter": m.group(1), "over": int(over.group(1).replace(".", "")) if over else None,
                               "text": text})
    letters = tuple(p["letter"] for p in paragraphs)
    if letters != LETTERS:
        raise ValueError(f"{FILE}: art. 26.1 should have paragraphs a) to d), found {letters}")
    if paragraphs[0]["over"] is not None or any(p["over"] is None for p in paragraphs[1:]):
        raise ValueError(f"{FILE}: only 26.1 a) may apply to every municipality")
    return {"version": {"id_norma": last.get("id_norma"), "in_force": _day(last.get("fecha_vigencia", ""))},
            "paragraphs": paragraphs}


class BoeLrbrl(Source):
    info = SourceInfo(
        id="boe_lrbrl",
        title="Ley 7/1985, Reguladora de las Bases del Régimen Local, art. 26.1: minimum municipal services by "
        "population (BOE consolidated text, open-data API)",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage=PAGE,
        license="Legal texts: no copyright (art. 13 TRLPI); BOE reuse with attribution",
        description="The services every Spanish municipality must provide (art. 26.1 a) and those it must add above "
        "5,000, 20,000 and 50,000 inhabitants (b to d), in the wording in force, read from the BOE's consolidated "
        "text. The game «Tres ciudades» takes the three cuts as the ranks of a city and each paragraph's services "
        "as what a rank opens.",
        used_for=["Three cities game: ranks"],
    )

    def fetch(self, force=False):
        self.download(API, FILE, force=force, headers={"Accept": "application/xml"})

    def process(self):
        law = parse((self.raw_dir / FILE).read_bytes())
        since = date.fromisoformat(law["version"]["in_force"])
        # In English, so texts_es.vintage gives the Spanish («, versión …, 15 de julio de 2016»).
        return {"vintage": f"Ley 7/1985, art. 26, version {law['version']['id_norma']}, "
                           f"{since.day} {since.strftime('%B')} {since.year}",
                "_files": [FILE], **law}
