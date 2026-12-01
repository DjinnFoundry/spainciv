"""Declared releases to air per industrial complex: PRTR-España (Registro Estatal de Emisiones y Fuentes
Contaminantes, MITECO), the 2024 reporting year.

* **Emissions** (`PRTR_Espana_MITECO_emisiones2024.zip`, one XML): `ArrayOfEmisiones/Emision`, one row per complex,
  pollutant and receiving medium, with the yearly amount in kg (`CantidadTotalkgporaño`) and how it was obtained
  (`Metodo`: M measured, C calculated, E estimated). Kept: the rows released to air (`MedioReceptor` "Aire") of the six
  pollutants of POLLUTANTS.
* **Complexes** (`PRTR_Espana_MITECO_Complejos.zip`, one XML): `ArrayOfComplejo/Complejo`, the inventory of every
  complex ever registered: name, activity (`CodPRTRDEI`, whose first number is the E-PRTR sector 1-9), address,
  postal code, municipality and province. It has no coordinates. `EmpresaMatriz` is never read.
* **Positions** (gis.aspx, PRTR-España's "Búsqueda geográfica" page): one `markerData.push({lat, lng, icon, popup})`
  line per complex, its popup the name, the address and "postal code province". The marker's id (`Id_Complejo`) is
  internal, not `CodigoPRTR`, so a complex is matched by its folded name and postal code; when several markers share
  them, the one whose address folds to the complex's address; when several are still left and all lie within TIE_KM of
  each other, the first (one place for the map). A complex with no marker, or with several equally good further apart,
  is unplaced: it counts in the totals but has no place on the map (DECISIONS F119, E293). Markers outside Spain's box
  are dropped (one is written in UTM metres).
* **Province**: by the complex's `Provincia` name, never the postal code (a complex of Lleida has a 08 postal code).

`process` fails on a year other than YEAR, a row without one of its tags, a marker line of another shape, fewer markers
or complexes than the minimums, a repeated (complex, pollutant) air row, or more unplaced complexes or CO2 than the
limits: a republished file that changes must be looked at, never half read.
"""

from __future__ import annotations

import html
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from ...core.fetch import read_manifest
from ...core.geo import flat_km
from ...core.source import Source, SourceInfo
from .provinces import PROVINCES, fold_name

SITE = "https://prtr-es.miteco.gob.es"
PAGE = f"{SITE}/informes/descargasEmisiones.aspx"
YEAR = 2024
EMISSIONS_URL = f"{SITE}/informes/descargas/PRTR_Espana_MITECO_emisiones{YEAR}.zip"
EMISSIONS_FILE = f"emisiones{YEAR}.zip"
EMISSIONS_XML = f"PRTR_Espana_MITECO_Emisiones{YEAR}.xml"
COMPLEXES_URL = f"{SITE}/informes/descargas/PRTR_Espana_MITECO_Complejos.zip"
COMPLEXES_FILE = "complejos.zip"
COMPLEXES_XML = "PRTR_Espana_MITECO_Complejos.xml"
GIS_URL = f"{SITE}/informes/gis.aspx"
GIS_FILE = "gis.html"
LIST_FILE = "descargasEmisiones.html"  # the download page: is there a newer year?

# The source's pollutant label → our key.
POLLUTANTS = {
    "Dióxido de carbono (CO2)": "co2", "Óxidos de nitrógeno (NOx/NO2)": "nox", "Óxidos de azufre (SOx/SO2)": "sox",
    "Partículas (PM10)": "pm10", "Amoniaco (NH3)": "nh3", "Metano (CH4)": "ch4",
}
METHODS = ("M", "C", "E")
AIR = "Aire"
EMISSION_TAGS = ("CodigoPRTR", "NombreDelComplejo", "AnyoReferencia", "Contaminante", "CantidadTotalkgporaño",
                 "MedioReceptor", "Metodo")
