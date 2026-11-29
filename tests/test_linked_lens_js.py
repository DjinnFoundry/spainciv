"""The lens a URL write keeps while the page loads (web/js/app/linkedLens.js, DECISIONS A61), on the lens ids of both
maps: a link's lens that an extension adds stays until the extensions have installed. Run with node; skipped
without it."""

import json
import unittest

from pipeline.core.paths import ROOT
from tests.js_app import NODE, run


def kept(cases):
    """linkedLens(url lens, the map's lenses.json ids, ready) for each [map, url lens, ready]."""
    files = {"es": "sites/es/data/lenses.json", "us": "web/data/lenses.json"}
    known = {k: [l["id"] for l in json.loads((ROOT / f).read_text())["lenses"]] for k, f in files.items()}
    return run(f"""
        const {{ linkedLens }} = await import('./web/js/app/linkedLens.js');
        const known = Object.fromEntries(Object.entries({json.dumps(known)}).map(([k, ids]) => [k, new Set(ids)]));
        console.log(JSON.stringify({json.dumps(cases)}.map(([map, id, ready]) => linkedLens(id, known[map], ready))));
    """)


@unittest.skipUnless(NODE, "node is not installed")
class LinkedLensTest(unittest.TestCase):
    def test_an_extension_lens_stays_until_the_extensions_are_in(self):
        self.assertEqual(kept([["es", "proyeccion_mayores", False], ["es", "rail_madrid", False],
                               ["us", "adv-science-share", False]]),
                         ["proyeccion_mayores", "rail_madrid", "adv-science-share"])

    def test_once_they_are_in_the_active_lens_decides(self):
        self.assertEqual(kept([["es", "proyeccion_mayores", True], ["us", "adv-science-share", True]]), [None, None])

    def test_a_lens_the_map_already_has_is_never_kept(self):
        # A built-in lens the user has just turned off must leave the URL at once, on either map.
        self.assertEqual(kept([["es", "density", False], ["us", "income", False]]), [None, None])

    def test_no_lens_in_the_url(self):
        self.assertEqual(kept([["es", None, False], ["us", "", False]]), [None, None])


if __name__ == "__main__":
    unittest.main()
