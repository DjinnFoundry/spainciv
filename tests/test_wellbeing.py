"""Life satisfaction and trust in others (sources/es/ecv_bienestar.py, build/spain_wellbeing.py; DECISIONS E121)."""

import io
import json
import math
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline import countries
from pipeline.build import spain_wellbeing as sw
from pipeline.core.lang import pick
from pipeline.sources.es import ecv_bienestar as ecv
from pipeline.sources.es.provinces import COMMUNITIES

CODES = list(COMMUNITIES)
REGION = {code: nuts for nuts, code in ecv.NUTS2.items()}


def table_csv(shares: dict[str, float], years=(2024, 2025)) -> str:
    """An INE table as its csv_bdsc export writes it, each place with `shares` (code or "nation" → 0..1) in every year
    of `years`."""
    rows = ["﻿Comunidad autónoma;Periodo;Total"]
    for code, share in shares.items():
        geo = "Total Nacional" if code == ecv.NATION else f"{code} {COMMUNITIES[code][0]}"
        rows += [f"{geo};{y};{share * 100:.1f}".replace(".", ",") for y in years]
    return "\r\n".join(rows) + "\r\n"


def zipped(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def microdata(households: list[tuple[str, str, list[tuple[float, str, str]]]]) -> bytes:
    """datos_2025.zip with its household and personal files: households are (id, DB040, people), a person (PB040,
    score, flag), both measures given the same answer."""
    d = ["DB010,DB020,DB030,DB040,DB040_F"] + [f"2025,ES,{h},{region},1" for h, region, _ in households]
    p = ["PB010,PB020,PB030,PB040,PB040_F,PW010,PW010_F,PW191,PW191_F"]
    for h, _, people in households:
        p += [f"2025,ES,{h}{k + 1:02d},{w},1,{s},{f},{s},{f}" for k, (w, s, f) in enumerate(people)]
    return zipped({
        "ECV_Td_2025.zip": zipped({"CSV/esudb25d.csv": "\n".join(d).encode()}),
        "ECV_Tp_2025.zip": zipped({"CSV/esudb25p.csv": "\n".join(p).encode()}),
        "LeemeECV_2025.txt": b"",
    })


class EstimateTest(unittest.TestCase):
    def test_share_and_variance_with_households_as_clusters(self):
        # Three households, unequal weights, two people in the first. Σw = 10, p = (2 + 3) / 10 = 0.5;
        # z = 2·0.5 + 1·(−0.5) = 0.5, 3·0.5 = 1.5, 4·(−0.5) = −2; V = 3/2 · (0.25 + 2.25 + 4) / 100 = 0.0975.
        e = ecv.estimate([("1", 2.0, 1), ("1", 1.0, 0), ("2", 3.0, 1), ("3", 4.0, 0)])
        self.assertEqual((e["share"], e["n"], e["households"]), (0.5, 4, 3))
        self.assertAlmostEqual(e["se"] ** 2, 0.0975, places=12)
        self.assertAlmostEqual(ecv.Z * e["se"], 1.96 * math.sqrt(0.0975), places=12)

    def test_one_household_is_no_estimate(self):
        with self.assertRaises(ValueError):
            ecv.estimate([("1", 1.0, 1), ("1", 1.0, 0)])

    def test_only_answers_with_flag_1_count(self):
        self.assertEqual([ecv.scored("7", "1"), ecv.scored("6", "1"), ecv.scored("10", "1"), ecv.scored("0", "1")],
                         [1, 0, 1, 0])
        self.assertEqual([ecv.scored("8", "-1"), ecv.scored(" ", "-2"), ecv.scored("", "1"), ecv.scored("9", "-3")],
                         [None, None, None, None])

    def test_every_community_has_one_nuts2_region(self):
        self.assertEqual(sorted(ecv.NUTS2.values()), sorted(CODES))
        self.assertEqual(len(set(ecv.NUTS2)), 19)


class ProcessTest(unittest.TestCase):
    """process() on a datos_2025.zip and two tables written in a temporary folder."""

    @staticmethod
    def households():
        """Two one-person households per community (one answering 7+, weight k + 1, one below, weight 1: a share of
        (k + 1) / (k + 2)), a third household in the first community with a second person who did not answer."""
        out = []
        for k, code in enumerate(CODES):
            out += [(f"{k}1", REGION[code], [(k + 1, "8", "1")]), (f"{k}2", REGION[code], [(1, "3", "1")])]
        out.append(("993", REGION[CODES[0]], [(1, "9", "1"), (50, "9", "-1")]))
        return out

    @classmethod
    def shares(cls) -> dict[str, float]:
        """The share each community and Spain should get from households()."""
        acc: dict[str, list[float]] = {c: [0.0, 0.0] for c in [ecv.NATION, *CODES]}
        for _, region, people in cls.households():
            for w, s, f in people:
                if f == "1":
                    for c in (ecv.NUTS2[region], ecv.NATION):
                        acc[c][0] += w * (int(s) >= ecv.CUT)
                        acc[c][1] += w
        return {c: a / b for c, (a, b) in acc.items()}

    def run_process(self, tables: dict[int, str]) -> dict:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "datos_2025.zip").write_bytes(microdata(self.households()))
            for table, text in tables.items():
                (Path(d) / f"{table}.csv").write_text(text, encoding="utf-8")
            src = ecv.IneEcvBienestar()
            with mock.patch.object(ecv.IneEcvBienestar, "raw_dir", new_callable=mock.PropertyMock,
                                   return_value=Path(d)):
                return src.process()

    def tables(self, shares: dict[str, float], years=(2024, 2025)) -> dict[int, str]:
        return {table: table_csv(shares, years) for table, _ in ecv.TABLES.values()}

    def test_the_interim_has_each_measure_by_community_with_its_sample_and_margin(self):
        shares = self.shares()
        out = self.run_process(self.tables(shares))
        self.assertEqual((out["year"], out["latest_published"]), (2025, 2025))
        self.assertEqual(out["_files"], ["74726.csv", "74606.csv", "datos_2025.zip"])
        m = out["measures"]["life_satisfaction"]
        self.assertEqual((m["variable"], m["table"]), ("PW010", 74726))
        self.assertEqual(set(m["communities"]), set(CODES))
        first = m["communities"][CODES[0]]
        # the person who did not answer counts in neither the share nor the sample
        self.assertEqual((first["n"], first["households"]), (3, 3))
        self.assertEqual(first["share"], round(round(shares[CODES[0]] * 100, 1) / 100, 4))
        self.assertAlmostEqual(first["micro_share"], shares[CODES[0]], places=5)
        self.assertAlmostEqual(first["margin"], ecv.Z * first["se"], places=4)
        self.assertEqual(first["series"], {"2024": first["share"], "2025": first["share"]})
        self.assertEqual(m["nation"]["n"], 2 * 19 + 1)
        self.assertNotIn("margin", m["nation"])
        self.assertEqual(out["measures"]["social_trust"]["variable"], "PW191")

    def test_a_newer_year_in_the_tables_is_latest_published(self):
        out = self.run_process(self.tables(self.shares(), (2025, 2026)))
        self.assertEqual((out["year"], out["latest_published"]), (2025, 2026))

    def test_a_table_that_disagrees_with_the_microdata_fails(self):
        shares = self.shares()
        shares[CODES[3]] += 0.002  # 0.2 points
        with self.assertRaisesRegex(RuntimeError, "the microdata give"):
            self.run_process(self.tables(shares))

    def test_a_table_without_the_year_fails(self):
        with self.assertRaisesRegex(RuntimeError, "no 2025 figure"):
            self.run_process(self.tables(self.shares(), (2023, 2024)))

    def test_a_community_whose_name_is_not_ines_fails(self):
        text = table_csv(self.shares()).replace("15 Navarra, Comunidad Foral de", "15 Navarra")
        with self.assertRaisesRegex(RuntimeError, "Navarra"):
            self.run_process({74726: text, 74606: text})


