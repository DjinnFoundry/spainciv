"""Battles and sieges on the timeline: the Wikidata source (pipeline/sources/es/batallas.py), its builder
(pipeline/build/spain_batallas.py) and the query mixin it shares with the great people (sources/es/wikidata.py
WikidataQueries). Fixtures under tests/fixtures/batallas are tiny SPARQL answers; nothing here touches the network."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources.es.personajes import WikidataPersonajes
from pipeline.sources.es.wikidata import WikidataQueries


class QueryMixinTest(unittest.TestCase):
    """WikidataQueries._query, as personajes used it before it moved: a pause before each new query, none for a cached
    answer, and a cut-short answer (invalid JSON with HTTP 200) asked for again, then reported."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src = WikidataPersonajes()
        self.raw = mock.patch.object(type(self.src), "raw_dir", new_callable=mock.PropertyMock, return_value=self.tmp)
        self.raw.start()
        self.addCleanup(self.raw.stop)

    def answer(self, *texts):
        """download() writing each text in turn; the calls are recorded."""
        calls = []

        def download(url, rel, force=False, headers=None):
            calls.append((rel, force))
            path = self.tmp / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(texts[min(len(calls), len(texts)) - 1])
            return path

        return calls, download

    def test_personajes_uses_the_mixin(self):
        self.assertIsInstance(self.src, WikidataQueries)
        self.assertEqual(WikidataQueries.PAUSE, 10)

    def test_a_cached_answer_needs_no_pause(self):
        (self.tmp / "a.json").write_text('{"results": {"bindings": []}}')
        calls, download = self.answer('{"results": {"bindings": []}}')
        with mock.patch("pipeline.sources.es.wikidata.time.sleep") as sleep, \
                mock.patch.object(self.src, "download", side_effect=download):
            self.src._query("a.json", "SELECT ?x WHERE {}", False)
        sleep.assert_not_called()
        self.assertEqual(calls, [("a.json", False)])

    def test_a_cut_short_answer_is_asked_for_again_then_reported(self):
        calls, download = self.answer('{"results": {"bind', '{"results": {"bindings": [{"x": {"value": "1"}}]}}')
        with mock.patch("pipeline.sources.es.wikidata.time.sleep") as sleep, \
                mock.patch.object(self.src, "download", side_effect=download), mock.patch.object(self.src, "discard") as discard:
            self.src._query("b.json", "SELECT ?x WHERE {}", False)
        self.assertEqual(calls, [("b.json", False), ("b.json", True)])
        self.assertEqual(sleep.call_count, 2)
        discard.assert_called_once_with("b.json")
        self.assertEqual(self.src._rows("b.json"), [{"x": {"value": "1"}}])
        calls, download = self.answer("<html>502</html>")
        with mock.patch("pipeline.sources.es.wikidata.time.sleep"), mock.patch.object(self.src, "download", side_effect=download), \
                mock.patch.object(self.src, "discard"), self.assertRaisesRegex(RuntimeError, "wikidata_personajes: c.json came back cut short"):
            self.src._query("c.json", "SELECT ?x WHERE {}", True)
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
