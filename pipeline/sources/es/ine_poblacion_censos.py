"""The population of every municipality in each census since 1900, from INE's «Alteraciones de los municipios en
los Censos de Población desde 1842».

Each municipality code has its own page (`INTERCENSAL`, the page ine_alteraciones reads) with the población de hecho,
the población de derecho and the households of the 19 censuses from 1842 to 2021, and the sentences that describe
each change of the municipality. A municipality gone since then has a page under its own code (28501 Aravaca: 756
residents de derecho in 1900, absorbed into Madrid between the censuses of 1940 and 1950). Leaving the municipality
code empty gives the province's total.

Fetch asks for the 52 province totals, every code of the latest Padrón (pipeline/sources/es/ine.py, `ine_padron`),
and then every five-digit code named in a sentence of the 1910 census or later on a page already read, until nothing
new turns up. Changes of the 1900 census and earlier are not followed: the 1900 figures already have them. One
kept-alive connection, DELAY seconds between requests, gzip. The full pages would take about 800 MB, almost all of it
whitespace, so the source keeps an extract (the boe_titulos precedent): `paginas.json` holds, for each page, its
URL, status and retrieval time, the name, the census columns, the hecho and derecho rows as printed, the sentences
of changes and the footnotes. A different PARSER value means the pages are fetched again; the extract is saved every
FLUSH_EVERY pages, so an interrupted fetch resumes.

Process is strict: a page for another code, a value row that does not match its header, two different values for one
census, or a sentence of the 1910 census or later the parser does not know make it fail.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from datetime import date, datetime, timezone

from ...core import fetch as core_fetch
from ...core.source import Source, SourceInfo
from ...core.store import atomic_write_text, load_interim
from . import ine_alteraciones as alt
from .tls import FNMT_COMPONENTES

PROVINCE_URL = alt.INTERCENSAL.format(prov="{prov}", muni="")
EXTRACT = "paginas.json"
PARSER = 1  # the version of what the extract keeps; another value fetches every page again
DELAY = 1.0  # seconds between two requests to INE
FLUSH_EVERY = 100
PROBE_RUN = 25  # codes in a row without data that end the probe of a province's codes 500-899
HEADERS = {"Accept-Encoding": "gzip"}
FOLLOW_FROM = 1910  # the first census whose changes are followed: the 1900 figures already include the earlier ones
PROVINCES = [f"{p:02d}" for p in range(1, 53)]
YEARS = (1900, 1910, 1920, 1930, 1940, 1950, 1960, 1970, 1981, 1991)  # the censuses kept, 1900 to 1991
FIRST_YEAR = YEARS[0]
ANY_CODE = re.compile(r"(?<!\d)(\d{5})\d?(?!\d)")  # "28501", or "095189": a code and its check digit
SHORT_CODE = re.compile(r"incorpora a (\d{1,3}) ")  # «incorpora a 504 Rivas de Tereso»: 26504, of the page's province


def unzip(body: bytes) -> bytes:
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def read_page(page: str) -> dict:
    """What the extract keeps of one intercensal page: {head, name, columns: [[year, mark]], hecho, derecho,
    sentences, notes}, or {nodata: true}. The rows are the strings as printed ("..", "539835"); process() reads them."""
    if alt.NO_DATA in page:
        return {"nodata": True}
    title = re.search(r'class="TITULOH3">(.*?)</span>', page, re.S)
    head = alt.clean(title.group(1)) if title else ""
    name = re.search(r"Municipio: \d{5} (.+)$", head)
    columns = []
    for mark in re.findall(r'<th align="left"[^>]*headers="censo"[^>]*>(.*?)</th>', page, re.S):
        m = re.fullmatch(r"(\d{4})\s*(.*)", alt.clean(mark))
        columns.append([int(m.group(1)), m.group(2)] if m else [None, alt.clean(mark)])
    rows = {k: [alt.clean(v) for v in re.findall(rf'headers="{k} \d{{4}}">(.*?)</td>', page, re.S)]
            for k in ("pHecho", "pDerecho")}
    block = re.search(r'<td class="alteraciones">(.*?)</td>', page, re.S)
    paragraphs = [s for p in re.findall(r"<p>(.*?)</p>", block.group(1), re.S) if (s := alt.clean(p))] if block else []
    return {"head": head, "name": name.group(1) if name else None, "columns": columns, "hecho": rows["pHecho"],
            "derecho": rows["pDerecho"], "sentences": [s for s in paragraphs if not alt.FOOTNOTE.match(s)],
            "notes": [s for s in paragraphs if alt.FOOTNOTE.match(s)]}


def census_of(sentence: str) -> int | None:
    m = alt.SENTENCE.match(sentence)
    return int(m.group(1) or m.group(2) or m.group(3)) if m else None


def followed(record: dict, code: str) -> set[str]:
    """The codes the sentences of the FOLLOW_FROM census or later on `code`'s page name (any sentence: a change is
    followed from both sides)."""
    out = set()
    for s in (normalized(x, code) for x in record.get("sentences", [])):
        census = census_of(s)
        if census is None or census >= FOLLOW_FROM:
            out |= set(ANY_CODE.findall(s)) | {code[:2] + n.zfill(3) for n in SHORT_CODE.findall(s)}
    return out


def padron_codes() -> list[str]:
    padron = load_interim("ine_padron")
    year = str(padron["year"])
    return sorted(c for c, m in padron["municipalities"].items() if m["pop"].get(year) is not None)


# The sentences of the 1910 census and later that the elections never needed (ine_alteraciones reads from 1981): (pattern
# of the clause, kind, field of the other codes), tried after ine_alteraciones.CLAUSES. A part of a municipality's land
# moving to another that both still exist is a "transfer": both units are joined, so every figure stays a published sum.
CLAUSES = alt.CLAUSES + [
    # A part of the land, or one of its places, moving between two municipalities, from either side: «incorpora parte
    # de», «en 1965 incorpora una parte no anegada de», «recibe a una parte de», «recibe a Puente Carrera de»,
    # «transfiere la entidad Santa Cruz a», «incorpora Boix que era una entidad de». A whole municipality incorporated
    # («incorpora a 28501») is a mirror. The other municipalities are the codes from the first one after «a», «de» or
    # «municipio»: «transfiere 285004 (Daganzo de Abajo) a 28053» names a place by a six-digit code first.
    (re.compile(r"^(?:(?:crece|disminuye) el término del municipio|se acrecienta este municipio) porque "
                r"(?:en (?:el año )?\d{4} )?"
                r"(?:recibe|transfiere|incorpora (?:a )?(?:una )?parte|incorpora .*\bentidad\b)\b.*?"
                r"(?:\b(?:a|de)|municipio) (\d{5}(?!\d).*)$"),
     "transfer", "with"),
    (re.compile(rf"^{alt.GONE} se integra por partes en el municipio (.+)$"), "absorbed", "into"),
    (re.compile(r"^desaparecido bajo el embalse()"), "gone", "into"),  # «1970 desaparecido bajo el embalse de …»
    (re.compile(rf"^{alt.GONE} cambia de nombre y de código por el municipio {alt.CODE}"), "recoded", "into"),
    # A new municipality made of a part of one and the whole of others: born from all of them.
    (re.compile(rf"^{alt.BORN} porque se fusiona una parte de (.+)$"), "merged", "from"),
]
MIRRORS = alt.MIRRORS + [
    # A split seen from the parent: «independiza en 1963 a 21060», «independiza parte de 30902», «independiza a
    # Guadiana del Caudillo».
    re.compile(r"^disminuye el término del municipio porque independiza (?:en \d{4} a |a \D|parte de )"),
    re.compile(r"^disminuye el término del municipio porque transfiere entidades para formar "),  # the new one's split
    re.compile(r"^crece el término del municipio porque incorpora a \d{1,3} "),  # «incorpora a 504 Rivas de Tereso»
    re.compile(rf"^este municipio crece porque incorpora {alt.REF}"),
]
TRANSFER = "transfer"
# A page's notes outside a census sentence, marked «(*)» or about a new name («Acuerdo de 27/06/2013 … cambio de
# denominación …»), give a name, a spelling, a founding date or the province a municipality belonged to (is_note). One
# that names another municipality after 1900 fails the process, to be read on purpose.
NOTE = re.compile(r"^\(\*\)|cambio de denominación")


def is_note(sentence: str, code: str) -> bool:
    """A note (NOTE) that names no other municipality, or names one only for a year before the 1900 census («(*) En
    1842 estaba incluido en 21078 (Zalamea la Real)…»)."""
    if not NOTE.search(sentence):
        return False
    years = [int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", sentence)]
    return not set(ANY_CODE.findall(sentence)) - {code} or bool(years) and max(years) < FIRST_YEAR


# «Entre el censo de 2001 y el anterior (en 1996), …»: the year of the change inside the census sentence.
CHANGE_YEAR = re.compile(r"(y el anterior) \(en \d{4}\),")


def normalized(sentence: str, code: str) -> str:
    """A sentence with its codes written in full, as the parsers read them. INE's pages also write «… (en 1996), …»,
    «en el municipio a 05097», a code without the province's first digit («en el municipio 6112 (Huete)» on a page of
    Cuenca, 16; «9211 (Melgar de Fernamental, prov. de Burgos)», 09211) and the number in the province alone («se agrupa en el municipio 909.Morelabor», 18909; «71Cubo de la Solana)», 42071)."""
    s = CHANGE_YEAR.sub(r"\1,", sentence)
    s = s.replace("el municipio a ", "el municipio ")
    s = re.sub(r"el municipio (\d{4}) \(", lambda m: f"el municipio {code[0]}{m.group(1)} ("
               if m.group(1)[0] == code[1] else f"el municipio 0{m.group(1)} (", s)
    s = re.sub(r"el municipio (\d{1,3})(?:\.|(?=[A-ZÁÉÍÓÚÑ]))", lambda m: f"el municipio {code[:2]}{m.group(1).zfill(3)} (", s)
    return s


def value_of(text: str, code: str, year: int) -> int | None:
    if text == "..":
        return None
    if re.fullmatch(r"\d+", text):
        return int(text)
    raise ValueError(f"ine_poblacion_censos {code}: the figure of {year} reads {text!r}")


def figures(record: dict, code: str) -> dict:
    """{name, derecho: {year: n}, hecho: {year: n}} of the YEARS a page gives a figure for. A census printed twice (a
    change of name: «1900 1900 [1]») must give the same figure both times; a row that does not match the header, or a
    page for another code, fails."""
    head = record.get("head", "")
    want = f"Municipio: {code} " if len(code) == 5 else f"Provincia: {int(code)} "
    if not head.startswith(want) and want not in head:
        raise ValueError(f"ine_poblacion_censos: the page for {code} is headed {head!r}")
    years = [y for y, _ in record["columns"]]
    if None in years:
        raise ValueError(f"ine_poblacion_censos {code}: a census column reads {record['columns']}")
    out = {"name": record.get("name")}
    for row in ("derecho", "hecho"):
        cells = record[row]
        if len(cells) != len(years):
            raise ValueError(f"ine_poblacion_censos {code}: {len(cells)} {row} figures under {len(years)} columns")
        got: dict[int, int | None] = {}
        for y, text in zip(years, cells):
            v = value_of(text, code, y)
            if y in got and got[y] != v:
                raise ValueError(f"ine_poblacion_censos {code}: two {row} figures for {y}, {got[y]} and {v}")
            got[y] = v
        out[row] = {str(y): got[y] for y in YEARS if got.get(y) is not None}
    return out


# The differences between a province's total and its municipalities that INE's pages keep after every code of the
# province without a page, 001-449 and 500-899, was asked (fetch of 4 December 2026): (province, row, census) → the
# province's total minus the municipalities'. Each is a single census, so no municipality is missing from the others.
KNOWN_GAPS = {("28", "hecho", "1970"): 1, ("46", "hecho", "1970"): 50, ("46", "derecho", "1970"): 50,
              ("48", "hecho", "1970"): 35, ("48", "derecho", "1970"): 43, ("42", "derecho", "1910"): 385}


def province_gaps(municipalities: dict, provinces: dict) -> list[str]:
    """Each province's municipal figures against INE's province total, census by census: Σ hecho and Σ derecho of its
    codes must equal the province page's exactly (INE's own series by province add up exactly, so a gap means a page
    is missing). ["28 hecho 1900: municipalities …, province …"]."""
    sums: dict[tuple, int] = {}
    for code, m in municipalities.items():
        for row in ("hecho", "derecho"):
            for y, v in m[row].items():
                sums[(code[:2], row, y)] = sums.get((code[:2], row, y), 0) + v
    out = []
    for p, prov in sorted(provinces.items()):
        for row in ("hecho", "derecho"):
            for y in map(str, YEARS):
                want, got = prov[row].get(y), sums.get((p, row, y), 0)
                if want is not None and want - got != KNOWN_GAPS.get((p, row, y), 0):
                    out.append(f"{p} {row} {y}: municipalities {got:,}, province {want:,}")
    return out


def processed(extract: dict, retrieved: str) -> dict:
    """The interim: {vintage, censuses, municipalities: {code: {name, derecho, hecho}}, provinces: {PP: {derecho,
    hecho}}, events (ine_alteraciones' shape, from the 1910 census on), transfers [{code, other, between_censuses}],
    unread {what: count}, _files}."""
    pages, provinces = extract["pages"], extract["provinces"]
    bad = sorted(c for c, r in {**pages, **provinces}.items() if r.get("status") not in (200, "nodata"))
    if bad:
        raise RuntimeError(f"ine_poblacion_censos: {len(bad)} pages failed to download (first {bad[:5]}); fetch again")
    municipalities, events, transfers, unread = {}, [], [], {"mirror": 0, "before_1910": 0, "no_data": 0, "note": 0}
    for code, rec in sorted(pages.items()):
        if rec["status"] == "nodata":
            unread["no_data"] += 1
            continue
        f = figures(rec, code)
        if f["derecho"] or f["hecho"]:
            municipalities[code] = f
        sentences = [normalized(s, code) for s in rec["sentences"]]
        notes = [s for s in sentences if census_of(s) is None and is_note(s, code)]
        sentences = [s for s in sentences if s not in notes]
        unread["note"] += len(notes)
        unread["before_1910"] += sum(1 for s in sentences if (census_of(s) or FOLLOW_FROM) < FOLLOW_FROM)
        found, mirrors = alt.sentence_events(sentences, code, rec["url"], first_census=FOLLOW_FROM,
                                             clauses=CLAUSES, mirrors=MIRRORS, source="ine_poblacion_censos")
        unread["mirror"] += mirrors
        for e in found:
            if e["kind"] == TRANSFER:
                for other in e["with"]:
                    transfers.append({"code": code, "other": other, "between_censuses": e["between_censuses"]})
            else:
                events.append(e)
    # Both sides of a transfer are municipalities with figures: a code read wrong would join two unrelated units.
    if lost := sorted({c for t_ in transfers for c in (t_["code"], t_["other"]) if c not in municipalities}):
        raise ValueError(f"ine_poblacion_censos: transfers name {lost}, which have no page with figures")
    provs = {}
    for p, rec in sorted(provinces.items()):
        if rec["status"] == 200:
            f = figures(rec, p)
            provs[p] = {"derecho": f["derecho"], "hecho": f["hecho"]}
    events.sort(key=lambda e: (e["code"], e["between_censuses"], e["kind"]))
    seen, uniq = set(), []
    for t_ in sorted(transfers, key=lambda x: (min(x["code"], x["other"]), max(x["code"], x["other"]),
                                               x["between_censuses"])):
        key = (min(t_["code"], t_["other"]), max(t_["code"], t_["other"]), tuple(t_["between_censuses"]))
        if key not in seen:
            seen.add(key)
            uniq.append(t_)
    day = date.fromisoformat(retrieved)
    kinds = {k: sum(e["kind"] == k for e in events) for k in sorted({e["kind"] for e in events})}
    print(f"    {len(municipalities)} municipalities with figures ({len(pages)} pages), {len(provs)} province totals; "
          f"{len(events)} changes {kinds}, {len(uniq)} transfers; not read: {unread}")
    return {"vintage": f"INE, censuses {YEARS[0]}-{YEARS[-1]}; files of {day.day} {day:%B %Y}",
            "censuses": list(YEARS), "municipalities": municipalities, "provinces": provs, "events": events,
            "transfers": uniq, "unread": unread, "_files": [EXTRACT]}


class InePoblacionCensos(Source):
    info = SourceInfo(
        id="ine_poblacion_censos",
        title="Population of each municipality in the censuses since 1900: «Alteraciones de los municipios en los "
        "Censos de Población desde 1842»",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=alt.HOMEPAGE,
        license="CC BY 4.0 (INE legal notice): reuse citing the source as «Elaboración propia con datos del INE»; INE "
        "does not endorse this map",
        description="The resident and the present population of every municipality, and of every province, in the ten "
        "censuses from 1900 to 1991, from INE's record of municipality changes between the censuses since 1842: one "
        "page per municipality code, for today's municipalities and for every municipality that has disappeared since "
        "1900, with the sentences that say which ones merged, were absorbed or split off.",
        used_for=["Residents: 1900 and today lens", "«Three cities in 1900» scenario of the «Three cities» game",
                  "«Guess the hex» clue"],
    )

    def extract_path(self):
        return self.raw_dir / EXTRACT

    def load_extract(self) -> dict:
        path = self.extract_path()
        if not path.exists():
            raise RuntimeError("ine_poblacion_censos: nothing cached; run fetch ine_poblacion_censos --country es")
        return json.loads(path.read_text())

    def _record(self) -> None:
        """The extract's manifest entry (the boe_titulos precedent): its digest now."""
        body = self.extract_path().read_bytes()
        manifest = core_fetch.read_manifest(self.id)
        old = manifest.get(EXTRACT, {})
        sha = hashlib.sha256(body).hexdigest()
        if old.get("sha256") == sha:
            return
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        manifest[EXTRACT] = {"url": alt.INTERCENSAL.format(prov="{PP}", muni="{MMM}"), "sha256": sha,
                             "bytes": len(body), "first_retrieved": old.get("first_retrieved", now), "retrieved": now,
                             "partial": "extract: per page its status, name, census columns, población de hecho and "
                             "de derecho rows, sentences of changes and footnotes (ine_poblacion_censos.py)"}
        atomic_write_text(core_fetch.manifest_path(self.id), json.dumps(manifest, indent=2, sort_keys=True))

    def fetch(self, force: bool = False) -> None:
        path = self.extract_path()
        extract = json.loads(path.read_text()) if path.exists() and not force else {}
        if extract.get("parser") != PARSER:
            extract = {"parser": PARSER, "pages": {}, "provinces": {}}
        pages, provinces = extract["pages"], extract["provinces"]

        def save():
            path.parent.mkdir(parents=True, exist_ok=True)
            extract["pages"] = dict(sorted(pages.items()))
            extract["provinces"] = dict(sorted(provinces.items()))
            atomic_write_text(path, json.dumps(extract, ensure_ascii=False, separators=(",", ":")))
            self._record()

        def done(rec):
            return rec is not None and rec.get("status") in (200, "nodata")

        def ask(items, store):
            """items: [(key, url)]; fetched in order, the extract saved every FLUSH_EVERY pages."""
            if not items:
                return
            print(f"    ↓ {len(items)} pages from www.ine.es, {DELAY:g} s apart")
            urls = dict((url, key) for key, url in items)
            try:
                for n, (url, status, body) in enumerate(core_fetch.get_many([u for _, u in items], headers=HEADERS,
                                                                             delay=DELAY, cafile=FNMT_COMPONENTES), 1):
                    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    rec = {"url": url, "retrieved": now}
                    if status == 200:
                        rec.update(read_page(unzip(body).decode("utf-8", "replace")))
                        rec["status"] = "nodata" if rec.pop("nodata", False) else 200
                    else:
                        rec["status"] = status or "no answer"
                    store[urls[url]] = rec
                    if n % FLUSH_EVERY == 0:
                        save()
                        print(f"      {n} of {len(items)}")
            finally:
                save()

        ask([(p, PROVINCE_URL.format(prov=p)) for p in PROVINCES if not done(provinces.get(p))], provinces)
        todo = set(padron_codes())
        while True:
            for c, rec in pages.items():
                todo |= followed(rec, c)
            asked = sorted(c for c in todo if not done(pages.get(c)) and not pages.get(c, {}).get("tried"))
            if not asked:
                break
            ask([(c, alt.INTERCENSAL.format(prov=c[:2], muni=c[2:])) for c in asked], pages)
            for c in asked:  # a page that failed is tried once per fetch
                if not done(pages.get(c)):
                    pages.setdefault(c, {})["tried"] = True
        for rec in pages.values():
            rec.pop("tried", None)
        self._probe(pages, provinces, ask)
        save()
        failed = sorted(c for c, r in pages.items() if not done(r))
        print(f"    {len(pages)} municipality pages, {len(provinces)} province pages"
              + (f"; {len(failed)} failed (first {failed[:5]})" if failed else ""))

    def _probe(self, pages: dict, provinces: dict, ask) -> None:
        """A province whose municipal figures fall short of its total misses a municipality that no sentence named.
        INE's methodology numbers those that existed in 1970 from 001 to 449 and those gone between 1857 and 1970 from
        500 to 899: the province's codes 001-449 not read yet are asked, then its codes 500-899 in order, until the
        province adds up (the second run also stops after PROBE_RUN codes in a row without data)."""
        def figures_of(code, rec):
            try:
                return figures(rec, code)
            except (ValueError, KeyError):
                return None

        def short() -> set[str]:
            munis = {c: f for c, r in pages.items() if r.get("status") == 200 and (f := figures_of(c, r))}
            provs = {p: f for p, r in provinces.items() if r.get("status") == 200 and (f := figures_of(p, r))}
            return {g.split()[0] for g in province_gaps(munis, provs) if " hecho " in g}

        for p in sorted(short()):
            for first, last, run in ((1, 450, None), (500, 900, PROBE_RUN)):
                empty = 0
                for n in range(first, last):
                    code = f"{p}{n:03d}"
                    if code in pages:
                        continue
                    ask([(code, alt.INTERCENSAL.format(prov=p, muni=f"{n:03d}"))], pages)
                    empty = empty + 1 if pages[code].get("status") != 200 else 0
                    if pages[code].get("status") == 200 and p not in short() or run and empty >= run:
                        break
                if p not in short():
                    break
            print(f"    probed province {p}: " + ("adds up" if p not in short() else "still short"))

    # --- process ---------------------------------------------------------------------------------------------------

    def process(self) -> dict:
        extract = self.load_extract()
        if extract.get("parser") != PARSER:
            raise RuntimeError(f"ine_poblacion_censos: the extract is of parser {extract.get('parser')}, not {PARSER}; "
                               "fetch again")
        return processed(extract, core_fetch.read_manifest(self.id)[EXTRACT]["retrieved"][:10])
