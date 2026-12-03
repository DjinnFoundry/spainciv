"""Census 2021 person microdata: INE's public, anonymised 10 % sample of households (DECISIONS F167, A169, E449, E450).

INE publishes «un fichero formado por todas las personas contenidas en una muestra del 10% de los hogares» of the
Censos de Población y Viviendas 2021, one zip of 1.3 GB with the same records in several formats. Only the
tab-separated member CSV/CensoPersonas_2021.tab is read (latin-1, quoted header, sorted by province), streamed one
province at a time. The record layout and its 43 codelists come in dr_CensoPersonas_2021.zip as a machine-readable
JSON (dr_CensoPersonas_2021.json): every code used here is checked against it, so a new release with other codes fails
instead of being misread. The file has no weights: households were drawn with equal probability, and people in
collective establishments (care homes, barracks, convents) are not in it.

INE has already protected the file: municipalities of 10,000 residents or fewer are recoded to a size class (CMUN
991-993), occupation and activity are given at two digits, armed forces are folded into other groups. This source keeps
even less (A169):

* **Kept, as coarse codes**: sex; the five-year age band (85 and over together; 15-year-olds go with 10-14, so no band
  straddles CHILD_AGE and a card with no education or activity never narrows its band); where the person was born, as this
  province, another province of the community, another community, a former Spanish territory or, for people born
  abroad, the continent; education in five groups (primary or less, lower secondary, upper secondary or intermediate
  vocational training, higher vocational training, university); activity in five (employed, unemployed, pension,
  which merges disability and retirement pensions so nothing hints at a disability, student, other inactive); a
  household code built from the person's own record (E450). For employed people, the two-digit CNO-11 occupation,
  whether they work for themselves or for others, and only the kind of household (`coarse_home`): an adult in work
  has more fields to repeat, and every extra field splits workers into rarer combinations that miss the rule below.
* **Never kept**: the dwelling and person ids (NVIV, NORDEN, used only to order and to keep one person per household),
  month and year of birth, exact age, country, any municipality, years of arrival, place of work or study, the
  dwelling, marital status, housemates' ages.
* **Left out**: people in municipalities of 10,000 residents or fewer (991-993); people with a shown field INE imputed
  (the *_MI flags of education, activity, occupation and situation, and of the partner, parent and other-relative
  links the household sentence comes from); employed people of unknown occupation (XX); anyone
  whose shown combination of fields occurs in fewer than K households of their own municipality, among the people who
  pass the rules above (counted over households, so siblings or flatmates who share a combination never protect each
  other) (stricter than counting over everybody, and over the municipality rather than the urban area).

For each identified municipality the interim keeps how many people of the sample live there (`sample`), how many of
them fall in each group of the draw (`strata`, counts only, for the builder's own stratified draw over an urban area),
how many pass the rules (`eligible`) and up to PER_MUNICIPALITY of them, from different households, drawn with the municipality's
code as seed so a rebuild of the same file is identical (E449). Even with the coarser fields of workers, the rule
keeps a larger share of children and pensioners than of workers (in the 2021 file 39.5 % of the identified
municipalities' sample works, 20.9 % of the eligible people, and 7.7 % of an unweighted draw), so the draw is
stratified: each group (sex × children, or sex × activity × age) gets its share of the PER_MUNICIPALITY places by the
sample, not by the eligible people, handed out in Sainte-Laguë order so every prefix of the kept list keeps the mix too.
"""

from __future__ import annotations

import csv
import io
import json
import random
import re
import zipfile
from collections import Counter

from ...core.source import Source, SourceInfo
from .ine import LICENSE
from .tls import FNMT_COMPONENTES

BASE = "https://www.ine.es/ftp/microdatos/censopv/cen21/"
PAGE = ("https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177108&menu=resultados"
        "&idp=1254735572981")
