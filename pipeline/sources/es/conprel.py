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
* `tb_funcional_cons`: consolidated spending by programme (`cdfgr`; one digit is an area of spending) and chapter.
* `tb_cuentasEconomica`, `tb_cuentasProgramas`: the names of the accounts and programmes.

Only chapter and area totals are kept. These are sums of the entities that sent their accounts; the ministry's
national tables are raised to the whole population ("factores de elevación") and are about 4 % higher.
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
AREAS = ["0", "1", "2", "3", "4", "9"]  # the areas of spending (Orden EHA/3565/2008)
TOLERANCE = Decimal(1)  # €: areas and chapters of one budget must agree to this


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


def check_areas(budgets: dict[str, dict]) -> None:
    """Raise, naming the municipality, where the areas of spending (chapters 1-7) do not add up to chapters 1-7."""
    for code, b in budgets.items():
        if not b["areas"]:
            continue
        chapters = sum(Decimal(str(b["chapters"].get(f"G{c}", 0))) for c in NON_FINANCIAL)
        areas = sum(Decimal(str(v)) for v in b["areas"].values())
        if abs(chapters - areas) > TOLERANCE:
            raise RuntimeError(f"{SOURCE_ID} {YEAR}: {code} ({b['name']}): areas of spending add up to {areas} €, "
                               f"chapters 1-7 to {chapters} €")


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
        "rights (income), net, by economic chapter, and spending by area (public debt, basic public services, social "
        "protection, preferential public goods, economic action, general action). Sums of the reporting entities; the "
        "ministry's national tables raise them to the whole population and are higher.",
        used_for=["Town hall spending lens", "Local taxes and fees lens", "Economy advisor, public finance section"],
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
        sums: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
        areas: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
        with from_zip(self.raw_dir / ZIP_FILE, self.raw_dir / ACCDB, read_manifest(self.id)[ZIP_FILE]["sha256"]) as db:
            found = groups(list(db.rows("tb_inventario", complete=True)))
            for r in db.rows("tb_economica_cons", ["id", "tipreig", "cdcta", "importer"], complete=True):
                i = int(r["id"])
                if i in found and (k := chapter_key(r["tipreig"], r["cdcta"])) and r["importer"] is not None:
                    sums[i][k] += r["importer"]
            for r in db.rows("tb_funcional_cons", ["id", "cdcta", "cdfgr", "importe"], complete=True):
                i, chapter, area = int(r["id"]), r["cdcta"].strip(), r["cdfgr"].strip()
                if i in found and chapter in NON_FINANCIAL and len(area) == 1 and r["importe"] is not None:
                    areas[i][area] += r["importe"]
            chapter_names = {f"{r['tipreig']}{r['cdcta'].strip()}": r["nombre"].strip()
                             for r in db.rows("tb_cuentasEconomica", complete=True) if len(r["cdcta"].strip()) == 1}
            area_names = {r["cdfgr"].strip(): r["nombre"].strip()
                          for r in db.rows("tb_cuentasProgramas", complete=True) if len(r["cdfgr"].strip()) == 1}
        if unknown := sorted({a for v in areas.values() for a in v} - set(AREAS)):
            raise RuntimeError(f"{self.id} {YEAR}: areas of spending {unknown} not in {AREAS}")
        budgets = {
            g["code"]: {"name": g["name"], "state": g["state"],
                        "chapters": {k: float(round(v, 2)) for k, v in sorted(sums[i].items())},
                        "areas": {a: float(round(v, 2)) for a, v in sorted(areas[i].items())}}
            for i, g in sorted(found.items(), key=lambda kv: kv[1]["code"]) if sums.get(i)
        }
        check_areas(budgets)
        without = sorted(g["code"] for i, g in found.items() if not sums.get(i))
        by_province = Counter(code[:2] for code in budgets)
        print(f"    CONPREL {YEAR}: {len(budgets)} ayuntamientos and autonomous cities with a liquidation, of "
              f"{len(found)} in the inventory; without: {without}")
        print(f"    in state E: {sorted(c for c, b in budgets.items() if b['state'] == 'E')}")
        print("    by province: " + ", ".join(f"{p} {n}" for p, n in sorted(by_province.items())))
        return {
            "vintage": f"Ministerio de Hacienda, CONPREL {YEAR}",
            "_files": self.files(),
            "year": YEAR,
            "updated": self.updated(),
            "chapter_names": {k: v for k, v in sorted(chapter_names.items()) if k[1:] in CHAPTERS},
            "area_names": {a: area_names[a] for a in AREAS},
            "municipalities": budgets,
        }
