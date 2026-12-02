"""Expeditions (pipeline/build/spain_expediciones.py, DECISIONS E309-E314): the card rules and the deal on a small
made-up map, and the same rules on Spain's built expediciones.json."""

import copy
import json
import re
import unittest
from unittest import mock

from pipeline.build import builders_for
from pipeline.build import spain_expediciones as X
from pipeline.core.paths import ROOT
from pipeline.sources import sources_for

DATA = ROOT / "sites" / "es" / "data"


def fixture() -> X.Inputs:
    """A 12×10 grid: province 0 (cells 0-29) and 1 (30-59) in community 01, province 2 (60-99) in 02, province 3
    (100-104) in 03, too small for cards of its own; the rest water. Each 5 cells are one municipality."""
    size = 120
    owner = [0] * 30 + [1] * 30 + [2] * 40 + [3] * 5 + [-1] * 15
    county = [c // 5 if owner[c] >= 0 else -1 for c in range(size)]
    states = [{"fips": f"{p:02d}", "community": {"code": code}} for p, code in enumerate(["01", "01", "02", "03"])]
    world = {"grid": {"radius": 5.773502691896258, "cols": 12, "rows": 10}, "owner": owner, "county": county,
             "counties": [{"geoid": f"{k:05d}", "name": f"M{k}"} for k in range(21)],
             "states": [{"fips": s["fips"], "name": f"P{p}"} for p, s in enumerate(states)]}
    people = [2000 if o >= 0 else None for o in owner]
    people[12] = 10  # a village under the floor…
    land = lambda v: [v(c) if owner[c] >= 0 else None for c in range(size)]
    income = land(lambda c: 10000 + c)
    income[12] = 99999  # …whose rate would top the floor lens
    lenses = [
        {"id": "income", "higher_is": "good", "national": 15000, "source": "ine_adrh", "values": income},
        {"id": "density", "higher_is": "neutral", "national": 90, "source": "ine_padron",
         "values": land(lambda c: 50 if c in (40, 41) else 10 + c % 7)},
        # waiting days by province: the whole of province 2 is lowest
        {"id": "surgery_wait", "higher_is": "bad", "national": 100, "source": "sisle_listas_espera",
         "values": land(lambda c: [120, 130, 90, 80][owner[c]])},
        {"id": "forest", "higher_is": "neutral", "national": 0.2, "source": "corine", "values": land(lambda c: 0.5)},
        {"id": "crime", "higher_is": "bad", "national": 50, "source": "balance_criminalidad", "values": land(lambda c: c)},
    ]
    wonders = {"rules": [{"id": "cathedral", "source": "wikidata_es"}, {"id": "national_park", "source": "oapn_parques"}],
               "wonders": [{"id": "cat-a", "rule": "cathedral", "cell": 3}, {"id": "cat-b", "rule": "cathedral", "cell": 33},
                           {"id": "cat-c", "rule": "cathedral", "cell": 70}, {"id": "pn-x", "rule": "national_park", "cell": 90},
                           {"id": "cat-d", "rule": "cathedral", "cell": 20}]}
    novedades = [{"id": "padron-2025", "source": "ine_padron", "states": [1], "lines": [{"text": "x", "cells": [5]}]},
                 {"id": "pib-2024", "source": "ine_pib", "lines": [{"text": "Spain"}, {"text": "y", "states": [2]}]},
                 {"id": "nowhere", "source": "ine_pib", "lines": [{"text": "z"}]}]
    return X.Inputs(lenses=lenses, world=world, states=states, people=people, wonders=wonders, novedades=novedades)


SOURCES = {"ine_adrh": "INE 2024", "ine_padron": "INE Padrón, 1 de enero de 2025", "sisle_listas_espera": "31-12-2025",
           "corine": "CORINE Land Cover 2018", "wikidata_es": "Wikidata, 2026-11-26", "oapn_parques": "OAPN 2025",
           "ine_pib": "INE 2024"}


def quip(**over):
    q = {"id": "q1", "advisor": "land", "text": {"es": "Aquí llueve.", "en": "It rains here."}, "lens": None,
         "cells": [61], "states": [], "cell": 61, "value": None, "source": "corine"}
    return q | over


class FixtureCardsTest(unittest.TestCase):
    def setUp(self):
        self.ctx = fixture()
        self.doc, self.skipped = X.expediciones(self.ctx)
        self.lens = {c["id"]: c for c in self.doc["piles"]["lens"]}

    def test_the_floor_keeps_a_village_off_a_rate_and_the_hex_value_is_the_maps(self):
        c = self.lens["income.max.es"]
        self.assertEqual((c["value"], c["cells"], c["cell"], c["floor"]), (10104, [104], 104, True))
        self.assertNotIn(12, [x for card in self.lens.values() for x in card.get("cells", [])])

    def test_direction_scopes_and_deny(self):
        self.assertNotIn("income.min.es", self.lens)  # a good lens: only its max
        self.assertNotIn("surgery_wait.max.es", self.lens)  # a bad lens: only its min
        self.assertFalse([c for c in self.lens.values() if c["lens"] == "crime"])
        self.assertEqual({c["scope"] for c in self.lens.values()}, {"es", "01", "02"})  # community 03 is too small
        self.assertTrue(X.denied("apellido_frecuente") and X.denied("crime") and not X.denied("income"))
        self.assertGreater(self.skipped["small region"], 0)

    def test_ties_name_municipalities_or_whole_provinces_or_nothing(self):
        dens = self.lens["density.max.es"]
        self.assertEqual((dens["cells"], dens["value"]), ([40, 41], 50))  # one municipality, two hexes
        self.assertIn(dens["cell"], (40, 41))
        wait = self.lens["surgery_wait.min.es"]
        self.assertEqual((wait["cells"], wait["value"]), ([100, 101, 102, 103, 104], 80))  # one municipality's hexes
        self.assertEqual(self.lens["surgery_wait.min.01"]["states"], [0])  # six municipalities: the whole province
        self.assertNotIn("surgery_wait.min.02", self.lens)  # community 02 is one province: the whole pool ties

        self.assertFalse([c for c in self.lens.values() if c["lens"] == "forest"])  # every hex ties: the whole pool
        self.assertGreater(self.skipped["whole pool"], 0)
        self.assertNotIn("density.max.01", self.lens)  # the same place as Spain's card
        self.assertGreater(self.skipped["same as Spain"], 0)

    def test_wonders_and_novedades_with_a_mark(self):
        piles = self.doc["piles"]
        self.assertEqual(sorted(c["id"] for c in piles["wonder"]), ["cat-a", "cat-b", "cat-c", "cat-d", "pn-x"])
        nov = {c["id"]: c for c in piles["novedad"]}
        self.assertEqual(set(nov), {"padron-2025", "pib-2024"})  # "nowhere" has no mark
        self.assertEqual(nov["padron-2025"]["line"], None)
        self.assertEqual(self.ctx.owner[nov["padron-2025"]["cell"]], 1)
        self.assertEqual((nov["pib-2024"]["line"], self.ctx.owner[nov["pib-2024"]["cell"]]), (1, 2))

    def test_the_fixture_passes_its_checks(self):
        self.assertEqual(X.problems(self.ctx, self.doc, SOURCES), [])

    def test_checks_catch_a_wrong_card(self):
        def broken(change):
            doc = copy.deepcopy(self.doc)
            change(doc)
            return X.problems(self.ctx, doc, SOURCES)

        first = lambda d, i: next(c for c in d["piles"]["lens"] if c["id"] == i)
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(value=1)))
        self.assertTrue(broken(lambda d: first(d, "income.max.es").update(ext="min")))
        self.assertTrue(broken(lambda d: first(d, "density.max.es").update(cells=[40])))
        self.assertTrue(broken(lambda d: first(d, "density.max.es").update(scope="03")))
        self.assertTrue(broken(lambda d: d["piles"]["lens"].append(dict(first(d, "density.max.es"), id="dup"))))
        self.assertTrue(broken(lambda d: d["order"].pop()))
        self.assertTrue([b for b in X.problems(self.ctx, self.doc, SOURCES | {"ine_adrh": "INE"}) if "vintage" in b])
        self.assertTrue([b for b in X.problems(self.ctx, self.doc, {}) if "not in sources.json" in b])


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
        self.assertNotIn("quip", slots)  # no quips, no quip slot
        self.assertEqual(kinds, [slots[k % len(slots)] for k in range(len(kinds))])
        again, _ = X.expediciones(fixture())
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.doc, sort_keys=True))

    def test_a_new_card_keeps_the_others_in_their_order(self):
        pile = self.doc["piles"]["wonder"]
        more = X.hash_order(pile + [{"id": "cat-z", "cell": 50}])
        self.assertEqual([c for c in more if c["id"] != "cat-z"], pile)

    def test_a_provider_quip_adds_the_quip_slot(self):
        doc, _ = X.expediciones(self.ctx, providers=[lambda ctx: [quip()]])
        self.assertIn("quip", doc["pattern"])
        self.assertEqual(doc["piles"]["quip"][0]["text"], {"es": "Aquí llueve.", "en": "It rains here."})
        self.assertIn([X.KINDS.index("quip"), 0], doc["order"])
        self.assertEqual(X.problems(self.ctx, doc, SOURCES), [])


