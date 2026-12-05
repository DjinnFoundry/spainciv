"""The lens «Residencial, comercial, industrial» in the browser (web/js/ext/rci) on Spain's rci.json, driven by the
stand-in app of tests/js_app.py: where it goes, when it loads, its views and link, its tooltip, the meter's sentences
and its fold. Run with node; skipped without it."""

import json
import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"
BUILT = (DATA / "rci.json").exists()


def lens(lang: str = "es", data=("rci",), link: str = "#lens=rci", then: str = "", fail: bool = False, fails: int = 0):
    """Install the extension on a map whose data lists `data`, open `link`, run `then` (JS, with `l`, the lens, and
    `dock`), and report the lens and the panel. `fail` makes every load fail, `fails` only the first ones."""
    fails = 10**6 if fail else fails
    locale = "es-ES" if lang == "es" else "en-IE"
    script = js_app.app_script("rci", list(data)) + f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        app.w.grid = makeGrid(world.grid);
        Object.assign(app.w.raw, {{ county: world.county, counties: world.counties }});
        const loads = [], placed = [];
        let fails = {fails};
        const add = app.addLens;
        app.addLens = (l, opts) => {{ placed.push(opts?.after ?? null); add(l, opts); }};
        app.loadData = async (n) => {{
          loads.push(n);
          if (fails-- > 0) throw new Error('offline');
          const doc = read(n);
          return '{lang}' === 'es' ? doc : overlay(doc, read(`${{n}}.en`));
        }};
        let dockNode = null;
        const uiDock = app.ui.dock;
        app.ui.dock = (...a) => (dockNode = uiDock(...a));
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('rci');
        const cells = read('cities');
        const cellOf = (id) => cells.find((c) => c.id === id)?.cell;
        const result = {{}};
        {then}
        await settle();
        out({{ installed: !!l, open: app.state.lens?.id ?? null, mode: app.mode ?? null, loads, placed,
              emoji: l?.emoji ?? null, name: l?.name ?? null, heading: l?.heading ?? null, format: l?.format ?? null,
              domain: l?.domain ?? null, description: l?.description ?? null, nullLabel: l?.null_label ?? null,
              categories: l?.categories?.map((c) => c.name) ?? null, hideEmpty: l?.hide_empty ?? null, hash: location.hash,
              place: dockNode?.querySelector('.rci-place').textContent ?? null,
              same: l ? Object.fromEntries(['r', 'i'].map((k) => [k, JSON.stringify(l.values) === JSON.stringify(read('rci').share[k])])) : null,
              say: dockNode?.querySelector('.rci-say').innerHTML ?? null,
              sayText: dockNode?.querySelector('.rci-say').textContent ?? null,
              fold: dockNode?.querySelector('.rci-fold').innerHTML ?? null,
              here: dockNode?.querySelector('.rci-here').innerHTML ?? null,
              madrid: cellOf('28079'), tipMadrid: l?.tip ? l.tip(cellOf('28079')) : null,
              sea: l?.tip ? l.tip(world.owner.indexOf(-1)) : null, ...result }});
    """
    return js_app.run(script)


def whole_parts(shares, total=100):
    """model.js wholeParts: largest remainder."""
    raw = [s * total for s in shares]
    out = [int(x // 1) for x in raw]
    order = sorted(range(len(raw)), key=lambda k: (-(raw[k] - out[k]), k))
    for j in range(total - sum(out)):
        out[order[j % len(order)]] += 1
    return out


def headlines(lang: str) -> list[str]:
    """The meter's sentences of every hex with a value (one per distinct sentence); tests/test_web_copy.py holds them to
    the game rules."""
    return sorted(set(lens(lang, then="""
        const M = await import('./web/js/ext/rci/model.js');
        const doc = await app.loadData('rci');
        result.lines = doc.top.flatMap((k, i) => (k == null ? [] : M.meter(doc, i).lines));
    """)["lines"]))


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless(BUILT, "sites/es/data/rci.json is not built")
class RciLensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "rci.json").read_text())

    def test_nothing_without_the_data(self):
        got = lens(data=())
        self.assertFalse(got["installed"])
        self.assertEqual(got["loads"], [])

    def test_the_lens_goes_after_the_age_of_the_cadastral_valuation_with_its_own_emoji(self):
        got = lens(link="")
        self.assertEqual(got["placed"], ["ponencia_age"])
        self.assertEqual(got["emoji"], "🏬")
        lenses = json.loads((DATA / "lenses.json").read_text())["lenses"]
        self.assertNotIn("🏬", [l.get("emoji") for l in lenses])

    def test_it_loads_only_when_first_opened(self):
        self.assertEqual(lens(link="")["loads"], [])
        got = lens(link="", then="app.setLens(l); await tick(); app.setLens(null); app.setLens(l); await tick();")
        self.assertEqual(got["loads"], ["rci"])

    def test_the_default_view_is_the_blend(self):
        got = lens(then="""
            const M = await import('./web/js/ext/rci/model.js');
            const doc = await app.loadData('rci');
            const held = doc.share.r.flatMap((v, i) => (v == null ? [] : [i]));
            result.sums = held.map((i) => M.mixWeights(doc, i).reduce((a, b) => a + b, 0));
            result.leanOk = held.every((i) => { const p = M.mixWeights(doc, i); return l.values[i] === p.indexOf(Math.max(...p)); });
            result.colorOk = held.every((i) => JSON.stringify(l.colorAt(i)) === JSON.stringify(M.mixRGB(doc, M.mixWeights(doc, i))));
            result.seaColor = l.colorAt(world.owner.indexOf(-1));
            // a hex split like Spain gets a third of each class
            const like = { ...doc, share: { r: [doc.national.r], c: [doc.national.c], i: [doc.national.i] } };
            result.spain = M.mixWeights(like, 0);
            result.leanCounts = [0, 1, 2].map((k) => l.values.filter((v) => v === k).length);
            result.tri = dockNode.querySelector('.rci-tri').hidden;
            result.cells = (dockNode.querySelector('.rci-tri').innerHTML.match(/<polygon /g) || []).length;
            app.emit('mapclick', { cell: held[0], city: null });
            const dot = dockNode.querySelector('.rci-tri-here');
            result.dot = [dot.style.display, dot.attrs.cx, dot.attrs.cy];
            dockNode.querySelector('.rci-views').onclick({ target: { closest: () => ({ dataset: { view: 'top' } }) } });
            result.topColorAt = l.colorAt === undefined;
            result.triTop = dockNode.querySelector('.rci-tri').hidden;
        """)
        self.assertEqual(got["open"], "rci")
        self.assertEqual(got["mode"], "rci")
        self.assertEqual(got["format"], "category")
        self.assertEqual(got["hash"], "#lens=rci&rci=top")  # the blend writes no key; the last click moved to «Qué destaca»
        for s in got["sums"]:
            self.assertAlmostEqual(s, 1, places=9)
        self.assertTrue(got["leanOk"])
        self.assertTrue(got["colorOk"])
        self.assertIsNone(got["seaColor"])
        for x in got["spain"]:
            self.assertAlmostEqual(x, 1 / 3, places=9)
        self.assertTrue(all(n > 0 for n in got["leanCounts"]), got["leanCounts"])  # each use leads somewhere
        self.assertFalse(got["tri"])
        self.assertEqual(got["cells"], 64)  # TRI_STEPS² small triangles
        self.assertEqual(got["dot"][0], "")
        self.assertTrue(all(0 <= float(v) <= 92 for v in got["dot"][1:]), got["dot"])
        self.assertTrue(got["topColorAt"])  # another view paints by its ramp again
        self.assertTrue(got["triTop"])
        names = lens()["categories"]
        self.assertEqual(names, ["Tira a residencial", "Tira a comercial", "Tira a industrial"])
        self.assertEqual(lens("en")["categories"], ["Leans residential", "Leans commercial", "Leans industrial"])
        self.assertTrue(lens()["description"].endswith(self.doc["description"]))

    def test_the_map_paints_the_blend_and_the_ramp_after_it(self):
        # world.js applyLens takes a lens's own colour (colorAt) before its ramp; with shadeK 0 the hex is that colour
        got = lens(then="""
            const { applyLens } = await import('./web/js/world.js');
            const M = await import('./web/js/ext/rci/model.js');
            const doc = await app.loadData('rci');
            const n = app.w.grid.size, cell = doc.share.r.findIndex((v) => v != null);
            const fake = { grid: app.w.grid, raw: { owner: app.w.raw.owner }, terrainColors: new Array(n).fill([90, 90, 90]),
                           water: new Array(n).fill(false), shadeK: new Array(n).fill(0) };
            applyLens(fake, l, null);
            result.blend = [fake.rgb[cell], M.mixRGB(doc, M.mixWeights(doc, cell))];
            dockNode.querySelector('.rci-views').onclick({ target: { closest: () => ({ dataset: { view: 'top' } }) } });
            applyLens(fake, l, null);
            result.top = [fake.rgb[cell], l.ramp[l.values[cell]]];
        """)
        self.assertEqual(*got["blend"])
        rgb, hexcol = got["top"]
        self.assertEqual([round(x) for x in rgb], [int(hexcol[k:k + 2], 16) for k in (1, 3, 5)])

    def test_what_stands_out(self):
        got = lens(link="#lens=rci&rci=top")
        self.assertEqual(got["format"], "category")
        # the view names the Catastro's use, so a village of sheds does not read as a factory town
        self.assertEqual(got["categories"], ["Mucho uso residencial en el Catastro", "Mucho uso comercial en el Catastro",
                                             "Mucho uso industrial en el Catastro", "Ninguno destaca"])
        self.assertTrue(got["hideEmpty"])  # Residential never stands out, so the legend leaves it out
        self.assertEqual(got["description"], self.doc["description"])
        self.assertEqual(got["hash"], "#lens=rci&rci=top")
        self.assertEqual(lens("en", link="#lens=rci&rci=top")["categories"][2:], ["Much industrial use in the Catastro", "Nothing stands out"])
        self.assertIn("2778 hexágonos tienen mucho uso industrial", got["description"])

    def test_nothing_stands_out_below_twice_spain_s_share(self):
        doc, plain = self.doc, len(self.doc["classes"])
        nat = [doc["national"][k] for k in "rci"]
        held = [c for c, k in enumerate(doc["top"]) if k is not None]
        self.assertEqual(doc["stands_out"], 2)
        for c in held:
            ratios = [doc["share"][k][c] / n for k, n in zip("rci", nat)]
            if doc["top"][c] == plain:
                self.assertLess(max(ratios), 2, c)
            else:
                self.assertGreaterEqual(ratios[doc["top"][c]], 2, c)
        self.assertNotIn(0, doc["top"])  # R cannot double 87 %
        # most of inland Spain is no longer painted industrial
        self.assertLess(doc["top"].count(2), len(held) / 2)
        cell = next(c for c in held if doc["top"][c] == plain)
        got = lens(link="#lens=rci&rci=top", then=f"app.emit('mapclick', {{ cell: {cell}, city: null }});")
        self.assertIn("Ningún uso llega a dos veces su parte en España.", got["say"])
        self.assertEqual(got["say"].count("<p>"), 2)  # its largest share, then the threshold

    def test_the_link_opens_a_view_and_a_view_writes_the_link(self):
        got = lens(link="#lens=rci&rci=i")
        self.assertEqual(got["format"], "pct")
        self.assertTrue(got["same"]["i"])
        self.assertEqual(got["domain"], self.doc["domains"]["i"])
        self.assertTrue(got["heading"].startswith("Industrial"), got["heading"])
        self.assertTrue(got["description"].endswith(self.doc["domain_note"]))
        got = lens(then="dockNode.querySelector('.rci-views').onclick({ target: { closest: () => ({ dataset: { view: 'r' } }) } });")
        self.assertTrue(got["same"]["r"])
        self.assertNotIn(got["description"], ("Cargando…", "No se pudieron cargar los inmuebles del Catastro."))
        self.assertIn("rci=r", got["hash"])
        self.assertEqual(lens(link="#lens=rci&rci=x")["format"], "category")  # an unknown view is the default

    def test_tooltip_in_spanish_and_english(self):
        got = lens()
        c, doc = got["madrid"], self.doc
        r, cc, i = whole_parts([doc["share"][k][c] for k in "rci"])
        self.assertEqual(got["tipMadrid"], f"Residencial {r} · Comercial {cc} · Industrial {i}, de cada 100 inmuebles")
        self.assertEqual(r + cc + i, 100)
        self.assertEqual(got["sea"], "")
        en = lens("en")
        self.assertEqual(en["tipMadrid"], f"Residential {r} · Commercial {cc} · Industrial {i}, out of every 100 properties")
        self.assertEqual(en["name"], "Residential, commercial, industrial")
        self.assertEqual(en["nullLabel"], "Foral cadastre, no data")

    def test_a_foral_hex_says_so(self):
        doc = self.doc
        cell = next(c for c, v in enumerate(doc["share"]["r"]) if v is None and c in self.land())
        got = lens(then=f"app.emit('mapclick', {{ cell: {cell}, city: null }});")
        self.assertIn("Catastro foral, sin dato", got["say"])
        self.assertEqual(got["here"], "")

    def land(self):
        world = json.loads((DATA / "world.json").read_text())
        return {c for c, o in enumerate(world["owner"]) if o >= 0}

    def test_the_meter_says_one_rounded_figure_and_the_fold_the_exact_ones(self):
        doc = self.doc
        # an industrial hex: the headline rounds, the fold gives one decimal
        cell = next(c for c, k in enumerate(doc["top"]) if k == 2 and doc["share"]["i"][c] >= 2 * doc["national"]["i"])
        got = lens(then=f"app.emit('mapclick', {{ cell: {cell}, city: null }});")
        share = doc["share"]["i"][cell]
        self.assertIn(f"Aquí el Catastro pone en uso industrial {copy.rounded_pct(share, 'es')} de los inmuebles de las barras.",
                      got["say"])
        self.assertIn(" veces la parte de España.", got["say"])
        self.assertNotRegex(got["say"], r"\d,\d")
        self.assertIn("El Catastro no publica el valor de un uso con menos de 3 inmuebles", got["fold"])
        exact = f"{share * 100:.1f}".replace(".", ",")
        self.assertIn(exact, got["here"])
        self.assertIn("Castropodame", got["fold"])
        self.assertIn("San Bartolomé de Tirajana", got["fold"])
        self.assertIn("Almacén-estacionamiento", got["fold"])

    def test_a_hex_s_blend_is_never_given_as_its_municipality_s_figure(self):
        doc, world = self.doc, json.loads((DATA / "world.json").read_text())
        codes = [c["geoid"] for c in world["counties"]]
        k = codes.index("02069")  # La Roda: its hex pools it with its neighbours
        own = [doc["municipal"][x][k] for x in "rci"]
        self.assertEqual(own, [0.871, 0.047, 0.081])
        cell = next(c for c, ck in enumerate(world["county"]) if ck == k and doc["share"]["r"][c] is not None
                    and abs(doc["share"]["i"][c] - own[2]) > 0.01)
        got = lens(then=f"app.emit('mapclick', {{ cell: {cell}, city: null }});")
        self.assertEqual(got["place"], "Este hexágono, en torno a La Roda")
        hexpct = f"{doc['share']['i'][cell] * 100:.1f}".replace(".", ",")
        self.assertIn(f"Este hexágono: ", got["here"])
        self.assertNotIn(f"La Roda: ", got["here"].split("<br>")[0])
        self.assertIn(hexpct, got["here"].split("<br>")[0])
        self.assertIn("El municipio de La Roda: Residencial 87,1", got["here"].split("<br>")[1])
        self.assertIn("Industrial 8,1", got["here"])
        en = lens("en", then=f"app.emit('mapclick', {{ cell: {cell}, city: null }});")
        self.assertEqual(en["place"], "This hex, around La Roda")
        self.assertIn("The municipality of La Roda: ", en["here"])

    def test_the_hint_speaks_of_taps_on_a_phone_and_the_source_names_the_catastro_once(self):
        desk = lens()
        self.assertTrue(desk["place"].startswith("Pasa por un hexágono"), desk["place"])
        land = next(c for c, v in enumerate(self.doc["share"]["r"]) if v is not None)
        phone = lens(then=f"app.isMobile = () => true; app.emit('mapclick', {{ cell: {land}, city: null }}); "
                          "app.emit('mapclick', { cell: world.owner.indexOf(-1), city: null });")
        self.assertEqual(phone["place"], "Toca un hexágono para verlo; tócalo otra vez o toca el mar para soltarlo.")
        for got in (desk, lens("en")):
            source = got["fold"].rsplit("<p", 1)[1]
            self.assertEqual(source.count("Catastro"), 1, source)

    def test_the_share_ramps_start_from_a_saturated_shade(self):
        got = lens(then="const M = await import('./web/js/ext/rci/model.js'); result.ramps = M.RAMPS;")
        for k, ramp in got["ramps"].items():
            r, g, b = (int(ramp[0][j:j + 2], 16) for j in (1, 3, 5))
            self.assertGreater(max(r, g, b), 0x70, k)  # not the map's near-black
            self.assertGreater(max(r, g, b) - min(r, g, b), 0x50, k)  # a colour, not a grey or brown of the relief

    def test_a_click_pins_the_meter_and_a_second_click_or_the_sea_lets_it_go(self):
        doc = self.doc
        held = [c for c, v in enumerate(doc["share"]["r"]) if v is not None]
        a, b = held[0], held[-1]
        sea = json.loads((DATA / "world.json").read_text())["owner"].index(-1)
        got = lens(then=f"""
            const placeOf = () => dockNode.querySelector('.rci-place').textContent;
            app.emit('mapclick', {{ cell: {a}, city: null }}); await tick();
            result.pinned = placeOf();
            app.emit('hover', {{ cell: {b} }}); await tick();
            result.held = placeOf();
            app.emit('mapclick', {{ cell: {a}, city: null }}); await tick();
            app.emit('hover', {{ cell: {b} }}); await tick();
            result.freed = placeOf();
            app.emit('mapclick', {{ cell: {a}, city: null }}); await tick();
            app.emit('mapclick', {{ cell: {sea}, city: null }}); await tick();
            app.emit('hover', {{ cell: {b} }}); await tick();
            result.seaFreed = placeOf();
        """)
        self.assertEqual(got["held"], got["pinned"])  # hover does not move a pinned meter
        self.assertNotEqual(got["freed"], got["pinned"])  # a second click lets it go
        self.assertEqual(got["seaFreed"], got["freed"])  # so does a click on the sea

    def test_the_arrow_keys_walk_the_view_strip(self):
        got = lens(then="""
            const strip = dockNode.querySelector('.rci-views');
            const key = async (k) => { strip.onkeydown({ key: k, preventDefault() {} }); await settle(); };
            result.focused = 0;
            strip.querySelector('.on').focus = () => { result.focused++; };
            await key('ArrowRight'); result.right = location.hash;
            await key('ArrowLeft'); await key('ArrowLeft'); result.left = location.hash;
            await key('Enter'); result.enter = location.hash;
        """)
        self.assertIn("rci=top", got["right"])
        self.assertEqual(got["focused"], 3)  # the focus follows the view on each arrow, not on Enter
        self.assertIn("rci=i", got["left"])  # back to the default, then left wraps to the last view
        self.assertEqual(got["enter"], got["left"])

    def test_a_load_error_says_so(self):
        got = lens(fail=True)
        self.assertEqual(got["description"], "No se pudieron cargar los inmuebles del Catastro.")
        self.assertEqual(got["sayText"], "No se pudieron cargar los inmuebles del Catastro.")

    def test_a_failed_load_is_asked_again_on_the_next_open(self):
        reopen = """
            result.first = dockNode.querySelector('.rci-say').textContent;
            app.setLens(app.lensById.get('ponencia_age'));
            for (let i = 0; i < 4; i++) await tick();
            app.setLens(l);
            for (let i = 0; i < 4; i++) await tick();
        """
        got = lens(fails=1, then=reopen)
        self.assertEqual(got["first"], "No se pudieron cargar los inmuebles del Catastro.")
        self.assertEqual(got["loads"].count("rci"), 2)
        self.assertNotIn(got["sayText"], ("Cargando…", "No se pudieron cargar los inmuebles del Catastro."))
        self.assertNotIn(got["description"], ("Cargando…", "No se pudieron cargar los inmuebles del Catastro."))
        still = lens(fail=True, then=reopen)  # still offline: the panel says so again, never «Cargando…» for good
        self.assertEqual(still["sayText"], "No se pudieron cargar los inmuebles del Catastro.")

    def test_times_words_stay_true(self):
        got = lens(then="""
            const M = await import('./web/js/ext/rci/model.js');
            result.times = [2.5, 2.96, 3.0, 14.2].map(M.timesWords);
            result.parts = M.wholeParts([0.872, 0.0683, 0.0598]);
        """)
        self.assertEqual(got["times"], ["más de dos", "casi tres", "tres", "más de 14"])
        self.assertEqual(got["parts"], [87, 7, 6])


if __name__ == "__main__":
    unittest.main()
