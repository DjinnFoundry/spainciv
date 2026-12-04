"""Expeditions (pipeline/build/spain_expediciones.py, DECISIONS E309-E363): the card rules and the deal on a small
made-up map, and the same rules on Spain's built expediciones.json, against the units' source figures."""

import copy
import json
import unittest

from pipeline.build import builders_for
from pipeline.build import spain_expediciones as X
from pipeline.build import spain_lens_units as U
from pipeline.core import store
from pipeline.core.paths import ROOT
from pipeline.sources import sources_for

DATA = ROOT / "sites" / "es" / "data"
INTERIM = ROOT / "data" / "interim" / "es"

# Lenses that never give a card (E310 (1)): stigma (crime), a group by origin or faith, party politics, the
# worst-reading end of public debt, lenses an extension rewrites at runtime (elections, the month of the labour
# lenses), the surnames, the fauna (every hex ties), centenarians (a rate drawn towards Spain's: no unit figure),
# the hunting lenses (blank provinces in most scopes, E447), strikes (a card about a province's strikes reads as a
# judgement of the place, DECISIONS E423) and inventions (an extension rewrites the lens at runtime, and a province at
# either end is small-number noise, E583).
NEVER = ("crime", "crime_type", "foreign_born", "religious_weddings", "participacion", "fragmentacion", "elecciones",
         "affiliates", "registered_unemployment", "municipal_debt", "debt_years", "oldest_old", "centenarians", "lynx", "bear",
         "wolf", "imperial_eagle", "bearded_vulture", "caza_conejo", "caza_corzo", "caza_jabali", "huelgas",
         "empleo_publico", "patentes",
         # INE counts a dwelling on a communal contract as empty and the Observatorio Vasco de la Vivienda (2023) calls
         # the Lugo and Ourense rates anomalous: the maximum may be an artefact of the source, and a card would state it
         # as a fact (E694)
         "casas_vacias")


def geoid(k: int, owner: list[int]) -> str:
    """Municipality k's code: its province's two digits and three of its own."""
    return f"{owner[5 * k]:02d}{k:03d}"


