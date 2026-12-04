"""«Cómo creció tu pueblo» in the browser: the year rules (web/js/ext/edificado/model.js) on a made-up file and on
Spain's edificado.json, and the extension (index.js) driven with the URL, the modes and the events of app/api.js
(tests/js_app.py). Run with node; skipped without it (DECISIONS A377, E686-E688, E710-E712)."""

import json
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import NODE, app_script, run as run_app

DOC = ROOT / "sites" / "es" / "data" / "edificado.json"

PRELUDE = """
import { readFileSync } from 'node:fs';
const world = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', data: [] } }, null);
const M = await import('./web/js/ext/edificado/model.js');
const out = (x) => console.log(JSON.stringify(x));
// a made-up file from 1900 to 1910 in units of 100 m²: cell 1 has 30 dated buildings, cell 2 has 5 (too few for the
// half year), cell 3 is under the coverage rule, cell 4 is land with nothing built, cell 0 is sea
const toy = { from: 1900, to: 1910, unit_m2: 100, no_data: [3], cells: [
    [1, 30, 10, 0, 0, 0, 0, 20, 0, 0, 0, 0, 10],   // 10 by 1900, 30 by 1905, 40 by 1910
    [2, 5, 0, 0, 4],                              // trailing zeros trimmed: 4 from 1902 on
  ], national: { res: [0.1, 0, 0.04, 0, 0, 0.2, 0, 0, 0, 0, 0.1], other: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
                 n: [3, 0, 2, 0, 0, 20, 0, 0, 0, 0, 10] } };
const T = M.pack(toy);
const OWNER = [-1, 0, 0, 0, 0];
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_values_by_year(self):
        got = run("out([1899, 1900, 1904, 1905, 1910, 1930].map((y) => M.valuesAt(T, y, OWNER)));")
        self.assertEqual(got[0], [None, 0, 0, None, 0])  # before the data: nothing yet
        self.assertEqual(got[1], [None, 0.1, 0, None, 0])  # ha: 10 units of 100 m²
        self.assertEqual(got[2], [None, 0.1, 0.04, None, 0])
        self.assertEqual(got[3], [None, 0.3, 0.04, None, 0])
        self.assertEqual(got[4], [None, 0.4, 0.04, None, 0])
        self.assertEqual(got[5], got[4])  # after the data: its last year

    def test_domain_is_fixed_over_every_year(self):
        self.assertEqual(run("out([M.domain(T), M.domain(T, 0.5)]);"), [[0.04, 0.4], [0.4, 0.4]])

    def test_half_year_needs_twenty_dated_buildings(self):
        got = run("out([M.halfYear(T, OWNER), M.halfYear(T, OWNER, 5), M.MIN_DATED]);")
        self.assertEqual(got[0], [None, 1905, None, None, None])  # 30 ≥ 40 / 2 first in 1905; cell 2 has 5 dated
        self.assertEqual(got[1], [None, 1905, 1902, None, None])
        self.assertEqual(got[2], 20)

    def test_top_added_by_year_and_by_decade(self):
        got = run("""out({ y1905: M.topAdded(T, 1905, 1, 8), y1906: M.topAdded(T, 1906, 1, 8), first: M.topAdded(T, 1900, 1, 8),
                            decade: M.topAdded(T, 1907, 10, 8), one: M.topAdded(T, 1907, 10, 1),
                            periods: [M.period(T, 1907, 10), M.period(T, 1905, 1)] });""")
        self.assertEqual(got["y1905"], [{"cell": 1, "ha": 0.2}])
        self.assertEqual(got["y1906"], [])
        self.assertEqual(got["first"], [{"cell": 1, "ha": 0.1}])  # the first year holds everything older
        self.assertEqual(got["decade"], [{"cell": 1, "ha": 0.3}, {"cell": 2, "ha": 0.04}])  # 1900-1909: not 1910's
        self.assertEqual(got["one"], [{"cell": 1, "ha": 0.3}])
        self.assertEqual(got["periods"], [[1900, 1909], [1905, 1905]])

    def test_national_share_and_the_one_figure_summary(self):
        got = run("""out({ nat: M.nationalAt(T, 1905), lines: [1900, 1901, 1905, 1910].map((y) => M.summary(T, y, 'es')),
                            label: [M.yearLabel(T, 1900), M.yearLabel(T, 1905)] });""")
        self.assertAlmostEqual(got["nat"]["ha"], 0.34)
        self.assertEqual(got["nat"]["n"], 25)
        self.assertAlmostEqual(got["nat"]["share"], 0.34 / 0.44)  # 77 %: approx.js says «casi el 80 %»
        self.assertEqual(got["lines"], ["De 1900 o antes es casi el 23 % de lo que hoy hay edificado.",
                                        "En 1901 ya estaba en pie casi el 23 % de lo que hoy hay edificado.",
                                        "En 1905 ya estaba en pie casi el 80 % de lo que hoy hay edificado.",
                                        "En 1910 está en pie todo lo que hoy hay edificado."])
        self.assertEqual(got["label"], ["1900 o antes", "1905"])

    def test_a_year_out_of_the_span_is_brought_into_it(self):
        got = run("out(['1850', '1905', '2999', 'x', null].map((v) => M.clampYear(v, T)));")
        self.assertEqual(got, [1900, 1905, 1910, None, None])

    def test_a_name_twice_in_a_list_carries_its_compass_point(self):
        got = run("""out(M.namesApart([{ name: 'Madrid', x: 0, y: 0 }, { name: 'Getafe', x: 5, y: 5 },
                                        { name: 'Madrid', x: 0, y: 10 }, { name: 'Madrid', x: 0, y: 5 }]));""")
        self.assertEqual(got, ["Madrid (norte)", "Getafe", "Madrid (sur)", "Madrid"])  # map y runs down

    def test_tooltips(self):
        got = run("out([M.hexTip(T, 1, 1905, 'Benidorm'), M.hexTip(T, 4, 1905, 'X'), M.halfTip(T, 1), M.hexTip(T, 2, 1900, 'Y')]);")
        self.assertEqual(got, ["Benidorm: 0,30 ha edificadas ya en 1905, el 75 % de lo que hay hoy", None,
                               "30 edificios con año; hoy 0,40 ha", None])

    def test_a_gipuzkoa_hex_says_how_much_of_it_counts(self):
        # E711: a partial hex keeps its dated part, and both tooltips say what share of its built ground that is
        got = run("const G = M.pack({ ...toy, partial: { 1: 0.62 } }); out([M.hexTip(G, 1, 1905, 'Irun'), M.halfTip(G, 1), M.hexTip(T, 1, 1905, 'Irun')]);")
        self.assertEqual(got[0], "Irun: 0,30 ha edificadas ya en 1905, el 75 % de lo que hay hoy · solo cuenta el 62 % de "
                                 "su suelo edificado, el que tiene año")
        self.assertTrue(got[1].endswith(" · solo cuenta el 62 % de su suelo edificado, el que tiene año"))
        self.assertNotIn("solo cuenta", got[2])


@unittest.skipUnless(NODE, "node is not installed")
@unittest.skipUnless(DOC.exists(), "sites/es/data/edificado.json not built")
class SpainTest(unittest.TestCase):
    def test_benidorm_grew_more_in_the_sixties_and_seventies_than_before(self):
        got = run("""
            const doc = JSON.parse(readFileSync('sites/es/data/edificado.json', 'utf8'));
            const P = M.pack(doc);
            // the land hex whose centre is nearest Benidorm's town hall (38.5386 N, 0.1310 W): the municipality is
            // too small to hold a hex centre of its own
            const { mapProjection } = await import('./web/js/geo.js');
            const proj = mapProjection(world.country.projection), R = world.grid.radius, cols = world.grid.cols;
            let best = -1, dist = Infinity;
            world.owner.forEach((o, i) => {
              if (o < 0) return;
              const col = i % cols, row = Math.floor(i / cols);
              const [lon, lat] = proj.inverse(Math.sqrt(3) * R * (col + 0.5 * (row & 1)), 1.5 * R * row);
              const d = (lon + 0.1310) ** 2 + (lat - 38.5386) ** 2;
              if (d < dist) { dist = d; best = i; }
            });
            const cells = [best].filter((i) => P.row.has(i));
            const ha = (i, y) => M.haAt(P, P.row.get(i), y);
            out(cells.map((i) => [ha(i, 1959), ha(i, 1979) - ha(i, 1959)]));
        """)
        self.assertTrue(got)
        before = sum(a for a, _ in got)
        sixties_seventies = sum(b for _, b in got)
        self.assertGreater(sixties_seventies, before)


APP = app_script("edificado", ["edificado"]) + """
const { makeGrid } = await import('./web/js/hex.js');
Object.assign(app.w, { grid: makeGrid(world.grid) });
Object.assign(app.w.raw, { county: world.county, counties: world.counties });
const shown = () => ({ hash: location.hash, mode: app.mode, year: dock?.querySelector('.tl-y').textContent ?? null,
                       lens: state.lens?.name ?? null, refreshed });
