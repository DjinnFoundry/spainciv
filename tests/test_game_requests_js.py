"""The advisors' requests, the game's "Encargo" tab (web/js/ext/game/requests.js and requestsPanel.js): the catalogue
of conditions against Spain's lenses and sources, the pool of requests and its rules, the day's pick, what a try
checks, the share text, the stats and the tab in the game dock. Run with node on sites/es/data; skipped without it."""

import unittest

from pipeline.build.game_copy import web_problems
from tests import test_game_js as G

# Spain's data as the game reads it (test_game_js.PRELUDE) and the requests with and without clima.json.
REQ = """
const R = await import('./web/js/ext/game/requests.js');
const { esc } = await import('./web/js/format.js');
const clima = load('clima');
await lensValues(R.LENS_IDS); // what loadRequests fetches before the requests are drawn
const rg = R.requestData({ w, lenses, clima });
const sourceIds = new Set(load('sources').map((s) => s.id));
"""

# Why each lens a condition reads is honest per hex: municipal or finer, never a province or community figure.
ALLOWED = {
    "forest": "CORINE land cover measured in the hex",
    "wolf": "share of the hex in the 10 km grid squares of the BDN",
    "income": "INE ADRH per municipality, population-weighted in the hex",
    "hospital": "drive time from each municipality's seat, population-weighted",
    "broadband": "MTDFP coverage per municipality, population-weighted",
    "museums": "museums placed in the hex (Wikidata)",
    "solar_ghi": "PVGIS-SARAH3 5 km grid averaged over the hex",
    "wind_speed": "Global Wind Atlas 1 km view averaged over the hex",
    "castles": "castles placed in the hex (Wikidata)",
    "fiestas": "fiestas in the hex of their municipality's seat",
    "heritage": "BIC placed in the hex (Wikidata)",
    "beaches": "Blue Flag beaches placed in the hex",
    "density": "Padrón per municipality spread by area",
    "bars": "OSM bars per municipality, population-weighted",
}
# Left out on purpose (DECISIONS E248): province or community figures, comarca or modelled ones, figures that stigmatise
# a place, politics and identity, odd requests.
BANNED = {
    "home", "wage", "life_satisfaction", "social_trust", "dishes", "commuters", "religious_weddings", "life_expectancy",
    "life_expectancy_65", "longevity_zones", "crops", "irrigable", "livestock_main", "poverty", "registered_unemployment",
    "foreign_born", "municipal_debt", "municipal_spending", "municipal_taxes", "age", "oldest_old", "centenarians",
    "wildfires", "bullrings", "elecciones", "participacion", "fragmentacion", "languages", "peoples", "affiliates",
    "wage_share", "debt_years",
}
BANNED_PREFIXES = ("irpf", "crime", "livestock", "catastro")


def run(body, lang="es"):
    return G.run(REQ + body, lang)


@unittest.skipUnless(G.NODE, "node is not installed")
class CatalogueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = run("""
            const { t } = await import('./web/js/i18n.js');
            const has = (k) => t(k) !== k;
            out({ conds: R.CONDITIONS.map((c) => {
                const l = c.measure.lens && lenses.get(c.measure.lens);
                return { id: c.id, lens: c.measure.lens || null, family: R.family(c), op: c.op, threshold: c.threshold,
                         source: c.source || l?.source || null, sourceKnown: sourceIds.has(c.source || l?.source),
                         higher_is: l?.higher_is ?? null, national: l?.national ?? null, format: l?.format ?? null,
                         clima: c.measure.clima || null, words: has(`game.req.c.${c.id}`) && has(`game.req.s.${c.id}`) && has(`game.req.lead.${c.advisor}`) && has(`adv.${c.advisor}.role`) && has(`adv.${c.advisor}.name`)
                           && (c.measure.lens || has(`game.req.v.${R.family(c)}`)) };
              }), built: rg.conds.map((c) => c.id) });
        """)

    def test_every_lens_exists_with_a_known_source_and_is_allowed(self):
        for c in self.got["conds"]:
            self.assertTrue(c["sourceKnown"], c)
            if c["lens"]:
                self.assertIn(c["lens"], ALLOWED, c)
                self.assertIsNotNone(c["format"], c)
        self.assertEqual(self.got["built"], [c["id"] for c in self.got["conds"]])  # all of them on Spain's data

    def test_no_condition_reads_a_banned_measure(self):
        for c in self.got["conds"]:
            lens = c["lens"] or ""
            self.assertNotIn(lens, BANNED)
            self.assertFalse(lens.startswith(BANNED_PREFIXES), lens)
        self.assertFalse(set(ALLOWED) & BANNED)

    def test_only_the_good_side_and_national_needs_a_national_figure(self):
        for c in self.got["conds"]:
            if c["higher_is"] == "good":
                self.assertIn(c["op"], (">", ">="), c)
            if c["higher_is"] == "bad":
                self.assertEqual(c["op"], "<", c)
            if c["threshold"] == "national":
                self.assertIsNotNone(c["national"], c)

    def test_every_condition_has_its_words_in_both_languages(self):
        self.assertTrue(all(c["words"] for c in self.got["conds"]))
        en = run("""const { t } = await import('./web/js/i18n.js');
            out(R.CONDITIONS.every((c) => t(`game.req.c.${c.id}`) !== `game.req.c.${c.id}` && t(`game.req.s.${c.id}`) !== `game.req.s.${c.id}`)
                && R.CONDITIONS.every((c) => c.measure.lens || t(`game.req.v.${R.family(c)}`) !== `game.req.v.${R.family(c)}`));""", "en")
        self.assertTrue(en)

    def test_climate_reads_only_the_grid(self):
        got = run("""
            const c = rg.byId.get('lluvioso'), j = rg.byId.get('julio');
            const k = clima.cells.indexOf(g.land.find((x) => clima.cells.includes(x)));
            const cell = clima.cells[k];
            const off = g.land.find((x) => !clima.cells.includes(x));
            out({ prec: c.value(cell), want: Math.round(clima.grid.prec.reduce((s, m) => s + m[k], 0)),
                  july: j.value(cell), wantJuly: Math.round(clima.grid.tmax[6][k] * 10) / 10,
                  off: off === undefined ? null : c.value(off), offExists: off !== undefined });
        """)
        self.assertEqual(got["prec"], got["want"])
        self.assertAlmostEqual(got["july"], got["wantJuly"], places=6)
        if got["offExists"]:
            self.assertIsNone(got["off"])  # a hex without grid points has no climate value: no province fallback


