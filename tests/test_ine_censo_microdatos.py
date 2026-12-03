"""The Census 2021 person microdata source (pipeline/sources/es/ine_censo_microdatos.py; DECISIONS F167, A169, E449,
E450): a tiny zip built here, with two identified municipalities, one under 10,000 residents (991), imputed rows
(shown fields and household links), a combination seen only twice and households of several people."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.sources.es import ine_censo_microdatos as m

HEADER = list(m.COLUMNS) + ["MNAC", "ANAC", "PNACIO", "ECIVIL", "VARANOM"]
CODELISTS = {
    "T_RESNA": {"2": "", "3": "", "4": "", "5": "", "6": ""},
    "T_CNEDA": {c: "" for c in m.STUDY},
    "T_RELAC": {"1": "", "2": "", "4": "", "5": "", "6": "", "7": "", "N": ""},
    "T_SITU": {c: "" for c in "12345"},
    "T_TIPPE": {c: "" for c in "CPMHN"},
    "T_TNUC": {c: "" for c in "12349"},
    "T_SEXO": {"1": "Hombre", "6": "Mujer", "N": ""},
    "T_IMPUT": {"0": "", "1": ""},
    "T_CNO": {"21": "Profesionales de la salud", "52": "Dependientes en tiendas y almacenes", "XX": "No consta"},
    "T_TAMHN": {"5": "", "9": ""},
    "T_NHIJO": {"4": "", "9": ""},
    "T_THG": {f"0{c}": "" for c in "12345678"},
    "T_MUNI": {"991": "", "992": "", "993": "", "666": "", "999": ""},
    "T_CPRO": {"01": "", "02": "", "53": ""},
    "T_PAIS": {"108": "España", "203": "", "340": "", "410": "", "966": "", "999": ""},
}


def layout(codelists=CODELISTS) -> bytes:
    return json.dumps({"layout": [{"name": c} for c in HEADER], "codelists": codelists}).encode()


def row(cpro, cmun, viv, orden, age=40, sex="6", **kw) -> dict:
    """An adult employed health professional born in the province, living alone, unless kw says otherwise."""
    r = {c: "" for c in HEADER}
    r.update(CPRO=cpro, CMUN=cmun, NVIV=viv, NORDEN=orden, VAREDAD=str(age), SEXO=sex, PNACIM="108", CPRO_NAC=cpro,
             RESI_NACIM="2", ESREAL_CNEDA="09", RELA="1", OCU63="21", SITU="3", TIPOPER="N", SEXO_MAD="N",
             SEXO_PAD="N", TAM_HOG="1", TIPO_HOG="01", TIPO_NUC="9", TAM_NUC="9", NHIJOS_NUC="9",
             ESREAL_CNEDA_MI="0", RELA_MI="0", OCU_MI="0", SITU_MI="0", CON_MI="0", MAD_MI="0", PAD_MI="0", OPA_MI="0",
             MNAC="03", ANAC=str(2021 - age), PNACIO="108",
             ECIVIL="1", VARANOM="2010")
    r.update({k: str(v) for k, v in kw.items()})
    return r


def fixture_rows() -> list[dict]:
    out = []
    # 01059: 12 women alike living alone (eligible), 2 with a rarer combination (left out by K), 2 imputed ones.
    out += [row("01", "059", f"{k:07d}", "01") for k in range(12)]
    out += [row("01", "059", f"{20 + k:07d}", "01", ESREAL_CNEDA="04") for k in range(2)]
    out += [row("01", "059", "0000030", "01", OCU_MI="1"), row("01", "059", "0000031", "01", ESREAL_CNEDA_MI="1")]
    out += [row("01", "059", "0000032", "01", OCU63="XX")]
    # 01059: four more alike women, each with one imputed household link (left out: the link feeds the household).
    out += [row("01", "059", f"{33 + k:07d}", "01", **{flag: "1"}) for k, flag in enumerate(m.HOUSEHOLD_IMPUTED)]
    # 01059: three couples with two children (a household of four): parents and children share homes.
    for k in range(3):
        viv = f"{40 + k:07d}"
        for orden, (age, sex, kind) in enumerate([(41, "1", "C"), (39, "6", "C"), (8, "6", "H"), (12, "1", "H")], 1):
            extra = {"ESREAL_CNEDA": "", "RELA": "", "OCU63": "", "SITU": ""} if age < m.CHILD_AGE else {}
            out.append(row("01", "059", viv, f"{orden:02d}", age=age, sex=sex, TIPOPER=kind, TAM_HOG="4", TIPO_HOG="04",
                           TIPO_NUC="2", TAM_NUC="4", NHIJOS_NUC="2", SEXO_MAD="6", SEXO_PAD="1", **extra))
    # 01036: three centenarians born abroad in Africa, retired.
    out += [row("01", "036", f"{50 + k:07d}", "01", age=101, sex="1", RESI_NACIM="6", PNACIM="203", RELA="5",
                OCU63="", SITU="") for k in range(3)]
    # A municipality under 10,000 residents.
    out += [row("01", "991", f"{60 + k:07d}", "01") for k in range(4)]
    # Province 02: one person in an identified municipality, alone in their combination.
    out.append(row("02", "003", "0000070", "01"))
    return out


def tab(rows: list[dict]) -> bytes:
    lines = ["\t".join(f'"{c}"' for c in HEADER)] + ["\t".join(r[c] for c in HEADER) for r in rows]
    return ("\n".join(lines) + "\n").encode("latin-1")


def build(d: Path, rows: list[dict], codelists=CODELISTS):
    with zipfile.ZipFile(d / m.DATA_ZIP, "w") as z:
        z.writestr(m.MEMBER, tab(rows))
        z.writestr("Leeme.txt", "Fichero actualizado el 18/06/2026 para añadir TIPO_MUN_DEGURBA.".encode("latin-1"))
    with zipfile.ZipFile(d / m.LAYOUT_ZIP, "w") as z:
        z.writestr(m.LAYOUT, layout(codelists))


def process(rows=None, codelists=CODELISTS) -> dict:
    with tempfile.TemporaryDirectory() as d, \
            mock.patch.object(m.IneCenso2021Microdatos, "raw_dir", new=property(lambda self: Path(d))), \
            mock.patch("builtins.print"):
        build(Path(d), fixture_rows() if rows is None else rows, codelists)
        return m.IneCenso2021Microdatos().process()


class ProcessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = process()
        cls.munis = cls.out["municipalities"]

    def test_small_municipalities_are_dropped_but_counted_in_their_province(self):
        self.assertEqual(sorted(self.munis), ["01036", "01059", "02003"])
        self.assertEqual(self.out["provinces"], {"01": len(fixture_rows()) - 1, "02": 1})

    def test_imputed_unknown_and_rare_people_are_left_out(self):
        muni = self.munis["01059"]
        self.assertEqual(muni["sample"], 12 + 2 + 3 + 4 + 12)
        # 12 alike + 3 fathers + 3 mothers + 3 daughters + 3 sons; the rare two, imputed (2 + 4) and XX (1) are out
        self.assertEqual(muni["eligible"], 12 + 12)
        self.assertNotIn(1, [p[3] for p in muni["people"]])  # the two of lower secondary education (group 1)
        self.assertEqual(self.munis["02003"], {"sample": 1, "strata": {"ocu:1:6": 1}, "eligible": 0, "people": []})
        # every person of the sample counts in a group, imputed or not
        self.assertEqual(sum(muni["strata"].values()), muni["sample"])
        self.assertEqual(muni["strata"]["kid:6"], 3)

    def test_every_kept_combination_is_shared_by_k_households_of_its_municipality(self):
        rows = [r for r in fixture_rows() if r["CMUN"] not in m.SMALL_MUNICIPALITIES]
        homes = {}
        for r in rows:
            rec = m.person(r)
            if rec:
                homes.setdefault((r["CPRO"] + r["CMUN"], rec), set()).add(r["NVIV"])
        for code, muni in self.munis.items():
            for p in muni["people"]:
                self.assertGreaterEqual(len(homes[(code, tuple(p))]), m.K)

    def test_people_alike_in_one_household_do_not_meet_k_on_their_own(self):
        # three small brothers of one home share a record; with a fourth like them in another home they are two
        # households, under K, and all four are left out; a third home lets them all in
        def boy(viv, orden):
            return row("01", "059", viv, orden, age=3, sex="1", TIPOPER="H", TAM_HOG="4", TIPO_HOG="04", TIPO_NUC="4",
                       TAM_NUC="4", NHIJOS_NUC="3", SEXO_MAD="6", ESREAL_CNEDA="", RELA="", OCU63="", SITU="")
        brothers = [boy("0000001", f"{k:02d}") for k in (2, 3, 4)]
        out = process(brothers + [boy("0000002", "02")])["municipalities"]["01059"]
        self.assertEqual((out["eligible"], out["people"]), (0, []))
        out = process(brothers + [boy("0000002", "02"), boy("0000003", "02")])["municipalities"]["01059"]
        self.assertEqual((out["eligible"], len(out["people"])), (5, 3))  # one kept per household

    def test_at_most_thirty_people_from_different_households(self):
        with mock.patch.object(m, "PER_MUNICIPALITY", 5):
            out = process()
        self.assertEqual(len(out["municipalities"]["01059"]["people"]), 5)
        # the four people of a couple's home share one household: three homes give at most three of them
        kept = self.munis["01059"]["people"]
        self.assertEqual(len(kept), 12 + 3)
        self.assertLessEqual(sum(p[7].startswith(("pareja", "hijo")) for p in kept), 3)

    def test_output_is_deterministic_and_seeded_by_the_municipality(self):
        self.assertEqual(process(), self.out)
        shuffled = list(reversed(fixture_rows()[:-1])) + fixture_rows()[-1:]
        self.assertEqual(process(shuffled)["municipalities"], self.munis)

    def test_no_identifier_exact_age_country_or_municipality_in_the_output(self):
        people = json.dumps([v["people"] for v in self.munis.values()])
        for r in fixture_rows():
            for value in (r["NVIV"], r["ANAC"], r["VAREDAD"], r["PNACIM"]):
                self.assertNotIn(f'"{value}"', people)
        self.assertNotIn("059", people)
        for key in ("NVIV", "NORDEN", "ANAC", "MNAC", "VAREDAD", "PNACIM", "PNACIO", "CMUN", "ECIVIL"):
            self.assertNotIn(key, json.dumps(self.out))
        self.assertEqual(self.out["fields"], ["sex", "band", "birth", "study", "act", "cno", "situ", "home"])

    def test_imputed_household_links_leave_the_person_out(self):
        for flag in m.HOUSEHOLD_IMPUTED:
            with self.subTest(flag=flag):
                self.assertIsNone(m.person(row("01", "059", "1", "01", **{flag: "1"})))
                self.assertIsNone(m.person(row("01", "059", "1", "01", age=8, **{flag: "1"})))
        self.assertIsNotNone(m.person(row("01", "059", "1", "01")))

    def test_ages_go_in_five_year_bands_and_a_hundred_or_more_in_85_and_over(self):
        self.assertEqual([m.age_band(a) for a in (0, 4, 5, 39, 84, 85, 99, 100)], [0, 0, 1, 7, 16, 17, 17, 17])
        # 15-year-olds go with 10-14: the census asks education and activity from CHILD_AGE on
        self.assertEqual([m.age_band(a) for a in (10, 14, 15, 16, 19, 20)], [2, 2, 2, 3, 3, 4])
        self.assertEqual([m.band_years(b) for b in (0, 2, 3, 4, 16, 17)],
                         [(0, 4), (10, 15), (16, 19), (20, 24), (80, 84), (85, None)])

    def test_no_band_straddles_the_age_the_census_asks_about_school_and_work(self):
        for band in range(m.TOP_BAND // m.AGE_BAND + 1):
            lo, hi = m.band_years(band)
            with self.subTest(band=band):
                self.assertTrue(hi is None or hi < m.CHILD_AGE or lo >= m.CHILD_AGE, (lo, hi))
                self.assertEqual({m.age_band(a) for a in range(lo, (hi or lo + 20) + 1)}, {band})
        old = self.munis["01036"]["people"]
        self.assertEqual({(p[1], p[2], p[4]) for p in old}, {(17, "af", "pens")})

    def test_children_carry_no_education_or_activity(self):
        kids = [m.person(r) for r in fixture_rows() if r["TIPOPER"] == "H"]
        self.assertEqual(len(kids), 6)
        for p in kids:
            self.assertEqual((p[3], p[4], p[5], p[6], p[7]), (-1, "", "", "", "hijo:ambos:1"))

    def test_codes_come_from_the_codelists(self):
        self.assertEqual(self.out["occupations"], {"21": "Profesionales de la salud",
                                                   "52": "Dependientes en tiendas y almacenes"})
        broken = {**CODELISTS, "T_RESNA": {"2": "", "3": ""}}
        with self.assertRaisesRegex(ValueError, "T_RESNA"):
            process(codelists=broken)
        with self.assertRaisesRegex(ValueError, "T_PAIS"):
            process(codelists={**CODELISTS, "T_PAIS": {**CODELISTS["T_PAIS"], "703": ""}})

    def test_workers_show_only_the_kind_of_household_and_who_they_work_for(self):
        parents = [p for p in self.munis["01059"]["people"] if p[4] == "ocu" and p[7] != "solo"]
        self.assertTrue(parents)
        for p in parents:
            self.assertEqual((p[5], p[6], p[7]), ("21", "others", "pareja_hijos"))
        self.assertEqual([m.coarse_home(c) for c in ("solo", "pareja:0+1", "pareja:2", "prog:4+5", "hijo:madre:1",
                                                     "nofam:2", "fam:4", "otros:1")],
                         ["solo", "pareja", "pareja_hijos", "prog", "hijo", "comparte", "comparte", "comparte"])

    def test_the_draw_keeps_the_mix_of_groups_the_rule_thins_out(self):
        # 400 workers of whom 40 pass the rule, 400 pensioners who all pass: half the kept work, in every prefix
        worker = ("6", 8, "prov", 4, "ocu", "21", "others", "solo")
        retired = ("6", 14, "prov", 1, "pens", "", "", "solo")
        people = ([(f"{k:07d}", "01", worker) for k in range(40)]
                  + [(f"{1000 + k:07d}", "01", retired) for k in range(400)])
        strata = {"ocu:1:6": 400, "pens:2:6": 400}
        eligible, kept = m.select("99999", people, m.Counter(strata))
        self.assertEqual(eligible, 440)
        self.assertEqual(len(kept), m.PER_MUNICIPALITY)
        for n in (2, 10, 20, 30):
            self.assertEqual(kept[:n].count(worker), n // 2)
        self.assertEqual(m.select("99999", people, m.Counter(strata)), (eligible, kept))
        # Sainte-Laguë over 40 and 400: three places of thirty
        self.assertEqual(m.select("99999", people, m.Counter({"ocu:1:6": 40, "pens:2:6": 400}))[1].count(worker), 3)

    def test_the_draw_keeps_the_mix_of_sexes_and_runs_out_gracefully(self):
        woman = ("6", 8, "prov", 4, "pens", "", "", "solo")
        man = ("1", 8, "prov", 4, "pens", "", "", "solo")
        people = [(f"{k:07d}", "01", woman) for k in range(100)] + [(f"{500 + k:07d}", "01", man) for k in range(4)]
        _, kept = m.select("1", people, m.Counter({"pens:1:6": 50, "pens:1:1": 50}))
        self.assertEqual(kept[:8].count(man), 4)  # the men alternate with the women until they run out
        self.assertEqual(len(kept), m.PER_MUNICIPALITY)
        self.assertEqual(m.stratum("6", 3, ""), "kid:6")
        self.assertEqual(m.stratum("1", 13, "pens"), "pens:2:1")

    def test_vintage_from_the_readme(self):
        self.assertEqual(self.out["updated"], "2026-06-18")
        self.assertIn("(actualizado 18 de junio de 2026)", self.out["vintage"])

    def test_an_unsorted_file_fails(self):
        rows = fixture_rows()
        with self.assertRaisesRegex(ValueError, "twice"):
            process(rows + rows[:1])


class HouseholdTest(unittest.TestCase):
    """The household code from the person's own record (E450), one case per rule."""

    def code(self, **kw):
        base = {"TAM_HOG": "1", "TIPOPER": "N", "TIPO_NUC": "9", "NHIJOS_NUC": "9", "TAM_NUC": "9", "TIPO_HOG": "01",
                "SEXO_MAD": "N", "SEXO_PAD": "N"}
        return m.household({**base, **{k: str(v) for k, v in kw.items()}})

    def test_rules(self):
        cases = [
            ({}, "solo"),
            (dict(TAM_HOG=2, TIPOPER="C", TIPO_NUC=1, TAM_NUC=2), "pareja:0"),
            (dict(TAM_HOG=4, TIPOPER="C", TIPO_NUC=2, TAM_NUC=4, NHIJOS_NUC=2), "pareja:2"),
            (dict(TAM_HOG=4, TIPOPER="C", TIPO_NUC=2, TAM_NUC=3, NHIJOS_NUC=1), "pareja:1+1"),
            (dict(TAM_HOG=5, TIPOPER="C", TIPO_NUC=2, TAM_NUC=5, NHIJOS_NUC=4), "pareja:4"),
            (dict(TAM_HOG=5, TIPOPER="C", TIPO_NUC=2, TAM_NUC=4, NHIJOS_NUC=2), "pareja:2+5"),
            (dict(TAM_HOG=5, TIPOPER="H", TIPO_NUC=4, TAM_NUC=2, NHIJOS_NUC=1, SEXO_MAD=6), "hijo:madre:0+5"),
            (dict(TAM_HOG=5, TIPOPER="H", TIPO_NUC=4, TAM_NUC=5, NHIJOS_NUC=4, SEXO_MAD=6), "hijo:madre:3"),
            (dict(TAM_HOG=2, TIPOPER="M", TIPO_NUC=4, TAM_NUC=2, NHIJOS_NUC=1), "prog:1"),
            (dict(TAM_HOG=3, TIPOPER="P", TIPO_NUC=3, TAM_NUC=3, NHIJOS_NUC=2), "prog:2"),
            (dict(TAM_HOG=3, TIPOPER="H", TIPO_NUC=2, TAM_NUC=3, NHIJOS_NUC=1, SEXO_MAD=6, SEXO_PAD=1), "hijo:ambos:0"),
            (dict(TAM_HOG=3, TIPOPER="H", TIPO_NUC=4, TAM_NUC=3, NHIJOS_NUC=2, SEXO_MAD=6), "hijo:madre:1"),
            (dict(TAM_HOG=2, TIPOPER="H", TIPO_NUC=3, TAM_NUC=2, NHIJOS_NUC=1, SEXO_PAD=1), "hijo:padre:0"),
            (dict(TAM_HOG=2, TIPOPER="H", TIPO_NUC=3, TAM_NUC=2, NHIJOS_NUC=1, SEXO_PAD="N"), "hijo:uno:0"),
            (dict(TAM_HOG=5, TIPOPER="H", TIPO_NUC=2, TAM_NUC=5, NHIJOS_NUC=4), "hijo:ambos:3"),
            (dict(TAM_HOG=3, TIPO_HOG="02"), "nofam:2"),
            (dict(TAM_HOG=2, TIPO_HOG="03"), "fam:1"),
            (dict(TAM_HOG=5, TIPO_HOG="05"), "fam:4"),
            (dict(TAM_HOG=4, TIPO_HOG="07"), "otros:3"),
        ]
        for kw, want in cases:
            with self.subTest(kw=kw):
                self.assertEqual(self.code(**kw), want)

    def test_records_that_do_not_fit_are_left_out(self):
        self.assertIsNone(self.code(TAM_HOG=1, TIPOPER="C"))
        self.assertIsNone(self.code(TAM_HOG=2, TIPOPER="C", TIPO_NUC=2, TAM_NUC=3, NHIJOS_NUC=1))
        self.assertIsNone(self.code(TAM_HOG=3, TIPOPER="C", TIPO_NUC=2, TAM_NUC=3, NHIJOS_NUC=9))


if __name__ == "__main__":
    unittest.main()
