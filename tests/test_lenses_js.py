"""web/js/ui/lenses.js helpers that the people lenses rely on, and the icon or emoji every lens needs in the quick row
(run with node; skipped without it)."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from pipeline.core.store import read_web

from test_lens_panel_js import PRELUDE, SPAIN, run as run_panel

ROOT = Path(__file__).resolve().parents[1]
LENSES_JS = ROOT / "web" / "js" / "ui" / "lenses.js"
ICONS_JS = ROOT / "web" / "js" / "icons.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class LensesJsTest(unittest.TestCase):
    def run_js(self, body: str):
        script = (f"Promise.all([import({json.dumps(LENSES_JS.as_uri())}), import({json.dumps(ICONS_JS.as_uri())})])"
                  f".then(([m, I]) => {{ console.log(JSON.stringify({body})); }});")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_names_from_lists_each_hexs_people_in_file_order(self):
        doc = {"people": [{"name": "Pablo Picasso", "note": "pintor, 1881–1973", "cell": 2},
                          {"name": "Antonio Banderas", "note": "actor, n. 1960", "cell": 2},
                          {"name": "Sin nota", "cell": 0}]}
        got = self.run_js(f"m.namesFrom({json.dumps(doc)}, 4)")
        self.assertEqual(got["names"], ["Pablo Picasso (pintor, 1881–1973)", "Antonio Banderas (actor, n. 1960)",
                                        "Sin nota"])
        self.assertEqual(got["labels"], [[2], None, [0, 1], None])

    def test_places_from_takes_the_files_names_and_labels_as_they_are(self):
        # Spain's public finance lenses: the file already holds the lens's {names, labels}; a names_from lens names
        # from its people file, and a lens with neither (every US lens) loads nothing.
        doc = {"names": ["Zarzalejo: 4218 €/decl.", "Madrid: 6000 €/decl."], "labels": [[1, 0], None, [0]]}
        got = self.run_js(f"[m.namesFrom({json.dumps(doc)}, 3), m.namesFile({{places_from: 'hacienda_irpf'}}), "
                          "m.namesFile({names_from: 'personajes'}), m.namesFile({id: 'income', format: 'usd'}), "
                          "m.namesFile(null)]")
        self.assertEqual(got, [doc, "hacienda_irpf", "personajes", None, None])

    def test_a_money_lens_with_no_decimals_writes_whole_units(self):
        # "1 mil €" over tooltip lines of 1042 and 1141 € reads as a different number; `decimals: 0` keeps it whole.
        got = self.run_js("[m.formatLensValue({format: 'usd', decimals: 0}, 1049.4), "
                          "m.formatLensValue({format: 'usd'}, 1049.4)]")
        self.assertEqual(got[0], "$1,049")
        self.assertNotEqual(got[1], got[0])

    def test_a_lens_can_name_its_empty_hexes(self):
        got = self.run_js("[m.formatLensValue({format: 'category', null_label: 'Nadie'}, null), "
                          "m.formatLensValue({format: 'category', categories: [{name: 'A'}]}, 0)]")
        self.assertEqual(got, ["Nadie", "A"])

    def test_a_hex_listed_in_no_data_reads_no_data_despite_the_null_label(self):
        lens = "{format: 'category', null_label: 'Casi sin cultivos', no_data: [7]}"
        got = self.run_js(f"[m.formatLensValue({lens}, null, 7), m.formatLensValue({lens}, null, 3), "
                          f"m.formatLensValue({lens}, null)]")
        self.assertEqual(got[1:], ["Casi sin cultivos", "Casi sin cultivos"])
        self.assertNotEqual(got[0], "Casi sin cultivos")
        self.assertTrue(got[0])

    def test_a_lens_with_decimals_writes_them_all_and_the_default_does_not(self):
        # The climate lenses ask for one decimal ("23,0 °C" next to "23,1 °C"); without `decimals` nothing changes.
        got = self.run_js("[1, 0].map((d) => [23, 23.1, 6].map((v) => m.formatLensValue({format: 'float', unit: '°C', decimals: d}, v)))"
                          ".concat([[23, 6].map((v) => m.formatLensValue({format: 'float', unit: '°C'}, v))])")
        self.assertEqual(got, [["23.0 °C", "23.1 °C", "6.0 °C"], ["23 °C", "23 °C", "6 °C"], ["23 °C", "6.0 °C"]])
        # `whole_from`: no decimals from that value up (the renewable capacity's "957 MW" next to "4.5 MW"), ticks too.
        mw = "{format: 'float', unit: 'MW', decimals: 1, whole_from: 10, domain: [1, 320], scale: 'log'}"
        got = self.run_js(f"[957, 9.96, 4.5].map((v) => m.formatLensValue({mw}, v)).concat([m.formatLensTick({mw}, 1, 4)])")
        self.assertEqual(got, ["957 MW", "10.0 MW", "4.5 MW", "≥ 320 MW"])

    def test_time_lenses_show_clock_times_and_durations(self):
        # A browser-built lens holds minutes (the sun lens): times of day on the legend's ticks, durations in hours.
        clock, dur = "{format: 'clock', domain: [1255, 1340]}", "{format: 'duration', domain: [534, 927]}"
        got = self.run_js(f"[m.formatLensValue({clock}, 1321), m.formatLensTick({clock}, 0, 0), m.formatLensTick({clock}, 1, 4), "
                          f"m.formatLensValue({dur}, 927), m.formatLensValue({dur}, 54), m.formatLensValue({dur}, 60), "
                          f"m.isTimeLens({clock}), m.isTimeLens({dur}), m.isTimeLens({{format: 'int'}})]")
        self.assertEqual(got, ["22:01", "≤ 20:55", "≥ 22:20", "15 h 27 min", "54 min", "1 h", True, True, False])

    def test_a_duration_lens_can_ask_for_short_exact_hour_ticks(self):
        # The hospital lens spans less than four hours, but its long minute ticks would overprint. Its short ticks are
        # exact: a tick off the half hour keeps its minutes ("1 h 23"), never rounded to a value it does not have.
        odd, even = "{format: 'duration', domain: [2, 110]}", "{format: 'duration', domain: [0, 120]}"
        got = self.run_js(f"[3, 4].map((k) => [m.formatLensTick({odd}, k / 4, k), "
                          f"m.formatLensTick({{...{odd}, hour_ticks: true}}, k / 4, k), "
                          f"m.formatLensTick({{...{even}, hour_ticks: true}}, k / 4, k)])")
        self.assertEqual(got, [["1 h 23 min", "1 h 23", "1.5 h"], ["≥ 1 h 50 min", "≥ 1 h 50", "≥ 2 h"]])

    def test_a_bounded_share_reads_in_whole_percent_and_says_of_what(self):
        # The wildlife lenses (spain_fauna.py): a share from 0 to 1 on its natural range. The tooltip value carries the
        # unit and no false decimals; the legend's ticks drop the unit and the ≤/≥ marks of a clamped scale.
        fauna = "{format: 'pct', domain: [0, 1], bounded: true, decimals: 0, unit_in_value: true, unit: 'of the hex'}"
        plain = "{format: 'pct', domain: [0, 1]}"
        got = self.run_js(f"[m.formatLensValue({fauna}, 1), m.formatLensValue({fauna}, 0.07), "
                          f"m.formatLensTick({fauna}, 0, 0), m.formatLensTick({fauna}, 1, 4), "
                          f"m.formatLensValue({plain}, 0.07), m.formatLensTick({plain}, 1, 4)]")
        self.assertEqual(got, ["100% of the hex", "7% of the hex", "0%", "100%", "7.0%", "≥ 100%"])

    def test_a_signed_change_carries_its_sign_and_zero_has_none(self):
        # The projected population lens (ext/proyecciones): a change since the first year, on a symmetric scale.
        lens = "{format: 'signed_pct', decimals: 1, domain: [-0.19, 0.19]}"
        got = self.run_js(f"[m.formatLensValue({lens}, 0.145), m.formatLensValue({lens}, -0.081), m.formatLensValue({lens}, 0), "
                          f"m.formatLensTick({lens}, 0, 0), m.formatLensTick({lens}, 0.5, 2), m.formatLensTick({lens}, 1, 4)]")
        self.assertEqual(got, ["+14.5%", "\u22128.1%", "0.0%", "\u2264 \u221219.0%", "0%", "\u2265 +19.0%"])

    def test_a_money_lens_with_per_writes_its_unit_in_the_value_and_the_ticks(self):
        # Spain's land lenses (spain_land.py) sit side by side with different units: the tooltip says "€315/m²",
        # "€1,682/ha"; the ticks keep the number alone, as five "€/ha" overprint. A lens without `per` is as before.
        land = "{format: 'usd', per: 'm²', scale: 'log', domain: [4, 210]}"
        home = "{format: 'usd', scale: 'log', domain: [4, 210]}"
        got = self.run_js(f"[m.formatLensValue({land}, 315), m.formatLensTick({land}, 1, 4), "
                          f"m.formatLensValue({home}, 315), m.formatLensTick({home}, 1, 4)]")
        self.assertEqual(got, ["$315/m²", "≥ $210", "$315", "≥ $210"])

    def test_a_lens_built_in_the_browser_never_takes_the_lens_files_vintage(self):
        # The file's lenses with a source sources.json lacks show the file's vintage; a lens added later (app.addLens
        # splices it into the same list) shows only its source, dated or not.
        got = self.run_js("""(() => {
          const file = {vintage: 'INE Padrón, 1 January 2025', lenses: [{id: 'a', source: 'ine'}, {id: 'b', source: 'dated'}]};
          const sources = [{id: 'noaa_solar', title: 'NOAA Solar Calculator', vintage: null},
                           {id: 'dated', title: 'Dated', vintage: '2024'}];
          const line = m.lensSourceLine(file, sources);
          const sun = {id: 'sun', source: 'noaa_solar'}, loose = {id: 'x', source: 'free text'};
          file.lenses.push(sun, loose);
          return [line(file.lenses[0]), line(file.lenses[1]), line(sun), line(loose)];
        })()""")
        self.assertEqual(got, ["ine · INE Padrón, 1 January 2025", "Dated · 2024", "NOAA Solar Calculator", "free text"])

    def test_years_take_decimals_and_a_long_unit_leaves_the_ticks_bare(self):
        # Spain's life expectancy at 65 ("años más a los 65") prints its unit on its own line, so "20,0 años21,0 años"
        # never overprints; the US age lens ("years") keeps its ticks as they were.
        life = "{format: 'years', unit: 'more years at 65', domain: [20, 24], decimals: 1}"
        age = "{format: 'years', unit: 'years', domain: [31, 54]}"
        got = self.run_js(f"[m.formatLensValue({life}, 22.2), m.formatLensValue({{format: 'years', decimals: 2}}, 22.16), "
                          f"m.formatLensTick({life}, 0, 0), m.formatLensTick({life}, 0.25, 1), m.formatLensTick({life}, 1, 4), "
                          f"m.formatLensTick({age}, 0, 0), m.formatLensValue({age}, 38.44)]")
        self.assertEqual(got, ["22.2 yrs", "22.16 yrs", "≤ 20.0", "21.0", "≥ 24.0", "≤ 31.0 yrs", "38.4 yrs"])

    def test_a_lens_with_also_sources_names_each(self):
        got = self.run_js("""(() => {
          const sources = [{id: 'census', title: 'Census', vintage: '2026'}, {id: 'life', title: 'Life', vintage: '2024'}];
          const line = m.lensSourceLine({lenses: []}, sources);
          return [line({source: 'census', also_sources: ['life']}), line({source: 'census'})];
        })()""")
        self.assertEqual(got, ["Census · 2026 + Life · 2024", "Census · 2026"])

    def test_source_parts_are_plain_text_and_the_line_escapes_them(self):
        # The share image draws the parts on a canvas (app/share.js), so they must not carry HTML entities; the legend's
        # line escapes the same text once.
        got = self.run_js("""(() => {
          const file = {vintage: 'Padrón 2025', lenses: [{id: 'a', source: 'ab', also_sources: ['undated']}]};
          const sources = [{id: 'ab', title: 'A & B <x>', vintage: '2024'}, {id: 'undated', title: 'Pleiades', vintage: null}];
          const lens = file.lenses[0];
          return [m.lensSourceParts(file, sources)(lens), m.lensSourceLine(file, sources)(lens)];
        })()""")
        self.assertEqual(got[0], [{"name": "A & B <x>", "vintage": "2024"}, {"name": "Pleiades", "vintage": "Padrón 2025"}])
        self.assertEqual(got[1], "A &amp; B &lt;x&gt; · 2024 + Pleiades · Padrón 2025")

    def test_source_parts_keep_each_vintage_and_name_a_long_title_by_its_publisher(self):
        got = self.run_js("""(() => {
          const sources = [{id: 'l', title: 'A title that runs well past forty-four characters long', publisher: 'Pub', vintage: '2023'},
                           {id: 's', title: 'Short', vintage: ''}];
          return m.lensSourceParts({lenses: []}, sources)({source: 'l', also_sources: ['s', 'free']});
        })()""")
        self.assertEqual(got, [{"name": "Pub", "vintage": "2023"}, {"name": "Short", "vintage": ""},
                               {"name": "free", "vintage": ""}])

    # The quick row shows only icons when it would not fit (ui/lenses.js fitQuick): a lens without an SVG icon or an
    # emoji would be an empty chip.
    def test_every_us_lens_has_an_svg_icon(self):
        # So the US quick row never holds an emoji. Spain's lenses are checked in the browser below.
        lenses = [{"id": l["id"], "icon": l.get("icon")} for l in json.loads((ROOT / "web/data/lenses.json").read_text())["lenses"]]
        got = self.run_js(f"{json.dumps(lenses)}.filter((l) => !I.hasIcon(l.icon)).map((l) => l.id)")
        self.assertEqual(got, [])

    def test_every_spanish_lens_has_an_icon_or_an_emoji(self):
        # Every lens of Spain, from the file or built in the browser by an extension.
        got = run_panel("""
            setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES', sunset: true,
                                    data: ['fiestas', 'clima', 'embalses', 'covid', 'aire', 'transit', 'traffic', 'personajes', 'migration', 'elecciones'] } }, null);
            const { glyph } = await import('./web/js/ui/icon.js');
            const app = spainApp('');
            Object.assign(app, { registerOverlay: () => () => {}, requestDraw() {}, invalidate() {}, cam: { scale: 1 } });
            for (const x of ['fiestas', 'sun', 'clima', 'embalses', 'covid', 'aire', 'transit', 'traffic', 'timeline', 'migration', 'elecciones']) (await import(`./web/js/ext/${x}/index.js`)).install(app);
            await tick();
            out([...app.lensById.values()].map((l) => { const g = glyph(l, 15);
              return [l.id, /<svg[^>]*>[\\s\\S]*<path/.test(g) || /class="emoji"[^>]*>(?!•<)[^<]+</.test(g)]; }));
        """, PRELUDE + SPAIN)
        ids = [i for i, _ in got]
        for lens in ("density", "lynx", "crops", "irrigable", "fiestas_mes", "atardecer", "clima_temp", "clima_lluvia", "clima_heladas", "clima_noches", "clima_sol",
                     "embalses", "covid_casos", "covid_hosp", "covid_def", "aire_no2", "aire_pm25", "aire_o3", "rail_madrid", "road_traffic", "road_trucks", "great_people_year", "great_people_year_kind", "migration_internal",
                     "migration_abroad", "migration_flows", "land_value",
                     "ponencia_age", "rural_value", "elecciones", "participacion", "fragmentacion"):
            self.assertIn(lens, ids)
        self.assertEqual([i for i, ok in got if not ok], [])

    def test_every_spanish_lens_group_has_an_svg_icon(self):
        # The picker and the Almanac head each group with icon(g.icon || `g-${id}`): four groups showed a «•».
        groups = read_web(ROOT / "sites/es/data", "lenses.json")["groups"]
        got = self.run_js(f"{json.dumps(groups)}.filter((g) => !I.hasIcon(g.icon || `g-${{g.id}}`)).map((g) => g.id)")
        self.assertEqual(got, [])

    def test_the_election_lenses_and_their_group_have_svg_icons(self):
        got = self.run_js("['l-ballot', 'l-turnout', 'l-fragment', 'g-government'].filter((id) => !I.hasIcon(id))")
        self.assertEqual(got, [])
        lenses = {l["id"]: l for l in read_web(ROOT / "sites/es/data", "lenses.json")["lenses"]}
        self.assertEqual([lenses[i]["icon"] for i in ("elecciones", "participacion", "fragmentacion")],
                         ["l-ballot", "l-turnout", "l-fragment"])
        self.assertTrue(all(lenses[i].get("emoji") for i in ("elecciones", "participacion", "fragmentacion")))

    def test_the_phone_label_and_the_subtitle_come_from_the_maps_own_table(self):
        # E737, E738: on the map of Spain a quick chip carries its short label beside the name (style.css shows one or
        # the other), the picker writes the plain words under a technical name and the filter finds them; the US map,
        # whose «developed» lens is another one, takes none of Spain's.
        script = """
          import { readFileSync } from 'node:fs';
          const el = () => ({ innerHTML: '', hidden: false, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] });
          const els = {};
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => '["irpf","developed"]', setItem() {} }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          const { setCountry } = await import('./web/js/app/country.js');
          const L = await import('./web/js/ui/lenses.js');
          const lens = (id, name) => ({ id, name, emoji: '·', group: 'g', domain: null, ramp: ['#000', '#fff'], values: [] });
          const lenses = [lens('irpf', 'IRPF por declaración'), lens('developed', 'Superficie construida (CORINE)'), lens('wolf', 'Lobo')];
          const out = {};
          for (const id of ['es', 'us']) {
            setCountry({ country: { id, lang: 'es', locale: 'es-ES' } }, null);
            const dock = L.initLensDock({ lenses: { groups: [{ id: 'g', name: 'G' }], lenses }, onPick() {}, onBand() {} });
            dock.render(null);
            dock.openPicker?.();
            out[id] = { quick: [...els['lens-quick'].innerHTML.matchAll(/<button class="([^"]*)"[^>]*data-id="(\\w+)"[\\s\\S]*?<\\/button>/g)]
                          .map(([b, cls, lid]) => [lid, /has-short/.test(cls), /<span class="lens-short" aria-hidden="true">([^<]*)</.exec(b)?.[1] ?? null,
                                                   /<span class="lens-name">([^<]*)</.exec(b)?.[1]]),
                        short: lenses.map(L.lensShort), sub: lenses.map(L.lensSubtitle),
                        finds: L.lensMatches(lenses[0], 'impuesto renta') };
          }
          out.field = L.lensShort({ id: 'x', short: 'Propio' });
          console.log(JSON.stringify(out));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual(got["es"]["quick"], [["irpf", True, "IRPF", "IRPF por declaración"],
                                              ["developed", True, "Construido", "Superficie construida (CORINE)"],
                                              ["wolf", False, None, "Lobo"]])
        self.assertEqual(got["es"]["short"], ["IRPF", "Construido", None])
        self.assertEqual(got["es"]["sub"][0], "Impuesto sobre la renta que paga cada declaración")
        self.assertIsNone(got["es"]["sub"][2])
        self.assertTrue(got["es"]["finds"])
        self.assertEqual(got["us"]["quick"], [["irpf", False, None, "IRPF por declaración"],
                                              ["developed", False, None, "Superficie construida (CORINE)"],
                                              ["wolf", False, None, "Lobo"]])
        self.assertEqual((got["us"]["short"], got["us"]["sub"], got["us"]["finds"]), ([None] * 3, [None] * 3, False))
        self.assertEqual(got["field"], "Propio")

    def test_the_picker_filter_matches_word_starts_of_the_name_or_the_description(self):
        # The picker of 160 lenses had no search: «paro» must keep «Paro registrado» and not a lens that only says
        # «amparo»; accents and case do not matter, and every word must match.
        lenses = [{"id": l["id"], "name": l["name"], "description": l.get("description", "")}
                  for l in read_web(ROOT / "sites/es/data", "lenses.json")["lenses"]]
        got = self.run_js(f"""(() => {{ const L = {json.dumps(lenses)};
            const ids = (q) => L.filter((l) => m.lensMatches(l, q)).map((l) => l.id);
            return {{ paro: ids('paro'), PARO: ids('PÁRO'), renta: ids('renta persona'), none: ids('zzzz'), all: ids('  ').length,
                     amparo: m.lensMatches({{ name: 'X', description: 'Con amparo legal' }}, 'paro'),
                     desc: m.lensMatches({{ name: 'X', description: 'Personas en paro' }}, 'paro') }}; }})()""")
        self.assertIn("registered_unemployment", got["paro"])
        self.assertEqual(got["PARO"], got["paro"])
        self.assertIn("income", got["renta"])
        self.assertEqual(got["none"], [])
        self.assertEqual(got["all"], len(lenses))
        self.assertFalse(got["amparo"])
        self.assertTrue(got["desc"])

    def test_income_wears_the_currency_of_the_map(self):
        # Spain's income lens, wage share and income rows drew usaciv's dollar sign beside amounts in euros.
        lenses = {l["id"]: l for l in read_web(ROOT / "sites/es/data", "lenses.json")["lenses"]}
        self.assertEqual([lenses[i]["icon"] for i in ("income", "wage_share")], ["l-income-eur", "l-income-eur"])
        self.assertEqual(lenses["income"]["emoji"], "💶")
        us = {l["id"]: l for l in json.loads((ROOT / "web/data/lenses.json").read_text())["lenses"]}
        self.assertEqual((us["income"]["icon"], us["income"]["emoji"]), ("l-income", "💵"))
        got = run_panel("""
            const { setCountry } = await import('./web/js/app/country.js');
            const { incomeIcon } = await import('./web/js/ui/icon.js');
            const { hasIcon } = await import('./web/js/icons.js');
            const out_ = [];
            for (const currency of ['EUR', 'USD']) { setCountry({ country: { id: 'x', currency } }, null); out_.push(incomeIcon()); }
            out([out_, hasIcon('l-income-eur')]);
        """, "const out = (x) => console.log(JSON.stringify(x));")
        self.assertEqual(got, [[["l-income-eur", "💶"], ["l-income", "💵"]], True])

    def test_category_helpers_match_the_legend_rule(self):
        got = self.run_js("""(() => {
          const cats = [{name: 'A', color: '#111'}, {name: 'B'}, {name: 'C'}];
          const lens = {categories: cats, ramp: ['#a00', '#0b0'], values: [0, 1, 1, null, 2, 0.6]};
          const counts = m.categoryCounts(lens, [0, 0, -1, 0, -1, 3]);
          return {counts, all: m.shownCategories(lens, counts), hidden: m.shownCategories({...lens, hide_empty: true}, counts),
                  colors: [0, 1, 2].map((k) => m.categoryColor(lens, k))};
        })()""")
        # owner < 0 (sea) and null are not counted; 0.6 rounds to 1
        self.assertEqual(got["counts"], [1, 2, 0])
        self.assertEqual(got["all"], [0, 1, 2])
        self.assertEqual(got["hidden"], [0, 1])
        self.assertEqual(got["colors"], ["#111", "#0b0", "#888"])

    def test_lens_bins_count_land_hexes_by_weight_or_subset_and_clamp_the_ends(self):
        # 40 bins on [0, 40]: one bin per unit. Sea (owner < 0) and null are left out; beyond the domain goes to the
        # end bins; weights count each hex's weight, cells only those hexes.
        got = self.run_js("""(() => {
          const lens = {domain: [0, 40], values: [0.5, 0.7, 39.9, -5, 99, null, 10.2, 3]};
          const owner = [0, 0, 0, 1, 1, 1, 2, -1];
          const pick = (b) => ({n: b.n, max: b.max, nz: b.counts.flatMap((c, k) => (c ? [[k, c]] : []))});
          const log = {domain: [1, 100], scale: 'log', values: [0, 10, 100]};
          return {plain: pick(m.lensBins(lens, owner)),
                  weighted: pick(m.lensBins(lens, owner, {weights: [10, 1, 0, 2, 5, 7, 3, 100]})),
                  subset: pick(m.lensBins(lens, owner, {cells: [0, 6, 7]})),
                  none: pick(m.lensBins(lens, owner, {cells: []})),
                  log: pick(m.lensBins(log, [0, 0, 0]))};
        })()""")
        self.assertEqual(got["plain"], {"n": 6, "max": 3, "nz": [[0, 3], [10, 1], [39, 2]]})
        self.assertEqual(got["weighted"], {"n": 21, "max": 13, "nz": [[0, 13], [10, 3], [39, 5]]})
        self.assertEqual(got["subset"], {"n": 2, "max": 1, "nz": [[0, 1], [10, 1]]})
        self.assertEqual(got["none"], {"n": 0, "max": 1, "nz": []})
        # A log lens's 0 is not dropped: it lies far below the domain and goes to the first bin, as it always did.
        self.assertEqual(got["log"], {"n": 3, "max": 1, "nz": [[0, 1], [20, 1], [39, 1]]})

    def test_lens_bins_count_spains_lenses_as_the_legend_always_did(self):
        # The legend's histogram before lensBins was a closure in initLensDock; this is that loop, kept as the reference.
        got = run_panel("""
          const L = await import('./web/js/ui/lenses.js');
          const { lensScale } = await import('./web/js/world.js');
          const old = (lens) => {
            const counts = new Array(40).fill(0), t = lensScale(lens);
            let n = 0;
            for (let i = 0; i < lens.values.length; i++) {
              const v = lens.values[i];
              if (v == null || w.raw.owner[i] < 0) continue;
              const tv = t(v);
              if (!Number.isFinite(tv)) continue;
              counts[Math.max(0, Math.min(39, Math.floor(tv * 40)))]++;
              n++;
            }
            return { counts, n, max: Math.max(1, ...counts) };
          };
          await spainApp().lensValues(lensFile.lenses); // every lens's values, those in lens files too (A178)
          const cont = lensFile.lenses.filter((l) => l.domain && !L.isCategorical(l) && Array.isArray(l.values));
          out({ checked: cont.length,
                differ: cont.filter((l) => JSON.stringify(L.lensBins(l, w.raw.owner)) !== JSON.stringify(old(l))).map((l) => l.id) });
        """, PRELUDE + SPAIN)
        self.assertGreater(got["checked"], 20)
        self.assertEqual(got["differ"], [])

    def test_ramp_position_clamps_and_says_which_side(self):
        got = self.run_js("[5, -1, 12].map((v) => m.rampPosition({domain: [0, 10]}, v))")
        self.assertEqual(got, [{"t": 0.5, "side": 0}, {"t": 0, "side": -1}, {"t": 1, "side": 1}])

    def test_a_see_also_button_ends_the_note_and_picks_its_lens(self):
        # «Turistas por vecino» leads to «Turistas del mes» (A379); a lens it names that the dock does not have gets none
        script = """
          const el = () => ({ innerHTML: '', hidden: false, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: (s) => (/lg-close|lg-more/.test(s) ? el() : null),
            querySelectorAll: () => [] });
          const els = {};
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => null, setItem() {} }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          (await import('./web/js/app/country.js')).setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
          const { initLensDock } = await import('./web/js/ui/lenses.js');
          const lens = (id, see) => ({ id, name: id, group: 'life', domain: null, ramp: ['#000', '#fff'], values: [], note: 'n',
                                       see_also: see && { lens: see, label: 'Ver mes a mes' } });
          const year = lens('turistas', 'turistas_mes'), month = lens('turistas_mes'), lost = lens('x', 'nowhere');
          const picked = [];
          const dock = initLensDock({ lenses: { groups: [], lenses: [year, month, lost] }, onPick: (l) => picked.push(l?.id ?? null), onBand() {} });
          dock.render(year);
          const html = els.legend.innerHTML;
          els.legend.onclick({ target: { closest: (s) => (s === '[data-see]' ? { dataset: { see: 'turistas_mes' } } : null) } });
          dock.render(lost);
          console.log(JSON.stringify([html.includes('data-see="turistas_mes">Ver mes a mes</button>'), picked,
                                      els.legend.innerHTML.includes('data-see')]));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [True, ["turistas_mes"], False])

    def test_a_stored_lens_an_extension_adds_later_keeps_its_place_in_the_quick_row(self):
        # The dock starts before the extensions (main.js): «Huelgas» stored first comes back when app.addLens adds it.
        script = """
          const el = () => ({ innerHTML: '', hidden: true, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] });
          const els = {}, stored = [];
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => '["huelgas","b"]',
            setItem: (k, v) => stored.push(JSON.parse(v)) }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          (await import('./web/js/app/country.js')).setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
          const { initLensDock } = await import('./web/js/ui/lenses.js');
          const lens = (id) => ({ id, name: id, emoji: '·', group: 'life', domain: null, ramp: ['#000', '#fff'], values: [] });
          const dock = initLensDock({ lenses: { groups: [], lenses: ['a', 'b', 'c'].map(lens) }, onPick() {}, onBand() {} });
          dock.render(null);
          const row = () => [...els['lens-quick'].innerHTML.matchAll(/data-id="([^"]*)"/g)].map((m) => m[1]);
          const before = row();
          dock.add(lens('huelgas'));
          const after = row();
          dock.add(lens('playa'));
          console.log(JSON.stringify({ before, after, again: row(), stored }));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        got = json.loads(out.stdout)
        self.assertEqual(got["before"], ["", "b", "a", "c"])  # lenses.json fills the row while «Huelgas» is not there
        self.assertEqual(got["after"], ["", "huelgas", "b", "a"])
        self.assertEqual(got["again"], got["after"])  # a lens nobody stored changes nothing
        self.assertEqual(got["stored"], [])  # and the stored list is left as it was

    def test_a_quick_row_short_of_room_drops_its_recent_lenses_last_first(self):
        # With a dock and a panel open the icon-only row still overflowed and cut the last button in half.
        script = """
          const btn = (id, active = false) => ({ dataset: { id }, hidden: false, classList: { contains: (c) => c === 'active' && active } });
          const btns = [btn(''), btn('a'), btn('b'), btn('c')];
          const quick = { innerHTML: '', classList: { remove() {}, toggle() {}, add() {} }, clientWidth: 100,
            get scrollWidth() { return btns.filter((b) => !b.hidden).length * 40; },
            querySelectorAll: () => btns,
            setAttribute() {}, addEventListener() {}, querySelector: () => null };
          const el = () => ({ innerHTML: '', hidden: false, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] });
          const els = { 'lens-quick': quick };
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => null, setItem() {} }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          (await import('./web/js/app/country.js')).setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES' } }, null);
          const { initLensDock } = await import('./web/js/ui/lenses.js');
          const dock = initLensDock({ lenses: { groups: [], lenses: [] }, onPick() {}, onBand() {} });
          dock.render(null);
          console.log(JSON.stringify(btns.map((b) => b.hidden)));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(out.stderr)
        self.assertEqual(json.loads(out.stdout), [False, False, True, True])

    def test_the_terrain_chip_shows_the_relief_where_the_layers_button_has_the_map(self):
        # «Mapa» (the layers menu) and «Terreno» sat side by side with the same folded map. On a country's own map the
        # Terreno chip shows the relief; the US map keeps usaciv's icon.
        script = """
          const el = () => ({ innerHTML: '', hidden: false, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] });
          const els = {};
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => null, setItem() {} }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          const { setCountry } = await import('./web/js/app/country.js');
          const { initLensDock } = await import('./web/js/ui/lenses.js');
          const out = [];
          for (const id of ['es', 'us']) {
            setCountry({ country: { id, lang: 'es', locale: 'es-ES' } }, null);
            initLensDock({ lenses: { groups: [], lenses: [] }, onPick() {}, onBand() {} }).render(null);
            out.push(/class="icon icon-([\\w-]+)"/.exec(els['lens-quick'].innerHTML)?.[1]);
          }
          console.log(JSON.stringify(out));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), ["relief", "terrain"])

    def test_a_quick_chip_without_an_svg_has_its_emoji_and_its_name_in_the_title(self):
        # When the row would not fit only the glyph shows (style.css .icons): the chip keeps the emoji glyph() writes
        # and a title, from which the browser names an icon-only button.
        script = """
          import { readFileSync } from 'node:fs';
          const el = () => ({ innerHTML: '', hidden: false, title: '', classList: { add() {}, remove() {}, toggle() {} },
            setAttribute() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] });
          const els = {};
          Object.defineProperty(globalThis, 'localStorage', { value: { getItem: () => '["lynx","density"]', setItem() {} }, configurable: true });
          globalThis.window = { addEventListener() {} };
          globalThis.document = { getElementById: (id) => (els[id] ||= el()), addEventListener() {}, contains: () => false };
          const world = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
          (await import('./web/js/app/country.js')).setCountry({ country: { ...world.country, lang: 'es', locale: 'es-ES' } }, null);
          const { initLensDock } = await import('./web/js/ui/lenses.js');
          initLensDock({ lenses: JSON.parse(readFileSync('sites/es/data/lenses.json', 'utf8')), onPick() {}, onBand() {} }).render(null);
          console.log(JSON.stringify([...els['lens-quick'].innerHTML.matchAll(/<button[^>]*data-id="([^"]*)"[^>]*title="([^"]*)">([\\s\\S]*?)<\\/button>/g)]
            .map(([, id, title, body]) => [id, title, /<svg/.test(body), /<span class="emoji"[^>]*>([^<]*)</.exec(body)?.[1] ?? null])));
        """
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [["", "Terreno (sin lente)", True, None],
                                                  ["lynx", "Lente Lince ibérico", False, "🐈"],
                                                  ["density", "Lente Densidad de población", True, None],
                                                  # right after the density since A352
                                                  ["poblacion_1900", "Lente Habitantes: 1900 y hoy", True, None]])
