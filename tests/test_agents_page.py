"""The «Agentes» page (pipeline/agents.py, pipeline/templates/agentes.<lang>.html): one per language, linked to each
other, listing every tool of mcp/src/tools.js under its section and every call of mcp/demo/transcript.json."""

import json
import re
import unittest
from html import escape

from pipeline import agents, countries
from pipeline.core.paths import ROOT

ES = countries.COUNTRIES["es"]


class AgentsPageTest(unittest.TestCase):
    def page(self, lang):
        return agents.page_html(ES, lang)

    def test_only_spain_has_it(self):
        self.assertEqual(set(agents.files(ES)), {"agentes.html", "agents.html"})
        self.assertEqual(agents.files(countries.COUNTRIES["us"]), {})

    def test_every_tool_once_in_its_section(self):
        names = [n for n, _, _ in agents.tools()]
        self.assertGreaterEqual(len(names), 20)
        source = (ROOT / "mcp" / "src" / "tools.js").read_text(encoding="utf-8")
        self.assertEqual(len(names), len(re.findall(r"^\s+name: \"", source, re.M)))  # the regex misses none
        for lang in agents.PAGES:
            html = self.page(lang)
            for n in names:
                self.assertEqual(html.count(f"<code>{n}</code> ·"), 1, (lang, n))
            sections = [p for _, prefixes in agents.SECTIONS[lang] for p in prefixes]
            self.assertTrue(all(n.startswith(tuple(sections)) for n in names))

    def test_the_session_is_the_recorded_one(self):
        t = json.loads((ROOT / "mcp" / "demo" / "transcript.json").read_text(encoding="utf-8"))
        for lang in agents.PAGES:
            html = self.page(lang)
            self.assertEqual(html.count("<details>"), len(t["calls"]))
            for c in t["calls"]:
                self.assertIn(escape(c["note"][lang]), html)
            self.assertIn(t["made"], html)
        self.assertTrue(any("error" in c for c in t["calls"]))  # a refusal is part of the demo
        self.assertNotRegex(json.dumps(t), r"/Users/|/home/|/private/|C:\\\\")  # no machine's paths (DECISIONS D10)

    def test_pages_link_each_other_and_the_map(self):
        es, en = self.page("es"), self.page("en")
        self.assertIn('<html lang="es">', es)
        self.assertIn('href="agents.html"', es)
        self.assertIn('href="agentes.html"', en)
        self.assertIn('href="./#lang=es"', es)
        for html in (es, en):
            self.assertIn("npx -y @djinnfoundry/spainciv-mcp", html)
            self.assertIn("claude mcp add spainciv", html)
            self.assertNotIn("$", re.sub(r"<pre>.*?</pre>", "", html, flags=re.S))
        self.assertIn(agents.WORKER_URL, es)  # the published Worker (D18)

    def test_a_deployed_worker_shows_its_url(self):
        old = agents.WORKER_URL
        agents.WORKER_URL = "https://spainciv-mcp.example.workers.dev/mcp"
        try:
            self.assertIn("https://spainciv-mcp.example.workers.dev/mcp", self.page("en"))
        finally:
            agents.WORKER_URL = old


if __name__ == "__main__":
    unittest.main()