DATA_ZIP, LAYOUT_ZIP = "CensoPersonas_2021.zip", "dr_CensoPersonas_2021.zip"
MEMBER, LAYOUT, README = "CSV/CensoPersonas_2021.tab", "dr_CensoPersonas_2021.json", "Leeme.txt"
YEAR = 2021
K = 3  # a shown combination must occur in at least this many households of its municipality (A169)
PER_MUNICIPALITY = 30  # people kept per municipality, from different households (E449)
CHILD_AGE = 16  # under this age the census asks no education or activity: a child's card shows age, birth and home
AGE_BAND, TOP_BAND = 5, 85  # five-year bands, 85 and over together; band_years() moves the edge to CHILD_AGE
SMALL_MUNICIPALITIES = {"991", "992", "993"}  # INE's size classes for municipalities of 10,000 residents or fewer
MIN_MUNICIPALITY = 10_000

# Codes as the codelists of dr_CensoPersonas_2021.json give them; check_codes() fails when one is missing.
MEN, WOMEN = "1", "6"
BIRTH = {"2": "prov", "3": "prov", "4": "ccaa", "5": "esp", "6": "abroad"}  # T_RESNA
FORMER_TERRITORIES = "53"  # T_CPRO: «Antiguos territorios españoles»
CONTINENTS = {"1": "eu", "2": "af", "3": "am", "4": "as", "5": "oc"}  # first digit of a T_PAIS code
# T_CNEDA in five groups: primary or less, lower secondary, upper secondary, higher vocational, university
STUDY = {"01": 0, "02": 0, "03": 0, "04": 1, "05": 2, "06": 2, "07": 2, "08": 3, "09": 4, "10": 4, "11": 4, "12": 4}
ACTIVITY = {"1": "ocu", "2": "paro", "4": "pens", "5": "pens", "6": "inac", "7": "est"}  # T_RELAC
EMPLOYED = "ocu"
SITUATIONS = {"1": "own", "2": "own", "3": "others", "4": "others", "5": "other"}  # T_SITU: for themselves or others
NO_OCCUPATION = "XX"
IMPUTED = "1"  # T_IMPUT
# The partner, parent and other-relative links the household code is worked out from (E450): imputed, it is not shown.
HOUSEHOLD_IMPUTED = ("CON_MI", "MAD_MI", "PAD_MI", "OPA_MI")
PERSON_TYPES = ("C", "P", "M", "H", "N")  # T_TIPPE
NUCLEUS = {"1": "couple", "2": "couple_children", "3": "parent2", "4": "parent1"}  # T_TNUC
FIVE_OR_MORE, NOT_APPLICABLE = "5", "9"  # T_TAMHN
FOUR_OR_MORE = "4"  # T_NHIJO
HOUSEHOLD_NOT_FAMILY = "02"  # T_THG: «Hogar multipersonal pero que no forma familia»
HOUSEHOLD_ONE_FAMILY = ("03", "04", "05", "06")  # T_THG: one family, nobody else
CODELISTS = {"T_RESNA": BIRTH, "T_CNEDA": STUDY, "T_RELAC": ACTIVITY, "T_SITU": SITUATIONS, "T_TIPPE": PERSON_TYPES,
             "T_TNUC": NUCLEUS, "T_SEXO": (MEN, WOMEN), "T_IMPUT": (IMPUTED,), "T_CNO": (NO_OCCUPATION,),
             "T_TAMHN": (FIVE_OR_MORE,), "T_NHIJO": (FOUR_OR_MORE,),
             "T_THG": (HOUSEHOLD_NOT_FAMILY, *HOUSEHOLD_ONE_FAMILY),
             "T_MUNI": SMALL_MUNICIPALITIES, "T_CPRO": (FORMER_TERRITORIES,)}