@unittest.skipUnless(G.NODE, "node is not installed")
class PoolTest(unittest.TestCase):
    def test_every_request_follows_the_rules(self):
        # Checked with check() hex by hex, not with the bits the pool was built from.
        got = run("""
            const answers = (ids) => rg.land.filter((c) => ids.every((id) => rg.byId.get(id).passes(c)));
            const bad = [];
            for (const req of rg.pool) {
              const fams = new Set(req.conds.map((id) => rg.byId.get(id).family));
              const a = answers(req.conds), provs = new Set(a.map((c) => w.raw.owner[c])).size;
              const redundant = req.conds.some((_, k) => answers(req.conds.filter((__, j) => j !== k)).length <= 1.1 * a.length);
              if (req.conds.length < 2 || req.conds.length > 3 || fams.size !== req.conds.length || a.length !== req.n
                  || a.length < R.MIN_ANSWERS || provs < R.MIN_PROVINCES || a.length > R.MAX_SHARE * rg.land.length || redundant
                  || req.id !== req.conds.join('+') || rg.provinces(req) !== provs || rg.answers(req).join() !== a.join()) bad.push(req.id);
            }
            const ns = rg.pool.map((r) => r.n).sort((a, b) => a - b);
            out({ n: rg.pool.length, bad, ids: new Set(rg.pool.map((r) => r.id)).size, min: ns[0], max: ns.at(-1),
                  pairs: rg.pool.filter((r) => r.conds.length === 2).length });
        """)
        self.assertEqual(got["bad"], [])
        self.assertEqual(got["ids"], got["n"])
        self.assertGreaterEqual(got["n"], 2 * 365)  # two years without a repeat
        self.assertGreater(got["pairs"], 0)
        self.assertLess(got["pairs"], got["n"])

    def test_the_same_request_for_everyone_and_no_repeat_until_the_pool_runs_out(self):
        got = run("""
            const reqs = rg.pool, days = Array.from({ length: reqs.length }, (_, k) => R.dailyRequest(reqs, k + 1).id);
            const arr = Array.from({ length: 1054 }, (_, k) => k);
            out({ again: R.dailyRequest([...reqs], 1).id === days[0], distinct: new Set(days).size, n: reqs.length,
                  wraps: R.dailyRequest(reqs, reqs.length + 1).id === days[0], first: days[0],
                  hexGameSeed: JSON.stringify(P.shuffled(arr)) === JSON.stringify(P.shuffled(arr, 431)),
                  hexGameDays: [1, 2, 3].map((d) => P.dailyCell(g.pool, d)), none: R.dailyRequest([], 1) });
        """)
        self.assertTrue(got["again"] and got["wraps"])
        self.assertEqual(got["distinct"], got["n"])
        # A changed catalogue, rule, precision or seed changes every day's request: this pins them.
        self.assertEqual(got["first"], "alto+fiesta")
        self.assertTrue(got["hexGameSeed"])  # shuffled() keeps the hex game's seed by default
        self.assertEqual(got["hexGameDays"], [16283, 16452, 15748])
        self.assertIsNone(got["none"])

    def test_without_clima_no_climate_condition_and_still_a_year_of_requests(self):
        got = run("""
            const r = R.requestData({ w, lenses, clima: null });
            out({ climate: r.conds.filter((c) => c.measure.clima).length, n: r.pool.length,
                  usesClimate: r.pool.some((q) => q.conds.some((id) => rg.byId.get(id).measure.clima)) });
        """)
        self.assertEqual(got["climate"], 0)
        self.assertFalse(got["usesClimate"])
        self.assertGreaterEqual(got["n"], 365)


