"""The census figures of every municipality (pipeline/sources/es/ine_poblacion_censos.py) on cut-down copies of INE's
intercensal pages: the header and value rows as INE prints them, the figures and sentences copied from the real pages
(downloaded on 4 December 2026), the extract fetch keeps and what process makes of it."""

import gzip
import unittest

from pipeline.build import spain_poblacion_1900 as S
from pipeline.sources.es import ine_poblacion_censos as C

CENSUSES = (1842, 1857, 1860, 1877, 1887, 1897, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001,
            2011, 2021)


def page(code: str, name: str, derecho: dict, hecho: dict | None = None, sentences=(), notes=(), marks=None,
         province: str = "28&nbsp;Madrid") -> str:
    """An intercensal page as INE builds it: the header, one <th> per census (a census printed twice under `marks`:
    {year: ["", "[1]"]}), the rows of población de hecho and de derecho ("..": no figure), the changes and footnotes."""
    hecho = hecho or {}
    cols = [(y, m) for y in CENSUSES for m in (marks or {}).get(y, [""])]
    ths = "".join(f'<th align="left" colspan="1" class="cabtab" headers="censo" id="{y}">\n {y}&nbsp;{m}\n <br />\n</th>'
                  for y, m in cols)
    row = lambda k, vals: "".join(f'<td class="dattab" headers="{k} {y}">\n {vals.get(y, "..")}\n </td>' for y, _ in cols)
    paras = "".join(f'<p>\n<Img SRC="crece.gif" alt="Crece">\n&nbsp;{s}\n</p>' for s in [*sentences, *notes])
    head = (f"Provincia:&nbsp;{province}&nbsp;&nbsp;&nbsp;\n&nbsp;&nbsp;&nbsp;&nbsp;Municipio:&nbsp;{code}&nbsp;{name}"
            if code else f"Provincia:&nbsp;{province}&nbsp;(TOTAL PROVINCIAL)")
    return (f'<span class="TITULOH3">\n {head}&nbsp;&nbsp;\n </span><table width="100%" SUMMARY="datos"><tr>'
            f'<td class="cabtab" rowspan="2"></td><th colspan="19" class="cabtab" id="censo">Censo</th></tr><tr>{ths}</tr>'
            f'<tr><th class="dattab1" id="pHecho">Población de Hecho</th>{row("pHecho", hecho)}</tr>'
            f'<tr><th class="dattab1" id="pDerecho">Población de Derecho</th>{row("pDerecho", derecho)}</tr></table>'
            f'<table summary="alteraciones"><tr><td class="alteraciones">{paras}</td></tr></table>')


def record(html: str, url: str = "https://www.ine.es/x") -> dict:
    """What fetch keeps of a page: read_page plus its status and URL."""
    r = C.read_page(html)
    return {"url": url, "retrieved": "2026-12-04T15:00:00+00:00", "status": "nodata" if r.pop("nodata", False) else 200,
            **r}


MADRID = page("28079", "Madrid", {1900: 540109, 1910: 556958, 1940: 1096466, 1950: 1527894, 1991: 2909792},
              {1900: 539835, 1910: 599807, 1991: 2984576}, sentences=[
                  "Entre el Censo de 1887 y el anterior, crece el término del municipio porque incorpora a 28500 "
                  "(La Alameda)",
                  "Entre el Censo de 1950 y el anterior, crece el término del municipio porque incorpora a 28501 "
                  "(Aravaca), 28502 (Barajas de Madrid), 28504 (Canillas), 28505 (Canillejas), 28506 (Carabanchel "
                  "Alto), 28507 (Carabanchel Bajo), 28508 (Chamartín de la Rosa), 28509 (Fuencarral), 28510 "
                  "(Hortaleza), 28513 (El Pardo), 28514 (Vallecas) y 28515 (Vicálvaro)"])
ARAVACA = page("28501", "Aravaca", {1900: 756, 1910: 898, 1940: 1102}, {1900: 861, 1910: 985, 1940: 1263}, sentences=[
    "Entre el Censo de 1950 y el anterior, este municipio desaparece porque se integra en el municipio 28079 (Madrid)"])
VALENCIA = page("46250", "València", {1897: 203958, 1900: 215687, 1910: 233018}, {1900: 213550, 1910: 233348},
                marks={1897: ["", "[1]"], 1900: ["", "[1]"]}, province="46&nbsp;Valencia/València",
                notes=["[1] En estos censos, este municipio se denominaba: Valencia."])
CAMPELLO = page("03050", "Campello, el", {1910: 3015, 1920: 3094, 1991: 10802}, {1910: 2928, 1920: 2992},
                marks={1910: ["", "[1]"]}, province="3&nbsp;Alicante/Alacant", sentences=[
                    "Entre el Censo de 1910 y el anterior, aparece este municipio porque se segrega del municipio 03014 "
                    "(Alicante)"], notes=["[1] En estos Censos se denominaba Campello"])