# Columns read; nothing else of the record is touched.
COLUMNS = ("CPRO", "CMUN", "NVIV", "NORDEN", "VAREDAD", "SEXO", "PNACIM", "CPRO_NAC", "RESI_NACIM", "ESREAL_CNEDA",
           "RELA", "OCU63", "SITU", "TIPOPER", "SEXO_MAD", "SEXO_PAD", "TAM_HOG", "TIPO_HOG", "TIPO_NUC", "TAM_NUC",
           "NHIJOS_NUC", "ESREAL_CNEDA_MI", "RELA_MI", "OCU_MI", "SITU_MI", *HOUSEHOLD_IMPUTED)
FIELDS = ("sex", "band", "birth", "study", "act", "cno", "situ", "home")  # a kept person, in this order
_UPDATED = re.compile(r"actualiz\w*[^0-9]{0,80}?(\d{1,2})/(\d{1,2})/(\d{4})", re.IGNORECASE)


def load_layout(raw: bytes) -> dict:
    """dr_CensoPersonas_2021.json: {"layout": [...], "codelists": {name: {code: label}}}."""
    doc = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(doc.get("codelists"), dict) or not isinstance(doc.get("layout"), list):
        raise ValueError(f"ine_censo2021_microdatos: {LAYOUT} has no layout or codelists")
    return doc


def check_codes(layout: dict) -> dict[str, str]:
    """Fail unless every column read is in the layout and every code used is in its codelist; return T_CNO's
    occupations {code: label} without «No consta»."""
    names = {f["name"] for f in layout["layout"]}
    if missing := [c for c in COLUMNS if c not in names]:
        raise ValueError(f"ine_censo2021_microdatos: columns not in {LAYOUT}: {missing}")
    lists = layout["codelists"]
    for name, codes in CODELISTS.items():
        if missing := [c for c in codes if c not in lists.get(name, {})]:
            raise ValueError(f"ine_censo2021_microdatos: codes {missing} not in the codelist {name}")
    if bad := sorted({c[0] for c in lists["T_PAIS"]} - set(CONTINENTS) - {"9"}):
        raise ValueError(f"ine_censo2021_microdatos: T_PAIS codes start with {bad}, not a continent")
    return {c: label for c, label in lists["T_CNO"].items() if c != NO_OCCUPATION}


def band_years(band: int) -> tuple[int, int | None]:
    """The first and last age of a band (None: no upper end). Bands are five years, 85 and over together, except
    that the edge of the band holding CHILD_AGE moves to CHILD_AGE: 10-15 and 16-19. A card without education or
    activity (under CHILD_AGE) then never says more than its band."""
    lo, hi = band * AGE_BAND, band * AGE_BAND + AGE_BAND - 1
    if lo < CHILD_AGE <= hi:
        lo = CHILD_AGE
    if hi < CHILD_AGE <= hi + AGE_BAND and CHILD_AGE != hi + 1:
        hi = CHILD_AGE - 1
    return lo, None if band * AGE_BAND >= TOP_BAND else hi


def age_band(age: int) -> int:
    """The index of the band of an age (0 = 0-4, 2 = 10-15, 3 = 16-19 … 17 = 85 and over, band_years()); VAREDAD 100
    means 100 or more."""
    band = min(age, TOP_BAND) // AGE_BAND
    return band - 1 if age < band_years(band)[0] else band


def count(value: str) -> int | None:
    """An exact household or nucleus size or number of children; None for «5 ó más», «4 ó más» or n/a."""
    return int(value) if value.isdigit() else None


