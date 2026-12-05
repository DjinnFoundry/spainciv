"""Country configurations, per-country registries and the Spanish reference data."""

import contextlib
import io
import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock

import pipeline.__main__ as cli
from pipeline import countries
from pipeline.build import BUILDERS, builders_for, requires
from pipeline.core.lang import pick
from pipeline.core.paths import ROOT
from pipeline.sources import sources_for
from pipeline.sources.es.provinces import COMMUNITIES, PROVINCES, community_name, display_name
from pipeline.sources.etopo import Etopo
from pipeline.core.store import read_web


class RegistryTest(unittest.TestCase):
    def test_known_countries(self):
        self.assertEqual(set(countries.COUNTRIES), {"us", "es"})
        self.assertEqual(countries.active().id, "us")

    def test_using_restores(self):
        with countries.using("es") as c:
            self.assertEqual(countries.active().id, "es")
            self.assertEqual(c.product, "spainciv")
        self.assertEqual(countries.active().id, "us")

    def test_using_with_dirs(self):
        with countries.using(interim_dir=Path("/tmp/x")):
            self.assertEqual(countries.active().interim_dir, Path("/tmp/x"))
            self.assertEqual(countries.active().id, "us")
        self.assertNotEqual(countries.active().interim_dir, Path("/tmp/x"))

    def test_unknown_country(self):
        with self.assertRaises(SystemExit):
            countries.set_active("xx")

    def test_us_keeps_its_output_folders(self):
        us, es = countries.COUNTRIES["us"], countries.COUNTRIES["es"]
        self.assertEqual(us.web_data_dir.parts[-2:], ("web", "data"))
        self.assertEqual(es.web_data_dir.parts[-3:], ("sites", "es", "data"))
        self.assertNotEqual(us.interim_dir, es.interim_dir)

    def test_serves(self):
        class OnlyUs:
            COUNTRIES = ("us",)

        self.assertTrue(countries.serves(OnlyUs, "us"))
        self.assertFalse(countries.serves(OnlyUs, "es"))
        self.assertTrue(countries.serves(object(), "es"))

    def test_builders_per_country(self):
        self.assertEqual(list(BUILDERS), list(builders_for("us")))
        es = builders_for("es")
        self.assertEqual(list(es)[0], "world")
        # The catalog runs after every data builder; only a builder that reads sources.json (RUN_LAST too) comes after it.
        last = [n for n, m in es.items() if getattr(m, "RUN_LAST", False)]
        self.assertEqual(last[0], "catalog")
        self.assertEqual(list(es)[-len(last):], last)
        self.assertTrue(all("sources.json" in es[n].REQUIRES for n in last[1:]), last)
        self.assertNotIn("military", es)  # the US builder; Spain's military.json comes from its own
        self.assertIn("spain_military", es)
        self.assertNotIn("spain_military", BUILDERS)

    def test_requires_per_country(self):
        world = BUILDERS["world"]
        self.assertEqual(requires(world, "us"), ["census_boundaries", "natural_earth", "etopo", "nlcd"])
        self.assertIn("siane", requires(world, "es"))
        self.assertEqual(requires(BUILDERS["catalog"], "es"), [])

    def test_spain_md_has_one_source_row_per_registered_source(self):
        # docs/SPAIN.md's source table is where the licences are read from: every registered source, once.
        text = (ROOT / "docs" / "SPAIN.md").read_text(encoding="utf-8")
        table = text[text.index("## Sources\n"):]
        table = table[:table.index("\n## ", 1)]
        ids = re.findall(r"^\| `([a-z0-9_]+)` \|", table, re.M)
        self.assertEqual(sorted(i for i in set(ids) if ids.count(i) > 1), [], "a source with two rows")
        self.assertEqual(set(ids), {s.id for s in sources_for("es")})

    def test_sources_per_country(self):
        us = {s.id for s in sources_for("us")}
        es = {s.id for s in sources_for("es")}
        self.assertIn("acs_1yr", us)
        self.assertIn("siane", es)
        self.assertFalse(us & es, "a source id belongs to one country")

    def test_the_published_almanac_lists_every_source_with_its_current_texts(self):
        """sites/<c>/data/sources.json (build/catalog.py) has every source of the registry but the held ones (a licence
        still undecided, outside a local preview), in its order, with the title, description and uses the code gives
        now: a new source or a new text needs a rebuild of the catalog."""
        from pipeline.build import catalog
        from pipeline.core import lang
        from pipeline.core.store import read_web
        from pipeline.sources.es.momo import PREVIEW_ENV

        no_preview = {k: v for k, v in os.environ.items() if k != PREVIEW_ENV}
        for c in ("us", "es"):
            with countries.using(c), mock.patch.dict(os.environ, no_preview, clear=True):
                langs = countries.active().langs
                local = catalog.LOCAL.get(c, lambda e: e)
                published = read_web(countries.active().web_data_dir, "sources.json", langs)
                listed = [s for s in sources_for(c) if not s.held]
                self.assertEqual([e["id"] for e in published], [s.id for s in listed], c)
                for s, entry in zip(listed, published):
                    want = local({**s.info.to_dict(), "vintage": None, "files": []})
                    for key in ("title", "description", "used_for", "license"):
                        got, exp = (lang.split(x, langs)[0] if len(langs) > 1 else x for x in (entry[key], want[key]))
                        self.assertEqual(got, exp, f"{c} {s.id} {key}")

    def test_cli_selects_country(self):
        before = (cli.BUILDERS, cli.BY_ID, cli.SOURCES)
        try:
            cli.select_country("es")
            self.assertIn("siane", cli.BY_ID)
            self.assertNotIn("cities", cli.BUILDERS)
        finally:
            cli.select_country("us")
            cli.BUILDERS, cli.BY_ID, cli.SOURCES = before

    def test_web_block(self):
        es = countries.COUNTRIES["es"]
        block = es.web_block(es.map_projection(-700.0, 520.0, es.margin_km))
        self.assertEqual(block["levels"]["region"], {"one": {"es": "Provincia", "en": "Province"},
                                                     "many": {"es": "Provincias", "en": "Provinces"}})
        self.assertEqual(block["name"], {"es": "España", "en": "Spain"})  # split into world.json and world.en.json
        self.assertEqual(block["projection"]["kind"], "laea")
        self.assertEqual(block["projection"]["insets"][0]["name"], "Canarias")
        self.assertEqual(block["projection"]["margin"], es.margin_km)
        json.dumps(block, allow_nan=False)


class InsetOcclusionTest(unittest.TestCase):
    def test_sea_under_the_canary_box_is_occluded(self):
        proj = countries.COUNTRIES["es"].map_projection(0, 0, 0)
        box = proj.base.insets[0].box
        lon, lat = proj.base.base.inverse((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)  # real place under the box
        self.assertTrue(proj.occluded(lon, lat))
        self.assertFalse(proj.occluded(-15.43, 28.1))  # Las Palmas itself is drawn there
        self.assertFalse(proj.occluded(-3.7, 40.4))

    def test_us_never_occludes(self):
        proj = countries.COUNTRIES["us"].map_projection(0, 0, 0)
        self.assertFalse(proj.occluded(-100, 40))


class SpainReferenceTest(unittest.TestCase):
    def test_52_provinces(self):
        self.assertEqual(sorted(PROVINCES), [f"{i:02d}" for i in range(1, 53)])
        abbrs = [a for a, _ in PROVINCES.values()]
        self.assertEqual(len(set(abbrs)), 52)

    def test_display_name(self):
        self.assertEqual(display_name("Coruña, A"), "A Coruña")
        self.assertEqual(display_name("Balears, Illes"), "Illes Balears")
        self.assertEqual(display_name("Palmas, Las"), "Las Palmas")
        self.assertEqual(display_name("Rioja, La"), "La Rioja")
        self.assertEqual(display_name("Madrid"), "Madrid")
        self.assertEqual(display_name("Hospitalet de Llobregat, L'"), "L'Hospitalet de Llobregat")  # elided: no space

    def test_community_name_reads_in_order(self):
        got = {code: community_name(code) for code in COMMUNITIES}
        self.assertEqual(len(got), 19)
        self.assertEqual(got, {
            "01": "Andalucía", "02": "Aragón", "03": "Principado de Asturias", "04": "Illes Balears", "05": "Canarias",
            "06": "Cantabria", "07": "Castilla y León", "08": "Castilla - La Mancha", "09": "Cataluña",
            "10": "Comunitat Valenciana", "11": "Extremadura", "12": "Galicia", "13": "Comunidad de Madrid",
            "14": "Región de Murcia", "15": "Comunidad Foral de Navarra", "16": "País Vasco", "17": "La Rioja",
            "18": "Ceuta", "19": "Melilla"})
        self.assertFalse(any(", " in n for n in got.values()))

    def test_published_provinces_carry_their_community(self):
        """sites/es/data/states.json: each province's community, grouped exactly as provinces.COMMUNITIES."""
        states = json.loads((ROOT / "sites/es/data/states.json").read_text(encoding="utf-8"))
        groups = {}
        for s in states:
            c = s["community"]
            self.assertEqual(c["name"], community_name(c["code"]), s["fips"])
            groups.setdefault(c["code"], []).append(s["fips"])
        self.assertEqual(len(groups), 19)
        self.assertEqual({k: sorted(v) for k, v in groups.items()}, {k: sorted(ps) for k, (_, ps) in COMMUNITIES.items()})


class EtopoWindowsTest(unittest.TestCase):
    def test_us_file_and_url_unchanged(self):
        ((url, file),) = Etopo()._files()
        self.assertEqual(file, "etopo_lat22_56_lon-131_-60_stride5.csv")
        self.assertEqual(url, "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv?altitude%5B(22):5:(56)%5D%5B(-131):5:(-60)%5D")

    def test_spain_bands_tile_the_peninsula_without_shared_rows(self):
        es = {s.id: s for s in sources_for("es")}["etopo_es"]
        *bands, canarias = es.WINDOWS
        self.assertEqual(canarias, ((27.4, 29.6), (-18.4, -13.2)))
        self.assertEqual(bands[0][0][0], 32.5)
        self.assertEqual(bands[-1][0][1], 44.6)
        for (lat_a, _), (lat_b, _) in zip(bands, bands[1:]):
            self.assertAlmostEqual(lat_b[0] - lat_a[1], 1 / 60, places=3)  # next band starts one arc-minute row later
        self.assertTrue(all("stride1" in f for _, f in es._files()))


class NaturalEarthNamesTest(unittest.TestCase):
    """Natural Earth's `name` drops letters outside ASCII («Zncara») and gives the Tajo's Portuguese stretch and the Garona
    their Portuguese and French names; Spain's subclass writes them as Wikidata's Spanish labels, the US keeps the source's
    names (F202)."""

    LINE = {"type": "LineString", "coordinates": [[-3.0, 39.5], [-2.9, 39.6]]}
    FEATURES = {"countries": [], "lakes": [], "rivers": [
        {"properties": {"name": "Zncara", "scalerank": 8}, "geometry": LINE},
        {"properties": {"name": "Tejo", "scalerank": 3}, "geometry": LINE},
        {"properties": {"name": "Garonne", "scalerank": 3}, "geometry": LINE},
        {"properties": {"name": "Ebro", "scalerank": 2}, "geometry": LINE}]}

    def names(self, src):
        files = dict(zip(src.FILES, ("countries", "lakes", "rivers")))
        with mock.patch.object(src, "_features", lambda name: self.FEATURES[files[name]]):
            return [r["name"] for r in src.process()["rivers"]]

    def test_spain_writes_the_spanish_names_and_other_names_as_they_come(self):
        es = {s.id: s for s in sources_for("es")}["natural_earth_es"]
        self.assertEqual(self.names(es), ["Záncara", "Tajo", "Garona", "Ebro"])

    def test_the_us_base_class_is_untouched(self):
        us = {s.id: s for s in sources_for("us")}["natural_earth"]
        self.assertFalse(hasattr(type(us), "NAMES"))
        us.BBOX = (-4, 39, -2, 40)  # the fixture's window, on this instance only
        self.assertEqual(self.names(us), ["Zncara", "Tejo", "Garonne", "Ebro"])


if __name__ == "__main__":
    unittest.main()


class SpainBuilderTest(unittest.TestCase):
    def test_yields_keep_keys_and_gold_is_euros(self):
        from pipeline.build import spain
        from pipeline.build.yields import YIELDS

        ys = spain.yields_es()
        self.assertEqual([y["key"] for y in ys], [y["key"] for y in YIELDS])
        self.assertEqual({y["key"]: y["unit"] for y in ys}["gold"], "eur")
        self.assertTrue(all("ACS" not in y["description"] for y in ys))

    def test_yield_texts_never_send_a_visitor_to_the_us_map(self):
        # The Production tooltip ended «…los tres sectores del mapa de EE. UU.»: spainciv's visitors have no US map.
        from pipeline.build import spain

        for text in spain.YIELD_TEXT.values():
            for lang in ("es", "en"):
                self.assertNotRegex(pick(text, lang), r"EE\. UU\.|\bUS\b")

    def test_econ_never_invents(self):
        from pipeline.build import spain

        e = spain.econ(250_000, None, 2023)
        self.assertEqual(e["population"], 250_000)
        self.assertIsNone(e["gdp"])
        self.assertIsNone(e["gdp_year"], "no GDP, no GDP year")
        self.assertTrue(all(v is None for v in e["yields"].values()))
        p = spain.econ(6_900_000, 2.6e11, 2023)
        self.assertEqual(p["yields"]["gold"], 2.6e11)
        self.assertIsNone(p["yields"]["food"])

    def test_growth(self):
        from pipeline.build import spain

        self.assertAlmostEqual(spain.growth_of({"2021": 100, "2025": 110}, [2021, 2025]), 0.1)
        self.assertIsNone(spain.growth_of({"2025": 110}, [2021, 2025]))
        self.assertIsNone(spain.growth_of({"2021": 100, "2025": 110}, []))

    def test_spain_builder_serves_only_spain(self):
        self.assertIn("spain", builders_for("es"))
        self.assertNotIn("spain", BUILDERS)


class PngAndCorineTest(unittest.TestCase):
    def test_png_roundtrip_with_filters(self):
        import zlib

        from pipeline.core import png

        rows = [[(230, 0, 77), (255, 255, 168), (0, 166, 0)], [(255, 255, 255), (230, 0, 77), (1, 2, 3)]]
        self.assertEqual(png.decode(png.encode_rgb(rows)), (3, 2, rows))
        # Same image with an Up (2) filter on the second row and a Paeth (4) filter on the first.
        raw0 = bytes(v for px in rows[0] for v in px)
        raw1 = bytes(v for px in rows[1] for v in px)
        up = bytes((b - a) & 255 for a, b in zip(raw0, raw1))
        paeth = bytes((raw0[i] - (raw0[i - 3] if i >= 3 else 0)) & 255 for i in range(len(raw0)))  # Paeth = left on row 0
        data = png.encode_rgb(rows)
        start = data.index(b"IDAT") + 4
        length = int.from_bytes(data[start - 8:start - 4], "big")
        body = zlib.compress(b"\x04" + paeth + b"\x02" + up)
        import struct

        chunk = struct.pack(">I", len(body)) + b"IDAT" + body + struct.pack(">I", zlib.crc32(b"IDAT" + body))
        filtered = data[:start - 8] + chunk + data[start + length + 4:]
        self.assertEqual(png.decode(filtered)[2], rows)

    def test_corine_legend_is_exact_and_complete(self):
        from pipeline.sources.es import corine

        self.assertEqual(len(corine.CLC), 44)
        self.assertEqual(len(corine.BY_RGB), 44, "every class has its own colour")
        chars, unknown = corine.classify([[(230, 0, 77), (255, 255, 255), (12, 34, 56)]])
        self.assertEqual(chars, [corine.CHAR[111] + ".."])
        self.assertEqual(unknown, {(12, 34, 56): 1})

    def test_corine_tiles_cover_the_windows(self):
        from pipeline.sources.es import corine

        for window in corine.WINDOWS.values():
            boxes = [b for _, b in corine.tiles(window)]
            self.assertLessEqual(min(b[0] for b in boxes), window[0])
            self.assertGreaterEqual(max(b[2] for b in boxes), window[2])
            self.assertLessEqual(min(b[1] for b in boxes), window[1])
            self.assertGreaterEqual(max(b[3] for b in boxes), window[3])

    def test_multi_tile_lookup(self):
        from pipeline.build.world_inputs import raster_lookup

        raster = {"legend": {"a": 41, "b": 82, ".": 0}, "rasters": [
            {"x0": 0.5, "dx": 1, "y0": 1.5, "dy": -1, "cols": 2, "rows": ["ab", "ba"]},
            {"x0": 10.5, "dx": 1, "y0": 1.5, "dy": -1, "cols": 1, "rows": ["b", "."]},
        ]}
        at = raster_lookup(raster, lambda lon, lat: (lon, lat))
        self.assertEqual(at(0.6, 1.4), 41)
        self.assertEqual(at(1.6, 1.4), 82)
        self.assertEqual(at(10.5, 0.5), 0)
        self.assertIsNone(at(5, 5))


class ReliefThresholdsTest(unittest.TestCase):
    def test_us_rule_text_and_classes_unchanged(self):
        from pipeline.build import world

        self.assertEqual(world.RELIEF_TABLE[0]["rule"], "Elevation standard deviation inside the hex under 85 m.")
        self.assertEqual(world.RELIEF_TABLE[2]["rule"], "Elevation standard deviation ≥ 260 m, or mean elevation ≥ 2,300 m.")
        self.assertEqual(countries.COUNTRIES["us"].relief_std_m, (85.0, 260.0))
        self.assertEqual(world.classify_relief(500, 84.9), world.FLAT)
        self.assertEqual(world.classify_relief(500, 85), world.HILLS)
        self.assertEqual(world.classify_relief(500, 260), world.MOUNTAINS)

    def test_spain_uses_its_calibrated_thresholds(self):
        from pipeline.build import world

        hills, mountains = countries.COUNTRIES["es"].relief_std_m
        self.assertLess(hills, 85)
        self.assertEqual(world.classify_relief(700, hills, hills, mountains), world.HILLS)
        self.assertEqual(world.classify_relief(700, mountains, hills, mountains), world.MOUNTAINS)
        self.assertIn(f"{hills:g} m", world.relief_table(hills, mountains)[1]["rule"])


class IncomeLensTest(unittest.TestCase):
    def test_population_weighted_and_null_without_data(self):
        from pipeline.build.spain import income_lens

        adrh = {"data": {"year": 2024, "municipalities": {"28079": {"net_per_person": 20000}, "28065": {"net_per_person": 10000}}}}
        geoids = ["28079", "28065", "44001"]
        weights = [[(0, 300.0), (1, 100.0)], [(2, 50.0)], []]
        lens = income_lens(adrh, geoids, weights)
        self.assertEqual(lens["values"], [17500, None, None])
        self.assertEqual((lens["id"], lens["format"], lens["source"]), ("income", "eur", "ine_adrh"))
        self.assertIn("2024", lens["description"]["es"])
        self.assertIn("2024", lens["description"]["en"])

    def test_adrh_keeps_municipal_rows_only(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from pipeline.sources.es.ine import IneAdrh

        csv_text = (
            "﻿Municipios;Distritos;Secciones;Indicadores de renta media;Periodo;Total\n"
            + "".join(f"{c:05d} M{c};;;Renta neta media por persona;2024;1{c % 10}.000\n" for c in range(1, 7002))
            + "01001 Alegría-Dulantzi;0100101 Alegría-Dulantzi distrito 01;;Renta neta media por persona;2024;99.999\n"
            + "00001 M1;;;Renta neta media por hogar;2024;45.419\n"
        )
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "30824.csv").write_text(csv_text, encoding="utf-8")
            src = IneAdrh()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                out = src.process()
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["municipalities"]["01001"]["net_per_person"], 11000.0)  # the district row is ignored
        self.assertEqual(out["municipalities"]["00001"]["net_per_household"], 45419.0)


class SpainJobsTest(unittest.TestCase):
    def test_sections_map_to_industries_and_yields(self):
        from pipeline.build import spain

        sections = {s: 10 for s in "ABCDEFGHIJKLMNOPQRSTU"} | {"total": 210}
        jobs = spain.jobs_of(sections)
        self.assertEqual(jobs["utilities"], 20)  # D + E
        self.assertEqual(jobs["other"], 30)  # S + T + U
        self.assertEqual(sum(jobs.values()), 210)
        e = spain.econ(1000, 5e9, 2024, sections, 7)
        self.assertEqual(e["employed"], 210)
        self.assertEqual(e["yields"], {"food": 10, "production": 30, "gold": 5e9, "science": 7, "culture": 10})
        self.assertIsNone(spain.econ(1000, 5e9, 2024, sections)["yields"]["science"], "Science is R&D, never the census")
        self.assertIsNone(spain.jobs_of(None))
        partial = spain.econ(1000, None, None, {s: 10 for s in "ABDEFGHIJKLMNOPQRSTU"})  # no section C
        self.assertIsNone(partial["jobs"]["manufacturing"])
        self.assertIsNone(partial["yields"]["production"], "a sum with an unknown part is unknown")
        self.assertEqual(partial["yields"]["food"], 10)

    def test_every_industry_has_a_label_and_a_known_key(self):
        from pipeline.build import spain
        from pipeline.build.yields import INDUSTRY_LINES

        self.assertEqual(set(spain.INDUSTRIES), {k for k, _ in spain.CNAE.values()})
        self.assertTrue(set(spain.INDUSTRIES) <= set(INDUSTRY_LINES))



class CensoOcupadosTest(unittest.TestCase):
    def test_regions_and_municipalities(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from pipeline.sources.es.ine import IneCensoOcupados
        from pipeline.sources.es.provinces import PROVINCES

        head = "\ufeffTotal Nacional;Comunidades y Ciudades Autónomas;Provincias;Actividad económica;Edad;Sexo;Periodo;Total\n"
        regions = head + "Total Nacional;;;Total CNAE;16 y más años;Total;2024;20.373.148\n"
        regions += "Total Nacional;;;A Agricultura, ganadería, silvicultura y pesca;16 y más años;Total;2024;829.713\n"
        regions += "Total Nacional;10 Comunitat Valenciana;;C Industria manufacturera;16 y más años;Total;2024;1\n"  # a community
        regions += "Total Nacional;;;A Agricultura, ganadería, silvicultura y pesca;De 16 a 19 años;Total;2024;5\n"  # an age band
        for code in PROVINCES:
            regions += f"Total Nacional;10 X;{code} P;C Industria manufacturera;16 y más años;Total;2024;1.000\n"
            regions += f"Total Nacional;10 X;{code} P;No consta;16 y más años;Total;2024;7\n"
        munis = "\ufeffMunicipios de 500 habitantes o más;Sexo;Actividad económica;Periodo;Total\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Total;C Industria manufacturera;2024;10.302\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Mujeres;C Industria manufacturera;2024;3.000\n"
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "69962.csv").write_text(regions, encoding="utf-8")
            (Path(d) / "69992.csv").write_text(munis, encoding="utf-8")
            src = IneCensoOcupados()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                out = src.process()
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["nation"], {"total": 20373148, "A": 829713})
        self.assertEqual(out["provinces"]["12"], {"C": 1000})  # "No consta" only counts in the totals INE gives
        self.assertEqual(out["municipalities"], {"12040": {"C": 10302}})


class CensoOcupacionesTest(unittest.TestCase):
    """Employed residents by CNO-11 major group: one-digit municipal labels, two-digit provincial ones folded."""

    def process(self, cls, files):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            src = cls()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                return src.process()

    def fixture(self, provinces):
        head = "\ufeffTotal Nacional;Comunidades y Ciudades Autónomas;Provincias;Ocupación;Sexo;Periodo;Total\n"
        regions = head + "Total Nacional;;;Total;Total;2024;130\n"
        regions += "Total Nacional;;;21 Profesionales de la salud;Total;2024;40\n"
        regions += "Total Nacional;;;22 Profesionales de la enseñanza infantil, primaria, secundaria y postsecundaria;Total;2024;60\n"
        regions += "Total Nacional;;;No consta;Total;2024;30\n"
        regions += "Total Nacional;;;21 Profesionales de la salud;Mujeres;2024;25\n"  # one sex
        regions += "Total Nacional;10 Comunitat Valenciana;;21 Profesionales de la salud;Total;2024;9\n"  # a community
        for code in provinces:
            regions += f"Total Nacional;10 X;{code} P;Total;Total;2024;5\n"
            regions += f"Total Nacional;10 X;{code} P;61 Trabajadores cualificados en actividades agrícolas;Total;2024;3\n"
            regions += f"Total Nacional;10 X;{code} P;64 Trabajadores cualificados en actividades forestales, pesqueras y cinegéticas;Total;2024;2\n"
        munis = "\ufeffMunicipios de 500 habitantes o más;Sexo;Ocupación;Periodo;Total\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Total;Total;2024;100\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Total;2 Técnicos y profesionales científicos e intelectuales;2024;70\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Total;No consta;2024;30\n"
        munis += "12040 Castelló de la Plana/Castellón de la Plana;Mujeres;2 Técnicos y profesionales científicos e intelectuales;2024;50\n"
        return {"69959.csv": regions, "69991.csv": munis}

    def test_groups_fold_to_one_digit_and_no_consta_is_kept(self):
        from pipeline.sources.es.ine import IneCensoOcupaciones

        out = self.process(IneCensoOcupaciones, self.fixture(PROVINCES))
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["nation"], {"total": 130, "2": 100, "nc": 30})  # 21 + 22 fold into 2; sex rows ignored
        self.assertEqual(out["provinces"]["12"], {"total": 5, "6": 5})  # 61 + 64
        self.assertEqual(out["municipalities"], {"12040": {"total": 100, "2": 70, "nc": 30}})
        # Titles come from the one-digit labels only, never from a two-digit subgroup.
        self.assertEqual(out["titles"], {"2": "Técnicos y profesionales científicos e intelectuales"})

    def test_a_missing_province_raises(self):
        from pipeline.sources.es.ine import IneCensoOcupaciones

        with self.assertRaisesRegex(RuntimeError, "provinces"):
            self.process(IneCensoOcupaciones, self.fixture([p for p in PROVINCES if p != "44"]))

    def test_groups_that_do_not_add_up_to_the_total_raise(self):
        # A one-digit row beside its two-digit subgroups (or a row read twice) counts those people twice: 2 would be 170
        # with a total of 130.
        from pipeline.sources.es.ine import IneCensoOcupaciones

        files = self.fixture(PROVINCES)
        files["69959.csv"] += "Total Nacional;;;2 Técnicos y profesionales científicos e intelectuales;Total;2024;70\n"
        with self.assertRaisesRegex(RuntimeError, r"add up to the total in \['nation'\]"):
            self.process(IneCensoOcupaciones, files)
        files = self.fixture(PROVINCES)
        files["69991.csv"] += "12040 Castelló de la Plana/Castellón de la Plana;Total;No consta;2024;30\n"
        with self.assertRaisesRegex(RuntimeError, r"\['12040'\]"):
            self.process(IneCensoOcupaciones, files)

    def test_divisions_still_read_one_value_per_code(self):
        # The adding up of IneCensoOcupaciones leaves the unique section and division codes as they were.
        from pipeline.sources.es.ine import IneCensoDivisiones

        regions = "\ufeffTotal Nacional;Comunidades y Ciudades Autónomas;Provincias;Actividad económica;Edad;Sexo;Periodo;Total\n"
        regions += "Total Nacional;;;Total CNAE;16 y más años;Total;2024;100\n"
        regions += "Total Nacional;;;01 Agricultura, ganadería, caza y servicios relacionados con las mismas;16 y más años;Total;2024;40\n"
        regions += "Total Nacional;;;62 Programación, consultoría y otras actividades relacionadas con la informática;16 y más años;Total;2024;60\n"
        munis = "\ufeffMunicipios;Sexo;Actividad económica;Periodo;Total\n"
        munis += "28079 Madrid;Total;62 Programación, consultoría y otras actividades relacionadas con la informática;2024;9\n"
        out = self.process(IneCensoDivisiones, {"69960.csv": regions, "69980.csv": munis})
        self.assertEqual(out["nation"], {"total": 100, "01": 40, "62": 60})
        self.assertEqual(out["municipalities"], {"28079": {"62": 9}})
        self.assertEqual(sorted(out["titles"]), ["01", "62"])


