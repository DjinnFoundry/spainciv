"""First names: INE's newborns' names year by year and residents' names by period of birth (DECISIONS F224, F225).

Two operations of INE's «Apellidos y nombres más frecuentes» page, both downloads (no manual step):

* nomnacYY.xlsx (Estadística de nacimientos, «Nacimientos según el nombre del nacido»), one file per year from 2000.
  A cover sheet («Año 2000. Datos definitivos», «Año 2020. Datos provisionales», or just «Año 2003.»), the national
  sheet (TOTAL, «Total» in 2006 and 2007) with Spain's 100 most given names to boys and to girls, and one sheet per
  community (ANDALUCÍA … MELILLA) with its 10. Every sheet has a «NIÑOS» / «NIÑAS» header row, a TOTAL row with the
  births of each sex, then the names: boys in columns 0-1, girls in 3-4. Ties may make a list 9 or 11 long. The years
  are probed from 2000 upward until INE answers 404; the run must have no gap.
* nombres_por_fecha.xlsx (Censo anual de población on 1 January), the names of the people living in Spain by their
  period of birth: Spain's 50 per period and sex (ESPAÑA_hombres, ESPAÑA_mujeres, a triple NOMBRE, FRECUENCIA, ‰ per
  period) and one sheet per period with a «Hombres» and a «Mujeres» block, a triple per province of birth (01-52) and
  one for those born abroad (66), 20 names each. INE leaves out names of fewer than 5 people (nota_nombres.pdf), so a
  list of the people born before 1930 may be shorter. The .xls of the same name on INE's server is the 2022 edition
  (Padrón on 1 January 2022) and is not used.

INE writes names in capitals without accents or diaeresis (it keeps Ñ, Ç and the apostrophe) and drops the particles of
compound names (MARIA DEL CARMEN is counted as MARIA CARMEN).

INE's newborn files carry typos. They are kept here in ERRATA, each with the figure INE published, and the parser holds
every entry against the file: an entry that no longer matches fails the process (INE fixed it: remove the entry), and so
does any anomaly the table does not list (a new typo). A community-year total is a typo when boys ÷ girls falls outside
SEX_RATIO; a list is a typo when it holds names of that year's national list of the other sex that are not in its own.
"""

from __future__ import annotations

import re
import urllib.error

from ...core.fetch import OfflineError
from ...core.source import Source, SourceInfo
from ...core.xlsx import sheets
from .ine_apellidos import BASE, PAGE, count, name, vintage
from .provinces import COMMUNITIES, PROVINCES
from .tls import FNMT_COMPONENTES

FIRST_YEAR = 2000
NEWBORN_FILE = "nomnac{yy:02d}.xlsx"
PERIOD_FILE = "nombres_por_fecha.xlsx"
NOTE_URL = BASE + "nota_nombres.pdf"
APP_URL = "https://www.ine.es/tnombres/inicio.do"  # INE's search of any name (a session form: no deep link)
SEXES = ("m", "f")
NATIONAL_SHEETS = ("TOTAL", "Total")
TOTAL_LABELS = ("TOTAL", "Total")
STRAY_HEADER = ("NOMBN", "_FREQ_")  # a header row of INE's own program left in a list (Navarra 2017 girls, 2018 boys)
SPAIN_TOP, COMMUNITY_LIST = 100, (9, 12)  # names per list: Spain's 100 (at least), a community's 10 with ties
SEX_RATIO = (0.80, 1.25)  # boys ÷ girls of a community-year outside this is a typo; the published ones run 0.83-1.21
NATIONAL_GAP = 0.015  # Spain's births may exceed the communities' sum by this much (they do by 0.15-0.8 %)
# Sheet → INE community code (provinces.COMMUNITIES), by name, never by position.
SHEET_COMMUNITY = {
    "ANDALUCÍA": "01", "ARAGÓN": "02", "ASTURIAS": "03", "BALEARES": "04", "CANARIAS": "05", "CANTABRIA": "06",
    "CASTILLA Y LEÓN": "07", "CASTILLA-LA MANCHA": "08", "CATALUÑA": "09", "COMUNIDAD VALENCIANA": "10",
    "EXTREMADURA": "11", "GALICIA": "12", "MADRID": "13", "MURCIA": "14", "NAVARRA": "15", "PAÍS VASCO": "16",
    "LA RIOJA": "17", "CEUTA": "18", "MELILLA": "19",
}
assert sorted(SHEET_COMMUNITY.values()) == sorted(COMMUNITIES), "SHEET_COMMUNITY must name every community once"

