"""«¿Tren o coche?» in the browser: web/js/ext/trenCoche/model.js on the made-up Spain of tests/tren_fixture.py (which
train figure «De A a B» shows, the car of rutas/model.js against the file, the game's draw, the verdicts and every
sentence through game_copy.web_problems), and the lens web/js/ext/trenCoche/index.js on Spain's data. Run with node;
skipped without it."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import tren_fixture as F
from pipeline.build import game_copy as copy
from pipeline.build import spain_tren_coche as TC
from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
DATA = ROOT / "sites/es/data"


def run(folder: Path, body: str, lang: str = "es"):
    script = f"""
import {{ readFileSync }} from 'node:fs';
import {{ setCountry }} from './web/js/app/country.js';
const out = (x) => console.log(JSON.stringify(x));
const file = (n) => JSON.parse(readFileSync({json.dumps(str(folder))} + '/' + n + '.json', 'utf8'));
setCountry({{ country: {{ id: 'es', lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')},
                         data: ['rutas', 'tren_coche'] }} }}, null);
const TC = await import('./web/js/ext/trenCoche/model.js');
const R = await import('./web/js/ext/rutas/model.js');
const doc = file('tren_coche'), td = TC.decode(doc);
const world = file('world'), net = R.decode(file('rutas'), world.grid), cities = file('cities');
{body}
"""
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.doc = F.build(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def go(self, body, lang="es"):
        return run(self.dir, body, lang)

    def test_which_train_figure_on_every_branch(self):
        V, S, B, T, M = F.cell(6), F.cell(13), F.cell(9), F.cell(4), F.cell(1)
        got = self.go(f"""
            const f = (a, b) => TC.trainFor(td, a, b);
            const noPair = TC.decode(doc); noPair.pairs.delete('2|3');
            out({{ to: f({V}, {M}), from: f({M}, {V}), pair: f({V}, {S}), back: f({S}, {V}), scope: f({V}, {B}),
                   same: f({V}, {V}), noStation: f({F.cell(9, 1)}, {M}), noPair: TC.trainFor(noPair, {V}, {S}),
                   viaToledo: f({T}, {V}).min }});
        """)
        d = self.doc
        self.assertEqual((got["to"]["kind"], got["to"]["min"]), ("to", d["train_to"][V]))
        self.assertEqual(got["to"]["station"], F.NAMES["V"])
        self.assertEqual(got["to"]["journey"]["madrid"], F.NAMES["M"])
        self.assertEqual((got["from"]["kind"], got["from"]["min"]), ("from", d["train_from"][V]))
        self.assertNotEqual(got["to"]["min"], got["from"]["min"])  # never one direction for the other
        self.assertEqual((got["pair"]["kind"], got["pair"]["min"], got["pair"]["journey"]["min"]), ("pair", 40, 40))
        self.assertEqual(got["pair"]["journey"]["alight"], F.NAMES["S"])
        self.assertEqual((got["back"]["min"], got["back"]["journey"]["changes"]), (135, 1))
        self.assertEqual(got["scope"], {"none": "scope"})
        self.assertEqual(got["same"], {"none": "scope"})
        self.assertEqual(got["noStation"], {"kind": "to", "none": "noStation"})
        self.assertEqual(got["noPair"], {"kind": "pair", "none": "noPair"})
        self.assertEqual(got["viaToledo"], 10)

    def test_the_car_of_the_route_panel_is_the_files(self):
        got = self.go("""
            const res = R.dijkstra(net, R.anchorOf(net, doc.madrid).k);
            out(doc.car.map((c, cell) => {
              const r = R.route(net, doc.madrid, cell, res);
              return r == null || r.unreachable ? null : r.same ? 0 : r.s;
            }));
        """)
        self.assertEqual(got, self.doc["car"])

    def test_categories_and_verdicts_match_the_builder(self):
        got = self.go("""
            out({ cats: doc.train_to.map((t, c) => TC.category(td, t, doc.car[c])),
                  v: [[30, 44], [30, 45], [45, 30], [62, 76]].map(([t, c]) => TC.verdict(td, t, c * 60)),
                  ahead: [[100, 125], [100, 120], [150, 105]].map(([t, c]) => TC.ahead(td, t, c * 60)) });
        """)
        self.assertEqual(got["cats"], self.doc["lens"]["values"])
        self.assertEqual(got["v"], ["tie", "train", "car", "train"])
        self.assertEqual(got["ahead"], ["train", None, "car"])

    def test_the_game_draws_from_the_builders_pool(self):
        got = self.go("""
            const seen = new Map();
            for (let s = 0; s < 40; s++) {
              const g = TC.gamePair(td, net, cities, () => s / 40);
              seen.set(`${g.a.id}|${g.b.id}`, { winner: g.winner, km: Math.hypot(g.a.x - g.b.x, g.a.y - g.b.y),
                                                 train: g.train.min, car: g.carS, chain: g.route.chain.length > 1 });
            }
            out({ seen: [...seen], km: R.GAME_MIN_KM });
        """)
        ids = [a["id"] for a in self.doc["areas"]]
        pool = {f"{ids[a]}|{ids[b]}": w for a, b, w in TC.game_pool(self.doc, F.rutas_doc(), F.CITIES)}
        self.assertEqual({k: v["winner"] for k, v in got["seen"]}, pool)
        self.assertEqual(got["km"], self.doc["params"]["game_km"])
        for _, g in got["seen"]:
            self.assertGreater(g["km"], got["km"])
            slow, fast = max(g["train"] * 60, g["car"]), min(g["train"] * 60, g["car"])
            self.assertGreaterEqual(slow - fast, 0.2 * slow - 300)  # the margin, on figures rounded to 5 min
            self.assertTrue(g["chain"])

    def test_tooltip(self):
        got = self.go(f"out([{F.cell(6)}, {F.BORROWER}, {F.cell(9, 1)}, {F.cell(15)}].map((c) => TC.tipLines(td, c, (p) => 'término de ' + p)));")
        self.assertEqual(got[0], ["Tren 1 h 30 min · Coche 1 h 15 min", f"El tren sale de {F.NAMES['V']}"])
        self.assertEqual(got[1][-1], f"El coche sale de Pueblo {F.LENDER} (Madrid), el hexágono más cercano con carretera")
        self.assertEqual(len(got[2]), 1)  # car only
        self.assertEqual(got[3], [])  # the island

    def test_every_sentence_keeps_the_game_rules(self):
        for lang in ("es", "en"):
            got = self.go("""
                const reasons = [{ none: 'scope' }, { none: 'noPair', kind: 'pair' }, { none: 'noStation', kind: 'to' },
                                 { none: 'noStation', kind: 'from' }].map((r) => TC.reasonText(td, r));
                const reveals = [true, false].flatMap((right) => ['train', 'car'].map((winner) => TC.revealText({ right, winner })));
                out([...['train', 'car', 'tie'].map((w) => TC.verdictText(td, w)), ...reasons, ...reveals,
                     TC.questionText('València', 'Sevilla'), TC.tallyText({ n: 1, right: 1 }), TC.tallyText({ n: 12, right: 7 })]);
            """, lang)
            self.assertEqual(len(got), 14)
            for text in got:
                for sentence in re.split(r"(?<=\.)\s+", text):
                    self.assertEqual(copy.web_problems(sentence, lang), [], (lang, sentence))
            self.assertNotIn("trenCoche.", " ".join(got))


@unittest.skipUnless(NODE and (DATA / "tren_coche.json").exists(), "node is not installed or tren_coche.json not built")
class LensTest(unittest.TestCase):
    def open(self, link, then="", data=("rutas", "transit", "tren_coche"), lang="es"):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')},
                                     data: {json.dumps(list(data))} }} }}, null);
            globalThis.location = {{ hash: '' }};
            const app = spainApp({json.dumps(link)});
            const loads = [];
            const real = app.loadData;
            app.loadData = async (n) => (loads.push(n), real(n));
            app.lensById.set('coche', {{ id: 'coche', group: 'life' }});
            (await import('./web/js/ext/trenCoche/index.js')).install(app);
            const l = app.lensById.get('tren_coche');
            const valencia = file('cities').find((c) => c.id === '46250').cell;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            out({{ has: !!l, lens: app.state.lens?.id ?? null, loads, cats: l?.categories.length ?? null,
                   painted: l?.values.filter((v) => v != null).length ?? null, tip: l?.tip?.(valencia) ?? null,
                   hash: location.hash, res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_loads_once_and_tells_both_times(self):
        got = self.open("#lens=tren_coche")
        self.assertEqual((got["has"], got["lens"], got["loads"], got["cats"]), (True, "tren_coche", ["tren_coche"], 6))
        self.assertGreater(got["painted"], 5000)
        self.assertRegex(got["tip"][0], r"^Tren \d h( \d+ min)? · Coche \d h( \d+ min)?$")
        self.assertIn("València", got["tip"][1])

    def test_the_map_can_paint_it_before_and_after_the_file(self):
        # world.js applyLens reads the ramp and the domain: a lens without them breaks the switch to it.
        got = self.open("#lens=tren_coche", """
            const { applyLens } = await import('./web/js/world.js');
            const n = app.w.grid.size;
            const fake = { grid: app.w.grid, raw: { owner: app.w.raw.owner }, terrainColors: new Array(n).fill([90, 90, 90]),
                           water: new Array(n).fill(false), shadeK: new Array(n).fill(0) };
            const before = { ...l, values: new Array(n).fill(null), domain: null, ramp: ['#8a8a8a', '#8a8a8a'] };
            applyLens(fake, before, null);
            applyLens(fake, l, null);
            const res = { ramp: l.ramp, domain: l.domain, colours: l.categories.map((c) => c.color) };
        """)
        r = got["res"]
        self.assertEqual(r["ramp"], r["colours"])
        self.assertEqual(r["domain"], [0, 5])

    def test_a_click_opens_the_route_panel_to_madrid(self):
        got = self.open("#lens=tren_coche", """
            const mouse = app.emit('mapclick', { cell: valencia, city: null, pointerType: 'mouse' });
            const viaMouse = location.hash;
            location.hash = '';
            const first = app.emit('mapclick', { cell: valencia, city: null, pointerType: 'touch' });
            const afterFirst = location.hash;
            const second = app.emit('mapclick', { cell: valencia, city: null, pointerType: 'touch' });
            const sea = app.emit('mapclick', { cell: 0, city: null, pointerType: 'mouse' });
            const res = { mouse, viaMouse, first, afterFirst, second, sea };
        """)
        r = got["res"]
        cell = json.loads((DATA / "cities.json").read_text())[2]["cell"]
        self.assertEqual((r["mouse"], r["viaMouse"]), (True, f"#lens=coche&desde=h{cell}&hasta=28079"))
        self.assertEqual((r["first"], r["afterFirst"], r["second"]), (False, "", True))  # a phone's first tap: the tooltip
        self.assertFalse(r["sea"])

    def test_english(self):
        got = self.open("#lens=tren_coche", lang="en")
        self.assertRegex(got["tip"][0], r"^Train .* · Car ")

    def test_nothing_without_the_file(self):
        got = self.open("#lens=tren_coche", data=("rutas", "transit"))
        self.assertFalse(got["has"])
        self.assertEqual(got["loads"], [])


if __name__ == "__main__":
    unittest.main()
