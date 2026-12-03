"""The lens «Eclipses de Sol» in the browser (web/js/ext/eclipses): model.js on made-up columns and on Spain's
eclipses.json, and index.js driven by the stand-in app of tests/js_app.py. Run with node; skipped without it."""

import json
import re
import unittest

from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"
MADRID, CEUTA, PALMA = 9492, 19395, 10938  # cities.json cells (28079, 51001, 07040)
CUT_2028, SET_FIRST_2028 = 4669, 4500  # 2028: the ring cut by the sunset; the Sun down before the maximum


def run(body: str, lang: str = "es"):
    locale = "es-ES" if lang == "es" else "en-IE"
    return js_app.run(f"""
        import {{ readFileSync }} from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`sites/es/data/${{n}}.json`, 'utf8'));
        const world = read('world');
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: ['eclipses'] }} }}, null);
        const M = await import('./web/js/ext/eclipses/model.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const {{ mapProjection }} = await import('./web/js/geo.js');
        const doc = '{lang}' === 'es' ? read('eclipses') : overlay(read('eclipses'), read('eclipses.en'));
        const grid = makeGrid(world.grid), proj = mapProjection(world.country.projection);
        const ecl = (id) => doc.eclipses.find((e) => e.id === id);
        const k = (cell) => doc.cells.indexOf(cell);
        const lon = (cell) => proj.inverse(grid.cx(cell), grid.cy(cell))[0];
        const tip = (id, cell, near = false) => M.tipLines(ecl(id), M.decode(ecl(id)), k(cell), lon(cell), near, 10);
        const out = (x) => console.log(JSON.stringify(x));
    """ + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_phases(self):
        got = run("""
            const dec = { c1: [100], c2: [200], max: [250], c3: [300], c4: [400], set: [null] };
            const sunset = { c1: [100], c2: [null], max: [250], c3: [null], c4: [400], set: [320] };
            out([[50, 150, 250, 350, 450].map((s) => M.phaseAt(dec, 0, s)), [300, 330, 450].map((s) => M.phaseAt(sunset, 0, s))]);
        """)
        self.assertEqual(got, [["before", "partial", "central", "partial", "after"], ["partial", "set", "after"]])

    def test_steps_ten_seconds_in_the_central_window(self):
        got = run("""out(M.steps({ first_c1: 1000, last_c4: 1300, first_central: 1105, last_central: 1135, central_hexes: 3 }));""")
        self.assertEqual(got[0], 1020)  # the first whole minute after the first contact: some hex already sees it
        self.assertEqual(got[-1], 1260)  # the last one before the last contact
        self.assertEqual([s for s in got if s % 60], [1100, 1110, 1120, 1130])  # ten seconds from 1100 to 1140
        self.assertEqual([s for s in got if s < 1100 or s > 1140], list(range(1020, 1100, 60)) + list(range(1200, 1261, 60)))
        self.assertEqual(got, sorted(set(got)))

    def test_both_ends_of_the_shadow_show_the_eclipse(self):
        got = run("""out(doc.eclipses.map((e) => {
            const d = M.decode(e), list = M.steps(e.spain);
            return [M.phaseCounts(d, list[0]), M.phaseCounts(d, list.at(-1))].map((n) => n.partial + n.central + n.set);
        }));""")
        for first, last in got:
            self.assertGreater(first, 0)
            self.assertGreater(last, 0)

    def test_durations(self):
        got = run("""out([M.durationText(287), M.durationText(360), M.durationText(31), M.durationText(60)]);""")
        self.assertEqual(got, ["4 min 47 s", "6 min", "31 s", "1 min"])

    def test_countdown_and_the_default_eclipse(self):
        got = run("""
            const day = (y, m, d) => ({ y, m, d });
            out([M.countdown(day(2026, 12, 3), '2027-08-02'), M.countdown(day(2027, 8, 2), '2027-08-02'),
                 M.countdown(day(2026, 12, 3), '2026-08-12'),
                 M.defaultEclipse(doc.eclipses, day(2026, 12, 3)).id, M.defaultEclipse(doc.eclipses, day(2027, 8, 2)).id,
                 M.defaultEclipse(doc.eclipses, day(2028, 3, 1)).id, M.defaultEclipse(doc.eclipses, day(2026, 1, 1)).id,
                 M.lastPast(doc.eclipses, day(2026, 12, 3)).id]);
        """)
        self.assertEqual(got[:3], [{"when": "future", "days": 242}, {"when": "today", "days": 0},
                                   {"when": "past", "days": 113}])
        self.assertEqual(got[3:], ["2027-08-02", "2027-08-02", "2028-01-26", "2026-08-12", "2026-08-12"])

    def test_moments_on_the_peninsulas_clock(self):
        got = run("""
            const off = M.peninsulaOffset('2027-08-02');
            out([off, M.peninsulaOffset('2028-01-26'), M.parseMoment('10:47:30', off), M.formatMoment(31650, off),
                 M.formatMoment(31620, off, true), M.parseMoment('25:00', off), M.parseMoment('nada', off)]);
        """)
        self.assertEqual(got, [2, 1, 3 * 3600 + 47 * 60 + 30 + 5 * 3600, "10:47:30", "10:47", None, None])

    def test_decode_matches_the_build(self):
        got = run("""
            const d = M.decode(ecl('2027-08-02'));
            out({ ceuta: d.dur[k(%d)], longest: ecl('2027-08-02').spain.longest, top: Math.max(...d.dur) });
        """ % CEUTA)
        self.assertEqual(got["ceuta"], got["longest"]["s"])
        self.assertEqual(got["top"], got["longest"]["s"])

    def test_tooltips_in_spanish(self):
        got = run(f"""out([tip('2027-08-02', {CEUTA}), tip('2027-08-02', {MADRID}), tip('2028-01-26', {SET_FIRST_2028}),
                           tip('2028-01-26', {CUT_2028}), tip('2027-08-02', {MADRID}, true), tip('2026-08-12', {PALMA})]);""")
        ceuta, madrid, set_first, cut, near, palma = got
        self.assertRegex(ceuta[0], r"^Totalidad de 10:\d\d:\d\d a 10:\d\d:\d\d, 4 min 47 s · empieza 09:\d\d, acaba 12:\d\d · "
                                   r"CEST$")
        self.assertRegex(madrid[0], r"^A las 10:51 se tapa el 86 % del Sol · empieza 09:45, acaba 12:02 · CEST$")
        self.assertRegex(set_first[0], r"^Se pone el Sol a las 17:\d\d con el \d\d % tapado · empieza 16:\d\d, se pone "
                                       r"el Sol 17:\d\d · CET$")
        self.assertRegex(cut[0], r"^Anillo de 17:\d\d:\d\d a 17:\d\d:\d\d, cuando se pone el Sol: \d+ (min|s)")
        self.assertEqual(near[1], "El límite de la franja pasa a menos de 10 km")
        self.assertEqual(len(madrid), 1)
        self.assertRegex(palma[0], r"^Totalidad de 20:31:\d\d a 20:32:\d\d, 1 min 36 s · ")

    def test_the_central_phase_to_the_second(self):
        got = run(f"""const d = M.decode(ecl('2027-08-02')), i = k({CEUTA});
            out([tip('2027-08-02', {CEUTA})[0], M.formatMoment(d.c2[i], 2), M.formatMoment(d.c3[i], 2)]);""")
        line, c2, c3 = got
        self.assertTrue(line.startswith(f"Totalidad de {c2} a {c3}, "), line)

    def test_tooltips_in_english(self):
        got = run(f"""out([tip('2027-08-02', {CEUTA}), tip('2027-08-02', {MADRID}, true), tip('2028-01-26', {SET_FIRST_2028})]);""",
                  "en")
        ceuta, madrid, set_first = got
        self.assertRegex(ceuta[0], r"^Totality from 10:\d\d:\d\d to 10:\d\d:\d\d, 4 min 47 s · starts 09:\d\d, ends 12:\d\d · CEST$")
        self.assertEqual(madrid, ["At 10:51, 86% of the Sun is covered · starts 09:45, ends 12:02 · CEST",
                                  "The path's limit runs less than 10 km away"])
        self.assertRegex(set_first[0], r"^The Sun sets at 17:\d\d with \d\d% covered · starts 16:\d\d, sunset 17:\d\d · CET$")

    def test_band_edges(self):
        got = run("""
            const d = M.decode(ecl('2027-08-02'));
            const { edges, near } = M.bandEdges(grid, doc.cells, d.dur.map((v) => v > 0));
            const central = d.dur.filter((v) => v > 0).length;
            out({ edges: edges.length, near: near.size, central,
                  nearCentral: [...near].filter((j) => d.dur[j] > 0).length, ceutaNear: near.has(k(%d)) });
        """ % CEUTA)
        self.assertGreater(got["edges"], 20)
        self.assertGreater(got["near"], got["nearCentral"])  # hexes on both sides of the limit
        self.assertLess(got["nearCentral"], got["central"])

    def test_the_shadow_rasterises_each_hex_once(self):
        got = run("""
            const S = await import('./web/js/ext/eclipses/shadow.js');
            const px = 1.5, width = Math.ceil((grid.W * grid.cols + 40) * px);
            const r = S.rasterise(grid, doc.cells, -20, -20, px, width);
            const seen = new Set();
            let dup = 0, n = 0;
            for (let s = 0; s < r.start.length; s++) for (let j = 0; j < r.len[s]; j++) {
              const p = r.start[s] + j;
              if (seen.has(p)) dup++;
              seen.add(p);
              n++;
            }
            const area = 1.5 * Math.sqrt(3) * grid.R ** 2 * px * px; // a hex's area in px
            out({ dup, perHex: n / doc.cells.length / area, pixel: S.pixel('rgba(2, 4, 8, 0.5)').toString(16) });
        """)
        self.assertEqual(got["dup"], 0)
        self.assertAlmostEqual(got["perHex"], 1, delta=0.03)
        self.assertEqual(got["pixel"], "80080402")

    def test_ring_only_leaves_the_centre_of_a_central_hex_clear(self):
        got = run("""
            const S = await import('./web/js/ext/eclipses/shadow.js');
            let img = null;
            globalThis.document = { createElement: () => ({ getContext: () => ({
              createImageData: (w, h) => ({ width: w, data: new Uint8ClampedArray(w * h * 4) }),
              putImageData: (i) => (img = i) }) }) };
            const cells = doc.cells.slice(0, 50), sh = S.createShadow(grid, cells);
            const codes = new Uint8Array(cells.length).fill(2);
            const xs = cells.map((c) => grid.cx(c)), ys = cells.map((c) => grid.cy(c));
            const x0 = Math.min(...xs) - grid.R, y0 = Math.min(...ys) - grid.R;
            const at = (x, y) => new Uint32Array(img.data.buffer)[Math.floor((y - y0) * 1.5) * img.width + Math.floor((x - x0) * 1.5)];
            const look = () => {
              const x = grid.cx(cells[0]), y = grid.cy(cells[0]);
              return [at(x, y), at(x + 0.49 * grid.R, y)].map((v) => v.toString(16));
            };
            sh.paint(codes, 'total');
            const filled = look();
            sh.paint(codes, 'total', true);
            const ringOnly = look();
            sh.paint(codes, 'annular', true);
            out({ filled, ringOnly, annular: look(), total: S.pixel(S.COLORS.total).toString(16), ring: S.pixel(S.COLORS.ring).toString(16) });
        """)
        self.assertEqual(got["filled"], [got["total"], got["total"]])
        self.assertEqual(got["ringOnly"], ["0", got["total"]])  # the centre clear, the ring dark
        self.assertEqual(got["annular"], ["0", got["ring"]])


def install(link: str, then: str = "", lang: str = "es"):
    """Install the extension, open `link`, run `then`, and report the lens, the URL and the spies."""
    locale = "es-ES" if lang == "es" else "en-IE"
    script = js_app.app_script("eclipses", ["eclipses"]) + f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: ['eclipses'] }} }}, null);
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        app.w.grid = makeGrid(world.grid);
        document.body = node();
        const loads = [];
        app.loadData = async (n) => {{
          loads.push(n);
          return '{lang}' === 'es' ? read(n) : overlay(read(n), read(`${{n}}.en`));
        }};
        const spy = {{ refresh: 0, invalidate: 0, draw: 0, overlays: 0 }};
        app.refreshLens = () => spy.refresh++;
        app.invalidate = () => spy.invalidate++;
        app.requestDraw = () => spy.draw++;
        app.registerOverlay = () => (spy.overlays++, () => spy.overlays--);
        const settleAll = async () => {{ for (let i = 0; i < 12; i++) await tick(); await settle(); }};
        await go({json.dumps(link)});
        await settleAll();
        const report = (extra = {{}}) => ({{ hash: decodeURIComponent(location.hash), mode: app.mode, lens: app.state.lens?.id ?? null,
          heading: app.state.lens?.heading ?? null, format: app.state.lens?.format ?? null, loads, spy: {{ ...spy }},
          bodyOpen: document.body.classes.has('ecl-open'), ...extra }});
        const before = report();
        {then}
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "eclipses.json").exists(), "sites/es/data/eclipses.json is not built")
class ExtensionTest(unittest.TestCase):
    LINK = "#lens=eclipses&eclipse=2028-01-26&eclipse_ver=duracion&eclipse_hora=17:55:30"

    def test_a_link_restores_eclipse_view_and_moment(self):
        got = install(self.LINK, "out(before);")
        self.assertEqual(got["lens"], "eclipses")
        self.assertEqual(got["mode"], "eclipses")
        self.assertEqual(got["loads"], ["eclipses"])
        self.assertTrue(got["bodyOpen"])
        self.assertEqual(got["heading"], "Duración del anillo")
        self.assertIn("eclipse=2028-01-26", got["hash"])
        self.assertIn("eclipse_ver=duracion", got["hash"])
        self.assertIn("eclipse_hora=17:55:30", got["hash"])
        self.assertEqual(got["spy"]["overlays"], 1)

    def test_a_moment_only_repaints_the_shadow(self):
        got = install(self.LINK, """
            await paste('#lens=eclipses&eclipse=2028-01-26&eclipse_ver=duracion&eclipse_hora=17:58:00');
            await settleAll();
            out({ before, after: report() });
        """)
        before, after = got["before"]["spy"], got["after"]["spy"]
        self.assertIn("eclipse_hora=17:58:00", got["after"]["hash"])
        self.assertEqual(after["refresh"], before["refresh"])
        self.assertEqual(after["invalidate"], 0)
        self.assertGreater(after["draw"], before["draw"])

    def test_a_view_refreshes_the_lens_once(self):
        got = install(self.LINK, """
            await paste('#lens=eclipses&eclipse=2028-01-26&eclipse_ver=hora&eclipse_hora=17:55:30');
            await settleAll();
            out({ before, after: report() });
        """)
        self.assertEqual(got["after"]["spy"]["refresh"], got["before"]["spy"]["refresh"] + 1)
        self.assertEqual(got["after"]["format"], "clock")
        self.assertEqual(got["after"]["heading"], "Hora del máximo (reloj peninsular)")
        self.assertEqual(got["after"]["spy"]["invalidate"], 0)

    def test_the_time_of_the_maximum_on_the_peninsulas_clock(self):
        # Every hex on the peninsula's clock, so the Canaries (an hour behind on their own) colour by the shadow alone.
        got = install("#lens=eclipses&eclipse=2027-08-02&eclipse_ver=hora", f"""
            const l = app.state.lens, M = await import('./web/js/ext/eclipses/model.js');
            const doc = read('eclipses'), e = doc.eclipses.find((x) => x.id === '2027-08-02'), d = M.decode(e);
            const k = doc.cells.indexOf({MADRID});
            out({{ madrid: l.values[{MADRID}], expect: (d.vmax[k] + 2 * 3600) / 60,
                   domain: l.domain, bounded: l.bounded }});
        """)
        self.assertEqual(got["madrid"], got["expect"])
        self.assertTrue(got["bounded"])
        self.assertLess(got["domain"][1] - got["domain"][0], 60)  # the whole of Spain within the hour

    def test_a_failed_load_says_so_and_retries(self):
        script = js_app.app_script("eclipses", ["eclipses"]) + """
            const { makeGrid } = await import('./web/js/hex.js');
            app.w.grid = makeGrid(world.grid);
            document.body = node();
            app.loadData = async () => null;
            let fetched = 0;
            globalThis.fetch = async (path) => (fetched++, { ok: true, json: async () => read(path.slice(5, -5)) });
            await go('#lens=eclipses');
            for (let i = 0; i < 12; i++) await tick();
            await settle();
            const error = dock.querySelector('.ecl-body').innerHTML;
            const lens = app.lensById.get('eclipses');
            dock.querySelector('.ecl-retry').onclick();
            for (let i = 0; i < 12; i++) await tick();
            await settle();
            out({ error, fetched, picks: dock.querySelector('.ecl-picks').innerHTML.length, description: lens.description });
        """
        got = js_app.run(script)
        self.assertIn("No se han podido cargar los eclipses.", got["error"])
        self.assertIn("Reintentar", got["error"])
        self.assertEqual(got["fetched"], 1)
        self.assertGreater(got["picks"], 0)
        self.assertNotEqual(got["description"], "No se han podido cargar los eclipses.")

    def test_the_lens_alone_opens_on_the_next_eclipse(self):
        got = install("#lens=eclipses", "out(before);")
        self.assertEqual(got["mode"], "eclipses")
        m = re.search(r"eclipse=(\d{4}-\d\d-\d\d)", got["hash"])
        self.assertIsNotNone(m)
        self.assertEqual(got["heading"], "Sol tapado")
        self.assertIn("eclipse_ver=tapado", got["hash"])

    def test_closing_removes_the_shadow(self):
        got = install(self.LINK, "app.setMode(null); await settleAll(); out(report());")
        self.assertEqual(got["spy"]["overlays"], 0)
        self.assertFalse(got["bodyOpen"])
        self.assertNotIn("eclipse=", got["hash"])

    def test_english(self):
        got = install(self.LINK, "out(before);", "en")
        self.assertEqual(got["heading"], "Length of the ring")

    def test_nothing_without_the_data(self):
        script = js_app.app_script("eclipses", []) + """
            await go('#lens=eclipses');
            out({ installed: app.lensById.has('eclipses') });
        """
        self.assertEqual(js_app.run(script), {"installed": False})


if __name__ == "__main__":
    unittest.main()