@unittest.skipUnless(G.NODE, "node is not installed")
class CheckTest(unittest.TestCase):
    def test_answers_pass_everything_and_others_fail_something(self):
        got = run("""
            const bad = [];
            let tried = 0;
            for (const req of rg.pool.filter((_, k) => k % 15 === 0)) {
              const a = new Set(rg.answers(req));
              for (const c of a) if (!rg.check(req, c).every((x) => x.pass)) bad.push([req.id, c]);
              for (const c of rg.land.filter((_, k) => k % 97 === 0)) {
                if (a.has(c)) continue;
                tried++;
                if (rg.check(req, c).every((x) => x.pass)) bad.push([req.id, c]);
              }
            }
            out({ bad, tried });
        """)
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["tried"], 1000)

    def test_values_are_the_lens_values_at_the_precision_they_are_written(self):
        got = run("""
            const all = { conds: rg.conds.map((c) => c.id) };
            const off = [];
            for (const cell of rg.land.filter((_, k) => k % 53 === 0)) {
              for (const { cond, value, pass } of rg.check(all, cell)) {
                if (!cond.lens) continue;
                const raw = cond.lens.values[cell];
                if (raw == null ? value !== null : Math.abs(raw - value) > cond.step / 2 + 1e-9) off.push([cond.id, cell, raw, value]);
                if (pass && cond.op === '>' && value <= cond.threshold) off.push(['pass', cond.id, cell]);
              }
            }
            // The threshold itself never passes ">": 50 % shown as "50,0 %" is not more than 50 %.
            const forest = rg.byId.get('bosque'), at50 = rg.land.find((c) => Math.round(forest.lens.values[c] * 1000) === 500);
            out({ off, at50: at50 === undefined ? null : forest.passes(at50) });
        """)
        self.assertEqual(got["off"], [])
        if got["at50"] is not None:
            self.assertFalse(got["at50"])

    def test_words_of_a_request_and_its_values(self):
        got = run("""
            const req = { id: 'renta+alto', conds: ['alto', 'renta'] };
            const c = rg.byId;
            out({ text: R.requestText(rg, req), alto: R.valueText(c.get('alto'), 1234), bosque: R.valueText(c.get('bosque'), 0.5),
                  castles: R.valueText(c.get('castillo'), 2), hosp: R.valueText(c.get('hospital15'), 14), dens: R.valueText(c.get('denso'), 1234),
                  frost: R.valueText(c.get('heladas'), 61.25), none: R.valueText(c.get('renta'), null),
                  renta: R.thresholdText(c.get('renta')), sol: R.conditionText(c.get('sol')) });
        """)
        # The request in the asker's voice and without a figure; the thresholds are in each condition's line (E371).
        self.assertEqual(got["text"], "El Cartógrafo (Explorador) quiere un punto nuevo en su mapa: «Busca un hexágono en alto y "
                                      "con renta por encima de la media.»")
        self.assertEqual(got["alto"], "1234 m de altitud media")
        self.assertEqual(got["bosque"], "Bosque: 50,0\u00a0%")
        self.assertEqual(got["castles"], "Castillos: 2")
        self.assertEqual(got["hosp"], "Hospital público más cercano: 14 min")
        self.assertEqual(got["dens"], "Densidad de población: 1234 habitantes / km²")  # the lens title (E361)
        self.assertEqual(got["frost"], "61,3 días de helada al año")
        self.assertEqual(got["none"], "Renta por persona: sin datos")
        # Spain's income is the mean per resident of the municipalities with a figure (E204), and says so, once.
        self.assertEqual(got["renta"], "15.954\u00a0€, media por habitante de los municipios con dato")
        self.assertEqual(got["sol"], "Irradiación solar: más de 1800 kWh/m² al año")
        en = run("""out(R.requestText(rg, { conds: ['sol', 'hospital30'] }));""", "en")
        self.assertEqual(en, "The Steward of the Hearth (Prosperity & Housing) is house-hunting: “Find me a hex with plenty of sun "
                             "and with a hospital close by.”")

    def test_the_asker_is_one_of_the_conditions_advisors_and_they_take_turns(self):
        got = run("""
            const by = {}, bad = [];
            for (const req of rg.pool) {
              const a = R.asker(rg, req);
              if (!req.conds.some((id) => rg.byId.get(id).advisor === a) || R.asker(rg, { ...req }) !== a) bad.push(req.id);
              by[a] = (by[a] || 0) + 1;
            }
            out({ bad, by, n: rg.pool.length, advisors: new Set(rg.conds.map((c) => c.advisor)).size });
        """)
        self.assertEqual(got["bad"], [])
        self.assertEqual(len(got["by"]), got["advisors"])  # every advisor asks
        self.assertLess(max(got["by"].values()), 0.3 * got["n"])  # none asks most of them

    def test_the_asker_is_the_advisor_of_the_asked_condition_as_before(self):
        # The draw as it was written before askedCondition (DECISIONS E516): the same condition and advisor for every
        # request, so requestText says what it said (test_words_of_a_request_and_its_values has its exact words).
        got = run("""
            const { shuffled } = await import('./web/js/ext/game/puzzle.js');
            const fnv = (s) => [...s].reduce((h, ch) => Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0, 2166136261);
            const old = (req) => rg.byId.get(shuffled(req.conds, fnv(req.conds.join('+')))[0]);
            out(rg.pool.filter((req) => R.askedCondition(rg, req) !== old(req) || R.asker(rg, req) !== old(req).advisor
              || R.hash(req.id) !== fnv(req.id)).map((req) => req.id));
        """)
        self.assertEqual(got, [])

    def test_the_tooltip_gives_what_no_lens_shows_and_what_the_lens_rounds(self):
        # Climate always (the climate lenses show one month); the lens on the map only when its tooltip rounds coarser
        # than the try; never elevation (the tooltip has it) or a count (the same in both); never ✓ or ✗.
        got = run("""
            const sol = rg.byId.get('sol').lens, fibra = rg.byId.get('fibra').lens, castles = rg.byId.get('castillo').lens;
            const req = { id: 'x', conds: ['lluvioso', 'sol', 'fibra', 'alto', 'castillo'] };
            const cell = rg.land.find((c) => sol.values[c] > 1790 && sol.values[c] < 1800 && fibra.values[c] > 0.9505 && fibra.values[c] < 0.955
                                             && castles.values[c] > 0);
            const any = rg.land.find((c) => sol.values[c] > 1790 && sol.values[c] < 1800);
            const at = cell ?? any;
            out({ cell: at, both: cell != null,
                  none: R.tipValues(rg, req, at, null), sol: R.tipValues(rg, req, at, sol), fibra: R.tipValues(rg, req, at, fibra),
                  castles: R.tipValues(rg, req, at, castles),
                  tooltip: formatLensValue(sol, sol.values[at], at), rain: R.valueText(rg.byId.get('lluvioso'), rg.byId.get('lluvioso').value(at)),
                  solTry: R.valueText(rg.byId.get('sol'), rg.byId.get('sol').value(at)), fibraTry: R.valueText(rg.byId.get('fibra'), rg.byId.get('fibra').value(at)) });
        """)
        self.assertEqual(got["tooltip"], "1,8\u00a0mil kWh/m² al año en horizontal")  # passes or fails 1800? the tooltip cannot say
        self.assertEqual(got["none"], [got["rain"]])
        self.assertEqual(got["sol"], [got["rain"], got["solTry"]])
        self.assertTrue(got["solTry"].startswith("Irradiación solar: 179"), got["solTry"])
        self.assertEqual(got["castles"], [got["rain"]])
        if got["both"]:
            self.assertEqual(got["fibra"], [got["rain"], got["fibraTry"]])
            self.assertRegex(got["fibraTry"], r"95,[1-4]\u00a0%$")


