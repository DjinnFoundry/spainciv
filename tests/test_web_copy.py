"""The game writing of the website (pipeline/build/game_copy.py, web/js/approx.js, DECISIONS A129, E368-E372): the web's
rounding in Python and in the browser, the checks, and every expedition card, advisor line, request, Novedades
headline and sentence of «Desde tu última visita» (E392) held to them in both languages. The Unciv mod's popups have their own test, tests/test_unciv_copy.py."""

import json
import re
import unittest

from pipeline.build import game_copy as copy
from pipeline.core.paths import ROOT
from pipeline.core.store import read_web
from tests import test_camino_js as CJ
from tests import test_expedicion_js as X
from tests import test_peregrino_js as PJ
from tests import test_game_js as G
from tests import test_rci_js as RCI
from tests import test_ruido_js as RU
from tests import test_vuelta_js as V
from tests.test_game_requests_js import REQ
from tests.test_game_diary_js import SETUP as DIARY

DATA = ROOT / "sites" / "es" / "data"
LANGS = ("es", "en")
KEYS = ("economy", "energy", "hacienda", "knowledge", "land", "military", "culture", "people", "prosperity", "commerce",
        "explorer")

# The web's game texts before the rewrite (3 December 2026): what the checks exist to stop.
OLD = {
    "card": ("Renta por persona: el municipio con el valor más alto de España es Pozuelo de Alarcón (Madrid): 32.612 € "
             "(renta neta por persona).",
             "Bares: el municipio con el valor más alto de España es Galende (Zamora): 13,7 bares y pubs por 1.000 "
             "habitantes.",
             "España: 0,86 bares y pubs por 1.000 habitantes",
             "Patrimonio Mundial: Ciudad Histórica de Toledo, sitio n.º 379 de la lista de la UNESCO, inscrito por los "
             "criterios (i), (ii), (iii) y (iv), culturales.",
             "Parque Nacional: Parque Nacional del Teide. 5.113.021 visitantes en 2025, de 15.810.283 en toda la Red."),
    "line": ("En Jaén, el 22,8 % de los ocupados trabaja en el campo, según el Censo del INE (2024); en toda España, el "
             "4,1 %.",
             "Medí un grado de meridiano; ahora mido otra cosa: el área urbana de Madrid tiene 6.611.542 residentes y la "
             "de Teruel, 36.240, según el Padrón del INE (2025)."),
    "request": ("El Cartógrafo (Explorador) te encarga: busca un hexágono con más de 1000 m de altitud media y renta por "
                "persona por encima de la de España (15.954 €, media por habitante de los municipios con dato).",),
    "headline": ("Aeropuertos de Aena: 321.588.154 pasajeros en 2025, un 3,9 % más que en 2024 (309.371.619)",
                 "3804 de los 8132 municipios con cifra en los dos años perdieron población entre el 1 de enero de 2024 y "
                 "el de 2025",
                 "Embalses peninsulares: 58,6 % la semana del 24 de noviembre de 2026, 1,6 puntos más que la anterior",
                 "Incendios de 2025: 401.266 ha en 1322 perímetros del EFFIS, 4,1 veces la media de 2016-2024 (98.118 ha)"),
}


class RoundingTest(unittest.TestCase):
    def test_rounded_says_unos_within_near_and_casi_or_mas_de_beyond(self):
        cases = {37179: ("unos 37.000", "about 37,000"), 6749371: ("casi siete millones", "almost seven million"),
                 21220: ("más de 21.000", "over 21,000"), 85.3: ("unos 85", "about 85"), 13.7: ("casi 14", "almost 14"),
                 6500000: ("seis millones y medio", "six and a half million"), 0.86: ("0,9", "0.9"), 0.97: ("casi 1", "almost 1"), 0: ("0", "0")}
        for x, want in cases.items():
            self.assertEqual((copy.rounded(x, "es"), copy.rounded(x, "en")), want, x)
        self.assertEqual(copy.rounded(341001, "es", feminine=True), "unas 340.000")
        self.assertEqual(copy.rounded(556584674, "es", feminine=True), "unos 560 millones", "millones is masculine")

    def test_shares_changes_and_halves(self):
        self.assertEqual([copy.rounded_pct(p, "es") for p in (0.979, 0.527, 0.086, 0.004, 0.15)],
                         ["casi el 100 %", "cerca del 53 %", "casi el 9 %", "el 0,4 %", "el 15 %"])
        self.assertEqual(copy.rounded_pct(0.62, "en"), "over 60%")
        self.assertEqual(copy.rounded_change(-0.078, "es"), "ha bajado casi un 8 %")
        self.assertEqual(copy.rounded_change(0.1234, "en"), "has grown by over 12%")
        self.assertEqual(copy.rounded_change(0.0004, "es"), "no ha cambiado")
        self.assertEqual(copy.share_words(3804 / 8132, "es"), "casi la mitad")
        self.assertEqual(copy.share_words(1 / 3, "en"), "roughly one in three")
        self.assertEqual(copy.share_words(0.72, "es"), "más del 70 %")
        self.assertEqual(copy.de_millions("unos 320 millones pasajeros, un millón y medio visitantes"),
                         "unos 320 millones de pasajeros, un millón y medio de visitantes")

    def test_the_mod_keeps_its_own_tolerance(self):
        """The Unciv mod's popups round with ROUND_TOLERANCE and no «unos» (A128): unchanged."""
        self.assertEqual(copy.approx(593_964, "es"), "casi 600.000")
        self.assertEqual(copy.approx(85.3, "es"), "casi noventa")
        self.assertEqual(copy.rounded(85.3, "es"), "unos 85")


