"""pipeline/site.py and the package: the US page is published as written; Spain gets its own head, credits and files."""

import http.server
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import pipeline.__main__ as cli
from pipeline import agents, assets, countries, emblem, package, play, site
from pipeline.core.paths import ROOT, WEB

TEMPLATE = (WEB / "index.html").read_text(encoding="utf-8")
COUNTRY_JS = WEB / "js" / "app" / "country.js"
HELP_JS = WEB / "js" / "app" / "help.js"
NODE = shutil.which("node")


class Head(HTMLParser):
    """The <head> facts a crawler reads, plus the map credits and the page settings."""

    def __init__(self, html):
        super().__init__()
        self.meta, self.links, self.lang, self.title, self.credits, self.config = {}, {}, None, "", "", None
        self.alternates = {}  # hreflang -> href
        self._in = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "meta" and "content" in a:
            self.meta[a.get("property") or a.get("name")] = a["content"]
        elif tag == "link" and a.get("rel") == "alternate" and "hreflang" in a:
            self.alternates[a["hreflang"]] = a["href"]
        elif tag == "link":
            self.links[a["rel"]] = a["href"]
        elif tag == "title" or (tag == "p" and a.get("id") == "map-credits") or (tag == "script" and a.get("id") == "country-page"):
            self._in = a.get("id") or tag

    def handle_endtag(self, tag):
        if tag in ("title", "p", "script"):
            self._in = None

    def handle_data(self, data):
        if self._in == "title":
            self.title += data
        elif self._in == "map-credits":
            self.credits += data
        elif self._in == "country-page":
            self.config = json.loads(data)


