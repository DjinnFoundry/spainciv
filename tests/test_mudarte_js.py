"""«¿Dónde te mudarías?» in the browser: the rules (web/js/ext/mudarte/model.js) on made-up criteria, and the extension
(web/js/ext/mudarte/index.js) on Spain's data in the stand-in app of tests/js_app.py: links that open the panel with a
choice, the hash a change writes, Back, closing, and a map without mudarte.json. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import app_script, run as run_app

NODE = shutil.which("node")
MUDARTE = ROOT / "sites/es/data/mudarte.json"

DOC = {
    "cities": ["a", "b", "c", "d"],
    "criteria": [
        {"id": "alquiler", "group": "dinero", "dir": "less", "format": "eur", "decimals": 0, "per": "mes",
         "field": "median_rent"},
        {"id": "invierno", "group": "clima", "dir": "more", "format": "float", "decimals": 1, "unit": "°C",
         "values": [6.3, 16.3, 9.7, 9.7]},
        {"id": "sol", "group": "clima", "dir": "more", "format": "int", "unit": "kWh/m²", "lens": "solar_ghi"},
        {"id": "tren", "group": "servicios", "dir": "less", "format": "duration", "values": [1, None, 81, None],
         "null_rank": "high"},
        {"id": "edad", "group": "gente", "dir": "less", "format": "years", "decimals": 1, "values": [43, 46.7, None, 40]},
    ],
}
CITIES = [{"id": "b", "cell": 5, "footprint": [4, 5], "median_rent": 770},
          {"id": "a", "cell": 1, "footprint": [1, 2, 3], "median_rent": 844},
          {"id": "c", "cell": 3, "footprint": [6], "median_rent": 548},
          {"id": "d", "cell": 7, "footprint": [7], "median_rent": 548}]

MODEL = f"""
const {{ setCountry }} = await import('./web/js/app/country.js');
const M = await import('./web/js/ext/mudarte/model.js');
const out = (x) => console.log(JSON.stringify(x));
const doc = {json.dumps(DOC)}, cities = {json.dumps(CITIES)};
const lensById = new Map([['solar_ghi', {{ values: [null, 1793, 0, 1600, 0, 1700, 0, 1600] }}]]);
const values = M.criterionValues(doc, cities, lensById);
const r2 = (xs) => xs.map((x) => (x == null ? null : Math.round(x * 1000) / 1000));
"""


def model(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", MODEL + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    def test_values_come_from_fields_lenses_and_lists_in_the_files_order(self):
        got = model("out(Object.fromEntries(values));")
        self.assertEqual(got["alquiler"], [844, 770, 548, 548])
        self.assertEqual(got["sol"], [1793, 1700, 1600, 1600])
        self.assertEqual(got["tren"], [1, None, 81, None])

    def test_the_lenses_a_criterion_reads_load_before_the_values(self):
        # index.js awaits app.lensValues(criterionLenses(doc)) first: a lens whose values are in a lens file (A178)
        # would otherwise give the criterion nothing but nulls.
        got = model("""
            const late = { values_from: 'lenses/solar_ghi' }, before = M.criterionValues(doc, cities, new Map([['solar_ghi', late]]));
            late.values = lensById.get('solar_ghi').values;
            out({ lenses: M.criterionLenses(doc), none: M.criterionLenses(null), before: before.get('sol'),
                  after: M.criterionValues(doc, cities, new Map([['solar_ghi', late]])).get('sol') });""")
        self.assertEqual(got["lenses"], ["solar_ghi"])
        self.assertIsNone(got["none"])
        self.assertEqual(got["before"], [None] * 4)
        self.assertEqual(got["after"], [1793, 1700, 1600, 1600])

    def test_percentiles_best_is_one_worst_zero_ties_share_the_midpoint(self):
        got = model("out([r2(M.percentiles([10, 30, 20, 20], 'more')), r2(M.percentiles([10, 30, 20, 20], 'less')),"
                    " r2(M.percentiles([5, 5, 5], 'more')), M.percentiles([7], 'more')]);")
        self.assertEqual(got[0], [0, 1, 0.5, 0.5])
        self.assertEqual(got[1], [1, 0, 0.5, 0.5])
        self.assertEqual(got[2], [0.5, 0.5, 0.5])
        self.assertEqual(got[3], [1])

    def test_flipping_the_direction_gives_one_minus_p(self):
        got = model("""const v = [3, 1, 4, 1, 5, 9, 2, 6, 5, 3];
          const a = M.percentiles(v, 'more'), b = M.percentiles(v, 'less');
          out(a.every((p, i) => Math.abs(p + b[i] - 1) < 1e-12));""")
        self.assertTrue(got)

    def test_nulls_leave_or_rank_last_with_null_rank_high(self):
        got = model("out([M.percentiles([10, null, 20], 'more'), r2(M.percentiles([1, null, 81, null], 'less', 'high')),"
                    " r2(M.percentiles([1, null, 81, null], 'more', 'high'))]);")
        self.assertEqual(got[0], [0, None, 1])
        self.assertEqual(got[1], [1, 0.167, 0.667, 0.167])  # no train: the longest journey, both tied
        self.assertEqual(got[2], [0, 0.833, 0.333, 0.833])

    def test_weights_one_to_three(self):
        got = model("""const s = (choice) => M.scores(doc, values, choice).score;
          out([s({ alquiler: { dir: 'less', w: 1 } }), s({ invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 1 }, invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 3 }, invierno: { dir: 'more', w: 1 } }),
               s({ alquiler: { dir: 'less', w: 0 } })]);""")
        alquiler, invierno = [0, 1 / 3, 5 / 6, 5 / 6], [0, 1, 0.5, 0.5]
        self.assertEqual(got[0], [round(100 * p) for p in alquiler])
        self.assertEqual(got[1], [round(100 * p) for p in invierno])
        self.assertEqual(got[2], [round(100 * (a + b) / 2) for a, b in zip(alquiler, invierno)])
        self.assertEqual(got[3], [round(100 * (3 * a + b) / 4) for a, b in zip(alquiler, invierno)])
        self.assertEqual(got[4], [None] * 4)

    def test_a_null_without_null_rank_leaves_the_ranking_with_its_reason(self):
        got = model("""const r = M.scores(doc, values, { edad: { dir: 'less', w: 2 }, tren: { dir: 'less', w: 1 } });
          out([r.score, r.missing, M.ranking(r.score)]);""")
        self.assertEqual(got[0][2], None)
        self.assertEqual(got[1], [[], [], ["edad"], []])
        self.assertEqual([x["k"] for x in got[2]], [3, 0, 1])

    def test_equal_scores_share_the_rank_in_the_files_order(self):
        got = model("out(M.ranking([50, 80, 50, null, 80, 10]));")
        self.assertEqual(got, [{"k": 1, "score": 80, "rank": 1, "tied": True}, {"k": 4, "score": 80, "rank": 1, "tied": True},
                               {"k": 0, "score": 50, "rank": 3, "tied": True}, {"k": 2, "score": 50, "rank": 3, "tied": True},
                               {"k": 5, "score": 10, "rank": 5, "tied": False}])

    def test_links_round_trip_in_canonical_order_dropping_what_is_unknown(self):
        got = model("""const p = (s) => M.parseChoice(s, doc);
          out([p('invierno2.alquiler-3'), M.formatChoice(p('invierno2.alquiler-3'), doc),
               p('alquiler0.alquiler4.sol-x.zzz2.alquiler.-3.tren-2.tren3'), M.formatChoice(p('tren-2.tren3.edad1'), doc),
               M.formatChoice({}, doc), M.formatChoice({ sol: { dir: 'less', w: 0 } }, doc), p(null), p('')]);""")
        self.assertEqual(got[0], {"invierno": {"dir": "more", "w": 2}, "alquiler": {"dir": "less", "w": 3}})
        self.assertEqual(got[1], "alquiler-3.invierno2")
        self.assertEqual(got[2], {"tren": {"dir": "less", "w": 2}})
        self.assertEqual(got[3], "tren-2.edad1")
        self.assertEqual(got[4:], [None, None, {}, {}])

    def test_an_areas_own_hex_wins_over_a_neighbours_footprint(self):
        got = model("""const o = M.cellOwners(doc, cities, 9);
          out([[...o], M.lensValues(9, o, [10, 20, 30, 40]), M.lensValues(9, o, null)]);""")
        self.assertEqual(got[0], [-1, 0, 0, 2, 1, 1, 2, 3, -1])  # c's hex 3 sits in a's footprint
        self.assertEqual(got[1], [None, 10, 10, 30, 20, 20, 30, 40, None])
        self.assertEqual(got[2], [None] * 9)

    def test_values_in_spanish_and_in_english(self):
        body = """const c = (id) => doc.criteria.find((x) => x.id === id);
          out([M.formatValue(c('alquiler'), 823), M.formatValue(c('tren'), 81), M.formatValue(c('invierno'), 9.7),
               M.formatValue(c('edad'), 43), M.formatValue({ format: 'pct', decimals: 1 }, 0.428),
               M.formatValue({ format: 'int', unit: 'playas', unit_one: 'playa' }, 1),
               M.formatValue({ format: 'int', unit: 'habitantes' }, 6615528), M.formatValue(c('sol'), null)]);"""
        es = model("setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);" + body)
        en = model("setCountry({ country: { id: 'es', lang: 'en', locale: 'en-IE', currency: 'EUR' } }, null);" + body)
        nb = " "
        self.assertEqual(es, [f"823{nb}€/mes", "1 h 21 min", f"9,7{nb}°C", "43,0 años", f"42,8{nb}%", f"1{nb}playa",
                              f"6.615.528{nb}habitantes", "–"])
        self.assertEqual(en, ["€823/mes", "1 h 21 min", f"9.7{nb}°C", "43.0 yrs", "42.8%", f"1{nb}playa",
                              f"6,615,528{nb}habitantes", "–"])

    # --- the places on the map ------------------------------------------------------------------------------------
    def test_an_anchor_is_the_footprint_hex_nearest_the_mean(self):
        got = model("""
          const X = [0, 10, 20, 0, 10, 0, 10, 50, 60, 0, 10, 20, 30], Y = X.map(() => 0);
          Y[12] = 40;
          const grid = { cx: (i) => X[i], cy: (i) => Y[i] };
          const d = { cities: ['a', 'b', 'c', 'e', 'f', 'x', 'g'] };
          const cs = [{ id: 'a', cell: 0, footprint: [0, 1, 2] },     // mean on hex 1
                      { id: 'b', cell: 4, footprint: [3, 4] },        // mean between 3 and 4: the own hex
                      { id: 'c', cell: 7, footprint: [5, 6] },        // a tie without the own hex: the lower cell
                      { id: 'e', cell: 8, footprint: [] },            // no footprint: the own hex
                      { id: 'f', cell: 12, footprint: [9, 10, 11, 12] },  // 10 is g's own hex
                      { id: 'g', cell: 10, footprint: [10] }];
          out(M.anchors(d, cs, grid, M.cellOwners(d, cs, X.length)));""")
        self.assertEqual([a and a["cell"] for a in got], [1, 4, 5, 8, 11, None, 10])
        self.assertEqual(got[0], {"x": 10, "y": 0, "cell": 1})

    def test_an_anchor_follows_the_hexes_its_area_paints(self):
        # b's footprint overlaps a's, and b comes later in the file, so it paints hexes 4 to 6: a's anchor is the
        # middle of what a still paints (0 to 3, a tie between 1 and 2 that goes to the lower), not of its footprint (3).
        got = model("""
          const grid = { cx: (i) => 10 * i, cy: () => 0 };
          const d = { cities: ['a', 'b'] };
          const cs = [{ id: 'a', cell: 0, footprint: [0, 1, 2, 3, 4, 5, 6] }, { id: 'b', cell: 6, footprint: [4, 5, 6] }];
          out(M.anchors(d, cs, grid, M.cellOwners(d, cs, 7)).map((a) => a.cell));""")
        self.assertEqual(got, [1, 5])

    def test_badge_rows_take_whole_tie_groups_up_to_fifteen(self):
        got = model("""
          const rk = (ranks) => ranks.map((rank, k) => ({ k, rank, tied: ranks.filter((x) => x === rank).length > 1 }));
          const seq = (n) => Array.from({ length: n }, (_, i) => i + 1);
          const b = (ranks, ...a) => { const r = M.badgeRows(rk(ranks), ...a); return { n: r.rows.length, cut: r.cut,
                                        tied: r.rows.filter((x) => x.tied).length, prefix: r.rows.every((x, i) => x.k === i) }; };
          out([b(seq(20)), b([...seq(8), 9, 9, 9, 9, 13, 14]), b(Array(47).fill(1).concat([48, 49])),
               b([...seq(8), ...Array(8).fill(9), 17]), b(seq(6)), b([]), b([1, 1, 3, 4, 5, 5, 5, 8, 8, 8, 11], 10, 15)]);""")
        self.assertEqual(got[0], {"n": 10, "cut": None, "tied": 0, "prefix": True})
        self.assertEqual(got[1], {"n": 12, "cut": None, "tied": 4, "prefix": True})
        self.assertEqual(got[2], {"n": 0, "cut": {"rank": 1, "n": 47}, "tied": 0, "prefix": True})
        self.assertEqual(got[3], {"n": 8, "cut": {"rank": 9, "n": 8}, "tied": 0, "prefix": True})
        self.assertEqual(got[4], {"n": 6, "cut": None, "tied": 0, "prefix": True})
        self.assertEqual(got[5], {"n": 0, "cut": None, "tied": 0, "prefix": True})
        self.assertEqual(got[6]["n"], 10)

    def test_badge_labels(self):
        got = model("out([M.badgeLabel({ rank: 1, tied: false }), M.badgeLabel({ rank: 3, tied: true }), M.badgeLabel({ rank: 10 }),"
                    " M.tiePrefix({ tied: true }), M.tiePrefix({ tied: false })]);")
        self.assertEqual(got, ["1", "=3", "10", "=", ""])

    def test_placement_keeps_pills_apart_and_moves_with_the_anchors(self):
        got = model("""
          const pill = (k, x, y, w = 24) => ({ k, x, y, w, h: 18 });
          const hit = (items, placed) => items.map((it, i) => ({ x: it.x + placed[i].dx, y: it.y + placed[i].dy, w: it.w, h: it.h }));
          const pairs = (r) => { let n = 0; for (let i = 0; i < r.length; i++) for (let j = 0; j < i; j++)
            if (Math.abs(r[i].x - r[j].x) < (r[i].w + r[j].w) / 2 && Math.abs(r[i].y - r[j].y) < (r[i].h + r[j].h) / 2) n++; return n; };
          const two = [pill(4, 50, 50), pill(9, 50, 50)];
          const many = Array.from({ length: 15 }, (_, i) => pill(i, 0, 0, 18 + (i % 3) * 6));
          const spread = many.map((p, i) => ({ ...p, x: (i % 4) * 7, y: (i >> 2) * 5 }));
          const moved = spread.map((p) => ({ ...p, x: p.x + 1234.5, y: p.y - 321 }));
          const pm = M.placeBadges(many);
          out({ lone: M.placeBadges([pill(1, 10, 20)]), two: M.placeBadges(two), twoPairs: pairs(hit(two, M.placeBadges(two))),
                manyPairs: pairs(hit(many, pm)), first: pm[0], order: pm.map((p) => p.k),
                same: JSON.stringify(M.placeBadges(spread)) === JSON.stringify(M.placeBadges(moved)),
                spreadPairs: pairs(hit(spread, M.placeBadges(spread))) });""")
        self.assertEqual(got["lone"], [{"k": 1, "dx": 0, "dy": 0}])
        self.assertEqual(got["two"][0], {"k": 4, "dx": 0, "dy": 0})
        self.assertGreater(got["two"][1]["dx"], 0)  # to the right first: a banner hangs above its city
        self.assertEqual(got["two"][1]["dy"], 0)
        self.assertEqual(got["twoPairs"], 0)
        self.assertEqual(got["manyPairs"], 0)
        self.assertEqual(got["first"], {"k": 0, "dx": 0, "dy": 0})
        self.assertEqual(got["order"], list(range(15)))
        self.assertTrue(got["same"])
        self.assertEqual(got["spreadPairs"], 0)

    def test_banners_push_pills_off_their_anchors(self):
        got = model("""
          const pill = (k, x, y, extra = {}) => ({ k, x, y, w: 24, h: 18, ...extra });
          const clear = (it, p, ob) => Math.abs(it.x + p.dx - ob.x) >= (it.w + ob.w) / 2 || Math.abs(it.y + p.dy - ob.y) >= (it.h + ob.h) / 2;
          const banner = { x: 100, y: 100, w: 120, h: 22 };    // a plate right over the anchor
          const it = pill(1, 100, 104);
          const [p] = M.placeBadges([it], { obstacles: [banner] });
          // Walled in: every spot touches a banner, so the pill takes the one that covers banners least.
          const wall = Array.from({ length: 21 }, (_, i) => ({ x: 100, y: (i - 10) * 21, w: 2000, h: 20 }));
          const [q] = M.placeBadges([pill(2, 100, 0)], { obstacles: wall });
          const free = (dx, dy) => wall.reduce((s, o) => s + Math.max(0, (24 + o.w) / 2 + 3 - Math.abs(dx)) * Math.max(0, (18 + o.h) / 2 + 3 - Math.abs(dy - o.y)), 0);
          // A pill wider than its area leaves the anchor even with nothing around it.
          const [r] = M.placeBadges([pill(3, 0, 0, { small: true })]);
          out({ p, clear: clear(it, p, banner), q, best: free(q.dx, q.dy) <= Math.min(...[[0, 0], [27, 0], [0, 21]].map(([x, y]) => free(x, y))), r });""")
        self.assertNotEqual((got["p"]["dx"], got["p"]["dy"]), (0, 0))
        self.assertTrue(got["clear"])
        self.assertTrue(got["best"])
        self.assertNotEqual((got["r"]["dx"], got["r"]["dy"]), (0, 0))
        self.assertEqual(got["r"]["dy"], 0)  # to the right first

    def test_a_hit_on_a_pill_names_its_area(self):
        got = model("""
          const placed = [{ k: 7, x: 100, y: 100, w: 30, h: 18 }, { k: 2, x: 120, y: 100, w: 30, h: 18 }];
          out([M.hitBadge(placed, 90, 95), M.hitBadge(placed, 130, 100), M.hitBadge(placed, 100, 112),
               M.hitBadge(placed, 100, 112, 6), M.hitBadge(placed, 300, 300, 6), M.hitBadge(placed, 110, 100)]);""")
        self.assertEqual(got, [7, 2, -1, 7, -1, 7])


MUDARTE_APP = app_script("mudarte", ["mudarte"])


@unittest.skipUnless(NODE and MUDARTE.exists(), "node is not installed or mudarte.json not built")
class AppTest(unittest.TestCase):
    def drive(self, body: str, data: list[str] | None = None):
        script = MUDARTE_APP if data is None else app_script("mudarte", data)
        return run_app(script + """
            const lens = () => lensById.get('mudarte');
            const snap = () => ({ hash: location.hash, mode: app.mode, lens: state.lens?.id ?? null,
                                  status: dock?.querySelector('[data-status]').textContent ?? null,
                                  painted: lens()?.values.filter((v) => v != null).length ?? null });
            const wait = async () => { for (let i = 0; i < 6; i++) await settle(); };
        """ + body)

    def test_a_link_opens_the_panel_with_its_choice_in_canonical_order(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=tren-1.zzz9.alquiler-3.invierno2.alquiler1');
            await wait();
            out({ ...snap(), list: dock.querySelector('[data-list]').innerHTML, rows: (dock.querySelector('[data-list]').innerHTML.match(/data-row=/g) || []).length });""")
        self.assertEqual(got["hash"], "#lens=mudarte&mudarte=invierno2.alquiler-3.tren-1")
        self.assertEqual((got["mode"], got["lens"]), ("mudarte", "mudarte"))
        self.assertEqual(got["status"], "86 áreas de 86 en la clasificación")
        self.assertEqual(got["rows"], 11)  # two areas tie at 10.º: the list holds every area numbered on the map
        self.assertGreater(got["painted"], 86)
        self.assertIn("€/mes", got["list"])
        self.assertIn("Abrir el área", got["list"])

    def test_the_key_alone_opens_the_panel_with_nothing_chosen(self):
        got = self.drive("await go('#mudarte='); await wait(); out(snap());")
        self.assertEqual((got["mode"], got["lens"], got["painted"]), ("mudarte", "mudarte", 0))
        self.assertEqual(got["status"], "Elige qué te importa")
        self.assertEqual(got["hash"], "#lens=mudarte")

    def test_a_change_rewrites_the_hash_and_back_undoes_it(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const first = snap();
            dock.onclick({ target: { closest: (s) => (s === '[data-w]' ? { dataset: { w: 'invierno:2' } } : null) } });
            await wait();
            const changed = snap();
            dock.onclick({ target: { closest: (s) => (s === '[data-dir]' ? { dataset: { dir: 'invierno' } } : null) } });
            await wait();
            const flipped = snap();
            await back();
            await wait();
            out({ first, changed, flipped, backed: snap() });""")
        self.assertEqual(got["first"]["hash"], "#lens=mudarte&mudarte=alquiler-3")
        self.assertEqual(got["changed"]["hash"], "#lens=mudarte&mudarte=invierno2.alquiler-3")
        self.assertEqual(got["flipped"]["hash"], "#lens=mudarte&mudarte=invierno-2.alquiler-3")
        self.assertEqual(got["backed"]["hash"], got["changed"]["hash"])

    def test_closing_the_panel_removes_the_key(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            app.setMode(null);
            await wait();
            out(snap());""")
        self.assertEqual((got["mode"], got["lens"]), (None, None))
        self.assertNotIn("mudarte=", got["hash"])

    def test_the_tooltip_names_the_area_its_rank_and_score(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            out(lens().tip(read('cities')[0].cell));""")
        self.assertRegex(got, r"^Madrid · =?\d+\.º de 86 · \d+ de 100$")

    def test_a_click_on_an_area_opens_its_row(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=tamano-3');
            await wait();
            const madrid = read('cities')[0];
            const took = app.emit('mapclick', { cell: madrid.cell, city: madrid });
            const none = app.emit('mapclick', { cell: -1, city: null });
            out({ took, none, list: dock.querySelector('[data-list]').innerHTML, more: dock.querySelector('[data-more]').innerHTML });""")
        self.assertTrue(got["took"])
        self.assertFalse(got["none"])
        self.assertIn('class="mu-row on" data-row="0"', got["list"])  # the largest area, last with «small» chosen
        self.assertIn("Ver solo las 10 primeras", got["more"])

    def test_a_click_on_an_area_just_past_the_list_shows_the_whole_ranking(self):
        # This choice numbers 11 areas (two tie at 10.º), so the list holds 11 rows; the 12th area opens all of them.
        got = self.drive("""
            await go('#lens=mudarte&mudarte=invierno2.alquiler-3.tren-1');
            await wait();
            const rows = () => [...dock.querySelector('[data-list]').innerHTML.matchAll(/data-row="(\\d+)"/g)].map((m) => +m[1]);
            const toggle = () => dock.onclick({ target: { closest: (s) => (s === '[data-all]' ? {} : null) } });
            const before = rows().length;
            toggle();
            const k = rows()[before];
            toggle();
            const city = read('cities').find((c) => c.id === read('mudarte').cities[k]);
            const took = app.emit('mapclick', { cell: city.cell, city });
            out({ before, k, took, n: rows().length, list: dock.querySelector('[data-list]').innerHTML,
                  more: dock.querySelector('[data-more]').innerHTML });""")
        self.assertEqual(got["before"], 11)
        self.assertTrue(got["took"])
        self.assertGreater(got["n"], 11)
        self.assertIn(f'class="mu-row on" data-row="{got["k"]}"', got["list"])
        self.assertIn("Ver solo las 11 primeras", got["more"])

    def test_a_row_flies_to_its_area_and_its_link_opens_the_city(self):
        got = self.drive("""
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const press = (sel, data) => dock.onclick({ target: { closest: (s) => (s === sel ? { dataset: data } : null) } });
            press('[data-fly]', { fly: '0' });
            const flown = [...(state.highlight?.cells ?? [])].length;
            press('[data-open]', { open: '28079' });
            out({ flown, selected: app.selected });""")
        madrid = next(c for c in json.loads((ROOT / "sites/es/data/cities.json").read_text()) if c["id"] == "28079")
        self.assertEqual(got["flown"], len(madrid["footprint"]))
        self.assertEqual(got["selected"], ["28079"])

    # The pills on the map: the overlays the extension registers, drawn on a recording canvas through a camera that
    # shows the whole country.
    PILLS = """
        const overlays = new Map();
        app.registerOverlay = (o) => { overlays.set(o.id, o); return () => overlays.delete(o.id); };
        app.w.grid = (await import('./web/js/hex.js')).makeGrid(world.grid);
        const camera = (scale) => ({ scale, x: 870, y: 645, w: 1800 * scale, h: 1400 * scale,
          toScreen(x, y) { return [(x - this.x) * this.scale + this.w / 2, (y - this.y) * this.scale + this.h / 2]; } });
        app.cam = camera(1);
        let measured = 0, rects = [];
        const canvas = () => {
          const texts = [], st = {};
          rects = [];
          const ctx = new Proxy(st, {
            get: (o, k) => k === 'measureText' ? (t) => (measured++, { width: 7 * t.length })
              : k === 'fillText' ? (text, x, y) => texts.push({ text, x, y: y - 0.5, fill: o.fillStyle })
              : k === 'roundRect' ? (x, y, w, h) => rects.push({ x, y, w, h })
              : k in o ? o[k] : () => {},
            set: (o, k, v) => { o[k] = v; return true; },
          });
          return { ctx, texts };
        };
        const draw = (cam = app.cam) => { const c = canvas(); overlays.get('mudarte-puestos').draw(c.ctx, cam, app); return c.texts; };
        const rankTexts = () => [...dock.querySelector('[data-list]').innerHTML.matchAll(/mu-rank">([^<]*)/g)].map((m) => m[1]);
        const rowKs = () => [...dock.querySelector('[data-list]').innerHTML.matchAll(/data-row="(\\d+)"/g)].map((m) => +m[1]);
    """

    def test_the_first_ten_carry_their_place_on_the_map(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const first = draw(), firstRanks = rankTexts();
            dock.onclick({ target: { closest: (s) => (s === '[data-w]' ? { dataset: { w: 'invierno:2' } } : null) } });
            await wait();
            out({ labels: first.map((x) => x.text).reverse(), ranks: firstRanks,
                  next: draw().map((x) => x.text).reverse(), nextRanks: rankTexts(),
                  note: dock.querySelector('[data-badges]').textContent });""")
        self.assertEqual(got["labels"], [r.removesuffix(".º") for r in got["ranks"]])
        self.assertEqual(got["next"], [r.removesuffix(".º") for r in got["nextRanks"]])
        self.assertNotEqual(got["labels"], got["next"])
        self.assertEqual(got["note"], "Los números del mapa son los puestos del 1.º al 10.º; pulsa uno para ir al área.")

    def test_the_note_names_the_places_the_map_shows(self):
        note = "await wait(); out(dock.querySelector('[data-badges]').textContent);"
        got = [self.drive(f"await go('#lens=mudarte&mudarte={c}');" + note) for c in ("tren1", "verano1")]
        self.assertRegex(got[0], r"^Los números del mapa marcan las 1[0-9] áreas que empatan en el 1\.º puesto; pulsa uno para ir al área\.$")
        self.assertRegex(got[1], r"^Los números del mapa son los puestos del 1\.º al \d+\.º; pulsa uno para ir al área\.$")

    def test_a_click_on_a_pill_flies_to_its_area_and_marks_its_row(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const third = draw().find((x) => x.text === '3');
            const k = rowKs()[2];
            const took = app.emit('mapclick', { x: third.x + 3, y: third.y - 2, cell: -1, city: null, pointerType: 'mouse' });
            const cells = [...(state.highlight?.cells ?? [])].sort((a, b) => a - b);
            const area = read('cities').find((c) => c.id === read('mudarte').cities[k]);
            const after = draw();
            const miss = app.emit('mapclick', { x: -50, y: -50, cell: -1, city: null, pointerType: 'mouse' });
            out({ took, miss, k, cells, footprint: [...area.footprint].sort((a, b) => a - b),
                  list: dock.querySelector('[data-list]').innerHTML,
                  fills: Object.fromEntries(after.map((x) => [x.text, x.fill])) });""")
        self.assertTrue(got["took"])
        self.assertFalse(got["miss"])
        self.assertEqual(got["cells"], got["footprint"])
        self.assertIn(f'class="mu-row on" data-row="{got["k"]}"', got["list"])
        self.assertEqual(got["fills"]["1"], "#f6f1de")
        self.assertEqual(got["fills"]["3"], "rgba(14,13,30,.9)")  # the focused area's pill is inverted

    def test_a_tie_too_big_to_number_gets_a_note_instead_of_pills(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=playas-1');
            await wait();
            out({ labels: draw().length, note: dock.querySelector('[data-badges]').textContent, rows: rowKs().length });""")
        self.assertEqual(got["labels"], 0)
        self.assertRegex(got["note"], r"^\d+ áreas empatan en el 1\.º puesto: el mapa no las numera\.$")
        self.assertEqual(got["rows"], 10)

    def test_pills_leave_with_the_panel_and_share_images_carry_them(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const o = overlays.get('mudarte-puestos');
            app.isMobile = () => true;
            const live = draw().length, liveH = rects[0].h, shot = draw(camera(0.5)).length, shotH = rects[0].h;
            const shareNote = lensById.get('mudarte').shareNote();
            app.setMode(null);
            await wait();
            out({ snapshot: o.snapshot, z: o.z, ids: [...overlays.keys()], live, shot, liveH, shotH, shareNote, closed: draw().length });""")
        self.assertEqual(got["snapshot"], True)
        self.assertEqual(got["z"], 110)  # over the banners, in share images too
        self.assertEqual(got["ids"], ["mudarte-puestos"])
        self.assertEqual((got["live"], got["shot"]), (10, 10))
        self.assertEqual((got["liveH"], got["shotH"]), (20, 18))  # a share image takes the desktop size on a phone too
        self.assertEqual(got["shareNote"], "Ordenado por Alquiler barato (importancia 3). Los números son los puestos.")
        self.assertEqual(got["closed"], 0)

    def test_pills_keep_clear_of_the_banners(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            const one = draw().find((x) => x.text === '1');
            // A plate over pill 1, hung off the city of the area numbered 1 (centred on it, as away from the edges).
            const k = rowKs()[0], city = read('cities').find((c) => c.id === read('mudarte').cities[k]);
            const [sx] = app.cam.toScreen(app.w.grid.cx(city.cell), app.w.grid.cy(city.cell));
            const plate = { x: sx - 70, y: one.y - 11, w: 140, h: 22, city };
            app.bannerRects = () => [plate];
            const moved = draw().find((x) => x.text === '1');
            const hits = rects.filter((r) => r.x < plate.x + plate.w && plate.x < r.x + r.w && r.y < plate.y + plate.h && plate.y < r.y + r.h);
            out({ one, moved, hits: hits.length });""")
        self.assertNotEqual((got["one"]["x"], got["one"]["y"]), (got["moved"]["x"], got["moved"]["y"]))
        self.assertEqual(got["hits"], 0)

    def test_a_zoom_within_a_quarter_step_keeps_the_layout(self):
        got = self.drive(self.PILLS + """
            await go('#lens=mudarte&mudarte=alquiler-3');
            await wait();
            draw(camera(1));
            const a = measured;
            draw(camera(1.06));
            const b = measured;
            draw(camera(1.3));
            out([a > 0, b - a, measured - b > 0]);""")
        self.assertEqual(got, [True, 0, True])

    def test_a_map_without_mudarte_json_has_no_lens(self):
        got = self.drive("await go('#lens=mudarte&mudarte=alquiler-3'); await wait(); out([lensById.has('mudarte'), app.mode]);",
                         data=[])
        self.assertEqual(got, [False, None])


if __name__ == "__main__":
    unittest.main()
