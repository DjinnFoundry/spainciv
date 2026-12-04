"""Municipality changes (mergers, absorptions, splits) from INE, so that an election held before a change lands on
today's municipalities.

* **Alteraciones de los municipios en los Censos de Población desde 1842** (INE, `INTERCENSAL`): one page per
  municipality code, scriptable, listing what happened to it between each census and the one before ("Entre el
  Censo de 1981 y el anterior, aparece este municipio porque se fusionan los municipios 01015 (Bergüenda) y 01048
  (Salcedo)"). Only the codes the elections need are asked for: every code some election has and another lacks
  (pipeline/sources/es/infoelectoral.py's ZIPs, which must be fetched first), and every code a change sends votes to
  that no election has, until none is left; a pause of PAUSE seconds between requests.
* **Modificaciones en los municipios** (INE's yearly pages `YEARLY`, codmun01 and codmun21…codmun26): the municipalities created
  and gone since the 2021 census, with the date of effect (2024: 48916 Usansolo split from 48036 Galdakao,
  22/12/2023). Also the page of 2001 (changes from 1 January 2000 to 1 January 2001, without dates of effect): it
  records 06902 Pueblonuevo del Guadiana splitting from 06015 Badajoz, which Pueblonuevo's intercensal page leaves
  out (its block of changes is empty), so the elections of 1977-2000 count it with Badajoz.

A sentence the parser does not know fails the process, so a new kind of change is read on purpose, never skipped.
Sentences of the 1970 census and earlier are not read: those changes predate every election (FIRST_CENSUS).
A municipality that grows by taking in another ("incorpora a…") or cedes land to a new one ("independiza a…") says
again what the other one's page says; those sentences are recognised and counted, not used.
"""

from __future__ import annotations

import html
import re
import time
from datetime import date

from ...core.fetch import read_manifest
from ...core.paths import RAW
from ...core.source import Source, SourceInfo
from . import infoelectoral

INTERCENSAL = "https://www.ine.es/intercensal/intercensal.do?search=3&codigoProvincia={prov}&codigoMunicipio={muni}"
YEARLY_URL = "https://www.ine.es/daco/daco42/codmun/codmun{yy:02d}/{yy:02d}codmunmod.htm"
# The changes from 1 January 2020 to 1 January 2026 (after the 2021 census), and from 1 January 2000 to 1 January 2001
# (Pueblonuevo del Guadiana, missing from INE's intercensal pages). Pages of other years are not read: the
# intercensal pages have their changes, and their formats differ (codmun04 gives the parent without its code).
YEARLY = (1,) + tuple(range(21, 27))
HOMEPAGE = "https://www.ine.es/intercensal/"
PAUSE = 1.0  # seconds between two requests to INE
# The census years the intercensal pages compare ("Entre el Censo de 1981 y el anterior" = between 1970 and 1981).
CENSUSES = (1842, 1857, 1860, 1877, 1887, 1897, 1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991, 2001,
            2011, 2021)

CODE = r"(\d{5})"
REF = r"(?:el municipio |a )?\(?(\d{5})\)?"  # "el municipio 01902", "(04029)", "a 06500"
# The pages write "Entre el Censo de 1981 y el anterior, …" and, for the latest changes, "Entre el censo de 2021 y el
# anterior, … se segrega de (04029) Berja. (15/7/2015)", with the date of effect at the end; a few start "(*) ", say
# "En el censo de 1991 …" or just "1991 …".
SENTENCE = re.compile(r"^(?:\(\*\)\s*)?(?:Entre el [Cc]enso de (\d{4}) y el anterior,|En el [Cc]enso de (\d{4})|(\d{4})) "
                      r"(.+?)\.?(?:\s*\((\d{1,2}/\d{1,2}/\d{4})\))?\.?$")
