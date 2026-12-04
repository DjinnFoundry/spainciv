"""The advisors' shared footers (web/js/ext/advisors/core/view.js): the sources of a view, and the end of a view without
counties.json (the Población and Conocimiento advisors on Spain's map, which has no municipal data for them by design).
Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")
SOURCES = {"ine_padron": {"title": "Padrón", "publisher": "INE"}, "acs_1yr": {"title": "ACS", "publisher": "Census"}}


def run(country: dict, body: str):
    script = f"""
        const {{ setCountry }} = await import('./web/js/app/country.js');
        setCountry({{ country: {json.dumps(country)} }}, null);
        const m = await import('./web/js/ext/advisors/core/view.js');
        const sources = {json.dumps(SOURCES)};
        const data = {{ source: (id) => sources[id] ?? null }};
        console.log(JSON.stringify(await (async () => {{ {body} }})()));
    """
    res = subprocess.run([NODE, "--no-warnings", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True,
                         text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


SPAIN = {"id": "es", "lang": "es", "locale": "es-ES", "langs": {"es": "es-ES", "en": "en-ES"}}


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorFootersTest(unittest.TestCase):
    def test_spain_says_nothing_is_missing_and_cites_its_own_sources(self):
        html = run(SPAIN, "return m.noCountiesHtml(data, ['pep_population', 'ine_padron']);")
        self.assertNotIn("counties.json", html)
        self.assertNotIn("adv-empty", html)
        self.assertIn("<b>Padrón</b>, INE", html)

    def test_the_us_still_says_counties_json_is_not_built(self):
        html = run({"id": "us"}, "return m.noCountiesHtml(data, ['acs_1yr', 'ine_padron']);")
        self.assertIn('<p class="adv-empty pad">counties.json is not built', html)
        self.assertIn("<b>ACS</b>, Census", html)

    def test_a_footer_without_sources_of_this_map_has_no_empty_heading(self):
        html = run(SPAIN, "return m.sourcesHtml(data, ['acs_1yr_x']);")
        self.assertNotIn("<h4>", html)
        self.assertIn('data-pedia="Sources"', html)


if __name__ == "__main__":
    unittest.main()
