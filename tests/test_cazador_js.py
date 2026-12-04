"""The panel «Cazador y presa» in the browser (web/js/ext/cazador, DECISIONS A166, E445-E447) on Spain's
cazador_presa.json, driven by the stand-in app of tests/js_app.py: the links that open it, the lynx and wolf that
never do (a game request puts the wolf on in the game's mode), the atlas lenses filled once the file loads, the
predator-prey overlap counted from the shipped lenses, the panel's lines held to the web's game-copy rules (A129) in
both languages, the quotes in the fold, and the fold's table. Run with node; skipped without it."""

import html
import json
import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"
SPECIES = ("conejo", "corzo", "jabali")


def lens_values(lens_id: str) -> list:
    """A lens's values from lenses.json, or from its own file when it is a lazy one (A178)."""
    lens = next(l for l in json.loads((DATA / "lenses.json").read_text())["lenses"] if l["id"] == lens_id)
    return lens["values"] if "values" in lens else json.loads((DATA / f"{lens['values_from']}.json").read_text())["values"]


def lines(page: str, cls: str = "cz-top") -> list[str]:
    """The sentences of the panel's paragraphs of class `cls`, unescaped."""
    paras = [html.unescape(p) for p in re.findall(rf'<p class="{cls}">(.*?)</p>', page, re.S)]
    return [x for p in paras for x in re.split(r"(?<=\.) ", p.strip()) if x]


