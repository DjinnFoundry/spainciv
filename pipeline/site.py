"""The published page of the active country: web/index.html, and the country's own site files.

web/index.html is written for the United States and is published as is for it. A country with a `page`
(countries.base.Page) gets, when the site is served (`serve`) or packaged (`package`):

- its language, title, description and social cards (canonical, og:*, twitter:*), with absolute URLs built from
  `site_url`; the card image is `https://<site_url>/og-image.png`, drawn from the country's data (pipeline/card.py);
- a credit line on the map: its data sources, the licence notices its sources require, and usaciv's credit; the
  sources and usaciv's credit are wrapped in `<span class="mc-more">`, which the phone fold hides once the
  visitor has used the map (the notices never);
- `<script id="country-page">`: lang, site_url, title, data_credit and notices as JSON, which web/js/app/country.js lays over
  the world.json `country` block (so a new address or credit needs no data rebuild), and `play` when the country has
  an Unciv map, and `data`, the names of its data files; a country in several languages adds `langs` (each language's
  number locale) and `texts`, the page's texts in every language but the first; `game: true` when the country
  has the daily game (web/js/ext/game), `sunset: true` when it has the sun lens (web/js/ext/sun), `compare: true` when
  its legend compares (web/js/ext/compare), `welcome: true` when it shows «Por dónde empezar» (web/js/ext/welcome),
  `phone_labels: true` when the phone's bottom bar labels its icons (web/css/style.css), `credits_fold: true` when the
  phone's credit line folds after the first interaction with the map (web/js/ext/credits),
  `share_source: true` when the share image prints the lens's source (web/js/app/share.js), `lens_filter: true` when
  the lens picker has a filter and group chips (web/js/ui/lenses.js), `author` when the
  help dialog's credits say who makes the map (web/js/app/help.js), in each language, and `explore`, the
  groups of regions of the fog of war (web/js/ext/explore), in each language like the other texts;
- the emblem (pipeline/emblem.py): its favicons and apple-touch icon, linked from every page's head, and the top bar's
  emblem in place of usaciv's star (`emblem` in the page settings: the share image draws it too);
- the Unciv page and downloads (pipeline/play.py) when its build made an Unciv map, each page with the map's card;
- robots.txt and sitemap.xml, and a schema.org WebSite block (JSON-LD) in the head;
- the «Agentes» page (pipeline/agents.py) when it has the MCP server's data (Spain), with the map's card too;
- `juego.html`, the daily game's share page, when the page has a `game_card` (`game_page` in the page settings): the
  game's shared links point there (Pages serves it at /juego), so a link preview gets the game's title and
  description, and the page opens the game with the link's hash;
- `lente/<id>.html`, a share page for each lens of lenses.json, when the page has `lens_cards` (`lens_page` in the
  page settings): the share button's link points there while such a lens is on, so its preview names the lens;
- a `<link rel="preload" as="fetch" crossorigin>` for each data file the first map paint waits for (FIRST_DATA) that
  the country has, so they download while the scripts do instead of after them (DECISIONS A305).

generated_files() lists what is written from code rather than copied from web/, for `serve` and `package` alike.

The head and the credits are written in the country's first language, the language of the data files: link previews
never run the page, so they cannot follow the language a visitor picks. The page switches its own texts when another
language is chosen (web/js/app/country.js).
"""

from __future__ import annotations

import functools
import json
import re
from html import escape
from typing import Callable

from . import agents, emblem, play
from .card import card_png
from .core.paths import WEB
from .countries import Country, active

