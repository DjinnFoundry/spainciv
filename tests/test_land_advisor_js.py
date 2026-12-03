"""The land advisor's crops section (web/js/ext/advisors/views/land.js, cropShares): the census hectares of each crop
group and the hexes it leads in, on a small lens and on Spain's; and its land classification section
(views/landZoning.js): the province rows, the planning instruments and the decade bars, and a map without
clasificacion_suelo.json (the US) never asks for it; and its groundwater section (views/landAquifers.js): districts by
bodies in poor quantitative status, the table of those bodies, the headline, and no request without acuiferos.json;
and its wheat silos section (views/landSilos.js): units by decade, the provinces with most, the headline, and no
request without silos.json. Run with node; skipped without it."""

import json
from collections import Counter
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import READ_LENSES

NODE = shutil.which("node")


def run(body: str):
    script = """
        import { readFileSync } from 'node:fs';
        const { cropShares } = await import('./web/js/ext/advisors/views/land.js');
        const out = (x) => console.log(JSON.stringify(x));
    """ + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class CropSharesTest(unittest.TestCase):
    def test_parts_by_hectares_and_the_hexes_each_group_leads(self):
        got = run("""
            const lens = { categories: [{ name: 'A', color: '#111', ha: 10 }, { name: 'B', color: '#222', ha: 30 },
                                        { name: 'C', color: '#333', ha: 0 }], values: [1, null, 0, 1, 2] };
            const { parts, cells } = cropShares(lens);
            out({ parts, cells: [...cells] });
        """)
        self.assertEqual(got["parts"], [{"key": "1", "label": "B", "value": 30, "color": "#222"},
                                        {"key": "0", "label": "A", "value": 10, "color": "#111"}])  # no hectares, no part
        self.assertEqual(got["cells"], [[0, [2]], [1, [0, 3]], [2, [4]]])

    def test_spains_parts_add_up_to_the_census_cropland(self):
        got = run("""
            const lens = """ + READ_LENSES + """().lenses.find((l) => l.id === 'crops');
            const { parts, cells } = cropShares(lens);
            out({ ha: parts.reduce((a, p) => a + p.value, 0), first: parts[0].label,
                  led: [...cells.values()].reduce((a, c) => a + c.length, 0),
                  coloured: lens.values.filter((v) => v != null).length });
        """)
        self.assertAlmostEqual(got["ha"], 16_317_538, delta=13)  # the 13 groups' census hectares, each rounded
        self.assertEqual(got["first"], "Cereales")
        self.assertEqual(got["led"], got["coloured"])


ZONING = {"provinces": {"28": {"shares": {"urbanizable": 0.05}, "municipalities": 179, "of": 179},
                        "44": {"shares": {"urbanizable": 0.002}, "municipalities": 60, "of": 236},
                        "05": {"shares": None, "municipalities": 0, "of": 248},
                        "51": {"shares": {"urbanizable": 0.01}, "municipalities": 1, "of": 1}},
           "plans": {"figures": {"plan_general": 2782, "normas_subsidiarias": 3105, "delimitacion": 1108,
                                 "sin_planeamiento": 1137},
                     "decades": {"2000": 2400, "1960": 3, "1990": 2000}}}
STATES = [{"fips": "05", "name": "Ávila"}, {"fips": "28", "name": "Madrid"}, {"fips": "44", "name": "Teruel"},
          {"fips": "51", "name": "Ceuta"}]