class SpainScienceTest(unittest.TestCase):
    """Science = INE R&D personnel by community, shared below it by the census Science workers (J + M)."""

    def test_every_province_in_one_community(self):
        from pipeline.sources.es.ine import UNIPROVINCIAL
        from pipeline.sources.es.provinces import COMMUNITIES, COMMUNITY_OF

        provs = [p for _, ps in COMMUNITIES.values() for p in ps]
        self.assertEqual(sorted(provs), sorted(PROVINCES), "each province exactly once")
        self.assertEqual(len(COMMUNITIES), 19)
        self.assertEqual(COMMUNITY_OF["03"], "10")  # Alicante, Comunitat Valenciana
        self.assertEqual(UNIPROVINCIAL, {"03": "33", "04": "07", "06": "39", "13": "28", "14": "30", "15": "31",
                                         "17": "26", "18": "51", "19": "52"})

    def _process(self, communities_csv: str, series_csv: str) -> dict:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from pipeline.sources.es.ine import IneImasd

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "82978.csv").write_text(communities_csv, encoding="utf-8")
            (Path(d) / "82944.csv").write_text(series_csv, encoding="utf-8")
            src = IneImasd()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                return src.process()

    def _communities_csv(self) -> str:
        from pipeline.sources.es.provinces import COMMUNITIES

        out = "\ufeffComunidades autónomas;Tipo de indicador;Total\n"
        out += "Total Nacional;Gasto en I+D interna (miles de euros);25.321.275\nTotal Nacional;Personal en EJC: Total;310.336,2\n"
        out += "Total Nacional;Personal en EJC: Mujeres;129.278,2\n"
        for code, (name, _) in COMMUNITIES.items():
            v = ".." if code in ("18", "19") else "1.000,5"
            out += f"{code} {name};Personal en EJC: Total;{v}\n{code} {name};Gasto en I+D interna (miles de euros);{v}\n"
        return out

    def test_source_reads_communities_and_dates_them_by_the_series(self):
        series = "\ufeffSectores/unidad;Periodo;Total\nTotal (EJC);2025;310.336,2\nTotal (EJC);2024;295.289,7\n"
        series += "Empresas: Total (EJC);2024;310.336,2\n"  # another line with the same number is not the total
        out = self._process(self._communities_csv(), series)
        self.assertEqual(out["year"], 2025)
        self.assertEqual(out["nation"], {"spending_eur": 25_321_275_000, "personnel_fte": 310336.2})
        self.assertEqual(out["communities"]["13"], {"personnel_fte": 1000.5, "spending_eur": 1_000_500})
        self.assertEqual(out["communities"]["18"], {"personnel_fte": None, "spending_eur": None}, "secret stays null")
        self.assertIn("2025", out["vintage"])

    def test_source_fails_when_the_year_is_unclear(self):
        with self.assertRaises(RuntimeError):
            self._process(self._communities_csv(), "Sectores/unidad;Periodo;Total\nTotal (EJC);2024;295.289,7\n")
        with self.assertRaises(RuntimeError):  # a community missing
            self._process(self._communities_csv().replace("01 Andalucía", "99 Atlántida"),
                          "Sectores/unidad;Periodo;Total\nTotal (EJC);2025;310.336,2\n")

    def test_community_rd_is_shared_by_science_workers(self):
        from pipeline.build import spain

        rd = {"communities": {"10": {"personnel_fte": 3000.0}, "13": {"personnel_fte": 500.0}, "18": {"personnel_fte": None}}}
        provinces = {"03": {"J": 100, "M": 100}, "12": {"J": 50, "M": 50}, "46": {"J": 300, "M": 400}, "28": {"J": 1000, "M": 1500},
                     "51": {"J": 10, "M": 10}}
        rates = spain.rd_rates(rd, provinces)
        self.assertAlmostEqual(rates["10"], 3000 / 1000)  # Comunitat Valenciana: 1000 Science workers
        self.assertAlmostEqual(rates["13"], 500 / 2500)
        self.assertIsNone(rates["18"], "Ceuta: no R&D figure")
        self.assertIsNone(rates["01"], "no R&D row and no census rows")
        shares = [spain.rd_science({p: provinces[p]}, rates) for p in ("03", "12", "46")]
        self.assertEqual(shares, [600, 300, 2100])
        self.assertEqual(sum(shares), 3000, "provinces add up to their community")
        # an area straddling two communities takes each member at its own rate; unpublished members are left out
        self.assertEqual(spain.rd_science({"46250": {"J": 10, "M": 0}, "28079": {"J": 50, "M": 50}, "28001": None}, rates), 50)
        self.assertIsNone(spain.rd_science({"51001": {"J": 1, "M": 1}}, rates))
        self.assertIsNone(spain.rd_science({"46250": {"J": 10}}, rates), "Science workers unknown (no M)")
        self.assertIsNone(spain.rd_science({"46250": None}, rates))

    def test_science_yield_is_rd_with_its_own_source(self):
        from pipeline.build import spain

        ys = {y["key"]: y for y in spain.yields_es(2024, {"vintage": "INE Estadística sobre actividades de I+D, 2025",
                                                           "data": {"year": 2025}})}
        self.assertEqual(ys["science"]["industries"], [], "no census breakdown under an R&D total")
        self.assertEqual(ys["science"]["vintage"]["es"], "INE Estadística sobre actividades de I+D, 2025")
        self.assertIn("I+D del INE, 2025", ys["science"]["description"]["es"])
        self.assertIn("Censo anual de población (2024)", ys["science"]["description"]["es"])
        self.assertIn("INE R&D statistic, 2025", ys["science"]["description"]["en"])
        self.assertNotIn("vintage", ys["food"])
        self.assertEqual(ys["production"]["industries"], ["manufacturing", "construction", "mining"])

class SpainLivingTest(unittest.TestCase):
    """Unemployment, household income and rent of areas, provinces and Spain (spain.living)."""

    def test_unemployment_is_the_areas_own_rate(self):
        from pipeline.build import spain

        rows = [{"employed": 90, "unemployed": 10}, {"employed": 270, "unemployed": 30}, None]  # None: not published
        self.assertEqual(spain.unemployment_rate(rows), 0.1)
        self.assertEqual(spain.unemployment_rate([{"employed": 900, "unemployed": 100}, {"employed": 50, "unemployed": 50}]), 0.1364)
        self.assertIsNone(spain.unemployment_rate([None]))

    def test_household_income_weights_by_households(self):
        from pipeline.build import spain

        # 1,000 people at 20,000 €/person in 400 households (50,000 €) + 1,000 at 10,000 in 500 households (20,000):
        # 30 M € over 900 households, not the plain mean of 50,000 and 20,000.
        rows = [(1000, 20000.0, 50000.0), (1000, 10000.0, 20000.0), (500, None, 30000.0), (None, 9000.0, 20000.0)]
        self.assertEqual(spain.household_income(rows), 33333)
        self.assertIsNone(spain.household_income([(100, None, None)]))

    def test_rent_weights_medians_by_leases(self):
        from pipeline.build import spain

        self.assertEqual(spain.monthly_rent([[[300, 800.0], [100, 1200.0]], None, [[100, 400.0]]]), 800)
        self.assertIsNone(spain.monthly_rent([None, []]))

    def test_living_fields_follow_the_us_contract(self):
        from pipeline.build import spain

        e = spain.econ(1000, None, None, None, living_fields=spain.living([{"employed": 95, "unemployed": 5}], [(10, 1.0, 2.0)],
                                                            [[[1, 100.0]]]))
        self.assertEqual(list(spain.ECON_NULL), [k for k in e if k in spain.ECON_NULL], "same keys, same order")
        self.assertEqual((e["unemployment"], e["median_income"], e["median_rent"]), (0.05, 2, 100))
        self.assertEqual(e["rent_burden"], 600.0, "rent × 12 ÷ income, as in yields.economy")
        self.assertIsNone(e["home_value"], "no official value per dwelling by municipality")
        self.assertIsNone(spain.living([None], [], [None])["rent_burden"])

    def test_censo_actividad_levels(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        from pipeline.sources.es.ine import IneCensoActividad

        head = "\ufeffTotal Nacional;Provincias;Municipios;Secciones;Sexo;Relación con la actividad;Periodo;Total\n"
        rows = ["Total Nacional;;;;Total;Ocupado/a;2024;20.373.148", "Total Nacional;;;;Total;Parado/a;2024;2.648.306",
                "Total Nacional;;;;Total;Estudiante;2024;2.544.369", "Total Nacional;;;;Total;Parado/a;2023;1",
                "Total Nacional;28 Madrid;28079 Madrid;;Total;Ocupado/a;2024;1.564.226",
                "Total Nacional;28 Madrid;28079 Madrid;;Total;Parado/a;2024;133.509",
                "Total Nacional;28 Madrid;28079 Madrid;;Mujeres;Parado/a;2024;70.000",
                "Total Nacional;28 Madrid;28079 Madrid;2807901001 Madrid sección 01001;Total;Parado/a;2024;99"]
        rows += [f"Total Nacional;{code} P;;;Total;Ocupado/a;2024;1.000" for code in PROVINCES]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "66594.csv").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
            src = IneCensoActividad()
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                out = src.process()
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["nation"], {"employed": 20373148, "unemployed": 2648306})
        self.assertEqual(out["municipalities"], {"28079": {"employed": 1564226, "unemployed": 133509}})
        self.assertEqual(out["provinces"]["28"], {"employed": 1000})

    def test_serpavi_rents(self):
        from pipeline.sources.es import serpavi

        header = ["CPRO", "NPRO", "CUMUN", "NMUN", "BI_ALVHEPCO_TVC_23", "BI_ALVHEPCO_TVU_23", "ALQTBID12_M_VC_23",
                  "ALQTBID12_M_VU_23", "BI_ALVHEPCO_TVC_24", "BI_ALVHEPCO_TVU_24", "ALQTBID12_M_VC_24", "ALQTBID12_M_VU_24"]
        rows = [header, ["28", "Madrid", "28079", "Madrid", "1", "1", "1", "1", "300447", "3248", "868.75", "1272.8083"],
                ["26", "Rioja, La", "26001", "Ábalos", None, None, None, None, "4"],  # too few leases: no median
                ["01", "Araba/Álava", "01001", "Alegría-Dulantzi", None, None, None, None, "95", None, "551.51"]]
        self.assertEqual(serpavi.latest_year(header), "24")
        self.assertEqual(serpavi.rents(rows, "CUMUN", "24"),
                         {"28079": [[300447, 868.75], [3248, 1272.81]], "01001": [[95, 551.51]]})
        with self.assertRaises(RuntimeError):
            serpavi.latest_year(["CPRO"])


class SpainPeopleTest(unittest.TestCase):
    """Mean age, born abroad, higher education, homeowners and poverty: sources and lenses (spain_people.py)."""

    @staticmethod
    def _process(src, files: dict[str, str]):
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                return src.process()

    def test_latest_complete_year(self):
        from pipeline.sources.es.ine_people import latest_complete

        self.assertEqual(latest_complete({"2023": {"a": 1, "b": 1}, "2024": {"a": 1, "b": 1}, "2025": {"a": 1}}), "2024")

    def test_adrh_indicators(self):
        from pipeline.sources.es.ine_people import IneAdrhIndicadores

        ages = ("﻿Municipios;Distritos;Secciones;Indicadores demográficos;Periodo;Total\n"
                "28079 Madrid;;;Edad media de la población;2024;44,5\n"
                "28079 Madrid;;;Edad media de la población;2023;44,2\n"
                "28079 Madrid;2807901 Madrid distrito 01;;Edad media de la población;2024;40\n"
                "28079 Madrid;;;Porcentaje de población menor de 18 años;2024;15,1\n"
                "42173 Soria;;;Edad media de la población;2024;46\n")
        below = "Población con ingresos por unidad de consumo por debajo {}% de la mediana"
        poverty = ("﻿Municipios;Distritos;Secciones;Sexo;Distribución de la renta por unidad de consumo;Periodo;Total\n"
                   f"28079 Madrid;;;Total;{below.format(60)};2024;18,2\n"
                   f"28079 Madrid;;;Mujeres;{below.format(60)};2024;19\n"
                   f"28079 Madrid;;;Total;{below.format(40)};2024;8\n"
                   f"42173 Soria;;;Total;{below.format(60)};2024;\"\"\n")
        out = self._process(IneAdrhIndicadores(), {"30832.csv": ages, "30829.csv": poverty})
        self.assertEqual(out["years"], {"mean_age": 2024, "poverty": 2024})
        self.assertEqual(out["mean_age"], {"28079": 44.5, "42173": 46.0})  # the district row is ignored
        self.assertEqual(out["poverty"], {"28079": 0.182})  # both sexes, as a fraction; Soria is confidential

    def test_census_by_section_levels(self):
        from pipeline.sources.es.ine_people import IneCensoNacimiento

        head = "﻿Total Nacional;Provincias;Municipios;Secciones;Sexo;Lugar de nacimiento;Periodo;Total\n"
        rows = ["Total Nacional;;;;Total;Total;2026;49.618.622", "Total Nacional;;;;Total;Extranjero;2026;10.084.277",
                "Total Nacional;;;;Total;España;2026;39.534.345", "Total Nacional;;;;Total;Total;2025;1",
                "Total Nacional;28 Madrid;28079 Madrid;;Total;Total;2026;3.500.000",
                "Total Nacional;28 Madrid;28079 Madrid;;Total;Extranjero;2026;900.000",
                "Total Nacional;28 Madrid;28079 Madrid;;Mujeres;Extranjero;2026;480.000",
                "Total Nacional;28 Madrid;28079 Madrid;2807901001 Madrid sección 01001;Total;Extranjero;2026;99"]
        rows += [f"Total Nacional;{code} P;;;Total;Total;2026;1.000" for code in PROVINCES]
        out = self._process(IneCensoNacimiento(), {"65031.csv": head + "\n".join(rows) + "\n"})
        self.assertEqual(out["year"], 2026)
        self.assertEqual(out["nation"], {"total": 49618622, "abroad": 10084277})
        self.assertEqual(out["municipalities"], {"28079": {"total": 3500000, "abroad": 900000}})
        self.assertEqual(out["provinces"]["28"], {"total": 1000})
        with self.assertRaises(RuntimeError):  # a province missing
            self._process(IneCensoNacimiento(), {"65031.csv": head + "\n".join(rows[:-1]) + "\n"})

    def test_census_2021_tenure_sums_sections(self):
        from pipeline.sources.es.ine_people import IneCenso2021Indicadores

        head = "ccaa,cpro,cmun,dist,secc,t1_1,t19_1,t20_1,t20_2,t20_3\n"
        rows = ["13,28,079,01,001,1000,400,300,80,20", "13,28,079,01,002,900,300,200,90,10",
                "13,28,079,01,003,10,,,,",  # a confidential section
                "08,42,900,01,001,20,,,,"]  # a municipality with no section published
        rows += [f"01,04,{k:03d},01,001,10,4,3,1,0" for k in range(1, 5001)]
        out = self._process(IneCenso2021Indicadores(), {"C2021_Indicadores.csv": head + "\n".join(rows) + "\n"})
        self.assertEqual(out["year"], 2021)
        self.assertEqual(out["municipalities"]["28079"], {"owned": 500, "rented": 170, "other": 30})
        self.assertNotIn("42900", out["municipalities"])
        with self.assertRaises(RuntimeError):  # too few municipalities: not the national file
            self._process(IneCenso2021Indicadores(), {"C2021_Indicadores.csv": head + "\n".join(rows[:4]) + "\n"})

    def test_shares(self):
        from pipeline.build.spain_people import share, tenure_share

        self.assertEqual(share({"total": 200, "abroad": 50}, "abroad"), 0.25)
        self.assertIsNone(share({"total": 0, "abroad": 0}, "abroad"))
        self.assertIsNone(share({"total": 10}, "abroad"))
        self.assertIsNone(share(None, "abroad"))
        self.assertEqual(tenure_share({"owned": 70, "rented": 20, "other": 10}), 0.7)
        self.assertIsNone(tenure_share(None))

    def test_lenses_keep_the_us_look_and_weight_by_population(self):
        from unittest import mock

        from pipeline.build import spain_people
        from pipeline.build.lenses import COUNTY_LENSES

        interims = {
            "ine_adrh_indicadores": {"years": {"mean_age": 2024, "poverty": 2024}, "mean_age": {"28079": 44.0, "42173": 48.0},
                                     "poverty": {"28079": 0.2}},
            "ine_censo_nacimiento": {"year": 2026, "nation": {"total": 1000, "abroad": 203},
                                     "municipalities": {"28079": {"total": 100, "abroad": 30},
                                                        "42173": {"total": 100, "abroad": 10}}},
            "ine_censo_formacion": {"year": 2024, "nation": {"total": 1000, "higher": 336},
                                    "municipalities": {"28079": {"total": 100, "higher": 50}}},
            "ine_censo2021_indicadores": {"year": 2021, "municipalities": {"28079": {"owned": 7, "rented": 2, "other": 1}}},
            "mivau_valor_tasado": {"year": 2026, "quarter": 2, "spain": 2355.0, "provinces": {"28": 4000.0, "42": 1200.0}},
        }
        payload = lambda name: {"data": interims[name]}
        geoids = ["28079", "42173", "44001"]
        weights = [[(0, 300.0), (1, 100.0)], [(1, 50.0)], [(2, 10.0)], []]
        with mock.patch.object(spain_people, "load_interim_payload", payload):
            lenses = {l["id"]: l for l in spain_people.people_lenses(geoids, weights)}
        self.assertEqual(list(lenses), ["poverty", "age", "foreign_born", "bachelors", "homeownership", "home"])
        for lid, lens in lenses.items():
            us = COUNTY_LENSES[lid][1]
            shared = [k for k in spain_people.SHARED if not (lid == "home" and k == "format")]  # euros, not dollars
            self.assertEqual({k: lens[k] for k in shared}, {k: us[k] for k in shared})
        self.assertEqual(lenses["home"]["format"], "eur")
        # Spain's figure (DECISIONS E204): the source's own where it has one, else the mean per resident of the
        # municipalities with a figure (Madrid's 300 residents at 44; Soria's 100 + 50 at 48).
        nat = {lid: (lens.get("national"), lens.get("national_basis")) for lid, lens in lenses.items()}
        self.assertEqual(nat["foreign_born"], (0.203, "source"))
        self.assertEqual(nat["bachelors"], (0.336, "source"))
        self.assertEqual(nat["home"], (2355.0, "source"))
        self.assertEqual(nat["age"], (round((44.0 * 300 + 48.0 * 150) / 450, 1), "residents"))
        self.assertEqual(lenses["home"]["values"], [3300.0, 1200.0, None, None])  # every municipality, its province's
        self.assertEqual(lenses["age"]["values"], [45.0, 48.0, None, None])
        self.assertEqual(lenses["foreign_born"]["values"], [0.25, 0.1, None, None])
        self.assertEqual(lenses["poverty"]["values"], [0.2, None, None, None])  # Soria has no figure: not a zero
        self.assertEqual(lenses["homeownership"]["values"], [0.7, None, None, None])
        self.assertIn("2021", lenses["homeownership"]["description"]["es"])
        self.assertIn("15 años", lenses["bachelors"]["unit"]["es"])
        self.assertIn("aged 15+", lenses["bachelors"]["unit"]["en"])


class SpainDistrictsTest(unittest.TestCase):
    def test_catalog_follows_the_us_order_without_encampment(self):
        from pipeline.build import districts, spain_districts

        ids = [d["id"] for d in spain_districts.CATALOG]
        self.assertNotIn("encampment", ids)
        self.assertEqual(ids, [i for i in districts.IDS if i in ids])
        for d in spain_districts.CATALOG:
            self.assertTrue(all(len(c) == 2 and c.isdigit() for c in d["naics"]), d["id"])
            self.assertTrue(set(d["sub"]) <= set(d["naics"]), d["id"])

    def test_ceramics_city(self):
        from pipeline.build import spain_districts as SD
        from pipeline.build.districts import badge_district, evaluate

        nation = {"total": 1_000_000, "23": 5_000, "10": 50_000, "47": 100_000}
        city = {"total": 100_000, "23": 4_000, "10": 5_000, "47": 10_000}  # ceramics at 8× the national share
        m = SD.CensusMetrics({"municipalities": {"12040": city}, "nation": nation})
        dists = evaluate(m, ["12040"], city["total"], False, SD.CATALOG)
        self.assertEqual([d["id"] for d in dists], ["industrial_zone"])
        self.assertEqual(dists[0]["sub"], "23")
        self.assertIsNone(dists[0]["avg_pay"], "the census has no wages")
        badge = SD.badge(badge_district(dists), False)
        self.assertEqual((badge["label"], badge["basis"]), ({"es": "Ciudad de la cerámica", "en": "Ceramics town"}, "census"))
        self.assertEqual(badge["text"], {"es": "Cerámica, vidrio y cemento: 8,0 veces la cuota nacional de empleo",
                                         "en": "Ceramics, glass and cement: 8.0× the national share of jobs"})
        self.assertEqual(SD.badge(badge_district(dists), False, SD.BADGE_LABELS["26089"])["label"]["en"], "Red wine town")
        self.assertIsNone(m.industry(["23"], SD.ALL, ["99999"])["emp"], "a city without census divisions has no data")


class GeometryHelpersTest(unittest.TestCase):
    def test_ring_centroid_and_area(self):
        from pipeline.core.geo import ring_area, ring_centroid

        square = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]
        self.assertEqual(ring_area(square), 4.0)
        self.assertEqual(ring_area(list(reversed(square))), -4.0)
        self.assertEqual(ring_centroid(square), (1.0, 1.0))
        self.assertEqual(ring_centroid([(1.0, 1.0), (1.0, 1.0), (1.0, 1.0)]), (1.0, 1.0))

    def test_gpkg_wkb(self):
        import sqlite3
        import struct
        import tempfile
        from pathlib import Path

        from pipeline.core.gpkg import features, wkb_geometry

        poly = struct.pack("<BII", 1, 6, 1) + struct.pack("<BII", 1, 3, 1) + struct.pack("<I", 4) + struct.pack(
            "<8d", 0, 0, 1, 0, 1, 1, 0, 0)  # MULTIPOLYGON with one ring, little-endian
        header = b"GP" + bytes([0, 0b00000011]) + struct.pack("<i", 4258) + struct.pack("<4d", 0, 1, 0, 1)  # xy envelope
        self.assertEqual(wkb_geometry(header + poly), ("polygon", [[(0, 0), (1, 0), (1, 1), (0, 0)]]))
        point = struct.pack(">BI", 0, 1) + struct.pack(">2d", -3.7, 40.4)  # big-endian POINT
        self.assertEqual(wkb_geometry(b"GP" + bytes([0, 0]) + struct.pack("<i", 4258) + point), ("point", [(-3.7, 40.4)]))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.gpkg"
            con = sqlite3.connect(path)
            con.executescript("create table gpkg_contents (table_name, data_type, srs_id);"
                              "create table gpkg_geometry_columns (table_name, column_name, geometry_type_name);"
                              "insert into gpkg_contents values ('m', 'features', 4258);"
                              "insert into gpkg_geometry_columns values ('m', 'geom', 'MULTIPOLYGON');"
                              "create table m (fid integer primary key, geom blob, id_ine text);")
            con.execute("insert into m values (1, ?, '12040')", (header + poly,))
            con.commit()
            con.close()
            (props, kind, rings), = list(features(path))
        self.assertEqual((props["id_ine"], kind, len(rings)), ("12040", "polygon", 1))



