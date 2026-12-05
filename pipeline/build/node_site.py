"""Running the site's own JavaScript in node, on a country's web data: the loader the node tests use
(tests/test_game_js.py and the tests that import it) and the builders that let the browser's rules make a file, such
as spain_partida_mejor (DECISIONS A208), so no rule is written twice.

No build(): a helper, like game_copy.py.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from ..core.paths import ROOT

NODE = shutil.which("node")
ES_DATA = ROOT / "sites" / "es" / "data"

# A country's data in `lang` (with its overlay) and the world prepared as the map prepares it (load, out). %(lang)s and
# %(data)s are filled in by run(): the language and the data folder, as JSON strings.
LOAD = """
import { readFileSync } from 'node:fs';
import { setCountry } from './web/js/app/country.js';
import { overlay } from './web/js/app/data.js';
const LANG = %(lang)s;
const DATA = %(data)s;
const file = (n) => JSON.parse(readFileSync(`${DATA}/${n}.json`, 'utf8'));
const load = (n) => (LANG === 'es' ? file(n) : overlay(file(n), file(`${n}.${LANG}`)));
const world = load('world');
setCountry({ country: { ...world.country, lang: LANG, locale: LANG === 'es' ? 'es-ES' : 'en-IE' } }, null);
const { prepareWorld } = await import('./web/js/world.js');
const { mapProjection } = await import('./web/js/geo.js');
const cities = load('cities');
const w = prepareWorld(world, cities, {});
const lenses = new Map(load('lenses').lenses.map((l) => [l.id, l]));
// Lenses as the map has them: some without values until app.lensValues fetches their file (DECISIONS A178), with
// its overlay as main.js loads it (app.loadData): a lens file's names in the page's language (A466).
const { createLensValues } = await import('./web/js/app/lensValues.js');
const lensValues = createLensValues({ fetchJSON: async (path) => load(path), owner: world.owner, byId: (id) => lenses.get(id) });
const proj = mapProjection(world.country.projection);
const out = (x) => console.log(JSON.stringify(x));
"""
# …and «Tres ciudades» on that data (web/js/ext/game/partida.js): P, the module, and d, the game's view of the data.
PARTIDA = LOAD + """
const P = await import('./web/js/ext/game/partida.js');
const part = load('partida'), hab = load('habitantes'), nation = load('nation').nation.yields;
await lensValues(P.LENS_IDS); // what loadPartida fetches before the tab opens
const d = P.partidaData({ w, part, people: hab.people, lenses, wonders: load('wonders').wonders, resources: load('resources'),
                          states: load('states'), nation });
"""


# A relative import of a module, static or dynamic: `from "./x.js"`, `import('./web/js/y.js')`.
IMPORT = re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*["']((?:\./|\.\./)[^"']+\.js)["']""")


class NodeError(RuntimeError):
    """A script run in node failed; the message is node's stderr."""


def scripts(source: str) -> list[Path]:
    """Every file of the site's JavaScript that `source` (a prelude and body run from the repo root) loads: the modules
    it imports and theirs, through relative static and dynamic imports. A builder lists them as SCRIPTS, so a change to
    any of them makes its file stale (pipeline/__main__.py is_stale). The language tables (web/js/i18n/) are left out:
    they hold texts, which no builder writes into a file, and a new string would rebuild every such file."""
    texts = (ROOT / "web" / "js" / "i18n").resolve()
    seen: set[Path] = set()
    todo = [(ROOT / m).resolve() for m in IMPORT.findall(source)]
    while todo:
        f = todo.pop()
        if f in seen or not f.is_file() or f.is_relative_to(texts):
            continue
        seen.add(f)
        todo += [(f.parent / m).resolve() for m in IMPORT.findall(f.read_text(encoding="utf-8"))]
    return sorted(seen)


def run(body: str, lang: str = "es", data_dir: Path | str = ES_DATA, prelude: str = LOAD):
    """What `prelude` + `body` print with out(), parsed from JSON. Raises NodeError with node's stderr when the script
    fails, and RuntimeError when node is not installed."""
    if not NODE:
        raise RuntimeError("node is not installed")
    script = prelude % {"lang": json.dumps(lang), "data": json.dumps(str(data_dir))} + body
    res = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise NodeError(res.stderr)
    return json.loads(res.stdout)
