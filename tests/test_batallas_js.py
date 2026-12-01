"""The battles lens in the browser (web/js/ext/batallas): model.js pinned against the builder
(pipeline/build/spain_batallas.py) on Spain's batallas.json, and index.js driven in node on the stand-in app of
tests/js_app.py (the hash round trip, defaults left out, Back, play without history entries, the cross-links). Run
with node; skipped without it."""

import json
import unittest
from collections import Counter

from pipeline.build.spain_batallas import window
from pipeline.core.paths import ROOT
from tests.js_app import NODE, app_script, run as run_app

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
import { readFileSync } from 'node:fs';
const M = await import('./web/js/ext/batallas/model.js');
const doc = JSON.parse(readFileSync('sites/es/data/batallas.json', 'utf8'));
const owner = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).owner;
const P = M.pack(doc.battles);
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    return run_app(PRELUDE + body)


def doc():
    return json.loads((DATA / "batallas.json").read_text())


@unittest.skipUnless(NODE, "node is not installed")
class ModelTest(unittest.TestCase):
    YEARS = [-227, -209, -208, -200, -199, -100, -99, -8, 0, 1, 9, 10, 711, 1212, 1800, 1808, 1809, 1810, 1900, 1901, 1939]

    def test_windows_are_the_builders(self):
        got = run(f"out({json.dumps(self.YEARS)}.map((y) => [M.window(y, 10), M.window(y, 100)]));")
        self.assertEqual(got, [[list(window(y, 10)), list(window(y, 100))] for y in self.YEARS])

    def test_the_windows_cover_the_range_in_order(self):
        got = run("out([10, 100].map((s) => M.windows(s, doc.range)));")
        d = doc()
        for ws in got:
            self.assertLessEqual(ws[0][0], d["range"][0])
            self.assertGreaterEqual(ws[-1][1], d["range"][1])
            self.assertTrue(all(a[1] + 1 >= b[0] and a[0] < b[0] for a, b in zip(ws, ws[1:])))

    def test_the_decades_around_year_0_are_a_partition(self):
        got = run("out(M.windows(10, [-30, 30]));")
        self.assertEqual(got[0][0], -38)
        self.assertTrue(all(a[1] + 1 == b[0] for a, b in zip(got, got[1:])), got)
        self.assertIn([-8, 0], got)
        self.assertIn([1, 9], got)

    def test_the_neighbour_window_from_inside_and_outside_the_range(self):
        got = run("""
            const ws = M.windows(10, doc.range), last = ws.length - 1;
            out({ last, prev2026: M.neighbour(ws, 2026, -1), next2026: M.neighbour(ws, 2026, 1),
                  nextOld: M.neighbour(ws, -900, 1), prevFirst: M.neighbour(ws, ws[0][0], -1), next1808: M.neighbour(ws, 1808, 1),
                  y1810: ws[M.neighbour(ws, 1808, 1)][0] });
        """)
        self.assertEqual((got["prev2026"], got["next2026"]), (got["last"], -1))  # «previous» from the 2020s: the 1930s
        self.assertEqual((got["nextOld"], got["prevFirst"]), (0, -1))
        self.assertEqual(got["y1810"], 1810)

    def test_a_change_of_step_keeps_the_window(self):
        # Decade → every age → century or decade: the window you came from, not the middle of the whole range.
        got = run("""
            const all = M.window(0, M.ALL, doc.range);
            const kept = M.keptYear(1808, M.ALL, all);
            out({ decade: M.window(kept, 10), century: M.window(kept, 100),
                  fromDecade: M.window(M.keptYear(1800, 10, M.window(1800, 10)), 100) });
        """)
        self.assertEqual((got["decade"], got["century"], got["fromDecade"]), ([1800, 1809], [1801, 1900], [1801, 1900]))

    def test_every_age_gives_the_builders_per_hex_counts(self):
        got = run("const l = M.layer(P, owner.length, M.inWindow(P, M.window(0, M.ALL, doc.range))); out({ count: l.count, total: l.total });")
        d = doc()
        per = Counter(b["cell"] for b in d["battles"])
        self.assertEqual(got["total"], len(d["battles"]))
        self.assertEqual({c: v for c, v in enumerate(got["count"]) if v}, dict(per))
        self.assertEqual(max(per.values()), d["domain"][1])

    def test_the_list_is_in_date_order_and_the_default_window_is_the_busiest_decade(self):
        got = run("""
            const ws = M.windows(10, doc.range), counts = M.strip(P, ws);
            const best = ws[counts.indexOf(Math.max(...counts))];
            const w = M.window(1808, 10);
            out({ best, list: M.list(P, w), slow: doc.battles.map((b, k) => [b, k]).filter(([b]) => b.years[0] <= w[1] && b.years[1] >= w[0]).map(([, k]) => k) });
        """)
        d = doc()
        self.assertEqual(got["best"][0], d["default"]["anio"])
        self.assertEqual(got["list"], got["slow"])
        firsts = [d["battles"][k]["years"][0] for k in got["list"]]
        self.assertEqual(firsts, sorted(firsts))


