"""«Una vida» (web/js/ext/game/vida.js; DECISIONS A356, A357, E665-E667) on Spain's built vida.json: the link's code,
the seeded draw, the draw against the cohort's own figures, the cohort against INE's indexes, and the copy of 500 lives
in both languages through the web's game-text rules. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT

NODE = shutil.which("node")
SITE = ROOT / "sites" / "es" / "data"

PRELUDE = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
import { overlay } from './web/js/app/data.js';
const LANG = %(lang)s;
const file = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const load = (n) => (LANG === 'es' ? file(n) : overlay(file(n), file(`${n}.${LANG}`)));
const world = load('world');
setCountry({ country: { ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' } }, null);
const V = await import('./web/js/ext/game/vida.js');
const doc = load('vida');
const prov = (c) => file(`vida/${c}`);
const names = load('nombres_decadas');
const provName = (c) => world.states.find((s) => s.fips === c).name;
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str, lang: str = "es"):
    res = subprocess.run([NODE, "--no-warnings", "--input-type=module", "-e", PRELUDE % {"lang": json.dumps(lang)} + body],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE and (SITE / "vida.json").exists(), "node is not installed or vida.json is not built")
class CodeTest(unittest.TestCase):
    def test_round_trip_and_tampered_codes(self):
        got = run("""const code = V.makeCode({ prov: '49', year: 1985, sex: 'f', last: doc.last, seed: 123456789 });
            out([code, V.parseCode(code, doc), ...['', 'x', '99-1985-f-2025-1', '49-1974-f-2025-1', '49-1985-x-2025-1',
              '49-2099-f-2025-1', '49-1985-f-2025-zzzzzzzz', '49-1985-f-2025-1-2', '49-1985-f-1980-1'].map((c) => V.parseCode(c, doc)),
              V.parseCode('49-1985-m-2024-a', doc)]);""")
        self.assertEqual(got[0], "49-1985-f-%d-21i3v9" % run("out(doc.last)"))
        self.assertEqual(got[1]["seed"], 123456789)
        self.assertEqual(got[2:11], [None] * 9)
        self.assertEqual(got[11]["last"], 2024)  # an older vintage still opens; the panel says the figures changed

    def test_same_seed_same_life(self):
        got = run("""const f = prov('28');
            const a = V.drawLife(doc, f, { prov: '28', year: 1990, sex: 'random', seed: 42 }, names);
            const b = V.drawLife(doc, f, { prov: '28', year: 1990, sex: a.sex, seed: 42 }, names);
            const strip = (l) => ({ sex: l.sex, death: l.death, marriage: l.marriage, children: l.children, name: l.name?.name });
            out([strip(a), strip(b)]);""")
        self.assertEqual(got[0], got[1])  # the code keeps the drawn sex; u0 is drawn either way


@unittest.skipUnless(NODE and (SITE / "vida.json").exists(), "node is not installed or vida.json is not built")
class DrawTest(unittest.TestCase):
    CASES = [("49", "f", 1985), ("49", "m", 1985), ("28", "f", 1975), ("08", "f", 2000), ("51", "f", 1990), ("35", "f", 2025)]
    N = 20000

    @classmethod
    def setUpClass(cls):
        cls.got = run("""const res = [];
            for (const [c, sex, year] of %s) {
              const f = prov(c);
              let married = 0, dead = 0, bad = 0; const kids = [0, 0, 0, 0];
              let stats = null;
              for (let s = 0; s < %d; s++) {
                const l = V.drawLife(doc, f, { prov: c, year, sex, seed: s * 2654435761 });
                stats = l.stats;
                if (l.marriage?.age != null) married++;
                dead += l.death.age;
                l.children.forEach((k, i) => kids[i]++);
                const ages = l.children.map((k) => k.age);
                if (ages.some((a, i) => i && a < ages[i - 1]) || ages.some((a) => a >= l.death.age)
                    || (l.marriage?.age != null && l.marriage.age >= l.death.age)) bad++;
              }
              res.push({ c, sex, year, married: married / %d, kids: kids.map((k) => k / %d), dead: dead / %d + 0.5, stats, bad });
            }
            out(res);""" % (json.dumps(cls.CASES), cls.N, cls.N, cls.N, cls.N))

    def test_steps_are_in_order_and_before_death(self):
        self.assertEqual([r["bad"] for r in self.got], [0] * len(self.CASES))

    def test_draws_match_the_cohort(self):
        for r in self.got:
            with self.subTest(case=(r["c"], r["sex"], r["year"])):
                self.assertAlmostEqual(r["married"], r["stats"]["married"], delta=0.01)
                for k in range(4):
                    self.assertAlmostEqual(r["kids"][k], r["stats"]["kids"][k], delta=0.01)
                self.assertAlmostEqual(r["dead"], r["stats"]["meanDeath"], delta=0.3)


@unittest.skipUnless(NODE and (SITE / "vida.json").exists(), "node is not installed or vida.json is not built")
class CohortTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = run("""const res = [];
            for (const c of doc.provinces) {
              const f = prov(c);
              for (const sex of V.SEXES) {
                const sch = V.schedules(doc, f, doc.last, sex), st = V.cohortStats(doc, sch);
                res.push({ c, sex, ever: sch.M.at(-1), index: V.indicator(doc, f, 'mar_index', sex, doc.last),
                  kids: sch.C.map((x) => x.at(-1)), icf: [1, 2, 3, 4].map((k) => V.indicator(doc, f, 'icf', String(k), doc.last)),
                  mean: st.meanDeath, e0: V.indicator(doc, f, 'e0', sex, doc.last), caps: sch.caps });
              }
            }
            let caps = 0;
            for (const c of doc.provinces) for (let y = doc.first; y <= doc.last; y++) caps += V.schedules(doc, prov(c), y, 'f').caps;
            const m = V.schedules(doc, prov('49'), 1985, 'm').C, w = V.schedules(doc, prov('49'), 1985, 'f').C;
            out({ res, caps, first: doc.first, last: doc.last, menUseWomen: JSON.stringify(m) === JSON.stringify(w) });""")

    def test_a_cohort_born_in_the_last_year_gives_ines_indexes(self):
        """Its rates are all of the last year, so its sums are INE's period indexes (1463, 1478)."""
        for r in self.got["res"]:
            with self.subTest(province=r["c"], sex=r["sex"]):
                self.assertAlmostEqual(r["ever"], r["index"], delta=0.006)
                if r["sex"] == "f":
                    for k in range(4):
                        self.assertAlmostEqual(r["kids"][k], r["icf"][k], delta=0.006)

    def test_cohort_life_expectancy_is_ines(self):
        self.assertEqual(len(self.got["res"]), 104)
        for r in self.got["res"]:
            with self.subTest(province=r["c"], sex=r["sex"]):
                self.assertAlmostEqual(r["mean"], r["e0"], delta=0.5)

    def test_caps_are_rare(self):
        """Capping an order at the one before (E666) touches few cells of all the cohorts (52 provinces × every birth
        year × 105 order-age cells): the small provinces' noise, kept as INE publishes it."""
        cells = 52 * (self.got["last"] - self.got["first"] + 1) * 3 * 35
        self.assertLess(self.got["caps"] / cells, 0.005)

    def test_men_use_womens_fertility(self):
        self.assertTrue(self.got["menUseWomen"])

    def test_random_sex_follows_the_sex_ratio(self):
        got = run("""const f = prov('41'); let girls = 0;
            for (let s = 0; s < 20000; s++) if (V.drawLife(doc, f, { prov: '41', year: 2000, sex: 'random', seed: s }).sex === 'f') girls++;
            out([girls / 20000, 100 / (100 + V.indicator(doc, f, 'sex_ratio', null, 2000))]);""")
        self.assertAlmostEqual(got[0], got[1], delta=0.01)


