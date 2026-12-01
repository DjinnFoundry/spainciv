"""SISLE-SNS «Indicadores Resumen» reports (Ministerio de Sanidad PDFs) → pipeline/sources/es/data/sisle_listas_espera.csv.

Not part of the pipeline (it needs poppler's pdftotext); run it by hand when the ministry publishes a cut or revises a
report (sources/es/sisle.py refuses a cached PDF whose SHA256 is not the one in the CSV's header):

    UV_FROZEN=1 uv run python -m pipeline fetch sisle_listas_espera --country es
    mkdir -p /tmp/sisle && cp data/raw/sisle_listas_espera/*.pdf /tmp/sisle/
    for f in /tmp/sisle/*.pdf; do pdftotext -layout "$f" "${f%.pdf}.txt"; done
    python3 -I pipeline/sources/es/tools/sisle_pdf.py /tmp/sisle/LISTAS_*.txt /tmp/sisle/Datos_ccaa_*.txt \\
        pipeline/sources/es/data/sisle_listas_espera.csv

Every `X.txt` must sit next to the `X.pdf` it was made from: the CSV's header records the PDF's SHA256. A new cut is
its report added to sisle.REPORTS (and the per-community report to sisle.CROSS_CHECK), then the same commands.

What it reads from each report (`-layout` text):

* **The compact tables by community**, anchored on their chart titles («Lista de Espera Quirúrgica. SNS. Numero de
  Pacientes por 1000 habitantes», and the same for «de Consultas»): the 19 community rows and the TOTAL (SNS) row, the
  numeric tokens right after the name up to the first one that is not a number (chart labels share the lines). Surgery
  has 4 values (patients, rate per 1,000, % over six months, mean days), or 5 from 2025 (the count over six months
  before the %); consultations 3 (rate, mean days, % over 60 days). A name alone on its line takes the numbers of the
  next line that starts with one.
* **The specialty × community tables** of patients and mean days, for the latest cut, both lists; and the TOTAL
  column of the consultations' patients for every cut (the compact table has no count). The columns are ordered by the
  position of their names in the header, and TOTAL is first (up to 2024) or last (2025). A row must have every column,
  `-` being null; otherwise the script fails. Older reports leave some cells blank, so for them only a first TOTAL
  column is read.

The checks, any of which stops the script: Σ community patients = the SNS row's; the patient-weighted mean of the
communities' days within 1 day of the SNS row's (the glossary's own formula); Σ patients ÷ Σ (patients ÷ rate) within
0.05 of the SNS rate; per community, the population implied by surgery and by consultations (one denominator, the
tarjeta sanitaria) within 0.5 %; for the latest cut, surgery specialties summing to TOTAL and consultation specialties
(ten, not all) to no more than TOTAL, the compact table equal to the specialty tables' TOTAL, and the per-community
report (Datos_ccaa_…) equal to the summary when it is given; and, where a report has the consultations' summary by
specialty («Total primeras consultas…», up to 2024), the SNS share over 60 days of the compact table among the numbers
of its TOTAL row. A few published figures break a check and stay as published, listed in UNMATCHED_NATION_RATE and
UNMATCHED_POPULATION; the script prints them as notes and fails if one of them stops breaking it. A share listed in
UNMATCHED_SHARE is a misprint, so its cell is written empty.
"""

from __future__ import annotations

import csv
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

