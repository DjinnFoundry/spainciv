"""The advisors' voices: web/data/consejeros_<key>.json for each of the 11 ministries (DECISIONS A121-A124, E346-E356).

Nothing is downloaded: every number a line carries is read from a web data file the Spain build has already written
(REQUIRES), through the measures of consejeros_es.py, and each line names that file's source and year. The roster, the
real quotes and their links come from pipeline/sources/es/data/consejeros_citas.json (consejeros_es.load_picks); the
lines from consejeros_frases.py. A line whose place ties with more than one other, or whose figure is missing, is
skipped and reported (`resolve` returns the skipped list, `check` WARNs about it). Within a ministry every character
keeps as many lines as the one with fewest, so the lines can go round in turns (c1, c2, … c1 again) and the speaker
changes at every step, also when the turn wraps (A122).

The ministries that ask for requests in the daily game also get one favor line (`favor_lines`, A145, E403), from
consejeros_frases.FAVOR_TEMPLATES, which the strip adds at the end of its turns for a player who has met one of that
advisor's requests; it is resolved like any other line, and `check` FAILs when its speaker is the first or the last of
the turns or when its figure is one a line of the ministry already says.

`expedition_quips()` gives the lines that name a place as the Expediciones deck takes them (E313), for a builder that
wants them: nothing here depends on that builder (A123). Runs after the catalog (RUN_LAST), since it reads
sources.json for each line's source and year.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.lang import Text, and_list, overlay_name, split, tr
from ..core.store import load_web, read_web, write_web
from ..countries.es import COUNTRY as ES
from . import consejeros_caracter as caracter
from .game_copy import de_millions
from .consejeros_es import (BROWSER_LENSES, CEUTA_MELILLA, CHARACTERS, MEASURES, MINISTRIES, NO_CEUTA_MELILLA, SHORT,
                            SPAIN, Row, _years, allowed_ops, compare_words, fmt_value, load_picks, missing_note,
                            ordinal, ordinal_words, quote_doc, say_value, template_problems)
from .consejeros_frases import FAVOR_TEMPLATES, TEMPLATES

PREFIX = "consejeros"
KEYS = tuple(MINISTRIES)
INPUTS = ["states.json", "cities.json", "nation.json", "lenses.json", "world.json", "habitantes.json", "hacienda.json",
          "pmp.json", "military.json", "infrastructure.json", "trade.json", "traffic.json", "wonders.json",
          "resources.json", "clasificacion_suelo.json", "aceite.json", "un_dia.json", "sources.json"]
# Read when built, never waited for: without one, the lines that need it are skipped (a missing figure, Skip), and a
# rebuild of it does not make the advisors stale. tren_coche.json pulls in the whole road and timetable chain.
OPTIONAL = ["tren_coche.json"]
REQUIRES = list(INPUTS)
PRODUCES = [f"{PREFIX}_{k}.json" for k in KEYS]
COUNTRIES = ("es",)
RUN_LAST = True
MIN_LINES = 2  # lines per character, at the least
MAX_TIED = 2  # places a line may name when they tie


class Skip(Exception):
    """A template that cannot be said with today's data (a wide tie, a missing figure)."""


