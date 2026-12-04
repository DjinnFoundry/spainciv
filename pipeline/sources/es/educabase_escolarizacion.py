"""Net enrolment rates of children aged 0 to 2, by autonomous community and school year: the Ministry of Education's
Estadística de las Enseñanzas no universitarias, as published in its EducaJaxiPx tables (DECISIONS F234-F235).

The INEE's page for indicator E2.1 of the Sistema estatal de indicadores de la educación (HOMEPAGE) links «Acceso a los
datos del indicador» to these tables; each is also listed on datos.gob.es (publisher E05230301). Four tables, one per
age (TABLES): under one year, one year, two years and 0-2 years together, each by sex, community and school year from
1991-92, with keyless CSV exports (`csv_bdsc`, the jaxiPx dialect sources/es/ine.read_rows reads: UTF-8 with BOM,
`;`, decimal comma, `..` for a missing value) and PC-Axis files that carry the notes. Only AMBOS SEXOS is read. The
latest year is labelled `2025-26 (*)`, `*` meaning «Datos avance»; its figures will be revised.

The PX notes are kept in the interim word for word (NOTES): the rates count only pupils «en centros autorizados por las
Administraciones Educativas», Navarra changed how it counts centres for 0 to 3 year-olds outside the education
administration from 2009-10, and from 2012-13 the denominator is INE's intercensal population on 1 January. `process`
refuses tables that disagree on their latest year, miss a place or a latest value, read outside 0-110 %, or where a
year's 0-2 rate falls outside the range of its three single ages (F235).

Licence (DECISIONS F234, pending the user's confirmation): the tables carry no licence of their own, and datos.gob.es
gives the Ministry's legal notice as theirs (LICENSE_PAGE). The notice allows reproducing «los textos proporcionados
por el portal» citing the Ministry and keeping them whole; for «el resto de contenidos» it allows only download and
private use without the Ministry's express authorisation. Whether a statistical table counts as a text is not settled.
The project relies on the default reuse conditions of the General State Administration: Real Decreto 1495/2011,
article 8.1, makes reuse without specific conditions the general rule (only the general conditions of its article 7:
cite the source, do not alter the meaning, give the date of update), and specific conditions need a ministerial order,
which we have not found for these tables. The rates are published unchanged, with their school year, and credited to
the Ministry.
"""

from __future__ import annotations

import re

from ...core.source import Source, SourceInfo
from .ine import number, read_rows
from .provinces import COMMUNITIES, fold_name

ID = "educabase_escolarizacion"
HOMEPAGE = ("https://www.educacionfpydeportes.gob.es/inee/indicadores/sistema-estatal/indicadores-dinamicos/"
            "indicador-e2-1-tasa-escolaridad.html")
BASE = ("https://estadisticas.educacion.gob.es/EducaJaxiPx/files/_px/es/{kind}/no-universitaria/alumnado/matriculado/"
        "series/gen-escolar/l0/{table}.{ext}?nocab=1")
LICENSE_PAGE = "https://www.educacionfpydeportes.gob.es/comunes/aviso-legal.html"
# What the source allows, as the notice and the law say it (F234: the user has not yet confirmed this reading).
LICENSE = ("No licence of its own; datos.gob.es gives the Ministry's legal notice "
           f"({LICENSE_PAGE}), which allows reproducing the portal's texts citing the Ministry and keeping them whole, "
           "and limits the rest of its contents to download and private use without express authorisation. Reused "
           "here as public-sector information under the default conditions of Ley 37/2007 and Real Decreto 1495/2011, "
           "arts. 7-8 (cite the source, keep the meaning, give the date), reading the tables as texts; not confirmed "
           "with the Ministry")
