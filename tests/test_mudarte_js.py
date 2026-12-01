"""«¿Dónde te mudarías?» in the browser: the rules (web/js/ext/mudarte/model.js) on made-up criteria, and the extension
(web/js/ext/mudarte/index.js) on Spain's data in the stand-in app of tests/js_app.py: links that open the panel with a
choice, the hash a change writes, Back, closing, and a map without mudarte.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import app_script, run as run_app

NODE = shutil.which("node")
MUDARTE = ROOT / "sites/es/data/mudarte.json"

DOC = {
    "cities": ["a", "b", "c", "d"],
    "criteria": [
        {"id": "alquiler", "group": "dinero", "dir": "less", "format": "eur", "decimals": 0, "per": "mes",
         "field": "median_rent"},
        {"id": "invierno", "group": "clima", "dir": "more", "format": "float", "decimals": 1, "unit": "°C",
         "values": [6.3, 16.3, 9.7, 9.7]},
        {"id": "sol", "group": "clima", "dir": "more", "format": "int", "unit": "kWh/m²", "lens": "solar_ghi"},
        {"id": "tren", "group": "servicios", "dir": "less", "format": "duration", "values": [1, None, 81, None],
         "null_rank": "high"},
        {"id": "edad", "group": "gente", "dir": "less", "format": "years", "decimals": 1, "values": [43, 46.7, None, 40]},
    ],
}
CITIES = [{"id": "b", "cell": 5, "footprint": [4, 5], "median_rent": 770},
          {"id": "a", "cell": 1, "footprint": [1, 2, 3], "median_rent": 844},
          {"id": "c", "cell": 3, "footprint": [6], "median_rent": 548},
          {"id": "d", "cell": 7, "footprint": [7], "median_rent": 548}]

MODEL = f"""
const {{ setCountry }} = await import('./web/js/app/country.js');
const M = await import('./web/js/ext/mudarte/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {json.dumps(DOC)}, cities = {json.dumps(CITIES)};
const lensById = new Map([['solar_ghi', {{ values: [null, 1793, 0, 1600, 0, 1700, 0, 1600] }}]]);
const values = M.criterionValues(doc, cities, lensById);
const r2 = (xs) => xs.map((x) => (x == null ? null : Math.round(x * 1000) / 1000));
"""


def model(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", MODEL + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_values_come_from_fields_lenses_and_lists_in_the_files_order(self):
        got = model("out(Object.fromEntries(values));")
        self.assertEqual(got["alquiler"], [844, 770, 548, 548])
        self.assertEqual(got["sol"], [1793, 1700, 1600, 1600])
        self.assertEqual(got["tren"], [1, None, 81, None])

    def test_percentiles_best_is_one_worst_zero_ties_share_the_midpoint(self):
        got = model("out([r2(M.percentiles([10, 30, 20, 20], 'more')), r2(M.percentiles([10, 30, 20, 20], 'less')),"
                    " r2(M.percentiles([5, 5, 5], 'more')), M.percentiles([7], 'more')]);")
        self.assertEqual(got[0], [0, 1, 0.5, 0.5])
        self.assertEqual(got[1], [1, 0, 0.5, 0.5])
        self.assertEqual(got[2], [0.5, 0.5, 0.5])
        self.assertEqual(got[3], [1])

    def test_flipping_the_direction_gives_one_minus_p(self):
        got = model("""const v = [3, 1, 4, 1, 5, 9, 2, 6, 5, 3];
          const a = M.percentiles(v, 'more'), b = M.percentiles(v, 'less');
          out(a.every((p, i) => Math.abs(p + b[i] - 1) < 1e-12));""")
        self.assertTrue(got)

    def test_nulls_leave_or_rank_last_with_null_rank_high(self):
        got = model("out([M.percentiles([10, null, 20], 'more'), r2(M.percentiles([1, null, 81, null], 'less', 'high')),"
                    " r2(M.percentiles([1, null, 81, null], 'more', 'high'))]);")
        self.assertEqual(got[0], [0, None, 1])
        self.assertEqual(got[1], [1, 0.167, 0.667, 0.167])  # no train: the longest journey, both tied
        self.assertEqual(got[2], [0, 0.833, 0.333, 0.833])

    def test_weights_one_to_three(self):
        got = model("""const s = (choice) => M.scores(doc, values, choice).score;
          out([s({ alquiler: { dir: 'less', w: 1 } }), s({ invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 1 }, invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 3 }, invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 0 } })]);""")
        alquiler, invierno = [0, 1 / 3, 5 / 6, 5 / 6], [0, 1, 0.5, 0.5]
        self.assertEqual(got[0], [round(100 * p) for p in alquiler])
        self.assertEqual(got[1], [round(100 * p) for p in invierno])
        self.assertEqual(got[2], [round(100 * (a + b) / 2) for a, b in zip(alquiler, invierno)])
        self.assertEqual(got[3], [round(100 * (3 * a + b) / 4) for a, b in zip(alquiler, invierno)])
        self.assertEqual(got[4], [None] * 4)

    def test_a_null_without_null_rank_leaves_the_ranking_with_its_reason(self):
        got = model("""const r = M.scores(doc, values, { edad: { dir: 'less', w: 2 }, tren: { dir: 'less', w: 1 } });
          out([r.score, r.missing, M.ranking(r.score)]);""")
        self.assertEqual(got[0][2], None)
        self.assertEqual(got[1], [[], [], ["edad"], []])
        self.assertEqual([x["k"] for x in got[2]], [3, 0, 1])

    def test_equal_scores_share_the_rank_in_the_files_order(self):
        got = model("out(M.ranking([50, 80, 50, null, 80, 10]));")
        self.assertEqual(got, [{"k": 1, "score": 80, "rank": 1, "tied": True}, {"k": 4, "score": 80, "rank": 1, "tied": True},
                               {"k": 0, "score": 50, "rank": 3, "tied": True}, {"k": 2, "score": 50, "rank": 3, "tied": True},
                               {"k": 5, "score": 10, "rank": 5, "tied": False}])

    def test_links_round_trip_in_canonical_order_dropping_what_is_unknown(self):
        got = model("""const p = (s) => M.parseChoice(s, doc);
          out([p('invierno2.alquiler-3'), M.formatChoice(p('invierno2.alquiler-3'), doc),
               p('alquiler0.alquiler4.sol-x.zzz2.alquiler.-3.tren-2.tren3'), M.formatChoice(p('tren-2.tren3.edad1'), doc),
               M.formatChoice({}, doc), M.formatChoice({ sol: { dir: 'less', w: 0 } }, doc), p(null), p('')]);""")
        self.assertEqual(got[0], {"invierno": {"dir": "more", "w": 2}, "alquiler": {"dir": "less", "w": 3}})
        self.assertEqual(got[1], "alquiler-3.invierno2")
        self.assertEqual(got[2], {"tren": {"dir": "less", "w": 2}})
        self.assertEqual(got[3], "tren-2.edad1")
        self.assertEqual(got[4:], [None, None, {}, {}])

    def test_an_areas_own_hex_wins_over_a_neighbours_footprint(self):
        got = model("""const o = M.cellOwners(doc, cities, 9);
          out([[...o], M.lensValues(9, o, [10, 20, 30, 40]), M.lensValues(9, o, null)]);""")
        self.assertEqual(got[0], [-1, 0, 0, 2, 1, 1, 2, 3, -1])  # c's hex 3 sits in a's footprint
        self.assertEqual(got[1], [None, 10, 10, 30, 20, 20, 30, 40, None])
        self.assertEqual(got[2], [None] * 9)

    def test_values_in_spanish_and_in_english(self):
        body = """const c = (id) => doc.criteria.find((x) => x.id === id);
          out([M.formatValue(c('alquiler'), 823), M.formatValue(c('tren'), 81), M.formatValue(c('invierno'), 9.7),
               M.formatValue(c('edad'), 43), M.formatValue({ format: 'pct', decimals: 1 }, 0.428),
               M.formatValue({ format: 'int', unit: 'playas', unit_one: 'playa' }, 1),
               M.formatValue({ format: 'int', unit: 'habitantes' }, 6615528), M.formatValue(c('sol'), null)]);"""
        es = model("setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);" + body)
        en = model("setCountry({ country: { id: 'es', lang: 'en', locale: 'en-IE', currency: 'EUR' } }, null);" + body)
        nb = " "
        self.assertEqual(es, [f"823{nb}€/mes", "1 h 21 min", f"9,7{nb}°C", "43,0 años", f"42,8{nb}%", f"1{nb}playa",
                              f"6.615.528{nb}habitantes", "–"])
        self.assertEqual(en, ["€823/mes", "1 h 21 min", f"9.7{nb}°C", "43.0 yrs", "42.8%", f"1{nb}playa",
                              f"6,615,528{nb}habitantes", "–"])


MUDARTE_APP = app_script("mudarte", ["mudarte"])


@unittest.skipUnless(NODE and MUDARTE.exists(), "node is not installed or mudarte.json not built")
class AppTest(unittest.TestCase):
    def drive(self, body: str, data: list[str] | None = None):
        script = MUDARTE_APP if data is None else app_script("mudarte", data)
        return run_app(script + """
            const lens = () => lensById.get('mudarte');
            const snap = () => ({ hash: location.hash, mode: app.mode, lens: state.lens?.id ?? null,
                                  status: dock?.querySelector('[data-status]').textContent ?? null,
                                  painted: lens()?.values.filter((v) => v != null).length ?? null });
            const wait = async () => { for (let i = 0; i < 6; i++) await settle(); };
        """ + body)

    def test_a_link_opens_the_panel_with_its_choice_in_canonical_order(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=tren-1.zzz9.alquiler-3.invierno2.alquiler1');
            await wait();
            out({ ...snap(), list: dock.querySelector('[data-list]').innerHTML, rows: (dock.querySelector('[data-list]').innerHTML.match(/data-row=/g) || []).length });""")
        self.assertEqual(got["hash"], "#lens=mudarte&mudarte=invierno2.alquiler-3.tren-1")
        self.assertEqual((got["mode"], got["lens"]), ("mudarte", "mudarte"))
        self.assertEqual(got["status"], "86 áreas de 86 en la clasificación")
        self.assertEqual(got["rows"], 10)
        self.assertGreater(got["painted"], 86)
        self.assertIn("€/mes", got["list"])
        self.assertIn("Abrir la ciudad", got["list"])

    def test_the_key_alone_opens_the_panel_with_nothing_chosen(self):
        got = self.drive("await go('#mudarte='); await wait(); out(snap());")
        self.assertEqual((got["mode"], got["lens"], got["painted"]), ("mudarte", "mudarte", 0))
        self.assertEqual(got["status"], "Elige qué te importa")
        self.assertEqual(got["hash"], "#lens=mudarte")

    def test_a_change_rewrites_the_hash_and_back_undoes_it(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const first = snap();
            dock.onclick({ target: { closest: (s) => (s === '[data-w]' ? { dataset: { w: 'invierno:2' } } : null) } });
            await wait();
            const changed = snap();
            dock.onclick({ target: { closest: (s) => (s === '[data-dir]' ? { dataset: { dir: 'invierno' } } : null) } });
            await wait();
            const flipped = snap();
            await back();
            await wait();
            out({ first, changed, flipped, backed: snap() });""")
        self.assertEqual(got["first"]["hash"], "#lens=mudarte&mudarte=alquiler-3")
        self.assertEqual(got["changed"]["hash"], "#lens=mudarte&mudarte=invierno2.alquiler-3")
        self.assertEqual(got["flipped"]["hash"], "#lens=mudarte&mudarte=invierno-2.alquiler-3")
        self.assertEqual(got["backed"]["hash"], got["changed"]["hash"])

    def test_closing_the_panel_removes_the_key(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            app.setMode(null);
            await wait();
            out(snap());""")
        self.assertEqual((got["mode"], got["lens"]), (None, None))
        self.assertNotIn("mudarte=", got["hash"])

    def test_the_tooltip_names_the_area_its_rank_and_score(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            out(lens().tip(read('cities')[0].cell));""")
        self.assertRegex(got, r"^Madrid · =?\d+\.º de 86 · \d+ de 100$")

    def test_a_click_on_an_area_opens_its_row(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=tamano-3');
            await wait();
            const madrid = read('cities')[0];
            const took = app.emit('mapclick', { cell: madrid.cell, city: madrid });
            const none = app.emit('mapclick', { cell: -1, city: null });
            out({ took, none, list: dock.querySelector('[data-list]').innerHTML });""")
        self.assertTrue(got["took"])
        self.assertFalse(got["none"])
        self.assertIn('class="mu-row on" data-row="0"', got["list"])  # the largest area, last with «small» chosen

    def test_a_row_flies_to_its_area_and_its_link_opens_the_city(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const press = (sel, data) => dock.onclick({ target: { closest: (s) => (s === sel ? { dataset: data } : null) } });
            press('[data-fly]', { fly: '0' });
            const flown = [...(state.highlight?.cells ?? [])].length;
            press('[data-open]', { open: '28079' });
            out({ flown, selected: app.selected });""")
        madrid = next(c for c in json.loads((ROOT / "sites/es/data/cities.json").read_text()) if c["id"] == "28079")
        self.assertEqual(got["flown"], len(madrid["footprint"]))
        self.assertEqual(got["selected"], ["28079"])

    def test_a_map_without_mudarte_json_has_no_lens(self):
        got = self.drive("await go('#lens=mudarte&mudarte=alquiler-3'); await wait(); out([lensById.has('mudarte'), app.mode]);",
                         data=[])
        self.assertEqual(got, [False, None])


if __name__ == "__main__":
    unittest.main()
