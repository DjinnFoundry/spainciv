"""Expeditions in the browser: model.js (the URL value, the counter, which card expedition n is, the place it flies to
and the words of each kind of card in Spanish and English, on Spain's data) and index.js on a stand-in for main.js's
app. Run with node; skipped without it, or without the built expediciones.json."""

import json
import shutil
import subprocess
import unittest

from pipeline.core.paths import ROOT
from tests.node_browser import BROWSER

NODE = shutil.which("node")
BUILT = (ROOT / "sites" / "es" / "data" / "expediciones.json").exists()

# Spain's files in `LANG` (the English overlays laid over them for "en"), as the page loads them.
DATA = """
import { readFileSync, existsSync } from 'node:fs';
const LANG = __LANG__;
const { overlay } = await import('./web/js/app/data.js');
const read = (n) => {
  const base = JSON.parse(readFileSync(`sites/es/data/${n}.json`, 'utf8'));
  const en = `sites/es/data/${n}.en.json`;
  return LANG === 'en' && existsSync(en) ? overlay(base, JSON.parse(readFileSync(en, 'utf8'))) : base;
};
const world = read('world');
const { setCountry } = await import('./web/js/app/country.js');
setCountry({ country: { ...world.country, lang: LANG, data_lang: 'es', locale: LANG === 'es' ? 'es-ES' : 'en-IE',
                        data: ['expediciones', 'wonders', 'novedades', 'explore'] } }, null);
const deck = read('expediciones');
const lensFile = read('lenses');
const lensById = new Map(lensFile.lenses.map((l) => [l.id, l]));
// The lenses an extension adds from its own file (spain_expediciones.LAZY_LENS_CARDS), once that file has loaded.
if (existsSync('sites/es/data/canadas.json')) {
  const C = await import('./web/js/ext/canadas/model.js');
  const l = { ...C.lensBase(world.owner.length), ...C.layer(read('canadas')) };
  lensById.set(l.id, l);
}
const raw = { owner: world.owner, county: world.county, counties: world.counties, states: world.states };
const out = (x) => console.log(JSON.stringify(x, (k, v) => (v instanceof Set ? [...v] : v)));
"""

MODEL = DATA + """
const M = await import('./web/js/ext/expedicion/model.js');
const ctx = { lensById, raw, wonders: read('wonders'), novedades: read('novedades').items,
              locale: LANG === 'es' ? 'es-ES' : 'en-IE' };
const pick = (kind, test) => {
  const k = deck.kinds.indexOf(kind), i = deck.piles[kind].findIndex(test);
  return { kind, card: deck.piles[kind][i], n: deck.order.findIndex(([a, b]) => a === k && b === i) + 1 };
};
const store = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) }; };
const blocked = { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } };
"""


def run(script: str, lang: str = "es"):
    res = subprocess.run([NODE, "--input-type=module", "-e", script.replace("__LANG__", json.dumps(lang))],
                         cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE and BUILT, "node is not installed or expediciones.json is not built")