ALICANTE = page("03014", "Alacant / Alicante", {1900: 50495, 1910: 55116}, {1900: 50142, 1910: 55300},
                province="3&nbsp;Alicante/Alacant", sentences=[
                    "Entre el Censo de 1857 y el anterior, disminuye el término del municipio porque independiza a 03004 "
                    "(Aguas de Busot).",
                    "Entre el Censo de 1910 y el anterior, disminuye el término del municipio porque independiza a 03050 "
                    "(Campello).",
                    "Entre el Censo de 1940 y el anterior, crece el término del municipio porque incorpora a 03505 "
                    "(Villafranqueza)"])
LANTARON = page("01902", "Lantarón", {1981: 827, 1991: 804}, {1981: 781, 1991: 648}, province="1&nbsp;Araba/Álava",
                sentences=["Entre el Censo de 1981 y el anterior, aparece este municipio porque se fusionan los "
                           "municipios 01015 (Bergüenda) y 01048 (Salcedo)"])
CEUTA = page("51001", "Ceuta", {1900: 13843, 1910: 24249, 1991: 73208}, {1900: 13269, 1910: 23907},
             province="51&nbsp;Ceuta", sentences=["(*) La ciudad de Ceuta se segrega de la provincia de Cádiz en 1930"])
PROVINCE = page("", "", {1900: 773011, 1991: 4845851}, {1900: 775034, 1991: 4935642})
NO_DATA = "<html><body><p>No existen datos para esa consulta</p></body></html>"


class ReadPageTest(unittest.TestCase):
    def test_madrid(self):
        r = record(MADRID)
        self.assertEqual(r["name"], "Madrid")
        f = C.figures(r, "28079")
        self.assertEqual(f["derecho"]["1900"], 540109)
        self.assertEqual(f["hecho"]["1900"], 539835)
        self.assertNotIn("1920", f["derecho"])  # «..»
        self.assertNotIn("2021", f["derecho"])  # outside YEARS
        self.assertEqual(C.followed(r, "28079"), {f"285{k:02d}" for k in (1, 2, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15)})

    def test_valencia_prints_1900_twice(self):
        f = C.figures(record(VALENCIA), "46250")
        self.assertEqual(f["derecho"]["1900"], 215687)
        bad = record(VALENCIA)
        k = [y for y, _ in bad["columns"]].index(1900)
        bad["derecho"][k] = "215000"  # the two 1900 columns disagree
        with self.assertRaisesRegex(ValueError, "two derecho figures for 1900"):
            C.figures(bad, "46250")

    def test_a_row_that_does_not_match_the_header_fails(self):
        r = record(MADRID)
        r["hecho"] = r["hecho"][:-1]
        with self.assertRaisesRegex(ValueError, "columns"):
            C.figures(r, "28079")

    def test_a_page_for_another_code_fails(self):
        with self.assertRaisesRegex(ValueError, "headed"):
            C.figures(record(MADRID), "28080")

    def test_province_total(self):
        r = record(PROVINCE)
        self.assertIsNone(r["name"])
        self.assertEqual(C.figures(r, "28")["derecho"], {"1900": 773011, "1991": 4845851})

    def test_no_data(self):
        self.assertEqual(record(NO_DATA)["status"], "nodata")

    def test_gzip(self):
        body = MADRID.encode()
        self.assertEqual(C.unzip(gzip.compress(body)), body)
        self.assertEqual(C.unzip(body), body)

    def test_followed_from_1910_only(self):
        # Alicante's 1857 change predates 1900; El Campello (1910) and Villafranqueza (1940) are followed.
        self.assertEqual(C.followed(record(ALICANTE), "03014"), {"03050", "03505"})
        # A code written with its number in the province alone.
        tereso = page("26142", "Ventrosa", {1900: 500}, province="26&nbsp;Rioja (La)", sentences=[
            "Entre el Censo de 1920 y el anterior, crece el término del municipio porque incorpora a 504 Rivas de Tereso"])
        self.assertEqual(C.followed(record(tereso), "26142"), {"26504"})