class RenderTest(unittest.TestCase):
    def test_us_page_is_the_template(self):
        self.assertIsNone(countries.COUNTRIES["us"].page)
        self.assertEqual(site.render_index(TEMPLATE, countries.COUNTRIES["us"]), TEMPLATE)
        with countries.using("us"):
            self.assertEqual(site.index_bytes(), (WEB / "index.html").read_bytes())

    def test_spain_head(self):
        """The head is in Spanish, the language of the data: link previews never see the language a visitor picks."""
        es = countries.COUNTRIES["es"]
        page = es.page.in_lang("es")
        self.assertEqual(es.site_url, "spainciv.djinnfoundry.com")
        h = Head(site.render_index(TEMPLATE, es))
        url = "https://spainciv.djinnfoundry.com/"
        self.assertEqual(h.lang, "es")
        self.assertEqual(h.title, page.title)
        self.assertEqual(h.links["canonical"], url)
        self.assertEqual(h.meta["description"], page.description)
        self.assertEqual(h.meta["og:site_name"], "spainciv")
        self.assertEqual(h.meta["og:url"], url)
        for k in ("og:image", "twitter:image"):
            self.assertEqual(h.meta[k], url + "og-image.png")
        for k in ("og:title", "twitter:title"):
            self.assertEqual(h.meta[k], page.card_title)
        for k in ("og:description", "twitter:description"):
            self.assertEqual(h.meta[k], page.description)
        for k in ("og:image:alt", "twitter:image:alt"):
            self.assertEqual(h.meta[k], page.image_alt)
        # The image size and card type are the template's, still right for the 1200x630 card.
        self.assertEqual((h.meta["og:image:width"], h.meta["og:image:height"], h.meta["twitter:card"]), ("1200", "630", "summary_large_image"))
        self.assertNotIn("karpathy.ai", " ".join([*h.meta.values(), *h.links.values()]))
        # A search result cuts a description at about 155 characters: both languages fit.
        for lang in es.langs:
            self.assertLessEqual(len(es.page.in_lang(lang).description), 155, lang)

    def test_spain_page_has_a_heading_and_a_main_landmark(self):
        # The page had no h1 and no main: a screen reader found only a canvas. Both are there, not drawn.
        es = countries.COUNTRIES["es"]
        html = site.render_index(TEMPLATE, es)
        self.assertIn(f'<h1 id="page-title" class="sr-only">{es.page.in_lang("es").title}</h1>', html)
        self.assertRegex(html, r'<main class="map-main"><canvas id="map"[^>]*></canvas></main>')
        self.assertLess(html.index("</main>"), html.index('id="map-credits"'))  # `.map-credits ~ #lens-area` still holds
        self.assertNotIn("<h1", TEMPLATE)  # the US page stays as written

    def test_spain_credits_and_settings(self):
        es = countries.COUNTRIES["es"]
        page, en = es.page.in_lang("es"), es.page.in_lang("en")
        html = site.render_index(TEMPLATE, es)
        h = Head(html)
        self.assertIn("Límites: Atlas Nacional de España (ANE), CC BY 4.0, ign.es", h.credits)
        self.assertIn(page.data_credit, h.credits)
        self.assertNotIn("EuroGeographics", html)  # GISCO boundaries were replaced by the IGN's SIANE
        self.assertIn("Basado en usaciv, de Andrej Karpathy (MIT)", h.credits)
        self.assertIn('<a href="https://karpathy.ai/usaciv/"', html)

        def groups(p):  # the fog of war's groups of regions (Page.explore) in that page's language
            return {"groups": [{"name": name, "regions": list(regions)} for name, regions in p.explore]}

        # The NAP's licence: "Powered by MITRAMS", linked to the ministry, in both languages.
        mitrams = '<a href="https://www.transportes.gob.es/" target="_blank" rel="noopener">Powered by MITRAMS</a>'
        self.assertIn(mitrams, html)
        self.assertIn(mitrams, site.credits_inner(es, "en"))
        english = {"title": en.title, "data_credit": en.data_credit, "notices": list(en.notices), "author": en.author, "explore": groups(en), "play": "play.html", "agents": "agents.html",
                   "lens_page": "lens", "description": en.description, "credits": site.credits_inner(es, "en")}
        self.assertEqual(h.config, {"lang": "es", "site_url": es.site_url, "title": page.title, "data_credit": page.data_credit, "notices": list(page.notices),
                                    "author": page.author,
                                    "explore": groups(page), "play": "jugar.html", "agents": "agentes.html", "langs": {"es": "es-ES", "en": "en-IE"}, "texts": {"en": english},
                                    "data": sorted(p.stem for p in es.web_data_dir.glob("*.json") if "." not in p.stem),
                                    "game": True, "game_page": "juego", "sunset": True, "compare": True,
                                    "welcome": True, "phone_labels": True, "credits_fold": True, "share_source": True,
                                    "lens_filter": True, "emblem": "emblem.svg", "lens_page": "lente"})
        self.assertIn("habitantes", h.config["data"])  # the comparative legend's residents, loaded lazily
        self.assertIn("lenses", h.config["data"])
        self.assertNotIn("lenses.en", h.config["data"])
        self.assertIn("trade", h.config["data"])  # Spain's trade routes (EPTMC), so the Map menu offers them
        self.assertTrue({"embalses", "embalses_semanas"} <= set(h.config["data"]))  # the reservoirs lens, loaded lazily
        self.assertIn("Based on <a href=", english["credits"])
        self.assertIn("Boundaries: Atlas Nacional de España (ANE)", english["credits"])
        # The credits come before the lens dock: the CSS lifts the dock with `.map-credits ~ #lens-area`.
        self.assertLess(html.index('id="map-credits"'), html.index('id="lens-area"'))

    def test_spain_preloads_the_data_of_the_first_paint(self):
        """One preload per FIRST_DATA file, in cors mode like fetch() (crossorigin), before the stylesheet; no language
        overlay (DECISIONS A305)."""
        es = countries.COUNTRIES["es"]
        html = site.render_index(TEMPLATE, es)
        have = {p.stem for p in es.web_data_dir.glob("*.json")}
        self.assertTrue(set(site.FIRST_DATA) <= have)
        self.assertEqual(re.findall(r'<link rel="preload"[^>]*>', html),
                         [f'<link rel="preload" href="data/{name}.json" as="fetch" crossorigin>' for name in site.FIRST_DATA])
        self.assertLess(html.rindex('rel="preload"'), html.index('<link rel="stylesheet"'))
        self.assertLess(html.index('id="country-page"'), html.index('rel="preload"'))

    def test_first_data_is_what_main_loads_before_the_first_paint(self):
        main = (WEB / "js" / "main.js").read_text(encoding="utf-8")
        first = re.search(r"const loads = Promise\.all\(\[(.*?)\]\);", main, re.S).group(1)
        self.assertEqual(tuple(re.findall(r'loadJSON\("([a-z_]+)"', first)), site.FIRST_DATA)

    def test_spain_says_who_makes_the_map(self):
        """One sentence in the help dialog's credits, in both languages (DECISIONS A184); not on the map's credit line."""
        es = countries.COUNTRIES["es"]
        self.assertEqual(es.page.in_lang("es").author,
                         "Quien hace este mapa es de la familia que lleva el Balneario de Cofrentes.")
        self.assertEqual(es.page.in_lang("en").author,
                         "The author of this map is from the family that runs the Balneario de Cofrentes.")
        self.assertNotIn("Cofrentes", site.credits_inner(es, "es") + site.credits_inner(es, "en"))
        self.assertNotIn("author", site.page_config(countries.COUNTRIES["us"]) if countries.COUNTRIES["us"].page else {})

    def test_spain_credits_fold_their_sources_and_keep_the_notices(self):
        # On phones (web/js/ext/credits) the data sources and usaciv's credit fold behind a button; the licence notices
        # (ANE's CC BY 4.0 attribution, MITRAMS's linked "Powered by") stay outside every .mc-more (DECISIONS E330, F135).
        es = countries.COUNTRIES["es"]
        for lang, ane in (("es", "Límites: Atlas Nacional de España (ANE)"), ("en", "Boundaries: Atlas Nacional de España (ANE)")):
            page = es.page.in_lang(lang)
            html = site.credits_inner(es, lang)
            folded = re.findall(r'<span class="mc-more">(.*?)</span>', html)
            self.assertEqual(len(folded), 2, lang)
            self.assertIn(page.data_credit, re.sub(r"<[^>]+>", "", folded[0]))
            self.assertIn("usaciv</a>", folded[1])
            shown = re.sub(r'<span class="mc-more">.*?</span>', "", html)
            self.assertIn(ane, shown)
            self.assertIn('<a href="https://www.transportes.gob.es/" target="_blank" rel="noopener">Powered by MITRAMS</a>', shown)
            self.assertNotIn(page.data_credit, shown)
            # The ODbL credit sits in the fold, which starts open and folds on the first use of the map (F137); its name
            # links to OpenStreetMap's copyright page.
            self.assertIn('<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
                          folded[0])

    def test_values_are_escaped(self):
        page = countries.Page(title="A <b> & \"c\"", card_title="t", description='d "q"', image_alt="a", data_credit="</script>x", notices=("n<",))
        with countries.using("es", page=page) as c:
            html = site.render_index(TEMPLATE, c)
        self.assertIn("<title>A &lt;b&gt; &amp; &quot;c&quot;</title>", html)
        self.assertIn('content="d &quot;q&quot;"', html)
        self.assertIn("n&lt;", html)
        self.assertEqual(html.count("</script>"), TEMPLATE.count("</script>") + 2)  # the page settings and the JSON-LD
        self.assertEqual(Head(html).config["data_credit"], "</script>x")
        self.assertNotIn("game", Head(html).config)  # the daily game, the sun lens and the fog of war are the page's choice
        self.assertNotIn("sunset", Head(html).config)
        self.assertNotIn("compare", Head(html).config)
        for flag in ("welcome", "phone_labels", "credits_fold", "share_source", "lens_filter"):
            self.assertNotIn(flag, Head(html).config)
        self.assertNotIn("explore", Head(html).config)

    def test_a_changed_template_fails_loudly(self):
        with self.assertRaises(ValueError):
            site.render_index(TEMPLATE.replace('<meta property="og:url"', '<meta property="og:URL"'), countries.COUNTRIES["es"])


