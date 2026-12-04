"""The chained events of the Unciv mod and their data: MITECO's planting by province (pipeline/sources/es/repoblaciones.py),
the promotions of the fiestas lists (pipeline/sources/es/fiestas.py), the event helpers (pipeline/build/unciv_events.py),
the fire's aftermath (pipeline/build/spain_unciv_fire.py), the fiestas ladder (pipeline/build/spain_unciv_fiestas.py)
and what the mod, the page and the README make of them (pipeline/play.py)."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import countries, play
from pipeline.build import spain_unciv_fiestas as fiestas
from pipeline.build import spain_unciv_fire as fire
from pipeline.build import unciv, game_copy as copy, unciv_events as ev
from pipeline.sources.es import fiestas as fiestas_source
from pipeline.sources.es import aef, repoblaciones as R
from tests.test_calidad_aire import xlsx

# The AEF's sheet 1 (pipeline/sources/es/repoblaciones.py): a planting table and a marras table. Productora comes
# first in 2016-17 and 2022-24, Protectora in 2018-21; the headers lose " (ha)" and the sub-headers change in 2022.
OLD_SUB = ("1ª repoblación", "2ª repoblación")
NEW_SUB = ("Primera repoblación", "Segunda repoblación")


def aef_sheet(provinces, marras=(), protective_first=False, new=False, off=None, total_note=None):
    """Sheet 1 of an AEF workbook. `provinces`: (community or None, province, farmland, (productive 1ª, 2ª),
    (protective 1ª, 2ª)) with strings or None; an aim's total is the sum of its numbers, "…" where a part is "…";
    a row of all None is left empty. `marras`: (community, province, protective) or (community, province, protective,
    farmland), the total their sum. The final total rows are the sums of the rows plus `off` (column key → ha; in the
    marras table, "replacement_ha" goes to its protective column and its total); `total_note` goes after its
    figures."""
    (f1, f2), ha = (NEW_SUB if new else OLD_SUB), ("" if new else " (ha)")
    total_label = "Total general" if new else "Total"
    aims = {"p": ("Productora", f"Total Productora{ha}"), "q": ("Protectora", f"Total Protectora{ha}")}
    order = ("q", "p") if protective_first else ("p", "q")
    head = ["COMUNIDAD AUTÓNOMA", "PROVINCIA", f"Forestación de tierras agrícolas{ha}"]
    sub = [None, None, f1]
    for a in order:
        head += [aims[a][0], None, aims[a][1]]
        sub += [f1, f2, None]
    head.append("Total general" if new else "Total (ha)")
    sub.append(None)
    num = lambda v: float(v) if v not in (None, "…") else 0.0
    rows, sums = [], [0.0] * 8
    for comm, prov, farm, p, q in provinces:
        parts = {"p": p, "q": q}
        if farm is None and all(v is None for v in (*p, *q)):
            rows.append([comm, prov])
            continue
        cells = [farm]
        for a in order:
            x, y = parts[a]
            tot = None if x is None and y is None else ("…" if "…" in (x, y) else str(num(x) + num(y)))
            cells += [x, y, tot]
        if "…" in (*p, *q):  # País Vasco 2024: no split, totals given
            cells = [farm] + [c for a in order for c in ("…", "…", str(sum(num(v) for v in parts[a] if v != "…")))]
        cells.append(str(sum(num(cells[k]) for k in (0, 3, 6))))
        rows.append([comm, prov, *cells])
        sums = [s0 + num(c) for s0, c in zip(sums, cells)]
    keys = ["farmland_ha", *(k for a in order for k in (f"{a}1", f"{a}2", f"{a}t")), "total_ha"]
    for k, d in (off or {}).items():
        if k in keys:
            sums[keys.index(k)] += d
    total = [total_label, None, *(str(round(v, 2)) for v in sums)] + ([None, total_note] if total_note else [])
    m_rows, m_sums = [], [0.0, 0.0]
    for c, p, t, *farm in marras:
        f = farm[0] if farm else None
        m_rows.append([c, p, f, None, t, str(num(f) + num(t)) if t is not None or f else None])
        m_sums = [m_sums[0] + num(f), m_sums[1] + num(t)]
    m_off = (off or {}).get("replacement_ha", 0)
    m_farm, m_prot = round(m_sums[0], 2), round(m_sums[1], 2) + m_off
    m_head = ["COMUNIDAD AUTÓNOMA", "PROVINCIA", f"Forestación de tierras agrícolas{ha}", f"Productora{ha}",
              f"Protectora{ha}", "Total general" if new else "Total (ha)"]
    return [["ANUARIO DE ESTADÍSTICA FORESTAL"], ["REPOBLACIONES FORESTALES Y REPOSICIÓN DE MARRAS"], [],
            head, sub, *rows, [f"Total {provinces[0][0]}"] if provinces else [], total,
            ["Reposición de marras por categoría y tipo de repoblación."], m_head, *m_rows,
            [total_label, None, str(m_farm), None, str(m_prot), str(round(m_farm + m_prot, 2))]]


def book(path: Path, sheets: dict) -> dict:
    path.write_bytes(xlsx(sheets))
    from pipeline.core.xlsx import sheets as read
    return read(path)


# The fire season's choices as main built them before the chains (fixture of FireSeasonTest.summary in test_unciv.py),
# with the engine's payment and effect lines hidden (DECISIONS E366): the chains may only add hidden Set lines after
# them.
FIRE_GOLDEN = [
    ["Gain [-60] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [60] [Gold]> <before the [Medieval era]> <(modified by game speed)> <hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-150] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [150] [Gold]> <starting from the [Medieval era]> <before the [Industrial era]> "
     "<(modified by game speed)> <hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["Gain [-400] [Gold] <(modified by game speed)> <hidden from users>",
     "Only available <when above [400] [Gold]> <starting from the [Industrial era]> <(modified by game speed)> "
     "<hidden from users>",
     "[+100]% weight to this choice for AI decisions"],
    ["[-25]% [Production] [in all cities] <for [5] turns> <hidden from users>"],
]


def fire_summary() -> dict:
    return {"classes": [{"class": "Mountain", "tiles": 60, "weight": 230}, {"class": "Hill", "tiles": 190, "weight": 200},
                        {"class": "Land", "tiles": 700, "weight": 67}],
            "texts": {k: t.format(n=311, ha=500, seasons=10, per=copy.approx_text(31.1), times=3, k=fire.CHECK_TURNS,
                                  penalty=fire.PENALTY_PCT, turns=fire.PENALTY_TURNS)
                      for k, t in fire.TEXTS.items()} | fire.season_gold_texts()}


class EventHelpersTest(unittest.TestCase):
    def test_pay_choices_in_gold_are_as_before_the_stat(self):
        """pay_choices' output with the default stat, byte for byte as main built it before `stat` (A228): the fire,
        fiestas and drought choices that pay gold cannot move."""
        golden = json.loads((Path(__file__).parent / "fixtures/pay_choices_golden.json").read_text())
        fire_costs = ((None, "Medieval era", 60), ("Medieval era", "Industrial era", 150), ("Industrial era", None, 400))
        cases = {
            "plain": ev.pay_choices("Pay", fire_costs),
            "full": ev.pay_choices("Pay", fire_costs, extra_uniques=("Set [X] to [1] <hidden from users>",),
                                   ai_weight=100, conditions=("<when number of [Y] is equal to [0]>",),
                                   effects=("It works.", "Twice.")),
            "first_era": ev.pay_choices("Plant", (("Industrial era", None, 800),), first_era="Industrial era",
                                        conditions=("<a>", "<b>")),
        }
        self.assertEqual(json.dumps(cases, ensure_ascii=False, indent=1, sort_keys=True),
                         json.dumps(golden, ensure_ascii=False, indent=1, sort_keys=True))
        self.assertEqual(ev.pay_choices("Pay", fire_costs, stat="Gold"), cases["plain"])
        culture = ev.pay_choices("Pray", fire_costs, stat="Culture")
        self.assertEqual(culture[0]["uniques"][:2], ["Gain [-60] [Culture] <(modified by game speed)> <hidden from users>",
                                                     "Only available <when above [60] [Culture]> <before the [Medieval era]> "
                                                     "<(modified by game speed)> <hidden from users>"])

    def test_weights_reproduce_the_probabilities(self):
        p = {"natural": 0.878, "timber": 0.075, "protective": 0.047}
        w = ev.weights_for(p)
        self.assertEqual(w, {"natural": 1768, "timber": 60, "protective": 0})
        for k, q in ev.ai_probabilities(w).items():
            self.assertAlmostEqual(q, p[k], delta=0.002)

    def test_chance_bands_generalise_the_fire_bands(self):
        self.assertEqual(ev.chance_bands(lambda x: min(x // 2, 3), range(10)), [(1, 2, 3), (2, 4, 5), (3, 6, None)])
        self.assertEqual(fire.bands(), ev.chance_bands(fire.chance, range(fire.UNIT + 1)))
        self.assertEqual(ev.band_condition("Cities", 2, 3), "<when number of [Cities] is between [2] and [3]>")
        self.assertEqual(ev.band_condition("Cities", 6, None), "<when number of [Cities] is more than [5]>")

    def test_costs_by_era_needs_every_era_once(self):
        self.assertEqual(ev.costs_by_era(fire.COSTS)["Information era"], 400)
        with self.assertRaisesRegex(ValueError, "without a cost"):
            ev.costs_by_era(fire.COSTS[:2])
        with self.assertRaisesRegex(ValueError, "two costs"):
            ev.costs_by_era((*fire.COSTS, (None, "Classical era", 1)))

    def test_the_fire_choices_keep_mains_lines(self):
        (event,) = fire.events_json(fire_summary())
        for choice, golden in zip(event["choices"], FIRE_GOLDEN, strict=True):
            self.assertEqual(choice["uniques"][:len(golden)], golden)
            self.assertTrue(all(ev.HIDDEN in u and u.startswith(("Set [", "Only available")) for u in choice["uniques"][len(golden):]))

    def test_hidden_stockpile_and_lines(self):
        r = ev.hidden_stockpile("X due")
        self.assertEqual((r["name"], r["terrainsCanBeFoundOn"], set(r["uniques"])), ("X due", [], set(ev.STOCKPILE_UNIQUES)))
        self.assertEqual(ev.due_in("X due", 3), "Set [X due] to [[turns] + 3] <hidden from users>")
        self.assertEqual(ev.only_available("<a>", "<b>"), "Only available <a> <b> <hidden from users>")
        self.assertEqual(ev.due_trigger("E", "X due"),
                         "Triggers a [E] event <upon turn start> <for [Major] Civilizations> "
                         "<when number of [X due] is more than [0]> <when number of [turns] is more than [[X due] - 1]> "
                         "<hidden from users>")


def planted(total, protective, productive, unreported=(), farmland=None, no_split=()):
    return {"total_ha": total, "protective_ha": protective, "productive_ha": productive, "farmland_ha": farmland,
            "replacement_ha": None, "replacement_forest_ha": None, "unreported": list(unreported),
            "no_split": list(no_split), "notes": [], "unreported_provinces": ["02"] * len(unreported)}


class AftermathTest(unittest.TestCase):
    """spain_unciv_fire.aftermath: planting against burning over the years both sources cover."""

    def setUp(self):
        fires = [{"year": 2015, "area_ha": 900.0}, {"year": 2016, "area_ha": 600.0}, {"year": 2016, "area_ha": 400.0},
                 {"year": 2017, "area_ha": 1000.0}, {"year": 2018, "area_ha": 5000.0}]
        self.effis = {"years": [2015, 2018], "fires": fires}
        # MITECO 2016-2017 only: 2015 and 2018 burnt land counts for nothing.
        # Farmland afforestation (60 ha in 2016) is in MITECO's total but not in the planting the shares count.
        self.mit = {"updated": "2025-07-10",
                    "years": {"2014": planted(1, 1, 0), "2016": planted(150, 30, 60, ["02"], farmland=60, no_split=["05"]),
                              "2017": planted(50, 10, 20)}}

    def test_ratios_over_the_overlap(self):
        a = fire.aftermath(self.effis, self.mit)
        self.assertEqual((a["years"], a["burnt_ha"], a["replanted_ha"], a["farmland_ha"]), ([2016, 2017], 2000, 120, 60))
        self.assertEqual((a["per_season_burnt"], a["per_year_replanted"], a["share_replanted"], a["share_productive"]),
                         (1000, 60, 0.06, 0.667))
        self.assertEqual([(r["unreported"], r["no_split"]) for r in a["by_year"]], [(["02"], ["05"]), ([], [])])
        self.assertEqual(([r["provinces_with_figure"] for r in a["by_year"]], a["provinces"]), ([49, 50], 50))
        self.assertEqual(a["planting_updated"], "2025-07-10")
        # The popup rounds the share to "one in n" (6 %: one in 17); the Civilopedia line keeps the figures.
        self.assertIn("for every 17 hectares that burn, roughly one is replanted", a["texts"]["event"]["en"])
        self.assertIn("por cada 17 hectáreas que arden se repuebla más o menos una", a["texts"]["event"]["es"])
        self.assertIn("EFFIS mapped about 1,000 ha burnt a season", a["texts"]["pedia"]["en"])
        self.assertIn("about 60 ha of protective or productive planting a year, 67% of it for timber",
                      a["texts"]["pedia"]["en"])
        self.assertIn("el EFFIS cartografió unas 1000 ha quemadas", a["texts"]["pedia"]["es"])

    def test_numbers_in_the_texts_carry_each_languages_separators(self):
        big = {**self.effis, "fires": [{"year": 2016, "area_ha": 104_896.0}, {"year": 2017, "area_ha": 104_896.0}]}
        mit = {**self.mit, "years": {"2016": planted(None, 4_000, 8_826), "2017": planted(None, 4_000, 8_826)}}
        event = fire.aftermath(big, mit)["texts"]["pedia"]
        self.assertIn("104,896 ha", event["en"])
        self.assertIn("12,826 ha", event["en"])
        self.assertIn("104.896 ha", event["es"])
        self.assertIn("12.826 ha", event["es"])

    def test_the_ai_weights_reproduce_the_shares(self):
        a = fire.aftermath(self.effis, self.mit)
        w = a["ai_weights"]
        self.assertEqual(min(w.values()), 0)
        weight = {k: 1 + pct / 100 for k, pct in w.items()}  # Unciv: weight × (1 + pct / 100)
        for k, p in {"natural": 0.94, "productive": 0.06 * 2 / 3, "protective": 0.06 / 3}.items():
            self.assertAlmostEqual(weight[k] / sum(weight.values()), p, delta=0.005)

    def test_no_overlap_fails(self):
        with self.assertRaisesRegex(RuntimeError, "share no run"):
            fire.aftermath({"years": [2023, 2025], "fires": []}, self.mit)

    def test_check(self):
        a = fire.aftermath(self.effis, self.mit)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fire.check(tmp), [])
            path = Path(tmp) / "unciv.json"
            season = {"classes": [{"class": "Land", "tiles": 10, "weight": 10_000}], "unit": fire.UNIT, "great_fires": 3,
                      "threshold_ha": 500, "fires_per_season": 1.0, "on_spanish_tiles": 2.9}
            path.write_text(json.dumps({"summary": {"fire_season": season, "fire_aftermath": a}}))
            levels = [level for level, _ in fire.check(tmp)]
            self.assertEqual(levels, ["PASS", "PASS", "NOTE", "NOTE"])
            self.assertIn("without a planting figure: 2016 02", fire.check(tmp)[2][1])
            self.assertIn("without first and second planting: 2016 05", fire.check(tmp)[3][1])
            path.write_text(json.dumps({"summary": {"fire_season": season,
                                                    "fire_aftermath": {**a, "ai_weights": {**a["ai_weights"], "natural": 0}}}}))
            self.assertEqual(fire.check(tmp)[1][0], "FAIL")
            path.write_text(json.dumps({"summary": {"fire_season": season}}))
            self.assertEqual(fire.check(tmp)[1][0], "FAIL")

    def test_events(self):
        a = fire.aftermath(self.effis, self.mit)
        after, forest = fire.aftermath_events_json(a)
        plantings = [c for c in after["choices"] if c["text"] != a["texts"]["natural"]["en"]]
        self.assertEqual(len(plantings), 2 * len(fire.REPLANT_COSTS))
        for c in plantings:  # one planting pending at a time; the forest is due REPLANT_TURNS later
            self.assertIn(ev.only_available(ev.equal(fire.REPLANT_DUE, 0)), c["uniques"])
            self.assertIn(ev.due_in(fire.REPLANT_DUE, fire.REPLANT_TURNS), c["uniques"])
            gold = int(re.match(r"Gain \[-(\d+)\]", c["uniques"][0]).group(1))
            kind = "productive" if c["text"] == a["texts"]["productive"]["en"] else "protective"
            self.assertEqual(c["civilopediaText"], [{"text": copy.pay_text(gold)["en"]},
                                                    {"text": a["texts"][f"{kind}_effect"]["en"]}])
        self.assertIn(f"In {fire.REPLANT_TURNS} turns the forest will have grown", a["texts"]["productive_effect"]["en"])
        natural = after["choices"][-1]
        self.assertEqual(natural["text"], "Let the land recover on its own")
        self.assertFalse([u for u in natural["uniques"] if u.startswith("Only available")])
        self.assertEqual(forest["uniques"], [ev.FIRST_CHOICE])
        cut, enjoy = forest["choices"][0], forest["choices"][-1]
        timber = fire.TIMBER_RETURN * fire.REPLANT_COSTS[0][2]
        self.assertIn(f"Gain [{timber}] [Gold] <(modified by game speed)> <hidden from users>", cut["uniques"])
        self.assertEqual(cut["civilopediaText"], [{"text": copy.gain_text(timber)["en"]}])
        self.assertIn(f"[+{fire.PROTECTIVE_HAPPINESS} Happiness] [in all cities] <for [{fire.FOREST_TURNS}] turns> "
                      "<hidden from users>", enjoy["uniques"])
        self.assertEqual(enjoy["civilopediaText"],
                         [{"text": f"+{fire.PROTECTIVE_HAPPINESS} happiness in all your cities for {fire.FOREST_TURNS} turns."}])
        self.assertEqual(fire.REPLANT_COSTS, tuple((s, e, g // 2) for s, e, g in fire.COSTS))


def chain_fixture() -> dict:
    regional = {"fiestas": [{"community": "andalucia", "municipalities": ["1", "2"], "state_same": "X (2019)"},
                            {"community": "andalucia", "municipalities": ["2"], "state_same": None},
                            {"community": "galicia", "municipalities": ["3"], "state_same": None},
                            {"community": "galicia", "municipalities": ["3"], "state_same": None}],
                "none": {"euskadi": "Euskadi: no", "ceuta": "Ceuta: no"}}
    state = {"fiestas": [{"category": "nacional"}] * 3 + [{"category": "internacional"}],
             "promotions": [{"name": "A", "national_year": 2001, "international_year": 2026},
                            {"name": "B", "national_year": 2020, "international_year": 2026}]}
    return fiestas.chain(state, regional, {"municipalities": [{}] * 30})


class FiestaChainTest(unittest.TestCase):
    """spain_unciv_fiestas.chain and its Global lines, from fixture lists."""

    def test_counts_and_ratios(self):
        c = chain_fixture()
        self.assertEqual((c["regional"], c["communities"], c["regional_with_state"], c["municipalities_with_regional"]),
                         (4, 2, 1, 3))
        self.assertEqual((c["national"], c["international"], c["state"], c["q"]), (3, 1, 4, 0.1))
        self.assertEqual(c["success_pct"], {"national": 25, "international": 25})
        self.assertEqual(c["promotions"], {"n": 2, "min_years": 6, "max_years": 25})
        self.assertEqual(c["without"], ["euskadi", "ceuta"])
        # The popups round the shares (3 of 30 municipalities, 1 of 4 regional fiestas, 1 of 4 State ones); the
        # communities without declarations and the counts go to the Civilopedia line.
        self.assertIn("tiene una así más o menos uno de cada diez municipios", c["texts"]["entry"]["es"])
        self.assertIn("In Spain, roughly one in ten municipalities has one", c["texts"]["entry"]["en"])
        self.assertIn("only roughly one in four holds the national declaration", c["texts"]["national"]["en"])
        self.assertIn("roughly one in four holds the international one", c["texts"]["international"]["en"])
        self.assertIn("País Vasco y Ceuta no han declarado ninguna", c["texts"]["pedia"]["es"])
        self.assertIn("Basque Country and Ceuta have declared none", c["texts"]["pedia"]["en"])
        self.assertEqual([c["texts"][f"culture_{r}"]["en"] for r in (1, 2, 3)],
                         ["From now on your capital gets +1 culture every turn.",
                          "Your capital gets +1 more culture every turn: +2 in all.",
                          "Your capital gets +2 more culture every turn: +4 in all."])
        self.assertIn("grants it with a 25% chance", c["texts"]["national_effect"]["en"])

    def test_the_price_rises_with_the_rung(self):
        c = chain_fixture()
        # E367: 30, 75 and 200 in the first era span, each row growing from span to span as the regional one does.
        self.assertEqual([[g for _, _, g in fiestas.costs(rung)] for rung in (1, 2, 3)],
                         [[30, 75, 200], [75, 188, 500], [200, 500, 1333]])
        regional = fiestas.GOLD[0]
        for row in fiestas.GOLD:
            self.assertEqual(list(row), [round(row[0] * g / regional[0]) for g in regional])
        self.assertEqual([[(s, e) for s, e, _ in fiestas.costs(rung)] for rung in (1, 2, 3)], [list(fiestas.SPANS)] * 3)
        for rung in (1, 2):  # dearer than the rung below in every era
            self.assertTrue(all(lo < hi for lo, hi in zip(fiestas.GOLD[rung - 1], fiestas.GOLD[rung])))
        events = {e["name"]: e for e in fiestas.events_json(c)}
        for name, rung in ((fiestas.ENTRY, 1), (fiestas.NATIONAL, 2), (fiestas.INTERNATIONAL, 3)):
            paid = [u for ch in events[name]["choices"] for u in ch["uniques"] if u.startswith("Gain [-")]
            self.assertEqual(paid, [f"Gain [-{g}] [Gold] <(modified by game speed)> <hidden from users>"
                                    for _, _, g in fiestas.costs(rung)])
        for lang, words in (("es", "30 la autonómica, 75 la nacional y 200 la internacional"),
                            ("en", "30 for the regional one, 75 for the national one and 200 for the international")):
            self.assertIn(words, c["texts"]["pedia"][lang])
        self.assertEqual(c["texts"]["pay_75"]["es"],
                         "Pagas 75 de oro, una sola vez (a velocidad Normal; más en las partidas lentas y menos en las "
                         "rápidas).")
        self.assertEqual({k for k in c["texts"] if k.startswith("pay_")},
                         {f"pay_{g}" for row in fiestas.GOLD for g in row})
        lines = [[p["text"] for p in ch["civilopediaText"]] for ch in events[fiestas.NATIONAL]["choices"]]
        self.assertEqual(lines[:-1], [[copy.pay_text(g)["en"], c["texts"]["national_effect"]["en"]]
                                      for _, _, g in fiestas.costs(2)])
        self.assertEqual(lines[-1], [c["texts"]["wait_effect"]["en"]])

    def test_an_unknown_community_without_fiestas_fails(self):
        regional = {"fiestas": [{"community": "x", "municipalities": ["1"], "state_same": None}], "none": {"atlantis": ""}}
        state = {"fiestas": [{"category": "nacional"}, {"category": "internacional"}],
                 "promotions": [{"name": "A", "national_year": 1, "international_year": 2}]}
        with self.assertRaisesRegex(RuntimeError, "NONE_CODES"):
            fiestas.chain(state, regional, {"municipalities": [{}]})

    def test_entry_bands_are_the_formula_and_the_last_is_open(self):
        c = chain_fixture()
        lines = [u for u in fiestas.global_uniques_json(c) if u.startswith(f"Triggers a [{fiestas.ENTRY}]")]
        band = re.compile(r"<with \[(\d+)\]% chance> <when number of \[Cities\] "
                          r"(?:is between \[(\d+)\] and \[(\d+)\]|is more than \[(\d+)\])>")
        covered = {}
        for line in lines:
            p, lo, hi, above = band.search(line).groups()
            self.assertIn(ev.equal(fiestas.RUNG, 0), line)
            self.assertIn(f"<every [{fiestas.CHECK_TURNS}] turns> <for [Major] Civilizations>", line)
            for cities in range(int(lo) if lo else int(above) + 1, (int(hi) if hi else int(above) + 5) + 1):
                covered[cities] = int(p)
        self.assertIsNotNone(band.search(lines[-1]).group(4))  # the last band holds for any larger empire
        self.assertEqual(int(band.search(lines[-1]).group(1)), 100)
        for cities, p in covered.items():
            self.assertEqual(p, round(100 * (1 - (1 - 3 / 30) ** cities)), cities)
        self.assertEqual(min(covered), 1)  # no city, no fiesta
        self.assertEqual(sorted(covered), list(range(1, max(covered) + 1)))  # contiguous

    def test_the_built_numbers(self):
        c = play.load(countries.COUNTRIES["es"])["summary"]["fiesta_chain"]
        self.assertEqual(c["success_pct"]["national"], round(100 * c["regional_with_state"] / c["regional"]))
        self.assertEqual(c["success_pct"]["international"], round(100 * c["international"] / c["state"]))
        q = c["municipalities_with_regional"] / c["municipalities"]
        by_cities = {lo: p for p, lo, _ in fiestas.bands(c)}
        for n in (1, 2, 3, 4, 10):
            self.assertEqual(by_cities[n], round(100 * (1 - (1 - q) ** n)), n)
        self.assertIn("euskadi", c["without"])

    def test_check(self):
        c = chain_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fiestas.check(tmp), [])
            path = Path(tmp) / "unciv.json"
            path.write_text(json.dumps({"summary": {"fiesta_chain": c}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "PASS")
            path.write_text(json.dumps({"summary": {"fiesta_chain": {**c, "success_pct": {"national": 10, "international": 25}}}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "FAIL")
            path.write_text(json.dumps({"summary": {}}))
            self.assertEqual(fiestas.check(tmp)[0][0], "FAIL")


SET = re.compile(r"^Set \[([^\]]+)\] to \[")
NAMED = re.compile(r"<when number of \[([^\[\]]+)\] is|\[\[([^\[\]]+)\] [-+] \d+\]")
TRIGGER = re.compile(r"Triggers a \[([^\]]+)\] event")


class EventGraphTest(unittest.TestCase):
    """The events of the built mod hang together: every trigger names an event, every state is a hidden stockpile, and
    no chain can stall."""

    @classmethod
    def setUpClass(cls):
        cls.summary = play.load(countries.COUNTRIES["es"])["summary"]
        cls.events = {e["name"]: e for e in play.events_json(cls.summary)}
        cls.globals = play.global_uniques_json(cls.summary)["uniques"]
        cls.resources = {r["name"]: r for r in play.tile_resources_json()}
        cls.stockpiles = {r["name"] for f in play.EVENT_FEATURES for r in f.resources()}
        cls.choice_lines = [u for e in cls.events.values() for c in e["choices"] for u in c["uniques"]]

    def test_every_trigger_names_an_event(self):
        for line in self.globals + self.choice_lines:
            for name in TRIGGER.findall(line):
                self.assertIn(name, self.events, line)
        triggered = {n for line in self.globals for n in TRIGGER.findall(line)}
        self.assertEqual(triggered, set(self.events))  # and every event has a way in

    def test_every_state_is_a_declared_hidden_stockpile(self):
        # the fire's 3, the fiestas' 3, the drought's 5, the blackout's 2, the strike's, the earthquake's and the storm's 1
        self.assertEqual(len(self.stockpiles), 16)
        used = set()
        for line in self.globals + self.choice_lines:
            if m := SET.match(line):
                used.add(m.group(1))
                self.assertTrue(line.endswith("<hidden from users>"), line)
            for a, b in NAMED.findall(line):
                if (a or b) not in ("turns", "Cities"):
                    used.add(a or b)
                    self.assertTrue(line.endswith("<hidden from users>"), line)  # no state name on screen
        self.assertEqual(used, self.stockpiles)
        for name in self.stockpiles:
            self.assertEqual(set(self.resources[name]["uniques"]), set(ev.STOCKPILE_UNIQUES), name)
            self.assertEqual(self.resources[name]["terrainsCanBeFoundOn"], [])

    def test_due_events_always_offer_a_choice_and_every_choice_clears_the_due(self):
        due = [line for line in self.globals if "is more than [0]>" in line and "[turns] is more than [[" in line
               and ev.MAJOR in line]  # the alerts' locks read a stockpile too, but they are not a due event
        self.assertEqual(len(due), 5)  # the aftermath, the forest, the ruling, the drought and the blackout
        for line in due:
            self.assertIn("<for [Major] Civilizations>", line)
            self.assertTrue(line.endswith("<hidden from users>"))
            (event,) = TRIGGER.findall(line)
            stock = re.search(r"<when number of \[([^\]]+)\] is more than \[0\]>", line).group(1)
            self.assertIn(f"<when number of [turns] is more than [[{stock}] - 1]>", line)
            choices = self.events[event]["choices"]
            self.assertTrue(any(not any(u.startswith("Only available") for u in c["uniques"]) for c in choices), event)
            for c in choices:
                self.assertIn(ev.set_line(stock, 0), c["uniques"], (event, c["text"]))

    def test_the_ruling_offers_its_first_choice_with_the_chances_first(self):
        ruling = self.events[fiestas.RULING]
        self.assertEqual(ruling["uniques"], [ev.FIRST_CHOICE])
        chances = [bool(re.search(r"<with \[\d+\]% chance>", " ".join(c["uniques"]))) for c in ruling["choices"]]
        self.assertEqual(chances, [True, True, False])
        pct = self.summary["fiesta_chain"]["success_pct"]
        self.assertIn(f"<with [{pct['national']}]% chance>", ruling["choices"][0]["uniques"][0])
        self.assertIn(f"<with [{pct['international']}]% chance>", ruling["choices"][1]["uniques"][0])

    def test_culture_follows_the_rung(self):
        culture = [line for line in self.globals if "Culture] [in capital]" in line]
        total = {rung: sum(int(re.match(r"\[\+(\d+) Culture\]", line).group(1)) for line in culture
                           if rung > int(re.search(r"is more than \[(\d+)\]", line).group(1)))
                 for rung in range(4)}
        self.assertEqual(total, {0: 0, 1: 1, 2: 2, 3: 4})

    def test_the_fire_lines_are_mains_plus_the_aftermath(self):
        (event,) = fire.events_json(fire_summary())
        for choice in event["choices"]:
            self.assertEqual(choice["uniques"][-1], ev.due_in(fire.AFTERMATH_DUE, 1))

    def test_every_text_has_its_spanish_once_without_brackets_or_years(self):
        spanish = play.translations(self.summary, "es")
        texts = [t for f in play.EVENT_FEATURES for k in f.TEXT_KEYS for t in self.summary[k]["texts"].values()]
        english = {e["text"] for e in self.events.values()} | {c["text"] for e in self.events.values() for c in e["choices"]}
        english |= {p["text"] for e in self.events.values() for c in e["choices"] for p in c.get("civilopediaText", [])}
        english |= {p["text"] for p in play.global_uniques_json(self.summary)["civilopediaText"]}
        self.assertLessEqual(english, set(spanish))
        for t in texts:
            self.assertEqual(spanish[t["en"]], t["es"])
            for s in (t["en"], t["es"]):
                self.assertIsNone(re.search(r"[\[\]{}]", s), s)
                self.assertIsNone(re.search(r"\b(1[89]|20)\d\d\b", s), s)  # Unciv would write a year as 2.016
        keys = [line.split(" = ", 1)[0] for line in unciv.properties(spanish).splitlines()]
        for t in texts:
            self.assertEqual(keys.count(t["en"]), 1, t["en"])


class PageAndReadmeTest(unittest.TestCase):
    """jugar.html, play.html and the mod's README carry the chains, their data and their conventions."""

    @classmethod
    def setUpClass(cls):
        cls.es = countries.COUNTRIES["es"]
        cls.summary = play.load(cls.es)["summary"]
        cls.pages = {lang: play.page_html(cls.es, cls.summary, lang) for lang in play.PAGES}
        cls.readme = play.readme(cls.es, cls.summary)

    def test_both_languages_have_the_sections_and_the_numbers(self):
        a, c = self.summary["fire_aftermath"], self.summary["fiesta_chain"]
        words = {"es": ("Después del incendio", "<h2>La escalera de las fiestas</h2>", "Orden ICT/851/2019",
                        "artículo 12", "comparación de totales", "Convención:", "883.066", "101.670", "58,8 %", "1162",
                        "8132", "10 %", "35 %", "Illes Balears, País Vasco, Ceuta y Melilla", "el EFFIS cartografió",
                        "unas 30 ha o más", "no tiene una repoblación pendiente", "no es una tasa anual",
                        "fecha de actualización 2026-11-26", "2020, Asturias", "2018, Canarias", "2024, País Vasco"),
                 "en": ("After the fire", "<h2>The fiestas ladder</h2>", "Orden ICT/851/2019", "article 12",
                        "compares totals", "Convention:", "883,066", "101,670", "58.8%", "1,162", "8,132", "10%", "35%",
                        "Balearic Islands, Basque Country, Ceuta and Melilla", "EFFIS mapped", "about 30 ha or more",
                        "has no planting pending", "not a yearly rate", "updated 2026-11-26", "2020, Asturias",
                        "2018, Canary Islands", "2024, Basque Country")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())  # the template wraps its lines anywhere
            for needle in (*words[lang], play.FIESTA_SHOT[lang][0], f"{c['promotions']['min_years']} ",
                           f"{a['years'][0]}"):
                self.assertIn(needle, page, (lang, needle))
            self.assertNotIn("weight", page.split("After the fire")[-1] if lang == "en" else "")
            self.assertNotIn("Sucesos encadenados:", page)
        for needle in ("### Después del incendio", "### After the fire", "### La escalera de las fiestas",
                       "### The fiestas ladder", "| 2022 | 315.705 | 10.002 |", "| 2022 | 315,705 | 10,002 |",
                       # the provinces with a planting figure each year: Andalucía 2016 counts only Sevilla
                       "| 2016 | 52.730 | 6669 | 4210 | 2459 | 27 de 50 |", "| 2016 | 52,730 | 6,669 | 4,210 | 2,459 | 27 of 50 |",
                       "2022, Andalucía, Aragón e Illes Balears", "2022, Andalusia, Aragon and Balearic Islands",
                       "2016, Aragón, Illes Balears, Castilla-La Mancha, Comunitat Valenciana y Región de Murcia"):
            self.assertIn(needle, self.readme)
        self.assertNotIn("$", self.readme)

    def test_the_2020_note_matches_the_sheet(self):
        """The page's 2020 sentence: the sheet's total row adds MITECO's estimate for Asturias, whose row is empty, to
        the protective and productive planting; Spain's figures are the provinces' sum, without it."""
        (y2020,) = [r for r in self.summary["fire_aftermath"]["by_year"] if r["year"] == 2020]
        off = y2020["rows_minus_total"]
        self.assertEqual(round(-(off["protective_ha"] + off["productive_ha"]), 2), 506.80)
        self.assertEqual(off["total_ha"], -506.80)
        self.assertIn("03", y2020["unreported"])
        self.assertIn("506,80 ha", self.pages["es"])
        self.assertIn("506.80 ha", self.pages["en"])

    def test_the_licence_credits_the_new_sources(self):
        for name in ("Estadística anual de proyectos y actuaciones forestales", "Secretaría", "autonomous communities",
                     "INPRO"):
            self.assertIn(name, play.LICENSE)

    def test_the_rogation_on_the_page_and_the_readme(self):
        r = self.summary["drought"]["rogation"]
        top = r["top"][0]
        words = {"es": ("Sacar el santo en rogativa", "33 %", "pagas cultura, 10 antes de la Edad Media",
                        f"{r['places']} lugares, de {r['first_year']} a {r['last_year']}", "2824 registros",
                        "no si llovió después", f"<td>{top['place']}</td><td>{top['province']}</td>",
                        "10.1038/s41597-021-00952-5", "<details>", "el CSIC y otros centros",
                        "las rogativas, de INPRO (Domínguez-Castro y otros, 2021, CC0)"),
                 "en": ("Carry the saint out to pray for rain", "33%", "you pay culture, 10 before the Medieval era",
                        f"{r['places']} places, from {r['first_year']} to {r['last_year']}", "2,824 records",
                        "not whether it rained after them", f"<td>{top['place']}</td><td>{top['province']}</td>",
                        "10.1038/s41597-021-00952-5", "<details>", "the CSIC and other centres",
                        "the rogations from INPRO (Domínguez-Castro and others, 2021, CC0)")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())
            for needle in words[lang]:
                self.assertIn(needle, page, (lang, needle))
        readme = " ".join(self.readme.split())
        for needle in ("sacar el santo en rogativa", "carrying the saint out to pray for rain", "2824 registros",
                       "2,824 records", "| Lugar | Provincia | Registros |", "| Place | Province | Records |",
                       f"| {top['place']} | {top['province']} | {top['records']} |",
                       "Domínguez-Castro y otros, de la Universidad de Zaragoza, el CSIC y otros centros",
                       "Domínguez-Castro and others, of the University of Zaragoza, the CSIC and other centres",
                       "INPRO dice cuándo se hicieron las rogativas", "INPRO records when the rogations were held"):
            self.assertIn(needle, readme)

    def test_the_droughts_ai_odds_on_the_page(self):
        """The AI's odds at a drought warning come from its weights (A228, E528): no "2 in 3" for the dam once the
        rogation is on offer, and the page says the drought then finds it prepared less often."""
        rows = {"es": ("<td>Embalse</td><td class=n>67 %</td><td class=n>—</td><td class=n>—</td>"
                       "<td class=n>33 %</td><td class=n>67 %</td>",
                       "<td>Embalse y rogativa</td><td class=n>50 %</td><td class=n>—</td><td class=n>25 %</td>"
                       "<td class=n>25 %</td><td class=n>58 %</td>",
                       "<td>Embalse, desaladora y rogativa</td><td class=n>33 %</td><td class=n>33 %</td>"
                       "<td class=n>17 %</td><td class=n>17 %</td><td class=n>72 %</td>",
                       "preparada un 58 % de las veces en vez de un 67 %", "pesan un 100 % más"),
                "en": ("<td>Dam and rogation</td><td class=n>50%</td><td class=n>—</td><td class=n>25%</td>"
                       "<td class=n>25%</td><td class=n>58%</td>",
                       "<td>Dam and desalination plant</td><td class=n>40%</td><td class=n>40%</td>"
                       "<td class=n>—</td><td class=n>20%</td><td class=n>80%</td>",
                       "prepared 58% of the time instead of 67%", "weigh 100% more")}
        for lang, page in self.pages.items():
            page = " ".join(page.split())
            for needle in rows[lang]:
                self.assertIn(needle, page, (lang, needle))
            # The dam's old 2 in 3, false with the rogation, read in the drought's section only: the raids and the
            # blackout keep sentences of their own that start the same.
            drought = page.split("<h2>Sequía</h2>" if lang == "es" else "<h2>Drought</h2>")[1].split("<h2>")[0]
            self.assertNotIn("no llega otro aviso. Si puede pagar, la IA paga", drought)
            self.assertNotIn("no other warning comes. When it can pay, the AI pays", drought)
        self.assertNotIn("drought_ai", self.readme)

    def test_no_percentage_wraps_on_the_spanish_page(self):
        """A no-break space joins every Spanish number to its % (on a phone «35,9 %» split across two lines)."""
        page = self.pages["es"]
        self.assertNotRegex(page, r"\d[ \n]+%")
        self.assertIn(f"un 35,9{play.NBSP_PCT} de sus años", " ".join(page.replace(play.NBSP_PCT, "<nbsp>").split())
                      .replace("<nbsp>", play.NBSP_PCT))