# age key → the table that publishes it («Tasa neta de escolaridad …»).
TABLES = {"lt1": "escolar_03", "1": "escolar_04", "0_2": "escolar_05", "2": "escolar_06"}
SINGLE_AGES = ("lt1", "1", "2")
BOTH_SEXES = "AMBOS SEXOS"
NATION = "TOTAL"
AVANCE = "(*)"
MAX_RATE = 110.0  # a rate can pass 100 when pupils and the population estimate disagree; beyond this it is a misread
TOLERANCE = 0.1  # the 0-2 rate may sit this far outside its three ages' range (rounding to one decimal)
NOTE_TABLE = "0_2"  # the PX whose notes the interim keeps
SCOPE_QUOTE = "centros autorizados por las Administraciones Educativas"  # must stay in note 1 (the lens quotes it)
PERIOD = re.compile(r"(\d{4})-(\d{2})(?:\s*\(\*\))?$")
SUFFIX = re.compile(r"\s*\(\d+\)$")  # 'Navarra, Comunidad Foral de (2)': a note's number


def csv_url(table: str) -> str:
    return BASE.format(kind="csv_bdsc", table=table, ext="csv_bdsc")


def px_url(table: str) -> str:
    return BASE.format(kind="px", table=table, ext="px")


def _key(name: str) -> str:
    """A community name folded for matching: no accents, no spaces around hyphens ('Castilla - La Mancha' and
    'Castilla-La Mancha' match)."""
    return re.sub(r"\s*-\s*", "-", fold_name(name)).strip()


CODE_BY_NAME = {_key(name): code for code, (name, _) in COMMUNITIES.items()}


def place_code(label: str) -> str:
    """'Navarra, Comunidad Foral de (2)' → '15', 'Castilla-La Mancha' → '08', 'TOTAL' → 'nation'."""
    name = SUFFIX.sub("", label.strip())
    if name == NATION:
        return "nation"
    code = CODE_BY_NAME.get(_key(name))
    if code is None:
        raise RuntimeError(f"{ID}: unknown community {label!r}")
    return code


def period(label: str) -> tuple[str, bool]:
    """'2025-26 (*)' → ('2025-26', True); '2024-25' → ('2024-25', False)."""
    m = PERIOD.fullmatch(label.strip())
    if m is None:
        raise RuntimeError(f"{ID}: unknown period {label!r}")
    return f"{m.group(1)}-{m.group(2)}", label.strip().endswith(AVANCE)


def read_table(rows: list[list[str]]) -> tuple[dict[str, dict[str, float | None]], set[str]]:
    """({place code or 'nation': {year: rate}}, the years marked avance) of a table's AMBOS SEXOS rows."""
    out: dict[str, dict[str, float | None]] = {}
    avance: set[str] = set()
    for r in rows:
        if len(r) < 4 or r[0].strip() != BOTH_SEXES:
            continue
        year, provisional = period(r[2])
        if provisional:
            avance.add(year)
        out.setdefault(place_code(r[1]), {})[year] = number(r[3])
    return out, avance


def px_notes(text: str) -> dict[str, str]:
    """The NOTE of a PC-Axis file, split at its '#': {'1': 'Se refiere al alumnado …', '2': …, '*': 'Datos avance.'},
    each with its spaces collapsed."""
    m = re.search(r'^NOTE=((?:"[^"]*"\s*)+);', text, re.MULTILINE)
    if m is None:
        return {}
    joined = "".join(re.findall(r'"([^"]*)"', m.group(1)))
    out = {}
    for part in joined.split("#"):
        part = " ".join(part.split())
        if n := re.match(r"(\d+|\*)\)\s*(.*)", part):
            out[n.group(1)] = n.group(2).replace("''", "'")
    return out


