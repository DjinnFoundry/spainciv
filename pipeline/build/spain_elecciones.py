"""Spain's general elections on the hexes (DECISIONS E121–E124): the lenses `elecciones` (the list with most votes),
`participacion` (turnout) and `fragmentacion` (effective number of parties), one Congreso election at a time, and
elecciones.json / elecciones_votos.json for the election selector (web/js/ext/elecciones).

* **Units** (`units`, E121). The Ministry publishes one row per municipality as it was at the election. Each row goes
  to today's municipality with its code (or its code in `ALIASES`), or along the chain of municipalities it was
  absorbed or merged into (ine_alteraciones). Each of today's municipalities missing from the election joins the
  municipality it split from (or the ones it merged from) when that change may be after the election, or the one it
  had been absorbed into before leaving it again; a municipality that existed then and is missing from the file has no
  result. Units that share one of today's municipalities are merged (union-find), and their votes and census add up.
  Boundary transfers between municipalities that still exist are ignored. What stays unresolved is counted and listed:
  votes of codes that reach no municipality of today (`left_out`) and today's municipalities without a unit
  (`no_result`).
* **Hexes** (`aggregate`). votes_hex(list) = Σ_units votes_u(list) × share_u(hex), share_u(hex) = Σ_{m∈u} w(m, hex) ÷
  Σ_{m∈u} w(m), with w the Padrón weights of lenses.spread_population (the weights of every municipal lens); census,
  voters and blank votes the same way. These are estimates per hex: the Ministry publishes municipalities.
* **Lists**. A municipality's votes are by the list that ran there (PSC in Barcelona); each list counts with the
  candidacy the Ministry accumulates it with nationally, its head (PSOE). The measures are by head; the tooltip names
  each head by its list with most votes in the hex ("PSC (PSOE)").
* **Measures**. The most voted list is the argmax of the heads' summed votes (an exact tie is its own category,
  `empate`); turnout = Σ voters ÷ Σ census at the count, residents in Spain (CER); fragmentation = 1 ÷ Σ pᵢ² over the
  heads' votes (Laakso & Taagepera 1979), in the hexes and for Spain alike (Spain: the municipal rows, CER).
* **Residents abroad** (CERA). The Ministry gives them only inside its national row: its census and voters minus the
  municipal rows' are theirs. Where that leaves a negative census or voters, or a turnout outside 0–100 % (1977, 1979
  and 1982), the national row does not reconcile with the municipal ones and no turnout with CERA is given
  (`cera_consistent`; check fails it on an official file).
* **Parties** (E122). A list's category is the partidos.csv row of its head, found by its siglas as the Ministry writes
  them (and by its name, for the rows that name their candidacies: the Ministry gives some siglas to several). A head
  that leads a hex in some election and has no row fails the build. The colours are a convention of this map
  (Wikipedia's party colour table, cited per row); check fails two categories that lead hexes in one election with
  colours closer than COLOUR_MIN.
* **Fixed domain** across elections: the 2nd–98th percentile of every election's hex values pooled, so a colour reads
  the same in every year.
* **Files**. elecciones.json: every election's lists, national figures, coverage and turnout note, and the latest
  election's tooltip lists. elecciones_votos.json: the other elections' values. Both store land cells only (those with
  an owner, in index order), and a tooltip as TOP pairs [list, share of the valid vote in ‰], -1 where there are fewer.
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import polygon_cells
from ..core.hexgrid import HexGrid
from ..core.lang import Num, tr
from ..core.store import atomic_write_text, web_dir
from . import lens_files
from .lenses import percentile_domain
from .spain_national import national as national_figure
from .texts_es import month_year

FILE, VOTES_FILE = "elecciones", "elecciones_votos"
SHARES = "elecciones_cuotas"  # data/elecciones_cuotas/<election id>.json: the vote-share lens's values (E590)
PRODUCES = [f"{FILE}.json", f"{VOTES_FILE}.json"]
SOURCES = ["infoelectoral", "ine_alteraciones", "infoelectoral_mesas", "ine_secciones"]
DATA = Path(__file__).resolve().parent.parent / "sources" / "es" / "data"
PARTIES, BLOCS = DATA / "partidos.csv", DATA / "bloques.csv"
# The vote-share lens (E590-E592). A head is an option of its election when it holds OPTION_NATIONAL of Spain's valid
# vote or OPTION_PROVINCE of some province's (residents in Spain, the municipal rows); the rest are «Otros».
OPTION_NATIONAL, OPTION_PROVINCE = 0.01, 0.10
BLOC_IDS = ("izquierda", "derecha", "centro", "territorial")  # the blocs, in the selector's order
# The second view of the blocs (E611): the territorial parties go by their European family, those without one apart.
FAMILY_IDS = ("izquierda", "derecha", "centro", "sin")
# Each view of the blocs: its id, the prefix of its option keys and its blocs (A300). The territorial view is E592's.
VIEWS = (("territorial", "bloc", BLOC_IDS), ("familia", "familia", FAMILY_IDS))
NO_BLOC = "ninguno"  # bloques.csv: a party of no bloc counts as «Otros»
OTHERS = "otros"
SHARE_BASE = "#1d1a2f"  # the low end of a share ramp (TURNOUT_RAMP's), rising to the option's colour
OTHERS_COLOR = "#9a93a8"
BLOC_COLORS = {"izquierda": "#e0533d", "derecha": "#3f7fd6", "centro": "#f0a23a", "territorial": "#3daa7d"}
# The familia view reuses the blocs' colours; «sin familia» has a muted one of its own, a convention (E612).
VIEW_COLORS = {"territorial": BLOC_COLORS, "familia": {**BLOC_COLORS, "sin": "#8a9a91"}}
SECTION_STEP_KM = 0.25  # polygon_cells' scanline step for a census section (E594)
TIE = "empate"
TIE_COLOR = "#f1eee6"  # near white, far from every party colour (check keeps them COLOUR_MIN apart)
TIE_HEAD = -1  # measures' winner of a tied hex
TIE_TOL = 1e-9  # relative: two summed vote counts this close are a tie (they are equal products of the same shares)
TOP = 3  # lists in a hex's tooltip
NATIONAL_TOP = 5  # lists in the panel's national line
LEFT_OUT_MAX = 0.005  # share of an election's census its unresolved codes may hold before check fails
# CIE76 ΔE between two categories that lead hexes in one election: COLOUR_MIN anywhere (the legend tells them apart),
# COLOUR_NEAR when they lead hexes within NEAR hexes of each other (the map tells them apart).
COLOUR_MIN, COLOUR_NEAR, NEAR = 10, 15, 3
TURNOUT_RAMP = ["#1d1a2f", "#36315e", "#4f5f8f", "#5f93a8", "#86c3ae", "#d5ecb4"]
FRAGMENT_RAMP = ["#1f1830", "#47295c", "#7a3c78", "#b05a74", "#de8c6c", "#f6cf8c"]
SEP = ";"
# Ministry code → INE code, for a row the Ministry files under a code INE never gave. EL ROBLEDO (Ciudad Real) is 13099
# in the 1986 file (02198606_MUNI.zip) and 13901, INE's code, from the 1989 file (02198910_MUNI.zip) on; INE's old
# codes of Ciudad Real end at 13098.
ALIASES = {"13099": "13901"}


# --- parties --------------------------------------------------------------------------------------------------------

def load_parties(path: Path = PARTIES) -> list[dict]:
    """partidos.csv: [{clave, siglas: [spellings], nombres: [candidacy names, empty: any], color, fuente}], in file
    order (the legend's order). A spelling is in two rows only when they name their candidacies apart."""
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]
    out, seen = [], {}
    for r in rows:
        spellings = [s.strip() for s in r["siglas"].split(SEP) if s.strip()]
        names = [s.strip() for s in (r.get("nombres") or "").split(SEP) if s.strip()]
        if not r["clave"] or not spellings or not r["color"].startswith("#") or not r["fuente"]:
            raise ValueError(f"partidos.csv: incomplete row {r}")
        for key in ((s, n) for s in spellings for n in names or [None]):
            if key in seen:
                raise ValueError(f"partidos.csv: {key[0]!r} in both {seen[key]} and {r['clave']}")
            seen[key] = r["clave"]
        out.append({"clave": r["clave"], "siglas": spellings, "nombres": names, "color": r["color"],
                    "fuente": r["fuente"]})
    if len({r["clave"] for r in out}) != len(out):
        raise ValueError("partidos.csv: duplicate clave")
    return out


def party_index(parties: list[dict]) -> dict[tuple, int]:
    """(siglas, candidacy name or None) → row."""
    return {(s, n): k for k, p in enumerate(parties) for s in p["siglas"] for n in p["nombres"] or [None]}


def find_party(index: dict[tuple, int], siglas: str, name: str) -> int | None:
    """A candidacy's row: the one that names it, else the one of its siglas that names none."""
    return index.get((siglas, name), index.get((siglas, None)))