class UrbanAreasTest(unittest.TestCase):
    def setUp(self):
        self.muni = {
            "08019": {"name": "Barcelona", "pop": {"2024": 1_700_000}},
            "08094": {"name": "Granada, La", "pop": {"2024": 2_300}},
            "18087": {"name": "Granada", "pop": {"2024": 230_000}},
            "08023": {"name": "Bigues i Riells del Fai", "pop": {"2024": 9_000}},
            "35016": {"name": "Palmas de Gran Canaria, Las", "pop": {"2024": 380_000}},
        }
        self.centre = {"08019": (2.17, 41.38), "08094": (1.72, 41.37), "18087": (-3.60, 37.18), "08023": (2.23, 41.68),
                       "35016": (-15.43, 28.1)}

    def area(self, members, pop, n=None):
        return {"name": "X", "label": "ÁREA URBANA DE BARCELONA", "municipalities": n or len(members), "population": pop,
                "members": members}

    def test_names_aliases_and_homonyms(self):
        from pipeline.build.spain import name_keys, urban_areas

        self.assertIn("las palmas de gran canaria", name_keys("Palmas de Gran Canaria, Las"))
        self.assertIn("alacant", name_keys("Alicante/Alacant"))
        (a,) = urban_areas([self.area(["Barcelona", "Granada, La", "Bigues i Riells"], 1_711_300)], self.muni, self.centre)
        self.assertEqual(a["members"], ["08019", "08094", "08023"])  # La Granada next to Barcelona, not Granada city
        self.assertEqual((a["id"], a["full"]), ("08019", {"es": "Área urbana de Barcelona", "en": "Barcelona urban area"}))
        (b,) = urban_areas([self.area(["Las Palmas de Gran Canaria"], 380_000)], self.muni, self.centre)
        self.assertEqual(b["members"], ["35016"])

    def test_area_names_are_written_as_names(self):
        """Each word of a hyphenated or co-official name keeps its capital, the AUDES misprint is corrected, and an
        article after the preposition goes to lower case in Spanish only."""
        from pipeline.build.spain import area_name

        for label, es, en in [
            ("ÁREA URBANA DE TARRAGONA-REUS", "Área urbana de Tarragona-Reus", "Tarragona-Reus urban area"),
            ("ÁREA URBANA DE ALCOY/ALCOI", "Área urbana de Alcoy/Alcoi", "Alcoy/Alcoi urban area"),
            ("ÁREA URBANA DE SALTA CRUZ DE TENERIFE - LA LAGUNA", "Área urbana de Santa Cruz de Tenerife - La Laguna",
             "Santa Cruz de Tenerife - La Laguna urban area"),
            ("ÁREA URBANA DE LA BAHÍA DE CÁDIZ", "Área urbana de la Bahía de Cádiz", "La Bahía de Cádiz urban area"),
            ("ÁREA URBANA DEL VALLE DE LA OROTAVA", "Área urbana del Valle de la Orotava", "Valle de la Orotava urban area"),
            ("ÁREA URBANADE SEGOVIA", "Área urbana de Segovia", "Segovia urban area"),
        ]:
            self.assertEqual(area_name(label), {"es": es, "en": en}, label)

    def test_mismatches_fail_loudly(self):
        from pipeline.build.spain import urban_areas

        with self.assertRaises(RuntimeError):
            urban_areas([self.area(["Barcelona", "Nowhere"], 1_700_000)], self.muni, self.centre)
        with self.assertRaises(RuntimeError):  # population off by more than 3%
            urban_areas([self.area(["Barcelona"], 2_000_000)], self.muni, self.centre)

    def test_sums(self):
        from pipeline.build.spain import add_sections, add_series

        self.assertEqual(add_series([{"2024": 1, "2025": 2}, {"2024": 10}]), {"2024": 11, "2025": None})
        self.assertEqual(add_sections([{"A": 1, "total": 5}, None, {"A": 2, "total": 7}]), {"A": 3, "total": 12})
        self.assertIsNone(add_sections([None, None]))


class XlsxTest(unittest.TestCase):
    def test_shared_inline_and_sparse_cells(self):
        import tempfile
        import zipfile
        from pathlib import Path

        from pipeline.core.xlsx import sheets

        m = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        parts = {
            "xl/workbook.xml": f'<workbook {m} {r}><sheets><sheet name="LISTADO" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl/sharedStrings.xml": f"<sst {m}><si><t>ÁREA URBANA DE MADRID</t></si><si><r><t>Mad</t></r><r><t>rid</t></r></si></sst>",
            "xl/worksheets/sheet1.xml": f'<worksheet {m}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="D1"><v>6495480</v></c></row>'
            f'<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" t="inlineStr"><is><t>x</t></is></c></row></sheetData></worksheet>',
        }
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.xlsx"
            with zipfile.ZipFile(path, "w") as z:
                for name, text in parts.items():
                    z.writestr(name, text)
            rows = sheets(path)["LISTADO"]
            self.assertEqual(sheets(path, only={"LISTADO"})["LISTADO"], rows)
            self.assertEqual(sheets(path, only={"OTRA"}), {}, "sheets left out are not read")
        self.assertEqual(rows, [["ÁREA URBANA DE MADRID", None, None, "6495480"], ["Madrid", "x"]])


class SpainRoadsTest(unittest.TestCase):
    def test_road_classes(self):
        from pipeline.build.infrastructure import us_road_class
        from pipeline.build.spain_infrastructure import es_road_class

        road = {"type": "Major Highway", "expressway": 1, "scalerank": 9, "name": None, "level": None}
        self.assertEqual(es_road_class(road), (0, None))
        self.assertEqual(es_road_class({**road, "expressway": 0, "scalerank": 6}), (1, None))
        self.assertIsNone(es_road_class({**road, "expressway": 0, "scalerank": 9}))
        self.assertIsNone(es_road_class({**road, "type": "Ferry Route", "expressway": 0, "scalerank": 3}))
        self.assertEqual(us_road_class({**road, "level": "Interstate", "name": "95"}), (0, "I-95"))


class SpainWondersTest(unittest.TestCase):
    def test_names(self):
        from pipeline.build.spain_wonders import short_name, slug
        from pipeline.sources.es.oapn import number

        self.assertEqual(short_name("Parque Nacional de la Sierra de Guadarrama"), "Sierra de Guadarrama")
        self.assertEqual(short_name("Parque Nacional Marítimo-Terrestre del Archipiélago de Cabrera"), "Archipiélago de Cabrera")
        self.assertEqual(short_name("Parque Nacional del Teide"), "Teide")
        self.assertEqual(slug("Parque Nacional de Doñana"), "donana")
        from pipeline.build.spain_wonders import motif
        from pipeline.sources.es.wikidata import label, point

        self.assertEqual(motif("Catedral de Burgos", False), "spire")
        self.assertEqual(motif("Alhambra, Generalife y Albaicín de Granada", False), "rotunda")
        self.assertEqual(motif("Cueva de Altamira", False), "mound")
        self.assertEqual(motif("Parque Nacional del Teide", True), "peak")
        self.assertEqual(motif("Las Médulas", False), "obelisk")
        self.assertIsNone(label({"sLabel": {"value": "Q696803"}}), "the label service echoes the QID when it has no label")
        self.assertEqual(label({"sLabel": {"value": "Las Médulas"}}), "Las Médulas")
        self.assertEqual(point("Point(-6.759002 42.458699)"), (-6.759, 42.4587))
        self.assertEqual(number("18.396,00"), 18396.0)
        self.assertIsNone(number(None))


class SpainTransportTest(unittest.TestCase):
    def test_airport_names(self):
        from pipeline.sources.es.transport import airport_name

        self.assertEqual(airport_name("AEROPUERTO INTL. REGIÓN MURCIA (**)"), "Aeropuerto Intl. Región Murcia")
        self.assertEqual(airport_name("CEUTA /HELIPUERTO"), "Ceuta (helipuerto)")
        self.assertEqual(airport_name("MÁLAGA-COSTA DEL SOL"), "Málaga-Costa del Sol")

    def test_hub_classes_and_words(self):
        from pipeline.build.spain_infrastructure import hub_class
        from pipeline.sources.es.transport import words

        self.assertEqual([hub_class(p, 1000) for p in (10, 9, 3, 1, 0)], ["L", "M", "M", "S", "N"])
        self.assertEqual(hub_class(5, 0), "N")
        self.assertEqual(words("ALICANTE-ELCHE MIGUEL HDEZ. Aeropuerto"), {"alicante", "elche", "miguel", "hdez"})


class SpainUniversitiesTest(unittest.TestCase):
    def test_names_and_place_keys(self):
        from pipeline.build.spain_wonders import place_key, university_name

        self.assertEqual(university_name("Complutense de Madrid"), "Universidad Complutense de Madrid")
        self.assertEqual(university_name("Sevilla"), "Universidad de Sevilla")
        self.assertEqual(university_name("País Vasco/Euskal Herriko Unibertsitatea"),
                         "Universidad del País Vasco/Euskal Herriko Unibertsitatea")
        self.assertEqual(place_key("HOSPITALET DE LLOBREGAT (L')"), place_key("Hospitalet de Llobregat, L'"))
        self.assertEqual(place_key("VALÈNCIA"), "valencia")

    def test_municipality_finder_prefers_province(self):
        from pipeline.build.spain_wonders import municipality_finder

        find = municipality_finder([{"geoid": "18087", "name": "Granada", "state_fips": "18"},
                                    {"geoid": "99001", "name": "Granada", "state_fips": "99"},
                                    {"geoid": "03122", "name": "Sant Vicent del Raspeig/San Vicente del Raspeig",
                                     "state_fips": "03"}])
        self.assertEqual(find("GRANADA", "18")["geoid"], "18087")
        self.assertEqual(find("SAN VICENTE DEL RASPEIG/SANT VICENT DEL RASPEIG", "03")["geoid"], "03122")
        with self.assertRaises(RuntimeError):
            find("GRANADA", "50")


class SpainPowerTest(unittest.TestCase):
    def test_osm_capacity_and_fuels(self):
        from pipeline.sources.es.power import mw_of, ppm_fuel

        self.assertEqual(mw_of("697 MW"), 697)
        self.assertEqual(mw_of("800 kW"), 0.8)
        self.assertEqual(mw_of("1,2 GW"), 1200)
        self.assertIsNone(mw_of("yes"))
        self.assertEqual(ppm_fuel({"Fueltype": "Hydro", "Technology": "Pumped Storage"}), "pumped_storage")
        self.assertEqual(ppm_fuel({"Fueltype": "Lignite", "Technology": ""}), "coal")
        self.assertIsNone(ppm_fuel({"Fueltype": "Waste", "Technology": ""}))

    def test_site_merges_units(self):
        from pipeline.build.spain_resources import site

        p = lambda name, mw: ({"name": name, "mw": mw, "year": 1983, "offshore": False, "source": "ppm"}, 0.0, 0.0)
        s = site("nuclear", [p("Almaraz 1", 1049), p("Almaraz 2", 1044)], 7)
        self.assertEqual((s["name"]["es"], s["value"], s["cell"]), ("Almaraz", 2093, 7))
        # Names and details in each language, and capacities without float noise (123.1 + 123.2 = 246.29999999999998)
        s = site("solar", [p("Renopool Solar Farm", 123.1), p("Renopool Solar Farm", 123.2)], 7)
        self.assertEqual(s["name"], {"es": "Planta solar Renopool", "en": "Renopool Solar Farm"})
        self.assertEqual(s["detail"], {"es": "2 centrales, entre ellas Planta solar Renopool (123,2 MW), en servicio desde 1983",
                                       "en": "2 plants, including Renopool Solar Farm (123.2 MW), in service since 1983"})

    def test_plant_names_in_each_language(self):
        """Spanish rewrites the source's English kind words; English keeps the source's name, without its noise."""
        from pipeline.build.spain_resources import plant_name

        for en, es in [("Las Majas Wind Farm (+1)", "Parque eólico Las Majas (+1)"), ("Monlora Wind", "Parque eólico Monlora"),
                       ("La Cabana Wind Farm Spain", "Parque eólico La Cabana"),
                       ("Renopool Solar Farm (+5)", "Planta solar Renopool (+5)"),
                       ("Llevant Solar Solar Farm", "Planta solar Llevant"), ("Mula Solar Photovoltaic", "Planta solar Mula"),
                       ("Alcala De Guadaira Solar Park (+4)", "Planta solar Alcala de Guadaira (+4)"),
                       ("Guzman Thermosolar Farm", "Central termosolar Guzman"), ("Aste Csp Solar Farm", "Central termosolar Aste"),
                       ("Castile La Mancha Solar Xxxiii", "Castilla-La Mancha Solar XXXIII"), ("Alcudia Phase", "Alcudia"),
                       ("Bajo Aragon Solar", "Bajo Aragón Solar"), ("Almaraz", "Almaraz")]:
            self.assertEqual(plant_name(en)["es"], es)
        for source, en in [("La Cabana Wind Farm Spain", "La Cabana Wind Farm"), ("Alcudia Phase", "Alcudia"),
                           ("Castile La Mancha Solar Xxxiii", "Castile La Mancha Solar XXXIII"),
                           ("Alcala De Guadaira Solar Park (+4)", "Alcala de Guadaira Solar Park (+4)")]:
            self.assertEqual(plant_name(source)["en"], en)


class SpainFoodTest(unittest.TestCase):
    def test_label_kinds(self):
        from pipeline.sources.es.food import label

        self.assertEqual(label("Rioja", "Denominación de Origen Calificada"), "Rioja (DOP)")
        self.assertEqual(label("Orujo de Galicia", "Indicación Geográfica Protegida Bebida Espirituosa"),
                         "Orujo de Galicia (IGP)")
        self.assertEqual(label("Dehesa del Carrizal", "Vino de Pago"), "Dehesa del Carrizal (Vino de pago)")

    def test_names_match_across_spellings(self):
        from pipeline.sources.es.food import matches

        same = [(["Penedés, Comunidad de Cataluña", "Penedés"], ["Penedès"], "Wine"),
                (["Priorato, Comunidad de Cataluña", "Priorato"], ["Priorat", "Priorato"], "Wine"),
                (["Queso Idiazábal"], ["Idiazabal"], "Food"),
                (["Pago de Calzadilla", "Pago de Calzadilla"], ["Calzadilla"], "Wine"),
                (["Las Islas Canarias"], ["Islas Canarias"], "Wine"),
                (["Pimiento del Piquillo de Lodosa"], ["Pimientos del Piquillo de Lodosa"], "Food"),
                (["Aceite de Monterrubio"], ["Aceite Monterrubio"], "Food"),
                (["Jijona / Xixona"], ["Jijona"], "Food"),
                (["Ternera de Navarra o Nafarroako Aratxea"], ["Nafarroako Aratxea", "Ternera de Navarra"], "Food"),
                (["Chacolí de Getaria-Getariako Txakolina"],
                 ["Getariako Txakolina", "Chacolí de Getaria", "Txakoli de Getaria"], "Wine")]
        for ministry, protected, product in same:
            self.assertTrue(matches(ministry, protected, product), ministry)
        # one part of a hyphenated name is not enough; a product word comes off only where it is generic
        self.assertFalse(matches(["Alubia de La Bañeza-León"], ["León"], "Food"))
        self.assertFalse(matches(["Queso de Murcia"], ["Murcia"], "Wine"))
        self.assertFalse(matches(["Queso de Murcia"], ["Jumilla"], "Food"))

    def test_a_zone_filed_under_another_designations_code_keeps_its_own_key(self):
        from pipeline.sources.es.food import ministry_code

        seen = {"DO276": {"cal_ds_codigo": "DO276", "cal_ds_nombre": "I.G.P.Cordero de Extremadura"}}
        self.assertEqual(ministry_code(seen["DO276"], seen), "DO276")
        beans = {"cal_ds_codigo": "DO276", "cal_ds_nombre": "D.O.P.Mongeta del Ganxet"}
        self.assertEqual(ministry_code(beans, seen), "DO276|D.O.P.Mongeta del Ganxet")
        self.assertEqual(ministry_code(beans, {}), "DO276")

    def test_register_matching_by_product_and_renames(self):
        from pipeline.sources.es.food import match_register

        def gi(gid, names, product, file="X"):
            return {"giIdentifier": gid, "protectedNames": names, "productType": product,
                    "registration": {"fileNumber": file}}

        def zone(name, family, cal=None):
            return {"zon_ds_nombre": name, "cal_ds_nombre": cal or name, "fam_ds_nombre": family}

        register = [gi("W", ["Murcia"], "Wine"), gi("F", ["Queso de Murcia"], "Food"),
                    gi("L", ["León"], "Wine", "PDO-ES-A0882"), gi("S", ["Pacharán Navarro"], "Spirit drink")]
        got = match_register({"DO09": zone("Queso de Murcia", "Quesos y Mantequillas"),
                              "DO83": zone("Tierra de León", "Vinos", "D.O.Tierra de León"),
                              "DO99": zone("Pacharán Navarro", "Bebidas Espirituosas", "I.G.P.Pacharán Navarro"),
                              "DO307": zone("Aceite de la Comunitat Valenciana", "Aceites de Oliva Virgen")}, register)
        self.assertEqual({code: g["giIdentifier"] for code, g in got.items()}, {"DO09": "F", "DO83": "L", "DO99": "S"})
        with self.assertRaises(RuntimeError):
            match_register({"A": zone("Murcia", "Vinos"), "B": zone("D.O.Murcia", "Vinos")}, register)

    def test_area_units_and_labels(self):
        from pipeline.sources.es.food import area_label, parse_units

        self.assertEqual(parse_units("provincia:42 municipio:05057* isla:Mallorca comunidad:07"),
                         ["provincia:42", "municipio:05057*", "isla:Mallorca", "comunidad:07"])
        for bad in ("provincia:99", "municipio:5057", "isla:Atlántida", "comarca:Bierzo", "comunidad:42"):
            with self.assertRaises(ValueError):
                parse_units(bad)
        self.assertEqual(area_label("Torrezno de Soria", "IGP", ["provincia:42"]), "Torrezno de Soria (IGP · provincia)")
        self.assertEqual(area_label("X", "IGP", ["provincia:07", "municipio:05057"]), "X (IGP · provincia, municipios)")
        self.assertEqual(area_label("Urbezo", "Vino de pago", ["municipio:50080"]), "Urbezo (Vino de pago · finca)")
        self.assertEqual(area_label("Y", "DOP", []), "Y (DOP · sin zona)")

    def test_every_registered_name_needs_an_area(self):
        from pipeline.sources.es.food import register_areas

        def gi(gid, names, product):
            return {"giIdentifier": gid, "protectedNames": names, "productType": product, "giType": "PGI",
                    "registration": {"fileNumber": gid}}

        ministry = {"DO1": {"zon_ds_nombre": "Rioja", "cal_ds_nombre": "D.O.Ca.Rioja", "fam_ds_nombre": "Vinos",
                            "tpr_ds_descripcion": "Denominación de Origen Calificada"},
                    "DO2": {"zon_ds_nombre": "Aceite Viejo", "cal_ds_nombre": "Aceite Viejo",
                            "fam_ds_nombre": "Aceites de Oliva Virgen", "tpr_ds_descripcion": "Denominación de Origen Protegida"}}
        rings = {"DO1": [[(0, 0), (1, 0), (1, 1)]], "DO2": [[(0, 0), (1, 0), (1, 1)]]}
        row = {"eambrosia": "T", "nombre": "Torrezno de Soria", "figura": "IGP", "familia": "Embutidos y Productos Cárnicos",
               "units": ["provincia:42"], "fuente": "DOUE C/2024/4674", "nota": ""}
        register = [gi("R", ["Rioja"], "Wine"), gi("T", ["Torrezno de Soria"], "Food")]
        out = register_areas(register, ministry, rings, [row])
        self.assertEqual([(n["name"], n["area"]) for n in out["names"]],
                         [("Rioja (DOP)", "mapa"), ("Torrezno de Soria (IGP · provincia)", "unidades")])
        self.assertEqual(out["not_registered"], ["Aceite Viejo (DOP)"])
        self.assertEqual((out["eu_registered"], out["eu_register"]), (2, {"PGI Wine": 1, "PGI Food": 1}))
        with self.assertRaises(RuntimeError):  # a registered name with no area anywhere
            register_areas(register, ministry, rings, [])
        with self.assertRaises(RuntimeError):  # a row for a name the Ministry maps
            register_areas(register, ministry, rings, [row, {**row, "eambrosia": "R"}])
        with self.assertRaises(RuntimeError):  # a row for a name not in the register
            register_areas(register, ministry, rings, [row, {**row, "eambrosia": "Z"}])

    def test_the_areas_csv_reads(self):
        from pipeline.sources.es.food import read_areas

        rows = read_areas()
        self.assertTrue(rows)
        self.assertEqual(len({r["eambrosia"] for r in rows}), len(rows))
        for r in rows:
            self.assertIn(r["figura"], ("DOP", "IGP", "Vino de pago"))
            self.assertTrue(r["fuente"] and r["url"].startswith("https://"), r["nombre"])
            self.assertTrue(r["units"] or r["nota"], r["nombre"])  # no area: the note says why


class SpainFoodLensTest(unittest.TestCase):
    """A 4 × 4 grid in which every hex is land; municipalities are unit squares around hex centres."""

    def setUp(self):
        from pipeline.core.hexgrid import HexGrid

        self.grid = HexGrid(radius=10.0, cols=4, rows=4)
        self.centre = [self.grid.center(*self.grid.col_row(c)) for c in range(self.grid.size)]
        codes = [f"07{c:03d}" for c in range(self.grid.size)]
        self.world = {"owner": [0] * self.grid.size, "county": list(range(self.grid.size)), "counties": codes}
        self.munis = [{"geoid": g, "state_fips": "07", "centre": self.centre[c],
                       "rings": [[(self.centre[c][0] + dx, self.centre[c][1] + dy) for dx, dy in
                                  ((0, 0), (1, 0), (1, 1), (0, 1))]]} for c, g in enumerate(codes)]

    def lens(self, names):
        from pipeline.build.spain_food import food_lens

        return food_lens(names, lambda lon, lat: (lon, lat), self.grid, self.world, self.munis, [])

    def test_polygons_units_estates_and_order(self):
        cx, cy = self.centre[5]
        big = [[(-100, -100), (1000, -100), (1000, 1000), (-100, 1000)]]
        tiny = [[(cx - 1, cy - 1), (cx - 0.5, cy - 1), (cx - 0.5, cy - 0.5)]]
        lens = self.lens([{"name": "A (DOP)", "area": "mapa", "rings": big},
                          {"name": "B (IGP)", "area": "mapa", "rings": tiny},
                          {"name": "C (IGP · municipios)", "area": "unidades", "units": ["municipio:07005", "municipio:07006*"]},
                          {"name": "D (Vino de pago · finca)", "area": "finca", "units": ["municipio:07006"]},
                          {"name": "E (IGP · sin zona)", "area": "ninguna", "units": [], "note": "sin pliego"}])
        self.assertEqual([n["es"] for n in lens["names"]], ["A (DOP)", "B (IGP)", "C (IGP · municipios)", "D (Vino de pago · finca)"])
        self.assertEqual([n["en"] for n in lens["names"]], ["A (PDO)", "B (PGI)", "C (PGI · municipalities)", "D (Vino de Pago · estate)"])
        named = lambda c: [lens["names"][k]["es"] for k in lens["labels"][c]]
        self.assertEqual(named(5), ["B (IGP)", "C (IGP · municipios)", "A (DOP)"])  # smallest area first
        self.assertEqual(named(6), ["D (Vino de pago · finca)", "C (IGP · municipios)", "A (DOP)"])
        self.assertEqual(sum(lens["values"]), self.grid.size + 4)
        self.assertIn("Sin zona: E (IGP · sin zona), sin pliego.", lens["description"]["es"])
        self.assertIn("No area: E (PGI · no area), sin pliego.", lens["description"]["en"])

    def test_whole_province_and_island(self):
        from pipeline.build.spain_food import island, unit_municipalities

        # hexes 0 and 1 touch (shared corner); the rest stand apart
        self.munis[1]["rings"] = [[(x, y) for x, y in self.munis[1]["rings"][0]] + [self.munis[0]["rings"][0][2]]]
        self.assertEqual(island(self.munis, "07000"), {"07000", "07001"})
        self.assertEqual(len(unit_municipalities(["provincia:07"], self.munis)), self.grid.size)
        self.assertEqual(unit_municipalities(["municipio:07003*"], self.munis), {"07003"})


class SpainNamedLensTest(unittest.TestCase):
    def test_named_counts(self):
        from pipeline.build.spain_named import named_counts

        lens = named_counts(["A", "B", "C"], [[0, 1], [1], [-1, 2]], [0, 0, -1])
        self.assertEqual(lens["values"], [1, 2, None])
        self.assertEqual(lens["labels"], [[0], [0, 1], None])


