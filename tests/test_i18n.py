"""The interface string tables (web/js/i18n.js, web/js/i18n/<lang>/*.js), the locale number formats (web/js/format.js),
and the texts of Spain's data files in both of its languages (sites/es/data, pipeline/core/lang.py).

Run with node; skipped without it. English is the original usaciv text, so the checks that matter most for the US
map are that every key the code uses has an English string, that index.html's static text still matches the English
table that replaces it, and that the en-US number formats are the original ones. Spain is published in Spanish and
English: every Spanish key has a Spain English string (web/js/i18n/en-ES over the US English) that speaks of Spain,
and every data text has its English version, without Spanish left in it.
"""

import json
import os
import re
import shutil
import subprocess
import unittest

from pipeline.build.spain_clima_futuro import FILE as CLIMA_FUTURO, COMBOS as CLIMA_COMBOS
from pipeline.build.spain_consejeros import PRODUCES as CONSEJEROS
from pipeline.build.spain_novedades import KINDS as NOVEDADES_KINDS
from pipeline.core.lang import Text
from pipeline.core.paths import ROOT
from pipeline.core.store import read_web
from pipeline.sources.es.fiestas_autonomicas import COMMUNITIES
from pipeline.sources.es.firms import ACKNOWLEDGEMENT as FIRMS_ACKNOWLEDGEMENT
from pipeline.sources.es.nasa_eclipses import ACKNOWLEDGEMENT as NASA_ECLIPSES_ACKNOWLEDGEMENT

from lines_js import ROW_LINES  # their rows hold forms and names, no text (DECISIONS A470)

NODE = shutil.which("node")
WEB_JS = ROOT / "web" / "js"
# t("key"), t('key') or t(`key`) with a literal key: the keys the code asks for.
KEY_USE = re.compile(r"""\bt\(\s*(["'`])([A-Za-z0-9_.@-]+)\1""")
# usOr("key"): "key.us" on the US map, "key" elsewhere (web/js/i18n.js).
US_OR_USE = re.compile(r"""\busOr\(\s*(["'`])([A-Za-z0-9_.@-]+)\1""")


def node(script: str) -> str:
    out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stderr)
    return out.stdout


def used_keys() -> dict[str, str]:
    """Every literal key passed to t() in web/js (both strings of a usOr() key), with the first file that uses it."""
    keys: dict[str, str] = {}
    for f in sorted(WEB_JS.rglob("*.js")):
        if "i18n" in f.relative_to(WEB_JS).parts[0]:
            continue
        text, where = f.read_text(encoding="utf-8"), str(f.relative_to(ROOT))
        for m in KEY_USE.finditer(text):
            keys.setdefault(m.group(2), where)
        for m in US_OR_USE.finditer(text):
            keys.setdefault(m.group(2), where)
            keys.setdefault(m.group(2) + ".us", where)
    return keys


def spain_lens_names() -> dict[str, dict[str, str]]:
    """{lens id: {lang: name}} of Spain's lenses.json and its English overlay."""
    lenses = json.loads((ROOT / "sites" / "es" / "data" / "lenses.json").read_text())["lenses"]
    overlay = json.loads((ROOT / "sites" / "es" / "data" / "lenses.en.json").read_text())["lenses"]
    return {l["id"]: {"es": l["name"], "en": overlay.get(str(k), {}).get("name", l["name"])} for k, l in enumerate(lenses)}


