"""Land classes of each municipality's town plan (Ministerio de Vivienda, Sistema de Información Urbana, SIU).

The SIU gathers the general plan of every municipality that has one digitised and draws its land classes: urban
(consolidated or not), zoned for development (delimited or not) and non-developable land, plus general systems and land
it gives no class. Two products of the Ministry are read:

* The ArcGIS REST service SIU/CLASES_DE_SUELO: one polygon per (municipality, class, NuclRural), in force when its
  FechaBaja is 99999999. Pages of 500 features ordered by OBJECTID, in lon/lat simplified to 0.0005° (about 50 m);
  `returnCountOnly` first, so a page lost or added is caught. Its AreaLambert field is a Web Mercator area (its ratio
  to the real area is 1/cos² of the latitude: 1.76 in the median municipality, 1.29 in Canarias) and is never read:
  every area here is measured on the ETRS89 LAEA plane (EPSG:3035), which is equal-area.
* The Excel ZIP "Datos alfanuméricos SIU" of SNAPSHOT: clases_suelo_mun.xlsx (each municipality's share of every
  class, its planning instrument and the date the SIU last updated it), clases_suelo_nac.xlsx (Spain's published
  shares) and plan_mun.xlsx (the planning instrument in force in all 8,132 municipalities, with or without a map).

The geometry's shares are checked against clases_suelo_mun: they must agree within CROSS_PP percentage points (or
CROSS_KM2 km²) in all but CROSS_MAX municipalities, so a service that drifts from the Ministry's tables fails the run.
The build fails too on duplicate or missing OBJECTIDs, an unknown class, a feature no longer in force or a municipality
code SIANE does not have.

Licence: CC BY 4.0 (IDEE INSPIRE records spamfomplaneamientourbanistico2015 and spamfomwfsvivenda), citing
"© Dir. Gral.Arquitectura, Vivienda y Suelo - Ministerio de Fomento"; the Dirección General belongs today to the
Ministerio de Vivienda y Agenda Urbana.
"""

from __future__ import annotations

import io
import json
import re
import urllib.parse
import zipfile
from collections import Counter
from datetime import date

from ...core.fetch import download_many, read_manifest
from ...core.geo import LambertAzimuthalEllipsoid, ring_area
from ...core.source import Source, SourceInfo
from ...core.store import load_interim
from ...core.xlsx import sheets
from .aemet_normales import MONTHS

SNAPSHOT = "20261126"  # the Excel ZIP's date; bump it with a new fetch when the Ministry publishes the next one
EXCEL_URL = ("https://cdn.mivau.gob.es/portal-web-mivau/urbanismo-suelo/planeamiento-urbanistico/"
             f"Datos%20alfanumericos%20SIU%20-%20Excel%20-%20{SNAPSHOT}.zip")
EXCEL = f"siu_excel_{SNAPSHOT}.zip"
PAGE = "https://www.mivau.gob.es/urbanismo-y-suelo/sistema-de-informacion-urbana"
SERVICE = "https://mapas.fomento.gob.es/arcgis/rest/services/SIU/CLASES_DE_SUELO/MapServer/0/query"
FIELDS = "OBJECTID,ProvINE,ClaseSuelo,NuclRural,FechaBaja"
PAGE_SIZE = 500  # the server allows 2000 rows, but pages with geometry stay small at 500
COUNT = "count.json"
IN_FORCE = 99999999  # FechaBaja of a polygon in force

# ClaseSuelo → class id, in the order of the Excel columns (MunPrSuCon … MunPrOtr).
CLASSES = {
    "SUELO URBANO": "urbano_consolidado",
    "SUELO URBANO NO CONSOLIDADO": "urbano_no_consolidado",
    "SUELO URBANIZABLE DELIMITADO O SECTORIZADO": "urbanizable_delimitado",
    "SUELO URBANIZABLE NO DELIMITADO O SECTORIZADO": "urbanizable_no_delimitado",
    "SUELO NO URBANIZABLE": "no_urbanizable",
    "SISTEMAS GENERALES Y OTROS": "sistemas_generales",
}
IDS = list(CLASSES.values())
MUN_COLUMNS = dict(zip(["MunPrSuCon", "MunPrSuNoC", "MunPrSuzDe", "MunPrSuzNd", "MunPrSnUzb", "MunPrOtr"], IDS))
NAC_COLUMNS = dict(zip(["EPrSuCon", "EPrSuNoC", "EPrSuzDe", "EPrSuzNd", "EPrSnUzb", "EPrOtr"], IDS))
FIGURES = {  # plan_mun FIGURAVIGENTE → id
    "Plan General": "plan_general",
    "Normas Subsidiarias": "normas_subsidiarias",
    "Delimitación de Suelo": "delimitacion",
    "Sin Planeamiento": "sin_planeamiento",
}

