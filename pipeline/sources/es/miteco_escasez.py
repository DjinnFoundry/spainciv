"""The official monthly scarcity scenario of each Unidad Territorial de Escasez (UTE) of the intercommunity
demarcations, January 2019 to the latest month, on the units' polygons (DECISIONS F159, A152, E418).

Two parts:

* **MITECO's reports** («Informe mensual de seguimiento de la situación de sequía y escasez», Observatorio Nacional de
  la Sequía): Annex 3 prints, per demarcation, each UTE's status index for the last twelve months, and its scenario
  (Normalidad, Prealerta, Alerta, Emergencia) only as the colour of the cell. The November report covers November to
  October, so the eight November reports of REPORTS give every month from January 2019 (the 2019 report starts with
  the 2018 plans in force) to October 2026. The November 2026 report prints all twelve months on the 2026 plans' units,
  but those plans compute the scenarios only from June 2026 (NEW_PLANS_FROM); the June 2026 report gives June 2025 to
  May 2026 on the 2018 units. A month takes only the rows of the plan in force (`plan_of`), and of those the later
  report's; a NOTE lists where two reports differ. tools/escasez_pdf.py reads the reports by hand into
  data/escasez_ute.csv, whose header keeps each PDF's SHA256; `process` refuses a cached PDF with another one.
  The November 2026 table misprints one row: its Órbigo (ES020_0302) carries Torío y Bernesga's values for November
  2025 to May 2026, and the old Órbigo's sit on the Tuerto row (the June 2026 report, page 32 of October's, agree);
  those months are the 2018 plans', so the misprint never reaches the map (tests/test_miteco_escasez.py checks it).
* **The units' polygons**: the Dirección General del Agua's layer «Unidades Territoriales de Escasez» on ArcGIS Online
  (ESCASEZ_UT_corr, served by EMGRISA, medio propio of the AGE): 126 polygons coded as the 2018 plans code their units.
  The query asks for them generalised to MAX_OFFSET degrees (the full-resolution answer did not arrive in two minutes)
  and is checked complete against its count (arcgis.fetch_layer). The item states no licence; it is reused as public-sector
  information of the AGE citing MITECO and EMGRISA, as the user decided on 3 December 2026 (F159, with the fallback).

Units to polygons (data/escasez_ute_crosswalk.csv, by hand): every unit and plan of the CSV names its polygon and why.
The 2018 units have the polygon's code; the report of October 2026 prints each 2018 unit and its 2026 unit on one row,
which matches the 2026 units, renumbered in the Tajo, by MITECO's own pairing and never by code. Two 2026 units split a
2018 one (Tuerto and Órbigo, Bajo Ebro and Ciurana: `part_of`); Ceuta and Melilla have one unit each and no polygon
(`city`: the city's territory). The process fails on a CSV unit missing from the crosswalk, a crosswalk row no CSV
unit uses, a polygon no row uses, or a row whose printed name is not the CSV's.

Checks against the memorias (data/escasez_memoria_totales.csv): the units in Emergencia and in Alerta per demarcation
at the end of each report, and for November 2026 the month before, as its prose says, must equal what the colours
give (an empty Alerta count is one the prose does not state, and is not checked). Where the prose names the units
(data/escasez_memoria_unidades.csv), their codes must be the colours' too. The November 2026 report disagrees with
itself: its prose keeps Cuencas del Irati, Arga y Ega in Emergencia in September and October 2026, while its table
colours Irati Normalidad (index 0.590 and 0.580) and Cuencas del Aragón y Arba Emergencia (0.120 and 0.080), so the
Ebro's count is three either way. The tables win, and the index agrees with them; PROSE_CONFLICTS lists the four cells
so that the next disagreement fails.

Two reports also differ on June 2025: both print Sil Inferior (ES010_04) at 0.499 and Cabe (ES010_05) at 0.493, the
November 2025 report coloured Normalidad and the June 2026 report Prealerta. The later report wins (latest_wins), and
tests/test_miteco_escasez.py pins both cells.
"""

from __future__ import annotations

import csv
import io
import re
import calendar
from collections import Counter
from pathlib import Path

from ...core.fetch import sha256_of
from ...core.source import Source, SourceInfo
from .arcgis import count_file, fetch_layer, read_layer

