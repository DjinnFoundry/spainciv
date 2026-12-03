"""The national bathing-water reports (Ministerio de Sanidad PDFs) → pipeline/sources/es/data/aguas_bano.csv and
aguas_bano_totales.csv.

Not part of the pipeline (it needs poppler's pdftotext); run it by hand when the ministry publishes a season's report
(sources/es/aguas_bano.py refuses a cached PDF whose SHA256 is not the one in the CSVs' headers):

    UV_FROZEN=1 uv run python -m pipeline fetch sanidad_aguas_bano --country es
    mkdir -p /tmp/aguas && cp data/raw/sanidad_aguas_bano/*.pdf /tmp/aguas/
    for f in /tmp/aguas/*.pdf; do pdftotext -layout "$f" "${f%.pdf}.txt"; done
    python3 -I pipeline/sources/es/tools/aguas_bano_pdf.py /tmp/aguas/informeAguasBanno2025.txt \\
        /tmp/aguas/informeAguasBanno2024.txt pipeline/sources/es/data

The first report is the season's, the second the one before (its per-point tables carry no PM EUROSTAT code). Every
`X.txt` must sit next to the `X.pdf` it was made from: the CSVs' headers record the PDF's SHA256.

What it reads from each report (`-layout` text):

* **The per-point tables** («MUNICIPIO  PUNTO DE MUESTREO  [PM EUROSTAT]  CALIDAD ANUAL | CLASIFICACIÓN»), each under
  the map caption that names its community («Mapa 11. Clasificación de las aguas de baño 2025. Andalucía.») and a
  «Marítimas» or «Continentales» line. A row is anchored on its code (season) or its class word (the year before). A
  cell too long for one line wraps onto the lines above and below its anchor: loose lines between two anchors go to the
  one that lacks a column (no class, no municipality or no point), half and half when both lack one, and to the row
  above when neither does (a long point name wraps below its row). A chunk of
  text goes to the column whose header it starts under. «Sin Calificar» and «Sin clasificar» are one class.
* **Tablas 37 and 38**: the classes by community, inland and sea; a blank cell is 0. **Tabla 39**: the summary.
  **Tablas 40, 42 and 44** of the season's report: the counts of every year since 2015, total, inland and sea.

The checks, any of which stops the script: per community and kind, the rows' class counts equal Tablas 37/38 of their
report, but for the published mismatches in KNOWN_GAPS (which must stay mismatched); Tabla 39 equals the sum of Tablas 37 and 38 and the season's column of Tablas 40/42/44; the year before's
Tabla 39 equals its column there too; every season code is a well-formed PM EUROSTAT code, and none repeats; no point
name ends in a bare token after its PM tag (the tail of a code read short).
"""

from __future__ import annotations

import csv
import hashlib
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

CLASSES = ("excelente", "buena", "suficiente", "insuficiente", "sin_clasificar")
# A PM EUROSTAT code ends in two or three characters (Cartagena's ES62000016M30016AA1); the lookahead keeps a longer
# code from matching cut short.
CODE = re.compile(r"ES[0-9A-ZÑ]{8}[MC]\d{5}[0-9A-ZÑ]{2,3}(?![0-9A-ZÑ])")
# A point name ending in a bare token after its PM tag («PLAYA PARAISO PM1 1»): the tail of a code the reader cut.
STRAY = re.compile(r"\bPM\d+\s+[0-9A-ZÑ]{1,3}$")
CODE_KIND = re.compile(r"ES[0-9A-ZÑ]{8}([MC])")
CLASS_WORD = re.compile(r"\b(Excelente|Buena|Suficiente|Insuficiente|Sin\s+C(?:alificar|lasificar))\b", re.IGNORECASE)
HEADER = re.compile(r"^\s*MUNICIPIO\s+PUNTO DE MUESTREO")
CAPTION = re.compile(r"Mapa \d+\. Clasificación de las aguas de baño (\d{4})\. (.+?)\.\s*$")
KIND = {"MARITIMAS": "M", "CONTINENTALES": "C"}
TABLE = re.compile(r"^Tabla (\d+)\. ")
CHAPTER = re.compile(r"^\d+(\.\d+)*\. ")
RUNNING = re.compile(r"Página \d+ de \d+|Informe Nacional de Calidad de Aguas de Baño")
# The communities as the reports write them (folded), to INE's code (provinces.COMMUNITIES).
COMMUNITIES = {
    "ANDALUCIA": "01", "ARAGON": "02", "PRINCIPADO DE ASTURIAS": "03", "ISLAS BALEARES": "04", "CANARIAS": "05",
    "CANTABRIA": "06", "CASTILLA Y LEON": "07", "CASTILLA LA MANCHA": "08", "CATALUNA": "09",
    "COMUNIDAD VALENCIANA": "10", "EXTREMADURA": "11", "GALICIA": "12", "COMUNIDAD DE MADRID": "13",
    "REGION DE MURCIA": "14", "COMUNIDAD FORAL DE NAVARRA": "15", "C FORAL DE NAVARRA": "15", "PAIS VASCO": "16",
    "LA RIOJA": "17", "CIUDAD AUTONOMA DE CEUTA": "18", "CIUDAD AUTONOMA DE MELILLA": "19",
}
# Published rows that do not add up to their own table, as (year, community, kind, class): rows minus table. The 2024
# report lists 208 excellent sea points in Canarias and its Tabla 38 counts 209 (the 2024 workbook has a second point
# at Tacoronte that the report's list leaves out). The script fails if one of these stops being so.
KNOWN_GAPS = {(2024, "05", "M", "excelente"): -1}
SCOPES = {"MARITIMAS": "sea", "CONTINENTALES": "inland", "TOTAL": "total"}
EVOLUTION = {"40": "total", "42": "inland", "44": "sea"}


def fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text)
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).upper()
    return " ".join(re.sub(r"[^0-9A-Z]+", " ", t).split())


def class_id(text: str) -> str:
    t = fold(text)
    if t.startswith("SIN C"):
        return "sin_clasificar"
    if t.lower() in CLASSES:
        return t.lower()
    raise ValueError(f"unknown class {text!r}")


def community_code(name: str) -> str:
    try:
        return COMMUNITIES[fold(name)]
    except KeyError:
        raise ValueError(f"unknown community {name!r}") from None


def chunks(line: str) -> list[tuple[int, str]]:
    """(start column, text) of the runs of a line separated by two or more spaces."""
    return [(m.start(), m.group(0).strip()) for m in re.finditer(r"\S+(?: \S+)*", line)]


def _columns(header: str, table: list[str]) -> dict[str, int]:
    """Where the point column of a per-point table starts: the commonest start of the second free-text chunk of its
    rows that have exactly two (a centred header can sit off its column), else the header's «PUNTO»."""
    starts = Counter()
    for line in table:
        free = [s for s, t in chunks(line) if not any(kind for _, kind in _split_known(t))]
        if len(free) == 2:
            starts[free[1]] += 1
    return {"point": starts.most_common(1)[0][0] if starts else header.index("PUNTO")}


def _cells(lines: list[str], cols: dict[str, int]) -> dict[str, str]:
    """A record's columns from its lines, top to bottom: a code or a class word wherever it sits, any other text in
    the municipality or point column by where it starts (two characters of slack)."""
    out = {"municipality": [], "point": [], "code": [], "class": []}
    for line in lines:
        for start, text in chunks(line):
            for part, kind in _split_known(text):
                if kind:
                    out[kind].append(part)
                elif start < cols["point"] - 2:
                    out["municipality"].append(part)
                else:
                    out["point"].append(part)
    return {k: " ".join(v) for k, v in out.items()}


def _split_known(text: str) -> list[tuple[str, str | None]]:
    """A chunk cut around a code it holds (a single space can glue one to a neighbour); a piece that is a class word
    and nothing else is the class («PLAYA CALA DE LA BUENA» is a name)."""
    out, pos = [], 0
    pieces = []
    for m in CODE.finditer(text):
        pieces += [(text[pos:m.start()], None), (m.group(0), "code")]
        pos = m.end()
    pieces.append((text[pos:], None))
    for piece, kind in pieces:
        if piece := piece.strip():
            out.append((piece, kind or ("class" if CLASS_WORD.fullmatch(piece) else None)))
    return out


def _incomplete(c: dict[str, str], coded: bool) -> bool:
    return not c["class"] or not c["municipality"] or not c["point"] or (coded and not c["code"])


def _records(table: list[str], cols: dict[str, int], coded: bool) -> list[dict[str, str]]:
    """The rows of one table (its lines after the header): anchors and the loose lines that wrap onto them."""
    anchor = (lambda l: CODE.search(l)) if coded else (lambda l: any(k == "class" for _, t in chunks(l)
                                                                       for _, k in _split_known(t)))
    anchors = [i for i, l in enumerate(table) if anchor(l)]
    if not anchors:
        return []
    own = {i: [table[i]] for i in anchors}
    need = {i: _incomplete(_cells([table[i]], cols), coded) for i in anchors}
    bounds = [-1, *anchors, len(table)]
    for prev, nxt in zip(bounds, bounds[1:]):
        loose = [table[k] for k in range(prev + 1, nxt)]
        if not loose:
            continue
        p_need = prev >= 0 and need[prev]
        n_need = nxt < len(table) and need[nxt]
        if p_need and n_need:
            if len(loose) % 2:
                raise ValueError(f"cannot split wrapped lines {loose!r}")
            half = len(loose) // 2
            own[prev] += loose[:half]
            own[nxt][:0] = loose[half:]
        elif n_need:
            own[nxt][:0] = loose
        elif prev >= 0:  # the row above lacks a column, or its long name wraps below it
            own[prev] += loose
        else:
            raise ValueError(f"lines above the first row: {loose!r}")
    out = []
    for i in anchors:
        c = _cells(own[i], cols)
        if _incomplete(c, coded):
            raise ValueError(f"incomplete row {own[i]!r}")
        if STRAY.search(c["point"]):
            raise ValueError(f"a code's tail left in the point name {c['point']!r}")
        out.append(c)
    return out


