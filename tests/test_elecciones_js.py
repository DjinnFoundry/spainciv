"""The general elections in the browser (web/js/ext/elecciones): the selector's rules (model.js), the extension on the
stub app of tests/test_lens_panel_js.py with Spain's elecciones.json, opened from links, and the Back button on the
stand-in app of tests/js_app.py. Run with node; skipped without it."""

import json
import unittest

from pipeline.core.paths import ROOT
from pipeline.core.store import read_web
from test_lens_panel_js import NODE, PRELUDE, SPAIN, run
from tests.js_app import app_script, run as run_app

DATA = ROOT / "sites" / "es" / "data"


def model(body: str):
    return run("const E = await import('./web/js/ext/elecciones/model.js');\n" + body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_the_election_a_link_names(self):
        got = model("const ids = ['1977-06', '2019-04', '2019-11', '2023-07'];"
                    "out(['2019-11', '1977-06', '1983-01', '2019', 'nada', '', null].map((v) => E.parseElection(v, ids)));")
        self.assertEqual(got, [2, 0, None, None, None, None, None])

    def test_values_of_an_election_on_the_land_cells(self):
        got = model("""
            const index = E.landIndex([0, -1, 3, 3]);
            const base = { elecciones: [1], participacion: [0.7], fragmentacion: [2] };
            const votes = { elections: [{ winner: [3, 4, 5], turnout: [0.5, 0.6, 0.7], fragmentation: [4, 5, 6] }] };
            const latest = E.valuesFor(1, 1, base, votes, index), old = E.valuesFor(0, 1, base, votes, index);
            out({ index: [...index], latest, old, same: latest.elecciones === base.elecciones,
                  loading: E.valuesFor(0, 1, base, null, index) });""")
        self.assertEqual(got["index"], [0, -1, 1, 2])
        self.assertEqual(got["latest"], {"elecciones": [1], "participacion": [0.7], "fragmentacion": [2]})
        self.assertEqual(got["old"], {"elecciones": [3, None, 4, 5], "participacion": [0.5, None, 0.6, 0.7],
                                      "fragmentacion": [4, None, 5, 6]})
        self.assertTrue(got["same"])
        self.assertIsNone(got["loading"])

    def test_list_names_tooltip_lists_and_play_order(self):
        got = model("""
            const parties = [{ name: 'PSOE' }, { name: 'PP' }, { name: 'CiU' }];
            const lists = [{ siglas: 'PSOE', party: 0 }, { siglas: 'P.P.', party: 1 }, { siglas: 'CIU', party: 2 },
                           { siglas: 'PSC', party: 0, head: 0 }, { siglas: 'PSOE', party: 0, head: 0 }, { siglas: 'XYZ', party: null },
                           { siglas: 'PSE-EE (PSOE)', party: 0, head: 0 }, { siglas: 'PSE-EE/PSOE', party: 0, head: 0 },
                           { siglas: 'PSOEX', party: 0, head: 0 }];
            const top = [3, 355, 2, 201, -1, -1,  -1, -1, -1, -1, -1, -1];
            out([[0, 1, 2, 3, 4, 5, 6, 7, 8].map((k) => E.listLabel(lists, k, parties)), E.tipLists(top, 0, 3, lists, parties),
                 E.tipLists(top, 1, 3, lists, parties), E.tipLists(top, -1, 3, lists, parties),
                 E.playOrder(4, 3), E.playOrder(4, 1), E.playOrder(4, 0)]);""")
        self.assertEqual(got[0], ["PSOE", "PP", "CiU", "PSC (PSOE)", "PSOE", "XYZ", "PSE-EE (PSOE)", "PSE-EE/PSOE",
                                  "PSOEX (PSOE)"])
        self.assertEqual(got[1], [{"label": "PSC (PSOE)", "share": 0.355}, {"label": "CiU", "share": 0.201}])
        self.assertIsNone(got[2])
        self.assertIsNone(got[3])
        self.assertEqual(got[4:], [[0, 1, 2, 3], [2, 3], [1, 2, 3]])

    def test_vote_share_options(self):
        got = model("""
            const opts = [{ key: 'PP', kind: 'list', list: 0, share: 0.33 }, { key: 'PSOE', kind: 'list', list: 1, share: 0.32 },
                          { key: 'bloc:izquierda', kind: 'bloc', bloc: 'izquierda', share: 0.44 }, { key: 'otros', kind: 'other', share: 0.02 }];
            const lists = [{ siglas: 'PP', party: 0 }, { siglas: 'PSOE', party: 1 }], parties = [{ name: 'PP' }, { name: 'PSOE' }];
            const voto = { blocs: [{ id: 'izquierda', key: 'bloc:izquierda', view: 'territorial', name: 'Izquierda' }], others: 'Otras candidaturas' };
            const index = E.landIndex([0, -1, 2]);
            out({ idx: [null, 'PSOE', 'bloc:izquierda', 'CiU'].map((k) => E.optionIndex(opts, k)),
                  parse: ['PSOE', 'bloc:izquierda', 'otros', '¡TERUEL EXI', 'EH Bildu', 'U.P.N.', 'NA+', '<b>', 'bloc:Izq', 'x'.repeat(41)].map(E.parseOption),
                  values: E.shareValues({ shares: [[331, null], [5, 7]] }, 1, index), none: E.shareValues(null, 0, index),
                  labels: opts.map((o) => E.optionLabel(o, lists, parties, voto)) });""")
        self.assertEqual(got["idx"], [0, 1, 2, 0])
        self.assertEqual(got["parse"], ["PSOE", "bloc:izquierda", "otros", "¡TERUEL EXI", "EH Bildu", "U.P.N.", "NA+",
                                        None, None, None])
        self.assertEqual(got["values"], [0.005, None, 0.007])
        self.assertIsNone(got["none"])
        self.assertEqual(got["labels"], ["PP", "PSOE", "Izquierda", "Otras candidaturas"])

    def test_the_two_views_of_the_blocs(self):
        got = model("""
            const blocs = ['izquierda', 'derecha', 'centro', 'territorial'].map((id) => ({ id, key: `bloc:${id}`, view: 'territorial', name: id }))
              .concat(['izquierda', 'derecha', 'centro', 'sin'].map((id) => ({ id, key: `familia:${id}`, view: 'familia', name: `${id} (UE)`, short: id })));
            const voto = { blocs, others: 'Otras' };
            const options = [{ key: 'PSOE', kind: 'list', list: 0, blocs: { territorial: 'bloc:izquierda', familia: 'familia:izquierda' } },
                             { key: 'XYZ', kind: 'list', list: 1, blocs: {} }]
              .concat(blocs.map((b) => ({ key: b.key, kind: 'bloc', bloc: b.id, view: b.view })), [{ key: 'otros', kind: 'other' }]);
            const no = (ids) => options.filter((o) => !ids.includes(o.key));
            out({ parse: ['familia:centro', 'familia:Centro', 'familias:centro'].map(E.parseOption),
                  views: ['bloc:centro', 'familia:sin', 'PSOE', 'otros', null].map(E.viewOf),
                  label: E.optionLabel({ key: 'familia:centro', kind: 'bloc', bloc: 'centro', view: 'familia' }, [], [], voto),
                  short: ['familia:centro', 'bloc:centro'].map((key) => E.optionLabel({ key, kind: 'bloc' }, [], [], voto, true)),
                  to: [['bloc:izquierda', 'familia'], ['familia:izquierda', 'territorial'], ['bloc:territorial', 'familia'],
                       ['familia:sin', 'territorial'], ['bloc:centro', 'territorial'], ['PSOE', 'familia'], [null, 'familia'],
                       ['otros', 'territorial'], ['bloc:derecha', 'familia'], ['PSOE', 'territorial'], ['XYZ', 'familia']]
                    .map(([k, v]) => E.counterpart(options, k, v)),
                  first: [E.counterpart(no(['familia:sin']), 'bloc:territorial', 'familia'),
                          E.counterpart(no(['bloc:centro']), 'familia:centro', 'territorial')] });""")
        self.assertEqual(got["parse"], ["familia:centro", None, None])
        self.assertEqual(got["views"], ["territorial", "familia", None, None, None])
        self.assertEqual(got["label"], "centro (UE)")
        self.assertEqual(got["short"], ["centro", "centro"])  # a bloc without a short name keeps its name
        # A list (or the most voted, null) becomes its bloc in the view; one with none there stays.
        self.assertEqual(got["to"], ["familia:izquierda", "bloc:izquierda", "familia:sin", "bloc:territorial",
                                     "bloc:centro", "familia:izquierda", "familia:izquierda", "otros", "familia:derecha",
                                     "bloc:izquierda", "XYZ"])
        # No namesake in the election and no pair: null, the election's most voted list (Centro in 1996 has no
        # territorial twin), never a bloc of another meaning.
        self.assertEqual(got["first"], [None, None])


@unittest.skipUnless(NODE, "node is not installed")
class PanelTest(unittest.TestCase):
    """The extension on Spain's data, opened from links; the dock keeps the elements it is asked for. `votesAfter`
    holds elecciones_votos.json back until the test releases it (`release()`); `votesFail` makes it fail."""

    def open(self, link: str, then: str = "", data=("elecciones", "elecciones_votos"), pre: str = "", lang: str = "es"):
        return run(f"""
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: {json.dumps(list(data))} }} }}, null);
            // The English page lays the .en.json texts over the Spanish file, as the app does.
            const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
            const fileL = (n) => {json.dumps(lang)} === 'es' ? file(n) : lay(file(n), JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8')));
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            let release = () => {{}}, votesFail = false, votesAfter = false;
            app.loadData = async (n) => {{
              loads.push(n);
              if (n === 'elecciones_votos') {{
                if (votesAfter) await new Promise((r) => (release = r));
                if (votesFail) throw new Error('HTTP 503');
              }}
              return fileL(n);
            }};
            const lens = (id) => app.lensById.get(id);
            const base = lens('elecciones').values, votes = file('elecciones_votos'), doc = file('elecciones');
            const index = (await import('./web/js/ext/elecciones/model.js')).landIndex(world.owner);
            const at = (id) => votes.elections.findIndex((e) => e.id === id);
            const full = (id, f) => Array.from(index, (j) => (j < 0 ? null : votes.elections[at(id)][f][j]));
            const snap = () => {{
              const l = lens('elecciones'), cell = l.values.findIndex((v) => v != null);
              const g = (s) => els.get(s) ?? {{}};
              return {{ mode: app.mode, lens: app.state.lens?.id ?? null, loads: [...loads], refreshed: app.refreshed,
                       key: app.keys.get('eleccion')?.get() ?? null, registered: app.keys.has('eleccion'),
                       isBase: l.values === base, is1982: JSON.stringify(l.values) === JSON.stringify(full('1982-10', 'winner')),
                       heading: l.heading ?? null, title: g('.lens-panel-head h2').textContent ?? null,
                       badge: g('[data-badge]').textContent ?? null, coverage: g('[data-coverage]').textContent ?? null,
                       top: g('[data-top]').innerHTML ?? null, tip: l.tip ? l.tip(cell) : null,
                       figure: g('[data-figure]').textContent ?? null, label: g('[data-figure-label]').textContent ?? null,
                       national: g('[data-national]').textContent ?? null, status: g('[data-status]').textContent ?? null,
                       pick: g('[data-pick]').value ?? null, pickOff: !!g('[data-pick]').disabled,
                       nextOff: !!g('[data-step="1"]').disabled, prevOff: !!g('[data-step="-1"]').disabled,
                       playOff: !!g('[data-play]').disabled, dock: app.dockEl?.innerHTML ?? null }};
            }};
            {pre}
            (await import('./web/js/ext/elecciones/index.js')).install(app);
            for (let i = 0; i < 6; i++) await tick();
            {then}
            for (let i = 0; i < 6; i++) await tick();
            out({{ ...snap(), extra: typeof extra === 'undefined' ? null : extra }});
        """, PRELUDE + SPAIN)

    def test_without_the_data_nothing_is_installed(self):
        got = self.open("#lens=elecciones", data=())
        self.assertFalse(got["registered"])
        self.assertIsNone(got["tip"])
        self.assertEqual(got["loads"], [])

    def test_the_lens_alone_opens_the_latest_election_without_the_other_elections(self):
        got = self.open("#lens=elecciones")
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("elecciones", "elecciones", None))
        self.assertEqual(got["loads"], ["elecciones"])  # the latest's tooltip lists are in elecciones.json
        self.assertTrue(got["isBase"])  # lenses.json's values: the latest election
        self.assertEqual(got["title"], "Generales de julio de 2023")
        self.assertEqual(got["badge"], "23 de julio de 2023 · datos oficiales")
        self.assertEqual((got["label"], got["figure"]), ("Participación, residentes en España", "70,4\u00a0%"))
        self.assertIn("Con los residentes en el extranjero (CERA), 66,6\u00a0%", got["national"])
        self.assertIn("8131 municipios en el fichero", got["coverage"].replace(".", ""))
        self.assertIn("Usansolo se cuenta con Galdakao", got["coverage"])
        self.assertRegex(got["top"], 'title="PP">.*PP <span class="el-share">33,1\u00a0%')
        # A Galician hex: the PSOE's list there already names its party, so the tooltip does not add it again
        self.assertRegex(got["tip"], "^[^ ]+ \\d+,\\d\u00a0% · .*PSdeG-PSOE \\d+,\\d\u00a0% .+ del voto válido$")
        self.assertEqual(got["status"], "")

    def test_a_hex_is_named_by_the_list_that_ran_there(self):
        # Barcelona's hex: PSC ran there and counts with the PSOE.
        got = self.open("#lens=elecciones", then="""
            const bcn = file('cities').find((c) => c.name === 'Barcelona');
            globalThis.extra = lens('elecciones').tip(bcn.cell);""")
        # By section since E594: the hex of Barcelona's centre holds part of the city only
        self.assertRegex(got["extra"], "^PSC \\(PSOE\\) \\d+,\\d\u00a0% · ")
        self.assertIn("SUMAR - ECP ", got["extra"])  # its siglas name its party: no «(SUMAR)» after them
        self.assertNotIn("(SUMAR)", got["extra"])

    def test_spain_s_figure_follows_the_lens(self):
        got = self.open("#lens=fragmentacion")
        meta = json.loads((DATA / "elecciones.json").read_text())["elections"][-1]["national"]
        self.assertEqual(got["label"], "Fragmentación del voto, residentes en España")
        self.assertEqual(got["figure"], f"{meta['fragmentation']:.1f}".replace(".", ",") + " partidos efectivos")

    def test_a_lens_already_on_before_the_install_opens_the_panel(self):
        got = self.open("", then="", pre="app.state.lens = app.lensById.get('fragmentacion');")
        self.assertEqual((got["mode"], got["lens"]), ("elecciones", "fragmentacion"))

    def test_a_link_with_an_election_shows_it(self):
        got = self.open("#lens=participacion&eleccion=1982-10")
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("elecciones", "participacion", "1982-10"))
        self.assertEqual(got["loads"], ["elecciones", "elecciones_votos"])
        self.assertTrue(got["is1982"])  # the 1982 values, in another array than the one on screen
        self.assertGreater(got["refreshed"], 0)
        self.assertEqual(got["heading"], "Candidatura más votada · generales de octubre de 1982")
        self.assertEqual(got["badge"], "28 de octubre de 1982 · datos del escrutinio del Ministerio, no oficiales")
        self.assertIn("sin resultado, porque el fichero no trae sus datos", got["coverage"])
        self.assertIn("fuera del mapa: Pedrosa del Rey (184 en el censo)", got["coverage"])
        # 1982's national row does not reconcile with its municipal rows: no turnout "with CERA"
        self.assertIn("no cuadra con la suma de los municipios", got["national"])
        self.assertNotIn("80,0", got["national"])
        got = self.open("#lens=participacion&eleccion=1982-10", then="""
            const p = app.lensById.get('participacion'), f = app.lensById.get('fragmentacion');
            globalThis.extra = { note: p.note, national: p.national, frag: f.national };""")
        meta = json.loads((DATA / "elecciones.json").read_text())["elections"][2]
        self.assertEqual(got["extra"]["note"], meta["note"])
        self.assertIn("no cuadra", got["extra"]["note"])
        self.assertEqual((got["extra"]["national"], got["extra"]["frag"]),
                         (meta["national"]["turnout_cer"], meta["national"]["fragmentation"]))

    def test_while_the_other_elections_load_the_map_and_the_panel_stay_on_the_one_shown(self):
        got = self.open("#lens=elecciones&eleccion=1982-10", pre="votesAfter = true;", then="""
            const waiting = snap();
            release(); for (let i = 0; i < 6; i++) await tick();
            globalThis.extra = waiting;""")
        waiting = got["extra"]
        self.assertTrue(waiting["isBase"])  # the map still has 2023
        self.assertEqual(waiting["title"], "Generales de julio de 2023")  # and so does the panel
        self.assertEqual(waiting["status"], "Cargando el mapa de octubre de 1982…")
        self.assertEqual((waiting["pick"], waiting["key"]), ("2", "1982-10"))
        self.assertTrue(waiting["nextOff"] and waiting["prevOff"] and waiting["playOff"])
        self.assertTrue(got["is1982"])  # then 1982, on both
        self.assertEqual((got["title"], got["status"], got["nextOff"], got["playOff"]),
                         ("Generales de octubre de 1982", "", False, False))

    def test_when_the_other_elections_fail_to_load_the_latest_stays_and_the_panel_says_so(self):
        got = self.open("#lens=elecciones&eleccion=1982-10", pre="votesFail = true;", then="""
            els.get('[data-step="-1"]').onclick();""")
        self.assertTrue(got["isBase"])
        self.assertEqual(got["title"], "Generales de julio de 2023")
        self.assertEqual(got["status"], "No se han podido cargar los resultados de las otras elecciones: el mapa solo "
                                        "tiene la de julio de 2023.")
        self.assertTrue(got["pickOff"] and got["prevOff"] and got["nextOff"] and got["playOff"])
        self.assertEqual((got["pick"], got["key"]), ("15", None))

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
        lens = {l["id"]: l for l in read_web(DATA, "lenses.json")["lenses"]}["participacion"]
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

    def test_play_from_the_latest_loads_the_other_elections(self):
        got = self.open("#lens=elecciones", then="""
            globalThis.addEventListener = () => {}; globalThis.removeEventListener = () => {};
            els.get('[data-play]').onclick(); for (let i = 0; i < 4; i++) await tick();
            globalThis.extra = app.keys.get('eleccion').get(); els.get('[data-play]').onclick();""")
        self.assertEqual(got["loads"], ["elecciones", "elecciones_votos"])
        self.assertEqual(got["extra"], "1977-06")

    def test_stopping_play_writes_the_election_and_the_speed_keeps_it_playing(self):
        got = self.open("#lens=elecciones&eleccion=2019-04", then="""
            const on = {};
            globalThis.addEventListener = (type, f) => (on[type] = f); globalThis.removeEventListener = (type) => delete on[type];
            let writes = 0;
            app.hash.update = () => writes++;
            const P = await import('./web/js/ext/playback.js');
            els.get('[data-play]').onclick(); await tick(); await tick();
            on.pointerdown({ target: { closest: (s) => (s === '[data-playback]' ? {} : null) } });
            els.get('.pb-speed').onclick({ target: { closest: (s) => (s === '[data-speed]' ? { dataset: { speed: '2' } } : null) } });
            const kept = { playing: els.get('[data-play]').attrs['aria-pressed'], speed: P.speed(), writes };
            on.pointerdown({ target: { closest: () => null } });
            globalThis.extra = { kept, stopped: els.get('[data-play]').attrs['aria-pressed'], writes, key: app.keys.get('eleccion').get(),
                                 text: els.get('[data-play]').innerHTML };""")
        self.assertEqual(got["extra"]["kept"], {"playing": "true", "speed": 2, "writes": 0})
        self.assertEqual(got["extra"]["stopped"], "false")
        self.assertEqual((got["extra"]["writes"], got["extra"]["key"]), (1, "2019-11"))  # the URL gets where it stopped
        self.assertEqual(got["extra"]["text"], '<span aria-hidden="true">▶</span> Una a una')

    def test_a_pause_in_the_same_task_as_a_step_writes_the_election_shown(self):
        # A pause that lands in the same task as the end of a wait, before or after that step shows its election: the URL
        # gets the election on screen, once.
        for after in (False, True):
            with self.subTest(after=after):
                got = self.open("#lens=elecciones&eleccion=1993-06", then=f"""
                    globalThis.addEventListener = () => {{}}; globalThis.removeEventListener = () => {{}};
                    const writes = [];
                    app.hash.update = () => writes.push(app.keys.get('eleccion').get());
                    const real = setTimeout;
                    let fire;
                    globalThis.setTimeout = (f, ms = 0, ...a) => (ms >= 1200 ? ((fire = f), 0) : real(f, ms, ...a));
                    els.get('[data-play]').onclick(); await tick(); await tick(); await tick();
                    fire();
                    if ({'true' if after else 'false'}) await Promise.resolve(); // the step's turn comes before the click
                    els.get('[data-play]').onclick();
                    await tick(); await tick();
                    globalThis.setTimeout = real;
                    globalThis.extra = {{ writes, key: app.keys.get('eleccion').get(), title: els.get('.lens-panel-head h2').textContent }};""")
                shown = "2000-03" if after else "1996-03"
                self.assertEqual(got["extra"]["writes"], [shown])
                self.assertEqual(got["extra"]["key"], shown)
                self.assertIn("marzo de " + shown[:4], got["extra"]["title"])

    def test_on_a_phone_the_panel_has_the_colour_key(self):
        got = self.open("#lens=elecciones", then="""
            const k = app.dockEl.querySelector('.pk-key');
            globalThis.extra = { cap: k.querySelector('.pk-cap').textContent, ticks: k.querySelector('.pk-ticks').innerHTML,
                                 inHtml: app.dockEl.innerHTML.includes('class="pk-key"') };""")
        self.assertTrue(got["extra"]["inHtml"])
        self.assertEqual(got["extra"]["cap"], "Candidatura más votada en cada hexágono")
        self.assertIn(">PP<", got["extra"]["ticks"])

    VOTE = """
        const v = lens('voto'), g = (s) => els.get(s) ?? {};
        const file2 = (id) => file(`elecciones_cuotas/${id}`);
        const opts = (id) => doc.elections.find((e) => e.id === id).options;
        const expect = (id, key) => { const k = opts(id).findIndex((o) => o.key === key);
          return Array.from(index, (j) => (j < 0 || file2(id).shares[k][j] == null ? null : file2(id).shares[k][j] / 1000)); };
        globalThis.extra = { heading: v.heading, option: v.option, ramp: v.ramp, domain: v.domain, national: v.national,
          pickHidden: !!g('[data-option-wrap]').hidden, ruleHidden: !!g('[data-rule]').hidden,
          viewHidden: !!g('[data-view-wrap]').hidden, view: g('[data-view]').value ?? null,
          rule: g('[data-rule-text]').textContent ?? null, note: v.note, status: g('[data-status]').textContent ?? null,
          options: g('[data-option]').innerHTML ?? '', base: g('[data-base]').textContent ?? null,
          tip: v.tip(v.values.findIndex((x) => x != null)), styles: doc.voto.styles, numbers: [...numbers],
          matches: (id, key) => JSON.stringify(v.values) === JSON.stringify(expect(id, key)) };
        globalThis.extra.m1982 = globalThis.extra.matches('1982-10', 'bloc:izquierda');
        globalThis.extra.mPsoe = globalThis.extra.matches('2023-07', 'PSOE');
        globalThis.extra.mPp = globalThis.extra.matches('2023-07', 'PP');
        delete globalThis.extra.matches;"""
    PRE = """const numbers = []; app.loadNumbers = async (p) => (numbers.push(p), file(p));"""

    def test_the_vote_lens_opens_on_the_latest_election_s_most_voted_list_without_its_file(self):
        got = self.open("#lens=voto", then=self.VOTE, pre=self.PRE)
        x = got["extra"]
        self.assertEqual((got["mode"], got["lens"], got["key"]), ("elecciones", "voto", None))
        self.assertTrue(x["mPp"])  # lenses.json's values: the first option of the latest election, without its file
        self.assertEqual(x["numbers"], [])
        self.assertEqual((x["option"], x["heading"]), ("PP", "PP, parte del voto · generales de julio de 2023"))
        self.assertFalse(x["pickHidden"])
        self.assertFalse(x["ruleHidden"])
        self.assertIn('<optgroup label="Candidaturas"><option value="PP">PP · 33,1\u00a0%</option>', x["options"])
        self.assertIn('<optgroup label="Bloques · Nacionalistas aparte"><option value="bloc:izquierda">Izquierda · 44,0\u00a0%</option>', x["options"])
        self.assertIn("Por sección censal:", x["base"])
        self.assertRegex(x["tip"], "^PP \\d+,\\d\u00a0% \\(España: 33,1\u00a0%\\) · ")
        self.assertEqual((got["label"], got["figure"]), ("PP en España, residentes en España", "33,1\u00a0%"))

    def test_a_link_names_the_option_and_the_election(self):
        got = self.open("#lens=voto&eleccion=1982-10&partido=bloc:izquierda", then=self.VOTE, pre=self.PRE)
        x = got["extra"]
        self.assertEqual(x["numbers"], ["elecciones_cuotas/1982-10"])
        self.assertTrue(x["m1982"])
        self.assertEqual(x["heading"], "Izquierda, parte del voto · generales de octubre de 1982")
        self.assertEqual(x["ramp"], x["styles"]["bloc:izquierda"]["ramp"])
        self.assertEqual(x["domain"], x["styles"]["bloc:izquierda"]["domain"])
        self.assertIn("Por municipio:", x["base"])
        self.assertEqual(got["key"], "1982-10")

    def test_picking_an_option_loads_its_election_s_file_and_writes_the_link(self):
        got = self.open("#lens=voto", then="""
            const sel = els.get('[data-option]'); sel.value = 'PSOE'; sel.onchange();
            for (let i = 0; i < 6; i++) await tick();""" + self.VOTE + """
            globalThis.extra.link = app.keys.get('partido').get();""", pre=self.PRE)
        x = got["extra"]
        self.assertTrue(x["mPsoe"])
        self.assertEqual(x["numbers"], ["elecciones_cuotas/2023-07"])
        self.assertEqual((x["option"], x["link"]), ("PSOE", "PSOE"))

    def test_a_file_that_fails_keeps_the_map_and_the_option_it_had(self):
        got = self.open("#lens=voto", then="""
            const sel = els.get('[data-option]'); sel.value = 'PSOE'; sel.onchange();
            for (let i = 0; i < 6; i++) await tick();""" + self.VOTE + """
            globalThis.extra.link = app.keys.get('partido').get();""",
            pre="const numbers = []; app.loadNumbers = async (p) => { numbers.push(p); throw new Error('HTTP 503'); };")
        x = got["extra"]
        self.assertTrue(x["mPp"])
        self.assertEqual((x["option"], x["link"]), ("PP", None))
        self.assertEqual(got["status"], "No se ha podido cargar ese mapa de voto: el mapa sigue con el que tenía.")

    def test_the_picker_hides_on_the_other_lenses(self):
        got = self.open("#lens=participacion", then=self.VOTE, pre=self.PRE)
        self.assertTrue(got["extra"]["pickHidden"])
        self.assertTrue(got["extra"]["ruleHidden"])
        self.assertTrue(got["extra"]["viewHidden"])
        self.assertEqual(got["extra"]["numbers"], [])

    def test_the_view_of_the_blocs_opens_on_the_nationalists_apart(self):
        got = self.open("#lens=voto", then=self.VOTE, pre=self.PRE)
        x = got["extra"]
        self.assertFalse(x["viewHidden"])
        self.assertEqual(x["view"], "territorial")
        self.assertIn('<option value="bloc:territorial">Nacionalistas y regionalistas · ', x["options"])
        self.assertNotIn("familia:", x["options"])
        self.assertEqual(x["rule"], "Los bloques son una clasificación de este mapa, con una regla para todos los "
                                    "partidos.")
        html = got["dock"]
        self.assertIn('<option value="territorial">Nacionalistas aparte</option>'
                      '<option value="familia">Por familia europea</option>', html)

    SWITCH = """
        const sel = els.get('[data-view]'), writes = [];
        app.hash.update = () => writes.push(app.keys.get('partido').get());
        sel.value = 'familia'; sel.onchange();
        for (let i = 0; i < 6; i++) await tick();"""

    def test_switching_the_view_swaps_a_bloc_for_its_counterpart(self):
        for link, to in (("#lens=voto&partido=bloc:izquierda", "familia:izquierda"),
                         ("#lens=voto&partido=bloc:territorial", "familia:sin")):
            with self.subTest(link=link):
                got = self.open(link, then=self.SWITCH + self.VOTE + "globalThis.extra.writes = writes;", pre=self.PRE)
                x = got["extra"]
                self.assertEqual((x["option"], x["view"], x["writes"]), (to, "familia", [to]))
                self.assertEqual(x["ramp"], x["styles"][to]["ramp"])
                self.assertIn('<optgroup label="Bloques · Por familia europea"><option value="familia:izquierda">'
                              'Izquierda · ', x["options"])
                self.assertIn('<option value="familia:sin">Sin familia europea · ', x["options"])
                self.assertNotIn("bloc:", x["options"])
                self.assertEqual(x["rule"], "En esta vista, los nacionalistas y regionalistas van con su familia "
                                            "europea.")
                self.assertIn("En esta vista, cada partido nacionalista o regionalista va con su familia europea",
                              x["note"])

    def test_a_bloc_the_other_view_lacks_that_year_goes_to_the_most_voted_list(self):
        got = self.open("#lens=voto&eleccion=1996-03&partido=familia:centro",
                        then=self.SWITCH.replace("'familia'", "'territorial'") + self.VOTE
                        + "globalThis.extra.writes = writes;", pre=self.PRE)
        x = got["extra"]
        self.assertEqual((x["option"], x["view"], x["writes"]), ("PP", "territorial", [None]))

    def test_switching_the_view_with_a_list_shows_its_bloc_there(self):
        got = self.open("#lens=voto", then=self.SWITCH + self.VOTE + "globalThis.extra.writes = writes;", pre=self.PRE)
        x = got["extra"]
        self.assertEqual((x["option"], x["view"], x["writes"], x["numbers"]),
                         ("familia:derecha", "familia", ["familia:derecha"], ["elecciones_cuotas/2023-07"]))
        self.assertEqual(x["heading"], "Derecha (por familia europea), parte del voto · generales de julio de 2023")
        self.assertEqual(x["status"], "")  # the file is in: the panel no longer says it is loading
        self.assertIn('<option value="familia:derecha">Derecha · ', x["options"])

    def test_a_link_with_a_familia_bloc_opens_its_view(self):
        got = self.open("#lens=voto&eleccion=1996-03&partido=familia:centro", then=self.VOTE, pre=self.PRE)
        x = got["extra"]
        self.assertEqual((x["option"], x["view"], got["key"]), ("familia:centro", "familia", "1996-03"))
        self.assertEqual(x["heading"], "Centro (por familia europea), parte del voto · generales de marzo de 1996")
        self.assertEqual(x["numbers"], ["elecciones_cuotas/1996-03"])
        self.assertEqual(x["domain"], x["styles"]["familia:centro"]["domain"])
        self.assertEqual(got["label"], "Centro (por familia europea) en España, residentes en España")
        self.assertRegex(x["tip"], "^Centro \\(por familia europea\\) \\d+,\\d\u00a0% \\(España: ")

    def test_the_view_in_english(self):
        got = self.open("#lens=voto&partido=familia:sin", then=self.VOTE, pre=self.PRE, lang="en")
        x = got["extra"]
        self.assertEqual(x["rule"], "In this view, nationalist and regionalist parties go with their European family.")
        self.assertIn('<option value="familia">By European family</option>', got["dock"])
        self.assertIn("Nationalists and regionalists without a European family", x["heading"])