# The extension on the stand-in app, with Spain's battles and lenses (the castles lens is the anchor).
APP = app_script("batallas", ["batallas", "personajes"]) + """
const shown = () => ({ hash: location.hash, entries: stack.length, mode: app.mode, lens: state.lens?.name ?? null,
                       window: dock?.querySelector('.tl-y')?.textContent ?? null });
"""


def drive(body: str):
    return run_app(APP + body)


@unittest.skipUnless(NODE, "node is not installed")
class BattlesLinkTest(unittest.TestCase):
    def test_opens_on_the_busiest_decade_and_leaves_the_defaults_out(self):
        got = drive("""
            await go('');
            setLens('batallas');
            await settle();
            const opened = shown();
            dock.querySelector('.tl-next').onclick();
            await settle();
            const next = shown();
            await back();
            out({ opened, next, backed: shown(), lens: lensById.get('batallas').group, castles: lensById.get('castles').group });
        """)
        d = doc()
        start = d["default"]["anio"]
        self.assertEqual(got["opened"]["hash"], "#lens=batallas")
        self.assertEqual(got["opened"]["window"], f"{start}–{start + 9}")
        self.assertEqual(got["opened"]["lens"], f"Batallas de {start}–{start + 9}")
        self.assertEqual(got["next"]["hash"], f"#lens=batallas&batallas_anio={start + 10}")
        self.assertEqual(got["backed"]["window"], f"{start}–{start + 9}")
        self.assertEqual(got["lens"], got["castles"])

    def test_a_link_with_a_century_and_every_age(self):
        got = drive("""
            await go('#lens=batallas&batallas_anio=1808&batallas_paso=100');
            const century = shown();
            await paste('#lens=batallas&batallas_paso=todas');
            const all = shown();
            await paste('#lens=batallas&batallas_anio=-200&batallas_paso=10');
            out({ century, all, bc: shown() });
        """)
        self.assertEqual((got["century"]["lens"], got["century"]["hash"]),
                         ("Batallas del siglo XIX", "#lens=batallas&batallas_anio=1801&batallas_paso=100"))
        self.assertEqual(got["all"]["lens"], "Batallas (todas)")
        self.assertEqual(got["all"]["hash"], "#lens=batallas&batallas_paso=todas")
        self.assertEqual(got["bc"]["window"], "209–200 a. C.")
        self.assertEqual(got["bc"]["hash"], "#lens=batallas&batallas_anio=-209")

    def test_a_pasted_century_link_and_the_century_chip_keep_the_19th_century(self):
        got = drive("""
            await go('#lens=batallas');
            await paste('#lens=batallas&batallas_anio=1808&batallas_paso=100');
            const pasted = shown();
            await paste('#lens=batallas&batallas_anio=1800');
            dock.querySelector('[data-step]');
            out({ pasted, sum: dock.querySelector('.tl-sum').textContent });
        """)
        self.assertEqual(got["pasted"]["lens"], "Batallas del siglo XIX")
        self.assertEqual(got["pasted"]["hash"], "#lens=batallas&batallas_anio=1801&batallas_paso=100")
        self.assertIn("en 1800–1809", got["sum"])

    def test_a_year_after_the_last_battle_opens_its_empty_decade(self):
        # The timeline links «Batallas de esta década» from 2026: the panel opens 2020–2029, empty, and says so.
        got = drive("""
            await go('#lens=batallas&batallas_anio=2026&batallas_paso=10');
            const opened = shown(), sum = dock.querySelector('.tl-sum').textContent, empty = lensById.get('batallas').null_label;
            const next = dock.querySelector('.tl-next').disabled, prevOff = dock.querySelector('.tl-prev').disabled;
            dock.querySelector('.tl-prev').onclick();
            await settle();
            out({ opened, sum, next, prevOff, prev: shown(), empty });
        """)
        self.assertEqual(got["opened"]["window"], "2020–2029")
        self.assertEqual(got["opened"]["hash"], "#lens=batallas&batallas_anio=2020")
        self.assertEqual(got["empty"], "Ninguna batalla en 2020–2029")
        self.assertTrue(got["sum"].startswith("0 batallas y asedios en 2020–2029"), got["sum"])
        self.assertEqual((got["next"], got["prevOff"]), (True, False))
        self.assertEqual(got["prev"]["window"], "1930–1939")

    def test_every_age_summary(self):
        got = drive("""
            await go('#lens=batallas&batallas_paso=todas');
            out(dock.querySelector('.tl-sum').textContent);
        """)
        self.assertEqual(got, f"{len(doc()['battles'])} batallas y asedios en todas las épocas.")

    def test_play_adds_no_history_entries(self):
        got = drive("""
            await go('#lens=batallas&batallas_anio=1808');
            const before = shown();
            globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
            dock.querySelector('.tl-play').onclick();
            await new Promise((r) => setTimeout(r, 1000));
            url.flush();
            const during = shown();
            dock.querySelector('.tl-play').onclick();
            await settle();
            out({ before, during, after: shown() });
        """)
        self.assertEqual(got["during"]["entries"], got["before"]["entries"])
        self.assertNotEqual(got["during"]["window"], got["before"]["window"])
        self.assertEqual(got["after"]["entries"], got["before"]["entries"] + 1)  # the pause writes where it stopped

    def test_the_cross_link_to_the_great_people(self):
        got = drive("""
            lensById.set('great_people_year', { id: 'great_people_year' });
            await go('#lens=batallas&batallas_anio=1808');
            out({ href: dock.querySelector('[data-who]').attrs?.href ?? dock.querySelector('[data-who]').href,
                  rows: dock.querySelector('.bt-list').innerHTML.includes('Bailén') });
        """)
        self.assertEqual(got["href"], "#lens=great_people_year&anio=1800")
        self.assertTrue(got["rows"])


@unittest.skipUnless(NODE, "node is not installed")
class TimelineToBattlesTest(unittest.TestCase):
    def test_the_timeline_links_to_the_battles_of_its_decade(self):
        script = app_script("timeline", ["personajes"]) + """
            lensById.set('batallas', { id: 'batallas' });
            await go('#lens=great_people_year&anio=1808');
            const a = dock.querySelector('[data-battles]');
            out({ href: a.attrs?.href ?? a.href, hidden: dock.querySelector(".tl-battles").hidden });
        """
        got = run_app(script)
        self.assertEqual(got["href"], "#lens=batallas&batallas_anio=1808&batallas_paso=10")
        self.assertFalse(got["hidden"])


if __name__ == "__main__":
    unittest.main()
