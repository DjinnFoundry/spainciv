"""The labour lenses' months in the browser (web/js/ext/trabajo/series.js): a month and its index, the year file of a
month, the `periodo` of a URL, stepping by month and by year, playing a year at a time on the same month, the change
on a year earlier and the unemployment rate kept × 10. Run with node; skipped without it."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")

PRELUDE = """
const S = await import('./web/js/ext/trabajo/series.js');
const out = (x) => console.log(JSON.stringify(x));
const months = [];
for (let y = 2006; y <= 2026; y++) for (let m = 1; m <= 12; m++) if (y < 2026 || m <= 10) months.push(`${y}-${String(m).padStart(2, '0')}`);
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", PRELUDE + body], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class MonthTest(unittest.TestCase):
    def test_month_and_index(self):
        got = run("out([S.monthIndex(months, '2006-01'), S.monthIndex(months, '2013-02'), S.monthIndex(months, '2026-10'),"
                  " S.monthIndex(months, '2026-11'), S.monthIndex(months, '2005-12'), months[S.monthIndex(months, '2013-02')]]);")
        self.assertEqual(got, [0, 85, 249, None, None, "2013-02"])

    def test_year_file(self):
        self.assertEqual(run("out([S.yearFile('2013-02'), S.yearFile('2026-10')]);"), ["trabajo_2013", "trabajo_2026"])

    def test_periodo_from_the_url(self):
        got = run("out(['2013-02', '2013-2', '2013-13', '2005-12', '2027-01', '', null, 'febrero'].map((v) => S.parsePeriod(v, months)));")
        self.assertEqual(got, [85, 249, 249, 249, 249, 249, 249, 249])  # anything not a month of the series: the latest
        self.assertTrue(run("out(S.isMonth('2013-02') && !S.isMonth('2013-13') && !S.isMonth('2013-2'));"))

    def test_steps_are_clamped(self):
        got = run("out([S.stepMonth(0, -1, months.length), S.stepMonth(0, 1, months.length), S.stepMonth(249, 1, months.length),"
                  " S.stepYear(85, 1, months.length), S.stepYear(85, -1, months.length), S.stepYear(5, -1, months.length),"
                  " S.stepYear(245, 1, months.length)]);")
        self.assertEqual(got, [0, 1, 249, 97, 73, 0, 249])

    def test_play_keeps_the_month_of_the_year(self):
        got = run("out([S.playFrom(85, months.length), S.playFrom(249, months.length).slice(0, 3), S.playFrom(240, months.length)]);")
        self.assertEqual(got[0], list(range(85, 250, 12)))  # Feb 2013, Feb 2014 … Feb 2026
        self.assertEqual(got[1], [9, 21, 33])  # from the last year: from October 2006
        self.assertEqual(got[2][0], 0)  # January 2026 is in the last year: from January 2006
        self.assertTrue(all(months % 12 == 0 for months in got[2]))

    def test_change_on_a_year_earlier(self):
        got = run("const s = months.map((_, i) => 1000 + i); s[30] = null;"
                  "out([S.yearOnYear(s, 5), S.yearOnYear(s, 20), S.yearOnYear(s, 42), S.yearOnYear(s, 30)]);")
        self.assertIsNone(got[0])  # no year before
        self.assertEqual(got[1], {"now": 1020, "before": 1008, "diff": 12, "share": 12 / 1008})
        self.assertIsNone(got[2])  # a year before is missing
        self.assertIsNone(got[3])

    def test_paro_is_kept_times_ten(self):
        got = run("out([S.decode('registered_unemployment', [125, null, 0]), S.decode('affiliates', [60, null])]);")
        self.assertEqual(got, [[12.5, None, 0], [60, None]])

    def test_hex_values_on_the_grid(self):
        got = run("out(S.hexValues([3, 5, 9], [10, 20, null], 6));")
        self.assertEqual(got, [None, None, None, 10, None, 20])

    def test_month_text(self):
        got = run("out([S.monthText('2026-10', 'es-ES'), S.monthText('2013-02', 'en-IE')]);")
        self.assertEqual(got, ["octubre de 2026", "February 2013"])


if __name__ == "__main__":
    unittest.main()