class GeneratedFilesTest(unittest.TestCase):
    def test_us_only_renders_its_index(self):
        files = site.generated_files(countries.COUNTRIES["us"])
        self.assertEqual(set(files), {"index.html"})
        self.assertEqual(files["index.html"](), (WEB / "index.html").read_bytes())

    def test_spain_draws_its_card_and_ships_its_unciv_map(self):
        es = countries.COUNTRIES["es"]
        files = site.generated_files(es)
        self.assertEqual(set(files), {"index.html", "og-image.png", "_headers", "robots.txt", "sitemap.xml", "juego.html"}
                         | set(play.files(es)) | set(agents.files(es)) | set(emblem.files(es.web_data_dir))
                         | set(site.lens_pages(es)))
        self.assertEqual(set(agents.files(es)), set(agents.PAGES.values()))
        self.assertEqual(files["_headers"]().decode(), "/a/*\n  Cache-Control: public, max-age=31536000, immutable\n")
        self.assertTrue(set(play.PAGES.values()) <= set(files))
        self.assertEqual(files["index.html"](), site.index_bytes(es))
        with mock.patch.object(site, "card_png", return_value=b"card") as card:
            self.assertEqual(files["og-image.png"](), b"card")
        card.assert_called_once_with(es)

    def test_spains_game_page_names_the_game_and_opens_it(self):
        """Shared game links go to /juego (Pages serves juego.html): its preview says it is the daily game, then the
        page goes on to the map with the link's hash."""
        es = countries.COUNTRIES["es"]
        page = es.page.in_lang("es")
        title, description = page.game_card
        html = site.generated_files(es)["juego.html"]().decode()
        h = Head(html)
        url = "https://spainciv.djinnfoundry.com/"
        self.assertEqual((h.lang, h.title, h.links["canonical"]), ("es", title, url + "juego"))
        for k in ("og:title", "twitter:title"):
            self.assertEqual(h.meta[k], title)
        for k in ("description", "og:description", "twitter:description"):
            self.assertEqual(h.meta[k], description)
        self.assertEqual((h.meta["og:url"], h.meta["og:image"], h.meta["twitter:image"]), (url + "juego", url + "og-image.png", url + "og-image.png"))
        self.assertEqual((h.meta["og:image:alt"], h.meta["twitter:card"]), (page.image_alt, "summary_large_image"))
        self.assertNotEqual(title, page.card_title)
        self.assertIn('<meta http-equiv="refresh" content="0; url=./#juego">', html)
        self.assertIn('location.replace("./" + (location.hash || "#juego"));', html)

    def test_spains_lens_pages_name_the_lens_and_open_it(self):
        """A shared link with a lens goes to /lente/<id> (DECISIONS A462): the preview gives the lens's name and the
        start of its description, in Spanish like the map's, and the page goes on to the map with the link's hash."""
        es = countries.COUNTRIES["es"]
        lenses = json.loads((es.web_data_dir / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        pages = site.lens_pages(es)
        self.assertEqual(set(pages), {f"{folder}/{lens['id']}.html" for lens in lenses for folder in ("lente", "lens")})
        density = next(lens for lens in lenses if lens["id"] == "density")
        html = pages["lente/density.html"]().decode()
        h = Head(html)
        url = "https://spainciv.djinnfoundry.com/"
        title = "Densidad de población — spainciv"
        self.assertEqual((h.lang, h.title, h.links["canonical"]), ("es", title, url + "lente/density"))
        for k in ("og:title", "twitter:title"):
            self.assertEqual(h.meta[k], title)
        for k in ("description", "og:description", "twitter:description"):
            self.assertEqual(h.meta[k], site.summary(density["description"]))
        self.assertTrue(density["description"].startswith(h.meta["description"]))
        self.assertEqual((h.meta["og:url"], h.meta["og:image"]), (url + "lente/density", url + "og-image.png"))
        self.assertIn('<meta http-equiv="refresh" content="0; url=../#lens=density">', html)
        self.assertIn('location.replace("../" + (location.hash || "#lens=density"));', html)
        self.assertIn('<link rel="icon" type="image/svg+xml" href="../emblem.svg">', html)
        for path, make in pages.items():  # every preview carries whole sentences or clauses of its lens, within the limit
            with self.subTest(path):
                d = Head(make().decode()).meta["description"]
                self.assertLessEqual(len(d), site.SUMMARY_CHARS, d)
                self.assertTrue(d.endswith((".", ")", "»", "…")), d)

    def test_spains_lens_pages_in_english_name_the_lens_in_english(self):
        """A462, A463: a link shared from the map in English goes to /lens/<id>, whose preview is in English (the
        lenses.en.json overlay) and which opens the map on the lens in English when the link has no hash."""
        es = countries.COUNTRIES["es"]
        english = json.loads((es.web_data_dir / "lenses.en.json").read_text(encoding="utf-8"))["lenses"]
        lenses = json.loads((es.web_data_dir / "lenses.json").read_text(encoding="utf-8"))["lenses"]
        k = next(k for k, lens in enumerate(lenses) if lens["id"] == "density")
        html = site.lens_pages(es)["lens/density.html"]().decode()
        h = Head(html)
        url = "https://spainciv.djinnfoundry.com/"
        self.assertEqual((h.lang, h.title, h.links["canonical"], h.meta["og:url"]),
                         ("en", "Population density — spainciv", url + "lens/density", url + "lens/density"))
        self.assertEqual(h.meta["og:description"], site.summary(english[str(k)]["description"]))
        self.assertEqual(h.meta["og:image:alt"], es.page.in_lang("en").image_alt)
        self.assertIn('location.replace("../" + (location.hash || "#lens=density&lang=en"));', html)

    def test_a_summary_keeps_whole_sentences(self):
        text = "Primera frase. Segunda, con «comillas». (Tercera entre paréntesis.) Cuarta, " + "x" * 300 + "."
        self.assertEqual(site.summary(text), "Primera frase. Segunda, con «comillas». (Tercera entre paréntesis.)")
        long = "Una frase larga, con una coma (y un paréntesis, que no cuenta), y luego " + "palabras " * 30 + "."
        self.assertEqual(site.summary(long), "Una frase larga, con una coma (y un paréntesis, que no cuenta)…")
        self.assertEqual(site.summary("Larga " * 50), "Larga " * 32 + "Larga…")  # no clause: the last word that fits
        self.assertEqual(site.summary("Lista: " + "uno, " * 60 + "fin."), "Lista: " + "uno, " * 37 + "uno…")
        self.assertEqual(site.summary("El art. 17 de la ley. Otra frase.", limit=25), "El art. 17 de la ley.")
        self.assertEqual(site.summary("Uno.\n  Dos.", limit=4), "Uno.")

    def test_spain_shows_its_emblem_and_the_us_keeps_the_star(self):
        es = countries.COUNTRIES["es"]
        html = site.render_index(TEMPLATE, es)
        self.assertIn(emblem.icon_links(), html)
        self.assertNotIn("data:image/svg+xml", html)  # usaciv's star favicon
        self.assertIn('<img class="brand-emblem brand-img" src="emblem.svg" alt="" aria-hidden="true">', html)
        self.assertNotIn("★", html)
        self.assertIn('<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,', TEMPLATE)
        self.assertIn('<span class="brand-emblem" aria-hidden="true">★</span>', TEMPLATE)
        self.assertIn(emblem.icon_links(), site.game_html(es))
        for module in (play, agents):
            for path, make in module.files(es).items():
                if path.endswith(".html"):
                    with self.subTest(path):
                        self.assertIn(emblem.icon_links(), make().decode())

    def test_spain_tells_crawlers_its_pages(self):
        # No robots.txt, no sitemap and no structured data: crawlers had only the links between the pages.
        es = countries.COUNTRIES["es"]
        files = site.generated_files(es)
        url = "https://spainciv.djinnfoundry.com/"
        self.assertEqual(files["robots.txt"]().decode(), f"User-agent: *\nAllow: /\nSitemap: {url}sitemap.xml\n")
        sitemap = ET.fromstring(files["sitemap.xml"]())
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
        locs = [u.find("s:loc", ns).text for u in sitemap.findall("s:url", ns)]
        self.assertEqual(locs, [url, url + "jugar.html", url + "play.html", url + "agentes.html", url + "agents.html"])
        alts = [{a.get("hreflang"): a.get("href") for a in u.findall("x:link", ns)} for u in sitemap.findall("s:url", ns)]
        self.assertEqual(alts[1], {"es": url + "jugar.html", "en": url + "play.html"})
        self.assertEqual(alts[4], {"es": url + "agentes.html", "en": url + "agents.html"})
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', site.render_index(TEMPLATE, es)).group(1)
        self.assertEqual(json.loads(ld) | {"description": None}, {
            "@context": "https://schema.org", "@type": "WebSite", "name": "spainciv", "url": url, "description": None,
            "inLanguage": ["es", "en"], "isBasedOn": {"@type": "WebSite", "name": "usaciv", "url": site.USACIV_URL}})

    def test_the_unciv_and_agents_pages_preview_like_the_map(self):
        # A shared «Jugar en Unciv» or «Agentes» link previewed with no image or card.
        es = countries.COUNTRIES["es"]
        url = "https://spainciv.djinnfoundry.com/"
        for module in (play, agents):
            files = module.files(es)
            if not files:
                continue  # Spain's Unciv map is not built
            for lang, path in module.PAGES.items():
                with self.subTest(path):
                    h = Head(files[path]().decode())
                    self.assertEqual(h.meta["og:image"], url + "og-image.png")
                    self.assertEqual(h.meta["twitter:card"], "summary_large_image")
                    self.assertEqual(h.meta["og:title"], h.title)
                    self.assertEqual(h.meta["og:description"], h.meta["description"])
                    self.assertEqual(h.meta["og:url"], url + path)
                    self.assertEqual(h.meta["og:image:alt"], es.page.in_lang(lang).image_alt)
                    self.assertEqual(h.alternates, {o: url + module.PAGES[o] for o in module.PAGES})

    def test_no_card_is_committed(self):
        # The card is drawn from the data when the site is served or packaged; a stale copy must not shadow it.
        self.assertEqual(sorted(p.name for p in (ROOT / "sites" / "es").iterdir() if p.name != ".DS_Store"), ["data"])


class ServeTest(unittest.TestCase):
    """`pipeline serve` answers the generated files as `package` writes them, and web/'s files as they are."""

    def get(self, country_id, path):
        with countries.using(country_id), mock.patch.object(site, "card_png", return_value=b"\x89PNG card"), \
                mock.patch.object(cli._SiteHandler, "log_message"):
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), cli.site_handler())
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{path}") as r:
                    return r.headers["Content-Type"], r.read()
            finally:
                srv.shutdown()
                srv.server_close()

    def test_spain(self):
        es = countries.COUNTRIES["es"]
        self.assertEqual(self.get("es", "/og-image.png"), ("image/png", b"\x89PNG card"))
        self.assertEqual(self.get("es", "/"), ("text/html; charset=utf-8", site.index_bytes(es)))
        self.assertEqual(self.get("es", "/index.html?x=1")[1], site.index_bytes(es))
        self.assertEqual(self.get("es", "/data/world.json")[1], (es.web_data_dir / "world.json").read_bytes())

    def test_us(self):
        self.assertEqual(self.get("us", "/og-image.png")[1], (WEB / "og-image.png").read_bytes())
        self.assertEqual(self.get("us", "/")[1], (WEB / "index.html").read_bytes())

    def test_restarts_when_the_pipeline_code_changes(self):
        """A server started before an edit to site.py or a country's page would keep serving the old index.html
        (an English credit line under a Spanish interface): serve runs the server in a child it restarts."""
        children = [mock.Mock(**{"poll.return_value": None}), mock.Mock(returncode=0, **{"poll.side_effect": [None, 0, 0]})]
        stamps = iter([1.0, 1.0, 2.0, 2.0, 2.0, 2.0])
        with mock.patch.dict(cli.os.environ, {cli.SERVE_CHILD: ""}), \
                mock.patch.object(cli.subprocess, "Popen", side_effect=children) as popen, \
                mock.patch.object(cli, "code_stamp", lambda: next(stamps)), mock.patch.object(cli.time, "sleep"), \
                mock.patch("builtins.print"), self.assertRaises(SystemExit) as done:
            cli.cmd_serve(8772, ["serve", "--country", "es", "--port", "8772"])
        self.assertEqual(done.exception.code, 0)
        self.assertEqual(popen.call_count, 2)
        children[0].terminate.assert_called_once_with()
        args, kw = popen.call_args
        self.assertEqual(args[0][1:], ["-m", "pipeline", "serve", "--country", "es", "--port", "8772"])
        self.assertEqual(kw["env"][cli.SERVE_CHILD], "1")

    def test_code_stamp_follows_the_newest_module(self):
        self.assertEqual(cli.code_stamp(), max(p.stat().st_mtime for p in (ROOT / "pipeline").rglob("*.py")))