# INE's typos in the newborn files: (year, community, sex, what, what INE published). `what` is "total" (the births of
# that sex; published: the figure), "list" (the names are another list; published: its first name) or "counts" (the
# counts are blank; published: how many). Checked against the files on 3 December 2026.
ERRATA = (
    (2002, "17", "f", "total", 125),  # La Rioja: 1,318 boys and 125 girls
    (2005, "08", "m", "total", 74259829),  # Castilla-La Mancha: 9,178 girls
    (2007, "14", "f", "total", 90202),  # Murcia: 9,582 boys
    (2008, "12", "f", "total", 1194),  # Galicia: 11,981 boys
    (2011, "08", "f", "total", 7139),  # Castilla-La Mancha: 11,055 boys; the boys' figure fits Spain's sum, the girls' not
    (2019, "09", "f", "total", 2839830095),  # Cataluña: 31,453 boys
    (2004, "15", "m", "list", "MARIA"),  # Navarra's boys: ten girls' names, MARIA 410 … ELENA 126
    (2018, "09", "f", "list", "MARC"),  # Cataluña's girls: the boys' list again, MARC 638 … HUGO 422
    (2018, "15", "m", "list", "IRATI"),  # Navarra's boys: Navarra's 2017 girls' list, IRATI 62 … SARA 30
    (2010, "17", "f", "counts", 9),  # La Rioja's girls: nine of ten counts blank (only the tenth, 14, is there)
)
PERIOD_ERRATA = (
    # ESPAÑA_mujeres heads its last period «2020 A 2023»; the men's sheet and the province sheet say 2020-2024, and the
    # provinces' cohorts add up to the women's Spain list's: the label is a typo.
    ("f", "NACIDAS EN AÑOS 2020 A 2023", "2020"),
)

_COVER = re.compile(r"Año (\d{4})\.\s*(?:Datos (definitivos|provisionales))?")
_SPAIN_PERIOD = re.compile(r"NACID[OA]S (?:ANTES DE (\d{4})|EN AÑOS (\d{4}) A (\d{4}))")
_SHEET_PERIOD = re.compile(r"\(nacidos (?:antes de (\d{4})|en el periodo (\d{4})-(\d{4}))\)")
PER_PROVINCE, SPAIN_PERIOD_TOP = 20, 50
ABROAD = "66"  # INE's column for those born abroad
PERMILLE_TOL = 0.1  # a row's ‰ against count × 1000 ÷ the cohort its first row gives
COHORT_TOL = 0.005  # Σ provinces + abroad against Spain's cohort
SHORT_PERIOD = "pre1930"  # the only period whose lists may be shorter than PER_PROVINCE


class NamesError(ValueError):
    pass


def _fail(msg: str):
    raise NamesError(f"ine_nombres: {msg}")


# --- newborns -------------------------------------------------------------------------------------------------------

def cover(rows: list[list[str | None]]) -> tuple[int, str | None]:
    """The year of a newborn file's cover and its status: "provisional" or "definitive" when the heading says so,
    None when it says neither («Año 2003.»)."""
    for r in rows[:8]:
        for cell in r:
            m = _COVER.search(cell or "")
            if m:
                return int(m.group(1)), {"definitivos": "definitive", "provisionales": "provisional"}.get(m.group(2))
    _fail("no «Año YYYY.» on the cover sheet")