class ModelTest(unittest.TestCase):
    def test_hash_counter_and_wrap(self):
        got = run(MODEL + """
            const s = store();
            const before = M.readCounter(s, 'k');
            M.writeCounter(s, 'k', 12);
            const L = deck.order.length;
            out({ hash: ['12', '1', '0', '-3', 'x', '', null, '1.5'].map(M.parseHash), before, after: M.readCounter(s, 'k'),
                  blocked: [M.readCounter(blocked, 'k'), M.writeCounter(blocked, 'k', 3), M.readCounter(null, 'k')],
                  junk: M.readCounter({ getItem: () => '{"n":"x"}' }, 'k'),
                  wrap: JSON.stringify(M.cardFor(deck, 1)) === JSON.stringify({ ...M.cardFor(deck, L + 1), n: 1 }),
                  first: M.cardFor(deck, 1).kind, L,
                  skip: M.nextTurn(deck, 5, (e) => e.n < 7), none: M.nextTurn(deck, 5, () => true) });
        """)
        self.assertEqual(got["hash"], [12, 1, None, None, None, None, None, None])
        self.assertEqual((got["before"], got["after"]), (0, 12))
        self.assertEqual(got["blocked"], [0, False, 0])
        self.assertEqual(got["junk"], 0)
        self.assertTrue(got["wrap"])
        self.assertEqual(got["first"], "lens")
        self.assertEqual((got["skip"], got["none"]), (7, 5))  # a spoiling card is skipped; all spoiling: stay

    def test_places_fly_to_the_card_and_put_on_its_lens(self):
        got = run(MODEL + """
            const lens = pick('lens', (c) => c.id === 'wind_speed.max.es');
            const prov = pick('lens', (c) => c.states);
            const park = pick('wonder', (c) => c.id === 'pn-teide');
            const cat = pick('wonder', (c) => c.id.startsWith('cat-'));
            const nov = pick('novedad', (c) => c.line != null);
            const p = (e) => M.placeOf(ctx, e);
            out({ lens: p(lens), prov: { ...p(prov), cells: p(prov).cells.size, all: M.placeCells(p(prov), raw.owner).length },
                  park: { lens: p(park).lens, n: p(park).cells.size, few: p(park).few }, cat: [p(cat).cells, cat.card.cell, p(cat).lens],
                  nov: { lens: p(nov).lens, any: p(nov).cells.size + p(nov).states.size > 0 } });
        """)
        self.assertEqual(got["lens"]["lens"], "wind_speed")
        self.assertTrue(got["lens"]["few"])
        self.assertEqual(got["prov"]["cells"], 0)
        self.assertGreater(got["prov"]["all"], 20)  # a province's land, for the spoiler test
        self.assertIsNone(got["park"]["lens"])
        self.assertGreater(got["park"]["n"], 1)  # a park rings the land it covers
        self.assertEqual(got["cat"], [[got["cat"][1]], got["cat"][1], None])
        self.assertTrue(got["nov"]["any"])

    def test_words_of_each_kind_in_spanish(self):
        got = run(MODEL + """
            const w = (kind, test) => M.cardText(ctx, pick(kind, test), deck.floor);
            const id = (i) => w('lens', (c) => c.id === i);
            out({ wind: id('wind_speed.max.es'), income: id('income.max.es'), basque: id('income.max.16'),
                  home: id('home.max.08'), wait: id('surgery_wait.min.es'), comarca: id('livestock.max.02'),
                  rioja: id('tourist_homes.max.17'), dens: id('density.max.es'), spend: id('municipal_spending.max.06'),
                  many: w('lens', (c) => c.level === 'hex' && c.cells?.length > 1),
                  whs: w('wonder', (c) => c.id === 'whs-310'), nat: w('wonder', (c) => c.id === 'whs-1133'),
                  park: w('wonder', (c) => c.id === 'pn-teide'),
                  uni: w('wonder', (c) => c.id.startsWith('univ-')), cat: w('wonder', (c) => c.id.startsWith('cat-')),
                  nov: w('novedad', (c) => c.line != null), head: w('novedad', (c) => c.line == null) });
        """)
        floor = ("Solo cuentan los municipios con 1000 habitantes o más (Padrón de 2025): una regla de las expediciones "
                 "para que un pueblo muy pequeño no encabece una tasa.")
        hexes = "Esta lente mide cada hexágono; el nombre es el del municipio que ocupa la mayor parte de él."
        # one sentence with one rounded figure; the exact figures, Spain's, the notes and the source in the «Ficha» (E369)
        self.assertEqual(got["wind"]["finding"], "En el hexágono de Pájara (Las Palmas) el viento sopla de media a diez metros "
                                                 "por segundo, el más fuerte de España.")
        self.assertEqual(got["wind"]["ficha"], ["El hexágono de Pájara (Las Palmas): 10,0 m/s de media a 100 m",
                                                "España: 5,5 m/s de media a 100 m (media de los hexágonos)", hexes])
        self.assertEqual(got["wind"]["source"]["id"], "wind_speed")
        self.assertEqual(got["income"]["finding"], "En Pozuelo de Alarcón (Madrid), cada vecino tiene de media casi 33.000 euros "
                                                   "netos al año, la renta por persona más alta de España.")
        self.assertEqual(got["income"]["ficha"], ["Pozuelo de Alarcón (Madrid): 32.612\u00a0€ (renta neta por persona)",
                                                  "España: 15.954\u00a0€ (media por habitante de los municipios con dato)", floor])
        self.assertRegex(got["basque"]["finding"], r"^En .+, cada vecino .+, la renta por persona más alta del País Vasco\.$")
        self.assertEqual(got["home"]["finding"], "En la provincia de Guadalajara, una vivienda libre se tasa de media en casi "
                                                 "1800 euros el metro cuadrado, el valor más alto de Castilla-La Mancha.")
        self.assertEqual(got["home"]["ficha"], ["Guadalajara: 1755\u00a0€/m² (valor tasado de la vivienda libre)",
                                                "España: 2355\u00a0€/m²"])
        self.assertEqual(got["wait"]["finding"], "En la Comunidad de Madrid la espera media para operarse es de cincuenta días, "
                                                 "la más corta de España.")
        self.assertEqual(got["comarca"]["finding"], "En la comarca agraria de La Litera (Huesca) pastan más de 140 unidades "
                                                    "ganaderas por kilómetro cuadrado, la mayor densidad de ganado de Aragón.")
        self.assertIn("En Ezcaray (La Rioja) hay unas 53 viviendas turísticas por cada mil vecinos", got["rioja"]["finding"])
        self.assertIn("viven más de 21.000 personas por kilómetro cuadrado", got["dens"]["finding"])
        self.assertEqual(got["dens"]["ficha"][0], "El hexágono de Barcelona (Barcelona): 21.220 habitantes / km²")  # in full
        self.assertIn("Noja (Cantabria): 5243\u00a0€ (gasto no financiero por habitante)", got["spend"]["ficha"])
        self.assertIn("los hexágonos de ", got["many"]["finding"])
        self.assertEqual(got["whs"]["finding"], "La expedición llega a Cueva de Altamira y arte rupestre paleolítico del norte "
                                                "de España, en la lista del Patrimonio Mundial por su valor cultural.")
        self.assertEqual(got["whs"]["ficha"], ["Sitio n.º 310 de la lista de la UNESCO.",
                                               "Wikidata registra 19 elementos de este sitio en España."])
        self.assertTrue(got["nat"]["finding"].endswith("por su valor natural."))
        self.assertEqual(got["whs"]["source"], {"source": "wikidata_es"})
        self.assertEqual(got["park"]["finding"], "En un año pasaron por el Parque Nacional del Teide más de cinco millones de "
                                                 "visitantes, más que por ningún otro Parque Nacional.")
        self.assertEqual(got["park"]["ficha"], ["5.113.021 visitantes en 2025, de 15.810.283 en toda la Red de Parques "
                                                "Nacionales."])
        self.assertRegex(got["uni"]["finding"], r"^En la .+ estudian (casi|más de|unas) [\d.]+ personas\.$")
        self.assertRegex(got["uni"]["ficha"][0], r"^[\d.]+ estudiantes de grado, máster y doctorado en el curso 2024-2025\.$")
        self.assertRegex(got["cat"]["finding"], r"^La expedición se detiene ante la .+, en .+ \(.+\)\.$")
        self.assertEqual(got["cat"]["ficha"], ["Catedral o concatedral según Wikidata: una de las 81 del mapa fuera de un "
                                               "sitio del Patrimonio Mundial."])
        self.assertTrue(got["nov"]["finding"].startswith("Novedad de los datos: "))
        self.assertTrue(got["nov"]["ficha"][0].startswith("En el mapa: "))
        self.assertEqual(got["head"]["ficha"], [])
        self.assertTrue(got["head"]["novedad"])

    def test_every_community_has_both_forms_and_no_card_reads_de_without_an_article(self):
        got = run(MODEL + """
            const { t } = await import('./web/js/i18n.js');
            const codes = [...new Set(read('states').map((s) => s.community.code))].sort();
            const findings = deck.piles.lens.map((c) => M.cardText(ctx, { kind: 'lens', card: c }, deck.floor).finding);
            out({ codes, names: codes.map((c) => t(`expedicion.community.${c}`)), of: codes.map((c) => t(`expedicion.of.${c}`)),
                  findings });
        """)
        self.assertEqual(len(got["codes"]), 19)
        for code, name, of in zip(got["codes"], got["names"], got["of"]):
            self.assertNotIn("expedicion.", name + of, code)
        bad = r"\bde (País Vasco|Comunidad|Región|Principado|Comunitat|Illes)\b|Castilla - La Mancha"
        self.assertFalse([f for f in got["findings"] if __import__("re").search(bad, f)])
        self.assertFalse([f for f in got["findings"] if "expedicion." in f or "{" in f])

    def test_words_in_english(self):
        got = run(MODEL + """
            const w = (kind, test) => M.cardText(ctx, pick(kind, test), deck.floor);
            out({ wind: w('lens', (c) => c.id === 'wind_speed.max.es'), income: w('lens', (c) => c.id === 'income.max.es'),
                  wait: w('lens', (c) => c.id === 'surgery_wait.min.es'), park: w('wonder', (c) => c.id === 'pn-teide'),
                  basque: w('lens', (c) => c.id === 'income.max.16'), whs: w('wonder', (c) => c.id === 'whs-310') });
        """, lang="en")
        self.assertEqual(got["wind"]["finding"], "In the hex of Pájara (Las Palmas), the wind blows at ten metres per second "
                                                 "on average, the strongest in Spain.")
        self.assertEqual(got["wind"]["ficha"][:2], ["The hex of Pájara (Las Palmas): 10.0 m/s mean at 100 m",
                                                    "Spain: 5.5 m/s mean at 100 m (mean of the hexes)"])
        self.assertEqual(got["income"]["finding"], "In Pozuelo de Alarcón (Madrid), each resident has almost 33,000 euros a year "
                                                   "after tax on average, the highest income per person in Spain.")
        self.assertEqual(got["income"]["ficha"][2], "Only municipalities with 1,000 residents or more count (2025 Padrón), a "
                                                    "rule of this feature so a tiny village cannot top a rate.")
        self.assertIn("the highest income per person in the Basque Country.", got["basque"]["finding"])
        self.assertEqual(got["wait"]["finding"], "In the Community of Madrid, the average wait for surgery is fifty days, the "
                                                 "shortest in Spain.")
        self.assertEqual(got["park"]["finding"], "In a year, over five million visitors came to the Parque Nacional del Teide, "
                                                 "more than to any other National Park.")
        self.assertEqual(got["park"]["ficha"], ["5,113,021 visitors in 2025, of 15,810,283 across the whole National Parks "
                                                "network."])
        self.assertEqual(got["whs"]["ficha"][1], "Wikidata lists 19 items of this site in Spain.")


