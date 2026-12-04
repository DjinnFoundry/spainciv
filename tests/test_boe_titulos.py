"""The BOE's noble titles source (pipeline/sources/es/boe_titulos.py): the summary extract, the completeness check, the
reading of the issuing orders in each era's wording, what is left out, and that no name gets past it. The holders in
the fixtures are invented."""

import json
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.sources.es import boe_titulos as B

SUMMARY = """<?xml version="1.0" encoding="utf-8"?>
<response><status><code>200</code><text>ok</text></status><data><sumario>
  <metadatos><publicacion>BOE</publicacion><fecha_publicacion>20260101</fecha_publicacion></metadatos>
  <diario numero="1">
    <seccion codigo="1" nombre="I. Disposiciones generales"><departamento codigo="1" nombre="MINISTERIO DE SANIDAD">
      <epigrafe nombre="Organización"><item><identificador>BOE-A-2026-1</identificador>
        <titulo>Orden SND/1/2025, por la que se regula un comité.</titulo></item></epigrafe></departamento></seccion>
    <seccion codigo="3" nombre="III. Otras disposiciones">
      <departamento codigo="2" nombre="MINISTERIO DE LA PRESIDENCIA, JUSTICIA Y RELACIONES CON LAS CORTES">
        <epigrafe nombre="Títulos nobiliarios"><item><identificador>BOE-A-2026-28</identificador><control>2025/1</control>
          <titulo>Orden PJC/1564/2025, de 22 de diciembre, por la que se manda expedir, sin perjuicio de tercero de mejor
          derecho, Real Carta de Sucesión como Condesa de las Lagunas, a favor de doña Ana Pérez Gómez.</titulo>
          <url_pdf>https://www.boe.es/x.pdf</url_pdf><url_html>https://www.boe.es/x</url_html></item></epigrafe>
        <item><identificador>BOE-A-2026-29</identificador>
          <titulo>Orden PJC/1565/2025, por la que se manda expedir Real Carta de Sucesión como Marqués de Ariza, a favor de
          don Pedro Ruiz.</titulo></item>
      </departamento></seccion>
  </diario>
</sumario></data></response>""".encode()

# Every era's wording, with invented holders: (title, [(rank, place)], kind); «con Grandeza de España» is no part of a place.
ORDERS = [
    ("Orden de 29 de diciembre de 1961 por la que se manda expedir Carta de Sucesión en el título de Conde de Foxá a "
     "favor de doña Marta Sanz.", [("conde", "Foxá")], "sucesion"),
    ("Orden de 1 de marzo de 1962 por la que se manda expedir carta de sucesión en el titulo de vizconde de Meira a "
     "favor de don Luis Gil.", [("vizconde", "Meira")], "sucesion"),
    ("Orden de 29 de diciembre de 1961 por la que se manda expedir Carta de sucesión en el título de Conde del Real, con "
     "Grandeza de España, a favor de doña Eva Mar.", [("conde", "el Real")], "sucesion"),
    ("Orden por la que se manda expedir Real Carta de Sucesión en el título de Marquesa de la Bañeza a favor de doña "
     "Rosa Pi.", [("marques", "la Bañeza")], "sucesion"),
    ("Orden de 12 de junio de 1963 por la que se manda expedir Carta de Sucesión, sin perjuicio de tercero de mejor "
     "derecho, y por cesión, en el título de Conde de San Clemente a favor de doña Clara Vidal.",
     [("conde", "San Clemente")], "cesion"),
    ("Orden JUS/1/2018, por la que se manda expedir, sin perjuicio de tercero de mejor derecho, Real Carta de Sucesión, "
     "por cesión, en el título de Barón de Bétera, a favor de don Juan Soler.", [("baron", "Bétera")], "cesion"),
    ("Orden de 13 de marzo de 1963 por la que se manda expedir Carta de Sucesión por distribución y posterior "
     "fallecimiento, en el título de Marqués de Gerona a favor de don Pere Puig.", [("marques", "Gerona")],
     "distribucion"),
    ("Orden de 29 de diciembre de 1961 por la que se manda expedir Carta de Sucesión en los títulos de Duque de "
     "Villahermosa, con Grandeza de España; Marqués de Cortes, Conde de Guara y Vizcondesa de Muruel a favor de doña "
     "Inés Lago.", [("duque", "Villahermosa"), ("marques", "Cortes"), ("conde", "Guara"),
                    ("vizconde", "Muruel")], "sucesion"),
    ("Orden PJC/2/2025, por la que se manda expedir Real Carta de Sucesión como Duquesa de Elche, con Grandeza de "
     "España, en trámite de ejecución de sentencia, a favor de doña Laura Ros.", [("duque", "Elche")], "sentencia"),
    ("Orden por la que se manda expedir Carta de Sucesión del título de Marqués de San Juan de Buenavista a favor de don "
     "Tomás Oro.", [("marques", "San Juan de Buenavista")], "sucesion"),
    ("Orden por la que se manda expedir Carta de Sucesión en el título de Señorio de Sonseca a favor de don Abel Río.",
     [("senor", "Sonseca")], "sucesion"),
    ("Orden por la que se manda expedir Real Carta de Sucesión en el título de Princesa de Asturias a favor de doña "
     "Lucía Mena.", [("principe", "Asturias")], "sucesion"),
]
# A decree that cancels a carta and issues it anew: one carta, of the title named first.
REISSUE = ("Decreto 2256/1965, por el que se revoca el de 13 de mayo de 1963 por el que se convalidó la sucesión en el "
           "título de Marqués de Fuentes a favor de doña Elena Mora; se cancela la Carta de Sucesión expedida en virtud del "
           "anterior Decreto y en trámite de ejecución de sentencia se manda expedir Carta de Sucesión en dicho título a "
           "favor de don Ramón Vela, sin perjuicio de tercero de mejor derecho.")
