"""INE's population projections in the browser: the rules of web/js/ext/proyecciones/model.js on a small document and
on Spain's proyecciones.json, and the extension (web/js/ext/proyecciones/index.js) on the stand-in app of
tests/js_app.py. Run with node; skipped without it."""

import unittest

from tests.js_app import NODE, app_script, run

MODEL = """
import { readFileSync } from 'node:fs';
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
const M = await import('./web/js/ext/proyecciones/model.js');
const spain = JSON.parse(readFileSync('sites/es/data/proyecciones.json', 'utf8'));
const world = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
const names = world.states.map((s) => s.name);
// Three provinces, two years: A grows 10 %, B shrinks 5 %, C stays.
const small = { years: [2026, 2041],
  provinces: [{ total: [100, 110], spain_born: [80, 82], abroad: [20, 28], old65: [0.2, 0.25] },
              { total: [200, 190], spain_born: [190, 178], abroad: [10, 12], old65: [0.3, 0.4] },
              { total: [50, 50], spain_born: [45, 44], abroad: [5, 6], old65: [0.1, 0.12] }],
  nation: { total: [350, 350], spain_born: [315, 304], abroad: [35, 46], old65: [0.24, 0.3] } };
const out = (x) => console.log(JSON.stringify(x));
"""


def model(body: str):
    return run(MODEL + body)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_a_year_from_the_url(self):
        got = model("out([2035, '2035', 2020, '2050', 'x', '', null, undefined, '2035.5', ' 2035', '-2030']"
                    ".map((v) => M.parseHorizon(v, spain.years)));")
        self.assertEqual(got, [2035, 2035, 2026, 2041, None, None, None, None, None, None, None])

    def test_hex_values_follow_the_owner(self):
        got = model("""out({ change: M.hexValues([-1, 0, 1, 2, 1, -2], small.provinces, 1, 'change'),
                             old: M.hexValues([0, 2, -1], small.provinces, 1, 'old65') });""")
        self.assertEqual([None if v is None else round(v, 6) for v in got["change"]], [None, 0.1, -0.05, 0, -0.05, None])
        self.assertEqual(got["old"], [0.25, 0.12, None])

    def test_no_change_anywhere_in_the_first_year(self):
        got = model("out(M.hexValues(world.owner, spain.provinces, 0, 'change').filter((v) => v != null && v !== 0).length);")
        self.assertEqual(got, 0)

    def test_spain_is_the_sum_of_its_provinces(self):
        # Rounded to whole people, each province can be half a person off: at most one person each.
        got = model("""out({ n: spain.provinces.length, off: Math.max(...['total', 'spain_born', 'abroad'].flatMap((k) =>
            spain.years.map((_, i) => Math.abs(spain.provinces.reduce((a, p) => a + p[k][i], 0) - spain.nation[k][i])))) });""")
        self.assertEqual(got["n"], 52)
        self.assertLessEqual(got["off"], got["n"])

    def test_fixed_domains(self):
        got = model("""out({ small: [M.fixedDomain(small, 'change'), M.fixedDomain(small, 'old65')],
            spain: [M.fixedDomain(spain, 'change'), M.fixedDomain(spain, 'old65')],
            maxChange: Math.max(...spain.provinces.flatMap((p) => spain.years.map((_, i) => Math.abs(M.change(p, i))))),
            old: [Math.min(...spain.provinces.flatMap((p) => p.old65)), Math.max(...spain.provinces.flatMap((p) => p.old65))] });""")
        self.assertEqual(got["small"], [[-0.1, 0.1], [0.1, 0.4]])
        lo, hi = got["spain"][0]
        self.assertEqual(lo, -hi)  # symmetric: no change sits in the middle of the ramp
        self.assertTrue(hi - 0.005 < got["maxChange"] <= hi)
        a, b = got["spain"][1]
        self.assertTrue(a <= got["old"][0] < a + 0.005 and b - 0.005 < got["old"][1] <= b)

    def test_ranking(self):
        got = model("""
            const tie = { ...small, provinces: [...small.provinces, { ...small.provinces[0] }] };
            out({ small: M.ranking(small, 1, 2, ['A', 'B', 'C']), tie: M.ranking(tie, 1, 2, ['Z', 'B', 'C', 'A']),
                  spain: (({ grow, shrink, shrinking }) => ({ grow: grow.map((k) => names[k]), shrink: shrink.map((k) => names[k]), shrinking }))(M.ranking(spain, spain.years.length - 1, 5, names)) });
        """)
        self.assertEqual(got["small"], {"grow": [0, 2], "shrink": [1, 2], "shrinking": 1})
        self.assertEqual(got["tie"]["grow"], [3, 0])  # A before Z at the same change
        self.assertEqual(got["spain"]["grow"][:2], ["Guadalajara", "Alicante/Alacant"])
        self.assertEqual(got["spain"]["shrink"][:3], ["Zamora", "Jaén", "Palencia"])
        self.assertEqual(got["spain"]["shrinking"], 15)

    def test_tooltip_lines(self):
        got = model("out([M.tipLine(small, 1, 1, 'change', 'B'), M.tipLine(small, 1, 0, 'change', 'B'), "
                    "M.tipLine(small, 0, 1, 'old65', 'A'), M.tipLine(small, 'nation', 1, 'change', 'España')]);")
        self.assertEqual(got, [
            "B: 200 en 2026 → 190 en 2041 (−5,0\u00a0%); nacidos en España −12, en el extranjero +2 · proyección del INE",
            "B: 200 en 2026 · proyección del INE",
            "A: 20,0\u00a0% de 65 años o más en 2026 → 25,0\u00a0% en 2041 · proyección del INE",
            "España: 350 en 2026 → 350 en 2041 (+0,0\u00a0%); nacidos en España −11, en el extranjero +11 · proyección del INE",
        ])