@unittest.skipUnless(G.NODE, "node is not installed")
class ProgressTest(unittest.TestCase):
    def test_standing_and_share_text_without_a_place(self):
        got = run("""
            const req = R.dailyRequest(rg.pool, 12), a = rg.answers(req);
            const miss = rg.land.filter((c) => !a.includes(c)).slice(0, 5);
            const won = R.standing({ req, tries: [miss[0], a[0]], check: rg.check });
            const lost = R.standing({ req, tries: miss, check: rg.check });
            const going = R.standing({ req, tries: miss.slice(0, 4), check: rg.check });
            const text = R.shareText({ day: 12, marks: won.marks, won: true, url: 'https://x/#juego=encargo' });
            const lostText = R.shareText({ day: 12, marks: lost.marks, won: false, url: 'u' });
            const mask = P.placeMasker(names);
            out({ won: [won.won, won.over], lost: [lost.won, lost.over], going: [going.won, going.over], text, lostText,
                  masked: mask(text) === text && mask(lostText) === lostText, n: req.conds.length,
                  en: R.shareText({ day: 3, marks: [[true, false]], won: false, url: 'u' }) });
        """)
        self.assertEqual(got["won"], [True, True])
        self.assertEqual(got["lost"], [False, True])
        self.assertEqual(got["going"], [False, False])
        lines = got["text"].split("\n")
        self.assertEqual(lines[0], "Encargo 12 · 2/5")
        self.assertEqual(lines[1].split(" ")[1], "🟩" * got["n"])
        self.assertEqual(lines[2], "https://x/#juego=encargo")
        self.assertTrue(got["lostText"].startswith("Encargo 12 · X/5\n"))
        self.assertTrue(got["masked"])  # no municipality, province or city in it
        en = run("""out(R.shareText({ day: 3, marks: [[true, false]], won: false, url: 'u' }));""", "en")
        self.assertEqual(en, "Request 3 · X/5\n🟩🟥\nu")

    def test_a_request_saved_for_another_day_or_request_starts_afresh(self):
        got = run("""
            const saved = { request: { day: 4, id: 'alto+fiesta', tries: [1, 2] } };
            out([R.savedRequest(saved, 4, 'alto+fiesta'), R.savedRequest(saved, 5, 'alto+fiesta'), R.savedRequest(saved, 4, 'bajo+playa'),
                 R.savedRequest({}, 4, 'alto+fiesta'), R.savedRequest(null, 4, 'x')]);
        """)
        self.assertEqual(got[0], {"day": 4, "id": "alto+fiesta", "tries": [1, 2]})
        self.assertEqual(got[1:], [None, None, None, None])