@unittest.skipUnless(NODE, "node is not installed")
class TablesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = node("""
            import { readdirSync } from 'node:fs';
            const tables = {};
            for (const lang of ['en', 'es', 'en-ES']) {
                const merged = (await import(`./web/js/i18n/${lang}.js`)).default;
                const parts = {};
                for (const f of readdirSync(`web/js/i18n/${lang}`)) parts[f] = Object.keys((await import(`./web/js/i18n/${lang}/${f}`)).default);
                tables[lang] = { merged, parts };
            }
            console.log(JSON.stringify(tables));
        """)
        tables = json.loads(out)
        cls.en, cls.es, cls.en_es = tables["en"]["merged"], tables["es"]["merged"], tables["en-ES"]["merged"]
        cls.parts = {lang: tables[lang]["parts"] for lang in tables}

    def spain_english(self, key):
        """The English the map of Spain shows for `key` (i18n.js: en-ES over en)."""
        return self.en_es.get(key, self.en.get(key))

    def test_every_used_key_has_an_english_string(self):
        missing = {k: f for k, f in used_keys().items() if k not in self.en}
        self.assertEqual(missing, {})

    def test_every_whats_new_kind_says_how_it_is_made(self):
        """The What's new panel reads novedades.how.<kind> for each kind in the feed (ext/novedades/index.js)."""
        for kind in NOVEDADES_KINDS:
            self.assertIn(f"novedades.how.{kind}", self.es, kind)
            self.assertIn(f"novedades.how.{kind}", self.en, kind)

    def test_spanish_covers_english(self):
        # Keys ending in ".us" are United States content that only the English (US) site shows.
        self.assertEqual(sorted(k for k in self.en if k not in self.es and not k.endswith(".us")), [])
        self.assertEqual(sorted(k for k in self.es if k not in self.en), [])

    def test_same_placeholders(self):
        def holes(v):
            texts = v.values() if isinstance(v, dict) else [v]
            return {h for s in texts for h in re.findall(r"\{(\w+)\}", s)}

        diff = {k: (holes(self.en[k]), holes(v)) for k, v in self.es.items() if k in self.en and holes(v) != holes(self.en[k])}
        self.assertEqual(diff, {})

    def test_plural_entries_have_one_and_other(self):
        for table in (self.en, self.es, self.en_es):
            for k, v in table.items():
                if isinstance(v, dict):
                    self.assertEqual(sorted(v), ["one", "other"], k)

    def test_the_first_half_has_the_keys_of_the_code_outside_the_extensions(self):
        """The package loads <lang>.first.js before the first paint and <lang>.rest.js after it, before the extensions
        install (A488): every key the code outside web/js/ext uses, literal or by its prefix, is in the first half."""
        out = node("""
            const r = {};
            for (const lang of ['en', 'es']) {
              const first = (await import(`./web/js/i18n/${lang}.first.js`)).default;
              const rest = (await import(`./web/js/i18n/${lang}.rest.js`)).default;
              r[lang] = { first: Object.keys(first), rest: Object.keys(rest) };
            }
            console.log(JSON.stringify(r));
        """)
        halves = json.loads(out)
        web = ROOT / "web" / "js"
        used = set()
        for f in web.rglob("*.js"):
            rel = f.relative_to(web).as_posix()
            if rel.startswith(("ext/", "i18n/")) and rel != "ext/index.js":
                continue
            for m in re.finditer(r"\b(?:t|usOr|hasString)\(\s*([\"'`])([^\"'`$]+?)(\$\{|\1)", f.read_text(encoding="utf-8")):
                used.add(m.group(2))
            used.update(re.findall(r"`((?:lens|lines)\.)\$\{", f.read_text(encoding="utf-8")))
        self.assertGreater(len(used), 50)
        for lang, h in halves.items():
            first, both = set(h["first"]), set(h["first"]) | set(h["rest"])
            self.assertEqual(both, set(getattr(self, lang)))
            self.assertFalse(set(h["first"]) & set(h["rest"]))
            missing = sorted(k for k in used if (k not in first if not k.endswith(".") else not any(x.startswith(k) for x in first))
                             and (k in both or k.endswith(".")) and not k.endswith(".us"))
            self.assertEqual(missing, [], lang)

    def test_the_package_tables_load_the_page_language_in_two_halves(self):
        """i18n/lazy.js, which the package uses in all.js's place (A488): the first half, then the rest into the same
        table; the variant on its own; asking twice fetches once."""
        got = json.loads(node("""
            const L = await import('./web/js/i18n/lazy.js');
            const empty = Object.keys(L.TABLES).length;
            await Promise.all([L.loadTables('es', 'es-ES'), L.loadTables('es', 'es-ES')]);
            const first = Object.keys(L.TABLES.es).length, hasCore = 'core.pedia.sources' in L.TABLES.es;
            const hasGame = Object.keys(L.TABLES.es).some((k) => k.startsWith('game.'));
            const table = L.TABLES.es;
            await L.loadRest('es');
            await L.loadTables('en', 'en-ES');
            console.log(JSON.stringify({ empty, first, hasCore, hasGame, all: Object.keys(L.TABLES.es).length,
              same: table === L.TABLES.es, en: Object.keys(L.TABLES.en).length > 0, variant: 'en-ES' in L.VARIANTS,
              noEs: !('es-ES' in L.VARIANTS) }));
        """))
        self.assertEqual(got["empty"], 0)
        self.assertTrue(got["hasCore"])
        self.assertFalse(got["hasGame"])
        self.assertLess(got["first"], got["all"])
        self.assertEqual(got["all"], len(self.es))
        self.assertTrue(got["same"])  # t() keeps reading the same object
        self.assertTrue(got["en"] and got["variant"] and got["noEs"])

    def test_no_key_in_two_parts(self):
        for lang, parts in self.parts.items():
            seen: dict[str, str] = {}
            for f, keys in parts.items():
                for k in keys:
                    self.assertNotIn(k, seen, f"{lang}: {k} in {seen.get(k)} and {f}")
                    seen[k] = f

    def test_spain_english_covers_spanish(self):
        """Every string the map of Spain can show in Spanish has an English one with the same placeholders and plurals."""
        def holes(v):
            return {h for t in (v.values() if isinstance(v, dict) else [v]) for h in re.findall(r"\{(\w+)\}", t)}

        bad = {}
        for k, v in self.es.items():
            e = self.spain_english(k)
            if e is None or holes(e) != holes(v) or isinstance(e, dict) != isinstance(v, dict):
                bad[k] = (e, v)
        self.assertEqual(bad, {})

    def test_en_es_only_overrides_known_keys_in_their_part(self):
        self.assertEqual(sorted(k for k in self.en_es if k not in self.es or k.endswith(".us")), [])
        part_of = {k: f for f, keys in self.parts["en"].items() for k in keys}
        for f, keys in self.parts["en-ES"].items():
            for k in keys:
                self.assertEqual(part_of.get(k), f, k)
        self.assertEqual(sorted(k for k in self.en_es if self.en_es[k] == self.en.get(k)), [], "same as the US English")

    # English words about the United States, and the Spanish that allows each in a Spain English string: a key whose
    # Spanish speaks of the US too (the FEMA, the FAF's states and dollars) keeps them.
    US_TERMS = [
        (r"\bcount(y|ies)\b", r"condado"),
        (r"\bU\.S\.|\bUS\b|United States|\bAmerican", r"EE\. ?UU\.|Estados Unidos|estadounidense"),
        (r"\bdollars?\b|\$", r"dólar|\$"),
        (r"\bstates?\b|\bState\b", r"\bestados?\b|\bEstado\b(?! Unidos)"),  # "la red del Estado" is the state network
        (r"\bmetros?\b|\bmetropolitan\b|\bmicropolitan\b|\bmicros?\b", r"metropolitan|\bmicro"),
        (r"\bACS\b|\bCensus Bureau\b|\bCensus population estimates\b|\bB\d{5}\b", r"\bACS\b"),
        (r"\bBEA\b", r"\bBEA\b"), (r"\bBLS\b|\bQCEW\b", r"\bBLS\b|\bQCEW\b"), (r"\bOMB\b", r"\bOMB\b"),
        (r"\bFIPS\b", r"\bFIPS\b"), (r"\bFEMA\b|\bfederal\b", r"\bFEMA\b|federal"), (r"\bFAF\d?\b", r"\bFAF"),
        (r"\bUSACE\b|\bFAA\b|\bNPS\b|\bDoD\b|\bUSGS\b|\bEIA\b|\bMSHA\b", r"\bUSACE\b|\bFAA\b|\bNPS\b|\bDoD\b"),
        (r"lower 48|contiguous|\bAlbers\b|Alaska|Hawaii|Canada|Mexico", r"\b48\b|contiguos|Alaska|Hawái|Canadá|México"),
        (r"\bpounds\b|\blb\b|short tons", r"libras|toneladas cortas"),
    ]

    def test_spain_english_speaks_of_spain(self):
        # {placeholders} and file names (states.json, counties.json) are code, not words shown about the US.
        text = lambda v: re.sub(r"\{\w+\}|\b\w+\.json\b", " ", " ".join(v.values()) if isinstance(v, dict) else v)
        found = []
        for k, v in self.es.items():
            e = text(self.spain_english(k) or "")
            for us, es in self.US_TERMS:
                if re.search(us, e) and not re.search(es, text(v)):
                    found.append(f"{k}: {re.search(us, e).group(0)!r} in {e[:90]!r}")
        self.assertEqual(found, [], "\n".join(found))

    def test_the_spanish_map_cell_is_a_hexagono(self):
        # «Recursos en las casillas» sat next to «cada hexágono enseña su recurso»: the map's cell has one name. The
        # Unciv mod's own texts (play.*) speak of Unciv's tiles and are left out.
        text = lambda v: " ".join(v.values()) if isinstance(v, dict) else str(v)
        found = [k for k, v in self.es.items() if not k.startswith("play.") and re.search(r"\bcasillas?\b", text(v), re.I)]
        self.assertEqual(found, [])

    def test_spanish_says_tooltip_in_spanish(self):
        # «…y el tooltip dice qué parte…»: the Spanish copy says «al pasar el ratón». (Code comments are not strings.)
        found = [k for k, v in self.es.items() if re.search(r"\btooltips?\b", str(v), re.I)]
        self.assertEqual(found, [])

    def test_three_cities_has_one_name_and_english_quotes_it(self):
        # The tab said «3 ciudades» / "3 cities" while the game and the diary said «Tres ciudades»; the English diary
        # wrote the name bare ("your Three cities city"), which read as a typo.
        for table, quoted in ((self.es, "«{}»"), (self.en, "“{}”")):
            name = table["game.pt.name"]
            self.assertEqual(table["game.tab.partida"], name)
            for k, v in table.items():
                if k.startswith("game.diary.") and not k.startswith("game.diary.exact."):
                    for text in (v.values() if isinstance(v, dict) else [v]):
                        if name in text:
                            self.assertIn(quoted.format(name), text, k)

    def test_guess_the_hex_has_one_name(self):
        # The top-bar button said «Juego», its title «Juego del día», the panel «Adivina el hexágono» and the fog's hint
        # «el juego del día»: one game under three names (DECISIONS E735). The button and its titles say the name, and
        # «Tres ciudades», a daily game too, keeps «partida del día» (Spanish) and its "daily game" (its own keys, .pt).
        for table, quoted in ((self.es, "«{}»"), (self.en, "“{}”")):
            name = table["game.title"]
            self.assertNotIn("game.button", table)
            for k in ("game.button.title", "game.button.due", "game.button.streak"):
                self.assertTrue(table[k].startswith(f"{name}: "), k)
            for k in ("explore.hint", "explore.hint.touch", "expedicion.spoiler"):
                self.assertIn(quoted.format(name), table[k], k)
        text = lambda v: " ".join(v.values()) if isinstance(v, dict) else str(v)
        self.assertEqual([k for k, v in self.es.items() if re.search(r"juego del día", text(v), re.I)], [])
        self.assertEqual([k for k, v in self.en.items()
                          if not re.search(r"\.pt(\.|$)", k) and re.search(r"\bdaily game\b", text(v), re.I)], [])

    LENS_LABEL = re.compile(r"lens\.es\.(\w+)\.(short|sub)$")

    def lens_labels(self, table, part):
        return {m.group(1): v for k, v in table.items() if (m := self.LENS_LABEL.match(k)) and m.group(2) == part}

    def test_lens_short_labels_fit_and_every_long_name_has_one(self):
        # E329 hyphenated or cut a long name under its icon on the phone («Densi-dad d…», «Renta por…»); E737 gives the
        # bar a short label instead, at most 10 characters, for every lens of lenses.json whose name is longer.
        shorts = {lang: self.lens_labels(table, "short") for lang, table in (("es", self.es), ("en", self.en))}
        for lang, labels in shorts.items():
            self.assertEqual({k: v for k, v in labels.items() if not 0 < len(v) <= 10}, {}, lang)
        names = spain_lens_names()
        long = sorted(i for i, by_lang in names.items() if any(len(n) > 10 for n in by_lang.values()))
        self.assertEqual([i for i in long if i not in shorts["es"]], [])
        # Both tables label the same lenses: t() falls back to English, so a Spanish one missing would show English.
        self.assertEqual(sorted(shorts["es"]), sorted(shorts["en"]))

    def test_lens_labels_name_lenses_the_map_has(self):
        # A label for an id no lens has (a typo, a lens renamed) would sit in the table unseen: every id is a lens of
        # lenses.json or an id the extensions write (web/js/ext), as a string or as a template (`chimeneas_${p}` and
        # "co2").
        sources = [f.read_text() for f in (WEB_JS / "ext").rglob("*.js")]
        words = {m for text in sources for m in re.findall(r"""["'`]([a-z0-9_]+)["'`]""", text)}
        prefixes = {m for text in sources for m in re.findall(r"`([a-z0-9]+_)\$\{", text)}
        known = set(spain_lens_names()) | words | {p + w for p in prefixes for w in words}
        for part in ("short", "sub"):
            self.assertEqual(sorted(set(self.lens_labels(self.es, part)) - known), [], part)

    def test_technical_lens_names_have_plain_words_under_them(self):
        # E738: a name with an official acronym keeps it, and the picker says in plain words what it is; so do the
        # payment period (PMP) and the power cuts (TIEPI), whose acronyms the descriptions use.
        names = spain_lens_names()
        acronym = sorted(i for i, by_lang in names.items() if re.search(r"\b[A-Z]{3,}\b", by_lang["es"]))
        self.assertIn("irpf", acronym)
        subs = self.lens_labels(self.es, "sub")
        self.assertEqual([i for i in [*acronym, "payment_period", "cortes"] if i not in subs], [])
        self.assertEqual(sorted(subs), sorted(self.lens_labels(self.en, "sub")))

    def test_page_strings_match_index_html(self):
        """index.html is written in English for the US: the English table must say exactly what it says."""
        out = node("""
            import { PAGE_STRINGS } from './web/js/i18n.js';
            console.log(JSON.stringify(PAGE_STRINGS));
        """)
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        unescape = lambda s: s.replace("&amp;", "&")
        for sel, attr, key in json.loads(out):
            ident = sel.split()[-1].lstrip("#")
            if sel.startswith("#pedia ") or sel == "#loading":
                found = {"#pedia .modal-card": r'class="modal-card panel"[^>]*aria-label="([^"]*)"',
                         "#pedia [data-close]": r'data-close aria-label="([^"]*)"',
                         "#loading": r'<div id="loading">([^<]*)</div>'}[sel]
            else:
                found = rf'id="{re.escape(ident)}"[^>]*?{attr}="([^"]*)"'
            m = re.search(found, html)
            self.assertIsNotNone(m, sel)
            self.assertEqual(unescape(m.group(1)), self.en[key], key)