class RepoblacionesTest(unittest.TestCase):
    """pipeline/sources/es/repoblaciones.py: sheet 1 of the AEF's planting workbooks, by province."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def read(self, rows: list, year: int = 2019, name: str = "1. RESUMEN REPOBLACIONES") -> tuple[dict, dict]:
        return R.year_table(year, book(self.tmp / "t.xlsx", {"0. INFO": [["x"]], name: rows}))

    def test_both_column_orders_and_both_spellings_give_the_same_figures(self):
        rows = [("Galicia", "Ourense", "4", ("10", "5"), ("2", "1")), (None, "A Coruña", None, ("1", None), (None, "3"))]
        a = self.read(aef_sheet(rows), 2016)
        b = self.read(aef_sheet(rows, protective_first=True), 2019)
        c = self.read(aef_sheet(rows, new=True), 2022, "1. RESUMEN REPOBLACIONES 2024")
        self.assertEqual(a, b)
        self.assertEqual(a, c)
        spain, provinces = a
        self.assertEqual(provinces["32"], {"protective_ha": 3.0, "productive_ha": 15.0, "farmland_ha": 4.0,
                                           "total_ha": 22.0, "second_ha": 6.0, "first_ha": 12.0, "replacement_ha": None,
                                           "replacement_forest_ha": None})
        self.assertEqual((provinces["15"]["first_ha"], provinces["15"]["second_ha"], provinces["15"]["farmland_ha"]),
                         (1.0, 3.0, 0.0))  # an empty cell in a row with figures is zero, as the sheet's total counts it
        self.assertEqual((spain["protective_ha"], spain["productive_ha"], spain["total_ha"], spain["second_ha"]),
                         (6.0, 16.0, 26.0, 9.0))

    def test_an_empty_row_is_unreported_and_a_zero_row_is_a_figure(self):
        rows = [("Asturias", "Asturias", None, (None, None), (None, None)),
                ("Illes Balears", "Baleares", "0", ("0", "0"), ("0", "0")),
                ("Galicia", "Lugo", None, ("5", None), (None, None))]
        spain, provinces = self.read(aef_sheet(rows, marras=[("Galicia", "Lugo", "2")]))
        self.assertIsNone(provinces["33"])
        self.assertEqual(provinces["07"]["total_ha"], 0.0)
        self.assertEqual(provinces["27"]["replacement_ha"], 2.0)
        self.assertNotIn("29", provinces)  # no row: no figure, never 0
        self.assertEqual(spain["replacement_ha"], 2.0)
        # Asturias (03) has only an empty row; the communities with no row at all are unreported too, Ceuta and
        # Melilla never (the statistic leaves them out).
        self.assertIn("03", spain["unreported"])
        self.assertNotIn("04", spain["unreported"])
        self.assertNotIn("12", spain["unreported"])
        self.assertFalse({"18", "19"} & set(spain["unreported"]))
        self.assertEqual(len(spain["unreported"]), 15)

    def test_no_split_where_the_sheet_writes_an_ellipsis(self):
        rows = [("País Vasco", "Bizkaia", None, ("…", "…"), ("…", "…")), (None, "Gipuzkoa", None, ("5", "5"), ("…", "…")),
                ("Galicia", "Lugo", None, ("5", "1"), (None, None))]
        sheet = aef_sheet(rows, new=True)
        bizkaia = next(r for r in sheet if len(r) > 1 and r[1] == "Bizkaia")
        total = next(r for r in sheet if r and r[0] == "Total general")
        bizkaia[5], bizkaia[8], bizkaia[9] = "8", "2", "10"  # its totals by aim, as País Vasco 2024 gives them
        total[5], total[8], total[9] = str(float(total[5]) + 8), str(float(total[8]) + 2), str(float(total[9]) + 10)
        spain, provinces = self.read(sheet, 2024)
        self.assertEqual((provinces["48"]["productive_ha"], provinces["48"]["protective_ha"]), (8.0, 2.0))
        self.assertEqual((provinces["48"]["first_ha"], provinces["48"]["second_ha"]), (None, None))
        self.assertEqual((provinces["20"]["first_ha"], provinces["20"]["second_ha"]), (None, None))
        self.assertEqual(spain["no_split"], ["16"])
        self.assertEqual((spain["second_ha"], spain["productive_ha"]), (1.0, 24.0))  # only the provinces with a split

    def test_older_spellings_and_an_unknown_province(self):
        names = {"Girona": "17", "Lleida": "25", "Araba": "01", "S.C. Tenerife": "38", "huelva": "21", "Gerona": "17"}
        for name, code in names.items():
            self.assertEqual(R.PROVINCE_CODES[name], code)
        rows = [("Canarias", "S.C. Tenerife", None, ("1", None), (None, None))]
        self.assertIn("38", self.read(aef_sheet(rows))[1])
        with self.assertRaisesRegex(RuntimeError, "unknown province 'Atlántida'"):
            self.read(aef_sheet([("X", "Atlántida", None, ("1", None), (None, None))]))

    def test_a_total_row_off_by_more_than_a_hectare_fails_unless_explained(self):
        rows = [("Galicia", "Lugo", None, ("10", None), ("5", None))]
        with self.assertRaisesRegex(RuntimeError, "minus the total row"):
            self.read(aef_sheet(rows, off={"total_ha": 3.0}))
        self.assertEqual(self.read(aef_sheet(rows, off={"total_ha": 0.9}))[0]["total_ha"], 15.0)  # rounding
        with mock.patch.dict(R.EXPLAINED, {2019: "a note"}):
            spain, _ = self.read(aef_sheet(rows, off={"total_ha": 3.0, "replacement_ha": 2.0},
                                           marras=[("Galicia", "Lugo", "1")]))
            self.assertEqual(spain["rows_minus_total"], {"total_ha": -3.0, "replacement_ha": -2.0,
                                                         "replacement_forest_ha": -2.0})
            self.assertEqual(spain["total_ha"], 15.0)  # the provinces' sum, never the sheet's total
            with self.assertRaisesRegex(RuntimeError, "adds up"):  # a stale explanation fails too
                self.read(aef_sheet(rows))

    def test_the_marras_table_is_read_apart(self):
        rows = [("Galicia", "Lugo", None, ("10", None), (None, None))]
        spain, provinces = self.read(aef_sheet(rows, marras=[("Illes Balears", "Baleares", "14"),
                                                             ("Galicia", "Lugo", "3", "40"), (None, "Granada", "0")]))
        self.assertEqual(provinces["07"], {**dict.fromkeys(R.FIGURES), "replacement_ha": 14.0,
                                           "replacement_forest_ha": 14.0})
        # Lugo's marras: 40 ha on farmland afforestation and 3 on protective planting; only the 3 are on forest.
        self.assertEqual((provinces["27"]["replacement_ha"], provinces["27"]["replacement_forest_ha"],
                          provinces["27"]["total_ha"]), (43.0, 3.0, 10.0))
        self.assertEqual((spain["replacement_ha"], spain["replacement_forest_ha"]), (57.0, 17.0))
        self.assertIn("04", spain["unreported"])  # marras alone is not a planting figure
        self.assertIn("07", spain["unreported_provinces"])

    def test_a_row_whose_total_is_not_its_parts_fails_unless_explained(self):
        rows = [("Galicia", "Lugo", "1", ("10", None), ("5", None))]
        sheet = aef_sheet(rows)
        lugo = next(r for r in sheet if len(r) > 1 and r[1] == "Lugo")
        total = next(r for r in sheet if r and r[0] == "Total")
        lugo[-1], total[-1] = "30", "30"  # 1 + 10 + 5 = 16, not 30; the sheet's total row carries it
        with self.assertRaisesRegex(RuntimeError, "not the sum of its parts"):
            self.read(sheet)
        with mock.patch.dict(R.ROWS_EXPLAINED, {(2019, "27"): "a note"}):
            spain, provinces = self.read(sheet)
            self.assertEqual((spain["row_total_off"], provinces["27"]["total_ha"]), ({"27": 14.0}, 30.0))
            with self.assertRaisesRegex(RuntimeError, "not the sum of its parts"):  # a stale explanation fails too
                self.read(aef_sheet(rows))

    def test_the_provinces_without_a_figure_are_listed(self):
        rows = [("Andalucía", "Sevilla", None, ("1", None), (None, None)), (None, "Cádiz", None, (None, None), (None, None))]
        spain, _ = self.read(aef_sheet(rows))
        self.assertNotIn("01", spain["unreported"])  # Andalucía has Sevilla
        self.assertEqual([c for c in spain["unreported_provinces"] if c in ("04", "11", "14", "18", "21", "23", "29", "41")],
                         ["04", "11", "14", "18", "21", "23", "29"])
        self.assertEqual(len(spain["unreported_provinces"]), 49)
        self.assertFalse({"51", "52"} & set(spain["unreported_provinces"]))

    def test_notes_and_structure(self):
        rows = [("Galicia", "Lugo", None, ("10", None), (None, None))]
        sheet = aef_sheet(rows, total_note="*Revisar: ¿todas o solo 1ª?") + [["Nota: estimación"]]
        self.assertEqual(self.read(sheet)[0]["notes"], ["*Revisar: ¿todas o solo 1ª?", "Nota: estimación"])
        twice = aef_sheet(rows + [(None, "Lugo", None, ("1", None), (None, None))])
        with self.assertRaisesRegex(RuntimeError, "appears twice"):
            self.read(twice)
        after = aef_sheet(rows)
        after.insert(after.index(next(r for r in after if r and r[0] == "Total")) + 1, [None, "Soria", "1"])
        with self.assertRaisesRegex(RuntimeError, "after the final total"):
            self.read(after)
        with self.assertRaisesRegex(RuntimeError, "header rows"):
            self.read([r for r in aef_sheet(rows) if not (r and str(r[0]).startswith("COMUNIDAD"))][:-1])
        bad_sub = aef_sheet(rows)
        bad_sub[4] = [None, None, None, "Total", None, None, None, None, None, None]
        with self.assertRaisesRegex(RuntimeError, "sub-headers"):
            self.read(bad_sub)
        with self.assertRaisesRegex(RuntimeError, "sheets start"):
            self.read(aef_sheet(rows), name="2. REPOBLACIONES PROPIEDAD")

    def test_cell_ha(self):
        self.assertEqual([aef.cell_ha(c) for c in (None, " ", "…", "s.d.", "0", "12.5")], [None, None, None, None, 0.0, 12.5])

    def test_the_vintage_keeps_the_update_date(self):
        self.assertEqual(R.updated({"last_modified": "Thu, 10 Jul 2025 11:48:30 GMT"}, "f"), "2025-07-10")
        with self.assertRaisesRegex(RuntimeError, "update date"):
            R.updated({}, "f")

    def test_the_nine_workbooks(self):
        self.assertEqual(list(R.URLS), list(range(2016, 2025)))
        self.assertEqual(len({url for url, _ in R.URLS.values()}), 9)
        self.assertTrue(all(page.startswith("https://www.miteco.gob.es/") for _, page in R.URLS.values()))


class FiestaPromotionsTest(unittest.TestCase):
    def test_only_pairs_with_two_different_years(self):
        row = lambda cat, name, same="": {"category": cat, "name": name, "municipalities": "", "same_as": same}
        table = [row("internacional", "Semana Santa de A (2026)"), row("nacional", "Semana Santa de A (2001)", "Semana Santa de A (2026)"),
                 row("internacional", "La Magdalena (2010)"), row("nacional", "La Magdalena de C (2010)", "La Magdalena (2010)"),
                 row("internacional", "B, Alicante (1984)"), row("nacional", "Fiesta de", "B, Alicante (1984)"),
                 row("nacional", "Otra (1990)")]
        self.assertEqual(fiestas_source.promotions(table),
                         [{"name": "Semana Santa de A", "national_year": 2001, "international_year": 2026}])


if __name__ == "__main__":
    unittest.main()
