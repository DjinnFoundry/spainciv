"""What people in Spain are doing at each moment of the day, by autonomous community: INE's Encuesta de Empleo del
Tiempo (EET), from its microdata (DECISIONS F228, F229).

Each person aged 10 and over of a sampled household fills one diary for one assigned day, in 144 slots of ten minutes
from 06:00 to 05:50 of the next morning, on the local clock. The public microdata of a wave (WAVES) hold the
household file (DHOGAR, with the autonomous community CAUT; code 18 is Ceuta and Melilla together) and the diary file
(DIARIO2: one line per diary and slot, with the quarter TRIM, the day of the week DDIASEM, the main activity APRIN
and the person's weight FACTORF). Both are fixed-width text; the record layout is in the wave's `disreg` workbook.

INE publishes its rhythms of the day (table 3.1) for Spain only, and the communities (table 7.1a) only as the share
who do an activity at some point of the day. The community rhythms are our estimate from the microdata, with INE's
own estimator: for a day type, Σ_t a_t·(Σ w·y / Σ w) over the strata t = Monday to Thursday, Friday, Saturday and
Sunday, with a = 4/7, 1/7, 1/7, 1/7 for an average day (DAY_TYPES). `process` recomputes every cell of tables 3.1
(the three day types, the slot that starts each hour, the ten one-digit activity groups) and 7.1a (the 18 units and
Spain, the ten groups) and fails if any differs from INE's published decimal, which checks the parsing, the weights,
the day-type shares and the community codes at once.

Standard errors: households as clusters (survey.py), each household × day type its own cluster (five households
filled diaries on two day types). The public file has no strata or sections, so the error is too small; it is
multiplied by the square root of a design effect, the pooled ratio of INE's own standard errors of the community
participation shares (table 08005, coefficients of variation) to ours, over its 171 cells (`design_effect`). Table
08003 (the national rhythms' errors) is not used: its errors fall below the binomial floor of the sample at some
hours and run 0.02 to 39 times ours.

The meal against the sun: the "centre of the midday meal" is the weighted mean time of the slots spent eating (021)
between MEAL_WINDOW, an average day, by season (SEASONS: quarters 2 and 3 of 2010, April to September, on summer time;
quarter 1 of 2010, January to March, 86 of its 90 days on winter time; quarter 4 of 2009 mixes both and is left out
of the split).

A new wave (INE lists the 2024-2025 survey for 16 December 2026) gets its own WAVES entry and the same exact
validation; `fetch` reads INE's operation page and release calendar, and `process` records the newest wave they
name, so `spain_un_dia.check` can say the map is behind.
"""

from __future__ import annotations

import io
import math
import re
import zipfile
from collections import defaultdict
from html.parser import HTMLParser

from ...core.source import Source, SourceInfo
from .ine import LICENSE
from .provinces import COMMUNITIES
from .survey import Moments, Z, cluster, ratio, stratified
from .tls import FNMT_COMPONENTES

ID = "ine_eet"
NATION = "ES"
JAXI = ("https://www.ine.es/jaxi/Datos.htm?path=/{path}/{page}/l0/&file={file}&isPx=true&L=0&fromTabla=1"
        "&formatoVisible=1&oper=152&sel_oper=1&{criteria}&periodo=-2147483648~0&{layout}&numCri=-1&consulsele=Consultar")
OPERATION = ("https://www.ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736176815&menu=resultados"
             "&idp=1254735976608")
CALENDAR = "https://www.ine.es/dynt3/Calendario/calenHTML.htm"
METHOD = "https://www.ine.es/metodologia/t25/t25304471.pdf"

# The four activities of the map, as prefixes of the three-digit activity code (the survey's Anexo I, METHOD): sleep
# (011), meals (021), the whole of group 1, paid work (its main and second jobs, the breaks in them and job search),
# and the two-digit group 82, television, DVD or video.
ACTIVITIES = {"duerme": ("011",), "come": ("021",), "trabaja": ("1",), "tele": ("82",)}
GROUPS = [str(g) for g in range(10)]  # INE's one-digit activity groups, the columns of tables 3.1, 7.1a and 08005
SLOTS = 144
FIRST = 6 * 60  # minutes after midnight at which slot 1 starts
STEP = 10
MEAL_WINDOW = (12 * 60, 17 * 60)  # the midday meal: eating slots that start from 12:00 to before 17:00 (our convention)
# Day types → stratum → share of the average day. Strata are DDIASEM codes, Monday to Thursday pooled as INE pools them.
STRATA = {"1": "lunes-jueves", "2": "lunes-jueves", "3": "lunes-jueves", "4": "lunes-jueves",
          "5": "viernes", "6": "sabado", "7": "domingo"}
