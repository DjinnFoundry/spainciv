"""Income tax returns by municipality: the AEAT's «Estadística de los declarantes del IRPF por municipios».

The statistic covers the common tax regime (Territorio de Régimen Fiscal Común): every province but those of the
País Vasco and Navarra, whose foral treasuries manage the tax, with Ceuta and Melilla. Municipalities over 1,000
inhabitants (Padrón of 1 January of the year after the tax year) are published one by one; the others are grouped
per province («Agrupación municipios pequeños»). Cells under statistical secrecy read «S.E.» (methodology,
`METHODOLOGY`).

It is published as static HTML pages ("jrubik" tables) under names hashed per edition, so they are found by link
text from the edition's home page, never by name: home → «Detalle de los municipios con más de 1.000 habitantes» →
«Datos municipales por ámbito territorial y tamaño de población», the page of Spain, whose filter menus («CCAA»,
«Provincia», «Municipio») lead to every community, every province and, from each province, its municipalities and
its group of small ones. All of them have the same table, so one parser reads them.

The sede takes about 20 s to accept each new connection, so the about 3,000 pages come over one kept-alive
connection (fetch.download_many). `jrubik_rows`, `menus` and `number` are plain functions any other AEAT statistic in
this format can use.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from pathlib import Path

from ...core import fetch
from ...core.source import Source, SourceInfo

YEAR = 2024  # tax year of the edition read (published in 2026)
BASE = ("https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/"
        f"Publicaciones/sites/irpfmunicipios/{YEAR}/")
HOME = "home.html"
METHODOLOGY = BASE + f"docs/irpfmunicipios/markoff_metod_irpfmunicipios{YEAR}.pdf"
# The link texts followed from the home page to the page of Spain.
TO_SPAIN = ["Detalle de los municipios con más de 1.000 habitantes",
            "Datos municipales por ámbito territorial y tamaño de población"]
FORAL = ("01", "20", "31", "48")  # Araba/Álava, Gipuzkoa, Navarra, Bizkaia: outside the statistic
SMALL = re.compile(r"Agrupación municipios pequeños-(\d{2})$")
MUNICIPALITY = re.compile(r"(.+)-(\d{5})$")
# Pages published under a wrong INE code: (name, published code) → the right code. 2024: Montesquiu (08131) is
# labelled with Figaró-Montmany's 08134; its page counts 1,131 inhabitants, Montesquiu's Padrón of 1-1-2025 (Figaró-
# Montmany's own page, also 08134, counts its 1,195).
CODE_FIXES = {("Montesquiu", "08134"): "08131"}
# Figures kept from each page's first table (label → key); the counts and amounts of the province check.
FIGURES = {
    "NÚMERO DE DECLARACIONES": "declarations", "NÚMERO DE TITULARES DE LA DECLARACIÓN": "holders",
    "NÚMERO DE MUNICIPIOS": "municipalities", "NÚMERO DE HABITANTES": "inhabitants", "RENTA BRUTA": "gross_income",
    "CUOTA RESULTANTE DE LA AUTOLIQUIDACIÓN": "tax",
}
TAX_ROWS = "CUOTA RESULTANTE DE LA AUTOLIQUIDACIÓN"  # in the count/amount/mean table: the returns with a tax due
ADDED = [*FIGURES.values(), "returns_with_tax"]  # every figure adds up from municipalities to provinces to Spain
AMOUNTS = ("gross_income", "tax")  # in euros, each cell rounded to the euro: a sum of n cells may be off by n/2 €
SECRET = "S.E."


def number(text: str) -> int | float | None:
    """'29.252.545' → 29252545, '1,74' → 1.74, '-1.234' → -1234; None for 'S.E.' (statistical secrecy), '-' and ''."""
    t = text.strip()
    if t in ("", "-", SECRET):
        return None
    t = t.replace(".", "")
    return float(t.replace(",", ".")) if "," in t else int(t)


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def jrubik_rows(page: str, table: str = "table01") -> list[tuple[int, str, list[str]]]:
    """(depth, row label, cell texts) of every row of a jrubik table, by its id ('table01' is a page's first)."""
    m = re.search(rf'<table id="{table}">(.*?)</table>', page, re.S)
    if not m:
        return []
    out = []
    for depth, row in re.findall(r'<tr class="depth_(\d+)"[^>]*>(.*?)</tr>', m.group(1), re.S):
        th = re.search(r"<th[^>]*>(.*?)</th>", row, re.S)
        out.append((int(depth), _text(th.group(1)) if th else "", [_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]))
    return out


def links(page: str) -> list[tuple[str, str]]:
    """(text, href) of every link of a page."""
    return [(_text(t), h) for h, t in re.findall(r'<a\s[^>]*?href="([^"#][^"]*)"[^>]*>(.*?)</a>', page, re.S)]


def link_to(page: str, text: str) -> str:
    """The href of the link whose text is `text`; raises if the page has none."""
    found = [h for t, h in links(page) if t == text]
    if not found:
        raise RuntimeError(f"aeat_irpf_municipios: no link «{text}» (has the edition changed its pages?)")
    return found[0]


def menus(page: str) -> dict[str, list[tuple[str, str]]]:
    """The filter menus of a jrubik page («CCAA», «Provincia», «Municipio»...): {label: [(text, href)]}."""
    return {label: links(body) for label, body in
            re.findall(r'<ul aria-label="([^"]+)"[^>]*role="menu"[^>]*>(.*?)</ul>', page, re.S)}


def figures(page: str) -> dict[str, int | None]:
    """A page's FIGURES (None under statistical secrecy) and `returns_with_tax`, the returns with a tax due."""
    out: dict[str, int | None] = {}
    for _, label, cells in jrubik_rows(page):
        if label in FIGURES and FIGURES[label] not in out and cells:
            out[FIGURES[label]] = number(cells[0])
    missing = sorted(set(FIGURES.values()) - set(out))
    if missing:
        raise RuntimeError(f"aeat_irpf_municipios: a page has no {', '.join(missing)}")
    rows = [cells for _, label, cells in jrubik_rows(page, "table03") if label == TAX_ROWS]
    if not rows:
        raise RuntimeError(f"aeat_irpf_municipios: a page has no count of «{TAX_ROWS}»")
    return out | {"returns_with_tax": number(rows[0][0])}


def name_of(href: str) -> str:
    return urllib.parse.urlsplit(href).path.rsplit("/", 1)[-1]


def walk(get) -> dict:
    """Every page of the statistic, from the home page: `get(names)` returns the local paths of those pages (the
    fetch downloads them, the process reads them from the cache). {"spain": path, "provinces": {code: path},
    "rest_of_province": {code: path}, "municipalities": {INE code: (name, path)}}."""
    def read(path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="strict")

    page = read(get([HOME])[0])
    for text in TO_SPAIN:
        spain = get([name_of(link_to(page, text))])[0]
        page = read(spain)
    communities = [name_of(h) for t, h in menus(page).get("CCAA", []) if t != "Total"]
    provinces = [name_of(h) for p in get(communities) for _, h in menus(read(p)).get("Provincia", [])]
    out: dict = {"spain": spain, "provinces": {}, "rest_of_province": {}, "municipalities": {}}
    wanted: list[tuple[str, str, str]] = []  # (kind, key, page name)
    for p in get(sorted(set(provinces), key=provinces.index)):
        codes = set()
        for text, href in menus(read(p)).get("Municipio", []):
            if m := SMALL.match(text):
                wanted.append(("rest_of_province", m.group(1), name_of(href)))
                codes.add(m.group(1))
            elif m := MUNICIPALITY.match(text):
                wanted.append(("municipalities", (m.group(1), m.group(2)), name_of(href)))
                codes.add(m.group(2)[:2])
        if len(codes) != 1:
            raise RuntimeError(f"aeat_irpf_municipios: province page {p.name} lists provinces {sorted(codes)}")
        out["provinces"][codes.pop()] = p
    for (kind, key, _), path in zip(wanted, get([w[2] for w in wanted])):
        if kind == "municipalities":
            code = CODE_FIXES.get(key, key[1])
            if code in out[kind]:
                raise RuntimeError(f"aeat_irpf_municipios: {out[kind][code][0]} and {key[0]} both published as {code}; "
                                   "add the wrong one to CODE_FIXES")
            out[kind][code] = (key[0], path)
        else:
            out[kind][key] = path
    return out


def check(data: dict) -> dict:
    """Raise unless the published figures add up: each province = its listed municipalities + its group of small
    ones, figure by figure (a sum with a secret cell is skipped; amounts, rounded to the euro cell by cell, may be off
    by half a euro per cell); Spain = its provinces in inhabitants, and at least them in every other figure (Spain's
    total includes the non-residents, who belong to no province and count as one more "municipality"); and no foral
    province.
    Returns the non-residents' figures: Spain minus its provinces."""
    year = data["year"]
    if foral := sorted(set(data["provinces"]) & set(FORAL)):
        raise RuntimeError(f"aeat_irpf_municipios {year}: foral provinces {foral} in a common-regime statistic")
    by_province: dict[str, list[dict]] = {}
    for code, m in data["municipalities"].items():
        by_province.setdefault(code[:2], []).append(m)
    for code, m in data["rest_of_province"].items():
        by_province.setdefault(code, []).append(m)
    if set(by_province) != set(data["provinces"]):
        raise RuntimeError(f"aeat_irpf_municipios {year}: municipalities of provinces "
                           f"{sorted(set(by_province) ^ set(data['provinces']))} without their province")

    def gap(whole: dict, parts: list[dict], k: str) -> int | None:
        values = [p.get(k) for p in parts]
        return None if whole.get(k) is None or None in values else whole[k] - sum(values)

    for code, parts in by_province.items():
        for k in ADDED:
            slack = len(parts) / 2 if k in AMOUNTS else 0
            if (d := gap(data["provinces"][code], parts, k)) is not None and abs(d) > slack:
                raise RuntimeError(f"aeat_irpf_municipios {year}: province {code}: {k} adds up to "
                                   f"{data['provinces'][code][k] - d}, published {data['provinces'][code][k]}")
    provinces = list(data["provinces"].values())
    non_residents = {}
    for k in ADDED:
        d = gap(data["spain"], provinces, k)
        if d is not None and (d < 0 or (k == "inhabitants" and d != 0) or (k == "municipalities" and d > 1)):
            raise RuntimeError(f"aeat_irpf_municipios {year}: Spain: {k} of the provinces adds up to "
                               f"{data['spain'][k] - d}, published {data['spain'][k]}")
        if k not in ("municipalities", "inhabitants"):
            non_residents[k] = d
    return non_residents


class AeatIrpfMunicipios(Source):
    info = SourceInfo(
        id="aeat_irpf_municipios",
        title=f"Estadística de los declarantes del IRPF por municipios {YEAR}: returns, gross income and income tax "
        "due by municipality",
        publisher="Agencia Estatal de Administración Tributaria (AEAT), Estadísticas",
        homepage=BASE + HOME,
        license="Reuse of AEAT information in the basic mode, with no specific conditions (Real Decreto 1495/2011, "
        "art. 8.1): cite the AEAT, keep the update date, do not distort the data, do not suggest endorsement",
        description=f"Personal income tax (IRPF) returns of the tax year {YEAR} in the common tax regime (every "
        "province but those of the País Vasco and Navarra, with Ceuta and Melilla): number of returns and of their "
        "holders, inhabitants, gross income and the tax due on the return («cuota resultante de la autoliquidación», "
        "state and regional parts together), for Spain, every province, every municipality over 1,000 inhabitants and, "
        "per province, the group of the smaller ones. Cells under statistical secrecy are left out.",
        used_for=["Income tax per return lens", "Income tax as a share of gross income lens",
                  "Economy advisor, public finance section"],
    )

    def _rel(self, name: str) -> str:
        return f"{YEAR}/{name}"

    def files(self) -> list[str]:
        return [self._rel(HOME)]

    def fetch(self, force=False):
        walk(lambda names: fetch.download_many(self.id, [(BASE + n, self._rel(n)) for n in names], force=force,
                                               delay=0.05))

    def _cached(self, names: list[str]) -> list[Path]:
        paths = [self.raw_dir / self._rel(n) for n in names]
        if missing := [p.name for p in paths if not p.exists()]:
            raise RuntimeError(f"{self.id}: {len(missing)} pages not fetched yet (first {missing[0]}); run fetch")
        return paths

    def process(self):
        pages = walk(self._cached)

        def read(path: Path) -> dict:
            return figures(path.read_text(encoding="utf-8"))

        municipalities = {code: {"name": name, **read(p)} for code, (name, p) in sorted(pages["municipalities"].items())}
        if odd := [c for c, m in municipalities.items() if m["municipalities"] != 1]:
            raise RuntimeError(f"{self.id}: pages of single municipalities that count several: {odd[:5]}")
        data = {
            "year": YEAR,
            "spain": read(pages["spain"]),
            "provinces": {c: read(p) for c, p in sorted(pages["provinces"].items())},
            "rest_of_province": {c: read(p) for c, p in sorted(pages["rest_of_province"].items())},
            "municipalities": municipalities,
        }
        data["non_residents"] = check(data)
        # The Almanac cites the pages of Spain, the provinces and the groups of small municipalities (about a hundred);
        # the 2,912 municipal pages they link to are in the raw manifest, each with its digest, but citing them all
        # would add some 750 kB to the sources every visit loads.
        cited = [pages["spain"], *pages["provinces"].values(), *pages["rest_of_province"].values()]
        manifest = fetch.read_manifest(self.id)
        every = [*cited, *(p for _, p in pages["municipalities"].values())]
        dates = sorted({fetch.http_date(manifest[r]["last_modified"]) for r in (self._rel(p.name) for p in every)
                        if manifest.get(r, {}).get("last_modified")})
        secret = sorted(c for c, m in municipalities.items() if m["tax"] is None or m["declarations"] is None)
        print(f"    IRPF {YEAR}: {len(municipalities)} municipalities, {len(data['rest_of_province'])} groups of small "
              f"ones, {len(data['provinces'])} provinces; {len(secret)} with the tax under secrecy {secret[:10]}; "
              f"pages modified {dates[0] if dates else '?'} to {dates[-1] if dates else '?'}")
        return {
            "vintage": f"AEAT, income tax by municipality, {YEAR}",  # short: the advisor prints it unbroken
            "_files": sorted({self._rel(HOME), *(self._rel(p.name) for p in cited)}),
            "updated": dates[-1] if dates else None,
            **data,
        }
