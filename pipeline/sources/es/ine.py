"""INE tables (Instituto Nacional de Estadística), from their keyless "csv_bdsc" exports.

The exports are semicolon-separated with a header row; numbers use Spanish thousands separators ("1.690.012.000")
and an empty value is "" or ".." (not available). The geography column starts with the INE code: "28079 Madrid",
"08 Barcelona", "13 MADRID, COMUNIDAD DE" (autonomous communities are in capitals), or "Total Nacional".
"""

from __future__ import annotations

import csv
import io
import json
import re

from ...core.source import Source, SourceInfo
from .provinces import COMMUNITIES, PROVINCES, display_name
from .tls import FNMT_COMPONENTES

CSV = "https://www.ine.es/jaxiT3/files/t/csv_bdsc/{table}.csv"
TEMPUS = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{table}?nult={n}&tip=A"  # JSON API: values and status
TPX_CSV = "https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/{table}.csv"  # the "tpx" tables of the yearly results
LICENSE = ("CC BY 4.0 (INE legal notice): commercial and non-commercial reuse, citing the source as \"Elaboración "
           "propia con datos del INE\"; INE does not endorse this map")

# Autonomous communities with one province: INE publishes their provincial figures only as the community.
UNIPROVINCIAL = {comm: provs[0] for comm, (_, provs) in COMMUNITIES.items() if len(provs) == 1}


def number(text: str) -> float | None:
    t = text.strip().strip('"')
    if t in ("", "..", "."):
        return None
    return float(t.replace(".", "").replace(",", "."))


