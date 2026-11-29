"""Road traffic counts by stretch of road: the Ministry's Mapa de Tráfico (the Red de Carreteras del Estado) and the
Gobierno de Navarra's counts, both for 2024 (DECISIONS F65, F66).

**mapa_trafico.** The "Descargar capas" button of the Ministry's viewer (mapadetrafico.transportes.gob.es) returns a
zip of shapefiles: the stretches of the state network with their IMD (intensidad media diaria: vehicles on an average
day) in total, light (under 6 m) and heavy (over 6 m), and the counting stations. The stretches are PolylineZ in ETRS89
/ UTM 30N with a UTF-8 table.

The server answers only a browser's User-Agent with a Referer from its viewer (403 otherwise, HEAD too), and serves
the year in the `Report-Year` request header: fetch pins YEAR and process refuses a zip whose layer is not named for
it. A stretch with a blank IMD (Ceuta, Melilla and two stretches of the A-7) has no count: it is kept as null, never 0.
The station code is province-number-type, and its last digit is the station's type (§4.2 of the Ministry's Criterios
técnicos del Mapa de Tráfico 2024: 0 permanent, 1 primary, 2 secondary, 3 coverage, 4 toll motorway, 5
semi-permanent). The licence (transportes.gob.es/ministerio/aviso-legal) asks to cite the source with ATTRIBUTION and
give the date of the last update: the date of the layer in the zip.

**aforos_navarra.** Navarra's roads are not the State's: IDENA's WFS layer INFRAE_Lin_AforoTrafico_DT (CC BY 4.0)
has the counts of the foral network by stretch, for 2024 and 2025 in one layer (FECHADATE). Only YEAR's rows are
kept, and only the network that plays the State's role elsewhere (NETWORK: autopistas, autovías, vías desdobladas,
carreteras de altas prestaciones and the red de interés general, the codes of IDENA's road axis layer
INFRAE_Lin_CtraEje); the regional (ICF) and local (L) roads are dropped, as other provinces' are not in the state map.
The 2025 rows hold the pk in LONGITUD, so the length is GEOM_LONG (metres) for all. The layer does not say what a heavy
vehicle (IMDPESADOS) is, nor does its WFS schema: Navarra's heavy vehicles are as Navarra counts them, and the texts
do not give them the Ministry's 6 m.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections import Counter
from datetime import date

from ...core import dbf, shp
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat
from ..mirta import simplify_line
from .eptmc import ATTRIBUTION, HEADERS as BROWSER
from .tls import SECTIGO_R46_DV_R36
from .trenes import long_date

YEAR = 2024
VIEWER = "https://mapadetrafico.transportes.gob.es/"
ZIP_URL = VIEWER + "api/stations/DownloadZipFile"
ZIP_FILE = "Capas.zip"
HEADERS = {**BROWSER, "Referer": VIEWER, "Report-Year": str(YEAR)}
CRITERIA = VIEWER + f"api/General/Report/{YEAR}/Criterios.pdf"
SIMPLIFY_M = 50  # metres, far finer than a 10 km hex
SIMPLIFY_DEG = 0.0005  # ~50 m, for lon/lat lines
STATION_TYPES = range(6)  # 0–5, the last digit of a station code (Criterios técnicos, §4.2)

IDENA_LAYER = "IDENA:INFRAE_Lin_AforoTrafico_DT"
IDENA_URL = ("https://idena.navarra.es/ogc/wfs?service=WFS&version=2.0.0&request=GetFeature"
             f"&typeNames={IDENA_LAYER}&outputFormat=application/json&srsName=EPSG:4326")
IDENA_FILE = "aforos.geojson"
NAVARRA_ATTRIBUTION = "Información geográfica propiedad del Gobierno de Navarra"
# IDENA's TIPO codes, named as its road axis layer INFRAE_Lin_CtraEje names them (IDTIPO → TIPO).
NETWORK = {"AP": "Autopistas", "A": "Autovías", "VD": "Vías desdobladas", "CAP": "Carreteras de altas prestaciones",
           "IG": "Interés General"}
LEFT_OUT = {"ICF": "Interés de la Comunidad Foral", "L": "Locales"}
ROUNDING, ROUNDING_SHARE = 2, 0.01  # how far light + heavy may be off the total in IDENA's layer (rounding)
# CATEGORIA → station type of the Ministry's numbering ("Permenente" is a misspelling in the layer).
CATEGORIES = {"Permanente": 0, "Permenente": 0, "Primaria": 1, "Secundaria": 2, "Cobertura": 3, "Semipermanente": 5}


class TrafficError(ValueError):
    """A file does not read as expected: a year, a field or a class has changed."""


def station_type(code: str | None) -> int | None:
    """The type digit of a station code ("M-1-0" → 0, "NA-503-4" → 4), or None."""
    m = re.fullmatch(r"[A-Z]+-\d+-(\d)", code or "")
    return int(m.group(1)) if m and int(m.group(1)) in STATION_TYPES else None


def count(v) -> int | None:
    """A stretch's total count: blank or 0 is no count (None), never zero traffic."""
    if v in (None, ""):
        return None
    v = int(v)
    return v or None


