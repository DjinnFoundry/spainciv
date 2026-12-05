"""«Cada 100 € del ayuntamiento» in the browser: the rules of web/js/ext/cien/model.js on a toy doc, and the extension
(index.js) on Spain's hacienda_cien.json, driven by the stand-in app of tests/js_app.py. Run with node; skipped
without it."""

import json
import unittest

from pipeline.core.hexgrid import land_cells
from pipeline.core.paths import ROOT
from tests import js_app
from test_lens_panel_js import NODE, run

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
const { setCountry } = await import('./web/js/app/country.js');
const M = await import('./web/js/ext/cien/model.js');
const out = (x) => console.log(JSON.stringify(x));
const lang = (l) => setCountry({ country: { id: 'es', lang: l, locale: l === 'es' ? 'es-ES' : 'en-IE', currency: 'EUR' } }, null);
lang('es');
// Two land cells of a five-cell grid, the file's rows (A467): cell 1 with Zarzalejo (k 0) only, cell 3 with Madrid (k 1)
// and Álava (k 2, no row).
const CELLS = [1, 3];
const DOC = { parts: [[[0, 100]], [[1, 900], [2, 50]]],
  sides: { gasto: { name: 'En qué gasta', slices: [{ id: 'fiestas', name: 'Fiestas', codes: ['338'] }, { id: 'gobierno', name: 'Gobierno', codes: ['9'] }] },
           ingreso: { name: 'De dónde saca', slices: [{ id: 'ibi', name: 'IBI', codes: ['112'] }] } },
  spain: { gasto: { fiestas: 1.76, gobierno: 18.99 }, ingreso: { ibi: 20.97 } },
  hex: { gasto: { fiestas: [84, 0], gobierno: [916, null] }, ingreso: { ibi: [250, 1000] } } };
const MUNIS = { columns: ['county', 'gasto.fiestas', 'gasto.gobierno', 'ingreso.ibi', 'spending', 'income', 'residents'],
  rows: [[0, 840, 9160, 2500, 100, 200, 1946], [1, 0, 10000, null, 1000, 0, null]] };