def community(share: float, se: float, n: int = 1500, households: int = 750) -> dict:
    return {"share": round(share, 3), "micro_share": share, "se": se, "margin": round(ecv.Z * se, 5), "n": n,
            "households": households, "series": {"2024": round(share, 3), "2025": round(share, 3)}}


NATION = {"share": 0.7, "micro_share": 0.7, "se": 0.003, "n": 59000, "households": 29000,
          "series": {"2024": 0.7, "2025": 0.7}}
LIMIT = ecv.Z * math.hypot(0.01, 0.003)  # the comparison threshold of a community with se 0.01


def fake_data(latest: int = 2025) -> dict:
    """Every community at Spain's share with se 0.01, Navarra (15) just above the threshold, La Rioja (17) just
    below it, Ceuta (18) with a margin over MAX_MARGIN."""
    comms = {c: community(0.7, 0.01) for c in CODES}
    comms["15"] = community(0.7 + LIMIT + 0.0005, 0.01)
    comms["17"] = community(0.7 - LIMIT + 0.0005, 0.01)
    comms["18"] = community(0.68, 0.054, n=470, households=209)
    measure = {"variable": "PW010", "table": 74726, "nation": NATION, "communities": comms}
    return {"year": 2025, "latest_published": latest,
            "measures": {"life_satisfaction": measure, "social_trust": {**measure, "variable": "PW191", "table": 74606}}}