def interim(tables: dict[str, list[list[str]]], notes: dict[str, str]) -> dict:
    """The interim (docs/DATA_CONTRACTS.md, educabase_escolarizacion) from each age's CSV rows, validated (F235)."""
    ages, latest_of, avance_of = {}, {}, {}
    for age, rows in tables.items():
        places, avance = read_table(rows)
        want = {"nation", *COMMUNITIES}
        if set(places) != want:
            raise RuntimeError(f"{ID} {TABLES[age]}: places {sorted(set(places) ^ want)} missing or unknown")
        years = sorted({y for series in places.values() for y in series})
        latest_of[age], avance_of[age] = years[-1], avance
        if avance - {years[-1]}:
            raise RuntimeError(f"{ID} {TABLES[age]}: an avance year that is not the latest ({sorted(avance)})")
        ages[age] = {"nation": dict(sorted(places.pop("nation").items())),
                     "communities": {c: dict(sorted(places[c].items())) for c in sorted(places)}}
    if len(set(latest_of.values())) != 1:
        raise RuntimeError(f"{ID}: the tables end in different years {latest_of}")
    latest = next(iter(latest_of.values()))
    flags = {latest in a for a in avance_of.values()}
    if len(flags) != 1:
        raise RuntimeError(f"{ID}: the tables disagree on whether {latest} is an avance")
    for age, a in ages.items():
        for place, series in [("Spain", a["nation"]), *a["communities"].items()]:
            v = series.get(latest)
            if v is None or not 0 <= v <= MAX_RATE:
                raise RuntimeError(f"{ID} {TABLES[age]}: {place} {latest} is {v}, not a rate in [0, {MAX_RATE}]")
    for place in ["nation", *COMMUNITIES]:
        get = (lambda age: ages[age]["nation"]) if place == "nation" else (lambda age: ages[age]["communities"][place])
        for year, both in get("0_2").items():
            singles = [get(age).get(year) for age in SINGLE_AGES]
            if both is None or None in singles:
                continue
            if not min(singles) - TOLERANCE <= both <= max(singles) + TOLERANCE:
                raise RuntimeError(f"{ID}: {place} {year} 0-2 rate {both} outside its single ages {singles}")
    comms = [v[latest] for v in ages["0_2"]["communities"].values()]
    spain = ages["0_2"]["nation"][latest]
    if not min(comms) <= spain <= max(comms):
        raise RuntimeError(f"{ID}: Spain's {latest} 0-2 rate {spain} outside its communities' [{min(comms)}, "
                           f"{max(comms)}]")
    if SCOPE_QUOTE.lower() not in notes.get("1", "").lower():
        raise RuntimeError(f"{ID}: note 1 of {TABLES[NOTE_TABLE]}.px no longer says «{SCOPE_QUOTE}»: reread the notes")
    years = sorted({y for a in ages.values() for s in [a["nation"], *a["communities"].values()] for y in s})
    return {"latest": latest, "avance": flags.pop(), "years": years, "ages": ages, "notes": notes,
            "tables": {age: {"table": t, "csv": csv_url(t), "px": px_url(t)} for age, t in TABLES.items()}}


class EducabaseEscolarizacion(Source):
    info = SourceInfo(
        id=ID,
        title="Net enrolment rates of children under one, aged one, aged two and aged 0 to 2, by sex, autonomous "
        "community and school year (Estadística de las Enseñanzas no universitarias)",
        publisher="Ministerio de Educación, Formación Profesional y Deportes, Subdirección General de Estadística y "
        "Estudios (EducaJaxiPx; indicator E2.1 of the INEE's Sistema estatal de indicadores de la educación)",
        homepage=HOMEPAGE,
        license=LICENSE,
        description="Pupils of each age enrolled in Educación Infantil or Educación Especial in centres authorised by "
        "the education administrations, divided by INE's population of that age, as the Ministry publishes it, for "
        "Spain, the 17 communities, Ceuta and Melilla, every school year since 1991-92; the latest is an avance and "
        "will be revised. A child in an unauthorised nursery or cared for at home counts as not enrolled. From "
        "2012-13 the population is INE's intercensal series; Navarra changed how it counts centres for children aged "
        "0 to 3 outside the education administration in 2009-10.",
        used_for=["Nursery school lens (ages 0-2)", "Expeditions", "Unciv: the nursery school"],
    )

    def files(self) -> list[str]:
        return [f"{t}.{ext}" for t in TABLES.values() for ext in ("csv", "px")]

    def fetch(self, force=False):
        for t in TABLES.values():
            self.download(csv_url(t), f"{t}.csv", force=force)
            self.download(px_url(t), f"{t}.px", force=force)

    def process(self):
        tables = {age: read_rows(self.raw_dir / f"{t}.csv") for age, t in TABLES.items()}
        notes = px_notes((self.raw_dir / f"{TABLES[NOTE_TABLE]}.px").read_bytes().decode("iso-8859-15"))
        data = interim(tables, notes)
        return {"vintage": f"curso {data['latest']}{' (avance)' if data['avance'] else ''}", "_files": self.files(),
                **data}
