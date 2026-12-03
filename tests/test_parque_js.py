"""«Pon tu parque» in the browser: the rules of web/js/ext/parque/model.js on toy data (the lens's per cent, who beats
whom and the frontier, the card's sentences in both languages under the web's copy rules, the link, the stored best
site), and the extension (index.js) on Spain's parque.json, driven by the stand-in app of tests/js_app.py. Run with
node; skipped without it."""

import json
import re
import unittest

from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT
from tests import js_app
from test_lens_panel_js import NODE, run

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
const { setCountry } = await import('./web/js/app/country.js');
const M = await import('./web/js/ext/parque/model.js');
const out = (x) => console.log(JSON.stringify(x));
const lang = (l) => setCountry({ country: { id: 'es', lang: l, locale: l === 'es' ? 'es-ES' : 'en-IE', currency: 'EUR' } }, null);
lang('es');
// Cells 1, 2 and 4 of a six-cell grid: 1 all Máxima for wind, 2 a quarter, 4 none; for the sun, 4 is all Baja.
const DOC = { cells: [1, 2, 4], step_km: 0.5,
  counts: { eolica: [10, 0, 0, 0, 0, 1, 1, 1, 0, 1, 0, 0, 0, 3, 5], solar: [0, 0, 0, 0, 10, 2, 0, 0, 0, 2, 0, 0, 0, 0, 8] } };
const P = (cell, r, s) => ({ cell, r, s });
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class LensTest(unittest.TestCase):
    def test_the_lens_values_per_technology(self):
        got = model("out([M.lensValues(DOC, 'eolica', 6), M.lensValues(DOC, 'solar', 6), M.maximaPct([0, 0, 0, 0, 0])]);")
        self.assertEqual(got, [[None, 100, 25, None, 0, None], [None, 0, 50, None, 0, None], None])

    def test_the_resource_as_the_lenses_show_it(self):
        got = model("out([M.shown('eolica', 7.449), M.shown('eolica', 7.45), M.shown('solar', 1833.5), M.shown('solar', null)]);")
        self.assertEqual(got, [7.4, 7.5, 1834, None])  # toFixed: 7.45 is 7.4500000000000002 in binary

    def test_players_leave_out_hexes_missing_either_value(self):
        got = model("out(M.players([null, 40, 10, null], [7.44, 6.96, null, 8], 'eolica'));")
        self.assertEqual(got, [{"cell": 1, "r": 7.0, "s": 40}])


@unittest.skipUnless(NODE, "node is not installed")
class GameTest(unittest.TestCase):
    def test_who_beats_whom(self):
        got = model("""
          const all = [P(0, 7, 50), P(1, 7, 50), P(2, 8, 50), P(3, 7, 40), P(4, 6, 10), P(5, 9, 60)];
          out(all.map((p) => M.beaters(all, p).map((q) => q.cell)));""")
        # equal on both is no win; ≥ and ≤ with one strictly better is; 5 has more wind but more Máxima
        self.assertEqual(got, [[2, 3], [2, 3], [], [], [], []])

    def test_the_frontier_with_ties(self):
        got = model("""
          const all = [P(0, 7, 50), P(1, 7, 50), P(2, 8, 50), P(3, 7, 40), P(4, 6, 10), P(5, 9, 60), P(6, 9, 60),
                       P(7, 6, 10), P(8, 5, 10), P(9, 8, 40)];
          const brute = all.filter((p) => !M.beaters(all, p).length).map((p) => p.cell).sort((a, b) => a - b);
          out([M.frontier(all), brute, M.frontier([])]);""")
        # 9 (8, 40) beats 2 and 3; 5 and 6 tie at the top; 4 and 7 tie at the lowest %; 8 has less wind than them
        self.assertEqual(got, [[4, 5, 6, 7, 9], [4, 5, 6, 7, 9], []])

    def test_the_frontier_matches_brute_force_on_random_players(self):
        got = model("""
          let seed = 7; const rnd = (n) => (seed = (seed * 16807) % 2147483647) % n;
          const all = Array.from({ length: 400 }, (_, i) => P(i, rnd(30) / 10, rnd(20) * 5));
          out([M.frontier(all), all.filter((p) => !M.beaters(all, p).length).map((p) => p.cell)]);""")
        self.assertEqual(got[0], got[1])
        self.assertTrue(got[0])

    def test_rank(self):
        got = model("out(M.rank([P(0, 5, 0), P(1, 6, 0), P(2, 6, 0), P(3, 7, 0)], 6));")
        self.assertEqual(got, {"below": 1, "above": 1, "total": 4})


