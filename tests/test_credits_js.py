"""The phone's fold of the map's credit line (web/js/ext/credits, DECISIONS E330, F137): the strip starts open, so
OpenStreetMap's credit shows when the map first paints, folds by itself on the first use of the map, and has a button
that opens and closes it; only for a page with `credits_fold` and a credit line that has something to fold. Run with
node."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.dom_shim import DOM

NODE = shutil.which("node")


def run(settings: dict, script: str):
    prelude = DOM + f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {json.dumps(settings)} }}, null);
        const strip = el('p', {{ id: 'map-credits', class: 'map-credits' }},
          el('span', {{ class: 'mc-more' }}, 'Datos: INE · '), 'Límites: ANE, CC BY 4.0', el('span', {{ class: 'mc-more' }}, ' · usaciv'));
        const map = el('canvas', {{ id: 'map' }});
        body.append(strip, map);
        const ext = await import('./web/js/ext/credits/index.js');
    """
    out = subprocess.run([NODE, "--input-type=module", "-e", prelude + script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


SPAIN = {"id": "es", "lang": "es", "credits_fold": True}


@unittest.skipUnless(NODE, "node is not installed")
class CreditsFoldTest(unittest.TestCase):
    def test_it_starts_open_and_the_button_opens_and_closes_the_sources(self):
        got = run(SPAIN, """
            const btn = ext.install();
            const state = () => ({ open: strip.classList.contains('open'), aria: btn.getAttribute('aria-expanded'), label: btn.innerHTML });
            const a = state(); btn.click(); const b = state(); btn.click(); const c = state();
            out({ a, b, c, inStrip: btn.parentNode === strip, controls: btn.getAttribute('aria-controls'), type: btn.type,
                  foldable: strip.classList.contains('foldable') });
        """)
        self.assertEqual((got["a"]["open"], got["a"]["aria"]), (True, "true"))
        self.assertTrue(got["a"]["label"].startswith("Ocultar fuentes "))
        self.assertEqual((got["b"]["open"], got["b"]["aria"]), (False, "false"))
        self.assertTrue(got["b"]["label"].startswith("Fuentes y créditos "))
        self.assertEqual(got["c"], got["a"])
        self.assertEqual((got["inStrip"], got["controls"], got["type"], got["foldable"]), (True, "map-credits", "button", True))
        self.assertIn('aria-hidden="true"', got["a"]["label"])  # the arrow is not read out

    def test_the_first_use_of_the_map_folds_it_once(self):
        # A pan or tap (pointerdown), a wheel zoom, or a map key with focus on the page folds it; a key typed in a
        # control does not; after the first fold, a strip opened again with the button stays open.
        got = run(SPAIN, """
            const res = {};
            for (const [name, go] of [
              ['pointer', () => fire(map, 'pointerdown')],
              ['wheel', () => fire(map, 'wheel')],
              ['key', () => fire(body, 'keydown', { key: 'W' })],
              ['arrow', () => fire(body, 'keydown', { key: 'ArrowLeft' })],
            ]) {
              strip.querySelectorAll('button').forEach((b) => b.remove());
              const btn = ext.install();
              go();
              res[name] = strip.classList.contains('open');
              btn.click();
              fire(map, 'pointerdown');
              res[name + 'Again'] = strip.classList.contains('open');
            }
            strip.querySelectorAll('button').forEach((b) => b.remove());
            ext.install();
            const input = el('input');
            body.appendChild(input);
            fire(input, 'keydown', { key: 'w' });
            fire(body, 'keydown', { key: 'q' });
            res.typed = strip.classList.contains('open');
            out(res);
        """)
        for name in ("pointer", "wheel", "key", "arrow"):
            self.assertFalse(got[name], name)
            self.assertTrue(got[name + "Again"], name)
        self.assertTrue(got["typed"])

    def test_english_labels(self):
        got = run({**SPAIN, "lang": "en"}, "const btn = ext.install(); const open = btn.innerHTML; btn.click(); out([open, btn.innerHTML]);")
        self.assertTrue(got[0].startswith("Hide sources "), got)
        self.assertTrue(got[1].startswith("Sources and credits "), got)

    def test_what_a_phone_pins_under_the_top_bar_goes_below_the_strip(self):
        # --credits-h is the strip's height where a phone puts it under the top bar (open, then folded), and 0 on a
        # wider screen, where it sits at the bottom; the city view's key and the map cards add it to their top.
        got = run(SPAIN, """
            const vars = {};
            document.documentElement = { style: { setProperty: (k, v) => (vars[k] = v) } };
            globalThis.innerHeight = 844;
            let rect = { top: 40, height: 72 };
            strip.getBoundingClientRect = () => rect;
            const observed = [];
            globalThis.ResizeObserver = class { constructor(f) { this.f = f; } observe(e) { observed.push(this.f); } };
            const btn = ext.install();
            const open = vars['--credits-h'];
            rect = { top: 40, height: 31 }; btn.click(); observed[0]();
            const folded = vars['--credits-h'];
            const footBefore = vars['--credits-foot-h'];
            rect = { top: 870, height: 28 }; observed[0]();
            out([open, folded, vars['--credits-h'], footBefore, vars['--credits-foot-h']]);
        """)
        # At the foot of a wide screen the height goes to --credits-foot-h: a left dock lifts the minimap above it.
        self.assertEqual(got, ["72px", "31px", "0px", "0px", "28px"])
        css = (ROOT / "web/css/cityview.css").read_text() + (ROOT / "web/css/style.css").read_text()
        self.assertIn(".cv-maplegend { top: calc(var(--topbar-h) + var(--credits-h, 0px) + 6px);", css)
        self.assertIn(".map-cards { top: calc(var(--topbar-h) + var(--credits-h, 0px) + 6px);", css)
        self.assertIn("bottom: calc(12px + min(var(--credits-foot-h, 0px), var(--dock-left, 0px)));", css)

    def test_nothing_without_the_flag_or_without_a_fold(self):
        got = run({"id": "us", "lang": "en"}, """
            const none = ext.install();
            setCountry({ country: { id: 'es', lang: 'es', phone_labels: true } }, null);
            const labelsOnly = ext.install();
            setCountry({ country: { id: 'es', lang: 'es', credits_fold: true } }, null);
            strip.querySelectorAll('.mc-more').forEach((s) => s.remove());
            out([none, labelsOnly, ext.install(), strip.querySelectorAll('button').length]);
        """)
        self.assertEqual(got, [None, None, None, 0])


if __name__ == "__main__":
    unittest.main()
