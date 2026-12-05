"""Static checks on web/css/style.css."""

import re
import unittest

from pipeline.core.paths import ROOT

CSS = (ROOT / "web" / "css" / "style.css").read_text()


class QuickRowIconsTest(unittest.TestCase):
    def test_hiding_a_quick_chips_label_never_hides_its_emoji(self):
        # glyph() (ui/icon.js) writes a lens without an SVG icon as span.emoji: a rule that hides a quick chip's text
        # spans must leave it, or the chip is an empty box (the .icons rule once forgot what the @container one said).
        body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
        rules = re.findall(r"([^{}]+)\{([^{}]*)\}", body)
        hiding = [sel.strip() for sels, decl in rules if re.search(r"display:\s*none", decl)
                  for sel in sels.split(",") if re.search(r"\.lens-btn\b.*\bspan\b", sel)]
        self.assertTrue(hiding)  # the check sees the rules it guards
        self.assertEqual([s for s in hiding if ":not(.emoji)" not in s], [])



class LensSubtitleTest(unittest.TestCase):
    def test_a_technical_name_with_a_subtitle_is_never_clamped(self):
        # E738: the picker keeps the official name («Superficie construida (CORINE)») and writes plain words under it;
        # the two-line clamp of .lp-nm cut it to «Superficie construida…», the very word the subtitle explains.
        body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
        rules = [(sel.strip(), decl) for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", body)]
        self.assertTrue(any(sel == ".lp-nm" and "-webkit-line-clamp: 2" in decl for sel, decl in rules))
        whole = [decl for sel, decl in rules if sel == ".lp-tile:has(.lp-sub) .lp-nm"]
        self.assertEqual(len(whole), 1)
        self.assertIn("-webkit-line-clamp: none", whole[0])
        self.assertIn("display: block", whole[0])


class CompactLegendTest(unittest.TestCase):
    def test_the_compact_legend_hides_the_comparison_lines(self):
        # With the dock open the legend shrinks to its ramp (body.dock-open #legend:not(.expanded)); the comparative
        # lines (ext/compare's .lg-cmp) go with the histogram, and the ticks lose their labels.
        body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
        hidden = [sel for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", body)
                  if "body.dock-open #legend:not(.expanded)" in sel and re.search(r"display:\s*none", decl)]
        self.assertTrue(any(re.search(r":is\([^)]*\.lg-cmp\b", s) and ".lg-hist" in s for s in hidden), hidden)
        self.assertTrue(any(".lg-mark::after" in s for s in hidden), hidden)

def media_blocks(css: str, query: str) -> list[str]:
    """The bodies of every `@media <query>` block, braces balanced."""
    out, at = [], 0
    while (k := css.find(f"@media {query}", at)) >= 0:
        start = css.index("{", k) + 1
        depth, i = 1, start
        while depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append(css[start:i - 1])
        at = i
    return out


class PhoneLabelsTest(unittest.TestCase):
    """The phone's labelled bottom bar and folded credits (body.phone-labels, DECISIONS E329, E330): only for a page
    that enables them, only on phones, so the US page and wider screens keep their look."""

    BODY = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    PHONE = "".join(media_blocks(BODY, "(max-width: 700px)"))

    def rules(self, css):
        return [(sel.strip(), decl) for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]

    def test_phone_labels_rules_live_only_inside_the_phone_query(self):
        outside = self.BODY
        for block in media_blocks(self.BODY, "(max-width: 700px)"):
            outside = outside.replace(block, "")
        self.assertNotIn("phone-labels", outside)
        inside = [sel for sel, _ in self.rules(self.PHONE) if "phone-labels" in sel]
        self.assertTrue(inside)
        for sels in inside:
            for sel in sels.split(","):
                self.assertTrue(sel.strip().startswith("body.phone-labels "), sel)

    def test_the_labels_show_and_every_hidden_span_keeps_its_emoji(self):
        shown = [sel.strip() for sels, decl in self.rules(self.PHONE) if "phone-labels" in sels and "-webkit-line-clamp: 2" in decl
                 for sel in sels.split(",")]
        for want in (".lens-quick .lens-btn span", ".lens-quick.icons .lens-btn:not(.active) span", ".res-toggle span", ".lens-more span"):
            self.assertTrue(any(want in s for s in shown), want)
        for sel in shown:
            self.assertIn(":not(.emoji)", sel)

    def test_the_sources_fold_only_on_phones_and_the_toggle_hides_elsewhere(self):
        # web/js/ext/credits marks the strip .foldable (page setting credits_fold, E330, F137); only phones fold it.
        hiding = [sel.strip() for sels, decl in self.rules(self.BODY) if re.search(r"display:\s*none", decl)
                  for sel in sels.split(",") if ".mc-more" in sel]
        self.assertEqual(hiding, [".map-credits.foldable:not(.open) .mc-more"])
        self.assertIn(hiding[0], self.PHONE)
        top = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", self.BODY)
        self.assertNotIn(".foldable", top)
        self.assertTrue(any(sel == ".mc-toggle" and re.search(r"display:\s*none", decl) for sel, decl in self.rules(top)))

    def test_labels_break_only_at_spaces_and_never_end_in_an_ellipsis(self):
        # E737 revises E329: hyphenation gave «Densi-dad d…»; the short labels fit, and a word too wide for its
        # column shrinks (ui/lenses.js fitDockLabels) instead of being hyphenated or cut with «…».
        labels = [decl for sels, decl in self.rules(self.PHONE) if "phone-labels" in sels and "-webkit-line-clamp: 2" in decl]
        self.assertEqual(len(labels), 1)
        self.assertIn("-webkit-hyphens: manual", labels[0])  # iOS Safari before 17
        self.assertRegex(labels[0], r"(?<!-webkit-)hyphens: manual")
        self.assertNotIn("overflow-wrap", labels[0])  # it broke «Resources» as «Resource / s» in English
        self.assertNotIn("word-break", labels[0])
        self.assertNotIn("text-overflow", labels[0])
        self.assertEqual([decl for sels, decl in self.rules(self.PHONE) if ":lang(en)" in sels], [])
        hidden = [decl for sels, decl in self.rules(self.PHONE) if ".has-short > .lens-name" in sels]
        self.assertEqual(len(hidden), 1)  # the full name stays for screen readers, out of sight
        self.assertIn("clip", hidden[0])

    def test_the_minimap_clears_the_labelled_bar_and_the_home_indicator(self):
        for sel in ("body.phone-labels .minimap-toggle", "body.phone-labels #minimap-wrap"):
            decl = dict(self.rules(self.PHONE))[sel]
            self.assertRegex(decl, r"bottom:\s*calc\(\d+px \+ env\(safe-area-inset-bottom\)\)", sel)


class PhoneTapTargetsTest(unittest.TestCase):
    """On a phone the ✕ of every panel, the legend's buttons and the top bar's (26, 20 and 28 px drawn) take a 40 px
    finger target from an invisible ::after, and the game's tabs (a scrolling row, which clips) and the panels' buttons
    are 40 px tall."""

    BODY = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    PHONE = dict((sel.strip(), decl) for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}",
                                                                 "".join(media_blocks(BODY, "(max-width: 700px)"))))

    def test_the_small_buttons_reach_40_px(self):
        after = self.PHONE[".icon-btn::after, #topbar .btn::after"]
        self.assertIn('content: ""', after)
        self.assertIn("inset: min(0px, calc((100% - 40px) / 2)) min(0px, calc((100% - 40px) / 2))", after)
        # :where() keeps the specificity at 0, so a button its own rule places (position: absolute) stays where it is.
        self.assertIn("position: relative", self.PHONE[":where(.icon-btn, #topbar .btn)"])

    def test_the_game_tabs_and_the_panels_buttons_are_40_px_tall(self):
        self.assertIn("min-height: 40px", self.PHONE[".gm-tab"])
        # Every .btn but the top bar's, which keep their drawing inside the 40 px bar and reach out with ::after.
        self.assertIn("min-height: 40px", self.PHONE[".btn:not(#topbar .btn)"])


class FormControlsTest(unittest.TestCase):
    def test_every_radio_and_checkbox_the_panels_write_takes_the_gold_accent(self):
        # The browser's blue radio of «Tres ciudades» (Del día / Libre) stood out on the dark gold panels: each label
        # class that wraps a radio or a checkbox in web/js has an `input` rule with accent-color.
        css = CSS + (ROOT / "web" / "css" / "advisors.css").read_text()
        js = "".join(p.read_text() for p in (ROOT / "web" / "js").rglob("*.js"))
        wrappers = set(re.findall(r'<label class="([\w-]+)[^"]*"[^>]*><input type="(?:radio|checkbox)', js))
        wrappers |= set(re.findall(r'<fieldset class="([\w-]+)"[^>]*>(?:(?!</fieldset>).)*?type="radio"', js, flags=re.S))
        self.assertTrue({"pt-modes", "cl-hatch", "gm-mode", "adv-check"} <= wrappers, wrappers)
        bare = [w for w in wrappers if not re.search(rf"\.{w} input[^{{]*\{{[^}}]*accent-color", css)]
        self.assertEqual(bare, [])


if __name__ == "__main__":
    unittest.main()