SURGERY, CONSULT = "surgery", "consult"
TOTAL, NATION = "TOTAL", "SNS"
# SISLE's community names, in its order, which is INE's 01-19.
COMMUNITIES = {
    "ANDALUCIA": "01", "ARAGON": "02", "PDO DE ASTURIAS": "03", "BALEARES": "04", "CANARIAS": "05",
    "CANTABRIA": "06", "CASTILLA Y LEON": "07", "CASTILLA-LA MANCHA": "08", "CATALUNA": "09",
    "COMUNIDAD VALENCIANA": "10", "EXTREMADURA": "11", "GALICIA": "12", "MADRID": "13", "MURCIA": "14",
    "C. FORAL DE NAVARRA": "15", "PAIS VASCO": "16", "RIOJA": "17", "CEUTA": "18", "MELILLA": "19",
}
# The specialties of each list as the ministry labels them, in the latest report's column order, with the header word
# that finds each column ("Digestivo" alone is the consultations' digestive medicine; "Gral" the general surgery one).
SPECIALTIES = {
    SURGERY: [("Cirugía General y de Digestivo", "General"), ("Ginecología", "Ginecología"),
              ("Oftalmología", "Oftalmología"), ("ORL", "ORL"), ("Traumatología", "Traumatología"),
              ("Urología", "Urología"), ("Cirugía Cardiaca", "Cardiaca"), ("Angiología/Cir. Vascular", "Vascular"),
              ("Cirugía Maxilofacial", "Maxilofacial"), ("Cirugía Pediátrica", "Pediátrica"),
              ("Cirugía Plástica", "Plástica"), ("Cirugía Torácica", "Torácica"), ("Neurocirugía", "Neurocirugía"),
              ("Dermatología", "Dermatología")],
    CONSULT: [("Ginecología", "Ginecología"), ("Oftalmología", "Oftalmología"), ("Traumatología", "Traumatología"),
              ("Dermatología", "Dermatología"), ("ORL", "ORL"), ("Neurología", "Neurología"),
              ("C.Gral y A.Digestivo", "Gral"), ("Urología", "Urología"), ("Digestivo", "Digestivo"),
              ("Cardiología", "Cardiología")],
}
COMPACT = re.compile(r"Lista de Espera (Quirúrgica|de Consultas)\. SNS\. Numero de Pacientes por 1000")
SECTION = re.compile(r"SITUACIÓN DE LA LISTA DE ESPERA (QUIRÚRGICA|(?:DE )?CONSULTAS)")
CUT = re.compile(r"(?:DATOS|Situación) A (\d{1,2}) DE (DICIEMBRE|JUNIO) DE (\d{4})", re.IGNORECASE)
TITLES = [
    ("patients", re.compile(r"Número de pacientes en espera estructural\s*$")),
    ("rate", re.compile(r"(Tasas de pacientes en espera|Pacientes) por 1000 habitantes\s*$")),
    ("days", re.compile(r"Tiempo medio de espera( \(días\))?(\s{2,}.*)?$")),
    ("share", re.compile(r"Porcentaje de pacientes (con más de seis meses de espera|que esperan más de (60|sesenta) "
                         r"días\*?)\s*$")),
]
NUMBER = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?%?|\d+(?:,\d+)?%?")
NULL = "-"
SUM_DAYS, SUM_RATE, SAME_POPULATION = 1, 0.05, 0.005  # the checks' tolerances (module docstring)
# Published figures that break a check and stay as published (printed as notes, never fixed here): the consultations'
# SNS rate of December 2019-2022 is not Σ patients ÷ Σ (patients ÷ rate) of the communities (55.3 against the printed
# 63.7 in 2019; the communities' figures agree with each other and with the SNS mean days, but the SNS row has no
# consultation count to compare theirs with), and two communities' surgery and consultation rates imply different
# populations in one cut. A cut or community not listed here still fails.
UNMATCHED_NATION_RATE = {("2019-12-31", "consult"), ("2020-12-31", "consult"), ("2021-12-31", "consult"),
                         ("2022-12-31", "consult")}
UNMATCHED_POPULATION = {("2020-12-31", "09"), ("2021-12-31", "18")}
# The consultations' SNS share over 60 days that the compact table misprints: December 2020 prints 0,5 % where the same
# report's summary by specialty gives 47,2 %. Its CSV cell is empty (a note), and the script fails if it stops differing.
UNMATCHED_SHARE = {("2020-12-31", CONSULT)}
SUMMARY = re.compile(r"Total primeras consultas")
SUMMARY_LINES = 10  # the summary's TOTAL row comes within this many lines of its title


class SisleError(ValueError):
    pass


def plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).upper()


NAMES = sorted(COMMUNITIES, key=len, reverse=True)


def community(line: str) -> tuple[str, str] | None:
    """(INE code or "TOTAL", the rest of the line) when the line starts with a community's name or TOTAL, in capitals
    as the tables write them ("Total de pacientes" in a header is not a row)."""
    stripped = line.strip()
    head = plain(stripped)
    for name in [*NAMES, TOTAL]:
        if (head.startswith(name) and (len(head) == len(name) or head[len(name)] == " ")
                and stripped[:len(name)].isupper()):
            return COMMUNITIES.get(name, TOTAL), stripped[len(name):]
    return None


