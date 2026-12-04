"""Expeditions (expediciones.json): one finding from the data per click, dealt in a fixed order that is the same for
every visitor (DECISIONS E309-E363, A106, A107).

A card is a place and the files that say what is there; the browser writes the sentence from the files it already has
(lens names and units, wonders.json, novedades.json, states.json), so this file holds no prose.

* **Lens cards** (E310, E363): the highest or lowest value of a lens in Spain or in one autonomous community, for the
  lenses of `LENS_CARDS` only (each with a Spain figure, `national`). A `good` lens gives only its max, a `bad` one
  only its min. Each lens is read at its own level:
  - a lens made from units (municipalities, provinces, communities, agricultural comarcas) ranks those units by the
    figure their source gives them (spain_lens_units, interim `_lens_units`), never a hex, which mixes its units: the
    card names the units and quotes their figure. A municipality counts only with `FLOOR` Padrón residents or more,
    a convention the card states; a unit counts in a community's scope when it lies in that community.
  - a lens measured on the hexes themselves (`HEX`: land cover, wind, sun, density, planning classes) ranks hexes:
    the card names the hexes by the municipality holding most of each and quotes the hex's value. A hex lens whose
    source leaves provinces out (its `outside`) gives no card in a scope that holds one of them.
  The units (or hexes) that tie at the extreme name the place: up to `MAX_PLACES` of them, or, for hexes, one to
  `MAX_PLACES` whole provinces; anything wider is a tie and gives no card.
* **Wonder cards** (E311): every wonder of wonders.json.
* **Novedad cards** (E311): every novedades.json item with a mark on the map (its headline's or a line's).
* **The deal** (E312): each pile in the order of sha256(SEED:id), so a new card never moves the others; `PATTERN`
  takes from the piles in turn, never two cards running in the same province, until every card has come up and the
  last card's province differs from the first's (the deal wraps round). Nothing is random.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Callable

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_web, read_web, write_web
from . import spain_lens_units

FILE = "expediciones"
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 2
SEED = "expediciones-1"
FLOOR = 1000  # Padrón residents a municipality needs to enter the pool of a rate: a convention the card states
FLOOR_SOURCE = "ine_padron"
MIN_REGION_HEXES = 20  # land hexes a community needs for cards of its own (Ceuta and Melilla have one each)
MAX_PLACES = 3  # units, or hexes' municipalities, or whole provinces, a tie may name
KINDS = ["lens", "wonder", "novedad"]
# One round of the deal: 8 lens, 5 wonder and 1 novedad cards.
PATTERN = ["lens", "wonder", "lens", "lens", "wonder", "lens", "novedad", "lens", "wonder", "lens", "lens", "wonder",
           "lens", "wonder"]
HEX = "hex"
LEVELS = (HEX, *spain_lens_units.LEVELS)
# lens id → (its lazy file, the ends it gives, its level): a lens an extension adds from its own file, whose `lens`
# block holds what lenses.json would (id, values, national, higher_is, source). Its cards follow LENS_CARDS' rules.
LAZY_LENS_CARDS: dict[str, tuple[str, tuple[str, ...], str]] = {
    "vias_pecuarias": ("canadas.json", ("max",), HEX),
}
REQUIRES = ["lenses.json", "world.json", "states.json", "wonders.json", "novedades.json", spain_lens_units.INTERIM,
            *sorted({f for f, _, _ in LAZY_LENS_CARDS.values()})]
# lens id → (the ends it gives, the level it is ranked at). "both" only where neither end is a judgement. Lenses left
# out on purpose (tests/test_expediciones.py lists them): crime, origin, faith, parties, the worst end of public debt,
# lenses an extension rewrites at runtime, centenarians, a rate drawn towards Spain's with no figure of a unit, and the
# hunting lenses (caza_*), whose sheet leaves provinces blank in most scopes, so no end can be called the highest.
LENS_CARDS: dict[str, tuple[tuple[str, ...], str]] = {
    "density": (("max",), HEX), "income": (("max",), "municipality"), "poverty": (("min",), "municipality"),
    "age": (("min",), "municipality"), "bachelors": (("max",), "municipality"),
    "homeownership": (("max", "min"), "municipality"), "home": (("max",), "province"),
    "tourist_homes": (("max",), "municipality"), "bars": (("max",), "municipality"), "forest": (("max",), HEX),
    "farmland": (("max",), HEX), "developed": (("max",), HEX), "broadband": (("max",), "municipality"),
    "commuters": (("max",), "municipality"), "surgery_wait": (("min",), "community"),
    "specialist_wait": (("min",), "community"), "life_expectancy": (("max",), "province"),
    "life_expectancy_65": (("max",), "province"), "municipal_spending": (("max",), "municipality"),
    "municipal_taxes": (("max",), "municipality"), "wind_speed": (("max",), HEX), "solar_ghi": (("max",), HEX),
    "irrigable": (("max",), "comarca"), "livestock": (("max",), "comarca"), "wage_share": (("max",), "municipality"),
    "suelo_urbano": (("max",), HEX), "suelo_urbanizable": (("max",), HEX),
    "despensa": (("max", "min"), "community"),  # the default food, spain_despensa.DEFAULT
    "escuela_infantil": (("max",), "community"),
    "turistas": (("max",), "municipality"),  # tourist trips per resident (spain_turistas)
    "casas_semanas": (("max",), "municipality"),
    **{lens_id: (ends, level) for lens_id, (_, ends, level) in LAZY_LENS_CARDS.items()},
}
YEAR = re.compile(r"\b\d{4}\b")


@dataclass
class Inputs:
    """What the cards are made from: the web data files of the Spain build and the units' figures (spain_lens_units;
    None when the interim is missing, and then the unit cards cannot be made or checked)."""
    lenses: list[dict]
    world: dict
    states: list[dict]
    wonders: dict
    novedades: list[dict]
    units: dict | None = None
    grid: HexGrid = field(init=False)
    owner: list[int] = field(init=False)
    land_of: dict[int, set[int]] = field(init=False)
    state_of: dict[str, int] = field(init=False)
    county_of: dict[str, int] = field(init=False)

    def __post_init__(self):
        self.grid = HexGrid(**self.world["grid"])
        self.owner = self.world["owner"]
        self.land_of = {}
        for c, o in enumerate(self.owner):
            if o >= 0:
                self.land_of.setdefault(o, set()).add(c)
        self.state_of = {s["fips"]: k for k, s in enumerate(self.world["states"])}
        self.county_of = {m["geoid"]: k for k, m in enumerate(self.world["counties"])}

    def community(self, state: int) -> str:
        return self.states[state]["community"]["code"]

    def centre(self, cell: int) -> tuple[float, float]:
        return self.grid.center(*self.grid.col_row(cell))

    def provinces(self, community: str) -> list[int]:
        return [k for k in range(len(self.states)) if self.community(k) == community and k in self.land_of]


def lazy_lenses(read: Callable[[str], object]) -> list[dict]:
    """The `lens` blocks of LAZY_LENS_CARDS' files."""
    return [read(file)["lens"] for file in sorted({f for f, _, _ in LAZY_LENS_CARDS.values()})]


