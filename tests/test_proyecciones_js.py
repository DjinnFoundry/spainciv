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
        caveat = " · escenario del INE, no una previsión"
        self.assertEqual(got, [
            "B: 200 en 2026 → 190 en 2041 (−5,0\u00a0%); nacidos en España −12 desde 2026, en el extranjero +2" + caveat,
            "B: 200 en 2026" + caveat,
            "A: 20,0\u00a0% de 65 años o más en 2026 → 25,0\u00a0% en 2041" + caveat,
            "España: 350 en 2026 → 350 en 2041 (+0,0\u00a0%); nacidos en España −11 desde 2026, en el extranjero +11" + caveat,
        ])

    def test_the_dock_line_is_the_tooltip_without_name_or_caveat(self):
        got = model("out([M.tipBody(small, 1, 1, 'old65'), M.tipLine(small, 1, 1, 'old65', 'B')]);")
        self.assertEqual(got[0], "30,0\u00a0% de 65 años o más en 2026 → 40,0\u00a0% en 2041")
        self.assertEqual(got[1], f"B: {got[0]} · escenario del INE, no una previsión")

    def test_ranking_by_the_share_aged_65(self):
        got = model("""out({ small: M.ranking(small, 1, 2, ['A', 'B', 'C'], 'old65'),
            spain: (({ grow, shrink }) => ({ high: grow.map((k) => names[k]), low: shrink.map((k) => names[k]) }))(M.ranking(spain, spain.years.length - 1, 5, names, 'old65')),
            });
            """)
        self.assertEqual((got["small"]["grow"], got["small"]["shrink"]), ([1, 0], [2, 0]))
        self.assertEqual(len(got["spain"]["high"]), 5)
        self.assertNotIn("Guadalajara", got["spain"]["high"])  # the most growing is not among the oldest

    def test_the_range_of_a_measure(self):
        got = model("out([M.range(small, 'change'), M.range(small, 'old65')]);")
        self.assertEqual([[round(v, 6) for v in r] for r in got], [[-0.05, 0.1], [0.1, 0.4]])


# The extension on the stand-in app, with what the dock and the lenses show.
APP = app_script("proyecciones", ["proyecciones"]) + """
const shown = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, lens: state.lens?.id ?? null,
                       name: state.lens?.name ?? null, heading: state.lens?.heading ?? null,
                       year: dock?.querySelector('.pj-y').textContent ?? null });
const province = (name) => world.states.findIndex((s) => s.name === name);
const cellOf = (name) => world.owner.indexOf(province(name));
const listed = (cls) => [...dock.querySelector(cls).innerHTML.matchAll(/data-k="(\\d+)"/g)].map((m) => world.states[+m[1]].name);
const values = (id) => lensById.get(id).values;
"""


def drive(body: str):
    return run(APP + body)


