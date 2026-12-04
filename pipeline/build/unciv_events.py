"""Building blocks for the Unciv mod's events (jsons/Events.json and jsons/GlobalUniques.json), shared by every feature
that adds events: the fire season and its aftermath (spain_unciv_fire.py), the fiestas ladder (spain_unciv_fiestas.py),
the drought (spain_unciv_drought.py), the raids on the coast (spain_unciv_raids.py).

A feature module offers `events(summary)`, `global_uniques(summary)`, `pedia(summary)`, `resources()` and
`TEXT_KEYS` (the keys of unciv.json's summary whose texts go to the translations); pipeline/play.py's EVENT_FEATURES
lists the modules and writes the files from them.

Event chains keep their state in hidden stockpiled resources (DECISIONS A89), checked against Unciv 5.0.1's source:
* a choice writes one with `Set [resource] to [countable]` (OneTimeSetStockpile; the countable may be an expression
  such as `[turns] + 1`), and conditions read it as a countable (the TileResources countable: the civilization's
  stockpile, also from a city's Global unique, since the resource is not city-wide);
* a stockpile changes only through Set: nothing supplies it, so TurnManager.startTurn never adds to it;
* `Not shown on world screen` keeps it off the top bar and the resource overview, `Will not be displayed in
  Civilopedia` out of the Civilopedia, and the Set lines carry `<hidden from users>`, so a choice does not print the
  bookkeeping (RenderEvent lists a choice's civilopediaText and then only the triggerable uniques that are not hidden;
  the payment and the effects are hidden too and said in the choice's own lines, DECISIONS E366);
* a follow-up event is due on a turn: its Global line fires at the start of any turn from then on (≥, written
  `is more than [[due] - 1]`, so a skipped turn cannot strand it) while the due stockpile is above 0 (unset
  stockpiles are 0, and the game starts at turn 0), and every choice of the event sets it back to 0.
"""

from __future__ import annotations

from fractions import Fraction

from . import unciv, game_copy

SPEED = "<(modified by game speed)>"
HIDDEN = "<hidden from users>"
MAJOR = "<for [Major] Civilizations>"
FIRST_CHOICE = "Only the first available choice is offered"  # Event unique: one button, the first available choice
# A resource that only holds an event chain's state: stockpiled, never on the map, the screen, the Civilopedia or a
# trade.
STOCKPILE_UNIQUES = ("Stockpiled", "Not shown on world screen", "Will not be displayed in Civilopedia",
                     "Cannot be traded", "Doesn't generate naturally", "Excluded from map editor")


def hidden_stockpile(name: str) -> dict:
    """The TileResources.json entry of a resource that holds an event chain's state."""
    return {"name": name, "resourceType": "Bonus", "terrainsCanBeFoundOn": [], "uniques": list(STOCKPILE_UNIQUES)}


def set_line(resource: str, countable: str | int) -> str:
    """A choice's unique that sets a hidden stockpile to a countable (a number or an expression of countables)."""
    return f"Set [{resource}] to [{countable}] {HIDDEN}"


def due_in(resource: str, turns: int) -> str:
    """A choice's unique that makes the event `resource` holds due `turns` turns from now."""
    return set_line(resource, f"[turns] + {turns}")


def equal(countable: str, value: str | int) -> str:
    return f"<when number of [{countable}] is equal to [{value}]>"


def more_than(countable: str, value: str | int) -> str:
    return f"<when number of [{countable}] is more than [{value}]>"


def due_trigger(event: str, resource: str, extra: str = "") -> str:
    """The Global unique that starts `event` at the start of the first turn on or after the one `resource` holds,
    for a major civilization whose `resource` is set (above 0); `extra` adds conditions."""
    return (f"Triggers a [{event}] event <upon turn start> {MAJOR} {more_than(resource, 0)} "
            f"{more_than('turns', f'[{resource}] - 1')}{extra} {HIDDEN}")


