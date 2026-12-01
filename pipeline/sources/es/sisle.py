"""The national waiting lists of the public health system, SISLE-SNS (Ministerio de Sanidad; RD 605/2003; DECISIONS F119-F121).

Twice a year the ministry publishes the situation on 30 June and 31 December of the surgical waiting list and of the
list for a first specialist consultation, by autonomous community, as PDF reports made from Excel. There is no
machine-readable national edition (datos.gob.es has only Asturias' own list), so the figures come from the
«Indicadores Resumen» report of each December cut, read by hand with poppler (tools/sisle_pdf.py) into
data/sisle_listas_espera.csv. That CSV carries the SHA256 of every report it was read from; `process` refuses a cached
PDF whose SHA256 differs, so a revised report is re-read before the map repeats its old figures (the precedent is
censos_fauna).

The December 2025 report was rectified on 24 September 2026 (Castilla-La Mancha's surgical data, F121); the
rectified edition is the one read, and the ministry's clarifying note is cited. The ministry's legal notice allows
reuse, commercial too, citing the source and the date of its last update (https://www.sanidad.gob.es/avisoLegal/home.htm).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date
from pathlib import Path

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .sanidad import updated

ID = "sisle_listas_espera"
HOMEPAGE = "https://www.sanidad.gob.es/estadEstudios/estadisticas/inforRecopilaciones/listaEspera.htm"
EARLIER = "https://www.sanidad.gob.es/estadEstudios/estadisticas/inforRecopilaciones/listaEsperaInfAnt.htm"
DOCS = "https://www.sanidad.gob.es/estadEstudios/estadisticas/inforRecopilaciones/docs/"
LANDING = "listaEspera.htm"
# The «Indicadores Resumen» report of each cut read into the CSV, by cut.
REPORTS = {
    "2019-12-31": "LISTAS_PUBLICACION_dic19.pdf",
    "2020-12-31": "LISTAS_PUBLICACION_dic_2020.pdf",
    "2021-12-31": "LISTAS_PUBLICACION_dic21.pdf",
    "2022-12-31": "LISTAS_PUBLICACION_dic_2022.pdf",
    "2023-12-31": "LISTAS_PUBLICACION_dic2023.pdf",
    "2024-12-31": "LISTAS_PUBLICACION_dic2024.pdf",
    "2025-12-31": "LISTAS_PUBLICACION_Dic_2025_rectificado.pdf",
}
SURGERY, CONSULT = "surgery", "consult"  # the lists, as the CSV names them
CROSS_CHECK = "Datos_ccaa_dic2025_rectificado.pdf"  # the per-community report of the latest cut: its totals must match
NOTE = "Nota_Aclaratoria_Rectificacion_Dic_2025.pdf"  # the ministry's note on the rectification (F121)
RECTIFIED = {"date": "2026-09-24", "community": "08", "list": SURGERY, "note_url": DOCS + NOTE}
CSV_PATH = Path(__file__).parent / "data" / "sisle_listas_espera.csv"
LISTS = (SURGERY, CONSULT)
TOTAL = "TOTAL"
NATION = "SNS"
MONTHS = {"jun": 6, "dic": 12, "junio": 6, "diciembre": 12}
# A cut the landing page links: "…_dic2025…", "…_Dic_2025…", "…_jun26…", "…junio_2026…".
LINKED_CUT = re.compile(r"docs/[^\"'>]*?(dic|jun|diciembre|junio)_?(\d{4}|\d{2})(?!\d)", re.IGNORECASE)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(text: str) -> tuple[dict[str, str], list[dict]]:
    """({file: sha256} of the header comments, the rows) of sisle_listas_espera.csv; an empty cell is None."""
    hashes, body = {}, []
    for line in text.splitlines():
        if m := re.match(r"#\s*file=(\S+)\s+sha256=([0-9a-f]{64})", line):
            hashes[m.group(1)] = m.group(2)
        elif not line.startswith("#"):
            body.append(line)
    rows = [{k: (v if v != "" else None) for k, v in r.items()} for r in csv.DictReader(io.StringIO("\n".join(body)))]
    return hashes, rows


def latest_published(html: str) -> str | None:
    """The newest cut the landing page links, as the ISO date of its end (30 June or 31 December), or None."""
    cuts = []
    for word, year in LINKED_CUT.findall(html):
        y = int(year) + (2000 if len(year) == 2 else 0)
        month = MONTHS[word.lower()]
        cuts.append(date(y, month, 31 if month == 12 else 30).isoformat())
    return max(cuts, default=None)


def vintage(cut: str, manifest: dict) -> str:
    """'situación a 31-12-2025 (rectificado; actualizado 24-09-2026)': the cut, and the Last-Modified of its report
    as the licence asks to cite it. The source line puts it after the publisher, which already names SISLE-SNS and the
    ministry; texts_es.vintage gives its English."""
    report = REPORTS[cut]
    notes = ["rectificado"] if "rectificado" in report else []
    if when := updated(manifest.get(report, {})):
        notes.append(f"actualizado {when}")
    head = f"situación a {cut[8:]}-{cut[5:7]}-{cut[:4]}"
    return f"{head} ({'; '.join(notes)})" if notes else head


def _num(v: str | None, kind=float):
    return None if v is None else kind(float(v))


def interim(rows: list[dict]) -> dict:
    """The lists of the interim (docs/DATA_CONTRACTS.md, sisle_listas_espera) from the CSV rows."""
    cuts = sorted({r["cut"] for r in rows})
    latest = cuts[-1]
    out = {}
    for lst in LISTS:
        nation, comms = {}, {}
        for r in rows:
            if r["list"] != lst:
                continue
            cut, who, spec = r["cut"], r["community"], r["specialty"]
            fig = {"patients": _num(r["patients"], int), "rate": _num(r["rate"]), "days": _num(r["days"], int),
                   "share": _num(r["share"])}
            if who == NATION:
                if spec == TOTAL:
                    nation[cut] = {k: v for k, v in fig.items() if v is not None}
                continue
            c = comms.setdefault(who, {"series": {}, "latest": {"specialties": []}})
            if spec == TOTAL:
                c["series"][cut] = {"rate": fig["rate"], "days": fig["days"]}
                if cut == latest:
                    c["latest"].update({k: fig[k] for k in ("patients", "rate", "days", "share")})
            elif cut == latest:
                c["latest"]["specialties"].append({"name": spec, "patients": fig["patients"], "days": fig["days"]})
        for c in comms.values():
            c["series"] = dict(sorted(c["series"].items()))
        out[lst] = {"nation": dict(sorted(nation.items())), "communities": dict(sorted(comms.items()))}
    return {"cuts": cuts, "latest": latest, "lists": out}


class Sisle(Source):
    info = SourceInfo(
        id=ID,
        title="Waiting List Information System of the National Health System (SISLE-SNS): summary indicators, "
        "December cuts 2019-2025",
        publisher="Ministerio de Sanidad, SG de Información Sanitaria (SISLE-SNS, RD 605/2003)",
        homepage=HOMEPAGE,
        license="Reuse permitted, commercial too, citing the source and the date of its last update (Ministerio de "
        "Sanidad legal notice)",
        description="The surgical waiting list and the list for a first specialist consultation of the public health "
        "system, by autonomous community and specialty, on 31 December of 2019 to 2025: patients waiting, patients per "
        "1,000 people with a health card, mean days already waited and the share waiting over six months (surgery) or "
        "60 days (consultations). Read from the ministry's PDF reports, the latest in its rectified edition of "
        "24-09-2026. Earlier reports: " + EARLIER,
        used_for=["Surgery wait and Specialist wait lenses", "What's new: the surgical waiting list"],
    )

    def fetch(self, force=False):
        for name in [*REPORTS.values(), CROSS_CHECK, NOTE]:
            self.download(DOCS + name, name, force=force, expect_binary=True)
        self.download(HOMEPAGE, LANDING, force=True)  # the newest cut it links: check NOTEs a newer one

    def process(self):
        hashes, rows = read_csv(CSV_PATH.read_text(encoding="utf-8"))
        for name in [*REPORTS.values(), CROSS_CHECK]:
            got, want = sha256(self.raw_dir / name), hashes.get(name)
            if got != want:
                raise RuntimeError(f"{name} has changed (SHA256 {got}, read from {want}): re-read it with "
                                   "tools/sisle_pdf.py and update data/sisle_listas_espera.csv")
        manifest = read_manifest(self.id)
        data = interim(rows)
        landing = (self.raw_dir / LANDING).read_text(encoding="utf-8", errors="replace")
        files = [*REPORTS.values(), CROSS_CHECK, NOTE, LANDING]
        return {
            "vintage": vintage(data["latest"], manifest),
            "_files": files,
            "files": {n: {"url": HOMEPAGE if n == LANDING else DOCS + n,
                          "last_modified": manifest.get(n, {}).get("last_modified"),
                          "sha256": sha256(self.raw_dir / n)} for n in files},
            **data, "latest_published": latest_published(landing) or data["latest"], "rectified": RECTIFIED,
        }