class SpainPeoplesTest(unittest.TestCase):
    def test_territories_and_colours(self):
        from pipeline.build.spain import peoples_lens
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=10.0, cols=6, rows=2)
        owner = [0] * grid.size
        left, right = grid.center(0, 0), grid.center(5, 0)
        peoples = [{"id": "1", "name": "Vaccaei", "lon": left[0], "lat": left[1]},
                   {"id": "2", "name": "Vascones", "lon": right[0], "lat": right[1]},
                   {"id": "3", "name": "Far away", "lon": 1e6, "lat": 1e6}]
        lens = peoples_lens(peoples, lambda lon, lat: (lon, lat), grid, owner)
        self.assertEqual([c["name"] for c in lens["categories"]], ["Vaccaei", "Vascones"])  # unused peoples drop out
        self.assertEqual(lens["values"][grid.size // 2 - 6], 0)
        self.assertEqual(lens["values"][5], 1)
        self.assertNotEqual(lens["categories"][0]["color"], lens["categories"][1]["color"])  # they touch
        self.assertEqual(lens["domain"], [0, 1])


class SpainLanguagesTest(unittest.TestCase):
    MUNIS = [{"geoid": "46250", "name": "València", "state_fips": "46", "centre": [-0.37, 39.47]},
             {"geoid": "46098", "name": "Cofrentes", "state_fips": "46", "centre": [-1.06, 39.23]},
             {"geoid": "03903", "name": "Los Montesinos", "state_fips": "03", "centre": [-0.74, 38.03]},
             {"geoid": "12022", "name": "Bejís", "state_fips": "12", "centre": [-0.71, 39.9]},
             {"geoid": "25243", "name": "Vielha e Mijaran", "state_fips": "25", "centre": [0.8, 42.7]},
             {"geoid": "31201", "name": "Pamplona/Iruña", "state_fips": "31", "centre": [-1.64, 42.82]},
             {"geoid": "31232", "name": "Tudela", "state_fips": "31", "centre": [-1.6, 42.06]},
             {"geoid": "28079", "name": "Madrid", "state_fips": "28", "centre": [-3.7, 40.4]}]

    def test_castilian_list_parsing(self):
        from pipeline.sources.es.languages import castilian_valencia

        xml = ("<p>1. Provincia de Alicante: Albatera, Orihuela.</p><p>2. Provincia de Castellón: Bejfs.</p>"
               "<p>3. Provincia de Valencia: Cofrentes, Requena.</p>")
        self.assertEqual(castilian_valencia(xml), {"03": ["Albatera", "Orihuela"], "12": ["Bejfs"],
                                                   "46": ["Cofrentes", "Requena"]})

    def test_language_of_municipalities(self):
        from pipeline.build.spain import language_of

        mixed = {"type": "Polygon", "coordinates": [[[-2, 42.5], [-1, 42.5], [-1, 43], [-2, 43], [-2, 42.5]]]}
        lang = language_of({"valencia_castilian": {"03": [], "12": ["Bejfs"], "46": ["Cofrentes"]},
                            "navarra_zones": [{"zone": "basque_mixed", "geometry": mixed}]}, self.MUNIS)
        self.assertEqual(lang, {"46250": "valencian", "46098": "valencia_castilian", "03903": "valencia_castilian",
                                "12022": "valencia_castilian", "25243": "aranese", "31201": "basque_mixed",
                                "31232": "spanish", "28079": "spanish"})

    def test_unknown_castilian_name_fails(self):
        from pipeline.build.spain import castilian_codes

        with self.assertRaises(RuntimeError):
            castilian_codes({"46": ["Atlántida"]}, self.MUNIS)


class SpainMinesTest(unittest.TestCase):
    @staticmethod
    def dep(code, name, size, municipality="Almonaster la Real", province="21", substance=" Pirita, Cobre"):
        return {"code": code, "name": name, "size": size, "municipality": municipality, "province": province,
                "substance": substance, "lon": 0.0, "lat": 0.0}

    def test_locate_prefers_a_deposit_sharing_the_name(self):
        from pipeline.sources.es.mines import locate

        mine = {"name": "AGUAS TEÑIDAS-HERRERITOS", "municipality": "Almonaster la Real", "province": "21",
                "substance": "COBRE"}
        deposits = [self.dep("1", "Cueva de la Mora", "grande"), self.dep("2", "Aguas Teñidas", "mediano"),
                    self.dep("3", "Aguas Teñidas", "grande", municipality="Calañas"),  # another municipality
                    self.dep("4", "Aguas Teñidas", "grande", substance=" Manganeso")]  # another mineral
        self.assertEqual(locate(mine, deposits)["code"], "2")
        riotinto = {"name": "MINAS DE RIO TINTO", "municipality": "Minas de Riotinto", "province": "21",
                    "substance": "COBRE"}
        found = locate(riotinto, [self.dep("5", "Cerro Colorado", "grande", "Minas de Riotinto"),
                                  self.dep("6", "Minas de Riotinto", "grande", "Minas de Riotinto")])
        self.assertEqual(found["code"], "6")  # the words run together: 'Rio Tinto' = 'Riotinto'

    def test_locate_falls_back_to_the_only_large_or_medium_deposit(self):
        from pipeline.sources.es.mines import locate

        sotiel = {"name": "Concesión de Explotación, derivada del PI “Sotiel”", "municipality": "Almonaster la Real",
                  "province": "21", "substance": "COBRE"}
        only = [self.dep("1", "Cueva de la Mora", "grande"), self.dep("2", "Sorpresa", "pequeño")]
        self.assertEqual(locate(sotiel, only)["code"], "1")
        self.assertIsNone(locate(sotiel, only + [self.dep("3", "Angelita", "mediano")]))  # two: none is chosen
        self.assertIsNone(locate(sotiel, [self.dep("2", "Sorpresa", "pequeño")]))  # a small one never stands alone

    def test_names_and_provinces(self):
        from pipeline.sources.es.names import title_es
        from pipeline.sources.es.mines import norm, province_code

        self.assertEqual(norm("Santos (Los)"), norm("Santos, Los"))
        self.assertEqual((province_code("ORENSE"), province_code("OURENSE"), province_code("LA CORUÑA")),
                         ("32", "32", "15"))
        with self.assertRaises(RuntimeError):
            province_code("ATLÁNTIDA")
        self.assertEqual(title_es("MINA FATIMA (FATIMA, JARAMA, Y FATIMA FR. II)"),
                         "Mina Fatima (Fatima, Jarama, y Fatima Fr. II)")
        self.assertEqual(title_es("PENOUTA Olga"), "PENOUTA Olga")  # mixed case is left alone
        self.assertEqual(title_es("JEREZ DE LA FRONTERA"), "Jerez de la Frontera")
        self.assertEqual(title_es("TENERIFE NORTE-C. LA LAGUNA"), "Tenerife Norte-C. La Laguna")
        self.assertEqual(title_es("FGL GRANADA-JAÉN"), "FGL Granada-Jaén")
        self.assertEqual(title_es("A CORUÑA"), "A Coruña")
        self.assertEqual(title_es("MOROS I CRISTIANS"), "Moros i Cristians")
        self.assertEqual(title_es("CARLOS I DE ESPAÑA"), "Carlos I de España")
        self.assertEqual(title_es("FESTA DO POLBO DE O CARBALLIÑO"), "Festa do Polbo de O Carballiño")
        self.assertEqual(title_es("MINERALES Y PRODUCTOS DERIVADOS, S.A"), "Minerales y Productos Derivados, S.A")
        self.assertEqual(title_es("Central termosolar Palma Del Rio"), "Central termosolar Palma del Rio")



class SpainVintageTest(unittest.TestCase):
    def test_source_vintages_in_both_languages(self):
        """The source's own vintage is the English; the Spanish translates its dates and words."""
        from pipeline.build.texts_es import vintage

        for en, es in [("INE Padrón, 1 January 2025", "INE Padrón, 1 de enero de 2025"),
                       ("AENA 2025 (final)", "AENA 2025 (datos definitivos)"), ("SIIU, students 2024-2025", "SIIU, matriculados 2024-2025"),
                       ("OAPN, Red de Parques Nacionales; visitors 2025", "OAPN, Red de Parques Nacionales; visitantes 2025"),
                       ("MAPA, Calidad diferenciada (2017 areas); eAmbrosia", "MAPA, Calidad diferenciada (zonas de 2017); eAmbrosia"),
                       ("powerplantmatching 2889ad9d1; OpenStreetMap (Canary Islands)", "powerplantmatching 2889ad9d1; OpenStreetMap (Canarias)"),
                       ("INE Censo anual de población (Sexo y edad), 1 January 2026 (provisional)",
                        "INE Censo anual de población (Sexo y edad), 1 de enero de 2026 (datos provisionales)")]:
            self.assertEqual(vintage(en), {"es": es, "en": en})
        built = {s["id"]: s for s in json.loads((ROOT / "sites" / "es" / "data" / "sources.json").read_text(encoding="utf-8"))}
        for census in ("ine_censo_edad", "ine_censo_nacimiento"):  # the census by section: 2026 is provisional
            self.assertTrue(built[census]["vintage"].endswith("1 de enero de 2026 (datos provisionales)"), census)
        for es, en in [("Cobertura de banda ancha (Ministerio para la Transformación Digital), junio de 2025",
                        "Broadband coverage (Ministerio para la Transformación Digital), June 2025"),
                       ("Ministerio de Vivienda, valor tasado, 2.º trimestre de 2026", "Ministerio de Vivienda, appraised value, Q2 2026")]:
            self.assertEqual(vintage(es), {"es": es, "en": en})  # a vintage the source writes in Spanish
        self.assertIsNone(vintage(None))


class SpainBeachesTest(unittest.TestCase):
    """Blue Flag beaches: municipality, name matching against Wikidata and OSM, and placement (spain_beaches)."""

    def test_beach_towns(self):
        from pipeline.build.spain_beaches import beach_towns

        by_key = {("29", "marbella"): "29069", ("30", "san javier"): "30035", ("30", "cartagena"): "30016"}
        self.assertEqual(beach_towns({"province": "29", "municipality": "Marbella"}, by_key), ["29069"])
        self.assertEqual(beach_towns({"province": "30", "municipality": "San Javier/Cartagena"}, by_key),
                         ["30035", "30016"])
        self.assertEqual(beach_towns({"province": "07", "municipality": "Palma de Mallorca"}, by_key), ["07040"])
        with self.assertRaises(RuntimeError):
            beach_towns({"province": "29", "municipality": "Atlántida"}, by_key)

    def test_name_key_drops_accents_articles_and_the_word_for_beach(self):
        from pipeline.build.spain_beaches import name_key

        for a, b in [("Playa de la Concha", "La Concha"), ("Praia da Rapadoira", "A Rapadoira"),
                     ("Platja de l'Arenal", "L´Arenal"), ("Platja de Sa Conca", "Sa Conca"),
                     ("Playa de Nagüeles", "Nagueles"), ("Hondartza de Laida", "Laida"),
                     ("Playa fluvial A Calzada", "A Calzada")]:
            self.assertEqual(name_key(a), name_key(b), (a, b))
        self.assertNotEqual(name_key("Playa de Levante"), name_key("Playa de Poniente"))
        self.assertEqual(name_key("Playa de Levante"), "levante")

    def test_forms_try_the_whole_name_first_then_its_parts(self):
        from pipeline.build.spain_beaches import forms

        self.assertEqual(forms("Venus-Bajadilla"), ["venus bajadilla", "venus", "bajadilla"])
        self.assertEqual(forms("Sant Francesc (Cala Bona)"), ["sant francesc cala bona", "sant francesc", "cala bona"])
        self.assertEqual(forms("Punta Umbría (Tramo El Albergue)")[:2], ["punta umbria tramo albergue", "punta umbria"])
        self.assertEqual(forms("Arenal y Bol"), ["arenal bol", "arenal", "bol"])

    @staticmethod
    def _town():
        """A square municipality 29069 of about 11 × 11 km (0.1° side) and its outline."""
        from pipeline.build.spain_beaches import Outline

        rings = [[(-4.9, 36.5), (-4.8, 36.5), (-4.8, 36.6), (-4.9, 36.6)]]
        return rings, {"29069": Outline(rings)}

    def test_match_prefers_wikidata_by_ine_code_then_osm_near_the_outline(self):
        from pipeline.build.spain_beaches import forms, index, match

        _, outlines = self._town()
        wd = index([{"id": "Q1", "names": ["Playa de Venus"], "ine": ["29069"], "lonlat": [-4.85, 36.55]},
                    {"id": "Q2", "names": ["Playa de Cabopino"], "ine": ["29051"], "lonlat": [-4.86, 36.55]}])
        osm = index([{"id": "way/1", "names": ["Playa de Venus"], "lonlat": [-4.84, 36.54]},
                     {"id": "way/2", "names": ["Playa de Cabopino"], "lonlat": [-4.795, 36.55]},  # 0.45 km offshore
                     {"id": "way/3", "names": ["Playa del Faro"], "lonlat": [-4.7, 36.55]}])  # 9 km away
        self.assertEqual(match(forms("Venus"), ["29069"], outlines, wd, osm), ("wikidata_playas", "Q1", (-4.85, 36.55)))
        # Q2 gives another municipality's code: the OSM beach just off the outline answers.
        self.assertEqual(match(forms("Cabopino"), ["29069"], outlines, wd, osm), ("osm_playas", "way/2", (-4.795, 36.55)))
        self.assertIsNone(match(forms("El Faro"), ["29069"], outlines, wd, osm))
        self.assertEqual(match(forms("Venus-Bajadilla"), ["29069"], outlines, wd, osm)[1], "Q1")  # by its first part

    def test_match_joins_the_pieces_of_one_beach_and_refuses_two_beaches_of_one_name(self):
        from pipeline.build.spain_beaches import forms, index, match

        _, outlines = self._town()
        pieces = index([{"id": "way/1", "names": ["Playa de Levante"], "lonlat": [-4.85, 36.55]},
                        {"id": "way/2", "names": ["Playa de Levante"], "lonlat": [-4.84, 36.55]}])
        self.assertEqual(match(forms("Levante"), ["29069"], outlines, {}, pieces),
                         ("osm_playas", "way/1+way/2", (-4.845, 36.55)))
        apart = index([{"id": "way/1", "names": ["Playa de Levante"], "lonlat": [-4.89, 36.51]},
                       {"id": "way/2", "names": ["Playa de Levante"], "lonlat": [-4.81, 36.59]}])
        self.assertIsNone(match(forms("Levante"), ["29069"], outlines, {}, apart))
        inside_first = index([{"id": "way/1", "names": ["Playa de Levante"], "lonlat": [-4.85, 36.55]},
                              {"id": "way/2", "names": ["Playa de Levante"], "lonlat": [-4.79, 36.59]}])
        self.assertEqual(match(forms("Levante"), ["29069"], outlines, {}, inside_first)[2], (-4.85, 36.55))

    def _lens(self, osm):
        from pipeline.build.spain_beaches import beaches_lens, place
        from pipeline.core.hexgrid import HexGrid

        rings, _ = self._town()
        grid = HexGrid(radius=10.0, cols=5, rows=1)
        owner = [0, 0, 0, -1, -1]  # three land hexes, the third on the sea
        world = {"owner": owner, "county": [0, 0, 0, -1, -1], "counties": ["29069"]}
        munis = [{"geoid": "29069", "name": "Marbella", "state_fips": "29", "centre": list(grid.center(0, 0)),
                  "rings": rings}]
        beaches = [{"beach": b, "municipality": "Marbella", "province": "29"} for b in ("Cabopino", "Venus")]
        placed = place(beaches, munis, [], osm)
        proj = lambda lon, lat: grid.center(0, 0) if lon < -4.85 else grid.center(1, 0)  # west half → hex 0, east → 1
        return placed, beaches_lens(placed, munis, world, grid, proj)

    def test_unmatched_beaches_take_coastal_hexes_in_turn(self):
        placed, lens = self._lens([])
        self.assertTrue(all("lonlat" not in b for b in placed))
        self.assertEqual(lens["values"][:3], [0, 0, 2])  # both on the only coastal hex
        self.assertEqual([lens["names"][k] for k in lens["labels"][2]], ["Cabopino (Marbella)", "Venus (Marbella)"])
        self.assertIn("0 están en su sitio", lens["description"]["es"])

    def test_matched_beaches_sit_at_their_point(self):
        placed, lens = self._lens([{"id": "way/9", "names": ["Platja de Venus"], "lonlat": [-4.82, 36.55]}])
        self.assertEqual(placed[1]["record"], "way/9")
        self.assertEqual(lens["values"][:3], [0, 1, 1])  # Venus at its point (hex 1), Cabopino on the coast
        self.assertEqual([lens["names"][k] for k in lens["labels"][1]], ["Venus (Marbella)"])
        self.assertIn("1 are in place", lens["description"]["en"])


class SpainDishesTest(unittest.TestCase):
    def test_dishes_lens_lists_a_province_dishes_on_its_hexes(self):
        from pipeline.build.spain import dishes_lens

        world = {"owner": [0, 0, 1, -1], "states": ["09", "28"]}
        lens = dishes_lens([{"name": "Morcilla de Burgos", "provinces": ["09"]},
                            {"name": "Papas arrugadas", "provinces": ["35", "38"]}], world)
        self.assertEqual(lens["values"], [1, 1, 0, None])
        self.assertEqual([lens["names"][k] for k in lens["labels"][0]], ["Morcilla de Burgos"])

    def test_category_slug(self):
        from pipeline.sources.es.dishes import slug

        self.assertEqual(slug("la provincia de Córdoba (España)"), "la_provincia_de_crdoba_espaa")


class SpainDailyLensesTest(unittest.TestCase):
    """Broadband, commuting, life expectancy, religious weddings and wildfires (spain_daily and its sources)."""

    @staticmethod
    def process(src, files: dict[str, str]) -> dict:
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            with mock.patch.object(type(src), "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                return src.process()

    def test_rest_of_province_is_the_province_minus_its_listed_municipalities(self):
        from pipeline.sources.es.ine_daily import rest_of_provinces

        rest = rest_of_provinces({"28": {"total": 100, "religious": 20}, "08": {"total": 5}},
                                 {"28079": {"total": 60, "religious": 15}})
        self.assertEqual(rest, {"28": {"total": 40, "religious": 5}, "08": {"total": 5}})
        with self.assertRaises(RuntimeError):
            rest_of_provinces({"28": {"total": 10}}, {"28079": {"total": 11}})

    def test_place_of_work_keeps_totals_of_provinces_and_cities(self):
        from pipeline.sources.es.ine_daily import IneLugarTrabajo

        head = ("﻿Total Nacional;Comunidades y Ciudades Autónomas;Provincias;Actividad económica;Lugar trabajo;Sexo;"
                "Periodo;Total\n")
        rows = ["Total Nacional;;;Total CNAE;Mismo municipio al de residencia;Total;2024;8.487.050",
                "Total Nacional;;;Total CNAE;Otra comunidad autónoma;Total;2024;1.216.891",
                "Total Nacional;;;A Agricultura;Otra comunidad autónoma;Total;2024;5",
                "Total Nacional;13 Madrid, Comunidad de;;Total CNAE;Mismo municipio al de residencia;Total;2024;1",
                "Total Nacional;;;Total CNAE;Mismo municipio al de residencia;Total;2023;9"]
        for code in PROVINCES:
            rows += [f"Total Nacional;X;{code} P;Total CNAE;Mismo municipio al de residencia;Total;2024;1.000",
                     f"Total Nacional;X;{code} P;Total CNAE;Distinto municipio de la misma provincia;Total;2024;500",
                     f"Total Nacional;X;{code} P;Total CNAE;Distinto municipio de la misma provincia;Mujeres;2024;7"]
        cities = ("﻿Capitales de provincia y principales ciudades;Lugar trabajo;Sexo;Actividad económica;"
                  "Situación profesional;Periodo;Total\n"
                  "28079 Madrid;Mismo municipio al de residencia;Total;Total CNAE;Total;2024;600\n"
                  "28079 Madrid;Distinto municipio de la misma provincia;Total;Total CNAE;Total;2024;100\n"
                  "28079 Madrid;Distinto municipio de la misma provincia;Total;Total CNAE;Asalariado;2024;99\n")
        out = self.process(IneLugarTrabajo(), {"69968.csv": head + "\n".join(rows) + "\n", "69987.csv": cities})
        self.assertEqual(out["year"], 2024)
        self.assertEqual(out["nation"], {"same": 8487050, "other_community": 1216891})
        self.assertEqual(out["provinces"]["28"], {"same": 1000, "province": 500})
        self.assertEqual(out["municipalities"], {"28079": {"same": 600, "province": 100}})
        self.assertEqual(out["rest_of_province"]["28"], {"same": 400, "province": 400})

    # Table 77172 month by month: Spain's and the non-residents' 2025 as INE gives them, every province 1,000 weddings
    # (200 religious) in 2025, December the biggest month.
    WEDDING_MONTHS = {
        "Total Nacional": ([7485, 9420, 13889, 11789, 19082, 20875, 17831, 10342, 22806, 21453, 14188, 10663],
                           [235, 620, 1421, 1397, 3309, 3924, 2752, 2414, 5191, 4442, 2026, 1292]),
        "No residente": ([18, 17, 22, 37, 96, 101, 103, 72, 130, 86, 19, 20], [2, 7, 10, 19, 62, 69, 60, 39, 90, 55, 12, 7]),
        **{f"{code} P": ([80] * 11 + [120], [16] * 11 + [24]) for code in PROVINCES},
    }

    @classmethod
    def wedding_rows(cls, edit=lambda geo, form, months: months, year=2025, months_too=True) -> str:
        """Table 77172 from WEDDING_MONTHS for `year`: each geography's year and, with `months_too`, its months, total,
        civil and religious; `edit` may change a geography's months of a form before the year is summed from them."""
        from pipeline.sources.es.ine_daily import IneMatrimonios

        rows = ["﻿Nacional y provincias;Mes de celebración;Forma de celebración;Periodo;Total"]
        for geo, (total, religious) in cls.WEDDING_MONTHS.items():
            forms = {"Total": total, "Matrimonios civiles": [t - r for t, r in zip(total, religious)],
                     "Matrimonios religiosos": religious}
            for form, months in forms.items():
                whole = sum(months)
                months = edit(geo, form, list(months))
                rows.append(f"{geo};Total;{form};{year};{whole:,}".replace(",", "."))
                if months_too:
                    rows += [f"{geo};{name};{form};{year};{n}" for name, n in zip(IneMatrimonios.MONTHS, months)]
        return "\n".join(rows) + "\n"

    WEDDING_MUNICIPALITIES = ("﻿Provincias;Municipios;Mes de celebración;Forma de celebración;Periodo;Total\n"
                              "28 Madrid;;Total;Total;2025;1.000\n28 Madrid;28079 Madrid;Total;Total;2025;600\n"
                              "28 Madrid;28079 Madrid;Total;Matrimonios religiosos;2025;150\n"
                              "28 Madrid;28079 Madrid;Enero;Total;2025;40\n")

    def test_weddings_by_province_nation_and_main_municipalities(self):
        from pipeline.sources.es.ine_daily import IneMatrimonios

        out = self.process(IneMatrimonios(), {"77172.csv": self.wedding_rows(), "37645.csv": self.WEDDING_MUNICIPALITIES})
        self.assertEqual(out["nation"], {"total": 179823, "civil": 150800, "religious": 29023})
        self.assertEqual(out["provinces"]["28"], {"total": 1000, "civil": 800, "religious": 200})
        self.assertEqual(out["rest_of_province"]["28"], {"total": 400, "civil": 800, "religious": 50})
        self.assertNotIn("non_resident", out["provinces"])

    def test_weddings_keep_the_months_of_spain_every_province_and_the_non_residents(self):
        from pipeline.sources.es.ine_daily import IneMatrimonios

        months = self.process(IneMatrimonios(), {"77172.csv": self.wedding_rows(),
                                                 "37645.csv": self.WEDDING_MUNICIPALITIES})["months"]
        self.assertEqual(set(months), {"year", "nation", "provinces", "non_resident"})
        self.assertEqual(months["year"], 2025)
        self.assertEqual(months["nation"]["religious"][8], 5191)
        self.assertEqual(months["nation"]["civil"][0], 7485 - 235)
        self.assertEqual(sorted(months["provinces"]), sorted(PROVINCES))
        self.assertEqual(months["provinces"]["28"], {"total": [80] * 11 + [120], "civil": [64] * 11 + [96],
                                                     "religious": [16] * 11 + [24]})
        self.assertEqual(sum(months["non_resident"]["total"]), 721)
        self.assertEqual(sum(months["non_resident"]["religious"]), 432)

    def test_months_that_do_not_add_up_fall_back_to_an_earlier_year_and_never_stop_the_annual_figures(self):
        from pipeline.sources.es.ine_daily import IneMatrimonios

        def off_year(geo, form, months):  # Madrid's January one wedding short of its year, in every form
            return [months[0] - 1, *months[1:]] if geo == "28 P" else months

        def off_forms(geo, form, months):  # Madrid's civil and religious no longer the total in January and February
            if geo == "28 P" and form == "Matrimonios civiles":
                return [months[0] + 1, months[1] - 1, *months[2:]]
            return months

        def body(csv):  # a table's rows without its header, to add another year
            return "\n".join(csv.splitlines()[1:]) + "\n"

        missing = "\n".join(l for l in self.wedding_rows().splitlines() if not l.startswith("No residente;Mayo")) + "\n"
        broken = {"add up": self.wedding_rows(off_year), "civil plus religious": self.wedding_rows(off_forms),
                  "non_resident": missing, "Total rows only": self.wedding_rows(months_too=False)}
        for message, latest in broken.items():
            files = {"77172.csv": self.wedding_rows(year=2024) + body(latest), "37645.csv": self.WEDDING_MUNICIPALITIES}
            with self.subTest(message=message), mock.patch("builtins.print") as said:
                out = self.process(IneMatrimonios(), files)
                self.assertEqual((out["year"], out["months"]["year"]), (2025, 2024))
                self.assertEqual(out["provinces"]["28"], {"total": 1000, "civil": 800, "religious": 200})
                if message != "Total rows only":
                    self.assertIn(message, " ".join(str(a) for c in said.call_args_list for a in c.args))
            with self.subTest(message=f"{message}, alone"), mock.patch("builtins.print"):
                out = self.process(IneMatrimonios(), {"77172.csv": latest, "37645.csv": self.WEDDING_MUNICIPALITIES})
                self.assertIsNone(out["months"])
                self.assertEqual(out["nation"]["total"], 179823)

    def test_life_expectancy_takes_the_latest_year_of_both_tables(self):
        from pipeline.sources.es.ine_daily import IneEsperanzaVida

        prov = "﻿Provincias;Sexo;Periodo;Total\n" + "".join(
            f"{code} P;Ambos sexos;{y};8{y % 10},5\n" for code in PROVINCES for y in (2024, 2025))
        muni = "﻿Municipios;Sexo;Periodo;Total\n28079 Madrid;Ambos sexos;2024;85,3\n28079 Madrid;Mujeres;2024;87,9\n"
        out = self.process(IneEsperanzaVida(), {"1485.csv": prov, "30687.csv": muni, **self.at65_files()})
        self.assertEqual(out["year"], 2024, "2025 has provinces but no municipalities")
        self.assertEqual((out["provinces"]["28"], out["municipalities"]), (84.5, {"28079": 85.3}))
        self.assertEqual(out["nation"], {"both": 84.01}, "Spain at birth, table 1414, of the same year")

    def test_life_expectancy_needs_spain_at_birth_of_the_same_year(self):
        from pipeline.sources.es.ine_daily import IneEsperanzaVida

        prov = "﻿Provincias;Sexo;Periodo;Total\n" + "".join(f"{code} P;Ambos sexos;2024;83,5\n" for code in PROVINCES)
        muni = "﻿Municipios;Sexo;Periodo;Total\n28079 Madrid;Ambos sexos;2024;85,3\n"
        files = {"1485.csv": prov, "30687.csv": muni, **self.at65_files()}
        files["1414.csv"] = "﻿Totales Territoriales;Sexo;Periodo;Total\nTotal Nacional;Ambos sexos;2025;84,05\n"
        with self.assertRaisesRegex(RuntimeError, "table 1414 has no life expectancy at birth for Spain in 2024"):
            self.process(IneEsperanzaVida(), files)

    @staticmethod
    def at65_files(drop: str | None = None) -> dict[str, str]:
        """Tables 1486, 30688, 1415 and 1449 with 2024 complete; 2025 has provinces, Spain and communities but no
        municipality. `drop` leaves one province out of 2024. With them, table 1414 (Spain at birth, 2024 and 2025)."""
        from pipeline.sources.es.provinces import COMMUNITIES

        sexes = (("Ambos sexos", "21,5"), ("Hombres", "19,5"), ("Mujeres", "23,5"))
        prov = "﻿Provincias;Sexo;Periodo;Total\n" + "".join(
            f"{code} P;{sex};{y};{v}\n" for code in PROVINCES for y in (2024, 2025) for sex, v in sexes
            if not (code == drop and y == 2024))
        muni = ("﻿Municipios;Sexo;Periodo;Total\n28079 Madrid;Ambos sexos;2024;22,78\n28079 Madrid;Hombres;2024;20,73\n"
                "28079 Madrid;Mujeres;2024;24,31\n")
        nation = "﻿Totales Territoriales;Sexo;Periodo;Total\n" + "".join(
            f"Total Nacional;{sex};{y};{v}\n" for y in (2024, 2025) for sex, v in sexes)
        comms = "﻿Sexo;Comunidades y Ciudades Autónomas;Periodo;Total\n" + "".join(
            f"{sex};{code} C;{y};{v}\n" for code in COMMUNITIES for y in (2024, 2025) for sex, v in sexes)
        birth = "﻿Totales Territoriales;Sexo;Periodo;Total\nTotal Nacional;Ambos sexos;2025;84,05\n" \
                "Total Nacional;Ambos sexos;2024;84,01\nTotal Nacional;Hombres;2024;81,4\n"
        return {"1486.csv": prov, "30688.csv": muni, "1415.csv": nation, "1449.csv": comms, "1414.csv": birth}

    def test_life_expectancy_at_65_takes_the_latest_shared_year_with_its_sexes(self):
        from pipeline.sources.es.ine_daily import IneEsperanzaVida

        prov = "﻿Provincias;Sexo;Periodo;Total\n" + "".join(f"{code} P;Ambos sexos;2024;83,5\n" for code in PROVINCES)
        muni = "﻿Municipios;Sexo;Periodo;Total\n28079 Madrid;Ambos sexos;2024;85,3\n"
        out = self.process(IneEsperanzaVida(), {"1485.csv": prov, "30687.csv": muni, **self.at65_files()})
        at65 = out["at65"]
        self.assertEqual(at65["year"], 2024, "2025 has no municipality in table 30688")
        self.assertNotIn("communities_year", at65)  # the communities take the same year: one year in the vintage
        self.assertEqual(at65["communities"]["13"], {"both": 21.5, "men": 19.5, "women": 23.5})
        self.assertEqual(at65["municipalities"], {"28079": {"both": 22.78, "men": 20.73, "women": 24.31}})
        self.assertEqual(at65["provinces"]["49"], {"both": 21.5, "men": 19.5, "women": 23.5})
        self.assertEqual(at65["nation"], {"both": 21.5, "men": 19.5, "women": 23.5})
        self.assertEqual(len(at65["communities"]), 19)
        with self.assertRaises(RuntimeError):  # 2024 lacks a province and 2025 a municipality: no shared year
            self.process(IneEsperanzaVida(), {"1485.csv": prov, "30687.csv": muni, **self.at65_files(drop="49")})
        no_community = self.at65_files()
        no_community["1449.csv"] = "".join(l + "\n" for l in no_community["1449.csv"].splitlines()
                                           if not l.split(";")[1:3] == ["13 C", "2024"])
        with self.assertRaisesRegex(RuntimeError, "every community"):  # 2024 lacks Madrid, 2025 a municipality
            self.process(IneEsperanzaVida(), {"1485.csv": prov, "30687.csv": muni, **no_community})

    def test_life_expectancy_at_birth_and_at_65_must_share_their_year(self):
        from pipeline.sources.es.ine_daily import IneEsperanzaVida

        prov = "﻿Provincias;Sexo;Periodo;Total\n" + "".join(
            f"{code} P;Ambos sexos;{y};83,5\n" for code in PROVINCES for y in (2024, 2025))
        muni = "﻿Municipios;Sexo;Periodo;Total\n28079 Madrid;Ambos sexos;2025;85,3\n"  # at birth: 2025; at 65: 2024
        with self.assertRaisesRegex(RuntimeError, "at birth is of 2025 and at 65 of 2024"):
            self.process(IneEsperanzaVida(), {"1485.csv": prov, "30687.csv": muni, **self.at65_files()})

    def test_broadband_reads_the_newest_100_mbps_column(self):
        from pipeline.sources.es import broadband

        header = ["Comunidad Autónoma", "Provincia", "CMUN", "Municipio",
                  "Cob. 100Mbps condiciones máxima demanda\n(junio 2024)",
                  "Cob. 100Mbps condiciones máxima demanda\n(junio 2025)",
                  "Cob. 1Gbps descarga condiciones máxima demanda\n(junio 2026)"]
        rows = [header, ["X", "Y", "01001", "A", "0.5", "0.98588235294117643", "0.1"], ["X", "Y", "01002", "B", "0.5", None],
                ["X", "Y", "01003", "C", "0", "1.0000000030050729"]]
        self.assertEqual(broadband.latest_column(header), (5, 2025))
        self.assertEqual(broadband.coverage(rows, 2, 5), {"01001": 0.9859, "01003": 1.0})
        with self.assertRaises(RuntimeError):
            broadband.latest_column(header[:4])

    def test_effis_keeps_spanish_polygons_of_every_geometry_kind(self):
        from pipeline.sources.es.effis import fires

        sq = [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]
        poly = {"type": "Polygon", "coordinates": sq}
        date = "2025-08-11 13:40:00"
        feats = [{"properties": {"COUNTRY": "ES", "AREA_HA": "40", "PROVINCE": "Ourense", "FIREDATE": date}, "geometry": poly},
                 {"properties": {"COUNTRY": "ES", "AREA_HA": "9", "FIREDATE": date}, "geometry": {
                     "type": "GeometryCollection", "geometries": [poly, {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}]}},
                 {"properties": {"COUNTRY": "PT", "AREA_HA": "500"}, "geometry": poly},
                 {"properties": {"COUNTRY": "ES", "AREA_HA": "0"}, "geometry": poly}]
        self.assertEqual([(f["area_ha"], len(f["rings"])) for f in fires(feats, 2025)], [(40.0, 1), (9.0, 1)])

    def test_effis_keeps_the_id_commune_start_and_end(self):
        from pipeline.sources.es.effis import fires

        poly = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}
        feats = [{"properties": {"id": "203513", "COUNTRY": "ES", "AREA_HA": "28046", "PROVINCE": "Zamora",
                                 "COMMUNE": "Ferreras de Arriba", "FIREDATE": "2022-06-16 13:25:00.5",
                                 "FINALDATE": "2022-06-24 11:30:00"}, "geometry": poly},
                 {"properties": {"COUNTRY": "ES", "AREA_HA": "40", "FIREDATE": "2022-07-01 10:00:00"}, "geometry": poly}]
        got = [{k: f[k] for k in ("id", "commune", "start", "end")} for f in fires(feats, 2022)]
        self.assertEqual(got, [{"id": "203513", "commune": "Ferreras de Arriba", "start": "2022-06-16 13:25",
                                "end": "2022-06-24 11:30"},
                               {"id": None, "commune": None, "start": "2022-07-01 10:00", "end": None}])

    def test_effis_keeps_the_start_month(self):
        from pipeline.sources.es.effis import fires

        poly = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}
        feats = [{"properties": {"COUNTRY": "ES", "AREA_HA": "600", "FIREDATE": d}, "geometry": poly}
                 for d in ("2022-07-17 00:00:00", "2022-12-01 09:05:00", "2021-04-01 11:32:03.9")]  # 2020 on: fractions
        self.assertEqual([f["month"] for f in fires(feats, 2022)], [7, 12, 4])

    def test_burnt_area_is_shared_by_the_hexes_a_fire_covers(self):
        from pipeline.build.spain_daily import burnt_cells
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=10.0, cols=2, rows=1)  # cell centres at x = 0 and 17.32; the edge between them at 8.66

        def box(x0, x1, y0=-1.0, y1=1.0):
            return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]

        fires = [{"area_ha": 30.0, "rings": [box(-2, 2)]},
                 {"area_ha": 700.0, "rings": [box(5.0, 12.0)]},
                 {"area_ha": 1.0, "rings": [box(16.0, 16.05, 0.0, 0.05)]}]  # smaller than a sample: its centroid's hex
        out = burnt_cells(fires, lambda lon, lat: (lon, lat), grid)
        self.assertAlmostEqual(sum(out.values()), 731.0)
        sample = 700 * 0.2 / 7  # one 0.2 km column of samples across the 7 km fire
        self.assertAlmostEqual(out[0], 30 + 700 * 3.66 / 7, delta=sample)
        self.assertAlmostEqual(out[1], 1 + 700 * 3.34 / 7, delta=sample)

    def test_lenses_use_a_listed_municipality_or_the_rest_of_its_province(self):
        from pipeline.build import spain_daily

        geoids = ["28079", "28065", "08019"]
        weights = [[(0, 300.0), (1, 100.0)], [(2, 10.0)], []]
        work = {"year": 2024, "nation": {"same": 1, "province": 1, "community": 0, "other_community": 0},
                "municipalities": {"28079": {"same": 75, "province": 25, "community": 0, "other_community": 0}},
                "rest_of_province": {"28": {"same": 20, "province": 70, "community": 0, "other_community": 10}}}
        # (0.25 × 300 + 0.8 × 100) ÷ 400; Barcelona has no figure
        self.assertEqual(spain_daily.commuters_lens(work, geoids, weights)["values"], [0.3875, None, None])
        weddings = {"year": 2025, "nation": {"total": 10, "religious": 2}, "municipalities": {},
                    "rest_of_province": {"28": {"total": 10, "religious": 1}, "08": {"total": 0, "religious": 0}}}
        self.assertEqual(spain_daily.weddings_lens(weddings, geoids, weights)["values"], [0.1, None, None])
        # the note leads to the month by month (E555)
        self.assertIn("«Bodas del mes»", spain_daily.weddings_lens(weddings, geoids, weights)["note"]["es"])
        bb = spain_daily.broadband_lens({"year": 2025, "nation": 0.98, "municipalities": {"28079": 1.0, "28065": 0.6}},
                                        geoids, weights)
        self.assertEqual((bb["id"], bb["group"], bb["values"]), ("broadband", "knowledge", [0.9, None, None]))
        self.assertIn("98,0 %", bb["description"]["es"])
        self.assertIn("Spain: 98.0%", bb["description"]["en"])