FIRST_CENSUS = 1981  # the first census after a change that can matter: the 1970 one and earlier predate every election
GONE = "este municipio desaparece porque"
BORN = "aparece este municipio"
# (pattern of the clause, kind, field of the other codes). Each pattern is a phrasing found on INE's pages; codes are
# read from the first group (all the five-digit codes in it for the fields that can name several).
CLAUSES = [
    (re.compile(rf"^{GONE} se integra en {REF}"), "absorbed", "into"),
    (re.compile(rf"^{GONE} se integra en el municipio (\d{{1,3}})(?=[ .])"), "absorbed", "into"),  # "20.Arenas del Rey"
    (re.compile(rf"^{GONE} se integra (?:por reparto entre los municipios de|por partes en los municipios) (.+)$"),
     "absorbed", "into"),
    (re.compile(rf"^{GONE} se integra en la provincia de .+? como municipio {CODE}"), "recoded", "into"),
    (re.compile(rf"^{GONE} se integra en los mismos municipios que lo formaron()"), "absorbed", "into"),
    (re.compile(rf"^{GONE} se agrupa en {REF}"), "merged", "into"),
    (re.compile(rf"^desaparece este municipio porque se incorpora a {REF}"), "absorbed", "into"),
    (re.compile(rf"^{GONE} cambia de nombre y aparece como el municipio {CODE}"), "recoded", "into"),
    (re.compile(rf"^{BORN} porque cambia de nombre y desaparece el municipio {CODE}"), "recoded", "was"),
    (re.compile(rf"^{BORN} porque se fusionan (?:los municipios )?(.+)$"), "merged", "from"),
    (re.compile(rf"^{BORN} porque se segrega (?:del municipio |de ){REF}"), "split", "from"),
    (re.compile(rf"^{BORN} por fusión de entidades del municipio {CODE}"), "split", "from"),
    (re.compile(rf"^{BORN} por fusión de dos entidades, (.+)$"), "split", "from"),
    (re.compile(r"^desaparece bajo las aguas del pantano()"), "gone", "into"),
]
MIRRORS = [re.compile(rf"^crece el término del municipio porque incorpora {REF}"),
           re.compile(rf"^disminuye el término del municipio porque independiza {REF}"),
           re.compile(rf"^{BORN} porque se segrega de la provincia de ")]  # the other side of a "recoded"
FOOTNOTE = re.compile(r"^\[[^\]]*\]")  # "[1] En este Censo se denominaba…", "[*] El dato de hogares…"
NO_DATA = "No existen datos para esa consulta"
MIN_CODES = {("merged", "from"): 2, ("gone", "into"): 0}  # codes a clause must name; any other, at least one