class Inputs:
    """The web data files a line reads, with their texts in both languages (read(name) → the joined file)."""

    def __init__(self, read):
        f = {name.removesuffix(".json"): read(name) for name in INPUTS}
        for name in OPTIONAL:
            try:
                f[name.removesuffix(".json")] = read(name)
            except FileNotFoundError:
                f[name.removesuffix(".json")] = None
        self.states, self.cities, self.nation = f["states"], f["cities"], f["nation"]
        self.lens = {lens["id"]: lens for lens in f["lenses"]["lenses"]}
        self.owner = f["world"]["owner"]
        self.hacienda, self.pmp, self.military = f["hacienda"], f["pmp"], f["military"]
        self.infra, self.trade, self.traffic = f["infrastructure"], f["trade"], f["traffic"]
        self.wonders, self.resources, self.clasif = f["wonders"], f["resources"], f["clasificacion_suelo"]
        self.tren_coche = f["tren_coche"]
        self.aceite = f["aceite"]
        self.un_dia = f["un_dia"]
        self.sources = {s["id"]: s for s in f["sources"]}
        people = f["habitantes"]["people"]
        # A province's place on the map: its land hex with the most residents (the lowest index on a tie).
        best: dict[int, tuple] = {}
        for cell, o in enumerate(self.owner):
            if o >= 0 and (o not in best or (people[cell] or 0) > best[o][0]):
                best[o] = (people[cell] or 0, cell)
        self.state_cell = {o: c for o, (_, c) in best.items()}
        self.state_idx = {s["fips"]: i for i, s in enumerate(self.states)}
        # Each land hex's centre as (lon, lat), the inverse of the map's projection (geo.js mapProjection in the page).
        grid, at = HexGrid(**f["world"]["grid"]), f["world"]["country"]["projection"]
        proj = ES.map_projection(at["min_x"], at["max_y"], at["margin"])
        self.centres = {c: proj.inverse(*grid.center(*grid.col_row(c))) for c, o in enumerate(self.owner) if o >= 0}

    def vintage(self, source: str):
        return self.sources[source].get("vintage")

    def routes(self) -> list[Row]:
        """The road freight flows between two communities (trade.json routes), keyed "a-b"."""
        zones = {z["id"]: z for z in self.trade["zones"]}
        out = []
        for r in self.trade["routes"]:
            a, b = zones[r["a"]], zones[r["b"]]
            states = sorted(self.state_idx[p] for z in (a, b) for p in z["provinces"] if p in self.state_idx)
            out.append(Row(f"{r['a']}-{r['b']}", and_list([a["name"], b["name"]]), r["tons_k"],
                           {"states": states, "cell": a["anchor"]["cell"]}))
        return out


def source_of(m, I: Inputs) -> str:
    return m.source or I.lens[m.lens]["source"]


def year_of(m, I: Inputs) -> int | None:
    if m.year:
        return m.year(I)
    years = _years(pick_es(I.vintage(source_of(m, I))))
    return years[0] if years else None


def pick_es(x):
    return x["es"] if isinstance(x, Text) else x


def _ordered(m, rows: list[Row], end: str) -> list[list[Row]]:
    """Rows grouped by their figure as a line writes it, from the `end` ("max" or "min") inward."""
    groups: dict[str, list[Row]] = {}
    for r in sorted(rows, key=lambda r: (-r.value if end == "max" else r.value, r.key)):
        groups.setdefault(fmt_value(m.fmt, r.value)["es"], []).append(r)
    return list(groups.values())


def _pick(m, rows: list[Row], end: str, k: int = 1) -> list[Row]:
    groups = _ordered(m, rows, end)
    if len(groups) < k:
        raise Skip(f"{m.id}: fewer than {k} places with a figure")
    tied = groups[k - 1]
    if len(tied) > MAX_TIED:
        raise Skip(f"{m.id}: {len(tied)} places tie at {fmt_value(m.fmt, tied[0].value)['es']}")
    return tied


def _outranks(cities: list[Row], value: float, end: str, other: float | None = None) -> bool:
    """Whether Ceuta or Melilla would have come before `value` from `end`, or, in a comparison of the two ends, before
    the `other` end's value from the opposite end (E349)."""
    def before(v, x, e):
        return v > x if e == "max" else v < x
    return any(before(r.value, value, end) or (other is not None and before(r.value, other, "min" if end == "max" else "max"))
               for r in cities)


def reads_zero(t) -> bool:
    """A figure written without a digit other than 0 (0 %, 0,0 %, 0 €)."""
    return not re.search(r"[1-9]", t["es"])