@unittest.skipUnless(NODE, "node is not installed")
class TranslateTest(unittest.TestCase):
    def run_t(self, world_country: dict, expr: str):
        return json.loads(node(f"""
            import {{ setCountry }} from './web/js/app/country.js';
            import {{ t, lang }} from './web/js/i18n.js';
            setCountry({{ country: {json.dumps(world_country)} }}, null);
            console.log(JSON.stringify({expr}));
        """))

    def test_language_follows_the_country(self):
        self.assertEqual(self.run_t({}, "[lang(), t('page.loading')]"), ["en", "Surveying the land…"])
        self.assertEqual(self.run_t({"lang": "es", "locale": "es-ES"}, "lang()"), "es")
        self.assertEqual(self.run_t({"lang": "xx"}, "[lang(), t('page.loading')]"), ["en", "Surveying the land…"])

    def test_spain_in_english_takes_its_own_strings(self):
        got = self.run_t({"id": "es", "lang": "en", "locale": "en-IE"}, "[t('page.search.placeholder'), t('page.loading')]")
        self.assertEqual(got, ["Search places or people", "Surveying the land…"])
        self.assertEqual(self.run_t({}, "t('page.search.placeholder')"), "Search cities & states")

    def test_placeholders_plurals_and_fallback(self):
        es = {"lang": "es", "locale": "es-ES"}
        got = self.run_t(es, "[t('nope.missing'), t('core.hexes', {n: 1}), t('core.hexes', {n: 3})]")
        self.assertEqual(got[0], "nope.missing")
        self.assertNotEqual(got[1], got[2])
        self.assertIn("3", got[2])


@unittest.skipUnless(NODE, "node is not installed")
class FormatTest(unittest.TestCase):
    CASES = "[compact(950), compact(1234), compact(123456), compact(1.6e6), compact(1.6e9), compact(2.1e12), money(2.1e12), " \
            "dollars(35200), int(1234567), pct(0.1234), pct(0.5, 0), popShort(6.6e6), popShort(350000), fixed(3.25, 1)]"

    def formats(self, country: dict):
        return json.loads(node(f"""
            import {{ setCountry }} from './web/js/app/country.js';
            import {{ compact, money, dollars, int, pct, popShort, fixed }} from './web/js/format.js';
            setCountry({{ country: {json.dumps(country)} }}, null);
            console.log(JSON.stringify({self.CASES}));
        """))

    def test_us_formats_are_the_original(self):
        self.assertEqual(self.formats({}), ["950", "1.2K", "123K", "1.6M", "1.6B", "2.10T", "$2.10T", "$35,200", "1,234,567",
                                            "12.3%", "50%", "6.6M", "350K", "3.3"])

    def test_weights_in_the_country_units(self):
        """The data keep short tons and pounds; the US map shows them as they are, Spain's in tonnes."""
        def weights(country):
            return json.loads(node(f"""
                import {{ setCountry }} from './web/js/app/country.js';
                import {{ shownTons, shownWeight }} from './web/js/format.js';
                setCountry({{ country: {json.dumps(country)} }}, null);
                console.log(JSON.stringify([shownTons(1102311), shownWeight(2204623), shownTons(null), shownWeight(null)]));
            """))
        self.assertEqual(weights({}), [1102311, 2204623, None, None])
        tonnes, cargo, *nulls = weights({"locale": "es-ES", "lang": "es"})
        self.assertAlmostEqual(tonnes, 1e6, delta=1)
        self.assertAlmostEqual(cargo, 1000, delta=0.01)
        self.assertEqual(nulls, [None, None])

    def test_iso_dates_are_the_same_day_for_every_visitor(self):
        """format.js isoDate: an ISO day or month in the country's locale, pinned to UTC (TZ west of it here)."""
        got = json.loads(subprocess.run([NODE, "--input-type=module", "-e", """
            import { setCountry } from './web/js/app/country.js';
            import { isoDate } from './web/js/format.js';
            setCountry({ country: { locale: 'es-ES', lang: 'es' } }, null);
            console.log(JSON.stringify([isoDate('2026-01-01'), isoDate('2026-11', { month: 'long', year: 'numeric' }),
              isoDate('2026-03-09', { day: 'numeric', month: 'short' }), isoDate('2026-01-01', undefined, 'en-IE')]));
        """], cwd=ROOT, capture_output=True, text=True, check=True, env={**os.environ, "TZ": "America/Los_Angeles"}).stdout)
        self.assertEqual(got, ["1 de enero de 2026", "noviembre de 2026", "9 mar", "1 January 2026"])

    def test_spain_english_formats(self):
        """Spain in English: en-IE, the English of a euro country, with the euro sign in front."""
        self.assertEqual(self.formats({"locale": "en-IE", "currency": "EUR", "lang": "en"}), [
            "950", "1.2K", "123.5K", "1.6M", "1.6B", "2.1T", "€2.1T", "€35,200", "1,234,567", "12.3%", "50%", "6.6M",
            "350K", "3.3"])
        tails = lambda country: json.loads(node(f"""
            import {{ setCountry }} from './web/js/app/country.js';
            import {{ withPct, withCurrency }} from './web/js/format.js';
            setCountry({{ country: {json.dumps(country)} }}, null);
            console.log(JSON.stringify([withPct("12"), withCurrency("5")]));
        """))
        self.assertEqual(tails({"locale": "en-IE", "currency": "EUR"}), ["12%", "€5"])
        self.assertEqual(tails({"locale": "es-ES", "currency": "EUR"}), ["12\u00a0%", "5\u00a0€"])
        self.assertEqual(tails({}), ["12%", "$5"])

    def test_spanish_formats(self):
        nb = " "
        self.assertEqual(self.formats({"locale": "es-ES", "currency": "EUR", "lang": "es"}), [
            "950", f"1,2{nb}mil", f"123,5{nb}mil", f"1,6{nb}M", f"1600{nb}M", f"2,1{nb}B", f"2,1{nb}B{nb}€", f"35.200{nb}€",
            "1.234.567", f"12,3{nb}%", f"50{nb}%", f"6,6{nb}M", f"350{nb}mil", "3,3"])


