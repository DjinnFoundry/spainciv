"""The surnames panel's rules in the browser (web/js/ext/apellidos/model.js): a typed surname written the way INE writes
it, the ‰ each hex shows, the tooltip's upper bound outside the fifty, INE's link, the provinces of a surname and the
provinces table, on a toy apellidos.json and on Spain's own when it has been built. Run with node; skipped without it."""

import json
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import NODE, PRELUDE as PANEL, SPAIN, run

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
const M = await import('./web/js/ext/apellidos/model.js');
const out = (x) => console.log(JSON.stringify(x));
const top = (names) => names.map((s, k) => [s, 1000 - k, 10 - k * 0.1]);
// Two provinces of 3 surnames each (the toy's «fifty»): Teruel (44) and Huesca (22).
const DOC = { population: 2000000, spain: { top10_share: 0.17, top: [['GARCIA', 50000, 25], ['PEREZ', 30000, 15]] },
  provinces: {
    '44': { name: 'Teruel', top: top(['GARCIA', 'ALQUEZAR', 'POLO']), top10_share: 0.2, characteristic: { name: 'ALQUEZAR', permille: 9.9, ratio: 107.3 } },
    '22': { name: 'Huesca', top: top(['GARCIA', 'ABADIAS', 'PEREZ']), top10_share: 0.09, characteristic: { name: 'ABADIAS', permille: 9.9, ratio: 81.2 } },
  } };
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_normalize_writes_a_surname_as_ine_does(self):
        got = model("""out(['García-Núñez', 'Argüelles', 'Nel·lo', "d'Acosta", 'd’Acosta', '  de la   Torre ', 'Muñoz',
                             'Gonçalves', 'J. Pérez', 'Ortiz_de Zárate', '', null, '123'].map(M.normalize));""")
        self.assertEqual(got, ["GARCIA NUÑEZ", "ARGUELLES", "NEL·LO", "D'ACOSTA", "D'ACOSTA", "DE LA TORRE", "MUÑOZ",
                               "GONÇALVES", "J PEREZ", "ORTIZ DE ZARATE", "", "", ""])

    def test_a_link_names_a_surname_or_nothing(self):
        got = model("out(['zubiri', '', '###', 'A'.repeat(41), 'Alquézar'].map(M.parseSurname));")
        self.assertEqual(got, ["ZUBIRI", None, None, None, "ALQUEZAR"])

    def test_a_surname_is_cut_to_ines_width(self):
        # INE stores 25 characters: its list and its application have FERNANDEZ DE VILLAVICENCI (34 people), not the whole
        got = model("""out([M.parseSurname('Fernández de Villavicencio'), M.parseSurname('Álvarez de las Asturias Bohorques'),
                             M.parseSurname('A'.repeat(24) + ' B'), M.INE_WIDTH,
                             M.ineLink(M.parseSurname('Fernández de Villavicencio'), 'es').split('cmb6=')[1]]);""")
        self.assertEqual(got, ["FERNANDEZ DE VILLAVICENCI", "ALVAREZ DE LAS ASTURIAS B", "A" * 24, 25,
                               "FERNANDEZ%20DE%20VILLAVICENCI"])

    def test_rare_surnames_keep_two_significant_figures(self):
        # A surname of 20 people among Spain's 49,128,297 residents: 0,00041 ‰, never 0,000 ‰
        got = model("""const x = 20 * 1000 / 49128297;
            out([M.decimalsFor(x), x.toFixed(M.decimalsFor(x)), M.decimalsFor(0.024), M.decimalsFor(5.3), M.decimalsFor(29.9),
                 M.decimalsFor(0.5), M.decimalsFor(0), M.decimalsFor(null)]);""")
        self.assertEqual(got, [5, "0.00041", 3, 1, 1, 2, 1, 1])

    def test_values_are_the_provinces_permille_and_null_outside_the_fifty(self):
        got = model("""
            const provOf = M.provinceOfCell([0, 1, -1, 0], [{ fips: '44' }, { fips: '22' }]);
            out({ provOf, garcia: M.valuesFor(DOC, 'GARCIA', provOf), alquezar: M.valuesFor(DOC, 'ALQUEZAR', provOf),
                  none: M.valuesFor(DOC, 'ZUBIRI', provOf) });""")
        self.assertEqual(got["provOf"], ["44", "22", None, "44"])
        self.assertEqual(got["garcia"], [10, 10, None, 10])
        self.assertEqual(got["alquezar"], [9.9, None, None, 9.9])
        self.assertEqual(got["none"], [None, None, None, None])

    def test_the_tooltip_gives_the_rank_or_the_fiftieths_upper_bound(self):
        got = model("out([M.tipLine(DOC.provinces['44'], 'ALQUEZAR'), M.tipLine(DOC.provinces['22'], 'ALQUEZAR')]);")
        self.assertEqual(got[0], {"in": True, "rank": 2, "permille": 9.9})
        self.assertEqual(got[1], {"in": False, "last": "PEREZ", "lastPermille": 9.8})

    def test_ines_link_follows_the_language_and_encodes_the_surname(self):
        # Checked against the application on 2026-12-01: NUÑEZ in UTF-8 and NEL LO find their tables; an apostrophe
        # in the link gets an error page, so O'BRIEN goes to the search form.
        got = model("""out([M.ineLink('ZUBIRI', 'es'), M.ineLink('NUÑEZ', 'en'), M.ineLink('NEL·LO', 'es'),
                             M.ineLink('DE LA TORRE', 'en'), M.ineLink("O'BRIEN", 'es'), M.ineDirect("O'BRIEN"), M.ineDirect('NEL·LO')]);""")
        base = "https://www.ine.es/apellidos/formGeneralresult.do?L={}&vista=1&orig=ine&cmb3=99&cmb6="
        self.assertEqual(got, [base.format(0) + "ZUBIRI", base.format(1) + "NU%C3%91EZ", base.format(0) + "NEL%20LO",
                               base.format(1) + "DE%20LA%20TORRE",
                               "https://www.ine.es/apellidos/formGeneral.do?L=0&vista=1&orig=ine", False, True])

    def test_a_surnames_provinces_by_permille_with_their_ratio_to_spain(self):
        got = model("""
            out([M.provincesOf(DOC, 'GARCIA', 25), M.provincesOf(DOC, 'PEREZ', null), M.spainFromDoc(DOC, 'PEREZ'),
                 M.spainFromDoc(DOC, 'ZUBIRI'), M.ratio(9, 0.5), M.ratio(9.9, null), M.spainTopFigures(DOC, 'PEREZ'),
                 M.spainTopFigures(DOC, 'ZUBIRI')]);""")
        garcia, perez = got[0], got[1]
        self.assertEqual([x["code"] for x in garcia["inside"]], ["22", "44"])  # same ‰: by name
        self.assertEqual(garcia["inside"][0]["ratio"], 0.4)
        self.assertEqual(garcia["outside"], [])
        self.assertEqual(perez["inside"], [{"code": "22", "name": "Huesca", "rank": 3, "permille": 9.8, "ratio": None}])
        self.assertEqual(perez["outside"], ["44"])
        self.assertEqual(got[2:], [15, None, 18, None, {"rank": 2, "first": 30000, "permille": 15}, None])

    def test_spains_figures_from_the_national_list(self):
        got = model("""
            const nat = { population: 1000000, rows: [['GARCIA', 30000, 31000, 1500], ['ZUBIRI', 120, null, null]] };
            const idx = M.nationalIndex(nat);
            out([M.spainFigures(nat, idx, 'ZUBIRI'), M.spainFigures(nat, idx, 'NADIE')]);""")
        self.assertEqual(got, [{"rank": 2, "first": 120, "second": None, "both": None, "permille": 0.12}, None])

    def test_suggestions_and_the_provinces_table(self):
        got = model("""
            out({ sug: M.suggestions(DOC), byName: M.provinceRows(DOC).map((r) => r.code),
                  byTen: M.provinceRows(DOC, 'ten', -1).map((r) => r.code), byRatio: M.provinceRows(DOC, 'characteristic', 1).map((r) => r.characteristic),
                  row: M.provinceRows(DOC)[0] });""")
        self.assertEqual(got["sug"], ["ABADIAS", "ALQUEZAR", "GARCIA", "PEREZ", "POLO"])
        self.assertEqual(got["byName"], ["22", "44"])
        self.assertEqual(got["byTen"], ["44", "22"])
        self.assertEqual(got["byRatio"], ["ABADIAS", "ALQUEZAR"])
        self.assertEqual(got["row"], {"code": "22", "name": "Huesca", "leader": "GARCIA", "leaderPermille": 10,
                                      "share": 0.01, "characteristic": "ABADIAS", "ratio": 81.2, "ten": 0.09})

    def test_the_table_sorts_by_the_leaders_share(self):
        got = model("""
            DOC.provinces['22'].top[0][2] = 12.5;
            out({ ids: M.LENS_IDS, sorts: M.SORTS, byShare: M.provinceRows(DOC, 'share', -1).map((r) => [r.code, r.share]) });""")
        self.assertEqual(got["ids"], ["apellido_frecuente", "apellidos_diez", "apellido"])
        self.assertEqual(got["sorts"], ["name", "leader", "share", "characteristic", "ten"])
        self.assertEqual(got["byShare"], [["22", 0.0125], ["44", 0.01]])

    def test_spains_share_is_the_leaders_over_the_provinces_residents(self):
        # Teruel 1000 of 100,000 and Huesca 1000 of 300,000 bear their leader: 2000 ÷ 400,000, not the mean of 1 % and 0.33 %
        got = model("""
            DOC.provinces['44'].population = 100000; DOC.provinces['22'].population = 300000;
            const empty = { provinces: {} };
            out([M.spainShare(DOC), M.spainShare(empty)]);""")
        self.assertEqual(got, [0.005, None])