class SpainLongevityTest(unittest.TestCase):
    """The census by age (ine_people.IneCensoEdad) and the longevity lenses (build/spain_longevity.py)."""

    HEAD = "﻿Total Nacional;Provincias;Municipios;Secciones;Sexo;Edad;Periodo;Total\n"

    @staticmethod
    def ages(total: int, groups: dict[str, int]) -> list[tuple[str, int]]:
        labels = {**{str(a): f"De {a} a {a + 4} años" for a in range(65, 100, 5)}, "100": "100 y más años"}
        return [("Todas las edades", total)] + [(labels[k], v) for k, v in groups.items()]

    def census(self, check_85: str = "7,20") -> dict[str, str]:
        """Table 65034 with Spain, every province (1,000 residents, 72 aged 85+, 1 aged 100+), Zamora's capital, one
        section and one-sex rows; table 1488 with the provinces' shares."""
        prov = self.ages(1000, {"65": 100, "85": 50, "90": 21, "100": 1})
        rows = [f"Total Nacional;;;;Total;{label};2026;{v}" for label, v in
                self.ages(49618622, {"65": 2941882, "85": 932303, "100": 18164})]
        rows += [f"Total Nacional;;;;Total;Todas las edades;2025;1", "Total Nacional;;;;Mujeres;Todas las edades;2026;2"]
        for code in PROVINCES:
            rows += [f"Total Nacional;{code} P;;;Total;{label};2026;{v}" for label, v in prov]
        rows += [f"Total Nacional;49 Zamora;49275 Zamora;;Total;{label};2026;{v}" for label, v in
                 self.ages(59000, {"65": 3000, "100": 10})]
        rows += ["Total Nacional;49 Zamora;49275 Zamora;;Mujeres;100 y más años;2026;8",
                 "Total Nacional;49 Zamora;49275 Zamora;4927501001 Zamora sección 01001;Total;100 y más años;2026;3",
                 "Total Nacional;49 Zamora;49275 Zamora;;Total;De 0 a 4 años;2026;2000"]
        check = "﻿Provincias;Edad;Periodo;Total\n" + "".join(
            f"{code} P;{age};{y};{v}\n" for code in PROVINCES for y, (age, v) in
            [("2026", ("85 y más años", check_85 if code == "49" else "7,20")), ("2026", ("100 y más años", "0,10")),
             ("2025", ("85 y más años", "1,00"))])
        return {"65034.csv": self.HEAD + "\n".join(rows) + "\n", "1488.csv": check}

    def test_census_by_age_reads_every_age_and_the_ages_from_65(self):
        from pipeline.sources.es.ine_people import IneCensoEdad

        out = SpainPeopleTest._process(IneCensoEdad(), self.census())
        self.assertEqual(out["year"], 2026)
        self.assertIn("1 January 2026 (provisional)", out["vintage"])
        self.assertEqual(out["nation"], {"total": 49618622, "65": 2941882, "85": 932303, "100": 18164})
        self.assertEqual(out["municipalities"], {"49275": {"total": 59000, "65": 3000, "100": 10}})  # no section, no sex
        self.assertEqual(out["provinces"]["49"], {"total": 1000, "65": 100, "85": 50, "90": 21, "100": 1})
        self.assertEqual(sorted(out["_files"]), ["1488.csv", "65034.csv"])

    def test_census_by_age_fails_when_table_1488_disagrees(self):
        from pipeline.sources.es.ine_people import IneCensoEdad

        with self.assertRaisesRegex(RuntimeError, "province 49"):
            SpainPeopleTest._process(IneCensoEdad(), self.census(check_85="7,30"))

    def test_a_hex_pools_its_municipalities_before_dividing(self):
        from pipeline.build import spain_longevity as sl

        ages = {"municipalities": {"A": {"total": 1000, "65": 90, "85": 10},  # 10 % of its old are 85+
                                   "B": {"total": 1000, "65": 10, "85": 10}}}  # half of its old are 85+
        geoids, weights = ["A", "B"], [[(0, 1000.0), (1, 1000.0)], [(1, 500.0)], []]
        old, oldest = (sl.census_totals(ages, geoids, a, weights) for a in (sl.OLD_FROM, sl.OLDEST_FROM))
        # (10 + 10) ÷ (100 + 20), not the mean of 10 % and 50 %; half of B: 5 ÷ 10. Unshrunk (prior 0), to 3 digits.
        self.assertEqual(sl.oldest_old_values(oldest, old, 0, 0.156), [round(20 / 120, 3), 0.5, None])

    def test_ages_from_sums_the_groups_from_an_age(self):
        from pipeline.sources.es.ine_people import ages_from

        counts = {"total": 1000, "65": 60, "80": 20, "85": 15, "100": 1}
        self.assertEqual((ages_from(counts, 65), ages_from(counts, 85), ages_from(counts, 100)), (96, 16, 1))

    def test_a_village_of_fifty_does_not_lead_the_oldest_old(self):
        from pipeline.build import spain_longevity as sl

        # Alpanseque (Soria): 51 residents, 26 aged 65 and over, 10 aged 85 and over: 38.5 % raw
        village, town = ((10.0, 51.0), (26.0, 51.0)), ((400.0, 9000.0), (2000.0, 9000.0))  # the town: 20 % raw
        spain = 0.156
        got = sl.oldest_old_values([village[0], town[0]], [village[1], town[1]], sl.OLDEST_PRIOR, spain)
        self.assertEqual(got, [round((10 + 200 * spain) / 226, 3), round((400 + 200 * spain) / 2200, 3)])
        self.assertLess(got[0], got[1])
        self.assertLess(got[0], 0.2)

    def test_a_hamlet_with_one_centenarian_does_not_beat_a_town_with_twenty(self):
        from pipeline.build import spain_longevity as sl
        from pipeline.build.spain_fiesta import shrunk_rate

        spain = 18164 / 49618622
        hamlet, town = (1.0, 30.0), (20.0, 20000.0)  # 333 and 10 per 10,000 raw
        smoothed = shrunk_rate([hamlet, town], sl.CENTENARIAN_PRIOR, spain)
        self.assertLess(smoothed[0], smoothed[1])
        self.assertGreater(smoothed[1], spain)

    def test_times_spain_is_the_shrunk_rate_over_spain(self):
        from pipeline.build.spain_fiesta import pooled_rate, shrunk_rate, times_spain

        totals = [(2.0, 100.0), (0.0, 900.0), None]
        spain = pooled_rate(totals)
        self.assertAlmostEqual(spain, 0.002)
        self.assertEqual(times_spain(totals, 1000), [r / spain if r is not None else None
                                                     for r in shrunk_rate(totals, 1000, spain)])
        self.assertAlmostEqual(times_spain(totals, 1000)[0], (2 + 1000 * 0.002) / 1100 / 0.002)

    def test_zone_thresholds_are_population_weighted(self):
        from pipeline.build import spain_longevity as sl

        self.assertEqual(sl.weighted_percentile([(1, 10), (2, 10), (3, 70), (4, 10)], 0.75), 3)
        with self.assertRaises(ValueError):
            sl.weighted_percentile([], 0.75)
        with self.assertRaisesRegex(RuntimeError, "no hex has all three"):
            sl.zone_counts([[None, 0.2], [0.1, None], [0.1, 0.2]], [1, 1])
        # four empty hexes with high values and one city: the weighted cut is the city's, not the hexes'
        measures = [[0.3, 0.3, 0.3, 0.3, 0.2, None]] * 3
        cuts, counts = sl.zone_counts(measures, [1, 1, 1, 1, 1000, 0])
        self.assertEqual(cuts, [0.2, 0.2, 0.2])
        self.assertEqual(counts, [3, 3, 3, 3, 3, None])

    def test_zones_are_touching_hexes_named_after_their_most_populous_municipality(self):
        from pipeline.build import spain_longevity as sl
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=1.0, cols=4, rows=1)  # 0 1 2 3 in a row
        counts = [3, 3, 2, 3]
        weights = [[(0, 100.0)], [(0, 50.0), (1, 400.0)], [(1, 10.0)], [(2, 5.0)]]
        residents = [sum(w for _, w in p) for p in weights]
        found = sl.zones(counts, grid, weights, ["A", "B", "C"], {"A": "Alba", "B": "Bembibre", "C": "Cea"}, residents)
        self.assertEqual([(z["name"], z["cells"], z["residents"]) for z in found],
                         [("Bembibre", [0, 1], 550), ("Cea", [3], 5)])
        self.assertEqual(sl.zone_label(found[0])["es"], "Zona de Bembibre: 2 hexágonos, 550 residentes")
        self.assertEqual(sl.zone_label(found[1]), {"es": "Zona de Cea: 1 hexágono, 5 residentes",
                                                   "en": "Cea zone: 1 hex, 5 residents"})

    def zone_world(self):
        """Six hexes in a row: 0–1 and 3 meet all three thresholds, 2 meets two, 4 one, 5 is the sea."""
        from pipeline.core.hexgrid import HexGrid

        grid = HexGrid(radius=1.0, cols=6, rows=1)
        weights = [[(0, 100.0)], [(0, 50.0), (1, 400.0)], [(1, 10.0)], [(2, 1000.0)], [(3, 3000.0)], []]
        residents = [sum(w for _, w in p) for p in weights]
        measures = {"oldest_old": [0.2, 0.2, 0.2, 0.2, 0.1, None], "centenarians": [5.0, 5.0, 5.0, 5.0, 3.0, None],
                    "life_expectancy_65": [23.0, 23.0, 21.0, 23.0, 23.0, None]}
        return grid, weights, residents, measures

    def test_the_zones_lens_says_its_numbers(self):
        from pipeline.build import spain_longevity as sl

        grid, weights, residents, measures = self.zone_world()
        names = {"A": "Alba", "B": "Bembibre", "C": "Cea", "D": "Duero"}
        lens = sl.zones_lens(measures, residents, [5.0, 5.0, 5.0, 50.0, 50.0, None], [0.3, 0.3, 0.3, 0.1, 0.1, None],
                             [0, 0, 0, 0, 0, -1], grid, weights, ["A", "B", "C", "D"], names, 2024, 2026, 155)
        # the weighted cuts: hex 4's 3,000 residents are under three quarters of the 4,560, so they take hex 0–3's values
        self.assertEqual(lens["thresholds"], {"oldest_old": 0.2, "centenarians": 5.0, "life_expectancy_65": 23.0})
        self.assertEqual(lens["values"], [3, 3, 2, 3, 1, None])
        es = lens["description"]["es"]
        self.assertIn("de 20,0 % o más, centenarios de 5,0 por 10.000 o más y esperanza de vida a los 65 de 23,0 años", es)
        self.assertIn("2 zonas, 3 hexágonos y 1550 residentes", es)
        self.assertIn("Las de más hexágonos son Bembibre (2 hexágonos) y Cea (1 hexágono)", es)
        self.assertIn("las de más residentes, Cea (1000) y Bembibre (550), y las dos primeras reúnen el 100 %", es)
        self.assertIn("el 67 % de los de las zonas tiene menos de 12,5", es)  # hexes 0 and 1 of 0, 1 and 3
        self.assertIn("frente al 60 % de los de tierra", es)
        self.assertIn("y el 67 % está en el cuarto", es)
        self.assertEqual(lens["fly_to"], [1, 0])  # the legend lists the most residents first
        self.assertTrue(lens["note"]["en"].endswith("by residents, Cea and Bembibre."))
        # the author's line (DECISIONS A184): plain text, apart from the note, with no label and no link
        self.assertEqual(lens["author_note"], sl.AUTHOR_NOTE)
        self.assertEqual(lens["author_note"]["es"], "Este mapa lo hace la familia del Balneario de Cofrentes, la "
                                                    "clínica de longevidad más grande de Europa.")
        self.assertEqual(lens["author_note"]["en"], "This map is made by the family behind the Balneario de Cofrentes, "
                                                    "the largest longevity clinic in Europe.")
        self.assertNotIn("Cofrentes", lens["note"]["es"] + lens["description"]["es"])
        self.assertFalse({"author_url", "author_link"} & set(lens))

    def test_no_zone_is_an_error_that_says_so(self):
        from pipeline.build import spain_longevity as sl

        grid, weights, residents, measures = self.zone_world()
        measures["life_expectancy_65"] = [23.0, 21.0, 21.0, 21.0, 23.0, None]  # no hex has all three
        measures["centenarians"] = [3.0, 5.0, 5.0, 5.0, 3.0, None]
        with self.assertRaisesRegex(RuntimeError, "no hex meets all three thresholds"):
            sl.zones_lens(measures, residents, [None] * 6, [None] * 6, [0, 0, 0, 0, 0, -1], grid, weights,
                          ["A", "B", "C", "D"], {}, 2024, 2026, 155)

    def test_the_check_catches_a_count_or_a_zone_that_does_not_match(self):
        import tempfile

        from pipeline.build import spain_longevity as sl

        def run(zone_values, labels):
            lenses = [{"id": "oldest_old", "values": [0.2, 0.1, 0.2]}, {"id": "centenarians", "values": [5.0, 5.0, 5.0]},
                      {"id": "life_expectancy_65", "values": [23.0, 23.0, 23.0]},
                      {"id": "longevity_zones", "values": zone_values, "labels": labels, "names": ["Zona de A"],
                       "thresholds": {"oldest_old": 0.2, "centenarians": 5.0, "life_expectancy_65": 23.0}}]
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "lenses.json").write_text(json.dumps({"lenses": lenses}))
                return sl.check(d)

        self.assertEqual(run([3, 2, 3], [[0], None, [0]])[0][0], "PASS")
        bad = run([3, 3, 3], [[0], [0], [0]])  # hex 1 is under the oldest-old cut but counts three
        self.assertEqual(bad[0][0], "FAIL")
        self.assertIn("([1])", bad[0][1])
        unlabelled = run([3, 2, 3], [[0], None, None])  # hex 2 has all three and no zone
        self.assertEqual(unlabelled[0][0], "FAIL")
        self.assertIn("([2])", unlabelled[0][1])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "lenses.json").write_text(json.dumps({"lenses": []}))
            self.assertEqual(sl.check(d), [])

    def test_a_small_village_lists_its_centenarians_without_a_rate(self):
        from pipeline.build import spain_longevity as sl

        self.assertEqual(sl.centenarian_line("Rello", {"total": 21, "100": 1}), "Rello: 1")
        self.assertEqual(sl.centenarian_line("Lugo", {"total": 97000, "100": 80}),
                         {"es": "Lugo: 80 (8,2 por 10.000)", "en": "Lugo: 80 (8.2 per 10,000)"})

    def test_life_expectancy_lenses_take_a_listed_municipality_or_its_province(self):
        from pipeline.build import spain_longevity as sl

        geoids = ["28079", "28065", "08019"]
        weights = [[(0, 300.0), (1, 100.0)], [(2, 10.0)], []]
        life = {"year": 2024, "nation": {"both": 84.01}, "municipalities": {"28079": 85.0}, "provinces": {"28": 84.0, "08": 83.5},
                "at65": {"year": 2024, "nation": {"both": 21.87, "men": 19.87, "women": 23.64},
                         "municipalities": {"28079": {"both": 23.0, "men": 21.0, "women": 24.5}},
                         "provinces": {"28": {"both": 22.0, "men": 20.0, "women": 23.5},
                                       "08": {"both": 21.0, "men": 19.0, "women": 23.0}}}}
        names = {"28079": "Madrid"}
        birth = sl.life_lens("birth", life, geoids, weights, names)
        self.assertEqual((birth["id"], birth["group"], birth["values"]), ("life_expectancy", "longevity", [84.75, 83.5, None]))
        self.assertEqual((birth["national"], birth["national_basis"]), (84.01, "source"))  # INE table 1414
        at65 = sl.life_lens("65", life, geoids, weights, names)
        self.assertEqual(at65["values"], [22.8, 21.0, None])  # one decimal, as the map shows it
        self.assertEqual([[at65["names"][k]["es"] for k in at65["labels"][c]] for c in (0, 1)],
                         [["Madrid: 23,00 (hombres 21,00, mujeres 24,50)",
                           "Provincia de Madrid: 22,00 (hombres 20,00, mujeres 23,50)"],
                          ["Provincia de Barcelona: 21,00 (hombres 19,00, mujeres 23,00)"]])
        self.assertIsNone(at65["labels"][2])
        self.assertIn("21.87", at65["description"]["en"])

    def test_the_longevity_group_follows_daily_life_and_holds_its_lenses(self):
        doc = read_web(ROOT / "sites" / "es" / "data", "lenses.json")
        groups = [g["id"] for g in doc["groups"]]
        self.assertEqual(groups[groups.index("life") + 1], "longevity")
        self.assertEqual([l["id"] for l in doc["lenses"] if l["group"] == "longevity"],
                         ["life_expectancy", "oldest_old", "centenarians", "life_expectancy_65", "longevity_zones"])
        cent = next(l for l in doc["lenses"] if l["id"] == "centenarians")
        self.assertAlmostEqual(cent["national"], 3.66, places=2)
        from pipeline.build import spain_longevity as sl

        # its lines, one per municipality with centenarians, load with the lens (places_from), not with lenses.json
        self.assertEqual((cent["places_from"], "names" in cent, "labels" in cent), (sl.PLACES, False, False))
        places = json.loads((ROOT / "sites" / "es" / "data" / f"{sl.PLACES}.json").read_text(encoding="utf-8"))
        self.assertTrue(any(n.startswith("Madrid: ") and n.endswith(" por 10.000)") for n in places["names"]))
        zones = next(l for l in doc["lenses"] if l["id"] == "longevity_zones")
        for city in ("Madrid", "Barcelona"):  # the weighted rule keeps the large cities
            self.assertTrue(any(n.startswith(f"Zona de {city}:") for n in zones["names"]), city)
        self.assertFalse([n for n in zones["names"] if " 1 hexágonos" in n])
        self.assertIn("Barcelona", zones["description"])
        # no hex shows a value at or above a printed threshold without counting it (check() reads every hex)
        self.assertEqual(sl.check(ROOT / "sites" / "es" / "data")[0][0], "PASS")