@unittest.skipUnless(NODE, "node is not installed")
class LanguageJsTest(unittest.TestCase):
    def test_overlay_lays_texts_over_lists_and_objects(self):
        got = json.loads(node("""
            import { overlay } from './web/js/app/data.js';
            const data = { vintage: "Padrón", lenses: [{ name: "Renta", values: [1, 2] }, { name: "Museos", names: ["Prado", "Catedral (+1)"] }] };
            overlay(data, { vintage: "INE Padrón", lenses: { "0": { name: "Income" }, "1": { names: { "1": "Cathedral (+1)" } } } });
            console.log(JSON.stringify(data));
        """))
        self.assertEqual(got, {"vintage": "INE Padrón", "lenses": [{"name": "Income", "values": [1, 2]},
                                                              {"name": "Museos", "names": ["Prado", "Cathedral (+1)"]}]})

    def test_load_data_fetches_the_overlay_of_the_chosen_language(self):
        got = json.loads(node("""
            import { setCountry } from './web/js/app/country.js';
            import { loadData } from './web/js/app/data.js';
            const files = { "data/x.json": { name: "Renta", n: 3 }, "data/x.en.json": { name: "Income" } };
            const asked = [];
            globalThis.fetch = async (path) => { asked.push(path); return { ok: path in files, status: 404, json: async () => structuredClone(files[path]) }; };
            const page = (text) => ({ getElementById: (id) => (id === "country-page" ? { textContent: JSON.stringify(text) } : null) });
            globalThis.location = new URL("https://spainciv.example/#lang=en");
            setCountry({ country: { id: "es" } }, page({ lang: "es", langs: { es: "es-ES", en: "en-IE" } }));
            const english = await loadData("x");
            globalThis.location = new URL("https://spainciv.example/#lang=es");
            setCountry({ country: { id: "es" } }, page({ lang: "es", langs: { es: "es-ES", en: "en-IE" } }));
            const spanish = await loadData("x");
            setCountry({ country: { id: "es" } }, page({ lang: "es", data: ["x"] }));
            const missing = await loadData("military").then(() => "loaded", (e) => e.message);
            console.log(JSON.stringify({ english, spanish, asked, missing }));
        """))
        self.assertEqual(got["english"], {"name": "Income", "n": 3})
        self.assertEqual(got["spanish"], {"name": "Renta", "n": 3})
        # A file the site does not list (page settings `data`) is never asked for: no 404 in the console.
        self.assertEqual(got["asked"], ["data/x.json", "data/x.en.json", "data/x.json"])
        self.assertIn("not in this map", got["missing"])

    def test_pick_lang_follows_url_then_saved_then_browser_then_first(self):
        got = json.loads(node("""
            import { pickLang } from './web/js/app/country.js';
            const langs = { es: "es-ES", en: "en-IE" };
            const at = (hash) => new URL(`https://spainciv.example/${hash}`);
            console.log(JSON.stringify([
                pickLang(langs, { loc: at("#lang=en&lens=income"), saved: "es", browser: ["es-ES"] }),
                pickLang(langs, { loc: at(""), saved: "es", browser: ["en-US"] }),
                pickLang(langs, { loc: at("#lang=xx"), saved: null, browser: ["fr-FR", "en-GB"] }),
                pickLang(langs, { loc: at(""), saved: null, browser: ["fr-FR"] }),
                pickLang(langs, { loc: at(""), saved: null, browser: [] }),
                pickLang(undefined, { loc: at("#lang=en"), saved: "en", browser: ["en"] }),
            ]));
        """))
        self.assertEqual(got, ["en", "es", "en", "es", "es", None])

    def test_the_sites_own_lang_from_before_a_switch_gives_way_to_the_choice(self):
        # DECISIONS A476: an entry the site wrote carries the number of language switches of that moment; Back to one
        # written before a switch brings a #lang= that is not a link's, so the choice wins. A pasted link (no mark) wins.
        got = json.loads(node("""
            import { pickLang } from './web/js/app/country.js';
            const langs = { es: "es-ES", en: "en-IE" };
            const loc = new URL("https://spainciv.example/#lens=income&lang=en");
            const pick = (saved, switchCount, entry) => pickLang(langs, { loc, saved, browser: ["es-ES"], entry, switchCount });
            console.log(JSON.stringify([
                pick("es", "1", { langSwitches: null }),  // written before the first switch
                pick("es", "2", { langSwitches: "1" }),   // written before a later one (back to the saved language)
                pick("es", "2", null),                    // a link pasted or opened
                pick("es", "2", { langSwitches: "2" }),   // written since: it says what is on screen
                pick(null, null, { langSwitches: null }), // never switched
                pick("es", "2", "something else"),
            ]));
        """))
        self.assertEqual(got, ["es", "es", "en", "en", "en", "en"])

    def test_back_past_a_switch_keeps_the_language_and_rewrites_the_entry(self):
        got = json.loads(node("""
            const saved = new Map();
            let reloads = 0, hashSet = null, state = null;
            Object.assign(globalThis, {
                localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v) },
                location: new URL("https://spainciv.example/"),
                history: { get state() { return state; },
                           replaceState(s, _t, href) { state = s; location.href = new URL(href, location.href).href; } },
                document: { querySelector: () => null, createElement: () => ({ setAttribute() {}, addEventListener() {} }) },
            });
            location.reload = () => reloads++;
            const { historyMark, setCountry, country, switchLang } = await import('./web/js/app/country.js');
            const { install } = await import('./web/js/ext/lang/index.js');
            const page = { getElementById: (id) => (id === "country-page" ? { textContent: JSON.stringify({ lang: "es", langs: { es: "es-ES", en: "en-IE" } }) } : null) };
            const load = (hash, entry) => {  // a page load at this entry, with the lang extension's hash key
                location.hash = hash;
                state = entry;
                setCountry({ country: { id: "es" } }, page);
                install({ hash: { register: (key, h) => (hashSet = h.set), soon() {} } });
                hashSet(new URLSearchParams(hash.slice(1)).get("lang"));
                return { lang: country().lang, hash: location.hash, mark: state, reloads };
            };
            const first = load("#lens=income&lang=es", historyMark());  // the site wrote it in Spanish
            switchLang("en");
            const switched = { saved: saved.get("lang"), hash: location.hash, mark: state, reloads };
            const back = load("#lens=age&lang=es", { langSwitches: null });  // Back to an entry from before the switch
            const link = load("#lens=age&lang=es", null);                    // a link in Spanish: shown, not saved
            // A link in English while Spanish is saved, the switch back to Spanish (the saved language does not
            // change), then Back to the English entries the site wrote before it.
            saved.set("lang", "es");
            const opened = load("#lens=age&lang=en", null);
            const linkMark = historyMark();  // what the hash state gives it, and the entries the site writes next
            switchLang("es");
            const again = load("#lens=age&lang=en", linkMark);
            console.log(JSON.stringify({ first, switched, back, link, opened, again, saved: saved.get("lang") }));
        """))
        self.assertEqual(got["first"], {"lang": "es", "hash": "#lens=income&lang=es", "mark": {"langSwitches": None}, "reloads": 0})
        self.assertEqual(got["switched"], {"saved": "en", "hash": "#lens=income&lang=en", "mark": {"langSwitches": "1"}, "reloads": 1})
        self.assertEqual(got["back"], {"lang": "en", "hash": "#lens=age&lang=en", "mark": {"langSwitches": "1"}, "reloads": 1})
        self.assertEqual(got["link"], {"lang": "es", "hash": "#lens=age&lang=es", "mark": None, "reloads": 1})
        self.assertEqual(got["opened"]["lang"], "en")
        self.assertEqual(got["again"], {"lang": "es", "hash": "#lens=age&lang=es", "mark": {"langSwitches": "2"}, "reloads": 2})
        self.assertEqual(got["saved"], "es")

