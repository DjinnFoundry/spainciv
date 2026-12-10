"""pipeline/assets.py on a small site: hashed names that follow the content, rewritten references, data/ kept by name,
the index page's data hashes and module preloads (DECISIONS A437, A438). Spain's real package is checked end to end
in test_site.py (SpainPackageTest)."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline import assets, play
from pipeline.core.paths import WEB

NODE = shutil.which("node")
INDEX = """<!doctype html>
<html><head>
  <script type="application/json" id="country-page">{"lang": "es"}</script>
  <link rel="preload" href="data/world.json" as="fetch" crossorigin>
  <link rel="stylesheet" href="css/style.css">
</head><body><a href="./#lang=en">en</a><a href="https://example.org/js/main.js">x</a>
<script type="module" src="js/main.js"></script></body></html>
"""
SITE = {
    "index.html": INDEX,
    "jugar.html": '<link rel="stylesheet" href="css/style.css"><img src="unciv/partida.jpg"><a href="unciv/espana">map</a>',
    # A page in a folder (a lens's share page, lente/<id>.html): it keeps its URL, and its links go up to the root.
    "lente/x.html": '<link rel="icon" href="../favicon.png"><link rel="stylesheet" href="../css/style.css"><a href="../#lens=x">x</a>',
    "favicon.png": "ico",
    "og-image.png": "png",
    "js/main.js": 'import { a } from "./a.js";\nimport "./ui/b.js";\nconst ext = ["./ext/one.js"];\nconst lazy = () => import(ext[0]);\n',
    "js/a.js": "import { b } from './ui/b.js';\nexport const a = 1;\n",
    "js/ui/b.js": 'import { a } from "../a.js";\nexport const b = 2;\n',  # a cycle with a.js
    "js/ext/one.js": 'const css = new URL("../../css/one.css", import.meta.url).href;\nexport const install = () => css;\n',
    "js/other.js": "export const other = 1;\n",
    "css/style.css": 'body { background: url("../img/dot.png"); } .x { background: url(data:image/png;base64,AA); }\n',
    "css/one.css": ".one { color: red; }\n",
    "img/dot.png": "dot",
    "data/world.json": '{"w": 1}',
    "data/lenses.en.json": '{"l": 1}',
    "data/lenses/x.json": '{"x": 1}',
    "unciv/partida.jpg": "jpg",
    "unciv/espana": "map",
}


class FingerprintTest(unittest.TestCase):
    def site(self, files=SITE) -> Path:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for rel, text in files.items():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(text)
        return tmp

    def names(self, files=SITE) -> tuple[Path, dict]:
        tmp = self.site(files)
        return tmp, assets.fingerprint(tmp)

    def test_assets_move_under_a_with_their_hash_and_stable_files_stay(self):
        tmp, names = self.names()
        self.assertEqual(set(names), {rel for rel in SITE if "/" in rel and rel != "unciv/espana" and not rel.endswith(".html")})
        for rel, new in names.items():
            self.assertRegex(new, rf"^a/{re.escape(str(Path(rel).parent))}/{re.escape(Path(rel).name.rsplit('.', 1)[0])}"
                                  rf"\.[0-9a-f]{{{assets.HASH_LEN}}}\.{Path(rel).suffix[1:]}$")
            self.assertTrue((tmp / new).is_file(), new)
        self.assertFalse((tmp / "js").exists())
        self.assertFalse((tmp / "css").exists())
        self.assertFalse((tmp / "unciv" / "partida.jpg").exists())
        for rel in ("index.html", "lente/x.html", "og-image.png", "unciv/espana", "data/world.json", "data/lenses/x.json"):
            self.assertTrue((tmp / rel).is_file(), rel)
        self.assertEqual((tmp / names["data/lenses/x.json"]).read_bytes(), (tmp / "data/lenses/x.json").read_bytes())

    def test_references_are_rewritten_and_resolve(self):
        tmp, names = self.names()
        main = (tmp / names["js/main.js"]).read_text()
        self.assertIn(f'"./{Path(names["js/a.js"]).name}"', main)
        self.assertIn(f'"./ext/{Path(names["js/ext/one.js"]).name}"', main)  # the extension list, a plain string
        self.assertIn(f'"../../css/{Path(names["css/one.css"]).name}"', (tmp / names["js/ext/one.js"]).read_text())
        self.assertIn(f'url("../img/{Path(names["img/dot.png"]).name}")', (tmp / names["css/style.css"]).read_text())
        self.assertIn("url(data:image/png;base64,AA)", (tmp / names["css/style.css"]).read_text())
        for page in ("index.html", "jugar.html", "lente/x.html"):
            for ref in re.findall(r'(?:src|href)="([^"#:]+)"', (tmp / page).read_text()):
                self.assertTrue((tmp / page).parent.joinpath(ref).resolve().is_file(), f"{page}: {ref}")
        lens = (tmp / "lente/x.html").read_text()
        self.assertIn(f'href="../{names["css/style.css"]}"', lens)
        self.assertIn('href="../favicon.png"', lens)
        jugar = (tmp / "jugar.html").read_text()
        self.assertIn(f'src="{names["unciv/partida.jpg"]}"', jugar)
        self.assertIn('href="unciv/espana"', jugar)
        index = (tmp / "index.html").read_text()
        self.assertIn('href="https://example.org/js/main.js"', index)
        self.assertIn(f'href="{names["data/world.json"]}" as="fetch"', index)

    def test_the_index_page_has_the_data_hashes_and_its_module_preloads(self):
        tmp, names = self.names()
        index = (tmp / "index.html").read_text()
        config = json.loads(re.search(r'id="country-page">(.*?)</script>', index).group(1))
        self.assertEqual(config["lang"], "es")
        hashes = config["data_hashes"]
        self.assertEqual(set(hashes), {"world", "lenses.en", "lenses/x"})
        for path, h in hashes.items():
            self.assertEqual(names[f"data/{path}.json"], f"a/data/{path}.{h}.json")
        # main.js and its static imports, breadth first, not import() and not the unreached other.js (A488: the entry
        # too, which the page names only at the end of its body)
        self.assertEqual(re.findall(r'<link rel="modulepreload" href="([^"]+)">', index),
                         [names["js/main.js"], names["js/a.js"], names["js/ui/b.js"]])
        self.assertLess(index.index('rel="stylesheet"'), index.index('rel="modulepreload"'))

    def test_a_name_follows_what_the_file_reaches(self):
        _, before = self.names()
        _, again = self.names()
        self.assertEqual(before, again)  # deterministic
        _, after = self.names(SITE | {"css/one.css": ".one { color: blue; }\n"})
        changed = {rel for rel in before if before[rel] != after[rel]}
        # one.css, the extension that links it and main.js, which lists the extension; not a.js, b.js or the data
        self.assertEqual(changed, {"css/one.css", "js/ext/one.js", "js/main.js"})
        _, after = self.names(SITE | {"js/ui/b.js": SITE["js/ui/b.js"] + "// changed\n"})
        self.assertEqual({rel for rel in before if before[rel] != after[rel]}, {"js/ui/b.js", "js/a.js", "js/main.js"})
        _, after = self.names(SITE | {"data/world.json": '{"w": 2}'})
        self.assertEqual({rel for rel in before if before[rel] != after[rel]}, {"data/world.json"})

    def test_a_reference_to_a_missing_file_stops_the_package(self):
        with self.assertRaisesRegex(ValueError, r"js/a\.js: .*gone\.js"):
            assets.fingerprint(self.site(SITE | {"js/a.js": 'import "./gone.js";\n'}))

    def test_a_script_may_not_reference_a_stable_file(self):
        with self.assertRaisesRegex(ValueError, r"\.\./unciv/espana: not an asset"):
            assets.fingerprint(self.site(SITE | {"js/a.js": 'const map = "../unciv/espana";\n'}))

    def test_the_unciv_downloads_and_the_headers(self):
        self.assertEqual(assets.STABLE, {play.MOD_ZIP, play.MAP_FILE, play.PREVIEW})
        self.assertEqual(assets.HEADERS, "/a/*\n  Cache-Control: public, max-age=31536000, immutable\n")

    def test_the_first_load_of_the_real_site(self):
        modules = assets.first_load_modules(WEB)
        self.assertEqual(modules[0], "js/main.js")
        self.assertIn("js/ext/index.js", modules)
        self.assertNotIn("js/render/snapshot.js", modules)  # main.js's import()
        self.assertNotIn("js/ext/game/index.js", modules)  # an extension: loaded by its list, after the first paint


@unittest.skipUnless(NODE, "node is not installed")
class DataJsTest(unittest.TestCase):
    """web/js/app/data.js asks for a file's hashed copy when the page settings name one, else for it by name."""

    def urls(self, settings: dict, calls: str) -> list[str]:
        doc = "{getElementById: (id) => id === 'country-page' ? {textContent: %s} : null}" % json.dumps(json.dumps(settings))
        script = (
            f"globalThis.document = {doc}; Object.defineProperty(globalThis, 'navigator', {{value: {{languages: []}}}}); globalThis.location = {{hash: '#lang=en'}}; const asked = [];"
            "globalThis.fetch = async (url) => { asked.push(url); return { ok: true, json: async () => ({}) }; };"
            f"const d = await import({json.dumps((WEB / 'js' / 'app' / 'data.js').as_uri())});"
            f"{calls}; console.log(JSON.stringify(asked));"
        )
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_hashed_copies(self):
        settings = {"lang": "en", "langs": {"es": "es-ES", "en": "en-GB"}, "data": ["world"],
                    "data_hashes": {"world": "aaaa", "world.en": "bbbb", "lenses/x": "cccc"}}
        got = self.urls(settings, "await d.loadData('world'); await d.loadNumbers('lenses/x'); await d.loadNumbers('lenses/y')")
        self.assertEqual(got, ["a/data/world.aaaa.json", "a/data/world.en.bbbb.json", "a/data/lenses/x.cccc.json",
                               "data/lenses/y.json"])

    def test_by_name_without_hashes(self):
        got = self.urls({"lang": "es"}, "await d.loadData('world'); await d.loadNumbers('lenses/x')")
        self.assertEqual(got, ["data/world.json", "data/lenses/x.json"])


if __name__ == "__main__":
    unittest.main()