def number(token: str) -> float | None:
    """A cell: '150.655' → 150655, '18,59' → 18.59, '49,1%' → 49.1, '-' → None; ValueError otherwise."""
    if token == NULL:
        return None
    if not NUMBER.fullmatch(token):
        raise ValueError(token)
    return float(token.rstrip("%").replace(".", "").replace(",", "."))


def leading_numbers(rest: str) -> list[float | None]:
    """The numbers at the start of a line's rest, up to the first token that is not one (a chart label)."""
    out = []
    for token in rest.split():
        try:
            out.append(number(token))
        except ValueError:
            break
    return out


def cut_of(text: str) -> str:
    m = CUT.search(text)
    if not m:
        raise SisleError("no «DATOS A dd DE … DE yyyy» line: not a SISLE report")
    day, month, year = m.groups()
    return f"{year}-{12 if month.upper() == 'DICIEMBRE' else 6:02d}-{int(day):02d}"


def compact(lines: list[str], start: int, lst: str) -> dict[str, list]:
    """{code or TOTAL: values} of the compact table whose chart title is on lines[start]."""
    out: dict[str, list] = {}
    k = start
    while k < len(lines) and TOTAL not in out:
        row = community(lines[k])
        k += 1
        if not row:
            continue
        code, rest = row
        values = leading_numbers(rest)
        if not values:  # the name alone: its numbers are on the next line that starts with one
            while k < len(lines) and not (values := leading_numbers(lines[k])):
                if community(lines[k]):
                    raise SisleError(f"{lst}: no numbers for {code} before the next community")
                k += 1
            k += 1
        if code in out:
            raise SisleError(f"{lst}: {code} twice in the compact table")
        out[code] = values
    widths = {len(v) for v in out.values()}
    allowed = {SURGERY: ({4}, {5}), CONSULT: ({3},)}[lst]
    if widths not in allowed:
        raise SisleError(f"{lst}: compact rows with {sorted(widths)} values, expected {[sorted(a) for a in allowed]}")
    missing = sorted(set(COMMUNITIES.values()) - set(out))
    if missing or TOTAL not in out:
        raise SisleError(f"{lst}: compact table lacks {missing or 'TOTAL'}")
    return out


def compact_figures(values: list, lst: str) -> dict:
    if lst == CONSULT:
        rate, days, share = values
        return {"rate": rate, "days": days, "share": share}
    patients, rate, *_over, share, days = values
    return {"patients": patients, "rate": rate, "days": days, "share": share}


def header_order(header: list[str], lst: str) -> list[str | None]:
    """The columns of a specialty table, left to right, as labels (None for TOTAL), from the x position of each
    column's word in the header lines."""
    at: dict[str, float] = {}
    for line in header:
        for m in re.finditer(r"\S+", line):
            word, x = m.group(0), (m.start() + m.end()) / 2
            for label, key in SPECIALTIES[lst] + [(None, TOTAL)]:
                hit = word == key if key in ("Digestivo", TOTAL, "ORL") else key in word
                if hit and (key == "Digestivo" or key not in at):  # Digestivo: the rightmost one
                    at[key] = max(x, at.get(key, x))
    keys = [k for _, k in SPECIALTIES[lst]] + [TOTAL]
    if missing := [k for k in keys if k not in at]:
        raise SisleError(f"{lst}: specialty header lacks {missing}")
    order = sorted(keys, key=lambda k: at[k])
    rest = [k for k in order if k != TOTAL]
    if rest != [k for _, k in SPECIALTIES[lst]] or order.index(TOTAL) not in (0, len(order) - 1):
        raise SisleError(f"{lst}: specialty columns in an unexpected order {order}")
    label = {k: l for l, k in SPECIALTIES[lst]}
    return [label.get(k) for k in order]


