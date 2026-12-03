"""«Cada 100 € del ayuntamiento» in the browser: the rules of web/js/ext/cien/model.js on a toy doc, and the extension
(index.js) on Spain's hacienda_cien.json, driven by the stand-in app of tests/js_app.py. Run with node; skipped
without it."""

import json
import unittest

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
// Two land cells of a five-cell grid: cell 1 with Zarzalejo (k 0) only, cell 3 with Madrid (k 1) and Álava (k 2, no row).
const DOC = { cells: [1, 3], parts: [[[0, 100]], [[1, 900], [2, 50]]],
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
        got = model("out([M.cellValues(DOC, { side: 'gasto', id: 'fiestas' }, 5), M.cellValues(DOC, { side: 'gasto', id: 'gobierno' }, 5)]);")
        self.assertEqual(got, [[None, 8.4, None, 0, None], [None, 91.6, None, None, None]])

    def test_the_towns_of_a_cell_most_residents_first_with_or_without_a_liquidation(self):
        got = model("""const towns = M.municipalIndex(MUNIS);
          out([M.cellTowns(DOC, M.cellIndex(DOC), towns, 3).map((x) => [x.county, x.residents, x.town?.spending ?? null]),
               M.cellTowns(DOC, M.cellIndex(DOC), towns, 0), towns.get(0).gasto, towns.get(1).ingreso]);""")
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
          lang('en'); out([es, [M.euros100(8.4), M.euros100(-1.2)]]);""")
        self.assertEqual(got, [["8,4 €", "12,35 €", "–"], ["€8.4", "€-1.2"]])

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
        self.assertTrue(got["tip"][0].startswith("Fiestas populares: "))
        self.assertIn("Madrid: ", " ".join(got["tip"]))
        self.assertIn("ayto=28079", got["hash"])

    def test_another_slice_repaints_and_the_link_follows(self):
        got = extension("#lens=cada_100&cien=ingreso.ibi")
        self.assertEqual(got["national"], self.doc["spain"]["ingreso"]["ibi"])
        self.assertIn("cien=ingreso.ibi", got["hash"])
        self.assertTrue(got["tip"][0].startswith("IBI: "))
        default = extension("#lens=cada_100")
        self.assertNotIn("cien=", default["hash"])  # gasto.fiestas is the default
        self.assertEqual(default["national"], self.doc["spain"]["gasto"]["fiestas"])

    def test_a_tap_on_a_hex_lists_its_municipalities_and_selects_the_first(self):
        cell = next(c for c, parts in zip(self.doc["cells"], self.doc["parts"]) if len(parts) >= 3)
        got = extension("#lens=cada_100", f"""
            app.emit('mapclick', {{ cell: {cell}, city: null }});
            await settle();
            got.after = location.hash;""")
        world = json.loads((DATA / "world.json").read_text())
        k = self.doc["parts"][self.doc["cells"].index(cell)][0][0]
        self.assertIn(f"ayto={world['counties'][k]['geoid']}", got["after"])

    def test_a_town_hall_without_a_liquidation_says_so(self):
        got = extension("#lens=cada_100&ayto=01001", """got.text = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("Sin liquidación de 2024 en el Ministerio de Hacienda", got["text"])


if __name__ == "__main__":
    unittest.main()
