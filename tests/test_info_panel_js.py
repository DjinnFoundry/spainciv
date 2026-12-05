"""The panels' stat rows (web/js/ui/infoPanel.js): a figure the country has neither for the place nor nationally is
left out, so Spain's panels no longer end in «Valor mediano de la vivienda –» (the INE publishes no median home value).
Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class AmenitiesTest(unittest.TestCase):
    def test_a_row_missing_here_and_nationally_is_left_out(self):
        script = """
            const { setCountry } = await import('./web/js/app/country.js');
            setCountry({ country: { id: 'es', lang: 'es', locale: 'es-ES', currency: 'EUR' } }, null);
            const { amenities } = await import('./web/js/ui/infoPanel.js');
            const n = { unemployment: 0.1, median_income: 30000, home_value: null, median_rent: 600, rent_burden: 0.2 };
            const html = (o) => amenities(o, n);
            const rows = (s) => (s.match(/class="stat-row"/g) || []).length;
            const cuenca = { unemployment: 0.12, median_income: 25000, home_value: null, median_rent: 400, rent_burden: 0.18 };
            const gap = { ...cuenca, median_income: null };
            console.log(JSON.stringify([rows(html(cuenca)), html(cuenca).includes('Valor mediano'), rows(html(gap))]));
        """
        res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        if res.returncode:
            raise AssertionError(res.stderr)
        # Four rows, no home value; a place missing a figure Spain has keeps its row («–» next to Spain's figure).
        self.assertEqual(json.loads(res.stdout), [4, False, 4])


if __name__ == "__main__":
    unittest.main()
