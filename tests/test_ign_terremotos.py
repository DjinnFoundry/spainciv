"""The IGN's earthquake catalogue (pipeline/sources/es/ign_terremotos.py): the padded, ;-separated CSV with its broken
header read by position, the Roman intensities and ranges, empty magnitudes and dates; and the multipart POST the
download sends (core/fetch.multipart). No network."""

import unittest
from datetime import date
from unittest import mock

from pipeline.core import fetch
from pipeline.sources.es import ign_terremotos as S

SAMPLE = ("      Evento;       Fecha;        Hora;     Latitud;    Longitud;  Prof. (Km);       Inten.;        Mag.;   "
          "Tipo Mag.;Localizaci�n\r\n"
          "         995;  21/03/1829;    18:39:00;     38.0833;     -0.6833;         0.0;        IX-X;            ;    "
          "        ;Torrevieja.A\r\n"
          " es1705brhfs;  24/01/1705;    16:30:00;     28.2800;    -16.5160;         0.0;    VII-VIII;         6.1;    "
          "      13;Volcán Fasnia,Valle de Güímar.TF\r\n"
          "     1060340;  11/05/2011;    16:47:26;     37.7175;     -1.7114;         4.0;         VII;         5.1;    "
          "       5;NE LORCA.MU\r\n")


class ParseTest(unittest.TestCase):
    def test_rows_by_position(self):
        ev = S.parse(SAMPLE)
        self.assertEqual([e["id"] for e in ev], ["995", "es1705brhfs", "1060340"])
        self.assertEqual(ev[0], {"id": "995", "date": "1829-03-21", "time": "18:39:00", "lat": 38.0833, "lon": -0.6833,
                                 "depth": 0.0, "int": "IX-X", "int_n": 9.5, "mag": None, "mag_type": None,
                                 "place": "Torrevieja.A"})
        self.assertEqual((ev[1]["int_n"], ev[1]["mag"], ev[1]["mag_type"]), (7.5, 6.1, "13"))
        self.assertEqual((ev[2]["date"], ev[2]["mag"], ev[2]["place"]), ("2011-05-11", 5.1, "NE LORCA.MU"))

    def test_intensities(self):
        self.assertEqual([S.intensity(x) for x in ("VII", "VIII-IX", "X-XI", "XII")], [7, 8.5, 10.5, 12])
        for bad in ("7", "VII-IX", "IIX", "", "VII-VIII-IX"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                S.intensity(bad)

    def test_an_unknown_magnitude_type_fails(self):
        with self.assertRaisesRegex(ValueError, "magnitude type '14'"):
            S.parse(SAMPLE.replace("      13;Volc", "      14;Volc"))
        self.assertEqual(S.MAG_TYPES["13"], ("Mw", True))  # the Canaries' estimate, Rueda et al. (2020)

    def test_a_bad_date_fails(self):
        with self.assertRaises(ValueError):
            S.parse(SAMPLE.replace("21/03/1829", "1829-03-21"))


class ProcessTest(unittest.TestCase):
    def run_process(self, manifest):
        import tempfile
        from pathlib import Path
        raw = Path(tempfile.mkdtemp())
        (raw / S.FILE).write_text(SAMPLE, encoding="utf-8")
        with mock.patch.object(S.IgnTerremotos, "raw_dir", raw), mock.patch.object(S, "read_manifest", lambda _: manifest):
            return S.IgnTerremotos().process()

    def test_the_vintage_is_the_catalogue_as_the_ign_names_it(self):
        got = self.run_process({S.FILE: {"retrieved": "2026-12-03T10:00:00Z", "form": S.form({"intMin": "7"})}})
        self.assertEqual(got["vintage"], "IGN, Catálogo de terremotos, 3 de diciembre de 2026")
        self.assertEqual((got["retrieved"], got["query"], got["rows"]), ("2026-12-03", {"intMin": "7"}, 3))

    def test_a_missing_manifest_entry_says_so(self):
        with self.assertRaisesRegex(RuntimeError, "no entry for catalogo_int7.csv.*fetch ign_terremotos"):
            self.run_process({})


class FormTest(unittest.TestCase):
    def test_the_query_has_the_portlet_prefix(self):
        fields = S.form(S.query(date(2026, 12, 3)))
        prefix = "_IGNSISCatalogoTerremotos_WAR_IGNSISCatalogoTerremotosportlet_"
        self.assertTrue(all(k.startswith(prefix) for k in fields))
        self.assertEqual(fields[prefix + "endDate"], "03/12/2026")
        self.assertEqual((fields[prefix + "intMin"], fields[prefix + "tipoDescarga"]), ("7", "csv"))

    def test_the_post_is_multipart(self):
        body, ctype = fetch.multipart({"_p_a": "1", "_p_b": ""})
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        boundary = ctype.split("=", 1)[1]
        text = body.decode()
        self.assertIn(f'--{boundary}\r\nContent-Disposition: form-data; name="_p_a"\r\n\r\n1\r\n', text)
        self.assertIn('name="_p_b"\r\n\r\n\r\n', text)
        self.assertTrue(text.endswith(f"--{boundary}--\r\n"))

    def test_download_posts_the_form(self):
        seen = {}

        class Resp:
            headers = {"Content-Type": "text/csv"}
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def geturl(self): return "https://x/y"
            def read(self, n=-1):
                data, self._done = (b"" if getattr(self, "_done", False) else b"ok"), True
                return data

        def urlopen(req, timeout=None, context=None):
            seen.update(method=req.get_method(), ctype=req.get_header("Content-type"), body=req.data)
            return Resp()

        import tempfile
        from pathlib import Path
        tmp = Path(tempfile.mkdtemp()) / "f"
        with mock.patch("urllib.request.urlopen", urlopen):
            fetch._fetch_to("https://x/y", tmp, 10, None, False, form={"a": "1"})
        self.assertEqual(seen["method"], "POST")
        self.assertTrue(seen["ctype"].startswith("multipart/form-data"))
        self.assertIn(b'name="a"', seen["body"])


if __name__ == "__main__":
    unittest.main()
