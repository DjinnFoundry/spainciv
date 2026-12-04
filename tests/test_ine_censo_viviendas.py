"""INE's census tables of main dwellings by year of construction (pipeline/sources/es/ine_censo_viviendas.py): the
community rows that share a code with a province, the thousands point, and «No consta» kept apart. No network."""

import unittest

from pipeline.sources.es import ine_censo_viviendas as S

BANDS = [b[0] for b in S.BANDS]


def rows(geo, kind, values, no_consta, total=None):
    """Rows of table 59521's shape (type; geo; band; value) for one place."""
    total = total if total is not None else sum(values) + no_consta
    out = [[kind, geo, "Total", f"{total:,}".replace(",", ".")]]
    out += [[kind, geo, b, f"{v:,}".replace(",", ".")] for b, v in zip(BANDS, values)]
    return out + [[kind, geo, "No consta", str(no_consta)]]


class ReadTest(unittest.TestCase):
    def test_communities_with_a_province_code_are_not_provinces(self):
        main = S.MAIN
        data = (rows("04 Balears, Illes", main, [1] * 11, 0) + rows("07 Balears, Illes", main, [2] * 11, 1)
                + rows("04 Almería", main, [3] * 11, 2) + rows("17 Rioja, La", main, [4] * 11, 0)
                + rows("26 Rioja, La", main, [5] * 11, 0) + rows("Total Nacional", main, [10] * 11, 3))
        got = S.read(data, 1, 0, 2, 3, S.is_province)
        self.assertEqual(sorted(got), ["04", "07", "26", "ES"])
        self.assertEqual(got["07"]["principal"], [2] * 11)  # the province, not the community 04
        self.assertEqual(got["04"]["principal"], [3] * 11)  # Almería
        self.assertEqual(got["26"]["principal"], [5] * 11)

    def test_thousands_point_and_no_consta_apart(self):
        got = S.read(rows("30 Murcia", S.MAIN, [1200, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3400], 530), 1, 0, 2, 3, S.is_province)
        self.assertEqual(got["30"], {"principal": [1200] + [0] * 9 + [3400], "no_consta": 530, "total": 5130})

    def test_other_types_are_skipped_and_sums_are_checked(self):
        data = rows("30 Murcia", "Total", [9] * 11, 0) + rows("30 Murcia", S.MAIN, [1] * 11, 0)
        self.assertEqual(S.read(data, 1, 0, 2, 3, S.is_province)["30"]["total"], 11)
        with self.assertRaises(ValueError):
            S.read(rows("30 Murcia", S.MAIN, [1] * 11, 0, total=99), 1, 0, 2, 3, S.is_province)


if __name__ == "__main__":
    unittest.main()
