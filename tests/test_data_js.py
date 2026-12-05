"""web/js/app/data.js loadData in node, with a fetch that answers when the test says: a page that lists its data files
asks for a file and its language overlay at once (DECISIONS A307), a lens file in data/lenses/ too though the list
names only the files at the top of data/ (A466); a file at the top that is not on the list is not asked for; without
a list, the file first; a missing overlay still leaves the file null through loadOnce, as before."""

import unittest

from tests import js_app


def run(body: str, listed: bool = True, lang: str = "en"):
    data = "data: ['lenses', 'sources']," if listed else ""
    return js_app.run(f"""
        globalThis.location = {{ hash: '#lang={lang}' }};
        const asked = [], pending = new Map();
        globalThis.fetch = (url) => new Promise((resolve) => {{ asked.push(url); pending.set(url, resolve); }});
        const answer = (url, status, body = {{}}) => pending.get(url)({{ ok: status === 200, status, json: async () => body }});
        const tick = () => new Promise((r) => setTimeout(r, 0));
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ id: 'es', langs: {{ es: 'es-ES', en: 'en-IE' }}, {data} }} }}, null);
        const {{ loadData, loadOnce, retrying }} = await import('./web/js/app/data.js');
        const out = (x) => console.log(JSON.stringify(x));
    """ + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
class RetryingTest(unittest.TestCase):
    def test_a_load_on_its_way_or_kept_is_shared(self):
        got = run("""
            let runs = 0;
            const load = retrying(async () => ++runs);
            const [a, b] = await Promise.all([load(), load()]);
            await load();
            out({ a, b, runs });
        """)
        self.assertEqual(got, {"a": 1, "b": 1, "runs": 1})

    def test_keeps_a_load_that_gave_something_and_forgets_one_that_failed(self):
        got = run("""
            const answers = [() => null, () => Promise.reject(new Error('offline')), () => undefined, () => ({ ok: 1 })];
            let calls = 0;
            const load = retrying(() => answers[calls++]());
            const same = load() === load();  // one load while it is on its way
            const got = [];
            for (let i = 0; i < 5; i++) got.push(await load().catch((e) => e.message));
            out({ same, got, calls });
        """)
        self.assertTrue(got["same"])
        self.assertEqual(got["got"], [None, "offline", None, {"ok": 1}, {"ok": 1}])
        self.assertEqual(got["calls"], 4)  # null, a rejection and undefined are asked again; an answer is kept

    def test_turns_a_load_that_throws_into_a_rejection_and_tries_again(self):
        got = run("""
            let calls = 0;
            const load = retrying(() => { if (!calls++) throw new Error('boom'); return 'ok'; });
            out({ first: await load().catch((e) => e.message), second: await load(), calls });
        """)
        self.assertEqual(got, {"first": "boom", "second": "ok", "calls": 2})


@unittest.skipUnless(js_app.NODE, "node is not installed")
class LoadDataTest(unittest.TestCase):
    def test_a_listed_file_and_its_overlay_are_asked_for_together(self):
        got = run("""
            const p = loadData('lenses');
            await tick();
            const both = [...asked];
            answer('data/lenses.en.json', 200, { name: 'Lenses' });
            answer('data/lenses.json', 200, { name: 'Lentes', n: 1 });
            out({ both, doc: await p });
        """)
        self.assertEqual(got["both"], ["data/lenses.json", "data/lenses.en.json"])
        self.assertEqual(got["doc"], {"name": "Lenses", "n": 1})

    def test_a_lens_file_and_its_overlay_are_asked_for_together(self):
        got = run("""
            const p = loadData('lenses/food');
            await tick();
            const both = [...asked];
            answer('data/lenses/food.en.json', 200, { names: { 1: 'Cheese' } });
            answer('data/lenses/food.json', 200, { values: [0, 1], names: ['Vino', 'Queso'] });
            out({ both, doc: await p });
        """)
        self.assertEqual(got["both"], ["data/lenses/food.json", "data/lenses/food.en.json"])
        self.assertEqual(got["doc"], {"values": [0, 1], "names": ["Vino", "Cheese"]})

    def test_a_file_off_the_list_is_not_asked_for(self):
        got = run("""
            const err = await loadData('counties').catch((e) => e.message);
            out({ err, asked });
        """)
        self.assertEqual(got, {"err": "data/counties.json: not in this map", "asked": []})

    def test_without_a_list_the_file_comes_first(self):
        got = run("""
            const p = loadData('lenses');
            await tick();
            const first = [...asked];
            answer('data/lenses.json', 200, { name: 'Lentes' });
            await tick();
            const then = [...asked];
            answer('data/lenses.en.json', 200, { name: 'Lenses' });
            out({ first, then, doc: await p });
        """, listed=False)
        self.assertEqual(got["first"], ["data/lenses.json"])
        self.assertEqual(got["then"], ["data/lenses.json", "data/lenses.en.json"])
        self.assertEqual(got["doc"], {"name": "Lenses"})

    def test_a_missing_overlay_leaves_the_file_null(self):
        got = run("""
            const load = loadOnce(loadData);
            const p = load('sources');
            await tick();
            answer('data/sources.en.json', 404);
            answer('data/sources.json', 200, { ok: 1 });
            const first = await p;
            const again = await load('sources');
            out({ first, again, asked: asked.length });
        """)
        self.assertEqual(got, {"first": None, "again": None, "asked": 2})  # a 404 is remembered, not asked again

    def test_the_data_s_own_language_has_no_overlay(self):
        got = run("""
            const p = loadData('lenses');
            await tick();
            answer('data/lenses.json', 200, { name: 'Lentes' });
            out({ asked, doc: await p });
        """, lang="es")
        self.assertEqual(got, {"asked": ["data/lenses.json"], "doc": {"name": "Lentes"}})


if __name__ == "__main__":
    unittest.main()
