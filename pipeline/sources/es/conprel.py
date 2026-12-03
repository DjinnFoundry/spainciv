"""What each town hall spent and collected: the Ministerio de Hacienda's local budget liquidations (CONPREL, Secretaría
General de Financiación Autonómica y Local).

CONPREL publishes, per year, an Access database of every local entity's liquidated budget. The latest definitive year
is `YEAR` (the ministry's list of liquidation years; the next one is only a provisional "avance"). Its tables:

* `tb_inventario`: one row per entity of each local government's group, under the group's code (`codbdgel`): its
  first five digits are the INE municipality code and the next two the kind, AA for an ayuntamiento and ZZ for the
  autonomous cities of Ceuta and Melilla; `id` keys the group in the other tables.
* `tb_economica_cons`: the group's consolidated budget (the town hall with its organismos autónomos) by economic
  account (`cdcta`; one digit is a chapter), for spending (G) and income (I): `importer` is the recognised
  obligations (spending) or rights (income), net.
* `tb_funcional_cons`: consolidated spending by programme (`cdfgr`) and chapter. The programmes come at 1 to 4
  digits (Orden EHA/3565/2008, BOE-A-2008-19916, amended by Orden HAP/419/2014): an area, a policy, a programme group
  and a programme. The group (3 digits) is the least every town hall must give (art. 4.2), and each level adds up to the
  one above.
* `tb_cuentasEconomica`, `tb_cuentasProgramas`: the names of the accounts and programmes.

Kept per municipality: the chapter totals (`chapters`), the spending by programme group, chapters 1 to 9 added up
(`programmes`), and the income by article (2 digits) with the concepts (3 digits) of article 11, the property taxes
(`income`). An article is the finest level every income chapter has (36, 38 and others have no concepts), so only
article 11 goes further down. `check_detail` fails, naming the municipality, where these do not add up to their
chapters. These are sums of the entities that sent their accounts; the ministry's national tables are raised to the
whole population ("factores de elevación") and are about 4 % higher.
"""

from __future__ import annotations

import zipfile
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from ...core.fetch import read_manifest
from ...core.mdb import from_zip
from ...core.source import Source, SourceInfo

YEAR = 2024
SOURCE_ID = "conprel_liquidaciones"
HOME = "https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL"
ZIP_URL = (f"{HOME}/Consulta/DescargaFichero?CCAA=&TipoDato=Liquidaciones&Ejercicio={YEAR}"
           "&TipoPublicacion=Access")
ZIP_FILE = f"Liquidaciones{YEAR}.zip"
ACCDB = f"Liquidaciones{YEAR}.accdb"  # extracted from the zip; never cited, the zip is
KINDS = ("AA", "ZZ")  # ayuntamiento, autonomous city
CHAPTERS = [str(c) for c in range(1, 10)]
NON_FINANCIAL = [str(c) for c in range(1, 8)]  # spending chapters 1-7; 8 and 9 are financial assets and liabilities
GROUP_DIGITS = 3  # a programme group (Orden EHA/3565/2008, art. 4.2)
ARTICLE_DIGITS = 2  # an article of the economic classification of income
PROPERTY = "11"  # the income article whose concepts are kept: 112-114 IBI, 115 vehicles, 116 plusvalía, 117
TOLERANCE = Decimal(1)  # €: the detail and the chapters of one budget must agree to this


def chapter_key(kind: str, account: str) -> str | None:
    """('G', '1     ') → 'G1'; None for an account below chapter level ('220.00')."""
    account = account.strip()
    return f"{kind}{account}" if len(account) == 1 else None


def groups(inventory: list[dict]) -> dict[int, dict]:
    """The ayuntamientos and autonomous cities of the inventory, by `id`: {code (INE), name, state}. A group's rows
    share its code and id; its state is the town hall's own row's (the one whose entity code is the group's)."""
    out: dict[int, dict] = {}
    for r in inventory:
        code = r["codbdgel"].strip()
        if code[5:7] not in KINDS:
            continue
        i = int(r["id"])
        g = out.setdefault(i, {"code": code[:5], "name": r["nombreppal"].strip(), "state": r["estado"]})
        if g["code"] != code[:5]:
            raise RuntimeError(f"{SOURCE_ID}: id {i} names two groups, {g['code']} and {code[:5]}")
        if r["codente"].strip() == code:
            g["state"] = r["estado"]
    codes = Counter(g["code"] for g in out.values())
    if twice := sorted(c for c, n in codes.items() if n > 1):
        raise RuntimeError(f"{SOURCE_ID}: municipalities with two groups {twice[:5]}")
    return out


def income_key(account: str) -> str | None:
    """'42    ' → '42' (an article), '113   ' → '113' (a concept of article 11); None for anything else."""
    account = account.strip()
    return account if len(account) == ARTICLE_DIGITS or (len(account) == 3 and account[:2] == PROPERTY) else None


def check_detail(budgets: dict[str, dict]) -> None:
    """Raise, naming the municipality, where the programme groups do not add up to spending chapters 1-9, the income
    articles of a chapter to that chapter, or the concepts of article 11 to the article (beyond TOLERANCE)."""
    def total(values) -> Decimal:
        return sum((Decimal(str(v)) for v in values), Decimal(0))

    for code, b in budgets.items():
        where = f"{SOURCE_ID} {YEAR}: {code} ({b['name']})"
        chapters, income = b["chapters"], b["income"]
        spent = total(chapters.get(f"G{c}", 0) for c in CHAPTERS)
        if abs(spent - total(b["programmes"].values())) > TOLERANCE:
            raise RuntimeError(f"{where}: programme groups add up to {total(b['programmes'].values())} €, spending "
                               f"chapters 1-9 to {spent} €")
        for c in CHAPTERS:
            articles = total(v for k, v in income.items() if len(k) == ARTICLE_DIGITS and k[0] == c)
            if abs(articles - Decimal(str(chapters.get(f"I{c}", 0)))) > TOLERANCE:
                raise RuntimeError(f"{where}: income articles of chapter {c} add up to {articles} €, the chapter to "
                                   f"{chapters.get(f'I{c}', 0)} €")
        concepts = total(v for k, v in income.items() if len(k) == 3)
        if abs(concepts - Decimal(str(income.get(PROPERTY, 0)))) > TOLERANCE:
            raise RuntimeError(f"{where}: the concepts of article {PROPERTY} add up to {concepts} €, the article to "
                               f"{income.get(PROPERTY, 0)} €")


