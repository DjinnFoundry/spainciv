"""The City View's census residents in the browser code (web/js/ext/cityView/vecinos.js; DECISIONS A168, E451): ten
figures and ten numbered cards, «Otros diez» through the three sets and back, the highlight from a figure or a card,
the figure's hair by the card's sex, the fold with the area's exact figures, the note of an area with no identified
municipality, and the Spanish file read end to end. The US path (citizens.js)
is covered by tests/test_citizens.py and tests/test_city_view.py. Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PHRASES = {"who": [f"Edad {i}, nacida aquí." for i in range(30)], "study": ["Estudió."], "work": ["Trabaja."],
           "home": ["Vive sola."]}
PEOPLE = [{"row": "workforce" if i % 3 else "age", "fig": "healer" if i % 3 else "child", "sex": "wm"[i % 2],
           "p": [i, 0 if i % 3 else -1, 0 if i % 3 else -1, 0]} for i in range(30)]
DATA = {"version": 1, "year": 2021, "vintage": "INE 2021", "sources": ["ine_censo2021_microdatos"],
        "rule": {"k": 3, "min_municipality": 10000, "age_band": 5, "top_band": 85, "per_city": 30, "shown": 10,
                 "text": "Regla."},
        "phrases": PHRASES,
        "cities": {"A": {"sample": 25344, "eligible": 11226, "munis": 1, "members": 3, "people": PEOPLE}, "B": None}}


def run(body: str, lang: str = "es"):
    script = f"""
        import {{ setCountry }} from './web/js/app/country.js';
        setCountry({{ country: {{ id: 'es', lang: '{lang}', locale: '{lang}-ES' }} }}, null);
        const v = await import('./web/js/ext/cityView/vecinos.js');
        const data = {json.dumps(DATA)};
        const out = (x) => console.log(JSON.stringify(x));
        const count = (html, re) => (html.match(re) || []).length;
        {body}
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class VecinosTest(unittest.TestCase):
    def test_ten_figures_and_ten_cards(self):
        got = run("""
            const html = v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data);
            out({ figs: count(html, /class="cv-fig"/g), cards: count(html, /class="vz-card"/g), html });
        """)
        self.assertEqual((got["figs"], got["cards"]), (10, 10))
        html = got["html"]
        self.assertIn("Edad 0, nacida aquí. Vive sola.", html)  # a child: who and household only
        self.assertIn("Edad 1, nacida aquí. Estudió. Trabaja. Vive sola.", html)
        self.assertIn('aria-label="2. Edad 1, nacida aquí."', html)
        self.assertNotIn("Edad 10,", html)
        self.assertIn('aria-live="polite"', html)
        self.assertIn("Grupo 1 de 3", html)
        self.assertIn("Otros diez", html)

    def test_ten_more_goes_through_the_three_sets_and_back(self):
        got = run("""
            const html = v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data);
            const box = { innerHTML: html, dataset: {}, classList: { toggle() {} }, querySelectorAll: () => [],
                          addEventListener() {} };
            const more = { on: [], addEventListener(type, f) { this.on.push(f); } };
            const host = { isConnected: true, querySelector: (s) => (s === '[data-vz-set]' ? box : s === '[data-vz-more]' ? more : null) };
            v.mountVecinos(host, { city: { id: 'A' } }, data);
            const seen = [];
            for (let k = 0; k < 3; k++) {
              more.on.forEach((f) => f());
              seen.push([box.dataset.vzSet, (box.innerHTML.match(/Grupo \\d de \\d/) || [''])[0],
                         (box.innerHTML.match(/Edad (\\d+),/) || ['', ''])[1]]);
            }
            out(seen);
        """)
        self.assertEqual(got, [["1", "Grupo 2 de 3", "10"], ["2", "Grupo 3 de 3", "20"], ["0", "Grupo 1 de 3", "0"]])

    def test_figures_carry_the_sex_and_cards_take_focus(self):
        got = run("out(v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data));")
        self.assertEqual(re.findall(r'data-sex="(\w)"', got)[:3], ["w", "m", "w"])
        self.assertEqual(got.count('class="vz-card" tabindex="0"'), 10)

    def test_a_figure_or_a_card_lights_both_and_a_tapped_figure_brings_its_card_into_view(self):
        got = run("""
            const el = (cls, i) => ({ cls, dataset: { i: String(i) }, lit: false, scrolled: 0,
              classList: { contains: (c) => c === cls, toggle(c, on) { if (c === 'lit') el.self[cls + i].lit = on; } },
              closest(sel) { return sel.split(',').some((s) => s.trim().startsWith('.' + cls)) ? this : null; },
              scrollIntoView(o) { this.scrolled++; this.how = o; } });
            el.self = {};
            for (let i = 0; i < 10; i++) for (const c of ['cv-fig', 'vz-card']) el.self[c + i] = el(c, i);
            const all = Object.values(el.self);
            const on = {};
            const box = { dataset: {}, classList: { toggle() {} }, addEventListener(t, f) { on[t] = f; },
              querySelectorAll: (s) => (s.includes('[data-i]') ? all : []),
              querySelector: (s) => all.find((e) => s === `.vz-card[data-i="${e.dataset.i}"]` && e.cls === 'vz-card') || null };
            const host = { isConnected: true, querySelector: (s) => (s === '[data-vz-set]' ? box : null) };
            v.mountVecinos(host, { city: { id: 'A' } }, data);
            const lit = () => all.filter((e) => e.lit).map((e) => e.cls + e.dataset.i).sort();
            const seen = [];
            on.pointerover({ target: el.self['vz-card4'] }); seen.push(lit());
            on.focusin({ target: el.self['vz-card6'] }); seen.push(lit());
            on.click({ target: el.self['vz-card2'] }); seen.push([lit(), el.self['vz-card2'].scrolled]);
            on.click({ target: el.self['cv-fig7'] }); seen.push([lit(), el.self['vz-card7'].scrolled, el.self['vz-card7'].how]);
            on.click({ target: el.self['cv-fig7'] }); seen.push([lit(), el.self['vz-card7'].scrolled]);
            out(seen);
        """)
        self.assertEqual(got[0], ["cv-fig4", "vz-card4"])
        self.assertEqual(got[1], ["cv-fig6", "vz-card6"])
        self.assertEqual(got[2], [["cv-fig2", "vz-card2"], 0])  # a tapped card is already in view
        self.assertEqual(got[3], [["cv-fig7", "vz-card7"], 1, {"block": "nearest"}])
        self.assertEqual(got[4], [[], 1])  # a second tap lets go

    def test_ten_more_after_a_tap_leaves_the_new_set_undimmed(self):
        got = run("""
            const cls = (set = new Set()) => ({ set, toggle(c, on) { (on ?? !set.has(c)) ? set.add(c) : set.delete(c); },
                                                contains: (c) => set.has(c) });
            const els = () => [...box.innerHTML.matchAll(/class="(cv-fig|vz-card)"[^>]*data-i="(\\d)"/g)];
            let nodes = [];
            const box = { dataset: {}, classList: cls(), on: {}, addEventListener(t, f) { this.on[t] = f; },
              set innerHTML(h) { this.html = h; nodes = []; }, get innerHTML() { return this.html; },
              querySelectorAll(s) {
                if (!s.includes('[data-i]')) return [];
                if (!nodes.length) nodes = els().map(([, c, i]) => ({ cls: c, dataset: { i }, classList: cls(),
                  closest() { return this; } }));
                return nodes;
              },
              querySelector: () => null };
            box.innerHTML = v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data).match(/<div class="vz-set"[^>]*>([\\s\\S]*?)<\\/ol>/)[1];
            const more = { on: [], addEventListener(t, f) { this.on.push(f); } };
            const host = { isConnected: true, querySelector: (s) => (s === '[data-vz-set]' ? box : s === '[data-vz-more]' ? more : null) };
            v.mountVecinos(host, { city: { id: 'A' } }, data);
            const fig3 = box.querySelectorAll('[data-i]').find((e) => e.cls === 'cv-fig' && e.dataset.i === '3');
            box.on.click({ target: fig3 });
            const before = [box.classList.contains('focus'), box.querySelectorAll('[data-i]').filter((e) => e.classList.contains('lit')).length];
            more.on.forEach((f) => f());
            out({ before, after: [box.classList.contains('focus'),
                                  box.querySelectorAll('[data-i]').filter((e) => e.classList.contains('lit')).length] });
        """)
        self.assertEqual(got["before"], [True, 2])
        self.assertEqual(got["after"], [False, 0])

    def test_the_figure_hair_follows_the_sex_and_the_us_rows_keep_theirs(self):
        res = subprocess.run([NODE, "--input-type=module", "-e", """
            const { citizenSVG } = await import('./web/js/render/art/people.js');
            const long = 'M8.3 7.2c', short = 'M8.5 6.6c';
            const has = (svg, d) => svg.includes(`d="${d}`);
            const out = {};
            for (const kind of ['young', 'midlife', 'scholar', 'child', 'elder']) {
              const [none, w, m] = [{}, { sex: 'w' }, { sex: 'm' }].map((o) => citizenSVG(kind, o));
              out[kind] = { none: [has(none, long), has(none, short)], w: [has(w, long), has(w, short)],
                            m: [has(m, long), has(m, short)], paths: [none, w, m].map((s) => (s.match(/<path /g) || []).length) };
            }
            console.log(JSON.stringify(out));
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        got = json.loads(res.stdout)
        self.assertEqual(got["young"], {"none": [True, False], "w": [True, False], "m": [False, True],
                                        "paths": got["young"]["paths"]})
        self.assertEqual(got["midlife"]["none"], [False, True])
        self.assertEqual((got["midlife"]["w"], got["midlife"]["m"]), ([True, False], [False, True]))
        self.assertEqual(got["scholar"]["m"], [False, True])
        child = got["child"]["paths"]
        self.assertEqual((child[0], child[1] - child[0], child[2]), (child[0], 2, child[0]))  # a girl gets two bunches
        # an older woman's grey hair is long, an older man's short and grey; without a sex the figure is as drawn
        self.assertEqual((got["elder"]["none"], got["elder"]["w"], got["elder"]["m"]),
                         ([False, False], [True, False], [False, False]))
        self.assertEqual(len(set(got["elder"]["paths"])), 1)

    def test_the_fold_gives_the_exact_figures(self):
        got = run("out(v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data));")
        fold = re.search(r"<details.*</details>", got, re.S).group()
        for text in ("25.344", "11.226 de ellas", "1 de sus 3", "10.000", "Regla.", "INE 2021", "CC BY 4.0"):
            self.assertIn(text, fold)
        all3 = run("data.cities.A.members = 3; data.cities.A.munis = 3; out(v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data));")
        self.assertIn("los municipios del área (el INE los identifica todos)", all3)
        one = run("data.cities.A.members = 1; out(v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data));")
        self.assertIn("personas en el municipio del área.", one)
        self.assertNotIn("1 de sus 1", one)
        en = run("out(v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, data));", lang="en")
        self.assertIn("Ten more", en)

    def test_an_area_without_identified_municipalities_says_why(self):
        got = run("""out([v.vecinosHtml({ city: { id: 'B', name: 'Ávila' } }, data),
                         v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, undefined),
                         v.vecinosHtml({ city: { id: 'A', name: 'Vitoria' } }, null)]);""")
        self.assertIn("vz-none", got[0])
        self.assertIn("Ávila", got[0])
        self.assertIn("10.000", got[0])
        self.assertNotIn("cv-fig", got[0])
        self.assertIn("Cargando", got[1])
        self.assertIn("No hay datos de ciudadanos", got[2])

    def test_spains_file_reads_end_to_end(self):
        got = run("""
            const { readFileSync } = await import('node:fs');
            const d = JSON.parse(readFileSync('sites/es/data/vecinos.json', 'utf8'));
            const cities = JSON.parse(readFileSync('sites/es/data/cities.json', 'utf8'));
            const html = cities.map((c) => v.vecinosHtml({ city: c }, d));
            out({ n: cities.length, full: html.filter((h) => (h.match(/class="vz-card"/g) || []).length === 10).length,
                  empty: html.filter((h) => /<span>\\s*<\\/span>|undefined/.test(h)).length });
        """)
        self.assertEqual(got["full"], got["n"])
        self.assertEqual(got["empty"], 0)


if __name__ == "__main__":
    unittest.main()
