"""habitantes.json: the residents of each land hex of Spain, the weights of the legend's "por habitante" histogram
(web/js/ext/compare, DECISIONS E197).

They are the `people` lenses.spread_population already works out for the population lens: each municipality's Padrón
residents shared among its hexes by the part of it each one covers, rounded to whole people. A land hex no
municipality reaches has 0; a cell off Spanish land, null. spain.py writes it; the browser loads it the first time
someone asks for the histogram by residents.
"""

from __future__ import annotations

import json
from pathlib import Path

FILE = "habitantes"
TOLERANCE = 0.005  # the hexes' residents must add up to the Padrón's within 0.5 % (rounding, unplaced municipalities)


def doc(people: list, owner: list[int], vintage) -> dict:
    """The file: {vintage, source, people: [int | null per cell]}."""
    return {"vintage": vintage, "source": "ine_padron",
            "people": [None if o < 0 else round(p or 0) for p, o in zip(people, owner)]}


def problems(doc_: dict, owner: list[int], padron_total: int | None) -> list[str]:
    """What is wrong with a habitantes.json against the grid's owner and the Padrón total (empty when nothing is)."""
    people = doc_.get("people")
    if not isinstance(people, list) or len(people) != len(owner):
        return [f"people must have one entry per cell ({len(owner)})"]
    out = []
    bad = [i for i, p in enumerate(people) if p is not None and (not isinstance(p, int) or isinstance(p, bool) or p < 0)]
    if bad:
        out.append(f"{len(bad)} values are not whole numbers ≥ 0 (cells {bad[:5]})")
    land_null = [i for i, (p, o) in enumerate(zip(people, owner)) if p is None and o >= 0]
    if land_null:
        out.append(f"{len(land_null)} land cells are null (cells {land_null[:5]})")
    off = [i for i, (p, o) in enumerate(zip(people, owner)) if p is not None and o < 0]
    if off:
        out.append(f"{len(off)} cells off Spanish land have residents (cells {off[:5]})")
    total = sum(p for p in people if isinstance(p, int))
    if not padron_total or abs(total - padron_total) > TOLERANCE * padron_total:
        out.append(f"the hexes add up to {total:,} residents, the Padrón to {padron_total}")
    return out


def check(web_dir) -> list[tuple[str, str]]:
    """habitantes.json, on a map that has it: one whole number per land hex, null off land, adding up to nation.json's
    Padrón population within TOLERANCE."""
    web = Path(web_dir)
    path = web / f"{FILE}.json"
    if not path.exists():
        return []
    doc_ = json.loads(path.read_text())
    owner = json.loads((web / "world.json").read_text())["owner"]
    padron = json.loads((web / "nation.json").read_text())["nation"].get("population")
    bad = problems(doc_, owner, padron)
    if bad:
        return [("FAIL", f"{FILE}.json: {m}") for m in bad]
    total = sum(p for p in doc_["people"] if p)
    return [("PASS", f"{FILE}.json: {sum(o >= 0 for o in owner)} land hexes, {total:,} residents "
                     f"({total / padron:.3%} of the Padrón)")]
