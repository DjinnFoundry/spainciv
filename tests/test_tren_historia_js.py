"""The railway network through time in the browser: the year rule and what derives from it (web/js/ext/railHistory/
model.js) on made-up sections and on Spain's tren_historia.json, and the extension (index.js) driven with the URL,
the modes and the events of app/api.js (tests/js_app.py). Run with node; skipped without it (DECISIONS E266, A91)."""

import json
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import NODE, app_script, run as run_app

DOC = ROOT / "sites" / "es" / "data" / "tren_historia.json"

PRELUDE = """
import { readFileSync } from 'node:fs';
const world = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: [] } }, null);
const M = await import('./web/js/ext/railHistory/model.js');
const out = (x) => console.log(JSON.stringify(x));
// a made-up file: sections [line, section, class, open, close, reopen, km×10, links, cells], stations [name, line, x,
// y, cell, class, open, close, reopen]; cell 0 is sea and cell 9 outside the data
const toy = { span: { from: 1848, to: 2023 }, classes: ['hsr', 'iberian', 'narrow'], lines: ['L'], outside: [9], sections: [
    [0, 'A', 1, 1860, 0, 0, 100, [1, 2, 2, 3], [1, 2, 3]],    // Iberian, open since 1860
    [0, 'B', 2, 1900, 1950, 0, 50, [2, 3, 3, 4], [2, 3, 4]],  // narrow, 1900–1949; shares 2–3 with A
    [0, 'C', 0, 1990, 0, 0, 200, [2, 3], [2, 3]],            // high speed on 2–3 from 1990
    [0, 'D', 2, 1880, 1960, 1990, 30, [7, 8], [7, 8]],       // closed 1960, reopened 1990
    [0, 'E', 1, 1900, 0, 0, 4, [], [5]],                     // inside one hex: no link, one cell
    [0, 'A', 1, 1860, 1924, 0, 20, [1, 2], [1, 2]],          // a part of A that closed in 1924
    [0, 'F', 2, 1900, 0, 0, 0, [], [6]],                     // a stub under 50 m
  ], stations: [
    ['s1', 0, 1, 0, 1, 1, 1860, 0, 0],
    ['s4', 0, 4, 0, 4, 2, 1900, 1950, 0],
    ['s7', 0, 7, 0, 7, 2, 1880, 1960, 1990],
    ['s1 AV', 0, 1, 0, 1, 0, 1990, 0, 0],                    // s1's spot, recorded again for high speed
  ] };
const T = M.pack(toy);
const OWNER = [-1, 0, 0, 0, 0, 0, 0, 0, 0, 0];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def open_in(o, c, r, y):
    """The rule, written again here as the test's oracle."""
    return o <= y and (c == 0 or c > y or (r != 0 and r <= y))


