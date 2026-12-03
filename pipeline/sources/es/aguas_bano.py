"""Bathing waters: the official 2025 class of every sampling point and the samples of 2024 and 2025 (Ministerio de
Sanidad, Náyade; RD 1341/2007 and Directive 2006/7/EC; DECISIONS A172, F169).

The ministry publishes, each season, an Excel workbook with every control sample (point, coordinates, date, intestinal
enterococci and E. coli) and a national report whose per-point tables give each point's class. The class is the
ministry's: the rule (RD 1341/2007, Anexos I and II) takes the 90th or 95th percentile of four seasons of samples, and
only the 2024 and 2025 workbooks are published (2022 and 2023 answer 404), so it cannot be recomputed here (A172).
`tools/aguas_bano_pdf.py`, run by hand with poppler, reads the classes and the report's totals into
data/aguas_bano.csv and data/aguas_bano_totales.csv, whose headers carry the SHA256 of each report; `process` refuses
a cached report whose SHA256 differs (the sisle precedent).

The ministry's legal notice allows reuse, commercial too, citing the source and the date of its last update
(https://www.sanidad.gob.es/avisoLegal/home.htm); the report itself «puede reproducirse sin permiso adicional, siempre
que se mencione la fuente».
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .sanidad import updated
from .sisle import read_csv as _read_hashed_csv
from .sisle import sha256

ID = "sanidad_aguas_bano"
BASE = "https://www.sanidad.gob.es/areas/sanidadAmbiental/calidadAguas/aguasBanno/publicaciones/"
HOMEPAGE = BASE + "home.htm"
LANDING = "home.htm"
SEASON = 2025
SAMPLES = {2025: "Base_de_datos_AB_2025.xlsx", 2024: "Base_de_datos_AB_2024.xlsx"}
REPORTS = {2025: "informeAguasBanno2025.pdf", 2024: "informeAguasBanno2024.pdf"}
URLS = {
    **{SAMPLES[y]: BASE + "docs/" + SAMPLES[y] for y in SAMPLES},
    REPORTS[2025]: BASE + "docs/" + REPORTS[2025],
    REPORTS[2024]: BASE + "informesAnteriores/docs/" + REPORTS[2024],
    LANDING: HOMEPAGE,
}
DATA = Path(__file__).parent / "data"
CSV_PATH = DATA / "aguas_bano.csv"
TOTALS_PATH = DATA / "aguas_bano_totales.csv"
CLASSES = ("excelente", "buena", "suficiente", "insuficiente", "sin_clasificar")
SEA, INLAND = "M", "C"
# A data year the landing page links: «Descargar datos 2026» or the workbook's own name.
LINKED_YEAR = re.compile(r"(?:Descargar\s+datos\s+|Base_de_datos_AB_)(20\d\d)", re.IGNORECASE)
# ES + NUTS3 (3) + 5 digits + M|C + INE municipality (5) + two or three characters: ES61100003M04003A2 is Adra, 04003;
# ES62000016M30016AA1 is Cartagena, 30016.
CODE = re.compile(r"^ES[0-9A-ZÑ]{3}[0-9A-ZÑ]{5}([MC])(\d{5})[0-9A-ZÑ]{2,3}$")
EXCEL_EPOCH = date(1899, 12, 30)
COLUMNS = {"AÑO": "year", "PROVINCIA": "province", "MUNICIPIO": "municipality", "ZONA DE BAÑO": "zone",
           "PM EUROSTAT": "code", "PUNTO DE MUESTREO": "name", "PUNTO MUESTREO": "name", "ETRS-89 LATITUD": "lat", "ETRS-89 LONGITUD": "lon",
           "FECHA MUESTREO": "date", "CCAA": "community"}


def parse_code(code: str) -> tuple[str, str] | None:
    """(kind M sea | C inland, INE municipality code) of a PM EUROSTAT code, or None when it does not follow the
    pattern."""
    m = CODE.match(code.strip().upper())
    return (m.group(1), m.group(2)) if m else None


def norm(text: str) -> str:
    """A name folded for the 2024 join: no accents, case, punctuation or repeated spaces."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).upper()
    return " ".join(re.sub(r"[^0-9A-Z]+", " ", t).split())