def civ_filter(name: str) -> str:
    """The condition that holds for one nation (Nation.matchesSingleFilter: its name)."""
    return f"<for [{name}] Civilizations>"


def others_filter(names: list[str]) -> str:
    """Every major civilization but the named nations (logic/MultiFilter.kt: `{Major} {non-[A]} …`)."""
    return civ_filter(" ".join(["{Major}", *(f"{{non-[{n}]}}" for n in names)]))


def chance_trigger(event: str, civs: str, pct: int, extra: str = "", every: int | None = None) -> str:
    """The hidden Global line that starts `event` at the start of a turn (every `every` turns, if given) for the
    civilizations `civs` with `pct` % chance; `extra` adds conditions (with a leading space)."""
    timing = f" <every [{every}] turns>" if every else ""
    return f"Triggers a [{event}] event <upon turn start>{timing} {civs} <with [{pct}]% chance>{extra} {HIDDEN}"


def era_conditions(start: str | None, end: str | None) -> str:
    return (f" <starting from the [{start}]>" if start else "") + (f" <before the [{end}]>" if end else "")


def costs_by_era(costs, first_era: str | None = None, before_era: str | None = None) -> dict[str, int]:
    """Era → gold of (from era, before era, gold) spans, each era from `first_era` (the first by default) and before
    `before_era` (to the last by default) in exactly one span, or it fails."""
    eras = unciv.ERAS[unciv.ERAS.index(first_era) if first_era else 0:
                      unciv.ERAS.index(before_era) if before_era else len(unciv.ERAS)]
    out = {}
    for start, end, price in costs:
        lo = unciv.ERAS.index(start) if start else 0
        hi = unciv.ERAS.index(end) if end else len(unciv.ERAS)
        for era in unciv.ERAS[lo:hi]:
            if era in out:
                raise ValueError(f"{era}: two costs")
            out[era] = price
    if set(out) != set(eras):
        raise ValueError(f"eras without a cost: {set(eras) - set(out)}; outside {first_era}: {set(out) - set(eras)}")
    return out


def only_available(*conditions: str) -> str:
    """A choice's hidden availability line: Unciv offers the choice only while every condition holds (each `Only
    available` line must hold, IHasUniques.isAvailable), and the popup does not print the chain's bookkeeping, such as
    a stockpile's name or a chance."""
    return f"Only available {' '.join(conditions)} {HIDDEN}"


def weight_line(pct: int) -> str:
    return f"[+{pct}]% weight to this choice for AI decisions"


def ai_share(pct: int) -> Fraction:
    """How often an AI civilization picks a choice carrying weight_line(pct) over one without it: Unciv weighs the
    choice × (1 + pct / 100), so (100 + pct) / (200 + pct)."""
    return Fraction(100 + pct, 200 + pct)


def pay_choices(text: str, costs, extra_uniques=(), ai_weight: int = 0, conditions=(), effects=(),
                first_era: str | None = None, before_era: str | None = None, stat: str = "Gold") -> list[dict]:
    """One choice per era span of `costs` ((from era, before era, amount)): pay the amount of `stat` (Gold, or
    Culture: Unciv's OneTimeGainStat takes any civ-wide stat, and stored culture is the progress to the next policy),
    offered only in those eras, with more of it than it costs (both scaled by game speed, so paying never leaves the
    reserve below zero) and while `conditions` hold (only_available); then `extra_uniques`; `ai_weight` as a weight
    line (none when 0). A choice offered only from `first_era` on (and before `before_era`) prices every era of that
    window.

    The engine's own lines for the payment and the availability are hidden: Unciv would print them as "Gain -30 Gold
    (modified by game speed)" and "Only available before Medieval era when above 30 Gold", which players misread
    (DECISIONS E366). The choice says it in its own lines instead: what it costs (game_copy.pay_text, whose Spanish a
    feature's summary carries, gold_texts) and then `effects`, English lines of the feature's texts."""
    costs_by_era(costs, first_era, before_era)  # every era of the window has one price
    out = []
    for start, end, amount in costs:
        uniques = [f"Gain [-{amount}] [{stat}] {SPEED} {HIDDEN}",
                   f"Only available <when above [{amount}] [{stat}]>{era_conditions(start, end)} {SPEED} {HIDDEN}"]
        if conditions:
            uniques.append(only_available(*conditions))
        if ai_weight:
            uniques.append(weight_line(ai_weight))
        out.append({"text": text, "uniques": [*uniques, *extra_uniques],
                    "civilopediaText": pedia_lines((game_copy.pay_text(amount, stat)["en"], *effects))})
    return out