# Hexes: Navarra, La Rioja, Ceuta, the sea, Navarra again.
WORLD = {"states": ["31", "26", "51"], "owner": [0, 1, 2, -1, 0]}


class LensesTest(unittest.TestCase):
    def setUp(self):
        self.lenses = {l["id"]: l for l in sw.lenses(WORLD, fake_data())}

    def test_both_lenses_in_the_government_group(self):
        self.assertEqual(list(self.lenses), ["life_satisfaction", "social_trust"])
        for l in self.lenses.values():
            self.assertEqual((l["group"], l["format"], l["decimals"], l["higher_is"], l["source"]),
                             ("government", "pct", 1, "good", "ine_ecv_bienestar"))
            self.assertTrue(l["touch_details"])
            self.assertEqual(pick(l["null_label"], "es"), "Muestra demasiado pequeña")

    def test_a_hex_takes_its_communitys_share_and_ceuta_stays_blank(self):
        l = self.lenses["life_satisfaction"]
        comms = fake_data()["measures"]["life_satisfaction"]["communities"]
        self.assertEqual(l["values"], [comms["15"]["share"], comms["17"]["share"], None, None, comms["15"]["share"]])
        self.assertEqual(l["national"], 0.7)
        self.assertEqual(l["labels"], [[CODES.index("15")], [CODES.index("17")], [CODES.index("18")], None,
                                       [CODES.index("15")]])
        self.assertEqual(len(l["names"]), 19)

    def test_the_comparison_follows_the_threshold(self):
        data = fake_data()["measures"]["life_satisfaction"]
        self.assertEqual(sw.compare(data["communities"]["15"], NATION), sw.ABOVE)
        self.assertEqual(sw.compare(data["communities"]["17"], NATION), sw.SAME)
        self.assertEqual(sw.compare(community(0.7 - LIMIT - 0.0005, 0.01), NATION), sw.BELOW)
        names = self.lenses["life_satisfaction"]["names"]
        navarra, rioja = names[CODES.index("15")], names[CODES.index("17")]
        self.assertIn("por encima de España (70,0 %)", navarra["es"])
        self.assertIn("above Spain (70.0%)", navarra["en"])
        self.assertIn("sin diferencia clara con España", rioja["es"])
        self.assertIn("1500 personas en 750 hogares", navarra["es"])
        self.assertIn("2024–2025:", navarra["es"])

    def test_an_uncoloured_community_keeps_its_figure_in_the_tooltip(self):
        ceuta = self.lenses["life_satisfaction"]["names"][CODES.index("18")]
        self.assertEqual(ceuta["es"], "Ceuta: 68,0 % ± 10,6 (470 personas): muestra demasiado pequeña para colorear")
        self.assertIn("Ceuta", self.lenses["life_satisfaction"]["description"]["es"])