@unittest.skipUnless(G.NODE, "node is not installed")
class FavorWordsTest(unittest.TestCase):
    """What the favor changes in the request's words (DECISIONS E401-E402)."""

    def test_every_advisor_who_asks_has_a_lead_for_every_level(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const missing = R.ADVISORS.flatMap((a) => ['lead', 'lead1', 'lead2'].map((k) => `game.req.${k}.${a}`)).filter((k) => t(k) === k);
                out({ missing, advisors: R.ADVISORS,
                      distinct: R.ADVISORS.every((a) => new Set(['lead', 'lead1', 'lead2'].map((k) => t(`game.req.${k}.${a}`))).size === 3) });
            """, lang)
            self.assertEqual(got["missing"], [], lang)
            self.assertTrue(got["distinct"], lang)
        self.assertEqual(sorted(got["advisors"]), sorted({"explorer", "land", "prosperity", "knowledge", "energy", "military",
                                                           "culture", "people", "commerce"}))

    def test_level_zero_is_the_request_as_it_was(self):
        got = run("""
            const { t } = await import('./web/js/i18n.js');
            // The sentence as requests.js wrote it before the favor, rebuilt here from its keys.
            const before = (req) => {
              const parts = req.conds.map((id) => t(`game.req.s.${id}`)), adv = R.asker(rg, req);
              const list = parts.length > 1 ? t('game.req.and', { a: parts.slice(0, -1).join(', '), b: parts.at(-1) }) : parts[0];
              return t('game.req.asks', { lead: t(`game.req.lead.${adv}`, { role: t(`adv.${adv}.role`), area: t(`adv.${adv}.name`) }), conds: list });
            };
            out({ same: rg.pool.every((req) => R.requestText(rg, req) === before(req) && R.requestText(rg, req, 0) === before(req)),
                  other: rg.pool.every((req) => R.requestText(rg, req, 1) !== before(req) && R.requestText(rg, req, 2) !== R.requestText(rg, req, 1)) });
        """)
        self.assertTrue(got["same"])
        self.assertTrue(got["other"])

    def test_the_hint_names_every_community_with_the_most_answers(self):
        got = run("""
            const { t } = await import('./web/js/i18n.js');
            const states = load('states');
            const bad = [];
            let ties = 0;
            for (const req of rg.pool) {
              const by = new Map();
              for (const c of rg.answers(req)) { const k = states[w.raw.owner[c]].community.code; by.set(k, (by.get(k) || 0) + 1); }
              const top = Math.max(...by.values()), want = [...by].filter(([, n]) => n === top).map(([k]) => k).sort();
              const got = R.hintCommunities(rg, req, states);
              if (got.map((c) => c.code).sort().join() !== want.join() || got.some((c) => c.n !== top)) bad.push(req.id);
              const text = R.hintText(rg, req, states);
              if (!got.every((c) => text.includes(t(`expedicion.community.${c.code}`))) || /\\d/.test(text)) bad.push(req.id);
              if (got.length > 1) { ties++; if (!text.includes('son las comunidades')) bad.push(req.id); }
            }
            const share = R.askerShare(rg);
            out({ bad, ties, share, sum: Object.values(share).reduce((a, b) => a + b, 0), n: rg.pool.length });
        """)
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["ties"], 0)  # ties happen, and the hint names every community in them
        self.assertEqual(got["sum"], got["n"])
        self.assertTrue(all(v > 0 for v in got["share"].values()), got["share"])

    def test_every_hint_reads_as_game_copy(self):
        # The names inside the sentence carry their article in Spanish («en el País Vasco», never «en País Vasco») and
        # are English in English; every hint of the pool passes the game-text rules (DECISIONS E368, A128).
        hints = "out([...new Set(rg.pool.map((req) => R.hintText(rg, req, load('states'))))]);"
        for lang, bare in (("es", r"\ben (País|Región|Principado|Comunidad|Comunitat|Illes)\b"),
                           ("en", r"Región|País|Comunidad|Comunitat|Principado|Cataluña|Andalucía|Castilla y")):
            got = run(hints, lang)
            self.assertGreater(len(got), 20, lang)
            for text in got:
                self.assertEqual(web_problems(text, lang), [], text)
                self.assertNotRegex(text, bare)
        self.assertTrue(any("en el País Vasco" in h for h in run(hints)))

    def test_the_share_text_marks_a_hint(self):
        got = run("""out([R.shareText({ day: 3, marks: [[true, true]], won: true, url: 'u', hint: true }),
                          R.shareText({ day: 3, marks: [[true, true]], won: true, url: 'u' })]);""")
        self.assertEqual(got, ["Encargo 3 · 1/5 · con pista\n🟩🟩\nu", "Encargo 3 · 1/5\n🟩🟩\nu"])
        en = run("""out(R.shareText({ day: 3, marks: [[true, true]], won: true, url: 'u', hint: true }));""", "en")
        self.assertEqual(en, "Request 3 · 1/5 · with a hint\n🟩🟩\nu")


@unittest.skipUnless(G.NODE, "node is not installed")
class RequestTabTest(unittest.TestCase):
    """The tab as the page runs it, in test_game_js's stand-in app."""

    SETUP = G.GameDockTest.SETUP + """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, site_url: 'spainciv.example',
                                data: ['personajes', 'wonders', 'resources', 'infrastructure', 'clima'] } }, null);
        const today = P.dayNumber(), req = R.dailyRequest(rg.pool, today), answer = rg.answers(req)[0];
        const wrong = rg.land.filter((c) => !rg.check(req, c).every((x) => x.pass)).slice(0, 5);
        const panel = (h) => String(h.dock.querySelector('#gm-panel').innerHTML); // '' until the tab writes it
        async function openRequest(h) {
          h.key('ArrowRight');
          while (!panel(h).includes('gm-req-ask') && !panel(h).includes('gm-loading muted">El encargo')) await tick();
        }
    """

    def test_the_request_tab_takes_clicks_and_keeps_its_own_stats(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 7, won: 3 }, album: { [other]: [2] } }));
            const h = harness();
            await h.open();
            await openRequest(h);
            const selected = h.selected(), ask = panel(h).includes(R.requestText(rg, req).slice(0, 20));
            const sources = (panel(h).match(/gm-req-src/g) || []).length, lensButtons = (panel(h).match(/data-lens=/g) || []).length;
            h.click(wrong[0]);
            const afterMiss = saved().request;
            const triedHtml = panel(h);
            h.click(answer);
            const s = saved(), html = panel(h);
            const afterEnd = h.click(wrong[1]);
            h.close();
            out({ selected, ask, sources, lensButtons, n: req.conds.length, lenses: req.conds.filter((id) => rg.byId.get(id).lens).length,
                  afterMiss, id: req.id, day: today, tried: triedHtml.includes('✗'), request: s.request, stats: s.stats,
                  requestStats: s.requestStats, album: s.album, other, won: html.includes('Encargo cumplido'),
                  answers: html.includes(`Cumplían el encargo ${req.n} hexágonos`), share: html.includes('#juego=encargo'),
                  afterEnd, wrong, answer });
        """)
        self.assertEqual(got["selected"], "request")
        self.assertTrue(got["ask"])
        self.assertEqual(got["sources"], got["n"])
        self.assertEqual(got["lensButtons"], got["lenses"])
        self.assertEqual(got["afterMiss"], {"day": got["day"], "id": got["id"], "tries": [got["wrong"][0]]})
        self.assertTrue(got["tried"])
        self.assertEqual(got["request"]["tries"], [got["wrong"][0], got["answer"]])
        self.assertEqual(got["requestStats"]["played"], 1)
        self.assertEqual(got["requestStats"]["won"], 1)
        self.assertEqual(got["stats"], {"played": 7, "won": 3})  # the hex game's stats are its own
        self.assertEqual(got["album"], {got["other"]: [2]})
        self.assertTrue(got["won"] and got["answers"] and got["share"])
        self.assertFalse(got["afterEnd"])  # a finished request lets the map open its panels

    def test_the_end_points_to_todays_hex_while_it_is_left(self):
        got = run(self.SETUP + """
            // The tab row, as wide as the dock until the request's ✓ widens it.
            const on = new Set(), tabs = { scrollLeft: 0, clientWidth: 300, scrollWidth: 300, querySelector: () => null,
                                           classList: { toggle: (c, v) => (v ? on.add(c) : on.delete(c)) } };
            fixed.set('.gm-tabs', tabs);
            const h = harness();
            await h.open();
            await openRequest(h);
            const fits = [...on];
            tabs.scrollWidth = 316;
            h.click(answer);
            const html = panel(h);
            h.close();
            out({ html, fits, wider: [...on] });
        """)
        self.assertIn('Hoy te queda: <button type="button" class="btn" data-goto="today">el hexágono</button>', got["html"])
        self.assertIn("Mañana, otro encargo.", got["html"])
        # The request's panel redraws only itself: the row that now scrolls gets its faded edge all the same.
        self.assertEqual((got["fits"], got["wider"]), ([], ["gm-more-end"]))

    def test_the_second_daily_over_offers_to_copy_the_day(self):
        got = run(self.SETUP + """
            let copied = null;
            Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { clipboard: { writeText: async (x) => { copied = x; } } } });
            const h = harness();
            await h.open();
            h.click(cell);
            const one = h.dock.innerHTML;
            await openRequest(h);
            h.click(answer);
            const html = panel(h);
            const click = async (closest) => { for (const f of [...h.listeners()]) await f({ target: { closest } }); };
            await click(() => null); // a click elsewhere on the dock copies nothing
            const before = copied;
            await click((sel) => (sel === '[data-myday]' ? {} : null));
            h.close();
            out({ one, html, before, copied, toasts: h.toasts });
        """)
        self.assertNotIn("data-myday", got["one"])  # one daily over: its own share is the day's
        self.assertIn('data-myday>Copiar mi día</button>', got["html"])
        self.assertIsNone(got["before"])
        lines = got["copied"].split("\n")
        self.assertTrue(lines[0].startswith("Adivina el hexágono n.º "), lines)
        self.assertRegex(lines[1], r"^Encargo \d+ · 1/5$")
        self.assertRegex(lines[2], r"^https://spainciv\.example/#juego=d\d+$")  # the day's hex, as a reto on a later day (A451)
        self.assertEqual(got["toasts"][-1], "Día copiado")

    def test_a_map_without_the_ministries_files_asks_for_none_and_shows_no_character(self):
        # Like the US: country().data lists no consejeros_* file, so the tab never loads one (DECISIONS A216, E516).
        got = run(self.SETUP + """
            const h = harness(), asked = [], load_ = h.app.loadData;
            h.app.loadData = (n) => (asked.push(n), load_(n));
            await h.open();
            await openRequest(h);
            for (let n = 0; n < 20; n++) await tick();
            h.click(answer);
            for (let n = 0; n < 20; n++) await tick();
            const html = panel(h);
            out({ asked: asked.filter((n) => n.startsWith('consejeros_')),
                  who: html.includes('gm-req-who'), why: html.includes('gm-req-why'), say: html.includes('gm-req-say') });
        """)
        self.assertEqual(got, {"asked": [], "who": False, "why": False, "say": False})

    def test_a_win_adds_favor_once_and_a_loss_none(self):
        got = run(self.SETUP + """
            const adv = R.asker(rg, req);
            mem.set(KEY, JSON.stringify({ favor: { bogus: [1] } }));
            const h = harness();
            await h.open();
            await openRequest(h);
            const fold = panel(h).includes('gm-favor') && !/<details class="gm-favor" open/.test(panel(h));
            h.click(answer);
            const won = saved().favor, line = panel(h).match(/<p class="gm-favor-line">([^<]*)/)?.[1];
            const { t } = await import("./web/js/i18n.js");
            const row = panel(h).split('<li>').find((r) => r.includes(`<b>${esc(t(`adv.${adv}.role`))} (`));
            // Another tab saves meanwhile; a second rendering, a second opening, adds nothing.
            mem.set(KEY, JSON.stringify({ ...saved(), favor: { ...saved().favor, commerce: [1] } }));
            h.key('ArrowLeft');
            await openRequest(h);
            h.close();
            await h.open();
            await openRequest(h);
            const again = saved().favor;
            h.close();
            // A loss.
            mem.set(KEY, JSON.stringify({}));
            const h2 = harness();
            await h2.open();
            await openRequest(h2);
            for (const c of wrong) h2.click(c);
            const lost = saved().favor ?? null, lostLine = panel(h2).includes('gm-favor-line');
            h2.close();
            out({ adv, fold, won, line, row, again, lost, lostLine, today });
        """)
        self.assertTrue(got["fold"])
        self.assertEqual(got["won"], {got["adv"]: [got["today"]]})  # unknown advisors are dropped
        self.assertTrue(got["line"].startswith("Sube tu favor con el "), got["line"])
        self.assertIn("Desde mañana: un saludo nuevo y una voz más en su panel.", got["line"])
        self.assertIn("Con 2 más: una pista en sus encargos.", got["line"])
        self.assertIn("1 encargo cumplido · te conoce desde mañana · pide ", got["row"])  # today's level is still 0
        self.assertEqual(got["again"], {got["adv"]: [got["today"]], "commerce": [1]})
        self.assertIsNone(got["lost"])
        self.assertFalse(got["lostLine"])

    def test_a_win_saved_before_the_favor_gets_it(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ request: { day: today, id: req.id, tries: [wrong[0], answer] } }));
            const h = harness();
            await h.open();
            await openRequest(h);
            h.close();
            out({ favor: saved().favor, adv: R.asker(rg, req), today });
        """)
        self.assertEqual(got["favor"], {got["adv"]: [got["today"]]})

    def test_the_hint_comes_with_trust_earned_before_today(self):
        got = run(self.SETUP + """
            const adv = R.asker(rg, req);
            const days = (k) => Array.from({ length: 3 }, (_, i) => today - 3 + i + k).filter((d) => d > 0);
            const seen = {};
            for (const [name, favor] of [['none', {}], ['one', { [adv]: [today - 1] }], ['before', { [adv]: days(0) }], ['today', { [adv]: days(1) }]]) {
              mem.set(KEY, JSON.stringify({ favor }));
              const h = harness();
              await h.open();
              await openRequest(h);
              const ask = panel(h).match(/<p class="gm-req-ask">([^<]*)/)[1], clue = panel(h).includes('gm-req-clue');
              h.click(answer);
              seen[name] = { ask, clue, share: panel(h).match(/<pre class="gm-share">(.*)/)[1] };
              h.close();
            }
            out({ seen, want: [0, 1, 2].map((l) => esc(R.requestText(rg, req, l))), hint: esc(R.hintText(rg, req, states)), today });
        """)
        s, want = got["seen"], got["want"]
        self.assertGreaterEqual(got["today"], 4)
        self.assertEqual([s["none"]["ask"], s["one"]["ask"], s["before"]["ask"], s["today"]["ask"]], [want[0], want[1], want[2], want[1]])
        self.assertEqual([s[k]["clue"] for k in ("none", "one", "before", "today")], [False, False, True, False])
        self.assertTrue(s["before"]["share"].endswith(" · con pista"))
        self.assertFalse(s["today"]["share"].endswith(" · con pista"))
        self.assertTrue(got["hint"].startswith("Pista del "))

    def test_without_storage_no_favor_and_no_hint(self):
        """A storage that reads but does not write, and one fully blocked where the player wins today: the request,
        the fold and its rows all play without favor (what index.js keeps in memory after a failed save is not read)."""
        got = run(self.SETUP + """
            const adv = R.asker(rg, req);
            const rows = (html) => [...html.matchAll(/<ul class="gm-favor-rows">([\\s\\S]*?)<\\/ul>/g)][0][1].split('<li>').slice(1);
            const seen = {};
            mem.set(KEY, JSON.stringify({ favor: { [adv]: [1, 2, 3], explorer: [1, 2, 3] } }));
            const read = globalThis.localStorage.getItem;
            Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
              getItem: read, setItem: () => { throw new Error('quota'); }, removeItem: () => {} } });
            for (const name of ['readOnly', 'blocked']) {
              if (name === 'blocked') Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
                getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); }, removeItem: () => {} } });
              const h = harness();
              await h.open();
              await openRequest(h);
              if (name === 'blocked') h.click(answer);
              const html = panel(h);
              h.close();
              seen[name] = { clue: html.includes('gm-req-clue'), ask: html.includes(esc(R.requestText(rg, req, 0))),
                             note: html.includes('Este navegador no guarda el favor'), line: html.includes('gm-favor-line'),
                             rows: rows(html).map((r) => r.includes('0 encargos cumplidos') && r.includes('aún no te conoce')),
                             won: html.includes('Encargo cumplido') };
            }
            out(seen);
        """)
        for name in ("readOnly", "blocked"):
            s = got[name]
            self.assertEqual({k: s[k] for k in ("clue", "ask", "note", "line")},
                             {"clue": False, "ask": True, "note": True, "line": False}, name)
            self.assertEqual(s["rows"], [True] * 9, name)
        self.assertTrue(got["blocked"]["won"])

    def test_the_fold_says_each_gift_once(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            await openRequest(h);
            const html = panel(h);
            h.close();
            out({ html, n: rg.pool.length });
        """)
        html = got["html"]
        self.assertEqual(html.count("una voz más"), 1)
        self.assertEqual(html.count("una pista en sus encargos"), 1)
        self.assertNotIn("Con uno más", html)
        self.assertEqual(html.count("· pide "), 9)
        self.assertEqual(html.count(f"de {got['n']:,} encargos".replace(",", ".")), 9)  # each row says what its count is of
        self.assertNotIn("desde mañana", html)  # nothing won today

    def test_a_link_opens_the_request_tab_and_today_is_still_the_default(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            const plain = [h.selected(), h.hashes.juego.get()];
            h.close();
            // A request saved before a rebuild changed today's: it starts afresh.
            mem.set(KEY, JSON.stringify({ request: { day: today, id: 'another+one', tries: [wrong[0]] } }));
            h.hashes.juego.set('encargo');
            while (!panel(h).includes('gm-req-ask')) await tick();
            const linked = [h.selected(), h.hashes.juego.get()], fresh = !panel(h).includes('gm-req-try');
            h.hashes.juego.set('1');
            const back = [h.selected(), h.hashes.juego.get()];
            h.close();
            h.hashes.juego.set('1');
            while (!h.dock.innerHTML.includes('gm-head')) await tick();
            const reopened = h.selected();
            h.close();
            out({ plain, linked, fresh, back, reopened, off: h.hashes.juego.get() });
        """)
        self.assertEqual(got["plain"], ["today", "1"])
        self.assertEqual(got["linked"], ["request", "encargo"])
        self.assertTrue(got["fresh"])
        self.assertEqual(got["back"], ["today", "1"])
        self.assertEqual(got["reopened"], "today")
        self.assertIsNone(got["off"])

    def test_each_tab_draws_its_own_marks_on_the_map(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            h.click(far);
            const onToday = h.marks();
            await openRequest(h);
            h.click(wrong[0]);
            h.click(answer);
            const request = h.marks();
            h.key('ArrowLeft');
            const back = h.marks();
            h.close();
            out({ onToday, request, back, left: h.overlays.size });
        """)
        self.assertEqual(got["onToday"], {"game-guesses": [["1", got["onToday"]["game-guesses"][0][1]]]})  # no request tries
        self.assertEqual(got["request"], {"game-request": [["1", "#c8483a"], ["2", "#4fa85a"]]})  # red miss, green answer
        self.assertEqual(got["back"], got["onToday"])
        self.assertEqual(got["left"], 0)  # both overlays go with the game

    def test_a_no_relief_game_leaves_the_request_tab_on_the_real_map(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ stats: { played: 30, won: 30 } }));
            const h = harness(), flat = h.layers.find((l) => l.id === 'game-flat');
            const fills = [], ctx = { set fillStyle(v) { fills.push(v); }, fill() {} };
            const minimap = () => { fills.length = 0; h.covers.get('game')?.(ctx); return fills.length > 0; };
            await h.open();
            h.choose('flat');
            const onToday = [flat.visible(), minimap()];
            await openRequest(h);
            const request = [flat.visible(), minimap()];
            h.click(wrong[0]);
            const tried = saved().today?.guesses?.length ?? 0;
            h.key('ArrowLeft');
            const back = [h.selected(), flat.visible(), minimap(), saved().today.mode];
            h.close();
            out({ onToday, request, tried, back });
        """)
        self.assertEqual(got["onToday"], [True, True])
        self.assertEqual(got["request"], [False, False])  # the mode is the hex game's: elevation conditions need relief
        self.assertEqual(got["tried"], 0)  # a request try is no guess of today's hex
        self.assertEqual(got["back"], ["today", True, True, "flat"])

    def test_today_shows_its_finished_answer_when_the_game_opened_on_the_request(self):
        got = run(self.SETUP + """
            mem.set(KEY, JSON.stringify({ today: { day, cell, guesses: [cell], clues: 1 } }));
            const h = harness(), flights = [];
            h.app.flyTo = (x, y) => flights.push([x, y]);
            h.hashes.juego.set('encargo');
            while (!panel(h).includes('gm-req-ask')) await tick();
            const onRequest = [h.app.state.highlight?.cells ? [...h.app.state.highlight.cells] : null, flights.length];
            h.key('ArrowLeft');
            const onToday = [h.selected(), [...(h.app.state.highlight?.cells || [])], flights.length];
            h.close();
            out({ onRequest, onToday, cell });
        """)
        self.assertEqual(got["onRequest"], [None, 0])
        self.assertEqual(got["onToday"], ["today", [got["cell"]], 1])

    def test_a_page_left_open_past_midnight_gets_the_next_request(self):
        got = run(self.SETUP + """
            const RealDate = Date;
            let shift = 0;
            globalThis.Date = class extends RealDate {
              constructor(...a) { if (a.length) super(...a); else super(RealDate.now() + shift); }
              static now() { return RealDate.now() + shift; }
            };
            const h = harness();
            await h.open();
            await openRequest(h);
            h.click(wrong[0]);
            const first = panel(h).match(/Encargo n.º (\\d+)/)[1];
            h.close();
            shift = 86400000;
            const next = R.dailyRequest(rg.pool, today + 1);
            await h.open();
            h.dock.querySelector('#gm-panel').innerHTML = ''; // what the first day's tab wrote
            h.key('ArrowRight');
            while (!panel(h).includes('gm-req-ask')) await tick();
            const html = panel(h);
            h.click(rg.land.find((c) => !rg.check(next, c).every((x) => x.pass)));
            h.close();
            out({ first, second: html.match(/Encargo n.º (\\d+)/)[1], text: html.includes(R.requestText(rg, next).slice(-40)),
                  fresh: !html.includes('gm-req-try'), saved: saved().request, today, nextId: next.id });
        """)
        self.assertEqual(int(got["first"]), got["today"])
        self.assertEqual(int(got["second"]), got["today"] + 1)
        self.assertTrue(got["text"] and got["fresh"])
        self.assertEqual((got["saved"]["day"], got["saved"]["id"]), (got["today"] + 1, got["nextId"]))

    def test_the_tooltip_and_a_first_tap_show_the_values_before_a_try(self):
        got = run(self.SETUP + """
            const tip = { innerHTML: '', hidden: true, style: {}, getBoundingClientRect: () => ({ width: 10, height: 10 }) };
            globalThis.document = { getElementById: () => tip };
            globalThis.window = { innerWidth: 400, innerHeight: 800 };
            const { showCellTooltip } = await import('./web/js/ui/tooltip.js');
            // A hex and a lens where the tooltip adds something, if today's request has any such condition.
            const lensesOf = [null, ...req.conds.map((id) => rg.byId.get(id).lens).filter(Boolean)];
            let at = wrong[0], lens = null;
            search: for (const c of rg.land) for (const l of lensesOf) if (R.tipValues(rg, req, c, l).length) { at = c; lens = l; break search; }
            const want = R.tipValues(rg, req, at, lens).map((v) => `Encargo · ${esc(v)}`);
            const lines = () => tip.innerHTML.split('<br>').filter((l) => l.startsWith('Encargo · ') || l.startsWith('Toca otra vez'));
            const h = harness();
            await h.open();
            h.app.state.lens = lens;
            showCellTooltip(0, 0, w, at, lens);
            const onToday = lines();
            await openRequest(h);
            showCellTooltip(0, 0, w, at, lens);
            const onRequest = lines();
            const tap = wrong[0], ev = { pointerType: 'touch', x: 5, y: 5 };
            const first = [h.click(tap, ev), saved().request ?? null, lines().at(-1), h.marks()];
            const second = [h.click(tap, ev), saved().request?.tries];
            h.key('ArrowLeft');
            showCellTooltip(0, 0, w, at, lens);
            const after = lines();
            h.close();
            out({ want, onToday, onRequest, first, second, after, tap });
        """)
        self.assertEqual(got["onToday"], [])
        self.assertEqual(got["onRequest"], got["want"])
        taken, stored, last, marks = got["first"]
        self.assertTrue(taken)
        self.assertIsNone(stored)  # a first tap is not a try
        self.assertEqual(last, "Toca otra vez para probar este hexágono")
        self.assertEqual(marks, {})  # no try yet (the picked hex is outlined, not numbered)
        self.assertEqual(got["second"], [True, [got["tap"]]])
        self.assertEqual(got["after"], [])  # the lines go with the tab

    def test_clima_that_fails_to_load_means_no_request_not_another_one(self):
        got = run(self.SETUP + """
            const h = harness();
            h.app.loadData = async (n) => { if (n === 'clima') throw new Error('offline'); return load(n); };
            await h.open();
            await openRequest(h);
            const html = panel(h);
            const taken = h.click(wrong[0]);
            h.close();
            out({ unavailable: html.includes('El encargo de hoy no está disponible'), ask: html.includes('gm-req-ask'), taken,
                  request: saved().request ?? null });
        """)
        self.assertTrue(got["unavailable"])
        self.assertFalse(got["ask"])
        self.assertFalse(got["taken"])
        self.assertIsNone(got["request"])



