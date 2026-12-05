"""The top bar fits its buttons above the phone layout (web/js/ui/topbar.js fitBar, web/css/style.css #topbar[data-fit]):
at 1280, 1366 and 1440 px the Spanish bar pushed the Almanac and the ES/EN switch past the edge, with no sign they were
there. fitBar steps #topbar[data-fit] up while the bar overflows; each step hides what style.css says. On a phone the
buttons fold into «Más» (web/js/ui/topbarMenu.js, DECISIONS E736): its button, focus, Esc and clicks. Run with node;
skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.dom_shim import DOM

NODE = shutil.which("node")
CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "web" / "css" / "style.css").read_text(), flags=re.S)


def fit(widths: list[int], client: int, phone: bool = False) -> list:
    """fitBar on a bar `client` px wide whose content is widths[step] px wide at each step."""
    script = f"""
        const {{ fitBar, FIT_STEPS }} = await import('./web/js/ui/topbar.js');
        const widths = {json.dumps(widths)};
        const bar = {{ dataset: {{}}, clientWidth: {client}, get scrollWidth() {{ return widths[+this.dataset.fit]; }} }};
        const step = fitBar(bar, {json.dumps(phone)});
        console.log(JSON.stringify([step, bar.dataset.fit, FIT_STEPS]));
    """
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def hidden_at(step: int) -> set[str]:
    """The selectors (after `#topbar:is(...)`/`#topbar[data-fit=...]`) style.css hides at a step."""
    out = set()
    for sels, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if not re.search(r"display:\s*none", decl):
            continue
        for sel in re.split(r",(?![^(]*\))", sels):  # commas between selectors, not inside :is(...)
            m = re.match(r"\s*#topbar(?::is\(([^)]*)\)|\[data-fit=\"(\d)\"\])\s+(.+)", sel)
            if m and str(step) in (m.group(1) or "") + (m.group(2) or ""):
                out.add(m.group(3).strip())
    return out


@unittest.skipUnless(NODE, "node is not installed")
class FitBarTest(unittest.TestCase):
    def test_a_bar_that_fits_keeps_step_0(self):
        self.assertEqual(fit([1200, 1100, 1000, 900], 1280)[:2], [0, "0"])

    def test_it_stops_at_the_first_step_that_fits(self):
        # 1366 px, Spanish: 1492 px of bar; without the extension labels it still overflows, without every label it fits.
        self.assertEqual(fit([1492, 1420, 1300, 1100], 1366)[:2], [2, "2"])
        self.assertEqual(fit([1492, 1360, 1300, 1100], 1366)[:2], [1, "1"])

    def test_the_last_step_is_the_most_it_does(self):
        step, attr, last = fit([3000, 2900, 2800, 2700], 1280)
        self.assertEqual((step, attr), (last, str(last)))

    def test_a_phone_scrolls_the_whole_bar_instead(self):
        self.assertEqual(fit([1100, 900, 700, 500], 390, phone=True)[:2], [0, "0"])


class FitStepsCssTest(unittest.TestCase):
    def test_each_step_hides_more_than_the_one_before(self):
        one, two, three = hidden_at(1), hidden_at(2), hidden_at(3)
        self.assertEqual(one, {".turn", ".btn-ext .lbl"})
        self.assertTrue(one < two and {".btn .lbl", ".brand-text"} <= two)
        self.assertEqual(three - two, {".yields::-webkit-scrollbar"})  # step 3 shrinks the yields row instead

    def test_the_last_step_lets_the_yields_shrink(self):
        decl = dict((s.strip(), d) for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS))['#topbar[data-fit="3"] .yields']
        self.assertIn("min-width: 0", decl)
        self.assertIn("flex: 0 1 auto", decl)

    def test_the_edge_fades_show_at_every_width(self):
        top = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", CSS)
        self.assertIn("#topbar.more-l::before, #topbar.more-r::after", top)
        self.assertRegex(top, r"#topbar::before \{[^}]*margin-right: calc\(-30px - var\(--tb-gap\)\)")


# Spain in Spanish; a bar with the search, two buttons and the language switch, as index.html and ext/lang have it; a
# phone media query whose change listeners the test can call.
MENU = DOM + """
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { id: 'es', product: 'spainciv', lang: 'es' } }, null);
const { initTopbarMenu } = await import('./web/js/ui/topbarMenu.js');
const share = el('button', { id: 'btn-share' }), pedia = el('button', { id: 'btn-pedia' }), lang = el('button', { class: 'btn-lang' });
const host = el('div', { class: 'tb-buttons' }, share, pedia, lang);
const bar = el('header', { id: 'topbar' }, el('div', { class: 'search' }), host);
document.body.appendChild(bar);
const phone = { matches: true, on: [], addEventListener(type, f) { this.on.push(f); } };
const menu = initTopbarMenu(bar, host, phone);
const toggle = document.getElementById('btn-more');
const state = () => ({ open: bar.classList.contains('menu-open'), expanded: toggle.getAttribute('aria-expanded'),
                       focus: document.activeElement.id || document.activeElement.className });