def free_choice(text: str, uniques=(), effects=()) -> dict:
    """A choice that costs nothing: its uniques (hide any the player should not decode, HIDDEN) and its own lines."""
    choice = {"text": text, "uniques": list(uniques)}
    if effects:
        choice["civilopediaText"] = pedia_lines(effects)
    return choice


def pedia_lines(lines) -> list[dict]:
    """A choice's own lines as its civilopediaText, which RenderEvent shows above its uniques."""
    return [{"text": line} for line in lines]


def weights_for(probabilities: dict[str, float]) -> dict[str, int]:
    """AI weights (`[+N]%`) that make Unciv pick each choice with these probabilities: it weighs a choice
    1 × (1 + N / 100) (IHasUniques.getWeightForAiDecision), so the least likely gets 0 and the others
    round(100 × (p / p_min − 1))."""
    low = min(probabilities.values())
    return {k: round(100 * (p / low - 1)) for k, p in probabilities.items()}


def ai_probabilities(weights: dict[str, int]) -> dict[str, float]:
    """The probability Unciv gives each choice with these AI weights, when all are offered."""
    w = {k: 1 + pct / 100 for k, pct in weights.items()}
    return {k: v / sum(w.values()) for k, v in w.items()}


def chance_bands(f, xs) -> list[tuple[int, int, int | None]]:
    """(chance %, lowest x, highest x) of each run of xs (ascending integers) with the same chance f(x) in whole
    percent; x with no chance gives no band, and the last band has no top (it holds for every larger x)."""
    out: list[list] = []
    for x in xs:
        p = f(x)
        if p == 0:
            continue
        if out and out[-1][0] == p:
            out[-1][2] = x
        else:
            out.append([p, x, x])
    out[-1][2] = None
    return [tuple(b) for b in out]


def band_condition(countable: str, lo: int, hi: int | None) -> str:
    """The condition of a band of chance_bands on a countable."""
    return f"<when number of [{countable}] is between [{lo}] and [{hi}]>" if hi is not None else more_than(countable, lo - 1)


def share_chance(x: int, unit: int, checks: int, per_turn: float = 1.0) -> int:
    """A check's chance in whole percent for a civilization whose share of a whole is x / unit (capped at the whole),
    when the whole sees `per_turn` events a turn and the check covers `checks` turns: 1 - (1 - per_turn · share)^checks."""
    p_turn = per_turn * min(x, unit) / unit
    return round(100 * (1 - (1 - p_turn) ** checks))


def band_triggers(event: str, countable: str, bands, every: int | None = None, civs: str = MAJOR,
                  extra: str = "") -> list[str]:
    """The hidden Global lines that start `event` at the start of a turn (every `every` turns, if given) for the
    civilizations `civs` with each band's chance (chance_bands on `countable`); `extra` adds conditions after the band
    (with a leading space). Unciv's <with [N]% chance> takes an integer, so a chance that grows with a countable is one
    line per whole percent."""
    timing = f" <every [{every}] turns>" if every else ""
    return [f"Triggers a [{event}] event <upon turn start>{timing} {civs} <with [{p}]% chance> "
            f"{band_condition(countable, lo, hi)}{extra} {HIDDEN}" for p, lo, hi in bands]
