"""The warnings lens in the browser: the rules (web/js/ext/avisos/model.js) on a made-up file, and the extension
(web/js/ext/avisos/index.js) installed on Spain's data and opened from links: the panel, the year, phenomenon and
level in the URL, the tooltip in both languages, and a switch that only refreshes the lens. Run with node; skipped
without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

NODE = shutil.which("node")
AVISOS = ROOT / "sites/es/data/avisos.json"

# Three zones: two land zones (A with cells 1, 2; B with cell 3) and the coastal twin of A on cell 1.
DOC = {
    "years": [2023, 2024, 2025], "partial": {"2025": ["2025-01-01", "2025-06-30"]}, "default_year": 2024,
    "coastal_group": "costeros",
    "phenomena": [{"id": "lluvias", "name": "Lluvias", "codes": []}, {"id": "nieve", "name": "Nieve", "codes": []},
                  {"id": "costeros", "name": "Costeros", "codes": []}],
    "zones": [{"code": "774602", "name": "Litoral norte de Valencia", "coastal": False, "cells": [1, 2]},
              {"code": "774604", "name": "Litoral sur de Valencia", "coastal": False, "cells": [3]},
              {"code": "774602C", "name": "Costa - Litoral norte de Valencia", "coastal": True, "cells": [1]}],
    "unplaced": [],
    "counts": {
        "todos": {"2023": [[3, 0], [1, 0], [2, 0]], "2024": [[12, 1], [5, 0], [4, 1]], "2025": [[2, 2], [0, 0], [0, 0]]},
        "lluvias": {"2023": [[3, 0], [1, 0], [0, 0]], "2024": [[9, 1], [5, 0], [0, 0]], "2025": [[2, 2], [0, 0], [0, 0]]},
        "nieve": {"2023": [[0, 0], [0, 0], [0, 0]], "2024": [[0, 0], [0, 0], [0, 0]], "2025": [[0, 0], [0, 0], [0, 0]]},
        "costeros": {"2023": [[0, 0], [0, 0], [2, 0]], "2024": [[0, 0], [0, 0], [4, 1]], "2025": [[0, 0], [0, 0], [0, 0]]},
    },
    "spain": {g: {y: [7, 1] for y in ("2023", "2024", "2025")} for g in ("todos", "lluvias", "nieve", "costeros")},
    "top_days": {"todos": {"o": {"2024": [{"date": "2024-10-29", "zones_o": 2, "zones_r": 1, "zones": [0, 1]}]},
                           "r": {"2024": [{"date": "2024-10-29", "zones_o": 2, "zones_r": 1, "zones": [0]}]}},
                 "costeros": {"o": {"2024": [{"date": "2024-03-01", "zones_o": 1, "zones_r": 1, "zones": [2]}]}}},
}

MODEL = f"""
const M = await import('./web/js/ext/avisos/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {json.dumps(DOC)};
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", MODEL + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_values_paint_land_zones_and_the_coastal_group_its_shore(self):
        got = run("""out([M.values(doc, { year: 2024, group: 'todos', level: 'naranja' }, 5),
                         M.values(doc, { year: 2024, group: 'todos', level: 'rojo' }, 5),
                         M.values(doc, { year: 2024, group: 'costeros', level: 'naranja' }, 5)]);""")
        self.assertEqual(got, [[None, 12, 12, 5, None], [None, 1, 1, 0, None], [None, 4, None, None, None]])

    def test_links_parse_only_what_the_file_has(self):
        got = run("""out([['2024', '2019', '24', null].map((v) => M.parseYear(v, doc)),
                         ['lluvias', 'todos', 'granizo', ''].map((v) => M.parseGroup(v, doc)),
                         ['rojo', 'naranja', 'amarillo'].map(M.parseLevel)]);""")
        self.assertEqual(got, [[2024, None, None, None], ["lluvias", "todos", None, None], ["rojo", "naranja", None]])

    def test_hash_leaves_defaults_out(self):
        got = run("""out([M.hashOf(doc, { year: 2024, group: 'todos', level: 'naranja' }),
                         M.hashOf(doc, { year: 2023, group: 'lluvias', level: 'rojo' })]);""")
        self.assertEqual(got, [{"year": None, "group": None, "level": None},
                               {"year": "2023", "group": "lluvias", "level": "rojo"}])

    def test_tooltip_figures_summary_bars_and_top(self):
        got = run("""const s = { year: 2024, group: 'todos', level: 'naranja' };
          out([M.zoneFigures(doc, 0, 2024, 'todos'), M.zoneFigures(doc, 0, 2024, 'lluvias').by, M.summary(doc, s),
               M.summary(doc, { ...s, level: 'rojo' }).zones, M.bars(doc, s), M.topZones(doc, s).map((x) => x.k),
               M.shownGroups(doc), M.playOrder(doc.years, 2024), M.playOrder(doc.years, 2025)]);""")
        self.assertEqual(got[0], {"code": "774602", "name": "Litoral norte de Valencia", "o": 12, "r": 1,
                                  "by": [{"id": "lluvias", "name": "Lluvias", "o": 9}]})
        self.assertEqual(got[1], [])
        self.assertEqual(got[2], {"zones": 2, "of": 2, "zoneDays": 17, "red": 1, "spainAny": 7, "spainRed": 1})
        self.assertEqual(got[3], 1)
        self.assertEqual(got[4], [{"year": 2023, "partial": False, "v": 4}, {"year": 2024, "partial": False, "v": 17},
                                  {"year": 2025, "partial": True, "v": 2}])
        self.assertEqual(got[5], [0, 1])  # the coastal zone is not a land zone of «todos»
        self.assertEqual(got[6], ["todos", "lluvias", "costeros"])  # no snow: its chip is hidden
        self.assertEqual(got[7:], [[2025], [2023, 2024, 2025]])

    def test_top_days_follow_the_group_and_the_level(self):
        got = run("""const s = { year: 2024, group: 'todos', level: 'naranja' };
          out([M.topDays(doc, s).map((d) => d.zones), M.topDays(doc, { ...s, level: 'rojo' }).map((d) => d.zones),
               M.topDays(doc, { ...s, group: 'costeros' }).map((d) => d.date), M.topDays(doc, { ...s, group: 'nieve' }),
               M.topDays(doc, { ...s, year: 2023 })]);""")
        self.assertEqual(got, [[[0, 1]], [[0]], ["2024-03-01"], [], []])


@unittest.skipUnless(NODE and AVISOS.exists(), "node is not installed or avisos.json not built")
class PanelTest(unittest.TestCase):
    def open(self, link: str, then: str = "", lang: str = "es"):
        return run_panel(f"""
            const fileL = (n) => {{
              const base = file(n);
              if ({json.dumps(lang)} === 'es') return base;
              const o = JSON.parse(readFileSync(`sites/es/data/${{n}}.en.json`, 'utf8'));
              const lay = (a, b) => {{ for (const k in b) a[k] = b[k] && typeof b[k] === 'object' && !Array.isArray(b[k]) && a[k] ? lay(a[k], b[k]) : b[k]; return a; }};
              return lay(base, o);
            }};
            setCountry({{ country: {{ ...world.country, lang: {json.dumps(lang)}, locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')}, data: ['embalses', 'avisos'] }} }}, null);
            const app = spainApp({json.dumps(link)});
            const els = new Map(), loads = [], fits = [];
            const keep = (el) => Object.assign(el, {{ querySelector: (sel) => (els.has(sel) || els.set(sel, keep(fakeEl())), els.get(sel)) }});
            app.ui.dock = () => (app.dockEl = keep(fakeEl()));
            Object.assign(app, {{ requestDraw() {{}}, loadData: async (n) => (loads.push(n), fileL(n)), fitBounds: (...a) => fits.push(a),
                                  highlightBounds: (h) => (h?.cells?.size ? {{ x0: 0, y0: 0, x1: 1, y1: 1 }} : null) }});
            let hashUpdates = 0;
            app.hash.update = () => hashUpdates++;
            (await import('./web/js/ext/embalses/index.js')).install(app);
            (await import('./web/js/ext/avisos/index.js')).install(app);
            const lens = () => app.state.lens;
            for (let i = 0; i < 5; i++) await tick();
            {then}
            for (let i = 0; i < 5; i++) await tick();
            const order = [...app.lensById.keys()];
            const keys = Object.fromEntries(['avisos_anio', 'fenomeno', 'nivel'].map((k) => [k, app.keys.get(k).get()]));
            out({{ mode: app.mode, lens: lens()?.id ?? null, keys, loads, refreshed: app.refreshed,
                   painted: lens()?.values.filter((v) => v != null).length ?? null,
                   sum: els.get('[data-sum]')?.textContent ?? null, zones: els.get('[data-zones]')?.innerHTML ?? null,
                   after: order[order.indexOf('avisos') - 1], fits: fits.length, hashUpdates,
                   title: els.get('.lens-panel-head h2')?.textContent ?? null,
                   res: typeof res === 'undefined' ? null : res }});
        """, PRELUDE + SPAIN)

    def test_the_lens_opens_the_panel_on_the_default_year(self):
        doc = json.loads(AVISOS.read_text())
        got = self.open("#lens=avisos")
        self.assertEqual((got["mode"], got["lens"], got["loads"]), ("avisos", "avisos", ["avisos"]))
        self.assertEqual(got["keys"], {"avisos_anio": None, "fenomeno": None, "nivel": None})
        land = [z for z in doc["zones"] if not z["coastal"]]
        self.assertEqual(got["painted"], sum(len(z["cells"]) for z in land))
        self.assertIn(f"de {len(land)} zonas", got["sum"])

    def test_a_link_with_year_phenomenon_and_level(self):
        doc = json.loads(AVISOS.read_text())
        year = doc["years"][0]
        got = self.open(f"#lens=avisos&avisos_anio={year}&fenomeno=lluvias&nivel=rojo",
                        "var res = els.get('[data-bars]').innerHTML.match(/<li [^>]*>\\s*<span class=\"wk-name\">[^<]*/g);")
        # the bars are rows to read, not buttons; the year shown is marked for the eye and for a screen reader
        current = [r for r in got["res"] if 'aria-current="true"' in r]
        self.assertEqual(len(current), 1)
        self.assertIn(f'<span class="wk-name">{year}', current[0])
        self.assertTrue(all(r.startswith('<li class="wk-row wk-fixed') for r in got["res"]))
        self.assertEqual(got["keys"], {"avisos_anio": str(year) if year != doc["default_year"] else None,
                                       "fenomeno": "lluvias", "nivel": "rojo"})
        self.assertIn("en rojo", got["sum"])

    def test_the_panel_uses_only_classes_the_stylesheet_has(self):
        # week.js renamed the reservoirs' em-* classes to wk-* (A75) and this panel kept the old names: it lost its style.
        got = self.open("#lens=avisos", "var res = [app.dockEl.innerHTML, els.get('[data-bars]').innerHTML, els.get('[data-zones]').innerHTML];")
        css = (ROOT / "web/css/style.css").read_text()
        for html in got["res"]:
            for cls in {c for attr in re.findall(r'class="([^"$]*)"', html) for c in attr.split()}:
                with self.subTest(cls=cls):
                    self.assertRegex(css, rf"\.{re.escape(cls)}\b")

    def test_back_to_a_link_without_the_lens_or_its_keys_leaves_the_mode_alone(self):
        # Back and Forward set every key again, a missing one to null: that must not open the panel over the game.
        got = self.open("#juego=1", """
            for (const k of ['avisos_anio', 'fenomeno', 'nivel']) app.keys.get(k).set(null);
            for (let i = 0; i < 5; i++) await tick();
            var res = [app.mode, app.state.lens?.id ?? null];""")
        self.assertEqual(got["res"], [None, None])

    def test_a_key_without_the_lens_still_opens_the_panel(self):
        got = self.open("#fenomeno=lluvias")
        self.assertEqual((got["mode"], got["lens"], got["keys"]["fenomeno"]), ("avisos", "avisos", "lluvias"))

    def test_a_link_to_a_year_the_file_lacks_opens_the_default_year(self):
        doc = json.loads(AVISOS.read_text())
        got = self.open("#lens=avisos&avisos_anio=2017")
        self.assertEqual((got["mode"], got["lens"]), ("avisos", "avisos"))
        self.assertEqual(got["keys"]["avisos_anio"], None)  # the link now shows the default year
        self.assertIn(str(doc["default_year"]), got["title"])
        self.assertTrue(got["sum"])
        self.assertGreaterEqual(got["hashUpdates"], 1)

    def test_a_later_link_to_a_year_the_file_lacks_rewrites_the_link(self):
        got = self.open("#lens=avisos", """
            const before = hashUpdates;
            app.keys.get('avisos_anio').set('2017');
            var res = hashUpdates - before;""")
        self.assertEqual(got["res"], 1)
        self.assertEqual(got["keys"]["avisos_anio"], None)

    def test_switching_the_year_only_refreshes_the_lens(self):
        doc = json.loads(AVISOS.read_text())
        got = self.open("#lens=avisos", """
            const before = app.refreshed, values = lens().values;
            app.keys.get('fenomeno').set('tormentas');
            var res = [app.refreshed - before, lens().values !== values];""")
        self.assertEqual(got["res"], [1, True])
        self.assertEqual(got["keys"]["fenomeno"], "tormentas")

    def test_the_tooltip_names_the_zone_and_its_days(self):
        doc = json.loads(AVISOS.read_text())
        y = str(doc["default_year"])
        k = max(range(len(doc["zones"])), key=lambda i: (not doc["zones"][i]["coastal"], doc["counts"]["todos"][y][i][0]))
        z = doc["zones"][k]
        o, r = doc["counts"]["todos"][y][k]
        for lang, words in (("es", ("zona", "en naranja o rojo")), ("en", ("zone", "in orange or red"))):
            got = self.open("#lens=avisos", f"var res = lens().tip({z['cells'][0]});", lang=lang)
            self.assertIn(f"{z['name']} ({words[0]} {z['code']})", got["res"])
            self.assertIn(f"{y}: ", got["res"])
            self.assertIn(words[1], got["res"])

    def test_play_steps_the_years_and_stopping_writes_the_year(self):
        doc = json.loads(AVISOS.read_text())
        first = doc["years"][0]
        got = self.open(f"#lens=avisos&avisos_anio={first}", """
            const on = {};
            globalThis.addEventListener = (type, f) => (on[type] = f); globalThis.removeEventListener = (type) => delete on[type];
            const P = await import('./web/js/ext/playback.js');
            els.get('[data-play]').onclick(); await tick(); await tick();
            const before = hashUpdates;
            on.pointerdown({ target: { closest: (s) => (s === '[data-playback]' ? {} : null) } });
            els.get('.pb-speed').onclick({ target: { closest: (s) => (s === '[data-speed]' ? { dataset: { speed: '4' } } : null) } });
            const kept = { playing: els.get('[data-play]').attrs['aria-pressed'], text: els.get('[data-play]').innerHTML, speed: P.speed(),
                           writes: hashUpdates - before };
            on.keydown({ target: { closest: () => null } });
            var res = { kept, stopped: els.get('[data-play]').attrs['aria-pressed'], writes: hashUpdates - before,
                        year: app.keys.get('avisos_anio').get() };""")
        self.assertEqual(got["res"]["kept"], {"playing": "true", "text": '<span aria-hidden="true">❚❚</span> Pausa', "speed": 4,
                                              "writes": 0})
        self.assertEqual((got["res"]["stopped"], got["res"]["writes"]), ("false", 1))
        self.assertEqual(got["res"]["year"], str(doc["years"][1]))  # play starts with the year after the one shown

    def test_a_top_zone_click_flies_there(self):
        got = self.open("#lens=avisos", """
            const z = app.dockEl.querySelector('[data-zones]');
            const b = /data-zone="(\\d+)"/.exec(z.innerHTML);
            z.onclick({ target: { closest: () => ({ dataset: { zone: b[1] } }) } });""")
        self.assertEqual(got["fits"], 1)


if __name__ == "__main__":
    unittest.main()