def _merge(rows: list[Row]) -> dict | None:
    places = [r.place for r in rows if r.place]
    if not places:
        return None
    return {"states": sorted({s for p in places for s in p.get("states", [])}),
            "cells": sorted({c for p in places for c in p.get("cells", [])}), "cell": places[0]["cell"]}


def _join(parts) -> Text | None:
    parts = [p for p in parts if p]
    out = parts[0] if parts else None
    for p in parts[1:]:
        out = out + tr("; ", "; ") + p
    return out


def _caveat(m, I: Inputs, extra=()) -> Text | None:
    return _join([*(x(I) if callable(x) else x for x in (m.caveat, m.note)), *extra])


def _cap(t: Text) -> Text:
    return t.map(lambda s, lang: s[:1].upper() + s[1:])


def resolve_line(I: Inputs, cid: str, n: int, t) -> dict:
    """One template said with today's data, as a line of consejeros_<key>.json; Skip when it cannot be."""
    m = MEASURES[t.measure]
    if t.op not in allowed_ops(m):
        raise ValueError(f"{cid}-{n}: {m.id} does not allow {t.op}")
    every = m.rows(I)
    rows = [r for r in every if r.value is not None]
    # Ceuta and Melilla are autonomous cities, not provinces: a line about provinces neither names nor counts them,
    # and says so when either would have come before the place it names (E349).
    cities = [r for r in rows if m.level == "province" and r.key in CEUTA_MELILLA]
    rows = [r for r in rows if r not in cities]
    # A ranking that leaves places out for want of a figure says which, unless the measure declares why (its note).
    missing = [r.name for r in every if r.value is None and not (m.level == "province" and r.key in CEUTA_MELILLA)]
    if not rows:
        raise Skip(f"{m.id}: no figure")
    end = "min" if t.op == "min" or (t.op == "rank" and m.higher_is == "bad") else "max"
    picked = rows[:1] if t.op == "national" else _pick(m, rows, end, t.rank if t.op == "rank" else 1)
    if m.fmt == "signed1" and t.op != "national" and (picked[0].value >= 0 if end == "min" else picked[0].value <= 0):
        raise Skip(f"{m.id}: the {end} change is not a {'fall' if end == 'min' else 'rise'}, as the line says")
    source = source_of(m, I)
    year = year_of(m, I)
    used = t.slots("es")
    exact = fmt_value(m.fmt, picked[0].value)
    if reads_zero(exact) and picked[0].value != 0:
        raise Skip(f"{m.id}: {picked[0].value} would read as {exact['es']}")
    # The line says its figure rounded (say_value) and no second one; the exact figures, the rank and the source go
    # in its fact, under «Fuente y contexto» (E370).
    values = {"valor": say_value(m.fmt, picked[0].value, t.feminine)}
    where = SPAIN if t.op == "national" else picked[0].name if len(picked) == 1 else and_list([r.name for r in picked])
    if t.op != "national":
        values["lugar"] = where
    fact = [tr("{p}: {v}", "{p}: {v}").format(p=where, v=exact)]
    if t.op == "rank":
        values["puesto"] = tr(ordinal_words(t.rank, "es", m.gender), ordinal_words(t.rank, "en", m.gender))
        fact[0] = fact[0] + tr(" ({n} de {t})", " ({n} of {t})").format(
            n=tr(ordinal(t.rank, "es", m.gender), ordinal(t.rank, "en", m.gender)), t=str(len(rows)))
    if m.since:
        values["desde"] = str(m.since(I))
    other, named = None, list(picked) if t.op != "national" else []
    if t.vs in ("min", "max"):
        others = _pick(m, rows, t.vs)
        if {r.key for r in others} & {r.key for r in picked}:
            raise Skip(f"{m.id}: the two ends are the same place")
        values["otro_lugar"] = others[0].name if len(others) == 1 else and_list([r.name for r in others])
        other = others[0].value
        named = picked + others
        fact.append(tr("{p}: {v}", "{p}: {v}").format(p=values["otro_lugar"], v=fmt_value(m.fmt, other)))
    elif t.vs == "national":
        other = m.national(I)
        values["comparación"] = compare_words(picked[0].value, other)
        fact.append(tr("{p}: {v}", "{p}: {v}").format(p=SPAIN, v=fmt_value(m.fmt, other)))
    if other is not None and reads_zero(fmt_value(m.fmt, other)) and other != 0:
        raise Skip(f"{m.id}: {other} would read as {fmt_value(m.fmt, other)['es']} in the fact")
    text = _cap(t.text.format(**{k: v for k, v in values.items() if k in used})).map(
        lambda x, lang: de_millions(x) if lang == "es" else x)
    dated = year and str(year) not in SHORT[source]["es"]  # «el Censo de 2021» says its year already
    said = tr("Según {s} ({y}).", "According to {s} ({y}).").format(s=SHORT[source], y=str(year)) if dated else \
        tr("Según {s}.", "According to {s}.").format(s=SHORT[source])
    fact_text = _cap(_join(fact).map(lambda x, _: x + ".") + tr(" ", " ") + said)
    line = {"id": f"{cid}-{n}", "character": cid, "text": text, "fact": fact_text, "measure": m.id, "op": t.op,
            "level": m.level, "value": picked[0].value}
    if other is not None:
        line["values"] = [other]
    line |= {"source": source}
    if m.also:
        line["also_sources"] = list(m.also)
    notes = [r.note for r in named]
    if t.op != "national" and missing and not m.note:
        notes.append(missing_note(missing))
    if t.op != "national" and _outranks(cities, picked[0].value, end, other if t.vs in ("min", "max") else None):
        notes.append(NO_CEUTA_MELILLA)
    lens = m.lens if m.lens in I.lens or m.lens in BROWSER_LENSES else None
    line |= {"year": year, "caveat": _caveat(m, I, notes), "lens": lens, "place": _merge(named)}
    if lens and m.open:
        line["open"] = {"lens": lens, **m.open}  # hash keys that open the lens on the view the line speaks of
    if names := [r.name for r in named if isinstance(r.name, str)]:
        line["names"] = names  # the proper names the line says, as their source writes them
    return line