def panel(link: str = "#lens=conejo_atlas", lang: str = "es", data=("cazador_presa",), then: str = "", before: str = ""):
    """Install the extension on a map whose data lists `data`, run `before`, open `link`, run `then`, and report the
    panel."""
    locale = "es-ES" if lang == "es" else "en-IE"
    script = js_app.app_script("cazador", list(data)) + js_app.RICH_DOCK + f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const {{ overlay }} = await import('./web/js/app/data.js');
        const M = await import('./web/js/ext/cazador/model.js');
        const loads = [];
        app.loadData = async (n) => {{ loads.push(n); const doc = read(n); return '{lang}' === 'es' ? doc : overlay(doc, read(`${{n}}.en`)); }};
        {before}
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        {then}
        const names = world.states.map((s) => s.name);
        const loaded = [...loads];
        const doc = loads.length ? await app.loadData('cazador_presa') : null;
        const atlas = app.state.lens?.id?.endsWith('_atlas') ? app.state.lens : null;
        out({{ mode: app.mode ?? null, lens: app.state.lens?.id ?? null, loads: loaded,
              atlas: atlas && {{ values: atlas.values, national: atlas.national ?? null, basis: atlas.national_basis ?? null,
                                 unit: atlas.unit, note: atlas.note, description: atlas.description }},
              tops: doc ? M.SPECIES.map((sp) => M.topLine(doc, sp, names, '{lang}')) : null,
              top: doc ? M.top(doc, 'conejo') : null,
              overlap: doc ? M.overlap(await app.lensValues('wolf'), doc, 'corzo', world.owner) : null,
              fold: doc ? M.foldRows(doc, names, '{locale}') : null,
              blank: M.cell(null), released: doc ? M.releasedLine(doc) : null,
              html: dockHtml(), added: [...app.lensById.keys()].filter((id) => id.endsWith('_atlas')) }});
    """
    return js_app.run(script.replace("dockHtml()", "(globalThis.__dock?.innerHTML ?? null)")
                      .replace("ui: { dock: () => (dock = node())", "ui: { dock: () => (globalThis.__dock = app.ui.dockEl = dock = richDock())"))


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "cazador_presa.json").exists(), "sites/es/data/cazador_presa.json is not built")
class CazadorPanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "cazador_presa.json").read_text())
        cls.world = json.loads((DATA / "world.json").read_text())
        cls.es = panel()
        cls.en = panel(lang="en")

    def test_the_link_opens_the_panel_on_the_atlas_lens_and_loads_the_file_once(self):
        got = self.es
        self.assertEqual((got["mode"], got["lens"], got["loads"]), ("cazador", "conejo_atlas", ["cazador_presa"]))
        self.assertEqual(got["atlas"]["values"], [None if v is None else v / 100 for v in self.doc["atlas"]["conejo"]["values"]])
        self.assertEqual(got["atlas"]["note"], self.doc["atlas"]["conejo"]["note"])
        self.assertEqual(got["atlas"]["basis"], "hexes")
        land = [v / 100 for v, o in zip(self.doc["atlas"]["conejo"]["values"], self.world["owner"]) if o >= 0 and v is not None]
        self.assertAlmostEqual(got["atlas"]["national"], sum(land) / len(land), places=4)
        self.assertEqual(got["added"], [], "the atlas lenses stay out of the picker")
        self.assertIn("Cazador y presa", got["html"])
        self.assertIn('data-lens="corzo_atlas"', got["html"])

    def test_the_harvest_lenses_open_it_too(self):
        got = panel("#lens=caza_jabali")
        self.assertEqual((got["mode"], got["lens"]), ("cazador", "caza_jabali"))

    def test_the_lynx_and_wolf_never_open_it(self):
        for link in ("#lens=lynx", "#lens=wolf"):
            got = panel(link)
            self.assertEqual((got["mode"], got["lens"], got["loads"]), (None, link.split("=")[1], []), link)

    def test_with_the_game_open_the_wolf_request_keeps_the_game(self):
        # The «lobo» request's «ver lente» button calls app.setLens('wolf') in the game's mode (requestsPanel.js).
        got = panel("", then="""
            app.registerMode('game', { enter() {}, exit() {} });
            app.setMode('game');
            await app.setLens('wolf');
            for (let i = 0; i < 4; i++) await tick();""")
        self.assertEqual((got["mode"], got["lens"]), ("game", "wolf"))

    def test_the_lynx_and_wolf_buttons_keep_the_open_panel_open(self):
        got = panel("#lens=caza_conejo", then="""
            await app.setLens('wolf');
            for (let i = 0; i < 4; i++) await tick();""")
        self.assertEqual((got["mode"], got["lens"]), ("cazador", "wolf"))
        got = panel("#lens=caza_conejo", then="""
            await app.setLens('income');
            for (let i = 0; i < 4; i++) await tick();""")
        self.assertEqual((got["mode"], got["lens"]), (None, "income"), "any other lens closes it")

    def test_a_button_to_the_lens_of_accidents_with_animals_leaves_the_panel(self):
        crashes = "app.lensById.set('choques_animales', { id: 'choques_animales', name: 'Accidentes con animales' });"
        got = panel("#lens=caza_jabali", before=crashes)
        self.assertIn('data-lens="choques_animales"', got["html"])
        self.assertIn("En la carretera: los accidentes de tráfico de 2025", html.unescape(got["html"]))
        got = panel("#lens=caza_jabali", before=crashes, then="""
            app.ui.dockEl.querySelectorAll('[data-lens]').find((b) => b.dataset.lens === 'choques_animales').onclick();
            for (let i = 0; i < 4; i++) await tick();""")
        self.assertEqual((got["mode"], got["lens"]), (None, "choques_animales"))
        self.assertNotIn("choques_animales", panel("#lens=caza_jabali")["html"])  # without the lens, no button

    def test_nothing_without_the_file(self):
        got = panel("#lens=lynx", data=())
        self.assertEqual((got["mode"], got["loads"]), (None, []))

    def test_top_lines_carry_one_rounded_figure_in_both_languages(self):
        for got, lang in ((self.es, "es"), (self.en, "en")):
            self.assertEqual(len(got["tops"]), 3)
            for line in got["tops"]:
                self.assertEqual(copy.web_problems(line, lang), [], line)
        for line in self.es["tops"]:
            self.assertRegex(line, r"por cada 100 km²\.$")

    def test_top_lines_say_the_blank_provinces_are_out_of_the_running(self):
        self.assertTrue(self.es["tops"][0].startswith("Donde más conejos se cazan entre las provincias con cifra: "))
        self.assertTrue(self.en["tops"][1].startswith("Most roe deer hunted among the provinces with a figure: "))

    def test_every_panel_sentence_has_one_rounded_figure(self):
        for got, lang in ((self.es, "es"), (self.en, "en")):
            said = lines(got["html"])
            self.assertEqual(len(said), 3 * 2 + 3, "two sentences per overlap line, one per top line")
            for line in said:
                self.assertEqual(copy.web_problems(line, lang), [], line)

    def test_the_overlap_counts_the_predators_hexes_with_the_prey_in_the_atlas(self):
        wolf, corzo = lens_values("wolf"), self.doc["atlas"]["corzo"]["values"]
        land = [i for i, o in enumerate(self.world["owner"]) if o >= 0]
        with_wolf = [i for i in land if (wolf[i] or 0) > 0]
        self.assertEqual(self.es["overlap"], {
            "predator": len(with_wolf), "both": sum(1 for i in with_wolf if (corzo[i] or 0) > 0),
            "land": len(land), "prey": sum(1 for i in land if (corzo[i] or 0) > 0)})
        self.assertIn("El atlas de 2007 registra el corzo en ", self.es["html"])
        self.assertIn("Lobo y corzo: ", self.es["html"])
        self.assertIn("Wolf and roe deer: ", self.en["html"])

    def test_the_quotes_are_in_the_fold_marked_as_spanish_on_english_pages(self):
        for got in (self.es, self.en):
            main, fold = got["html"].split('<details class="cz-exact">')
            for pair in self.doc["pairs"]:
                self.assertNotIn(html.escape(pair["quote"], quote=False)[:40], main)
                self.assertIn(html.escape(pair["quote"], quote=False)[:40], fold)
        # the two pair quotes and the methodology's definition of a capture, each after the marker
        method = html.escape(self.doc["harvest"]["method"]["quote"], quote=False)
        for got, marker in ((self.en, "Quoted in the original Spanish:"), (self.es, "Cita literal:")):
            fold = got["html"].split('<details class="cz-exact">')[1]
            self.assertEqual(fold.count(marker), 3)
            self.assertIn(f"{marker} {method}", fold)

    def test_english_fold_lines_quote_with_curly_quotes_and_open_with_words(self):
        fold = html.unescape(self.en["html"].split('<details class="cz-exact">')[1])
        self.assertIn(f"The captures sheet is headed “{self.doc['harvest']['header']}”.", fold)
        self.assertRegex(self.en["released"], r"\. Hunters shot [\d,]+ rabbits\.$")

    def test_the_top_province_has_the_most_per_km2(self):
        rows = self.doc["harvest"]["provinces"]
        dens = [r["conejo"] / r["km2"] * 100 if r and r["conejo"] is not None else -1 for r in rows]
        k = self.es["top"]["k"]
        self.assertEqual(k, dens.index(max(dens)))
        self.assertIn(self.world["states"][k]["name"], self.es["tops"][0])

    def test_the_fold_lists_every_province_with_a_row_and_names_the_others(self):
        fold = self.es["fold"]
        self.assertEqual(len(fold["rows"]) + len(fold["missing"]), len(self.world["states"]))
        self.assertEqual(len(fold["missing"]), sum(r is None for r in self.doc["harvest"]["provinces"]))
        self.assertEqual(self.es["blank"], "sin dato")
        self.assertEqual(self.en["blank"], "no data")
        self.assertIn("conejos", self.es["released"])


if __name__ == "__main__":
    unittest.main()
