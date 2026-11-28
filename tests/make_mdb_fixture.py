"""Regenerate the database pages tests/test_mdb.py reads: a Jet 4 fixture and an ACE 12 one.

    uv run python tests/make_mdb_fixture.py jet [path/to/BD-Embalses.mdb]
    uv run python tests/make_mdb_fixture.py ace [path/to/Liquidaciones2024.accdb]

* tests/fixtures/bd_embalses_pages.mdb.bz2, from the Boletín Hidrológico's BD-Embalses.mdb (default: the one the
  pipeline extracted into data/raw/boletin_hidrologico/): the header (page 0), the catalog's definition (page 2) and
  data pages, the reservoir table's definition and its first two data pages.
* tests/fixtures/conprel_pages.accdb.bz2, from the Ministerio de Hacienda's CONPREL liquidations of 2024 (default:
  data/raw/conprel_liquidaciones/): the header, the catalog's definition and its two data pages (the second holds
  slots flagged 0x8000), the 19 autonomous communities (tb_CCAA, whole) and the first two data pages of the
  economic accounts (tb_cuentasEconomica, of 50).

Every other page is left zeroed at its place, so page numbers stay true; bz2 squeezes the zeros to nothing. A data
page far into the file is moved down to the first free page (`MOVE`): data pages are found by scanning, never by
number, so the copy reads the same. Only rerun this on purpose.
"""

from __future__ import annotations

import bz2
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.core.mdb import CATALOG_PAGE, PAGE, Jet4  # noqa: E402
from pipeline.core.paths import RAW  # noqa: E402
from pipeline.sources.es.embalses import MDB_FILE, TABLE_PREFIX  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
JET = FIXTURES / "bd_embalses_pages.mdb.bz2"
ACE = FIXTURES / "conprel_pages.accdb.bz2"
DATA_PAGES = 2
ACE_WHOLE, ACE_PART = "tb_CCAA", "tb_cuentasEconomica"


def tdef_pages(db: Jet4, pg: int) -> list[int]:
    out = [pg]
    while nxt := struct.unpack_from("<I", db.page(out[-1]), 4)[0]:
        out.append(nxt)
    return out


def write(db: Jet4, pages: set[int], fixture: Path, move_above: int | None = None) -> None:
    """Copy `pages` of `db` into `fixture`; data pages numbered above `move_above` go to the first free pages."""
    keep = sorted(p for p in pages if move_above is None or p <= move_above)
    moved = sorted(pages - set(keep))
    free = [n for n in range(1, max(keep) + len(moved) + 2) if n not in keep][:len(moved)]
    places = {**{n: n for n in keep}, **dict(zip(moved, free))}
    out = bytearray((max(places.values()) + 1) * PAGE)
    for n, at in places.items():
        out[at * PAGE:(at + 1) * PAGE] = db.page(n)
    fixture.write_bytes(bz2.compress(bytes(out), 9))
    print(f"{fixture.name}: pages {sorted(places.values())} (moved {dict(zip(moved, free))}), {fixture.stat().st_size} bytes")


def jet(path: Path) -> None:
    with Jet4(path) as db:
        table = next(t for t in db.tables() if t.startswith(TABLE_PREFIX))
        pg = db.tables()[table]
        write(db, {0, *tdef_pages(db, CATALOG_PAGE), *db.data_pages(CATALOG_PAGE), *tdef_pages(db, pg),
                   *db.data_pages(pg)[:DATA_PAGES]}, JET)


def ace(path: Path) -> None:
    with Jet4(path) as db:
        whole, part = db.tables()[ACE_WHOLE], db.tables()[ACE_PART]
        pages = {0, *tdef_pages(db, CATALOG_PAGE), *db.data_pages(CATALOG_PAGE), *tdef_pages(db, whole),
                 *db.data_pages(whole), *tdef_pages(db, part), *db.data_pages(part)[:DATA_PAGES]}
        write(db, pages, ACE, move_above=max(db.data_pages(part)[:DATA_PAGES]))


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "jet"
    default = {"jet": RAW / "boletin_hidrologico" / MDB_FILE, "ace": RAW / "conprel_liquidaciones" / "Liquidaciones2024.accdb"}[kind]
    {"jet": jet, "ace": ace}[kind](Path(sys.argv[2]) if len(sys.argv) > 2 else default)