def points(text: str, coded: bool) -> list[dict]:
    """Every row of the per-point tables: community (INE code), kind (M | C), code, municipality, point and class."""
    lines = text.split("\n")
    community = kind = None
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if m := CAPTION.search(line):
            community, kind = community_code(m.group(2)), None
        elif fold(line) in KIND:
            kind = KIND[fold(line)]
        elif HEADER.match(line):
            # a blank line may follow the header
            i = j = next((k for k in range(i + 1, len(lines)) if lines[k].strip()), len(lines))
            while j < len(lines) and lines[j].strip() and "Página" not in lines[j]:
                j += 1
            if community is None:
                raise ValueError(f"a table at line {i + 1} with no community above it")
            for r in _records(lines[i:j], _columns(line, lines[i:j]), coded):
                # an inland-only community does not label its tables; a code says its own kind
                k = CODE_KIND.match(r["code"]).group(1) if coded else kind or "C"
                if kind and k != kind:
                    raise ValueError(f"{r['code']} under «{kind}» tables")
                out.append({"community": community, "kind": k, "code": r["code"], "municipality": r["municipality"],
                            "point": r["point"], "class": class_id(r["class"])})
            i = j
            continue
        i += 1
    return out


def _number(s: str) -> int:
    return 0 if s in ("-", "") else int(s.replace(".", ""))


def _table_lines(lines: list[str], number: str) -> list[str]:
    """The body of «Tabla <number>.» (its last occurrence: the first is the index), up to the next table or chapter;
    a page break inside it (footer, running head) is skipped."""
    starts = [i for i, l in enumerate(lines) if (m := TABLE.match(l)) and m.group(1) == number]
    if not starts:
        raise ValueError(f"Tabla {number} not found")
    body = []
    for l in lines[starts[-1] + 1:]:
        if TABLE.match(l) or CHAPTER.match(l):
            break
        if not RUNNING.search(l):
            body.append(l)
    return body


def _grid(body: list[str], first: str) -> tuple[list[str], list[tuple[str, list[int]]]]:
    """(column labels, [(row label, values)]) of a table whose header line starts with `first`. Each number goes to
    the column whose label is nearest its centre, so a blank cell is 0."""
    head = next(l for l in body if l.strip().upper().startswith(first))
    labels = [(s, t) for s, t in chunks(head)][1:]
    centres = [s + len(t) / 2 for s, t in labels]
    rows = []
    for l in body:
        if l.strip().upper().startswith(first) or not l.strip():  # the header, repeated after a page break
            continue
        parts = chunks(l)
        nums = [(s, t) for s, t in parts if re.fullmatch(r"[\d.]+|-", t)]
        name = " ".join(t for s, t in parts if not re.fullmatch(r"[\d.]+|-", t))
        if not nums or not name:
            continue
        vals = [0] * len(labels)
        for s, t in nums:
            k = min(range(len(labels)), key=lambda k: abs(centres[k] - (s + len(t) / 2)))
            vals[k] += _number(t)
        rows.append((name, vals))
    return [t for _, t in labels], rows


def by_community(text: str) -> dict[tuple[str, str], Counter]:
    """{(community, kind): Counter of classes} from Tablas 37 (inland) and 38 (sea), with the TOTAL rows as ("total",
    kind)."""
    lines = text.split("\n")
    out = {}
    for number, kind in (("37", "C"), ("38", "M")):
        labels, rows = _grid(_table_lines(lines, number), "CCAA")
        keys = [class_id(l) if fold(l) != "TOTAL" else "total" for l in labels]
        for name, vals in rows:
            who = "total" if fold(name) == "TOTAL" else community_code(name)
            c = Counter(dict(zip(keys, vals)))
            if c["total"] != sum(c[k] for k in CLASSES):
                raise ValueError(f"Tabla {number}, {name}: the classes add up to {sum(c[k] for k in CLASSES)}, "
                                 f"its total is {c['total']}")
            out[who, kind] = c
    return out