const COUNTIES = [{ geoid: '28183', name: 'Zarzalejo' }, { geoid: '28079', name: 'Madrid' }, { geoid: '01001', name: 'Alegría-Dulantzi' },
  { geoid: '28005', name: 'Alcalá de Henares' }, { geoid: '28007', name: 'Alcobendas' }];
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_a_slices_values_per_cell(self):
        got = model("out([M.cellValues(DOC, CELLS, { side: 'gasto', id: 'fiestas' }, 5), M.cellValues(DOC, CELLS, { side: 'gasto', id: 'gobierno' }, 5)]);")
        self.assertEqual(got, [[None, 8.4, None, 0, None], [None, 91.6, None, None, None]])

    def test_the_towns_of_a_cell_most_residents_first_with_or_without_a_liquidation(self):
        got = model("""const towns = M.municipalIndex(MUNIS);
          out([M.cellTowns(DOC, M.cellIndex(CELLS), towns, 3).map((x) => [x.county, x.residents, x.town?.spending ?? null]),
               M.cellTowns(DOC, M.cellIndex(CELLS), towns, 0), towns.get(0).gasto, towns.get(1).ingreso]);""")
        self.assertEqual(got, [[[1, 900, 1000], [2, 50, None]], [], {"fiestas": 8.4, "gobierno": 91.6}, {"ibi": None}])

    def test_a_town_halls_rows_largest_first_with_spains_figure(self):
        got = model("out(M.townRows(DOC, M.municipalIndex(MUNIS).get(0), 'gasto'));")
        self.assertEqual(got, [{"id": "gobierno", "name": "Gobierno", "value": 91.6, "spain": 18.99},
                               {"id": "fiestas", "name": "Fiestas", "value": 8.4, "spain": 1.76}])

    def test_search_with_and_without_accents(self):
        got = model("""const names = (q) => M.search(COUNTIES, q).map((k) => COUNTIES[k].name);
          const big = (k) => (k === 4 ? 117000 : k === 3 ? 196000 : 0);
          out([names('alcala'), names('ALCALÁ'), names('henares'), names('alc'), names('zz'), names(' '),
               M.search(COUNTIES, 'alc', 8, (k) => (k === 4 ? 1e6 : 0)).map((k) => COUNTIES[k].name), M.search(COUNTIES, 'a', 1, big)]);""")
        self.assertEqual(got, [["Alcalá de Henares"], ["Alcalá de Henares"], ["Alcalá de Henares"],
                               ["Alcalá de Henares", "Alcobendas"], [], [], ["Alcobendas", "Alcalá de Henares"], [3]])

    def test_numbers_in_each_language(self):
        got = model("""const es = [M.euros100(8.4), M.euros100(12.345, 2), M.euros100(null)];
          const neg = [M.euros100(-638.29), M.euros100(-0.01)];
          lang('en'); out([es, neg, [M.euros100(8.4), M.euros100(-1.2), M.euros100(-0.01, 2)]]);""")
        # the minus sign, not a hyphen, before the currency; in English a word joiner keeps «−€» on one line
        self.assertEqual(got, [["8,4\u00a0€", "12,35\u00a0€", "–"], ["\u2212638,3\u00a0€", "0,0\u00a0€"],
                               ["€8.4", "\u2212\u2060€1.2", "\u2212\u2060€0.01"]])

    def test_a_modelled_count_is_rounded_to_two_figures(self):
        self.assertEqual(model("out([5708, 273, 70135, 64, 99.6].map(M.roughly));"), [5700, 270, 70000, 64, 100])

    def test_an_extreme_side_is_flagged(self):
        # Valdelacalzada's income: 285,963 € net, «Del Estado» −638.29 of every 100 and the IBI 201.70.
        got = model("""const t = { gasto: { a: 60, b: 40 }, ingreso: { a: 201.7, b: -638.29, c: 536.59 } };
          out([M.extreme(t, 'gasto'), M.extreme(t, 'ingreso'), M.extreme({ x: { a: -9.9, b: 100, c: null } }, 'x')]);""")
        self.assertEqual(got, [False, True, False])

    def test_a_slice_that_leaves_out_longer_codes_says_so(self):
        got = model("""const doc = { sides: { ingreso: { slices: [{ id: 'ibi', codes: ['112'] }, { id: 'estado', codes: ['10', '42'] },
            { id: 'impuestos', codes: ['1', '2'] }, { id: 'tasas', codes: ['3'] }] } } };
          out(doc.sides.ingreso.slices.map((s) => M.nested(doc, 'ingreso', s)));""")
        self.assertEqual(got, [False, False, True, False])

    def test_the_links_keys_round_trip(self):
        got = model("""out([M.sliceKey(M.parseSlice('gasto.fiestas')), M.parseSlice('ingreso.ibi', DOC), M.parseSlice('ingreso.nada', DOC),
          M.parseSlice('gasto.Fiestas'), M.parseSlice('fiestas'), M.parseTown('28079', COUNTIES), M.parseTown('2807', COUNTIES),
          M.parseTown('99999', COUNTIES)]);""")
        self.assertEqual(got, ["gasto.fiestas", {"side": "ingreso", "id": "ibi"}, None, None, None, 1, None, None])


