"""The Almanac's «Fuentes» page (web/js/ui/pedia.js) in node: with Spain's sources.json, which leaves each source's
files to sources/files.json, it asks for that file the first time it opens, says it is loading the list meanwhile and
shows the files once they arrive (DECISIONS A306); with the files inline (the United States' shape) it asks for
nothing."""

import unittest

from pipeline.core.paths import ROOT
from tests import js_app
from tests.node_browser import BROWSER

DATA = ROOT / "sites" / "es" / "data"


def run(body: str):
    return js_app.run("""
        import { readFileSync } from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
        const world = read('world'), sources = read('sources'), files = read('sources/files');
        const { setCountry } = await import('./web/js/app/country.js');
        setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES' } }, null);
    """ + BROWSER + """
        const els = { pedia: node(), 'pedia-nav': node(), 'pedia-body': node() };
        els.pedia.hidden = true;
        els['pedia-nav'].querySelector = () => ({ focus() {} });
        Object.assign(document, { getElementById: (id) => els[id], activeElement: null, contains: () => false });
        const { initPedia } = await import('./web/js/ui/pedia.js');
        const body = () => els['pedia-body'].innerHTML;
        const tick = () => new Promise((r) => setTimeout(r, 0));
        const out = (x) => console.log(JSON.stringify(x));
    """ + body)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "sources" / "files.json").exists(), "Spain's data is not built")
class SourcesPageTest(unittest.TestCase):
    def test_the_file_list_loads_when_the_almanac_opens(self):
        got = run("""
            let asked = 0, arrive = null;
            const pedia = initPedia({ world, sources, loadSourceFiles: () => (asked++, new Promise((r) => (arrive = r))) });
            const before = asked;
            pedia.open('Sources');
            const loading = body();
            arrive(files);
            await tick();
            const loaded = body();
            pedia.close(); pedia.open('Sources');
            out({ before, asked, loading: [loading.includes('Cargando la lista de ficheros…'), loading.includes('<code>')],
                  loaded: [loaded.includes('Cargando'), (loaded.match(/<code>/g) || []).length], n: Object.values(files).flat().length });
        """)
        self.assertEqual(got["before"], 0)  # nothing before the first open
        self.assertEqual(got["asked"], 1)  # once, however often it opens
        self.assertEqual(got["loading"], [True, False])
        self.assertEqual(got["loaded"], [False, got["n"]])

    def test_a_failed_load_is_asked_again_on_the_next_open(self):
        got = run("""
            let asked = 0;
            const pedia = initPedia({ world, sources, loadSourceFiles: () => (asked++, Promise.reject(new Error('offline'))) });
            pedia.open('Sources');
            await tick();
            pedia.close(); pedia.open('Sources');
            out({ asked, loading: body().includes('Cargando') });
        """)
        self.assertEqual(got, {"asked": 2, "loading": True})

    def test_inline_files_need_no_load(self):
        got = run("""
            const inline = sources.map(({ retrieved, ...s }) => ({ ...s, files: files[s.id] }));
            const pedia = initPedia({ world, sources: inline });
            pedia.open('Sources');
            out({ loading: body().includes('Cargando'), codes: (body().match(/<code>/g) || []).length, n: Object.values(files).flat().length });
        """)
        self.assertEqual(got["loading"], False)
        self.assertEqual(got["codes"], got["n"])


if __name__ == "__main__":
    unittest.main()
