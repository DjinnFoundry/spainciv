"""The DGT's crashes with animals (pipeline/sources/es/dgt_animales.py): codes decoded with the dictionary's own sheets
(the repeated labels told apart by the wild/domestic column), the Excel serial date, the hour as a fraction of the day,
the year filter, and the rows that make it fail."""

import unittest

from pipeline.sources.es import dgt_animales as dgt

HEAD = ["ID_NUM", "IND_ACCDA", "IND_ACCIV", "TOTAL_MU30DF", "TOTAL_HG30DF", "TOTAL_HL30DF", "FECHA_ACCIDENTE",
        "HORA_ACCIDENTE", "MES_1F", "ANYO", "CCAA_1F", "PROVINCIA_1F", "COD_MUNICIPIO", "CARRETERA", "KM", "SENTIDO_1F",
        "TIPO_VIA_3F", "TITULARIDAD_VIA_2F", "TIPO_ANIMAL_1F", "TIPO_ANIMAL_2F"]
DICTIONARY = {
    "TIPO_ANIMAL_1F": [["Valor", "Etiqueta"], ["0", "Animal no identificado", None], ["1", "Ave", None],
                       ["8", "Jabalí", None], ["18", "Otro animal", None], ["19", "Ave"], ["20", "Canino"],
                       ["27", "Otro animal"]],
    "TIPO_ANIMAL_2F": [["Valor", "Etiqueta"], ["0", "Animal no identificado"], ["1", "Silvestre"], ["2", "Doméstico"]],
    "PROVINCIA_1F": [["Valor", "Etiqueta"], ["2", "Albacete"], ["9", "Burgos"]],
}


def row(**kw):
    base = {"ID_NUM": "1", "IND_ACCDA": "1", "IND_ACCIV": "0", "TOTAL_MU30DF": "0", "TOTAL_HG30DF": "0",
            "TOTAL_HL30DF": "0", "FECHA_ACCIDENTE": "45711", "HORA_ACCIDENTE": "0.75", "MES_1F": "2", "ANYO": "2025",
            "CCAA_1F": "7", "PROVINCIA_1F": "2", "COD_MUNICIPIO": "00000", "CARRETERA": "CM-3201",
            "KM": "71.415999999999997", "SENTIDO_1F": "1", "TIPO_VIA_3F": "2", "TITULARIDAD_VIA_2F": "2",
            "TIPO_ANIMAL_1F": "8", "TIPO_ANIMAL_2F": "1"}
    base.update(kw)
    return [base[h] for h in HEAD]


def decode(*rows):
    return dgt.decode([HEAD, *rows], DICTIONARY)


class DecodeTest(unittest.TestCase):
    def test_a_row(self):
        out = decode(row())
        self.assertEqual(out["columns"], dgt.COLUMNS)
        # 45711 is 23 February 2025; 0.75 of a day is 18:00
        self.assertEqual(out["rows"], [["02", None, "CM-3201", 71.416, 2, 23, 1080, 8, "wild", 0, 0, 0, 0]])
        self.assertEqual(out["species"], {"8": {"label": "Jabalí", "kind": "wild"}})

    def test_repeated_labels_told_apart_by_kind(self):
        out = decode(row(TIPO_ANIMAL_1F="1", TIPO_ANIMAL_2F="1"), row(TIPO_ANIMAL_1F="19", TIPO_ANIMAL_2F="2"),
                     row(TIPO_ANIMAL_1F="18", TIPO_ANIMAL_2F="1"), row(TIPO_ANIMAL_1F="27", TIPO_ANIMAL_2F="2"),
                     row(TIPO_ANIMAL_1F="0", TIPO_ANIMAL_2F="0"))
        self.assertEqual(out["species"], {"0": {"label": "Animal no identificado", "kind": "unknown"},
                                          "1": {"label": "Ave", "kind": "wild"},
                                          "18": {"label": "Otro animal", "kind": "wild"},
                                          "19": {"label": "Ave", "kind": "domestic"},
                                          "27": {"label": "Otro animal", "kind": "domestic"}})

    def test_victims_municipality_and_no_road(self):
        out = decode(row(IND_ACCDA="0", IND_ACCIV="1", TOTAL_MU30DF="1", TOTAL_HG30DF="2", TOTAL_HL30DF="3",
                         COD_MUNICIPIO="02003", CARRETERA="No inventariada", PROVINCIA_1F="9"))
        self.assertEqual(out["rows"][0][:3], ["09", "02003", None])
        self.assertEqual(out["rows"][0][-4:], [1, 1, 2, 3])

    def test_hours(self):
        self.assertEqual(dgt.day_minute("0"), 0)
        self.assertEqual(dgt.day_minute("0.29166666666666669"), 420)
        self.assertEqual(dgt.day_minute("0.99999"), 1439)  # rounds to 1440: the last minute
        with self.assertRaises(ValueError):
            dgt.day_minute("1.5")

    def test_other_years_left_out(self):
        out = decode(row(), row(ANYO="2024", FECHA_ACCIDENTE="45346", MES_1F="2"))
        self.assertEqual((len(out["rows"]), out["other_years"]), (1, 1))

    def test_failures(self):
        for bad in (row(IND_ACCDA="1", IND_ACCIV="1"), row(IND_ACCDA="0", IND_ACCIV="0"), row(MES_1F="3"),
                    row(TIPO_ANIMAL_1F="5"), row(TIPO_ANIMAL_2F="7"), row(PROVINCIA_1F="99")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode(bad)
        with self.assertRaises(ValueError):  # one code, two kinds
            decode(row(TIPO_ANIMAL_1F="8", TIPO_ANIMAL_2F="1"), row(TIPO_ANIMAL_1F="8", TIPO_ANIMAL_2F="2"))
        with self.assertRaises(ValueError):  # a column missing
            dgt.decode([HEAD[:-1], row()[:-1]], DICTIONARY)

    def test_page_update_date(self):
        html = ('<div><strong>Fecha última actualización:</strong><span class="float-right">21/10/2026</span></div>')
        self.assertEqual(dgt.page_updated(html), "2026-10-21")
        with self.assertRaises(ValueError):
            dgt.page_updated("<p>nada</p>")


if __name__ == "__main__":
    unittest.main()
