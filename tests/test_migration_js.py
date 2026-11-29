"""The migration lenses in the browser: the rules of web/js/ext/migration/model.js on a three-province document with
INE's real 2024 moves between Madrid, Soria and Toledo, and the extension installed on Spain's data (sites/es/data)
on the stub app of test_lens_panel_js and opened from links. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")

# Madrid, Soria, Toledo: INE's 2024 moves among them; each province's arrivals, departures and balances are INE's for
# all of Spain (Toledo's arrivals and departures too), its residents the mean Padrón of 1 January 2024 and 2025.
DOC = {
    "year": 2024, "min_residents": 5000,
    "provinces": [
        {"fips": "28", "in": 100342, "out": 113335, "residents": 7069373,
         "internal": {"total": -12993, "spanish": -3148, "foreign": -9845},
         "abroad": {"total": 113964, "spanish": 5141, "foreign": 108823}},
        {"fips": "42", "in": 4000, "out": 4589, "residents": 90192,
         "internal": {"total": -589, "spanish": -277, "foreign": -312},
         "abroad": {"total": 1394, "spanish": 38, "foreign": 1356}},
        {"fips": "45", "in": 40000, "out": 36199, "residents": 745482,
         "internal": {"total": 3801, "spanish": 2774, "foreign": 1027},
         "abroad": {"total": 9366, "spanish": 247, "foreign": 9119}},
    ],
    "flows": [[0, 496, 19343], [504, 0, 31], [14136, 42, 0]],
    "units": [{"code": "42173", "name": "Soria", "province": "42", "internal": -224, "abroad": 685, "residents": 40888},
              {"code": None, "name": None, "province": "42", "internal": -540, "abroad": 600, "residents": 49000}],
    "cell_units": [[0, 1], [1], None, None],
}
NAMES = ["Madrid", "Soria", "Toledo"]


def run(body: str, lang: str = "es"):
    locale = {"es": "es-ES", "en": "en-IE"}[lang]
    prelude = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{locale}' }} }}, null);
        const M = await import('./web/js/ext/migration/model.js');
        const doc = {json.dumps(DOC)}, names = {json.dumps(NAMES)};
        const prov = new Map(doc.provinces.map((p, i) => [p.fips, i]));
        const out = (x) => console.log(JSON.stringify(x));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_flow_values_by_direction(self):
        got = run("""
            const owner = [0, 1, 2, -1, 2];
            out(M.DIRS.map((d) => M.flowValues(doc, owner, 0, d)));
        """)
        self.assertEqual(got, [[None, 504, 14136, None, 14136], [None, 496, 19343, None, 19343],
                               [None, 8, -5207, None, -5207]])

    def test_partners_in_order(self):
        got = run("out(M.DIRS.map((d) => M.topPartners(doc, 0, d)));")
        self.assertEqual(got, [[{"p": 2, "value": 14136}, {"p": 1, "value": 504}],
                               [{"p": 2, "value": 19343}, {"p": 1, "value": 496}],
                               [{"p": 2, "value": -5207}, {"p": 1, "value": 8}]])

    def test_scales(self):
        got = run("""
            const zero = { ...doc, flows: [[0, 0, 19343], [504, 0, 31], [14136, 42, 0]] };
            out([M.flowDomain(doc, 0, 'llegan'), M.flowDomain(zero, 0, 'salen'), M.flowDomain(doc, 0, 'saldo')]);
        """)
        self.assertEqual(got, [{"scale": "log", "domain": [500, 15000]},
                               {"scale": "log", "domain": [19000, 20000]},  # the 0 to Soria left out
                               {"scale": "linear", "domain": [-5300, 5300]}])

    def test_hash_falls_back_to_madrid_and_arrivals(self):
        got = run("""
            const codes = doc.provinces.map((p) => p.fips);
            out([M.parseHash({ prov: '42', flujo: 'salen' }, codes), M.parseHash({}, codes),
                 M.parseHash({ prov: '99', flujo: 'x' }, codes), M.parseHash({ prov: '45', flujo: 'saldo' }, codes)]);
        """)
        self.assertEqual(got, [{"prov": "42", "dir": "salen"}, {"prov": "28", "dir": "llegan"},
                               {"prov": "28", "dir": "llegan"}, {"prov": "45", "dir": "saldo"}])

    def test_tooltips_and_summary_in_spanish(self):
        got = run("""
            out({ rate: M.cellTip(doc, 0, 'internal', names, prov), abroad: M.cellTip(doc, 1, 'abroad', names, prov),
                  sea: M.cellTip(doc, 2, 'internal', names, prov),
                  flow: M.flowTip(doc, 2, 0, 'llegan', names), out: M.flowTip(doc, 2, 0, 'salen', names),
                  own: M.flowTip(doc, 0, 0, 'saldo', names), summary: M.summary(doc, 0, names),
                  nat: M.nationality(doc, 1) });
        """)
        self.assertEqual(got["rate"], [
            "Soria: −224 personas con otros municipios de España (−5,5 por 1.000) · con el extranjero +685",
            "Resto de Soria (municipios de menos de 5000 habitantes): −540 personas con otros municipios de España "
            "(−11,0 por 1.000) · con el extranjero +600",
            "Provincia de Soria con otras provincias: −589 (−6,5 por 1.000); españoles −277, extranjeros −312"])
        self.assertEqual(got["abroad"][-1], "Provincia de Soria con el extranjero: +1394 (+15,5 por 1.000); españoles "
                                            "+38, extranjeros +1356")
        self.assertEqual(got["sea"], [])
        # A border hex of Toledo whose largest unit is Soria's: the province line is the hex's own province.
        border = run("out(M.cellTip(doc, 1, 'internal', names, prov, 2));")
        self.assertEqual(border[-1], "Provincia de Toledo con otras provincias: +3801 (+5,1 por 1.000); españoles +2774, "
                                     "extranjeros +1027")
        self.assertEqual(got["flow"], ["De Toledo a Madrid: 14.136 · de Madrid a Toledo: 19.343 · saldo para Madrid: −5207",
                                       "El 14,1\u00a0% de los que llegaron a Madrid de otras provincias"])
        self.assertEqual(got["out"][1], "El 17,1\u00a0% de los que se fueron de Madrid a otras provincias")
        self.assertEqual(got["summary"], "A Madrid llegaron 100.342 personas de otras provincias y se fueron 113.335: "
                                         "saldo −12.993 (−1,8 por 1.000). Con el extranjero, +113.964 (+16,1 por 1.000).")
        self.assertEqual(got["own"], [got["summary"]])
        self.assertEqual(got["nat"], "Por nacionalidad, con otras provincias: españoles −277, extranjeros −312; con el "
                                     "extranjero: españoles +38, extranjeros +1356.")

    def test_tooltips_and_summary_in_english(self):
        got = run("out([M.flowTip(doc, 2, 0, 'saldo', names), M.summary(doc, 0, names), M.cellTip(doc, 1, 'internal', names, prov)]);",
                  "en")
        self.assertEqual(got[0], ["From Toledo to Madrid: 14,136 · from Madrid to Toledo: 19,343 · net for Madrid: −5,207"])
        self.assertEqual(got[1], "100,342 people came to Madrid from other provinces and 113,335 left: net −12,993 "
                                 "(−1.8 per 1,000). With abroad, +113,964 (+16.1 per 1,000).")
        self.assertEqual(got[2][0], "Rest of Soria (municipalities under 5,000 inhabitants): −540 people with other "
                                    "Spanish municipalities (−11.0 per 1,000) · with abroad +600")

    def test_arcs_run_the_way_people_moved(self):
        got = run("""
            const at = [[0, 0], [100, 0], [0, 100]];
            const ends = (d) => M.arcs(doc, 0, d, (p) => at[p]).map((a) => [a.p, a.pts[0].map(Math.round), a.pts.at(-1).map(Math.round), +a.weight.toFixed(3)]);
            out({ llegan: ends('llegan'), salen: ends('salen'), saldo: ends('saldo'), none: M.arcs(doc, 0, 'llegan', () => null),
                  widths: [M.arcWidth(0), M.arcWidth(1)] });
        """)
        # Toledo (at 0,100) → Madrid (0,0) on arrivals, trimmed 14 km at each end and bent to the left
        self.assertEqual(got["llegan"][0][0], 2)
        self.assertEqual(got["llegan"][0][1:3], [[5, 86], [5, 14]])  # 14 % of the curve short of each end, bent east
        self.assertEqual(got["llegan"][0][3], 1)
        self.assertEqual(got["llegan"][1][3], round((504 / 14136) ** 0.5, 3))
        self.assertGreater(got["salen"][0][2][1], 80)  # Madrid → Toledo
        # the net: Toledo gains from Madrid (arrow to Toledo), Madrid gains 8 from Soria (arrow to Madrid)
        self.assertGreater(got["saldo"][0][2][1], 80)
        self.assertLess(got["saldo"][1][2][0], 20)
        self.assertEqual(got["none"], [])
        self.assertEqual(got["widths"], [1.2, 7])


@unittest.skipUnless(NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['migration'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const states = file('states');
            app.data.states = states;
            let hl = 'none';
            Object.assign(app, {{ invalidate() {{}}, setHighlight(h) {{ hl = h ? [...h.states] : null; app.state.highlight = h; }} }});
            app.lensById.get('foreign_born') || app.lensById.set('foreign_born', {{ id: 'foreign_born', group: 'people' }});
            (await import('./web/js/ext/migration/index.js')).install(app);
            await tick(); await tick(); await tick();
            const lens = () => app.state.lens;
            const idx = (fips) => w.raw.states.findIndex((s) => s.fips === fips);
            const cellOf = (fips) => w.raw.owner.findIndex((o) => o === idx(fips));
            {then}
            out({{ mode: app.mode, lens: lens()?.id ?? null, prov: app.keys.get('prov').get(), flujo: app.keys.get('flujo').get(),
                   heading: lens()?.heading ?? null, hl, scale: lens()?.scale, domain: lens()?.domain,
                   painted: lens()?.values.filter((v) => v != null).length ?? 0, land: w.raw.owner.filter((o) => o >= 0).length,
                   own: lens()?.values[cellOf(app.keys.get('prov').get() ?? '28')] ?? null, label: lens()?.null_label,
                   toledo: lens()?.tip?.(cellOf('45')), sum: app.dockEl?.querySelector('.mg-sum').textContent,
                   arcs: app.layers.get('migration-arcs')?.visible(), errors }});
        """, PRELUDE + SPAIN)

    def test_a_link_to_the_flows_of_soria(self):
        got = self.open("#lens=migration_flows&prov=42&flujo=salen")
        self.assertEqual((got["mode"], got["lens"], got["prov"], got["flujo"]), ("migracion", "migration_flows", "42", "salen"))
        self.assertEqual(got["heading"], "Se van de Soria a cada provincia, 2024")
        self.assertEqual(got["own"], None)
        self.assertEqual(got["label"], "Provincia elegida")
        self.assertEqual(got["scale"], "log")
        self.assertTrue(got["arcs"])
        self.assertEqual(len(got["hl"]), 1)
        self.assertRegex(got["toledo"][0], r"^De Toledo a Soria: [\d.]+ · de Soria a Toledo: [\d.]+ · saldo para Soria: ")
        self.assertTrue(got["sum"].startswith("A Soria llegaron "))
        self.assertEqual(got["errors"], [])

    def test_a_click_picks_the_province_and_takes_the_click(self):
        got = self.open("#lens=migration_flows&prov=28&flujo=saldo", then="""
            const took = app.emit('mapclick', { cell: cellOf('45'), city: null, state: idx('45') });
            const city = app.emit('mapclick', { cell: cellOf('42'), city: { id: 'x' }, state: idx('42') });
            if (!took || city) throw new Error(`mapclick took ${took}, on a city ${city}`);
        """)
        self.assertEqual((got["prov"], got["flujo"], got["scale"]), ("45", "saldo", "linear"))
        self.assertEqual(got["domain"][0], -got["domain"][1])
        self.assertEqual(got["heading"], "Saldo de Toledo con cada provincia, 2024")

    def test_a_bad_link_falls_back_to_madrid(self):
        got = self.open("#lens=migration_flows&prov=99&flujo=nada")
        self.assertEqual((got["prov"], got["flujo"]), ("28", "llegan"))

    def test_the_rate_lenses_share_one_scale_and_paint_every_land_hex(self):
        internal = self.open("#lens=migration_internal")
        abroad = self.open("#lens=migration_abroad")
        self.assertEqual((internal["mode"], internal["lens"], internal["prov"], internal["arcs"], internal["hl"]),
                         ("migracion", "migration_internal", None, False, "none"))
        self.assertEqual(internal["domain"], abroad["domain"])
        self.assertEqual(internal["painted"], internal["land"])
        self.assertEqual(internal["heading"], "Migración interior, 2024")
        self.assertRegex(internal["toledo"][-1], r"^Provincia de Toledo con otras provincias: ")

    def test_the_language_key_waits_for_every_extension(self):
        # ext/lang writes #lang= into the URL; written before the last extension installs, the URL would lose a link's
        # lens that only that extension adds (the app's hash writer reports the lenses it knows)
        got = run_panel("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', langs: { es: {}, en: {} } } }, null);
            Object.assign(globalThis.document, { querySelector: () => null, createElement: () => fakeEl() });
            const app = spainApp('#lens=migration_abroad');
            const writes = [];
            app.hash.soon = () => writes.push(app.extensions ? 'after' : 'before');
            (await import('./web/js/ext/lang/index.js')).install(app);
            await tick();
            app.extensions = []; app.emit('extensions', []);
            out(writes);
        """, PRELUDE + SPAIN)
        self.assertEqual(got, ["after"])


if __name__ == "__main__":
    unittest.main()
