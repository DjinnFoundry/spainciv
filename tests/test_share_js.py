"""The share image (web/js/app/share.js composeImage, fitSource) drawn on a canvas that records its text: the United
States caption exactly as before, and Spain's caption with the lens's source and vintage, its data credit over the map,
and nothing drawn over anything else (DECISIONS A112, E331, E332). Run with node; skipped without it."""

import json
import re
import shutil
import subprocess
import unittest

from pipeline import countries
from pipeline.core.paths import ROOT

NODE = shutil.which("node")

# A canvas whose context records fillText (string, x, y, font, align) and fillRect, and measures text as
# characters × font px × 0.55; every canvas gets its own context, and composeImage returns the composed one.
PRELUDE = """
import { readFileSync } from 'node:fs';
const px = (f) => Number(/(\\d+(?:\\.\\d+)?)px/.exec(f)?.[1] || 10);
function fakeCanvas() {
  const text = [], rects = [];
  const st = { font: '10px sans-serif', textAlign: 'start', textBaseline: 'alphabetic', fillStyle: '#000' };
  const ctx = new Proxy(st, {
    get: (o, k) => (k in o ? o[k]
      : k === 'fillText' ? (s, x, y) => text.push([String(s), x, y, o.font, o.textAlign])
      : k === 'measureText' ? (s) => ({ width: String(s).length * px(o.font) * 0.55 })
      : k === 'fillRect' ? (x, y, w, h) => rects.push([x, y, w, h])
      : k === 'createLinearGradient' || k === 'createRadialGradient' ? () => ({ addColorStop() {} })
      : () => {}),
    set: (o, k, v) => ((o[k] = v), true),
  });
  return { width: 0, height: 0, getContext: () => ctx, ctx, text, rects };
}
globalThis.Path2D = class {};
globalThis.document = { createElement: (tag) => (tag === 'canvas' ? fakeCanvas() : {}), getElementById: () => null };
globalThis.location = { hostname: 'localhost', host: 'localhost', pathname: '/', protocol: 'http:', hash: '' };
const { setCountry, country } = await import('./web/js/app/country.js');
const { overlay } = await import('./web/js/app/data.js');
const S = await import('./web/js/app/share.js');
const { lensSourceParts } = await import('./web/js/ui/lenses.js');
const json = (p) => JSON.parse(readFileSync(p, 'utf8'));
const fmt = (lens, t) => (t ? 'HIGH' : 'LOW');
const compose = (info) => { const cv = S.composeImage({ renderMap: () => false, formatValue: fmt, selection: null, ...info }); return { text: cv.text, rects: cv.rects }; };
const out = (x) => console.log(JSON.stringify(x));
"""

# Spain in `lang`: its world.json country block with the page settings site.py writes (credit, notices, the flag).
SPAIN = """
const LANG = %(lang)s;
const es = (n) => (LANG === 'es' ? json(`sites/es/data/${n}.json`) : overlay(json(`sites/es/data/${n}.json`), json(`sites/es/data/${n}.${LANG}.json`)));
const world = json('sites/es/data/world.json');
setCountry({ country: { ...world.country, ...%(page)s } }, null);
const lensFile = es('lenses');
const sources = es('sources');
const parts = lensSourceParts(lensFile, sources);
const lensById = new Map(lensFile.lenses.map((l) => [l.id, l]));
"""

# The United States caption as share.js drew it before the sourced layout existed (recorded from that code).
SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif'
SANS = '-apple-system, "Segoe UI", system-ui, sans-serif'
US_LENS = [
    ["UNITED STATES", 112, 846, f"bold 36px {SERIF}"],
    ["A strategy-map atlas of the real economy", 114, 872, f"italic 17px {SERIF}"],
    ["INCOME LENS", 690, 836, f"24px {SERIF}"],
    ["≤ LOW", 690, 878, f"14px {SANS}"],
    ["≥ HIGH", 1020, 878, f"14px {SANS}"],
    ["CITY", 1556, 814, f"13px {SANS}"],
    ["Chicago", 1556, 838, f"bold 24px {SERIF}"],
    ["Data: Census ACS, BEA, NOAA, USGS/MRLC, EIA, Natural Earth", 1556, 864, f"14px {SANS}"],
    ["karpathy.ai/usaciv", 1556, 886, f"bold 17px {SERIF}"],
]
US_TERRAIN = [
    ["UNITED STATES", 112, 846, f"bold 36px {SERIF}"],
    ["A strategy-map atlas of the real economy", 114, 872, f"italic 17px {SERIF}"],
    ["TERRAIN", 690, 836, f"24px {SERIF}"],
    ["Land cover, relief, rivers and resources", 690, 860, f"15px {SANS}"],
    ["STATE", 1556, 814, f"13px {SANS}"],
    ["Ohio", 1556, 838, f"bold 24px {SERIF}"],
    ["Data: Census ACS, BEA, NOAA, USGS/MRLC, EIA, Natural Earth", 1556, 864, f"14px {SANS}"],
    ["karpathy.ai/usaciv", 1556, 886, f"bold 17px {SERIF}"],
]
US_RECTS = [[0, 0, 1600, 782], [0, 782, 1600, 118], [0, 782, 1600, 3], [0, 785, 1600, 1], [0, 789, 1600, 1]]
US_RAMP = [[689, 847, 332, 14], [690, 848, 330, 12]]

