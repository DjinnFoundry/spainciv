"""Spain's general elections on the hexes (DECISIONS E121–E124): the lenses `elecciones` (the list with most votes),
`participacion` (turnout) and `fragmentacion` (effective number of parties), one Congreso election at a time, and
elecciones.json / elecciones_votos.json for the election selector (web/js/ext/elecciones).

* **Units** (`units`, E121). The Ministry publishes one row per municipality as it was at the election. Each row goes
  to today's municipality with its code, or along the chain of municipalities it was absorbed or merged into
  (ine_alteraciones). Each of today's municipalities missing from the election joins the municipality it split from
  (or the ones it merged from) when that change may be after the election, or the one it had been absorbed into
  before leaving it again; a municipality that existed then and is missing from the file has no result. Units that share one of today's municipalities are merged (union-find), and
  their votes and census add up. Boundary transfers between municipalities that still exist are ignored. What stays
  unresolved is counted and listed: votes of codes that reach no municipality of today (`left_out`) and today's
  municipalities without a unit (`no_result`).
* **Hexes** (`aggregate`). votes_hex(list) = Σ_units votes_u(list) × share_u(hex), share_u(hex) = Σ_{m∈u} w(m, hex) ÷
  Σ_{m∈u} w(m), with w the Padrón weights of lenses.spread_population (the weights of every municipal lens); census,
  voters and blank votes the same way. These are estimates per hex: the Ministry publishes municipalities.
* **Measures**. The most voted list is the argmax of the summed votes (an exact tie is its own category, `empate`);
  turnout = Σ voters ÷ Σ census at the count, residents in Spain (CER); fragmentation = 1 ÷ Σ pᵢ² over the lists'
  votes (Laakso & Taagepera 1979). Lists count with the candidacy the Ministry accumulates them with nationally.
* **Parties** (E122). A list's category is its row of pipeline/sources/es/data/partidos.csv, found by its siglas as
  the Ministry writes them; a row only joins typographic variants of one name. A list that leads a hex in some
  election and has no row fails the build. The colours are a convention of this map (Wikipedia's party colour
  table, cited per row).
* **Fixed domain** across elections: the 2nd–98th percentile of every election's hex values pooled, so a colour reads
  the same in every year.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from ..core.lang import Num, tr
from .lenses import percentile_domain

FILE, VOTES_FILE = "elecciones", "elecciones_votos"
PRODUCES = [f"{FILE}.json", f"{VOTES_FILE}.json"]
SOURCES = ["infoelectoral", "ine_alteraciones"]
PARTIES = Path(__file__).resolve().parent.parent / "sources" / "es" / "data" / "partidos.csv"
TIE = "empate"
TIE_COLOR = "#8a8a8a"
TIE_TOL = 1e-9  # relative: two summed vote counts this close are a tie (they are equal products of the same shares)
TOP = 3  # lists in a hex's tooltip
NATIONAL_TOP = 5  # lists in the panel's national line
LEFT_OUT_MAX = 0.005  # share of an election's census its unresolved codes may hold before check fails
TURNOUT_RAMP = ["#1d1a2f", "#36315e", "#4f5f8f", "#5f93a8", "#86c3ae", "#d5ecb4"]
FRAGMENT_RAMP = ["#1f1830", "#47295c", "#7a3c78", "#b05a74", "#de8c6c", "#f6cf8c"]
SEP = ";"


# --- parties --------------------------------------------------------------------------------------------------------

def load_parties(path: Path = PARTIES) -> list[dict]:
    """partidos.csv: [{clave, siglas: [spellings], color, fuente}], in file order (the legend's order)."""
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]
    out, seen = [], {}
    for r in rows:
        spellings = [s.strip() for s in r["siglas"].split(SEP) if s.strip()]
        if not r["clave"] or not spellings or not r["color"].startswith("#") or not r["fuente"]:
            raise ValueError(f"partidos.csv: incomplete row {r}")
        for s in spellings:
            if s in seen:
                raise ValueError(f"partidos.csv: {s!r} in both {seen[s]} and {r['clave']}")
            seen[s] = r["clave"]
        out.append({"clave": r["clave"], "siglas": spellings, "color": r["color"], "fuente": r["fuente"]})
    if len({r["clave"] for r in out}) != len(out):
        raise ValueError("partidos.csv: duplicate clave")
    return out


