"""Every lens of the map cites a source of its own country (DECISIONS A125, A126). The built lenses are checked by
`pipeline check` (tests/test_check.py); here, the lenses made in the browser: the advisors' (web/js/ext/advisors/core/
lenses.js), on each country's data, and the extensions' (web/js/ext/*/index.js), which only Spain has. The legend
prints the bare id of a source it cannot find, so a US id on the Spanish map shows as «pep_population»."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from pipeline.core.source import Source
from pipeline.sources import sources_for

NODE = shutil.which("node")
ES, US = ROOT / "sites/es/data", ROOT / "web/data"


def source_ids(data_dir):
    return {s["id"] for s in json.loads((data_dir / "sources.json").read_text())}


def advisor_sources(data_dir):
    """The source of each advisor lens and economic field, built from the country's data as the advisors build it."""
    script = """
        import { readFileSync } from 'node:fs';
        const read = (n) => JSON.parse(readFileSync(`DIR/${n}.json`, 'utf8'));
        const world = read('world');
        const { setCountry } = await import('./web/js/app/country.js');
        setCountry(world, null);
        const { buildData } = await import('./web/js/ext/advisors/core/data.js');
        const { growthLens, scienceLens } = await import('./web/js/ext/advisors/core/lenses.js');
        const app = { data: { cities: read('cities'), states: read('states'), nation: read('nation'), sources: read('sources') },
                      w: { grid: { size: world.owner.length }, raw: { owner: world.owner, county: world.county } } };
        const data = buildData(app);
        console.log(JSON.stringify({
          lenses: Object.fromEntries([growthLens(data, 'states'), growthLens(data, 'metros'), scienceLens(data)].map((l) => [l.id, l.source])),
          fields: Object.fromEntries(data.levels.states.fields.map((f) => [f.key, f.source])),
        }));
    """.replace("DIR", str(data_dir.relative_to(ROOT)))
    res = subprocess.run([NODE, "--no-warnings", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True,
                         text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class AdvisorLensSourcesTest(unittest.TestCase):
    def test_spain_cites_its_own_sources(self):
        got = advisor_sources(ES)
        self.assertEqual(got["lenses"], {"adv-growth-states": "ine_padron", "adv-growth-metros": "ine_padron",
                                         "adv-science-share": "ine_imasd"})
        nation = json.loads((ES / "nation.json").read_text())
        for key, src in nation["field_sources"].items():
            self.assertEqual(got["fields"][key], src, key)
        self.assertLessEqual(set(got["lenses"].values()) | set(nation["field_sources"].values()), source_ids(ES))

    def test_the_us_keeps_its_sources(self):
        got = advisor_sources(US)
        self.assertEqual(got["lenses"], {"adv-growth-states": "pep_population", "adv-growth-metros": "pep_population",
                                         "adv-science-share": "acs_1yr"})
        self.assertEqual({k: got["fields"][k] for k in ("population", "growth", "gdp", "median_income", "y_science")},
                         {"population": "acs_1yr", "growth": "pep_population", "gdp": "bea_gdp",
                          "median_income": "acs_1yr", "y_science": "acs_1yr"})
        self.assertLessEqual(set(got["lenses"].values()), source_ids(US))


# A source id in an extension's lens: `source: "id"`, `also_sources: ["id", …]` or a SOURCE constant (a string or a
# map of strings). A source written as t("…") is a text, not an id (mudarte's «Cálculo del panel»).
LITERAL = re.compile(r'\bsource:\s*"([a-z0-9_]+)"')
ALSO = re.compile(r"\balso_sources:\s*\[([^\]]*)\]")
CONSTANT = re.compile(r"\bconst SOURCE\s*=\s*([^;]+);")
ID = re.compile(r'"([a-z0-9_]+)"')


def extension_sources():
    """{extension folder: set of source ids its lenses cite}, for every extension that adds a lens, to the picker or
    to a panel only (cazador's atlas lenses)."""
    out = {}
    for path in sorted((ROOT / "web/js/ext").glob("*/index.js")):
        code = path.read_text()
        if "addLens" not in code and "lensPanel(" not in code:
            continue
        ids = set(LITERAL.findall(code))
        for group in ALSO.findall(code) + CONSTANT.findall(code):
            ids |= set(ID.findall(group))
        out[path.parent.name] = ids
    return out


class ExtensionLensSourcesTest(unittest.TestCase):
    def test_every_extension_lens_cites_a_spanish_source(self):
        # A source that can be held (licence undecided) is not in the Almanac while held, and its lens has no data to
        # install from either.
        known = source_ids(ES) | {s.id for s in sources_for("es") if type(s).held is not Source.held}
        found = extension_sources()
        self.assertGreaterEqual(len(found), 15)  # the scan still finds the extensions' lenses
        for ext, ids in found.items():
            with self.subTest(ext):
                self.assertLessEqual(ids, known)

    def test_the_scan_reads_each_way_of_writing_a_source(self):
        found = extension_sources()
        self.assertIn("noaa_solar", found["sun"])  # const SOURCE = "…"
        self.assertIn("hora_oficial", found["sun"])  # the clock's law, also_sources
        self.assertEqual(found["clima"] & {"aemet_rocio", "omm_normales_es"}, {"aemet_rocio", "omm_normales_es"})  # a map
        self.assertIn("aforos_navarra", found["traffic"])  # also_sources
        self.assertIn("audes", found["mudarte"])
        self.assertEqual(found["cazador"], {"bdn_ieet"})  # a panel's own lenses, not in the picker (A126)


if __name__ == "__main__":
    unittest.main()