class CheckTest(unittest.TestCase):
    def run_check(self, lenses: list | None, world=None) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d, countries.using("es"):
            web = Path(d)
            w = world or WORLD
            (web / "world.json").write_text(json.dumps({"states": [{"fips": s} for s in w["states"]],
                                                        "owner": w["owner"]}))
            if lenses is not None:
                (web / "lenses.json").write_text(json.dumps({"lenses": json.loads(json.dumps(lenses))}))
            return sw.check(web)

    def built(self, latest: int = 2025) -> list[dict]:
        return json.loads(json.dumps(sw.lenses(WORLD, fake_data(latest))))

    def levels(self, lines) -> list[str]:
        return [level for level, _ in lines]

    def test_the_built_lenses_pass(self):
        self.assertEqual(self.levels(self.run_check(self.built())), ["PASS"])

    def test_a_hex_with_another_value_fails(self):
        lenses = self.built()
        lenses[0]["values"][4] = 0.9
        self.assertIn("FAIL", self.levels(self.run_check(lenses)))

    def test_a_coloured_community_over_the_margin_fails(self):
        lenses = self.built()
        lenses[1]["survey"]["communities"]["15"]["margin"] = sw.MAX_MARGIN + 0.001
        lines = self.run_check(lenses)
        self.assertTrue(any(level == "FAIL" and "margin over" in msg for level, msg in lines), lines)

    def test_a_missing_lens_fails(self):
        lines = self.run_check(self.built()[:1])
        self.assertTrue(any(level == "FAIL" and "social_trust missing" in msg for level, msg in lines), lines)

    def test_no_lenses_file_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(None)), ["NOTE"])

    def test_a_newer_published_year_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(self.built(latest=2026))), ["NOTE", "NOTE", "PASS"])

    def test_nothing_to_check_on_the_us_map(self):
        self.assertEqual(sw.check(Path("/nonexistent")), [])


class UncivTraitTest(unittest.TestCase):
    """The wellbeing trait of the Unciv mod (spain_unciv.wellbeing, unciv.WELLBEING_UNIQUE; DECISIONS E122)."""

    def test_only_nations_above_spain_beyond_the_threshold_get_it(self):
        from pipeline.build import spain_unciv

        w = spain_unciv.wellbeing(fake_data())
        self.assertEqual(w["above"], ["15"])  # Navarra; La Rioja is just inside the threshold
        self.assertEqual(set(w["communities"]), set(spain_unciv.COMMUNITY_NATIONS))  # no Ceuta or Melilla
        self.assertEqual(w["communities"]["17"]["compare"], sw.SAME)
        self.assertEqual((w["spain"], w["year"], w["table"]), (0.7, 2025, 74726))
        data = fake_data()
        data["measures"]["life_satisfaction"]["communities"]["01"] = community(0.6, 0.01)  # far below: no penalty
        self.assertEqual(spain_unciv.wellbeing(data)["above"], ["15"])

    def test_the_built_mod_gives_the_unique_to_those_nations_and_says_so_in_spanish(self):
        from pipeline import play
        from pipeline.build import unciv

        es = countries.COUNTRIES["es"]
        summary = json.loads((es.web_data_dir / "unciv.json").read_text(encoding="utf-8"))["summary"]
        z = zipfile.ZipFile(io.BytesIO(play.files(es)[play.MOD_ZIP]()))
        folder = summary["mod"]["name"]
        nations = json.loads(z.read(f"{folder}/jsons/Nations.json"))
        spanish = z.read(f"{folder}/jsons/translations/Spanish.properties").decode("utf-8")
        unique = unciv.WELLBEING_UNIQUE.format(n=unciv.WELLBEING_HAPPINESS)
        self.assertEqual(unique, "[+1 Happiness] [in all cities]")
        above = {summary["wellbeing"]["communities"][c]["name"] for c in summary["wellbeing"]["above"]}
        self.assertEqual({j["name"] for j in nations if unique in j.get("uniques", [])}, above)
        self.assertEqual({n["name"] for n in summary["nations"] if "wellbeing" in n}, above)
        self.assertTrue(above)
        for n in summary["nations"]:
            if "wellbeing" in n:
                self.assertGreater(n["wellbeing"]["share"], n["wellbeing"]["spain"])
                en, es_ = (play.nation_texts(summary, n, lang) for lang in ("en", "es"))
                self.assertIn("a game convention", en["intro"])
                self.assertIn("una convención del juego", es_["intro"])
                self.assertIn(f"{en['unique_name']} = {es_['unique_name']}\n", spanish)
                self.assertIn(f"{en['intro']} = {es_['intro']}\n", spanish)
        self.assertIn("y de bienestar", spanish)
        for lang, row in (("es", "<tr><td>Bienestar</td>"), ("en", "<tr><td>Wellbeing</td>")):
            html = play.files(es)[play.PAGES[lang]]().decode("utf-8")
            self.assertIn(row, html)
            self.assertIn(play.wellbeing_list(summary, lang).split(" (")[0], html)
        readme = z.read(f"{folder}/README.md").decode("utf-8")
        self.assertIn(play.wellbeing_list(summary, "es"), readme)
        self.assertIn(play.wellbeing_list(summary, "en"), readme)


if __name__ == "__main__":
    unittest.main()