LEFT = [
    ("correction", "Corrección de errores de la Orden JUS/3/2019, por la que se manda expedir Real Carta de Sucesión en "
                   "el título de Conde de Cheste a favor de don Hugo Paz."),
    ("solicitud", "Resolución de la Subsecretaría por la que se hace público haber sido solicitada por don Iván Roca la "
                  "sucesión en el título de Marqués de Ariza."),
    ("rehabilitation", "Decreto 450/1962, por el que se rehabilita el título de Conde de Abásolo a favor de doña Lía Sol."),
    ("cancel", "Orden de 17 de marzo de 1962 por la que se deja sin efecto la Orden de 10 de enero de 1962 por la que se "
               "mandó expedir Carta de Sucesión en el título de Marqués de Campofranco."),
    ("cancel", "Orden de 27 de mayo de 1961 por la que se deja sin efecto la de 25 de febrero de 1957 mandando expedir "
               "Carta de Sucesión en el título de Conde del Cuadro de Alba de Tormes a favor de don José Lis."),
    ("other", "Decreto 689/1966, de 10 de marzo, sobre ejecución de sentencia en el título de Marqués de Lanzarote."),
    ("dignidad", "Orden por la que se manda expedir Real Carta de Sucesión en la dignidad nobiliaria de Grande de España, "
                 "a favor de don Jorge Lis."),
]
HOLDERS = ("Sanz", "Gil", "Mar", "Pi", "Vidal", "Soler", "Puig", "Lago", "Ros", "Oro", "Río", "Mena", "Mora", "Vela",
           "Paz", "Gal", "Cid", "Ber", "Lis")


def item(titulo: str, ident: str = "BOE-A-1962-1", fecha: str = "19620116") -> dict:
    return {"identificador": ident, "titulo": titulo, "fecha": fecha}


