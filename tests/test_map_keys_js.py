"""The map by keyboard: web/js/hex.js arrowStep moves a cursor hex with the arrow
keys, and web/js/app/country.js applyCountryChrome makes #map focusable and takes the top bar's scroller out of the tab
order, on a country's page only, and keeps that page's own title. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class ArrowStepTest(unittest.TestCase):
    def test_left_and_right_stay_on_the_row_and_up_and_down_run_straight(self):
        got = run("""
            const { makeGrid, arrowStep } = await import('./web/js/hex.js');
            const g = makeGrid({ radius: 1, cols: 6, rows: 6 });
            const walk = (i, key, n) => { const out = [i]; for (let k = 0; k < n; k++) out.push(i = arrowStep(g, i, key)); return out; };
            const col = (i) => g.cx(i);
            console.log(JSON.stringify({
              right: walk(14, 'ArrowRight', 2), left: walk(14, 'ArrowLeft', 2),
              up: walk(32, 'ArrowUp', 4).map(col), down: walk(2, 'ArrowDown', 4).map(col),
              edge: [arrowStep(g, 0, 'ArrowLeft'), arrowStep(g, 0, 'ArrowUp'), arrowStep(g, 35, 'ArrowDown')],
              other: [arrowStep(g, 14, 'Enter'), arrowStep(g, -1, 'ArrowUp')],
            }));
        """)
        self.assertEqual(got["right"], [14, 15, 16])
        self.assertEqual(got["left"], [14, 13, 12])
        # Up from row 5 and down from row 0: the x of each step stays within half a hex of where it started.
        for xs in (got["up"], got["down"]):
            self.assertLessEqual(max(xs) - min(xs), 3 ** 0.5 / 2 + 1e-9, xs)
        self.assertEqual(got["edge"], [-1, -1, -1])
        self.assertEqual(got["other"], [-1, -1])


@unittest.skipUnless(NODE, "node is not installed")
class FocusableMapTest(unittest.TestCase):
    def chrome(self, country: str):
        return run(f"""
            const els = {{}};
            const el = (id) => (els[id] ||= {{ id, attrs: {{}}, tabIndex: -1, setAttribute(k, v) {{ this.attrs[k] = String(v); }} }});
            const doc = {{ documentElement: {{}}, body: {{ classList: {{ toggle() {{}} }} }}, getElementById: el,
                           querySelector: () => null }};
            const {{ setCountry, applyCountryChrome }} = await import('./web/js/app/country.js');
            setCountry({{ country: {{ id: {json.dumps(country)}, name: 'X', product: 'x', lang: 'es', locale: 'es-ES' }} }}, null);
            applyCountryChrome(doc);
            console.log(JSON.stringify([els.map?.tabIndex ?? null, els.map?.attrs.role ?? null, els.topbar?.attrs.tabindex ?? null]));
        """)

    def test_a_countrys_page_makes_the_map_a_tab_stop_and_the_bar_none(self):
        self.assertEqual(self.chrome("es"), [0, "application", "-1"])

    def test_the_title_is_the_pages_own_in_the_chosen_language(self):
        # applyCountryChrome wrote «spainciv — España» over the page's curated <title>; it now keeps the page's title
        # (the English one when English is chosen) and the h1 says the same.
        got = run("""
            const els = {};
            const el = (id) => (els[id] ||= { id, attrs: {}, tabIndex: -1, textContent: '', setAttribute(k, v) { this.attrs[k] = String(v); } });
            const doc = { documentElement: {}, body: { classList: { toggle() {} } }, getElementById: el, querySelector: () => null, title: '' };
            const { setCountry, applyCountryChrome } = await import('./web/js/app/country.js');
            const out = [];
            for (const page of [{ title: 'spainciv — España como mapa' }, {}]) {
              setCountry({ country: { id: 'es', name: 'España', product: 'spainciv', lang: 'es', locale: 'es-ES', ...page } }, null);
              applyCountryChrome(doc);
              out.push([doc.title, els['page-title'].textContent]);
            }
            console.log(JSON.stringify(out));
        """)
        self.assertEqual(got, [["spainciv — España como mapa"] * 2, ["spainciv — España"] * 2])

    def test_the_us_page_is_left_as_written(self):
        self.assertEqual(self.chrome("us"), [None, None, None])


class MouseFocusTest(unittest.TestCase):
    """A click focuses the map as well. The arrows then stepped the keyboard cursor instead of panning the map, as the
    Almanac's controls promise, and a key press drew the outline round the whole map: the cursor and the outline
    belong to focus from the keyboard only (.key-nav in web/js/main.js and web/css/style.css)."""

    main = (ROOT / "web/js/main.js").read_text()

    def handler(self, head: str) -> str:
        start = self.main.index(f'canvas.addEventListener("{head}')
        return self.main[start:self.main.index("\n  });", start)]

    def test_the_cursor_follows_only_focus_from_the_keyboard(self):
        self.assertIn('if (!keyNav(canvas.matches(":focus-visible"))) return;', self.handler("focus"))
        self.assertIn('canvas.addEventListener("pointerdown", () => keyNav(false));', self.main)
        self.assertIn("keyNav(false);", self.handler("blur"))
        guard = self.handler("keydown").split("\n")[1]
        self.assertIn('!canvas.classList.contains("key-nav")) return;', guard)

    def test_the_outline_is_drawn_for_keyboard_focus_only(self):
        css = (ROOT / "web/css/style.css").read_text()
        self.assertNotIn("#map:focus-visible", css)
        self.assertRegex(css, r"#map\.key-nav:focus \{ outline: 2px solid")


if __name__ == "__main__":
    unittest.main()