PAGE = "https://www.miteco.gob.es/es/agua/temas/observatorio-nacional-de-la-sequia/informes-mapas-seguimiento.html"
BASE = "https://www.miteco.gob.es/content/dam/miteco/es/agua/temas/observatorio-nacional-de-la-sequia/"
# Report month → file: each November report covers the twelve months to the end of October (2019's from January); the
# June 2026 report, June 2025 to May 2026 in the 2018 plans, the last months before the 2026 plans (NEW_PLANS_FROM).
REPORTS = {
    "2019-11": "informe_se_nov_2019_tcm30-506717.pdf",
    "2020-11": "informe_se_nov_2020_tcm30-524387.pdf",
    "2021-11": "informe_se_nov_2021_tcm30-533359.pdf",
    "2022-11": "informe_se_nov_2022_tcm30-547850.pdf",
    "2023-11": "2311-Informe_SE_nov_2023.pdf",
    "2024-11": "2411-Informe_SE_nov_2024.pdf",
    "2025-11": "2511-Informe_SE_nov_2025.pdf",
    "2026-06": "2606-Informe_SE_jun_2026.pdf",
    "2026-11": "2611-Informe_SE_nov_2026.pdf",
}
LAYER_ITEM = "https://www.arcgis.com/home/item.html?id=5f38d76e20c643c2844a2c06b838751e"
LAYER = "https://services-eu1.arcgis.com/ngoYEwr3unPU39yS/arcgis/rest/services/ESCASEZ_UT_corr/FeatureServer/0/query"
LAYER_FILE = "ute.json"
MAX_OFFSET = 0.001  # degrees, about 100 m: the layer's polygons generalised by the server
LAYER_UNITS = 126
# The crosswalk's `source` keys (data/escasez_ute_crosswalk.csv).
CROSSWALK_SOURCES = {"capa": LAYER_ITEM, "informe_2026_10": BASE + "2610-Informe_SE_oct_2026.pdf",
                     "informe_2026_11": BASE + REPORTS["2026-11"]}
DATA = Path(__file__).resolve().parent / "data"
CSV_FILE, CROSSWALK_FILE, MEMORIA_FILE = "escasez_ute.csv", "escasez_ute_crosswalk.csv", "escasez_memoria_totales.csv"
MEMORIA_UNITS_FILE = "escasez_memoria_unidades.csv"
# Where a memoria's prose and its own tables disagree on which unit is in a scenario: {(month, scenario, code): why}.
# The tables win (their colours are the scenario the lens paints; the prose has no index); every entry must still be a
# difference, so a corrected PDF fails too.
PROSE_CONFLICTS = {
    ("2026-09", "E", "ES091_16"): "the November 2026 prose keeps Irati, Arga y Ega in Emergencia; its table colours it "
                                  "Normalidad, index 0.590 (page 51)",
    ("2026-09", "E", "ES091_15"): "the November 2026 table colours Aragón y Arba Emergencia, index 0.120 (page 51); the "
                                  "prose does not name it",
    ("2026-10", "E", "ES091_16"): "the November 2026 prose keeps Irati, Arga y Ega in Emergencia; its table colours it "
                                  "Normalidad, index 0.580 (page 51)",
    ("2026-10", "E", "ES091_15"): "the November 2026 table colours Aragón y Arba Emergencia, index 0.080 (page 51); the "
                                  "prose does not name it",
}
NEW_PLANS_FROM = "2026-06"  # Orden TED/601/2026 (BOE 15 June 2026): the 2026 plans compute the scenarios from June
SCENARIO = {"N": 0, "P": 1, "A": 2, "E": 3}
NONE = "-"  # a month without a scenario in a unit's string
RELATIONS = ("same", "part_of", "city")
# The demarcations as the reports name them; Ceuta's and Melilla's units are the cities' territory (province code).
DISTRICTS = {"ES010": "Miño-Sil", "ES017": "Cantábrico Oriental", "ES018": "Cantábrico Occidental", "ES020": "Duero",
             "ES030": "Tajo", "ES040": "Guadiana", "ES050": "Guadalquivir", "ES070": "Segura", "ES080": "Júcar",
             "ES091": "Ebro", "ES150": "Ceuta", "ES160": "Melilla"}
