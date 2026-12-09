"""The spainciv MCP server (mcp/): its node:test suite (mcp/test/*.test.js) run as one unittest per file, so
`tests/par.py mcp` and `unittest discover` run it like the rest. The suite reads sites/es/data and drives the web's
own modules headless (web/js/app/data.js, app/lensValues.js, app/country.js, ui/lenses.js, world.js, geo.js, hex.js,
ext/game/puzzle.js, modes.js, partida.js, nota.js), so a change to any of them runs it with --since.

Skipped without node or without mcp/node_modules (`cd mcp && npm ci`). The test that plays a real Unciv turn runs only
with UNCIV_JAR set to a Unciv 5.0.4 jar and a JDK on PATH."""

import os
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")
MCP = ROOT / "mcp"
READY = NODE and (MCP / "node_modules" / "@modelcontextprotocol" / "sdk").is_dir()


def node_test(name: str) -> subprocess.CompletedProcess:
    return subprocess.run([NODE, "--test", f"test/{name}.test.js"], cwd=MCP, capture_output=True, text=True, timeout=600)


@unittest.skipUnless(READY or os.environ.get("CI"), "node or mcp/node_modules missing (cd mcp && npm ci)")
class McpSuiteTest(unittest.TestCase):
    def check(self, name: str):
        res = node_test(name)
        self.assertEqual(res.returncode, 0, res.stdout[-6000:] + res.stderr[-2000:])

    def test_stats(self):
        self.check("stats")

    def test_places(self):
        self.check("places")

    def test_bi(self):
        self.check("bi")

    def test_games(self):
        self.check("games")

    def test_unciv(self):
        self.check("unciv")

    def test_server_every_tool(self):
        self.check("server")

    def test_worker(self):
        self.check("worker")

    def test_every_test_file_is_run_here(self):
        files = sorted(p.name.removesuffix(".test.js") for p in (MCP / "test").glob("*.test.js"))
        self.assertEqual(files, ["bi", "games", "places", "server", "stats", "unciv", "worker"])


if __name__ == "__main__":
    unittest.main()