class SpanishDataTest(unittest.TestCase):
    """Spain's data files (sites/es/data) are read by Spanish speakers: a text in them that carries common English
    words is a leftover of a US builder or of an English source (a vintage, a plant name, a unit).

    A small heuristic: words that are English and spelled like no Spanish (or Catalan, Galician, Basque) word, in every
    string that is not an id or a code. Proper names that hold one go in PROPER_NAMES, with the reason they stay."""

    DATA = ROOT / "sites" / "es" / "data"
    # Keys whose values are ids or codes, never shown as text.
    CODES = {"id", "type", "kind", "key", "icon", "motif", "rule", "group", "format", "scale", "higher_is", "color", "dark",
             "source", "sources", "file", "files", "sha256", "url", "cbsa", "county", "state", "naics", "via", "basis",
             "component", "tier", "status", "branch_from", "osm", "installation", "hex_state",  # military.json
             "district", "category", "unit_type", "qid", "ramp", "kinds", "industries", "site_url", "product", "lang",
             "national_basis",  # lenses.json: source | residents | hexes | hexes_land | hexes_covered | provinces_area (DECISIONS E204)
             "field_sources",  # nation.json: {advisor field: source id} (DECISIONS A125)
             "locale", "currency", "measure",  # trade.json: "tons"
             "map", "natural_wonders",  # unciv.json: the Unciv map and wonder, in the game's own (English) identifiers
             "bare", "start_bias", "resource", "seat",  # the bare map like the map; a nation's Unciv terrain, resource, seat
             "places_from",  # a lens's data file of tooltip lines (hacienda_municipios)
             "labels_by",  # lenses.json: "state", a lens with one tooltip line per province (the surnames)
             "values_by",  # lenses.json: "state", a lens with one value per province (the surnames)
             "values_from"}  # lenses.json: "lenses/<id>", the file of a lens's values (DECISIONS A178)
    # (file, key) whose values are codes in that file only: unciv.json's fire-season tile classes and drought terrains,
    # Unciv's filters, and the uniques of the laws of the Gaceta (the branch's opener and finisher too), Unciv's templates;
    # the future climate's agreement hatch (base64 bitsets, where "of" or "and" turn up);
    # aire.json: a station's area, rural subarea and method, which the browser names (web/js/i18n/*/aire.js);
    # mudarte.json: the cities.json field or lenses.json lens a criterion reads; expediciones.json: a card's lens and the
    # kinds of the deal's pattern; parecidos.json: the lens ids of a trivial group and of an agreement row or the control;
    # consejeros_<key>.json: the panel, measure, operation, level and lens ids of each line, a character's initials and
    # the language code of a quote's original; hacienda_cien_municipios.json: its column names, which the browser reads;
    # ruido.json: why a file of SICA's page is left out.
    FILE_CODES = {("unciv.json", "class"), ("unciv.json", "terrain"), ("unciv.json", "uniques"),
                  ("unciv.json", "opener"), ("unciv.json", "complete"), ("aire.json", "area"), ("aire.json", "rural"),
                  ("aire.json", "method"),
                  ("mudarte.json", "field"), ("mudarte.json", "lens"), ("expediciones.json", "lens"),
                  ("expediciones.json", "pattern"), ("parecidos.json", "lens_ids"),
                  ("parecidos.json", "lens"), ("hacienda_cien_municipios.json", "columns"),
                  ("partida_mejor.json", "code"), ("ruido.json", "reason"), ("empleo_publico.json", "groups"), ("empleo_publico.json", "views"),
                  ("empleo_publico.json", "functions")} | {(f"{CLIMA_FUTURO}_{c}.json", "hatch") for c in CLIMA_COMBOS} \
        | {(f, k) for f in CONSEJEROS for k in ("ministry", "advisor", "section", "character", "measure", "op", "level",
                                                "lens", "initials", "original_lang", "also_sources")} \
        | {(f"{f}.json", k) for f in ROW_LINES for k in ("lines", "rows")}
    CODE_VALUES = {"workers", "usd", "eur"}  # nation.json yields[].unit
    # (file, key) whose values are people's names as Wikidata writes them: some have only an English label ("Mark of
    # Toledo") and some surnames are English words ("Eva Forest"). The lens's, and the Unciv mod's great people
    # (unciv.json summary.great_people.people, rows of [name, group, community]).
    PEOPLE = {("personajes.json", "name"), ("unciv.json", "people")}
    # (file, key) whose values are battles and wars as Wikidata labels them: a battle with only an English label prints
    # in English in both languages ("Action of 17 July 1761"), as the panel's rules say (DECISIONS E273).
    BATTLES = {("batallas.json", "name")}
    # (file, key) whose values are siglas of electoral lists as the Ministerio del Interior writes them ("AND", "LB").
    SIGLAS = {("elecciones.json", "siglas")}
    # (file, key) whose values are surnames as INE writes them, in capitals and without accents (E72, E287): some are
    # Spanish words ("DE LA FUENTE", "MORAL") and some English ones.
    SURNAMES = {("apellidos.json", "top"), ("apellidos.json", "characteristic"), ("apellidos_espana.json", "rows"),
                ("lenses.json", "distinctive")}
    # (file, key) whose values are industrial complexes as PRTR-España registers them ("TARRAGONA POWER", "THE PINK PIG").
    COMPANIES = {("chimeneas.json", "name")}
    # (file, key) whose values are the State's silos as Wikidata labels them in Spanish («silo de Aliud»), the same in
    # both languages (DECISIONS E466), their Spanish Wikipedia titles (link targets) and the towns as FEGA prints them
    # in its tables (E467).
    SILOS = {("silos.json", "name"), ("silos.json", "wiki"), ("silos.json", "locality")}
    # (file, key) whose values are Wikidata's labels of dishes and ingredients, in English when no Spanish label exists
    # («Pork and beans»): the recipes and the dishes outside the book. The product names, written in spainciv's code
    # (DECISIONS E522), are checked with the rest of the file.
    RECETARIO = {("recetario.json", "recipes"), ("recetario.json", "outside")}
    # (file, key) whose values are the words of Ley 7/1985, art. 26.1, quoted in Spanish in both files: the paragraph
    # and each service's phrase (DECISIONS F282). The ranks' and services' names are checked with the rest.
    LAW = {("rangos.json", "law_text"), ("rangos.json", "legal")}
    # (file, key) whose values are first names as INE writes them, in capitals and without accents (E548): some are
    # Spanish words ("MARIA DEL CARMEN", "LUZ") and some English ones.
    FIRST_NAMES = {("nombres_bebes.json", "names"), ("nombres_decadas.json", "names")}
    # (file, key) whose values are the twinned places and their countries as Wikidata labels them in each language
    # ("Mar del Plata" in English, "East Grinstead" in Spanish), the villages that hold a pact in its town rows ("Pola de
    # Siero") and its column names (DECISIONS E680, E681).
    TWINNED = {("hermanados.json", "name"), ("hermanados.json", "rows"), ("hermanados.json", "columns")}
    SKIP = FILE_CODES | PEOPLE | SIGLAS | SURNAMES | COMPANIES | BATTLES | SILOS | RECETARIO | LAW | FIRST_NAMES | TWINNED  # (file, key) left out of the check
    ENGLISH = set("""the of and with from for by is are was not this that its which who people residents workers jobs
        county counties state states share median average farm wind plant plants power station airport airports
        students visitors island islands short tons pounds lb million billion year years unknown phase landmark
        landmarks wonder wonders university universities river lake coast coastal mountain mountains hills north south
        east west population income land forest desert urban edition none other boardings enplanements cargo nonhub
        museum gallery""".split())
    # Licence codes and the names of products and bodies, kept as they are written.
    PROPER_NAMES = [
        re.compile(r"\bCC BY(?:-[A-Z]{2})*"),  # Creative Commons licences
        "Obra derivada de Rutas de Caminos de Santiago 2020-2026 CC-BY 4.0 FEAACS",  # the CNIG's credit, word for word
        "CORINE Land Cover",  # the Copernicus product
        "National Centers for Environmental Information",  # the NOAA office that publishes ETOPO
        "Institute for the Study of the Ancient World",  # Pleiades' publisher (NYU)
        "power=plant",  # the OpenStreetMap tag
        # the wind atlas, the DTU department that makes it, and the article and journal its credit asks to cite
        "The Global Wind Atlas", "Global Wind Atlas", "DTU Wind and Energy Systems",
        "Bulletin of the American Meteorological Society",
        "North Kinesis Enerji",  # the Turkish company a wind farm in powerplantmatching is named after
        "Powered by MITRAMS",  # the credit the NAP's licence asks for, word for word
        re.compile(r"\bIS-\d+\b"),  # the CSN's instructions are numbered so (Instrucción IS-47)
        "Railways of Spain GIS",  # the title of the Universitat de Lleida's dataset, and of its article
        "Roman roads from Hispania",  # the title of Pau de Soto's dataset of the Itiner-e atlas
        "The Spanish railway network",
        # NASA's acknowledgement for FIRMS, word for word (it names the system and the programme), and those names
        FIRMS_ACKNOWLEDGEMENT, "Fire Information for Resource Management System",
        "Earth Science Data and Information System",
        NASA_ECLIPSES_ACKNOWLEDGEMENT,  # the eclipse predictions' credit, word for word (DECISIONS F168)
        "Alma Mater Museum",  # the museum of the Archdiocese of Zaragoza is called so
        # Museums that Wikidata names only in English (or in English before Catalan, Galician or Basque, the label
        # order of pipeline/sources/es/wikidata.py). A new label order needs a fresh fetch of the Wikidata queries.
        "Chinijo Museum", "Culleredo Ethnographic Museum", "Hash Marihuana & Hemp Museum", "Liedtke Museum",
        "Military Museum of Valencia", "Modern Art Museum of Barcelona", "Museum Cemento Rezola", "Museum Jorge Rando",
        "Museum Juan Évora", "Museum of Contemporary Tapestry", "The House of Magic. The Xevi Collection",
        "The Sherry Gallery", "Truffles Museum of Metauten",
        # an address quoted in a text (the CIA World Factbook's in playa.json's note); last, after the credits that hold one
        re.compile(r"https?://\S+"),
    ]

    @classmethod
    def english_words(cls, text: str) -> set[str]:
        for p in cls.PROPER_NAMES:
            text = p.sub("", text) if isinstance(p, re.Pattern) else text.replace(p, "")
        return {w.lower() for w in re.findall(r"[^\W\d_]+", text)} & cls.ENGLISH

    def leftovers(self, name):
        found = []

        def walk(x, path):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k not in self.CODES and (name, k) not in self.SKIP:
                        walk(v, f"{path}.{k}")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, f"{path}[{i}]")
            elif isinstance(x, str) and not x.startswith("http") and x not in self.CODE_VALUES:
                if words := self.english_words(x):
                    found.append(f"{name}{path}: {x[:100]!r} ({', '.join(sorted(words))})")

        walk(json.loads((self.DATA / name).read_text(encoding="utf-8")), "")
        return found

    def test_no_english_in_spanish_texts(self):
        found = [f for p in data_files() for f in self.leftovers(p.name)]
        self.assertEqual(found, [], "\n".join(found[:40]))

    def test_the_boe_titulos_vintage_is_spanish(self):
        # the noble titles source writes its vintage in English; the Almanac in Spanish must not show it
        rows = json.loads((self.DATA / "sources.json").read_text(encoding="utf-8"))
        row = next((r for r in rows if r.get("id") == "boe_titulos"), None)
        if row is None:
            self.skipTest("sources.json has no boe_titulos")
        self.assertIn("1 de septiembre de 1960", row["vintage"])
        self.assertTrue(row["vintage"].startswith("Sumarios diarios del BOE, "), row["vintage"])
        self.assertFalse(re.search(r"\b(daily|summaries|to|September|December)\b", row["vintage"]), row["vintage"])

    def test_the_heuristic_catches_the_old_leftovers(self):
        for text in ("AENA 2025 (final) boardings", "Las Majas Wind Farm (+1)", "SIIU, students 2024-2025",
                     "OAPN, Red de Parques Nacionales; visitors 2025", "Naval Museum of Cartagena"):
            self.assertTrue(self.english_words(text), text)
        for text in ("Andén 0", "Museu de la Farmàcia Catalana", "Estación de Metro Ópera", "Areas Gordas (Sanxenxo)",
                     "CORINE Land Cover 2018", "MAPA: CC BY 4.0", "miles de toneladas"):
            self.assertFalse(self.english_words(text), text)


DATA = ROOT / "sites" / "es" / "data"
LANGS = ("es", "en")


def data_files() -> list:
    """Spain's data files: <name>.json, without the overlays (<name>.<lang>.json)."""
    return sorted(p for p in DATA.glob("*.json") if "." not in p.stem)


CONSEJEROS_NAMES = re.compile(r"Santa Cruz de Iguña|Puerto de Vega|Caldas de Besaya|Los Corrales de Buelna|Cava de San Miguel|"
                              r"Mayor Fernández de Cámara|Manuel Agustín de Heredia")


class SpanishThousandsTest(unittest.TestCase):
    """A four-digit number in Spanish goes without a thousands point («1000», as the RAE asks and as core/lang.num and
    format.js write it): a hand-written «1.000» next to a generated «3139» shows the reader two styles in one sentence.
    Five digits and more keep the point («20.000»)."""

    GROUPED = re.compile(r"(?<![\d.])[1-9]\.\d{3}(?![\d])(?!\.\d)")
    # Files that may: Unciv's own Spanish groups four digits (unciv.json, pipeline/build/unciv.py); a quotation keeps
    # its source's figure (the law of rangos.json, Exolum's «más de 4.000 kilómetros» in tuberias.json).
    QUOTES = {"unciv.json", "rangos.json", "tuberias.json"}

    def strings(self, x):
        if isinstance(x, str):
            yield re.sub(r"https?://\S+", "", x)
        elif isinstance(x, dict):
            for v in x.values():
                yield from self.strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from self.strings(v)

    def test_data_texts(self):
        for path in data_files():
            if path.name in self.QUOTES:
                continue
            with self.subTest(file=path.name):
                found = [m.group() for s in self.strings(json.loads(path.read_text(encoding="utf-8")))
                         for m in self.GROUPED.finditer(s)]
                self.assertEqual(found[:5], [])

    def test_interface_texts(self):
        for path in sorted((ROOT / "web" / "js" / "i18n" / "es").glob("*.js")):
            with self.subTest(file=path.name):
                self.assertEqual(self.GROUPED.findall(path.read_text(encoding="utf-8")), [])