MAP_H = 900 - 118
CY = MAP_H + 118 / 2 + 3
SOURCE_W = 1600 - 44 - 690  # the source row runs from the legend's left edge to the right margin


def run(script: str):
    out = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


def spain(lang: str) -> str:
    page = countries.COUNTRIES["es"].page.in_lang(lang)
    settings = {"lang": lang, "locale": "es-ES" if lang == "es" else "en-IE", "site_url": countries.COUNTRIES["es"].site_url,
                "data_credit": page.data_credit, "notices": list(page.notices), "share_source": True}
    return SPAIN % {"lang": json.dumps(lang), "page": json.dumps(settings, ensure_ascii=False)}


def box(call):
    """The rectangle a recorded fillText covers, (x0, y0, x1, y1), with the fake's metrics."""
    s, x, y, font, align = call
    size = float(font.split("px")[0].split()[-1])
    w = len(s) * size * 0.55
    x0 = x - w if align == "right" else x - w / 2 if align == "center" else x
    return (x0, y - size * 0.8, x0 + w, y + size * 0.2)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@unittest.skipUnless(NODE, "node is not installed")
class ShareImageTest(unittest.TestCase):
    def test_the_us_image_is_drawn_as_before(self):
        got = run("""
            setCountry(null, null);
            const income = json('web/data/lenses.json').lenses.find((l) => l.id === 'income');
            out({ lens: compose({ lens: income, selection: { kind: 'city', name: 'Chicago' } }),
                  terrain: compose({ lens: null, selection: { kind: 'state', name: 'Ohio' } }) });
        """)
        self.assertEqual([c[:4] for c in got["lens"]["text"]], US_LENS)
        self.assertEqual([c[:4] for c in got["terrain"]["text"]], US_TERRAIN)
        self.assertEqual(got["lens"]["rects"], US_RECTS + US_RAMP)
        self.assertEqual(got["terrain"]["rects"], US_RECTS)

    def spain_income(self, lang):
        return run(spain(lang) + """
            const lens = lensById.get('income');
            out({ img: compose({ lens, selection: { kind: 'state', name: 'Valladolid' }, sourceParts: parts(lens) }),
                  site: S.siteLabel(), credit: country().data_credit, notice: country().notices.join(' · ') });
        """)

    def test_spain_prints_the_lens_source_and_year_under_its_legend(self):
        got = self.spain_income("es")
        text = got["img"]["text"]
        source = "Fuente: Instituto Nacional de Estadística (INE) · INE Atlas de Distribución de Renta de los Hogares, 2024"
        row = [c for c in text if c[0] == source]
        self.assertEqual(len(row), 1, [c[0] for c in text])
        self.assertEqual((row[0][1], row[0][2]), (690, CY + 50))
        self.assertEqual(got["site"], "spainciv.djinnfoundry.com")
        self.assertIn([got["site"], 1556, CY + 20], [c[:3] for c in text])
        # The data credit sits in the strip over the map, on the row above the licence notices.
        credit = [c for c in text if c[0] == got["credit"]]
        self.assertEqual(len(credit), 1)
        self.assertLess(credit[0][2], MAP_H)
        notice = [c for c in text if c[0] == got["notice"]]
        self.assertLess(credit[0][2], notice[0][2])
        # Nothing in the caption is drawn over anything else, nor over the legend ramp (the old credit crossed it).
        caption = [box(c) for c in text if c[2] > MAP_H]
        ramp = [r for r in got["img"]["rects"] if r[1] > MAP_H + 10]
        self.assertEqual(len(ramp), 2)
        x, y, w, h = ramp[0]
        boxes = caption + [(x, y, x + w, y + h)]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                self.assertFalse(overlaps(a, b), (a, b))
        for b in caption:
            self.assertLessEqual(b[2], 1600 - 44 + 0.01)

    def test_spain_in_english_says_source(self):
        text = [c[0] for c in self.spain_income("en")["img"]["text"]]
        self.assertTrue(any(s.startswith("Source: ") and s.endswith(", 2024") for s in text), text)
        self.assertFalse(any(s.startswith("Fuente: ") for s in text))

    def test_the_terrain_has_no_source_row_and_keeps_the_credit_over_the_map(self):
        got = run(spain("es") + """
            out({ img: compose({ lens: null, sourceParts: [] }), credit: country().data_credit });
        """)
        text = got["img"]["text"]
        self.assertFalse(any(c[0].startswith("Fuente") for c in text))
        credit = [c for c in text if c[0] == got["credit"]]
        self.assertEqual(len(credit), 1)
        self.assertLess(credit[0][2], MAP_H)
        caption = [box(c) for c in text if c[2] > MAP_H]
        for i, a in enumerate(caption):
            for b in caption[i + 1:]:
                self.assertFalse(overlaps(a, b), (a, b))

    def test_every_spanish_lens_source_fits_and_keeps_its_vintages(self):
        # Every lens of the file, in both languages, as composeImage fits it: the line fits the row, it prints the lens's
        # own source first and every vintage it prints is whole, and the sources it leaves out are counted ("+ 2 más";
        # E332: a vintage without a year prints as it is). With this test's wide metric only lenses with several long
        # sources leave some out; single-source lenses never do.
        for lang, more in (("es", "más"), ("en", "more")):
            with self.subTest(lang=lang):
                got = run(spain(lang) + """
                    const { t } = await import('./web/js/i18n.js');
                    const cv = document.createElement('canvas'), ctx = cv.getContext('2d');
                    out(lensFile.lenses.map((lens) => {
                      const p = parts(lens);
                      const text = S.fitSource(ctx, p, %d, { label: (source) => t('share.source', { source }),
                        more: (n) => t('share.sourceMore', { n }), fonts: [`13px ${S.SANS}`, `12px ${S.SANS}`] });
                      return { id: lens.id, text, width: ctx.measureText(text).width, vintages: p.map((x) => x.vintage) };
                    }));
                """ % SOURCE_W)
                self.assertGreater(len(got), 50)
                for lens in got:
                    self.assertLessEqual(lens["width"], SOURCE_W, lens["id"])
                    left = re.search(rf" \+ (\d+) {more}$", lens["text"])
                    shown = len(lens["vintages"]) - (int(left.group(1)) if left else 0)
                    self.assertGreaterEqual(shown, 1, lens["id"])
                    if len(lens["vintages"]) == 1:
                        self.assertIsNone(left, lens["id"])
                    for vintage in lens["vintages"][:shown]:
                        self.assertIn(vintage, lens["text"], lens["id"])

    def test_fit_source_shortens_names_then_the_font_then_counts_the_rest(self):
        got = run("""
            const cv = document.createElement('canvas'), ctx = cv.getContext('2d');
            const p = [{ name: 'A very long publisher name indeed', vintage: '2024' }, { name: 'Short', vintage: 'Pleiades' }];
            const fit = (w, fonts) => { const s = S.fitSource(ctx, p, w, { label: (s) => `Fuente: ${s}`, more: (n) => `${n} más`, fonts }); return [s, ctx.font]; };
            out([fit(1000, ['10px x']), fit(50 * 5.5, ['10px x']), fit(50 * 5.5, ['12px x', '10px x']),
                 fit(32 * 5.5, ['10px x']), fit(10 * 5.5, ['10px x'])]);
        """)
        self.assertEqual(got[0], ["Fuente: A very long publisher name indeed · 2024 + Short · Pleiades", "10px x"])
        self.assertEqual(len(got[1][0]), 50)  # 5.5 px a character at 10 px
        self.assertTrue(got[1][0].startswith("Fuente: A very long"))
        self.assertIn("… · 2024 + Short · Pleiades", got[1][0])
        self.assertEqual(got[2], got[1])  # 12 px does not fit; it falls back to the smaller font
        self.assertEqual(got[3][0], "Fuente: A very l… · 2024 + 1 más")  # the second source gives way, counted
        self.assertTrue(got[4][0].endswith("…"))  # one source too wide even alone: the whole line is cut
        self.assertLessEqual(len(got[4][0]), 10)

if __name__ == "__main__":
    unittest.main()
