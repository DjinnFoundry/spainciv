"""The phone's fold of the map's credit line (web/js/ext/credits, DECISIONS E330): a button that opens and closes the
data sources, only for a page with `phone_labels` and a credit line that has something to fold. Run with node."""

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
        body.appendChild(strip);
        const ext = await import('./web/js/ext/credits/index.js');
    """
    out = subprocess.run([NODE, "--input-type=module", "-e", prelude + script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


SPAIN = {"id": "es", "lang": "es", "phone_labels": True}


@unittest.skipUnless(NODE, "node is not installed")
class CreditsFoldTest(unittest.TestCase):
    def test_the_button_opens_and_closes_the_sources(self):
        got = run(SPAIN, """
            const btn = ext.install();
            const state = () => ({ open: strip.classList.contains('open'), aria: btn.getAttribute('aria-expanded'), label: btn.innerHTML });
            const a = state(); btn.click(); const b = state(); btn.click(); const c = state();
            out({ a, b, c, inStrip: btn.parentNode === strip, controls: btn.getAttribute('aria-controls'), type: btn.type });
        """)
        self.assertEqual((got["a"]["open"], got["a"]["aria"]), (False, "false"))
        self.assertTrue(got["a"]["label"].startswith("Fuentes y créditos "))
        self.assertEqual((got["b"]["open"], got["b"]["aria"]), (True, "true"))
        self.assertTrue(got["b"]["label"].startswith("Ocultar fuentes "))
        self.assertEqual(got["c"], got["a"])
        self.assertEqual((got["inStrip"], got["controls"], got["type"]), (True, "map-credits", "button"))
        self.assertIn('aria-hidden="true"', got["a"]["label"])  # the arrow is not read out

    def test_english_labels(self):
        got = run({**SPAIN, "lang": "en"}, "const btn = ext.install(); out(btn.innerHTML);")
        self.assertTrue(got.startswith("Sources and credits "))

    def test_nothing_without_the_flag_or_without_a_fold(self):
        got = run({"id": "us", "lang": "en"}, """
            const none = ext.install();
            setCountry({ country: { id: 'es', lang: 'es', phone_labels: true } }, null);
            strip.querySelectorAll('.mc-more').forEach((s) => s.remove());
            out([none, ext.install(), strip.querySelectorAll('button').length]);
        """)
        self.assertEqual(got, [None, None, 0])


if __name__ == "__main__":
    unittest.main()