def detail(rows_functional, rows_economic, found: dict[int, dict]) -> tuple[dict, dict, dict]:
    """(chapters, programmes, income) by group id, in Decimal: from tb_economica_cons the chapter totals of spending and
    income and the income articles (with article 11's concepts); from tb_funcional_cons the programme groups, chapters
    1-9 added up. Rows of groups outside `found` and empty amounts are skipped."""
    chapters: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    programmes: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    income: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for r in rows_economic:
        i = int(r["id"])
        if i not in found or r["importer"] is None:
            continue
        if k := chapter_key(r["tipreig"], r["cdcta"]):
            chapters[i][k] += r["importer"]
        elif r["tipreig"] == "I" and (k := income_key(r["cdcta"])):
            income[i][k] += r["importer"]
    for r in rows_functional:
        i, chapter, group = int(r["id"]), r["cdcta"].strip(), r["cdfgr"].strip()
        if i in found and chapter in CHAPTERS and len(group) == GROUP_DIGITS and r["importe"] is not None:
            programmes[i][group] += r["importe"]
    return chapters, programmes, income


def _euros(values: dict[str, Decimal], drop_zero: bool = False) -> dict[str, float]:
    return {k: float(round(v, 2)) for k, v in sorted(values.items()) if not (drop_zero and v == 0)}


class ConprelLiquidaciones(Source):
    info = SourceInfo(
        id=SOURCE_ID,
        title=f"CONPREL, liquidaciones de los presupuestos de las entidades locales {YEAR}: consolidated spending and "
        "income of every ayuntamiento that reported",
        publisher="Ministerio de Hacienda, Secretaría General de Financiación Autonómica y Local",
        homepage=HOME,
        license="Public-sector information, reuse citing «Origen de los datos: Ministerio de Hacienda» and the update "
        "date (Ley 37/2007; aviso legal of hacienda.gob.es)",
        description=f"The liquidated budget of {YEAR} of each local government that sent its accounts to the "
        "ministry, consolidated (the town hall with its organismos autónomos): recognised obligations (spending) and "
        "rights (income), net, by economic chapter, spending by programme group and income by article (Orden "
        "EHA/3565/2008). Sums of the reporting entities; the ministry's national tables raise them to the whole "
        "population and are higher.",
        used_for=["Town hall spending lens", "Local taxes and fees lens", "Every €100 of the town hall lens and panel",
                  "Economy advisor, public finance section"],
    )

    def files(self) -> list[str]:
        return [ZIP_FILE]

    def fetch(self, force=False):
        self.download(ZIP_URL, ZIP_FILE, force=force, expect_binary=True)

    def updated(self) -> str:
        """The date of the database inside the zip: the server sends no Last-Modified, so this is its update date."""
        with zipfile.ZipFile(self.raw_dir / ZIP_FILE) as z:
            info = next(i for i in z.infolist() if i.filename.lower().endswith(".accdb"))
        return date(*info.date_time[:3]).isoformat()

    def process(self):
        with from_zip(self.raw_dir / ZIP_FILE, self.raw_dir / ACCDB, read_manifest(self.id)[ZIP_FILE]["sha256"]) as db:
            found = groups(list(db.rows("tb_inventario", complete=True)))
            sums, programmes, income = detail(
                db.rows("tb_funcional_cons", ["id", "cdcta", "cdfgr", "importe"], complete=True),
                db.rows("tb_economica_cons", ["id", "tipreig", "cdcta", "importer"], complete=True), found)
            chapter_names = {f"{r['tipreig']}{r['cdcta'].strip()}": r["nombre"].strip()
                             for r in db.rows("tb_cuentasEconomica", complete=True) if len(r["cdcta"].strip()) == 1}
        budgets = {
            g["code"]: {"name": g["name"], "state": g["state"], "chapters": _euros(sums[i]),
                        "programmes": _euros(programmes[i], drop_zero=True), "income": _euros(income[i], drop_zero=True)}
            for i, g in sorted(found.items(), key=lambda kv: kv[1]["code"]) if sums.get(i)
        }
        check_detail(budgets)
        without = sorted(g["code"] for i, g in found.items() if not sums.get(i))
        by_province = Counter(code[:2] for code in budgets)
        print(f"    CONPREL {YEAR}: {len(budgets)} ayuntamientos and autonomous cities with a liquidation, of "
              f"{len(found)} in the inventory; without: {without}")
        print(f"    in state E: {sorted(c for c, b in budgets.items() if b['state'] == 'E')}")
        print("    by province: " + ", ".join(f"{p} {n}" for p, n in sorted(by_province.items())))
        return {
            "vintage": f"Hacienda, CONPREL {YEAR}",
            "_files": self.files(),
            "year": YEAR,
            "updated": self.updated(),
            "chapter_names": {k: v for k, v in sorted(chapter_names.items()) if k[1:] in CHAPTERS},
            "municipalities": budgets,
        }