# The chronicler (cronista.js) on the real deck: `fog(f)` is the fog per province with every land hex of province p
# explored when f(p) is true, `prov(e)` a card's province.
CRONISTA = MODEL + """
const C = await import('./web/js/ext/expedicion/cronista.js');
const totals = world.states.map((_, p) => world.owner.filter((o) => o === p).length);
const fog = (f = () => false) => totals.map((total, p) => ({ explored: f(p) === true ? total : f(p) || 0, total }));
const prov = (e) => world.owner[e.card.cell];
const firsts = C.firstPositions(deck);
const base = { owner: world.owner, fog: fog() };
const brief = (g) => ({ n: g.n, kind: g.kind, key: g.key, prov: prov(g), why: g.why, refill: g.refill, lens: g.card.lens ?? null });
"""


@unittest.skipUnless(NODE and BUILT, "node is not installed or expediciones.json is not built")
class CronistaTest(unittest.TestCase):
    def test_untouched_fog_starts_with_expedition_one(self):
        got = run(CRONISTA + """
            const g = C.pick(deck, base);
            out({ ...brief(g), key1: C.cardKey(M.cardFor(deck, 1).kind, M.cardFor(deck, 1).card), distinct: firsts.size,
                  line: C.whyKey(g.why) });
        """)
        self.assertEqual(got["n"], 1)
        self.assertEqual(got["key"], got["key1"])
        self.assertTrue(got["why"]["untouched"] and got["why"]["max"] and got["why"]["newLens"])
        self.assertEqual(got["line"], "expedicion.cronista.new")
        self.assertEqual(got["distinct"], 628)  # the cards of expediciones.json (docs/SPAIN.md quotes the same count)

    def test_the_foggiest_province_with_a_card_of_the_slot_wins(self):
        got = run(CRONISTA + """
            // Every province explored but the one of the 30th lens card, half of the one of the 40th
            const lensAt = (i) => [...firsts.values()].filter((e) => e.kind === 'lens')[i];
            const a = prov(lensAt(30)), b = prov(lensAt(40));
            const half = fog((p) => (p === a ? 0 : p === b ? Math.floor(totals[p] / 2) : true));
            const one = C.pick(deck, { ...base, fog: half });
            const two = C.pick(deck, { ...base, fog: half, prev: a });
            const none = C.pick(deck, { ...base, fog: fog(() => true) });
            out({ a, b, one: brief(one), two: brief(two), none: brief(none), keys: [one, two, none].map((g) => C.whyKey(g.why)) });
        """)
        self.assertEqual((got["one"]["prov"], got["one"]["kind"]), (got["a"], "lens"))
        self.assertTrue(got["one"]["why"]["untouched"])
        self.assertEqual(got["two"]["prov"], got["b"])  # the previous card's province is skipped
        self.assertFalse(got["two"]["why"]["max"])
        self.assertEqual(got["none"]["n"], 1)  # no fog anywhere: firstN decides
        self.assertEqual(got["keys"], ["expedicion.cronista.new", "expedicion.cronista.other", None])

    def test_an_unseen_lens_goes_first_then_firstN(self):
        got = run(CRONISTA + """
            const lens1 = M.cardFor(deck, 1).card.lens;
            const seen = C.pick(deck, { ...base, lenses: [lens1] });
            const all = [...new Set(deck.piles.lens.map((c) => c.lens))];
            const every = C.pick(deck, { ...base, lenses: all });
            out({ lens1, seen: brief(seen), every: brief(every) });
        """)
        self.assertNotEqual(got["seen"]["lens"], got["lens1"])
        self.assertTrue(got["seen"]["why"]["newLens"])
        self.assertEqual(got["every"]["n"], 1)  # every lens seen: firstN decides
        self.assertFalse(got["every"]["why"]["newLens"])

    def test_no_card_twice_in_a_lap_no_province_twice_running_and_the_fixed_counter_counts(self):
        got = run(CRONISTA + """
            const fixedKeys = [1, 2, 3, 4, 5].map((n) => C.cardKey(M.cardFor(deck, n).kind, M.cardFor(deck, n).card));
            const fixed = C.pick(deck, { ...base, sent: 5 });
            // a later lap of the kind: the fixed counter no longer counts, so card 1 can come again
            const later = C.pick(deck, { ...base, sent: 5, laps: { lens: 1 } });
            let log = { v: 2, laps: {}, k: 0, p: -1, dealt: [], at: {}, lenses: [] };
            const keys = [], kinds = [], provs = [];
            let runs = 0, refills = 0;
            for (let i = 0; i < 1400; i++) {
              const g = C.pick(deck, { ...base, dealt: log.dealt, laps: log.laps, prev: log.p, k: log.k });
              if (prov(g) === log.p) runs++;
              if (g.refill) refills++;
              keys.push(g.key); kinds.push(g.kind);
              log = C.afterDeal(log, g, prov(g));
            }
            // in each kind's lap of its pile's size, every card once
            const laps = {};
            for (const kind of deck.kinds) {
              const mine = keys.filter((k) => C.kindOf(k) === kind), size = deck.piles[kind].length;
              laps[kind] = mine.length >= size && new Set(mine.slice(0, size)).size === size;
            }
            const windows = [];
            for (let i = 0; i + 14 <= kinds.length; i++) {
              const w = kinds.slice(i, i + 14);
              windows.push(['lens', 'wonder', 'novedad'].map((x) => w.filter((y) => y === x).length).join('/'));
            }
            const novedadGaps = kinds.flatMap((x, i) => (x === 'novedad' ? [i] : [])).slice(1).map((i, j, a) => i - (j ? a[j - 1] : kinds.indexOf('novedad')));
            out({ fixed: fixed.key, fixedKeys, later: later.key, runs, refills, laps, windows: [...new Set(windows)], gaps: [...new Set(novedadGaps)],
                  lens: [...new Set(keys.filter((k) => k.startsWith('lens:')))].length });
        """)
        self.assertNotIn(got["fixed"], got["fixedKeys"])
        self.assertEqual(got["later"], got["fixedKeys"][0])
        self.assertEqual(got["laps"], {"lens": True, "wonder": True, "novedad": True})
        self.assertEqual(got["windows"], ["8/5/1"])  # every 14 in a row hold the pattern's mix, through a whole round
        self.assertEqual(got["gaps"], [14])  # What's new comes every 14, long after its 13 cards were first dealt
        self.assertEqual(got["lens"], 451)
        self.assertEqual(got["runs"], 0)  # never two in one province running
        self.assertGreater(got["refills"], 0)

    def test_slots_follow_the_pattern_and_a_kind_starts_again_on_its_own(self):
        got = run(CRONISTA + """
            const kinds = deck.pattern.map((_, k) => C.pick(deck, { ...base, k }).kind);
            const novedades = [...firsts.values()].filter((e) => e.kind === 'novedad').map((e) => e.key);
            const lenses = [...firsts.values()].filter((e) => e.kind === 'lens').slice(0, 9).map((e) => e.key);
            const slot = deck.pattern.indexOf('novedad');
            const again = C.pick(deck, { ...base, k: slot, dealt: [...novedades, ...lenses] });
            const log = C.afterDeal({ v: 2, laps: {}, k: slot, p: -1, dealt: [...novedades, ...lenses], at: {}, lenses: [] }, again, prov(again), 30);
            // a deck with no novedad at all: the slot takes another kind
            const k = deck.kinds.indexOf('novedad');
            const bare = { ...deck, order: deck.order.filter(([a]) => a !== k) };
            const other = C.pick(bare, { ...base, k: slot });
            out({ kinds, pattern: deck.pattern, again: brief(again), log, other: other.kind });
        """)
        self.assertEqual(got["kinds"], got["pattern"])
        self.assertEqual((got["again"]["kind"], got["again"]["refill"]), ("novedad", True))
        self.assertEqual(got["log"]["laps"], {"novedad": 1})
        self.assertEqual(len(got["log"]["dealt"]), 10)  # the nine lens cards and the new lap's first novedad
        self.assertEqual(got["log"]["k"], got["pattern"].index("novedad") + 1)
        self.assertEqual(sorted(got["log"]["at"].values()), [0] * 9 + [30])  # the fixed counter at each deal
        self.assertNotEqual(got["other"], "novedad")

    def test_a_card_over_several_provinces_is_ranked_and_named_by_all_of_them(self):
        got = run(CRONISTA + """
            const provs = (e) => M.placeProvinces(M.placeOf(ctx, e), world.owner);
            const donana = firsts.get('wonder:pn-donana'), airports = firsts.get('novedad:aeropuertos-2025:');
            const at = (name) => world.states.findIndex((s) => s.name === name);
            const huelva = at('Huelva'), sevilla = at('Sevilla');
            // Sevilla explored, Huelva untouched, everything else explored: the park's fog is Huelva's share of its hexes
            const f = fog((p) => p !== huelva);
            const k = deck.pattern.indexOf('wonder');
            const wonders = [...firsts.values()].filter((e) => e.kind === 'wonder' && e.key !== donana.key).map((e) => e.key);
            const g = C.pick(deck, { ...base, fog: f, provs, k, dealt: wonders });
            const wide = C.pick(deck, { ...base, provs, k: deck.pattern.indexOf('novedad'),
              dealt: [...firsts.values()].filter((e) => e.kind === 'novedad' && e.key !== airports.key).map((e) => e.key) });
            out({ donana: provs(donana).map((p) => world.states[p].name), g: brief(g), key: C.whyKey(g.why),
                  wide: brief(wide), wideKey: C.whyKey(wide.why), airports: provs(airports).length, huelva, sevilla });
        """)
        self.assertEqual(got["donana"], ["Huelva", "Sevilla"])  # most of the park first
        self.assertEqual(got["g"]["key"], "wonder:pn-donana")
        self.assertEqual(got["g"]["why"]["provs"], [got["huelva"], got["sevilla"]])
        self.assertTrue(0 < got["g"]["why"]["fog"] < 1)
        self.assertEqual(got["key"], "expedicion.cronista.other")
        self.assertEqual(got["wide"]["key"], "novedad:aeropuertos-2025:")
        self.assertGreater(got["airports"], 3)
        self.assertEqual(got["wideKey"], "expedicion.cronista.new")  # ranked by all its provinces, untouched

    def test_spoiling_cards_are_skipped_and_it_is_deterministic(self):
        got = run(CRONISTA + """
            const first = C.pick(deck, base);
            const spoiled = C.pick(deck, { ...base, spoils: (e) => e.n === first.n });
            const everything = C.pick(deck, { ...base, spoils: () => true });
            const again = [1, 2, 3].map(() => C.pick(deck, { ...base, k: 3, prev: 7 }).key);
            out({ first: first.n, spoiled: spoiled.n, everything: everything.n, again,
                  random: readFileSync('web/js/ext/expedicion/cronista.js', 'utf8').includes('Math.random') });
        """)
        self.assertNotEqual(got["spoiled"], got["first"])
        self.assertEqual(got["everything"], got["first"])  # all spoil: the best one anyway, as nextTurn
        self.assertEqual(len(set(got["again"])), 1)
        self.assertFalse(got["random"])

    def test_the_fixed_order_skips_what_the_chronicler_dealt_in_an_open_lap(self):
        got = run(CRONISTA + """
            const novedades = [...firsts.values()].filter((e) => e.kind === 'novedad').map((e) => e.key);
            const key1 = C.cardKey(M.cardFor(deck, 1).kind, M.cardFor(deck, 1).card);
            const some = C.dealtNow(deck, { dealt: [key1, novedades[0]] });
            const full = C.dealtNow(deck, { dealt: [key1, ...novedades] });
            out({ some: [...some], full: [...full], key1, nov: novedades[0] });
        """)
        self.assertEqual(sorted(got["some"]), sorted([got["key1"], got["nov"]]))
        self.assertEqual(got["full"], [got["key1"]])  # every novedad dealt: the lap is over, they come back

    def test_a_dealt_card_is_skipped_only_in_the_fixed_lap_it_was_dealt_in(self):
        got = run(CRONISTA + """
            const L = deck.order.length, key1 = C.cardKey(M.cardFor(deck, 1).kind, M.cardFor(deck, 1).card);
            const log = { dealt: [key1], at: { [key1]: 0 } };
            const late = { dealt: [key1], at: { [key1]: L + 3 } };
            const skip = C.dealtBefore(deck, log), skipLate = C.dealtBefore(deck, late);
            out({ L, now: [skip(key1, 1), skip(key1, L), skip(key1, L + 1), skip('lens:other', 1)],
                  late: [skipLate(key1, L), skipLate(key1, L + 4), skipLate(key1, 2 * L + 1)] });
        """)
        self.assertEqual(got["now"], [True, True, False, False])  # the fixed order's next lap deals it again
        self.assertEqual(got["late"], [False, True, False])

    def test_a_link_back_to_a_dealt_card_is_the_chroniclers(self):
        got = run(CRONISTA + """
            const wonder = [...firsts.values()].find((e) => e.kind === 'wonder');
            const again = deck.order.findIndex(([k, i], at) => at + 1 > wonder.n && deck.kinds[k] === 'wonder'
              && C.cardKey('wonder', deck.piles.wonder[i]) === wonder.key) + 1;
            const log = { dealt: [wonder.key] };
            out({ first: C.dealtHere(deck, log, wonder.n), again: again > 0 && C.dealtHere(deck, log, again),
                  other: C.dealtHere(deck, log, wonder.n + 1), none: C.dealtHere(deck, { dealt: [] }, wonder.n) });
        """)
        # only the card's first place, which the chronicler's hash carries; a later place is the fixed order's
        self.assertEqual(got, {"first": True, "again": False, "other": False, "none": False})

    def test_the_log_merges_tabs_and_survives_blocked_storage_and_garbage(self):
        got = run(CRONISTA + """
            const s = store();
            const a = C.writeLog(s, 'k', { v: 2, laps: {}, k: 3, p: 4, dealt: ['lens:a', 'wonder:b'], at: { 'lens:a': 2, 'wonder:b': 5 },
                                           lenses: ['bars'] });
            const b = C.writeLog(s, 'k', { v: 2, laps: {}, k: 1, p: 9, dealt: ['lens:c', 'lens:a'], at: { 'lens:c': 1, 'lens:a': 4 },
                                           lenses: ['income'] });
            const newer = C.writeLog(s, 'k', { v: 2, laps: { lens: 1 }, k: 5, p: 7, dealt: ['lens:z'], at: { 'lens:z': 9 }, lenses: [] });
            const full = { getItem: () => null, setItem() { throw new Error('QuotaExceededError'); } };
            const junk = ['{', 'null', '{"v":1,"r":0,"k":1,"dealt":[],"lenses":[]}',
                          '{"v":2,"laps":{},"k":-1,"p":-1,"dealt":[],"at":{},"lenses":[]}',
                          '{"v":2,"laps":{"lens":-1},"k":1,"p":-1,"dealt":[],"at":{},"lenses":[]}',
                          '{"v":2,"laps":{},"k":1,"p":-2,"dealt":[],"at":{},"lenses":[]}',
                          '{"v":2,"laps":{},"k":1,"p":-1,"dealt":[3],"at":{},"lenses":[]}',
                          '{"v":2,"laps":{},"k":1,"p":-1,"dealt":[],"lenses":[]}',
                          '{"v":2,"laps":{},"k":1,"p":-1,"dealt":[],"at":{"lens:a":-1},"lenses":[]}'].map((x) => C.readLog({ getItem: () => x }, 'k'));
            out({ b, newer, stored: C.readLog(s, 'k'), blocked: [C.readLog(blocked, 'k'), C.writeLog(blocked, 'k', a), C.writeLog(full, 'k', a)],
                  junk });
        """)
        empty = {"v": 2, "laps": {}, "k": 0, "p": -1, "dealt": [], "at": {}, "lenses": []}
        # the larger fixed counter of a card both tabs dealt
        self.assertEqual(got["b"], {"v": 2, "laps": {}, "k": 3, "p": 4, "dealt": ["lens:c", "lens:a", "wonder:b"],
                                    "at": {"lens:c": 1, "lens:a": 4, "wonder:b": 5}, "lenses": ["income", "bars"]})
        # a new lap of lenses drops the lens cards of the lap before and keeps the wonder's
        self.assertEqual(got["newer"], {"v": 2, "laps": {"lens": 1}, "k": 5, "p": 7, "dealt": ["lens:z", "wonder:b"],
                                        "at": {"lens:z": 9, "wonder:b": 5}, "lenses": ["income", "bars"]})
        self.assertEqual(got["stored"], got["newer"])
        self.assertEqual(got["blocked"][0], empty)
        self.assertEqual(got["blocked"][1]["dealt"], ["lens:a", "wonder:b"])  # kept in memory
        self.assertEqual(got["blocked"][2]["k"], 3)
        self.assertEqual(got["junk"], [empty] * 9)

    def test_why_key(self):
        got = run(CRONISTA + """
            out([{ provs: [1], untouched: true, fog: 1, max: true }, { provs: [1], fog: 0.5, max: true },
                 { provs: [1, 2], fog: 0.5, max: false }, { provs: [1, 2, 3], fog: 0, max: true },
                 { provs: [1, 2, 3, 4], untouched: true, fog: 1, max: true }].map(C.whyKey));
        """)
        # no fog in its provinces: the fog was not the reason, so no reason is given
        self.assertEqual(got, ["expedicion.cronista.new", "expedicion.cronista.most", "expedicion.cronista.other", None,
                               "expedicion.cronista.new"])