COMPLEX_TAGS = ("CodigoPRTR", "NombreDelComplejo", "CodPRTRDEI", "Direccion", "CodPostal", "Municipio", "Provincia")
MIN_MARKERS, MIN_COMPLEXES = 8000, 6000
MAX_UNPLACED, MAX_UNPLACED_CO2 = 25, 0.005  # complexes; share of the declared CO2
TIE_KM = 1.0  # equally good markers closer than this to each other are one place: the first is taken
BOX = (27.0, 44.5, -18.5, 4.6)  # lat min, lat max, lon min, lon max: Spain with the Canaries
MARKER = re.compile(
    r'^markerData\.push\(\{lat: (-?[\d.]+), lng: (-?[\d.]+), icon: (\d+), popup: '
    r'"<a href=\'/Informes/fichacomplejo\.aspx\?Id_Complejo=(\d+)\'><b>(.*)</b><br>(.*)<br>(\S*) (.*)</a>"\}\);$')
# Province names PRTR-España writes in Castilian where INE writes the co-official name.
PROVINCE_ALIASES = {"guipuzcoa": "20", "vizcaya": "48"}


def fold(text: str | None) -> str:
    """A name or an address as the join compares it: HTML entities read, accents dropped, upper case, & as Y, and only
    letters and digits kept ('Miquel y Costas &amp; Miquel' → 'MIQUELYCOSTASYMIQUEL')."""
    t = unicodedata.normalize("NFKD", html.unescape(text or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]", "", t.replace("&", "Y"))


def postal(text: str | None) -> str:
    t = (text or "").strip()
    return t.zfill(5) if t.isdigit() else t


def _words(name: str) -> frozenset[str]:
    return frozenset(w for w in re.split(r"[^a-z]+", fold_name(name)) if w)


# Each province answers to the words of its INE name or of either side of a co-official pair ('Araba/Álava').
_PROVINCE_KEYS = {_words(form): code for code, (_, name) in PROVINCES.items() for form in [name, *name.split("/")]}


def province_code(name: str) -> str:
    """'Coruña (A)' → '15', 'Alava' → '01', 'Balears (Illes)' → '07', 'Vizcaya' → '48': the INE province with the same
    words in its name (any order and punctuation; one side of a co-official pair is enough), or an alias. Anything
    else raises."""
    key = fold_name(name).strip()
    if key in PROVINCE_ALIASES:
        return PROVINCE_ALIASES[key]
    code = _PROVINCE_KEYS.get(_words(name))
    if code is None:
        raise ValueError(f"province {name!r} is not one of INE's")
    return code


def _text(el: ET.Element, tag: str, what: str) -> str:
    child = el.find(tag)
    if child is None:
        raise ValueError(f"{what}: a row without <{tag}>")
    return (child.text or "").strip()


def _root(path: Path, member: str) -> ET.Element:
    """The XML `member` of a zip (its case as the publisher happens to write it)."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower() == member.lower()]
        if len(names) != 1:
            raise ValueError(f"{path.name}: no {member} in {z.namelist()}")
        with z.open(names[0]) as f:
            return ET.parse(f).getroot()


def emissions(root: ET.Element, year: int = YEAR) -> dict[str, dict[str, list]]:
    """{CodigoPRTR: {pollutant: [kg, method]}} for the air rows of POLLUTANTS."""
    out: dict[str, dict[str, list]] = {}
    for row in root.iter("Emision"):
        v = {tag: _text(row, tag, "emissions") for tag in EMISSION_TAGS}
        if v["AnyoReferencia"] != str(year):
            raise ValueError(f"emissions: complex {v['CodigoPRTR']} reports year {v['AnyoReferencia']}, not {year}")
        p = POLLUTANTS.get(v["Contaminante"])
        if v["MedioReceptor"] != AIR or p is None:
            continue
        if v["Metodo"] not in METHODS:
            raise ValueError(f"emissions: complex {v['CodigoPRTR']} {p} has method {v['Metodo']!r}")
        mine = out.setdefault(v["CodigoPRTR"], {})
        if p in mine:
            raise ValueError(f"emissions: complex {v['CodigoPRTR']} has two {p} rows to air")
        mine[p] = [float(v["CantidadTotalkgporaño"]), v["Metodo"]]
    return out


def complexes(root: ET.Element, codes) -> dict[str, dict]:
    """{CodigoPRTR: complex} for the complexes `codes` (those with releases to air) from the inventory: name, sector
    (1-9), activity, address, postal code, municipality, province (INE code). Other rows are not read: some old ones
    carry template text ('%%CodPRTRDEI%%')."""
    out, codes = {}, set(codes)
    for row in root.iter("Complejo"):
        if _text(row, "CodigoPRTR", "complexes") not in codes:
            continue
        v = {tag: _text(row, tag, "complexes") for tag in COMPLEX_TAGS}
        activity = v["CodPRTRDEI"].split()[0] if v["CodPRTRDEI"] else ""
        sector = activity.split(".")[0]
        if not sector.isdigit() or not 1 <= int(sector) <= 9:
            raise ValueError(f"complexes: {v['CodigoPRTR']} has activity {v['CodPRTRDEI']!r}, not an E-PRTR one")
        out[v["CodigoPRTR"]] = {"name": v["NombreDelComplejo"], "sector": sector, "activity": activity,
                                "address": v["Direccion"], "postal": postal(v["CodPostal"]),
                                "municipality": v["Municipio"], "province": province_code(v["Provincia"])}
    return out


def markers(page: str) -> list[dict]:
    """The map page's markers inside Spain's box: {id, lat, lon, sector, name, address, postal}. A markerData line of
    another shape raises; a marker outside the box (one is in UTM metres) is dropped."""
    out = []
    for line in page.splitlines():
        line = line.strip()
        if not line.startswith("markerData.push("):
            continue
        m = MARKER.match(line)
        if not m:
            raise ValueError(f"{GIS_FILE}: marker line of another shape: {line[:160]}")
        lat, lon = float(m[1]), float(m[2])
        if not (BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]):
            continue
        out.append({"id": m[4], "lat": round(lat, 5), "lon": round(lon, 5), "sector": m[3],
                    "name": html.unescape(m[5]), "address": html.unescape(m[6]), "postal": postal(m[7])})
    return out


def join(cx: dict[str, dict], codes, marks: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """({code: marker}, [unplaced codes]) for the complexes `codes`: the marker of the same folded name and postal code;
    of several, the one whose address folds to the complex's; of several still, the first when they all lie within
    TIE_KM of each other. None, or several equally good further apart: unplaced."""
    by_key: dict[tuple, list[dict]] = {}
    for m in marks:
        by_key.setdefault((fold(m["name"]), m["postal"]), []).append(m)
    placed, unplaced = {}, []
    for code in sorted(codes, key=int):
        c = cx[code]
        found = by_key.get((fold(c["name"]), c["postal"]), [])
        if len(found) > 1:
            found = [m for m in found if fold(m["address"]) == fold(c["address"])]
        if len(found) > 1 and all(flat_km((a["lon"], a["lat"]), (b["lon"], b["lat"])) <= TIE_KM
                                  for a in found for b in found):
            found = found[:1]
        if len(found) == 1:
            placed[code] = found[0]
        else:
            unplaced.append(code)
    return placed, unplaced


def tonnes(kg: float) -> float:
    """kg → tonnes, 4 significant figures (an amount under 1 kg keeps its digits: it shows in grams, or '< 1 g')."""
    t = kg / 1000
    return float(f"{t:.4g}")


def assemble(em: dict, cx: dict, marks: list[dict]) -> dict:
    """The interim document: placed facilities, unplaced complexes and the national totals (both counted). Raises on
    the limits of the module docstring."""
    if len(marks) < MIN_MARKERS:
        raise ValueError(f"{GIS_FILE}: {len(marks)} markers in Spain (at least {MIN_MARKERS})")
    if len(em) < MIN_COMPLEXES:
        raise ValueError(f"emissions: {len(em)} complexes with releases to air (at least {MIN_COMPLEXES})")
    if missing := sorted(set(em) - set(cx), key=int):
        raise ValueError(f"emissions: complexes missing from the inventory: {missing[:10]}")
    placed, unplaced = join(cx, em, marks)
    totals = {p: {"t": 0.0, "facilities": 0} for p in POLLUTANTS.values()}
    for r in em.values():
        for p, (kg, _) in r.items():
            totals[p]["t"] += kg / 1000
            totals[p]["facilities"] += 1
    lost_co2 = sum(em[c].get("co2", [0])[0] for c in unplaced) / 1000
    if len(unplaced) > MAX_UNPLACED or lost_co2 > MAX_UNPLACED_CO2 * totals["co2"]["t"]:
        raise ValueError(f"{len(unplaced)} complexes unplaced (at most {MAX_UNPLACED}) holding {lost_co2:,.0f} t of CO2 "
                         f"(at most {MAX_UNPLACED_CO2:.1%} of {totals['co2']['t']:,.0f} t): {unplaced[:10]}")

    def entry(code):
        c = cx[code]
        return {"code": code, "name": c["name"], "sector": c["sector"], "activity": c["activity"],
                "municipality": c["municipality"], "province": c["province"],
                "r": {p: [tonnes(kg), m] for p, (kg, m) in sorted(em[code].items())}}

    facilities = [{**entry(code), "lat": placed[code]["lat"], "lon": placed[code]["lon"]} for code in sorted(placed, key=int)]
    return {"facilities": facilities, "unplaced": [entry(code) for code in unplaced],
            "totals": {p: {"t": round(v["t"], 1), "facilities": v["facilities"]} for p, v in totals.items()},
            "unplaced_co2_t": round(lost_co2, 1)}


def vintage_of(retrieved: date) -> str:
    """'PRTR-España 2024; files of 1 December 2026': the files are regenerated every day, so the vintage names the day
    they were downloaded (texts_es.vintage puts it into Spanish; Python never sets the C locale's month names
    otherwise)."""
    return f"PRTR-España {YEAR}; files of {retrieved.day} {retrieved:%B %Y}"


def newer_year(page: str, year: int = YEAR) -> bool:
    """True when the download page links the next year's emissions file."""
    return f"emisiones{year + 1}.zip" in page


class Prtr(Source):
    info = SourceInfo(
        id="miteco_prtr",
        title=f"PRTR-España {YEAR}: releases to air declared by each industrial complex",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO), Registro Estatal de "
        "Emisiones y Fuentes Contaminantes (PRTR-España)",
        homepage=PAGE,
        license="Public-sector information: may be used in part or in full citing its origin (PRTR-España legal "
        "notice; Ley 37/2007); MITECO does not endorse this map",
        description="Spain's register of releases and transfers of pollutants (Regulation (EC) 166/2006, RD 508/2007): "
        "every complex of the activities of Annex I above their capacity thresholds declares each year what it "
        "released, and the regions validate it. Used: the releases to air of CO2, NOx, SOx, PM10, NH3 and CH4 in "
        f"{YEAR} with how each was obtained (measured, calculated, estimated), the inventory of complexes (name, "
        "activity, municipality, province) and the positions of PRTR-España's map page, matched by name and postal "
        "code.",
        used_for=["Chimney lenses (CO2, NOx, SOx, PM10, NH3, CH4): declared tonnes per hex, the complexes on the map "
                  "and the chimneys panel"],
    )

    def fetch(self, force=False):
        self.download(EMISSIONS_URL, EMISSIONS_FILE, force=force, expect_binary=True)
        self.download(COMPLEXES_URL, COMPLEXES_FILE, force=force, expect_binary=True)
        self.download(GIS_URL, GIS_FILE, force=force)
        self.download(PAGE, LIST_FILE, force=force)

    def process(self):
        em = emissions(_root(self.raw_dir / EMISSIONS_FILE, EMISSIONS_XML))
        cx = complexes(_root(self.raw_dir / COMPLEXES_FILE, COMPLEXES_XML), em)
        marks = markers((self.raw_dir / GIS_FILE).read_text(encoding="utf-8"))
        doc = assemble(em, cx, marks)
        if newer_year((self.raw_dir / LIST_FILE).read_text(encoding="utf-8", errors="replace")):
            print(f"    NOTE: the download page lists emisiones{YEAR + 1}.zip; YEAR is still {YEAR}")
        print(f"    {len(marks)} markers; {len(em)} complexes with releases to air, {len(doc['facilities'])} placed, "
              f"{len(doc['unplaced'])} unplaced ({doc['unplaced_co2_t']:,.0f} t CO2): "
              + ", ".join(f"{p} {v['facilities']}" for p, v in doc["totals"].items()))
        return {"vintage": vintage_of(date.fromisoformat(read_manifest(self.id)[EMISSIONS_FILE]["retrieved"][:10])),
                "_files": [EMISSIONS_FILE, COMPLEXES_FILE, GIS_FILE], "year": YEAR, **doc}
