"""The wildfires day-by-day lens in the browser: the rules (web/js/ext/incendios/model.js) on a made-up file, and the
extension (web/js/ext/incendios/index.js) installed on Spain's data and opened from links: the panel, the fire and day
in the URL, an unknown fire, the tooltip, a day switch that only refreshes the lens, a fire picked from the list, and
play on the shared control (web/js/ext/playback.js).
Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, play_at_four, run as run_panel

NODE = shutil.which("node")
FILE = ROOT / "sites/es/data/incendios_dia.json"

PASS = {"time": "03:41", "sat": "N20", "frp": 10.0}
DOC = {
    "domain": [1, 3],
    "fires": [
        {"id": "1", "name": "Ferreras de Arriba (Zamora)", "area_ha": 28046, "effis_start": "2022-06-16",
         "days": ["2022-06-16", "2022-06-17", "2022-06-18"],
         "passes": [{**PASS, "day": 0, "n": 2}, {**PASS, "day": 1, "n": 1}, {**PASS, "day": 1, "n": 2},
                    {**PASS, "day": 2, "n": 1}],
         "x": [1, 2, 3, 4, 5, 6], "y": [1, 2, 3, 4, 5, 6], "cells": [[1, 0, 2], [2, 1, 3], [3, 2, 1]]},
        {"id": "2", "name": "Pinofranqueado (Cáceres)", "area_ha": 10843, "effis_start": "2023-05-17",
         "days": ["2023-05-18", "2023-05-19"], "passes": [{**PASS, "day": 0, "n": 2}],
         "x": [7, 8], "y": [7, 8], "cells": [[3, 0, 1], [4, 0, 1]]},
        {"id": "3", "name": "Tábara (Zamora)", "area_ha": 10000, "effis_start": "2022-07-17",
         "days": ["2022-07-18", "2022-07-19"], "passes": [{**PASS, "day": 1, "n": 1}],
         "x": [9], "y": [9], "cells": [[3, 1, 1]]},
    ],
}

MODEL = f"""
const M = await import('./web/js/ext/incendios/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {json.dumps(DOC)};
const [a, b] = doc.fires;
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", MODEL + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_hex_values_hide_the_picked_fires_later_hexes_and_keep_the_others(self):
        got = run("""out([M.hexValues(doc, 6, 0, 0), M.hexValues(doc, 6, 0, null), M.hexValues(doc, 6, 1, 0),
                         M.hexValues(doc, 6, 2, null)]);""")
        self.assertEqual(got[0], [None, 1, None, 1, 1, None])  # cell 2 is fire 0's day 2: not yet, and no one else's
        self.assertEqual(got[1], [None, 1, 2, 3, 1, None])
        self.assertEqual(got[2], [None, 1, 2, 1, 1, None])  # the picked fire owns the cells it has reached
        self.assertEqual(got[3], [None, 1, 2, 2, 1, None])

    def test_one_owner_for_a_cells_colour_and_tooltip(self):
        # Cell 3 is in all three fires: day 3 of fire 0, day 1 of fire 1, day 2 of fire 2.
        got = run("""const by = M.cellFires(doc), o = (p, d) => M.ownerOf(doc, by, 3, p, d);
                     out([[o(2, 0), M.hexValues(doc, 6, 2, 0)[3]], [o(0, 1), M.hexValues(doc, 6, 0, 1)[3]],
                          o(2, null), M.ownerOf(doc, by, 2, 0, 0), M.ownerOf(doc, by, 5, 0, null)]);""")
        # Fire 2 picked, not there yet on its day 1: the largest other fire (0), whose day 3 the colour shows too.
        self.assertEqual(got[0], [{"k": 0, "first": 2, "count": 1, "later": False}, 3])
        # Fire 0 picked on its day 2 has not reached it: fire 1 burned it, so its day 1, not "no big fire".
        self.assertEqual(got[1], [{"k": 1, "first": 0, "count": 1, "later": False}, 1])
        self.assertEqual(got[2], {"k": 2, "first": 1, "count": 1, "later": False})
        self.assertEqual(got[3], {"k": 0, "first": 1, "count": 3, "later": True})  # only the picked fire, later
        self.assertIsNone(got[4])

    def test_day_stats_and_point_ranges(self):
        got = run("""out([M.dayStats(a, 1), M.dayStats(a, 0).cumulative, M.pointsUpTo(a, 0), M.pointsUpTo(a, 1),
                         M.pointsUpTo(a, 2), M.pointsUpTo(a, null), M.perDay(a), [...M.pointDays(a)]]);""")
        self.assertEqual(got[0]["count"], 3)
        self.assertEqual([p["from"] for p in got[0]["passes"]], [2, 3])
        self.assertEqual(got[0]["cumulative"], 5)
        self.assertEqual(got[1], 2)
        self.assertEqual(got[2:6], [{"start": 0, "end": 2}, {"start": 2, "end": 5}, {"start": 5, "end": 6},
                                    {"start": 6, "end": 6}])  # the whole fire: every point, none of its own day
        self.assertEqual(got[6:], [[2, 3, 1], [0, 0, 1, 1, 1, 2]])

    def test_links_parse_only_what_the_file_has_and_leave_defaults_out(self):
        got = run("""out([['2', '1', '999', '', null].map((v) => M.parseFire(v, doc)),
                         ['2022-06-17', '2022-06-19', '17-06-2022', null].map((v) => M.parseDay(v, a)),
                         M.hashOf(doc, 0, null), M.hashOf(doc, 1, 0), M.hashOf(doc, 0, 2)]);""")
        self.assertEqual(got[0], [1, 0, None, None, None])  # 999 is not in the file
        self.assertEqual(got[1], [1, None, None, None])
        self.assertEqual(got[2:], [{"fire": None, "day": None}, {"fire": "2", "day": "2023-05-18"},
                                   {"fire": None, "day": "2022-06-18"}])  # the last day is a day, not the whole

    def test_labels_play_order_and_cells(self):
        got = run("""out([M.fireLabel(a), M.playOrder(a, null), M.playOrder(a, 2), M.playOrder(a, 0),
                         [...M.cellFires(doc)], M.cellIn(a, 2), M.cellIn(a, 9)]);""")
        self.assertEqual(got[0], {"name": "Ferreras de Arriba (Zamora)", "year": 2022, "month": 6, "area": 28046})
        self.assertEqual(got[1:4], [[0, 1, 2], [0, 1, 2], [1, 2]])
        self.assertEqual(got[4], [[1, [0]], [2, [0]], [3, [0, 1, 2]], [4, [1]]])
        self.assertEqual(got[5:], [{"first": 1, "count": 3}, None])


@unittest.skipUnless(NODE and FILE.exists(), "node is not installed or incendios_dia.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = ""):
        return run_panel(f"""
            globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
            globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
            setCountry({{ country: {{ ...world.country, lang: 'es', locale: 'es-ES', data: ['incendios_dia'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            let after = null;
            const addLens = app.addLens;
            app.addLens = (l, o) => (after = o?.after ?? null, addLens.call(app, l));
            const els = new Map(), loads = [], fits = [], overlays = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), file(n)), fitBounds: (...a) => fits.push(a),
                                  registerOverlay: (o) => overlays.push(o) }});
            let hashUpdates = 0;
            app.hash.update = () => hashUpdates++;
            (await import('./web/js/ext/incendios/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const keys = Object.fromEntries(['incendio', 'incendio_dia'].map((k) => [k, app.keys.get(k).get()]));
            out({{ mode: app.mode, lens: lens()?.id ?? null, keys, loads, refreshed: app.refreshed,
                   painted: lens()?.values.filter((v) => v != null).length ?? null,
                   dayline: els.get('[data-dayline]')?.innerHTML ?? null, title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   after, fits: fits.length, hashUpdates, overlays: overlays.map((o) => o.id),
                   ticks: els.get('.pk-ticks')?.innerHTML ?? null, effis: els.get('[data-effis]')?.textContent ?? null,
                   scroll: app.dockEl?.scrollTop ?? null, note: app.lensById.get('incendios_dia').note ?? null,
                   scaleText: app.lensById.get('incendios_dia').scale_text ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_the_panel_on_the_largest_fire_whole(self):
        doc = json.loads(FILE.read_text())
        got = self.open("#lens=incendios_dia")
        self.assertEqual((got["mode"], got["lens"], got["loads"]), ("incendios", "incendios_dia", ["incendios_dia"]))
        self.assertEqual(got["keys"], {"incendio": None, "incendio_dia": None})
        self.assertEqual(got["title"], doc["fires"][0]["name"])
        self.assertEqual(got["painted"], len({c for f in doc["fires"] for c, _, _ in f["cells"]}))
        self.assertEqual(got["after"], "wildfires")
        # The painted note keeps the line that names the EFFIS lens by its own title (DECISIONS E358, A127).
        self.assertTrue(got["note"].startswith("Cada cuadrado es el centro de un píxel"), got["note"])
        self.assertTrue(got["note"].endswith("«Superficie quemada 2016-2025»."), got["note"])
        self.assertEqual(got["overlays"], ["incendios-dia"])
        # The Almanac's scale line says what the colours span, not the placeholder domain [1, 2] with no unit.
        self.assertEqual(got["scaleText"], "Lineal, del primer al último día del incendio que se ve: cada incendio tiene su escala.")
        f = doc["fires"][0]
        self.assertIn(f"Todo el incendio</b> · {len(f['days'])} días", got["dayline"])  # whole, with no day of its own
        self.assertEqual(got["fits"], 1)  # the map flies to the fire: nobody has moved it
        # The phone's key is on the fire's own days from the first paint, not the lens's placeholder [1, 2].
        mid = round((1 + len(f["days"])) / 2)
        self.assertEqual(got["ticks"], f"<span>1</span><span>{mid}</span><span>{len(f['days'])}</span>")

    def test_a_link_with_a_camera_stays_there(self):
        self.assertEqual(self.open("#lens=incendios_dia&at=10,20,1")["fits"], 0)

    def test_a_shared_cell_shows_one_fire_in_its_colour_and_tooltip(self):
        doc = json.loads(FILE.read_text())
        fires = {}
        for k, f in enumerate(doc["fires"]):
            for c, first, _ in f["cells"]:
                fires.setdefault(c, []).append((k, first))
        cell, ks = next((c, ks) for c, ks in sorted(fires.items()) if len(ks) > 1 and all(k != 0 for k, _ in ks))
        k, first = ks[0]  # the default pick (fire 0) does not have it: the largest of its fires owns it
        got = self.open("#lens=incendios_dia", f"var res = [lens().values[{cell}], lens().tip({cell})];")
        self.assertEqual(got["res"][0], first + 1)
        self.assertIn(f"{doc['fires'][k]['name']},", got["res"][1])
        self.assertIn(f"por primera vez el día {first + 1} ", got["res"][1])

    def test_a_link_with_a_fire_and_a_day(self):
        got = self.open("#lens=incendios_dia&incendio=203513&incendio_dia=2022-06-17")
        self.assertEqual(got["keys"], {"incendio": "203513", "incendio_dia": "2022-06-17"})
        self.assertEqual(got["title"], "Ferreras de Arriba (Zamora)")
        self.assertIn("<b>17 jun 2022</b>", got["dayline"])
        self.assertIn("día 2 de 9", got["dayline"])

    def test_an_unknown_fire_falls_back_to_the_largest(self):
        doc = json.loads(FILE.read_text())
        got = self.open("#lens=incendios_dia&incendio=999999999")
        self.assertEqual((got["mode"], got["lens"]), ("incendios", "incendios_dia"))
        self.assertEqual(got["keys"]["incendio"], None)
        self.assertEqual(got["title"], doc["fires"][0]["name"])
        self.assertGreaterEqual(got["hashUpdates"], 1)

    def test_switching_the_day_only_refreshes_the_lens(self):
        got = self.open("#lens=incendios_dia&incendio=203513", """
            const before = app.refreshed, values = lens().values, painted = values.filter((v) => v != null).length;
            app.keys.get('incendio_dia').set('2022-06-16');
            var res = [app.refreshed - before, lens().values !== values, lens().values.filter((v) => v != null).length < painted];""")
        self.assertEqual(got["res"], [1, True, True])
        self.assertEqual(got["keys"]["incendio_dia"], "2022-06-16")

    def test_the_tooltip_names_the_fire_and_the_first_day(self):
        doc = json.loads(FILE.read_text())
        f = next(x for x in doc["fires"] if x["id"] == "203513")
        cell, first, n = f["cells"][0]
        got = self.open("#lens=incendios_dia&incendio=203513", f"var res = lens().tip({cell});")
        self.assertIn("Ferreras de Arriba (Zamora), junio de 2022", got["res"])
        self.assertIn(f"por primera vez el día {first + 1}", got["res"])

    def test_a_fire_in_the_list_flies_there(self):
        got = self.open("#lens=incendios_dia", """
            const list = app.dockEl.querySelector('[data-fires]');
            list.onclick({ target: { closest: () => ({ dataset: { fire: '3' } }) } });""")
        self.assertEqual(got["fits"], 2)  # on load, then on the pick
        self.assertIsNotNone(got["keys"]["incendio"])
        self.assertEqual(got["scroll"], 0)

    def test_an_effis_end_of_start_plus_whole_days_is_not_shown_as_the_end(self):
        got = self.open("#lens=incendios_dia&incendio=206474")
        self.assertEqual(got["title"], "Tábara (Zamora)")
        self.assertIn("más 7 días justos", got["effis"])
        self.assertNotIn("fin 24", got["effis"])

    def test_play_steps_the_days_at_the_chosen_speed_and_stopping_writes_the_day(self):
        got = self.open("#lens=incendios_dia&incendio=203513&incendio_dia=2022-06-16",
                        "const w0 = hashUpdates;" + play_at_four("incendio_dia") + """
            const html = app.dockEl.innerHTML;
            var res = { played, html: ['data-playback', 'data-speed="4"', 'title="Pasa por los días'].map((s) => html.includes(s)),
                        text: els.get('[data-play]').innerHTML, writes: hashUpdates - w0 };""")["res"]
        self.assertEqual(got["played"]["before"], [900])  # PLAY_MS at ×1
        self.assertEqual(got["played"]["after"], [225])  # the first wait after the click is the one re-armed with the time left
        self.assertEqual((got["played"]["speed"], got["played"]["playing"]), (4, "true"))
        # one day a step, from the day after the one shown
        self.assertEqual(got["played"]["values"], ["2022-06-16", "2022-06-17", "2022-06-18", "2022-06-19", "2022-06-20", "2022-06-21"])
        self.assertEqual(got["html"], [True, True, True])
        self.assertEqual(got["text"], '<span aria-hidden="true">▶</span> Día a día')  # stopped by the toggle
        self.assertEqual(got["writes"], 1)  # play writes no URL; stopping writes the day it stopped on


if __name__ == "__main__":
    unittest.main()