class QuipTest(unittest.TestCase):
    def test_validate_quip(self):
        ctx = fixture()
        self.assertEqual(X.validate_quip(quip(), ctx), [])
        for bad in (quip(advisor=None), quip(advisor="jester"), quip(text={"es": "solo"}), quip(source=""),
                    quip(cells=[], states=[]), quip(cell=None), quip(cell=110), quip(extra=1)):
            self.assertTrue(X.validate_quip(bad, ctx), bad)
        with self.assertRaises(ValueError):
            X.quip_cards(ctx, providers=[lambda c: [quip(source=None)]])

    def test_every_advisor_has_a_role_in_both_languages(self):
        for lang in ("es", "en"):
            text = (ROOT / "web" / "js" / "i18n" / lang / "advisors.js").read_text(encoding="utf-8")
            roles = set(re.findall(r'"adv\.([a-z]+)\.role"', text))
            self.assertLessEqual(set(X.ADVISORS), roles, lang)


class RulesTest(unittest.TestCase):
    def test_allowlist_follows_the_direction_rule_and_never_meets_deny(self):
        lenses = {l["id"]: l for l in json.loads((DATA / "lenses.json").read_text(encoding="utf-8"))["lenses"]}
        for lens_id, (ends, _) in X.LENS_CARDS.items():
            self.assertFalse(X.denied(lens_id), lens_id)
            self.assertIn(lens_id, lenses)
            self.assertIsNotNone(lenses[lens_id].get("national"), lens_id)
            want = {"good": {"max"}, "bad": {"min"}}.get(lenses[lens_id].get("higher_is"))
            if want:
                self.assertEqual(set(ends), want, lens_id)

    def test_spain_only(self):
        self.assertNotIn("spain_expediciones", builders_for("us"))
        self.assertIn("spain_expediciones", builders_for("es"))

    def test_every_wonder_rule_has_a_source(self):
        from pipeline.build.spain_wonders import RULE_SOURCE, RULES

        ids = {s.id for s in sources_for("es")}
        self.assertEqual(set(RULE_SOURCE), {r["id"] for r in RULES})
        self.assertLessEqual(set(RULE_SOURCE.values()), ids)