def specialty_table(lines: list[str], start: int, header: list[str], lst: str, total_only: bool
                    ) -> tuple[dict[str, dict], int]:
    """({code: {label or TOTAL: value}} of a specialty table whose first row is lines[start], the index after it).
    `total_only` reads only a first TOTAL column (older reports leave cells blank)."""
    order = header_order(header, lst)
    if total_only and order[0] is not None and order[-1] is not None:
        raise SisleError(f"{lst}: TOTAL is neither the first nor the last column")
    out: dict[str, dict] = {}
    k = start
    while k < len(lines) and len(out) < len(COMMUNITIES):
        if not lines[k].strip():
            k += 1
            continue
        row = community(lines[k])
        if not row or row[0] == TOTAL:
            break
        code, rest = row
        tokens = rest.split()
        try:
            values = [number(t) for t in tokens]
        except ValueError as e:
            raise SisleError(f"{lst}: {code}: cell {e} is not a number") from None
        if total_only and order[0] is None:
            if not values:
                raise SisleError(f"{lst}: {code}: no TOTAL")
            out[code] = {TOTAL: values[0]}
        elif len(values) != len(order):
            raise SisleError(f"{lst}: {code}: {len(values)} cells in a specialty row, expected {len(order)}")
        else:
            out[code] = {(label or TOTAL): v for label, v in zip(order, values)}
        k += 1
    if len(out) != len(COMMUNITIES):
        raise SisleError(f"{lst}: specialty table lacks {sorted(set(COMMUNITIES.values()) - set(out))}")
    return out, k


def summary_total(lines: list[str]) -> list[float | None] | None:
    """The numbers of the TOTAL row of the consultations' summary by specialty, or None when the report has none."""
    for k, line in enumerate(lines):
        if SUMMARY.search(line):
            for after in lines[k + 1:k + 1 + SUMMARY_LINES]:
                if (row := community(after)) and row[0] == TOTAL:
                    return leading_numbers(row[1])
            return None
    return None


def read_report(text: str, specialties: bool) -> dict:
    """{cut, compact: {list: {code|TOTAL: figures}}, tables: {(list, kind): {code: {col: value}}}, summary: the numbers
    of the consultations' summary TOTAL row or None} of a report; `specialties` reads every column of the specialty
    tables (the latest cut), else only the consultations' TOTAL."""
    lines = text.splitlines()
    out = {"cut": cut_of(text), "compact": {}, "tables": {}, "summary": summary_total(lines)}
    section, kind, header = None, None, []
    k = 0
    while k < len(lines):
        line = lines[k]
        stripped = line.strip()
        if m := COMPACT.search(line):
            lst = SURGERY if m.group(1) == "Quirúrgica" else CONSULT
            if lst not in out["compact"]:
                rows = compact(lines, k + 1 if not community(line) else k, lst)
                out["compact"][lst] = {c: compact_figures(v, lst) for c, v in rows.items()}
        if m := SECTION.search(line):
            section = SURGERY if m.group(1).startswith("QUIR") else CONSULT
            kind, header = None, []
            k += 1
            continue
        title = next((name for name, rx in TITLES if rx.match(stripped)), None)
        if title:
            kind, header = title, []
            k += 1
            continue
        row = community(line)
        if row and row[0] != TOTAL and leading_numbers(row[1]) and any("Ginecolog" in h for h in header):
            kind = kind or "patients"  # older reports give the consultations' first table no title
            wanted = specialties and kind in ("patients", "days") or (section == CONSULT and kind == "patients")
            if section and wanted and (section, kind) not in out["tables"]:
                table, k = specialty_table(lines, k, header, section, total_only=not specialties)
                out["tables"][(section, kind)] = table
            else:
                k += 1
            header = []
            continue
        if row:
            header = []
        else:
            header.append(line)
        k += 1
    return out


def sum_check(where: str, rows: dict[str, dict], nation: dict, errors: list[str], notes: list[str],
              rate_known: bool = False) -> None:
    """Σ patients, the weighted mean of days and the implied rate against the SNS row; a known unmatched rate
    (UNMATCHED_NATION_RATE) goes to `notes`, and fails if it matches after all (the list is stale)."""
    n = {c: r.get("patients") for c, r in rows.items()}
    if any(v is None for v in n.values()):
        errors.append(f"{where}: a community without patients")
        return
    total = sum(n.values())
    if nation.get("patients") is not None and total != nation["patients"]:
        errors.append(f"{where}: Σ community patients {total:.0f} ≠ SNS {nation['patients']:.0f}")
    mean = sum(n[c] * rows[c]["days"] for c in rows) / total
    if abs(mean - nation["days"]) > SUM_DAYS:
        errors.append(f"{where}: patient-weighted mean of days {mean:.1f}, SNS {nation['days']:.0f}")
    rate = total / sum(n[c] / rows[c]["rate"] for c in rows)
    off = abs(rate - nation["rate"]) > SUM_RATE
    message = f"{where}: implied rate {rate:.2f}, SNS {nation['rate']:.2f}"
    if off != rate_known:
        errors.append(message + (" (listed in UNMATCHED_NATION_RATE, but it matches)" if rate_known else ""))
    elif off:
        notes.append(message + " (as published)")


