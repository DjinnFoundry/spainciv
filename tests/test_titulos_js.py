"""The noble titles lenses in the browser (web/js/ext/titulos): model.js on Spain's titulos.json (the per-hex layers
against the file, the tooltip lines in both languages, the search and the slugs), and index.js driven in node on the
stand-in app of tests/js_app.py (the link to one title, the lens switch, a title flown to). Run with node; skipped
without it."""

import json
import unittest
from collections import Counter, defaultdict

from pipeline.core.paths import ROOT
from tests.js_app import NODE, app_script, run as run_app

DATA = ROOT / "sites" / "es" / "data"
PRELUDE = """
import { readFileSync } from 'node:fs';
const M = await import('./web/js/ext/titulos/model.js');
const doc = JSON.parse(readFileSync('sites/es/data/titulos.json', 'utf8'));
const owner = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).owner;
const out = (x) => console.log(JSON.stringify(x));
const { setCountry } = await import('./web/js/app/country.js');
const { t } = await import('./web/js/i18n.js');
const speak = (lang) => setCountry({ country: { id: 'es', lang, locale: lang === 'es' ? 'es-ES' : 'en-GB' } }, null);
"""


def doc():
    return json.loads((DATA / "titulos.json").read_text())


def run(body: str):
    return run_app(PRELUDE + body)


@unittest.skipUnless(NODE and (DATA / "titulos.json").exists(), "node is not installed or titulos.json not built")
class ModelTest(unittest.TestCase):
    def test_the_layers_are_the_files_titles_per_hex(self):
        got = run("const l = M.layers(doc.titles, owner.length); out({ count: l.count, last: l.last, labels: l.labels, "
                  "domain: M.countDomain(l.count), years: M.yearDomain(doc) });")
        d = doc()
        per, last = Counter(x["cell"] for x in d["titles"]), defaultdict(int)
        for x in d["titles"]:
            last[x["cell"]] = max(last[x["cell"]], int(x["cartas"][-1][0][:4]))
        self.assertEqual({c: v for c, v in enumerate(got["count"]) if v is not None}, dict(per))
        self.assertEqual({c: v for c, v in enumerate(got["last"]) if v is not None}, dict(last))
        self.assertEqual(got["domain"], [1, max(per.values())])
        self.assertEqual(got["years"], [1960, int(d["window"]["to"][:4])])
        self.assertTrue(all(sorted(ks) == ks for ks in got["labels"] if ks))  # file order: most cartas first

    def test_tooltip_lines_in_both_languages(self):
        got = run("""
            const x = { name: 'Marquesado de Ariza', municipality: 'Ariza', cartas: [['1962-01-16', 'A', 'sucesion'], ['2019-05-10', 'B', 'cesion']] };
            const one = { name: 'Condado de Cheste', municipality: 'Cheste', cartas: [['1970-01-01', 'C', 'sucesion']] };
            speak('es');
            const es = [M.tipLine(x, t), M.tipLine(one, t)], more = M.tipLines(Array(9).fill(x), [0, 1, 2, 3, 4, 5, 6, 7, 8], t);
            speak('en');
            out({ es, more, en: [M.tipLine({ ...x, name: 'Marquessate of Ariza' }, t)] });
        """)
        self.assertEqual(got["es"], ["Marquesado de Ariza (Ariza): 2 cartas de sucesión desde 1960; la última, publicada "
                                     "en el BOE en 2019.",
                                     "Condado de Cheste (Cheste): 1 carta de sucesión, publicada en el BOE en 1970."])
        self.assertEqual(got["en"], ["Marquessate of Ariza (Ariza): 2 letters of succession since 1960; the latest "
                                     "published in the BOE in 2019."])
        self.assertEqual(len(got["more"]), 7)
        self.assertEqual(got["more"][-1], "y 3 títulos más")

    def test_search_slugs_and_the_boe_link(self):
        got = run("""
            const k = doc.titles.findIndex((x) => x.municipality === 'Cheste');
            out({ k, byName: M.search(doc.titles, 'cheste'), accents: M.search(doc.titles, 'BÉTERA'),
                  slug: M.bySlug(doc.titles).get(doc.titles[k].slug), all: M.search(doc.titles, '').length,
                  url: M.boeUrl('BOE-A-2019-1'), bars: M.bars({ 1961: 2, 1960: 1 }) });
        """)
        self.assertIn(got["k"], got["byName"])
        self.assertEqual(got["slug"], got["k"])
        self.assertTrue(got["accents"])
        self.assertEqual(got["all"], len(doc()["titles"]))
        self.assertEqual(got["url"], "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2019-1")
        self.assertEqual(got["bars"], [[1960, 1], [1961, 2]])

    def test_the_search_matches_the_start_of_a_word(self):
        got = run("""
            const titles = [{ name: 'Marquesado de Grijalba', municipality: 'Grijalba' },
                            { name: 'Condado de Alba de Yeltes', municipality: 'Alba de Yeltes' },
                            { name: 'Ducado de Montalbán', municipality: 'Montalbán' }];
            out({ alba: M.search(titles, 'alba'), two: M.search(titles, 'alba yel'), inside: M.search(titles, 'jalba') });
        """)
        self.assertEqual(got, {"alba": [1], "two": [1], "inside": []})

    def test_slugs_are_unique_and_no_person_is_in_the_file(self):
        d = doc()
        self.assertEqual(len({x["slug"] for x in d["titles"]}), len(d["titles"]))
        text = (DATA / "titulos.json").read_text() + (DATA / "titulos.en.json").read_text()
        self.assertNotIn("a favor", text)
        self.assertNotIn("doña", text)


