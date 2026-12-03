"""FEGA's two tables of its silos (PDFs) → pipeline/sources/es/data/fega_silos.csv.

Not part of the pipeline (it needs poppler's pdftotext); run it by hand when FEGA publishes a new table
(sources/es/silos.py refuses a cached PDF whose SHA256 is not the one in the CSV's header):

    UV_FROZEN=1 uv run python -m pipeline fetch fega_silos --country es
    mkdir -p /tmp/fega && cp data/raw/fega_silos/*.pdf /tmp/fega/
    for f in /tmp/fega/*.pdf; do pdftotext -layout "$f" "${f%.pdf}.txt"; done
    python3 -I pipeline/sources/es/tools/fega_silos_pdf.py /tmp/fega/CUADRO_RESUMEN_*.txt \\
        /tmp/fega/CUADRO_VENTAS_*.txt pipeline/sources/es/data/fega_silos.csv

Every `X.txt` must sit next to the `X.pdf` it was made from: the CSV's header records the PDF's SHA256.

What it reads (`-layout` text):

* **The units FEGA owns** («Unidades de almacenamiento del FEGA»): one row per unit with its locality, its number of
  silos, a capacity in tonnes for each silo and its plot's surface. A unit of several silos prints one capacity on its
  own row and the others on the lines just above and below it, so each unit takes the capacity-only lines above it
  that no unit before it needed and then the ones below it, until it has one per silo. The plot surface is not kept.
* **The units FEGA sold** («Inmuebles vendidos por el Fondo Español de Garantía Agraria», the first table: the second
  lists plots of land in Granada, not silos, and is left out): the locality, the province (the province name that
  starts nearest to the column's position, as a locality can hold one: «Don Benito Avda Badajoz») and the year of the
  deed (the last date of the row). A row whose buyer is too long goes on to the next line, which holds its dates.
  **The buyer, the way of sale and the price are not written:** several buyers are private people (E467).

Each locality gets the network's Wikidata items it names (CROSSWALK, checked by hand, with its rule written above
it), or none where they cannot be told apart (an empty cell). The checks, any of which stops the script: the silos'
capacities add up to the TOTAL row (146,100 t in February 2026), the silos to its count of silos and the units to its
count of units; every sold row has a date; the sold rows are PRINTED_GAP more than the number printed under the
table; every locality is in CROSSWALK, and a sold row's province is CROSSWALK's.
"""

from __future__ import annotations

import csv
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

PROVINCES = ("ÁLAVA", "ALBACETE", "ALICANTE", "ALMERÍA", "ASTURIAS", "ÁVILA", "BADAJOZ", "BARCELONA", "BURGOS", "CÁCERES",
             "CÁDIZ", "CANTABRIA", "CASTELLÓN", "CIUDAD REAL", "CÓRDOBA", "CUENCA", "GIRONA", "GRANADA", "GUADALAJARA",
             "GUIPÚZCOA", "HUELVA", "HUESCA", "ILLES BALEARS", "JAÉN", "LA CORUÑA", "LA RIOJA", "LAS PALMAS", "LEÓN",
             "LLEIDA", "LUGO", "MADRID", "MÁLAGA", "MURCIA", "NAVARRA", "OURENSE", "PALENCIA", "PONTEVEDRA",
             "SALAMANCA", "SANTA CRUZ DE TENERIFE", "SEGOVIA", "SEVILLA", "SORIA", "TARRAGONA", "TERUEL", "TOLEDO",
             "VALENCIA", "VALLADOLID", "VIZCAYA", "ZAMORA", "ZARAGOZA")