# The extension on the stand-in app, with what the dock and the lenses show.
APP = app_script("proyecciones", ["proyecciones"]) + """
const shown = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, lens: state.lens?.id ?? null,
                       name: state.lens?.name ?? null, year: dock?.querySelector('.pj-y').textContent ?? null });
const values = (id) => lensById.get(id).values;
"""


def drive(body: str):
    return run(APP + body)


@unittest.skipUnless(NODE, "node is not installed")
class ExtensionTest(unittest.TestCase):
    def test_a_link_opens_the_year(self):
        got = drive("""
            await go('#lens=proyeccion_poblacion&horizonte=2035');
            const zamora = world.states.findIndex((s) => s.name === 'Zamora'), c = world.owner.indexOf(zamora);
            const l = lensById.get('proyeccion_poblacion');
            out({ shown: shown(), value: values('proyeccion_poblacion')[c], tip: l.names[l.labels[c][0]], refreshed });
        """)
        self.assertEqual(got["shown"], {"hash": "#lens=proyeccion_poblacion&horizonte=2035", "entries": 1,
                                        "mode": "proyecciones", "lens": "proyeccion_poblacion",
                                        "name": "Población proyectada, 2035", "year": "2035"})
        self.assertLess(got["value"], 0)
        self.assertTrue(got["tip"].startswith("Zamora: 165.448 en 2026 → "))
        self.assertTrue(got["tip"].endswith(" · proyección del INE"))
        self.assertGreater(got["refreshed"], 0)

    def test_the_older_lens_and_clamped_years(self):
        got = drive("""
            await go('#lens=proyeccion_mayores&horizonte=2099');
            const a = shown();
            await paste('#lens=proyeccion_mayores&horizonte=1990');
            const b = shown();
            await paste('#lens=proyeccion_mayores&horizonte=abc');
            out({ a, b, c: shown() });
        """)
        self.assertEqual((got["a"]["lens"], got["a"]["year"], got["a"]["name"]),
                         ("proyeccion_mayores", "2041", "Mayores de 65 proyectados, 2041"))
        self.assertEqual(got["b"]["year"], "2026")
        self.assertEqual(got["c"]["year"], "2041")  # not a year: the last provincial year

    def test_back_to_the_picker_entry_shows_the_last_year_again(self):
        # Opened from the picker (no horizonte), a step back writes horizonte; Back returns to 2041, and a later write
        # of the hash adds no year and no history entry, so Forward still has the step.
        got = drive("""
            await go('');
            setLens('proyeccion_poblacion');
            await settle();
            const opened = shown();
            dock.querySelector('.tl-prev').onclick();
            await settle();
            const stepped = shown();
            await back();
            const backed = shown();
            url.flush();
            out({ opened, stepped, backed, after: shown(), forward: stack[at + 1] });
        """)
        self.assertEqual(got["opened"], {"hash": "#lens=proyeccion_poblacion", "entries": 2, "mode": "proyecciones",
                                         "lens": "proyeccion_poblacion", "name": "Población proyectada, 2041", "year": "2041"})
        self.assertEqual((got["stepped"]["hash"], got["stepped"]["year"], got["stepped"]["entries"]),
                         ("#lens=proyeccion_poblacion&horizonte=2040", "2040", 3))
        self.assertEqual(got["backed"], got["opened"] | {"entries": 3})
        self.assertEqual(got["after"], got["backed"])
        self.assertEqual(got["forward"], "#lens=proyeccion_poblacion&horizonte=2040")

    def test_the_slider_and_its_page_keys(self):
        got = drive("""
            await go('#lens=proyeccion_poblacion&horizonte=2030');
            const s = dock.querySelector('.tl-slider');
            const key = (k) => s.onkeydown({ key: k, preventDefault() {} });
            key('PageUp'); await settle(); const up = shown();
            key('PageDown'); key('PageDown'); await settle(); const down = shown();
            s.value = '2033'; s.oninput(); await settle(); const dragged = shown();
            s.onchange(); await settle();
            out({ up, down, dragged, changed: shown() });
        """)
        self.assertEqual((got["up"]["year"], got["up"]["hash"]), ("2035", "#lens=proyeccion_poblacion&horizonte=2035"))
        self.assertEqual(got["down"]["year"], "2026")  # 2025 is clamped
        self.assertEqual((got["dragged"]["year"], got["dragged"]["hash"]), ("2033", "#lens=proyeccion_poblacion&horizonte=2026"))
        self.assertEqual(got["changed"]["hash"], "#lens=proyeccion_poblacion&horizonte=2033")

    def test_either_lens_opens_and_closes_the_panel(self):
        got = drive("""
            await go('');
            setLens('proyeccion_mayores'); await settle();
            const older = shown();
            setLens('proyeccion_poblacion'); await settle();
            const pop = shown();
            setLens('density'); await settle();
            const other = shown();
            setLens('proyeccion_poblacion'); await settle();
            dock.on[0]({ target: { closest: (s) => (s === '[data-close]' ? {} : null) } });
            await settle();
            out({ older, pop, other, closed: shown() });
        """)
        self.assertEqual((got["older"]["mode"], got["older"]["lens"]), ("proyecciones", "proyeccion_mayores"))
        self.assertEqual((got["pop"]["mode"], got["pop"]["lens"]), ("proyecciones", "proyeccion_poblacion"))
        self.assertEqual((got["other"]["mode"], got["other"]["lens"]), (None, "density"))
        self.assertEqual((got["closed"]["mode"], got["closed"]["lens"]), (None, None))

    def test_the_lenses_sit_after_foreign_born_with_fixed_domains(self):
        got = drive("""
            const order = [];
            app.addLens = (lens, { after }) => { lensById.set(lens.id, lens); order.push([lens.id, after]); };
            await go('#lens=proyeccion_poblacion&horizonte=2030');
            const a = lensById.get('proyeccion_poblacion').domain;
            await paste('#lens=proyeccion_poblacion&horizonte=2041');
            const pop = lensById.get('proyeccion_poblacion'), old = lensById.get('proyeccion_mayores');
            out({ order, a, b: pop.domain, old: old.domain, ramp: old.ramp, ageRamp: lensById.get('age').ramp, format: [pop.format, pop.decimals] });
        """)
        self.assertEqual(got["order"], [["proyeccion_poblacion", "foreign_born"], ["proyeccion_mayores", "proyeccion_poblacion"]])
        self.assertEqual(got["a"], got["b"])
        self.assertEqual(got["ramp"], got["ageRamp"])
        self.assertEqual(got["format"], ["pct", 1])

    def test_nothing_without_the_data_file(self):
        got = run(app_script("proyecciones", ["personajes"]) + """
            await go('#lens=proyeccion_poblacion&horizonte=2035');
            out({ lens: lensById.has('proyeccion_poblacion'), mode: app.mode });
        """)
        self.assertEqual(got, {"lens": False, "mode": None})


if __name__ == "__main__":
    unittest.main()
