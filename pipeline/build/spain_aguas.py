"""aguas.json: the official 2025 class of every bathing-water sampling point, for the lens «Agua de baño»
(web/js/ext/aguas) and the nearest excellent sea water of «¿A cuánto la playa?» (DECISIONS A172, E457-E460, F169).

* **The class** is the Ministerio de Sanidad's, read from its national report (sources/es/aguas_bano.py): RD
  1341/2007 takes the 90th or 95th percentile of four seasons of samples, and only two of those seasons are published,
  so it is cited, never recomputed (A172). RULES gives the rule as the cited formula.
* **Placement** (E458), the chimneys' rule (spain_chimeneas, E302): a point keeps the position the ministry's samples
  workbook publishes only when it lies within MUNI_KM of the SIANE outline of the municipality its PM EUROSTAT code
  names (a code of a municipality merged since takes the one it merged into, municipios_cambios.csv; any other code
  SIANE does not have, as Balanegra's «04999», takes the one municipality of the point's name in the province). Its hex is the climate stations' (spain_clima.station_cell). A point without coordinates in either
  workbook or with an impossible latitude (four 2025 rows lost their decimal point) is «coords», one the Canary inset
  box hides «inset», one off its municipality «municipality», one off the land of its province «province»: all are
  listed in `unplaced` and never moved to a guessed place.
* **Nearest** (E459): for every land hex, the nearest placed point of any class and the nearest placed sea point
  classed «excelente», great-circle km from the hex centre to the published lon/lat, whole km. Found with
  spain_playa.SegmentIndex on zero-length segments in spain_playa.planes() (the Canaries in their own plane).
* **The change from 2024** (E460): the 2024 report has no codes; its rows are joined to the 2024 workbook by
  municipality and point name (sources/es/aguas_bano.join_2024). A point the join misses has no 2024 class.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from ..core.geo import haversine_km
from ..core.hexgrid import HexGrid
from ..core.lang import Text, tr
from ..core.store import interim_dir, load_interim, load_interim_payload, web_dir as store_web_dir, write_web
from ..countries import active
from ..sources.es.aguas_bano import CLASSES, ID as SOURCE, SEASON
from .spain_chimeneas import MUNI_KM, Towns, fits
from .spain_clima import STATION_KM, station_cell
from .spain_playa import CANARIAS_LON, SegmentIndex, planes
from .spain_rutas import place_name
from .spain_trabajo import load_changes
from .texts_es import vintage

REQUIRES = ["_world", "siane", SOURCE]
FILE = "aguas.json"
PRODUCES = [FILE]
COUNTRIES = ("es",)

VERSION = 1
KINDS = ("M", "C")  # sea, inland: kind 0 and 1 in the file
GZIP_BUDGET = 120_000
MAX_UNPLACED = 0.01  # check(): at most this share of the points off the map
MIN_JOIN = 0.97  # check(): the 2024 name join must match at least this share of the 2024 report's rows
BRUTE_HEXES = 50  # check(): hexes whose nearest point is checked against every point
LAT_RANGE = (27.0, 44.5)  # Spain's latitudes, the Canaries to Estaca de Bares: a latitude outside is not usable
WORST = (3, 2, 1, 0)  # classes from worst to best; «sin clasificar» (4) only when a hex has nothing else

# The class names of the data texts (the Novedades item); the lens's names and colours are the web's
# (web/js/ext/aguas/model.js, web/js/i18n/*/aguas.js).
NAMES = {"excelente": tr("Excelente", "Excellent"), "buena": tr("Buena", "Good"),
         "suficiente": tr("Suficiente", "Sufficient"), "insuficiente": tr("Insuficiente", "Poor"),
         "sin_clasificar": tr("Sin clasificar", "Not classified")}
# RD 1341/2007, Anexo I (BOE-A-2007-18581): UFC or NMP per 100 ml, and the percentile of Anexo II each class uses.
THRESHOLDS = {
    "sea": {"excelente": {"ie": 100, "ec": 250, "p": 95}, "buena": {"ie": 200, "ec": 500, "p": 95},
            "suficiente": {"ie": 185, "ec": 500, "p": 90}},
    "inland": {"excelente": {"ie": 200, "ec": 500, "p": 95}, "buena": {"ie": 400, "ec": 1000, "p": 95},
               "suficiente": {"ie": 330, "ec": 900, "p": 90}},
}
# The panel's links under the rule (short labels: a bare URL would make the panel scroll sideways on a phone).
LINKS = [
    {"label": tr("Texto del RD 1341/2007 (BOE)", "Text of RD 1341/2007 (BOE)"),
     "url": "https://www.boe.es/buscar/act.php?id=BOE-A-2007-18581"},
    {"label": tr("Criterios de la Bandera Azul de 2024 (PDF)", "2024 Blue Flag criteria (PDF)"),
     "url": "https://static1.squarespace.com/static/55371ebde4b0e49a1e2ee9f6/t/65cdeaee3c0cee32bf475dd2/"
            "1707993840562/Beach+Criteria+and+Explanatory+Notes+2024.pdf"},
]

RULE = tr(
    "La nota la pone el Ministerio de Sanidad con el RD 1341/2007 (Directiva 2006/7/CE) y las muestras de las "
    f"temporadas 2022 a {SEASON}. De cada punto toma los logaritmos en base 10 de los enterococos intestinales y de "
    "Escherichia coli, su media μ y su desviación típica σ; con ellas calcula el percentil 95 = antilog(μ + 1,65σ) y el "
    "percentil 90 = antilog(μ + 1,282σ) (Anexo II), y los compara con los límites del Anexo I. Hacen falta al menos 16 "
    "muestras en las cuatro temporadas, o 12 cuando la temporada dura ocho semanas o menos o el agua está en una zona de "
    "acceso limitado (artículo 11.3 y Anexo IV). Las muestras de 2022 y 2023 no están publicadas, así que este mapa cita "
    "la nota del Ministerio y no la recalcula.",
    "The Ministry of Health sets the class under RD 1341/2007 (Directive 2006/7/EC) from the samples of the 2022 to "
    f"{SEASON} seasons. For each point it takes the base-10 logarithms of the intestinal enterococci and Escherichia coli "
    "counts, their mean μ and standard deviation σ; from them it works out the 95th percentile = antilog(μ + 1.65σ) and "
    "the 90th percentile = antilog(μ + 1.282σ) (Annex II), and compares them with the limits of Annex I. At least 16 "
    "samples over the four seasons are needed, or 12 when the season lasts eight weeks or less or the water is in an "
    "area of limited access (article 11.3 and Annex IV). The 2022 and 2023 samples are not published, so this map "
    "cites the Ministry's class and does not recompute it.",
)
DESCRIPTION = tr(
    f"La nota oficial de {SEASON} de cada punto donde Sanidad vigila el agua de baño, en el mar y en ríos, embalses y "
    "lagos: excelente, buena, suficiente, insuficiente o sin clasificar. Cada punto está donde lo publica el "
    "Ministerio. Un hexágono toma la peor nota de sus puntos; uno sin puntos se queda en blanco y, al pasar el ratón, "
    "dice el punto más cercano.",
    f"The official {SEASON} class of every point where the Ministry of Health monitors bathing water, at sea and in "
    "rivers, reservoirs and lakes: excellent, good, sufficient, poor or not classified. Each point sits where the "
    "Ministry publishes it. A hex takes the worst class of its points; one without points stays blank and its tooltip "
    "names the nearest point.",
)
NOTE = tr(
    "Que un hexágono tome la peor nota de sus puntos es una convención de este mapa, no del Ministerio; un punto sin "
    "clasificar solo cuenta si el hexágono no tiene otro. Los colores también son del mapa. Es la calidad "
    "microbiológica del agua en temporada de baño, no la de la arena ni los servicios de la playa. Los criterios de la "
    "Bandera Azul de 2024 piden, en los países de la Unión Europea, que la playa candidata tenga el agua clasificada "
    "como «Excelente» (criterio 10). El reparto entre mar y aguas interiores es el del Ministerio, que cuenta como "
    "marítimas las aguas costeras y las de transición (informe de 2025, página 28), las de cerca de las desembocaduras, "
    "en parte saladas (Directiva 2000/60/CE, artículo 2.6). Por eso el filtro Mar enseña algunos puntos de ríos.",
    "A hex taking the worst class of its points is this map's convention, not the Ministry's; an unclassified point "
    "only counts when the hex has no other. The colours are the map's too. This is the microbiological quality of the "
    "water in the bathing season, not that of the sand or the beach's services. The 2024 Blue Flag criteria say: "
    "“For EU countries implementing the Blue Flag, it is imperative that an applicant beach is classified as having "
    "‘Excellent’ water quality” (criterion 10). The split between sea and inland water is the Ministry's: it counts "
    "coastal and transitional waters as sea (2025 report, page 28), and transitional waters are those near river "
    "mouths, partly saline (Directive 2000/60/EC, article 2(6)). That is why the Sea filter shows some river points.",
)
# Added to the description for the municipalities none of whose points has a land hex of its province within STATION_KM
# (Formentera: the grid has no hex on the island, and Ibiza's nearest is 19 to 30 km from its beaches).
NO_HEX = tr(
    " Los puntos de {places} no están en el mapa: el hexágono de tierra de su provincia más cercano queda a más de "
    "{km} km, así que el panel los pone en la lista «Fuera del mapa».",
    " The bathing points in {places} are not on the map: the nearest land hex of their province is more than {km} km "
    "away, so the panel lists them under “Off the map”.",
)
POSITION = tr(
    f"La posición es la que publica el Ministerio en sus muestras de {SEASON} (o de {SEASON - 1}, si el punto no tiene "
    f"muestras de {SEASON}), y solo se usa si cae dentro del municipio del código del punto o a menos de {MUNI_KM:g} km "
    "de su término. Los demás quedan fuera del mapa y el panel los nombra.",
    f"The position is the one the Ministry publishes with its {SEASON} samples (or {SEASON - 1}'s, when the point has "
    f"no {SEASON} samples), used only when it falls inside the municipality of the point's code or less than "
    f"{MUNI_KM:g} km outside it. The rest are left off the map and the panel names them.",
)


# --- names ---------------------------------------------------------------------------------------------------------

JOINS = {"de", "del", "dels", "des", "y", "i", "e", "en", "da", "do", "das", "dos", "na", "d"}  # always low after the first word
# Low only after one of JOINS. The Galician articles (O, A, Os, As) are left out: they are part of the place's name
# («Isla de A Toxa», «Rio Tambre O Pino»).
ARTICLES = {"el", "la", "los", "las", "els", "les", "es", "sa", "ses", "s", "l"}
PM_TAG = re.compile(r"\s*\bPM(\d+)\s*$")
# The article the Ministry writes after a word, as the INE writes a municipality: «PLAYA CANTERAS (LAS)», «PINO (O)».
TAIL_ARTICLE = re.compile(r"^(?P<head>.*?) \((?P<art>el|la|los|las|o|a|os|as)\)(?P<tail>.*)$", re.I)
NUMERAL = re.compile(r"\d+")


def fold(word: str) -> str:
    """A word to compare: upper case, without accents («García» and «GARCIA» meet)."""
    return "".join(ch for ch in unicodedata.normalize("NFD", word) if not unicodedata.combining(ch)).upper()


def without_municipality(name: str, municipality: str | None, inland: bool = False) -> str:
    """The name without the municipality the Ministry ends it with, since the map always shows the municipality beside
    it: an inland name's («EMBALSE SAN JUAN SAN MARTÍN DE VALDEIGLESIAS», «RIO JERTE NAVACONCEJO 03»), a beach's only
    after a dash («PLAYA LOURIDO - MUXIA»; «PLAYA CALA SANTANYÍ» is the cove's name). Kept whole when less than two
    words would be left, or the last of them a preposition or an article («EMBALSE DE BORNOS»)."""
    if not municipality:
        return name
    words, tail = name.split(" "), fold(municipality).split()
    num = 1 if NUMERAL.fullmatch(words[-1]) else 0
    end = len(words) - num
    head = words[:max(0, end - len(tail))]
    if [fold(w) for w in words[len(head):end]] != tail:
        return name
    dash = bool(head) and head[-1] == "-"
    if not (inland or dash):
        return name
    if dash:
        head.pop()
    if len(head) < 2 or head[-1].lower() in JOINS | ARTICLES:
        return name
    return " ".join(head + words[end:])


def article_first(name: str, municipality: str | None, inland: bool = False) -> str:
    """A trailing article moved to the front of the words it belongs to: the municipality's, when the name ends with
    it and the municipality has that article («RIO TAMBRE PINO (O)» in «Pino (O)» → «RIO TAMBRE O PINO»), otherwise,
    at sea, the words after the first, the kind of water («PLAYA CANTERAS (LAS)» → «PLAYA LAS CANTERAS», «PLAYA POZO
    (EL)-EL VIEJO» → «PLAYA EL POZO-EL VIEJO»). An inland name whose article is not its municipality's stays as
    written: the words it belongs to are not known."""
    m = TAIL_ARTICLE.match(name)
    if not m:
        return name
    head, art, tail = m["head"].split(" "), m["art"], m["tail"]
    own = re.fullmatch(r"(?P<stem>.+) \((?P<art>[^)]+)\)", municipality or "")
    stem = own["stem"] if own and fold(own["art"]) == fold(art) else ""
    n = len(stem.split())
    if stem and n <= len(head) and [fold(w) for w in head[-n:]] == fold(stem).split():
        at = len(head) - n
    elif len(head) >= 2 and not inland:
        at = 1
    else:
        return name
    return " ".join(head[:at] + [art] + head[at:]) + tail


def display(name: str, municipality: str | None = None, inland: bool = False) -> str:
    """A point name as the visitor reads it: without the PM tag that ends every name («PM1»), the spacing round a
    bracket mended («D'ALBERCUIX( PORT» → «d'Albercuix (Port»), without the municipality it ends with
    (without_municipality), a trailing article put first (article_first), and, when the report writes it in capitals,
    with capitals at its words: prepositions and conjunctions low after the first word («de», the Catalan «i» between
    two words), an article low only after one of them («de la», but «Playa El Palmer», «Es Pujols»), roman numerals as
    written («Playa del Muntanyar I», «Troya I (Américas I)»). The spelling is the Ministry's («Rio»). `municipality`
    is the Ministry's name for the point's municipality, the INE's way («Robledo (El)»), and `inland` says the point
    is not at sea."""
    name = PM_TAG.sub("", name)
    name = " ".join(re.sub(r"\s*\(\s*", " (", re.sub(r"\s*\)", ")", name)).split())
    name = article_first(without_municipality(name, municipality, inland), municipality, inland)
    if name != name.upper():
        return name
    parts = re.split(r"(\s+|-|/|\(|\)|')", name)
    words = [k for k, w in enumerate(parts) if w.strip() and w not in "-/()'"]
    out, prev = [], ""
    for k, word in enumerate(parts):
        low = word.lower()
        if k not in words:
            out.append(word)
            continue
        after = next((p for p in parts[k + 1:] if p.strip()), None)
        if word == "I" and k != words[0] and after is not None and after not in "()":
            out.append("i")  # «Platjola i el Morer»: a conjunction between two words, not «Troya I (»
        elif re.fullmatch(r"[IVX]+|\d\w*", word):
            out.append(word)
        elif k != words[0] and (low in JOINS or low in ARTICLES and prev in JOINS):
            out.append(low)
        else:
            out.append(word[:1] + word[1:].lower())
        prev = low
    return "".join(out)


def point_names(points: dict[str, dict]) -> dict[str, str | Text]:
    """{code: the name the map shows}: display(), and «, punto 2» when another point of the same municipality reads the
    same without its PM tag (Los Urrutias PM1 and PM2)."""
    shown = {c: display(p["name"], p.get("municipality_name"), p.get("kind") == "C") for c, p in points.items()}
    same = Counter((p.get("municipality"), shown[c]) for c, p in points.items())
    out = {}
    for c, p in points.items():
        m = PM_TAG.search(p["name"])
        out[c] = (tr("{name}, punto {n}", "{name}, point {n}").format(name=shown[c], n=int(m.group(1)))
                  if m and same[p.get("municipality"), shown[c]] > 1 else shown[c])
    return out


# --- placement -----------------------------------------------------------------------------------------------------

def merged_into() -> dict[str, str]:
    """{old INE code: its one successor} for the municipalities merged or recoded since (municipios_cambios.csv, E144):
    the Ministry still codes Cotobade's points 36012, a part of Cerdedo-Cotobade (36902) since 2016."""
    return {c.codigo: c.destino[0] for c in load_changes() if c.tipo in ("fusion", "recodificacion")
            and len(c.destino) == 1}


MERGED = merged_into()


def municipality_of(p: dict, towns: Towns) -> str | None:
    """The SIANE municipality of a point: its code's, or the one it merged into, or, when SIANE has none of those, the
    one municipality of the point's name in the code's province (Balanegra's points carry «04999»)."""
    code = p.get("municipality")
    for c in (code, MERGED.get(code)):
        if c and c in towns.munis.shape:
            return c
    if code and p.get("municipality_name"):
        return towns.find(p["municipality_name"], code[:2])
    return None


def usable(p: dict) -> bool:
    """A latitude Spain can have and a longitude at all; a wrong longitude ends off its municipality."""
    lat, lon = p.get("lat"), p.get("lon")
    return lat is not None and lon is not None and LAT_RANGE[0] <= lat <= LAT_RANGE[1] and -180 <= lon <= 180


def place(points: dict[str, dict], proj, grid: HexGrid, owner: list[int], provinces: list[str],
          towns: Towns) -> tuple[dict, dict]:
    """({code: (x, y, cell, municipality)} for the points the map shows, {code: why} for the others (E458)."""
    out, off = {}, {}
    for code, p in points.items():
        if not usable(p):
            off[code] = "coords"
            continue
        if proj.occluded(p["lon"], p["lat"]):
            off[code] = "inset"
            continue
        muni = municipality_of(p, towns)
        if muni is None or towns.munis.outside_km(muni, (p["lon"], p["lat"])) > MUNI_KM:
            off[code] = "municipality"
            continue
        x, y = proj(p["lon"], p["lat"])
        province = muni[:2]
        cell = station_cell(grid, owner, x, y, provinces.index(province)) if province in provinces else -1
        if fits(grid, owner, provinces, province, x, y, cell):
            out[code] = (x, y, cell, muni)
        else:
            off[code] = "province"
    return out, off


def worst(classes) -> int | None:
    """The worst class index of a hex's points; «sin clasificar» only when that is all there is (E457)."""
    have = set(classes)
    return next((c for c in WORST if c in have), 4 if have else None)


# --- nearest -------------------------------------------------------------------------------------------------------

def nearest(centres: list[tuple[float, float]], targets: list[tuple[float, float]]) -> list[tuple[int, float] | None]:
    """For each lon/lat centre, (index in targets, great-circle km) of the nearest target, found in the equal-area
    plane of its side of CANARIAS_LON (spain_playa.planes()): the Canaries' hexes among the Canaries' points, the
    rest among the rest. None when its side has no target."""
    main, canarias = planes()
    sides = {}
    for west in (False, True):
        ids = [k for k, (lon, _) in enumerate(targets) if (lon < CANARIAS_LON) == west]
        proj = canarias if west else main
        segs = [(proj(*targets[k]),) * 2 for k in ids]
        sides[west] = (proj, ids, SegmentIndex(segs) if ids else None)
    out = []
    for c in centres:
        proj, ids, index = sides[c[0] < CANARIAS_LON]
        hit = index.nearest(*proj(*c)) if index else None
        out.append(None if hit is None else (ids[hit[1]], haversine_km(c, targets[ids[hit[1]]])))
    return out


def near_arrays(found, cells: list[int], size: int) -> dict:
    point, km = [None] * size, [None] * size
    for c, hit in zip(cells, found):
        if hit is not None:
            point[c], km[c] = hit[0], round(hit[1])
    return {"point": point, "km": km}


# --- build ---------------------------------------------------------------------------------------------------------

def totals_doc(rows: list[dict]) -> dict:
    """The report's figures: each season's classes at sea and inland (the season's column of Tablas 44 and 42, which
    the PDF tool checked against Tabla 39 and Tablas 37/38) and the evolution of the total since 2015 (Tabla 40), from
    the interim's rows of aguas_bano_totales.csv."""
    years = sorted({r["year"] for r in rows if not r["community"]})
    nat = {(r["year"], r["scope"], r["class"]): r["count"] for r in rows if not r["community"]}
    out = {str(y): {s: {c: nat[y, s, c] for c in CLASSES} for s in ("sea", "inland")} for y in (SEASON - 1, SEASON)}
    out["evolution"] = {"years": years, **{c: [nat[y, "total", c] for y in years] for c in CLASSES}}
    return out


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload(SOURCE)
    src = payload["data"]
    proj = active().world_projection(world)
    grid = HexGrid(**world["grid"])
    owner, provinces = world["owner"], world["states"]
    siane = load_interim("siane")
    towns = Towns(siane["municipalities"])
    prov_names = {p["fips"]: p["name"] for p in siane["provinces"]}
    points = src["points"]
    names = point_names(points)
    placed, off = place(points, proj, grid, owner, provinces, towns)
    cls = {c: k for k, c in enumerate(CLASSES)}
    places: list[str] = []
    place_of: dict[str, int] = {}

    def place_index(muni: str) -> int:
        if muni not in place_of:
            place_of[muni] = len(places)
            places.append(place_name(towns.munis.name[muni], prov_names[muni[:2]]))
        return place_of[muni]

    codes = sorted(placed)
    cols = {k: [] for k in ("code", "name", "municipality", "kind", "x", "y", "cell", "class", "class_2024", "samples",
                            "first", "last")}
    for code in codes:
        p, (x, y, cell, muni) = points[code], placed[code]
        for k, v in (("code", code), ("name", names[code]), ("municipality", place_index(muni)),
                     ("kind", KINDS.index(p["kind"])), ("x", round(x, 2)), ("y", round(y, 2)), ("cell", cell),
                     ("class", cls[p["class_2025"]]),
                     ("class_2024", cls[p["class_2024"]] if p["class_2024"] else None),
                     ("samples", p["n_samples"]), ("first", p["first"]), ("last", p["last"])):
            cols[k].append(v)
    unplaced = []
    for code in sorted(off):
        p = points[code]
        muni = municipality_of(p, towns)
        where = (place_name(towns.munis.name[muni], prov_names[muni[:2]]) if muni else p["municipality_name"])
        unplaced.append({"code": code, "name": names[code], "municipality": where,
                         "kind": KINDS.index(p["kind"]), "class": cls[p["class_2025"]], "why": off[code]})
        print(f"    unplaced ({off[code]}): {code} {p['name']} ({p['municipality_name']}) at {p['lat']}, {p['lon']}")
    placed_munis = {m for *_, m in placed.values()}
    no_hex = sorted({u["municipality"] for u in unplaced if u["why"] == "province"
                     and municipality_of(points[u["code"]], towns) not in placed_munis})
    description = DESCRIPTION
    if no_hex:
        description += NO_HEX.format(km=f"{STATION_KM:g}", places=tr(" y ".join(no_hex), " and ".join(no_hex)))
    land = [c for c in range(grid.size) if owner[c] >= 0]
    centres = [proj.inverse(*grid.center(*grid.col_row(c))) for c in land]
    lonlat = [(points[c]["lon"], points[c]["lat"]) for c in codes]
    near = near_arrays(nearest(centres, lonlat), land, grid.size)
    sea_ex = [k for k, c in enumerate(codes) if points[c]["kind"] == "M" and points[c]["class_2025"] == "excelente"]
    found = [None if h is None else (sea_ex[h[0]], h[1]) for h in nearest(centres, [lonlat[k] for k in sea_ex])]
    near_sea = near_arrays(found, land, grid.size)
    counts = Counter(points[c]["class_2025"] for c in points)
    print(f"    {len(codes)} points in {len(set(cols['cell']))} hexes, {len(unplaced)} unplaced; "
          + ", ".join(f"{c} {counts[c]}" for c in CLASSES)
          + f"; 2024 class for {sum(v is not None for v in cols['class_2024'])}")
    write_web(FILE, {
        "version": VERSION, "season": SEASON, "vintage": vintage(payload["vintage"]), "sources": [SOURCE],
        "classes": list(CLASSES),
        "points": cols, "places": places, "unplaced": unplaced,
        "near": near, "near_excellent_sea": near_sea,
        "totals": totals_doc(src["totals"]),
        "rules": {"thresholds": THRESHOLDS, "text": RULE, "position": POSITION, "links": LINKS,
                  "muni_km": MUNI_KM, "station_km": STATION_KM},
        "description": description, "note": NOTE,
    })


# --- check ---------------------------------------------------------------------------------------------------------

def brute(doc: dict, grid: HexGrid, proj, cell: int, only=None) -> float | None:
    """The great-circle km from a hex centre to its nearest point (of `only`, indices), every point tried."""
    pts = doc["points"]
    ids = range(len(pts["code"])) if only is None else only
    c = proj.inverse(*grid.center(*grid.col_row(cell)))
    west = c[0] < CANARIAS_LON
    lonlat = {k: proj.inverse(pts["x"][k], pts["y"][k]) for k in ids}
    km = [haversine_km(c, ll) for k, ll in lonlat.items() if (ll[0] < CANARIAS_LON) == west]
    return min(km, default=None)


def check(web_dir) -> list[tuple[str, str]]:
    """aguas.json against the report and the map: as many points per class, placed and unplaced, as the 2025 sea and
    inland totals (Tablas 42 and 44); Tabla 40's total the sum of those two, 2025 and 2024; (with the interims at hand)
    the communities of Tablas 37 and 38 adding up to them; every placed
    point on land of its province and within STATION_KM of its hex, and (with the interims at hand) within MUNI_KM of
    its municipality; at most MAX_UNPLACED off the map; the 2024 join over MIN_JOIN; `near` never under the true
    nearest point (BRUTE_HEXES hexes, every point tried); the gzip size within GZIP_BUDGET. WARN when the ministry's
    page lists a newer data year."""
    web_dir = Path(web_dir)
    path, world_path = web_dir / FILE, web_dir / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else {}
    if world.get("country", {}).get("id") not in (None, "es") and not path.exists():
        return []
    if not path.exists():
        return [("NOTE", f"{FILE}: missing (the bathing-water lens is off)")]
    doc = json.loads(path.read_text())
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    fips = [s["fips"] for s in world["states"]]
    pts, n = doc["points"], len(doc["points"]["code"])
    bad, lines = [], []
    if any(len(v) != n for v in pts.values()):
        bad.append("point columns of different lengths")
    tot = doc["totals"]
    for year, key in ((doc["season"], "class"), (doc["season"] - 1, None)):
        want = {c: tot[str(year)]["sea"][c] + tot[str(year)]["inland"][c] for c in CLASSES}
        if key:
            have = Counter(CLASSES[v] for v in pts[key]) + Counter(CLASSES[u["class"]] for u in doc["unplaced"])
            if any(have[c] != want[c] for c in CLASSES):
                bad.append(f"{year}: classes {dict(have)}, the report's {want}")
        evo = tot["evolution"]
        col = evo["years"].index(year)
        if any(evo[c][col] != want[c] for c in CLASSES):
            bad.append(f"{year}: Tabla 40 (total) is not Tabla 42 (inland) plus Tabla 44 (sea)")
    if len(doc["unplaced"]) > MAX_UNPLACED * (n + len(doc["unplaced"])):
        bad.append(f"{len(doc['unplaced'])} points unplaced, over {MAX_UNPLACED:.0%}")
    own = web_dir.resolve() == store_web_dir().resolve()
    stray = []
    for k in range(n):
        c = pts["cell"][k]
        if not (0 <= c < len(owner) and owner[c] >= 0) or math.dist(
                (pts["x"][k], pts["y"][k]), grid.center(*grid.col_row(c))) > STATION_KM:
            stray.append(pts["code"][k])
    if stray:
        bad.append(f"{len(stray)} points off land or over {STATION_KM:g} km from their hex ({', '.join(stray[:6])})")
    interims = own and all((interim_dir() / f"{x}.json").exists() for x in ("_world", "siane", SOURCE))
    if interims:
        src = load_interim(SOURCE)
        iw = load_interim("_world")
        proj = active().world_projection(iw)
        towns = Towns(load_interim("siane")["municipalities"])
        far, other = [], []
        for k, code in enumerate(pts["code"]):
            p = src["points"][code]
            muni = municipality_of(p, towns)
            if muni is None or towns.munis.outside_km(muni, (p["lon"], p["lat"])) > MUNI_KM:
                far.append(code)
            if fips[owner[pts["cell"][k]]] != muni[:2] if muni else True:
                other.append(code)
        if far:
            bad.append(f"{len(far)} points over {MUNI_KM:g} km from their municipality ({', '.join(far[:6])})")
        if other:
            bad.append(f"{len(other)} points on a hex of another province ({', '.join(other[:6])})")
        for year in (doc["season"], doc["season"] - 1):
            for scope in ("sea", "inland"):
                by_ccaa = Counter()
                for r in src["totals"]:
                    if r["community"] and r["year"] == year and r["scope"] == scope:
                        by_ccaa[r["class"]] += r["count"]
                if any(by_ccaa[c] != tot[str(year)][scope][c] for c in CLASSES):
                    bad.append(f"{year} {scope}: the communities of Tablas 37/38 {dict(by_ccaa)}, Tablas 42/44 "
                               f"{tot[str(year)][scope]}")
        join = src["join_2024"]
        if join["matched"] < MIN_JOIN * join["rows"]:
            bad.append(f"the 2024 join matched {join['matched']} of {join['rows']} rows, under {MIN_JOIN:.0%}")
        if src["latest_published"] > doc["season"]:
            lines.append(("WARN", f"{FILE}: the ministry lists data of {src['latest_published']}, the map has "
                                  f"{doc['season']}: fetch and re-read the report"))
        land = [c for c in range(grid.size) if owner[c] >= 0]
        step = max(1, len(land) // BRUTE_HEXES)
        sea_ex = [k for k in range(n) if pts["kind"][k] == 0 and pts["class"][k] == 0]
        for c in land[::step][:BRUTE_HEXES]:
            for key, only in (("near", None), ("near_excellent_sea", sea_ex)):
                true = brute(doc, grid, proj, c, only)
                got = doc[key]["km"][c]
                if true is not None and (got is None or got < round(true) - 1 or got > round(true) + 1):
                    bad.append(f"{key} of hex {c}: {got} km, the nearest point is {true:.1f} km away")
    size = len(gzip.compress(path.read_bytes(), 9))
    if size > GZIP_BUDGET:
        bad.append(f"{size / 1e3:.0f} kB gzipped, over {GZIP_BUDGET / 1e3:.0f} kB")
    if bad:
        return [("FAIL", f"{FILE}: " + "; ".join(bad[:8]))]
    if not interims:
        lines.append(("NOTE", f"{FILE}: interims not at hand, municipalities, join and nearest not checked"))
    return lines + [("PASS", f"{FILE}: {n} points on their province's land, {len(doc['unplaced'])} unplaced, classes "
                             f"as the report's Tablas 37/38, 40, 42 and 44, nearest checked on {BRUTE_HEXES} hexes, "
                             f"{size / 1e3:.0f} kB gzipped")]