USACIV_URL = "https://karpathy.ai/usaciv/"
GAME_PAGE = "juego"  # the daily game's share page, juego.html, served by Pages at /juego
LENS_PAGE = "lente"  # the lenses' share pages, lente/<id>.html, served at /lente/<id>
LENS_ID = re.compile(r"[a-z0-9_]+")  # a lens id that is also a file name
SUMMARY_CHARS = 200  # about what a link preview shows of a description
# The end of a sentence (its stop, maybe inside a bracket or quote) and the start of the next, a capital or what opens
# one: «art. 17» goes on.
SENTENCE = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][)»]))\s+(?=[«¿¡(A-ZÁÉÍÓÚÑ])")

# The data files main.js loads before the first map paint, in the order of its first Promise.all (tests/test_site.py
# keeps the two the same).
FIRST_DATA = ("world", "cities", "nation", "lenses", "sources", "resources", "states")


def _attr(value: str) -> str:
    return escape(value, quote=True)


def _set(html: str, pattern: str, replacement) -> str:
    """Replace the one match of `pattern` (with a string, or a function of the match); index.html must have exactly
    one, so a changed template fails loudly instead of publishing the US cards."""
    new, n = re.subn(pattern, replacement if callable(replacement) else (lambda _m: replacement), html)
    if n != 1:
        raise ValueError(f"web/index.html: expected one match of {pattern!r}, found {n}")
    return new


def _meta(html: str, attr: str, name: str, value: str) -> str:
    return _set(html, rf'<meta {attr}="{re.escape(name)}" content="[^"]*">', f'<meta {attr}="{name}" content="{_attr(value)}">')


def credits_inner(country: Country, lang: str) -> str:
    """The map's credit line in `lang`, as HTML: data sources, licence notices, usaciv's credit. The data sources and
    usaciv's credit sit in `<span class="mc-more">`, which can fold on phones (web/js/ext/credits); the licence notices
    stay outside, always visible."""
    page = country.page.in_lang(lang)
    link = f'<a href="{USACIV_URL}" target="_blank" rel="noopener">usaciv</a>'
    parts = [escape(page.data_credit), " · ".join(map(escape, page.notices))]
    for label, url in page.links:
        k = next((k for k, part in enumerate(parts) if escape(label) in part), None)
        if k is not None:
            parts[k] = parts[k].replace(escape(label), f'<a href="{_attr(url)}" target="_blank" rel="noopener">{escape(label)}</a>', 1)
    credit, notices = parts
    based_on = escape(page.based_on).replace("{usaciv}", link)
    if not notices:
        return f'<span class="mc-more">{credit} · {based_on}</span>'
    return f'<span class="mc-more">{credit} · </span>{notices}<span class="mc-more"> · {based_on}</span>'


def credits_html(country: Country) -> str:
    return f'<p id="map-credits" class="map-credits">{credits_inner(country, country.lang)}</p>'


def page_config(country: Country) -> dict:
    """What the browser takes from the page rather than from world.json (see web/js/app/country.js); `play` is the
    "Jugar en Unciv" page of a country with an Unciv map (pipeline/play.py) and `agents` the «Agentes» page of a
    country with the MCP server (pipeline/agents.py), which the help dialog links to. A country
    in several languages adds `langs` and, for each language but the first, `texts`: what changes with the language."""
    has_play = play.load(country) is not None
    has_agents = agents.has_page(country)

    def texts(lang: str) -> dict:
        page = country.page.in_lang(lang)
        out = {"title": page.title, "data_credit": page.data_credit, "notices": list(page.notices)}
        if page.author:
            out["author"] = page.author
        if page.explore is not None:
            out["explore"] = {"groups": [{"name": name, "regions": list(regions)} for name, regions in page.explore]}
        if has_play:
            out["play"] = play.PAGES[lang]
        if has_agents:
            out["agents"] = agents.PAGES[lang]
        return out

    # The data files the site has, so the browser does not ask for the US-only ones (and log a 404 for each).
    data = sorted(p.stem for p in country.web_data_dir.glob("*.json") if "." not in p.stem)
    config = {"lang": country.lang, "site_url": country.site_url, **texts(country.lang), "data": data, "emblem": emblem.SVG}
    flags = ("game", "sunset", "compare", "welcome", "phone_labels", "credits_fold", "share_source", "lens_filter")
    config |= {flag: True for flag in flags if getattr(country.page, flag)}
    if country.page.game and country.page.game_card:
        config["game_page"] = GAME_PAGE
    if country.page.lens_cards:
        config["lens_page"] = LENS_PAGE
    if len(country.langs) > 1:
        config["langs"] = dict(country.locales)
        config["texts"] = {lang: texts(lang) | {"description": country.page.in_lang(lang).description,
                                                "credits": credits_inner(country, lang)} for lang in country.langs[1:]}
    return config


def render_index(html: str, country: Country | None = None) -> str:
    """web/index.html for a country: unchanged without a `page`, else with the country's head and map credits."""
    c = country or active()
    if c.page is None:
        return html
    page = c.page.in_lang(c.lang)
    url = f"https://{c.site_url}/"
    image = url + "og-image.png"
    html = _set(html, r'<html lang="[^"]*">', f'<html lang="{_attr(c.lang)}">')
    html = _set(html, r"<title>[^<]*</title>", f"<title>{escape(page.title)}</title>")
    html = _meta(html, "name", "description", page.description)
    html = _set(html, r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{_attr(url)}">')
    html = _set(html, r'<link rel="icon" [^>]*>', emblem.icon_links())
    html = _set(html, r'<span class="brand-emblem" aria-hidden="true">★</span>',
                f'<img class="brand-emblem brand-img" src="{emblem.SVG}" alt="" aria-hidden="true">')
    for prop, value in (
        ("og:site_name", c.product),
        ("og:title", page.card_title),
        ("og:description", page.description),
        ("og:url", url),
        ("og:image", image),
        ("og:image:alt", page.image_alt),
    ):
        html = _meta(html, "property", prop, value)
    for name, value in (
        ("twitter:title", page.card_title),
        ("twitter:description", page.description),
        ("twitter:image", image),
        ("twitter:image:alt", page.image_alt),
    ):
        html = _meta(html, "name", name, value)
    cfg = page_config(c)
    config = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    script = f'<script type="application/json" id="country-page">{config}</script>'
    # crossorigin: fetch() asks in cors mode, and a preload only serves a request made in the same mode (else the file
    # downloads twice). No overlay: the language is chosen in the browser.
    preloads = "".join(f'<link rel="preload" href="data/{name}.json" as="fetch" crossorigin>\n  '
                       for name in FIRST_DATA if name in cfg["data"])
    # What the page is, for search engines (schema.org WebSite): its name, address, languages and what it is based on.
    about = {"@context": "https://schema.org", "@type": "WebSite", "name": c.product, "url": url,
            "description": page.description, "inLanguage": list(c.langs),
            "isBasedOn": {"@type": "WebSite", "name": "usaciv", "url": USACIV_URL}}
    ld = json.dumps(about, ensure_ascii=False).replace("</", "<\\/")
    script += f'\n  <script type="application/ld+json">{ld}</script>'
    html = _set(html, r'<link rel="stylesheet" href="css/style.css">', lambda m: f"{script}\n  {preloads}{m.group(0)}")
    # A heading and a main landmark for screen readers: the page is a map, so both are there but not drawn.
    html = _set(html, r"<body>", f'<body>\n  <h1 id="page-title" class="sr-only">{escape(page.title)}</h1>')
    return _set(html, r'<canvas id="map"[^>]*></canvas>',
                lambda m: f'<main class="map-main">{m.group(0)}</main>\n  ' + credits_html(c))


def share_page(country: Country, path: str, title: str, description: str, target: str) -> str:
    """A share page at `path` in the site: the map's head with its own title and description, then straight on to the
    map with the link's hash, or `target` (a hash) without one. A crawler reads the head and never runs the script.
    Its links go up to the site's root from a page in a folder (lente/<id>)."""
    page = country.page.in_lang(country.lang)
    url = f"https://{country.site_url}/"
    up = "../" * path.count("/")
    metas = "\n  ".join(
        f'<meta {attr}="{name}" content="{_attr(value)}">' for attr, name, value in (
            ("name", "description", description),
            ("property", "og:type", "website"),
            ("property", "og:site_name", country.product),
            ("property", "og:title", title),
            ("property", "og:description", description),
            ("property", "og:url", url + path),
            ("property", "og:image", url + "og-image.png"),
            ("property", "og:image:width", "1200"),
            ("property", "og:image:height", "630"),
            ("property", "og:image:alt", page.image_alt),
            ("name", "twitter:card", "summary_large_image"),
            ("name", "twitter:title", title),
            ("name", "twitter:description", description),
            ("name", "twitter:image", url + "og-image.png"),
            ("name", "twitter:image:alt", page.image_alt),
        ))
    base = up or "./"
    home = base + target
    return f"""<!doctype html>
<html lang="{_attr(country.lang)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <link rel="canonical" href="{_attr(url + path)}">
  {emblem.icon_links(up)}
  {metas}
  <meta http-equiv="refresh" content="0; url={_attr(home)}">
  <script>location.replace({json.dumps(base)} + (location.hash || {json.dumps(target)}));</script>
</head>
<body><p><a href="{_attr(home)}">{escape(title)}</a></p></body>
</html>
"""


def game_html(country: Country) -> str:
    """The game's share page (A436): it opens the game with the link's hash (#juego=encargo, #partida=…), or #juego."""
    title, description = country.page.in_lang(country.lang).game_card
    return share_page(country, GAME_PAGE, title, description, "#juego")


def summary(text: str, limit: int = SUMMARY_CHARS) -> str:
    """The first sentences of `text` that fit in `limit` characters, or its first sentence when that alone does not."""
    sentences = SENTENCE.split(" ".join(text.split()))
    out = sentences[0]
    for sentence in sentences[1:]:
        if len(out) + 1 + len(sentence) > limit:
            break
        out += " " + sentence
    return out


def lens_pages(country: Country) -> dict[str, Callable[[], bytes]]:
    """The share page of each lens of lenses.json, by path (lente/<id>.html, served at /lente/<id>; DECISIONS A462): its
    preview gives the lens's name and the first sentences of its description, in the country's first language, and
    the page opens the map on the link's hash, or on the lens. The lenses the browser adds (web/js/ext) have none: their
    texts live in its code, and their links keep the map's card."""
    path = country.web_data_dir / "lenses.json"
    if not path.exists():
        return {}
    page = lambda lens: share_page(country, f"{LENS_PAGE}/{lens['id']}", f"{lens['name']} — {country.product}",
                                   summary(lens["description"] or country.page.in_lang(country.lang).description),
                                   f"#lens={lens['id']}").encode("utf-8")
    return {f"{LENS_PAGE}/{lens['id']}.html": (lambda lens=lens: page(lens)) for lens in _lens_texts(path, path.stat().st_mtime)}


@functools.lru_cache(maxsize=4)
def _lens_texts(path, mtime: float) -> tuple[dict, ...]:
    """The id, name and description of each lens of lenses.json whose id can name a file, read once per version of
    the file: `serve` lists the generated files on every request."""
    return tuple({"id": lens["id"], "name": lens["name"], "description": lens.get("description", "")}
                 for lens in json.loads(path.read_text(encoding="utf-8"))["lenses"] if LENS_ID.fullmatch(lens["id"]))


def index_bytes(country: Country | None = None) -> bytes:
    """The country's index.html, ready to serve or package."""
    return render_index((WEB / "index.html").read_text(encoding="utf-8"), country).encode("utf-8")


# Cloudflare Pages headers for a country we publish: scripts and styles revalidate on every visit, like the page and
# the data already do. Pages' default lets a browser keep them 4 hours, so after a deploy a returning visitor ran the
# old scripts against the new data (the fiesta calendar link opened the plain map).
HEADERS = """/js/*
  Cache-Control: public, max-age=0, must-revalidate
/css/*
  Cache-Control: public, max-age=0, must-revalidate
"""


def robots_txt(country: Country) -> str:
    """Every page may be crawled; the sitemap says which there are."""
    return f"User-agent: *\nAllow: /\nSitemap: https://{country.site_url}/sitemap.xml\n"


def sitemap_xml(country: Country) -> str:
    """The map, and the Unciv and «Agentes» pages in each language (each version names the others, hreflang)."""
    url = f"https://{country.site_url}/"
    entries: list[tuple[str, tuple[tuple[str, str], ...]]] = [(url, ())]
    for pages in (play.PAGES if play.load(country) is not None else None,
                  agents.PAGES if agents.has_page(country) else None):
        if pages:
            versions = tuple((lang, url + pages[lang]) for lang in country.langs)
            entries += [(href, versions) for _, href in versions]
    body = "".join(f"  <url>\n    <loc>{loc}</loc>\n"
                   + "".join(f'    <xhtml:link rel="alternate" hreflang="{lang}" href="{href}"/>\n' for lang, href in alts)
                   + "  </url>\n" for loc, alts in entries)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n{body}</urlset>\n')


def generated_files(country: Country | None = None) -> dict[str, Callable[[], bytes]]:
    """Site files made from code, by path in the site: index.html, og-image.png, the emblem's icons, the Pages
    `_headers`, robots.txt and sitemap.xml for a country with a `page` (the US keeps web/og-image.png and its star),
    the lenses' share pages for one with `lens_cards`, juego.html for one whose page has a
    `game_card`, the Unciv page and downloads of a country with an Unciv map (pipeline/play.py), and the «Agentes» page
    (pipeline/agents.py)."""
    c = country or active()
    files = {"index.html": lambda: index_bytes(c)}
    if c.page is not None:
        files["og-image.png"] = lambda: card_png(c)
        files |= emblem.files(c.web_data_dir)
        if c.page.game and c.page.game_card:
            files[f"{GAME_PAGE}.html"] = lambda: game_html(c).encode("utf-8")
        if c.page.lens_cards:
            files |= lens_pages(c)
        files["_headers"] = lambda: HEADERS.encode("utf-8")
        files["robots.txt"] = lambda: robots_txt(c).encode("utf-8")
        files["sitemap.xml"] = lambda: sitemap_xml(c).encode("utf-8")
        files |= play.files(c)
        files |= agents.files(c)
    return files