def fixture() -> X.Inputs:
    """A 12×10 grid: province 0 (cells 0-29) and 1 (30-59) in community 01, province 2 (60-99) in 02, province 3
    (100-104) in 03, too small for cards of its own; the rest water. Each 5 cells are one municipality (k = cell // 5).

    The units' figures make the three traps of a hex ranking:
    * income: hex 7 mixes municipality 1 (its own figure 20,000) with municipality 2 (30,000) and paints 25,000, the
      highest hex; the richest municipality is 2, whose own hexes paint less.
    * home, by province: hex 29, on the border of provinces 0 and 1 (1,500 and 3,000), paints 2,900; province 0's
      figure is 1,500, so the community card is province 1 and never "the hex of" province 0's municipality.
    * tourist homes: municipality 13 (cells 65-69) has 1,500 residents spread over five hexes of 300 each and the top
      rate among municipalities of 1,000 or more; municipality 15 (95 residents) has a higher rate and is left out.
    """
    size = 120
    owner = [0] * 30 + [1] * 30 + [2] * 40 + [3] * 5 + [-1] * 15
    county = [c // 5 if owner[c] >= 0 else -1 for c in range(size)]
    states = [{"fips": f"{p:02d}", "community": {"code": code}} for p, code in enumerate(["01", "01", "02", "03"])]
    counties = [{"geoid": geoid(k, owner), "name": f"M{k}"} for k in range(21)]
    world = {"grid": {"radius": 5.773502691896258, "cols": 12, "rows": 10}, "owner": owner, "county": county,
             "counties": counties, "states": [{"fips": s["fips"], "name": f"P{p}"} for p, s in enumerate(states)]}
    land = lambda v: [v(c) if owner[c] >= 0 else None for c in range(size)]
    g = lambda k: counties[k]["geoid"]

    income_hex = land(lambda c: 10000 + c)
    income_hex[7] = 25000
    home_hex = land(lambda c: [1500, 3000, 2000, 2500][owner[c]])
    home_hex[29] = 2900
    tourist_hex = land(lambda c: 5.0)
    lenses = [
        {"id": "income", "higher_is": "good", "national": 15000, "source": "ine_adrh", "values": income_hex},
        {"id": "home", "higher_is": "neutral", "national": 2300, "source": "mivau_valor_tasado", "values": home_hex},
        {"id": "tourist_homes", "higher_is": "neutral", "national": 7, "source": "ine_viviendas_turisticas",
         "values": tourist_hex},
        {"id": "density", "higher_is": "neutral", "national": 90, "source": "ine_padron",
         "values": land(lambda c: 50 if c in (40, 41) else 10 + c % 7)},
        # waiting days by community: 02 lowest
        {"id": "surgery_wait", "higher_is": "bad", "national": 100, "source": "sisle_listas_espera",
         "values": land(lambda c: [120, 120, 90, 80][owner[c]])},
        {"id": "forest", "higher_is": "neutral", "national": 0.2, "source": "corine", "values": land(lambda c: 0.5)},
        {"id": "crime", "higher_is": "bad", "national": 50, "source": "balance_criminalidad", "values": land(lambda c: c)},
    ]
    income = {g(k): 10000 + 100 * k for k in range(21)} | {g(1): 20000, g(2): 30000}
    tourist = {g(k): 4.0 for k in range(21)} | {g(13): 60.0, g(15): 90.0}
    residents = {g(k): 2000 for k in range(21)} | {g(13): 1500, g(15): 95}
    units = {"year": 2025, "residents": residents,
             "cells": {g(k): list(range(5 * k, 5 * k + 5)) for k in range(21)},
             "lenses": {"income": U.units("municipality", income, 0),
                        "tourist_homes": U.units("municipality", tourist, 1),
                        "home": U.units("province", {"00": 1500, "01": 3000, "02": 2000, "03": 2500}, 0),
                        "surgery_wait": U.units("community", {"01": 120, "02": 90, "03": 80}, 0)}}
    wonders = {"rules": [{"id": "cathedral", "source": "wikidata_es"}, {"id": "national_park", "source": "oapn_parques"}],
               "wonders": [{"id": "cat-a", "rule": "cathedral", "cell": 3}, {"id": "cat-b", "rule": "cathedral", "cell": 33},
                           {"id": "cat-c", "rule": "cathedral", "cell": 70}, {"id": "pn-x", "rule": "national_park", "cell": 90},
                           {"id": "cat-d", "rule": "cathedral", "cell": 20}]}
    novedades = [{"id": "padron-2025", "source": "ine_padron", "states": [1], "lines": [{"text": "x", "cells": [5]}]},
                 {"id": "pib-2024", "source": "ine_pib", "lines": [{"text": "Spain"}, {"text": "y", "states": [2]}]},
                 {"id": "nowhere", "source": "ine_pib", "lines": [{"text": "z"}]}]
    return X.Inputs(lenses=lenses, world=world, states=states, wonders=wonders, novedades=novedades, units=units)


SOURCES = {"ine_adrh": "INE 2024", "ine_padron": "INE Padrón, 1 de enero de 2025", "sisle_listas_espera": "31-12-2025",
           "corine": "CORINE Land Cover 2018", "wikidata_es": "Wikidata, 2026-11-26", "oapn_parques": "OAPN 2025",
           "ine_pib": "INE 2024", "mivau_valor_tasado": "MIVAU, 3.er trimestre de 2025",
           "ine_viviendas_turisticas": "INE, agosto de 2025"}


class FixtureCardsTest(unittest.TestCase):
    def setUp(self):
        self.ctx = fixture()
        self.doc, self.skipped = X.expediciones(self.ctx)
        self.lens = {c["id"]: c for c in self.doc["piles"]["lens"]}

    def test_a_mixed_hex_never_names_its_municipality_the_richest_unit_does(self):
        c = self.lens["income.max.es"]
        self.assertEqual((c["level"], c["units"], c["value"]), ("municipality", ["00002"], 30000))
        self.assertEqual(c["cells"], [10, 11, 12, 13, 14])  # municipality 2's own hexes, not hex 7
        self.assertTrue(c["floor"])

    def test_a_border_hex_on_a_provincial_lens_names_the_province_with_its_figure(self):
        es, region = self.lens["home.max.es"], self.lens.get("home.max.01")
        self.assertEqual((es["level"], es["units"], es["states"], es["value"]), ("province", ["01"], [1], 3000))
        self.assertIsNone(region)  # community 01's top province is Spain's: the same card is not dealt twice
        self.assertFalse([c for c in self.lens.values() if c["lens"] == "home" and c["value"] == 2900])

    def test_the_floor_counts_a_municipalitys_padron_not_its_hexes(self):
        c = self.lens["tourist_homes.max.es"]
        self.assertEqual((c["units"], c["value"]), (["02013"], 60.0))  # 1,500 residents over five hexes of 300
        self.assertNotIn("02015", [u for card in self.lens.values() for u in card.get("units", [])])  # 95 residents

    def test_direction_scopes_and_the_excluded_lenses(self):
        self.assertNotIn("income.min.es", self.lens)  # a good lens: only its max
        self.assertNotIn("surgery_wait.max.es", self.lens)  # a bad lens: only its min
        self.assertFalse([c for c in self.lens.values() if c["lens"] == "crime"])
        self.assertEqual({c["scope"] for c in self.lens.values()}, {"es", "02"})  # 03 is too small; 01 repeats Spain
        self.assertGreater(self.skipped["small region"], 0)

    def test_community_units_only_rank_in_spain(self):
        wait = self.lens["surgery_wait.min.es"]
        self.assertEqual((wait["level"], wait["units"], wait["states"], wait["value"]), ("community", ["03"], [3], 80))
        self.assertFalse([c for c in self.lens.values() if c["lens"] == "surgery_wait" and c["scope"] != "es"])

    def test_hex_lenses_name_hexes_and_ties(self):
        dens = self.lens["density.max.es"]
        self.assertEqual((dens["level"], dens["cells"], dens["value"]), ("hex", [40, 41], 50))  # one municipality
        self.assertIn(dens["cell"], (40, 41))
        self.assertFalse([c for c in self.lens.values() if c["lens"] == "forest"])  # every hex ties: the whole pool
        self.assertGreater(self.skipped["whole pool"], 0)
        self.assertNotIn("density.max.01", self.lens)  # the same place as Spain's card
        self.assertGreater(self.skipped["same as Spain"], 0)

    def test_a_hex_lens_that_leaves_out_a_province_gives_no_card_where_it_lies(self):
        ctx = fixture()
        dens = next(l for l in ctx.lenses if l["id"] == "density")
        dens["outside"] = ["01"]  # province 1 (community 01): its source covers it too thinly to rank
        doc, skipped = X.expediciones(ctx)
        ids = {c["id"] for c in doc["piles"]["lens"] if c["lens"] == "density"}
        self.assertNotIn("density.max.es", ids)  # Spain holds province 1
        self.assertNotIn("density.max.01", ids)
        self.assertEqual(skipped["partial coverage"], 2)  # Spain and 01; community 02 is ranked as before
        self.assertTrue([b for b in X.problems(ctx, self.doc, SOURCES) if "leaves out a province" in b])

    def test_without_the_units_no_unit_card(self):
        ctx = fixture()
        ctx.units = None
        doc, _ = X.expediciones(ctx)
        self.assertEqual({c["level"] for c in doc["piles"]["lens"]}, {"hex"})

    def test_wonders_and_novedades_with_a_mark(self):
        piles = self.doc["piles"]
        self.assertEqual(sorted(c["id"] for c in piles["wonder"]), ["cat-a", "cat-b", "cat-c", "cat-d", "pn-x"])
        nov = {c["id"]: c for c in piles["novedad"]}
        self.assertEqual(set(nov), {"padron-2025", "pib-2024"})  # "nowhere" has no mark
        self.assertEqual(nov["padron-2025"]["line"], None)
        self.assertEqual(self.ctx.owner[nov["padron-2025"]["cell"]], 1)
        self.assertEqual((nov["pib-2024"]["line"], self.ctx.owner[nov["pib-2024"]["cell"]]), (1, 2))
        self.assertEqual(self.doc["floor"], {"residents": X.FLOOR, "source": "ine_padron", "year": 2025})

    def test_the_fixture_passes_its_checks(self):
        self.assertEqual(X.problems(self.ctx, self.doc, SOURCES), [])

    def test_checks_compare_each_card_with_the_figure_of_the_unit_it_names(self):
        def broken(change):
            doc = copy.deepcopy(self.doc)
            change(doc)
            return X.problems(self.ctx, doc, SOURCES)

        first = lambda d, i: next(c for c in d["piles"]["lens"] if c["id"] == i)
        # the old card: the mixed hex's municipality and value
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(units=["00001"], value=25000,
                                                                            cells=[5, 6, 7, 8, 9])))
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(value=29999)))  # not the unit's figure
        self.assertTrue(broken(lambda d: first(d, "home.max.es").update(units=["00"], value=1500, states=[0])))
        self.assertTrue(broken(lambda d: first(d, "tourist_homes.max.es").update(units=["02015"], value=90.0,
                                                                                  cells=[75, 76, 77, 78, 79])))
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(ext="min")))
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(level="hex")))
        self.assertTrue(broken(lambda d: first(d, "density.max.es").update(cells=[40])))
        self.assertTrue(broken(lambda d: first(d, "density.max.es").update(scope="03")))
        self.assertTrue(broken(lambda d: d["piles"]["lens"].append(dict(first(d, "density.max.es"), id="dup"))))
        self.assertTrue(broken(lambda d: d["floor"].update(year=2024)))
        self.assertTrue(broken(lambda d: d["order"].pop()))
        self.assertTrue([b for b in X.problems(self.ctx, self.doc, SOURCES | {"ine_adrh": "INE"}) if "vintage" in b])
        self.assertTrue([b for b in X.problems(self.ctx, self.doc, {}) if "not in sources.json" in b])