def siglas_index(parties: list[dict]) -> dict[str, int]:
    return {s: k for k, p in enumerate(parties) for s in p["siglas"]}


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
    else the census that recorded it (a change "between 1970 and 1981" may be after a 1979 election)."""
    if event.get("effective"):
        return event["effective"] < day
    return event["between_censuses"][1] < int(day[:4])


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


def aggregate(result: dict, made: dict, counties: list[str], weights: list, key_of: dict[str, int], tie: int) -> dict:
    """One election on the hexes. `result`: the interim election ({municipalities, candidacies}); `made`: its units;
    `weights`: spread_population's per cell [(county index, people)]; `key_of`: head code → index of the election's
    list (its `lists`). Returns per cell winner (a party category or tie, keyed by `party_of`), turnout, fragmentation
    and top [[list, share of valid votes]], plus the totals the hexes carry (conservation)."""
    index = {g: k for k, g in enumerate(counties)}
    placed = Counter()
    for parts in weights:
        for k, p in parts:
            placed[k] += p
    unit_of: dict[int, int] = {}
    unit_pop: list[float] = []
    unit_sum: list[dict] = []
    unplaced = []
    for u in made["units"]:
        ks = [index[c] for c in u["current"] if c in index]
        pop = sum(placed[k] for k in ks)
        rows = [result["municipalities"][c] for c in u["codes"]]
        total = {"census": sum(r["census"] for r in rows), "voters": sum(r["voters"] for r in rows),
                 "blank": sum(r["blank"] for r in rows), "votes": Counter()}
        for r in rows:
            for head, n in r["votes"].items():
                total["votes"][key_of[head]] += n
        if not pop:
            unplaced.append(u)
            continue
        for k in ks:
            unit_of[k] = len(unit_pop)
        unit_pop.append(pop)
        unit_sum.append(total)
    n = len(weights)
    cells = {"census": [None] * n, "voters": [None] * n, "blank": [None] * n, "votes": [None] * n}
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
        cells["census"][i], cells["voters"][i], cells["blank"][i], cells["votes"][i] = census, voters, blank, votes
    return {"cells": cells, "unplaced": unplaced,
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


def measures(cells: dict, party_of: list[int | None], tie: int) -> dict:
    """Per cell: winner (party category, `tie`, or None), turnout (3 dp), fragmentation (2 dp), top [[list, share]]."""
    n = len(cells["census"])
    winner, turnout, frag, top = [None] * n, [None] * n, [None] * n, [None] * n
    for i in range(n):
        votes = cells["votes"][i]
        if votes is None:
            continue
        census = cells["census"][i]
        turnout[i] = round(cells["voters"][i] / census, 3) if census else None
        lists = {k: v for k, v in votes.items() if v > 0}
        if not lists:
            continue
        lead = leader(lists, -1)
        winner[i] = tie if lead == -1 else party_of[lead]
        e = effective_parties(lists.values())
        frag[i] = round(e, 2)
        valid = sum(lists.values()) + cells["blank"][i]
        ranked = sorted(lists.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP]
        top[i] = [[k, round(v / valid, 3)] for k, v in ranked]
    return {"winner": winner, "turnout": turnout, "fragmentation": frag, "top": top}


# --- the elections ----------------------------------------------------------------------------------------------------

def election_lists(result: dict, leaders: set[str], parties: list[dict], index: dict[str, int]) -> tuple[list, dict]:
    """The election's lists (one per national head with votes): [{siglas, name, party: category index | None}], most
    voted nationally first, and head → list index. A head among `leaders` (it leads a hex) must have a party row."""
    cand = result["candidacies"]
    nat = dict((h, v) for h, v in result["national_top"])
    muni = Counter()
    for m in result["municipalities"].values():
        muni.update(m["votes"])
    heads = sorted(set(nat) | set(muni), key=lambda h: (-nat.get(h, 0), -muni[h], h))
    missing = sorted({cand[h]["siglas"] for h in leaders if cand[h]["siglas"] not in index})
    if missing:
        raise ValueError(f"partidos.csv has no row for {', '.join(repr(s) for s in missing)} ({result['id']}), which "
                         "lead some hex: add them (DECISIONS E122)")
    lists = [{"siglas": cand[h]["siglas"], "name": cand[h]["name"], "party": index.get(cand[h]["siglas"])} for h in heads]
    return lists, {h: k for k, h in enumerate(heads)}


def reported(result: dict) -> set[str]:
    """The election's municipalities with data: a row with no census and no voters (ten Burgos rows of 1979) is a
    hole in the file, so today's municipality has no result rather than a result of nothing."""
    return {c for c, m in result["municipalities"].items() if m["census"] or m["voters"]}