CROSS_PP, CROSS_KM2, CROSS_MAX = 1.0, 0.05, 50  # cross-check tolerance (see F114 for the measured spread)

LAEA = LambertAzimuthalEllipsoid()  # EPSG:3035, metres


def page_url(offset: int) -> str:
    return SERVICE + "?" + urllib.parse.urlencode({
        "where": "1=1", "outFields": FIELDS, "orderByFields": "OBJECTID", "resultOffset": offset,
        "resultRecordCount": PAGE_SIZE, "returnGeometry": "true", "outSR": 4326, "maxAllowableOffset": 0.0005,
        "geometryPrecision": 5, "f": "json",
    })


COUNT_URL = SERVICE + "?" + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"})


def page_name(offset: int) -> str:
    return f"pages/{offset:05d}.json"


def area_km2(rings: list[list[tuple[float, float]]]) -> float:
    """Area of an Esri polygon (outer rings clockwise, holes counter-clockwise) in lon/lat, measured on the EPSG:3035
    plane (equal-area): minus the sum of the rings' signed areas, as a clockwise ring's is negative."""
    return -sum(ring_area([LAEA(lon, lat) for lon, lat in r]) for r in rings) / 1e6


def features(pages: list[dict], count: int, known: set[str]) -> list[dict]:
    """The polygons of every page as {objectid, code, class, rings}; fails on a duplicate or missing OBJECTID, a count
    that is not `count`, an unknown class, a polygon not in force or a code not in `known` (SIANE)."""
    out, seen = [], set()
    for page in pages:
        if "error" in page:
            raise RuntimeError(f"siu_clases_suelo: the service answered an error: {page['error']}")
        for f in page["features"]:
            a = f["attributes"]
            oid = a["OBJECTID"]
            if oid in seen:
                raise RuntimeError(f"siu_clases_suelo: OBJECTID {oid} twice (the paging shifted; fetch --force)")
            seen.add(oid)
            if a["ClaseSuelo"] not in CLASSES:
                raise RuntimeError(f"siu_clases_suelo: unknown class {a['ClaseSuelo']!r} (OBJECTID {oid})")
            if int(a["FechaBaja"]) != IN_FORCE:
                raise RuntimeError(f"siu_clases_suelo: OBJECTID {oid} is no longer in force (FechaBaja "
                                   f"{a['FechaBaja']}); filter it out or check what changed")
            code = str(a["ProvINE"]).zfill(5)
            if code not in known:
                raise RuntimeError(f"siu_clases_suelo: municipality {code} is not in SIANE (a merger or a new code?)")
            rings = [[(x, y) for x, y in r] for r in (f.get("geometry") or {}).get("rings", []) if len(r) >= 4]
            if rings:
                out.append({"objectid": oid, "code": code, "class": CLASSES[a["ClaseSuelo"]],
                            "nucleo_rural": str(a.get("NuclRural")) == "1", "rings": rings})
    if len(seen) != count:
        raise RuntimeError(f"siu_clases_suelo: {len(seen)} features in the pages, the service counts {count} "
                           "(fetch --force)")
    return out


def number(v: str | None) -> float | None:
    return float(v) if v not in (None, "") else None


def table(rows: list[list[str | None]]) -> list[dict]:
    """Rows of a sheet as dicts keyed by its header row (the first one)."""
    head = [h.strip() if h else h for h in rows[0]]
    return [dict(zip(head, r + [None] * (len(head) - len(r)))) for r in rows[1:] if any(c not in (None, "") for c in r)]


def day(v: str | None) -> str | None:
    """'26/11/2026' → '2026-11-26' (or an Excel serial day number)."""
    if not v:
        return None
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", v.strip()):
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    return date.fromordinal(date(1899, 12, 30).toordinal() + int(float(v))).isoformat()


def plan_year(text: str | None) -> int | None:
    """'Plan General (1997)' → 1997."""
    m = re.search(r"\((\d{4})\)", text or "")
    return int(m[1]) if m else None