def inputs_from(read: Callable[[str], object], units: dict | None) -> Inputs:
    return Inputs(lenses=read("lenses.json")["lenses"] + lazy_lenses(read), world=read("world.json"), states=read("states.json"),
                  wonders=read("wonders.json"), novedades=read("novedades.json")["items"], units=units)


def interim_units() -> dict | None:
    try:
        return load_interim(spain_lens_units.INTERIM)
    except FileNotFoundError:
        return None


def representative(ctx: Inputs, cells) -> int:
    """The hex nearest the mean of `cells`' centres, the lowest index on a tie."""
    cells = sorted(cells)
    pts = [ctx.centre(c) for c in cells]
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return min(cells, key=lambda c: (round(math.dist(ctx.centre(c), (mx, my)), 9), c))


def province_of(ctx: Inputs, card: dict) -> int:
    return ctx.owner[card["cell"]]


# --- lens cards ---------------------------------------------------------------------------------------------------

def scopes(ctx: Inputs) -> tuple[list[tuple[str, set[int]]], list[str]]:
    """[(scope, land hexes)]: Spain ("es"), then each community with MIN_REGION_HEXES land hexes or more, by code; and
    the codes of those with fewer."""
    land = {c for cells in ctx.land_of.values() for c in cells}
    by_code: dict[str, set[int]] = {}
    for state, cells in ctx.land_of.items():
        by_code.setdefault(ctx.community(state), set()).update(cells)
    out = [("es", land)]
    small = []
    for code in sorted(by_code):
        (out.append((code, by_code[code])) if len(by_code[code]) >= MIN_REGION_HEXES else small.append(code))
    return out, small