# The stand-in app of tests/js_app.py (real hash state and history) with this extension and Spain's election files.
ELECTIONS_APP = app_script("elecciones", ["elecciones", "elecciones_votos"])


@unittest.skipUnless(NODE, "node is not installed")
class BackTest(unittest.TestCase):
    def drive(self, body: str):
        return run_app(ELECTIONS_APP + body)

    def test_back_to_the_lens_without_an_election_shows_the_latest(self):
        self.assertIn("ext/elecciones/index.js", ELECTIONS_APP)
        got = self.drive("""
            await go('#lens=elecciones');
            for (let i = 0; i < 6; i++) await settle();
            const title = () => dock.querySelector('.lens-panel-head h2').textContent;
            const opened = { hash: location.hash, title: title() };
            await paste('#lens=elecciones&eleccion=1982-10');
            for (let i = 0; i < 6; i++) await settle();
            const picked = { hash: location.hash, title: title() };
            await back();
            for (let i = 0; i < 6; i++) await settle();
            out({ opened, picked, backed: { hash: location.hash, title: title() } });
        """)
        self.assertEqual(got["opened"], {"hash": "#lens=elecciones", "title": "Generales de julio de 2023"})
        self.assertEqual(got["picked"], {"hash": "#lens=elecciones&eleccion=1982-10", "title": "Generales de octubre de 1982"})
        self.assertEqual(got["backed"], got["opened"])

    def test_a_link_changed_in_place_sets_the_view_as_a_reload(self):
        """A301: a link without a bloc key opens the default view, whether it is loaded or reached by Back, Forward or
        the address bar."""
        got = self.drive("""
            await go('#lens=voto&partido=familia:centro');
            for (let i = 0; i < 6; i++) await settle();
            const view = () => dock.querySelector('[data-view]').value;
            const opened = view();
            await paste('#lens=voto');
            for (let i = 0; i < 6; i++) await settle();
            const pasted = view();
            await back();
            for (let i = 0; i < 6; i++) await settle();
            const backed = view();
            await go('#lens=voto');
            for (let i = 0; i < 6; i++) await settle();
            out({ opened, pasted, backed, reloaded: view() });
        """)
        self.assertEqual(got, {"opened": "familia", "pasted": "territorial", "backed": "familia",
                               "reloaded": "territorial"})


if __name__ == "__main__":
    unittest.main()
