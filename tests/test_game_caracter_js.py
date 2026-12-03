"""The advisors' character in the game (web/js/ext/game/caracter.js; DECISIONS A216, E516-E517): who asks each request
by their trait, checked against a second, plain implementation of the rules here; what they say when it ends; who
speaks at the end of a «Tres ciudades» game; and the request tab with the ministries' files. Run with node on
sites/es/data; skipped without it."""

import statistics
import unittest

from pipeline.build import consejeros_caracter as K
from pipeline.build.game_copy import fold_problems, web_problems
from tests import test_game_js as G
from tests import test_game_requests_js as RQ

ASKING = ("explorer", "land", "prosperity", "knowledge", "energy", "military", "culture", "people", "commerce")
OUTCOMES = ("first", "won", "lost")


def run(body, lang="es"):
    return G.run(RQ.REQ + "const C = await import('./web/js/ext/game/caracter.js');\n" + body, lang)


def fnv(s: str) -> int:
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


# Every request of the pool with what the rules read, and the casting caracter.js gives, per asking ministry.
DUMP = """
const out2 = {};
for (const adv of R.ADVISORS) {
  const chars = load('consejeros_' + adv).characters;
  const k = C.casting(rg, adv, chars);
  out2[adv] = {
    chars: chars.map((c) => ({ id: c.id, trait: c.trait.id })),
    reqs: rg.pool.filter((r) => R.asker(rg, r) === adv).map((r) => ({ id: r.id, conds: r.conds, n: r.n, provinces: rg.provinces(r),
      asked: R.askedCondition(rg, r).id, advisors: r.conds.map((id) => rg.byId.get(id).advisor), who: k.byReq.get(r.id) })),
    counts: k.counts, role: k.role, total: k.total,
  };
}
"""


def plain_fits(trait, req, med):
    """The rules of E516, written again from DECISIONS, not from caracter.js."""
    others = [c for c in req["conds"] if c != req["asked"]]
    groups = {
        "campero": {"alto", "bajo", "bosque", "lobo", "lluvioso", "seco", "heladas", "sin_heladas", "noches", "julio"},
        "nostalgico": {"castillo", "fiesta", "bic3", "museo"},
        "sociable": {"renta", "hospital15", "hospital30", "denso", "bares"},
        "inventivo": {"fibra", "sol", "viento"},
    }
    return {
        "audaz": len(req["conds"]) == 3,
        "prudente": len(req["conds"]) == 2,
        "exigente": req["n"] < med["n"],
        "ahorrador": req["n"] > med["n"],
        "andariego": req["provinces"] > med["provinces"],
        "curioso": len(set(req["advisors"])) == len(req["advisors"]),
    }.get(trait, any(c in groups.get(trait, ()) for c in others))


@unittest.skipUnless(G.NODE, "node is not installed")
class CastingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = run(DUMP + """
            const ids = new Set(R.CONDITIONS.map((c) => c.id));
            out({ by: out2, traits: C.TRAITS, groups: C.GROUPS, condIds: [...ids], advisors: R.ADVISORS,
                  again: R.ADVISORS.map((adv) => [...C.casting(R.requestData({ w, lenses, clima }), adv, load('consejeros_' + adv).characters).byReq]) });
        """)

    def test_traits_and_groups_match_the_pipeline_and_the_catalogue(self):
        self.assertEqual(self.got["traits"], list(K.TRAITS))
        seen = [c for ids in self.got["groups"].values() for c in ids]
        self.assertEqual(len(seen), len(set(seen)))  # a condition in one group at most
        self.assertLessEqual(set(seen), set(self.got["condIds"]))
        self.assertLessEqual(set(self.got["groups"]), set(K.TRAITS))
        self.assertNotIn("playa", seen)

    def test_the_casting_is_the_rule_written_again(self):
        self.assertEqual(sorted(self.got["advisors"]), sorted(ASKING))
        for adv, d in self.got["by"].items():
            reqs = d["reqs"]
            med = {"n": statistics.median(r["n"] for r in reqs), "provinces": statistics.median(r["provinces"] for r in reqs)}
            counts = {c["id"]: 0 for c in d["chars"]}
            for r in reqs:
                cands = [c for c in d["chars"] if plain_fits(c["trait"], r, med)]
                want = min(cands, key=lambda c: (counts[c["id"]], fnv(f"{r['id']}|{c['id']}")))["id"] if cands else None
                self.assertEqual(r["who"], want, (adv, r["id"]))
                if want:
                    counts[want] += 1
            self.assertEqual(d["counts"], counts, adv)
            self.assertEqual(d["role"], sum(r["who"] is None for r in reqs), adv)
            self.assertEqual(d["total"], len(reqs))

    def test_every_character_of_an_asking_ministry_asks(self):
        for adv, d in self.got["by"].items():
            for cid, n in d["counts"].items():
                self.assertGreaterEqual(n, 1, (adv, cid))

    def test_the_casting_is_the_same_on_the_same_data(self):
        first = [[[r["id"], r["who"]] for r in self.got["by"][adv]["reqs"]] for adv in self.got["advisors"]]
        self.assertEqual(self.got["again"], first)

    def test_who_asks_is_the_casting_and_null_for_the_role(self):
        got = run("""
            const bad = [];
            let role = 0;
            for (const req of rg.pool) {
              const adv = R.asker(rg, req), chars = load('consejeros_' + adv).characters, who = C.whoAsks(rg, req, chars);
              if ((who?.id ?? null) !== C.casting(rg, adv, chars).byReq.get(req.id)) bad.push(req.id);
              if (!who) role++;
            }
            out({ bad, role });
        """)
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["role"], 0)  # some requests fit no character: the role asks them, as before


