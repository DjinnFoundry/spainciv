"""How many rabbits, roe deer, wild boar, red deer and fallow deer were hunted in each province, and how many were
released, from MITECO's Estadística Anual de Caza as the Anuario de Estadística Forestal 2024 publishes it; with the
lynx and wolf strategies the map quotes on what those animals eat.

* **The workbook** (AEF_2024_CAZA.xlsx): sheet "2. CAPTURAS CAZA" has one row per province, grouped by autonomous
  community, each group closed by a "Total <community>" row and the sheet by "Total general"; sheet "3. SUELTAS" the
  same, with one row per province and kind of origin (Administración, Otras procedencias), the province written on its
  first row only. A capture is an "animal abatido en el ejercicio de la caza" (the methodology, p. 5): big game from
  veterinary certificates and hunting-ground reports, small game from hunting-ground reports.
* **Columns move between years** (the 2023 file added "Varias especies" among the birds, which moved Conejo one column
  right), so each species is found by its header text, never by position, and a header that is missing or repeated
  fails.
* **Provinces** are matched by an explicit table of the sheet's spellings (PROVINCE_CODES: Gerona, Lérida, La Coruña,
  Orense, Vizcaya…); an unknown name fails. A blank cell stays None, never 0: the 2024 sheet leaves Vizcaya and both
  Canary provinces blank; rabbits in Asturias and Cantabria; roe deer in Alicante, Almería, Murcia and Baleares; wild
  boar in Zaragoza and Baleares; and, in the table only, red deer in Baleares, Pontevedra and Tarragona and fallow deer
  in twelve more provinces. Guipúzcoa, Ceuta and Melilla have no row.
* **Checks**: the provinces of each community add up to its total row and all of them to "Total general" (±0.5), per
  species and sheet, a blank counting as 0 on both sides.
* **The strategies** are PDFs whose lines the map quotes (CITATIONS, with their page): `fetch` caches them and
  `process` fails if either is no longer the file the quote was read from (SHA256), the censos_fauna precedent. So is
  the methodology, whose definition of a capture the map quotes.

The sheet's subtitle is kept verbatim (`header`): the 2024 file repeats the 2023 one ("campaña 2023-2024
principalmente") although its figures differ, so the map quotes it rather than naming a season. Rules: DECISIONS.md
E445, E447.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets

YEAR = 2024
DAM = "https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/"
XLSX_URL = DAM + f"estadisticas/aef/aef{YEAR}/datos-desglosados/AEF_{YEAR}_CAZA.xlsx"
HOMEPAGE = "https://www.miteco.gob.es/es/biodiversidad/estadisticas/est_anual_caza.html"
DETAIL_PAGE = f"https://www.miteco.gob.es/es/biodiversidad/estadisticas/aef-{YEAR}-datos-desglosados.html"
CAPTURES, RELEASES = "2. CAPTURAS CAZA", "3. SUELTAS"
TITLE = f"ANUARIO DE ESTADÍSTICA FORESTAL {YEAR}"
LABEL = f"Anuario de Estadística Forestal {YEAR}"
TOLERANCE = 0.5  # provinces vs a total row, per species

# Species key → its header in the sheets. Released counts are kept for RELEASED only (the panel's fold).
SPECIES = {"conejo": "Conejo", "corzo": "Corzo", "jabali": "Jabalí", "ciervo": "Ciervo", "gamo": "Gamo"}
RELEASED = ("conejo", "corzo", "jabali")

# Each spelling the sheets use (2022-2024 files) → INE province code (provinces.PROVINCES).
PROVINCE_CODES = {
    "Álava": "01", "Albacete": "02", "Alicante": "03", "Almería": "04", "Ávila": "05", "Badajoz": "06",
    "Baleares": "07", "Barcelona": "08", "Burgos": "09", "Cáceres": "10", "Cádiz": "11", "Castellón": "12",
    "Ciudad Real": "13", "Córdoba": "14", "La Coruña": "15", "Cuenca": "16", "Gerona": "17", "Granada": "18",
    "Guadalajara": "19", "Guipúzcoa": "20", "Guipuzcoa": "20", "Huelva": "21", "Huesca": "22", "Jaén": "23",
    "León": "24", "Lérida": "25", "La Rioja": "26", "Lugo": "27", "Madrid": "28", "Málaga": "29", "Murcia": "30",
    "Navarra": "31", "Orense": "32", "Asturias": "33", "Palencia": "34", "Las Palmas": "35", "Pontevedra": "36",
    "Salamanca": "37", "Tenerife": "38", "Santa Cruz de Tenerife": "38", "Cantabria": "39", "Segovia": "40",
    "Sevilla": "41", "Soria": "42", "Tarragona": "43", "Teruel": "44", "Toledo": "45", "Valencia": "46",
    "Valladolid": "47", "Vizcaya": "48", "Zamora": "49", "Zaragoza": "50", "Ceuta": "51", "Melilla": "52",
}

# The PDFs the map quotes, transcribed with their printed page; `process` fails if a file changes (SHA256).
CITATIONS = {
    "lynx": {
        "url": DAM + "publicaciones/estrategias/Estrategia-lince-24-07-24.pdf",
        "file": "Estrategia-lince-24-07-24.pdf",
        "sha256": "6074f5b1cf830b24b036c2ef492d9fbcde4e37746f5562b82640228b928b59fb",
        "title": "Estrategia para la conservación del lince ibérico (Lynx pardinus), 2024",
        "page": "3",
        "quote": "Es una especie estenófaga, especializada en conejo de monte, que representa entre el 70% y el 97% de "
                 "la biomasa que ingiere.",
    },
    "wolf": {
        "url": DAM + "publicaciones/estrategias/estrategialobo_cs_28072022_tcm30-543570.pdf",
        "file": "estrategialobo_cs_28072022_tcm30-543570.pdf",
        "sha256": "b38041d735346bc8693cf85a1bb526fcb5486e64aec891372d33d0a6c72e2501",
        "title": "Estrategia para la gestión y conservación del lobo (Canis lupus) y su convivencia con las "
                 "actividades del medio rural, 2022",
        # The quote is on p. 22, under «Abundancia de presas silvestres» with jabalí and ciervo; the review goes on to
        # p. 23 with corzo, which «aparece en la alimentación del lobo en determinadas áreas de España».
        "page": "22",
        "quote": "La dificultad en disponer de programas de seguimiento generales y precisos de las especies de "
                 "ungulados silvestres o de otras especies de interés hace necesario el empleo de índices indirectos "
                 "aproximados como pueden ser las estadísticas de caza oficiales.",
    },
    "method": {
        "url": DAM + "estadisticas/estadistica-caza/Estad%C3%ADstica-Anual-Caza-Metodolog%C3%ADa.pdf",
        "file": "Estadistica-Anual-Caza-Metodologia.pdf",
        "sha256": "bf604c410e8a718ebc30ebab3db052be01dd09db67cef97cf5966e0ba2bd560e",
        "title": "Metodología de la Estadística Anual de Caza",
        "page": "5",
        "quote": "Definición de “captura”: “Animal abatido en el ejercicio de la caza”.",
    },
}


def count(v: str | None, where: str) -> int | None:
    """A cell's count: None when blank, else a whole number (a number with a fraction fails)."""
    if v is None or str(v).strip() == "":
        return None
    x = float(v)
    if x != int(x) or x < 0:
        raise RuntimeError(f"{where}: {v!r} is not a count")
    return int(x)


