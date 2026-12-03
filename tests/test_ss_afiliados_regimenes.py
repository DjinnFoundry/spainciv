"""sources/es/ss_afiliados_regimenes.py: the PXWeb CSV read by its header names, the employees formula, and the
failures (a missing column, a month gap, a province missing, provinces that do not add up to Total Nacional); and the
golden test: real rows of October 2026 give the Ministry's published ratio of days not worked per 1,000 affiliates."""

import csv
import io
import json
import unittest
from pathlib import Path

from pipeline.sources.es import mites_huelgas as H
from pipeline.sources.es import ss_afiliados_regimenes as R
from pipeline.sources.es.provinces import PROVINCES

FIXTURES = Path(__file__).parent / "fixtures" / "huelgas"
COLUMNS = ["REGIMEN GENERAL Total Sexo", R.ALL, *R.SELF_EMPLOYED, "R.E.MAR(CUENTA AJENA) Total Sexo"]
NAMES = {"01": "Araba/Álava", "04": "Almería", "20": "Gipuzkoa", "28": "Madrid", "51": "Ceuta"}


def csv_text(months, value=lambda code, month: (1000 + int(code), 100, 10, 1), drop=(), skew=0, columns=COLUMNS):
    """A PXWeb CSV: per month a Total Nacional row and the 52 provinces; value() gives (all schemes, RETA no SETA,
    SETA, sea self-employed) of a province, the national row their sums plus `skew`."""
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(["Afiliados por Periodo, Provincia, Regímenes y Sexo"])
    w.writerow([])
    w.writerow(["Periodo", "Provincia", *columns])

    def cells(v):
        named = dict(zip([R.ALL, *R.SELF_EMPLOYED], v))
        return [named.get(c, 7) for c in columns]
    for m in months:
        vals = {c: value(c, m) for c in PROVINCES}
        nat = [sum(x) for x in zip(*vals.values())]
        nat[0] += skew
        w.writerow([m.replace("-", ""), "Total Nacional", *cells(nat)])
        for c in sorted(PROVINCES):
            if c not in drop:
                w.writerow([m.replace("-", ""), f"{int(c)}. {NAMES.get(c, PROVINCES[c][1])}", *cells(vals[c])])
    return out.getvalue()


class ParseTest(unittest.TestCase):
    def test_employees_are_all_schemes_less_the_self_employed(self):
        got = R.parse(csv_text(["2018-12", "2019-01", "2019-02"]))
        self.assertEqual(got["months"], ["2019-01", "2019-02"])  # from FIRST_MONTH
        self.assertEqual(got["employees"]["04"], [1004 - 111] * 2)
        self.assertEqual(got["employees"]["ES"], [sum(1000 + int(c) - 111 for c in PROVINCES)] * 2)
        self.assertEqual(list(got["employees"])[-1], "ES")

    def test_columns_are_found_by_name_in_any_order(self):
        cols = list(reversed(COLUMNS))
        self.assertEqual(R.parse(csv_text(["2019-01"], columns=cols))["employees"]["20"], [1020 - 111])

    def test_failures(self):
        with self.assertRaisesRegex(ValueError, "columns missing"):
            R.parse(csv_text(["2019-01"], columns=[c for c in COLUMNS if c != R.SELF_EMPLOYED[2]]))
        with self.assertRaisesRegex(ValueError, r"months missing \['2019-02'\]"):
            R.parse(csv_text(["2019-01", "2019-03"]))
        with self.assertRaisesRegex(ValueError, "missing or unknown"):
            R.parse(csv_text(["2019-01"], drop=("52",)))
        with self.assertRaisesRegex(ValueError, "Total Nacional"):
            R.parse(csv_text(["2019-01"], skew=1))
        with self.assertRaisesRegex(ValueError, "no «Periodo;Provincia» header"):
            R.parse("a;b\n1;2\n")


class GoldenTest(unittest.TestCase):
    """Days of January-October 2026 from HUE-SS-5 ÷ the mean month-end employees from PXWeb × 1000 = the Ministry's
    own ratio, for four provinces of different sizes (DECISIONS F160)."""

    WANT = {"04": 44.21711, "20": 251.02176, "28": 53.13735, "51": 7.40186}

    def test_the_formula_gives_the_ministrys_ratio(self):
        rows = json.loads((FIXTURES / "hue_ss5_2026_excerpt.json").read_text())["rows"]
        days, ratio = {}, {}
        for r in rows:
            kind = H.resolve(r[0]) if r and r[0] else None
            if kind and kind[0] == "province" and len(r) > 13:
                days[kind[1]], ratio[kind[1]] = float(r[11]), float(r[13])
        text = (FIXTURES / "pxweb_03f_2026_excerpt.csv").read_bytes().decode("cp1252")
        employees: dict[str, list[int]] = {}
        for month, code, value in R.rows_of(text):
            employees.setdefault(code, []).append(value)
        for code, want in self.WANT.items():
            with self.subTest(code=code):
                self.assertEqual(len(employees[code]), 10)
                mine = days[code] / (sum(employees[code]) / 10) * 1000
                self.assertAlmostEqual(mine / ratio[code], 1, delta=1e-6)
                self.assertAlmostEqual(ratio[code], want, places=4)


if __name__ == "__main__":
    unittest.main()
