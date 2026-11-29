"""Air quality in Spain station by station: MITECO's official yearly evaluation (Evaluación de la calidad del aire en
España), 2025 with 2019 as the pre-COVID baseline, and its station metadata.

* **Evaluation workbook** (one per year): sheet `C_F_Reg_eval`, one row per zone, pollutant, legislated value and
  sampling point, read by header name (2019 has no `SIT` column). Kept: NO2 annual mean (`NO2 / VLA / media`),
  PM2.5 annual mean (`PM2.5 / VLA / media`) and ozone's long-term objective (`O3 / VOS / sup120_3annos`, whose
  `COMENTARIOS` says "a?os (Y;Y;Y) y OLP (sup120_anno): N": the years of the legal 3-year value, and N, the days of the
  year with a maximum daily 8-hour mean above 120 µg/m³; "a?os" is how the file writes "años").
* **Selection** (DECISIONS F70): rows measured at a fixed point ("mediciones fijas"), indicative measurements and,
  for PM2.5 only, random sampling; models and objective estimates ("modelos/est. objetiva") and short campaigns
  ("campañas") are dropped. One value per station: fixed before indicative before random, then the higher data
  capture (`P_DATOS`). PM2.5 is as measured: the workbook discounts natural sources for PM10 only.
* **Baseline**: the 2019 value of each station measured in 2025, when its 2019 data capture is at least 75 %.
* **Stations** (sheet `METAINFORMACIÓN_<year>` of the metadata workbook): name and municipality as MITECO writes them,
  position, altitude, type (traffic, background, industrial), area and rural subarea. `COD_LOCAL` is the INE
  municipality code followed by the station number; padded to 8 digits its first two are the province. Every station
  of the evaluation must be in it.

`process` fails on an ozone comment of another shape, on an evaluated station missing from the metadata and on fewer
stations than MIN_STATIONS: a republished file that changes its layout must be looked at, never half read.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from ...core import xlsx
from ...core.source import Source, SourceInfo

PAGE = ("https://www.miteco.gob.es/es/calidad-y-evaluacion-ambiental/temas/atmosfera-y-calidad-del-aire/"
        "evaluacion-y-datos-de-calidad-del-aire/datos/datos-oficiales-2025.html")
_DAM = "https://www.miteco.gob.es/content/dam/miteco/es/calidad-y-evaluacion-ambiental/sgalsi/atm%C3%B3sfera-y-calidad-del-aire/"
YEAR, BASELINE = 2025, 2019
EVAL_URL = _DAM + "evaluaci%C3%B3n-2025/evaluacion_calidad_aire_espa%C3%B1a_2025.xlsx"
EVAL_FILE = "evaluacion_2025.xlsx"
META_URL = _DAM + "evaluaci%c3%b3n-2025/Metainformaci%c3%b3n_2025.xlsx"
META_FILE = "metainformacion_2025.xlsx"
# The folder of the 2019 file really is spelt "evluación" on MITECO's server.
BASE_URL = _DAM + "evluaci%C3%B3n/Evaluacion_Calidad_Aire_Espana_2019_Revisado%20052024.xlsx"
BASE_FILE = "evaluacion_2019.xlsx"
EVAL_SHEET, META_SHEET, NOTES_SHEET = "C_F_Reg_eval", f"METAINFORMACIÓN_{YEAR}", "Comentarios"

# Pollutant → (MAGNITUD, VALOR_LEGISLADO, ESTADISTICO) of the row that holds its yearly figure.
KEYS = {"no2": ("NO2", "VLA", "media"), "pm25": ("PM2.5", "VLA", "media"), "o3": ("O3", "VOS", "sup120_3annos")}
METHODS = {"mediciones fijas": "fija", "mediciones indicativas": "indicativa", "mediciones aleatorias": "aleatoria"}
RANK = {"fija": 0, "indicativa": 1, "aleatoria": 2}
DROPPED = ("modelos/est. objetiva", "campañas")
RANDOM_ONLY = frozenset({"pm25"})  # random sampling ("mediciones aleatorias") counts for PM2.5 only
MIN_STATIONS = {"no2": 400, "pm25": 250, "o3": 350}
BASELINE_CAPTURE = 75.0  # % of the year: a 2019 value counts as baseline from this data capture
O3_DAYS = re.compile(r"OLP \(sup120_anno\):\s*(\d+)")
O3_YEARS = re.compile(r"\(([\d;]*)\)")
KINDS = {"TRAFICO": "trafico", "FONDO": "fondo", "INDUSTRIAL": "industrial"}
AREAS = {"URBANA": "urbana", "SUBURBANA": "suburbana", "RURAL": "rural"}
# Rural subareas; "DESCONOCIDO" (unknown) reads as none.
RURAL = {"REMOTA": "remota", "REGIONAL": "regional", "CERCA DE UNA CIUDAD": "cercana"}


def table(rows: list[list], what: str) -> list[dict]:
    """A sheet's rows as dicts by its header (the first row whose cells hold `CCAA`/`COD_LOCAL`…: the first non-empty
    row). Columns are found by name, so a column added or dropped elsewhere (2019 has no SIT) does not move them."""
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        raise ValueError(f"{what}: empty sheet")
    head = [(c or "").strip() for c in rows[0]]
    return [{h: (r[i] if i < len(r) else None) for i, h in enumerate(head) if h} for r in rows[1:]]


def need(rows: list[dict], cols: tuple[str, ...], what: str) -> None:
    missing = [c for c in cols if rows and c not in rows[0]]
    if missing:
        raise ValueError(f"{what}: no column {', '.join(missing)}")


def number(text) -> float | None:
    if text in (None, ""):
        return None
    return float(str(text).replace(",", "."))


def unmangle(text: str) -> str:
    """UTF-8 read as Latin-1, as the 2019 workbook writes 'campañas' ('campaÃ±as'), put back; other text as it is."""
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def method_of(tipo: str | None) -> str | None:
    """'mediciones fijas' → 'fija'; a model, an objective estimate or a campaign → None; anything else raises."""
    t = unmangle((tipo or "").strip()).lower()
    if t in METHODS:
        return METHODS[t]
    if t in DROPPED:
        return None
    raise ValueError(f"C_F_Reg_eval: unknown TIPO_EVAL {tipo!r}")


def o3_comment(text: str | None) -> tuple[int, list[int]]:
    """'a?os (2023;2024;2025) y OLP (sup120_anno): 12' → (12, [2023, 2024, 2025]); 'a?os () y OLP (sup120_anno): 0' →
    (0, []). Any other shape raises: the day count is read from the comment and nowhere else."""
    m = O3_DAYS.search(text or "")
    y = O3_YEARS.search(text or "")
    if not m or not y:
        raise ValueError(f"C_F_Reg_eval: ozone comment {text!r} is not 'a?os (Y;…) y OLP (sup120_anno): N'")
    return int(m.group(1)), [int(v) for v in y.group(1).split(";") if v]


def evaluation(rows: list[dict], pollutants=KEYS) -> dict[str, dict[str, dict]]:
    """{pollutant: {EOI code: value}} from C_F_Reg_eval's rows (as dicts by header), one value per station by the
    selection rules above. NO2/PM2.5 values are {v, capture, method, zone}; O3 {days, legal, legal_years, capture,
    method, zone}."""
    need(rows, ("CODIGO_ZONA", "MAGNITUD", "EOI_STATION_CODE", "TIPO_EVAL", "VALOR_LEGISLADO", "ESTADISTICO", "VALOR",
                "COMENTARIOS", "P_DATOS"), EVAL_SHEET)
    best: dict[str, dict[str, dict]] = {k: {} for k in pollutants}
    for r in rows:
        key = next((k for k, (mag, vl, est) in pollutants.items()
                    if (r.get("MAGNITUD"), r.get("VALOR_LEGISLADO"), r.get("ESTADISTICO")) == (mag, vl, est)), None)
        if key is None:
            continue
        method = method_of(r.get("TIPO_EVAL"))
        if method is None or (method == "aleatoria" and key not in RANDOM_ONLY):
            continue
        eoi = (r.get("EOI_STATION_CODE") or "").strip()
        v, capture = number(r.get("VALOR")), number(r.get("P_DATOS"))
        if not eoi or (v is None and key != "o3"):
            raise ValueError(f"{EVAL_SHEET}: a {key} row without a station or a value ({r})")
        entry = {"capture": round(capture, 1) if capture is not None else None, "method": method,
                 "zone": r.get("CODIGO_ZONA")}
        if key == "o3":
            days, years = o3_comment(r.get("COMENTARIOS"))
            if (v is None) != (not years):
                raise ValueError(f"{EVAL_SHEET}: ozone at {eoi} has the legal value {v!r} over the years {years}")
            entry = {"days": days, "legal": round(v) if v is not None else None, "legal_years": years, **entry}
        else:
            entry = {"v": round(v, 2), **entry}
        old = best[key].get(eoi)
        if old is None or (RANK[method], -(capture or 0)) < (RANK[old["method"]], -(old["capture"] or 0)):
            best[key][eoi] = entry
    return best


def stations(rows: list[dict]) -> dict[str, dict]:
    """{EOI code: station} from the metadata sheet."""
    need(rows, ("COD_LOCAL", "COD_ESTACION_DEM", "NOMBRE", "LATITUD_G", "LONGITUD_G", "ALTITUD", "N_MUNICIPIO",
                "TIPO_ESTACION", "TIPO_AREA", "TIPO_SUBAREA_RURAL"), META_SHEET)
    out = {}
    for r in rows:
        eoi = (r.get("COD_ESTACION_DEM") or "").strip()
        if not eoi:
            continue
        local = str(r["COD_LOCAL"]).strip().split(".")[0].zfill(8)
        if not local.isdigit() or len(local) != 8:
            raise ValueError(f"{META_SHEET}: {eoi} has COD_LOCAL {r['COD_LOCAL']!r}, not an 8-digit code")
        kind = KINDS.get((r.get("TIPO_ESTACION") or "").strip().upper())
        area = AREAS.get((r.get("TIPO_AREA") or "").strip().upper())
        if kind is None or area is None:
            raise ValueError(f"{META_SHEET}: {eoi} has type {r.get('TIPO_ESTACION')!r} / area {r.get('TIPO_AREA')!r}")
        rural = (r.get("TIPO_SUBAREA_RURAL") or "").strip().upper()
        alt = number(r.get("ALTITUD"))
        out[eoi] = {"name": (r.get("NOMBRE") or "").strip(), "municipality": (r.get("N_MUNICIPIO") or "").strip(),
                    "muni": local[:5], "province": local[:2], "lon": round(number(r["LONGITUD_G"]), 5),
                    "lat": round(number(r["LATITUD_G"]), 5), "alt": round(alt) if alt is not None else None,
                    "kind": kind, "area": area, "rural": RURAL.get(rural) if area == "rural" else None}
    return out


def baseline(rows: list[dict], present: dict[str, dict], capture: float = BASELINE_CAPTURE) -> dict[str, dict]:
    """{pollutant: {EOI: value}} for NO2 and PM2.5 from the baseline year's rows: the stations of `present` (this
    year's values) whose baseline value has at least `capture` % of data."""
    old = evaluation(rows, {k: KEYS[k] for k in ("no2", "pm25")})
    return {k: {eoi: e["v"] for eoi, e in old[k].items() if eoi in present[k] and (e["capture"] or 0) >= capture}
            for k in old}


