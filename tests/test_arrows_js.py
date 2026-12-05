"""web/js/ui/arrows.js: which focused element keeps the arrow keys instead of main.js panning the map with them.
Run with node; skipped without it."""

import unittest

from tests import js_app
from tests.dom_shim import DOM


def owns() -> dict:
    return js_app.run(DOM + """
        const { ownsArrows } = await import('./web/js/ui/arrows.js');
        const make = (tag, attrs = {}, parent = document.body) => {
          const e = document.createElement(tag);
          for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
          parent.appendChild(e);
          return e;
        };
        const dock = make('aside', { class: 'panel app-dock app-dock-left' });
        const legend = make('div', { class: 'panel cv-maplegend' });
        const city = make('div', { id: 'city-panel' });
        const picker = make('div', { id: 'lens-picker' });
        const topbar = make('header', { id: 'topbar' });
        console.log(JSON.stringify({
          body: ownsArrows(document.body), none: ownsArrows(null),
          slider: ownsArrows(make('div', { role: 'slider' })),
          dockRow: ownsArrows(make('button', { class: 'wk-row' }, dock)),
          dockSummary: ownsArrows(make('summary', {}, make('details', {}, dock))),
          legend: ownsArrows(make('button', {}, legend)), city: ownsArrows(make('a', {}, city)),
          picker: ownsArrows(make('button', {}, picker)),
          topbarButton: ownsArrows(make('button', {}, topbar)),
        }));
    """)


@unittest.skipUnless(js_app.NODE, "node is not installed")
class ArrowsTest(unittest.TestCase):
    def test_controls_in_panels_keep_the_arrows(self):
        got = owns()
        for k in ("slider", "dockRow", "dockSummary", "legend", "city", "picker"):
            self.assertTrue(got[k], k)

    def test_the_page_and_a_top_bar_button_leave_them_to_the_map(self):
        got = owns()
        for k in ("body", "none", "topbarButton"):
            self.assertFalse(got[k], k)


if __name__ == "__main__":
    unittest.main()
