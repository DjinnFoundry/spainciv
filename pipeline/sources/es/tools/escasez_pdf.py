"""MITECO's monthly drought and scarcity reports (PDF) → pipeline/sources/es/data/escasez_ute.csv.

Not part of the pipeline (it needs poppler's pdftotext and pdftocairo); run it by hand when the ministry publishes a
report (sources/es/miteco_escasez.py refuses a cached PDF whose SHA256 is not the one in the CSV's header):

    UV_FROZEN=1 uv run python -m pipeline fetch miteco_escasez --country es
    python3 -I pipeline/sources/es/tools/escasez_pdf.py data/raw/miteco_escasez/*.pdf \\
        pipeline/sources/es/data/escasez_ute.csv

A new report is its file added to miteco_escasez.REPORTS, then the same two commands. Each run reads every report
again (about ten seconds for eight); the CSV is rewritten whole. DECISIONS A152.

What it reads. Annex 3 of each report has, per demarcation, a table «Indicadores y escenarios de escasez. Evolución
mensual»: one row per scarcity unit (UTE: its code, its name, which may wrap onto a second line, and the status index
of each month), and the scenario of each month is only the fill colour of its cell, with a legend «Normalidad /
Prealerta / Alerta / Emergencia» under the table. The index does not give the scenario: the plans enter and leave a
scenario after some months in a band. So per page with such a table:

1. `pdftotext -bbox` gives every word with its box and `pdftocairo -svg` every filled path, both in points from the
   page's top-left corner (cairo's transforms applied here). The fill is read from the drawing, not from a picture of
   the page, so there is no antialiasing to guess through.
2. The table runs from its heading down to the caption under it («Evolución de los indicadores…» or «Escenarios:»);
   its header row has one or two blocks «COD UTE <months>» (in the reports of July to October 2026 the old plan's
   months sit on the left and the new plan's on the right).
3. The legend: the swatch left of each of the four words. Cell colours are matched to it by hue, because the legend
   and the cells do not always share an exact colour (the 2026 tables print a red legend for an orange-red cell, the
   2019 ones a lighter green); a cell colour more than HUE_TOLERANCE degrees from every swatch, or a colour order that
   breaks the scale from green to red, stops the script.
4. Each value takes the topmost fill under its centre (cells may be merged across months). A value with no fill under
   it stops the script; an empty cell is a month without a value.
5. The months: the header's three-letter names ('SEPT', 'OCT.' too), consecutive, the last one at or before the
   report's month (the report of November 2026 gives October 2026 last); no value may fall in the report's month.

Codes are written as the 2026 plans write them: '030.07' → 'ES030_07', and the Ebro's '090' tables are ES091. A code
in the old form is a unit of the 2018 plans (Orden TEC/1399/2018), one in the new form of the 2026 plans (Orden
TED/601/2026); the CSV's `plan` column says which (the report of November 2026 prints its twelve months with the new
codes). A cell written as text («Nor/N2», the Cabecera del Tajo's scenario and its level for the Tajo-Segura
transfer) keeps its text and takes the scenario its abbreviation names; an unreadable value ('.', '#####') keeps its
colour's scenario and no index. Any of these stops the script: a table without its legend, a header without months, a
value outside every month column, a row without a code, a report that gives one unit and month two different values
or scenarios.
"""

from __future__ import annotations

import colorsys
import csv
import hashlib
import html
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

SCENARIOS = ("Normalidad", "Prealerta", "Alerta", "Emergencia")
LETTER = {"Normalidad": "N", "Prealerta": "P", "Alerta": "A", "Emergencia": "E"}
MONTHS = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10,
          "NOV": 11, "DIC": 12}
MONTH_NAMES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10,
               "nov": 11, "dic": 12}