# The extension on the stand-in app, with Spain's lenses (the battles lens is the anchor).
APP = app_script("titulos", ["titulos", "batallas"]) + """
const shown = () => ({ hash: location.hash, mode: app.mode, lens: state.lens?.id ?? null, highlight: state.highlight ? [...state.highlight.cells] : null });
"""


@unittest.skipUnless(NODE and (DATA / "titulos.json").exists(), "node is not installed or titulos.json not built")
class PanelTest(unittest.TestCase):
    def test_a_link_to_one_title_opens_the_panel_and_flies_to_its_hex(self):
        d = doc()
        x = next(x for x in d["titles"] if x["municipality"] == "Cheste")
        got = run_app(APP + f"""
            await go('#lens=titulos&titulo={x["slug"]}');
            const opened = shown();
            const l = lensById.get('titulos');
            out({{ opened, values: l.values.filter((v) => v != null).length, tip: l.tip({x["cell"]}),
                   order: lensById.get('batallas') ? [...lensById.keys()].indexOf('titulos') > [...lensById.keys()].indexOf('batallas') : null }});
        """)
        self.assertEqual(got["opened"]["mode"], "titulos")
        self.assertEqual(got["opened"]["lens"], "titulos")
        self.assertEqual(got["opened"]["highlight"], [x["cell"]])
        self.assertIn(f"titulo={x['slug']}", got["opened"]["hash"])
        self.assertEqual(got["values"], len({t["cell"] for t in d["titles"]}))
        self.assertTrue(any(line.startswith(f"{x['name']} ({x['municipality']}):") for line in got["tip"]), got["tip"])

    def test_the_latest_succession_lens_and_an_unknown_title(self):
        got = run_app(APP + """
            await go('#lens=titulos_ultima');
            const last = shown(), l = lensById.get('titulos_ultima');
            await paste('#lens=titulos&titulo=no-such-title');
            out({ last, domain: l.domain, format: l.format, after: shown() });
        """)
        self.assertEqual((got["last"]["mode"], got["last"]["lens"]), ("titulos", "titulos_ultima"))
        self.assertEqual(got["domain"], [1960, int(doc()["window"]["to"][:4])])
        self.assertEqual(got["format"], "year")
        self.assertEqual(got["after"]["lens"], "titulos")
        self.assertNotIn("no-such-title", got["after"]["hash"])

    def test_off_on_a_map_without_the_file(self):
        script = app_script("titulos", ["batallas"]) + """
            await go('');
            out(lensById.has('titulos'));
        """
        self.assertFalse(run_app(script))


if __name__ == "__main__":
    unittest.main()