def coverage(result: dict, made: dict, aggregated: dict, names: dict[str, str]) -> dict:
    """What the election's file covers on today's map: its municipalities and units, the units of more than one code
    (with names: today's, else the file's), the codes left out with their census, and today's municipalities without
    a result."""
    left = made["left_out"] + [c for u in aggregated["unplaced"] for c in u["codes"]]
    rows = result["municipalities"]
    name = lambda c: names.get(c) or rows[c]["name"]
    return {"municipalities": len(rows), "units": len(made["units"]) - len(aggregated["unplaced"]),
            "merged": [{**m, "name": name(m["into"]), "names": [name(c) for c in m["codes"]]} for m in made["merged"]],
            "left_out": [{"code": c, "name": rows[c]["name"], "census": rows[c]["census"]} for c in sorted(left)],
            "no_result": [{"code": c, "name": names.get(c, c)} for c in made["no_result"]],
            "mismatch": result.get("mismatch") or {"municipalities": 0, "votes": 0},
            # Rows with more voters than census, as the file has them (1977: Purullena, 2,012 voters on a census of
            # 1,331): kept, never trimmed, so a hex can show a turnout over 100 %.
            "over_census": [{"code": c, "name": m["name"], "census": m["census"], "voters": m["voters"]}
                            for c, m in sorted(rows.items()) if m["voters"] > m["census"]]}


def national(result: dict, lists_of: dict[str, int]) -> dict:
    """The panel's national line: CER totals (the municipal rows), totals with residents abroad (file 07's national
    row) and the NATIONAL_TOP lists of file 08 with their share of valid votes (lists + blank)."""
    rows = result["municipalities"].values()
    census_cer, voters_cer = sum(r["census"] for r in rows), sum(r["voters"] for r in rows)
    nat = result["national"]
    return {"census_cer": census_cer, "voters_cer": voters_cer, "turnout_cer": round(voters_cer / census_cer, 4),
            "census": nat["census"], "voters": nat["voters"], "turnout": round(nat["voters"] / nat["census"], 4),
            "top": [{"list": lists_of[h], "votes": v, "share": round(v / nat["valid"], 4)}
                    for h, v in result["national_top"][:NATIONAL_TOP]]}


def month_label(iso: str) -> dict:
    from .texts_es import MONTHS, _EN_MONTHS

    y, m = int(iso[:4]), int(iso[5:7])
    return tr(f"{MONTHS[m - 1]} de {y}", f"{_EN_MONTHS[m - 1]} {y}")