def hex_place(ctx: Inputs, tied: set[int]) -> dict | None:
    """What a tie of hexes names: {"cells"} for MAX_PLACES municipalities or fewer, {"states"} for one to MAX_PLACES
    whole provinces, else None."""
    county = ctx.world["county"]
    if -1 not in {county[c] for c in tied} and len({county[c] for c in tied}) <= MAX_PLACES:
        return {"cells": sorted(tied)}
    provs = {ctx.owner[c] for c in tied}
    if len(provs) <= MAX_PLACES and all(ctx.land_of[p] <= tied for p in provs):
        return {"states": sorted(provs)}
    return None


def unit_community(ctx: Inputs, level: str, code: str) -> str | None:
    """The community a unit lies in (a municipality's and a comarca's code start with their province's)."""
    if level == "community":
        return code
    state = ctx.state_of.get(code[:2])
    return None if state is None else ctx.community(state)


def unit_place(ctx: Inputs, level: str, unit: dict, code: str) -> dict:
    """Where a unit is on the map: {"cells"} (a municipality, a comarca) or {"states"} (a province, a community)."""
    if level == "municipality":
        return {"cells": ctx.units["cells"].get(code, [])}
    if level == "comarca":
        return {"cells": unit.get("cells", {}).get(code, [])}
    if level == "province":
        return {"states": [ctx.state_of[code]] if ctx.state_of.get(code) in ctx.land_of else []}
    return {"states": ctx.provinces(code)}


def unit_pool(ctx: Inputs, lens_id: str, scope: str) -> dict[str, float]:
    """code → figure of the units of a lens that count in `scope`: on the map, in the scope, and for a municipality
    with FLOOR Padrón residents or more."""
    level = LENS_CARDS[lens_id][1]
    unit = (ctx.units or {}).get("lenses", {}).get(lens_id)
    if not unit or unit.get("level") != level:
        return {}
    residents = ctx.units["residents"]
    out = {}
    for code, v in unit["values"].items():
        where = unit_place(ctx, level, unit, code)
        if not (where.get("cells") or where.get("states")):
            continue
        if scope != "es" and unit_community(ctx, level, code) != scope:
            continue
        if level == "municipality" and (residents.get(code) or 0) < FLOOR:
            continue
        out[code] = v
    return out


def partial(ctx: Inputs, lens: dict, land: set[int]) -> bool:
    """Whether a lens leaves out a province of `land` (its `outside`, province codes: a source that does not cover
    it): «more than any other hex» would then claim land the source says nothing of."""
    out = {ctx.state_of[code] for code in lens.get("outside", ()) if code in ctx.state_of}
    return any(ctx.owner[c] in out for c in land)


def hex_pool(ctx: Inputs, lens: dict, land: set[int]) -> dict[int, float]:
    values = lens["values"]
    return {c: values[c] for c in land if values[c] is not None}


def extreme(pool: dict, end: str) -> tuple[float | None, set]:
    if not pool:
        return None, set()
    best = (max if end == "max" else min)(pool.values())
    return best, {k for k, v in pool.items() if v == best}