HEADING = re.compile(r"escenarios de escasez\.? Evoluci[oó]n mensual", re.IGNORECASE)
OLD_CODE = re.compile(r"^(\d{3})\.(\d{2,4}[A-Z]?)$")
NEW_CODE = re.compile(r"^ES(\d{3})_(\d{2,4}[A-Z]?)$")
VALUE = re.compile(r"^\d+[.,]\d+$")
# A cell written as text: the scarcity scenario's abbreviation and the Tajo-Segura transfer's level ("Nor/N2", the
# hatched Cabecera del Tajo); pdftotext may glue a row of them into one word, which is split evenly.
TEXT_CELL = re.compile(r"(Nor|Pre|Ale|Eme)/N?[0-9!]")  # 'Nor/1', and May 2025 misprints one 'Nor/N!'
# A coloured cell whose value the table does not show: '.' (a missing value) or '#####' (Excel's overflow). Its
# scenario is its colour; its index stays empty and its text is kept.
UNREADABLE = frozenset({".", "#####"})
TEXT_SCENARIO = {"Nor": "Normalidad", "Pre": "Prealerta", "Ale": "Alerta", "Eme": "Emergencia"}
PAGE_NUMBER = re.compile(r"^\d{1,3}$")
DH_OF_OLD = {"090": "091"}  # the Ebro's tables number it 090; its demarcation code (and the 2026 tables) say 091
HUE_TOLERANCE = 15.0  # degrees between a cell colour and its legend swatch
MIN_FILL_PT = 2.0  # a fill thinner than this is a rule line, not a cell
LINE_PT = 3.0  # words whose vertical centres are this close are on one line
COLUMNS = ["report", "plan", "code", "name", "month", "index", "scenario", "text"]


class EscasezError(ValueError):
    pass


# --- the page's words and fills -----------------------------------------------------------------------------------
def read_words(bbox_html: str) -> list[list[dict]]:
    """The words of each page of a `pdftotext -bbox` file: [{text, x0, y0, x1, y1}], in reading order."""
    pages = []
    for page in re.findall(r"<page [^>]*>(.*?)</page>", bbox_html, re.S):
        pages.append([{"text": html.unescape(m[4]), "x0": float(m[0]), "y0": float(m[1]), "x1": float(m[2]),
                       "y1": float(m[3])}
                      for m in re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">'
                                          r"(.*?)</word>", page)])
    return pages


_SVG = "{http://www.w3.org/2000/svg}"
_IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _matrix(text: str | None) -> tuple:
    if not text:
        return _IDENTITY
    m = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", text)
    if not m:
        raise EscasezError(f"unexpected SVG transform {text!r}")
    v = tuple(float(x) for x in re.split(r"[\s,]+", m.group(1).strip()))
    if len(v) != 6:
        raise EscasezError(f"unexpected SVG transform {text!r}")
    return v


def _compose(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3],
            a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _rgb(text: str) -> tuple[float, float, float] | None:
    """cairo's 'rgb(100%, 92.199707%, 23.098755%)' as 0-255 floats; None for 'none' or anything else."""
    m = re.fullmatch(r"rgb\(([\d.]+)%,\s*([\d.]+)%,\s*([\d.]+)%\)", text or "")
    return tuple(round(float(v) * 2.55, 1) for v in m.groups()) if m else None