@unittest.skipUnless(G.NODE, "node is not installed")
class WordsTest(unittest.TestCase):
    def test_every_saying_exists_in_both_languages_and_reads_as_game_copy(self):
        for lang in ("es", "en"):
            got = run("""
                const { t } = await import('./web/js/i18n.js');
                const keys = [...C.TRAITS.flatMap((tr) => ['first', 'won', 'lost'].map((o) => `game.req.say.${tr}.${o}`)),
                              ...C.STYLES.map((s) => `game.pt.say.${s}`)];
                const n = (k) => t(k, { n: 3, total: 59, role: 'General', name: 'X', area: 'Ejército', rule: 'Pide.' });
                out({ say: Object.fromEntries(keys.map((k) => [k, t(k)])),
                      fold: ['game.req.why.count', 'game.req.why.role', 'game.req.why.none', 'game.req.why.rule'].map(n),
                      keys: [C.sayKey('audaz', { won: true, marks: [[true]] }), C.sayKey('audaz', { won: true, marks: [[false], [true]] }),
                             C.sayKey('audaz', { won: false, marks: [[false]] })] });
            """, lang)
            for k, s in got["say"].items():
                self.assertNotEqual(s, k, (lang, k))
                self.assertEqual(web_problems(s, lang), [], (lang, s))
            for s in got["fold"]:
                self.assertEqual(fold_problems(s, lang), [], (lang, s))
            self.assertEqual(got["keys"], [f"game.req.say.audaz.{o}" for o in OUTCOMES])


# A «Tres ciudades» game's log as partida.js writes it: `picked`, `why.kind`, and for a picked hex without heritage
# ("picked") its cell and turn, whose residents (an odd cell has some here) say its kind.
def game(*entries):
    log = ", ".join(f"{{ picked: {'true' if p else 'false'}, cell: {cell}, turn: 1, why: {{ kind: '{k}' }} }}"
                    for p, k, cell in entries)
    return "{ data: { popOf: (cell) => cell % 2 }, log: [" + log + "] }"


def picked(kind, cell=0):
    return (True, kind, cell)


def default(kind):
    return (False, kind, 0)


