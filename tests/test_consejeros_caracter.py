"""The advisors' character (pipeline/build/consejeros_caracter.py; DECISIONS A216, E516, F208): one trait per
character of the roster, each resting on words copied from its fit or shown quote, and the trait as the built
consejeros files carry it."""

import re
import unittest

from pipeline.build import consejeros_caracter as K
from pipeline.build.consejeros_es import load_picks

PICKS = load_picks()
IDS = [c["id"] for m in PICKS["ministries"] for c in m["characters"]]


class CastTest(unittest.TestCase):
    def test_every_character_has_one_known_trait_with_literal_evidence(self):
        self.assertEqual(K.problems(PICKS), [])
        self.assertEqual(len(IDS), 49)
        self.assertEqual(sorted(K.CAST), sorted(IDS))

    def test_problems_catches_a_missing_character_and_evidence_not_in_the_texts(self):
        roster = {"ministries": [{"characters": [dict(c, fit="otra cosa") for c in PICKS["ministries"][0]["characters"]]
                                  + [{"id": "nadie", "fit": "", "quote_es": None}]}]}
        got = K.problems(roster)
        self.assertTrue(any("no trait for nadie" in p for p in got))
        self.assertTrue(any("a trait for no character" in p for p in got))
        # Lázaro's evidence is in his fit only: with another fit it is nowhere.
        self.assertTrue(any(p.startswith("lazarillo-de-tormes: «Sirvió a nueve amos»") for p in got))

    def test_feminine_form_where_the_cast_says_so(self):
        self.assertEqual(K.word("egeria"), {"es": "curiosa", "en": "curious"})
        self.assertEqual(K.word("perez-galdos"), {"es": "curioso", "en": "curious"})
        self.assertEqual(K.word("rosalia-de-castro")["es"], "campera")
        for cid, c in K.CAST.items():
            t = K.TRAITS[c.trait]
            self.assertEqual(K.word(cid)["es"], t.f_es if c.fem else t.m_es, cid)

    def test_rule_texts_say_no_figure(self):
        for tid, t in K.TRAITS.items():
            for lang in ("es", "en"):
                self.assertFalse(re.search(r"\d", t.rule[lang]), (tid, lang))

    def test_doc_carries_id_word_rule_and_evidence(self):
        d = K.doc("el-cid")
        self.assertEqual(d["id"], "audaz")
        self.assertEqual(d["word"], {"es": "audaz", "en": "bold"})
        self.assertEqual(d["evidence"], {"es": "vive de la guerra y del botín", "en": "lives by war"})
        self.assertEqual(d["rule"], K.TRAITS["audaz"].rule)


if __name__ == "__main__":
    unittest.main()