DAY_TYPES = {
    "todos": {"lunes-jueves": 4 / 7, "viernes": 1 / 7, "sabado": 1 / 7, "domingo": 1 / 7},
    "lunes-jueves": {"lunes-jueves": 1.0},
    "viernes-domingo": {"viernes": 1 / 3, "sabado": 1 / 3, "domingo": 1 / 3},
}
# Table 3.1's names of the day types.
DAY_TYPE_NAMES = {"todos": "Todos los días", "lunes-jueves": "Lunes a jueves", "viernes-domingo": "Viernes a domingo"}
BOTH_SEXES = "Ambos sexos"
INE_TOTAL = "TOTAL"
CEUTA_MELILLA = "Ciudades autónomas de Ceuta y de Melilla"

WAVES = {
    "2009-2010": {
        "microdata": "https://www.ine.es/ftp/microdatos/emptiem/datos_emptiem0910.zip",
        "layout": "https://www.ine.es/ftp/microdatos/emptiem/disreg_emptiem0910.zip",
        "households_file": "DHOGAR.TXT", "diaries_file": "DIARIO2.TXT",
        # 0-based [start, end) columns, from the wave's record layout
        "household": {"id": (0, 5), "region": (5, 7)},
        "diary": {"id": (0, 5), "person": (5, 7), "quarter": (7, 8), "weekday": (8, 9), "slot": (9, 12),
                  "activity": (12, 15), "weight": (28, 44)},
        "weight_decimals": 10,
        "diaries": 19295,
        "jaxi": "t25/e447/a2009-2010",
        # The survey's units: the 17 communities with INE's codes (provinces.COMMUNITIES) and 18, Ceuta and Melilla
        # together, as both the microdata (CAUT 18) and INE's tables group them.
        "units": {**{c: [c] for c in COMMUNITIES if c not in ("18", "19")}, "18": ["18", "19"]},
        # Quarter → season of the meal against the sun; the quarter left out mixes the two clocks.
        "seasons": {"2": "summer", "3": "summer", "1": "winter"},
        "season_days": {"summer": ("2010-04-01", "2010-09-30"), "winter": ("2010-01-01", "2010-03-31")},
        "tables": {
            "3.1": {"page": "p03", "file": "3.1.px", "criteria": {"cri0": (0, 0), "cri1": (3, 5), "cri2": (6, 29),
                                                                   "cri3": (30, 39)},
                    "layout": "columns=3&columns=p_per&rows=0&rows=1&rows=2"},
            "7.1a": {"page": "p07", "file": "7.1a.px", "criteria": {"cri0": (0, 0), "cri1": (3, 21), "cri2": (22, 31)},
                     "layout": "columns=2&rows=0&rows=1"},
            "08005": {"page": "p08", "file": "08005.px", "criteria": {"cri0": (0, 18), "cri1": (19, 28)},
                      "layout": "columns=1&rows=0"},
        },
    },
}
WAVE = "2009-2010"


def table_url(wave: dict, table: str) -> str:
    spec = wave["tables"][table]
    criteria = "&".join(f"{k}={i}" for k, (lo, hi) in spec["criteria"].items() for i in range(lo, hi + 1))
    return JAXI.format(path=wave["jaxi"], page=spec["page"], file=spec["file"], criteria=criteria, layout=spec["layout"])


def slot_start(k: int) -> int:
    """Minutes after midnight at which slot k (0-based) starts, 0..1439 (slot 108 is 00:00)."""
    return (FIRST + STEP * k) % 1440


def slot_label(k: int) -> str:
    """"HH:MM" of slot k's start, with midnight as table 3.1 writes it ("24:00")."""
    m = slot_start(k)
    return "24:00" if m == 0 else f"{m // 60:02d}:{m % 60:02d}"


def meal_slots() -> list[int]:
    lo, hi = MEAL_WINDOW
    return [k for k in range(SLOTS) if FIRST + STEP * k >= lo and FIRST + STEP * k < hi]


