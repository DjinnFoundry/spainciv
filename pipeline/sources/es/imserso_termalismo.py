"""The spas of the Imserso Thermal Programme for 2027: annex III of the call (Resolution of 30 October 2026 of the
Instituto de Mayores y Servicios Sociales, BOE no. 274 of 4 November 2026, BOE-A-2026-23163).

The BOE publishes the call as XML. Annex III is a real table inside `<texto>` (`<table class="tabla_girada_condensada">`):
a header row per autonomous community (only its first cell has text) and one row of 16 cells per offer: province,
locality, spa, treatment codes («1-2»), the price per place and ten-day stay of each month from February to December,
and «*» when the spa runs the free shuttle («transporte de acercamiento gratuito») from a nearby town. A month with
stays scheduled is a cell of class «sombra». The paragraph after the table holds the legend of the treatment codes
(«1. Reumatológico. 2. Respiratorio. …»).

`process` reads the articles too: the places of the call (art. 1.1), the length of a stay in days and nights (art. 1.3)
and the two amounts the Imserso pays per place depending on the month (art. 2.4), and the year from the annex's title.
It fails on anything unexpected: a row that is not 16 cells, a code outside the legend, a malformed price, a legend
without exactly codes 1 to 6, a count of rows other than ROWS, a row whose prices are not the two of 2027 (one in
February, March, November and December, a higher one from April to October), or a year, date, number of places or
Imserso amount other than the constants below, which the source's description and the lens's texts are written from.
A new annex means reviewing the lens (DECISIONS F172).

Licence: the BOE's reuse conditions (standard licence, Resolution of 27 June 2024): reuse citing the source, without
implying that the BOE endorses the map.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date

from ...core.lang import long_day, num
from ...core.source import Source, SourceInfo
from .aemet_normales import MONTHS as SPANISH_MONTHS
from .provinces import PROVINCES, display_name, fold_name

BOE_ID = "BOE-A-2026-23163"
URL = f"https://www.boe.es/diario_boe/xml.php?id={BOE_ID}"
PAGE = f"https://www.boe.es/diario_boe/txt.php?id={BOE_ID}"
FILE = f"{BOE_ID}.xml"
ROWS = 87  # the rows of the annex as published
CELLS = 16
MONTHS = 11  # February to December
LOW = (0, 1, 9, 10)  # February, March, November, December: the lower price
HIGH = tuple(range(2, 9))  # April to October: the higher price
# What the call says and the texts repeat (`parse` fails on any other value): the programme's year, the resolution's and
# the BOE's dates, the places of the call and the Imserso's two amounts per place.
YEAR = 2027
RESOLVED = date(2026, 10, 30)
PUBLISHED = date(2026, 11, 4)
PLACES = 199_000
IMSERSO_PER_PLACE = (178.43, 201.63)
NUMBERS = {"nueve": 9, "diez": 10, "once": 11, "doce": 12, "catorce": 14, "quince": 15}  # art. 1.3 writes them out

# A province as the annex writes it ('A Coruña', 'Valencia/València'), folded, → INE code.
PROVINCE_CODES = {fold_name(display_name(part)): code for code, (_, name) in PROVINCES.items()
                  for part in [name, *name.split("/")]}


def province_code(name: str) -> str:
    codes = {PROVINCE_CODES.get(fold_name(part.strip())) for part in name.split("/")}
    if len(codes) != 1 or None in codes:
        raise RuntimeError(f"{FILE}: unknown province {name!r}")
    return codes.pop()


def text(el: ET.Element) -> str:
    """An element's text on one line."""
    return " ".join("".join(el.itertext()).split())


def cell(el: ET.Element) -> str:
    """A cell's text without its final full stop ('Almería.' → 'Almería')."""
    return text(el).removesuffix(".")


def price(s: str) -> float:
    if not re.fullmatch(r"\d+,\d\d", s):
        raise RuntimeError(f"{FILE}: malformed price {s!r}")
    return round(float(s.replace(",", ".")), 2)


