"""The top bar's search in node (web/js/app/search.js, web/js/app/municipalities.js; DECISIONS A460): on Spain's files,
the municipalities join the cities and provinces only when vuelta_padron.json has come in, at the first keystroke, and
are found by any of their names, without accents or a leading article, the largest first. Skipped without node or
without the built data."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT

NODE = shutil.which("node")
BUILT = (ROOT / "sites" / "es" / "data" / "vuelta_padron.json").exists()

# Spain's files, an input and a result box that record what the search does to them, and the search on them.
SETUP = """
import { readFileSync } from 'node:fs';
const read = (n) => JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
const el = () => ({ value: '', on: {}, attrs: {}, style: {}, hidden: true,
  addEventListener(type, f, opts) { (this.on[type] ||= []).push({ f, once: !!opts?.once }); },
  fire(type) { const hs = this.on[type] || []; this.on[type] = hs.filter((h) => !h.once); hs.forEach((h) => h.f()); },
  setAttribute(k, v) { this.attrs[k] = String(v); }, removeAttribute(k) { delete this.attrs[k]; },
  getBoundingClientRect: () => ({ width: 300, bottom: 40, left: 0 }), querySelector: () => null, querySelectorAll: () => [] });
const input = el(), box = el();
Object.assign(globalThis, { window: globalThis, innerWidth: 1200, addEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  document: { activeElement: null, getElementById: (id) => ({ 'search-input': input, 'search-results': box })[id] } });
const world = read('world'), cities = read('cities'), padron = read('vuelta_padron'), states = read('states');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country } }, null);
const { initSearch, nameKeys } = await import('./web/js/app/search.js');
const M = await import('./web/js/app/municipalities.js');
let firstInputs = 0;
const search = initSearch({ cities, onPick() {}, onFirstInput: () => firstInputs++,
  states: world.states.map((s, i) => ({ name: states[i]?.name || s.name, abbr: s.abbr, population: states[i]?.population })) });
const cores = new Set(cities.map((c) => c.id));
const towns = M.municipalityEntries(world, padron, cores);
const show = (q) => search.query(q).map((e) => [e.kind, e.label, e.sub]);
const out = (x) => console.log(JSON.stringify(x));
"""


def run(body: str):
    res = subprocess.run([NODE, "--input-type=module", "-e", SETUP + body], cwd=ROOT, capture_output=True, text=True,
                         timeout=120)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE and BUILT, "node is not installed or vuelta_padron.json is not built")
class MunicipalitySearchTest(unittest.TestCase):
    def test_the_entries_cover_every_municipality_but_the_cores_of_urban_areas(self):
        got = run("""
            const all = M.municipalityEntries(world, padron);
            const leg = all.find((m) => m.name === 'la Vila Joiosa/Villajoyosa');
            out({ all: all.length, counties: world.counties.length, towns: towns.length, cores: cores.size,
                  madrid: towns.some((m) => world.counties[m.county].geoid === '28079'),
                  land: all.every((m) => world.owner[m.cell] >= 0), leg: { keys: leg.keys, province: leg.province },
                  hospitalet: M.entryCells(world, all.find((m) => world.counties[m.county].geoid === '08101')),
                  owner: world.county[all.find((m) => world.counties[m.county].geoid === '08101').cell] });
        """)
        self.assertEqual(got["all"], got["counties"])  # every municipality has its main town's hex
        self.assertEqual(got["towns"], got["counties"] - got["cores"])
        self.assertFalse(got["madrid"])  # Madrid is found as its urban area
        self.assertTrue(got["land"])
        self.assertEqual(got["leg"], {"keys": ["la vila joiosa", "vila joiosa", "villajoyosa"], "province": "Alicante/Alacant"})
        self.assertEqual(len(got["hospitalet"]), len(set(got["hospitalet"])))  # its own hexes and its town's, once each

    def test_the_municipalities_load_at_the_first_keystroke(self):
        got = run("""
            const before = show('mostoles');
            input.value = 'm'; input.fire('input'); input.fire('input');
            search.addMunicipalities(towns, 'Municipio');
            out({ before, firstInputs, after: show('MÓSTOLES') });
        """)
        self.assertEqual(got["before"], [])
        self.assertEqual(got["firstInputs"], 1)
        self.assertEqual(got["after"], [["municipality", "Móstoles", "Municipio · Madrid"]])

    def test_names_rank_with_the_cities_and_provinces(self):
        got = run("""
            search.addMunicipalities(towns, 'Municipio');
            out({ coruna: show('coruna').slice(0, 3), donostia: show('san sebastian')[0], aviles: show('aviles')[0],
                  joiosa: show('vila joiosa')[0], villanueva: show('villanueva').map((r) => r[1]), none: show('zzzz'),
                  keys: nameKeys("L'Hospitalet de Llobregat") });
        """)
        # The article does not count: the urban area and the province of A Coruña before Coruña del Conde (95 residents).
        self.assertEqual([r[0] for r in got["coruna"]], ["state", "city", "municipality"])
        self.assertEqual(got["coruna"][2][1], "Coruña del Conde")
        self.assertEqual(got["donostia"][:2], ["city", "Donostia/San Sebastián"])  # either name, then residents
        self.assertEqual(got["aviles"], ["municipality", "Avilés", "Municipio · Asturias"])
        self.assertEqual(got["joiosa"][1], "la Vila Joiosa/Villajoyosa")
        self.assertEqual(got["villanueva"][0], "Villanueva de la Serena")  # the most residents of the prefix matches
        self.assertEqual(len(got["villanueva"]), 8)
        self.assertEqual(got["none"], [])
        self.assertEqual(got["keys"], ["l hospitalet de llobregat", "hospitalet de llobregat"])


if __name__ == "__main__":
    unittest.main()