class LensUnitsTest(unittest.TestCase):
    def test_take_moves_the_units_out_of_the_lenses(self):
        world = {"counties": ["01001", "01002", "01003"], "owner": [0, 0, 0, -1], "county": [0, 0, 1, -1]}
        weights = [[(0, 50.0)], [(0, 30.0), (2, 1.0)], [(1, 20.0), (2, 4.0)], [(2, 9.0)]]
        lenses = [{"id": "a", "values": [1], "units": U.units("municipality", {"01001": 2.345, "01002": None}, 2)},
                  {"id": "b", "values": [1]}]
        doc = U.take(lenses, world, weights, [100, 50, 7], 2025)
        self.assertEqual(lenses, [{"id": "a", "values": [1]}, {"id": "b", "values": [1]}])
        self.assertEqual(doc["lenses"], {"a": {"level": "municipality", "values": {"01001": 2.35}}})
        # 01003 holds most of no hex: it goes to the land hex with most of its residents (hex 3 is water)
        self.assertEqual(doc["cells"], {"01001": [0, 1], "01002": [2], "01003": [2]})
        self.assertEqual((doc["year"], doc["residents"]), (2025, {"01001": 100, "01002": 50, "01003": 7}))
        with self.assertRaises(ValueError):
            U.units("parish", {}, 0)

    def test_comarca_units_keep_those_on_the_map(self):
        u = U.comarca_units({"2207": 143.24, "2208": 5.0, "5101": 1.0}, {"2207": "La Litera", "2208": "X", "5101": "Ceuta"},
                            {"2207": [9, 4], "5101": [7]}, 1)
        self.assertEqual(u, {"level": "comarca", "values": {"2207": 143.2, "5101": 1.0},
                             "names": {"2207": "La Litera (Huesca)", "5101": "Ceuta"}, "cells": {"2207": [4, 9], "5101": [7]}})