def legend(paragraphs: list[str]) -> dict[str, str]:
    """{'1': 'Reumatológico', …} from «Códigos de los tratamientos termales ofertados en los balnearios: 1. …»."""
    for p in paragraphs:
        if m := re.search(r"Códigos de los tratamientos termales ofertados en los balnearios:(.*?)(?:Solo |$)", p):
            out = dict(re.findall(r"(\d)\.\s*([^.]+?)\.", m.group(1)))
            if sorted(out) != [str(k) for k in range(1, 7)]:
                raise RuntimeError(f"{FILE}: the treatment legend has codes {sorted(out)}, expected 1 to 6")
            return out
    raise RuntimeError(f"{FILE}: no legend of the treatment codes after annex III")


def articles(paragraphs: list[str]) -> dict:
    """Places (art. 1.1), days and nights of a stay (art. 1.3) and the Imserso's two amounts per place (art. 2.4)."""
    whole = " ".join(paragraphs)
    places = re.search(r"Se convocan (\d{1,3}(?:\.\d{3})*) plazas", whole)
    stay = re.search(r"duración de (\w+) días \((\w+) pernoctaciones\)", whole)
    paid = re.search(r"aportación de (\d+,\d\d) euros o (\d+,\d\d) euros según el mes", whole)
    shuttle = re.search(r"ofertan este transporte de acercamiento gratuito", whole)
    if not (places and stay and paid and shuttle) or stay.group(1) not in NUMBERS or stay.group(2) not in NUMBERS:
        raise RuntimeError(f"{FILE}: the places, the length of a stay, the Imserso's amounts or the free shuttle's "
                           "paragraph are not where the call says them")
    return {"places": int(places.group(1).replace(".", "")), "turn_days": NUMBERS[stay.group(1)],
            "nights": NUMBERS[stay.group(2)], "imserso_per_place": [price(paid.group(1)), price(paid.group(2))]}


def expect(what: str, got, want) -> None:
    if got != want:
        raise RuntimeError(f"{FILE}: {what} is {got!r}, not {want!r}: review the lens and the source's texts")


def two_prices(prices: list[float]) -> bool:
    """The prices of 2027: one in LOW months, another, higher, in HIGH months."""
    low, high = {prices[k] for k in LOW}, {prices[k] for k in HIGH}
    return len(low) == 1 and len(high) == 1 and high.pop() > low.pop()


def annex_rows(table: ET.Element, codes: dict[str, str]) -> list[dict]:
    rows, community = [], None
    body = table.find("tbody")
    if body is None:
        raise RuntimeError(f"{FILE}: annex III has no table body")
    for tr_ in body.findall("tr"):
        tds = tr_.findall("td")
        vals = [cell(td) for td in tds]
        if vals and vals[0] and not any(vals[1:]):
            community = vals[0]
            continue
        if len(tds) != CELLS:
            raise RuntimeError(f"{FILE}: a row of {len(tds)} cells, expected {CELLS}: {vals}")
        if community is None:
            raise RuntimeError(f"{FILE}: a spa before any community: {vals}")
        m = re.fullmatch(r"(\d)-(\d)", vals[3])
        if not m or m.group(1) not in codes or m.group(2) not in codes:
            raise RuntimeError(f"{FILE}: treatment codes {vals[3]!r} of {vals[2]!r} are not two of the legend's")
        prices = [price(v) for v in vals[4:4 + MONTHS]]
        if not two_prices(prices):
            raise RuntimeError(f"{FILE}: {vals[2]!r} does not have the two prices of 2027: {prices}")
        if vals[15] not in ("", "*"):
            raise RuntimeError(f"{FILE}: unexpected shuttle mark {vals[15]!r} for {vals[2]!r}")
        rows.append({"community": community, "province": province_code(vals[0]), "province_name": vals[0],
                     "locality": vals[1], "name": vals[2], "codes": [int(m.group(1)), int(m.group(2))],
                     "codes_text": vals[3], "prices": prices,
                     "scheduled": [td.get("class") == "sombra" for td in tds[4:4 + MONTHS]], "shuttle": vals[15] == "*"})
    return rows