def header_row(rows: list[list], sheet: str) -> int:
    """The index of the row with COMUNIDAD AUTÓNOMA and PROVINCIA; the species names are on the row below."""
    for k, r in enumerate(rows):
        if "COMUNIDAD AUTÓNOMA" in r and "PROVINCIA" in r:
            return k
    raise RuntimeError(f"{sheet}: no header row with COMUNIDAD AUTÓNOMA and PROVINCIA")


def columns(names: list, wanted: dict[str, str], sheet: str) -> dict[str, int]:
    """Species key → its column, found by the header text; a header missing or repeated fails."""
    out = {}
    for key, text in wanted.items():
        at = [k for k, v in enumerate(names) if isinstance(v, str) and v.strip() == text]
        if len(at) != 1:
            raise RuntimeError(f"{sheet}: header {text!r} found {len(at)} times (columns {at})")
        out[key] = at[0]
    return out


def subtitle(rows: list[list], head: int, sheet: str) -> str:
    """The sheet's subtitle, verbatim: the text above the header row that is not the yearbook's title."""
    texts = [v.strip() for r in rows[:head] for v in r if isinstance(v, str) and v.strip() and v.strip() != TITLE]
    if len(texts) != 1:
        raise RuntimeError(f"{sheet}: expected one subtitle above the header, found {texts}")
    return texts[0]


def add(a: int | None, b: int | None) -> int | None:
    """Two counts of one province (two kinds of origin): None only when both are blank."""
    return b if a is None else a if b is None else a + b