def load_blocs(parties: list[dict], path: Path = BLOCS) -> dict[str, dict[str, str]]:
    """bloques.csv: per view, partidos.csv clave → bloc ({"territorial": {clave: one of BLOC_IDS or NO_BLOC},
    "familia": {clave: one of FAMILY_IDS or NO_BLOC}}). Every party row has exactly one bloc row with its reason
    (`criterio`), or the build fails: the classification is this map's and nothing falls through. A territorial row
    also has its European family (`familia`, E611) with its reason and sources (`criterio_familia`, `fuente_familia`);
    any other row leaves them empty and keeps its bloc in both views."""
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    out = {view: {} for view, _, _ in VIEWS}
    for r in rows:
        text = lambda k: (r.get(k) or "").strip()
        family = (text("familia"), text("criterio_familia"), text("fuente_familia"))
        if r["bloque"] not in BLOC_IDS + (NO_BLOC,) or not text("criterio"):
            raise ValueError(f"bloques.csv: bad row {r}")
        if r["bloque"] == "territorial" and (family[0] not in FAMILY_IDS or not all(family)):
            raise ValueError(f"bloques.csv: {r['clave']!r} is territorial and needs its familia (one of "
                             f"{', '.join(FAMILY_IDS)}), criterio_familia and fuente_familia (E611)")
        if r["bloque"] != "territorial" and any(family):
            raise ValueError(f"bloques.csv: {r['clave']!r} is not territorial and keeps its bloc in both views: leave "
                             "familia, criterio_familia and fuente_familia empty (E611)")
        if r["clave"] in out["territorial"]:
            raise ValueError(f"bloques.csv: {r['clave']!r} twice")
        out["territorial"][r["clave"]] = r["bloque"]
        out["familia"][r["clave"]] = family[0] or r["bloque"]
    keys = {p["clave"] for p in parties}
    if set(out["territorial"]) != keys:
        raise ValueError(f"bloques.csv and partidos.csv differ: missing {sorted(keys - set(out['territorial']))}, "
                         f"extra {sorted(set(out['territorial']) - keys)}")
    return out


def mix(a: str, b: str, t: float) -> str:
    """The sRGB colour `t` of the way from #rrggbb `a` to `b`."""
    pa, pb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def share_ramp(color: str) -> list[str]:
    """A share lens's ramp: from SHARE_BASE through the option's colour to a lighter tint of it, so a dark party colour
    still reads against the low end."""
    return [SHARE_BASE, mix(SHARE_BASE, color, 0.35), mix(SHARE_BASE, color, 0.7), color, mix(color, "#ffffff", 0.45)]