def clean(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def census_before(year: int) -> int:
    """The census before `year`'s (1981 → 1970)."""
    k = CENSUSES.index(year)
    if k == 0:
        raise ValueError(f"no census before {year}")
    return CENSUSES[k - 1]


def codes_in(group: str, code: str) -> list[str]:
    """The municipality codes of a clause's group: five-digit codes, or a bare number of the page's own province
    ("se integra en el municipio 20.Arenas del Rey" on 18106's page is 18020)."""
    if re.fullmatch(r"\d{1,3}", group):
        return [code[:2] + group.zfill(3)]
    return re.findall(CODE, group)


def page_sentences(page: str, code: str) -> list[str] | None:
    """The sentences of changes of an intercensal page for `code`, as printed, without the footnotes; None for a page
    without data. A page for another code fails."""
    if NO_DATA in page:
        return None
    head = re.search(r"Municipio:(?:&nbsp;|\s)*(\d{5})", page)
    if not head or head.group(1) != code:
        raise ValueError(f"ine_alteraciones: the intercensal page for {code} is for {head.group(1) if head else 'none'}")
    block = re.search(r'<td class="alteraciones">(.*?)</td>', page, re.S)
    out = []
    for p in re.findall(r"<p>(.*?)</p>", block.group(1), re.S) if block else []:
        s = clean(p)
        if s and not FOOTNOTE.match(s):
            out.append(s)
    return out


def sentence_events(sentences: list[str], code: str, url: str = "", strict: bool = True, *,
                    first_census: int = FIRST_CENSUS, clauses: list = CLAUSES, mirrors: list = MIRRORS,
                    source: str = "ine_alteraciones") -> tuple[list[dict], int]:
    """The changes `sentences` (page_sentences) give for `code`: ([{code, kind, into|from, effective (when the page
    dates it), between_censuses: [before, census], url}], how many mirror sentences they had). Kinds: absorbed (into one
    or more), merged (into one, or from several), split (from one or more), recoded (a new code for the same
    municipality: a change of name or province; the new code's page gives the old code's event), gone (into none), and
    whatever kinds a caller's own `clauses` add. Sentences of a census before `first_census` are not read. A sentence of
    an unknown kind fails (`strict`)."""
    events, n_mirrors = [], 0
    for s in sentences:
        m = SENTENCE.match(s)
        if not m and not strict:
            continue
        if not m:
            raise ValueError(f"{source} {code}: unknown sentence {s!r}")
        census, clause, when = int(m.group(1) or m.group(2) or m.group(3)), m.group(4), m.group(5)
        if census < first_census:
            continue
        if any(r.match(clause) for r in mirrors):
            n_mirrors += 1
            continue
        for rx, kind, field in clauses:
            if c := rx.match(clause):
                others = codes_in(c.group(1), code)
                if field == "into" and not c.group(1) and kind == "absorbed":  # "los mismos municipios que lo formaron"
                    formed = [e["from"] for e in events if e["kind"] == "merged" and "from" in e]
                    if not formed:
                        raise ValueError(f"{source} {code}: {s!r}, and no sentence says what formed it")
                    others = formed[-1]
                if len(others) < MIN_CODES.get((kind, field), 1):
                    raise ValueError(f"{source} {code}: no codes in {s!r}")
                own, field = (others[0], "into") if field == "was" else (code, field)
                events.append({"code": own, "kind": kind, field: [code] if own != code else others,
                               "effective": when and ddmmyyyy(when),
                               "between_censuses": [census_before(census), census], "url": url})
                break
        else:
            if strict:
                raise ValueError(f"{source} {code}: unknown change {clause!r}")
    return events, n_mirrors


def intercensal_events(page: str, code: str, url: str = "", strict: bool = True) -> tuple[list[dict], int]:
    """The changes an intercensal page gives for `code` (sentence_events of page_sentences), from the FIRST_CENSUS on:
    the 1970 census and earlier predate every election. A page without data gives none; a page for another code, or a
    sentence of an unknown kind, fails (`strict`; fetch only looks for the changes it must follow)."""
    sentences = page_sentences(page, code)
    return sentence_events(sentences, code, url, strict) if sentences is not None else ([], 0)


def ddmmyyyy(text: str) -> str:
    d, m, y = (int(x) for x in text.split("/"))
    return date(y, m, d).isoformat()


def yearly_events(page: str, url: str = "") -> list[dict]:
    """The created and gone municipalities of one of INE's yearly pages: splits {code, kind: split, from: [code],
    effective} and disappearances {code, kind: absorbed, into: [code], effective}. Codes are written "48 916 1", or
    "06 9022" on the 2001 page (with the check digit); rows of other tables (name changes) are not read. A page without
    dates of effect (2001's) gives each change the page's period instead: between_dates [from, to], ISO."""
    period = re.search(r"entre el (\d\d-\d\d-\d{4}) y el (\d\d-\d\d-\d{4})", page)
    start = page.find("contieneHtml")
    body = page[start:page.find('id="footer"', start)] if start >= 0 else page
    section, out = None, []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S | re.I):  # the 2001 page writes <TR> and <TD>
        cells = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]
        cells = [c for c in cells if c]
        if len(cells) == 1:
            label = cells[0].lower()
            section = ("created" if "creados" in label else "gone" if "desaparecidos" in label
                       else None if "denominaci" in label else section)
            continue
        if section is None or not cells or cells[0] == "Provincia" or set(cells) == {"_"}:  # "_": an empty table
            continue
        own = re.fullmatch(r"(\d\d) (\d{3}) ?\d", cells[1])
        other = re.match(r"(\d\d) (\d{3}) ?\d\b", cells[3]) if len(cells) > 3 else None
        dated = re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", cells[-1])
        if not own or not other or not (dated or period):
            raise ValueError(f"ine_alteraciones: a row of {url} reads {cells}")
        code, peer = own.group(1) + own.group(2), other.group(1) + other.group(2)
        when = ({"effective": ddmmyyyy(cells[-1])} if dated else
                {"effective": None, "between_dates": [ddmmyyyy(d.replace("-", "/")) for d in period.groups()]})
        kind = {"kind": "split", "from": [peer]} if section == "created" else {"kind": "absorbed", "into": [peer]}
        out.append({"code": code, **kind, **when, "between_censuses": None, "url": url})
    return out


def election_codes() -> list[set[str]]:
    """The municipality codes of each election's file 05 (district 99), from infoelectoral's raw ZIPs."""
    import zipfile

    raw = RAW / "infoelectoral"
    out = []
    for e in infoelectoral.ELECTIONS:
        path = raw / e.file
        if not path.exists():
            raise FileNotFoundError(f"ine_alteraciones needs infoelectoral's {e.file}: fetch infoelectoral first")
        with zipfile.ZipFile(path) as zf:
            rows = infoelectoral.members(zf)["05"]
        out.append({r[11:16] for r in rows if r[16:18] == infoelectoral.WHOLE})
    return out