class NormalizedTest(unittest.TestCase):
    def test_codes_in_full(self):
        gone = "Entre el Censo de 1981 y el anterior, este municipio desaparece porque "
        self.assertEqual(C.normalized(gone + "se integra en el municipio 6112 (Huete)", "16054"),
                         gone + "se integra en el municipio 16112 (Huete)")
        self.assertEqual(C.normalized(gone + "se integra en el municipio 9211 (Melgar de Fernamental, prov. de Burgos)",
                                      "34162"), gone + "se integra en el municipio 09211 (Melgar de Fernamental, prov. de Burgos)")
        self.assertEqual(C.normalized(gone + "se integra en el municipio a 05097 (La Horcajada)", "05071"),
                         gone + "se integra en el municipio 05097 (La Horcajada)")
        self.assertEqual(C.normalized(gone + "se agrupa en el municipio 909.Morelabor", "18113"),
                         gone + "se agrupa en el municipio 18909 (Morelabor")
        self.assertEqual(C.normalized(gone + "se integra en el municipio 71Cubo de la Solana)", "42511"),
                         gone + "se integra en el municipio 42071 (Cubo de la Solana)")
        self.assertEqual(C.followed({"sentences": [gone + "se integra en el municipio 6112 (Huete)"]}, "16054"), {"16112"})


