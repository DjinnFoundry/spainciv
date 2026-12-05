"""Lens values that load the first time something needs them (web/js/app/lensValues.js, DECISIONS A178-A180): the
accessor fetches each lens file once however many ask, in parallel for a list, spreads a values_by state lens, keeps
an extension's own values and tries a failed file again; the lens switch keeps the lens on the map until the new one's
values are in, and a link that names a lazy lens keeps naming it while it loads (app/api.js createHashState). Run with
node; skipped without it."""

import json
import unittest

from pipeline.build import node_site
from pipeline.core.paths import ROOT
from tests.js_app import NODE, run
from tests.node_browser import BROWSER

# A delayed fetch the script resolves by hand: `files` are the lens files, `asked` every path fetched in order and
# `release(path)` (or `releaseAll()`) answers the requests waiting for it.
FAKE = """
const { createLensValues, createLensSwitch, valuesReady, spreadByState } = await import('./web/js/app/lensValues.js');
const files = {
  'lenses/income': { values: [10, 20, null, 40] },
  'lenses/votes': { values: [7, 9] },
  'lenses/museums': { values: [1, 0, null, 2], labels: [[0], null, null, [1, 0]], names: ['Prado', 'Thyssen'] },
};
const asked = [], waiting = [], warned = [];
const fetchJSON = (path) => new Promise((ok, fail) => {
  asked.push(path);
  waiting.push({ path, go: () => (files[path] ? ok(JSON.parse(JSON.stringify(files[path]))) : fail(new Error('HTTP 404'))) });
});
const release = (path) => { for (const w of waiting.filter((x) => x.path === path)) { w.go(); waiting.splice(waiting.indexOf(w), 1); } };
const releaseAll = () => { while (waiting.length) waiting.shift().go(); };
const tick = () => new Promise((r) => setTimeout(r, 0));
const lens = (id, extra = {}) => ({ id, values_from: `lenses/${id}`, ...extra });
const owner = [0, 1, -1, 1];
const make = (list) => {
  const byId = new Map(list.map((l) => [l.id, l]));
  return createLensValues({ fetchJSON, owner, byId: (id) => byId.get(id), warn: (m) => warned.push(m) });
};
const out = (x) => console.log(JSON.stringify(x));
"""


def js(body: str):
    return run(FAKE + body)