def wanted(per_election: list[set[str]]) -> set[str]:
    """The codes whose history the elections need: those some election has and another lacks."""
    every = set().union(*per_election)
    return set().union(*(every - codes for codes in per_election))


class IneAlteraciones(Source):
    info = SourceInfo(
        id="ine_alteraciones",
        title="Municipality changes: «Alteraciones de los municipios en los Censos de Población desde 1842», and the "
        "yearly changes since 2021",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=HOMEPAGE,
        license="CC BY 4.0 (INE legal notice): reuse citing the source as «Elaboración propia con datos del INE»; INE "
        "does not endorse this map",
        description="Which municipalities merged, were absorbed into another or split off from another, from INE's "
        "record of municipality changes between the censuses since 1842 (one page per municipality code, for the codes "
        "an election has and another lacks) and its yearly lists of municipalities created and gone since 2021, with "
        "their date of effect, and in 2000. Used only to carry an election's votes to today's municipalities.",
        used_for=["Election lenses: the results of municipalities that have changed since, on today's map", "«Three cities» game",
                  "Residents: 1900 and today lens and «Three cities in 1900» scenario"],
    )

    def page_path(self, code: str) -> str:
        return f"intercensal/{code}.html"

    def yearly_path(self, yy: int) -> str:
        return f"codmun/{yy:02d}codmunmod.htm"

    def fetch(self, force: bool = False) -> None:
        for yy in YEARLY:
            self.download(YEARLY_URL.format(yy=yy), self.yearly_path(yy), force=force)
        later = set()
        for yy in YEARLY:
            later |= {e["code"] for e in yearly_events(self._yearly(yy))}
        per = election_codes()
        latest = per[-1] | later
        todo, done = sorted(wanted(per)), set()
        while todo:
            code = todo.pop(0)
            if code in done:
                continue
            done.add(code)
            path, url = self.page_path(code), INTERCENSAL.format(prov=code[:2], muni=code[2:])
            if force or not (self.raw_dir / path).exists():
                if not self.offline:
                    time.sleep(PAUSE)
                self.download(url, path, force=force)
            events, _ = intercensal_events(self._page(code), code, strict=False)  # process() reads them strictly
            for e in events:  # a change that sends votes to a code no election has: its own history too
                todo += [c for c in e.get("into", []) if c not in latest and c not in done]
        print(f"    {len(done)} intercensal pages, {len(YEARLY)} yearly pages")

    def _page(self, code: str) -> str:
        return (self.raw_dir / self.page_path(code)).read_bytes().decode("utf-8", "replace")

    def _yearly(self, yy: int) -> str:
        return (self.raw_dir / self.yearly_path(yy)).read_bytes().decode("latin-1")

    def process(self) -> dict:
        manifest = read_manifest(self.id)
        events, mirrors, files = [], 0, []
        for yy in YEARLY:
            rel = self.yearly_path(yy)
            events += yearly_events(self._yearly(yy), manifest[rel]["url"])
            files.append(rel)
        pages = sorted(k for k in manifest if k.startswith("intercensal/"))
        for rel in pages:
            code = rel.split("/")[1][:5]
            found, n = intercensal_events(self._page(code), code, manifest[rel]["url"])
            events += found
            mirrors += n
            files.append(rel)
        # The 2021 yearly page repeats a change the 2021 census already has: keep one, the dated one.
        seen, out = set(), []
        for e in sorted(events, key=lambda e: e["effective"] is None):
            key = (e["code"], e["kind"], tuple(e["into"] if "into" in e else e["from"]))
            if key not in seen:
                seen.add(key)
                out.append(e)
        out.sort(key=lambda e: (e["code"], e["effective"] or "", e["between_censuses"] or []))
        kinds = {k: sum(e["kind"] == k for e in out) for k in ("absorbed", "merged", "split", "recoded", "gone")}
        print(f"    {len(pages)} intercensal pages, {len(YEARLY)} yearly pages: {len(out)} changes ({kinds}); "
              f"{mirrors} sentences of the other side of a change")
        retrieved = max(manifest[f]["retrieved"][:10] for f in files)
        day = date.fromisoformat(retrieved)
        return {"vintage": f"INE, 1842-20{YEARLY[-1]:02d}; files of {day.day} {day:%B %Y}", "_files": files, "events": out}