"""


def drive(body: str):
    return run_app(APP + body)


@unittest.skipUnless(NODE, "node is not installed")
@unittest.skipUnless(DOC.exists(), "sites/es/data/edificado.json not built")
class ExtensionTest(unittest.TestCase):
    def test_a_link_opens_the_dock_at_its_year(self):
        got = drive("""
            await go('#lens=built_by&edificado=1965');
            const linked = shown();
            const l = lensById.get('built_by');
            const sum = dock.querySelector('.tl-sum').textContent;
            out({ linked, sum, scale: l.scale, domain: l.domain, after: [...lensById.keys()].indexOf('built_by') > [...lensById.keys()].indexOf('homeownership') });
        """)
        self.assertEqual((got["linked"]["mode"], got["linked"]["year"], got["linked"]["lens"]), ("edificado", "1965", "Edificado en 1965"))
        self.assertEqual(got["linked"]["hash"], "#lens=built_by&edificado=1965")
        self.assertRegex(got["sum"], r"^En 1965 ya estaba en pie (casi |más |cerca )?(el|del) \d+ % de lo que hoy hay edificado\.$")
        self.assertEqual(got["scale"], "log")
        self.assertTrue(0 < got["domain"][0] < got["domain"][1])

    def test_a_year_outside_the_data_is_brought_into_it_and_the_url_rewritten(self):
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        for year, shows, kept in (("1700", "1900 o antes", doc["from"]), ("2999", str(doc["to"]), doc["to"])):
            with self.subTest(year):
                got = drive(f"await go('#lens=built_by&edificado={year}'); await settle(); out(shown());")
                self.assertEqual((got["mode"], got["year"]), ("edificado", shows))
                self.assertEqual(got["hash"], f"#lens=built_by&edificado={kept}")

    def test_the_phone_key_follows_a_slider_let_go(self):
        got = drive("""
            await go('#lens=built_by&edificado=2010');
            const cap = () => dock.querySelector('.pk-key').querySelector('.pk-cap').textContent;
            const before = cap(), slider = dock.querySelector('.tl-slider');
            for (const v of [1990, 1960, 1940]) { slider.value = String(v); slider.oninput(); }
            await new Promise((r) => setTimeout(r, 300));
            slider.onchange();
            await new Promise((r) => setTimeout(r, 300));
            await settle();
            out({ before, after: cap(), ...shown() });
        """)
        self.assertEqual(got["before"], "Hectáreas en pie de 2010 o antes")
        self.assertEqual((got["after"], got["year"], got["hash"]), ("Hectáreas en pie de 1940 o antes", "1940",
                                                                    "#lens=built_by&edificado=1940"))

    def test_the_half_view_hides_what_follows_the_year(self):
        got = drive("""
            await go('#lens=built_half');
            const half = { tools: dock.querySelector('.ed-year-tools').hidden, figures: dock.querySelector('.ed-year-figures').hidden,
                           title: dock.querySelector('.lens-panel-head h2').textContent };
            await setLens('built_by');
            await settle();
            out({ half, by: [dock.querySelector('.ed-year-tools').hidden, dock.querySelector('.ed-year-figures').hidden] });
        """)
        self.assertEqual(got["half"], {"tools": True, "figures": True,
                                       "title": "Año en que se llegó a la mitad de lo edificado hoy"})
        self.assertEqual(got["by"], [False, False])

    def test_the_lists_name_the_town_under_most_footprint_and_tell_twins_apart(self):
        got = drive("""
            await go('#lens=built_by&edificado=1965');
            const top = dock.querySelector('.ed-top').innerHTML;
            await paste('#lens=built_by&edificado=1900');
            await settle();
            out({ top, first: dock.querySelector('.ed-top').innerHTML, head: dock.querySelector('.ed-top-h').textContent,
                  src: lensById.get('built_by').also_sources });
        """)
        names = __import__("re").findall(r'<b class="dk-name">([^<]+)</b>', got["top"])
        self.assertEqual(len(names), 8)
        self.assertEqual(len(set(names)), 8, names)  # twins carry their compass point
        self.assertTrue(any(n.startswith("Madrid (") for n in names), names)
        self.assertNotIn("Arcos de la Frontera", names)  # its reservoir is not a building (E710)
        self.assertEqual(got["head"], "Dónde más queda de 1900 o antes")
        self.assertIn("quedan ", got["first"])
        self.assertNotIn(" más<", got["first"])
        self.assertEqual(got["src"], ["navarra_edificios", "bizkaia_edificios", "araba_edificios", "gipuzkoa_edificios"])

    def test_a_year_change_refreshes_the_lens_and_a_step_writes_the_url(self):
        got = drive("""
            await go('#lens=built_by&edificado=1965');
            const before = refreshed, v65 = lensById.get('built_by').values.slice();
            dock.querySelector('.tl-next').onclick();
            await new Promise((r) => setTimeout(r, 300));
            await settle();
            const after = shown(), v66 = lensById.get('built_by').values;
            const grew = v66.every((v, i) => v == null ? v65[i] == null : v >= v65[i]);
            out({ before, after, grew, top: dock.querySelector('.ed-top-h').textContent });
        """)
        self.assertGreater(got["after"]["refreshed"], got["before"])
        self.assertEqual((got["after"]["year"], got["after"]["hash"]), ("1966", "#lens=built_by&edificado=1966"))
        self.assertTrue(got["grew"])
        self.assertEqual(got["top"], "Dónde más se edificó en 1966")

    def test_play_runs_to_the_last_year_and_writes_it_once(self):
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        got = drive(f"""
            await go('#lens=built_by&edificado={doc["to"] - 3}');
            const before = stack.length;
            dock.querySelector('[data-play]').onclick();
            for (let i = 0; i < 40 && dock.querySelector('[data-play]').attrs['aria-pressed'] !== 'false'; i++) await new Promise((r) => setTimeout(r, 300));
            await settle();
            out({{ ...shown(), entries: stack.length, before, playing: dock.querySelector('[data-play]').attrs['aria-pressed'] }});
        """)
        self.assertEqual((got["year"], got["playing"]), (str(doc["to"]), "false"))
        self.assertEqual(got["hash"], f"#lens=built_by&edificado={doc['to']}")
        self.assertEqual(got["entries"], got["before"] + 1)

    def test_the_half_view_and_its_values(self):
        got = drive("""
            await go('#lens=built_half');
            const l = lensById.get('built_half');
            const vals = l.values.filter((v) => v != null);
            out({ mode: app.mode, n: vals.length, min: Math.min(...vals), max: Math.max(...vals), domain: l.domain,
                  first: l.format_value(1900), mid: l.format_value(1962.5), nul: l.null_label });
        """)
        self.assertEqual(got["mode"], "edificado")
        self.assertGreater(got["n"], 1000)
        self.assertGreaterEqual(got["min"], got["domain"][0])
        self.assertLessEqual(got["max"], got["domain"][1])
        self.assertEqual(got["first"], "1900 o antes")
        self.assertEqual(got["mid"], "1963")  # a legend tick between two years
        self.assertEqual(got["nul"], "Menos de 20 edificios con año")

    def test_nothing_built_is_light_grey_and_no_data_reads_no_data(self):
        got = drive("""
            await go('#lens=built_by&edificado=1900');
            const l = lensById.get('built_by');
            const zero = l.values.findIndex((v) => v === 0), nd = l.no_data[0];
            const { formatLensValue } = await import('./web/js/ui/lenses.js');
            out({ zero: formatLensValue(l, 0, zero), color: l.colorAt(zero), pos: l.colorAt(l.values.findIndex((v) => v > 0)),
                  nd: formatLensValue(l, l.values[nd], nd) });
        """)
        self.assertEqual(got["zero"], "nada en pie de 1900 o antes")
        self.assertEqual(got["color"], [189, 185, 174])
        self.assertIsNone(got.get("pos"))  # a hex with buildings takes the ramp
        self.assertEqual(got["nd"], "sin datos")


if __name__ == "__main__":
    unittest.main()