@unittest.skipUnless(X.NODE, "node is not installed")
class ParityTest(unittest.TestCase):
    """web/js/approx.js writes the expedition cards; it must round as game_copy does."""

    VALUES = [0.86, 0.97, 1, 2.5, 7.4, 8.9, 10, 13.7, 36, 52.7, 85.3, 99.6, 143.2, 1409, 1647, 1755, 5243, 21220, 32062, 32612,
              37179, 64000, 203275, 341001, 1500000, 2385000, 5113021, 6500000, 6749371, 321588154, 556584674]
    SHARES = [0.004, 0.0097, 0.01, 0.086, 0.15, 0.2025, 0.49, 0.527, 0.62, 0.979, 1.0]

    def test_the_browser_rounds_as_python(self):
        got = X.run(f"""
            const A = await import('./web/js/approx.js');
            const v = {json.dumps(self.VALUES)}, s = {json.dumps(self.SHARES)};
            console.log(JSON.stringify(['es', 'en'].map((l) => ({{ n: v.map((x) => A.approx(x, l)),
              f: v.map((x) => A.approx(x, l, {{ feminine: true }})), p: s.map((x) => A.approxPct(x, l)) }}))));
        """)
        for k, lang in enumerate(LANGS):
            self.assertEqual(got[k]["n"], [copy.rounded(x, lang) for x in self.VALUES], lang)
            self.assertEqual(got[k]["f"], [copy.rounded(x, lang, feminine=True) for x in self.VALUES], lang)
            self.assertEqual(got[k]["p"], [copy.rounded_pct(x, lang) for x in self.SHARES], lang)


class CheckTest(unittest.TestCase):
    def test_the_old_texts_fail(self):
        for kind, texts in OLD.items():
            check = copy.headline_problems if kind == "headline" else copy.web_problems
            for text in texts:
                self.assertTrue(check(text, "es"), text)
        self.assertIn("an exact Spain line", copy.web_problems(OLD["card"][2], "es"))
        self.assertIn("a criteria list", copy.web_problems(OLD["card"][3], "es"))
        self.assertIn("a decimal: 13,7", copy.web_problems(OLD["card"][1], "es"))
        self.assertIn("X of the Y", copy.headline_problems(OLD["headline"][1], "es"))

    def test_years_units_and_names_are_not_the_figure(self):
        for text, lang in (("Desde 2021, la población de Zamora ha bajado más de un 2 %.", "es"),
                           ("En Galende (Zamora) hay casi 14 bares por cada mil vecinos, la cifra más alta de España.", "es"),
                           ("En Tres Cantos (Madrid) vive casi el 6 % de la población.", "es"),
                           ("Today almost 100% of Spain's households are covered at 100 Mbps or more.", "en"),
                           ("In Huesca, people who reach 65 live 22 more years on average.", "en")):
            self.assertEqual(copy.web_problems(text, lang), [], text)
        self.assertEqual(copy.web_problems("Treinta incendios en diez años.", "es"), ["2 numbers"])
        self.assertEqual(copy.web_problems("About seven and a half million trips ended in Spain.", "en"), [])
        self.assertEqual(copy.web_problems("Unos siete millones y medio de viajes.", "es"), [])

    def test_a_time_of_day_is_one_figure_to_ten_minutes(self):
        self.assertEqual(copy.web_problems("En España se come hacia las 14:40 en invierno y en verano.", "es"), [])
        self.assertEqual(copy.web_problems("In Spain people eat around 14:40 in winter and in summer.", "en"), [])
        self.assertEqual(copy.web_problems("Se come hacia las 14:39.", "es"), ["an unrounded time: 14:39"])
        self.assertEqual(copy.web_problems("A las 14:40 comen cuatro millones.", "es"), ["2 numbers"])

    def test_a_change_in_points_below_ten_keeps_its_decimal(self):
        self.assertEqual(copy.web_problems("Los embalses han subido 2,9 puntos.", "es"), [])
        self.assertEqual(copy.web_problems("The reservoirs rose 1.5 points.", "en"), [])
        self.assertEqual(copy.web_problems("Los embalses han subido 12,5 puntos.", "es"), ["a decimal: 12,5"])
        self.assertEqual(copy.web_problems("Hay 2,9 embalses.", "es"), ["a decimal: 2,9"])

    def test_a_headline_may_carry_its_figure_and_comparison(self):
        self.assertEqual(copy.headline_problems("Aeropuertos de Aena: unos 320 millones de pasajeros, un 3,9 % más que en "
                                                "2024", "es"), [])
        self.assertTrue(copy.headline_problems("Más subieron: Jaén (+10,7 %), Lleida (+9,5 %), Palencia (+9,2 %)", "es"))