def unit_card_place(ctx: Inputs, lens_id: str, tied: set[str]) -> dict:
    """The units a card names ({"units": codes, "names"?: a comarca's}) and where it flies ({"cells"} or
    {"states"})."""
    level = LENS_CARDS[lens_id][1]
    unit = ctx.units["lenses"][lens_id]
    codes = sorted(tied)
    cells, states = set(), set()
    for code in codes:
        where = unit_place(ctx, level, unit, code)
        cells |= set(where.get("cells", []))
        states |= set(where.get("states", []))
    out = {"units": codes, **({"cells": sorted(cells)} if cells else {"states": sorted(states)})}
    if level == "comarca":
        out["names"] = [unit["names"][c] for c in codes]
    return out


def lens_cards(ctx: Inputs) -> tuple[list[dict], Counter]:
    """The lens cards and a count of what was skipped, by reason."""
    by_id = {l["id"]: l for l in ctx.lenses}
    scope_list, small = scopes(ctx)
    cards, skipped, spain = [], Counter(), {}
    for lens_id, (ends, level) in LENS_CARDS.items():
        lens = by_id.get(lens_id)
        if lens is None or lens.get("national") is None:
            skipped["no lens or no Spain figure"] += len(ends) * (len(scope_list) + len(small))
            continue
        skipped["small region"] += len(ends) * len(small)
        for scope, land in scope_list:
            if level == HEX and partial(ctx, lens, land):
                skipped["partial coverage"] += len(ends)
                continue
            pool = hex_pool(ctx, lens, land) if level == HEX else unit_pool(ctx, lens_id, scope)
            for end in ends:
                if not pool:
                    skipped["empty pool"] += 1
                    continue
                best, tied = extreme(pool, end)
                if tied == set(pool):
                    skipped["whole pool"] += 1
                    continue
                if level == HEX:
                    where = hex_place(ctx, tied)
                elif len(tied) <= MAX_PLACES:
                    where = unit_card_place(ctx, lens_id, tied)
                else:
                    where = None
                if where is None:
                    skipped["tie"] += 1
                    continue
                if scope != "es" and spain.get((lens_id, end)) == where:
                    skipped["same as Spain"] += 1
                    continue
                if scope == "es":
                    spain[(lens_id, end)] = where
                cells = where.get("cells") or sorted(c for s in where["states"] for c in ctx.land_of[s])
                cards.append({"id": f"{lens_id}.{end}.{scope}", "lens": lens_id, "ext": end, "scope": scope,
                              "level": level, "value": best, "cell": representative(ctx, cells), **where,
                              "floor": level == "municipality"})
    return cards, skipped


# --- wonders, novedades -------------------------------------------------------------------------------------------

def wonder_cards(ctx: Inputs) -> list[dict]:
    return [{"id": w["id"], "cell": w["cell"]} for w in ctx.wonders["wonders"]]


def marked(at: dict) -> bool:
    return bool(at.get("cells") or at.get("states"))


def mark_cells(ctx: Inputs, at: dict) -> set[int]:
    return set(at.get("cells") or []) | {c for s in at.get("states") or [] for c in ctx.land_of.get(s, ())}


def novedad_cards(ctx: Inputs) -> list[dict]:
    """One card per item with a mark: its headline's, else its first line with one (`line`, its index)."""
    out = []
    for it in ctx.novedades:
        if marked(it):
            line, at = None, it
        else:
            line = next((k for k, l in enumerate(it.get("lines", [])) if marked(l)), None)
            if line is None:
                continue
            at = it["lines"][line]
        out.append({"id": it["id"], "line": line, "cell": representative(ctx, mark_cells(ctx, at))})
    return out


# --- the deal -----------------------------------------------------------------------------------------------------

def hash_order(cards: list[dict]) -> list[dict]:
    """A pile in the order of sha256(SEED:id): a card added later never moves the others."""
    return sorted(cards, key=lambda c: hashlib.sha256(f"{SEED}:{c['id']}".encode()).hexdigest())


def pattern(piles: dict[str, list]) -> list[str]:
    return [k for k in PATTERN if piles.get(k)]