def class_id(text: str) -> str:
    """The report's class words → one of CLASSES («Sin Calificar» and «Sin clasificar» are one class)."""
    t = norm(text)
    if t.startswith("SIN C"):
        return "sin_clasificar"
    for c in CLASSES[:4]:
        if t == c.upper():
            return c
    raise ValueError(f"unknown class {text!r}")


def _float(v) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _iso(v) -> str | None:
    f = _float(v)
    return (EXCEL_EPOCH + timedelta(days=int(f))).isoformat() if f is not None else None


def read_samples(rows: list[list]) -> dict[str, dict]:
    """{code: point} from the rows of a samples sheet: the point's names and published lon/lat (the first sample's),
    the number of samples and the first and last sample dates."""
    header = None
    out: dict[str, dict] = {}
    for row in rows:
        cells = [str(c).strip() if c is not None else "" for c in row]
        if header is None:
            if "PM EUROSTAT" in cells:
                header = {COLUMNS[c]: i for i, c in enumerate(cells) if c in COLUMNS}
            continue
        get = lambda k: cells[header[k]] if header.get(k, len(cells)) < len(cells) else ""  # noqa: E731
        code = get("code").upper()
        if not code:
            continue
        p = out.get(code)
        when = _iso(get("date"))
        if p is None:
            p = out[code] = {"name": get("name"), "zone": get("zone"), "municipality_name": get("municipality"),
                             "province": get("province"), "community": get("community"),
                             "lon": _float(get("lon")), "lat": _float(get("lat")),
                             "n_samples": 0, "first": None, "last": None}
        p["n_samples"] += 1
        if when:
            p["first"] = min(filter(None, (p["first"], when)))
            p["last"] = max(filter(None, (p["last"], when)))
    return out


def read_totals(text: str) -> list[dict]:
    """The rows of aguas_bano_totales.csv (year, scope, class, count)."""
    _, rows = _read_hashed_csv(text)
    return [{**r, "year": int(r["year"]), "count": int(r["count"])} for r in rows]


def join_2024(classes_2024: list[dict], samples_2024: dict[str, dict]) -> dict[str, str]:
    """{code: 2024 class}: the 2024 report has no codes, so its rows are joined to the 2024 workbook by (municipality,
    point name), folded by norm(); a name that is not unique on either side is left out rather than guessed."""
    by_name: dict[tuple, list[str]] = {}
    for code, p in samples_2024.items():
        by_name.setdefault((norm(p["municipality_name"]), norm(p["name"])), []).append(code)
    seen: dict[tuple, int] = {}
    for r in classes_2024:
        k = (norm(r["municipality"]), norm(r["point"]))
        seen[k] = seen.get(k, 0) + 1
    out = {}
    for r in classes_2024:
        k = (norm(r["municipality"]), norm(r["point"]))
        codes = by_name.get(k, [])
        if len(codes) == 1 and seen[k] == 1:
            out[codes[0]] = r["class"]
    return out


def latest_published(html: str) -> int | None:
    """The newest data year the landing page links, or None."""
    return max((int(y) for y in LINKED_YEAR.findall(html)), default=None)


