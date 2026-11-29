"""Urban and rustic cadastral statistics by municipality (Dirección General del Catastro, "Datos municipios").

The Catastro publishes, once a year, one workbook for urban property and one for rustic property with a row per
municipality of the common regime, keyed by its INE code, as of 31 December of the year before (AREF). The urban one
gives the year of the municipality's last valuation, the year its values took effect (ULT_REVISION), its urban properties (UURBANAS), their
cadastral value (V_CATASTRAL = V_SUELO + V_CONSTRUCCION, in euros), the urban land area (SUPERF_URB, m²), the urban
parcels and, by use, properties and value (UU_x, V_CAT_x; V_CAT_x is blank when a use has fewer than 3 properties).
The rustic one gives the rustic area (SUPERFICIE_HA_RUS, ha) and its cadastral value (VALOR_MILES_RUS, thousands of
euros). Field definitions: documentos/estadisticas/DetalleCampos.pdf.

Álava, Gipuzkoa, Bizkaia and Navarra are not in either file: they keep their own cadastres (foral regime), outside
the scope of the Texto Refundido de la Ley del Catastro Inmobiliario. Two Galician mergers are still listed under the
old codes (MERGED); their additive fields are summed into the new code.

The server's TLS chain is FNMT's "AC SERVIDORES SEGUROS TIPO2 G2", which the system bundle does not verify
(tls.FNMT_SERVIDORES_SEGUROS).
"""

from __future__ import annotations

from ...core.source import Source, SourceInfo
from ...core.xls import sheets
from .provinces import PROVINCES
from .tls import FNMT_SERVIDORES_SEGUROS

YEAR = 2026  # the edition (AREF); bump it with a new fetch when the Catastro publishes the next one
URL = "https://www.catastro.hacienda.gob.es/documentos/estadisticas/{kind}{year}.xls"
PAGE = "https://www.catastro.hacienda.gob.es/es-ES/estadisticas_7.html"
KINDS = ("URBANA", "RUSTICA")

# New INE code → the old codes the Catastro still lists it under (Oza-Cesuras, 2013, and Cerdedo-Cotobade, 2016).
MERGED = {"15902": ("15026", "15063"), "36902": ("36011", "36012")}
FORAL_PROVINCES = ("01", "20", "31", "48")  # Álava, Gipuzkoa, Navarra, Bizkaia

# Interim field ← workbook column; the euros and m² are as published, the rustic value is in thousands of euros.
URBAN = {"units": "UURBANAS", "value": "V_CATASTRAL", "land_value": "V_SUELO", "building_value": "V_CONSTRUCCION",
         "urban_m2": "SUPERF_URB", "parcels": "PARCELAS_URB", "residential_units": "UU_RES",
         "residential_value": "V_CAT_RES"}
RUSTIC = {"rustic_ha": "SUPERFICIE_HA_RUS", "rustic_value": "VALOR_MILES_RUS"}
RUSTIC_SCALE = {"rustic_value": 1000}  # thousands of euros → euros
FIELDS = ("revision", *URBAN, *RUSTIC)


def file_name(kind: str, year: int = YEAR) -> str:
    return f"{kind}{year}.xls"


def _num(cell: str | None) -> float | None:
    return None if cell is None or not str(cell).strip() else float(cell)


def table(rows: list[list[str | None]]) -> list[dict[str, str | None]]:
    """The sheet's rows as dicts by the header row (the first row with AREF in it)."""
    start = next(i for i, r in enumerate(rows) if r and "AREF" in r)
    head = [str(h).strip() if h else "" for h in rows[start]]
    return [dict(zip(head, r)) for r in rows[start + 1:] if r and any(c not in (None, "") for c in r)]


def ine_code(row: dict) -> str:
    """The five-digit INE municipality code (COD_INE_MUNI, which starts with its province's COD_INE_PROV)."""
    code, prov = str(row["COD_INE_MUNI"]).strip().zfill(5), str(row["COD_INE_PROV"]).strip().zfill(2)
    if len(code) != 5 or code[:2] != prov:
        raise RuntimeError(f"municipality code {code!r} is not in province {prov!r}")
    return code


def parse(urban: list[dict], rustic: list[dict], year: int = YEAR) -> dict:
    """{ine: record} of both files, merged codes folded (additive fields summed, revision null), with checks: every
    row is of `year`, no foral province appears and every other province has rows in both files."""
    out: dict[str, dict] = {}
    for rows, columns, label in ((urban, URBAN, "URBANA"), (rustic, RUSTIC, "RUSTICA")):
        seen = set()
        for row in rows:
            if int(float(row["AREF"])) != year:
                raise RuntimeError(f"{label}: AREF {row['AREF']} in a {year} file")
            code = ine_code(row)
            if code[:2] in FORAL_PROVINCES:
                raise RuntimeError(f"{label}: foral municipality {code} listed; the foral rule no longer holds")
            seen.add(code[:2])
            rec = out.setdefault(code, dict.fromkeys(FIELDS))
            if label == "URBANA":
                rev = _num(row.get("ULT_REVISION"))
                rec["revision"] = int(rev) if rev else None
            for field, col in columns.items():
                v = _num(row.get(col))
                rec[field] = None if v is None else v * RUSTIC_SCALE.get(field, 1)
        missing = set(PROVINCES) - set(FORAL_PROVINCES) - seen
        if missing:
            raise RuntimeError(f"{label}: no rows for provinces {sorted(missing)}")
    for new, parts in MERGED.items():
        if not all(p in out for p in parts):
            continue  # the Catastro has caught up with the merger
        old = [out.pop(p) for p in parts]
        out[new] = {f: None if f == "revision" or any(o[f] is None for o in old) else sum(o[f] for o in old)
                    for f in FIELDS}
    return {c: {f: (round(v, 2) if isinstance(v, float) else v) for f, v in r.items()} for c, r in sorted(out.items())}


class CatastroMunicipios(Source):
    info = SourceInfo(
        id="catastro_municipios",
        title=f"Cadastral statistics by municipality, urban and rustic, {YEAR} (Dirección General del Catastro)",
        publisher="Dirección General del Catastro (Ministerio de Hacienda)",
        homepage=PAGE,
        license="Reproduction of the Portal's contents permitted, in whole or in part, citing its origin expressly "
        "(Catastro, aviso legal)",
        description="Per municipality of the common regime: year of the last valuation, urban properties, "
        "cadastral value (land and buildings), urban land area, and rustic area and value, as of 31 December of the "
        "year before. The foral territories (Álava, Gipuzkoa, Bizkaia, Navarra) keep their own cadastres and are not "
        "included.",
        used_for=["Land value, age of the cadastral valuation and rustic land value lenses", "Prosperity advisor"],
    )

    def fetch(self, force=False):
        for kind in KINDS:
            self.download(URL.format(kind=kind, year=YEAR), file_name(kind), force=force, expect_binary=True,
                          cafile=FNMT_SERVIDORES_SEGUROS)

    def process(self):
        urban, rustic = (table(next(iter(sheets(self.raw_dir / file_name(k)).values()))) for k in KINDS)
        return {"vintage": f"Catastro, estadística municipal {YEAR} (31 de diciembre de {YEAR - 1})",
                "_files": [file_name(k) for k in KINDS],
                "year": YEAR, "reference": f"31 de diciembre de {YEAR - 1}",
                "municipalities": parse(urban, rustic), "merged": MERGED, "foral": list(FORAL_PROVINCES)}