@unittest.skipUnless(G.NODE, "node is not installed")
class LensIdsTest(unittest.TestCase):
    def test_every_lens_a_condition_reads_is_in_lens_ids(self):
        got = run("""
// A lens map that records the ids asked for: what the module reads must be in its LENS_IDS, or a lens that keeps its
// values in a file of its own (DECISIONS A178) would reach it without them.
const asked = new Set();
const recording = { get: (id) => (asked.add(id), lenses.get(id)), has: (id) => lenses.has(id) };

            R.requestData({ w, lenses: recording, clima });
            out({ asked: [...asked].sort(), ids: [...R.LENS_IDS] });
        """)
        self.assertGreater(len(got["asked"]), 5)
        self.assertEqual(sorted(set(got["asked"]) - set(got["ids"])), [])

    def test_load_requests_fetches_the_values_of_every_lens_it_reads(self):
        # The map loads only some lens values up front (DECISIONS A178); without asking for the rest the pool shrank
        # in the browser and everyone drew another request.
        got = run("""
            setCountry({ country: { ...world.country, data: ['clima'] } }, null);
            const { loadRequests } = await import('./web/js/ext/game/requestsPanel.js');
            const asked = [];
            const app = (fail) => ({ lensById: lenses, loadData: async () => clima,
              lensValues: async (ids) => (asked.push(...ids), ids.map((id) => (fail === id ? null : lenses.get(id).values))) });
            const got = await loadRequests(app(null), w);
            const failed = await loadRequests(app('bars'), w);
            out({ n: got.pool.length, want: rg.pool.length, asked: [...new Set(asked)].sort(), ids: [...R.LENS_IDS].sort(), failed });
        """)
        self.assertEqual(got["n"], got["want"])
        self.assertEqual(got["asked"], got["ids"])
        self.assertIsNone(got["failed"])


if __name__ == "__main__":
    unittest.main()