@unittest.skipUnless(NODE, "node is not installed")
class StringsTest(unittest.TestCase):
    def test_an_unlisted_surname_is_not_said_to_be_unpublished(self):
        """INE's download lists surnames of 20 people or more, but its application, which the panel links, publishes those
        of 5 or more («sólo se muestran los apellidos cuya frecuencia es mayor que 5», checked on 2026-12-01)."""
        got = run("""
            const es = (await import('./web/js/i18n/es/apellidos.js')).default, en = (await import('./web/js/i18n/en/apellidos.js')).default;
            console.log(JSON.stringify([es['apellidos.unknown'], en['apellidos.unknown']]));""")
        self.assertEqual(got, ["No está en la lista de descarga del INE, que recoge los apellidos de 20 personas o más. "
                               "Su aplicación publica los de 5 o más:",
                               "Not in INE's downloadable list (surnames of 20 people or more); its application publishes "
                               "those of 5 or more:"])
        for text in got:
            self.assertNotRegex(text, r"no publica|does not publish")


@unittest.skipUnless(NODE and (DATA / "apellidos.json").exists(), "node or Spain's apellidos.json is missing")
class SpainTest(unittest.TestCase):
    """On Spain's built files: the lens's GARCIA is what valuesFor gives, and ALQUEZAR is among the fifty of Teruel
    alone, whose fiftieth bounds the rest."""

    def test_spains_files(self):
        got = model("""
            import('node:fs').then(({ readFileSync }) => {
              const load = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
              const doc = load('apellidos'), world = load('world');
              const lens = load('lenses').lenses.find((l) => l.id === 'apellido');
              const provOf = M.provinceOfCell(world.owner, world.states);
              // lenses.json writes it once per province (values_by), as main.js spreads it over the hexes
              const values = Array.from(world.owner, (o) => (o >= 0 ? lens.values[o] ?? null : null));
              const same = lens.values_by === 'state' && JSON.stringify(M.valuesFor(doc, 'GARCIA', provOf)) === JSON.stringify(values);
              const alq = M.provincesOf(doc, 'ALQUEZAR', null);
              out({ same, alq: alq.inside.map((x) => x.name), tip: M.tipLine(doc.provinces['50'], 'ALQUEZAR').in });
            });""")
        self.assertTrue(got["same"])
        self.assertEqual(got["alq"], ["Teruel"])
        self.assertFalse(got["tip"])

    def test_the_tooltip_and_the_panel_round_the_same_numbers(self):
        """Every province's «N veces» in the tooltip of `apellido_frecuente` is the panel's fixed(ratio, 0), and the
        percentages of the «Diez apellidos» description are the panel's pct(top10_share, 1): one rounding, halves up."""
        got = model("""
            import('node:fs').then(({ readFileSync }) => {
              const load = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
              const doc = load('apellidos'), world = load('world'), lenses = load('lenses').lenses;
              // a lens with values_from keeps its values, labels and names in data/lenses/<id>.json
              const lensOf = (id) => { const l = lenses.find((x) => x.id === id); return l.values_from ? { ...l, ...load(l.values_from) } : l; };
              const leader = lensOf('apellido_frecuente'), ten = lensOf('apellidos_diez');
              const int = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 });
              const pct = new Intl.NumberFormat('es-ES', { style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1 });
              const ratios = world.states.map((s, k) => {
                const p = doc.provinces[s.fips], said = leader.names[k].match(/(\\d+) veces/)[1];
                return [p.name, said, int.format(p.characteristic.ratio)];
              }).filter(([, a, b]) => a !== b);
              const shares = [...ten.description.matchAll(/([^,:;]+?) \\(([\\d,]+ %)\\)/g)]
                .map(([, name, said]) => [name.trim(), said, pct.format(Object.values(doc.provinces).find((p) => p.name === name.trim()).top10_share).replace(/\\s/u, ' ')])
                .filter(([, a, b]) => a !== b);
              const named = [...ten.description.matchAll(/ \\(([\\d,]+ %)\\)/g)].length;
              out({ ratios, shares, named, n: world.states.length });
            });""")
        self.assertEqual(got["ratios"], [])
        self.assertEqual(got["shares"], [])
        self.assertEqual(got["named"], 6)  # the three provinces at each end
        self.assertEqual(got["n"], 52)