OWNED, SOLD = "propiedad", "vendido"
NUMBER = r"\d{1,3}(?:\.\d{3})*"
SURFACE = rf"{NUMBER},\d\d"
# A unit's row: its locality (with the community and province labels that share its line), silos, the capacity of
# one of them (or none, printed above and below), the plot's surface.
UNIT = re.compile(rf"^(?P<left>.*?\S)\s+(?P<silos>\d{{1,2}})\s+(?:(?P<t>{NUMBER})\s+)?(?P<m2>{SURFACE})\s*$")
CAPACITY_ONLY = re.compile(rf"^(?P<left>.*?)\s(?P<t>{NUMBER})\s*$")  # a capacity on its own (a label may share the line)
TOTAL = re.compile(rf"TOTAL\s+(?P<units>\d+)\s+(?P<silos>\d+)\s+(?P<t>{NUMBER})\s+{SURFACE}")
DATE = re.compile(r"(\d\d)/(\d\d)/(\d{4})")
SOLD_END = re.compile(r"^\s*PARCELA\s*/\s*LOCALIDAD")  # the second table: plots, not silos
SOLD_COUNT = re.compile(r"^\s+(\d+)\s*$")
PROVINCE_COLUMN_TOLERANCE = 6  # the province column's start, ± this many characters
# The table of sold units prints 80 under its 81 dated rows (17 February 2026) and does not say what its 80 counts
# (Used and Luna each have two rows; Luna's are two auctions to different buyers, eight years apart). The script
# stops if the gap changes, so a new table is looked at.
PRINTED_GAP = 1