class BuiltTextsTest(unittest.TestCase):
    """Every game text the Spain site shows, as built today, in both languages."""

    def test_advisor_lines(self):
        seen = 0
        for key in KEYS:
            doc = read_web(DATA, f"consejeros_{key}.json", LANGS)
            for line in doc["lines"] + doc.get("favor_lines", []):
                for lang in LANGS:
                    self.assertEqual(copy.web_problems(line["text"][lang], lang), [], (line["id"], lang, line["text"][lang]))
                    seen += 1
        self.assertEqual(seen, 2 * (106 + 9))  # the lines and the favor lines of the nine ministries that ask (E403)

    def test_novedades_headlines(self):
        items = read_web(DATA, "novedades.json", LANGS)["items"]
        self.assertTrue(items)
        for it in items:
            for lang in LANGS:
                self.assertEqual(copy.headline_problems(it["title"][lang], lang), [], (it["id"], lang, it["title"][lang]))

    def test_the_businesses_section_headline(self):
        # The Economy advisor's «Empresas activas» (spain_empresas, A388): one rounded figure a sentence.
        lines = read_web(DATA, "empresas.json", LANGS)["headline"]
        self.assertGreaterEqual(len(lines), 2)
        for text in lines:
            for lang in LANGS:
                self.assertEqual(copy.web_problems(text[lang], lang), [], text[lang])

    @unittest.skipUnless(X.NODE and X.BUILT, "node is not installed or expediciones.json is not built")
    def test_expedition_cards(self):
        for lang in LANGS:
            cards = X.run(X.MODEL + """
                out(deck.kinds.flatMap((kind) => deck.piles[kind].map((card) =>
                  ({ id: card.id, kind, finding: M.cardText(ctx, { kind, card }, deck.floor).finding }))));
            """, lang)
            self.assertGreater(len(cards), 500)
            for c in cards:
                text = c["finding"]
                self.assertTrue(text and "{" not in text and "expedicion." not in text, (c["id"], text))
                if c["kind"] == "novedad":  # the card says the Novedades headline, held to its own rules
                    self.assertEqual(copy.headline_problems(text.split(": ", 1)[1], lang), [], (c["id"], lang, text))
                else:
                    self.assertEqual(copy.web_problems(text, lang), [], (c["id"], lang, text))

    @unittest.skipUnless(RCI.js_app.NODE and RCI.BUILT, "node is not installed or rci.json is not built")
    def test_rci_meter_sentences(self):
        for lang in LANGS:
            lines = RCI.headlines(lang)
            self.assertGreater(len(lines), 20)
            for text in lines:
                self.assertEqual(copy.web_problems(text, lang), [], text)
                self.assertNotRegex(text, r"\{|rci\.")

    @unittest.skipUnless(X.NODE and X.BUILT, "node is not installed or expediciones.json is not built")
    def test_the_chronicler_says_no_figure(self):
        for lang in LANGS:
            lines = X.run(X.DATA + """
                const { t } = await import('./web/js/i18n.js');
                const keys = ['new', 'most', 'other'].map((k) => `expedicion.cronista.${k}`);
                out([...keys.map((k) => `${t(k)} ${t('expedicion.cronista.lens')}`), t('expedicion.cronista.lens'),
                     t('expedicion.fog', { explore: t('explore.title', { name: world.country.name }) })]);
            """, lang)
            self.assertEqual(len(lines), 5)
            for text in lines:
                self.assertTrue("{" not in text and "expedicion." not in text, text)
                self.assertNotRegex(text, r"\d", text)
                self.assertEqual(copy.web_problems(text, lang), [], text)

    @unittest.skipUnless(G.NODE, "node is not installed")
    def test_requests_say_no_figure(self):
        for lang in LANGS:
            # Every lead the favor gives (DECISIONS E402) and the hint, also without figures.
            texts = G.run(REQ + """const states = load('states');
                out(rg.pool.flatMap((req) => [0, 1, 2].map((l) => R.requestText(rg, req, l)).concat(R.hintText(rg, req, states))));""", lang)
            self.assertGreater(len(texts), 400)
            for text in texts:
                self.assertNotRegex(text, r"\d", text)
                self.assertEqual(copy.web_problems(text, lang), [], text)

    @unittest.skipUnless(V.NODE and V.BUILT, "node is not installed or vuelta.json is not built")
    def test_since_your_last_visit(self):
        for lang in LANGS:
            texts = V.sentences(lang)
            self.assertGreater(len(texts), 30)
            for text in texts:
                self.assertTrue("{" not in text and "vuelta." not in text, text)

    @unittest.skipUnless(G.NODE, "node is not installed")
    def test_diary_lines(self):
        """Every sentence the game's diary writes (DECISIONS E393): the hex of the day won at each try and lost, every
        request met and unmet, every «Tres ciudades» game (A343), every milestone, the totals, the undated lines and the fold of more expeditions. The expedition lines are the cards' findings,
        checked above."""
        for lang in LANGS:
            texts = G.run(REQ + DIARY + """
                const { t } = await import('./web/js/i18n.js');
                const v = view({}, null), c = ctxFor(v), cell = pool[0];
                const items = [
                  ...[1, 2, 3, 4, 5, 6].map((tries) => hex(1, cell, { tries })), hex(1, cell, { won: false, tries: 6, best: 412 }),
                  ...rg.pool.flatMap((req) => [true, false].map((won) => {
                    const at = won ? rg.answers(req)[0] : -1;
                    return { k: 'req', day: 1, id: req.id, conds: req.conds, asker: R.asker(rg, req), won, tries: won ? 1 : 5,
                             cell: at, ...D.placeIds(w.raw, at, fipsSet) };
                  })),
                  ...A.provincesOf(v).flatMap((p) => [{ k: 'album', fips: p.fips }, { k: 'new', fips: p.fips }]),
                  ...v.communities.map((cm) => ({ k: 'community', code: cm.code })),
                  ...M.MODES.filter((m) => m.wins).map((m) => ({ k: 'mode', id: m.id })),
                  ...D.STREAKS.map((n) => ({ k: 'streak', n })),
                  ...[1, 2, 3].flatMap((n) => [null, 'land', 'economy', 'knowledge', 'culture', 'people'].map((gov) =>
                    pt(1, pool.slice(0, n), { gov }))),
                ];
                const undated = (u) => [...u.lines, u.note];
                const counts = [1, 2].flatMap((n) => [...DP.totalLines({ hex: n, req: n, pt: n, xp: n }),
                  ...undated(DP.undatedLines({ games: n, requests: n, upTo: 40 * n })), t('game.diary.xp.more', { n })]);
                // The expedition lines that are not a card's finding, the tab's own states and the week card's words.
                const place = { place: placeOf(cell) };
                const tabWords = [...undated(DP.undatedLines({ games: 0, requests: 0, upTo: 1 })),
                  ...['gone', 'loading', 'loadError'].map((k) => t(`game.diary.xp.${k}`, { n: 12 })), t('game.diary.xp.hidden'),
                  t('game.diary.loading'), t('game.diary.unavailable'), t('game.diary.card.yesterday'),
                  t('game.diary.card.hexWon', place), t('game.diary.card.hexLost', place)];
                out([...items.map((x) => DP.itemText(x, c).text), ...DP.exactLines(items), ...counts, ...tabWords]);
            """, lang)
            self.assertGreater(len(texts), 300)
            for text in texts:
                self.assertTrue(text and "{" not in text and not re.search(r"\bgame\.\w", text), text)

    @unittest.skipUnless(G.NODE, "node is not installed")
    def test_advisor_memories(self):
        """Every sentence an advisor says of the logbook (DECISIONS E655): each kind for each ministry, and the figure of
        each of the ten measures on 200 land hexes. One figure at most per sentence, and the rounded figure is the
        Python rounding of the exact value the fold gives."""
        for lang in LANGS:
            got = G.run(REQ + DIARY + """
                const MM = await import('./web/js/ext/game/memoria.js');
                const c = { w, isLand, placeOf }, today = 30, events = [], figures = [];
                const keys = Object.keys(MM.MEASURES), asks = new Set(R.CONDITIONS.map((x) => x.advisor));
                const { ADVISORS } = await import('./web/js/ext/game/partidaBase.js');
                const cells = g.land.filter((x, k) => k % Math.floor(g.land.length / 200) === 0).slice(0, 200);
                const say = (key, m) => MM.words(m, key, { c, lang: LANG, today });
                const at = (e) => ({ kind: e.k, day: e.day, item: e, cell: e.cell, place: { name: placeOf(e.cell), cells: [e.cell] }, lineId: null });
                for (const key of keys) {
                  const r = (won, asker = key) => ({ k: 'req', day: 29, conds: ['alto', 'seco'], asker, won, tries: won ? 2 : 5, cell: won ? cells[0] : -1 });
                  const ms = [
                    ...[1, 2, 3, 4, 5, 6].map((tries) => at(hex(29 - tries, cells[0], { tries }))),
                    at(hex(29, cells[0], { won: false, tries: 6 })), at({ ...pt(29), cell: cells[0] }), at(r(true, 'land')),
                    ...(asks.has(key) ? [at(r(true)), { kind: 'req', day: 29, item: r(false), cell: null, place: null, lineId: null }] : []),
                    ...(ADVISORS.includes(key) ? [{ kind: 'gov', day: 28, item: pt(28), cell: null, place: null, lineId: null }] : []),
                    ...[7, 9, 30, 365].map((n) => ({ kind: 'away', day: today - n, item: null, cell: null, place: null, lineId: null, n })),
                  ];
                  events.push(...ms.flatMap((m) => say(key, { ...m, cell: null }).sentences));
                  const id = MM.MEASURES[key], lens = id && id !== 'shore' ? lenses.get(id) : null, values = lens ? await lensValues(lens) : null;
                  for (const cell of cells) {
                    const wd = MM.words(at(hex(29, cell)), key, { lens, values, c, lang: LANG, today });
                    if (wd.sentences.length > 1) figures.push({ key, lens: id, v: lens ? values[cell] : w.raw.elev[cell], format: lens?.format ?? null,
                      unit: lens?.unit ?? null, feminine: ['density', 'affiliates'].includes(id), text: wd.sentences[1], exact: wd.exact[0] ?? null });
                  }
                }
                out({ events, figures });
            """, lang)
            self.assertGreater(len(got["events"]), 150)
            for text in got["events"]:
                self.assertTrue(text and "{" not in text and not re.search(r"\b(game|adv)\.\w", text), text)
                self.assertEqual(copy.web_problems(text, lang), [], text)
            self.assertEqual({f["key"] for f in got["figures"]}, {k for k in KEYS if k not in ("commerce", "hacienda")})
            for f in got["figures"]:
                text = f["text"]
                self.assertTrue("{" not in text and not re.search(r"\b(game|adv)\.\w", text), text)
                self.assertEqual(copy.web_problems(text, lang), [], text)
                if f["lens"] in ("heritage", "castles"):
                    # A count is said exactly: in words in the strip, in digits in the fold.
                    self.assertTrue(f["v"] in (0, 1) or copy.number_words(f["v"], lang) in text, text)
                    self.assertEqual(re.sub(r"\D", "", f["exact"].rsplit(": ", 1)[1]), str(f["v"]), f["exact"])
                elif f["lens"] == "shore":
                    if "altitud" in text or "above sea level" in text:
                        self.assertIn(copy.rounded(f["v"], lang), text)
                        self.assertEqual(re.sub(r"\D", "", f["exact"].rsplit(": ", 1)[1]), str(f["v"]), f["exact"])
                elif f["format"] == "pct":
                    self.assertIn(copy.rounded_pct(f["v"], lang), text)
                else:
                    self.assertIn(copy.rounded(f["v"], lang, feminine=f["feminine"]), text)

    @unittest.skipUnless(CJ.NODE, "node is not installed")
    def test_camino_sentences(self):
        # Every sentence of the Camino tab, at every stage, on a day before, on and after the goal, with today still to
        # play or over (the offer to leave a Camino that cannot arrive among them), arrived on time and late; plus the
        # «Hoy» line of every stamp.
        for lang in LANGS:
            texts = CJ.run("""
                const all = [];
                for (const today of [5, 209, 210, 240, 241, 300]) {
                  all.push(...Object.values(C.sentences(doc, C.normalize(null), today)).flat());
                  let s = C.begin(null, 1, { won: true });
                  for (let d = 2; d <= 34; d++) {
                    for (const puzzle of [{}, { over: true }]) all.push(...Object.values(C.sentences(doc, s, today, puzzle)).flat());
                    all.push(C.stampNews(doc, s, d - 1));
                    s = C.stamp(s, d);
                  }
                }
                const late = C.normalize({ start: 230, stamps: Array.from({ length: 33 }, (_, k) => 230 + k) });
                all.push(...Object.values(C.sentences(doc, late, 300)).flat());
                out([...new Set(all.filter((x) => x != null))]);
            """, lang)
            self.assertGreater(len(texts), 100)
            for text in texts:
                self.assertTrue("{" not in text and "game.camino" not in text, text)
                self.assertTrue(text[0].isupper(), (lang, text))  # a sentence, not a fragment
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))


    @unittest.skipUnless(PJ.NODE, "node is not installed")
    def test_agosto_sentences(self):
        # Every sentence of «Andar en agosto» (agosto.js): each town of every stage walked from every departure hour, the
        # verdict (arrived, or dry with how far and the last town), the record lines and the share line without its link.
        for lang in LANGS:
            texts = PJ.run("""
                const all = new Set();
                for (const s of doc.stages) {
                  const sun = A.sunFor(s, 2026), latest = A.latestHour(s, sun);
                  for (const h of A.HOURS) {
                    const r = A.walk(s, h, sun);
                    for (const e of r.events) if (e.kind === 'town' || e.kind === 'start') Object.values(A.townSentences(s, e)).forEach((x) => all.add(x));
                    Object.values(A.sentences(s, r, h, latest)).forEach((x) => x && all.add(x));
                    Object.values(A.sentences(s, r, h, null)).forEach((x) => x && all.add(x));
                    all.add(A.shareText(s, h, r, null));
                  }
                }
                out([...all]);
            """, lang)
            self.assertGreater(len(texts), 300)
            outcomes = {"es": ("Llegaste a", "Te quedaste sin agua", "Con esta botella se llega", "Se podía salir"),
                        "en": ("You made it", "You ran out", "With this bottle every", "You could leave")}
            for start in outcomes[lang]:
                self.assertTrue(any(x.startswith(start) for x in texts), (lang, start))
            for text in texts:
                self.assertTrue("{" not in text and "game.agosto" not in text, text)
                self.assertTrue(text[0].isupper(), (lang, text))
                self.assertEqual(copy.web_problems(text, lang), [], (lang, text))

    @unittest.skipUnless(PJ.NODE, "node is not installed")
    def test_agosto_fold(self):
        # The fold's exact-figure lines of every stage (agosto.foldLines, what agostoPanel's fold shows), in both
        # languages: the shared rules, every placeholder filled.
        for lang in LANGS:
            lines = PJ.run("out([...new Set(doc.stages.flatMap((s) => A.foldLines(doc, s, A.sunFor(s, 2026))))]);", lang)
            self.assertGreater(len(lines), 33 * 3)
            for text in lines:
                self.assertTrue("{" not in text and "game.agosto" not in text, text)
                self.assertEqual(copy.fold_problems(text, lang), [], (lang, text))

    @unittest.skipUnless(RU.NODE, "node is not installed")
    def test_ruido_unit_lines(self):
        # The night noise tooltip's unit sentences (ruido/model.js unitLine), one official figure each (E708).
        for lang in LANGS:
            for text in RU.unit_lines(lang):
                self.assertTrue("{" not in text and "ruido." not in text, text)
                self.assertEqual(copy.web_problems(RU.names_out(text), lang), [], (lang, text))


if __name__ == "__main__":
    unittest.main()
