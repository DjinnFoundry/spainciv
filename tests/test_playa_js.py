"""The lens «¿A cuánto la playa?» in the browser (web/js/ext/playa/index.js) on Spain's playa.json, driven by the
stand-in app of tests/js_app.py. Run with node; skipped without it."""

import json
import unittest

from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"


def lens(lang: str = "es", data=("playa",), link: str = "#lens=playa_km"):
    """Install the extension on a map whose data lists `data`, open `link`, and report the lens."""
    locale = "es-ES" if lang == "es" else "en-IE"
    script = js_app.app_script("playa", list(data)) + f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        app.w.grid = makeGrid(world.grid);
        const loads = [];
        app.loadData = async (n) => {{
          loads.push(n);
          const doc = read(n);
          return '{lang}' === 'es' ? doc : overlay(doc, read(`${{n}}.en`));
        }};
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('playa_km');
        const cells = read('cities');
        const cellOf = (id) => cells.find((c) => c.id === id)?.cell;
        out({{ installed: !!l, open: app.state.lens?.id ?? null, loads,
              name: l?.name ?? null, heading: l?.heading ?? null, domain: l?.domain ?? null,
              description: l?.description ?? null, note: l?.note ?? null,
              onLand: l ? l.values.every((v, i) => (v == null) === (world.owner[i] < 0)) : null,
              tips: l?.tip ? ['28079', '46220', '52001'].map((id) => [cellOf(id), l.tip(cellOf(id))]) : null,
              sea: l?.tip ? l.tip(world.owner.indexOf(-1)) : null }});
    """
    return js_app.run(script)


@unittest.skipUnless(js_app.NODE, "node is not installed")
@unittest.skipUnless((DATA / "playa.json").exists(), "sites/es/data/playa.json is not built")
class PlayaLensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((DATA / "playa.json").read_text())

    def test_the_link_opens_the_lens_and_loads_the_file_once(self):
        got = lens()
        self.assertTrue(got["installed"])
        self.assertEqual(got["open"], "playa_km")
        self.assertEqual(got["loads"], ["playa"])
        self.assertTrue(got["onLand"])
        self.assertEqual(got["domain"], [0, max(v for v in self.doc["km"] if v is not None)])
        self.assertEqual(got["description"], self.doc["description"])
        self.assertEqual(got["sea"], "")

    def test_tooltips_in_spanish(self):
        got = lens()
        (madrid, tip_madrid), (sagunto, tip_sagunto), (melilla, tip_melilla) = got["tips"]
        doc = self.doc
        self.assertRegex(tip_madrid, r"^El mar más cerca: costa de .+ \(Valencia/València\) · \d h( \d+ min)? en coche "
                                     r"\(\d+ km\) hasta .+$")
        self.assertIn(f"({doc['drive_km'][madrid]} km)", tip_madrid)
        self.assertTrue(tip_sagunto.startswith("En la costa: ") or tip_sagunto.startswith("El mar más cerca"), tip_sagunto)
        self.assertEqual(tip_melilla, "En la costa: Melilla")
        self.assertEqual(doc["drive_min"][melilla], 0)

    def test_tooltips_in_english(self):
        got = lens("en")
        self.assertEqual(got["name"], "How far to the beach?")
        self.assertEqual(got["heading"], "Kilometres to the sea")
        self.assertTrue(got["note"].startswith("Coast: "), got["note"])
        tip = got["tips"][0][1]
        self.assertRegex(tip, r"^Nearest sea: the coast of .+ · \d h( \d+ min)? by car \(\d+ km\) to .+$")

    def test_nothing_without_the_data(self):
        got = lens(data=())
        self.assertFalse(got["installed"])
        self.assertEqual(got["loads"], [])


if __name__ == "__main__":
    unittest.main()