class SummaryTest(unittest.TestCase):
    def test_the_extract_keeps_the_title_items_with_where_they_were_published(self):
        numeros, items = B.parse_summary(SUMMARY, "20260101")
        self.assertEqual(numeros, [1])
        self.assertEqual([i["identificador"] for i in items], ["BOE-A-2026-28", "BOE-A-2026-29"])
        first, second = items
        self.assertEqual((first["fecha"], first["seccion"], first["epigrafe"]),
                         ("20260101", "III. Otras disposiciones", "Títulos nobiliarios"))
        self.assertEqual(first["departamento"], "MINISTERIO DE LA PRESIDENCIA, JUSTICIA Y RELACIONES CON LAS CORTES")
        self.assertEqual(first["url_html"], "https://www.boe.es/x")
        self.assertIsNone(second["epigrafe"])  # right under its department

    def test_another_day_or_an_error_is_not_a_summary(self):
        with self.assertRaises(ValueError):
            B.parse_summary(SUMMARY, "20260102")
        with self.assertRaises(ValueError):
            B.parse_summary(SUMMARY.replace(b"<code>200</code>", b"<code>500</code>"), "20260101")

    def test_todo_asks_again_the_failed_days_and_the_recent_ones_after_the_last_boe(self):
        days = {"20261201": {"status": 200}, "20261202": {"status": 404}, "20261130": {"status": "error"}}
        days.update({B.key(date(2026, 11, d)): {"status": 200} for d in range(1, 30)})
        days.update({B.key(date(2026, m, d)): {"status": 200} for m in range(1, 11) for d in range(1, 29)})
        got = B.todo({"days": days}, 2026, date(2026, 12, 3))
        self.assertIn(date(2026, 11, 30), got)  # failed
        self.assertIn(date(2026, 12, 2), got)  # a 404 after the last BOE, two days ago
        self.assertIn(date(2026, 12, 3), got)  # never asked
        self.assertNotIn(date(2026, 12, 1), got)
        past = {B.key(d): {"status": 200} for d in B._days(1999, date(2026, 1, 1))}
        past["19991231"] = {"status": 404}  # a finished year's last day without a BOE is not asked again
        self.assertEqual(B.todo({"days": past}, 1999, date(2026, 12, 3)), [])


class CompletenessTest(unittest.TestCase):
    def extracts(self):
        def year(y, last):
            days = {B.key(d): {"status": 200, "diarios": [k + 1]} for k, d in enumerate(B._days(y, last))}
            return {"filter": B._filter(), "days": days, "items": []}
        return {1960: year(1960, date(1960, 12, 31)), 1961: year(1961, date(1961, 1, 10))}

    def test_whole_summaries_pass_and_give_the_last_day(self):
        self.assertEqual(B.complete(self.extracts()), "1961-01-10")

    def test_a_missing_or_failed_day_fails(self):
        ex = self.extracts()
        del ex[1960]["days"]["19601001"]
        with self.assertRaisesRegex(RuntimeError, "never asked"):
            B.complete(ex)
        ex = self.extracts()
        ex[1961]["days"]["19610105"] = {"status": "error", "why": "HTTP 500"}
        with self.assertRaisesRegex(RuntimeError, "failed"):
            B.complete(ex)

    def test_a_hole_in_the_diario_numbers_fails_unless_pinned(self):
        ex = self.extracts()
        ex[1960]["days"]["19601001"] = {"status": 404}
        with self.assertRaisesRegex(RuntimeError, "diario numbers missing"):
            B.complete(ex)
        hole = next(i + 1 for i, d in enumerate(B._days(1960, date(1960, 12, 31))) if B.key(d) == "19601001")
        with mock.patch.dict(B.GAPS, {1960: {hole: "no BOE that day"}}):
            self.assertEqual(B.complete(ex), "1961-01-10")

    def test_an_extract_of_another_filter_fails(self):
        ex = self.extracts()
        ex[1960]["filter"] = {"version": 0, "regex": "x"}
        with self.assertRaisesRegex(RuntimeError, "another filter"):
            B.complete(ex)