def read_fills(svg: str) -> list[dict]:
    """The filled paths of a `pdftocairo -svg` page as boxes, in drawing order: [{rgb, x0, y0, x1, y1}], in points
    from the top-left (the glyph definitions are skipped). Rule lines (thinner than MIN_FILL_PT) are left out."""
    root = ET.fromstring(svg)
    out: list[dict] = []

    def walk(el, m):
        for c in el:
            tag = c.tag.replace(_SVG, "")
            if tag in ("defs", "clipPath", "symbol", "mask", "pattern"):
                continue
            mm = _compose(m, _matrix(c.get("transform")))
            if tag == "g":
                walk(c, mm)
            elif tag in ("path", "rect"):
                rgb = _rgb(c.get("fill"))
                if rgb is None:
                    continue
                if tag == "rect":
                    x, y, w, h = (float(c.get(k, 0)) for k in ("x", "y", "width", "height"))
                    pts = [(x, y), (x + w, y + h)]
                else:
                    nums = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:[eE]-?\d+)?", c.get("d", ""))]
                    pts = list(zip(nums[0::2], nums[1::2]))
                if not pts:
                    continue
                xy = [(mm[0] * x + mm[2] * y + mm[4], mm[1] * x + mm[3] * y + mm[5]) for x, y in pts]
                xs, ys = [p[0] for p in xy], [p[1] for p in xy]
                box = {"rgb": rgb, "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)}
                if box["x1"] - box["x0"] >= MIN_FILL_PT and box["y1"] - box["y0"] >= MIN_FILL_PT:
                    out.append(box)

    walk(root, _IDENTITY)
    return out


def fill_at(fills: list[dict], x: float, y: float) -> tuple | None:
    """The colour of the topmost fill under (x, y), or None (white counts as none: the page's background)."""
    for f in reversed(fills):
        if f["x0"] <= x <= f["x1"] and f["y0"] <= y <= f["y1"]:
            return None if min(f["rgb"]) >= 250 else f["rgb"]
    return None


# --- the legend and the colours -----------------------------------------------------------------------------------
def hue(rgb: tuple) -> float:
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return h * 360


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def legend(words: list[dict], fills: list[dict], below: float) -> dict[str, tuple]:
    """{scenario: rgb} from the first legend under y = `below`: the swatch left of each scenario word."""
    found: dict[str, tuple] = {}
    for name in SCENARIOS:
        w = next((w for w in words if w["text"] == name and w["y0"] > below), None)
        if w is None:
            raise EscasezError(f"no legend word «{name}» under the table")
        cy = (w["y0"] + w["y1"]) / 2
        left = [f for f in fills if f["x1"] <= w["x0"] + 1 and f["y0"] <= cy <= f["y1"] and w["x0"] - f["x1"] < 40]
        if not left:
            raise EscasezError(f"no swatch left of «{name}»")
        found[name] = max(left, key=lambda f: f["x1"])["rgb"]
    if len(set(found.values())) != len(SCENARIOS):
        raise EscasezError(f"the legend repeats a colour: {found}")
    return found


def ordinal_hue(rgb: tuple) -> float:
    """The hue in degrees with reds just under 0 (350° → -10°), so it falls from green to red with severity."""
    h = hue(rgb)
    return h - 360 if h > 300 else h


def match_colours(cells: set[tuple], swatches: dict[str, tuple]) -> dict[tuple, str]:
    """{cell rgb: scenario}: a colour equal to a swatch is that scenario; any other the swatch of the nearest hue,
    within HUE_TOLERANCE (a page may shade one scenario two ways). A colour without a swatch near enough fails, and
    so does an order that breaks the scale: every colour read as a worse scenario must have a lower hue than every
    colour read as a milder one."""
    out: dict[tuple, str] = {}
    exact = {v: k for k, v in swatches.items()}
    for c in sorted(cells):
        if c in exact:
            out[c] = exact[c]
            continue
        gaps = sorted((hue_gap(hue(c), hue(s)), name) for name, s in swatches.items())
        if gaps[0][0] > HUE_TOLERANCE:
            raise EscasezError(f"cell colour {c} is {gaps[0][0]:.0f}° from the nearest legend swatch ({gaps[0][1]})")
        out[c] = gaps[0][1]
    rank = {name: k for k, name in enumerate(SCENARIOS)}
    for a in out:
        for b in out:
            if rank[out[a]] < rank[out[b]] and ordinal_hue(a) <= ordinal_hue(b):
                raise EscasezError(f"cell colour {a} reads as {out[a]} and {b} as {out[b]}, against the hue order")
    return out


# --- the table ------------------------------------------------------------------------------------------------------
def lines(words: list[dict]) -> list[list[dict]]:
    """Words grouped into lines by their vertical centre (LINE_PT), top to bottom, each line left to right."""
    out: list[list[dict]] = []
    for w in sorted(words, key=lambda w: ((w["y0"] + w["y1"]) / 2, w["x0"])):
        cy = (w["y0"] + w["y1"]) / 2
        if out and abs(cy - out[-1][0]["cy"]) <= LINE_PT:
            out[-1].append({**w, "cy": cy})
        else:
            out.append([{**w, "cy": cy}])
    return [sorted(line, key=lambda w: w["x0"]) for line in out]


def month_word(text: str) -> int | None:
    return MONTHS.get(text.rstrip(".").upper()[:3]) if re.fullmatch(r"[A-Za-z]{3,4}\.?", text) else None


def normalise_code(text: str) -> tuple[str, str] | None:
    """('ES030_07', '2018') for '030.07', ('ES030_01', '2026') for 'ES030_01', None for anything else."""
    if m := OLD_CODE.match(text):
        return f"ES{DH_OF_OLD.get(m[1], m[1])}_{m[2]}", "2018"
    if m := NEW_CODE.match(text):
        return f"ES{m[1]}_{m[2]}", "2026"
    return None


CAPTIONS = ("Evolución", "Escenarios:", "Indicadores")


def table_regions(words: list[dict], continued: bool = False) -> list[tuple[float, float, bool]]:
    """(top, bottom, closed) of each scarcity table on a page: from its heading to the first caption under it. A table
    without a caption runs off the page (closed False, bottom the page's end) and goes on at the top of the next page,
    which `continued` says: that page's first region runs from its top to its first caption."""
    ls = lines(words)
    out = []
    starts = ([(-1, 0.0)] if continued else []) + [
        (k, line[0]["y1"]) for k, line in enumerate(ls) if HEADING.search(" ".join(w["text"] for w in line))]
    for k, top in starts:
        bottom = next((ln[0]["y0"] for ln in ls[k + 1:] if ln[0]["text"] in CAPTIONS), None)
        out.append((top, bottom if bottom is not None else float("inf"), bottom is not None))
    return out


def split_glued(w: dict) -> list[dict]:
    """A word of several text cells ('Nor/N3Nor/N3') as one word per cell, the box shared evenly."""
    cells = TEXT_CELL.findall(w["text"])
    tokens = [m.group(0) for m in TEXT_CELL.finditer(w["text"])]
    if len(tokens) < 2 or "".join(tokens) != w["text"]:
        return [w]
    step = (w["x1"] - w["x0"]) / len(cells)
    return [{**w, "text": t, "x0": w["x0"] + k * step, "x1": w["x0"] + (k + 1) * step} for k, t in enumerate(tokens)]


def header_blocks(line: list[dict]) -> list[dict]:
    """The blocks of a header line: [{x0, x1, months: [(x centre, month 1-12)]}], each from its COD to the next."""
    cods = [w for w in line if w["text"] == "COD"]
    blocks = []
    for k, cod in enumerate(cods):
        x1 = cods[k + 1]["x0"] if k + 1 < len(cods) else float("inf")
        months = [((w["x0"] + w["x1"]) / 2, m) for w in line
                  if cod["x0"] <= w["x0"] < x1 and (m := month_word(w["text"])) is not None]
        if not months:
            raise EscasezError("a table header without months")
        # A run of months with a gap of several columns in it is two blocks, the second without its COD (Guadiana,
        # July to October 2026).
        gaps = [q[0] - p[0] for p, q in zip(months, months[1:])]
        step = sorted(gaps)[len(gaps) // 2] if gaps else 0
        start = 0
        for j, g in enumerate(gaps, start=1):
            if g > 2.5 * step:
                blocks.append({"months": months[start:j]})
                start = j
        blocks.append({"months": months[start:]})
    # A block runs from half a column after the previous block's last month (codes are wider than their header) to
    # half a column after its own last month.
    for k, b in enumerate(blocks):
        half = min((q[0] - p[0] for p, q in zip(b["months"], b["months"][1:])), default=40.0) / 2
        b["x1"] = b["months"][-1][0] + half if k + 1 < len(blocks) else float("inf")
        b["x0"] = blocks[k - 1]["x1"] if k else 0.0
    return blocks


def month_keys(months: list[int], report: str) -> list[str]:
    """The YYYY-MM of consecutive header months, the last the latest such month at or before the report's month."""
    ry, rm = int(report[:4]), int(report[5:])
    for a, b in zip(months, months[1:]):
        if b != a % 12 + 1:
            raise EscasezError(f"header months are not consecutive: {months}")
    y = ry if months[-1] <= rm else ry - 1
    out = []
    for m in reversed(months):
        out.append(f"{y}-{m:02d}")
        if m == 1:
            y -= 1
    return out[::-1]


def read_table(words: list[dict], fills: list[dict], top: float, bottom: float, report: str) -> list[dict]:
    """The rows of one table: [{plan, code, name, month, index, scenario, text, rgb}]; a value's scenario is None
    until its colour `rgb` is matched to the legend (colour_rows), a text cell's comes from its text."""
    inside = [p for w in words if top <= w["y0"] and w["y1"] <= bottom for p in split_glued(w)]
    ls = lines(inside)
    head = next((k for k, ln in enumerate(ls) if any(w["text"] == "COD" for w in ln)), None)
    if head is None:
        if any(not (len(ln) == 1 and PAGE_NUMBER.match(ln[0]["text"])) for ln in ls):
            raise EscasezError("a scarcity table without its COD header")
        return []  # a heading at the foot of the page: the table starts on the next
    out = []
    for block in header_blocks(ls[head]):
        cols = block["months"]
        keys = month_keys([m for _, m in cols], report)
        gap = min((b[0] - a[0] for a, b in zip(cols, cols[1:])), default=40.0)
        rows: list[dict] = []
        loose: list[tuple[float, list[str]]] = []  # name text on a line without a code
        for ln in ls[head + 1:]:
            ws = [w for w in ln if block["x0"] <= w["x0"] < block["x1"]]
            if not ws or (len(ln) == 1 and PAGE_NUMBER.match(ln[0]["text"])):
                continue
            code = normalise_code(ws[0]["text"])
            name, cells = [], []
            for w in ws[1 if code else 0:]:
                x = (w["x0"] + w["x1"]) / 2
                if x < cols[0][0] - gap / 2:
                    name.append(w["text"])
                    continue
                k = min(range(len(cols)), key=lambda j: abs(cols[j][0] - x))
                if abs(cols[k][0] - x) > gap / 2:
                    raise EscasezError(f"{report}: «{w['text']}» outside every month column")
                cells.append((k, w))
            if code is None:
                if cells:
                    raise EscasezError(f"{report}: values without a code ({' '.join(w['text'] for w in ws)})")
                loose.append((ln[0]["cy"], name))
                continue
            rows.append({"code": code, "name": name, "cells": cells, "cy": ws[0]["cy"]})
        for cy, name in loose:  # a wrapped name joins the row whose code line is clearly nearest
            near = sorted(rows, key=lambda r: abs(r["cy"] - cy))
            if not near or (len(near) > 1 and abs(near[0]["cy"] - cy) > 0.8 * abs(near[1]["cy"] - cy)):
                raise EscasezError(f"{report}: «{' '.join(name)}» is not clearly part of one row's name")
            r0 = near[0]
            r0["name"] = r0["name"] + name if cy > r0["cy"] else name + r0["name"]
        for r in rows:
            (code, plan) = r["code"]
            seen = set()
            for k, w in r["cells"]:
                if k in seen:
                    raise EscasezError(f"{report} {code}: two values in one month column")
                seen.add(k)
                if keys[k] >= report:
                    raise EscasezError(f"{report} {code}: a value for {keys[k]}, not before the report's month")
                number = VALUE.match(w["text"])
                text = None if number else TEXT_CELL.fullmatch(w["text"])
                if not (number or text or w["text"] in UNREADABLE):
                    raise EscasezError(f"{report} {code} {keys[k]}: «{w['text']}» is neither a number nor a text cell")
                rgb = None if text else fill_at(fills, (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2)
                if not text and rgb is None:
                    raise EscasezError(f"{report} {code} {keys[k]}: «{w['text']}» has no fill under it")
                out.append({"plan": plan, "code": code, "name": " ".join(r["name"]),
                            "month": keys[k], "index": w["text"].replace(",", ".") if number else "",
                            "text": "" if number else w["text"], "rgb": rgb,
                            "scenario": TEXT_SCENARIO[text[1]] if text else None})
    return out


def colour_rows(rows: list[dict], swatches: dict[str, tuple]) -> list[dict]:
    """The rows with the scenario of their cell colour (match_colours); text cells keep theirs."""
    colours = match_colours({r["rgb"] for r in rows if r["rgb"] is not None}, swatches)
    for r in rows:
        if r["rgb"] is not None:
            r["scenario"] = colours[r["rgb"]]
    return rows


def read_page(words: list[dict], fills: list[dict], report: str, pending: list[dict] | None) -> tuple[list, list | None]:
    """(rows of the tables that end on this page, rows of a table that runs on to the next page or None). `pending`
    is the previous page's open table: its rows take the legend under its end on this page."""
    out, still = [], None
    for top, bottom, closed in table_regions(words, continued=pending is not None):
        rows = read_table(words, fills, top, bottom, report)
        if pending is not None:
            rows, pending = pending + rows, None
        if closed:
            out.extend(colour_rows(rows, legend(words, fills, bottom)))
        else:
            still = rows
    return out, still


# --- a report -------------------------------------------------------------------------------------------------------
def report_month(name: str) -> str:
    """The report's month from the ministry's file name: '2611-Informe_SE_nov_2026.pdf' → '2026-11',
    'informe_se_dic_2019_tcm30-506718.pdf' → '2019-12', '1909-informesequiayescasez_sep2019_…' → '2019-09'."""
    if m := re.match(r"(\d\d)(\d\d)[-_]", name):
        return f"20{m[1]}-{m[2]}"
    if m := re.search(r"(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)_?(\d{4})", name, re.IGNORECASE):
        return f"{m[2]}-{MONTH_NAMES[m[1].lower()]:02d}"
    raise EscasezError(f"{name}: no month in the file name")


def merge_rows(report: str, rows: list[dict]) -> list[dict]:
    """One row per unit and month: a report that repeats one (a table over two pages) must agree with itself."""
    seen: dict[tuple, dict] = {}
    for r in rows:
        key = (r["plan"], r["code"], r["month"])
        if key in seen:
            a = seen[key]
            if (a["index"], a["text"], a["scenario"]) != (r["index"], r["text"], r["scenario"]):
                raise EscasezError(f"{report} {r['code']} {r['month']}: two values ({a['index'] or a['text']} "
                                  f"{a['scenario']}, {r['index'] or r['text']} {r['scenario']})")
            continue
        seen[key] = r
    return list(seen.values())


def read_report(pdf: Path) -> list[dict]:
    """The rows of every scarcity table of a report PDF (none for a summary without tables)."""
    report = report_month(pdf.name)
    with tempfile.TemporaryDirectory() as tmp:
        bbox = Path(tmp) / "words.html"
        subprocess.run(["pdftotext", "-q", "-bbox", str(pdf), str(bbox)], check=True, stderr=subprocess.DEVNULL)
        pages = read_words(bbox.read_text(encoding="utf-8"))
        rows, pending = [], None
        for k, words in enumerate(pages, start=1):
            if pending is None and not HEADING.search(" ".join(w["text"] for w in words)):
                continue
            svg = Path(tmp) / f"p{k}.svg"
            subprocess.run(["pdftocairo", "-q", "-svg", "-f", str(k), "-l", str(k), str(pdf), str(svg)], check=True,
                           stderr=subprocess.DEVNULL)
            try:
                done, pending = read_page(words, read_fills(svg.read_text(encoding="utf-8")), report, pending)
            except EscasezError as e:
                raise EscasezError(f"{pdf.name} page {k}: {e}") from None
            rows.extend(done)
        if pending is not None:
            raise EscasezError(f"{pdf.name}: its last scarcity table never ends")
    return [{"report": report, **r} for r in merge_rows(report, rows)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(out: Path, reports: list[tuple[Path, list[dict]]]) -> None:
    with out.open("w", encoding="utf-8", newline="") as f:
        f.write("# MITECO, Observatorio Nacional de la Sequía: monthly scarcity scenarios of the UTEs, read from the "
                "fill colour of each cell (pipeline/sources/es/tools/escasez_pdf.py)\n")
        for pdf, rows in reports:
            f.write(f"# file={pdf.name} sha256={sha256(pdf)} report={report_month(pdf.name)} rows={len(rows)}\n")
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for _, rows in reports:
            for r in sorted(rows, key=lambda r: (r["plan"], r["code"], r["month"])):
                w.writerow({**r, "scenario": LETTER.get(r["scenario"], "")})


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    pdfs, out = sorted((Path(a) for a in argv[1:-1]), key=lambda p: report_month(p.name)), Path(argv[-1])
    reports = []
    for pdf in pdfs:
        rows = read_report(pdf)
        months = sorted({r["month"] for r in rows})
        print(f"{pdf.name}: {len(rows)} values" + (f", {len({r['code'] for r in rows})} units, {months[0]}…"
                                                   f"{months[-1]}" if rows else " (no scarcity tables)"))
        reports.append((pdf, rows))
    write_csv(out, reports)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
