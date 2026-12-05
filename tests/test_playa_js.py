"""The lens «¿A cuánto la playa?» in the browser (web/js/ext/playa/index.js) on Spain's playa.json, driven by the
stand-in app of tests/js_app.py. Run with node; skipped without it."""

import json
import re
import unittest

from pipeline.core.paths import ROOT
from tests import js_app

DATA = ROOT / "sites" / "es" / "data"


def lens(lang: str = "es", data=("playa",), link: str = "#lens=playa_km", cells=(), fail=(), then: str = ""):
    """Install the extension on a map whose data lists `data`, open `link`, run `then` (JS, with `l`, the lens), and
    report the lens (and the tooltips of `cells`). The first request for a file in `fail` gives null, as app.loadData
    does when it fails."""
    locale = "es-ES" if lang == "es" else "en-IE"
    script = js_app.app_script("playa", list(data)) + f"""
        setCountry({{ country: {{ ...world.country, lang: '{lang}', locale: '{locale}', data: {json.dumps(list(data))} }} }}, null);
        const {{ makeGrid }} = await import('./web/js/hex.js');
        const {{ overlay }} = await import('./web/js/app/data.js');
        app.w.grid = makeGrid(world.grid);
        const loads = [], fail = new Set({json.dumps(list(fail))});
        app.loadData = async (n) => {{
          loads.push(n);
          if (fail.delete(n)) return null;
          const doc = read(n);
          return '{lang}' === 'es' ? doc : overlay(doc, read(`${{n}}.en`));
        }};
        await go({json.dumps(link)});
        for (let i = 0; i < 4; i++) await tick();
        const l = app.lensById.get('playa_km');
        const result = {{}};
        {then}
        const cells = read('cities');
        const cellOf = (id) => cells.find((c) => c.id === id)?.cell;
        out({{ installed: !!l, open: app.state.lens?.id ?? null, loads, touch: l?.touch_details ?? null, emoji: l?.emoji ?? null,
              others: [...app.lensById.values()].filter((o) => o !== l).map((o) => o.emoji),
              cellTips: l?.tip ? {json.dumps(list(cells))}.map((c) => l.tip(c)) : null,
              name: l?.name ?? null, heading: l?.heading ?? null, domain: l?.domain ?? null,
              description: l?.description ?? null, note: l?.note ?? null,
              onLand: l ? l.values.every((v, i) => (v == null) === (world.owner[i] < 0)) : null,
              tips: l?.tip ? ['28079', '46220', '52001'].map((id) => [cellOf(id), l.tip(cellOf(id))]) : null,
              sea: l?.tip ? l.tip(world.owner.indexOf(-1)) : null, ...result }});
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
        # Its own icon: 🏖️ is the Blue Flag beaches' lens.
        self.assertEqual(got["emoji"], "🌊")
        self.assertNotIn(got["emoji"], got["others"])
        self.assertIn("🏖️", got["others"])

    def expected(self, c, time):
        """The Spanish tooltip of hex `c` from playa.json, with the driving time as the regex `time`."""
        doc, place = self.doc, lambda k: re.escape(self.doc["places"][k])
        head = "En la costa: " if doc["km"][c] <= 5 else "El mar más cerca: costa de "
        drive = (f" · {time} en coche \\({doc['drive_km'][c]} km\\) desde {place(doc['drive_from'][c])} hasta la costa "
                 f"de {place(doc['drive_to'][c])}") if doc["drive_min"][c] else ""
        return f"^{re.escape(head)}{place(doc['coast'][c])}{drive}$"

    def test_tooltips_in_spanish(self):
        got = lens()
        (madrid, tip_madrid), (sagunto, tip_sagunto), (melilla, tip_melilla) = got["tips"]
        doc = self.doc
        self.assertTrue(got["touch"])
        self.assertRegex(tip_madrid, self.expected(madrid, r"\d h( \d+ min)?"))
        self.assertIn("(Valencia/València)", tip_madrid)
        # Sagunto's hex: 10 km from the sea, 8 min by car from Sagunt to the coast of Canet d'En Berenguer.
        self.assertEqual(tip_sagunto, "El mar más cerca: costa de Sagunt/Sagunto (Valencia/València) · 8 min en coche (6 km) "
                                      "desde Sagunt/Sagunto (Valencia/València) hasta la costa de Canet d'En Berenguer "
                                      "(Valencia/València)")
        self.assertRegex(tip_sagunto, self.expected(sagunto, "8 min"))
        self.assertEqual(tip_melilla, "En la costa: Melilla")
        self.assertEqual(doc["drive_min"][melilla], 0)

    def test_a_neighbours_shore_a_term_and_no_drive(self):
        doc = self.doc
        portugal = next(c for c, v in enumerate(doc["coast"]) if v is not None and doc["places"][v] == "Portugal"
                        and doc["drive_min"][c])
        term = next(c for c in doc["drive_term"] if doc["drive_min"][c] and doc["km"][c] > 5)
        still = next(c for c, v in enumerate(doc["drive_min"]) if v == 0 and doc["km"][c] > 5)
        tip_pt, tip_term, tip_still = lens(cells=[portugal, term, still])["cellTips"]
        self.assertTrue(tip_pt.startswith("El mar más cerca: costa de Portugal · "), tip_pt)
        self.assertIn(" desde término de ", tip_term)
        self.assertRegex(tip_still, self.expected(still, ""))
        self.assertNotIn("en coche", tip_still)

    def test_no_scale_before_the_data(self):
        got = lens(link="")
        self.assertEqual(got["loads"], [])
        self.assertIsNone(got["domain"])

    def test_tooltips_in_english(self):
        got = lens("en")
        self.assertEqual(got["name"], "How far to the beach?")
        self.assertEqual(got["heading"], "Kilometres to the sea")
        self.assertTrue(got["note"].startswith("Coast: "), got["note"])
        tip = got["tips"][0][1]
        self.assertRegex(tip, r"^Nearest sea: the coast of .+ · \d h( \d+ min)? by car \(\d+ km\) from Madrid to the coast of .+$")

    @unittest.skipUnless((DATA / "aguas.json").exists(), "sites/es/data/aguas.json is not built")
    def test_the_nearest_excellent_sea_water_with_aguas(self):
        aguas = json.loads((DATA / "aguas.json").read_text())
        near, pts = aguas["near_excellent_sea"], aguas["points"]
        got = lens(data=("playa", "aguas"))
        self.assertEqual(got["loads"], ["playa", "aguas"])
        for cell, tip in got["tips"]:
            k = near["point"][cell]
            place = aguas["places"][pts["municipality"][k]]
            self.assertTrue(tip.endswith(f" · Agua excelente más cerca: {pts['name'][k]}, {place}, a {near['km'][cell]} km"), tip)
            self.assertEqual(pts["kind"][k], 0)
            self.assertEqual(pts["class"][k], 0)
        en = lens("en", data=("playa", "aguas"))["tips"][0][1]
        self.assertRegex(en, r" · Nearest excellent water: .+, .+, \d+ km away$")
        self.assertNotIn("Agua excelente", lens()["tips"][0][1])  # without aguas.json, no line

    def test_a_failed_file_is_asked_again_the_next_time_the_lens_opens(self):
        reopen = """
            await setLens(null);
            await setLens('playa_km');
            for (let i = 0; i < 4; i++) await tick();"""
        got = lens(fail=["playa"])
        self.assertEqual(got["description"], "No se pudieron cargar las distancias al mar.")
        got = lens(fail=["playa"], then=reopen + reopen)
        self.assertEqual(got["loads"], ["playa", "playa"])  # then kept
        self.assertEqual(got["description"], self.doc["description"])
        self.assertTrue(got["onLand"])
        got = lens(data=("playa", "aguas"), fail=["aguas"], then=reopen + reopen)
        self.assertEqual(got["loads"], ["playa", "aguas", "playa", "aguas"])
        self.assertIn(" · Agua excelente más cerca: ", got["tips"][0][1])

    def test_nothing_without_the_data(self):
        got = lens(data=())
        self.assertFalse(got["installed"])
        self.assertEqual(got["loads"], [])


if __name__ == "__main__":
    unittest.main()
