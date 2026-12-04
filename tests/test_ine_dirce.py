"""INE's active enterprises by municipality (DIRCE, table 4721; pipeline/sources/es/ine_dirce.py, DECISIONS F296) read
from a small CSV written here in the file's own shape: a BOM, Spanish thousands separators, "" for a cell not published
at that size and "." for a secret one, the years before the 2023 break dropped, and every rule that fails the
process."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pipeline.sources.es import ine_dirce as D
from pipeline.sources.es.ine import stream_rows
from pipeline.sources.es.provinces import PROVINCES

HEADER = "Totales Territoriales;Provincias;Municipios;Grupos CNAE;Periodo;Total"
LABELS = {v: k for k, v in D.GROUP_LABELS.items()}
YEARS = (2022, 2023, 2025)


def es_int(v: int) -> str:
    """12345 → '12.345', as the file writes it."""
    return f"{v:,}".replace(",", ".")


def block(total: int) -> dict[str, int]:
    """A province or Spain whose groups add up: total = industria + construccion + comercio + servicios, and servicios
    the sum of its six groups."""
    parts = {"industria": total // 10, "construccion": total // 10, "comercio": total // 5}
    services = total - sum(parts.values())
    six = {g: services // 6 for g in D.SERVICE_GROUPS}
    six["otros"] += services - sum(six.values())
    return {"total": total, **parts, "servicios": services, **six}


def rows(spain_extra: int = 0, madrid: dict | None = None, extra: list[str] = ()) -> list[str]:
    """The CSV lines: Spain, the 52 provinces (Madrid larger) and three municipalities of Madrid in each year of YEARS."""
    out = [HEADER]
    for y in YEARS:
        figures = {p: block(1000 * (3 if p == "28" else 1) + (y - 2022)) for p in PROVINCES}
        spain = {g: sum(f[g] for f in figures.values()) for g in figures["28"]}
        spain["total"] += spain_extra
        for g, v in spain.items():
            out.append(f"Total Nacional;;;{LABELS[g]};{y};{es_int(v)}")
        for p, f in figures.items():
            for g, v in f.items():
                out.append(f"Total Nacional;{p} {PROVINCES[p][1]};;{LABELS[g]};{y};{es_int(v)}")
        muni = madrid or {"total": "1.234", "industria": "100", "construccion": "134", "comercio": "500", "servicios": "500"}
        for g, v in muni.items():
            out.append(f"Total Nacional;28 Madrid;28079 Madrid;{LABELS[g]};{y};{v}")
        out.append(f"Total Nacional;28 Madrid;28001 Acebeda, La;Total;{y};.")
        out.append(f"Total Nacional;28 Madrid;28001 Acebeda, La;Industria;{y};")
        out.append(f"Total Nacional;15 Coruña, A;15026 Cesuras;Total;{y};")
    return out + list(extra)


def parse(lines: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "4721.csv"
        path.write_bytes(("﻿" + "\n".join(lines) + "\n").encode("utf-8"))
        return D.parse(stream_rows(path))


class Cells(unittest.TestCase):
    def test_thousands_secret_and_not_published(self):
        self.assertEqual(D.cell("3.310.824"), 3310824)
        self.assertEqual(D.cell("4"), 4)
        self.assertEqual(D.cell("."), D.SECRET)
        self.assertIsNone(D.cell(""))
        with self.assertRaises(ValueError):
            D.cell("..")


class Parse(unittest.TestCase):
    def setUp(self):
        self.data = parse(rows())

    def test_years_before_the_break_are_dropped_but_spains_last_total(self):
        self.assertEqual(self.data["years"], [2023, 2025])
        spain_2022 = sum(1000 * (3 if p == "28" else 1) for p in PROVINCES)
        self.assertEqual(self.data["before"], {"year": 2022, "total": spain_2022})

    def test_a_municipality_keeps_secret_and_not_published_apart(self):
        m = self.data["municipalities"]
        self.assertEqual(m["28079"], {"name": "Madrid", "total": [1234, 1234], "industria": [100, 100],
                                      "construccion": [134, 134], "comercio": [500, 500], "servicios": [500, 500]})
        self.assertEqual(m["28001"]["name"], "La Acebeda")
        self.assertEqual(m["28001"]["total"], ["s", "s"])
        self.assertEqual(m["28001"]["industria"], [None, None])
        self.assertEqual(m["28001"]["comercio"], [None, None])  # a group the file does not list at all
        self.assertEqual(m["15026"]["total"], [None, None])

    def test_spain_and_provinces_carry_every_group(self):
        self.assertEqual(sorted(self.data["provinces"]), sorted(PROVINCES))
        self.assertEqual(set(self.data["spain"]), set(D.GROUPS + D.SERVICE_GROUPS))
        self.assertEqual(self.data["provinces"]["28"]["total"], [3001, 3003])


class Failures(unittest.TestCase):
    def test_a_file_without_the_first_comparable_year(self):
        lines = [r for r in rows() if ";2023;" not in r]
        with self.assertRaisesRegex(ValueError, "no 2023"):
            parse(lines)

    def test_provinces_that_do_not_add_up_to_spain(self):
        with self.assertRaisesRegex(ValueError, "provinces add up"):
            parse(rows(spain_extra=1))

    def test_groups_that_do_not_add_up_to_the_total(self):
        madrid = {"total": "1.235", "industria": "100", "construccion": "134", "comercio": "500", "servicios": "500"}
        with self.assertRaisesRegex(ValueError, "28079 Madrid's four groups"):
            parse(rows(madrid=madrid))

    def test_a_secret_group_is_not_a_mismatch(self):
        madrid = {"total": "1.235", "industria": ".", "construccion": "134", "comercio": "500", "servicios": "500"}
        self.assertEqual(parse(rows(madrid=madrid))["municipalities"]["28079"]["industria"], ["s", "s"])

    def test_an_unknown_group(self):
        with self.assertRaisesRegex(ValueError, "unknown group"):
            parse(rows(extra=["Total Nacional;;;A Agricultura;2025;1"]))

    def test_a_missing_province(self):
        with self.assertRaisesRegex(ValueError, "Spain's 52"):
            parse([r for r in rows() if ";52 " not in r])


class Contract(unittest.TestCase):
    def test_the_source(self):
        s = D.IneDirceMunicipios()
        self.assertEqual((s.id, s.TABLE, D.FIRST_COMPARABLE), ("ine_dirce_municipios", 4721, 2023))
        self.assertIn("Elaboración propia con datos del INE", s.info.license)
        self.assertEqual(D.PARTS, ["industria", "construccion", "comercio", "servicios"])


if __name__ == "__main__":
    unittest.main()