def municipalities(rows: list[list[str | None]]) -> tuple[dict, list[str]]:
    """clases_suelo_mun → ({code: {shares, plan, plan_year, updated, source}}, codes of the blank rows: a row with a
    code and no shares)."""
    out, blank = {}, []
    for r in table(rows):
        code = str(r["ProvINE"]).strip().zfill(5)
        shares = {cid: number(r.get(col)) for col, cid in MUN_COLUMNS.items()}
        if all(v is None for v in shares.values()):
            blank.append(code)
            shares = None
        out[code] = {"shares": shares, "plan": (r.get("Planeamiento") or "").strip() or None,
                     "plan_year": plan_year(r.get("Planeamiento")), "updated": day(r.get("FechaAct")),
                     "source": (r.get("Fuente") or "").strip() or None}
    return out, sorted(blank)


def nation(rows: list[list[str | None]]) -> dict:
    """clases_suelo_nac → {class id: % of classified land, "km2": total}."""
    (r,) = table(rows)
    return {**{cid: round(float(r[col]), 3) for col, cid in NAC_COLUMNS.items()}, "km2": float(r["ETotSue"])}


def plans(rows: list[list[str | None]]) -> dict:
    """plan_mun → {code: {figure, year}} (year None without a plan)."""
    out = {}
    for r in table(rows):
        figure = (r["FIGURAVIGENTE"] or "").strip()
        if figure not in FIGURES:
            raise RuntimeError(f"siu_clases_suelo: unknown planning instrument {figure!r}")
        year = int(float(r["FECHAFIGURA"])) if r.get("FECHAFIGURA") not in (None, "") else 0
        out[str(r["PROVMUNTEXT"]).strip().zfill(5)] = {"figure": FIGURES[figure], "year": year or None}
    return out


def snapshot_day(sheet_name: str) -> str:
    """'SIU_PLAN_MUN_20261118' → '2026-11-18'."""
    m = re.search(r"(\d{4})(\d{2})(\d{2})$", sheet_name)
    if not m:
        raise RuntimeError(f"siu_clases_suelo: no date in the plan sheet name {sheet_name!r}")
    return f"{m[1]}-{m[2]}-{m[3]}"


def geometry_shares(feats: list[dict]) -> dict[str, dict]:
    """{code: {class id: km²}} from the polygons (NuclRural rows counted in their class)."""
    out: dict[str, dict] = {}
    for f in feats:
        m = out.setdefault(f["code"], dict.fromkeys(IDS, 0.0))
        m[f["class"]] += f["area_km2"]
    return out


def cross_check(geom: dict[str, dict], munis: dict[str, dict], max_bad: int = CROSS_MAX) -> dict:
    """Compare each municipality's class shares from the polygons with the Excel's. A pair differs when it is off by
    more than CROSS_PP percentage points and CROSS_KM2 km²; fails when more than `max_bad` municipalities have one.
    Returns the spread: {"checked", "differ": [codes], "p99_pp", "max_pp"}."""
    gaps, differ = [], []
    for code, km2 in geom.items():
        rec = munis.get(code)
        if not rec or not rec["shares"]:
            continue
        total = sum(km2.values())
        bad = False
        for cid in IDS:
            pp = abs(100 * km2[cid] / total - (rec["shares"][cid] or 0)) if total else 0.0
            gaps.append(pp)
            bad |= pp > CROSS_PP and pp / 100 * total > CROSS_KM2
        if bad:
            differ.append(code)
    gaps.sort()
    spread = {"checked": len(gaps) // len(IDS), "differ": differ,
              "p99_pp": round(gaps[int(0.99 * (len(gaps) - 1))], 3) if gaps else None,
              "max_pp": round(gaps[-1], 3) if gaps else None}
    if len(differ) > max_bad:
        raise RuntimeError(f"siu_clases_suelo: {len(differ)} municipalities' shares from the map differ from "
                           f"clases_suelo_mun by more than {CROSS_PP} pp and {CROSS_KM2} km² (allowed {max_bad}), "
                           f"e.g. {differ[:10]}")
    return spread


def member(z: zipfile.ZipFile, name: str) -> str:
    """The zip member whose file name is `name` (the ZIP nests them in a folder)."""
    hits = [n for n in z.namelist() if n.rsplit("/", 1)[-1].lower() == name.lower()]
    if len(hits) != 1:
        raise RuntimeError(f"siu_clases_suelo: {name} not found once in {EXCEL} ({hits})")
    return hits[0]


def read_excel(path) -> dict[str, dict[str, list]]:
    """{file: {sheet: rows}} of the three workbooks read."""
    with zipfile.ZipFile(path) as z:
        return {n: sheets(io.BytesIO(z.read(member(z, n))))
                for n in ("clases_suelo_mun.xlsx", "clases_suelo_nac.xlsx", "plan_mun.xlsx")}