@unittest.skipUnless(NODE, "node is not installed")
class ExtensionTest(unittest.TestCase):
    def test_a_link_opens_the_year(self):
        got = drive("""
            await go('#lens=proyeccion_poblacion&proyeccion_horizonte=2035');
            const zamora = world.states.findIndex((s) => s.name === 'Zamora'), c = world.owner.indexOf(zamora);
            const l = lensById.get('proyeccion_poblacion');
            out({ shown: shown(), value: values('proyeccion_poblacion')[c], tip: l.names[l.labels[c][0]], refreshed });
        """)
        self.assertEqual(got["shown"], {"hash": "#lens=proyeccion_poblacion&proyeccion_horizonte=2035", "entries": 1,
                                        "mode": "proyecciones", "lens": "proyeccion_poblacion",
                                        "name": "Población proyectada",
                                        "heading": "Población proyectada, cambio 2026-2035", "year": "2035"})
        self.assertLess(got["value"], 0)
        self.assertTrue(got["tip"].startswith("Zamora: 165.448 en 2026 → "))
        self.assertTrue(got["tip"].endswith(" · escenario del INE, no una previsión"))
        self.assertGreater(got["refreshed"], 0)

    def test_the_older_lens_and_clamped_years(self):
        got = drive("""
            await go('#lens=proyeccion_mayores&proyeccion_horizonte=2099');
            const a = shown();
            await paste('#lens=proyeccion_mayores&proyeccion_horizonte=1990');
            const b = shown();
            await paste('#lens=proyeccion_mayores&proyeccion_horizonte=abc');
            out({ a, b, c: shown() });
        """)
        self.assertEqual((got["a"]["lens"], got["a"]["year"], got["a"]["name"], got["a"]["heading"]),
                         ("proyeccion_mayores", "2041", "Mayores de 65 proyectados", "Mayores de 65 proyectados, 2041"))
        self.assertEqual(got["b"]["year"], "2026")
        self.assertEqual(got["c"]["year"], "2041")  # not a year: the last provincial year

    def test_back_to_the_picker_entry_shows_the_last_year_again(self):
        # Opened from the picker (no year), a step back writes proyeccion_horizonte; Back returns to 2041, and a later write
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
                                         "lens": "proyeccion_poblacion", "name": "Población proyectada",
                                         "heading": "Población proyectada, cambio 2026-2041", "year": "2041"})
        self.assertEqual((got["stepped"]["hash"], got["stepped"]["year"], got["stepped"]["entries"]),
                         ("#lens=proyeccion_poblacion&proyeccion_horizonte=2040", "2040", 3))
        self.assertEqual(got["backed"], got["opened"] | {"entries": 3})
        self.assertEqual(got["after"], got["backed"])
        self.assertEqual(got["forward"], "#lens=proyeccion_poblacion&proyeccion_horizonte=2040")

    def test_the_slider_and_its_page_keys(self):
        got = drive("""
            await go('#lens=proyeccion_poblacion&proyeccion_horizonte=2030');
            const s = dock.querySelector('.tl-slider');
            const key = (k) => s.onkeydown({ key: k, preventDefault() {} });
            key('PageUp'); await settle(); const up = shown();
            key('PageDown'); key('PageDown'); await settle(); const down = shown();
            s.value = '2033'; s.oninput(); await settle(); const dragged = shown();
            s.onchange(); await settle();
            out({ up, down, dragged, changed: shown() });
        """)
        self.assertEqual((got["up"]["year"], got["up"]["hash"]), ("2035", "#lens=proyeccion_poblacion&proyeccion_horizonte=2035"))
        self.assertEqual(got["down"]["year"], "2026")  # 2025 is clamped
        self.assertEqual((got["dragged"]["year"], got["dragged"]["hash"]), ("2033", "#lens=proyeccion_poblacion&proyeccion_horizonte=2026"))
        self.assertEqual(got["changed"]["hash"], "#lens=proyeccion_poblacion&proyeccion_horizonte=2033")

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
            await go('#lens=proyeccion_poblacion&proyeccion_horizonte=2030');
            const a = lensById.get('proyeccion_poblacion').domain;
            await paste('#lens=proyeccion_poblacion&proyeccion_horizonte=2041');
            const pop = lensById.get('proyeccion_poblacion'), old = lensById.get('proyeccion_mayores');
            out({ order, a, b: pop.domain, old: old.domain, ramp: old.ramp, ageRamp: lensById.get('age').ramp, format: [pop.format, pop.decimals] });
        """)
        self.assertEqual(got["order"], [["proyeccion_poblacion", "foreign_born"], ["proyeccion_mayores", "proyeccion_poblacion"]])
        self.assertEqual(got["a"], got["b"])
        self.assertEqual(got["ramp"], got["ageRamp"])
        self.assertEqual(got["format"], ["signed_pct", 1])

    def test_a_link_keeps_its_lens_when_the_url_is_written_before_the_extension_installs(self):
        # DECISIONS A61: lang/ writes the hash (app.hash.soon()) as soon as it installs; on a slow load that is before
        # this extension adds its lenses. The URL keeps the link's lens, so the year opens Mayores de 65, not Población.
        got = drive("""
            await go('#lens=proyeccion_mayores&proyeccion_horizonte=2033', { writeFirst: true });
            out(shown());
        """)
        self.assertEqual((got["hash"], got["lens"], got["year"]),
                         ("#lens=proyeccion_mayores&proyeccion_horizonte=2033", "proyeccion_mayores", "2033"))

    def test_the_picker_name_has_no_year_before_or_after_a_visit(self):
        got = drive("""
            await go('');
            const before = [lensById.get('proyeccion_poblacion').name, lensById.get('proyeccion_poblacion').heading ?? null];
            await paste('#lens=proyeccion_poblacion&proyeccion_horizonte=2030');
            dock.on[0]({ target: { closest: (s) => (s === '[data-close]' ? {} : null) } });
            await settle();
            const pop = lensById.get('proyeccion_poblacion'), old = lensById.get('proyeccion_mayores');
            out({ before, after: [pop.name, old.name], headings: [pop.heading, old.heading], icon: pop.icon, desc: pop.description });
        """)
        self.assertEqual(got["before"], ["Población proyectada", None])  # before the data: no year to name
        self.assertEqual(got["after"], ["Población proyectada", "Mayores de 65 proyectados"])
        # Closed, the headings name the year the lenses open at again: the last provincial year.
        self.assertEqual(got["headings"], ["Población proyectada, cambio 2026-2041", "Mayores de 65 proyectados, 2041"])
        self.assertEqual(got["icon"], "l-pop-projection")  # not the l-people of Población, next to it in the picker
        # Losses are smaller than the largest gain, so the description says why the red half looks pale.
        self.assertIn("Ninguna provincia pierde más del 8,1\u00a0% y la que más crece gana un 18,9\u00a0%", got["desc"])

    def test_the_lists_follow_the_view(self):
        got = drive("""
            await go('#lens=proyeccion_mayores&proyeccion_horizonte=2041');
            const old = { h: [dock.querySelector('.pj-grow-h').textContent, dock.querySelector('.pj-shrink-h').textContent],
                          high: listed('.pj-grow'), low: listed('.pj-shrink'), row: dock.querySelector('.pj-grow').innerHTML };
            const shares = world.states.map((_, k) => lensById.get('proyeccion_mayores').values[world.owner.indexOf(k)]);
            const top = world.states[shares.indexOf(Math.max(...shares))].name;
            setLens('proyeccion_poblacion'); await settle();
            const pop = { h: dock.querySelector('.pj-grow-h').textContent, high: listed('.pj-grow') };
            await paste('#lens=proyeccion_mayores&proyeccion_horizonte=2026');
            out({ old, top, pop, first: { hidden: dock.querySelector('.pj-grow').hidden, high: listed('.pj-grow') } });
        """)
        self.assertEqual(got["old"]["h"], ["Con más mayores de 65 en 2041", "Con menos mayores de 65 en 2041"])
        self.assertEqual(got["old"]["high"][0], got["top"])
        self.assertIn("en 2026)", got["old"]["row"])
        self.assertEqual(got["pop"]["h"], "Las que más crecen hasta 2041")
        self.assertEqual(got["pop"]["high"][0], "Guadalajara")
        self.assertEqual((got["first"]["hidden"], len(got["first"]["high"])), (False, 5))  # 2026 has shares to rank

    def test_a_province_picked_on_the_map_shows_in_the_dock(self):
        got = drive("""
            await go('#lens=proyeccion_poblacion&proyeccion_horizonte=2041');
            const place = () => dock.querySelector('.pj-place').innerHTML;
            const none = place();
            const touch = app.emit('mapclick', { cell: cellOf('Toledo'), state: province('Toledo'), city: null, layer: null, pointerType: 'touch' });
            const toledo = place();
            dock.querySelector('.tl-prev').onclick(); await settle();
            const stepped = place();
            setLens('proyeccion_mayores'); await settle();
            const older = place();
            const mouse = app.emit('mapclick', { cell: cellOf('Ávila'), state: province('Ávila'), city: null, layer: null, pointerType: 'mouse' });
            const city = app.emit('mapclick', { cell: cellOf('Sevilla'), state: province('Sevilla'), city: { id: 1 }, layer: null, pointerType: 'touch' });
            out({ none, touch, toledo, stepped, older, mouse, city, avila: place() });
        """)
        self.assertEqual(got["none"], "Haz clic en una provincia del mapa para ver aquí su proyección.")
        self.assertTrue(got["touch"])  # a tap is ours: the province panel would cover the dock
        self.assertRegex(got["toledo"], r"^<b>Toledo</b>: [\d.]+ en 2026 → [\d.]+ en 2041 \(\+")
        self.assertIn(" en 2040 (", got["stepped"])
        self.assertIn("de 65 años o más en 2026 → ", got["older"])
        self.assertFalse(got["mouse"])  # a mouse click still opens the province panel too
        self.assertFalse(got["city"])
        self.assertTrue(got["avila"].startswith("<b>Ávila</b>: "))

    def test_old_links_under_the_shared_key_reach_their_extension(self):
        # Before DECISIONS A475 the future climate and the projections both wrote «horizonte»: the projections took
        # every old link and the console said so. Now each has its own key, and an old link's value goes to the
        # extension it belongs to (a year here, a range of years to clima/) and is written back under that key.
        got = run(app_script("proyecciones", ["proyecciones", "clima", "clima_futuro", "fiestas"]) + """
            const errors = [];
            console.error = (...a) => errors.push(a.map(String).join(' '));
            app.w = (await import('./web/js/world.js')).prepareWorld(world, app.data.cities, {});
            Object.assign(app.data, { lenses: { lenses: [...lensById.values()] } });
            app.invalidate = () => {};
            (await import('./web/js/ext/clima/index.js')).install(app);
            const seen = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, lens: state.lens?.id ?? null,
                                  year: dock?.querySelector('.pj-y').textContent ?? null });
            await go('#lens=proyeccion_poblacion&horizonte=2035');
            const year = seen();
            await paste('#lens=clima_temp&mes=7&horizonte=2041-2070&escenario=ssp585');
            for (let k = 0; k < 8; k++) await settle();
            const range = { ...seen(), heading: state.lens.heading };
            await back();
            out({ year, range, back: seen(), errors: errors.filter((e) => !e.startsWith('(node:')) });
        """)
        self.assertEqual(got["year"], {"hash": "#lens=proyeccion_poblacion&proyeccion_horizonte=2035", "entries": 1,
                                       "mode": "proyecciones", "lens": "proyeccion_poblacion", "year": "2035"})
        self.assertEqual((got["range"]["hash"], got["range"]["entries"], got["range"]["mode"], got["range"]["heading"]),
                         ("#lens=clima_temp&mes=7&clima_horizonte=2041-2070&escenario=ssp585", 2, "clima",
                          "Temperatura media · julio · 2041-2070 · SSP5-8.5"))
        self.assertEqual((got["back"]["mode"], got["back"]["year"]), ("proyecciones", "2035"))
        self.assertEqual(got["errors"], [])

    def test_nothing_without_the_data_file(self):
        got = run(app_script("proyecciones", ["personajes"]) + """
            await go('#lens=proyeccion_poblacion&proyeccion_horizonte=2035');
            out({ lens: lensById.has('proyeccion_poblacion'), mode: app.mode });
        """)
        self.assertEqual(got, {"lens": False, "mode": None})


if __name__ == "__main__":
    unittest.main()
