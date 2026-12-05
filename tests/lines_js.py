"""The tooltip lines of a places_from file given as rows (pipeline/build/place_lines.py, DECISIONS A470), written the way
the map writes them: web/js/app/placeLines.js in node, with Spain's two languages and their number locales. The
builders' tests compare the sentences; a missing template fails, as the map would show its key."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest.mock

from pipeline.build import place_lines, spain_atencion_primaria, spain_deuda_anos, spain_empresas, spain_hacienda
from pipeline.build import spain_pmp, spain_poblacion_1900
from pipeline.core.paths import ROOT
from pipeline.countries import COUNTRIES

NODE = shutil.which("node")
# Spain's places_from files whose lines are rows (A470), by name
ROW_LINES = (*spain_hacienda.PLACES.values(), spain_pmp.PLACES, spain_deuda_anos.PLACES, spain_empresas.PLACES,
             spain_atencion_primaria.PLACES, spain_poblacion_1900.PLACES)
LOCALES = COUNTRIES["es"].locales  # {"es": "es-ES", "en": "en-IE"}

SCRIPT = """
import { readFileSync } from 'node:fs';
const { setCountry } = await import('./web/js/app/country.js');
const { placeLines } = await import('./web/js/app/placeLines.js');
const { docs, counties, locales } = JSON.parse(readFileSync(0, 'utf8'));
const out = {};
for (const [lang, locale] of Object.entries(locales)) {
  setCountry({ country: { id: 'es', lang, locale, currency: 'EUR' } }, null);
  out[lang] = docs.map((doc) => placeLines(doc, counties));
}
console.log(JSON.stringify(out));
"""


def render(docs: list[dict], counties: list[dict] = ()) -> dict[str, list[list[str]]]:
    """{lang: [the lines of each doc]} for Spain's languages; `counties` are world.json's, which a `:place` index
    names."""
    res = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True,
                         input=json.dumps({"docs": docs, "counties": list(counties), "locales": LOCALES}))
    if res.returncode or "i18n: no string" in res.stderr:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout)


def lines(doc: dict, counties: list[dict] = ()) -> tuple[list[str], list[str]]:
    """(Spanish lines, English lines) of a places_from file with rows."""
    out = render([doc], counties)
    return out["es"][0], out["en"][0]


def both(lines_id: str, row: list, **values) -> tuple[str, str]:
    """(Spanish, English) of one row of the templates lines.<lines_id>.*, with the file's shared `values`."""
    es, en = lines({"lines": lines_id, "vars": values, "rows": [row]})
    return es[0], en[0]


def no_counties():
    """A builder's build() with no world.json to read: place_lines.Places names every municipality by its name."""
    return unittest.mock.patch.object(place_lines, "load_web", return_value={"counties": []})