CITIES = {"ES150_01": "51", "ES160_01": "52"}
# Names the tables misprint, as the other reports write them.
NAME_FIXES = {"Freneda": "Fresneda", "Cuencas del Irati. Arga y Ega": "Cuencas del Irati, Arga y Ega",
              "Cuencas del Bayas. Zadorra e Inglares": "Cuencas del Bayas, Zadorra e Inglares",
              "Abastecim.": "Abastecimiento", "Occid.": "Occidental", "Gasset-Torre Abraham": "Gasset-Torre de Abraham",
              "Alto Zujar": "Alto Zújar", "desemboc.": "desembocadura"}
DIGITS = 5


class EscasezError(ValueError):
    pass


def clean_name(name: str) -> str:
    """A printed name as it reads: a line break inside a hyphenated name joined («Gállego- Cinca» → «Gállego-Cinca»),
    NAME_FIXES applied, the 2018 tables' «(y Global)» left out."""
    name = re.sub(r"-\s+", "-", " ".join(name.split())).replace(" (y Global)", "")
    for wrong, right in NAME_FIXES.items():
        name = re.sub(rf"(?<!\w){re.escape(wrong)}(?!\w)", right, name)
    return name


# --- the CSV -------------------------------------------------------------------------------------------------------
def read_csv(text: str) -> tuple[dict[str, str], list[dict]]:
    """({file: sha256} of the header comments, the rows) of escasez_ute.csv."""
    hashes = {m[1]: m[2] for line in text.splitlines()
              if (m := re.match(r"#\s*file=(\S+)\s+sha256=([0-9a-f]{64})", line))}
    rows = list(csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#")))
    return hashes, rows


def index_of(text: str) -> int | None:
    """A printed index in thousandths: '0,433' and '0.433' → 433, '0.19' → 190, '' → None."""
    if not text:
        return None
    value = round(float(text.replace(",", ".")) * 1000) if re.fullmatch(r"[01][.,]\d{1,3}", text) else None
    if value is None or value > 1000:
        raise EscasezError(f"index {text!r} is not a number between 0 and 1 as the tables print it")
    return value


def check_hashes(hashes: dict[str, str], raw_dir: Path) -> None:
    """Every report of REPORTS in the CSV's header, with the SHA256 of the cached PDF."""
    if missing := sorted(set(REPORTS.values()) - set(hashes)):
        raise EscasezError(f"{CSV_FILE} has no rows from {missing}: run tools/escasez_pdf.py (A152)")
    if extra := sorted(set(hashes) - set(REPORTS.values())):
        raise EscasezError(f"{CSV_FILE} reads reports that REPORTS does not list: {extra}")
    for name, want in hashes.items():
        path = raw_dir / name
        if not path.exists():
            raise EscasezError(f"{name} is not cached: run fetch miteco_escasez")
        if (got := sha256_of(path)) != want:
            raise EscasezError(f"{name}: SHA256 {got}, the CSV was read from {want}; MITECO changed the PDF, run "
                               "tools/escasez_pdf.py again (A152)")


# --- the crosswalk -----------------------------------------------------------------------------------------------
def read_crosswalk(text: str) -> dict[tuple[str, str], dict]:
    """{(plan, code): row} of escasez_ute_crosswalk.csv."""
    out = {}
    for r in csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#")):
        key = (r["plan"], r["code"])
        if key in out:
            raise EscasezError(f"{CROSSWALK_FILE}: {key} twice")
        if r["relation"] not in RELATIONS or r["source"] not in CROSSWALK_SOURCES:
            raise EscasezError(f"{CROSSWALK_FILE}: {key} has relation {r['relation']!r}, source {r['source']!r}")
        if (r["relation"] == "city") != (r["geometry"] in CITIES):
            raise EscasezError(f"{CROSSWALK_FILE}: {key} → {r['geometry']} as {r['relation']}")
        out[key] = r
    return out


def check_crosswalk(rows: list[dict], crosswalk: dict, geometry: set[str]) -> None:
    """Both ways complete: every unit of the CSV has a row with its printed name, every row a unit, every polygon a
    row, and every row a polygon or a city."""
    units = {(r["plan"], r["code"]): r["name"] for r in rows}
    if missing := sorted(set(units) - set(crosswalk)):
        raise EscasezError(f"{CROSSWALK_FILE}: no row for {missing}")
    if unused := sorted(set(crosswalk) - set(units)):
        raise EscasezError(f"{CROSSWALK_FILE}: rows for units the CSV does not have: {unused}")
    if renamed := [f"{k}: {crosswalk[k]['name']!r} ≠ {n!r}" for k, n in units.items() if crosswalk[k]["name"] != n]:
        raise EscasezError(f"{CROSSWALK_FILE}: printed names differ: {renamed[:5]}")
    targets = {r["geometry"] for r in crosswalk.values()}
    if nowhere := sorted(t for t in targets if t not in geometry and t not in CITIES):
        raise EscasezError(f"{CROSSWALK_FILE}: polygons not in the layer: {nowhere}")
    if unmatched := sorted(geometry - targets):
        raise EscasezError(f"{CROSSWALK_FILE}: polygons no unit uses: {unmatched}")


# --- months ------------------------------------------------------------------------------------------------------
def month_range(first: str, last: str) -> list[str]:
    y, m = map(int, first.split("-"))
    out = []
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def plan_of(month: str) -> str:
    """The plans in force in a month: the 2018 ones (Orden TEC/1399/2018) before NEW_PLANS_FROM, then the 2026 ones."""
    return "2026" if month >= NEW_PLANS_FROM else "2018"


def latest_wins(rows: list[dict], crosswalk: dict) -> tuple[dict, list[str]]:
    """{(target, month): row}: for each polygon or part (a `part_of` row's own code) and month, the row of the latest
    report among those on the units of the plan in force (plan_of); and the differences between reports for one
    target and month, for a NOTE. A report that reprints earlier months on the next plan's units is not used for
    them."""
    out, notes = {}, []
    for r in sorted(rows, key=lambda r: r["report"]):
        if r["plan"] != plan_of(r["month"]):
            continue
        x = crosswalk[(r["plan"], r["code"])]
        key = (r["code"] if x["relation"] == "part_of" else x["geometry"], r["month"])
        if (old := out.get(key)) and (old["scenario"], old["index"]) != (r["scenario"], r["index"]):
            notes.append(f"{key[0]} {key[1]}: report {old['report']} {old['scenario']} {old['index'] or old['text']}, "
                         f"report {r['report']} {r['scenario']} {r['index'] or r['text']}")
        out[key] = r
    return out, notes


def series(cells: dict, target: str, months: list[str]) -> tuple[str, list[int | None]]:
    """(one scenario letter per month as its digit, NONE where missing; the index in thousandths per month)."""
    got = [cells.get((target, m)) for m in months]
    return ("".join(str(SCENARIO[r["scenario"]]) if r else NONE for r in got),
            [index_of(r["index"]) if r else None for r in got])


def first_month(code: str, months: list[str], scenario: str) -> str:
    """The first month a part of a split unit has a scenario."""
    if (m := next((m for m, c in zip(months, scenario) if c != NONE), None)) is None:
        raise EscasezError(f"{code}: a part with no month")
    return m


def worst(strings: list[str]) -> str:
    """Month by month, the most severe scenario of several units' strings (NONE where none has one)."""
    return "".join(max((c for c in col if c != NONE), default=NONE) for col in zip(*strings))


# --- the memorias' counts -------------------------------------------------------------------------------------------
def read_memorias(text: str) -> dict[str, tuple[str, dict[str, tuple[int, int | None]]]]:
    """{month: (report file, {district: (Emergencia, Alerta or None where the prose does not state it)})} of
    escasez_memoria_totales.csv. A month with one Alerta count missing has none: its prose does not give them all."""
    out: dict[str, tuple[str, dict]] = {}
    for r in csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#")):
        out.setdefault(r["month"], (r["report"], {}))[1][r["district"]] = (
            int(r["emergencia"]), int(r["alerta"]) if r["alerta"] else None)
    return {m: (f, {d: (e, a if all(v[1] is not None for v in ds.values()) else None) for d, (e, a) in ds.items()})
            for m, (f, ds) in out.items()}


def memoria_totals(text: str | None = None) -> dict[str, tuple[int, int | None]]:
    """{month: (units in Emergencia, in Alerta or None)} in the whole of the intercommunity demarcations, as the
    memorias say (read_memorias; the repository's file when `text` is None)."""
    if text is None:
        text = (DATA / MEMORIA_FILE).read_text(encoding="utf-8")
    return {m: (sum(e for e, _ in ds.values()), None if any(a is None for _, a in ds.values())
                else sum(a for _, a in ds.values())) for m, (_, ds) in read_memorias(text).items()}


def check_memorias(text: str, rows: list[dict]) -> list[tuple[str, int, int | None]]:
    """Compare the memorias' Emergencia and Alerta counts per demarcation with the scenarios of the report that
    states them (each unit as its table prints it, its plan's codes); a demarcation a month leaves out has none in
    either. Fail on any difference. Returns (month, E, A or None) per month."""
    report_month = {f: m for m, f in REPORTS.items()}
    totals = memoria_totals(text)
    out, bad = [], []
    for month, (file, by_district) in sorted(read_memorias(text).items()):
        report = report_month.get(file)
        got = Counter((r["code"][:5], r["scenario"]) for r in rows if r["month"] == month and r["report"] == report)
        if not got:
            bad.append(f"{month}: no rows of {file}")
            continue
        alerts = totals[month][1] is not None
        for d in DISTRICTS:
            e, a = by_district.get(d, (0, 0 if alerts else None))
            mine = (got[(d, "E")], got[(d, "A")])
            if mine[0] != e or (a is not None and mine[1] != a):
                bad.append(f"{month} {d}: the colours give {mine} in Emergencia and Alerta, the memoria {(e, a)}")
        out.append((month, *totals[month]))
    if bad:
        raise EscasezError(f"{MEMORIA_FILE}: {'; '.join(bad)}")
    return out


def check_memoria_units(text: str, rows: list[dict]) -> int:
    """Compare the units a memoria names in a scenario (escasez_memoria_unidades.csv) with the units the colours of the
    same report put there, for each (month, demarcation, scenario) the file lists. Every difference must be in
    PROSE_CONFLICTS and every entry of PROSE_CONFLICTS must be a difference; fail otherwise. Returns the units checked."""
    report_month = {f: m for m, f in REPORTS.items()}
    named: dict[tuple[str, str, str], set[str]] = {}
    report: dict[str, str | None] = {}
    for r in csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#")):
        named.setdefault((r["month"], r["district"], r["scenario"]), set()).add(r["code"])
        report[r["month"]] = report_month.get(r["report"])
    found = set()
    for (month, district, scenario), codes in named.items():
        coloured = {r["code"] for r in rows if r["report"] == report[month] and r["month"] == month
                    and r["code"][:5] == district and r["scenario"] == scenario}
        found |= {(month, scenario, c) for c in codes ^ coloured}
    bad = [f"{m} {c}: the prose and the colours disagree on {s}" for m, s, c in sorted(found - set(PROSE_CONFLICTS))]
    bad += [f"{m} {c} {s}: in PROSE_CONFLICTS but the prose and the colours agree"
            for m, s, c in sorted(set(PROSE_CONFLICTS) - found)]
    if bad:
        raise EscasezError(f"{MEMORIA_UNITS_FILE}: {'; '.join(bad)}")
    return sum(len(c) for c in named.values())


# --- the document ------------------------------------------------------------------------------------------------
def rings_of(feature: dict) -> list[list[list[float]]]:
    return [[[round(x, DIGITS), round(y, DIGITS)] for x, y in ring] for ring in feature["geometry"]["rings"]]


def parse(rows: list[dict], crosswalk: dict, features: list[dict], expected: int = LAYER_UNITS) -> dict:
    """The interim document (docs/DATA_CONTRACTS.md, miteco_escasez interim); `expected` polygons in the layer."""
    polygons = {f["attributes"]["ESCASEZ_UT"]: f for f in features}
    if len(polygons) != len(features) or len(features) != expected:
        raise EscasezError(f"{LAYER_FILE}: {len(features)} features, {len(polygons)} codes; {expected} expected")
    check_crosswalk(rows, crosswalk, set(polygons))
    months = month_range(min(r["month"] for r in rows), max(r["month"] for r in rows))
    cells, notes = latest_wins(rows, crosswalk)
    by_target: dict[str, list[dict]] = {}
    for x in crosswalk.values():
        by_target.setdefault(x["geometry"], []).append(x)
    units = []
    for code in sorted(by_target):
        xs = by_target[code]
        parts = sorted((x for x in xs if x["relation"] == "part_of"), key=lambda x: x["code"])
        # Each plan's printed name (check_crosswalk: the crosswalk's is the CSV's); a split polygon has only 2018's.
        names = {x["plan"]: clean_name(x["name"]) for x in sorted(xs, key=lambda x: x["plan"])
                 if x["relation"] != "part_of"}
        scenario, index = series(cells, code, months)
        unit = {"code": code, "names": names, "district": code[:5], "scenario": scenario, "index": index}
        if parts:
            part_series = [(x, *series(cells, x["code"], months)) for x in parts]
            unit["parts"] = [{"code": x["code"], "name": clean_name(x["name"]), "from": first_month(x["code"], months, s),
                              "scenario": s, "index": i} for x, s, i in part_series]
            unit["scenario"] = worst([scenario] + [s for _, s, _ in part_series])
        if code in CITIES:
            unit["province"] = CITIES[code]
        else:
            f = polygons[code]
            unit["layer_km2"] = round(f["attributes"]["Sup_km2"], 1)
            unit["rings"] = rings_of(f)
        units.append(unit)
    return {"months": months, "plans": [plan_of(m) for m in months],
            "districts": dict(sorted(DISTRICTS.items())), "units": units, "notes": notes}


def vintage(month: str) -> str:
    """The last day of the latest month, as an English vintage ('31 October 2026'; texts_es.vintage translates it)."""
    y, m = map(int, month.split("-"))
    return f"{calendar.monthrange(y, m)[1]} {calendar.month_name[m]} {y}"  # the C locale's English names


class MitecoEscasez(Source):
    info = SourceInfo(
        id="miteco_escasez",
        title="Monthly scarcity scenarios of the scarcity units of the drought plans, and their polygons",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (Observatorio Nacional de la Sequía; "
                  "Dirección General del Agua; polygons served by EMGRISA)",
        homepage=PAGE,
        license="Public-sector information reusable citing the source and the update date (Ley 37/2007, RD 1495/2011 "
                "art. 7, the Ministry's legal notice); the polygons' item states no licence and is reused as the AGE's "
                "public-sector information, citing MITECO and EMGRISA (DECISIONS F159)",
        description="The scarcity scenario (normal, pre-alert, alert, emergency) and the status index of each "
        "scarcity unit of the intercommunity river basin districts, month by month since January 2019, read from the "
        "colour of the cells of Annex 3 of the Ministry's monthly drought and scarcity reports (one report a year, "
        "each covering twelve months, and the June 2026 report for the last months of the 2018 plans) and checked against the counts each report's text gives. The units are placed "
        "on the Directorate-General for Water's polygons of the 2018 drought plans; the units of the 2026 plans are "
        "matched to them as the report of October 2026 pairs them. The intracommunity districts (the Galician coast, "
        "the internal basins of Catalonia and the Basque Country, the three Andalusian ones), the Balearic and the "
        "Canary Islands publish their own plans and are not in these reports. MITECO does not endorse this map.",
        used_for=["Water scarcity lens", "Land advisor: units in Emergencia and Alerta", "What's new",
                  "Unciv mod: the drought event"],
    )

    def fetch(self, force=False):
        for name in REPORTS.values():
            self.download(BASE + name, name, force=force, expect_binary=True)
        fetch_layer(self, LAYER, {"outFields": "ESCASEZ_UT,Sup_km2", "outSR": 4326, "maxAllowableOffset": MAX_OFFSET,
                                  "geometryPrecision": DIGITS}, LAYER_FILE, force)

    def process(self):
        hashes, rows = read_csv((DATA / CSV_FILE).read_text(encoding="utf-8"))
        check_hashes(hashes, self.raw_dir)
        totals = check_memorias((DATA / MEMORIA_FILE).read_text(encoding="utf-8"), rows)
        named = check_memoria_units((DATA / MEMORIA_UNITS_FILE).read_text(encoding="utf-8"), rows)
        crosswalk = read_crosswalk((DATA / CROSSWALK_FILE).read_text(encoding="utf-8"))
        doc = parse(rows, crosswalk, read_layer(self.raw_dir, LAYER_FILE))
        for note in doc["notes"]:
            print(f"    NOTE {note}")
        print(f"    {len(doc['units'])} units, {doc['months'][0]}…{doc['months'][-1]}; memorias match "
              + ", ".join(f"{m} {e}E/{'?' if a is None else a}A" for m, e, a in totals)
              + f"; {named} units the prose names checked against the colours, {len(PROSE_CONFLICTS)} known conflicts")
        return {**doc, "vintage": vintage(doc["months"][-1]),
                "_files": [*REPORTS.values(), LAYER_FILE, count_file(LAYER_FILE)]}
