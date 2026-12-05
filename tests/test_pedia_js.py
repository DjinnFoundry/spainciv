"""The Almanac's «Fuentes» page (web/js/ui/pedia.js) in node: with Spain's sources.json, which leaves each source's
files to sources/files.json, it asks for that file the first time «Fuentes» opens (no other page asks), says it is
loading the list meanwhile, shows the files once they arrive and says so when they could not be loaded (DECISIONS
A306); with the files inline (the United States' shape) it asks for nothing. And «Sobre este mapa» gives the size of a
hex both ways on Spain's map. The Glossary quotes the airports' rule of infrastructure.json once it loads (A455)."""

import unittest

from pipeline.core.paths import ROOT
from tests import js_app
from tests.node_browser import BROWSER

DATA = ROOT / "sites" / "es" / "data"


def run(body: str):
    return js_app.run("""
        import { readFileSync } from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
        const world = read('world'), nation = read('nation'), sources = read('sources'), files = read('sources/files');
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
    def test_the_file_list_loads_when_the_sources_page_opens(self):
        got = run("""
            let asked = 0, arrive = null;
            const pedia = initPedia({ world, nation, sources, loadSourceFiles: () => (asked++, new Promise((r) => (arrive = r))) });
            pedia.open('Yields');
            pedia.close(); pedia.open();
            const before = asked;
            pedia.close();
            pedia.open('Sources');
            const loading = body();
            arrive(files);
            await tick();
            const loaded = body();
            pedia.close(); pedia.open('Sources');
            out({ before, asked, loading: [loading.includes('Cargando la lista de ficheros…'), loading.includes('<code>')],
                  loaded: [loaded.includes('Cargando'), (loaded.match(/<code>/g) || []).length], n: Object.values(files).flat().length });
        """)
        self.assertEqual(got["before"], 0)  # the other pages ask for nothing
        self.assertEqual(got["asked"], 1)  # once, however often it opens
        self.assertEqual(got["loading"], [True, False])
        self.assertEqual(got["loaded"], [False, got["n"]])

    def test_a_failed_load_says_so_and_is_asked_again_on_the_next_open(self):
        got = run("""
            let asked = 0;
            const pedia = initPedia({ world, sources, loadSourceFiles: () => (asked++, Promise.reject(new Error('offline'))) });
            pedia.open('Sources');
            await tick();
            const failed = body();
            const once = asked;
            pedia.close(); pedia.open('Sources');
            out({ once, asked, failed: [failed.includes('No se pudo cargar la lista de ficheros'), failed.includes('Cargando')],
                  again: [body().includes('Cargando'), body().includes('No se pudo')] });
        """)
        self.assertEqual(got, {"once": 1, "asked": 2, "failed": [True, False], "again": [True, False]})

    def test_inline_files_need_no_load(self):
        got = run("""
            const inline = sources.map(({ retrieved, ...s }) => ({ ...s, files: files[s.id] }));
            const pedia = initPedia({ world, sources: inline });
            pedia.open('Sources');
            out({ loading: body().includes('Cargando'), codes: (body().match(/<code>/g) || []).length, n: Object.values(files).flat().length });
        """)
        self.assertEqual(got["loading"], False)
        self.assertEqual(got["codes"], got["n"])



@unittest.skipUnless(js_app.NODE, "node is not installed")
class AboutPageTest(unittest.TestCase):
    def test_spain_gives_the_hex_both_sizes_and_the_us_keeps_its_text(self):
        # The welcome and the game say «hexágonos de 10 km» (side to side); the Almanac said only «11,5 km de vértice a
        # vértice», so a reader saw two sizes. It now gives both; the US map's text, with its one size, is unchanged.
        got = run("""
            const about = () => { const pedia = initPedia({ world, sources }); pedia.open('About this map'); const html = body(); pedia.close(); return html; };
            const es = about();
            const usWorld = JSON.parse(readFileSync('web/data/world.json', 'utf8'));
            setCountry({ country: { ...usWorld.country, id: 'us', lang: 'en', locale: 'en-US' } }, null);
            const pedia = initPedia({ world: usWorld, sources: [] }); pedia.open('About this map');
            out({ es, us: body() });
        """)
        self.assertIn("hexágonos de 10 km de lado a lado (11,5 km de\n      vértice a vértice)", got["es"])
        self.assertIn("hexes, each 50 km corner to corner.", got["us"])
        self.assertNotIn("side to side", got["us"])


@unittest.skipUnless(js_app.NODE, "node is not installed")
class GlossaryPageTest(unittest.TestCase):
    def test_hub_is_explained_with_the_maps_own_airport_rule(self):
        got = run("""
            const asked = [];
            let arrive = null;
            const pedia = initPedia({ world, nation, sources, loadData: (n) => (asked.push(n), new Promise((r) => (arrive = r))) });
            pedia.open('Yields');
            const before = asked.length;
            pedia.open('Glossary');
            const first = body();
            const infra = read('infrastructure');
            arrive(infra);
            await tick();
            out({ before, asked, first: [first.includes('Hub (aeropuertos)'), first.includes('En este mapa:')], loaded: body(),
                  rule: infra.rules.airports, vintage: infra.vintage.airports,
                  nav: els['pedia-nav'].innerHTML.includes('data-page="Glossary">Glosario<') });
        """)
        self.assertEqual(got["before"], 0)  # the other pages ask for nothing
        self.assertEqual(got["asked"], ["infrastructure"])
        self.assertEqual(got["first"], [True, False])
        self.assertIn(f"En este mapa: {got['rule']}", got["loaded"])
        self.assertIn(f"· {got['vintage']}</span>", got["loaded"])  # the vintage has its own parentheses («(final)»)
        self.assertIn("1 %", got["rule"])  # the classes' cut-offs come from the data, not from the tables
        self.assertTrue(got["nav"])


if __name__ == "__main__":
    unittest.main()