def deal(piles: dict[str, list[dict]], province: Callable[[dict], int]) -> list[list[int]]:
    """[[kind index, card index]]: PATTERN over the piles, each slot taking the first card of its pile's queue whose
    province differs from the card before; a queue refills with its pile once more when no card in it fits or it runs
    out. Stops once every card has come up and the last card's province differs from the first's."""
    slots = pattern(piles)
    if not slots:
        return []
    queues = {k: deque() for k in slots}
    left = sum(len(piles[k]) for k in queues)
    seen: set[tuple[str, int]] = set()
    order: list[list[int]] = []
    prev = None

    def take(kind: str) -> int:
        q = queues[kind]
        for _ in range(2):
            for j, i in enumerate(q):
                if province(piles[kind][i]) != prev:
                    del q[j]
                    return i
            q.extend(range(len(piles[kind])))
        return q.popleft()  # one province only in this pile: check() reports the neighbours

    k = 0
    limit = 10 * (left + 1) * len(slots)
    while k < limit:
        kind = slots[k % len(slots)]
        i = take(kind)
        order.append([KINDS.index(kind), i])
        seen.add((kind, i))
        prev = province(piles[kind][i])
        k += 1
        if len(seen) == left and prev != province(piles[KINDS[order[0][0]]][order[0][1]]):
            break
    return order


def expediciones(ctx: Inputs) -> tuple[dict, Counter]:
    lens, skipped = lens_cards(ctx)
    piles = {"lens": hash_order(lens), "wonder": hash_order(wonder_cards(ctx)),
             "novedad": hash_order(novedad_cards(ctx))}
    order = deal(piles, lambda c: province_of(ctx, c))
    floor = {"residents": FLOOR, "source": FLOOR_SOURCE, "year": (ctx.units or {}).get("year")}
    return {"version": VERSION, "seed": SEED, "floor": floor, "kinds": KINDS, "pattern": pattern(piles), "piles": piles,
            "order": order}, skipped


def build() -> None:
    ctx = inputs_from(load_web, load_interim(spain_lens_units.INTERIM))
    doc, skipped = expediciones(ctx)
    write_web(f"{FILE}.json", doc)
    p = doc["piles"]
    levels = Counter(c["level"] for c in p["lens"])
    print(f"    {len(p['lens'])} lens cards ({', '.join(f'{k} {n}' for k, n in sorted(levels.items()))}), "
          f"{len(p['wonder'])} wonders, {len(p['novedad'])} novedades; {len(doc['order'])} turns, "
          f"{len({(k, i) for k, i in doc['order']})} distinct; skipped: "
          f"{', '.join(f'{k} {n}' for k, n in sorted(skipped.items()))}")


# --- check --------------------------------------------------------------------------------------------------------

def card_sources(ctx: Inputs, doc: dict) -> dict[str, set[str]]:
    """source id → the cards that cite it."""
    by_lens = {l["id"]: l for l in ctx.lenses}
    rules = {r["id"]: r for r in ctx.wonders.get("rules", [])}
    wonders = {w["id"]: w for w in ctx.wonders["wonders"]}
    items = {it["id"]: it for it in ctx.novedades}
    out: dict[str, set[str]] = {}
    add = lambda src, card: out.setdefault(src, set()).add(card)
    piles = doc["piles"]
    for c in piles["lens"]:
        lens = by_lens.get(c["lens"], {})
        for s in [lens.get("source"), *lens.get("also_sources", [])]:
            add(s, c["id"])
        if c.get("floor"):
            add(doc["floor"]["source"], c["id"])
    for c in piles["wonder"]:
        add(rules.get(wonders.get(c["id"], {}).get("rule"), {}).get("source"), c["id"])
    for c in piles["novedad"]:
        add(items.get(c["id"], {}).get("source"), c["id"])
    return out