def parse_sheet(rows: list[list[str | None]], what: str) -> dict:
    """A national or community sheet: {sex: {"total": births, "top": [[name, count | None]]}}. Skips STRAY_HEADER
    rows; a blank count is None (the caller decides whether ERRATA allows it)."""
    head = next((k for k, r in enumerate(rows) if len(r) > 4 and (r[1] or "").strip() == "NIÑOS"
                 and (r[4] or "").strip() == "NIÑAS"), None)
    if head is None:
        _fail(f"{what}: no NIÑOS / NIÑAS header row")
    tot = (rows[head + 1] + [None] * 5)[:5] if head + 1 < len(rows) else [None] * 5
    if (tot[0] or "").strip() not in TOTAL_LABELS or (tot[3] or "").strip() not in TOTAL_LABELS:
        _fail(f"{what}: no TOTAL row under the header")
    out = {"m": {"total": count(tot[1], f"{what} boys' total"), "top": []},
           "f": {"total": count(tot[4], f"{what} girls' total"), "top": []}}
    for r in rows[head + 2:]:
        r = (r + [None] * 5)[:5]
        if all(c in (None, "") for c in r):
            break
        for sex, col in (("m", 0), ("f", 3)):
            n, c = (r[col] or "").strip(), r[col + 1]
            if not n or (n, (c or "").strip()) == STRAY_HEADER:
                continue
            out[sex]["top"].append([name(n, f"{what} {sex}"), None if c in (None, "") else count(c, f"{what} {n}")])
    for sex in SEXES:
        counts = [c for _, c in out[sex]["top"] if c is not None]
        if any(b > a for a, b in zip(counts, counts[1:])):
            _fail(f"{what} {sex}: counts are not in descending order")
    return out


def parse_book(book: dict[str, list], year: int) -> dict:
    """One nomnacYY workbook: {"year", "status", "spain": {sex: …}, "communities": {code: {sex: …}}}. Raises on a sheet
    that is neither the cover, the national sheet nor a community of SHEET_COMMUNITY, a community twice or missing, or a
    cover of another year."""
    names = list(book)
    if not names:
        _fail(f"{year}: an empty workbook")
    got_year, status = cover(book[names[0]])
    if got_year != year:
        _fail(f"nomnac{year % 100:02d}.xlsx is of {got_year}")
    spain, comms = None, {}
    for s in names[1:]:
        if s in NATIONAL_SHEETS:
            spain = parse_sheet(book[s], f"{year} {s}")
            continue
        code = SHEET_COMMUNITY.get(s)
        if code is None:
            _fail(f"{year}: unknown sheet {s!r}")
        if code in comms:
            _fail(f"{year}: community {code} twice")
        comms[code] = parse_sheet(book[s], f"{year} {s}")
    if spain is None:
        _fail(f"{year}: no national sheet")
    if set(comms) != set(COMMUNITIES):
        _fail(f"{year}: communities missing: {sorted(set(COMMUNITIES) - set(comms))}")
    return {"year": year, "status": status, "spain": spain, "communities": dict(sorted(comms.items()))}


def cross_sex(top: list[list], own: set[str], other: set[str]) -> list[str]:
    """The names of a list that are in the national list of the other sex and not in its own."""
    return [n for n, _ in top if n in other and n not in own]


def apply_errata(parsed: dict, errata=ERRATA) -> list[dict]:
    """Check one parsed year against the rules and ERRATA, null what ERRATA names (a total, a list) in place, and return
    the year's errata entries. Raises on an anomaly ERRATA does not list and on an entry the file no longer bears out."""
    year = parsed["year"]
    mine = {(c, s, w): p for y, c, s, w, p in errata if y == year}
    national = {s: {n for n, _ in parsed["spain"][s]["top"]} for s in SEXES}
    for sex in SEXES:
        if len(parsed["spain"][sex]["top"]) < SPAIN_TOP:
            _fail(f"{year} Spain {sex}: {len(parsed['spain'][sex]['top'])} names, {SPAIN_TOP} expected")
    out, used = [], set()

    def hit(code, sex, what, anomaly: bool, published, detail: str) -> bool:
        """True when ERRATA lists this anomaly (it is recorded); fails on an anomaly it does not list and on an entry
        the file no longer bears out."""
        key = (code, sex, what)
        if key not in mine:
            if anomaly:
                _fail(f"{year} community {code} {sex}: {detail}, and ERRATA does not list it")
            return False
        used.add(key)
        if not anomaly or mine[key] != published:
            _fail(f"{year} community {code} {sex}: ERRATA lists a {what} typo ({mine[key]!r}) the file no longer has "
                  f"({published!r}): remove the entry")
        out.append({"year": year, "community": code, "sex": sex, "what": what, "published": published})
        return True

    for code, c in parsed["communities"].items():
        m, f = c["m"]["total"], c["f"]["total"]
        ratio = m / f if f else float("inf")
        typo = not SEX_RATIO[0] <= ratio <= SEX_RATIO[1]
        if typo and not any((code, s, "total") in mine for s in SEXES):
            _fail(f"{year} community {code}: boys ÷ girls is {ratio:.2f}, outside {SEX_RATIO}, and ERRATA does not "
                  "list either total")
        for sex in SEXES:
            if (code, sex, "total") in mine and hit(code, sex, "total", typo, c[sex]["total"], f"boys ÷ girls {ratio:.2f}"):
                c[sex]["total"] = None
        for sex, other in (("m", "f"), ("f", "m")):
            top = c[sex]["top"]
            wrong = cross_sex(top, national[sex], national[other])
            if hit(code, sex, "list", bool(wrong), top[0][0] if top else None, f"names of the other sex {wrong[:3]}"):
                c[sex]["top"] = None
                continue
            blanks = sum(1 for _, k in top if k is None)
            hit(code, sex, "counts", bool(blanks), blanks, f"{blanks} blank counts")
            if not COMMUNITY_LIST[0] <= len(top) <= COMMUNITY_LIST[1]:
                _fail(f"{year} community {code} {sex}: {len(top)} names")
    if missing := set(mine) - used:
        _fail(f"{year}: ERRATA entries the file no longer has: {sorted(missing)}")
    for sex in SEXES:
        totals = [c[sex]["total"] for c in parsed["communities"].values()]
        if None in totals:
            continue
        nat, added = parsed["spain"][sex]["total"], sum(totals)
        if not 0 <= nat - added <= NATIONAL_GAP * nat:
            _fail(f"{year} {sex}: Spain {nat:,} against the communities' {added:,}")
    return out