class ProcessTest(unittest.TestCase):
    def processed(self, pages: dict, provinces: dict | None = None) -> dict:
        extract = {"parser": C.PARSER, "pages": {c: record(h) for c, h in pages.items()},
                   "provinces": {p: record(h) for p, h in (provinces or {}).items()}}
        return C.processed(extract, "2026-12-04")

    def test_aravaca_absorbed_into_madrid(self):
        out = self.processed({"28079": MADRID, "28501": ARAVACA}, {"28": PROVINCE})
        self.assertEqual(out["municipalities"]["28501"]["derecho"]["1900"], 756)
        (e,) = out["events"]
        self.assertEqual((e["code"], e["kind"], e["into"], e["between_censuses"]),
                         ("28501", "absorbed", ["28079"], [1940, 1950]))
        self.assertEqual(out["unread"]["mirror"], 1)  # Madrid's side of 1950; 1887 is before 1910
        self.assertEqual(out["unread"]["before_1910"], 1)
        self.assertEqual(out["provinces"]["28"]["hecho"]["1900"], 775034)

    def test_el_campello_split_from_alicante(self):
        out = self.processed({"03014": ALICANTE, "03050": CAMPELLO})
        split = [e for e in out["events"] if e["kind"] == "split"]
        self.assertEqual([(e["code"], e["from"], e["between_censuses"]) for e in split], [("03050", ["03014"], [1900, 1910])])
        self.assertNotIn("1900", out["municipalities"]["03050"]["derecho"])

    def test_lantaron_merger(self):
        out = self.processed({"01902": LANTARON})
        self.assertEqual([(e["kind"], e["from"]) for e in out["events"]], [("merged", ["01015", "01048"])])

    def test_ceuta_province_note(self):
        renamed = page("11023", "Medina Sidonia", {1900: 12000}, province="11&nbsp;Cádiz", sentences=[
            "(*) Corrección en la denominación del municipio. De: (11023) Medina-Sidonia. A: Medina Sidonia. (2018)"])
        self.assertEqual(self.processed({"11023": renamed})["unread"]["note"], 1)  # its own code only
        out = self.processed({"51001": CEUTA})
        self.assertEqual(out["events"], [])
        self.assertEqual(out["unread"]["note"], 1)

    def test_a_part_moved_is_a_transfer(self):
        gamboa = page("01008", "Arrazua-Ubarrundia", {1900: 1000}, province="1&nbsp;Araba/Álava", sentences=[
            "Entre el Censo de 1960 y el anterior, crece el término del municipio porque incorpora parte de 01512 "
            "(Gamboa)"])
        out = self.processed({"01008": gamboa, "01512": page("01512", "Gamboa", {1900: 900}, province="1&nbsp;Araba/Álava")})
        self.assertEqual(out["transfers"], [{"code": "01008", "other": "01512", "between_censuses": [1950, 1960]}])

    def test_a_transfer_dated_inside_the_census_sentence(self):
        montilla = page("14042", "Montilla", {1900: 13000}, province="14&nbsp;Córdoba", sentences=[
            "Entre el censo de 2001 y el anterior (en 1996), disminuye el término del municipio porque transfiere la "
            "entidad Santa Cruz a 14021 (Córdoba)."])
        out = self.processed({"14042": montilla, "14021": page("14021", "Córdoba", {1900: 58000}, province="14&nbsp;Córdoba")})
        self.assertEqual(out["transfers"], [{"code": "14042", "other": "14021", "between_censuses": [1991, 2001]}])

    def test_a_place_named_by_its_own_code_is_not_a_municipality(self):
        # The real pages of Ajalvir and Daganzo de Arriba: «285004» is the place that moved, not La Alameda (28500).
        ajalvir = page("28002", "Ajalvir", {1900: 761, 1960: 933}, sentences=[
            "Entre el Censo de 1960 y el anterior, disminuye el término del municipio porque transfiere 285004 (Daganzo "
            "de Abajo) a 28053 (Daganzo de Arriba)"])
        daganzo = page("28053", "Daganzo de Arriba", {1900: 662, 1960: 723}, sentences=[
            "Entre el Censo de 1960 y el anterior, crece el término del municipio porque recibe 285004 (Daganzo de "
            "Abajo) de 28002 (Ajalvir)"])
        out = self.processed({"28002": ajalvir, "28053": daganzo})
        self.assertEqual(out["transfers"], [{"code": "28002", "other": "28053", "between_censuses": [1950, 1960]}])
        with self.assertRaisesRegex(ValueError, r"transfers name \['28053'\]"):  # a side without a page fails
            self.processed({"28002": ajalvir})

    def test_a_village_split_off_after_1900_and_gone_into_another(self):
        # The real pages: Cibanal was part of Argusino in 1900, split off in the 1920s and went into Villar del Buey in
        # the 1960s; Argusino went under the reservoir of La Almendra. Argusino's 906 of 1900 count with Villar del
        # Buey, the only municipality of today on any of that land; from 1930 on, Argusino's own figure is left out.
        argusino = page("49500", "Argusino", {1900: 906, 1910: 1008, 1920: 1005, 1930: 501, 1940: 476, 1950: 480,
                                              1960: 424}, province="49&nbsp;Zamora", sentences=[
            "Entre el Censo de 1857 y el anterior, crece el término del municipio porque incorpora a 49506 (Cibanal)",
            "Entre el Censo de 1930 y el anterior, disminuye el término del municipio porque independiza a 49506 "
            "(Cibanal)", "1970 desaparecido bajo el embalse de La Almendra"])
        cibanal = page("49506", "Cibanal", {1842: 90, 1930: 407, 1940: 418, 1950: 390, 1960: 340},
                       province="49&nbsp;Zamora", sentences=[
            "Entre el Censo de 1857 y el anterior, este municipio desaparece porque se integra en el municipio 49500 "
            "(Argusino)",
            "Entre el Censo de 1930 y el anterior, aparece este municipio porque se segrega del municipio 49500 "
            "(Argusino)",
            "Entre el Censo de 1970 y el anterior, este municipio desaparece porque se integra en el municipio 49264 "
            "(Villar del Buey)"])
        villar = page("49264", "Villar del Buey", {1900: 948, 1910: 855, 1920: 839, 1930: 830, 1940: 751, 1950: 771,
                                                   1960: 854, 1970: 970, 1981: 680, 1991: 990},
                      province="49&nbsp;Zamora", sentences=[
            "Entre el Censo de 1857 y el anterior, crece el término del municipio porque incorpora a 495092 (Pasariegos)",
            "Entre el Censo de 1970 y el anterior, crece el término del municipio porque incorpora a 49506 (Cibanal)"])
        out = self.processed({"49500": argusino, "49506": cibanal, "49264": villar})
        made = {y: S.census_units(out["municipalities"], ["49264"], out["events"], out["transfers"], y)
                for y in (1900, 1930, 1991)}
        self.assertEqual([(u["codes"], u["current"], u["pop"]) for u in made[1900]["units"]],
                         [(["49264", "49500"], ["49264"], 948 + 906)])
        self.assertEqual(made[1900]["left_out"], [])
        self.assertEqual(made[1900]["split_joined"], 1)
        self.assertEqual([(u["codes"], u["pop"]) for u in made[1930]["units"]], [(["49264", "49506"], 830 + 407)])
        self.assertEqual(made[1930]["left_out"], [{"code": "49500", "name": "Argusino", "pop": 501}])
        self.assertEqual([(u["codes"], u["pop"]) for u in made[1991]["units"]], [(["49264"], 990)])

    def test_an_unknown_sentence_fails(self):
        odd = page("28079", "Madrid", {1900: 1}, sentences=["Entre el Censo de 1950 y el anterior, el municipio se muda"])
        with self.assertRaisesRegex(ValueError, "unknown change"):
            self.processed({"28079": odd})

    def test_an_unknown_note_fails(self):
        odd = page("28079", "Madrid", {1900: 1}, sentences=["(*) Parte de su término pasó a 28080 (Otro)"])
        with self.assertRaisesRegex(ValueError, "unknown sentence"):
            self.processed({"28079": odd})

    def test_a_failed_page_stops_process(self):
        extract = {"parser": C.PARSER, "pages": {"28079": {"url": "u", "status": 500}}, "provinces": {}}
        with self.assertRaisesRegex(RuntimeError, "failed"):
            C.processed(extract, "2026-12-04")


if __name__ == "__main__":
    unittest.main()