def run_zoning(body: str, data: list[str] | None = None):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/landZoning.js');
        const doc = {json.dumps(ZONING)}, states = {json.dumps(STATES)};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ZoningRowsTest(unittest.TestCase):
    def test_provinces_rank_by_zoned_share_and_a_province_without_a_map_goes_last(self):
        rows = run_zoning("return m.provinceRows(doc, states).map((r) => [r.key, r.label, r.value, r.text, r.sub, "
                          "r.unranked, r.partial]);")
        self.assertEqual(rows, [["28", "Madrid", 0.05, "5.0%", "179 of 179 municipalities mapped", False, False],
                                ["51", "Ceuta", 0.01, "1.0%", "1 of 1 municipality mapped", False, False],
                                # fewer than half its municipalities mapped: marked
                                ["44", "Teruel *", 0.002, "0.2%", "60 of 236 municipalities mapped", False, True],
                                ["05", "Ávila", None, "–", "0 of 248 municipalities mapped", True, False]])

    def test_instruments_in_the_sius_order_and_decades_oldest_first(self):
        got = run_zoning("return [m.figureRows(doc).map((r) => [r.key, r.value]), "
                         "m.decadeRows(doc.plans.decades, 2026).map((r) => [r.label, r.value]), "
                         "m.decadeRows({'2020': 695, '2010': 387}, 2026).map((r) => r.label)];")
        self.assertEqual(got[0], [["plan_general", 2782], ["normas_subsidiarias", 3105], ["delimitacion", 1108],
                                  ["sin_planeamiento", 1137]])
        self.assertEqual(got[1], [["1960–1969", 3], ["1990–1999", 2000], ["2000–2009", 2400]])
        self.assertEqual(got[2], ["2010–2019", "2020–2026"])  # the last decade ends with the plan list

    def test_a_map_without_the_file_never_loads_it(self):
        got = run_zoning("""const asked = [];
            await m.mountZoning({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_malformed_file_removes_the_section_instead_of_rejecting(self):
        got = run_zoning("""
            const removed = [];
            const host = { remove: () => removed.push(true) };
            globalThis.document = { createElement: () => host };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            const app = { loadData: () => Promise.resolve({ classes: [] }) };  // no coverage, no plans
            await m.mountZoning({ app, data: {}, el, link: {} });
            await m.mountZoning({ app: { loadData: () => Promise.reject(new Error('404')) }, data: {}, el, link: {} });
            return removed.length;""", data=["clasificacion_suelo"])
        self.assertEqual(got, 2)

    def test_spains_file_adds_up(self):
        got = run_zoning("""
            const { readFileSync } = await import('node:fs');
            const d = JSON.parse(readFileSync('sites/es/data/clasificacion_suelo.json', 'utf8'));
            const st = JSON.parse(readFileSync('sites/es/data/states.json', 'utf8'));
            const rows = m.provinceRows(d, st);
            return { n: rows.length, mapped: rows.filter((r) => !r.unranked).length,
                     decades: m.decadeRows(d.plans.decades, 2026).reduce((a, r) => a + r.value, 0),
                     mismatch: d.plans.mismatch, mapped: d.coverage.municipalities,
                     figures: m.figureRows(d).reduce((a, r) => a + r.value, 0), none: d.plans.figures.sin_planeamiento };
        """)
        self.assertEqual(got["n"], 52)
        self.assertEqual(got["figures"], 8132)
        self.assertEqual(got["decades"], got["figures"] - got["none"])
        self.assertEqual(got["mismatch"]["of"], got["mapped"])
        self.assertGreater(got["mismatch"]["municipalities"], 0)



AQUIFERS = {
    "plan": "2022-2027", "districts": {"ES040": "Guadiana", "ES070": "Segura", "ES110": "Islas Baleares"},
    "labels": [[0, 1], None, [2], [3], [0], None],
    "bodies": [
        {"code": "A", "name": "Mancha Occidental I", "district": "ES040", "quant": "malo", "chem": "malo",
         "quant_conf": 0, "quant_target": "2022-2027", "km2": 500.0},
        {"code": "B", "name": "Campo de Montiel", "district": "ES040", "quant": "bueno", "chem": "bueno",
         "quant_conf": 3, "quant_target": "2016-2021", "km2": 300.0},
        {"code": "C", "name": "Campo de Cartagena", "district": "ES070", "quant": "malo", "chem": "malo",
         "quant_conf": 2, "quant_target": "posterior_2027", "km2": 1200.0},
        {"code": "D", "name": "Formentera", "district": "ES110", "quant": "malo", "chem": "bueno",
         "quant_conf": 3, "quant_target": "menos_rigurosos", "km2": 80.0},
    ],
}
OWNER = [0, 0, 1, 2, -1, 3]  # cell 4 is sea: its label does not count as land


def run_aquifers(body: str, data: list[str] | None = None):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/landAquifers.js');
        const doc = {json.dumps(AQUIFERS)}, owner = {json.dumps(OWNER)};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class AquiferRowsTest(unittest.TestCase):
    def test_districts_by_poor_bodies_with_their_denominators(self):
        rows = run_aquifers("return m.districtRows(doc).map((r) => [r.key, r.label, r.poor, r.of, r.text]);")
        # Islas Baleares and Segura tie on one poor body; Segura and Baleares have 1 of 1, Guadiana 1 of 2
        self.assertEqual(rows, [["ES110", "Islas Baleares", 1, 1, "1 of 1"], ["ES070", "Segura", 1, 1, "1 of 1"],
                                ["ES040", "Guadiana", 1, 2, "1 of 2"]])

    def test_bodies_in_poor_quantitative_status_by_area_with_deadlines(self):
        rows = run_aquifers("return m.bodyRows(doc).map((r) => [r.name, r.sub, r.chem, r.target, r.targetShort, "
                            "r.confText, r.confShort, r.cells]);")
        self.assertEqual(rows, [
            ["Campo de Cartagena", "Segura", "poor", "after 2027", ">2027", "medium", "med.", [2]],
            ["Mancha Occidental I", "Guadiana", "poor", "2022-2027", "2027", "no information", "—", [0, 4]],
            ["Formentera", "Islas Baleares", "good", "less stringent objectives, already met", "l.s.", "high", "high",
             [3]],
        ])

    def test_table_facts_and_note(self):
        # Formentera counts on no hex; Mancha Occidental I alone lacks a confidence
        got = run_aquifers("""const doc2 = structuredClone(doc); doc2.labels[3] = null;
            const f = m.tableFacts(doc2, m.bodyRows(doc2));
            return { f, note: m.tableNote(f) };""")
        self.assertEqual(got["f"], {"unknown": 1, "of": 3, "noHex": 1,
                                    "top": {"code": "ES040", "label": "Guadiana", "n": 1, "unknownAll": 1, "of": 2}})
        self.assertIn("1 of the 3 has no confidence level", got["note"])
        self.assertNotIn("district with most", got["note"])  # one body: no district to single out
        self.assertIn("1 covers a quarter of no hex's land", got["note"])

    def test_the_note_names_a_district_with_no_confidence_at_all(self):
        got = run_aquifers("""const doc2 = structuredClone(doc);
            doc2.bodies.push({ code: "E", name: "Altiplano", district: "ES070", quant: "malo", chem: "bueno",
                               quant_conf: 0, quant_target: "2022-2027", km2: 10 });
            doc2.bodies[2].quant_conf = 0;
            return m.tableNote(m.tableFacts(doc2, m.bodyRows(doc2)));""")
        self.assertIn("3 of the 4 have no confidence level", got)
        self.assertIn("The district with most is Segura, with 2: it gives no confidence for any of its 2 bodies.", got)
        got = run_aquifers("""const doc2 = structuredClone(doc);
            doc2.bodies.push({ code: "E", name: "Altiplano", district: "ES070", quant: "malo", chem: "bueno",
                               quant_conf: 0, quant_target: "2022-2027", km2: 10 },
                             { code: "F", name: "Bullas", district: "ES070", quant: "malo", chem: "bueno",
                               quant_conf: 0, quant_target: "2022-2027", km2: 9 });
            return m.tableNote(m.tableFacts(doc2, m.bodyRows(doc2)));""")
        self.assertIn("The district with most is Segura, with 2.", got)

    def test_a_note_with_every_confidence_and_every_hex_has_no_empty_sentence(self):
        got = run_aquifers("""const doc2 = structuredClone(doc); doc2.bodies[0].quant_conf = 2;
            const f = m.tableFacts(doc2, m.bodyRows(doc2));
            return { f, note: m.tableNote(f) };""")
        self.assertEqual((got["f"]["unknown"], got["f"]["noHex"], got["f"]["top"]), (0, 0, None))
        self.assertNotIn("confidence level", got["note"])
        self.assertNotIn("no hex", got["note"])
        self.assertNotIn(" .", got["note"])
        self.assertTrue(got["note"].endswith("Hover or tap a row to see where it counts on the map."))

    def test_row_detail_spells_out_every_cell(self):
        got = run_aquifers("""const doc2 = structuredClone(doc); doc2.labels[3] = null;
            return m.bodyRows(doc2).map(m.rowDetail);""")
        self.assertEqual(got[2], "Formentera (Islas Baleares): chemical good; target, less stringent objectives, "
                                 "already met; confidence high; 80 km². It counts on no hex.")
        self.assertEqual(got[1], "Mancha Occidental I (Guadiana): chemical poor; target, 2022-2027; confidence no "
                                 "information; 500 km².")

    def test_a_row_without_hexes_leaves_the_pin(self):
        got = run_aquifers("""const a = { key: "A", cells: [1] }, b = { key: "B", cells: [2] }, off = { key: "D", cells: [] };
            return [m.nextPin(null, a), m.nextPin("A", a), m.nextPin("A", b), m.nextPin("A", off), m.nextPin(null, off)];""")
        self.assertEqual(got, ["A", None, "B", "A", None])

    def test_headline(self):
        got = run_aquifers("return m.headline(doc, owner);")
        # land hexes 0, 2, 3 have a poor-quantitative body; 4 is sea; 5 has none
        self.assertEqual(got, {"quant": 3, "chem": 2, "of": 4, "quantHexes": 3, "land": 5, "share": 0.6})

    def test_a_map_without_the_file_never_loads_it(self):
        got = run_aquifers("""const asked = [];
            await m.mountAquifers({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_malformed_file_removes_the_section(self):
        got = run_aquifers("""
            const removed = [];
            globalThis.document = { createElement: () => ({ remove: () => removed.push(true) }) };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            await m.mountAquifers({ app: { loadData: () => Promise.resolve({ bodies: [] }) }, data: {}, el, link: {} });
            await m.mountAquifers({ app: { loadData: () => Promise.reject(new Error('404')) }, data: {}, el, link: {} });
            return removed.length;""", data=["acuiferos"])
        self.assertEqual(got, 2)

    def test_spains_file(self):
        got = run_aquifers("""
            const { readFileSync } = await import('node:fs');
            const d = JSON.parse(readFileSync('sites/es/data/acuiferos.json', 'utf8'));
            const w = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8'));
            const rows = m.bodyRows(d), h = m.headline(d, w.owner);
            return { rows: rows.length, h, districts: m.districtRows(d).reduce((a, r) => a + r.of, 0),
                     poorInDistricts: m.districtRows(d).reduce((a, r) => a + r.poor, 0),
                     unknown: rows.filter((r) => r.conf === 0).length, facts: m.tableFacts(d, rows),
                     names: d.bodies.map((b) => b.name) };
        """)
        self.assertEqual(got["rows"], got["h"]["quant"])
        self.assertEqual(got["poorInDistricts"], got["h"]["quant"])
        self.assertEqual(got["districts"], got["h"]["of"])
        self.assertGreater(got["unknown"], 0)
        self.assertEqual(got["facts"]["unknown"], got["unknown"])
        self.assertGreater(got["facts"]["noHex"], 0)
        # no body is named by a code (the four of Fuerteventura take the CSV's names)
        self.assertFalse([n for n in got["names"] if re.fullmatch(r"(?i)es\d{2}[a-z]{2}\d{3}", n)])
        self.assertIn("Masa de la Cuenca de Gran Tarajal", got["names"])


def run_silos(body: str, data: list[str] | None = None):
    script = f"""
        import {{ readFileSync }} from 'node:fs';
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ lang: 'es', data: {json.dumps(data or [])} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/landSilos.js');
        const doc = JSON.parse(readFileSync('sites/es/data/silos.json', 'utf8'));
        const states = JSON.parse(readFileSync('sites/es/data/world.json', 'utf8')).states;
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class SilosSectionTest(unittest.TestCase):
    DOC = json.loads((ROOT / "sites" / "es" / "data" / "silos.json").read_text())

    def test_decades_add_up_to_the_units(self):
        got = run_silos("return m.decadeRows(doc).map((r) => [r.key, r.label, r.value]);")
        years = self.DOC["units"]["year"]
        self.assertEqual([(int(k), v) for k, _, v in got], sorted(Counter(y // 10 * 10 for y in years).items()))
        self.assertEqual(got[1][1], "Años 1950")

    def test_the_provinces_with_most(self):
        got = run_silos("return m.provinceRows(doc, states, 3).map((r) => [r.key, r.label, r.value, states[r.ref].fips]);")
        top = sorted(self.DOC["by_province"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        self.assertEqual([(k, v) for k, _, v, _ in got], top)
        self.assertTrue(all(k == fips for k, _, _, fips in got))
        self.assertEqual(got[0][1], "Toledo")

    def test_headline(self):
        got = run_silos("return m.headline(doc);")
        self.assertEqual(got, {"units": len(self.DOC["units"]["qid"]), "tonnes": 2684947, "owned": 146100})

    def test_a_map_without_the_file_never_loads_it(self):
        got = run_silos("""const asked = [];
            await m.mountSilos({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_malformed_file_removes_the_section(self):
        got = run_silos("""
            const removed = [];
            globalThis.document = { createElement: () => ({ remove: () => removed.push(true) }) };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            await m.mountSilos({ app: { loadData: () => Promise.resolve({ units: {} }) }, data: {}, el, link: {} });
            await m.mountSilos({ app: { loadData: () => Promise.reject(new Error('404')) }, data: {}, el, link: {} });
            return removed.length;""", data=["silos"])
        self.assertEqual(got, 2)


def run_scarcity(body: str, data: list[str] | None = None, lang: str = "es"):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {{ data: {json.dumps(data or [])}, lang: {json.dumps(lang)}, data_lang: 'es',
                                 locale: {json.dumps('es-ES' if lang == 'es' else 'en-GB')} }} }}, null);
        const m = await import('./web/js/ext/advisors/views/landScarcity.js');
        const {{ readFileSync }} = await import('node:fs');
        const doc = JSON.parse(readFileSync('sites/es/data/escasez.json', 'utf8'));
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE and (ROOT / "sites/es/data/escasez.json").exists(), "node is not installed or escasez.json not built")
class ScarcityTest(unittest.TestCase):
    """The «Escasez de agua» section (views/landScarcity.js, DECISIONS E420)."""

    def test_the_latest_month_and_its_sentences_pass_the_copy_rules(self):
        from pipeline.build.game_copy import web_problems
        for lang in ("es", "en"):
            got = run_scarcity("""const s = m.summary(doc), M = await import('./web/js/ext/escasez/model.js');
                const unitOf = M.unitIndex(doc, 30000);
                const cell = doc.cell_unit.find(([, , u]) => doc.units[u].names['2026'] === 'Limia')[0];
                return { s: [s.month, s.e, s.a, s.rows.length], lines: [...m.sentences(s),
                         m.hereSentence(doc, unitOf, cell, s.k)], off: m.hereSentence(doc, unitOf, -1, s.k) };""", lang=lang)
            self.assertEqual(got["s"], ["2026-10", 8, 13, 21])
            self.assertEqual(got["off"], "")
            self.assertIn("Limia", got["lines"][-1])
            for line in got["lines"]:
                with self.subTest(lang=lang, line=line):
                    self.assertEqual(web_problems(line, lang), [])

    def test_a_split_unit_names_its_polygon_and_its_worst_part(self):
        """Over the 2018 Órbigo polygon in October 2026 the map cannot tell Tuerto from Órbigo: the sentence names the
        polygon, says the 2026 plans split it and gives the worse part, Tuerto, in Emergencia."""
        for lang in ("es", "en"):
            got = run_scarcity("""const s = m.summary(doc), M = await import('./web/js/ext/escasez/model.js');
                const unitOf = M.unitIndex(doc, 30000);
                const cell = doc.cell_unit.find(([, , u]) => doc.units[u].code === 'ES020_03')[0];
                return m.hereSentence(doc, unitOf, cell, s.k);""", lang=lang)
            want = {"es": "Aquí está Órbigo, que los planes de 2026 parten en dos; la parte más grave, Tuerto, está en "
                          "Emergencia desde hace",
                    "en": "This hex is in Órbigo, which the 2026 plans split in two; its worse part, Tuerto, has been in "
                          "Emergencia for"}[lang]
            self.assertTrue(got.startswith(want), got)

    def test_units_that_paint_no_hex_are_named(self):
        """Dañador and Aguascebas, on alert in October 2026, are smaller than half a hex: the section says so."""
        from pipeline.build.game_copy import web_problems
        for lang, want in (("es", "Aguascebas y Dañador son más pequeñas que medio hexágono y no se pintan en el mapa."),
                           ("en", "Aguascebas and Dañador are smaller than half a hex and are not painted on the map.")):
            got = run_scarcity("const s = m.summary(doc); return m.noHexSentence(doc, s.rows);", lang=lang)
            self.assertEqual(got, want)
            self.assertEqual(web_problems(got, lang), [])

    def test_a_run_from_the_series_start_says_at_least(self):
        got = run_scarcity("""const s = m.summary(doc), M = await import('./web/js/ext/escasez/model.js');
            const unitOf = M.unitIndex(doc, 30000);
            const u = doc.units.findIndex((x) => x.code === 'ES030_07');
            const cell = doc.cell_unit.find(([, , v]) => v === u)[0];
            return [M.tip(doc, u, s.k).atLeast, m.hereSentence(doc, unitOf, cell, s.k)];""")
        self.assertTrue(got[0])
        self.assertIn("al menos", got[1])

    def test_a_map_without_the_file_never_loads_it(self):
        got = run_scarcity("""const asked = [];
            await m.mountScarcity({ app: { loadData: (n) => { asked.push(n); return Promise.resolve(null); } }, el: null });
            return asked;""")
        self.assertEqual(got, [])

    def test_a_malformed_file_removes_the_section(self):
        got = run_scarcity("""
            const removed = [];
            globalThis.document = { createElement: () => ({ remove: () => removed.push(true) }) };
            console.warn = () => {};
            const el = { appendChild: () => {} };
            await m.mountScarcity({ app: { loadData: () => Promise.resolve({ months: [] }) }, data: {}, el, link: {} });
            await m.mountScarcity({ app: { loadData: () => Promise.reject(new Error('404')) }, data: {}, el, link: {} });
            return removed.length;""", data=["escasez"])
        self.assertEqual(got, 2)


if __name__ == "__main__":
    unittest.main()