def share_check(report: dict, errors: list[str], notes: list[str]) -> None:
    """The compact table's SNS share of consultations among the numbers of the summary's TOTAL row; a listed misprint
    (UNMATCHED_SHARE) goes to `notes`, and fails if it agrees after all or there is no summary to compare it with."""
    cut, summary = report["cut"], report.get("summary")
    share = report["compact"][CONSULT][TOTAL]["share"]
    known = (cut, CONSULT) in UNMATCHED_SHARE
    if summary is None:
        if known:
            errors.append(f"{cut} consult: listed in UNMATCHED_SHARE, but the report has no summary by specialty")
        return
    off = share not in summary
    message = f"{cut} consult: SNS share {share} %, the summary by specialty {summary}"
    if off != known:
        errors.append(message + (" (listed in UNMATCHED_SHARE, but it agrees)" if known else ""))
    elif off:
        notes.append(message + " (misprint, written empty)")


def checks(report: dict, latest: bool, cross: dict | None = None, notes: list[str] | None = None) -> list[str]:
    """The arithmetic checks of one summary report (module docstring); [] when it passes. The known exceptions go to
    `notes`."""
    errors: list[str] = []
    notes = [] if notes is None else notes
    cut, comp, tables = report["cut"], report["compact"], report["tables"]
    for lst in (SURGERY, CONSULT):
        if lst not in comp:
            errors.append(f"{cut} {lst}: no compact table")
    if errors:
        return errors
    if (CONSULT, "patients") not in tables:
        return [f"{cut} consult: no table of patients by specialty"]
    surgery = {c: v for c, v in comp[SURGERY].items() if c != TOTAL}
    consult = {c: {**v, "patients": tables[(CONSULT, "patients")][c][TOTAL]} for c, v in comp[CONSULT].items()
               if c != TOTAL}
    for lst, rows in ((SURGERY, surgery), (CONSULT, consult)):
        sum_check(f"{cut} {lst}", rows, comp[lst][TOTAL], errors, notes, (cut, lst) in UNMATCHED_NATION_RATE)
    share_check(report, errors, notes)
    for c in surgery:
        pops = [r[c]["patients"] / r[c]["rate"] for r in (surgery, consult) if r[c]["rate"]]
        off = len(pops) == 2 and abs(pops[0] / pops[1] - 1) > SAME_POPULATION
        known = (cut, c) in UNMATCHED_POPULATION
        message = (f"{cut} {c}: population implied by surgery {pops[0]:.1f}k and consultations {pops[1]:.1f}k "
                   f"differ by more than {SAME_POPULATION:.1%}" if off else
                   f"{cut} {c}: listed in UNMATCHED_POPULATION, but its populations agree")
        if off != known:
            errors.append(message)
        elif off:
            notes.append(message + " (as published)")
    if not latest:
        return errors
    for lst in (SURGERY, CONSULT):
        for kind in ("patients", "days"):
            if (lst, kind) not in tables:
                errors.append(f"{cut} {lst}: no specialty table of {kind}")
    if errors:
        return errors
    for c, row in tables[(SURGERY, "patients")].items():
        parts = sum(v or 0 for k, v in row.items() if k != TOTAL)
        if parts != row[TOTAL]:
            errors.append(f"{cut} surgery {c}: specialties add up to {parts:.0f}, TOTAL {row[TOTAL]:.0f}")
        if row[TOTAL] != surgery[c]["patients"]:
            errors.append(f"{cut} surgery {c}: specialty TOTAL {row[TOTAL]:.0f}, compact {surgery[c]['patients']:.0f}")
    for c, row in tables[(CONSULT, "patients")].items():
        parts = sum(v or 0 for k, v in row.items() if k != TOTAL)
        if parts > row[TOTAL]:
            errors.append(f"{cut} consult {c}: specialties add up to {parts:.0f}, over TOTAL {row[TOTAL]:.0f}")
    for lst, rows in ((SURGERY, surgery), (CONSULT, consult)):
        for c, row in tables[(lst, "days")].items():
            if row[TOTAL] != rows[c]["days"]:
                errors.append(f"{cut} {lst} {c}: specialty TOTAL days {row[TOTAL]}, compact {rows[c]['days']}")
    if cross is not None:
        if cross["cut"] != cut:
            errors.append(f"cross-check report is of {cross['cut']}, not {cut}")
        for key in [(lst, kind) for lst in (SURGERY, CONSULT) for kind in ("patients", "days")]:
            if cross["tables"].get(key) != tables[key]:
                errors.append(f"{cut} {key[0]} {key[1]}: the per-community report differs from the summary")
    return errors