@unittest.skipUnless((DATA / f"{X.FILE}.json").exists(), "expediciones.json not built")
class SpainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        read = lambda n: json.loads((DATA / n).read_text(encoding="utf-8"))
        cls.ctx = X.inputs_from(read)
        cls.doc = read(f"{X.FILE}.json")
        cls.sources = {s["id"]: s.get("vintage") for s in read("sources.json")}

    def test_spain_passes_every_rule(self):
        self.assertEqual(X.problems(self.ctx, self.doc, self.sources), [])

    def test_the_file_is_what_the_builder_makes_now(self):
        again, _ = X.expediciones(self.ctx)
        self.assertEqual(json.loads(json.dumps(again)), self.doc)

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
        self.assertFalse({"18", "19"} & {c["scope"] for c in piles["lens"]})  # Ceuta and Melilla: Spain scope only
        lens = {c["id"]: c for c in piles["lens"]}
        names = lambda c: {self.ctx.world["counties"][self.ctx.world["county"][x]]["name"] for x in c["cells"]}
        self.assertEqual(names(lens["income.max.es"]), {"Boadilla del Monte"})
        self.assertEqual(names(lens["bars.max.es"]), {"La Alberca"})  # with the floor (without it, Fanlo)
        self.assertEqual(names(lens["density.max.es"]), {"Barcelona"})


if __name__ == "__main__":
    unittest.main()
