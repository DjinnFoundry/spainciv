"""The map-art switches of web/js/ext/layers/index.js (roads, rail, ports and airports, military, wonders, trade routes)
on the stand-in app of tests/js_app.py, with a network that can fail (js_app.FLAKY): a failed request keeps the
switches and is asked again when one of them turns on (DECISIONS A477). Run with node; skipped without it."""

import unittest

from tests import js_app

FILES = ["infrastructure", "military", "wonders", "trade"]

# The extension with the Map menu's switches as plain objects (`toggles`, by id), a draw counter and the world the model
# places its sites on. `eager(names)` is main.js's load right after the first frame: app.data[name] is what came back.
APP = """
globalThis.Path2D ??= class { moveTo() {} lineTo() {} quadraticCurveTo() {} bezierCurveTo() {} arc() {} closePath() {} };
console.warn = () => {};
app.w = (await import('./web/js/world.js')).prepareWorld(world, app.data.cities, {});
const toggles = new Map();
let draws = 0;
app.requestDraw = () => draws++;
Object.assign(app.ui, {
  addMapToggle(tg) { toggles.set(tg.id, tg); tg.set(tg.default); return () => toggles.delete(tg.id); },
  refreshMapToggles() {},
});
const eager = async (names) => { for (const n of names) app.data[n] = await app.loadData(n); };
const flip = (id, v) => toggles.get(id).set(v);
const note = (id) => toggles.get(id).note();
const model = () => app.mapArt.model;
"""


def script(files: list[str], body: str) -> str:
    return js_app.app_script("layers", files) + js_app.FLAKY + APP + body


@unittest.skipUnless(js_app.NODE, "node is not installed")
class LayersTest(unittest.TestCase):
    def test_a_failed_request_at_startup_keeps_the_switch_and_is_asked_again(self):
        got = js_app.run(script(FILES, """
            down.add('military').add('trade');
            await eager(['infrastructure', 'military', 'wonders', 'trade']);
            await go('');
            const failed = { ids: [...toggles.keys()], military: note('military'), trade: note('trade'),
                             forts: model().installations.length, asked: [...asked] };
            down.clear();
            flip('military', false);
            flip('military', true);
            flip('trade', true);
            await settle();
            const again = { military: note('military'), trade: note('trade'), forts: model().installations.length > 0,
                            routes: model().routes.length > 0, asked: asked.slice(failed.asked.length) };
            flip('military', false);
            flip('military', true);  // loaded: not asked again
            await settle();
            out({ failed, again, after: asked.length - failed.asked.length });
        """))
        failed = got["failed"]
        self.assertEqual(failed["ids"], ["roads", "rail", "hubs", "military", "wonders", "trade"])
        self.assertEqual(failed["military"], "<p>No se ha podido cargar esta capa; apaga y enciende el interruptor para "
                                             "reintentar.</p>")
        self.assertEqual(failed["trade"], failed["military"])
        self.assertEqual(failed["forts"], 0)
        self.assertEqual(failed["asked"], FILES)  # main.js's eager load; the extension took what came back
        self.assertEqual(got["again"], {"military": "", "trade": "", "forts": True, "routes": True,
                                        "asked": ["military", "trade"]})
        self.assertEqual(got["after"], 2)

    def test_a_request_that_fails_after_install_is_asked_again_too(self):
        got = js_app.run(script(FILES, """
            down.add('wonders');
            await go('');
            const failed = note('wonders');
            down.clear();
            flip('wonders', false);
            flip('wonders', true);
            await settle();
            out({ failed, now: note('wonders'), wonders: model().wonders.length > 0, asked });
        """))
        self.assertTrue(got["failed"])
        self.assertEqual(got["now"], "")
        self.assertTrue(got["wonders"])
        self.assertEqual(got["asked"], FILES + ["wonders"])

    def test_a_map_without_a_file_has_no_switch_for_it(self):
        got = js_app.run(script(["infrastructure", "wonders"], """
            await go('');
            out({ ids: [...toggles.keys()], asked, notes: [...toggles.keys()].map(note) });
        """))
        self.assertEqual(got["ids"], ["roads", "rail", "hubs", "wonders"])
        self.assertEqual(got["asked"], ["infrastructure", "wonders"])
        self.assertEqual(got["notes"], ["", "", "", ""])


if __name__ == "__main__":
    unittest.main()
