"""The municipalities of the Código Técnico de la Edificación by radon potential: CTE DB HS 6, Apéndice B,
«Clasificación de municipios en función del potencial de radón», published by Real Decreto 732/2019
(BOE-A-2019-18528), for the lens «Radón en casa» (pipeline/build/spain_radon.py; DECISIONS F295, A387).

The appendix lists the municipalities where, from the CSN's measurements, buildings without specific protection have a
significant probability of radon concentrations above the reference level (300 Bq/m³), in two zones, I and II; new
buildings and works there must follow DB HS 6. The CSN's Instrucción IS-47 (BOE-A-2025-8734, 1 May 2025) takes zone II
as the list of «términos municipales de actuación prioritaria». The BOE's record of the decree lists no later
correction of the appendix (its `<analisis>`), and RD 450/2022, the next change of the CTE, does not touch radon.

The source is the decree's XML (XML_URL), pinned by its SHA-256. The appendix is the one `<table>` after «APÉNDICE B»:
rows of four cells, community, province, a zone I municipality and a zone II one; an empty community or province
cell carries the one above forward, an empty municipality cell is no municipality. A row that repeats the header is
skipped; a first header other than HEADER fails.

Names end in a dot, provinces are written in Spanish and their co-official form («Gerona / Girona»), PROVINCES gives
each one's INE code. A name matches the SIANE municipality of its province whose name gives the same key (keys():
accents and case dropped, each side of a «/», an article moved from the end to the front or dropped). Municipalities
renamed or merged since 2019 are in ALIASES, by the INE code; shared lands that are no municipality are in
NOT_MUNICIPALITY with the reason, and reported in the interim's `left_out`. A municipality that merged two listed ones
takes the higher zone of its parts (MERGED). `process` fails on any other unmatched or ambiguous name, and on a code
listed twice with different zones outside MERGED.

Licence: the text of a law is not subject to copyright (Ley de Propiedad Intelectual, art. 13); reuse under the BOE's
terms (https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion), citing «Basado en datos de la Agencia
Estatal Boletín Oficial del Estado».
"""

from __future__ import annotations

import html
import re
import unicodedata

from ...core.fetch import sha256_of
from ...core.source import Source, SourceInfo
from ...core.store import load_interim

LAW_ID = "BOE-A-2019-18528"
XML_URL = f"https://www.boe.es/diario_boe/xml.php?id={LAW_ID}"
PAGE = f"https://www.boe.es/buscar/act.php?id={LAW_ID}"
XML = f"{LAW_ID}.xml"
XML_SHA256 = "99eb5163ccb130aa75c64856770b920aef47e84ea5621d37613db9e6520aef3e"
LAW = f"RD 732/2019 ({LAW_ID})"
VINTAGE = "RD 732/2019 (BOE 27-12-2019)"  # the decree's publication; the BOE lists no later change of the appendix
PRIORITY = "IS-47 (BOE-A-2025-8734)"
CITATION_ES = "Basado en datos de la Agencia Estatal Boletín Oficial del Estado"
APPENDIX = "APÉNDICE B"
HEADER = ["Nombre CCAA", "Nombre provincias", "Municipios Zona 1", "Municipios Zona 2"]