def share(v: float | None) -> float | None:
    return None if v is None else round(v / 100, 6)


def csv_rows(reports: list[dict]) -> list[list]:
    """Long rows: cut, list, community, specialty, patients, rate, days, share (empty = null)."""
    latest = max(r["cut"] for r in reports)
    out = []
    cell = lambda v: "" if v is None else str(int(v)) if float(v).is_integer() else repr(round(v, 6))
    for r in sorted(reports, key=lambda r: r["cut"]):
        for lst in (SURGERY, CONSULT):
            comp, tables = r["compact"][lst], r["tables"]
            counts = tables.get((lst, "patients"), {})
            for code in [*COMMUNITIES.values(), TOTAL]:
                f = comp[code]
                patients = f.get("patients", counts.get(code, {}).get(TOTAL))
                misprint = code == TOTAL and (r["cut"], lst) in UNMATCHED_SHARE
                out.append([r["cut"], lst, NATION if code == TOTAL else code, TOTAL, cell(patients), cell(f["rate"]),
                            cell(f["days"]), cell(None if misprint else share(f["share"]))])
                if r["cut"] != latest or code == TOTAL:
                    continue
                for label, _ in SPECIALTIES[lst]:
                    out.append([r["cut"], lst, code, label, cell(tables[(lst, "patients")][code][label]), "",
                                cell(tables[(lst, "days")][code][label]), ""])
    return out


def main(args: list[str]) -> None:
    *sources, dest = args
    texts = {Path(s): Path(s).read_text(encoding="utf-8") for s in sources}
    summaries = {p: t for p, t in texts.items() if COMPACT.search(t)}
    crosses = [p for p in texts if p not in summaries]
    if not summaries or len(crosses) > 1:
        sys.exit("give the summary reports and at most one per-community report")
    latest = max(cut_of(t) for t in summaries.values())
    reports, errors, notes = [], [], []
    cross = read_report(texts[crosses[0]], specialties=True) if crosses else None
    for path, text in sorted(summaries.items()):
        try:
            r = read_report(text, specialties=cut_of(text) == latest)
        except SisleError as e:
            sys.exit(f"{path.name}: {e}")
        errors += checks(r, r["cut"] == latest, cross if r["cut"] == latest else None, notes)
        reports.append(r)
    if len({r["cut"] for r in reports}) != len(reports):
        errors.append("two reports of one cut")
    if errors:
        sys.exit("checks failed:\n  " + "\n  ".join(errors))
    pdfs = [p.with_suffix(".pdf") for p in texts]
    if missing := [p.name for p in pdfs if not p.exists()]:
        sys.exit(f"no PDF beside {missing}: the CSV records each PDF's SHA256")
    with open(dest, "w", newline="", encoding="utf-8") as f:
        f.write("# SISLE-SNS (Ministerio de Sanidad), «Indicadores Resumen» by community and, for the latest cut, by "
                "specialty; read by tools/sisle_pdf.py.\n# share is a fraction; rate is per 1,000 people with a "
                "tarjeta sanitaria, as published; empty is null.\n")
        for p in sorted(pdfs, key=lambda p: p.name):
            f.write(f"# file={p.name} sha256={hashlib.sha256(p.read_bytes()).hexdigest()}\n")
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["cut", "list", "community", "specialty", "patients", "rate", "days", "share"])
        writer.writerows(csv_rows(reports))
    for n in sorted(notes):
        print(f"note: {n}")
    print(f"{len(reports)} cuts ({min(r['cut'] for r in reports)} to {latest}), all checks passed"
          + (" with the per-community report" if cross else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