@unittest.skipUnless(NODE and (DATA / "apellidos_espana.json").exists(), "node or Spain's apellidos_espana.json is missing")
class PanelTest(unittest.TestCase):
    """The extension on the stub app of tests/test_lens_panel_js.py with Spain's files."""

    def test_a_failed_national_list_says_so_and_is_asked_again_when_the_field_is_used(self):
        got = run("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: ['apellidos', 'apellidos_espana'] } }, null);
            const app = spainApp('#lens=apellido&apellido=ALQUEZAR');
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, { querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) });
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            let down = true;
            app.loadData = async (n) => (loads.push(n), n === 'apellidos_espana' && down ? null : file(n));  // after a failure
            (await import('./web/js/ext/apellidos/index.js')).install(app);
            for (let i = 0; i < 8; i++) await tick();
            const failed = els.get('[data-yours]').innerHTML;
            down = false;
            els.get('#ap-input').onfocus();
            for (let i = 0; i < 8; i++) await tick();
            out({ failed, again: els.get('[data-yours]').innerHTML, loads });
        """, PANEL + SPAIN)
        self.assertIn("No se ha podido cargar la lista de España.", got["failed"])
        self.assertNotIn("No se ha podido", got["again"])
        self.assertEqual(got["loads"], ["apellidos", "apellidos_espana", "apellidos_espana"])


if __name__ == "__main__":
    unittest.main()
