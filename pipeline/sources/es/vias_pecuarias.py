"""The Red General de Vías Pecuarias of the Ministerio para la Transición Ecológica (Banco de Datos de la Naturaleza,
2024): every drove road the autonomous communities have sent the Ministry, as lines split by municipality, with its
type, its legal state and the great itinerary (cañada real or group) it belongs to (DECISIONS F170, E462).

The zip holds one shapefile (PolyLineZ in ETRS89 / UTM 30N, a UTF-8 table, 51,939 records) and its data dictionary.
Process streams both from the zip and keeps, per record, its name, type, itinerary and community, its line simplified
(Douglas-Peucker, SIMPLIFY_M) in lon/lat, and its true length from the full geometry. `nm_long` is never summed: it is
each road's length in its whole municipality, repeated on every piece of it, and adds up to about twice the geometry.

`id_cañada` numbers the fifteen itineraries of the data dictionary, except in Castilla y León, where 10 to 13 are the
CR_ID of the Cañada Real de la Plata's own routes in Anexo I of Real Decreto 925/2026 (10 its main route, 11
Valdesamario-La Bañeza, 12 Guijuelo-Los Santos, 13 Valdefuentes de Sangusín-Guijo de Granadilla): their pieces lie in
León, Salamanca and Zamora and are named «Cañada Real de la Plata», and Anexo I takes none of the itineraries 10 to 15
into Castilla y León. `decode` maps them to itinerary 1 and keeps the route as `sub`, and stops the process on any code
that breaks that reading. `cd_rnvp` (the 2024 flag «belongs to the Red Nacional») predates the decree's list and is not
read.

The data dictionary gives the layer's rights as «Público»; MITECO's legal notice puts its content under Ley 37/2007.
"""

from __future__ import annotations

import math
import zipfile
from collections import Counter
from datetime import date

from ...core import dbf, shp
from ...core.fetch import last_modified_day, read_manifest
from ...core.source import Source, SourceInfo
from ...core.utm import utm_to_lonlat
from ..mirta import simplify_line
from .provinces import COMMUNITY_OF

HOMEPAGE = ("https://www.miteco.gob.es/es/biodiversidad/servicios/banco-datos-naturaleza/informacion-disponible/"
            "vias_pecuarias_descargas.html")
ZIP_URL = ("https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/servicios/banco-datos-naturaleza/"
           "vias-pecuarias/RGVP_SHP.zip")
ZIP_FILE = "RGVP_SHP.zip"
ATTRIBUTION = "MITECO, Banco de Datos de la Naturaleza, Red General de Vías Pecuarias (2024)"
FIELDS = ("id_cod_vp", "nb_via", "cd_tipo_vp", "cd_est_vp", "cd_rnvp", "id_cañada", "nm_long", "ds_obs", "fc_clasif",
          "NUT2", "NUT2_NOM", "NUT3", "NUT3_NOM", "PRO_INE", "PRO_N_INE", "Codigo_INE", "NOMBRE", "Shape_Leng")
READ = ["id_cod_vp", "nb_via", "cd_tipo_vp", "id_cañada", "PRO_INE"]
# cd_tipo_vp, the type of art. 4 of Ley 3/1995 (the data dictionary's CD_TIPO_VIA)
TYPES = ("CA", "COR", "VE", "CO", "OV", "LA")  # cañada, cordel, vereda, colada, other lesser roads, associated places
ITINERARIES = range(1, 16)  # id_cañada 1-15; 0 is none
CYL = "07"  # Castilla y León's community code (provinces.COMMUNITY_NAMES)
PLATA = 1  # Cañada Real de la Plata o Zamorana
PLATA_ROUTES = range(10, 14)  # CR_ID 10-13 of RD 925/2026, Anexo I, as id_cañada in Castilla y León
PLATA_PROVINCES = {"24", "37", "49"}  # León, Salamanca, Zamora: where those routes run in Castilla y León
UTM_ZONE = 30  # EPSG:25830
SIMPLIFY_M = 10  # Douglas-Peucker tolerance, metres: under the 25 m the builder samples at


class ViasPecuariasError(ValueError):
    """The layer does not read as expected: a field, a code or the itinerary numbering has changed."""


def decode(code, province: str) -> tuple[int | None, int | None]:
    """(itinerary, Plata route) of an id_cañada in a province (INE code): (None, None) for 0; in Castilla y León, 10-13
    are routes of the Cañada Real de la Plata (1, code)."""
    if code is None or code != int(code) or int(code) not in range(16):
        raise ViasPecuariasError(f"id_cañada {code!r} is not 0-15")
    code = int(code)
    if code == 0:
        return None, None
    if COMMUNITY_OF.get(province) == CYL and code >= min(PLATA_ROUTES):
        if code not in PLATA_ROUTES:
            raise ViasPecuariasError(f"id_cañada {code} in Castilla y León (province {province}): Anexo I takes no "
                                     "itinerary 10-15 there")
        if province not in PLATA_PROVINCES:
            raise ViasPecuariasError(f"id_cañada {code} in province {province}: the Plata's routes 10-13 run in León, "
                                     "Salamanca and Zamora")
        return PLATA, code
    return code, None


def length_m(parts: list[list[tuple[float, float]]]) -> float:
    """Length of UTM lines in metres (the layer's own measure, as its Shape_Leng)."""
    return sum(math.dist(a, b) for pts in parts for a, b in zip(pts, pts[1:]))


