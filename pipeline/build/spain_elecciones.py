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

from ..core.hexgrid import HexGrid
from ..core.lang import Num, tr
from .lenses import percentile_domain
from .spain_national import national as national_figure
from .texts_es import month_year

FILE, VOTES_FILE = "elecciones", "elecciones_votos"
PRODUCES = [f"{FILE}.json", f"{VOTES_FILE}.json"]
SOURCES = ["infoelectoral", "ine_alteraciones"]
PARTIES = Path(__file__).resolve().parent.parent / "sources" / "es" / "data" / "partidos.csv"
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


def aggregate(result: dict, made: dict, counties: list[str], weights: list, list_of: dict[str, int]) -> dict:
    """One election on the hexes. `result`: the interim election ({municipalities, candidacies}); `made`: its units;
    `weights`: spread_population's per cell [(county index, people)]; `list_of`: candidacy code → index of the
    election's list. Returns per cell census, voters, blank and votes {list: n}; `unplaced`, the units on no hex;
    `reach`, the cells of each row with more voters than census; and the totals the hexes carry (conservation)."""
    index = {g: k for k, g in enumerate(counties)}
    placed = Counter()
    for parts in weights:
        for k, p in parts:
            placed[k] += p
    unit_of: dict[int, int] = {}
    unit_pop: list[float] = []
    unit_sum: list[dict] = []
    unit_over: list[list[str]] = []
    unplaced = []
    for u in made["units"]:
        ks = [index[c] for c in u["current"] if c in index]
        pop = sum(placed[k] for k in ks)
        rows = {c: result["municipalities"][c] for c in u["codes"]}
        total = {"census": sum(r["census"] for r in rows.values()), "voters": sum(r["voters"] for r in rows.values()),
                 "blank": sum(r["blank"] for r in rows.values()), "votes": Counter()}
        for r in rows.values():
            for cand, n in r["votes"].items():
                total["votes"][list_of[cand]] += n
        if not pop:
            unplaced.append(u)
            continue
        for k in ks:
            unit_of[k] = len(unit_pop)
        unit_pop.append(pop)
        unit_sum.append(total)
        unit_over.append([c for c, r in rows.items() if r["voters"] > r["census"]])
    n = len(weights)
    cells = {"census": [None] * n, "voters": [None] * n, "blank": [None] * n, "votes": [None] * n}
    reach = defaultdict(list)
    for i, parts in enumerate(weights):
        share: dict[int, float] = defaultdict(float)
        for k, p in parts:
            if k in unit_of:
                share[unit_of[k]] += p / unit_pop[unit_of[k]]
        if not share:
            continue
        votes: dict[int, float] = defaultdict(float)
        census = voters = blank = 0.0
        for u, s in share.items():
            t = unit_sum[u]
            census += t["census"] * s
            voters += t["voters"] * s
            blank += t["blank"] * s
            for key, v in t["votes"].items():
                votes[key] += v * s
            for c in unit_over[u]:
                reach[c].append(i)
        cells["census"][i], cells["voters"][i], cells["blank"][i], cells["votes"][i] = census, voters, blank, votes
    return {"cells": cells, "unplaced": unplaced, "reach": dict(reach),
            "totals": {"census": sum(t["census"] for t in unit_sum), "voters": sum(t["voters"] for t in unit_sum),
                       "votes": sum(sum(t["votes"].values()) for t in unit_sum)}}  # of the placed units


def conserved(agg: dict, eid: str) -> None:
    """The hexes hold every census entry, voter and vote of the units placed on the map, or the build fails."""
    cells = agg["cells"]
    got = {"census": sum(v for v in cells["census"] if v), "voters": sum(v for v in cells["voters"] if v),
           "votes": sum(sum(v.values()) for v in cells["votes"] if v)}
    for k, want in agg["totals"].items():
        if abs(got[k] - want) > 1e-6 * max(want, 1):
            raise ValueError(f"elections {eid}: the hexes hold {got[k]:,.1f} of {k}, the units {want:,}")


def measures(cells: dict, heads: list[int]) -> dict:
    """Per cell, from the votes by list folded to their heads (`heads`: each list's head list): winner (the head
    list, TIE_HEAD, or None), turnout (3 dp), fragmentation (2 dp) and top [[list, share of the valid vote in ‰]] of
    the TOP heads, each named by its list with most votes in the cell."""
    n = len(cells["census"])
    winner, turnout, frag, top = [None] * n, [None] * n, [None] * n, [None] * n
    for i in range(n):
        votes = cells["votes"][i]
        if votes is None:
            continue
        census = cells["census"][i]
        turnout[i] = round(cells["voters"][i] / census, 3) if census else None
        by_head: dict[int, float] = defaultdict(float)
        best: dict[int, int] = {}
        for k, v in sorted(votes.items()):
            if v <= 0:
                continue
            h = heads[k]
            by_head[h] += v
            if h not in best or v > votes[best[h]]:
                best[h] = k
        if not by_head:
            continue
        winner[i] = leader(by_head, TIE_HEAD)
        frag[i] = round(effective_parties(by_head.values()), 2)
        valid = sum(by_head.values()) + cells["blank"][i]
        ranked = sorted(by_head.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP]
        top[i] = [[best[h], round(1000 * v / valid)] for h, v in ranked]
    return {"winner": winner, "turnout": turnout, "fragmentation": frag, "top": top}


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