class SiuClasesSuelo(Source):
    info = SourceInfo(
        id="siu_clases_suelo",
        title="Land classes of the town plans, by municipality (Ministerio de Vivienda, Sistema de Información Urbana)",
        publisher="Ministerio de Vivienda y Agenda Urbana, Dirección General de Vivienda y Suelo (Sistema de "
        "Información Urbana)",
        homepage=PAGE,
        license="CC BY 4.0, crediting «© Dir. Gral.Arquitectura, Vivienda y Suelo - Ministerio de Fomento»",
        description="The land classes of each municipality's general plan as polygons (urban, zoned for development, "
        "non-developable, general systems), each municipality's shares, planning instrument and update date, and the "
        "planning instrument in force in every municipality. 5,951 of 8,132 municipalities have a map.",
        used_for=["Urban land, land zoned for development and age of the town plan lenses",
                  "Land advisor: land classification"],
    )

    def fetch(self, force=False):
        self.download(EXCEL_URL, EXCEL, force=force, expect_binary=True)
        count = self.download(COUNT_URL, COUNT, force=force)
        n = json.loads(count.read_text())["count"]
        download_many(self.id, [(page_url(o), page_name(o)) for o in range(0, n, PAGE_SIZE)], force=force)

    def process(self):
        count = json.loads((self.raw_dir / COUNT).read_text())["count"]
        offsets = range(0, count, PAGE_SIZE)
        pages = [json.loads((self.raw_dir / page_name(o)).read_text()) for o in offsets]
        known = {m["geoid"] for m in load_interim("siane")["municipalities"]}
        feats = features(pages, count, known)
        for f in feats:
            f["area_km2"] = area_km2(f["rings"])

        books = read_excel(self.raw_dir / EXCEL)
        munis, blank = municipalities(next(iter(books["clases_suelo_mun.xlsx"].values())))
        nation_row = nation(next(iter(books["clases_suelo_nac.xlsx"].values())))
        (plan_sheet, plan_rows), = books["plan_mun.xlsx"].items()
        plan = plans(plan_rows)
        if unknown := sorted(set(plan) - known):
            raise RuntimeError(f"siu_clases_suelo: plan_mun codes not in SIANE {unknown[:10]}")
        if missing := sorted(known - set(plan)):
            raise RuntimeError(f"siu_clases_suelo: plan_mun has no row for {missing[:10]}")

        geom = geometry_shares(feats)
        spread = cross_check(geom, munis)
        mapped_blank = [c for c in blank if c in geom]
        print(f"    siu_clases_suelo: {len(feats)} polygons in {len(geom)} municipalities, "
              f"{sum(f['area_km2'] for f in feats):,.0f} km²; cross-check against clases_suelo_mun: "
              f"{spread['checked']} municipalities, 99th percentile {spread['p99_pp']} pp, max {spread['max_pp']} pp, "
              f"{len(spread['differ'])} beyond {CROSS_PP} pp and {CROSS_KM2} km² {spread['differ'][:12]}")
        print(f"    {len(blank)} blank rows in clases_suelo_mun ({len(mapped_blank)} drawn on the map, their shares "
              f"from the geometry): {', '.join(blank)}")
        nucleo = Counter(f["class"] for f in feats if f["nucleo_rural"])
        print(f"    {sum(nucleo.values())} NuclRural polygons, counted in their class: {dict(nucleo)}")

        manifest = read_manifest(self.id)
        fetched = min((e["retrieved"][:10] for k, e in manifest.items() if k.startswith("pages/")), default=None)
        snap = f"{int(SNAPSHOT[6:])} de {MONTHS[int(SNAPSHOT[4:6]) - 1]} de {SNAPSHOT[:4]}"
        got = (f"{int(fetched[8:])} de {MONTHS[int(fetched[5:7]) - 1]} de {fetched[:4]}" if fetched else "?")
        return {
            "vintage": f"Ministerio de Vivienda y Agenda Urbana, Sistema de Información Urbana, datos del {snap} "
                       f"(servicio «CLASES_DE_SUELO» descargado el {got})",
            "_files": [EXCEL, COUNT, *(page_name(o) for o in offsets)],
            "snapshot": SNAPSHOT, "fetched": fetched, "classes": IDS,
            "features": [{"code": f["code"], "class": f["class"], "area_km2": round(f["area_km2"], 5),
                          "rings": f["rings"]} for f in feats],
            "municipalities": munis, "blank": blank,
            "plans": plan, "plans_snapshot": snapshot_day(plan_sheet),
            "nation": nation_row, "cross_check": spread,
        }