@unittest.skipUnless(NODE, "node is not installed")
class RuleTest(unittest.TestCase):
    def test_end_of_year_close_and_reopen(self):
        got = run("out([1859, 1860, 1949, 1950, 1959, 1960, 1989, 1990].map((y) => [M.sectionOpen(T, 1, y), M.sectionOpen(T, 3, y)]));")
        self.assertEqual(got, [[False, False], [False, False], [True, True], [False, True], [False, True], [False, False],
                               [False, False], [False, True]])
        self.assertEqual(run("out([M.openIn(1863, 0, 0, 1863), M.openIn(1863, 1985, 0, 1985), M.openIn(1863, 1985, 2000, 2000)]);"),
                         [True, False, True])

    def test_shared_links_take_the_highest_class(self):
        got = run("out([1920, 1995].map((y) => M.linksAt(T, y).sort((a, b) => a[0] - b[0] || a[1] - b[1])));")
        self.assertEqual(got[0], [[1, 2, 1, 0], [2, 3, 1, 0], [3, 4, 2, 1], [7, 8, 2, 3]])  # Iberian over narrow; A over its part
        self.assertEqual(got[1], [[1, 2, 1, 0], [2, 3, 0, 2], [7, 8, 2, 3]])  # high speed over Iberian

    def test_hex_categories_and_arrival(self):
        got = run("""
            const s = (y) => M.hexState(T, y, OWNER);
            const a = M.arrival(T, 10);
            const y70 = s(1970);
            out({ y1850: s(1850).values, y1900: s(1900).values, y1955: s(1955).values, y1970: { ...y70, lostSince: [...y70.lostSince] },
                  y1995: s(1995).values, arrival: a.values, gone: a.gone, first: a.first });
        """)
        S, K, L, O, N = 0, 1, 2, 3, None  # O: land in the data that never had the railway; N: sea or outside the data
        self.assertEqual(got["y1850"], [N, O, O, O, O, O, O, O, O, N])
        self.assertEqual(got["y1900"], [N, S, K, K, S, K, K, S, K, N])  # E and the stub F mark their one hex
        self.assertEqual(got["y1955"], [N, S, K, K, L, K, K, S, K, N])  # B and s4 closed in 1950: 4 lost the railway
        self.assertEqual(got["y1970"]["values"], [N, S, K, K, L, K, K, L, L, N])
        self.assertEqual(got["y1970"]["counts"], [1, 4, 3, 0])
        self.assertEqual(got["y1970"]["lostSince"], [[4, 1950], [7, 1960], [8, 1960]])
        self.assertEqual(got["y1995"], [N, S, K, K, L, K, K, S, K, N])  # D and s7 reopened in 1990
        self.assertEqual(got["arrival"], [N, 1860, N, N, 1900, N, N, 1880, N, N])
        self.assertEqual(got["gone"], [N, N, N, N, 1950, N, N, N, N, N])
        self.assertEqual(got["first"], [-1, 0, -1, -1, 1, -1, -1, 2, -1, -1])

    def test_stations_count_once_per_place(self):
        got = run("out([1860, 1995].map((y) => [M.stationsAt(T, y).length, M.stationCount(T, y)]));")
        self.assertEqual(got, [[1, 1], [3, 2]])  # s1 and s1 AV are one place

    def test_the_file_must_have_our_classes(self):
        got = run("try { M.pack({ ...toy, classes: ['iberian', 'hsr', 'narrow'] }); out('packed'); } catch (e) { out(e.message); }")
        self.assertIn("classes", got)

    def test_corrections_name_their_field(self):
        got = run("""out(['open', 'close', 'reopen'].map((field) => M.correctionText({ name: 'Sanabria-A Gudiña', field, from: 2015, to: 2021 })));""")
        self.assertEqual(got, ["Sanabria-A Gudiña: apertura en 2021, no en 2015", "Sanabria-A Gudiña: cierre en 2021, no en 2015",
                               "Sanabria-A Gudiña: reapertura en 2021, no en 2015"])

    def test_changes_and_steps(self):
        got = run("""
            out({ c1860: M.changesIn(T, 1860), c1900: M.changesIn(T, 1900), c1924: M.changesIn(T, 1924),
                  c1950: M.changesIn(T, 1950), c1990: M.changesIn(T, 1990), cells: M.sectionCells(T, 4),
                  next: [M.next(1848, 10, 1848, 2023), M.next(2019, 10, 1848, 2023), M.next(2020, 10, 1848, 2023), M.next(1900, 1, 1848, 2023)],
                  prev: [M.prev(1850, 10, 1848, 2023), M.prev(1855, 10, 1848, 2023), M.prev(1848, 1, 1848, 2023)],
                  parse: ['1900', '1847', '2024', 'x', '', null, '19000'].map((v) => M.parseYear(v, T)) });
        """)
        # A and its part that closed earlier open as one item; they close apart
        self.assertEqual(got["c1860"], {"opened": [{"ks": [0, 5], "km": 12}], "closed": []})
        self.assertEqual(got["c1924"], {"opened": [], "closed": [{"ks": [5], "km": 2}]})
        self.assertEqual(got["c1900"]["opened"], [{"ks": [1], "km": 5}, {"ks": [4], "km": 0.4}])  # the stub F is left out
        self.assertEqual(got["c1950"], {"opened": [], "closed": [{"ks": [1], "km": 5}]})
        self.assertEqual(got["c1990"], {"opened": [{"ks": [2], "km": 20}, {"ks": [3], "km": 3}], "closed": []})  # C opens, D reopens
        self.assertEqual(got["cells"], [5])
        self.assertEqual(got["next"], [1850, 2020, 2023, 1901])
        self.assertEqual(got["prev"], [1848, 1850, 1848])
        self.assertEqual(got["parse"], [1900, None, None, None, None, None, None])