def summary(text: str) -> dict[str, Counter]:
    """Tabla 39: {sea | inland | total: Counter of classes}."""
    labels, rows = _grid(_table_lines(text.split("\n"), "39"), "CLASIFICACI")
    scopes = [SCOPES[fold(l)] for l in labels]
    out = {s: Counter() for s in scopes}
    for name, vals in rows:
        if fold(name) == "TOTAL":
            continue
        for s, v in zip(scopes, vals):
            out[s][class_id(name)] = v
    return out


def evolution(text: str) -> dict[int, dict[str, Counter]]:
    """Tablas 40, 42 and 44: {year: {total | inland | sea: Counter of classes}}."""
    lines = text.split("\n")
    out: dict[int, dict[str, Counter]] = {}
    for number, scope in EVOLUTION.items():
        labels, rows = _grid(_table_lines(lines, number), "CLASIFICACI")
        years = [int(l) for l in labels]
        for name, vals in rows:
            for y, v in zip(years, vals):
                out.setdefault(y, {}).setdefault(scope, Counter())[class_id(name)] = v
    return out


def check(rows: list[dict], tables: dict, table39: dict, evo: dict, year: int) -> None:
    """Fail unless the rows' counts per community and kind equal Tablas 37/38, and Tabla 39 equals both their totals
    and the year's column of the evolution tables."""
    got: dict[tuple[str, str], Counter] = {}
    for r in rows:
        got.setdefault((r["community"], r["kind"]), Counter())[r["class"]] += 1
    bad = []
    for (who, kind), want in tables.items():
        if who == "total":
            continue
        have = got.get((who, kind), Counter())
        if any(have[c] - want[c] != KNOWN_GAPS.get((year, who, kind, c), 0) for c in CLASSES):
            bad.append(f"{year} {who} {kind}: rows {dict(have)}, table {dict(want)}")
    for key in set(got) - set(tables):
        bad.append(f"{year} {key}: rows with no table row")
    sea, inland = tables["total", "M"], tables["total", "C"]
    for c in CLASSES:
        if table39["sea"][c] != sea[c] or table39["inland"][c] != inland[c] or table39["total"][c] != sea[c] + inland[c]:
            bad.append(f"{year} Tabla 39 {c} disagrees with Tablas 37/38")
        for scope in ("sea", "inland", "total"):
            if evo[year][scope][c] != table39[scope][c]:
                bad.append(f"{year} {scope} {c}: Tabla 39 {table39[scope][c]}, evolution {evo[year][scope][c]}")
    if bad:
        raise ValueError("; ".join(bad))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(season_txt: str, before_txt: str, out_dir: str) -> None:
    texts = {}
    for txt in (season_txt, before_txt):
        m = re.search(r"(\d{4})", Path(txt).name)
        texts[int(m.group(1))] = Path(txt)
    season, before = sorted(texts, reverse=True)
    evo = evolution(texts[season].read_text(encoding="utf-8"))
    all_rows, totals = [], []
    for year in (season, before):
        text = texts[year].read_text(encoding="utf-8")
        rows = points(text, coded=year == season)
        tables = by_community(text)
        check(rows, tables, summary(text), evo, year)
        if year == season:
            codes = Counter(r["code"] for r in rows)
            if dup := [c for c, n in codes.items() if n > 1]:
                raise ValueError(f"repeated codes {dup}")
        all_rows += [{"year": year, **r, "code": r["code"] if year == season else ""} for r in rows]
        for (who, kind), c in sorted(tables.items()):
            if who != "total":
                totals += [{"year": year, "scope": "sea" if kind == "M" else "inland", "community": who,
                            "class": k, "count": c[k]} for k in CLASSES]
        print(f"{year}: {len(rows)} points; " + ", ".join(f"{k} {sum(r['class'] == k for r in rows)}" for k in CLASSES))
    for y in sorted(evo):
        for scope in ("total", "sea", "inland"):
            totals += [{"year": y, "scope": scope, "community": "", "class": k, "count": evo[y][scope][k]}
                       for k in CLASSES]
    header = [f"# file={t.with_suffix('.pdf').name} sha256={sha256(t.with_suffix('.pdf'))}"
              for t in (texts[season], texts[before])]
    out = Path(out_dir)
    for name, fields, rows in (("aguas_bano.csv", ["year", "community", "kind", "code", "municipality", "point",
                                                   "class"], all_rows),
                               ("aguas_bano_totales.csv", ["year", "scope", "community", "class", "count"], totals)):
        with open(out / name, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(header) + "\n")
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    print(f"wrote {out / 'aguas_bano.csv'} and {out / 'aguas_bano_totales.csv'}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