def lab(color: str) -> tuple[float, float, float]:
    """CIE L*a*b* (D65) of an sRGB #rrggbb."""
    def linear(c):
        c /= 255
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = (linear(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    xyz = ((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b,
           (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
    fx, fy, fz = (t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in xyz)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: str, b: str) -> float:
    """CIE76 colour difference: the distance in L*a*b*."""
    return math.dist(lab(a), lab(b))


def close_colours(winner: list, colors: list[str], grid: HexGrid) -> list[tuple[int, int, float]]:
    """The pairs of categories leading hexes in one election (`winner` per cell) with colours closer than COLOUR_MIN,
    or than COLOUR_NEAR when they lead hexes within NEAR of each other: [(a, b, ΔE)], a < b."""
    led = sorted({w for w in winner if w is not None})
    gap = {(a, b): delta_e(colors[a], colors[b]) for k, a in enumerate(led) for b in led[k + 1:]}
    out = {p for p, d in gap.items() if d < COLOUR_MIN}
    near = {p for p, d in gap.items() if d < COLOUR_NEAR} - out
    for i, a in enumerate(winner):
        if a is None or not near:
            continue
        ring, seen = [i], {i}
        for _ in range(NEAR):
            ring = [j for x in ring for j in grid.neighbours(x) if j not in seen]
            seen.update(ring)
        for j in seen:
            p = (min(a, b), max(a, b)) if (b := winner[j]) is not None else None
            if p in near:
                near.discard(p)
                out.add(p)
    return sorted((a, b, gap[a, b]) for a, b in out)


# --- names -----------------------------------------------------------------------------------------------------------

LOWER = {"de", "del", "la", "las", "los", "el", "y", "e", "i", "en"}


def title_case(name: str) -> str:
    """A name the file writes in capitals, as INE writes names: "PEDROSA DEL REY" → "Pedrosa del Rey"."""
    words = name.lower().split()
    return " ".join(w if k and w in LOWER else w[:1].upper() + w[1:] for k, w in enumerate(words))


def tidy(text: str) -> str:
    """A list's siglas or name without the file's stray marks: wrapping quotes and a trailing hyphen
    ("PODEMOS-IU-", '"EN COMÚ PODEM"')."""
    return re.sub(r'^["«]+|["»]+$', "", text.strip()).rstrip("-").strip()


def folded(text: str) -> str:
    """A name without case, accents or punctuation, to tell two candidacies' names apart."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower())


# --- units ------------------------------------------------------------------------------------------------------------

class DisjointSet:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def before(event: dict, day: str) -> bool:
    """Is the change known to have happened before the election of `day` (ISO)? Its date of effect when it has one,
    else the end of the period that recorded it: a yearly page's (ISO dates) or a census's (a change "between 1970 and
    1981" may be after a 1979 election)."""
    if event.get("effective"):
        return event["effective"] < day
    if event.get("between_dates"):
        return event["between_dates"][1] <= day
    return event["between_censuses"][1] < int(day[:4])


def aliased(result: dict) -> dict:
    """The election with its rows under INE's codes (`ALIASES`)."""
    rows = result["municipalities"]
    out = {}
    for code, m in rows.items():
        to = ALIASES.get(code, code)
        if to != code and to in rows:
            raise ValueError(f"elections {result['id']}: {code} is an alias of {to}, which has its own row")
        out[to] = m
    return {**result, "municipalities": out}


def units(election: set[str], current: list[str], events: list[dict], day: str) -> dict:
    """The election's units on today's municipalities: {units: [{codes: election codes, current: today's codes}],
    left_out: election codes no chain takes to a municipality of today, no_result: today's codes without a unit,
    merged: [{into, codes}] the units holding more than one code}."""
    now = set(current)
    fates, births = defaultdict(list), defaultdict(list)
    for e in events:
        if "into" in e:
            fates[e["code"]].append(e)
        else:
            births[e["code"]].append(e)

    def targets(code: str, pool: set[str], seen: frozenset = frozenset()) -> set[str]:
        """The codes of `pool` that `code` was absorbed or merged into, following the chain."""
        out = set()
        for e in fates.get(code, []):
            for x in e["into"]:
                if x in pool:
                    out.add(x)
                elif x not in seen:
                    out |= targets(x, pool, seen | {code})
        return out

    def sources(code: str, seen: frozenset = frozenset()) -> set[str]:
        out = set()
        for e in births.get(code, []):
            if before(e, day):
                continue
            for x in e["from"]:
                if x in election:
                    out.add(x)
                elif x not in seen:
                    out |= sources(x, seen | {code})
        return out

    ds = DisjointSet()
    for c in election | now:
        ds.find(c)
    for k in election - now:
        for t in targets(k, now):
            ds.union(k, t)
    # A municipality of today missing from the election joins the one it split from, or the one it had been absorbed
    # into and later left again (Marchamalo: part of Guadalajara in the 1970s, a municipality again in 1999).
    for c in now - election:
        for s in sources(c) | targets(c, election):
            ds.union(c, s)
    groups: dict[str, set[str]] = defaultdict(set)
    for c in election | now:
        groups[ds.find(c)].add(c)
    out, left_out, no_result, merged = [], [], [], []
    for members in sorted(groups.values(), key=min):
        codes, today = sorted(members & election), sorted(members & now)
        if not codes:
            no_result += today
        elif not today:
            left_out += codes
        else:
            out.append({"codes": codes, "current": today})
            if len(members) > 1:
                into = today[0] if today[0] in election else (codes[0] if codes[0] in now else today[0])
                merged.append({"into": into, "codes": sorted(members - {into})})
    return {"units": out, "left_out": sorted(left_out), "no_result": sorted(no_result), "merged": merged}


# --- hexes --------------------------------------------------------------------------------------------------------

def effective_parties(votes) -> float | None:
    """Laakso–Taagepera: 1 ÷ Σ pᵢ² of the lists' vote shares (two lists at 50 % → 2.0); None without votes."""
    total = sum(votes)
    return 1 / sum((v / total) ** 2 for v in votes) if total else None


def leader(votes: dict[int, float], tie: int) -> int | None:
    """The key with most votes; `tie` when two share the most (to TIE_TOL); None without votes."""
    ranked = sorted(((v, k) for k, v in votes.items() if v > 0), key=lambda vk: (-vk[0], vk[1]))
    if not ranked:
        return None
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] <= TIE_TOL * ranked[0][0]:
        return tie
    return ranked[0][1]


def section_cells(secciones: dict, proj, grid: HexGrid, step_km: float = SECTION_STEP_KM) -> dict[str, dict]:
    """Each census section's share of its area in each hex: {CUSEC: {cell: share}} (geo.polygon_cells on the map
    projection; a section smaller than the scanline step goes whole to the hex of its centroid)."""
    out = {}
    for code, rings in secciones.items():
        xy = [[proj(lon, lat) for lon, lat in r] for r in rings]
        cells = polygon_cells(xy, 1.0, grid, step_km)
        if cells:
            out[code] = cells
    return out


def section_totals(mesas: dict, result: dict) -> tuple[dict[str, list], dict]:
    """The election's sections by municipality, {ine5: [(CUSEC, {census, voters, blank, votes})]}, for the
    municipalities whose sections add up to the municipal file's census, blank, null and votes for each list; and what
    was left to the municipal spread: {municipalities: [codes whose sections do not add up]}."""
    by_muni: dict[str, list] = defaultdict(list)
    for code, sec in mesas["sections"].items():
        by_muni[code[:5]].append((code, sec))
    out, off = {}, []
    for code, m in result["municipalities"].items():
        secs = by_muni.get(code)
        if not secs:
            continue
        votes = Counter()
        for _, sec in secs:
            votes.update(sec["votes"])
        same = (sum(x["census"] for _, x in secs) == m["census"] and sum(x["blank"] for _, x in secs) == m["blank"]
                and sum(x["null"] for _, x in secs) == m["null"] and dict(votes) == dict(m["votes"]))
        if not same:
            off.append(code)
            continue
        out[code] = [(k, {"census": x["census"], "voters": x["blank"] + x["null"] + sum(x["votes"].values()),
                          "blank": x["blank"], "votes": x["votes"]}) for k, x in secs]
    return out, {"municipalities": sorted(off)}


def _totals(rows, list_of: dict[str, int]) -> dict:
    """Census, voters, blank and votes by list of municipal rows or sections."""
    out = {"census": 0, "voters": 0, "blank": 0, "votes": Counter()}
    for r in rows:
        out["census"] += r["census"]
        out["voters"] += r["voters"]
        out["blank"] += r["blank"]
        for cand, n in r["votes"].items():
            out["votes"][list_of[cand]] += n
    return out


def _minus(a: dict, b: dict) -> dict:
    return {"census": a["census"] - b["census"], "voters": a["voters"] - b["voters"], "blank": a["blank"] - b["blank"],
            "votes": Counter({k: v - b["votes"].get(k, 0) for k, v in a["votes"].items()})}


def aggregate(result: dict, made: dict, counties: list[str], weights: list, list_of: dict[str, int],
              sections: dict | None = None) -> dict:
    """One election on the hexes. `result`: the interim election ({municipalities, candidacies}); `made`: its units;
    `weights`: spread_population's per cell [(county index, people)]; `list_of`: candidacy code → index of the
    election's list; `sections` (E594): {"totals": section_totals' municipalities, "cells": section_cells}, for an
    election filed by polling station. A unit spreads its census, voters, blank and votes over its hexes as its
    population; a unit of one municipality with sections places each section on the unit's hexes it covers (by area,
    in proportion) and spreads only what is left (the sections with no polygon, or on none of its hexes) by population.
    Returns per cell census, voters, blank and votes {list: n}; `unplaced`, the units on no hex; `reach`, the cells of
    each row with more voters than census; `by_section`, the votes placed section by section; and the totals the hexes
    carry (conservation)."""
    index = {g: k for k, g in enumerate(counties)}
    cells_of: dict[int, list] = defaultdict(list)
    for i, parts in enumerate(weights):
        for k, p in parts:
            cells_of[k].append((i, p))
    n = len(weights)
    cells = {"census": [None] * n, "voters": [None] * n, "blank": [None] * n, "votes": [None] * n}
    reach, unplaced, placed_units = defaultdict(list), [], []
    by_section = {"municipalities": 0, "sections": 0, "votes": 0, "left": 0, "municipal": 0}
    sec_totals = (sections or {}).get("totals", {})
    sec_cells = (sections or {}).get("cells", {})

    def add(i: int, t: dict, f: float) -> None:
        if cells["votes"][i] is None:
            cells["census"][i] = cells["voters"][i] = cells["blank"][i] = 0.0
            cells["votes"][i] = defaultdict(float)
        cells["census"][i] += t["census"] * f
        cells["voters"][i] += t["voters"] * f
        cells["blank"][i] += t["blank"] * f
        for key, v in t["votes"].items():
            if v:
                cells["votes"][i][key] += v * f

    for u in made["units"]:
        spread: dict[int, float] = defaultdict(float)
        for c in u["current"]:
            if c in index:
                for i, p in cells_of[index[c]]:
                    spread[i] += p
        pop = sum(spread.values())
        rows = {c: result["municipalities"][c] for c in u["codes"]}
        total = _totals(rows.values(), list_of)
        if not pop:
            unplaced.append(u)
            continue
        placed_units.append(total)
        rest = total
        code = u["codes"][0]
        if u["codes"] == u["current"] and len(u["codes"]) == 1 and code in sec_totals:
            by_section["municipalities"] += 1
            by_section["municipal"] += sum(total["votes"].values())
            for cusec, sec in sec_totals[code]:
                share = {i: f for i, f in sec_cells.get(cusec, {}).items() if i in spread}
                whole = sum(share.values())
                if not whole:
                    continue
                t = _totals([sec], list_of)
                for i, f in share.items():
                    add(i, t, f / whole)
                rest = _minus(rest, t)
                by_section["sections"] += 1
                by_section["votes"] += sum(t["votes"].values())
            by_section["left"] += sum(rest["votes"].values())
        for i, p in spread.items():
            add(i, rest, p / pop)
        for c, r in rows.items():
            if r["voters"] > r["census"]:
                reach[c] += sorted(spread)
    cells["votes"] = [None if v is None else dict(v) for v in cells["votes"]]
    return {"cells": cells, "unplaced": unplaced, "reach": dict(reach), "by_section": by_section,
            "totals": {"census": sum(t["census"] for t in placed_units), "voters": sum(t["voters"] for t in placed_units),
                       "votes": sum(sum(t["votes"].values()) for t in placed_units)}}  # of the placed units


def conserved(agg: dict, eid: str) -> None:
    """The hexes hold every census entry, voter and vote of the units placed on the map, or the build fails."""
    cells = agg["cells"]
    got = {"census": sum(v for v in cells["census"] if v), "voters": sum(v for v in cells["voters"] if v),
           "votes": sum(sum(v.values()) for v in cells["votes"] if v)}
    for k, want in agg["totals"].items():
        if abs(got[k] - want) > 1e-6 * max(want, 1):
            raise ValueError(f"elections {eid}: the hexes hold {got[k]:,.1f} of {k}, the units {want:,}")


def fold(votes: dict[int, float], heads: list[int]) -> tuple[dict[int, float], dict[int, int]]:
    """A cell's votes by list folded to their heads (`heads`: each list's head list): ({head: votes}, {head: its list
    with most votes there})."""
    by_head: dict[int, float] = defaultdict(float)
    best: dict[int, int] = {}
    for k, v in sorted(votes.items()):
        if v <= 0:
            continue
        h = heads[k]
        by_head[h] += v
        if h not in best or v > votes[best[h]]:
            best[h] = k
    return by_head, best


def measures(cells: dict, heads: list[int]) -> dict:
    """Per cell, from the votes by list folded to their heads: winner (the head list, TIE_HEAD, or None), turnout
    (3 dp), fragmentation (2 dp) and top [[list, share of the valid vote in ‰]] of the TOP heads, each named by its list
    with most votes in the cell."""
    n = len(cells["census"])
    winner, turnout, frag, top = [None] * n, [None] * n, [None] * n, [None] * n
    for i in range(n):
        votes = cells["votes"][i]
        if votes is None:
            continue
        census = cells["census"][i]
        turnout[i] = round(cells["voters"][i] / census, 3) if census else None
        by_head, best = fold(votes, heads)
        if not by_head:
            continue
        winner[i] = leader(by_head, TIE_HEAD)
        frag[i] = round(effective_parties(by_head.values()), 2)
        valid = sum(by_head.values()) + cells["blank"][i]
        ranked = sorted(by_head.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP]
        top[i] = [[best[h], round(1000 * v / valid)] for h, v in ranked]
    return {"winner": winner, "turnout": turnout, "fragmentation": frag, "top": top}


def vote_options(result: dict, lists: list[dict], list_of: dict[str, int], parties: list[dict],
                 bloc_of: dict[str, dict[str, str]]) -> list[dict]:
    """The election's options in the vote-share lens (E590, E591): the heads with OPTION_NATIONAL of Spain's valid vote
    or OPTION_PROVINCE of a province's (residents in Spain: the municipal rows), most voted nationally first, heads of
    one party row joined (1977's independents); then, for each of VIEWS in turn, each of its blocs with votes
    (bloques.csv, E611) in its order; then «Otros», every other head. [{key: party clave | "<view prefix>:<id>" |
    OTHERS, kind, heads, share of Spain's valid vote}] (`list` and `blocs`: the head of a list option and the key of
    its bloc in each view, {view: key}, without the views where it has none; `bloc` and `view`: a bloc's id and view).
    A head kept without a partidos.csv row fails the build."""
    head = lambda c: head_of(c, lists, list_of)
    nat, prov, valid = Counter(), defaultdict(Counter), Counter()
    for code, m in result["municipalities"].items():
        valid[code[:2]] += sum(m["votes"].values()) + m["blank"]
        for c, n in m["votes"].items():
            nat[head(c)] += n
            prov[code[:2]][head(c)] += n
    total = sum(valid.values())
    ranked = sorted(nat, key=lambda h: (-nat[h], h))
    kept = [h for h in ranked if nat[h] >= OPTION_NATIONAL * total
            or any(prov[p][h] >= OPTION_PROVINCE * valid[p] for p in prov if valid[p])]
    missing = sorted({lists[h]["siglas"] for h in kept if lists[h]["party"] is None})
    if missing:
        raise ValueError(f"partidos.csv has no row for {', '.join(repr(s) for s in missing)} ({result['id']}), an "
                         "option of the vote-share lens: add it, with its bloc in bloques.csv (DECISIONS E591)")
    out, by_key = [], {}
    for h in kept:
        key = parties[lists[h]["party"]]["clave"]
        if key in by_key:
            by_key[key]["heads"].append(h)
        else:
            blocs = {view: f"{prefix}:{b}" for view, prefix, _ in VIEWS
                     if (b := bloc_of_head(h, view, lists, parties, bloc_of)) != NO_BLOC}
            by_key[key] = {"key": key, "kind": "list", "list": h, "blocs": blocs, "heads": [h]}
            out.append(by_key[key])
    for view, prefix, ids in VIEWS:
        blocs = defaultdict(list)
        for h in ranked:
            if (b := bloc_of_head(h, view, lists, parties, bloc_of)) != NO_BLOC:
                blocs[b].append(h)
        out += [{"key": f"{prefix}:{b}", "kind": "bloc", "view": view, "bloc": b, "heads": blocs[b]}
                for b in ids if blocs[b]]
    out.append({"key": OTHERS, "kind": "other", "heads": [h for h in ranked if h not in kept]})
    for o in out:
        o["share"] = round(sum(nat[h] for h in o["heads"]) / total, 4)
    return out


def head_of(candidacy: str, lists: list[dict], list_of: dict[str, int]) -> int:
    """The head a candidacy's votes count with (E122)."""
    return lists[list_of[candidacy]].get("head", list_of[candidacy])


def bloc_of_head(h: int, view: str, lists: list[dict], parties: list[dict],
                 bloc_of: dict[str, dict[str, str]]) -> str:
    """The bloc of head `h` in `view`, NO_BLOC for a list without a partidos.csv row."""
    p = lists[h]["party"]
    return NO_BLOC if p is None else bloc_of[view][parties[p]["clave"]]


def bloc_votes(result: dict, lists: list[dict], list_of: dict[str, int], parties: list[dict],
               bloc_of: dict[str, dict[str, str]]) -> dict[str, int]:
    """The votes of Spain's municipalities (residents in Spain) that go to some bloc, per view: {view: votes} (E613).
    The views split the same votes differently, so every municipality gives some bloc the same votes in each; one
    that does not fails the build, naming it."""
    totals = Counter()
    for code, m in sorted(result["municipalities"].items()):
        got = {view: 0 for view, _, _ in VIEWS}
        for c, n in m["votes"].items():
            h = head_of(c, lists, list_of)
            for view in got:
                if bloc_of_head(h, view, lists, parties, bloc_of) != NO_BLOC:
                    got[view] += n
        if len(set(got.values())) > 1:
            raise ValueError(f"elections {result['id']}: in {m['name']} ({code}) the views of the blocs hold different "
                             f"votes, {got}: a party is in a bloc in one view and in none in another (E613)")
        totals.update(got)
    return {view: totals[view] for view, _, _ in VIEWS}


def option_shares(cells: dict, heads: list[int], options: list[dict]) -> list[list]:
    """Per option, each cell's share of the valid vote (votes for lists + blank) in ‰, None without a result."""
    n = len(cells["census"])
    out = [[None] * n for _ in options]
    for i in range(n):
        votes = cells["votes"][i]
        if votes is None:
            continue
        by_head, _ = fold(votes, heads)
        valid = sum(by_head.values()) + cells["blank"][i]
        if not valid:
            continue
        for k, o in enumerate(options):
            out[k][i] = round(1000 * sum(by_head.get(h, 0) for h in o["heads"]) / valid)
    return out


# --- the elections ----------------------------------------------------------------------------------------------------

def election_lists(result: dict, index: dict[tuple, int]) -> tuple[list, dict]:
    """The election's lists: its heads, most voted nationally first, then the other lists with municipal votes, most
    voted first; [{siglas, name (tidied), party: the head's row | None, head: list index (lists other than heads)}],
    and candidacy code → list index."""
    cand = result["candidacies"]
    nat = dict(result["national_top"])
    muni = Counter()
    for m in result["municipalities"].values():
        muni.update(m["votes"])
    by_head = Counter()
    for c, v in muni.items():
        by_head[cand[c]["head"]] += v
    heads = sorted(set(nat) | set(by_head), key=lambda h: (-nat.get(h, 0), -by_head[h], h))
    others = sorted(set(muni) - set(heads), key=lambda c: (-muni[c], c))
    list_of = {c: k for k, c in enumerate(heads + others)}
    lists = []
    for c in heads + others:
        h = cand[c]["head"]
        entry = {"siglas": tidy(cand[c]["siglas"]), "name": tidy(cand[c]["name"]),
                 "party": find_party(index, cand[h]["siglas"], cand[h]["name"])}
        lists.append(entry if c == h else {**entry, "head": list_of[h]})
    return lists, list_of


def reported(result: dict) -> set[str]:
    """The election's municipalities with data: a row with no census and no voters (ten Burgos rows of 1979) is a
    hole in the file, so today's municipality has no result rather than a result of nothing."""
    return {c for c, m in result["municipalities"].items() if m["census"] or m["voters"]}


def coverage(result: dict, made: dict, aggregated: dict, names: dict[str, str]) -> dict:
    """What the election's file covers on today's map: its municipalities and units, the units of more than one code,
    the codes left out with their census, today's municipalities without a result, and the rows with more voters than
    census with the cells they reach. Names are today's (INE's) when the code still exists, else the file's in title
    case."""
    left = made["left_out"] + [c for u in aggregated["unplaced"] for c in u["codes"]]
    rows = result["municipalities"]
    name = lambda c: names.get(c) or title_case(rows[c]["name"])
    return {"municipalities": len(rows), "units": len(made["units"]) - len(aggregated["unplaced"]),
            "merged": [{**m, "name": name(m["into"]), "names": [name(c) for c in m["codes"]]} for m in made["merged"]],
            "left_out": [{"code": c, "name": name(c), "census": rows[c]["census"]} for c in sorted(left)],
            "no_result": [{"code": c, "name": names.get(c, c)} for c in made["no_result"]],
            "mismatch": result.get("mismatch") or {"municipalities": 0, "votes": 0},
            # Rows with more voters than census, as the file has them (1977: Purullena, 2,012 voters on a census of
            # 1,331): kept, never trimmed, so a hex can show a turnout over 100 %; `cells`, the hexes their unit reaches.
            "over_census": [{"code": c, "name": name(c), "census": m["census"], "voters": m["voters"],
                             "cells": aggregated["reach"].get(c, [])}
                            for c, m in sorted(rows.items()) if m["voters"] > m["census"]]}


def national(result: dict, lists_of: dict[str, int]) -> dict:
    """The panel's national line: CER totals (the municipal rows) and Spain's fragmentation from them; the file's
    national row (file 07, which also counts the residents abroad) and whether it reconciles with the municipal rows
    (`cera_consistent`: the residents abroad it implies have a census, and 0 to 100 % of it voted); the NATIONAL_TOP
    heads of file 08 with their share of valid votes (lists + blank)."""
    rows = result["municipalities"].values()
    census_cer, voters_cer = sum(r["census"] for r in rows), sum(r["voters"] for r in rows)
    heads = Counter()
    for r in rows:
        for cand, n in r["votes"].items():
            heads[result["candidacies"][cand]["head"]] += n
    nat = result["national"]
    cera_census, cera_voters = nat["census"] - census_cer, nat["voters"] - voters_cer
    return {"census_cer": census_cer, "voters_cer": voters_cer, "turnout_cer": round(voters_cer / census_cer, 4),
            "fragmentation": round(effective_parties(list(heads.values())), 2),
            "census": nat["census"], "voters": nat["voters"], "turnout": round(nat["voters"] / nat["census"], 4),
            "cera_consistent": cera_census > 0 and 0 <= cera_voters <= cera_census,
            "top": [{"list": lists_of[h], "votes": v, "share": round(v / nat["valid"], 4)}
                    for h, v in result["national_top"][:NATIONAL_TOP]]}


def month_label(iso: str):
    return month_year(int(iso[:4]), int(iso[5:7]))


NOTE_CERA = tr("Sin los residentes en el extranjero (CERA): el Ministerio no reparte su voto por municipios. Con ellos, "
               "la participación de España en {month} fue del {pct} %.",
               "Without the residents abroad (CERA): the Ministry does not split their vote by municipality. With them, "
               "Spain's turnout in {month} was {pct}%.")
NOTE_NO_CERA = tr("Sin los residentes en el extranjero (CERA): el Ministerio no reparte su voto por municipios. En "
                  "{month}, la fila nacional de su fichero no cuadra con la suma de los municipios, así que no hay "
                  "participación de España con ellos.",
                  "Without the residents abroad (CERA): the Ministry does not split their vote by municipality. In "
                  "{month}, its file's national row does not reconcile with the sum of the municipalities, so there is "
                  "no turnout for Spain with them.")


def turnout_note(date: str, nat: dict):
    """The participacion lens's note for an election (the panel puts it on the lens when the election is picked)."""
    if nat["cera_consistent"]:
        return NOTE_CERA.format(month=month_label(date), pct=Num(100 * nat["turnout"], 1))
    return NOTE_NO_CERA.format(month=month_label(date))


def base_of(result: dict, agg: dict, mesas: dict | None, off: dict | None) -> dict:
    """What an election's hexes rest on, for the panel and check: {kind: "municipios"} or, for the election filed by
    polling station, {kind: "secciones", file, municipalities (placed section by section), sections (placed), votes
    (placed section by section), left (votes of those municipalities spread by population), off (municipalities
    whose sections do not add up to the municipal file)}."""
    if not mesas or mesas["id"] != result["id"]:
        return {"kind": "municipios"}
    return {"kind": "secciones", "file": mesas["file"], **agg["by_section"], "off": off["municipalities"]}


def build_doc(infoelectoral: dict, events: list[dict], counties: list[str], weights: list,
              names: dict[str, str], parties: list[dict] | None = None, sections: dict | None = None,
              blocs: dict[str, dict[str, str]] | None = None) -> dict:
    """Every election on the hexes: {categories (party rows that lead some hex), elections: [{id, date, official, file,
    last_modified, lists, national, coverage, note, base, options, bloc_votes, winner, turnout, fragmentation, top,
    shares}]} with `winner` indexing the categories (then the tie), `top` and the list options the election's `lists`,
    `shares` one per-cell array per option. `sections`: {mesas: infoelectoral_mesas, cells: section_cells} (E594).
    `parties` and `blocs` come together (a test's own table) or not at all (partidos.csv and bloques.csv)."""
    if parties is None:
        parties = load_parties()
        blocs = load_blocs(parties)
    elif blocs is None:
        raise ValueError("build_doc: a party table needs its blocs")
    bloc_of = blocs
    index = party_index(parties)
    tie = len(parties)
    mesas = (sections or {}).get("mesas")
    out, leading = [], defaultdict(set)
    for result in infoelectoral["elections"]:
        result = aliased(result)
        made = units(reported(result), counties, events, result["date"])
        lists, list_of = election_lists(result, index)
        placed, off = None, None
        if mesas and mesas["id"] == result["id"]:
            totals, off = section_totals(mesas, result)
            placed = {"totals": totals, "cells": sections["cells"]}
        agg = aggregate(result, made, counties, weights, list_of, placed)
        conserved(agg, result["id"])
        heads_of = [l.get("head", k) for k, l in enumerate(lists)]
        got = measures(agg["cells"], heads_of)
        options = vote_options(result, lists, list_of, parties, bloc_of)
        got["shares"] = option_shares(agg["cells"], heads_of, options)
        heads = {w for w in got["winner"] if w is not None and w != TIE_HEAD}
        missing = sorted({lists[h]["siglas"] for h in heads if lists[h]["party"] is None})
        if missing:
            raise ValueError(f"partidos.csv has no row for {', '.join(repr(s) for s in missing)} ({result['id']}), "
                             "which lead some hex: add them (DECISIONS E122)")
        for h in heads:
            leading[lists[h]["party"]].add((result["id"], lists[h]["name"]))
        got["winner"] = [None if w is None else tie if w == TIE_HEAD else lists[w]["party"] for w in got["winner"]]
        nat = national(result, list_of)
        out.append({"id": result["id"], "date": result["date"], "official": result["official"],
                    "file": result["file"], "last_modified": result["last_modified"], "lists": lists,
                    "national": nat, "coverage": coverage(result, made, agg, names),
                    "note": turnout_note(result["date"], nat), "base": base_of(result, agg, mesas, off),
                    "options": [{k: v for k, v in o.items() if k != "heads"} for o in options],
                    "bloc_votes": bloc_votes(result, lists, list_of, parties, bloc_of), **got})
    used = sorted({w for e in out for w in e["winner"] if w is not None and w != tie})
    remap = {k: j for j, k in enumerate(used)}
    remap[tie] = len(used)
    for e in out:
        e["winner"] = [None if w is None else remap[w] for w in e["winner"]]
        for l in e["lists"]:
            l["party"] = remap.get(l["party"])
    return {"categories": [{**parties[k], "leading": sorted(leading[k])} for k in used], "elections": out,
            "colors": {p["clave"]: p["color"] for p in parties}}


# --- lenses and files ------------------------------------------------------------------------------------------------

ORIGIN = tr(" Origen de los datos: Ministerio del Interior.", " Data source: Ministerio del Interior.")
BLOC_NAMES = {"izquierda": tr("Izquierda", "Left"), "derecha": tr("Derecha", "Right"), "centro": tr("Centro", "Centre"),
              "territorial": tr("Nacionalistas y regionalistas", "Nationalists and regionalists")}
BLOC_TEXT = {
    "izquierda": tr("Partidos de familia socialista, comunista, verde o de izquierda.",
                    "Parties of the socialist, communist, green or left family."),
    "derecha": tr("Partidos de familia democristiana, conservadora o de extrema derecha.",
                  "Parties of the Christian democrat, conservative or far-right family."),
    "centro": tr("Partidos de familia liberal.", "Parties of the liberal family."),
    "territorial": tr("Partidos cuya razón de ser es un territorio: nacionalistas, regionalistas, provinciales.",
                      "Parties whose reason to be is a territory: nationalist, regionalist, provincial."),
}
FAMILY_NAMES = {
    "izquierda": tr("Izquierda (por familia europea)", "Left (by European family)"),
    "derecha": tr("Derecha (por familia europea)", "Right (by European family)"),
    "centro": tr("Centro (por familia europea)", "Centre (by European family)"),
    "sin": tr("Nacionalistas y regionalistas sin familia europea",
              "Nationalists and regionalists without a European family"),
}
FAMILY_TEXT = {
    "izquierda": tr("Partidos de familia socialista, comunista, verde o de izquierda, también los nacionalistas y "
                    "regionalistas de esa familia europea.",
                    "Parties of the socialist, communist, green or left family, nationalists and regionalists of that "
                    "European family included."),
    "derecha": tr("Partidos de familia democristiana, conservadora o de extrema derecha, también los nacionalistas y "
                  "regionalistas de esa familia europea.",
                  "Parties of the Christian democrat, conservative or far-right family, nationalists and regionalists "
                  "of that European family included."),
    "centro": tr("Partidos de familia liberal, también los nacionalistas y regionalistas de esa familia europea.",
                 "Parties of the liberal family, nationalists and regionalists of that European family included."),
    "sin": tr("Nacionalistas y regionalistas sin eurodiputados en un grupo del Parlamento Europeo que dé familia y "
              "sin familia de izquierda, derecha o centro en ParlGov (o con «special issue»).",
              "Nationalists and regionalists with no MEPs in a European Parliament group that gives a family, and no "
              "left, right or centre family in ParlGov (or 'special issue')."),
}
# The option picker's short names for the familia view's blocs: its group already says the view (E612).
FAMILY_SHORT = {**{b: BLOC_NAMES[b] for b in ("izquierda", "derecha", "centro")},
                "sin": tr("Sin familia europea", "No European family")}
OTHERS_NAME = tr("Otras candidaturas", "Other lists")
BLOC_RULE = "https://github.com/DjinnFoundry/spainciv/blob/main/pipeline/sources/es/data/bloques.csv"
BLOC_NOTE = tr("Los bloques son una clasificación de este mapa, con una regla para todos los partidos: primero, los de "
               "un territorio; después, la familia europea de cada uno. Los que no tienen familia ni territorio "
               "(independientes, animalistas) van en «Otras candidaturas». Hay otra vista, en la que los nacionalistas "
               "y regionalistas van con su familia europea.",
               "The blocs are this map's classification, with one rule for every party: first, those of a territory; "
               "then each one's European family. Those with neither (independents, animalists) go in «Other lists». "
               "There is another view, in which the nationalist and regionalist parties go with their European "
               "family.")
FAMILY_NOTE = tr("Los bloques son una clasificación de este mapa. En esta vista, cada partido nacionalista o regionalista "
                 "va con su familia europea: el grupo del Parlamento Europeo de sus eurodiputados; si no tiene, la "
                 "familia que le da ParlGov. Los que no tienen ninguna van juntos "
                 "en «Nacionalistas y regionalistas sin familia europea». Los demás partidos están en el mismo bloque "
                 "que en la otra vista.",
                 "The blocs are this map's classification. In this view each nationalist or regionalist party goes "
                 "with its European family: the European Parliament group of its MEPs; failing that, the family "
                 "ParlGov gives it. Those with none go together in «Nationalists "
                 "and regionalists without a European family». The other parties are in the same bloc as in the "
                 "other view.")
# The views of the blocs (E611, E612): their names and notes, and the names and descriptions of their blocs.
VIEW_TEXT = {"territorial": {"name": tr("Nacionalistas aparte", "Nationalists apart"), "note": BLOC_NOTE,
                             "blocs": BLOC_NAMES, "short": BLOC_NAMES, "texts": BLOC_TEXT},
             "familia": {"name": tr("Por familia europea", "By European family"), "note": FAMILY_NOTE,
                         "blocs": FAMILY_NAMES, "short": FAMILY_SHORT, "texts": FAMILY_TEXT}}
HEX_NOTE = tr(
    " Las generales de julio de 2023 van por sección censal: el Ministerio publica cada mesa, y cada sección del INE "
    "reparte los votos y el censo de las suyas entre los hexágonos que cubre, según su superficie. Las demás van por "
    "municipio, que es lo que publica el Ministerio: cada municipio reparte sus votos y su censo entre sus hexágonos "
    "como reparte su población (Padrón del INE, {year}). Así que los valores por hexágono son estimaciones. Los "
    "municipios que han cambiado desde la elección (fusiones, absorciones, segregaciones) llevan sus votos a los de hoy "
    "(INE, Alteraciones de los municipios).",
    " The general election of July 2023 goes by census section: the Ministry publishes every polling station, and each "
    "INE section shares the votes and census of its stations among the hexes it covers, by area. The others go by "
    "municipality, which is what the Ministry publishes: each one shares its votes and census among its hexes as it "
    "shares its population (INE Padrón, {year}). So the values per hex are estimates. Municipalities that have changed "
    "since the election (mergers, absorptions, splits) take their votes to today's (INE, «Alteraciones de los "
    "municipios»).")
FIXED = tr("Escala fija en las {n} elecciones: del percentil 2 al 98 de los hexágonos de todas ellas",
           "Fixed scale across the {n} elections: 2nd to 98th percentile of the hexes of all of them")
FIXED_NOTE = tr(" Los colores son los mismos en todas las elecciones: abarcan del percentil 2 al 98 de los hexágonos de "
                "las {n} juntas, y los valores de fuera se pintan con el color del extremo.",
                " The colours are the same in every election: they span the 2nd–98th percentile of the hexes of all "
                "{n} together, and values beyond are drawn at the end colours.")
SHARED = tr("Candidaturas distintas a las que el fichero da las mismas siglas: {names}",
            "Different lists the file gives the same siglas: {names}")


def heading(name, iso: str):
    return name + tr(" · generales de ", " · general election of ") + month_label(iso)


def lens_set(made: dict, year: int) -> list[dict]:
    """The four lenses with the latest election's values (the selector swaps them; the game reads these)."""
    latest, meta = made["elections"][-1], made["doc"]["elections"][-1]
    n, domains = len(made["elections"]), made["domains"]
    # election_date: the election the values are of (the game's turnout clue names its year).
    common = {"group": "government", "source": "infoelectoral",
              "also_sources": ["ine_alteraciones", "infoelectoral_mesas", "ine_secciones"],
              "touch_details": True, "higher_is": "neutral", "election_date": latest["date"],
              "null_label": tr("Sin resultado: el fichero del Ministerio no trae datos de este municipio",
                               "No result: the Ministry's file has no data for this municipality")}
    cats = made["categories"]
    return [{
        "id": "elecciones", "name": tr("Candidatura más votada", "Most voted list"), "icon": "l-ballot", "emoji": "🗳️",
        **common, "heading": heading(tr("Candidatura más votada", "Most voted list"), latest["date"]),
        "unit": tr("candidatura con más votos", "list with most votes"), "format": "category", "scale": "linear",
        "categories": cats, "ramp": [c["color"] for c in cats], "domain": [0, len(cats) - 1], "hide_empty": True,
        "note": tr("Los colores son una convención de este mapa, tomada de la tabla de colores de partidos de Wikipedia, "
                   "y no dicen nada de las candidaturas. Cada lista cuenta con la candidatura con la que el Ministerio "
                   "la agrupa en el total nacional: el PSC cuenta con el PSOE.",
                   "The colours are a convention of this map, taken from Wikipedia's party colour table, and say "
                   "nothing about the lists. Each list counts with the candidacy the Ministry groups it with in the "
                   "national total: PSC counts with PSOE."),
        "description": tr(
            "La candidatura con más votos en el hexágono en las elecciones al Congreso, sumados los votos de sus "
            "municipios. Un empate exacto es su propia categoría.",
            "The list with most votes in the hex at the Congreso election, adding up its municipalities' votes. An "
            "exact tie is a category of its own.") + HEX_NOTE.format(year=str(year)) + ORIGIN,
        "values": latest["winner"],
    }, {
        "id": "participacion", "name": tr("Participación", "Turnout"), "icon": "l-turnout", "emoji": "📥", **common,
        "heading": heading(tr("Participación", "Turnout"), latest["date"]),
        "unit": tr("votantes ÷ censo, residentes en España", "voters ÷ census, residents in Spain"), "format": "pct",
        "decimals": 1, "scale": "linear", "ramp": TURNOUT_RAMP, "domain": domains["participacion"],
        "scale_text": FIXED.format(n=n), **national_figure(meta["national"]["turnout_cer"], "source", 4),
        "note": meta["note"],
        "description": tr(
            "Votantes (votos a candidaturas, en blanco y nulos) ÷ censo del escrutinio, de los residentes en España "
            "(CER), sumados los de los municipios del hexágono.",
            "Voters (votes for lists, blank and null) ÷ census at the count, of the residents in Spain (CER), adding "
            "up the hex's municipalities.") + HEX_NOTE.format(year=str(year)) + FIXED_NOTE.format(n=n) + ORIGIN,
        "values": latest["turnout"],
    }, {
        "id": "fragmentacion", "name": tr("Fragmentación del voto", "Vote fragmentation"), "icon": "l-fragment",
        "emoji": "🧩", **common, "heading": heading(tr("Fragmentación del voto", "Vote fragmentation"), latest["date"]),
        "unit": tr("partidos efectivos", "effective parties"), "format": "float", "decimals": 1, "scale": "linear",
        "ramp": FRAGMENT_RAMP, "domain": domains["fragmentacion"], "scale_text": FIXED.format(n=n),
        **national_figure(meta["national"]["fragmentation"], "source", 2),
        "description": tr(
            "Número efectivo de partidos de Laakso y Taagepera: 1 ÷ Σ pᵢ², con pᵢ la parte de los votos a candidaturas "
            "de cada lista en el hexágono (Comparative Political Studies 12(1), 1979, doi:10.1177/001041407901200101). "
            "Dos listas al 50 % dan 2,0; una sola, 1,0.",
            "Laakso and Taagepera's effective number of parties: 1 ÷ Σ pᵢ², with pᵢ each list's share of the votes for "
            "lists in the hex (Comparative Political Studies 12(1), 1979, doi:10.1177/001041407901200101). Two lists at "
            "50% give 2.0; a single one, 1.0.") + HEX_NOTE.format(year=str(year)) + FIXED_NOTE.format(n=n) + ORIGIN,
        "values": latest["fragmentation"],
    }, vote_lens(made, latest, meta, common, year)]


VOTE_ID = "voto"
VOTE_HEADING = tr("{name}, parte del voto", "{name}, share of the vote")


def vote_lens(made: dict, latest: dict, meta: dict, common: dict, year: int) -> dict:
    """The vote-share lens with the latest election's first option, its most voted list in Spain (E590); the panel
    swaps the option and the election."""
    first = meta["options"][0]
    style = made["styles"][first["key"]]
    name = option_name(first, meta["lists"], made["categories"])
    return {
        "id": VOTE_ID, "name": tr("Voto por candidatura", "Vote by list"), "icon": "l-vote-share", "emoji": "📊",
        **common, "heading": heading(VOTE_HEADING.format(name=name), latest["date"]), "option": first["key"],
        "unit": tr("parte del voto válido", "share of the valid vote"), "format": "pct", "decimals": 1,
        "scale": "linear", "ramp": style["ramp"], "domain": style["domain"],
        "scale_text": tr("Escala fija para cada opción en todas las elecciones: de 0 al percentil 98 de los hexágonos",
                         "Fixed scale for each option across the elections: 0 to the 98th percentile of the hexes"),
        **national_figure(first["share"], "source", 4),
        "note": BLOC_NOTE,
        "description": tr(
            "La parte del voto válido (votos a candidaturas y en blanco) que se llevó en el hexágono lo que se elige "
            "en el panel: una candidatura, un bloque o el resto. Salen como opción las candidaturas con al menos el "
            "1 % del voto válido de España o el 10 % del de alguna provincia, contados los residentes en España; cada "
            "lista cuenta con la candidatura con la que el Ministerio la agrupa en el total nacional.",
            "The share of the valid vote (votes for lists and blank) that what is picked in the panel took in the hex: "
            "a list, a bloc or the rest. The lists offered are those with at least 1% of Spain's valid vote or 10% of "
            "some province's, counting the residents in Spain; each list counts with the candidacy the Ministry groups "
            "it with in the national total.") + HEX_NOTE.format(year=str(year)) + ORIGIN,
        "values": [None if v is None else v / 1000 for v in latest["shares"][0]],
    }


def categories(used: list[dict]) -> list[dict]:
    """The `elecciones` categories: each party row that leads some hex (siglas as the Ministry writes them), in
    partidos.csv's order, then the tie. The description is the latest full name of a list of it that leads a hex, or,
    when one election has different candidacies of it leading (INDEP in 1977), their names."""
    out = []
    for p in used:
        by_election = defaultdict(dict)
        for eid, name in p["leading"]:
            by_election[eid].setdefault(folded(name), name)
        shared = [sorted(v.values()) for v in by_election.values() if len(v) > 1]
        latest = by_election[max(by_election)]
        description = SHARED.format(names="; ".join(shared[-1])) if shared else next(iter(latest.values()))
        out.append({"id": p["clave"], "name": p["siglas"][0], "color": p["color"], "description": description})
    return out + [{"id": TIE, "name": tr("Empate", "Tie"), "color": TIE_COLOR,
                   "description": tr("Dos candidaturas con los mismos votos", "Two lists with the same votes")}]


def land_cells(owner: list[int]) -> list[int]:
    """The cells the files store, in index order: those with an owner."""
    return [c for c, o in enumerate(owner) if o >= 0]


def pack(values: list, land: list[int], what: str) -> list:
    """A per-cell array on the land cells only; a value off them fails."""
    if sum(v is not None for v in values) != sum(values[c] is not None for c in land):
        raise ValueError(f"elections {what}: a value on a cell without an owner")
    return [values[c] for c in land]


def pack_top(top: list, land: list[int]) -> list[int]:
    """The tooltip lists on the land cells: TOP pairs [list, share ‰] a cell, [-1, -1] for each one it lacks."""
    flat = []
    for c in land:
        t = top[c] or []
        for k in range(TOP):
            flat += t[k] if k < len(t) else [-1, -1]
    return flat


def option_name(option: dict, lists: list[dict], cats: list[dict]):
    """How the panel and the heading name an option: a list by its party's name in the legend (else its siglas), a
    bloc by its view's names (VIEW_TEXT), the rest OTHERS_NAME."""
    if option["kind"] == "bloc":
        return VIEW_TEXT[option["view"]]["blocs"][option["bloc"]]
    if option["kind"] == "other":
        return OTHERS_NAME
    l = lists[option["list"]]
    return cats[l["party"]]["name"] if l["party"] is not None else l["siglas"]


def option_style(raw: dict, land: list[int]) -> dict:
    """Each option key's colour, ramp and domain, the same in every election ([0, the 98th percentile of the hexes of
    every election it is an option of], rounded up): {key: {color, ramp, domain}}."""
    pooled, colors = defaultdict(list), {}
    for e in raw["elections"]:
        for o, values in zip(e["options"], e["shares"]):
            pooled[o["key"]] += [values[c] / 1000 for c in land if values[c] is not None]
            colors[o["key"]] = (VIEW_COLORS[o["view"]][o["bloc"]] if o["kind"] == "bloc" else OTHERS_COLOR
                                if o["kind"] == "other" else raw["colors"][o["key"]])
    out = {}
    for key, values in pooled.items():
        color = colors[key]
        hi = (percentile_domain(values, False) or [0, 1])[1]
        out[key] = {"color": color, "ramp": share_ramp(color), "domain": [0, hi if hi > 0 else 0.01]}
    return out


def make(infoelectoral: dict, events: list[dict], world: dict, weights: list, names: dict[str, str],
         parties: list[dict] | None = None, sections: dict | None = None,
         blocs: dict[str, dict[str, str]] | None = None) -> dict:
    """{doc: elecciones.json, votes: elecciones_votos.json, shares: {election id: elecciones_cuotas/<id>.json},
    categories, elections, domains, styles} for the map's world and weights."""
    raw = build_doc(infoelectoral, events, world["counties"], weights, names, parties, sections, blocs)
    elections = raw["elections"]
    cats = categories(raw["categories"])
    land = land_cells(world["owner"])
    pooled = {k: [v for e in elections for c in land if (v := e[field][c]) is not None]
              for k, field in (("participacion", "turnout"), ("fragmentacion", "fragmentation"))}
    domains = {k: percentile_domain(v, False) for k, v in pooled.items()}
    styles = option_style(raw, land)
    meta_keys = ("id", "date", "official", "file", "last_modified", "lists", "national", "coverage", "note", "base",
                 "options", "bloc_votes")
    doc = {"vintage": elections[-1]["date"], "parties": cats, "domains": domains, "tooltip_lists": TOP,
           "voto": {"folder": SHARES, "styles": styles, "rule": BLOC_RULE,
                    "views": [{"id": view, "name": VIEW_TEXT[view]["name"], "note": VIEW_TEXT[view]["note"]}
                              for view, _, _ in VIEWS],
                    "blocs": [{"id": b, "key": f"{prefix}:{b}", "view": view, "name": VIEW_TEXT[view]["blocs"][b],
                               "short": VIEW_TEXT[view]["short"][b], "description": VIEW_TEXT[view]["texts"][b]}
                              for view, prefix, ids in VIEWS for b in ids],
                    "others": OTHERS_NAME},
           "elections": [{**{k: e[k] for k in meta_keys}, "kind": "congreso"} for e in elections]}
    doc["elections"][-1]["top"] = pack_top(elections[-1]["top"], land)
    votes = {"vintage": elections[-1]["date"], "elections": [
        {"id": e["id"], **{f: pack(e[f], land, f"{e['id']} {f}") for f in ("winner", "turnout", "fragmentation")},
         "top": pack_top(e["top"], land)} for e in elections[:-1]]}
    shares = {e["id"]: {"shares": [pack(v, land, f"{e['id']} share {o['key']}") for o, v in zip(e["options"], e["shares"])]}
              for e in elections}
    for e in elections:
        over = {i for x in e["coverage"]["over_census"] for i in x["cells"]}
        if any(v is not None and v > 1 and i not in over for i, v in enumerate(e["turnout"])):
            raise ValueError(f"elections {e['id']}: a hex over 100 % turnout that no row with more voters than census "
                             f"reaches")
    return {"doc": doc, "votes": votes, "shares": shares, "categories": cats, "elections": elections,
            "domains": domains, "styles": styles}


def write_shares(shares: dict) -> None:
    """data/elecciones_cuotas/<id>.json, numbers only (fetched as they are, app.loadNumbers); a file of an election no
    longer built is removed."""
    folder = web_dir() / SHARES
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob("*.json"):
        if stale.stem not in shares:
            stale.unlink()
    for eid, doc in shares.items():
        atomic_write_text(folder / f"{eid}.json", json.dumps(doc, separators=(",", ":")))


def missing_codes(elections: list[dict]) -> list[int]:
    """Per election, the codes the elections before and after it both have and it lacks (0 for the first and last):
    the holes of a file, as opposed to municipalities that did not exist then."""
    codes = [set(e["municipalities"]) for e in elections]
    return [0] + [len((codes[k - 1] & codes[k + 1]) - codes[k]) for k in range(1, len(codes) - 1)] + [0]


def lenses(world: dict, weights: list, year: int, names: dict[str, str], proj, grid: HexGrid) -> tuple[list[dict], dict, dict, dict]:
    """The four lenses, elecciones.json, elecciones_votos.json and the share files (spain.py writes them)."""
    from ..core.store import load_interim

    data = load_interim("infoelectoral")
    sections = {"mesas": load_interim("infoelectoral_mesas"),
                "cells": section_cells(load_interim("ine_secciones")["sections"], proj, grid)}
    made = make(data, load_interim("ine_alteraciones")["events"], world, weights, names, sections=sections)
    for e, holes in zip(made["doc"]["elections"], missing_codes(data["elections"])):
        c, b = e["coverage"], e["base"]
        print(f"    {e['id']}: {c['municipalities']} municipalities in {c['units']} units, {len(c['merged'])} merged, "
              f"{len(c['left_out'])} codes left out ({sum(x['census'] for x in c['left_out']):,} on the census), "
              f"{len(c['no_result'])} without a result; {holes} codes of the elections before and after missing; "
              f"{len(e['options'])} vote-share options")
        if b["kind"] == "secciones":
            print(f"      by section: {b['sections']:,} sections in {b['municipalities']:,} municipalities, "
                  f"{b['votes']:,} votes; {b['left']:,} spread by population; {len(b['off'])} municipalities whose "
                  f"sections do not add up")
    return lens_set(made, year), made["doc"], made["votes"], made["shares"]


# --- check -------------------------------------------------------------------------------------------------------------

def unpacked(values: list, land: list[int], n: int) -> list:
    out = [None] * n
    for c, v in zip(land, values):
        out[c] = v
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """elecciones.json and elecciones_votos.json against lenses.json and world.json: the files have every election, the
    lenses carry the latest one, every per-cell array has the land's length and valid values, the categories are the
    lens's, two categories leading hexes in one election have colours far enough apart (`close_colours`, the tie
    included), an election leaves out at most LEFT_OUT_MAX of its census (NOTE listing what it leaves out), a hex over
    100 % turnout is one that a row with more voters than census reaches (NOTE listing those rows), and an official
    file's national row reconciles with its municipal rows (`cera_consistent`; a NOTE for a file not official).
    Nothing to check on a map without the files."""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return []
    doc = json.loads(path.read_text())
    vpath = web_dir / f"{VOTES_FILE}.json"
    if not vpath.exists():
        return [("FAIL", f"{VOTES_FILE}.json: missing next to {FILE}.json")]
    votes = json.loads(vpath.read_text())
    lens_by = lens_files.lenses_by_id(web_dir)
    world = json.loads((web_dir / "world.json").read_text())
    owner, grid = world["owner"], HexGrid(**world["grid"])
    land, n = land_cells(owner), len(owner)
    out, bad = [], []
    if any(i not in lens_by for i in ("elecciones", "participacion", "fragmentacion")):
        return [("FAIL", f"{FILE}.json: lenses.json lacks one of elecciones, participacion, fragmentacion")]
    lens = lens_by["elecciones"]
    if [c["id"] for c in lens["categories"]] != [c["id"] for c in doc["parties"]]:
        bad.append("parties are not the categories of the elecciones lens")
    if [e["id"] for e in doc["elections"][:-1]] != [e["id"] for e in votes["elections"]]:
        bad.append(f"{VOTES_FILE}.json does not have every election but the latest")
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    ncat, colours = len(lens["categories"]), [c["color"] for c in doc["parties"]]
    fields = {"winner": "elecciones", "turnout": "participacion", "fragmentation": "fragmentacion"}
    per = [{f: unpacked(e[f], land, n) for f in fields} | {"top": e["top"]} for e in votes["elections"]]
    per.append({f: lens_by[lid]["values"] for f, lid in fields.items()} | {"top": doc["elections"][-1]["top"]})
    if any(lens_by[lid].get("election_date") != doc["elections"][-1]["date"] for lid in fields.values()):
        bad.append("a lens is not of the latest election")
    for meta, e, packed in zip(doc["elections"], per, votes["elections"] + [None]):
        eid = meta["id"]
        if packed and any(len(packed[f]) != len(land) for f in fields) or len(e["top"]) != 2 * TOP * len(land):
            bad.append(f"{eid}: a per-cell array is not {len(land)} land cells long")
            continue
        if any(len(e[f]) != n or any(v is not None and owner[c] < 0 for c, v in enumerate(e[f])) for f in fields):
            bad.append(f"{eid}: a lens array is not {n} long or has a value off the land")
            continue
        if any(w is not None and not (isinstance(w, int) and 0 <= w < ncat) for w in e["winner"]):
            bad.append(f"{eid}: a winner outside the categories")
            continue
        close = close_colours(e["winner"], colours, grid)
        if close:
            bad.append(f"{eid}: colours too close (CIE76 ΔE, {COLOUR_MIN} apart, {COLOUR_NEAR} within {NEAR} hexes): "
                       + ", ".join(f"{doc['parties'][a]['id']}/{doc['parties'][b]['id']} {d:.0f}" for a, b, d in close))
        if any(v is not None and v <= 0 for v in e["turnout"]):
            bad.append(f"{eid}: a turnout of 0 or less")
        oc = meta["coverage"]["over_census"]
        reached = {i for x in oc for i in x["cells"]}
        over = [i for i, v in enumerate(e["turnout"]) if v is not None and v > 1]
        if any(i not in reached for i in over):
            bad.append(f"{eid}: {sum(i not in reached for i in over)} hexes over 100 % turnout that no row with more "
                       f"voters than census reaches")
        if oc:
            out.append(("NOTE", f"{FILE}.json {eid}: {len(oc)} municipalities with more voters than census in the file "
                                f"({', '.join(x['name'] for x in oc[:5])}{' …' if len(oc) > 5 else ''}); {len(over)} "
                                f"hexes over 100 %"))
        if any(v is not None and v < 1 for v in e["fragmentation"]):
            bad.append(f"{eid}: a fragmentation under 1")
        nl = len(meta["lists"])
        if any(not -1 <= k < nl for k in e["top"][::2]):
            bad.append(f"{eid}: a tooltip list outside the election's lists")
        cov, nat = meta["coverage"], meta["national"]
        left = sum(x["census"] for x in cov["left_out"])
        if left > LEFT_OUT_MAX * nat["census_cer"]:
            bad.append(f"{eid}: {left:,} on the census left out, over {LEFT_OUT_MAX:.1%}")
        if cov["left_out"] or cov["no_result"]:
            out.append(("NOTE", f"{FILE}.json {eid}: left out {', '.join(x['name'] for x in cov['left_out'][:8]) or 'none'}"
                                f"{' …' if len(cov['left_out']) > 8 else ''} ({len(cov['left_out'])} codes, {left:,} on "
                                f"the census); {len(cov['no_result'])} municipalities of today without a result"))
        cera_census, cera_voters = nat["census"] - nat["census_cer"], nat["voters"] - nat["voters_cer"]
        consistent = cera_census > 0 and 0 <= cera_voters <= cera_census
        if consistent != nat["cera_consistent"]:
            bad.append(f"{eid}: cera_consistent is not what the national figures say")
        elif not consistent:
            msg = (f"{FILE}.json {eid}: the national row (with residents abroad) has {nat['census']:,} on the census and "
                   f"{nat['voters']:,} voters, the municipal rows {nat['census_cer']:,} and {nat['voters_cer']:,}")
            if meta["official"]:
                bad.append(msg)
            else:
                out.append(("NOTE", msg + " (not official data: no turnout with them is shown)"))
        if cov["mismatch"]["municipalities"]:
            out.append(("NOTE", f"{FILE}.json {eid}: in {cov['mismatch']['municipalities']} municipalities the lists' "
                                f"votes of file 06 differ from file 05's, {cov['mismatch']['votes']:,} votes in all"))
    bad += check_votes(web_dir, doc, lens_by, land, n, per, out)
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}.json: {len(doc['elections'])} elections {doc['elections'][0]['id']}…"
                           f"{doc['elections'][-1]['id']}, {ncat} categories, the latest in the lenses; the vote-share "
                           f"files of every election")]


def check_votes(web_dir: Path, doc: dict, lens_by: dict, land: list[int], n: int, per: list[dict],
                out: list) -> list[str]:
    """The vote-share lens and files (E590-E594): every election has its options (a style each, the first a list) and
    its file, one land-cells array per option with shares in 0–1000 ‰ exactly where the election has a result; an
    option's shares never exceed the valid vote once added up (the lists alone, or the blocs of one view alone, sum to
    at most 1000 ‰, rounding aside); the two views of the blocs split the same votes (E613): their sums in a hex differ
    by rounding at most, and `bloc_votes` has the same votes in both (a NOTE gives them); the lens carries the latest
    election's first option; an election placed by section adds the section votes and those spread by population up to
    its municipalities' votes, and every municipality's sections add up to the municipal file (`off` empty). Problems are returned; NOTEs go to `out`."""
    bad = []
    lens = lens_by.get(VOTE_ID)
    voto = doc.get("voto")
    if lens is None or voto is None:
        return [f"lenses.json lacks the {VOTE_ID} lens or {FILE}.json its voto block"]
    styles, views = voto["styles"], [view for view, _, _ in VIEWS]
    held = []
    for meta, e in zip(doc["elections"], per):
        eid, opts = meta["id"], meta.get("options") or []
        if not opts or opts[0]["kind"] != "list" or any(o["key"] not in styles for o in opts):
            bad.append(f"{eid}: options missing, not led by a list, or without a style")
            continue
        path = web_dir / SHARES / f"{eid}.json"
        if not path.exists():
            bad.append(f"{SHARES}/{eid}.json missing")
            continue
        shares = json.loads(path.read_text())["shares"]
        if len(shares) != len(opts) or any(len(a) != len(land) for a in shares):
            bad.append(f"{SHARES}/{eid}.json: not one land-cells array per option")
            continue
        has = [e["winner"][c] is not None for c in land]
        if any((v is not None) != h for a in shares for v, h in zip(a, has)):
            bad.append(f"{SHARES}/{eid}.json: a share where the election has no result, or none where it has one")
            continue
        if any(v is not None and not (isinstance(v, int) and 0 <= v <= 1000) for a in shares for v in a):
            bad.append(f"{SHARES}/{eid}.json: a share outside 0-1000 ‰")
        # The lists with the rest are every head once, and so are the blocs of each view: none adds up to more than
        # the valid vote (each share is rounded, so by up to half a thousandth each).
        rows_of = lambda kinds, view=None: [a for o, a in zip(opts, shares) if o["kind"] in kinds
                                            and o.get("view") == view]
        for kinds, view in [(("list", "other"), None)] + [(("bloc",), v) for v in views]:
            rows = rows_of(kinds, view)
            if rows and any(sum(v for v in col if v is not None) > 1000 + len(rows) / 2 for col in zip(*rows)):
                bad.append(f"{SHARES}/{eid}.json: the {view or kinds[0]} options add up to more than the valid vote in "
                           f"a hex")
        # The views split the same votes: in every hex their blocs add up to the same, rounding aside.
        a, b = (rows_of(("bloc",), v) for v in views)
        sums = lambda rows: [sum(v or 0 for v in col) for col in zip(*rows)] if rows else [0] * len(land)
        if any(abs(x - y) > (len(a) + len(b)) / 2 for x, y in zip(sums(a), sums(b))):
            bad.append(f"{SHARES}/{eid}.json: the blocs of the {views[0]} and {views[1]} views hold different votes in "
                       f"a hex")
        votes = meta.get("bloc_votes") or {}
        if set(votes) != set(views) or len(set(votes.values())) != 1:
            bad.append(f"{eid}: the views of the blocs do not hold the same votes ({votes or 'none given'})")
        else:
            held.append(f"{eid} {votes[views[0]]:,}")
        if meta is doc["elections"][-1]:
            first = unpacked([None if v is None else v / 1000 for v in shares[0]], land, n)
            if lens.get("option") != opts[0]["key"] or lens["values"] != first:
                bad.append(f"the {VOTE_ID} lens is not the latest election's first option")
        b = meta.get("base") or {}
        if b.get("kind") == "secciones":
            if b["votes"] + b["left"] != b["municipal"]:
                bad.append(f"{eid}: {b['votes']:,} votes by section and {b['left']:,} by population are not the "
                           f"{b['municipal']:,} of their municipalities")
            if b["off"]:
                bad.append(f"{eid}: the sections of {len(b['off'])} municipalities do not add up to the municipal file "
                           f"({', '.join(b['off'][:5])})")
            out.append(("NOTE", f"{FILE}.json {eid}: by section, {b['sections']:,} sections in {b['municipalities']:,} "
                                f"municipalities, {b['votes']:,} votes; {b['left']:,} spread by population"))
    if held:
        out.append(("NOTE", f"{FILE}.json: the {views[0]} and {views[1]} views of the blocs hold the same votes in "
                            f"{len(held)} elections: " + "; ".join(held)))
    return bad
