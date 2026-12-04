"""The IGN's earthquake catalogue (Catálogo de terremotos): the earthquakes of intensity VII or more around Spain since
1370, for the earthquake dots and lists of the panel «¿Aguanta tu casa?» (pipeline/build/spain_sismo.py; DECISIONS
F236, E574).

* **Download**: the catalogue's search form (HOMEPAGE) is a Liferay portlet that answers a multipart/form-data POST to
  SEARCH_URL with a CSV attachment; a urlencoded POST or a GET returns an empty file. No cookie is needed. QUERY is the
  search: intensity between MIN_INTENSITY and XII, no magnitude or depth filter, the box lat 26..45, lon −20..6,
  from 01/01/1370 to the day of the download. The manifest keeps the fields sent.
* **Format**: `;`-separated, fields padded with spaces: event, date dd/mm/yyyy, time, latitude, longitude, depth (km),
  intensity, magnitude, magnitude type, place. The body is UTF-8 but the header has a broken character, so columns
  are read by position. Intensities are Roman numerals with ranges (VII-VIII); a range counts as its midpoint (int_n,
  only to sort). Anything else fails. Event ids are kept as text: recent ones are codes such as «es1704zqwmq». The magnitude is empty for most historical rows; its type is the IGN's code
  (MAGNITUDE_TYPES_URL explains them), kept as written; a code MAG_TYPES lacks fails.
* The earthquakes before 1370 are in a separate PDF (BEFORE_1370_URL) and are not read.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date

from ...core.fetch import read_manifest
from ...core.source import Source, SourceInfo
from .aemet_normales import MONTHS
from .ign_peligrosidad import LICENSE
from .tls import HARICA_ROOT

HOMEPAGE = "https://www.ign.es/web/ign/portal/sis-catalogo-terremotos"
PORTLET = "IGNSISCatalogoTerremotos_WAR_IGNSISCatalogoTerremotosportlet"
SEARCH_URL = (f"{HOMEPAGE}?p_p_id={PORTLET}&p_p_lifecycle=2&p_p_state=normal&p_p_mode=view"
              f"&p_p_cacheability=cacheLevelPage&p_p_col_id=column-1&p_p_col_count=1"
              f"&_{PORTLET}_jspPage=%2Fjsp%2Fterremoto.jsp")
DOI = "https://doi.org/10.7419/162.03.2022"
INTENSITY_URL = "https://www.ign.es/web/ign/portal/sis-escala-intensidad"
MAGNITUDE_TYPES_URL = "https://www.ign.es/web/ign/portal/sis-tipo-magnitud"
BEFORE_1370_URL = "https://www.ign.es/web/resources/docs/IGNCnig/SIS-Catalogo-Anterior-1370.pdf"
FILE = "catalogo_int7.csv"
MIN_INTENSITY = 7
FIRST_YEAR = 1370
BOX = {"latMin": "26", "latMax": "45", "longMin": "-20", "longMax": "6"}
# The IGN's magnitude types by code (MAGNITUDE_TYPES_URL, «Descripción del tipo de Magnitud»): the short label and
# whether the value is an estimate of Mw from another measure. The document has no type 14.
MAG_TYPES: dict[str, tuple[str, bool]] = {
    "1": ("MD", False),  # duration magnitude, Mezcua and Martínez Solares (1983), 1923-1961
    "2": ("mbLg", False),  # Lg amplitude, Mezcua and Martínez Solares (1983), 1962 to March 2002
    "3": ("mb", False),  # body waves, Veith and Clawson (1972), from 1998
    "4": ("mbLg", False),  # Lg amplitude, López (2008), from March 2002
    "5": ("Mw", False),  # moment magnitude, Hanks and Kanamori (1979)
    "6": ("Mw", True),  # Mw from mb (V-C), Cabañas et al. (2015)
    "7": ("MLv", False),  # local magnitude, vertical components
    "8": ("mb", False),  # body waves, Gutenberg and Richter (1956)
    "9": ("mB", False),  # broadband body waves, Bormann and Saul (2008)
    "10": ("Mwp", False),  # P waves, Tsuboi et al. (1995)
    "11": ("Mw", True),  # Mw from mB, Bormann and Saul (2008)
    "12": ("Mw", True),  # Mw from Mwp, Whitmore et al. (2002)
    "13": ("Mw", True),  # Mw in the Canaries, Rueda et al. (2020)
    "15": ("Mt", False),  # tsunami magnitude, Abe (1981), close to Mw
}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}


def query(today: date) -> dict[str, str]:
    """The search's fields, unprefixed: intensity MIN_INTENSITY to XII in BOX from 1370 to `today`, as CSV."""
    return {"fases": "no", "selIntensidad": "Y", "selMagnitud": "N", "selProf": "N", **BOX,
            "startDate": f"01/01/{FIRST_YEAR}", "endDate": today.strftime("%d/%m/%Y"), "intMin": str(MIN_INTENSITY),
            "intMax": "12", "magMin": "", "magMax": "", "cond": "", "profMin": "", "profMax": "", "tipoDescarga": "csv"}