def combine_newborns(books: dict[int, dict]) -> dict:
    """The interim from the workbooks of each year (from FIRST_YEAR, without a gap)."""
    years = sorted(books)
    if not years or years != list(range(FIRST_YEAR, FIRST_YEAR + len(years))):
        _fail(f"newborn files must run from {FIRST_YEAR} without a gap: {years}")
    spain, comms, status, errata = {}, {}, {}, []
    for y in years:
        p = parse_book(books[y], y)
        errata += apply_errata(p)
        spain[str(y)], comms[str(y)] = p["spain"], p["communities"]
        if p["status"]:
            status[str(y)] = p["status"]
    return {"years": years, "status": status, "spain": spain, "communities": comms, "errata": errata}


# --- names by period of birth ---------------------------------------------------------------------------------------

def period_id(start: str | None, end: str | None, before: str | None) -> tuple[str, dict]:
    """("pre1930", {"to": 1929}) or ("1930", {"from": 1930, "to": 1939})."""
    if before:
        return f"pre{before}", {"id": f"pre{before}", "to": int(before) - 1}
    return start, {"id": start, "from": int(start), "to": int(end)}


def ranked_rows(rows: list[list], col: int, what: str, n: int, short_ok: bool) -> dict:
    """{"cohort", "top": [[name, count, ‰]]} of a triple at `col`: up to n ranked rows; fewer only with short_ok. The
    cohort is count × 1000 ÷ ‰ of the first row, and every row's ‰ must match count × 1000 ÷ cohort within
    PERMILLE_TOL."""
    top = []
    for r in rows:
        if not r or not (r[0] or "").strip().isdigit():
            continue
        cells = (r + [None] * 3)[col:col + 3]
        if cells[0] in (None, ""):
            continue
        if int(r[0]) != len(top) + 1:
            _fail(f"{what}: rank {r[0]} where {len(top) + 1} was expected")
        top.append([name(cells[0], what), count(cells[1], f"{what} count"), float(cells[2])])
    if len(top) > n or not top or (len(top) < n and not short_ok):
        _fail(f"{what}: {len(top)} names, {n} expected")
    if any(b[1] > a[1] for a, b in zip(top, top[1:])):
        _fail(f"{what}: counts are not in descending order")
    cohort = top[0][1] * 1000 / top[0][2]
    for nm, c, pm in top:
        if abs(c * 1000 / cohort - pm) > PERMILLE_TOL:
            _fail(f"{what}: {nm} {c} at {pm} ‰ is not of {cohort:,.0f} people")
    return {"cohort": round(cohort), "top": top}


