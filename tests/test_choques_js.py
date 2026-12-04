"""The lens and panel «Choques con animales» in the browser (web/js/ext/choques, DECISIONS A391-A393) on Spain's
choques_animales.json: the model's counts against the file (every crash in the strips, the placed ones on the map,
Cataluña and the País Vasco null), the scale, the roads, a hex's tooltip, the link that opens it with a filter and
repaints once, and every line of the panel held to the web's game-copy rules (A128, A129) in both languages. Run with
node; skipped without it."""

import html
import json
import re
import unittest
from collections import Counter

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"
FILE = DATA / "choques_animales.json"


def model(body: str, lang: str = "es"):
    """Run `body` with M (model.js), doc (the file in `lang`) and owner in scope; it ends with out(...)."""
    locale = "es-ES" if lang == "es" else "en-IE"
    script = f"""
        import {{ readFileSync }} from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`sites/es/data/${{n}}.json`, 'utf8'));
        const world = read('world');
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}' }} }}, null);
        const {{ overlay }} = await import('./web/js/app/data.js');
        const M = await import('./web/js/ext/choques/model.js');
        const doc = '{lang}' === 'es' ? read('choques_animales') : overlay(read('choques_animales'), read('choques_animales.en'));
        const owner = world.owner;
        const out = (x) => console.log(JSON.stringify(x));
        {body}
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE and FILE.exists(), "node or choques_animales.json missing")
class ModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())
        cls.world = json.loads((DATA / "world.json").read_text())

    def test_values_strips_and_totals(self):
        got = model("""
            const v = M.cellValues(doc, owner, M.ALL);
            const boar = doc.species.findIndex((s) => s.id === 'jabali');
            const nov = { ...M.ALL, sp: boar, month: 11 };
            out({ sum: v.reduce((a, x) => a + (x || 0), 0), nulls: doc.out_cells.every((i) => v[i] === null),
                  zeros: v.filter((x, i) => owner[i] >= 0 && x === 0).length, domain: M.domain(v),
                  strips: M.strips(doc, M.ALL), boar: M.totals(doc, { ...M.ALL, sp: boar }),
                  nov: M.strips(doc, nov), novTotal: M.totals(doc, nov).total, roads: M.topRoads(doc, M.ALL) });
        """)
        cr = self.doc["crashes"]
        n, placed = len(cr["cell"]), sum(c >= 0 for c in cr["cell"])
        self.assertEqual(got["sum"], placed)
        self.assertTrue(got["nulls"])
        self.assertGreater(got["zeros"], 1000)
        self.assertEqual(sum(got["strips"]["months"]), n)  # every crash, placed or not
        self.assertEqual(sum(got["strips"]["hours"]), n)
        self.assertEqual(got["strips"]["months"], [Counter(cr["month"])[m] for m in range(1, 13)])
        boar = next(k for k, s in enumerate(self.doc["species"]) if s["id"] == "jabali")
        self.assertEqual(got["boar"]["total"], cr["sp"].count(boar))
        self.assertEqual(sum(got["boar"]["bySp"]), n)
        # a strip keeps its own key open: November's month strip is the boar's whole year
        self.assertEqual(sum(got["nov"]["months"]), got["boar"]["total"])
        self.assertEqual(got["nov"]["months"][10], got["novTotal"])
        lo, hi = got["domain"]
        self.assertEqual(lo, 1)
        self.assertGreater(hi, 2)
        road = got["roads"][0]
        same = [k for k in range(n) if cr["road"][k] >= 0 and self.doc["roads"][cr["road"][k]] == road["road"]
                and cr["prov"][k] == road["prov"]]
        self.assertEqual(road["n"], len(same))
        self.assertEqual(len(got["roads"]), 5)
        self.assertEqual(Counter(cr["cell"][k] for k in same if cr["cell"][k] >= 0).most_common(1)[0][0], road["cell"])

    def test_domain(self):
        got = model("out([M.domain([null, 0, 0]), M.domain([1, 1, 1]), M.domain([...Array(100).keys()].map((k) => k + 1))]);")
        self.assertEqual(got, [[1, 2], [1, 2], [1, 98]])

    def test_tooltip(self):
        cr = self.doc["crashes"]
        busiest = Counter(c for c in cr["cell"] if c >= 0).most_common(1)[0][0]
        empty = next(i for i, o in enumerate(self.world["owner"]) if o >= 0 and i not in set(cr["cell"])
                     and i not in set(self.doc["out_cells"]) and any(
                         cr["prov"][k] == o and cr["cell"][k] < 0 for k in range(len(cr["cell"]))))
        got = model(f"out([M.tipLines(doc, {busiest}, M.ALL, owner[{busiest}]), M.tipLines(doc, {empty}, M.ALL, owner[{empty}])]);")
        self.assertTrue(got[0][0].startswith("Sobre todo "), got)
        self.assertRegex(got[0][1], r"^La carretera con más: \S+, km \d+(–\d+)?$")
        self.assertRegex(got[1][0], r"choques? de la provincia sin situar")

    def test_filter_links(self):
        got = model("""
            out([M.parseFilter(doc, { sp: 'jabali', month: '11', hour: '20' }), M.parseFilter(doc, { sp: 'sin_id' }),
                 M.parseFilter(doc, { month: '13' }), M.parseFilter(doc, { hour: 'x' }),
                 M.hashOf(doc, M.parseFilter(doc, { sp: 'corzo', hour: '7' }))]);
        """)
        boar = next(k for k, s in enumerate(self.doc["species"]) if s["id"] == "jabali")
        self.assertEqual(got[0], {"sp": boar, "month": 11, "hour": 20})
        self.assertEqual(got[1:4], [None, None, None])
        self.assertEqual(got[4], {"sp": "corzo", "month": None, "hour": "7"})

    def test_lines_follow_the_game_copy_rules(self):
        """Every line for every animal, Spain and each province, both languages: one rounded figure each (A129)."""
        for lang in ("es", "en"):
            got = model("""
                const fs = [M.ALL, ...doc.species.map((s, k) => ({ ...M.ALL, sp: k })),
                            { ...M.ALL, month: 4 }, { ...M.ALL, hour: 20 }];
                const places = [null, ...doc.provinces.map((p, k) => (p ? k : null)).filter((k) => k != null)];
                out(fs.flatMap((f) => places.flatMap((p) => M.lines(doc, f, p, LANG))));
            """.replace("LANG", repr(lang)), lang)
            self.assertGreater(len(got), 300)
            for line in set(got):
                with self.subTest(lang=lang, line=line):
                    self.assertEqual(copy.web_problems(line, lang), [])
            if lang == "es":
                self.assertIn("El animal con más choques es el jabalí: más del 40 %.", got)


def panel(link: str, then: str = ""):
    script = js_app.app_script("choques", ["choques_animales"]) + f"""
        const loads = [];
        const base = app.loadData;
        app.loadData = async (n) => {{ loads.push(n); return base(n); }};
        Object.assign(app, {{ requestDraw() {{}}, flyTo() {{}} }});
        app.lensById.set('caza_jabali', {{ id: 'caza_jabali', group: 'fauna', name: 'Jabalíes cazados', ramp: ['#000', '#fff'] }});
        await go({json.dumps(link)});
        for (let i = 0; i < 6; i++) await tick();
        {then}
        await settle();
        const lens = app.lensById.get('choques_animales');
        out({{ mode: app.mode ?? null, lens: app.state.lens?.id ?? null, loads, refreshed, hash: location.hash,
              heading: lens.heading ?? null, sum: lens.values.reduce((a, x) => a + (x || 0), 0), domain: lens.domain,
              html: globalThis.__dock?.innerHTML ?? null }});
    """
    return js_app.run(script.replace("ui: { dock: () => (dock = node())", "ui: { dock: () => (globalThis.__dock = dock = node())")
                      .replace("refreshLens() { refreshed++; }", "refreshLens() { globalThis.refreshed = ++refreshed; }"))


@unittest.skipUnless(js_app.NODE and FILE.exists(), "node or choques_animales.json missing")
class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(FILE.read_text())

    def test_a_link_opens_the_panel_with_its_filter(self):
        got = panel("#lens=choques_animales&choque_animal=jabali&choque_mes=11")
        self.assertEqual((got["mode"], got["lens"], got["loads"]), ("choques", "choques_animales", ["choques_animales"]))
        self.assertEqual(got["heading"], "Choques con animales · jabalí · noviembre")
        cr = self.doc["crashes"]
        boar = next(k for k, s in enumerate(self.doc["species"]) if s["id"] == "jabali")
        self.assertEqual(got["sum"], sum(1 for k in range(len(cr["cell"]))
                                         if cr["cell"][k] >= 0 and cr["sp"][k] == boar and cr["month"][k] == 11))
        self.assertIn("choque_animal=jabali", got["hash"])
        self.assertIn("choque_mes=11", got["hash"])

    def test_a_filter_change_repaints_once(self):
        before = panel("#lens=choques_animales")
        after = panel("#lens=choques_animales", then="await paste('#lens=choques_animales&choque_hora=20');")
        self.assertEqual(after["refreshed"] - before["refreshed"], 1)
        self.assertTrue(after["heading"].endswith("· 20:00"))

    def test_a_bad_value_is_dropped(self):
        got = panel("#lens=choques_animales&choque_animal=lobo")
        self.assertNotIn("choque_animal", got["hash"])
        self.assertEqual(got["heading"], "Choques con animales")

    def test_the_panel(self):
        page = html.unescape(panel("#lens=choques_animales")["html"])
        for text in ("Todos", "Jabalí", "Otros domésticos", "Carreteras con más choques", "Cifras exactas",
                     "Jabalíes cazados", "40.044 choques", "Fuentes: DGT"):
            self.assertIn(text, page)
        self.assertNotIn("Sin identificar</button>", page)
        lines = [x for p in re.findall(r'<p class="cz-top">(.*?)</p>', page, re.S) for x in [p.strip()]]
        self.assertEqual(len(lines), 3)
        fold = re.search(r'<details class="cz-exact">(.*)</details>', page, re.S).group(1)
        for p in re.findall(r'<p class="tl-note muted">(.*?)</p>', fold, re.S):
            self.assertEqual(copy.fold_problems(p, "es"), [], p)


if __name__ == "__main__":
    unittest.main()
