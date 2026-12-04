"""INE's age rates behind «Una vida» (pipeline/sources/es/ine_vida.py; DECISIONS F285, E665, E666), on INE's own CSVs
cut to Albacete (02), Ceuta (51) and Spain for 1985-1987 (tests/fixtures/ine_vida): Albacete's 1986 birth orders are
blank in INE's table, so they are filled; Ceuta's mortality closes at 80 and later.
"""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es import ine_vida as V

FIXTURES = Path(__file__).parent / "fixtures" / "ine_vida"


class Narrow(V.IneVida):
    PROVINCES = ("02", "51")
    FIRST = 1985


def process(raw: Path) -> dict:
    with mock.patch.object(Narrow, "raw_dir", new_callable=mock.PropertyMock, return_value=raw):
        return Narrow().process()


class LabelsTest(unittest.TestCase):
    def test_bucket_ages(self):
        self.assertEqual([V.age_of(x) for x in ("Menos de 15 años", "15 y menos años", "31 años", "49 y más años",
                                                 "60 y más años")], [14, 15, 31, 49, 60])
        with self.assertRaises(ValueError):
            V.age_of("Todas las edades")

    def test_mortality_groups(self):
        self.assertEqual(V.group_of("0 años"), (0, 0))
        self.assertEqual(V.group_of("De 1 a 4 años"), (1, 4))
        self.assertEqual(V.group_of("95 y más años"), (95, None))

    def test_geo_codes(self):
        self.assertEqual(V.geo_code("51 Ceuta"), "51")
        self.assertEqual(V.geo_code("Total Nacional"), V.NATION)
        self.assertIsNone(V.geo_code("28079 Madrid"))


def groups(open_lo: int, extra_open: tuple[int, ...] = (), skip: int | None = None) -> dict:
    """A life table's groups closing at `open_lo`, with the other open groups INE lists empty."""
    out = {}
    starts = [s for s in V.STARTS if s < open_lo]
    for s, end in zip(starts, [*starts[1:], open_lo]):
        if s != skip:
            out[(s, end - 1)] = {"q": 1.0 + s, "m": 0.1}
    for lo in (80, 85, 90, 95):
        out[(lo, None)] = {"q": 1000.0, "m": 200.0} if lo == open_lo or lo in extra_open else {"q": None, "m": None}
    return out


class ScheduleTest(unittest.TestCase):
    def test_open_group_is_the_one_with_values(self):
        for lo in (95, 90, 85, 80):  # every province from 1991, Ceuta and Melilla from 1991, 1975-1990, Ceuta 1975-1990
            with self.subTest(open=lo):
                s = V.schedule(groups(lo), "test")
                self.assertEqual(len(s["q"]), len([x for x in V.STARTS if x < lo]))
                self.assertEqual(s["m"], 200.0)

    def test_a_hole_or_two_open_groups_fail(self):
        with self.assertRaisesRegex(RuntimeError, "hole"):
            V.schedule(groups(95, skip=40), "test")
        with self.assertRaisesRegex(RuntimeError, "2 open"):
            V.schedule(groups(95, extra_open=(90,)), "test")


class FillTest(unittest.TestCase):
    def test_orders_come_from_the_province_total_and_spains_shares(self):
        rates = {"all": {2000: [10.0, 4.0]}, **{k: {2000: [None, None]} for k in V.BIRTH_ORDERS}}
        nation = {"all": {2000: [20.0, 0.0]}, "1": {2000: [10.0, 0.0]}, "2": {2000: [6.0, 0.0]},
                  "3": {2000: [3.0, 0.0]}, "4": {2000: [1.0, 0.0]}}
        self.assertEqual(V.fill_orders(rates, nation, range(2000, 2001)), [2000])
        self.assertEqual([rates[k][2000] for k in V.BIRTH_ORDERS], [[5.0, 0.0], [3.0, 0.0], [1.5, 0.0], [0.5, 0.0]])

    def test_a_partly_blank_year_fails(self):
        rates = {"all": {2000: [10.0]}, "1": {2000: [None]}, "2": {2000: [1.0]}, "3": {2000: [1.0]}, "4": {2000: [1.0]}}
        with self.assertRaisesRegex(RuntimeError, "partly blank"):
            V.fill_orders(rates, rates, range(2000, 2001))


class ProcessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = process(FIXTURES)

    def test_years_and_the_shared_last_one(self):
        d = self.data
        self.assertEqual((d["first"], d["last"]), (1985, 1987))
        self.assertEqual(d["first_year"], {"mar": 1985, "fer": 1985, "mort": 1985})
        self.assertEqual(V.latest_shared([{"x": {"a": {1990: 1, 2025: 2}}}, {"y": {"b": {2024: 3}}}]), 2024)

    def test_albacete_1986_orders_are_filled(self):
        self.assertEqual(self.data["filled"], {"02": [1986]})
        fer = self.data["provinces"]["02"]["fer"]
        self.assertTrue(all(v is not None for k in V.BIRTH_ORDERS for v in fer[k][1986]))

    def test_rates_add_up_to_ines_indexes(self):
        p = self.data["provinces"]["02"]
        self.assertAlmostEqual(sum(p["mar"]["f"][1985]) / 1000, p["ind"]["mar_index"]["f"][1985], delta=V.INDEX_TOLERANCE)

    def test_ceuta_closes_at_80(self):
        m = self.data["provinces"]["51"]["mort"]["f"][1986]
        self.assertEqual(len(m["q"]), len([s for s in V.STARTS if s < 80]))
        self.assertIsNotNone(m["e0"])

    def test_a_cut_short_table_fails(self):
        """Cut mid-row (as INE served 27155 once) or at a line break: either way a province, sex or year is missing."""
        for tail, message in (("\n28 ", "short row"), ("\n", "no [fm] figures|blank age")):
            with self.subTest(tail=tail), tempfile.TemporaryDirectory() as d:
                raw = Path(d)
                for f in FIXTURES.glob("*.csv"):
                    shutil.copy(f, raw)
                lines = (raw / "1469.csv").read_text(encoding="utf-8-sig").splitlines()
                (raw / "1469.csv").write_text("\n".join(lines[: len(lines) * 2 // 3]) + tail, encoding="utf-8-sig")
                self.assertEqual(V.ends_whole(raw / "1469.csv"), tail == "\n")
                with self.assertRaisesRegex(RuntimeError, message):
                    process(raw)

    def test_rates_off_the_index_fail(self):
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            for f in FIXTURES.glob("*.csv"):
                shutil.copy(f, raw)
            text = (raw / "1463.csv").read_text(encoding="utf-8-sig")
            first = next(line for line in text.splitlines() if line.startswith("02 Albacete;Mujeres;1985"))
            (raw / "1463.csv").write_text(text.replace(first, first.rsplit(";", 1)[0] + ";9,99"), encoding="utf-8-sig")
            with self.assertRaisesRegex(RuntimeError, "add up"):
                process(raw)

    def test_complete_files_end_with_a_line_break(self):
        self.assertTrue(all(V.ends_whole(f) for f in FIXTURES.glob("*.csv")))


class FetchTest(unittest.TestCase):
    def test_a_download_cut_short_is_discarded_and_fails(self):
        """fetch keeps the whole tables, forgets the first one that does not end with a line break and stops there."""
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            cut = V.IneVida.TABLES["fertility_rates"]

            def download(url, rel, **_):
                path = raw / rel
                path.write_text("a;b\n1;2" + ("" if f"/{cut}." in url else "\n"), encoding="utf-8")
                return path

            src = V.IneVida()
            with mock.patch.object(src, "download", side_effect=download) as got, \
                    mock.patch.object(src, "discard") as discard:
                with self.assertRaisesRegex(RuntimeError, f"table {cut} came back cut short"):
                    src.fetch()
            discard.assert_called_once_with(src._file(cut))
            fetched = list(V.IneVida.TABLES.values())
            self.assertEqual(got.call_count, fetched.index(cut) + 1)


if __name__ == "__main__":
    unittest.main()