def parse_spain_periods(rows: list[list], sex: str, errata=PERIOD_ERRATA) -> dict[str, dict]:
    """ESPAÑA_hombres / ESPAÑA_mujeres: {period id: ranked} of the 50 per period."""
    head = next((r for r in rows if any(_SPAIN_PERIOD.fullmatch((c or "").strip()) for c in r)), None)
    if head is None:
        _fail(f"Spain {sex}: no period header")
    fixes = {label: pid for s, label, pid in errata if s == sex}
    out = {}
    for col in range(1, len(head), 3):
        label = (head[col] or "").strip()
        if not label:
            continue
        m = _SPAIN_PERIOD.fullmatch(label)
        if not m:
            _fail(f"Spain {sex}: column {col} is {label!r}")
        pid = fixes.pop(label, None) or period_id(m.group(2), m.group(3), m.group(1))[0]
        out[pid] = ranked_rows(rows, col, f"Spain {sex} {pid}", SPAIN_PERIOD_TOP, False)
    if fixes:
        _fail(f"Spain {sex}: PERIOD_ERRATA labels the file no longer has: {sorted(fixes)}")
    return out


def parse_period_sheet(rows: list[list]) -> tuple[dict, dict[str, dict]]:
    """A NACIDOS … sheet: (its period, {sex: {code: ranked}}), code 01-52 or ABROAD, each read by the label in the first
    column of its triple only (INE repeats the label, sometimes shifted, in the third)."""
    title = " ".join(c or "" for c in (rows[0] if rows else []))
    m = _SHEET_PERIOD.search(title)
    if not m:
        _fail(f"a period sheet without «(nacidos …)» in its title: {title[:80]!r}")
    pid, period = period_id(m.group(2), m.group(3), m.group(1))
    starts = [(k, r[0].strip()) for k, r in enumerate(rows) if r and (r[0] or "").strip() in ("Hombres", "Mujeres")]
    if [s for _, s in starts] != ["Hombres", "Mujeres"]:
        _fail(f"{pid}: blocks {[s for _, s in starts]}, Hombres and Mujeres expected")
    out = {}
    for b, (k, label) in enumerate(starts):
        sex = "m" if label == "Hombres" else "f"
        end = starts[b + 1][0] if b + 1 < len(starts) else len(rows)
        head, block = rows[k], rows[k + 1:end]
        got = {}
        for col in range(1, len(head), 3):
            lab = (head[col] or "").strip()
            if not lab:
                continue
            code = lab[:2]
            if (code not in PROVINCES and code != ABROAD) or not lab[2:].lstrip().startswith("-"):
                _fail(f"{pid} {sex}: column {col} is {lab!r}, not a province")
            if code in got:
                _fail(f"{pid} {sex}: province {code} twice")
            got[code] = ranked_rows(block, col, f"{pid} {sex} {code}", PER_PROVINCE, pid == SHORT_PERIOD)
        if set(got) != set(PROVINCES) | {ABROAD}:
            _fail(f"{pid} {sex}: missing {sorted(set(PROVINCES) | {ABROAD} - set(got))}")
        out[sex] = dict(sorted(got.items()))
    return period, out


def combine_periods(book: dict[str, list]) -> dict:
    """The interim of nombres_por_fecha.xlsx."""
    for s in ("ESPAÑA_hombres", "ESPAÑA_mujeres"):
        if s not in book:
            _fail(f"{PERIOD_FILE} lacks the sheet {s}")
    date = vintage(book["ESPAÑA_hombres"])
    spain = {"m": parse_spain_periods(book["ESPAÑA_hombres"], "m"), "f": parse_spain_periods(book["ESPAÑA_mujeres"], "f")}
    periods, provinces, abroad = [], {}, {"m": {}, "f": {}}
    for s, rows in book.items():
        if not s.startswith("NACIDOS"):
            continue
        if vintage(rows) != date:
            _fail(f"{s} is of another date")
        period, by = parse_period_sheet(rows)
        periods.append(period)
        for sex, codes in by.items():
            for code, ranked in codes.items():
                if code == ABROAD:
                    abroad[sex][period["id"]] = ranked
                else:
                    provinces.setdefault(code, {"m": {}, "f": {}})[sex][period["id"]] = ranked
    periods.sort(key=lambda p: p.get("from", 0))
    ids = [p["id"] for p in periods]
    for sex in SEXES:
        if sorted(spain[sex]) != sorted(ids):
            _fail(f"Spain {sex}: periods {sorted(spain[sex])}, the sheets {ids}")
        for pid in ids:
            added = sum(p[sex][pid]["cohort"] for p in provinces.values()) + abroad[sex][pid]["cohort"]
            whole = spain[sex][pid]["cohort"]
            if abs(added - whole) > COHORT_TOL * whole:
                _fail(f"{pid} {sex}: provinces and abroad add up to {added:,}, Spain {whole:,}")
    return {"date": date, "periods": periods, "spain": spain, "provinces": dict(sorted(provinces.items())),
            "abroad": abroad}


