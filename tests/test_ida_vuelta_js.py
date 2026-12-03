"""The day trip of «De A a B» in the browser: web/js/ext/trenCoche/idaVuelta.js on the made-up Spain of
tests/tren_fixture.py (every verdict and kind of trip, the rounded stay, the exact lines), every sentence through
game_copy.web_problems and the fold's through fold_problems, in Spanish and English. Run with node; skipped without
it."""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import tren_fixture as F
from pipeline.build import game_copy as copy
from test_tren_coche_js import NODE, run

PRELUDE = """
const IV = await import('./web/js/ext/trenCoche/idaVuelta.js');
const dv = IV.decode(file('ida_vuelta'));
const C = (col) => %s + col;  // a hex of the fixture's middle row
"""


@unittest.skipUnless(NODE, "node is not installed")
class DayTripTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        F.build(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def go(self, body, lang="es"):
        return run(self.dir, PRELUDE % F.cell(0) + body, lang)

    def test_every_verdict_and_kind(self):
        got = self.go("""
            const f = (a, b, d = dv) => IV.dayTrip(td, d, C(a), C(b));
            const doctored = (change) => { const d = IV.decode(JSON.parse(JSON.stringify(dv.doc))); change(d.doc); return d; };
            const s = dv.area.get('41091'), v = dv.area.get('46250'), n = dv.n;
            out({ sv: f(13, 6), vs: f(6, 13), toMadrid: f(13, 1), fromMadrid: f(1, 13), noBack: f(4, 6),
                  noOutPair: f(13, 6, doctored((d) => { d.first[s * n + v] = null; })),
                  noOutMadrid: f(13, 1, doctored((d) => { d.madrid.to_first[td.doc.to_station[C(13)]] = null; })),
                  tight: f(13, 1, doctored((d) => { d.madrid.from_last[td.doc.to_station[C(13)]] = [420, 690]; })),
                  short: f(13, 1, doctored((d) => { d.madrid.from_last[td.doc.to_station[C(13)]] = [430, 690]; })),
                  scope: f(6, 9), noFile: IV.dayTrip(td, null, C(13), C(6)), near: f(2, 1),
                  bad: IV.decode({ areas: [] }) });
        """)
        self.assertEqual(got["sv"], {"kind": "pair", "verdict": "yes", "out": [360, 495], "back": [720, 760], "stayMin": 225})
        self.assertEqual(got["vs"], {"kind": "pair", "verdict": "negative", "out": [600, 690], "back": [420, 570],
                                     "stayMin": -270})
        self.assertEqual(got["toMadrid"], {"kind": "to", "verdict": "short", "out": [360, 420], "back": [480, 690],
                                           "stayMin": 60})
        self.assertEqual((got["fromMadrid"]["kind"], got["fromMadrid"]["verdict"]), ("from", "negative"))
        # a way back that leaves as the way out arrives (it may be the same train, going on) or within the lens's 10 minutes
        # to change trains is "tight"; from 10 minutes on, "short"
        self.assertEqual((got["tight"]["verdict"], got["tight"]["stayMin"]), ("tight", 0))
        self.assertEqual((got["short"]["verdict"], got["short"]["stayMin"]), ("short", 10))
        # Toledo → València: the AVE stops at Toledo going east only, so no train comes back that day
        self.assertEqual((got["noBack"]["verdict"], got["noBack"]["back"], got["noBack"]["stayMin"]), ("noBack", None, None))
        self.assertEqual((got["noOutPair"]["kind"], got["noOutPair"]["verdict"]), ("pair", "noOut"))
        self.assertEqual((got["noOutMadrid"]["kind"], got["noOutMadrid"]["verdict"]), ("to", "noOut"))
        # no train figure in the row (out of scope, the best station Madrid's), no file: no day trip
        self.assertEqual([got[k] for k in ("scope", "noFile", "near", "bad")], [None, None, None, None])

    def test_rounded_stays(self):
        got = self.go("out([1, 3, 40, 60, 75, 119, 150, 225, 730, 978].map(IV.roughStay));")
        self.assertEqual(got, ["1 min", "3 min", "40 min", "1 h", "casi 1 h y media",
                               "casi 2 h", "2 h y media", "casi 4 h", "más de 12 h", "casi 16 h y media"])
        en = self.go("out([119, 150, 730].map(IV.roughStay));", "en")
        self.assertEqual(en, ["almost 2 h", "2 and a half hours", "over 12 h"])

    def sentences(self, lang):
        return self.go("""
            const trip = (verdict, kind, stayMin) => ({ verdict, kind, stayMin, out: [360, 420], back: [480, 690] });
            const verdicts = [['yes', 'to'], ['short', 'pair'], ['negative', 'from'], ['noBack', 'to'], ['noOut', 'pair'],
                              ['noOut', 'to'], ['tight', 'to']].map(([v, k]) => IV.verdictText(trip(v, k, 0)));
            const stays = [[0, 'tight'], [4, 'tight'], [10, 'short'], [40, 'short'], [60, 'short'], [75, 'short'],
                           [119, 'short']].map(([m, v]) => IV.stayText(dv, trip(v, 'pair', m)))
              .concat([120, 150, 730, 978, 1430].map((m) => IV.stayText(dv, trip('yes', 'to', m))),
                      [IV.stayText(dv, trip('negative', 'to', -60))]);
            const empty = ['noBack', 'noOut'].map((v) => IV.stayText(dv, trip(v, 'pair', null)));
            const exact = IV.exactLines({ verdict: 'yes', out: [360, 495], back: [1430, 1470], stayMin: 935 })
              .concat(IV.exactLines({ verdict: 'negative', out: [61, 1440], back: [420, 570], stayMin: -120 }),
                      IV.ruleLines(dv));
            const tight = IV.exactLines({ verdict: 'tight', out: [960, 1043], back: [1043, 1272], stayMin: 0 });
            out({ verdicts, stays, empty, exact, tight });
        """, lang)

    def test_every_sentence_keeps_the_game_rules(self):
        for lang in ("es", "en"):
            got = self.sentences(lang)
            self.assertEqual(got["empty"], ["", ""])
            for text in got["verdicts"] + got["stays"]:
                self.assertTrue(text)
                for sentence in re.split(r"(?<=\.)\s+", text):
                    self.assertEqual(copy.web_problems(sentence, lang), [], (lang, sentence))
            for line in got["exact"] + got["tight"]:
                self.assertEqual(copy.fold_problems(line, lang), [], (lang, line))
            self.assertNotIn("idaVuelta.", json.dumps(got))

    def test_spanish_and_english_texts(self):
        es, en = self.sentences("es"), self.sentences("en")
        self.assertEqual(es["verdicts"][:3], ["Da para ir y volver en el día.", "No da para ir y volver en el día.",
                                              "No da para ir y volver en el día."])
        self.assertEqual(es["verdicts"][4], "Ese día no hay tren entre estaciones de los dos municipios.")
        self.assertEqual(es["verdicts"][6], "No da para ir y volver en el día.")
        tight = ("El último tren de vuelta sale menos de 10 minutos después de que llegue el primero de ida: no da "
                 "tiempo a cambiar de tren.")
        self.assertEqual(es["stays"][:2], [tight, tight])
        self.assertEqual(es["stays"][2], "Entre el primero de ida y el último de vuelta quedan 10 min.")
        self.assertEqual(es["stays"][4], "Entre el primero de ida y el último de vuelta quedan 1 h.")
        self.assertEqual(es["stays"][9], "Con el primer tren de ida y el último de vuelta, pasarías allí más de 12 h.")
        self.assertEqual(es["stays"][-1], "El último tren de vuelta sale antes de que llegue el primero de ida.")
        self.assertEqual(es["exact"][:5], [
            "Para ir y volver en el día, la ida que llega antes sale a las 06:00 y llega a las 08:15.",
            "La última vuelta sale a las 23:50 y llega a las 00:30 de la madrugada.",
            "Tiempo allí: 15 h 35 min.",
            "Para ir y volver en el día, la ida que llega antes sale a la 01:01 y llega a medianoche.",
            "La última vuelta sale a las 07:00 y llega a las 09:30."])  # a negative stay has no line of its own
        self.assertEqual(len(es["tight"]), 2)  # no "Tiempo allí: 0 min." for a way back too soon to change trains
        self.assertIn("Ida y vuelta en el día con el horario del miércoles 9 de diciembre de 2026", es["exact"][5])
        self.assertIn("La vuelta puede ser un tren del día siguiente antes de las 03:00", es["exact"][5])
        self.assertIn("Con 2 horas allí o más", es["exact"][6])
        self.assertIn("menos de 10 minutos después de la llegada", es["exact"][6])
        self.assertEqual(en["verdicts"][0], "A day trip there and back works.")
        self.assertEqual(en["exact"][1], "The last way back leaves at 23:50 and arrives at 00:30, after midnight.")
        self.assertEqual(en["exact"][3], "For a day trip there and back, the way out that arrives first leaves at 01:01 "
                                         "and arrives at midnight.")
        # the rules come in English from the file's overlay, as the browser merges it
        overlay = json.loads((self.dir / "ida_vuelta.en.json").read_text())
        self.assertIn("With 2 hours there or more", overlay["rules"]["stay"])
        self.assertIn("A return trip in the day on the timetable of Wednesday 9 December 2026", overlay["rules"]["day"])


if __name__ == "__main__":
    unittest.main()
