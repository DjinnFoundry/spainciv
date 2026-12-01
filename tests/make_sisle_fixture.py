"""Writes tests/fixtures/sisle/: small `pdftotext -layout` texts with the line shapes of SISLE's real reports, for
tests/test_listas_espera.py (run: python3 -I tests/make_sisle_fixture.py).

* `resumen_dic2024.txt`, an older summary: a 4-value compact surgery table with a name alone on its line (BALEARES,
  its numbers two lines down past a chart label), chart titles and labels sharing lines, a "%" suffix on the
  consultations' TOTAL row, and the consultations' patient table with TOTAL first, no title and blank cells (Melilla).
* `resumen_dic2025.txt`, the latest: a 5-value compact surgery table, a "Total de" header line, and the specialty
  tables of patients and days of both lists with TOTAL last and `-` cells (Ceuta's cardiac surgery, Castilla-La
  Mancha's dermatology consultations).
* `ccaa_dic2025.txt`, the per-community report of 2025: the same specialty tables, no compact ones.

Every community k (0-18, INE order) has 1,000,000 × (k + 1) people with a health card: 20,000 × (k + 1) on the
surgical list (20,00 per 1,000) and 80,000 × (k + 1) waiting for a consultation (80,00), so every check passes.
"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).parent / "fixtures" / "sisle"
NAMES = ["ANDALUCÍA", "ARAGON", "PDO DE ASTURIAS", "BALEARES", "CANARIAS", "CANTABRIA", "CASTILLA Y LEON",
         "CASTILLA-LA MANCHA", "CATALUÑA", "COMUNIDAD VALENCIANA", "EXTREMADURA", "GALICIA", "MADRID", "MURCIA",
         "C. FORAL DE NAVARRA", "PAÍS VASCO", "RIOJA", "CEUTA", "MELILLA"]
CEUTA, CLM, MELILLA = 17, 7, 18
FOOTER = ("Fuente: SISLE-SNS. Indicadores basados en datos de cada comunidad autónoma; el Ministerio de Sanidad los "
          "agrega y publica según RD 605/2003. Cada administración es responsable de la veracidad de\nlos datos y de "
          "aplicar criterios de cómputo.\n\f")


def es(x: float, decimals: int = 0) -> str:
    """A number as the reports print it: 199.950, 23,51."""
    whole, _, frac = f"{x:,.{decimals}f}".partition(".")
    return whole.replace(",", ".") + ("," + frac if frac else "")


def surgery_days(k: int, year: int) -> int:
    return 100 + k + (year - 2024) * 2


def consult_days(k: int, year: int) -> int:
    return 60 + 2 * k + (year - 2024)


def weighted(days, n) -> int:
    return round(sum(days(k) * n(k) for k in range(19)) / sum(n(k) for k in range(19)))


def compact_surgery(year: int, five: bool) -> list[str]:
    n = lambda k: 20000 * (k + 1)
    lines = ["          SITUACIÓN DE LA LISTA DE ESPERA QUIRÚRGICA DEL SNS",
             f"          DATOS A 31 DE DICIEMBRE DE {year}",
             "          Distribución por comunidades autónomas",
             " " * 110 + "Lista de Espera Quirúrgica. SNS. Numero de Pacientes por 1000 habitantes",
             "                                 Total de                  Pacientes con más Porcentaje de    Tiempo",
             "   Comunidad Autónoma           pacientes                    de 6 meses de    pacientes con   medio de", ""]
    for k, name in enumerate(NAMES):
        over = n(k) // 5
        cells = [es(n(k)), "20,00"] + ([es(over)] if five else []) + ["20,0", str(surgery_days(k, year))]
        row = "   " + name.ljust(28) + "".join(c.rjust(14) for c in cells)
        if k == 3 and not five:  # the name alone, its numbers past a chart label
            lines += ["   " + name, " " * 110 + "SNS: 20,00", " " * 31 + "".join(c.rjust(14) for c in cells), ""]
            continue
        if k == 9:
            row += "               Lista de Espera Quirúrgica. SNS. Tiempo medio de espera (días)."
        if k == 13:
            row += "            SNS: " + str(weighted(lambda j: surgery_days(j, year), n)) + " días"
        lines += [row, ""]
    total = sum(n(k) for k in range(19))
    cells = [es(total), "20,00"] + ([es(total // 5)] if five else []) + ["20,0",
                                                                          str(weighted(lambda j: surgery_days(j, year), n))]
    return lines + ["   TOTAL".ljust(31) + "".join(c.rjust(14) for c in cells), "", FOOTER]


def compact_consult(year: int) -> list[str]:
    n = lambda k: 80000 * (k + 1)
    lines = ["                     SITUACIÓN DE LA LISTA DE ESPERA DE CONSULTAS DEL SNS",
             f"                     DATOS A 31 DE DICIEMBRE DE {year}", "",
             " " * 116 + "Lista de Espera de Consultas. SNS. Numero de Pacientes por 1000 habitantes",
             "                     Comunidad Autónoma                                     de espera  de citas >60", ""]
    for k, name in enumerate(NAMES):
        row = "                     " + name.ljust(30) + "80,00".rjust(10) + str(consult_days(k, year)).rjust(18) \
            + "55,0".rjust(16)
        if k == 9:
            row += "                   Lista de Espera de Consultas. SNS. Tiempo medio de espera (días)."
        lines += [row, ""]
    days = str(weighted(lambda j: consult_days(j, year), n))
    share = "61,5%" if year == 2024 else "61,5"
    return lines + ["                     TOTAL".ljust(51) + "80,00".rjust(10) + days.rjust(18) + share.rjust(16), "",
                    FOOTER]


SURGERY_HEADER = [
    "                                  Cirugía General y                                                                      Cirugía   Angiología /Cir.     Cirugía       Cirugía     Cirugía     Cirugía",
    "   Comunidad Autónoma                de Digestivo",
    "                                                      Ginecología   Oftalmología     ORL    Traumatología    Urología",
    "                                                                                                                        Cardiaca     Vascular         Maxilofacial   Pediátrica   Plástica   Torácica",
    "                                                                                                                                                                                                        Neurocirugía Dermatología     TOTAL",
    "", ""]
CONSULT_HEADER = [
    "                                                                                                                                            Cir. Gral y A.",
    "                   Comunidad Autónoma                   Ginecología     Oftalmología   Traumatología   Dermatología   ORL      Neurología",
    "                                                                                                                                             Digestivo",
    "                                                                                                                                                             Urología   Digestivo   Cardiología   TOTAL",
    "", ""]
OLD_CONSULT_HEADER = [
    " " * 153 + "C.Gral y",
    "                  Comunidad Autónoma                  TOTAL         Ginecología    Oftalmología   Traumatología   Dermatología   ORL      Neurología   A.Digestivo   Urología   Digestivo   Cardiología"]


def surgery_cells(k: int, kind: str, year: int) -> list[str]:
    """14 specialties and TOTAL: 1000 × (k + 1) patients each, the 14th 7000 × (k + 1); Ceuta has no cardiac surgery
    (its patients go to dermatology)."""
    n = [1000 * (k + 1)] * 13 + [7000 * (k + 1)]
    if k == CEUTA:
        n[13] += n[6]
        n[6] = None
    if kind == "patients":
        return ["-" if v is None else es(v) for v in n] + [es(20000 * (k + 1))]
    days = [50 + 10 * j for j in range(14)]
    return ["-" if n[j] is None else str(d) for j, d in enumerate(days)] + [str(surgery_days(k, year))]


def consult_cells(k: int, kind: str, year: int) -> list[str]:
    """10 specialties and TOTAL: 5000 × (k + 1) patients each (the ten add up to less than TOTAL); Castilla-La Mancha
    has no dermatology."""
    cells = []
    for j in range(10):
        if k == CLM and j == 3:
            cells.append("-")
        else:
            cells.append(es(5000 * (k + 1)) if kind == "patients" else str(40 + 5 * j))
    return cells + [es(80000 * (k + 1)) if kind == "patients" else str(consult_days(k, year))]


def specialty_tables(year: int, indent: str = "   ") -> list[str]:
    out = []
    for heading, title, header, cells in (
            ("QUIRÚRGICA", "Número de pacientes en espera estructural", SURGERY_HEADER, lambda k: surgery_cells(k, "patients", year)),
            ("QUIRÚRGICA", "Tiempo medio de espera" + " " * 150 + "Dic 2025 vs. Jun 20", SURGERY_HEADER,
             lambda k: surgery_cells(k, "days", year)),
            ("DE CONSULTAS", "Número de pacientes en espera estructural", CONSULT_HEADER,
             lambda k: consult_cells(k, "patients", year)),
            ("DE CONSULTAS", "Tiempo medio de espera (días)", CONSULT_HEADER, lambda k: consult_cells(k, "days", year))):
        out += [f"{indent}SITUACIÓN DE LA LISTA DE ESPERA {heading} DEL SNS",
                f"{indent}DATOS A 31 DE DICIEMBRE DE {year} - Distribución por Comunidades Autónomas", "",
                indent + title, *header]
        out += [indent + name.ljust(32) + "".join(c.rjust(14) for c in cells(k)) for k, name in enumerate(NAMES)]
        out += ["", FOOTER]
    return out


def old_consult_table(year: int) -> list[str]:
    """The consultations' patients with TOTAL first and no title; Melilla leaves two cells blank."""
    out = ["                  SITUACIÓN DE LA LISTA DE ESPERA DE CONSULTAS DEL SNS",
           f"                  DATOS A 31 DE DICIEMBRE DE {year}" + " " * 100 + "VOLVER",
           "                  Distribución por Comunidades Autónomas", *OLD_CONSULT_HEADER]
    for k, name in enumerate(NAMES):
        cells = [es(80000 * (k + 1))] + [es(5000 * (k + 1))] * 10
        if k == MELILLA:
            cells = cells[:9] + [""] + cells[10:]
        out.append("                  " + name.ljust(32) + "".join(c.rjust(14) for c in cells))
    return out + ["", FOOTER]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    head = lambda year: [f"   Situación a 31 de diciembre de {year}", "", "LISTA DE ESPERA CONSULTAS EXTERNAS", "\f"]
    old = head(2024) + compact_surgery(2024, five=False) + compact_consult(2024) + old_consult_table(2024)
    new = head(2025) + compact_surgery(2025, five=True) + compact_consult(2025) + specialty_tables(2025)
    ccaa = head(2025) + specialty_tables(2025, indent="")
    for name, lines in (("resumen_dic2024.txt", old), ("resumen_dic2025.txt", new), ("ccaa_dic2025.txt", ccaa)):
        (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