_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"]
_LICENCE = ("CC BY 4.0 (INE legal notice): cite «Elaboración propia con datos extraídos del sitio web del INE: "
            "www.ine.es» and the date of the data; INE does not endorse this map")


class IneNombresNacidos(Source):
    info = SourceInfo(
        id="ine_nombres_nacidos",
        title="Nacimientos según el nombre del nacido: the 100 names most given to boys and to girls in Spain and the 10 "
        "of each community, every year from 2000",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE,
        license=_LICENCE,
        description="From the vital statistics of births (Estadística de nacimientos): each year's 100 most frequent "
        "names of the boys and of the girls born in Spain, the 10 of each autonomous community and city, and the births "
        "of each sex. INE publishes nothing finer than a community. Names in capitals without accents; compound names "
        "without their particles. INE's typos in some community totals and lists are kept as published and listed.",
        used_for=["Baby names lens and the names panel", "Unciv mod: spy names", "What's new"],
    )

    def files(self) -> list[str]:
        """The newborn files cached, from FIRST_YEAR up to the first missing year."""
        out, y = [], FIRST_YEAR
        while (self.raw_dir / NEWBORN_FILE.format(yy=y % 100)).exists():
            out.append(NEWBORN_FILE.format(yy=y % 100))
            y += 1
        return out

    def fetch(self, force=False):
        y = FIRST_YEAR
        while True:
            f = NEWBORN_FILE.format(yy=y % 100)
            try:
                self.download(BASE + f, f, force=force, expect_binary=True, cafile=FNMT_COMPONENTES)
            except urllib.error.HTTPError as e:
                if e.code != 404 or y == FIRST_YEAR:
                    raise
                print(f"    newborn names: {FIRST_YEAR}-{y - 1} (INE has no {f} yet)")
                return
            except OfflineError:
                if y == FIRST_YEAR:
                    raise
                return
            y += 1

    def process(self):
        files = self.files()
        books = {FIRST_YEAR + k: sheets(self.raw_dir / f) for k, f in enumerate(files)}
        data = combine_newborns(books)
        y0, y1 = data["years"][0], data["years"][-1]
        print(f"    newborn names {y0}-{y1}: {len(data['errata'])} typos of INE's kept as listed in ERRATA; provisional "
              f"{sorted(k for k, v in data['status'].items() if v == 'provisional')}")
        return {"vintage": f"INE Estadística de nacimientos, names of the newborns {y0}-{y1}", "_files": files, **data}


class IneNombresDecada(Source):
    info = SourceInfo(
        id="ine_nombres_decada",
        title="Nombres más frecuentes por fecha de nacimiento: the names of Spain's residents by period of birth, in "
        "Spain and by province of birth",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE,
        license=_LICENCE,
        description="From the annual population census on 1 January: the 50 most frequent names of the men and of the "
        "women living in Spain, by period of birth (before 1930, each decade, 2020-2024), and the 20 of those born in "
        "each province and of those born abroad, with the count and ‰ of each. These are the people alive and resident "
        "on that date, not the births of the time. INE leaves out names of fewer than 5 people.",
        used_for=["Names by decade lens and the names panel", "The game «¿De qué década?»"],
    )

    def files(self) -> list[str]:
        return [PERIOD_FILE]

    def fetch(self, force=False):
        self.download(BASE + PERIOD_FILE, PERIOD_FILE, force=force, expect_binary=True, cafile=FNMT_COMPONENTES)

    def process(self):
        data = combine_periods(sheets(self.raw_dir / PERIOD_FILE))
        day, month, year = data["date"][8:], data["date"][5:7], data["date"][:4]
        print(f"    names by period of birth on {data['date']}: {len(data['periods'])} periods, "
              f"{len(data['provinces'])} provinces and abroad")
        return {"vintage": f"INE Nombres más frecuentes por fecha de nacimiento (Censo anual de población), "
                           f"{int(day)} {_MONTHS[int(month) - 1]} {year}", "_files": self.files(), **data}
