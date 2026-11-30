"""The Agencia Tributaria's «Mercado de trabajo y pensiones en las fuentes tributarias»: wage earners, wages and the
mean annual wage by province, where the earner lives, from the employers' withholding returns (modelo 190).

The table «Asalariados, percepciones salariales y salarios por provincia, edad y sexo» (Perceptor > Provincia) opens
on Sexo Total, Edad Total, written as plain HTML rows: the label, then Asalariados, Percepciones por persona, Salarios
and Salario Medio Anual (Spanish number format). The rows are Spain («Total»), the autonomous communities and the
provinces; a community of one province (Madrid, Murcia, La Rioja, Asturias, Cantabria, Illes Balears) appears only as
the community, which is its province. The labels are the AEAT's own («S. C. Tenerife», «Balears,Illes»), matched
through LABELS; a label that is neither there nor a known community of several provinces fails. The AEAT covers the
common tax territory only: Álava, Gipuzkoa, Bizkaia and Navarra have their own treasuries and no row.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from ...core.source import Source, SourceInfo
from .provinces import COMMUNITIES, PROVINCES

EDITION = 2025
BASE = f"https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/Publicaciones/sites/mercado/{EDITION}/"
TABLE_URL = BASE + "jrubikf6fb4ab2f9c046119c10cc76e172d93d91107fb48.html"
TABLE_FILE = f"salarios_provincia_{EDITION}.html"
FORAL = frozenset({"01", "20", "31", "48"})  # Álava, Gipuzkoa, Navarra, Bizkaia: their own tax treasuries
# The AEAT's labels → INE province code (pipeline/sources/es/provinces.py).
LABELS = {
    "Almería": "04", "Cádiz": "11", "Córdoba": "14", "Granada": "18", "Huelva": "21", "Jaén": "23", "Málaga": "29",
    "Sevilla": "41", "Huesca": "22", "Teruel": "44", "Zaragoza": "50", "Asturias, Principado de": "33",
    "Balears,Illes": "07", "Las Palmas": "35", "S. C. Tenerife": "38", "Cantabria": "39", "Ávila": "05",
    "Burgos": "09", "León": "24", "Palencia": "34", "Salamanca": "37", "Segovia": "40", "Soria": "42",
    "Valladolid": "47", "Zamora": "49", "Albacete": "02", "Ciudad Real": "13", "Cuenca": "16", "Guadalajara": "19",
    "Toledo": "45", "Barcelona": "08", "Girona": "17", "Lleida": "25", "Tarragona": "43", "Alicante": "03",
    "Castellón": "12", "Valencia": "46", "Badajoz": "06", "Cáceres": "10", "A Coruña": "15", "Lugo": "27",
    "Ourense": "32", "Pontevedra": "36", "Madrid, Comunidad de": "28", "Murcia, Región de": "30", "Rioja, La": "26",
    "Ceuta": "51", "Melilla": "52",
}
COMMUNITY_LABELS = frozenset(name for name, provs in COMMUNITIES.values() if len(provs) > 1)
LICENSE = ("AEAT reuse without specific conditions, the basic modality of art. 8.1 RD 1495/2011 (AEAT reuse "
           "conditions); cite «Agencia Tributaria»")


class _Rows(HTMLParser):
    """The text of each table cell, row by row."""

    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self.rows[-1].append(re.sub(r"\s+", " ", html.unescape("".join(self._cell))).strip())
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def number(text: str) -> float:
    return float(text.replace(".", "").replace(",", "."))


def parse(page: str) -> dict:
    """The table page → {year, nation: {earners, wages, mean}, provinces: {code: …}}."""
    m = re.search(r"Ejercicio\s+(\d{4})", page)
    if not m:
        raise ValueError("AEAT: no «Ejercicio» on the page")
    p = _Rows()
    p.feed(page)
    rows = [r for r in p.rows if len(r) == 5]
    head = next((r for r in rows if r[1] == "Asalariados"), None)
    if not head or "Salario Medio Anual" not in head[4].replace("  ", " "):
        raise ValueError(f"AEAT: unexpected header {head}")
    out: dict = {"year": int(m[1]), "nation": None, "provinces": {}}
    for label, earners, _, wages, mean in rows[rows.index(head) + 1:]:
        rec = {"earners": int(number(earners)), "wages": number(wages), "mean": int(number(mean))}
        if label == "Total":
            out["nation"] = rec
        elif label in LABELS:
            out["provinces"][LABELS[label]] = rec
        elif label not in COMMUNITY_LABELS:
            raise ValueError(f"AEAT: unknown row {label!r}")
    missing = sorted(set(PROVINCES) - FORAL - set(out["provinces"]))
    if out["nation"] is None or missing:
        raise ValueError(f"AEAT: no Total row or provinces missing {missing}")
    for code, rec in out["provinces"].items():
        if abs(rec["wages"] / rec["earners"] - rec["mean"]) > 1:
            raise ValueError(f"AEAT {code}: Salarios ÷ Asalariados is not the Salario Medio Anual")
    out["provinces"] = dict(sorted(out["provinces"].items()))
    return out


class AeatMercadoTrabajo(Source):
    info = SourceInfo(
        id="aeat_mercado_trabajo",
        title=f"Labour market and pensions in the tax sources, {EDITION} edition: wage earners, wages and mean wage by "
        "province",
        publisher="Agencia Estatal de Administración Tributaria (AEAT)",
        homepage=BASE + "mapa.html",
        license=LICENSE,
        description="Wage earners, total wages and the mean annual wage (wages ÷ wage earners) by province of residence, "
        "from the employers' yearly withholding returns (modelo 190). Everyone paid a wage during the year counts, "
        "also for part of the year or part time, so the mean is lower than that of a full-time job. It covers the "
        "common tax territory: Álava, Gipuzkoa, Bizkaia and Navarra, with their own treasuries, have no figure.",
        used_for=["Mean wage lens"],
    )

    def fetch(self, force=False):
        self.download(TABLE_URL, TABLE_FILE, force=force)

    def process(self):
        out = parse((self.raw_dir / TABLE_FILE).read_text(encoding="utf-8"))
        return {"vintage": f"AEAT, Mercado de trabajo y pensiones en las fuentes tributarias, {out['year']}",
                "_files": [TABLE_FILE], **out}