def lens_card_problems(ctx: Inputs, c: dict, scope_land: dict) -> list[str]:
    """What is wrong with one lens card: its lens, end and scope, and its value against the source figure of every
    unit it names (or the hex values, for a hex lens), which must be the extreme of its pool."""
    what, lens = c.get("id"), {l["id"]: l for l in ctx.lenses}.get(c.get("lens"))
    if c.get("lens") not in LENS_CARDS:
        return [f"{what}: lens not allowed"]
    if lens is None:
        return [f"{what}: no such lens"]
    ends, level = LENS_CARDS[c["lens"]]
    bad = []
    if c["ext"] not in ends or {"good": "min", "bad": "max"}.get(lens.get("higher_is")) == c["ext"]:
        bad.append(f"{what}: end {c['ext']} against the lens's direction")
    if c.get("scope") not in scope_land:
        return bad + [f"{what}: scope {c.get('scope')!r} is not Spain or a community with {MIN_REGION_HEXES} land hexes"]
    if c.get("level") != level or c.get("floor") != (level == "municipality"):
        bad.append(f"{what}: level {c.get('level')} or floor {c.get('floor')} for a lens ranked by {level}")
    if level == HEX and partial(ctx, lens, scope_land[c["scope"]]):
        return bad + [f"{what}: the lens leaves out a province of scope {c['scope']}"]
    if level == HEX:
        pool = hex_pool(ctx, lens, scope_land[c["scope"]])
        best, tied = extreme(pool, c["ext"])
        named = set(c.get("cells") or {x for s in c.get("states", []) for x in ctx.land_of.get(s, ())})
        if any(lens["values"][x] != c.get("value") for x in named) or not named:
            bad.append(f"{what}: value {c.get('value')} is not the lens's value on every hex it names")
        where = {k: c[k] for k in ("cells", "states") if k in c}
        if where != hex_place(ctx, tied):
            bad.append(f"{what}: place {where} is not what the tie names")
    elif ctx.units is None:
        return bad  # no figures to check against: check() says so
    else:
        unit = ctx.units["lenses"].get(c["lens"], {})
        pool = unit_pool(ctx, c["lens"], c["scope"])
        best, tied = extreme(pool, c["ext"])
        for code in c.get("units") or [None]:
            if unit.get("values", {}).get(code) != c.get("value"):
                bad.append(f"{what}: value {c.get('value')} is not the source figure of {code} "
                           f"({unit.get('values', {}).get(code)})")
            if level == "municipality" and (ctx.units["residents"].get(code) or 0) < FLOOR:
                bad.append(f"{what}: {code} has fewer than {FLOOR} Padrón residents")
        if set(c.get("units") or ()) != tied:
            bad.append(f"{what}: names {c.get('units')}, but the {c['ext']} of its pool is {sorted(tied)[:5]}")
        if tied and len(tied) <= MAX_PLACES:
            want = unit_card_place(ctx, c["lens"], tied)
            if {k: c.get(k) for k in want} != want:
                bad.append(f"{what}: place is not that of the units it names")
    if c.get("value") != best:
        bad.append(f"{what}: value {c.get('value')} is not the {c['ext']} of its pool ({best})")
    if tied == set(pool):
        bad.append(f"{what}: the whole pool ties")
    return bad