def drop_unplaced(values: dict[str, dict[str, dict]], meta: dict[str, dict]) -> list[tuple[str, str]]:
    """Remove from `values` the random-sampling values of stations missing from the metadata (MITECO lists a few
    sampling sites it no longer runs as stations; without a position they cannot be drawn) and return them as
    [(pollutant, EOI)]. A fixed or indicative value at a station missing from the metadata raises."""
    gone, bad = [], []
    for k, by in values.items():
        for eoi in sorted(set(by) - set(meta)):
            (gone if by[eoi]["method"] == "aleatoria" else bad).append((k, eoi))
    if bad:
        raise ValueError(f"{len(bad)} evaluated stations missing from {META_SHEET}: {bad[:10]}")
    for k, eoi in gone:
        del values[k][eoi]
    return gone


def excel_date(serial) -> str:
    return (date(1899, 12, 30) + timedelta(days=int(float(serial)))).isoformat()


def version(rows: list[list]) -> dict:
    """The workbook's latest version from the table under 'Versiones | Fecha | Comentario' in its `Comentarios` sheet
    (each row: the version number and its date as an Excel serial; the table ends at the first other row)."""
    start = next((i for i, r in enumerate(rows) if r and r[0] == "Versiones"), None)
    found = []
    for r in rows[start + 1:] if start is not None else []:
        if len(r) < 2 or not str(r[0] or "").strip().isdigit() or not str(r[1] or "").strip():
            break
        found.append({"n": int(r[0]), "date": excel_date(r[1])})
    if not found:
        raise ValueError(f"{NOTES_SHEET}: no 'Versiones' table with a version row")
    return max(found, key=lambda v: v["n"])