def stored_zip(entries: dict[str, bytes]) -> bytes:
    """archive.zip_bytes without compression: the package tests check what goes in the zips, not how small they get."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(entries):
            z.writestr(name, entries[name])
    return buf.getvalue()


class PackageTest(unittest.TestCase):
    """cmd_package into a temporary dist/ (the source zip and site zip are written there too)."""

    def build(self, country_id):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        with countries.using(country_id), mock.patch.object(package, "DIST", tmp), mock.patch.object(package, "ROOT", tmp), \
                mock.patch.object(package, "_files", self._files_from_repo), mock.patch.object(package, "zip_bytes", stored_zip), \
                mock.patch("builtins.print"):
            for name in ("LICENSE", "NOTICE"):
                shutil.copy2(ROOT / name, tmp / name)
            package.cmd_package()
        return tmp / countries.COUNTRIES[country_id].product

    @staticmethod
    def _files_from_repo(base, items, _orig=package._files):
        # The source zip reads from the temporary ROOT, which only holds LICENSE and NOTICE: keep it small.
        if items == package.SOURCE_ITEMS:
            return _orig(base, ["LICENSE", "NOTICE"])
        return _orig(base, items)

    def test_the_source_zip_leaves_out_built_data(self):
        # sites/<country>/data is build output the site serves under data/; with it the zip passed 25 MiB (A105)
        self.assertNotIn("sites", package.SOURCE_ITEMS)

    def test_a_file_over_the_pages_limit_stops_the_package(self):
        with mock.patch.object(package, "FILE_LIMIT", 10), self.assertRaises(SystemExit) as stop:
            self.build("us")
        self.assertIn("index.html", str(stop.exception))

    def test_us_site_is_web_as_it_is(self):
        """The US keeps web/'s files under their names, with no hashed copies and no `_headers`."""
        out = self.build("us")
        self.assertEqual((out / "index.html").read_bytes(), (WEB / "index.html").read_bytes())
        self.assertEqual((out / "og-image.png").read_bytes(), (WEB / "og-image.png").read_bytes())
        self.assertFalse((out / "a").exists())
        self.assertFalse((out / "_headers").exists())
        self.assertEqual((out / "js" / "main.js").read_bytes(), (WEB / "js" / "main.js").read_bytes())