# FEGA's locality (as the tables print it, accents folded, upper case) → (its province, the Wikidata items of the
# network it names), checked by hand against the items of Red Nacional de Silos y Graneros (E467). A locality gets
# silos (never granaries: FEGA's page calls what it owns and sells silos) only where they can be told apart:
# (1) the only silo of the network in its municipality (P131); (2) a silo whose label names FEGA's place (Selgua,
# Valchillón, Casetas, Zaragoza-Castellón, Osma-La Rasa…), the rest of its municipality's silos then counted without
# it (Monzón); (3) every silo of its municipality when FEGA lists as many there in the same table (Roa, Badajoz: two
# owned; Lerma, Osorno la Mayor: two sold). Otherwise none (Barbastro has three silos in FEGA's table and two in
# Wikidata; Tauste has two and one sale), and the unit stays at the level of its town. Santa Martas (León) is the
# «silo de Santas Martas», the municipality's SIANE and Wikidata name and its only silo; Zaragoza (barrio de Santa Isabel) is the silo «Zaragoza-Barcelona», on the Barcelona road through that barrio
# (41.668 N, 0.834 W in Wikidata). One entry per locality of either table; the script stops on one missing here.
CROSSWALK = {
    # owned, February 2026
    "BARBASTRO": ("HUESCA", ()), "HUESCA": ("HUESCA", ("Q99604251",)), "TAMARITE": ("HUESCA", ()),
    "FERRERUELA DE HUERVA": ("TERUEL", ("Q99948902",)), "BIOTA": ("ZARAGOZA", ("Q99218283",)),
    "DAROCA": ("ZARAGOZA", ("Q99228386",)), "EJEA DE LOS CABALLEROS": ("ZARAGOZA", ()),
    "CASTROJERIZ": ("BURGOS", ("Q99399467",)), "ROA": ("BURGOS", ("Q99438697", "Q99438708")),
    "SANTA MARTAS": ("LEÓN", ("Q99662233",)), "SEPULVEDA": ("SEGOVIA", ("Q99921707",)), "ALIUD": ("SORIA", ("Q99938175",)),
    "COSCURITA": ("SORIA", ("Q99940888",)), "OSMA LA RASA": ("SORIA", ("Q99943025",)),
    "VILLALON DE CAMPOS": ("VALLADOLID", ("Q99193596",)), "AZUAGA": ("BADAJOZ", ()),
    "BADAJOZ CAPITAL": ("BADAJOZ", ("Q99302321", "Q99302330")), "CACERES - CAPITAL": ("CÁCERES", ("Q99454460",)),
    # sold, 2015 to February 2026
    "LA PUEBLA DE HIJAR": ("TERUEL", ("Q99950378",)), "VILLAFRANCA DE LOS BARROS": ("BADAJOZ", ("Q99395041",)),
    "SELGUA": ("HUESCA", ("Q99613463",)), "MONREAL DEL CAMPO": ("TERUEL", ("Q99949669",)),
    "LA PALMA DEL CONDADO": ("HUELVA", ("Q98505052",)), "VALCHILLON": ("CÓRDOBA", ("Q99515018",)),
    "CASPE": ("ZARAGOZA", ("Q99228320",)), "LUNA": ("ZARAGOZA", ("Q99229490",)), "TAUSTE": ("ZARAGOZA", ()),
    "USED": ("ZARAGOZA", ("Q99231653",)), "ZUERA": ("ZARAGOZA", ()),
    "ZARAGOZA (BO SANTA ISABEL)": ("ZARAGOZA", ("Q116480149",)), "MUEL": ("ZARAGOZA", ("Q99229591",)),
    "EL CARPIO": ("CÓRDOBA", ()), "CUELLAR": ("SEGOVIA", ("Q99916392",)), "SANTA CRUZ": ("CÓRDOBA", ("Q99514717",)),
    "QUINTO DE EBRO": ("ZARAGOZA", ("Q99230162",)), "ZARAGOZA CTRR CASTELLON": ("ZARAGOZA", ("Q116479938",)),
    "ANDUJAR": ("JAÉN", ()), "MEDINA DEL CAMPO": ("VALLADOLID", ()),
    "SAN CRISTOBAL DE LA VEGA": ("SEGOVIA", ("Q99920666",)), "EL CUERVO": ("CÁDIZ", ()),
    "LAS CABEZAS DE SAN JUAN": ("SEVILLA", ("Q99931155",)), "MARCHENA": ("SEVILLA", ()), "UTRERA": ("SEVILLA", ()),
    "MALLEN": ("ZARAGOZA", ("Q99229525",)), "PLASENCIA DEL MONTE": ("HUESCA", ("Q99605211",)),
    "TARDIENTA": ("HUESCA", ("Q99614980",)), "MEDINA DE RIOSECO": ("VALLADOLID", ("Q99078320",)),
    "MONTIJO": ("BADAJOZ", ()), "FROMISTA": ("PALENCIA", ()), "MERIDA": ("BADAJOZ", ("Q99377300",)),
    "GALLUR": ("ZARAGOZA", ("Q99229336",)), "LERMA SANTA TERESA": ("BURGOS", ("Q99437890", "Q99437946")),
    "OSORNO LA MAYOR CRRT SANTANDER": ("PALENCIA", ("Q99887770", "Q99887891")),
    "CORCOS TRIGUEROS": ("VALLADOLID", ("Q98974206",)), "VALENCIA DE DON JUAN": ("LEÓN", ("Q99662329",)),
    "CARRION DE LOS CONDES": ("PALENCIA", ()), "OSORNO LA MAYOR CRRT CARRION": ("PALENCIA", ("Q99887770", "Q99887891")),
    "VENTA DE BANOS": ("PALENCIA", ("Q99889074",)), "PENAFIEL": ("VALLADOLID", ()),
    "SAN MARTIN DE RUBIALES": ("BURGOS", ("Q99438722",)), "SORIA": ("SORIA", ("Q99943091",)),
    "MIRANDA DE EBRO": ("BURGOS", ("Q99438467",)), "AREVALO": ("ÁVILA", ()), "PANCORBO": ("BURGOS", ("Q99439568",)),
    "MADRIGAL DE LAS ALTAS TORRES": ("ÁVILA", ()), "ALCANIZ": ("TERUEL", ("Q100146260",)),
    "GRANEN": ("HUESCA", ("Q99604180",)), "MONZON": ("HUESCA", ("Q99604965",)),
    "SANTA EULALIA": ("TERUEL", ("Q99950755",)), "LA ALMOLDA": ("ZARAGOZA", ("Q99215905",)),
    "SAHAGUN DE CAMPOS": ("LEÓN", ("Q99662207",)), "GOMECELLO": ("SALAMANCA", ()),
    "SIMANCAS": ("VALLADOLID", ("Q99096929",)), "BARCIAL DEL BARCO": ("ZAMORA", ("Q99194240",)),
    "BENAVENTE": ("ZAMORA", ()), "TORO": ("ZAMORA", ()), "DON BENITO AVDA BADAJOZ": ("BADAJOZ", ()),
    "LERMA LA BLANCA": ("BURGOS", ("Q99437890", "Q99437946")), "BINEFAR": ("HUESCA", ("Q99591422",)),
    "TRUJILLO": ("CÁCERES", ()), "ABERTURA": ("CÁCERES", ("Q99454897",)),
    "EJEA DE LOS CABALLEROS VIEJO": ("ZARAGOZA", ()), "CANTALAPIEDRA": ("SALAMANCA", ()),
    "ZARAGOZA CASETAS": ("ZARAGOZA", ("Q99228302",)), "AL FARO": ("LA RIOJA", ("Q99674670",)),
    "SANTO DOMINGO DE LA CALZADA": ("LA RIOJA", ("Q99741845",)),
    "VILLAQUIRAN DE LOS INFANTES": ("BURGOS", ("Q99439552",)), "PENARANDA DE BRACAMONTE": ("SALAMANCA", ()),
    "DON BENITO AVDA CONSTITUCION": ("BADAJOZ", ()), "BELCHITE": ("ZARAGOZA", ("Q99217812",)),
    "CARINENA": ("ZARAGOZA", ()), "EPILA": ("ZARAGOZA", ("Q99228740",)), "NAVALCARNERO": ("MADRID", ()),
    "GUADAHORTUNA": ("GRANADA", ("Q99529051",)), "LLERENA": ("BADAJOZ", ("Q99376812",)),
    "ALMAZAN": ("SORIA", ()), "PAREDES DE NAVA": ("PALENCIA", ()),
}