class OrdersTest(unittest.TestCase):
    def test_every_eras_wording(self):
        for titulo, titles, kind in ORDERS:
            with self.subTest(titulo=titulo[:60]):
                self.assertEqual(B.classify(item(titulo)), "issue")
                self.assertEqual(B.titles_in(titulo), titles)
                self.assertEqual(B.kind_of(titulo), kind)

    def test_a_cancel_and_reissue_is_one_carta_of_the_title_named_first(self):
        self.assertEqual(B.classify(item(REISSUE)), "issue")
        self.assertEqual(B.titles_in(REISSUE), [("marques", "Fuentes")])
        self.assertEqual(B.kind_of(REISSUE), "sentencia")
        out = B.orders([item(REISSUE)])
        self.assertEqual(len(out["cartas"]), 1)

    def test_what_is_left_out(self):
        for what, titulo in LEFT:
            with self.subTest(what):
                self.assertEqual(B.classify(item(titulo)), what)
        out = B.orders([item(t, f"BOE-A-1962-{k}") for k, (_, t) in enumerate(LEFT)])
        self.assertEqual(out["cartas"], [])
        self.assertEqual({k: v for k, v in out["left_out"].items() if v}, Counter(what for what, _ in LEFT))

    def test_feminine_ranks_fold_to_the_masculine(self):
        self.assertEqual([B.rank_of(w) for w in ("Duquesa", "Marquesa", "marques", "Condesa", "Vizcondesa", "Baronesa",
                                                   "Señora", "Señorío", "Princesa")],
                         ["duque", "marques", "marques", "conde", "vizconde", "baron", "senor", "senor", "principe"])

    def test_no_name_reaches_the_cartas(self):
        items = [item(t, f"BOE-A-1962-{k}", f"196201{k + 10:02d}") for k, (t, _, _) in enumerate(ORDERS)]
        out = B.orders(items + [item(REISSUE, "BOE-A-1965-1")])
        text = json.dumps(out, ensure_ascii=False)
        for word in ("don ", "doña", "favor", *HOLDERS):
            self.assertNotIn(word, text)
        self.assertEqual(out["totals"], {"orders": len(ORDERS) + 1, "parsed": len(ORDERS) + 1, "overrides": 0})
        self.assertEqual(out["cartas"][0], {"fecha": "1962-01-10", "id": "BOE-A-1962-0", "rank": "conde",
                                            "place": "Foxá", "kind": "sucesion"})

    def test_an_unread_order_fails_unless_overridden(self):
        typo = "Orden por la que se manda expedir Carta de Sucesión en el título de Hervias a favor de don Iker Paz."
        lower = "Orden por la que se manda expedir Carta de Sucesión en el título de Conde bryas a favor de don Iker Paz."
        for titulo in (typo, lower):
            with self.assertRaisesRegex(RuntimeError, "BOE-A-1961-9"):
                B.orders([item(titulo, "BOE-A-1961-9")])
        with mock.patch.dict(B.OVERRIDES, {"BOE-A-1961-9": [("conde", "Hervías")]}):
            out = B.orders([item(typo, "BOE-A-1961-9")])
        self.assertEqual([(c["rank"], c["place"]) for c in out["cartas"]], [("conde", "Hervías")])
        self.assertEqual(out["totals"]["overrides"], 1)

    def test_a_holder_not_cut_off_is_unread_and_a_place_may_hold_don(self):
        glued = ("Orden por la que se manda expedir Carta de Sucesión en el título de Marqués de Monte Olivara favor de "
                 "don Iker Paz Roca.")
        fabor = "Orden por la que se manda expedir Carta de Sucesión en el título de Marqués de Cauche a fabor de doña Ana Paz."
        self.assertIsNone(B.titles_in(glued))
        self.assertEqual(B.titles_in(fabor), [("marques", "Cauche")])
        for place in ("Valencia de Don Juan", "la Fuente de Doña María", "Doña Marina"):
            titulo = f"Orden por la que se manda expedir Carta de Sucesión en el título de Conde de {place} a favor de don Iker Paz."
            self.assertEqual(B.titles_in(titulo), [("conde", place)])

    def test_a_cancelling_order_keeps_its_title_and_no_name(self):
        cancels = [t for what, t in LEFT if what == "cancel"] + [
            "Orden de 12 de diciembre de 1985 por la que se deja sin efecto la de 14 de febrero de 1923 por la que se mandó "
            "expedir Real Carta de Sucesión en el Marquesado de Mochales.",
            "Real Decreto 1172/1983, por el que se revoca el de 21 de diciembre de 1951 y se cancela la Carta de "
            "Rehabilitación en la dignidad nobiliaria de Grande de España."]
        self.assertEqual([B.title_named(t) for t in cancels],
                         [("marques", "Campofranco"), ("conde", "el Cuadro de Alba de Tormes"), ("marques", "Mochales"),
                          None])
        out = B.orders([item(t, f"BOE-A-1986-{k}", "19860120") for k, t in enumerate(cancels)])
        self.assertEqual(out["cartas"], [])
        self.assertEqual(out["left_out"]["cancel"], 4)
        self.assertEqual(out["cancellations"][1], {"fecha": "1986-01-20", "id": "BOE-A-1986-1", "rank": "conde",
                                                   "place": "el Cuadro de Alba de Tormes"})
        self.assertEqual(len(out["cancellations"]), 3)
        self.assertNotIn("Lis", json.dumps(out, ensure_ascii=False))

    def test_an_order_in_two_diarios_counts_once(self):
        titulo = ORDERS[0][0]
        self.assertEqual(len(B.orders([item(titulo), item(titulo)])["cartas"]), 1)