class SpainPackageTest(unittest.TestCase):
    """Spain's package, built once: its own files, and every asset under a content-hashed name that each reference
    reaches (DECISIONS A437, A438)."""

    @classmethod
    def setUpClass(cls):
        cls.es = countries.COUNTRIES["es"]
        # The mod zip has its own tests (test_unciv); building it here took most of this test's time.
        with mock.patch.object(site, "card_png", return_value=b"\x89PNG card") as card, \
                mock.patch.object(play, "mod_zip", return_value=b"PK mod"):
            test = PackageTest()
            test.addCleanup = lambda f, *a: cls.addClassCleanup(f, *a)
            cls.out = test.build("es")
        card.assert_called_once_with(cls.es)
        cls.index = (cls.out / "index.html").read_text(encoding="utf-8")
        cls.config = Head(cls.index).config

    def test_spain_site(self):
        self.assertEqual((self.out / "og-image.png").read_bytes(), b"\x89PNG card")
        self.assertEqual((self.out / "data" / "world.json").read_bytes(), (self.es.web_data_dir / "world.json").read_bytes())
        # US data never leaks into Spain's site: its military.json is Spain's own
        self.assertEqual((self.out / "data" / "military.json").read_bytes(), (self.es.web_data_dir / "military.json").read_bytes())
        self.assertNotEqual((self.out / "data" / "military.json").read_bytes(), (WEB / "data" / "military.json").read_bytes())
        for path in [*play.files(self.es), *agents.files(self.es)]:
            self.assertTrue((self.out / path).is_file() or path.endswith(".jpg"), path)
        for path in (play.MOD_ZIP, play.MAP_FILE, play.PREVIEW, "LICENSE", "NOTICE", "robots.txt", "sitemap.xml",
                     "juego.html", "og-image.png", "spainciv-source.zip"):
            self.assertTrue((self.out / path).is_file(), path)
        self.assertEqual((self.out / "_headers").read_text(), assets.HEADERS)

    def test_the_index_is_the_rendered_page_with_hashed_urls(self):
        rendered = site.index_bytes(self.es).decode("utf-8")
        unhashed = re.sub(r'\n  <link rel="modulepreload" href="[^"]+">', "", self.index)
        unhashed = re.sub(r'a/((?:js|css|data)/[^"]+?)\.[0-9a-f]{10}(\.\w+)"', r'\1\2"', unhashed)
        settings = re.compile(r'(<script type="application/json" id="country-page">).*?(</script>)')
        self.assertEqual(settings.sub("", unhashed), settings.sub("", rendered))
        self.assertEqual({k: v for k, v in self.config.items() if k != "data_hashes"}, site.page_config(self.es))

    def test_only_assets_moved_and_data_is_also_kept_by_name(self):
        self.assertEqual(sorted(p.name for p in self.out.iterdir() if p.is_dir()), ["a", "data", "lens", "lente", "unciv"])
        # The lenses' share pages keep their URLs (/lente/<id>, /lens/<id>), like the pages and icons at the root.
        for path in [*site.lens_pages(self.es), *emblem.files(self.es.web_data_dir), "juego.html", *agents.PAGES.values()]:
            self.assertTrue((self.out / path).is_file(), path)
        built = {p.relative_to(self.es.web_data_dir).as_posix() for p in self.es.web_data_dir.rglob("*") if p.is_file()}
        self.assertEqual({p.relative_to(self.out / "data").as_posix() for p in (self.out / "data").rglob("*") if p.is_file()}, built)
        self.assertEqual(len(self.config["data_hashes"]), len([n for n in built if n.endswith(".json")]))
        for path, h in self.config["data_hashes"].items():
            self.assertEqual((self.out / "a" / "data" / f"{path}.{h}.json").read_bytes(), (self.out / "data" / f"{path}.json").read_bytes())
        # Among them the lens files' English overlays (A466) and what the search loads on its first keystroke (A460).
        lazy = [p.stem for p in (self.es.web_data_dir / "lenses").glob("*.en.json")]
        self.assertTrue(lazy)
        for path in [*(f"lenses/{stem}" for stem in lazy), "vuelta_padron"]:
            self.assertIn(path, self.config["data_hashes"])

    def test_every_reference_reaches_a_file(self):
        """The pages' src and href, the scripts' and styles' relative paths, the data URLs data.js builds and the
        module preloads all name files of the package."""
        refs = 0
        pages = [p for p in self.out.rglob("*.html") if p.relative_to(self.out).parts[0] != "a"]
        self.assertTrue({"index.html", "juego.html", "agentes.html", "lente/density.html", "lens/density.html"}
                        <= {p.relative_to(self.out).as_posix() for p in pages})
        for page in pages:
            for ref in re.findall(r'\s(?:src|href)="([^"#?:]+)"', page.read_text(encoding="utf-8")):
                self.assertTrue((page.parent / ref).resolve().is_file(), f"{page.relative_to(self.out)}: {ref}")
                refs += 1
        for f in (self.out / "a").rglob("*"):
            if f.suffix in (".js", ".css"):
                for ref, target in assets.references(f.relative_to(self.out).as_posix(), f.read_text(encoding="utf-8")):
                    self.assertTrue((self.out / target).is_file(), f"{f.relative_to(self.out)}: {ref}")
                    self.assertTrue(target.startswith("a/"), target)
                    refs += 1
        self.assertGreater(refs, 1000)
        # Nothing names a script, style or screenshot by its old path any more.
        for page in pages:
            self.assertNotRegex(page.read_text(encoding="utf-8"), r'(src|href)="(\.\./)*(js|css)/|src="(\.\./)*unciv/')

    def test_the_index_preloads_main_js_static_graph(self):
        # the bundled boot.js and main.js and the chunks they import statically (pipeline/bundle.mjs), boot.js's first,
        # each preloaded once, the entries too (A488)
        preloads = re.findall(r'<link rel="modulepreload" href="([^"]+)">', self.index)
        boot = re.search(r'<script type="module" async src="(a/js/boot\.[0-9a-f]{10}\.js)"></script>', self.index).group(1)
        main = re.search(r'<script type="module" src="(a/js/main\.[0-9a-f]{10}\.js)"></script>', self.index).group(1)
        modules = list(dict.fromkeys(assets.first_load_modules(self.out, boot) + assets.first_load_modules(self.out, main)))
        # first, the strings of the first paint in the data language (Spanish); the other halves load on their own
        self.assertRegex(preloads[0], r"^a/js/es\.first-\w+\.[0-9a-f]{10}\.js$")
        self.assertEqual(preloads[1:], modules)
        self.assertEqual(preloads[1], boot)
        self.assertTrue(all(re.fullmatch(r"a/js/(boot|main|chunk-\w+)\.[0-9a-f]{10}\.js", p) for p in preloads[1:]), preloads)
        self.assertLess(len(modules), 40)  # a few chunks, not the 400-odd modules of web/js
        for name in site.FIRST_DATA:
            self.assertIn(f'<link rel="preload" href="a/data/{name}.{self.config["data_hashes"][name]}.json" as="fetch" crossorigin>', self.index)


