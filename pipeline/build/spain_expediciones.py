"""Expeditions (expediciones.json): one finding from the data per click, dealt in a fixed order that is the same for
every visitor (DECISIONS E309-E314, A106, A107).

A card is a place and the files that say what is there; the browser writes the sentence from the files it already has
(lens names and units, wonders.json, novedades.json, states.json), so this file holds no prose except a quip's.

* **Lens cards** (E310): the highest or lowest value of a lens in Spain or in one autonomous community, for the lenses
  of `LENS_CARDS` only (each with a Spain figure, `national`), never one of `DENY`. A `good` lens gives only its max, a
  `bad` one only its min. The value is the hex's value as the map paints it. Rates take only hexes with `FLOOR`
  residents or more (habitantes.json), a convention the card states. The hexes that tie at the extreme name the place:
  up to `MAX_PLACES` municipalities, or one to `MAX_PLACES` whole provinces; anything wider is a tie and gives no card.
* **Wonder cards** (E311): every wonder of wonders.json.
* **Novedad cards** (E311): every novedades.json item with a mark on the map (its headline's or a line's).
* **Quips** (E313): what `QUIP_PROVIDERS` return, checked by `validate_quip`; none today.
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
from pathlib import Path
from typing import Callable

from ..core.hexgrid import HexGrid
from ..core.lang import Text
from ..core.store import load_web, write_web

FILE = "expediciones"
REQUIRES = ["lenses.json", "world.json", "states.json", "habitantes.json", "wonders.json", "novedades.json"]
PRODUCES = [f"{FILE}.json"]
COUNTRIES = ("es",)

VERSION = 1
SEED = "expediciones-1"
FLOOR = 1000  # residents a hex needs to enter the pool of a rate (habitantes.json, INE Padrón): a convention
FLOOR_SOURCE = "ine_padron"
MIN_REGION_HEXES = 20  # land hexes a community needs for cards of its own (Ceuta and Melilla have one each)
MAX_PLACES = 3  # municipalities, or whole provinces, a tie may name
KINDS = ["lens", "wonder", "novedad", "quip"]
# One round of the deal: 8 lens, 5 wonder and 1 novedad cards, and a quip when there are quips.
PATTERN = ["lens", "wonder", "lens", "lens", "wonder", "lens", "novedad", "lens", "wonder", "lens", "quip", "lens",
           "wonder", "lens", "wonder"]
ENDS = ("max", "min")
# lens id → (the ends it gives, whether the population floor applies). "both" only where neither end is a judgement.
LENS_CARDS: dict[str, tuple[tuple[str, ...], bool]] = {
    "density": (("max",), False), "income": (("max",), True), "poverty": (("min",), True), "age": (("min",), True),
    "bachelors": (("max",), True), "homeownership": (("max", "min"), True), "home": (("max",), False),
    "tourist_homes": (("max",), True), "bars": (("max",), True), "forest": (("max",), False),
    "farmland": (("max",), False), "developed": (("max",), False), "broadband": (("max",), True),
    "commuters": (("max",), True), "surgery_wait": (("min",), False), "specialist_wait": (("min",), False),
    "life_expectancy": (("max",), False), "life_expectancy_65": (("max",), False), "centenarians": (("max",), True),
    "municipal_spending": (("max",), True), "municipal_taxes": (("max",), True), "wind_speed": (("max",), False),
    "solar_ghi": (("max",), False), "irrigable": (("max",), False), "livestock": (("max",), False),
    "wage_share": (("max",), True), "suelo_urbano": (("max",), False), "suelo_urbanizable": (("max",), False),
}
# Never a card: stigma (crime), a group by origin or faith, party politics, the worst-reading end of public debt, and
# lenses whose values an extension rewrites at runtime (the elections, the month of the labour lenses). A pattern
# ends in "*".
DENY = ("crime", "crime_type", "foreign_born", "religious_weddings", "participacion", "fragmentacion", "elecciones",
        "affiliates", "registered_unemployment", "apellido*", "municipal_debt", "oldest_old", "lynx", "bear", "wolf",
        "imperial_eagle", "bearded_vulture")
ADVISORS = ("energy", "economy", "people", "prosperity", "knowledge", "land", "military", "commerce", "culture",
            "explorer")  # web/js/i18n/*/advisors.js adv.<id>.role
YEAR = re.compile(r"\b\d{4}\b")


def denied(lens_id: str) -> bool:
    return any(lens_id.startswith(d[:-1]) if d.endswith("*") else lens_id == d for d in DENY)


@dataclass
class Inputs:
    """What the cards are made from: the web data files of the Spain build."""
    lenses: list[dict]
    world: dict
    states: list[dict]
    people: list
    wonders: dict
    novedades: list[dict]
    grid: HexGrid = field(init=False)
    owner: list[int] = field(init=False)
    land_of: dict[int, set[int]] = field(init=False)

    def __post_init__(self):
        self.grid = HexGrid(**self.world["grid"])
        self.owner = self.world["owner"]
        self.land_of = {}
        for c, o in enumerate(self.owner):
            if o >= 0:
                self.land_of.setdefault(o, set()).add(c)

    def community(self, state: int) -> str:
        return self.states[state]["community"]["code"]

    def centre(self, cell: int) -> tuple[float, float]:
        return self.grid.center(*self.grid.col_row(cell))


def inputs_from(read: Callable[[str], object]) -> Inputs:
    return Inputs(lenses=read("lenses.json")["lenses"], world=read("world.json"), states=read("states.json"),
                  people=read("habitantes.json")["people"], wonders=read("wonders.json"),
                  novedades=read("novedades.json")["items"])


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


def place(ctx: Inputs, tied: set[int]) -> dict | None:
    """What a tie names: {"cells"} for MAX_PLACES municipalities or fewer, {"states"} for one to MAX_PLACES whole
    provinces, else None."""
    county = ctx.world["county"]
    munis = {county[c] for c in tied}
    if -1 not in munis and len(munis) <= MAX_PLACES:
        return {"cells": sorted(tied)}
    provs = {ctx.owner[c] for c in tied}
    if len(provs) <= MAX_PLACES and all(ctx.land_of[p] <= tied for p in provs):
        return {"states": sorted(provs)}
    return None


def lens_cards(ctx: Inputs) -> tuple[list[dict], Counter]:
    """The lens cards and a count of what was skipped, by reason."""
    by_id = {l["id"]: l for l in ctx.lenses}
    scope_list, small = scopes(ctx)
    cards, skipped, spain = [], Counter(), {}
    for lens_id, (ends, floor) in LENS_CARDS.items():
        lens = by_id.get(lens_id)
        if lens is None or lens.get("national") is None:
            skipped["no lens or no Spain figure"] += len(ends) * (len(scope_list) + len(small))
            continue
        values = lens["values"]
        skipped["small region"] += len(ends) * len(small)
        for scope, land in scope_list:
            pool = {c for c in land if values[c] is not None and (not floor or (ctx.people[c] or 0) >= FLOOR)}
            for end in ends:
                if not pool:
                    skipped["empty pool"] += 1
                    continue
                best = (max if end == "max" else min)(values[c] for c in pool)
                tied = {c for c in pool if values[c] == best}
                if tied == pool:
                    skipped["whole pool"] += 1
                    continue
                where = place(ctx, tied)
                if where is None:
                    skipped["tie"] += 1
                    continue
                if scope != "es" and spain.get((lens_id, end)) == where:
                    skipped["same as Spain"] += 1
                    continue
                if scope == "es":
                    spain[(lens_id, end)] = where
                cells = where.get("cells") or sorted(tied)
                cards.append({"id": f"{lens_id}.{end}.{scope}", "lens": lens_id, "ext": end, "scope": scope,
                              "value": best, "cell": representative(ctx, cells), **where, "floor": floor})
    return cards, skipped


# --- wonders, novedades, quips ------------------------------------------------------------------------------------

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


# A quip is {id, advisor, text: Text, lens|None, cells, states, cell, value|None, source}: an advisor's line about a
# place, written by a provider from the data (E313). None today.
QUIP_PROVIDERS: list[Callable[[Inputs], list[dict]]] = []
QUIP_KEYS = {"id", "advisor", "text", "lens", "cells", "states", "cell", "value", "source"}


def validate_quip(q: dict, ctx: Inputs | None = None) -> list[str]:
    """What is wrong with a quip ([] when nothing)."""
    bad = []
    if not isinstance(q, dict):
        return ["not an object"]
    if unknown := sorted(set(q) - QUIP_KEYS):
        bad.append(f"unknown keys {unknown}")
    if not isinstance(q.get("id"), str) or not q["id"]:
        bad.append("no id")
    if q.get("advisor") not in ADVISORS:
        bad.append(f"advisor {q.get('advisor')!r} is not one of {ADVISORS}")
    text = q.get("text")
    if not isinstance(text, dict) or not all(isinstance(text.get(k), str) and text[k] for k in ("es", "en")):
        bad.append("text needs es and en")
    if not isinstance(q.get("source"), str) or not q["source"]:
        bad.append("no source")
    if not (q.get("cells") or q.get("states")):
        bad.append("no place (cells or states)")
    if not isinstance(q.get("cell"), int):
        bad.append("no cell")
    elif ctx is not None and not (0 <= q["cell"] < len(ctx.owner) and ctx.owner[q["cell"]] >= 0):
        bad.append("cell off land")
    return bad


def quip_cards(ctx: Inputs, providers=None) -> list[dict]:
    out = []
    for provide in QUIP_PROVIDERS if providers is None else providers:
        for q in provide(ctx):
            if bad := validate_quip(q, ctx):
                raise ValueError(f"quip {q.get('id') if isinstance(q, dict) else q!r}: {'; '.join(bad)}")
            out.append({k: q.get(k) for k in sorted(QUIP_KEYS)} | {"text": Text(**q["text"])})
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


def expediciones(ctx: Inputs, providers=None) -> tuple[dict, Counter]:
    lens, skipped = lens_cards(ctx)
    piles = {"lens": hash_order(lens), "wonder": hash_order(wonder_cards(ctx)),
             "novedad": hash_order(novedad_cards(ctx)), "quip": hash_order(quip_cards(ctx, providers))}
    order = deal(piles, lambda c: province_of(ctx, c))
    return {"version": VERSION, "seed": SEED, "floor": {"residents": FLOOR, "source": FLOOR_SOURCE}, "kinds": KINDS,
            "pattern": pattern(piles), "piles": piles, "order": order}, skipped


def build() -> None:
    ctx = inputs_from(load_web)
    doc, skipped = expediciones(ctx)
    write_web(f"{FILE}.json", doc)
    p = doc["piles"]
    print(f"    {len(p['lens'])} lens cards ({sum(1 for c in p['lens'] if 'states' in c)} of whole provinces), "
          f"{len(p['wonder'])} wonders, {len(p['novedad'])} novedades, {len(p['quip'])} quips; {len(doc['order'])} "
          f"turns; skipped: {', '.join(f'{k} {n}' for k, n in sorted(skipped.items()))}")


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
    for c in piles["quip"]:
        add(c.get("source"), c["id"])
    return out


def problems(ctx: Inputs, doc: dict, sources: dict[str, str | None]) -> list[str]:
    """Everything expediciones.json must hold against the files it was made from; `sources` is sources.json as
    {id: vintage}."""
    bad: list[str] = []
    piles = doc.get("piles", {})
    by_lens = {l["id"]: l for l in ctx.lenses}
    owner = ctx.owner
    on_land = lambda c: isinstance(c, int) and 0 <= c < len(owner) and owner[c] >= 0
    scope_land = dict(scopes(ctx)[0])
    keys = set()
    for c in piles.get("lens", []):
        what, lens = c.get("id"), by_lens.get(c.get("lens"))
        if c.get("lens") not in LENS_CARDS or denied(c.get("lens", "")):
            bad.append(f"{what}: lens not allowed")
            continue
        if lens is None:
            bad.append(f"{what}: no such lens")
            continue
        if c["ext"] not in LENS_CARDS[c["lens"]][0] or {"good": "min", "bad": "max"}.get(lens.get("higher_is")) == c["ext"]:
            bad.append(f"{what}: end {c['ext']} against the lens's direction")
        if c.get("scope") not in scope_land:
            bad.append(f"{what}: scope {c.get('scope')!r} is not Spain or a community with {MIN_REGION_HEXES} land hexes")
            continue
        values, floor = lens["values"], LENS_CARDS[c["lens"]][1]
        if c.get("floor") != floor:
            bad.append(f"{what}: floor flag {c.get('floor')} for a lens whose floor is {floor}")
        pool = {x for x in scope_land[c["scope"]] if values[x] is not None and (not floor or (ctx.people[x] or 0) >= FLOOR)}
        best = (max if c["ext"] == "max" else min)((values[x] for x in pool), default=None)
        tied = {x for x in pool if values[x] == best}
        if not on_land(c.get("cell")) or values[c["cell"]] != c.get("value"):
            bad.append(f"{what}: value {c.get('value')} is not the lens's value at hex {c.get('cell')}")
        if c.get("value") != best:
            bad.append(f"{what}: value {c.get('value')} is not the {c['ext']} of its pool ({best})")
        if c.get("cell") not in tied:
            bad.append(f"{what}: hex {c.get('cell')} is not among the tied hexes")
        if floor and (ctx.people[c["cell"]] or 0) < FLOOR:
            bad.append(f"{what}: hex under the floor of {FLOOR} residents")
        if tied == pool:
            bad.append(f"{what}: the whole pool ties")
        where = {k: c[k] for k in ("cells", "states") if k in c}
        if where != place(ctx, tied):
            bad.append(f"{what}: place {where} is not what the tie names")
        key = (c["lens"], c["ext"], json.dumps(where, sort_keys=True))
        if key in keys:
            bad.append(f"{what}: same lens, end and place as another card")
        keys.add(key)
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
    for c in piles.get("quip", []):
        bad += [f"quip {c.get('id')}: {b}" for b in validate_quip(c, ctx)]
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
    """expediciones.json against lenses, world, states, habitantes, wonders, novedades and sources (problems());
    NOTE without the file."""
    web_dir = Path(web_dir)
    path = web_dir / f"{FILE}.json"
    if not path.exists():
        return [("NOTE", f"{FILE}.json: not built (Spain only)")]
    read = lambda name: json.loads((web_dir / name).read_text(encoding="utf-8"))
    doc = read(f"{FILE}.json")
    ctx = inputs_from(read)
    sources = {s["id"]: s.get("vintage") for s in read("sources.json")}
    if bad := problems(ctx, doc, sources):
        return [("FAIL", f"{FILE}.json: " + "; ".join(bad[:12]) + (f"; … {len(bad)} in all" if len(bad) > 12 else ""))]
    p = doc["piles"]
    return [("PASS", f"{FILE}.json: {len(p['lens'])} lens, {len(p['wonder'])} wonder, {len(p['novedad'])} novedad and "
                     f"{len(p['quip'])} quip cards in {len(doc['order'])} turns, no two running in one province; "
                     "values, ties, floor and sources checked")]