def wave_name(digits: str) -> str:
    """"0910" → "2009-2010": the four digits of a microdata file name."""
    a, b = int(digits[:2]), int(digits[2:])
    century = 1900 if a > 50 else 2000
    return f"{century + a}-{century + b + (100 if b < a else 0)}"


def published_waves(html: str) -> list[str]:
    """The waves whose microdata INE's operation page links (datos_emptiem0910.zip → "2009-2010"), oldest first."""
    return sorted({wave_name(d) for d in re.findall(r"datos_emptiem(\d{4})\.zip", html)})


def announced_waves(html: str) -> list[dict]:
    """The releases of the survey on INE's calendar page: [{wave "2024-2025", day, month (Spanish)}] for each row that
    names the Encuesta de Empleo del Tiempo and a period "2024/2025"."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S):
        cells = [re.sub(r"<[^>]+>|\s+", " ", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
        if len(cells) >= 4 and "Empleo del Tiempo" in cells[2]:
            m = re.fullmatch(r"(\d{4})/(\d{4})", cells[3])
            if m and cells[0].isdigit():
                out.append({"wave": f"{m[1]}-{m[2]}", "day": int(cells[0]), "month": cells[1]})
    return out


# --- INE's published tables --------------------------------------------------------------------------------------


class _Table(HTMLParser):
    """The cells of a jaxi Datos.htm table (id tablaDatosPx): the column names of its head, then each body row as
    (row headers from the outermost level, [cell texts]); a header row of level N (class "sN") replaces levels ≥ N."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.columns, self.rows = [], []
        self._in, self._cell, self._text, self._level, self._path, self._values = False, None, [], 0, [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table" and a.get("id") == "tablaDatosPx":
            self._in = True
        if not self._in:
            return
        if tag in ("th", "td"):
            self._close_cell()
            cls = (a.get("class") or "").split()
            if tag == "th" and a.get("scope") == "col":
                self._cell = "col"
            elif tag == "th" and a.get("scope") == "row":
                self._flush()
                self._level = next((int(c[1:]) for c in cls if re.fullmatch(r"s\d+", c)), 0)
                self._cell = "row"
            elif tag == "td" and "sd" in cls:
                self._cell = "value"
            self._text = []
        elif tag == "tr":
            self._close_cell()

    def handle_endtag(self, tag):
        if not self._in:
            return
        if tag in ("th", "td", "tr", "thead"):
            self._close_cell()
        if tag == "table":
            self._flush()
            self._in = False

    def handle_data(self, data):
        if self._in and self._cell:
            self._text.append(data)

    def _close_cell(self):
        kind, text = self._cell, " ".join("".join(self._text).split())
        self._cell, self._text = None, []
        if kind == "col":
            self.columns.append(text)
        elif kind == "row":
            self._path = self._path[:self._level] + [text]
            self._values = []
        elif kind == "value" and self._values is not None:
            self._values.append(text)

    def _flush(self):
        self._close_cell()
        if self._values:
            self.rows.append((tuple(self._path), self._values))
        self._values = None


def cell_value(text: str) -> float | None:
    """A cell of an INE table as a number: "36,9" → 36.9; "." (zero) → 0.0; a flagged "-0,1" (a figure of low
    reliability, INE marks it with a minus) → 0.1; ".." or empty → None."""
    t = text.strip()
    if t in ("", ".."):
        return None
    if t == ".":
        return 0.0
    return abs(float(t.replace(".", "").replace(",", ".")))


def jaxi_table(html: str) -> dict[tuple, dict[str, float | None]]:
    """A Datos.htm table as {row path: {column: value}}; columns named by their leading code when they have one
    ("0 Cuidados personales" → "0")."""
    p = _Table()
    p.feed(html)
    p.close()
    if not p.rows:
        raise RuntimeError("INE table: no data rows (the page format changed?)")
    cols = [c.split(" ", 1)[0] if re.match(r"\d+ ", c) else c for c in p.columns]
    out = {}
    for path, values in p.rows:
        if len(values) != len(cols):
            raise RuntimeError(f"INE table: row {path} has {len(values)} cells for {len(cols)} columns")
        out[path] = dict(zip(cols, (cell_value(v) for v in values)))
    return out


def unit_of_name(name: str) -> str:
    """A unit's code from the name INE's tables give it."""
    if name == INE_TOTAL:
        return NATION
    if name == CEUTA_MELILLA:
        return "18"
    for code, (ine_name, _) in COMMUNITIES.items():
        if ine_name == name and code not in ("18", "19"):  # INE's tables give Ceuta and Melilla only together
            return code
    raise RuntimeError(f"INE table: unknown community {name!r}")


# --- the microdata -----------------------------------------------------------------------------------------------


def field(line: str, span: tuple[int, int]) -> str:
    return line[span[0]:span[1]]


def household_units(lines, wave: dict) -> dict[str, str]:
    """household id → unit code, from the household file's lines."""
    region_unit = {r: u for u, rs in wave["units"].items() for r in rs}
    out = {}
    for line in lines:
        if not line.strip():
            continue
        h, region = field(line, wave["household"]["id"]), field(line, wave["household"]["region"])
        if region not in region_unit:
            raise RuntimeError(f"{ID}: household {h} in unknown region {region!r}")
        out[h] = region_unit[region]
    return out


def diaries(lines, wave: dict):
    """The diaries of the diary file, streamed: (household, person, quarter, weekday, weight, codes), `codes` the 144
    activity codes in slot order. Fails on a diary without its 144 slots or whose fields change between its lines."""
    f, scale = wave["diary"], 10 ** wave["weight_decimals"]
    cur, head, codes = None, None, []

    def done():
        if len(codes) != SLOTS:
            raise RuntimeError(f"{ID}: diary {cur} has {len(codes)} slots")
        return (*cur, *head, codes)

    for line in lines:
        if not line.strip():
            continue
        key = (field(line, f["id"]), field(line, f["person"]))
        here = (field(line, f["quarter"]), field(line, f["weekday"]), int(field(line, f["weight"])) / scale)
        if key != cur:
            if cur is not None:
                yield done()
            cur, head, codes = key, here, []
        elif here != head:
            raise RuntimeError(f"{ID}: diary {key} changes quarter, day or weight between slots")
        if int(field(line, f["slot"])) != len(codes) + 1:
            raise RuntimeError(f"{ID}: diary {key} slot {field(line, f['slot'])} out of order")
        codes.append(field(line, f["activity"]))
    if cur is not None:
        yield done()


def doing(codes: list[str], prefixes: tuple[str, ...]) -> list[int]:
    """1 in each slot whose activity code starts with one of `prefixes`, else 0."""
    return [int(c.startswith(prefixes)) for c in codes]


class Tally:
    """Per unit and stratum, the moments (survey.Moments) of K variables at once: each cluster (household × stratum)
    adds its Σ w·y of every variable and its Σ w. `cell(unit, k, day_type)` is a share and its standard error; the
    unit NATION is every unit together, and `rest(unit, …)` is NATION less the unit."""

    def __init__(self, k: int):
        self.k = k
        self._clusters: dict[tuple, list] = {}

    def add(self, unit: str, household: str, stratum: str, w: float, ys: list[float]):
        c = self._clusters.get((household, stratum))
        if c is None:
            c = self._clusters[(household, stratum)] = [unit, 0.0, 0, [0.0] * self.k]
        elif c[0] != unit:
            raise RuntimeError(f"{ID}: household {household} in two units")
        c[1] += w
        c[2] += 1
        acc = c[3]
        for i, y in enumerate(ys):
            if y:
                acc[i] += w * y

    def close(self):
        """Sum the clusters into per-(unit, stratum) vectors: [m, n, W, WW, Y[k], YY[k], YW[k]]."""
        self.sums: dict[tuple[str, str], list] = {}
        for (_, stratum), (unit, w, n, ys) in self._clusters.items():
            for u in (unit, NATION):
                s = self.sums.get((u, stratum))
                if s is None:
                    s = self.sums[(u, stratum)] = [0, 0, 0.0, 0.0, [0.0] * self.k, [0.0] * self.k, [0.0] * self.k]
                s[0] += 1
                s[1] += n
                s[2] += w
                s[3] += w * w
                Y, YY, YW = s[4], s[5], s[6]
                for i, y in enumerate(ys):
                    if y:
                        Y[i] += y
                        YY[i] += y * y
                        YW[i] += y * w
        self._clusters = {}
        return self

    def moments(self, unit: str, stratum: str, k: int) -> Moments:
        s = self.sums.get((unit, stratum))
        if s is None:
            return Moments()
        return Moments(s[0], s[1], s[4][k], s[2], s[5][k], s[6][k], s[3])

    def cell(self, unit: str, k: int, day_type: str, rest: bool = False) -> tuple[float, float]:
        parts = []
        for stratum, a in DAY_TYPES[day_type].items():
            m = self.moments(NATION, stratum, k) - self.moments(unit, stratum, k) if rest else self.moments(unit, stratum, k)
            parts.append((a, m))
        return stratified(parts)


def meal_centre(clusters: list[tuple[str, float, float, float]], day_type: str = "todos") -> tuple[float, float]:
    """(centre in minutes after midnight, its standard error) of the midday meal: the ratio of the average
    day's eating time-stamps to its eating slots, from clusters (stratum, Σ w·T, Σ w·X, Σ w) with T the sum of the
    eating slots' midpoints and X their number in each diary. Linearised: in each stratum the variable u = T − c·X,
    so V(c) = Σ_t a_t²·V_t(u) / B², B = Σ_t a_t·Σ w·X / Σ w (survey.py)."""
    by: dict[str, list] = defaultdict(list)
    for stratum, t, x, w in clusters:
        by[stratum].append((t, x, w))
    shares = DAY_TYPES[day_type]
    if missing := [s for s in shares if not by[s]]:
        raise RuntimeError(f"{ID}: no diaries for the meal in {missing}")
    a_tot = sum(a * sum(t for t, _, _ in by[s]) / sum(w for _, _, w in by[s]) for s, a in shares.items())
    b_tot = sum(a * sum(x for _, x, _ in by[s]) / sum(w for _, _, w in by[s]) for s, a in shares.items())
    c = a_tot / b_tot
    var = 0.0
    for s, a in shares.items():
        m = Moments()
        for t, x, w in by[s]:
            m += cluster(t - c * x, w)
        var += a * a * ratio(m)[1]
    return c, math.sqrt(var) / b_tot


# --- the source --------------------------------------------------------------------------------------------------


def check_published(name: str, ours: dict, published: dict) -> float:
    """The largest gap, in tenths of a point, between our shares (0..1) rounded to INE's one decimal and INE's
    published cells; raises when any cell differs."""
    worst, bad = 0.0, []
    for key, pub in published.items():
        if pub is None:
            continue
        mine = round(ours[key] * 100, 1)
        gap = abs(mine - pub)
        worst = max(worst, gap)
        if gap > 1e-9:
            bad.append(f"{key}: ours {mine}, INE {pub}")
    if bad:
        raise RuntimeError(f"{ID}: table {name}: {len(bad)} cells differ from INE's ({'; '.join(bad[:5])})")
    return round(worst, 3)


class IneEet(Source):
    info = SourceInfo(
        id=ID,
        title="What people do at each moment of the day, by autonomous community (Encuesta de Empleo del Tiempo "
        "2009-2010, microdata and tables 3.1, 7.1a and 08005)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736176815&menu=resultados"
        "&idp=1254735976608",
        license=LICENSE,
        description="The diaries of 19,295 people aged 10 and over (2009-2010), each one day in 144 ten-minute slots "
        "on the local clock, from INE's public microdata (DHOGAR and DIARIO2). From them, for each autonomous community "
        "(Ceuta and Melilla together, as INE groups them), the share of people sleeping, eating, in paid work or "
        "watching television at each slot, for an average day, Monday to Thursday and Friday to Sunday, with INE's own "
        "estimator; every cell of INE's national rhythms (table 3.1) and of the community participation shares (table "
        "7.1a) must come out to the published decimal. Standard errors with households as clusters, multiplied by the "
        "square root of a design effect from INE's own errors (table 08005). Also the weighted mean time of the "
        "midday meal by community and season.",
        used_for=["«A day in Spain» lens and panel", "«The meal and the sun» view", "Advisors: the meal and the clock"],
    )

    @property
    def wave(self) -> dict:
        return WAVES[WAVE]

    @staticmethod
    def _name(url: str) -> str:
        return url.rsplit("/", 1)[1]

    @staticmethod
    def _table_file(table: str) -> str:
        return f"tabla_{table}.html"

    def _get(self, url: str, name: str, **kw):
        return self.download(url, name, cafile=FNMT_COMPONENTES, **kw)  # ine.es chains to the FNMT's root

    def fetch(self, force=False):
        w = self.wave
        self._get(w["microdata"], self._name(w["microdata"]), force=force, expect_binary=True)
        self._get(w["layout"], self._name(w["layout"]), force=force, expect_binary=True)
        for table in w["tables"]:
            self._get(table_url(w, table), self._table_file(table), force=force)
        # Discovery pages: read again on every fetch, so a new wave shows up (unless offline).
        self._get(OPERATION, "operacion.html", force=not self.offline)
        self._get(CALENDAR, "calendario.html", force=not self.offline)

    def _text(self, name: str) -> str:
        return (self.raw_dir / name).read_text(encoding="utf-8", errors="replace")

    def read(self):
        """(household → unit, the diaries) of the wave's microdata, the diaries streamed out of the zip."""
        w = self.wave
        with zipfile.ZipFile(self.raw_dir / self._name(w["microdata"])) as z:
            with z.open(w["households_file"]) as f:
                units = household_units(io.TextIOWrapper(f, encoding="latin-1"), w)
            with z.open(w["diaries_file"]) as f:
                out = list(diaries(io.TextIOWrapper(f, encoding="latin-1"), w))
        return units, out

    def process(self):
        w = self.wave
        units, rows = self.read()
        if len(rows) != w["diaries"]:
            raise RuntimeError(f"{ID}: {len(rows)} diaries, the wave has {w['diaries']}")
        return summarise(units, rows, w, {t: jaxi_table(self._text(self._table_file(t))) for t in w["tables"]},
                         published_waves(self._text("operacion.html")), announced_waves(self._text("calendario.html")),
                         files=[self._name(w["microdata"]), *(self._table_file(t) for t in w["tables"])])


def summarise(units: dict[str, str], rows: list, wave: dict, tables: dict, published: list[str],
              announced: list[dict], files: list[str] | None = None) -> dict:
    """The interim from the parsed microdata and INE's tables: validation, design effect, the four activities' shares,
    errors and verdicts by unit, day type and slot, and the meal centres by unit and season."""
    unit_codes = [*wave["units"], NATION]
    acts = list(ACTIVITIES)
    hourly = list(range(0, SLOTS, 6))  # the slots that start each hour, table 3.1's rows
    # Variables: the four activities × 144 slots; the ten groups at each hour (3.1); the ten groups during the day (7.1a).
    n_act, n_hour = len(acts) * SLOTS, len(GROUPS) * len(hourly)
    tally = Tally(n_act + n_hour + len(GROUPS))
    lunch: dict[tuple[str, str], dict] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    season_diaries: dict[tuple[str, str], int] = defaultdict(int)
    meal = meal_slots()
    mids = {k: slot_start(k) + STEP / 2 for k in meal}
    seen_codes: dict[str, set] = {a: set() for a in acts}
    diaries_by: dict[str, int] = defaultdict(int)
    households_by: dict[str, set] = defaultdict(set)
    for h, _, quarter, weekday, weight, codes in rows:
        unit, stratum = units[h], STRATA[weekday]
        groups = [c[0] for c in codes]
        ys: list[float] = []
        for a in acts:
            row = doing(codes, ACTIVITIES[a])
            ys += row
            seen_codes[a] |= {c for c, y in zip(codes, row) if y}
        ys += [int(groups[k] == g) for g in GROUPS for k in hourly]
        ys += [int(g in groups) for g in GROUPS]
        tally.add(unit, h, stratum, weight, ys)
        diaries_by[unit] += 1
        households_by[unit].add(h)
        season = wave["seasons"].get(quarter)
        eating = [k for k in meal if codes[k].startswith(ACTIVITIES["come"])]
        for u in (unit, NATION) if season else ():  # everyone counts in Σ w, eating or not
            season_diaries[(u, season)] += 1
            c = lunch[(u, season)][(h, stratum)]
            c[0] += weight * sum(mids[k] for k in eating)
            c[1] += weight * len(eating)
            c[2] += weight
    tally.close()
    diaries_by[NATION] = len(rows)
    households_by[NATION] = set(units)

    # Exact validation against INE's tables.
    t31 = tables["3.1"]
    ours31, pub31 = {}, {}
    for dt, dname in DAY_TYPE_NAMES.items():
        for j, k in enumerate(hourly):
            for gi, g in enumerate(GROUPS):
                key = (dt, slot_label(k), g)
                ours31[key] = tally.cell(NATION, n_act + gi * len(hourly) + j, dt)[0]
                pub31[key] = t31[(BOTH_SEXES, dname, slot_label(k))][g]
    t71 = tables["7.1a"]
    ours71, pub71, se71 = {}, {}, {}
    for path, cols in t71.items():
        u = unit_of_name(path[-1])
        for gi, g in enumerate(GROUPS):
            est, se = tally.cell(u, n_act + n_hour + gi, "todos")
            ours71[(u, g)], se71[(u, g)], pub71[(u, g)] = est, se, cols[g]
    if set(u for u, _ in ours71) != set(unit_codes):
        raise RuntimeError(f"{ID}: table 7.1a has units {sorted({u for u, _ in ours71})}")
    validation = {"3.1": check_published("3.1", ours31, pub31), "7.1a": check_published("7.1a", ours71, pub71)}
    deff = design_effect(tables["08005"], pub71, se71)
    inflate = math.sqrt(deff["deff"])

    out_units = {}
    for u in unit_codes:
        share, margin, verdict = {}, {}, {}
        for dt in DAY_TYPES:
            share[dt], margin[dt], verdict[dt] = {}, {}, {}
            for ai, a in enumerate(acts):
                s_row, m_row, v_row = [], [], []
                for k in range(SLOTS):
                    p, se = tally.cell(u, ai * SLOTS + k, dt)
                    s_row.append(round(p * 1000))
                    m_row.append(round(Z * se * inflate * 1000))
                    if u == NATION:
                        continue
                    r, se_r = tally.cell(u, ai * SLOTS + k, dt, rest=True)
                    v_row.append(compare(p, se * inflate, r, se_r * inflate))
                share[dt][a], margin[dt][a] = s_row, m_row
                if u != NATION:
                    verdict[dt][a] = "".join(v_row)
        out_units[u] = {"diaries": diaries_by[u], "households": len(households_by[u]), "share": share,
                        "margin": margin, **({"verdict": verdict} if u != NATION else {})}

    out_lunch = {}
    for u in unit_codes:
        out_lunch[u] = {}
        for season in ("summer", "winter"):
            clusters = [(stratum, t, x, w) for (_, stratum), (t, x, w) in lunch[(u, season)].items()]
            c, se = meal_centre(clusters)
            out_lunch[u][season] = {"centre": round(c, 1), "margin": round(Z * se * inflate, 1),
                                    "diaries": season_diaries[(u, season)]}

    latest = max([WAVE, *published], key=lambda s: s[:4])
    newest_announced = max(announced, key=lambda a: a["wave"][:4], default=None)
    return {
        "vintage": f"INE Encuesta de Empleo del Tiempo {WAVE}",
        "_files": files or [],
        "wave": WAVE, "latest_published": latest,
        "announced": newest_announced,
        "first": slot_label(0), "step": STEP, "slots": SLOTS,
        "activities": [{"id": a, "codes": sorted(seen_codes[a])} for a in acts],
        "day_types": list(DAY_TYPES), "meal_window": [MEAL_WINDOW[0], MEAL_WINDOW[1]],
        "seasons": wave["season_days"],
        "units": out_units, "lunch": out_lunch,
        "design_effect": deff, "validation": validation,
    }


ABOVE, BELOW, SAME = "+", "-", "0"


def compare(p: float, se: float, rest: float, se_rest: float) -> str:
    """ABOVE or BELOW when a unit's share differs from the rest of Spain's by more than Z × √(se² + se_rest²), the two
    being independent samples (different households); else SAME. The errors come inflated by the design effect."""
    gap = p - rest
    if abs(gap) <= Z * math.hypot(se, se_rest):
        return SAME
    return ABOVE if gap > 0 else BELOW


def design_effect(cvs: dict, published: dict, ours_se: dict) -> dict:
    """The pooled design effect Σ se_INE² / Σ se_ours² over the cells of table 08005 (coefficients of variation, in %,
    of the participation shares of table 7.1a) with a share above 0 and under 100 %; se_INE = CV × the published share. At least 1."""
    num = den = 0.0
    cells = 0
    for path, cols in cvs.items():
        u = unit_of_name(path[-1])
        for g in GROUPS:
            cv, p = cols.get(g), published.get((u, g))
            if cv is None or p is None or not 0 < p < 100 or cv == 0:
                continue
            num += (cv / 100 * p / 100) ** 2
            den += ours_se[(u, g)] ** 2
            cells += 1
    if not cells:
        raise RuntimeError(f"{ID}: table 08005 has no cell to set against ours")
    ratio_ = num / den
    return {"deff": round(max(1.0, ratio_), 2), "pooled": round(ratio_, 3), "table": "08005", "cells": cells}
