"""web/js/app/stale.js in node (DECISIONS A480): a tab left open across a deploy asks for hashed names the site no
longer has; a failed dynamic import or a hashed data file's 404 reloads the page once, when the served page loads
another main.js, and never offline, on the same version or twice for the same page."""

import re
import unittest

from pipeline.core.paths import WEB
from tests import js_app

OLD, NEW = "a/js/main.0123456789.js", "a/js/main.abcdef0123.js"

# A browser whose page loads OLD: `served` is the page the server gives now (null: offline), `stored` what the tab's
# sessionStorage holds (null: no storage at all). `reloads` counts location.reload(), `asked` the URLs fetched.
BROWSER = """
const env = (served, stored = {}, extra = {}) => {
  const e = { reloads: 0, asked: [] };
  e.document = { querySelector: (sel) => sel === 'script[type="module"][src]' ? { getAttribute: () => OLD } : null };
  e.location = { href: 'https://spainciv.example/#lens=density', reload: () => { e.reloads++; } };
  e.fetch = async (url, opts) => {
    e.asked.push([url, opts?.cache ?? null]);
    if (extra.data && url.startsWith('a/data/')) return { ok: false, status: 404 };
    if (served === null) throw new TypeError('Failed to fetch');
    return { ok: true, status: 200, text: async () => `<html><head><link rel="stylesheet" href="a/css/style.1.css"></head>`
      + `<body><script type="module" src="${served}"></script></body></html>` };
  };
  e.sessionStorage = stored === null
    ? { getItem: () => { throw new Error('denied'); }, setItem: () => { throw new Error('denied'); } }
    : { getItem: (k) => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; } };
  e.stored = stored;
  return e;
};
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    return js_app.run(f"const OLD = {OLD!r}, NEW = {NEW!r};\n" + BROWSER
                      + "const S = await import('./web/js/app/stale.js');\n" + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
class RecoverTest(unittest.TestCase):
    def test_a_new_deploy_reloads_once_per_version(self):
        got = run("""
            const stored = {};
            const e = env(NEW, stored);
            const first = await S.recover(e), again = await S.recover(e);
            out({ first, again, reloads: e.reloads, asked: e.asked, stored });
        """)
        self.assertEqual((got["first"], got["again"], got["reloads"]), (True, False, 1))
        # The page itself, past the cache; the guard keeps the main.js of the page that reloaded.
        self.assertEqual(got["asked"][0], ["https://spainciv.example/", "no-store"])
        self.assertEqual(got["stored"], {"stale-reload": OLD})

    def test_after_the_reload_a_later_deploy_recovers_again(self):
        # The tab reloaded from OLD; it now runs another version, whose own names a later deploy removes.
        got = run("""
            const e = env('a/js/main.ffffffffff.js', { 'stale-reload': 'a/js/main.9999999999.js' });
            out({ reloaded: await S.recover(e), reloads: e.reloads });
        """)
        self.assertEqual(got, {"reloaded": True, "reloads": 1})

    def test_nothing_happens_offline_on_the_same_version_or_without_storage(self):
        got = run("""
            const cases = { offline: env(null), same: env(OLD), noStorage: env(NEW, null),
                            noPage: { ...env(NEW), document: undefined } };
            const res = {};
            for (const [k, e] of Object.entries(cases)) res[k] = [await S.recover(e), e.reloads];
            out(res);
        """)
        for case, (reloaded, reloads) in got.items():
            self.assertEqual((reloaded, reloads), (False, 0), case)

    def test_failures_at_once_share_one_check(self):
        got = run("""
            const e = env(NEW);
            const all = await Promise.all([S.recover(e), S.recover(e), S.recover(e)]);
            out({ all, asked: e.asked.length, reloads: e.reloads });
        """)
        self.assertEqual(got, {"all": [True, True, True], "asked": 1, "reloads": 1})

    def test_main_of_reads_the_module_script_in_either_attribute_order(self):
        got = run("""
            out([S.mainOf('<script type="module" src="a/js/main.1.js"></script>'),
                 S.mainOf('<script src="js/main.js" type="module"></script>'),
                 S.mainOf('<script src="x.js"></script>'), S.mainOf(null)]);
        """)
        self.assertEqual(got, ["a/js/main.1.js", "js/main.js", None, None])


@unittest.skipUnless(js_app.NODE, "node is not installed")
class CallersTest(unittest.TestCase):
    """The two ways a stale tab meets a removed name: data.js's hashed URLs and a dynamic import."""

    def browser(self, body: str):
        return js_app.run(f"const OLD = {OLD!r}, NEW = {NEW!r};\n" + BROWSER + """
            const e = env(NEW, {}, { data: true });
            Object.assign(globalThis, { document: e.document, fetch: e.fetch, sessionStorage: e.sessionStorage });
            Object.defineProperty(globalThis, 'location', { value: e.location, configurable: true });
            const { setCountry } = await import('./web/js/app/country.js');
            setCountry({ country: { id: 'es', data: ['world', 'lenses'] } }, null);
        """ + body)

    def test_a_hashed_data_file_gone_reloads_and_still_fails(self):
        got = self.browser("""
            const page = JSON.stringify({ data_hashes: { world: '1111111111' } });
            setCountry({ country: { id: 'es', data: ['world', 'lenses'] } },
                       { getElementById: (id) => id === 'country-page' ? { textContent: page } : null });
            const { loadData } = await import('./web/js/app/data.js');
            const err = await loadData('world').then(() => null, (x) => x.message);
            out({ err, reloads: e.reloads, asked: e.asked.map(([u]) => u) });
        """)
        self.assertEqual(got["err"], "data/world.json: HTTP 404")
        self.assertEqual(got["reloads"], 1)
        self.assertEqual(got["asked"], ["a/data/world.1111111111.json", "https://spainciv.example/"])

    def test_an_unhashed_404_is_a_missing_file_and_reloads_nothing(self):
        got = self.browser("""
            globalThis.fetch = async (url) => { e.asked.push([url]); return { ok: false, status: 404 }; };
            const { loadData } = await import('./web/js/app/data.js');
            const err = await loadData('world').then(() => null, (x) => x.message);
            out({ err, reloads: e.reloads, asked: e.asked.map(([u]) => u) });
        """)
        self.assertEqual(got, {"err": "data/world.json: HTTP 404", "reloads": 0, "asked": ["data/world.json"]})

    def test_a_failed_import_reloads_and_its_failure_goes_on(self):
        got = self.browser("""
            const { fresh } = await import('./web/js/app/stale.js');
            const err = await fresh(import('./web/js/ext/gone/index.js')).then(() => null, (x) => x.code || x.name);
            const ok = await fresh(import('./web/js/app/stale.js')).then((m) => typeof m.fresh);
            out({ err, ok, reloads: e.reloads });
        """)
        self.assertEqual(got, {"err": "ERR_MODULE_NOT_FOUND", "ok": "function", "reloads": 1})

    def test_an_extension_that_cannot_load_reloads_a_stale_page(self):
        got = self.browser("""
            console.info = () => {};
            const { installExtensions } = await import('./web/js/ext/index.js');
            const installed = await installExtensions({}, ['./gone/index.js']);
            out({ installed, reloads: e.reloads });
        """)
        self.assertEqual(got, {"installed": [], "reloads": 1})


class EveryImportTest(unittest.TestCase):
    def test_every_dynamic_import_goes_through_fresh(self):
        """A lazy module the stale check does not see would leave a tab open across a deploy with a panel that never
        loads (A480): each import() of web/js is wrapped in fresh()."""
        call = re.compile(r"(?<![\w.])import\(")
        bare = []
        for f in sorted(WEB.glob("js/**/*.js")):
            if f.as_posix().endswith("js/app/stale.js"):
                continue
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("//", 1)[0]
                if line.lstrip().startswith("*"):
                    continue
                for m in call.finditer(code):
                    if not code[:m.start()].endswith("fresh("):
                        bare.append(f"{f.relative_to(WEB)}:{n}")
        self.assertEqual(bare, [])
        self.assertGreater(sum("fresh(import(" in f.read_text(encoding="utf-8") for f in WEB.glob("js/**/*.js")), 5)


if __name__ == "__main__":
    unittest.main()
