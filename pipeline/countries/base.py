"""The Country model (see pipeline/countries/__init__.py)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Callable

from ..core.geo import MapProjection
from ..core.lang import pick_all
from ..core.paths import DATA, INTERIM, WEB, WEB_DATA


@dataclass(frozen=True)
class Level:
    """An administrative level as the UI names it: one and many."""

    one: str
    many: str


@dataclass(frozen=True)
class Page:
    """How the published page presents a country: web/index.html is written for the United States, so every other
    country gets its own title, social cards and map credits when the page is served or packaged (pipeline/site.py).
    A country in several languages gives each text as a core.lang.Text; `in_lang` picks one."""

    title: str  # <title>
    card_title: str  # og:title, twitter:title
    description: str  # meta description, og:description, twitter:description
    image_alt: str  # og:image:alt, twitter:image:alt (the image is <site_url>/og-image.png)
    data_credit: str  # the data sources, on the map and on share images
    notices: tuple[str, ...] = ()  # licence notices that must stay visible on the map
    based_on: str = "Based on {usaciv} by Andrej Karpathy (MIT)"  # usaciv's credit on the map; {usaciv} is the link
    # (text, url): the credit line links the first place each text appears in the credit or the notices, for a licence
    # that asks for a linked credit (MITRAMS: "Powered by MITRAMS" to transportes.gob.es)
    links: tuple[tuple[str, str], ...] = ()
    # Who makes the map, one sentence in the help dialog's credits (web/js/app/help.js). Never data (DECISIONS A184).
    author: str | None = None
    game: bool = False  # the daily game "Adivina el hexágono" (web/js/ext/game) in the top bar
    # (og:title, og:description) of the game's own share page, <site_url>/juego (pipeline/site.py game_html): the game's
    # shared links go there, so their previews say it is the daily game, and it opens the game. None: links to the map.
    game_card: tuple[str, str] | None = None
    # A share page per lens of lenses.json and language, <site_url>/lente/<id> and /lens/<id> (pipeline/site.py
    # lens_pages): the share button's link goes there while that lens is on, so its preview names the lens (A462, A463).
    lens_cards: bool = False
    sunset: bool = False  # the sun lens "Sol y reloj" (web/js/ext/sun): the country's clocks are in web/js/ext/sun/solar.js
    # The comparative legend (web/js/ext/compare): the hovered hex, the country's own figure (lens `national`), the
    # histogram by residents (data/habitantes.json) and a selected region against the country.
    compare: bool = False
    # The fog of war "España por descubrir" (web/js/ext/explore) in the map layers menu, and the groups of regions its
    # progress panel counts by: ((name, (region code, ...)), ...). None: no fog; (): fog without groups.
    explore: tuple[tuple[str, tuple[str, ...]], ...] | None = None
    # «Por dónde empezar», the welcome card with doors to the game, a lens and the advisors (web/js/ext/welcome).
    welcome: bool = False
    # On phones, a label under every icon of the bottom bar (web/css/style.css `body.phone-labels`).
    phone_labels: bool = False
    # On phones, the credit line shown whole on load and folded to its licence notices behind a button on the first
    # interaction with the map (web/js/ext/credits).
    credits_fold: bool = False
    # The share image prints the lens's source and vintage, and puts the data credit over the map (web/js/app/share.js).
    share_source: bool = False
    # A filter and a row of group chips over the lens picker's tiles (web/js/ui/lenses.js), for a map with many lenses.
    lens_filter: bool = False

    def in_lang(self, lang: str) -> "Page":
        """The page with every text in `lang`."""
        return replace(self, **{f.name: pick_all(getattr(self, f.name), lang) for f in fields(self)})


@dataclass(frozen=True)
class LensFiles:
    """Lenses whose values load the first time the browser needs them (DECISIONS A178-A180): a lens whose values (with
    its labels and names) take more than `min_gzip` bytes gzipped, or `min_raw` as written, and is not in `eager`, goes
    to data/lenses/<id>.json and lenses.json says `"values_from": "lenses/<id>"` instead (pipeline/build/lens_files.py,
    web/js/app/lensValues.js). `budget` caps lenses.json and its overlays gzipped, the first download of every visit;
    `file_gzip` caps each lens file."""

    eager: tuple[str, ...] = ()
    min_gzip: int = 2_000
    min_raw: int | None = None  # bytes as written: what the browser parses, however well it compressed (A487)
    budget: dict[str, int] = field(default_factory=dict)
    file_gzip: int = 60_000


@dataclass(frozen=True)
class Country:
    id: str
    name: str  # as shown on the map's banner
    product: str  # package and source-zip name
    site_url: str  # public address without scheme: printed on share images, absolute URLs of the social cards
    base_projection: Callable[[], object]  # km, y up, with to_web(); see core.geo
    hex_radius_km: float
    margin_km: float
    region: Level  # state / provincia
    unit: Level  # county / municipio
    metro: Level  # metro area / área urbana
    currency: str  # ISO 4217
    locale: str  # BCP 47, for number formatting
    lang: str
    # The languages the site is published in, the first being `lang`, with the number locale of each (core/lang.py).
    # Empty: `lang` only, with `locale`.
    locales: dict[str, str] = field(default_factory=dict)
    off_map: frozenset[str] = frozenset()  # region codes not drawn (e.g. Alaska, Hawaii)
    capital_city: str | None = None  # city id of the national capital
    relief_std_m: tuple[float, float] = (85.0, 260.0)  # elevation std. dev. for hills, mountains (see world.py)
    claim_tiny_regions: bool = False  # a region with no hex by majority claims the hex at its centroid (see world.py)
    page: Page | None = None  # None: web/index.html as written (the United States)
    lens_files: LensFiles | None = None  # None: every lens's values in lenses.json (the United States)
    # True: sources.json leaves out each source's raw files, which go to data/sources/files.json for the Almanac to load
    # when it opens (pipeline/build/catalog.py, DECISIONS A306); False: inline, as the United States has them
    source_files: bool = False
    # The gzipped bytes the data files of the first paint (site.FIRST_DATA) may sum (pipeline/build/first_load.py,
    # DECISIONS A309); None: not checked (the United States)
    first_load_gzip: int | None = None
    # The same for the overlays of those files in each other language of the country (<name>.<lang>.json), which a page
    # in that language also waits for; None: not checked
    first_load_overlay_gzip: int | None = None
    # The same files' bytes as the browser parses them, unpacked: the main thread's JSON.parse before the first paint,
    # which no gzip budget sees (lenses.json is 5 MB that gzip takes to 275 kB); None: not checked
    first_load_raw: int | None = None
    # The gzipped bytes of main.js and the modules it imports statically, each file on its own (pipeline/build/first_load.py,
    # DECISIONS A438); None: not checked
    first_load_js_gzip: int | None = None
    interim_dir: Path = INTERIM
    web_data_dir: Path = WEB_DATA
    extra: dict = field(default_factory=dict)

    @property
    def langs(self) -> tuple[str, ...]:
        """The site's languages, the data files' own first."""
        return tuple(self.locales) or (self.lang,)

    def map_projection(self, min_x: float, max_y: float, margin: float) -> MapProjection:
        return MapProjection(min_x, max_y, margin, self.base_projection())

    def world_projection(self, world: dict) -> MapProjection:
        """The map projection stored in the `_world` interim."""
        return self.map_projection(**world["projection"])

    def web_block(self, projection: MapProjection) -> dict:
        """world.json `country`: what the browser needs to know about the country."""
        return {
            "id": self.id,
            "name": self.name,
            "product": self.product,
            "site_url": self.site_url,
            "lang": self.lang,
            "locale": self.locale,
            "currency": self.currency,
            "levels": {k: {"one": v.one, "many": v.many} for k, v in (("region", self.region), ("unit", self.unit), ("metro", self.metro))},
            "capital_city": self.capital_city,
            "projection": {**projection.base.to_web(), **projection.to_dict()},
        }


def country_dirs(country_id: str) -> tuple[Path, Path]:
    """(interim, web data) folders of a country other than the US: data/interim/<id>/ and sites/<id>/data/."""
    return DATA / "interim" / country_id, WEB.parent / "sites" / country_id / "data"