SENTENCES = """
  const res = { eolica: [3.2, 5.5, 7.44, 9.8, 0.6], solar: [1210, 1500, 1834, 2005, 1700] };
  const ranks = [{ below: 0, above: 5842, total: 5843 }, { below: 0, above: 9, total: 10 }, { below: 8, above: 1, total: 10 }, { below: 9, above: 0, total: 10 },
                 { below: 5832, above: 10, total: 5843 }, { below: 400, above: 5400, total: 5843 }];
  const counts = [[0, 0, 0, 3, 5], [10, 0, 0, 0, 0], [3, 1, 1, 0, 3], [1, 0, 0, 0, 345], [300, 2, 0, 0, 1]];
  const out_ = {};
  for (const l of ['es', 'en']) {
    lang(l);
    out_[l] = [];
    for (const tech of M.TECHS) {
      for (const r of res[tech]) out_[l].push(M.resourceLine(tech, M.shown(tech, r)));
      for (const k of ranks) out_[l].push(M.rankLine(tech, k));
      for (const c of counts) out_[l].push(M.sensitivityLine(tech, c), M.dominantLine(c));
      for (const n of [0, 1, 2, 43, 118, 2500]) out_[l].push(M.verdictLine(tech, n));
    }
    for (const mw of [null, 0.4, 12.3, 118, 1450]) out_[l].push(...M.builtLines(mw, mw === 12.3));
  }
  out(out_);
"""


@unittest.skipUnless(NODE, "node is not installed")
class CardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = model(SENTENCES)

    def test_every_sentence_keeps_the_webs_copy_rules(self):
        for lang, lines in self.lines.items():
            for s in lines:
                with self.subTest(lang=lang, s=s):
                    self.assertEqual(web_problems(s, lang), [], s)
                    self.assertTrue((s[0].isupper() or s[0].isdigit()) and s.endswith("."), s)
                    self.assertNotIn("{", s)

    def test_the_sentences_in_spanish(self):
        es = self.lines["es"]
        for s in ["Aquí el viento sopla a más de 7 m/s.", "Aquí el viento sopla a 0,6 m/s.",
                  "Aquí caen más de 1800 kWh por metro cuadrado al año.", "Ningún hexágono de España tiene más viento.",
                  "Sopla más que en el 80 % de los hexágonos de España.", "El 90 % de los hexágonos de España tiene más viento.",
                  "Casi ningún hexágono de España tiene más viento.",
                  "El Ministerio desaconseja casi todo este suelo para una planta solar.",
                  "El Ministerio no desaconseja ningún trozo de este suelo.",
                  "El Ministerio desaconseja todo este suelo para un parque eólico.",
                  "El Ministerio desaconseja casi el 38 % de este suelo para una planta solar.",
                  "El Ministerio desaconseja el 0,3 % de este suelo para un parque eólico.",
                  "Lo que más hay aquí es sensibilidad baja.", "Lo que más hay aquí es sensibilidad máxima.",
                  "Casi todos los hexágonos de España tienen más viento.",
                  "Ningún hexágono te gana en viento y en suelo a la vez: estás en la frontera.",
                  "Un hexágono te gana en sol y en suelo a la vez.", "Casi 120 hexágonos te ganan en viento y en suelo a la vez.",
                  "43 hexágonos te ganan en sol y en suelo a la vez.",
                  "La lista de centrales no tiene ninguna renovable aquí.", "Ya hay 0,4 MW renovables en este hexágono.",
                  "Ya hay casi 1500 MW renovables en este hexágono.", "En Canarias esa lista está muy incompleta."]:
            self.assertIn(s, es)

    def test_the_sentences_in_english(self):
        en = self.lines["en"]
        for s in ["The wind here blows at over 7 m/s.", "The sun here brings over 1,800 kWh per square metre a year.",
                  "It blows harder than in 80% of Spain's hexes.", "90% of Spain's hexes have more sun.",
                  "The Ministry discourages almost 38% of this land for a solar plant.",
                  "Most of the land here is of low sensitivity.", "Most of the land here is of the highest sensitivity.",
                  "No hex beats you on wind and land at once: you are on the frontier.",
                  "Almost 120 hexes beat you on wind and land at once.",
                  "There are already 0.4 MW of renewables in this hex."]:
            self.assertIn(s, en)

    def test_a_tie_for_the_most_common_class_goes_to_the_more_sensitive(self):
        self.assertIn("Lo que más hay aquí es sensibilidad máxima.", model("out([M.dominantLine([3, 0, 0, 0, 3])]);"))