def interleave(per_char: dict[str, list[dict]]) -> list[dict]:
    """c1-l1, c2-l1, …, c1-l2, …: every character keeps the same number of lines (the caller trims them)."""
    n = min(len(v) for v in per_char.values())
    return [per_char[c][i] for i in range(n) for c in per_char]


def resolve(read) -> tuple[dict[str, dict], list[str]]:
    """({ministry key: consejeros_<key>.json}, [what was skipped and why]). read(name) → a web data file, joined."""
    I = Inputs(read)
    picks = load_picks()
    docs, skipped = {}, []
    for ministry in picks["ministries"]:
        key = ministry["key"]
        advisor, section = MINISTRIES[key]
        characters, per_char, quotes = [], {}, {}
        for c in ministry["characters"]:
            cid, ch = c["id"], CHARACTERS[c["id"]]
            characters.append({"id": cid, "name": c["name"], "kind": c["kind"], "initials": ch.initials,
                               "tagline": ch.tagline, "fit": tr(c["fit"], ch.fit_en), "quote": quote_doc(c, ch),
                               "trait": caracter.doc(c)})
            quotes[cid] = (c["quote_es"], c["quote_en"]) if c["quote_es"] else None
            lines = []
            for n, t in enumerate(TEMPLATES[cid], 1):
                if problems := template_problems(cid, t, quotes[cid]):
                    raise ValueError("; ".join(problems))
                try:
                    lines.append(resolve_line(I, cid, n, t))
                except Skip as why:
                    skipped.append(f"{key}/{cid}-{n}: {why}")
            per_char[cid] = lines
        keep = min(len(v) for v in per_char.values())
        for cid, lines in per_char.items():
            skipped += [f"{key}/{line['id']}: left out so every character has {keep} lines" for line in lines[keep:]]
        lines = interleave(per_char)
        favor = []
        if key in FAVOR_TEMPLATES:
            cid, t = FAVOR_TEMPLATES[key]
            if problems := template_problems(cid, t, quotes[cid]):
                raise ValueError("; ".join(problems))
            try:
                favor.append(resolve_line(I, cid, "f1", t))
            except Skip as why:
                skipped.append(f"{key}/{cid}-f1: {why}")
        doc = {"version": 1, "ministry": key, "advisor": advisor, "section": section,
               "name": tr(ministry["name_es"], ministry["name_en"]), "characters": characters, "lines": lines}
        if favor:
            doc["favor_lines"] = favor
        doc["sources"] = sorted({s for line in lines + favor for s in [line["source"], *line.get("also_sources", [])]})
        docs[key] = doc
    return docs, skipped


