"""«Hermanados» in the browser: the rules of web/js/ext/hermanados/model.js on a toy doc, and the extension (index.js)
on Spain's hermanados.json, driven by the stand-in app of tests/js_app.py; the panel's sentences go through
game_copy.web_problems (A129). Run with node; skipped without it."""

import json
import unittest

from pipeline.build.game_copy import web_problems
from pipeline.core.paths import ROOT
from tests import js_app
from test_lens_panel_js import NODE, run

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
const { setCountry } = await import('./web/js/app/country.js');
const M = await import('./web/js/ext/hermanados/model.js');
const out = (x) => console.log(JSON.stringify(x));
const lang = (l) => setCountry({ country: { id: 'es', lang: l, locale: l === 'es' ? 'es-ES' : 'en-IE', currency: 'EUR' } }, null);
lang('es');
// A 100 × 80 km map. Town 0 (cell 2) has a Spanish partner (town 1, cell 2 too), a partner inside the map (place 1)
// and three outside it: two in country 0 to the east and north-east, one in country 1 with no point.
const COUNTIES = [{ geoid: '28079', name: 'Madrid' }, { geoid: '08019', name: 'Barcelona' }, { geoid: '01001', name: 'Alegría-Dulantzi' }];
const DOC = {
  countries: [{ name: 'Francia', twinnings: 357 }, { name: 'Cuba', twinnings: 40 }],
  places: [{ name: null, county: 1, country: -1, xy: [60, 20], in_frame: true },
           { name: 'Lisboa', county: -1, country: 0, xy: [10, 50], in_frame: true },
           { name: 'Lyon', county: -1, country: 0, xy: [300, 40], in_frame: false },
           { name: 'París', county: -1, country: 0, xy: [300, -160], in_frame: false },
           { name: 'Holguín', county: -1, country: 1, xy: null, in_frame: false },
           { name: 'Covas', county: 1, country: -1, xy: [60, 20], in_frame: true }],
  towns: { columns: ['county', 'cell', 'xy', 'true_xy', 'links'],
           rows: [[0, 2, [50, 40], null, [[0, 1987, null], [1, null, null], [2, 2001, null], [3, 1990, null], [4, null, 'Aravaca']]],
                  [1, 2, [60, 20], null, [[5, 1987, null]]]] },
  spain: { towns: 2, twinnings: 1580, between_spanish: 173 } };