# Provinces as the appendix may write them (Spanish and co-official forms, as split on «/») → INE code.
PROVINCES = {
    "Álava": "01", "Araba": "01", "Albacete": "02", "Alicante": "03", "Alacant": "03", "Almería": "04", "Ávila": "05",
    "Badajoz": "06", "Islas Baleares": "07", "Illes Balears": "07", "Barcelona": "08", "Burgos": "09",
    "Cáceres": "10", "Cádiz": "11", "Castellón": "12", "Castelló": "12", "Ciudad Real": "13", "Córdoba": "14",
    "La Coruña": "15", "A Coruña": "15", "Cuenca": "16", "Gerona": "17", "Girona": "17", "Granada": "18",
    "Guadalajara": "19", "Guipúzcoa": "20", "Gipuzkoa": "20", "Huelva": "21", "Huesca": "22", "Jaén": "23",
    "León": "24", "Lérida": "25", "Lleida": "25", "La Rioja": "26", "Lugo": "27", "Madrid": "28", "Málaga": "29",
    "Murcia": "30", "Navarra": "31", "Orense": "32", "Ourense": "32", "Asturias": "33", "Palencia": "34",
    "Las Palmas": "35", "Pontevedra": "36", "Salamanca": "37", "Santa Cruz de Tenerife": "38", "Cantabria": "39",
    "Segovia": "40", "Sevilla": "41", "Soria": "42", "Tarragona": "43", "Teruel": "44", "Toledo": "45",
    "Valencia": "46", "València": "46", "Valladolid": "47", "Vizcaya": "48", "Bizkaia": "48", "Zamora": "49",
    "Zaragoza": "50", "Ceuta": "51", "Melilla": "52",
}
# Names of the appendix whose municipality has since been renamed or merged: (province code, name) → INE code.
ALIASES = {
    ("24", "Candín"): "24036",  # Valle de Ancares
    ("50", "Jarque"): "50130",  # Jarque de Moncayo
    ("45", "La Iglesuela"): "45079",  # La Iglesuela del Tiétar
    ("08", "Bigues i Riells"): "08023",  # Bigues i Riells del Fai
    ("17", "Brunyola"): "17028",  # Brunyola i Sant Martí Sapresa
    ("17", "Calonge"): "17034",  # Calonge i Sant Antoni
    ("17", "Castell-Platja d’Aro"): "17048",  # Castell d'Aro, Platja d'Aro i s'Agaró
    ("17", "Masarac"): "17100",  # Masarac i Vilarnadal
    ("06", "Guadiana del Caudillo"): "06903",  # Guadiana
    ("10", "Higuera"): "10097",  # Higuera de Albalat
    ("36", "Cerdedo"): "36902",  # Cerdedo-Cotobade, the two merged
    ("36", "Cotobade"): "36902",
}
MERGED = {"36902"}  # a code that may come from two listed names; it takes the higher zone
# Names that are shared lands, not municipalities: (province code, name) → why they are left out.
SHARED = "land held in common by several municipalities, which SIANE and the Padrón do not count as a municipality"
NOT_MUNICIPALITY = {
    ("23", "Cuarto del Madroño"): SHARED,
    ("09", "Cabeza Alta"): SHARED,
    ("37", "Coto Mancomunado"): SHARED,
    ("28", "Los Baldios"): SHARED,
    ("31", "Sierra de Aralar"): SHARED,
}

ARTICLES = ("el", "la", "los", "las", "l'", "lo", "els", "les", "o", "a", "os", "as", "es", "sa", "ses", "s'")
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td\s*/>|<td[^>]*>(.*?)</td>", re.S)