def lonlat_parts(parts: list[list[tuple[float, float]]], tol: float = SIMPLIFY_M) -> list[list[list[float]]]:
    """UTM 30N parts → simplified lon/lat parts (5 decimals, about a metre); parts of one point are dropped."""
    out = []
    for pts in parts:
        if len(pts) < 2:
            continue
        line = [utm_to_lonlat(x, y, UTM_ZONE) for x, y in simplify_line(pts, tol)]
        out.append([[round(lon, 5), round(lat, 5)] for lon, lat in line])
    return out


def roads(rows: list[dict], shapes: list) -> tuple[list[dict], Counter]:
    """The records with a line: [{id, name, type, itinerary, sub, province, community, m, line}] in the layer's order,
    and a tally of what was left out."""
    if len(rows) != len(shapes):
        raise ViasPecuariasError(f"{len(rows)} rows and {len(shapes)} shapes")
    out, tally = [], Counter()
    for r, parts in zip(rows, shapes):
        if r["cd_tipo_vp"] not in TYPES:
            raise ViasPecuariasError(f"{r['id_cod_vp']}: unknown cd_tipo_vp {r['cd_tipo_vp']!r}")
        province = f"{int(r['PRO_INE']):02d}"
        if province not in COMMUNITY_OF:
            raise ViasPecuariasError(f"{r['id_cod_vp']}: unknown province {province}")
        itinerary, sub = decode(r["id_cañada"], province)
        m = length_m(parts or [])
        line = lonlat_parts(parts or [])
        if not line or m == 0:
            tally["no_line"] += 1
            continue
        tally["plata_routes"] += sub is not None
        out.append({"id": r["id_cod_vp"], "name": r["nb_via"], "type": r["cd_tipo_vp"], "itinerary": itinerary,
                    "sub": sub, "province": province, "community": COMMUNITY_OF[province], "m": round(m, 1),
                    "line": line})
    return out, tally


def km_by(records: list[dict], key: str) -> dict[str, float]:
    tot = Counter()
    for r in records:
        tot[str(r[key])] += r["m"] / 1000
    return {k: round(v, 1) for k, v in sorted(tot.items())}


class MitecoViasPecuarias(Source):
    info = SourceInfo(
        id="miteco_vias_pecuarias",
        title="Red General de Vías Pecuarias (drove roads) of Spain, 2024",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO): Banco de Datos de la "
        "Naturaleza, from the autonomous communities' data",
        homepage=HOMEPAGE,
        license="Public-sector information, reusable citing the source (Ley 37/2007)",
        description="The drove roads (vías pecuarias) the autonomous communities have sent the Ministry, as lines "
        "split by municipality, with their name, their type under art. 4 of Ley 3/1995 (cañada, cordel, vereda, "
        "colada and others), their legal state and the great itinerary (cañada real or group) a piece belongs to. "
        "Only eleven communities are in it: Galicia, Asturias, Cantabria, the Basque Country, the Balearic and Canary "
        "Islands, Ceuta and Melilla have no roads in the layer, or slivers at a border, and of Zamora, Barcelona, Girona "
        "and Lleida it has almost nothing. Some communities did not tag the itinerary on every piece.",
        used_for=["Drove roads lens and royal drove roads map layer", "Unciv mod: roads on the royal drove roads"],
    )

    def fetch(self, force=False):
        self.download(ZIP_URL, ZIP_FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / ZIP_FILE) as z:
            names = z.namelist()
            base = next((n[:-4] for n in names if n.endswith(".shp")), None)
            if base is None or base + ".dbf" not in names:
                raise ViasPecuariasError(f"{ZIP_FILE}: no shapefile with its table in {names}")
            encoding = z.read(base + ".cpg").decode("ascii").strip() if base + ".cpg" in names else "utf-8"
            with z.open(base + ".dbf") as f:
                fields = tuple(name for name, *_ in dbf.fields_of(f, encoding)[2])
            if fields != FIELDS:
                raise ViasPecuariasError(f"{base}.dbf: fields {fields}, expected {FIELDS}")
            with z.open(base + ".dbf") as f:
                rows = list(dbf.records(f, READ, encoding=encoding))
            with z.open(base + ".shp") as f:
                shapes = list(shp.polylines(f))
            layer_date = date(*z.getinfo(base + ".shp").date_time[:3]).isoformat()
        records, tally = roads(rows, shapes)
        km = sum(r["m"] for r in records) / 1000
        print(f"    {len(records)} pieces, {km:,.0f} km of geometry; {tally['no_line']} without a line; "
              f"{tally['plata_routes']} pieces of the Plata's routes 10-13 in Castilla y León read as itinerary 1")
        updated = last_modified_day(read_manifest(self.id).get(ZIP_FILE, {}))
        return {"vintage": f"MITECO, Red General de Vías Pecuarias ({layer_date})", "_files": [ZIP_FILE],
                "layer_date": layer_date, "updated": updated, "attribution": ATTRIBUTION,
                "totals": {"km": round(km, 1), "by_community": km_by(records, "community"),
                           "by_type": km_by(records, "type"),
                           "by_itinerary": km_by([r for r in records if r["itinerary"]], "itinerary")},
                "roads": records}
