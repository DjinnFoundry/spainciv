"""web/js/app/data.js loadData in node, with a fetch that answers when the test says: a page that lists its data files
asks for a file and its language overlay at once (DECISIONS A307); without a list, the file first; a missing overlay
still leaves the file null through loadOnce, as before."""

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
        const {{ loadData, loadOnce, retryable }} = await import('./web/js/app/data.js');
        const out = (x) => console.log(JSON.stringify(x));
    """ + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
class RetryableTest(unittest.TestCase):
    def test_a_success_is_shared_and_kept(self):
        got = run("""
            let runs = 0;
            const load = retryable(async () => ++runs);
            const [a, b] = await Promise.all([load(), load()]);
            await load();
            out({ a, b, runs });
        """)
        self.assertEqual(got, {"a": 1, "b": 1, "runs": 1})

    def test_a_falsy_result_or_a_rejection_is_forgotten(self):
        got = run("""
            const results = [null, Promise.reject(new Error('down')), 'doc'];
            let runs = 0;
            const load = retryable(() => Promise.resolve(results[runs++]));
            const first = await load();
            const second = await load().catch((e) => e.message);
            const third = await load();
            await load();
            out({ first, second, third, runs });
        """)
        self.assertEqual(got, {"first": None, "second": "down", "third": "doc", "runs": 3})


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