def build() -> None:
    docs, skipped = resolve(lambda name: load_web(name, texts=True))
    for key, doc in docs.items():
        write_web(f"{PREFIX}_{key}.json", doc)
    for s in skipped:
        print(f"    ! {s}")


def expedition_quips(read=None) -> list[dict]:
    """The lines that name a place, as the Expediciones deck's quips (E313: id, advisor, text, lens, cells, states,
    cell, value, source); `advisor` is the panel, so Hacienda's lines go to Economy, and the text opens with the
    character's name."""
    docs, _ = resolve(read or (lambda name: load_web(name, texts=True)))
    out = []
    for key, doc in docs.items():
        names = {c["id"]: c["name"] for c in doc["characters"]}
        for line in doc["lines"]:
            place = line["place"]
            if not place:
                continue
            out.append({"id": f"{PREFIX}-{line['id']}", "advisor": doc["advisor"],
                        "text": Text(**{lang: f"{names[line['character']]}: {s}" for lang, s in line["text"].items()}),
                        "lens": line["lens"], "cells": place["cells"], "states": place["states"], "cell": place["cell"],
                        "value": line["value"], "source": line["source"]})
    return out


# The words say_value puts before a rounded figure, and the side of it they put the exact one on: "más del 10 %" is
# above, "casi el 10 %" below, "cerca del 10 %" or a bare "10 %" either.
APPROX = re.compile(r"^(?:(?P<above>más del |más de |over )|(?P<below>casi el |casi |almost )|cerca del |cerca de |unos |unas "
                    r"|el |about )?(?P<figure>.*)$")


def said_figure(measure: str, value: float, lang: str) -> tuple[str, str] | None:
    """The figure a line of `measure` says for `value` in `lang`, rounded as the line writes it, without its
    approximation word, and the side of it the exact figure is on (+, - or ?); None for a measure this module does not
    know."""
    m = MEASURES.get(measure)
    if m is None:
        return None
    g = APPROX.match(say_value(m.fmt, value)[lang])
    return g["figure"], "+" if g["above"] else "-" if g["below"] else "?"


def reads_the_same(a: tuple[str, str] | None, b: tuple[str, str] | None) -> bool:
    """Whether two said figures read alike: the same rounded figure, unless one is over it and the other under it
    ("más de cincuenta mil" and "casi cincuenta mil" can be told apart; "cerca del 10 %" and "casi el 10 %" cannot)."""
    return bool(a and b) and a[0] == b[0] and {a[1], b[1]} != {"+", "-"}