def build_doc(infoelectoral: dict, events: list[dict], counties: list[str], weights: list,
              names: dict[str, str], parties: list[dict] | None = None) -> dict:
    """Every election on the hexes: {vintage, parties (categories), elections: [{id, date, official, file,
    last_modified, lists, national, coverage, winner, turnout, fragmentation, top}]} with `winner` indexing the
    categories (parties + empate) and `top` the election's `lists`."""
    parties = load_parties() if parties is None else parties
    index = siglas_index(parties)
    tie = len(parties)
    out = []
    for result in infoelectoral["elections"]:
        made = units(reported(result), counties, events, result["date"])
        # First pass by head code, to learn which lists lead a hex; then the party rows they need.
        heads = sorted({h for m in result["municipalities"].values() for h in m["votes"]})
        raw_key = {h: k for k, h in enumerate(heads)}
        first = aggregate(result, made, counties, weights, raw_key, tie)
        leaders = set()
        for votes in first["cells"]["votes"]:
            if votes:
                lead = leader({k: v for k, v in votes.items() if v > 0}, -1)
                if lead is not None and lead >= 0:
                    leaders.add(heads[lead])
                elif lead == -1:
                    best = max(votes.values())
                    leaders |= {heads[k] for k, v in votes.items() if v >= best * (1 - TIE_TOL)}
        lists, lists_of = election_lists(result, leaders, parties, index)
        agg = aggregate(result, made, counties, weights, lists_of, tie)
        conserved(agg, result["id"])
        got = measures(agg["cells"], [l["party"] for l in lists], tie)
        out.append({"id": result["id"], "date": result["date"], "official": result["official"],
                    "file": result["file"], "last_modified": result["last_modified"], "lists": lists,
                    "national": national(result, lists_of), "coverage": coverage(result, made, agg, names),
                    **got})
    used = sorted({w for e in out for w in e["winner"] if w is not None and w != tie})
    remap = {k: j for j, k in enumerate(used)}
    remap[tie] = len(used)
    for e in out:
        e["winner"] = [None if w is None else remap[w] for w in e["winner"]]
        for l in e["lists"]:
            l["party"] = remap.get(l["party"])
    cats = [parties[k] for k in used]
    return {"categories": cats, "elections": out}


def party_name(siglas_list: list[str], elections: list[dict], key: str) -> str:
    """The full name of a party category: the latest election's name of a list with one of its spellings."""
    for e in reversed(elections):
        for l in e["lists"]:
            if l["siglas"] in siglas_list:
                return l["name"]
    return key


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
        "scale_text": FIXED.format(n=n), "national": meta["national"]["turnout_cer"],
        "note": tr("Sin los residentes en el extranjero (CERA): el Ministerio no reparte su voto por municipios. Con "
                   "ellos, la participación de España en {month} fue del {pct} %.",
                   "Without the residents abroad (CERA): the Ministry does not split their vote by municipality. With "
                   "them, Spain's turnout in {month} was {pct}%.").format(
                       month=month_label(latest["date"]), pct=Num(100 * meta["national"]["turnout"], 1)),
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
        "national": meta["national"]["fragmentation"],
        "description": tr(
            "Número efectivo de partidos de Laakso y Taagepera: 1 ÷ Σ pᵢ², con pᵢ la parte de los votos a candidaturas "
            "de cada lista en el hexágono (Comparative Political Studies 12(1), 1979, doi:10.1177/001041407901200101). "
            "Dos listas al 50 % dan 2,0; una sola, 1,0.",
            "Laakso and Taagepera's effective number of parties: 1 ÷ Σ pᵢ², with pᵢ each list's share of the votes for "
            "lists in the hex (Comparative Political Studies 12(1), 1979, doi:10.1177/001041407901200101). Two lists at "
            "50% give 2.0; a single one, 1.0.") + HEX_NOTE.format(year=str(year)) + FIXED_NOTE.format(n=n) + ORIGIN,
        "values": latest["fragmentation"],
    }]