# index.js on a stand-in app: the real emitter and hash state of app/api.js, a top bar and a lens dock of plain objects,
# a card that records its HTML, and app.fitBounds, setLens and setHighlight recorded.
APP = DATA + BROWSER + """
const mem = new Map(globalThis.SAVED ? [['spainciv.expedicion', globalThis.SAVED]] : []);
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: globalThis.BLOCKED
  ? { getItem() { throw new Error('SecurityError'); }, setItem() { throw new Error('SecurityError'); } }
  : { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)) } });
const el = (tag) => { const e = node(); e.tag = tag; e.kids = []; e.removed = false; e.remove = () => (e.removed = true);
  e.insertBefore = (k) => e.kids.unshift(k); e.appendChild = (k) => (e.kids.push(k), k); e.getBoundingClientRect = () => ({ width: 320, height: 200, top: 400 }); return e; };
const body = el('body'), lensDock = el('div');
Object.assign(globalThis.document, { body, head: el('head'), createElement: el, getElementById: (id) => (id === 'lens-dock' ? lensDock : null) });
globalThis.matchMedia = () => ({ matches: false });
const { createEmitter, createHashState } = await import('./web/js/app/api.js');
const state = { lens: null, highlight: null };
const app = createEmitter();
const log = { lens: [], fits: [], reveals: [], toasts: [], remember: [], diary: [] };
let top = null;
function setLens(ref) {
  const lens = ref == null ? null : typeof ref === 'string' ? lensById.get(ref) || null : ref;
  if (lens === state.lens) return;
  state.lens = lens;
  log.lens.push(lens?.id ?? null);
  url.schedule();
}
const url = createHashState({ knows: (id) => lensById.has(id), read: () => ({ lens: state.lens?.id || null, at: globalThis.AT ?? null }),
  apply(p) { setLens(p.lens ? lensById.get(p.lens) || null : null); } });
const SPOIL = globalThis.SPOIL;
Object.assign(app, {
  lensById, state, setLens: (ref, o = {}) => { log.remember.push(o.remember !== false); setLens(ref); }, w: { raw }, data: { lenses: lensFile, sources: read('sources'), states: read('states') },
  hash: { register: url.register, update: url.schedule, value: url.value },
  setHighlight(h) { state.highlight = h; }, highlightBounds: (m) => (m ? { x0: 0, y0: 0, x1: 1, y1: 1 } : null),
  fitBounds(x0, y0, x1, y1, o) { log.fits.push(o); }, cam: { scale: 1, w: 1440, h: 900 }, visibleArea: () => ({ x0: 0, y0: 40, x1: 1440, y1: 900 }),
  loadData: async (n) => (log.loads = [...(log.loads ?? []), n], app.data[n] = read(n)),
  // The game's hooks: spoils near SPOIL's cells, and the diary's log recorded.
  game: { ...(SPOIL ? { spoils: (cells) => cells.some((c) => SPOIL.includes(c)) } : {}), log: (e) => (log.diary.push(e), true) },
  ui: { addTopButton: (o) => (top = Object.assign(el('button'), { opts: o })), toast: (m) => log.toasts.push(m),
        mapToggles: () => [{ id: 'explore', on: false }] },
});
app.on('reveal', (e) => log.reveals.push(e.cell));
const tick = () => new Promise((r) => setTimeout(r, 0));
const settle = async () => { for (let k = 0; k < 4; k++) await tick(); url.flush(); };
const go = async (hash = '') => { location.hash = hash; stack[at] = hash; url.applyCurrent(true);
  (await import('./web/js/ext/expedicion/index.js')).install(app); url.settle(); await settle(); };
const card = () => body.kids.find((k) => !k.removed && k.className === 'panel float-card xp-card') ?? null;
const press = async () => { top.opts.onClick(); await settle(); };
const clickCard = async (attr, value = '') => { card().on[0]({ target: { closest: () => ({ hasAttribute: (a) => a === attr,
  getAttribute: (a) => (a === attr ? value : null) }) } }); await settle(); };
const entry = (n) => { const [k, i] = deck.order[(n - 1) % deck.order.length]; return { kind: deck.kinds[k], card: deck.piles[deck.kinds[k]][i] }; };
"""