def fold(s: str) -> str:
    """Upper case without accents (FEGA writes «CACERES» and «CÁCERES»; «bº» is «BO»)."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).upper()


def tonnes(s: str) -> int:
    return int(s.replace(".", ""))


def locality(left: str) -> str:
    """The locality that ends `left` (the community and province labels share its line): the longest key of
    CROSSWALK that ends it."""
    f = re.sub(r"\s+", " ", fold(left)).strip()
    found = [k for k in CROSSWALK if f == k or f.endswith(" " + k)]
    if not found:
        raise ValueError(f"locality not in CROSSWALK: {left.strip()!r}")
    return max(found, key=len)


def printed(left: str, key: str) -> str:
    """The locality as FEGA prints it (its accents kept): the end of `left` as long as its folded key."""
    return re.sub(r"\s+", " ", left).strip()[-len(key):]


def read_owned(text: str) -> tuple[list[dict], dict]:
    """(the units, the TOTAL row) of the table of units FEGA owns."""
    units, pending, total = [], [], None
    open_unit = None  # the last unit, while it still needs capacities
    for line in text.splitlines():
        if m := TOTAL.search(line):
            total = {"units": int(m["units"]), "silos": int(m["silos"]), "tonnes": tonnes(m["t"])}
            break
        if m := UNIT.match(line):
            if pending and open_unit:
                raise ValueError(f"capacities {pending} left between two units")
            key = locality(m["left"])
            open_unit = {"locality": key, "name": printed(m["left"], key), "silos": int(m["silos"]), "tonnes": pending}
            pending = []
            if m["t"]:
                open_unit["tonnes"].append(tonnes(m["t"]))
            units.append(open_unit)
            if len(open_unit["tonnes"]) >= open_unit["silos"]:
                open_unit = None
        elif m := CAPACITY_ONLY.match(line):
            if open_unit and len(open_unit["tonnes"]) < open_unit["silos"]:
                open_unit["tonnes"].append(tonnes(m["t"]))
                if len(open_unit["tonnes"]) == open_unit["silos"]:
                    open_unit = None
            else:
                pending.append(tonnes(m["t"]))
    if total is None:
        raise ValueError("no TOTAL row")
    if pending or open_unit:
        raise ValueError(f"capacities left over ({pending}) or a unit short of them ({open_unit})")
    if bad := [u["locality"] for u in units if len(u["tonnes"]) != u["silos"]]:
        raise ValueError(f"units without one capacity per silo: {bad}")
    return units, total


def province_at(line: str, column: int) -> tuple[str, int] | None:
    """(province, its start) of the province name in `line` that starts nearest to `column`, within tolerance."""
    best = None
    for p in PROVINCES:
        for m in re.finditer(rf"(?<!\S){re.escape(p)}(?!\S)", line):
            d = abs(m.start() - column)
            if d <= PROVINCE_COLUMN_TOLERANCE and (best is None or d < best[0]):
                best = (d, p, m.start())
    return (best[1], best[2]) if best else None


def read_sold(text: str) -> tuple[list[dict], int]:
    """(the sold units: locality, province, year of the deed; the count printed under the table)."""
    lines = text.splitlines()
    head = next(k for k, line in enumerate(lines) if "PROVINCIA" in line)
    column = lines[head].index("PROVINCIA")
    rows, count, k = [], None, head + 1
    while k < len(lines):
        line = lines[k]
        if SOLD_END.match(line):
            break
        if m := SOLD_COUNT.match(line):
            count = int(m[1])
            k += 1
            continue
        found = province_at(line, column) if line.strip() else None
        if found and not line.startswith(" "):
            province, start = found
            dates = DATE.findall(line)
            if not dates and k + 1 < len(lines) and lines[k + 1].startswith(" "):
                dates = DATE.findall(lines[k + 1])  # the buyer filled the line; its dates are on the next, indented
                k += 1
            if not dates:
                raise ValueError(f"a sold row without a date: {line.strip()!r}")
            name = re.sub(r"\s+", " ", line[:start]).strip()
            rows.append({"locality": fold(name), "name": name, "province": province,
                         "deed_year": int(dates[-1][2])})
        k += 1
    if count is None:
        raise ValueError("no count under the table of sold units")
    return rows, count


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(args: list[str]) -> None:
    owned_txt, sold_txt, dest = map(Path, args)
    units, total = read_owned(owned_txt.read_text(encoding="utf-8"))
    sold, printed = read_sold(sold_txt.read_text(encoding="utf-8"))
    errors = []
    if sum(sum(u["tonnes"]) for u in units) != total["tonnes"]:
        errors.append(f"capacities add up to {sum(sum(u['tonnes']) for u in units)}, TOTAL says {total['tonnes']}")
    if sum(u["silos"] for u in units) != total["silos"]:
        errors.append(f"{sum(u['silos'] for u in units)} silos, TOTAL says {total['silos']}")
    if len(units) != total["units"]:
        errors.append(f"{len(units)} units, TOTAL says {total['units']}")
    if len(sold) - printed != PRINTED_GAP:
        errors.append(f"{len(sold)} sold rows and {printed} printed under the table: the gap is no longer {PRINTED_GAP}")
    if missing := sorted({r["locality"] for r in sold} - set(CROSSWALK)):
        errors.append(f"localities not in CROSSWALK: {missing}")
    if wrong := [r["locality"] for r in sold if r["locality"] in CROSSWALK and CROSSWALK[r["locality"]][0] != r["province"]]:
        errors.append(f"sold rows whose province is not CROSSWALK's: {wrong}")
    if errors:
        sys.exit("checks failed:\n  " + "\n  ".join(errors))
    pdfs = [p.with_suffix(".pdf") for p in (owned_txt, sold_txt)]
    if missing := [p.name for p in pdfs if not p.exists()]:
        sys.exit(f"no PDF beside {missing}: the CSV records each PDF's SHA256")
    with open(dest, "w", newline="", encoding="utf-8") as f:
        f.write("# FEGA (Fondo Español de Garantía Agraria): the storage units it owns and those it sold; read by "
                "tools/fega_silos_pdf.py.\n# capacity_t: one figure per silo, ';' between them (owned only). "
                "deed_year: the year of the deed (sold only). qids: the network's Wikidata items the unit is, checked "
                "by hand (CROSSWALK); empty where they cannot be told apart. locality: as FEGA prints it.\n"
                "# No buyer, way of sale or price: several buyers are private people.\n"
                f"# total: units={total['units']} silos={total['silos']} tonnes={total['tonnes']}\n"
                f"# printed under the table of sold units: {printed}\n")
        for p in pdfs:
            f.write(f"# file={p.name} sha256={sha256(p)}\n")
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["list", "locality", "province", "silos", "capacity_t", "deed_year", "qids"])
        for u in units:
            province, qids = CROSSWALK[u["locality"]]
            w.writerow([OWNED, u["name"], province, u["silos"], ";".join(map(str, u["tonnes"])), "", ";".join(qids)])
        for r in sold:
            w.writerow([SOLD, r["name"], r["province"], "", "", r["deed_year"], ";".join(CROSSWALK[r["locality"]][1])])
    print(f"{len(units)} units owned ({total['silos']} silos, {total['tonnes']} t), {len(sold)} sold → {dest}")


if __name__ == "__main__":
    main(sys.argv[1:])