def cell_text(raw: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def table_rows(xml: str) -> list[list[str]]:
    """The cells of each row of the appendix's table."""
    at = xml.find(APPENDIX)
    start = xml.find("<table", at)
    end = xml.find("</table>", start)
    if at < 0 or start < 0 or end < 0:
        raise ValueError(f"{XML}: no table after «{APPENDIX}»")
    rows = [[cell_text(m.group(1) or "") for m in _CELL.finditer(r)] for r in _ROW.findall(xml[start:end])]
    if bad := [r for r in rows if len(r) != 4]:
        raise ValueError(f"{XML}: {len(bad)} rows without 4 cells, e.g. {bad[0]}")
    if not rows or rows[0] != HEADER:
        raise ValueError(f"{XML}: the table's header is {rows[0] if rows else None}, {HEADER} expected")
    return rows


def name(cell: str) -> str:
    return cell.removesuffix(".").strip()


def province_code(cell: str) -> str:
    codes = {PROVINCES.get(p.strip()) for p in name(cell).split("/")}
    if len(codes) != 1 or None in codes:
        raise ValueError(f"{XML}: unknown province {cell!r}")
    return codes.pop()


def listed(rows: list[list[str]]) -> list[tuple[str, str, int]]:
    """(province code, name, zone 1 or 2) of each listed municipality, in the table's order."""
    out, province = [], None
    for row in rows[1:]:
        if row == HEADER:
            continue
        _community, prov, z1, z2 = row
        if prov:
            province = province_code(prov)
        if province is None and (z1 or z2):
            raise ValueError(f"{XML}: a municipality before any province: {row}")
        out += [(province, name(cell), zone) for zone, cell in ((1, z1), (2, z2)) if name(cell)]
    return out


def _plain(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    s = s.replace("’", "'").replace("`", "'")
    return " ".join(re.sub(r"[^\w' ]", " ", s).replace("' ", "'").split())


def keys(full: str) -> set[str]:
    """The match keys of a name: each side of a «/», plain (_plain), with an article at the end («Puerto, El») moved to
    the front, and also without its leading article."""
    out = set()
    for part in full.split("/"):
        p = part.strip()
        if m := re.fullmatch(r"(.+), *(\w+'?)", p):
            if m.group(2).lower() in ARTICLES:
                p = f"{m.group(2)} {m.group(1)}" if not m.group(2).endswith("'") else m.group(2) + m.group(1)
        k = _plain(p)
        out.add(k)
        for a in ARTICLES:
            if a.endswith("'") and k.startswith(a):
                out.add(k[len(a):])
            elif k.startswith(a + " "):
                out.add(k[len(a) + 1:])
    return out


def index(municipalities: list[dict]) -> dict[tuple[str, str], set[str]]:
    """(province code, key) → INE codes of SIANE's municipalities."""
    out: dict[tuple[str, str], set[str]] = {}
    for m in municipalities:
        for k in keys(m["name"]):
            out.setdefault((m["state_fips"], k), set()).add(m["geoid"])
    return out


def match(entries: list[tuple[str, str, int]], municipalities: list[dict]) -> tuple[dict[str, int], list[dict]]:
    """({INE code: zone}, left out) of the listed names; fails on an unmatched or ambiguous name or a code listed
    twice with different zones (except MERGED, which takes the higher)."""
    by_key = index(municipalities)
    known = {m["geoid"] for m in municipalities}
    zones: dict[str, int] = {}
    left_out, bad = [], []
    for province, listed_name, zone in entries:
        if (province, listed_name) in NOT_MUNICIPALITY:
            left_out.append({"name": listed_name, "province": province,
                             "why": NOT_MUNICIPALITY[(province, listed_name)]})
            continue
        if (province, listed_name) in ALIASES:
            codes = {ALIASES[(province, listed_name)]} & known
        else:
            codes = set().union(*(by_key.get((province, k), set()) for k in keys(listed_name)))
        if len(codes) != 1:
            bad.append(f"{listed_name} ({province}): {sorted(codes) or 'no match'}")
            continue
        code = codes.pop()
        if code in zones and zones[code] != zone and code not in MERGED:
            bad.append(f"{listed_name} ({province}): {code} listed in zones {zones[code]} and {zone}")
        zones[code] = max(zone, zones.get(code, 0))
    if bad:
        raise ValueError(f"{XML}: {len(bad)} names without a single SIANE municipality (add them to ALIASES or "
                         f"NOT_MUNICIPALITY, DECISIONS A387): {bad[:10]}")
    return dict(sorted(zones.items())), left_out


def parse(xml: str, municipalities: list[dict]) -> dict:
    entries = listed(table_rows(xml))
    zones, left_out = match(entries, municipalities)
    return {"vintage": VINTAGE, "law": LAW, "priority": PRIORITY, "zones": zones, "left_out": left_out,
            "rows": len(entries)}


class CteRadon(Source):
    info = SourceInfo(
        id="cte_radon",
        title="Building code («Código Técnico de la Edificación»), DB HS 6, appendix B: «Clasificación de municipios "
        "en función del potencial de radón» (Royal Decree 732/2019)",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage=PAGE,
        license=f"Legal text, not subject to copyright («Ley de Propiedad Intelectual», art. 13); BOE reuse terms "
        f"(https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion): reuse with the citation "
        f"«{CITATION_ES}» and a link to https://www.boe.es, without suggesting the work is official",
        description="The municipalities where the building code asks for protection against radon in new buildings "
        "and in some works on existing ones, in zone I and zone II, as the appendix of DB HS 6 lists them from the CSN's measurements. Zone II is what the "
        "CSN's Instrucción IS-47 (2025) calls the municipalities of priority action. Matched to SIANE's municipalities "
        "by name within each province.",
        used_for=["«Radón en casa» lens: the CTE zone of each municipality in the tooltip"],
    )

    def fetch(self, force=False):
        path = self.download(XML_URL, XML, force=force)
        if (sha := sha256_of(path)) != XML_SHA256:
            raise ValueError(f"{XML}: SHA-256 {sha} is not the pinned {XML_SHA256}: the BOE changed the text; "
                             "review it (DECISIONS F295)")

    def process(self):
        path = self.raw_dir / XML
        if (sha := sha256_of(path)) != XML_SHA256:
            raise ValueError(f"{XML}: SHA-256 {sha} is not the pinned {XML_SHA256} (run fetch, DECISIONS F295)")
        doc = parse(path.read_text(encoding="utf-8"), load_interim("siane")["municipalities"])
        z = list(doc["zones"].values())
        print(f"    {doc['rows']} names: {z.count(1)} municipalities in zone I, {z.count(2)} in zone II; "
              f"{len(doc['left_out'])} left out ({', '.join(x['name'] for x in doc['left_out'])})")
        return {**doc, "_files": [XML]}