@unittest.skipUnless(NODE and (SITE / "vida.json").exists(), "node is not installed or vida.json is not built")
class CopyTest(unittest.TestCase):
    """Every main line and figure of 500 drawn lives, the share text and the closing line keep the web's game-text
    rules (one rounded figure; A129, A357); the folds keep the shared rules."""

    BODY = """const res = { lines: [], folds: [], kinds: {} };
        for (let s = 0; s < 500; s++) {
          const c = doc.provinces[s % doc.provinces.length], f = prov(c);
          const year = doc.first + (s * 7) % (doc.last - doc.first + 1), sex = ['f', 'm', 'random'][s % 3];
          const life = V.drawLife(doc, f, { prov: c, year, sex, seed: s * 7919 + 1 }, names);
          for (const st of V.steps(doc, f, life, { provName: provName(c) })) {
            res.kinds[st.kind] = (res.kinds[st.kind] || 0) + 1;
            res.lines.push(...st.lines);
            res.folds.push(...st.fold);
          }
          res.lines.push(...V.shareText(doc, life, { provName: provName(c), url: '' }).trim().split('\\n'));
          res.lines.push(V.closing(provName(c)));
        }
        out(res);"""

    def check(self, lang):
        got = run(self.BODY, lang)
        self.assertEqual(sorted(got["kinds"]), ["birth", "child", "death", "marriage", "name"])
        bad = {line: copy.web_problems(line, lang, copy.LIFE_YEAR) for line in set(got["lines"])
               if copy.web_problems(line, lang, copy.LIFE_YEAR)}
        self.maxDiff = None
        self.assertEqual(bad, {})
        bad = {line: copy.fold_problems(line, lang) for line in set(got["folds"]) if copy.fold_problems(line, lang)}
        self.maxDiff = None
        self.assertEqual(bad, {})
        self.assertFalse([x for x in got["lines"] + got["folds"] if "{" in x or "game.vida" in x])

    def test_spanish(self):
        self.check("es")

    def test_years_past_2099_count_only_here(self):
        """The shared year rule stops at 2099; only «Una vida» passes LIFE_YEAR."""
        self.assertTrue(copy.web_problems("Mueres a los 80 años, en 2105.", "es"))
        self.assertEqual(copy.web_problems("Mueres a los 80 años, en 2105.", "es", copy.LIFE_YEAR), [])

    def test_english(self):
        self.check("en")