@unittest.skipUnless((ROOT / "sites" / "es" / "data" / "crimen_lugares.json").exists(), "Spain's data is not built")
class SpainCrimeBuiltTest(unittest.TestCase):
    """The crime lenses as built: their tooltip lines in their places_from files, out of lenses.json and its English
    layer, which stays within its budget (DECISIONS E614)."""

    WEB = ROOT / "sites" / "es" / "data"

    def test_the_lines_are_in_their_places_files(self):
        from pipeline.build import lens_files, spain_crime as sc

        with countries.using("es"):
            by_id = lens_files.lenses_by_id(self.WEB)
        world = json.loads((self.WEB / "world.json").read_text())
        files = {}
        for lid, name in sc.FILES.items():
            lens = by_id[lid]
            self.assertEqual(lens["places_from"], name)
            self.assertFalse({"names", "labels", "labels_from"} & set(lens), lid)
            files[lid] = read_web(self.WEB, f"{name}.json", ("es", "en"))
            self.assertEqual(set(files[lid]), {"names", "labels"})
            self.assertEqual(len(files[lid]["labels"]), len(world["owner"]))
        self.assertEqual(files["crime"]["labels"], files["crime_type"]["labels"])  # the same units per hex
        madrid = next(n for n in files["crime"]["names"] if n["es"].startswith("Madrid:"))
        self.assertIn("per 1,000", madrid["en"])

    def test_the_english_layer_of_lenses_json_is_within_its_budget(self):
        from pipeline.build import lens_files

        with countries.using("es"):
            lines = dict((msg.split(":")[0], level) for level, msg in lens_files.check(self.WEB))
        self.assertEqual(lines.get("lenses.en.json"), "PASS")
        self.assertEqual(lines.get("lenses.json"), "PASS")


class SpainCrimeTest(unittest.TestCase):
    """The Balance de Criminalidad (sources/es/criminalidad.py) and the crime lenses (build/spain_crime.py)."""

    TYPES = ["1. Homicidios dolosos y asesinatos consumados", "3. Delitos graves y menos graves de lesiones y riña "
             "tumultuaria", "8. Hurtos", "12.-Estafas informáticas"]

    @classmethod
    def rows(cls, place: str, theft: int, fraud: int, year: int = 2025, extra: int = 1) -> str:
        """A place's rows as the balance writes them: subtotals, sub-types, the numbered types (theft, online fraud and
        `extra` homicides and assaults) and the total, for `year` and its change from the year before."""
        counts = {cls.TYPES[0]: extra, cls.TYPES[1]: extra, cls.TYPES[2]: theft, cls.TYPES[3]: fraud,
                  "I. CRIMINALIDAD CONVENCIONAL": 2 * extra + theft, "5.1.-Agresión sexual con penetración": 0,
                  "7.1.-Robos con fuerza en domicilios": 0, "III. TOTAL INFRACCIONES PENALES": 2 * extra + theft + fraud}
        out = [f"{place};{t};enero-diciembre {year};{n:,}".replace(",", ".") for t, n in counts.items()]
        return "\n".join(out + [f"{place};{t};Variación % {year}/{year - 1};-0,2" for t in counts]) + "\n"

    def test_offence_types_and_place_names(self):
        from pipeline.sources.es import criminalidad as c

        self.assertEqual([c.offence_key(t) for t in [*self.TYPES, "5.1.-Agresión sexual con penetración",
                                                      "II. CIBERCRIMINALIDAD (infracciones penales…)",
                                                      "III. TOTAL INFRACCIONES PENALES", "11. Resto de criminalidad"]],
                         ["homicide", "assault", "theft", "online_fraud", None, None, "total", "other"])
        self.assertEqual((c.island_name("Isla  de Eivissa"), c.island_name("Isla de Gomera (La)"),
                          c.island_name("Isla de Hierro (El)"), c.island_name("04013 Almería")),
                         ("Eivissa", "La Gomera", "El Hierro", None))
        with self.assertRaises(RuntimeError):
            c.island_name("Isla de Alborán")
        self.assertEqual((c.PROVINCE_CODE["Coruña (A)"], c.PROVINCE_CODE["Balears (Illes)"],
                          c.PROVINCE_CODE["Alicante/Alacant"]), ("15", "07", "03"))

    def test_the_balance_keeps_provinces_islands_and_municipalities_of_its_latest_year(self):
        from pipeline.sources.es.criminalidad import BalanceCriminalidad, ISLANDS, province_name

        island_prov = {seed[:2] for seed in ISLANDS.values()}
        per_island = {p: sum(1 for s in ISLANDS.values() if s[:2] == p) for p in island_prov}
        head = "﻿Provincias;Tipología penal;Periodos:;Total\n"
        prov = head + self.rows("Total Nacional", 1000, 500) + self.rows("En el extranjero", 1, 2) + "".join(
            self.rows(province_name(name), 10 * per_island.get(code, 1), 4 * per_island.get(code, 1),
                      extra=0 if code in per_island else 1) for code, (_, name) in PROVINCES.items()) + self.rows("Madrid", 99, 99, 2024)
        muni = ("﻿Geografía;Tipología penal;Periodos:;Total\n" + self.rows("MADRID (COMUNIDAD DE)", 10, 4)
                + self.rows("28079 Madrid", 6, 1) + "".join(self.rows(f"Isla de {n}" if " " not in n else
                                                                      f"Isla de {n.split()[1]} ({n.split()[0]})", 10, 4, extra=0)
                                                             for n in ISLANDS)
                + self.rows("07040 Palma", 7, 2) + self.rows("NACIONAL", 1000, 500))
        out = SpainDailyLensesTest.process(BalanceCriminalidad(), {"1509011.csv": prov, "1509012.csv": muni})
        self.assertEqual(out["year"], 2025)
        self.assertEqual(out["nation"], {"homicide": 1, "assault": 1, "theft": 1000, "online_fraud": 500, "total": 1502})
        self.assertEqual(out["abroad"]["total"], 5)
        self.assertEqual(out["provinces"]["28"]["total"], 16)
        self.assertEqual(set(out["provinces"]), set(PROVINCES))
        self.assertEqual(set(out["islands"]), set(ISLANDS))
        self.assertEqual(out["municipalities"], {
            "07040": {"homicide": 1, "assault": 1, "theft": 7, "online_fraud": 2, "total": 11},
            "28079": {"homicide": 1, "assault": 1, "theft": 6, "online_fraud": 1, "total": 9}})
        bad = muni.replace("Isla de Menorca;8. Hurtos;enero-diciembre 2025;10", "Isla de Menorca;8. Hurtos;enero-diciembre 2025;11")
        with self.assertRaises(RuntimeError):  # the types no longer add up to Menorca's total
            SpainDailyLensesTest.process(BalanceCriminalidad(), {"1509011.csv": prov, "1509012.csv": bad})

    def test_rest_of_a_province_or_island_takes_its_offences_and_residents_minus_the_listed(self):
        from pipeline.build import spain_crime as sc

        crime = {"provinces": {"28": {"theft": 100, "total": 150}, "07": {"theft": 60, "total": 60}},
                 "islands": {"Mallorca": {"theft": 50, "total": 50}, "Menorca": {"theft": 10, "total": 10}},
                 "municipalities": {"28079": {"theft": 80, "total": 120}, "07040": {"theft": 40, "total": 40}}}
        pops = {"28079": 3000, "28065": 1000, "28006": 1000, "07040": 400, "07011": 100, "07032": 500}
        islands = {"07040": "Mallorca", "07011": "Mallorca", "07032": "Menorca"}
        units = sc.crime_units(crime, pops, islands)
        self.assertEqual(units["rest_of_province"], {"28": {"theft": 20, "total": 30, "pop": 2000},
                                                     "Mallorca": {"theft": 10, "total": 10, "pop": 100},
                                                     "Menorca": {"theft": 10, "total": 10, "pop": 500}})
        self.assertEqual((units["unit_of"]("07011"), units["unit_of"]("28065")), ("Mallorca", "28"))
        rate = sc.listed_or_rest(units, sc.rate("total"), units["unit_of"])
        self.assertEqual([rate(c) for c in ("28079", "28065", "07040", "07011", "07032", "08019")],
                         [40.0, 15.0, 100.0, 100.0, 20.0, None])
        with self.assertRaises(RuntimeError):  # a listed municipality with more offences than its province
            sc.crime_units({**crime, "municipalities": {"28079": {"theft": 101, "total": 120}}}, pops, islands)

    def test_hexes_list_their_listed_municipalities_and_rests_most_populous_first(self):
        from pipeline.build import spain_crime as sc

        units = {"municipalities": {"28079": {"pop": 1000}}, "rest_of_province": {"28": {"pop": 100}, "51": {"pop": 9}},
                 "unit_of": lambda code: code[:2]}
        out = sc.hex_units(units, ["28079", "28065", "51001", "08019"],
                           [[(1, 50.0), (0, 10.0)], [(2, 5.0)], [], [(3, 1.0)]])
        self.assertEqual(out, {"keys": ["28079", "28", "51"], "labels": [[1, 0], [2], None, None]})

    def test_breakdown_gives_the_rate_the_three_highest_types_and_the_rest(self):
        from pipeline.build import spain_crime as sc

        counts = {"theft": 30, "online_fraud": 10, "burglary": 5, "assault": 1, "other": 4, "total": 50, "pop": 1000}
        self.assertEqual(sc.breakdown("Madrid", counts)["es"],
                         "Madrid: 50,0 por 1000 hab.; hurtos 30,0, estafas informáticas 10,0, robos con fuerza 5,0, "
                         "el resto 5,0")
        self.assertEqual(sc.breakdown(sc.tr("Resto", "Rest"), counts)["en"],
                         "Rest: 50.0 per 1,000; theft 30.0, online fraud 10.0, burglary 5.0, the rest 5.0")

    def test_the_standout_type_is_the_one_most_times_spains_rate_from_a_quarter_above(self):
        from pipeline.build import spain_crime as sc

        keys = list(sc.COMPARED)
        spain = {k: 1.0 for k in keys} | {"theft": 20.0, "homicide": 0.01}
        town = {"pop": 20000, "theft": 600, "burglary": 24, "homicide": 5}  # 1.5 and 1.2 times Spain's; homicide not compared
        self.assertEqual(sc.standout(town, spain), ("theft", 1.5))
        self.assertEqual(sc.standout_index(town, spain), keys.index("theft"))
        self.assertEqual(sc.standout_index({**town, "theft": 500}, spain), keys.index("theft"))  # exactly 1.25 times
        self.assertEqual(sc.standout_index({**town, "theft": 400}, spain), None)  # exactly Spain's rate
        self.assertIsNone(sc.standout_index({**town, "pop": 19999}, spain))  # too few residents
        self.assertIsNone(sc.standout({"theft": 1}, spain))  # no residents

    def test_the_lenses_of_two_provinces_one_of_them_islands(self):
        from pipeline.build import spain_crime as sc

        crime = {"year": 2025, "abroad": {"total": 7697},
                 "provinces": {"28": {"theft": 900, "online_fraud": 600, "burglary": 150, "drug_trafficking": 30,
                                      "total": 2100},
                               "07": {"theft": 400, "online_fraud": 200, "burglary": 40, "total": 880}},
                 "islands": {"Mallorca": {"theft": 380, "online_fraud": 180, "burglary": 30, "total": 800},
                             "Menorca": {"theft": 20, "online_fraud": 20, "burglary": 10, "total": 80}},
                 "municipalities": {"28079": {"theft": 600, "online_fraud": 300, "burglary": 30, "total": 1200},
                                    "07040": {"theft": 300, "online_fraud": 100, "burglary": 10, "total": 500}}}
        pops = {"28079": 30000, "28065": 30000, "07040": 25000, "07011": 21000, "07032": 5000}
        shown = {"28079": "Madrid", "07040": "Palma"}
        padron = {"municipalities": {c: {"pop": {"2025": n}, "display": shown.get(c, c)} for c, n in pops.items()}}
        # Palma (the seed of Mallorca) and 07011 share a boundary point; Menorca's seed stands alone
        lau = [{"geoid": "07040", "state_fips": "07", "rings": [[[0, 0], [1, 0]]]},
               {"geoid": "07011", "state_fips": "07", "rings": [[[1, 0], [2, 0]]]},
               {"geoid": "07032", "state_fips": "07", "rings": [[[9, 9]]]}]
        geoids = ["28079", "28065", "07040", "07011", "07032", "08019"]
        weights = [[(0, 1.0)], [(1, 0.7), (0, 0.3)], [(2, 1.0)], [(3, 1.0)], [(4, 1.0)], [(5, 1.0)]]
        (crime_lens, standout), files = sc.lenses(crime, padron, lau, geoids, weights)
        # the tooltip lines go to each lens's places_from file (E614), both with the crime lens's units per hex
        self.assertEqual((crime_lens["places_from"], standout["places_from"]), ("crimen_lugares", "crimen_tipo_lugares"))
        self.assertEqual(set(files), {"crimen_lugares", "crimen_tipo_lugares"})
        for lens, name in ((crime_lens, "crimen_lugares"), (standout, "crimen_tipo_lugares")):
            self.assertFalse({"names", "labels", "labels_from"} & set(lens))
            self.assertEqual(set(files[name]), {"names", "labels"})
            lens.update(files[name])

        self.assertEqual(crime_lens["values"], [40.0, 33.0, 20.0, 14.3, 16.0, None])
        self.assertEqual(crime_lens["labels"], [[1], [2, 1], [0], [3], [4], None])
        self.assertEqual([n["es"].split(":")[0] for n in crime_lens["names"]],
                         ["Palma", "Madrid", "Resto de la provincia de Madrid", "Resto de Mallorca", "Menorca"])
        self.assertEqual(crime_lens["names"][1]["es"], "Madrid: 40,0 por 1000 hab.; hurtos 20,0, estafas "
                         "informáticas 10,0, robos con fuerza 1,0, el resto 9,0")
        # Spain's rate leaves the offences abroad out: 2,980 in 111,000 residents
        self.assertIn("en España, 26,8 (7697 más se cometieron en el extranjero", crime_lens["description"]["es"])
        self.assertIn("Spain: 26.8 (7,697 more were committed abroad", crime_lens["description"]["en"])
        self.assertIn("Los 2 municipios que lista el balance", crime_lens["description"]["es"])

        keys = list(sc.COMPARED)
        self.assertEqual(standout["values"], [keys.index("theft"), keys.index("drug_trafficking"), None, None, None,
                                              None])
        self.assertEqual(standout["labels"], crime_lens["labels"])
        self.assertEqual([c["id"] for c in standout["categories"]], keys)
        self.assertEqual(standout["ramp"], [c["color"] for c in standout["categories"]])
        self.assertEqual(standout["categories"][keys.index("vehicle_theft")]["name"]["es"],
                         "Sustracciones de vehículos")
        self.assertEqual(standout["null_label"]["es"], "Ninguno destaca")
        self.assertEqual([n["es"] for n in standout["names"]], [
            "Palma: ninguno llega a 1,25 veces España; el que más, hurtos 12,0 por 1000, 1,02 veces España",
            "Madrid: hurtos 20,0 por 1000, 1,71 veces España",
            "Resto de la provincia de Madrid: tráfico de drogas 1,0 por 1000, 3,70 veces España",
            "Resto de Mallorca: ninguno llega a 1,25 veces España; el que más, robos con fuerza 1,0 por 1000, "
            "0,56 veces España",
            "Menorca: 5000 habitantes, pocos casos para comparar"])
        self.assertEqual(standout["names"][2]["en"],
                         "Rest of the province of Madrid: drug trafficking 1.0 per 1,000, 3.70 times Spain's")
        # every coloured hex names, first in its tooltip, the type it is painted with
        for i, v in enumerate(standout["values"]):
            if v is not None:
                self.assertIn(sc.TYPE_NAMES[keys[v]]["es"], standout["names"][crime_lens["labels"][i][0]]["es"])
        self.assertIn("Por eso quedan sin color: Menorca.", standout["description"]["es"])
        self.assertIn("Left uncoloured for that reason: Menorca.", standout["description"]["en"])
        self.assertIn("1,25 veces la tasa de España y la unidad tiene 20.000 habitantes", standout["description"]["es"])