class LawTest(unittest.TestCase):
    def law(self, entries):
        body = "".join(f"<p>{n}. {e}</p>" for n, e in enumerate(entries, 1))
        return f"<html><p>Artículo 41. Supresión de títulos nobiliarios.</p><p>1. …</p>{body}<p>Artículo 42. Otro.</p></html>"

    def test_the_33_entries_are_found_and_the_titles_returned(self):
        entries = [e for e, _ in B.SUPRIMIDOS_LEY_20_2022]
        self.assertEqual(len(entries), 33)
        got = B.law_titles(self.law(entries))
        self.assertEqual(len(got), 31)  # two entries abolish a Grandeza and no title
        self.assertIn(["marques", "Somosierra"], got)
        self.assertIn(["conde", "Iturmendi"], got)

    def test_a_missing_entry_fails(self):
        entries = [e for e, _ in B.SUPRIMIDOS_LEY_20_2022][1:]
        with self.assertRaisesRegex(RuntimeError, "not in the cached law"):
            B.law_titles(self.law(entries))


class ProcessTest(unittest.TestCase):
    def test_process_reads_the_extracts_into_an_interim_without_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            (raw / "boe_titulos" / B.DIR).mkdir(parents=True)
            days = {B.key(d): {"status": 404} for d in B._days(1960, date(1960, 12, 31))}
            days["19601215"] = {"status": 200, "diarios": [1]}
            items = [{**item(ORDERS[0][0], "BOE-A-1960-5", "19601215"), "seccion": "III", "departamento": "J",
                      "epigrafe": None}]
            (raw / "boe_titulos" / B.year_file(1960)).write_text(json.dumps({"filter": B._filter(), "days": days,
                                                                               "items": items}))
            (raw / "boe_titulos" / B.LAW_FILE).write_text(LawTest().law([e for e, _ in B.SUPRIMIDOS_LEY_20_2022]))
            (raw / "boe_titulos" / "manifest.json").write_text(json.dumps(
                {B.year_file(1960): {"retrieved": "2026-12-03T10:00:00+00:00"}}))
            with mock.patch("pipeline.core.source.RAW", raw), mock.patch("pipeline.core.fetch.RAW", raw), \
                    mock.patch("builtins.print"):
                out = B.BoeTitulos().process()
        self.assertEqual(out["window"], {"from": "1960-09-01", "to": "1960-12-15"})
        self.assertEqual(out["retrieved"], "2026-12-03")
        self.assertEqual([(c["rank"], c["place"]) for c in out["cartas"]], [("conde", "Foxá")])
        self.assertNotIn("Sanz", json.dumps(out, ensure_ascii=False))
        self.assertEqual(len(out["suppressed"]), 31)
        self.assertEqual(out["vintage"], "BOE daily summaries, 1 September 1960 – 15 December 1960")


if __name__ == "__main__":
    unittest.main()