def categories(parties: list[dict], used: list[dict], elections: list[dict]) -> list[dict]:
    """The `elecciones` categories: each party that leads some hex (siglas as the Ministry writes them, its latest full
    name), in partidos.csv's order, then the tie."""
    out = [{"id": p["clave"], "name": p["siglas"][0], "color": p["color"],
            "description": party_name(p["siglas"], elections, p["clave"])} for p in used]
    return out + [{"id": TIE, "name": tr("Empate", "Tie"), "color": TIE_COLOR,
                   "description": tr("Dos candidaturas con los mismos votos", "Two lists with the same votes")}]


def land_values(values: list, owner: list[int]) -> list:
    return [v for c, v in enumerate(values) if owner[c] >= 0 and v is not None]


def make(infoelectoral: dict, events: list[dict], world: dict, weights: list, names: dict[str, str],
         parties: list[dict] | None = None) -> dict:
    """{doc: elecciones.json, votes: elecciones_votos.json, lenses} for the map's world and weights."""
    parties = load_parties() if parties is None else parties
    raw = build_doc(infoelectoral, events, world["counties"], weights, names, parties)
    elections = raw["elections"]
    index = siglas_index(parties)
    used = [parties[index[c["siglas"][0]]] for c in raw["categories"]]
    cats = categories(parties, used, elections)
    owner = world["owner"]
    for e in elections:
        e["national"]["fragmentation"] = round(effective_parties(national_votes(infoelectoral, e["id"])), 2)
    pooled = {k: [v for e in elections for v in land_values(e[field], owner)]
              for k, field in (("participacion", "turnout"), ("fragmentacion", "fragmentation"))}
    domains = {k: percentile_domain(v, False) for k, v in pooled.items()}
    meta_keys = ("id", "date", "official", "file", "last_modified", "lists", "national", "coverage")
    doc = {"vintage": elections[-1]["date"], "parties": cats, "domains": domains,
           "elections": [{**{k: e[k] for k in meta_keys}, "kind": "congreso"} for e in elections]}
    votes = {"vintage": elections[-1]["date"],
             "elections": [{k: e[k] for k in ("id", "winner", "turnout", "fragmentation", "top")} for e in elections]}
    return {"doc": doc, "votes": votes, "categories": cats, "elections": elections, "domains": domains}


def national_votes(infoelectoral: dict, eid: str) -> list[int]:
    """The national votes of every list (file 08), for Spain's fragmentation."""
    return [v for _, v in next(x for x in infoelectoral["elections"] if x["id"] == eid)["national_top"]]


def lenses(world: dict, weights: list, year: int, names: dict[str, str]) -> tuple[list[dict], dict, dict]:
    """The three lenses, elecciones.json and elecciones_votos.json (spain.py writes them)."""
    from ..core.store import load_interim

    made = make(load_interim("infoelectoral"), load_interim("ine_alteraciones")["events"], world, weights, names)
    for e in made["doc"]["elections"]:
        c = e["coverage"]
        print(f"    {e['id']}: {c['municipalities']} municipalities in {c['units']} units, {len(c['merged'])} merged, "
              f"{len(c['left_out'])} codes left out ({sum(x['census'] for x in c['left_out']):,} on the census), "
              f"{len(c['no_result'])} without a result")
    return lens_set(made, year), made["doc"], made["votes"]


# --- check -------------------------------------------------------------------------------------------------------------

