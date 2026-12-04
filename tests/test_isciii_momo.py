"""MoMo's CSV (pipeline/sources/es/momo.py): the cleaning rules on a synthetic file written as MoMo writes it, with the
four province names that hold a comma inside quotes, and the processed shape."""

import contextlib
import csv
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from pipeline.sources.es import momo as S
from pipeline.sources.es.provinces import PROVINCES

DAYS = 3


def rows(days: int = DAYS, skip: tuple = (), extra: list | None = None, heat=lambda code, k: f"{k}.5") -> list[list[str]]:
    """Spain and the 52 provinces, all sexes and ages, `days` days from 2015-01-01, plus a community row and a subgroup
    row with an empty observed value (both ignored). `skip` drops (code, day index) pairs."""
    out = []
    for k in range(days):
        d = (S.FIRST + timedelta(days=k)).isoformat()
        out.append(["nacional", "", "", "España", "all", "todos", "all", "todos", d, "1000.25", "900", "800", "1000", heat("ES", k), "3"])
        out.append(["ccaa", "AN", "1", "Andalucía", "all", "todos", "all", "todos", d, "100", "90", "80", "110", "1", "0"])
        for code, (iso, name) in PROVINCES.items():
            if (code, k) in skip:
                continue
            ine = str(int(code))  # MoMo writes the INE code unpadded
            out.append(["provincia", iso, ine, name, "all", "todos", "all", "todos", d, "20", "18", "10", "30", heat(code, k), "0.4"])
            out.append(["provincia", iso, ine, name, "1", "hombres", "+85", "edad >= 85", d, "", "3", "1", "5", "0", "0"])
    return out + (extra or [])


def text(body: list[list[str]], header=S.HEADER) -> list[str]:
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_NONNUMERIC)
    w.writerow(header)
    for r in body:
        w.writerow(r)
    return buf.getvalue().splitlines(keepends=True)


class ParseTest(unittest.TestCase):
    def test_quoted_names_with_commas_and_the_output_shape(self):
        lines = text(rows())
        self.assertTrue(any('"Coruña, A"' in line for line in lines))
        got = S.parse(lines)
        self.assertEqual((got["first"], got["last"]), ("2015-01-01", "2015-01-03"))
        self.assertEqual(sorted(got["provinces"]), sorted(PROVINCES))
        self.assertEqual(got["provinces"]["15"], [0.5, 1.5, 2.5])  # A Coruña, whose name holds a comma
        self.assertEqual(got["provinces"]["07"], [0.5, 1.5, 2.5])  # Illes Balears, code "7" unpadded
        self.assertEqual(got["spain"], [0.5, 1.5, 2.5])
        self.assertEqual(got["empty_observed"], 52 * DAYS)  # subgroup empties are tolerated and counted

    def test_header_and_html_guard(self):
        with self.assertRaisesRegex(ValueError, "header"):
            S.parse(["<!DOCTYPE html>\n", "<html><body>Error</body></html>\n"])
        with self.assertRaisesRegex(ValueError, "header"):
            S.parse(text(rows(), header=S.HEADER[:-1] + ("otra",)))

    def test_unknown_scope(self):
        bad = rows(extra=[["municipio", "X", "1", "X", "all", "todos", "all", "todos", "2015-01-01", "1", "1", "1", "1", "0", "0"]])
        with self.assertRaisesRegex(ValueError, "ambito"):
            S.parse(text(bad))

    def test_ine_and_iso_must_match(self):
        bad = rows(extra=[["provincia", "M", "8", "Barcelona", "all", "todos", "all", "todos", "2015-01-04", "1", "1", "1", "1", "0", "0"]])
        with self.assertRaisesRegex(ValueError, "ISO code"):
            S.parse(text(bad))
        bad = rows(extra=[["provincia", "XX", "60", "Nowhere", "all", "todos", "all", "todos", "2015-01-04", "1", "1", "1", "1", "0", "0"]])
        with self.assertRaisesRegex(ValueError, "INE province"):
            S.parse(text(bad))

    def test_a_kept_row_needs_numbers_and_an_iso_day(self):
        with self.assertRaisesRegex(ValueError, "not a number"):
            S.parse(text(rows(heat=lambda code, k: "NA" if code == "28" and k == 1 else "0")))
        with self.assertRaisesRegex(ValueError, "not a number"):
            S.parse(text(rows(heat=lambda code, k: "-1" if code == "ES" else "0")))
        bad = rows()
        bad[0][8] = "01/01/2015"
        with self.assertRaisesRegex(ValueError, "ISO date"):
            S.parse(text(bad))

    def test_duplicate_missing_day_and_missing_province(self):
        dup = rows()
        dup.append(next(r for r in dup if r[0] == "provincia" and r[4] == "all"))
        with self.assertRaisesRegex(ValueError, "twice"):
            S.parse(text(dup))
        with self.assertRaisesRegex(ValueError, "expected every day"):
            S.parse(text(rows(skip=(("41", 1),))))
        with self.assertRaisesRegex(ValueError, "expected every day"):
            S.parse(text(rows(skip=(("41", 2),))))  # a series that ends early
        with self.assertRaisesRegex(ValueError, r"no all-ages rows for \['52'\]"):
            S.parse(text(rows(skip=tuple(("52", k) for k in range(DAYS)))))


class ProcessTest(unittest.TestCase):
    def test_process_returns_heat_only_with_the_files_date(self):
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            (raw / S.FILE).write_text("".join(text(rows())), encoding="utf-8")
            manifest = {S.FILE: {"last_modified": "Fri, 04 Dec 2026 06:59:53 GMT"}}
            with mock.patch.object(S.IsciiiMomo, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(S, "read_manifest", return_value=manifest), \
                    contextlib.redirect_stdout(io.StringIO()) as printed:
                got = S.IsciiiMomo().process()
        self.assertEqual(got["vintage"], "MoMo (CNE-ISCIII), 3 January 2015")
        self.assertEqual((got["data_until"], got["modified"], got["first"]), ("2015-01-03", "2026-12-04", "2015-01-01"))
        self.assertEqual(got["_files"], ["momo.csv"])
        self.assertEqual(set(got), {"vintage", "data_until", "modified", "first", "provinces", "spain", "_files"})
        self.assertIn(f"{52 * DAYS} empty observed cells", printed.getvalue())
        json.dumps(got)  # the interim is plain JSON

    def test_fetch_uses_the_cache_unless_forced(self):
        with mock.patch.object(S.IsciiiMomo, "download") as dl:
            S.IsciiiMomo().fetch()
            S.IsciiiMomo().fetch(force=True)
        self.assertEqual([c.kwargs["force"] for c in dl.call_args_list], [False, True])
        self.assertEqual(dl.call_args.args, (S.URL, S.FILE))


if __name__ == "__main__":
    unittest.main()