def part(v, total: int | None) -> int | None:
    """A share of a counted total (heavy or light vehicles), where 0 is a real zero; None without a total."""
    return None if total is None or v in (None, "") else int(v)


def length_km(longitud: float, a: float, b: float) -> tuple[float, bool]:
    """A stretch's km: its `longitud`, or |b − a| where that is negative (a source error). (km, was negative)."""
    return (longitud, False) if longitud >= 0 else (abs(b - a), True)


def _line(parts, to_lonlat, tol) -> list[list[list[float]]]:
    out = []
    for part in parts or []:
        if len(part) < 2:
            continue
        pts = [to_lonlat(*p) for p in simplify_line(part, tol)]
        out.append([[round(x, 5), round(y, 5)] for x, y in pts])
    return out


def rce_segments(records: list[dict], lines: list) -> tuple[list[dict], dict]:
    """The state stretches: (segments, counts) from the table rows and their UTM lines."""
    if len(records) != len(lines):
        raise TrafficError(f"{len(records)} rows and {len(lines)} lines")
    segs, tally = [], Counter()
    for r, parts in zip(records, lines):
        imd = count(r["imd_total"])
        heavy, light = part(r["imd_pesado"], imd), part(r["imd_ligero"], imd)
        if imd is None:
            tally["null"] += 1
        elif (light or 0) + (heavy or 0) != imd:
            raise TrafficError(f"{r['carretera']} {r['provincia']} pk {r['pk_inicio']}: light + heavy ≠ total")
        km, neg = length_km(r["longitud"], r["pk_inicio"], r["pk_fin"])
        tally["negative"] += neg
        line = _line(parts, lambda e, n: utm_to_lonlat(e, n, 30), SIMPLIFY_M)
        tally["no_line"] += not line
        code = r["esta1"] or None
        segs.append({"road": r["carretera"], "prov": r["provincia"], "pk": [r["pk_inicio"], r["pk_fin"]],
                     "km": round(km, 3), "imd": imd, "heavy": heavy, "station": code, "stype": station_type(code),
                     "src": 0, "line": line})
    return segs, dict(tally)


def navarra_segments(features: list[dict], year: int = YEAR) -> tuple[list[dict], dict]:
    """Navarra's stretches of `year` on NETWORK: (segments, counts of what was left out)."""
    segs, tally = [], Counter()
    for f in features:
        p = f["properties"]
        if not str(p.get("FECHADATE") or "").startswith(str(year)):
            tally["other_year"] += 1
            continue
        if p["TIPO"] in LEFT_OUT:
            tally["left_out"] += 1
            continue
        if p["TIPO"] not in NETWORK:
            raise TrafficError(f"IDENA: unknown TIPO {p['TIPO']!r}")
        if p["CATEGORIA"] not in CATEGORIES:
            raise TrafficError(f"IDENA: unknown CATEGORIA {p['CATEGORIA']!r}")
        imd = count(p["IMDTOTAL"])
        heavy = part(p["IMDPESADOS"], imd)
        if imd is not None and (off := abs((part(p["IMDLIGEROS"], imd) or 0) + (heavy or 0) - imd)):
            # the layer rounds each figure on its own: off by 1 or 2 on 44 of its 311 rows of 2024
            if off > max(ROUNDING, ROUNDING_SHARE * imd):
                raise TrafficError(f"IDENA {p['CARRETERA']} {p['ESTACION']}: light + heavy is {off} off the total")
            tally["rounded"] += 1
        g = f["geometry"] or {}
        parts = g.get("coordinates", []) if g.get("type") == "MultiLineString" else [g.get("coordinates", [])]
        segs.append({"road": p["CARRETERA"], "prov": "Navarra", "pk": [p["PKORIGEN"], p["PKFINAL"]],
                     "km": round(p["GEOM_LONG"] / 1000, 3), "imd": imd, "heavy": heavy, "station": p["ESTACION"],
                     "stype": CATEGORIES[p["CATEGORIA"]], "src": 1,
                     "line": _line([[tuple(q[:2]) for q in part] for part in parts], lambda x, y: (x, y), SIMPLIFY_DEG)})
    return segs, dict(tally)


def _iso(dmy: str) -> str:
    d, m, y = (int(x) for x in dmy.split("/"))
    return date(y, m, d).isoformat()


