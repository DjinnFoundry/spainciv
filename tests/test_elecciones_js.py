"""The general elections in the browser (web/js/ext/elecciones): the selector's rules (model.js) and the extension on
the stub app of tests/test_lens_panel_js.py with Spain's elecciones.json, opened from links. Run with node; skipped
without it."""

import json
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import NODE, PRELUDE, SPAIN, run

DATA = ROOT / "sites" / "es" / "data"


def model(body: str):
    return run("const E = await import('./web/js/ext/elecciones/model.js');\n" + body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_the_election_a_link_names(self):
        got = model("const ids = ['1977-06', '2019-04', '2019-11', '2023-07'];"
                    "out(['2019-11', '1977-06', '1983-01', '2019', 'nada', '', null].map((v) => E.parseElection(v, ids)));")
        self.assertEqual(got, [2, 0, None, None, None, None, None])

    def test_values_of_an_election(self):
        got = model("""
            const base = { elecciones: [1], participacion: [0.7], fragmentacion: [2] };
            const votes = { elections: [{ winner: [3], turnout: [0.5], fragmentation: [4] }, {}] };
            const latest = E.valuesFor(1, 1, base, votes), old = E.valuesFor(0, 1, base, votes);
            out({ latest, old, same: latest.elecciones === base.elecciones, fresh: old.elecciones === votes.elections[0].winner,
                  loading: E.valuesFor(0, 1, base, null) });""")
        self.assertEqual(got["latest"], {"elecciones": [1], "participacion": [0.7], "fragmentacion": [2]})
        self.assertEqual(got["old"], {"elecciones": [3], "participacion": [0.5], "fragmentacion": [4]})
        self.assertTrue(got["same"] and got["fresh"])
        self.assertIsNone(got["loading"])

    def test_tooltip_lists_and_play_order(self):
        got = model("out([E.tipLists([[0, 0.382], [1, 0.31]], [{ siglas: 'PP' }, { siglas: 'PSOE' }]), E.tipLists(null, []),"
                    " E.playOrder(4, 3), E.playOrder(4, 1), E.playOrder(4, 0)]);")
        self.assertEqual(got[0], [{"siglas": "PP", "share": 0.382}, {"siglas": "PSOE", "share": 0.31}])
        self.assertIsNone(got[1])
        self.assertEqual(got[2:], [[0, 1, 2, 3], [2, 3], [1, 2, 3]])


@unittest.skipUnless(NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    """The extension on Spain's data, opened from links; the dock keeps the elements it is asked for."""

    def open(self, link: str, then: str = "", data=("elecciones", "elecciones_votos"), pre: str = ""):
        return run(f"""
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: {json.dumps(list(data))} }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            app.loadData = async (n) => (loads.push(n), file(n));
            const lens = (id) => app.lensById.get(id);
            const base = lens('elecciones').values, votes = file('elecciones_votos');
            {pre}
            (await import('./web/js/ext/elecciones/index.js')).install(app);
            for (let i = 0; i < 6; i++) await tick();
            {then}
            for (let i = 0; i < 6; i++) await tick();
            const l = lens('elecciones'), at = (id) => votes.elections.findIndex((e) => e.id === id);
            const cell = l.values.findIndex((v) => v != null);
            out({{ mode: app.mode, lens: app.state.lens?.id ?? null, loads, refreshed: app.refreshed,
                   key: app.keys.get('eleccion')?.get() ?? null, registered: app.keys.has('eleccion'),
                   isBase: l.values === base, is1982: l.values !== base && JSON.stringify(l.values) === JSON.stringify(votes.elections[at('1982-10')].winner),
                   heading: l.heading ?? null, title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   badge: els.get('[data-badge]')?.textContent ?? null, coverage: els.get('[data-coverage]')?.textContent ?? null,
                   top: els.get('[data-top]')?.innerHTML ?? null, tip: l.tip ? l.tip(cell) : null,
                   turnout: els.get('[data-turnout]')?.textContent ?? null, extra: typeof extra === 'undefined' ? null : extra }});
        """, PRELUDE + SPAIN)

    def test_without_the_data_nothing_is_installed(self):
        got = self.open("#lens=elecciones", data=())
        self.assertFalse(got["registered"])
        self.assertIsNone(got["tip"])
        self.assertEqual(got["loads"], [])

    def test_the_lens_alone_opens_the_latest_election(self):
        got = self.open("#lens=elecciones")
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("elecciones", "elecciones", None))
        self.assertEqual(got["loads"], ["elecciones", "elecciones_votos"])
        self.assertTrue(got["isBase"])  # lenses.json's values: the latest election
        self.assertEqual(got["title"], "Generales de julio de 2023")
        self.assertEqual(got["badge"], "23 de julio de 2023 · datos oficiales")
        self.assertEqual(got["turnout"], "70,4 %")
        self.assertIn("8131 municipios en el fichero", got["coverage"].replace(".", ""))
        self.assertIn("Usansolo se cuenta con Galdakao", got["coverage"])
        self.assertRegex(got["top"], r"PP <span class=\"el-share\">33,1 %")
        self.assertRegex(got["tip"], r"^[^ ]+ \d+,\d % · .+ del voto válido$")

    def test_a_lens_already_on_before_the_install_opens_the_panel(self):
        got = self.open("", then="", pre="app.state.lens = app.lensById.get('fragmentacion');")
        self.assertEqual((got["mode"], got["lens"]), ("elecciones", "fragmentacion"))

    def test_a_link_with_an_election_shows_it(self):
        got = self.open("#lens=participacion&eleccion=1982-10")
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("elecciones", "participacion", "1982-10"))
        self.assertTrue(got["is1982"])  # the 1982 values, in another array than the one on screen
        self.assertGreater(got["refreshed"], 0)
        self.assertEqual(got["heading"], "Candidatura más votada · generales de octubre de 1982")
        self.assertEqual(got["badge"], "28 de octubre de 1982 · datos del escrutinio del Ministerio, no oficiales")
        self.assertIn("sin resultado, porque el fichero no trae sus datos", got["coverage"])
        self.assertEqual(got["extra"], None)
        got = self.open("#lens=participacion&eleccion=1982-10", then="""
            const p = app.lensById.get('participacion'), f = app.lensById.get('fragmentacion');
            globalThis.extra = { note: p.note, national: p.national, frag: f.national };""")
        self.assertEqual(got["extra"]["note"], "Sin los residentes en el extranjero (CERA): el Ministerio no reparte su voto "
                                               "por municipios. Con ellos, la participación de España en octubre de 1982 "
                                               "fue del 80,0\u00a0%.")
        meta = json.loads((DATA / "elecciones.json").read_text())["elections"][2]["national"]
        self.assertEqual((got["extra"]["national"], got["extra"]["frag"]), (meta["turnout_cer"], meta["fragmentation"]))

    def test_an_unknown_election_or_another_lens_opens_the_latest_or_nothing(self):
        got = self.open("#lens=elecciones&eleccion=1983-01")
        self.assertEqual((got["mode"], got["key"], got["isBase"]), ("elecciones", None, True))
        for link in ("#eleccion=nada", "#lens=density&eleccion=1982-10"):
            with self.subTest(link=link):
                got = self.open(link)
                self.assertEqual((got["mode"], got["loads"]), (None, []))

    def test_closing_puts_the_latest_election_back(self):
        got = self.open("#lens=elecciones&eleccion=1977-06", then="app.setMode(null);")
        self.assertEqual((got["mode"], got["lens"]), (None, None))
        self.assertTrue(got["isBase"])
        self.assertIn("julio de 2023", got["heading"])
        got = self.open("#lens=participacion&eleccion=1977-06", then="""app.setMode(null);
            const p = app.lensById.get('participacion'); globalThis.extra = { note: p.note, national: p.national };""")
        lens = {l["id"]: l for l in json.loads((DATA / "lenses.json").read_text())["lenses"]}["participacion"]
        self.assertEqual(got["extra"], {"note": lens["note"], "national": lens["national"]})

    def test_steps_and_play(self):
        got = self.open("#lens=elecciones&eleccion=2019-04", then="""
            els.get('[data-step="1"]').onclick(); const a = app.keys.get('eleccion').get();
            els.get('[data-step="-1"]').onclick(); els.get('[data-step="-1"]').onclick(); const b = app.keys.get('eleccion').get();
            globalThis.addEventListener = () => {}; globalThis.removeEventListener = () => {};
            els.get('[data-play]').onclick(); await tick(); await tick();
            const extra = { a, b, playing: els.get('[data-play]').attrs['aria-pressed'], afterPlay: app.keys.get('eleccion').get() };
            els.get('[data-play]').onclick(); globalThis.extra = extra;""")
        self.assertEqual(got["extra"]["a"], "2019-11")
        self.assertEqual(got["extra"]["b"], "2016-06")
        self.assertEqual(got["extra"]["playing"], "true")
        self.assertEqual(got["extra"]["afterPlay"], "2019-04")  # play steps from the one after

    def test_on_a_phone_the_panel_has_the_colour_key(self):
        got = self.open("#lens=elecciones", then="""
            const k = app.dockEl.querySelector('.pk-key');
            globalThis.extra = { cap: k.querySelector('.pk-cap').textContent, ticks: k.querySelector('.pk-ticks').innerHTML,
                                 inHtml: app.dockEl.innerHTML.includes('class="pk-key"') };""")
        self.assertTrue(got["extra"]["inHtml"])
        self.assertEqual(got["extra"]["cap"], "Candidatura más votada en cada hexágono")
        self.assertIn(">PP<", got["extra"]["ticks"])


if __name__ == "__main__":
    unittest.main()
