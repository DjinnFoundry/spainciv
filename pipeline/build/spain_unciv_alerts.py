"""What the mod's alerts by community share (DECISIONS A310): a popup whose chance a turn is a convention times a
community's own figure against Spain's, for the strike (spain_unciv_huelgas), the earthquake (spain_unciv_sismo) and the
storm on the coast (spain_unciv_temporal). No build(): a helper of those helpers.

* `Rule`: the chance in whole percent for a ratio to Spain, clip(round(base × ratio), low, high). The ratio is kept
  rounded to two decimals in unciv.json and the chance is worked out from that rounded ratio, so check() can redo it.
* `communities`: one row per autonomous community (the mod's major nations; Ceuta and Melilla are city-states and have
  no events), with its figure, its ratio and its chance; a community without a figure (an inland one, for the storm)
  has no ratio and no chance.
* `triggers`: one hidden Global line per community with a chance, `<for [Nation] Civilizations>`, and one for every
  other major civilization with the rule's base chance (unciv_events.others_filter, as the blackout does).
* `lock` and `penalty`: an alert does not come back while its penalty runs (a hidden stockpile holds the turn it ends,
  A89), and the penalty is a timed unique on the cities, hidden in the choice, which says it in its own lines (E366).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..core.lang import num
from . import unciv_events as ev

N_COMMUNITIES = 17


@dataclass(frozen=True)
class Rule:
    """A community's chance in whole percent: clip(round(base × ratio), low, high); `base` is also the chance of every
    civilization that is not a community. All three are game conventions."""
    base: int
    low: int
    high: int

    def chance(self, ratio: float | None) -> int:
        return 0 if ratio is None else max(self.low, min(self.high, round(self.base * ratio)))


def ratio(value: float | None, spain: float) -> float | None:
    return None if value is None else round(value / spain, 2)


def communities(nations: list[dict], values: dict[str, float], spain: float, rule: Rule, field: str, digits: int,
                extra: dict[str, dict] | None = None) -> list[dict]:
    """{code, name, <field>, ratio, chance} of each major nation (`values` by INE code, rounded to `digits`), with the
    community's `extra` fields; a community missing from `values` gets None and chance 0."""
    out = []
    for n in nations:
        if n["city_state"]:
            continue
        v = values.get(n["code"])
        r = ratio(v, spain)
        out.append({"code": n["code"], "name": n["name"], field: None if v is None else round(v, digits), "ratio": r,
                    "chance": rule.chance(r), **(extra or {}).get(n["code"], {})})
    return out


def triggers(event: str, comms: list[dict], rule: Rule, extra: str = "", every: int | None = None) -> list[str]:
    """The hidden Global lines that start `event`: one per community with a chance, then every other major civilization
    (all the communities left out by name) with the base chance."""
    return ([ev.chance_trigger(event, ev.civ_filter(c["name"]), c["chance"], extra, every) for c in comms if c["chance"]]
            + [ev.chance_trigger(event, ev.others_filter([c["name"] for c in comms]), rule.base, extra, every)])


def lock(over: str) -> str:
    """The condition that holds once the penalty whose end turn `over` holds is over (an unset stockpile is 0)."""
    return ev.more_than("turns", f"[{over}] - 1")


def penalty(pct: int, stat: str, cities: str, turns: int, over: str, where: str = "") -> tuple[str, str]:
    """A choice's hidden lines: `pct` % of `stat` in `cities` for `turns` turns (with the city condition `where`), and
    the lock until it ends."""
    return (f"[{pct}]% [{stat}] [{cities}]{where} <for [{turns}] turns> {ev.HIDDEN}", ev.set_line(over, f"[turns] + {turns}"))


def chance_rows(comms: list[dict], field: str, value_text, lang: str) -> list[list[str]]:
    """The page's table in `lang`: community, its figure (`value_text`), against Spain and chance, the highest figure
    first; "—" where a community has none."""
    dash = "—"
    rows = sorted(comms, key=lambda c: (c[field] is None, -(c[field] or 0), c["name"]))
    return [[c["name"], dash if c[field] is None else value_text(c[field]),
             dash if c["ratio"] is None else num(c["ratio"], 2, lang), str(c["chance"])] for c in rows]


def check_alert(web_dir, key: str, rule: Rule, label: str) -> list[tuple[str, str]]:
    """unciv.json's alert `key`: 17 communities, each chance its rule's for its ratio and within its bounds. Nothing
    without an Unciv map."""
    path = Path(web_dir) / "unciv.json"
    if not path.exists():
        return []
    d = json.loads(path.read_text())["summary"].get(key)
    if d is None:
        return [("FAIL", f"unciv.json: no summary.{key}")]
    comms = d["communities"]
    bad = [c["name"] for c in comms if c["chance"] != rule.chance(c["ratio"])
           or c["ratio"] is not None and not rule.low <= c["chance"] <= rule.high]
    if bad or len(comms) != N_COMMUNITIES:
        return [("FAIL", f"unciv.json {key}: {len(comms)} communities; chances off their rule: {bad}")]
    by = ", ".join(f"{c['name']} {c['chance']}" for c in sorted(comms, key=lambda c: -c["chance"]) if c["chance"])
    return [("PASS", f"unciv.json {key} ({label}): others {rule.base} %; {by} %")]