@unittest.skipUnless(NODE and (SITE / "vida.json").exists(), "node is not installed or vida.json is not built")
class StoryTest(unittest.TestCase):
    """How a life is told: in time order, every figure that reads rates past INE's last year saying so (E665), the name
    in title case or a line saying there is none."""

    def test_steps_run_in_time_order(self):
        got = run("""const res = { bad: 0, early: null };
            for (const [c, year, sex] of [['28', 1985, 'f'], ['28', 1985, 'm'], ['15', 2003, 'f']]) {
              const f = prov(c);
              for (let s = 0; s < 3000; s++) {
                const life = V.drawLife(doc, f, { prov: c, year, sex, seed: s * 7919 + 3 }, names);
                const st = V.steps(doc, f, life, { provName: provName(c) });
                const years = st.map((x) => x.year).filter((y) => y != null);
                if (years.some((y, i) => i && y < years[i - 1])) res.bad++;
                if (!res.early && life.children.length && life.marriage?.year > life.children[0].year)
                  res.early = { kinds: st.map((x) => x.kind), years: st.map((x) => x.year), mar: life.marriage.year, kid: life.children[0].year };
              }
            }
            out(res);""")
        self.assertEqual(got["bad"], 0)
        early = got["early"]  # a first child before the wedding is told first
        self.assertIsNotNone(early)
        self.assertLess(early["years"].index(early["kid"]), early["years"].index(early["mar"]))
        self.assertEqual(early["kinds"][-1], "death")

    def test_every_life_says_when_it_reads_frozen_rates(self):
        """The death figure reads the cohort's rates up to 120, past INE's last year for every birth year: each life says
        so, the early deaths too (Madrid, 1990, a death before 25), and a cohort figure never says «with each year's
        rates» bare once it reads past the data."""
        last = run("out(doc.last)")
        words = {"es": ("Con las tasas de cada año", f"(las de {last} desde {last + 1})", f"Desde {last + 1}, el juego usa"),
                 "en": ("With each year's rates", f"(those of {last} from {last + 1} on)", f"From {last + 1} on, the game uses")}
        for lang, (rates, inline, notice) in words.items():
            with self.subTest(lang=lang):
                got = run("""const [rates, inline, notice] = %s;
                    const res = { lives: 0, said: 0, early: 0, bare: [] };
                    const frozen = (st) => st.some((x) => x.lines.some((l) => l.includes(inline) || l.startsWith(notice)));
                    for (let s = 0; res.early < 5 && s < 20000; s++) {
                      const f = prov('28'), life = V.drawLife(doc, f, { prov: '28', year: 1990, sex: 'f', seed: s }, names);
                      if (life.death.age >= 25) continue;
                      res.early++;
                      if (frozen(V.steps(doc, f, life, { provName: provName('28') }))) res.said++;
                    }
                    for (let s = 0; s < 300; s++) {
                      const c = doc.provinces[s %% doc.provinces.length], f = prov(c);
                      const year = doc.first + (s * 11) %% (doc.last - doc.first + 1);
                      const st = V.steps(doc, f, V.drawLife(doc, f, { prov: c, year, sex: 'random', seed: s }, names), { provName: provName(c) });
                      res.lives++;
                      if (frozen(st)) res.said++;
                      const span = { death: doc.max_age, child: doc.ages.fer[1], marriage: doc.ages.mar[1] };
                      for (const x of st) for (const l of x.lines)
                        if (l.startsWith(rates) && !l.includes(inline) && year + span[x.kind] > doc.last) res.bare.push(l);
                    }
                    out(res);""" % json.dumps([rates, inline, notice]), lang)
                self.assertEqual(got["early"], 5)
                self.assertEqual(got["said"], got["lives"] + got["early"])
                self.assertEqual(got["bare"], [])

    def test_names_in_title_case_and_none_after_the_last_period(self):
        got = run("""const f = prov('28');
            const a = V.drawLife(doc, f, { prov: '28', year: 1985, sex: 'f', seed: 7 }, names);
            const b = V.drawLife(doc, f, { prov: '28', year: doc.last, sex: 'f', seed: 7 }, names);
            const say = (l) => V.steps(doc, f, l, { provName: 'Madrid' }).find((x) => x.kind === 'name');
            out({ cased: [V.nameCase('MARIA DEL CARMEN'), V.nameCase('JOSE-MARIA'), V.nameCase('DEL VALLE')],
                  a: say(a), b: say(b), cover: a.name.cover, missing: b.name });""")
        self.assertEqual(got["cased"], ["Maria del Carmen", "Jose-Maria", "Del Valle"])
        self.assertRegex(got["a"]["lines"][0], r"^Te llamas [A-Z][a-z]")
        self.assertTrue(0 < got["cover"] < 1)
        self.assertRegex(got["a"]["fold"][0], r"Esos 10 nombres los lleva el \d+,\d\d %")
        self.assertTrue(got["missing"]["missing"])
        self.assertIn("nacidos en 2024", got["b"]["lines"][0])


if __name__ == "__main__":
    unittest.main()
