"""INE's table of dwellings by intensity of use (pipeline/sources/es/ine_viviendas_consumo.py): the thousands point and
the BOM, the level read from the geography columns, the rest of a province read by its code, the identities that are
checked and the update date of the page. No network."""

import tempfile
import unittest
from pathlib import Path

from pipeline.sources.es import ine_viviendas_consumo as S
from pipeline.sources.es.ine import read_rows
from pipeline.sources.es.provinces import COMMUNITIES, PROVINCES

HEADER = "Total Nacional;Comunidades y Ciudades Autónomas;Provincias;Municipios;Consumo eléctrico;Total"


def counts(vacias=10, bajo=2, e1=3, e2=4, kwh=None, median=2196.0) -> dict:
    """A record that adds up: total = vacías + bajo + esporádico + bands."""
    kwh = kwh or [1] * len(S.KWH_BANDS)
    return {"vacias": vacias, "bajo": bajo, "esporadico_251_500": e1, "esporadico_501_750": e2,
            "esporadico": e1 + e2, "kwh": kwh, "total": vacias + bajo + e1 + e2 + sum(kwh), "mediana_kwh": median}


def fmt(v) -> str:
    return f"{v:,}".replace(",", ".")


def rows(geo: list[str], rec: dict) -> list[list[str]]:
    """The 18 rows of one place, in the table's shape (four geography columns, measure, value)."""
    geo = geo + [""] * (4 - len(geo))
    out = [[*geo, label, fmt(rec[key])] for key, label in S.COUNTS.items()]
    out += [[*geo, label, fmt(v)] for (label, _, _), v in zip(S.KWH_BANDS, rec["kwh"])]
    return out + [[*geo, S.MEDIAN, fmt(int(rec["mediana_kwh"]))]]


def add(*recs) -> dict:
    out = counts(0, 0, 0, 0, [0] * len(S.KWH_BANDS))
    for r in recs:
        for k in ("vacias", "bajo", "esporadico_251_500", "esporadico_501_750", "esporadico", "total"):
            out[k] += r[k]
        out["kwh"] = [a + b for a, b in zip(out["kwh"], r["kwh"])]
    return out


def table() -> dict:
    """A whole consistent table read back: one listed municipality and one rest in Soria (42), one listed municipality
    in every other province, every province in its community, all adding up to Spain."""
    nat = S.SPAIN
    out: list[list[str]] = []
    provinces = {}
    for p, (_, name) in PROVINCES.items():
        comm = next(c for c, (_, provs) in COMMUNITIES.items() if p in provs)
        listed = counts(vacias=int(p))
        recs = [listed]
        out += rows([nat, f"{comm} X", f"{p} {name}", f"{p}001 Uno"], listed)
        if p == "42":
            rest = counts(vacias=50)
            recs.append(rest)
            out += rows([nat, f"{comm} X", f"{p} {name}", f"{p}999 Resto de Soria,"], rest)
        provinces[p] = add(*recs)
        out += rows([nat, f"{comm} X", f"{p} {name}"], provinces[p])
    for c, (_, provs) in COMMUNITIES.items():
        out += rows([nat, f"{c} X"], add(*(provinces[p] for p in provs)))
    out += rows([nat], add(*provinces.values()))
    return {"rows": out}