def form(fields: dict[str, str]) -> dict[str, str]:
    """The fields with the portlet's namespace, as the form posts them."""
    return {f"_{PORTLET}_{k}": v for k, v in fields.items()}


def intensity(text: str) -> float:
    """'VII' → 7, 'VIII-IX' → 8.5; anything but a Roman numeral or a range of two consecutive ones fails."""
    parts = text.strip().split("-")
    if not 1 <= len(parts) <= 2 or any(p not in ROMAN for p in parts):
        raise ValueError(f"not an intensity: {text!r}")
    values = [ROMAN[p] for p in parts]
    if len(values) == 2 and values[1] != values[0] + 1:
        raise ValueError(f"not an intensity range: {text!r}")
    return sum(values) / len(values)


def _num(text: str) -> float | None:
    t = text.strip()
    return float(t) if t else None


def parse(text: str) -> list[dict]:
    """The catalogue's rows (header skipped, by position) as events."""
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    out = []
    for row in rows[1:]:
        if not row or not row[0].strip():
            continue
        if len(row) < 10:
            raise ValueError(f"short catalogue row: {row!r}")
        ev, day, time_, lat, lon, depth, inten, mag, mag_type, place = (c.strip() for c in row[:10])
        m = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", day)
        if not m:
            raise ValueError(f"event {ev}: not a date {day!r}")
        if mag_type and mag_type not in MAG_TYPES:
            raise ValueError(f"event {ev}: unknown magnitude type {mag_type!r} (see {MAGNITUDE_TYPES_URL})")
        out.append({"id": ev, "date": f"{m[3]}-{m[2]}-{m[1]}", "time": time_ or None, "lat": float(lat),
                    "lon": float(lon), "depth": _num(depth), "int": inten, "int_n": intensity(inten),
                    "mag": _num(mag), "mag_type": mag_type or None, "place": place})
    return out


class IgnTerremotos(Source):
    info = SourceInfo(
        id="ign_terremotos",
        title="IGN earthquake catalogue: earthquakes of intensity VII or more since 1370",
        publisher="Instituto Geográfico Nacional (IGN)",
        homepage=HOMEPAGE,
        license=LICENSE,
        description="The IGN's catalogue of earthquakes in and around the Iberian Peninsula, the Canaries and North "
        "Africa, searched for an intensity of VII or more from 1370 (date, epicentre, intensity, magnitude when "
        "measured or estimated, and place as the catalogue writes it), cited with the IGN's DOI 10.7419/162.03.2022. "
        "The earthquakes before 1370 are in a separate document and are not used.",
        used_for=["«¿Aguanta tu casa?» panel: earthquakes of intensity VII or more"],
    )

    def fetch(self, force=False):
        self.download(SEARCH_URL, FILE, force=force, cafile=HARICA_ROOT, form=form(query(date.today())))

    def process(self):
        raw = (self.raw_dir / FILE).read_bytes()
        events = parse(raw.decode("utf-8-sig"))  # the header's broken letter is a U+FFFD already in the bytes
        if not events:
            raise RuntimeError(f"{self.id}: {FILE} has no events (the form may have changed)")
        entry = read_manifest(self.id).get(FILE)
        if not entry or not entry.get("retrieved"):
            raise RuntimeError(f"{self.id}: the manifest has no entry for {FILE}, so the day of the search is unknown; "
                               f"run: fetch {self.id} --country es --force")
        prefix = f"_{PORTLET}_"
        sent = {k.removeprefix(prefix): v for k, v in entry.get("form", {}).items()}
        retrieved = entry["retrieved"][:10]
        d = date.fromisoformat(retrieved)
        return {
            "vintage": f"IGN, Catálogo de terremotos, {d.day} de {MONTHS[d.month - 1]} de {d.year}",
            "_files": [FILE],
            "retrieved": retrieved,
            "query": sent,
            "rows": len(events),
            "events": sorted(events, key=lambda e: (e["date"], e["time"] or "")),
        }