def household(r: dict) -> str | None:
    """The household code of a person (E450), from their own record only; None when the record does not fit.

    solo | pareja:N (children in the nucleus, 4 = four or more) | prog:N | hijo:WHO:S (WHO ambos, madre, padre or
    uno; S siblings, 3 = three or more) | nofam:N, fam:N, otros:N (housemates of a person in no nucleus, 4 = four or
    more), plus "+K" (K people outside the nucleus) when both sizes are exact, or "+5" in a household of five or more
    whose nucleus, as the code names it, is smaller than five.
    """
    size, kind, t = r["TAM_HOG"], r["TIPOPER"], r["TIPO_NUC"]
    if size == "1":
        return "solo" if kind == "N" else None
    if size not in ("2", "3", "4", FIVE_OR_MORE):
        return None
    if kind == "N":
        mates = "4" if size == FIVE_OR_MORE else str(int(size) - 1)
        kind_of = r["TIPO_HOG"]
        what = "nofam" if kind_of == HOUSEHOLD_NOT_FAMILY else "fam" if kind_of in HOUSEHOLD_ONE_FAMILY else "otros"
        return f"{what}:{mates}"
    kids = r["NHIJOS_NUC"]
    if kind == "C" and t == "1":
        code = "pareja:0"
    elif kind == "C" and t == "2" and kids in ("1", "2", "3", FOUR_OR_MORE):
        code = f"pareja:{kids}"
    elif kind in ("M", "P") and t in ("3", "4") and kids in ("1", "2", "3", FOUR_OR_MORE):
        code = f"prog:{kids}"
    elif kind == "H" and t in ("2", "3", "4") and kids in ("1", "2", "3", FOUR_OR_MORE):
        if t == "2":
            who = "ambos"
        else:  # TIPO_NUC 4: progenitor 1 (SEXO_MAD) with children; 3: progenitor 2 (SEXO_PAD)
            sex = r["SEXO_MAD"] if t == "4" else r["SEXO_PAD"]
            who = {WOMEN: "madre", MEN: "padre"}.get(sex, "uno")
        code = f"hijo:{who}:{'3' if kids == FOUR_OR_MORE else int(kids) - 1}"
    else:
        return None
    nucleus = count(r["TAM_NUC"])
    if size == FIVE_OR_MORE:  # said only when the nucleus the code names is smaller than five
        kids = 4 if r["NHIJOS_NUC"] == FOUR_OR_MORE else int(r["NHIJOS_NUC"]) if r["NHIJOS_NUC"].isdigit() else 0
        named = kids + (2 if kind == "C" or t == "2" else 1)
        return code + ("+5" if named < 5 else "")
    if nucleus is None or nucleus > int(size):
        return None
    return code + (f"+{int(size) - nucleus}" if int(size) > nucleus else "")


def coarse_home(code: str) -> str:
    """The kind of household of a household code, without its numbers: solo, pareja, pareja_hijos, prog, hijo or
    comparte (a person in no family nucleus who lives with others)."""
    kind, *args = code.partition("+")[0].split(":")
    if kind == "pareja":
        return "pareja" if args == ["0"] else "pareja_hijos"
    return "comparte" if kind in ("nofam", "fam", "otros") else kind


def person(r: dict) -> tuple | None:
    """The coarse record of a person (FIELDS), or None when the person is left out (A169): a small municipality is
    handled by the caller; here an imputed shown field (household links included), an unknown value or an employed person of unknown occupation."""
    if r["SEXO"] not in (MEN, WOMEN) or not r["VAREDAD"].isdigit():
        return None
    age = int(r["VAREDAD"])
    birth = BIRTH.get(r["RESI_NACIM"])
    if birth == "esp" and r["CPRO_NAC"] == FORMER_TERRITORIES:
        birth = "former"
    elif birth == "abroad":
        birth = CONTINENTS.get(r["PNACIM"][:1])
    home = household(r)
    if birth is None or home is None or any(r[f] == IMPUTED for f in HOUSEHOLD_IMPUTED):
        return None
    study, act, cno, situ = -1, "", "", ""
    if age >= CHILD_AGE:
        if r["ESREAL_CNEDA_MI"] == IMPUTED or r["RELA_MI"] == IMPUTED:
            return None
        study, act = STUDY.get(r["ESREAL_CNEDA"]), ACTIVITY.get(r["RELA"])
        if study is None or act is None:
            return None
        if act == EMPLOYED:
            cno, situ = r["OCU63"], r["SITU"]
            if (r["OCU_MI"] == IMPUTED or r["SITU_MI"] == IMPUTED or cno == NO_OCCUPATION or not cno
                    or situ not in SITUATIONS):
                return None
            situ, home = SITUATIONS[situ], coarse_home(home)
    return (r["SEXO"], age_band(age), birth, study, act, cno, situ, home)