@unittest.skipUnless(NODE, "node is not installed")
class LensValuesTest(unittest.TestCase):
    def test_a_file_is_fetched_once_for_callers_at_the_same_time_and_after(self):
        got = js("""
            const income = lens('income'), values = make([income]);
            const a = values('income'), b = values(income);
            await tick();
            const before = { asked: [...asked], has: valuesReady(income) };
            release('lenses/income');
            const [va, vb] = await Promise.all([a, b]);
            const vc = await values('income');
            out({ before, asked, same: va === vb && vb === vc && vc === income.values, values: income.values });
        """)
        self.assertEqual(got["before"], {"asked": ["lenses/income"], "has": False})
        self.assertEqual(got["asked"], ["lenses/income"])  # the second and third callers fetch nothing
        self.assertTrue(got["same"])
        self.assertEqual(got["values"], [10, 20, None, 40])

    def test_a_list_is_fetched_in_parallel(self):
        got = js("""
            const income = lens('income'), votes = lens('votes', { values_by: 'state' }), values = make([income, votes]);
            const all = values(['income', 'votes', 'nowhere']);
            await tick();
            const started = [...asked].sort();
            release('lenses/votes');
            release('lenses/income');
            out({ started, got: await all });
        """)
        # both requests are out before either answers; an unknown lens is null
        self.assertEqual(got["started"], ["lenses/income", "lenses/votes"])
        # values_by state: one value per province, spread over its hexes through owner (null off the map)
        self.assertEqual(got["got"], [[10, 20, None, 40], [7, 9, None, 9], None])

    def test_a_file_with_labels_and_names_sets_them_with_the_values(self):
        """The tooltip lines of a lazy lens and the names they index arrive together with its values (A466)."""
        got = js("""
            const museums = lens('museums'), values = make([museums]);
            const before = [museums.labels ?? null, museums.names ?? null];
            const p = values('museums');
            await tick();
            releaseAll();
            await p;
            out({ before, values: museums.values, labels: museums.labels, names: museums.names });
        """)
        self.assertEqual(got, {"before": [None, None], "values": [1, 0, None, 2], "labels": [[0], None, None, [1, 0]],
                               "names": ["Prado", "Thyssen"]})

    def test_a_lens_with_its_values_resolves_at_once(self):
        got = js("""
            const eager = { id: 'density', values: [1, 2] }, built = { id: 'sun', values: [3] }, values = make([eager]);
            out({ eager: await values('density'), built: await values(built), terrain: valuesReady(null), asked });
        """)
        self.assertEqual(got, {"eager": [1, 2], "built": [3], "terrain": True, "asked": []})

    def test_a_failed_file_resolves_null_and_is_tried_again(self):
        got = js("""
            const gone = lens('gone'), values = make([gone]);
            const first = values(gone);
            await tick();
            releaseAll();
            const a = await first;
            files['lenses/gone'] = { values: [5] };
            const second = values(gone);
            await tick();
            releaseAll();
            out({ a, b: await second, asked, warned: warned.length });
        """)
        self.assertEqual(got, {"a": None, "b": [5], "asked": ["lenses/gone", "lenses/gone"], "warned": 1})

    def test_values_an_extension_put_meanwhile_stay(self):
        got = js("""
            const income = lens('income'), values = make([income]);
            const p = values(income);
            income.values = [1, 1, 1, 1]; // a month, a surname: set before the file came
            await tick();
            releaseAll();
            out(await p);
        """)
        self.assertEqual(got, [1, 1, 1, 1])

    def test_spread_by_state(self):
        self.assertEqual(js("out(spreadByState([5, 6], [1, -1, 0, 1]))"), [6, None, 5, 6])


SWITCH = """
const shownLog = [], loadingLog = [], failedLog = [];
let shown = null;
const makeSwitch = (values) => createLensSwitch({
  values, shown: () => shown, show: (l) => { shown = l; shownLog.push(l?.id ?? null); },
  loading: (l) => loadingLog.push(l?.id ?? null), failed: (l) => failedLog.push(l.id),
});
"""


@unittest.skipUnless(NODE, "node is not installed")
class LensSwitchTest(unittest.TestCase):
    def test_the_map_keeps_its_lens_until_the_new_values_are_in(self):
        got = js(SWITCH + """
            const density = { id: 'density', values: [1, 1, 1, 1] }, income = lens('income');
            const sw = makeSwitch(make([density, income]));
            sw.set(density);
            const p = sw.set(income);
            await tick();
            const during = { shown: shown.id, current: sw.current().id, loading: sw.loading?.id };
            releaseAll();
            const done = await p;
            out({ during, done: done.id, shownLog, loadingLog, loadingAfter: sw.loading });
        """)
        self.assertEqual(got["during"], {"shown": "density", "current": "income", "loading": "income"})
        self.assertEqual(got["done"], "income")
        self.assertEqual(got["shownLog"], ["density", "income"])  # never a lens without its values
        self.assertEqual(got["loadingLog"], ["income", None])
        self.assertIsNone(got["loadingAfter"])

    def test_a_later_pick_wins_over_a_lens_still_loading(self):
        got = js(SWITCH + """
            const density = { id: 'density', values: [1] }, income = lens('income'), votes = lens('votes');
            const sw = makeSwitch(make([density, income, votes]));
            const a = sw.set(income);
            const b = sw.set(votes);
            const c = sw.set(density); // an eager lens: at once, and the others never show
            await tick();
            releaseAll();
            const [ra, rb, rc] = await Promise.all([a, b, c]);
            out({ shownLog, ra: ra.id, rb: rb.id, rc: rc.id, loading: sw.loading });
        """)
        self.assertEqual(got["shownLog"], ["density"])
        self.assertEqual([got["ra"], got["rb"], got["rc"]], ["density"] * 3)
        self.assertIsNone(got["loading"])

    def test_asking_again_for_the_lens_on_its_way_waits_for_the_same_load(self):
        got = js(SWITCH + """
            const income = lens('income'), sw = makeSwitch(make([income]));
            const a = sw.set(income), b = sw.request(income), c = sw.set(income);
            await tick();
            releaseAll();
            await Promise.all([a, b, c]);
            out({ same: a === b && b === c, asked, shownLog, again: (await sw.request(income)).id, shownAfter: shownLog.length });
        """)
        self.assertTrue(got["same"])
        self.assertEqual(got["asked"], ["lenses/income"])
        self.assertEqual(got["shownLog"], ["income"])
        self.assertEqual((got["again"], got["shownAfter"]), ("income", 1))  # request of the shown lens: nothing to do

    def test_a_lens_whose_values_fail_leaves_the_map_as_it_was(self):
        got = js(SWITCH + """
            const density = { id: 'density', values: [1] }, gone = lens('gone');
            const sw = makeSwitch(make([density, gone]));
            sw.set(density);
            const p = sw.set(gone);
            await tick();
            releaseAll();
            out({ result: (await p).id, shownLog, failedLog, current: sw.current().id });
        """)
        self.assertEqual(got, {"result": "density", "shownLog": ["density"], "failedLog": ["gone"], "current": "density"})


