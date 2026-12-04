"""The IGN's road kilometre posts and their names (pipeline/sources/es/ign_hitos.py): pages assembled from `next` links
and held to `numberMatched` (a short page asked again in smaller pages, accepted only without road posts), the name
rule (the reverse geocoder's `portalNumber` must be the post's own km; the middle post first, then the first and the
last), and a fetch that resumes from a partial names.jsonl."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch as core_fetch
from pipeline.core import source as core_source
from pipeline.sources.es import ign_hitos as ih


def feat(n: int, road: bool = True, vial: str = "VIAL_LI1", km: int = 0) -> dict:
    return {"id": f"{'VIAL_PK' if road else 'FFCC_TR'}{n}", "geometry": {"coordinates": [-3.123456789, 40.5, 600.0]},
            "properties": {"localid_vial": vial, "numero": km}}


class FakeApi:
    """The OGC API over a list of features, dropping those at `lost` offsets, as the real one drops a few."""

    def __init__(self, feats: list[dict], lost: set[int] = frozenset()):
        self.feats, self.lost, self.asked = feats, lost, []

    def __call__(self, url: str) -> dict:
        self.asked.append(url)
        offset, q = ih.offset_of(url), dict(p.split("=") for p in url.split("?")[1].split("&"))
        limit = int(q["limit"])
        page = [f for k, f in enumerate(self.feats[offset:offset + limit], start=offset) if k not in self.lost]
        nxt = offset + limit
        links = [{"rel": "next", "href": f"{ih.ITEMS}?offset={nxt}&limit={limit}"}] if nxt < len(self.feats) else []
        return {"numberMatched": len(self.feats), "timeStamp": "2026-12-04T16:00:00Z", "features": page, "links": links}


class AssembleTest(unittest.TestCase):
    def test_pages_follow_next_and_keep_road_posts(self):
        feats = [feat(k, road=k >= 3, km=k) for k in range(10)]
        api = FakeApi(feats)
        head, posts = ih.assemble(api, limit=4, sub=2)
        self.assertEqual(head, {"numberMatched": 10, "timeStamp": "2026-12-04T16:00:00Z", "roads": 7, "missing": 0})
        self.assertEqual(posts[0], ["VIAL_LI1", 3, -3.12346, 40.5])
        self.assertEqual(len(api.asked), 3)
        self.assertTrue(all("f=json" in u for u in api.asked))

    def test_a_short_page_of_railway_posts_is_asked_again_and_accepted(self):
        feats = [feat(k, road=k >= 6, km=k) for k in range(12)]
        head, posts = ih.assemble(FakeApi(feats, lost={1, 5}), limit=4, sub=2)
        self.assertEqual((head["missing"], head["roads"]), (2, 6))

    def test_a_missing_road_post_fails(self):
        feats = [feat(k, road=k >= 2, km=k) for k in range(8)]
        with self.assertRaises(RuntimeError):
            ih.assemble(FakeApi(feats, lost={3}), limit=4, sub=2)

    def test_pages_that_stop_short_fail(self):
        api = FakeApi([feat(k) for k in range(8)])
        stop = lambda url: {**api(url), "links": []}  # noqa: E731
        with self.assertRaises(RuntimeError):
            ih.assemble(stop, limit=4, sub=2)

    def test_next_url_asks_for_json(self):
        page = {"links": [{"rel": "next", "href": f"{ih.ITEMS}?offset=20&limit=10"}]}
        self.assertEqual(ih.offset_of(ih.next_url(page)), 20)
        self.assertIn("f=json", ih.next_url(page))
        self.assertIsNone(ih.next_url({"links": []}))


class NameRuleTest(unittest.TestCase):
    def test_accepted_only_for_the_post_itself(self):
        self.assertEqual(ih.accepted({"type": "portal", "address": "LE-6514 ", "portalNumber": 13}, 13), "LE-6514")
        self.assertIsNone(ih.accepted({"type": "portal", "address": "LE-6514", "portalNumber": 12}, 13))
        self.assertIsNone(ih.accepted({"type": "callejero", "address": "Calle Mayor", "portalNumber": 13}, 13))
        self.assertIsNone(ih.accepted(None, 13))

    def test_a_km_0_answer_names_nothing(self):
        """CartoCiudad answers portalNumber 0 for a plain street («LES CANALS» at the LL-11's km 6)."""
        self.assertIsNone(ih.accepted({"type": "portal", "address": "REAL", "portalNumber": 0}, 0))

    def test_candidates_middle_then_first_and_last(self):
        posts = [["V", km, 0.0, 0.0] for km in (4, 0, 2, 1, 3)]
        self.assertEqual([p[1] for p in ih.candidates(posts)], [2, 0, 4, 1])
        self.assertEqual([p[1] for p in ih.candidates([["V", 7, 0.0, 0.0]])], [7])
        self.assertEqual([p[1] for p in ih.candidates([["V", k, 0.0, 0.0] for k in (0, 1)])], [1, 0])


class ResumeTest(unittest.TestCase):
    def test_names_resume_and_fall_back(self):
        posts = [["VIAL_A", km, -3.0 + km / 100, 40.0] for km in range(3)] + [["VIAL_B", 5, -4.0, 41.0],
                                                                               ["VIAL_C", 1, -5.0, 42.0],
                                                                               ["VIAL_D", 0, -6.0, 43.0]]
        answers = {  # by lon: VIAL_A's middle post answers another km, its first post km 0, its last post its own km
            -2.99: {"type": "portal", "address": "N-1", "portalNumber": 9},
            -3.0: {"type": "portal", "address": "N-1", "portalNumber": 0},
            -2.98: {"type": "portal", "address": "N-1", "portalNumber": 2},
            -5.0: {"type": "portal", "address": "X", "portalNumber": 3},
            -6.0: {"type": "portal", "address": "REAL", "portalNumber": 0},  # a street at a road's only post, km 0
        }
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(core_source, "RAW", Path(tmp)), mock.patch.object(core_fetch, "RAW", Path(tmp)):
            src = ih.IgnHitos()
            raw = Path(tmp) / src.id
            raw.mkdir()
            head = {"numberMatched": 6, "timeStamp": "2026-12-04T16:00:00Z", "roads": 6, "missing": 0}
            (raw / ih.POSTS_FILE).write_text("".join(json.dumps(r) + "\n" for r in [head, *posts]))
            (raw / ih.NAMES_FILE).write_text(json.dumps({"v": "VIAL_B", "name": "M-30", "tried": [[5, "M-30", 5]]})
                                             + "\n" + '{"v": "VIAL_')  # a line cut by an interruption
            asked = []

            def get(url):
                lon = float(url.split("lon=")[1].split("&")[0])
                asked.append(lon)
                return json.dumps(answers.get(lon, {}))

            with mock.patch.object(src, "_get", side_effect=get):
                src.fetch()
            self.assertEqual(sorted(asked), [-6.0, -5.0, -3.0, -2.99, -2.98])  # VIAL_B not asked again
            out = src.process()
            text = (raw / ih.NAMES_FILE).read_text()
        self.assertEqual(text.count("\n"), 5)  # the cut line kept on its own, no blank line
        self.assertEqual((out["named_roads"], out["unnamed_roads"], out["unasked_roads"]), (2, 2, 0))
        self.assertIn('[[0,"REAL",0]]', text)  # the km-0 answer kept in `tried`, the road left unnamed
        self.assertIn(["N-1", 0, -3.0, 40.0], out["posts"])
        self.assertIn(["M-30", 5, -4.0, 41.0], out["posts"])
        self.assertFalse(any(p[0] == "X" for p in out["posts"]))


if __name__ == "__main__":
    unittest.main()