@unittest.skipUnless(NODE, "node is not installed")
class LinkAndStorageTest(unittest.TestCase):
    def test_the_hash_round_trip_and_junk(self):
        got = model("""
          const ok = (c) => c === 1234;
          out([['eolica', 'solar', 'solar-1234', 'eolica-1234', 'solar-99', 'viento', 'solar-', 'solar-1e3', '', null,
                'solar-12345678', 'eolica-1234-1'].map((v) => M.parseHash(v, ok)),
               [{ tech: 'solar', cell: 1234 }, { tech: 'eolica', cell: null }].map(M.formatHash)]);""")
        self.assertEqual(got[0], [{"tech": "eolica", "cell": None}, {"tech": "solar", "cell": None},
                                  {"tech": "solar", "cell": 1234}, {"tech": "eolica", "cell": 1234},
                                  {"tech": "solar", "cell": None}, None, None, None, None, None, None, None])
        self.assertEqual(got[1], ["solar-1234", "eolica"])

    def test_the_stored_best_is_cleaned(self):
        got = model("""
          const ok = (c) => c < 100;
          out([{ eolica: 5, solar: 7 }, { eolica: '5', solar: 7.5 }, { eolica: -1, solar: 500, x: 3 }, [5], null, 'x',
               { eolica: 99 }].map((r) => M.cleanBest(r, ok)));""")
        self.assertEqual(got, [{"eolica": 5, "solar": 7}, {}, {}, {}, {}, {}, {"eolica": 99}])

    def test_a_better_site_replaces_the_stored_one(self):
        got = model("""const by = (c) => ({ 1: 3, 2: 0, 3: 3 })[c];
          out([M.better(by, 1, undefined), M.better(by, 2, 1), M.better(by, 3, 1), M.better(by, 1, 2), M.better(by, 1, 1)]);""")
        self.assertEqual(got, [True, True, False, False, False])

    def test_the_sample(self):
        self.assertEqual(model("out(M.sample([100, 20, 0, 0, 226], 0.5));"), {"n": 346, "km2": 87})


def extension(link: str, body: str = "", data=("parque",)):
    script = js_app.app_script("parque", list(data)) + f"""
        const loads = [];
        app.loadData = async (n) => {{ loads.push(n); return read(n); }};
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('parque');
        const got = {{ installed: !!l, open: app.state.lens?.id ?? null, mode: app.mode ?? null, loads: [...new Set(loads)],
          heading: l?.heading ?? null, hash: location.hash }};
        {body}
        out(got);
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "parque.json").exists(), "sites/es/data/parque.json is not built")
class ExtensionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "parque.json").read_text())
        cls.cell = cls.doc["cells"][2000]

    def test_a_map_without_the_file_gets_no_lens(self):
        got = extension("#lens=parque", data=())
        self.assertEqual((got["installed"], got["loads"]), (False, []))

    def test_the_link_opens_the_panel_on_its_technology_and_hex(self):
        got = extension(f"#lens=parque&parque=solar-{self.cell}", f"""
            const M = await import('./web/js/ext/parque/model.js');
            got.values = l.values.filter((v) => v != null).length;
            got.same = JSON.stringify(l.values) === JSON.stringify(M.lensValues(read('parque'), 'solar', l.values.length));
            got.card = dock.querySelector('[data-card]').innerHTML;
            got.highlight = [...(app.state.highlight?.cells ?? [])];""")
        self.assertEqual((got["open"], got["mode"]), ("parque", "parque"))
        self.assertEqual(got["loads"], ["parque"])
        self.assertTrue(got["same"])
        self.assertEqual(got["values"], len(self.doc["cells"]))
        self.assertEqual(got["heading"], "Tierra desaconsejada para una planta solar")
        self.assertIn(f"parque=solar-{self.cell}", got["hash"])
        self.assertEqual(got["highlight"], [self.cell])
        self.assertIn("Aquí caen", got["card"])
        self.assertIn("Cifras exactas y fuentes", got["card"])
        for p in re.findall(r"<p>([^<]+)</p>", got["card"].split("<details")[0]):
            self.assertEqual(web_problems(p, "es"), [], p)

    def test_a_tap_places_the_park_and_the_frontier_dims_the_rest(self):
        got = extension("#lens=parque", f"""
            app.emit('mapclick', {{ cell: {self.cell}, city: null }});
            await settle();
            got.after = location.hash;
            dock.onclick({{ target: {{ closest: (s) => (s === '[data-frontier]' ? {{}} : null) }} }});
            got.frontier = app.state.highlight;
            got.frontierCells = [...(app.state.highlight?.cells ?? [])].length;""")
        self.assertIn(f"parque=eolica-{self.cell}", got["after"])
        self.assertTrue(got["frontier"]["dimOthers"])
        self.assertGreater(got["frontierCells"], 0)

    def test_junk_in_the_link_falls_back_to_wind(self):
        got = extension("#lens=parque&parque=nuclear-5")
        self.assertEqual(got["heading"], "Tierra desaconsejada para un parque eólico")
        self.assertIn("parque=eolica", got["hash"])
        self.assertNotIn("nuclear", got["hash"])


if __name__ == "__main__":
    unittest.main()