def build_doc(infoelectoral: dict, events: list[dict], counties: list[str], weights: list,
              names: dict[str, str], parties: list[dict] | None = None) -> dict:
    """Every election on the hexes: {categories (party rows that lead some hex), elections: [{id, date, official, file,
    last_modified, lists, national, coverage, note, winner, turnout, fragmentation, top}]} with `winner` indexing the
    categories (then the tie) and `top` the election's `lists`."""
    parties = load_parties() if parties is None else parties
    index = party_index(parties)
    tie = len(parties)
    out, leading = [], defaultdict(set)
    for result in infoelectoral["elections"]:
        result = aliased(result)
        made = units(reported(result), counties, events, result["date"])
        lists, list_of = election_lists(result, index)
        agg = aggregate(result, made, counties, weights, list_of)
        conserved(agg, result["id"])
        got = measures(agg["cells"], [l.get("head", k) for k, l in enumerate(lists)])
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
                    "note": turnout_note(result["date"], nat), **got})
    used = sorted({w for e in out for w in e["winner"] if w is not None and w != tie})
    remap = {k: j for j, k in enumerate(used)}
    remap[tie] = len(used)
    for e in out:
        e["winner"] = [None if w is None else remap[w] for w in e["winner"]]
        for l in e["lists"]:
            l["party"] = remap.get(l["party"])
    return {"categories": [{**parties[k], "leading": sorted(leading[k])} for k in used], "elections": out}


# --- lenses and files ------------------------------------------------------------------------------------------------

ORIGIN = tr(" Origen de los datos: Ministerio del Interior.", " Data source: Ministerio del Interior.")
HEX_NOTE = tr(
    " El Ministerio publica municipios: cada municipio reparte sus votos y su censo entre sus hexágonos como reparte su "
    "población (Padrón del INE, {year}), así que los valores por hexágono son estimaciones. Los municipios que han "
    "cambiado desde la elección (fusiones, absorciones, segregaciones) llevan sus votos a los de hoy (INE, "
    "Alteraciones de los municipios).",
    " The Ministry publishes municipalities: each one shares its votes and census among its hexes as it shares its "
    "population (INE Padrón, {year}), so the values per hex are estimates. Municipalities that have changed since the "
    "election (mergers, absorptions, splits) take their votes to today's (INE, «Alteraciones de los municipios»).")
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
    """The three lenses with the latest election's values (the selector swaps them; the game reads these)."""
    latest, meta = made["elections"][-1], made["doc"]["elections"][-1]
    n, domains = len(made["elections"]), made["domains"]
    # election_date: the election the values are of (the game's turnout clue names its year).
    common = {"group": "government", "source": "infoelectoral", "also_sources": ["ine_alteraciones"],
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
    }]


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


def make(infoelectoral: dict, events: list[dict], world: dict, weights: list, names: dict[str, str],
         parties: list[dict] | None = None) -> dict:
    """{doc: elecciones.json, votes: elecciones_votos.json, categories, elections, domains} for the map's world and
    weights."""
    raw = build_doc(infoelectoral, events, world["counties"], weights, names, parties)
    elections = raw["elections"]
    cats = categories(raw["categories"])
    land = land_cells(world["owner"])
    pooled = {k: [v for e in elections for c in land if (v := e[field][c]) is not None]
              for k, field in (("participacion", "turnout"), ("fragmentacion", "fragmentation"))}
    domains = {k: percentile_domain(v, False) for k, v in pooled.items()}
    meta_keys = ("id", "date", "official", "file", "last_modified", "lists", "national", "coverage", "note")
    doc = {"vintage": elections[-1]["date"], "parties": cats, "domains": domains, "tooltip_lists": TOP,
           "elections": [{**{k: e[k] for k in meta_keys}, "kind": "congreso"} for e in elections]}
    doc["elections"][-1]["top"] = pack_top(elections[-1]["top"], land)
    votes = {"vintage": elections[-1]["date"], "elections": [
        {"id": e["id"], **{f: pack(e[f], land, f"{e['id']} {f}") for f in ("winner", "turnout", "fragmentation")},
         "top": pack_top(e["top"], land)} for e in elections[:-1]]}
    for e in elections:
        over = {i for x in e["coverage"]["over_census"] for i in x["cells"]}
        if any(v is not None and v > 1 and i not in over for i, v in enumerate(e["turnout"])):
            raise ValueError(f"elections {e['id']}: a hex over 100 % turnout that no row with more voters than census "
                             f"reaches")
    return {"doc": doc, "votes": votes, "categories": cats, "elections": elections, "domains": domains}


def missing_codes(elections: list[dict]) -> list[int]:
    """Per election, the codes the elections before and after it both have and it lacks (0 for the first and last):
    the holes of a file, as opposed to municipalities that did not exist then."""
    codes = [set(e["municipalities"]) for e in elections]
    return [0] + [len((codes[k - 1] & codes[k + 1]) - codes[k]) for k in range(1, len(codes) - 1)] + [0]


def lenses(world: dict, weights: list, year: int, names: dict[str, str]) -> tuple[list[dict], dict, dict]:
    """The three lenses, elecciones.json and elecciones_votos.json (spain.py writes them)."""
    from ..core.store import load_interim

    data = load_interim("infoelectoral")
    made = make(data, load_interim("ine_alteraciones")["events"], world, weights, names)
    for e, holes in zip(made["doc"]["elections"], missing_codes(data["elections"])):
        c = e["coverage"]
        print(f"    {e['id']}: {c['municipalities']} municipalities in {c['units']} units, {len(c['merged'])} merged, "
              f"{len(c['left_out'])} codes left out ({sum(x['census'] for x in c['left_out']):,} on the census), "
              f"{len(c['no_result'])} without a result; {holes} codes of the elections before and after missing")
    return lens_set(made, year), made["doc"], made["votes"]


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
    lens_by = {l["id"]: l for l in json.loads((web_dir / "lenses.json").read_text())["lenses"]}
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
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}.json: {len(doc['elections'])} elections {doc['elections'][0]['id']}…"
                           f"{doc['elections'][-1]['id']}, {ncat} categories, the latest in the lenses")]