def interim(classes: list[dict], totals: list[dict], samples: dict[int, dict[str, dict]]) -> dict:
    """The interim (docs/DATA_CONTRACTS.md, sanidad_aguas_bano) from the CSV rows and both workbooks' points."""
    now = {r["code"].upper(): r for r in classes if int(r["year"]) == SEASON}
    before = join_2024([r for r in classes if int(r["year"]) == SEASON - 1], samples[SEASON - 1])
    points = {}
    for code, r in sorted(now.items()):
        parsed = parse_code(code)
        s = samples[SEASON].get(code)
        old = samples[SEASON - 1].get(code)
        src = s or old or {}
        points[code] = {
            "name": r["point"], "municipality_name": r["municipality"],
            "zone": src.get("zone"), "province": src.get("province"), "community": src.get("community"),
            "kind": parsed[0] if parsed else None, "municipality": parsed[1] if parsed else None,
            "lon": src.get("lon"), "lat": src.get("lat"),
            "coords_from": SEASON if s else (SEASON - 1 if old else None),
            "n_samples": s["n_samples"] if s else 0, "first": s["first"] if s else None,
            "last": s["last"] if s else None,
            "class_2025": r["class"], "class_2024": before.get(code),
        }
    n_2024 = sum(1 for r in classes if int(r["year"]) == SEASON - 1)
    return {"season": SEASON, "points": points, "totals": totals,
            "join_2024": {"rows": n_2024, "matched": len(before)}}


class AguasBano(Source):
    info = SourceInfo(
        id=ID,
        title="Bathing water quality in Spain (Náyade): samples of the 2024 and 2025 seasons and the national report "
        "2025 with every sampling point's class",
        publisher="Ministerio de Sanidad, Subdirección General de Sanidad Ambiental y Salud Laboral (Náyade)",
        homepage=HOMEPAGE,
        license="Reuse permitted, commercial too, citing the source and the date of its last update (Ministerio de "
        "Sanidad legal notice); the report may be reproduced without further permission, citing the source",
        description="Every bathing-water sampling point in Spain, sea and inland, with the class the ministry gave it "
        "for 2025 under RD 1341/2007 (Directive 2006/7/EC) from the samples of the 2022 to 2025 seasons: excellent, "
        "good, sufficient, poor or not classified. The class and the national totals are read from the report's "
        "tables; the position, the number of 2025 samples and their dates come from the samples workbooks of 2025 "
        "and 2024, the only ones published. The 2024 class comes from the 2024 report, joined by point name.",
        used_for=["Bathing water lens", "How far to the beach: the nearest excellent sea water",
                  "What's new: bathing waters"],
    )

    def fetch(self, force=False):
        for name in [*SAMPLES.values(), *REPORTS.values()]:
            self.download(URLS[name], name, force=force, expect_binary=True)
        self.download(HOMEPAGE, LANDING, force=True)  # a newer data year it links: check WARNs

    def process(self):
        hashes, rows = _read_hashed_csv(CSV_PATH.read_text(encoding="utf-8"))
        t_hashes, _ = _read_hashed_csv(TOTALS_PATH.read_text(encoding="utf-8"))
        for name in REPORTS.values():
            got = sha256(self.raw_dir / name)
            for want in (hashes.get(name), t_hashes.get(name)):
                if got != want:
                    raise RuntimeError(f"{name} has changed (SHA256 {got}, read from {want}): re-read it with "
                                       "tools/aguas_bano_pdf.py and update data/aguas_bano*.csv")
        classes = [{**r, "code": r["code"] or ""} for r in rows]
        totals = read_totals(TOTALS_PATH.read_text(encoding="utf-8"))
        samples = {}
        for year, name in SAMPLES.items():
            book = sheets(self.raw_dir / name)
            samples[year] = read_samples(next(iter(book.values())) if len(book) == 1 else
                                         next(v for k, v in book.items() if str(year) in k))
        manifest = read_manifest(self.id)
        landing = (self.raw_dir / LANDING).read_text(encoding="utf-8", errors="replace")
        files = [*SAMPLES.values(), *REPORTS.values()]
        when = updated(manifest.get(REPORTS[SEASON], {}))
        return {
            "vintage": f"temporada {SEASON}" + (f" (actualizado {when})" if when else ""),
            "_files": [*files, LANDING],
            # the landing page is fetched every time and only its newest data year is kept: its hash would make the
            # interim, and every build that reads it, change with any edit to the page
            "files": {n: {"url": URLS[n], "last_modified": manifest.get(n, {}).get("last_modified"),
                          "sha256": sha256(self.raw_dir / n)} for n in files},
            **interim(classes, totals, samples),
            "latest_published": latest_published(landing) or SEASON,
        }