class ReadTest(unittest.TestCase):
    def test_bom_and_thousands_point(self):
        rec = counts(vacias=1594, kwh=[1200] + [0] * 10, median=2196)
        text = "﻿" + HEADER + "\r\n" + "\r\n".join(";".join(r) for r in rows([S.SPAIN, "", "", "39047 Noja"], rec))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.csv"
            path.write_bytes(text.encode("utf-8"))
            got = S.read(read_rows(path))
        self.assertEqual(got["municipality"]["39047"]["vacias"], 1594)
        self.assertEqual(got["municipality"]["39047"]["kwh"][0], 1200)
        self.assertEqual(got["municipality"]["39047"]["mediana_kwh"], 2196)
        self.assertEqual(got["names"], {"39047": "Noja"})

    def test_level_by_column_and_rest_by_code(self):
        nat = S.SPAIN
        self.assertEqual(S.level([nat, "", "", "", "x", "1"]), ("spain", None))
        self.assertEqual(S.level([nat, "17 Rioja, La", "", "", "x", "1"]), ("community", "17"))
        self.assertEqual(S.level([nat, "17 Rioja, La", "26 Rioja, La", "", "x", "1"]), ("province", "26"))
        self.assertEqual(S.level([nat, "17 Rioja, La", "26 Rioja, La", "26089 Logroño", "x", "1"]),
                         ("municipality", "26089"))
        # the truncated label says nothing; the code does
        self.assertEqual(S.level([nat, "17 Rioja, La", "26 Rioja, La", "26999 Resto de Rioja,", "x", "1"]),
                         ("rest", "26999"))

    def test_a_row_without_a_code_raises(self):
        nat = S.SPAIN
        for row in ([nat, "17 Rioja, La", "26 Rioja, La", "Logroño", "x", "1"],  # municipality with no code
                    [nat, "17 Rioja, La", "26 Rioja, La", "2608 Logroño", "x", "1"],  # four digits
                    [nat, "17 Rioja, La", "Rioja, La", "", "x", "1"],  # province with no code
                    [nat, "Rioja, La", "", "", "x", "1"],  # community with no code
                    ["Total", "", "", "", "x", "1"]):  # no geography at all
            with self.subTest(row=row), self.assertRaises(ValueError):
                S.level(row)

    def test_a_missing_cell_raises(self):
        data = rows([S.SPAIN], counts())
        data[1][5] = ".."
        with self.assertRaises(ValueError):
            S.read(data)

    def test_an_unknown_measure_raises(self):
        data = rows([S.SPAIN], counts())
        data[0][4] = "Viviendas principales"
        with self.assertRaises(ValueError):
            S.read(data)


class CheckTest(unittest.TestCase):
    def test_a_consistent_table_passes(self):
        data = S.read(table()["rows"])
        S.check(data)
        self.assertEqual(sorted(data["rest"]), ["42999"])

    def broken(self, edit) -> None:
        data = S.read(table()["rows"])
        edit(data)
        with self.assertRaises(RuntimeError):
            S.check(data)

    def test_a_band_sum_that_breaks_raises(self):
        self.broken(lambda d: d["municipality"]["28001"]["kwh"].__setitem__(3, 99))

    def test_a_broken_sporadic_split_raises(self):
        def edit(d):
            d["spain"][None]["esporadico_251_500"] += 1  # the total still adds up; the halves no longer do
        self.broken(edit)

    def test_listed_and_rest_not_the_province_raises(self):
        def edit(d):  # the rest moves one dwelling from empty to very low use and adds one to its total: it adds up,
            r = d["rest"]["42999"]  # but the province no longer does
            r["bajo"] += 1
            r["total"] += 1
        self.broken(edit)

    def test_provinces_not_spain_raises(self):
        def edit(d):
            for lvl, code in (("province", "42"), ("rest", "42999")):
                d[lvl][code]["bajo"] += 1
                d[lvl][code]["total"] += 1
        self.broken(edit)

    def test_a_missing_province_raises(self):
        self.broken(lambda d: d["province"].pop("42"))

    def test_communities_not_spain_raises(self):
        def edit(d):  # one community moves a dwelling from empty to very low use and adds one: it adds up, Spain doesn't
            c = d["community"]["07"]
            c["bajo"] += 1
            c["total"] += 1
        self.broken(edit)

    def test_a_missing_community_raises(self):
        self.broken(lambda d: d["community"].pop("07"))


class UpdatedTest(unittest.TestCase):
    def test_the_date_comes_from_the_page(self):
        page = "<p>Notas:</p><p>Se han actualizado los datos de la tabla el 22/11/2024</p>"
        self.assertEqual(S.updated(page), "2024-11-22")

    def test_no_date_raises(self):
        with self.assertRaises(RuntimeError):
            S.updated("<p>Notas: ninguna</p>")


if __name__ == "__main__":
    unittest.main()