@unittest.skipUnless(NODE, "node is not installed")
class CountryJsTest(unittest.TestCase):
    def country(self, world, page_json, browser=()):
        """setCountry in node, with the page settings `page_json` and the browser's languages `browser`. Node has its own
        `navigator`, whose languages follow the machine's locale: replaced so the result does not depend on it."""
        doc = "null" if page_json is None else "{getElementById: (id) => id === 'country-page' ? {textContent: %s} : null}" % json.dumps(page_json)
        script = (
            f"Object.defineProperty(globalThis, 'navigator', {{value: {{languages: {json.dumps(list(browser))}}}}});"
            f"import({json.dumps(COUNTRY_JS.as_uri())}).then(({{setCountry}}) => "
            f"console.log(JSON.stringify(setCountry({json.dumps(world)}, {doc}))));"
        )
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_page_settings_override_world(self):
        es = countries.COUNTRIES["es"]
        world = {"country": {"id": "es", "site_url": "spainciv", "product": "spainciv"}}
        c = self.country(world, json.dumps(site.page_config(es)))
        self.assertEqual(c["site_url"], "spainciv.djinnfoundry.com")
        self.assertEqual(c["notices"], ["Límites: Atlas Nacional de España (ANE), CC BY 4.0, ign.es", "Powered by MITRAMS"])
        self.assertEqual(c["data_credit"], es.page.in_lang("es").data_credit)
        self.assertEqual(c["product"], "spainciv")

    def test_browser_language_picks_its_texts(self):
        es = countries.COUNTRIES["es"]
        c = self.country({"country": {"id": "es"}}, json.dumps(site.page_config(es)), browser=["en-GB"])
        self.assertEqual((c["lang"], c["locale"]), ("en", dict(es.locales)["en"]))
        # The train lens's "Powered by MITRAMS" (the NAP's licence) is the same text in both languages.
        self.assertEqual(c["notices"], ["Boundaries: Atlas Nacional de España (ANE), CC BY 4.0, ign.es", "Powered by MITRAMS"])
        self.assertEqual(c["data_credit"], es.page.in_lang("en").data_credit)

    def test_the_help_credits_say_who_makes_the_map(self):
        es = countries.COUNTRIES["es"]
        for browser, lang in ((["es-ES"], "es"), (["en-GB"], "en")):
            c = self.country({"country": {"id": "es"}}, json.dumps(site.page_config(es)), browser=browser)
            self.assertEqual(c["author"], es.page.in_lang(lang).author)
        script = (f"import({json.dumps(HELP_JS.as_uri())}).then(({{authorHtml}}) => console.log(JSON.stringify("
                  "[authorHtml({author: 'Quien <b>hace</b>'}), authorHtml({})])));")
        out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), ["\n      Quien &lt;b&gt;hace&lt;/b&gt;", ""])

    def test_us_without_page_settings(self):
        c = self.country({}, None)
        self.assertNotIn("author", c)
        self.assertEqual((c["site_url"], c["notices"]), ("karpathy.ai/usaciv", []))
        self.assertTrue(re.match(r"Data: Census ACS", c["data_credit"]))
        self.assertEqual(self.country({}, "not json")["site_url"], "karpathy.ai/usaciv")