class DealTest(unittest.TestCase):
    def setUp(self):
        self.ctx = fixture()
        self.doc, _ = X.expediciones(self.ctx)

    def cards(self, doc):
        return [doc["piles"][doc["kinds"][k]][i] for k, i in doc["order"]]

    def test_every_card_comes_up_and_no_two_running_in_one_province_round_the_wrap(self):
        cards = self.cards(self.doc)
        provs = [self.ctx.owner[c["cell"]] for c in cards]
        self.assertEqual(len({(k, i) for k, i in self.doc["order"]}), sum(len(p) for p in self.doc["piles"].values()))
        self.assertFalse([k for k in range(len(provs)) if provs[k] == provs[k - 1]])
        self.assertEqual(X.order_problems(self.doc, lambda c: self.ctx.owner[c["cell"]]), [])

    def test_the_deal_follows_the_pattern_and_is_the_same_every_time(self):
        kinds = [self.doc["kinds"][k] for k, _ in self.doc["order"]]
        slots = self.doc["pattern"]
        self.assertEqual(kinds, [slots[k % len(slots)] for k in range(len(kinds))])
        again, _ = X.expediciones(fixture())
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.doc, sort_keys=True))

    def test_a_new_card_keeps_the_others_in_their_order(self):
        pile = self.doc["piles"]["wonder"]
        more = X.hash_order(pile + [{"id": "cat-z", "cell": 50}])
        self.assertEqual([c for c in more if c["id"] != "cat-z"], pile)