"""


def model(body: str):
    return run(body, PRELUDE)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_cell_counts_and_classes(self):
        got = model("""const towns = M.townIndex(DOC), byCell = M.cellTowns(towns);
          const counts = M.cellCounts(byCell, [-1, 0, 0, 0]);
          out([counts, M.cellValues(counts), [0, 1, 2, 4, 5, 9, 10, 48].map(M.binOf), byCell.get(2).map((t) => t.county)]);""")
        self.assertEqual(got, [[None, 0, 6, 0], [None, 0, 3, 0], [0, 1, 2, 2, 3, 3, 4, 4], [0, 1]])

    def test_the_tooltip(self):
        got = model("""const byCell = M.cellTowns(M.townIndex(DOC));
          const many = [0, 1, 0, 1].map((county) => ({ county, links: [1] }));
          out([M.townTip(byCell.get(2), COUNTIES), M.townTip(undefined, COUNTIES), M.townTip(many, COUNTIES)]);""")
        self.assertEqual(got, [["Madrid: 5 hermanamientos · Barcelona: 1 hermanamiento"], ["Ningún hermanamiento registrado"],
                               ["Madrid: 1 hermanamiento · Barcelona: 1 hermanamiento · Madrid: 1 hermanamiento", "y otro municipio"]])

    def test_partners_by_country_spain_first_oldest_first(self):
        got = model("""const t = M.townIndex(DOC);
          out([M.partnersByCountry(DOC, t.get(0), COUNTIES).map((g) => [g.name, g.partners.map((p) => [p.name, p.start])]),
               M.partnersByCountry(DOC, t.get(1), COUNTIES)[0].partners[0].name]);""")
        self.assertEqual(got, [[["España", [["Barcelona", 1987]]],
                                ["Francia", [["París", 1990], ["Lyon", 2001], ["Lisboa", None]]],
                                ["Cuba", [["Holguín (por Aravaca)", None]]]],
                               "Barcelona (por Covas)"])

    def test_lines_and_bundles(self):
        got = model("""const t = M.townIndex(DOC).get(0), { lines, bundles } = M.townLines(DOC, t);
          out([lines, bundles.map((b) => [b.country, b.n, b.dir && b.dir.map((v) => +v.toFixed(3))])]);""")
        self.assertEqual(got[0], [{"place": 0, "to": [60, 20], "abroad": False}, {"place": 1, "to": [10, 50], "abroad": True}])
        # Lyon due east and Paris to the north-east (dx 250, dy -200): their mean unit vector; Cuba with no point
        self.assertEqual(got[1], [[0, 2, [0.944, -0.331]], [1, 1, None]])

    def test_rays_end_at_the_edge_and_canarian_towns_aim_from_their_real_point(self):
        got = model("""const t = M.townIndex(DOC).get(0);
          const east = M.rays(t, [{ country: 0, n: 2, dir: [1, 0] }, { country: 1, n: 1, dir: null }], [100, 80], 5);
          const corner = M.clip([50, 40], [Math.SQRT1_2, -Math.SQRT1_2], [0, 0, 100, 80]);
          const canary = { ...t, xy: [10, 70], trueXy: [10, 40] };
          const { bundles } = M.townLines({ ...DOC, places: DOC.places.map((p) => ({ ...p, xy: p.xy && [p.xy[0], 40] })) }, canary);
          out([east.map((r) => [r.end, r.side]), [corner.end.map((v) => +v.toFixed(3)), corner.side], bundles[0].dir]);""")
        self.assertEqual(got[0], [[[95, 40], "right"]])  # the bundle with no direction has no ray
        self.assertEqual(got[1], [[90, 0], "top"])
        self.assertEqual(got[2], [1, 0])  # from the true point (10, 40), straight east, not from the inset's (10, 70)

    def test_chips_do_not_overlap_and_stay_on_the_map(self):
        got = model("""const rays = [70, 72, 74, 78].map((y, k) => ({ country: k, n: 1, side: 'right', end: [95, y] }))
            .concat([{ country: 9, n: 1, side: 'top', end: [5, 5] }, { country: 8, n: 1, side: 'left', end: [5, 6] }]);
          const chips = M.edgeChips(rays, 0.5, [100, 80], () => 40, 2);
          out(chips.map((c) => [c.x, c.y, c.w, c.h]));""")
        right = sorted(got[:4], key=lambda c: c[1])
        for a, b in zip(right, right[1:]):
            self.assertGreaterEqual(b[1], a[1] + a[3])  # no overlap along the edge
        top, left = got[4], got[5]  # a corner: the top chip steps past the left one
        self.assertTrue(top[0] >= left[0] + left[2] or top[1] >= left[1] + left[3], (top, left))
        for x, y, w, h in got:
            self.assertTrue(2 - 1e-9 <= x and x + w <= 98 + 1e-9 and 2 - 1e-9 <= y and y + h <= 78 + 1e-9, (x, y, w, h))

    def test_link_key(self):
        got = model("out([M.parseTown('28079', COUNTIES), M.parseTown('2807', COUNTIES), M.parseTown('99999', COUNTIES)]);")
        self.assertEqual(got, [0, None, None])

    def test_sentences(self):
        got = model("""const t = M.townIndex(DOC);
          const es = [M.summary(DOC), M.townSentences(DOC, t.get(0), COUNTIES), M.townSentences(DOC, t.get(1), COUNTIES), M.noneSentence('Zarzalejo')];
          lang('en');
          out([es, [M.summary(DOC), M.townSentences(DOC, t.get(0), COUNTIES)]]);""")
        es, en = got
        self.assertEqual(es[0], ["Francia es el país con más hermanamientos: unos 360.", "Entre pueblos de España hay más de 170.",
                                 "En total, Wikidata registra casi 1600 hermanamientos."])
        self.assertEqual(es[1], ["Madrid tiene 5 hermanamientos registrados.", "El país que más se repite es Francia."])
        self.assertEqual(es[2], ["Barcelona tiene un hermanamiento registrado."])  # no leading country with one partner
        self.assertEqual(es[3], "Wikidata no registra ningún hermanamiento de Zarzalejo.")
        self.assertEqual(en[0][0], "Francia has the most twinnings: about 360.")
        for lang, texts in (("es", es[0] + es[1] + es[2] + [es[3]]), ("en", en[0] + en[1])):
            for text in texts:
                self.assertEqual(web_problems(text, lang), [], text)


def extension(link: str, body: str = "", data=("hermanados",)):
    """Install the extension on Spain's map at `link` and report the lens (plus what `body` adds to `got`)."""
    script = js_app.app_script("hermanados", list(data)) + f"""
        const {{ makeGrid }} = await import('./web/js/hex.js');
        app.w.grid = makeGrid(world.grid);
        const fits = [];
        app.fitBounds = (...a) => fits.push(a);
        const loads = [];
        app.loadData = async (n) => {{ loads.push(n); return read(n); }};
        const addLens = app.addLens;
        app.addLens = (lens, o) => {{ app.after = o?.after; addLens(lens, o); }};
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('hermanados');
        const M = await import('./web/js/ext/hermanados/model.js');
        const doc = read('hermanados');
        const row = (g) => M.townIndex(doc).get(world.counties.findIndex((c) => c.geoid === g));
        const layer = app.layers.get('hermanados-lines');
        const got = {{ installed: !!l, after: app.after ?? null, spots: l?.spots ?? null, open: app.state.lens?.id ?? null,
          mode: app.mode ?? null, loads: [...new Set(loads)], hash: location.hash, visible: layer ? layer.visible() : null,
          town: dock?.querySelector('[data-town]').innerHTML ?? null, fits }};
        {body}
        out(got);
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "hermanados.json").exists(), "sites/es/data/hermanados.json is not built")
class ExtensionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "hermanados.json").read_text())
        cls.world = json.loads((DATA / "world.json").read_text())

    def town(self, geoid):
        k = next(k for k, c in enumerate(self.world["counties"]) if c["geoid"] == geoid)
        return next(r for r in self.doc["towns"]["rows"] if r[0] == k)

    def test_a_map_without_the_file_gets_no_lens(self):
        got = extension("#lens=hermanados", data=())
        self.assertEqual((got["installed"], got["loads"]), (False, []))

    def test_the_lens_follows_social_trust_with_spots(self):
        got = extension("")
        self.assertEqual((got["installed"], got["after"], got["spots"], got["loads"]), (True, "social_trust", True, []))

    def test_madrid_one_line_per_spanish_partner_and_one_ray_per_country_off_the_map(self):
        row = self.town("28079")
        places = self.doc["places"]
        spanish = sum(places[p]["county"] >= 0 for p, _, _ in row[4])
        inside = sum(places[p]["county"] < 0 and places[p]["in_frame"] for p, _, _ in row[4])
        off = {places[p]["country"] for p, _, _ in row[4] if places[p]["county"] < 0 and not places[p]["in_frame"] and places[p]["xy"]}
        got = extension("#lens=hermanados&hermano=28079", """
            const t = row('28079'), { lines, bundles } = M.townLines(doc, t);
            got.lines = [lines.filter((x) => !x.abroad).length, lines.filter((x) => x.abroad).length];
            got.rays = M.rays(t, bundles, [world.width, world.height]).length;""")
        self.assertEqual((got["open"], got["mode"], got["visible"]), ("hermanados", "hermanados", True))
        self.assertEqual(got["lines"], [spanish, inside])
        self.assertEqual(got["rays"], len(off))
        self.assertIn("Madrid tiene", got["town"])
        self.assertIn("hermano=28079", got["hash"])

    def test_las_palmas_has_rabat_on_the_map_and_venezuela_as_a_ray(self):
        got = extension("#lens=hermanados&hermano=35016", """
            const t = row('35016'), { lines, bundles } = M.townLines(doc, t);
            got.inside = lines.filter((x) => x.abroad).map((x) => doc.places[x.place].name);
            got.rays = M.rays(t, bundles, [world.width, world.height]).map((r) => doc.countries[r.country].name);""")
        self.assertIn("Rabat", got["inside"])
        self.assertIn("Venezuela", got["rays"])
        self.assertNotIn("Caracas", got["inside"])

    def test_a_pick_from_the_search_flies_and_the_link_follows(self):
        got = extension("#lens=hermanados", """
            dock.querySelector('#hm-input').value = 'palencia';
            dock.querySelector('.ap-search').onsubmit({ preventDefault() {} });
            await settle();
            got.after = location.hash;
            got.town = dock.querySelector('[data-town]').innerHTML;
            got.fits = fits.length;""")
        self.assertIn("hermano=34120", got["after"])
        self.assertIn("Bourges", got["town"])
        self.assertEqual(got["fits"], 1)

    def test_the_hash_round_trips(self):
        got = extension("#lens=hermanados&hermano=11012", """
            await paste('#lens=hermanados&hermano=35016');
            got.second = dock.querySelector('[data-town]').innerHTML;
            await back();
            got.back = dock.querySelector('[data-town]').innerHTML;""")
        self.assertIn("Cádiz", got["town"])
        self.assertIn("Las Palmas de Gran Canaria tiene", got["second"])
        self.assertIn("Cádiz tiene", got["back"])

    def test_a_town_with_no_twinning_says_so(self):
        geoids = {self.world["counties"][r[0]]["geoid"] for r in self.doc["towns"]["rows"]}
        none = next(c for c in self.world["counties"] if c["geoid"] not in geoids)
        got = extension(f"#lens=hermanados&hermano={none['geoid']}")
        self.assertIn(f"Wikidata no registra ningún hermanamiento de {none['name']}.", got["town"])
        self.assertFalse(got["visible"])

    def test_a_tap_picks_the_most_twinned_town_of_the_hex(self):
        row = self.town("28079")
        got = extension("#lens=hermanados", f"""
            app.emit('mapclick', {{ cell: {row[1]}, city: null }});
            await settle();
            got.after = location.hash;""")
        self.assertIn("hermano=28079", got["after"])

    def test_national_sentences_and_footer(self):
        got = extension("#lens=hermanados", """
            got.national = dock.querySelector('[data-national]').innerHTML;
            got.source = dock.querySelector('[data-source]').textContent;""")
        self.assertIn("Francia es el país con más hermanamientos", got["national"])
        self.assertIn("Las cifras exactas", got["national"])
        self.assertIn("propiedad P190", got["source"])
        self.assertIn("faltan muchos pueblos", got["source"])

    def test_every_town_sentence_follows_the_game_copy_rules(self):
        got = js_app.run(PRELUDE + """
            import { readFileSync } from 'node:fs';
            const doc = JSON.parse(readFileSync('sites/es/data/hermanados.json', 'utf8'));
            const counties = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).counties;
            const towns = [...M.townIndex(doc).values()];
            // A town's own name may hold a number word (Tres Cantos): the rules are about what the sentence adds.
            const said = () => [...M.summary(doc), ...towns.flatMap((t) => M.townSentences(doc, t, counties)
              .map((s) => s.replace(counties[t.county].name, 'Pueblo')))];
            const es = said();
            lang('en');
            const en = said();
            out({ es, en });""")
        for lang in ("es", "en"):
            bad = [(s, web_problems(s, lang)) for s in got[lang] if web_problems(s, lang)]
            self.assertEqual(bad, [])
        self.assertGreater(len(got["es"]), 600)


if __name__ == "__main__":
    unittest.main()