def read_rows(path) -> list[list[str]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("iso-8859-15")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    return rows[1:]


def stream_rows(path):
    """read_rows for a table too big to hold in memory (hundreds of MB): the rows one by one, header skipped. These
    big exports are UTF-8; a file in another encoding fails instead of being misread."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, delimiter=";")
        next(rows, None)
        yield from rows


def split_geo(label: str) -> tuple[str | None, str]:
    """'28079 Madrid' → ('28079', 'Madrid'); 'Total Nacional' → (None, 'Total Nacional')."""
    m = re.match(r"(\d+)\s+(.*)", label.strip())
    return (m.group(1), m.group(2)) if m else (None, label.strip())


class IneTable(Source):
    TABLE: int

    def _file(self) -> str:
        return f"{self.TABLE}.csv"

    def fetch(self, force=False):
        # ine.es sends its certificate without FNMT's intermediate (as in ine_censo_viviendas, checked on 4-12-2026)
        self.download(CSV.format(table=self.TABLE), self._file(), force=force, cafile=FNMT_COMPONENTES)


class InePadron(IneTable):
    info = SourceInfo(
        id="ine_padron",
        title="Official population figures by municipality (Padrón municipal revision), table 29005",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=29005",
        license=LICENSE,
        description="Residents of every municipality on 1 January of each year since 1996, from the yearly revision of "
        "the municipal registers (Padrón). Provinces and Spain are the sums of their municipalities.",
        used_for=["Population", "City size", "Population growth", "Density lens", "What's new",
                  "«Where would you move?» panel", "«Three cities» game",
                  "«Radón en casa» lens: residents of the CTE's zone II"],
    )
    TABLE = 29005

    def process(self):
        munis: dict[str, dict] = {}
        for geo, sex, year, value in (r[:4] for r in read_rows(self.raw_dir / self._file()) if len(r) >= 4):
            code, name = split_geo(geo)
            if sex.strip() != "Total" or not code or len(code) != 5:
                continue
            m = munis.setdefault(code, {"name": name, "display": display_name(name), "pop": {}})
            v = number(value)
            m["pop"][year.strip()] = int(v) if v is not None else None
        years = sorted({y for m in munis.values() for y in m["pop"]})
        year = max(y for y in years if sum(1 for m in munis.values() if m["pop"].get(y)) > 8000)
        provinces: dict[str, dict] = {}
        nation: dict[str, int] = {}
        for code, m in munis.items():
            prov = provinces.setdefault(code[:2], {"pop": {}})["pop"]
            for y, v in m["pop"].items():
                if v is not None:
                    prov[y] = prov.get(y, 0) + v
                    nation[y] = nation.get(y, 0) + v
        unknown = sorted(set(provinces) - set(PROVINCES))
        if unknown:
            raise RuntimeError(f"table {self.TABLE}: municipality codes in unknown provinces {unknown}")
        return {
            "vintage": f"INE Padrón, 1 January {year}",
            "_files": [self._file()],
            "year": int(year),
            "years": [int(y) for y in years],
            "municipalities": munis,
            "provinces": provinces,
            "nation": nation,
        }


class InePib(IneTable):
    info = SourceInfo(
        id="ine_pib",
        title="GDP at market prices by province, current prices (Contabilidad Regional de España), table 80109",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=80109",
        license=LICENSE,
        description="Gross domestic product at market prices in current euros for Spain, its autonomous communities and "
        "provinces (thousands of euros in the table). The single-province communities (Madrid, Asturias, Cantabria, "
        "Murcia, Navarra, La Rioja, the Balearic Islands, Ceuta and Melilla) appear only as communities and are used as "
        "their province. Spain's total also counts the extra-regional territory (embassies, bases abroad), which no "
        "province has. The estimate stage of each recent year (Avance, Provisional, Definitivo) comes from INE's JSON "
        "API for the same table.",
        used_for=["Gold yield (GDP) of provinces and Spain", "What's new", "«Three cities» game"],
    )
    TABLE = 80109
    STATUS_YEARS = 5  # the newest years whose estimate stage is read; older ones are long final
    NATION_SERIES = "Total Nacional. Dato base."

    def _status_file(self) -> str:
        return f"{self.TABLE}_estado.json"

    def fetch(self, force=False):
        super().fetch(force)
        self.download(TEMPUS.format(table=self.TABLE, n=self.STATUS_YEARS), self._status_file(), force=force)

    def status(self) -> dict[str, str]:
        """{year: INE's estimate stage} of Spain's GDP ("Avance", "Provisional", "Definitivo"), {} without the file."""
        path = self.raw_dir / self._status_file()
        if not path.exists():
            return {}
        series = [s for s in json.loads(path.read_text(encoding="utf-8")) if s.get("Nombre", "").startswith(self.NATION_SERIES)]
        return {str(d["Anyo"]): d["T3_TipoDato"] for s in series[:1] for d in s.get("Data", []) if d.get("T3_TipoDato")}

    def process(self):
        provinces: dict[str, dict[str, float | None]] = {}
        nation: dict[str, float | None] = {}
        for geo, measure, year, value in (r[:4] for r in read_rows(self.raw_dir / self._file()) if len(r) >= 4):
            if measure.strip() != "Valor":
                continue
            v = number(value)
            eur = v * 1000 if v is not None else None
            code, name = split_geo(geo)
            if code is None:
                if name == "Total Nacional":
                    nation[year.strip()] = eur
                continue
            letters = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", name)
            if letters.isupper():  # an autonomous community
                if code in UNIPROVINCIAL:
                    provinces.setdefault(UNIPROVINCIAL[code], {})[year.strip()] = eur
            elif code in PROVINCES:
                provinces.setdefault(code, {})[year.strip()] = eur
        missing = sorted(set(PROVINCES) - set(provinces))
        if missing:
            raise RuntimeError(f"table {self.TABLE}: no GDP for provinces {missing}")
        years = sorted({y for p in provinces.values() for y, v in p.items() if v is not None})
        year = max(y for y in years if all(p.get(y) is not None for p in provinces.values()))
        status = self.status()
        return {
            "vintage": f"INE Contabilidad Regional de España, {year}",
            "_files": [self._file()] + ([self._status_file()] if status else []),
            "year": int(year),
            "unit": "eur",
            "provinces": {code: p[year] for code, p in sorted(provinces.items())},
            "nation": nation.get(year),
            "series": {code: p for code, p in sorted(provinces.items())},
            "nation_series": dict(sorted(nation.items(), reverse=True)),
            "status": dict(sorted(status.items(), reverse=True)),
        }


class IneAdrh(IneTable):
    info = SourceInfo(
        id="ine_adrh",
        title="Household income distribution atlas (ADRH): mean and median income indicators, table 30824",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=30824",
        license=LICENSE,
        description="Net income from the tax records of the Agencia Tributaria and the regional treasuries, matched to the "
        "Padrón, for every municipality (and its census districts and sections, which are not used here). The map uses "
        "the mean net income per person of each municipality for the income lens, and the mean net income per household "
        "for the household income of cities, provinces and Spain (INE publishes no median per household by "
        "municipality), the latest year INE publishes. The mean gross income per person weighs each municipality in "
        "the wage share lens. Small municipalities can be missing (statistical confidentiality); they stay without "
        "data.",
        used_for=["Income lens", "Household income of cities, provinces and Spain", "Rent ÷ income",
                  "Wage share lens: each municipality's gross income", "«Where would you move?» panel"],
    )
    TABLE = 30824
    INDICATORS = {"Renta neta media por persona": "net_per_person", "Renta neta media por hogar": "net_per_household",
                  "Renta bruta media por persona": "gross_per_person"}

    def process(self):
        munis: dict[str, dict[str, dict[str, float]]] = {}
        for row in read_rows(self.raw_dir / self._file()):
            if len(row) < 6 or row[1].strip() or row[2].strip():
                continue  # census districts and sections
            key = self.INDICATORS.get(row[3].strip())
            code, _ = split_geo(row[0])
            v = number(row[5])
            if key and code and len(code) == 5 and v is not None:
                munis.setdefault(code, {}).setdefault(key, {})[row[4].strip()] = v
        years = sorted({y for m in munis.values() for s in m.values() for y in s})
        year = max(y for y in years if sum(1 for m in munis.values() if y in m.get("net_per_person", {})) > 7000)
        return {
            "vintage": f"INE Atlas de Distribución de Renta de los Hogares, {year}",
            "_files": [self._file()],
            "year": int(year),
            "unit": "eur",
            "municipalities": {
                code: {k: s.get(year) for k, s in m.items()} for code, m in sorted(munis.items()) if any(year in s for s in m.values())
            },
        }


class CensoSecciones(IneTable):
    """An Annual Population Census table by census section with one breakdown (relationship with activity,
    birthplace, education…), both sexes: the categories in CATEGORIES (and the place's total, as "total", unless TOTAL
    is None) for Spain, every province and every municipality, in the latest year. The exports are hundreds of MB with
    the census sections, so they are read in a stream."""

    CATEGORIES: dict[str, str]  # the breakdown's label → key
    TOTAL: str | None = "total"  # the key of the breakdown's total row, or None to leave it out
    TOTAL_LABEL = "Total"  # the label of that row ("Todas las edades" in the age table)
    TOPIC = ""  # the table's subject in the vintage: "INE Censo anual de población (<TOPIC>), 1 January <year>"
    # Years INE publishes by census section as provisional at first (the tables' note: the 2026 census is final with
    # the first results of the Censo de Viviendas, May 2027). Check the note when the tables are fetched again.
    PROVISIONAL = {"2026"}

    def process(self):
        by_year: dict[str, dict[str, dict[str, int]]] = {}  # year → geo → key → people
        keys = {**({self.TOTAL_LABEL: self.TOTAL} if self.TOTAL else {}), **self.CATEGORIES}
        for row in stream_rows(self.raw_dir / self._file()):
            if len(row) < 8 or row[3].strip() or row[4].strip() != "Total":
                continue  # census sections, or one sex
            key, v = keys.get(row[5].strip()), number(row[7])
            if not key or v is None:
                continue
            label = row[2].strip() or row[1].strip()  # municipality, else province, else Spain
            geo = split_geo(label)[0] if label else "nation"
            if geo is None:
                raise RuntimeError(f"table {self.TABLE}: no INE code in {row[:3]}")
            by_year.setdefault(row[6].strip(), {}).setdefault(geo, {})[key] = int(v)
        if not by_year:
            raise RuntimeError(f"table {self.TABLE}: no rows for {sorted(keys)}")
        self.by_year = by_year  # every year, for a subclass that needs more than the latest (IneCensoEdad)
        year = max(by_year)
        geos = by_year[year]
        missing = sorted(set(PROVINCES) - set(geos))
        if "nation" not in geos or missing:
            raise RuntimeError(f"table {self.TABLE} {year}: no national row or no provinces {missing}")
        topic = f" ({self.TOPIC})" if self.TOPIC else ""
        provisional = " (provisional)" if year in self.PROVISIONAL else ""
        return {
            "vintage": f"INE Censo anual de población{topic}, 1 January {year}{provisional}",
            "_files": [self._file()],
            "year": int(year),
            "nation": geos["nation"],
            "provinces": {c: v for c, v in sorted(geos.items()) if len(c) == 2},
            "municipalities": {c: v for c, v in sorted(geos.items()) if len(c) == 5},
        }


class IneCensoActividad(CensoSecciones):
    info = SourceInfo(
        id="ine_censo_actividad",
        title="Annual Population Census: population aged 16 and over by relationship with economic activity, table 66594",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=66594",
        license=LICENSE,
        description="Residents aged 16 and over who are employed, unemployed or inactive, for Spain, every province and "
        "every municipality (and census sections, not used here), from the Annual Population Census, which INE builds "
        "from administrative registers (Padrón, labour, tax, education). The map's unemployment rate is unemployed ÷ "
        "(employed + unemployed), counted where people live, like the US map's ACS rate. It is neither the EPA (Labour "
        "Force Survey) rate nor SEPE's registered unemployment, which is a count of job seekers with no denominator.",
        used_for=["Unemployment rate of cities, provinces and Spain", "«Where would you move?» panel", "«Three cities» game"],
    )
    TABLE = 66594
    CATEGORIES = {"Ocupado/a": "employed", "Parado/a": "unemployed"}
    TOTAL = None
    TOPIC = "Relación con la actividad"


class CensoEmpleo(Source):
    """Employed residents by economic activity from INE's Annual Population Census (Ocupación y actividad): a table for
    Spain and its provinces and one for municipalities, read the same way. Subclasses say which tables and which level of
    the CNAE-2009 code (section letter or two-digit division)."""

    TABLES: dict[str, int]  # {"regions": table, "local": table}
    CODE = re.compile(r"")  # the activity code at the start of the label

    def _file(self, table: int) -> str:
        return f"{table}.csv"

    def fetch(self, force=False):
        for table in self.TABLES.values():
            self.download(CSV.format(table=table), self._file(table), force=force, cafile=FNMT_COMPONENTES)

    def code(self, label: str) -> str | None:
        """The activity code of a label ('Total CNAE' → 'total'; 'No consta' → None)."""
        if label == "Total CNAE":
            return "total"
        m = self.CODE.match(label)
        return m.group(1) if m else None

    def process(self):
        by_year: dict[str, dict[str, dict[str, int]]] = {}  # year → geo → code → people
        titles: dict[str, str] = {}

        def add(year, geo, label, value):
            # Several labels can share a code (IneCensoOcupaciones folds two-digit groups into one): their people add
            # up. Section and division codes are unique, so for them this is a plain assignment.
            label = label.strip()
            code, v = self.code(label), number(value)
            if code and v is not None:
                place = by_year.setdefault(year.strip(), {}).setdefault(geo, {})
                place[code] = place.get(code, 0) + int(v)
                if code != "total" and label.startswith(code + " "):  # the title of the code's own label only
                    titles.setdefault(code, label[len(code):].strip())

        for r in read_rows(self.raw_dir / self._file(self.TABLES["regions"])):
            cols = dict(zip(("nation", "community", "province"), r[:3]))
            label, year, value = r[3], r[-2], r[-1]
            filters = r[4:-2]  # age and/or sex
            if any(f not in ("16 y más años", "Total") for f in filters) or (cols["community"] and not cols["province"]):
                continue  # age bands, one sex, or an autonomous-community row
            code, _ = split_geo(cols["province"]) if cols["province"] else (None, None)
            add(year, code if code else "nation", label, value)
        for r in read_rows(self.raw_dir / self._file(self.TABLES["local"])):
            geo, sex, label, year, value = r[:5]
            code, _ = split_geo(geo)
            if sex == "Total" and code and len(code) == 5:
                add(year, code, label, value)
        year = max(by_year)
        geos = by_year[year]
        if "nation" not in geos:
            raise RuntimeError(f"{self.id} {year}: no national row")
        return {
            "vintage": f"INE Censo anual de población (Ocupación y actividad), 1 January {year}",
            "_files": [self._file(t) for t in self.TABLES.values()],
            "year": int(year),
            "titles": dict(sorted(titles.items())),
            "nation": geos["nation"],
            "provinces": {c: v for c, v in sorted(geos.items()) if len(c) == 2},
            "municipalities": {c: v for c, v in sorted(geos.items()) if len(c) == 5},
        }


class IneCensoOcupados(CensoEmpleo):
    info = SourceInfo(
        id="ine_censo_ocupados",
        title="Annual Population Census: employed residents by CNAE section (tables 69962 and 69992)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=69992",
        license=LICENSE,
        description="Employed people aged 16 and over by the CNAE-2009 section (A…U) of their job, counted where they live "
        "(like the US map's ACS), from the Annual Population Census (Ocupación y actividad): Spain and the provinces "
        "(table 69962) and every municipality of 500 residents or more (table 69992). The sections are mapped to the map's "
        "industries; 'No consta' (not stated) counts in the total only.",
        used_for=["Food, Production and Culture yields", "Split of the Science (R&D) yield among provinces and cities",
                  "Jobs by industry", "Employed residents", "«Three cities» game"],
    )
    TABLES = {"regions": 69962, "local": 69992}
    CODE = re.compile(r"([A-U]) ")

    def process(self):
        out = super().process()
        missing = sorted(set(PROVINCES) - set(out["provinces"]))
        if missing:
            raise RuntimeError(f"{self.id}: no employed residents for provinces {missing}")
        return out


class IneCensoDivisiones(CensoEmpleo):
    info = SourceInfo(
        id="ine_censo_divisiones",
        title="Annual Population Census: employed residents by CNAE division, Spain and main cities (tables 69960 and 69980)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=69980",
        license=LICENSE,
        description="Employed people aged 16 and over by the two-digit CNAE-2009 division of their job (88 divisions), for "
        "Spain and its provinces (table 69960) and for the provincial capitals and main cities (151 municipalities, table "
        "69980), counted where they live. Used for districts: each city's industry specialisation against the national "
        "share.",
        used_for=["Districts and city types"],
    )
    TABLES = {"regions": 69960, "local": 69980}
    CODE = re.compile(r"(\d\d) ")


class IneCensoOcupaciones(CensoEmpleo):
    info = SourceInfo(
        id="ine_censo_ocupaciones",
        title="Annual Population Census: employed residents by occupation (CNO-11), tables 69959 and 69991",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=69991",
        license=LICENSE,
        description="Employed people aged 16 and over by the major group of the Spanish classification of occupations "
        "(CNO-11, groups 1 to 9), counted where they live, from the Annual Population Census (Ocupación y actividad): "
        "Spain and the provinces by two-digit subgroup (table 69959), added up here to the nine major groups, and every "
        "municipality of 500 residents or more by major group (table 69991). 'No consta' (not stated) is kept apart. "
        "Neither table has group 0 (armed forces occupations).",
        used_for=["«Three cities» game: the trades of a city, +10 % by game rule"],
    )
    TABLES = {"regions": 69959, "local": 69991}
    CODE = re.compile(r"(\d)\d? ")  # '2 Técnicos…' and '21 Profesionales de la salud' both → '2'

    def code(self, label: str) -> str | None:
        if label == "Total":
            return "total"
        if label == "No consta":
            return "nc"
        return super().code(label)

    def process(self):
        out = super().process()
        missing = sorted(set(PROVINCES) - set(out["provinces"]))
        if missing:
            raise RuntimeError(f"{self.id}: no employed residents by occupation for provinces {missing}")
        # The nine groups and «No consta» are the total INE gives, everywhere. A row read twice, or one-digit rows beside
        # the two-digit ones that add up to them, would break it without any other sign.
        places = {"nation": out["nation"], **out["provinces"], **out["municipalities"]}
        wrong = sorted(geo for geo, v in places.items() if sum(n for code, n in v.items() if code != "total") != v.get("total"))
        if wrong:
            raise RuntimeError(f"{self.id}: the groups and «No consta» do not add up to the total in {wrong[:10]}")
        return out


class IneImasd(Source):
    """INE's R&D statistic (Estadística sobre actividades de I+D, all sectors) by autonomous community.

    The community table of each yearly release (a "tpx" table) carries no year column: the year is the one whose
    national R&D personnel in the national series table equals the community table's national row, so a release that
    does not match the series fails instead of being labelled with a wrong year. Ceuta's and Melilla's figures are
    protected by statistical secrecy ("..") and stay null.
    """

    info = SourceInfo(
        id="ine_imasd",
        title="R&D statistic (all sectors): intramural R&D spending and personnel by autonomous community, tables 82978 "
        "and 82944",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxi/Tabla.htm?tpx=82978&L=0",
        license=LICENSE,
        description="Intramural R&D spending (euros) and R&D personnel in full-time equivalents (FTE), counted where the "
        "R&D is done, for Spain and its 17 autonomous communities plus Ceuta and Melilla (table 82978; companies, public "
        "administration, higher education and private non-profits together, Frascati manual). The year comes from the "
        "national FTE series (table 82944). Ceuta's and Melilla's figures are confidential and stay null.",
        used_for=["Science yield (R&D personnel) of provinces, cities and Spain", "«Three cities» game"],
    )
    TABLES = {"communities": 82978, "series": 82944}
    INDICATORS = {"Personal en EJC: Total": "personnel_fte", "Gasto en I+D interna (miles de euros)": "spending_eur"}
    SCALE = {"personnel_fte": 1, "spending_eur": 1000}

    def _file(self, table: int) -> str:
        return f"{table}.csv"

    def fetch(self, force=False):
        for table in self.TABLES.values():
            self.download(TPX_CSV.format(table=table), self._file(table), force=force)

    def process(self):
        geos: dict[str, dict[str, float | None]] = {}
        for geo, indicator, value in (r[:3] for r in read_rows(self.raw_dir / self._file(self.TABLES["communities"]))
                                      if len(r) >= 3):
            key = self.INDICATORS.get(indicator.strip())
            if not key:
                continue
            code, name = split_geo(geo)
            v = number(value)
            geos.setdefault(code or name, {})[key] = v * self.SCALE[key] if v is not None else None
        nation = geos.pop("Total Nacional", None)
        if not nation or nation.get("personnel_fte") is None:
            raise RuntimeError(f"{self.id}: no national row in table {self.TABLES['communities']}")
        if set(geos) != set(COMMUNITIES):
            raise RuntimeError(f"{self.id}: communities {sorted(geos)} are not INE's 19")
        series = [(label.strip(), year.strip(), number(value))
                  for label, year, value in (r[:3] for r in read_rows(self.raw_dir / self._file(self.TABLES["series"]))
                                             if len(r) >= 3)]
        years = [int(year) for label, year, v in series
                 if label == "Total (EJC)" and v is not None and abs(v - nation["personnel_fte"]) < 0.05]
        if len(years) != 1:
            raise RuntimeError(f"{self.id}: national R&D personnel {nation['personnel_fte']} matches years {years} of "
                               f"table {self.TABLES['series']}")
        known = sum(g["personnel_fte"] for g in geos.values() if g.get("personnel_fte") is not None)
        if known > nation["personnel_fte"] + 0.5:
            raise RuntimeError(f"{self.id}: the communities add up to more R&D personnel than Spain")
        return {
            "vintage": f"INE Estadística sobre actividades de I+D, {years[0]}",
            "_files": [self._file(t) for t in self.TABLES.values()],
            "year": years[0],
            "nation": nation,
            "communities": dict(sorted(geos.items())),
        }


WORKING_AGES = range(15, 65, 5)  # the five-year groups 15–19 … 60–64: residents aged 15 to 64 (DECISIONS E141)


def working_age_label(start: int) -> str:
    """INE's label of the five-year group from `start`: 15 → 'De 15 a 19 años'."""
    return f"De {start} a {start + 4} años"


class IneAdrhFuentes(IneTable):
    info = SourceInfo(
        id="ine_adrh_fuentes",
        title="Household income distribution atlas (ADRH): distribution of gross income by source, table 30825",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=30825",
        license=LICENSE,
        description="For every municipality, the share of its residents' gross income that comes from wages, pensions, "
        "unemployment benefits, other benefits and other income (in %, from the tax records matched to the Padrón, "
        "income counted where the earner lives). The map takes the wage share. INE leaves out some municipalities, "
        "small ones or under statistical confidentiality, which stay without data.",
        used_for=["Wage share lens"],
    )
    TABLE = 30825
    WAGES = "Fuente de ingreso: salario"

    def process(self):
        by_year: dict[str, dict[str, float]] = {}
        for row in stream_rows(self.raw_dir / self._file()):  # with every census section: about 400 MB
            if len(row) < 6 or row[1].strip() or row[2].strip() or row[3].strip() != self.WAGES:
                continue  # census districts and sections, or another source of income
            code, v = split_geo(row[0])[0], number(row[5])
            if code and len(code) == 5 and v is not None:
                by_year.setdefault(row[4].strip(), {})[code] = v
        if not by_year:
            raise RuntimeError(f"table {self.TABLE}: no {self.WAGES!r} rows")
        year = max(by_year)
        return {
            "vintage": f"INE Atlas de Distribución de Renta de los Hogares, {year}, tabla 30825 (fuentes de ingreso)",
            "_files": [self._file()],
            "year": int(year),
            "unit": "percent of gross income",
            "wage_share": dict(sorted(by_year[year].items())),
        }


class InePadronEdad(IneTable):
    """Residents aged 15–64 of every municipality on 1 January, 2003–2022, from the Padrón by five-year age group: the
    denominator of the monthly labour lenses before the census series (2021 on, ine_people.IneCensoEdad) starts."""

    info = SourceInfo(
        id="ine_padron_edad",
        title="Padrón: population by sex, municipality and age (five-year groups), table 33570",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=33570",
        license=LICENSE,
        description="Residents of every municipality on 1 January of each year from 2003 to 2022 by five-year age "
        "group, from the municipal registers (Padrón). The map adds up the groups from 15–19 to 60–64, both sexes, as "
        "the residents of working age who are the denominator of the registered unemployment and affiliations lenses "
        "until 2020; from 2021 the Annual Population Census gives them. Municipalities appear under the code they had "
        "each year.",
        used_for=["Registered unemployment and affiliations lenses: residents aged 15–64, 2006–2020"],
    )
    TABLE = 33570
    FROM_YEAR = 2006

    def process(self):
        labels = {working_age_label(a) for a in WORKING_AGES}
        by_year: dict[str, dict[str, int]] = {}
        seen: set[str] = set()
        for row in stream_rows(self.raw_dir / self._file()):  # every municipality and age, about 300 MB
            if len(row) < 5 or row[0].strip() != "Total":
                continue
            age = row[2].strip()
            seen.add(age)
            if age not in labels:
                continue
            code = split_geo(row[1])[0]
            year = row[3].strip()[-4:]
            v = number(row[4])
            if not code or len(code) != 5 or not year.isdigit() or int(year) < self.FROM_YEAR or v is None:
                continue
            m = by_year.setdefault(year, {})
            m[code] = m.get(code, 0) + int(v)
        if not labels <= seen:
            raise RuntimeError(f"table {self.TABLE}: age groups missing {sorted(labels - seen)}")
        return {
            "vintage": f"INE Padrón, 1 January {self.FROM_YEAR}–{max(by_year)}",
            "_files": [self._file()],
            "ages": [WORKING_AGES[0], WORKING_AGES[-1] + 4],
            "working_age": {y: dict(sorted(m.items())) for y, m in sorted(by_year.items())},
        }