class RulesTest(unittest.TestCase):
    def test_allowlist_follows_the_direction_rule_and_leaves_out_the_excluded_lenses(self):
        lenses = {l["id"]: l for l in read_web("lenses.json")["lenses"] + X.lazy_lenses(read_web)}
        self.assertFalse(set(NEVER) & set(X.LENS_CARDS))
        self.assertFalse([l for l in X.LENS_CARDS if l.startswith("apellido")])
        for lens_id, (ends, level) in X.LENS_CARDS.items():
            self.assertIn(level, X.LEVELS, lens_id)
            self.assertIn(lens_id, lenses)
            self.assertIsNotNone(lenses[lens_id].get("national"), lens_id)
            want = {"good": {"max"}, "bad": {"min"}}.get(lenses[lens_id].get("higher_is"))
            if want:
                self.assertEqual(set(ends), want, lens_id)

    def test_lazy_lenses_come_from_their_files_and_take_the_allowlist_rules(self):
        for lens_id, (file, ends, level) in X.LAZY_LENS_CARDS.items():
            self.assertEqual(X.LENS_CARDS[lens_id], (ends, level))
            self.assertIn(file, X.REQUIRES)
            self.assertEqual(read_web(file)["lens"]["id"], lens_id)
            self.assertTrue(read_web(file)["lens"].get("source"), lens_id)

    def test_spain_only(self):
        self.assertNotIn("spain_expediciones", builders_for("us"))
        self.assertIn("spain_expediciones", builders_for("es"))

    def test_every_wonder_rule_has_a_source(self):
        from pipeline.build.spain_wonders import RULE_SOURCE, RULES

        ids = {s.id for s in sources_for("es")}
        self.assertEqual(set(RULE_SOURCE), {r["id"] for r in RULES})
        self.assertLessEqual(set(RULE_SOURCE.values()), ids)


def read_web(name):
    return store.read_web(DATA, name)  # lenses.json with the values of its lens files (DECISIONS A178)


def read_interim(name):
    return json.loads((INTERIM / f"{name}.json").read_text(encoding="utf-8"))["data"]