def vintage_of(ver: dict) -> str:
    """{'n': 1, 'date': '2026-09-30'} → 'Air quality evaluation of Spain 2025, version 1 (30 September 2026), MITECO',
    the English form texts_es.vintage puts into Spanish (Python never sets the C locale's month names otherwise)."""
    d = date.fromisoformat(ver["date"])
    return f"Air quality evaluation of Spain {YEAR}, version {ver['n']} ({d.day} {d:%B %Y}), MITECO"


class CalidadAire(Source):
    info = SourceInfo(
        id="miteco_calidad_aire",
        title=f"Air quality evaluation of Spain {YEAR} and {BASELINE}: NO2, PM2.5 and ozone per station",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), Subdirección General de "
        "Calidad del Aire y Medio Ambiente Industrial",
        homepage=PAGE,
        license="Public-sector information, reusable citing the source and keeping its update date (Ley 37/2007, "
        "RD 1495/2011 art. 7; MITECO legal notice); MITECO does not endorse this map",
        description="Spain's official yearly evaluation of air quality under Directive 2008/50/EC and RD 102/2011, "
        "which the regions report to MITECO: for each zone, pollutant and legislated value, the figure of every "
        "sampling point and how it was measured, with the station metadata (position, municipality, type and area). "
        f"Used: the {YEAR} annual means of NO2 and PM2.5, the days of {YEAR} with ozone above 120 µg/m³ (maximum daily "
        f"8-hour mean) and its legal 3-year value, and the {BASELINE} means of NO2 and PM2.5 (the file revised in "
        "May 2024) as a pre-COVID baseline.",
        used_for=["Air pollution lenses (NO2, PM2.5, ozone days): station hexes, station markers and the air panel"],
    )

    def fetch(self, force=False):
        for url, file in ((EVAL_URL, EVAL_FILE), (META_URL, META_FILE), (BASE_URL, BASE_FILE)):
            self.download(url, file, force=force, expect_binary=True)

    def process(self):
        ev = xlsx.sheets(self.raw_dir / EVAL_FILE, only={EVAL_SHEET, NOTES_SHEET})
        ver = version(ev[NOTES_SHEET])
        values = evaluation(table(ev[EVAL_SHEET], EVAL_SHEET))
        meta = stations(table(xlsx.sheets(self.raw_dir / META_FILE, only={META_SHEET})[META_SHEET], META_SHEET))
        old = xlsx.sheets(self.raw_dir / BASE_FILE, only={EVAL_SHEET})[EVAL_SHEET]
        base = baseline(table(old, f"{EVAL_SHEET} {BASELINE}"), values)
        unplaced = drop_unplaced(values, meta)
        few = {k: len(values[k]) for k, n in MIN_STATIONS.items() if len(values[k]) < n}
        if few:
            raise ValueError(f"too few stations {few} (at least {MIN_STATIONS})")
        used = {eoi for v in values.values() for eoi in v}
        if unplaced:
            print(f"    dropped, random sampling at a station without metadata (no position): "
                  + ", ".join(f"{k} {eoi}" for k, eoi in unplaced))
        print(f"    {EVAL_FILE}: version {ver['n']} of {ver['date']}; NO2 {len(values['no2'])}, PM2.5 "
              f"{len(values['pm25'])}, O3 {len(values['o3'])} stations ({len(used)} in all); {BASELINE} baseline at "
              f"≥{BASELINE_CAPTURE:g} % capture: NO2 {len(base['no2'])}, PM2.5 {len(base['pm25'])}")
        return {"vintage": vintage_of(ver),
                "_files": [EVAL_FILE, META_FILE, BASE_FILE], "year": YEAR, "baseline": BASELINE, "version": ver,
                "stations": {eoi: meta[eoi] for eoi in sorted(used)}, "values": values, "baseline_values": base}
