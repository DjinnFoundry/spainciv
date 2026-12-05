"""The top bar fits its buttons above the phone layout (web/js/ui/topbar.js fitBar, web/css/style.css #topbar[data-fit]):
at 1280, 1366 and 1440 px the Spanish bar pushed the Almanac and the ES/EN switch past the edge, with no sign they were
there. fitBar steps #topbar[data-fit] up while the bar overflows; each step hides what style.css says. Run with node;
skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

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


if __name__ == "__main__":
    unittest.main()