@unittest.skipUnless(NODE, "node is not installed")
class LazyLensLinkTest(unittest.TestCase):
    """A link that opens a lens whose values load from a file: the hash keeps the lens while it loads (a camera write
    meanwhile must not drop it), and the map shows it once they are in."""

    def test_hash_restore_of_a_lazy_lens(self):
        got = run(BROWSER + FAKE + SWITCH + """
            const { createHashState } = await import('./web/js/app/api.js');
            const income = lens('income'), byId = new Map([['income', income]]);
            const sw = makeSwitch(make([income]));
            let cam = 0;
            const url = createHashState({
              knows: (id) => byId.has(id),
              read: () => ({ lens: sw.current()?.id, at: cam ? [cam, cam, 0] : null }),
              apply(p) { const l = p.lens ? byId.get(p.lens) : null; if (l !== sw.current()) sw.set(l); },
            });
            location.hash = '#lens=income';
            url.applyCurrent(true);
            url.settle();
            cam = 5; // the visitor pans while the file loads: the URL is written again
            url.schedule();
            url.flush();
            const during = { hash: location.hash, shown: shown?.id ?? null };
            await tick();
            releaseAll();
            await tick();
            url.flush();
            out({ during, hash: location.hash, shown: shown?.id, values: income.values });
        """)
        self.assertIn("lens=income", got["during"]["hash"])
        self.assertIsNone(got["during"]["shown"])  # the terrain stays until the values are in
        self.assertIn("lens=income", got["hash"])
        self.assertEqual(got["shown"], "income")
        self.assertEqual(got["values"], [10, 20, None, 40])


@unittest.skipUnless(NODE, "node is not installed")
class BuiltNamesTest(unittest.TestCase):
    """Spain's built data: a lazy lens's names come with its values, in the page's language, through the lens file's
    overlay (A466), on the map (main.js) and in node_site, which the game tests and spain_partida_mejor use."""

    def test_the_english_page_gets_the_english_names_of_a_lens_file(self):
        en = json.loads((node_site.ES_DATA / "lenses" / "food.en.json").read_text())["names"]
        k = int(next(iter(en)))
        body = "await lensValues(['food']); const l = lenses.get('food'); out([l.names.length, l.names[%d]]);" % k
        es_n, es_name = node_site.run(body, "es")
        en_n, en_name = node_site.run(body, "en")
        self.assertEqual(es_n, en_n)
        self.assertEqual(en_name, en[str(k)])
        self.assertNotEqual(es_name, en_name)

    def test_the_map_loads_lens_files_with_their_overlay(self):
        src = (ROOT / "web" / "js" / "main.js").read_text(encoding="utf-8")
        self.assertIn("createLensValues({ fetchJSON: loadJSON,", src)  # loadJSON: app/data.js loadData


if __name__ == "__main__":
    unittest.main()