@unittest.skipUnless(NODE, "node is not installed")
@unittest.skipUnless(DOC.exists(), "sites/es/data/tren_historia.json not built")
class SpainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(DOC.read_text(encoding="utf-8"))
        cls.got = run("""
            const doc = JSON.parse(readFileSync('sites/es/data/tren_historia.json', 'utf8'));
            const P = M.pack(doc), s = M.kmSeries(P);
            const at = (y) => ({ km: s.total[y - P.from], byClass: s.km.map((a) => a[y - P.from]), records: M.stationsAt(P, y).length,
                                 stations: M.stationCount(P, y), links: M.linksAt(P, y).map(([a, b]) => [a, b]),
                                 counts: M.hexState(P, y, world.owner).counts });
            const y1848 = at(1848), opened1848 = M.changesIn(P, 1848).opened;
            const ceuta = world.owner.findIndex((o) => o >= 0 && world.states[o].fips === '51');
            out({ total: Array.from(s.total), y1848, y1866: at(1866), y1900: at(1900), y1985: at(1985), y2023: at(2023),
                  opened1848: opened1848.map((it) => [M.sectionShort(P, it.ks[0]), it.ks.length, it.km]),
                  tip: M.linkTip(P, opened1848[0].ks[0]),
                  noCells: doc.sections.map((_, k) => k).filter((k) => !M.sectionCells(P, k).length),
                  ceuta: [P.outside.has(ceuta), M.hexState(P, 1950, world.owner).values[ceuta]],
                  arrival: M.arrival(P, world.owner.length).values.filter((v) => v != null).length });
        """)

    def test_km_series_is_the_python_sum(self):
        for y in range(1848, 2024):
            want = sum(s[6] for s in self.doc["sections"] if open_in(s[3], s[4], s[5], y)) / 10
            self.assertAlmostEqual(self.got["total"][y - 1848], want, places=6, msg=y)

    def test_1848_is_barcelona_mataro(self):
        y = self.got["y1848"]
        self.assertEqual(y["stations"], 10)
        self.assertAlmostEqual(y["km"], 28.3, places=6)
        # the data's three rows (parts that closed in 1924, 1989 and never) are one line in the list
        self.assertEqual(self.got["opened1848"], [["Barcelona-Mataró", 3, 28.3]])
        self.assertEqual(self.got["tip"], "Línea Barcelona-Mataró · ancho ibérico · abierto en 1848")
        barcelona = {c for s in self.doc["sections"] if s[3] == 1848 for c in s[7]}
        self.assertTrue(y["links"])
        self.assertTrue(all(a in barcelona and b in barcelona for a, b in y["links"]))

    def test_spot_years(self):
        # ground km (about 2 % over the dataset's planar figures, DECISIONS E268) and stations open
        g = self.got
        self.assertAlmostEqual(g["y1866"]["km"], 5205, delta=5)
        self.assertEqual((round(g["y1900"]["km"]), g["y1900"]["stations"]), (13384, 2410))
        self.assertAlmostEqual(g["y1985"]["km"], 14158, delta=5)
        self.assertEqual((round(g["y2023"]["km"]), round(g["y2023"]["byClass"][0]), g["y2023"]["stations"]), (15902, 3242, 2435))
        # one record per gauge: Toledo and Toledo TAV, Ourense on two gauges… are one station each (DECISIONS E267)
        self.assertEqual((g["y1900"]["records"], g["y2023"]["records"]), (2424, 2476))
        self.assertEqual(g["y1848"]["byClass"][0], 0)
        self.assertGreater(g["y2023"]["counts"][2], g["y1900"]["counts"][2])  # more hexes lost the railway since

    def test_every_section_has_cells_to_fly_to(self):
        self.assertEqual(self.got["noCells"], [])

    def test_ceuta_is_outside_the_data_not_without_rail(self):
        # the Ceuta-Tetuán railway ran from a station in Ceuta in 1918-1958; the data does not cover Ceuta (E267)
        self.assertEqual(self.got["ceuta"], [True, None])


APP = app_script("railHistory", ["tren_historia"]) + """
app.registerStaticLayer = () => {};
const shown = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, year: dock?.querySelector('.tl-y').textContent ?? null,
                       lens: state.lens?.name ?? null });
"""


def drive(body: str):
    return run_app(APP + body)