def read_sheet(rows: list[list], wanted: dict[str, str], sheet: str) -> tuple[str, dict[str, dict], dict[str, int]]:
    """(subtitle, province code → {name, counts: species → int | None}, Spain's "Total general" by species) of one
    sheet. Fails on an unknown province, a row after "Total general", or a community or Spain total its provinces do not
    add up to."""
    if not rows or TITLE not in [v for v in rows[0] if isinstance(v, str)]:
        raise RuntimeError(f"{sheet}: the first row is not {TITLE!r}")
    head = header_row(rows, sheet)
    comm_col, prov_col = rows[head].index("COMUNIDAD AUTÓNOMA"), rows[head].index("PROVINCIA")
    cols = columns(rows[head + 1], wanted, sheet)
    cell = lambda r, k: r[k] if k < len(r) else None  # noqa: E731
    provinces: dict[str, dict] = {}
    group: list[str] = []  # the provinces since the last total row
    spain = None
    current = None
    for n, r in enumerate(rows[head + 2:], head + 3):
        if not any(v not in (None, "") for v in r):
            continue
        if spain is not None:
            raise RuntimeError(f"{sheet} row {n}: data after Total general")
        label, name = cell(r, comm_col), cell(r, prov_col)
        values = {k: count(cell(r, c), f"{sheet} row {n} {wanted[k]}") for k, c in cols.items()}
        if isinstance(label, str) and label.startswith("Total"):
            totals = {k: v or 0 for k, v in values.items()}
            members = list(provinces) if label.strip() == "Total general" else group
            for k, total in totals.items():
                got = sum(provinces[c]["counts"][k] or 0 for c in members)
                if abs(got - total) > TOLERANCE:
                    raise RuntimeError(f"{sheet} row {n}: {label} {wanted[k]} is {total}, its provinces add up to {got}")
            if label.strip() == "Total general":
                spain = totals
            group, current = [], None
            continue
        if name is not None:
            if name not in PROVINCE_CODES:
                raise RuntimeError(f"{sheet} row {n}: unknown province {name!r}: add its spelling to PROVINCE_CODES")
            current = PROVINCE_CODES[name]
            if current in provinces:
                raise RuntimeError(f"{sheet} row {n}: {name} appears twice")
            provinces[current] = {"name": name, "counts": values}
            group.append(current)
        elif current is None:
            raise RuntimeError(f"{sheet} row {n}: a row with no province")
        else:  # another kind of origin of the same province
            mine = provinces[current]["counts"]
            for k, v in values.items():
                mine[k] = add(mine[k], v)
    if spain is None:
        raise RuntimeError(f"{sheet}: no Total general row")
    return subtitle(rows, head, sheet), provinces, spain


def workbook(path: Path) -> dict:
    """The provinces' captures and releases of the workbook, the subtitles and Spain's totals."""
    book = sheets(path, {CAPTURES, RELEASES})
    missing = {CAPTURES, RELEASES} - set(book)
    if missing:
        raise RuntimeError(f"{path.name}: no sheet {sorted(missing)}")
    header, hunted, spain = read_sheet(book[CAPTURES], SPECIES, CAPTURES)
    released_header, released, spain_released = read_sheet(book[RELEASES], {k: SPECIES[k] for k in RELEASED}, RELEASES)
    stray = set(released) - set(hunted)
    if stray:
        raise RuntimeError(f"{RELEASES}: provinces with releases and no captures row {sorted(stray)}")
    return {
        "header": header, "released_header": released_header,
        "provinces": {code: {"name": p["name"], "hunted": p["counts"],
                             "released": released[code]["counts"] if code in released else None}
                      for code, p in sorted(hunted.items())},
        "spain": {"hunted": spain, "released": spain_released},
    }


def same_file(path: Path, sha256: str) -> None:
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha256:
        raise RuntimeError(f"{path.name} has changed (SHA256 {got}, quoted from {sha256}): re-read it and update "
                           "the quote and page in CITATIONS")


class Caza(Source):
    info = SourceInfo(
        id="miteco_caza",
        title=f"Estadística Anual de Caza: captures and releases by province (Anuario de Estadística Forestal {YEAR})",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), from the autonomous "
        "communities' figures",
        homepage=HOMEPAGE,
        # The page states no licence; MITECO's legal notice puts its content under Ley 37/2007 (as especies.py).
        license="Public-sector information, reusable citing the source (Ley 37/2007)",
        description=f"The animals hunted and released in each province, by species, in the hunting workbook of the "
        f"Anuario de Estadística Forestal {YEAR} (linked from {DETAIL_PAGE}); and the lynx (2024) and wolf (2022) "
        "strategies and the statistic's methodology, which the map quotes on what the lynx and the wolf eat, on "
        "hunting figures as indirect indices of prey and on what a capture is.",
        used_for=["Hunting lenses (rabbit, roe deer, wild boar)", "Panel «Cazador y presa»", "Unciv Deer resource"],
    )

    def fetch(self, force=False):
        self.download(XLSX_URL, XLSX_URL.rsplit("/", 1)[1], force=force, expect_binary=True)
        for c in CITATIONS.values():
            self.download(c["url"], c["file"], force=force, expect_binary=True)

    def process(self):
        for c in CITATIONS.values():
            same_file(self.raw_dir / c["file"], c["sha256"])
        data = workbook(self.raw_dir / XLSX_URL.rsplit("/", 1)[1])
        return {
            "vintage": LABEL,
            "_files": [XLSX_URL.rsplit("/", 1)[1], *(c["file"] for c in CITATIONS.values())],
            "year": YEAR, "label": LABEL, "species": list(SPECIES), **data,
            "citations": {k: {f: v for f, v in c.items() if f not in ("sha256", "file")} for k, c in CITATIONS.items()},
        }

