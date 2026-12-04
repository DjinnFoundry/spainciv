"""Ley 7/1985, Reguladora de las Bases del Régimen Local, art. 26.1: the services every municipality must provide, and
those it must add above 5,000, 20,000 and 50,000 inhabitants. The cuts and the services give the ranks of «Tres
ciudades» (pipeline/build/spain_rangos.py, web/js/ext/game/rango.js; DECISIONS F282, E656-E658, A346-A348).

`fetch` asks the BOE's open-data API for the block of art. 26 of the consolidated text, in XML. The block keeps every
text the article has had: the wordings of 1985, 1993, 1996 and 2013 and the one consolidated after STC 111/2016
(BOE-A-2016-6839), a ruling that only touched 26.2. Only the last <version> is in force, and it differs from the first
(the 1985 text listed «mercado», «matadero» and «control de alimentos»), so `parse` reads the last one and checks that
no other came into force later. A <version> can leave section 1 as it was, so `parse` also gives the earliest one
whose 26.1 a) to d) equal the last one's: the wording the paragraphs come from (today Ley 27/2013, in force since 31
December 2013). WORDINGS names it; a wording it does not know stops `process`.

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

from ...core.lang import long_day
from ...core.source import Source, SourceInfo

LAW_ID = "BOE-A-1985-5392"
API = f"https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{LAW_ID}/texto/bloque/a26"
PAGE = f"https://www.boe.es/buscar/act.php?id={LAW_ID}#a26"
FILE = "lrbrl_art26.xml"
LETTERS = ("a", "b", "c", "d")
PARAGRAPH = re.compile(r"([a-z])\) (.+)", re.S)
OVER = re.compile(r"población superior a ([\d.]+) habitantes")
# The law each wording of 26.1 comes from, by the BOE id of its <version>: checked by hand against the BOE.
WORDINGS = {"BOE-A-2013-13756": "Ley 27/2013"}


def _text(p: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(p.itertext())).strip()


def _day(yyyymmdd: str) -> str:
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"


def _section1(version: ET.Element) -> list[dict]:
    """The paragraphs a), b)… of section 1 of one <version>: [{"letter", "over", "text"}]."""
    paragraphs, inside = [], False
    for p in version.findall("p"):
        text = _text(p)
        if re.match(r"\d+\. ", text):
            inside = text.startswith("1. ")
            continue
        m = PARAGRAPH.fullmatch(text)
        if inside and m:
            over = OVER.search(m.group(2))
            paragraphs.append({"letter": m.group(1), "over": int(over.group(1).replace(".", "")) if over else None,
                               "text": text})
    return paragraphs


def _stamp(version: ET.Element) -> dict:
    return {"id_norma": version.get("id_norma"), "in_force": _day(version.get("fecha_vigencia", ""))}


def parse(body: bytes) -> dict:
    """The API's answer for art. 26 → {"version": {"id_norma", "in_force"} of the text in force (the last <version>),
    "wording": the same of the earliest <version> whose 26.1 paragraphs are the last one's, "paragraphs": [{"letter",
    "over", "text"}]}. ValueError when the answer is not that article or its section 1 has other paragraphs than a) to
    d)."""
    root = ET.fromstring(body)
    if (root.findtext("status/code") or "").strip() != "200":
        raise ValueError(f"{FILE}: status {root.findtext('status/code')!r}")
    versions = root.findall("data/bloque/version")
    if not versions:
        raise ValueError(f"{FILE}: no <version> in the answer")
    last = versions[-1]
    if any(v.get("fecha_vigencia", "") > last.get("fecha_vigencia", "") for v in versions):
        raise ValueError(f"{FILE}: the last <version> is not the latest in force")
    paragraphs = _section1(last)
    letters = tuple(p["letter"] for p in paragraphs)
    if letters != LETTERS:
        raise ValueError(f"{FILE}: art. 26.1 should have paragraphs a) to d), found {letters}")
    if paragraphs[0]["over"] is not None or any(p["over"] is None for p in paragraphs[1:]):
        raise ValueError(f"{FILE}: only 26.1 a) may apply to every municipality")
    since = len(versions) - 1
    while since and _section1(versions[since - 1]) == paragraphs:
        since -= 1
    return {"version": _stamp(last), "wording": _stamp(versions[since]), "paragraphs": paragraphs}


def vintage(law: dict) -> str:
    """The vintage of a parsed article: the law its 26.1 wording comes from, which it adds to law["wording"] as "law".
    In English, so texts_es.vintage gives the Spanish («…, redacción de la Ley 27/2013; vigente desde el …»). The
    first clause names the wording: the share image keeps whole clauses when the row is short.
    ValueError when WORDINGS does not name that wording."""
    wording = law["wording"]
    if wording["id_norma"] not in WORDINGS:
        raise ValueError(f"{FILE}: 26.1 has a wording WORDINGS does not name: {wording['id_norma']}")
    wording["law"] = WORDINGS[wording["id_norma"]]
    since = long_day(date.fromisoformat(wording["in_force"]))
    return f"Ley 7/1985, art. 26.1, wording of {wording['law']}; in force since {since}"


class BoeLrbrl(Source):
    info = SourceInfo(
        id="boe_lrbrl",
        title="Ley 7/1985 on the bases of local government, art. 26.1: minimum municipal services by population "
        "(BOE consolidated text, open-data API)",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage=PAGE,
        license="Legal texts: no copyright (art. 13 TRLPI); BOE reuse with attribution",
        description="The services every Spanish municipality must provide (art. 26.1 a) and those it must add above "
        "5,000, 20,000 and 50,000 inhabitants (b to d), in the wording in force, read from the BOE's consolidated "
        "text. The game «Tres ciudades» takes the three cuts as the ranks of a city and each paragraph's services "
        "as what a rank adds.",
        used_for=["Three cities game: ranks"],
    )

    def fetch(self, force=False):
        self.download(API, FILE, force=force, headers={"Accept": "application/xml"})

    def process(self):
        law = parse((self.raw_dir / FILE).read_bytes())
        return {"vintage": vintage(law), "_files": [FILE], **law}