def favor_problems(doc: dict) -> list[str]:
    """What breaks the favor lines' rules in a consejeros doc: a speaker who is the first or the last of the turns (the
    speaker would not change when the favor line joins the rotation, or when it wraps), a speaker who already says the
    same measure (the favor line would read as their own next rank, E403), or a figure a line of the ministry already
    says, exact or as the lines round it ("casi el 10 %" after "cerca del 10 %" of the same measure, E356)."""
    out = []
    lines = doc["lines"]
    for line in doc.get("favor_lines", []):
        if lines and line["character"] in (lines[0]["character"], lines[-1]["character"]):
            out.append(f"{line['id']}: its speaker is the first or the last of the turns")
        same = [x for x in lines if x["measure"] == line["measure"]]
        if any(x["character"] == line["character"] for x in same):
            out.append(f"{line['id']}: its speaker already says this measure")
        if any(x["value"] == line["value"] or any(reads_the_same(said_figure(x["measure"], x["value"], lang),
                                                                 said_figure(line["measure"], line["value"], lang))
                                                  for lang in ("es", "en")) for x in same):
            out.append(f"{line['id']}: a line of the ministry already says its figure")
    return out


def _first_difference(want, got, path="") -> str:
    """Where two JSON values first differ, as a path (lines/3/text)."""
    if isinstance(want, dict) and isinstance(got, dict):
        for k in sorted(set(want) | set(got)):
            if want.get(k) != got.get(k):
                return _first_difference(want.get(k), got.get(k), f"{path}/{k}")
    elif isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        for k, (a, b) in enumerate(zip(want, got)):
            if a != b:
                return _first_difference(a, b, f"{path}/{k}")
    return path or "/"


def check(web_dir) -> list[tuple[str, str]]:
    """On a map of a country in COUNTRIES (world.json), each consejeros_<key>.json and its English overlay against the
    file the data give today, whole: lines, figures, texts, notes, characters and quotes, so a change to the lines,
    the roster or a data file shows as a FAIL until the files are rebuilt; a missing file is a FAIL. Also every source
    in sources.json and at least MIN_LINES lines per character; a skipped template is a WARN."""
    web_dir = Path(web_dir)
    world = read_web(web_dir, "world.json", optional=True) or {}
    if (world.get("country") or {}).get("id") not in COUNTRIES:
        return []
    langs = ("es", "en")
    out = []
    try:
        docs, skipped = resolve(lambda name: read_web(web_dir, name, langs))
    except (Skip, ValueError, KeyError, FileNotFoundError) as exc:
        return [("FAIL", f"the lines cannot be resolved: {exc}")]
    out += [("FAIL", f"character traits: {p}") for p in caracter.problems(load_picks())]
    known = {s["id"] for s in read_web(web_dir, "sources.json")}
    for key in KEYS:
        name = f"{PREFIX}_{key}.json"
        files = [name, overlay_name(name, langs[1])]
        if missing := [f for f in files if not (web_dir / f).exists()]:
            out.append(("FAIL", f"{', '.join(missing)}: missing (build spain_consejeros)"))
            continue
        base, over = split(docs[key], langs)
        want = json.loads(json.dumps([base, over[langs[1]]], ensure_ascii=False))
        got = [read_web(web_dir, f) for f in files]
        if got != want:
            where = _first_difference(want, got)
            out.append(("FAIL", f"{name}: not what the data and the lines give today, from {where} (rebuild)"))
        doc = docs[key]
        if missing := sorted(set(doc["sources"]) - known):
            out.append(("FAIL", f"{name}: sources missing from sources.json: {missing}"))
        counts = {c["id"]: 0 for c in doc["characters"]}
        for line in doc["lines"]:
            counts[line["character"]] += 1
        if few := [c for c, n in counts.items() if n < MIN_LINES]:
            out.append(("FAIL", f"{name}: fewer than {MIN_LINES} lines for {', '.join(few)}"))
        out += [("FAIL", f"{name}: {p}") for p in favor_problems(doc)]
    for s in skipped:
        out.append(("WARN", f"skipped {s}"))
    n = sum(len(d["lines"]) for d in docs.values())
    nf = sum(len(d.get("favor_lines", [])) for d in docs.values())
    if not any(level == "FAIL" for level, _ in out):
        out.append(("PASS", f"{n} lines and {nf} favor lines of {sum(len(d['characters']) for d in docs.values())} "
                            f"characters in {len(docs)} ministries, each file as its data and lines give it"))
    return out