def stratum(sex: str, band: int, act: str) -> str:
    """The group a person's place in the draw is worked out in (E449): sex × children, or sex × activity × age (16-34,
    35-64, 65 and over)."""
    if not act:
        return f"kid:{sex}"
    years = band * AGE_BAND
    return f"{act}:{0 if years < 35 else 1 if years < 65 else 2}:{sex}"


def row_stratum(r: dict) -> str:
    """stratum() of any person of the sample, imputed or not (INE's imputed activity counts here: it only sizes the
    group); "?" for an adult of unknown activity."""
    age = int(r["VAREDAD"]) if r["VAREDAD"].isdigit() else 0
    return stratum(r["SEXO"], age_band(age), "" if age < CHILD_AGE else ACTIVITY.get(r["RELA"], "?"))


def select(code: str, people: list[tuple[str, str, tuple]], strata: Counter) -> tuple[int, list[tuple]]:
    """(eligible, kept) for one municipality: its people [(NVIV, NORDEN, record)] who passed person(), the size of each
    stratum in its whole sample (`strata`).

    Eligible are the records shown in at least K different households (NVIV): siblings or flatmates of one household
    who share a record never meet the rule on their own. The privacy rule keeps far fewer workers than children (an
    adult's card has more fields to repeat), so the draw is stratified by the sample: place after place goes to the
    group with the highest sample ÷ (2 × places so far + 1) (Sainte-Laguë), which takes its next eligible person in an
    order shuffled with random.Random(code) over (NVIV, NORDEN). Then the kept mix of sex, children, workers,
    pensioners and so on by age is the sample's, and so is that of every prefix of the list, which the builder draws
    from (spain_vecinos.draw). One person per household; a group whose eligible people run out leaves the draw."""
    homes_of: dict[tuple, set[str]] = {}
    for viv, _, rec in people:
        homes_of.setdefault(rec, set()).add(viv)
    eligible = sorted((viv, orden, rec) for viv, orden, rec in people if len(homes_of[rec]) >= K)
    rng = random.Random(code)
    queues: dict[str, list] = {}
    for viv, _, rec in eligible:
        queues.setdefault(stratum(rec[0], rec[1], rec[4]), []).append((rng.random(), viv, rec))
    for q in queues.values():
        q.sort(reverse=True)  # popped from the end: lowest key first
    kept, homes, places = [], set(), Counter()
    while len(kept) < PER_MUNICIPALITY and queues:
        group = max(sorted(queues), key=lambda s: strata[s] / (2 * places[s] + 1))
        q = queues[group]
        while q and q[-1][1] in homes:
            q.pop()
        if q:
            _, viv, rec = q.pop()
            homes.add(viv)
            kept.append(rec)
            places[group] += 1
        if not q:
            del queues[group]
    return len(eligible), kept


def rows(f) -> "iter[dict]":
    """The member's rows as {column: value} for COLUMNS only (values stripped)."""
    reader = csv.reader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter="\t")
    header = [h.strip().strip('"') for h in next(reader)]
    if missing := [c for c in COLUMNS if c not in header]:
        raise ValueError(f"ine_censo2021_microdatos: {MEMBER} lacks the columns {missing}")
    at = [(c, header.index(c)) for c in COLUMNS]
    for row in reader:
        yield {c: row[j].strip() for c, j in at}