@unittest.skipUnless(NODE, "node is not installed")
class ShareLinkJsTest(unittest.TestCase):
    def test_camera_updates_keep_city_view_until_it_loads(self):
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            import { createHashState } from './web/js/app/api.js';

            globalThis.window = { addEventListener() {} };
            globalThis.location = new URL('https://example.com/#city=12040&view=city');
            const navigation = [];
            const write = (kind, href) => {
                navigation.push(kind);
                location.href = new URL(href, location.href);
            };
            globalThis.history = {
                pushState: (_state, _title, href) => write('push', href),
                replaceState: (_state, _title, href) => write('replace', href),
            };
            const url = createHashState({ read: () => ({ city: '12040', at: [1, 2, 3] }) });
            url.flush();
            assert.equal(url.value('view'), 'city');
            assert.deepEqual(navigation, ['replace']);

            let active = null;
            url.register('view', { get: () => active, set: (value) => { active = value; } });
            await Promise.resolve();
            assert.equal(active, 'city');

            active = null;
            url.flush();
            assert.equal(url.value('view'), null);
            assert.deepEqual(navigation, ['replace', 'push']);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_linked_lens_an_extension_adds_later_stays_until_settle(self):
        # A lens built by an extension (#lens=aire_o3) is unknown while the extensions load: a hash write then must
        # keep it (DECISIONS A65), and drop it once the map has it and another is chosen, or once they have loaded
        # without it (settle()).
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            import { createHashState } from './web/js/app/api.js';

            globalThis.window = { addEventListener() {} };
            globalThis.location = new URL('https://example.com/#lens=aire_o3');
            const write = (_s, _t, href) => { location.href = new URL(href, location.href); };
            globalThis.history = { pushState: write, replaceState: write };
            let lens = null;
            const known = new Set();
            const url = createHashState({ read: () => ({ lens }), knows: (id) => known.has(id) });
            url.flush();
            assert.equal(url.value('lens'), 'aire_o3');  // not on the map yet: kept
            known.add('aire_o3');
            lens = 'aire_o3';
            url.flush();
            assert.equal(url.value('lens'), 'aire_o3');
            lens = null;  // the user closes it before the extensions have all loaded
            url.flush();
            assert.equal(url.value('lens'), null);

            location.href = 'https://example.com/#lens=nope';
            const other = createHashState({ read: () => ({ lens: null }), knows: () => false });
            other.settle();  // the extensions loaded and none added it
            other.flush();
            assert.equal(other.value('lens'), null);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_hash_key_taken_by_another_extension_is_reported(self):
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            import { createHashState } from './web/js/app/api.js';
            globalThis.window = { addEventListener() {} };
            globalThis.location = new URL('https://example.com/');
            globalThis.history = { pushState() {}, replaceState() {} };
            const errors = [];
            console.error = (m) => errors.push(m);
            const url = createHashState({ read: () => ({}) });
            const h = { get: () => null, set() {} };
            const off = url.register('horizon', h);
            url.register('horizon', h);  // the same handler again: nothing to say
            off();
            url.register('horizon', { get: () => null, set() {} });  // the first one let it go
            assert.deepEqual(errors, []);
            url.register('horizon', { get: () => null, set() {} });
            assert.deepEqual(errors, ['hash key "horizon" is already registered by another extension']);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_renamed_key_takes_its_old_values_back(self):
        # Two extensions that once shared a key (DECISIONS A475): each reads an old link's value under it when the value
        # is its own, the next write names it anew in place without a history entry, and the new key wins over it.
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            import { createHashState } from './web/js/app/api.js';
            globalThis.window = { addEventListener() {} };
            globalThis.location = new URL('https://example.com/#lens=a&old=2041-2070&mes=7');
            const navigation = [];
            const write = (kind) => (_s, _t, href) => { navigation.push(kind); location.href = new URL(href, location.href); };
            globalThis.history = { pushState: write('push'), replaceState: write('replace') };
            const errors = [];
            console.error = (m) => errors.push(m);
            const url = createHashState({ read: () => ({ lens: 'a' }), apply() {} });
            const got = { range: [], year: [] };
            const handler = (name, accepts) => {
                let v = null;
                return { get: () => v, set(x) { v = x; got[name].push(x); }, legacy: { key: 'old', accepts } };
            };
            url.register('year', handler('year', (v) => /^\\d{4}$/.test(v)));
            url.register('range', handler('range', (v) => /^\\d{4}-\\d{4}$/.test(v)));
            await Promise.resolve();
            assert.deepEqual(got, { range: ['2041-2070'], year: [] });
            assert.equal(url.value('range'), '2041-2070');
            assert.equal(url.value('old'), null);
            url.flush();
            assert.equal(location.hash, '#lens=a&range=2041-2070&mes=7');
            assert.deepEqual(navigation, ['replace']);

            location.href = 'https://example.com/#lens=a&old=2035';
            url.applyCurrent();
            assert.deepEqual(got, { range: ['2041-2070', null], year: ['2035'] });
            location.href = 'https://example.com/#lens=a&old=2035&year=2040';
            url.applyCurrent();
            assert.deepEqual(got.year, ['2035', '2040']);
            location.href = 'https://example.com/#lens=a&old=nope';
            url.applyCurrent();
            assert.equal(url.value('old'), 'nope');  // nobody's: left as it is
            assert.deepEqual(errors, []);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_each_entry_carries_the_apps_mark(self):
        # opts.entry() is the state of every entry the hash state pushes or replaces, and of one it applies that has
        # none (a link opened or pasted); an entry with a state keeps it (main.js: the language switches so far, A476).
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            import { createHashState } from './web/js/app/api.js';
            globalThis.window = { addEventListener() {} };
            globalThis.location = new URL('https://example.com/#lens=a');
            const states = [];
            const write = (s, _t, href) => { states.push(s); history.state = s; location.href = new URL(href, location.href); };
            globalThis.history = { state: null, pushState: write, replaceState: write };
            let lens = 'a', n = 0;
            const url = createHashState({ read: () => ({ lens }), apply() {}, entry: () => ({ n: ++n }) });
            url.applyCurrent(true);  // a link: adopted, the hash untouched
            assert.equal(location.hash, '#lens=a');
            lens = 'b';
            url.flush();
            assert.deepEqual(states, [{ n: 1 }, { n: 2 }]);
            url.applyCurrent();  // Back to an entry it wrote: its mark stays
            assert.equal(states.length, 2);
            const plain = createHashState({ read: () => ({ lens: 'c' }), apply() {} });
            history.state = null;
            plain.applyCurrent(true);
            plain.flush();
            assert.deepEqual(states.slice(2), [null]);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_extension_list_names_each_folder_once(self):
        # A second entry installs the extension twice: its addLens throws "a taken one" and the page logs errors.
        src = (WEB / "js/ext/index.js").read_text()
        listed = re.findall(r'"([\w-]+)"', src[src.index("const MODULES"):src.index("];", src.index("const MODULES"))])
        self.assertEqual([m for m in listed if listed.count(m) > 1], [])
        self.assertEqual([m for m in listed if not (WEB / "js/ext" / m / "index.js").exists()], [])

    def test_the_extension_list_holds_every_folder_in_the_order_install_after_asks(self):
        # INSTALL_AFTER's [later, earlier]: the later one follows the earlier in the picker or reads its state.
        # welcome/ goes last, so it knows which doors the map has.
        out = subprocess.run([NODE, "--input-type=module", "-e", """
            const { MODULES, INSTALL_AFTER } = await import('./web/js/ext/index.js');
            console.log(JSON.stringify({ order: MODULES, after: INSTALL_AFTER }));
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout)
        order = got["order"]
        folders = sorted(d.name for d in (WEB / "js/ext").iterdir() if (d / "index.js").exists())
        self.assertEqual([f for f in folders if f not in order], [])
        for later, earlier in got["after"]:
            with self.subTest(later=later, earlier=earlier):
                self.assertIn(earlier, order)
                self.assertGreater(order.index(later), order.index(earlier))
        self.assertEqual(order[-1], "welcome")

    def test_main_keeps_a_linked_lens_until_the_extensions_have_installed(self):
        # main.js settles the hash on the "extensions" event installExtensions emits. An extension adds its lens in
        # install() and selects it in a microtask, as lensPanel does; hash writes before and after must keep
        # #lens=<id>, and a link to a lens no extension adds is dropped once they have installed.
        main = (ROOT / "web/js/main.js").read_text()
        self.assertIn('events.on("extensions", url.settle);', main)
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            const { createEmitter, createHashState } = await import('./web/js/app/api.js');
            const { installExtensions } = await import('./web/js/ext/index.js');

            globalThis.window = { addEventListener() {} };
            const write = (_s, _t, href) => { location.href = new URL(href, location.href); };
            globalThis.history = { pushState: write, replaceState: write };
            const ext = 'data:text/javascript,' + encodeURIComponent(`export function install(app) {
              const lens = { id: 'ext_lens' };
              app.lensById.set(lens.id, lens);
              if (location.hash.includes('lens=ext_lens')) queueMicrotask(() => app.setLens(lens));
            }`);
            const tick = () => new Promise((r) => setTimeout(r, 0));

            async function load(link) {
              globalThis.location = new URL('https://example.com/' + link);
              const app = { ...createEmitter(), state: { lens: null }, lensById: new Map() };
              app.setLens = (l) => { app.state.lens = l; app.emit('lens', l); };
              const url = createHashState({ read: () => ({ lens: app.state.lens?.id ?? null }),
                                            knows: (id) => app.lensById.has(id) });
              app.on('extensions', url.settle);
              url.flush();  // the first view, written before the extensions have loaded
              const before = url.value('lens');
              await installExtensions(app, [ext]);
              await tick();
              url.flush();
              return [before, url.value('lens'), app.state.lens?.id ?? null];
            }
            assert.deepEqual(await load('#lens=ext_lens'), ['ext_lens', 'ext_lens', 'ext_lens']);
            assert.deepEqual(await load('#lens=nope'), ['nope', null, null]);
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_hover_and_click_pick_a_banner_or_a_layer_item_alike(self):
        # pointerTarget (app/api.js), what main.js's hover and click are on: a layer's item beats the city tile under
        # it; a city banner beats a layer's item unless that layer has over_banners (the air stations, E181).
        main = (ROOT / "web/js/main.js").read_text()
        self.assertEqual(main.count("= hitTop(mx, my);"), 2)  # hover and click
        result = subprocess.run([NODE, "--input-type=module", "-e", """
            import assert from 'node:assert/strict';
            const { pointerTarget } = await import('./web/js/app/api.js');
            const site = { id: 'wonders' }, air = { id: 'air_stations', over_banners: true };
            const layers = [air, site];  // highest z first, as main.js asks them
            const target = (banner, under) => pointerTarget(() => banner, (mx, my, only) => {
              const l = layers.find((x) => under.includes(x) && (!only || only(x)));
              return l ? { layer: l, item: l.id } : null;
            }, 0, 0);
            const madrid = { id: 'madrid' };
            assert.deepEqual(target(null, [site]), { banner: null, lh: { layer: site, item: 'wonders' } });
            assert.deepEqual(target(null, []), { banner: null, lh: null });
            assert.deepEqual(target(madrid, [site]), { banner: madrid, lh: null });
            assert.deepEqual(target(madrid, [air, site]), { banner: null, lh: { layer: air, item: 'air_stations' } });
            assert.deepEqual(target(madrid, []), { banner: madrid, lh: null });
        """], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