def parse(xml: str) -> dict:
    """The call's XML → the interim's data (without vintage and _files)."""
    root = ET.fromstring(xml)
    meta, texto = root.find("metadatos"), root.find("texto")
    if meta is None or texto is None or (meta.findtext("identificador") or "") != BOE_ID:
        raise RuntimeError(f"{FILE}: not the XML of {BOE_ID}")
    els = list(texto)
    start = next((k for k, e in enumerate(els) if e.tag == "p" and text(e) == "ANEXO III"), None)
    if start is None:
        raise RuntimeError(f"{FILE}: no «ANEXO III»")
    table, after = None, []
    for e in els[start + 1:]:
        if e.tag == "p" and text(e).startswith("ANEXO IV"):
            break
        if e.tag == "table" and table is None:
            table = e
        elif table is not None and e.tag == "p":
            after.append(text(e))
    if table is None:
        raise RuntimeError(f"{FILE}: annex III has no table before «ANEXO IV»")
    codes = legend(after)
    rows = annex_rows(table, codes)
    if len(rows) != ROWS:
        raise RuntimeError(f"{FILE}: {len(rows)} rows in annex III, expected {ROWS}: review the lens before raising it")
    published = meta.findtext("fecha_publicacion") or ""
    updated = root.get("fecha_actualizacion", "")
    if not re.fullmatch(r"\d{8}", published) or not re.fullmatch(r"\d{14}", updated):
        raise RuntimeError(f"{FILE}: unexpected dates {published!r}, {updated!r}")
    year = re.search(r"en el año (\d{4})", text(els[start + 1]) if start + 1 < len(els) else "")
    expect("the annex's year", int(year.group(1)) if year else None, YEAR)
    expect("the publication date", published, PUBLISHED.strftime("%Y%m%d"))
    resolved = re.match(r"Resolución de (\d+) de (\w+) de (\d{4})", meta.findtext("titulo") or "")
    expect("the resolution's date", resolved and resolved.groups(),
           (str(RESOLVED.day), SPANISH_MONTHS[RESOLVED.month - 1], str(RESOLVED.year)))
    said = articles([text(e) for e in els[:start] if e.tag == "p"] + after)
    expect("the places of the call", said["places"], PLACES)
    expect("the Imserso's amounts per place", tuple(said["imserso_per_place"]), IMSERSO_PER_PLACE)
    return {"boe": BOE_ID, "year": YEAR, "published": PUBLISHED.isoformat(),
            "updated": f"{updated[:4]}-{updated[4:6]}-{updated[6:8]}T{updated[8:10]}:{updated[10:12]}:{updated[12:]}",
            **said, "treatments": codes, "rows": rows}


class ImsersoTermalismo(Source):
    info = SourceInfo(
        id="imserso_termalismo",
        title=f"Imserso Thermal Programme {YEAR}: participating spas ({BOE_ID}, Annex III)",
        publisher="Instituto de Mayores y Servicios Sociales (Imserso), in the Boletín Oficial del Estado",
        homepage=PAGE,
        license="BOE reuse conditions (standard licence, Resolution of 27 June 2024): reuse citing the source; the BOE "
        "does not endorse this map",
        description=f"Annex III of the call of {num(PLACES, lang='en')} places in the Thermal Programme for {YEAR} of "
        f"the Imserso, Spain's institute for older people and social services (Resolution of {long_day(RESOLVED)}, "
        f"BOE of {long_day(PUBLISHED)}): the spas with places, by community, province and locality, the treatments "
        "each one offers (two codes of the legend: rheumatological, respiratory, digestive, kidney and "
        "urinary tract, dermatological, nerves), the price per person of a ten-day stay (nine nights, full board) in "
        "each month from February to December, the months with stays scheduled and the free shuttle. The Imserso adds "
        f"{IMSERSO_PER_PLACE[0]:.2f} or {IMSERSO_PER_PLACE[1]:.2f} euros per place depending on the month. Only spas "
        "with springs of mineral-medicinal water declared of public utility can take part (Orden SSI/1688/2015, art. "
        f"1.2), and the call lets others join during {YEAR}.",
        used_for=["Imserso spas lens"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, headers={"Accept": "application/xml"})

    def process(self):
        data = parse((self.raw_dir / FILE).read_text(encoding="utf-8"))
        day = date.fromisoformat(data["published"])
        return {"vintage": f"{BOE_ID}, {long_day(day)}", "_files": [FILE], **data}