def extension(link: str, body: str = "", data=("hacienda_cien",)):
    """Install the extension on Spain's map at `link` and report the lens (plus what `body` adds to `got`)."""
    script = js_app.app_script("cien", list(data)) + f"""
        const {{ makeGrid }} = await import('./web/js/hex.js');
        app.w.grid = makeGrid(world.grid);
        const loads = [];
        app.loadData = async (n) => {{ loads.push(n); return read(n); }};
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('cada_100');
        const madrid = read('cities').find((c) => c.id === '28079')?.cell;
        const got = {{ installed: !!l, open: app.state.lens?.id ?? null, mode: app.mode ?? null, loads: [...new Set(loads)],
          national: l?.national ?? null, domain: l?.domain ?? null, heading: l?.heading ?? null, note: l?.note ?? null,
          madrid: l?.values?.[madrid] ?? null, tip: l?.tip?.(madrid) ?? null, hash: location.hash }};
        {body}
        out(got);
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "hacienda_cien.json").exists(), "sites/es/data/hacienda_cien.json is not built")
class ExtensionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "hacienda_cien.json").read_text())
        cls.cells = land_cells(json.loads((DATA / "world.json").read_text())["owner"])  # its rows (A467)

    def test_a_map_without_the_file_gets_no_lens(self):
        got = extension("#lens=cada_100", data=())
        self.assertEqual((got["installed"], got["loads"]), (False, []))

    def test_the_link_opens_the_lens_on_its_slice_and_town_hall(self):
        got = extension("#lens=cada_100&cien=gasto.fiestas&ayto=28079")
        self.assertEqual((got["open"], got["mode"]), ("cada_100", "cien"))
        self.assertEqual(sorted(got["loads"]), ["hacienda_cien", "hacienda_cien_municipios"])
        self.assertEqual(got["national"], self.doc["spain"]["gasto"]["fiestas"])
        self.assertEqual(got["domain"], self.doc["domain"]["gasto"]["fiestas"])
        self.assertTrue(got["heading"].startswith("Fiestas populares"))
        self.assertIn("«Gasto del ayuntamiento»", got["note"])  # A127: the neighbour by its name in lenses.json
        self.assertTrue(got["tip"][0].startswith("Madrid: "))  # the hex's own figure is the lens line, not repeated
        self.assertNotIn("Fiestas populares", " ".join(got["tip"]))
        self.assertIn("ayto=28079", got["hash"])

    def test_another_slice_repaints_and_the_link_follows(self):
        got = extension("#lens=cada_100&cien=ingreso.ibi")
        self.assertEqual(got["national"], self.doc["spain"]["ingreso"]["ibi"])
        self.assertIn("cien=ingreso.ibi", got["hash"])
        self.assertIn("«Impuestos y tasas locales»", got["note"])  # the income side points to the taxes lens
        self.assertNotIn("Gasto del ayuntamiento", got["note"])
        default = extension("#lens=cada_100")
        self.assertNotIn("cien=", default["hash"])  # gasto.fiestas is the default
        self.assertEqual(default["national"], self.doc["spain"]["gasto"]["fiestas"])

    def test_a_tap_on_a_hex_lists_its_municipalities_and_selects_the_first(self):
        cell = next(c for c, parts in zip(self.cells, self.doc["parts"]) if len(parts) >= 3)
        got = extension("#lens=cada_100", f"""
            app.emit('mapclick', {{ cell: {cell}, city: null }});
            await settle();
            got.after = location.hash;""")
        world = json.loads((DATA / "world.json").read_text())
        k = self.doc["parts"][self.cells.index(cell)][0][0]
        self.assertIn(f"ayto={world['counties'][k]['geoid']}", got["after"])

    def test_a_slice_the_data_lacks_falls_back_to_the_default_in_the_link_too(self):
        got = extension("#lens=cada_100&cien=gasto.bogus")
        self.assertEqual(got["national"], self.doc["spain"]["gasto"]["fiestas"])
        self.assertNotIn("cien=", got["hash"])

    def test_the_chosen_slice_shows_its_note(self):
        got = extension("#lens=cada_100&cien=ingreso.estado", """got.list = dock.querySelector('[data-slices]').innerHTML;""")
        self.assertEqual(got["list"].count('class="wk-note muted"'), 1)
        self.assertIn("diputación foral", got["list"])

    def test_the_search_picks_the_largest_match(self):
        got = extension("#lens=cada_100", """
            dock.querySelector('#cn-input').value = 'alcal';
            dock.querySelector('.ap-search').onsubmit({ preventDefault() {} });
            await settle();
            got.after = location.hash;
            got.town = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("ayto=28005", got["after"])  # Alcalá de Henares, the largest «alcal…»
        self.assertIn("Alcalá de Henares", got["town"])

    def test_show_on_the_map_rings_the_town_halls_hexes(self):
        got = extension("#lens=cada_100&ayto=28079", """
            const before = app.state.highlight;
            dock.querySelector('[data-town]').onclick({ target: { closest: (s) => (s === '[data-fly]' ? {} : null) } });
            got.ringed = before === null && app.state.highlight?.cells?.size > 0;""")
        self.assertTrue(got["ringed"])

    def test_the_side_switch_changes_the_list_and_not_the_map(self):
        got = extension("#lens=cada_100", """
            dock.querySelector('.cn-sides').onclick({ target: { closest: () => ({ dataset: { side: 'ingreso' } }) } });
            await settle();
            got.list = dock.querySelector('[data-slices]').innerHTML;
            got.after = { national: l.national, hash: location.hash };""")
        self.assertIn('data-slice="ingreso.ibi"', got["list"])
        self.assertNotIn('data-slice="gasto.fiestas"', got["list"])
        self.assertEqual(got["after"]["national"], got["national"])
        self.assertNotIn("cien=", got["after"]["hash"])

    def test_the_panel_says_what_a_click_does_and_cites_the_date(self):
        got = extension("#lens=cada_100", """
            got.hint = l.click_hint ?? null;
            got.source = dock.querySelector('[data-source]').textContent;
            app.setMode(null);
            await settle();
            got.hintClosed = l.click_hint ?? null;""")
        self.assertEqual(got["hint"], "Haz clic para ver sus ayuntamientos")
        self.assertIn("actualizado el 16 de diciembre de 2025", got["source"])
        self.assertIsNone(got["hintClosed"])

    def test_the_residents_of_a_hex_are_an_even_spread_rounded(self):
        cell, parts = next((c, p) for c, p in zip(self.cells, self.doc["parts"])
                           if len(p) >= 2 and p[0][1] > 1000 and p[0][1] % 100)
        got = extension("#lens=cada_100", f"""
            app.emit('mapclick', {{ cell: {cell}, city: null }});
            await settle();
            got.list = dock.querySelector('[data-results]').innerHTML;""")
        self.assertIn("si se reparten por superficie", got["list"])
        exact = f"{parts[0][1]:,}".replace(",", ".")
        self.assertNotIn(f"≈ {exact} ", got["list"])

    def test_an_extreme_town_hall_gets_a_warning(self):
        got = extension("#lens=cada_100&ayto=06901", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("Alguna partida sale en negativo", got["text"])
        self.assertIn("285.963", got["text"])
        self.assertIn("\u2212638,3", got["text"])
        madrid = extension("#lens=cada_100&ayto=28079", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertNotIn("Alguna partida sale en negativo", madrid["text"])

    def test_a_failed_load_hides_the_search_and_retries_on_the_next_open(self):
        # app.loadData as main.js builds it: remembered per name, a failed request forgotten (app/data.js loadOnce).
        got = js_app.run(js_app.app_script("cien", ["hacienda_cien"]) + """
            const { loadOnce } = await import('./web/js/app/data.js');
            let fail = true;
            const loads = [];
            app.loadData = loadOnce(async (n) => { loads.push(n); if (fail) throw new TypeError('Failed to fetch'); return read(n); });
            await go('#lens=cada_100');
            for (let i = 0; i < 4; i++) await tick();
            const l = app.lensById.get('cada_100');
            const got = { hidden: dock.querySelector('.ap-search').hidden, error: dock.querySelector('[data-slices]').innerHTML };
            fail = false;
            app.emit('lens', l);
            for (let i = 0; i < 4; i++) await tick();
            got.again = { hidden: dock.querySelector('.ap-search').hidden, national: l.national ?? null, loads: loads.length };
            out(got);""")
        self.assertTrue(got["hidden"])
        self.assertIn("No se pudieron cargar", got["error"])
        self.assertFalse(got["again"]["hidden"])
        self.assertIsNotNone(got["again"]["national"])
        self.assertEqual(got["again"]["loads"], 4)

    def test_a_missing_file_stays_null_and_a_failed_request_is_asked_again(self):
        got = model("""const { loadOnce } = await import('./web/js/app/data.js');
          const calls = [];
          const load = loadOnce(async (n) => { calls.push(n);
            if (n === 'gone') throw new Error('data/gone.json: HTTP 404');
            if (n === 'flaky' && calls.filter((c) => c === n).length === 1) throw new TypeError('Failed to fetch');
            return { n }; });
          const first = [await load('gone'), await load('flaky'), await load('ok')];
          const second = [await load('gone'), await load('flaky'), await load('ok')];
          out({ first, second, calls });""")
        self.assertEqual(got["first"], [None, None, {"n": "ok"}])
        self.assertEqual(got["second"], [None, {"n": "flaky"}, {"n": "ok"}])
        self.assertEqual(got["calls"], ["gone", "flaky", "ok", "flaky"])  # a 404 and a success are asked once

    def test_the_map_paints_before_the_municipal_file_arrives(self):
        got = js_app.run(js_app.app_script("cien", ["hacienda_cien"]) + """
            app.loadData = (n) => (n === 'hacienda_cien_municipios' ? new Promise(() => {}) : Promise.resolve(read(n)));
            await go('#lens=cada_100');
            for (let i = 0; i < 4; i++) await tick();
            const l = app.lensById.get('cada_100');
            out({ national: l.national ?? null, painted: l.values.some((v) => v != null),
                  search: dock.querySelector('.ap-search').hidden, town: dock.querySelector('[data-town]').innerHTML,
                  tip: l.tip(read('cities').find((c) => c.id === '28079').cell) });""")
        self.assertIsNotNone(got["national"])
        self.assertTrue(got["painted"])
        self.assertTrue(got["search"])  # nothing to search until the town halls are in
        self.assertIn("Cargando", got["town"])
        self.assertIsNone(got["tip"])

    def test_before_opening_the_tile_describes_the_lens(self):
        got = js_app.run(js_app.app_script("cien", ["hacienda_cien"]) + """
            await go('');
            const l = app.lensById.get('cada_100');
            out({ description: l.description });""")
        self.assertTrue(got["description"].startswith("De cada 100 €"))

    def test_a_new_town_hall_takes_the_ring_off(self):
        got = extension("#lens=cada_100&ayto=28079", """
            dock.querySelector('[data-town]').onclick({ target: { closest: (s) => (s === '[data-fly]' ? {} : null) } });
            const ringed = !!app.state.highlight;
            dock.querySelector('#cn-input').value = 'alcal';
            dock.querySelector('.ap-search').onsubmit({ preventDefault() {} });
            await settle();
            got.ring = [ringed, app.state.highlight ?? null];""")
        self.assertEqual(got["ring"], [True, None])

    def test_a_zero_under_fiestas_says_how_it_books(self):
        got = extension("#lens=cada_100&ayto=28079", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("No anota nada en el programa 338", got["text"])
        other = extension("#lens=cada_100&ayto=28005", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertNotIn("No anota nada en el programa 338", other["text"])

    def test_the_legend_note_belongs_to_its_side(self):
        gasto = extension("#lens=cada_100")
        ingreso = extension("#lens=cada_100&cien=ingreso.ibi")
        self.assertTrue(gasto["note"].startswith("Lo que gasta cada uno por habitante está en «Gasto del ayuntamiento»."))
        self.assertIn("programa", gasto["note"])
        self.assertNotIn("Préstamos", gasto["note"])
        self.assertIn("Préstamos", ingreso["note"])
        self.assertNotIn("programa", ingreso["note"])

    def test_a_town_hall_without_a_liquidation_says_so(self):
        got = extension("#lens=cada_100&ayto=01001", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("Sin liquidación de 2024 en el Ministerio de Hacienda", got["text"])


if __name__ == "__main__":
    unittest.main()