def problems(ctx: Inputs, doc: dict, sources: dict[str, str | None]) -> list[str]:
    """Everything expediciones.json must hold against the files it was made from; `sources` is sources.json as
    {id: vintage}."""
    bad: list[str] = []
    piles = doc.get("piles", {})
    owner = ctx.owner
    on_land = lambda c: isinstance(c, int) and 0 <= c < len(owner) and owner[c] >= 0
    scope_land = dict(scopes(ctx)[0])
    keys = set()
    for c in piles.get("lens", []):
        bad += lens_card_problems(ctx, c, scope_land)
        if not on_land(c.get("cell")):
            bad.append(f"{c.get('id')}: hex {c.get('cell')} off land")
        key = (c.get("lens"), c.get("ext"), json.dumps({k: c.get(k) for k in ("cells", "states", "units")}, sort_keys=True))
        if key in keys:
            bad.append(f"{c.get('id')}: same lens, end and place as another card")
        keys.add(key)
    if ctx.units is not None and doc.get("floor", {}).get("year") != ctx.units.get("year"):
        bad.append(f"floor: year {doc.get('floor', {}).get('year')} is not the Padrón's ({ctx.units.get('year')})")
    wonder_ids = {w["id"] for w in ctx.wonders["wonders"]}
    for c in piles.get("wonder", []):
        if c.get("id") not in wonder_ids or not on_land(c.get("cell")):
            bad.append(f"wonder {c.get('id')}: not in wonders.json or off land")
    if missing := wonder_ids - {c.get("id") for c in piles.get("wonder", [])}:
        bad.append(f"wonders without a card: {sorted(missing)[:5]}")
    items = {it["id"]: it for it in ctx.novedades}
    for c in piles.get("novedad", []):
        it = items.get(c.get("id"))
        if it is None or not on_land(c.get("cell")):
            bad.append(f"novedad {c.get('id')}: not in novedades.json or off land")
        elif not marked(it) and not (isinstance(c.get("line"), int) and c["line"] < len(it["lines"])
                                     and marked(it["lines"][c["line"]])):
            bad.append(f"novedad {c.get('id')}: line {c.get('line')} has no mark")
    for kind, pile in piles.items():
        ids = [c.get("id") for c in pile]
        if dup := sorted(k for k, n in Counter(ids).items() if n > 1):
            bad.append(f"{kind}: duplicate ids {dup[:5]}")
        if pile != hash_order(pile):
            bad.append(f"{kind}: not in hash order")
    for src, cards in sorted(card_sources(ctx, doc).items(), key=lambda kv: str(kv[0])):
        if src not in sources:
            bad.append(f"source {src!r} of {sorted(cards)[:3]} not in sources.json")
        elif not YEAR.search(sources[src] or ""):
            bad.append(f"source {src!r}: vintage {sources[src]!r} has no year")
    bad += order_problems(doc, lambda c: province_of(ctx, c))
    return bad


def order_problems(doc: dict, province: Callable[[dict], int]) -> list[str]:
    piles, kinds, order = doc.get("piles", {}), doc.get("kinds", KINDS), doc.get("order", [])
    try:
        cards = [piles[kinds[k]][i] for k, i in order]
    except (IndexError, KeyError, TypeError, ValueError):
        return ["order: an entry points at no card"]
    bad = []
    if missing := sum(len(p) for p in piles.values()) - len({(k, i) for k, i in order}):
        bad.append(f"order: {missing} cards never come up")
    provs = [province(c) for c in cards]
    same = [k for k in range(len(provs)) if provs[k] == provs[k - 1]] if len(provs) > 1 else []
    if same:
        bad.append(f"order: {len(same)} turns in the same province as the one before (first at {same[0]})")
    return bad


def check(web_dir) -> list[tuple[str, str]]:
    """expediciones.json against lenses, world, states, wonders, novedades, sources and the units' figures
    (problems()); NOTE without the file, and a NOTE when the interim with the figures is missing."""
    from pathlib import Path

    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json: not built (Spain only)")]
    read = lambda name: read_web(web_dir, name)
    doc = read(f"{FILE}.json")
    ctx = inputs_from(read, interim_units())
    sources = {s["id"]: s.get("vintage") for s in read("sources.json")}
    if bad := problems(ctx, doc, sources):
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:12]) + (f"; … {len(bad)} in all" if len(bad) > 12 else ""))]
    p = doc["piles"]
    out = [("PASS", f"{FILE}.json: {len(p['lens'])} lens, {len(p['wonder'])} wonder and {len(p['novedad'])} novedad "
                    f"cards in {len(doc['order'])} turns, no two running in one province; values against each named "
                    "unit's source figure, ties, floor and sources checked")]
    if ctx.units is None:
        out.append(("NOTE", f"{FILE}.json: interim {spain_lens_units.INTERIM} missing, unit cards not checked against "
                            "their figures (run build --country es)"))
    return out