def check(web_dir) -> list[tuple[str, str]]:
    """elecciones.json and elecciones_votos.json against lenses.json: the latest election's hexes are the lenses' values,
    every per-cell array has the map's length and valid values, the categories are the lens's, an election leaves out
    at most LEFT_OUT_MAX of its census (NOTE listing what it leaves out), a hex has a turnout over 100 % only where the
    file has a municipality with more voters than census (NOTE listing them), and an official file's municipal voters
    never exceed its national row (non-official files: NOTE). Nothing to check on a map without the files."""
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
    out, bad = [], []
    if any(i not in lens_by for i in ("elecciones", "participacion", "fragmentacion")):
        return [("FAIL", f"{FILE}.json: lenses.json lacks one of elecciones, participacion, fragmentacion")]
    lens = lens_by["elecciones"]
    if [c["id"] for c in lens["categories"]] != [c["id"] for c in doc["parties"]]:
        bad.append("parties are not the categories of the elecciones lens")
    if [e["id"] for e in doc["elections"]] != [e["id"] for e in votes["elections"]]:
        bad.append(f"{VOTES_FILE}.json has other elections")
    n, ncat = len(lens["values"]), len(lens["categories"])
    last = votes["elections"][-1]
    for lid, field in (("elecciones", "winner"), ("participacion", "turnout"), ("fragmentacion", "fragmentation")):
        if lens_by[lid]["values"] != last[field]:
            bad.append(f"lens {lid} is not the latest election's {field}")
    for meta, e in zip(doc["elections"], votes["elections"]):
        eid = e["id"]
        if any(len(e[k]) != n for k in ("winner", "turnout", "fragmentation", "top")):
            bad.append(f"{eid}: a per-cell array is not {n} long")
            continue
        if any(w is not None and not (isinstance(w, int) and 0 <= w < ncat) for w in e["winner"]):
            bad.append(f"{eid}: a winner outside the categories")
        over = sum(v is not None and v > 1 for v in e["turnout"])
        if any(v is not None and v <= 0 for v in e["turnout"]):
            bad.append(f"{eid}: a turnout of 0 or less")
        if over and not meta["coverage"]["over_census"]:
            bad.append(f"{eid}: {over} hexes with a turnout over 100 % and no municipality with more voters than census")
        elif meta["coverage"]["over_census"]:
            oc = meta["coverage"]["over_census"]
            out.append(("NOTE", f"{FILE}.json {eid}: {len(oc)} municipalities with more voters than census in the file "
                                f"({', '.join(x['name'] for x in oc[:5])}{' …' if len(oc) > 5 else ''}); {over} hexes "
                                f"over 100 %"))
        if any(v is not None and v < 1 for v in e["fragmentation"]):
            bad.append(f"{eid}: a fragmentation under 1")
        nl = len(meta["lists"])
        if any(t and any(not 0 <= k < nl for k, _ in t) for t in e["top"]):
            bad.append(f"{eid}: a tooltip list outside the election's lists")
        cov, nat = meta["coverage"], meta["national"]
        left = sum(x["census"] for x in cov["left_out"])
        if left > LEFT_OUT_MAX * nat["census_cer"]:
            bad.append(f"{eid}: {left:,} on the census left out, over {LEFT_OUT_MAX:.1%}")
        if cov["left_out"] or cov["no_result"]:
            out.append(("NOTE", f"{FILE}.json {eid}: left out {', '.join(x['name'] for x in cov['left_out'][:8]) or 'none'}"
                                f"{' …' if len(cov['left_out']) > 8 else ''} ({len(cov['left_out'])} codes, {left:,} on "
                                f"the census); {len(cov['no_result'])} municipalities of today without a result"))
        if nat["voters_cer"] > nat["voters"]:
            msg = (f"{FILE}.json {eid}: the municipal rows have {nat['voters_cer']:,} voters, the national row (with "
                   f"residents abroad) {nat['voters']:,}")
            if meta["official"]:
                bad.append(msg)
            else:
                out.append(("NOTE", msg + " (not official data)"))
        if cov["mismatch"]["municipalities"]:
            out.append(("NOTE", f"{FILE}.json {eid}: in {cov['mismatch']['municipalities']} municipalities the lists' "
                                f"votes of file 06 differ from file 05's, {cov['mismatch']['votes']:,} votes in all"))
    if bad:
        return out + [("FAIL", f"{FILE}.json: " + "; ".join(bad))]
    return out + [("PASS", f"{FILE}.json: {len(doc['elections'])} elections {doc['elections'][0]['id']}…"
                           f"{doc['elections'][-1]['id']}, {ncat} categories, the latest = the lenses' values")]