class EnglishDataTest(unittest.TestCase):
    """Spain's data files in English: each file with its English overlay (pipeline/core/lang.py), as the map shows them
    when English is picked. A plain string stays the same in both languages, so it must be a proper name, a code or a
    number; any generated text must have its English version, and that English must not carry Spanish.

    A small heuristic, the mirror of SpanishDataTest: words that are Spanish and spelled like no English word, in every
    string that is not an id or a code and not a proper name. Proper names keep their own language (DECISIONS): they
    are the keys in NAME_KEYS, whose strings are also taken out of the file's other texts before the check, with the
    names of the municipalities, provinces, rivers and cities of world.json."""

    CODES = SpanishDataTest.CODES
    # (file, path) of the strings that are names as their source writes them; a path is the keys from the file's root,
    # "[]" for any list item.
    NAME_KEYS = {
        ("personajes.json", ".people[].name"), ("personajes.json", ".people[].place"),
        ("world.json", ".counties[].name"), ("world.json", ".states[].name"), ("world.json", ".rivers[].name"),
        ("world.json", ".country.projection.insets[].name"),
        ("cities.json", "[].name"), ("states.json", "[].name"), ("states.json", "[].community.name"),
        ("camino.json", ".stages[].from"), ("camino.json", ".stages[].to"),  # towns as the FEAACS writes them
        *(("turistas.json", f".top.{tab}[][].{k}") for tab in ("all", "domestic", "foreign") for k in ("name", "province")),
        # the same towns on the August walk, and the towns of each stage's FEAACS table (spain_peregrino, E526)
        ("peregrino.json", ".stages[].from"), ("peregrino.json", ".stages[].to"), ("peregrino.json", ".stages[].towns[].name"),
        ("infrastructure.json", ".airports[].name"), ("infrastructure.json", ".ports[].name"),
        ("resources.json", ".items[].name"),
        ("wonders.json", ".wonders[].name"), ("wonders.json", ".wonders[].short"), ("wonders.json", ".wonders[].metrics.municipality"),
        ("lenses.json", ".lenses[].names[]"),  # museums, castles, dishes, fiestas, beaches, denominations: see NAMED_SUFFIX
        ("choques_animales.json", ".roads[]"),  # the roads as the DGT writes them (E72), «CAMI DE PE…» included
        ("torres_lugares.json", ".names[]"),  # the coastal towers and raids, Wikidata's labels, out of lenses.json (A297)
        # the nearest hospital or urgent care point, as the Ministerio de Sanidad's catalogues name it, and its town
        ("hospital_destinos.json", ".names[]"), ("urgencias_destinos.json", ".names[]"),
        ("centrales_renovables.json", ".names[]"),  # the renewable plants, as powerplantmatching and OSM name them
        # the Imserso spas, their localities, municipalities and lodgings as the BOE's annex and SIANE write them
        *(("balnearios.json", f".spas[].{k}") for k in ("name", "locality", "municipality")),
        ("balnearios.json", ".spas[].lodgings[]"),
        # the fiesta calendar, each text as its official source writes it (a date included: "15 de agosto")
        *(("fiestas.json", f".fiestas[].{k}") for k in ("name", "community", "place", "declaration", "when")),
        ("unciv.json", ".summary.starts[].city"), ("unciv.json", ".summary.map_name"),
        ("unciv.json", ".summary.not_placed_designations[]"),  # denomination names; their kind is checked as a suffix
        ("unciv.json", ".summary.nations[].name"), ("unciv.json", ".summary.nations[].cities[]"),  # communities, municipalities
        # the first and last corsair raids, Wikidata's English labels (Spanish where it has none), which keep the Spanish
        # names of their places («Monastery of San Ginés de la Jara raid»), like the lens's names
        ("unciv.json", ".summary.coast_raids.sacks.first[]"), ("unciv.json", ".summary.coast_raids.sacks.last[]"),
        # the laws of the Gaceta: the branch's name and each official title, as the BOE writes them (DECISIONS A359)
        ("unciv.json", ".summary.laws.branch"), ("unciv.json", ".summary.laws.laws[].title"),
        ("sources.json", "[].publisher"),  # bodies by their own names (Instituto Nacional de Estadística, ADEAC…)
        # a noble title's place as the BOE writes it, and the municipality whose name it shares, as INE writes it
        ("titulos.json", ".titles[].place"), ("titulos.json", ".titles[].municipality"),
        # military installations and their parts as OpenStreetMap names them
        ("military.json", ".installations[].name"), ("military.json", ".installations[].parts[]"),
        ("military.json", ".ranges[].name"),
        # reservoirs and basins as the Boletín Hidrológico writes them ("Breña, La", "Miño - Sil")
        ("embalses.json", ".reservoirs[].name"), ("embalses.json", ".reservoirs[].boletin_name"),
        ("embalses.json", ".basins[].name"),
        ("acuiferos.json", ".bodies[].name"),  # groundwater bodies as MITECO's plans name them ("Sierra de las Nieves")
        # scarcity units as MITECO's reports name them, and the agencies and demarcations ("Galicia-Costa") by their names
        *(("escasez.json", f".units[].names.{plan}") for plan in ("2018", "2026")), ("escasez.json", ".units[].parts[].name"),
        ("escasez.json", ".excluded[].name"), ("escasez.json", ".excluded[].agency"),
        ("clima.json", ".stations[].name"),  # AEMET's weather stations as AEMET (or the WMO header) names them
        ("lenses.json", ".lenses[].stations[].name"),  # the same stations on «Paraguas sí o no» (spain_paraguas)
        # «El médico que viene»'s readings: a basic health zone and a centre as the catalogue names them
        ("lenses.json", ".lenses[].stats.readings.paired"), ("lenses.json", ".lenses[].stats.readings.named"),
        ("novedades.json", ".items[].lines[].places[]"),  # the basins, airports, ports, places a news line names
        # MITECO's air quality stations and their municipalities as its station metadata writes them ("BARRIOS (LOS)")
        ("aire.json", ".stations[].name"), ("aire.json", ".stations[].municipality"),
        # stations and train lines as the timetables write them; the stop pairs check() lists by those names
        ("transit.json", ".stations[].name"), ("transit.json", ".stations[].best.to"),
        ("transit.json", ".stations[].best.legs[][]"), ("transit.json", ".matching.unmatched_pairs[][]"),
        *(("transit.json", f".cuts[].{k}") for k in ("route", "from", "to")),  # a line cut that day, by its ends
        # the same stations, train labels and stops on «¿Tren o coche?», and the borrowed departure points as rutas.json
        ("tren_coche.json", ".stations[]"), ("tren_coche.json", ".madrid_to[][]"), ("tren_coche.json", ".madrid_to[][][][]"),
        ("tren_coche.json", ".madrid_from[][]"), ("tren_coche.json", ".madrid_from[][][][]"),
        ("tren_coche.json", ".pairs.alight[]"), ("tren_coche.json", ".pairs.legs[][][]"),
        ("tren_coche.json", ".borrowed.places[]"),
        ("migration.json", ".units[].name"),  # municipalities as SIANE names them
        # lists and municipalities as the Ministerio del Interior's files write them ("UNION DE CENTRO DEMOCRATICO")
        ("elecciones.json", ".parties[].name"), ("elecciones.json", ".parties[].description"),
        *(("elecciones.json", f".elections[].lists[].{k}") for k in ("siglas", "name")),
        *(("elecciones.json", f".elections[].coverage.{k}[].name") for k in ("merged", "left_out", "no_result", "over_census")),
        ("elecciones.json", ".elections[].coverage.merged[].names[]"),
        ("avisos.json", ".zones[].name"),  # AEMET's warning zones as its CAP files name them ("Costa - Litoral cántabro")
        ("mudarte.json", ".criteria[].detail[]"),  # an area's station and fiestas, as transit.json and fiestas.json name them
        # industrial complexes and their municipalities as PRTR-España registers them ("TARRAGONA POWER")
        *(("chimeneas.json", f".{k}[].{f}") for k in ("facilities", "unplaced") for f in ("name", "municipality")),
        # bathing-water points as the Ministry of Health's report names them ("Playa de Levante-Islas Menores PM1"), and
        # their municipalities (SIANE's name, or the report's when the point is off the map)
        ("aguas.json", ".points.name[]"), ("aguas.json", ".places[]"), ("aguas.json", ".unplaced[].name"),
        ("aguas.json", ".unplaced[].municipality"),
        # the night noise maps' units and authors as SICA and each authority name them ("Ajuntament de Barcelona",
        # "Línea 1: San Ignazio-Plentzia"), the agglomerations and authorities without a map, and the municipalities
        *(("ruido.json", f".units[].{k}") for k in ("name", "author", "road")),
        ("ruido.json", ".missing.agglomerations[]"), ("ruido.json", ".missing.authorities[].name"),
        ("ruido.json", ".missing.big_municipalities[].name"),
        # pipelines and their operators as OpenStreetMap's mappers name them ("Gasoducto Villar de Arnedo-Haro")
        ("tuberias.json", ".lines[].name"), ("tuberias.json", ".lines[].operator"),
        # drove roads as the communities named them in MITECO's layer, the cañadas reales by their names in its data
        # dictionary, and the layer's credit line as MITECO writes it
        ("canadas.json", ".names[]"), ("canadas.json", ".itineraries[].name"), ("canadas.json", ".attribution"),
        # Roman roads by their end places as the Itiner-e atlas writes them (Latin where known), its references and its
        # credit line
        ("calzadas.json", ".segments[].name"), ("calzadas.json", ".segments[].bib"), ("calzadas.json", ".attribution"),
        # railway lines, sections and stations as the Universitat de Lleida's GIS writes them ("Jativa-Grao de Valencia")
        ("tren_historia.json", ".lines[]"), ("tren_historia.json", ".sections[][]"), ("tren_historia.json", ".stations[][]"),
        ("tren_historia.json", ".corrections[].name"),  # our label of a corrected section: place names ("Sanabria-A Gudiña")
        # battles and wars as Wikidata labels them, and the municipality a battle is in (SIANE's name)
        ("batallas.json", ".battles[].name"), ("batallas.json", ".conflicts[].name"), ("batallas.json", ".battles[].place"),
        # «¿Aguanta tu casa?»: an earthquake's place as the IGN's catalogue writes it («NE LORCA.MU»)
        ("sismo.json", ".quakes[].place"),
        # «Cazador y presa»: the hunting sheets' headers and the definition of a capture, the strategies' titles and the
        # lines the panel quotes, verbatim from MITECO's files (spain_cazador, miteco_caza.CITATIONS)
        *(("cazador_presa.json", k) for k in (".harvest.header", ".harvest.released_header", ".harvest.method.quote",
                                               ".pairs[].quote", ".pairs[].cite.title")),
        # the advisors' voices: a character's name and a quote's original text as they are written, and the proper
        # names a line says (a port authority, a training range, a university, as their source writes them); a quote's
        # work has its English (a title between “”, an established English title, or our label translated)
        *((f, k) for f in CONSEJEROS for k in (".characters[].name", ".characters[].quote.original", ".lines[].names[]",
                                                ".favor_lines[].names[]")),
    }
    # (file, path) → the parts of its strings that are names: an urban area's AUDES name before "urban area"; in a
    # resource's detail, the plant it names ("including … (") and the company and municipality of a mine.
    NAME_PARTS = {
        ("cities.json", "[].full"): [re.compile(r"^.+(?= urban area$)")],
        ("resources.json", ".items[].detail"): [re.compile(r"(?<=including ).+?(?= \()"), re.compile(r"^[^;]+; [^;]+;")],
        ("military.json", ".components[].name"): [re.compile(r"\([^()]+\)$")],  # the branch's official Spanish name
        # a noble title's dignity in English names its place as the BOE writes it ("Marquessate of Las Torres")
        **{("titulos.json", f".{k}[].name"): [re.compile(r"(?<= of ).+$")] for k in ("titles", "ambiguous", "suppressed")},
        ("unciv.json", ".summary.nations[].leader"): [re.compile(r"Junta de Comunidades")],  # Castilla-La Mancha's institution
        # the Itiner-e atlas's author, in the mod's Civilopedia and in the credit line of the Almanac
        **{k: [re.compile(r"Pau de Soto")] for k in (("unciv.json", ".summary.calzadas.texts.pedia"),
                                                    ("sources.json", "[].license"))},
        # the crime lenses' lines open with the municipality's name as the Padrón writes it ("Alfàs del Pi, l': 55.4"),
        # out of lenses.json since E614
        **{(f, ".names[]"): [re.compile(r"^.+?(?=: )")] for f in ("crimen_lugares.json", "crimen_tipo_lugares.json")},
        # the centenarians lens's lines open with the municipality's name as the Padrón writes it ("Rello: 1")
        ("centenarios_municipios.json", ".names[]"): [re.compile(r"^.+?(?=: \d)")],
        # the empty homes lines open with the municipality's name as the Padrón writes it (not a pooled group's line)
        ("casas.json", ".names[]"): [re.compile(r"^(?!Municipalities under ).+?(?= \(with |: \d)")],
        # the crops, irrigation and livestock lenses' lines open with the agricultural comarca's name as INE writes it
        **{(f, ".names[]"): [re.compile(r"^.+?(?= \(agricultural comarca)")]
           for f in ("cultivos_comarcas.json", "regadio_comarcas.json")},
        **{(f, ".names[]"): [re.compile(r"^.+?(?= agricultural comarca)")]
           for f in ("ganaderia_comarcas.json", "ganado_principal_comarcas.json")},
        # the groundwater lens's lines open with the body's name as MITECO writes it ("Mancha Occidental I")
        ("acuiferos.json", ".names[]"): [re.compile(r"^.+(?= \([^()]+\): quantitative )")],
        # the radon lens's municipality lines open with the name as the Padrón writes it ("Puig de Santa Maria, el")
        ("radon.json", ".names[]"): [re.compile(r"^.+?(?=: CTE zone )")],
        # the longevity zones' line from the author (DECISIONS A184) names the spa as it calls itself
        ("lenses.json", ".lenses[].author_note"): [re.compile(r"Balneario de Cofrentes")],
        # the advisors' voices: the villages, the street and the people a tagline, a fit, a work or a line names
        **{(f, k): [CONSEJEROS_NAMES] for f in CONSEJEROS
           for k in (".characters[].tagline", ".characters[].fit", ".characters[].quote.work", ".lines[].text",
                     ".favor_lines[].text")},
    }
    # Files whose own names are taken out before the kept terms: a line of the advisors' voices names a National Park
    # whole ("Parque Nacional de la Sierra de Guadarrama"), and the kept "Sierra de Guadarrama" would leave half of it.
    NAMES_FIRST = set(CONSEJEROS)
    # An id made from a name ("base-aerea-de-zaragoza-ea", military.json), never shown.
    SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$")
    # What a text quotes is cited as its source writes it (a deposit's name, INE's citation formula, a category title).
    QUOTED = re.compile(r"“[^”]*”|«[^»]*»|\"[^\"]*\"|(?<!\w)'[^']+'(?!\w)")
    # The lenses whose categories are proper names: the ancient peoples, in Latin or Greek as Pleiades writes them.
    # and the lists of the election lens, siglas as the Ministry writes them; and the surnames that lead a province
    NAME_CATEGORIES = {"peoples", "elecciones", "apellido_frecuente"}
    # The lenses whose categories' descriptions are proper names: the lists' full names, as the Ministry writes them.
    NAME_DESCRIPTIONS = {"elecciones"}
    # In a name the map writes a kind after (“Queso de la Serena (DOP · provincia)”), that kind is the map's own text.
    # The map's dot has spaces round it; a Catalan l·l inside a word ("GAVÀ (PARC DEL MIL·LENI)") is the name's own.
    NAMED_SUFFIX = re.compile(r"\(([^()]* · [^()]*)\)\s*$")
    SPANISH = set("""de del los las con por para que una unos unas sus según más también desde hasta entre cada como
        municipio municipios provincia provincias hexágono hexágonos habitantes población ocupados datos año años mapa
        renta alquiler paro proporción mediana superficie visitantes matriculados toneladas pasajeros mercancías
        aeropuerto aeropuertos puerto puertos área áreas urbana urbanas lente fuente centrales planta yacimiento
        comunidad zona zonas cuenta cuentan muestra muestras tierra suelo costa ríos sitios sitio lugar lugares nacional
        nacidos personas incluye incluidos ninguna ninguno otros otras catedral catedrales museo museos castillo castillos
        playa playas platos cooficial municipales pueblo pueblos sección división sectores cifra cifras parque eólico
        mina minas dop igp""".split())  # DOP and IGP are PDO and PGI in English
    # Bodies and terms that keep their Spanish name in English text, as their publishers write them.
    KEEP = [
        # each community's name for its declaration (Fiesta de Interés Turístico de Andalucía…), before the State's
        # shorter "Fiesta de Interés Turístico" below takes their first words
        re.compile("|".join(re.escape(x) for x in sorted({c["declaration"] for c in COMMUNITIES.values()}, key=len,
                                                           reverse=True))),
        re.compile(r"\b(Atlas Digital de las Áreas Urbanas|Atlas Nacional de España|Instituto Geográfico Nacional|Observatorio Astronómico Nacional|"
                   r"Instituto Nacional de Estadística|Puertos del Estado|Red de Parques Nacionales|Contabilidad Regional"
                   r"(?: de España)?|Censo Agrario|Estadística Minera de España|Panorama Minero|Ministerio [\w ,]+?(?=[),;.]|$)|"
                   r"Secretaría de Estado de Turismo|Fiestas? de Interés Turístico(?: Internacional(?: and Nacional)?| Nacional)?|"
                   r"Bienes? de Interés Cultural|Bandera Azul|Red (?:General|Nacional) de Vías Pecuarias|Ley(?: Foral)? [\d/]+|Llei [\d/]+|Orden [A-Z]+/[\d/]+|"
                   r"Sistema Integrado de Información Universitaria|Atlas de Distribución de Renta de los Hogares|"
                   r"Indicadores Demográficos Básicos|Movimiento Natural de la Población|Censo anual de población|"
                   r"Proyecciones de Población|Estadística continua de población|Apellidos y nombres más frecuentes|"
                   r"Estadística de nacimientos|Nacimientos según el nombre del nacido|Nombres más frecuentes por fecha de nacimiento|"
                   r"Encuesta de Condiciones de Vida|Estadística de las Enseñanzas no universitarias|"
                   r"Encuesta de Empleo del Tiempo|"
                   r"Revista de Historia Económica|"
                   r"Censos de Población y Viviendas|calidad_diferenciada_zonas|vino de pago|Vinos? de la Tierra|"
                   r"Estadística sobre actividades de I\+D|Relación con la actividad|Grandes Áreas Urbanas|"
                   r"Calidad diferenciada|Estadística de Matrimonios|Estadística de Migraciones y Cambios de Residencia|Balance de Criminalidad|Sistema Estadístico de Criminalidad|"
                   r"Portal Estadístico de Criminalidad|Policía (?:Nacional|Foral de Navarra)|Convenio de Cooperación para la Defensa|"
                   r"Sistema Estatal de Referencia del Precio del Alquiler de Vivienda|datos\.gob\.es|Sierra de Guadarrama|"
                   r"Banco de Datos de la Naturaleza|Inventario Español del Patrimonio Natural y de la Biodiversidad|"
                   r"Inventario Español de Especies Terrestres|"
                   r"Anuario de Estadística Forestal|Atlas de los Mamíferos Terrestres(?: de España)?|Estadística Anual de Caza|"
                   r"Estadística de los declarantes del IRPF por municipios|Deuda viva de las Entidades Locales|"
                   r"Periodo medio de pago a proveedores de las Entidades Locales|"
                   r"liquidaciones de los presupuestos de las entidades locales|Banco de España|"
                   r"Inventario de Entes del Sector Público Local|"
                   r"Dirección General del Catastro|ponencias? de valores|Contribución Territorial Rústica|"
                   r"Estadística de Precios de Suelo|"
                   r"Directorio Central de Empresas|"
                   r"Sistema de Información Urbana|Normas Subsidiarias|Delimitación de Suelo Urbano|Plan General|"
                   r"Red de Carreteras del Estado|Gobierno de Navarra|Plan Nacional de Aforos|"
                   r"Red Nacional de Silos y Graneros|"
                   # the gazette the laws were published in, and the BOE's citation, word for word (its licence)
                   r"Gaceta de Madrid|Basado en datos de la Agencia Estatal Boletín Oficial del Estado|"
                   r"(?:Criterios técnicos del )?Mapa de Tráfico|"
                   r"Catálogo Nacional de Hospitales|Catálogo de Centros de Atención Urgente Extrahospitalaria|"
                   # the catalogue of primary care and its attached zones as the Ministry names them, and its two
                   # kinds of centre only as glosses in brackets after their English ("health centre (centro de
                   # salud)"; atencion_primaria)
                   r"Catálogo de Centros de Atención Primaria|(?<=\()(?:centros? de salud|consultorios?)(?=\))|"
                   r"Localidad adscrita a la ZONA BÁSICA|"
                   r"Universitat de València|"  # a university's own name (empleo_publico.json, the sources)
                   r"Observatorio Vasco de la Vivienda|"  # the Basque housing observatory (casas vacías, E693)
                   # the two names the Ministry maps that the EU register no longer has (DECISIONS E64)
                   r"Aceite de la Comunitat Valenciana|Carne Morucha de Salamanca)\b",
                   re.I),
        # the FEAACS dataset the Camino tab derives from, its credit word for word, and the route and service's name
        re.compile(r"(?:Obra derivada de )?Rutas de Caminos de Santiago 2020-2026(?: CC-BY 4\.0 FEAACS)?|\bCamino de Santiago\b"),
        re.compile(r"\bMAPA\b"),  # the Ministry of Agriculture's acronym (and "mapa", the word, stays a Spanish word)
        re.compile(r"https?://\S+"),  # an address quoted in a text (AdapteCCa's documentation is doc/datos.pdf)
    ]

    @classmethod
    def setUpClass(cls):
        world = json.loads((DATA / "world.json").read_text(encoding="utf-8"))
        cities = json.loads((DATA / "cities.json").read_text(encoding="utf-8"))
        cls.places = {x["name"] for k in ("counties", "states", "rivers") for x in world.get(k, [])} | \
                     {c["name"] for c in cities} | {c.get("full", "") for c in cities}
        cls.places = {n for n in cls.places if isinstance(n, str) and n}

    @staticmethod
    def english(x):
        """The English view of a joined file: each Text's English, plain strings as they are."""
        if isinstance(x, Text):
            return x["en"]
        if isinstance(x, dict):
            return {k: EnglishDataTest.english(v) for k, v in x.items()}
        if isinstance(x, list):
            return [EnglishDataTest.english(v) for v in x]
        return x

    def words(self, text: str, names: list[str], first: list[str] = ()) -> set[str]:
        tokens = lambda s: {w.lower() for w in re.findall(r"[^\W\d_]+", s)}
        if not tokens(text) & self.SPANISH:
            return set()
        for n in first:  # names that hold a kept term ("Parque Nacional de la Sierra de Guadarrama") go whole
            if n in text:
                text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", " ", text)
        for p in [self.QUOTED, *self.KEEP]:
            text = p.sub(" ", text)
        for n in names:  # whole words only: the place Mos inside "Mosque" would leave a Spanish "que"
            if n in text:
                text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", " ", text)
        return tokens(text) & self.SPANISH

    def leftovers(self, name: str) -> list[str]:
        doc = self.english(read_web(DATA, name, LANGS))
        texts, names = [], set()

        def walk(x, path, lens=None):
            if isinstance(x, dict):
                lens = x.get("id", lens) if path.endswith("lenses[]") else lens
                for k, v in x.items():
                    if k not in self.CODES and (name, k) not in SpanishDataTest.SKIP:
                        walk(v, f"{path}.{k}", lens)
            elif isinstance(x, list):
                for v in x:
                    walk(v, f"{path}[]", lens)
            elif isinstance(x, str) and not x.startswith("http") and x not in SpanishDataTest.CODE_VALUES \
                    and not self.SLUG.match(x):
                proper = (name, path) in self.NAME_KEYS or (path.endswith("categories[].name") and lens in self.NAME_CATEGORIES) \
                    or (path.endswith("categories[].description") and lens in self.NAME_DESCRIPTIONS)
                if proper:
                    names.add(x)
                    suffix = self.NAMED_SUFFIX.search(x)
                    if suffix:
                        texts.append((path, suffix.group(1)))
                else:
                    for part in self.NAME_PARTS.get((name, path), []):
                        x = part.sub(" ", x)
                    texts.append((path, x))

        walk(doc, "")
        ordered = sorted(names | self.places, key=len, reverse=True)
        first = sorted(names, key=len, reverse=True) if name in self.NAMES_FIRST else []
        return [f"{name}{path}: {x[:100]!r} ({', '.join(sorted(w))})" for path, x in texts
                if (w := self.words(x, ordered, first))]

    def test_no_spanish_in_english_texts(self):
        found = [f for p in data_files() for f in self.leftovers(p.name)]
        self.assertEqual(found, [], "\n".join(found[:60]) + f"\n… {len(found)} in all")

    def test_the_heuristic_catches_spanish(self):
        for text in ("Proporción de los matrimonios", "4 centrales, entre ellas Planta solar Perseo", "(IGP · provincia)",
                     "Área urbana de Murcia"):
            self.assertTrue(self.words(text, []), text)
        for text in ("Murcia urban area", "(PGI · province)", "INE Padrón, 1 January 2025", "Las Majas wind farm",
                     "Source: Atlas Digital de las Áreas Urbanas (Ministry of Housing)"):
            self.assertFalse(self.words(text, ["Las Majas"]), text)
        # a place name inside a word is not cut out of it: Mos (Pontevedra) in "Mosque" leaves no "que"
        self.assertFalse(self.words("Santiago de Compostela and the Mosque-Cathedral of Cordoba",
                                    ["Santiago de Compostela", "Mos"]))

    def test_every_file_has_an_english_overlay_of_texts(self):
        def check(base, over, path):
            if isinstance(over, str):
                self.assertIsInstance(base, str, f"{path}: the overlay replaces a {type(base).__name__}")
                return
            self.assertIsInstance(over, dict, f"{path}: an overlay holds strings in objects, not {type(over).__name__}")
            for k, v in over.items():
                if isinstance(base, list):
                    self.assertTrue(k.isdigit() and int(k) < len(base), f"{path}/{k}: no such item")
                    check(base[int(k)], v, f"{path}/{k}")
                else:
                    self.assertIn(k, base, f"{path}/{k}: no such key")
                    check(base[k], v, f"{path}/{k}")

        for p in data_files():
            overlay = DATA / f"{p.stem}.en.json"
            self.assertTrue(overlay.exists(), overlay.name)
            check(json.loads(p.read_text(encoding="utf-8")), json.loads(overlay.read_text(encoding="utf-8")), p.name)
        stray = sorted(o.name for o in DATA.glob("*.*.json") if not (DATA / f"{o.name.split('.')[0]}.json").exists())
        self.assertEqual(stray, [])


if __name__ == "__main__":
    unittest.main()