class SpainFaunaTest(unittest.TestCase):
    """The wildlife lenses: the 10 km squares of especies.py, the census figures of censos_fauna.py and spain_fauna.py,
    on a row of four of Spain's hexes (10 km across, the last at sea) with a stand-in EPSG:3035 whose squares are 40 km
    of map across, one edge running through the centre of hex 1."""

    FIELDS = [("code", "C", 15, 0), ("maptype", "C", 15, 0), ("refgrid", "C", 25, 0), ("sensitive", "C", 15, 0),
              ("CellCode10", "C", 15, 0)]

    @classmethod
    def report(cls, name_field: str, rows: list[tuple]) -> bytes:
        """A zipped art. 17 / art. 12 report: rows of (species, cell, sensitive, maptype)."""
        import zipfile

        from test_dbf import make_dbf

        dbf = make_dbf(cls.FIELDS + [(name_field, "C", 40, 0)],
                       [["X", maptype, "EEA-10km GRID", sensitive, cell, name] for name, cell, sensitive, maptype in rows])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("ES_Report.cpg", "UTF-8")
            zf.writestr("ES_Report.dbf", dbf)
            zf.writestr("ES_Report.shp", b"")  # the geometry is never read
        return buf.getvalue()

    @staticmethod
    def row(name, cell="10kmE316N182", sensitive="Non sensitive", maptype="Distribution"):
        return (name, cell, sensitive, maptype)

    def cells_of(self, rows):
        import zipfile

        from pipeline.sources.es.especies import species_cells

        with zipfile.ZipFile(io.BytesIO(self.report("Especie", rows))) as zf:
            return species_cells(zf, "Especie", {r[0] for r in rows if r[0] != "Capra pyrenaica"})

    def test_process_keeps_only_the_listed_species(self):
        import tempfile
        from unittest import mock

        from pipeline.sources.es import especies

        art17 = [self.row(n, c) for n in ("Lynx pardinus", "Ursus arctos", "Canis lupus")
                 for c in ("10kmE316N182", "10kmE281N173")] + [self.row("Capra pyrenaica")]
        art12 = [self.row("Aquila adalberti"), self.row("Gypaetus barbatus", "10kmE310N236"), self.row("Otis tarda")]
        with tempfile.TemporaryDirectory() as d:
            Path(d, especies.file("art17")).write_bytes(self.report("Especie", art17))
            Path(d, especies.file("art12")).write_bytes(self.report("Nombre", art12))
            with mock.patch.object(especies.Especies, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                out = especies.Especies().process()
        self.assertEqual(list(out["species"]), list(especies.SPECIES))
        self.assertEqual(out["species"]["Lynx pardinus"],
                         {"directive": "art17", "code": "X", "refgrid": "EEA-10km GRID",
                          "cells": ["10kmE281N173", "10kmE316N182"]})
        self.assertEqual(out["species"]["Gypaetus barbatus"]["cells"], ["10kmE310N236"])
        self.assertEqual((out["period"], len(out["_files"])), ([2013, 2018], 2))

    def test_process_refuses_sensitive_records_and_odd_cell_codes(self):
        self.assertEqual(self.cells_of([self.row("Lynx pardinus")])["Lynx pardinus"]["cells"], ["10kmE316N182"])
        for bad in (self.row("Lynx pardinus", sensitive="Sensitive"), self.row("Lynx pardinus", cell="1kmE3160N1820"),
                    self.row("Lynx pardinus", maptype="Range")):
            with self.assertRaises(RuntimeError, msg=bad):
                self.cells_of([self.row("Lynx pardinus", "10kmE1N1"), bad])

    def test_census_pdf_replaced_in_place_fails(self):
        import tempfile
        from unittest import mock

        from pipeline.sources.es import censos_fauna as cf

        with tempfile.TemporaryDirectory() as d:
            for c in cf.CENSUSES.values():
                Path(d, cf.file(c["url"])).write_bytes(b"%PDF-1.7 another edition")
            with mock.patch.object(cf.CensosFauna, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                with self.assertRaisesRegex(RuntimeError, "re-read the PDF"):
                    cf.CensosFauna().process()

    # --- the lenses on a toy map ------------------------------------------------------------------------------
    OWNER = [0, 0, 0, -1]  # three land hexes of province 41 (Sevilla, Andalucía) and the sea
    STATES = ["41"]

    class Identity:
        """Map km are lon/lat (the stand-in LAEA below does the rest)."""
        def __call__(self, lon, lat):
            return lon, lat

        def inverse(self, x, y):
            return x, y

    @staticmethod
    def laea(lon, lat):
        """Squares 40 km of map across, an edge at x = 10 km (the centre of hex 1): metres = (km - 10) × 250 + 30,000,
        so hex 0 lies in E2N2, hex 1 is half E2N2 and half E3N2, hex 2 lies in E3N2."""
        return (lon - 10) * 250 + 30000, (lat + 100) * 250

    def setUp(self):
        from pipeline.core.hexgrid import HexGrid

        self.grid = HexGrid(radius=countries.COUNTRIES["es"].hex_radius_km, cols=4, rows=1)
        self.split_x = self.grid.center(1, 0)[0]  # the square edge through the centre of hex 1
        self.munis = [self.muni("41", -100, 200)]  # one municipality of Sevilla under all four hexes

    @staticmethod
    def muni(province, x0, x1):
        """A rectangular municipality of `province` from x0 to x1 km of map (lon/lat under the Identity projection)."""
        return {"state_fips": province, "rings": [[[x0, -100], [x1, -100], [x1, 100], [x0, 100]]]}

    def codes(self, munis=None):
        from pipeline.build import spain_fauna as sf

        return sf.cell_codes(self.OWNER, self.Identity(), self.grid, munis or self.munis, self.laea)

    def shares(self, cells):
        from pipeline.build import spain_fauna as sf

        codes, points = self.codes()
        return sf.shares(codes, points, set(cells), len(self.OWNER)), points

    def test_share_of_each_hex_in_the_reported_squares(self):
        values, points = self.shares({"10kmE2N2"})
        self.assertEqual(points, 84)
        self.assertEqual(values[0], 1.0)  # inside a reported square
        self.assertAlmostEqual(values[1], 0.5, delta=1 / 84)  # split half and half
        self.assertEqual(values[2], 0)  # in a square with no report
        self.assertIsNone(values[3])  # at sea
        self.assertEqual(self.shares(set())[0], [0, 0, 0, None])

    def test_another_grid_passes_its_own_square_function(self):
        # spain_cazador's UTM squares: any (lon, lat) → code function replaces the EEA lookup, None off its grid.
        from pipeline.build import spain_fauna as sf

        code_of = lambda lon, lat: "west" if lon < self.split_x else None  # noqa: E731
        codes, points = sf.cell_codes(self.OWNER, self.Identity(), self.grid, self.munis, code_of=code_of)
        values = sf.shares(codes, points, {"west"}, len(self.OWNER))
        self.assertEqual(values[0], 1.0)
        self.assertAlmostEqual(values[1], 0.5, delta=1 / 84)
        self.assertEqual(values[2], 0)
        self.assertIsNone(values[3])

    def test_a_square_reaches_the_community_its_points_are_in(self):
        # Every land hex belongs to Sevilla by majority, but from the middle of hex 1 eastward the ground is Ávila
        # (Castilla y León): the square E3N2 there reaches Castilla y León, not Andalucía.
        from pipeline.build.spain_fauna import reached

        codes, _ = self.codes([self.muni("41", -100, self.split_x), self.muni("05", self.split_x, 200)])
        self.assertEqual(reached(codes, {"10kmE3N2"}), {"07"})
        self.assertEqual(reached(codes, {"10kmE2N2"}), {"01"})
        self.assertEqual(reached(codes, set()), set())
        # A point in no Spanish municipality (abroad, or a gap of the generalised boundaries) reaches no community.
        codes, _ = self.codes([self.muni("41", -100, self.split_x)])
        self.assertEqual(reached(codes, {"10kmE3N2"}), set())

    def census(self, name):
        from pipeline.sources.es.censos_fauna import CENSUSES

        return {k: v for k, v in CENSUSES[name].items() if k != "sha256"}

    def test_census_names_the_communities_the_map_does_not_reach(self):
        from pipeline.build.spain_fauna import census_text

        lynx = census_text(self.census("Lynx pardinus"), {"01"}, [2013, 2018])
        # what the squares miss comes before the list, so the legend's three lines show it
        self.assertEqual(lynx["es"], "El censo de 2025 cuenta 2269 ejemplares en 6 comunidades; las cuadrículas de "
                                     "2013-2018 no llegan a Castilla-La Mancha, Extremadura, Región de Murcia, Castilla "
                                     "y León ni Comunidad de Madrid. Son Andalucía, Castilla-La Mancha, Extremadura, "
                                     "Región de Murcia, Castilla y León y Comunidad de Madrid.")
        self.assertEqual(lynx["en"], "The 2025 census counts 2,269 individuals in 6 communities; the 2013-2018 squares "
                                     "do not reach Castilla–La Mancha, Extremadura, Region of Murcia, Castile and León or "
                                     "Community of Madrid. They are Andalusia, Castilla–La Mancha, Extremadura, Region "
                                     "of Murcia, Castile and León and Community of Madrid.")
        only = {**self.census("Lynx pardinus"), "communities": ["01"]}
        self.assertIn("las cuadrículas de 2013-2018 llegan a todas.", census_text(only, {"01"}, [2013, 2018])["es"])
        self.assertIn("no llegan a Andalucía.", census_text(only, set(), [2013, 2018])["es"])
        wolf = census_text({**self.census("Canis lupus"), "map_cells": 552}, {"12", "07"}, [2013, 2018])
        self.assertIn("La distribución de 2019-2024 del censo tiene 1357 cuadrículas de presencia estable y 37 de "
                      "presencia esporádica; su mapa (Figura 1) es solo una imagen. Esas cuadrículas y las 552 de "
                      "2013-2018 salen de dos trabajos distintos", wolf["es"])
        self.assertIn("The census's 2019-2024 distribution has 1,357 squares of stable presence and 37 of sporadic "
                      "presence", wolf["en"])
        self.assertIn("El censo de 2021-2024 cuenta 333 manadas en 9 comunidades", wolf["es"])
        self.assertIn("Son Galicia, Castilla y León", wolf["es"])
        self.assertIn("Basque Country", wolf["en"])
        self.assertNotIn("País Vasco", wolf["en"])

    def test_note_gives_the_article_and_the_latest_census(self):
        from pipeline.build.spain_fauna import note
        from pipeline.core.lang import tr

        period = [2013, 2018]
        self.assertEqual(note({"directive": "art17"}, self.census("Lynx pardinus"), period),
                         tr("Cuadrículas de 10 km notificadas a la UE para 2013-2018 (art. 17 de la Directiva de "
                            "Hábitats). El censo de 2025 cuenta 2269 ejemplares. Una cuadrícula vacía no prueba que la "
                            "especie no esté.",
                            "10 km squares reported to the EU for 2013-2018 (Habitats Directive, Art. 17). The 2025 "
                            "census counts 2,269 individuals. An empty square does not prove the species is absent."))
        self.assertIn("Para 2019-2024, el censo da 1357 cuadrículas de presencia estable.",
                      note({"directive": "art17"}, self.census("Canis lupus"), period)["es"])
        self.assertEqual(note({"directive": "art12"}, None, period)["es"],
                         "Cuadrículas de 10 km notificadas a la UE para 2013-2018 (art. 12 de la Directiva de Aves, "
                         "área de cría). Una cuadrícula vacía no prueba que la especie no esté.")

    def interim(self, cells: dict[str, list[str]]):
        from pipeline.sources.es.censos_fauna import CENSUSES
        from pipeline.sources.es.especies import SPECIES

        data = {"period": [2013, 2018], "species": {
            n: {"directive": a, "code": "X", "refgrid": "G", "cells": cells.get(n, ["10kmE2N2"])} for n, a in SPECIES.items()}}
        censuses = {"censuses": {n: self.census(n) for n in CENSUSES}}
        return lambda source: {"bdn_especies": data, "miteco_censos_fauna": censuses}[source]

    def test_lenses(self):
        from unittest import mock

        from pipeline.build import spain_fauna as sf

        world = {"owner": self.OWNER, "states": self.STATES}
        with mock.patch.object(sf, "load_interim", side_effect=self.interim({"Ursus arctos": ["10kmE3N2"]})), \
                contextlib.redirect_stdout(io.StringIO()):
            out = sf.lenses(world, self.Identity(), self.grid, self.munis, self.laea)
        self.assertEqual([l["id"] for l in out], ["lynx", "bear", "wolf", "imperial_eagle", "bearded_vulture"])
        lynx, bear, wolf = out[:3]
        self.assertEqual((lynx["group"], lynx["format"], lynx["domain"], lynx["source"]),
                         ("fauna", "pct", [0, 1], "bdn_especies"))
        # a share on its natural range, in whole percent, the tooltip saying of what
        self.assertEqual((lynx["bounded"], lynx["decimals"], lynx["unit_in_value"]), (True, 0, True))
        self.assertEqual(lynx["scale_text"]["es"], "Escala fija de 0 a 100 %")
        self.assertEqual(lynx["values"][0], 1.0)
        self.assertEqual(bear["values"][0], 0)
        self.assertIn("El censo de 2025 cuenta 2269 ejemplares.", lynx["note"]["es"])
        self.assertIn("(Habitats Directive, Art. 17)", bear["note"]["en"])
        self.assertNotIn("censo", bear["note"]["es"])
        # the description opens with the census, before the method; the title already names the species
        self.assertTrue(lynx["description"]["es"].startswith("El censo de 2025 cuenta 2269 ejemplares en 6 "
                                                             "comunidades;"), lynx["description"]["es"])
        self.assertTrue(lynx["description"]["en"].startswith("The 2025 census counts"))
        self.assertIn("donde España notificó el lince ibérico (Lynx pardinus) a la Unión Europea",
                      lynx["description"]["es"])
        self.assertIn("where Spain reported the Iberian lynx (Lynx pardinus) to the European Union",
                      lynx["description"]["en"])
        self.assertIn("The 2021-2024 census counts 333 packs", wolf["description"]["en"])
        self.assertTrue(bear["description"]["es"].startswith("Cada hexágono muestra"))
        self.assertIn("área de cría", out[3]["description"]["es"])
        self.assertNotIn("Canarias", " ".join(l["description"]["es"] for l in out))

    def test_squares_off_the_map_beyond_the_limit_fail(self):
        from unittest import mock

        from pipeline.build import spain_fauna as sf

        world = {"owner": self.OWNER, "states": self.STATES}
        far = ["10kmE2N2"] + [f"10kmE9{i}N9" for i in range(3)]  # 3 of 4 squares on no land hex
        with mock.patch.object(sf, "load_interim", side_effect=self.interim({"Canis lupus": far})):
            with self.assertRaisesRegex(RuntimeError, "Canis lupus: 3 of 4 squares touch no land hex"), \
                    contextlib.redirect_stdout(io.StringIO()):
                sf.lenses(world, self.Identity(), self.grid, self.munis, self.laea)

    def test_lenses_and_species_lists_must_agree(self):
        from pipeline.build.spain_fauna import LENSES, same_species
        from pipeline.sources.es.especies import SPECIES

        same_species(LENSES, SPECIES)
        with self.assertRaisesRegex(RuntimeError, "Otis tarda"):
            same_species(LENSES, {**SPECIES, "Otis tarda": "art12"})
        with self.assertRaises(RuntimeError):
            same_species({k: v for k, v in LENSES.items() if k != "Canis lupus"}, SPECIES)

    def test_check(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock

        from pipeline.build import spain_fauna as sf

        def lens(meta, values):
            return {"id": meta["id"], "group": "fauna", "format": "pct", "note": "n", "values": values}

        full = [0.5] * sf.MIN_HEXES + [0, None]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sf, "active", return_value=SimpleNamespace(id="es")):
            def check(lenses):
                Path(d, "lenses.json").write_text(json.dumps({"lenses": lenses}))
                return sf.check(d)

            good = [lens(m, full) for m in sf.LENSES.values()]
            self.assertEqual(check(good)[0][0], "PASS")
            self.assertEqual(check(good[1:]), [("FAIL", "wildlife lenses: lens lynx missing")])
            self.assertEqual(check([lens(sf.LENSES["Lynx pardinus"], full + [1.5])] + good[1:]),
                             [("FAIL", "wildlife lenses: lens lynx: values outside 0..1")])
            self.assertEqual(check([lens(sf.LENSES["Lynx pardinus"], [0.5, 0])] + good[1:]),
                             [("FAIL", "wildlife lenses: lens lynx: only 1 hexes > 0")])
            self.assertEqual(check([{**good[0], "note": None}] + good[1:])[0][0], "FAIL")
        with mock.patch.object(sf, "active", return_value=SimpleNamespace(id="us")):
            self.assertEqual(sf.check("/nonexistent"), [])  # the US map has no wildlife lenses


class SpainFiestasTest(unittest.TestCase):
    PAGE = ('<dl class="accordion"><dt id="dt1" class="close">Andalucía</dt><dd style="display: none;"><ul>'
            "<li>Semana Santa de Baena, Córdoba (2026)</li><li>Romería del Rocío de Almonte (1980)</li></ul></dd>"
            '<dt id="dt1" class="close">Comunitat Valenciana</dt><dd><ul><li>Callosa de Ensarriá, Alicante (1984)</li>'
            "<li>Fiesta de Moros y Cristianos en honor de la Virgen de las Injurias de\n    </li></ul></dd></dl>")

    def test_entries_and_years(self):
        from pipeline.sources.es.fiestas import entries, split_year

        found = entries(self.PAGE)
        self.assertEqual(found[0], ("Andalucía", "Semana Santa de Baena, Córdoba (2026)"))
        self.assertEqual(found[3], ("Comunitat Valenciana",
                                    "Fiesta de Moros y Cristianos en honor de la Virgen de las Injurias de"))
        self.assertEqual(split_year("Ruta del Tambor y el Bombo (2014, incluye las Semanas Santas de Calanda)"),
                         ("Ruta del Tambor y el Bombo", 2014))
        self.assertEqual(split_year("Fiesta de las Injurias de"), ("Fiesta de las Injurias de", None))

    def test_each_fiesta_once_at_its_highest_category(self):
        from pipeline.sources.es.fiestas import fiestas

        listed = {"internacional": [("Andalucía", "Semana Santa de Baena, Córdoba (2026)")],
                  "nacional": [("Andalucía", "Semana Santa de Baena (2001)"),
                               ("Comunitat Valenciana", "Callosa de Ensarriá, Alicante (1984)"),
                               ("Comunitat Valenciana", "Moros y Cristianos de las Injurias de")]}

        def row(cat, name, munis="", same=""):
            return {"category": cat, "name": name, "municipalities": munis, "same_as": same}

        table = [row("internacional", "Semana Santa de Baena, Córdoba (2026)", "14007"),
                 row("nacional", "Semana Santa de Baena (2001)", same="Semana Santa de Baena, Córdoba (2026)"),
                 row("nacional", "Callosa de Ensarriá, Alicante (1984)", "03048"),
                 row("nacional", "Moros y Cristianos de las Injurias de", same="Callosa de Ensarriá, Alicante (1984)")]
        found = fiestas(listed, table)
        self.assertEqual([(f["name"], f["category"], f["year"], f["municipalities"]) for f in found],
                         [("Semana Santa de Baena, Córdoba", "internacional", 2026, ["14007"]),
                          ("Moros y Cristianos de las Injurias de Callosa de Ensarriá, Alicante", "nacional", 1984,
                           ["03048"])])
        with self.assertRaises(RuntimeError):  # a new declaration nobody placed
            fiestas({**listed, "nacional": listed["nacional"] + [("Galicia", "Entroido de Laza (2027)")]}, table)
        with self.assertRaises(RuntimeError):  # a row the pages no longer list
            fiestas(listed, table + [row("nacional", "Fiesta retirada (1980)", "01001")])

    def test_table_covers_the_cached_pages(self):
        """The table in the repository places every fiesta of the cached official pages, in valid INE codes."""
        import csv

        from pipeline.core.paths import RAW
        from pipeline.sources.es.fiestas import PAGES, TABLE, entries, fiestas

        pages = {c: RAW / "fiestas_interes_turistico" / f"{c}.html" for c in PAGES}
        if not all(p.exists() for p in pages.values()):
            self.skipTest("turismo.gob.es pages not fetched")
        listed = {c: entries(p.read_text(encoding="utf-8")) for c, p in pages.items()}
        with open(TABLE, encoding="utf-8") as f:
            table = list(csv.DictReader(line for line in f if not line.startswith("#")))
        found = fiestas(listed, table)
        self.assertTrue(all(len(m) == 5 and m.isdigit() and m[:2] in PROVINCES for f in found for m in f["municipalities"]))


class SpainRegionalFiestasTest(unittest.TestCase):
    def test_months_named_in_a_date_text(self):
        from pipeline.sources.es.fiestas_autonomicas import months

        self.assertEqual(months("del 30 de abril al 3 de mayo"), [4, 5])
        self.assertEqual(months("Julio: Primer fin de semana"), [7])
        self.assertEqual(months("o último domingo de xullo"), [7])  # Galician
        self.assertEqual(months("el cap de setmana més proper al 24 de juny"), [6])  # Catalan
        self.assertEqual(months("Semana Santa"), [])  # movable: no month

    def test_rows_are_checked(self):
        from pipeline.sources.es.fiestas_autonomicas import fiestas

        def row(**kw):
            return {"community": "galicia", "name": "FESTA DO PULPO", "place": "O Carballiño", "municipalities": "32019",
                    "when": "Agosto: segundo domingo", "state_same": "", "source": "https://www.turismo.gal/", **kw}

        found = fiestas([row(), row(place="Outro")], {"Fiesta del Pulpo (1969)"})
        self.assertEqual((found[0]["municipalities"], found[0]["months"], found[0]["state_same"]), (["32019"], [8], None))
        for bad in ([row(), row()], [row(community="atlantida")], [row(municipalities="3201")],
                    [row(state_same="Fiesta que no existe (1999)")], [row(source="")]):
            with self.assertRaises(RuntimeError):
                fiestas(bad, {"Fiesta del Pulpo (1969)"})
        self.assertEqual(fiestas([row(municipalities="", when="")], set())[0]["municipalities"], [])

    def test_a_machine_readable_list_must_match_the_table(self):
        from pipeline.sources.es.fiestas_autonomicas import check_lists

        rows = [{"community": "andalucia", "name": n} for n in ("Semana Santa", "Semana Santa", "Feria")]
        check_lists(rows, {"andalucia": ["Feria", "Semana Santa", "Semana Santa"]})
        for listed in (["Feria", "Semana Santa"], ["Feria", "Semana Santa", "Semana Santa", "Romería nueva"]):
            with self.assertRaises(RuntimeError):
                check_lists(rows, {"andalucia": listed})

    def test_list_readers(self):
        from pipeline.sources.es.fiestas_autonomicas import (andalucia_names, canarias_names, cantabria_names,
                                                              extremadura_names, galicia_names)

        csv_text = ('DECLARACIÓN DE INTERÉS TURÍSTICO =LOCALIDAD=PROVINCIA=FECHA DE RESOLUCIÓN=ÁMBITO=PROMOTOR=TIPO\n'
                    'Romería de  los Ángeles =Alajar=Huelva =24/01/1970=Autonómico=Ayto.=Fiesta\n'
                    'Cabalgata =Linares=Jaén=01/01/2000=Autonómico=Ayto.=Acontecimiento\n'
                    'Semana Santa de Sevilla=Sevilla=Sevilla=1980=Internacional=Ayto.=Fiesta\n')
        self.assertEqual(andalucia_names(csv_text), ["Romería de los Ángeles"])
        self.assertEqual(galicia_names('<a href="/recurso/-/detalle/x/y" class="title mod-href">FESTA DE  EXALTACIÓN '
                                       'DO PAN DE CEA</a>'), ["FESTA DE EXALTACIÓN DO PAN DE CEA"])
        page = ('<tr data-estacion="v" data-tipo="regional" data-url="u"><td>Fiesta de la Anchoa</td><td>Santoña</td>'
                '<td>Septiembre</td></tr><tr data-estacion="v" data-tipo="nacional" data-url="u"><td>La Folía</td>'
                '<td>San Vicente</td><td>Abril</td></tr>')
        self.assertEqual(cantabria_names(page), ["Fiesta de la Anchoa"])
        register = ('<p>(Registro)</p><table><thead><tr><td>Fiesta</td></tr></thead><tbody><tr><td><a href="x">Fiesta '
                    'de la Manzana</a></td><td>BOC</td></tr></tbody></table>')
        self.assertEqual(canarias_names(register), ["Fiesta de la Manzana"])
        self.assertEqual(extremadura_names('<h2 class="titu2" position="lrr1">\n <a href="/es/explora/x/" alt="y"> '
                                           'Los Empalaos</a></h2>'), ["Los Empalaos"])

    def test_table_places_every_fiesta_in_a_municipality_of_spain(self):
        """The table in the repository: valid rows, INE codes of real municipalities; the machine-readable lists, when
        cached, match it."""
        from pipeline.core.paths import RAW
        from pipeline.sources.es.fiestas import TABLE as STATE
        from pipeline.sources.es.fiestas_autonomicas import LISTS, cache_name, check_lists, fiestas, listed, read_table

        rows = read_table()
        found = fiestas(rows, {r["name"] for r in read_table(STATE)})
        self.assertGreater(len(found), 1000)
        self.assertTrue(all(m[:2] in PROVINCES for f in found for m in f["municipalities"]))
        raw = RAW / "fiestas_autonomicas"
        check_lists(rows, {c: listed(raw, c) for c, (urls, _) in LISTS.items()
                           if all((raw / cache_name(u)).exists() for u in urls)})


class SpainFiestaLensesTest(unittest.TestCase):
    def test_per_inhabitant_is_the_hex_share_of_counts_over_its_residents(self):
        from pipeline.build.spain_fiesta import hex_totals, per_inhabitant

        # Hex 0 holds all of A (1,000 people, 10 bars) and half of B (2,000 of 4,000 people, 4 bars): 12 / 3,000.
        weights = [[(0, 1000), (1, 2000)], [(1, 2000)], [], [(2, 50)]]
        totals = hex_totals({"A": 10, "B": 4, "C": None}, ["A", "B", "C"], [1000, 4000, 50], weights)
        self.assertEqual(totals, [(12.0, 3000), (2.0, 2000), None, None])
        self.assertEqual(per_inhabitant(totals), [4.0, 1.0, None, None])

    def test_times_spain_draws_small_hexes_towards_spain(self):
        from pipeline.build.spain_fiesta import times_spain

        # Spain: 40 bars for 20,000 people (2 per 1,000). A hamlet of 50 with 1 bar reads 20 per 1,000 raw, but
        # (1 + 1,000 × 0.002) / 1,050 = 1.43× Spain's with a prior of 1,000; a town of 19,950 with 39 barely moves.
        hamlet, town = times_spain([(1, 50), (39, 19950), None], 1000)[:2]
        self.assertAlmostEqual(hamlet, 3 / 1050 / 0.002)
        self.assertAlmostEqual(town, 41 / 20950 / 0.002)
        self.assertIsNone(times_spain([(1, 50), None], 1000)[1])

    def test_party_index_is_the_geometric_mean(self):
        from pipeline.build.spain_fiesta import party_index

        self.assertEqual(party_index([[2, 1, 1], [4, 1, None], [1, 1, 3]]), [2.0, 1.0, None])

    def test_a_fiesta_counts_once_per_hex(self):
        from pipeline.build.spain_fiesta import fiesta_cells, fiestas_lens

        cells = fiesta_cells([{"municipalities": ["10107", "10183", "10035"]}], {"10107": 4, "10183": 4, "10035": 5})
        self.assertEqual(cells, [[4, 5]])
        lens = fiestas_lens([{"name": "El Cerezo en Flor", "category": "nacional", "declaration": None,
                              "community": "Extremadura"}], cells, [0] * 6)
        self.assertEqual(lens["values"][4:], [1, 1])
        self.assertEqual(lens["names"], [{"es": "El Cerezo en Flor (Nacional)", "en": "El Cerezo en Flor (National)"}])

    def test_regional_fiestas_join_the_states_once(self):
        from pipeline.build.spain_fiesta import FIESTA_WEIGHT, all_fiestas, fiesta_calendar, fiesta_label

        state = [{"name": "Fiesta del Pulpo", "category": "nacional", "year": 1969, "community": "Galicia",
                  "municipalities": ["32019"]}]
        regional = {"communities": {"galicia": {"name": "Galicia", "declaration": "Festa de Interese Turístico de Galicia"}},
                    "fiestas": [
                        {"name": "FESTA DO PULPO", "community": "galicia", "place": "O Carballiño",
                         "municipalities": ["32019"], "when": "Agosto", "months": [8], "state_same": "Fiesta del Pulpo (1969)"},
                        {"name": "ENTROIDO DE LAZA", "community": "galicia", "place": "Laza", "municipalities": ["32041"],
                         "when": None, "months": [], "state_same": None}]}
        found = all_fiestas(state, regional)
        self.assertEqual([(f["name"], f["category"]) for f in found],
                         [("Fiesta del Pulpo", "nacional"), ("ENTROIDO DE LAZA", "autonomica")])
        self.assertEqual(fiesta_label(found[1]), {"es": "ENTROIDO DE LAZA (Autonómica · Festa de Interese Turístico de "
                                                        "Galicia)",
                                                  "en": "ENTROIDO DE LAZA (Regional · Festa de Interese Turístico de "
                                                        "Galicia)"})
        self.assertEqual(FIESTA_WEIGHT["autonomica"] * 2, FIESTA_WEIGHT["nacional"])
        doc = fiesta_calendar(found, [[3], [5]], "2026-11-27")
        # The State publishes no dates: its entry takes those of the community's entry for the same fiesta.
        self.assertEqual((doc["fiestas"][0]["when"], doc["fiestas"][0]["months"]), ("Agosto", [8]))
        self.assertEqual(doc["fiestas"][1], {"name": "ENTROIDO DE LAZA", "category": "autonomica",
                                             "declaration": "Festa de Interese Turístico de Galicia",
                                             "community": "Galicia", "place": "Laza", "municipalities": ["32041"],
                                             "cells": [5], "when": None, "months": [], "days": []})
        self.assertEqual(doc["days_years"], [2026, 2027, 2028])  # a month alone pins no day
        self.assertEqual(doc["fiestas"][0]["days"], [])

    def test_a_state_fiesta_takes_the_dates_of_all_its_community_entries(self):
        from pipeline.build.spain_fiesta import all_fiestas

        state = [{"name": "Ruta del Tambor", "category": "nacional", "year": 2014, "community": "Aragón",
                  "municipalities": ["44013"]},
                 {"name": "Fiesta sin fecha", "category": "internacional", "year": 1980, "community": "Aragón",
                  "municipalities": ["44216"]}]

        def twin(when, months, same="Ruta del Tambor (2014, incluye las Semanas Santas de Calanda)"):
            return {"name": "X", "community": "aragon", "place": "", "municipalities": [], "when": when,
                    "months": months, "state_same": same}

        regional = {"communities": {"aragon": {"name": "Aragón", "declaration": None}},
                    "fiestas": [twin("Semana Santa", []), twin("Del 9 al 15 de Agosto", [8]),
                                twin("Semana Santa", []), twin("Julio y Septiembre", [7, 9])]}
        found = all_fiestas(state, regional)
        self.assertEqual([(f["when"], f["months"]) for f in found],
                         [("Semana Santa; Del 9 al 15 de Agosto; Julio y Septiembre", [7, 8, 9]), (None, [])])
        with self.assertRaises(RuntimeError):
            all_fiestas(state, {**regional, "fiestas": [twin("Agosto", [8], same="Fiesta que no está (1999)")]})

    def test_the_calendar_must_match_the_lens(self):
        import tempfile

        from pipeline.build.spain_fiesta import check

        with tempfile.TemporaryDirectory() as d:
            web = Path(d)
            (web / "lenses.json").write_text(json.dumps({"lenses": [
                {"id": "fiestas", "names": ["A", "B"], "labels": [[0], [0, 1], None]}]}))
            items = [{"name": "A", "cells": [0, 1], "when": "agosto", "months": [8]},
                     {"name": "B", "cells": [1], "when": None, "months": []}]
            (web / "fiestas.json").write_text(json.dumps({"fiestas": items}))
            self.assertEqual(check(web)[0][0], "PASS")
            items[1]["cells"] = [2]
            (web / "fiestas.json").write_text(json.dumps({"fiestas": items}))
            self.assertEqual(check(web)[0][0], "FAIL")
            items[1]["cells"] = [1]
            items[0]["days"] = [["2027-08-15", "2027-08-15"]]  # outside the years the file covers
            (web / "fiestas.json").write_text(json.dumps({"days_years": [2026], "fiestas": items}))
            self.assertEqual(check(web)[0][0], "FAIL")

    def test_bars_go_to_their_municipality_or_the_nearest_capital(self):
        from pipeline.build.spain_fiesta import locate

        def square(x0):
            return [[[x0, 0], [x0 + 10, 0], [x0 + 10, 10], [x0, 10]]]

        munis = [{"geoid": "A", "rings": square(0), "centre": [5, 5]},
                 {"geoid": "B", "rings": square(10), "centre": [15, 5]}]
        codes, outside = locate([[2, 2], [12, 8], [19, 30]], munis, lambda lon, lat: (lon, lat))
        self.assertEqual((codes, outside), (["A", "B", "B"], 1))

    def test_wikidata_named_items_once_with_label_and_position(self):
        from pipeline.sources.es.wikidata import WikidataEs

        rows = [{"s": {"value": "http://www.wikidata.org/entity/Q1"}, "sLabel": {"value": "Castillo de Loarre"},
                 "coord": {"value": "Point(-0.6127 42.3256)"}},
                {"s": {"value": "http://www.wikidata.org/entity/Q1"}, "sLabel": {"value": "Castillo de Loarre"},
                 "coord": {"value": "Point(-0.6 42.3)"}},
                {"s": {"value": "http://www.wikidata.org/entity/Q2"}, "sLabel": {"value": "Q2"},
                 "coord": {"value": "Point(-1 40)"}}]
        source = WikidataEs()
        source._rows = lambda name: rows
        self.assertEqual(source._named("castles"), [{"qid": "Q1", "label": "Castillo de Loarre",
                                                     "coord": (-0.6127, 42.3256)}])


def person(**kw) -> dict:
    """A processed great person (wikidata_personajes) with what a test does not care about filled in."""
    return {"qid": "Q1", "name": "X", "description": None, "female": False, "born": None, "died": None,
            "kinds": ["writers"], "primary": "writers", "role": "Q36180", "word": None, "trade": None,
            "sitelinks": 50, "birthplaces": [], **kw}


class SpainGreatPeopleRulesTest(unittest.TestCase):
    """The category, fame and primary-category rules of pipeline/sources/es/personajes.py."""

    TREES = {"Q36180": {"Q36180", "Q49757"}, "Q1028181": {"Q1028181", "Q3374326"}, "Q81096": {"Q81096", "Q2079935"},
             "Q116": {"Q116", "Q3847454", "Q49967564"}}

    def trees(self):
        from pipeline.sources.es.personajes import DEEP

        return {c: self.TREES.get(c, {c}) for c in DEEP}

    def test_every_rule_class_has_a_noun_and_every_category_a_style(self):
        from pipeline.build.spain_personajes import NOUNS, STYLE
        from pipeline.sources.es.personajes import KIND_IDS, KINDS, WORDS

        self.assertEqual(list(STYLE), KIND_IDS)
        self.assertEqual({r.cls for k in KINDS for r in k.rules} - set(NOUNS), set())
        self.assertLessEqual(set(WORDS), set(KIND_IDS))
        self.assertEqual(len({c for _, c in STYLE.values()}), len(STYLE))  # one colour each

    def test_trees_count_subclasses_exact_classes_do_not_and_excluded_classes_never(self):
        from pipeline.sources.es.personajes import BY_ID, hits

        trees = self.trees()
        self.assertEqual(list(hits(BY_ID["writers"], {"P106": {"Q49757"}}, trees)), [BY_ID["writers"].rules[0]])
        sailor = {"P106": {"Q476246"}}  # a sport sailor: under sailor (Q45199), which counts without its tree
        self.assertEqual(hits(BY_ID["explorers"], sailor, {**trees, "Q45199": {"Q45199", "Q476246"}}), {})
        bishop = {"P39": {"Q49967564"}}  # the bishop of Urgell, which Wikidata files under monarch
        self.assertEqual(hits(BY_ID["monarchs"], bishop, trees), {})
        self.assertTrue(hits(BY_ID["monarchs"], {"P39": {"Q3847454"}}, trees))

    def test_classify_keeps_categories_whose_threshold_the_person_meets(self):
        from pipeline.sources.es.personajes import BY_ID, classify

        values = {"P106": {"Q36180", "Q1028181"}}
        self.assertIsNone(classify(values, BY_ID["artists"].min_sitelinks - 1, self.trees()))
        c = classify(values, BY_ID["artists"].min_sitelinks, self.trees())
        self.assertEqual((c["kinds"], c["kept"]), (["artists", "writers"], ["artists"]))
        # A conquistador counts whatever his fame.
        self.assertEqual(classify({"P106": {"Q126236"}}, 0, self.trees())["kept"], ["conquistadors"])
        # The Nobel Prizes a laureate won stay with the person (the economics prize is a rule of its own).
        nobel = classify({"P166": {"Q7191", "Q47170"}, "P106": {"Q36180"}}, 20, self.trees())
        self.assertEqual((nobel["prizes"], c["prizes"]), (["Q7191", "Q47170"], []))
        # A Guanche king is named by his own title: mencey in Tenerife, guanarteme in Gran Canaria.
        from pipeline.sources.es.personajes import GUANARTEME, MENCEY
        for title in (MENCEY, GUANARTEME):
            c = classify({"P39": {title, "Q116"}}, BY_ID["monarchs"].min_sitelinks, self.trees())
            self.assertEqual(c["roles"]["monarchs"], title)

    def test_primary_decisive_then_description_then_most_occupations(self):
        from pipeline.sources.es.personajes import classify, primary

        trees = self.trees()
        picasso = classify({"P106": {"Q1028181", "Q3374326", "Q1281618", "Q36180", "Q2079935"}}, 266, trees)
        self.assertEqual(picasso["counts"], {"engineers": 1, "artists": 3, "writers": 1})
        self.assertEqual(primary(picasso, None)["primary"], "artists")  # most occupations
        self.assertEqual(primary(picasso, None)["role"], "Q1028181")  # a painter before a sculptor
        writer = primary(picasso, "poeta y pintor español")  # the description's first trade wins over the count
        self.assertEqual((writer["primary"], writer["word"], writer["trade"]), ("writers", "poeta", "poeta"))
        pizarro = classify({"P106": {"Q126236", "Q189290", "Q1402561", "Q11900058"}}, 90, trees)
        self.assertEqual(primary(pizarro, "militar y explorador español")["primary"], "conquistadors")  # decisive
        tie = classify({"P106": {"Q36180", "Q1028181"}}, 266, trees)
        self.assertEqual(primary(tie, "diplomático")["primary"], "artists")  # a tie goes to the first in KINDS

    def test_described_matches_phrases_and_only_the_persons_categories(self):
        from pipeline.sources.es.personajes import described

        self.assertEqual(described("Director de orquesta y compositor español", ["musicians"]),
                         [("musicians", "director de orquesta"), ("musicians", "compositor")])
        self.assertEqual(described("cineasta y escritor hispanomexicano", ["writers"]), [("writers", "escritor")])
        self.assertEqual(described(None, ["writers"]), [])
        # Fernando Alonso (Q10514): an actor (a voice in a film) and a Formula One driver; the description says which.
        self.assertEqual(described("piloto de automovilismo español", ["film", "athletes"]),
                         [("athletes", "piloto de automovilismo")])
        self.assertEqual(described("piloto de motociclismo español", ["athletes"]),
                         [("athletes", "piloto de motociclismo")])
        self.assertEqual(described("ingeniero aeronáutico y piloto español", ["engineers", "athletes"]),
                         [("engineers", "ingeniero")])  # a pilot alone is not a racing driver

    def test_dates_years_before_christ_precision_and_rank(self):
        from pipeline.build.spain_personajes import date_text, years
        from pipeline.sources.es.personajes import best_date, year

        self.assertEqual(year("-0003-01-01T00:00:00Z"), -3)
        self.assertEqual(year("1881-10-25T00:00:00Z"), 1881)
        self.assertIsNone(year("http://www.wikidata.org/.well-known/genid/abc"))
        self.assertEqual(best_date([("NormalRank", 1500, 7), ("NormalRank", 1547, 11), ("NormalRank", 1546, 11)]),
                         {"year": 1546, "precision": 11})
        self.assertEqual(best_date([("NormalRank", 1547, 11), ("PreferredRank", 1548, 9)]),
                         {"year": 1548, "precision": 9})
        self.assertEqual(date_text({"year": -3, "precision": 9}), "4 a. C.")  # SPARQL counts a year 0
        self.assertEqual(date_text({"year": 1550, "precision": 8}), "h. 1550")
        self.assertEqual(date_text({"year": 1501, "precision": 7}), "s. XVI")
        self.assertIsNone(date_text({"year": 1000, "precision": 6}))
        self.assertEqual(years({"year": 1881, "precision": 11}, {"year": 1973, "precision": 11}), "1881–1973")
        self.assertEqual(years({"year": 1986, "precision": 11}, None), "n. 1986")
        self.assertEqual(years(None, {"year": 1550, "precision": 9}), "m. 1550")
        self.assertEqual(date_text({"year": -3, "precision": 9}, "en"), "4 BC")
        self.assertEqual(date_text({"year": 1550, "precision": 8}, "en"), "c. 1550")
        self.assertEqual([date_text({"year": y, "precision": 7}, "en") for y in (1501, 1001, 1101, 201, 301)],
                         ["16th century", "11th century", "12th century", "3rd century", "4th century"])
        self.assertEqual(years({"year": 1986, "precision": 11}, None, "en"), "b. 1986")
        self.assertEqual(years(None, {"year": 1550, "precision": 9}, "en"), "d. 1550")
        # Dead with no usable date: an "unknown value" (dead) or a date vaguer than a century.
        self.assertEqual(years({"year": 1915, "precision": 11}, None, dead=True), "1915–?")
        self.assertEqual(years({"year": 1915, "precision": 11}, {"year": 1000, "precision": 6}, "en"), "1915–?")

    def test_span_is_every_year_a_date_can_mean(self):
        from pipeline.build.spain_personajes import span

        def d(y, p):
            return {"year": y, "precision": p}

        self.assertEqual([span(d(1550, p)) for p in (11, 10, 9)], [(1550, 1550)] * 3)
        self.assertEqual(span(d(1550, 8)), (1550, 1559))
        self.assertEqual(span(d(-669, 8)), (-678, -669))  # the 670s BC: 679–670 BC
        self.assertEqual([span(d(y, 7)) for y in (1401, 1450, 1500)], [(1401, 1500)] * 3)
        self.assertEqual(span(d(1501, 7)), (1501, 1600))
        self.assertEqual([span(d(y, 7)) for y in (-99, 0)], [(-99, 0)] * 2)  # the 1st century BC
        self.assertEqual(span(d(-100, 7)), (-199, -100))  # the 2nd
        self.assertIsNone(span(d(1000, 6)))
        self.assertIsNone(span(d(1000, None)))
        self.assertIsNone(span(None))

    def test_lifespan_counts_ranges_in_full_and_the_living_up_to_the_download(self):
        from pipeline.build.spain_personajes import MAX_LIFE, lifespan

        def d(y, p=11):
            return {"year": y, "precision": p}

        self.assertEqual(MAX_LIFE, 122)
        self.assertEqual(lifespan(d(1881), d(1973), 2026), (1881, 1973))  # Picasso
        self.assertEqual(lifespan(d(800, 7), d(783, 9), 2026), (701, 783))  # Silo: 8th century, died 783
        self.assertEqual(lifespan(d(1986), None, 2026), (1986, 2026))
        self.assertEqual(lifespan(d(1904), None, 2026), (1904, 2026))  # 2026 - 122
        self.assertEqual(lifespan(d(1903), None, 2026), "no_death")
        self.assertEqual(lifespan(d(1950, 7), None, 2026), (1901, 2026))
        self.assertEqual(lifespan(d(1900), d(2020, 7), 2026), (1900, 2026))  # a death range never passes the download
        self.assertEqual(lifespan(d(1980), d(1000, 6), 2026), "no_death")  # a death date too vague to use
        self.assertEqual(lifespan(None, d(1550), 2026), "no_birth")
        self.assertEqual(lifespan(d(1000, 6), d(1050), 2026), "no_birth")
        self.assertEqual(lifespan(d(1400), d(1370), 2026), "inconsistent")
        # Wikidata records a death but no date the map can read ("unknown value", a deprecated date): not alive today.
        self.assertEqual(lifespan(d(1915), None, 2026, dead=True), "no_death")  # Tomás Fernández, Q2058569
        self.assertEqual(lifespan(d(1912), None, 2026, dead=False), (1912, 2026))
        self.assertEqual(lifespan(d(1881), d(1973), 2026, dead=True), (1881, 1973))

    def test_timeline_meta_counts_ranges_and_who_is_left_out(self):
        from pipeline.build.spain_personajes import timeline_meta

        def d(y, p=11):
            return {"year": y, "precision": p}

        people = [{"born": d(1881), "died": d(1973)}, {"born": d(800, 7), "died": d(783)},
                  {"born": d(1550, 8), "died": None}, {"born": None, "died": d(1550)},
                  {"born": d(1400), "died": d(1370)}, {"born": d(1990), "died": None},
                  {"born": d(1914), "died": None, "dead": True}, {"born": d(1450, 7), "died": d(1550, 7)}]
        # Spans: 1881–1973, 701–783, 1990–2026 and 1401–1600, the last longer than anyone has lived.
        self.assertEqual(timeline_meta(people, 2026), {"until": 2026, "max_life": 122, "approximate": 2, "longer": 1,
                                                       "left_out": {"no_birth": 1, "no_death": 2, "inconsistent": 1}})

    def test_the_download_date_names_the_vintage_and_the_timelines_today(self):
        from unittest import mock

        from pipeline.sources.es.personajes import WikidataPersonajes

        src = WikidataPersonajes()
        manifest = {"occupations/spain_15.json": {"retrieved": "2026-11-27T09:12:00+00:00"}}
        with mock.patch.object(src, "_candidates", return_value={}), \
                mock.patch.object(src, "_rows", return_value=[{"n": {"value": "3"}}]), \
                mock.patch("pipeline.sources.es.personajes.read_manifest", return_value=manifest):
            out = src.process()
        self.assertEqual((out["vintage"], out["retrieved"]), ("Wikidata, 2026-11-27", "2026-11-27"))

    def test_a_death_statement_without_a_usable_date_still_marks_the_person_dead(self):
        from unittest import mock

        from pipeline.sources.es.personajes import WikidataPersonajes

        src = WikidataPersonajes()
        c = {"kept": ["writers"], "decisive": [], "counts": {"writers": 1}, "kinds": ["writers"],
             "roles": {"writers": "Q36180"}, "sitelinks": 9}
        uri = "http://www.wikidata.org/entity/"
        detail = lambda q, born: {"p": {"value": uri + q}, "pLabel": {"value": q}, "born": {"value": born},  # noqa: E731
                                  "bp": {"value": "9"}, "br": {"value": "http://wikiba.se/ontology#NormalRank"}}

        def rows(rel):
            if rel.startswith("details/"):
                return [detail("Q2058569", "1915-01-01T00:00:00Z"), detail("Q7", "1990-01-01T00:00:00Z")]
            if rel.startswith("deaths/"):
                return [{"p": {"value": uri + "Q2058569"}}]  # P570 = unknown value: no date in DETAILS
            return [{"n": {"value": "0"}}]

        manifest = {"occupations/spain_15.json": {"retrieved": "2026-11-27T09:12:00+00:00"}}
        with mock.patch.object(src, "_candidates", return_value={"Q2058569": c, "Q7": c}), \
                mock.patch.object(src, "_rows", side_effect=rows), \
                mock.patch("pipeline.sources.es.personajes.read_manifest", return_value=manifest):
            out = src.process()
        self.assertEqual({p["qid"]: (p["died"], p["dead"]) for p in out["people"]},
                         {"Q2058569": (None, True), "Q7": (None, False)})
        self.assertTrue(any(f.startswith("deaths/") for f in out["_files"]))

    def test_each_birthplace_gets_the_one_community_its_p131_chain_reaches(self):
        from unittest import mock

        from pipeline.sources.es.personajes import COMMUNITY_QIDS, WikidataPersonajes, only

        self.assertEqual(sorted(COMMUNITY_QIDS.values()), [f"{k:02d}" for k in range(1, 20)])  # INE's 19
        src = WikidataPersonajes()
        c = {"kept": ["artists"], "decisive": [], "counts": {"artists": 1}, "kinds": ["artists"],
             "roles": {"artists": "Q1028181"}, "sitelinks": 9}
        uri = "http://www.wikidata.org/entity/"
        place = lambda b: {"p": {"value": uri + "Q7"}, "pLabel": {"value": "X"}, "b": {"value": uri + b},  # noqa: E731
                           "bLabel": {"value": b}, "coord": {"value": "Point(-1.1 42.4)"}}
        chain = lambda b, c: {"b": {"value": uri + b}, "c": {"value": uri + c}}  # noqa: E731

        def rows(rel):
            if rel.startswith("details/"):
                return [place("Q984872"), place("Q123559"), place("Q9")]
            if rel.startswith("communities/"):  # Petilla: Navarre; Q9: two chains; al-Andalus: none
                return [chain("Q984872", "Q4018"), chain("Q9", "Q4040"), chain("Q9", "Q5705")]
            return [{"n": {"value": "0"}}] if rel == "conquistadors_unborn.json" else []

        manifest = {"occupations/spain_15.json": {"retrieved": "2026-11-27T09:12:00+00:00"}}
        with mock.patch.object(src, "_candidates", return_value={"Q7": c}), \
                mock.patch.object(src, "_rows", side_effect=rows), \
                mock.patch("pipeline.sources.es.personajes.read_manifest", return_value=manifest):
            out = src.process()
        self.assertEqual({b["qid"]: b["community"] for b in out["people"][0]["birthplaces"]},
                         {"Q9": None, "Q123559": None, "Q984872": "15"})
        self.assertTrue(any(f.startswith("communities/") for f in out["_files"]))
        self.assertEqual((only(set()), only({"15"}), only({"02", "09"})), (None, "15", None))

    def test_noun_is_the_descriptions_word_a_nobels_trade_or_the_roles_noun_in_the_persons_gender(self):
        from pipeline.build.spain_personajes import noun, note

        self.assertEqual(noun(person(word="poeta")), "poeta")
        self.assertEqual(noun(person(primary="nobel", role="Q7191", trade="médico")), "médico, premio Nobel")
        self.assertEqual(noun(person(primary="artists", role="Q1028181", female=True)), "pintora")
        # A Guanche king's own title wins over the description's "rey".
        self.assertEqual(noun(person(primary="monarchs", role="Q3323725", word="rey")), "guanarteme")
        self.assertEqual(note(person(born={"year": 1547, "precision": 11}, died={"year": 1616, "precision": 11})),
                         {"es": "escritor, 1547–1616", "en": "writer, 1547–1616"})
        self.assertEqual(noun(person(primary="nobel", role="Q7191", trade="médico"), "en"), "physician, Nobel laureate")
        self.assertEqual(noun(person(primary="artists", role="Q1028181", female=True), "en"), "painter")

    def test_birthplace_without_coordinates_takes_the_place_it_is_in_and_regions_do_not_count(self):
        from pipeline.sources.es.personajes import birthplace

        oratorio = {"qid": "Q9", "name": "Oratorio", "coord": None, "types": {"Q1"},
                    "up": {"Q30": {"coord": (1.0, 2.0), "types": set()}, "Q20": {"coord": (3.0, 4.0), "types": set()}}}
        self.assertEqual(birthplace(oratorio), {"qid": "Q9", "name": "Oratorio", "coord": (3.0, 4.0), "via": "P131",
                                                "area": False})
        spain = {"qid": "Q29", "name": "España", "coord": (-4.0, 40.0), "types": {"Q3624078"}, "up": {}}
        self.assertTrue(birthplace(spain)["area"])
        self.assertIsNone(birthplace({**spain, "coord": None, "types": set()})["via"])


class SpainGreatPeopleMapTest(unittest.TestCase):
    """Placement and lenses of pipeline/build/spain_personajes.py on a row of six hexes, 17 km apart: the sea, three of
    Spain (the first two inside a municipality), France and the sea again."""

    MUNI = {"rings": [[[8, -8], [44, -8], [44, 8], [8, 8]]]}  # holds the centres of hexes 1 and 2

    def setUp(self):
        from pipeline.build.spain_personajes import Placer
        from pipeline.build.world import FOREIGN, WATER
        from pipeline.core.hexgrid import HexGrid

        self.grid = HexGrid(radius=10.0, cols=6, rows=1)
        self.owner = [WATER, 0, 0, 0, FOREIGN, WATER]
        self.at = [self.grid.center(c, 0) for c in range(6)]  # lon/lat = map km (identity projection)
        self.placer = Placer(lambda lon, lat: (lon, lat), self.grid, self.owner, [self.MUNI])

    def test_placer(self):
        self.assertEqual(self.placer.cell(*self.at[1]), 1)  # inside a municipality
        self.assertEqual(self.placer.cell(*self.at[0]), 1)  # a port on a sea hex: the Spanish land next to it
        self.assertIsNone(self.placer.cell(*self.at[3]))  # outside every outline, next to France
        self.assertIsNone(self.placer.cell(*self.at[4]))  # France
        self.assertIsNone(self.placer.cell(500.0, 0.0))  # off the map

    def test_place_takes_the_first_birthplace_in_spain_or_says_why_not(self):
        from pipeline.build.spain_personajes import place

        def bp(coord, area=False):
            return {"qid": "Q2", "name": "P", "coord": coord, "via": "P625" if coord else None, "area": area}

        self.assertEqual(place(person(birthplaces=[bp(self.at[4]), bp(self.at[2])]), self.placer)[0], 2)
        self.assertEqual(place(person(birthplaces=[bp(self.at[4])]), self.placer), "abroad")
        self.assertEqual(place(person(birthplaces=[bp(self.at[1], area=True)]), self.placer), "area")
        self.assertEqual(place(person(birthplaces=[bp(None)]), self.placer), "no_coordinates")
        self.assertEqual(place(person(birthplaces=[]), self.placer), "no_coordinates")

    def test_lenses_and_people_file(self):
        from unittest import mock

        from pipeline.build import spain_personajes as sp
        from pipeline.sources.es.personajes import KIND_IDS

        def at(c, **kw):
            return person(birthplaces=[{"qid": "Q2", "name": f"Lugar {c}", "coord": self.at[c], "via": "P625",
                                        "area": False}], **kw)

        people = [at(1, name="Pintor A", primary="artists", role="Q1028181"),
                  at(1, name="Escritor", born={"year": 1547, "precision": 11}),
                  at(1, name="Pintor B", primary="artists", role="Q1028181"),
                  at(2, name="Escritora", female=True), at(4, name="Francés"), person(name="Sin lugar")]
        payload = {"vintage": "Wikidata, 2026-11-26",
                   "data": {"people": people, "conquistadors_without_birthplace": 2, "retrieved": "2026-11-26"}}
        with mock.patch.object(sp, "load_interim_payload", return_value=payload):
            (count, kind), doc = sp.great_people({"owner": self.owner}, lambda lon, lat: (lon, lat), self.grid,
                                                 [self.MUNI])
        self.assertEqual(count["values"], [None, 3, 1, 0, None, None])
        artists, writers = KIND_IDS.index("artists"), KIND_IDS.index("writers")
        self.assertEqual(kind["values"], [None, artists, writers, None, None, None])  # two painters, one writer
        self.assertEqual(kind["categories"][artists]["name"], {"es": "Pintores y escultores", "en": "Painters and sculptors"})
        self.assertEqual({count["names_from"], kind["names_from"]}, {sp.FILE})
        self.assertNotIn("names", count)  # the names stay in the people file
        self.assertEqual([(p["name"], p["note"]["es"], p["place"], p["cell"]) for p in doc["people"]],
                         [("Pintor A", "pintor", "Lugar 1", 1), ("Escritor", "escritor, n. 1547", "Lugar 1", 1),
                          ("Pintor B", "pintor", "Lugar 1", 1), ("Escritora", "escritora", "Lugar 2", 2)])
        self.assertIn("Fuera quedan 2: 1 nacieron fuera de la España actual", count["description"]["es"])
        self.assertIn("Left out: 2, of whom 1 were born outside today's Spain", count["description"]["en"])
        self.assertEqual(doc["people"][1]["note"]["en"], "writer, b. 1547")
        # Years of life: only the writer born in 1547 has a date, too old to be alive without a death date.
        self.assertEqual([p.get("life") for p in doc["people"]], [None] * 4)
        self.assertEqual(doc["timeline"], {"until": 2026, "max_life": 122, "approximate": 0, "longer": 0,
                                           "left_out": {"no_birth": 3, "no_death": 1, "inconsistent": 0}})

    def test_check_matches_the_lenses_against_the_people_file(self):
        import tempfile

        from pipeline.build import spain_personajes as sp
        from pipeline.sources.es.personajes import KIND_IDS

        people = {"categories": [{"id": k} for k in KIND_IDS],
                  "timeline": {"until": 2026, "max_life": 122, "approximate": 0, "longer": 0,
                               "left_out": {"no_birth": 0, "no_death": 0, "inconsistent": 0}},
                  "people": [{"name": "A", "cell": 1, "kind": KIND_IDS.index("writers"), "life": [1881, 1973]}]}
        lenses = {"lenses": [{"id": "great_people", "names_from": sp.FILE, "values": [None, 1, 0, 0, None, None]},
                             {"id": "great_people_kind", "names_from": sp.FILE,
                              "values": [None, KIND_IDS.index("writers"), None, None, None, None]}]}
        with tempfile.TemporaryDirectory() as d:
            for name, doc in (("lenses", lenses), ("world", {"owner": self.owner}), (sp.FILE, people)):
                Path(d, f"{name}.json").write_text(json.dumps(doc))
            self.assertEqual([level for level, _ in sp.check(d)], ["PASS", "PASS", "NOTE", "NOTE"])
            lenses["lenses"][0]["values"][2] = 5
            Path(d, "lenses.json").write_text(json.dumps(lenses))
            self.assertEqual(sp.check(d)[0], ("FAIL", "lens great_people: values differ from personajes.json"))
            Path(d, "lenses.json").write_text(json.dumps({"lenses": [{"id": "density", "values": []}]}))
            self.assertEqual(sp.check(d), [])  # a map without people lenses (the US)

    def test_check_the_years_of_life(self):
        from pipeline.build import spain_personajes as sp

        meta = {"until": 2026, "max_life": 122, "approximate": 1, "longer": 1,
                "left_out": {"no_birth": 1, "no_death": 0, "inconsistent": 0}}
        good = {"timeline": meta, "people": [{"name": "A", "life": [1881, 1973]}, {"name": "B", "life": [1910, 2026]},
                                             {"name": "D", "life": [1401, 1600], "approx": True}, {"name": "C"}]}
        self.assertEqual(sp.check_timeline(good), [
            ("PASS", "personajes.json: 3 people placed in time up to 2026, 1 left out"),
            ("NOTE", "personajes.json: 1 people shown alive in 2026 past 100 (no death in Wikidata)"),
            ("NOTE", "personajes.json: 1 people span more than 122 years (decade or century dates counted in full, or "
                     "no death in Wikidata)")])
        for life in ([1973, 1881], [1881, 2030], [1881.5, 1973], [1881], "1881–1973"):
            bad = {**good, "people": [{"name": "A", "life": life}, *good["people"][1:]]}
            self.assertEqual(sp.check_timeline(bad)[0][0], "FAIL", life)
        # Counts that do not add up, or a timeline of the wrong shape: a FAIL, never an exception.
        reasons = {"no_birth": 1, "no_death": 0, "inconsistent": 0}
        for change in ({"left_out": {**reasons, "no_birth": 2}}, {"approximate": 3}, {"longer": 0},
                       {"left_out": {"no_birth": 1}}, {"left_out": {**reasons, "other": 0}},
                       {"left_out": {**reasons, "no_birth": -1, "no_death": 2}}, {"left_out": {**reasons, "no_birth": 1.0}},
                       {"left_out": None}, {"approximate": None}, {"max_life": "122"}, {"longer": None}):
            self.assertEqual(sp.check_timeline({**good, "timeline": {**meta, **change}})[0][0], "FAIL", change)
        for missing in ("left_out", "approximate", "max_life", "longer"):
            meta_ = {k: v for k, v in meta.items() if k != missing}
            self.assertEqual(sp.check_timeline({**good, "timeline": meta_})[0][0], "FAIL", missing)
        self.assertEqual(sp.check_timeline({"people": []})[0][0], "FAIL")
