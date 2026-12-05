"""«Pon tu parque» in the browser: the rules of web/js/ext/parque/model.js on toy data (the lens's per cent, who beats
whom and the frontier, the card's sentences in both languages under the web's copy rules, the link, the stored best
site), and the extension (index.js) on Spain's parque.json, driven by the stand-in app of tests/js_app.py. Run with
node; skipped without it."""

import json
import re
import unittest

from pipeline.build.game_copy import web_problems
from pipeline.core.hexgrid import land_cells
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
// The land hexes 1, 2 and 4 of a six-cell grid, the file's rows (A467): 1 all Máxima for wind, 2 a quarter, 4 none;
// for the sun, 4 is all Baja.
const CELLS = [1, 2, 4];
const DOC = { step_km: 0.5,
  counts: { eolica: [10, 0, 0, 0, 0, 1, 1, 1, 0, 1, 0, 0, 0, 3, 5], solar: [0, 0, 0, 0, 10, 2, 0, 0, 0, 2, 0, 0, 0, 0, 8] } };
const P = (cell, r, s) => ({ cell, r, s });
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class LensTest(unittest.TestCase):
    def test_the_lens_values_per_technology(self):
        got = model("out([M.lensValues(DOC, CELLS, 'eolica', 6), M.lensValues(DOC, CELLS, 'solar', 6), M.maximaPct([0, 0, 0, 0, 0])]);")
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
  // the last two are real hexes whose commonest class is under half: Albacete for the sun (Alta 43 %) and La Hoz de
  // la Vieja for the wind (Máxima 46.6 %)
  const counts = [[0, 0, 0, 3, 5], [10, 0, 0, 0, 0], [3, 1, 1, 0, 3], [1, 0, 0, 0, 345], [300, 2, 0, 0, 1],
                  [103, 0, 149, 11, 85], [466, 0, 0, 428, 106]];
  const out_ = {};
  for (const l of ['es', 'en']) {
    lang(l);
    out_[l] = [];
    for (const tech of M.TECHS) {
      for (const r of res[tech]) out_[l].push(M.resourceLine(tech, M.shown(tech, r)));
      for (const k of ranks) out_[l].push(M.rankLine(tech, k));
      for (const c of counts) out_[l].push(M.sensitivityLine(tech, c), M.dominantLine(c));
      for (const n of [0, 1, 2, 43, 118, 2500]) out_[l].push(M.verdictLine(tech, n));
      for (const k of [{ share: 99, top: true }, { share: 51 }, { share: 50, top: true }]) out_[l].push(M.verdictLine(tech, 0, k));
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
                  "Lo que más hay aquí es sensibilidad alta.",
                  "Ningún hexágono es mejor sitio según la regla del juego: estás en la frontera.",
                  "Un hexágono es mejor sitio según la regla del juego.",
                  "Casi 120 hexágonos son mejores sitios según la regla del juego.",
                  "43 hexágonos son mejores sitios según la regla del juego.",
                  "Estás en la frontera solo porque ningún hexágono tiene más sol; el Ministerio desaconseja la mayor "
                  "parte de este suelo.",
                  "Estás en la frontera porque todos los hexágonos con más viento tienen más suelo desaconsejado; el "
                  "Ministerio desaconseja la mayor parte de este.",
                  "La lista de centrales no tiene ninguna renovable aquí.", "Ya hay 0,4 MW renovables en este hexágono.",
                  "Ya hay casi 1500 MW renovables en este hexágono.", "En Canarias esa lista está muy incompleta."]:
            self.assertIn(s, es)

    def test_the_sentences_in_english(self):
        en = self.lines["en"]
        for s in ["The wind here blows at over 7 m/s.", "The sun here brings over 1,800 kWh per square metre a year.",
                  "It blows harder than in 80% of Spain's hexes.", "90% of Spain's hexes have more sun.",
                  "The Ministry discourages almost 38% of this land for a solar plant.",
                  "The commonest sensitivity class here is low.", "The commonest sensitivity class here is the highest.",
                  "The commonest sensitivity class here is high.",
                  "No hex is a better site by the rule of the game: you are on the frontier.",
                  "Almost 120 hexes are better sites by the rule of the game.",
                  "You are on the frontier only because no hex has more sun; the Ministry discourages most of this land.",
                  "You are on the frontier because every hex with more wind has more discouraged land; the Ministry "
                  "discourages most of this land.",
                  "There are already 0.4 MW of renewables in this hex."]:
            self.assertIn(s, en)

    def test_the_commonest_class_is_never_called_a_majority(self):
        # the Albacete hex has Alta at 43 % and La Hoz de la Vieja Máxima at 46.6 %: neither is «most of the land»
        self.assertFalse([s for s in self.lines["en"] if s.startswith("Most of")])

    def test_half_the_land_in_maxima_is_not_most_of_it(self):
        es = self.lines["es"]
        self.assertEqual(es.count("Ningún hexágono es mejor sitio según la regla del juego: estás en la frontera."), 4)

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

    def test_among_as_many_beaters_less_land_in_maxima_wins(self):
        # 4 and 5 are both unbeaten (Icod de los Vinos, 99 %, and a hex at 0 %); 6 has as many beaters and as much land
        got = model("""const by = () => 0, share = (c) => ({ 4: 99, 5: 0, 6: 0 })[c];
          out([M.better(by, 5, 4, share), M.better(by, 4, 5, share), M.better(by, 6, 5, share), M.better(by, 5, 4)]);""")
        self.assertEqual(got, [True, False, False, False])

    def test_a_players_figures(self):
        got = model("""const p = { r: 1938, s: 5 }, w = { r: 9.2, s: 51 };
          const a = [M.figures('solar', p), M.figures('eolica', w)]; lang('en');
          out([...a, M.figures('solar', p), M.figures('eolica', w)]);""")
        self.assertEqual(got, ["1938 kWh/m² · 5\u00a0%", "9,2 m/s · 51\u00a0%", "1,938 kWh/m² · 5%", "9.2 m/s · 51%"])

    def test_the_sample(self):
        self.assertEqual(model("out(M.sample([100, 20, 0, 0, 226], 0.5));"), {"n": 346, "km2": 87})


def extension(link: str, body: str = "", data=("parque",), pre: str = ""):
    """The extension at `link` on the stand-in app, with an in-memory localStorage (`store`) and the map's flights
    recorded (`flights`: the cells of each mark flown to); `pre` runs before the page loads."""
    script = js_app.app_script("parque", list(data)) + f"""
        const loads = [], flights = [], store = new Map();
        globalThis.localStorage = {{ getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)) }};
        app.loadData = async (n) => {{ loads.push(n); return read(n); }};
        app.highlightBounds = (m) => (flights.push([...m.cells]), {{ x0: 0, y0: 0, x1: 1, y1: 1 }});
        const stored = () => JSON.parse([...store].find(([k]) => k.endsWith('.parque'))?.[1] ?? 'null');
        const click = (cell) => app.emit('mapclick', {{ cell, city: null }});
        const press = (sel, data = {{}}) => dock.onclick({{ target: {{ closest: (s) => (s === sel ? {{ dataset: data }} : null) }} }});
        {pre}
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
        cls.cells = land_cells(json.loads((DATA / "world.json").read_text())["owner"])  # the file's rows (A467)
        cls.cell = cls.cells[2000]

    def test_a_map_without_the_file_gets_no_lens(self):
        got = extension("#lens=parque", data=())
        self.assertEqual((got["installed"], got["loads"]), (False, []))

    def test_the_link_opens_the_panel_on_its_technology_and_hex(self):
        got = extension(f"#lens=parque&parque=solar-{self.cell}", f"""
            const M = await import('./web/js/ext/parque/model.js'), {{ landCells }} = await import('./web/js/hex.js');
            got.values = l.values.filter((v) => v != null).length;
            got.same = JSON.stringify(l.values) === JSON.stringify(M.lensValues(read('parque'), landCells(world.owner), 'solar', l.values.length));
            got.card = dock.querySelector('[data-card]').innerHTML;
            got.highlight = [...(app.state.highlight?.cells ?? [])];""")
        self.assertEqual((got["open"], got["mode"]), ("parque", "parque"))
        self.assertEqual(got["loads"], ["parque"])
        self.assertTrue(got["same"])
        solar = self.doc["counts"]["solar"]
        self.assertEqual(got["values"], sum(any(solar[5 * k:5 * k + 5]) for k in range(len(self.cells))))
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


    def test_a_link_flies_to_its_hex_and_stores_nothing(self):
        got = extension(f"#lens=parque&parque=solar-{self.cell}", """
            got.flights = flights; got.stored = stored();
            got.best = dock.querySelector('[data-best]').innerHTML;""")
        self.assertEqual(got["flights"], [[self.cell]])
        self.assertIsNone(got["stored"])
        self.assertEqual(got["best"], "")

    def test_a_link_with_a_camera_does_not_fly(self):
        got = extension(f"#lens=parque&parque=solar-{self.cell}&at=500,600,2", "got.flights = flights;")
        self.assertEqual(got["flights"], [])

    def test_only_a_click_stores_the_best_site(self):
        got = extension(f"#lens=parque&parque=eolica-{self.cell}", f"""
            const steps = [stored()];
            press('[data-tech]', {{ tech: 'solar' }});
            await settle();
            steps.push(stored());
            click({self.cell});
            steps.push(stored());
            press('[data-fly]', {{ fly: '{self.cells[10]}' }});
            steps.push(stored());
            got.steps = steps;
            got.best = dock.querySelector('[data-best]').innerHTML;""")
        self.assertEqual(got["steps"][:2], [None, None])
        self.assertEqual(got["steps"][2], {"solar": self.cell})
        self.assertEqual(got["steps"][3], {"solar": self.cell})

    def test_the_technology_stays_in_the_link_while_the_lens_is_on(self):
        # closing the panel turns the lens off and the key goes; the lens back on keeps the technology on screen
        got = extension(f"#lens=parque&parque=solar-{self.cell}", """
            app.setMode(null);
            await settle();
            got.closed = location.hash;
            app.setLens('parque');
            await settle();
            got.reopened = [location.hash, l.heading];""")
        self.assertNotIn("parque=", got["closed"])
        self.assertEqual(got["reopened"], ["#lens=parque&parque=solar", "Tierra desaconsejada para una planta solar"])

    def test_a_failed_load_offers_to_try_again(self):
        got = extension("#lens=parque", """
            got.failed = dock.querySelector('[data-card]').innerHTML;
            app.loadData = async (n) => read(n);
            press('[data-retry]');
            for (let i = 0; i < 4; i++) await tick();
            got.retried = dock.querySelector('[data-card]').innerHTML;""",
                        pre="app.loadData = async () => { throw new Error('offline'); };")
        self.assertIn("data-retry", got["failed"])
        self.assertIn("No se pudo cargar", got["failed"])
        self.assertIn("Elige un hexágono", got["retried"])


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "parque.json").exists(), "sites/es/data/parque.json is not built")
class FrontierTest(unittest.TestCase):
    """The frontier on Spain's data: its ends with most land in Máxima (Icod de los Vinos for the sun, Pájara for the
    wind) say why they are there, the stored best site moves to the low-sensitivity end, the panel lists the frontier
    with figures, and the fold's beaters carry theirs."""

    @classmethod
    def setUpClass(cls):
        cls.got = extension("#lens=parque", """
            const M = await import('./web/js/ext/parque/model.js'), { landCells } = await import('./web/js/hex.js');
            const doc = read('parque'), lens = (id) => read(`lenses/${id}`).values;
            const game = (tech) => {
              const all = M.players(M.lensValues(doc, landCells(world.owner), tech, lens('wind_speed').length), lens(M.RESOURCE[tech]), tech);
              const by = new Map(all.map((p) => [p.cell, p]));
              return { all, front: M.frontier(all).map((c) => by.get(c)) };
            };
            const card = () => dock.querySelector('[data-card]').innerHTML;
            const sun = game('solar'), wind = game('eolica');
            const top = sun.front.reduce((a, b) => (b.r > a.r ? b : a));
            const low = sun.front.reduce((a, b) => (b.s < a.s ? b : a));
            const mid = wind.front.find((p) => p.s > 50 && M.rank(wind.all, p.r).above);
            got.sizes = { eolica: wind.front.length, solar: sun.front.length };
            got.top = top; got.low = low; got.mid = mid;
            click(mid.cell);
            got.mid_card = card();
            press('[data-tech]', { tech: 'solar' });
            click(low.cell);
            click(top.cell);
            got.top_card = card();
            got.stored = stored();
            press('[data-frontier]');
            got.front_list = dock.querySelector('[data-front-list]').innerHTML;
            got.front_hidden = dock.querySelector('[data-front-list]').hidden;
            const worst = sun.all.reduce((a, b) => (M.beaters(sun.all, b).length > 3 && b.s > a.s ? b : a), sun.all[0]);
            press('[data-frontier]');
            click(worst.cell);
            got.worst_card = card();""")

    def test_an_end_of_the_frontier_with_most_land_discouraged_says_why(self):
        self.assertGreater(self.got["top"]["s"], 50)
        self.assertIn("Estás en la frontera solo porque ningún hexágono tiene más sol", self.got["top_card"])
        self.assertIn("Estás en la frontera porque todos los hexágonos con más viento tienen más suelo desaconsejado",
                      self.got["mid_card"])

    def test_the_best_site_moves_to_the_low_sensitivity_end(self):
        self.assertEqual(self.got["stored"], {"eolica": self.got["mid"]["cell"], "solar": self.got["low"]["cell"]})

    def test_the_panel_lists_the_frontier_with_its_figures(self):
        self.assertFalse(self.got["front_hidden"])
        items = re.findall(r'data-fly="(\d+)">([^<]+)</button>', self.got["front_list"])
        self.assertEqual(len(items), self.got["sizes"]["solar"])
        self.assertEqual(int(items[0][0]), self.got["top"]["cell"])  # most sun first
        for _, label in items:
            self.assertRegex(label, r"^[^·]+ · \d+ kWh/m² · \d+\u00a0%$")

    def test_the_beaters_carry_their_figures(self):
        listed = re.search(r'<ol class="pq-beaters">(.*?)</ol>', self.got["worst_card"], re.S).group(1)
        labels = re.findall(r">([^<]+)</button>", listed)
        self.assertTrue(labels)
        for label in labels:
            self.assertRegex(label, r" · \d+ kWh/m² · \d+\u00a0%$")

    def test_the_frontier_sizes_match_the_check(self):
        from pipeline.build import spain_parque
        self.assertEqual(spain_parque.frontier_sizes(DATA), self.got["sizes"])


if __name__ == "__main__":
    unittest.main()