@unittest.skipUnless(NODE, "node is not installed")
@unittest.skipUnless(DOC.exists(), "sites/es/data/tren_historia.json not built")
class ExtensionTest(unittest.TestCase):
    def test_a_link_opens_the_year_and_back_returns_to_the_last_year(self):
        got = drive("""
            await go('');
            setLens('rail_year');
            await settle();
            const opened = shown();
            await paste('#lens=rail_year&tren=1900');
            const linked = shown();
            const list = dock.querySelector('.rh-open').innerHTML;
            await back();
            out({ opened, linked, backed: shown(), list });
        """)
        self.assertEqual(got["opened"], {"hash": "#lens=rail_year", "entries": 2, "mode": "tren", "year": "2023",
                                         "lens": "La red de tren en 2023"})
        self.assertEqual((got["linked"]["year"], got["linked"]["lens"], got["linked"]["mode"]),
                         ("1900", "La red de tren en 1900", "tren"))
        self.assertEqual((got["backed"]["year"], got["backed"]["hash"]), ("2023", "#lens=rail_year"))

    def test_the_year_lens_is_a_categorical_lens_the_map_can_paint(self):
        # world.js applyLens reads ramp and domain of every lens, categories included (lenses.json's shape)
        got = drive("""
            await go('#lens=rail_year&tren=1985');
            const l = lensById.get('rail_year');
            const { isCategorical, categoryColor } = await import('./web/js/ui/lenses.js');
            out({ cat: isCategorical(l), ramp: l.ramp, domain: l.domain, scale: l.scale, colors: l.categories.map((_, k) => categoryColor(l, k)),
                  values: [...new Set(l.values.filter((v) => v != null))].sort() });
        """)
        self.assertTrue(got["cat"])
        self.assertEqual(got["ramp"], got["colors"])
        self.assertEqual((got["domain"], got["scale"]), ([0, 3], "linear"))
        self.assertEqual(got["values"], [0, 1, 2, 3])

    def test_a_link_outside_the_data_is_the_last_year(self):
        got = drive("await go('#lens=rail_year&tren=1700'); out(shown());")
        self.assertEqual((got["mode"], got["year"]), ("tren", "2023"))

    def test_steps_write_the_url_and_play_does_not(self):
        got = drive("""
            await go('#lens=rail_year&tren=1848');
            const first = shown();
            const opens = dock.querySelector('.rh-open').innerHTML;
            dock.querySelector('.tl-next').onclick();
            await settle();
            const stepped = shown();
            await paste('#lens=rail_year&tren=2020');
            const before = stack.length;
            dock.querySelector('[data-play]').onclick();
            await new Promise((r) => setTimeout(r, 800));
            await settle();
            const during = { ...shown(), playing: dock.querySelector('[data-play]').attrs['aria-pressed'] };
            for (let i = 0; i < 40 && dock.querySelector('[data-play]').attrs['aria-pressed'] === 'true'; i++) await new Promise((r) => setTimeout(r, 400));
            await settle();
            out({ first, opens, stepped, during, played: shown(), before, playing: dock.querySelector('[data-play]').attrs['aria-pressed'] });
        """)
        self.assertEqual(got["first"]["year"], "1848")
        self.assertIn("Barcelona-Mataró", got["opens"])
        self.assertEqual((got["stepped"]["year"], got["stepped"]["hash"]), ("1849", "#lens=rail_year&tren=1849"))
        self.assertEqual((got["played"]["year"], got["playing"]), ("2023", "false"))
        # play adds no entry while it runs; stopping at the end writes the year once, as a pause does (ext/timeline)
        self.assertEqual(got["during"]["playing"], "true")
        self.assertNotEqual(got["during"]["year"], "2020")
        self.assertEqual((got["during"]["entries"], got["during"]["hash"]), (got["before"], "#lens=rail_year&tren=2020"))
        self.assertEqual(got["played"]["entries"], got["before"] + 1)
        self.assertEqual(got["played"]["hash"], "#lens=rail_year&tren=2023")

    def test_play_has_the_shared_speeds_and_four_times_is_a_quarter_of_the_wait(self):
        got = drive("""
            (await import('./web/js/ext/playback.js')).setSpeed(4);
            await go('#lens=rail_year&tren=1900');
            const html = dock.innerHTML, real = setTimeout, waits = [];
            globalThis.setTimeout = (f, ms = 0, ...a) => (ms > 0 && waits.push(ms), real(f, ms, ...a));
            dock.querySelector('[data-play]').onclick();
            for (let k = 0; k < 2500 && shown().year === '1900'; k++) await new Promise((r) => real(r, 2));
            globalThis.setTimeout = real;
            const year = shown().year;
            dock.querySelector('[data-play]').onclick();
            out({ speeds: ['1', '2', '4'].map((n) => html.includes(`data-speed="${n}"`)), waits: [...new Set(waits)], year });
        """)
        self.assertEqual(got["speeds"], [True, True, True])
        self.assertIn(87.5, got["waits"])  # a year a step: 350 ms at ×1
        self.assertEqual(got["year"], "1901")

    def test_closing_resets_the_year(self):
        got = drive("""
            await go('#lens=rail_year&tren=1900');
            dock.on[0]({ target: { closest: (s) => (s === '[data-close]' ? {} : null) } });
            await settle();
            const closed = shown();
            out({ closed, name: lensById.get('rail_year').name });
        """)
        self.assertEqual((got["closed"]["mode"], got["closed"]["hash"]), (None, ""))
        self.assertEqual(got["name"], "La red de tren en 2023")

    def test_outside_the_data_reads_no_data_and_land_without_rail_its_category(self):
        got = drive("""
            await go('#lens=rail_year&tren=1950');
            const { formatLensValue } = await import('./web/js/ui/lenses.js');
            const ceuta = world.owner.findIndex((o) => o >= 0 && world.states[o].fips === '51');
            const l = lensById.get('rail_year'), a = lensById.get('rail_arrival');
            const never = l.values.findIndex((v) => v === 3);
            out({ year: formatLensValue(l, l.values[ceuta], ceuta), arrival: formatLensValue(a, a.values[ceuta], ceuta),
                  never: formatLensValue(l, l.values[never], never), keyNames: l.categories.map((c) => c.name) });
        """)
        self.assertEqual((got["year"], got["arrival"]), ("sin datos", "sin datos"))
        self.assertEqual(got["never"], "Nunca tuvo tren")
        self.assertEqual(got["keyNames"], ["Con estación", "Solo vía", "Perdió el tren", "Nunca tuvo tren"])

    def test_the_panel_notes_and_the_empty_year_hint(self):
        got = drive("""
            await go('#lens=rail_year');
            const notes = dock.innerHTML.match(/<li>[^<]*|Estaciones fuera del mapa[^<]*/g), empty = dock.querySelector('.rh-hint').hidden;
            await paste('#lens=rail_year&tren=1985');
            out({ notes, empty, busy: dock.querySelector('.rh-hint').hidden, sum: dock.querySelector('.tl-sum').textContent });
        """)
        self.assertIn("<li>Sanabria-A Gudiña: apertura en 2021, no en 2015 (", got["notes"])
        left = next(n for n in got["notes"] if n.startswith("Estaciones"))
        self.assertIn("con el cierre antes de la apertura, 1.", left)  # no plural to agree with the number
        self.assertIn("Tramos de menos de 50 m, que se dibujan pero no salen en las listas: 16.", left)
        self.assertEqual((got["empty"], got["busy"]), (False, True))  # 2023 has no change; 1985 has 20 closures
        self.assertIn("2645 estaciones y apeaderos", got["sum"].replace(".", ""))

    def test_a_year_link_is_checked_when_the_file_is_in(self):
        # One page per link: the extension installs once per page, as in the browser.
        late, ok = (drive(f"await go('#lens=rail_year&tren={y}'); out(shown());") for y in (2030, 1936))
        self.assertEqual((late["year"], ok["year"]), ("2023", "1936"))

    def test_the_arrival_view(self):
        got = drive("""
            await go('#lens=rail_arrival');
            const l = lensById.get('rail_arrival');
            const c = l.values.findIndex((v) => v === 1848);
            out({ mode: app.mode, n: l.values.filter((v) => v != null).length, tip: l.tip(c), domain: l.domain,
                  title: dock.querySelector('.lens-panel-head h2').textContent, note: dock.querySelector('.rh-arrival-note').hidden });
        """)
        self.assertEqual(got["mode"], "tren")
        self.assertEqual((got["title"], got["note"]), ("Llegada del tren", False))
        self.assertEqual(got["domain"], [1848, 2023])
        self.assertGreater(got["n"], 1500)
        self.assertTrue(got["tip"][0].startswith("Primera estación: "), got["tip"])
        self.assertIn("1848", got["tip"][0])


if __name__ == "__main__":
    unittest.main()