@unittest.skipUnless(G.NODE, "node is not installed")
class EndTest(unittest.TestCase):
    def test_growth_style_reads_only_the_hexes_picked_by_hand(self):
        got = run(f"""out([
            C.growthStyle({game(picked("castles"), picked("museums"), picked("picked", 1))}),
            C.growthStyle({game(picked("heritage"), picked("fiestas"), picked("picked", 1), picked("picked", 2))}),
            C.growthStyle({game(picked("castles"), picked("castles"), *[default("castles")] * 6)}),
            C.growthStyle({game(*[default("heritage")] * 6, picked("picked", 1), picked("picked", 3), picked("castles"))}),
            C.growthStyle({game(picked("picked", 2), picked("picked", 4), picked("people"))}),
            C.growthStyle({{ log: [] }}),
            C.MIN_PICKED,
        ]);""")
        # more than half; not half; too few picks, whatever the default took; the default's heritage counts for
        # nothing; a picked hex without residents is land; nothing picked
        self.assertEqual(got, ["nostalgico", None, None, "sociable", "campero", None, 3])

    def test_the_end_speaker_is_a_character_of_the_style_picked_by_the_seed(self):
        got = run("""
            const docs = ['land', 'economy', 'knowledge', 'culture', 'people'].map((k) => load('consejeros_' + k));
            const pick = (style, seed) => { const s = C.endSpeaker(style, docs, seed); return s && [s.key, s.character.id]; };
            const seeds = Array.from({ length: 40 }, (_, i) => i);
            out({ none: C.endSpeaker(null, docs, 1), same: pick('campero', 7)?.join() === pick('campero', 7)?.join(),
                  campero: [...new Set(seeds.map((s) => pick('campero', s).join()))].sort(),
                  nostalgico: [...new Set(seeds.map((s) => pick('nostalgico', s).join()))],
                  sociable: [...new Set(seeds.map((s) => pick('sociable', s).join()))].sort(),
                  code: pick('sociable', 'P1-x-l-abc') });
        """)
        self.assertIsNone(got["none"])
        self.assertTrue(got["same"])
        self.assertEqual(got["campero"], ["land,antonio-machado", "land,joaquin-costa", "land,pepita-jimenez"])
        self.assertEqual(sorted(got["nostalgico"]), ["culture,becquer", "people,rosalia-de-castro"])
        self.assertEqual(got["sociable"], ["culture,max-estrella", "economy,fortunata", "people,mesonero-romanos"])
        self.assertIsNotNone(got["code"])