class MapaTrafico(Source):
    info = SourceInfo(
        id="mapa_trafico",
        title=f"Traffic Map {YEAR} (Plan Nacional de Aforos): average daily traffic by stretch of the state road network",
        publisher="Ministerio de Transportes y Movilidad Sostenible, Dirección General de Carreteras",
        homepage=VIEWER,
        license="Reuse allowed, commercial or not, under the ministry's conditions (transportes.gob.es/ministerio/"
        f"aviso-legal): cite the source («{ATTRIBUTION}») and give the date the data was last updated",
        description=f"The layers of the Ministry's {YEAR} traffic map viewer: the 7,259 stretches of the Red de "
        "Carreteras del Estado (26,525 km, 53% of Spain's road traffic and 65.5% of its heavy traffic, the Ministry "
        "says) with their average daily traffic (IMD) in total, light (under 6 m) and heavy vehicles (over 6 m) and "
        "the counting station whose figure each takes: permanent stations count every day, coverage stations two days "
        "a year. The Basque Country, the Balearic and Canary Islands and Navarra (except the AP-68) have no state "
        "roads.",
        used_for=["Road traffic and Heavy vehicles lenses", "Commerce advisor: heavy vehicles on the state network"],
    )

    def fetch(self, force=False):
        self.download(ZIP_URL, ZIP_FILE, force=force, headers=HEADERS, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / ZIP_FILE) as z:
            names = z.namelist()
            base = next((n[:-4] for n in names if n.endswith(".shp") and f"IMD{YEAR}" in n), None)
            if base is None:
                raise TrafficError(f"{ZIP_FILE}: no layer named for IMD{YEAR} in {names} (Report-Year header?)")
            fields = ["carretera", "provincia", "pk_inicio", "pk_fin", "longitud", "esta1", "imd_total",
                      "imd_pesado", "imd_ligero"]
            with z.open(base + ".dbf") as f:
                records = list(dbf.records(f, fields))
            with z.open(base + ".shp") as f:
                lines = list(shp.polylines(f))
            station_file = next((n for n in names if n.endswith(".dbf") and n != base + ".dbf"), None)
            stations = set()
            if station_file:
                with z.open(station_file) as f:
                    stations = {r["CLAVE"] for r in dbf.records(f, ["CLAVE"])}
            updated = date(*z.getinfo(base + ".shp").date_time[:3]).isoformat()
        segs, tally = rce_segments(records, lines)
        unknown = sum(1 for s in segs if s["station"] and s["station"] not in stations)
        km = sum(s["km"] for s in segs)
        print(f"    {len(segs)} stretches, {km:,.1f} km; {tally.get('null', 0)} without a count, "
              f"{tally.get('negative', 0)} negative lengths, {tally.get('no_line', 0)} without a line (null shapes); "
              f"{unknown} station codes not in {station_file}")
        return {"vintage": f"Mapa de Tráfico {YEAR} ({long_date(date.fromisoformat(updated))})", "_files": [ZIP_FILE],
                "year": YEAR, "updated": updated, "attribution": ATTRIBUTION, "segments": segs}


class AforosNavarra(Source):
    info = SourceInfo(
        id="aforos_navarra",
        title="Average daily traffic map of Navarre's road network (2024–2025)",
        publisher="Gobierno de Navarra, Departamento de Cohesión Territorial (IDENA/SITNA)",
        homepage="https://idena.navarra.es/",
        license=f"CC BY 4.0 («{NAVARRA_ATTRIBUTION}.»)",
        description=f"The stretches of Navarre's roads with their average daily traffic (IMD) in total, heavy and light "
        f"vehicles (as Navarre counts them: the layer does not define a heavy vehicle) and their counting station, "
        f"from IDENA's WFS layer {IDENA_LAYER}. The layer holds 2024 and 2025: "
        f"only {YEAR} is kept, the year of the state map, and only the motorways, dual carriageways and roads of "
        "general interest, the network the State runs in other provinces; regional and local roads are left out.",
        used_for=["Road traffic and Heavy vehicles lenses: Navarre"],
    )

    def fetch(self, force=False):
        self.download(IDENA_URL, IDENA_FILE, force=force, cafile=SECTIGO_R46_DV_R36)

    def process(self):
        doc = json.loads((self.raw_dir / IDENA_FILE).read_text(encoding="utf-8"))
        feats = doc["features"]
        if doc.get("numberMatched") not in (None, len(feats)):
            raise TrafficError(f"{IDENA_FILE}: {len(feats)} features of {doc['numberMatched']}")
        segs, tally = navarra_segments(feats)
        kept = [f["properties"] for f in feats if str(f["properties"].get("FECHADATE") or "").startswith(str(YEAR))]
        updated = max(_iso(p["BEGINLIFE"]) for p in kept) if kept else None
        print(f"    {len(segs)} stretches of {YEAR} kept ({sum(s['km'] for s in segs):,.1f} km); left out: "
              f"{tally.get('other_year', 0)} of other years, {tally.get('left_out', 0)} regional or local; {tally.get('rounded', 0)} whose light + heavy is "
              "off the total by rounding")
        when = f" ({long_date(date.fromisoformat(updated))})" if updated else ""
        return {"vintage": f"IDENA {YEAR}{when}", "_files": [IDENA_FILE], "year": YEAR, "updated": updated,
                "attribution": NAVARRA_ATTRIBUTION, "segments": segs}