@unittest.skipUnless((DATA / f"{X.FILE}.json").exists(), "expediciones.json not built")
class SpainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        units = read_interim(U.INTERIM) if (INTERIM / f"{U.INTERIM}.json").exists() else None
        cls.ctx = X.inputs_from(read_web, units)
        cls.doc = read_web(f"{X.FILE}.json")
        cls.sources = {s["id"]: s.get("vintage") for s in read_web("sources.json")}
        cls.lens = {c["id"]: c for c in cls.doc["piles"]["lens"]}

    def test_spain_passes_every_rule(self):
        self.assertEqual(X.problems(self.ctx, self.doc, self.sources), [])

    def test_sources_are_spains_with_a_year(self):
        ids = {s.id for s in sources_for("es")}
        cited = X.card_sources(self.ctx, self.doc)
        self.assertLessEqual(set(cited), ids)
        for src in cited:
            self.assertRegex(self.sources[src], r"\b\d{4}\b", src)

    def test_cards_and_places_on_todays_data(self):
        piles = self.doc["piles"]
        self.assertEqual(len(piles["wonder"]), len(self.ctx.wonders["wonders"]))
        self.assertEqual(len(piles["novedad"]), len(self.ctx.novedades))  # every item has a mark today
        # the bathing-water item, on one of its poor points' hexes (no line: its cells are the item's)
        water = next(c for c in piles["novedad"] if c["id"].startswith("aguas_bano-"))
        item = next(n for n in self.ctx.novedades if n["id"] == water["id"])
        self.assertIn(water["cell"], item["cells"])
        self.assertFalse({"18", "19"} & {c["scope"] for c in piles["lens"]})  # Ceuta and Melilla: Spain scope only
        names = lambda c: {self.ctx.world["counties"][self.ctx.world["county"][x]]["name"] for x in c["cells"]}
        self.assertEqual(names(self.lens["density.max.es"]), {"Barcelona"})
        self.assertEqual({c["level"] for c in piles["lens"]}, set(X.LEVELS))

    def test_the_docs_quote_the_files_counts(self):
        # docs/SPAIN.md «Expeditions» states the deck's size; it goes stale whenever a lens gains or loses cards.
        text = (ROOT / "docs" / "SPAIN.md").read_text(encoding="utf-8")
        para = " ".join(text.split("## Expeditions", 1)[1].split("\n## ", 1)[0].split())
        piles, order = self.doc["piles"], self.doc["order"]
        said = {
            "lenses": rf"highest or lowest value of {len({c['lens'] for c in piles['lens']})} lenses",
            "lens cards": rf"\({len(piles['lens'])} today\)",
            "wonders": rf"every wonder \({len(piles['wonder'])}\)",
            "news": rf"with a place on the map \({len(piles['novedad'])}\)",
            "cycle": rf"{len({tuple(x) for x in order})} distinct findings in a cycle of {len(order)} expeditions",
        }
        for what, pattern in said.items():
            self.assertRegex(para, pattern, what)

    @unittest.skipUnless((INTERIM / f"{U.INTERIM}.json").exists(), "no interim data")
    def test_the_file_is_what_the_builder_makes_now(self):
        again, _ = X.expediciones(self.ctx)
        self.assertEqual(json.loads(json.dumps(again)), self.doc)

    @unittest.skipUnless((INTERIM / "ine_adrh.json").exists(), "no interim data")
    def test_income_cards_quote_the_atlas_figure_of_the_municipality_they_name(self):
        adrh = read_interim("ine_adrh")["municipalities"]
        top = self.lens["income.max.es"]
        self.assertEqual((top["units"], top["value"]), (["28115"], adrh["28115"]["net_per_person"]))  # Pozuelo
        basque = self.lens["income.max.16"]
        self.assertGreaterEqual(basque["value"], adrh["48044"]["net_per_person"])  # Getxo or above
        for c in self.doc["piles"]["lens"]:
            if c["lens"] == "income":
                self.assertEqual([adrh[u]["net_per_person"] for u in c["units"]], [c["value"]] * len(c["units"]), c["id"])

    @unittest.skipUnless((INTERIM / "mivau_valor_tasado.json").exists(), "no interim data")
    def test_home_cards_name_provinces_with_the_ministrys_figure(self):
        provinces = read_interim("mivau_valor_tasado")["provinces"]
        clm = self.lens["home.max.08"]
        self.assertEqual(clm["level"], "province")
        # Guadalajara, not a border hex; the lens keeps whole euros, as the map shows them
        self.assertEqual((clm["units"], clm["value"]), (["19"], round(provinces["19"])))
        for c in self.doc["piles"]["lens"]:
            if c["lens"] == "home":
                self.assertEqual([round(provinces[u]) for u in c["units"]], [c["value"]] * len(c["units"]), c["id"])

    @unittest.skipUnless((INTERIM / "ine_padron.json").exists(), "no interim data")
    def test_the_floor_reads_each_municipalitys_padron(self):
        padron = read_interim("ine_padron")
        pop = lambda g: padron["municipalities"][g]["pop"][str(padron["year"])]
        self.assertEqual(self.doc["floor"]["year"], padron["year"])
        self.assertEqual(self.lens["tourist_homes.max.es"]["units"], ["25025"])  # Naut Aran, 1,900 residents
        for c in self.doc["piles"]["lens"]:
            if c["floor"]:
                self.assertTrue(all(pop(u) >= X.FLOOR for u in c["units"]), c["id"])


if __name__ == "__main__":
    unittest.main()