def process_rows(records) -> dict:
    """The interim's provinces and municipalities from the member's rows, one province at a time (the file is sorted
    by province; a province seen twice is an error)."""
    provinces: dict[str, int] = {}
    municipalities: dict[str, dict] = {}
    current, people, sample, strata = None, {}, Counter(), {}

    def flush():
        for code in sorted(sample):
            eligible, kept = select(code, people.get(code, []), strata[code])
            municipalities[code] = {"sample": sample[code], "strata": dict(sorted(strata[code].items())),
                                    "eligible": eligible, "people": [list(p) for p in kept]}

    for r in records:
        prov = r["CPRO"]
        if prov != current:
            if prov in provinces:
                raise ValueError(f"ine_censo2021_microdatos: province {prov} appears twice: the file is not sorted")
            flush()
            current, people, sample, strata = prov, {}, Counter(), {}
            provinces[prov] = 0
        provinces[prov] += 1
        if r["CMUN"] in SMALL_MUNICIPALITIES:
            continue
        code = prov + r["CMUN"]
        sample[code] += 1
        strata.setdefault(code, Counter())[row_stratum(r)] += 1
        if (rec := person(r)) is not None:
            people.setdefault(code, []).append((r["NVIV"], r["NORDEN"], rec))
    flush()
    return {"provinces": dict(sorted(provinces.items())), "municipalities": dict(sorted(municipalities.items()))}


def updated(text: str) -> str | None:
    """The date Leeme.txt says the file was updated ("18/06/2026" → "2026-06-18"), or None."""
    m = _UPDATED.search(text)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


class IneCenso2021Microdatos(Source):
    info = SourceInfo(
        id="ine_censo2021_microdatos",
        title="2021 Population and Housing Censuses: person microdata (sample of 10 % of households)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=PAGE,
        license=LICENSE + "; microdata users must cite «fuente: INE, www.ine.es», and results derived from them are "
        "the author's responsibility",
        description="Every person in INE's public sample of 10 % of the households of the 2021 census (no weights, "
        "private households only), anonymised by INE. The map keeps only coarse fields of people in municipalities "
        "of over 10,000 residents whose shown combination repeats in at least three households of their municipality, "
        "and shows ten of them per urban area.",
        used_for=["City View: census residents (ten anonymous residents of the urban area)"],
    )

    def files(self) -> list[str]:
        return [DATA_ZIP, LAYOUT_ZIP]

    def fetch(self, force=False):
        for f in (LAYOUT_ZIP, DATA_ZIP):
            self.download(BASE + f, f, force=force, expect_binary=True, cafile=FNMT_COMPONENTES)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / LAYOUT_ZIP) as z:
            occupations = check_codes(load_layout(z.read(LAYOUT)))
        with zipfile.ZipFile(self.raw_dir / DATA_ZIP) as z:
            names = {n.replace("\\", "/"): n for n in z.namelist()}
            readme = next((n for k, n in names.items() if k.rsplit("/", 1)[-1].lower() == README.lower()), None)
            date = updated(z.read(readme).decode("latin-1")) if readme else None
            if MEMBER not in names:
                raise ValueError(f"ine_censo2021_microdatos: {DATA_ZIP} has no {MEMBER}")
            with z.open(names[MEMBER]) as f:
                data = process_rows(rows(f))
        munis = data["municipalities"]
        print(f"    {sum(data['provinces'].values()):,} people in the sample, {len(munis)} identified municipalities, "
              f"{sum(m['eligible'] for m in munis.values()):,} eligible, "
              f"{sum(len(m['people']) for m in munis.values()):,} kept")
        when = f" (actualizado {int(date[8:])} de {_MESES[int(date[5:7]) - 1]} de {date[:4]})" if date else ""
        return {"vintage": f"INE Censos de Población y Viviendas {YEAR}{when}",
                "_files": self.files(), "year": YEAR, "updated": date, "k": K, "per_municipality": PER_MUNICIPALITY,
                "child_age": CHILD_AGE, "min_municipality": MIN_MUNICIPALITY, "fields": list(FIELDS),
                "occupations": occupations, **data}


# The vintage is written in Spanish, as Leeme.txt gives the date: build/texts_es.vintage writes its English.
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
          "diciembre"]