def run_app(body: str, lang: str = "es", **globals_):
    pre = "".join(f"globalThis.{k} = {json.dumps(v)};\n" for k, v in globals_.items())
    return run(pre + APP + body, lang)


@unittest.skipUnless(NODE and BUILT, "node is not installed or expediciones.json is not built")
class ExtensionTest(unittest.TestCase):
    def test_no_button_without_the_data(self):
        got = run(DATA.replace("data: ['expediciones', ", "data: [") + BROWSER + """
            let made = 0;
            const app = { ui: { addTopButton: () => made++ } };
            (await import('./web/js/ext/expedicion/index.js')).install(app);
            out({ made });
        """)
        self.assertEqual(got["made"], 0)

    def test_a_click_sends_the_next_expedition_and_the_next_click_moves_on(self):
        got = run_app("""
            await go();
            const label = top.innerHTML, dock = lensDock.kids.length;
            await press();
            const one = { html: card().innerHTML, hash: location.hash, saved: mem.get('spainciv.expedicion'), lens: [...log.lens],
                          fits: log.fits.length, hl: !!state.highlight, label: top.innerHTML };
            await new Promise((r) => setTimeout(r, 1700));      // no camera event: the fallback reveals
            const reveals = [...log.reveals];
            await clickCard('data-next');
            app.emit('camera', { moving: true });
            app.emit('camera', { moving: false });              // the flight landed
            out({ label, dock, one, reveals, two: { hash: location.hash, saved: mem.get('spainciv.expedicion'), reveals: log.reveals,
                  kinds: [entry(1).kind, entry(2).kind], lens1: entry(1).card.lens ?? null, cells: [entry(1).card.cell, entry(2).card.cell], lens: log.lens } });
        """)
        self.assertIn("Expedición 1", got["label"])
        self.assertEqual(got["dock"], 1)  # the phone copy in the lens dock
        self.assertIn("Expedición 1", got["one"]["html"])
        self.assertIn("Otra expedición", got["one"]["html"])
        # the finding, then the closed «Ficha» with the exact figures and the source (E369)
        self.assertRegex(got["one"]["html"], r'<p class="xp-find">[^<]+</p>\s*<details class="xp-ficha"><summary>Ficha</summary>'
                                             r'<p class="xp-fine">')
        self.assertNotIn("<details class=\"xp-ficha\" open", got["one"]["html"])
        self.assertIn("Con «España por descubrir» encendido", got["one"]["html"])  # the fog toggle is off
        self.assertIn("expedicion=1", got["one"]["hash"])
        self.assertEqual(json.loads(got["one"]["saved"]), {"n": 1})
        self.assertEqual(got["one"]["fits"], 1)
        self.assertTrue(got["one"]["hl"])
        self.assertIn("Expedición 2", got["one"]["label"])
        self.assertEqual(got["one"]["lens"][:1], [got["two"]["lens1"]] if got["two"]["kinds"][0] == "lens" else [])
        self.assertEqual(got["reveals"], [got["two"]["cells"][0]])
        self.assertIn("expedicion=2", got["two"]["hash"])
        self.assertEqual(json.loads(got["two"]["saved"]), {"n": 2})
        self.assertEqual(got["two"]["reveals"], got["two"]["cells"])
        if got["two"]["kinds"] == ["lens", "wonder"]:
            self.assertEqual(got["two"]["lens"][-1], None)  # the lens card 1 put on came off

    def test_a_link_opens_its_card_without_touching_the_counter_and_esc_closes(self):
        got = run_app("""
            await go('#expedicion=12');
            const html = card()?.innerHTML ?? '', saved = mem.get('spainciv.expedicion'), label = top.innerHTML;
            const consumed = app.emit('escape', {});
            await settle();
            out({ html, saved, label, consumed, open: !!card(), hash: location.hash });
        """, SAVED=json.dumps({"n": 40}))
        self.assertIn("Expedición 12", got["html"])
        self.assertEqual(json.loads(got["saved"]), {"n": 40})
        self.assertIn("Expedición 41", got["label"])
        self.assertTrue(got["consumed"])
        self.assertFalse(got["open"])
        self.assertNotIn("expedicion", got["hash"])

    def test_a_spoiling_card_is_skipped_by_the_button_and_a_link_shows_the_note(self):
        got = run_app("""
            const cellOf = (n) => { const e = entry(n); return e.card.cells?.[0] ?? e.card.cell; };
            await go();
            out({ c1: cellOf(1) });
        """)
        spoil = [got["c1"]]
        got = run_app("""
            await go();
            await press();
            const after = mem.get('spainciv.expedicion');
            const html = card().innerHTML;
            location.hash = '#expedicion=1'; listeners.hashchange.forEach((f) => f()); await settle();
            out({ after, html, link: card().innerHTML, fits: log.fits.length });
        """, SPOIL=spoil)
        self.assertEqual(json.loads(got["after"]), {"n": 2})  # card 1 would give today's hex away
        self.assertIn("Expedición 2", got["html"])
        self.assertIn("pasa cerca del hexágono de hoy de «Adivina el hexágono»", got["link"])
        self.assertEqual(got["fits"], 1)  # the note does not fly

    def test_each_expedition_sent_is_logged_in_the_game_diary_and_a_link_is_not(self):
        got = run_app("""
            await go('#expedicion=12');                      // a link opens a card: nothing sent, nothing logged
            const fromLink = log.diary.length;
            await press(); await press();
            const { dayNumber } = await import('./web/js/day.js');
            const { cardPrint } = await import('./web/js/ext/expedicion/model.js');
            out({ fromLink, diary: log.diary, day: dayNumber(), want: [1, 2].map((n) => ({ kind: entry(n).kind, id: entry(n).card.id,
                  line: entry(n).card.line ?? null, fp: cardPrint(entry(n).card) })) });
        """)
        self.assertEqual(got["fromLink"], 0)
        self.assertEqual(got["diary"], [{"k": "xp", "day": got["day"], "n": n, "from": n, **w}
                                        for n, w in zip((1, 2), got["want"])])

    def test_a_skipped_card_is_logged_with_the_number_the_button_showed(self):
        got = run_app("""
            const cellOf = (n) => { const e = entry(n); return e.card.cells?.[0] ?? e.card.cell; };
            await go();
            out({ c1: cellOf(1) });
        """)
        got = run_app("""
            await go();
            await press();
            out({ diary: log.diary, saved: mem.get('spainciv.expedicion') });
        """, SPOIL=[got["c1"]])
        self.assertEqual(json.loads(got["saved"]), {"n": 2})
        self.assertEqual([(e["n"], e["from"]) for e in got["diary"]], [(2, 1)])  # no. 1 was skipped, never sent

    def test_a_double_click_sends_one_expedition_and_the_fog_line_shows_once(self):
        got = run_app("""
            await go();
            top.opts.onClick(); top.opts.onClick();          // before the deck has loaded
            await settle();
            const one = { html: card().innerHTML, saved: mem.get('spainciv.expedicion') };
            await press();
            out({ one, two: card().innerHTML, remember: log.remember, kinds: [entry(1).kind, entry(2).kind] });
        """)
        self.assertEqual(json.loads(got["one"]["saved"]), {"n": 1})
        self.assertIn("Expedición 1", got["one"]["html"])
        self.assertIn("Con «España por descubrir» encendido", got["one"]["html"])
        self.assertIn("Expedición 2", got["two"])
        self.assertNotIn("Con «España por descubrir» encendido", got["two"])  # once a page
        self.assertTrue(got["remember"])
        self.assertNotIn(True, got["remember"])  # an expedition's lens never takes a quick-lens slot

    def test_open_in_novedades_keeps_the_camera(self):
        got = run_app("""
            const k = deck.kinds.indexOf('novedad');
            const n = deck.order.findIndex(([a]) => a === k) + 1;
            await go(`#at=802,256,2.79&expedicion=${n}`);
            const id = entry(n).card.id, html = card().innerHTML;
            await clickCard('data-open', id);
            out({ id, html, hash: location.hash });
        """, AT=[802, 256, 2.79])  # the camera, which main.js keeps in the hash
        self.assertIn(f'data-open="{got["id"]}"', got["html"])
        self.assertIn("at=802,256,2.79", got["hash"])
        self.assertIn(f"novedades={got['id']}", got["hash"])

    def test_without_storage_the_counter_lasts_the_page(self):
        got = run_app("""
            await go();
            await press(); await press();
            out({ html: card().innerHTML, label: top.innerHTML });
        """, BLOCKED=True)
        self.assertIn("Expedición 2", got["html"])
        self.assertIn("Expedición 3", got["label"])

    def test_the_chronicler_deals_while_the_fog_is_on(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const totals = raw.states.map((_, p) => raw.owner.filter((o) => o === p).length);
            const explored = totals.map(() => 0);
            let on = true;
            app.explore = { on: () => on, fog: () => (on ? totals.map((total, p) => ({ explored: explored[p], total })) : null) };
            await go();
            const label = top.innerHTML, title = top.title;
            await press();
            const nOf = (h) => Number(h.match(/expedicion=(\\d+)/)[1]);
            const keyOf = (n) => C.cardKey(entry(n).kind, entry(n).card);
            const provOf = (n) => raw.owner[entry(n).card.cell];
            const one = { html: card().innerHTML, hash: location.hash, log: JSON.parse(mem.get('spainciv.cronista')),
                          counter: mem.get('spainciv.expedicion') ?? null };
            const p1 = provOf(nOf(one.hash));
            // its province explored and one hex of every other: the foggiest is the largest, which card 2 is not in
            for (let p = 0; p < totals.length; p++) explored[p] = p === p1 ? totals[p] : 1;
            await clickCard('data-next');
            const two = { html: card().innerHTML, hash: location.hash, log: JSON.parse(mem.get('spainciv.cronista')) };
            const n2 = nOf(two.hash), p2 = provOf(n2);
            explored[p2] = totals[p2];
            await clickCard('data-next');
            const three = { html: card().innerHTML, n: nOf(location.hash) };
            app.emit('lens', lensById.get('bars'));
            const lenses = JSON.parse(mem.get('spainciv.cronista')).lenses;
            on = false; app.emit('explore', { on });
            const offLabel = top.innerHTML;
            // the fixed order's next card: past the three the chronicler dealt and the province of the one on screen
            const dealt = [keyOf(nOf(one.hash)), keyOf(n2), keyOf(three.n)];
            let m = 1;
            while (dealt.includes(keyOf(m)) || provOf(m) === provOf(three.n)) m++;
            await press();
            out({ label, title, one, two, p2, p1, lenses, offLabel, m, dealt, n2, fixed2: keyOf(2), n3: three.n,
                  diary: log.diary.map((e) => [e.n, e.from, e.cronista ?? false]),
                  off: { html: card().innerHTML, counter: mem.get('spainciv.expedicion'), key: keyOf(nOf(location.hash)) },
                  three: three.html });
        """)
        self.assertIn('<span class="lbl">Expedición</span>', got["label"])
        self.assertIn("el cronista elige adónde", got["title"])
        self.assertIn('<span class="xp-kicker">Expedición · la elige el cronista</span>', got["one"]["html"])
        self.assertNotIn("xp-why", got["one"]["html"])  # the fixed order's card 1 too: the fog changed nothing
        self.assertIn("expedicion=1", got["one"]["hash"])  # the card's number stays in the link
        self.assertIsNone(got["one"]["counter"])  # the fixed counter is not touched
        self.assertEqual((got["one"]["log"]["k"], len(got["one"]["log"]["dealt"]), got["one"]["log"]["p"]),
                         (1, 1, got["p1"]))
        self.assertNotEqual(got["p2"], got["p1"])
        self.assertNotEqual(got["dealt"][1], got["fixed2"])
        self.assertIn('<p class="xp-why">El cronista te manda aquí: ningún sitio tiene más niebla.', got["two"]["html"])
        self.assertEqual(got["two"]["log"]["k"], 2)
        self.assertNotIn("ningún sitio", got["three"])  # the same reason as the line before is not said again
        # the game's diary logs the chronicler's cards as its own, with from = n (the fixed counter did not move), and
        # the fixed order's card after them with the counter's next number
        self.assertEqual(got["diary"], [[1, 1, True], [got["n2"], got["n2"], True], [got["n3"], got["n3"], True],
                                        [got["m"], 1, False]])
        self.assertIn("bars", got["lenses"])
        # fog off: the fixed order goes on where it was, past the chronicler's cards, and the button says which
        self.assertGreater(got["m"], 1)
        self.assertIn(f'<span class="lbl">Expedición {got["m"]}</span>', got["offLabel"])
        self.assertNotIn(got["off"]["key"], got["dealt"])
        self.assertNotIn("xp-why", got["off"]["html"])
        self.assertIn(f'<span class="xp-kicker">Expedición {got["m"]}</span>', got["off"]["html"])
        self.assertNotIn("cronista", got["off"]["html"])
        self.assertEqual(json.loads(got["off"]["counter"]), {"n": got["m"]})

    def test_the_lens_sentence_shows_on_the_first_line_whose_lens_is_new(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const totals = raw.states.map((_, p) => raw.owner.filter((o) => o === p).length);
            const lensCards = [...C.firstPositions(deck).values()].filter((e) => e.kind === 'lens' && e.n > 20);
            const provOf = (e) => raw.owner[e.card.cell];
            // Y: the first lens card of a province; X: the first of another province whose lens no card of Y's has
            let pair = null;
            for (const y of lensCards) {
              const ys = lensCards.filter((e) => provOf(e) === provOf(y)).map((e) => e.card.lens);
              const x = lensCards.find((e) => provOf(e) !== provOf(y) && !ys.includes(e.card.lens)
                && lensCards.filter((f) => provOf(f) === provOf(e))[0] === e);
              if (lensCards.filter((e) => provOf(e) === provOf(y))[0] === y && x) { pair = { x, y }; break; }
            }
            const { x, y } = pair, py = provOf(y), px = provOf(x);
            const seen = [...new Set(deck.piles.lens.map((c) => c.lens))].filter((l) => l !== x.card.lens);
            mem.set('spainciv.cronista', JSON.stringify({ v: 2, laps: {}, k: 2, p: -1, dealt: [], at: {}, lenses: seen }));
            // Y's province untouched, X's half explored, the rest explored
            const explored = totals.map((t, p) => (p === py ? 0 : p === px ? Math.floor(t / 2) : t));
            app.explore = { on: () => true, fog: () => totals.map((total, p) => ({ explored: explored[p], total })) };
            await go();
            await press();
            const one = { html: card().innerHTML, n: Number(location.hash.match(/expedicion=(\\d+)/)[1]) };
            explored[py] = totals[py];
            await clickCard('data-next');
            const two = { html: card().innerHTML, n: Number(location.hash.match(/expedicion=(\\d+)/)[1]) };
            out({ one, two, x: x.n, y: y.n });
        """)
        self.assertEqual((got["one"]["n"], got["two"]["n"]), (got["y"], got["x"]))
        self.assertIn('<p class="xp-why">El cronista te manda aquí: la niebla sigue sin tocar.</p>', got["one"]["html"])
        self.assertIn('<p class="xp-why">El cronista te manda aquí: ningún sitio tiene más niebla. Esta lente aún no está '
                      'en el cuaderno del cronista.</p>', got["two"]["html"])

    def test_back_and_a_reload_to_a_chronicler_card_keep_its_kicker(self):
        got = run_app("""
            app.explore = { on: () => true, fog: () => raw.states.map(() => ({ explored: 0, total: 1 })) };
            await go();
            await press();
            const first = location.hash;
            await press();
            location.hash = first; listeners.hashchange.forEach((f) => f()); await settle();    // back
            const back = card().innerHTML;
            out({ back, first, saved: mem.get('spainciv.cronista') });
        """)
        self.assertIn('<span class="xp-kicker">Expedición · la elige el cronista</span>', got["back"])
        self.assertNotIn("xp-why", got["back"])
        n = got["first"].split("expedicion=")[1]
        got = run_app(f"""
            mem.set('spainciv.cronista', {json.dumps(got["saved"])});
            app.explore = {{ on: () => true, fog: () => raw.states.map(() => ({{ explored: 0, total: 1 }})) }};
            await go('#expedicion={n}');                                                         // a reload
            out({{ html: card().innerHTML }});
        """)
        self.assertIn('<span class="xp-kicker">Expedición · la elige el cronista</span>', got["html"])
        self.assertNotIn("xp-why", got["html"])
        self.assertNotIn(f"Expedición {n}<", got["html"])

    def test_the_deck_loads_at_once_only_when_the_button_needs_its_number(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const key1 = C.cardKey(entry(1).kind, entry(1).card);
            mem.set('spainciv.cronista', JSON.stringify({ v: 2, laps: {}, k: 1, p: -1, dealt: [key1], at: { [key1]: 0 }, lenses: [] }));
            let on = true;
            app.explore = { on: () => on, fog: () => null };
            await go();
            const fogOn = [...(log.loads ?? [])];
            on = false; app.emit('explore', { on }); await settle();
            out({ fogOn, fogOff: log.loads ?? [], label: top.innerHTML });
        """)
        self.assertEqual(got["fogOn"], [])  # the button has no number: nothing to load before a click
        self.assertIn("expediciones", got["fogOff"])
        self.assertNotIn('<span class="lbl">Expedición 1</span>', got["label"])  # card 1 was the chronicler's

    def test_a_kind_that_ran_out_starts_a_new_lap_and_the_last_province_survives_a_reload(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const lensKeys = [...C.firstPositions(deck).values()].filter((e) => e.kind === 'lens').map((e) => e.key);
            const p1 = raw.owner[entry(1).card.cell];
            mem.set('spainciv.cronista', JSON.stringify({ v: 2, laps: {}, k: 0, p: p1, dealt: [...lensKeys, 'wonder:x'], at: {}, lenses: [] }));
            app.explore = { on: () => true, fog: () => raw.states.map(() => ({ explored: 0, total: 1 })) };
            await go();
            await press();
            const n = Number(location.hash.match(/expedicion=(\\d+)/)[1]);
            out({ log: JSON.parse(mem.get('spainciv.cronista')), kind: entry(n).kind, prov: raw.owner[entry(n).card.cell], p1, n });
        """)
        self.assertEqual(got["kind"], "lens")
        self.assertEqual(got["log"]["laps"], {"lens": 1})
        self.assertEqual(len(got["log"]["dealt"]), 2)  # the new lap's first lens card and the wonder of the lap before
        self.assertIn("wonder:x", got["log"]["dealt"])
        self.assertNotEqual(got["prov"], got["p1"])  # the stored province is avoided on a fresh page
        self.assertNotEqual(got["n"], 1)
        self.assertEqual(got["log"]["k"], 1)

    def test_a_finding_over_several_provinces_is_weighed_by_all_of_them(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const wonders = [...C.firstPositions(deck).values()].filter((e) => e.kind === 'wonder' && e.key !== 'wonder:pn-donana')
              .map((e) => e.key);
            mem.set('spainciv.cronista', JSON.stringify({ v: 2, laps: {}, k: 1, p: -1, dealt: wonders, at: {}, lenses: [] }));
            app.explore = { on: () => true, fog: () => raw.states.map(() => ({ explored: 0, total: 1 })) };
            await go();
            await press();
            out({ html: card().innerHTML });
        """)
        self.assertIn("Doñana", got["html"])
        self.assertIn('<p class="xp-why">El cronista te manda aquí: la niebla sigue sin tocar.</p>', got["html"])

    def test_a_link_to_a_chronicler_card_shows_no_line(self):
        got = run_app("""
            app.explore = { on: () => true, fog: () => raw.states.map(() => ({ explored: 0, total: 1 })) };
            await go('#expedicion=2');
            out({ html: card().innerHTML, log: mem.get('spainciv.cronista') ?? null });
        """)
        self.assertIn("Expedición 2</span>", got["html"])
        self.assertNotIn("xp-why", got["html"])
        self.assertNotIn("la elige el cronista", got["html"])
        self.assertIsNone(got["log"])

    def test_the_chronicler_in_english(self):
        got = run_app("""
            const C = await import('./web/js/ext/expedicion/cronista.js');
            const key1 = C.cardKey(entry(1).kind, entry(1).card);
            // card 1 dealt already: the lens slot takes another lens card, which the fixed order (a wonder next) would not
            mem.set('spainciv.cronista', JSON.stringify({ v: 2, laps: {}, k: 0, p: -1, dealt: [key1], at: { [key1]: 0 }, lenses: [] }));
            app.explore = { on: () => true, fog: () => raw.states.map(() => ({ explored: 0, total: 1 })) };
            await go();
            await press();
            out({ html: card().innerHTML, label: top.innerHTML });
        """, lang="en")
        self.assertIn('<span class="lbl">Expedition</span>', got["label"])
        self.assertIn('<span class="xp-kicker">Expedition · picked by the chronicler</span>', got["html"])
        self.assertIn('<p class="xp-why">The chronicler sends you here: the fog is still untouched. '
                      "This lens is not in the chronicler&#39;s notebook yet.</p>", got["html"])


if __name__ == "__main__":
    unittest.main()
