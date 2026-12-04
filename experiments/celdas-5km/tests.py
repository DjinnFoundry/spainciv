"""The full test suite on both versions (`python -m unittest discover -s tests`, output in a log per version): totals,
and every failure or error of the 5 km run sorted by cause, by rule (first match on "module.test" and its traceback).
The tests are not edited: the red list is the measurement. Writes the "tests" key of results.json.

usage: python experiments/celdas-5km/tests.py <log base> <log 5 km>
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from results import update  # noqa: E402

CAUSES = {
    "cell_digits": "a bug the scale exposes: partida.js writes a cell in 3 base-36 digits (46,656 values), the 5 km grid "
                   "has 102,762 cells, so codes with a cell of 46,656 or more do not parse (and spain_partida_mejor.py "
                   "mirrors the 3 digits)",
    "game_scale": "«Tres ciudades» counts in hexes: a city works the same number of hexes over a quarter of the area, so "
                  "scores drop (Madrid's best 43,117 → 15,701) and a wonder or a mix of entorno kinds falls in reach less "
                  "often; the game's balance would have to be redone",
    "constant_10km": "the test states the 10 km hex, a grid size sized for it (unitIndex(doc, 30000)) or its relation to "
                     "the sources' 10 km squares",
    "size_budget": "a size budget the 5 km files break",
    "check_rule": "a check of the built data that ranks hexes: the advisors' ties at the top of a ranking",
    "lazy_lens": "a lens that moved from lenses.json to its own lazy file at 5 km (lens.values is undefined until loaded)",
    "data_effect": "a real data effect: more departure points bring road names the English text does not translate",
    "built_data_pin": "a hex id, a place, a count or a text pinned to the 10 km data (a migration chore)",
}
# Each rule was set after reading the failing test's traceback (module.test, then the block). The last bucket,
# "unclassified", must stay empty: a failure no rule names is reported, not filed under a guess.
PINNED_MODULES = ("aguas_bano", "aguas_js", "ahora_js", "clima_js", "compare_js", "eclipses_js", "escasez_js",
                  "expedicion_js", "expediciones", "explore_js", "game_js", "game_requests_js", "mudarte_js", "parque_js",
                  "peregrino_js", "playa", "playa_js", "rci_js", "renewables", "rutas_js", "sismo_js", "spain_escasez",
                  "spain_tren_historia", "sun_js", "timeline_js", "torres", "tren_coche", "vuelta", "vuelta_js",
                  "web_copy")
RULES = [
    (r"^test_partida_js\.test_round_trip_and_replay\b|^test_partida_mejor_js\.test_every_saved_code_replays_to_its_total\b"
     r"|^test_spain_partida_mejor\.", "cell_digits"),
    (r"^test_partida_js\.test_(handing_over|the_advisors_games_of_day_3|founding_later_always_scores_less|the_measure_of_e379"
     r"|each_kind_adds_ten_percent_of_the_yields_and_never_touches_residents|a_hex_gain_is_what_the_score_gains"
     r"|a_site_preview_is_what_the_score_gains)\b"
     r"|^test_partida_mejor_js\.test_(the_scripted_game_of_aragon|aragon_beats_the_measures_of_e373_and_e379)\b", "game_scale"),
    (r"^test_partida_js\.test_(two_hexes_worked_by_hand|el_escorial_beside_your_city|a_city_on_a_map_city_takes_its_name"
     r"|an_enclosed_city_stops_growing|the_log_names_the_advisor|the_measures_go_where_each_advisor_says)\b"
     r"|^test_partida_mejor_js\.test_today_s_reference_keeps_its_places_until_today_s_game_is_over\b", "built_data_pin"),
    (r"^test_geo\.test_hex_is_ten_km_across|^test_cazador\.|^test_countries\..*square|^test_land_advisor_js\.", "constant_10km"),
    (r"^test_clima_futuro\.test_built_files|^test_eclipses\.test_budget|^test_rutas\.test_budget", "size_budget"),
    (r"^test_consejeros\.test_(check_fails|the_files_are)", "check_rule"),
    (r"^test_elecciones_js\.(.*isBase|test_without_the_data_nothing_is_installed\b.*reading 'findIndex')", "lazy_lens"),
    (r"^test_i18n\.test_no_spanish_in_english_texts", "data_effect"),
    (r"^test_consejeros\.test_the_line_is_the_lead_at_the_named_hex\b", "built_data_pin"),
    (rf"^test_({'|'.join(PINNED_MODULES)})\.", "built_data_pin"),
]
UNCLASSIFIED = "unclassified"


def cause_of(name: str, block: str) -> str:
    key = name + "\n" + block
    return next((c for rx, c in RULES if re.search(rx, key, re.S | re.M)), UNCLASSIFIED)


def parse(log: str) -> tuple[dict, list[dict]]:
    ran = re.search(r"^Ran (\d+) tests in ([\d.]+)s", log, re.M)
    end = re.search(r"^(OK|FAILED)(?: \((.*)\))?$", log, re.M)
    counts = dict(re.findall(r"(\w+)=(\d+)", end.group(2) or "")) if end else {}
    total = {"ran": int(ran.group(1)) if ran else None, "seconds": float(ran.group(2)) if ran else None,
             "result": end.group(1) if end else None, **{k: int(v) for k, v in counts.items()}}
    items = []
    for block in re.split(r"(?m)^={50,}\n", log):
        m = re.match(r"(FAIL|ERROR): (\S+) \(([\w.]+)\)", block)
        if not m:
            continue
        name = f"{m.group(3).split('.')[0]}.{m.group(2)}"
        cause = cause_of(name, block)
        last = [l.strip() for l in block.splitlines() if re.match(r"\s*\w*(Error|Exception)\b", l)]
        items.append({"kind": m.group(1), "test": name, "cause": cause, "message": (last[-1] if last else "")[:200]})
    return total, items


def main(base: Path, exp: Path) -> None:
    tb, ib = parse(base.read_text())
    te, ie = parse(exp.read_text())
    by_cause = Counter(i["cause"] for i in ie)
    by_module = Counter(i["test"].split(".")[0] for i in ie)
    update("tests", {"base": tb | {"failing": [i["test"] for i in ib]}, "exp": te, "causes": CAUSES,
                     "exp_by_cause": dict(by_cause.most_common()), "exp_by_module": dict(by_module.most_common()),
                     "exp_failing": ie})
    print("base", tb, "\n5 km", te)
    if by_cause.get(UNCLASSIFIED):
        print("UNCLASSIFIED:", [i["test"] for i in ie if i["cause"] == UNCLASSIFIED])
    for c, n in by_cause.most_common():
        print(f"  {c:15} {n}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