"""


def menu(script: str):
    out = subprocess.run([NODE, "--input-type=module", "-e", MENU + script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class TopbarMenuTest(unittest.TestCase):
    def test_the_button_goes_before_the_list_it_controls(self):
        got = menu("""out({ order: bar.children.map((c) => c.id || c.className), controls: toggle.getAttribute('aria-controls'),
                             hostId: host.id, label: toggle.innerHTML.includes('>Más<'), title: toggle.title, ...state(),
                             again: initTopbarMenu(bar, host, phone) });""")
        self.assertEqual(got["order"], ["search", "btn-more", "tb-buttons"])
        self.assertEqual((got["controls"], got["hostId"]), ("tb-buttons", "tb-buttons"))
        self.assertTrue(got["label"])
        self.assertEqual(got["title"], "Los demás botones de la barra")
        self.assertEqual((got["open"], got["expanded"], got["again"]), (False, "false", None))

    def test_opening_moves_focus_to_the_first_button_and_esc_gives_it_back(self):
        got = menu("""
            toggle.click();
            const opened = state();
            fire(pedia, 'focusin');
            const esc = fire(pedia, 'keydown', { key: 'Escape' });
            out({ opened, closed: state(), stopped: esc.stopped, prevented: esc.defaultPrevented,
                  other: fire(toggle, 'keydown', { key: 'a' }).defaultPrevented });
        """)
        self.assertEqual(got["opened"], {"open": True, "expanded": "true", "focus": "btn-share"})
        self.assertEqual(got["closed"], {"open": False, "expanded": "false", "focus": "btn-more"})
        self.assertTrue(got["stopped"] and got["prevented"])
        self.assertFalse(got["other"])

    def test_the_toggle_closes_what_it_opened(self):
        got = menu("toggle.click(); toggle.click(); out(state());")
        self.assertEqual(got, {"open": False, "expanded": "false", "focus": "btn-more"})

    def test_an_item_runs_with_focus_on_more_then_the_menu_folds(self):
        # A dialog takes the focused element as the one to give focus back to (app/share.js): «Más», not a hidden item.
        got = menu("""
            let during = null;
            share.addEventListener('click', () => (during = { focus: document.activeElement.id, open: bar.classList.contains('menu-open') }));
            toggle.click();
            share.click();
            out({ during, after: state() });
        """)
        self.assertEqual(got["during"], {"focus": "btn-more", "open": True})
        self.assertEqual(got["after"], {"open": False, "expanded": "false", "focus": "btn-more"})

    def test_a_click_or_focus_outside_closes_it_without_taking_focus(self):
        got = menu("""
            const search = bar.querySelector('.search');
            toggle.click();
            fire(lang, 'pointerdown');
            const inside = state();
            fire(search, 'pointerdown');
            const outside = state();
            toggle.click();
            search.focus();
            fire(search, 'focusin');
            out({ inside, outside, focusOut: state() });
        """)
        self.assertTrue(got["inside"]["open"])
        self.assertEqual(got["outside"], {"open": False, "expanded": "false", "focus": "btn-share"})
        self.assertEqual(got["focusOut"], {"open": False, "expanded": "false", "focus": "search"})

    def test_buttons_added_later_are_in_it_and_leaving_the_phone_width_closes_it(self):
        got = menu("""
            const game = el('button', { id: 'btn-game' });
            host.insertBefore(game, share);
            toggle.click();
            const first = state().focus;
            phone.matches = false;
            phone.on.forEach((f) => f());
            out({ first, after: state() });
        """)
        self.assertEqual(got["first"], "btn-game")
        self.assertFalse(got["after"]["open"])


@unittest.skipUnless(NODE, "node is not installed")
class StatUnitTest(unittest.TestCase):
    def test_each_figure_says_what_it_counts(self):
        # E739: the tooltip said what a figure was but not in what unit («Ciencia: 310,3 mil» of what?). Spain's R&D
        # staff are full-time equivalents, not the workers the US Science counts.
        script = """
            const { setCountry } = await import('./web/js/app/country.js');
            const { statUnit } = await import('./web/js/ui/topbar.js');
            const defs = [['population', 'people'], ['food', 'workers'], ['science', 'workers'], ['gold', 'eur'], ['gold', 'usd'],
                          ['unemployment', 'rate'], ['x', 'kg']].map(([key, unit]) => ({ key, unit }));
            const out = {};
            for (const [id, lang] of [['es', 'es'], ['es', 'en'], ['us', 'en']]) {
              setCountry({ country: { id, lang } }, null);
              out[`${id}-${lang}`] = defs.map(statUnit);
            }
            console.log(JSON.stringify(out));
        """
        res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
        if res.returncode:
            raise AssertionError(res.stderr)
        got = json.loads(res.stdout)
        self.assertEqual(got["es-es"], ["habitantes", "personas ocupadas", "personas en I+D a jornada completa equivalente",
                                        "euros", "dólares", "% de la población activa", ""])
        self.assertEqual(got["es-en"][2], "full-time equivalent R&D staff")
        self.assertEqual(got["us-en"], ["residents", "workers", "workers", "euros", "dollars", "% of the labour force", ""])


class TopbarMenuCssTest(unittest.TestCase):
    def test_only_a_phone_shows_more_and_folds_the_buttons(self):
        top = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", CSS)
        self.assertRegex(top, r"\.tb-more \{ display: none; \}")
        self.assertRegex(top, r"#topbar \.btn \.lbl-menu \{ display: none; \}")
        phone = "".join(re.findall(r"@media \(max-width: 700px\) \{((?:[^{}]*\{[^{}]*\})*)[^{}]*\}", CSS))
        self.assertRegex(phone, r"#topbar \.tb-more \{ display: inline-flex; position: sticky; right: 0;")
        self.assertRegex(phone, r"#topbar \.tb-buttons \{ display: none; \}")
        self.assertRegex(phone, r"#topbar\.menu-open \.tb-buttons \.btn \.lbl \{ display: inline; \}")


if __name__ == "__main__":
    unittest.main()