@unittest.skipUnless(G.NODE, "node is not installed")
class RequestTabCharacterTest(unittest.TestCase):
    """The request tab on a map with the ministries' files: the character who asks, the fold, the end comment."""

    SETUP = RQ.RequestTabTest.SETUP + """
        setCountry({ country: { ...world.country, lang: LANG, locale: 'es-ES', game: true, site_url: 'spainciv.example',
                                data: ['personajes', 'wonders', 'resources', 'infrastructure', 'clima',
                                       ...R.ADVISORS.map((a) => 'consejeros_' + a)] } }, null);
        const { t } = await import('./web/js/i18n.js');
        const { requestTab } = await import('./web/js/ext/game/requestsPanel.js');
        const order = (await import('./web/js/ext/game/puzzle.js')).shuffled(rg.pool, R.REQUEST_SEED);
        const charsOf = (r) => load('consejeros_' + R.asker(rg, r)).characters;
        // The tab of the first day whose request a character asks (or the role, `role`), drawn, then won at the first try.
        async function tabOn(role) {
          let d = 1;
          while (!C.whoAsks(rg, R.dailyRequest(rg.pool, d, order), charsOf(R.dailyRequest(rg.pool, d, order))) !== role) d++;
          const r = R.dailyRequest(rg.pool, d, order), adv = R.asker(rg, r), chars = charsOf(r), who = C.whoAsks(rg, r, chars);
          const k = C.casting(rg, adv, chars), h = harness();
          let stored = {};
          const el = { innerHTML: '', querySelector: () => null, querySelectorAll: () => [] };
          const tab = requestTab(h.app, rg, { isLand: () => true, placeOf: () => 'X', saved: () => stored,
            store: (f) => (stored = { ...stored, ...f(stored) }), shareUrl: () => '' }, d);
          tab.render(el);
          const first = el.innerHTML;
          for (let n = 0; n < 50 && !el.innerHTML.includes('gm-req-why'); n++) await tick();
          const before = el.innerHTML;
          tab.click(rg.answers(r)[0]);
          const after = el.innerHTML, has = (html, x) => html.includes(esc(x)), area = t(`adv.${adv}.name`), role_ = t(`adv.${adv}.role`);
          const name = who && C.shortName(who);
          return { who: !!who, first: first.includes('gm-req-why'), wait: first.includes('gm-req-wait'), lead: has(before, R.requestText(rg, r)),
            why: before.includes('<details class="gm-req-why">'), row: before.includes('gm-req-who'), say: after.includes('gm-req-say'),
            waitAfter: before.includes('gm-req-wait'),
            by: who && has(before, t('game.req.by', { role: role_, name, trait: who.trait.word })),
            rule: who && has(before, who.trait.rule), evidence: who && has(before, who.trait.evidence),
            origin: who && has(before, t(`adv.voice.trait.${who.trait.from}`, { word: who.trait.word, evidence: who.trait.evidence })),
            link: before.includes(t('adv.voice.link')), from: who && who.trait.from,
            share: has(before, t('game.req.why.share')),
            count: who && has(before, t('game.req.why.count', { total: k.total, role: role_, name, n: k.counts[who.id] })),
            roleLine: k.role > 0 && has(before, t('game.req.why.role', { n: k.role, role: role_ })), roleCount: k.role,
            said: who && has(after, t('game.said', { name, text: t(`game.req.say.${who.trait.id}.first`) })),
            none: has(before, t('game.req.why.none', { area, role: role_ })) };
        }
    """

    def test_the_character_asks_explains_and_speaks_at_the_end(self):
        for lang in ("es", "en"):
            got = run(self.SETUP + "out(await tabOn(false));", lang)
            self.assertTrue(got["who"])
            self.assertFalse(got["first"])  # nothing until the ministry's file has loaded
            self.assertTrue(got["wait"] and not got["waitAfter"], got)  # but the row keeps its place meanwhile
            self.assertTrue(got["lead"] and got["why"], got)  # the lead as it was; the fold, closed
            self.assertTrue(got["row"] and got["by"] and got["rule"] and got["evidence"] and got["origin"], got)
            self.assertTrue(got["share"] and got["count"], got)  # how the requests are shared out, then the numbers
            self.assertEqual(got["roleLine"], got["roleCount"] > 0, got)
            self.assertEqual(got["link"], got["from"] == "quote", got)  # the source text only for the quote's words
            self.assertTrue(got["say"] and got["said"], got)
            self.assertFalse(got["none"])

    def test_a_request_the_role_asks_shows_no_character(self):
        for lang in ("es", "en"):
            got = run(self.SETUP + "out(await tabOn(true));", lang)
            self.assertFalse(got["who"] or got["row"] or got["say"], got)
            self.assertTrue(got["lead"] and got["why"] and got["none"], got)
            self.assertFalse(got["roleLine"] or got["share"], got)  # the fold says it once

    def test_the_fold_gives_what_the_rule_reads_once_it_cannot_help(self):
        """curioso: the area of each condition, from the start (it says nothing of where); exigente, ahorrador and
        andariego: the count against the median, only once the request is over (the count is the end's)."""
        got = run(self.SETUP + """
            const { trimmed } = await import('./web/js/format.js');
            async function onTrait(trait) {
              let d = 1, r, who;
              for (; ; d++) {
                r = R.dailyRequest(rg.pool, d, order);
                who = C.whoAsks(rg, r, charsOf(r));
                if (who?.trait.id === trait) break;
              }
              const adv = R.asker(rg, r), k = C.casting(rg, adv, charsOf(r)), h = harness(), area = t(`adv.${adv}.name`);
              let stored = {};
              const el = { innerHTML: '', querySelector: () => null, querySelectorAll: () => [] };
              const tab = requestTab(h.app, rg, { isLand: () => true, placeOf: () => 'X', saved: () => stored,
                store: (f) => (stored = { ...stored, ...f(stored) }), shareUrl: () => '' }, d);
              tab.render(el);
              for (let n = 0; n < 50 && !el.innerHTML.includes('gm-req-why'); n++) await tick();
              const before = el.innerHTML;
              tab.click(rg.answers(r)[0]);
              const want = trait === 'curioso'
                ? t('game.req.why.areas', { areas: r.conds.map((id) => t(`adv.${rg.byId.get(id).advisor}.name`)).join(' · ') })
                : trait === 'andariego'
                  ? t('game.req.why.medianP', { n: rg.provinces(r), median: trimmed(k.median.provinces, 1), area })
                  : t('game.req.why.median', { n: r.n, median: trimmed(k.median.n, 1), area });
              return [before.includes(esc(want)), el.innerHTML.includes(esc(want))];
            }
            out(Object.fromEntries(await Promise.all(['curioso', 'exigente', 'andariego'].map(async (x) => [x, await onTrait(x)]))));
        """)
        self.assertEqual(got, {"curioso": [True, True], "exigente": [False, True], "andariego": [False, True]})

    def test_the_page_opens_the_tab_with_the_files(self):
        got = run(self.SETUP + """
            const h = harness();
            await h.open();
            await openRequest(h);
            for (let n = 0; n < 50 && !panel(h).includes('gm-req-why'); n++) await tick();
            out(panel(h).includes('gm-req-why'));
        """)
        self.assertTrue(got)

if __name__ == "__main__":
    unittest.main()
